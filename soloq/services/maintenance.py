"""Upkeep of the music folder: finding missing files, moving everything, deleting songs."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from collections.abc import Sequence
from pathlib import Path

from ..core.events import EventHub
from ..data.library import Library
from ..data.settings import Settings
from . import files
from .covers import Covers
from .downloader import Downloader
from .errors import OnlineError

_EVENT_SECONDS = 0.2
_BUNDLE = 200  # tracks per `library` event
_DELETE_PATIENCE = 30.0  # the player may still have the file open

log = logging.getLogger("soloq.maintenance")


class Maintenance:
    def __init__(self, library: Library, settings: Settings, covers: Covers, events: EventHub, downloader: Downloader) -> None:
        self._library = library
        self._settings = settings
        self._covers = covers
        self._events = events
        self._downloader = downloader
        self._moving = threading.Lock()

    # -- missing files ---------------------------------------------------

    def check_files(self) -> None:
        """Compare the library with the disk, in the background."""
        self._start(self._check_files)

    def _check_files(self) -> None:
        changes = [(id, not missing) for id, path, missing in self._library.files() if Path(path).is_file() == missing]
        # A download or a move may have changed a path since the list was read.
        changes = [(id, missing) for id, missing in changes if (path := self._library.path(id)) and path.is_file() != missing]
        if changes:
            self._library.set_missing(changes)
            ids = [id for id, _ in changes]
            for start in range(0, len(ids), _BUNDLE):
                self._events.publish("library", self._library.bundle(ids[start : start + _BUNDLE]))
        self._covers.prune(self._library.used_images())

    # -- moving ----------------------------------------------------------

    def move_library(self, target: str) -> None:
        """Move every song to another folder, in the background. Progress goes out as `library.move`."""
        folder = Path(self._settings.check("music_dir", target))
        if not self._moving.acquire(blocking=False):
            raise OnlineError("invalid", "The library is already being moved.")
        try:
            self._check_space(folder)
            self._start(self._move, folder)
        except BaseException:
            self._moving.release()
            raise

    def _check_space(self, target: Path) -> None:
        if target.drive.casefold() == Path(self._settings["music_dir"]).drive.casefold():
            return
        needed = self._library.totals()["bytes"]
        if shutil.disk_usage(target).free < needed * 1.02:
            raise OnlineError("invalid", f"There isn't enough space for your music in {target}.")

    def _move(self, target: Path) -> None:
        try:
            source = Path(self._settings["music_dir"])
            progress = _MoveProgress(self._events)
            failed: set[int] = set()
            left_behind: list[Path] = []
            if source != target:
                left_behind += self._move_files(source, target, progress, failed)
                # Songs that finished downloading in the meantime went to the old folder.
                with self._downloader.hold_commits():
                    left_behind += self._move_files(source, target, progress, failed)
                    self._settings.update({"music_dir": str(target)})
                self._events.publish("settings", self._settings.public())
            progress.finish()
            self._start(self._delete_files, left_behind)
        except Exception:
            log.exception("Moving the library failed")
            progress.finish()
        finally:
            self._moving.release()

    def _move_files(self, source: Path, target: Path, progress: _MoveProgress, failed: set[int]) -> list[Path]:
        """Returns the originals that were being played and could only be copied."""
        left_behind = []
        waiting = [
            (id, Path(path)) for id, path, missing in self._library.files()
            if not missing and id not in failed and not _is_moved(Path(path), source, target)
        ]  # fmt: skip
        progress.expect(len(waiting))
        for id, path in waiting:
            try:
                folder = target / (path.parent.relative_to(source) if source in path.parents else path.parent.name)
                self._library.set_path(id, files.place(path, folder, path.stem, path.suffix))
                if path.exists():
                    left_behind.append(path)
                files.drop_empty(path.parent, source)
                progress.step()
            except OSError as error:  # the song keeps working from where it is
                log.warning("Couldn't move %s: %s", path, error)
                failed.add(id)
                progress.step(failed=True)
        return left_behind

    # -- deleting --------------------------------------------------------

    def delete_tracks(self, ids: Sequence[int]) -> None:
        """Forget the songs now; their files follow in the background."""
        paths = self._library.remove(ids)
        self._events.publish("library.removed", {"ids": list(ids)})
        self._downloader.forget_tracks(ids)
        self._start(self._delete_files, paths)

    def _delete_files(self, paths: list[Path]) -> None:
        root = Path(self._settings["music_dir"])
        in_use = [path for path in paths if not files.delete(path)]
        for path in in_use:
            if not files.delete(path, _DELETE_PATIENCE):
                log.warning("Couldn't delete %s", path)
        for folder in {path.parent for path in paths}:
            files.drop_empty(folder, root)
        self._covers.prune(self._library.used_images())

    def _start(self, work, *args) -> None:
        threading.Thread(target=work, args=args, name="maintenance", daemon=True).start()


class _MoveProgress:
    def __init__(self, events: EventHub) -> None:
        self._events = events
        self._done = self._total = self._failed = 0
        self._published = 0.0

    def expect(self, count: int) -> None:
        self._total += count
        self._publish(finished=False)

    def step(self, failed: bool = False) -> None:
        self._done += 1
        self._failed += failed
        if time.monotonic() - self._published >= _EVENT_SECONDS:
            self._publish(finished=False)

    def finish(self) -> None:
        self._publish(finished=True)

    def _publish(self, finished: bool) -> None:
        self._published = time.monotonic()
        self._events.publish(
            "library.move", {"done": self._done, "total": self._total, "failed": self._failed, "finished": finished}
        )


def _is_moved(path: Path, source: Path, target: Path) -> bool:
    if target in source.parents and source in path.parents:
        return False  # the new folder contains the old one
    return target in path.parents
