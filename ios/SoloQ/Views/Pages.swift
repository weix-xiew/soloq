import SwiftUI

struct HomeView: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @Binding var page: RootView.Page

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                SyncBanner()
                if store.tracks.isEmpty {
                    ContentUnavailableView(
                        "No music yet", systemImage: "music.note.house",
                        description: Text("Songs appear here as soon as they are copied from your computer.")
                    )
                    .padding(.top, 60)
                } else {
                    shortcuts
                    shelf("Recently played", store.recentlyPlayed)
                    shelf("Recently added", store.recentlyAdded)
                    shelf("Most played", store.mostPlayed)
                }
            }
            .padding(.vertical, 8)
        }
        .backdrop(player.current?.color)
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
            NavigationLink(value: LikedSongs()) { shortcut("Liked songs") { LikedCover(side: 54, radius: 0) } }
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
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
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
                                VStack(alignment: .leading, spacing: 3) {
                                    CoverView(id: track.cover, color: track.color, side: 142, radius: 12).padding(.bottom, 4)
                                    Text(track.title).font(.subheadline.weight(.medium)).lineLimit(1)
                                    Text(track.artist).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                                }
                                .frame(width: 142, alignment: .leading)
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
                    Text("\(done) of \(total)").font(.subheadline.monospacedDigit()).foregroundStyle(.secondary)
                    Button("Stop") { sync.cancel() }.font(.subheadline.bold())
                }
                ProgressView(value: Double(done), total: Double(max(1, total)))
                Text(hint).font(.caption).foregroundStyle(.secondary)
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

    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @State private var part = Part.playlists

    var body: some View {
        List {
            Picker("Show", selection: $part) { ForEach(Part.allCases, id: \.self) { Text($0.rawValue) } }
                .pickerStyle(.segmented)
                .listRowBackground(Color.clear).listRowSeparator(.hidden)
                .listRowInsets(.init(top: 4, leading: 18, bottom: 10, trailing: 18))
            switch part {
            case .playlists:
                link(LikedSongs(), "Liked songs", store.liked.count.songs()) { LikedCover(side: 56, radius: 8) }
                ForEach(store.playlists) { playlist in
                    link(playlist, playlist.name, store.tracks(of: playlist).count.songs()) { PlaylistCover(playlist: playlist, side: 56, radius: 8) }
                }
            case .songs:
                if !store.tracks.isEmpty {
                    PlayButtons(tracks: store.tracks, context: "All songs")
                        .listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(.init(top: 0, leading: 18, bottom: 10, trailing: 18))
                }
                ForEach(store.tracks) { track in TrackRow(track: track) { player.play(store.tracks, start: track, from: "All songs") } }
                if store.tracks.isEmpty { empty("No songs yet", "music.note") }
            case .albums:
                ForEach(store.albums) { album in
                    link(album, album.title, album.artist) { CoverView(id: album.cover, color: album.color, side: 56, radius: 8, icon: "opticaldisc") }
                }
                if store.albums.isEmpty { empty("No albums with two or more songs", "opticaldisc") }
            case .artists:
                ForEach(store.artists) { artist in
                    link(artist, artist.name, store.tracks(of: artist).count.songs()) {
                        CoverView(id: store.cover(of: artist), side: 56, radius: 28, icon: "person.fill")
                    }
                }
                if store.artists.isEmpty { empty("No artists yet", "person") }
            }
        }
        .listStyle(.plain)
        .backdrop()
        .navigationTitle("Library")
    }

    private func link(_ value: some Hashable, _ title: String, _ detail: String, @ViewBuilder cover: () -> some View) -> some View {
        NavigationLink(value: value) {
            HStack(spacing: 14) {
                cover()
                VStack(alignment: .leading, spacing: 2) {
                    Text(title).font(.body.weight(.medium)).lineLimit(1)
                    Text(detail).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
                }
            }
        }
        .listRowBackground(Color.clear).listRowSeparator(.hidden)
        .listRowInsets(.init(top: 5, leading: 18, bottom: 5, trailing: 18))
    }

    private func empty(_ text: String, _ icon: String) -> some View {
        ContentUnavailableView(text, systemImage: icon).listRowBackground(Color.clear).listRowSeparator(.hidden)
    }
}

/// A big cover, the name, two buttons and the songs. Playlists, albums and liked songs all look like this.
struct CollectionPage<Cover: View>: View {
    @Environment(Player.self) private var player
    let title: String
    var subtitle: String?
    let tracks: [Track]
    var color: String?
    var numbered = false
    var hint = "Add songs in SoloQ on your computer, then copy again."
    @ViewBuilder let cover: Cover

    var body: some View {
        List {
            VStack(spacing: 14) {
                cover.frame(width: 220, height: 220).shadow(color: .black.opacity(0.35), radius: 24, y: 12)
                VStack(spacing: 4) {
                    Text(title).font(.title.bold()).multilineTextAlignment(.center)
                    if let subtitle { Text(subtitle).font(.headline).foregroundStyle(.secondary) }
                    Text(summary(tracks)).font(.subheadline).foregroundStyle(.secondary)
                }
                PlayButtons(tracks: tracks, context: title)
            }
            .frame(maxWidth: .infinity)
            .listRowBackground(Color.clear).listRowSeparator(.hidden)
            .listRowInsets(.init(top: 6, leading: 18, bottom: 14, trailing: 18))
            ForEach(Array(tracks.enumerated()), id: \.element.id) { at, track in
                TrackRow(track: track, number: numbered ? track.trackNo ?? at + 1 : nil) { player.play(tracks, start: track, from: title) }
            }
            if tracks.isEmpty {
                ContentUnavailableView("Nothing here yet", systemImage: "music.note", description: Text(hint))
                    .listRowBackground(Color.clear).listRowSeparator(.hidden)
            }
        }
        .listStyle(.plain)
        .backdrop(color)
        .navigationBarTitleDisplayMode(.inline)
    }
}

struct PlaylistView: View {
    @Environment(Store.self) private var store
    let id: Int

    var body: some View {
        if let playlist = store.playlist(id) {
            let tracks = store.tracks(of: playlist)
            CollectionPage(title: playlist.name, tracks: tracks, color: playlist.color ?? tracks.first?.color) {
                PlaylistCover(playlist: playlist, side: 220, radius: 16)
            }
        } else {
            ContentUnavailableView("This playlist was deleted on your computer", systemImage: "music.note.list").backdrop()
        }
    }
}

struct AlbumView: View {
    @Environment(Store.self) private var store
    let album: Album

    var body: some View {
        CollectionPage(
            title: album.title, subtitle: [album.artist, album.year.map(String.init)].compactMap { $0 }.joined(separator: " · "),
            tracks: store.tracks(of: album), color: album.color, numbered: true
        ) { CoverView(id: album.cover, color: album.color, side: 220, radius: 16, icon: "opticaldisc") }
    }
}

struct ArtistView: View {
    @Environment(Store.self) private var store
    let artist: Artist

    var body: some View {
        let tracks = store.tracks(of: artist)
        CollectionPage(title: artist.name, tracks: tracks, color: tracks.first?.color) {
            CoverView(id: store.cover(of: artist), side: 220, radius: 110, icon: "person.fill")
        }
    }
}

struct LikedView: View {
    @Environment(Store.self) private var store
    @Environment(Prefs.self) private var prefs

    var body: some View {
        CollectionPage(title: "Liked songs", tracks: store.liked, color: prefs.theme.accent, hint: "Tap the heart while a song plays.") {
            LikedCover(side: 220, radius: 16)
        }
    }
}

struct SearchView: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @State private var text = ""

    var body: some View {
        let found = store.search(text)
        List {
            ForEach(found) { track in TrackRow(track: track) { player.play(found, start: track, from: "Search") } }
        }
        .listStyle(.plain)
        .overlay {
            if text.trimmingCharacters(in: .whitespaces).isEmpty {
                ContentUnavailableView("Find a song", systemImage: "magnifyingglass", description: Text("Search the music on this iPhone by title, artist or album."))
            } else if found.isEmpty {
                ContentUnavailableView.search(text: text)
            }
        }
        .backdrop()
        .navigationTitle("Search")
        .searchable(text: $text, prompt: "Songs, artists, albums")
        .autocorrectionDisabled()
    }
}
