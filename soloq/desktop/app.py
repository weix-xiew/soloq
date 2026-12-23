"""Starts and stops the parts of the desktop app in the right order."""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

from ..api.app import create_app
from ..api.security import Session
from ..api.server import Server
from ..container import Services
from ..core.paths import Paths
from . import install, win32
from .instance import Instance
from .window import StartError, Window

log = logging.getLogger("soloq")


def main() -> int:
    """Run SoloQ with its window; returns the exit code."""
    win32.set_app_id("SoloQ.Player")
    paths: Paths | None = None
    services: Services | None = None
    instance: Instance | None = None
    server: Server | None = None
    try:
        paths = Paths()
        instance = Instance(paths)
        if not instance.claim_or_show():
            return 0
        if install.at_start(paths):
            return 0
        win32.create_mutex("SoloQ.Running")  # tools/SoloQ.iss asks for it before uninstalling
        if getattr(sys, "frozen", False):
            install.tell_windows(Path(sys.executable).parent)
        services = Services(paths)
        # The same port as last time keeps the browser's cache of covers and scripts useful.
        server = Server(preferred=services.settings.private("port"))
        services.settings.set_private("port", server.port)
        session = Session(server.port)
        window = Window(session.url, services.settings, services.events, paths)

        def update() -> None:
            problem = install.launch(paths)
            if problem:
                services.app_update.report(problem)
            else:
                window.quit()  # the new version waits until this process has ended

        services.app_update.on_install = lambda: threading.Thread(target=update, name="install").start()
        server.start(create_app(services, session, window), services.events)
        instance.announce(session)
        services.start()
        window.run()
        return 0
    except TimeoutError:
        win32.message_box("SoloQ is already running but doesn't respond. End it in Task Manager and start it again.")
    except StartError as error:
        win32.message_box(str(error))
    except Exception:
        log.exception("SoloQ stopped with an error")
        where = f" The details are in {paths.log}." if paths else ""
        win32.message_box(f"SoloQ couldn't start or had to stop because of an unexpected error.{where}")
    finally:
        for part in (server, services):
            if part:
                part.stop()
        if instance:
            instance.release()
    return 1
