"""Understands pasted YouTube and YouTube Music links."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import parse_qs, urlsplit

from .errors import OnlineError
from .shapes import VIDEO_ID

if TYPE_CHECKING:
    from .ytmusic import YouTubeMusic

_HOSTS = {"youtube.com", "youtu.be", "youtube-nocookie.com"}
_SUBDOMAINS = {"", "www", "m", "music"}
_PLAYLIST_ID = re.compile(r"[\w-]{2,}", re.ASCII)
_CHANNEL_ID = re.compile(r"UC[\w-]{22}", re.ASCII)
_ALBUM_ID = re.compile(r"MPREb_[\w-]+", re.ASCII)
# Watch later, liked videos and "My mix" exist only for the signed-in owner.
_PERSONAL = re.compile(r"WL|LL|LM|RDMM.*")


@dataclass(frozen=True, slots=True)
class Link:
    kind: Literal["track", "playlist", "album", "artist", "channel"]  # channel: a name that still has to be looked up
    id: str
    playlist_id: str | None = None  # the playlist a video was opened from


def parse(text: str) -> Link | None:
    """The first YouTube link in the text, or None when there is none."""
    for word in (text or "").replace("&amp;", "&").split():
        link = _parse_address(word.strip("<>()[]\"',"))
        if link:
            return link
    return None


def _parse_address(address: str) -> Link | None:
    if re.match(r"/?watch\?", address):
        address = f"youtube.com/{address.lstrip('/')}"
    if not re.match(r"https?://", address, re.IGNORECASE):
        address = f"https://{address}"
    try:
        url = urlsplit(address)
        host = url.hostname or ""
    except ValueError:
        return None
    domain = next((d for d in _HOSTS if host == d or host.endswith(f".{d}")), None)
    if domain is None or host.removesuffix(domain).rstrip(".") not in _SUBDOMAINS:
        return None

    query = parse_qs(url.query)
    parts = [part for part in url.path.split("/") if part]
    playlist = _first(query, "list", _PLAYLIST_ID)
    if domain == "youtu.be":
        return _track(parts[0] if parts else "", playlist)
    match parts:
        case ["watch"]:
            video = _first(query, "v", VIDEO_ID)
            return _track(video, playlist) if video else _playlist(playlist)
        case ["embed", "videoseries"] | ["playlist"]:
            return _playlist(playlist)
        case ["watch" | "shorts" | "live" | "embed" | "v" | "e", video, *_]:
            return _track(video, playlist)
        case ["browse", id]:
            return _browse(id)
        case ["channel", id, *_]:
            return Link("artist", id) if _CHANNEL_ID.fullmatch(id) else None
        case ["c" | "user" as folder, name, *_]:
            return Link("channel", f"{folder}/{name}")
        case [name, *_] if name.startswith("@") and len(name) > 1:
            return Link("channel", name)
    return None


def _first(query: dict[str, list[str]], name: str, pattern: re.Pattern[str]) -> str | None:
    value = query.get(name, [""])[0]
    return value if pattern.fullmatch(value) else None


def _track(video: str, playlist: str | None) -> Link | None:
    if not VIDEO_ID.fullmatch(video):
        return None
    return Link("track", video, None if playlist and _PERSONAL.fullmatch(playlist) else playlist)


def _playlist(playlist: str | None) -> Link | None:
    return Link("playlist", playlist) if playlist else None


def _browse(id: str) -> Link | None:
    if _ALBUM_ID.fullmatch(id):
        return Link("album", id)
    if _CHANNEL_ID.fullmatch(id):
        return Link("artist", id)
    if id.startswith("VL") and _PLAYLIST_ID.fullmatch(id[2:]):
        return Link("playlist", id[2:])
    return None


def resolve(yt: YouTubeMusic, text: str) -> dict[str, Any]:
    """What a pasted link points to, in the shape of /api/yt/resolve."""
    link = parse(text)
    if link is None:
        raise OnlineError("invalid", "This isn't a YouTube link SoloQ can open. Paste a link to a video, playlist, album or artist.")
    if link.kind == "track":
        return {"kind": "track", "track": yt.track(link.id), "playlistId": link.playlist_id}
    if link.kind == "channel":
        return {"kind": "artist", "id": yt.channel_id(link.id)}
    if link.kind == "playlist":
        if _PERSONAL.fullmatch(link.id):
            raise OnlineError("invalid", "This list is personal to your YouTube account. Make it a public or unlisted playlist first.")
        if link.id.startswith("OLAK5uy_") and (album := yt.album_id(link.id)):
            return {"kind": "album", "id": album}
    return {"kind": link.kind, "id": link.id}
