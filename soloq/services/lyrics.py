"""Lyrics with the time of every line, and of every word where someone knows it.

They come from YouTube Music, from LRCLIB, an open collection without accounts, and from the captions YouTube makes
by listening. What was found is kept in the database, so it is there offline and nobody is asked twice.

A line is `[start, text, end, words]`; `words` are `[start, word]`. Whatever isn't known is None.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Iterator
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any

import requests

from ..core import text
from . import ytdlp
from .errors import OnlineError, offline

if TYPE_CHECKING:
    from ..data.history import History
    from .ytmusic import YouTubeMusic

Json = dict[str, Any]
Line = list[Any]
Spoken = list[tuple[float, str]]

_LRCLIB = "https://lrclib.net/api"
_TIMEOUT_SECONDS = 8
_DAY = 86400
_KEEP_PLAIN, _KEEP_NOTHING = 30 * _DAY, 3 * _DAY  # someone may add the times, or the lyrics, later
_SAME_LENGTH = 3  # seconds two recordings may differ and still be sung at the same time
_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_WORD_TIME = re.compile(r"<(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)>")
_FASTER = re.compile(r"\b(sped|speed|nightcore)\b", re.IGNORECASE)
_SLOWER = re.compile(r"\bslowed\b", re.IGNORECASE)
_AND = re.compile(r",|&|\sx\s")
_SAME_SOUND = 2  # seconds; two uploads of one recording
_UPLOADS = 2
_REST = 15 * 60  # seconds without captions after YouTube refused them
_TOLD_APART = 3  # words in a title that is unlikely to belong to two songs
_NOTHING: Json = {"synced": False, "lines": [], "source": None}


def lyrics_name(video_id: str) -> str:
    """Where the cache table keeps the lyrics of a song."""
    return f"lyrics2:{video_id}"


class Lyrics:
    def __init__(self, yt: YouTubeMusic, history: History, captions: Callable[[str], Spoken] = ytdlp.captions) -> None:
        """`yt` must not be used by anyone else: asking for lyrics turns it into a phone for a moment."""
        self._yt = yt
        self._history = history
        self._captions = captions
        self._lock = threading.Lock()
        self._refused: tuple[float, OnlineError] | None = None  # until when YouTube wants no questions about captions
        self._session = requests.Session()
        self._session.headers["User-Agent"] = "SoloQ"

    def get(self, video_id: str, title: str, artists: list[str], duration: float | None) -> Json:
        """`{synced, exact, lines, source}`; no lines when nobody knows the lyrics.

        `exact` tells whether the words have their own times; None when `words` hasn't looked for them yet.
        """
        name = lyrics_name(video_id)
        value, created = self._history.cached(name) or (None, 0)
        if value and (value["synced"] or time.time() - created < (_KEEP_PLAIN if value["lines"] else _KEEP_NOTHING)):
            return value
        with self._lock:
            found, failure = self._look(video_id, title, artists, duration)
        if not failure:
            self._history.store(name, found)
        elif not found["lines"]:
            if value:
                return value
            raise failure
        return found  # with a failure not kept: something better may be found the next time

    def words(self, video_id: str, title: str, artists: list[str], duration: float | None) -> Json:
        """The same lyrics after looking for the time of every word."""
        found = self.get(video_id, title, artists, duration)
        if not found["synced"] or found["exact"] is not None:
            return found
        lines = timed_words(found["lines"], self._listen(video_id))
        found = {**found, "lines": lines, "exact": any(line[3] for line in lines)}
        self._history.store(lyrics_name(video_id), found)
        return found

    def _look(self, video_id: str, title: str, artists: list[str], duration: float | None) -> tuple[Json, OnlineError | None]:
        """The best of all sources, the quickest and most reliable first. Ends at the first one with times."""
        plain: Json | None = None
        failure: OnlineError | None = None
        sources = self._sources(video_id, title, artists, duration)
        while True:
            try:
                found = next(sources, _NOTHING)
            except OnlineError as error:  # from finding out where else to look
                failure = failure or error
                break
            if found is _NOTHING:
                break
            try:
                found = found()
            except OnlineError as error:
                failure = failure if error.code == "not_found" else error
                continue
            if found and found["synced"]:
                return _finished(found), None
            plain = plain or found
        try:
            for id in self._same_sound(video_id, title, artists, duration):
                spoken = self._listen(id)
                if found := timed_lines(plain, spoken) if plain else heard(spoken, title, duration):
                    return _finished(found), None
        except OnlineError as error:
            failure = failure or error
        return _finished(plain), failure

    def _same_sound(self, video_id: str, title: str, artists: list[str], duration: float | None) -> Iterator[str]:
        """This video and then a few others with the same recording, for their captions."""
        yield video_id
        song, names = _song(title, artists)
        if song and names and duration:
            same = [other["videoId"] for other in self._yt.uploads(song, names) if abs((other["duration"] or 0) - duration) <= _SAME_SOUND]
            yield from [id for id in same if id != video_id][:_UPLOADS]

    def _listen(self, video_id: str) -> Spoken:
        if self._refused and time.monotonic() < self._refused[0]:
            raise self._refused[1]
        try:
            return self._captions(video_id)
        except OnlineError as error:
            if error.limited:
                self._refused = time.monotonic() + _REST, error
            if error.limited or error.temporary or error.code == "offline":
                raise
            return []  # a private or deleted video won't get captions later either

    def _sources(self, video_id: str, title: str, artists: list[str], duration: float | None) -> Iterator[Callable[[], Json | None]]:
        yield lambda: self._yt.lyrics(video_id)
        song, names = _song(title, artists)
        if not song or not names:
            return
        version = text.is_version(title)
        ratio = "faster" if _FASTER.search(title) else "slower" if _SLOWER.search(title) else None
        for name in names[:3]:
            yield lambda name=name: self._lrclib(song, [name], duration, {"artist_name": name}, version, ratio)
        yield lambda: self._lrclib(song, names, duration, {}, version, ratio)
        if version:
            return
        for other in self._yt.recordings(song, names):
            if other["videoId"] != video_id and duration and abs((other["duration"] or 0) - duration) <= _SAME_LENGTH:
                yield lambda other=other: self._yt.lyrics(other["videoId"])
                return

    def _lrclib(self, song: str, names: list[str], duration: float | None, query: Json, version: bool, ratio: str | None) -> Json | None:
        found = self._ask("search", {"track_name": song, **query})
        keys = [key for name in names if (key := text.key(name))]
        same = text.key(song)
        plain: Json | None = None
        for item in found if isinstance(found, list) else []:
            if text.key(text.plain_title(item.get("trackName") or "")) != same:
                continue
            by = f" {text.key(item.get('artistName') or '')} "
            # A remix by a fan carries the fan's name; a long enough title still tells which song it was made from.
            if not any(f" {key} " in by for key in keys) and not (version and len(same.split()) >= _TOLD_APART):
                continue
            length = item.get("duration") or 0
            timed = parse_lrc(item.get("syncedLyrics") or "")
            if timed and duration and length:
                if abs(length - duration) <= _SAME_LENGTH:
                    return {"synced": True, "lines": timed, "source": "LRCLIB"}
                pace = duration / length
                if (ratio == "faster" and 0.6 < pace < 0.97) or (ratio == "slower" and 1.03 < pace < 1.7):
                    return {"synced": True, "lines": _stretched(timed, pace), "source": "LRCLIB"}
            if not plain and (words := (item.get("plainLyrics") or "").strip()):
                plain = {"synced": False, "lines": [[None, line.strip(), None, None] for line in words.splitlines()], "source": "LRCLIB"}
        return plain

    def _ask(self, path: str, query: Json) -> Any:
        try:
            answer = self._session.get(f"{_LRCLIB}/{path}", params=query, timeout=_TIMEOUT_SECONDS)
            if answer.status_code == 429:
                raise OnlineError("youtube", "The lyrics service has too many questions right now. Try again in a minute.")
            answer.raise_for_status()
            return answer.json()
        except (requests.ConnectionError, requests.Timeout) as error:
            raise offline("The lyrics service") from error
        except (requests.RequestException, ValueError) as error:
            raise OnlineError("youtube", "The lyrics service isn't answering right now. Try again later.") from error


def _song(title: str, artists: list[str]) -> tuple[str, list[str]]:
    """The bare name of the song and everyone who sings it."""
    names = [part.strip() for name in artists for part in _AND.split(name)]
    song = text.plain_title(title)
    if " - " in song:  # the title of a video, "Artist - Song"
        by, song = (part.strip() for part in song.split(" - ", 1))
        names = [*(part.strip() for part in _AND.split(by)), *names]
    return song, [*dict.fromkeys(filter(None, names))]


def _finished(found: Json | None) -> Json:
    found = found or _NOTHING
    exact = any(line[3] for line in found["lines"]) or None
    return {**found, "exact": exact}


def _stretched(lines: list[Line], pace: float) -> list[Line]:
    move = lambda at: None if at is None else round(at * pace, 2)  # noqa: E731
    return [[move(start), words, move(end), [[move(at), word] for at, word in parts] if parts else None] for start, words, end, parts in lines]


# -- LRC files ---------------------------------------------------------------


def _seconds(minutes: str, seconds: str) -> float:
    return round(int(minutes) * 60 + float(seconds.replace(":", ".")), 2)


def parse_lrc(source: str) -> list[Line]:
    """`[mm:ss.xx]words` lines, in order of time. A line may have several times when it is repeated.

    Some files also have `<mm:ss.xx>` before every word.
    """
    lines: list[Line] = []
    for line in source.splitlines():
        times = [_seconds(*found) for found in _TIME.findall(line)]
        rest = _TIME.sub("", line)
        words = " ".join(_WORD_TIME.sub(" ", rest).split())
        parts, end = _parse_words(rest) if len(times) == 1 else (None, None)
        lines += [[at, words, end, parts] for at in times]
    return sorted(lines, key=lambda line: line[0]) if any(line[1] for line in lines) else []


def _parse_words(line: str) -> tuple[list[Any] | None, float | None]:
    marks = list(_WORD_TIME.finditer(line))
    if not marks or line[: marks[0].start()].strip():
        return None, None
    parts = []
    for mark, following in zip(marks, [*marks[1:], None], strict=True):
        word = line[mark.end() : following.start() if following else None].strip()
        if word:
            parts.append([_seconds(*mark.groups()), word])
    if not parts:
        return None, None
    last = marks[-1]
    return parts, _seconds(*last.groups()) if not line[last.end() :].strip() else None


# -- what YouTube heard ------------------------------------------------------


def _sung(spoken: Spoken) -> Spoken:
    """Without "[Music]", "♪" and ">>"."""
    words = ((at, re.sub(r"\[[^\]]*\]|[♪♫]|>>", " ", part)) for at, part in spoken)
    return [(at, " ".join(part.split())) for at, part in words if part.strip()]


def _foreign(title: str, words: str) -> bool:
    """A Russian title over words in Latin letters: YouTube guessed the wrong language and wrote nonsense."""
    cyrillic = lambda value: len(re.findall(r"[а-яё]", value.casefold()))  # noqa: E731
    letters = lambda value: sum(map(str.isalpha, value)) or 1  # noqa: E731
    return cyrillic(title) / letters(title) > 0.5 and cyrillic(words) / letters(words) < 0.5


def heard(spoken: Spoken, title: str, duration: float | None) -> Json | None:
    """Lyrics made of the captions alone, or None when YouTube clearly didn't understand the song."""
    words = _sung(spoken)
    keys = [text.key(word) for _, word in words]
    enough = max(25.0, 0.4 * (duration or 0))
    if len(words) < enough or len(set(keys)) < max(15, len(keys) * 0.15) or _foreign(title, " ".join(word for _, word in words)):
        return None
    lines: list[Line] = []
    for at, word in words:
        line = lines[-1] if lines else None
        pause = at - line[3][-1][0] if line else 0
        if not line or pause > 1.4 or len(line[3]) >= 9 or (len(line[3]) >= 4 and (pause > 0.75 or line[3][-1][1][-1] in ".,!?")):
            lines.append([at, "", None, [[at, word]]])
        else:
            line[3].append([at, word])
    for line in lines:
        line[1] = " ".join(word for _, word in line[3])
    return {"synced": True, "lines": _with_pauses(lines), "source": "Written by YouTube, may have mistakes"}


def _with_pauses(lines: list[Line]) -> list[Line]:
    """An empty line where nobody sings for a while."""
    result: list[Line] = []
    for line, following in zip(lines, [*lines[1:], None], strict=True):
        last = line[3][-1][0] if line[3] else line[0]
        gap = following[0] - last if following else 0
        line[2] = round(min(last + 1.2, following[0]) if following else last + 1.2, 2)
        result.append(line)
        if gap > 7:
            result.append([line[2], "", None, None])
    return result


def _matches(words: list[str], spoken: Spoken) -> dict[int, float]:
    """Position of a written word -> the second it was heard."""
    ours = [text.key(word) for word in words]
    theirs = [(at, key) for at, part in _sung(spoken) for word in part.split() if (key := text.key(word))]
    blocks = SequenceMatcher(None, ours, [key for _, key in theirs], autojunk=False).get_matching_blocks()
    return {block.a + i: theirs[block.b + i][0] for block in blocks for i in range(block.size)}


def timed_words(lines: list[Line], spoken: Spoken) -> list[Line]:
    """Gives the words of timed lines the seconds YouTube heard them, where the two agree on most of a line."""
    words = [(number, word) for number, line in enumerate(lines) for word in line[1].split()]
    known = _matches([word for _, word in words], spoken)
    result = [[*line] for line in lines]
    place = 0
    for number, line in enumerate(result):
        own = line[1].split()
        following = next((other[0] for other in lines[number + 1 :]), line[0] + 8)
        end = line[2] or following
        times = [known.get(place + i) for i in range(len(own))]
        place += len(own)
        times = [at if at is not None and line[0] - 0.6 <= at <= end + 0.3 else None for at in times]
        if line[3] is None and own and sum(at is not None for at in times) >= max(1, len(own) * 0.6):
            line[3] = [[at, word] for at, word in zip(_filled(times, line[0], end), own, strict=True)]
    return result


def _filled(times: list[float | None], start: float, end: float) -> list[float]:
    """Words that weren't heard go evenly between their neighbours. Never backwards."""
    result: list[float] = []
    for i, at in enumerate(times):
        before = result[-1] if result else min(start, next((t for t in times if t is not None), start))
        if at is None:
            j = next((j for j in range(i, len(times)) if times[j] is not None), len(times))
            until = times[j] if j < len(times) else max(end, before)
            at = before if i == 0 else before + (until - before) / (j - i + 1)
        result.append(round(max(before, at), 2))
    return result


def timed_lines(plain: Json, spoken: Spoken) -> Json | None:
    """Turns lyrics without times into timed ones, when YouTube heard enough of them."""
    lines = [line for line in plain["lines"] if line[1]]
    words = [(number, word) for number, line in enumerate(lines) for word in line[1].split()]
    known = _matches([word for _, word in words], spoken)
    if not words or len(known) < len(words) * 0.5:
        return None
    first: dict[int, float] = {}
    last = -1.0
    for place, at in sorted(known.items()):
        if at >= last:
            first.setdefault(words[place][0], at)
            last = at
    if len(first) < len(lines) * 0.7:
        return None
    ends = spoken[-1][0] + 3
    starts = _filled([first.get(number) for number in range(len(lines))], 0, ends)
    timed = [[start, line[1], None, None] for start, line in zip(starts, lines, strict=True)]
    return {"synced": True, "lines": timed_words(timed, spoken), "source": plain["source"]}
