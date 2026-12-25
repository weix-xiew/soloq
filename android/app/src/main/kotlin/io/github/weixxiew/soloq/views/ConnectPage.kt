package io.github.weixxiew.soloq

import android.content.ClipboardManager
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.QrCodeScanner
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp

/** How to get music here that is already on a computer. */
@Composable
fun ConnectPage() {
    val scan = rememberScanner()
    val context = LocalContext.current
    Page("Music from your computer", prefs.theme.accent) {
        item {
            Column(Modifier.padding(horizontal = 24.dp), Arrangement.spacedBy(14.dp), Alignment.CenterHorizontally) {
                Mark(100.dp)
                Text("Music from your computer", Modifier.padding(top = 8.dp), textAlign = TextAlign.Center, style = MaterialTheme.typography.headlineSmall)
                Text("If you use SoloQ on Windows, your songs and playlists can be copied here. The phone works without it, too.", color = Styles.quiet, textAlign = TextAlign.Center)
                Column(Modifier.padding(vertical = 8.dp).fillMaxWidth().clip(rounded(20.dp)).background(Styles.card).padding(20.dp), Arrangement.spacedBy(16.dp)) {
                    listOf(
                        "Open SoloQ on your computer and go to Settings, iPhone.",
                        "Turn on “Copy music to an iPhone”. A code appears.",
                        "Scan it here. Both have to be on the same Wi-Fi.",
                    ).forEachIndexed { at, step ->
                        Row {
                            Text("${at + 1}", Modifier.width(28.dp), color = Styles.accent, style = MaterialTheme.typography.titleMedium)
                            Text(step)
                        }
                    }
                }
                Pill("Scan code", Icons.Rounded.QrCodeScanner, Modifier.fillMaxWidth(), onClick = scan)
                Tap("Or paste the link") {
                    val clip = context.getSystemService(ClipboardManager::class.java).primaryClip
                    pair(if (clip != null && clip.itemCount > 0) clip.getItemAt(0).coerceToText(context).toString() else "")
                }
            }
        }
    }
}
