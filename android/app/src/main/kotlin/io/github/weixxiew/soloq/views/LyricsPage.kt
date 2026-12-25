package io.github.weixxiew.soloq

import android.os.Build
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.animateScrollBy
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsDraggedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.BlurredEdgeTreatment
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Job as Work
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.abs

/** The lyrics, word by word with the song. Tap a line to go there. */
@Composable
fun LyricsPage(lyrics: Lyrics, accent: Color) {
    val timing = remember(lyrics) { Timing(if (lyrics.synced) lyrics.lines else emptyList()) }
    val centred = prefs.centredLyrics
    val points = prefs.lyricsSize.points
    val style = LocalTextStyle.current.copy(
        fontFamily = prefs.type.family, fontWeight = FontWeight.Bold, fontSize = points.sp, lineHeight = (points * 1.24f).sp, letterSpacing = 0.sp,
        textAlign = if (centred) TextAlign.Center else TextAlign.Start,
    )
    val list = rememberLazyListState()
    val dragged by list.interactionSource.collectIsDraggedAsState()
    var now by remember { mutableIntStateOf(-1) }
    var free by remember { mutableStateOf(false) } // the user is reading somewhere else
    val scope = rememberCoroutineScope()

    // Keeps the line that is sung in the upper middle.
    val held by rememberUpdatedState(dragged)
    LaunchedEffect(timing) {
        if (timing.lines.isEmpty()) return@LaunchedEffect
        var shown = -2
        var until = 0L
        var moving: Work? = null
        while (true) {
            if (held) { until = System.currentTimeMillis() + 3500; moving?.cancel() }
            free = System.currentTimeMillis() < until
            val line = timing.line(player.moment + 0.12) // the page moves a little ahead of the voice
            now = line
            if (!free && shown != line) {
                val first = shown == -2
                shown = line
                val to = maxOf(0, line)
                val place = list.layoutInfo.visibleItemsInfo.firstOrNull { it.index == to }
                moving?.cancel()
                moving = scope.launch {
                    if (first) list.scrollToItem(to)
                    else if (place != null) list.animateScrollBy(place.offset.toFloat(), tween(650, easing = FastOutSlowInEasing))
                    else list.animateScrollToItem(to)
                }
            } else if (free) shown = -3 // comes back to the song afterwards
            delay(60)
        }
    }

    BoxWithConstraints(
        Modifier.fillMaxSize().graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }.drawWithContent {
            drawContent()
            drawRect(Brush.verticalGradient(0f to Color.Transparent, 0.1f to Color.Black, 0.86f to Color.Black, 1f to Color.Transparent), blendMode = BlendMode.DstIn)
        },
    ) {
        val spoken = if (timing.lines.isEmpty()) 24.dp else maxHeight * 0.3f
        LazyColumn(
            Modifier.fillMaxSize(), list, PaddingValues(8.dp, spoken, 8.dp, maxHeight * 0.55f),
            verticalArrangement = Arrangement.spacedBy((points * 0.7f).dp), horizontalAlignment = if (centred) Alignment.CenterHorizontally else Alignment.Start,
        ) {
            if (timing.lines.isEmpty()) itemsIndexed(lyrics.lines) { _, line -> Text(line.text, Modifier.fillMaxWidth().padding(horizontal = 20.dp), style = style.copy(fontSize = (points * 0.8f).sp, lineHeight = (points * 1.05f).sp)) }
            itemsIndexed(timing.lines) { at, line ->
                val away = abs(at - maxOf(0, now))
                val active = at == now
                val shade by animateFloatAsState(if (active) 1f else if (free) 0.6f else maxOf(0.2f, 0.5f - away * 0.06f), tween(450), label = "shade")
                val size by animateFloatAsState(if (active) 1f else 0.97f, tween(450), label = "size")
                val soft by animateFloatAsState(if (prefs.blurLyrics && !active && !free) minOf(3.5f, away * 0.8f) else 0f, tween(450), label = "soft")
                val blurred = if (soft > 0.05f && Build.VERSION.SDK_INT >= 31) Modifier.blur(soft.dp, BlurredEdgeTreatment.Unbounded) else Modifier
                val modifier = Modifier.fillMaxWidth()
                    .graphicsLayer { alpha = shade; scaleX = size; scaleY = size; transformOrigin = TransformOrigin(if (centred) 0.5f else 0f, 0.5f) }.then(blurred)
                    .clickable(remember { MutableInteractionSource() }, null) { free = false; player.seek(line.start) }
                    .padding(horizontal = 20.dp) // room for the glow
                if (line.pause) Dots(line, active, accent, points, modifier) else Words(line, active, accent, style, modifier)
            }
            lyrics.source?.let { item { Text("Lyrics from $it", Modifier.padding(horizontal = 20.dp, vertical = 12.dp), color = Styles.quiet, style = MaterialTheme.typography.bodySmall) } }
        }
    }
}

/** The position in the song, new for every frame while it plays. */
@Composable
private fun moment(active: Boolean): Double {
    var moment by remember { mutableDoubleStateOf(player.moment) }
    LaunchedEffect(active, player.playing) {
        if (active) do {
            moment = player.moment
            if (player.playing) withFrameNanos { } else delay(200)
        } while (true)
    }
    return moment
}

@Composable
private fun Dots(line: Timing.Line, active: Boolean, accent: Color, points: Int, modifier: Modifier) {
    val moment = if (active) moment(true) else 0.0
    Canvas(modifier.height(if (active) (points * 0.6f).dp else 8.dp).semantics { contentDescription = "Music" }) {
        if (!active) return@Canvas
        val dot = points * 0.2f * density
        val from = if (prefs.centredLyrics) size.width / 2 - dot * 2.8f else dot * 1.1f
        line.words.forEachIndexed { i, word ->
            val sung = word.sung(moment).toFloat()
            drawCircle(accent.copy(alpha = 0.3f + 0.7f * sung), dot * (0.8f + 0.3f * sung), Offset(from + i * dot * 2.8f, size.height / 2))
        }
    }
}

/** A line of text. While it is sung, every word is drawn on its own: it lights up from its start to its end and rises a little. */
@Composable
private fun Words(line: Timing.Line, active: Boolean, accent: Color, style: TextStyle, modifier: Modifier) {
    val bright = MaterialTheme.colorScheme.onSurface
    val text = remember(line) { line.words.joinToString(" ") { it.text } }
    var layout by remember(line) { mutableStateOf<TextLayoutResult?>(null) }
    if (!active) return Text(text, modifier, bright, style = style, onTextLayout = { layout = it })
    val measurer = rememberTextMeasurer(64)
    val glow = if (!prefs.glowingWords) 0f else if (prefs.theme.light) 0.35f else 0.6f
    val words = remember(line, style) { line.words.map { measurer.measure(it.text, style.copy(textAlign = TextAlign.Start), softWrap = false) } }
    val starts = remember(line) { line.words.runningFold(0) { at, word -> at + word.text.length + 1 } }
    val moment = moment(true)
    val density = LocalDensity.current.density
    Text(text, modifier.drawWithContent {
        val placed = layout ?: return@drawWithContent
        val dim = bright.copy(alpha = 0.36f)
        line.words.forEachIndexed { i, word ->
            if (starts[i] >= placed.layoutInput.text.length) return@forEachIndexed
            val box = placed.getBoundingBox(starts[i])
            val sung = word.sung(moment).toFloat()
            val at = Offset(box.left, box.top - 1.8f * density * sung * sung * (3 - 2 * sung))
            if (sung <= 0f) drawText(words[i], dim, at)
            else if (sung >= 1f) drawText(words[i], bright, at)
            else {
                val edge = sung * 1.25f // soft: the light runs a little ahead of itself
                val light = Brush.horizontalGradient(maxOf(0f, edge - 0.25f) to bright, minOf(1f, edge) to dim, endX = words[i].size.width.toFloat())
                drawText(words[i], light, at, shadow = if (glow > 0) Shadow(accent.copy(alpha = glow), blurRadius = 26f) else null)
            }
        }
    }, bright, style = style, onTextLayout = { layout = it })
}
