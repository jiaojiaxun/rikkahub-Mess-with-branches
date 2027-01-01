#!/usr/bin/env python3
"""rh517b: 让「包内标记表」的插入不再依赖别人的行（锚点漂移自愈）。

背景（run 888 的 Apply source patches 日志）：rh511 / rh515 往
scripts/verify_apk_markers.py 里插标记时，锚点取的是上一批插入的那一行
（511 依赖 508 的 ('compaction running bubble', ...)，515 依赖 511 的
('app inventory tool', ...)）。只要上游有一环没插上，后面整串都插不上，
日志里就是一行 apk marker anchor count=0 —— 功能其实已经改进去了，
只是「包内标记表」里少了一条，验包时凭标记就会误判成没进包。

本补丁不碰任何别人的锚点，改为：
  1. 表里已经有这条 -> 跳过；
  2. 否则找到表里最后一个形如 ('label', 'literal'), 的元组行，插在它后面；
  3. 连一条元组行都找不到 -> 只打印 ::warning，不改变退出码。
这样无论上游怎么改顺序、怎么丢行，我这三条标记都还能落进表里。

零反斜杠：换行一律 chr(10)。
"""

import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
MARKERS = 'scripts/verify_apk_markers.py'

WANTED = [
    ("app inventory tool", '    (' + chr(39) + 'app inventory tool' + chr(39) + ', ' + chr(39) + 'app_inventory' + chr(39) + '),'),
    ("markdown platform import", '    (' + chr(39) + 'markdown platform import' + chr(39) + ', ' + chr(39) + '## 🤖 助手' + chr(39) + '),'),
]


def main():
    full = os.path.join(ROOT, MARKERS)
    if not os.path.exists(full):
        print('::warning title=rh517b::missing ' + MARKERS)
        return
    text = io.open(full, encoding='utf-8').read()
    lines = text.split(NL)

    added = 0
    for needle, line in WANTED:
        if needle in text:
            continue
        last = -1
        for i, l in enumerate(lines):
            t = l.strip()
            if t.startswith('(' + chr(39)) and t.endswith('),'):
                last = i
        if last < 0:
            print('::warning title=rh517b::no tuple anchor for ' + needle)
            continue
        lines.insert(last + 1, line)
        added += 1
        text = NL.join(lines)

    if added == 0:
        print('rh517b: markers already present')
        return

    io.open(full, 'w', encoding='utf-8').write(NL.join(lines))
    print('rh517b: marker table repaired (+' + str(added) + ')')


if __name__ == '__main__':
    main()
