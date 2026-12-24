import Foundation

/// A song of the library, or one from YouTube: those have ids below zero and a web address as their cover.
struct Track: Codable, Identifiable, Hashable {
    var id: Int
    var videoId: String
    var title: String
    var artist: String
    var artistIds: [Int] = []
    var albumId: Int?
    var trackNo: Int?
    var duration: Double
    var size = 0
    var cover: String?
    var color: String?
    var added = 0
    var liked: Int?
    var plays = 0
    var lastPlayed: Int?
    var missing: Bool?

    var online: Bool { id < 0 }
}

struct Album: Codable, Identifiable, Hashable {
    let id: Int
    let title: String
    let artist: String
    let year: Int?
    let cover: String?
    let color: String?
    var ytId: String?
}

struct Artist: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let image: String?
    var ytId: String?
}

struct Playlist: Codable, Identifiable, Hashable {
    let id: Int
    var name: String
    var cover: String?
    var color: String?
    var sourceId: String?
    var trackIds: [Int]
}

struct Job: Codable, Identifiable, Hashable {
    let id: Int
    let videoId: String
    let title: String
    let artist: String?
    let thumb: String?
    let status: String
    let progress: Double?
    let speed: Double?
    let error: String?
    let trackId: Int?

    /// On its way, or waiting for it.
    var active: Bool { ["queued", "resolving", "downloading", "converting"].contains(status) }
    var finished: Bool { status == "done" || status == "duplicate" }
}

// MARK: - From YouTube Music

struct Reference: Codable, Hashable {
    let name: String
    let id: String?
}

struct OnlineTrack: Codable, Hashable {
    let videoId: String?
    let title: String
    let artists: [Reference]
    let album: Reference?
    let duration: Double?
    let thumb: String?
    let available: Bool
    var explicit: Bool?
    var year: Int?
    var trackNo: Int?

    var artist: String { artists.map(\.name).joined(separator: ", ") }
}

struct OnlineAlbum: Codable, Hashable {
    let id: String?
    let title: String
    let artists: [Reference]
    let year: Int?
    let type: String?
    let thumb: String?
}

struct OnlineArtist: Codable, Hashable {
    let id: String?
    let name: String
    let thumb: String?
    let subtitle: String?
}

struct OnlinePlaylist: Codable, Hashable {
    let id: String?
    let title: String
    let author: String?
    let count: Int?
    let thumb: String?
}

struct Found: Codable {
    var songs: [OnlineTrack] = []
    var artists: [OnlineArtist] = []
    var albums: [OnlineAlbum] = []
    var playlists: [OnlinePlaylist] = []

    var isEmpty: Bool { songs.isEmpty && artists.isEmpty && albums.isEmpty && playlists.isEmpty }
}

struct ArtistPage: Codable {
    let name: String
    let thumb: String?
    let subtitle: String?
    let songs: [OnlineTrack]
    let albums: [OnlineAlbum]
    let singles: [OnlineAlbum]
}

/// An album or a playlist.
struct OnlineList: Codable {
    let title: String
    var artists: [Reference]?
    var author: String?
    var year: Int?
    var type: String?
    let thumb: String?
    let tracks: [OnlineTrack]
}

struct Suggested: Codable {
    var tracks: [OnlineTrack] = []
}

// MARK: - For the computer

/// What happened here and the computer doesn't know yet. The computer counts a `batch` only once.
struct Changes: Codable, Equatable {
    struct Listen: Codable, Equatable {
        let video: String
        let at: Int
    }

    var batch = UUID().uuidString
    var likes: [String: Bool] = [:]
    var plays: [Listen] = []

    var isEmpty: Bool { likes.isEmpty && plays.isEmpty }
}

/// Lyrics as the core sends them. A line is `[start, text, end, [[start, word]]]`; what isn't known is null.
struct Lyrics: Codable {
    let synced: Bool
    let lines: [Line]
    let source: String?
    /// Every word has a time of its own.
    var exact: Bool?

    var isEmpty: Bool { !lines.contains { !$0.text.isEmpty } }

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
