"""Where lyrics come from and what is remembered. The words are made up."""

import pytest

from soloq.data.db import Database
from soloq.data.history import History
from soloq.services.errors import OnlineError
from soloq.services.lyrics import Lyrics, parse_lrc

VIDEO = "a" * 11
TIMED = {"synced": True, "lines": [[1.0, "one"], [2.0, "two"]], "source": "Test"}
PLAIN = {"synced": False, "lines": [[None, "one"]], "source": "Test"}
OFFLINE = OnlineError("offline", "No internet.")


class Music:
    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def lyrics(self, video_id):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def lyrics(answer, other=()):
    made = Lyrics(Music(answer), History(Database(":memory:")))

    def ask(path, query):
        made.asked = query
        if isinstance(other, Exception):
            raise other
        return list(other)

    made.asked = None
    made._ask = ask
    return made


def get(made, title="Song (Official Video)", artist="A, B", duration=200):
    return made.get(VIDEO, title, artist, duration)


def entry(duration=200, synced="[00:01.00]other", plain="other"):
    return {"duration": duration, "syncedLyrics": synced, "plainLyrics": plain}


def test_youtube_with_times_is_enough_and_is_remembered():
    made = lyrics(TIMED)
    assert get(made) == TIMED and made.asked is None
    assert get(made) == TIMED and made._yt.calls == 1


def test_lrclib_helps_when_times_are_missing():
    made = lyrics(PLAIN, [entry(duration=290), entry(duration=202)])
    assert get(made) == {"synced": True, "lines": [[1.0, "other"]], "source": "LRCLIB"}
    assert made.asked == {"track_name": "Song", "artist_name": "A"}


def test_a_recording_of_another_length_only_gives_the_words():
    assert get(lyrics(None, [entry(duration=290)])) == {"synced": False, "lines": [[None, "other"]], "source": "LRCLIB"}
    assert get(lyrics(PLAIN, [entry(duration=290)])) == PLAIN


def test_nothing_found_is_remembered_but_a_failure_is_not():
    made = lyrics(OnlineError("not_found", ""))
    assert get(made)["lines"] == [] and get(made)["lines"] == [] and made._yt.calls == 1
    made = lyrics(OFFLINE, OFFLINE)
    for _ in range(2):
        with pytest.raises(OnlineError, match="No internet"):
            get(made)
    assert made._yt.calls == 2


def test_words_without_times_are_not_kept_when_lrclib_failed():
    made = lyrics(PLAIN, OFFLINE)
    assert get(made) == PLAIN and get(made) == PLAIN and made._yt.calls == 2


def test_old_words_stay_when_offline(monkeypatch):
    made = lyrics(PLAIN)
    get(made)
    monkeypatch.setattr("soloq.services.lyrics.time.time", lambda: 4e9)
    made._yt.answer = OFFLINE
    made._ask = lambda *_: (_ for _ in ()).throw(OFFLINE)
    assert get(made) == PLAIN


def test_lrc():
    source = "[ar:Someone]\n[00:12.50]one <00:13.00>two\n[01:02.5][00:05]again\n[00:20.00]\nno time"
    assert parse_lrc(source) == [[5.0, "again"], [12.5, "one two"], [20.0, ""], [62.5, "again"]]
    assert parse_lrc("[00:01.00]\n") == parse_lrc("") == []
