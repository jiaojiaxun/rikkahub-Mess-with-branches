#!/usr/bin/env python3
# rhOps479: 三个"空轮/卡死"漏洞。
# 1) 记录被 2 秒去重吃掉时不再开窗口——否则会开出一个零条目的轮次。
# 2) 窗口开着但日志为空 / 没有待同步条目时，把窗口收掉再报错；原来只报错不清窗口，
#    面板会永远停在"即将同步"，而且每 5 分钟白重试一次。
# 3) 同步成功后清掉去重状态：否则"同步完 2 秒内做同一个操作"会被当成重复丢掉。
#    另外把"从未同步"从 1970 年改成一句人话。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

CARD_OLD = (
    "                text = if (dueIn < 0L) {\n"
    "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}\"\n"
)
CARD_NEW = (
    "                text = if (lastSyncAt <= 0L) {\n"
    "                    \"上次同步：还没有同步过\"\n"
    "                } else if (dueIn < 0L) {\n"
    "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}\"\n"
)

PAIRS = [
    (
        "        if (pendingSince == 0L) {\n"
        "            synchronized(lock) {\n"
        "                if (pendingSince == 0L) {\n"
        "                    pendingSince = now\n",
        "        // rhOps479: 被去重吃掉的记录不能开窗口，否则是一轮零条目的空同步\n"
        "        if (!dup && pendingSince == 0L) {\n"
        "            synchronized(lock) {\n"
        "                if (pendingSince == 0L) {\n"
        "                    pendingSince = now\n",
    ),
    (
        "            if (all.isEmpty()) error(\"还没有记录到任何操作\")\n",
        "            if (all.isEmpty()) {\n"
        "                // rhOps479: 空日志却开着窗口，必须收掉，否则面板永远停在\"即将同步\"\n"
        "                synchronized(lock) { pendingSince = 0L; persist(context.applicationContext) }\n"
        "                error(\"还没有记录到任何操作\")\n"
        "            }\n",
    ),
    (
        "            if (todo.isEmpty()) error(\"没有待同步的操作\")\n",
        "            if (todo.isEmpty()) {\n"
        "                // rhOps479: 没有待同步条目就结束这一轮，不留悬挂窗口\n"
        "                synchronized(lock) { pendingSince = 0L; persist(context.applicationContext) }\n"
        "                error(\"没有待同步的操作\")\n"
        "            }\n",
    ),
    (
        "                pendingSince = entries(context, 4096).lastOrNull { it.ts > cutoff }?.ts ?: 0L\n"
        "                retryAt = 0L\n",
        "                pendingSince = entries(context, 4096).lastOrNull { it.ts > cutoff }?.ts ?: 0L\n"
        "                retryAt = 0L\n"
        "                // rhOps479: 同步完清掉去重状态，紧接着做同一个操作要能记下来\n"
        "                lastKind = \"\"\n"
        "                lastDetail = \"\"\n"
        "                lastAt = 0L\n",
    ),
]

full = os.path.join(ROOT, JOURNAL)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps479" in text:
    print("SKIP " + JOURNAL)
else:
    for old, new in PAIRS:
        if text.count(old) != 1:
            print("ABORT anchor count=" + str(text.count(old)) + " " + repr(old[:60]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + JOURNAL)

card = os.path.join(ROOT, CARD)
with io.open(card, encoding="utf-8") as f:
    ctext = f.read()
if "上次同步：还没有同步过" in ctext:
    print("SKIP " + CARD)
else:
    if ctext.count(CARD_OLD) != 1:
        print("ABORT card anchor count=" + str(ctext.count(CARD_OLD)))
        sys.exit(1)
    ctext = ctext.replace(CARD_OLD, CARD_NEW, 1)
    with io.open(card, "w", encoding="utf-8", newline="\n") as f:
        f.write(ctext)
    print("PATCHED " + CARD)

print("RESULT:OK rhOps479")
