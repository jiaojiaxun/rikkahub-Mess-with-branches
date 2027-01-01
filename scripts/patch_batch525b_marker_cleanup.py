#!/usr/bin/env python3
"""rh525b: 收掉被 rh525 替换掉的那 4 条旧标记，补一条新标记。

rh501 的"按种类折叠"文案已经被 rh525 整段换掉，包内自然找不到：
  '模型列表按种类折叠' / '开启后模型列表按聊天 / 图片 / 嵌入分组' /
  '聊天顶部的模型气泡旁会显示供应商' / 'kindheader:'
留着这 4 行，验包永远差 4 条，等于把"真红灯"淹没在"假红灯"里。
所以整行删掉，并补一条 'modelgroup:' 作为新分组的活标记。

零反斜杠：换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()
TABLE = 'scripts/verify_apk_markers.py'

# 这四个标记对应的代码已经不存在了，只按 label 删行，不碰任何别的行
STALE_LABELS = [
    'kind fold settings row',
    'kind fold settings desc',
    'kind fold badge hint',
    'kind fold header key',
]

NEW_LABEL = 'model group header key'
NEW_NEEDLE = 'modelgroup:'


def main():
    full = os.path.join(ROOT, TABLE)
    t = io.open(full, encoding='utf-8').read()
    lines = t.split(NL)
    kept = []
    dropped = 0
    for ln in lines:
        s = ln.strip()
        hit = False
        if s.startswith('(') and s.endswith('),'):
            for label in STALE_LABELS:
                if s.startswith('(' + chr(39) + label + chr(39) + ','):
                    hit = True
                    break
        if hit:
            dropped += 1
            continue
        kept.append(ln)
    t = NL.join(kept)

    if NEW_LABEL in t:
        print('SKIP rh525b new marker (already present)')
    else:
        lines = t.split(NL)
        last = -1
        for i, ln in enumerate(lines):
            if ln.startswith('    (') and ln.rstrip().endswith('),'):
                last = i
        if last < 0:
            print('::warning title=rh525b::marker table anchor miss')
        else:
            row = '    (' + chr(39) + NEW_LABEL + chr(39) + ', ' + chr(39) + NEW_NEEDLE + chr(39) + '),'
            lines.insert(last + 1, row)
            t = NL.join(lines)
            print('rh525b: modelgroup marker added')

    io.open(full, 'w', encoding='utf-8').write(t)
    print('rh525b: dropped ' + str(dropped) + ' stale marker row(s)')


main()
