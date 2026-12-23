"""The compiled user interface."""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, Response
from starlette.routing import BaseRoute, Mount, Route
from starlette.staticfiles import StaticFiles

# Windows reads these from the registry, where other programs sometimes break them;
# with "nosniff" a wrong type for scripts would leave the window empty.
for _type, _suffix in (
    ("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"), ("font/woff2", ".woff2"),
):
    mimetypes.add_type(_type, _suffix)

_NOT_BUILT = """<!doctype html><meta charset="utf-8"><title>SoloQ</title>
<body style="margin:20vh auto;max-width:32rem;padding:0 2rem;background:#100e0b;color:#fbf3e6;font:16px/1.6 system-ui">
<h1 style="font-size:1.4rem">The interface has not been built yet</h1>
<p>Run <code>npm install</code> and <code>npm run build</code> in the <code>web</code> folder, then reload this page.</p>"""


class _Files(StaticFiles):
    def file_response(self, full_path: str | os.PathLike[str], *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(full_path, *args, **kwargs)
        # Vite puts a hash of the content into the names of everything in assets/.
        hashed = Path(full_path).parent.name == "assets"
        response.headers["Cache-Control"] = "private, max-age=31536000, immutable" if hashed else "no-cache"
        return response


def routes(folder: Path) -> list[BaseRoute]:
    def index(request: Request) -> Response:
        page = folder / "index.html"
        if not page.is_file():
            return HTMLResponse(_NOT_BUILT, 503, {"Cache-Control": "no-store"})
        return FileResponse(page, media_type="text/html", headers={"Cache-Control": "no-cache"})

    found: list[BaseRoute] = [Route("/", index)]
    if folder.is_dir():
        found.append(Mount("/", _Files(directory=folder)))
    return found
