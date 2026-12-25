package io.github.weixxiew.soloq

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.LibraryMusic
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

private data class Shown(val tab: Ui.Tab, val depth: Int, val place: Ui.Place?)

@Composable
fun Root() {
    val song = player.current
    val inset = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        val states = rememberSaveableStateHolder()
        CompositionLocalProvider(LocalRoom provides inset + 60.dp + if (song != null) 68.dp else 0.dp) {
            AnimatedContent(
                Shown(ui.tab, ui.pages.size, ui.pages.lastOrNull()),
                transitionSpec = {
                    val ease = tween<androidx.compose.ui.unit.IntOffset>(300, easing = FastOutSlowInEasing)
                    if (initialState.tab != targetState.tab) fadeIn(tween(160)) togetherWith fadeOut(tween(160))
                    else if (targetState.depth >= initialState.depth) (slideInHorizontally(ease) { it / 5 } + fadeIn(tween(220))) togetherWith fadeOut(tween(160))
                    else fadeIn(tween(220)) togetherWith (slideOutHorizontally(ease) { it / 5 } + fadeOut(tween(180)))
                },
                modifier = Modifier.windowInsetsPadding(WindowInsets.displayCutout.only(WindowInsetsSides.Horizontal)), label = "pages",
            ) { shown -> states.SaveableStateProvider("${shown.tab} ${shown.place?.number}") { Shown(shown.tab, shown.place?.page) } }
        }
        BackHandler(ui.pages.isNotEmpty() || ui.tab != Ui.Tab.Home) { if (ui.pages.isEmpty()) ui.open(Ui.Tab.Home) else ui.back() }

        Column(Modifier.align(Alignment.BottomCenter)) {
            val base = MaterialTheme.colorScheme.background
            if (song != null) Box(Modifier.background(Brush.verticalGradient(listOf(Color.Transparent, base.copy(alpha = 0.9f))))) { MiniPlayer(song) }
            Row(Modifier.fillMaxWidth().background(base).padding(bottom = inset).height(60.dp)) {
                TabButton(Ui.Tab.Home, "Home", Icons.Rounded.Home, Modifier.weight(1f))
                TabButton(Ui.Tab.Library, "Library", Icons.Rounded.LibraryMusic, Modifier.weight(1f), store.activeJobs.size)
                TabButton(Ui.Tab.Search, "Search", Icons.Rounded.Search, Modifier.weight(1f))
                TabButton(Ui.Tab.Settings, "Settings", Icons.Rounded.Settings, Modifier.weight(1f), if (app.updates.new != null) -1 else 0)
            }
        }

        AnimatedVisibility(
            ui.playerOpen && song != null,
            enter = slideInVertically(tween(380, easing = FastOutSlowInEasing)) { it },
            exit = slideOutVertically(tween(320, easing = FastOutSlowInEasing)) { it },
        ) { NowPlaying() }
        NoticeBar(Modifier.align(Alignment.TopCenter))
    }
    LaunchedEffect(song == null) { if (song == null) ui.playerOpen = false }
    Sheets()
    ui.question?.let { question ->
        AlertDialog(
            { ui.question = null },
            title = { Text(question.title) },
            text = { Text(question.text) },
            confirmButton = {
                TextButton({ ui.question = null; question.action() }) { Text(question.button, color = if (question.destructive) MaterialTheme.colorScheme.error else Styles.accent) }
            },
            dismissButton = { TextButton({ ui.question = null }) { Text("Cancel") } },
        )
    }
    player.problem?.let { problem ->
        AlertDialog({ player.problem = null }, title = { Text("Can't play") }, text = { Text(problem) }, confirmButton = { TextButton({ player.problem = null }) { Text("OK") } })
    }
}

@Composable
private fun Shown(tab: Ui.Tab, page: Ui.Page?) = when (page) {
    null -> when (tab) {
        Ui.Tab.Home -> HomePage()
        Ui.Tab.Library -> LibraryPage()
        Ui.Tab.Search -> SearchPage()
        Ui.Tab.Settings -> SettingsPage()
    }
    is Ui.Page.List -> PlaylistPage(page.id)
    is Ui.Page.Release -> AlbumPage(page.album)
    is Ui.Page.Person -> ArtistPage(page.artist)
    is Ui.Page.OnlineArtist -> OnlineArtistPage(page)
    is Ui.Page.OnlineAlbum, is Ui.Page.OnlinePlaylist, is Ui.Page.Shared -> OnlineListPage(page)
    Ui.Page.Liked -> LikedPage()
    Ui.Page.Downloads -> DownloadsPage()
    Ui.Page.Appearance -> LookPage()
    Ui.Page.Computer -> ConnectPage()
}

/** `news` is a number, or below zero for just a dot. */
@Composable
private fun TabButton(tab: Ui.Tab, title: String, icon: ImageVector, modifier: Modifier, news: Int = 0) {
    val chosen = ui.tab == tab
    val color = if (chosen) Styles.accent else Styles.quiet
    Column(
        modifier.fillMaxHeight().clickable(remember { MutableInteractionSource() }, null, role = Role.Tab) { ui.open(tab) }.semantics { selected = chosen },
        Arrangement.spacedBy(3.dp, Alignment.CenterVertically), Alignment.CenterHorizontally,
    ) {
        BadgedBox({ if (news != 0) Badge(containerColor = Styles.accent, contentColor = MaterialTheme.colorScheme.onPrimary) { if (news > 0) Text("$news") } }) { Icon(icon, null, Modifier.size(25.dp), tint = color) }
        Text(title, color = color, style = MaterialTheme.typography.labelMedium, fontWeight = if (chosen) FontWeight.Bold else FontWeight.Medium)
    }
}

@Composable
private fun MiniPlayer(track: Track) {
    val accent = prefs.accent(track.color)
    val base = MaterialTheme.colorScheme.background
    val shape = RoundedCornerShape(16.dp * minOf(1.4f, prefs.corners))
    var progress by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(track.id, player.playing) {
        do {
            progress = (player.position / maxOf(1.0, player.duration)).toFloat().coerceIn(0f, 1f)
            delay(500)
        } while (player.playing)
    }
    Row(
        Modifier.padding(horizontal = 10.dp, vertical = 4.dp).fillMaxWidth().height(60.dp).shadow(8.dp, shape)
            .background(accent.copy(alpha = 0.2f).compositeOver(MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f).compositeOver(base)))
            .drawWithContent {
                drawContent()
                drawRect(accent, androidx.compose.ui.geometry.Offset(0f, size.height - 2.dp.toPx()), Size(size.width * progress, 2.dp.toPx()))
            }
            .pointerInput(Unit) { detectVerticalDragGestures { _, by -> if (by < -8) ui.playerOpen = true } }
            .clickable { ui.playerOpen = true }.semantics { contentDescription = "Open the player" }
            .padding(start = 8.dp, end = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Cover(track.cover, track.color, 44.dp, shape = rounded(8.dp))
        Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
            Text(track.title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(track.artist, color = Styles.quiet, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        IconButton(player::toggle) {
            if (player.waiting && player.playing) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.5.dp)
            else Icon(if (player.playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow, if (player.playing) "Pause" else "Play", Modifier.size(30.dp))
        }
        IconButton(player::next) { Icon(Icons.Rounded.SkipNext, "Next song", Modifier.size(28.dp)) }
    }
}

/** A short message that goes away by itself. */
@Composable
private fun NoticeBar(modifier: Modifier) {
    val notice = ui.notice
    var last by remember { mutableStateOf(notice) }
    if (notice != null) last = notice
    LaunchedEffect(notice) {
        if (notice == null) return@LaunchedEffect
        delay(if (notice.button == null) 3000 else 7000)
        if (ui.notice === notice) ui.notice = null
    }
    AnimatedVisibility(notice != null, modifier, enter = slideInVertically { -it } + fadeIn(), exit = slideOutVertically { -it } + fadeOut()) {
        val shown = last ?: return@AnimatedVisibility
        Row(
            Modifier.statusBarsPadding().padding(horizontal = 16.dp, vertical = 8.dp).shadow(12.dp, RoundedCornerShape(22.dp))
                .background(MaterialTheme.colorScheme.surfaceContainerHighest).clickable { ui.notice = null }.padding(horizontal = 18.dp, vertical = 12.dp),
            Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
        ) {
            Text(shown.text, Modifier.weight(1f, fill = false), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
            shown.button?.let { button -> Tap(button) { ui.notice = null; shown.action() } }
        }
    }
}
