#!/usr/bin/env python3
# rh501b（已停用）：这一支不再改任何文件，逻辑整体搬到 patch_batch505。
#
# 原因：CI 用 `ls scripts/patch_batch*.py | sort -V` 决定执行顺序，而 sort -V 把
# "501b_kind_search_fix.py" 排在 "501_kind_fold.py" 之前（'b' 比 '_' 小）。于是
# 501b 总是先跑、找不到 501 刚插进去的那段代码、ABORT，又被 warn-only 吞掉：
# 从 run852 起每个包都少了「种类模式也能搜 API Key / BaseUrl」这一条，而标记表
# 不覆盖它，绿灯完全看不出来。
#
# 现由 patch_batch505_kind_search_fix.py 在 501 之后执行，本文件保留为空操作，
# 避免旧编号再插一手。
import sys

print("SKIP rh501b (superseded by patch_batch505_kind_search_fix.py)")
sys.exit(0)
