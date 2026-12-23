"""Newer yt-dlp without reinstalling the app.

YouTube changes often and yt-dlp follows within days. A new version is unpacked to `<engine>/<version>/` and
used from the next start on; the version shipped with the app stays as a fallback.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import io
import logging
import os
import re
import shutil
import sys
import threading
import types
import uuid
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

import requests

from .errors import OnlineError, offline

_PACKAGES = ("yt_dlp", "yt_dlp_ejs")
_VERSION = re.compile(r"\d+(\.\d+)+")
_EJS_PIN = re.compile(r"^yt-dlp-ejs\s*==\s*([\d.]+)\s*;.*extra\s*==\s*['\"]default['\"]")
_MAX_WHEEL_BYTES = 40 * 1024 * 1024
_MAX_UNPACKED_BYTES = 200 * 1024 * 1024
_TIMEOUT = (10, 30)

log = logging.getLogger("soloq.updater")


def activate(engine_dir: Path) -> None:
    """Prefer the downloaded yt-dlp when it is newer. Must run before yt_dlp is imported."""
    version = _installed(engine_dir)
    if version is None or "yt_dlp" in sys.modules:
        return
    if _number(version) > _number(_bundled_version()):
        sys.path.insert(0, str(engine_dir / version))
        importlib.invalidate_caches()


class PyPI:
    """Release data and wheels from the Python Package Index, checked before use."""

    def _release(self, package: str, version: str | None = None) -> dict[str, Any]:
        path = f"{package}/{version}" if version else package
        try:
            release = self._get(f"https://pypi.org/pypi/{path}/json").json()
            return {"info": release["info"], "urls": release["urls"]}
        except (ValueError, KeyError, TypeError) as error:
            raise _broken() from error

    def _find(self, release: dict[str, Any], platform: str = "any", limit: int = _MAX_WHEEL_BYTES) -> dict[str, Any]:
        """The wheel for a platform, as described by PyPI."""
        for file in release["urls"]:
            address = urlsplit(file["url"])
            if file["packagetype"] == "bdist_wheel" and file["filename"].endswith(f"-none-{platform}.whl"):
                if address.scheme != "https" or address.hostname != "files.pythonhosted.org" or file["size"] > limit:
                    break
                return file
        raise _broken()

    def _wheel(self, release: dict[str, Any]) -> bytes:
        file = self._find(release)
        data = self._get(file["url"]).content
        if hashlib.sha256(data).hexdigest() != file["digests"]["sha256"]:
            raise damaged()
        return data

    def _get(self, url: str) -> requests.Response:
        try:
            response = requests.get(url, timeout=_TIMEOUT)
            response.raise_for_status()
            return response
        except (requests.ConnectionError, requests.Timeout) as error:
            raise offline("the update server") from error
        except requests.RequestException as error:
            raise OnlineError("youtube", "The update server isn't answering right now. Try again later.") from error


class Updater(PyPI):
    def __init__(self, engine_dir: Path) -> None:
        self._dir = engine_dir
        self._lock = threading.Lock()
        self._latest: str | None = None

    def status(self) -> dict[str, Any]:
        """Never touches the network."""
        current = _running_version()
        installed = _installed(self._dir)
        return {
            "current": current,
            "latest": self._latest,
            "restartNeeded": installed is not None and _number(installed) > _number(current),
        }

    def check(self) -> dict[str, Any]:
        self._latest = self._release("yt-dlp")["info"]["version"]
        return self.status()

    def update(self) -> dict[str, Any]:
        with self._lock:
            release = self._release("yt-dlp")
            version = self._latest = release["info"]["version"]
            if _VERSION.fullmatch(version) is None:
                raise _broken()
            have = max(_number(_running_version()), _number(_installed(self._dir) or "0"))
            if _number(version) > have:
                self._install(version, release)
            return self.status()

    def _install(self, version: str, release: dict[str, Any]) -> None:
        wheels = [self._wheel(release)]
        for requirement in release["info"].get("requires_dist") or []:
            if pin := _EJS_PIN.match(requirement):
                wheels.append(self._wheel(self._release("yt-dlp-ejs", pin[1])))
                break
        partial = self._dir / f".new-{uuid.uuid4().hex}"
        try:
            for wheel in wheels:
                unpack(wheel, partial)
            if not (partial / "yt_dlp" / "version.py").is_file():
                raise _broken()
            target = self._dir / version
            shutil.rmtree(target, ignore_errors=True)
            os.replace(partial, target)
            pointer = self._dir / f".current-{uuid.uuid4().hex}"
            pointer.write_text(version, "utf-8")
            os.replace(pointer, self._dir / "current")
        except OSError as error:
            raise OnlineError("invalid", "The download engine couldn't be saved. Check the free space on your disk.") from error
        finally:
            shutil.rmtree(partial, ignore_errors=True)
        self._remove_old({version, _running_version()})

    def _remove_old(self, keep: set[str]) -> None:
        for folder in self._dir.iterdir():
            if folder.is_dir() and folder.name not in keep:
                shutil.rmtree(folder, ignore_errors=True)


def unpack(wheel: bytes, target: Path) -> None:
    """Extract only the two expected packages, and nothing outside `target`."""
    try:
        with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
            for parts, member in checked_members(archive, _MAX_UNPACKED_BYTES, _broken):
                if parts[0] not in _PACKAGES:
                    continue  # metadata, shell completions, man pages
                file = target.joinpath(*parts)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(archive.read(member))
    except zipfile.BadZipFile as error:
        raise _broken() from error


def checked_members(
    archive: zipfile.ZipFile, limit: int, broken: Callable[[], OnlineError]
) -> Iterator[tuple[tuple[str, ...], zipfile.ZipInfo]]:
    """The files of an archive with the parts of their names, none of which can lead out of a folder."""
    members = [member for member in archive.infolist() if not member.is_dir()]
    if sum(member.file_size for member in members) > limit:
        raise broken()
    for member in members:
        name = PurePosixPath(member.filename)
        if name.is_absolute() or ".." in name.parts or not name.parts or "\\" in member.filename or ":" in member.filename:
            raise broken()
        yield name.parts, member


def damaged() -> OnlineError:
    return OnlineError("youtube", "The downloaded update was damaged. Try again.")


def _broken() -> OnlineError:
    return OnlineError("youtube", "The update isn't in the expected format, so it wasn't installed.")


def _installed(engine_dir: Path) -> str | None:
    try:
        version = (engine_dir / "current").read_text("utf-8").strip()
    except (OSError, ValueError):
        return None
    complete = _VERSION.fullmatch(version) and (engine_dir / version / "yt_dlp" / "version.py").is_file()
    return version if complete else None


def _running_version() -> str:
    module = importlib.import_module("yt_dlp.version")
    return module.__version__


def _bundled_version() -> str:
    """Read yt_dlp/version.py without running the package itself, which would fix the version for good."""
    spec = importlib.util.find_spec("yt_dlp")
    if spec is None:
        return "0"
    package = types.ModuleType("yt_dlp")
    package.__path__ = spec.submodule_search_locations
    sys.modules["yt_dlp"] = package
    try:
        return importlib.import_module("yt_dlp.version").__version__
    finally:
        for name in ("yt_dlp", "yt_dlp.version"):
            sys.modules.pop(name, None)


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())
