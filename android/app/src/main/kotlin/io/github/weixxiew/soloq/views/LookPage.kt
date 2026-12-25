package io.github.weixxiew.soloq

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material.icons.rounded.UnfoldMore
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

// Rows of settings

fun LazyListScope.section(title: String, footer: String = "", content: @Composable () -> Unit) = item(title) {
    Column(Modifier.padding(horizontal = side).padding(top = 18.dp)) {
        if (title.isNotEmpty()) Text(title, Modifier.padding(start = 6.dp, bottom = 8.dp), color = Styles.quiet, style = MaterialTheme.typography.titleSmall)
        Column(Modifier.fillMaxWidth().clip(rounded(18.dp)).background(Styles.card).padding(vertical = 4.dp)) { content() }
        if (footer.isNotEmpty()) Text(footer, Modifier.padding(horizontal = 6.dp, vertical = 8.dp), color = Styles.quiet, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun SettingRow(title: String, modifier: Modifier = Modifier, icon: ImageVector? = null, value: String = "", color: Color = Color.Unspecified, enabled: Boolean = true, onClick: (() -> Unit)? = null, end: @Composable () -> Unit = {}) {
    val tap = if (onClick != null) Modifier.clickable(enabled, onClick = onClick) else Modifier
    Row(modifier.fillMaxWidth().then(tap).padding(horizontal = 16.dp, vertical = 14.dp).alpha(if (enabled) 1f else 0.4f), verticalAlignment = Alignment.CenterVertically) {
        if (icon != null) Icon(icon, null, Modifier.padding(end = 14.dp), tint = Styles.accent)
        Text(title, Modifier.weight(1f).padding(end = 10.dp), color = color)
        if (value.isNotEmpty()) Text(value, color = Styles.quiet, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
        end()
    }
}

/** Something to do, in the colour of things that can be tapped. */
@Composable
fun ActionRow(title: String, danger: Boolean = false, enabled: Boolean = true, onClick: () -> Unit) =
    SettingRow(title, color = if (danger) MaterialTheme.colorScheme.error else Styles.accent, enabled = enabled, onClick = onClick)

@Composable
fun SwitchRow(title: String, on: Boolean, enabled: Boolean = true, change: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(enabled, role = Role.Switch) { change(!on) }.padding(start = 16.dp, end = 12.dp, top = 4.dp, bottom = 4.dp).alpha(if (enabled) 1f else 0.4f), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f).padding(end = 10.dp))
        Switch(on, change, enabled = enabled)
    }
}

@Composable
fun PickRow(title: String, options: List<String>, chosen: Int, choose: (Int) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        SettingRow(title, value = options.getOrElse(chosen) { "" }, onClick = { open = true }) { Icon(Icons.Rounded.UnfoldMore, null, Modifier.padding(start = 4.dp).size(18.dp), tint = Styles.quiet) }
        Box(Modifier.align(Alignment.TopEnd)) {
            DropdownMenu(open, { open = false }) {
                options.forEachIndexed { at, option -> DropdownMenuItem({ Text(option) }, { choose(at); open = false }, trailingIcon = { if (at == chosen) Icon(Icons.Rounded.Check, null) }) }
            }
        }
    }
}

@Composable
fun SliderRow(title: String, value: Float, range: ClosedFloatingPointRange<Float>, change: (Float) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f))
        Slider(value, change, Modifier.weight(1.1f).semantics { contentDescription = title }, valueRange = range)
    }
}

@Composable
fun StepRow(title: String, value: String, less: (() -> Unit)?, more: (() -> Unit)?) {
    Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f))
        IconButton({ less?.invoke() }, enabled = less != null) { Icon(Icons.Rounded.Remove, "Less: $title") }
        Text(value, Modifier.width(38.dp), textAlign = androidx.compose.ui.text.style.TextAlign.Center, style = MaterialTheme.typography.titleSmall)
        IconButton({ more?.invoke() }, enabled = more != null) { Icon(Icons.Rounded.Add, "More: $title") }
    }
}

/** Everything about how the app looks. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LookPage() = Page("Look") {
    item("title") { Text("Look", Modifier.padding(horizontal = side), style = MaterialTheme.typography.headlineMedium) }
    section("Colours of the app", if (prefs.looks.isEmpty()) "" else "Hold one of your own to change or delete it.") {
        FlowRow(Modifier.fillMaxWidth().padding(14.dp), Arrangement.spacedBy(12.dp, Alignment.CenterHorizontally), Arrangement.spacedBy(14.dp)) {
            for (look in prefs.looks) Swatch(look, own = true)
            for (look in Look.all) Swatch(look)
            Column(Modifier.clip(RoundedCornerShape(14.dp)).clickable { ui.sheet = Ui.Sheet.Own(fresh()) }, Arrangement.spacedBy(6.dp), Alignment.CenterHorizontally) {
                Box(Modifier.size(74.dp, 84.dp).border(1.5.dp, Styles.quiet, RoundedCornerShape(14.dp)), Alignment.Center) { Icon(Icons.Rounded.Add, null) }
                Text("Your own", style = MaterialTheme.typography.labelMedium)
            }
        }
        if (prefs.looks.any { it.id == prefs.look }) ActionRow("Edit “${prefs.look}”") { ui.sheet = Ui.Sheet.Own(prefs.theme) }
    }
    section("Colours") {
        SwitchRow("Colours from the cover", prefs.coverAccent) { prefs.coverAccent = it }
        PickRow("Behind the pages", Prefs.Behind.entries.map { it.name }, prefs.behind.ordinal) { prefs.behind = Prefs.Behind.entries[it] }
        if (prefs.behind != Prefs.Behind.Plain) SliderRow("Strength", prefs.glow, 0.2f..1.6f) { prefs.glow = it }
    }
    section("Shapes and text") {
        PickRow("Font", Prefs.Type.entries.map { it.title }, prefs.type.ordinal) { prefs.type = Prefs.Type.entries[it] }
        SliderRow("Round corners", prefs.corners, 0f..2f) { prefs.corners = it }
    }
    section("Page of the song") {
        SwitchRow("Cover behind the page", prefs.coverBackground) { prefs.coverBackground = it }
        SwitchRow("Round cover", prefs.round) { prefs.round = it }
        SwitchRow("Spin the cover", prefs.spin, prefs.round) { prefs.spin = it }
        if (prefs.round && prefs.spin) SliderRow("One turn, ${prefs.turn.toInt()} s", prefs.turn, 4f..60f) { prefs.turn = it.toInt().toFloat() }
        SwitchRow("Rays move with the music", prefs.rays) { prefs.rays = it }
        if (prefs.rays) SliderRow("Length of the rays", prefs.beams, 0.4f..2f) { prefs.beams = it }
    }
    section("Lyrics") {
        SwitchRow("Open songs with lyrics", prefs.openLyrics) { prefs.openLyrics = it }
        PickRow("Size", Prefs.LyricsSize.entries.map { it.title }, prefs.lyricsSize.ordinal) { prefs.lyricsSize = Prefs.LyricsSize.entries[it] }
        SwitchRow("In the middle", prefs.centredLyrics) { prefs.centredLyrics = it }
        if (android.os.Build.VERSION.SDK_INT >= 31) SwitchRow("Blur the other lines", prefs.blurLyrics) { prefs.blurLyrics = it }
        SwitchRow("Words glow while they are sung", prefs.glowingWords) { prefs.glowingWords = it }
    }
    section("Home") {
        val pages = Ui.Tab.entries.filter { it != Ui.Tab.Settings }
        PickRow("Open the app on", pages.map { it.name }, pages.indexOf(prefs.startPage)) { prefs.startPage = pages[it] }
        for (shelf in Prefs.Shelf.entries) SwitchRow(shelf.title, prefs.shows(shelf)) { prefs.hiddenShelves = if (it) prefs.hiddenShelves - shelf.name else prefs.hiddenShelves + shelf.name }
    }
    section("", "Your own looks stay.") { ActionRow("Back to the standard look") { prefs.reset() } }
}

/** A copy of the current look under a new name. */
private fun fresh(): Look {
    val names = generateSequence(1) { it + 1 }.map { if (it == 1) "My look" else "My look $it" }
    return prefs.theme.copy(id = names.first { name -> prefs.looks.none { it.id == name } })
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Swatch(look: Look, own: Boolean = false) {
    val chosen = prefs.look == look.id
    Column(
        Modifier.width(74.dp).clip(RoundedCornerShape(14.dp)).combinedClickable(onLongClick = if (own) ({ ui.sheet = Ui.Sheet.Own(look) }) else null) { prefs.look = look.id }.semantics { selected = chosen },
        Arrangement.spacedBy(6.dp), Alignment.CenterHorizontally,
    ) {
        LookSample(look, Modifier.border(if (chosen) 3.dp else 1.dp, if (chosen) Styles.accent else MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(14.dp)))
        Text(look.id, style = MaterialTheme.typography.labelMedium, fontWeight = if (chosen) FontWeight.Bold else FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun LookSample(look: Look, modifier: Modifier = Modifier) {
    Box(modifier.size(74.dp, 84.dp).clip(RoundedCornerShape(14.dp)).background(colour(look.background)).padding(11.dp), Alignment.BottomStart) {
        Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Box(Modifier.size(22.dp).clip(CircleShape).background(colour(look.accent)))
            Box(Modifier.size(34.dp, 5.dp).clip(CircleShape).background(colour(look.text)))
            Box(Modifier.size(22.dp, 5.dp).clip(CircleShape).background(colour(look.text).copy(alpha = 0.4f)))
        }
    }
}
