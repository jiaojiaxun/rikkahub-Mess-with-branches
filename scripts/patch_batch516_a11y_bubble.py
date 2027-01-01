#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""batch516：让"正在后台压缩"这个气泡对读屏也说得出来。

batch515 修的是"按钮没有名字"；这一批修的是**我自己在 rh508 引入的气泡**：
它只是一个视觉状态（半透明胶囊 + 呼吸小圆点 + 一行字），对 TalkBack 用户等于不存在 ——
压缩开始没有播报、压缩进行中没有反馈。

做法（零视觉变化、零行为变化）：
1. 把标题文案提成一个变量 label，Text 复用（少一次 stringResource 调用）；
2. 在气泡的 Surface 上挂 clearAndSetSemantics：
   - liveRegion = Polite → 出现时念一次，不打断当前朗读；
   - contentDescription = label → 念"正在后台压缩上下文"，而不是把
     "正在压缩" 和 "1.2K 字" 拆成两个节点分别念。
   用 clearAndSetSemantics 而不是 semantics，是为了不让子 Text 再念一遍。

定位方式：不用整段文本匹配（上一版就把 label 插进了 remember 的 lambda 里），
改成"找锚点 → 括号配对找到块尾 → 在块尾之后插入"。

用法: python3 patch_batch516_a11y_bubble.py <仓库根>
"""

import io
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
PATH = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/CompactionBubble.kt')

NL = chr(10)
IMPORTS_ANCHOR = 'import androidx.compose.ui.res.stringResource'
IMPORTS_ADD = [
    'import androidx.compose.ui.semantics.LiveRegionMode',
    'import androidx.compose.ui.semantics.clearAndSetSemantics',
    'import androidx.compose.ui.semantics.contentDescription',
    'import androidx.compose.ui.semantics.liveRegion',
]

CHARS_ANCHOR = 'val chars = remember(previews, conversationId) {'
LABEL_DEF = [
    '',
    '    // rh516: 提成变量，Text 与语义共用一份，避免两处取同一资源再拼一次。',
    '    val label = stringResource(R.string.compaction_bubble_running)',
]

TEXT_ANCHOR = 'text = stringResource(R.string.compaction_bubble_running),'
TEXT_NEW = 'text = label,'

TAG = '.testTag("rh508-compaction-bubble"),'
SEMANTICS_ADD = [
    '                .clearAndSetSemantics {',
    '                    liveRegion = LiveRegionMode.Polite',
    '                    contentDescription = label',
    '                },',
]


def block_end(text, pos):
    """从 pos 起找到第一个 { 并与它配对，返回配对 } 的下标。"""
    i = text.find('{', pos)
    if i < 0:
        return -1
    depth = 0
    while i < len(text):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def patch(path):
    text = io.open(path, encoding='utf-8').read()
    if 'rh516' in text:
        print('already patched')
        return 0
    changed = 0

    if IMPORTS_ANCHOR in text:
        text = text.replace(
            IMPORTS_ANCHOR, IMPORTS_ANCHOR + NL + NL.join(IMPORTS_ADD), 1)
        changed += 1

    ip = text.find(CHARS_ANCHOR)
    if ip > 0:
        end = block_end(text, ip)
        if end > 0:
            insert = NL.join(LABEL_DEF)
            text = text[:end + 1] + insert + text[end + 1:]
            changed += 1

    if TEXT_ANCHOR in text:
        text = text.replace(TEXT_ANCHOR, TEXT_NEW, 1)
        changed += 1

    if TAG in text:
        # 先把 testTag 行末尾的逗号去掉，再把语义链接在它后面并补上逗号
        head = TAG[:len(TAG) - 1]
        text = text.replace(TAG, head + NL + NL.join(SEMANTICS_ADD), 1)
        changed += 1

    io.open(path, 'w', encoding='utf-8').write(text)
    return changed


n = patch(PATH) if os.path.exists(PATH) else -1
print('a11y bubble: %d 处锚点改动' % n)
print('RESULT: ' + ('OK' if n == 4 else 'FAIL'))
