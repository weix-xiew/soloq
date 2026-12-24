import Foundation
import Observation

/// The library as the pages show it. The core keeps it; this is what it said last, so that the app opens at once.
@MainActor @Observable
final class Store {
    struct Library: Codable {
        var tracks: [Track] = []
        var albums: [Album] = []
        var artists: [Artist] = []
    }

    private struct Queue: Codable {
        var paused = false
        var jobs: [Job] = []
    }

    private struct Bootstrap: Decodable {
        let library: Library
        let playlists: [Playlist]
        let settings: Settings
        let downloads: Queue
    }

    struct Settings: Codable {
        var parallel_downloads = 2
        var rights_ack = false
    }

    private struct Saved: Codable {
        var library = Library()
        var playlists: [Playlist] = []
        /// Where the songs are, below `Disk.core`.
        var files: [Int: String] = [:]
        var changes = Changes()
        var connection: Connection?
        var synced: Date?
    }

    private var saved = Saved()
    @ObservationIgnored private var saving: Task<Void, Never>?

    /// The core has answered. Until then the last known state is shown.
    private(set) var ready = false
    private(set) var failure: String?
    private(set) var byId: [Int: Track] = [:]
    /// Songs that can be played now, by title.
    private(set) var tracks: [Track] = []
    private(set) var albums: [Album] = []
    /// Releases of which only one song is here; YouTube Music gives every single an album of its own.
    private(set) var singles: [Album] = []
    private(set) var artists: [Artist] = []
    private(set) var liked: [Track] = []
    private(set) var recentlyAdded: [Track] = []
    private(set) var recentlyPlayed: [Track] = []
    private(set) var mostPlayed: [Track] = []
    /// Songs whose file is gone, for example after the phone was restored from a backup.
    private(set) var lost: [Track] = []
    private(set) var recommended: [Int] = []
    private(set) var jobs: [Job] = []
    private(set) var downloadsPaused = false
    private(set) var settings = Settings()
    @ObservationIgnored private var albumTracks: [Int: [Track]] = [:]
    @ObservationIgnored private var artistTracks: [Int: [Track]] = [:]
    @ObservationIgnored private var words: [Int: String] = [:]
    private var byVideo: [String: Int] = [:]

    /// Songs from YouTube that are shown or queued somewhere, by the ids they have here.
    private var online: [Int: (song: OnlineTrack, track: Track)] = [:]
    @ObservationIgnored private var onlineIds: [String: Int] = [:]
    @ObservationIgnored private var lastId = 0
    /// Their sound, for those that were fetched since the app was opened.
    @ObservationIgnored private var heard: [String: URL] = [:]
    @ObservationIgnored private var knownLyrics: [String: Lyrics] = [:]

    init() {
        if let data = try? Data(contentsOf: Disk.state), let read = try? JSONDecoder().decode(Saved.self, from: data) { saved = read }
        rebuild()
    }

    // MARK: - The core

    /// Runs as long as the app does.
    func run() async {
        do {
            try await Engine.start()
            try await OldLibrary.takeOver(self)
            try await reload()
            ready = true
        } catch {
            log.error("The core didn't start: \(String(describing: error), privacy: .public)")
            failure = error.localizedDescription
            return
        }
        Task { try? await loadRecommendations() }
        for await event in Engine.events { await apply(event) }
    }

    func reload() async throws {
        let all: Bootstrap = try await Engine.get("/api/bootstrap")
        (saved.library, saved.playlists, settings) = (all.library, all.playlists, all.settings)
        (jobs, downloadsPaused) = (all.downloads.jobs, all.downloads.paused)
        try await findFiles()
        rebuild()
        save()
    }

    private func findFiles() async throws {
        let all: [Int: String] = try await Engine.get("/api/local/paths")
        let home = Disk.core.path(percentEncoded: false)
        saved.files = all.compactMapValues { $0.hasPrefix(home) ? String($0.dropFirst(home.count)) : nil }
    }

    private struct Ids: Decodable { let ids: [Int] }
    private struct Id: Decodable { let id: Int }

    private func apply(_ event: Engine.Event) async {
        func read<Value: Decodable>(_ type: Value.Type = Value.self) -> Value? { try? JSONDecoder().decode(type, from: event.data) }
        switch event.kind {
        case "library":
            guard let news: Library = read() else { return }
            merge(news.tracks, into: \.tracks)
            merge(news.albums, into: \.albums)
            merge(news.artists, into: \.artists)
            if !news.tracks.isEmpty { try? await findFiles() }
        case "library.removed":
            guard let gone: Ids = read() else { return }
            let ids = Set(gone.ids)
            saved.library.tracks.removeAll { ids.contains($0.id) }
            for at in saved.playlists.indices { saved.playlists[at].trackIds.removeAll { ids.contains($0) } }
        case "playlist":
            guard let playlist: Playlist = read() else { return }
            if let at = saved.playlists.firstIndex(where: { $0.id == playlist.id }) { saved.playlists[at] = playlist } else { saved.playlists.append(playlist) }
        case "playlist.removed":
            guard let gone: Id = read() else { return }
            saved.playlists.removeAll { $0.id == gone.id }
        case "playlists.order":
            guard let order: Ids = read() else { return }
            let place = Dictionary(order.ids.enumerated().map { ($1, $0) }, uniquingKeysWith: { first, _ in first })
            saved.playlists.sort { place[$0.id] ?? .max < place[$1.id] ?? .max }
        case "download":
            guard let job: Job = read() else { return }
            if let at = jobs.firstIndex(where: { $0.id == job.id }) { jobs[at] = job } else { jobs.append(job) }
            return
        case "downloads":
            guard let queue: Queue = read() else { return }
            (jobs, downloadsPaused) = (queue.jobs, queue.paused)
            return
        case "settings":
            if let new: Settings = read() { settings = new }
            return
        case "recommendations":
            if let new: Suggested = read() { recommended = adopt(new.tracks) }
            return
        default: return
        }
        rebuild()
        save()
    }

    private func merge<Item: Identifiable>(_ news: [Item], into list: WritableKeyPath<Library, [Item]>) {
        guard !news.isEmpty else { return }
        var new = Dictionary(news.map { ($0.id, $0) }, uniquingKeysWith: { $1 })
        var items = saved.library[keyPath: list]
        for at in items.indices { if let item = new.removeValue(forKey: items[at].id) { items[at] = item } }
        saved.library[keyPath: list] = items + news.filter { new[$0.id] != nil }
    }

    // MARK: - Reading

    var connection: Connection? { saved.connection }
    var synced: Date? { saved.synced }
    var changes: Changes { saved.changes }
    var playlists: [Playlist] { saved.playlists }
    var bytes: Int { tracks.reduce(0) { $0 + $1.size } }

    /// A song by its id. One from YouTube that has been downloaded since is the one in the library.
    func track(_ id: Int) -> Track? {
        guard id < 0 else { return byId[id] }
        guard let track = online[id]?.track else { return nil }
        return owned(track.videoId) ?? track
    }

    func owned(_ videoId: String) -> Track? { byVideo[videoId].flatMap { byId[$0] } }
    func tracks(_ ids: [Int]) -> [Track] { ids.compactMap(track) }
    func playable(_ id: Int) -> Bool { id < 0 ? online[id]?.song.available ?? false : saved.files[id] != nil && byId[id] != nil }
    func album(_ id: Int?) -> Album? { id.flatMap { id in saved.library.albums.first { $0.id == id } } }
    func artist(_ id: Int) -> Artist? { saved.library.artists.first { $0.id == id } }
    func playlist(_ id: Int) -> Playlist? { playlists.first { $0.id == id } }
    func tracks(of playlist: Playlist) -> [Track] { playlist.trackIds.filter(playable).compactMap { byId[$0] } }
    func tracks(of album: Album) -> [Track] { albumTracks[album.id] ?? [] }
    func tracks(of artist: Artist) -> [Track] { artistTracks[artist.id] ?? [] }
    func cover(of artist: Artist) -> String? { artist.image ?? tracks(of: artist).first { $0.cover != nil }?.cover }
    func isLiked(_ id: Int) -> Bool { byId[id]?.liked != nil }

    /// Every word has to be somewhere in the title, artist or album; accents don't matter.
    func search(_ text: String) -> [Track] {
        let wanted = text.plain.split(separator: " ")
        guard !wanted.isEmpty else { return [] }
        return tracks.filter { track in wanted.allSatisfy { words[track.id]?.contains($0) == true } }
            .sorted { $0.title.plain.hasPrefix(wanted[0]) && !$1.title.plain.hasPrefix(wanted[0]) }
    }

    // MARK: - Songs from YouTube

    private func newId() -> Int {
        lastId -= 1
        return lastId
    }

    /// Gives songs from YouTube ids, so that they can be shown and queued like the others.
    @discardableResult
    func adopt(_ songs: [OnlineTrack]) -> [Int] {
        var ids: [Int] = [], new = online
        for song in songs {
            guard let video = song.videoId else { continue }
            let id = onlineIds[video] ?? newId()
            onlineIds[video] = id
            let color = new[id]?.track.color
            new[id] = (song, Track(
                id: id, videoId: video, title: song.title, artist: song.artist, trackNo: song.trackNo, duration: song.duration ?? 0,
                cover: song.thumb, color: color
            ))
            ids.append(id)
        }
        online = new
        return ids.unique(.max)
    }

    /// The songs of a saved queue keep their ids.
    func restore(_ songs: [OnlineTrack], ids: [Int]) {
        for (song, id) in zip(songs, ids) { if let video = song.videoId { onlineIds[video] = id } }
        lastId = min(lastId, ids.min() ?? 0)
        adopt(songs)
    }

    func song(_ id: Int) -> OnlineTrack? { online[id]?.song }

    /// What the core needs to find songs of the library on YouTube again.
    func request(_ track: Track) -> OnlineTrack {
        if let song = online[track.id]?.song { return song }
        let names = track.artistIds.compactMap(artist)
        return OnlineTrack(
            videoId: track.videoId, title: track.title,
            artists: names.isEmpty ? [Reference(name: track.artist, id: nil)] : names.map { Reference(name: $0.name, id: $0.ytId) },
            album: album(track.albumId).map { Reference(name: $0.title, id: $0.ytId) }, duration: track.duration, thumb: nil, available: true
        )
    }

    /// The sound of a song if it is on the phone already.
    func file(_ track: Track) -> URL? {
        if let path = saved.files[track.id] { return Disk.core.appending(path: path) }
        return heard[track.videoId].flatMap { Disk.exists($0) ? $0 : nil }
    }

    /// Fetches a song from YouTube to listen to it once.
    func fetch(_ track: Track) async throws -> URL {
        if let file = file(track) { return file }
        struct Answer: Decodable { let file: String }
        let answer: Answer = try await Engine.ask("POST", "/api/local/listen/\(track.videoId)")
        let file = URL(filePath: answer.file)
        heard[track.videoId] = file
        return file
    }

    /// Covers from the internet don't come with their colour.
    func findColor(_ track: Track) async {
        guard track.online, track.color == nil, let cover = track.cover else { return }
        struct Answer: Decodable { let color: String? }
        let answer: Answer? = try? await Engine.get("/api/yt/color", ["url": cover])
        online[track.id]?.track.color = answer?.color
    }

    func loadRecommendations() async throws {
        let new: Suggested = try await Engine.get("/api/recommendations")
        recommended = adopt(new.tracks)
    }

    // MARK: - Lyrics

    /// With `words` also looks up when every word is sung, which takes longer.
    func lyrics(_ track: Track, words: Bool = false) async throws -> Lyrics {
        let key = track.videoId + (words ? " words" : "")
        if let known = knownLyrics[key] { return known }
        let song = request(track)
        var query = ["title": track.title, "artists": song.artists.map(\.name).joined(separator: "\n")]
        if track.duration > 0 { query["duration"] = String(track.duration) }
        if words { query["words"] = "1" }
        let found: Lyrics = try await Engine.get("/api/lyrics/\(track.videoId)", query)
        if !found.isEmpty { knownLyrics[key] = found }
        return found
    }

    // MARK: - Changes to the library

    func like(_ id: Int, _ liked: Bool) {
        guard let track = byId[id] else { return }
        if let at = saved.library.tracks.firstIndex(where: { $0.id == id }) { saved.library.tracks[at].liked = liked ? Int(Date.now.timeIntervalSince1970) : nil }
        saved.changes.likes[track.videoId] = liked
        rebuild()
        save()
        Task { try? await Engine.send("POST", "/api/tracks/like", json: ["ids": [id], "liked": liked]) }
    }

    func played(_ id: Int) {
        guard let track = byId[id] else { return }
        saved.changes.plays.append(.init(video: track.videoId, at: Int(Date.now.timeIntervalSince1970)))
        if saved.changes.plays.count > 4000 { saved.changes.plays.removeFirst() }
        save()
        Task { try? await Engine.send("POST", "/api/tracks/\(id)/play") }
    }

    func edit(_ id: Int, title: String, artists: [String], album: String?) async throws {
        try await Engine.send("PATCH", "/api/tracks/\(id)", json: ["title": title, "artists": artists, "album": album ?? NSNull()])
    }

    func delete(_ ids: [Int]) async throws {
        try await Engine.send("POST", "/api/tracks/delete", json: ["ids": ids])
    }

    @discardableResult
    func createPlaylist(_ name: String, _ ids: [Int] = []) async throws -> Playlist {
        try await Engine.ask("POST", "/api/playlists", json: ["name": name, "trackIds": ids])
    }

    func rename(_ playlist: Playlist, _ name: String) async throws { try await Engine.send("PATCH", "/api/playlists/\(playlist.id)", json: ["name": name]) }
    func delete(_ playlist: Playlist) async throws { try await Engine.send("DELETE", "/api/playlists/\(playlist.id)") }
    func add(_ ids: [Int], to playlist: Playlist) async throws { try await Engine.send("POST", "/api/playlists/\(playlist.id)/tracks", json: ["ids": ids]) }
    func remove(_ ids: [Int], from playlist: Playlist) async throws { try await Engine.send("POST", "/api/playlists/\(playlist.id)/remove", json: ["ids": ids]) }
    func arrange(_ playlist: Playlist, _ ids: [Int]) async throws { try await Engine.send("PUT", "/api/playlists/\(playlist.id)/order", json: ["ids": ids]) }
    func arrangePlaylists(_ ids: [Int]) async throws { try await Engine.send("PUT", "/api/playlists/order", json: ["ids": ids]) }

    /// Nil goes back to the covers of the songs.
    func setCover(_ playlist: Playlist, _ picture: Data?) async throws {
        try await Engine.send(picture == nil ? "DELETE" : "PUT", "/api/playlists/\(playlist.id)/cover", body: picture ?? Data())
    }

    func suggestions(for playlist: Playlist, more: Bool) async throws -> [Int] {
        let new: Suggested = try await Engine.get("/api/playlists/\(playlist.id)/recommendations", more ? ["more": "1"] : [:])
        return adopt(new.tracks)
    }

    func change(_ settings: [String: Any]) async throws {
        self.settings = try await Engine.ask("PATCH", "/api/settings", json: settings)
    }

    // MARK: - Downloads

    enum Target: Equatable {
        case playlist(Int)
        case new(name: String, source: String?)
    }

    struct Queued: Decodable {
        struct Duplicate: Decodable {
            let videoId: String
            let reason: String
            let trackId: Int?
        }

        let queued: Int
        let duplicates: [Duplicate]
        let playlistId: Int?
    }

    func download(_ songs: [OnlineTrack], into target: Target?, force: Bool) async throws -> Queued {
        var body: [String: Any] = ["tracks": songs.filter { $0.available && $0.videoId != nil }.map(\.json), "force": force]
        switch target {
        case .playlist(let id): body["playlist"] = ["id": id]
        case .new(let name, let source): body["playlist"] = ["name": name, "sourceId": source ?? NSNull()] as [String: Any]
        case nil: break
        }
        return try await Engine.ask("POST", "/api/downloads", json: body)
    }

    func job(_ videoId: String) -> Job? { jobs.last { $0.videoId == videoId && !$0.finished } }
    var activeJobs: [Job] { jobs.filter(\.active) }
    /// `pause`, `resume`, `cancel`, `retry` or `force`.
    func act(_ action: String, on job: Job) async throws { try await Engine.send("POST", "/api/downloads/\(job.id)/\(action)") }
    /// `pause`, `resume` or `clear`.
    func act(_ action: String) async throws { try await Engine.send("POST", "/api/downloads/\(action)") }

    func findLost() async throws {
        for track in lost { try await Engine.send("POST", "/api/tracks/\(track.id)/redownload") }
    }

    // MARK: - The computer

    func connect(_ connection: Connection?) {
        saved.connection = connection
        if connection == nil { saved.synced = nil }
        save()
    }

    /// The computer has taken these; what happened in the meantime stays for the next time.
    func delivered(_ sent: Changes) {
        let later = saved.changes
        saved.changes = Changes(
            likes: later.likes.filter { sent.likes[$0.key] != $0.value }, plays: Array(later.plays.dropFirst(sent.plays.count))
        )
        save()
    }

    func remember(_ changes: Changes) {
        saved.changes = changes
        save()
    }

    func finishedCopying() {
        saved.synced = .now
        save()
    }

    // MARK: - Keeping it

    private func rebuild() {
        let all = saved.library
        byId = Dictionary(all.tracks.map { ($0.id, $0) }, uniquingKeysWith: { $1 })
        tracks = all.tracks.filter { saved.files[$0.id] != nil }.sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending }
        lost = all.tracks.filter { $0.missing == true }
        byVideo = Dictionary(tracks.map { ($0.videoId, $0.id) }, uniquingKeysWith: { $1 })
        albumTracks = Dictionary(grouping: tracks.filter { $0.albumId != nil }, by: { $0.albumId! })
            .mapValues { $0.sorted { ($0.trackNo ?? .max, $0.title) < ($1.trackNo ?? .max, $1.title) } }
        artistTracks = [:]
        for track in tracks { for id in track.artistIds { artistTracks[id, default: []].append(track) } }
        let releases = all.albums.sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending }
        albums = releases.filter { (albumTracks[$0.id]?.count ?? 0) > 1 }
        singles = releases.filter { albumTracks[$0.id]?.count == 1 }
        artists = all.artists.filter { artistTracks[$0.id] != nil }.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
        liked = tracks.filter { $0.liked != nil }.sorted { $0.liked! > $1.liked! }
        recentlyAdded = Array(tracks.sorted { $0.added > $1.added }.prefix(20))
        recentlyPlayed = Array(tracks.filter { $0.lastPlayed != nil }.sorted { $0.lastPlayed! > $1.lastPlayed! }.prefix(20))
        mostPlayed = Array(tracks.filter { $0.plays > 1 }.sorted { $0.plays > $1.plays }.prefix(20))
        let titles = Dictionary(all.albums.map { ($0.id, $0.title) }, uniquingKeysWith: { $1 })
        words = Dictionary(tracks.map {
            ($0.id, "\($0.title) \($0.artist) \($0.albumId.flatMap { titles[$0] } ?? "")".plain)
        }, uniquingKeysWith: { $1 })
    }

    /// Several changes in a row are written once.
    private func save() {
        saving?.cancel()
        saving = Task {
            try? await Task.sleep(for: .milliseconds(400))
            if !Task.isCancelled { saveNow() }
        }
    }

    func saveNow() {
        saving?.cancel()
        try? JSONEncoder().encode(saved).write(to: Disk.state, options: .atomic)
    }
}

extension String {
    /// For comparing: no accents, no capitals.
    var plain: String { folding(options: [.diacriticInsensitive, .caseInsensitive, .widthInsensitive], locale: nil) }
}
