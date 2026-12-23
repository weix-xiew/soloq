"""Playing online songs: look-ups are shared and remembered, audio comes in pieces."""

from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from soloq.services.errors import OnlineError
from soloq.services.streams import PIECE, Streams, _expires
from soloq.services.ytdlp import Source

SONG = bytes(range(256)) * 12_000  # about 3 MB
VIDEO = "aaaaaaaaaaa"


class Upstream(BaseHTTPRequestHandler):
    """Stands in for YouTube's file server; addresses under /old are refused."""

    def do_GET(self) -> None:
        if self.path.startswith("/old"):
            return self.send_error(403)
        first, last = (int(n) for n in self.headers["Range"].removeprefix("bytes=").split("-"))
        if first >= len(SONG):
            return self.send_error(416)
        part = SONG[first : last + 1]
        self.send_response(200 if self.path.startswith("/whole") else 206)
        self.send_header("Content-Length", str(len(part)))
        if not self.path.startswith("/whole"):
            self.send_header("Content-Range", f"bytes {first}-{first + len(part) - 1}/{len(SONG)}")
        self.end_headers()
        self.wfile.write(part)

    def log_message(self, *args) -> None:
        pass


@pytest.fixture(scope="module")
def upstream():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


class Finder:
    """Replaces yt-dlp: hands out the given addresses, or raises the given errors, one after the other."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, video_id: str, cache: Path) -> Source:
        self.calls += 1
        time.sleep(0.02)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return Source(answer, {}, "audio/webm")


def test_a_song_arrives_in_pieces(tmp_path, upstream):
    find = Finder(f"{upstream}/song")
    streams = Streams(tmp_path, find)
    data, sizes = b"", []
    while len(data) < len(SONG):
        piece = streams.read(VIDEO, len(data))
        assert (piece.start, piece.total, piece.media_type) == (len(data), len(SONG), "audio/webm")
        data += piece.data
        sizes.append(len(piece.data))
    assert data == SONG
    assert sizes[0] < PIECE and max(sizes) == PIECE, "a small first piece starts sooner"
    assert find.calls == 1
    assert streams.read(VIDEO, 10, 19).data == SONG[10:20]
    assert len(streams.read(VIDEO, 5, 10**9).data) == PIECE
    with pytest.raises(OnlineError, match="isn't that long"):
        streams.read(VIDEO, len(SONG))


def test_requests_for_one_song_share_the_lookup(tmp_path, upstream):
    find = Finder(f"{upstream}/song")
    streams = Streams(tmp_path, find)
    threads = [threading.Thread(target=streams.prepare, args=(VIDEO,)) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert find.calls == 1


def test_a_refused_address_is_looked_up_once_more(tmp_path, upstream):
    find = Finder(f"{upstream}/old", f"{upstream}/song")
    assert Streams(tmp_path, find).read(VIDEO, 0, 9).data == SONG[:10]
    assert find.calls == 2
    find = Finder(f"{upstream}/old")
    with pytest.raises(OnlineError, match="stopped sending"):
        Streams(tmp_path, find).read(VIDEO, 0, 9)
    assert find.calls == 2
    with pytest.raises(OnlineError, match="stopped sending"):
        Streams(tmp_path, Finder(f"{upstream}/whole")).read(VIDEO, 0, 9)


def test_expired_addresses_are_replaced(tmp_path, upstream):
    find = Finder(f"{upstream}/old?expire={int(time.time()) - 5}", f"{upstream}/song?expire={int(time.time()) + 9999}")
    streams = Streams(tmp_path, find)
    streams.prepare(VIDEO)
    assert streams.read(VIDEO, 0, 9).data == SONG[:10]
    streams.prepare(VIDEO)
    assert find.calls == 2
    assert _expires("https://x/?a=1") > time.time()


def test_failures_are_not_repeated_at_once(tmp_path, upstream, monkeypatch):
    find = Finder(OnlineError("youtube", "This is private."), f"{upstream}/song")
    streams = Streams(tmp_path, find)
    for _ in range(3):
        with pytest.raises(OnlineError, match="private"):
            streams.prepare(VIDEO)
    assert find.calls == 1
    monkeypatch.setattr("soloq.services.streams._FAILED_FOR", 0)
    streams.prepare(VIDEO)
    assert find.calls == 2


def test_offline(tmp_path):
    with pytest.raises(OnlineError) as caught:
        Streams(tmp_path, Finder("http://127.0.0.1:9/song")).read(VIDEO, 0)
    assert caught.value.code == "offline"


def test_only_a_few_songs_are_remembered(tmp_path, upstream):
    streams = Streams(tmp_path, lambda video_id, cache: Source(f"{upstream}/song", {}, "audio/webm"))
    for n in range(70):
        streams.prepare(f"{n:011d}")
    assert len(streams._entries) == 64
