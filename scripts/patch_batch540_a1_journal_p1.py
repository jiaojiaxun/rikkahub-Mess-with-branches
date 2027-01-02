# -*- coding: utf-8 -*-
# rh540-a1（1/6）：同步助手手动化那一大段代码的第 1 部分（常量 + 时间解析 + 结果类型 +
# 只读记录 + 过期清理）。零反斜杠，MCP 粘贴不会吃掉字符。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
JOURNAL = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt")

K1 = """    // ===================== rhSync540 开始 =====================
    // 用户要的三件事：① 自动上传关掉，只能手动传；② 云端超过一个月的小包自动删；
    // ③ 云端有“比自己最后一次操作还新”的操作，就拉回来落到本机。

    private const val TAG540 = "rhSync540"
    /** rh540: 手动闸。为 true 时 syncIfDue 一次上传都不做，只做到点的自动拉取。 */
    const val MANUAL_ONLY = true

    private const val REMOTE_FILE = "ops_remote.jsonl"
    private const val REMOTE_MAX = 400
    private const val KEEP_DAYS = 30L
    private const val OPS_DIR = "ops"
    private const val REMOTE_MAX_BYTES = 32L * 1024L * 1024L
    private const val AUTO_PULL_GAP = 10L * 60L * 1000L
    private const val K_REMOTE_AT = "remote_pulled_at"
    private const val K_REMOTE_NAME = "remote_pulled_name"
    private const val K_REMOTE_OPS = "remote_pulled_ops"

    @Volatile private var lastAutoPullAt = 0L

    /** rh540: 从 ops-yyyyMMdd-HHmmss.json 抠出时间；不是我们的命名就返回 0（不认的一律不删）。 */
    private fun nameTime(name: String): Long {
        val base = name.substringAfterLast('/')
        if (!base.startsWith("ops-") || !base.endsWith(".json")) return 0L
        val core = base.removePrefix("ops-").removeSuffix(".json")
        val digits = core.replace("-", "")
        if (digits.length != 14 || !digits.all { it.isDigit() }) return 0L
        return runCatching {
            java.time.LocalDateTime.of(
                digits.substring(0, 4).toInt(),
                digits.substring(4, 6).toInt(),
                digits.substring(6, 8).toInt(),
                digits.substring(8, 10).toInt(),
                digits.substring(10, 12).toInt(),
                digits.substring(12, 14).toInt(),
            ).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        }.getOrDefault(0L)
    }

    /** rh540: 一次拉取的结果，面板上直接说人话。 */
    data class PullOutcome(
        val pulled: Int,
        val empty: Int,
        val ops: Int,
        val convs: Int,
        val deleted: Int,
    ) {
        fun text(): String {
            val head = if (pulled == 0) {
                "云端没有比你新的包"
            } else {
                "拉到 " + pulled + " 个包：新操作 " + ops + " 条、补进会话 " + convs + " 条"
            }
            val tail = if (deleted > 0) "，顺手删了 " + deleted + " 个过期包" else ""
            return head + tail
        }
    }

    /** rh540: 本机“来自其他设备”的记录。单独一个文件，只读不回传，绝不会再传上去。 */
    fun remoteEntries(context: Context, limit: Int = 8): List<Entry> {
        val ctx = app ?: context.applicationContext
        val file = File(ctx.filesDir, REMOTE_FILE)
        if (!file.exists()) return emptyList()
        val out = ArrayList<Entry>()
        runCatching { file.readLines() }.getOrNull()?.forEach { raw ->
            val line = raw.trim()
            if (line.isEmpty()) return@forEach
            val obj = runCatching { json.parseToJsonElement(line).jsonObject }.getOrNull()
                ?: return@forEach
            val ts = obj["ts"]?.jsonPrimitive?.content?.toLongOrNull() ?: return@forEach
            out.add(
                Entry(
                    ts = ts,
                    kind = obj["kind"]?.jsonPrimitive?.content ?: "op",
                    detail = obj["detail"]?.jsonPrimitive?.content ?: "",
                )
            )
        }
        out.sortByDescending { it.ts }
        return if (out.size > limit) ArrayList(out.subList(0, limit)) else out
    }

    private fun trimRemote(file: File) {
        runCatching {
            val lines = file.readLines()
            if (lines.size <= REMOTE_MAX) return@runCatching
            val kept = lines.subList(lines.size - REMOTE_MAX, lines.size)
            val sep = 10.toChar().toString()
            val temp = File(file.parentFile, file.name + ".tmp")
            temp.writeText(kept.joinToString(sep))
            if (!temp.renameTo(file)) {
                file.writeText(kept.joinToString(sep))
                temp.delete()
            }
        }.onFailure { Log.w(TAG540, "trim remote: " + it.message) }
    }

    /**
     * rh540: 云端过期清理。只删我们自己命名的 ops-*.json，而且永远留下最新的那一个——
     * 免得“全都超过一个月”时把云端清空。
     */
    private suspend fun pruneRemote(
        client: WebDavClient,
        list: List<me.rerere.rikkahub.data.sync.webdav.WebDavResourceInfo>,
    ): Int {
        Log.i(TAG540, "rhSync540-prune listed " + list.size)
        val cutoff = System.currentTimeMillis() - KEEP_DAYS * 24L * 60L * 60L * 1000L
        var deleted = 0
        list.forEachIndexed { index, res ->
            if (index == 0) return@forEachIndexed
            val ts = nameTime(res.displayName)
            if (ts <= 0L || ts >= cutoff) return@forEachIndexed
            runCatching { client.delete(OPS_DIR + "/" + res.displayName).getOrThrow() }
                .onSuccess {
                    deleted += 1
                    Log.i(TAG540, "rhSync540-prune deleted " + res.displayName)
                }
                .onFailure { Log.w(TAG540, "prune failed: " + res.displayName + " " + it.message) }
        }
        return deleted
    }"""

SENTINEL = "    // rhSync540-a2-anchor"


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
    text = read(JOURNAL)
    if "rhSync540" in text:
        print("rh540-a1: 已打过，跳过")
        return 0
    lines = text.split(NL)
    anchor = index_of(lines, "    fun timestampText(ts: Long): String =")
    if anchor < 0:
        print("rh540-a1: 找不到 timestampText 锚点")
        return 1
    payload = block(K1) + [SENTINEL, ""]
    lines = lines[:anchor] + [""] + payload + lines[anchor:]
    write(JOURNAL, NL.join(lines))
    print("rh540-a1: OpsJournal 第 1 段已插入")
    return 0

if __name__ == "__main__":
    sys.exit(main())
