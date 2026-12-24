"""ytmusicapi answers, trimmed to the fields that matter, turned into SoloQ's shapes."""

import pytest
import requests
from ytmusicapi.exceptions import YTMusicServerError

from soloq.services import ytdlp
from soloq.services.errors import OnlineError
from soloq.services.ytmusic import YouTubeMusic

COVER = [{"url": "https://yt3.googleusercontent.com/abc=w60-h60-l90-rj", "width": 60}, {"url": "https://yt3.googleusercontent.com/abc=w120-h120", "width": 120}]
SQUARE = "https://yt3.googleusercontent.com/abc=w544-h544-p-l90-rj"
FRAME = [{"url": "https://i.ytimg.com/vi/x/hqdefault.jpg", "width": 400}]
GONE = YTMusicServerError("No content returned by the server.")


def song(id, title, artist, album="Record", **more):
    return {
        "videoId": id, "title": title, "artists": [{"name": artist, "id": "UC1"}], "duration_seconds": 200, "thumbnails": COVER,
        "album": {"name": album, "id": "MPREb_1"} if album else None, "isAvailable": True, "year": "2001", **more,
    }  # fmt: skip


def watch(id, title, artist, kind="MUSIC_VIDEO_TYPE_OMV", **more):
    return {
        "videoId": id, "title": title, "artists": [{"name": artist, "id": "UC1"}], "length": "3:34",
        "thumbnail": FRAME, "videoType": kind, **more,
    }  # fmt: skip


class Client:
    """Each attribute is what the ytmusicapi method of that name returns or raises."""

    def __init__(self, **answers):
        self.answers = answers
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **options):
            self.calls.append(name)
            answer = self.answers.get(name, KeyError("Unable to find 'contents'"))
            answer = answer(*args, **options) if callable(answer) else answer
            if isinstance(answer, Exception):
                raise answer
            return answer

        return call


def music(**answers):
    yt = YouTubeMusic()
    yt._client = Client(**answers)
    return yt


def error_of(question):
    with pytest.raises(OnlineError) as error:
        question()
    return error.value


# -- search ----------------------------------------------------------------


def test_search_all():
    answers = {
        "songs": [song("a" * 11, "One", "A"), {**song(None, "Gone", "A"), "videoId": None}],
        "artists": [{"artist": "A", "browseId": "UC1", "thumbnails": COVER}],
        "albums": [{"title": "Record", "browseId": "MPREb_1", "type": "EP", "year": "2001", "artists": [{"name": "A", "id": "UC1"}], "thumbnails": COVER}],
        "playlists": [{"title": "Mix", "browseId": "VLPL1", "author": "Someone", "itemCount": "1,234 songs", "thumbnails": COVER}],
    }  # fmt: skip
    found = music(search=lambda q, filter, limit: answers[filter]).search("  a ")
    assert found["songs"] == [
        {
            "videoId": "a" * 11, "title": "One", "artists": [{"name": "A", "id": "UC1"}], "album": {"name": "Record", "id": "MPREb_1"},
            "duration": 200, "thumb": SQUARE, "available": True, "explicit": False, "year": 2001, "trackNo": None,
        }
    ]  # fmt: skip
    assert found["artists"] == [{"id": "UC1", "name": "A", "thumb": SQUARE, "subtitle": "Artist"}]
    assert found["albums"][0]["type"] == "EP" and found["albums"][0]["year"] == 2001
    assert found["playlists"] == [{"id": "PL1", "title": "Mix", "author": "Someone", "count": 1234, "thumb": SQUARE}]


def test_search_survives_one_broken_part():
    yt = music(search=lambda q, filter, limit: TypeError("parser") if filter == "albums" else [])
    assert yt.search("a") == {"songs": [], "artists": [], "albums": [], "playlists": []}
    assert error_of(lambda: music(search=requests.ConnectionError()).search("a")).code == "offline"
    assert error_of(lambda: yt.search("a", "podcasts")).code == "invalid"


def test_answers_are_cached_but_failures_are_not():
    yt = music(search=[song("a" * 11, "One", "A")])
    assert yt.search("One", "songs") == yt.search(" one ", "songs")
    assert len(yt._client.calls) == 1
    yt = music(get_album=GONE)
    for _ in range(2):
        assert error_of(lambda: yt.album("MPREb_x")).code == "not_found"
    assert len(yt._client.calls) == 2


# -- one video -------------------------------------------------------------


def test_track_that_is_a_song():
    track = music(get_watch_playlist={"tracks": [watch("a" * 11, "One", "A", "MUSIC_VIDEO_TYPE_ATV", album={"name": "R", "id": "M"})]}).track("a" * 11)
    assert (track["title"], track["album"], track["duration"]) == ("One", {"name": "R", "id": "M"}, 214)


def test_music_video_uses_its_counterpart():
    counterpart = watch("b" * 11, "One", "A", "MUSIC_VIDEO_TYPE_ATV", album={"name": "R", "id": "M"}, year="1999", thumbnail=COVER)
    yt = music(get_watch_playlist={"tracks": [watch("a" * 11, "One (Official Video)", "A", counterpart=counterpart)]})
    for id in ("a" * 11, "b" * 11):  # the same entry answers for both of its ids
        track = yt.track(id)
        assert (track["videoId"], track["title"], track["album"]["name"]) == (id, "One", "R")
        assert (track["thumb"], track["year"]) == (SQUARE, 1999)


@pytest.mark.parametrize(
    ("title", "channel", "kind"),
    [
        ("One (Official Video)", "The Band", "MUSIC_VIDEO_TYPE_OMV"),
        ("The Band - One [Lyrics]", "Some Uploader", "MUSIC_VIDEO_TYPE_UGC"),
        ("The Band ft. Guest – One", "TheBandVEVO", "MUSIC_VIDEO_TYPE_UGC"),
        ("One - The Band", "Some Uploader", "MUSIC_VIDEO_TYPE_UGC"),
        ("The Band | One", "Some Uploader", "MUSIC_VIDEO_TYPE_UGC"),
        ("One", "The Band - Topic", "MUSIC_VIDEO_TYPE_UGC"),
    ],
)
def test_upload_is_matched_with_the_album_version(title, channel, kind):
    results = [song("c" * 11, "One (Live)", "The Band"), song("d" * 11, "One", "Tribute"), song("e" * 11, "One", "The Band")]
    track = music(get_watch_playlist={"tracks": [watch("a" * 11, title, channel, kind)]}, search=results).track("a" * 11)
    assert (track["videoId"], track["title"], track["artists"][0]["name"]) == ("a" * 11, "One", "The Band")
    assert track["album"]["name"] == "Record" and track["thumb"] == SQUARE and track["duration"] == 214


@pytest.mark.parametrize(
    ("title", "artist", "name"),
    [
        ("Me at the zoo", "jawed", "Me at the zoo"),
        ("Garage Band - Demo 3 (Official Audio)", "Garage Band", "Demo 3"),
        ("How to stay calm | Speaker | TED", "jawed", "How to stay calm | Speaker | TED"),
    ],
)
def test_other_uploads_keep_their_own_picture(title, artist, name):
    yt = music(get_watch_playlist={"tracks": [watch("a" * 11, title, "jawed", "MUSIC_VIDEO_TYPE_UGC")]}, search=[song("e" * 11, "Zoo", "Else")])
    track = yt.track("a" * 11)
    assert (track["artists"], track["title"]) == ([{"name": artist, "id": None}], name)
    assert track["album"] is None and track["thumb"] == FRAME[0]["url"]


def test_video_unknown_to_the_queue():
    details = {"videoDetails": {"title": "Talk", "author": "Channel", "lengthSeconds": "90", "thumbnail": {"thumbnails": FRAME}}}
    track = music(get_watch_playlist=GONE, get_song=details, search=[]).track("a" * 11)
    assert (track["title"], track["duration"], track["artists"][0]["name"]) == ("Talk", 90, "Channel")
    assert error_of(lambda: music(get_watch_playlist=GONE, get_song={}).track("a" * 11)).code == "not_found"
    assert error_of(lambda: music(get_watch_playlist=requests.Timeout()).track("a" * 11)).code == "offline"


def test_radio_leaves_out_the_seed():
    tracks = [watch(letter * 11, letter, "A") for letter in "abcd"]
    assert [t["title"] for t in music(get_watch_playlist={"tracks": tracks}).radio("a" * 11, 2)] == ["b", "c"]


# -- pages -----------------------------------------------------------------


def test_album_prefers_the_audio_version():
    tracks = [
        {**song("v" * 11, "One", "A"), "album": "Record", "thumbnails": None, "trackNumber": 1,
         "videoType": "MUSIC_VIDEO_TYPE_OMV", "creditsBrowseId": "MPTC" + "s" * 11},
        {**song("w" * 11, "Two", "A"), "album": "Record", "thumbnails": None, "trackNumber": 2, "artists": None,
         "videoType": "MUSIC_VIDEO_TYPE_ATV", "creditsBrowseId": "MPTC" + "x" * 11},
        {**song(None, "Three", "A"), "album": "Record", "thumbnails": None, "isAvailable": False},
    ]  # fmt: skip
    raw = {"title": "Record", "type": "Album", "year": "2001", "artists": [{"name": "A", "id": "UC1"}], "thumbnails": COVER, "tracks": tracks}
    page = music(get_album=raw).album("MPREb_1")
    assert (page["id"], page["year"], page["thumb"]) == ("MPREb_1", 2001, SQUARE)
    assert [t["videoId"] for t in page["tracks"]] == ["s" * 11, "w" * 11, None]
    assert [t["available"] for t in page["tracks"]] == [True, True, False]
    assert all(t["album"] == {"name": "Record", "id": "MPREb_1"} and t["thumb"] == SQUARE for t in page["tracks"])
    assert page["tracks"][1]["artists"] == [{"name": "A", "id": "UC1"}] and page["tracks"][1]["trackNo"] == 2


def test_music_playlist_needs_no_second_look(monkeypatch):
    monkeypatch.setattr(ytdlp, "list_playlist", lambda id: pytest.fail("not needed"))
    raw = {"title": "Hits", "author": {"name": "Me", "id": "UC9"}, "trackCount": 1, "thumbnails": COVER, "tracks": [song("a" * 11, "One", "A")]}
    page = music(get_playlist=raw).playlist("PL1")
    assert (page["id"], page["title"], page["author"], page["count"], page["thumb"]) == ("PL1", "Hits", "Me", 1, SQUARE)


def test_ordinary_playlist_is_completed_from_youtube(monkeypatch):
    greyed = {**song(None, "Talk", "Me", None), "isAvailable": False}
    raw = {"title": "Mixed", "trackCount": 4, "tracks": [song("a" * 11, "One", "A"), greyed]}
    entries = [
        {"id": "b" * 11, "title": "The Band - Live at home", "channel": "Me", "duration": 61.0, "thumbnails": FRAME},
        {"id": "a" * 11, "title": "A - One (Official Video)", "channel": "AVEVO"},
        {"id": "c" * 11, "title": "[Private video]"},
    ]
    monkeypatch.setattr(ytdlp, "list_playlist", lambda id: {"title": "x", "uploader": "Me", "entries": entries})
    page = music(get_playlist=raw).playlist("PL1")
    assert [(t["videoId"][0], t["title"], t["available"]) for t in page["tracks"]] == [
        ("b", "Live at home", True), ("a", "One", True), ("c", "[Private video]", False),
    ]  # fmt: skip
    assert page["tracks"][0]["duration"] == 61 and page["author"] == "Me" and page["count"] == 3


def test_private_playlist(monkeypatch):
    def refuse(id):
        raise OnlineError("youtube", "x")

    monkeypatch.setattr(ytdlp, "list_playlist", refuse)
    error = error_of(lambda: music().playlist("PL1"))
    assert error.code == "not_found" and "private" in error.message


def test_mix():
    page = music(get_watch_playlist={"tracks": [watch("a" * 11, "One", "A")]}).playlist("RDabc")
    assert (page["title"], page["author"], page["count"]) == ("One mix", "YouTube", 1)


def test_artist_page_is_completed():
    raw = {
        "name": "A", "monthlyListeners": "75.8M", "thumbnails": COVER,
        "songs": {"browseId": "VLOLAK", "results": [song("a" * 11, "One", "A")]},
        "albums": {"browseId": "MPAD1", "params": "p", "results": []},
        "singles": {"results": [{"title": "Single", "browseId": "MPREb_3", "year": "2024"}]},
    }  # fmt: skip
    yt = music(
        get_artist=raw, get_playlist={"tracks": [song("a" * 11, "One", "A"), song("b" * 11, "Two", "A")]},
        get_artist_albums=[{"title": "Record", "browseId": "MPREb_1", "type": "Album", "year": "2001"}],
    )  # fmt: skip
    page = yt.artist("UC1")
    assert (page["name"], page["subtitle"], page["thumb"]) == ("A", "75.8M monthly listeners", SQUARE)
    assert [t["title"] for t in page["songs"]] == ["One", "Two"]
    assert page["albums"][0]["artists"] == [{"name": "A", "id": "UC1"}]
    assert (page["singles"][0]["type"], page["singles"][0]["year"]) == ("Single", 2024)


def test_ordinary_channel():
    videos = {"results": [{"title": "Talk", "videoId": "a" * 11, "thumbnails": FRAME}]}
    page = music(get_user={"name": "Channel", "videos": videos}).artist("UC2")
    assert page["songs"][0]["artists"] == [{"name": "Channel", "id": "UC2"}] and page["albums"] == []
    assert error_of(lambda: music(get_user={"name": "Empty"}).artist("UC2")).code == "not_found"


# -- yt-dlp errors ---------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "code", "part"),
    [
        ("Sign in to confirm you’re not a bot. Use --cookies", "youtube", "limiting requests"),
        ("Unable to download API page: HTTP Error 429: Too Many Requests", "youtube", "limiting requests"),
        ("Private video. Sign in if you've been granted access", "youtube", "private"),
        ("Join this channel to get access to members-only content", "youtube", "members"),
        ("Sign in to confirm your age. This video may be inappropriate for some users.", "youtube", "adults"),
        ("The uploader has not made this video available in your country", "youtube", "your country"),
        ("This video contains content from X, who has blocked it in your country on copyright grounds", "youtube", "your country"),
        ("This video has been removed by the uploader", "youtube", "removed"),
        ("This video is no longer available because the YouTube account associated with this video has been terminated.", "youtube", "removed"),
        ("This video is DRM protected", "youtube", "DRM"),
        ("Premieres in 3 hours", "youtube", "premiered"),
        ("Video unavailable", "youtube", "isn't available"),
        ("This live stream recording is not available.", "youtube", "isn't available"),
        ("Requested format is not available. Use --list-formats", "youtube", "any audio"),
        ("<urlopen error [Errno 11001] getaddrinfo failed>", "offline", "internet"),
        ("The read operation timed out", "offline", "internet"),
        ("unable to download video data: HTTP Error 403: Forbidden", "youtube", "refused"),
        ("something new in the current parent", "youtube", "download engine"),
    ],
)
def test_ytdlp_errors_in_plain_english(said, code, part):
    from yt_dlp.utils import DownloadError, ExtractorError

    cause = ExtractorError(said, expected=True)
    error = ytdlp.explain(DownloadError("ERROR: [youtube] failed", (ExtractorError, cause, None)))
    assert (error.code, part in error.message) == (code, True), error.message
    assert error.temporary == (code == "offline" or "403" in said)
    assert error.limited == ("limiting" in part)


class FakeYoutubeDL:
    """Answers with the formats a lookup finds, depending on whether a JavaScript runtime may be used."""

    plain: object = None
    with_runtime: object = None
    asked: list[bool] = []

    def __init__(self, options):
        self.runtime = bool(options.get("js_runtimes"))
        self.match = options["match_filter"]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def extract_info(self, url, download):
        FakeYoutubeDL.asked.append(self.runtime)
        answer = self.with_runtime if self.runtime else self.plain
        if isinstance(answer, Exception):
            raise answer
        self.match(answer)
        return {"url": "https://x.googlevideo.com/a", "ext": "webm", "vcodec": "none", "http_headers": {"User-Agent": "x"}, **answer}


@pytest.mark.parametrize("runtime", [True, False])
def test_finding_audio(monkeypatch, tmp_path, runtime):
    import yt_dlp

    def find(plain, with_runtime=None):
        FakeYoutubeDL.plain, FakeYoutubeDL.with_runtime, FakeYoutubeDL.asked = plain, with_runtime, []
        return ytdlp.find_audio("aaaaaaaaaaa", tmp_path)

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(ytdlp, "locate", lambda name: tmp_path / "node.exe" if runtime and name == "node" else None)
    refused = yt_dlp.utils.DownloadError("Video unavailable")
    offline = yt_dlp.utils.DownloadError("<urlopen error [Errno 11001] getaddrinfo failed>")

    found = find({})
    assert (found.url, found.media_type, found.headers) == ("https://x.googlevideo.com/a", "audio/webm", {"User-Agent": "x"})
    assert find({"ext": "m4a"}).media_type == "audio/mp4"
    assert find({"ext": "mp4", "vcodec": "avc1"}).media_type == "video/mp4"
    assert FakeYoutubeDL.asked == [False]
    with pytest.raises(OnlineError, match="live"):
        find({"is_live": True})
    with pytest.raises(OnlineError) as caught:
        find(offline, {})
    assert (caught.value.code, FakeYoutubeDL.asked) == ("offline", [False]), "a second try would be just as offline"
    if runtime:
        assert find(refused, {}).media_type == "audio/webm"
    else:
        with pytest.raises(OnlineError, match="isn't available"):
            find(refused, {})
    assert FakeYoutubeDL.asked == [False, True][: 1 + runtime]


# -- shared playlists and lyrics -------------------------------------------


def test_many_songs_at_once(monkeypatch):
    a, b, gone = "a" * 11, "b" * 11, "x" * 11
    asked = []

    def queue(path, body):
        asked.append(body["videoIds"])
        if gone in body["videoIds"]:
            return YTMusicServerError("Server returned HTTP 404: Not Found.")
        return {"queueDatas": [{"content": id} for id in body["videoIds"] if id != b]}

    monkeypatch.setattr("ytmusicapi.parsers.watch.parse_watch_playlist", lambda rows: [watch(id, id[0], "A") for id in rows])
    client = {"_send_request": queue, "get_watch_playlist": lambda videoId, limit: {"tracks": [watch(b, "B – alone", "A")]} if videoId == b else GONE}
    found = music(**client, get_song={}, search=[]).songs([b, gone, a, b])
    assert [(track["videoId"], track["available"]) for track in found] == [(b, True), (gone, False), (a, True)]
    assert asked[0] == [b, gone, a]
    assert error_of(lambda: music(_send_request={"changed": 1}).songs([a])).code == "youtube"


def test_lyrics():
    line = lambda ms, words: type("Line", (), {"start_time": ms, "end_time": ms + 1000, "text": words})()  # noqa: E731
    page = {"tracks": [], "lyrics": "MPLYt_1"}
    timed = {"hasTimestamps": True, "lyrics": [line(1500, "one"), line(3000, "♪")], "source": "Source: Someone"}
    assert music(get_watch_playlist=page, get_lyrics=timed).lyrics("a" * 11) == {
        "synced": True, "lines": [[1.5, "one", 2.5, None], [3.0, "", 4.0, None]], "source": "Someone",
    }  # fmt: skip
    plain = {"hasTimestamps": False, "lyrics": "one\n\ntwo\n", "source": None}
    assert music(get_watch_playlist=page, get_lyrics=plain).lyrics("a" * 11)["lines"] == [[None, word, None, None] for word in ("one", "", "two")]
    assert music(get_watch_playlist={"tracks": [], "lyrics": None}).lyrics("a" * 11) is None
