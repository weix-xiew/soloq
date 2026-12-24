"""Listening history and what can be read from it."""

from __future__ import annotations

import json
import time
from typing import Any

from .db import Database

_MONTH = 30 * 86400


class History:
    def __init__(self, db: Database) -> None:
        self._db = db

    def record(self, track_id: int, at: int | None = None) -> bool:
        """One listen, now or at the given time."""
        now = at or int(time.time())
        with self._db.transaction():
            updated = self._db.run(
                "UPDATE tracks SET play_count = play_count + 1, last_played = MAX(COALESCE(last_played, 0), ?) WHERE id = ?", (now, track_id)
            )
            if updated.rowcount:
                self._db.run("INSERT INTO plays(track_id, played_at) VALUES(?, ?)", (track_id, now))
        return bool(updated.rowcount)

    def clear(self) -> None:
        with self._db.transaction():
            self._db.run("DELETE FROM plays")
            self._db.run("UPDATE tracks SET play_count = 0, last_played = NULL")
            self._db.run("DELETE FROM cache WHERE key = 'recommendations' OR key LIKE 'playlist:%'")

    def seeds(self, limit: int = 4) -> list[dict[str, Any]]:
        """Songs that describe current taste: recent plays weigh most, then likes."""
        now = int(time.time())
        rows = self._db.all(
            """
            SELECT t.id, t.video_id, t.title, t.artist,
                   (SELECT COUNT(*) FROM plays p WHERE p.track_id = t.id AND p.played_at > ?) * 3
                   + t.play_count + (t.liked_at IS NOT NULL) * 2 AS score
            FROM tracks t
            WHERE t.play_count > 0 OR t.liked_at IS NOT NULL
            ORDER BY score DESC, t.last_played DESC LIMIT 40
            """,
            (now - _MONTH,),
        )
        picked: list[dict[str, Any]] = []
        for row in rows:  # one seed per artist keeps the suggestions varied
            if row["artist"] not in {p["artist"] for p in picked}:
                picked.append(dict(row))
            if len(picked) == limit:
                break
        return picked

    def cached(self, name: str) -> tuple[Any, int] | None:
        row = self._db.one("SELECT value, created_at FROM cache WHERE key = ?", (name,))
        return (json.loads(row["value"]), row["created_at"]) if row else None

    def names(self, start: str) -> list[str]:
        """The rest of the names that begin like this and hold something."""
        rows = self._db.all("SELECT key FROM cache WHERE substr(key, 1, ?) = ? AND value LIKE '%[[%'", (len(start), start))
        return [row["key"][len(start) :] for row in rows]

    def store(self, name: str, value: Any) -> None:
        self._db.run(
            "INSERT INTO cache(key, value, created_at) VALUES(?, ?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value, created_at = excluded.created_at",
            (name, json.dumps(value, ensure_ascii=False), int(time.time())),
        )
