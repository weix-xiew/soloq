package io.github.weixxiew.soloq

import android.net.Uri
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Base64
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** How to reach SoloQ on the computer; comes from the QR code. */
@Serializable
data class Connection(val hosts: List<String>, val port: Int, val key: String, val name: String) {
    /** The key never travels; the computer makes the same signature and compares them. */
    fun signature(method: String, target: String, body: ByteArray = ByteArray(0)): String {
        val hash = MessageDigest.getInstance("SHA-256").digest(body).hex()
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(bytes(key), "HmacSHA256")) }
        return mac.doFinal("$method\n$target\n$hash".toByteArray()).hex()
    }

    companion object {
        /** `soloq://pair?h=192.168.1.20,PC.local&p=48620&k=<key>&n=PC` */
        fun read(link: String): Connection? {
            val uri = Uri.parse(link.trim())
            if (uri.scheme?.lowercase() != "soloq" || uri.host != "pair") return null
            val hosts = uri.getQueryParameter("h").orEmpty().split(',').filter { it.isNotEmpty() }
            val port = uri.getQueryParameter("p")?.toIntOrNull()?.takeIf { it in 1..65535 } ?: return null
            val key = uri.getQueryParameter("k")?.takeIf { runCatching { bytes(it).size == 16 }.getOrDefault(false) } ?: return null
            if (hosts.isEmpty()) return null
            return Connection(hosts, port, key, uri.getQueryParameter("n")?.ifEmpty { null } ?: hosts[0])
        }

        private fun bytes(key: String): ByteArray = Base64.getUrlDecoder().decode(key.trimEnd('='))
    }
}

fun ByteArray.hex() = joinToString("") { "%02x".format(it) }

/** Why nothing came from the computer, in words for the user. */
sealed class LinkError(message: String) : Exception(message) {
    class Unreachable(name: String) : LinkError("Can't find $name. Check that SoloQ is open there and that both are on the same Wi-Fi.")
    class Refused(message: String) : LinkError(message)
    class Gone : LinkError("The computer doesn't have this any more.")
    class Full(missing: Long) : LinkError("There isn't enough space on this phone. Free up about ${missing.size()} and try again.")
}

/** 12.3 MB */
fun Long.size(): String = android.text.format.Formatter.formatShortFileSize(app, this)

/** The computer, once one of its addresses has answered. */
class Computer private constructor(private val connection: Connection, private val host: String) {
    suspend fun data(target: String, timeout: Int = 20_000): ByteArray = ask("GET", target, timeout = timeout) { it.inputStream.readBytes() }

    suspend fun post(target: String, body: ByteArray) { ask("POST", target, body) { } }

    /** Saves the answer to a temporary file, which the caller has to move away. */
    suspend fun file(target: String): File = ask("GET", target) { answer ->
        val file = File.createTempFile("copy", null, Disk.core.resolve("cache"))
        try {
            answer.inputStream.use { from -> file.outputStream().use(from::copyTo) }
            file
        } catch (error: Throwable) {
            file.delete()
            throw error
        }
    }

    @Serializable
    private class Refusal(val message: String = "")

    private suspend fun <Answer> ask(method: String, target: String, body: ByteArray? = null, timeout: Int = 20_000, read: (HttpURLConnection) -> Answer): Answer = withContext(Dispatchers.IO) {
        val request = URL("http://$host:${connection.port}$target").openConnection() as HttpURLConnection
        try {
            request.requestMethod = method
            request.connectTimeout = timeout
            request.readTimeout = timeout
            request.setRequestProperty("X-SoloQ-Sign", connection.signature(method, target, body ?: ByteArray(0)))
            request.setRequestProperty("X-SoloQ-Phone", "Android")
            if (body != null) {
                request.doOutput = true
                request.outputStream.use { it.write(body) }
            }
            when (request.responseCode) {
                in 200..299 -> read(request)
                403 -> throw LinkError.Refused("The computer doesn't know this phone any more. Scan the code in SoloQ on the computer again.")
                404 -> throw LinkError.Gone()
                else -> {
                    val message = runCatching { json.decodeFromString<Refusal>(request.errorStream.readBytes().decodeToString()).message }.getOrNull()
                    throw LinkError.Refused(message?.ifEmpty { null } ?: "SoloQ on the computer couldn't answer. Try again.")
                }
            }
        } finally {
            request.disconnect()
        }
    }

    companion object {
        /** Tries all addresses at the same time and takes the first that answers. */
        suspend fun find(connection: Connection): Computer = coroutineScope {
            val tries = connection.hosts.map { host ->
                async {
                    val computer = Computer(connection, host)
                    try {
                        computer.data("/phone/hello", 5000)
                        Result.success(computer)
                    } catch (error: CancellationException) {
                        throw error
                    } catch (error: Exception) {
                        Result.failure(error)
                    }
                }
            }.toMutableList()
            var refusal: Throwable? = null
            while (tries.isNotEmpty()) {
                val (done, answer) = select { for (one in tries) one.onAwait { one to it } }
                answer.onSuccess { coroutineContext.cancelChildren(); return@coroutineScope it }
                answer.onFailure { log("No answer", it); if (it is LinkError.Refused) refusal = it }
                tries -= done
            }
            throw refusal ?: LinkError.Unreachable(connection.name)
        }
    }
}
