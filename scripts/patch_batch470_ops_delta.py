#!/usr/bin/env python3
# rhOps470: 两处收口。
# 1) 只上传"还没同步过"的条目（ts > lastSyncAt），包随时间不膨胀；没有待同步条目时手动同步直接报错。
# 2) attach() 时对账：进程在"写完日志行"与"落盘窗口起点"之间被杀，也能补上这一轮计时。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

OLD_ATTACH = (
    "                pendingSince = p.getLong(K_PENDING, 0L)\n"
    "                lastSyncAt = p.getLong(K_LAST, 0L)\n"
    "            }\n"
    "        }\n"
    "    }"
)
NEW_ATTACH = (
    "                pendingSince = p.getLong(K_PENDING, 0L)\n"
    "                lastSyncAt = p.getLong(K_LAST, 0L)\n"
    "            }\n"
    "            // 对账：进程在\"写日志\"与\"落盘起点\"之间被杀时，这里把这一轮补起来\n"
    "            if (pendingSince == 0L) {\n"
    "                val fresh = entries(ctx).filter { it.ts > lastSyncAt }\n"
    "                val oldest = fresh.lastOrNull()?.ts ?: 0L\n"
    "                if (oldest > 0L) {\n"
    "                    pendingSince = oldest\n"
    "                    persist(ctx)\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "    }"
)

OLD_TODO = (
    "            if (all.isEmpty()) error(\"还没有记录到任何操作\")\n"
    "            val windowStart = if (pendingSince > 0L) pendingSince else all.last().ts"
)
NEW_TODO = (
    "            if (all.isEmpty()) error(\"还没有记录到任何操作\")\n"
    "            // 只装没同步过的条目：包不随时间膨胀\n"
    "            val todo = all.filter { it.ts > lastSyncAt }\n"
    "            if (todo.isEmpty()) error(\"没有待同步的操作\")\n"
    "            val windowStart = if (pendingSince > 0L) pendingSince else todo.last().ts"
)

path = os.path.join(ROOT, JOURNAL)
with io.open(path, encoding="utf-8") as f:
    text = f.read()

if "val todo = all.filter { it.ts > lastSyncAt }" in text:
    print("SKIP " + JOURNAL + " already delta-only")
    print("RESULT:OK rhOps470")
    sys.exit(0)

for old in (OLD_ATTACH, OLD_TODO, "put(\"count\", all.size)", "all.forEach { e ->"):
    if old not in text:
        print("ABORT anchor missing: " + repr(old[:60]))
        sys.exit(1)

text = text.replace(OLD_ATTACH, NEW_ATTACH, 1)
text = text.replace(OLD_TODO, NEW_TODO, 1)
text = text.replace("put(\"count\", all.size)", "put(\"count\", todo.size)", 1)
text = text.replace("all.forEach { e ->", "todo.forEach { e ->", 1)

if "all.size" in text or "all.forEach" in text:
    print("ABORT leftover all.* usage")
    sys.exit(1)

with io.open(path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("PATCHED " + JOURNAL)
print("RESULT:OK rhOps470")
