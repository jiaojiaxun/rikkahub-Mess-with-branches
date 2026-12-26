#!/usr/bin/env python3
# rhOps473: 面板数字与倒计时修正。
# 1) "待同步 N 条" 原来只在这 8 条切片里数，超过 8 条时永远显示 8：改成向日志求真实待同步条数。
# 2) dueIn==0（已经到点、下一秒就传）原来显示"约 1 分钟后同步"：改成"即将同步"，分钟数向上取整。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

ENTRIES_TAIL = (
    "        out.sortByDescending { it.ts }\n"
    "        return if (out.size > limit) ArrayList(out.subList(0, limit)) else out\n"
    "    }"
)
ENTRIES_TAIL_NEW = ENTRIES_TAIL + (
    "\n\n"
    "    /** 真正还没同步的条数：面板上那个数字不能拿 8 条预览去数。 */\n"
    "    fun pendingCount(context: Context? = null): Int {\n"
    "        val ctx = context ?: return 0\n"
    "        return entries(ctx, 4096).count { it.ts > lastSyncAt }\n"
    "    }"
)

JOURNAL_EDITS = [(ENTRIES_TAIL, ENTRIES_TAIL_NEW)]

CARD_EDITS = [
    (
        "    val pending = remember(tick) { entries.count { !OpsJournal.isEntrySynced(it) } }",
        "    val pending = remember(tick) { OpsJournal.pendingCount(context) }",
    ),
    (
        "                text = if (dueIn < 0L) {\n"
        "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}\"\n"
        "                } else {\n"
        "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}　约 ${(dueIn / 60_000L) + 1} 分钟后同步\"\n"
        "                },",
        "                text = if (dueIn < 0L) {\n"
        "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}\"\n"
        "                } else if (dueIn == 0L) {\n"
        "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}　即将同步\"\n"
        "                } else {\n"
        "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}　约 \" +\n"
        "                        \"${(dueIn + 59_999L) / 60_000L} 分钟后同步\"\n"
        "                },",
    ),
]


def patch(path, edits, guard):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if guard in text:
        print("SKIP " + path)
        return
    for old, new in edits:
        if old not in text:
            print("ABORT anchor missing in " + path + ": " + repr(old[:70]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + path)


patch(JOURNAL, JOURNAL_EDITS, "fun pendingCount(context: Context? = null): Int")
patch(CARD, CARD_EDITS, "OpsJournal.pendingCount(context)")
print("RESULT:OK rhOps473")
