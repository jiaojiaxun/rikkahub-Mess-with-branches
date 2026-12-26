#!/usr/bin/env python3
# rhOps476: 三处硬化。
# 1) RouteActivity 对表循环：syncIfDue 万一抛异常，原来整个 while 直接死掉 —— 这一进程内
#    再也不会自动同步（只有重开 Activity 才恢复）。改成单次 try/catch + 放行 CancellationException。
# 2) 面板里失败的 status 可能带 HTTP 响应体（几百字），原来不限行会把卡片撑爆：限 3 行省略。
# 3) 列表加一行说明（最新在上、✓/○ 含义），用户不用猜符号。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACT = "app/src/main/java/me/rerere/rikkahub/RouteActivity.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

ACT_OLD = (
    "        lifecycleScope.launch {\n"
    "            while (true) {\n"
    "                OpsJournal.syncIfDue(this@RouteActivity, settingsStore, rhOpsHttpClient)\n"
    "                delay(60_000L)\n"
    "            }\n"
    "        }"
)
ACT_NEW = (
    "        lifecycleScope.launch {\n"
    "            while (true) {\n"
    "                // rhOps476: 单次失败不能把整个对表循环带走（否则这个进程里再也不自动同步）\n"
    "                try {\n"
    "                    OpsJournal.syncIfDue(this@RouteActivity, settingsStore, rhOpsHttpClient)\n"
    "                } catch (e: kotlinx.coroutines.CancellationException) {\n"
    "                    throw e\n"
    "                } catch (e: Throwable) {\n"
    "                    android.util.Log.w(\"OpsJournal\", \"sync loop: \" + e.message)\n"
    "                }\n"
    "                delay(60_000L)\n"
    "            }\n"
    "        }"
)

CARD_STATUS_OLD = (
    "            if (status.isNotEmpty()) {\n"
    "                Text(\n"
    "                    text = status,\n"
    "                    style = MaterialTheme.typography.bodySmall,\n"
    "                    color = MaterialTheme.colorScheme.primary,\n"
    "                )\n"
    "            }"
)
CARD_STATUS_NEW = (
    "            if (status.isNotEmpty()) {\n"
    "                Text(\n"
    "                    text = status,\n"
    "                    style = MaterialTheme.typography.bodySmall,\n"
    "                    color = MaterialTheme.colorScheme.primary,\n"
    "                    maxLines = 3,\n"
    "                    overflow = TextOverflow.Ellipsis,\n"
    "                )\n"
    "            }"
)

CARD_LIST_OLD = (
    "            } else {\n"
    "                entries.forEach { entry ->"
)
CARD_LIST_NEW = (
    "            } else {\n"
    "                Text(\n"
    "                    text = \"最近记录（最新在上，✓ 已同步 / ○ 待同步）\",\n"
    "                    style = MaterialTheme.typography.labelSmall,\n"
    "                    color = MaterialTheme.colorScheme.onSurfaceVariant,\n"
    "                )\n"
    "                entries.forEach { entry ->"
)

CARD_IMP_OLD = "import androidx.compose.ui.unit.dp\n"
CARD_IMP_NEW = "import androidx.compose.ui.text.style.TextOverflow\nimport androidx.compose.ui.unit.dp\n"


def patch(path, edits, guard):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if guard in text:
        print("SKIP " + path)
        return
    for old, new in edits:
        if old not in text:
            print("ABORT anchor missing in " + path + ": " + repr(old[:60]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + path)


patch(ACT, [(ACT_OLD, ACT_NEW)], "rhOps476")
patch(CARD, [(CARD_IMP_OLD, CARD_IMP_NEW)], "TextOverflow")
patch(CARD, [(CARD_STATUS_OLD, CARD_STATUS_NEW), (CARD_LIST_OLD, CARD_LIST_NEW)], "最近记录（最新在上")
print("RESULT:OK rhOps476")
