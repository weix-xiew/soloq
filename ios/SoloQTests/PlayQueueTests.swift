import XCTest
@testable import SoloQ

final class PlayQueueTests: XCTestCase {
    private func order(_ queue: PlayQueue) -> [Int] { queue.entries.map(\.track) }

    func testStartsAnywhereAndEnds() {
        var queue = PlayQueue([1, 2, 3], start: 1, shuffled: false)
        XCTAssertEqual(queue.current?.track, 2)
        XCTAssertTrue(queue.advance())
        XCTAssertFalse(queue.advance())
        XCTAssertTrue(queue.advance(wrap: true))
        XCTAssertEqual(queue.current?.track, 1)
        XCTAssertFalse(queue.goBack())
    }

    func testSongsQueuedByHandComeFirstAndSurviveANewList() {
        var queue = PlayQueue([1, 2, 3], start: 0, shuffled: false)
        queue.add([10])
        queue.add([11])
        queue.playNext([20])
        XCTAssertEqual(order(queue), [1, 20, 10, 11, 2, 3])
        XCTAssertEqual(order(PlayQueue([7, 8], start: 0, shuffled: false, after: queue)), [7, 20, 10, 11, 8])
    }

    func testShuffleAndBack() {
        var queue = PlayQueue(Array(1...30), start: 4, shuffled: false)
        queue.add([99])
        queue.shuffle()
        XCTAssertEqual(queue.current?.track, 5)
        XCTAssertEqual(queue.upcoming.first?.track, 99)
        XCTAssertEqual(order(queue).sorted(), Array(1...30) + [99])
        queue.unshuffle()
        XCTAssertEqual(order(queue), [1, 2, 3, 4, 5, 99] + Array(6...30))
        XCTAssertFalse(queue.shuffled)
    }

    func testShuffledStartPlaysEverythingOnce() {
        var queue = PlayQueue(Array(1...20), start: 7, shuffled: true)
        var heard = [queue.current!.track]
        while queue.advance() { heard.append(queue.current!.track) }
        XCTAssertEqual(heard[0], 8)
        XCTAssertEqual(heard.sorted(), Array(1...20))
    }

    func testMissingSongsAreSkipped() {
        var queue = PlayQueue([1, 2, 3, 4], start: 0, shuffled: false)
        let here = { (id: Int) in id != 2 }
        XCTAssertEqual(queue.following(playable: here), 3)
        XCTAssertTrue(queue.advance(playable: here))
        XCTAssertEqual(queue.current?.track, 3)
        XCTAssertTrue(queue.goBack(playable: here))
        XCTAssertEqual(queue.current?.track, 1)
    }

    func testMoveAndRemove() {
        var queue = PlayQueue([1, 2, 3, 4], start: 0, shuffled: false)
        queue.move(IndexSet(integer: 2), to: 0)
        XCTAssertEqual(order(queue), [1, 4, 2, 3])
        queue.move(IndexSet(integer: 0), to: 3)
        XCTAssertEqual(order(queue), [1, 2, 3, 4])
        queue.remove([queue.upcoming[1].uid, queue.current!.uid]) // the current song stays
        XCTAssertEqual(order(queue), [1, 2, 4])
        queue.clearUpcoming()
        XCTAssertEqual(order(queue), [1])
    }

    func testMovingBetweenHandPickedSongsWhileShuffled() {
        var queue = PlayQueue([1, 2, 3], start: 0, shuffled: true)
        queue.add([10, 11])
        queue.move(IndexSet(integer: 3), to: 1) // a song of the list in between
        XCTAssertTrue(queue.upcoming[1].manual)
        queue.move(IndexSet(integer: 0), to: 4) // 10 to the end
        XCTAssertFalse(queue.upcoming.last!.manual)
        XCTAssertEqual(order(queue).sorted(), [1, 2, 3, 10, 11])
    }

    func testSavedAndRead() throws {
        var queue = PlayQueue([1, 2, 3], start: 1, shuffled: true)
        queue.add([9])
        XCTAssertEqual(try JSONDecoder().decode(PlayQueue.self, from: JSONEncoder().encode(queue)), queue)
    }
}
