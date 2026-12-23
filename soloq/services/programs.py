"""Finds the command line programs SoloQ relies on."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from ..core.paths import PACKAGE_DIR


_own: Path | None = None


def also_in(folder: Path) -> None:
    """Where SoloQ keeps the programs it fetched itself."""
    global _own
    _own = folder


def locate(name: str) -> Path | None:
    """`SOLOQ_<NAME>`, then the app's own bin folders, then PATH."""
    chosen = os.environ.get(f"SOLOQ_{name.upper()}")
    if chosen and Path(chosen).is_file():
        return Path(chosen)
    bundle = Path(getattr(sys, "_MEIPASS", PACKAGE_DIR.parent))
    for folder in filter(None, (bundle / "bin", Path(sys.executable).parent / "bin", _own)):
        file = folder / (f"{name}.exe" if sys.platform == "win32" else name)
        if file.is_file():
            return file
    found = shutil.which(name)
    return Path(found) if found else None
