#!/usr/bin/env python3
"""batch454 - the picture strip at the bottom of a bubble should not be
generate_image-only.

batch437 put generated images at the bottom of the bubble, where search-result
images already live. It filtered on `toolName == "generate_image"`, so a photo
taken with `take_photo`, an image the model chose to show with `show_image`, or a
`browser_screenshot` still only existed as a 64dp thumbnail inside a collapsed
tool card - the same "I asked for a picture and see nothing" problem, just for
the other three tools.

Same rendering, four tool names. No new symbols, no layout changes.
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAT_MESSAGE = os.path.join(
    ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/components/message/ChatMessage.kt')
MARK = 'rhImageStrip454'
Q = chr(34)
NL = chr(10)

OLD_FILTER = '                    .filter { it.toolName == ' + Q + 'generate_image' + Q + ' && it.isExecuted }' + NL

NEW_FILTER = (
    '                    // batch454: show_image / take_photo / browser_screenshot 产出的图同样铺到底部，' + NL +
    '                    // 否则这些工具的结果只藏在默认收起的工具卡片里。' + NL +
    '                    .filter { tool ->' + NL +
    '                        tool.isExecuted && (' + NL +
    '                            tool.toolName == ' + Q + 'generate_image' + Q + ' ||' + NL +
    '                            tool.toolName == ' + Q + 'show_image' + Q + ' ||' + NL +
    '                            tool.toolName == ' + Q + 'take_photo' + Q + ' ||' + NL +
    '                            tool.toolName == ' + Q + 'browser_screenshot' + Q + NL +
    '                        )' + NL +
    '                    }' + NL
)

OLD_COMMENT = '            // batch437: 生图工具产出的图，直接铺在这条气泡的最底部，样式和搜索结果里的图片一致' + NL
NEW_COMMENT = ('            // batch437/454: 会产图的工具（生图、展示图片、拍照、网页截图）产出的图，直接铺在这条' + NL +
               '            // 气泡的最底部，样式和搜索结果里的图片一致' + NL)


def main():
    src = io.open(CHAT_MESSAGE, encoding='utf-8').read()
    if MARK in src:
        print('    %-24s already applied' % 'image-strip')
        print('RESULT:OK %s' % MARK)
        return

    if src.count(OLD_FILTER) != 1:
        raise SystemExit('ChatMessage.kt: generate_image filter found %d times (want 1)'
                         % src.count(OLD_FILTER))
    src = src.replace(OLD_FILTER, NEW_FILTER, 1)
    print('    %-24s patched' % 'image-strip')

    if src.count(OLD_COMMENT) == 1:
        src = src.replace(OLD_COMMENT, NEW_COMMENT, 1)
        print('    %-24s patched' % 'comment')

    src = src.replace('            if (generatedImages.isNotEmpty()) {',
                      '            if (generatedImages.isNotEmpty()) { // ' + MARK, 1)

    # Cheap structural sanity: the expression we just wrote must balance.
    if NEW_FILTER.count('{') != NEW_FILTER.count('}') or NEW_FILTER.count('(') != NEW_FILTER.count(')'):
        raise SystemExit('generated Kotlin does not balance')

    io.open(CHAT_MESSAGE, 'w', encoding='utf-8').write(src)
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
