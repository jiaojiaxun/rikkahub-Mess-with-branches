#!/usr/bin/env python3
# rhOps486: "开关权限啥的都要"——把助手级开关和工作区级工具授权也记下来。
# 1) 助手级：本地工具开/关、MCP 绑定、技能、联网搜索、长期/短期记忆、快速路由，逐个说清是哪个助手
# 2) 工作区级：WorkspaceRepository.setToolApproval（原来明确不记）现在记"免确认 / 每次确认"
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
WSREPO = "app/src/main/java/me/rerere/rikkahub/data/repository/WorkspaceRepository.kt"
VAM = "scripts/verify_apk_markers.py"

# ---------- A) 助手级开关 ----------
J_IMPORT_OLD = """import me.rerere.ai.provider.ProviderSetting
"""
J_IMPORT_NEW = """import me.rerere.ai.provider.ProviderSetting
import me.rerere.rikkahub.data.model.Assistant
"""

J_ASSIST_OLD = """        if (before.assistants != after.assistants) {
            out.add("assistant" to ("修改助手配置或权限（" + after.assistants.size + " 个助手）"))
        }
"""
J_ASSIST_NEW = """        if (before.assistants != after.assistants) {
            // rhOps486: 能说清是哪个开关就逐条说，说不清才退回概括
            val switches = assistantSwitches(before.assistants, after.assistants)
            if (switches.isEmpty()) {
                out.add("assistant" to ("修改助手配置或权限（" + after.assistants.size + " 个助手）"))
            } else {
                out.addAll(switches)
            }
        }
"""

J_HELPER_OLD = """    /** rhOps485: 供应商只记显示名（用户自己起的标签），最多两个 + \"等 N 个\"。 */
"""
J_HELPER_NEW = """    /**
     * rhOps486: 助手级开关的逐条差异。只报开关类字段，纯文案/提示词改动交给调用方的概括条目，
     * 一次最多 6 条，避免一条设置写入刷出十几行。
     */
    private fun assistantSwitches(before: List<Assistant>, after: List<Assistant>): List<Pair<String, String>> {
        val out = ArrayList<Pair<String, String>>(4)
        val beforeById = before.associateBy { it.id }
        after.forEach { a ->
            val b = beforeById[a.id] ?: return@forEach
            val who = brief(a.name.ifBlank { "未命名助手" }, 16)
            val oldTools = b.localTools.toSet()
            val newTools = a.localTools.toSet()
            (newTools - oldTools).take(3).forEach {
                out.add("assistant" to ("开启本地工具（" + it + "，" + who + "）"))
            }
            (oldTools - newTools).take(3).forEach {
                out.add("assistant" to ("关闭本地工具（" + it + "，" + who + "）"))
            }
            if (b.mcpServers != a.mcpServers) {
                out.add("assistant" to ("修改 MCP 服务绑定（" + a.mcpServers.size + " 个，" + who + "）"))
            }
            if (b.enabledSkills != a.enabledSkills) {
                out.add("assistant" to ("修改启用技能（" + a.enabledSkills.size + " 个，" + who + "）"))
            }
            addToggle(out, who, "联网搜索", b.enableWebSearch, a.enableWebSearch)
            addToggle(out, who, "长期记忆", b.enableMemory, a.enableMemory)
            addToggle(out, who, "短期记忆", b.enableShortMemory, a.enableShortMemory)
            addToggle(out, who, "快速路由", b.fastPathRouterEnabled, a.fastPathRouterEnabled)
        }
        return if (out.size > 6) ArrayList(out.subList(0, 6)) else out
    }

    private fun addToggle(
        out: MutableList<Pair<String, String>>,
        who: String,
        label: String,
        before: Boolean,
        after: Boolean,
    ) {
        if (before == after) return
        out.add("assistant" to ((if (after) "开启" else "关闭") + label + "（" + who + "）"))
    }

    /** rhOps485: 供应商只记显示名（用户自己起的标签），最多两个 + \"等 N 个\"。 */
"""

# ---------- B) 工作区级工具授权 ----------
W_IMPORT_OLD = """import me.rerere.rikkahub.data.model.SshWorkspaceDraft
"""
W_IMPORT_NEW = """import me.rerere.rikkahub.data.model.SshWorkspaceDraft
import me.rerere.rikkahub.data.ops.OpsJournal
"""

W_CALL_OLD = """    suspend fun setToolApproval(id: String, toolName: String, needsApproval: Boolean): Boolean {
        val workspace = dao.getById(id) ?: return false
        val overrides = workspace.toolApprovalOverrides() + (toolName to needsApproval)
"""
W_CALL_NEW = """    suspend fun setToolApproval(id: String, toolName: String, needsApproval: Boolean): Boolean {
        val workspace = dao.getById(id) ?: return false
        // rhOps486: 工作区级工具授权也要留痕（原来这条路径明确不记）
        runCatching {
            OpsJournal.record(
                null,
                "permission",
                (if (needsApproval) "工作区工具改为每次确认：" else "工作区工具授权免确认：") +
                    OpsJournal.brief(toolName, 24)
            )
        }
        val overrides = workspace.toolApprovalOverrides() + (toolName to needsApproval)
"""

# ---------- C) 标记 ----------
VAM_OLD = """    ('ops provider remove', '删除模型供应商：'),
]
"""
VAM_NEW = """    ('ops provider remove', '删除模型供应商：'),
    # rhOps486: 助手级开关 + 工作区级授权
    ('ops assistant tool on', '开启本地工具（'),
    ('ops assistant tool off', '关闭本地工具（'),
    ('ops workspace grant', '工作区工具授权免确认：'),
    ('ops workspace ask', '工作区工具改为每次确认：'),
]
"""

TARGETS = [
    (JOURNAL, "rhOps486: 助手级开关", [(J_IMPORT_OLD, J_IMPORT_NEW), (J_ASSIST_OLD, J_ASSIST_NEW), (J_HELPER_OLD, J_HELPER_NEW)]),
    (WSREPO, "rhOps486: 工作区级工具授权", [(W_IMPORT_OLD, W_IMPORT_NEW), (W_CALL_OLD, W_CALL_NEW)]),
    (VAM, "ops workspace grant", [(VAM_OLD, VAM_NEW)]),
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

print("RESULT:OK rhOps486")
