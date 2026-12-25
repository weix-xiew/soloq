package io.github.weixxiew.soloq

import java.util.Base64

/** A playlist as one word, the same as on the computer (web/src/lib/share.js): its name, the number of songs and their ids. */
class ShareCode private constructor(val name: String, val ids: List<String>) {
    /** Chats read _ as the start of italics and swallow it, so the code has none. */
    val text: String
        get() {
            val title = Base64.getEncoder().withoutPadding().encodeToString(name.toByteArray()).replace('+', '-').replace('/', '.')
            return "SOLOQLIST1/$title/${ids.size}/${ids.joinToString("").replace('_', '.')}"
        }

    /** Opens on YouTube for anyone, without SoloQ. YouTube takes 50 songs in one address. */
    val link get() = "https://www.youtube.com/watch_videos?video_ids=${ids.take(50).joinToString(",")}"

    companion object {
        private const val MOST = 1000
        private val pattern = Regex("""SOLOQLIST1/([A-Za-z0-9_.\-]*)/(\d+)/([A-Za-z0-9.\-]*)/?""")

        fun of(name: String, ids: List<String>) = ShareCode(name, ids.take(MOST))

        /** Looks for a code in a pasted text. Null when there is none; no `ids` when it isn't complete. */
        fun find(text: String): ShareCode? {
            val (title, number, letters) = pattern.find(text)?.destructured ?: return null
            val joined = letters.replace('.', '_')
            val count = number.toIntOrNull() ?: 0
            val name = runCatching { Base64.getDecoder().decode(title.replace('.', '/').replace('_', '/').replace('-', '+')).decodeToString() }.getOrNull()
                ?.split(Regex("\\s+"))?.filter { it.isNotEmpty() }?.joinToString(" ")?.take(200)?.ifEmpty { null } ?: "Shared playlist"
            return ShareCode(name, if (count in 1..MOST && joined.length == count * 11) joined.chunked(11) else emptyList())
        }
    }
}

private val hosts = listOf("youtube.com", "youtube-nocookie.com", "youtu.be")

/** Whether pasted text is a YouTube or YouTube Music link. The core does the real parsing. */
fun isYouTubeLink(pasted: String): Boolean {
    val text = pasted.trim()
    if (text.isEmpty() || text.any { it.isWhitespace() }) return false
    val url = runCatching { java.net.URI(if (text.startsWith("http", ignoreCase = true)) text else "https://$text") }.getOrNull() ?: return false
    val host = url.host?.lowercase() ?: return false
    return hosts.any { host == it || host == "www.$it" || host == "m.$it" || host == "music.$it" } && ((url.rawPath?.length ?: 0) > 1 || url.rawQuery != null)
}
