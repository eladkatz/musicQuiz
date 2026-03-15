"""Deezer service — match YTM songs to Deezer previews."""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Optional

import httpx

DEEZER_SEARCH_URL = "https://api.deezer.com/search"
CACHE_FILE = Path(__file__).resolve().parent.parent / "matched_songs.json"
CACHE_MAX_AGE_HOURS = 24
REQUEST_DELAY_S = 0.08  # 80ms between requests to avoid throttling


def _normalise(text: str) -> str:
    """Lowercase, strip feat/ft/featuring, punctuation, extra spaces."""
    text = text.lower()
    text = re.sub(r"\b(feat\.?|ft\.?|featuring)\b", "", text)
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _artist_match(ytm_artist: str, deezer_artist: str) -> bool:
    """Fuzzy check: normalised YTM artist appears in normalised Deezer artist or vice versa."""
    a = _normalise(ytm_artist)
    b = _normalise(deezer_artist)
    return a in b or b in a


async def search_deezer(client: httpx.AsyncClient, title: str, artist: str) -> Optional[dict]:
    """Search Deezer for a song and return match with preview URL, or None."""
    query = f"{artist} {title}"
    try:
        resp = await client.get(DEEZER_SEARCH_URL, params={"q": query, "limit": 5})
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return None

    for track in data.get("data", []):
        preview = track.get("preview", "")
        if not preview:
            continue
        deezer_artist = track.get("artist", {}).get("name", "")
        if _artist_match(artist, deezer_artist):
            return {
                "deezer_id": track["id"],
                "title": track.get("title", title),
                "artist": deezer_artist,
                "preview_url": preview,
                "album_art": track.get("album", {}).get("cover_big", ""),
            }
    return None


DEEZER_TRACK_URL = "https://api.deezer.com/track"


async def refresh_preview_url(deezer_id: int) -> Optional[str]:
    """Fetch a fresh preview URL for a Deezer track ID."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(f"{DEEZER_TRACK_URL}/{deezer_id}")
            resp.raise_for_status()
            data = resp.json()
            return data.get("preview", "")
        except Exception:
            return None


def load_cache() -> Optional[list]:
    """Load cached matches if file exists and is fresh."""
    if not CACHE_FILE.exists():
        return None
    try:
        data = json.loads(CACHE_FILE.read_text())
        cached_at = data.get("cached_at", 0)
        age_hours = (time.time() - cached_at) / 3600
        if age_hours > CACHE_MAX_AGE_HOURS:
            return None
        return data.get("songs", [])
    except Exception:
        return None


def save_cache(songs: list[dict]) -> None:
    """Persist matched songs to disk."""
    CACHE_FILE.write_text(json.dumps({
        "cached_at": time.time(),
        "songs": songs,
    }, indent=2))


async def match_songs(
    ytm_songs: list[dict],
    progress_callback=None,
) -> list[dict]:
    """Match a list of YTM songs to Deezer previews.

    Args:
        ytm_songs: List of {title, artist, videoId} from YTM.
        progress_callback: Optional async callable(matched, total, current_title).

    Returns:
        List of matched songs with preview URLs.
    """
    # Check cache first
    cached = load_cache()
    if cached is not None:
        if progress_callback:
            await progress_callback(len(cached), len(cached), "(loaded from cache)")
        return cached

    matched: list[dict] = []
    total = len(ytm_songs)

    async with httpx.AsyncClient(timeout=10.0) as client:
        for i, song in enumerate(ytm_songs):
            result = await search_deezer(client, song["title"], song["artist"])
            if result:
                result["ytm_title"] = song["title"]
                result["ytm_artist"] = song["artist"]
                result["videoId"] = song["videoId"]
                matched.append(result)

            if progress_callback:
                await progress_callback(len(matched), total, song["title"])

            # Rate limiting
            await asyncio.sleep(REQUEST_DELAY_S)

    # Cache results
    save_cache(matched)
    return matched
