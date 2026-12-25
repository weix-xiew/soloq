package io.github.weixxiew.soloq

import android.content.Context
import android.content.Intent
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.ArrowCircleDown
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.PauseCircleOutline
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Shuffle
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import coil3.request.crossfade

/** A page with a title that stays at the top while its rows scroll. A `big` one is the first of its tab. */
@Composable
fun Page(
    title: String,
    color: String? = null,
    big: Boolean = false,
    state: LazyListState = rememberLazyListState(),
    actions: @Composable RowScope.() -> Unit = {},
    content: LazyListScope.() -> Unit,
) {
    Backdrop(color) {
        val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
        LazyColumn(Modifier.fillMaxSize(), state, PaddingValues(top = top + if (big) 10.dp else 56.dp, bottom = LocalRoom.current + 24.dp)) {
            if (big) item(key = "title") {
                Row(Modifier.fillMaxWidth().padding(start = side, end = 6.dp, bottom = 10.dp).height(48.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(title, Modifier.weight(1f), style = MaterialTheme.typography.headlineMedium)
                    actions()
                }
            }
            content()
        }
        val edge = with(LocalDensity.current) { 40.dp.toPx() }
        val scrolled by remember(state) { derivedStateOf { state.firstVisibleItemIndex > 0 || state.firstVisibleItemScrollOffset > edge * if (big) 1 else 6 } }
        val shown by animateFloatAsState(if (scrolled) 1f else 0f, tween(180), label = "bar")
        if (!big || shown > 0) Box(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.background.copy(alpha = 0.96f * shown)).padding(top = top).height(52.dp)) {
            if (!big) IconButton(ui::back, Modifier.align(Alignment.CenterStart).padding(start = 4.dp)) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") }
            Text(title, Modifier.align(Alignment.Center).padding(horizontal = 64.dp).alpha(shown), style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (!big) Row(Modifier.align(Alignment.CenterEnd).padding(end = 6.dp), content = actions)
        }
    }
}

// Pictures

/** A picture by the core's id or a web address, about as large as `pixels`. */
@Composable
fun Picture(id: String?, pixels: Int, modifier: Modifier = Modifier) {
    if (id == null) return
    val context = LocalContext.current
    val request = remember(id, pixels) {
        val source: Any = if (id.startsWith("https://")) sized(id, if (pixels <= 200) 200 else 720) else if (pixels <= 200) Disk.smallCover(id) else Disk.cover(id)
        ImageRequest.Builder(context).data(source).size(if (pixels <= 32) pixels else if (pixels <= 200) 200 else 720).crossfade(180).build()
    }
    AsyncImage(request, null, modifier, contentScale = ContentScale.Crop)
}

/** A square cover, or a note on the song's colour when there is none. */
@Composable
fun Cover(id: String?, color: String?, size: Dp, modifier: Modifier = Modifier, shape: Shape = rounded(10.dp), icon: ImageVector = Icons.Rounded.MusicNote) {
    val base = colour(color ?: "#6b6258")
    Box(
        modifier.size(size).clip(shape).background(MaterialTheme.colorScheme.background).background(Brush.linearGradient(listOf(base.copy(alpha = 0.75f), base.copy(alpha = 0.35f)))),
        Alignment.Center,
    ) {
        Icon(icon, null, Modifier.size(size * 0.42f), tint = Color.White.copy(alpha = 0.85f))
        Picture(id, with(LocalDensity.current) { size.roundToPx() }, Modifier.fillMaxSize())
    }
}

/** The cover of a playlist: its own, or four of its songs. */
@Composable
fun PlaylistCover(playlist: Playlist, size: Dp, modifier: Modifier = Modifier, radius: Dp = 10.dp) {
    val covers = if (playlist.cover == null) store.tracks(playlist).mapNotNull { it.cover }.distinct().take(4) else emptyList()
    if (covers.size == 4) Column(modifier.size(size).clip(rounded(radius))) {
        for (row in covers.chunked(2)) Row { for (cover in row) Cover(cover, null, size / 2, shape = RoundedCornerShape(0.dp)) }
    } else Cover(playlist.cover ?: covers.firstOrNull(), playlist.color, size, modifier, rounded(radius), Icons.AutoMirrored.Rounded.QueueMusic)
}

@Composable
fun LikedCover(size: Dp, modifier: Modifier = Modifier, radius: Dp = 10.dp) {
    val accent = colour(prefs.theme.accent)
    Box(modifier.size(size).clip(rounded(radius)).background(Brush.linearGradient(listOf(accent, accent.copy(alpha = 0.45f)))), Alignment.Center) {
        Icon(Icons.Rounded.Favorite, null, Modifier.size(size * 0.46f), tint = Color.White)
    }
}

/** An icon in a tinted square, where others have a cover. */
@Composable
fun IconCover(icon: ImageVector, size: Dp = 54.dp) {
    Box(Modifier.size(size).clip(rounded(8.dp)).background(Styles.accent.copy(alpha = 0.16f)), Alignment.Center) { Icon(icon, null, tint = Styles.accent) }
}

/** The logo, drawn like tools/make_icon.py draws it. */
@Composable
fun Mark(size: Dp) {
    Canvas(Modifier.size(size)) {
        val side = this.size.width
        val stroke = side * 0.11f
        drawRoundRect(Color(0xFF14110D), cornerRadius = CornerRadius(side * 0.22f))
        drawCircle(Color(0xFFF2B25C), side * 0.245f, Offset(side * 0.485f, side * 0.485f), style = androidx.compose.ui.graphics.drawscope.Stroke(stroke))
        val centre = side * (0.485f + 0.245f * 0.7071f + 0.028f)
        val reach = side * 0.118f
        val from = Offset(centre - reach, centre - reach)
        val to = Offset(centre + reach, centre + reach)
        drawLine(Color(0xFF14110D), from, to, stroke * 1.62f)
        drawLine(Color(0xFFFBF3E6), from, to, stroke)
    }
}

// Rows

/** Cover, two lines and something at the end; for everything that comes in lists. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ListRow(
    title: String,
    detail: String,
    modifier: Modifier = Modifier,
    titleColor: Color = Color.Unspecified,
    detailLines: Int = 1,
    onLongClick: (() -> Unit)? = null,
    onClick: (() -> Unit)? = null,
    lead: @Composable () -> Unit,
    below: @Composable () -> Unit = {},
    end: @Composable RowScope.() -> Unit = {},
) {
    val tap = if (onClick == null) Modifier else Modifier.combinedClickable(onLongClick = onLongClick, onClick = onClick)
    Row(modifier.fillMaxWidth().then(tap).padding(start = side, end = 8.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        lead()
        Column(Modifier.weight(1f).padding(start = 13.dp, end = 4.dp), Arrangement.spacedBy(1.dp)) {
            Text(title, color = titleColor, maxLines = 1, overflow = TextOverflow.Ellipsis, fontWeight = if (titleColor == Color.Unspecified) FontWeight.Medium else FontWeight.Bold)
            if (detail.isNotEmpty()) Text(detail, color = Styles.quiet, style = MaterialTheme.typography.bodyMedium, maxLines = detailLines, overflow = TextOverflow.Ellipsis)
            below()
        }
        end()
    }
}

/** A song. A tap plays it; the dots, or a long press, show what else can be done with it. */
@Composable
fun TrackRow(track: Track, number: Int? = null, remove: (() -> Unit)? = null, end: (@Composable () -> Unit)? = null, play: () -> Unit) {
    val current = player.current?.id == track.id
    val accent = prefs.accent(track.color)
    val menu = { ui.sheet = Ui.Sheet.OfTrack(track, remove) }
    ListRow(
        track.title,
        if (track.duration > 0) "${track.artist} · ${track.duration.clock()}" else track.artist,
        Modifier.alpha(if (store.playable(track.id)) 1f else 0.4f),
        if (current) accent else Color.Unspecified,
        onLongClick = menu, onClick = play,
        lead = {
            if (number != null) Box(Modifier.size(34.dp, 44.dp), Alignment.Center) { if (current) Bars(accent) else Text("$number", color = Styles.quiet) }
            else Box(contentAlignment = Alignment.Center) {
                Cover(track.cover, track.color, 48.dp, shape = rounded(7.dp))
                if (current) Box(Modifier.size(48.dp).clip(rounded(7.dp)).background(Color.Black.copy(alpha = 0.55f)), Alignment.Center) { Bars(Color.White) }
            }
        },
    ) {
        if (end != null) end()
        else if (track.online) DownloadMark(track)
        else if (store.isLiked(track.id)) Icon(Icons.Rounded.Favorite, "Liked", Modifier.padding(end = 6.dp).size(16.dp), tint = accent)
        IconButton(menu, Modifier.size(40.dp)) { Icon(Icons.Rounded.MoreVert, "More about ${track.title}", tint = Styles.quiet) }
    }
}

/** Three bars that move while the music plays. */
@Composable
fun Bars(color: Color) {
    val moving = rememberInfiniteTransition(label = "bars")
    val heights = listOf(520, 680, 430).map { moving.animateFloat(0.25f, 1f, infiniteRepeatable(tween(it, easing = LinearEasing), RepeatMode.Reverse), label = "bar") }
    val playing = player.playing
    Canvas(Modifier.size(18.dp, 16.dp).semantics { contentDescription = "Now playing" }) {
        val wide = size.width / 4.4f
        heights.forEachIndexed { i, height ->
            val tall = size.height * if (playing) height.value else 0.3f
            drawRoundRect(color, Offset(i * wide * 1.7f, size.height - tall), Size(wide, tall), CornerRadius(wide / 2))
        }
    }
}

/** Downloads a song from YouTube, and shows how far it is. */
@Composable
fun DownloadMark(track: Track, size: Dp = 24.dp) {
    val job = store.job(track.videoId)
    val song = store.song(track.id)
    if (job != null && job.active) {
        val progress by animateFloatAsState((job.progress ?: 0.0).toFloat().coerceIn(0.05f, 1f), label = "progress")
        Box(Modifier.size(40.dp).semantics { contentDescription = "Downloading" }, Alignment.Center) {
            CircularProgressIndicator({ progress }, Modifier.size(size - 4.dp), strokeWidth = 2.5.dp, trackColor = Styles.accent.copy(alpha = 0.25f), gapSize = 0.dp)
        }
    } else if (job != null) IconButton({ ui.go(Ui.Page.Downloads) }, Modifier.size(40.dp)) {
        Icon(if (job.status == "failed") Icons.Rounded.ErrorOutline else Icons.Rounded.PauseCircleOutline, if (job.status == "failed") "The download failed" else "The download is paused", Modifier.size(size), tint = Styles.accent)
    } else if (song != null && song.available) IconButton({ ui.download(listOf(song)) }, Modifier.size(40.dp)) {
        Icon(Icons.Rounded.ArrowCircleDown, "Download", Modifier.size(size), tint = Styles.accent)
    }
}

/** The two buttons above a list of songs. */
@Composable
fun PlayButtons(tracks: List<Track>, from: String, modifier: Modifier = Modifier) {
    Row(modifier, Arrangement.spacedBy(12.dp)) {
        Pill("Play", Icons.Rounded.PlayArrow, Modifier.weight(1f), enabled = tracks.isNotEmpty()) { player.play(tracks, if (player.shuffled) null else tracks.first(), from = from) }
        Pill("Shuffle", Icons.Rounded.Shuffle, Modifier.weight(1f), filled = false, enabled = tracks.isNotEmpty()) { player.play(tracks, shuffle = true, from = from) }
    }
}

@Composable
fun Pill(text: String, icon: ImageVector?, modifier: Modifier = Modifier, filled: Boolean = true, enabled: Boolean = true, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val colors = if (filled) ButtonDefaults.buttonColors(scheme.primary, scheme.onPrimary) else ButtonDefaults.buttonColors(scheme.onSurface.copy(alpha = 0.1f), scheme.onSurface)
    Button(onClick, modifier.height(50.dp), enabled, RoundedCornerShape(if (prefs.corners < 0.4f) 8.dp else 26.dp), colors, contentPadding = PaddingValues(horizontal = 16.dp)) {
        if (icon != null) Icon(icon, if (text.isEmpty()) "Add to playlist" else null, Modifier.size(21.dp))
        if (text.isNotEmpty()) {
            if (icon != null) Spacer(Modifier.width(8.dp))
            Text(text, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

/** Words that can be tapped. */
@Composable
fun Tap(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, color: Color = Styles.accent, onClick: () -> Unit) {
    Text(
        text, modifier.clip(CircleShape).clickable(enabled, onClick = onClick).padding(horizontal = 10.dp, vertical = 8.dp).alpha(if (enabled) 1f else 0.4f),
        color = color, style = MaterialTheme.typography.labelLarge,
    )
}

/** The title of a part of a page, with something to tap next to it. */
@Composable
fun Heading(text: String, top: Dp = 20.dp, end: @Composable () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().padding(start = side, end = 8.dp, top = top, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
        end()
    }
}

/** For when there is nothing to show, and what to do about it. */
@Composable
fun Nothing(icon: ImageVector, title: String, text: String = "", button: String? = null, modifier: Modifier = Modifier, onClick: () -> Unit = {}) {
    Column(modifier.fillMaxWidth().padding(horizontal = 36.dp, vertical = 44.dp), Arrangement.spacedBy(8.dp), Alignment.CenterHorizontally) {
        Icon(icon, null, Modifier.size(46.dp), tint = Styles.quiet)
        Text(title, textAlign = TextAlign.Center, style = MaterialTheme.typography.titleLarge)
        if (text.isNotEmpty()) Text(text, color = Styles.quiet, textAlign = TextAlign.Center, style = MaterialTheme.typography.bodyMedium)
        if (button != null) Pill(button, null, Modifier.padding(top = 8.dp), filled = false, onClick = onClick)
    }
}

@Composable
fun Waiting(modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().padding(vertical = 60.dp), Alignment.Center) { CircularProgressIndicator() }
}

fun share(context: Context, text: String) {
    context.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null))
}
