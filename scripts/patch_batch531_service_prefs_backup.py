#!/usr/bin/env python3
# rh531: 高级服务（工具授权 / 定时任务 / 浏览器开关 / 工作区存储授权 / 聊天皮肤）原来
#   存在各自的 DataStore 里，完全没进备份，换设备导回来全是默认值——授权显示关闭、定时任务没了。
#   这里把它们打进 FULL/LITE 备份（rikkahub_agent/agent_service_prefs.json），恢复时按条目写回。
#   兼容：官方版不认识这个条目会直接跳过；老备份里没有它 → 什么都不写（等于旧行为）；
#   恢复只覆盖备份里出现过的键，不清空本机其余设置。
import io
import os
import sys

ROOT = os.getcwd()
KT = "app/src/main/java/me/rerere/rikkahub"
RESTORER = KT + "/data/sync/webdav/BackupArchiveRestorer.kt"
WEBSYNC = KT + "/data/sync/webdav/WebDavSync.kt"
VERIFY = "scripts/verify_apk_markers.py"
NEW_FILE = KT + "/data/sync/ServicePrefsBackup.kt"


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


NEW_CONTENT = '''// rh531 — 高级服务那一块的偏好（工具授权「始终允许」、定时任务、浏览器开关、
//   工作区存储授权、聊天皮肤）原来都存在各自的 DataStore 里，备份完全没带上它们，
//   换设备导回来一律是默认值：授权显示关闭、定时任务消失。
//   现在导出时打成一个条目 rikkahub_agent/agent_service_prefs.json，恢复时逐条写回。
//   兼容约定：官方版不认识这个条目会跳过；老备份里没有它 → 什么都不写（等于旧行为）；
//   写回只覆盖备份里出现过的键，不动本机其它设置。
package me.rerere.rikkahub.data.sync

import android.content.Context
import androidx.datastore.core.DataStore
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
 */
object ServicePrefsBackup {
    /** 归档里的条目名；官方版会把它当未知条目跳过。 */
    const val ENTRY = "rikkahub_agent/agent_service_prefs.json"

    // 以后改格式就 +1，老版本读到不认识的版本号会整段跳过，不会写坏数据。
    private const val VERSION = 1

    private val stores: List<Pair<String, (Context) -> DataStore<Preferences>>> = listOf(
        "tool_approval" to { context -> context.rhToolApprovalStore() },
        "scheduled_cron_jobs" to { context -> context.rhCronJobsStore() },
        "browser_prefs" to { context -> context.rhBrowserStore() },
        "storage_volume_grants" to { context -> context.rhStorageGrantStore() },
        "chat_html_skin" to { context -> context.rhChatHtmlSkinStore() },
    )

    suspend fun export(context: Context): String {
        val root = linkedMapOf<String, JsonElement>()
        for ((name, opener) in stores) {
            // 某个 store 打不开就当它没有，别让整次备份失败
            val prefs = runCatching { opener(context).data.first() }.getOrNull() ?: continue
            val entries = linkedMapOf<String, JsonElement>()
            for ((key, value) in prefs.asMap()) {
                val encoded = encodeValue(value) ?: continue
                entries[key.name] = encoded
            }
            root[name] = JsonObject(entries)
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
        for ((name, opener) in stores) {
            val obj = storesJson[name] as? JsonObject ?: continue
            val pairs = ArrayList<Pair<Preferences.Key<*>, Any>>()
            for ((keyName, element) in obj) {
                val decoded = decodeEntry(keyName, element) ?: continue
                pairs.add(decoded)
            }
            if (pairs.isEmpty()) continue
            val store = runCatching { opener(context) }.getOrNull() ?: continue
            runCatching {
                store.edit { mutable ->
                    for ((key, value) in pairs) putAny(mutable, key, value)
                }
            }.onSuccess { applied += pairs.size }
        }
        return applied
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

    private fun decodeEntry(name: String, element: JsonElement): Pair<Preferences.Key<*>, Any>? {
        val obj = element as? JsonObject ?: return null
        val kind = (obj["t"] as? JsonPrimitive)?.content ?: return null
        val raw = obj["v"] ?: return null
        val text = (raw as? JsonPrimitive)?.content
        return when (kind) {
            "str" -> text?.let { stringPreferencesKey(name) to it }
            "bool" -> text?.toBooleanStrictOrNull()?.let { booleanPreferencesKey(name) to it }
            "int" -> text?.toIntOrNull()?.let { intPreferencesKey(name) to it }
            "long" -> text?.toLongOrNull()?.let { longPreferencesKey(name) to it }
            "float" -> text?.toFloatOrNull()?.let { floatPreferencesKey(name) to it }
            "double" -> text?.toDoubleOrNull()?.let { doublePreferencesKey(name) to it }
            "strset" -> (raw as? JsonArray)?.let { array ->
                stringSetPreferencesKey(name) to array.mapNotNull { item -> (item as? JsonPrimitive)?.content }.toSet()
            }
            else -> null
        }
    }

    @Suppress("UNCHECKED_CAST")
    private fun putAny(
        mutable: androidx.datastore.preferences.core.MutablePreferences,
        key: Preferences.Key<*>,
        value: Any,
    ) {
        mutable.set(key as Preferences.Key<Any>, value)
    }
}
'''

ACCESSORS = [
    (
        KT + "/data/preferences/ToolApprovalPreferences.kt",
        'private val Context.toolApprovalDataStore by preferencesDataStore(name = "tool_approval")',
        """

/** rh531: 备份/恢复要落在同一个 DataStore 上；delegate 本身是单例，这里只是把它露出来。 */
internal fun Context.rhToolApprovalStore(): androidx.datastore.core.DataStore<androidx.datastore.preferences.core.Preferences> =
    toolApprovalDataStore""",
        "rhToolApprovalStore",
    ),
    (
        KT + "/data/cron/CronJobStore.kt",
        'private val Context.cronJobsDataStore by preferencesDataStore(name = "scheduled_cron_jobs")',
        """

/** rh531: 备份/恢复要落在同一个 DataStore 上（delegate 是单例）。 */
internal fun Context.rhCronJobsStore(): androidx.datastore.core.DataStore<androidx.datastore.preferences.core.Preferences> =
    cronJobsDataStore""",
        "rhCronJobsStore",
    ),
    (
        KT + "/browser/BrowserPreferences.kt",
        'private val Context.browserDataStore by preferencesDataStore(name = "browser_prefs")',
        """

/** rh531: 备份/恢复要落在同一个 DataStore 上（delegate 是单例）。 */
internal fun Context.rhBrowserStore(): androidx.datastore.core.DataStore<androidx.datastore.preferences.core.Preferences> =
    browserDataStore""",
        "rhBrowserStore",
    ),
    (
        KT + "/data/storage/StorageVolumeGrantStore.kt",
        'private val Context.storageGrantDataStore by preferencesDataStore(name = "storage_volume_grants")',
        """

/** rh531: 备份/恢复要落在同一个 DataStore 上（delegate 是单例）。 */
internal fun Context.rhStorageGrantStore(): androidx.datastore.core.DataStore<androidx.datastore.preferences.core.Preferences> =
    storageGrantDataStore""",
        "rhStorageGrantStore",
    ),
    (
        KT + "/data/ai/tools/local/ChatHtmlSkinStore.kt",
        'private val Context.chatHtmlSkinDataStore by preferencesDataStore(name = "chat_html_skin")',
        """

/** rh531: 备份/恢复要落在同一个 DataStore 上（delegate 是单例）。 */
internal fun Context.rhChatHtmlSkinStore(): androidx.datastore.core.DataStore<androidx.datastore.preferences.core.Preferences> =
    chatHtmlSkinDataStore""",
        "rhChatHtmlSkinStore",
    ),
]


def patch_webdav_sync(text):
    if "ServicePrefsBackup" in text:
        return text

    anchor_settings = """            val agentSettings = if (full) {
                json.encodeToString(settingsStore.settingsFlow.value).toByteArray()
            } else null"""
    addition = """

            // rh531: 高级服务那几个开关和授权存在独立 DataStore 里，以前没进备份，
            //   换设备导回来全是关的。这里打成一个条目，官方版读不到也不会受影响。
            val agentServicePrefs = if (full || format == BackupExportFormat.LITE) {
                me.rerere.rikkahub.data.sync.ServicePrefsBackup.export(context).toByteArray()
            } else null"""
    if text.count(anchor_settings) != 1:
        print("rh531: agentSettings anchor not unique")
        sys.exit(2)
    text = text.replace(anchor_settings, anchor_settings + addition, 1)

    total_anchor = "            val totalBytes = (officialSettings.size + (agentSettings?.size ?: 0)).toLong() +"
    total_new = "            val totalBytes = (officialSettings.size + (agentSettings?.size ?: 0) + (agentServicePrefs?.size ?: 0)).toLong() +"
    if text.count(total_anchor) != 1:
        print("rh531: totalBytes anchor not unique")
        sys.exit(2)
    text = text.replace(total_anchor, total_new, 1)

    zip_anchor = """                agentSettings?.let {
                    addBytesToZip(zip, AGENT_FULL_SETTINGS_ENTRY, it)
                    completedBytes += it.size
                }"""
    zip_addition = """

                agentServicePrefs?.let {
                    report("写入高级服务", "工具授权、定时任务、浏览器开关")
                    addBytesToZip(zip, me.rerere.rikkahub.data.sync.ServicePrefsBackup.ENTRY, it)
                    completedBytes += it.size
                }"""
    if text.count(zip_anchor) != 1:
        print("rh531: zip anchor not unique")
        sys.exit(2)
    text = text.replace(zip_anchor, zip_anchor + zip_addition, 1)
    return text


def patch_restorer(text):
    if "ServicePrefsBackup" in text:
        return text

    anchor_a = """        var agentSettings: Settings? = null
        var importedSettings: Settings? = null"""
    add_a = """

        // rh531: 高级服务的开关与授权（独立 DataStore），等设置和文件都处理完再统一写回。
        var servicePrefs: String? = null"""
    if text.count(anchor_a) != 1:
        print("rh531: restore vars anchor not unique")
        sys.exit(2)
    text = text.replace(anchor_a, anchor_a + add_a, 1)

    anchor_b = """        var importedSettings: Settings? = null
        var agentSettings: Settings? = null"""
    if text.count(anchor_b) != 1:
        print("rh531: merge vars anchor not unique")
        sys.exit(2)
    text = text.replace(anchor_b, anchor_b + add_a, 1)

    branch_restore = """                        me.rerere.rikkahub.data.sync.AGENT_FULL_SETTINGS_ENTRY -> {"""
    new_case = """                        me.rerere.rikkahub.data.sync.ServicePrefsBackup.ENTRY -> {
                            val rawPrefs = ByteArrayOutputStream()
                            consumeEntry(input, MAX_SETTINGS_BYTES, "准备高级服务", entry.name) { bytes, count ->
                                rawPrefs.write(bytes, 0, count)
                            }
                            servicePrefs = rawPrefs.toByteArray().toString(Charsets.UTF_8)
                            input.closeEntry()
                            continue
                        }
"""
    if text.count(branch_restore) != 1:
        print("rh531: restore branch anchor not unique")
        sys.exit(2)
    text = text.replace(branch_restore, new_case + branch_restore, 1)

    anchor_merge = """                    if (rawName == me.rerere.rikkahub.data.sync.AGENT_FULL_SETTINGS_ENTRY) {"""
    merge_case = """                    if (rawName == me.rerere.rikkahub.data.sync.ServicePrefsBackup.ENTRY) {
                        val rawPrefs = ByteArrayOutputStream()
                        consumeEntry(input, MAX_SETTINGS_BYTES, "准备高级服务", entry.name) { bytes, count ->
                            rawPrefs.write(bytes, 0, count)
                        }
                        servicePrefs = rawPrefs.toByteArray().toString(Charsets.UTF_8)
                        input.closeEntry()
                        continue
                    }
"""
    if text.count(anchor_merge) != 1:
        print("rh531: merge branch anchor not unique")
        sys.exit(2)
    text = text.replace(anchor_merge, merge_case + anchor_merge, 1)

    apply_anchor = """            importedSettings?.let { incoming ->
                report("恢复设置", if (mode == BackupRestoreMode.MERGE) "去重合并供应商、助手与 MCP" else "覆盖当前设置")
                settingsStore.update { current ->
                    if (mode == BackupRestoreMode.MERGE) mergeSettings(current, incoming) else incoming
                }
            }"""
    apply_add = """

            // rh531: 工具授权、定时任务、浏览器开关这些独立存储，跟着一起写回，
            //   否则换设备以后"始终允许"是空的、定时任务也没了。
            servicePrefs?.let { raw ->
                report("恢复高级服务", "工具授权、定时任务、浏览器开关")
                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)
                Log.i(TAG, "高级服务偏好写回 " + applied + " 项")
            }"""
    if text.count(apply_anchor) != 1:
        print("rh531: apply anchor not unique")
        sys.exit(2)
    text = text.replace(apply_anchor, apply_anchor + apply_add, 1)

    class_anchor = """class StagedMergeBackup(
    val stagingDir: File,
    val stagedDb: File?,
    val importedSettings: Settings?,
    val config: me.rerere.rikkahub.data.datastore.WebDavConfig,
)"""
    class_new = """class StagedMergeBackup(
    val stagingDir: File,
    val stagedDb: File?,
    val importedSettings: Settings?,
    val config: me.rerere.rikkahub.data.datastore.WebDavConfig,
    // rh531: 高级服务偏好原文，等 applyStagedMerge 时写回
    val servicePrefs: String? = null,
)"""
    if text.count(class_anchor) != 1:
        print("rh531: StagedMergeBackup anchor not unique")
        sys.exit(2)
    text = text.replace(class_anchor, class_new, 1)

    ctor_anchor = "            StagedMergeBackup(staging, stagedDb.takeIf { it.isFile }, importedSettings, config) to plan"
    ctor_new = (
        "            StagedMergeBackup(staging, stagedDb.takeIf { it.isFile }, importedSettings, config, servicePrefs) to plan"
    )
    if text.count(ctor_anchor) != 1:
        print("rh531: StagedMergeBackup ctor not unique")
        sys.exit(2)
    text = text.replace(ctor_anchor, ctor_new, 1)

    merge_apply_anchor = """            onProgress(BackupProgress("合并完成", detail = result.summary()))"""
    merge_apply_add = """            staged.servicePrefs?.let { raw ->
                onProgress(BackupProgress("恢复高级服务", detail = "工具授权、定时任务、浏览器开关"))
                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)
                Log.i(TAG, "高级服务偏好写回 " + applied + " 项")
            }
"""
    if text.count(merge_apply_anchor) != 1:
        print("rh531: merge apply anchor not unique")
        sys.exit(2)
    text = text.replace(merge_apply_anchor, merge_apply_add + merge_apply_anchor, 1)
    return text


def patch_verify(text):
    anchor = """    ('model name keeps punctuation', 'rh528 model name keeps punctuation'),"""
    addition = """
    ('service prefs in archive', '写入高级服务'),
    ('service prefs on restore', '恢复高级服务'),"""
    if "service prefs in archive" in text:
        return text
    if text.count(anchor) != 1:
        print("rh531: verify anchor not unique")
        sys.exit(2)
    return text.replace(anchor, anchor.rstrip(chr(10)) + addition, 1)


def main():
    if not os.path.isdir(KT):
        print("rh531: app source tree not found")
        sys.exit(2)

    if not os.path.isfile(NEW_FILE):
        write(NEW_FILE, NEW_CONTENT)
        print("rh531: wrote ServicePrefsBackup.kt")
    else:
        print("rh531: ServicePrefsBackup.kt already present")

    for path, anchor, addition, label in ACCESSORS:
        text = read(path)
        # label 就是函数名，已经插过就跳过，避免重复定义（重载冲突会让构建直接红）
        if ("fun Context." + label + "(") in text:
            continue
        if text.count(anchor) != 1:
            print("rh531: anchor not unique for " + label)
            sys.exit(2)
        write(path, text.replace(anchor, anchor + addition, 1))
        print("rh531: accessor added -> " + label)

    sync_text = read(WEBSYNC)
    patched_sync = patch_webdav_sync(sync_text)
    if patched_sync != sync_text:
        write(WEBSYNC, patched_sync)
        print("rh531: WebDavSync patched")
    else:
        print("rh531: WebDavSync already patched")

    restore_text = read(RESTORER)
    patched_restore = patch_restorer(restore_text)
    if patched_restore != restore_text:
        write(RESTORER, patched_restore)
        print("rh531: BackupArchiveRestorer patched")
    else:
        print("rh531: BackupArchiveRestorer already patched")

    verify_text = read(VERIFY)
    patched_verify = patch_verify(verify_text)
    if patched_verify != verify_text:
        write(VERIFY, patched_verify)
        print("rh531: marker table extended")
    else:
        print("rh531: marker table already extended")


if __name__ == "__main__":
    main()
