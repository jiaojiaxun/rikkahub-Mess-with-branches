# -*- coding: utf-8 -*-
# rh540-c（5/6）：同步助手面板改成手动口径，加"来自其他设备"与两个按钮。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
CARD = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt")

CD = """                text = if (lastSyncAt <= 0L) {
                    "上次上传：还没有上传过"
                } else {
                    "上次上传：${OpsJournal.timestampText(lastSyncAt)}"
                },"""

PAUSE = """            // rh540: 自动上传已经关掉，暂停/恢复这套按钮没有意义了，换一行说明。
            Text(
                text = "自动上传已关闭：只能手动点下面的按钮。到点那次自动只做一件事——把云端比你新的操作拉回来。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )"""

REMOTE_UI = """            // rh540: 云端那一侧的情况
            if (remotePulledAt > 0L || remoteName.isNotEmpty()) {
                Text(
                    text = if (remotePulledAt > 0L) {
                        "云端拉取：截至 ${OpsJournal.timestampText(remotePulledAt)}，累计并入 $remoteOps 条操作"
                    } else {
                        "云端拉取：还没有拉过"
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (remoteName.isNotEmpty()) {
                    Text(
                        text = "上次拉到的包：$remoteName",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            if (remoteEntries.isNotEmpty()) {
                Text(
                    text = "来自其他设备的记录（最新在上，只显示不重传）",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                remoteEntries.take(4).forEach { entry ->
                    Text(
                        text = "${OpsJournal.timestampText(entry.ts)}　${entry.detail}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(
                    onClick = {
                        if (!syncing) {
                            syncing = true
                            status = "正在同步…"
                            scope.launch {
                                val result = OpsJournal.syncAll(context, settingsStore, httpClient)
                                status = result.fold(
                                    onSuccess = { "同步完成：$it" },
                                    onFailure = { "同步失败：" + (it.message ?: "未知错误") },
                                )
                                syncing = false
                                runCatching { OpsJournal.snapshot(context, 8) }
                                    .onSuccess { snap = it }
                                    .onFailure { android.util.Log.w("OpsJournal", "refresh: " + it.message) }
                            }
                        }
                    },
                    enabled = !syncing,
                ) {
                    Text(if (syncing) "同步中…" else "同步一次")
                }
                OutlinedButton(
                    onClick = {
                        if (!syncing) {
                            syncing = true
                            status = "正在从云端拉取…"
                            scope.launch {
                                val result = OpsJournal.pullRemote(context, settingsStore, httpClient)
                                status = result.fold(
                                    onSuccess = { it.text() },
                                    onFailure = { "拉取失败：" + (it.message ?: "未知错误") },
                                )
                                syncing = false
                                runCatching { OpsJournal.snapshot(context, 8) }
                                    .onSuccess { snap = it }
                                    .onFailure { android.util.Log.w("OpsJournal", "refresh: " + it.message) }
                            }
                        }
                    },
                    enabled = !syncing,
                ) {
                    Text("只拉取")
                }
            }"""

VALS = """    // rh540: 云端那一侧
    val remotePulledAt = s?.remotePulledAt ?: 0L
    val remoteName = s?.remotePulledName.orEmpty()
    val remoteOps = s?.remotePulledOps ?: 0L
    val remoteEntries = s?.remoteEntries ?: emptyList()"""

PULL = """        // rh540: 打开面板先自动拉一次（内部有 10 分钟节流）
        runCatching { OpsJournal.autoPull(context, settingsStore, httpClient) }"""

INTRO_OLD = "这一轮从第一次操作起满 30 分钟同步一次，只传这份操作日志（几 KB）。"
INTRO_NEW = "上传已改成手动：只有你点下面的按钮才会传；自动那边只做一件事——把云端比你新的操作拉回来。"


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def index_of(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    return -1


def block(text):
    return text.split(NL)


def main():
    text = read(CARD)
    if "rh540" in text:
        print("rh540-c: 已打过，跳过")
        return 0
    lines = text.split(NL)

    hit = False
    for i, line in enumerate(lines):
        if INTRO_OLD in line:
            lines[i] = line.replace(INTRO_OLD, INTRO_NEW)
            hit = True
            break
    if not hit:
        print("rh540-c: 说明文案锚点没找到（继续，不致命）")

    start = index_of(lines, "                text = if (lastSyncAt <= 0L) {")
    if start < 0:
        print("rh540-c: 找不到上次同步文案")
        return 1
    end = index_of(lines, "                style = MaterialTheme.typography.bodySmall,", start)
    if end < 0:
        print("rh540-c: 找不到上次同步文案收尾")
        return 1
    lines = lines[:start] + block(CD) + lines[end:]

    pause_at = index_of(lines, "// rh495: 临时暂停自动同步。到点自己恢复，不用手动点。")
    status_at = index_of(lines, "if (status.isNotEmpty()) {", pause_at if pause_at > 0 else 0)
    if pause_at < 0 or status_at < 0:
        print("rh540-c: 找不到暂停区块")
        return 1
    lines = lines[:pause_at] + block(PAUSE) + lines[status_at:]

    text_line = index_of(lines, 'Text(if (syncing) "同步中…" else "立即同步")')
    if text_line < 0:
        print("rh540-c: 找不到立即同步按钮")
        return 1
    btn_start = text_line
    for i in range(text_line, -1, -1):
        if lines[i].strip() == "OutlinedButton(":
            btn_start = i
            break
    btn_end = text_line + 2  # 连它自己的收尾花括号一起换掉（新块自带 Row 的收尾）
    lines = lines[:btn_start] + block(REMOTE_UI) + lines[btn_end:]

    val_at = index_of(lines, "val convSyncedCount = s?.convSyncedCount ?: 0L")
    if val_at < 0:
        print("rh540-c: 找不到 snapshot 取值行")
        return 1
    lines = lines[: val_at + 1] + block(VALS) + lines[val_at + 1 :]

    attach_at = index_of(lines, "        OpsJournal.attach(context)")
    if attach_at < 0:
        print("rh540-c: 找不到 attach 调用")
        return 1
    lines = lines[: attach_at + 1] + block(PULL) + lines[attach_at + 1 :]
    write(CARD, NL.join(lines))
    print("rh540-c: 面板已改")
    return 0

if __name__ == "__main__":
    sys.exit(main())
