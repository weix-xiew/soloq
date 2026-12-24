"""Start-up data, settings, player state, disk use and the window."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from .. import __version__
from ..services import ffmpeg
from . import check
from .http import Call, route
from .shell import PlayerStatus, Shell

if TYPE_CHECKING:
    from ..container import Services


def routes(services: Services, shell: Shell) -> list[Route]:
    settings, library, events, updater = services.settings, services.library, services.events, services.updater

    def bootstrap(call: Call) -> dict[str, Any]:
        return {
            "version": __version__,
            "desktop": shell.desktop,
            "ffmpeg": _ffmpeg(),
            "library": library.snapshot(),
            "playlists": services.playlists.all(),
            "settings": settings.public(),
            "player": settings.private("player"),
            "downloads": services.downloader.snapshot(),
            "update": services.app_update.status(),
            "tools": services.tools.status(),
        }

    def change_settings(call: Call) -> dict[str, Any]:
        changes = check.fields(call.body)
        values = settings.update(changes)
        if "parallel_downloads" in changes:
            services.downloader.wake()
        events.publish("settings", values)
        return values

    def pick_folder(call: Call) -> dict[str, str | None]:
        return {"path": shell.pick_folder(_nearest(Path(settings["music_dir"])))}

    def move_library(call: Call) -> None:
        services.maintenance.move_library(check.name(check.fields(call.body).get("path"), "The folder", limit=1000))

    def system(call: Call) -> dict[str, Any]:
        return {
            **library.totals(),
            "freeBytes": _free_bytes(Path(settings["music_dir"])),
            "ffmpeg": _ffmpeg(),
            "engine": updater.status(),
        }

    def engine(call: Call) -> dict[str, Any]:
        actions = {"check": updater.check, "update": updater.update}
        return actions[check.choice(check.fields(call.body).get("action"), actions, "The action")]()

    def clear_history(call: Call) -> None:
        services.history.clear()
        events.publish("library", library.snapshot())
        events.publish("recommendations", services.recommendations.get())

    def save_player(call: Call) -> None:
        settings.set_private("player", call.body)

    def player_status(call: Call) -> None:
        body = check.fields(call.body)
        title, artist = (str(body.get(field) or "")[: check.MAX_NAME] for field in ("title", "artist"))
        liked = None if body.get("liked") is None else check.boolean(body, "liked")
        shell.player_changed(PlayerStatus(check.boolean(body, "playing"), title, artist, liked))

    return [
        route("GET", "/api/bootstrap", bootstrap),
        route("PATCH", "/api/settings", change_settings),
        route("POST", "/api/settings/pick-folder", pick_folder),
        route("POST", "/api/settings/move-library", move_library),
        route("GET", "/api/system", system),
        route("POST", "/api/system/engine", engine),
        route("POST", "/api/history/clear", clear_history),
        route("PUT", "/api/player", save_player),
        route("POST", "/api/player/status", player_status),
        route("POST", "/api/window/fullscreen", lambda call: shell.fullscreen(check.boolean(call.body, "on"))),
        route("POST", "/api/window/show", lambda call: shell.show()),  # used by a second start of the app
    ]


def _ffmpeg() -> str | None:
    found = ffmpeg.find()
    return str(found) if found else None


def _nearest(folder: Path) -> Path:
    """The folder itself or the closest parent that exists."""
    return next((path for path in (folder, *folder.parents) if path.is_dir()), Path.home())


def _free_bytes(folder: Path) -> int:
    try:
        return shutil.disk_usage(_nearest(folder)).free
    except OSError:
        return 0
