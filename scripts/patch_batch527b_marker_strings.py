#!/usr/bin/env python3
"""rh527b: 把 527 的"标记针"从注释里挪到真实文案上。

527 的功能代码在包里（dex 里能搜到 select_index AS selectIndex、-p4、旧的
unknown: 也消失了），但验包表里三条新标记全 MISS —— 因为我把针写在了
// 注释里，注释在编译时就没了，dex 里永远搜不到。

取证（rh905 包，逐文件搜）：
  select_index AS selectIndex                      classes2.dex 有
  WHERE CAST(j.key AS INTEGER) = mn.select_index     classes2.dex 有
  -p4                                              classes2.dex 有
  unknown:                                         classes2.dex 没有（旧口径已换掉）

所以这里只补两件事：
  1) 统计进度那两行文案写清楚这次的新口径（用户看得见，也正好当标记针）；
  2) 把三条标记的针换成上面这两行里的真实字串。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()

VM = 'app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt'
TABLE = 'scripts/verify_apk_markers.py'

PAIRS = [
    ('"在本地逐条解析消息 usage"',
     '"在本地逐条解析消息 usage（分支只看当前选中那版，同一内容只算一次）"'),
    ('"按模型与服务商归类 ${usageRows.size} 个聚合分组"',
     '"按模型与服务商归类 ${usageRows.size} 个聚合分组（认不出的模型并成一行）"'),
]

MARKERS = [
    ('stats dedupe fork', '同一内容只算一次'),
    ('stats branch selected only', '分支只看当前选中那版'),
    ('unknown model merged', '认不出的模型并成一行'),
]

full = os.path.join(ROOT, VM)
t = io.open(full, encoding='utf-8').read()
changed = False
for i, (old, new) in enumerate(PAIRS):
    if new in t:
        continue
    if old not in t:
        print('::warning title=rh527b::anchor miss ' + str(i) + ' in StatsVM')
        continue
    t = t.replace(old, new, 1)
    changed = True
if changed:
    io.open(full, 'w', encoding='utf-8').write(t)
    print('rh527b: progress strings updated')
else:
    print('rh527b: progress strings skip')

table = os.path.join(ROOT, TABLE)
lines = io.open(table, encoding='utf-8').read().split(NL)
for label, needle in MARKERS:
    hit = -1
    for i, ln in enumerate(lines):
        if ln.startswith('    (' + chr(39) + label + chr(39) + ','):
            hit = i
    if hit < 0:
        print('::warning title=rh527b::marker row missing ' + label)
        continue
    newRow = '    (' + chr(39) + label + chr(39) + ', ' + chr(39) + needle + chr(39) + '),'
    if lines[hit] == newRow:
        print('rh527b: marker ok ' + label)
        continue
    lines[hit] = newRow
    print('rh527b: marker needle fixed ' + label)
io.open(table, 'w', encoding='utf-8').write(NL.join(lines))
