import SwiftUI

/// The lyrics, word by word with the song. Tap a line to go there.
struct LyricsView: View {
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    let lyrics: Lyrics
    let accent: Color
    private let timing: Timing
    @State private var now = -1
    @State private var free = Date.distantPast // until then the user is reading somewhere else

    init(lyrics: Lyrics, accent: Color) {
        (self.lyrics, self.accent) = (lyrics, accent)
        timing = Timing(lyrics.synced ? lyrics.lines : [])
    }

    var body: some View {
        GeometryReader { box in
            ScrollViewReader { scroll in
                ScrollView(showsIndicators: false) {
                    VStack(alignment: prefs.centredLyrics ? .center : .leading, spacing: prefs.lyricsSize.points * 0.75) {
                        if timing.lines.isEmpty { plain } else { ForEach(timing.lines) { line($0) } }
                        if let source = lyrics.source { Text("Lyrics from \(source)").font(.caption).quiet().padding(.top, 12) }
                    }
                    .multilineTextAlignment(prefs.centredLyrics ? .center : .leading)
                    .frame(maxWidth: .infinity, alignment: prefs.centredLyrics ? .center : .leading)
                    .padding(.horizontal, 28)
                    .padding(.top, timing.lines.isEmpty ? 24 : box.size.height * 0.32)
                    .padding(.bottom, box.size.height * 0.55)
                }
                .simultaneousGesture(DragGesture(minimumDistance: 8).onChanged { _ in free = .now + 3.5 })
                .task { await follow(scroll) }
            }
        }
        .mask {
            LinearGradient(
                stops: [.init(color: .clear, location: 0), .init(color: .black, location: 0.1), .init(color: .black, location: 0.86), .init(color: .clear, location: 1)],
                startPoint: .top, endPoint: .bottom
            )
        }
        .accessibilityIdentifier("lyrics-page")
    }

    private var plain: some View {
        Text(lyrics.lines.map(\.text).joined(separator: "\n"))
            .font(.system(size: prefs.lyricsSize.points * 0.8, weight: .semibold)).lineSpacing(8)
    }

    /// Keeps the line that is sung in the upper middle.
    private func follow(_ scroll: ScrollViewProxy) async {
        var shown = -2
        while !Task.isCancelled {
            let line = timing.line(at: player.moment + 0.12) // the page moves a little ahead of the voice
            if line != now { withAnimation(.smooth(duration: 0.45)) { now = line } }
            if shown != line, free < .now, !timing.lines.isEmpty {
                let first = shown == -2
                shown = line
                withAnimation(first ? nil : .smooth(duration: 0.65)) { scroll.scrollTo(max(0, line), anchor: UnitPoint(x: 0.5, y: 0.34)) }
            }
            try? await Task.sleep(for: .milliseconds(60))
        }
    }

    private func line(_ line: Timing.Line) -> some View {
        let active = line.id == now
        let away = abs(line.id - max(0, now))
        return Group {
            if active {
                TimelineView(.animation(paused: !player.playing)) { _ in words(line, at: player.moment) }
            } else {
                words(line, at: nil)
            }
        }
        .opacity(active ? 1 : free > .now ? 0.6 : max(0.22, 0.5 - Double(away) * 0.06))
        .blur(radius: prefs.blurLyrics && !active && free < .now ? min(3.5, CGFloat(away) * 0.8) : 0)
        .scaleEffect(active ? 1 : 0.97, anchor: prefs.centredLyrics ? .center : .leading)
        .frame(height: line.pause && !active ? 8 : nil)
        .contentShape(Rectangle())
        .onTapGesture {
            free = .distantPast
            player.seek(line.start)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(line.pause ? "Music" : line.words.map(\.text).joined(separator: " "))
        .accessibilityAddTraits(active ? [.isButton, .isSelected] : .isButton)
        .id(line.id)
    }

    @ViewBuilder
    private func words(_ line: Timing.Line, at moment: Double?) -> some View {
        let size = prefs.lyricsSize.points
        if line.pause {
            HStack(spacing: size * 0.35) {
                ForEach(line.words.indices, id: \.self) { i in
                    let sung = moment.map(line.words[i].sung) ?? 0
                    Circle().fill(accent.opacity(0.3 + 0.7 * sung)).frame(width: size * 0.4).scaleEffect(0.8 + 0.3 * sung)
                }
            }
            .opacity(moment == nil ? 0 : 1)
        } else {
            WordFlow(space: size * 0.27, leading: size * 0.16, centred: prefs.centredLyrics) {
                ForEach(line.words.indices, id: \.self) { i in
                    word(line.words[i], moment, size)
                }
            }
        }
    }

    private func word(_ word: Timing.Word, _ moment: Double?, _ size: CGFloat) -> some View {
        let sung = moment.map(word.sung) ?? 0
        let bright = prefs.theme.textColor, dim = bright.opacity(moment == nil ? 1 : 0.36)
        let edge = sung * 1.25 // soft: the light runs a little ahead of itself
        return Text(word.text)
            .font(.system(size: size, weight: .bold, design: prefs.font == .standard ? .rounded : prefs.font.design))
            .foregroundStyle(
                sung <= 0 ? AnyShapeStyle(dim) : sung >= 1 ? AnyShapeStyle(bright) : AnyShapeStyle(LinearGradient(
                    stops: [.init(color: bright, location: max(0, edge - 0.25)), .init(color: dim, location: min(1, edge))],
                    startPoint: .leading, endPoint: .trailing
                ))
            )
            .shadow(color: accent.opacity(prefs.glowingWords && sung > 0 && sung < 1 ? 0.55 : 0), radius: 9)
            .offset(y: -1.6 * (sung * sung * (3 - 2 * sung)))
    }
}

/// Lays words out like text, so that every word can be drawn on its own.
struct WordFlow: Layout {
    var space: CGFloat
    var leading: CGFloat
    var centred = false

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(proposal.width ?? .infinity, subviews).size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, frame) in zip(subviews, arrange(bounds.width, subviews).frames) {
            view.place(at: CGPoint(x: bounds.minX + frame.minX, y: bounds.minY + frame.minY), proposal: ProposedViewSize(frame.size))
        }
    }

    private func arrange(_ width: CGFloat, _ subviews: Subviews) -> (size: CGSize, frames: [CGRect]) {
        var frames: [CGRect] = [], x: CGFloat = 0, y: CGFloat = 0, row: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            var size = view.sizeThatFits(.unspecified)
            if size.width > width { size = view.sizeThatFits(ProposedViewSize(width: width, height: nil)) }
            if x > 0, x + size.width > width + 0.5 {
                (x, y, row) = (0, y + row + leading, 0)
            }
            frames.append(CGRect(origin: CGPoint(x: x, y: y), size: size))
            widest = max(widest, x + size.width)
            x += size.width + space
            row = max(row, size.height)
        }
        if centred { // every row on its own
            for top in Set(frames.map(\.minY)) {
                let row = frames.indices.filter { frames[$0].minY == top }
                let shift = (widest - (row.map { frames[$0].maxX }.max() ?? 0)) / 2
                for at in row { frames[at].origin.x += shift }
            }
        }
        return (CGSize(width: widest, height: y + row), frames)
    }
}
