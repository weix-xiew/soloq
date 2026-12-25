package io.github.weixxiew.soloq

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.ShortBuffer
import kotlin.math.PI
import kotlin.math.sin

class RulesTest {
    @Test
    fun readsLyricsAsTheCoreSendsThem() {
        val lyrics: Lyrics = json.decodeFromString("""{"synced": true, "exact": true, "source": "LRCLIB", "lines": [[1.5, "One two", 3, [[1.5, "One"], [2, "two"]]], [4, "", null, null], [8, "Three"]]}""")
        assertEquals(Lyrics.Word(2.0, "two"), lyrics.lines[0].words?.get(1))
        assertNull(lyrics.lines[1].end)
        val timing = Timing(lyrics.lines)
        assertEquals(listOf(1.5, 2.0), timing.lines[0].words.map { it.start })
        assertEquals(2.0, timing.lines[0].words[0].end, 0.0)
        assertTrue(timing.lines[1].pause)
        assertEquals(8.0, timing.lines[1].words.last().end, 0.001)
        assertEquals(listOf(-1, 0, 1, 2), listOf(0.0, 1.5, 5.0, 99.0).map(timing::line))
        assertFalse(json.decodeFromString<Lyrics>("""{"synced": false, "lines": [[null, "Words without times"]]}""").empty)
    }

    @Test
    fun wordsShareALineByTheirLength() {
        val words = Timing(listOf(Lyrics.Line(0.0, "a banana"), Lyrics.Line(1.0, "next"))).lines[0].words
        assertEquals(words[0].end, words[1].start, 0.0)
        assertTrue(words[0].end - words[0].start < words[1].end - words[1].start)
        assertTrue(words[1].end <= 1.0001)
        assertEquals(0.0, words[0].sung(-1.0), 0.0)
        assertEquals(1.0, words[0].sung(5.0), 0.0)
    }

    @Test
    fun slowSongsAreSungSlowly() {
        fun beat(seconds: Double) = Timing.beat(List(6) { Lyrics.Line(it * seconds, "la la la") })
        assertTrue(beat(6.0) > beat(1.0) * 3)
    }

    @Test
    fun shareCodesAreThoseOfTheComputer() {
        val code = ShareCode.of("Večer? ÿ_", listOf("a_b-c_d-e_f", "12345678901"))
        assertEquals("SOLOQLIST1/VmXEjWVyPyDDv18/2/a.b-c.d-e.f12345678901", code.text)
        val read = ShareCode.find("look: ${code.text} !")!!
        assertEquals(code.name to code.ids, read.name to read.ids)
        assertEquals(emptyList<String>(), ShareCode.find(code.text.dropLast(1))?.ids)
        assertNull(ShareCode.find("hello"))
    }

    @Test
    fun youTubeLinks() {
        for (link in listOf("youtu.be/a_b-c_d-e_f", "https://music.youtube.com/watch?v=a_b-c_d-e_f&si=x", "HTTPS://www.YouTube.com/playlist?list=PL1")) assertTrue(link, isYouTubeLink(link))
        for (other in listOf("youtube.example.com/x", "youtube.com", "a song about youtube.com/x", "", "%%%")) assertFalse(other, isYouTubeLink(other))
    }

    /** The same example is in tests/test_api_phone.py, so that both sides keep agreeing. */
    @Test
    fun signature() {
        val connection = Connection(listOf("192.168.1.20"), 48620, "AAECAwQFBgcICQoLDA0ODw", "PC")
        assertEquals("bab3a246a8bd044e950ef07455f6468e0db5207b8f7e7e8a718a26ddaa0b8c62", connection.signature("POST", "/phone/changes?a=1", """{"x":1}""".toByteArray()))
    }

    @Test
    fun newerVersions() {
        assertTrue(Updates.newer("1.10.0", "1.9.3"))
        assertTrue(Updates.newer("2.0", "1.9.3"))
        assertFalse(Updates.newer("1.7.0", "1.7.0"))
        assertFalse(Updates.newer("1.6.9", "1.7.0"))
        assertFalse(Updates.newer("nightly", "1.7.0"))
    }

    @Test
    fun notesAreFoundWhereTheyAre() {
        val bands = listOf(47.0, 65.0, 110.0, 440.0, 4000.0).map(::loudest)
        assertEquals(bands.sorted(), bands)
        assertTrue("$bands", bands[0] < 4 && bands[1] < 6 && bands[2] in 6..9 && bands[4] in 36..39)
    }

    private fun loudest(hertz: Double): Int {
        val notes = Notes(44100, 2)
        val sound = ShortArray(88200) { (sin(it / 2 * hertz * 2 * PI / 44100) * 600).toInt().toShort() }
        for (from in sound.indices step 2048) notes.add(ShortBuffer.wrap(sound, from, minOf(2048, sound.size - from)))
        val bands = FloatArray(Spectrum.COUNT)
        assertFalse(notes.bands(2.0, bands))
        assertTrue(notes.bands(0.5, bands))
        assertTrue(bands.all { it in 0f..1f } && bands.max() > 0.3f)
        return bands.indexOfFirst { it == bands.max() }
    }
}
