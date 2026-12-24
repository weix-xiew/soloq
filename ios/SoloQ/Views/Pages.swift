import SwiftUI

struct HomeView: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @Environment(Ui.self) private var ui

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                SyncBanner()
                DownloadsBanner()
                if let failure = store.failure {
                    ContentUnavailableView("SoloQ couldn't start", systemImage: "exclamationmark.triangle", description: Text(failure))
                } else if store.tracks.isEmpty {
                    if store.ready { Welcome() } else { ProgressView().frame(maxWidth: .infinity).padding(.top, 120) }
                } else {
                    if prefs.shows(.shortcuts) { shortcuts }
                    if prefs.shows(.played) { shelf("Recently played", store.recentlyPlayed) }
                }
                if prefs.shows(.recommended) { shelf("Recommended for you", store.tracks(store.recommended)) }
                if prefs.shows(.added) { shelf("Recently added", store.recentlyAdded) }
                if prefs.shows(.most) { shelf("Most played", store.mostPlayed) }
            }
            .padding(.vertical, 8)
        }
        .refreshable { try? await store.loadRecommendations() }
        .backdrop(player.current?.color ?? prefs.theme.accent)
        .navigationTitle(greeting)
    }

    private var greeting: String {
        switch Calendar.current.component(.hour, from: .now) {
        case 5..<12: "Good morning"
        case 12..<18: "Good afternoon"
        default: "Good evening"
        }
    }

    private var shortcuts: some View {
        LazyVGrid(columns: [GridItem(.flexible(), spacing: 10), GridItem(.flexible())], spacing: 10) {
            NavigationLink(value: Ui.Place.liked) { shortcut("Liked songs") { LikedCover(side: 54, radius: 0) } }
            ForEach(store.playlists.prefix(7)) { playlist in
                NavigationLink(value: playlist) { shortcut(playlist.name) { PlaylistCover(playlist: playlist, side: 54, radius: 0) } }
            }
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 18)
    }

    private func shortcut(_ name: String, @ViewBuilder cover: () -> some View) -> some View {
        HStack(spacing: 10) {
            cover()
            Text(name).font(.subheadline.weight(.semibold)).lineLimit(2).multilineTextAlignment(.leading)
            Spacer(minLength: 0)
        }
        .frame(height: 54)
        .background(prefs.theme.textColor.opacity(0.08))
        .clipShape(RoundedRectangle(cornerRadius: 10 * prefs.corners, style: .continuous))
    }

    @ViewBuilder
    private func shelf(_ title: String, _ tracks: [Track]) -> some View {
        if !tracks.isEmpty {
            VStack(alignment: .leading, spacing: 12) {
                Text(title).font(.title2.bold()).padding(.horizontal, 18)
                ScrollView(.horizontal, showsIndicators: false) {
                    LazyHStack(alignment: .top, spacing: 14) {
                        ForEach(tracks) { track in
                            Button { player.play(tracks, start: track, from: title) } label: {
                                Tile(cover: track.cover, color: track.color, title: track.title, detail: track.artist)
                            }
                            .buttonStyle(.plain)
                            .contextMenu { TrackMenu(track: track) }
                        }
                    }
                    .padding(.horizontal, 18)
                }
            }
        }
    }
}

/// A cover with two lines below it, for rows that scroll sideways.
struct Tile: View {
    let cover: String?
    var color: String?
    let title: String
    let detail: String
    var round = false
    var icon = "music.note"

    var body: some View {
        VStack(alignment: round ? .center : .leading, spacing: 3) {
            CoverView(id: cover, color: color, side: 142, radius: round ? 71 : 12, icon: icon).padding(.bottom, 4)
            Text(title).font(.subheadline.weight(.medium)).lineLimit(1)
            Text(detail).font(.caption).quiet().lineLimit(1)
        }
        .frame(width: 142, alignment: round ? .center : .leading)
    }
}

/// The first page of a new app.
struct Welcome: View {
    @Environment(Ui.self) private var ui

    var body: some View {
        VStack(spacing: 22) {
            Mark().frame(width: 96, height: 96)
            VStack(spacing: 8) {
                Text("Your music, on your iPhone").font(.title2.bold())
                Text("Search YouTube Music, play right away, and download what you want to keep.").quiet()
            }
            .multilineTextAlignment(.center)
            VStack(spacing: 12) {
                Button { ui.page = .search } label: { Label("Find music", systemImage: "magnifyingglass").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 14) }
                    .buttonStyle(PillStyle()).accessibilityIdentifier("find-music")
                Button { ui.go(Ui.Place.computer) } label: { Label("Copy from my computer", systemImage: "desktopcomputer").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 14) }
                    .buttonStyle(PillStyle(filled: false)).accessibilityIdentifier("from-computer")
            }
        }
        .padding(.horizontal, 28).padding(.top, 40)
    }
}

/// What copying is doing right now. Not there when there is nothing to say.
struct SyncBanner: View {
    @Environment(Sync.self) private var sync
    @Environment(Prefs.self) private var prefs

    var body: some View {
        Group {
            switch sync.stage {
            case .idle: EmptyView()
            case .connecting: card { ProgressView(); Text("Looking for your computer…").font(.subheadline) }
            case .songs(let done, let total): copying("Copying songs", "Keep SoloQ open until it's done.", done, total)
            case .lyrics(_, 0): card { ProgressView(); Text("Copying lyrics…").font(.subheadline) }
            case .lyrics(let done, let total): copying("Copying lyrics", "Your music is ready to play.", done, total)
            case .failed(let message):
                card {
                    Image(systemName: "wifi.exclamationmark").foregroundStyle(.tint)
                    Text(message).font(.subheadline).fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                    Button("Retry") { sync.start() }.font(.subheadline.bold())
                }
            case .done(let added, let missing):
                card {
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(.tint)
                    Text(finished(added, missing)).font(.subheadline).accessibilityIdentifier("sync-done")
                    Spacer(minLength: 0)
                    Button { sync.cancel() } label: { Image(systemName: "xmark").font(.footnote.bold()) }.accessibilityLabel("Close")
                }
            }
        }
        .animation(.smooth, value: sync.stage)
    }

    private func finished(_ added: Int, _ missing: Int) -> String {
        let news = added == 0 ? "Everything is up to date." : "\(added.songs()) copied."
        return missing == 0 ? news : news + " \(missing.songs()) couldn't be copied because the file is missing on the computer."
    }

    private func copying(_ title: String, _ hint: String, _ done: Int, _ total: Int) -> some View {
        card {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(title).font(.subheadline.weight(.semibold))
                    Spacer()
                    Text("\(done) of \(total)").font(.subheadline.monospacedDigit()).quiet()
                    Button("Stop") { sync.cancel() }.font(.subheadline.bold())
                }
                ProgressView(value: Double(done), total: Double(max(1, total)))
                Text(hint).font(.caption).quiet()
            }
        }
    }

    private func card(@ViewBuilder content: () -> some View) -> some View {
        HStack(spacing: 12) { content() }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(14)
            .background(prefs.theme.textColor.opacity(0.08), in: .rect(cornerRadius: 14, style: .continuous))
            .padding(.horizontal, 18)
    }
}

struct LibraryView: View {
    enum Part: String, CaseIterable { case playlists = "Playlists", songs = "Songs", albums = "Albums", artists = "Artists" }
    enum Order: String, CaseIterable { case title = "Title", artist = "Artist", added = "Recently added", plays = "Most played" }

    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Ui.self) private var ui
    @State private var part = Part.playlists
    @AppStorage("songOrder") private var order = Order.title

    var body: some View {
        List {
            Picker("Show", selection: $part) { ForEach(Part.allCases, id: \.self) { Text($0.rawValue) } }
                .pickerStyle(.segmented)
                .listRowBackground(Color.clear).listRowSeparator(.hidden)
                .listRowInsets(.init(top: 4, leading: 18, bottom: 10, trailing: 18))
            switch part {
            case .playlists: playlists
            case .songs: songs
            case .albums:
                ForEach(store.albums) { albumLink($0) }
                if !store.singles.isEmpty {
                    Section { ForEach(store.singles) { albumLink($0) } } header: { Text("Singles").font(.headline).quiet() }
                }
                if store.albums.isEmpty, store.singles.isEmpty { empty("No albums yet", "opticaldisc") }
            case .artists:
                ForEach(store.artists) { artist in
                    PageLink(artist, artist.name, store.tracks(of: artist).count.songs()) {
                        CoverView(id: store.cover(of: artist), side: 56, radius: 28, icon: "person.fill")
                    }
                }
                if store.artists.isEmpty { empty("No artists yet", "person") }
            }
        }
        .listStyle(.plain)
        .backdrop()
        .navigationTitle("Library")
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { ui.sheet = .newPlaylist([]) } label: { Image(systemName: "plus") }
                    .accessibilityLabel("New playlist").accessibilityIdentifier("new-playlist")
            }
        }
    }

    @ViewBuilder
    private var playlists: some View {
        PageLink(Ui.Place.liked, "Liked songs", store.liked.count.songs()) { LikedCover(side: 56, radius: 8) }
        PageLink(Ui.Place.downloads, "Downloads", store.activeJobs.isEmpty ? "Songs on their way to this iPhone" : "\(store.activeJobs.count.songs()) to go") {
            Image(systemName: "arrow.down.circle.fill").font(.system(size: 26)).foregroundStyle(.tint)
                .frame(width: 56, height: 56).background(.tint.opacity(0.16), in: .rect(cornerRadius: 8, style: .continuous))
        }
        ForEach(store.playlists) { playlist in
            PageLink(playlist, playlist.name, store.tracks(of: playlist).count.songs()) { PlaylistCover(playlist: playlist, side: 56, radius: 8) }
                .contextMenu { PlaylistMenu(playlist: playlist) }
        }
        .onMove { from, to in
            var ids = store.playlists.map(\.id)
            ids.move(fromOffsets: from, toOffset: to)
            ui.attempt { try await store.arrangePlaylists(ids) }
        }
        if store.playlists.isEmpty {
            Button { ui.sheet = .newPlaylist([]) } label: { Label("Create a playlist", systemImage: "plus").padding(.vertical, 8) }
                .foregroundStyle(.tint).listRowBackground(Color.clear).listRowSeparator(.hidden)
        }
    }

    private var ordered: [Track] {
        switch order {
        case .title: store.tracks
        case .artist: store.tracks.sorted { $0.artist.localizedStandardCompare($1.artist) == .orderedAscending }
        case .added: store.tracks.sorted { $0.added > $1.added }
        case .plays: store.tracks.sorted { $0.plays > $1.plays }
        }
    }

    @ViewBuilder
    private var songs: some View {
        let tracks = ordered
        if tracks.isEmpty {
            empty("No songs yet", "music.note")
        } else {
            VStack(spacing: 12) {
                PlayButtons(tracks: tracks, context: "All songs")
                HStack {
                    Text(summary(tracks)).font(.subheadline).quiet()
                    Spacer()
                    Menu { Picker("Order", selection: $order) { ForEach(Order.allCases, id: \.self) { Text($0.rawValue) } } } label: {
                        Label(order.rawValue, systemImage: "arrow.up.arrow.down").font(.subheadline)
                    }
                }
            }
            .listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(.init(top: 0, leading: 18, bottom: 10, trailing: 18))
            ForEach(tracks) { track in TrackRow(track: track) { player.play(tracks, start: track, from: "All songs") } }
        }
    }

    private func albumLink(_ album: Album) -> some View {
        PageLink(album, album.title, album.artist) { CoverView(id: album.cover, color: album.color, side: 56, radius: 8, icon: "opticaldisc") }
    }

    private func empty(_ text: String, _ icon: String) -> some View {
        ContentUnavailableView(text, systemImage: icon).listRowBackground(Color.clear).listRowSeparator(.hidden)
    }
}

/// A row that opens a page.
struct PageLink<Value: Hashable, Cover: View>: View {
    let value: Value
    let title: String
    let detail: String
    let cover: Cover

    init(_ value: Value, _ title: String, _ detail: String, @ViewBuilder cover: () -> Cover) {
        (self.value, self.title, self.detail, self.cover) = (value, title, detail, cover())
    }

    var body: some View {
        NavigationLink(value: value) {
            HStack(spacing: 14) {
                cover
                VStack(alignment: .leading, spacing: 2) {
                    Text(title).font(.body.weight(.medium)).lineLimit(1)
                    Text(detail).font(.subheadline).quiet().lineLimit(1)
                }
            }
        }
        .listRowBackground(Color.clear).listRowSeparator(.hidden)
        .listRowInsets(.init(top: 5, leading: 18, bottom: 5, trailing: 18))
    }
}

/// A big cover, the name, buttons and the songs. Playlists, albums, artists and liked songs all look like this.
struct CollectionPage<Cover: View, Extra: View, More: View>: View {
    @Environment(Player.self) private var player
    let title: String
    var subtitle: String?
    let tracks: [Track]
    var color: String?
    var numbered = false
    var hint = "Find songs in Search and add them here."
    var remove: ((Track) -> Void)?
    @ViewBuilder let cover: Cover
    /// Below the play buttons.
    @ViewBuilder let extra: Extra
    /// Rows after the songs.
    @ViewBuilder let more: More

    var body: some View {
        List {
            VStack(spacing: 14) {
                cover.frame(width: 220, height: 220).shadow(color: .black.opacity(0.35), radius: 24, y: 12)
                VStack(spacing: 4) {
                    Text(title).font(.title.bold()).multilineTextAlignment(.center)
                    if let subtitle, !subtitle.isEmpty { Text(subtitle).font(.headline).quiet().multilineTextAlignment(.center) }
                    Text(summary(tracks)).font(.subheadline).quiet()
                }
                PlayButtons(tracks: tracks, context: title)
                extra
            }
            .frame(maxWidth: .infinity)
            .listRowBackground(Color.clear).listRowSeparator(.hidden)
            .listRowInsets(.init(top: 6, leading: 18, bottom: 14, trailing: 18))
            ForEach(Array(tracks.enumerated()), id: \.element.id) { at, track in
                TrackRow(track: track, number: numbered ? track.trackNo ?? at + 1 : nil, remove: remove.map { remove in { remove(track) } }) {
                    player.play(tracks, start: track, from: title)
                }
            }
            if tracks.isEmpty {
                ContentUnavailableView("Nothing here yet", systemImage: "music.note", description: Text(hint))
                    .listRowBackground(Color.clear).listRowSeparator(.hidden)
            }
            more
        }
        .listStyle(.plain)
        .backdrop(color)
        .navigationBarTitleDisplayMode(.inline)
    }
}

/// What can be done with a whole playlist.
struct PlaylistMenu: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Ui.self) private var ui
    let playlist: Playlist

    var body: some View {
        let tracks = store.tracks(of: playlist)
        Button { ui.sheet = .arrange(playlist) } label: { Label("Edit playlist", systemImage: "pencil") }
        if !tracks.isEmpty {
            Button { player.add(tracks) } label: { Label("Add to queue", systemImage: "text.append") }
            Button { ui.sheet = .add(tracks) } label: { Label("Add to another playlist", systemImage: "text.badge.plus") }
            let code = ShareCode(name: playlist.name, ids: tracks.map(\.videoId))
            ShareLink(item: code.text) { Label("Share with SoloQ", systemImage: "square.and.arrow.up") }
            ShareLink(item: code.link) { Label(tracks.count > 50 ? "Share the first 50 on YouTube" : "Share as a YouTube link", systemImage: "link") }
        }
        Divider()
        Button(role: .destructive) { ui.delete(playlist) } label: { Label("Delete playlist", systemImage: "trash") }
    }
}

struct PlaylistView: View {
    @Environment(Store.self) private var store
    @Environment(Ui.self) private var ui
    @State private var suggested: [Int] = []
    @State private var looking = false
    let id: Int

    var body: some View {
        if let playlist = store.playlist(id) {
            let tracks = store.tracks(of: playlist)
            CollectionPage(
                title: playlist.name, tracks: tracks, color: playlist.color ?? tracks.first?.color,
                remove: { track in ui.attempt { try await store.remove([track.id], from: playlist) } }
            ) {
                PlaylistCover(playlist: playlist, side: 220, radius: 16)
            } extra: {
                EmptyView()
            } more: {
                suggestions(playlist, tracks)
            }
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Menu { PlaylistMenu(playlist: playlist) } label: { Image(systemName: "ellipsis.circle") }
                        .accessibilityLabel("Playlist options").accessibilityIdentifier("playlist-options")
                }
            }
            .task(id: tracks.isEmpty) { if !tracks.isEmpty { await suggest(playlist) } }
        } else {
            ContentUnavailableView("This playlist was deleted", systemImage: "music.note.list").backdrop()
        }
    }

    private func suggest(_ playlist: Playlist, more: Bool = false) async {
        looking = true
        if let found = try? await store.suggestions(for: playlist, more: more) { suggested = found }
        looking = false
    }

    /// Songs that go with this playlist. They can be played right away and are downloaded into it with one tap.
    @ViewBuilder
    private func suggestions(_ playlist: Playlist, _ tracks: [Track]) -> some View {
        let shown = store.tracks(suggested).filter { !playlist.trackIds.contains($0.id) }
        if !tracks.isEmpty, !shown.isEmpty || looking {
            HStack {
                Text("Goes well with this playlist").font(.title3.bold())
                Spacer()
                if looking { ProgressView() } else {
                    Button("Others") { Task { await suggest(playlist, more: true) } }.font(.subheadline.weight(.semibold)).foregroundStyle(.tint).buttonStyle(.plain)
                }
            }
            .listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(.init(top: 26, leading: 18, bottom: 6, trailing: 18))
            ForEach(shown.prefix(10)) { track in SuggestedRow(track: track, all: shown) { ui.add([track], to: playlist) } }
        }
    }
}

private struct SuggestedRow: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    let track: Track
    let all: [Track]
    let add: () -> Void

    var body: some View {
        HStack(spacing: 12) {
            CoverView(id: track.cover, color: track.color, side: 48, radius: 7)
            VStack(alignment: .leading, spacing: 2) {
                Text(track.title).lineLimit(1)
                Text(track.artist).font(.subheadline).quiet().lineLimit(1)
            }
            Spacer(minLength: 4)
            if store.job(track.videoId) != nil {
                DownloadMark(track: track)
            } else {
                Button(action: add) { Image(systemName: "plus.circle").font(.title3).padding(8) }
                    .buttonStyle(.plain).foregroundStyle(.tint).accessibilityLabel("Add to this playlist")
            }
        }
        .contentShape(Rectangle())
        .onTapGesture { player.play(all, start: track, from: "Recommended") }
        .contextMenu { TrackMenu(track: track) }
        .listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(.init(top: 5, leading: 18, bottom: 5, trailing: 18))
    }
}

struct AlbumView: View {
    @Environment(Store.self) private var store
    let album: Album

    var body: some View {
        CollectionPage(
            title: album.title, subtitle: [album.artist, album.year.map(String.init)].compactMap { $0 }.joined(separator: " · "),
            tracks: store.tracks(of: album), color: album.color, numbered: true
        ) {
            CoverView(id: album.cover, color: album.color, side: 220, radius: 16, icon: "opticaldisc")
        } extra: {
            if let id = album.ytId { WholeLink(title: "Show the whole album", page: .album(id)) }
        } more: {
            EmptyView()
        }
    }
}

struct ArtistView: View {
    @Environment(Store.self) private var store
    let artist: Artist

    var body: some View {
        let tracks = store.tracks(of: artist)
        CollectionPage(title: artist.name, tracks: tracks, color: tracks.first?.color) {
            CoverView(id: store.cover(of: artist), side: 220, radius: 110, icon: "person.fill")
        } extra: {
            if let id = artist.ytId { WholeLink(title: "More from this artist", page: .artist(id)) }
        } more: {
            EmptyView()
        }
    }
}

/// From a page of the library to the same one on YouTube Music.
struct WholeLink: View {
    @Environment(Ui.self) private var ui
    let title: String
    let page: Ui.Online

    var body: some View {
        Button { ui.go(page) } label: { Label(title, systemImage: "globe").font(.subheadline.weight(.semibold)) }
            .buttonStyle(.plain).foregroundStyle(.tint).accessibilityIdentifier("whole")
    }
}

struct LikedView: View {
    @Environment(Store.self) private var store
    @Environment(Prefs.self) private var prefs

    var body: some View {
        CollectionPage(title: "Liked songs", tracks: store.liked, color: prefs.theme.accent, hint: "Tap the heart while a song plays.") {
            LikedCover(side: 220, radius: 16)
        } extra: {
            EmptyView()
        } more: {
            EmptyView()
        }
    }
}
