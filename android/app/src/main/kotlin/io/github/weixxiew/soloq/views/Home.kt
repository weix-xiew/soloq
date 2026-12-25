package io.github.weixxiew.soloq

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Computer
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material.icons.rounded.WifiOff
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import java.time.LocalTime

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomePage() {
    val scope = rememberCoroutineScope()
    var refreshing by remember { mutableStateOf(false) }
    val greeting = remember {
        when (LocalTime.now().hour) {
            in 5..11 -> "Good morning"
            in 12..17 -> "Good afternoon"
            else -> "Good evening"
        }
    }
    PullToRefreshBox(refreshing, {
        scope.launch {
            refreshing = true
            quietly { store.loadRecommendations() }
            refreshing = false
        }
    }) {
        Page(greeting, player.current?.color ?: prefs.theme.accent, big = true) {
            item("news") {
                Column(Modifier.padding(horizontal = side), Arrangement.spacedBy(10.dp)) {
                    UpdateBanner()
                    SyncBanner()
                    DownloadsBanner()
                }
            }
            val failure = store.failure
            if (failure != null) item { Nothing(Icons.Rounded.ErrorOutline, "SoloQ couldn't start", failure) }
            else if (store.tracks.isEmpty()) item { if (store.ready) Welcome() else Waiting() }
            else {
                if (prefs.shows(Prefs.Shelf.Shortcuts)) item("shortcuts") { Shortcuts() }
                if (prefs.shows(Prefs.Shelf.Played)) shelf("Recently played", store.recentlyPlayed)
            }
            if (prefs.shows(Prefs.Shelf.Recommended)) shelf("Recommended for you", store.tracks(store.recommended))
            if (prefs.shows(Prefs.Shelf.Added)) shelf("Recently added", store.recentlyAdded)
            if (prefs.shows(Prefs.Shelf.Most)) shelf("Most played", store.mostPlayed)
        }
    }
}

@Composable
private fun Shortcuts() {
    Column(Modifier.padding(horizontal = side, vertical = 8.dp), Arrangement.spacedBy(10.dp)) {
        for (row in (listOf<Playlist?>(null) + store.playlists.take(7)).chunked(2)) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            for (playlist in row) Row(
                Modifier.weight(1f).height(56.dp).clip(rounded(10.dp)).background(MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f))
                    .clickable { ui.go(if (playlist == null) Ui.Page.Liked else Ui.Page.List(playlist.id)) },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (playlist == null) LikedCover(56.dp, radius = 0.dp) else PlaylistCover(playlist, 56.dp, radius = 0.dp)
                Text(playlist?.name ?: "Liked songs", Modifier.padding(horizontal = 10.dp), style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            if (row.size == 1) Spacer(Modifier.weight(1f))
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
private fun LazyListScope.shelf(title: String, tracks: List<Track>) {
    if (tracks.isEmpty()) return
    item(title) {
        Heading(title, 22.dp)
        val row = rememberLazyListState()
        LaunchedEffect(tracks.first().id) { row.scrollToItem(0) } // what is new is at the beginning
        LazyRow(state = row, contentPadding = PaddingValues(horizontal = side - 6.dp)) {
            items(tracks, { it.id }) { track ->
                Column(
                    Modifier.clip(rounded(14.dp)).combinedClickable(onLongClick = { ui.sheet = Ui.Sheet.OfTrack(track) }) { player.play(tracks, track, from = title) }
                        .padding(6.dp).width(142.dp),
                ) {
                    Cover(track.cover, track.color, 142.dp, shape = rounded(12.dp))
                    Text(
                        track.title, Modifier.padding(top = 8.dp), style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        color = if (player.current?.id == track.id) Styles.accent else MaterialTheme.colorScheme.onSurface,
                    )
                    Text(track.artist, color = Styles.quiet, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
}

/** The first page of a new app. */
@Composable
private fun Welcome() {
    Column(Modifier.padding(horizontal = 28.dp, vertical = 36.dp), Arrangement.spacedBy(12.dp), Alignment.CenterHorizontally) {
        Mark(96.dp)
        Text("Your music, on your phone", Modifier.padding(top = 12.dp), textAlign = TextAlign.Center, style = MaterialTheme.typography.headlineSmall)
        Text("Search YouTube Music, play right away, and download what you want to keep.", Modifier.padding(bottom = 12.dp), color = Styles.quiet, textAlign = TextAlign.Center)
        Pill("Find music", Icons.Rounded.Search, Modifier.fillMaxWidth()) { ui.open(Ui.Tab.Search) }
        Pill("Copy from my computer", Icons.Rounded.Computer, Modifier.fillMaxWidth(), filled = false) { ui.go(Ui.Page.Computer) }
    }
}

// What is going on

@Composable
private fun Card(onClick: (() -> Unit)? = null, content: @Composable RowScope.() -> Unit) {
    val tap = if (onClick == null) Modifier else Modifier.clickable(onClick = onClick)
    Row(
        Modifier.fillMaxWidth().clip(rounded(14.dp)).background(MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f)).then(tap).padding(start = 14.dp, end = 8.dp, top = 8.dp, bottom = 8.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically, content,
    )
}

@Composable
private fun RowScope.Says(text: String, icon: ImageVector? = null, lines: Int = 5) {
    if (icon == null) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.5.dp) else Icon(icon, null, tint = Styles.accent)
    Text(text, Modifier.weight(1f).padding(vertical = 8.dp), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium, maxLines = lines, overflow = TextOverflow.Ellipsis)
}

/** Copying from the computer. Not there when there is nothing to say. */
@Composable
private fun SyncBanner() = when (val stage = sync.stage) {
    Sync.Stage.Idle -> {}
    Sync.Stage.Connecting -> Card { Says("Looking for your computer…") }
    is Sync.Stage.Songs -> Copying("Copying songs", "It goes on when you leave the app.", stage.done, stage.total)
    is Sync.Stage.Words -> if (stage.total == 0) Card { Says("Copying lyrics…") } else Copying("Copying lyrics", "Your music is ready to play.", stage.done, stage.total)
    is Sync.Stage.Failed -> Card { Says(stage.message, Icons.Rounded.WifiOff); Tap("Retry") { sync.start() } }
    is Sync.Stage.Done -> Card {
        val news = if (stage.added == 0) "Everything is up to date." else "${stage.added.songs()} copied."
        Says(if (stage.missing == 0) news else "$news ${stage.missing.songs()} couldn't be copied because the file is missing on the computer.", Icons.Rounded.CheckCircle)
        IconButton(sync::cancel) { Icon(Icons.Rounded.Close, "Close", Modifier.size(18.dp)) }
    }
}

@Composable
private fun Copying(title: String, hint: String, done: Int, total: Int) = Card {
    Column(Modifier.weight(1f).padding(end = 6.dp, bottom = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            Text("$done of $total", color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
            Tap("Stop") { sync.cancel() }
        }
        LinearProgressIndicator({ done / maxOf(1f, total.toFloat()) }, Modifier.fillMaxWidth(), drawStopIndicator = {})
        Text(hint, Modifier.padding(top = 8.dp), color = Styles.quiet, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun DownloadsBanner() {
    val active = store.activeJobs
    if (active.isNotEmpty()) Card({ ui.go(Ui.Page.Downloads) }) {
        Says("Downloading " + if (active.size == 1) active[0].title else active.size.songs(), lines = 1)
        Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null, tint = Styles.quiet)
    }
}

@Composable
private fun UpdateBanner() {
    val new = app.updates.new ?: return
    Card {
        val progress = app.updates.progress
        Says(if (progress == null) "SoloQ ${new.version} is here" else "Downloading SoloQ ${new.version}, ${(progress * 100).toInt()} %", Icons.Rounded.SystemUpdate)
        if (progress == null) Tap("Update") { app.updates.install() }
    }
}
