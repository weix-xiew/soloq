"""Moving and deleting music files on Windows, where open files refuse both."""

from __future__ import annotations

import gc
import itertools
import os
import shutil
import time
import uuid
from pathlib import Path


def media_type(path: Path) -> str:
    return "audio/mp4" if path.suffix.lower() == ".m4a" else "audio/mpeg"


def place(source: Path, folder: Path, name: str, suffix: str = ".mp3") -> Path:
    """Move a file into a folder without ever overwriting; returns where it ended up."""
    folder.mkdir(parents=True, exist_ok=True)
    try:
        return _rename_free(source, folder, name, suffix)
    except OSError:
        if not source.exists():
            raise
    # Another drive, or the file is being played: copy next to the target first, so that a
    # half-written file never carries the final name.
    partial = folder / f".{uuid.uuid4().hex}.part"
    try:
        shutil.copyfile(source, partial)
        target = _rename_free(partial, folder, name, suffix)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    delete(source, patience=1)
    return target


def _rename_free(source: Path, folder: Path, name: str, suffix: str) -> Path:
    for number in itertools.count(1):
        target = folder / (f"{name}{suffix}" if number == 1 else f"{name} ({number}){suffix}")
        if target.exists():
            continue
        try:
            os.rename(source, target)  # fails on Windows when the target exists
            return target
        except FileExistsError:  # taken since the check above
            if not target.exists():
                raise
    raise AssertionError("unreachable")


def delete(path: Path, patience: float = 0) -> bool:
    """Delete a file, waiting up to `patience` seconds for whoever has it open."""
    deadline = time.monotonic() + patience
    while True:
        try:
            path.unlink(missing_ok=True)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.25)


def delete_tree(folder: Path, patience: float = 2) -> bool:
    deadline = time.monotonic() + patience
    while folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            break
        if time.monotonic() >= deadline:
            return False
        gc.collect()  # an interrupted download can leave its file handle in a reference cycle
        time.sleep(0.1)
    return True


def drop_empty(folder: Path, root: Path) -> None:
    """Remove a folder and its parents while they are empty, staying inside `root`."""
    while folder != root and root in folder.parents:
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent
