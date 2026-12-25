package io.github.weixxiew.soloq

import android.content.Context
import android.content.SharedPreferences
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.text.font.DeviceFontFamilyName
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.core.content.edit
import kotlinx.serialization.Serializable
import kotlin.math.abs
import kotlin.reflect.KProperty

/** How the user wants the app to look and play. */
class Prefs(context: Context) {
    enum class LyricsSize(val title: String, val points: Int) { Small("Small", 23), Medium("Medium", 28), Large("Large", 34) }

    enum class Type(val title: String, val family: FontFamily) {
        Standard("Standard", FontFamily.Default),
        Narrow("Narrow", FontFamily(Font(DeviceFontFamilyName("sans-serif-condensed")), Font(DeviceFontFamilyName("sans-serif-condensed"), FontWeight.Bold))),
        Serif("Serif", FontFamily.Serif),
        Mono("Typewriter", FontFamily.Monospace),
    }

    /** What is behind the pages. */
    enum class Behind { Plain, Glow, Cover }

    enum class Shelf(val title: String) { Shortcuts("Playlists"), Played("Recently played"), Recommended("Recommended"), Added("Recently added"), Most("Most played") }

    private val saved: SharedPreferences = context.getSharedPreferences("prefs", Context.MODE_PRIVATE)

    /** A value that is kept and that the pages follow. */
    private inner class Kept<Value>(private val name: String, private val standard: Value, private val read: (String) -> Value?, private val write: (Value) -> String = { it.toString() }) {
        private var value by mutableStateOf(saved.getString(name, null)?.let { runCatching { read(it) }.getOrNull() } ?: standard)
        operator fun getValue(owner: Any?, property: KProperty<*>) = value
        operator fun setValue(owner: Any?, property: KProperty<*>, new: Value) {
            value = new
            saved.edit { putString(name, write(new)) }
        }
    }

    private fun flag(name: String, standard: Boolean) = Kept(name, standard, String::toBooleanStrictOrNull)
    private fun number(name: String, standard: Float) = Kept(name, standard, String::toFloatOrNull)

    var look by Kept("look", Look.all[0].id, { it })
    var coverAccent by flag("coverAccent", true)
    var coverBackground by flag("coverBackground", true)
    var round by flag("round", true)
    var spin by flag("spin", true)
    var rays by flag("rays", true)
    var openLyrics by flag("openLyrics", false)
    var blurLyrics by flag("blurLyrics", true)
    var lyricsSize by Kept("lyricsSize", LyricsSize.Medium, LyricsSize::valueOf)
    var crossfade by Kept("crossfade", 4, String::toIntOrNull)

    /** The user's own looks. */
    var looks: List<Look> by Kept("looks", emptyList(), { json.decodeFromString<List<Look>>(it) }, { json.encodeToString(it) })
    var type by Kept("type", Type.Standard, Type::valueOf)
    var behind by Kept("behind", Behind.Glow, Behind::valueOf)
    var glow by number("glow", 1f)

    /** 0 for square covers and buttons, 1 is the standard. */
    var corners by number("corners", 1f)
    var turn by number("turn", 26f)
    var beams by number("beams", 1f)
    var centredLyrics by flag("centredLyrics", false)
    var glowingWords by flag("glowingWords", true)
    var hiddenShelves: Set<String> by Kept("hiddenShelves", emptySet(), { json.decodeFromString<Set<String>>(it) }, { json.encodeToString(it) })
    var startPage by Kept("startPage", Ui.Tab.Home, Ui.Tab::valueOf)
    var autoCopy by flag("autoCopy", true)
    var songOrder by Kept("songOrder", "Title", { it })
    var searches: List<String> by Kept("searches", emptyList(), { json.decodeFromString<List<String>>(it) }, { json.encodeToString(it) })
    var lyricsAsked: Set<String> by Kept("lyricsAsked", emptySet(), { json.decodeFromString<Set<String>>(it) }, { json.encodeToString(it) })

    /** The standard look. Own looks, crossfade and copying aren't touched. */
    fun reset() {
        look = Look.all[0].id; type = Type.Standard; behind = Behind.Glow
        coverAccent = true; coverBackground = true; round = true; spin = true; rays = true
        openLyrics = false; blurLyrics = true; centredLyrics = false; glowingWords = true; lyricsSize = LyricsSize.Medium
        glow = 1f; corners = 1f; turn = 26f; beams = 1f
        hiddenShelves = emptySet(); startPage = Ui.Tab.Home
    }

    val theme get() = (looks + Look.all).firstOrNull { it.id == look } ?: Look.all[0]
    fun shows(shelf: Shelf) = shelf.name !in hiddenShelves

    /** The colour of a song's cover, bright or dark enough for this look; the look's own colour without one. */
    fun accent(color: String?): Color = (if (coverAccent) color?.let { Look.readable(it, theme.light) } else null) ?: colour(theme.accent)
}

/** Colours of the whole app; the same presets as in SoloQ on the computer. */
@Serializable
data class Look(val id: String, val background: String, val accent: String, val text: String, val light: Boolean = false) {
    companion object {
        val all = listOf(
            Look("SoloQ", "#14110d", "#f2b25c", "#fbf3e6"),
            Look("Midnight", "#0a0f1c", "#7db4ff", "#e8eefb"),
            Look("Blackout", "#000000", "#f2f2f2", "#f2f2f2"),
            Look("Neon", "#0d0618", "#ff3dcb", "#f4eaff"),
            Look("Aurora", "#07131a", "#5ee6c5", "#e6f7f4"),
            Look("Sunset", "#1a0e18", "#ff8a5c", "#ffeee6"),
            Look("Forest", "#0e1610", "#b6d97a", "#edf3e4"),
            Look("Paper", "#e6dcc8", "#9c3b22", "#2b2118", light = true),
            Look("Sakura", "#f7e3e8", "#b8336a", "#3a1826", light = true),
        )

        fun readable(hex: String, light: Boolean): Color? {
            val hsv = FloatArray(3)
            android.graphics.Color.colorToHSV(parsed(hex)?.toArgb() ?: return null, hsv)
            val (hue, saturation, brightness) = hsv
            // Blue looks darker than other colours of the same brightness, so it gives up some saturation.
            val bluish = maxOf(0f, 1 - abs(hue / 360 - 0.66f) / 0.14f)
            return if (light) Color.hsv(hue, minOf(1f, saturation * 1.15f), minOf(brightness, 0.55f))
            else Color.hsv(hue, minOf(saturation, 0.72f - 0.25f * bluish), maxOf(brightness, 0.92f))
        }

        /** How bright a colour looks, 0 to 1. */
        fun brightness(hex: String) = colour(hex).run { 0.299f * red + 0.587f * green + 0.114f * blue }
    }
}

private fun parsed(hex: String): Color? =
    if (hex.length == 7 && hex[0] == '#') hex.drop(1).toIntOrNull(16)?.let { Color(0xFF000000.toInt() or it) } else null

fun colour(hex: String): Color = parsed(hex) ?: Color.Gray
val Color.hex get() = "#%06x".format(toArgb() and 0xFFFFFF)
