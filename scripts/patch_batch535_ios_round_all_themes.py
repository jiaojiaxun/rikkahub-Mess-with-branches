#!/usr/bin/env python3
# rh535: 设置页"包围的那一圈"圆角跟主题走，换成非 iOS 主题就变方了。
#   1) 分组卡（CardGroup）的圆角不再看"iOS 视觉"开关，任何主题都按 iOS 的 26dp。
#   2) 主题的形状 token 也不再看主题：除 Claude（本来就是 24/28 大圆角）外，
#      所有卡片 / 弹窗 / 分组框统一用 iOS 那套（18/22/26）。
#   3) 打一条日志当校验点，出包时能证明这套圆角真的编进去了。
# 只改"长相"，不动数据、不动接口、不改任何序列化字段。
import io
import os
import sys

KT = "app/src/main/java/me/rerere/rikkahub"
SHAPE = KT + "/ui/theme/Shape.kt"
THEME = KT + "/ui/theme/Theme.kt"
VERIFY = "scripts/verify_apk_markers.py"

TQ = chr(34)
NL = chr(10)


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def one(text, anchor, where):
    n = text.count(anchor)
    if n != 1:
        print("rh535: anchor not unique (" + str(n) + ") at " + where)
        sys.exit(2)


def main():
    if not os.path.isdir(KT):
        print("rh535: app source tree not found")
        sys.exit(2)

    shape = read(SHAPE)
    if "rh535" in shape:
        print("rh535: shape already patched")
    else:
        old = "    val card: Dp @Composable get() = if (LocalIosTheme.current) 26.dp else 12.dp"
        one(shape, old, "IosRadius.card")
        new = ("    // rh535: 不再跟 iOS 视觉开关走 —— 设置页那圈分组框在任何主题下都按 iOS 圆润值。"
               + NL
               + "    val card: Dp @Composable get() = 26.dp")
        shape = shape.replace(old, new, 1)
        write(SHAPE, shape)
        print("rh535: IosRadius.card fixed at 26dp")

    theme = read(THEME)
    if "rh535" in theme:
        print("rh535: theme already patched")
    else:
        if "import android.util.Log" not in theme:
            a0 = "import android.os.Build"
            one(theme, a0, "Build import")
            theme = theme.replace(a0, a0 + NL + "import android.util.Log", 1)

        a1 = NL.join([
            "            shapes = when {",
            "                isIosDesign -> IosShapes",
            "                isClaudeDesign -> ClaudeShapes",
            "                else -> Shapes()",
            "            },",
        ])
        n1 = NL.join([
            "            // rh535: 圆角不跟主题走 —— 任何主题的卡片、分组框统一按 iOS 的圆润值；",
            "            //   Claude 那套本来就是 24/28 的大圆角，单独保留。",
            "            shapes = if (isClaudeDesign) ClaudeShapes else IosShapes,",
        ])
        one(theme, a1, "shapes block")
        theme = theme.replace(a1, n1, 1)

        a2 = "    val extendColors = if (darkTheme) ExtendDarkColors else ExtendLightColors"
        one(theme, a2, "extendColors line")
        n2 = NL.join([
            a2,
            "",
            "    // rh535: 出包校验点 —— 这行日志在，说明" + TQ + "所有主题 iOS 圆角" + TQ + "这版真的编进包里了。",
            "    remember(isIosDesign, isClaudeDesign) {",
            "        Log.i(" + TQ + "rhTheme" + TQ + ", " + TQ + "分组与卡片圆角：iOS 圆润值已套用到所有主题" + TQ + ")",
            "        Unit",
            "    }",
        ])
        theme = theme.replace(a2, n2, 1)
        write(THEME, theme)
        print("rh535: theme shapes -> iOS rounding for every theme")

    verify_text = read(VERIFY)
    if "ios round all themes" in verify_text:
        print("rh535: markers already extended")
    else:
        anchor = "    ('compaction card shows summary', '原始消息依然留在本地记录里'),"
        one(verify_text, anchor, "verify table")
        verify_text = verify_text.replace(
            anchor,
            anchor + NL + "    ('ios round all themes', '已套用到所有主题'),",
            1,
        )
        write(VERIFY, verify_text)
        print("rh535: marker table extended to 67")


if __name__ == "__main__":
    main()
