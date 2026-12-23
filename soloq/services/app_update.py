"""New versions of SoloQ itself, from the releases of its GitHub repository.

A newer version is downloaded in the background, checked and unpacked to `<data>/update/<version>`. Putting it in place
is the job of `desktop/install.py`, because a running program can't replace its own files.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests

from .. import REPOSITORY, __version__
from ..core.events import EventHub
from ..core.staged import ATTEMPTS, PARTS, Note, Staged, is_version, number
from ..data.settings import Settings
from . import fetch
from .errors import OnlineError, Stopped, offline
from .updater import checked_members

Json = dict[str, Any]

_API = "https://api.github.com"
_SERVICE = "GitHub"
_FIRST_CHECK = 8  # seconds after the start, when the window is up
_CHECK_EVERY = 6 * 3600
_MAX_ZIP = 300 * 1024 * 1024
_MAX_UNPACKED = 900 * 1024 * 1024
_TOP = "SoloQ"
_DIGEST = re.compile(r"(?:sha256:)?([0-9a-f]{64})", re.IGNORECASE)
_LOCAL = re.compile(r"http://127\.0\.0\.1:\d+")

log = logging.getLogger("soloq.update")


def source() -> tuple[str, str]:
    """API address and repository. Tests may point it at this computer, and nowhere else."""
    local = os.environ.get("SOLOQ_UPDATE_API", "")
    if _LOCAL.fullmatch(local):
        return local, REPOSITORY or "owner/soloq"
    return _API, REPOSITORY


def app_folder() -> Path | None:
    """Where the packaged app lives; None when it runs from source."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None


class AppUpdate:
    def __init__(self, folder: Path, settings: Settings, events: EventHub, app: Path | None = None) -> None:
        self._staged = Staged(folder)
        self._settings = settings
        self._events = events
        self._app = app or app_folder()
        self._api, self._repository = source()
        self._lock = threading.Lock()  # guards the state below
        self._working = threading.Lock()  # one check or download at a time
        self._stop = threading.Event()
        self._state = "idle" if self._app and self._repository else "unsupported"
        self._release: Json | None = None
        self._latest: str | None = None
        self._progress = 0.0
        self._error: str | None = None
        self._failed = False  # the last installation went wrong, and this is the first start since
        self._blocked: str | None = None
        self.on_install: Callable[[], None] | None = None  # set by the desktop app: restart into the new version
        if self.supported:
            self._look_back()

    @property
    def supported(self) -> bool:
        return self._state != "unsupported"

    # -- lifecycle -------------------------------------------------------

    def _look_back(self) -> None:
        """What the last run left behind: an update that waits, was installed, or failed."""
        note = self._staged.read()
        if note is None or number(note.version) <= number(__version__):
            return  # `start` cleans up
        if note.unread:
            self._failed, self._error = True, note.error
            note.unread = False
            self._staged.write(note)
        if self._staged.installable(__version__):
            self._latest, self._state = note.version, "ready"
        elif note.error:
            self._latest, self._state, self._error = note.version, "error", note.error
        self._check_folder()

    def start(self) -> None:
        if self.supported:
            threading.Thread(target=self._run, name="app-update", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        try:
            self._clean_up()
            wait = _FIRST_CHECK
            while not self._stop.wait(wait):
                wait = _CHECK_EVERY
                if self._settings["auto_update"]:
                    self._quietly(self._check_and_download)
        except Exception:
            log.exception("The search for updates stopped")

    def _clean_up(self) -> None:
        """Remove what is no longer needed. The helper that installed this version may take a moment to close."""
        for _ in range(10):
            with self._working:  # a download may have begun in the meantime
                if self._state in ("idle", "error"):
                    note = self._staged.read()
                    self._staged.discard(keep_note=note is not None and number(note.version) > number(__version__))
                    busy = any(self._staged.folder.glob("*/"))
                else:
                    busy = False
            for entry in leftovers(self._app):
                shutil.rmtree(entry, ignore_errors=True) if entry.is_dir() else _unlink(entry)
                busy = busy or entry.exists()
            if not busy or self._stop.wait(1):
                return

    def _quietly(self, work: Callable[[], None]) -> None:
        """Without the user asking, being offline is no reason to bother them."""
        with self._working:
            before, error_before = self._state, self._error
            try:
                work()
            except Stopped:
                pass
            except OnlineError as error:
                log.info("No update: %s", error)
                self._set(before if before in ("ready", "available", "error") else "idle", error=error_before)
            except Exception:
                log.exception("Updating SoloQ failed")
                self._set("idle")

    # -- for the API -----------------------------------------------------

    def status(self) -> Json:
        with self._lock:
            return {
                "state": self._state,
                "current": __version__,
                "latest": self._latest,
                "progress": round(self._progress, 3),
                "error": self._error,
                "installFailed": self._failed,
                "blocked": self._blocked,
            }

    def check(self) -> Json:
        """Asked for by the user. A newer version is downloaded right away when updates are automatic."""
        self._require_support()
        if self._working.acquire(blocking=False):
            try:
                self._forgive()
                newer = self._look_for_newer()
            except OnlineError:
                self._set("ready" if self._staged.installable(__version__) else "idle")
                raise
            finally:
                self._working.release()
            if newer and self._settings["auto_update"]:
                self.download()
        return self.status()

    def download(self) -> Json:
        self._require_support()
        with self._lock:
            idle = self._state in ("available", "error", "idle")
            if idle:
                self._state, self._progress, self._error = "downloading", 0.0, None
        if idle:
            threading.Thread(target=self._download_aloud, name="app-download", daemon=True).start()
            self._publish()
        return self.status()

    def install(self) -> None:
        """Close SoloQ and start the new version. Returns at once; the restart follows."""
        self._require_support()
        if self.on_install is None or not self._staged.installable(__version__):
            raise OnlineError("invalid", "There is no update to install.")
        self._check_folder()
        if self._blocked:
            raise OnlineError("invalid", self._blocked)
        self.on_install()

    def report(self, error: str) -> None:
        """Installing didn't even begin, so this version keeps running."""
        note = self._staged.read()
        if note and note.unread:
            note.unread = False
            self._staged.write(note)
        with self._lock:
            self._failed = True
        self._set("error", error=error)

    # -- work --------------------------------------------------------------

    def _check_and_download(self) -> None:
        if self._look_for_newer():
            self._download()

    def _download_aloud(self) -> None:
        with self._working:
            try:
                if self._release is None and not self._look_for_newer():
                    return
                self._download()
            except Stopped:
                pass
            except OnlineError as error:
                self._set("error", error=error.message)
            except Exception:
                log.exception("Downloading the update failed")
                self._set("error", error="The update couldn't be downloaded. Try again later.")

    def _forgive(self) -> None:
        """Asking again gives a version that couldn't be installed another chance."""
        note = self._staged.read()
        if note and (note.attempts or note.error):
            self._staged.write(Note(note.version))

    def _look_for_newer(self) -> bool:
        """Ask GitHub. True when there is a version that still has to be downloaded."""
        self._set("checking")
        release = self._ask(f"{self._api}/repos/{self._repository}/releases/latest")
        version = str(release.get("tag_name") or "").removeprefix("v")
        if not is_version(version):
            raise _unexpected()
        self._latest = version
        self._check_folder()
        note = self._staged.read()
        if number(version) <= number(__version__):
            self._set("idle")
            return False
        if note and number(note.version) == number(version):
            if self._staged.installable(__version__):
                self._set("ready")
                return False
            if note.attempts >= ATTEMPTS:
                self._set("error", error=note.error or "The last update couldn't be installed.")
                return False
        self._release = release
        self._set("available")
        return self._blocked is None

    def _download(self) -> None:
        release, version = self._release, self._latest
        name = f"SoloQ-{version}-win64.zip"
        asset = _asset(release, name)
        if asset is None:
            raise OnlineError("youtube", f"Version {version} has no download for Windows yet. Try again later.")
        wanted = self._digest(release, asset, name)
        self._staged.folder.mkdir(parents=True, exist_ok=True)
        self._staged.discard()  # an older version that was never installed
        self._set("downloading")
        archive = self._staged.folder / f"{uuid.uuid4().hex}.part"
        partial = self._staged.folder / f".{uuid.uuid4().hex}"
        try:
            found = fetch.save(self._address(asset), archive, _MAX_ZIP, self._advance, self._stop.is_set, _SERVICE)
            if found != wanted:
                raise OnlineError("youtube", "The downloaded update was damaged, so it wasn't used. Try again.")
            unpack(archive, partial)
            os.replace(partial, self._staged.files(version))
            if not self._staged.complete(version):
                raise _unexpected()
            self._staged.write(Note(version))
        except OnlineError:
            self._staged.discard()
            raise
        except OSError as error:
            self._staged.discard()
            raise OnlineError("invalid", "The update couldn't be saved. Check the free space on your disk.") from error
        finally:
            archive.unlink(missing_ok=True)
            shutil.rmtree(partial, ignore_errors=True)
        self._set("ready")

    def _digest(self, release: Json, asset: Json, name: str) -> str:
        """GitHub's own checksum of the file, or the one published next to it. Never without."""
        if found := _DIGEST.fullmatch(str(asset.get("digest") or "")):
            return found[1].lower()
        beside = _asset(release, f"{name}.sha256")
        if beside is None:
            raise OnlineError("youtube", "This update has no checksum, so SoloQ won't install it.")
        text = self._get(self._address(beside)).text.split()
        if not text or not (found := _DIGEST.fullmatch(text[0])):
            raise _unexpected()
        return found[1].lower()

    def _address(self, asset: Json) -> str:
        url = str(asset.get("browser_download_url") or "")
        parts = urlsplit(url)
        expected = f"/{self._repository}/releases/download/".casefold()
        ours = parts.scheme == "https" and parts.hostname == "github.com" and parts.path.casefold().startswith(expected)
        if not ours and not (self._api != _API and url.startswith(f"{self._api}/")):
            raise _unexpected()
        return url

    def _ask(self, url: str) -> Json:
        try:
            answer = self._get(url).json()
        except ValueError as error:
            raise _unexpected() from error
        if not isinstance(answer, dict):
            raise _unexpected()
        return answer

    def _get(self, url: str) -> requests.Response:
        try:
            response = requests.get(url, timeout=(8, 15), headers=fetch.HEADERS)
        except (requests.ConnectionError, requests.Timeout) as error:
            raise offline(_SERVICE) from error
        except requests.RequestException as error:
            raise _unexpected() from error
        if response.status_code == 404:
            raise OnlineError("not_found", "No published version was found on GitHub.")
        if response.status_code != 200:
            raise OnlineError("youtube", "GitHub isn't answering right now. Try again later.", temporary=True)
        return response

    # -- state -------------------------------------------------------------

    def _advance(self, part: float) -> None:
        with self._lock:
            self._progress = part
        self._publish()

    def _set(self, state: str, *, error: str | None = None) -> None:
        with self._lock:
            self._state, self._error, self._progress = state, error, 0.0
        self._publish()

    def _publish(self) -> None:
        self._events.publish("update", self.status())

    def _check_folder(self) -> None:
        blocked = None if writable(self._app) else (
            f"SoloQ can't change its own folder, {self._app}. Move the whole SoloQ folder somewhere else, "
            "for example to Documents, and it will update itself."
        )  # fmt: skip
        with self._lock:
            self._blocked = blocked

    def _require_support(self) -> None:
        if not self.supported:
            raise OnlineError("invalid", "This copy of SoloQ doesn't update itself.")


def unpack(archive: Path, target: Path) -> None:
    """Unpack a release, without its top folder and with nothing outside `target`."""
    try:
        with zipfile.ZipFile(archive) as content:
            for parts, member in checked_members(content, _MAX_UNPACKED, _unexpected):
                if parts[0] != _TOP or len(parts) < 2:
                    raise _unexpected()
                file = target.joinpath(*parts[1:])
                file.parent.mkdir(parents=True, exist_ok=True)
                with content.open(member) as packed, file.open("wb") as unpacked:
                    shutil.copyfileobj(packed, unpacked, 1024 * 1024)
    except (zipfile.BadZipFile, EOFError, zipfile.zlib.error) as error:
        raise _unexpected() from error


def writable(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def leftovers(folder: Path | None) -> list[Path]:
    """Files an installation put aside next to the app."""
    names = "|".join(re.escape(part) for part in PARTS)
    aside = re.compile(rf"({names})\.[0-9a-f]{{8}}\.(old|new)")
    return [entry for entry in folder.iterdir() if aside.fullmatch(entry.name)] if folder else []


def _unlink(file: Path) -> None:
    try:
        file.unlink()
    except OSError:
        pass


def _asset(release: Json, name: str) -> Json | None:
    assets = release.get("assets")
    found = [a for a in assets if isinstance(a, dict) and a.get("name") == name] if isinstance(assets, list) else []
    return found[0] if found else None


def _unexpected() -> OnlineError:
    return OnlineError("youtube", "The update isn't in the expected format, so it wasn't installed.")
