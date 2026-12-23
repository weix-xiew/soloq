"""Who may talk to the server: only the page that SoloQ opened itself.

Any website can send requests to 127.0.0.1, so every request needs the session cookie, our own Host
(against DNS rebinding) and, when the browser names one, our own Origin.
"""

from __future__ import annotations

import secrets
from urllib.parse import parse_qs

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HOST = "127.0.0.1"

_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' https: data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; "
        "media-src 'self' blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class Session:
    """One run of the server: its port and the secret that opens it."""

    def __init__(self, port: int, token: str | None = None) -> None:
        self.port = port
        self.host = f"{HOST}:{port}"
        self.origin = f"http://{self.host}"
        self.token = token or secrets.token_urlsafe(32)
        # Cookies ignore the port, so two servers in one browser would overwrite each other's.
        self.cookie = f"soloq_{port}"

    @property
    def url(self) -> str:
        """Opening this address signs the browser in."""
        return f"{self.origin}/?k={self.token}"

    def accepts(self, candidate: str | None) -> bool:
        return candidate is not None and secrets.compare_digest(candidate.encode(), self.token.encode())


class SessionGuard:
    """ASGI middleware; a plain one, because Starlette's helper class would buffer the event stream."""

    def __init__(self, app: ASGIApp, session: Session) -> None:
        self._app = app
        self._session = session

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            return await self._app(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(_HEADERS)
            await send(message)

        response = self._answer(HTTPConnection(scope)) or self._app
        await response(scope, receive, send_with_headers)

    def _answer(self, request: HTTPConnection) -> Response | None:
        """A redirect for signing in, a refusal, or None to let the request through."""
        session, path = self._session, request.scope["path"]
        if request.headers.get("host") != session.host:
            return self._refuse(path, "SoloQ only answers its own window.")
        if request.headers.get("origin", session.origin) != session.origin:
            return self._refuse(path, "SoloQ only answers its own window.")
        if path == "/" and (keys := parse_qs(request.scope["query_string"].decode("latin-1")).get("k")):
            if not session.accepts(keys[0]):
                return self._refuse(path, "This link is no longer valid. Start SoloQ again.")
            response = RedirectResponse("/", 303, {"Cache-Control": "no-store"})
            response.set_cookie(session.cookie, session.token, httponly=True, samesite="strict", path="/")
            return response
        if not session.accepts(request.cookies.get(session.cookie)):
            return self._refuse(path, "This session has ended. Start SoloQ again.")
        return None

    @staticmethod
    def _refuse(path: str, message: str) -> Response:
        if path.startswith("/api/"):
            return JSONResponse({"error": "invalid", "message": message}, 403)
        return PlainTextResponse(message, 403)
