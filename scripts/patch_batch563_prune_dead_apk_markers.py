#!/usr/bin/env python3
"""rh563: 门禁里 5 条标记永远不可能通过，得删掉，否则 G6 常红 = 门禁失效。

三条 rh527（stats 去重 / 分支只算生效那版 / 未知模型合并）与 ops 的"即将同步"
把**注释里的字面量**当成标记。注释不参与编译，R8 之后 dex 里根本不会有这串字，
于是每次验包都报 MISS —— 不是功能没进包，是标记选错了对象。

"自动同步暂停中" 是那条文案后来被改掉/撤掉了，源码里已经不存在。

删除这 5 条，并在文件里写清"标记只能选会被编译进产物的字面量（运行时字符串、
资源名、testTag），注释里的不算"，避免下次再把注释当标记。
rh546 / rh547 的两条标记保留（它们确实进了 dex，验包 ok）。
"""

import io
import sys

TARGET = 'scripts/verify_apk_markers.py'
MARK = 'rh563'
NL = chr(10)

DEAD = [
    "    ('ops due countdown copy', '即将同步')," + NL,
    "    ('ops sync paused copy', '自动同步暂停中')," + NL,
    "    ('stats dedupe fork', 'rh527: 同一个 id 的消息只算一次')," + NL,
    "    ('stats branch selected only', 'rh527: 真正在对话里生效的只有 selectIndex 那一版')," + NL,
    "    ('unknown model merged', 'rh527: 认不出来的模型全并成一行')," + NL,
]

ANCHOR = 'MARKERS = [' + NL
NOTE = ('MARKERS = [' + NL
        + '    # rh563: 标记只能选会被编译进产物的字面量（运行时字符串 / 资源名 / testTag）。' + NL
        + '    # 注释里的字面量永远进不了 dex；已删除 5 条此类失效标记（rh527 三条、ops 两条），' + NL
        + '    # 因为门禁常红会让人开始忽略门禁本身。' + NL)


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

    if text.count(ANCHOR) != 1:
        fail('anchor count=' + str(text.count(ANCHOR)) + ' (expected 1)')
        return

    removed = 0
    for line in DEAD:
        if text.count(line) != 1:
            fail('dead marker line not unique: ' + line.strip())
            return
        text = text.replace(line, '', 1)
        removed += 1

    text = text.replace(ANCHOR, NOTE, 1)

    io.open(path, 'w', encoding='utf-8').write(text)
    print(MARK + ': removed ' + str(removed) + ' markers that can never reach the artifact')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
