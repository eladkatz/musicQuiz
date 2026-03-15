"""FastAPI server — serves the game UI and API."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from server.ytm_service import fetch_library_songs
from server.deezer_service import match_songs, load_cache, refresh_preview_url
from server.game_engine import Game, create_game

app = FastAPI(title="Music Quiz")

# ── State ─────────────────────────────────────────────────────────────
matched_songs: list[dict] = []
current_game: Optional[Game] = None
loading_in_progress = False
loading_progress = {"matched": 0, "total": 0, "current": "", "done": False}

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


# ── Models ────────────────────────────────────────────────────────────
class NewGameRequest(BaseModel):
    players: list[str]
    rounds: int = 10


class ScoreRequest(BaseModel):
    player: str
    round: int


# ── Library endpoints ─────────────────────────────────────────────────
@app.get("/api/library/status")
async def library_status():
    cached = load_cache()
    return {
        "loaded": len(matched_songs) > 0 or cached is not None,
        "matched_count": len(matched_songs) if matched_songs else (len(cached) if cached else 0),
        "loading": loading_in_progress,
        "progress": loading_progress,
    }


@app.post("/api/library/load")
async def library_load():
    global matched_songs, loading_in_progress, loading_progress

    # Check cache first
    cached = load_cache()
    if cached:
        matched_songs = cached
        loading_progress = {"matched": len(cached), "total": len(cached), "current": "(loaded from cache)", "done": True}
        return {
            "status": "done",
            "matched": len(cached),
            "total": len(cached),
            "from_cache": True,
        }

    if loading_in_progress:
        return {"status": "loading", "progress": loading_progress}

    # Start background loading task and return immediately
    loading_in_progress = True
    loading_progress = {"matched": 0, "total": 0, "current": "Connecting to YouTube Music...", "done": False}

    async def _do_load():
        global matched_songs, loading_in_progress, loading_progress
        try:
            ytm_songs = await asyncio.to_thread(fetch_library_songs)
            loading_progress["total"] = len(ytm_songs)

            if not ytm_songs:
                loading_in_progress = False
                loading_progress["done"] = True
                loading_progress["current"] = "ERROR: No songs found. Check browser.json."
                return

            async def on_progress(matched_count, total, current_title):
                loading_progress["matched"] = matched_count
                loading_progress["total"] = total
                loading_progress["current"] = current_title

            matched_songs = await match_songs(ytm_songs, progress_callback=on_progress)

            loading_progress["done"] = True
            loading_in_progress = False

        except Exception as e:
            loading_in_progress = False
            loading_progress["done"] = True
            loading_progress["current"] = f"ERROR: {str(e)}"

    asyncio.create_task(_do_load())

    return {"status": "loading", "progress": loading_progress}


@app.get("/api/library/progress")
async def library_progress():
    return loading_progress


# ── Game endpoints ────────────────────────────────────────────────────
@app.post("/api/game/new")
async def game_new(req: NewGameRequest):
    global current_game

    if not matched_songs:
        cached = load_cache()
        if cached:
            matched_songs.extend(cached)
        else:
            raise HTTPException(status_code=400, detail="No songs loaded. Load your library first.")

    if len(req.players) < 1:
        raise HTTPException(status_code=400, detail="Need at least 1 player.")

    try:
        current_game = create_game(req.players, req.rounds, matched_songs)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "status": "ok",
        "players": req.players,
        "rounds": current_game.total_rounds,
        "total_songs": len(matched_songs),
    }


@app.get("/api/game/round/{n}")
async def game_round(n: int):
    if not current_game:
        raise HTTPException(status_code=400, detail="No active game.")
    data = current_game.get_round(n)
    if not data:
        raise HTTPException(status_code=404, detail=f"Round {n} not found.")

    # Refresh the preview URL (Deezer URLs expire after a few minutes)
    correct_id = current_game.rounds[n - 1]["correct_id"]
    fresh_url = await refresh_preview_url(correct_id)
    if fresh_url:
        data["preview_url"] = fresh_url
    return data


@app.post("/api/game/round/{n}/reveal")
async def game_reveal(n: int):
    if not current_game:
        raise HTTPException(status_code=400, detail="No active game.")
    data = current_game.reveal_round(n)
    if not data:
        raise HTTPException(status_code=404, detail=f"Round {n} not found.")
    return data


@app.post("/api/game/score")
async def game_score(req: ScoreRequest):
    if not current_game:
        raise HTTPException(status_code=400, detail="No active game.")
    scores = current_game.award_point(req.player, req.round)
    return {"scores": scores}


@app.get("/api/game/scores")
async def game_scores():
    if not current_game:
        raise HTTPException(status_code=400, detail="No active game.")
    return current_game.get_scores()


# ── Static files ──────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))
