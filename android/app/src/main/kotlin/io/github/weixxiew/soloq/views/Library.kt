package io.github.weixxiew.soloq

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AddCircleOutline
import androidx.compose.material.icons.rounded.Album
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.SwapVert
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState

private enum class Order(val title: String) { Title("Title"), Artist("Artist"), Added("Recently added"), Plays("Most played") }

/** Some words of which one is chosen. */
@Composable
fun Choice(options: List<String>, chosen: Int, modifier: Modifier = Modifier, choose: (Int) -> Unit) {
    Row(modifier.clip(CircleShape).background(MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f)).padding(4.dp)) {
        options.forEachIndexed { at, option ->
            val on = at == chosen
            Text(
                option,
                Modifier.weight(1f).clip(CircleShape).background(if (on) Styles.accent else Color.Transparent).clickable(role = Role.Tab) { choose(at) }.semantics { selected = on }.padding(vertical = 9.dp),
                color = if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
                textAlign = TextAlign.Center, style = MaterialTheme.typography.labelLarge, maxLines = 1,
            )
        }
    }
}

@Composable
fun LibraryPage() {
    var part by rememberSaveable { mutableIntStateOf(0) }
    var playlists by remember(store.playlists) { mutableStateOf(store.playlists) }
    val state = rememberLazyListState()
    val moving = rememberReorderableLazyListState(state) { from, to ->
        val at = playlists.indexOfFirst { "list ${it.id}" == from.key }
        val into = playlists.indexOfFirst { "list ${it.id}" == to.key }
        if (at >= 0 && into >= 0) playlists = playlists.toMutableList().apply { add(into, removeAt(at)) }
    }
    val tracks = store.tracks
    val order = Order.entries.firstOrNull { it.name == prefs.songOrder } ?: Order.Title
    val ordered = remember(tracks, order) {
        when (order) {
            Order.Title -> tracks
            Order.Artist -> tracks.byName { it.artist }
            Order.Added -> tracks.sortedByDescending { it.added }
            Order.Plays -> tracks.sortedByDescending { it.plays }
        }
    }
    Page("Library", big = true, state = state, actions = {
        IconButton({ ui.sheet = Ui.Sheet.New(emptyList()) }) { Icon(Icons.Rounded.Add, "New playlist", Modifier.size(28.dp)) }
    }) {
        item("part") { Choice(listOf("Playlists", "Songs", "Albums", "Artists"), part, Modifier.padding(horizontal = side).padding(bottom = 10.dp)) { part = it } }
        when (part) {
            0 -> {
                item("liked") { ListRow("Liked songs", store.liked.size.songs(), onClick = { ui.go(Ui.Page.Liked) }, lead = { LikedCover(54.dp, radius = 8.dp) }) }
                item("downloads") {
                    val active = store.activeJobs.size
                    ListRow("Downloads", if (active == 0) "Songs on their way to this phone" else "${active.songs()} to go", onClick = { ui.go(Ui.Page.Downloads) }, lead = { IconCover(Icons.Rounded.Download) })
                }
                items(playlists, { "list ${it.id}" }) { playlist ->
                    ReorderableItem(moving, "list ${playlist.id}") { held ->
                        ListRow(
                            playlist.name, store.tracks(playlist).size.songs(),
                            Modifier.background(if (held) MaterialTheme.colorScheme.surfaceContainerHigh else Color.Transparent)
                                .longPressDraggableHandle(onDragStopped = { val ids = playlists.map { it.id }; ui.attempt { store.arrangePlaylists(ids) } }),
                            onClick = { ui.go(Ui.Page.List(playlist.id)) }, lead = { PlaylistCover(playlist, 54.dp, radius = 8.dp) },
                        ) { IconButton({ ui.sheet = Ui.Sheet.OfPlaylist(playlist.id) }) { Icon(Icons.Rounded.MoreVert, "More about ${playlist.name}", tint = Styles.quiet) } }
                    }
                }
                item("new") { ListRow("Create a playlist", "", titleColor = Styles.accent, onClick = { ui.sheet = Ui.Sheet.New(emptyList()) }, lead = { IconCover(Icons.Rounded.Add) }) }
            }
            1 -> if (ordered.isEmpty()) item { NoMusic("No songs yet") } else {
                item("play") {
                    Column(Modifier.padding(horizontal = side)) {
                        PlayButtons(ordered, "All songs")
                        Row(Modifier.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(remember(ordered) { summary(ordered) }, Modifier.weight(1f), color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
                            var open by remember { mutableStateOf(false) }
                            Box {
                                Row(Modifier.clip(CircleShape).clickable { open = true }.padding(8.dp), Arrangement.spacedBy(4.dp), Alignment.CenterVertically) {
                                    Icon(Icons.Rounded.SwapVert, null, Modifier.size(18.dp), tint = Styles.accent)
                                    Text(order.title, color = Styles.accent, style = MaterialTheme.typography.labelLarge)
                                }
                                DropdownMenu(open, { open = false }) {
                                    for (one in Order.entries) DropdownMenuItem({ Text(one.title) }, { prefs.songOrder = one.name; open = false }, trailingIcon = { if (one == order) Icon(Icons.Rounded.Check, null) })
                                }
                            }
                        }
                    }
                }
                items(ordered, { it.id }) { track -> TrackRow(track) { player.play(ordered, track, from = "All songs") } }
            }
            2 -> {
                items(store.albums, { it.id }) { AlbumRow(it) }
                if (store.singles.isNotEmpty()) item("singles") { Heading("Singles") }
                items(store.singles, { it.id }) { AlbumRow(it) }
                if (store.albums.isEmpty() && store.singles.isEmpty()) item { NoMusic("No albums yet") }
            }
            3 -> {
                items(store.artists, { it.id }) { artist ->
                    ListRow(artist.name, store.tracks(artist).size.songs(), onClick = { ui.go(Ui.Page.Person(artist)) }, lead = { Cover(store.cover(artist), null, 54.dp, shape = CircleShape, icon = Icons.Rounded.Person) })
                }
                if (store.artists.isEmpty()) item { NoMusic("No artists yet") }
            }
        }
    }
}

@Composable
private fun NoMusic(title: String) = Nothing(Icons.Rounded.MusicNote, title, "Everything you download is here.", "Find music") { ui.open(Ui.Tab.Search) }

@Composable
private fun AlbumRow(album: Album) =
    ListRow(album.title, album.artist, onClick = { ui.go(Ui.Page.Release(album)) }, lead = { Cover(album.cover, album.color, 54.dp, shape = rounded(8.dp), icon = Icons.Rounded.Album) })

/** A big cover, the name, buttons and the songs. Playlists, albums, artists and liked songs all look like this. */
@Composable
fun CollectionPage(
    title: String,
    tracks: List<Track>,
    color: String?,
    subtitle: String = "",
    numbered: Boolean = false,
    hint: String = "Find songs in Search and add them here.",
    remove: ((Track) -> Unit)? = null,
    menu: (() -> Unit)? = null,
    cover: @Composable () -> Unit,
    extra: @Composable ColumnScope.() -> Unit = {},
    more: LazyListScope.() -> Unit = {},
) {
    Page(title, color, actions = { if (menu != null) IconButton(menu) { Icon(Icons.Rounded.MoreVert, "Playlist options") } }) {
        item("top") {
            Column(Modifier.fillMaxWidth().padding(horizontal = side).padding(bottom = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                cover()
                Text(title, Modifier.padding(top = 18.dp), textAlign = TextAlign.Center, style = MaterialTheme.typography.headlineMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                if (subtitle.isNotEmpty()) Text(subtitle, Modifier.padding(top = 2.dp), color = Styles.quiet, textAlign = TextAlign.Center, style = MaterialTheme.typography.titleMedium)
                Text(remember(tracks) { summary(tracks) }, Modifier.padding(top = 4.dp, bottom = 14.dp), color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
                PlayButtons(tracks, title)
                extra()
            }
        }
        itemsIndexed(tracks, { _, track -> track.id }) { at, track ->
            TrackRow(track, if (numbered) track.trackNo ?: (at + 1) else null, remove?.let { { it(track) } }) { player.play(tracks, track, from = title) }
        }
        if (tracks.isEmpty()) item("nothing") { Nothing(Icons.Rounded.MusicNote, "Nothing here yet", hint) }
        more()
    }
}

/** The cover at the top of such a page. */
val BigCover = Modifier.shadow(22.dp, androidx.compose.foundation.shape.RoundedCornerShape(16.dp))

@Composable
fun PlaylistPage(id: Int) {
    val playlist = store.playlist(id) ?: return Page("Playlist") { item { Nothing(Icons.AutoMirrored.Rounded.QueueMusic, "This playlist was deleted") } }
    val tracks = store.tracks(playlist)
    val scope = rememberCoroutineScope()
    var suggested by rememberSaveable { mutableStateOf(emptyList<Int>()) }
    var looking by remember { mutableStateOf(false) }
    suspend fun suggest(more: Boolean) {
        looking = true
        quietly { suggested = store.suggestions(playlist, more) }
        looking = false
    }
    LaunchedEffect(tracks.isEmpty()) { if (tracks.isNotEmpty() && suggested.isEmpty()) suggest(false) }
    // Songs that go with this playlist. They can be played right away and are downloaded into it with one tap.
    val shown = store.tracks(suggested).filter { it.id !in playlist.trackIds }
    CollectionPage(
        playlist.name, tracks, playlist.color ?: tracks.firstOrNull()?.color,
        remove = { track -> ui.attempt { store.remove(listOf(track.id), playlist) } }, menu = { ui.sheet = Ui.Sheet.OfPlaylist(id) },
        cover = { PlaylistCover(playlist, 220.dp, BigCover, 16.dp) },
    ) {
        if (tracks.isEmpty() || (shown.isEmpty() && !looking)) return@CollectionPage
        item("suggested") {
            Heading("Goes well with this", 28.dp) {
                if (looking) CircularProgressIndicator(Modifier.padding(end = 12.dp).size(20.dp), strokeWidth = 2.5.dp) else Tap("Others") { scope.launch { suggest(true) } }
            }
        }
        items(shown.take(10), { "suggested ${it.id}" }) { track ->
            TrackRow(track, end = {
                if (store.job(track.videoId) != null) DownloadMark(track)
                else IconButton({ ui.add(listOf(track), playlist) }, Modifier.size(40.dp)) { Icon(Icons.Rounded.AddCircleOutline, "Add to this playlist", tint = Styles.accent) }
            }) { player.play(shown, track, from = "Recommended") }
        }
    }
}

@Composable
fun AlbumPage(album: Album) = CollectionPage(
    album.title, store.tracks(album), album.color, listOfNotNull(album.artist, album.year?.toString()).joinToString(" · "), numbered = true,
    cover = { Cover(album.cover, album.color, 220.dp, BigCover, rounded(16.dp), Icons.Rounded.Album) },
    extra = { album.ytId?.let { Whole("Show the whole album", Ui.Page.OnlineAlbum(it)) } },
)

@Composable
fun ArtistPage(artist: Artist) {
    val tracks = store.tracks(artist)
    CollectionPage(
        artist.name, tracks, tracks.firstOrNull()?.color,
        cover = { Cover(store.cover(artist), null, 220.dp, Modifier.shadow(22.dp, CircleShape), CircleShape, Icons.Rounded.Person) },
        extra = { artist.ytId?.let { Whole("More from this artist", Ui.Page.OnlineArtist(it)) } },
    )
}

@Composable
fun LikedPage() = CollectionPage("Liked songs", store.liked, prefs.theme.accent, hint = "Tap the heart while a song plays.", cover = { LikedCover(220.dp, BigCover, 16.dp) })

/** From a page of the library to the same one on YouTube Music. */
@Composable
private fun Whole(title: String, page: Ui.Page) {
    Row(Modifier.padding(top = 10.dp).clip(CircleShape).clickable { ui.go(page) }.padding(10.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
        Icon(Icons.Rounded.Public, null, Modifier.size(18.dp), tint = Styles.accent)
        Text(title, color = Styles.accent, style = MaterialTheme.typography.labelLarge)
    }
}
