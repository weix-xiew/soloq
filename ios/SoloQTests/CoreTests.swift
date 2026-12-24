import AVFoundation
import XCTest
@testable import SoloQ

/// SoloQ's core, the same one as on the computer, running inside the app.
final class CoreTests: XCTestCase {
    override class func setUp() {
        let folder = FileManager.default.temporaryDirectory.appending(path: "core-\(UUID().uuidString)")
        XCTAssertNoThrow(try PythonHost.call("start", with: Data(folder.path.utf8)))
    }

    private func ask(_ method: String, _ path: String, _ body: String = "") throws -> (status: Int, body: Data) {
        let head = try JSONEncoder().encode(["method": method, "path": path])
        let answer = try PythonHost.call("request", with: head + Data("\n".utf8) + Data(body.utf8))
        let end = try XCTUnwrap(answer.firstIndex(of: 10))
        let info = try XCTUnwrap(JSONSerialization.jsonObject(with: answer[..<end]) as? [String: Any])
        return (try XCTUnwrap(info["status"] as? Int), Data(answer[(end + 1)...]))
    }

    func testLibrary() throws {
        XCTAssertEqual(try ask("GET", "/api/bootstrap").status, 200)
        XCTAssertEqual(try ask("POST", "/api/playlists", #"{"name": "Večer"}"#).status, 200)
        XCTAssertTrue(String(decoding: try ask("GET", "/api/bootstrap").body, as: UTF8.self).contains("Večer"))
    }

    func testMistakesDoNotEndTheApp() {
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

    /// YouTube often refuses the computers of GitHub, so this only says what it answered. It must not be a crash of ours.
    func testYouTube() throws {
        for (method, path) in [("GET", "/api/yt/search?q=beethoven%20ode%20to%20joy&type=songs"), ("GET", "/api/yt/suggest?q=beeth"), ("POST", "/api/yt/stream/dQw4w9WgXcQ")] {
            let began = Date(), answer = try ask(method, path)
            print("YOUTUBE \(path) \(answer.status) \(String(format: "%.1f s", -began.timeIntervalSinceNow)) \(String(decoding: answer.body.prefix(300), as: UTF8.self))")
            XCTAssertNotEqual(answer.status, 500)
        }
    }
}
