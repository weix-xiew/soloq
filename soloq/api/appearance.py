"""The user's own background picture, and what the look means for the native window."""

from __future__ import annotations

import io
import os
import re
import threading
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from starlette.responses import FileResponse
from starlette.routing import Route

from . import check
from .errors import ApiError
from .http import Call, route
from .shell import Look, Shell

if TYPE_CHECKING:
    from PIL import Image

    from ..container import Services

MAX_SIDE = 2560
_MAX_PIXELS = 80_000_000
_COLOUR = re.compile(r"#[0-9a-f]{6}")


def routes(services: Services, shell: Shell) -> list[Route]:
    lock = threading.Lock()

    def file() -> Path:
        return services.paths.root / "wallpaper.jpg"

    def state(call: Call | None = None) -> dict[str, Any]:
        """`picture` changes with the picture, so it can be part of an address that is cached for good."""
        try:
            return {"picture": f"{file().stat().st_mtime_ns:x}"}
        except FileNotFoundError:
            return {"picture": None}

    def save(call: Call) -> dict[str, Any]:
        from PIL import Image

        image = _open(call.body)
        image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        partial = file().with_name(f"wallpaper.{uuid.uuid4().hex}.tmp")
        try:
            image.save(partial, "JPEG", quality=88, optimize=True, progressive=True)
            with lock:
                os.replace(partial, file())
        finally:
            partial.unlink(missing_ok=True)
        return state()

    def remove(call: Call) -> None:
        with lock:
            file().unlink(missing_ok=True)

    def picture(call: Call) -> FileResponse:
        if not file().is_file():
            raise ApiError("not_found", "There is no background picture.")
        return FileResponse(file(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000, immutable"})

    def look(call: Call) -> None:
        body = check.fields(call.body)
        colour, zoom = body.get("color"), body.get("zoom")
        if not isinstance(colour, str) or not _COLOUR.fullmatch(colour):
            raise ApiError("invalid", "“color” must look like #1a2b3c.")
        if type(zoom) is not int or not 80 <= zoom <= 130:
            raise ApiError("invalid", "“zoom” must be a whole number from 80 to 130.")
        shell.look(Look(colour, check.boolean(body, "dark"), zoom))

    return [
        route("GET", "/api/appearance", state),
        route("PUT", "/api/appearance/picture", save, raw=True),
        route("DELETE", "/api/appearance/picture", remove),
        route("GET", "/wallpaper", picture),
        route("POST", "/api/window/look", look),
    ]


def _open(data: bytes) -> Image.Image:
    from PIL import Image, ImageOps, UnidentifiedImageError  # only on computers: Android has no Pillow

    unreadable = ApiError("invalid", "SoloQ can't read this image. Use a JPEG, PNG or WebP file.")
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > _MAX_PIXELS:
            raise ApiError("invalid", "This image has too many pixels. Use a smaller one.")
        image.draft("RGB", (MAX_SIDE, MAX_SIDE))  # lets a large JPEG be decoded at a fraction of its size
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            image = Image.alpha_composite(Image.new("RGBA", image.size, (18, 18, 20, 255)), image)
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise unreadable from error
