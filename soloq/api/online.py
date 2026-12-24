"""YouTube Music: search, artist, album and playlist pages, pasted links, streams, recommendations."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from ..services import links
from . import check
from .errors import ApiError
from .http import Call, route

if TYPE_CHECKING:
    from ..container import Services

_TYPES = ("all", "songs", "artists", "albums", "playlists")
_MAX_SONGS = 1000


def routes(services: Services) -> list[Route]:
    yt = services.yt

    def search(call: Call) -> dict[str, Any]:
        kind = check.choice(call.query.get("type", "all"), _TYPES, "The type")
        return yt.search(check.name(call.query.get("q", ""), "The search"), kind)

    def suggest(call: Call) -> list[str]:
        text = " ".join(call.query.get("q", "").split())[: check.MAX_NAME]
        return yt.suggest(text) if text else []

    def resolve(call: Call) -> dict[str, Any]:
        return links.resolve(yt, check.name(call.query.get("url", ""), "The link", limit=2000))

    def page(load):
        return lambda call: load(check.youtube_id(call.params["yt_id"]))

    def prepare(call: Call) -> None:
        services.streams.prepare(check.video_id(call.params["video_id"]))

    def songs(call: Call) -> list[dict[str, Any]]:
        ids = check.fields(call.body).get("ids")
        if not isinstance(ids, list) or not 0 < len(ids) <= _MAX_SONGS:
            raise ApiError("invalid", f"Ask for 1 to {_MAX_SONGS} songs.")
        return yt.songs([check.video_id(id) for id in ids])

    def lyrics(call: Call) -> dict[str, Any]:
        title = " ".join(call.query.get("title", "").split())[: check.MAX_NAME]
        try:
            duration = float(call.query.get("duration", ""))
        except ValueError:
            duration = None
        video_id = check.video_id(call.params["video_id"])
        artists = [" ".join(name.split())[: check.MAX_NAME] for name in call.query.get("artists", "").split("\n")[:6] if name.strip()]
        if call.query.get("words"):
            return services.lyrics.words(video_id, title, artists, duration)
        return services.lyrics.get(video_id, title, artists, duration)

    def color(call: Call) -> dict[str, str | None]:
        return {"color": services.covers.color(check.name(call.query.get("url", ""), "The address", limit=2000))}

    return [
        route("GET", "/api/yt/search", search),
        route("GET", "/api/yt/suggest", suggest),
        route("GET", "/api/yt/resolve", resolve),
        route("GET", "/api/yt/artist/{yt_id}", page(yt.artist)),
        route("GET", "/api/yt/album/{yt_id}", page(yt.album)),
        route("GET", "/api/yt/playlist/{yt_id}", page(yt.playlist)),
        route("POST", "/api/yt/stream/{video_id}", prepare),
        route("POST", "/api/yt/songs", songs),
        route("GET", "/api/lyrics/{video_id}", lyrics),
        route("GET", "/api/yt/color", color),
        route("GET", "/api/recommendations", lambda call: services.recommendations.get()),
    ]
