import AVKit
import SwiftUI

/// The page of the song: a spinning cover with rays, or the lyrics.
struct NowPlayingView: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @Environment(Ui.self) private var ui
    @Binding var open: Bool
    @State private var drag: CGFloat = 0
    @State private var showLyrics = false
    @State private var showQueue = false
    @State private var lyrics: Lyrics?
    @State private var looking = false

    var body: some View {
        if let track = player.current {
            let accent = prefs.accent(track.color)
            VStack(spacing: 0) {
                header(track)
                ZStack {
                    if showLyrics, let lyrics {
                        LyricsView(lyrics: lyrics, accent: accent).id("\(track.videoId) \(lyrics.exact == true)").transition(.opacity.combined(with: .scale(0.97)))
                    } else {
                        Disc(track: track, accent: accent).padding(.horizontal, 34).transition(.opacity.combined(with: .scale(0.92)))
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                controls(track, accent)
            }
            .background { background(track) }
            .contentShape(Rectangle())
            .offset(y: drag)
            .gesture(swipeDown)
            .tint(accent)
            .animation(.smooth(duration: 0.4), value: showLyrics)
            .task(id: track.videoId) { await findLyrics(track) }
            .onAppear { showLyrics = prefs.openLyrics }
            .sheet(isPresented: $showQueue) { QueueView().tint(accent) }
            .accessibilityElement(children: .contain) // otherwise every part of the page counts as modal
            .accessibilityAddTraits(.isModal)
            .accessibilityAction(.escape, close)
        }
    }

    /// First the lyrics, then the same ones with the time of every word, which take longer to find.
    private func findLyrics(_ track: Track) async {
        (lyrics, looking) = (nil, true)
        for words in [false, true] {
            let found = try? await store.lyrics(track, words: words)
            if Task.isCancelled { return }
            if let found, !found.isEmpty { withAnimation(.smooth) { lyrics = found } }
        }
        looking = false
    }

    /// Also when they are still being looked for: they open as soon as they are found.
    private var lyricsWanted: Bool { showLyrics && (lyrics != nil || looking) }

    private func close() { withAnimation(.smooth(duration: 0.34)) { open = false } }

    private var swipeDown: some Gesture {
        DragGesture(minimumDistance: 14)
            .onChanged { if $0.translation.height > abs($0.translation.width) || drag > 0 { drag = max(0, $0.translation.height) } }
            .onEnded { value in
                if drag > 0, value.predictedEndTranslation.height > 260 { close() } else { withAnimation(.snappy) { drag = 0 } }
            }
    }

    private func background(_ track: Track) -> some View {
        ZStack {
            prefs.theme.backgroundColor
            if prefs.coverBackground {
                CoverView(id: track.cover, color: track.color, radius: 0)
                    .scaledToFill().blur(radius: 70, opaque: true).saturation(1.3)
                    .overlay(prefs.theme.backgroundColor.opacity(prefs.theme.light ? 0.62 : 0.55))
                    .id(track.id).transition(.opacity)
            }
        }
        .animation(.smooth(duration: 0.9), value: track.id)
        .ignoresSafeArea()
    }

    private func header(_ track: Track) -> some View {
        HStack {
            Button(action: close) { Image(systemName: "chevron.down").font(.title3.weight(.semibold)).frame(width: 44, height: 44) }
                .accessibilityLabel("Close").accessibilityIdentifier("close-player")
            Spacer()
            Text(player.context).font(.subheadline.weight(.semibold)).quiet().lineLimit(1)
            Spacer()
            Menu {
                TrackMenu(track: track)
                Divider()
                Menu {
                    ForEach([15, 30, 45, 60], id: \.self) { minutes in Button("\(minutes) minutes") { player.sleep(after: minutes) } }
                    Button("End of this song") { player.sleepAtEndOfSong() }
                    if player.sleepAt != nil || player.sleepAfterSong { Button("Turn off", role: .destructive) { player.sleep(after: nil) } }
                } label: {
                    Label(sleepTitle, systemImage: "moon.zzz")
                }
            } label: {
                Image(systemName: player.sleepAt != nil || player.sleepAfterSong ? "moon.zzz.fill" : "ellipsis")
                    .font(.title3.weight(.semibold)).frame(width: 44, height: 44)
            }
            .accessibilityLabel("More")
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 12)
    }

    private var sleepTitle: String {
        if let at = player.sleepAt { return "Stops at \(at.formatted(date: .omitted, time: .shortened))" }
        return player.sleepAfterSong ? "Stops after this song" : "Sleep timer"
    }

    private func controls(_ track: Track, _ accent: Color) -> some View {
        VStack(spacing: 18) {
            HStack(spacing: 14) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(track.title).font(.title2.bold()).lineLimit(1).accessibilityIdentifier("song-title")
                    Button { goToArtist(track) } label: { Text(track.artist).font(.body).quiet().lineLimit(1) }
                }
                Spacer(minLength: 0)
                let liked = store.isLiked(track.id)
                if track.online { DownloadMark(track: track, size: 25) } else { Button { store.like(track.id, !liked) } label: {
                    Image(systemName: liked ? "heart.fill" : "heart").font(.title2).symbolEffect(.bounce, value: liked)
                        .foregroundStyle(liked ? AnyShapeStyle(accent) : AnyShapeStyle(.primary)).frame(width: 44, height: 44)
                }
                .accessibilityLabel(liked ? "Remove from liked" : "Like").accessibilityIdentifier("like")
                .sensoryFeedback(.impact(weight: .light), trigger: liked) }
            }
            Scrubber(accent: accent)
            transport(accent)
            HStack {
                Button { showLyrics.toggle() } label: {
                    Image(systemName: lyricsWanted ? "quote.bubble.fill" : "quote.bubble").frame(width: 44, height: 40)
                        .foregroundStyle(lyricsWanted ? AnyShapeStyle(accent) : AnyShapeStyle(.primary))
                }
                .disabled(lyrics == nil && !looking).opacity(lyrics == nil && !lyricsWanted ? 0.3 : 1)
                .accessibilityLabel(lyrics != nil ? "Lyrics" : looking ? "Looking for lyrics" : "No lyrics for this song").accessibilityIdentifier("lyrics")
                Spacer()
                RoutePicker(color: UIColor(prefs.theme.textColor), active: UIColor(accent)).frame(width: 44, height: 40)
                Spacer()
                Button { showQueue = true } label: { Image(systemName: "list.bullet").frame(width: 44, height: 40) }
                    .accessibilityLabel("Queue").accessibilityIdentifier("queue")
            }
            .font(.title3)
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 26).padding(.bottom, 8)
    }

    private func goToArtist(_ track: Track) {
        if let artist = track.artistIds.first.flatMap(store.artist) { ui.go(artist) } else if let id = store.song(track.id)?.artists.first?.id { ui.go(Ui.Online.artist(id)) }
    }

    private func transport(_ accent: Color) -> some View {
        HStack {
            Button(action: player.toggleShuffle) {
                Image(systemName: "shuffle").font(.title3).foregroundStyle(player.shuffled ? AnyShapeStyle(accent) : AnyShapeStyle(prefs.theme.textColor.opacity(0.6))).frame(width: 44, height: 60)
            }
            .accessibilityLabel("Shuffle").accessibilityAddTraits(player.shuffled ? .isSelected : [])
            Spacer()
            Button(action: player.previous) { Image(systemName: "backward.fill").font(.title).frame(width: 60, height: 60) }.accessibilityLabel("Previous song")
            Spacer()
            Button(action: player.toggle) {
                Group {
                    if player.waiting, player.playing {
                        ProgressView().controlSize(.large).tint(prefs.theme.light ? .white : prefs.theme.backgroundColor)
                    } else {
                        Image(systemName: player.playing ? "pause.fill" : "play.fill").font(.system(size: 30, weight: .bold))
                            .contentTransition(.symbolEffect(.replace))
                    }
                }
                    .foregroundStyle(prefs.theme.light ? .white : prefs.theme.backgroundColor)
                    .frame(width: 74, height: 74).background(accent, in: .circle)
            }
            .accessibilityLabel(player.playing ? "Pause" : "Play").accessibilityIdentifier("toggle")
            .sensoryFeedback(.impact(weight: .medium), trigger: player.playing)
            Spacer()
            Button(action: player.next) { Image(systemName: "forward.fill").font(.title).frame(width: 60, height: 60) }
                .accessibilityLabel("Next song").accessibilityIdentifier("next")
            Spacer()
            Button(action: player.cycleRepeat) {
                Image(systemName: player.repeating == .one ? "repeat.1" : "repeat").font(.title3)
                    .foregroundStyle(player.repeating == .off ? AnyShapeStyle(prefs.theme.textColor.opacity(0.6)) : AnyShapeStyle(accent)).frame(width: 44, height: 60)
            }
            .accessibilityLabel("Repeat").accessibilityValue(player.repeating.rawValue)
        }
    }
}

/// The cover of the song that plays: a turning record or a square, with rays that follow the sound.
struct Disc: View {
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @Environment(\.accessibilityReduceMotion) private var calm
    let track: Track
    let accent: Color

    var body: some View {
        GeometryReader { box in
            let side = min(box.size.width, box.size.height) * (prefs.rays ? 0.8 : 1)
            ZStack {
                if prefs.rays { Rays(round: prefs.round, color: accent).frame(width: side * 1.6, height: side * 1.6) }
                TimelineView(.animation(paused: !player.playing || !turns)) { _ in
                    CoverView(id: track.cover, color: track.color, radius: prefs.round ? max(61, side / 2) : 20)
                        .frame(width: side, height: side)
                        .rotationEffect(.degrees(turns ? (player.moment * 360 / max(2, prefs.turn)).truncatingRemainder(dividingBy: 360) : 0))
                }
                .shadow(color: .black.opacity(0.4), radius: 28, y: 14)
                .scaleEffect(player.playing ? 1 : 0.95)
                .animation(.spring(duration: 0.5, bounce: 0.25), value: player.playing)
            }
            .frame(width: box.size.width, height: box.size.height)
        }
    }

    private var turns: Bool { prefs.spin && prefs.round && !calm }
}

/// Deep notes at the bottom, high ones at the top; both sides are the same. The same drawing as on the computer.
struct Rays: View {
    private final class Levels {
        var values = [Double](repeating: 0, count: Spectrum.count)
        var last = Date.now
    }

    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @State private var levels = Levels()
    @State private var still = true
    let round: Bool
    let color: Color

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 60, paused: still)) { time in
            Canvas { canvas, size in
                step(time.date)
                let cover = size.width / 1.6
                for i in 0..<Spectrum.count {
                    let (from, way) = Rays.place((Double(i) + 0.5) / Double(Spectrum.count), round)
                    let long = 0.004 + levels.values[i] * 0.15 * prefs.beams
                    var path = Path()
                    for side in [1.0, -1.0] {
                        let point = { (out: Double) in
                            CGPoint(x: size.width / 2 + side * (from.x + way.x * out) * cover, y: size.height / 2 + (from.y + way.y * out) * cover)
                        }
                        path.move(to: point(0.045))
                        path.addLine(to: point(0.045 + long))
                    }
                    canvas.stroke(
                        path, with: .color(color.opacity(0.34 + 0.66 * min(1, levels.values[i] * 1.6))),
                        style: StrokeStyle(lineWidth: 0.013 * cover, lineCap: .round)
                    )
                }
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .task(id: player.playing) {
            if player.playing { still = false; return }
            try? await Task.sleep(for: .seconds(1.2)) // the rays sink first
            if !Task.isCancelled { still = true }
        }
    }

    private func step(_ now: Date) {
        let passed = max(0, now.timeIntervalSince(levels.last)) * 1000
        levels.last = now
        let wanted = player.playing ? player.spectrum?.bands(at: player.moment) : nil
        for i in 0..<Spectrum.count {
            let to = wanted?[i] ?? 0
            levels.values[i] += (to - levels.values[i]) * (1 - exp(-passed / (to > levels.values[i] ? 38 : 210)))
        }
    }

    /// Where ray `at` (0 to 1) begins on the edge of a cover of size 1 around 0,0, and where it points. From the bottom up.
    static func place(_ at: Double, _ round: Bool) -> (CGPoint, CGPoint) {
        if round {
            let angle = Double.pi * (0.5 - at)
            return (CGPoint(x: cos(angle) / 2, y: sin(angle) / 2), CGPoint(x: cos(angle), y: sin(angle)))
        }
        let way = at * 2
        if way < 0.5 { return (CGPoint(x: way, y: 0.5), CGPoint(x: 0, y: 1)) }
        if way < 1.5 { return (CGPoint(x: 0.5, y: 1 - way), CGPoint(x: 1, y: 0)) }
        return (CGPoint(x: 2 - way, y: -0.5), CGPoint(x: 0, y: -1))
    }
}

struct Scrubber: View {
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @State private var held: Double?
    let accent: Color

    var body: some View {
        TimelineView(.periodic(from: .now, by: player.playing ? 0.2 : 3600)) { _ in
            let duration = max(0.1, player.duration), at = held ?? player.position
            VStack(spacing: 6) {
                GeometryReader { box in
                    ZStack(alignment: .leading) {
                        Capsule().fill(prefs.theme.textColor.opacity(0.18))
                        Capsule().fill(accent).frame(width: box.size.width * min(1, at / duration))
                    }
                    .frame(height: held == nil ? 6 : 12).frame(maxHeight: .infinity)
                    .contentShape(Rectangle())
                    .highPriorityGesture(
                        DragGesture(minimumDistance: 0)
                            .onChanged { held = min(1, max(0, $0.location.x / box.size.width)) * duration }
                            .onEnded { _ in if let held { player.seek(held) }; held = nil }
                    )
                }
                .frame(height: 22)
                HStack {
                    Text(at.clock).accessibilityIdentifier("position")
                    Spacer()
                    Text("-\(max(0, duration - at).clock)")
                }
                .font(.caption.monospacedDigit()).quiet()
            }
        }
        .animation(.snappy(duration: 0.2), value: held == nil)
        .accessibilityElement(children: .contain)
    }
}

/// The system's button for headphones and speakers.
private struct RoutePicker: UIViewRepresentable {
    let color: UIColor
    let active: UIColor

    func makeUIView(context: Context) -> AVRoutePickerView { AVRoutePickerView() }
    func updateUIView(_ view: AVRoutePickerView, context: Context) {
        view.tintColor = color
        view.activeTintColor = active
    }
}

struct QueueView: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                if let current = player.current {
                    Section("Now playing") { row(current) }.listRowBackground(Color.clear)
                }
                Section("Next") {
                    ForEach(player.upcoming) { entry in
                        if let track = store.track(entry.track) {
                            Button { player.jump(to: entry) } label: { row(track) }.buttonStyle(.plain)
                        }
                    }
                    .onMove { player.move($0, to: $1) }
                    .onDelete { offsets in player.remove(offsets.map { player.upcoming[$0] }) }
                    if player.upcoming.isEmpty { Text("Nothing. Long-press a song to add it.").quiet() }
                }
                .listRowBackground(Color.clear)
            }
            .listStyle(.plain)
            .environment(\.editMode, .constant(.active))
            .backdrop(player.current?.color)
            .navigationTitle("Queue")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Clear", action: player.clearUpcoming).disabled(player.upcoming.isEmpty) }
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
        }
        .foregroundStyle(prefs.theme.textColor)
        .presentationDragIndicator(.visible)
    }

    private func row(_ track: Track) -> some View {
        HStack(spacing: 12) {
            CoverView(id: track.cover, color: track.color, side: 42, radius: 6)
            VStack(alignment: .leading, spacing: 1) {
                Text(track.title).lineLimit(1)
                Text(track.artist).font(.caption).quiet().lineLimit(1)
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }
}
