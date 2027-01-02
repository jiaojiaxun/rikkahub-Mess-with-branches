# -*- coding: utf-8 -*-
# rh540-a3（3/6）：第 3 部分——拉取、到点自动拉、完整手动同步。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
JOURNAL = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt")

K3 = """     * rh540: 把云端“比自己最后一次操作更新”的小包拉回来。只并进本机那份只读记录，
     * 操作条目本身不回传，所以两台设备之间不会互相反弹。
     */
    suspend fun pullRemote(
        context: Context,
        settingsStore: SettingsStore,
        httpClient: HttpClient,
    ): Result<PullOutcome> = withContext(Dispatchers.IO) {
        runCatching {
            attach(context)
            val ctx = app ?: context.applicationContext
            val config = settingsStore.settingsFlow.value.webDavConfig
            if (config.url.isBlank()) error("WebDAV 地址为空，请先在备份页填写")
            val client = WebDavClient(config, httpClient)
            client.ensureCollectionExists().getOrThrow()
            client.ensureCollectionExists(OPS_DIR).getOrThrow()
            val listed = client.list(OPS_DIR).getOrThrow()
                .filter { !it.isCollection && nameTime(it.displayName) > 0L }
                .sortedByDescending { nameTime(it.displayName) }
            val deleted = pruneRemote(client, listed)
            Log.i(TAG540, "rhSync540-pull listed " + listed.size + " deleted " + deleted)
            val state = prefs(ctx)
            val pulledAt = state.getLong(K_REMOTE_AT, 0L)
            val ownName = state.getString(K_NAME, "").orEmpty()
            val localLastOp = entries(ctx, READ_ALL).firstOrNull()?.ts ?: 0L
            val todo = listed.filter {
                nameTime(it.displayName) > pulledAt && it.displayName != ownName
            }
            var pulled = 0
            var empty = 0
            var newOps = 0
            var newConvs = 0
            var watermark = pulledAt
            var lastName = state.getString(K_REMOTE_NAME, "").orEmpty()
            val temp = File(ctx.cacheDir, "ops_pull_540.json")
            todo.take(80).forEach { res ->
                val ts = nameTime(res.displayName)
                if (res.contentLength > REMOTE_MAX_BYTES) {
                    Log.w(TAG540, "skip oversized " + res.displayName)
                    watermark = maxOf(watermark, ts)
                    return@forEach
                }
                val done = runCatching {
                    temp.delete()
                    client.downloadToFile(OPS_DIR + "/" + res.displayName, temp).getOrThrow()
                    val obj = json.parseToJsonElement(temp.readText()).jsonObject
                    val ops = obj["ops"] as? JsonArray ?: JsonArray(emptyList())
                    val lines = ArrayList<String>(ops.size)
                    ops.forEach { opEl ->
                        val op = opEl as? JsonObject ?: return@forEach
                        val opTs = op["ts"]?.jsonPrimitive?.content?.toLongOrNull()
                            ?: return@forEach
                        if (opTs <= localLastOp) return@forEach
                        lines.add(
                            buildJsonObject {
                                put("ts", opTs)
                                put("kind", op["kind"]?.jsonPrimitive?.content ?: "op")
                                put("detail", op["detail"]?.jsonPrimitive?.content ?: "")
                                put("from", res.displayName)
                            }.toString()
                        )
                    }
                    if (lines.isNotEmpty()) {
                        val file = File(ctx.filesDir, REMOTE_FILE)
                        val builder = StringBuilder()
                        lines.forEach { builder.append(it).append(10.toChar()) }
                        file.appendText(builder.toString())
                        trimRemote(file)
                        newOps += lines.size
                    }
                    val convs = obj["conversations"] as? JsonArray
                    if (convs != null && convs.isNotEmpty()) {
                        newConvs += mergeRemoteConversations(convs, settingsStore)
                    }
                    pulled += 1
                    if (lines.isEmpty() && (convs == null || convs.isEmpty())) empty += 1
                    true
                }.getOrElse { e ->
                    Log.w(TAG540, "pull failed: " + res.displayName + " " + e.message)
                    false
                }
                temp.delete()
                if (done) {
                    watermark = maxOf(watermark, ts)
                    lastName = res.displayName
                }
            }
            synchronized(lock) {
                state.edit()
                    .putLong(K_REMOTE_AT, watermark)
                    .putString(K_REMOTE_NAME, lastName)
                    .putLong(K_REMOTE_OPS, state.getLong(K_REMOTE_OPS, 0L) + newOps)
                    .apply()
            }
            Log.i(TAG540, "rhSync540-pull ops=" + newOps + " convs=" + newConvs)
            PullOutcome(
                pulled = pulled,
                empty = empty,
                ops = newOps,
                convs = newConvs,
                deleted = deleted,
            )
        }
    }

    /** rh540: 到点自动拉一次（只在手动模式下由 syncIfDue 调用），10 分钟内不重复。 */
    suspend fun autoPull(
        context: Context,
        settingsStore: SettingsStore,
        httpClient: HttpClient,
    ): String? {
        val now = System.currentTimeMillis()
        if (now - lastAutoPullAt < AUTO_PULL_GAP) return null
        if (settingsStore.settingsFlow.value.webDavConfig.url.isBlank()) return null
        lastAutoPullAt = now
        return pullRemote(context, settingsStore, httpClient).fold(
            onSuccess = { it.text() },
            onFailure = { e ->
                Log.w(TAG540, "auto pull failed: " + e.message)
                null
            },
        )
    }

    /** rh540: 完整手动同步：先上传待同步的操作，再清理过期包，最后把云端新的拉回来。 */
    suspend fun syncAll(
        context: Context,
        settingsStore: SettingsStore,
        httpClient: HttpClient,
    ): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            val uploadText = runCatching { syncNow(context, settingsStore, httpClient).getOrThrow() }
                .fold(
                    onSuccess = { "已上传 " + it },
                    onFailure = { e ->
                        val msg = e.message ?: "未知错误"
                        if (msg.contains("没有待同步")) "没有待上传的操作" else "上传失败：" + msg
                    },
                )
            val pullText = pullRemote(context, settingsStore, httpClient).fold(
                onSuccess = { it.text() },
                onFailure = { "拉取失败：" + (it.message ?: "未知错误") },
            )
            uploadText + "；" + pullText
        }
    }
    // ===================== rhSync540 结束 ====================="""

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
    if "rhSync540-a2-anchor" not in text:
        print("rh540-a3: 没有哨兵行，跳过")
        return 0
    lines = text.split(NL)
    at = index_of(lines, SENTINEL)
    if at < 0:
        print("rh540-a3: 找不到哨兵行")
        return 1
    lines = lines[:at] + block(K3) + lines[at + 1 :]
    write(JOURNAL, NL.join(lines))
    print("rh540-a3: OpsJournal 第 3 段已插入")
    return 0

if __name__ == "__main__":
    sys.exit(main())
