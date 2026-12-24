import SwiftUI

struct RootView: View {
    enum Page: Hashable { case home, library, search, settings }

    @Environment(Store.self) private var store
    @Environment(Prefs.self) private var prefs
    @Environment(Player.self) private var player
    @State private var page = Page.home
    @State private var open = false

    var body: some View {
        @Bindable var player = player
        let accent = prefs.accent(player.current?.color)
        Group {
            if store.connection == nil {
                ConnectView()
            } else {
                TabView(selection: $page) {
                    tab(.home, "Home", "house.fill") { HomeView(page: $page) }
                    tab(.library, "Library", "square.stack.fill") { LibraryView() }
                    tab(.search, "Search", "magnifyingglass") { SearchView() }
                    tab(.settings, "Settings", "gearshape.fill") { SettingsView() }
                }
                .overlay {
                    if open, player.current != nil {
                        NowPlayingView(open: $open).transition(.move(edge: .bottom)).zIndex(1)
                    }
                }
            }
        }
        .tint(accent)
        .foregroundStyle(prefs.theme.textColor, prefs.theme.textColor.opacity(0.66))
        .background(prefs.theme.backgroundColor.ignoresSafeArea())
        .animation(.smooth(duration: 0.6), value: accent)
        .alert("Can't play", isPresented: .init(get: { player.problem != nil }, set: { if !$0 { player.problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(player.problem ?? "")
        }
        .onChange(of: player.current == nil) { _, nothing in if nothing { open = false } }
    }

    private func tab(_ page: Page, _ title: String, _ icon: String, @ViewBuilder content: () -> some View) -> some View {
        NavigationStack {
            content()
                .navigationDestination(for: Playlist.self) { PlaylistView(id: $0.id) }
                .navigationDestination(for: Album.self) { AlbumView(album: $0) }
                .navigationDestination(for: Artist.self) { ArtistView(artist: $0) }
                .navigationDestination(for: LikedSongs.self) { _ in LikedView() }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if player.current != nil { MiniPlayer { withAnimation(.smooth(duration: 0.38)) { open = true } } }
        }
        .tabItem { Label(title, systemImage: icon) }
        .tag(page)
    }
}

/// Stands for the page of liked songs in links.
struct LikedSongs: Hashable {}

struct MiniPlayer: View {
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    let open: () -> Void

    var body: some View {
        if let track = player.current {
            let accent = prefs.accent(track.color)
            HStack(spacing: 12) {
                CoverView(id: track.cover, color: track.color, side: 44, radius: 8)
                VStack(alignment: .leading, spacing: 1) {
                    Text(track.title).font(.subheadline.weight(.semibold)).lineLimit(1)
                    Text(track.artist).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
                Button(action: player.toggle) {
                    Image(systemName: player.playing ? "pause.fill" : "play.fill").font(.title3).frame(width: 40, height: 44)
                        .contentTransition(.symbolEffect(.replace))
                }
                .accessibilityLabel(player.playing ? "Pause" : "Play")
                .accessibilityIdentifier("mini-toggle")
                Button(action: player.next) {
                    Image(systemName: "forward.fill").font(.callout).frame(width: 40, height: 44)
                }
                .accessibilityLabel("Next song")
            }
            .buttonStyle(.plain)
            .padding(.leading, 8).padding(.trailing, 6).padding(.vertical, 7)
            .background {
                RoundedRectangle(cornerRadius: 16, style: .continuous).fill(.ultraThinMaterial)
                RoundedRectangle(cornerRadius: 16, style: .continuous).fill(accent.opacity(0.14))
            }
            .overlay(alignment: .bottom) { progress(accent) }
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            .shadow(color: .black.opacity(0.25), radius: 12, y: 4)
            .contentShape(Rectangle())
            .onTapGesture(perform: open)
            .gesture(DragGesture(minimumDistance: 20).onEnded { if $0.translation.height < -30 { open() } })
            .accessibilityElement(children: .contain)
            .accessibilityIdentifier("mini-player")
            .padding(.horizontal, 10).padding(.bottom, 6)
        }
    }

    private func progress(_ accent: Color) -> some View {
        TimelineView(.periodic(from: .now, by: player.playing ? 0.5 : 3600)) { _ in
            GeometryReader { box in
                Capsule().fill(accent).frame(width: box.size.width * min(1, player.position / max(1, player.duration)))
            }
        }
        .frame(height: 2)
    }
}
