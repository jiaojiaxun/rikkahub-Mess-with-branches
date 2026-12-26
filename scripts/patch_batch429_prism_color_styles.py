'''batch429: 移植 prism_ui 的「一个主色 → 四种配色风格」

【为什么只做这一块】
prism_ui（chen08209/prism_ui）是 Flutter/Dart 库，RikkaHub 是 Kotlin +
Jetpack Compose，运行时完全不同，不能当依赖装进来；而且它是 GPL-3.0，
照抄代码会传染许可。它能借鉴且本项目没有的只有两样：
 1. 一个种子色生成四种调性（vivid / tinted / soft / monochrome）
 2. 连续圆角（squircle）
本批只做第 1 项。第 2 项要自绘超椭圆 Path，风险大于收益，暂不做。

其余（液态玻璃、分组列表、iOS 开关、Sheet）现有 iOS 主题已经有了，
重复实现只会让三套设计并行维护。

【做法】
1. 新增 PrismColorStyle 枚举 + ColorScheme.withPrismStyle()
   - VIVID       不动，等于现在的样子
   - TINTED      背景各层向 primary 混色，深色模式混得更重
   - SOFT        强调色与容器降饱和
   - MONOCHROME  去掉色相，按亮度重算灰阶并补对比
   只改表面色与强调色，所有 onXxx 一律不动，避免对比度翻车。
2. Settings 增加 prismColorStyle（默认 VIVID，行为不变）
3. Theme.kt 在算完 colorScheme 后套用，AMOLED 覆盖仍放在最后
4. 设置页「界面风格」分组里加一行「配色风格」下拉

【验证锚点】
dex 里应能搜到「配色风格」「浸染」「灰阶」。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")

STYLE_FILE = os.path.join(JAVA, "ui/theme/PrismStyle.kt")
PREFS = os.path.join(JAVA, "data/datastore/PreferencesStore.kt")
THEME = os.path.join(JAVA, "ui/theme/Theme.kt")
SETTING_PAGE = os.path.join(JAVA, "ui/pages/setting/SettingPage.kt")

STYLE_SRC = '''package me.rerere.rikkahub.ui.theme

import androidx.compose.material3.ColorScheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import kotlinx.serialization.Serializable

/**
 * 配色风格（思想来自 prism_ui 的 ColorStyle）。
 *
 * 同一个主色，四种调性：
 *  - VIVID      主色抓眼，背景保持中性（等于改造前的样子）
 *  - TINTED     背景各层也吸收主色色相，整体更沉浸
 *  - SOFT       强调色降饱和，观感更温和
 *  - MONOCHROME 去掉色相，只留明暗层次
 */
@Serializable
enum class PrismColorStyle {
    VIVID,
    TINTED,
    SOFT,
    MONOCHROME;

    fun label(): String = when (this) {
        VIVID -> "鲜明"
        TINTED -> "浸染"
        SOFT -> "柔和"
        MONOCHROME -> "灰阶"
    }

    fun description(): String = when (this) {
        VIVID -> "主色作强调，背景保持中性"
        TINTED -> "背景也带上主色，整体更沉浸"
        SOFT -> "降低饱和，观感更温和"
        MONOCHROME -> "去掉色相，只留明暗对比"
    }
}

/**
 * 把一个 ColorScheme 按风格重算。
 *
 * 只动表面色与强调色，onXxx 全部保持原样——对比度由原主题保证，
 * 这里再改文字色很容易在某些主题上变成看不清。
 */
fun ColorScheme.withPrismStyle(style: PrismColorStyle, dark: Boolean): ColorScheme {
    return when (style) {
        PrismColorStyle.VIVID -> this

        PrismColorStyle.TINTED -> {
            // 深色模式背景本来就暗，tint 要给得更重才看得出差别
            val base = if (dark) 0.14f else 0.08f
            fun tint(c: Color, factor: Float): Color =
                lerp(c, primary, (base * factor).coerceIn(0f, 0.45f))

            copy(
                background = tint(background, 1f),
                surface = tint(surface, 1f),
                surfaceDim = tint(surfaceDim, 1.2f),
                surfaceBright = tint(surfaceBright, 1.2f),
                surfaceContainerLowest = tint(surfaceContainerLowest, 0.6f),
                surfaceContainerLow = tint(surfaceContainerLow, 0.8f),
                surfaceContainer = tint(surfaceContainer, 1f),
                surfaceContainerHigh = tint(surfaceContainerHigh, 1.2f),
                surfaceContainerHighest = tint(surfaceContainerHighest, 1.4f),
            )
        }

        PrismColorStyle.SOFT -> copy(
            primary = primary.desaturated(0.45f),
            secondary = secondary.desaturated(0.45f),
            tertiary = tertiary.desaturated(0.45f),
            primaryContainer = primaryContainer.desaturated(0.30f),
            secondaryContainer = secondaryContainer.desaturated(0.30f),
            tertiaryContainer = tertiaryContainer.desaturated(0.30f),
        )

        PrismColorStyle.MONOCHROME -> copy(
            primary = primary.grayed(),
            secondary = secondary.grayed(),
            tertiary = tertiary.grayed(),
            primaryContainer = primaryContainer.grayed(),
            secondaryContainer = secondaryContainer.grayed(),
            tertiaryContainer = tertiaryContainer.grayed(),
            surfaceTint = surfaceTint.grayed(),
        )
    }
}

/** 往灰度靠 [amount]：0 = 原色，1 = 全灰。 */
private fun Color.desaturated(amount: Float): Color {
    val lum = luminance()
    return lerp(this, Color(lum, lum, lum, alpha), amount.coerceIn(0f, 1f))
}

/**
 * 完全去色，但按亮度重算并补一点对比，避免灰阶在背景上糊成一片。
 * 暗色往上提、亮色往下压，保证强调色仍能从表面色里跳出来。
 */
private fun Color.grayed(): Color {
    val lum = luminance()
    val adjusted = if (lum < 0.5f) lum * 0.85f + 0.10f else lum * 0.92f + 0.02f
    return Color(adjusted, adjusted, adjusted, alpha)
}
'''

MARK = "batch429"
errs = []


def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    # 幂等：old 往往是 new 的子串，只看 old 会重复插入，必须用独立标记判断
    if skip_if and skip_if in src:
        print("    %-24s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-24s patched" % label)


def main():
    print("== " + MARK + ": prism color styles")

    if not os.path.exists(STYLE_FILE):
        io.open(STYLE_FILE, "w", encoding="utf-8").write(STYLE_SRC)
        print("    %-24s created" % "PrismStyle.kt")

    edit(
        PREFS,
        """    /** batch427: iOS 视觉总开关。关掉后液态玻璃、UISwitch 尺寸、iOS 弹窗全部回退 Material 3 原版。 */
    val iosDesignEnabled: Boolean = true,
""",
        """    /** batch427: iOS 视觉总开关。关掉后液态玻璃、UISwitch 尺寸、iOS 弹窗全部回退 Material 3 原版。 */
    val iosDesignEnabled: Boolean = true,
    /** batch429: 配色风格（鲜明 / 浸染 / 柔和 / 灰阶），默认鲜明即改造前的观感。 */
    val prismColorStyle: me.rerere.rikkahub.ui.theme.PrismColorStyle =
        me.rerere.rikkahub.ui.theme.PrismColorStyle.VIVID,
""",
        "Settings 字段",
        skip_if="val prismColorStyle:",
    )

    edit(
        THEME,
        """    val colorSchemeConverted = remember(darkTheme, amoledDarkMode, colorScheme) {
        if (darkTheme && amoledDarkMode) {
            colorScheme.copy(
                background = AMOLED_DARK_BACKGROUND,
                surface = AMOLED_DARK_BACKGROUND,
            )
        } else {
            colorScheme
        }
    }""",
        """    // batch429: 先按配色风格重算，AMOLED 纯黑覆盖放在最后，避免被 tint 覆盖掉。
    val colorSchemeConverted = remember(darkTheme, amoledDarkMode, colorScheme, settings.prismColorStyle) {
        val styled = colorScheme.withPrismStyle(settings.prismColorStyle, darkTheme)
        if (darkTheme && amoledDarkMode) {
            styled.copy(
                background = AMOLED_DARK_BACKGROUND,
                surface = AMOLED_DARK_BACKGROUND,
            )
        } else {
            styled
        }
    }""",
        "Theme 套用",
        skip_if="withPrismStyle(settings.prismColorStyle",
    )

    edit(
        SETTING_PAGE,
        """                        },
                    )
                }
            }

            item("phoneControl") { // rhPhone348b: 缩成入口，配置在独立页""",
        """                        },
                    )
                    item(
                        headlineContent = { Text("配色风格") },
                        supportingContent = { Text(settings.prismColorStyle.description()) },
                        trailingContent = {
                            Select(
                                options = me.rerere.rikkahub.ui.theme.PrismColorStyle.entries,
                                selectedOption = settings.prismColorStyle,
                                onOptionSelected = { style ->
                                    vm.updateSettings { it.copy(prismColorStyle = style) }
                                },
                                optionToString = { it.label() },
                                modifier = Modifier.width(120.dp)
                            )
                        },
                    )
                }
            }

            item("phoneControl") { // rhPhone348b: 缩成入口，配置在独立页""",
        "设置页下拉",
        skip_if='Text("配色风格")',
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(0)

    # 对抗性自检
    st = io.open(STYLE_FILE, encoding="utf-8").read()
    for token in ["TINTED", "SOFT", "MONOCHROME", "withPrismStyle", "grayed"]:
        if token not in st:
            print("    FAILED: PrismStyle.kt missing " + token)
            print("    RESULT:FAIL")
            sys.exit(0)
    # onXxx 不允许被改（对比度保护）
    for bad in ["onPrimary =", "onSurface =", "onBackground ="]:
        if bad in st:
            print("    FAILED: PrismStyle.kt must not touch " + bad)
            print("    RESULT:FAIL")
            sys.exit(0)
    th = io.open(THEME, encoding="utf-8").read()
    if "withPrismStyle(settings.prismColorStyle" not in th or "styled.copy(" not in th:
        print("    FAILED: theme styling not wired (AMOLED must wrap styled)")
        print("    RESULT:FAIL")
        sys.exit(0)
    if "prismColorStyle" not in io.open(SETTING_PAGE, encoding="utf-8").read():
        print("    FAILED: settings row missing")
        print("    RESULT:FAIL")
        sys.exit(0)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
