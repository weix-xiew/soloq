import Foundation
import Observation
import UIKit

/// Copies the library from the computer. A copy that was interrupted continues where it ended.
@MainActor @Observable
final class Sync {
    enum Stage: Equatable {
        case idle
        case connecting
        case songs(done: Int, total: Int)
        case lyrics(done: Int, total: Int)
        case failed(String)
        case done(added: Int, missing: Int)
    }

    private(set) var stage = Stage.idle
    private let store: Store
    @ObservationIgnored private var task: Task<Void, Never>?

    init(_ store: Store) {
        self.store = store
    }

    var running: Bool {
        switch stage {
        case .connecting, .songs, .lyrics: true
        default: false
        }
    }

    /// From a scanned code or an opened link. False when it isn't one of ours.
    @discardableResult
    func pair(_ link: String) -> Bool {
        guard let connection = Connection(link: link) else { return false }
        task?.cancel()
        store.connect(connection)
        start(patience: 25) // iOS asks about the local network first, and nothing works until that is answered
        return true
    }

    func start(quiet: Bool = false, patience: TimeInterval = 0) {
        guard let connection = store.connection else { return }
        task?.cancel()
        if !quiet { stage = .connecting } // at once, so that `startIfDue` leaves this one alone
        task = Task { await run(connection, quiet: quiet, patience: patience) }
    }

    func cancel() {
        task?.cancel()
        stage = .idle
    }

    /// When the app opens: brings news if the computer happens to be near, and says nothing if it isn't.
    func startIfDue() {
        guard !running, !store.rests, store.connection != nil, Date.now.timeIntervalSince(store.synced ?? .distantPast) > 1800 else { return }
        start(quiet: true)
    }

    private func run(_ connection: Connection, quiet: Bool, patience: TimeInterval) async {
        UIApplication.shared.isIdleTimerDisabled = true // copying stops when the screen locks
        let more = UIApplication.shared.beginBackgroundTask()
        defer {
            UIApplication.shared.isIdleTimerDisabled = false
            UIApplication.shared.endBackgroundTask(more)
        }
        do {
            let computer = try await find(connection, patience: patience)
            let (added, missing) = try await copy(from: computer)
            try Task.checkCancellation()
            store.finished()
            stage = quiet && added == 0 ? .idle : .done(added: added, missing: missing)
        } catch {
            log.error("Copying ended: \(String(describing: error), privacy: .public)")
            if Task.isCancelled { return } // whoever cancelled has already set the stage
            stage = quiet && stage == .idle ? .idle : .failed(message(error, connection.name))
        }
    }

    private func find(_ connection: Connection, patience: TimeInterval) async throws -> Computer {
        let deadline = Date.now + patience
        while true {
            do {
                return try await Computer.find(connection)
            } catch LinkError.unreachable where Date.now < deadline {
                try await Task.sleep(for: .seconds(1))
            }
        }
    }

    private func copy(from computer: Computer) async throws -> (added: Int, missing: Int) {
        let changes = store.changes
        if !changes.isEmpty {
            try await computer.post("/phone/changes", JSONEncoder().encode(changes))
            store.delivered(changes)
        }
        store.accept(try JSONDecoder().decode(Snapshot.self, from: await computer.data("/phone/library")))

        let wanted = store.wanted
        let need = Int64(wanted.reduce(0) { $0 + $1.size }) + 200_000_000
        let free = Disk.freeBytes
        if !wanted.isEmpty, free < need { throw LinkError.full(need - free) }

        let covers = store.coverIds.filter { !Disk.exists(Disk.cover($0)) }
        try await each(Array(covers), atOnce: 4) { id in
            try Disk.place(await computer.file("/phone/covers/\(id)"), at: Disk.cover(id))
        } finished: { _, _ in }

        var done = 0, missing = 0
        if !wanted.isEmpty { stage = .songs(done: 0, total: wanted.count) }
        try await each(wanted, atOnce: 3) { track in
            try Disk.place(await computer.file("/phone/tracks/\(track.id)"), at: Disk.music(track.id))
        } finished: { [self] track, copied in
            done += 1
            if copied { store.arrived(track) } else { missing += 1 }
            stage = .songs(done: done, total: wanted.count)
        }

        // The computer may have to look these up on the internet, so they come last: the music can already play.
        let silent = store.all.filter { !hasFreshLyrics($0.id) }
        var read = 0
        if !silent.isEmpty, !wanted.isEmpty { stage = .lyrics(done: 0, total: silent.count) }
        try await each(silent, atOnce: 2, forgiving: true) { track in
            try await computer.data("/phone/lyrics/\(track.id)").write(to: Disk.lyrics(track.id), options: .atomic)
        } finished: { [self] _, _ in
            read += 1
            if case .lyrics = stage { stage = .lyrics(done: read, total: silent.count) }
        }
        return (wanted.count - missing, missing)
    }

    /// Songs without lyrics are asked about again after a few days; someone may have written them.
    private func hasFreshLyrics(_ id: Int) -> Bool {
        let file = Disk.lyrics(id)
        guard Disk.exists(file) else { return false }
        if store.lyrics(id) != nil { return true }
        let written = (try? file.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
        return Date.now.timeIntervalSince(written ?? .distantPast) < 4 * 86400
    }

    /// Runs `work` for all items, a few at the same time. One that the computer doesn't have is skipped, a lost
    /// connection is retried twice and then ends everything (or skips the item when `forgiving`).
    private func each<Item: Sendable>(
        _ items: [Item], atOnce: Int, forgiving: Bool = false, work: @escaping @Sendable (Item) async throws -> Void,
        finished: @MainActor (Item, Bool) -> Void
    ) async throws {
        try await withThrowingTaskGroup(of: (Item, Bool).self) { group in
            var waiting = items.makeIterator()
            func add() {
                guard let item = waiting.next() else { return }
                group.addTask {
                    for attempt in 0... {
                        do {
                            try await work(item)
                            return (item, true)
                        } catch LinkError.gone {
                            return (item, false)
                        } catch {
                            try Task.checkCancellation()
                            if attempt == 2 || error is LinkError {
                                if forgiving { return (item, false) }
                                throw error
                            }
                            try await Task.sleep(for: .seconds(attempt + 1))
                        }
                    }
                    return (item, false)
                }
            }
            for _ in 0..<atOnce { add() }
            while let (item, worked) = try await group.next() {
                finished(item, worked)
                add()
            }
        }
    }

    private func message(_ error: Error, _ name: String) -> String {
        if let known = error as? LinkError { return known.localizedDescription }
        if error is URLError { return "The connection to \(name) was lost. Keep SoloQ open on both sides and try again; copying continues where it stopped." }
        if error is DecodingError { return "This iPhone and \(name) have different versions of SoloQ. Update both." }
        return error.localizedDescription
    }
}
