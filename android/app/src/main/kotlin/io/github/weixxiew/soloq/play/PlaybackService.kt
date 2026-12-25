package io.github.weixxiew.soloq

import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Looper
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.SimpleBasePlayer
import androidx.media3.session.DefaultMediaNotificationProvider
import androidx.media3.session.MediaController
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture

/** Keeps the music playing when the app isn't open, with the controls Android shows for it. */
class PlaybackService : MediaSessionService() {
    private var session: MediaSession? = null

    override fun onCreate() {
        super.onCreate()
        setMediaNotificationProvider(DefaultMediaNotificationProvider(this).apply { setSmallIcon(R.drawable.ic_note) })
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        session = MediaSession.Builder(this, app.front).setSessionActivity(open).build()
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo) = session

    /** The app was swiped away: music goes on, silence ends everything. */
    override fun onTaskRemoved(rootIntent: Intent?) {
        app.player.save()
        if (!app.player.playing) stopSelf()
    }

    override fun onDestroy() {
        session?.release()
        session = null
        controller = null
        super.onDestroy()
    }

    companion object {
        private var controller: ListenableFuture<MediaController>? = null

        /** Android starts the service with the first song. */
        fun connect(context: Context) {
            if (controller == null) controller = MediaController.Builder(context, SessionToken(context, ComponentName(context, PlaybackService::class.java))).buildAsync()
        }
    }
}

/** What the lock screen, headphones, watches and cars see of the player. */
class Front(private val player: Player, private val store: Store) : SimpleBasePlayer(Looper.getMainLooper()) {
    init { player.changed = ::invalidateState }

    private val commands = androidx.media3.common.Player.Commands.Builder().addAll(
        COMMAND_PLAY_PAUSE, COMMAND_PREPARE, COMMAND_STOP, COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM, COMMAND_SEEK_TO_DEFAULT_POSITION,
        COMMAND_SEEK_TO_NEXT, COMMAND_SEEK_TO_PREVIOUS, COMMAND_SEEK_TO_NEXT_MEDIA_ITEM, COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM,
        COMMAND_GET_CURRENT_MEDIA_ITEM, COMMAND_GET_METADATA, COMMAND_GET_TIMELINE, COMMAND_GET_AUDIO_ATTRIBUTES,
    ).build()

    override fun getState(): State {
        val track = player.current
        val state = State.Builder().setAvailableCommands(commands)
            .setAudioAttributes(androidx.media3.common.AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build())
            .setPlayWhenReady(player.playing, PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST)
        if (track == null) return state.setPlaybackState(STATE_IDLE).build()
        val cover = track.cover?.let { if (it.startsWith("https://")) Uri.parse(sized(it, 720)) else Uri.fromFile(Disk.cover(it)) }
        val about = MediaMetadata.Builder().setTitle(track.title).setArtist(track.artist).setAlbumTitle(store.album(track.albumId)?.title).setArtworkUri(cover).build()
        val item = MediaItemData.Builder(player.queue.current?.uid ?: 0).setMediaItem(MediaItem.Builder().setMediaId(track.videoId).setMediaMetadata(about).build())
            .setMediaMetadata(about).setIsSeekable(true).setDurationUs((player.duration * 1e6).toLong().takeIf { it > 0 } ?: C.TIME_UNSET).build()
        return state.setPlaylist(listOf(item)).setCurrentMediaItemIndex(0)
            .setPlaybackState(if (player.waiting) STATE_BUFFERING else STATE_READY)
            .setContentPositionMs(PositionSupplier { (player.position * 1000).toLong() }).build()
    }

    override fun handleSetPlayWhenReady(playWhenReady: Boolean): ListenableFuture<*> {
        if (playWhenReady) player.resume() else player.pause()
        return Futures.immediateVoidFuture()
    }

    override fun handleSeek(mediaItemIndex: Int, positionMs: Long, seekCommand: Int): ListenableFuture<*> {
        when (seekCommand) {
            COMMAND_SEEK_TO_NEXT, COMMAND_SEEK_TO_NEXT_MEDIA_ITEM -> player.next()
            COMMAND_SEEK_TO_PREVIOUS, COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM -> player.previous()
            else -> player.seek(if (positionMs == C.TIME_UNSET) 0.0 else positionMs / 1000.0)
        }
        return Futures.immediateVoidFuture()
    }

    override fun handlePrepare(): ListenableFuture<*> = Futures.immediateVoidFuture()

    override fun handleStop(): ListenableFuture<*> {
        player.pause()
        return Futures.immediateVoidFuture()
    }

    override fun handleRelease(): ListenableFuture<*> = Futures.immediateVoidFuture()
}
