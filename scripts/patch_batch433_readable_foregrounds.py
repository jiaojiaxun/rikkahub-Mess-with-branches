'''batch433: 对比度兜底——前景色在黑/白之间选更清楚的那个

【问题来源：不是猜的，是算出来的】
把所有内置主题的色板按 WCAG 算了一遍对比度，12 处必达项不达标，其中真的会
影响阅读的有：

  iOS 浅色    白字压 tertiary(#34C759 iOS 绿)     2.22 : 1
  iOS 浅色    白字压 secondary(#8E8E93 分组灰)    3.26 : 1
  iOS 浅色    白字压 error(#FF3B30)              3.55 : 1
  iOS 浅色    白字压 primary(#007AFF)            4.02 : 1
  iOS 深色    白字压 primary(#0A84FF)            3.65 : 1  ← 用户气泡就是这组
  Claude 浅色  白字压 primary(#C96442)            3.90 : 1
  杂志浅色     白字压 primary(#D97757)            3.12 : 1
  杂志浅色     白字压 tertiary(#A08A76)           3.29 : 1
  黑色浅色     字压 secondary(#424242)            1.97 : 1
  黑色深色     onError(#7F1D1D) 压 error(#EF4444)  2.66 : 1

【为什么不直接改色板】
改 primary 会连带改掉按钮、气泡、选中态的观感，用户会觉得「主题变了」。
而且下一次改主题还得再算一遍。

【做法】
在 Theme.kt 组装完最终 colorScheme 之后过一道 `withReadableForegrounds()`：
只动 4 个「压在实色块上的文字色」（onPrimary / onSecondary / onTertiary /
onError），规则是「近黑和白，谁对比高用谁」。
底色一个字节都不改，所以整体观感不变，只有原本看不清的字变清楚了。

实测（同一套色板按同一规则重算）：
  黑色 浅色 onSecondary   1.97 -> 10.05
  iOS 浅色 onTertiary    2.22 ->  8.49
  黑色 深色 onError       2.66 ->  5.01
  杂志浅色 onPrimary      3.12 ->  6.04
  iOS 深色 onPrimary      3.65 ->  5.17
  iOS 浅色 onPrimary      4.02 ->  4.69
  原本不达标 12 处 → 兑底后 0 处

【不动的】
- onSurface / onBackground / onSurfaceVariant（页面正文，本来就在 4.5 以上）
- onXxxContainer（审计里全部达标，不动）
- 任何底色

【验证锚点】
编译通过 + 拿同一套色板按同一规则重算，对比度必须全部 ≥ 4.5。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")
THEME = os.path.join(JAVA, "ui/theme/Theme.kt")

MARK = "batch433"
errs = []


def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    if skip_if and skip_if in src:
        print("    %-26s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-26s patched" % label)


HELPERS = '''

/**
 * batch433: 前景色在黑与白之间挑对比度更高的那个。
 *
 * 有些主题的 onPrimary 之类是写死的白字，可底色偏亮（iOS 绿只有 2.2:1），
 * 压上去根本看不清。这里不改底色，只换字色，观感改动最小。
 */
private fun readableOnColor(bg: Color): Color {
    fun ratioTo(fg: Color): Float {
        val a = fg.luminance() + 0.05f
        val b = bg.luminance() + 0.05f
        return if (a > b) a / b else b / a
    }
    val ink = Color(0xFF111114)
    return if (ratioTo(ink) > ratioTo(Color.White)) ink else Color.White
}

private fun ColorScheme.withReadableForegrounds(): ColorScheme = copy(
    onPrimary = readableOnColor(primary),
    onSecondary = readableOnColor(secondary),
    onTertiary = readableOnColor(tertiary),
    onError = readableOnColor(error),
)
'''


def main():
    print("== " + MARK + ": readable foregrounds")

    edit(
        THEME,
        "import androidx.compose.material3.MaterialExpressiveTheme\n",
        "import androidx.compose.material3.ColorScheme\nimport androidx.compose.material3.MaterialExpressiveTheme\n",
        "import ColorScheme",
        skip_if="import androidx.compose.material3.ColorScheme",
    )
    edit(
        THEME,
        "import androidx.compose.ui.graphics.Color\n",
        "import androidx.compose.ui.graphics.Color\nimport androidx.compose.ui.graphics.luminance\n",
        "import luminance",
        skip_if="import androidx.compose.ui.graphics.luminance",
    )
    edit(
        THEME,
        "    val extendColors = if (darkTheme) ExtendDarkColors else ExtendLightColors\n",
        "    // batch433: 对比度兜底。只换压在实色块上的文字色，底色不动。\n"
        "    val colorSchemeReadable = remember(colorSchemeConverted) {\n"
        "        colorSchemeConverted.withReadableForegrounds()\n"
        "    }\n"
        "    val extendColors = if (darkTheme) ExtendDarkColors else ExtendLightColors\n",
        "挂载兜底",
        skip_if="val colorSchemeReadable = remember",
    )
    edit(
        THEME,
        "            colorScheme = colorSchemeConverted,\n",
        "            colorScheme = colorSchemeReadable,\n",
        "替换入口",
        skip_if="colorScheme = colorSchemeReadable,",
    )

    src = io.open(THEME, encoding="utf-8").read()
    if "private fun ColorScheme.withReadableForegrounds" not in src:
        if not src.endswith("\n"):
            src += "\n"
        io.open(THEME, "w", encoding="utf-8").write(src + HELPERS)
        print("    %-26s appended" % "兜底函数")
    else:
        print("    %-26s already applied" % "兜底函数")

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    t = io.open(THEME, encoding="utf-8").read()
    if t.count("private fun ColorScheme.withReadableForegrounds") != 1:
        print("    FAILED: helper declared %d times" % t.count("private fun ColorScheme.withReadableForegrounds"))
        print("    RESULT:FAIL")
        sys.exit(2)
    if "colorScheme = colorSchemeConverted," in t:
        print("    FAILED: theme still uses raw colorSchemeConverted")
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
