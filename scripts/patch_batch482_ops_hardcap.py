#!/usr/bin/env python3
# rhOps482: 修 481 引入的新问题——"未同步行一律保留"在从不配置 WebDAV 的机器上会无限增长。
# 给日志加硬上限（超过就丢最老的未同步行），写清这是有意的有损边界。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

OLD_CONST = """    private const val READ_ALL = Int.MAX_VALUE
"""
NEW_CONST = """    private const val READ_ALL = Int.MAX_VALUE
    // rhOps482: 行数硬上限——未配 WebDAV 时未同步行会一直留着，不能让它无限长
    private const val HARD_MAX = 2000
"""

OLD_KEEP = """        val kept = ArrayList<String>(lines.size)
        lines.forEachIndexed { index, line ->
            if (index >= keepFrom || tsOf(line) > boundary) kept.add(line)
        }
"""
NEW_KEEP = """        val kept = ArrayList<String>(lines.size)
        lines.forEachIndexed { index, line ->
            if (index >= keepFrom || tsOf(line) > boundary) kept.add(line)
        }
        // rhOps482: 给保留结果一个硬上限。正常使用（2 秒合并 + 每轮 30 分钟）远远到不了；
        // 只有"从不配置 WebDAV"这种场景才会顶到，这时宁可丢最老的未同步行，也不能把存储吃光。
        val keptFinal = if (kept.size > HARD_MAX) kept.subList(kept.size - HARD_MAX, kept.size) else kept
"""

OLD_WRITE = """        temp.writeText(kept.joinToString("\\n", postfix = "\\n"))
        if (!temp.renameTo(file)) {
            runCatching { file.writeText(kept.joinToString("\\n", postfix = "\\n")) }
"""
NEW_WRITE = """        temp.writeText(keptFinal.joinToString("\\n", postfix = "\\n"))
        if (!temp.renameTo(file)) {
            runCatching { file.writeText(keptFinal.joinToString("\\n", postfix = "\\n")) }
"""

PAIRS = [
    (OLD_CONST, NEW_CONST),
    (OLD_KEEP, NEW_KEEP),
    (OLD_WRITE, NEW_WRITE),
]

full = os.path.join(ROOT, JOURNAL)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps482" in text:
    print("SKIP " + JOURNAL)
else:
    for old, new in PAIRS:
        if text.count(old) != 1:
            print("ABORT count=" + str(text.count(old)) + " " + repr(old[:50]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + JOURNAL)

print("RESULT:OK rhOps482")
