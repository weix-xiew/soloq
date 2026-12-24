import Foundation

/// Where songs can be taken over from: the computer, or what an older version of this app has left.
protocol Origin: Sendable {
    func cover(_ id: String) async throws -> URL
    func song(_ id: Int) async throws -> URL
    func lyrics(_ id: Int) async throws -> Data
}

/// Hands the songs of an origin over to the core. What is here already, or was deleted here, stays as it is.
final class Intake: @unchecked Sendable {
    private struct Plan: Decodable {
        let songs: [Int]
        let covers: [String]
    }

    private let origin: Origin
    private var list: [String: Any]
    private let tracks: [Int: [String: Any]]
    private let albums: [Int: [String: Any]]
    private let artists: [Int: [String: Any]]

    /// `list` is what the computer answers to `/phone/library`.
    init(_ list: Data, from origin: Origin) throws {
        guard let all = try JSONSerialization.jsonObject(with: list) as? [String: Any] else { throw CocoaError(.coderReadCorrupt) }
        func table(_ name: String) -> [Int: [String: Any]] {
            Dictionary((all[name] as? [[String: Any]] ?? []).compactMap { item in (item["id"] as? Int).map { ($0, item) } }, uniquingKeysWith: { $1 })
        }
        self.origin = origin
        self.list = all
        (tracks, albums, artists) = (table("tracks"), table("albums"), table("artists"))
    }

    /// `again` also brings back songs that were deleted on the phone.
    @MainActor
    func run(again: Bool = false, progress: (_ done: Int, _ total: Int) -> Void) async throws -> (added: Int, missing: Int) {
        list["again"] = again
        let plan: Plan = try await Engine.ask("POST", "/api/local/plan", json: list)
        let need = plan.songs.reduce(Int64(200_000_000)) { $0 + Int64(tracks[$1]?["size"] as? Int ?? 0) }
        if !plan.songs.isEmpty, Disk.freeBytes < need { throw LinkError.full(need - Disk.freeBytes) }

        try await each(plan.covers, atOnce: 4) { [self] id in
            let file = try await origin.cover(id)
            try await Engine.send("POST", "/api/local/cover", json: ["id": id, "file": file.path])
        } finished: { _, _ in }

        var done = 0, missing = 0
        if !plan.songs.isEmpty { progress(0, plan.songs.count) }
        try await each(plan.songs, atOnce: 3) { [self] id in try await take(id) } finished: { _, copied in
            done += 1
            if !copied { missing += 1 }
            progress(done, plan.songs.count)
            if done % 25 == 0 { Task { try? await self.arrangePlaylists() } } // so that they fill while the rest is on its way
        }
        try await arrangePlaylists()
        return (plan.songs.count - missing, missing)
    }

    private func arrangePlaylists() async throws { try await Engine.send("POST", "/api/local/playlists", json: list) }

    private func take(_ id: Int) async throws {
        guard let track = tracks[id] else { throw LinkError.gone }
        let file = try await origin.song(id)
        defer { try? FileManager.default.removeItem(at: file) } // the core has moved it, unless something went wrong
        let artists = (track["artistIds"] as? [Int] ?? []).compactMap { self.artists[$0] }
        let album = (track["albumId"] as? Int).flatMap { albums[$0] }
        try await Engine.send("POST", "/api/local/song", json: ["track": track, "album": album ?? NSNull(), "artists": artists, "file": file.path])
    }

    /// The computer may have to look for them on the internet, so they come last: the music can already play.
    @MainActor
    func takeLyrics(progress: (_ done: Int, _ total: Int) -> Void) async throws {
        var asked = Set(UserDefaults.standard.stringArray(forKey: "lyricsAsked") ?? [])
        asked.formUnion(try await Engine.get("/api/local/lyrics") as [String])
        let wanted = tracks.keys.filter { !asked.contains(tracks[$0]?["videoId"] as? String ?? "") }.sorted()
        var done = 0
        if !wanted.isEmpty { progress(0, wanted.count) }
        try await each(wanted, atOnce: 2, forgiving: true) { [self] id in
            let lyrics = try JSONSerialization.jsonObject(with: await origin.lyrics(id))
            try await Engine.send("POST", "/api/local/lyrics", json: ["videoId": tracks[id]?["videoId"] ?? "", "lyrics": lyrics])
        } finished: { id, answered in
            done += 1
            if answered, let video = tracks[id]?["videoId"] as? String { asked.insert(video) }
            progress(done, wanted.count)
        }
        UserDefaults.standard.set(Array(asked), forKey: "lyricsAsked")
    }
}

/// Runs `work` for all items, a few at the same time. One that isn't there or can't be read is skipped, a lost
/// connection is retried twice and then ends everything (or skips the item when `forgiving`).
@MainActor
func each<Item: Sendable>(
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
                    } catch let problem as Engine.Problem {
                        log.error("Not taken over: \(problem.message, privacy: .public)")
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

extension Computer: Origin {
    func cover(_ id: String) async throws -> URL { try await file("/phone/covers/\(id)") }
    func song(_ id: Int) async throws -> URL { try await file("/phone/tracks/\(id)") }
    func lyrics(_ id: Int) async throws -> Data { try await data("/phone/lyrics/\(id)") }
}

/// Up to version 1.6 the app was only a copy of the computer's library. Its files move to the core, without a network.
struct OldLibrary: Origin {
    private struct Saved: Decodable {
        struct Song: Decodable {
            let id: Int
            let videoId: String
        }

        struct Snapshot: Decodable { let tracks: [Song] }

        struct Changes: Decodable {
            let batch: String
            let likes: [Int: Bool]
            let plays: [[Int]]
        }

        let snapshot: Snapshot?
        let files: [Int: Int]
        let changes: Changes
        let connection: Connection?
    }

    func cover(_ id: String) async throws -> URL { try there("covers/\(id).jpg") }
    func song(_ id: Int) async throws -> URL { try there("music/\(id).mp3") }
    func lyrics(_ id: Int) async throws -> Data { try Data(contentsOf: there("lyrics/\(id).json")) }

    private func there(_ path: String) throws -> URL {
        let file = Disk.root.appending(path: path)
        guard Disk.exists(file) else { throw LinkError.gone }
        return file
    }

    @MainActor
    static func takeOver(_ store: Store) async throws {
        let state = Disk.root.appending(path: "library.json")
        guard Disk.exists(state) else { return }
        if let data = try? Data(contentsOf: state), let old = try? JSONDecoder().decode(Saved.self, from: data) {
            if let snapshot = old.snapshot, let all = try JSONSerialization.jsonObject(with: data) as? [String: Any], var list = all["snapshot"] as? [String: Any] {
                list["tracks"] = (list["tracks"] as? [[String: Any]] ?? []).filter { old.files[$0["id"] as? Int ?? 0] != nil }
                let intake = try Intake(JSONSerialization.data(withJSONObject: list), from: OldLibrary())
                _ = try await intake.run { _, _ in }
                try await intake.takeLyrics { _, _ in }
                let videos = Dictionary(snapshot.tracks.map { ($0.id, $0.videoId) }, uniquingKeysWith: { $1 })
                store.remember(Changes(
                    batch: old.changes.batch,
                    likes: Dictionary(old.changes.likes.compactMap { id, liked in videos[id].map { ($0, liked) } }, uniquingKeysWith: { $1 }),
                    plays: old.changes.plays.compactMap { play in play.count == 2 ? videos[play[0]].map { .init(video: $0, at: play[1]) } : nil }
                ))
            }
            if store.connection == nil { store.connect(old.connection) }
        }
        for name in ["library.json", "music", "covers", "lyrics"] { try? FileManager.default.removeItem(at: Disk.root.appending(path: name)) }
    }
}
