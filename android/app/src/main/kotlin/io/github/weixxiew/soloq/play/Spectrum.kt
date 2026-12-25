package io.github.weixxiew.soloq

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import java.io.File
import kotlin.math.PI
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.log10
import kotlin.math.pow
import kotlin.math.sin

/** How loud the notes are during a song, read from its file once while it plays. For the rays around the cover. */
class Spectrum(file: File, scope: CoroutineScope) {
    @Volatile private var levels = ByteArray(0)
    @Volatile private var frames = 0
    private val work = scope.launch(Dispatchers.Default) {
        try {
            read(file) { ensureActive() }
        } catch (error: Exception) {
            if (error !is kotlinx.coroutines.CancellationException) log("No rays for ${file.name}", error)
        }
    }

    fun close() = work.cancel()

    /** Bands of the same musical width from deep to high, 0 to 1 each. False where the song hasn't been read yet. */
    fun bands(seconds: Double, into: FloatArray): Boolean {
        val at = (seconds * RATE).toInt()
        if (at < 0 || at >= frames) return false
        for (i in 0 until COUNT) into[i] = (levels[at * COUNT + i].toInt() and 255) / 255f
        return true
    }

    private fun read(file: File, check: () -> Unit) {
        val source = MediaExtractor()
        var codec: MediaCodec? = null
        try {
            source.setDataSource(file.path)
            val track = (0 until source.trackCount).first { source.getTrackFormat(it).getString(MediaFormat.KEY_MIME)!!.startsWith("audio/") }
            source.selectTrack(track)
            val format = source.getTrackFormat(track)
            codec = MediaCodec.createDecoderByType(format.getString(MediaFormat.KEY_MIME)!!).apply { configure(format, null, null, 0); start() }
            val info = MediaCodec.BufferInfo()
            var analysis: Analysis? = null
            var fed = false
            while (true) {
                check()
                if (!fed) {
                    val at = codec.dequeueInputBuffer(5000)
                    if (at >= 0) {
                        val size = source.readSampleData(codec.getInputBuffer(at)!!, 0)
                        fed = size < 0
                        if (fed) codec.queueInputBuffer(at, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                        else { codec.queueInputBuffer(at, 0, size, source.sampleTime, 0); source.advance() }
                    }
                }
                val at = codec.dequeueOutputBuffer(info, 5000)
                if (at < 0) continue
                if (info.size > 0) {
                    val output = codec.outputFormat
                    val analysed = analysis ?: Analysis(output.getInteger(MediaFormat.KEY_SAMPLE_RATE), output.getInteger(MediaFormat.KEY_CHANNEL_COUNT)).also { analysis = it }
                    val sound = codec.getOutputBuffer(at)!!.apply { position(info.offset); limit(info.offset + info.size) }.asShortBuffer()
                    analysed.add(sound)
                }
                codec.releaseOutputBuffer(at, false)
                if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) break
            }
        } finally {
            codec?.release()
            source.release()
        }
    }

    private inner class Analysis(rate: Int, private val channels: Int) {
        private val hop = rate / RATE.toDouble()
        private var sound = FloatArray(SIZE * 16)
        private var begin = -(SIZE / 2) // which sample of the song is first in `sound`; silence before the song
        private var length = SIZE / 2
        private val real = FloatArray(SIZE)
        private val imaginary = FloatArray(SIZE)
        private val edges = run {
            val width = rate / SIZE.toDouble()
            val step = (HIGH / LOW).pow(1.0 / COUNT)
            IntArray(COUNT * 2).also { edges ->
                for (i in 0 until COUNT) {
                    val first = minOf(SIZE / 2 - 1, (LOW * step.pow(i) / width).toInt())
                    edges[i * 2] = first
                    edges[i * 2 + 1] = minOf(SIZE / 2, maxOf(first + 1, ceil(LOW * step.pow(i + 1) / width).toInt()))
                }
            }
        }

        fun add(samples: java.nio.ShortBuffer) {
            val count = samples.remaining() / channels
            if (length + count > sound.size) sound = sound.copyOf((length + count) * 2)
            for (i in 0 until count) {
                var sum = 0f
                for (channel in 0 until channels) sum += samples.get()
                sound[length + i] = sum / channels / 32768f
            }
            length += count
            while (true) {
                val from = (frames * hop).toInt() - SIZE / 2 - begin
                if (from + SIZE > length) break
                analyse(from)
            }
            val done = minOf(length, maxOf(0, (frames * hop).toInt() - SIZE / 2 - begin))
            sound.copyInto(sound, 0, done, length)
            begin += done
            length -= done
        }

        private fun analyse(from: Int) {
            for (i in 0 until SIZE) { real[i] = sound[from + i] * window[i]; imaginary[i] = 0f }
            transform(real, imaginary)
            val at = frames * COUNT
            if (at + COUNT > levels.size) levels = levels.copyOf(maxOf(RATE * 60 * COUNT, levels.size * 2))
            for (i in 0 until COUNT) {
                var loudest = 0f
                for (k in edges[i * 2] until edges[i * 2 + 1]) loudest = maxOf(loudest, real[k] * real[k] + imaginary[k] * imaginary[k])
                // -100 to -30 dB become 0 to 1, as in a browser.
                val decibels = 10 * log10(maxOf(1e-12, loudest / (SIZE.toDouble() * SIZE)))
                val level = ((decibels + 100) / 70).coerceIn(0.0, 1.0)
                // High notes carry much less energy than deep ones, though they sound as loud.
                levels[at + i] = (minOf(1.0, level.pow(1.7) * (0.8 + 0.7 * i / COUNT)) * 255).toInt().toByte()
            }
            frames++
        }
    }

    companion object {
        const val COUNT = 46
        private const val RATE = 40 // looks per second
        private const val SIZE = 2048
        private const val LOW = 45.0
        private const val HIGH = 11000.0

        private val window = FloatArray(SIZE) { (0.42 - 0.5 * cos(2 * PI * it / SIZE) + 0.08 * cos(4 * PI * it / SIZE)).toFloat() }
        private val cosines = FloatArray(SIZE / 2) { cos(2 * PI * it / SIZE).toFloat() }
        private val sines = FloatArray(SIZE / 2) { -sin(2 * PI * it / SIZE).toFloat() }

        /** A fast Fourier transform in place. */
        private fun transform(real: FloatArray, imaginary: FloatArray) {
            var j = 0
            for (i in 1 until SIZE) {
                var bit = SIZE shr 1
                while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
                j = j xor bit
                if (i < j) {
                    real[i] = real[j].also { real[j] = real[i] }
                    imaginary[i] = imaginary[j].also { imaginary[j] = imaginary[i] }
                }
            }
            var length = 2
            while (length <= SIZE) {
                val half = length / 2
                val step = SIZE / length
                for (start in 0 until SIZE step length) for (k in 0 until half) {
                    val a = start + k
                    val b = a + half
                    val c = cosines[k * step]
                    val s = sines[k * step]
                    val r = real[b] * c - imaginary[b] * s
                    val i = real[b] * s + imaginary[b] * c
                    real[b] = real[a] - r
                    imaginary[b] = imaginary[a] - i
                    real[a] += r
                    imaginary[a] += i
                }
                length *= 2
            }
        }
    }
}
