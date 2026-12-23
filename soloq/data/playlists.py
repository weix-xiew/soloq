"""User playlists. Track order is kept in `pos` and rewritten when it changes."""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from .db import Database


def suggestions_name(playlist_id: int) -> str:
    """Where the cache table keeps the suggestions for a playlist."""
    return f"playlist:{playlist_id}"


class Playlists:
    def __init__(self, db: Database) -> None:
        self._db = db

    def all(self, playlist_id: int | None = None) -> list[dict[str, Any]]:
        where, args = ("", ()) if playlist_id is None else (" WHERE id = ?", (playlist_id,))
        rows = self._db.all(f"SELECT * FROM playlists{where} ORDER BY pos, id", args)
        where = "" if playlist_id is None else " WHERE playlist_id = ?"
        entries: dict[int, list[tuple[int, int]]] = defaultdict(list)
        for row in self._db.all(f"SELECT playlist_id, track_id, added_at FROM playlist_tracks{where} ORDER BY playlist_id, pos", args):
            entries[row["playlist_id"]].append((row["track_id"], row["added_at"]))
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "cover": row["cover"],
                "color": row["color"],
                "sourceId": row["source_id"],
                "created": row["created_at"],
                "trackIds": [track for track, _ in entries[row["id"]]],
                "addedAt": [added for _, added in entries[row["id"]]],
            }
            for row in rows
        ]

    def get(self, playlist_id: int) -> dict[str, Any] | None:
        found = self.all(playlist_id)
        return found[0] if found else None

    def songs(self, playlist_id: int) -> list[dict[str, Any]]:
        """What recommendations need to know about the songs, in playlist order."""
        rows = self._db.all(
            """
            SELECT t.video_id, t.song_key, t.artist AS credits, a.name AS artist, t.liked_at, t.play_count
            FROM playlist_tracks pt JOIN tracks t ON t.id = pt.track_id
            LEFT JOIN track_artists ta ON ta.track_id = t.id AND ta.pos = 0
            LEFT JOIN artists a ON a.id = ta.artist_id
            WHERE pt.playlist_id = ? ORDER BY pt.pos
            """,
            (playlist_id,),
        )
        return [
            {
                "video_id": row["video_id"],
                "key": row["song_key"],
                "artist": row["artist"] or row["credits"],
                "liked": row["liked_at"] is not None,
                "plays": row["play_count"],
            }
            for row in rows
        ]

    def create(self, name: str, source_id: str | None = None) -> int:
        with self._db.transaction():
            pos = self._db.one("SELECT COALESCE(MAX(pos), 0) + 1 AS pos FROM playlists")["pos"]
            return self._db.run(
                "INSERT INTO playlists(name, source_id, pos, created_at) VALUES(?, ?, ?, ?)",
                (name, source_id, pos, int(time.time())),
            ).lastrowid

    def by_source(self, source_id: str) -> int | None:
        row = self._db.one("SELECT id FROM playlists WHERE source_id = ? ORDER BY id LIMIT 1", (source_id,))
        return row["id"] if row else None

    def rename(self, playlist_id: int, name: str) -> None:
        self._db.run("UPDATE playlists SET name = ? WHERE id = ?", (name, playlist_id))

    def set_cover(self, playlist_id: int, cover: str | None, color: str | None) -> None:
        self._db.run("UPDATE playlists SET cover = ?, color = ? WHERE id = ?", (cover, color, playlist_id))

    def delete(self, playlist_id: int) -> None:
        with self._db.transaction():
            self._db.run("DELETE FROM playlists WHERE id = ?", (playlist_id,))
            self._db.run("DELETE FROM cache WHERE key = ?", (suggestions_name(playlist_id),))

    def arrange(self, ids: Sequence[int]) -> None:
        with self._db.transaction():
            self._db.many("UPDATE playlists SET pos = ? WHERE id = ?", [(pos, i) for pos, i in enumerate(ids)])

    def next_pos(self, playlist_id: int) -> int:
        """First free position, counting tracks that are still downloading into the playlist."""
        row = self._db.one(
            "SELECT MAX(COALESCE((SELECT MAX(pos) FROM playlist_tracks WHERE playlist_id = :id), -1),"
            " COALESCE((SELECT MAX(playlist_pos) FROM downloads WHERE playlist_id = :id"
            " AND status NOT IN ('done', 'duplicate')), -1)) + 1 AS pos",
            {"id": playlist_id},
        )
        return row["pos"]

    def add(self, playlist_id: int, track_ids: Sequence[int]) -> int:
        """Append tracks that are not in the playlist yet; returns how many were added."""
        now = int(time.time())
        added = 0
        with self._db.transaction():
            pos = self.next_pos(playlist_id)
            for track_id in track_ids:
                cursor = self._db.run(
                    "INSERT OR IGNORE INTO playlist_tracks(playlist_id, track_id, pos, added_at)"
                    " SELECT ?, id, ?, ? FROM tracks WHERE id = ?",
                    (playlist_id, pos + added, now, track_id),
                )
                added += cursor.rowcount
        return added

    def place(self, playlist_id: int, track_id: int, pos: int) -> None:
        """Put an imported track where it was in the source playlist."""
        self._db.run(
            "INSERT OR IGNORE INTO playlist_tracks(playlist_id, track_id, pos, added_at) VALUES(?, ?, ?, ?)",
            (playlist_id, track_id, pos, int(time.time())),
        )

    def remove(self, playlist_id: int, track_ids: Sequence[int]) -> None:
        with self._db.transaction():
            self._db.many(
                "DELETE FROM playlist_tracks WHERE playlist_id = ? AND track_id = ?",
                [(playlist_id, track_id) for track_id in track_ids],
            )

    def reorder(self, playlist_id: int, track_ids: Sequence[int]) -> None:
        with self._db.transaction():
            current = [
                r["track_id"]
                for r in self._db.all("SELECT track_id FROM playlist_tracks WHERE playlist_id = ? ORDER BY pos", (playlist_id,))
            ]
            known = set(current)
            order = [i for i in dict.fromkeys(track_ids) if i in known]
            # A track that finished downloading during the drag keeps its place at the end.
            chosen = set(order)
            order += [i for i in current if i not in chosen]
            self._db.many(
                "UPDATE playlist_tracks SET pos = ? WHERE playlist_id = ? AND track_id = ?",
                [(pos, playlist_id, track_id) for pos, track_id in enumerate(order)],
            )
