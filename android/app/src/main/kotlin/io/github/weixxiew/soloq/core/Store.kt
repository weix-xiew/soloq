package io.github.weixxiew.soloq

import android.icu.text.Collator
import android.icu.text.RuleBasedCollator
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job as Work
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.io.File
import java.text.Normalizer

/** The library as the pages show it. The core keeps it; this is what it said last, so that the app opens at once. */
class Store(private val scope: CoroutineScope) {
    @Serializable
    data class Library(val tracks: List<Track> = emptyList(), val albums: List<Album> = emptyList(), val artists: List<Artist> = emptyList())

    @Serializable
    private class Queue(val paused: Boolean = false, val jobs: List<Job> = emptyList())

    @Serializable
    data class Settings(val parallel_downloads: Int = 2, val rights_ack: Boolean = false)

    @Serializable
    private class Bootstrap(val library: Library, val playlists: List<Playlist>, val settings: Settings, val downloads: Queue)

    @Serializable
    private data class Saved(
        val library: Library = Library(),
        val playlists: List<Playlist> = emptyList(),
        /** Where the songs are, below `Disk.core`. */
        val files: Map<Int, String> = emptyMap(),
        val changes: Changes = Changes(),
        val connection: Connection? = null,
        val synced: Long? = null,
    )

    private var saved by mutableStateOf(Saved())
    private var saving: Work? = null

    /** The core has answered. Until then the last known state is shown. */
    var ready by mutableStateOf(false)
        private set
    var failure by mutableStateOf<String?>(null)
        private set
    var byId by mutableStateOf(emptyMap<Int, Track>())
        private set

    /** Songs that can be played now, by title. */
    var tracks by mutableStateOf(emptyList<Track>())
        private set
    var albums by mutableStateOf(emptyList<Album>())
        private set

    /** Releases of which only one song is here; YouTube Music gives every single an album of its own. */
    var singles by mutableStateOf(emptyList<Album>())
        private set
    var artists by mutableStateOf(emptyList<Artist>())
        private set
    var liked by mutableStateOf(emptyList<Track>())
        private set
    var recentlyAdded by mutableStateOf(emptyList<Track>())
        private set
    var recentlyPlayed by mutableStateOf(emptyList<Track>())
        private set
    var mostPlayed by mutableStateOf(emptyList<Track>())
        private set

    /** Songs whose file is gone. */
    var lost by mutableStateOf(emptyList<Track>())
        private set
    var recommended by mutableStateOf(emptyList<Int>())
        private set
    var jobs by mutableStateOf(emptyList<Job>())
        private set
    var downloadsPaused by mutableStateOf(false)
        private set
    var settings by mutableStateOf(Settings())
        private set
    private var albumTracks = emptyMap<Int, List<Track>>()
    private var artistTracks = emptyMap<Int, List<Track>>()
    private var words = emptyMap<Int, String>()
    private var byVideo = emptyMap<String, Int>()

    /** Songs from YouTube that are shown or queued somewhere, by the ids they have here. */
    private var online by mutableStateOf(emptyMap<Int, Pair<OnlineTrack, Track>>())
    private val onlineIds = HashMap<String, Int>()
    private var lastId = 0

    /** Their sound, for those that were fetched since the app was opened. */
    private val heard = HashMap<String, File>()
    private val knownLyrics = HashMap<String, Lyrics>()

    /** Told after every change of the library. */
    var changed: () -> Unit = {}

    init {
        runCatching { json.decodeFromString<Saved>(Disk.state.readText()) }.onSuccess { saved = it }
        rebuild()
    }

    // The core

    /** Runs as long as the app does. */
    suspend fun run() {
        try {
            Engine.ready()
            reload()
            ready = true
        } catch (error: CancellationException) {
            throw error
        } catch (error: Throwable) {
            log("The core didn't start", error)
            failure = error.message ?: error.toString()
            return
        }
        scope.launch { quietly { loadRecommendations() } }
        Engine.events.collect { event -> quietly { apply(event) } }
    }

    suspend fun reload() {
        val all: Bootstrap = Engine.get("/api/bootstrap")
        saved = saved.copy(library = all.library, playlists = all.playlists)
        settings = all.settings
        jobs = all.downloads.jobs
        downloadsPaused = all.downloads.paused
        findFiles()
        rebuild()
        save()
    }

    private suspend fun findFiles() {
        val all: Map<Int, String> = Engine.get("/api/local/paths")
        val home = Disk.core.path + "/"
        saved = saved.copy(files = all.filterValues { it.startsWith(home) }.mapValues { it.value.removePrefix(home) })
    }

    @Serializable
    private class Ids(val ids: List<Int>)

    @Serializable
    private class Id(val id: Int)

    private suspend fun apply(event: Engine.Event) {
        val library = saved.library
        when (event.kind) {
            "library" -> {
                val news: Library = json.decodeFromString(event.data)
                saved = saved.copy(
                    library = Library(merged(library.tracks, news.tracks) { it.id }, merged(library.albums, news.albums) { it.id }, merged(library.artists, news.artists) { it.id }),
                )
                if (news.tracks.isNotEmpty()) quietly { findFiles() }
            }
            "library.removed" -> {
                val gone = json.decodeFromString<Ids>(event.data).ids.toSet()
                saved = saved.copy(
                    library = library.copy(tracks = library.tracks.filter { it.id !in gone }),
                    playlists = saved.playlists.map { list -> list.copy(trackIds = list.trackIds.filter { it !in gone }) },
                )
            }
            "playlist" -> saved = saved.copy(playlists = merged(saved.playlists, listOf(json.decodeFromString<Playlist>(event.data))) { it.id })
            "playlist.removed" -> {
                val gone = json.decodeFromString<Id>(event.data).id
                saved = saved.copy(playlists = saved.playlists.filter { it.id != gone })
            }
            "playlists.order" -> {
                val place = json.decodeFromString<Ids>(event.data).ids.withIndex().associate { it.value to it.index }
                saved = saved.copy(playlists = saved.playlists.sortedBy { place[it.id] ?: Int.MAX_VALUE })
            }
            "download" -> { jobs = merged(jobs, listOf(json.decodeFromString<Job>(event.data))) { it.id }; return }
            "downloads" -> {
                val queue: Queue = json.decodeFromString(event.data)
                jobs = queue.jobs
                downloadsPaused = queue.paused
                return
            }
            "settings" -> { settings = json.decodeFromString(event.data); return }
            "recommendations" -> { recommended = adopt(json.decodeFromString<Suggested>(event.data).tracks); return }
            else -> return
        }
        rebuild()
        save()
    }

    private fun <Item> merged(items: List<Item>, news: List<Item>, id: (Item) -> Int): List<Item> {
        if (news.isEmpty()) return items
        val new = news.associateByTo(LinkedHashMap(), id)
        return items.map { new.remove(id(it)) ?: it } + new.values
    }

    // Reading

    val connection get() = saved.connection
    val synced get() = saved.synced
    val changes get() = saved.changes
    val playlists get() = saved.playlists
    val bytes get() = tracks.sumOf { it.size }

    /** A song by its id. One from YouTube that has been downloaded since is the one in the library. */
    fun track(id: Int): Track? {
        if (id >= 0) return byId[id]
        val track = online[id]?.second ?: return null
        return owned(track.videoId) ?: track
    }

    fun owned(videoId: String): Track? = byId.let { all -> byVideo[videoId]?.let(all::get) }
    fun tracks(ids: List<Int>) = ids.mapNotNull(::track)
    fun playable(id: Int) = if (id < 0) online[id]?.first?.available == true else id in saved.files && id in byId
    fun album(id: Int?) = id?.let { saved.library.albums.firstOrNull { album -> album.id == it } }
    fun artist(id: Int) = saved.library.artists.firstOrNull { it.id == id }
    fun playlist(id: Int) = playlists.firstOrNull { it.id == id }
    fun tracks(playlist: Playlist) = playlist.trackIds.filter(::playable).mapNotNull { byId[it] }
    fun tracks(album: Album) = tracks.let { albumTracks[album.id].orEmpty() }
    fun tracks(artist: Artist) = tracks.let { artistTracks[artist.id].orEmpty() }
    fun cover(artist: Artist) = artist.image ?: tracks(artist).firstNotNullOfOrNull { it.cover }
    fun isLiked(id: Int) = byId[id]?.liked != null

    /** Every word has to be somewhere in the title, artist or album; accents don't matter. */
    fun search(text: String): List<Track> {
        val wanted = text.plain().split(' ').filter { it.isNotEmpty() }
        if (wanted.isEmpty()) return emptyList()
        return tracks.filter { track -> wanted.all { words[track.id]?.contains(it) == true } }.sortedByDescending { it.title.plain().startsWith(wanted[0]) }
    }

    // Songs from YouTube

    /** Gives songs from YouTube ids, so that they can be shown and queued like the others. */
    fun adopt(songs: List<OnlineTrack>): List<Int> {
        val new = HashMap(online)
        val ids = songs.mapNotNull { song ->
            val video = song.videoId ?: return@mapNotNull null
            val id = onlineIds.getOrPut(video) { --lastId }
            new[id] = song to Track(id, video, song.title, song.artist, trackNo = song.trackNo, duration = song.duration ?: 0.0, cover = song.thumb, color = new[id]?.second?.color)
            id
        }
        online = new
        return ids.distinct()
    }

    /** The songs of a saved queue keep their ids. */
    fun restore(songs: List<OnlineTrack>, ids: List<Int>) {
        for ((song, id) in songs.zip(ids)) song.videoId?.let { onlineIds[it] = id }
        lastId = minOf(lastId, ids.minOrNull() ?: 0)
        adopt(songs)
    }

    fun song(id: Int) = online[id]?.first

    /** What the core needs to find songs of the library on YouTube again. */
    fun request(track: Track): OnlineTrack {
        song(track.id)?.let { return it }
        val names = track.artistIds.mapNotNull(::artist).map { Reference(it.name, it.ytId) }
        return OnlineTrack(track.videoId, track.title, names.ifEmpty { listOf(Reference(track.artist)) }, album(track.albumId)?.let { Reference(it.title, it.ytId) }, track.duration)
    }

    /** The sound of a song if it is on the phone already. */
    fun file(track: Track): File? = saved.files[track.id]?.let(Disk.core::resolve) ?: heard[track.videoId]?.takeIf { it.exists() }

    @Serializable
    private class Heard(val file: String)

    /** Fetches a song from YouTube to listen to it once. */
    suspend fun fetch(track: Track): File {
        file(track)?.let { return it }
        val answer: Heard = Engine.ask("POST", "/api/local/listen/${Uri.encode(track.videoId)}")
        return File(answer.file).also { heard[track.videoId] = it }
    }

    @Serializable
    private class Colour(val color: String? = null)

    /** Covers from the internet don't come with their colour. */
    suspend fun findColor(track: Track) {
        val cover = track.cover
        if (!track.online || track.color != null || cover == null) return
        quietly {
            val color = Engine.get<Colour>("/api/yt/color", mapOf("url" to cover)).color
            online[track.id]?.let { (song, known) -> online = online + (track.id to (song to known.copy(color = color))) }
        }
    }

    suspend fun loadRecommendations() { recommended = adopt(Engine.get<Suggested>("/api/recommendations").tracks) }

    // Lyrics

    /** With `words` also looks up when every word is sung, which takes longer. */
    suspend fun lyrics(track: Track, words: Boolean = false): Lyrics {
        val key = track.videoId + if (words) " words" else ""
        knownLyrics[key]?.let { return it }
        val query = buildMap {
            put("title", track.title)
            put("artists", request(track).artists.joinToString("\n") { it.name })
            if (track.duration > 0) put("duration", track.duration.toString())
            if (words) put("words", "1")
        }
        val found: Lyrics = Engine.get("/api/lyrics/${Uri.encode(track.videoId)}", query)
        if (!found.empty) knownLyrics[key] = found
        return found
    }

    // Changes to the library

    fun like(id: Int, liked: Boolean) {
        val track = byId[id] ?: return
        val now = System.currentTimeMillis() / 1000
        saved = saved.copy(
            library = saved.library.copy(tracks = saved.library.tracks.map { if (it.id == id) it.copy(liked = if (liked) now else null) else it }),
            changes = saved.changes.copy(likes = saved.changes.likes + (track.videoId to liked)),
        )
        rebuild()
        save()
        scope.launch { quietly { Engine.send("POST", "/api/tracks/like") { put("ids", ints(listOf(id))); put("liked", liked) } } }
    }

    fun played(id: Int) {
        val track = byId[id] ?: return
        saved = saved.copy(changes = saved.changes.copy(plays = (saved.changes.plays + Changes.Listen(track.videoId, System.currentTimeMillis() / 1000)).takeLast(4000)))
        save()
        scope.launch { quietly { Engine.send("POST", "/api/tracks/$id/play") } }
    }

    private fun ints(ids: List<Int>) = json.encodeToJsonElement(ids)

    suspend fun edit(id: Int, title: String, artists: List<String>, album: String?) {
        Engine.send("PATCH", "/api/tracks/$id") { put("title", title); put("artists", json.encodeToJsonElement(artists)); put("album", album) }
    }

    suspend fun delete(ids: List<Int>) { Engine.send("POST", "/api/tracks/delete") { put("ids", ints(ids)) } }

    suspend fun createPlaylist(name: String, ids: List<Int> = emptyList()): Playlist = Engine.ask("POST", "/api/playlists") { put("name", name); put("trackIds", ints(ids)) }
    suspend fun rename(playlist: Playlist, name: String) { Engine.send("PATCH", "/api/playlists/${playlist.id}") { put("name", name) } }
    suspend fun delete(playlist: Playlist) { Engine.send("DELETE", "/api/playlists/${playlist.id}") }
    suspend fun add(ids: List<Int>, playlist: Playlist) { Engine.send("POST", "/api/playlists/${playlist.id}/tracks") { put("ids", ints(ids)) } }
    suspend fun remove(ids: List<Int>, playlist: Playlist) { Engine.send("POST", "/api/playlists/${playlist.id}/remove") { put("ids", ints(ids)) } }
    suspend fun arrange(playlist: Playlist, ids: List<Int>) { Engine.send("PUT", "/api/playlists/${playlist.id}/order") { put("ids", ints(ids)) } }
    suspend fun arrangePlaylists(ids: List<Int>) { Engine.send("PUT", "/api/playlists/order") { put("ids", ints(ids)) } }

    /** Null goes back to the covers of the songs. */
    suspend fun setCover(playlist: Playlist, picture: ByteArray?) {
        Engine.send(if (picture == null) "DELETE" else "PUT", "/api/playlists/${playlist.id}/cover", body = picture ?: ByteArray(0))
    }

    suspend fun suggestions(playlist: Playlist, more: Boolean): List<Int> =
        adopt(Engine.get<Suggested>("/api/playlists/${playlist.id}/recommendations", if (more) mapOf("more" to "1") else emptyMap()).tracks)

    suspend fun change(settings: JsonObjectBuilder.() -> Unit) { this.settings = Engine.ask("PATCH", "/api/settings", settings) }

    // Downloads

    /** Where downloads go besides the library. */
    sealed interface Target {
        data class Existing(val id: Int) : Target
        data class New(val name: String, val source: String?) : Target
    }

    @Serializable
    class Queued(val queued: Int, val duplicates: List<Duplicate> = emptyList(), val playlistId: Int? = null) {
        @Serializable
        class Duplicate(val videoId: String, val reason: String, val trackId: Int? = null)
    }

    suspend fun download(songs: List<OnlineTrack>, into: Target?, force: Boolean): Queued = Engine.ask("POST", "/api/downloads") {
        put("tracks", json.encodeToJsonElement(songs.filter { it.available && it.videoId != null }))
        put("force", force)
        when (into) {
            is Target.Existing -> putJsonObject("playlist") { put("id", into.id) }
            is Target.New -> putJsonObject("playlist") { put("name", into.name); put("sourceId", into.source) }
            null -> {}
        }
    }

    fun job(videoId: String) = jobs.lastOrNull { it.videoId == videoId && !it.finished }
    val activeJobs get() = jobs.filter { it.active }

    /** `pause`, `resume`, `cancel`, `retry` or `force`. */
    suspend fun act(action: String, job: Job) { Engine.send("POST", "/api/downloads/${job.id}/$action") }

    /** `pause`, `resume` or `clear`. */
    suspend fun act(action: String) { Engine.send("POST", "/api/downloads/$action") }

    suspend fun findLost() { for (track in lost) Engine.send("POST", "/api/tracks/${track.id}/redownload") }

    // The computer

    fun connect(connection: Connection?) {
        saved = saved.copy(connection = connection, synced = if (connection == null) null else saved.synced)
        save()
    }

    /** The computer has taken these; what happened in the meantime stays for the next time. */
    fun delivered(sent: Changes) {
        val later = saved.changes
        saved = saved.copy(changes = Changes(likes = later.likes.filter { sent.likes[it.key] != it.value }, plays = later.plays.drop(sent.plays.size)))
        save()
    }

    fun finishedCopying() {
        saved = saved.copy(synced = System.currentTimeMillis())
        save()
    }

    // Keeping it

    private fun rebuild() {
        val all = saved.library
        byId = all.tracks.associateBy { it.id }
        tracks = all.tracks.filter { it.id in saved.files }.byName { it.title }
        lost = all.tracks.filter { it.missing == true }
        byVideo = tracks.associate { it.videoId to it.id }
        albumTracks = tracks.filter { it.albumId != null }.groupBy { it.albumId!! }.mapValues { (_, list) -> list.sortedBy { it.trackNo ?: Int.MAX_VALUE } }
        artistTracks = HashMap<Int, MutableList<Track>>().apply { for (track in tracks) for (id in track.artistIds) getOrPut(id) { mutableListOf() } += track }
        val releases = all.albums.byName { it.title }
        albums = releases.filter { (albumTracks[it.id]?.size ?: 0) > 1 }
        singles = releases.filter { albumTracks[it.id]?.size == 1 }
        artists = all.artists.filter { it.id in artistTracks }.byName { it.name }
        liked = tracks.filter { it.liked != null }.sortedByDescending { it.liked }
        recentlyAdded = tracks.sortedByDescending { it.added }.take(20)
        recentlyPlayed = tracks.filter { it.lastPlayed != null }.sortedByDescending { it.lastPlayed }.take(20)
        mostPlayed = tracks.filter { it.plays > 1 }.sortedByDescending { it.plays }.take(20)
        val titles = all.albums.associate { it.id to it.title }
        words = tracks.associate { it.id to "${it.title} ${it.artist} ${titles[it.albumId].orEmpty()}".plain() }
        changed()
    }

    /** Several changes in a row are written once. */
    private fun save() {
        saving?.cancel()
        saving = scope.launch {
            delay(400)
            val now = saved
            withContext(Dispatchers.IO) { write(now) }
        }
    }

    fun saveNow() {
        saving?.cancel()
        write(saved)
    }

    @Synchronized
    private fun write(state: Saved) { runCatching { Disk.write(Disk.state, json.encodeToString(Saved.serializer(), state)) } }
}

/** For what may fail without anybody having to know. */
suspend fun quietly(work: suspend () -> Unit) {
    try {
        work()
    } catch (error: CancellationException) {
        throw error
    } catch (error: Exception) {
        if (error is Problem) log("Ignored: ${error.message}") else log("Ignored", error)
    }
}

private val names = Collator.getInstance().apply { (this as? RuleBasedCollator)?.numericCollation = true }

/** The way people sort: accents, capitals and numbers in their usual places. */
fun <Item> List<Item>.byName(name: (Item) -> String) = map { names.getCollationKey(name(it)) to it }.sortedBy { it.first }.map { it.second }

private val marks = Regex("\\p{Mn}+")

/** For comparing: no accents, no capitals. */
fun String.plain() = Normalizer.normalize(this, Normalizer.Form.NFKD).replace(marks, "").lowercase()
