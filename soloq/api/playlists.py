"""User playlists."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from . import check
from .errors import ApiError
from .http import Call, route

if TYPE_CHECKING:
    from ..container import Services


def routes(services: Services) -> list[Route]:
    playlists, events = services.playlists, services.events

    def existing(call: Call) -> int:
        if playlists.get(call.id) is None:
            raise ApiError("not_found", "This playlist no longer exists.")
        return call.id

    def publish(playlist_id: int) -> dict[str, Any] | None:
        playlist = playlists.get(playlist_id)
        if playlist:
            events.publish("playlist", playlist)
        return playlist

    def create(call: Call) -> dict[str, Any] | None:
        body = check.fields(call.body)
        name = check.name(body.get("name"))
        tracks = check.ids(body, "trackIds") if body.get("trackIds") is not None else []
        playlist_id = playlists.create(name)
        playlists.add(playlist_id, tracks)
        return publish(playlist_id)

    def rename(call: Call) -> None:
        name = check.name(check.fields(call.body).get("name"))
        playlists.rename(existing(call), name)
        publish(call.id)

    def delete(call: Call) -> None:
        playlists.delete(existing(call))
        events.publish("playlist.removed", {"id": call.id})

    def arrange(call: Call) -> None:
        playlists.arrange(check.ids(call.body))
        events.publish("playlists.order", {"ids": [playlist["id"] for playlist in playlists.all()]})

    def add(call: Call) -> dict[str, int]:
        ids = check.ids(call.body)
        added = playlists.add(existing(call), ids)
        publish(call.id)
        return {"added": added}

    def remove(call: Call) -> None:
        ids = check.ids(call.body)
        playlists.remove(existing(call), ids)
        publish(call.id)

    def reorder(call: Call) -> None:
        ids = check.ids(call.body)
        playlists.reorder(existing(call), ids)
        publish(call.id)

    def set_cover(call: Call) -> None:
        existing(call)
        playlists.set_cover(call.id, *services.covers.save(call.body))
        publish(call.id)

    def clear_cover(call: Call) -> None:
        playlists.set_cover(existing(call), None, None)
        publish(call.id)

    def recommend(call: Call) -> dict[str, Any]:
        return services.recommendations.for_playlist(existing(call), more=call.query.get("more") == "1")

    return [
        route("POST", "/api/playlists", create),
        route("PUT", "/api/playlists/order", arrange),
        route("PATCH", "/api/playlists/{id:int}", rename),
        route("DELETE", "/api/playlists/{id:int}", delete),
        route("POST", "/api/playlists/{id:int}/tracks", add),
        route("POST", "/api/playlists/{id:int}/remove", remove),
        route("PUT", "/api/playlists/{id:int}/order", reorder),
        route("GET", "/api/playlists/{id:int}/recommendations", recommend),
        route("PUT", "/api/playlists/{id:int}/cover", set_cover, raw=True),
        route("DELETE", "/api/playlists/{id:int}/cover", clear_cover),
    ]
