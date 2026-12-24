"""Where lyrics come from, what is remembered and when each word is sung. The words are made up."""

import pytest

from soloq.data.db import Database
from soloq.data.history import History
from soloq.services import lyrics as module
from soloq.services.errors import OnlineError, limited
from soloq.services.lyrics import Lyrics, heard, parse_lrc, timed_lines, timed_words

VIDEO, OTHER = "a" * 11, "b" * 11
OFFLINE = OnlineError("offline", "No internet.")


def line(start, words, end=None, parts=None):
    return [start, words, end, parts]


TIMED = {"synced": True, "lines": [line(1.0, "one two"), line(4.0, "three")], "source": "Test"}
PLAIN = {"synced": False, "lines": [line(None, "one two"), line(None, "three")], "source": "Test"}


class Music:
    def __init__(self, answers, recordings=(), uploads=()):
        self.answers, self.calls = answers, []
        self._recordings, self._uploads = recordings, uploads

    def lyrics(self, video_id):
        self.calls.append(video_id)
        answer = self.answers.get(video_id)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def recordings(self, title, artists):
        return list(self._recordings)

    def uploads(self, title, artists):
        return list(self._uploads)


def lyrics(answer=None, lrclib=(), spoken=None, **music):
    answers = answer if isinstance(answer, dict) and "lines" not in answer else {VIDEO: answer}
    heard_by_youtube = spoken or {}
    asked = []

    def captions(video_id):
        asked.append(video_id)
        found = heard_by_youtube.get(video_id, [])
        if isinstance(found, Exception):
            raise found
        return found

    made = Lyrics(Music(answers, **music), History(Database(":memory:")), captions)
    made.queries, made.listened = [], asked

    def ask(path, query):
        made.queries.append(query)
        if isinstance(lrclib, Exception):
            raise lrclib
        return list(lrclib)

    made._ask = ask
    return made


def get(made, title="Song (Official Video)", artists=("A, B",), duration=200, how="get"):
    return getattr(made, how)(VIDEO, title, list(artists), duration)


def entry(title="Song", artist="A", duration=200, synced="[00:01.00]other", plain="other"):
    return {"trackName": title, "artistName": artist, "duration": duration, "syncedLyrics": synced, "plainLyrics": plain}


def speech(words, start=1.0, step=0.4):
    return [(round(start + i * step, 2), word) for i, word in enumerate(words.split())]


def test_youtube_music_with_times_is_enough_and_is_remembered():
    made = lyrics(TIMED)
    assert get(made) == {**TIMED, "exact": None} == get(made)
    assert made._yt.calls == [VIDEO] and not made.queries and not made.listened


def test_lrclib_is_asked_for_every_artist():
    made = lyrics(PLAIN, [entry(duration=290), entry(artist="Z"), entry(title="Song Two"), entry(artist="B & C", duration=202)])
    found = get(made)
    assert found["synced"] and found["lines"] == [line(1.0, "other")] and found["source"] == "LRCLIB"
    assert made.queries == [{"track_name": "Song", "artist_name": "A"}, {"track_name": "Song", "artist_name": "B"}]


@pytest.mark.parametrize(
    ("title", "artists", "track", "by"),
    [
        ("𝘚𝘰𝘯𝘨 (feat. Someone)", ["A"], "Song", "A"),
        ("A & B - Song [Official Audio]", ["Uploader"], "Song", "A"),
        ("Песня", ["А"], "Песня", "А"),
    ],
)
def test_names_are_understood(title, artists, track, by):
    made = lyrics(None, [entry(title=track, artist=by)])
    assert get(made, title, artists)["synced"]
    assert made.queries[0] == {"track_name": track, "artist_name": by}


def test_sped_up_and_slowed_songs_use_the_times_of_the_original():
    original = entry(duration=200, synced="[00:10.00]other")
    assert get(lyrics(None, [original]), "Song (Sped Up)", duration=160)["lines"] == [line(8.0, "other")]
    assert get(lyrics(None, [original]), "Song (Ultra Slowed)", duration=250)["lines"] == [line(12.5, "other")]
    assert not get(lyrics(None, [original]), "Song (Sped Up)", duration=250)["synced"]
    assert not get(lyrics(None, [original]), "Song (Hardstyle Remix)", duration=160)["synced"]


def test_a_remix_by_a_fan_finds_the_words_of_a_song_with_a_long_title():
    found = [entry(title="Quite A Long Title", artist="Original")]
    assert get(lyrics(None, found), "Quite A Long Title (Hardstyle Remix)", ["Fan"], 100)["lines"] == [line(None, "other")]
    assert get(lyrics(None, found), "Quite A Long Title", ["Fan"], 100)["lines"] == []
    assert get(lyrics(None, [entry(artist="Original")]), "Song (Remix)", ["Fan"], 100)["lines"] == []


def test_the_same_recording_on_another_album():
    others = [{"videoId": "c" * 11, "duration": 260}, {"videoId": OTHER, "duration": 201}]
    made = lyrics({OTHER: TIMED}, recordings=others)
    assert get(made)["synced"] and made._yt.calls == [VIDEO, OTHER]


WORDS = " ".join(f"word{i}" for i in range(100))


def test_captions_when_nobody_wrote_the_lyrics():
    found = get(lyrics(None, spoken={VIDEO: [(0.0, "[Music]"), *speech(WORDS)]}), duration=100)
    assert found["synced"] and found["exact"] and "mistakes" in found["source"]
    assert " ".join(part[1] for part in found["lines"]).split() == WORDS.split()
    assert all(len(part[3]) <= 9 and part[0] == part[3][0][0] for part in found["lines"])


def test_captions_of_another_upload():
    uploads = [{"videoId": VIDEO, "duration": 100}, {"videoId": "c" * 11, "duration": 110}, {"videoId": OTHER, "duration": 101}]
    made = lyrics(None, spoken={OTHER: speech(WORDS)}, uploads=uploads)
    assert get(made, duration=100)["synced"] and made.listened == [VIDEO, OTHER]


def test_nonsense_is_not_shown():
    assert heard(speech("Heat. " * 80), "Song", 60) is None
    assert heard(speech("one two three"), "Song", 60) is None
    assert heard(speech(WORDS), "Русская песня", 60) is None
    assert heard([], "Song", None) is None


def test_silence_gets_its_own_line():
    found = heard([*speech(WORDS), *speech(WORDS, start=60)], "Song", 100)
    [pause] = [part for part in found["lines"] if not part[1]]
    assert 40 < pause[0] < 60


def test_captions_give_times_to_words_and_to_lines():
    spoken = speech("one two three", step=1.5)
    assert timed_words(TIMED["lines"], spoken) == [
        line(1.0, "one two", None, [[1.0, "one"], [2.5, "two"]]),
        line(4.0, "three", None, [[4.0, "three"]]),
    ]
    assert timed_words(TIMED["lines"], speech("one two three", start=90)) == TIMED["lines"]
    assert timed_lines(PLAIN, spoken)["lines"][1] == line(4.0, "three", None, [[4.0, "three"]])
    assert timed_lines(PLAIN, speech("something else")) is None


def test_missed_words_go_between_their_neighbours():
    [found] = timed_words([line(1.0, "one two three four", 5.0)], [(1.0, "one"), (2.0, "two"), (4.0, "four")])
    assert found[3] == [[1.0, "one"], [2.0, "two"], [3.0, "three"], [4.0, "four"]]


def test_word_times_are_looked_up_once():
    made = lyrics(TIMED, spoken={VIDEO: speech("one two three", step=1.5)})
    assert get(made, how="words")["exact"] is True and get(made)["exact"] is True
    get(made, how="words")
    assert made.listened == [VIDEO]
    made = lyrics(TIMED)
    assert get(made, how="words")["exact"] is False and get(made, how="words")["lines"] == TIMED["lines"]
    assert made.listened == [VIDEO]


def test_a_refusal_of_captions_is_respected(monkeypatch):
    made = lyrics(TIMED, spoken={VIDEO: limited()})
    for _ in range(2):
        with pytest.raises(OnlineError, match="limiting"):
            get(made, how="words")
    assert made.listened == [VIDEO]
    now = module.time.monotonic()
    monkeypatch.setattr(module.time, "monotonic", lambda: now + module._REST + 1)
    with pytest.raises(OnlineError):
        get(made, how="words")
    assert made.listened == [VIDEO, VIDEO]


def test_nothing_found_is_remembered_but_a_failure_is_not():
    made = lyrics(OnlineError("not_found", ""))
    assert get(made)["lines"] == [] == get(made)["lines"] and len(made._yt.calls) == 1
    made = lyrics(OFFLINE, OFFLINE, {VIDEO: OFFLINE})
    for _ in range(2):
        with pytest.raises(OnlineError, match="No internet"):
            get(made)
    assert len(made._yt.calls) == 2
    assert get(lyrics(None, spoken={VIDEO: OnlineError("youtube", "Private video")}))["lines"] == []


def test_words_without_times_are_not_kept_when_something_failed():
    made = lyrics(PLAIN, OFFLINE)
    assert get(made)["lines"] == PLAIN["lines"] == get(made)["lines"] and len(made._yt.calls) == 2


def test_old_words_stay_when_offline(monkeypatch):
    made = lyrics({VIDEO: PLAIN})
    get(made)
    monkeypatch.setattr(module.time, "time", lambda: 4e9)
    made._yt.answers = {VIDEO: OFFLINE}
    made._captions = lambda _: (_ for _ in ()).throw(OFFLINE)
    assert get(made)["lines"] == PLAIN["lines"]


def test_lrc():
    source = "[ar:Someone]\n[01:02.5][00:05]again\n[00:20.00]\nno time\n[00:12.50]one two"
    assert parse_lrc(source) == [line(5.0, "again"), line(12.5, "one two"), line(20.0, ""), line(62.5, "again")]
    assert parse_lrc("[00:01.00]\n") == parse_lrc("") == []


def test_lrc_with_times_of_words():
    assert parse_lrc("[00:12.50]<00:12.50>one <00:13.00>two <00:14.00>") == [line(12.5, "one two", 14.0, [[12.5, "one"], [13.0, "two"]])]
    assert parse_lrc("[00:12.50]one <00:13.00>two") == [line(12.5, "one two")]
