package io.github.weixxiew.soloq

import android.content.Context
import android.content.Intent
import android.media.MediaRouter2
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.Bedtime
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.FavoriteBorder
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Lyrics
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Repeat
import androidx.compose.material.icons.rounded.RepeatOne
import androidx.compose.material.icons.rounded.Shuffle
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material.icons.rounded.SkipPrevious
import androidx.compose.material.icons.rounded.SpeakerGroup
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.sin

/** The page of the song: a spinning cover with rays, or the lyrics. */
@Composable
fun NowPlaying() {
    val track = player.current ?: return
    val accent = prefs.accent(track.color)
    val scope = rememberCoroutineScope()
    val drag = remember { Animatable(0f) }
    var showLyrics by rememberSaveable { mutableStateOf(prefs.openLyrics) }
    var lyrics by remember(track.videoId) { mutableStateOf<Lyrics?>(null) }
    var looking by remember(track.videoId) { mutableStateOf(true) }
    // First the lyrics, then the same ones with the time of every word, which take longer to find.
    LaunchedEffect(track.videoId) {
        for (words in listOf(false, true)) quietly { store.lyrics(track, words).let { if (!it.empty) lyrics = it } }
        looking = false
    }
    BackHandler(ui.sheet == null) { ui.playerOpen = false }

    Box(
        Modifier.fillMaxSize().offset { IntOffset(0, drag.value.toInt()) }
            .clickable(remember { MutableInteractionSource() }, null) {} // nothing below gets the taps
            .pointerInput(Unit) {
                var speed = 0f
                detectVerticalDragGestures(
                    onDragEnd = { if (drag.value > size.height / 4 || (speed > 14 && drag.value > 60)) ui.playerOpen = false else scope.launch { drag.animateTo(0f, spring(stiffness = Spring.StiffnessMediumLow)) } },
                    onDragCancel = { scope.launch { drag.animateTo(0f) } },
                ) { _, by ->
                    speed = by
                    scope.launch { drag.snapTo(maxOf(0f, drag.value + by)) }
                }
            },
    ) {
        Behind(track)
        val page = @Composable { modifier: Modifier ->
            val shown = lyrics?.takeIf { showLyrics }
            AnimatedContent(
                shown, modifier,
                transitionSpec = { (fadeIn(tween(380)) + scaleIn(tween(380), 0.95f)) togetherWith (fadeOut(tween(260)) + scaleOut(tween(260), 0.95f)) },
                contentAlignment = Alignment.Center, contentKey = { if (it == null) "cover" else "lyrics ${track.videoId} ${it.exact == true}" }, label = "page",
            ) { if (it == null) Disc(track, accent) else LyricsPage(it, accent) }
        }
        BoxWithConstraints(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.systemBars.union(WindowInsets.displayCutout))) {
            if (maxWidth > maxHeight) Row {
                page(Modifier.weight(1f).fillMaxHeight())
                Column(Modifier.weight(1f).fillMaxHeight(), Arrangement.SpaceBetween) {
                    Header(track)
                    Controls(track, accent, showLyrics, lyrics != null, looking) { showLyrics = !showLyrics }
                }
            } else Column {
                Header(track)
                page(Modifier.weight(1f).fillMaxWidth())
                Controls(track, accent, showLyrics, lyrics != null, looking) { showLyrics = !showLyrics }
            }
        }
    }
}

@Composable
private fun Behind(track: Track) {
    val base = MaterialTheme.colorScheme.background
    Box(Modifier.fillMaxSize().background(base)) {
        if (prefs.coverBackground) Crossfade(track, animationSpec = tween(900), label = "behind") { shown ->
            Box(Modifier.fillMaxSize().background(colour(shown.color ?: "#6b6258"))) {
                BlurredCover(shown)
                Box(Modifier.fillMaxSize().background(base.copy(alpha = if (prefs.theme.light) 0.62f else 0.55f)))
            }
        }
    }
}

@Composable
private fun Header(track: Track) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).height(52.dp), verticalAlignment = Alignment.CenterVertically) {
        IconButton({ ui.playerOpen = false }) { Icon(Icons.Rounded.KeyboardArrowDown, "Close", Modifier.size(32.dp)) }
        Text(player.from, Modifier.weight(1f), color = Styles.quiet, textAlign = androidx.compose.ui.text.style.TextAlign.Center, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
        val asleep = player.sleepAt != null || player.sleepAfterSong
        IconButton({ ui.sheet = Ui.Sheet.OfTrack(track, playing = true) }) { Icon(if (asleep) Icons.Rounded.Bedtime else Icons.Rounded.MoreVert, "More") }
    }
}

@Composable
private fun Controls(track: Track, accent: Color, showLyrics: Boolean, hasLyrics: Boolean, looking: Boolean, toggleLyrics: () -> Unit) {
    val context = LocalContext.current
    val haptics = LocalHapticFeedback.current
    val dim = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f)
    Column(Modifier.fillMaxWidth().padding(horizontal = 24.dp).padding(bottom = 8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(track.title, style = MaterialTheme.typography.headlineSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(track.artist, Modifier.clickable { goToArtist(track) }.padding(vertical = 2.dp), color = Styles.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (track.online) DownloadMark(track, 28.dp)
            else {
                val liked = store.isLiked(track.id)
                val size by animateFloatAsState(if (liked) 1.12f else 1f, spring(Spring.DampingRatioHighBouncy, Spring.StiffnessMedium), label = "heart")
                IconButton({ haptics.performHapticFeedback(HapticFeedbackType.LongPress); store.like(track.id, !liked) }) {
                    Icon(if (liked) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder, if (liked) "Remove from liked" else "Like", Modifier.size(28.dp).scale(size), tint = if (liked) accent else MaterialTheme.colorScheme.onSurface)
                }
            }
        }
        Scrubber(accent)
        Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            IconButton(player::toggleShuffle) { Icon(Icons.Rounded.Shuffle, if (player.shuffled) "Shuffle is on" else "Shuffle is off", Modifier.size(25.dp), tint = if (player.shuffled) accent else dim) }
            IconButton(player::previous, Modifier.size(60.dp)) { Icon(Icons.Rounded.SkipPrevious, "Previous song", Modifier.size(42.dp)) }
            PlayButton(accent)
            IconButton(player::next, Modifier.size(60.dp)) { Icon(Icons.Rounded.SkipNext, "Next song", Modifier.size(42.dp)) }
            IconButton(player::cycleRepeat) {
                Icon(
                    if (player.repeating == Player.Repeating.One) Icons.Rounded.RepeatOne else Icons.Rounded.Repeat,
                    when (player.repeating) { Player.Repeating.Off -> "Repeat is off"; Player.Repeating.All -> "Repeat all"; Player.Repeating.One -> "Repeat this song" },
                    Modifier.size(25.dp), tint = if (player.repeating == Player.Repeating.Off) dim else accent,
                )
            }
        }
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
            val wanted = showLyrics && (hasLyrics || looking)
            IconButton(toggleLyrics, Modifier.alpha(if (hasLyrics || wanted) 1f else 0.35f), enabled = hasLyrics || looking) {
                Icon(Icons.Rounded.Lyrics, if (hasLyrics) "Lyrics" else if (looking) "Looking for lyrics" else "No lyrics for this song", tint = if (wanted) accent else MaterialTheme.colorScheme.onSurface)
            }
            if (Build.VERSION.SDK_INT >= 31) IconButton({ chooseSpeaker(context) }) { Icon(Icons.Rounded.SpeakerGroup, "Headphones and speakers") }
            IconButton({ ui.sheet = Ui.Sheet.Queue }) { Icon(Icons.AutoMirrored.Rounded.QueueMusic, "Queue") }
        }
    }
}

@Composable
private fun PlayButton(accent: Color) {
    val haptics = LocalHapticFeedback.current
    val on = MaterialTheme.colorScheme.onPrimary
    val size by animateDpAsState(if (player.playing) 72.dp else 68.dp, spring(Spring.DampingRatioMediumBouncy), label = "play")
    Box(Modifier.size(74.dp), Alignment.Center) {
        Box(
            Modifier.size(size).clip(CircleShape).background(accent).clickable { haptics.performHapticFeedback(HapticFeedbackType.LongPress); player.toggle() }
                .semantics { contentDescription = if (player.playing) "Pause" else "Play" },
            Alignment.Center,
        ) {
            if (player.waiting && player.playing) CircularProgressIndicator(Modifier.size(32.dp), on, 3.dp)
            else Crossfade(player.playing, animationSpec = tween(160), label = "icon") { Icon(if (it) Icons.Rounded.Pause else Icons.Rounded.PlayArrow, null, Modifier.size(42.dp), tint = on) }
        }
    }
}

fun goToArtist(track: Track) {
    val artist = track.artistIds.firstOrNull()?.let(store::artist)
    val online = store.song(track.id)?.artists?.firstOrNull()?.id
    if (artist != null) ui.go(Ui.Page.Person(artist)) else if (online != null) ui.go(Ui.Page.OnlineArtist(online))
}

/** Android's own list of what the sound can come out of. */
private fun chooseSpeaker(context: Context) {
    if (Build.VERSION.SDK_INT >= 34) MediaRouter2.getInstance(context).showSystemOutputSwitcher()
    else context.sendBroadcast(Intent("com.android.systemui.action.LAUNCH_MEDIA_OUTPUT_DIALOG").setPackage("com.android.systemui").putExtra("package_name", context.packageName))
}

/** Whether the phone is set to do without animations. */
@Composable
private fun calm(): Boolean {
    val context = LocalContext.current
    return remember { Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f }
}

/** The cover of the song that plays: a turning record or a square, with rays that follow the sound. */
@Composable
private fun Disc(track: Track, accent: Color) = BoxWithConstraints(Modifier.fillMaxSize().padding(horizontal = 30.dp, vertical = 12.dp), Alignment.Center) {
    val size = minOf(maxWidth, maxHeight) * if (prefs.rays) 0.8f else 1f
    val turns = prefs.spin && prefs.round && !calm()
    val big by animateFloatAsState(if (player.playing) 1f else 0.95f, spring(Spring.DampingRatioMediumBouncy, Spring.StiffnessMediumLow), label = "disc")
    var angle by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(player.playing, turns, track.id) {
        do {
            angle = if (turns) (player.moment * 360 / maxOf(2f, prefs.turn) % 360).toFloat() else 0f
            withFrameNanos { }
        } while (player.playing && turns)
    }
    val shape = if (prefs.round) CircleShape else rounded(20.dp)
    if (prefs.rays) Rays(size * 1.5f, size, accent)
    Cover(track.cover, track.color, size, Modifier.graphicsLayer { scaleX = big; scaleY = big }.shadow(26.dp, shape).graphicsLayer { rotationZ = angle }, shape)
}

/** Deep notes at the bottom, high ones at the top; both sides are the same. The same drawing as on the computer. */
@Composable
private fun Rays(size: Dp, cover: Dp, color: Color) {
    val levels = remember { FloatArray(Spectrum.COUNT) }
    val wanted = remember { FloatArray(Spectrum.COUNT) }
    var frame by remember { mutableLongStateOf(0L) }
    LaunchedEffect(player.playing) {
        var last = withFrameNanos { it }
        val end = last + 1_200_000_000 // after the music the rays sink first
        while (player.playing || last < end) {
            val now = withFrameNanos { it }
            val passed = (now - last) / 1e6f
            last = now
            val known = player.bands(wanted)
            for (i in levels.indices) {
                val to = if (known) wanted[i] else 0f
                levels[i] += (to - levels[i]) * (1 - exp(-passed / if (to > levels[i]) 38f else 210f))
            }
            frame = now
        }
    }
    val round = prefs.round
    val beams = prefs.beams
    val places = remember(round) { List(Spectrum.COUNT) { place((it + 0.5) / Spectrum.COUNT, round) } }
    Canvas(Modifier.size(size)) {
        frame // redraws with every one
        val unit = cover.toPx()
        places.forEachIndexed { i, (from, way) ->
            val long = 0.004f + levels[i] * 0.15f * beams
            val shade = color.copy(alpha = 0.34f + 0.66f * minOf(1f, levels[i] * 1.6f))
            for (side in floatArrayOf(1f, -1f)) {
                fun point(out: Float) = center + Offset(side * (from.x + way.x * out), from.y + way.y * out) * unit
                drawLine(shade, point(0.045f), point(0.045f + long), 0.013f * unit, StrokeCap.Round)
            }
        }
    }
}

/** Where ray `at` (0 to 1) begins on the edge of a cover of size 1 around 0,0, and where it points. From the bottom up. */
private fun place(at: Double, round: Boolean): Pair<Offset, Offset> {
    if (round) {
        val angle = PI * (0.5 - at)
        val way = Offset(cos(angle).toFloat(), sin(angle).toFloat())
        return way / 2f to way
    }
    val way = (at * 2).toFloat()
    return if (way < 0.5f) Offset(way, 0.5f) to Offset(0f, 1f) else if (way < 1.5f) Offset(0.5f, 1 - way) to Offset(1f, 0f) else Offset(2 - way, -0.5f) to Offset(0f, -1f)
}

@Composable
private fun Scrubber(accent: Color) {
    var held by remember { mutableStateOf<Float?>(null) }
    var position by remember { mutableDoubleStateOf(player.position) }
    val duration = maxOf(0.1, player.duration)
    LaunchedEffect(player.playing, player.current?.id, player.waiting) {
        while (true) {
            position = player.position
            delay(if (player.playing) 200 else 600)
        }
    }
    val share = held ?: (position / duration).toFloat().coerceIn(0f, 1f)
    val thick by animateDpAsState(if (held == null) 5.dp else 10.dp, label = "scrubber")
    val back = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.18f)
    Column(Modifier.padding(top = 10.dp)) {
        Canvas(
            Modifier.fillMaxWidth().height(28.dp)
                .semantics {
                    contentDescription = "Position in the song"
                    stateDescription = (share * duration).clock()
                    progressBarRangeInfo = ProgressBarRangeInfo(share, 0f..1f)
                    setProgress { player.seek(it * duration); position = it * duration; true }
                }
                .pointerInput(Unit) {
                    awaitEachGesture {
                        val down = awaitFirstDown()
                        down.consume()
                        held = (down.position.x / size.width).coerceIn(0f, 1f)
                        while (true) {
                            val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                            change.consume()
                            if (!change.pressed) break
                            held = (change.position.x / size.width).coerceIn(0f, 1f)
                        }
                        held?.let { player.seek(it * player.duration); position = it * player.duration }
                        held = null
                    }
                },
        ) {
            val tall = thick.toPx()
            val top = (size.height - tall) / 2
            drawRoundRect(back, Offset(0f, top), Size(size.width, tall), CornerRadius(tall))
            drawRoundRect(accent, Offset(0f, top), Size(size.width * share, tall), CornerRadius(tall))
            drawCircle(accent, tall * 1.25f, Offset(size.width * share, size.height / 2))
        }
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
            val style = MaterialTheme.typography.bodySmall
            Text((share * duration).clock(), color = Styles.quiet, style = style)
            Text("-" + ((1 - share) * duration).clock(), color = Styles.quiet, style = style)
        }
    }
}
