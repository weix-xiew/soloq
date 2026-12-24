import SwiftUI

/// One field for everything: the songs on this iPhone, YouTube Music, pasted links and playlists from friends.
struct SearchView: View {
    enum Kind: String, CaseIterable {
        case all = "All", songs = "Songs", artists = "Artists", albums = "Albums", playlists = "Playlists"
    }

    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @State private var text = ""
    @State private var kind = Kind.all
    @State private var found: Found?
    @State private var songs: [Int] = []
    @State private var link: Ui.Online?
    @State private var suggestions: [String] = []
    @State private var looking = false
    @State private var problem: String?
    @AppStorage("searches") private var searches = ""

    private struct Question: Equatable {
        let text: String
        let kind: Kind
    }

    private var asked: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        List {
            if asked.isEmpty { start } else { results }
        }
        .listStyle(.plain)
        .backdrop()
        .navigationTitle("Search")
        .searchable(text: $text, placement: .navigationBarDrawer(displayMode: .always), prompt: "Songs, artists, albums or a link")
        .autocorrectionDisabled()
        .textInputAutocapitalization(.never)
        .onSubmit(of: .search) { remember() }
        .task(id: Question(text: asked, kind: kind)) { await look() }
    }

    // MARK: - Before anything is typed

    @ViewBuilder
    private var start: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Paste a link").font(.headline)
            Text("A song, album or playlist from YouTube or YouTube Music, or a playlist a friend shared from SoloQ.").font(.subheadline).quiet()
            PasteButton(payloadType: String.self) { texts in
                Task { @MainActor in text = texts.first ?? "" }
            }
            .buttonBorderShape(.capsule).labelStyle(.titleAndIcon)
        }
        .padding(18).frame(maxWidth: .infinity, alignment: .leading)
        .background(prefs.theme.textColor.opacity(0.07), in: .rect(cornerRadius: 18 * prefs.corners, style: .continuous))
        .plainRow()
        if !recent.isEmpty {
            HStack {
                Text("Recent searches").font(.title3.bold())
                Spacer()
                Button("Clear") { searches = "" }.buttonStyle(.plain).foregroundStyle(.tint).font(.subheadline)
            }
            .plainRow(top: 16)
            ForEach(recent, id: \.self) { search in
                Button { text = search } label: { Label(search, systemImage: "clock.arrow.circlepath").frame(maxWidth: .infinity, alignment: .leading) }
                    .buttonStyle(.plain).plainRow(top: 8)
            }
        }
    }

    private var recent: [String] { searches.split(separator: "\n").map(String.init) }

    private func remember() {
        guard !asked.isEmpty, !isYouTubeLink(asked), ShareCode(in: asked) == nil else { return }
        searches = ([asked] + recent.filter { $0 != asked }).prefix(8).joined(separator: "\n")
    }

    // MARK: - Results

    private func look() async {
        (problem, link) = (nil, nil)
        guard !asked.isEmpty else { (found, songs, suggestions) = (nil, [], []); return }
        let question = asked
        if let code = ShareCode(in: question) {
            (found, songs) = (nil, [])
            if code.ids.isEmpty { problem = "This code isn't complete. Copy the whole code and try again." } else { link = .shared(question) }
            return
        }
        try? await Task.sleep(for: .milliseconds(350)) // until the typing pauses
        guard !Task.isCancelled else { return }
        looking = true
        defer { if question == asked { looking = false } }
        do {
            if isYouTubeLink(question) {
                try await open(question)
                return
            }
            async let ideas: [String] = Engine.get("/api/yt/suggest", ["q": question])
            let answer: Found = try await Engine.get("/api/yt/search", ["q": question, "type": kind.rawValue.lowercased()])
            guard !Task.isCancelled else { return }
            (found, songs) = (answer, store.adopt(answer.songs))
            suggestions = (try? await ideas)?.filter { $0 != question.lowercased() } ?? []
        } catch {
            if !Task.isCancelled { (found, songs, problem) = (nil, [], error.localizedDescription) }
        }
    }

    private func open(_ address: String) async throws {
        struct Answer: Decodable {
            let kind: String
            let id: String?
            let track: OnlineTrack?
            let playlistId: String?
        }
        let answer: Answer = try await Engine.get("/api/yt/resolve", ["url": address])
        guard !Task.isCancelled else { return }
        found = nil
        songs = answer.track.map { store.adopt([$0]) } ?? []
        switch (answer.kind, answer.id ?? answer.playlistId) {
        case ("artist", let id?): link = .artist(id)
        case ("album", let id?): link = .album(id)
        case (_, let id?): link = .playlist(id)
        default: link = nil
        }
    }

    @ViewBuilder
    private var results: some View {
        let own = store.search(asked)
        if link == nil, !isYouTubeLink(asked) {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(Kind.allCases, id: \.self) { chip($0.rawValue, chosen: kind == $0, $0) }
                }
                .padding(.horizontal, 18)
            }
            .listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(.init(top: 4, leading: 0, bottom: 8, trailing: 0))
        }
        if let link { linkRow(link) }
        if kind == .all || kind == .songs, !own.isEmpty {
            title("On this iPhone")
            ForEach(own.prefix(kind == .all ? 4 : 50)) { track in TrackRow(track: track) { remember(); player.play(own, start: track, from: "Search") } }
        }
        let tracks = store.tracks(songs)
        if !tracks.isEmpty {
            if found != nil { title("Songs") }
            ForEach(tracks.prefix(kind == .all && found != nil ? 6 : 100)) { track in
                TrackRow(track: track) { remember(); player.play(found == nil ? [track] : tracks, start: track, from: "Search") }
            }
        }
        if let found {
            if !found.artists.isEmpty { title("Artists"); ArtistRows(artists: found.artists) }
            if !found.albums.isEmpty { title("Albums"); AlbumRows(albums: found.albums) }
            if !found.playlists.isEmpty { title("Playlists"); PlaylistRows(playlists: found.playlists) }
        }
        if !suggestions.isEmpty, found != nil {
            title("Did you mean")
            ForEach(suggestions.prefix(6), id: \.self) { idea in
                Button { text = idea } label: { Label(idea, systemImage: "magnifyingglass").frame(maxWidth: .infinity, alignment: .leading) }
                    .buttonStyle(.plain).plainRow(top: 8)
            }
        }
        if let problem {
            ContentUnavailableView {
                Label("No results from YouTube Music", systemImage: "wifi.exclamationmark")
            } description: {
                Text(problem)
            } actions: {
                Button("Try again") { Task { await look() } }
            }
            .plainRow()
        } else if looking, found == nil {
            ProgressView().frame(maxWidth: .infinity).padding(.vertical, 40).plainRow()
        } else if let found, found.isEmpty, own.isEmpty {
            ContentUnavailableView.search(text: asked).plainRow()
        }
    }

    private func title(_ text: String) -> some View { Text(text).font(.title3.bold()).plainRow(top: 14) }

    private func chip(_ title: String, chosen: Bool, _ kind: Kind) -> some View {
        Button { self.kind = kind } label: {
            Text(title).font(.subheadline.weight(.semibold)).padding(.horizontal, 15).padding(.vertical, 8)
                .foregroundStyle(chosen ? AnyShapeStyle(prefs.theme.light ? Color.white : prefs.theme.backgroundColor) : AnyShapeStyle(.primary))
                .background(chosen ? AnyShapeStyle(.tint) : AnyShapeStyle(prefs.theme.textColor.opacity(0.1)), in: .capsule)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }

    private func linkRow(_ link: Ui.Online) -> some View {
        let title: String, icon: String
        switch link {
        case .artist: (title, icon) = ("Open the artist", "person.fill")
        case .album: (title, icon) = ("Open the album", "opticaldisc")
        case .playlist: (title, icon) = ("Open the playlist", "music.note.list")
        case .shared(let code): (title, icon) = (ShareCode(in: code)?.name ?? "Shared playlist", "gift.fill")
        }
        return PageLink(link, title, link.isShared ? "A playlist shared from SoloQ" : "From YouTube") {
            Image(systemName: icon).font(.title2).foregroundStyle(.tint).frame(width: 56, height: 56)
                .background(.tint.opacity(0.16), in: .rect(cornerRadius: 8, style: .continuous))
        }
    }
}

private extension Ui.Online {
    var isShared: Bool { if case .shared = self { true } else { false } }
}

extension View {
    /// A row without the looks of a list.
    func plainRow(top: CGFloat = 6) -> some View {
        listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(.init(top: top, leading: 18, bottom: 6, trailing: 18))
    }
}

struct ArtistRows: View {
    let artists: [OnlineArtist]

    var body: some View {
        ForEach(artists.filter { $0.id != nil }, id: \.self) { artist in
            PageLink(Ui.Online.artist(artist.id!), artist.name, artist.subtitle ?? "Artist") { CoverView(id: artist.thumb, side: 56, radius: 28, icon: "person.fill") }
        }
    }
}

struct AlbumRows: View {
    let albums: [OnlineAlbum]

    var body: some View {
        ForEach(albums.filter { $0.id != nil }, id: \.self) { album in
            PageLink(Ui.Online.album(album.id!), album.title, album.detail) { CoverView(id: album.thumb, side: 56, radius: 8, icon: "opticaldisc") }
        }
    }
}

struct PlaylistRows: View {
    let playlists: [OnlinePlaylist]

    var body: some View {
        ForEach(playlists.filter { $0.id != nil }, id: \.self) { playlist in
            PageLink(Ui.Online.playlist(playlist.id!), playlist.title, [playlist.author, playlist.count.map { $0.songs() }].compactMap { $0 }.joined(separator: " · ")) {
                CoverView(id: playlist.thumb, side: 56, radius: 8, icon: "music.note.list")
            }
        }
    }
}

extension OnlineAlbum {
    var detail: String { [type, artists.map(\.name).joined(separator: ", "), year.map(String.init)].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ") }
}

/// Shows a page once it has arrived, and why it didn't.
struct Loading<Value, Content: View>: View {
    @State private var value: Value?
    @State private var problem: String?
    let load: () async throws -> Value
    @ViewBuilder let content: (Value) -> Content

    var body: some View {
        if let value {
            content(value)
        } else {
            Group {
                if let problem {
                    ContentUnavailableView {
                        Label("This page didn't load", systemImage: "wifi.exclamationmark")
                    } description: {
                        Text(problem)
                    } actions: {
                        Button("Try again") { self.problem = nil }
                    }
                } else {
                    ProgressView().controlSize(.large).task {
                        do { value = try await load() } catch { if !Task.isCancelled { problem = error.localizedDescription } }
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .backdrop()
            .navigationBarTitleDisplayMode(.inline)
        }
    }
}

/// An album or playlist of YouTube, or a playlist from a friend.
struct OnlineListView: View {
    @Environment(Store.self) private var store
    @Environment(Ui.self) private var ui
    let page: Ui.Online

    var body: some View {
        Loading(load: load) { page in
            let list = page.list, tracks = store.tracks(page.ids), missing = tracks.filter { $0.online && store.playable($0.id) }
            CollectionPage(
                title: list.title, subtitle: subtitle(list), tracks: tracks, numbered: isAlbum, hint: "There are no songs here that can be played."
            ) {
                CoverView(id: list.thumb, side: 220, radius: 16, icon: isAlbum ? "opticaldisc" : "music.note.list")
            } extra: {
                HStack(spacing: 12) {
                    Button { keep(list, tracks) } label: {
                        Label(missing.isEmpty ? (isAlbum ? "In your library" : "Add as a playlist") : "Download \(missing.count == tracks.count ? "all" : missing.count.songs())", systemImage: missing.isEmpty && isAlbum ? "checkmark" : "arrow.down")
                            .font(.headline).frame(maxWidth: .infinity).padding(.vertical, 13)
                    }
                    .buttonStyle(PillStyle(filled: false)).disabled(tracks.isEmpty || (missing.isEmpty && isAlbum)).accessibilityIdentifier("download-all")
                    if isAlbum {
                        Button { ui.sheet = .add(tracks) } label: { Image(systemName: "text.badge.plus").font(.headline).padding(.vertical, 13).padding(.horizontal, 18) }
                            .buttonStyle(PillStyle(filled: false)).accessibilityLabel("Add to playlist")
                    }
                }
            } more: {
                EmptyView()
            }
        }
        .id(page)
    }

    private var isAlbum: Bool { if case .album = page { true } else { false } }

    private func subtitle(_ list: OnlineList) -> String {
        let by = list.artists.map { $0.map(\.name).joined(separator: ", ") } ?? list.author
        return [by, list.year.map(String.init)].compactMap { $0 }.joined(separator: " · ")
    }

    private func load() async throws -> (list: OnlineList, ids: [Int]) {
        let list = try await fetch()
        return (list, store.adopt(list.tracks))
    }

    private func fetch() async throws -> OnlineList {
        switch page {
        case .album(let id): return try await Engine.get("/api/yt/album/\(id)")
        case .playlist(let id), .artist(let id): return try await Engine.get("/api/yt/playlist/\(id)")
        case .shared(let text):
            guard let code = ShareCode(in: text), !code.ids.isEmpty else { throw Engine.Problem(error: "invalid", message: "This code isn't complete.") }
            let tracks: [OnlineTrack] = try await Engine.ask("POST", "/api/yt/songs", json: ["ids": code.ids])
            return OnlineList(title: code.name, author: "Shared playlist", thumb: tracks.first { $0.thumb != nil }?.thumb, tracks: tracks)
        }
    }

    /// An album goes to the library; a playlist also becomes a playlist here, with its songs in the same order.
    private func keep(_ list: OnlineList, _ tracks: [Track]) {
        let songs = isAlbum ? tracks.filter(\.online).compactMap { store.song($0.id) } : list.tracks.filter { $0.available && $0.videoId != nil }
        switch page {
        case .playlist(let id): ui.download(songs, into: .new(name: list.title, source: id))
        case .shared: ui.download(songs, into: .new(name: list.title, source: nil))
        default: ui.download(songs)
        }
    }
}

struct OnlineArtistView: View {
    @Environment(Store.self) private var store
    let id: String

    var body: some View {
        Loading(load: load) { loaded in
            let page = loaded.page
            CollectionPage(title: page.name, subtitle: page.subtitle, tracks: store.tracks(loaded.ids), hint: "YouTube Music lists no songs here.") {
                CoverView(id: page.thumb, side: 220, radius: 110, icon: "person.fill")
            } extra: {
                EmptyView()
            } more: {
                if !page.albums.isEmpty {
                    Text("Albums").font(.title3.bold()).plainRow(top: 18)
                    AlbumRows(albums: page.albums)
                }
                if !page.singles.isEmpty {
                    Text("Singles and EPs").font(.title3.bold()).plainRow(top: 18)
                    AlbumRows(albums: page.singles)
                }
            }
        }
        .id(id)
    }

    private func load() async throws -> (page: ArtistPage, ids: [Int]) {
        let page: ArtistPage = try await Engine.get("/api/yt/artist/\(id)")
        return (page, store.adopt(page.songs))
    }
}
