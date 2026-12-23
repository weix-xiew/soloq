"""FFmpeg for computers that don't have it.

Only MP3 downloads need it, so it is fetched when the first one is wanted. The program comes from the wheel of the
`imageio-ffmpeg` project on PyPI, a fixed version that is known to work here.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import threading
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..core.events import EventHub
from . import fetch, ffmpeg, programs
from .errors import OnlineError, Stopped
from .updater import PyPI, checked_members, damaged

_PACKAGE, _VERSION = "imageio-ffmpeg", "0.8.2"
_MAX_WHEEL = 120 * 1024 * 1024
_MAX_UNPACKED = 400 * 1024 * 1024
_PROGRAM = re.compile(r"ffmpeg[\w.-]*\.exe", re.IGNORECASE)

log = logging.getLogger("soloq.tools")


class Tools(PyPI):
    def __init__(self, folder: Path, events: EventHub, on_ready: Callable[[], None] = lambda: None) -> None:
        self._folder = folder
        self._events = events
        self._on_ready = on_ready
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._busy = False
        self._progress = 0.0
        self._error: str | None = None
        programs.also_in(folder)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ffmpeg": ffmpeg.find() is not None,
                "busy": self._busy,
                "progress": round(self._progress, 3),
                "error": self._error,
            }

    def install(self) -> dict[str, Any]:
        """Fetch FFmpeg in the background; `tools` events tell how it goes."""
        with self._lock:
            begin = not self._busy and ffmpeg.find() is None
            if begin:
                self._busy, self._progress, self._error = True, 0.0, None
        if begin:
            threading.Thread(target=self._run, name="tools", daemon=True).start()
            self._publish()
        return self.status()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        error: str | None = None
        try:
            self._fetch()
        except Stopped:
            return
        except OnlineError as failure:
            error = failure.message
        except Exception:
            log.exception("FFmpeg couldn't be installed")
            error = "FFmpeg couldn't be installed. Try again later."
        with self._lock:
            self._busy, self._error = False, error
        self._publish()
        if error is None:
            self._on_ready()

    def _fetch(self) -> None:
        file = self._find(self._release(_PACKAGE, _VERSION), "win_amd64", _MAX_WHEEL)
        self._folder.mkdir(parents=True, exist_ok=True)
        for leftover in self._folder.glob("*.part"):
            leftover.unlink(missing_ok=True)
        wheel = self._folder / f"{uuid.uuid4().hex}.whl.part"
        program = self._folder / f"{uuid.uuid4().hex}.exe.part"
        try:
            found = fetch.save(file["url"], wheel, _MAX_WHEEL, self._advance, self._stop.is_set, "the download server")
            if found != file["digests"]["sha256"]:
                raise damaged()
            _extract(wheel, program)
            _try_out(program)
            os.replace(program, self._folder / "ffmpeg.exe")
        except OSError as error:
            raise OnlineError("invalid", "FFmpeg couldn't be saved. Check the free space on your disk.") from error
        finally:
            wheel.unlink(missing_ok=True)
            program.unlink(missing_ok=True)

    def _advance(self, part: float) -> None:
        with self._lock:
            self._progress = part
        self._publish()

    def _publish(self) -> None:
        self._events.publish("tools", self.status())


def _extract(wheel: Path, target: Path) -> None:
    """Only the program itself, whatever else is in the wheel."""
    try:
        with zipfile.ZipFile(wheel) as archive:
            for parts, member in checked_members(archive, _MAX_UNPACKED, damaged):
                if _PROGRAM.fullmatch(parts[-1]):
                    with archive.open(member) as packed, target.open("wb") as unpacked:
                        shutil.copyfileobj(packed, unpacked, 1024 * 1024)
                    return
    except (zipfile.BadZipFile, EOFError) as error:
        raise damaged() from error
    raise damaged()


def _try_out(program: Path) -> None:
    """It has to run here and know how to write MP3."""
    try:
        result = subprocess.run(
            [str(program), "-hide_banner", "-encoders"],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )  # fmt: skip
        works = result.returncode == 0 and b"libmp3lame" in result.stdout
    except (OSError, subprocess.TimeoutExpired):
        works = False
    if not works:
        raise OnlineError("invalid", "FFmpeg was downloaded but doesn't run on this computer. A virus scanner may be blocking it.")
