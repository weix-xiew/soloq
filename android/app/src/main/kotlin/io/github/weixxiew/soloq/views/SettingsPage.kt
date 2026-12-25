package io.github.weixxiew.soloq

import android.text.format.DateUtils
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Computer
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Palette
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.put

/** The part that understands YouTube. YouTube changes often, so it is updated apart from the app. */
@Serializable
private class Tool(val current: String, val latest: String? = null, val restartNeeded: Boolean = false)

@Serializable
private class About(val engine: Tool)

/** Opens the camera for the code that the computer shows. */
@Composable
fun rememberScanner(): () -> Unit {
    val scanner = rememberLauncherForActivityResult(ScanContract()) { result -> result.contents?.let(::pair) }
    return { scanner.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE).setPrompt("Point at the code in SoloQ on your computer").setBeepEnabled(false).setOrientationLocked(false)) }
}

fun pair(link: String) {
    if (sync.pair(link)) {
        ui.open(Ui.Tab.Home) // shows how far it is
        ui.say("Connected to ${store.connection?.name}")
    } else ui.say("That isn't a SoloQ code. Use the one from Settings, iPhone in SoloQ on your computer.")
}

@Composable
fun SettingsPage() {
    var tool by remember { mutableStateOf<Tool?>(null) }
    var checking by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { quietly { tool = Engine.get<About>("/api/system").engine } }
    val scan = rememberScanner()
    Page("Settings", big = true) {
        section("") { SettingRow("Look", icon = Icons.Rounded.Palette, value = prefs.look, onClick = { ui.go(Ui.Page.Appearance) }) }
        section("Playback") {
            val fade = prefs.crossfade
            StepRow("Crossfade", if (fade == 0) "Off" else "$fade s", if (fade > 0) ({ prefs.crossfade = fade - 1 }) else null, if (fade < 12) ({ prefs.crossfade = fade + 1 }) else null)
            ActionRow("Forget what I have listened to") {
                ui.question = Ui.Question("Forget your listening history?", "Play counts and recommendations start again from nothing.", "Forget") { ui.attempt { Engine.send("POST", "/api/history/clear") } }
            }
        }
        section("Downloads", "Songs are saved exactly as YouTube sends them, without converting.") {
            val active = store.activeJobs.size
            SettingRow("Downloads", icon = Icons.Rounded.Download, value = if (active == 0) "" else "$active to go", onClick = { ui.go(Ui.Page.Downloads) })
            val most = store.settings.parallel_downloads
            val change = { new: Int -> ui.attempt { store.change { put("parallel_downloads", new) } } }
            StepRow("At the same time", "$most", if (most > 1) ({ change(most - 1) }) else null, if (most < 4) ({ change(most + 1) }) else null)
            if (store.lost.isNotEmpty()) ActionRow("Download ${store.lost.size.songs()} whose file is missing") { ui.attempt { store.findLost(); ui.go(Ui.Page.Downloads) } }
        }
        val connection = store.connection
        if (connection == null) section("Computer") { SettingRow("Copy music from a computer", icon = Icons.Rounded.Computer, onClick = { ui.go(Ui.Page.Computer) }) }
        else section("Computer", "Copies what is new there. Songs and playlists you changed here stay as they are. Hearts and plays go both ways.") {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 12.dp)) {
                Text(connection.name, style = MaterialTheme.typography.titleMedium)
                Text(status(), color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
            }
            if (sync.running) ActionRow("Stop copying") { sync.cancel() }
            else {
                ActionRow("Copy new music now") { sync.start() }
                ActionRow("Also copy songs I deleted here") { sync.start(again = true) }
            }
            SwitchRow("Look for new music by itself", prefs.autoCopy) { prefs.autoCopy = it }
            ActionRow("Scan a new code", onClick = scan)
            ActionRow("Disconnect", danger = true) {
                ui.question = Ui.Question("Disconnect from ${connection.name}?", "The music stays on this phone.", "Disconnect") {
                    sync.cancel()
                    store.connect(null)
                }
            }
        }
        section("Storage") {
            SettingRow("Music", value = "${store.tracks.size.songs()}, ${store.bytes.size()}")
            SettingRow("Free space", value = Disk.free.size())
            ActionRow("Remove all music from this phone", danger = true, enabled = store.tracks.isNotEmpty()) {
                ui.question = Ui.Question("Remove all ${store.tracks.size.songs()}?", "The files are deleted from this phone. The names of your playlists stay.", "Remove") {
                    sync.cancel()
                    ui.attempt { store.delete(store.tracks.map { it.id }) }
                }
            }
        }
        section("Updates", "If songs from YouTube stop playing, a newer YouTube support usually helps.") {
            val updates = app.updates
            val new = updates.new
            val progress = updates.progress
            SettingRow("SoloQ", value = BuildConfig.VERSION_NAME)
            if (progress != null) SettingRow("Downloading ${new?.version}, ${(progress * 100).toInt()} %") { Busy() }
            else if (new != null) ActionRow("Update to ${new.version}") { updates.install() }
            else if (updates.checking) SettingRow("Checking…") { Busy() }
            else ActionRow("Check for a new version") { updates.check() }
            val now = tool
            if (now != null) {
                SettingRow("YouTube support", value = now.current)
                if (now.restartNeeded) SettingRow("The new version is used after you close SoloQ and open it again.")
                else if (checking) SettingRow("Checking…") { Busy() }
                else ActionRow("Check for a newer YouTube support") {
                    checking = true
                    ui.attempt {
                        try {
                            val answer: Tool = Engine.ask("POST", "/api/system/engine") { put("action", "update") }
                            if (!answer.restartNeeded && answer.current == now.current) ui.say("YouTube support is up to date")
                            tool = answer
                        } finally {
                            checking = false
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Busy() = CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.5.dp)

private fun status() = when (val stage = sync.stage) {
    Sync.Stage.Connecting -> "Looking for it…"
    is Sync.Stage.Songs -> "Copying songs: ${stage.done} of ${stage.total}"
    is Sync.Stage.Words -> "Copying lyrics: ${stage.done} of ${stage.total}"
    is Sync.Stage.Failed -> stage.message
    else -> store.synced?.let { "Last copied " + DateUtils.getRelativeTimeSpanString(it).toString().replaceFirstChar(Char::lowercase) + "." } ?: "Not copied yet."
}
