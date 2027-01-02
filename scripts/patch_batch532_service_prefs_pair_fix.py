#!/usr/bin/env python3
# rh532: 531 的 ServicePrefsBackup.kt 在 CI 上编译红：
#   Return type mismatch: expected Pair<Preferences.Key<*>, Any>?, actual Preferences.Pair<String>
#   原因是这个文件里 `Pair` / `a to b` 被 androidx.datastore 的 Pair typealias 抢了名字。
#   这里把该文件整体改写成"不用 Pair、不用 to"的版本（自定义小类 StoreSpec / Entry），
#   逻辑与 531 完全一致：只写回备份里出现过的键、版本不认识就不动、官方版会跳过该条目。
#   幂等：已经含 class StoreSpec 就直接跳过。
import io
import os
import sys

ROOT = os.getcwd()
KT = "app/src/main/java/me/rerere/rikkahub"
NEW_FILE = KT + "/data/sync/ServicePrefsBackup.kt"

NEW_CONTENT = '''// rh531 / rh532 — 高级服务那一块的偏好（工具授权「始终允许」、定时任务、浏览器开关、
//   工作区存储授权、聊天皮肤）原来都存在各自的 DataStore 里，备份完全没带上它们，
//   换设备导回来一律是默认值：授权显示关闭、定时任务消失。
//   现在导出时打成一个条目 rikkahub_agent/agent_service_prefs.json，恢复时逐条写回。
//   兼容约定：官方版不认识这个条目会跳过；老备份里没有它 → 什么都不写（等于旧行为）；
//   写回只覆盖备份里出现过的键，不动本机其它设置。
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
            val items = ArrayList<Entry>()
            for ((keyName, element) in obj) {
                val entry = decodeEntry(keyName, element) ?: continue
                items.add(entry)
            }
            if (items.isEmpty()) continue
            val store = runCatching { spec.open(context) }.getOrNull() ?: continue
            runCatching {
                store.edit { mutable ->
                    for (entry in items) putAny(mutable, entry.key, entry.value)
                }
            }.onSuccess { applied += items.size }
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
    private fun putAny(mutable: MutablePreferences, key: Preferences.Key<*>, value: Any) {
        mutable.set(key as Preferences.Key<Any>, value)
    }
}
'''


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main():
    if not os.path.isdir(KT):
        print("rh532: app source tree not found")
        sys.exit(2)
    if not os.path.isfile(NEW_FILE):
        print("rh532: ServicePrefsBackup.kt missing (rh531 should have created it)")
        sys.exit(2)
    text = read(NEW_FILE)
    if "class StoreSpec" in text:
        print("rh532: already free of Pair aliasing, skip")
        return
    write(NEW_FILE, NEW_CONTENT)
    print("rh532: ServicePrefsBackup.kt rewritten without Pair/to")


if __name__ == "__main__":
    main()
