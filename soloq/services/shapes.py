"""Turns raw ytmusicapi answers into the shapes the UI and the downloader use."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

Json = dict[str, Any]

VIDEO_ID = re.compile(r"[\w-]{11}", re.ASCII)
_AUDIO_CREDITS = re.compile(r"MPTC([\w-]{11})", re.ASCII)


def is_google_image(url: str | None) -> bool:
    host = (urlsplit(url or "").hostname or "").lower()
    return host.endswith((".googleusercontent.com", ".ggpht.com"))


def sized(url: str, size: int = 544) -> str:
    """Google's image server crops to a square and scales on request; other hosts do not."""
    return f"{url.split('=', 1)[0]}=w{size}-h{size}-p-l90-rj" if is_google_image(url) else url


def thumb(images: Any) -> str | None:
    if isinstance(images, dict):
        images = images.get("thumbnails")
    images = [image for image in images or [] if image.get("url")]
    if not images:
        return None
    return sized(max(images, key=lambda image: image.get("width") or 0)["url"])


def people(raw: Any) -> list[Json]:
    """Artists or authors arrive as a list of objects, one object or a plain string."""
    if isinstance(raw, (str, dict)):
        raw = [raw]
    found = [{"name": p, "id": None} if isinstance(p, str) else {"name": p.get("name"), "id": p.get("id")} for p in raw or []]
    return [p for p in found if p["name"]]


def names(raw: Any) -> str | None:
    return ", ".join(p["name"] for p in people(raw)) or None


def seconds(raw: Json) -> int | None:
    if raw.get("duration_seconds"):
        return int(raw["duration_seconds"])
    parts = str(raw.get("duration") or raw.get("length") or "").split(":")
    if not all(part.isdigit() for part in parts):
        return None
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    return total or None


def number(value: Any) -> int | None:
    digits = re.sub(r"\D", "", str(value or ""))
    return int(digits) if digits else None


def track(raw: Json, *, album: Json | None = None) -> Json:
    """OnlineTrack. `album` is the page the track was listed on, already in its own shape."""
    video_id = raw.get("videoId")
    own_album = raw.get("album")
    if album:
        in_album = {"name": album["title"], "id": album["id"]}
        audio = _AUDIO_CREDITS.fullmatch(raw.get("creditsBrowseId") or "")
        if audio and raw.get("videoType") == "MUSIC_VIDEO_TYPE_OMV":
            video_id = audio[1]
    elif isinstance(own_album, dict) and own_album.get("name"):
        in_album = {"name": own_album["name"], "id": own_album.get("id")}
    else:
        in_album = None
    return {
        "videoId": video_id,
        "title": raw.get("title") or "",
        "artists": people(raw.get("artists")) or (album["artists"] if album else []),
        "album": in_album,
        "duration": seconds(raw),
        "thumb": thumb(raw.get("thumbnails") or raw.get("thumbnail")) or (album["thumb"] if album else None),
        "available": bool(video_id) and raw.get("isAvailable", True) is not False,
        "explicit": bool(raw.get("isExplicit")),
        "year": number(raw.get("year")) or (album["year"] if album else None),
        "trackNo": raw.get("trackNumber") if album else None,
    }


def album(raw: Json, *, artists: Sequence[Json] = (), kind: str = "Album") -> Json:
    return {
        "id": raw.get("browseId"),
        "title": raw.get("title") or "",
        "artists": people(raw.get("artists")) or list(artists),
        "year": number(raw.get("year")),
        "type": raw.get("type") or kind,
        "thumb": thumb(raw.get("thumbnails")),
    }


def artist(raw: Json) -> Json:
    audience = raw.get("subscribers")
    return {
        "id": raw.get("browseId"),
        "name": raw.get("artist") or raw.get("title") or names(raw.get("artists")) or "",
        "thumb": thumb(raw.get("thumbnails")),
        "subtitle": f"{audience} subscribers" if audience else "Artist",
    }


def playlist(raw: Json) -> Json:
    return {
        "id": (raw.get("browseId") or raw.get("playlistId") or "").removeprefix("VL"),
        "title": raw.get("title") or "",
        "author": names(raw.get("author")),
        "count": number(raw.get("itemCount") or raw.get("count")),
        "thumb": thumb(raw.get("thumbnails")),
    }
