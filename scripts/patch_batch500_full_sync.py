#!/usr/bin/env python3
# rh500: 同步助手把"对话内容本身"一起传——不是只传一行"发送了一条消息"的记录，
#  也不是每次把整库打成几十 MB 的备份包，而是按增量传：上次同步之后
#  有变化的会话，带上它的消息正文，单轮有体积上限，剩下的下一轮接着传。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
C = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"
D = "app/src/main/java/me/rerere/rikkahub/data/db/dao/ConversationDAO.kt"
W = "app/src/main/assets/whats_new.md"


def patch(path, pairs):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rh500" in text:
        print("SKIP " + path)
        return
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            print("ABORT " + path + " :: anchor count=" + str(n) + " :: " + old.strip().splitlines()[0][:60])
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + path)


# ---------------- 1) DAO：按 update_at 取"上次之后有变化"的会话头 ----------------
DAO_ANCHOR = '''    @Query("SELECT id, assistant_id as assistantId, title, is_pinned as isPinned, create_at as createAt, update_at as updateAt, folder_id as folderId FROM conversationentity WHERE assistant_id = :assistantId AND parent_chat_id = '' ORDER BY is_pinned DESC, update_at DESC")'''

DAO_NEW = '''    /**
     * rh500: 同步助手用——只取"上次同步之后有变化的会话头"，不把整库拉进内存。
     * 按 update_at 升序，配合单轮体积上限一条条往里装，装到上限就停，
     * 水位只推进到真正装进去的那条，剩下的下一轮继续，不会漏。
     */
    @Query("SELECT id, assistant_id as assistantId, title, update_at as updateAt FROM conversationentity WHERE update_at > :since OR (update_at = :since AND id > :sinceId) ORDER BY update_at ASC, id ASC LIMIT :limit")
    suspend fun getChangedSince(since: Long, sinceId: String, limit: Int = 200): List<ConversationChangeRow>

''' + DAO_ANCHOR

DAO_ROW = '''@Dao
interface ConversationDAO {'''

DAO_ROW_NEW = '''/** rh500: 增量同步用的会话头（只要 id / 标题 / 助手 / 更新时间）。 */
data class ConversationChangeRow(
    val id: String,
    val assistantId: String,
    val title: String,
    val updateAt: Long,
)

@Dao
interface ConversationDAO {'''

patch(D, [(DAO_ROW, DAO_ROW_NEW), (DAO_ANCHOR, DAO_NEW)])

# ---------------- 2) OpsJournal ----------------
P1 = ('''    private const val K_NAME = "last_sync_name"''',
      '''    private const val K_NAME = "last_sync_name"
    // rh500: 对话内容的同步水位与累计条数（只按"真的传出去的那条会话"推进）
    private const val K_CONV_AT = "convs_synced_at"
    private const val K_CONV_COUNT = "convs_synced_count"
    // rh500: 单轮对话内容的体积上限（一轮最多带这么多正文，剩下的下一轮接着传）
    private const val MAX_CONV_BYTES = 3L * 1024L * 1024L
    // rh500: 单个会话的正文上限，超了只带最后 40 条消息（正常会话碰不到）
    private const val MAX_CONV_ONE_BYTES = 1024L * 1024L
    // rh500: 水位第二半——同一毫秒内按会话 id 继续往后取（批量导入时会话时间会完全相同）
    private const val K_CONV_ID = "convs_synced_id"''')

P2 = ('''    @Volatile private var pausedUntilMs = 0L''',
      '''    @Volatile private var pausedUntilMs = 0L
    // rh500: 对话内容同步到哪了（会话 updateAt 水位）与累计传了多少条会话
    @Volatile private var convSyncedAt = 0L
    @Volatile private var convSyncedCount = 0L
    // rh500: 同一毫秒里的续取位置（会话 id）
    @Volatile private var convSyncedId = ""''')

P3 = ('''                if (pendingSince == 0L && lastSyncAt == 0L) {
                    val p = prefs(ctx)
                    pendingSince = p.getLong(K_PENDING, 0L)
                    lastSyncAt = p.getLong(K_LAST, 0L)
                }''',
      '''                if (pendingSince == 0L && lastSyncAt == 0L) {
                    val p = prefs(ctx)
                    pendingSince = p.getLong(K_PENDING, 0L)
                    lastSyncAt = p.getLong(K_LAST, 0L)
                }
                // rh500: 对话水位每次挂载都读回来，杀进程重启不会从头再传一遍
                if (convSyncedAt == 0L || convSyncedCount == 0L) {
                    val p = prefs(ctx)
                    val at = p.getLong(K_CONV_AT, 0L)
                    if (at > 0L && at <= System.currentTimeMillis()) convSyncedAt = at
                    val cnt = p.getLong(K_CONV_COUNT, 0L)
                    if (cnt > 0L) convSyncedCount = cnt
                    convSyncedId = p.getString(K_CONV_ID, "") ?: ""
                }''')

P4 = ('''        // rh495: 暂停截止时刻，0 = 未暂停
        val pausedUntil: Long,
    )''',
      '''        // rh495: 暂停截止时刻，0 = 未暂停
        val pausedUntil: Long,
        // rh500: 对话内容同步到哪（0 = 还没同步过），一共传过多少条会话
        val convSyncedAt: Long,
        val convSyncedCount: Long,
    )''')

P5 = ('''            pausedUntil = pausedUntil(),
        )''',
      '''            pausedUntil = pausedUntil(),
            convSyncedAt = convSyncedAt,
            convSyncedCount = convSyncedCount,
        )''')

P6 = ('''                val windowStart = if (pendingSince > 0L) pendingSince else todo.last().ts''',
      '''                val windowStart = if (pendingSince > 0L) pendingSince else todo.last().ts
                // rh500: 这一轮一起传出去的对话内容（增量：上次同步之后有变化的会话）
                val conv = runCatching { collectConversations(convSyncedAt, convSyncedId) }
                    .getOrElse { e ->
                        Log.w(TAG, "collect conversations failed: " + e.message)
                        ConvBundle(JsonArray(emptyList()), 0, 0, convSyncedAt, convSyncedId, 0)
                    }''')

P7 = ('''                    put("count", todo.size)''',
      '''                    put("count", todo.size)
                    // rh500: 不只是"做了什么"，这一轮的对话正文也在包里
                    put("convCount", conv.conversations)
                    put("messageCount", conv.messages)
                    put("convSkipped", conv.skipped)
                    put("conversations", conv.nodes)''')

P8 = ('''                    prefs(context.applicationContext).edit().putString(K_NAME, name).apply()''',
      '''                    // rh500: 对话水位只推进到"真的传出去的那条会话"，不跟时钟走；
                    // 单轮装不下时这里停在边界上，下一轮从边界继续，一条都不会漏。
                    if (conv.conversations > 0) {
                        convSyncedAt = maxOf(convSyncedAt, conv.lastUpdateAt)
                        convSyncedId = conv.lastId
                        convSyncedCount += conv.conversations
                        prefs(context.applicationContext).edit()
                            .putLong(K_CONV_AT, convSyncedAt)
                            .putString(K_CONV_ID, convSyncedId)
                            .putLong(K_CONV_COUNT, convSyncedCount)
                            .apply()
                    }
                    prefs(context.applicationContext).edit().putString(K_NAME, name).apply()''')

P9 = ('''    fun timestampText(ts: Long): String =''',
      '''    /** rh500: 一轮要带出去的对话内容。 */
    private data class ConvBundle(
        val nodes: JsonArray,
        val conversations: Int,
        val messages: Int,
        val lastUpdateAt: Long,
        val lastId: String,
        val skipped: Int,
    )

    /**
     * rh500: 单个会话正文超上限时只留最后 40 条消息。
     * 消息列本来就是 JSON 数组（List<UIMessage>），这里按 JSON 解析后再截，
     * 不做字符串切割——切字符串会把 JSON 弄坏，对面读不出来。
     */
    private fun trimMessages(raw: String): JsonElement {
        val parsed = runCatching { json.parseToJsonElement(raw) }.getOrNull()
            ?: return JsonArray(emptyList())
        val arr = parsed as? JsonArray ?: return parsed
        if (raw.toByteArray(Charsets.UTF_8).size <= MAX_CONV_ONE_BYTES) return arr
        return JsonArray(arr.takeLast(40))
    }

    /**
     * rh500: 拉"上次同步之后有变化的会话"，连消息正文一起装成 JSON。
     * 水位是"时间 + 会话 id"两段：只按时间大于取，同一毫秒里的其余会话会被整个漏掉；
     * 只按时间前进又会被同一毫秒的一堆会话卡住原地打转（批量导入时时间完全相同）。
     * 两段一起才是一个严格顺序：既不会漏，也不会卡住。
     * 单轮有体积上限，装不下就停在边界（水位只到真正装进去的那条），下一轮接着传。
     */
    private suspend fun collectConversations(since: Long, sinceId: String): ConvBundle {
        val db = runCatching {
            org.koin.core.context.GlobalContext.get()
                .get<me.rerere.rikkahub.data.db.AppDatabase>()
        }.getOrElse { error("数据库不可用：" + it.message) }
        val rows = db.conversationDao().getChangedSince(since, sinceId)
        if (rows.isEmpty()) return ConvBundle(JsonArray(emptyList()), 0, 0, since, sinceId, 0)
        val out = ArrayList<JsonElement>(rows.size)
        var bytes = 0L
        var msgs = 0
        var lastAt = since
        var lastId = sinceId
        var skipped = 0
        for (row in rows) {
            val nodes = runCatching { db.messageNodeDao().getNodesOfConversation(row.id) }
                .getOrDefault(emptyList())
            val nodeArray = buildJsonArray {
                nodes.sortedBy { it.nodeIndex }.forEach { n ->
                    val trimmed = trimMessages(n.messages)
                    add(
                        buildJsonObject {
                            put("index", n.nodeIndex)
                            put("select", n.selectIndex)
                            put("messages", trimmed)
                        }
                    )
                }
            }
            val obj = buildJsonObject {
                put("id", row.id)
                put("title", row.title)
                put("assistantId", row.assistantId)
                put("updateAt", row.updateAt)
                put("nodes", nodeArray)
            }
            val size = obj.toString().toByteArray(Charsets.UTF_8).size.toLong()
            if (out.isNotEmpty() && bytes + size > MAX_CONV_BYTES) {
                skipped = rows.size - out.size
                break
            }
            out.add(obj)
            bytes += size
            msgs += nodeArray.sumOf { node ->
                ((node as? JsonObject)?.get("messages") as? JsonArray)?.size ?: 0
            }
            lastAt = row.updateAt
            lastId = row.id
        }
        return ConvBundle(JsonArray(out), out.size, msgs, lastAt, lastId, skipped)
    }

    fun timestampText(ts: Long): String =''')

P10 = ('''import kotlinx.serialization.json.jsonObject''',
       '''import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject''')

patch(J, [P10, P1, P2, P3, P4, P5, P6, P7, P8, P9])

# ---------------- 3) 面板 ----------------
C1 = ('''    val lastName = s?.lastName ?: ""''',
      '''    val lastName = s?.lastName ?: ""
    // rh500: 对话内容同步到哪、一共传过多少条会话
    val convSyncedAt = s?.convSyncedAt ?: 0L
    val convSyncedCount = s?.convSyncedCount ?: 0L''')

C2 = ('''            if (entries.isEmpty()) {
                Text(
                    text = "还没有记录到操作",''',
      '''            Text(
                // rh500: 说清楚"对话正文也在这包里"，而不是只同步一串"发送了消息"
                text = if (convSyncedAt <= 0L) {
                    "对话内容：还没有同步过（第一次同步会把现有会话一起带上）"
                } else {
                    "对话内容：已同步 $convSyncedCount 条会话，截至 ${OpsJournal.timestampText(convSyncedAt)}"
                },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (entries.isEmpty()) {
                Text(
                    text = "还没有记录到操作",''')

patch(C, [C1, C2])

# ---------------- 4) 更新说明 ----------------
ASSET_OLD = "- 每半小时自动打包一次，把这段时间还没上传的记录打成几 KB 的小文件，传到 WebDAV 的 ops 目录。只含时间、类型、一句话描述，不含密钥、不含完整路径、不含对话内容。"
ASSET_NEW = ("- 每半小时自动同步一次：除了这段时间的操作记录，还会把这段时间新增或改动过的对话正文一起传上去，"
             "落在 WebDAV 的 ops 目录里。第一次同步会把现有会话一起带上；内容多的时候分几轮传完，不会漏。")
ASSET_OLD2 = "- 备份包仍然只带最基本的东西，体积小；操作记录单独走那个几 KB 的小包。"
ASSET_NEW2 = ("- 手动导出的备份包仍然只带最基本的东西，体积小；操作记录和本轮对话正文走那个独立的同步包，不塞进备份里。")
ASSET_OLD3 = "3. 开着终端去删这个工作区，现在应该能删掉，不会报目录被占用。"
ASSET_NEW3 = ("3. 开着终端去删这个工作区，现在应该能删掉，不会报目录被占用。\n"
              "4. 发一句话，等半分钟点\"立即同步\"，去 WebDAV 的 ops 目录看那个 JSON：里面应该有 conversations，正文就在里面。")

afull = os.path.join(ROOT, W)
with io.open(afull, encoding="utf-8") as f:
    a = f.read()
if "对话正文一起传上去" in a:
    print("SKIP " + W)
else:
    for old, new in ((ASSET_OLD, ASSET_NEW), (ASSET_OLD2, ASSET_NEW2), (ASSET_OLD3, ASSET_NEW3)):
        if a.count(old) != 1:
            print("ABORT " + W + " :: anchor count=" + str(a.count(old)))
            sys.exit(1)
        a = a.replace(old, new, 1)
    with io.open(afull, "w", encoding="utf-8", newline="\n") as f:
        f.write(a)
    print("PATCHED " + W)

print("RESULT:OK rh500")
