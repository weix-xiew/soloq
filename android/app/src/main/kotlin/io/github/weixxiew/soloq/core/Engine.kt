package io.github.weixxiew.soloq

import android.content.Context
import android.net.Uri
import com.chaquo.python.PyException
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

/** Forgiving towards news in the core's answers. */
val json = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    encodeDefaults = true
}

/** What the core couldn't do, in words for the user. */
class Problem(val error: String, override val message: String) : Exception(message)

/** SoloQ's core, the same Python code as on the computer. It runs inside the app and answers like a server would. */
object Engine {
    class Event(val kind: String, val data: String)

    private val channel = Channel<Event>(Channel.UNLIMITED)

    /** Everything that changes, also what was changed from here. Only one may listen. */
    val events = channel.receiveAsFlow()

    private val running = CompletableDeferred<PyObject>()

    /** One thread starts Python and then waits for news. */
    fun start(context: Context) {
        val app = context.applicationContext
        Thread(null, {
            try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(app))
                val module = Python.getInstance().getModule("soloq.embedded")
                module.callAttr("start", Disk.core.path.toByteArray())
                running.complete(module)
                while (true) {
                    val (head, data) = parts(module.callAttr("next_event", ByteArray(0)).toJava(ByteArray::class.java))
                    channel.trySend(Event(head.getValue("event").jsonPrimitive.content, data.decodeToString()))
                }
            } catch (error: Throwable) {
                log("The core stopped", error)
                running.completeExceptionally(error)
            }
        }, "core", 8L shl 20).start()
    }

    suspend fun ready() { running.await() }

    @Serializable
    private class Refusal(val error: String = "internal", val message: String = "")

    /** Asks the core. Throws a [Problem] when it refuses. */
    suspend fun send(method: String, path: String, query: Map<String, String> = emptyMap(), body: ByteArray = ByteArray(0)): ByteArray {
        val module = running.await()
        return withContext(Dispatchers.IO) {
            val target = if (query.isEmpty()) path else path + "?" + query.entries.joinToString("&") { "${Uri.encode(it.key)}=${Uri.encode(it.value)}" }
            val head = buildJsonObject { put("method", method); put("path", target) }.toString().toByteArray()
            val answer = try {
                module.callAttr("request", head + '\n'.code.toByte() + body).toJava(ByteArray::class.java)
            } catch (error: PyException) {
                log("$method $path", error)
                throw Problem("internal", "Something went wrong. Try again.")
            }
            val (state, data) = parts(answer)
            if (state.getValue("status").jsonPrimitive.int !in 200..299) {
                val refusal = runCatching { json.decodeFromString<Refusal>(data.decodeToString()) }.getOrNull()
                throw Problem(refusal?.error ?: "internal", refusal?.message?.ifEmpty { null } ?: "Something went wrong. Try again.")
            }
            data
        }
    }

    suspend fun send(method: String, path: String, body: JsonElement): ByteArray = send(method, path, body = body.toString().toByteArray())
    suspend fun send(method: String, path: String, body: JsonObjectBuilder.() -> Unit): ByteArray = send(method, path, buildJsonObject(body))

    suspend inline fun <reified Answer> get(path: String, query: Map<String, String> = emptyMap()): Answer =
        json.decodeFromString(send("GET", path, query).decodeToString())

    suspend inline fun <reified Answer> ask(method: String, path: String, noinline body: JsonObjectBuilder.() -> Unit = {}): Answer =
        json.decodeFromString(send(method, path, body).decodeToString())

    /** One line of JSON, a line break, and the rest. */
    private fun parts(message: ByteArray): Pair<JsonObject, ByteArray> {
        val end = message.indexOf('\n'.code.toByte())
        return json.parseToJsonElement(message.decodeToString(0, end)).jsonObject to message.copyOfRange(end + 1, message.size)
    }
}
