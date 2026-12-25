package io.github.weixxiew.soloq

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PlayQueueTest {
    private val PlayQueue.order get() = entries.map { it.track }

    @Test
    fun startsAnywhereAndEnds() {
        val queue = PlayQueue.of(listOf(1, 2, 3), 1, shuffled = false)
        assertEquals(2, queue.current?.track)
        val last = queue.advance()!!
        assertNull(last.advance())
        val again = last.advance(wrap = true)!!
        assertEquals(1, again.current?.track)
        assertNull(again.goBack())
    }

    @Test
    fun songsQueuedByHandComeFirstAndSurviveANewList() {
        val queue = PlayQueue.of(listOf(1, 2, 3), 0, shuffled = false).add(listOf(10)).add(listOf(11)).playNext(listOf(20))
        assertEquals(listOf(1, 20, 10, 11, 2, 3), queue.order)
        assertEquals(listOf(7, 20, 10, 11, 8), PlayQueue.of(listOf(7, 8), 0, shuffled = false, after = queue).order)
    }

    @Test
    fun theFirstSongOfAnEmptyQueuePlays() = assertEquals(5, PlayQueue().add(listOf(5, 6)).current?.track)

    @Test
    fun shuffleAndBack() {
        val shuffled = PlayQueue.of((1..30).toList(), 4, shuffled = false).add(listOf(99)).shuffle()
        assertEquals(5, shuffled.current?.track)
        assertEquals(99, shuffled.upcoming.first().track)
        assertEquals((1..30) + 99, shuffled.order.sorted())
        val back = shuffled.unshuffle()
        assertEquals(listOf(1, 2, 3, 4, 5, 99) + (6..30), back.order)
        assertFalse(back.shuffled)
    }

    @Test
    fun aShuffledStartPlaysEverythingOnce() {
        val all = generateSequence(PlayQueue.of((1..20).toList(), 7, shuffled = true)) { it.advance() }.map { it.current!!.track }.toList()
        assertEquals(8, all[0])
        assertEquals((1..20).toList(), all.sorted())
    }

    @Test
    fun missingSongsAreSkipped() {
        val here = { id: Int -> id != 2 }
        val queue = PlayQueue.of(listOf(1, 2, 3, 4), 0, shuffled = false)
        assertEquals(3, queue.following(here))
        val next = queue.advance(playable = here)!!
        assertEquals(3, next.current?.track)
        assertEquals(1, next.goBack(here)?.current?.track)
        assertEquals(1, next.rewind(here)?.current?.track)
    }

    @Test
    fun moveAndRemove() {
        val queue = PlayQueue.of(listOf(1, 2, 3, 4), 0, shuffled = false)
        fun PlayQueue.uid(track: Int) = entries.first { it.track == track }.uid
        val moved = queue.move(queue.uid(4), queue.uid(2))
        assertEquals(listOf(1, 4, 2, 3), moved.order)
        assertEquals(listOf(1, 2, 3, 4), moved.move(moved.uid(4), moved.uid(3)).order)
        val less = queue.remove(setOf(queue.uid(3), queue.uid(1))) // the current song stays
        assertEquals(listOf(1, 2, 4), less.order)
        assertEquals(listOf(1), less.clearUpcoming().order)
    }

    @Test
    fun movingBetweenHandPickedSongsWhileShuffled() {
        var queue = PlayQueue.of(listOf(1, 2, 3), 0, shuffled = true).add(listOf(10, 11))
        queue = queue.move(queue.upcoming[3].uid, queue.upcoming[1].uid) // a song of the list in between
        assertTrue(queue.upcoming[1].manual)
        queue = queue.move(queue.upcoming[0].uid, queue.upcoming.last().uid) // 10 to the end
        assertFalse(queue.upcoming.last().manual)
        assertEquals(listOf(1, 2, 3, 10, 11), queue.order.sorted())
        assertEquals(listOf(1, 2, 3, 10, 11), queue.unshuffle().order.sorted())
    }

    @Test
    fun savedAndRead() {
        val queue = PlayQueue.of(listOf(1, 2, 3), 1, shuffled = true).add(listOf(9))
        assertEquals(queue, json.decodeFromString<PlayQueue>(json.encodeToString(queue)))
    }
}
