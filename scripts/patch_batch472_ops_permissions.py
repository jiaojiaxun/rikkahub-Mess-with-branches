#!/usr/bin/env python3
# rhOps472: 补三个真缺口。
# 1) "开关某个助手的权限"其实写在 ToolApprovalPreferences（独立 DataStore），不经过 SettingsStore，
#    只挂设置写盘是抓不到的：这里把 6 个写入点都记上。
# 2) syncNow 只读最新 400 条，而 trim 按体积懒触发，文件可能有 600+ 行：同步读窗口放大到 4096，
#    trim 阈值降到 96 KB，保证"还没上传的老条目"不会因为读窗口太小被当成已同步。
# 3) attach()/record() 全部自防：纯 JVM 单测里 Context 是 stub，抛异常不能污染设置写入与 ToolApproval 路径。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
APPROVAL = "app/src/main/java/me/rerere/rikkahub/data/preferences/ToolApprovalPreferences.kt"

OLD_ATTACH = (
    "    fun attach(context: Context) {\n"
    "        val ctx = context.applicationContext\n"
    "        app = ctx\n"
    "        synchronized(lock) {\n"
    "            if (pendingSince == 0L && lastSyncAt == 0L) {\n"
    "                val p = prefs(ctx)\n"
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
NEW_ATTACH = (
    "    fun attach(context: Context) {\n"
    "        // 全程自防：纯 JVM 单测里 Context 是 stub，这里抛异常不能把调用方带走\n"
    "        runCatching {\n"
    "            val ctx = context.applicationContext\n"
    "            app = ctx\n"
    "            synchronized(lock) {\n"
    "                if (pendingSince == 0L && lastSyncAt == 0L) {\n"
    "                    val p = prefs(ctx)\n"
    "                    pendingSince = p.getLong(K_PENDING, 0L)\n"
    "                    lastSyncAt = p.getLong(K_LAST, 0L)\n"
    "                }\n"
    "                // 对账：进程在\"写日志\"与\"落盘起点\"之间被杀时，这里把这一轮补起来\n"
    "                if (pendingSince == 0L) {\n"
    "                    val fresh = entries(ctx, 4096).filter { it.ts > lastSyncAt }\n"
    "                    val oldest = fresh.lastOrNull()?.ts ?: 0L\n"
    "                    if (oldest > 0L) {\n"
    "                        pendingSince = oldest\n"
    "                        persist(ctx)\n"
    "                    }\n"
    "                }\n"
    "            }\n"
    "        }.onFailure { Log.w(TAG, \"attach failed: \" + it.message) }\n"
    "    }"
)

JOURNAL_EDITS = [
    (OLD_ATTACH, NEW_ATTACH),
    (
        "        if (context != null && app == null) attach(context)",
        "        if (context != null && app == null) runCatching { attach(context) }",
    ),
    (
        "            val cutoff = System.currentTimeMillis()\n"
        "            val all = entries(context)",
        "            val cutoff = System.currentTimeMillis()\n"
        "            val all = entries(context, 4096)",
    ),
    (
        "                pendingSince = entries(context).lastOrNull { it.ts > cutoff }?.ts ?: 0L",
        "                pendingSince = entries(context, 4096).lastOrNull { it.ts > cutoff }?.ts ?: 0L",
    ),
    (
        "        if (file.length() < 512L * 1024L) return",
        "        if (file.length() < 96L * 1024L) return",
    ),
]

APPROVAL_EDITS = [
    (
        "        store.edit { it[K_MCP_SERVER_ALWAYS] = (it[K_MCP_SERVER_ALWAYS].orEmpty()) + serverKey }",
        "        store.edit { it[K_MCP_SERVER_ALWAYS] = (it[K_MCP_SERVER_ALWAYS].orEmpty()) + serverKey }\n"
        "        OpsJournal.record(context, \"permission\", \"始终允许 MCP 服务：\" + serverKey)",
    ),
    (
        "        store.edit { it[K_MCP_SERVER_ALWAYS] = (it[K_MCP_SERVER_ALWAYS].orEmpty()) - serverKey }",
        "        store.edit { it[K_MCP_SERVER_ALWAYS] = (it[K_MCP_SERVER_ALWAYS].orEmpty()) - serverKey }\n"
        "        OpsJournal.record(context, \"permission\", \"撤销 MCP 服务始终允许：\" + serverKey)",
    ),
    (
        "        store.edit { it[K_GLOBAL_YOLO] = enabled }",
        "        store.edit { it[K_GLOBAL_YOLO] = enabled }\n"
        "        OpsJournal.record(\n"
        "            context,\n"
        "            \"permission\",\n"
        "            if (enabled) \"开启全局自动批准（YOLO）\" else \"关闭全局自动批准（YOLO）\"\n"
        "        )",
    ),
    (
        "        store.edit { it[K_ALWAYS_ALLOW] = (it[K_ALWAYS_ALLOW].orEmpty()) + toolName }",
        "        store.edit { it[K_ALWAYS_ALLOW] = (it[K_ALWAYS_ALLOW].orEmpty()) + toolName }\n"
        "        OpsJournal.record(context, \"permission\", \"允许工具始终通过：\" + toolName)",
    ),
    (
        "        store.edit { it[K_ALWAYS_ALLOW] = (it[K_ALWAYS_ALLOW].orEmpty()) - toolName }",
        "        store.edit { it[K_ALWAYS_ALLOW] = (it[K_ALWAYS_ALLOW].orEmpty()) - toolName }\n"
        "        OpsJournal.record(context, \"permission\", \"撤销工具始终通过：\" + toolName)",
    ),
    (
        "        store.edit { it.remove(K_ALWAYS_ALLOW) }",
        "        store.edit { it.remove(K_ALWAYS_ALLOW) }\n"
        "        OpsJournal.record(context, \"permission\", \"清空所有工具授权\")",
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


def need_import(path, line):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if line in text:
        print("SKIP import " + path)
        return
    lines = text.split("\n")
    last = -1
    for i, cur in enumerate(lines):
        if cur.startswith("import "):
            last = i
    if last < 0:
        print("ABORT no import block in " + path)
        sys.exit(1)
    lines.insert(last + 1, line)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("IMPORT " + path)


patch(JOURNAL, JOURNAL_EDITS, "val all = entries(context, 4096)")
need_import(APPROVAL, "import me.rerere.rikkahub.data.ops.OpsJournal")
patch(APPROVAL, APPROVAL_EDITS, "\"清空所有工具授权\"")
print("RESULT:OK rhOps472")
