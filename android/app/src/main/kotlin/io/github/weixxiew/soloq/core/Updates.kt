package io.github.weixxiew.soloq

import android.content.Context
import android.content.Intent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.FileProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/** New versions of the app itself, from the releases on GitHub. Android only installs them with the same signature. */
class Updates(private val context: Context, private val ui: Ui, private val scope: CoroutineScope) {
    @Serializable
    private class Release(val tag_name: String, val assets: List<Asset> = emptyList())

    @Serializable
    private class Asset(val name: String, val browser_download_url: String, val digest: String? = null)

    class New(val version: String, val address: String, val sha256: String)

    var new by mutableStateOf<New?>(null)
        private set

    /** 0 to 1 while the new version is being downloaded. */
    var progress by mutableStateOf<Float?>(null)
        private set
    var checking by mutableStateOf(false)
        private set
    private val folder get() = context.cacheDir.resolve("update")

    /** Once when the app starts, without a word if it doesn't work. */
    fun lookQuietly() {
        scope.launch {
            delay(4000)
            quietly { look() }
        }
    }

    fun check() = ui.attempt {
        checking = true
        try {
            if (!look()) ui.say("SoloQ is up to date")
        } finally {
            checking = false
        }
    }

    private suspend fun look(): Boolean {
        val release: Release = json.decodeFromString(open("https://api.github.com/repos/weix-xiew/soloq/releases/latest") { it.inputStream.readBytes().decodeToString() })
        val version = release.tag_name.removePrefix("v")
        val file = release.assets.firstOrNull { it.name == "SoloQ.apk" }
        val sum = file?.digest?.takeIf { it.startsWith("sha256:") }?.removePrefix("sha256:")
        new = if (file != null && sum != null && newer(version, BuildConfig.VERSION_NAME)) New(version, file.browser_download_url, sum) else null
        if (new == null) withContext(Dispatchers.IO) { folder.deleteRecursively() }
        return new != null
    }

    fun install() {
        val new = new ?: return
        if (progress != null) return
        progress = 0f
        ui.attempt {
            try {
                val file = download(new)
                val address = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
                context.startActivity(
                    Intent(Intent.ACTION_VIEW).setDataAndType(address, "application/vnd.android.package-archive")
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            } finally {
                progress = null
            }
        }
    }

    private suspend fun download(new: New): File {
        val file = folder.resolve("SoloQ-${new.version}.apk")
        if (withContext(Dispatchers.IO) { file.isFile && sum(file) == new.sha256 }) return file
        val partial = folder.resolve("partial")
        open(new.address) { answer ->
            folder.mkdirs()
            val total = answer.contentLengthLong
            answer.inputStream.use { from ->
                partial.outputStream().use { to ->
                    val room = ByteArray(65536)
                    var done = 0L
                    while (true) {
                        val read = from.read(room)
                        if (read < 0) break
                        to.write(room, 0, read)
                        done += read
                        if (total > 0) progress = done / total.toFloat()
                    }
                }
            }
            if (sum(partial) != new.sha256) {
                partial.delete()
                throw IOException("The download was damaged. Try again.")
            }
            partial.renameTo(file)
        }
        return file
    }

    private fun sum(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { from ->
            val room = ByteArray(65536)
            while (true) {
                val read = from.read(room)
                if (read < 0) break
                digest.update(room, 0, read)
            }
        }
        return digest.digest().hex()
    }

    private suspend fun <Answer> open(address: String, read: (HttpURLConnection) -> Answer): Answer = withContext(Dispatchers.IO) {
        val request = URL(address).openConnection() as HttpURLConnection
        try {
            request.connectTimeout = 15_000
            request.readTimeout = 20_000
            request.setRequestProperty("User-Agent", "SoloQ")
            if (request.responseCode != 200) throw IOException("GitHub didn't answer. Try again later.")
            read(request)
        } catch (error: java.net.UnknownHostException) {
            throw IOException("You seem to be offline. Try again later.")
        } finally {
            request.disconnect()
        }
    }

    companion object {
        fun newer(version: String, than: String): Boolean {
            val (a, b) = listOf(version, than).map { text -> text.split('.').map { it.toIntOrNull() ?: 0 } }
            for (i in 0 until maxOf(a.size, b.size)) {
                val (x, y) = a.getOrElse(i) { 0 } to b.getOrElse(i) { 0 }
                if (x != y) return x > y
            }
            return false
        }
    }
}
