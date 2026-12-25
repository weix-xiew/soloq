package io.github.weixxiew.soloq

import android.app.Application
import androidx.compose.runtime.snapshotFlow
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch

/** Everything there is one of. */
lateinit var app: SoloQ
    private set

class SoloQ : Application() {
    val scope = MainScope()
    lateinit var prefs: Prefs
    lateinit var store: Store
    lateinit var player: Player
    lateinit var front: Front
    lateinit var ui: Ui
    lateinit var sync: Sync
    lateinit var updates: Updates
    lateinit var finder: Finder

    override fun onCreate() {
        super.onCreate()
        app = this
        Disk.open(this)
        Engine.start(this)
        prefs = Prefs(this)
        store = Store(scope)
        player = Player(this, store, prefs, scope)
        front = Front(player, store)
        ui = Ui(store, prefs.startPage, scope)
        sync = Sync(store, prefs, scope)
        updates = Updates(this, ui, scope)
        finder = Finder(scope)
        store.changed = player::libraryChanged
        scope.launch { store.run() }
        scope.launch { snapshotFlow { busy() }.distinctUntilChanged().collect { KeepAlive.show(this@SoloQ, it) } }
        updates.lookQuietly()
    }

    private fun busy(): String? {
        val jobs = store.activeJobs
        return when {
            jobs.size == 1 -> "Downloading ${jobs[0].title}"
            jobs.isNotEmpty() -> "Downloading ${jobs.size.songs()}"
            sync.stage is Sync.Stage.Songs || sync.stage is Sync.Stage.Words -> "Copying from your computer"
            else -> null
        }
    }
}
