import Foundation

/// The play queue as plain data; the same rules as `web/src/lib/player/queue.js`.
struct PlayQueue: Codable, Equatable {
    struct Entry: Codable, Equatable, Identifiable {
        var uid = UUID()
        let track: Int
        /// Queued by hand. These always come first among those that follow.
        var manual = false
        /// Added with "Play next".
        var next = false

        var id: UUID { uid }
    }

    /// What has played, the current song at `index`, then what follows.
    private(set) var entries: [Entry] = []
    private(set) var index = -1
    /// The order without shuffle, while shuffle is on.
    private(set) var original: [Entry]?

    var current: Entry? { entries.indices.contains(index) ? entries[index] : nil }
    var upcoming: [Entry] { Array(entries.dropFirst(index + 1)) }
    var shuffled: Bool { original != nil }

    private var handEnd: Int {
        var end = index + 1
        while end < entries.count, entries[end].manual { end += 1 }
        return end
    }

    init() {}

    /// A new list to play. Songs that were queued by hand before stay next in line.
    init(_ tracks: [Int], start: Int, shuffled: Bool, after previous: PlayQueue = PlayQueue()) {
        let all = tracks.map { Entry(track: $0) }
        let hand = Array(previous.entries[min(previous.index + 1, previous.entries.count)..<previous.handEnd])
        guard all.indices.contains(start) else { return }
        if shuffled {
            var rest = all
            rest.remove(at: start)
            entries = [all[start]] + hand + rest.shuffled()
            index = 0
            original = all
        } else {
            entries = Array(all[...start]) + hand + Array(all[(start + 1)...])
            index = start
        }
    }

    mutating func playNext(_ tracks: [Int]) {
        var at = index + 1
        while at < entries.count, entries[at].next { at += 1 }
        insert(tracks.map { Entry(track: $0, manual: true, next: true) }, at: at)
    }

    mutating func add(_ tracks: [Int]) {
        insert(tracks.map { Entry(track: $0, manual: true) }, at: handEnd)
    }

    private mutating func insert(_ added: [Entry], at: Int) {
        guard !added.isEmpty else { return }
        entries.insert(contentsOf: added, at: at)
        index = max(index, 0) // into an empty queue: the first one becomes the current song
    }

    mutating func shuffle() {
        guard original == nil else { return }
        let at = handEnd
        original = entries.filter { !$0.manual }
        entries = Array(entries[..<at]) + entries[at...].shuffled()
    }

    /// Back to the original order around the current song. Songs queued by hand that have been played are dropped.
    mutating func unshuffle() {
        guard let order = original else { return }
        original = nil
        guard let current else { return }
        let anchor = entries[...index].last { !$0.manual }
        let at = (order.firstIndex { $0.uid == anchor?.uid } ?? -1) + 1
        var before = Array(order[..<at])
        if current.manual { before.append(current) }
        let hand = Array(entries[(index + 1)..<handEnd])
        entries = before + hand + Array(order[at...])
        index = before.count - 1
    }

    /// To the next song in line. With `wrap` it starts over, in a new random order when shuffled. False at the end.
    mutating func advance(wrap: Bool = false, playable: (Int) -> Bool = { _ in true }) -> Bool {
        if let next = entries.indices.first(where: { $0 > index && playable(entries[$0].track) }) {
            index = next
            return true
        }
        guard wrap else { return false }
        var list = entries.filter { !$0.manual }
        if list.isEmpty { list = entries }
        if original != nil {
            let last = current?.track
            list.shuffle()
            // Not the song that has just ended, if there is another one.
            if let other = list.firstIndex(where: { $0.track != last && playable($0.track) }) { list.swapAt(0, other) }
        }
        guard let first = list.firstIndex(where: { playable($0.track) }) else { return false }
        entries = list
        index = first
        return true
    }

    /// What `advance` would play, without moving. Nil at the end, or when it is decided only then.
    func following(playable: (Int) -> Bool) -> Int? {
        entries.dropFirst(index + 1).first { playable($0.track) }?.track
    }

    mutating func goBack(playable: (Int) -> Bool = { _ in true }) -> Bool {
        guard let found = entries.indices.last(where: { $0 < index && playable(entries[$0].track) }) else { return false }
        index = found
        return true
    }

    /// To the first song, for starting over.
    mutating func rewind(playable: (Int) -> Bool = { _ in true }) -> Bool {
        guard let first = entries.firstIndex(where: { playable($0.track) }) else { return false }
        index = first
        return true
    }

    mutating func jump(to uid: UUID) {
        if let at = entries.firstIndex(where: { $0.uid == uid }) { index = at }
    }

    /// Removes songs that are still to come.
    mutating func remove(_ uids: Set<UUID>) {
        let lost = Set(upcoming.map(\.uid)).intersection(uids)
        entries.removeAll { lost.contains($0.uid) }
        original?.removeAll { lost.contains($0.uid) }
    }

    /// Moves songs within `upcoming`, the way a list reports it. Between songs queued by hand they count as such.
    mutating func move(_ from: IndexSet, to: Int) {
        var list = upcoming
        let moved = from.map { list[$0].uid }
        list.move(from, to: to)
        for uid in moved {
            guard let at = list.firstIndex(where: { $0.uid == uid }) else { continue }
            let was = list[at].manual
            if at + 1 < list.count, list[at + 1].manual { list[at].manual = true } else if at > 0, !list[at - 1].manual { list[at].manual = false }
            list[at].next = list[at].manual && at + 1 < list.count && list[at + 1].next
            guard original != nil, was != list[at].manual else { continue }
            original!.removeAll { $0.uid == uid }
            if !list[at].manual {
                let after = at > 0 ? original!.firstIndex { $0.uid == list[at - 1].uid } : nil
                original!.insert(list[at], at: (after ?? original!.count - 1) + 1)
            }
        }
        entries = Array(entries[...index]) + list
    }

    mutating func clearUpcoming() {
        remove(Set(upcoming.map(\.uid)))
    }
}

private extension Array {
    /// The same as SwiftUI's `move(fromOffsets:toOffset:)`, without needing SwiftUI here.
    mutating func move(_ from: IndexSet, to: Int) {
        let moved = from.map { self[$0] }
        let place = to - from.filter { $0 < to }.count
        for at in from.reversed() { remove(at: at) }
        insert(contentsOf: moved, at: place)
    }
}
