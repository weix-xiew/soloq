import time

import pytest
from conftest import online, video, wait_for

from soloq.services.errors import OnlineError, offline
from soloq.services.recommend import Recommendations, rank, seeds_of


def by(artist, number, **changes):
    return online(number, artists=[{"name": artist, "id": None}], **changes)


def service(app):
    return Recommendations(app.history, app.library, app.playlists, app.yt, app.events)


def test_ranking():
    radios = [
        [by("A", 1), by("B", 2), by("C", 3), by("C", 4), by("C", 5)],
        [by("D", 6), by("C", 3), by("B", 2, title="Song 2 (Official Video)", videoId=video(99))],
        [by("E", 7, available=False), by("F", 8), by("Known", 9), by("G", 10)],
    ]
    picked = rank(radios, {video(8)}, {"song 9|known"})
    # Two radios agree on 2 and 3, then the position counts. A third song by C would be one too many.
    assert [t["videoId"] for t in picked] == [video(n) for n in (2, 3, 1, 6, 4, 10)]


def test_a_video_of_a_known_song_is_no_suggestion():
    upload = by("Guest", 1, title="Star, Guest & Friend - The Song (Official Audio)")
    assert rank([[upload, by("Star", 2, title="Other - Song")]], set(), {"the song|star"}) == [by("Star", 2, title="Other - Song")]


def test_ranking_is_limited():
    assert len(rank([[by(f"Artist {n}", n) for n in range(60)]], set(), set())) == 24


@pytest.fixture
def liked(app, tmp_path):
    for number in (1, 2):
        id = app.library.add(online(number), path=tmp_path / f"{number}.mp3", size=1, quality="320", cover=None, color=None)
        app.history.record(id)
    app.yt.radios = {video(1): [online(10), online(11), online(2)], video(2): [online(11)]}
    return service(app)


def test_nothing_without_history(app):
    assert service(app).get() == {"tracks": [], "basedOn": [], "updated": None}
    assert app.yt.calls == []


def test_refresh_in_the_background(app, liked):
    assert liked.get()["tracks"] == []
    [event] = wait_for(lambda: app.events.of("recommendations"))
    assert [t["videoId"] for t in event["tracks"]] == [video(11), video(10)]
    assert sorted(event["basedOn"]) == ["Artist 1", "Artist 2"] and event["updated"] <= time.time()
    wait_for(lambda: not liked._refreshing)
    asked = len(app.yt.calls)
    assert liked.get() == event
    time.sleep(0.05)
    assert len(app.yt.calls) == asked, "fresh results are not fetched again"
    app.library.add(online(11), path=app.music / "x.mp3", size=1, quality="320", cover=None, color=None)
    assert [t["videoId"] for t in liked.get()["tracks"]] == [video(10)], "downloaded songs disappear at once"


def test_offline_keeps_the_last_result(app, liked):
    liked.get()
    [event] = wait_for(lambda: app.events.of("recommendations"))
    wait_for(lambda: not liked._refreshing)
    app.db.run("UPDATE cache SET created_at = created_at - 50000")
    app.yt.radios = {video(1): offline(), video(2): offline()}
    asked = len(app.yt.calls)
    assert liked.get()["tracks"] == event["tracks"]
    wait_for(lambda: len(app.yt.calls) == asked + 2 and not liked._refreshing)
    assert liked.get()["tracks"] == event["tracks"]
    assert len(app.yt.calls) == asked + 2, "no hammering while offline"
    assert len(app.events.of("recommendations")) == 1


# -- for one playlist ----------------------------------------------------------------


def songs(*entries):
    """(video number, artist, plays, liked)"""
    return [
        {"video_id": video(n), "key": f"song {n}|{artist.lower()}", "artist": artist, "plays": plays, "liked": liked}
        for n, artist, plays, liked in entries
    ]


def test_seeds_take_turns_between_artists():
    order = seeds_of(songs((1, "A", 0, False), (2, "B", 0, False), (3, "B", 4, False), (4, "C", 0, True), (5, "B", 0, False)))
    # B has most songs and plays, C a liked one. Within an artist the favourite comes first.
    assert [song["video_id"] for song in order] == [video(n) for n in (3, 4, 1, 2, 5)]
    assert seeds_of([]) == []


@pytest.fixture
def playlist(app):
    """Six songs by six artists, and radios that share a few songs."""
    id = app.playlists.create("Mine")
    app.playlists.add(id, [save(app, number) for number in range(1, 7)])
    app.yt.radios = {video(n): [online(n + 1), online(20), *(online(n * 100 + i) for i in range(10))] for n in range(1, 7)}
    return id


def save(app, number, **changes):
    path = app.music / f"{number}.mp3"
    return app.library.add(online(number, **changes), path=path, size=1, quality="320", cover=None, color=None)


def videos(result):
    return [track["videoId"] for track in result["tracks"]]


def asked(app):
    return [id for kind, id in app.yt.calls if kind == "radio"]


def test_playlist_suggestions(app, playlist):
    result = service(app).for_playlist(playlist)
    assert sorted(asked(app)) == [video(n) for n in range(1, 6)], "one seed per artist, five at most"
    assert result["basedOn"] == [f"Artist {n}" for n in range(1, 6)]
    assert videos(result)[0] == video(20), "what all radios agree on"
    assert len(result["tracks"]) == 30
    assert not set(videos(result)) & {video(n) for n in range(1, 7)}, "nothing that is in the playlist"
    assert service(app).for_playlist(playlist) == result
    assert len(asked(app)) == 5, "remembered across restarts"


def test_nothing_for_an_empty_playlist(app):
    assert service(app).for_playlist(app.playlists.create("Empty")) == {"tracks": [], "basedOn": []}
    assert app.yt.calls == []


def test_more_moves_on(app, playlist):
    recommendations = service(app)
    first = recommendations.for_playlist(playlist)
    second = recommendations.for_playlist(playlist, more=True)
    assert second["basedOn"] == ["Artist 6", *(f"Artist {n}" for n in range(1, 5))], "the unused song, then from the start"
    assert video(600) in videos(second) and not set(videos(first)) & set(videos(second))
    assert recommendations.for_playlist(playlist) == second
    third = recommendations.for_playlist(playlist, more=True)
    assert third["basedOn"][0] == "Artist 5" and len(asked(app)) == 15
    assert third["tracks"], "repeats earlier ones rather than showing nothing"


def test_added_songs_disappear_until_new_ones_are_needed(app, playlist):
    recommendations = service(app)
    first = recommendations.for_playlist(playlist)
    app.playlists.add(playlist, [save(app, 20)])
    assert videos(recommendations.for_playlist(playlist)) == videos(first)[1:]
    assert len(asked(app)) == 5
    for id in videos(first)[1:24]:
        app.playlists.add(playlist, [save(app, int(id[5:]))])
    recommendations.for_playlist(playlist)
    assert len(asked(app)) > 5


def test_a_removed_seed_and_a_day_make_it_outdated(app, playlist):
    recommendations = service(app)
    recommendations.for_playlist(playlist)
    app.playlists.remove(playlist, [1])
    recommendations.for_playlist(playlist)
    assert sorted(asked(app)[5:]) == [video(n) for n in range(2, 7)]
    app.db.run("UPDATE cache SET created_at = created_at - 90000")
    recommendations.for_playlist(playlist)
    assert len(asked(app)) > 10


def test_library_songs_stay_a_minority(app, playlist):
    for number in range(100, 110):
        save(app, number)
        save(app, number + 100)
    save(app, 999, title="Song 300", artists=[{"name": "Artist 300", "id": None}])
    result = videos(service(app).for_playlist(playlist))
    assert len(result) == 30
    assert len(set(result) & {video(n) for n in (*range(100, 110), *range(200, 210))}) == 10
    assert video(300) not in result, "another upload of a song that is already here"


def test_one_artist_may_fill_a_playlist_about_them(app):
    id = app.playlists.create("Fan")
    artists = [{"name": "Star", "id": None}]
    app.playlists.add(id, [save(app, 1, artists=artists)])
    app.yt.radios = {video(1): [online(n, artists=artists) for n in range(10, 30)]}
    assert len(service(app).for_playlist(id)["tracks"]) == 6


def test_failing_radios(app, playlist):
    recommendations = service(app)
    app.yt.radios[video(1)] = OnlineError("youtube", "No.")
    first = recommendations.for_playlist(playlist)
    assert first["basedOn"] == [f"Artist {n}" for n in range(2, 6)] and first["tracks"]
    app.yt.radios = {video(n): offline() for n in range(1, 7)}
    app.db.run("UPDATE cache SET created_at = created_at - 90000")
    assert recommendations.for_playlist(playlist) == first, "older ones are better than none"
    with pytest.raises(OnlineError, match="internet"):
        recommendations.for_playlist(playlist, more=True)
    app.history.clear()
    with pytest.raises(OnlineError):
        recommendations.for_playlist(playlist)


def test_forgotten_with_the_playlist_and_the_history(app, playlist):
    recommendations = service(app)
    recommendations.for_playlist(playlist)
    app.history.clear()
    assert app.db.one("SELECT COUNT(*) AS n FROM cache")["n"] == 0
    recommendations.for_playlist(playlist)
    app.playlists.delete(playlist)
    assert app.db.one("SELECT COUNT(*) AS n FROM cache")["n"] == 0
