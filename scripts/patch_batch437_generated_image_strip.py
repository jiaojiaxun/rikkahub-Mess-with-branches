'''batch437: 生图结果直接铺在气泡最底部，样式对齐搜索结果里的图片

问题: 调 generate_image 之后，图只在工具卡片里有一排 64dp 缩略图，而卡片默认是收起的，
      用户根本看不到；工具返回里还教模型去写 !img[<id>] 标记，模型不写就永远看不到图。
      你以为画了，其实屏幕上什么都没有。

改法:
  1) ChatMessage 在消息正文末尾（引用区下面、仍在气泡内）加一条横向图片带，
     样式照搜索结果详情页的图片: 高 120dp、宽 160dp、圆角 12dp、Crop 填充、点开看大图。
     数据直接取 generate_image 这次工具调用 output 里的 Image 部件，不依赖模型写任何标记。
     只取 generate_image，别的带图工具（show_image、拍照、浏览器截图）不动，
     免得没被要求的图也冒到底部。
  2) 工具返回的 how_to_show / note 改成如实描述: 图已经自动显示了，别写 !img 标记、
     别贴文件路径，否则同一张图会出现两次。

不动: 工具卡片里那排 64dp 缩略图保留（要看细节仍可展开）。
'''

import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub')
CHAT_MESSAGE = os.path.join(JAVA, 'ui/components/message/ChatMessage.kt')
IMAGE_TOOL = os.path.join(JAVA, 'data/ai/tools/local/ImageGenerationTool.kt')

Q = chr(34)
NL = chr(10)
errs = []


def edit(path, old, new, label, skip_if=None, count=1):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-26s already applied' % label)
        return
    n = src.count(old)
    if n != count:
        errs.append('%s: anchor %d times (want %d)' % (label, n, count))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, count))
    print('    %-26s patched' % label)


CHAT_BLOCK = [
    '            // batch437: 生图工具产出的图，直接铺在这条气泡的最底部，样式和搜索结果里的图片一致',
    '            // （横向一条、120dp 高、圆角 12dp、点开看大图），不再依赖模型写 !img[id]。',
    '            val generatedImages = remember(message.parts) {',
    '                message.parts',
    '                    .filterIsInstance<UIMessagePart.Tool>()',
    '                    .filter { it.toolName == ' + Q + 'generate_image' + Q + ' && it.isExecuted }',
    '                    .flatMap { tool -> tool.output.filterIsInstance<UIMessagePart.Image>() }',
    '                    .map { it.url }',
    '                    .filter { it.isNotBlank() }',
    '                    .distinct()',
    '            }',
    '            if (generatedImages.isNotEmpty()) {',
    '                LazyRow(',
    '                    modifier = Modifier.fillMaxWidth(),',
    '                    horizontalArrangement = Arrangement.spacedBy(8.dp),',
    '                ) {',
    '                    items(generatedImages) { url ->',
    '                        ZoomableAsyncImage(',
    '                            model = url,',
    '                            contentDescription = null,',
    '                            contentScale = ContentScale.Crop,',
    '                            modifier = Modifier',
    '                                .height(120.dp)',
    '                                .width(160.dp)',
    '                                .clip(RoundedCornerShape(12.dp)),',
    '                        )',
    '                    }',
    '                }',
    '            }',
]


def patch_chat_message():
    edit(
        CHAT_MESSAGE,
        'import androidx.compose.foundation.shape.RoundedCornerShape' + NL,
        'import androidx.compose.foundation.layout.width' + NL +
        'import androidx.compose.foundation.lazy.LazyRow' + NL +
        'import androidx.compose.foundation.lazy.items' + NL +
        'import androidx.compose.foundation.shape.RoundedCornerShape' + NL,
        'ChatMessage 补 import',
        skip_if='import androidx.compose.foundation.lazy.LazyRow',
    )
    edit(
        CHAT_MESSAGE,
        'import androidx.compose.ui.draw.clip' + NL,
        'import androidx.compose.ui.layout.ContentScale' + NL + 'import androidx.compose.ui.draw.clip' + NL,
        'ChatMessage 补 ContentScale',
        skip_if='import androidx.compose.ui.layout.ContentScale',
    )
    anchor = ('                streamResumed = rhStreamResumed, // rhStreamResumeFix290' + NL +
              '            )' + NL)
    edit(
        CHAT_MESSAGE,
        anchor,
        anchor + NL.join(CHAT_BLOCK) + NL,
        'ChatMessage 气泡底部图片带',
        skip_if='batch437: 生图工具产出的图',
    )


def patch_image_tool():
    edit(
        IMAGE_TOOL,
        'The images are already displayed to the user. Do not paste the paths unless asked.',
        'Already drawn at the bottom of this reply. Describe the result in words; do not repeat the image.',
        '工具返回 note 改真实描述',
        skip_if='Already drawn at the bottom of this reply',
    )

    src = io.open(IMAGE_TOOL, encoding='utf-8').read()
    if 'Do not write !img[<id>] markers' in src:
        print('    %-26s already applied' % '工具返回 how_to_show')
        return
    lines = src.split(NL)
    idx = [k for k, l in enumerate(lines) if 'how_to_show' in l]
    if len(idx) != 1:
        errs.append('how_to_show 出现 %d 次（应为 1）' % len(idx))
        return
    i = idx[0]
    j = i
    while j < len(lines) and lines[j].strip() != ')':
        j += 1
    if j >= len(lines):
        errs.append('how_to_show 的收尾括号没找到')
        return
    block = [
        '                    ' + Q + 'how_to_show' + Q + ',',
        '                    ' + Q + 'The pictures are already drawn at the bottom of this reply as a row of thumbnails ' + Q + ' +',
        '                        ' + Q + 'the user can tap to open full size. Do not write !img[<id>] markers and do not ' + Q + ' +',
        '                        ' + Q + 'paste file paths: that would print the same picture twice.' + Q,
        '                )',
    ]
    lines[i:j + 1] = block
    io.open(IMAGE_TOOL, 'w', encoding='utf-8').write(NL.join(lines))
    print('    %-26s patched' % '工具返回 how_to_show')


def main():
    print('== batch437: 生图结果铺到气泡底部')
    patch_chat_message()
    patch_image_tool()

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)

    chat = io.open(CHAT_MESSAGE, encoding='utf-8').read()
    tool = io.open(IMAGE_TOOL, encoding='utf-8').read()

    checks = [
        ('batch437: 生图工具产出的图' in chat, 'ChatMessage 里没有图片带'),
        ('import androidx.compose.foundation.lazy.LazyRow' + NL in chat, 'LazyRow 没导入'),
        ('import androidx.compose.foundation.lazy.items' + NL in chat, 'items 没导入'),
        ('import androidx.compose.foundation.layout.width' + NL in chat, 'width 没导入'),
        ('import androidx.compose.ui.layout.ContentScale' + NL in chat, 'ContentScale 没导入'),
        ('it.toolName == ' + Q + 'generate_image' + Q in chat, '筛选条件没落地'),
        ('.height(120.dp)' in chat and '.width(160.dp)' in chat, '尺寸不是搜索图那套 120x160'),
        ('clip(RoundedCornerShape(12.dp))' in chat, '圆角不是 12dp'),
        ('!img[<id>] markers' in tool, '工具说明没改'),
        ('Do not paste the paths unless asked' not in tool, '旧的 note 还在'),
        ('write the marker !img[<id>]' not in tool, '旧 how_to_show 还在'),
    ]
    for ok, msg in checks:
        if not ok:
            errs.append(msg)

    # 括号平衡（防止拼接字符串把 Kotlin 语法弄坏）
    for name, path in (('ChatMessage', CHAT_MESSAGE), ('ImageGenerationTool', IMAGE_TOOL)):
        s = io.open(path, encoding='utf-8').read()
        if s.count('{') != s.count('}'):
            errs.append('%s 花括号不平衡 %d/%d' % (name, s.count('{'), s.count('}')))
        if s.count('(') != s.count(')'):
            errs.append('%s 圆括号不平衡 %d/%d' % (name, s.count('('), s.count(')')))

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)

    print('    RESULT:OK')


if __name__ == '__main__':
    main()
