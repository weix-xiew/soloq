package io.github.weixxiew.soloq

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowCircleDown
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp

@Composable
fun DownloadsPage() {
    val waiting = store.jobs.filter { !it.finished }
    val finished = store.jobs.filter { it.finished }.asReversed()
    val still = store.activeJobs.isEmpty()
    Page("Downloads") {
        item("title") { Text("Downloads", Modifier.padding(horizontal = side).padding(bottom = 6.dp), style = MaterialTheme.typography.headlineMedium) }
        if (waiting.isNotEmpty()) {
            item("waiting") {
                Heading(if (still) "${waiting.size.songs()} waiting" else "${store.activeJobs.size.songs()} to go", 4.dp) {
                    Tap(if (still) "Resume all" else "Pause all") { ui.attempt { store.act(if (still) "resume" else "pause") } }
                }
                if (!still) Text("They go on when you leave the app.", Modifier.padding(horizontal = side).padding(bottom = 6.dp), color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
            }
            items(waiting, { it.id }) { JobRow(it) }
        }
        if (finished.isNotEmpty()) {
            item("finished") { Heading("Finished") { Tap("Clear") { ui.attempt { store.act("clear") } } } }
            items(finished, { it.id }) { JobRow(it) }
        }
        if (store.jobs.isEmpty()) item("none") {
            Nothing(Icons.Rounded.Download, "No downloads", "Tap the arrow next to a song in Search, or paste a link to a whole album or playlist there.", "Find music") { ui.open(Ui.Tab.Search) }
        }
    }
}

@Composable
private fun JobRow(job: Job) {
    val track = job.trackId?.let(store::track)
    val detail = when (job.status) {
        "queued" -> "Waiting"
        "resolving" -> "Getting ready"
        "downloading" -> "${((job.progress ?: 0.0) * 100).toInt()} %" + (job.speed?.let { " · ${it.toLong().size()}/s" } ?: "")
        "converting" -> "Saving"
        "paused" -> "Paused"
        "failed" -> job.error ?: "It didn't work."
        "duplicate" -> "You have this song already"
        else -> job.artist.orEmpty()
    }
    ListRow(
        job.title, detail, detailLines = if (job.status == "failed") 3 else 1,
        onClick = track?.let { { player.play(listOf(it), it, from = "Downloads") } },
        lead = { Cover(track?.cover ?: job.thumb, track?.color, 48.dp, shape = rounded(7.dp)) },
        below = {
            if (job.active && job.status != "queued") {
                val progress by animateFloatAsState((job.progress ?: 0.0).toFloat().coerceIn(0f, 1f), label = "progress")
                LinearProgressIndicator({ progress }, Modifier.fillMaxWidth().padding(top = 6.dp, end = 8.dp), drawStopIndicator = {})
            }
        },
    ) {
        when (job.status) {
            "paused" -> Act(job, Icons.Rounded.PlayArrow, "Resume", "resume")
            "failed" -> Act(job, Icons.Rounded.Refresh, "Try again", "retry")
            "duplicate" -> Act(job, Icons.Rounded.ArrowCircleDown, "Download anyway", "force")
            "done" -> Icon(Icons.Rounded.CheckCircle, "Downloaded", Modifier.padding(end = 10.dp).size(22.dp), tint = Styles.accent)
            else -> Act(job, Icons.Rounded.Pause, "Pause", "pause")
        }
        if (!job.finished) Act(job, Icons.Rounded.Close, "Cancel", "cancel")
    }
}

@Composable
private fun Act(job: Job, icon: ImageVector, label: String, action: String) =
    IconButton({ ui.attempt { store.act(action, job) } }, Modifier.size(42.dp)) { Icon(icon, label, tint = Styles.accent) }
