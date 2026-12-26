#!/usr/bin/env python3
# rhOps478: 面板刷新从主线程两次读盘改成 IO 线程一次读盘；并给出累计/已同步条数。
# 之前 every 5s 在 composition 里 entries(8) + pendingCount() 各读一遍日志（最多 96KB、4096 行 JSON），
# 等于主线程每 5 秒两次文件 IO + 两次 JSON 解析。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

J_OLD = "    fun isEntrySynced(entry: Entry): Boolean = entry.ts <= lastSyncAt\n"
J_NEW = J_OLD + """
    /** rhOps478: 面板专用快照——一次读盘同时算列表 / 待同步 / 累计，读在 IO 线程。 */
    data class Snapshot(
        val recent: List<Entry>,
        val pending: Int,
        val total: Int,
        val pendingSince: Long,
        val lastSyncAt: Long,
        val dueIn: Long,
    )

    suspend fun snapshot(context: Context, limit: Int = 8): Snapshot = withContext(Dispatchers.IO) {
        // 先取 cutoff 再读日志，和 syncNow 保持同一顺序，避免把窗口外新写入的条目算成已同步
        val last = lastSyncAt
        val all = entries(context, 4096)
        Snapshot(
            recent = if (all.size > limit) ArrayList(all.subList(0, limit)) else all,
            pending = all.count { it.ts > last },
            total = all.size,
            pendingSince = pendingSince,
            lastSyncAt = last,
            dueIn = dueInMillis(),
        )
    }
"""

C_IMPORT_OLD = "import androidx.compose.runtime.mutableIntStateOf\n"

C_STATE_OLD = """    var tick by remember { mutableIntStateOf(0) }
    var syncing by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        OpsJournal.attach(context)
        while (true) {
            delay(5_000L)
            tick++
        }
    }

    // tick 参与 key，保证列表与倒计时随记录刷新
    val entries = remember(tick) { OpsJournal.entries(context, 8) }
    val pendingSince = remember(tick) { OpsJournal.pendingSinceMillis() }
    val lastSyncAt = remember(tick) { OpsJournal.lastSyncAtMillis() }
    val pending = remember(tick) { OpsJournal.pendingCount(context) }
    val dueIn = remember(tick) { OpsJournal.dueInMillis() }
"""

C_STATE_NEW = """    var syncing by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var snap by remember { mutableStateOf<OpsJournal.Snapshot?>(null) }

    LaunchedEffect(Unit) {
        OpsJournal.attach(context)
        while (true) {
            // rhOps478: 读盘已在 IO 线程，且只读一次
            snap = OpsJournal.snapshot(context, 8)
            delay(5_000L)
        }
    }

    val s = snap
    val entries = s?.recent ?: emptyList()
    val pendingSince = s?.pendingSince ?: 0L
    val lastSyncAt = s?.lastSyncAt ?: 0L
    val pending = s?.pending ?: 0
    val total = s?.total ?: 0
    val dueIn = s?.dueIn ?: -1L
"""

C_COUNT_OLD = "            if (entries.isEmpty()) {"
C_COUNT_NEW = """            Text(
                text = "累计记录 $total 条　已同步 ${if (total > pending) total - pending else 0} 条",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (entries.isEmpty()) {"""

C_SYNC_OLD = """                            syncing = false
                            tick++"""
C_SYNC_NEW = """                            syncing = false
                            snap = OpsJournal.snapshot(context, 8)"""

VAM = "scripts/verify_apk_markers.py"
VAM_OLD = "    ('ops due countdown copy', '即将同步'),\n"
VAM_NEW = VAM_OLD + "    # rhOps478: 面板加了累计/已同步计数行，跟着一起盯\n    ('ops synced counter copy', '累计记录'),\n"

EDITS = [
    (JOURNAL, [(J_OLD, J_NEW)]),
    (VAM, [(VAM_OLD, VAM_NEW)]),
    (CARD, [
        (C_IMPORT_OLD, ""),
        (C_STATE_OLD, C_STATE_NEW),
        (C_COUNT_OLD, C_COUNT_NEW),
        (C_SYNC_OLD, C_SYNC_NEW),
    ]),
]

for rel, pairs in EDITS:
    full = os.path.join(ROOT, rel)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rhOps478" in text:
        print("SKIP " + rel)
        continue
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT " + rel + " anchor count=" + str(text.count(old)) + " " + repr(old[:50]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + rel)

print("RESULT:OK rhOps478")
