"""Validation of request data. Every function returns the cleaned value or raises ApiError("invalid")."""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Any

from .errors import ApiError
from .http import MAX_ID

MAX_NAME = 200
_YOUTUBE_ID = re.compile(r"[\w-]{1,128}", re.ASCII)
_VIDEO_ID = re.compile(r"[\w-]{11}", re.ASCII)


def fields(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise ApiError("invalid", "Expected a JSON object.")
    return body


def ids(body: Any, field: str = "ids") -> list[int]:
    """A list of row ids, without repeats and in the given order."""
    value = fields(body).get(field)
    if not isinstance(value, list) or not all(type(i) is int and 0 < i <= MAX_ID for i in value):
        raise ApiError("invalid", f"“{field}” must be a list of ids.")
    return list(dict.fromkeys(value))


def boolean(body: Any, field: str) -> bool:
    value = fields(body).get(field)
    if not isinstance(value, bool):
        raise ApiError("invalid", f"“{field}” must be true or false.")
    return value


def name(value: Any, what: str = "The name", limit: int = MAX_NAME) -> str:
    if not isinstance(value, str):
        raise ApiError("invalid", f"{what} must be text.")
    value = " ".join(value.split())
    if not value:
        raise ApiError("invalid", f"{what} can't be empty.")
    if len(value) > limit:
        raise ApiError("invalid", f"{what} can have at most {limit} characters.")
    return value


def choice(value: Any, options: Collection[str], what: str) -> str:
    if not isinstance(value, str) or value not in options:
        raise ApiError("invalid", f"{what} must be one of: {', '.join(options)}.")
    return value


def youtube_id(value: Any) -> str:
    if not isinstance(value, str) or not _YOUTUBE_ID.fullmatch(value):
        raise ApiError("invalid", "This is not a YouTube id.")
    return value


def video_id(value: Any) -> str:
    if not isinstance(value, str) or not _VIDEO_ID.fullmatch(value):
        raise ApiError("invalid", "This is not the id of a YouTube video.")
    return value


def online_tracks(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ApiError("invalid", "Choose at least one song to download.")
    return [_online_track(item) for item in value]


def _online_track(value: Any) -> dict[str, Any]:
    """Keep only the fields of an OnlineTrack. The titles are YouTube's, so odd ones are tidied, not refused."""
    if not isinstance(value, dict) or not isinstance(value.get("videoId"), str) or not _VIDEO_ID.fullmatch(value["videoId"]):
        raise ApiError("invalid", "One of the songs has no valid YouTube id.")
    album = _reference(value.get("album"))
    artists = value.get("artists")
    thumb = value.get("thumb")
    return {
        "videoId": value["videoId"],
        "title": _label(value.get("title")),
        "artists": [a for a in map(_reference, artists if isinstance(artists, list) else []) if a],
        "album": album,
        "duration": _number(value.get("duration")),
        "thumb": thumb if isinstance(thumb, str) and thumb.startswith("https://") else None,
        "available": value.get("available") is not False,
        "explicit": value.get("explicit") is True,
        "year": value.get("year") if isinstance(value.get("year"), str) else _number(value.get("year")),
        "trackNo": _number(value.get("trackNo")),
    }


def _reference(value: Any) -> dict[str, Any] | None:
    """An artist or album: `{name, id}`, or None without a name."""
    if not isinstance(value, dict) or not (label := _label(value.get("name"))):
        return None
    ref = value.get("id")
    return {"name": label, "id": ref if isinstance(ref, str) and _YOUTUBE_ID.fullmatch(ref) else None}


def _label(value: Any) -> str:
    return " ".join(value.split())[:500] if isinstance(value, str) else ""


def _number(value: Any) -> int | float | None:
    return value if type(value) in (int, float) and 0 <= value <= MAX_ID else None
