"""Puts the routes together."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response

from ..core.paths import STATIC_DIR
from . import appearance, downloads, events, handheld, library, media, online, phone, playlists, static, system, updates
from .http import error_response
from .security import Session, SessionGuard
from .shell import Shell

if TYPE_CHECKING:
    from ..container import Services


def create_app(
    services: Services, session: Session | None, shell: Shell, static_dir: Path = STATIC_DIR
) -> Starlette:
    """Without a session anyone may ask: only for `embedded`, where no other program can."""
    link = phone.PhoneLink(services)

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        services.events.attach(asyncio.get_running_loop())
        await run_in_threadpool(link.start)
        try:
            yield
        finally:
            await run_in_threadpool(link.stop)

    async def on_error(request: Request, error: Exception) -> Response:
        return error_response(error)

    return Starlette(
        routes=[
            *system.routes(services, shell),
            *appearance.routes(services, shell),
            *events.routes(services.events),
            *library.routes(services, shell),
            *playlists.routes(services),
            *online.routes(services),
            *downloads.routes(services),
            *media.routes(services),
            *updates.routes(services),
            *phone.routes(link),
            *(handheld.routes(services) if session is None else []),
            *static.routes(static_dir),
        ],
        middleware=[Middleware(SessionGuard, session=session)] if session else [],
        exception_handlers={HTTPException: on_error},
        lifespan=lifespan,
    )
