import XCTest
@testable import SoloQ

final class TimingTests: XCTestCase {
    func testReadsWhatTheComputerSends() throws {
        let json = #"{"synced": true, "exact": true, "source": "LRCLIB", "lines": [[1.5, "One two", 3, [[1.5, "One"], [2, "two"]]], [4, "", null, null], [8, "Three", null, null]]}"#
        let lyrics = try JSONDecoder().decode(Lyrics.self, from: Data(json.utf8))
        XCTAssertEqual(lyrics.lines[0].words?[1], Lyrics.Word(start: 2, text: "two"))
        XCTAssertNil(lyrics.lines[1].end)
        XCTAssertEqual(try JSONDecoder().decode(Lyrics.self, from: JSONEncoder().encode(lyrics)).lines, lyrics.lines)

        let timing = Timing(lyrics.lines)
        XCTAssertEqual(timing.lines[0].words.map(\.start), [1.5, 2])
        XCTAssertEqual(timing.lines[0].words[0].end, 2)
        XCTAssertTrue(timing.lines[1].pause)
        XCTAssertEqual(timing.lines[1].words.last?.end ?? 0, 8, accuracy: 0.001)
        XCTAssertEqual([0, 1.5, 5, 99].map(timing.line(at:)), [-1, 0, 1, 2])
    }

    func testWordsShareALineByTheirLength() {
        let timing = Timing([.init(start: 0, text: "a banana"), .init(start: 1, text: "next")])
        let words = timing.lines[0].words
        XCTAssertEqual(words[0].end, words[1].start)
        XCTAssertLessThan(words[0].end - words[0].start, words[1].end - words[1].start)
        XCTAssertLessThanOrEqual(words[1].end, 1.0001)
        XCTAssertEqual(words[0].sung(-1), 0)
        XCTAssertEqual(words[0].sung(5), 1)
    }

    func testSlowSongsAreSungSlowly() {
        let slow = (0..<6).map { Lyrics.Line(start: Double($0) * 6, text: "la la la") }
        let fast = (0..<6).map { Lyrics.Line(start: Double($0), text: "la la la") }
        XCTAssertGreaterThan(Timing.beat(slow), Timing.beat(fast) * 3)
    }
}
