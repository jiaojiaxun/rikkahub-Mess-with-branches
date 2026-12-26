'''batch428: 把最后几处不走开关的 iOS 硬编码收进 LocalIosTheme

【背景】
batch427 加了 LocalIosTheme 并让 Glass / Switch / ConfirmDialog 跟着回退，
但代码里还有 6 处仍在用 `themeId == "ios"` 直接判断，它们不认总开关：
  - ChatMessage.kt 两处：iOS 下气泡底色 alpha 减半
  - Background.kt 一处：iOS 下铺纯白/纯黑壁纸
  - SettingPage.kt 三处：设置页头部玻璃、壁纸、容器色
另外 CardGroup 仍用固定的 IosRadius / IosMetrics（26dp 圆角、44dp 行高、
56dp 分隔线 inset），关掉开关后圆角和行高还是 iOS 的比例。

【做法】
1. IosRadius / IosMetrics 从普通 val 改成 `@Composable get()`，按
   LocalIosTheme 在 iOS 值与 Material 值之间切换。调用点只有 CardGroup
   内部 4 处，都在 Composable 里，改动安全。
2. 上面 6 处 `themeId == "ios"` 全部换成 LocalIosTheme.current。

这样「总开关关掉」= 玻璃、开关、弹窗、圆角、行高、分隔线、壁纸、气泡
底色全部回到 Material 3 原版，不留死角。

【验证锚点】
本批无新增 UI 文案；验证看 batch427 的「iOS 风格界面」是否仍在，
以及本批是否把 6 处硬编码全部替换（源码级 grep）。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")

SHAPE = os.path.join(JAVA, "ui/theme/Shape.kt")
CHAT_MSG = os.path.join(JAVA, "ui/components/message/ChatMessage.kt")
BACKGROUND = os.path.join(JAVA, "ui/pages/chat/Background.kt")
SETTING_PAGE = os.path.join(JAVA, "ui/pages/setting/SettingPage.kt")

IOS = "me.rerere.rikkahub.ui.theme.LocalIosTheme.current"
MARK = "batch428"
errs = []


def edit(path, old, new, label, count=1):
    src = io.open(path, encoding="utf-8").read()
    if new in src and old not in src:
        print("    %-24s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-24s patched" % label)


def main():
    print("== " + MARK + ": remaining iOS hardcodes follow the switch")

    # 1. Shape.kt: 圆角与行高按开关取值
    edit(
        SHAPE,
        """object IosRadius {
    /** 分组列表 / 玻璃卡片 */
    val card = 26.dp

    /** 大卡片、弹出层 */
    val sheet = 28.dp

    /** 聊天气泡 */
    val bubble = 20.dp

    /** 输入框胶囊 */
    val field = 26.dp
}""",
        """object IosRadius {
    // batch428: 改成 @Composable get()，关掉 iOS 视觉时回到 Material 3 的比例。
    /** 分组列表 / 玻璃卡片 */
    val card: Dp @Composable get() = if (LocalIosTheme.current) 26.dp else 12.dp

    /** 大卡片、弹出层 */
    val sheet: Dp @Composable get() = if (LocalIosTheme.current) 28.dp else 16.dp

    /** 聊天气泡 */
    val bubble: Dp @Composable get() = if (LocalIosTheme.current) 20.dp else 12.dp

    /** 输入框胶囊 */
    val field: Dp @Composable get() = if (LocalIosTheme.current) 26.dp else 16.dp
}""",
        "IosRadius",
    )
    edit(
        SHAPE,
        """object IosMetrics {
    val rowMinHeight = 44.dp
    val listHorizontalPadding = 16.dp
    val separatorInset = 16.dp

    /** 行首有图标时，分隔线让到文字起始位置：16 边距 + 24 图标 + 16 间距。 */
    val separatorInsetWithIcon = 56.dp

    /** 无标题分组的顶部留白，与有标题分组的标题上边距对齐。 */
    val untitledGroupTopGap = 16.dp
}""",
        """object IosMetrics {
    // batch428: 同 IosRadius，关掉 iOS 视觉时回到 Material 列表的 56dp 行高与全宽分隔线。
    val rowMinHeight: Dp @Composable get() = if (LocalIosTheme.current) 44.dp else 56.dp
    val listHorizontalPadding: Dp @Composable get() = 16.dp
    val separatorInset: Dp @Composable get() = if (LocalIosTheme.current) 16.dp else 0.dp

    /** 行首有图标时，分隔线让到文字起始位置：16 边距 + 24 图标 + 16 间距。 */
    val separatorInsetWithIcon: Dp @Composable get() = if (LocalIosTheme.current) 56.dp else 0.dp

    /** 无标题分组的顶部留白，与有标题分组的标题上边距对齐。 */
    val untitledGroupTopGap: Dp @Composable get() = if (LocalIosTheme.current) 16.dp else 8.dp
}""",
        "IosMetrics",
    )
    # Shape.kt 需要 Composable 与 Dp
    src = io.open(SHAPE, encoding="utf-8").read()
    if "import androidx.compose.runtime.Composable" not in src:
        src = src.replace(
            "import androidx.compose.foundation.shape.RoundedCornerShape\n",
            "import androidx.compose.foundation.shape.RoundedCornerShape\n"
            "import androidx.compose.runtime.Composable\n",
            1,
        )
    if "import androidx.compose.ui.unit.Dp" not in src:
        src = src.replace(
            "import androidx.compose.ui.unit.dp\n",
            "import androidx.compose.ui.unit.Dp\nimport androidx.compose.ui.unit.dp\n",
            1,
        )
    io.open(SHAPE, "w", encoding="utf-8").write(src)
    print("    %-24s imports ensured" % "Shape.kt")

    # 2. ChatMessage.kt: 两处气泡底色 alpha
    edit(
        CHAT_MSG,
        'alpha = settings.displaySetting.bubbleOpacity * if (settings.themeId == "ios") 0.5f else 1f,',
        'alpha = settings.displaySetting.bubbleOpacity * if (%s) 0.5f else 1f,' % IOS,
        "ChatMessage alpha",
        count=2,
    )

    # 3. Background.kt: iOS 壁纸
    edit(
        BACKGROUND,
        '    } else if (setting.themeId == "ios") {',
        '    } else if (%s) {' % IOS,
        "Background 壁纸",
    )

    # 4. SettingPage.kt: 头部玻璃 / 壁纸 / 容器色
    edit(
        SETTING_PAGE,
        '                colors = if (settings.themeId == "ios") {',
        '                colors = if (%s) {' % IOS,
        "SettingPage colors",
    )
    edit(
        SETTING_PAGE,
        '                if (settings.themeId == "ios") Modifier.liquidGlassWallpaper() else Modifier',
        '                if (%s) Modifier.liquidGlassWallpaper() else Modifier' % IOS,
        "SettingPage 壁纸",
    )
    edit(
        SETTING_PAGE,
        '        containerColor = if (settings.themeId == "ios") {',
        '        containerColor = if (%s) {' % IOS,
        "SettingPage containerColor",
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(0)

    # 对抗性自检：不允许再有不走开关的 themeId == "ios"（注释里的除外）
    leftovers = []
    for dirpath, _dirnames, filenames in os.walk(JAVA):
        for name in filenames:
            if not name.endswith(".kt"):
                continue
            p = os.path.join(dirpath, name)
            for i, line in enumerate(io.open(p, encoding="utf-8"), 1):
                if 'themeId == "ios"' not in line:
                    continue
                stripped = line.strip()
                if stripped.startswith("//") or stripped.startswith("*"):
                    continue
                # Theme.kt 里算 isIosDesign 是源头，允许
                if name == "Theme.kt":
                    continue
                leftovers.append("%s:%d %s" % (name, i, stripped))
    if leftovers:
        print("    FAILED: 仍有硬编码:")
        for x in leftovers:
            print("      - " + x)
        print("    RESULT:FAIL")
        sys.exit(0)

    # 圆角/行高必须是 @Composable get()
    sh = io.open(SHAPE, encoding="utf-8").read()
    if sh.count("@Composable get()") < 9:
        print("    FAILED: composable getters = %d (want >= 9)" % sh.count("@Composable get()"))
        print("    RESULT:FAIL")
        sys.exit(0)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
