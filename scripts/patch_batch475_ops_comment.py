#!/usr/bin/env python3
# rhOps475: 只修注释——472 把裁剪阈值从 512 KB 降到 96 KB，注释里还写着 512 KB。
# 不改任何代码行为（字节码级无变化），但注释和常量必须说同一件事。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

OLD = "        // 便宜的体积判断：没到 512 KB 就不读文件，避免每次写都全文扫一遍"
NEW = (
    "        // rhOps475: 便宜的体积判断：没到 96 KB 就不读文件，避免每次写都全文扫一遍。\n"
    "        // 阈值和同步读窗口（4096 条）对齐，别让\"超过读窗口的老条目没传就被当成已同步\"。"
)

full = os.path.join(ROOT, JOURNAL)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps475" in text:
    print("SKIP " + JOURNAL)
else:
    if OLD not in text:
        print("ABORT anchor missing: " + repr(OLD[:50]))
        sys.exit(1)
    text = text.replace(OLD, NEW, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + JOURNAL)
print("RESULT:OK rhOps475")
