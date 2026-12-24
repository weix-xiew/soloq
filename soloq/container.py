"""Builds the services and wires them together."""

from __future__ import annotations

import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .core.events import EventHub
from .core.paths import Paths
from .data.db import Database
from .data.history import History
from .data.library import Library
from .data.playlists import Playlists
from .data.settings import Settings


class Services:
    def __init__(self, paths: Paths, *, convert: bool = True) -> None:
        self.paths = paths
        self._log = _open_log(paths.log)

        from .services import updater

        updater.activate(paths.engine)  # has to happen before the modules below import yt_dlp

        from .services.app_update import AppUpdate
        from .services.covers import Covers
        from .services.downloader import Downloader
        from .services.lyrics import Lyrics
        from .services.maintenance import Maintenance
        from .services.recommend import Recommendations
        from .services.streams import Streams
        from .services.tools import Tools
        from .services.ytmusic import YouTubeMusic

        self.db = Database(paths.database)
        self.settings = Settings(self.db)
        self.library = Library(self.db)
        self.playlists = Playlists(self.db)
        self.history = History(self.db)
        self.events = EventHub()
        self.yt = YouTubeMusic()
        self.lyrics = Lyrics(YouTubeMusic(), self.history)
        self.covers = Covers(paths.covers)
        self.streams = Streams(paths.cache)
        self.downloader = Downloader(
            self.db, self.library, self.playlists, self.settings, self.yt, self.covers, self.events, paths, convert=convert
        )
        self.recommendations = Recommendations(self.history, self.library, self.playlists, self.yt, self.events)
        self.maintenance = Maintenance(self.library, self.settings, self.covers, self.events, self.downloader)
        self.updater = updater.Updater(paths.engine)
        self.tools = Tools(paths.tools, self.events, on_ready=self.downloader.wake)
        self.app_update = AppUpdate(paths.update, self.settings, self.events)
        self._stop_lock = threading.Lock()
        self._stopped = False

    def start(self) -> None:
        self.downloader.start()
        self.maintenance.check_files()  # also removes covers that nothing uses any more
        self.app_update.start()

    def stop(self) -> None:
        with self._stop_lock:
            if self._stopped:
                return
            self._stopped = True
        self.app_update.stop()
        self.tools.stop()
        self.downloader.stop()
        self.db.close()
        logging.getLogger().removeHandler(self._log)
        self._log.close()


def _open_log(path: Path) -> logging.Handler:
    """Warnings and errors of the app and its libraries, at most two small files."""
    handler = RotatingFileHandler(path, maxBytes=512 * 1024, backupCount=1, encoding="utf-8", delay=True)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
    return handler
