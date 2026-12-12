package me.rerere.rikkahub.data.sync

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.io.File

/**
 * Stores the export history used by [ExportPredictor].
 * Plain SharedPreferences: tiny payload, no migration, available before DI finishes.
 */
class ExportStatsStore(private val context: Context) {
    private val prefs = context.applicationContext
        .getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE)
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }
    private val serializer = ListSerializer(ExportStat.serializer())

    private val _stats = MutableStateFlow(readAll())
    val stats: StateFlow<List<ExportStat>> = _stats.asStateFlow()

    fun readAll(): List<ExportStat> {
        val raw = prefs.getString(KEY_STATS, null) ?: return emptyList()
        return runCatching { json.decodeFromString(serializer, raw) }.getOrDefault(emptyList())
    }

    fun record(stat: ExportStat) {
        val next = (readAll() + stat).takeLast(MAX_RECORDS)
        _stats.value = next
        runCatching {
            prefs.edit().putString(KEY_STATS, json.encodeToString(serializer, next)).apply()
        }
    }

    fun clear() {
        _stats.value = emptyList()
        runCatching { prefs.edit().remove(KEY_STATS).apply() }
    }

    /** Installed apk size, measured live so the ratio stays meaningful after updates. */
    fun apkBytes(): Long {
        return runCatching {
            val info = context.packageManager.getPackageInfo(context.packageName, 0)
            val dir = info.applicationInfo?.sourceDir
            if (dir == null) 0L else File(dir).length()
        }.getOrDefault(0L)
    }

    companion object {
        private const val PREF_NAME = "rikkahub_export_stats"
        private const val KEY_STATS = "records"
        private const val MAX_RECORDS = 40
    }
}
