import ImageIO
import SwiftUI

/// Reads covers from the phone in the size that is needed, and remembers them for a while.
enum CoverCache {
    private static let cache: NSCache<NSString, UIImage> = {
        let cache = NSCache<NSString, UIImage>()
        cache.totalCostLimit = 60_000_000
        return cache
    }()

    static func known(_ id: String, _ pixels: Int) -> UIImage? { cache.object(forKey: "\(id) \(pixels)" as NSString) }

    static func load(_ id: String, _ pixels: Int) async -> UIImage? {
        if let image = known(id, pixels) { return image }
        return await Task.detached(priority: .userInitiated) {
            let options = [
                kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceThumbnailMaxPixelSize: pixels,
                kCGImageSourceShouldCacheImmediately: true,
            ] as CFDictionary
            guard let source = CGImageSourceCreateWithURL(Disk.cover(id) as CFURL, nil),
                  let small = CGImageSourceCreateThumbnailAtIndex(source, 0, options) else { return nil }
            let image = UIImage(cgImage: small)
            cache.setObject(image, forKey: "\(id) \(pixels)" as NSString, cost: small.bytesPerRow * small.height)
            return image
        }.value
    }
}

/// A square cover, or a note on the song's colour when there is none.
struct CoverView: View {
    let id: String?
    var color: String?
    var side: CGFloat?
    var radius: CGFloat = 10
    var icon = "music.note"
    @State private var image: UIImage?
    @Environment(\.displayScale) private var scale

    private var pixels: Int { side.map { Int($0 * scale) <= 200 ? 200 : 720 } ?? 720 }

    var body: some View {
        let shown = image ?? id.flatMap { CoverCache.known($0, pixels) }
        ZStack {
            if let shown {
                Image(uiImage: shown).resizable().scaledToFill()
            } else {
                let base = Color(hex: color ?? "#6b6258")
                LinearGradient(colors: [base.opacity(0.75), base.opacity(0.35)], startPoint: .topLeading, endPoint: .bottomTrailing)
                GeometryReader { box in
                    Image(systemName: icon).font(.system(size: box.size.width * 0.36, weight: .semibold))
                        .foregroundStyle(.white.opacity(0.85)).frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
        }
        .aspectRatio(1, contentMode: .fit)
        .frame(width: side, height: side)
        .clipShape(RoundedRectangle(cornerRadius: radius, style: .continuous))
        .accessibilityHidden(true)
        .task(id: id) {
            guard let id else { image = nil; return }
            image = await CoverCache.load(id, pixels)
        }
    }
}

/// The cover of a playlist: its own, or four of its songs.
struct PlaylistCover: View {
    @Environment(Store.self) private var store
    let playlist: Playlist
    var side: CGFloat?
    var radius: CGFloat = 10

    var body: some View {
        let covers = playlist.cover == nil ? store.tracks(of: playlist).compactMap(\.cover).unique(4) : []
        if covers.count == 4 {
            Grid(horizontalSpacing: 0, verticalSpacing: 0) {
                ForEach([0, 2], id: \.self) { row in
                    GridRow { ForEach([0, 1], id: \.self) { CoverView(id: covers[row + $0], side: side.map { $0 / 2 }, radius: 0) } }
                }
            }
            .aspectRatio(1, contentMode: .fit)
            .clipShape(RoundedRectangle(cornerRadius: radius, style: .continuous))
        } else {
            CoverView(id: playlist.cover ?? covers.first, color: playlist.color, side: side, radius: radius, icon: "music.note.list")
        }
    }
}

struct LikedCover: View {
    var side: CGFloat?
    var radius: CGFloat = 10
    @Environment(Prefs.self) private var prefs

    var body: some View {
        let accent = Color(hex: prefs.theme.accent)
        LinearGradient(colors: [accent, accent.opacity(0.45)], startPoint: .topLeading, endPoint: .bottomTrailing)
            .overlay {
                GeometryReader { box in
                    Image(systemName: "heart.fill").font(.system(size: box.size.width * 0.4)).foregroundStyle(.white)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
            .aspectRatio(1, contentMode: .fit)
            .frame(width: side, height: side)
            .clipShape(RoundedRectangle(cornerRadius: radius, style: .continuous))
            .accessibilityHidden(true)
    }
}

struct TrackRow: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    let track: Track
    var number: Int?
    let play: () -> Void

    var body: some View {
        let current = player.current?.id == track.id
        let accent = prefs.accent(track.color)
        HStack(spacing: 12) {
            if let number {
                Text("\(number)").font(.callout.monospacedDigit()).quiet().frame(width: 26)
            } else {
                CoverView(id: track.cover, color: track.color, side: 48, radius: 7)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(track.title).font(.body.weight(current ? .semibold : .regular)).lineLimit(1)
                    .foregroundStyle(current ? AnyShapeStyle(accent) : AnyShapeStyle(.primary))
                Text(track.artist).font(.subheadline).quiet().lineLimit(1)
            }
            Spacer(minLength: 4)
            if current {
                Image(systemName: "waveform").foregroundStyle(accent).symbolEffect(.variableColor.iterative, isActive: player.playing)
                    .accessibilityLabel("Now playing")
            } else if store.isLiked(track.id) {
                Image(systemName: "heart.fill").font(.caption).foregroundStyle(accent).accessibilityLabel("Liked")
            }
            Text(track.duration.clock).font(.footnote.monospacedDigit()).quiet()
        }
        .contentShape(Rectangle())
        .onTapGesture(perform: play)
        .contextMenu { TrackMenu(track: track) }
        .swipeActions(edge: .leading) {
            Button { player.playNext([track]) } label: { Label("Play next", systemImage: "text.line.first.and.arrowtriangle.forward") }
                .tint(Color(hex: "#3d7a5c"))
        }
        .swipeActions(edge: .trailing) {
            let liked = store.isLiked(track.id)
            Button { store.like(track.id, !liked) } label: { Label(liked ? "Unlike" : "Like", systemImage: liked ? "heart.slash" : "heart") }
                .tint(Color(hex: "#b8436a"))
        }
        .listRowBackground(Color.clear)
        .listRowSeparator(.hidden)
        .listRowInsets(.init(top: 5, leading: 18, bottom: 5, trailing: 18))
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityIdentifier("track")
    }
}

struct TrackMenu: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    let track: Track

    var body: some View {
        let liked = store.isLiked(track.id)
        Button { store.like(track.id, !liked) } label: { Label(liked ? "Remove from liked" : "Like", systemImage: liked ? "heart.slash" : "heart") }
        Button { player.playNext([track]) } label: { Label("Play next", systemImage: "text.line.first.and.arrowtriangle.forward") }
        Button { player.add([track]) } label: { Label("Add to queue", systemImage: "text.append") }
        ShareLink(item: URL(string: "https://music.youtube.com/watch?v=\(track.videoId)")!) { Label("Share link", systemImage: "square.and.arrow.up") }
    }
}

/// The two buttons above a list of songs.
struct PlayButtons: View {
    @Environment(Player.self) private var player
    let tracks: [Track]
    let context: String

    var body: some View {
        HStack(spacing: 12) {
            button("Play", "play.fill", filled: true) { player.play(tracks, start: player.shuffled ? nil : tracks.first, from: context) }
            button("Shuffle", "shuffle", filled: false) { player.play(tracks, shuffle: true, from: context) }
        }
        .disabled(tracks.isEmpty)
        .opacity(tracks.isEmpty ? 0.4 : 1)
    }

    private func button(_ title: String, _ icon: String, filled: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) { Label(title, systemImage: icon).font(.headline).frame(maxWidth: .infinity).padding(.vertical, 13) }
            .buttonStyle(PillStyle(filled: filled))
            .accessibilityIdentifier(title.lowercased())
    }
}

struct PillStyle: ButtonStyle {
    @Environment(Prefs.self) private var prefs
    var filled = true

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundStyle(filled ? AnyShapeStyle(prefs.theme.light ? Color.white : prefs.theme.backgroundColor) : AnyShapeStyle(.primary))
            .background(filled ? AnyShapeStyle(.tint) : AnyShapeStyle(prefs.theme.textColor.opacity(0.1)), in: .capsule)
            .scaleEffect(configuration.isPressed ? 0.96 : 1)
            .animation(.snappy(duration: 0.18), value: configuration.isPressed)
    }
}

/// The background of every page.
struct Backdrop: ViewModifier {
    @Environment(Prefs.self) private var prefs
    var color: String?

    func body(content: Content) -> some View {
        content
            .scrollContentBackground(.hidden)
            .background {
                ZStack(alignment: .top) {
                    prefs.theme.backgroundColor
                    if let color {
                        LinearGradient(colors: [Color(hex: color).opacity(prefs.theme.light ? 0.3 : 0.42), .clear], startPoint: .top, endPoint: .bottom)
                            .frame(height: 420)
                    }
                }
                .ignoresSafeArea()
            }
    }
}

/// Less important text. The system's own secondary colour is hard to read on coloured backgrounds.
private struct Quiet: ViewModifier {
    @Environment(Prefs.self) private var prefs
    func body(content: Content) -> some View { content.foregroundStyle(prefs.theme.textColor.opacity(0.68)) }
}

extension View {
    func quiet() -> some View { modifier(Quiet()) }
    func backdrop(_ color: String? = nil) -> some View { modifier(Backdrop(color: color)) }
}

extension Double {
    /// 3:05
    var clock: String {
        let seconds = isFinite ? Int(self.rounded(.down)) : 0
        return seconds >= 3600
            ? String(format: "%d:%02d:%02d", seconds / 3600, seconds / 60 % 60, seconds % 60)
            : String(format: "%d:%02d", seconds / 60, seconds % 60)
    }
}

extension Int {
    func songs() -> String { self == 1 ? "1 song" : "\(self) songs" }
}

extension Array where Element: Hashable {
    /// The first `count` different ones.
    func unique(_ count: Int) -> [Element] {
        var seen = Set<Element>()
        return Array(filter { seen.insert($0).inserted }.prefix(count))
    }
}

/// "42 songs, 2 hr 10 min"
func summary(_ tracks: [Track]) -> String {
    let minutes = Int(tracks.reduce(0) { $0 + $1.duration } / 60)
    return "\(tracks.count.songs()), " + (minutes >= 60 ? "\(minutes / 60) hr \(minutes % 60) min" : "\(minutes) min")
}
