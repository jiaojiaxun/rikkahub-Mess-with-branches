#!/usr/bin/env python3
# rhOps469: 修 batch468 操作日志的上传窗口边界。
# 原写法先读日志再取时间戳，上传期间新写入的记录会被标成"已同步"却没进包；
# 改成先取 cutoff 再读日志，并把 cutoff 之后冒出来的记录交回下一轮计时。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

OLD_A = (
    "            val all = entries(context)\n"
    "            if (all.isEmpty()) error(\"还没有记录到任何操作\")\n"
    "            val syncedAt = System.currentTimeMillis()\n"
    "            val windowStart = if (pendingSince > 0L) pendingSince else all.last().ts"
)
NEW_A = (
    "            // 先取时间界再读日志：界之后写入的记录留给下一轮，避免漏传却标成已同步\n"
    "            val cutoff = System.currentTimeMillis()\n"
    "            val all = entries(context)\n"
    "            if (all.isEmpty()) error(\"还没有记录到任何操作\")\n"
    "            val windowStart = if (pendingSince > 0L) pendingSince else all.last().ts"
)
OLD_B = (
    "            synchronized(lock) {\n"
    "                lastSyncAt = syncedAt\n"
    "                pendingSince = 0L\n"
    "                retryAt = 0L"
)
NEW_B = (
    "            synchronized(lock) {\n"
    "                lastSyncAt = cutoff\n"
    "                // 上传途中又冒出来的操作不算已同步，它们自己开启下一轮计时\n"
    "                pendingSince = entries(context).lastOrNull { it.ts > cutoff }?.ts ?: 0L\n"
    "                retryAt = 0L"
)

path = os.path.join(ROOT, JOURNAL)
with io.open(path, encoding="utf-8") as f:
    text = f.read()

if "val cutoff = System.currentTimeMillis()" in text:
    print("SKIP " + JOURNAL + " already has cutoff")
    print("RESULT:OK rhOps469")
    sys.exit(0)

for old in (OLD_A, "put(\"syncedAt\", syncedAt)", "Instant.ofEpochMilli(syncedAt)", OLD_B):
    if old not in text:
        print("ABORT anchor missing: " + repr(old[:60]))
        sys.exit(0)

text = text.replace(OLD_A, NEW_A, 1)
text = text.replace("put(\"syncedAt\", syncedAt)", "put(\"syncedAt\", cutoff)", 1)
text = text.replace("Instant.ofEpochMilli(syncedAt)", "Instant.ofEpochMilli(cutoff)", 1)
text = text.replace(OLD_B, NEW_B, 1)

if "val syncedAt" in text or "lastSyncAt = syncedAt" in text:
    print("ABORT leftover syncedAt reference")
    sys.exit(0)

with io.open(path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("PATCHED " + JOURNAL)
print("RESULT:OK rhOps469")
