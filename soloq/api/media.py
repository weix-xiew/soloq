"""Audio files and cover images."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from starlette.datastructures import MutableHeaders
from starlette.responses import FileResponse, Response
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from ..services import files
from . import check
from .errors import ApiError
from .http import Call, route

if TYPE_CHECKING:
    from ..container import Services

_COVER_ID = re.compile(r"[0-9a-f]{1,64}")
_OPEN_RANGE = re.compile(r"bytes=(\d{1,15})-")
_RANGE = re.compile(r"bytes=(\d{1,15})-(\d{0,15})")
_PIECE = 2 * 1024 * 1024


class AudioResponse(FileResponse):
    """Answers "from here to the end" with one piece; the player asks for the next one when it needs it.

    A single long answer would stay open for as long as the song plays, occupying one of the browser's six
    connections and keeping the file locked against deleting and moving.
    """

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = MutableHeaders(scope=scope)
        if match := _OPEN_RANGE.fullmatch(headers.get("range", "")):
            start = int(match[1])
            headers["range"] = f"bytes={start}-{start + _PIECE - 1}"
        await super().__call__(scope, receive, send)


def routes(services: Services) -> list[Route]:
    library = services.library

    def media(call: Call) -> FileResponse:
        path = library.path(call.id)
        if path is None:
            raise ApiError("not_found", "This song is no longer in your library.")
        if not path.is_file():
            library.set_missing([(call.id, True)])
            services.events.publish("library", library.bundle([call.id]))
            raise ApiError("not_found", "The file of this song is missing. You can download it again.")
        return AudioResponse(path, media_type=files.media_type(path), headers={"Cache-Control": "no-store"})

    def online(call: Call) -> Response:
        """A song that isn't downloaded, one piece at a time."""
        video_id = check.video_id(call.params["video_id"])
        wanted = _RANGE.fullmatch(call.headers.get("range", "bytes=0-"))
        if not wanted:
            raise ApiError("invalid", "This range can't be delivered.")
        piece = services.streams.read(video_id, int(wanted[1]), int(wanted[2]) if wanted[2] else None)
        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
            "Content-Range": f"bytes {piece.start}-{piece.start + len(piece.data) - 1}/{piece.total}",
        }
        return Response(piece.data, 206, headers, piece.media_type)

    def cover(call: Call) -> FileResponse:
        cover_id = call.params["cover_id"]
        path = services.covers.path(cover_id, small="s" in call.query) if _COVER_ID.fullmatch(cover_id) else None
        if path is None:
            raise ApiError("not_found", "There is no such cover.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000, immutable"})

    return [
        route("GET", "/media/{id:int}", media),
        route("GET", "/media/online/{video_id}", online),
        route("GET", "/covers/{cover_id}", cover),
    ]
