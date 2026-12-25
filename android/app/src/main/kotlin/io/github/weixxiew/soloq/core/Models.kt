package io.github.weixxiew.soloq

import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.descriptors.buildClassSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonDecoder
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive

/** A song of the library, or one from YouTube: those have ids below zero and a web address as their cover. */
@Serializable
data class Track(
    val id: Int,
    val videoId: String,
    val title: String,
    val artist: String,
    val artistIds: List<Int> = emptyList(),
    val albumId: Int? = null,
    val trackNo: Int? = null,
    val duration: Double = 0.0,
    val size: Long = 0,
    val cover: String? = null,
    val color: String? = null,
    val added: Long = 0,
    val liked: Long? = null,
    val plays: Int = 0,
    val lastPlayed: Long? = null,
    val missing: Boolean? = null,
) {
    val online get() = id < 0
}

@Serializable
data class Album(val id: Int, val title: String, val artist: String, val year: Int? = null, val cover: String? = null, val color: String? = null, val ytId: String? = null)

@Serializable
data class Artist(val id: Int, val name: String, val image: String? = null, val ytId: String? = null)

@Serializable
data class Playlist(val id: Int, val name: String, val cover: String? = null, val color: String? = null, val sourceId: String? = null, val trackIds: List<Int> = emptyList())

@Serializable
data class Job(
    val id: Int,
    val videoId: String,
    val title: String,
    val artist: String? = null,
    val thumb: String? = null,
    val status: String,
    val progress: Double? = null,
    val speed: Double? = null,
    val error: String? = null,
    val trackId: Int? = null,
) {
    /** On its way, or waiting for it. */
    val active get() = status in listOf("queued", "resolving", "downloading", "converting")
    val finished get() = status == "done" || status == "duplicate"
}

// From YouTube Music

@Serializable
data class Reference(val name: String, val id: String? = null)

@Serializable
data class OnlineTrack(
    val videoId: String? = null,
    val title: String,
    val artists: List<Reference> = emptyList(),
    val album: Reference? = null,
    val duration: Double? = null,
    val thumb: String? = null,
    val available: Boolean = true,
    val explicit: Boolean? = null,
    val year: Int? = null,
    val trackNo: Int? = null,
) {
    val artist get() = artists.joinToString(", ") { it.name }
}

@Serializable
data class OnlineAlbum(val id: String? = null, val title: String, val artists: List<Reference> = emptyList(), val year: Int? = null, val type: String? = null, val thumb: String? = null) {
    val detail get() = listOfNotNull(type, artists.joinToString(", ") { it.name }, year?.toString()).filter { it.isNotEmpty() }.joinToString(" · ")
}

@Serializable
data class OnlineArtist(val id: String? = null, val name: String, val thumb: String? = null, val subtitle: String? = null)

@Serializable
data class OnlinePlaylist(val id: String? = null, val title: String, val author: String? = null, val count: Int? = null, val thumb: String? = null)

@Serializable
data class Found(
    val songs: List<OnlineTrack> = emptyList(),
    val artists: List<OnlineArtist> = emptyList(),
    val albums: List<OnlineAlbum> = emptyList(),
    val playlists: List<OnlinePlaylist> = emptyList(),
) {
    val empty get() = songs.isEmpty() && artists.isEmpty() && albums.isEmpty() && playlists.isEmpty()
}

@Serializable
data class ArtistPage(
    val name: String,
    val thumb: String? = null,
    val subtitle: String? = null,
    val songs: List<OnlineTrack> = emptyList(),
    val albums: List<OnlineAlbum> = emptyList(),
    val singles: List<OnlineAlbum> = emptyList(),
)

/** An album or a playlist. */
@Serializable
data class OnlineList(
    val title: String,
    val artists: List<Reference>? = null,
    val author: String? = null,
    val year: Int? = null,
    val type: String? = null,
    val thumb: String? = null,
    val tracks: List<OnlineTrack> = emptyList(),
)

@Serializable
class Suggested(val tracks: List<OnlineTrack> = emptyList())

// For the computer

/** What happened here and the computer doesn't know yet. The computer counts a `batch` only once. */
@Serializable
data class Changes(val batch: String = java.util.UUID.randomUUID().toString(), val likes: Map<String, Boolean> = emptyMap(), val plays: List<Listen> = emptyList()) {
    @Serializable
    data class Listen(val video: String, val at: Long)

    val empty get() = likes.isEmpty() && plays.isEmpty()
}

/** Lyrics as the core sends them. */
@Serializable
class Lyrics(
    val synced: Boolean = false,
    val lines: List<Line> = emptyList(),
    val source: String? = null,
    /** Every word has a time of its own. */
    val exact: Boolean? = null,
) {
    val empty get() = lines.all { it.text.isEmpty() }

    /** `[start, text, end, [[start, word]]]`; what isn't known is null or left out. */
    @Serializable(LineReader::class)
    data class Line(val start: Double?, val text: String, val end: Double? = null, val words: List<Word>? = null)

    data class Word(val start: Double, val text: String)

    object LineReader : KSerializer<Line> {
        override val descriptor: SerialDescriptor = buildClassSerialDescriptor("Line") { element("text", String.serializer().descriptor) }

        override fun deserialize(decoder: Decoder): Line {
            val parts = (decoder as JsonDecoder).decodeJsonElement().jsonArray
            fun number(at: Int) = parts.getOrNull(at)?.takeIf { it !is JsonNull }?.jsonPrimitive?.doubleOrNull
            val words = (parts.getOrNull(3) as? JsonArray)?.map { word -> Word(word.jsonArray[0].jsonPrimitive.doubleOrNull ?: 0.0, word.jsonArray[1].jsonPrimitive.content) }
            return Line(number(0), parts.getOrNull(1)?.jsonPrimitive?.contentOrNull ?: "", number(2), words)
        }

        override fun serialize(encoder: Encoder, value: Line) = error("Lyrics are only read")
    }
}
