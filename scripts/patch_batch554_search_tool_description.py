#!/usr/bin/env python3
"""rh554: conversation_search 的工具描述还写着"命中词用方括号包着"。

rh547 把片段的命中标记从 [ ] 换成 U+2401 / U+2402（正文里的 [1]、[文档](url)
不再被吃掉），但工具描述那句没跟着改，于是模型每次搜索都被告知"去找方括号"，
而它拿到的是两个控制字符 —— 语义契约与实际输出不一致，属于"从对变错"的残留。

本批只改这一句：说清标记是哪两个码点、并明确"标记不是正文"。
不动输出格式、不动 UI（UI 侧早已按新标记切分）。
"""

import io
import sys

TARGET = 'app/src/main/java/me/rerere/rikkahub/data/ai/tools/ConversationTools.kt'
MARK = 'rh554'
NL = chr(10)

OLD = '            Each result includes the conversation title, a snippet with matched keywords wrapped in [brackets], and the date.'
NEW = ('            Each result includes the conversation title, a snippet, and the date. In the snippet each matched'
       ' keyword is wrapped by the marker characters U+2401 (open) and U+2402 (close); the markers are not part of'
       ' the text and should be ignored when quoting it.')

TAIL = NL + '        """.trimIndent(),'
TAIL_NEW = (TAIL + NL + '        // rh554: 命中标记是 U+2401 / U+2402 两个字符，描述里必须点名它们；'
            '不要再写方括号包着命中词这种话（rh547 已换标记，模型会去找一个不存在的记号）')


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def main(root):
    path = root + '/' + TARGET
    try:
        text = io.open(path, encoding='utf-8').read()
    except OSError as exc:
        fail('target missing: ' + str(exc))
        return

    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    count = text.count(OLD)
    if count != 1:
        fail('anchor count=' + str(count) + ' (expected 1)')
        return

    text = text.replace(OLD, NEW, 1)

    tail_count = text.count(NEW + TAIL)
    if tail_count != 1:
        fail('tail anchor count=' + str(tail_count) + ' (expected 1)')
        return
    text = text.replace(NEW + TAIL, NEW + TAIL_NEW, 1)

    io.open(path, 'w', encoding='utf-8').write(text)
    print(MARK + ': tool description now names the marker code points')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
