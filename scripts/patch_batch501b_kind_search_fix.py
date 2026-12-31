#!/usr/bin/env python3
# rh501b: 按种类折叠时，搜索要和原来的“按供应商”模式一样能搜到 API Key / BaseUrl，
#   不只是供应商名——否则同一个搜索词在两种排列下结果不一样，属于功能回退。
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
                                    rhProviderSearchExtras(provider).contains(rhQuery, true))"""

full = os.path.join(ROOT, M)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rh501b" in text:
    print("SKIP " + M)
    sys.exit(0)
if text.count(OLD) != 1:
    print("ABORT " + M + " :: anchor count=" + str(text.count(OLD)))
    sys.exit(1)
text = text.replace(OLD, "                                // rh501b: 搜索并入 API Key / BaseUrl，和按供应商模式一致\n" + NEW, 1)
with io.open(full, "w", encoding="utf-8", newline=chr(10)) as f:
    f.write(text)
print("PATCHED " + M)
