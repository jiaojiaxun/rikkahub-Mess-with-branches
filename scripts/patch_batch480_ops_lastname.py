#!/usr/bin/env python3
# rhOps480: 面板补"上次同步到哪个文件"。
# 之前只有手动点按钮才看到远端文件名，自动同步成功后界面上看不出来到底传了什么。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

PAIRS = [
    (
        '    private const val K_LAST = "last_sync_at"\n',
        '    private const val K_LAST = "last_sync_at"\n'
        '    private const val K_NAME = "last_sync_name"\n',
    ),
    (
        "                lastAt = 0L\n"
        "                persist(context.applicationContext)\n",
        "                lastAt = 0L\n"
        "                // rhOps480: 记下这次传到远端的具体文件，面板上能看出自动同步传了什么\n"
        "                prefs(context.applicationContext).edit().putString(K_NAME, name).apply()\n"
        "                persist(context.applicationContext)\n",
    ),
    (
        "        val pendingSince: Long,\n"
        "        val lastSyncAt: Long,\n"
        "        val dueIn: Long,\n"
        "    )\n",
        "        val pendingSince: Long,\n"
        "        val lastSyncAt: Long,\n"
        "        val dueIn: Long,\n"
        "        val lastName: String,\n"
        "    )\n",
    ),
    (
        "            pendingSince = pendingSince,\n"
        "            lastSyncAt = last,\n"
        "            dueIn = dueInMillis(),\n"
        "        )\n",
        "            pendingSince = pendingSince,\n"
        "            lastSyncAt = last,\n"
        "            dueIn = dueInMillis(),\n"
        "            lastName = runCatching { prefs(context.applicationContext).getString(K_NAME, \"\").orEmpty() }\n"
        "                .getOrDefault(\"\"),\n"
        "        )\n",
    ),
]

CARD_OLD = (
    '            Text(\n'
    '                text = "累计记录 $total 条　已同步 ${if (total > pending) total - pending else 0} 条",\n'
    '                style = MaterialTheme.typography.bodySmall,\n'
    '                color = MaterialTheme.colorScheme.onSurfaceVariant,\n'
    '            )\n'
)
CARD_NEW = CARD_OLD + (
    '            if (lastName.isNotEmpty()) {\n'
    '                Text(\n'
    '                    text = "上次同步文件：$lastName",\n'
    '                    style = MaterialTheme.typography.bodySmall,\n'
    '                    color = MaterialTheme.colorScheme.onSurfaceVariant,\n'
    '                )\n'
    '            }\n'
)

for rel, pairs in [(JOURNAL, PAIRS)]:
    full = os.path.join(ROOT, rel)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rhOps480" in text:
        print("SKIP " + rel)
    else:
        for old, new in pairs:
            if text.count(old) != 1:
                print("ABORT " + rel + " count=" + str(text.count(old)) + " " + repr(old[:40]))
                sys.exit(1)
            text = text.replace(old, new, 1)
        with io.open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("PATCHED " + rel)

card = os.path.join(ROOT, CARD)
with io.open(card, encoding="utf-8") as f:
    ctext = f.read()
if "上次同步文件：" in ctext:
    print("SKIP " + CARD)
else:
    if ctext.count(CARD_OLD) != 1:
        print("ABORT card count=" + str(ctext.count(CARD_OLD)))
        sys.exit(1)
    ctext = ctext.replace(CARD_OLD, CARD_NEW, 1)
    # 面板要拿到 lastName，从快照里取
    if ctext.count("    val total = s?.total ?: 0\n") != 1:
        print("ABORT card state anchor")
        sys.exit(1)
    ctext = ctext.replace(
        "    val total = s?.total ?: 0\n",
        "    val total = s?.total ?: 0\n    val lastName = s?.lastName ?: \"\"\n",
        1,
    )
    with io.open(card, "w", encoding="utf-8", newline="\n") as f:
        f.write(ctext)
    print("PATCHED " + CARD)

print("RESULT:OK rhOps480")
