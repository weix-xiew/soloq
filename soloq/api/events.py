"""The server-sent event stream behind /api/events."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import aclosing

from starlette.requests import Request
from starlette.responses import StreamingResponse
from starlette.routing import Route

from ..core.events import EventHub

# Published once at the end, so that open streams finish instead of holding up the shutdown.
CLOSING = "closing"


def routes(events: EventHub) -> list[Route]:
    async def stream(request: Request) -> StreamingResponse:
        return StreamingResponse(
            _until_closing(events), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    return [Route("/api/events", stream, methods=["GET"])]


async def _until_closing(events: EventHub) -> AsyncIterator[str]:
    async with aclosing(events.stream()) as messages:
        async for message in messages:
            if message.startswith(f"event: {CLOSING}\n"):
                return
            yield message
