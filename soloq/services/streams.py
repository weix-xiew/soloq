"""Playing songs straight from YouTube, without saving them.

The page may only talk to our own server, so the audio passes through here in small pieces. An address from YouTube
works for a few hours and is remembered until then.
"""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests

from . import ytdlp
from .errors import OnlineError, offline

PIECE = 1024 * 1024
_FIRST_PIECE = 256 * 1024  # small, so that the first sound comes quickly
_REMEMBERED = 64
_LIFETIME = 3600  # seconds, for an address that doesn't tell when it expires
_MARGIN = 600  # stop using an address this long before it expires
_FAILED_FOR = 20  # seconds a failure is repeated instead of asking YouTube again
_TIMEOUT = (8, 20)
_CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")


@dataclass(frozen=True, slots=True)
class Piece:
    data: bytes
    start: int
    total: int
    media_type: str


@dataclass(slots=True)
class _Entry:
    lock: threading.Lock
    source: ytdlp.Source | None = None
    expires: float = 0.0
    failure: OnlineError | None = None
    failed_at: float = 0.0


class Streams:
    def __init__(self, cache: Path, find: Callable[[str, Path], ytdlp.Source] = ytdlp.find_audio) -> None:
        self._cache = cache
        self._find = find
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._http = requests.Session()

    def prepare(self, video_id: str) -> None:
        """Look the song up now, so that playing it starts at once. Raises OnlineError when it can't be played."""
        self._source(video_id)

    def read(self, video_id: str, start: int, end: int | None = None) -> Piece:
        """Bytes from `start`, at most one piece. A refused address is looked up once more."""
        most = _FIRST_PIECE if start == 0 else PIECE
        end = start + most - 1 if end is None else min(end, start + PIECE - 1)
        source = self._source(video_id)
        response = self._get(source, start, end)
        if response.status_code in (403, 404, 410):
            source = self._source(video_id, instead_of=source)
            response = self._get(source, start, end)
        if response.status_code == 416:
            raise OnlineError("invalid", "The song isn't that long.")
        found = _CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
        if response.status_code != 206 or not found:
            raise OnlineError("youtube", "YouTube stopped sending this song. Try again.", temporary=True)
        return Piece(response.content, int(found[1]), int(found[3]), source.media_type)

    def _get(self, source: ytdlp.Source, start: int, end: int) -> requests.Response:
        try:
            return self._http.get(source.url, headers={**source.headers, "Range": f"bytes={start}-{end}"}, timeout=_TIMEOUT)
        except requests.RequestException as error:
            raise offline() from error

    def _source(self, video_id: str, instead_of: ytdlp.Source | None = None) -> ytdlp.Source:
        with self._lock:
            entry = self._entries.setdefault(video_id, _Entry(threading.Lock()))
            self._entries.move_to_end(video_id)
            while len(self._entries) > _REMEMBERED:
                self._entries.popitem(last=False)
        with entry.lock:  # several requests for one song wait for a single lookup
            if entry.source and entry.source is not instead_of and time.time() < entry.expires:
                return entry.source
            if entry.failure and time.monotonic() - entry.failed_at < _FAILED_FOR:
                raise entry.failure
            try:
                source = self._find(video_id, self._cache)
            except OnlineError as error:
                entry.source, entry.failure, entry.failed_at = None, error, time.monotonic()
                raise
            entry.source, entry.failure, entry.expires = source, None, _expires(source.url)
            return source


def _expires(url: str) -> float:
    given = parse_qs(urlsplit(url).query).get("expire", [""])[0]
    return float(given) - _MARGIN if given.isdigit() else time.time() + _LIFETIME
