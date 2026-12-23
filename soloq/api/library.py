"""Tracks: likes, tags, listens, deleting."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from ..services import tags
from . import check
from .downloads import require_rights
from .errors import ApiError
from .http import Call, log, route
from .shell import Shell

if TYPE_CHECKING:
    from ..container import Services


def routes(services: Services, shell: Shell) -> list[Route]:
    library, events = services.library, services.events

    def existing(call: Call) -> dict[str, Any]:
        """The track with its album and artists, as in a `library` event."""
        bundle = library.bundle([call.id])
        if not bundle["tracks"]:
            raise ApiError("not_found", "This song is no longer in your library.")
        return bundle

    def publish(ids: list[int]) -> None:
        events.publish("library", library.bundle(ids))

    def like(call: Call) -> None:
        ids, liked = check.ids(call.body), check.boolean(call.body, "liked")
        library.set_liked(ids, liked)
        publish(ids)

    def edit(call: Call) -> None:
        body = check.fields(call.body)
        title = check.name(body.get("title"), "The title")
        artists = body.get("artists")
        if not isinstance(artists, list) or not artists:
            raise ApiError("invalid", "Enter at least one artist.")
        artists = list(dict.fromkeys(check.name(artist, "The artist") for artist in artists))
        album = None if body.get("album") in (None, "") else check.name(body["album"], "The album")
        existing(call)
        library.edit(call.id, title, artists, album)
        publish([call.id])
        write_tags(library.bundle([call.id]), artists)

    def write_tags(bundle: dict[str, Any], artists: list[str]) -> None:
        track, albums = bundle["tracks"][0], bundle["albums"]
        path = library.path(track["id"])
        if path is None or not path.is_file():
            return
        cover = services.covers.path(track["cover"]) if track["cover"] else None
        try:
            tags.write(
                path,
                title=track["title"],
                artists=artists,
                album=albums[0]["title"] if albums else None,
                track_no=track["trackNo"],
                year=albums[0]["year"] if albums else None,
                video_id=track["videoId"],
                cover=cover.read_bytes() if cover else None,
            )
        except Exception as error:  # locked or read-only file, damaged tags
            log.warning("Could not write tags to %s", path, exc_info=error)
            raise ApiError(
                "invalid", "Saved in SoloQ, but the MP3 file itself couldn't be changed. Another app may be using it."
            ) from error

    def delete(call: Call) -> None:
        services.maintenance.delete_tracks(check.ids(call.body))

    def play(call: Call) -> None:
        if not services.history.record(call.id):
            raise ApiError("not_found", "This song is no longer in your library.")
        publish([call.id])

    def redownload(call: Call) -> None:
        bundle = existing(call)
        track = bundle["tracks"][0]
        path = library.path(call.id)
        if path and path.is_file():  # it came back, for example with a reconnected drive
            library.set_missing([(call.id, False)])
            publish([call.id])
            return
        require_rights(services.settings)
        library.set_missing([(call.id, True)])
        publish([call.id])
        services.downloader.enqueue([as_online(track, bundle)], force=True)

    def reveal(call: Call) -> None:
        existing(call)
        path = library.path(call.id)
        if path is None or not path.is_file():
            library.set_missing([(call.id, True)])
            publish([call.id])
            raise ApiError("not_found", "The file is no longer there. You can download the song again.")
        shell.reveal(path)

    return [
        route("POST", "/api/tracks/like", like),
        route("POST", "/api/tracks/delete", delete),
        route("PATCH", "/api/tracks/{id:int}", edit),
        route("POST", "/api/tracks/{id:int}/play", play),
        route("POST", "/api/tracks/{id:int}/redownload", redownload),
        route("POST", "/api/tracks/{id:int}/reveal", reveal),
    ]


def as_online(track: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    """The library's knowledge of a track in the shape the downloader takes."""
    artists = {artist["id"]: artist for artist in bundle["artists"]}
    album = bundle["albums"][0] if bundle["albums"] else None
    return {
        "videoId": track["videoId"],
        "title": track["title"],
        "artists": [{"name": artists[i]["name"], "id": artists[i]["ytId"]} for i in track["artistIds"]],
        "album": {"name": album["title"], "id": album["ytId"]} if album else None,
        "duration": track["duration"],
        "thumb": None,
        "available": True,
        "explicit": False,
        "year": album["year"] if album else None,
        "trackNo": track["trackNo"],
    }
