"""The parts of yt-dlp SoloQ uses: listing a playlist, finding a channel, finding and fetching one audio stream.

yt_dlp is imported inside the functions: it is slow to load, and `updater.activate` must run first.
"""

from __future__ import annotations

import errno
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import OnlineError, Stopped, limited, offline
from .programs import locate

Progress = Callable[[float | None, float | None, float | None], None]  # fraction, bytes per second, seconds left


@dataclass(frozen=True, slots=True)
class Fetched:
    path: Path
    duration: float | None


@dataclass(frozen=True, slots=True)
class Source:
    """Where the audio of a video can be read for the next few hours."""

    url: str
    headers: dict[str, str]
    media_type: str


class _Silent:
    """yt-dlp logs between its steps, which is the only moment a lookup can be interrupted."""

    def __init__(self, checkpoint: Callable[[], None] = lambda: None) -> None:
        self._checkpoint = checkpoint

    def debug(self, message: str) -> None:
        self._checkpoint()

    info = warning = error = debug


def _options(cache: Path | None) -> dict[str, Any]:
    runtimes = {name: {"path": str(path)} for name in ("deno", "node") if (path := locate(name))}
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _Silent(),
        "socket_timeout": 20,
        "retries": 5,
        "fragment_retries": 5,
        "cachedir": str(cache) if cache else False,
        **({"js_runtimes": runtimes} if runtimes else {}),
    }


def list_playlist(playlist_id: str) -> dict[str, Any]:
    """Every entry of a YouTube playlist, without visiting the videos."""
    return _look_up(f"https://www.youtube.com/playlist?list={playlist_id}", {"extract_flat": "in_playlist"})


def channel_id(address: str) -> str | None:
    """The UC... id behind /@name, /c/name or /user/name."""
    info = _look_up(f"https://www.youtube.com/{address}", {"extract_flat": True, "playlist_items": "0"})
    return info.get("channel_id")


def captions(video_id: str) -> list[tuple[float, str]]:
    """What YouTube itself heard in a video: every word with its second. Empty when it has nothing."""
    import yt_dlp

    try:
        with yt_dlp.YoutubeDL({**_options(None), "skip_download": True, "retries": 1, "socket_timeout": 10}) as client:
            info = client.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False, process=False)
            tracks = info.get("automatic_captions") or {}
            spoken = next((tracks[name] for name in tracks if name.endswith("-orig")), [])  # the others are translations
            url = next((item["url"] for item in spoken if item.get("ext") == "json3"), None)
            events = json.loads(client.urlopen(url).read()).get("events", []) if url else []
    except Exception as error:
        raise explain(error) from error
    return [
        ((event.get("tStartMs", 0) + part.get("tOffsetMs", 0)) / 1000, part["utf8"].strip())
        for event in events for part in event.get("segs") or [] if part.get("utf8", "").strip()
    ]  # fmt: skip


def _look_up(url: str, extra: dict[str, Any]) -> dict[str, Any]:
    import yt_dlp

    try:
        with yt_dlp.YoutubeDL({**_options(None), "skip_download": True, **extra}) as client:
            info = client.extract_info(url, download=False)
            return {**info, "entries": list(info.get("entries") or [])}
    except Exception as error:
        raise explain(error) from error


def find_audio(video_id: str, cache: Path, *, m4a: bool = False) -> Source:
    """The best audio stream that a browser can play while it loads. `m4a` is the only kind Apple's player takes."""
    import yt_dlp

    live = False

    def refuse_live(info: dict[str, Any], *, incomplete: bool = False) -> None:
        nonlocal live
        if _is_live(info):
            live = True
            raise yt_dlp.utils.DownloadCancelled("live")  # the only kind of exception yt-dlp lets through

    def look_up(extra: dict[str, Any]) -> dict[str, Any]:
        options = {
            **_options(cache),
            "format": "bestaudio[ext=m4a][protocol=https]" if m4a else "bestaudio[protocol=https]/best[protocol=https]",
            "noplaylist": True,
            "match_filter": refuse_live,
            "socket_timeout": 10,
            "retries": 2,
            **extra,
        }
        with yt_dlp.YoutubeDL(options) as client:
            return client.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)

    try:
        try:
            info = look_up({"js_runtimes": {}})  # most songs don't need one, and start several seconds sooner
        except yt_dlp.utils.DownloadError as error:
            if not _options(None).get("js_runtimes") or explain(error).code == "offline":
                raise
            info = look_up({})
    except Exception as error:
        raise OnlineError("youtube", "SoloQ can't play live streams.") if live else explain(error) from error
    time.sleep(min(max(0.0, (info.get("available_at") or 0) - time.time()), 30))  # YouTube serves it only from then on
    kind = "video" if info.get("vcodec") not in (None, "none") else "audio"
    extension = {"m4a": "mp4"}.get(info["ext"], info["ext"])
    return Source(info["url"], dict(info.get("http_headers") or {}), f"{kind}/{extension}")


def _is_live(info: dict[str, Any]) -> bool:
    return bool(info.get("is_live")) or info.get("live_status") in ("is_live", "is_upcoming", "post_live")


def fetch_audio(
    video_id: str,
    folder: Path,
    cache: Path,
    on_progress: Progress,
    should_stop: Callable[[], bool],
    *,
    m4a: bool = False,
) -> Fetched:
    """Download the best audio stream as it is, or the best one Apple's players know. A `.part` file is continued."""
    import yt_dlp

    class Halt(yt_dlp.utils.DownloadCancelled):
        """The only exception yt-dlp lets through unchanged."""

        def __init__(self, reason: Exception) -> None:
            super().__init__(str(reason))
            self.reason = reason

    def checkpoint() -> None:
        if should_stop():
            raise Halt(Stopped())

    def refuse_live(info: dict[str, Any], *, incomplete: bool = False) -> None:
        checkpoint()
        if _is_live(info):
            raise Halt(OnlineError("youtube", "Live streams can't be downloaded. Try again after the stream has ended."))

    def report(state: dict[str, Any]) -> None:
        checkpoint()
        if state["status"] == "downloading":
            total = state.get("total_bytes") or state.get("total_bytes_estimate")
            fraction = min(state.get("downloaded_bytes", 0) / total, 1.0) if total else None
            on_progress(fraction, state.get("speed"), state.get("eta"))

    options = {
        **_options(cache),
        "logger": _Silent(checkpoint),
        "format": "bestaudio[ext=m4a][protocol=https]" if m4a else "bestaudio/best",
        **({"fixup": "never"} if m4a else {}),  # that would need FFmpeg
        "noplaylist": True,
        # The format is part of the name, so a partial file never continues with another stream.
        "outtmpl": str(folder / "source.%(format_id)s.%(ext)s").replace("\\", "/"),
        "match_filter": refuse_live,
        "progress_hooks": [report],
    }
    try:
        with yt_dlp.YoutubeDL(options) as client:
            info = client.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
            # YouTube serves a stream only a few seconds after the lookup. yt-dlp would sleep through that;
            # waiting here instead keeps pause and cancel working.
            ready = max(stream.get("available_at") or 0 for stream in info.get("requested_formats") or [info])
            while time.time() < ready:
                checkpoint()
                time.sleep(0.1)
            info = client.process_ie_result(info, download=True)
        return Fetched(Path(info["requested_downloads"][0]["filepath"]), info.get("duration"))
    except Halt as halt:
        raise halt.reason from None
    except Exception as error:
        raise explain(error) from error


# First match wins, so the specific reasons come before the general ones.
_REASONS: list[tuple[str, str]] = [
    (r"members[- ]only|join this channel|available to this channel's members", "This video is only for members of its channel."),
    (r"private video|video is private|playlist is private", "This is private on YouTube, so SoloQ can't open it."),
    (r"confirm your age|age[- ]restricted|inappropriate for some users", "YouTube only plays this video to signed-in adults."),
    (r"\bdrm\b", "This video is protected (DRM), so SoloQ can't open it."),
    (r"(available|blocked).{0,30} in your (country|location|region)|geo.?restrict", "This video isn't available in your country."),
    (r"copyright|has been removed|been terminated|no longer available|account .{0,30}(closed|deleted)", "This video was removed from YouTube."),
    (r"premieres? in|will begin|live event|not started", "This video hasn't premiered yet. Try again after it has."),
    (r"playlist does not exist|channel .{0,40}not exist|http error 404", "This doesn't exist on YouTube. Check the link."),
    (r"payment|purchase|\brent(al)?\b|premium", "This video needs a purchase or a paid YouTube membership."),
    (r"requested format|no video formats|only images", "YouTube didn't offer any audio for this video. Updating the download engine in Settings may help."),
    (r"video (is )?unavailable|is(n't| not) available", "This video isn't available on YouTube."),
]  # fmt: skip
_LIMITED = re.compile(r"not a bot|http error 429|too many requests|rate.?limit|try again later")
_NETWORK = re.compile(
    r"getaddrinfo|name resolution|timed? ?out|connection (reset|aborted|refused|broken)|unable to connect"
    r"|network is unreachable|failed to establish|remote end closed|incomplete ?read|ssl: "
)


def explain(error: BaseException) -> OnlineError:
    """Put a yt-dlp failure into words a listener understands."""
    if isinstance(error, OnlineError):
        return error
    chain = _causes(error)
    if any(isinstance(e, OSError) and e.errno == errno.ENOSPC for e in chain):
        return OnlineError("invalid", "There isn't enough space on this disk.")
    said = " ".join(str(e) for e in chain).replace("’", "'").lower()
    if _LIMITED.search(said):
        return limited()
    for pattern, message in _REASONS:
        if re.search(pattern, said):
            return OnlineError("youtube", message)
    if any(type(e).__name__ in ("TransportError", "IncompleteRead", "SSLError", "ProxyError") for e in chain) or _NETWORK.search(said):
        return offline()
    if re.search(r"http error (403|5\d\d)", said):
        return OnlineError("youtube", "YouTube refused to send this song. Try again later, or update the download engine in Settings.", temporary=True)
    return OnlineError("youtube", "YouTube didn't deliver this video. Updating the download engine in Settings may help.")


def _causes(error: BaseException) -> list[BaseException]:
    """yt-dlp wraps the real reason in `exc_info` and `cause`."""
    found: list[BaseException] = []
    waiting: list[Any] = [error]
    while waiting:
        current = waiting.pop(0)
        if not isinstance(current, BaseException) or current in found:
            continue
        found.append(current)
        waiting += [(getattr(current, "exc_info", None) or (None, None))[1], getattr(current, "cause", None), current.__cause__]
    return found
