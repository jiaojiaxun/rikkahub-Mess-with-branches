#!/usr/bin/env python3
# rhOps471: 操作日志的四个对抗性修复。
# 1) record() 对同类同文案做 2 秒合并（拖滑块会连发几十次设置写入，否则日志瞬间被灌满）。
# 2) trim() 先用 file.length() 卡 512 KB，够了才读文件，去掉"每次写都全文读一遍"。
# 3) isNoiseOnlyChange() 把 backupReminderConfig.lastBackupTime 也算作程序自写，备份完不再凭空开一轮计时。
# 4) syncNow() 加原子闸门：Activity 重建 / 面板按钮 / 到点补同步撞车时只跑一个。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

EDITS = []

EDITS.append((
    "    @Volatile private var retryAt = 0L\n",
    "    @Volatile private var retryAt = 0L\n"
    "    @Volatile private var lastKind = \"\"\n"
    "    @Volatile private var lastDetail = \"\"\n"
    "    @Volatile private var lastAt = 0L\n"
    "\n"
    "    // 同一时刻只允许一次上传：Activity 重建、面板按钮、到点补同步可能撞在一起\n"
    "    private val uploading = java.util.concurrent.atomic.AtomicBoolean(false)\n",
))

EDITS.append((
    "    fun record(context: Context?, kind: String, detail: String) {\n"
    "        if (context != null && app == null) attach(context)\n"
    "        val ctx = app ?: return\n"
    "        val now = System.currentTimeMillis()\n"
    "        val line = buildJsonObject {\n"
    "            put(\"ts\", now)\n"
    "            put(\"kind\", kind)\n"
    "            put(\"detail\", detail.take(120))\n"
    "        }.toString()\n"
    "        synchronized(lock) {\n"
    "            runCatching {\n"
    "                val file = File(ctx.filesDir, FILE)\n"
    "                file.appendText(line + \"\\n\")\n"
    "                trim(file)\n"
    "            }.onFailure { Log.w(TAG, \"record failed: \" + it.message) }\n"
    "            if (pendingSince == 0L) {\n"
    "                pendingSince = now\n"
    "                persist(ctx)\n"
    "            }\n"
    "        }\n"
    "    }",
    "    fun record(context: Context?, kind: String, detail: String) {\n"
    "        if (context != null && app == null) attach(context)\n"
    "        val ctx = app ?: return\n"
    "        val now = System.currentTimeMillis()\n"
    "        val text = detail.take(120)\n"
    "        // 同一类同一句话 2 秒内只记一条：拖滑块会连发几十次设置写入，否则日志瞬间被灌满\n"
    "        val dup = kind == lastKind && text == lastDetail && now - lastAt < 2000L\n"
    "        lastKind = kind\n"
    "        lastDetail = text\n"
    "        lastAt = now\n"
    "        if (!dup) {\n"
    "            val line = buildJsonObject {\n"
    "                put(\"ts\", now)\n"
    "                put(\"kind\", kind)\n"
    "                put(\"detail\", text)\n"
    "            }.toString()\n"
    "            synchronized(lock) {\n"
    "                runCatching {\n"
    "                    val file = File(ctx.filesDir, FILE)\n"
    "                    file.appendText(line + \"\\n\")\n"
    "                    trim(file)\n"
    "                }.onFailure { Log.w(TAG, \"record failed: \" + it.message) }\n"
    "            }\n"
    "        }\n"
    "        if (pendingSince == 0L) {\n"
    "            synchronized(lock) {\n"
    "                if (pendingSince == 0L) {\n"
    "                    pendingSince = now\n"
    "                    persist(ctx)\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "    }",
))

EDITS.append((
    "    fun isNoiseOnlyChange(before: Settings, after: Settings): Boolean =\n"
    "        before.copy(launchCount = 0, providerLastUsedAt = emptyMap()) ==\n"
    "            after.copy(launchCount = 0, providerLastUsedAt = emptyMap())",
    "    fun isNoiseOnlyChange(before: Settings, after: Settings): Boolean {\n"
    "        // 备份时间戳也是程序自己写的，跟着 lastBackupTime 变不该算一次操作\n"
    "        val a = before.copy(\n"
    "            launchCount = 0,\n"
    "            providerLastUsedAt = emptyMap(),\n"
    "            backupReminderConfig = before.backupReminderConfig.copy(lastBackupTime = 0L),\n"
    "        )\n"
    "        val b = after.copy(\n"
    "            launchCount = 0,\n"
    "            providerLastUsedAt = emptyMap(),\n"
    "            backupReminderConfig = after.backupReminderConfig.copy(lastBackupTime = 0L),\n"
    "        )\n"
    "        return a == b\n"
    "    }",
))

EDITS.append((
    "    ): Result<String> = withContext(Dispatchers.IO) {\n"
    "        runCatching {\n"
    "            attach(context)",
    "    ): Result<String> = withContext(Dispatchers.IO) {\n"
    "        if (!uploading.compareAndSet(false, true)) {\n"
    "            return@withContext Result.failure(IllegalStateException(\"同步已在进行中\"))\n"
    "        }\n"
    "        try {\n"
    "        runCatching {\n"
    "            attach(context)",
))

EDITS.append((
    "            Log.i(TAG, \"synced \" + name + \" (\" + payload.length + \" bytes)\")\n"
    "            name\n"
    "        }\n"
    "    }",
    "            Log.i(TAG, \"synced \" + name + \" (\" + payload.length + \" bytes)\")\n"
    "            name\n"
    "        }\n"
    "        } finally {\n"
    "            uploading.set(false)\n"
    "        }\n"
    "    }",
))

EDITS.append((
    "    private fun trim(file: File) {\n"
    "        val lines = file.readLines()\n"
    "        if (lines.size <= MAX) return",
    "    private fun trim(file: File) {\n"
    "        // 便宜的体积判断：没到 512 KB 就不读文件，避免每次写都全文扫一遍\n"
    "        if (file.length() < 512L * 1024L) return\n"
    "        val lines = file.readLines()\n"
    "        if (lines.size <= MAX) return",
))

path = os.path.join(ROOT, JOURNAL)
with io.open(path, encoding="utf-8") as f:
    text = f.read()

if "private val uploading = java.util.concurrent.atomic.AtomicBoolean(false)" in text:
    print("SKIP " + JOURNAL + " already has rhOps471")
    print("RESULT:OK rhOps471")
    sys.exit(0)

for old, new in EDITS:
    if old not in text:
        print("ABORT anchor missing: " + repr(old[:70]))
        sys.exit(1)
    text = text.replace(old, new, 1)

for bad in ("detail.take(120))\n            }.toString()", "val line = buildJsonObject {\n            put("):
    if bad in text:
        print("ABORT old record body survived")
        sys.exit(1)

with io.open(path, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("PATCHED " + JOURNAL)
print("RESULT:OK rhOps471")
