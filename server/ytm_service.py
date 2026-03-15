"""YouTube Music service — fetch user's library songs."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

from ytmusicapi import YTMusic

# Look for browser.json in project root or server dir
_BROWSER_JSON_PATHS = [
    Path(__file__).resolve().parent.parent / "browser.json",
    Path(__file__).resolve().parent / "browser.json",
    Path.home() / "browser.json",
]


def _find_browser_json() -> str:
    for p in _BROWSER_JSON_PATHS:
        if p.exists():
            return str(p)
    raise FileNotFoundError(
        "browser.json not found. Run 'ytmusicapi browser' to create it, "
        "then place it in the musicQuiz/ project root."
    )


def _init_ytmusic() -> YTMusic:
    path = _find_browser_json()
    return YTMusic(path)


def fetch_library_songs(limit: int = 500) -> list[dict]:
    """Return a list of {title, artist, videoId} from the user's YTM library.

    Pulls from liked songs, library songs, and recent history to maximise
    the pool of songs available for the quiz.
    """
    yt = _init_ytmusic()
    seen_ids: set[str] = set()
    songs: list[dict] = []

    def _add(track: dict) -> None:
        vid = track.get("videoId")
        if not vid or vid in seen_ids:
            return
        title = track.get("title", "")
        artists = track.get("artists")
        artist = artists[0]["name"] if artists else ""
        if not title or not artist:
            return
        seen_ids.add(vid)
        songs.append({"title": title, "artist": artist, "videoId": vid})

    # 1. Library songs (uploaded + saved)
    try:
        for t in yt.get_library_songs(limit=limit):
            _add(t)
    except Exception:
        pass

    # 2. Liked songs
    try:
        liked = yt.get_liked_songs(limit=limit)
        for t in liked.get("tracks", []):
            _add(t)
    except Exception:
        pass

    # 3. Playlists — grab tracks from user's own playlists
    try:
        playlists = yt.get_library_playlists(limit=25)
        for pl in playlists:
            try:
                detail = yt.get_playlist(pl["playlistId"], limit=200)
                for t in detail.get("tracks", []):
                    _add(t)
            except Exception:
                continue
    except Exception:
        pass

    return songs
