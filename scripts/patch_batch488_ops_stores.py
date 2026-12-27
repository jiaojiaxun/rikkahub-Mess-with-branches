#!/usr/bin/env python3
# rhOps488: 另外四个"开关/权限"存储也要留痕——浏览器工具开关、插件启停、
# 聊天皮肤开关、存储目录授权。它们都不走 Settings，只挂设置钩子抓不到。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROWSER = "app/src/main/java/me/rerere/rikkahub/browser/BrowserPreferences.kt"
PLUGIN = "app/src/main/java/me/rerere/rikkahub/plugin/repository/PluginRepository.kt"
SKIN = "app/src/main/java/me/rerere/rikkahub/data/ai/tools/local/ChatHtmlSkinStore.kt"
GRANT = "app/src/main/java/me/rerere/rikkahub/data/storage/StorageVolumeGrantStore.kt"
VAM = "scripts/verify_apk_markers.py"

# ---------- 1) 浏览器工具开关 ----------
B_IMPORT_OLD = """import androidx.datastore.preferences.preferencesDataStore
"""
B_IMPORT_NEW = """import androidx.datastore.preferences.preferencesDataStore
import me.rerere.rikkahub.data.ops.OpsJournal
"""

B_BODY_OLD = """    suspend fun setToolEnabled(toolName: String, enabled: Boolean) {
        store.edit { it[keyFor(toolName)] = enabled }
    }
"""
B_BODY_NEW = """    suspend fun setToolEnabled(toolName: String, enabled: Boolean) {
        // rhOps488: 浏览器单个工具的开关也是权限开关，留痕
        runCatching {
            OpsJournal.record(
                null,
                "permission",
                (if (enabled) "开启浏览器工具：" else "关闭浏览器工具：") + OpsJournal.brief(toolName, 24)
            )
        }
        store.edit { it[keyFor(toolName)] = enabled }
    }
"""

# ---------- 2) 插件启停 ----------
P_IMPORT_OLD = """import me.rerere.rikkahub.plugin.model.PluginFolder
"""
P_IMPORT_NEW = """import me.rerere.rikkahub.data.ops.OpsJournal
import me.rerere.rikkahub.plugin.model.PluginFolder
"""

P_BODY_OLD = """    suspend fun setPluginEnabled(pluginId: String, enabled: Boolean) {
        context.dataStore.edit { prefs ->
"""
P_BODY_NEW = """    suspend fun setPluginEnabled(pluginId: String, enabled: Boolean) {
        // rhOps488: 插件启停留痕
        runCatching {
            OpsJournal.record(
                context,
                "permission",
                (if (enabled) "启用插件：" else "停用插件：") + OpsJournal.brief(pluginId, 32)
            )
        }
        context.dataStore.edit { prefs ->
"""

# ---------- 3) 聊天皮肤开关 ----------
S_IMPORT_OLD = """import me.rerere.rikkahub.AppScope
"""
S_IMPORT_NEW = """import me.rerere.rikkahub.AppScope
import me.rerere.rikkahub.data.ops.OpsJournal
"""

S_ACTIVE_OLD = """    fun setActive(skinId: String) {
        scope.launch {
            appContext.chatHtmlSkinDataStore.edit { prefs ->
"""
S_ACTIVE_NEW = """    fun setActive(skinId: String) {
        // rhOps488: 换聊天皮肤也是主题类操作
        runCatching { OpsJournal.record(appContext, "theme", "切换聊天皮肤：" + OpsJournal.brief(skinId, 24)) }
        scope.launch {
            appContext.chatHtmlSkinDataStore.edit { prefs ->
"""

S_MODE_OLD = """    fun setMode(enabled: Boolean) {
        scope.launch {
            appContext.chatHtmlSkinDataStore.edit { prefs ->
                prefs[Keys.MODE_ENABLED] = enabled
"""
S_MODE_NEW = """    fun setMode(enabled: Boolean) {
        // rhOps488: 聊天皮肤总开关
        runCatching {
            OpsJournal.record(appContext, "theme", if (enabled) "开启聊天皮肤" else "关闭聊天皮肤")
        }
        scope.launch {
            appContext.chatHtmlSkinDataStore.edit { prefs ->
                prefs[Keys.MODE_ENABLED] = enabled
"""

# ---------- 4) 存储目录授权 ----------
G_IMPORT_OLD = """import android.content.Context
"""
G_IMPORT_NEW = """import android.content.Context
import me.rerere.rikkahub.data.ops.OpsJournal
"""

G_ADD_OLD = """    suspend fun add(grant: Grant) {
        store.edit { p ->
"""
G_ADD_NEW = """    suspend fun add(grant: Grant) {
        // rhOps488: 授权一个目录（持久化 URI 权限）留痕，只记显示名
        runCatching {
            OpsJournal.record(
                context,
                "permission",
                "授权存储目录：" + OpsJournal.brief(grant.displayName.ifBlank { grant.authority }, 20)
            )
        }
        store.edit { p ->
"""

G_REMOVE_OLD = """    suspend fun remove(contentUri: String) {
        store.edit { p ->
"""
G_REMOVE_NEW = """    suspend fun remove(contentUri: String) {
        // rhOps488: 撤销目录授权留痕（只记末段，不落完整路径）
        runCatching {
            OpsJournal.record(
                context,
                "permission",
                "撤销存储目录授权：" + OpsJournal.brief(contentUri.substringAfterLast('/'), 20)
            )
        }
        store.edit { p ->
"""

# ---------- 5) 标记 ----------
VAM_OLD = """    ('ops mcp off', '停用 MCP 服务：'),
]
"""
VAM_NEW = """    ('ops mcp off', '停用 MCP 服务：'),
    # rhOps488: 浏览器工具 / 插件 / 聊天皮肤 / 存储授权
    ('ops browser tool', '开启浏览器工具：'),
    ('ops plugin enable', '启用插件：'),
    ('ops chat skin', '开启聊天皮肤'),
    ('ops storage grant', '授权存储目录：'),
]
"""

TARGETS = [
    (BROWSER, "rhOps488: 浏览器", [(B_IMPORT_OLD, B_IMPORT_NEW), (B_BODY_OLD, B_BODY_NEW)]),
    (PLUGIN, "rhOps488: 插件", [(P_IMPORT_OLD, P_IMPORT_NEW), (P_BODY_OLD, P_BODY_NEW)]),
    (SKIN, "rhOps488: 聊天皮肤", [(S_IMPORT_OLD, S_IMPORT_NEW), (S_ACTIVE_OLD, S_ACTIVE_NEW), (S_MODE_OLD, S_MODE_NEW)]),
    (GRANT, "撤销存储目录授权：", [(G_IMPORT_OLD, G_IMPORT_NEW), (G_ADD_OLD, G_ADD_NEW), (G_REMOVE_OLD, G_REMOVE_NEW)]),
    (VAM, "ops storage grant", [(VAM_OLD, VAM_NEW)]),
]


def apply(rel, mark, pairs):
    full = os.path.join(ROOT, rel)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if mark in text:
        print("SKIP " + rel)
        return
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT count=" + str(text.count(old)) + " in " + rel + " :: " + repr(old[:60]))
            sys.exit(1)
    for old, new in pairs:
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + rel)


for rel, mark, pairs in TARGETS:
    apply(rel, mark, pairs)

print("RESULT:OK rhOps488")
