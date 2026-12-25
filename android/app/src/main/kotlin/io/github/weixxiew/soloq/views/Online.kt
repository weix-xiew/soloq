package io.github.weixxiew.soloq

import android.content.ClipboardManager
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.PlaylistAdd
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.Album
import androidx.compose.material.icons.rounded.CardGiftcard
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ContentPaste
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SearchOff
import androidx.compose.material.icons.rounded.WifiOff
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job as Work
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.put

/** One field for everything: the songs on this phone, YouTube Music, pasted links and playlists from friends. */
class Finder(private val scope: CoroutineScope) {
    enum class Kind { All, Songs, Artists, Albums, Playlists }

    var text by mutableStateOf("")
        private set
    var kind by mutableStateOf(Kind.All)
        private set
    var found by mutableStateOf<Found?>(null)
        private set
    var songs by mutableStateOf(emptyList<Int>())
        private set
    var link by mutableStateOf<Ui.Page?>(null)
        private set
    var ideas by mutableStateOf(emptyList<String>())
        private set
    var looking by mutableStateOf(false)
        private set
    var problem by mutableStateOf<String?>(null)
        private set
    private var work: Work? = null

    val asked get() = text.trim()

    fun ask(text: String, kind: Kind = this.kind) {
        val same = text.trim() == asked && kind == this.kind
        this.text = text
        this.kind = kind
        if (!same) look()
    }

    fun remember() {
        if (asked.isEmpty() || isYouTubeLink(asked) || ShareCode.find(asked) != null) return
        prefs.searches = (listOf(asked) + (prefs.searches - asked)).take(8)
    }

    fun look() {
        work?.cancel()
        problem = null
        link = null
        looking = false
        val question = asked
        if (question.isEmpty()) return clear()
        val code = ShareCode.find(question)
        if (code != null) {
            clear()
            if (code.ids.isEmpty()) problem = "This code isn't complete. Copy the whole code and try again." else link = Ui.Page.Shared(question)
            return
        }
        work = scope.launch {
            delay(350) // until the typing pauses
            looking = true
            try {
                if (isYouTubeLink(question)) open(question) else search(question)
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                clear()
                problem = error.message
            }
            looking = false
        }
    }

    private fun clear() {
        found = null
        songs = emptyList()
        ideas = emptyList()
    }

    private suspend fun search(question: String) = coroutineScope {
        val more = async { runCatching { Engine.get<List<String>>("/api/yt/suggest", mapOf("q" to question)) }.getOrDefault(emptyList()) }
        val answer: Found = Engine.get("/api/yt/search", mapOf("q" to question, "type" to kind.name.lowercase()))
        songs = store.adopt(answer.songs)
        found = answer
        ideas = more.await().filter { it != question.lowercase() }
    }

    @Serializable
    private class Answer(val kind: String, val id: String? = null, val track: OnlineTrack? = null, val playlistId: String? = null)

    private suspend fun open(address: String) {
        val answer: Answer = Engine.get("/api/yt/resolve", mapOf("url" to address))
        clear()
        songs = answer.track?.let { store.adopt(listOf(it)) } ?: emptyList()
        val id = answer.id ?: answer.playlistId
        link = when {
            id == null -> null
            answer.kind == "artist" -> Ui.Page.OnlineArtist(id)
            answer.kind == "album" -> Ui.Page.OnlineAlbum(id)
            else -> Ui.Page.OnlinePlaylist(id)
        }
    }
}

@Composable
fun SearchPage() {
    val finder = app.finder
    val focus = LocalFocusManager.current
    val own = remember(finder.asked, store.tracks) { store.search(finder.asked) }
    val state = rememberLazyListState()
    LaunchedEffect(state.isScrollInProgress) { if (state.isScrollInProgress) focus.clearFocus() } // the keyboard makes room
    val leave = { focus.clearFocus(); finder.remember() }
    Page("Search", big = true, state = state) {
        item("field") {
            TextField(
                finder.text, finder::ask, Modifier.fillMaxWidth().padding(horizontal = side).padding(bottom = 8.dp),
                placeholder = { Text("Songs, artists, albums or a link", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                leadingIcon = { Icon(Icons.Rounded.Search, null) },
                trailingIcon = { if (finder.text.isNotEmpty()) IconButton({ finder.ask("") }) { Icon(Icons.Rounded.Close, "Clear") } },
                singleLine = true, shape = rounded(16.dp),
                keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions(onSearch = { leave() }),
                colors = TextFieldDefaults.colors(focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent),
            )
        }
        if (finder.asked.isEmpty()) start(finder) else results(finder, own, leave)
    }
}

private fun LazyListScope.start(finder: Finder) {
    item("paste") {
        val context = LocalContext.current
        Column(Modifier.padding(horizontal = side, vertical = 8.dp).fillMaxWidth().clip(rounded(18.dp)).background(Styles.card).padding(18.dp), Arrangement.spacedBy(8.dp)) {
            Text("Paste a link", style = MaterialTheme.typography.titleMedium)
            Text("A song, album or playlist from YouTube or YouTube Music, or a playlist a friend shared from SoloQ.", color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
            Pill("Paste", Icons.Rounded.ContentPaste, Modifier.padding(top = 4.dp)) {
                val clip = context.getSystemService(ClipboardManager::class.java).primaryClip
                val text = if (clip != null && clip.itemCount > 0) clip.getItemAt(0).coerceToText(context).toString().trim() else ""
                if (text.isEmpty()) ui.say("There is nothing to paste") else finder.ask(text)
            }
        }
    }
    if (prefs.searches.isEmpty()) return
    item("recent") { Heading("Recent searches") { Tap("Clear") { prefs.searches = emptyList() } } }
    items(prefs.searches, { "recent $it" }) { Idea(it, Icons.Rounded.History) { finder.ask(it) } }
}

@Composable
private fun Idea(text: String, icon: ImageVector, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = side, vertical = 12.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
        Icon(icon, null, tint = Styles.quiet)
        Text(text, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

private fun LazyListScope.results(finder: Finder, own: List<Track>, leave: () -> Unit) {
    val kind = finder.kind
    val found = finder.found
    val link = finder.link
    if (link == null && !isYouTubeLink(finder.asked)) item("kinds") {
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = side, vertical = 4.dp), Arrangement.spacedBy(8.dp)) {
            for (one in Finder.Kind.entries) {
                val on = one == kind
                Text(
                    one.name, Modifier.clip(CircleShape).background(if (on) Styles.accent else MaterialTheme.colorScheme.onSurface.copy(alpha = 0.1f)).clickable { finder.ask(finder.text, one) }
                        .semantics { selected = on }.padding(horizontal = 16.dp, vertical = 9.dp),
                    color = if (on) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.labelLarge,
                )
            }
        }
    }
    if (link != null) item("link") {
        val (title, icon) = when (link) {
            is Ui.Page.OnlineArtist -> "Open the artist" to Icons.Rounded.Person
            is Ui.Page.OnlineAlbum -> "Open the album" to Icons.Rounded.Album
            is Ui.Page.Shared -> (ShareCode.find(link.code)?.name ?: "Shared playlist") to Icons.Rounded.CardGiftcard
            else -> "Open the playlist" to Icons.AutoMirrored.Rounded.QueueMusic
        }
        ListRow(title, if (link is Ui.Page.Shared) "A playlist shared from SoloQ" else "From YouTube", onClick = { leave(); ui.go(link) }, lead = { IconCover(icon) })
    }
    if ((kind == Finder.Kind.All || kind == Finder.Kind.Songs) && own.isNotEmpty()) {
        item("own") { Heading("On this phone", 14.dp) }
        items(own.take(if (kind == Finder.Kind.All) 4 else 50), { "own ${it.id}" }) { track -> TrackRow(track) { leave(); player.play(own, track, from = "Search") } }
    }
    val tracks = store.tracks(finder.songs)
    if (tracks.isNotEmpty()) {
        if (found != null) item("songs") { Heading("Songs", 14.dp) }
        items(tracks.take(if (kind == Finder.Kind.All && found != null) 6 else 100), { "song ${it.id}" }) { track ->
            TrackRow(track) { leave(); player.play(if (found == null) listOf(track) else tracks, track, from = "Search") }
        }
    }
    if (found != null) {
        if (found.artists.isNotEmpty()) item("artists") { Heading("Artists") }
        items(found.artists.filter { it.id != null }) { artist ->
            ListRow(artist.name, artist.subtitle ?: "Artist", onClick = { leave(); ui.go(Ui.Page.OnlineArtist(artist.id!!)) }, lead = { Cover(artist.thumb, null, 54.dp, shape = CircleShape, icon = Icons.Rounded.Person) })
        }
        if (found.albums.isNotEmpty()) item("albums") { Heading("Albums") }
        albums(found.albums)
        if (found.playlists.isNotEmpty()) item("playlists") { Heading("Playlists") }
        items(found.playlists.filter { it.id != null }) { playlist ->
            ListRow(playlist.title, listOfNotNull(playlist.author, playlist.count?.songs()).joinToString(" · "), onClick = { leave(); ui.go(Ui.Page.OnlinePlaylist(playlist.id!!)) }, lead = { Cover(playlist.thumb, null, 54.dp, shape = rounded(8.dp), icon = Icons.AutoMirrored.Rounded.QueueMusic) })
        }
        if (finder.ideas.isNotEmpty()) item("ideas") { Heading("Did you mean") }
        items(finder.ideas.take(6), { "idea $it" }) { Idea(it, Icons.Rounded.Search) { finder.ask(it) } }
    }
    val problem = finder.problem
    if (problem != null) item("problem") { Nothing(Icons.Rounded.WifiOff, "No results from YouTube Music", problem, "Try again", onClick = finder::look) }
    else if (finder.looking && found == null) item("looking") { Waiting() }
    else if (found != null && found.empty && own.isEmpty()) item("nothing") { Nothing(Icons.Rounded.SearchOff, "No results for “${finder.asked}”", "Check the spelling or try other words.") }
}

private fun LazyListScope.albums(albums: List<OnlineAlbum>) = items(albums.filter { it.id != null }) { album ->
    ListRow(album.title, album.detail, onClick = { ui.go(Ui.Page.OnlineAlbum(album.id!!)) }, lead = { Cover(album.thumb, null, 54.dp, shape = rounded(8.dp), icon = Icons.Rounded.Album) })
}

// Pages of YouTube

/** What has been loaded, so that going back shows it at once. */
private val loaded = object : LinkedHashMap<Ui.Page, Any>() {
    override fun removeEldestEntry(eldest: Map.Entry<Ui.Page, Any>) = size > 30
}

/** Shows a page once it has arrived, and why it didn't. */
@Composable
private fun <Value : Any> Loading(page: Ui.Page, load: suspend () -> Value, content: @Composable (Value) -> Unit) {
    @Suppress("UNCHECKED_CAST")
    var value by remember(page) { mutableStateOf(loaded[page] as Value?) }
    var problem by remember(page) { mutableStateOf<String?>(null) }
    value?.let { return content(it) }
    Page("") {
        item {
            val text = problem
            if (text != null) Nothing(Icons.Rounded.WifiOff, "This page didn't load", text, "Try again") { problem = null } else Waiting(Modifier.padding(top = 120.dp))
        }
    }
    LaunchedEffect(page, problem == null) {
        if (problem != null) return@LaunchedEffect
        try {
            value = load().also { loaded[page] = it }
        } catch (error: CancellationException) {
            throw error
        } catch (error: Exception) {
            problem = error.message ?: "Something went wrong."
        }
    }
}

private class Songs<About>(val about: About, val ids: List<Int>)

/** An album or playlist of YouTube, or a playlist from a friend. */
@Composable
fun OnlineListPage(page: Ui.Page) = Loading(page, { fetch(page).let { Songs(it, store.adopt(it.tracks)) } }) { songs ->
    val list = songs.about
    val album = page is Ui.Page.OnlineAlbum
    val tracks = store.tracks(songs.ids)
    val missing = tracks.filter { it.online && store.playable(it.id) }
    val by = list.artists?.joinToString(", ") { it.name } ?: list.author
    // An album goes to the library; a playlist also becomes a playlist here, with its songs in the same order.
    val keep = {
        val all = if (album) tracks.filter { it.online }.mapNotNull { store.song(it.id) } else list.tracks.filter { it.available && it.videoId != null }
        ui.download(all, if (album) null else Store.Target.New(list.title, (page as? Ui.Page.OnlinePlaylist)?.id))
    }
    CollectionPage(
        list.title, tracks, tracks.firstNotNullOfOrNull { it.color }, listOfNotNull(by, list.year?.toString()).joinToString(" · "), numbered = album, hint = "There are no songs here that can be played.",
        cover = { Cover(list.thumb, null, 220.dp, BigCover, rounded(16.dp), if (album) Icons.Rounded.Album else Icons.AutoMirrored.Rounded.QueueMusic) },
        extra = {
            Row(Modifier.padding(top = 12.dp), Arrangement.spacedBy(12.dp)) {
                Pill(
                    if (missing.isNotEmpty()) "Download " + (if (missing.size == tracks.size) "all" else missing.size.songs()) else if (album) "In your library" else "Add as a playlist",
                    if (missing.isEmpty() && album) Icons.Rounded.Check else Icons.Rounded.Download, Modifier.weight(1f), filled = false, enabled = tracks.isNotEmpty() && (missing.isNotEmpty() || !album), onClick = keep,
                )
                if (album) Pill("", Icons.AutoMirrored.Rounded.PlaylistAdd, filled = false) { ui.sheet = Ui.Sheet.Add(tracks) }
            }
        },
    )
}

private suspend fun fetch(page: Ui.Page): OnlineList = when (page) {
    is Ui.Page.OnlineAlbum -> Engine.get("/api/yt/album/${Uri.encode(page.id)}")
    is Ui.Page.OnlinePlaylist -> Engine.get("/api/yt/playlist/${Uri.encode(page.id)}")
    is Ui.Page.Shared -> {
        val code = ShareCode.find(page.code)?.takeIf { it.ids.isNotEmpty() } ?: throw Problem("invalid", "This code isn't complete.")
        val tracks: List<OnlineTrack> = Engine.ask("POST", "/api/yt/songs") { put("ids", json.encodeToJsonElement(code.ids)) }
        OnlineList(code.name, author = "Shared playlist", thumb = tracks.firstNotNullOfOrNull { it.thumb }, tracks = tracks)
    }
    else -> error("Not a list")
}

@Composable
fun OnlineArtistPage(page: Ui.Page.OnlineArtist) = Loading(page, { Engine.get<ArtistPage>("/api/yt/artist/${Uri.encode(page.id)}").let { Songs(it, store.adopt(it.songs)) } }) { songs ->
    val artist = songs.about
    val tracks = store.tracks(songs.ids)
    CollectionPage(
        artist.name, tracks, tracks.firstNotNullOfOrNull { it.color }, artist.subtitle.orEmpty(), hint = "YouTube Music lists no songs here.",
        cover = { Cover(artist.thumb, null, 220.dp, Modifier.shadow(22.dp, CircleShape), CircleShape, Icons.Rounded.Person) },
    ) {
        if (artist.albums.isNotEmpty()) item("albums") { Heading("Albums") }
        albums(artist.albums)
        if (artist.singles.isNotEmpty()) item("singles") { Heading("Singles and EPs") }
        albums(artist.singles)
    }
}
