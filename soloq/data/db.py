"""SQLite access: one shared connection, explicit transactions, versioned schema."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

MIGRATIONS: list[str] = [
    """
    CREATE TABLE settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    ) WITHOUT ROWID;

    CREATE TABLE cache (
        key        TEXT PRIMARY KEY,
        value      TEXT NOT NULL,
        created_at INTEGER NOT NULL
    ) WITHOUT ROWID;

    CREATE TABLE artists (
        id    INTEGER PRIMARY KEY,
        name  TEXT NOT NULL,
        key   TEXT NOT NULL UNIQUE,
        yt_id TEXT,
        image TEXT
    );

    CREATE TABLE albums (
        id     INTEGER PRIMARY KEY,
        title  TEXT NOT NULL,
        artist TEXT NOT NULL,
        key    TEXT NOT NULL UNIQUE,
        yt_id  TEXT,
        year   INTEGER,
        cover  TEXT,
        color  TEXT
    );
    CREATE INDEX albums_yt ON albums(yt_id);

    CREATE TABLE tracks (
        id          INTEGER PRIMARY KEY,
        video_id    TEXT NOT NULL UNIQUE,
        title       TEXT NOT NULL,
        artist      TEXT NOT NULL,
        album_id    INTEGER REFERENCES albums(id) ON DELETE SET NULL,
        track_no    INTEGER,
        duration    REAL NOT NULL,
        path        TEXT NOT NULL,
        size        INTEGER NOT NULL DEFAULT 0,
        quality     TEXT,
        cover       TEXT,
        color       TEXT,
        song_key    TEXT NOT NULL,
        added_at    INTEGER NOT NULL,
        liked_at    INTEGER,
        play_count  INTEGER NOT NULL DEFAULT 0,
        last_played INTEGER,
        missing     INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX tracks_song ON tracks(song_key);
    CREATE INDEX tracks_album ON tracks(album_id);

    CREATE TABLE track_artists (
        track_id  INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        artist_id INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
        pos       INTEGER NOT NULL,
        PRIMARY KEY (track_id, artist_id)
    ) WITHOUT ROWID;
    CREATE INDEX track_artists_artist ON track_artists(artist_id);

    CREATE TABLE playlists (
        id         INTEGER PRIMARY KEY,
        name       TEXT NOT NULL,
        cover      TEXT,
        color      TEXT,
        source_id  TEXT,
        pos        INTEGER NOT NULL DEFAULT 0,
        created_at INTEGER NOT NULL
    );

    CREATE TABLE playlist_tracks (
        playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
        track_id    INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        pos         INTEGER NOT NULL,
        added_at    INTEGER NOT NULL,
        PRIMARY KEY (playlist_id, track_id)
    ) WITHOUT ROWID;
    CREATE INDEX playlist_tracks_track ON playlist_tracks(track_id);

    CREATE TABLE plays (
        id        INTEGER PRIMARY KEY,
        track_id  INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        played_at INTEGER NOT NULL
    );
    CREATE INDEX plays_time ON plays(played_at);
    CREATE INDEX plays_track ON plays(track_id);

    CREATE TABLE downloads (
        id           INTEGER PRIMARY KEY,
        video_id     TEXT NOT NULL,
        meta         TEXT NOT NULL,
        status       TEXT NOT NULL,
        error        TEXT,
        force        INTEGER NOT NULL DEFAULT 0,
        playlist_id  INTEGER REFERENCES playlists(id) ON DELETE SET NULL,
        playlist_pos INTEGER,
        track_id     INTEGER REFERENCES tracks(id) ON DELETE SET NULL,
        created_at   INTEGER NOT NULL
    );
    CREATE INDEX downloads_video ON downloads(video_id);
    """,
]


class Database:
    def __init__(self, path: Path | str) -> None:
        self._lock = threading.RLock()
        self._depth = 0
        self._con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        for pragma in ("journal_mode=WAL", "synchronous=NORMAL", "foreign_keys=ON", "temp_store=MEMORY"):
            self._con.execute(f"PRAGMA {pragma}")
        self._migrate()

    def _migrate(self) -> None:
        version = self._con.execute("PRAGMA user_version").fetchone()[0]
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            self._con.executescript(f"BEGIN; {script} PRAGMA user_version={number}; COMMIT;")

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Group writes; nested use joins the outer transaction."""
        with self._lock:
            if self._depth == 0:
                self._con.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self._con.execute("ROLLBACK")
                raise
            self._depth -= 1
            if self._depth == 0:
                self._con.execute("COMMIT")

    def all(self, sql: str, args: Sequence[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._con.execute(sql, args).fetchall()

    def one(self, sql: str, args: Sequence[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._con.execute(sql, args).fetchone()

    def run(self, sql: str, args: Sequence[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._con.execute(sql, args)

    def many(self, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        with self._lock:
            self._con.executemany(sql, rows)

    def close(self) -> None:
        with self._lock:
            self._con.execute("PRAGMA optimize")
            self._con.close()


def marks(values: Sequence[Any]) -> str:
    return ",".join("?" * len(values))


def chunks(values: Sequence[Any], size: int = 500) -> Iterator[Sequence[Any]]:
    for start in range(0, len(values), size):
        yield values[start : start + size]
