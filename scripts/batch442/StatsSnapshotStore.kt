package me.rerere.rikkahub.data.db

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import me.rerere.rikkahub.data.db.dao.MessageDayCount
import me.rerere.rikkahub.data.db.dao.MessageTokenStats
import me.rerere.rikkahub.data.db.dao.UsageSummaryRow
import java.io.File

/**
 * batch442: 统计页的快照缓存。一次重扫的结果写成 JSON 放在 cache 目录，下次打开先拿
 * 指纹比对（节点数 + messages 总长度 + 最大 rowid），一致就直接用，不再碰全表。
 * 故意用文件而不是数据库表：不动 schema、不动消息写入路径，出错也只影响统计页的速度。
 */

@Serializable
data class StatsSnapshotDay(
    val day: String,
    val count: Int,
)

@Serializable
data class StatsSnapshotRow(
    val conversationId: String,
    val modelId: String? = null,
    val day: String,
    val messageCount: Int,
    val promptTokens: Long,
    val completionTokens: Long,
    val cachedTokens: Long,
)

@Serializable
data class StatsSnapshot(
    val version: Int,
    val fingerprint: String,
    val totalMessages: Int,
    val promptTokens: Long,
    val completionTokens: Long,
    val cachedTokens: Long,
    val days: List<StatsSnapshotDay>,
    val rows: List<StatsSnapshotRow>,
) {
    fun tokenStats(): MessageTokenStats = MessageTokenStats(
        totalMessages = totalMessages,
        promptTokens = promptTokens,
        completionTokens = completionTokens,
        cachedTokens = cachedTokens,
    )

    fun dayCounts(): List<MessageDayCount> = days.map { MessageDayCount(day = it.day, count = it.count) }

    fun usageRows(): List<UsageSummaryRow> = rows.map {
        UsageSummaryRow(
            conversationId = it.conversationId,
            modelId = it.modelId,
            day = it.day,
            messageCount = it.messageCount,
            promptTokens = it.promptTokens,
            completionTokens = it.completionTokens,
            cachedTokens = it.cachedTokens,
        )
    }
}

class StatsSnapshotStore(private val file: File) {
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }

    fun read(fingerprint: String): StatsSnapshot? = runCatching {
        if (!file.isFile) return null
        val snapshot = json.decodeFromString(StatsSnapshot.serializer(), file.readText())
        if (snapshot.version != SNAPSHOT_VERSION || snapshot.fingerprint != fingerprint) return null
        snapshot
    }.getOrNull()

    fun write(snapshot: StatsSnapshot) {
        runCatching {
            file.parentFile?.mkdirs()
            file.writeText(json.encodeToString(StatsSnapshot.serializer(), snapshot))
        }
    }

    private companion object {
        const val SNAPSHOT_VERSION = 1
    }
}
