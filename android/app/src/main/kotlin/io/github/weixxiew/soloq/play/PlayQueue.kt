package io.github.weixxiew.soloq

import kotlinx.serialization.Serializable
import kotlin.random.Random

/** The play queue as plain data; the same rules as `web/src/lib/player/queue.js`. Every change gives a new one. */
@Serializable
data class PlayQueue(
    /** What has played, the current song at `index`, then what follows. */
    val entries: List<Entry> = emptyList(),
    val index: Int = -1,
    /** The order without shuffle, while shuffle is on. */
    val original: List<Entry>? = null,
) {
    @Serializable
    data class Entry(
        val track: Int,
        /** Queued by hand. These always come first among those that follow. */
        val manual: Boolean = false,
        /** Added with "Play next". */
        val next: Boolean = false,
        val uid: Long = Random.nextLong(),
    )

    val current get() = entries.getOrNull(index)
    val upcoming get() = entries.drop(index + 1)
    val shuffled get() = original != null

    private val handEnd: Int
        get() {
            var end = index + 1
            while (end < entries.size && entries[end].manual) end++
            return end
        }

    fun playNext(tracks: List<Int>): PlayQueue {
        var at = index + 1
        while (at < entries.size && entries[at].next) at++
        return insert(tracks.map { Entry(it, manual = true, next = true) }, at)
    }

    fun add(tracks: List<Int>) = insert(tracks.map { Entry(it, manual = true) }, handEnd)

    /** Into an empty queue: the first one becomes the current song. */
    private fun insert(added: List<Entry>, at: Int) =
        if (added.isEmpty()) this else copy(entries = entries.take(at) + added + entries.drop(at), index = maxOf(index, 0))

    fun shuffle(): PlayQueue {
        if (shuffled) return this
        val at = handEnd
        return copy(entries = entries.take(at) + entries.drop(at).shuffled(), original = entries.filter { !it.manual })
    }

    /** Back to the original order around the current song. Songs queued by hand that have been played are dropped. */
    fun unshuffle(): PlayQueue {
        val order = original ?: return this
        val current = current ?: return copy(original = null)
        val anchor = entries.take(index + 1).lastOrNull { !it.manual }
        val at = order.indexOfFirst { it.uid == anchor?.uid } + 1
        val before = order.take(at) + if (current.manual) listOf(current) else emptyList()
        return PlayQueue(before + entries.subList(index + 1, handEnd) + order.drop(at), before.size - 1)
    }

    /** To the next song in line. With `wrap` it starts over, in a new random order when shuffled. Null at the end. */
    fun advance(wrap: Boolean = false, playable: (Int) -> Boolean = { true }): PlayQueue? {
        val next = entries.indices.firstOrNull { it > index && playable(entries[it].track) }
        if (next != null) return copy(index = next)
        if (!wrap) return null
        var list = entries.filter { !it.manual }.ifEmpty { entries }
        if (shuffled) {
            val last = current?.track
            list = list.shuffled()
            // Not the song that has just ended, if there is another one.
            val other = list.indexOfFirst { it.track != last && playable(it.track) }
            if (other > 0) list = listOf(list[other]) + (list - list[other])
        }
        val first = list.indexOfFirst { playable(it.track) }
        return if (first < 0) null else copy(entries = list, index = first)
    }

    /** What `advance` would play, without moving. Null at the end, or when it is decided only then. */
    fun following(playable: (Int) -> Boolean) = upcoming.firstOrNull { playable(it.track) }?.track

    fun goBack(playable: (Int) -> Boolean = { true }) = entries.indices.lastOrNull { it < index && playable(entries[it].track) }?.let { copy(index = it) }

    /** To the first song, for starting over. */
    fun rewind(playable: (Int) -> Boolean = { true }) = entries.indexOfFirst { playable(it.track) }.takeIf { it >= 0 }?.let { copy(index = it) }

    fun jump(uid: Long) = entries.indexOfFirst { it.uid == uid }.let { if (it < 0) this else copy(index = it) }

    /** Removes songs that are still to come. */
    fun remove(uids: Set<Long>): PlayQueue {
        val lost = upcoming.map { it.uid }.toSet() intersect uids
        return copy(entries = entries.filter { it.uid !in lost }, original = original?.filter { it.uid !in lost })
    }

    /** Moves a song within `upcoming` to where another one is. Between songs queued by hand it counts as such. */
    fun move(uid: Long, to: Long): PlayQueue {
        val list = upcoming.toMutableList()
        val from = list.indexOfFirst { it.uid == uid }
        val at = list.indexOfFirst { it.uid == to }
        if (from < 0 || at < 0 || from == at) return this
        val moved = list.removeAt(from)
        val after = list.getOrNull(at)
        val manual = if (after?.manual == true) true else if (at > 0 && !list[at - 1].manual) false else moved.manual
        val new = moved.copy(manual = manual, next = manual && after?.next == true)
        list.add(at, new)
        var order = original
        if (order != null && moved.manual != manual) {
            order = order.filter { it.uid != uid }
            if (!manual) {
                val before = if (at > 0) order.indexOfFirst { it.uid == list[at - 1].uid } else -1
                val place = (if (before < 0) order.size - 1 else before) + 1
                order = order.take(place) + new + order.drop(place)
            }
        }
        return copy(entries = entries.take(index + 1) + list, original = order)
    }

    fun clearUpcoming() = remove(upcoming.map { it.uid }.toSet())

    companion object {
        /** A new list to play. Songs that were queued by hand before stay next in line. */
        fun of(tracks: List<Int>, start: Int, shuffled: Boolean, after: PlayQueue = PlayQueue()): PlayQueue {
            val all = tracks.map { Entry(it) }
            if (start !in all.indices) return PlayQueue()
            val hand = after.entries.subList(minOf(after.index + 1, after.entries.size), after.handEnd)
            return if (shuffled) PlayQueue(listOf(all[start]) + hand + (all - all[start]).shuffled(), 0, all)
            else PlayQueue(all.take(start + 1) + hand + all.drop(start + 1), start)
        }
    }
}
