import Observation
import SwiftUI

/// How the user wants the app to look and play.
@MainActor @Observable
final class Prefs {
    enum LyricsSize: String, CaseIterable, Identifiable {
        case small = "Small", medium = "Medium", large = "Large"
        var id: String { rawValue }
        var points: CGFloat { switch self { case .small: 23; case .medium: 28; case .large: 34 } }
    }

    enum Font: String, CaseIterable, Identifiable {
        case standard = "Standard", rounded = "Rounded", serif = "Serif", mono = "Typewriter"
        var id: String { rawValue }
        var design: SwiftUI.Font.Design { switch self { case .standard: .default; case .rounded: .rounded; case .serif: .serif; case .mono: .monospaced } }
    }

    /// What is behind the pages.
    enum Behind: String, CaseIterable, Identifiable {
        case plain = "Plain", glow = "Glow", cover = "Cover"
        var id: String { rawValue }
    }

    enum Shelf: String, CaseIterable, Identifiable {
        case shortcuts = "Playlists", played = "Recently played", recommended = "Recommended", added = "Recently added", most = "Most played"
        var id: String { rawValue }
    }

    var look: String { didSet { keep("look", look) } }
    var coverAccent: Bool { didSet { keep("coverAccent", coverAccent) } }
    var coverBackground: Bool { didSet { keep("coverBackground", coverBackground) } }
    var round: Bool { didSet { keep("round", round) } }
    var spin: Bool { didSet { keep("spin", spin) } }
    var rays: Bool { didSet { keep("rays", rays) } }
    var openLyrics: Bool { didSet { keep("openLyrics", openLyrics) } }
    var blurLyrics: Bool { didSet { keep("blurLyrics", blurLyrics) } }
    var lyricsSize: LyricsSize { didSet { keep("lyricsSize", lyricsSize.rawValue) } }
    var crossfade: Int { didSet { keep("crossfade", crossfade) } }
    /// The user's own looks.
    var looks: [Look] { didSet { keep("looks", (try? JSONEncoder().encode(looks)) ?? Data()) } }
    var font: Font { didSet { keep("font", font.rawValue) } }
    var behind: Behind { didSet { keep("behind", behind.rawValue) } }
    var glow: Double { didSet { keep("glow", glow) } }
    /// 0 for square covers and buttons, 1 is the standard.
    var corners: Double { didSet { keep("corners", corners) } }
    var turn: Double { didSet { keep("turn", turn) } }
    var beams: Double { didSet { keep("beams", beams) } }
    var centredLyrics: Bool { didSet { keep("centredLyrics", centredLyrics) } }
    var glowingWords: Bool { didSet { keep("glowingWords", glowingWords) } }
    var hiddenShelves: Set<String> { didSet { keep("hiddenShelves", Array(hiddenShelves)) } }
    var startPage: String { didSet { keep("startPage", startPage) } }
    var autoCopy: Bool { didSet { keep("autoCopy", autoCopy) } }

    init() {
        let saved = UserDefaults.standard
        func flag(_ name: String, _ standard: Bool) -> Bool { saved.object(forKey: name) as? Bool ?? standard }
        look = saved.string(forKey: "look") ?? Look.all[0].id
        coverAccent = flag("coverAccent", true)
        coverBackground = flag("coverBackground", true)
        round = flag("round", true)
        spin = flag("spin", true)
        rays = flag("rays", true)
        openLyrics = flag("openLyrics", false)
        blurLyrics = flag("blurLyrics", true)
        lyricsSize = LyricsSize(rawValue: saved.string(forKey: "lyricsSize") ?? "") ?? .medium
        crossfade = saved.object(forKey: "crossfade") as? Int ?? 4
        looks = saved.data(forKey: "looks").flatMap { try? JSONDecoder().decode([Look].self, from: $0) } ?? []
        font = Font(rawValue: saved.string(forKey: "font") ?? "") ?? .standard
        behind = Behind(rawValue: saved.string(forKey: "behind") ?? "") ?? .glow
        glow = saved.object(forKey: "glow") as? Double ?? 1
        corners = saved.object(forKey: "corners") as? Double ?? 1
        turn = saved.object(forKey: "turn") as? Double ?? 26
        beams = saved.object(forKey: "beams") as? Double ?? 1
        centredLyrics = flag("centredLyrics", false)
        glowingWords = flag("glowingWords", true)
        hiddenShelves = Set(saved.stringArray(forKey: "hiddenShelves") ?? [])
        startPage = saved.string(forKey: "startPage") ?? "Home"
        autoCopy = flag("autoCopy", true)
    }

    /// The standard look. Own looks, crossfade and copying aren't touched.
    func reset() {
        (look, font, behind) = (Look.all[0].id, .standard, .glow)
        (coverAccent, coverBackground, round, spin, rays) = (true, true, true, true, true)
        (openLyrics, blurLyrics, centredLyrics, glowingWords, lyricsSize) = (false, true, false, true, .medium)
        (glow, corners, turn, beams) = (1, 1, 26, 1)
        (hiddenShelves, startPage) = ([], "Home")
    }

    private func keep(_ name: String, _ value: Any) { UserDefaults.standard.set(value, forKey: name) }

    var theme: Look { (looks + Look.all).first { $0.id == look } ?? Look.all[0] }
    func shows(_ shelf: Shelf) -> Bool { !hiddenShelves.contains(shelf.rawValue) }

    /// The colour of a song's cover, bright or dark enough for this look; the look's own colour without one.
    func accent(_ color: String?) -> Color {
        guard coverAccent, let color, let readable = Look.readable(color, light: theme.light) else { return Color(hex: theme.accent) }
        return readable
    }
}

/// Colours of the whole app; the same presets as in SoloQ on the computer.
struct Look: Identifiable, Equatable, Codable {
    var id: String
    var background: String
    var accent: String
    var text: String
    var light = false

    static let all = [
        Look(id: "SoloQ", background: "#14110d", accent: "#f2b25c", text: "#fbf3e6"),
        Look(id: "Midnight", background: "#0a0f1c", accent: "#7db4ff", text: "#e8eefb"),
        Look(id: "Blackout", background: "#000000", accent: "#f2f2f2", text: "#f2f2f2"),
        Look(id: "Neon", background: "#0d0618", accent: "#ff3dcb", text: "#f4eaff"),
        Look(id: "Aurora", background: "#07131a", accent: "#5ee6c5", text: "#e6f7f4"),
        Look(id: "Sunset", background: "#1a0e18", accent: "#ff8a5c", text: "#ffeee6"),
        Look(id: "Forest", background: "#0e1610", accent: "#b6d97a", text: "#edf3e4"),
        Look(id: "Paper", background: "#e6dcc8", accent: "#9c3b22", text: "#2b2118", light: true),
        Look(id: "Sakura", background: "#f7e3e8", accent: "#b8336a", text: "#3a1826", light: true),
    ]

    var backgroundColor: Color { Color(hex: background) }
    var textColor: Color { Color(hex: text) }

    static func readable(_ hex: String, light: Bool) -> Color? {
        guard let (r, g, b) = rgb(hex) else { return nil }
        var (hue, saturation, brightness, alpha): (CGFloat, CGFloat, CGFloat, CGFloat) = (0, 0, 0, 0)
        UIColor(red: r, green: g, blue: b, alpha: 1).getHue(&hue, saturation: &saturation, brightness: &brightness, alpha: &alpha)
        // Blue looks darker than other colours of the same brightness, so it gives up some saturation.
        let bluish = max(0, 1 - abs(hue - 0.66) / 0.14)
        return light
            ? Color(hue: hue, saturation: min(1, saturation * 1.15), brightness: min(brightness, 0.55))
            : Color(hue: hue, saturation: min(saturation, 0.72 - 0.25 * bluish), brightness: max(brightness, 0.92))
    }

    /// How bright a colour looks, 0 to 1.
    static func brightness(_ hex: String) -> Double {
        let (r, g, b) = rgb(hex) ?? (0, 0, 0)
        return 0.299 * r + 0.587 * g + 0.114 * b
    }

    static func rgb(_ hex: String) -> (Double, Double, Double)? {
        guard hex.count == 7, hex.first == "#", let value = Int(hex.dropFirst(), radix: 16) else { return nil }
        return (Double(value >> 16) / 255, Double(value >> 8 & 255) / 255, Double(value & 255) / 255)
    }
}

extension Color {
    init(hex: String) {
        let (r, g, b) = Look.rgb(hex) ?? (0.5, 0.5, 0.5)
        self.init(.sRGB, red: r, green: g, blue: b)
    }

    var hex: String {
        var (r, g, b, a): (CGFloat, CGFloat, CGFloat, CGFloat) = (0, 0, 0, 0)
        UIColor(self).getRed(&r, green: &g, blue: &b, alpha: &a)
        func part(_ value: CGFloat) -> Int { Int((min(1, max(0, value)) * 255).rounded()) }
        return String(format: "#%02x%02x%02x", part(r), part(g), part(b))
    }
}
