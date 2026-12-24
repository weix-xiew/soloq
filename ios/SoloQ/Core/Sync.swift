import Foundation
import Observation
import UIKit

/// Copies music from the computer, for those who have SoloQ there, too. A copy that was interrupted continues where it ended.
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
    @ObservationIgnored private var again = false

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

    /// `again` also brings back songs that were deleted here.
    func start(quiet: Bool = false, patience: TimeInterval = 0, again: Bool = false) {
        guard let connection = store.connection else { return }
        self.again = again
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
        guard !running, store.connection != nil, Date.now.timeIntervalSince(store.synced ?? .distantPast) > 1800 else { return }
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
            store.finishedCopying()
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

    private struct List: Decodable {
        struct Song: Decodable {
            let id: Int
            let videoId: String
        }

        let name: String
        let hosts: [String]
        let port: Int
        let tracks: [Song]
    }

    private func copy(from computer: Computer) async throws -> (added: Int, missing: Int) {
        try await Engine.start()
        var data = try await computer.data("/phone/library")
        let list = try JSONDecoder().decode(List.self, from: data)
        if var connection = store.connection {
            (connection.name, connection.hosts, connection.port) = (list.name, list.hosts, list.port)
            store.connect(connection)
        }
        let changes = store.changes
        if !changes.isEmpty { // the computer has numbers of its own for the songs
            let ids = Dictionary(list.tracks.map { ($0.videoId, $0.id) }, uniquingKeysWith: { $1 })
            let likes = Dictionary(changes.likes.compactMap { video, liked in ids[video].map { (String($0), liked) } }, uniquingKeysWith: { $1 })
            let plays = changes.plays.compactMap { play in ids[play.video].map { [$0, play.at] } }
            let body = try JSONSerialization.data(withJSONObject: ["batch": changes.batch, "likes": likes, "plays": plays] as [String: Any])
            try await computer.post("/phone/changes", body)
            store.delivered(changes)
            data = try await computer.data("/phone/library")
        }
        let intake = try Intake(data, from: computer)
        let result = try await intake.run(again: again) { [self] done, total in stage = .songs(done: done, total: total) }
        if case .songs = stage { stage = .lyrics(done: 0, total: 0) }
        try await intake.takeLyrics { [self] done, total in if stage != .idle { stage = .lyrics(done: done, total: total) } }
        return result
    }

    private func message(_ error: Error, _ name: String) -> String {
        if let known = error as? LinkError { return known.localizedDescription }
        if error is URLError { return "The connection to \(name) was lost. Keep SoloQ open on both sides and try again; copying continues where it stopped." }
        if error is DecodingError { return "This iPhone and \(name) have different versions of SoloQ. Update both." }
        return error.localizedDescription
    }
}
