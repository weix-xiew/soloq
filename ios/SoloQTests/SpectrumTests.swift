import AVFoundation
import XCTest
@testable import SoloQ

final class SpectrumTests: XCTestCase {
    func testDeepAndHighNotes() throws {
        let deep = try loudest(110), high = try loudest(4000)
        XCTAssertLessThan(deep, 12)
        XCTAssertGreaterThan(high, 32)
    }

    private func loudest(_ hertz: Double) throws -> Int {
        let url = URL.temporaryDirectory.appending(path: "\(UUID()).wav")
        let format = AVAudioFormat(standardFormatWithSampleRate: 44100, channels: 2)!
        let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 44100)!
        buffer.frameLength = 44100
        for channel in 0..<2 { for i in 0..<44100 { buffer.floatChannelData![channel][i] = Float(sin(Double(i) * hertz * 2 * .pi / 44100)) * 0.5 } }
        do { try AVAudioFile(forWriting: url, settings: format.settings).write(from: buffer) }
        let bands = try XCTUnwrap(Spectrum(url)?.bands(at: 0.5))
        XCTAssertEqual(bands.count, Spectrum.count)
        XCTAssertTrue(bands.allSatisfy { (0...1).contains($0) })
        let most = bands.max()!
        XCTAssertGreaterThan(most, 0.5)
        return bands.firstIndex(of: most)!
    }
}
