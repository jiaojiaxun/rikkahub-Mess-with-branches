'''batch427: iOS 视觉总开关 + 全部回退到 Material 3

【问题】
这个 fork 的 iOS 风格是「无条件」生效的：
  - Glass.kt 把卡片、抽屉、输入框全换成液态玻璃
  - Switch.kt 直接改成 UISwitch 的 51×31 尺寸和 systemGreen
  - ConfirmDialog.kt 直接重画成 iOS Alert
  - Theme.kt 里虽然已有 isIosDesign = (themeId == "ios")，但它只控制
    配色 / shapes / motionScheme，管不到上面这些组件

结果：一旦这套改造进来，用户就没有退路 —— 选别的主题，玻璃、开关、
弹窗还是 iOS 的样子，这就是「回退不了」。

【做法】
1. 新增 LocalIosTheme（CompositionLocal），值是
   `themeId == "ios" && settings.iosDesignEnabled`
2. Settings 增加 iosDesignEnabled（默认 true，保持现有观感不变）
3. 设置首页新增「界面风格 / iOS 风格界面」开关，关掉即整体回退
4. 各 iOS 改造点读 LocalIosTheme 分叉：
   - liquidGlass        → 退回实色 surface + outlineVariant 描边
   - liquidGlassWallpaper → 退回 colorScheme.background（不再是纯白/纯黑）
   - Switch             → 退回 36/44/52 的 Material 尺寸与强调色
   - ConfirmDialog      → 退回 Material 3 AlertDialog

【为什么改这几处就够】
Components 里的 iOS 感集中在三个中枢：Glass.kt 的材质函数、Shape.kt 的
IosShapes（Theme.kt 已按 isIosDesign 切换）、Switch 的尺寸常量。
ChatDrawer / ChatInput / ConversationList / CardGroup 的玻璃全部调用
liquidGlass()，所以它们会跟着一起回退，不需要逐个改。

【验证锚点】
dex 里应能搜到「iOS 风格界面」和「已回退到 Material 3 原版」。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")

IOS_DESIGN_FILE = os.path.join(JAVA, "ui/theme/IosDesign.kt")
IOS_DESIGN_SRC = '''package me.rerere.rikkahub.ui.theme

import androidx.compose.runtime.compositionLocalOf

/**
 * iOS 视觉总开关（batch427）。
 *
 * 由 RikkahubTheme 提供，值为 `themeId == "ios" && settings.iosDesignEnabled`。
 * 组件读它决定走 iOS 26 那套（液态玻璃 / UISwitch / iOS Alert / 圆角分组），
 * 还是回退成 Material 3 原版。关闭后所有 iOS 材质与控件尺寸一起失效，
 * 不需要每个页面单独判断。
 */
val LocalIosTheme = compositionLocalOf { false }
'''

PREFS = os.path.join(JAVA, "data/datastore/PreferencesStore.kt")
THEME = os.path.join(JAVA, "ui/theme/Theme.kt")
GLASS = os.path.join(JAVA, "ui/theme/Glass.kt")
SWITCH = os.path.join(JAVA, "ui/components/ui/Switch.kt")
DIALOG = os.path.join(JAVA, "ui/components/ui/ConfirmDialog.kt")
SETTING_PAGE = os.path.join(JAVA, "ui/pages/setting/SettingPage.kt")

MARK = "batch427"
errs = []


def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    # batch431: old 往往是 new 的子串（new = 新增内容 + old），只看 old 会让
    # 「已应用」检测失效，第二次重放就会重复插入。必须用独立标记判断。
    if skip_if and skip_if in src:
        print("    %-22s already applied" % label)
        return
    if new in src and old not in src:
        print("    %-22s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-22s patched" % label)


def main():
    print("== " + MARK + ": iOS design master switch")

    # 1. LocalIosTheme
    if not os.path.exists(IOS_DESIGN_FILE):
        io.open(IOS_DESIGN_FILE, "w", encoding="utf-8").write(IOS_DESIGN_SRC)
        print("    %-22s created" % "IosDesign.kt")

    # 2. Settings 字段
    edit(
        PREFS,
        """data class Settings(
    @Transient
    val init: Boolean = false,
    val dynamicColor: Boolean = true,
""",
        """data class Settings(
    @Transient
    val init: Boolean = false,
    val dynamicColor: Boolean = true,
    /** batch427: iOS 视觉总开关。关掉后液态玻璃、UISwitch 尺寸、iOS 弹窗全部回退 Material 3 原版。 */
    val iosDesignEnabled: Boolean = true,
""",
        "Settings 字段",
        skip_if="val iosDesignEnabled",
    )

    # 3. Theme.kt: 生效条件 + 下发 CompositionLocal
    edit(
        THEME,
        '    val isIosDesign = settings.themeId == "ios"\n',
        '    // batch427: 主题选了 ios 还要总开关没关，才算启用 iOS 视觉。\n'
        '    val isIosDesign = settings.themeId == "ios" && settings.iosDesignEnabled\n',
        "Theme isIosDesign",
    )
    edit(
        THEME,
        """    CompositionLocalProvider(
        LocalDarkMode provides darkTheme,
        LocalExtendColors provides extendColors,
        LocalOverscrollFactory provides null
    ) {""",
        """    CompositionLocalProvider(
        LocalDarkMode provides darkTheme,
        LocalExtendColors provides extendColors,
        LocalIosTheme provides isIosDesign,
        LocalOverscrollFactory provides null
    ) {""",
        "Theme provider",
    )

    # 4. Glass.kt: 材质回退
    edit(
        GLASS,
        """): Modifier {
    var modifier = this.shadow(""",
        """): Modifier {
    // batch427: 关掉 iOS 视觉时退回 Material 3 实色卡片——不模糊、不铺半透明底、不描高光边。
    if (!LocalIosTheme.current) {
        return this
            .clip(shape)
            .background(MaterialTheme.colorScheme.surface)
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, shape)
    }
    var modifier = this.shadow(""",
        "liquidGlass",
    )
    edit(
        GLASS,
        """fun Modifier.liquidGlassWallpaper(): Modifier {
    val dark = LocalDarkMode.current""",
        """fun Modifier.liquidGlassWallpaper(): Modifier {
    // batch427: 关掉 iOS 视觉时，背景回到主题背景色，不再是 iOS 的纯白/纯黑。
    if (!LocalIosTheme.current) {
        return this.background(MaterialTheme.colorScheme.background)
    }
    val dark = LocalDarkMode.current""",
        "liquidGlassWallpaper",
    )

    # 5. Switch.kt: 尺寸与配色回退
    edit(
        SWITCH,
        """    // HIG：开启态是 systemGreen（34C759），不是强调蓝
    trackColor: Color = MaterialTheme.colorScheme.tertiary,
    trackColorUnchecked: Color = MaterialTheme.colorScheme.surfaceVariant,
    thumbColor: Color = Color.White,
    thumbColorUnchecked: Color = Color.White
) {
    val dimensions = when (size) {
        SwitchSize.Small -> SwitchDimensions(
            trackWidth = 40.dp,
            trackHeight = 24.dp,
            thumbSize = 20.dp,
            thumbPadding = 2.dp
        )

        // iOS UISwitch 的标准尺寸：51 × 31，滑块 27
        SwitchSize.Medium -> SwitchDimensions(
            trackWidth = 51.dp,
            trackHeight = 31.dp,
            thumbSize = 27.dp,
            thumbPadding = 2.dp
        )

        SwitchSize.Large -> SwitchDimensions(
            trackWidth = 58.dp,
            trackHeight = 36.dp,
            thumbSize = 31.dp,
            thumbPadding = 2.dp
        )
    }""",
        """    // HIG：开启态是 systemGreen（34C759），不是强调蓝；关掉 iOS 视觉时回强调色。
    trackColor: Color = if (LocalIosTheme.current) {
        MaterialTheme.colorScheme.tertiary
    } else {
        MaterialTheme.colorScheme.primary
    },
    trackColorUnchecked: Color = MaterialTheme.colorScheme.surfaceVariant,
    thumbColor: Color = if (LocalIosTheme.current) Color.White else MaterialTheme.colorScheme.onPrimary,
    thumbColorUnchecked: Color = if (LocalIosTheme.current) Color.White else MaterialTheme.colorScheme.outline
) {
    val ios = LocalIosTheme.current
    // batch427: iOS 用 HIG 的 51 × 31（滑块 27），关掉后退回 Material 3 的 44 × 24。
    val dimensions = when (size) {
        SwitchSize.Small -> if (ios) {
            SwitchDimensions(40.dp, 24.dp, 20.dp, 2.dp)
        } else {
            SwitchDimensions(36.dp, 20.dp, 16.dp, 2.dp)
        }

        SwitchSize.Medium -> if (ios) {
            SwitchDimensions(51.dp, 31.dp, 27.dp, 2.dp)
        } else {
            SwitchDimensions(44.dp, 24.dp, 20.dp, 2.dp)
        }

        SwitchSize.Large -> if (ios) {
            SwitchDimensions(58.dp, 36.dp, 31.dp, 2.dp)
        } else {
            SwitchDimensions(52.dp, 28.dp, 24.dp, 2.dp)
        }
    }""",
        "Switch 尺寸",
    )
    edit(
        SWITCH,
        "import androidx.compose.ui.unit.dp\n",
        "import androidx.compose.ui.unit.dp\nimport me.rerere.rikkahub.ui.theme.LocalIosTheme\n",
        "Switch import",
        skip_if="import me.rerere.rikkahub.ui.theme.LocalIosTheme",
    )

    # 6. ConfirmDialog：非 iOS 走 Material AlertDialog
    edit(
        DIALOG,
        """    if (!show) {
        return
    }

    Dialog(onDismissRequest = onDismiss) {""",
        """    if (!show) {
        return
    }

    // batch427: 关掉 iOS 视觉时用 Material 3 的标准 AlertDialog，而不是自绘的 iOS Alert。
    if (!me.rerere.rikkahub.ui.theme.LocalIosTheme.current) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = onDismiss,
            title = { Text(title) },
            text = { text() },
            confirmButton = {
                TextButton(onClick = onConfirm) { Text(confirmText) }
            },
            dismissButton = {
                TextButton(onClick = onDismiss) { Text(dismissText) }
            },
        )
        return
    }

    Dialog(onDismissRequest = onDismiss) {""",
        "ConfirmDialog",
    )

    # 7. 设置页开关
    edit(
        SETTING_PAGE,
        """            item("phoneControl") { // rhPhone348b: 缩成入口，配置在独立页""",
        """            item("iosDesign") { // batch427: iOS 视觉总开关
                CardGroup(
                    title = { Text("界面风格") },
                ) {
                    item(
                        headlineContent = { Text("iOS 风格界面") },
                        supportingContent = {
                            Text(
                                if (settings.iosDesignEnabled) {
                                    "液态玻璃、圆角分组、iOS 开关与弹窗"
                                } else {
                                    "已回退到 Material 3 原版"
                                }
                            )
                        },
                        trailingContent = {
                            androidx.compose.material3.Switch(
                                checked = settings.iosDesignEnabled,
                                onCheckedChange = { enabled ->
                                    vm.updateSettings { it.copy(iosDesignEnabled = enabled) }
                                },
                            )
                        },
                    )
                }
            }

            item("phoneControl") { // rhPhone348b: 缩成入口，配置在独立页""",
        "设置页开关",
        skip_if='Text("iOS 风格界面")',
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(0)

    # 汇总断言
    s = io.open(SETTING_PAGE, encoding="utf-8").read()
    if "iOS 风格界面" not in s:
        print("    FAILED: settings row missing")
        print("    RESULT:FAIL")
        sys.exit(0)
    g = io.open(GLASS, encoding="utf-8").read()
    if g.count("LocalIosTheme.current") != 2:
        print("    FAILED: glass branches = %d (want 2)" % g.count("LocalIosTheme.current"))
        print("    RESULT:FAIL")
        sys.exit(0)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
