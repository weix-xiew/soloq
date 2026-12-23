"""A downloaded app version that waits to be installed, and what became of earlier attempts.

Used by the running app and by the helper that replaces its files, so it imports nothing heavy.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

# What a release consists of. Nothing else in the app's folder is ever touched.
PARTS = ("_internal", "SoloQ.exe.config", "SoloQ.exe")
ATTEMPTS = 2
_VERSION = re.compile(r"\d{1,6}(\.\d{1,6}){1,3}")


def number(version: str) -> tuple[int, ...]:
    """For comparing; 1.2 and 1.2.0 are the same version."""
    parts = [int(part) for part in version.split(".")] if _VERSION.fullmatch(version) else [0]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_version(text: object) -> bool:
    return isinstance(text, str) and _VERSION.fullmatch(text) is not None


@dataclass(slots=True)
class Note:
    version: str
    attempts: int = 0  # how often installing was started
    error: str | None = None  # why the last attempt failed
    unread: bool = False  # the user hasn't been told about the error yet


class Staged:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._file = folder / "staged.json"
        self.ready_file = folder / "helper.ready"

    def files(self, version: str) -> Path:
        return self.folder / version

    def read(self) -> Note | None:
        try:
            note = Note(**json.loads(self._file.read_text("utf-8")))
        except (OSError, ValueError, TypeError):
            return None
        return note if is_version(note.version) and isinstance(note.attempts, int) else None

    def write(self, note: Note) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self._file.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(note)), "utf-8")
        os.replace(temporary, self._file)

    def complete(self, version: str) -> bool:
        return all((self.files(version) / part).exists() for part in PARTS)

    def installable(self, running: str) -> Note | None:
        """The waiting version, if it is newer than the running one and hasn't failed too often."""
        note = self.read()
        usable = note and note.attempts < ATTEMPTS and number(note.version) > number(running) and self.complete(note.version)
        return note if usable else None

    def discard(self, keep_note: bool = False) -> None:
        """Delete the files. A kept note remembers a version that couldn't be installed."""
        if not self.folder.is_dir():
            return
        for entry in self.folder.iterdir():
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            elif not (keep_note and entry == self._file):
                try:
                    entry.unlink()
                except OSError:
                    pass
