#!/usr/bin/env python3
# rh505: 按种类折叠时，搜索要能搜到 API Key / BaseUrl，不只是供应商名。
#
# 这条本来是 patch_batch501b，但它一直没生效：CI 用
#   ls scripts/patch_batch*.py | sort -V
# 决定顺序，而 sort -V 把 "501b_kind_search_fix.py" 排在 "501_kind_fold.py" 之前，
# 于是 501b 先跑、那时 501 还没把这段代码插进去、ABORT，然后被 warn-only 吞掉。
# 从 run852 起每个包都少了这一条，标记表又不覆盖它，绿灯也看不出来。
#
# 现在改成 505：名字比 501 大，一定在后面跑，锚点那时才存在。
# 501b 那支已经退化成空操作。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = "app/src/main/java/me/rerere/rikkahub/ui/components/ai/ModelList.kt"

OLD = """                                (rhQuery.isEmpty() ||
                                    item.displayName.contains(rhQuery, true) ||
                                    provider.name.contains(rhQuery, true))"""

NEW = """                                (rhQuery.isEmpty() ||
                                    item.displayName.contains(rhQuery, true) ||
                                    // rh505: 搜索并入 API Key / BaseUrl，和按供应商模式一致
                                    rhProviderSearchExtras(provider).contains(rhQuery, true))"""

full = os.path.join(ROOT, M)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rh505: 搜索并入" in text:
    print("SKIP " + M)
    sys.exit(0)
if text.count(OLD) != 1:
    print("ABORT " + M + " :: anchor count=" + str(text.count(OLD)))
    sys.exit(1)
text = text.replace(OLD, NEW, 1)
with io.open(full, "w", encoding="utf-8", newline=chr(10)) as f:
    f.write(text)
print("PATCHED " + M)
