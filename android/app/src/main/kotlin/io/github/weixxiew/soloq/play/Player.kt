package io.github.weixxiew.soloq

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.net.Uri
import android.os.PowerManager
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.exoplayer.ExoPlayer
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job as Work
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import java.io.File
import kotlin.math.abs
import android.media.AudioAttributes as SystemAttributes
import androidx.media3.common.Player as Media

/** Plays the queue, also with the screen locked. [Front] shows it to the lock screen and headphones. */
class Player(private val context: Context, private val store: Store, private val prefs: Prefs, private val scope: CoroutineScope) {
    enum class Repeating { Off, All, One }

    @Serializable
    private class Saved(
        val queue: PlayQueue = PlayQueue(),
        val repeating: Repeating = Repeating.Off,
        val context: String = "",
        val position: Double = 0.0,
        /** Songs from YouTube in the queue. */
        val online: List<OnlineTrack> = emptyList(),
        val onlineIds: List<Int> = emptyList(),
    )

    var queue by mutableStateOf(PlayQueue())
        private set
    var playing by mutableStateOf(false)
        private set

    /** The sound is still on its way from YouTube. */
    var waiting by mutableStateOf(false)
        private set
    var repeating by mutableStateOf(Repeating.Off)
        private set

    /** What is being played from, for example a playlist's name. */
    var from by mutableStateOf("")
        private set
    var sleepAt by mutableStateOf<Long?>(null)
        private set
    var sleepAfterSong by mutableStateOf(false)
        private set
    var problem by mutableStateOf<String?>(null)

    /** Told whenever the lock screen has something new to show. */
    var changed: () -> Unit = {}

    private val decks = listOf(Deck(), Deck())
    private var deck = decks[0]
    private val other get() = decks.first { it !== deck }
    private var loaded = false
    private var fading: Work? = null
    private var timer: Work? = null
    private var loading: Work? = null
    private var heard = 0.0
    private var counted = false
    private var interrupted = false
    private var startAt = 0.0
    private var ahead: Int? = null
    private val clock = Clock()
    private var spectrum: Spectrum? = null

    init {
        runCatching { json.decodeFromString<Saved>(Disk.player.readText()) }.onSuccess {
            queue = it.queue
            repeating = it.repeating
            from = it.context
            startAt = it.position
            store.restore(it.online, it.onlineIds)
        }
        prepare()
    }

    val current: Track? get() = queue.current?.let { store.track(it.track) }
    val shuffled get() = queue.shuffled
    val upcoming get() = queue.upcoming.filter { store.playable(it.track) }
    val duration get() = (if (loaded) deck.duration else null) ?: current?.duration ?: 0.0
    val position get() = if (loaded) deck.position else startAt

    /** The position that is heard right now, running evenly. For everything that moves with the music. */
    val moment get() = if (loaded && playing) maxOf(0.0, clock.read(deck.position)) else position

    /** The notes of this moment. They are read from the file the first time somebody asks. */
    fun bands(into: FloatArray): Boolean {
        if (!loaded || !playing) return false
        val notes = spectrum ?: Spectrum(deck.file ?: return false, scope).also { spectrum = it }
        return notes.bands(moment, into)
    }

    // What the user does

    fun play(tracks: List<Track>, start: Track? = null, shuffle: Boolean = false, from: String) {
        val ids = tracks.map { it.id }.filter(store::playable)
        if (ids.isEmpty()) return
        val at = start?.let { ids.indexOf(it.id) }?.takeIf { it >= 0 } ?: if (shuffle) ids.indices.random() else 0
        queue = PlayQueue.of(ids, at, shuffle || (start != null && shuffled), queue)
        this.from = from
        load(play = true)
    }

    fun toggle() = if (playing) pause() else resume()

    fun resume() {
        if (current == null) return
        if (loaded) return begin()
        if (waiting) { playing = true; changed() } else load(play = true, at = startAt)
    }

    fun pause() {
        endFade()
        deck.pause()
        playing = false
        interrupted = false
        stopTimer()
        changed()
        save()
    }

    fun next() {
        val next = queue.advance(repeating != Repeating.Off, store::playable) ?: return stopAtEnd()
        queue = next
        load(play = true)
    }

    fun previous() {
        val before = if (position > 3) null else queue.goBack(store::playable)
        if (before == null) return seek(0.0)
        queue = before
        load(play = playing)
    }

    fun seek(seconds: Double) {
        val to = seconds.coerceIn(0.0, maxOf(0.0, duration - 0.3))
        endFade()
        if (loaded) deck.seek(to)
        startAt = to
        clock.reset()
        changed()
    }

    fun jump(entry: PlayQueue.Entry) {
        queue = queue.jump(entry.uid)
        load(play = true)
    }

    fun toggleShuffle() {
        queue = if (shuffled) queue.unshuffle() else queue.shuffle()
        save()
    }

    fun cycleRepeat() {
        repeating = Repeating.entries[(repeating.ordinal + 1) % 3]
        save()
    }

    fun playNext(tracks: List<Track>) = change { it.playNext(tracks.map { track -> track.id }) }
    fun add(tracks: List<Track>) = change { it.add(tracks.map { track -> track.id }) }
    fun remove(entry: PlayQueue.Entry) = change { it.remove(setOf(entry.uid)) }
    fun move(uid: Long, to: Long) = change { it.move(uid, to) }
    fun clearUpcoming() = change { it.clearUpcoming() }

    private fun change(work: (PlayQueue) -> PlayQueue) {
        val idle = queue.current == null
        queue = work(queue)
        if (idle && queue.current != null) load(play = true)
        save()
    }

    fun sleep(minutes: Int?) {
        sleepAfterSong = false
        sleepAt = minutes?.let { System.currentTimeMillis() + it * 60_000L }
    }

    fun sleepAtEndOfSong() {
        sleepAt = null
        sleepAfterSong = true
    }

    // Sound

    /** One from YouTube is only fetched when it is played: opening the app asks nobody for anything. */
    private fun prepare() {
        if (current?.let(store::file) != null) load(play = false, at = startAt)
    }

    private fun load(play: Boolean, at: Double = 0.0, fade: Double = 0.0) {
        endFade()
        loading?.cancel()
        loading = null
        waiting = false
        ahead = null
        val before = deck
        loaded = false
        spectrum?.close()
        spectrum = null
        startAt = at
        heard = 0.0
        counted = false
        clock.reset()
        val track = current
        if (track == null) {
            before.stop()
            playing = false
            stopTimer()
            return changed()
        }
        val file = store.file(track)
        if (file == null) {
            before.stop()
            playing = play
            stopTimer()
            if (play) fetch(track, at)
            changed()
            return save()
        }
        val soft = play && fade > 0 && before.exo.isPlaying
        if (soft) deck = other else before.stop()
        deck.open(file, at)
        loaded = true
        if (soft) {
            deck.volume = 0f
            begin()
            fade(before, deck, fade)
        } else if (play) begin()
        else {
            playing = false
            stopTimer()
        }
        changed()
        save()
    }

    private fun fade(out: Deck, into: Deck, seconds: Double) {
        fading = scope.launch {
            val steps = maxOf(1, (seconds * 25).toInt())
            for (step in 1..steps) {
                delay(40)
                into.volume = step / steps.toFloat()
                out.volume = 1 - step / steps.toFloat()
            }
            out.stop()
            fading = null
        }
    }

    private fun endFade() {
        if (fading == null) return
        fading?.cancel()
        fading = null
        other.stop()
        deck.volume = 1f
    }

    /** The whole song is fetched before it starts, which takes a second or two. */
    private fun fetch(track: Track, at: Double) {
        waiting = true
        loading = scope.launch {
            val awake = awake()
            try {
                store.fetch(track)
                loading = null
                load(play = playing, at = at)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                log("Not fetched", error)
                waiting = false
                playing = false
                loading = null
                problem = "“${track.title}” can't be played. ${error.message.orEmpty()}"
                changed()
            } finally {
                if (awake.isHeld) awake.release()
            }
        }
        scope.launch { store.findColor(track) }
    }

    /** Between two songs nothing else keeps the phone from falling asleep. */
    private fun awake() = context.getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SoloQ:fetch").apply { acquire(90_000) }

    /** The next song from YouTube is fetched while this one plays, so that it follows without a gap. */
    private fun lookAhead() {
        val id = queue.following(store::playable) ?: return
        val next = store.track(id) ?: return
        if (id == ahead) return
        ahead = id
        if (store.file(next) == null) scope.launch {
            quietly { store.fetch(next) }
            store.findColor(next)
        }
    }

    /** The file of this song has changed. */
    fun refresh(id: Int) {
        if (current?.id == id && loaded) load(play = playing, at = position)
    }

    private fun begin() {
        if (!focus()) {
            problem = "Another app is using the sound. Try again when it has finished."
            playing = false
            return changed()
        }
        deck.play()
        playing = true
        interrupted = false
        clock.reset()
        startTimer()
        PlaybackService.connect(context)
        changed()
    }

    private fun startTimer() {
        if (timer?.isActive == true) return
        timer = scope.launch {
            while (true) {
                delay(250)
                tick()
            }
        }
    }

    private fun stopTimer() {
        timer?.cancel()
        timer = null
    }

    private fun tick() {
        val track = current ?: return
        if (!playing || !loaded) return
        heard += 0.25
        if (heard >= 3) lookAhead()
        val length = deck.duration ?: return
        if (!counted && heard >= minOf(30.0, length / 2)) {
            counted = true
            store.played(track.id)
        }
        if (sleepAt?.let { it <= System.currentTimeMillis() } == true) {
            sleep(null)
            return pause()
        }
        val fade = prefs.crossfade.toDouble()
        val left = length - deck.position
        if (fade > 0 && left <= fade && left > 0.5 && length > fade * 3 && repeating != Repeating.One && !sleepAfterSong && fading == null) {
            val next = queue.following(store::playable)?.let(store::track) ?: return
            if (store.file(next) == null) return
            queue = queue.advance(playable = store::playable) ?: return
            load(play = true, fade = left)
        }
    }

    private fun finished() {
        if (sleepAfterSong) {
            sleepAfterSong = false
            queue = queue.advance(repeating != Repeating.Off, store::playable) ?: return stopAtEnd()
            load(play = false)
        } else if (repeating == Repeating.One) load(play = true)
        else next()
    }

    /** The queue is over: back to its first song, paused. */
    private fun stopAtEnd() {
        queue = queue.rewind(store::playable) ?: queue
        load(play = false)
    }

    /** Songs were removed or arrived; the current one may be gone. */
    fun libraryChanged() {
        val entry = queue.current ?: return
        if (!store.playable(entry.track)) {
            endFade()
            loading?.cancel()
            loading = null
            waiting = false
            deck.stop()
            loaded = false
            spectrum?.close()
            spectrum = null
            playing = false
            stopTimer()
            queue = PlayQueue()
            changed()
            save()
        } else if (!loaded && !waiting) prepare()
    }

    fun save() {
        val ids = queue.entries.map { it.track }.filter { it < 0 && store.song(it) != null }.distinct()
        val state = Saved(queue, repeating, from, position, ids.mapNotNull(store::song), ids)
        runCatching { Disk.write(Disk.player, json.encodeToString(Saved.serializer(), state)) }
    }

    // Other apps, calls and headphones

    private val audio = context.getSystemService(AudioManager::class.java)
    private val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
        .setAudioAttributes(SystemAttributes.Builder().setUsage(SystemAttributes.USAGE_MEDIA).setContentType(SystemAttributes.CONTENT_TYPE_MUSIC).build())
        .setOnAudioFocusChangeListener { change ->
            when (change) {
                AudioManager.AUDIOFOCUS_LOSS -> { focused = false; if (playing) pause() }
                AudioManager.AUDIOFOCUS_LOSS_TRANSIENT -> if (playing) { pause(); interrupted = true }
                AudioManager.AUDIOFOCUS_GAIN -> { focused = true; if (interrupted) resume() }
            }
        }.build()
    private var focused = false

    private fun focus(): Boolean {
        if (!focused) focused = audio.requestAudioFocus(request) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED
        return focused
    }

    init {
        context.registerReceiver(object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) { if (playing) pause() } // headphones pulled out
        }, IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY))
    }

    /** One of the two that make the crossfade. */
    private inner class Deck {
        var file: File? = null
            private set
        val exo: ExoPlayer = ExoPlayer.Builder(context)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), false)
            .setWakeMode(C.WAKE_MODE_LOCAL).build()

        init {
            exo.addListener(object : Media.Listener {
                override fun onPlaybackStateChanged(state: Int) {
                    if (state == Media.STATE_READY) { clock.reset(); if (deck === this@Deck) changed() }
                    if (state == Media.STATE_ENDED && deck === this@Deck && loaded) finished()
                }

                override fun onPlayerError(error: PlaybackException) {
                    if (deck !== this@Deck) return
                    log("Can't play ${file?.name}", error)
                    loaded = false
                    playing = false
                    stopTimer()
                    problem = "“${current?.title.orEmpty()}” can't be played. Delete it and download it again."
                    changed()
                }
            })
        }

        val duration get() = exo.duration.takeIf { it != C.TIME_UNSET && it > 0 }?.let { it / 1000.0 }
        val position get() = exo.currentPosition / 1000.0
        var volume by exo::volume

        fun open(file: File, at: Double) {
            this.file = file
            volume = 1f
            exo.setMediaItem(MediaItem.fromUri(Uri.fromFile(file)), (at * 1000).toLong())
            exo.prepare()
        }

        fun play() = exo.play()
        fun pause() = exo.pause()
        fun seek(seconds: Double) = exo.seekTo((seconds * 1000).toLong())
        fun stop() {
            exo.pause()
            exo.stop()
            exo.clearMediaItems()
        }
    }

    /** The position of the sound jumps in small steps. This runs evenly between them. */
    private class Clock {
        private var anchor: Pair<Double, Double>? = null

        fun reset() { anchor = null }

        fun read(position: Double): Double {
            val now = System.nanoTime() / 1e9
            anchor?.let { (at, since) ->
                val expected = at + now - since
                val off = position - expected
                if (abs(off) < 0.12) {
                    anchor = expected + off * 0.02 to now // drifts towards the truth unnoticed
                    return expected
                }
            }
            anchor = position to now
            return position
        }
    }
}
