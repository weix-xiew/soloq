package io.github.weixxiew.soloq

import android.content.Context
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.text.format.DateFormat
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.PlaylistAdd
import androidx.compose.material.icons.automirrored.rounded.PlaylistPlay
import androidx.compose.material.icons.automirrored.rounded.QueueMusic
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Album
import androidx.compose.material.icons.rounded.Bedtime
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.DragHandle
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.FavoriteBorder
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.RemoveCircleOutline
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState
import java.io.ByteArrayOutputStream
import java.util.Date

/** Whatever is open at the bottom of the screen. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheets() {
    val sheet = ui.sheet ?: return
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    /** Slides away before it is gone, unless something else has been opened meanwhile. */
    val close: () -> Unit = {
        val closing = ui.sheet
        scope.launch { state.hide() }.invokeOnCompletion { if (ui.sheet === closing) ui.sheet = null }
    }
    ModalBottomSheet({ ui.sheet = null }, sheetState = state, containerColor = MaterialTheme.colorScheme.surfaceContainer, contentColor = MaterialTheme.colorScheme.onSurface) {
        Box(Modifier.animateContentSize()) {
            when (sheet) {
                is Ui.Sheet.OfTrack -> TrackSheet(sheet, close)
                is Ui.Sheet.OfPlaylist -> PlaylistSheet(sheet.id, close)
                is Ui.Sheet.Add -> AddSheet(sheet.tracks, close)
                is Ui.Sheet.New -> NewSheet(sheet.tracks, close)
                is Ui.Sheet.Edit -> EditSheet(sheet.track, close)
                is Ui.Sheet.Arrange -> ArrangeSheet(sheet.playlist, close)
                is Ui.Sheet.Own -> OwnLookSheet(sheet.look, close)
                Ui.Sheet.Sleep -> SleepSheet(close)
                Ui.Sheet.Queue -> QueueSheet()
            }
        }
    }
}

@Composable
private fun Do(text: String, icon: ImageVector, danger: Boolean = false, onClick: () -> Unit) {
    val color = if (danger) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 24.dp, vertical = 13.dp), Arrangement.spacedBy(18.dp), Alignment.CenterVertically) {
        Icon(icon, null, tint = if (danger) color else Styles.quiet)
        Text(text, color = color)
    }
}

@Composable
private fun TrackSheet(sheet: Ui.Sheet.OfTrack, close: () -> Unit) {
    val context = LocalContext.current
    val track = store.track(sheet.track.id) ?: sheet.track
    val song = store.song(sheet.track.id)
    fun after(work: () -> Unit): () -> Unit = { close(); work() }
    Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding()) {
        ListRow(track.title, track.artist, lead = { Cover(track.cover, track.color, 54.dp, shape = rounded(8.dp)) })
        HorizontalDivider(Modifier.padding(vertical = 6.dp))
        if (track.online) {
            if (song != null && song.available && store.job(track.videoId) == null) Do("Download", Icons.Rounded.Download, onClick = after { ui.download(listOf(song)) })
        } else {
            val liked = store.isLiked(track.id)
            Do(if (liked) "Remove from liked" else "Like", if (liked) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder, onClick = after { store.like(track.id, !liked) })
        }
        if (sheet.playing) Do(
            player.sleepAt?.let { "Stops at ${DateFormat.getTimeFormat(context).format(Date(it))}" } ?: if (player.sleepAfterSong) "Stops after this song" else "Sleep timer", Icons.Rounded.Bedtime,
        ) { ui.sheet = Ui.Sheet.Sleep }
        else {
            Do("Play next", Icons.AutoMirrored.Rounded.PlaylistPlay, onClick = after { player.playNext(listOf(track)); ui.say("Plays next") })
            Do("Add to queue", Icons.AutoMirrored.Rounded.QueueMusic, onClick = after { player.add(listOf(track)); ui.say("Added to the queue") })
        }
        Do("Add to playlist", Icons.AutoMirrored.Rounded.PlaylistAdd) { ui.sheet = Ui.Sheet.Add(listOf(track)) }
        if (track.artistIds.any { store.artist(it) != null } || song?.artists?.firstOrNull()?.id != null) Do("Go to artist", Icons.Rounded.Person) { goToArtist(track) }
        val album = store.album(track.albumId)
        val online = song?.album?.id
        if (album != null) Do("Go to album", Icons.Rounded.Album) { ui.go(Ui.Page.Release(album)) }
        else if (online != null) Do("Go to album", Icons.Rounded.Album) { ui.go(Ui.Page.OnlineAlbum(online)) }
        Do("Share link", Icons.Rounded.Share, onClick = after { share(context, "https://music.youtube.com/watch?v=${track.videoId}") })
        if (!track.online) Do("Edit details", Icons.Rounded.Edit) { ui.sheet = Ui.Sheet.Edit(track) }
        sheet.remove?.let { Do("Remove from this playlist", Icons.Rounded.RemoveCircleOutline, true, after(it)) }
        if (!track.online) Do("Delete from this phone", Icons.Rounded.Delete, true, after { ui.delete(track) })
    }
}

@Composable
private fun PlaylistSheet(id: Int, close: () -> Unit) {
    val context = LocalContext.current
    val playlist = store.playlist(id) ?: return
    val tracks = store.tracks(playlist)
    val code = ShareCode.of(playlist.name, tracks.map { it.videoId })
    Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding()) {
        ListRow(playlist.name, tracks.size.songs(), lead = { PlaylistCover(playlist, 54.dp, radius = 8.dp) })
        HorizontalDivider(Modifier.padding(vertical = 6.dp))
        Do("Edit playlist", Icons.Rounded.Edit) { ui.sheet = Ui.Sheet.Arrange(playlist) }
        if (tracks.isNotEmpty()) {
            Do("Add to queue", Icons.AutoMirrored.Rounded.QueueMusic) { close(); player.add(tracks); ui.say("Added to the queue") }
            Do("Add to another playlist", Icons.AutoMirrored.Rounded.PlaylistAdd) { ui.sheet = Ui.Sheet.Add(tracks) }
            Do("Share with SoloQ", Icons.Rounded.Share) { close(); share(context, code.text) }
            Do(if (tracks.size > 50) "Share the first 50 on YouTube" else "Share as a YouTube link", Icons.Rounded.Link) { close(); share(context, code.link) }
        }
        Do("Delete playlist", Icons.Rounded.Delete, true) { close(); ui.delete(playlist) }
    }
}

@Composable
private fun SleepSheet(close: () -> Unit) = Column(Modifier.navigationBarsPadding()) {
    Text("Sleep timer", Modifier.padding(horizontal = 24.dp, vertical = 8.dp), style = MaterialTheme.typography.titleLarge)
    for (minutes in listOf(15, 30, 45, 60)) Do("$minutes minutes", Icons.Rounded.Bedtime) { player.sleep(minutes); close() }
    Do("End of this song", Icons.Rounded.Bedtime) { player.sleepAtEndOfSong(); close() }
    if (player.sleepAt != null || player.sleepAfterSong) Do("Turn off", Icons.Rounded.Close, true) { player.sleep(null); close() }
}

/** The title of a sheet, with what ends it. */
@Composable
private fun SheetTitle(title: String, done: String? = null, ready: Boolean = true, action: () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().padding(start = 24.dp, end = 12.dp, bottom = 8.dp).heightIn(min = 44.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (done != null) Pill(done, null, enabled = ready, onClick = action)
    }
}

@Composable
private fun AddSheet(tracks: List<Track>, close: () -> Unit) = Column(Modifier.navigationBarsPadding()) {
    SheetTitle(if (tracks.size == 1) "Add to playlist" else "Add ${tracks.size.songs()}")
    LazyColumn {
        item { ListRow("New playlist", "", titleColor = Styles.accent, onClick = { ui.sheet = Ui.Sheet.New(tracks) }, lead = { IconCover(Icons.Rounded.Add, 48.dp) }) }
        items(store.playlists, { it.id }) { playlist ->
            ListRow(playlist.name, playlist.trackIds.size.songs(), onClick = { close(); ui.add(tracks, playlist) }, lead = { PlaylistCover(playlist, 48.dp, radius = 7.dp) }) {
                if (tracks.all { it.id in playlist.trackIds }) Icon(Icons.Rounded.Check, "Already there", Modifier.padding(end = 12.dp), tint = Styles.accent)
            }
        }
    }
}

@Composable
private fun Field(value: String, label: String, modifier: Modifier = Modifier, hint: String = "", done: (() -> Unit)? = null, change: (String) -> Unit) = OutlinedTextField(
    value, change, modifier.fillMaxWidth(), label = { Text(label) }, supportingText = if (hint.isEmpty()) null else ({ Text(hint) }), singleLine = true, shape = rounded(14.dp),
    keyboardOptions = KeyboardOptions(KeyboardCapitalization.Sentences, imeAction = if (done == null) ImeAction.Next else ImeAction.Done), keyboardActions = KeyboardActions(onDone = { done?.invoke() }),
)

@Composable
private fun NewSheet(tracks: List<Track>, close: () -> Unit) {
    var name by remember { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    val create = {
        val title = name.trim()
        if (title.isNotEmpty()) {
            close()
            ui.attempt {
                val playlist = store.createPlaylist(title, tracks.filter { !it.online }.map { it.id })
                val songs = tracks.filter { it.online }
                if (songs.isEmpty()) ui.say("Created $title") else ui.add(songs, playlist)
            }
        }
    }
    Column(Modifier.navigationBarsPadding().imePadding().padding(bottom = 16.dp)) {
        SheetTitle("New playlist", "Create", name.isNotBlank(), create)
        Field(name, "Name", Modifier.padding(horizontal = 24.dp).focusRequester(focus), done = create) { name = it }
    }
    LaunchedEffect(Unit) {
        delay(250) // the sheet arrives first
        runCatching { focus.requestFocus() }
    }
}

/** Title, artists and album of a song. They are also written into its file. */
@Composable
private fun EditSheet(track: Track, close: () -> Unit) {
    var title by remember { mutableStateOf(track.title) }
    var artists by remember { mutableStateOf(track.artistIds.mapNotNull { store.artist(it)?.name }.joinToString(", ").ifEmpty { track.artist }) }
    var album by remember { mutableStateOf(store.album(track.albumId)?.title.orEmpty()) }
    val names = artists.split(',').map { it.trim() }.filter { it.isNotEmpty() }
    Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding().imePadding().padding(bottom = 16.dp)) {
        SheetTitle("Edit details", "Save", title.isNotBlank() && names.isNotEmpty()) {
            close()
            ui.attempt {
                try {
                    store.edit(track.id, title.trim(), names, album.trim().ifEmpty { null })
                } finally {
                    player.refresh(track.id)
                }
            }
        }
        Column(Modifier.padding(horizontal = 24.dp), Arrangement.spacedBy(10.dp)) {
            Field(title, "Title") { title = it }
            Field(artists, "Artists", hint = "Separate several artists with commas.") { artists = it }
            Field(album, "Album") { album = it }
        }
    }
}

/** Name, cover and order of a playlist. */
@Composable
private fun ArrangeSheet(playlist: Playlist, close: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val before = remember { store.tracks(playlist) }
    var name by remember { mutableStateOf(playlist.name) }
    var tracks by remember { mutableStateOf(before) }
    var picture by remember { mutableStateOf<ByteArray?>(null) }
    var plain by remember { mutableStateOf(false) } // back to the covers of the songs
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { chosen ->
        if (chosen != null) scope.launch {
            try {
                picture = photo(context, chosen)
            } catch (error: Exception) {
                log("No picture", error)
                ui.say("This picture can't be used. Try another one.")
            }
        }
    }
    val list = rememberLazyListState()
    val moving = rememberReorderableLazyListState(list) { from, to ->
        val at = tracks.indexOfFirst { it.id == from.key }
        val into = tracks.indexOfFirst { it.id == to.key }
        if (at >= 0 && into >= 0) tracks = tracks.toMutableList().apply { add(into, removeAt(at)) }
    }
    Column(Modifier.fillMaxHeight(0.92f).imePadding()) {
        SheetTitle("Edit playlist", "Save", name.isNotBlank()) {
            close()
            ui.attempt {
                val left = tracks.map { it.id }
                val gone = before.map { it.id } - left.toSet()
                if (name.trim() != playlist.name) store.rename(playlist, name.trim())
                if (gone.isNotEmpty()) store.remove(gone, playlist)
                if (left != before.map { it.id } - gone.toSet()) store.arrange(playlist, left)
                val new = picture
                if (new != null) store.setCover(playlist, new) else if (plain && playlist.cover != null) store.setCover(playlist, null)
            }
        }
        LazyColumn(state = list) {
            item("top") {
                Row(Modifier.padding(horizontal = 24.dp).padding(bottom = 10.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
                    Box(Modifier.clip(rounded(12.dp)).clickable { pick.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }.semantics { contentDescription = "Choose a cover" }) {
                        val image = remember(picture) { picture?.let { BitmapFactory.decodeByteArray(it, 0, it.size).asImageBitmap() } }
                        if (image != null) Image(image, null, Modifier.size(92.dp), contentScale = ContentScale.Crop)
                        else PlaylistCover(if (plain) playlist.copy(cover = null) else playlist, 92.dp, radius = 12.dp)
                        Icon(Icons.Rounded.CameraAlt, null, Modifier.align(Alignment.BottomEnd).padding(5.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surface).padding(6.dp).size(16.dp))
                    }
                    Column {
                        Field(name, "Name", done = {}) { name = it }
                        if (picture != null || (playlist.cover != null && !plain)) Tap("Use the covers of the songs") { picture = null; plain = true }
                    }
                }
            }
            items(tracks, { it.id }) { track ->
                ReorderableItem(moving, track.id) { held ->
                    ListRow(track.title, track.artist, Modifier.background(if (held) MaterialTheme.colorScheme.surfaceContainerHighest else Color.Transparent), lead = { Cover(track.cover, track.color, 42.dp, shape = rounded(6.dp)) }) {
                        IconButton({ tracks = tracks - track }) { Icon(Icons.Rounded.RemoveCircleOutline, "Remove ${track.title}", tint = MaterialTheme.colorScheme.error) }
                        IconButton({}, Modifier.draggableHandle()) { Icon(Icons.Rounded.DragHandle, "Move ${track.title}", tint = Styles.quiet) }
                    }
                }
            }
        }
    }
}

/** Photos can be large and in a format the core doesn't read. */
private suspend fun photo(context: Context, address: Uri): ByteArray = withContext(Dispatchers.IO) {
    val image = if (Build.VERSION.SDK_INT >= 28) ImageDecoder.decodeBitmap(ImageDecoder.createSource(context.contentResolver, address)) { decoder, info, _ ->
        decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        val scale = minOf(1f, 1200f / maxOf(info.size.width, info.size.height))
        decoder.setTargetSize(maxOf(1, (info.size.width * scale).toInt()), maxOf(1, (info.size.height * scale).toInt()))
    } else {
        val whole = context.contentResolver.openInputStream(address)!!.use { BitmapFactory.decodeStream(it) }
        val scale = minOf(1f, 1200f / maxOf(whole.width, whole.height))
        Bitmap.createScaledBitmap(whole, maxOf(1, (whole.width * scale).toInt()), maxOf(1, (whole.height * scale).toInt()), true)
    }
    ByteArrayOutputStream().also { image.compress(Bitmap.CompressFormat.JPEG, 90, it) }.toByteArray()
}

@Composable
private fun QueueSheet() {
    val list = rememberLazyListState()
    val moving = rememberReorderableLazyListState(list) { from, to ->
        val one = from.key as? Long
        val other = to.key as? Long
        if (one != null && other != null) player.move(one, other)
    }
    val upcoming = player.upcoming
    Column(Modifier.fillMaxHeight(0.92f)) {
        Row(Modifier.padding(start = 24.dp, end = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Queue", Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
            Tap("Clear", enabled = upcoming.isNotEmpty()) { player.clearUpcoming() }
        }
        LazyColumn(Modifier.weight(1f), list) {
            player.current?.let { current ->
                item("now") {
                    Heading("Now playing", 8.dp)
                    ListRow(current.title, current.artist, titleColor = Styles.accent, lead = { Cover(current.cover, current.color, 44.dp, shape = rounded(6.dp)) }) { Box(Modifier.padding(end = 14.dp)) { Bars(Styles.accent) } }
                }
            }
            item("next") {
                Heading("Next")
                if (upcoming.isEmpty()) Text("Nothing. Tap the dots next to a song to add it.", Modifier.padding(horizontal = side), color = Styles.quiet)
            }
            items(upcoming, { it.uid }) { entry ->
                val track = store.track(entry.track) ?: return@items
                ReorderableItem(moving, entry.uid) { held ->
                    ListRow(
                        track.title, track.artist, Modifier.background(if (held) MaterialTheme.colorScheme.surfaceContainerHighest else Color.Transparent),
                        onClick = { player.jump(entry) }, lead = { Cover(track.cover, track.color, 44.dp, shape = rounded(6.dp)) },
                    ) {
                        IconButton({ player.remove(entry) }) { Icon(Icons.Rounded.Close, "Remove ${track.title}", tint = Styles.quiet) }
                        IconButton({}, Modifier.draggableHandle()) { Icon(Icons.Rounded.DragHandle, "Move ${track.title}", tint = Styles.quiet) }
                    }
                }
            }
            item("end") { Box(Modifier.navigationBarsPadding().height(16.dp)) }
        }
    }
}

/** Mixes the three colours of an own look. */
@Composable
private fun OwnLookSheet(start: Look, close: () -> Unit) {
    val known = prefs.looks.any { it.id == start.id }
    var look by remember { mutableStateOf(start) }
    var part by remember { mutableStateOf(1) }
    Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding().imePadding().padding(bottom = 12.dp)) {
        SheetTitle("Your own look", "Save", look.id.isNotBlank()) {
            var name = look.id.trim()
            while ((Look.all + prefs.looks).any { it.id == name && !(known && name == start.id) }) name += " 2"
            val new = look.copy(id = name, light = Look.brightness(look.background) > 0.55f)
            prefs.looks = if (known) prefs.looks.map { if (it.id == start.id) new else it } else listOf(new) + prefs.looks
            prefs.look = name
            close()
        }
        Column(Modifier.padding(horizontal = 24.dp), Arrangement.spacedBy(14.dp), Alignment.CenterHorizontally) {
            LookSample(look, Modifier.padding(vertical = 22.dp).scale(1.5f))
            Field(look.id, "Name", done = {}) { look = look.copy(id = it) }
            Choice(listOf("Background", "Accent", "Text"), part) { part = it }
            val value = when (part) { 0 -> look.background; 1 -> look.accent; else -> look.text }
            Mixer(value, part) { new -> look = when (part) { 0 -> look.copy(background = new); 1 -> look.copy(accent = new); else -> look.copy(text = new) } }
            if (kotlin.math.abs(Look.brightness(look.background) - Look.brightness(look.text)) < 0.4f)
                Text("The text will be hard to read on this background.", color = MaterialTheme.colorScheme.error, textAlign = TextAlign.Center, style = MaterialTheme.typography.bodyMedium)
            if (known) Tap("Delete this look", color = MaterialTheme.colorScheme.error) {
                prefs.looks = prefs.looks.filter { it.id != start.id }
                if (prefs.look == start.id) prefs.look = Look.all[0].id
                close()
            }
        }
    }
}

@Composable
private fun Mixer(value: String, part: Int, change: (String) -> Unit) {
    val hsv = remember(part) { FloatArray(3).also { android.graphics.Color.colorToHSV(colour(value).toArgb(), it) } }
    var hue by remember(part) { mutableFloatStateOf(hsv[0]) }
    var saturation by remember(part) { mutableFloatStateOf(hsv[1]) }
    var brightness by remember(part) { mutableFloatStateOf(hsv[2]) }
    fun tell() = change(Color.hsv(hue.coerceIn(0f, 360f), saturation, brightness).hex)
    Column {
        Mix("Colour", hue, 360f, List(7) { Color.hsv(it * 60f, 1f, 1f) }) { hue = it; tell() }
        Mix("Strength", saturation, 1f, listOf(Color.hsv(hue, 0f, brightness), Color.hsv(hue, 1f, brightness))) { saturation = it; tell() }
        Mix("Brightness", brightness, 1f, listOf(Color.Black, Color.hsv(hue, saturation, 1f))) { brightness = it; tell() }
    }
}

/** A slider on the colours it leads to. */
@Composable
private fun Mix(title: String, value: Float, most: Float, colours: List<Color>, change: (Float) -> Unit) {
    Column(Modifier.padding(vertical = 2.dp)) {
        Text(title, color = Styles.quiet, style = MaterialTheme.typography.bodyMedium)
        Box(contentAlignment = Alignment.Center) {
            Box(Modifier.padding(horizontal = 4.dp).fillMaxWidth().height(16.dp).clip(CircleShape).background(Brush.horizontalGradient(colours)))
            Slider(
                value, change, Modifier.semantics { contentDescription = title }, valueRange = 0f..most,
                colors = SliderDefaults.colors(
                    thumbColor = MaterialTheme.colorScheme.onSurface, activeTrackColor = Color.Transparent, inactiveTrackColor = Color.Transparent,
                    activeTickColor = Color.Transparent, inactiveTickColor = Color.Transparent,
                ),
            )
        }
    }
}
