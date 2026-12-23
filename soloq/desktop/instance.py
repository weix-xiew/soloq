"""One SoloQ per data folder: a second start only brings the first window to the front."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import time
from typing import Any

from ..api.security import HOST, Session
from ..core.paths import Paths
from . import win32

_REPLY_SECONDS = 3


class Instance:
    def __init__(self, paths: Paths) -> None:
        self._file = paths.instance
        folder = os.path.normcase(paths.root.resolve())
        self._name = f"Local\\SoloQ-{hashlib.sha1(folder.encode()).hexdigest()[:16]}"
        self._mutex: int | None = None

    def claim(self) -> bool:
        """Become the running instance. Windows frees the claim even after a crash."""
        if self._mutex is None:
            self._mutex = win32.create_mutex(self._name)
        return self._mutex is not None

    def claim_or_show(self, patience: float = 10) -> bool:
        """Claim, or show the window that already runs (False). Raises TimeoutError if neither works.

        The other process may still be starting or just closing, so both are tried for a while.
        """
        deadline = time.monotonic() + patience
        while not self.claim():
            if self._show_running():
                return False
            if time.monotonic() > deadline:
                raise TimeoutError
            time.sleep(0.2)
        return True

    def announce(self, session: Session) -> None:
        """Tell later starts how to reach this one."""
        data = {"port": session.port, "token": session.token, "pid": os.getpid()}
        temporary = self._file.with_suffix(".tmp")
        temporary.write_text(json.dumps(data), "utf-8")
        os.replace(temporary, self._file)

    def release(self) -> None:
        if self._mutex is not None:
            self._file.unlink(missing_ok=True)
            win32.close_handle(self._mutex)
            self._mutex = None

    def _show_running(self) -> bool:
        data = self._read()
        if data is None:
            return False
        win32.allow_foreground(data["pid"])
        session = Session(data["port"], data["token"])
        connection = http.client.HTTPConnection(HOST, session.port, timeout=_REPLY_SECONDS)
        try:
            connection.request(
                "POST", "/api/window/show", b"{}", {"Cookie": f"{session.cookie}={session.token}"}
            )
            return connection.getresponse().status == 200
        except (OSError, http.client.HTTPException):  # a stale file, or the other one is closing
            return False
        finally:
            connection.close()

    def _read(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self._file.read_text("utf-8"))
            valid = 0 < data["port"] < 65536 and data["pid"] > 0 and data["token"].isascii()
        except (OSError, ValueError, LookupError, TypeError, AttributeError):
            return None
        return data if valid else None
