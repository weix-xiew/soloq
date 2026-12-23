"""`python -m soloq` opens the app; `--serve` runs only its server, for development and tests."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from pathlib import Path


def main() -> int | None:
    """Also the entry point of the packaged SoloQ.exe."""
    parser = argparse.ArgumentParser(prog="soloq", description="SoloQ, a music player with an offline library.")
    parser.add_argument("--serve", action="store_true", help="run only the server and print its address")
    parser.add_argument("--port", type=int, help="port for --serve (default: any free one)")
    parser.add_argument("--install", metavar="FOLDER", type=Path, help=argparse.SUPPRESS)  # see desktop/install.py
    parser.add_argument("--after", metavar="PID", type=int, default=0, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.serve:
        return serve(options.port)

    if options.install:
        from soloq.desktop import install

        return install.run(options.install, options.after)

    from soloq.desktop import app, win32

    code = app.main()
    logging.shutdown()
    win32.end_process(code)  # everything is saved and closed by now
    return code


def serve(port: int | None) -> int:
    from soloq.api.app import create_app
    from soloq.api.security import Session
    from soloq.api.server import Server
    from soloq.api.shell import NoShell
    from soloq.container import Services
    from soloq.core.paths import Paths
    from soloq.desktop.instance import Instance

    signal.signal(signal.SIGBREAK, signal.default_int_handler)  # Ctrl+Break ends it as cleanly as Ctrl+C
    paths = Paths()
    instance = Instance(paths)
    if not instance.claim():
        print(f"SoloQ is already running with the data in {paths.root}.", file=sys.stderr)
        return 1
    server = Server(port)
    services = Services(paths)
    session = Session(server.port, os.environ.get("SOLOQ_TOKEN"))
    try:
        server.start(create_app(services, session, NoShell()), services.events)
        services.start()
        print(session.url, flush=True)
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        services.stop()
        instance.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
