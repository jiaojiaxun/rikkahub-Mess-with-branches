package me.rerere.rikkahub.ui.theme.presets

import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import me.rerere.rikkahub.R
import me.rerere.rikkahub.ui.theme.PresetTheme

/**
 * Claude 杂志风（rh-batch400）
 *
 * 取自视觉拆解的四色体系，铁律是一页不超过三个颜色：
 * - 奶油底 #FAF9F5 铺满全场，不用纯白
 * - 赤陶 #D97757 是唯一强调色，只点一下
 * - 深墨 #1F1F1F 写字，代替纯黑
 * - 暖棕 #8A7E72 做辅助层级
 *
 * 配套在 Theme.kt 里走 ClaudeShapes（24dp 大圆角）和 standard 动效
 * （淡入不弹跳），对应「不冷也不花，像翻一本杂志」。
 */
val ClaudeMagazineThemePreset by lazy {
    PresetTheme(
        id = "claude_magazine",
        name = {
            Text(stringResource(id = R.string.theme_name_claude_magazine))
        },
        standardLight = magazineLightScheme,
        standardDark = magazineDarkScheme,
    )
}

private val magazineLightScheme = lightColorScheme(
    primary = Color(0xFFD97757),
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFF6E1D7),
    onPrimaryContainer = Color(0xFF7A3520),
    inversePrimary = Color(0xFFE58A6B),
    secondary = Color(0xFF8A7E72),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = Color(0xFFEDE7DE),
    onSecondaryContainer = Color(0xFF3A332C),
    tertiary = Color(0xFFA08A76),
    onTertiary = Color(0xFFFFFFFF),
    tertiaryContainer = Color(0xFFEFE4D8),
    onTertiaryContainer = Color(0xFF4A3B2C),
    background = Color(0xFFFAF9F5),
    onBackground = Color(0xFF1F1F1F),
    surface = Color(0xFFFAF9F5),
    onSurface = Color(0xFF1F1F1F),
    surfaceVariant = Color(0xFFEFEAE2),
    onSurfaceVariant = Color(0xFF6B6158),
    inverseSurface = Color(0xFF2E2C29),
    inverseOnSurface = Color(0xFFF5F1EA),
    error = Color(0xFFB3402F),
    onError = Color(0xFFFFFFFF),
    errorContainer = Color(0xFFF8E1DC),
    onErrorContainer = Color(0xFF7E2418),
    outline = Color(0xFFC4BAAD),
    outlineVariant = Color(0xFFE3DCD2),
    scrim = Color(0xFF000000),
    surfaceBright = Color(0xFFFFFFFF),
    surfaceDim = Color(0xFFE8E3DA),
    surfaceContainerLowest = Color(0xFFFFFFFF),
    surfaceContainerLow = Color(0xFFF7F4EE),
    surfaceContainer = Color(0xFFF2EEE7),
    surfaceContainerHigh = Color(0xFFECE7DE),
    surfaceContainerHighest = Color(0xFFE5DFD5),
)

private val magazineDarkScheme = darkColorScheme(
    primary = Color(0xFFE58A6B),
    onPrimary = Color(0xFF4A1F0F),
    primaryContainer = Color(0xFF7A3B26),
    onPrimaryContainer = Color(0xFFF8D9CB),
    inversePrimary = Color(0xFFD97757),
    secondary = Color(0xFFBFB2A5),
    onSecondary = Color(0xFF322B24),
    secondaryContainer = Color(0xFF3E3831),
    onSecondaryContainer = Color(0xFFE8DFD5),
    tertiary = Color(0xFFC9B39D),
    onTertiary = Color(0xFF3A2C1E),
    tertiaryContainer = Color(0xFF4B3D2E),
    onTertiaryContainer = Color(0xFFEFE0CE),
    background = Color(0xFF191817),
    onBackground = Color(0xFFEDE7DE),
    surface = Color(0xFF191817),
    onSurface = Color(0xFFEDE7DE),
    surfaceVariant = Color(0xFF332F2A),
    onSurfaceVariant = Color(0xFFC4B8AA),
    inverseSurface = Color(0xFFEDE7DE),
    inverseOnSurface = Color(0xFF2E2C29),
    error = Color(0xFFF2B8A8),
    onError = Color(0xFF5C1809),
    errorContainer = Color(0xFF82281A),
    onErrorContainer = Color(0xFFFADAD3),
    outline = Color(0xFF5C544A),
    outlineVariant = Color(0xFF3A352F),
    scrim = Color(0xFF000000),
    surfaceBright = Color(0xFF403B35),
    surfaceDim = Color(0xFF191817),
    surfaceContainerLowest = Color(0xFF131211),
    surfaceContainerLow = Color(0xFF201E1C),
    surfaceContainer = Color(0xFF242220),
    surfaceContainerHigh = Color(0xFF2C2927),
    surfaceContainerHighest = Color(0xFF353230),
)
