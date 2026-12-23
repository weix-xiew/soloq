"""The download queue."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from ..data.settings import Settings
from . import check
from .errors import ApiError
from .http import Call, route

if TYPE_CHECKING:
    from ..container import Services


def require_rights(settings: Settings) -> None:
    if not settings["rights_ack"]:
        raise ApiError("rights_required", "Confirm first that you only download music you have the rights to.")


def routes(services: Services) -> list[Route]:
    downloader, playlists = services.downloader, services.playlists
    one = {
        "pause": downloader.pause,
        "resume": downloader.resume,
        "cancel": downloader.cancel,
        "retry": downloader.retry,
        "force": downloader.force,
    }
    all_jobs = {"pause": downloader.pause_all, "resume": downloader.resume_all, "clear": downloader.clear_finished}

    def enqueue(call: Call) -> dict[str, Any]:
        body = check.fields(call.body)
        tracks = check.online_tracks(body.get("tracks"))
        force = check.boolean(body, "force") if body.get("force") is not None else False
        require_rights(services.settings)
        playlist_id = target(body["playlist"]) if body.get("playlist") is not None else None
        result = downloader.enqueue(tracks, playlist_id=playlist_id, force=force)
        return {**result, "playlistId": playlist_id}

    def target(value: Any) -> int:
        """The playlist to download into: an existing one, or a new one for an imported playlist."""
        if "id" in check.fields(value):
            [playlist_id] = check.ids({"id": [value["id"]]}, "id")
            if playlists.get(playlist_id) is None:
                raise ApiError("not_found", "This playlist no longer exists.")
            return playlist_id
        name = check.name(value.get("name"))
        source = check.youtube_id(value["sourceId"]) if value.get("sourceId") is not None else None
        playlist_id = playlists.by_source(source) if source else None
        if playlist_id is None:
            playlist_id = playlists.create(name, source)
            services.events.publish("playlist", playlists.get(playlist_id))
        return playlist_id

    def act(call: Call) -> None:
        one[check.choice(call.params["action"], one, "The action")](call.id)

    def act_on_all(call: Call) -> None:
        all_jobs[check.choice(call.params["action"], all_jobs, "The action")]()

    return [
        route("POST", "/api/downloads", enqueue),
        route("POST", "/api/downloads/{id:int}/{action}", act),
        route("POST", "/api/downloads/{action}", act_on_all),
    ]
