import pytest

from soloq.services.errors import OnlineError
from soloq.services.links import Link, parse, resolve

VIDEO = "NPdgPZ0u3zQ"
PLAYLIST = "PLBCF2DAC6FFB574DE"
CHANNEL = "UCRr1xG_2WIDs18a6cIiCxeA"


@pytest.mark.parametrize(
    "text",
    [
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"http://youtube.com/watch?v={VIDEO}&t=42s",
        f"https://m.youtube.com/watch?app=desktop&v={VIDEO}",
        f"https://music.youtube.com/watch?v={VIDEO}&si=abc",
        f"https://youtu.be/{VIDEO}?si=abc",
        f"youtu.be/{VIDEO}",
        f"www.youtube.com/shorts/{VIDEO}?feature=share",
        f"https://youtube.com/live/{VIDEO}",
        f"https://www.youtube.com/embed/{VIDEO}",
        f"https://www.youtube-nocookie.com/embed/{VIDEO}?rel=0",
        f"https://www.youtube.com/v/{VIDEO}",
        f"HTTPS://WWW.YOUTUBE.COM/watch?v={VIDEO}",
        f"watch?v={VIDEO}",
        f"/watch?v={VIDEO}",
        f"  Listen to this: <https://youtu.be/{VIDEO}>, it's great ",
    ],
)
def test_video_links(text):
    assert parse(text) == Link("track", VIDEO)


@pytest.mark.parametrize(
    ("text", "link"),
    [
        (f"https://www.youtube.com/watch?v={VIDEO}&list={PLAYLIST}&index=3", Link("track", VIDEO, PLAYLIST)),
        (f"https://www.youtube.com/watch?v={VIDEO}&amp;list={PLAYLIST}", Link("track", VIDEO, PLAYLIST)),
        (f"https://youtu.be/{VIDEO}?list={PLAYLIST}", Link("track", VIDEO, PLAYLIST)),
        (f"https://www.youtube.com/watch?v={VIDEO}&list=RD{VIDEO}", Link("track", VIDEO, f"RD{VIDEO}")),
        (f"https://www.youtube.com/watch?v={VIDEO}&list=WL&index=1", Link("track", VIDEO)),
        (f"https://www.youtube.com/watch?v={VIDEO}&list=RDMM", Link("track", VIDEO)),
        (f"https://www.youtube.com/playlist?list={PLAYLIST}", Link("playlist", PLAYLIST)),
        (f"https://music.youtube.com/playlist?list={PLAYLIST}", Link("playlist", PLAYLIST)),
        (f"https://www.youtube.com/watch?list={PLAYLIST}", Link("playlist", PLAYLIST)),
        (f"https://www.youtube.com/embed/videoseries?list={PLAYLIST}", Link("playlist", PLAYLIST)),
        (f"https://music.youtube.com/browse/VL{PLAYLIST}", Link("playlist", PLAYLIST)),
        ("https://music.youtube.com/browse/MPREb_K8qWMWVqXGi", Link("album", "MPREb_K8qWMWVqXGi")),
        (f"https://music.youtube.com/channel/{CHANNEL}", Link("artist", CHANNEL)),
        (f"https://music.youtube.com/browse/{CHANNEL}", Link("artist", CHANNEL)),
        (f"https://www.youtube.com/channel/{CHANNEL}/videos", Link("artist", CHANNEL)),
        ("https://www.youtube.com/@KevinMacLeod/videos", Link("channel", "@KevinMacLeod")),
        ("https://www.youtube.com/user/kmmusic", Link("channel", "user/kmmusic")),
    ],
)
def test_other_links(text, link):
    assert parse(text) == link


@pytest.mark.parametrize(
    "text",
    [
        "",
        "daft punk",
        "interstella",  # eleven characters, but a search
        f"https://vimeo.com/watch?v={VIDEO}",
        f"https://youtube.com.example.org/watch?v={VIDEO}",
        f"https://notyoutube.com/watch?v={VIDEO}",
        f"https://youtube.com@example.org/watch?v={VIDEO}",
        f"https://example.org/?u=https://youtube.com/watch?v={VIDEO}",
        f"https://studio.youtube.com/watch?v={VIDEO}",
        f"ftp://youtube.com/watch?v={VIDEO}",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/watch?v=waytoolongforavideo",
        "https://www.youtube.com/feed/trending",
        "https://www.youtube.com/",
        "https://[broken/watch",
    ],
)
def test_not_a_link(text):
    assert parse(text) is None


class Pages:
    def track(self, id):
        return {"videoId": id}

    def album_id(self, id):
        return "MPREb_album" if id == "OLAK5uy_known" else None

    def channel_id(self, address):
        return CHANNEL


def test_resolve():
    yt = Pages()
    assert resolve(yt, f"https://youtu.be/{VIDEO}?list={PLAYLIST}") == {
        "kind": "track", "track": {"videoId": VIDEO}, "playlistId": PLAYLIST,
    }  # fmt: skip
    assert resolve(yt, f"youtube.com/playlist?list={PLAYLIST}") == {"kind": "playlist", "id": PLAYLIST}
    assert resolve(yt, "https://music.youtube.com/playlist?list=OLAK5uy_known") == {"kind": "album", "id": "MPREb_album"}
    assert resolve(yt, "https://music.youtube.com/playlist?list=OLAK5uy_other") == {"kind": "playlist", "id": "OLAK5uy_other"}
    assert resolve(yt, "https://www.youtube.com/@KevinMacLeod") == {"kind": "artist", "id": CHANNEL}


@pytest.mark.parametrize("text", ["hello", "https://www.youtube.com/playlist?list=WL"])
def test_resolve_explains(text):
    with pytest.raises(OnlineError) as error:
        resolve(Pages(), text)
    assert error.value.code == "invalid"
