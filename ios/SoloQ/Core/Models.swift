import Foundation

struct Track: Codable, Identifiable, Hashable {
    let id: Int
    let videoId: String
    let title: String
    let artist: String
    let artistIds: [Int]
    let albumId: Int?
    let trackNo: Int?
    let duration: Double
    let size: Int
    let cover: String?
    let color: String?
    let added: Int
    var liked: Int?
    var plays: Int
    var lastPlayed: Int?
}

struct Album: Codable, Identifiable, Hashable {
    let id: Int
    let title: String
    let artist: String
    let year: Int?
    let cover: String?
    let color: String?
}

struct Artist: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let image: String?
}

struct Playlist: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let cover: String?
    let color: String?
    let trackIds: [Int]
}

/// What the computer answers to `/phone/library`.
struct Snapshot: Codable {
    let library: String
    let name: String
    let hosts: [String]
    let port: Int
    var tracks: [Track]
    let albums: [Album]
    let artists: [Artist]
    let playlists: [Playlist]
}

/// What happened here and the computer doesn't know yet. The computer counts a `batch` only once.
struct Changes: Codable, Equatable {
    var batch = UUID().uuidString
    var likes: [Int: Bool] = [:]
    var plays: [[Int]] = []

    var isEmpty: Bool { likes.isEmpty && plays.isEmpty }
}

/// Lyrics as the computer sends them. A line is `[start, text, end, [[start, word]]]`; what isn't known is null.
struct Lyrics: Codable {
    let synced: Bool
    let lines: [Line]
    let source: String?

    struct Line: Codable, Equatable {
        var start: Double?
        var text: String
        var end: Double?
        var words: [Word]?

        init(start: Double?, text: String, end: Double? = nil, words: [Word]? = nil) {
            (self.start, self.text, self.end, self.words) = (start, text, end, words)
        }

        init(from decoder: Decoder) throws {
            var list = try decoder.unkeyedContainer()
            start = try list.decodeIfPresent(Double.self)
            text = try list.decodeIfPresent(String.self) ?? ""
            end = try list.decodeIfPresent(Double.self)
            words = try list.decodeIfPresent([Word].self)
        }

        func encode(to encoder: Encoder) throws {
            var list = encoder.unkeyedContainer()
            try list.encode(start)
            try list.encode(text)
            try list.encode(end)
            try list.encode(words)
        }
    }

    struct Word: Codable, Equatable {
        var start: Double
        var text: String

        init(start: Double, text: String) {
            (self.start, self.text) = (start, text)
        }

        init(from decoder: Decoder) throws {
            var list = try decoder.unkeyedContainer()
            start = try list.decode(Double.self)
            text = try list.decode(String.self)
        }

        func encode(to encoder: Encoder) throws {
            var list = encoder.unkeyedContainer()
            try list.encode(start)
            try list.encode(text)
        }
    }
}
