#!/usr/bin/env python3
# rh533: 531/532 的自我审查补丁。
#   1) 自定义工具（filesDir/custom-tools/<id>/tool.json + index.html）原来既没导出也没恢复——补上。
#   2) 顺手发现旧账：scripts/ 目录会导出、会暂存，但落地名单里没有它，等于恢复了又被丢掉——补上。
#   3) 定时任务恢复后只是进了列表，真正排期要等开机（CronBootReceiver）；恢复到这就主动重排一次。
#   4) 写回高级服务偏好时加一道类型守卫：本机同名键的类型和备份里不一致就跳过，别把读取端写崩。
#   只加不改语义；老备份没有这些条目 → 行为完全不变。
# rh533b: 仅为重跑一次构建（#916 在 setup-java 撞上 runner IP 的 API 限流，与代码无关）。
import io
import os
import sys

KT = "app/src/main/java/me/rerere/rikkahub"
WEBSYNC = KT + "/data/sync/webdav/WebDavSync.kt"
RESTORER = KT + "/data/sync/webdav/BackupArchiveRestorer.kt"
PREFS = KT + "/data/sync/ServicePrefsBackup.kt"
VERIFY = "scripts/verify_apk_markers.py"

PREFS_CONTENT = '''// rh531 / rh532 / rh533 — 高级服务那一块的偏好（工具授权「始终允许」、定时任务、浏览器开关、
//   工作区存储授权、聊天皮肤）原来都存在各自的 DataStore 里，备份完全没带上它们，
//   换设备导回来一律是默认值：授权显示关闭、定时任务消失。
//   现在导出时打成一个条目 rikkahub_agent/agent_service_prefs.json，恢复时逐条写回。
//   兼容约定：官方版不认识这个条目会跳过；老备份里没有它 → 什么都不写（等于旧行为）；
//   写回只覆盖备份里出现过的键，不动本机其它设置；本机同名键类型对不上（以后改过类型）就跳过。
package me.rerere.rikkahub.data.sync

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.MutablePreferences
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.doublePreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.core.stringSetPreferencesKey
import kotlinx.coroutines.flow.first
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import me.rerere.rikkahub.browser.rhBrowserStore
import me.rerere.rikkahub.data.ai.tools.local.rhChatHtmlSkinStore
import me.rerere.rikkahub.data.cron.rhCronJobsStore
import me.rerere.rikkahub.data.preferences.rhToolApprovalStore
import me.rerere.rikkahub.data.storage.rhStorageGrantStore

/**
 * 高级服务偏好的备份读写。条目格式：
 * {
 *   "version": 1,
 *   "stores": { "<storeName>": { "<key>": { "t": "str|bool|int|long|float|double|strset", "v": 值 } } }
 * }
 * 只处理这五类 DataStore：它们的 delegate 都是文件级单例，这里通过各文件暴露的
 * 访问函数拿同一个实例，绝不会另开第二个 DataStore（否则会撞 "multiple DataStores" 异常）。
 * 注：本文件刻意不使用 Kotlin 的 Pair 与中缀 to，避免和 datastore 的 Pair 别名撞名（rh532）。
 */
object ServicePrefsBackup {
    /** 归档里的条目名；官方版会把它当未知条目跳过。 */
    const val ENTRY = "rikkahub_agent/agent_service_prefs.json"

    // 以后改格式就 +1，老版本读到不认识的版本号会整段跳过，不会写坏数据。
    private const val VERSION = 1

    private class StoreSpec(val name: String, val open: (Context) -> DataStore<Preferences>)

    private class Entry(val key: Preferences.Key<*>, val value: Any)

    private val stores: List<StoreSpec> = listOf(
        StoreSpec("tool_approval") { context -> context.rhToolApprovalStore() },
        StoreSpec("scheduled_cron_jobs") { context -> context.rhCronJobsStore() },
        StoreSpec("browser_prefs") { context -> context.rhBrowserStore() },
        StoreSpec("storage_volume_grants") { context -> context.rhStorageGrantStore() },
        StoreSpec("chat_html_skin") { context -> context.rhChatHtmlSkinStore() },
    )

    suspend fun export(context: Context): String {
        val root = linkedMapOf<String, JsonElement>()
        for (spec in stores) {
            // 某个 store 打不开就当它没有，别让整次备份失败
            val prefs = runCatching { spec.open(context).data.first() }.getOrNull() ?: continue
            val entries = linkedMapOf<String, JsonElement>()
            for ((key, value) in prefs.asMap()) {
                val encoded = encodeValue(value) ?: continue
                entries[key.name] = encoded
            }
            root[spec.name] = JsonObject(entries)
        }
        return buildJsonObject {
            put("version", VERSION)
            put("stores", JsonObject(root))
        }.toString()
    }

    /** 返回写回的条目数；解析不了或版本不认识就返回 0，不动任何数据。 */
    suspend fun restore(context: Context, text: String): Int {
        val root = runCatching { Json.parseToJsonElement(text) as? JsonObject }.getOrNull() ?: return 0
        val version = (root["version"] as? JsonPrimitive)?.content?.toIntOrNull() ?: return 0
        if (version < 1 || version > VERSION) return 0
        val storesJson = root["stores"] as? JsonObject ?: return 0
        var applied = 0
        for (spec in stores) {
            val obj = storesJson[spec.name] as? JsonObject ?: continue
            val store = runCatching { spec.open(context) }.getOrNull() ?: continue
            val current = runCatching { store.data.first() }.getOrNull()
            val items = ArrayList<Entry>()
            for ((keyName, element) in obj) {
                val entry = decodeEntry(keyName, element) ?: continue
                if (current != null) {
                    val existing = readAny(current, entry.key)
                    // 本机这个键已经有值、但类型和备份里的不一样（比如以后真改过一次类型）：
                    // 写进去会让读取端拿到别的类型，所以宁可不写。
                    if (existing != null && kindOf(existing) != kindOf(entry.value)) continue
                }
                items.add(entry)
            }
            if (items.isEmpty()) continue
            runCatching {
                store.edit { mutable ->
                    for (entry in items) putAny(mutable, entry.key, entry.value)
                }
            }.onSuccess { applied += items.size }
        }
        return applied
    }

    private fun kindOf(value: Any?): String = when (value) {
        is String -> "str"
        is Boolean -> "bool"
        is Int -> "int"
        is Long -> "long"
        is Float -> "float"
        is Double -> "double"
        is Set<*> -> "strset"
        else -> "unknown"
    }

    private fun encodeValue(value: Any?): JsonElement? = when (value) {
        is String -> typeTag("str", JsonPrimitive(value))
        is Boolean -> typeTag("bool", JsonPrimitive(value))
        is Int -> typeTag("int", JsonPrimitive(value))
        is Long -> typeTag("long", JsonPrimitive(value))
        is Float -> typeTag("float", JsonPrimitive(value))
        is Double -> typeTag("double", JsonPrimitive(value))
        is Set<*> -> typeTag("strset", JsonArray(value.mapNotNull { item -> (item as? String)?.let { text -> JsonPrimitive(text) } }))
        else -> null
    }

    private fun typeTag(kind: String, value: JsonElement): JsonElement = buildJsonObject {
        put("t", kind)
        put("v", value)
    }

    private fun decodeEntry(name: String, element: JsonElement): Entry? {
        val obj = element as? JsonObject ?: return null
        val kind = (obj["t"] as? JsonPrimitive)?.content ?: return null
        val raw = obj["v"] ?: return null
        val text = (raw as? JsonPrimitive)?.content
        return when (kind) {
            "str" -> text?.let { Entry(stringPreferencesKey(name), it) }
            "bool" -> text?.toBooleanStrictOrNull()?.let { Entry(booleanPreferencesKey(name), it) }
            "int" -> text?.toIntOrNull()?.let { Entry(intPreferencesKey(name), it) }
            "long" -> text?.toLongOrNull()?.let { Entry(longPreferencesKey(name), it) }
            "float" -> text?.toFloatOrNull()?.let { Entry(floatPreferencesKey(name), it) }
            "double" -> text?.toDoubleOrNull()?.let { Entry(doublePreferencesKey(name), it) }
            "strset" -> (raw as? JsonArray)?.let { array ->
                val set = array.mapNotNull { item -> (item as? JsonPrimitive)?.content }.toSet()
                Entry(stringSetPreferencesKey(name), set)
            }
            else -> null
        }
    }

    @Suppress("UNCHECKED_CAST")
    private fun readAny(prefs: Preferences, key: Preferences.Key<*>): Any? =
        prefs.get(key as Preferences.Key<Any>)

    @Suppress("UNCHECKED_CAST")
    private fun putAny(mutable: MutablePreferences, key: Preferences.Key<*>, value: Any) {
        mutable.set(key as Preferences.Key<Any>, value)
    }
}
'''

REARM_RESTORE = '''
                // rh533: 任务存进列表不等于排上闹钟（原逻辑只在开机时重排），恢复到这就补一次，
                //   免得"任务都回来了但一个都不跑"。
                report("重排定时任务", "把恢复出来的任务重新排上闹钟")
                runCatching {
                    org.koin.core.context.GlobalContext.get()
                        .get<me.rerere.rikkahub.service.CronJobScheduler>()
                        .scheduleAllEnabled()
                }.onFailure { Log.w(TAG, "恢复后重排定时任务失败", it) }'''

REARM_MERGE = '''                onProgress(BackupProgress("重排定时任务", detail = "把恢复出来的任务重新排上闹钟"))
                runCatching {
                    org.koin.core.context.GlobalContext.get()
                        .get<me.rerere.rikkahub.service.CronJobScheduler>()
                        .scheduleAllEnabled()
                }.onFailure { Log.w(TAG, "恢复后重排定时任务失败", it) }'''


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def one(text, anchor, where):
    n = text.count(anchor)
    if n != 1:
        print("rh533: anchor not unique (" + str(n) + ") at " + where)
        sys.exit(2)


def main():
    if not os.path.isdir(KT):
        print("rh533: app source tree not found")
        sys.exit(2)

    # 1) 偏好写回加类型守卫
    prefs = read(PREFS)
    if "kindOf(" in prefs:
        print("rh533: ServicePrefsBackup already guarded")
    else:
        write(PREFS, PREFS_CONTENT)
        print("rh533: ServicePrefsBackup rewritten with type guard")

    # 2) 导出：自定义工具进包（FULL 和 LITE 都带，体积很小）
    sync_text = read(WEBSYNC)
    if "custom-tools" in sync_text:
        print("rh533: export already carries custom-tools")
    else:
        a1 = 'listOf(FileFolders.SKILLS, FileFolders.IMAGES, FileFolders.TOOL_OUTPUTS, "workspaces", "scripts") // rhBackupScripts265'
        one(sync_text, a1, "trees full")
        sync_text = sync_text.replace(a1, a1.replace('"scripts"', '"scripts", "custom-tools"'), 1)
        a2 = 'listOf(FileFolders.SKILLS, "scripts") // rhBackupScripts265'
        one(sync_text, a2, "trees lite")
        sync_text = sync_text.replace(a2, a2.replace('"scripts"', '"scripts", "custom-tools"'), 1)
        a3 = '                fileEntries.forEach { (file, entry) ->\n                    addFileToZip(zip, file, entry, onBytes("备份文件", entry))\n                }'
        one(sync_text, a3, "file loop")
        a3_new = '                fileEntries.forEach { (file, entry) ->\n                    if (entry.startsWith("custom-tools/")) report("写入自定义工具", entry)\n                    addFileToZip(zip, file, entry, onBytes("备份文件", entry))\n                }'
        sync_text = sync_text.replace(a3, a3_new, 1)
        write(WEBSYNC, sync_text)
        print("rh533: export now carries custom-tools")

    # 3) 恢复：认 custom-tools 前缀；落地名单补 custom-tools 与 scripts（旧账）
    restore_text = read(RESTORER)
    if "custom-tools" in restore_text:
        print("rh533: restorer already handles custom-tools")
    else:
        alias = '            "workspaces" to "workspaces",'
        one(restore_text, alias, "rootAliases")
        restore_text = restore_text.replace(alias, alias + '\n            "custom-tools" to "custom-tools", // rh533', 1)

        stage = '                        safeName.startsWith("workspaces/") -> resolveStagedFile(staging, safeName)'
        cnt = restore_text.count(stage)
        if cnt != 2:
            print("rh533: stage anchor count " + str(cnt))
            sys.exit(2)
        restore_text = restore_text.replace(
            stage,
            stage + '\n                        safeName.startsWith("custom-tools/") -> resolveStagedFile(staging, safeName) // rh533',
            2,
        )

        roots_anchor = '            FileFolders.TOOL_OUTPUTS,\n            "workspaces",\n        )'
        one(restore_text, roots_anchor, "copy roots")
        roots_new = '            FileFolders.TOOL_OUTPUTS,\n            "workspaces",\n            "scripts", // rh533: 之前只暂存不落地，恢复后等于被丢掉\n            "custom-tools", // rh533\n        )'
        restore_text = restore_text.replace(roots_anchor, roots_new, 1)
        write(RESTORER, restore_text)
        print("rh533: restorer handles custom-tools, scripts now land")

    # 4) 定时任务恢复后重排（两条路）
    restore_text = read(RESTORER)
    if "重排定时任务" in restore_text:
        print("rh533: cron rearm already present")
    else:
        r1 = '                report("恢复高级服务", "工具授权、定时任务、浏览器开关")\n                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)\n                Log.i(TAG, "高级服务偏好写回 " + applied + " 项")'
        one(restore_text, r1, "restore prefs block")
        restore_text = restore_text.replace(r1, r1 + REARM_RESTORE, 1)
        r2 = '                onProgress(BackupProgress("恢复高级服务", detail = "工具授权、定时任务、浏览器开关"))\n                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)\n                Log.i(TAG, "高级服务偏好写回 " + applied + " 项")'
        one(restore_text, r2, "merge prefs block")
        restore_text = restore_text.replace(r2, r2 + "\n" + REARM_MERGE, 1)
        write(RESTORER, restore_text)
        print("rh533: cron rearm wired in both paths")

    # 5) 标记表补两条
    verify_text = read(VERIFY)
    if "custom tools in archive" in verify_text:
        print("rh533: markers already extended")
    else:
        anchor = "    ('service prefs on restore', '恢复高级服务'),"
        one(verify_text, anchor, "verify table")
        verify_text = verify_text.replace(
            anchor,
            anchor + "\n    ('custom tools in archive', '写入自定义工具'),\n    ('cron rearmed after restore', '重排定时任务'),",
            1,
        )
        write(VERIFY, verify_text)
        print("rh533: marker table extended to 63")


if __name__ == "__main__":
    main()
