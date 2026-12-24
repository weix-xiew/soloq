import SwiftUI

struct RootView: View {
    @Environment(Store.self) private var store
    @Environment(Prefs.self) private var prefs
    @Environment(Player.self) private var player
    @Environment(Ui.self) private var ui

    var body: some View {
        @Bindable var ui = ui
        let accent = prefs.accent(player.current?.color)
        TabView(selection: $ui.page) {
            tab(.home, "house.fill") { HomeView() }
            tab(.library, "square.stack.fill") { LibraryView() }
            tab(.search, "magnifyingglass") { SearchView() }
            tab(.settings, "gearshape.fill") { SettingsView() }
        }
        .overlay {
            if ui.playerOpen, player.current != nil {
                NowPlayingView(open: $ui.playerOpen).transition(.move(edge: .bottom)).zIndex(1)
            }
        }
        .overlay(alignment: .top) { NoticeView() }
        .sheet(item: $ui.sheet) { sheet in
            Group {
                switch sheet {
                case .add(let tracks): AddSheet(tracks: tracks)
                case .edit(let track): EditSheet(track: track)
                case .newPlaylist(let tracks): NewPlaylistSheet(tracks: tracks)
                case .arrange(let playlist): ArrangeSheet(playlist: playlist)
                }
            }
            .tint(accent).foregroundStyle(prefs.theme.textColor).fontDesign(prefs.font.design)
        }
        .tint(accent)
        .foregroundStyle(prefs.theme.textColor)
        .fontDesign(prefs.font.design)
        .background(prefs.theme.backgroundColor.ignoresSafeArea())
        .animation(.smooth(duration: 0.6), value: accent)
        .alert("Can't play", isPresented: .init(get: { player.problem != nil }, set: { if !$0 { player.problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(player.problem ?? "")
        }
        .alert(ui.question?.title ?? "", isPresented: .init(get: { ui.question != nil }, set: { if !$0 { ui.question = nil } }), presenting: ui.question) { question in
            Button(question.button, role: question.destructive ? .destructive : nil, action: question.action)
            Button("Cancel", role: .cancel) {}
        } message: {
            Text($0.text)
        }
        .onChange(of: player.current == nil) { _, nothing in if nothing { ui.playerOpen = false } }
    }

    private func tab(_ page: Ui.Page, _ icon: String, @ViewBuilder content: () -> some View) -> some View {
        NavigationStack(path: ui.path(page)) {
            content()
                .navigationDestination(for: Playlist.self) { PlaylistView(id: $0.id) }
                .navigationDestination(for: Album.self) { AlbumView(album: $0) }
                .navigationDestination(for: Artist.self) { ArtistView(artist: $0) }
                .navigationDestination(for: Ui.Online.self) { page in
                    switch page {
                    case .artist(let id): OnlineArtistView(id: id)
                    default: OnlineListView(page: page)
                    }
                }
                .navigationDestination(for: Ui.Place.self) { place in
                    switch place {
                    case .liked: LikedView()
                    case .downloads: DownloadsView()
                    case .look: LookView()
                    case .computer: ConnectView()
                    }
                }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if player.current != nil { MiniPlayer { withAnimation(.smooth(duration: 0.38)) { ui.playerOpen = true } } }
        }
        .tabItem { Label(page.rawValue, systemImage: icon) }
        .badge(page == .library ? store.activeJobs.count : 0)
        .tag(page)
    }
}

/// A short message that goes away by itself.
struct NoticeView: View {
    @Environment(Ui.self) private var ui
    @Environment(Prefs.self) private var prefs

    var body: some View {
        if let notice = ui.notice {
            HStack(spacing: 14) {
                Text(notice.text).font(.subheadline.weight(.medium)).fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("notice")
                if let button = notice.button {
                    Button(button) {
                        ui.notice = nil
                        notice.action?()
                    }
                    .font(.subheadline.bold()).foregroundStyle(.tint)
                }
            }
            .padding(.horizontal, 18).padding(.vertical, 12)
            .background(.ultraThickMaterial, in: .rect(cornerRadius: 22, style: .continuous))
            .shadow(color: .black.opacity(0.3), radius: 16, y: 6)
            .padding(.horizontal, 20).padding(.top, 6)
            .onTapGesture { withAnimation(.snappy) { ui.notice = nil } }
            .transition(.move(edge: .top).combined(with: .opacity))
            .task(id: notice.id) {
                try? await Task.sleep(for: .seconds(notice.button == nil ? 2.8 : 7))
                if !Task.isCancelled { withAnimation(.snappy) { ui.notice = nil } }
            }
        }
    }
}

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
                    Text(track.artist).font(.caption).quiet().lineLimit(1)
                }
                Spacer(minLength: 0)
                Button(action: player.toggle) {
                    if player.waiting, player.playing {
                        ProgressView().frame(width: 40, height: 44)
                    } else {
                        Image(systemName: player.playing ? "pause.fill" : "play.fill").font(.title3).frame(width: 40, height: 44)
                            .contentTransition(.symbolEffect(.replace))
                    }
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
                RoundedRectangle(cornerRadius: 16 * min(1.4, prefs.corners), style: .continuous).fill(.ultraThinMaterial)
                RoundedRectangle(cornerRadius: 16 * min(1.4, prefs.corners), style: .continuous).fill(accent.opacity(0.14))
            }
            .overlay(alignment: .bottom) { progress(accent) }
            .clipShape(RoundedRectangle(cornerRadius: 16 * min(1.4, prefs.corners), style: .continuous))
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
