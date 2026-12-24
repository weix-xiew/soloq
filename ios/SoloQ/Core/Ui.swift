import Observation
import SwiftUI

/// What is open, and what the app says or asks. Pages of the library are values: `Playlist`, `Album`, `Artist`.
@MainActor @Observable
final class Ui {
    enum Page: String, CaseIterable { case home = "Home", library = "Library", search = "Search", settings = "Settings" }

    /// A page of YouTube Music, by its id there.
    enum Online: Hashable { case artist(String), album(String), playlist(String), shared(String) }

    /// The pages without anything to say about which.
    enum Place: Hashable { case liked, downloads, look, computer }

    enum Sheet: Identifiable {
        case add([Track]), edit(Track), newPlaylist([Track]), arrange(Playlist)
        var id: String {
            switch self {
            case .add: "add"
            case .edit: "edit"
            case .newPlaylist: "new"
            case .arrange: "arrange"
            }
        }
    }

    struct Question {
        let title: String
        let text: String
        let button: String
        var destructive = true
        let action: () -> Void
    }

    struct Notice: Equatable {
        let id = UUID()
        let text: String
        var button: String?
        var action: (() -> Void)?
        static func == (a: Notice, b: Notice) -> Bool { a.id == b.id }
    }

    var page = Page.home
    var paths: [Page: NavigationPath] = [:]
    var playerOpen = false
    var sheet: Sheet?
    var question: Question?
    var notice: Notice?

    private let store: Store

    init(_ store: Store, start: Page) {
        self.store = store
        page = start
    }

    func path(_ page: Page) -> Binding<NavigationPath> {
        Binding { self.paths[page] ?? NavigationPath() } set: { self.paths[page] = $0 }
    }

    /// Opens a page where the user is now, also from the page of the song.
    func go(_ value: some Hashable) {
        withAnimation(.smooth(duration: 0.34)) { playerOpen = false }
        paths[page, default: NavigationPath()].append(value)
    }

    func say(_ text: String, button: String? = nil, action: (() -> Void)? = nil) {
        withAnimation(.snappy) { notice = Notice(text: text, button: button, action: action) }
    }

    /// Does something that can go wrong, and says so if it does.
    func attempt(_ work: @escaping @MainActor () async throws -> Void) {
        Task {
            do { try await work() } catch is CancellationError {} catch { say(error.localizedDescription) }
        }
    }

    // MARK: - Downloads

    /// The first download ever asks whether the user has the right to copy the music.
    func download(_ songs: [OnlineTrack], into target: Store.Target? = nil, force: Bool = false) {
        guard store.settings.rights_ack else {
            question = Question(
                title: "Before your first download",
                text: "Download only music you have the right to copy: your own recordings, songs under a free licence, or songs whose owner allows it. YouTube's terms and the copyright law of your country apply to everything you save.",
                button: "I understand", destructive: false
            ) { [self] in
                attempt { [self] in
                    try await store.change(["rights_ack": true])
                    download(songs, into: target, force: force)
                }
            }
            return
        }
        attempt { [self] in
            let result = try await store.download(songs, into: target, force: force)
            let similar = Set(result.duplicates.filter { $0.reason == "similar" }.map(\.videoId))
            let again = songs.filter { similar.contains($0.videoId ?? "") }
            let text = describe(songs, result, similar: similar.count)
            if again.isEmpty { say(text) } else { say(text, button: "Download anyway") { self.download(again, into: target, force: true) } }
        }
    }

    private func describe(_ songs: [OnlineTrack], _ result: Store.Queued, similar: Int) -> String {
        let same = result.duplicates.count - similar
        var parts: [String] = []
        if result.queued > 0 {
            let known = Set(result.duplicates.map(\.videoId))
            let single = result.queued == 1 ? songs.first { !known.contains($0.videoId ?? "") }?.title : nil
            parts.append("Downloading \(single ?? result.queued.songs())")
        } else if result.duplicates.isEmpty {
            return "There is nothing to download here"
        }
        if same > 0 { parts.append(same == 1 && songs.count == 1 ? "Already in your library or downloads" : "\(same.songs()) already in your library or downloads") }
        if similar > 0 { parts.append(similar == 1 && songs.count == 1 ? "You seem to have this song already" : "\(similar.songs()) like ones you already have") }
        return parts.joined(separator: ". ")
    }

    /// Into a playlist: songs of the library at once, the others as soon as they are downloaded.
    func add(_ tracks: [Track], to playlist: Playlist) {
        let own = tracks.filter { !$0.online }.map(\.id), songs = tracks.filter(\.online).compactMap { store.song($0.id) }
        if !own.isEmpty {
            attempt { [self] in
                try await store.add(own, to: playlist)
                if songs.isEmpty { say("Added to \(playlist.name)") }
            }
        }
        if !songs.isEmpty { download(songs, into: .playlist(playlist.id)) }
    }

    func delete(_ tracks: [Track]) {
        question = Question(
            title: tracks.count == 1 ? "Delete “\(tracks[0].title)”?" : "Delete \(tracks.count.songs())?",
            text: "The music is removed from this iPhone.", button: "Delete"
        ) { [self] in attempt { [self] in try await store.delete(tracks.map(\.id)) } }
    }

    func delete(_ playlist: Playlist) {
        question = Question(title: "Delete “\(playlist.name)”?", text: "The songs stay in your library.", button: "Delete") { [self] in
            attempt { [self] in
                try await store.delete(playlist)
                if var path = paths[page], !path.isEmpty { // reading and changing `paths` at the same time ends the app
                    path.removeLast()
                    paths[page] = path
                }
            }
        }
    }
}
