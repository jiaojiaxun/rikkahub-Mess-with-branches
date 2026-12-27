#!/usr/bin/env python3
# rhOps487: 全局开关 + MCP 启停/增删也逐条记，别都退回"修改了应用设置"。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
VAM = "scripts/verify_apk_markers.py"

J_IMPORT_OLD = """import me.rerere.rikkahub.data.model.Assistant
"""
J_IMPORT_NEW = """import me.rerere.rikkahub.data.ai.mcp.McpServerConfig
import me.rerere.rikkahub.data.model.Assistant
"""

J_TAIL_OLD = """        if (before.chatModelId != after.chatModelId) out.add("model" to "切换对话模型")
        return out
    }
"""
J_TAIL_NEW = """        if (before.chatModelId != after.chatModelId) out.add("model" to "切换对话模型")
        // rhOps487: 全局开关与 MCP 启停，能报出具体名字的就不写"修改了应用设置"
        globalSwitches(before, after, out)
        out.addAll(mcpSwitches(before.mcpServers, after.mcpServers))
        return out
    }

    /** rhOps487: 全局布尔开关逐条差异。只报开关，不碰密码/端口这类配置。 */
    private fun globalSwitches(
        before: Settings,
        after: Settings,
        out: MutableList<Pair<String, String>>,
    ) {
        if (before.iosDesignEnabled != after.iosDesignEnabled) {
            globalToggle(out, "iOS 外观", after.iosDesignEnabled)
        }
        if (before.dynamicColor != after.dynamicColor) {
            globalToggle(out, "动态取色", after.dynamicColor)
        }
        if (before.developerMode != after.developerMode) {
            globalToggle(out, "开发者模式", after.developerMode)
        }
        if (before.enableSuggestion != after.enableSuggestion) {
            globalToggle(out, "消息建议", after.enableSuggestion)
        }
        if (before.enableAutoCompaction != after.enableAutoCompaction) {
            globalToggle(out, "自动压缩上下文", after.enableAutoCompaction)
        }
        if (before.enableWebFetchTools != after.enableWebFetchTools) {
            globalToggle(out, "网页抓取工具", after.enableWebFetchTools)
        }
        if (before.shareHeartRateWithAI != after.shareHeartRateWithAI) {
            globalToggle(out, "共享心率", after.shareHeartRateWithAI)
        }
        if (before.webServerEnabled != after.webServerEnabled) {
            globalToggle(out, "内置 Web 服务", after.webServerEnabled)
        }
        if (before.webServerJwtEnabled != after.webServerJwtEnabled) {
            globalToggle(out, "Web 服务访问密码", after.webServerJwtEnabled)
        }
        if (before.webServerLocalhostOnly != after.webServerLocalhostOnly) {
            globalToggle(out, "Web 服务仅本机", after.webServerLocalhostOnly)
        }
    }

    private fun globalToggle(out: MutableList<Pair<String, String>>, label: String, on: Boolean) {
        out.add("settings" to ((if (on) "打开开关：" else "关闭开关：") + label))
    }

    /** rhOps487: MCP 服务的增删与启停（能对上 id 就说名字，最多 6 条）。 */
    private fun mcpSwitches(
        before: List<McpServerConfig>,
        after: List<McpServerConfig>,
    ): List<Pair<String, String>> {
        if (before == after) return emptyList()
        val out = ArrayList<Pair<String, String>>(4)
        val oldById = before.associateBy { it.id }
        val newIds = after.map { it.id }.toSet()
        after.forEach { s ->
            val name = brief(s.commonOptions.name.ifBlank { "未命名 MCP 服务" }, 20)
            val old = oldById[s.id]
            if (old == null) {
                out.add("assistant" to ("新增 MCP 服务：" + name))
            } else if (old.commonOptions.enable != s.commonOptions.enable) {
                out.add("assistant" to ((if (s.commonOptions.enable) "启用 MCP 服务：" else "停用 MCP 服务：") + name))
            }
        }
        before.filter { it.id !in newIds }.take(2).forEach {
            out.add("assistant" to ("删除 MCP 服务：" + brief(it.commonOptions.name.ifBlank { "未命名 MCP 服务" }, 20)))
        }
        if (out.isEmpty()) out.add("assistant" to ("修改 MCP 服务配置（" + after.size + " 个）"))
        return if (out.size > 6) ArrayList(out.subList(0, 6)) else out
    }
"""

VAM_OLD = """    ('ops workspace ask', '工作区工具改为每次确认：'),
]
"""
VAM_NEW = """    ('ops workspace ask', '工作区工具改为每次确认：'),
    # rhOps487: 全局开关 + MCP 启停
    ('ops global on', '打开开关：'),
    ('ops global off', '关闭开关：'),
    ('ops mcp on', '启用 MCP 服务：'),
    ('ops mcp off', '停用 MCP 服务：'),
]
"""

TARGETS = [
    (JOURNAL, "rhOps487: 全局开关", [(J_IMPORT_OLD, J_IMPORT_NEW), (J_TAIL_OLD, J_TAIL_NEW)]),
    (VAM, "ops mcp on", [(VAM_OLD, VAM_NEW)]),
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

print("RESULT:OK rhOps487")
