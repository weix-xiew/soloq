package io.github.weixxiew.soloq

import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job as Work
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import java.io.IOException

/** Copies music from the computer, for those who have SoloQ there, too. A copy that was interrupted continues where it ended. */
class Sync(private val store: Store, private val prefs: Prefs, private val scope: CoroutineScope) {
    sealed interface Stage {
        data object Idle : Stage
        data object Connecting : Stage
        data class Songs(val done: Int, val total: Int) : Stage
        data class Words(val done: Int, val total: Int) : Stage
        data class Failed(val message: String) : Stage
        data class Done(val added: Int, val missing: Int) : Stage
    }

    var stage by mutableStateOf<Stage>(Stage.Idle)
        private set
    private var task: Work? = null

    val running get() = stage.let { it is Stage.Connecting || it is Stage.Songs || it is Stage.Words }

    /** From a scanned code or an opened link. False when it isn't one of ours. */
    fun pair(link: String): Boolean {
        store.connect(Connection.read(link) ?: return false)
        start()
        return true
    }

    /** `again` also brings back songs that were deleted here. */
    fun start(quiet: Boolean = false, again: Boolean = false) {
        val connection = store.connection ?: return
        task?.cancel()
        if (!quiet) stage = Stage.Connecting // at once, so that `startIfDue` leaves this one alone
        task = scope.launch {
            try {
                val (added, missing) = copy(Computer.find(connection), again)
                store.finishedCopying()
                stage = if (quiet && added == 0) Stage.Idle else Stage.Done(added, missing)
            } catch (error: CancellationException) {
                throw error // whoever cancelled has already set the stage
            } catch (error: Exception) {
                log("Copying ended", error)
                stage = if (quiet && stage == Stage.Idle) Stage.Idle else Stage.Failed(
                    when (error) {
                        is LinkError -> error.message!!
                        is IOException -> "The connection to ${connection.name} was lost. Keep SoloQ open on both sides and try again; copying continues where it stopped."
                        else -> error.message ?: "Copying didn't work. Update SoloQ on the computer and here, and try again."
                    },
                )
            }
        }
    }

    fun cancel() {
        task?.cancel()
        stage = Stage.Idle
    }

    /** When the app opens: brings news if the computer happens to be near, and says nothing if it isn't. */
    fun startIfDue() {
        if (!running && store.connection != null && System.currentTimeMillis() - (store.synced ?: 0) > 1_800_000) start(quiet = true)
    }

    private suspend fun copy(computer: Computer, again: Boolean): Pair<Int, Int> {
        Engine.ready()
        var list = library(computer)
        store.connection?.let { old ->
            store.connect(old.copy(name = list.text("name") ?: old.name, hosts = list["hosts"]?.jsonArray?.map { it.jsonPrimitive.content } ?: old.hosts, port = list.int("port") ?: old.port))
        }
        val changes = store.changes
        if (!changes.empty) { // the computer has numbers of its own for the songs
            val ids = list.table("tracks").values.associate { it.text("videoId") to it.int("id") }
            val body = buildJsonObject {
                put("batch", changes.batch)
                putJsonObject("likes") { for ((video, liked) in changes.likes) ids[video]?.let { put(it.toString(), liked) } }
                putJsonArray("plays") { for (play in changes.plays) ids[play.video]?.let { addJsonArray { add(it); add(play.at) } } }
            }
            computer.post("/phone/changes", body.toString().toByteArray())
            store.delivered(changes)
            list = library(computer)
        }
        val intake = Intake(list, computer, prefs)
        val result = intake.run(again) { done, total -> stage = Stage.Songs(done, total) }
        if (stage is Stage.Songs) stage = Stage.Words(0, 0)
        intake.takeLyrics { done, total -> if (stage != Stage.Idle) stage = Stage.Words(done, total) }
        return result
    }

    private suspend fun library(computer: Computer) = json.parseToJsonElement(computer.data("/phone/library").decodeToString()).jsonObject
}

private fun JsonObject.text(name: String) = (this[name] as? JsonPrimitive)?.contentOrNull
private fun JsonObject.int(name: String) = (this[name] as? JsonPrimitive)?.intOrNull
private fun JsonObject.table(name: String) = this[name]?.jsonArray.orEmpty().map { it.jsonObject }.associateBy { it.int("id") ?: 0 }

/** Hands the songs of the computer over to the core. What is here already, or was deleted here, stays as it is. */
private class Intake(private val list: JsonObject, private val computer: Computer, private val prefs: Prefs) {
    private val tracks = list.table("tracks")
    private val albums = list.table("albums")
    private val artists = list.table("artists")

    @Serializable
    private class Plan(val songs: List<Int>, val covers: List<String>)

    /** How many songs were added, and how many the computer couldn't give. */
    suspend fun run(again: Boolean, progress: (Int, Int) -> Unit): Pair<Int, Int> {
        val plan: Plan = json.decodeFromString(Engine.send("POST", "/api/local/plan", JsonObject(list + ("again" to JsonPrimitive(again)))).decodeToString())
        val need = plan.songs.sumOf { (tracks[it]?.get("size") as? JsonPrimitive)?.longOrNull ?: 0 } + 200_000_000
        if (plan.songs.isNotEmpty() && Disk.free < need) throw LinkError.Full(need - Disk.free)
        each(plan.covers, 4, work = { id ->
            val file = computer.file("/phone/covers/${Uri.encode(id)}")
            Engine.send("POST", "/api/local/cover") { put("id", id); put("file", file.path) }
        })
        var done = 0
        var missing = 0
        if (plan.songs.isNotEmpty()) progress(0, plan.songs.size)
        each(plan.songs, 3, work = ::take) { _, copied ->
            done++
            if (!copied) missing++
            progress(done, plan.songs.size)
            if (done % 25 == 0) quietly { arrangePlaylists() } // so that they fill while the rest is on its way
        }
        arrangePlaylists()
        return plan.songs.size - missing to missing
    }

    private suspend fun arrangePlaylists() { Engine.send("POST", "/api/local/playlists", list) }

    private suspend fun take(id: Int) {
        val track = tracks[id] ?: throw LinkError.Gone()
        val file = computer.file("/phone/tracks/$id")
        try {
            Engine.send("POST", "/api/local/song") {
                put("track", track)
                put("album", track.int("albumId")?.let(albums::get) ?: JsonNull)
                putJsonArray("artists") { for (artist in track["artistIds"]?.jsonArray.orEmpty()) artists[artist.jsonPrimitive.intOrNull]?.let { add(it) } }
                put("file", file.path)
            }
        } finally {
            file.delete() // the core has moved it, unless something went wrong
        }
    }

    /** The computer may have to look for them on the internet, so they come last: the music can already play. */
    suspend fun takeLyrics(progress: (Int, Int) -> Unit) {
        val asked = prefs.lyricsAsked + Engine.get<List<String>>("/api/local/lyrics")
        val wanted = tracks.keys.filter { tracks[it]?.text("videoId") !in asked }.sorted()
        val answered = mutableSetOf<String>()
        var done = 0
        if (wanted.isNotEmpty()) progress(0, wanted.size)
        each(wanted, 2, forgiving = true, work = { id ->
            val lyrics: JsonElement = json.parseToJsonElement(computer.data("/phone/lyrics/$id").decodeToString())
            Engine.send("POST", "/api/local/lyrics") { put("videoId", tracks[id]?.text("videoId")); put("lyrics", lyrics) }
        }) { id, worked ->
            done++
            if (worked) tracks[id]?.text("videoId")?.let { answered += it }
            progress(done, wanted.size)
        }
        prefs.lyricsAsked = asked + answered
    }
}

/**
 * Runs `work` for all items, a few at the same time. One that isn't there or can't be read is skipped, a lost
 * connection is retried twice and then ends everything (or skips the item when `forgiving`).
 */
private suspend fun <Item> each(items: List<Item>, atOnce: Int, forgiving: Boolean = false, work: suspend (Item) -> Unit, finished: suspend (Item, Boolean) -> Unit = { _, _ -> }) = coroutineScope {
    val room = Semaphore(atOnce)
    items.map { item ->
        async {
            room.withPermit {
                finished(item, tried(forgiving) { work(item) })
            }
        }
    }.awaitAll()
}

private suspend fun tried(forgiving: Boolean, work: suspend () -> Unit): Boolean {
    var attempt = 0
    while (true) {
        try {
            work()
            return true
        } catch (error: CancellationException) {
            throw error
        } catch (_: LinkError.Gone) {
            return false
        } catch (problem: Problem) {
            log("Not taken over", problem)
            return false
        } catch (error: Exception) {
            if (attempt == 2 || error is LinkError) { if (forgiving) return false else throw error }
            attempt++
            delay(attempt * 1000L)
        }
    }
}
