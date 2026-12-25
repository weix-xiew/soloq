package io.github.weixxiew.soloq

import android.content.Context
import android.util.Log
import java.io.File

fun log(text: String, error: Throwable? = null) { Log.w("SoloQ", text, error) }

/** Where things live on the phone. */
object Disk {
    lateinit var root: File
        private set

    fun open(context: Context) {
        root = context.filesDir
        for (folder in listOf("core/music", "core/covers", "core/cache")) root.resolve(folder).mkdirs()
    }

    /** Belongs to the core: its database, `music` and `covers`. */
    val core get() = root.resolve("core")
    val state get() = root.resolve("state.json")
    val player get() = root.resolve("player.json")
    fun cover(id: String) = core.resolve("covers/$id.jpg")
    fun smallCover(id: String) = core.resolve("covers/${id}_s.jpg")
    val free get() = root.usableSpace

    /** Never leaves half a file behind. */
    fun write(file: File, text: String) {
        val partial = File(file.path + ".tmp")
        partial.writeText(text)
        partial.renameTo(file)
    }
}
