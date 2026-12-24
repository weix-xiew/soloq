import AVFoundation
import XCTest
@testable import SoloQ

/// SoloQ's core, the same one as on the computer, running inside the app.
@MainActor
final class CoreTests: XCTestCase {
    private struct All: Decodable {
        let library: Store.Library
        let playlists: [Playlist]
    }

    func testPlaylists() async throws {
        let made: Playlist = try await Engine.ask("POST", "/api/playlists", json: ["name": "Večer"])
        let all: All = try await Engine.get("/api/bootstrap")
        XCTAssertTrue(all.playlists.contains { $0.id == made.id && $0.name == "Večer" })
        try await Engine.send("DELETE", "/api/playlists/\(made.id)")
    }

    func testRefusalsAreExplained() async throws {
        do {
            try await Engine.send("PATCH", "/api/playlists/999999", json: ["name": "x"])
            XCTFail("This playlist doesn't exist")
        } catch let problem as Engine.Problem {
            XCTAssertEqual(problem.error, "not_found")
            XCTAssertFalse(problem.message.isEmpty)
        }
        XCTAssertThrowsError(try PythonHost.call("nothing", with: Data()))
        XCTAssertThrowsError(try PythonHost.call("request", with: Data("nonsense".utf8)))
    }

    /// joined.m4a was cut the way YouTube does it and put together by soloq/services/mp4.py.
    func testApplePlaysWhatTheCoreDownloads() throws {
        let file = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "joined", withExtension: "m4a"))
        let player = try AVAudioPlayer(contentsOf: file)
        XCTAssertEqual(player.duration, 5, accuracy: 0.06)
        player.currentTime = 4
        XCTAssertTrue(player.play())
        let sound = try AVAudioFile(forReading: file)
        XCTAssertEqual(Double(sound.length) / sound.fileFormat.sampleRate, 5, accuracy: 0.06)
    }

    /// Someone who had version 1.6 keeps everything, without a network and without copying again.
    func testTheOldLibraryIsTakenOver() async throws {
        let music = Disk.root.appending(path: "music")
        try FileManager.default.createDirectory(at: music, withIntermediateDirectories: true)
        let song = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "joined", withExtension: "m4a"))
        try? FileManager.default.removeItem(at: music.appending(path: "7.mp3"))
        try FileManager.default.copyItem(at: song, to: music.appending(path: "7.mp3"))
        let old = """
        {"snapshot": {"library": "old", "name": "PC", "hosts": ["127.0.0.1"], "port": 5, "tracks": [
            {"id": 7, "videoId": "oldsong0007", "title": "Old song", "artist": "Somebody", "artistIds": [2], "duration": 5, "size": 9, "added": 1000, "liked": 5, "plays": 3},
            {"id": 8, "videoId": "oldsong0008", "title": "Never arrived", "artist": "Somebody", "artistIds": [2], "duration": 5, "size": 9, "added": 1001, "plays": 0}
        ], "albums": [], "artists": [{"id": 2, "name": "Somebody"}], "playlists": [{"id": 4, "name": "From before", "trackIds": [8, 7]}]},
        "files": {"7": 9}, "changes": {"batch": "b", "likes": {"7": true}, "plays": [[7, 2000]]}, "rests": false}
        """
        try Data(old.utf8).write(to: Disk.root.appending(path: "library.json"))
        let store = Store()
        try await OldLibrary.takeOver(store)
        try await store.reload()
        let track = try XCTUnwrap(store.owned("oldsong0007"))
        XCTAssertEqual(track.plays, 3)
        XCTAssertNotNil(track.liked)
        XCTAssertNil(store.owned("oldsong0008"))
        XCTAssertNotNil(try AVAudioPlayer(contentsOf: XCTUnwrap(store.file(track))))
        XCTAssertEqual(store.tracks(of: try XCTUnwrap(store.playlists.first { $0.name == "From before" })).map(\.id), [track.id])
        XCTAssertEqual(store.changes.likes["oldsong0007"], true)
        XCTAssertFalse(Disk.exists(Disk.root.appending(path: "library.json")))
        try await store.delete([track.id])
    }

    /// Songs that aren't in the library: the first is fetched when it is played, the next one while it plays.
    func testListeningWithoutDownloading() async throws {
        let sound = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "joined", withExtension: "m4a"))
        let cache = Disk.core.appending(path: "cache/listen")
        let ids = ["onlinesong1", "onlinesong2"]
        for id in ids { // as if they had been listened to before, so that YouTube isn't needed
            let file = cache.appending(path: "\(id).m4a")
            try? FileManager.default.removeItem(at: file)
            try FileManager.default.copyItem(at: sound, to: file)
        }
        let store = Store(), player = Player(store, Prefs())
        let songs = ids.map { OnlineTrack(videoId: $0, title: $0, artists: [.init(name: "Somebody", id: nil)], album: nil, duration: 5, thumb: nil, available: true) }
        let tracks = store.tracks(store.adopt(songs))
        XCTAssertNil(store.file(tracks[0]))
        player.play(tracks, start: tracks[0], from: "Test")
        XCTAssertTrue(player.waiting)
        for _ in 0..<50 where player.waiting { try await Task.sleep(for: .milliseconds(100)) }
        XCTAssertFalse(player.waiting)
        XCTAssertNil(player.problem)
        XCTAssertTrue(player.playing)
        try await Task.sleep(for: .seconds(1.5))
        XCTAssertGreaterThan(player.position, 0.5)
        for _ in 0..<80 where player.current?.videoId == ids[0] { try await Task.sleep(for: .milliseconds(100)) }
        XCTAssertEqual(player.current?.videoId, ids[1])
        XCTAssertTrue(player.playing)
        player.save()
        let again = Store(), later = Player(again, Prefs()) // after a restart: the same song, paused, and nobody is asked
        XCTAssertEqual(later.current?.videoId, ids[1])
        XCTAssertFalse(later.playing)
        player.pause()
        player.clearUpcoming()
        try? FileManager.default.removeItem(at: Disk.player)
    }

    /// YouTube often refuses the computers of GitHub, so this only says what it answered. It must not be a crash of ours.
    func testYouTube() async throws {
        var began = Date()
        do {
            let found: Found = try await Engine.get("/api/yt/search", ["q": "musopen moonlight sonata & more", "type": "songs"])
            print("YOUTUBE search \(String(format: "%.1f s", -began.timeIntervalSinceNow)) \(found.songs.count) songs")
            let store = Store(), id = try XCTUnwrap(store.adopt(found.songs).first)
            began = Date()
            let file = try await store.fetch(XCTUnwrap(store.track(id)))
            print("YOUTUBE listen \(String(format: "%.1f s", -began.timeIntervalSinceNow)) \(try AVAudioPlayer(contentsOf: file).duration) s of music")
        } catch let problem as Engine.Problem {
            print("YOUTUBE refused: \(problem.message)")
            XCTAssertNotEqual(problem.error, "internal")
        }
    }

    /// The same words as web/src/lib/share.js makes.
    func testShareCodes() throws {
        let code = ShareCode(name: "Večer? ÿ_", ids: ["a_b-c_d-e_f", "12345678901"])
        XCTAssertEqual(code.text, "SOLOQLIST1/VmXEjWVyPyDDv18/2/a.b-c.d-e.f12345678901")
        let read = try XCTUnwrap(ShareCode(in: "look: \(code.text) !"))
        XCTAssertEqual(read.name, code.name)
        XCTAssertEqual(read.ids, code.ids)
        XCTAssertEqual(ShareCode(in: String(code.text.dropLast()))?.ids, [])
        XCTAssertNil(ShareCode(in: "hello"))
        XCTAssertTrue(isYouTubeLink("youtu.be/a_b-c_d-e_f"))
        XCTAssertFalse(isYouTubeLink("youtube.example.com/x"))
    }
}
