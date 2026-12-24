"""The iPhone app copies the library over the home network from here.

A second small server, off until the user turns it on. It listens on the network, so it knows only the few addresses
below and answers nobody without the key from the QR code. The key itself never travels: the phone signs each request
with it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import logging
import secrets
import socket
import threading
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .. import __version__
from ..services import files
from . import check
from .errors import ApiError
from .http import Call, error_response, route
from .server import EVERYWHERE, Server

if TYPE_CHECKING:
    from ..container import Services

SIGNATURE = "x-soloq-sign"
_PORT = 48620  # to begin with; the one that was free is kept, because the phone remembers it
_MAX_BODY = 1024 * 1024
_MAX_PLAYS = 5000

log = logging.getLogger("soloq.phone")


def sign(key: str, method: str, target: str, body: bytes = b"") -> str:
    """What the phone sends along; `target` is the path with its query."""
    text = f"{method}\n{target}\n{hashlib.sha256(body).hexdigest()}"
    return hmac.new(_bytes(key), text.encode(), hashlib.sha256).hexdigest()


class PhoneLink:
    """Turns the server for the phone on and off, and knows what goes into the QR code."""

    def __init__(self, services: Services) -> None:
        self._services = services
        self._server: Server | None = None
        self._error: str | None = None
        self._seen: dict[str, Any] | None = None
        self._lock = threading.Lock()

    @property
    def _values(self) -> dict[str, Any]:
        return self._services.settings.private("phone") or {}

    def _save(self, **changes: Any) -> None:
        self._services.settings.set_private("phone", {**self._values, **changes})

    @property
    def key(self) -> str:
        return self._values.get("key", "")

    def start(self) -> None:
        """At the start of the app: on again if it was on."""
        if self._values.get("on"):
            self.turn_on()

    def stop(self) -> None:
        with self._lock:
            if self._server:
                self._server.stop()
                self._server = None

    def turn_on(self) -> None:
        with self._lock:
            if self._server:
                return
            values = self._values
            self._error = None
            if not values.get("key"):
                self._save(key=_new_key(), library=values.get("library") or secrets.token_hex(8))
            try:
                server = Server(preferred=values.get("port", _PORT), host=EVERYWHERE)
                server.start(create_phone_app(self._services, self))
            except (OSError, RuntimeError) as error:
                log.warning("The server for the phone didn't start", exc_info=error)
                self._error = "SoloQ couldn't open a connection for the phone. Another program may be blocking it."
                return
            self._server = server
            self._save(on=True, port=server.port)

    def turn_off(self) -> None:
        self.stop()
        self._save(on=False)

    def renew(self) -> None:
        """A new key: phones that are connected now have to scan the new code."""
        self._save(key=_new_key())
        self._seen = None

    def seen(self, name: str) -> None:
        self._seen = {"name": name, "at": int(time.time())}
        self._services.events.publish("phone", self.status())

    def about(self) -> dict[str, Any]:
        """What the phone keeps to find this computer again."""
        return {
            "library": self._values.get("library"),
            "name": socket.gethostname().removesuffix(".local"),
            "version": __version__,
            "hosts": addresses(),
            "port": self._values.get("port"),
        }

    def status(self) -> dict[str, Any]:
        on = self._server is not None
        return {"on": on, "error": self._error, "seen": self._seen, "link": self._link() if on else None}

    def _link(self) -> str:
        about = self.about()
        query = {"h": ",".join(about["hosts"]), "p": about["port"], "k": self.key, "n": about["name"]}
        return f"soloq://pair?{urlencode(query, safe=',')}"


def addresses() -> list[str]:
    """Where the phone may find this computer: the address used for the internet first, the name last.

    The name works even after the router has given the computer another address.
    """
    found: list[str] = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # sends nothing, only picks the way out
            found.append(probe.getsockname()[0])
        except OSError:
            pass
    name = socket.gethostname()
    try:
        found += [entry[4][0] for entry in socket.getaddrinfo(name, None, socket.AF_INET)]
    except OSError:
        pass
    usable = [a for a in dict.fromkeys(found) if (ip := ipaddress.ip_address(a)).is_private and not ip.is_loopback and not ip.is_link_local]
    return [*usable[:3], *([f"{name.removesuffix('.local')}.local"] if name else [])]


def create_phone_app(services: Services, link: PhoneLink) -> Starlette:
    async def on_error(request: Request, error: Exception) -> Response:
        return error_response(error)

    return Starlette(
        routes=_phone_routes(services, link),
        middleware=[Middleware(_SignedOnly, link=link)],
        exception_handlers={HTTPException: on_error},
    )


def _phone_routes(services: Services, link: PhoneLink) -> list[Route]:
    library = services.library

    def track(call: Call) -> dict[str, Any]:
        found = library.bundle([call.id])
        if not found["tracks"]:
            raise ApiError("not_found", "This song is no longer in the library.")
        return found

    def snapshot(call: Call) -> dict[str, Any]:
        """Everything but the files. Only songs whose file is really there."""
        link.seen(" ".join(call.headers.get("x-soloq-phone", "").split())[:60] or "iPhone")
        whole = library.snapshot()
        whole["tracks"] = [t for t in whole["tracks"] if not t["missing"]]
        return {**link.about(), **whole, "playlists": services.playlists.all()}

    def changes(call: Call) -> None:
        """What happened on the phone since the last time. `batch` keeps a repeated request from counting twice."""
        body = check.fields(call.body)
        batch = check.name(body.get("batch"), "The batch", limit=64)
        likes, plays = body.get("likes", {}), body.get("plays", [])
        if not isinstance(likes, dict) or not isinstance(plays, list) or len(plays) > _MAX_PLAYS:
            raise ApiError("invalid", "These changes can't be read.")
        for liked in (True, False):
            wanted = [int(i) for i, value in likes.items() if value is liked and i.isdecimal()]
            library.set_liked(check.ids({"ids": wanted}), liked)
        now = int(time.time())
        listens = [(p[0], min(p[1], now)) for p in plays if isinstance(p, list) and len(p) == 2 and all(type(v) is int and v > 0 for v in p)]
        if services.settings.private("phone_batch") != batch:
            for id, at in listens:
                services.history.record(id, at)
            services.settings.set_private("phone_batch", batch)
        touched = check.ids({"ids": [int(i) for i in likes if i.isdecimal()] + [id for id, _ in listens]})
        if touched:
            services.events.publish("library", library.bundle(touched))

    def audio(call: Call) -> FileResponse:
        path = library.path(call.id)
        if path is None or not path.is_file():
            raise ApiError("not_found", "The file of this song is missing on the computer.")
        return FileResponse(path, media_type=files.media_type(path), headers={"Cache-Control": "no-store"})

    def cover(call: Call) -> FileResponse:
        cover_id = call.params["cover_id"]
        path = services.covers.path(cover_id) if cover_id.isalnum() else None
        if path is None:
            raise ApiError("not_found", "There is no such cover.")
        return FileResponse(path, media_type="image/jpeg")

    def lyrics(call: Call) -> dict[str, Any]:
        found = track(call)
        song = found["tracks"][0]
        names = {artist["id"]: artist["name"] for artist in found["artists"]}
        artists = [names[i] for i in song["artistIds"]] or [song["artist"]]
        return services.lyrics.get(song["videoId"], song["title"], artists, song["duration"])

    def hello(call: Call) -> dict[str, Any]:
        return link.about()

    return [
        route("GET", "/phone/hello", hello),
        route("GET", "/phone/library", snapshot),
        route("POST", "/phone/changes", changes),
        route("GET", "/phone/tracks/{id:int}", audio),
        route("GET", "/phone/lyrics/{id:int}", lyrics),
        route("GET", "/phone/covers/{cover_id}", cover),
    ]


class _SignedOnly:
    """ASGI middleware: lets only requests signed with the key through."""

    def __init__(self, app: ASGIApp, link: PhoneLink) -> None:
        self._app = app
        self._link = link

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            return await self._app(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})
        headers = dict(scope["headers"])
        body = b""
        if scope["method"] != "GET":
            body = await _body(receive)
        target = (scope.get("raw_path") or scope["path"].encode()).decode("latin-1")
        if scope["query_string"]:
            target += "?" + scope["query_string"].decode("latin-1")
        key, given = self._link.key, headers.get(SIGNATURE.encode(), b"")
        if body is None or not key or not hmac.compare_digest(sign(key, scope["method"], target, body).encode(), given):
            refusal = ApiError("invalid", "This phone isn't connected any more. Scan the code in SoloQ on the computer again.", 403)
            return await error_response(refusal)(scope, receive, send)

        delivered = False

        async def again() -> Message:
            nonlocal delivered
            if delivered or scope["method"] == "GET":
                return await receive()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self._app(scope, again, send)


async def _body(receive: Receive) -> bytes | None:
    """The whole body, or None when it is too large to be meant seriously."""
    data = bytearray()
    while True:
        message = await receive()
        if message["type"] != "http.request":
            return None
        data += message.get("body", b"")
        if len(data) > _MAX_BODY:
            return None
        if not message.get("more_body"):
            return bytes(data)


def routes(link: PhoneLink) -> list[Route]:
    """For SoloQ's own window: the switch and the code."""

    def act(call: Call) -> dict[str, Any]:
        actions = {"on": link.turn_on, "off": link.turn_off, "renew": link.renew}
        actions[check.choice(check.fields(call.body).get("action"), actions, "The action")]()
        return link.status()

    return [
        route("GET", "/api/phone", lambda call: link.status()),
        route("POST", "/api/phone", act),
    ]


def _new_key() -> str:
    return secrets.token_urlsafe(16)


def _bytes(key: str) -> bytes:
    return base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
