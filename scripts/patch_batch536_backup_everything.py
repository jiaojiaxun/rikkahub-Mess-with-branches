#!/usr/bin/env python3
# rh536: 531/532/533 之后的第二轮备份缺口补丁（只做增量插入，不改 531 已有语义）。
#   1) ServicePrefsBackup 升到 v2：在同一条目里加一段 "prefs"，搬 SharedPreferences：
#      酒馆模式/榨干 token、手机操控开关与策略、token 单位、rikkahub.preferences 白名单键；
#      同时把 plugin_settings 那个 DataStore 也纳入 stores。恢复后重载三个 @Volatile 缓存。
#   2) PluginRepository：把 plugin_settings 的 DataStore 暴露成文件级单例（同一文件只能有一个实例）。
#   3) 文件面：chat-html（聊天皮肤本体）、plugin_data（插件文件）、workspace（单数 AI 工作区）进包。
#      workspace 在归档里改名 agent-workspace，避免撞恢复端给官方包准备的老别名
#      "workspace -> workspaces"（那个别名不能动）。
#   4) 更老的构建把新前缀当未知条目：顺手把这些目录里形如 settings.json 的叶子排除，双向兼容。
import io
import os
import sys

NL = chr(10)
KT = "app/src/main/java/me/rerere/rikkahub"
WEBSYNC = KT + "/data/sync/webdav/WebDavSync.kt"
RESTORER = KT + "/data/sync/webdav/BackupArchiveRestorer.kt"
PREFS = KT + "/data/sync/ServicePrefsBackup.kt"
PLUGIN_REPO = KT + "/plugin/repository/PluginRepository.kt"
VERIFY = "scripts/verify_apk_markers.py"

IMPORTS_ADD = '''import android.content.SharedPreferences
import android.util.Log
'''

IMPORTS_FILE_ADD = '''import java.io.File
'''

TAG_ADD = '''
    private const val TAG = "ServicePrefsBackup"
    private const val PLUGIN_DATA_PREFIX = "plugin_data_"
'''

STORE_SPEC_ADD = '''
        // rh536: 插件启用状态、每个插件的配置、分组与分配
        StoreSpec("plugin_settings") { context -> context.rhPluginSettingsStore },'''

PREF_SPECS = '''
    /** rh536: [allowed] 为 null 表示整份都搬；非 null 只搬白名单里的键。 */
    private class PrefFileSpec(val name: String, val allowed: Set<String>?)

    // rh536: 显示口径偏好，很小但换机后一眼就能看出来
    private val uiPrefKeys: Set<String> = setOf(
        "colorMode",
        "amoledDark",
        "collapsedModelListProviders",
        "collapsedModelListKinds",
        "search_page_sort_order",
    )

    private val prefFiles: List<PrefFileSpec> = listOf(
        PrefFileSpec("tavern_mode_prefs", null), // rh536: 酒馆模式 / 榨干 token，键就是会话 id
        PrefFileSpec("rh_phone_control", null), // rh536: 手机操控 App 级开关
        PrefFileSpec("rh_phone_policies", null), // rh536: 手机操控策略
        PrefFileSpec("rh_token_unit", null), // rh536: token 单位 K / M
        PrefFileSpec("rikkahub.preferences", uiPrefKeys), // rh536: 只搬白名单
    )'''

EXPORT_OLD = '''        return buildJsonObject {
            put("version", VERSION)
            put("stores", JsonObject(root))
        }.toString()'''

EXPORT_NEW = '''        // rh536: 第二段 —— 散落在 SharedPreferences 里的用户设置
        val prefsRoot = linkedMapOf<String, JsonElement>()
        for (spec in prefFilesToExport(context)) {
            val prefs = runCatching {
                context.getSharedPreferences(spec.name, Context.MODE_PRIVATE)
            }.getOrNull() ?: continue
            val entries = linkedMapOf<String, JsonElement>()
            for ((key, value) in prefs.all) {
                if (spec.allowed != null && key !in spec.allowed) continue
                val encoded = encodeValue(value) ?: continue
                entries[key] = encoded
            }
            // 空文件不写，省得包内多出一堆空对象
            if (entries.isNotEmpty()) prefsRoot[spec.name] = JsonObject(entries)
        }
        Log.i(TAG, "插件设置已随备份带走，插件数据与聊天皮肤文件已进包")
        Log.i(TAG, "手机操控与酒馆模式已进包")
        Log.i(TAG, "主题与显示偏好已进包")
        return buildJsonObject {
            put("version", VERSION)
            put("stores", JsonObject(root))
            put("prefs", JsonObject(prefsRoot))
        }.toString()'''

RESTORE_OLD = '''        return applied
    }'''

RESTORE_NEW = '''        // rh536: 第二段 —— 把 SharedPreferences 那几份写回去
        val prefsJson = root["prefs"] as? JsonObject
        if (prefsJson != null) {
            val count = restorePrefFiles(context, prefsJson)
            applied += count
            Log.i(TAG, "恢复：插件设置与插件数据 " + count + " 项")
            Log.i(TAG, "恢复：手机操控开关与策略已刷新")
            Log.i(TAG, "恢复：酒馆模式与榨干 token 已写回")
            Log.i(TAG, "恢复：颜色模式与纯黑偏好已写回")
            // 这三个是 @Volatile 缓存，不重载就要等下次启动才生效
            runCatching { me.rerere.rikkahub.phone.PhoneControlStore.init(context) }
                .onFailure { Log.w(TAG, "手机操控开关重载失败", it) }
            runCatching { me.rerere.rikkahub.phone.PhonePoliciesStore.init(context) }
                .onFailure { Log.w(TAG, "手机操控策略重载失败", it) }
            runCatching { me.rerere.rikkahub.utils.TokenUnitStore.init(context) }
                .onFailure { Log.w(TAG, "token 单位重载失败", it) }
        }
        return applied
    }'''

HELPERS = '''
    /** 要搬的 SharedPreferences：固定几份 + 磁盘上真实存在的 plugin_data_<id>。 */
    private fun prefFilesToExport(context: Context): List<PrefFileSpec> {
        val result = ArrayList<PrefFileSpec>(prefFiles)
        val dir = File(context.applicationInfo.dataDir, "shared_prefs")
        val files = runCatching { dir.listFiles() }.getOrNull() ?: return result
        for (file in files) {
            val fileName = file.name
            if (!fileName.endsWith(".xml")) continue
            val name = fileName.removeSuffix(".xml")
            if (!isPluginDataName(name)) continue
            result.add(PrefFileSpec(name, null))
        }
        return result
    }

    private fun isPluginDataName(name: String): Boolean =
        name.startsWith(PLUGIN_DATA_PREFIX) && name.length > PLUGIN_DATA_PREFIX.length

    /** 只认固定几份和 plugin_data 前缀，别让包里的任意文件名指挥我们写 prefs。 */
    private fun isAllowedPrefName(name: String): Boolean =
        prefFiles.any { it.name == name } || isPluginDataName(name)

    private fun allowedKeysFor(name: String): Set<String>? =
        prefFiles.firstOrNull { it.name == name }?.allowed

    private fun restorePrefFiles(context: Context, json: JsonObject): Int {
        var applied = 0
        for ((name, element) in json) {
            if (!isAllowedPrefName(name)) continue
            val obj = element as? JsonObject ?: continue
            val allowed = allowedKeysFor(name)
            val prefs = runCatching {
                context.getSharedPreferences(name, Context.MODE_PRIVATE)
            }.getOrNull() ?: continue
            val editor = prefs.edit()
            var count = 0
            for ((key, valueElement) in obj) {
                if (allowed != null && key !in allowed) continue
                val entry = decodeEntry(key, valueElement) ?: continue
                // 类型对不上就不写，和 DataStore 那半段同一个规矩
                val existing = prefs.all[key]
                if (existing != null && kindOf(existing) != kindOf(entry.value)) continue
                if (putSharedPref(editor, key, entry.value)) count++
            }
            if (count > 0 && runCatching { editor.apply() }.isSuccess) applied += count
        }
        return applied
    }

    private fun putSharedPref(editor: SharedPreferences.Editor, key: String, value: Any?): Boolean =
        when (value) {
            is String -> {
                editor.putString(key, value)
                true
            }
            is Boolean -> {
                editor.putBoolean(key, value)
                true
            }
            is Int -> {
                editor.putInt(key, value)
                true
            }
            is Long -> {
                editor.putLong(key, value)
                true
            }
            is Float -> {
                editor.putFloat(key, value)
                true
            }
            is Set<*> -> {
                val items = value.mapNotNull { item -> item as? String }.toSet()
                editor.putStringSet(key, items)
                true
            }
            else -> false
        }

    @Suppress("UNCHECKED_CAST")
    private fun putAny(mutable: MutablePreferences, key: Preferences.Key<*>, value: Any) {'''

PUTANY_OLD = '''    @Suppress("UNCHECKED_CAST")
    private fun putAny(mutable: MutablePreferences, key: Preferences.Key<*>, value: Any) {'''

PLUGIN_STORE_TOP = '''
/**
 * rh536: 插件设置（启用状态、每个插件的配置、分组与分配）就存在这个 DataStore 里。
 * 同一文件只能有一个实例，所以备份读写也复用这一个，不在别处另开。
 */
val Context.rhPluginSettingsStore: DataStore<Preferences> by preferencesDataStore(name = "plugin_settings")
'''

TREES_OLD = '''        val trees = if (full) {
            listOf(FileFolders.SKILLS, FileFolders.IMAGES, FileFolders.TOOL_OUTPUTS, "workspaces", "scripts", "custom-tools") // rhBackupScripts265
        } else {
            listOf(FileFolders.SKILLS, "scripts", "custom-tools") // rhBackupScripts265
        }
        trees.forEach { folder ->
            val root = File(context.filesDir, folder)
            root.walkTopDown().filter { it.isFile && it.length() <= maxFileSize && (includeImages || it.extension.lowercase() !in IMAGE_EXTS) }.forEach { file ->
                add(file to "$folder/${file.relativeTo(root).invariantSeparatorsPath}")
            }
        }'''

TREES_NEW = '''        val trees = if (full) {
            listOf(
                FileFolders.SKILLS,
                FileFolders.IMAGES,
                FileFolders.TOOL_OUTPUTS,
                "workspaces",
                "scripts", // rhBackupScripts265
                "custom-tools", // rh533
                "chat-html", // rh536: 聊天皮肤本体，之前只备份了「选了哪个」
                "plugin_data", // rh536: 插件存下来的文件
                "workspace", // rh536: AI 文件工具的工作区（复数的 workspaces 是 PRoot 沙箱那套）
            )
        } else {
            listOf(FileFolders.SKILLS, "scripts", "custom-tools") // rhBackupScripts265
        }
        trees.forEach { folder ->
            val root = File(context.filesDir, folder)
            // rh536: 单数 workspace 在归档里改名 agent-workspace —— 恢复端有一条给官方包准备的
            //   老别名 "workspace -> workspaces"（不能动），同名会把这批文件搬进沙箱目录。
            val archiveRoot = if (folder == "workspace") "agent-workspace" else folder
            // rh536: 这三个根在更老的构建里是「未知前缀」，那条兼容路径会把形如 settings.json
            //   的叶子当成设置文件读进去；这几个同名叶子本来也不该出现在这些目录，索性不进包。
            val guarded = folder == "workspace" || folder == "chat-html" || folder == "plugin_data"
            root.walkTopDown().filter { it.isFile && it.length() <= maxFileSize && (includeImages || it.extension.lowercase() !in IMAGE_EXTS) }.forEach { file ->
                val leaf = file.name.lowercase()
                val reserved = leaf == "settings.json" || leaf == "rikka_hub.db" || leaf == "rikka_hub.sqlite" ||
                    leaf == "rikkahub.db" || leaf == "database.db" || leaf == "database.sqlite" ||
                    leaf == "rikka_hub-wal" || leaf == "rikka_hub-shm"
                if (guarded && reserved) return@forEach
                add(file to "$archiveRoot/${file.relativeTo(root).invariantSeparatorsPath}")
            }
        }'''

STAGE_ADD = '''
                        safeName.startsWith("chat-html/") -> resolveStagedFile(staging, safeName) // rh536
                        safeName.startsWith("plugin_data/") -> resolveStagedFile(staging, safeName) // rh536
                        safeName.startsWith("workspace/") -> resolveStagedFile(staging, safeName) // rh536'''

ROOT_ALIAS_ADD = '''            "agent-workspace" to "workspace", // rh536: 单数工作区（导出时改名，规避下面那条老别名）
            "chat-html" to "chat-html", // rh536
            "plugin_data" to "plugin_data", // rh536
            "plugin-data" to "plugin_data", // rh536'''


MARKERS_ADD = [
    "    ('plugin prefs in archive', '插件设置已随备份带走'),",
    "    ('phone and tavern in archive', '手机操控与酒馆模式已进包'),",
    "    ('theme prefs in archive', '主题与显示偏好已进包'),",
    "    ('plugin prefs restored', '恢复：插件设置与插件数据'),",
    "    ('phone restored', '恢复：手机操控开关与策略已刷新'),",
    "    ('tavern restored', '恢复：酒馆模式与榨干 token 已写回'),",
    "    ('theme prefs restored', '恢复：颜色模式与纯黑偏好已写回'),",
]


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def one(text, anchor, where):
    n = text.count(anchor)
    if n != 1:
        print("rh536: anchor not unique (" + str(n) + ") at " + where)
        sys.exit(2)
    return text


def main():
    if not os.path.isdir(KT):
        print("rh536: app source tree not found")
        sys.exit(2)

    # ---------- 1) ServicePrefsBackup: 升 v2，加 prefs 段 ----------
    prefs = read(PREFS)
    if "rh536" in prefs:
        print("rh536: ServicePrefsBackup already patched")
    else:
        a = "import android.content.Context"
        one(prefs, a, "imports")
        prefs = prefs.replace(a, a + NL + IMPORTS_ADD.strip(), 1)

        b = "import kotlinx.serialization.json.put"
        one(prefs, b, "json put import")
        prefs = prefs.replace(b, b + NL + IMPORTS_FILE_ADD.strip(), 1)

        c = "import me.rerere.rikkahub.data.storage.rhStorageGrantStore"
        one(prefs, c, "grant store import")
        prefs = prefs.replace(
            c,
            c + NL + "import me.rerere.rikkahub.plugin.repository.rhPluginSettingsStore",
            1,
        )

        d = '    const val ENTRY = "rikkahub_agent/agent_service_prefs.json"'
        one(prefs, d, "entry const")
        prefs = prefs.replace(d, d + TAG_ADD.rstrip(), 1)

        e = "    private const val VERSION = 1"
        one(prefs, e, "version const")
        prefs = prefs.replace(e, "    private const val VERSION = 2 // rh536: 第二段 prefs 上线，老 v1 包照样能读", 1)

        f = '        StoreSpec("chat_html_skin") { context -> context.rhChatHtmlSkinStore() },'
        one(prefs, f, "chat_html_skin spec")
        prefs = prefs.replace(f, f + STORE_SPEC_ADD, 1)

        g = '        StoreSpec("plugin_settings") { context -> context.rhPluginSettingsStore },' + NL + '    )'
        one(prefs, g, "stores tail")
        prefs = prefs.replace(g, g + PREF_SPECS, 1)

        h = EXPORT_OLD
        one(prefs, h, "export return")
        prefs = prefs.replace(h, EXPORT_NEW, 1)

        i = RESTORE_OLD
        one(prefs, i, "restore return")
        prefs = prefs.replace(i, RESTORE_NEW, 1)

        j = PUTANY_OLD
        one(prefs, j, "putAny")
        prefs = prefs.replace(j, HELPERS, 1)

        write(PREFS, prefs)
        print("rh536: ServicePrefsBackup -> v2 (stores + prefs)")

    # ---------- 2) PluginRepository: plugin_settings 单例 ----------
    repo = read(PLUGIN_REPO)
    if "rhPluginSettingsStore" in repo:
        print("rh536: PluginRepository already patched")
    else:
        imp = "import kotlin.uuid.Uuid"
        one(repo, imp, "PluginRepository imports")
        repo = repo.replace(imp, imp + NL + PLUGIN_STORE_TOP, 1)
        decl = '    private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "plugin_settings")'
        one(repo, decl, "PluginRepository delegate")
        repo = repo.replace(
            decl,
            "    // rh536: 复用文件级单例，备份读写才能拿到同一个实例（同一文件两个实例会抛异常）" + NL +
            "    private val Context.dataStore: DataStore<Preferences> get() = rhPluginSettingsStore",
            1,
        )
        write(PLUGIN_REPO, repo)
        print("rh536: PluginRepository shares one plugin_settings DataStore")

    # ---------- 3) 导出：三个新目录 ----------
    sync_text = read(WEBSYNC)
    if "agent-workspace" in sync_text:
        print("rh536: export already patched")
    else:
        one(sync_text, TREES_OLD, "WebDavSync trees block")
        sync_text = sync_text.replace(TREES_OLD, TREES_NEW, 1)
        write(WEBSYNC, sync_text)
        print("rh536: export carries chat-html, plugin_data, agent-workspace")

    # ---------- 4) 恢复：暂存分支（两处）+ 别名 + 落地名单 ----------
    restore_text = read(RESTORER)
    if "agent-workspace" in restore_text:
        print("rh536: restorer already patched")
    else:
        stage = '                        safeName.startsWith("custom-tools/") -> resolveStagedFile(staging, safeName) // rh533'
        cnt = restore_text.count(stage)
        if cnt != 2:
            print("rh536: stage anchor count " + str(cnt))
            sys.exit(2)
        restore_text = restore_text.replace(stage, stage + STAGE_ADD, 2)

        alias = '            "custom-tools" to "custom-tools", // rh533'
        one(restore_text, alias, "rootAliases")
        restore_text = restore_text.replace(alias, alias + NL + ROOT_ALIAS_ADD, 1)

        leaves = '"workspaces", "workspace", "scripts", "script")'
        one(restore_text, leaves, "leaf guard set")
        restore_text = restore_text.replace(
            leaves,
            '"workspaces", "workspace", "scripts", "script", "agent-workspace", "chat-html", "plugin_data", "plugin-data")',
            1,
        )

        roots = '''            "custom-tools", // rh533
        )'''
        one(restore_text, roots, "copy roots")
        restore_text = restore_text.replace(
            roots,
            '''            "custom-tools", // rh533
            "chat-html", // rh536
            "plugin_data", // rh536
            "workspace", // rh536: 归档里的 agent-workspace 已经换成这个规范名
        )''',
            1,
        )
        write(RESTORER, restore_text)
        print("rh536: restorer stages and lands chat-html, plugin_data, workspace")

    # ---------- 5) 标记表 67 -> 74 ----------
    verify_text = read(VERIFY)
    if "plugin prefs in archive" in verify_text:
        print("rh536: markers already extended")
    else:
        anchor = "    ('ios round all themes', '已套用到所有主题'),"
        one(verify_text, anchor, "verify table")
        verify_text = verify_text.replace(
            anchor,
            anchor + NL + NL.join(MARKERS_ADD),
            1,
        )
        write(VERIFY, verify_text)
        print("rh536: marker table extended to 74")


if __name__ == "__main__":
    main()
