#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh570: 计划细条(PlanBar)与聊天输入框(ChatInput)左右边缘对齐。

历史背景
  - rhTopBarBubbles300 把 PlanBar 外层横向 padding 设成 8dp，与当时的 ChatInput 同为 8dp。
  - 后来 rhDshComposer319 把 ChatInput 外层改成 12dp，PlanBar 留在 8dp，两条常驻胶囊脱钩 4dp。
  - 本批把 PlanBar 外层横向 padding 改成 12dp，对齐 ChatInput / 消息气泡的全站 12dp 基准。

铁律见 patch_template.py：零反斜杠、rh570 幂等标记、锚点 count==1、fail 只 ::error + exit(0)。
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh570'

PAGE = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'

OLD_LINE = '                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp), // rhTopBarBubbles300-dock'
NEW_LINE = '                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp), // ' + MARK + ': PlanBar 与输入框左右边缘对齐 (rhTopBarBubbles300-dock)'


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def replace_once(text, old, new, where):
    n = text.count(old)
    if n != 1:
        fail(where + ': anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


def main():
    if len(sys.argv) < 2:
        fail('usage: patch_batch570_planbar_inputbar_align.py <tree_root> [--dry]')
    root = sys.argv[1]
    dry = '--dry' in sys.argv

    page_path = os.path.join(root, PAGE)
    if not os.path.isfile(page_path):
        fail('missing file: ' + page_path)

    text = load(page_path)

    # 幂等：标记已在，整套 SKIP
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    anchor = NL + OLD_LINE
    if text.count(anchor) != 1:
        fail('planbar dock anchor count=' + str(text.count(anchor)) + ' (expected 1)')

    base = text
    text = replace_once(text, anchor, NL + NEW_LINE, 'page:planbar-dock')

    # 括号净差跟基线比（本批只改数值，括号不应变）
    for ch in [('(', ')'), ('{', '}')]:
        d0 = base.count(ch[0]) - base.count(ch[1])
        d1 = text.count(ch[0]) - text.count(ch[1])
        if d0 != d1:
            fail('bracket drift ' + ch[0] + ch[1] + ': base=' + str(d0) + ' new=' + str(d1))

    if BS in text:
        fail('backslash leaked into source')

    if dry:
        print('DRY OK ' + MARK + ' anchor valid, nothing written')
        return

    save(page_path, text)
    print('APPLIED ' + MARK + ' -> ' + PAGE)


if __name__ == '__main__':
    main()
