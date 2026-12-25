package io.github.weixxiew.soloq

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshots.SnapshotStateList
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.serialization.json.put

/** What is open, and what the app says or asks. */
class Ui(private val store: Store, start: Tab, private val scope: CoroutineScope) {
    enum class Tab { Home, Library, Search, Settings }

    /** What can be opened on top of the four tabs. */
    sealed interface Page {
        data class List(val id: Int) : Page
        data class Release(val album: Album) : Page
        data class Person(val artist: Artist) : Page
        data class OnlineArtist(val id: String) : Page
        data class OnlineAlbum(val id: String) : Page
        data class OnlinePlaylist(val id: String) : Page

        /** A playlist from a friend. */
        data class Shared(val code: String) : Page
        data object Liked : Page
        data object Downloads : Page
        data object Appearance : Page
        data object Computer : Page
    }

    /** A page in the history of a tab. The same page can be there twice. */
    data class Place(val page: Page, val number: Int)

    sealed interface Sheet {
        class Add(val tracks: kotlin.collections.List<Track>) : Sheet
        class Edit(val track: Track) : Sheet
        class New(val tracks: kotlin.collections.List<Track>) : Sheet
        class Arrange(val playlist: Playlist) : Sheet
        class OfTrack(val track: Track, val remove: (() -> Unit)? = null, val playing: Boolean = false) : Sheet
        class OfPlaylist(val id: Int) : Sheet
        class Own(val look: Look) : Sheet
        data object Sleep : Sheet
        data object Queue : Sheet
    }

    class Question(val title: String, val text: String, val button: String, val destructive: Boolean = true, val action: () -> Unit)
    class Notice(val text: String, val button: String? = null, val action: () -> Unit = {})

    var tab by mutableStateOf(start)
        private set
    private val stacks = Tab.entries.associateWith { mutableStateListOf<Place>() }
    val pages: SnapshotStateList<Place> get() = stacks.getValue(tab)
    private var opened = 0
    var playerOpen by mutableStateOf(false)
    var sheet by mutableStateOf<Sheet?>(null)
    var question by mutableStateOf<Question?>(null)
    var notice by mutableStateOf<Notice?>(null)

    /** A second tap on the same tab goes back to its first page. */
    fun open(tab: Tab) {
        if (tab == this.tab) pages.clear() else this.tab = tab
    }

    /** Opens a page where the user is now, also from the page of the song. */
    fun go(page: Page) {
        playerOpen = false
        sheet = null
        if (pages.lastOrNull()?.page != page) pages.add(Place(page, ++opened))
    }

    fun back() { pages.removeLastOrNull() }

    fun say(text: String, button: String? = null, action: () -> Unit = {}) { notice = Notice(text, button, action) }

    /** Does something that can go wrong, and says so if it does. */
    fun attempt(work: suspend () -> Unit) {
        scope.launch {
            try {
                work()
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                log("Didn't work", error)
                say(error.message ?: "Something went wrong. Try again.")
            }
        }
    }

    // Downloads

    /** The first download ever asks whether the user has the right to copy the music. */
    fun download(songs: List<OnlineTrack>, into: Store.Target? = null, force: Boolean = false) {
        if (!store.settings.rights_ack) {
            question = Question(
                "Before your first download",
                "Download only music you have the right to copy: your own recordings, songs under a free licence, or songs whose owner allows it. YouTube's terms and the copyright law of your country apply to everything you save.",
                "I understand", destructive = false,
            ) {
                attempt {
                    store.change { put("rights_ack", true) }
                    download(songs, into, force)
                }
            }
            return
        }
        attempt {
            val result = store.download(songs, into, force)
            val similar = result.duplicates.filter { it.reason == "similar" }.map { it.videoId }.toSet()
            val again = songs.filter { it.videoId in similar }
            val text = describe(songs, result, similar.size)
            if (again.isEmpty()) say(text) else say(text, "Download anyway") { download(again, into, force = true) }
        }
    }

    private fun describe(songs: List<OnlineTrack>, result: Store.Queued, similar: Int): String {
        val same = result.duplicates.size - similar
        val parts = mutableListOf<String>()
        if (result.queued > 0) {
            val known = result.duplicates.map { it.videoId }.toSet()
            parts += "Downloading ${songs.firstOrNull { it.videoId !in known }?.title?.takeIf { result.queued == 1 } ?: result.queued.songs()}"
        } else if (result.duplicates.isEmpty()) return "There is nothing to download here"
        if (same > 0) parts += if (same == 1 && songs.size == 1) "Already in your library or downloads" else "${same.songs()} already in your library or downloads"
        if (similar > 0) parts += if (similar == 1 && songs.size == 1) "You seem to have this song already" else "${similar.songs()} like ones you already have"
        return parts.joinToString(". ")
    }

    /** Into a playlist: songs of the library at once, the others as soon as they are downloaded. */
    fun add(tracks: List<Track>, playlist: Playlist) {
        val own = tracks.filter { !it.online }.map { it.id }
        val songs = tracks.filter { it.online }.mapNotNull { store.song(it.id) }
        if (own.isNotEmpty()) attempt {
            store.add(own, playlist)
            if (songs.isEmpty()) say("Added to ${playlist.name}")
        }
        if (songs.isNotEmpty()) download(songs, Store.Target.Existing(playlist.id))
    }

    fun delete(track: Track) {
        question = Question("Delete “${track.title}”?", "The music is removed from this phone.", "Delete") { attempt { store.delete(listOf(track.id)) } }
    }

    fun delete(playlist: Playlist) {
        question = Question("Delete “${playlist.name}”?", "The songs stay in your library.", "Delete") {
            attempt {
                store.delete(playlist)
                for (stack in stacks.values) stack.removeAll { it.page == Page.List(playlist.id) }
            }
        }
    }
}

fun Int.songs() = if (this == 1) "1 song" else "$this songs"

/** 3:05 */
fun Double.clock(): String {
    val seconds = if (isFinite()) toInt() else 0
    return if (seconds >= 3600) "%d:%02d:%02d".format(seconds / 3600, seconds / 60 % 60, seconds % 60) else "%d:%02d".format(seconds / 60, seconds % 60)
}

/** "42 songs, 2 hr 10 min" */
fun summary(tracks: List<Track>): String {
    val minutes = (tracks.sumOf { it.duration } / 60).toInt()
    return "${tracks.size.songs()}, " + if (minutes >= 60) "${minutes / 60} hr ${minutes % 60} min" else "$minutes min"
}

private val asked = Regex("=w\\d+-h\\d+")

/** Google's image server sends the size it is asked for. */
fun sized(address: String, pixels: Int) = address.replace(asked, "=w$pixels-h$pixels")
