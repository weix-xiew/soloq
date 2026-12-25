package io.github.weixxiew.soloq

import android.os.Build
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

val store get() = app.store
val prefs get() = app.prefs
val player get() = app.player
val ui get() = app.ui
val sync get() = app.sync

/** How much of the bottom is covered by the bar and the small player. */
val LocalRoom = compositionLocalOf { 0.dp }

val side = 18.dp

@Composable
fun SoloQTheme(content: @Composable () -> Unit) {
    val look = prefs.theme
    val accent = prefs.accent(player.current?.color)
    val type = prefs.type
    val scheme = remember(look, accent) {
        val behind = colour(look.background)
        val text = colour(look.text)
        fun raised(amount: Float) = text.copy(alpha = amount).compositeOver(behind)
        val on = if (look.light) Color.White else behind
        (if (look.light) lightColorScheme() else darkColorScheme()).copy(
            primary = accent, onPrimary = on, primaryContainer = accent.copy(alpha = 0.25f).compositeOver(behind), onPrimaryContainer = text,
            secondary = accent, onSecondary = on, secondaryContainer = accent.copy(alpha = 0.22f).compositeOver(behind), onSecondaryContainer = text,
            background = behind, onBackground = text, surface = behind, onSurface = text, onSurfaceVariant = text.copy(alpha = 0.68f).compositeOver(behind),
            surfaceVariant = raised(0.1f), surfaceContainerLowest = behind, surfaceContainerLow = raised(0.05f), surfaceContainer = raised(0.08f),
            surfaceContainerHigh = raised(0.1f), surfaceContainerHighest = raised(0.14f), surfaceTint = Color.Transparent,
            outline = text.copy(alpha = 0.4f), outlineVariant = text.copy(alpha = 0.16f),
            error = if (look.light) Color(0xFFB3261E) else Color(0xFFFF8A80), inverseSurface = text, inverseOnSurface = behind,
        )
    }
    val typography = remember(type) {
        fun TextStyle.styled(weight: FontWeight? = null) = copy(fontFamily = type.family, fontWeight = weight ?: fontWeight, letterSpacing = 0.sp)
        Typography().run {
            copy(
                headlineLarge = headlineLarge.styled(FontWeight.Bold), headlineMedium = headlineMedium.styled(FontWeight.Bold), headlineSmall = headlineSmall.styled(FontWeight.Bold),
                titleLarge = titleLarge.styled(FontWeight.Bold), titleMedium = titleMedium.styled(FontWeight.SemiBold), titleSmall = titleSmall.styled(FontWeight.SemiBold),
                bodyLarge = bodyLarge.styled(), bodyMedium = bodyMedium.styled(), bodySmall = bodySmall.styled(),
                labelLarge = labelLarge.styled(FontWeight.SemiBold), labelMedium = labelMedium.styled(), labelSmall = labelSmall.styled(),
            )
        }
    }
    MaterialTheme(scheme, typography = typography) {
        CompositionLocalProvider(LocalContentColor provides scheme.onSurface, LocalTextStyle provides typography.bodyLarge, content = content)
    }
}

object Styles {
    val quiet @Composable get() = MaterialTheme.colorScheme.onSurfaceVariant
    val accent @Composable get() = MaterialTheme.colorScheme.primary
    val card @Composable get() = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.07f)
}

/** Corners as round as the user likes them. */
@Composable
fun rounded(radius: Dp) = RoundedCornerShape(radius * prefs.corners)

/** What is behind every page. */
@Composable
fun Backdrop(color: String?, modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val base = MaterialTheme.colorScheme.background
    Box(modifier.fillMaxSize().background(base)) {
        val playing = player.current
        if (prefs.behind == Prefs.Behind.Glow && color != null) {
            val strength = (if (prefs.theme.light) 0.3f else 0.42f) * prefs.glow
            Box(Modifier.fillMaxWidth().height(420.dp).background(Brush.verticalGradient(listOf(colour(color).copy(alpha = strength.coerceIn(0f, 1f)), Color.Transparent))))
        } else if (prefs.behind == Prefs.Behind.Cover && playing != null) {
            BlurredCover(playing, Modifier.alpha((0.45f * prefs.glow).coerceIn(0f, 1f)))
        }
        content()
    }
}

/** The cover as a soft cloud of its colours. */
@Composable
fun BlurredCover(track: Track, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxSize().clipToBounds()) {
        val soft = if (Build.VERSION.SDK_INT >= 31) Modifier.blur(60.dp) else Modifier
        Picture(track.cover, 24, Modifier.fillMaxSize().scale(1.25f).then(soft))
    }
}
