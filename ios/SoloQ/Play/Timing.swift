import Foundation

/// When every word of the lyrics is sung; the same rules as `web/src/lib/lyrics.js`.
struct Timing: Equatable {
    struct Word: Equatable {
        let text: String
        let start: Double
        let end: Double

        /// 0 before the word, 1 after it.
        func sung(_ seconds: Double) -> Double { min(1, max(0, (seconds - start) / (end - start))) }
    }

    struct Line: Equatable, Identifiable {
        let id: Int
        let start: Double
        let words: [Word]
        /// Nobody sings; three dots fill until the next line.
        let pause: Bool
    }

    let lines: [Line]

    init(_ lyrics: [Lyrics.Line]) {
        let known = lyrics.filter { $0.start != nil }
        let beat = Timing.beat(known)
        lines = known.indices.map { i in
            Line(id: i, start: known[i].start!, words: Timing.words(known, i, beat), pause: known[i].text.isEmpty)
        }
    }

    /// Index of the line that is sung at this moment, -1 before the first one.
    func line(at seconds: Double) -> Int {
        var low = 0, high = lines.count
        while low < high {
            let middle = (low + high) / 2
            if lines[middle].start <= seconds { low = middle + 1 } else { high = middle }
        }
        return low - 1
    }

    private static let usual = 0.42 // seconds a sung syllable takes, when the song doesn't tell
    private static let believable = 0.2...1.6
    private static let held = 2.6 // the longest a single word is filled
    private static let vowels = Set("aeiouyáäéíóôúýěůàâèêëîïûüöőűąęаеёиоуыэюяіїє")

    /// Roughly how long a word takes to sing: its groups of vowels.
    static func syllables(_ word: String) -> Double {
        var groups = 0, inside = false
        for letter in word.lowercased() {
            let vowel = vowels.contains(letter)
            if vowel, !inside { groups += 1 }
            inside = vowel
        }
        return (groups > 0 ? Double(groups) : max(1, Double(word.count) / 4)) + 0.35
    }

    /// Seconds a syllable takes in this song: a slow carol needs several times more than rap.
    static func beat(_ lines: [Lyrics.Line]) -> Double {
        let beats = zip(lines, lines.dropFirst()).compactMap { line, next -> Double? in
            guard !line.text.isEmpty, let start = line.start, let end = next.start else { return nil }
            let length = split(line.text).reduce(0) { $0 + syllables($1) }
            return end > start && length > 0 ? (end - start) / length : nil
        }.sorted()
        guard beats.count >= 4 else { return usual }
        // The line in the middle also has a breath in it, so most lines end just before the next one begins.
        return min(believable.upperBound, max(believable.lowerBound, beats[beats.count / 2] * 0.95))
    }

    /// Known times are used as they are. Otherwise the line is divided by the length of its words.
    private static func words(_ lines: [Lyrics.Line], _ index: Int, _ beat: Double) -> [Word] {
        let line = lines[index], start = line.start!
        let next = index + 1 < lines.count ? lines[index + 1].start! : Double.infinity
        if line.text.isEmpty {
            let third = ((next.isFinite ? next : start + 6) - start) / 3
            return (0..<3).map { Word(text: "", start: start + third * Double($0), end: start + third * Double($0 + 1)) }
        }
        let last = max(start + 0.2, min(line.end ?? .infinity, next))
        if let known = line.words, !known.isEmpty {
            return known.indices.map { i in
                let at = known[i].start
                let until = i + 1 < known.count ? known[i + 1].start : min(last, at + beat * syllables(known[i].text) * 1.6)
                return Word(text: known[i].text, start: at, end: max(at + 0.08, min(until, at + held)))
            }
        }
        let words = split(line.text), weights = words.map(syllables)
        let total = weights.reduce(0, +), length = min(last - start, total * beat)
        var done = 0.0
        return zip(words, weights).map { word, weight in
            let from = start + length * done / total
            done += weight
            return Word(text: word, start: from, end: start + length * done / total)
        }
    }

    private static func split(_ text: String) -> [String] { text.split(whereSeparator: \.isWhitespace).map(String.init) }
}
