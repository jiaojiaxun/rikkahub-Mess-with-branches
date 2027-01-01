#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审计补丁链的执行顺序，专抓“同号 + 字母后缀”这颗雷。

背景（2026-12-31 实际事故）：CI 用

    ls scripts/patch_batch*.py | sort -V

决定执行顺序。而 sort -V 里 'b' 比 '_' 小，于是
patch_batch501b_kind_search_fix.py 排在 patch_batch501_kind_fold.py **前面**：
前者先跑，那时后者还没把要改的代码插进去，补丁 ABORT；CI 又把补丁里的
exit(1) 改成了 exit(0)（warn-only），于是一路绿灯。结果是从 run852 起每个包
都少了那一条改动，而标记表没覆盖它，谁都没发现。

这个脚本把那类“同号 + 字母后缀”的组合挑出来——它们只有在**不依赖同号纯数字
脚本**时才是安全的。同时也报告真实排序，方便对照。

用法：
    python3 audit_chain_order.py [树目录]            # 只报告
    python3 audit_chain_order.py [树目录] --strict   # 命中危险组合就 exit 1
"""

import os
import re
import subprocess
import sys

TREE = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else os.getcwd()
SCRIPTS = os.path.join(TREE, 'scripts')
STRICT = '--strict' in sys.argv

if not os.path.isdir(SCRIPTS):
    print('找不到 %s' % SCRIPTS)
    sys.exit(2)

names = sorted(n for n in os.listdir(SCRIPTS) if n.startswith('patch_batch') and n.endswith('.py'))
paths = [os.path.join(SCRIPTS, n) for n in names]
# 用真正的 sort -V 取顺序，不要自己模拟
ordered = subprocess.run(['sort', '-V'], input=chr(10).join(paths), capture_output=True, text=True).stdout.split()

letter_suffixed = []
dupes = {}
for n in names:
    m = re.match(r'patch_batch([0-9]+)([a-z].*)?[.]py', n)
    if m:
        num, suffix = m.group(1), m.group(2)
        if suffix:
            letter_suffixed.append((num, n))
        dupes.setdefault(num, []).append(n)

danger = []
for num, n in letter_suffixed:
    plain = 'patch_batch%s.py' % num
    near = [x for x in names if re.match(r'patch_batch%s_.*[.]py$' % num, x)]
    if plain in names or near:
        danger.append((num, n, plain if plain in names else near[0]))

print('脚本总数 %d，真实执行顺序（前 10 / 后 10）：' % len(names))
for p in ordered[:10]:
    print('   ' + os.path.basename(p))
print('   ...')
for p in ordered[-10:]:
    print('   ' + os.path.basename(p))

print()
print('带字母后缀的脚本 %d 个（本身不违规，只要不依赖同号纯数字脚本）：' % len(letter_suffixed))
for num, n in letter_suffixed:
    print('   ' + n)

print()
if danger:
    print('危险组合 %d 处（字母后缀会排在同号纯数字脚本之前）：' % len(danger))
    for num, letter, plain in danger:
        a = ordered.index(os.path.join(SCRIPTS, letter))
        b = ordered.index(os.path.join(SCRIPTS, plain))
        print('   %s 先于 %s（顺序：%s）' % (letter, plain, '先跑' if a < b else '后跑'))
    if STRICT:
        print('严格模式：命中危险组合，退出码 1')
        sys.exit(1)
else:
    print('没有发现“同号 + 字母后缀”的危险组合。')
print()
print('规则：新补丁一律用递增数字命名（下一个号 = 当前最大号 + 1），')
print('      需要表达“同一批的变形”时用数字号 + 后缀，并且必须独立可跑，')
print('      绝不能依赖同号纯数字脚本先跑。')
