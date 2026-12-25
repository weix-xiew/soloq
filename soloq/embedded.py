"""SoloQ's core inside another app. The apps for phones run it in their own process and ask it without a network.

Every message is one line of JSON, a line break, and the raw body. `ios/SoloQ/Python/PythonHost.m` and Android's
`Engine.kt` call the three functions at the end. Android hands over arrays of Java instead of bytes.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
from collections.abc import Coroutine
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from .api.app import create_app
from .api.shell import NoShell
from .container import Services
from .core.paths import Paths


class Core:
    def __init__(self, root: Path) -> None:
        self.services = Services(Paths(root), convert=False)
        self._settle(root)
        self._app = create_app(self.services, None, NoShell())
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="core", daemon=True)
        self._thread.start()
        self._lifespan = self._app.router.lifespan_context(self._app)
        self._wait(self._lifespan.__aenter__())
        self._events = self.services.events.stream()
        self.services.start()

    def _settle(self, root: Path) -> None:
        """iOS moves the folder of an app with every update, so the songs are found again from where it is now."""
        settings, home = self.services.settings, str(root)
        before = settings.private("home")
        if before != home:
            if before:
                self.services.db.run(
                    "UPDATE tracks SET path = ? || substr(path, ?) WHERE substr(path, 1, ?) = ?",
                    (home, len(before) + 1, len(before) + 1, before + os.sep),
                )
            settings.update({"music_dir": str(root / "music")})
            settings.set_private("home", home)

    def request(self, method: str, target: str, body: bytes = b"") -> tuple[int, str, bytes]:
        """Status, media type and body of the answer. The answer is collected whole: not for /api/events."""
        return self._wait(self._ask(method, target, body))

    def next_event(self) -> tuple[str, Any]:
        """Waits until something happens; only one thread may listen."""
        while True:
            message = self._wait(anext(self._events))
            if message.startswith("event: "):
                kind, _, data = message.removeprefix("event: ").rstrip().partition("\ndata: ")
                return kind, json.loads(data)

    def stop(self) -> None:
        self.services.stop()
        self._wait(self._lifespan.__aexit__(None, None, None))
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join()
        self._loop.close()

    def _wait(self, work: Coroutine[Any, Any, Any]) -> Any:
        return asyncio.run_coroutine_threadsafe(work, self._loop).result()

    async def _ask(self, method: str, target: str, body: bytes) -> tuple[int, str, bytes]:
        path, _, query = target.partition("?")
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "scheme": "http", "root_path": "",
            "method": method, "path": unquote(path), "raw_path": path.encode(), "query_string": query.encode(),
            "headers": [(b"host", b"soloq")], "client": None, "server": ("soloq", 80),
        }  # fmt: skip
        asked = False
        status, media_type, answer = 500, "", bytearray()

        async def receive() -> dict[str, Any]:
            nonlocal asked
            if asked:
                await asyncio.Event().wait()  # the app never hangs up before it has the answer
            asked = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: Any) -> None:
            nonlocal status, media_type
            if message["type"] == "http.response.start":
                status = message["status"]
                media_type = dict(message["headers"]).get(b"content-type", b"").decode()
            elif message["type"] == "http.response.body":
                answer.extend(message.get("body", b""))

        await self._app(scope, receive, send)
        return status, media_type, bytes(answer)


_core: Core | None = None
_starting = threading.Lock()


def start(folder: bytes) -> bytes:
    global _core
    with _starting:
        if _core is None:
            _core = Core(Path(bytes(folder).decode()))
    return b""


def request(message: bytes) -> bytes:
    head, _, body = bytes(message).partition(b"\n")
    asked = json.loads(head)
    status, media_type, answer = _running().request(asked["method"], asked["path"], body)
    return json.dumps({"status": status, "type": media_type}).encode() + b"\n" + answer


def next_event(_: bytes) -> bytes:
    kind, data = _running().next_event()
    return json.dumps({"event": kind}).encode() + b"\n" + json.dumps(data, ensure_ascii=False).encode()


def _running() -> Core:
    if _core is None:
        raise RuntimeError("The core has not been started.")
    return _core
