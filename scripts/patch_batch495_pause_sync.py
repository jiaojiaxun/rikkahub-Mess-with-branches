#!/usr/bin/env python3
# rh495: 同步助手加"暂停自动同步"——可选半小时 / 1 小时 / 3 小时 / 5 小时 / 1 天，
#  到点自动恢复；恢复后若还有没传的记录，下一次对表立刻补传。手动"立即同步"不受暂停影响。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
C = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

A = {}

# ---- OpsJournal：常量 ----
A["const"] = (
    '    private const val K_NAME = "last_sync_name"\n',
    '    private const val K_NAME = "last_sync_name"\n'
    '    // rh495: 临时暂停自动同步的截止时刻（毫秒时间戳，0 = 未暂停）\n'
    '    private const val K_PAUSED = "paused_until"\n',
)

# ---- OpsJournal：字段 ----
A["field"] = (
    "    @Volatile private var retryAt = 0L\n",
    "    @Volatile private var retryAt = 0L\n"
    "    @Volatile private var pausedUntilMs = 0L\n",
)

# ---- OpsJournal：attach 里读回暂停状态 ----
A["load"] = (
    "            val ctx = context.applicationContext\n"
    "            app = ctx\n",
    "            val ctx = context.applicationContext\n"
    "            app = ctx\n"
    "            // rh495: 暂停状态每次挂载都从落盘读回来（Activity 重建、杀进程重启都不丢）；\n"
    "            // 时钟被往回拨会让暂停变成几十年，超过 30 天一律当无效值清掉。\n"
    "            runCatching {\n"
    "                val stored = prefs(ctx).getLong(K_PAUSED, 0L)\n"
    "                val span = 30L * 24L * 60L * 60L * 1000L\n"
    "                val sane = if (stored > 0L && stored - System.currentTimeMillis() <= span) stored else 0L\n"
    "                synchronized(lock) { pausedUntilMs = sane }\n"
    "            }.onFailure { Log.w(TAG, \"pause load failed: \" + it.message) }\n",
)

# ---- OpsJournal：暂停 API ----
PAUSE_API = (
    "    /** rh495: 暂停截止时刻；已经过点了就返回 0，调用方不用自己判过期。 */\n"
    "    fun pausedUntil(now: Long = System.currentTimeMillis()): Long =\n"
    "        if (pausedUntilMs > now) pausedUntilMs else 0L\n"
    "\n"
    "    fun isPaused(now: Long = System.currentTimeMillis()): Boolean = pausedUntilMs > now\n"
    "\n"
    "    /** rh495: 暂停一段时长（自动同步停，手动\"立即同步\"照旧可用）。 */\n"
    "    fun pauseFor(context: Context, millis: Long) {\n"
    "        if (millis <= 0L) return\n"
    "        val ctx = app ?: context.applicationContext\n"
    "        val until = System.currentTimeMillis() + millis\n"
    "        synchronized(lock) { pausedUntilMs = until }\n"
    "        // 先落盘再记日志：记日志可能失败，但\"暂停\"这件事不能因此丢\n"
    "        runCatching { prefs(ctx).edit().putLong(K_PAUSED, until).apply() }\n"
    "            .onFailure { Log.w(TAG, \"pause persist failed: \" + it.message) }\n"
    "        record(ctx, \"ops\", \"暂停自动同步（\" + durationText(millis) + \"，至 \" + timestampText(until) + \"）\")\n"
    "    }\n"
    "\n"
    "    fun resume(context: Context) {\n"
    "        val ctx = app ?: context.applicationContext\n"
    "        synchronized(lock) { pausedUntilMs = 0L }\n"
    "        runCatching { prefs(ctx).edit().putLong(K_PAUSED, 0L).apply() }\n"
    "            .onFailure { Log.w(TAG, \"resume persist failed: \" + it.message) }\n"
    "        record(ctx, \"ops\", \"恢复自动同步\")\n"
    "    }\n"
    "\n"
    "    /** rh495: 时长说成人话（1 天 / 3 小时 / 25 分钟）。 */\n"
    "    fun durationText(millis: Long): String {\n"
    "        if (millis <= 0L) return \"0 分钟\"\n"
    "        val totalMin = (millis + 59_999L) / 60_000L\n"
    "        val days = totalMin / 1440L\n"
    "        val hours = (totalMin % 1440L) / 60L\n"
    "        val mins = totalMin % 60L\n"
    "        val sb = StringBuilder()\n"
    "        if (days > 0L) sb.append(days).append(\" 天\")\n"
    "        if (hours > 0L) {\n"
    "            if (sb.isNotEmpty()) sb.append(\" \")\n"
    "            sb.append(hours).append(\" 小时\")\n"
    "        }\n"
    "        if (mins > 0L && days == 0L) {\n"
    "            if (sb.isNotEmpty()) sb.append(\" \")\n"
    "            sb.append(mins).append(\" 分钟\")\n"
    "        }\n"
    "        return if (sb.isEmpty()) \"不到 1 分钟\" else sb.toString()\n"
    "    }\n"
    "\n"
)
A["api"] = (
    "    /** 到点才同步，返回远端文件名；未到点/失败返回 null。 */\n",
    PAUSE_API + "    /** 到点才同步，返回远端文件名；未到点/失败返回 null。 */\n",
)

# ---- OpsJournal：到点同步前先看暂停 ----
A["gate"] = (
    "        if (System.currentTimeMillis() < retryAt) return null\n",
    "        // rh495: 用户手动暂停了这一段时间，到点之前一次自动同步都不做\n"
    "        if (isPaused()) return null\n"
    "        if (System.currentTimeMillis() < retryAt) return null\n",
)

# ---- OpsJournal：Snapshot 带上暂停截止时刻 ----
A["snap_field"] = (
    "        val dueIn: Long,\n"
    "        val lastName: String,\n"
    "    )\n",
    "        val dueIn: Long,\n"
    "        val lastName: String,\n"
    "        // rh495: 暂停截止时刻，0 = 未暂停\n"
    "        val pausedUntil: Long,\n"
    "    )\n",
)
A["snap_fill"] = (
    "            lastName = runCatching { prefs(context.applicationContext).getString(K_NAME, \"\").orEmpty() }\n"
    "                .getOrDefault(\"\"),\n"
    "        )\n",
    "            lastName = runCatching { prefs(context.applicationContext).getString(K_NAME, \"\").orEmpty() }\n"
    "                .getOrDefault(\"\"),\n"
    "            pausedUntil = pausedUntil(),\n"
    "        )\n",
)

# ---- 面板：imports ----
A["imp_dialog"] = (
    "import androidx.compose.material3.Card\n",
    "import androidx.compose.material3.AlertDialog\n"
    "import androidx.compose.material3.Card\n",
)
A["imp_btn"] = (
    "import androidx.compose.material3.Text\n",
    "import androidx.compose.material3.Text\n"
    "import androidx.compose.material3.TextButton\n",
)

# ---- 面板：状态位 ----
A["state"] = (
    "    var snap by remember { mutableStateOf<OpsJournal.Snapshot?>(null) }\n",
    "    var snap by remember { mutableStateOf<OpsJournal.Snapshot?>(null) }\n"
    "    // rh495: 选暂停时长的弹窗\n"
    "    var askPause by remember { mutableStateOf(false) }\n",
)

# ---- 面板：pausedUntil 提前声明（"上次同步"那行也要用） ----
A["duein"] = (
    "    val dueIn = s?.dueIn ?: -1L\n",
    "    val dueIn = s?.dueIn ?: -1L\n"
    "    // rh495: 暂停截止时刻（0 = 未暂停）\n"
    "    val pausedUntil = s?.pausedUntil ?: 0L\n",
)

# ---- 面板：暂停时"上次同步"那行不能说"即将同步" ----
A["lastsync"] = (
    "                } else if (dueIn == 0L) {\n",
    "                } else if (pausedUntil > 0L) {\n"
    "                    \"上次同步：${OpsJournal.timestampText(lastSyncAt)}　（自动同步暂停中）\"\n"
    "                } else if (dueIn == 0L) {\n",
)

# ---- 面板：暂停区（放在同步状态文字之前） ----
PAUSE_UI = (
    "            // rh495: 临时暂停自动同步。到点自己恢复，不用手动点。\n"
    "            if (pausedUntil > 0L) {\n"
    "                Text(\n"
    "                    text = \"自动同步已暂停，至 \" + OpsJournal.timestampText(pausedUntil) +\n"
    "                        \"（还剩 \" + OpsJournal.durationText(pausedUntil - System.currentTimeMillis()) + \"）\",\n"
    "                    style = MaterialTheme.typography.bodySmall,\n"
    "                    color = MaterialTheme.colorScheme.error,\n"
    "                )\n"
    "                Text(\n"
    "                    text = \"这段时间不会自动上传；到点后如果还有没传的记录，会立刻补一次。下面的\\\"立即同步\\\"不受暂停影响。\",\n"
    "                    style = MaterialTheme.typography.bodySmall,\n"
    "                    color = MaterialTheme.colorScheme.onSurfaceVariant,\n"
    "                )\n"
    "                OutlinedButton(onClick = {\n"
    "                    OpsJournal.resume(context)\n"
    "                    status = \"已恢复自动同步\"\n"
    "                    // 快照是 suspend，必须在协程里刷，onClick 本身不是 suspend 作用域\n"
    "                    scope.launch {\n"
    "                        runCatching { OpsJournal.snapshot(context, 8) }.onSuccess { snap = it }\n"
    "                    }\n"
    "                }) {\n"
    "                    Text(\"恢复自动同步\")\n"
    "                }\n"
    "            } else {\n"
    "                OutlinedButton(onClick = { askPause = true }) {\n"
    "                    Text(\"暂停自动同步…\")\n"
    "                }\n"
    "            }\n"
)
A["ui"] = (
    "            if (status.isNotEmpty()) {\n",
    PAUSE_UI + "            if (status.isNotEmpty()) {\n",
)

# ---- 面板：时长弹窗 ----
PAUSE_DIALOG = (
    "    if (askPause) {\n"
    "        AlertDialog(\n"
    "            onDismissRequest = { askPause = false },\n"
    "            title = { Text(\"暂停多久\") },\n"
    "            text = {\n"
    "                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {\n"
    "                    listOf(\n"
    "                        \"半小时\" to 30L * 60L * 1000L,\n"
    "                        \"1 小时\" to 60L * 60L * 1000L,\n"
    "                        \"3 小时\" to 3L * 60L * 60L * 1000L,\n"
    "                        \"5 小时\" to 5L * 60L * 60L * 1000L,\n"
    "                        \"1 天\" to 24L * 60L * 60L * 1000L,\n"
    "                    ).forEach { option ->\n"
    "                        TextButton(\n"
    "                            onClick = {\n"
    "                                OpsJournal.pauseFor(context, option.second)\n"
    "                                status = \"已暂停自动同步 \" + option.first\n"
    "                                askPause = false\n"
    "                                scope.launch {\n"
    "                                    runCatching { OpsJournal.snapshot(context, 8) }\n"
    "                                        .onSuccess { snap = it }\n"
    "                                }\n"
    "                            },\n"
    "                            modifier = Modifier.fillMaxWidth(),\n"
    "                        ) {\n"
    "                            Text(option.first, modifier = Modifier.fillMaxWidth())\n"
    "                        }\n"
    "                    }\n"
    "                }\n"
    "            },\n"
    "            confirmButton = {\n"
    "                TextButton(onClick = { askPause = false }) {\n"
    "                    Text(\"取消\")\n"
    "                }\n"
    "            },\n"
    "        )\n"
    "    }\n"
)
A["dialog"] = (
    "                Text(if (syncing) \"同步中…\" else \"立即同步\")\n"
    "            }\n"
    "        }\n"
    "    }\n"
    "}\n",
    "                Text(if (syncing) \"同步中…\" else \"立即同步\")\n"
    "            }\n"
    "        }\n"
    "    }\n"
    "\n"
    + PAUSE_DIALOG
    + "}\n",
)

FILES = {J: ["const", "field", "load", "api", "gate", "snap_field", "snap_fill"],
         C: ["imp_dialog", "imp_btn", "state", "duein", "lastsync", "ui", "dialog"]}


def run():
    abort = False
    for rel, keys in FILES.items():
        full = os.path.join(ROOT, rel)
        with io.open(full, encoding="utf-8") as f:
            text = f.read()
        if "rh495" in text:
            print("SKIP " + rel)
            continue
        # 先全部校验，一处不中就不动文件
        for k in keys:
            old = A[k][0]
            n = text.count(old)
            if n != 1:
                print("ABORT " + rel + " :: " + k + " count=" + str(n))
                abort = True
        if abort:
            continue
        for k in keys:
            old, new = A[k]
            text = text.replace(old, new, 1)
        with io.open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("PATCHED " + rel)
    if abort:
        sys.exit(1)
    print("RESULT:OK rh495")


run()
