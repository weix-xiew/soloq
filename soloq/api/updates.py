"""New versions of SoloQ, and the programs it can fetch for itself."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from . import check
from .http import Call, route

if TYPE_CHECKING:
    from ..container import Services


def routes(services: Services) -> list[Route]:
    update, tools = services.app_update, services.tools

    def act(call: Call) -> dict[str, Any]:
        actions = {"check": update.check, "download": update.download, "install": update.install}
        actions[check.choice(check.fields(call.body).get("action"), actions, "The action")]()
        return update.status()

    return [
        route("GET", "/api/update", lambda call: update.status()),
        route("POST", "/api/update", act),
        route("POST", "/api/tools/ffmpeg", lambda call: tools.install()),
    ]
