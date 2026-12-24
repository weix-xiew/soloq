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
        XCTAssertTrue(app.buttons["find-music"].waitForExistence(timeout: 60), "The core didn't start")
        shot("01-welcome")
        app.buttons["from-computer"].tap()
        XCTAssertTrue(app.buttons["Scan code"].waitForExistence(timeout: 10))
        pause(1)
        shot("01b-connect")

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
        XCTAssertTrue(app.descendants(matching: .any)["lyrics-page"].waitForExistence(timeout: 15), "The lyrics didn't open")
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
        pause(1)
        shot("15-settings-end")
        reveal(app.buttons["sync-now"]) // takes the heart to the computer
        app.buttons["sync-now"].tap()
        for _ in 0..<4 { app.swipeDown() }
        app.buttons["look"].firstMatch.tap()
        XCTAssertTrue(app.buttons["Sakura"].waitForExistence(timeout: 10))
        pause(1)
        shot("18-look")
        app.swipeUp()
        pause(1)
        shot("19-look-more")
        app.swipeDown()
        app.swipeDown()
        app.buttons["own-look"].tap()
        XCTAssertTrue(app.buttons["Save"].waitForExistence(timeout: 10))
        pause(1)
        shot("20-own-look")
        app.buttons["Cancel"].firstMatch.tap()
        pause(1)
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
        app.buttons["close-player"].tap()
        pause(1)
        try playlists()
        online()
    }

    /// A playlist made on the phone: created, filled, renamed, shared and deleted.
    @MainActor
    private func playlists() throws {
        back()
        app.buttons["Playlists"].firstMatch.tap()
        app.buttons["new-playlist"].tap()
        XCTAssertTrue(app.textFields["playlist-name"].waitForExistence(timeout: 10))
        app.textFields["playlist-name"].tap()
        app.typeText("Road trip")
        app.buttons["sheet-done"].tap()
        let row = app.staticTexts["Road trip"].firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 10))
        pause(3) // the message at the top goes away
        app.buttons["Songs"].firstMatch.tap()
        for _ in 0..<2 {
            let song = app.buttons.matching(identifier: "track").element(boundBy: 1)
            XCTAssertTrue(song.waitForExistence(timeout: 10))
            song.press(forDuration: 1.2)
            XCTAssertTrue(app.buttons["Add to playlist"].waitForExistence(timeout: 10))
            shot("21-song-menu")
            app.buttons["Add to playlist"].tap()
            XCTAssertTrue(app.staticTexts["Road trip"].waitForExistence(timeout: 10))
            pause(1)
            shot("22-add-to-playlist")
            app.staticTexts["Road trip"].firstMatch.tap()
            pause(4)
        }
        app.buttons["Playlists"].firstMatch.tap()
        row.tap()
        XCTAssertTrue(app.buttons["track"].firstMatch.waitForExistence(timeout: 10), "The song isn't in the new playlist")
        app.buttons["playlist-options"].tap()
        XCTAssertTrue(app.buttons["Edit playlist"].waitForExistence(timeout: 10))
        pause(1)
        shot("23-playlist-options")
        app.buttons["Edit playlist"].tap()
        XCTAssertTrue(app.buttons["sheet-done"].waitForExistence(timeout: 10))
        pause(1)
        shot("24-edit-playlist")
        app.buttons["Cancel"].firstMatch.tap()
        pause(1)
        app.buttons["playlist-options"].tap()
        app.buttons["Delete playlist"].tap()
        app.alerts.buttons["Delete"].tap()
        pause(2)
        XCTAssertEqual(app.state, .runningForeground)
        XCTAssertFalse(row.exists)
    }

    /// YouTube may refuse GitHub's computers. Then the pages have to say so, and the rest is left out.
    @MainActor
    private func online() {
        app.tabBars.buttons["Search"].tap()
        pause(1)
        let field = app.searchFields.firstMatch
        field.tap()
        if app.buttons["Clear text"].exists { app.buttons["Clear text"].tap() }
        app.typeText("musopen beethoven\n")
        guard app.staticTexts["Albums"].waitForExistence(timeout: 30) || app.staticTexts["Artists"].exists else {
            print("YOUTUBE tour: no results")
            shot("30-online-refused")
            return
        }
        pause(3)
        shot("30-online-search")
        let song = app.buttons.matching(identifier: "track").firstMatch
        song.tap()
        let started = Date()
        while app.buttons["mini-toggle"].label != "Pause" || app.activityIndicators.firstMatch.exists, -started.timeIntervalSinceNow < 30 {
            if app.alerts.buttons["OK"].exists {
                print("YOUTUBE tour: refused to play")
                shot("31-refused")
                app.alerts.buttons["OK"].tap()
                break
            }
            pause(0.5)
        }
        print("YOUTUBE tour: playing after \(-started.timeIntervalSinceNow) s")
        shot("31-online-mini")
        app.otherElements["mini-player"].firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.35, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["toggle"].waitForExistence(timeout: 10))
        pause(6)
        print("YOUTUBE tour: position \(position())")
        shot("32-online-song")
        app.buttons["close-player"].tap()
        pause(1)
        song.swipeLeft()
        if app.buttons["Download"].firstMatch.waitForExistence(timeout: 5) {
            app.buttons["Download"].firstMatch.tap()
            if app.alerts.buttons["I understand"].waitForExistence(timeout: 5) {
                shot("33-rights")
                app.alerts.buttons["I understand"].tap()
            }
            pause(3)
            app.tabBars.buttons["Library"].tap()
            app.staticTexts["Downloads"].firstMatch.tap()
            pause(1)
            shot("34-downloads")
            print("YOUTUBE tour: downloaded \(app.otherElements["job-done"].waitForExistence(timeout: 60))")
            shot("35-downloaded")
        }
        app.tabBars.buttons["Search"].tap()
        app.swipeUp()
        app.swipeUp()
        pause(1)
        shot("36-online-more")
        app.tabBars.buttons["Home"].tap()
        pause(3)
        shot("37-home-recommended")
    }

    @MainActor
    private func back() { app.navigationBars.buttons.element(boundBy: 0).tap() }

    @MainActor
    private func reveal(_ element: XCUIElement) {
        for _ in 0..<6 where !(element.exists && element.isHittable) { app.swipeUp() }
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
