import Foundation
import Observation

/// The library on this phone, and what is remembered about it.
@MainActor @Observable
final class Store {
    private struct Saved: Codable {
        var snapshot: Snapshot?
        var files: [Int: Int] = [:]
        var changes = Changes()
        var connection: Connection?
        var synced: Date?
        var rests = false
    }

    private var saved = Saved()
    @ObservationIgnored private var saving: Task<Void, Never>?

    private(set) var byId: [Int: Track] = [:]
    /// Songs that can be played now, by title.
    private(set) var tracks: [Track] = []
    private(set) var albums: [Album] = []
    private(set) var artists: [Artist] = []
    private(set) var liked: [Track] = []
    private(set) var recentlyAdded: [Track] = []
    private(set) var recentlyPlayed: [Track] = []
    private(set) var mostPlayed: [Track] = []
    @ObservationIgnored private var albumTracks: [Int: [Track]] = [:]
    @ObservationIgnored private var artistTracks: [Int: [Track]] = [:]
    @ObservationIgnored private var words: [Int: String] = [:]

    init() {
        if let data = try? Data(contentsOf: Disk.state), let read = try? JSONDecoder().decode(Saved.self, from: data) {
            saved = read
            saved.files = saved.files.filter { Disk.exists(Disk.music($0.key)) }
        }
        rebuild()
    }

    var connection: Connection? { saved.connection }
    var synced: Date? { saved.synced }
    /// The music was removed on purpose, so nothing is copied until the user asks for it.
    var rests: Bool { saved.rests }
    var changes: Changes { saved.changes }
    var playlists: [Playlist] { saved.snapshot?.playlists ?? [] }
    var bytes: Int { saved.files.values.reduce(0, +) }

    func playable(_ id: Int) -> Bool { saved.files[id] != nil && byId[id] != nil }
    func album(_ id: Int?) -> Album? { id.flatMap { id in saved.snapshot?.albums.first { $0.id == id } } }
    func artist(_ id: Int) -> Artist? { saved.snapshot?.artists.first { $0.id == id } }
    func playlist(_ id: Int) -> Playlist? { playlists.first { $0.id == id } }
    func tracks(of playlist: Playlist) -> [Track] { playlist.trackIds.filter(playable).compactMap { byId[$0] } }
    func tracks(of album: Album) -> [Track] { albumTracks[album.id] ?? [] }
    func tracks(of artist: Artist) -> [Track] { artistTracks[artist.id] ?? [] }
    func cover(of artist: Artist) -> String? { artist.image ?? tracks(of: artist).first { $0.cover != nil }?.cover }

    func lyrics(_ id: Int) -> Lyrics? {
        guard let data = try? Data(contentsOf: Disk.lyrics(id)), let lyrics = try? JSONDecoder().decode(Lyrics.self, from: data),
              lyrics.lines.contains(where: { !$0.text.isEmpty }) else { return nil }
        return lyrics
    }

    /// Every word has to be somewhere in the title, artist or album; accents don't matter.
    func search(_ text: String) -> [Track] {
        let wanted = text.plain.split(separator: " ")
        guard !wanted.isEmpty else { return [] }
        return tracks.filter { track in wanted.allSatisfy { words[track.id]?.contains($0) == true } }
            .sorted { $0.title.plain.hasPrefix(wanted[0]) && !$1.title.plain.hasPrefix(wanted[0]) }
    }

    // MARK: - Changes made here

    func isLiked(_ id: Int) -> Bool { byId[id]?.liked != nil }

    func like(_ id: Int, _ liked: Bool) {
        update(id) { $0.liked = liked ? Int(Date.now.timeIntervalSince1970) : nil }
        saved.changes.likes[id] = liked
        rebuild()
        save()
    }

    func played(_ id: Int) {
        let now = Int(Date.now.timeIntervalSince1970)
        update(id) { $0.plays += 1; $0.lastPlayed = now }
        saved.changes.plays.append([id, now])
        if saved.changes.plays.count > 4000 { saved.changes.plays.removeFirst() }
        rebuild()
        save()
    }

    private func update(_ id: Int, _ change: (inout Track) -> Void) {
        guard let at = saved.snapshot?.tracks.firstIndex(where: { $0.id == id }) else { return }
        change(&saved.snapshot!.tracks[at])
    }

    // MARK: - Copying from the computer

    func connect(_ connection: Connection) {
        saved.connection = connection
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

    /// A new list of everything. Files of songs that aren't in it any more go away.
    func accept(_ snapshot: Snapshot) {
        var snapshot = snapshot
        if let old = saved.snapshot, old.library != snapshot.library { // another computer: the numbers mean other songs
            saved.files = [:]
            Disk.clean("lyrics", keep: [])
        }
        for (id, liked) in saved.changes.likes { // pressed while the list was on its way
            if let at = snapshot.tracks.firstIndex(where: { $0.id == id }) {
                snapshot.tracks[at].liked = liked ? snapshot.tracks[at].liked ?? Int(Date.now.timeIntervalSince1970) : nil
            }
        }
        saved.snapshot = snapshot
        saved.connection?.hosts = snapshot.hosts
        saved.connection?.port = snapshot.port
        saved.connection?.name = snapshot.name
        let known = Set(snapshot.tracks.map(\.id))
        saved.files = saved.files.filter { known.contains($0.key) }
        rebuild()
        save()
        Disk.clean("music", keep: Set(saved.files.keys.map { "\($0).mp3" }))
        Disk.clean("lyrics", keep: Set(known.map { "\($0).json" }))
        Disk.clean("covers", keep: Set(coverIds.map { "\($0).jpg" }))
    }

    /// Songs whose file isn't here yet, or has changed on the computer.
    var wanted: [Track] {
        (saved.snapshot?.tracks ?? []).filter { saved.files[$0.id] != $0.size }.sorted { $0.added > $1.added }
    }

    var coverIds: Set<String> {
        guard let all = saved.snapshot else { return [] }
        return Set((all.tracks.map(\.cover) + all.albums.map(\.cover) + all.artists.map(\.image) + all.playlists.map(\.cover)).compactMap { $0 })
    }

    var all: [Track] { saved.snapshot?.tracks ?? [] }

    func arrived(_ track: Track) {
        saved.files[track.id] = track.size
        rebuild()
        save()
    }

    func finished() {
        (saved.synced, saved.rests) = (.now, false)
        save()
    }

    func removeMusic() {
        saved.files = [:]
        (saved.synced, saved.rests) = (nil, true)
        rebuild()
        save()
        Disk.clean("music", keep: [])
    }

    func forget() {
        removeMusic()
        saved = Saved()
        rebuild()
        save()
        Disk.clean("covers", keep: [])
        Disk.clean("lyrics", keep: [])
    }

    // MARK: - Keeping it

    private func rebuild() {
        let all = saved.snapshot
        byId = Dictionary(uniqueKeysWithValues: (all?.tracks ?? []).map { ($0.id, $0) })
        tracks = (all?.tracks ?? []).filter { saved.files[$0.id] != nil }
            .sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending }
        albumTracks = Dictionary(grouping: tracks.filter { $0.albumId != nil }, by: { $0.albumId! })
            .mapValues { $0.sorted { ($0.trackNo ?? .max, $0.title) < ($1.trackNo ?? .max, $1.title) } }
        artistTracks = [:]
        for track in tracks { for id in track.artistIds { artistTracks[id, default: []].append(track) } }
        // One song from an album isn't an album; YouTube Music gives every single one of its own.
        albums = (all?.albums ?? []).filter { (albumTracks[$0.id]?.count ?? 0) > 1 }
            .sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending }
        artists = (all?.artists ?? []).filter { artistTracks[$0.id] != nil }
            .sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
        liked = tracks.filter { $0.liked != nil }.sorted { $0.liked! > $1.liked! }
        recentlyAdded = Array(tracks.sorted { $0.added > $1.added }.prefix(20))
        recentlyPlayed = Array(tracks.filter { $0.lastPlayed != nil }.sorted { $0.lastPlayed! > $1.lastPlayed! }.prefix(20))
        mostPlayed = Array(tracks.filter { $0.plays > 1 }.sorted { $0.plays > $1.plays }.prefix(20))
        let titles = Dictionary(uniqueKeysWithValues: (all?.albums ?? []).map { ($0.id, $0.title) })
        words = Dictionary(uniqueKeysWithValues: tracks.map {
            ($0.id, "\($0.title) \($0.artist) \($0.albumId.flatMap { titles[$0] } ?? "")".plain)
        })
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
