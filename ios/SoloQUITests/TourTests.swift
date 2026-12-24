import XCTest

/// Goes through the whole app the way a user would, with a real SoloQ server (ios/ci/pc.py) as the computer.
final class TourTests: XCTestCase {
    private let app = XCUIApplication()

    override func setUp() { continueAfterFailure = false }

    @MainActor
    func testTour() throws {
        guard let link = ProcessInfo.processInfo.environment["SOLOQ_PAIR"] else { throw XCTSkip("There is no computer to copy from.") }
        app.launchArguments = ["-fresh"]
        app.launch()
        XCTAssertTrue(app.buttons["Scan code"].waitForExistence(timeout: 30))
        shot("01-connect")

        app.launchArguments = []
        app.open(URL(string: link)!)
        XCTAssertTrue(app.staticTexts["sync-done"].waitForExistence(timeout: 90), app.debugDescription)
        shot("02-home")

        app.tabBars.buttons["Library"].tap()
        pause(1)
        shot("03-library")
        app.staticTexts["Christmas"].firstMatch.tap()
        XCTAssertTrue(app.buttons["play"].waitForExistence(timeout: 10))
        pause(1)
        shot("04-playlist")
        app.buttons["play"].tap()
        XCTAssertTrue(app.buttons["mini-toggle"].waitForExistence(timeout: 10))
        pause(1)
        shot("05-mini-player")

        app.otherElements["mini-player"].firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.35, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["toggle"].waitForExistence(timeout: 10))
        pause(3)
        shot("06-song")
        let before = position()
        pause(4)
        XCTAssertGreaterThan(position(), before, "The song doesn't move on")

        app.buttons["lyrics"].tap()
        pause(6)
        shot("07-lyrics")
        pause(3)
        shot("08-lyrics-later")

        app.buttons["like"].tap()
        app.buttons["queue"].tap()
        XCTAssertTrue(app.buttons["Done"].waitForExistence(timeout: 10))
        pause(1)
        shot("09-queue")
        app.buttons["Done"].tap()
        pause(1)

        // With another app in front the music goes on.
        let heard = position()
        XCUIDevice.shared.press(.home)
        pause(6)
        app.activate()
        XCTAssertTrue(app.buttons["toggle"].waitForExistence(timeout: 10))
        XCTAssertGreaterThan(position(), heard + 4, "The music stopped in the background")

        // The last seconds of a song lead over to the next one.
        let title = app.staticTexts["song-title"].label
        app.buttons["next"].tap()
        pause(2)
        XCTAssertNotEqual(app.staticTexts["song-title"].label, title)
        XCTAssertLessThan(position(), min(40, heard)) // from its beginning; the machine may be slow
        shot("10-next-song")
        app.buttons["toggle"].tap()
        pause(2)
        shot("11-paused")
        let stopped = position()
        pause(2)
        XCTAssertEqual(position(), stopped)
        app.buttons["close-player"].tap()
        pause(1)

        app.tabBars.buttons["Search"].tap()
        app.searchFields.firstMatch.tap()
        app.typeText("fur eli")
        XCTAssertTrue(app.buttons.matching(identifier: "track").firstMatch.waitForExistence(timeout: 10))
        pause(1)
        shot("12-search")

        app.terminate() // everything is still here after a restart
        app.launch()
        XCTAssertTrue(app.buttons["mini-toggle"].waitForExistence(timeout: 20))
        app.tabBars.buttons["Settings"].tap()
        pause(1)
        shot("13-settings")
        app.swipeUp()
        app.swipeUp()
        pause(1)
        shot("15-settings-end")
        app.swipeDown()
        app.swipeDown()
        app.swipeDown()
        app.buttons["sync-now"].tap() // takes the heart to the computer
        app.buttons["Sakura"].tap()
        pause(2)
        app.tabBars.buttons["Home"].tap()
        XCTAssertTrue(app.staticTexts["sync-done"].waitForExistence(timeout: 60))
        shot("14-light")
        app.tabBars.buttons["Library"].tap()
        app.buttons["Albums"].tap()
        app.staticTexts["Piano Evening"].firstMatch.tap()
        XCTAssertTrue(app.buttons["play"].waitForExistence(timeout: 10))
        pause(1)
        shot("16-album")
        app.buttons["play"].tap()
        app.otherElements["mini-player"].firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.35, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["toggle"].waitForExistence(timeout: 10))
        pause(2)
        shot("17-light-song")
    }

    @MainActor
    private func position() -> Int {
        let parts = app.staticTexts["position"].label.split(separator: ":").compactMap { Int($0) }
        return parts.reduce(0) { $0 * 60 + $1 }
    }

    private func pause(_ seconds: TimeInterval) { Thread.sleep(forTimeInterval: seconds) }

    @MainActor
    private func shot(_ name: String) {
        guard let folder = ProcessInfo.processInfo.environment["SHOTS"] else { return }
        try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: "\(folder)/\(name).png"))
    }
}
