#!/usr/bin/env python3
"""rh521c: 两件小事，都只动脚本、不动 Kotlin。

一、包内标记表那条 emoji 针换成能在 dex 里命中的中文针。
    对 run898 的包跑 verify_apk_markers.py --strict，只差 "markdown platform import" 一条；
    逐文件核对过：`没认出对话消息头`、`下开新对话`、`应用清单` 全在 classes2.dex 里，
    只有带机器人 emoji 的 '## ??? 助手' 搜不到 —— dex 里字符串不是普通 UTF-8，
    emoji 的字节和 utf-8 编码不同，拿 encode('utf-8') 去搜必然落空。功能在包里，是针选错了。
    换成中文针（BMP 字符在 dex 里与 utf-8 字节一致，已实证命中）。

二、修 521b 里被远端粘贴改坏的两个字（绝对 -> 结对）。
    只出现在 docstring 和 Kotlin 注释里，逻辑体逐字节一致，所以不影响功能，
    但那是我自己写错的字，留着会给以后读的人添麻烦，顺手改回来。

所有中文字面量都用码位拼出来（chr()），这样这个脚本推上去时不吃粘贴通道的亏。
零反斜杠：换行用 chr(10)。
"""

import io
import os

NL = chr(10)
Q = chr(39)
ROOT = os.getcwd()
MARKERS = 'scripts/verify_apk_markers.py'
MARKERS_KEY = 'markdown platform import'
B521B = 'scripts/patch_batch521b_threshold_mode.py'


def cps(*nums):
    return ''.join(chr(n) for n in nums)


# 没认出对话消息头
NEEDLE = cps(0x6CA1, 0x8BA4, 0x51FA, 0x5BF9, 0x8BDD, 0x6D88, 0x606F, 0x5934)
# 绝对 / 结对
GOOD = cps(0x7EDD, 0x5BF9)
BAD = cps(0x7ED3, 0x5BF9)

NEW_LINE = ('    (' + Q + 'markdown platform import' + Q + ', ' + Q + NEEDLE + Q + '),')


def fix_marker():
    full = os.path.join(ROOT, MARKERS)
    if not os.path.exists(full):
        print('::warning title=rh521c::missing ' + MARKERS)
        return
    text = io.open(full, encoding='utf-8').read()
    if NEW_LINE in text:
        print('SKIP rh521c marker (already applied)')
        return
    lines = text.split(NL)
    hits = [i for i, l in enumerate(lines) if MARKERS_KEY in l]
    if len(hits) != 1:
        print('::warning title=rh521c::marker anchor lines=' + str(len(hits)))
        return
    lines[hits[0]] = NEW_LINE
    io.open(full, 'w', encoding='utf-8').write(NL.join(lines))
    print('rh521c: marker needle fixed')


def fix_typo():
    full = os.path.join(ROOT, B521B)
    if not os.path.exists(full):
        print('::warning title=rh521c::missing ' + B521B)
        return
    text = io.open(full, encoding='utf-8').read()
    if BAD not in text:
        print('SKIP rh521c typo (nothing to fix)')
        return
    io.open(full, 'w', encoding='utf-8').write(text.replace(BAD, GOOD))
    print('rh521c: typo fixed in ' + B521B)


fix_marker()
fix_typo()
