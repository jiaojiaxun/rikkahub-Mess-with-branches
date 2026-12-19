'''batch432: 用户气泡文字看不清 + 浅色下分组框没有边线

【1. 用户气泡：「白字浅底」】
ChatMessage 里用户气泡是这样画的：

    color        = primary.copy(alpha = bubbleOpacity)
    contentColor = onPrimary              // 也就是白色

只要 bubbleOpacity 不是 1.0，底色就被聊天背景冲淡（浅色主题下白底 +
半透明蓝 = 很浅的蓝），而文字仍然是纯白 —— 对比度塌掉，就是「看不到
自己发的字是什么颜色」。

修法：不再死用 onPrimary，而是把「实际会显示出来的那个底色」算出来
（primary 叠在 surface 上），按它的亮度选前景：
  亮度 > 0.5 → 近黑 0xFF15151A
  否则       → 白
透明度和主题怎么调都不会再出现白字浅底。

【2. 浅色主题下分组框看不出边线】
Glass.kt 的 glassBorderBrush() 两个分支都用白色渐变（深色 0.22→0.03，
浅色 0.60→0.08）。深色主题没问题，但浅色主题下：
  玻璃底色 glassTint(light) = 白 0.55
  聊天/设置背景  = 白/米白
  描边           = 白 0.60
三层都是白，设置页那些卡片自然「一片白、看不出框」。

修法：浅色分支改成低透明度黑渐变（0.13→0.05），白底上能看出轮廓，
同时保留一点点渐变感，不做成生硬的纯色线。

【不动的地方】
- 深色主题的玻璃边框保持原样（白高光在暗底上是正确的）
- 助手气泡的底色与文字不动（它用的是 surfaceContainerHigh + onSurface，
  本来就正常）
- 非 iOS 主题的卡片走 outlineVariant 描边，也不受影响

【验证锚点】
编译通过即可；改的都是颜色表达式，dex 里没有字符串可搜，靠补丁自身的
anchor 匹配 + 计数自检保证应用成功。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")

CHAT_MESSAGE = os.path.join(JAVA, "ui/components/message/ChatMessage.kt")
GLASS = os.path.join(JAVA, "ui/theme/Glass.kt")

MARK = "batch432"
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
    print("== " + MARK + ": readable bubble text + visible card outline")

    # 1. 需要的两个 graphics 扩展
    edit(
        CHAT_MESSAGE,
        "import androidx.compose.ui.graphics.Color\n",
        "import androidx.compose.ui.graphics.Color\n"
        "import androidx.compose.ui.graphics.compositeOver\n"
        "import androidx.compose.ui.graphics.luminance\n",
        "ChatMessage imports",
        skip_if="import androidx.compose.ui.graphics.compositeOver",
    )

    # 2. 用户气泡前景色按真实底色亮度决定
    edit(
        CHAT_MESSAGE,
        """                                    color = MaterialTheme.colorScheme.primary.copy(alpha = settings.displaySetting.bubbleOpacity),
                                    contentColor = MaterialTheme.colorScheme.onPrimary,""",
        """                                    color = MaterialTheme.colorScheme.primary.copy(alpha = settings.displaySetting.bubbleOpacity),
                                    // batch432: 气泡调了透明度后，底色会被聊天背景冲淡，硬用 onPrimary 就成了「白字浅底」。
                                    // 这里按合成后的真实底色亮度挑前景：浅底给近黑，深底才给白。
                                    contentColor = run {
                                        val solid = MaterialTheme.colorScheme.primary
                                            .copy(alpha = settings.displaySetting.bubbleOpacity)
                                            .compositeOver(MaterialTheme.colorScheme.surface)
                                        if (solid.luminance() > 0.5f) Color(0xFF15151A) else Color.White
                                    },""",
        "用户气泡文字色",
        skip_if="batch432: 气泡调了透明度后",
    )

    # 3. 浅色主题的玻璃描边改成黑，白底上才看得见框
    edit(
        GLASS,
        """    } else {
        Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = 0.60f),
                Color.White.copy(alpha = 0.08f),
            )
        )
    }""",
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
        "浅色玻璃描边",
        skip_if="batch432: 浅色下白卡片",
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    # 自检：两处都必须真的落地，且气泡不再直接引用 onPrimary
    c = io.open(CHAT_MESSAGE, encoding="utf-8").read()
    if "contentColor = MaterialTheme.colorScheme.onPrimary," in c:
        print("    FAILED: user bubble still hardcodes onPrimary")
        print("    RESULT:FAIL")
        sys.exit(2)
    if c.count("compositeOver") < 2:
        print("    FAILED: compositeOver import + usage not both present")
        print("    RESULT:FAIL")
        sys.exit(2)
    g = io.open(GLASS, encoding="utf-8").read()
    if "Color.Black.copy(alpha = 0.13f)" not in g:
        print("    FAILED: light border still white")
        print("    RESULT:FAIL")
        sys.exit(2)
    if "Color.White.copy(alpha = 0.22f)" not in g:
        print("    FAILED: dark border branch was damaged")
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
