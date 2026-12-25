package io.github.weixxiew.soloq

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.snapshotFlow
import androidx.core.view.WindowCompat
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val ask = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = false
        setContent {
            val light = prefs.theme.light
            SideEffect {
                WindowCompat.getInsetsController(window, window.decorView).run { isAppearanceLightStatusBars = light; isAppearanceLightNavigationBars = light }
            }
            SoloQTheme { Root() }
        }
        if (savedInstanceState == null) open(intent)
        // The first download is a good moment to ask whether its progress may be shown.
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) lifecycleScope.launch {
            snapshotFlow { store.activeJobs.isNotEmpty() || sync.stage is Sync.Stage.Songs }.first { it }
            ask.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        open(intent)
    }

    override fun onStart() {
        super.onStart()
        if (prefs.autoCopy) sync.startIfDue()
    }

    override fun onStop() {
        super.onStop()
        store.saveNow()
        player.save()
    }

    /** The code of the computer from the camera app, or a link shared from YouTube. */
    private fun open(intent: Intent) {
        val text = intent.getStringExtra(Intent.EXTRA_TEXT)
        if (intent.action == Intent.ACTION_VIEW && intent.data?.scheme == "soloq") pair(intent.dataString!!)
        else if (intent.action == Intent.ACTION_SEND && text != null) {
            ui.playerOpen = false
            if (ui.tab != Ui.Tab.Search || ui.pages.isNotEmpty()) ui.open(Ui.Tab.Search)
            if (ui.pages.isNotEmpty()) ui.open(Ui.Tab.Search)
            app.finder.ask(Regex("https?://\\S+").find(text)?.value?.takeIf(::isYouTubeLink) ?: text)
        }
    }
}
