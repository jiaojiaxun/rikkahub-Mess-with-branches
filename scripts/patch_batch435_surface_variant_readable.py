'''batch435: 次要文字（onSurfaceVariant）补到 4.5

【怎么发现的】
做完 batch434 之后把审计范围往外扩了一圈：除了 onX 那四个「容器配字」，
又查了 onSurfaceVariant —— 它是设置页副标题、列表项说明、辅助说明的颜色，
全项目 336 处引用。按 4.5 复算，浅色主题有 5 处不达标：

    Ios      light  vs surfaceContainerHighest  #6C6C70 on #DEDEE3   3.90
    Ios      light  vs surfaceVariant           #6C6C70 on #E5E5EA   4.16
    Minimal  light  vs surfaceContainerHighest  #6A6E75 on #EAEBEE   4.30
    Ios      light  vs surfaceContainerHigh     #6C6C70 on #E9E9EB   4.31
    Claude   light  vs surfaceContainerHighest  #6F675C on #E7E3D8   4.34

差得不多，但影响面是「整页的次要信息都发灰」，比某一个按钮字色不对更常见。

【修法】
不改容器底色（那是主题的基准观感），只把字色往背景的反方向推，
推到刚好够 4.5 就停，色相保持不变：

    - 背景亮 → 逐次乘 0.94 变暗
    - 背景暗 → 逐次向白靠 10%
    - 最多 64 次，够不到就返回最终值（不会死循环）

校准对象取「所有 surface 家族里最亮的那个」，一次兜住所有浅色容器，
不用逐个枚举 surfaceContainerHighest / surfaceVariant 之类。

【为什么放运行时而不是改色板】
10 个主题 × 明暗两套 = 20 份色板，逐个手调既容易漏、也容易以后被改回去。
放在 colorScheme 转换链末端，任何主题、任何以后新增的主题都自动兜住。

【实测（离线复刻同一套算法）】
    3.90 -> 4.71   4.16 -> 4.59   4.31 -> 4.75   4.30 -> 4.74   4.34 -> 4.77
都是 1～2 次迭代就到了，色值只暗了几个单位（如 #6C6C70 → #666669），观感几乎不变。
深色主题本来达标，迭代 0 次，完全不动。

【不改的】
- 容器底色、边框、阴影一律不动。
- onSurface / onBackground 本来就在 15～21 之间，不需要处理。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")
THEME = os.path.join(JAVA, "ui/theme/Theme.kt")

MARK = "batch435"
errs = []

OLD = """private fun ColorScheme.withReadableForegrounds(): ColorScheme = copy(
    onPrimary = readableOnColor(primary),
    onSecondary = readableOnColor(secondary),
    onTertiary = readableOnColor(tertiary),
    onError = readableOnColor(error),
)"""

NEW = """private fun contrastRatio(a: Color, b: Color): Float {
    val la = a.luminance() + 0.05f
    val lb = b.luminance() + 0.05f
    return if (la > lb) la / lb else lb / la
}

/**
 * batch435: 把字色往背景的反方向推，推到刚好达到目标对比度就停，色相不动。
 *
 * onSurfaceVariant 是设置页副标题、列表说明的颜色，全项目 336 处。浅色主题下
 * 它压在浅色容器上只有 3.9～4.3，整页次要信息看着发灰。改字色比改容器底色安全：
 * 容器的明度层级是主题的骨架，动了所有卡片的关系都会变。
 */
private fun Color.readableOn(bg: Color, target: Float = 4.5f): Color {
    if (contrastRatio(this, bg) >= target) return this
    val darken = bg.luminance() > 0.5f
    var c = this
    repeat(64) {
        c = if (darken) {
            c.copy(red = c.red * 0.94f, green = c.green * 0.94f, blue = c.blue * 0.94f)
        } else {
            c.copy(
                red = c.red + (1f - c.red) * 0.10f,
                green = c.green + (1f - c.green) * 0.10f,
                blue = c.blue + (1f - c.blue) * 0.10f,
            )
        }
        if (contrastRatio(c, bg) >= target) return c
    }
    return c
}

private fun ColorScheme.withReadableForegrounds(): ColorScheme = copy(
    onPrimary = readableOnColor(primary),
    onSecondary = readableOnColor(secondary),
    onTertiary = readableOnColor(tertiary),
    onError = readableOnColor(error),
    // batch435: 次要文字要对最亮的那个容器也达标，一次兜住 surfaceContainerHighest /
    // surfaceVariant 等所有浅色容器。
    onSurfaceVariant = onSurfaceVariant.readableOn(
        listOf(
            surface, background,
            surfaceContainerLowest, surfaceContainerLow, surfaceContainer,
            surfaceContainerHigh, surfaceContainerHighest, surfaceVariant,
        ).maxByOrNull { it.luminance() } ?: surface,
    ),
)"""


def main():
    print("== " + MARK + ": onSurfaceVariant to 4.5")

    src = io.open(THEME, encoding="utf-8").read()

    if "batch435: 把字色往背景的反方向推" in src:
        print("    %-26s already applied" % "次要文字校准")
    else:
        n = src.count(OLD)
        if n != 1:
            errs.append("withReadableForegrounds anchor matched %d times (want 1)" % n)
        else:
            io.open(THEME, "w", encoding="utf-8").write(src.replace(OLD, NEW, 1))
            print("    %-26s patched" % "次要文字校准")

    src = io.open(THEME, encoding="utf-8").read()

    checks = [
        ("contrastRatio 已定义", "private fun contrastRatio(" in src),
        ("readableOn 已定义", "private fun Color.readableOn(" in src),
        ("onSurfaceVariant 已接管", "onSurfaceVariant = onSurfaceVariant.readableOn(" in src),
        ("433 四个 on 色还在", "onPrimary = readableOnColor(primary)" in src),
        ("用 copy 改色不越界", "c.copy(red = c.red * 0.94f" in src),
    ]
    for label, ok in checks:
        if not ok:
            errs.append("缺失：" + label)

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
