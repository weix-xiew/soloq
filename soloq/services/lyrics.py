"""Lyrics with the time of every line: from YouTube Music, otherwise from LRCLIB, an open collection without accounts.

What was found is kept in the database, so it is there offline and nobody is asked twice.
"""

from __future__ import annotations

import re
import threading
import time
from typing import TYPE_CHECKING, Any

import requests

from ..core import text
from .errors import OnlineError, offline

if TYPE_CHECKING:
    from ..data.history import History
    from .ytmusic import YouTubeMusic

Json = dict[str, Any]

_LRCLIB = "https://lrclib.net/api"
_TIMEOUT_SECONDS = 8
_DAY = 86400
_KEEP_PLAIN, _KEEP_NOTHING = 30 * _DAY, 3 * _DAY  # someone may add the times, or the lyrics, later
_SAME_LENGTH = 3  # seconds two recordings may differ and still be sung at the same time
_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_WORD_TIME = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")


class Lyrics:
    def __init__(self, yt: YouTubeMusic, history: History) -> None:
        """`yt` must not be used by anyone else: asking for lyrics turns it into a phone for a moment."""
        self._yt = yt
        self._history = history
        self._lock = threading.Lock()
        self._session = requests.Session()
        self._session.headers["User-Agent"] = "SoloQ"

    def get(self, video_id: str, title: str, artist: str, duration: float | None) -> Json:
        """`{synced, lines: [[seconds or None, text]], source}`; no lines when nobody knows the lyrics."""
        name = f"lyrics:{video_id}"
        value, created = self._history.cached(name) or (None, 0)
        if value and (value["synced"] or time.time() - created < (_KEEP_PLAIN if value["lines"] else _KEEP_NOTHING)):
            return value
        with self._lock:
            found, failure = self._look(video_id, title, artist, duration)
        if not failure:
            self._history.store(name, found)
        elif not found["lines"]:
            if value:
                return value
            raise failure
        return found  # with a failure not kept: the times may be found the next time

    def _look(self, video_id: str, title: str, artist: str, duration: float | None) -> tuple[Json, OnlineError | None]:
        plain: Json | None = None
        failure: OnlineError | None = None
        for ask in (lambda: self._yt.lyrics(video_id), lambda: self._lrclib(title, artist, duration)):
            try:
                found = ask()
            except OnlineError as error:
                failure = failure if error.code == "not_found" else error
                continue
            if found and found["synced"]:
                return found, None
            plain = plain or found
        return plain or {"synced": False, "lines": [], "source": None}, failure

    def _lrclib(self, title: str, artist: str, duration: float | None) -> Json | None:
        title = text.clean_title(title)
        if not title or not artist:
            return None
        found = self._ask("search", {"track_name": title, "artist_name": artist.split(",")[0].strip()})
        best: Json | None = None
        for item in found if isinstance(found, list) else []:
            same = duration and abs((item.get("duration") or 0) - duration) <= _SAME_LENGTH
            if same and (lines := parse_lrc(item.get("syncedLyrics") or "")):
                return {"synced": True, "lines": lines, "source": "LRCLIB"}
            if not best and (words := (item.get("plainLyrics") or "").strip()):
                best = {"synced": False, "lines": [[None, line.strip()] for line in words.splitlines()], "source": "LRCLIB"}
        return best

    def _ask(self, path: str, query: Json) -> Any:
        try:
            answer = self._session.get(f"{_LRCLIB}/{path}", params=query, timeout=_TIMEOUT_SECONDS)
            answer.raise_for_status()
            return answer.json()
        except (requests.ConnectionError, requests.Timeout) as error:
            raise offline("The lyrics service") from error
        except (requests.RequestException, ValueError) as error:
            raise OnlineError("youtube", "The lyrics service isn't answering right now. Try again later.") from error


def parse_lrc(source: str) -> list[list[Any]]:
    """`[mm:ss.xx]words` lines, in order of time. A line may have several times when it is repeated."""
    lines = []
    for line in source.splitlines():
        times = _TIME.findall(line)
        words = " ".join(_WORD_TIME.sub("", _TIME.sub("", line)).split())
        lines += [[round(int(minutes) * 60 + float(seconds.replace(":", ".")), 2), words] for minutes, seconds in times]
    return sorted(lines, key=lambda line: line[0]) if any(words for _, words in lines) else []
