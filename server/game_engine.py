"""Game engine — rounds, choices, scoring."""

from __future__ import annotations

import random
from typing import Optional


class Game:
    def __init__(self, players: list[str], rounds: int, songs: list[dict]):
        self.players = players
        self.total_rounds = rounds
        self.scores: dict[str, int] = {p: 0 for p in players}
        self.rounds: list[dict] = []
        self._build_rounds(songs, rounds)

    def _build_rounds(self, songs: list[dict], num_rounds: int) -> None:
        """Pick random songs for each round with 3 decoy choices."""
        pool = list(songs)
        random.shuffle(pool)

        # We need at least num_rounds songs for correct answers
        # and ideally 3 more per round for decoys (can reuse across rounds)
        if len(pool) < num_rounds:
            num_rounds = len(pool)
            self.total_rounds = num_rounds

        correct_songs = pool[:num_rounds]
        decoy_pool = pool  # all songs can be decoys

        for i, song in enumerate(correct_songs):
            # Pick 3 decoys that aren't the correct song
            decoys = [s for s in decoy_pool if s["deezer_id"] != song["deezer_id"]]
            if len(decoys) >= 3:
                decoys = random.sample(decoys, 3)
            else:
                decoys = decoys[:3]

            # Build choices: correct + decoys, shuffled
            choices = [self._song_to_choice(song, is_correct=True)]
            for d in decoys:
                choices.append(self._song_to_choice(d, is_correct=False))
            random.shuffle(choices)

            is_double = (i + 1) % 5 == 0  # every 5th round is double points

            self.rounds.append({
                "round_number": i + 1,
                "preview_url": song["preview_url"],
                "album_art": song.get("album_art", ""),
                "correct_id": song["deezer_id"],
                "choices": choices,
                "is_double": is_double,
                "revealed": False,
            })

    @staticmethod
    def _song_to_choice(song: dict, is_correct: bool) -> dict:
        return {
            "id": song["deezer_id"],
            "title": song.get("ytm_title", song.get("title", "")),
            "artist": song.get("ytm_artist", song.get("artist", "")),
            "is_correct": is_correct,
        }

    def get_round(self, n: int) -> Optional[dict]:
        """Get round data (1-indexed). Strips is_correct from choices for the client."""
        if n < 1 or n > len(self.rounds):
            return None
        r = self.rounds[n - 1]
        return {
            "round_number": r["round_number"],
            "total_rounds": self.total_rounds,
            "preview_url": r["preview_url"],
            "album_art": r["album_art"],
            "is_double": r["is_double"],
            "choices": [
                {"id": c["id"], "title": c["title"], "artist": c["artist"]}
                for c in r["choices"]
            ],
        }

    def reveal_round(self, n: int) -> Optional[dict]:
        """Reveal the correct answer for round n (1-indexed)."""
        if n < 1 or n > len(self.rounds):
            return None
        r = self.rounds[n - 1]
        r["revealed"] = True
        correct = next(c for c in r["choices"] if c["is_correct"])
        return {
            "correct_id": r["correct_id"],
            "correct_title": correct["title"],
            "correct_artist": correct["artist"],
            "is_double": r["is_double"],
        }

    def award_point(self, player: str, round_number: int) -> dict:
        """Toggle a point for a player on a round. Returns updated scores."""
        if player not in self.scores:
            return self.scores

        r = self.rounds[round_number - 1] if 1 <= round_number <= len(self.rounds) else None
        points = 2 if (r and r["is_double"]) else 1

        # Use a set to track who scored on each round for toggling
        key = f"_awarded_{round_number}"
        if not hasattr(self, "_awards"):
            self._awards: dict[str, set[str]] = {}
        if key not in self._awards:
            self._awards[key] = set()

        if player in self._awards[key]:
            # Un-award
            self._awards[key].discard(player)
            self.scores[player] = max(0, self.scores[player] - points)
        else:
            # Award
            self._awards[key].add(player)
            self.scores[player] += points

        return self.scores

    def get_scores(self) -> dict:
        """Return current scores, sorted descending."""
        sorted_scores = sorted(self.scores.items(), key=lambda x: x[1], reverse=True)
        return {
            "scores": [{"player": p, "score": s} for p, s in sorted_scores],
            "total_rounds": self.total_rounds,
        }


def create_game(players: list[str], rounds: int, matched_songs: list[dict]) -> Game:
    """Create a new game, validating we have enough songs."""
    min_songs = min(rounds, len(matched_songs))
    if min_songs < 1:
        raise ValueError("Not enough matched songs to play. Try loading your library first.")

    actual_rounds = min(rounds, len(matched_songs))
    return Game(players, actual_rounds, matched_songs)
