import Foundation

/// A playlist as one word, the same as on the computer (web/src/lib/share.js): its name, the number of songs and their ids.
struct ShareCode {
    static let most = 1000
    private static let pattern = #/SOLOQLIST1/([A-Za-z0-9_.\-]*)/(\d+)/([A-Za-z0-9.\-]*)/#

    let name: String
    let ids: [String]

    init(name: String, ids: [String]) {
        (self.name, self.ids) = (name, Array(ids.prefix(ShareCode.most)))
    }

    /// Looks for a code in a pasted text. Nil when there is none; no `ids` when it isn't complete.
    init?(in text: String) {
        guard let found = text.firstMatch(of: ShareCode.pattern) else { return nil }
        let joined = String(found.3).replacingOccurrences(of: ".", with: "_")
        let count = Int(found.2) ?? 0
        let title = String(found.1).replacingOccurrences(of: ".", with: "/").replacingOccurrences(of: "_", with: "/").replacingOccurrences(of: "-", with: "+")
        let decoded = Data(base64Encoded: title + String(repeating: "=", count: (4 - title.count % 4) % 4)).flatMap { String(data: $0, encoding: .utf8) }
        let name = decoded?.split(whereSeparator: \.isWhitespace).joined(separator: " ").prefix(200)
        self.name = name.flatMap { $0.isEmpty ? nil : String($0) } ?? "Shared playlist"
        guard joined.count == count * 11, 1...ShareCode.most ~= count else { ids = []; return }
        let letters = Array(joined)
        ids = stride(from: 0, to: letters.count, by: 11).map { String(letters[$0..<$0 + 11]) }
    }

    /// Chats read _ as the start of italics and swallow it, so the code has none.
    var text: String {
        let title = Data(name.utf8).base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: ".")
            .replacingOccurrences(of: "=", with: "")
        return "SOLOQLIST1/\(title)/\(ids.count)/\(ids.joined().replacingOccurrences(of: "_", with: "."))"
    }

    /// Opens on YouTube for anyone, without SoloQ. YouTube takes 50 songs in one address.
    var link: URL { URL(string: "https://www.youtube.com/watch_videos?video_ids=\(ids.prefix(50).joined(separator: ","))")! }
}

/// Whether pasted text is a YouTube or YouTube Music link. The core does the real parsing.
func isYouTubeLink(_ text: String) -> Bool {
    let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !text.isEmpty, !text.contains(where: \.isWhitespace),
          let url = URLComponents(string: text.lowercased().hasPrefix("http") ? text : "https://\(text)"), let host = url.host?.lowercased() else { return false }
    let known = ["youtube.com", "youtube-nocookie.com", "youtu.be"]
    return known.contains { host == $0 || host == "www.\($0)" || host == "m.\($0)" || host == "music.\($0)" } && (url.path.count > 1 || url.query != nil)
}
