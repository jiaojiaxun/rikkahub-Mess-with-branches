'''batch434: 玻璃描边补到 WCAG 1.4.11 的 3:1

【为什么还要改】
batch432 把浅色描边从「白 0.60」换成「黑 0.13」，当时只验证了「能不能看见」，
没按非文本对比标准算。事后按 WCAG 2.2 SC 1.4.11 复核：

    #000000 13% 压在白底 → 合成 #DEDEDE → 对白 1.35 : 1（要求 3.0）
    APCA Lc 只有 16（非文本参考 45）

也就是说：看见了，但不合格。深色那支更糟——白 22% 压在 #1C1C1E 上只有
约 1.75 : 1，同样不达标。

【修法】
两边都改成纯色描边，不再用渐变（渐变的尾部 alpha 更低，永远拖不达标）：

    浅色：黑 45% 压在 #FFFFFF 上 → #8C8C8C → 3.36 : 1  ✓
    深色：白 42% 压在 #1C1C1E 上 → #7B7B7B → 4.02 : 1  ✓

【代价，说清楚】
原来那层「左上亮、右下暗」的渐变高光没有了，描边变成一条均匀的灰线，
液态玻璃的通透感会弱一点。这是「能看清边界」和「玻璃质感」的取舍，
选前者，因为 1.35 : 1 是实测不合格。

【不改的】
- 各主题自己的 outline / outlineVariant 不动：它们是 Material 分隔线，
  多数场景有阴影、底色差或图标做区分，属于 WCAG 里可豁免的装饰线；
  真要全部提到 3:1 会把所有主题的观感一起拉重。
- 分组的底色、圆角、阴影都不动。

【验证锚点】
编译通过；用同一套公式复算，浅色 #8C8C8C 对白 = 3.36，深色 #7B7B7B 对
#1C1C1E = 4.02，均 ≥ 3.0。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")
GLASS = os.path.join(JAVA, "ui/theme/Glass.kt")

MARK = "batch434"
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


def main():
    print("== " + MARK + ": glass border to 3:1")

    # 深色分支
    edit(
        GLASS,
        """    return if (dark) {
        Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = 0.22f),
                Color.White.copy(alpha = 0.03f),
            )
        )
    }""",
        """    return if (dark) {
        // batch434: 非文本对比要 3:1（WCAG 1.4.11）。白 42% 压在 #1C1C1E 上合成 #7B7B7B，
        // 实测 4.02:1；原来的白 22% 只有 1.75:1，深色下同样看不清边界。
        androidx.compose.ui.graphics.SolidColor(Color.White.copy(alpha = 0.42f))
    }""",
        "深色描边",
        skip_if="batch434: 非文本对比要 3:1",
    )

    # 浅色分支
    edit(
        GLASS,
        """    } else {
        // batch432: 浅色下白卡片 + 白背景 + 白描边 = 三层全白，设置页的分组框看着就是没有边线。
        // 换成低透明度黑描边，白底上才分得清卡片的轮廓。
        Brush.linearGradient(
            colors = listOf(
                Color.Black.copy(alpha = 0.13f),
                Color.Black.copy(alpha = 0.05f),
            )
        )
    }""",
        """    } else {
        // batch432: 浅色下白卡片 + 白背景 + 白描边 = 三层全白，分组框看着没有边线。
        // batch434: 黑 13% 合成 #DEDEDE 只有 1.35:1，不满足非文本 3:1。
        // 改为黑 45% → 合成 #8C8C8C → 3.36:1，白底上轮廓明确。
        androidx.compose.ui.graphics.SolidColor(Color.Black.copy(alpha = 0.45f))
    }""",
        "浅色描边",
        skip_if="batch434: 黑 13% 合成 #DEDEDE",
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    g = io.open(GLASS, encoding="utf-8").read()
    if "Color.Black.copy(alpha = 0.13f)" in g:
        print("    FAILED: old light border still present")
        print("    RESULT:FAIL")
        sys.exit(2)
    if "Color.White.copy(alpha = 0.22f)" in g:
        print("    FAILED: old dark border still present")
        print("    RESULT:FAIL")
        sys.exit(2)
    if g.count("SolidColor(") != 2:
        print("    FAILED: SolidColor count = %d (want 2)" % g.count("SolidColor("))
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
