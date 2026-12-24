import Accelerate
import AVFoundation

/// How loud the notes are at a moment of the song, read from its file. For the rays around the cover.
final class Spectrum {
    static let count = 46
    private static let size = 2048
    private static let low = 45.0, high = 11000.0

    private let file: AVAudioFile
    private let buffer: AVAudioPCMBuffer
    private let transform: vDSP.FFT<DSPSplitComplex>
    private let window = vDSP.window(ofType: Float.self, usingSequence: .blackman, count: size, isHalfWindow: false)

    init?(_ url: URL) {
        guard let file = try? AVAudioFile(forReading: url),
              let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: AVAudioFrameCount(Spectrum.size)),
              let transform = vDSP.FFT(log2n: 11, radix: .radix2, ofType: DSPSplitComplex.self) else { return nil }
        (self.file, self.buffer, self.transform) = (file, buffer, transform)
    }

    /// Bands of the same musical width from deep to high, 0 to 1 each.
    func bands(at seconds: Double) -> [Double]? {
        let rate = file.processingFormat.sampleRate, size = Spectrum.size
        let from = AVAudioFramePosition(max(0, seconds) * rate) - AVAudioFramePosition(size / 2)
        guard from >= 0, from + AVAudioFramePosition(size) < file.length else { return nil }
        file.framePosition = from
        guard (try? file.read(into: buffer, frameCount: AVAudioFrameCount(size))) != nil,
              Int(buffer.frameLength) == size, let sound = buffer.floatChannelData else { return nil }

        var samples = [Float](repeating: 0, count: size)
        let channels = Int(buffer.format.channelCount)
        for channel in 0..<channels {
            vDSP.add(samples, UnsafeBufferPointer(start: sound[channel], count: size), result: &samples)
        }
        vDSP.multiply(1 / Float(channels), samples, result: &samples)
        vDSP.multiply(samples, window, result: &samples)

        let half = size / 2
        var power = [Float](repeating: 0, count: half)
        var real = [Float](repeating: 0, count: half), imaginary = real
        real.withUnsafeMutableBufferPointer { real in
            imaginary.withUnsafeMutableBufferPointer { imaginary in
                var split = DSPSplitComplex(realp: real.baseAddress!, imagp: imaginary.baseAddress!)
                samples.withUnsafeBytes { bytes in
                    vDSP_ctoz(bytes.bindMemory(to: DSPComplex.self).baseAddress!, 2, &split, 1, vDSP_Length(half))
                }
                transform.forward(input: split, output: &split)
                split.imagp[0] = 0
                vDSP_zvmags(&split, 1, &power, 1, vDSP_Length(half))
            }
        }

        let width = rate / Double(size), step = pow(Spectrum.high / Spectrum.low, 1 / Double(Spectrum.count))
        return (0..<Spectrum.count).map { i in
            let first = min(half - 1, Int(Spectrum.low * pow(step, Double(i)) / width))
            let end = min(half, max(first + 1, Int((Spectrum.low * pow(step, Double(i + 1)) / width).rounded(.up))))
            let loudest = Double(power[first..<end].max() ?? 0)
            // vDSP doubles the result; after that, -100 to -30 dB become 0 to 1, as in a browser.
            let decibels = 10 * log10(max(1e-12, loudest / 4 / Double(size * size)))
            let level = min(1, max(0, (decibels + 100) / 70))
            // High notes carry much less energy than deep ones, though they sound as loud.
            return min(1, pow(level, 1.7) * (0.8 + 0.7 * Double(i) / Double(Spectrum.count)))
        }
    }
}
