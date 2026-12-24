"""Downloaded tracks, with their albums and artists."""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from ..core import text
from .db import Database, chunks, marks

# Two uploads of one song rarely differ by more than this.
DUPLICATE_TOLERANCE_SECONDS = 4


class Library:
    def __init__(self, db: Database) -> None:
        self._db = db

    # -- reading ---------------------------------------------------------

    def snapshot(self) -> dict[str, list[dict[str, Any]]]:
        return {"tracks": self.tracks(), "albums": self._albums(), "artists": self._artists()}

    def tracks(self, ids: Sequence[int] | None = None) -> list[dict[str, Any]]:
        if ids is None:
            rows = self._db.all("SELECT * FROM tracks")
            links = self._db.all("SELECT track_id, artist_id FROM track_artists ORDER BY track_id, pos")
        else:
            rows, links = [], []
            for part in chunks(list(ids)):
                rows += self._db.all(f"SELECT * FROM tracks WHERE id IN ({marks(part)})", part)
                links += self._db.all(
                    f"SELECT track_id, artist_id FROM track_artists WHERE track_id IN ({marks(part)})"
                    " ORDER BY track_id, pos",
                    part,
                )
        artists: dict[int, list[int]] = defaultdict(list)
        for link in links:
            artists[link["track_id"]].append(link["artist_id"])
        return [
            {
                "id": row["id"],
                "videoId": row["video_id"],
                "title": row["title"],
                "artist": row["artist"],
                "artistIds": artists[row["id"]],
                "albumId": row["album_id"],
                "trackNo": row["track_no"],
                "duration": row["duration"],
                "size": row["size"],
                "quality": row["quality"],
                "cover": row["cover"],
                "color": row["color"],
                "added": row["added_at"],
                "liked": row["liked_at"],
                "plays": row["play_count"],
                "lastPlayed": row["last_played"],
                "missing": bool(row["missing"]),
            }
            for row in rows
        ]

    def _albums(self, ids: Sequence[int] | None = None) -> list[dict[str, Any]]:
        where = "" if ids is None else f" WHERE id IN ({marks(ids)})"
        rows = self._db.all(f"SELECT id, title, artist, year, cover, color, yt_id FROM albums{where}", ids or ())
        return [{**{k: row[k] for k in ("id", "title", "artist", "year", "cover", "color")}, "ytId": row["yt_id"]} for row in rows]

    def _artists(self, ids: Sequence[int] | None = None) -> list[dict[str, Any]]:
        where = "" if ids is None else f" WHERE id IN ({marks(ids)})"
        rows = self._db.all(f"SELECT id, name, image, yt_id FROM artists{where}", ids or ())
        return [{"id": r["id"], "name": r["name"], "image": r["image"], "ytId": r["yt_id"]} for r in rows]

    def bundle(self, track_ids: Sequence[int]) -> dict[str, list[dict[str, Any]]]:
        """Tracks plus everything they refer to: the payload of a `library` event."""
        tracks = self.tracks(track_ids)
        albums = sorted({t["albumId"] for t in tracks if t["albumId"]})
        artists = sorted({a for t in tracks for a in t["artistIds"]})
        return {"tracks": tracks, "albums": self._albums(albums), "artists": self._artists(artists)}

    def path(self, track_id: int) -> Path | None:
        row = self._db.one("SELECT path FROM tracks WHERE id = ?", (track_id,))
        return Path(row["path"]) if row else None

    def files(self) -> list[tuple[int, str, bool]]:
        return [(r["id"], r["path"], bool(r["missing"])) for r in self._db.all("SELECT id, path, missing FROM tracks")]

    def totals(self) -> dict[str, int]:
        row = self._db.one("SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS bytes FROM tracks WHERE missing = 0")
        return {"tracks": row["n"], "bytes": row["bytes"]}

    # -- duplicates ------------------------------------------------------

    def find_duplicate(self, video_id: str, title: str, artist: str, duration: float | None) -> tuple[int, str] | None:
        """Return (track id, "same" or "similar") when the song is already downloaded."""
        row = self._db.one("SELECT id FROM tracks WHERE video_id = ? AND missing = 0", (video_id,))
        if row:
            return row["id"], "same"
        if not title or not artist or not duration:
            return None
        row = self._db.one(
            "SELECT id FROM tracks WHERE song_key = ? AND missing = 0 AND ABS(duration - ?) <= ? LIMIT 1",
            (text.song_key(title, artist), duration, DUPLICATE_TOLERANCE_SECONDS),
        )
        return (row["id"], "similar") if row else None

    def known_songs(self) -> tuple[set[str], set[str]]:
        rows = self._db.all("SELECT video_id, song_key FROM tracks")
        return {r["video_id"] for r in rows}, {r["song_key"] for r in rows}

    # -- writing ---------------------------------------------------------

    def add(self, meta: dict[str, Any], *, path: Path, size: int, quality: str, cover: str | None, color: str | None) -> int:
        """Insert a finished download. Re-downloading a missing file keeps likes and plays."""
        artists = meta["artists"]
        names = ", ".join(a["name"] for a in artists)
        with self._db.transaction():
            known = self._db.one("SELECT id FROM tracks WHERE video_id = ?", (meta["videoId"],))
            if known:  # names, album and artists may have been edited: only the file is new
                self._db.run(
                    "UPDATE tracks SET path = ?, size = ?, quality = ?, duration = ?, missing = 0,"
                    " cover = COALESCE(cover, ?), color = COALESCE(color, ?) WHERE id = ?",
                    (str(path), size, quality, meta["duration"], cover, color, known["id"]),
                )
                return known["id"]
            album_id = self._album(meta.get("album"), artists[0]["name"], meta.get("year"), cover, color)
            track_id = self._db.run(
                """
                INSERT INTO tracks(video_id, title, artist, album_id, track_no, duration, path, size, quality,
                                   cover, color, song_key, added_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meta["videoId"], meta["title"], names, album_id, meta.get("trackNo"), meta["duration"],
                    str(path), size, quality, cover, color,
                    text.song_key(meta["title"], artists[0]["name"]), int(time.time()),
                ),
            ).lastrowid
            self._link_artists(track_id, artists)
        return track_id

    def edit(self, track_id: int, title: str, artists: list[str], album: str | None) -> None:
        row = self._db.one("SELECT cover, color FROM tracks WHERE id = ?", (track_id,))
        with self._db.transaction():
            album_id = self._album({"name": album, "id": None} if album else None, artists[0], None, row["cover"], row["color"])
            self._db.run(
                "UPDATE tracks SET title = ?, artist = ?, album_id = ?, song_key = ? WHERE id = ?",
                (title, ", ".join(artists), album_id, text.song_key(title, artists[0]), track_id),
            )
            self._link_artists(track_id, [{"name": name, "id": None} for name in artists])

    def _album(self, album: dict[str, Any] | None, artist: str, year: Any, cover: str | None, color: str | None) -> int | None:
        if not album or not album.get("name"):
            return None
        album_key = f"{text.key(album['name']) or album['name']}|{text.key(artist) or artist}"
        yt_id = album.get("id")
        row = (self._db.one("SELECT id FROM albums WHERE yt_id = ?", (yt_id,)) if yt_id else None) or self._db.one(
            "SELECT id FROM albums WHERE key = ?", (album_key,)
        )
        year = int(year) if str(year or "").isdigit() else None
        if row:
            self._db.run(
                "UPDATE albums SET year = COALESCE(year, ?), yt_id = COALESCE(yt_id, ?), cover = COALESCE(cover, ?),"
                " color = COALESCE(color, ?) WHERE id = ?",
                (year, yt_id, cover, color, row["id"]),
            )
            return row["id"]
        return self._db.run(
            "INSERT INTO albums(title, artist, key, yt_id, year, cover, color) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (album["name"], artist, album_key, yt_id, year, cover, color),
        ).lastrowid

    def _link_artists(self, track_id: int, artists: Iterable[dict[str, Any]]) -> None:
        self._db.run("DELETE FROM track_artists WHERE track_id = ?", (track_id,))
        for pos, artist in enumerate(artists):
            artist_key = text.key(artist["name"]) or artist["name"].casefold()
            self._db.run(
                "INSERT INTO artists(name, key, yt_id) VALUES(?, ?, ?)"
                " ON CONFLICT(key) DO UPDATE SET yt_id = COALESCE(yt_id, excluded.yt_id)",
                (artist["name"], artist_key, artist.get("id")),
            )
            row = self._db.one("SELECT id FROM artists WHERE key = ?", (artist_key,))
            self._db.run(
                "INSERT OR IGNORE INTO track_artists(track_id, artist_id, pos) VALUES(?, ?, ?)",
                (track_id, row["id"], pos),
            )

    def set_liked(self, ids: Sequence[int], liked: bool) -> None:
        now = int(time.time())
        with self._db.transaction():
            for part in chunks(ids):
                if liked:
                    self._db.run(
                        f"UPDATE tracks SET liked_at = ? WHERE liked_at IS NULL AND id IN ({marks(part)})", (now, *part)
                    )
                else:
                    self._db.run(f"UPDATE tracks SET liked_at = NULL WHERE id IN ({marks(part)})", part)

    def adopt(self, track_id: int, *, added: int, liked: int | None, plays: int, last: int | None) -> None:
        """What another SoloQ knows about a song it handed over."""
        self._db.run(
            "UPDATE tracks SET added_at = ?, liked_at = ?, play_count = ?, last_played = ? WHERE id = ?",
            (added, liked, plays, last, track_id),
        )

    def set_path(self, track_id: int, path: Path) -> None:
        self._db.run("UPDATE tracks SET path = ?, missing = 0 WHERE id = ?", (str(path), track_id))

    def set_missing(self, changes: Iterable[tuple[int, bool]]) -> None:
        with self._db.transaction():
            self._db.many("UPDATE tracks SET missing = ? WHERE id = ?", [(int(m), i) for i, m in changes])

    def remove(self, ids: Sequence[int]) -> list[Path]:
        """Forget tracks and return the files that belonged to them."""
        paths: list[Path] = []
        with self._db.transaction():
            for part in chunks(ids):
                paths += [Path(r["path"]) for r in self._db.all(f"SELECT path FROM tracks WHERE id IN ({marks(part)})", part)]
                self._db.run(f"DELETE FROM tracks WHERE id IN ({marks(part)})", part)
            self._db.run("DELETE FROM albums WHERE id NOT IN (SELECT album_id FROM tracks WHERE album_id IS NOT NULL)")
            self._db.run("DELETE FROM artists WHERE id NOT IN (SELECT artist_id FROM track_artists)")
        return paths

    # -- artist pictures -------------------------------------------------

    def artists_without_image(self, track_id: int) -> list[dict[str, Any]]:
        return [
            {"id": r["id"], "ytId": r["yt_id"]}
            for r in self._db.all(
                "SELECT a.id, a.yt_id FROM artists a JOIN track_artists ta ON ta.artist_id = a.id"
                " WHERE ta.track_id = ? AND a.image IS NULL AND a.yt_id IS NOT NULL",
                (track_id,),
            )
        ]

    def set_artist_image(self, artist_id: int, image: str) -> dict[str, Any] | None:
        self._db.run("UPDATE artists SET image = ? WHERE id = ?", (image, artist_id))
        found = self._artists([artist_id])
        return found[0] if found else None

    def used_images(self) -> set[str]:
        rows = self._db.all(
            "SELECT cover AS image FROM tracks UNION SELECT cover FROM albums"
            " UNION SELECT image FROM artists UNION SELECT cover FROM playlists"
        )
        return {r["image"] for r in rows if r["image"]}
