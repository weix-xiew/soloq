package io.github.weixxiew.soloq

/** When every word of the lyrics is sung; the same rules as `web/src/lib/lyrics.js`. */
class Timing(lyrics: List<Lyrics.Line>) {
    class Word(val text: String, val start: Double, val end: Double) {
        /** 0 before the word, 1 after it. */
        fun sung(seconds: Double) = ((seconds - start) / (end - start)).coerceIn(0.0, 1.0)
    }

    /** With `pause` nobody sings; three dots fill until the next line. */
    class Line(val start: Double, val words: List<Word>, val pause: Boolean)

    val lines: List<Line>

    init {
        val known = lyrics.filter { it.start != null }
        val beat = beat(known)
        lines = known.indices.map { Line(known[it].start!!, words(known, it, beat), known[it].text.isEmpty()) }
    }

    /** Index of the line that is sung at this moment, -1 before the first one. */
    fun line(seconds: Double): Int {
        var low = 0
        var high = lines.size
        while (low < high) {
            val middle = (low + high) / 2
            if (lines[middle].start <= seconds) low = middle + 1 else high = middle
        }
        return low - 1
    }

    companion object {
        private const val USUAL = 0.42 // seconds a sung syllable takes, when the song doesn't tell
        private const val HELD = 2.6 // the longest a single word is filled
        private const val VOWELS = "aeiouyáäéíóôúýěůàâèêëîïûüöőűąęаеёиоуыэюяіїє"

        /** Roughly how long a word takes to sing: its groups of vowels. */
        fun syllables(word: String): Double {
            var groups = 0
            var inside = false
            for (letter in word.lowercase()) {
                val vowel = letter in VOWELS
                if (vowel && !inside) groups++
                inside = vowel
            }
            return (if (groups > 0) groups.toDouble() else maxOf(1.0, word.length / 4.0)) + 0.35
        }

        /** Seconds a syllable takes in this song: a slow carol needs several times more than rap. */
        fun beat(lines: List<Lyrics.Line>): Double {
            val beats = lines.zipWithNext().mapNotNull { (line, next) ->
                val start = line.start
                val end = next.start
                if (line.text.isEmpty() || start == null || end == null) return@mapNotNull null
                val length = split(line.text).sumOf(::syllables)
                if (end > start && length > 0) (end - start) / length else null
            }.sorted()
            // The line in the middle also has a breath in it, so most lines end just before the next one begins.
            return if (beats.size < 4) USUAL else (beats[beats.size / 2] * 0.95).coerceIn(0.2, 1.6)
        }

        /** Known times are used as they are. Otherwise the line is divided by the length of its words. */
        private fun words(lines: List<Lyrics.Line>, index: Int, beat: Double): List<Word> {
            val line = lines[index]
            val start = line.start!!
            val next = lines.getOrNull(index + 1)?.start
            if (line.text.isEmpty()) {
                val third = maxOf(0.1, (next ?: (start + 6)) - start) / 3
                return List(3) { Word("", start + third * it, start + third * (it + 1)) }
            }
            val last = maxOf(start + 0.2, minOf(line.end ?: Double.MAX_VALUE, next ?: Double.MAX_VALUE))
            val known = line.words
            if (!known.isNullOrEmpty()) return known.mapIndexed { i, word ->
                val until = known.getOrNull(i + 1)?.start ?: minOf(last, word.start + beat * syllables(word.text) * 1.6)
                Word(word.text, word.start, maxOf(word.start + 0.08, minOf(until, word.start + HELD)))
            }
            val words = split(line.text)
            val total = words.sumOf(::syllables)
            val length = minOf(last - start, total * beat)
            var done = 0.0
            return words.map { word ->
                val from = start + length * done / total
                done += syllables(word)
                Word(word, from, start + length * done / total)
            }
        }

        private fun split(text: String) = text.split(Regex("\\s+")).filter { it.isNotEmpty() }
    }
}
