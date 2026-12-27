#!/usr/bin/env python3
# rhOps485: 补齐"会话重命名 / 删除会话 / 新增-删除模型供应商"三类操作记录。
# 会话两类落在 ConversationRepository（ChatVM、HistoryVM、抽屉改名都汇聚到这里），
# 供应商增删在设置差异里按 id 集合区分，只有"纯新增/纯删除"才单独成条，
# 混合编辑仍归到"修改模型服务配置（N 个）"，避免一条操作刷出五六行。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
REPO = "app/src/main/java/me/rerere/rikkahub/data/repository/ConversationRepository.kt"
VAM = "scripts/verify_apk_markers.py"

# ---------- A) 供应商增删 ----------
J_IMPORT_OLD = """import me.rerere.rikkahub.data.datastore.Settings
"""
J_IMPORT_NEW = """import me.rerere.ai.provider.ProviderSetting
import me.rerere.rikkahub.data.datastore.Settings
"""

J_PROV_OLD = """        // rhOps477: 模型服务配置只记条数，不落 key / baseUrl
        if (before.providers != after.providers) {
            out.add("provider" to ("修改模型服务配置（" + after.providers.size + " 个）"))
        }
"""
J_PROV_NEW = """        // rhOps477: 模型服务配置只记条数，不落 key / baseUrl
        // rhOps485: 纯新增 / 纯删除供应商单独成条（按 id 集合判断），混合编辑仍归到"修改配置"
        if (before.providers != after.providers) {
            val oldIds = before.providers.map { it.id }.toSet()
            val newIds = after.providers.map { it.id }.toSet()
            val added = after.providers.filter { it.id !in oldIds }
            val removed = before.providers.filter { it.id !in newIds }
            if (added.isNotEmpty()) {
                out.add("provider" to ("新增模型供应商：" + providerNames(added)))
            }
            if (removed.isNotEmpty()) {
                out.add("provider" to ("删除模型供应商：" + providerNames(removed)))
            }
            if (added.isEmpty() && removed.isEmpty()) {
                out.add("provider" to ("修改模型服务配置（" + after.providers.size + " 个）"))
            }
        }
"""

J_HELPER_OLD = """    fun describeSettingsChange(before: Settings, after: Settings): List<Pair<String, String>> {
"""
J_HELPER_NEW = """    /** rhOps485: 供应商只记显示名（用户自己起的标签），最多两个 + "等 N 个"。 */
    private fun providerNames(list: List<ProviderSetting>): String {
        val head = list.take(2).joinToString("、") { brief(it.name, 20) }
        return if (list.size > 2) head + " 等 " + list.size + " 个" else head
    }

    fun describeSettingsChange(before: Settings, after: Settings): List<Pair<String, String>> {
"""

# ---------- B) 会话重命名 / 删除 ----------
R_IMPORT_OLD = """import me.rerere.rikkahub.data.files.FilesManager
"""
R_IMPORT_NEW = """import me.rerere.rikkahub.data.files.FilesManager
import me.rerere.rikkahub.data.ops.OpsJournal
"""

R_DELETE_OLD = """        messageFtsManager.deleteConversation(conversation.id.toString())
        filesManager.deleteChatFiles(fullConversation.files)
    }
"""
R_DELETE_NEW = """        messageFtsManager.deleteConversation(conversation.id.toString())
        filesManager.deleteChatFiles(fullConversation.files)
        // rhOps485: 删除会话记一行（标题只留 30 字，不记会话 id）
        runCatching {
            val title = fullConversation.title
            OpsJournal.record(
                null,
                "conversation",
                if (title.isBlank()) "删除会话（无标题）" else "删除会话：" + OpsJournal.brief(title, 30)
            )
        }
    }
"""

R_RENAME_OLD = """    suspend fun renameConversation(conversationId: Uuid, title: String) {
        conversationDAO.updateTitle(conversationId.toString(), title)
        messageFtsManager.updateConversationTitle(conversationId.toString(), title)
    }
"""
R_RENAME_NEW = """    suspend fun renameConversation(conversationId: Uuid, title: String) {
        conversationDAO.updateTitle(conversationId.toString(), title)
        messageFtsManager.updateConversationTitle(conversationId.toString(), title)
        // rhOps485: 重命名记一行（同一个会话反复改标题会被 2 秒去重合并）
        runCatching {
            OpsJournal.record(null, "conversation", "重命名会话：" + OpsJournal.brief(title, 30))
        }
    }
"""

# ---------- C) 标记门禁跟上新文案 ----------
VAM_OLD = """    ('ops synced counter copy', '累计记录'),
]
"""
VAM_NEW = """    ('ops synced counter copy', '累计记录'),
    # rhOps485: 会话重命名 / 删除会话 / 供应商增删 四条新文案
    ('ops conversation rename', '重命名会话：'),
    ('ops conversation delete', '删除会话：'),
    ('ops provider add', '新增模型供应商：'),
    ('ops provider remove', '删除模型供应商：'),
]
"""

TARGETS = [
    (JOURNAL, "rhOps485: 纯新增", [(J_IMPORT_OLD, J_IMPORT_NEW), (J_PROV_OLD, J_PROV_NEW), (J_HELPER_OLD, J_HELPER_NEW)]),
    (REPO, "import me.rerere.rikkahub.data.ops.OpsJournal", [(R_IMPORT_OLD, R_IMPORT_NEW)]),
    (REPO, "rhOps485: 删除会话记一行", [(R_DELETE_OLD, R_DELETE_NEW)]),
    (REPO, "rhOps485: 重命名记一行", [(R_RENAME_OLD, R_RENAME_NEW)]),
    (VAM, "ops conversation rename", [(VAM_OLD, VAM_NEW)]),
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

print("RESULT:OK rhOps485")
