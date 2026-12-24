"""Uvicorn in a background thread, on 127.0.0.1 unless asked otherwise."""

from __future__ import annotations

import socket
import threading
import time
from typing import TYPE_CHECKING

from starlette.types import ASGIApp

from ..core.events import EventHub
from .events import CLOSING
from .security import HOST

if TYPE_CHECKING:
    import uvicorn

_START_SECONDS = 15
EVERYWHERE = "0.0.0.0"  # every network of this computer, see phone.py


class Server:
    """Binds its port at once, so that the session can be built around it; serves after `start`."""

    def __init__(self, port: int | None = None, *, preferred: int | None = None, host: str = HOST) -> None:
        self._socket = _bind(port, preferred, host)
        self.port: int = self._socket.getsockname()[1]
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._events: EventHub | None = None

    def start(self, app: ASGIApp, events: EventHub | None = None) -> None:
        """`events` are told when the server ends, so that open event streams end too."""
        import uvicorn  # not on the iPhone, where nothing starts a server

        config = uvicorn.Config(
            app,
            http="h11",
            ws="none",
            log_config=None,
            access_log=False,
            server_header=False,
            timeout_graceful_shutdown=1,  # for a browser that keeps a download open
        )
        self._events = events
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [self._socket]}, name="server", daemon=True
        )
        self._thread.start()
        deadline = time.monotonic() + _START_SECONDS
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("The local server did not start.")
            time.sleep(0.01)

    def wait(self) -> None:
        """Block until the server ends, while still letting Ctrl+C through."""
        while self._thread and self._thread.is_alive():
            self._thread.join(0.5)

    def stop(self) -> None:
        if self._server and self._thread and self._thread.is_alive():
            if self._events:
                self._events.publish(CLOSING)
            self._server.should_exit = True
            self._thread.join(3)
        self._socket.close()


def _bind(port: int | None, preferred: int | None, host: str) -> socket.socket:
    """A given port has to be free; a preferred one gives way to any free port."""
    for candidate in (port,) if port else (preferred, 0):
        if candidate is None:
            continue
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # Without this, Windows would let another program listen on the same port.
        listener.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        try:
            listener.bind((host, candidate))
            return listener
        except OSError:
            listener.close()
            if port:
                raise
    raise OSError(f"No free port on {host}.")
