package me.rerere.rikkahub.data.ops

import android.content.Context
import android.content.SharedPreferences
import android.util.Log
import io.ktor.client.HttpClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import me.rerere.rikkahub.data.datastore.Settings
import me.rerere.rikkahub.data.datastore.SettingsStore
import me.rerere.rikkahub.data.sync.webdav.WebDavClient
import java.io.File
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/** rhOps468: 操作自动记录 + 每轮 30 分钟小包同步到 WebDAV。 */
object OpsJournal {
    private const val TAG = "OpsJournal"
    private const val PREFS = "ops_journal_state"
    private const val K_PENDING = "pending_since"
    private const val K_LAST = "last_sync_at"
    private const val FILE = "ops_journal.jsonl"
    private const val MAX = 400
    const val WINDOW_MS = 30L * 60L * 1000L

    private val lock = Any()
    private val json = Json { ignoreUnknownKeys = true }
    private val timeFmt = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss").withZone(ZoneId.systemDefault())
    private val nameFmt = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss").withZone(ZoneId.systemDefault())

    @Volatile private var app: Context? = null
    @Volatile private var pendingSince = 0L
    @Volatile private var lastSyncAt = 0L
    @Volatile private var retryAt = 0L

    data class Entry(val ts: Long, val kind: String, val detail: String)

    fun attach(context: Context) {
        val ctx = context.applicationContext
        app = ctx
        synchronized(lock) {
            if (pendingSince == 0L && lastSyncAt == 0L) {
                val p = prefs(ctx)
                pendingSince = p.getLong(K_PENDING, 0L)
                lastSyncAt = p.getLong(K_LAST, 0L)
            }
        }
    }

    fun pendingSinceMillis(): Long = pendingSince

    fun lastSyncAtMillis(): Long = lastSyncAt

    /** 距离本轮到点还剩多少毫秒；没有待同步轮次返回 -1，已到点返回 0。 */
    fun dueInMillis(now: Long = System.currentTimeMillis()): Long {
        val start = pendingSince
        if (start <= 0L) return -1L
        return (start + WINDOW_MS - now).coerceAtLeast(0L)
    }

    /** 记一条操作；context 可为空（设置写入路径拿不到），此时用 attach 存下的 Application。 */
    fun record(context: Context?, kind: String, detail: String) {
        if (context != null && app == null) attach(context)
        val ctx = app ?: return
        val now = System.currentTimeMillis()
        val line = buildJsonObject {
            put("ts", now)
            put("kind", kind)
            put("detail", detail.take(120))
        }.toString()
        synchronized(lock) {
            runCatching {
                val file = File(ctx.filesDir, FILE)
                file.appendText(line + "\n")
                trim(file)
            }.onFailure { Log.w(TAG, "record failed: " + it.message) }
            if (pendingSince == 0L) {
                pendingSince = now
                persist(ctx)
            }
        }
    }

    /**
     * 只由程序自己改的字段（启动次数、供应商最近使用时间）不算用户操作，
     * 否则每次冷启动都会白开一轮 30 分钟计时。
     */
    fun isNoiseOnlyChange(before: Settings, after: Settings): Boolean =
        before.copy(launchCount = 0, providerLastUsedAt = emptyMap()) ==
            after.copy(launchCount = 0, providerLastUsedAt = emptyMap())

    fun describeSettingsChange(before: Settings, after: Settings): List<Pair<String, String>> {
        val out = ArrayList<Pair<String, String>>(4)
        if (before.themeId != after.themeId) out.add("theme" to ("切换主题 → " + after.themeId))
        if (before.assistants != after.assistants) {
            out.add("assistant" to ("修改助手配置或权限（" + after.assistants.size + " 个助手）"))
        }
        if (before.webDavConfig != after.webDavConfig) out.add("webdav" to "修改 WebDAV 备份设置")
        if (before.chatModelId != after.chatModelId) out.add("model" to "切换对话模型")
        return out
    }

    fun entries(context: Context, limit: Int = MAX): List<Entry> {
        val ctx = app ?: context.applicationContext
        val file = File(ctx.filesDir, FILE)
        if (!file.exists()) return emptyList()
        val out = ArrayList<Entry>()
        runCatching { file.readLines() }.getOrNull()?.forEach { raw ->
            val line = raw.trim()
            if (line.isEmpty()) return@forEach
            val obj = runCatching { json.parseToJsonElement(line).jsonObject }.getOrNull()
            val ts = obj?.get("ts")?.jsonPrimitive?.content?.toLongOrNull()
            if (obj != null && ts != null) {
                out.add(
                    Entry(
                        ts = ts,
                        kind = obj["kind"]?.jsonPrimitive?.content ?: "op",
                        detail = obj["detail"]?.jsonPrimitive?.content ?: "",
                    )
                )
            }
        }
        out.sortByDescending { it.ts }
        return if (out.size > limit) ArrayList(out.subList(0, limit)) else out
    }

    fun isEntrySynced(entry: Entry): Boolean = entry.ts <= lastSyncAt

    /** 到点才同步，返回远端文件名；未到点/失败返回 null。 */
    suspend fun syncIfDue(
        context: Context,
        settingsStore: SettingsStore,
        httpClient: HttpClient,
    ): String? {
        if (System.currentTimeMillis() < retryAt) return null
        if (dueInMillis() != 0L) return null
        return syncNow(context, settingsStore, httpClient).getOrElse {
            retryAt = System.currentTimeMillis() + 5L * 60L * 1000L
            Log.w(TAG, "auto sync failed: " + it.message)
            null
        }
    }

    /** 立即同步一个只含操作日志的小 JSON 包，成功返回远端文件名。 */
    suspend fun syncNow(
        context: Context,
        settingsStore: SettingsStore,
        httpClient: HttpClient,
    ): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            attach(context)
            val config = settingsStore.settingsFlow.value.webDavConfig
            if (config.url.isBlank()) error("WebDAV 地址为空，请先在备份页填写")
            val all = entries(context)
            if (all.isEmpty()) error("还没有记录到任何操作")
            val syncedAt = System.currentTimeMillis()
            val windowStart = if (pendingSince > 0L) pendingSince else all.last().ts
            val payload = buildJsonObject {
                put("app", "rikkahub-fork")
                put("schema", 1)
                put("kind", "ops-journal")
                put("syncedAt", syncedAt)
                put("windowStart", windowStart)
                put("count", all.size)
                put(
                    "ops",
                    buildJsonArray {
                        all.forEach { e ->
                            add(
                                buildJsonObject {
                                    put("ts", e.ts)
                                    put("kind", e.kind)
                                    put("detail", e.detail)
                                }
                            )
                        }
                    }
                )
            }.toString()
            val name = "ops-" + nameFmt.format(Instant.ofEpochMilli(syncedAt)) + ".json"
            val client = WebDavClient(config, httpClient)
            client.ensureCollectionExists().getOrThrow()
            client.ensureCollectionExists("ops").getOrThrow()
            client.put(
                path = "ops/" + name,
                data = payload.toByteArray(Charsets.UTF_8),
                contentType = "application/json",
            ).getOrThrow()
            synchronized(lock) {
                lastSyncAt = syncedAt
                pendingSince = 0L
                retryAt = 0L
                persist(context.applicationContext)
            }
            Log.i(TAG, "synced " + name + " (" + payload.length + " bytes)")
            name
        }
    }

    fun timestampText(ts: Long): String =
        if (ts <= 0L) "—" else timeFmt.format(Instant.ofEpochMilli(ts))

    private fun prefs(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun persist(ctx: Context) {
        runCatching {
            prefs(ctx).edit().putLong(K_PENDING, pendingSince).putLong(K_LAST, lastSyncAt).apply()
        }.onFailure { Log.w(TAG, "persist failed: " + it.message) }
    }

    private fun trim(file: File) {
        val lines = file.readLines()
        if (lines.size <= MAX) return
        file.writeText(lines.subList(lines.size - MAX, lines.size).joinToString("\n", postfix = "\n"))
    }
}
