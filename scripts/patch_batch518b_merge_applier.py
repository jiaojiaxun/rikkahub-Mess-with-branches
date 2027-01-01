#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh518b: 备份合并的"标题回落必须验血缘" + 合并写库不再丢数据。

承接 rh518a（枚举与指纹 API 由 a 定义，CI 按 sort -V 先跑 a）。
  - BackupMergeScanner：同名回落只当候选，指纹确认血缘才算本地有这条对话（否则当新对话加入）；
  - MergeDecisionApplier：合并版本只换节点、对话行保持本地；坏 JSON 保留本地；
    补齐 config / parent_chat_id / 记忆的 conversation_id；父对话无效则断开。

零反斜杠：换行一律 chr(10)。重跑 SKIP。
"""

import io
import os
import sys

NL = chr(10)

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/data/sync/merge')
UI = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup')
SCANNER = os.path.join(MERGE, 'BackupMergeScanner.kt')
APPLIER = os.path.join(MERGE, 'MergeDecisionApplier.kt')

TAG = 'rh518b'

TOUCHED = [SCANNER, APPLIER]


def fail(msg):
    print('::error title=' + TAG + '::' + msg)
    sys.exit(0)

def read(path):
    if not os.path.isfile(path):
        fail('file missing: ' + path)
    return io.open(path, encoding='utf-8').read()

def write(path, text):
    io.open(path, 'w', encoding='utf-8', newline=chr(10)).write(text)

def replace_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fail(tag + ' anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


# ----------------------------------------------------------------- 4. 扫描回落

def patch_scanner(text):
    # 4.1 同名候选留多份
    old = '            val localIdByBaseTitle = appDatabase.conversationDao().getAllIdTitles()'
    new = ('            // rh518: 同名候选可能有多条，全部留着，逐个用消息指纹验证血缘。' + NL +
           '            val localIdByBaseTitle: Map<String, List<String>> = appDatabase.conversationDao().getAllIdTitles()')
    text = replace_once(text, old, new, 'scanner.type')

    # 4.2 去掉只取第一条
    old = ('                .groupBy({ stripForkSuffix(it.title) }, { it.id })' + NL +
           '                .mapValues { it.value.first() }' + NL)
    new = '                .groupBy({ stripForkSuffix(it.title) }, { it.id })' + NL
    text = replace_once(text, old, new, 'scanner.groupby')

    # 4.3 回落匹配 = 候选 + 指纹确认
    old = ('            val conversationItems = stagedConversations.map { backupConv ->' + NL +
           '                val localEntity = localEntities[backupConv.id]' + NL +
           '                    ?: localIdByBaseTitle[stripForkSuffix(backupConv.title)]' + NL +
           '                        ?.let { matchedId ->' + NL +
           '                            appDatabase.conversationDao().getConversationById(matchedId)' + NL +
           '                        } // rhMergeIgnorePlusN' + NL +
           '                val localSnapshot = localEntity?.let { entity ->' + NL +
           '                    toSnapshot(entity, (localNodes[entity.id] ?: appDatabase.messageNodeDao().getNodesOfConversation(entity.id)))' + NL +
           '                }')
    new = ('            // rh518: 必须是 suspend——里面会调 Room 的 suspend DAO。' + NL +
           '            suspend fun snapshotOf(entity: ConversationEntity): MergeConversationSnapshot = toSnapshot(' + NL +
           '                entity,' + NL +
           '                localNodes[entity.id] ?: appDatabase.messageNodeDao().getNodesOfConversation(entity.id),' + NL +
           '            )' + NL + NL +
           '            val conversationItems = stagedConversations.map { backupConv ->' + NL +
           '                val byId = localEntities[backupConv.id]?.let { snapshotOf(it) }' + NL +
           '                // rh518: 同名回落只是候选，必须指纹确认血缘；一条相同消息都没有就当本地没有这条对话。' + NL +
           '                val byTitle = if (byId != null) {' + NL +
           '                    null' + NL +
           '                } else {' + NL +
           '                    localIdByBaseTitle[stripForkSuffix(backupConv.title)]' + NL +
           '                        ?.asSequence()' + NL +
           '                        ?.mapNotNull { candidateId ->' + NL +
           '                            appDatabase.conversationDao().getConversationById(candidateId)' + NL +
           '                                ?.let { snapshotOf(it) }' + NL +
           '                        }' + NL +
           '                        ?.firstOrNull { candidate ->' + NL +
           '                            ConversationMergeAnalyzer.isSameConversation(candidate, backupConv)' + NL +
           '                        }' + NL +
           '                }' + NL +
           '                val localSnapshot = byId ?: byTitle // rhMergeIgnorePlusN')
    return replace_once(text, old, new, 'scanner.fallback')


# ----------------------------------------------------------------- 5. 写库

def patch_applier(text):
    # 5.1 结果统计
    old = ('    val skipped: Int = 0,' + NL + ') {')
    new = ('    val skipped: Int = 0,' + NL +
           '    // rh518: 「合并版本」里某个节点 JSON 读不出来、已保留本地原样的节点数（不是失败，但要让人看见）' + NL +
           '    val versionKeptLocal: Int = 0,' + NL +
           ') {')
    text = replace_once(text, old, new, 'applier.result')

    old = ('    fun summary(): String =' + NL +
           '        "导入 $imported，替换 $replaced，保留本地 $keptLocal，并存 $forked，合并版本 $versionsMerged，跳过 $skipped"')
    new = ('    fun summary(): String {' + NL +
           '        val base = "导入 $imported，替换 $replaced，保留本地 $keptLocal，并存 $forked，合并版本 $versionsMerged，跳过 $skipped"' + NL +
           '        // rh518: 有节点没能合并时明确说出来，不静默' + NL +
           '        return if (versionKeptLocal > 0) {' + NL +
           '            base + "，有 " + versionKeptLocal + " 个节点内容读不出来已保留本地"' + NL +
           '        } else {' + NL +
           '            base' + NL +
           '        }' + NL +
           '    }')
    text = replace_once(text, old, new, 'applier.summary')

    # 5.2 事务前预读合法父对话集合
    old = ('            var imported = 0' + NL +
           '            var replaced = 0')
    new = ('            // rh518: 父对话/记忆归属的合法集合 = 本地已有 + 本次真正会写入的备份对话（含顺序无关）。' + NL +
           '            val localConversationIds = appDatabase.conversationDao().getAllIds().toSet()' + NL +
           '            val writtenConversationIds = importedConversations' + NL +
           '                .filter { conv ->' + NL +
           '                    (decisions[conv.entity.id]?.decision ?: ConversationMergeDecision.IMPORT) !=' + NL +
           '                        ConversationMergeDecision.SKIP' + NL +
           '                }' + NL +
           '                .map { conv -> conv.entity.id }' + NL +
           '                .toSet()' + NL +
           '            val validConversationIds = localConversationIds + writtenConversationIds' + NL + NL +
           '            var imported = 0' + NL +
           '            var replaced = 0')
    text = replace_once(text, old, new, 'applier.preload')

    old = ('            var versionsMerged = 0' + NL + '            var skipped = 0')
    new = ('            var versionsMerged = 0' + NL + '            var skipped = 0' + NL + '            var versionKeptLocal = 0')
    text = replace_once(text, old, new, 'applier.counter')

    # 5.3 sanitizeEntity 调用
    old = '                    val entity = sanitizeEntity(importedConv.entity, validAssistantIds, defaultAssistantId, validFolderIds)'
    new = ('                    val entity = sanitizeEntity(' + NL +
           '                        importedConv.entity, validAssistantIds, defaultAssistantId, validFolderIds,' + NL +
           '                        validConversationIds,' + NL +
           '                    )')
    text = replace_once(text, old, new, 'applier.sanitize.call')

    # 5.4 MERGE_VERSIONS 分支
    old = ('                        ConversationMergeDecision.MERGE_VERSIONS -> {' + NL +
           '                            val merged = mergeVersionsWithLocal(importedConv, mergeLocalData[importedConv.entity.id])' + NL +
           '                            if (merged != null) {' + NL +
           '                                writeConversation(target, entity, merged, remapNodeIds = false)' + NL +
           '                                versionsMerged++' + NL +
           '                            } else {' + NL +
           '                                keptLocal++' + NL +
           '                            }' + NL +
           '                        }')
    new = ('                        ConversationMergeDecision.MERGE_VERSIONS -> {' + NL +
           '                            val merged = mergeVersionsWithLocal(importedConv, mergeLocalData[importedConv.entity.id])' + NL +
           '                            if (merged != null) {' + NL +
           '                                // rh518: 只换消息节点；对话行（标题/置顶/文件夹/提示词/config/父对话）保持本地' + NL +
           '                                val localUpdateAt = mergeLocalData[importedConv.entity.id]?.first ?: entity.updateAt' + NL +
           '                                writeMergedVersions(target, entity, merged.nodes, localUpdateAt)' + NL +
           '                                versionKeptLocal += merged.keptLocal' + NL +
           '                                versionsMerged++' + NL +
           '                            } else {' + NL +
           '                                keptLocal++' + NL +
           '                            }' + NL +
           '                        }')
    text = replace_once(text, old, new, 'applier.mergeversions')

    # 5.5 结果
    old = ('                skipped = skipped,' + NL + '            )')
    new = ('                skipped = skipped,' + NL + '                versionKeptLocal = versionKeptLocal,' + NL + '            )')
    text = replace_once(text, old, new, 'applier.result.use')

    # 5.6 sanitizeEntity 签名 + 父对话兜底
    old = ('    /** P3：悬挂引用兜底——助手不存在则挂到默认助手，文件夹不存在则移出。 */' + NL +
           '    private fun sanitizeEntity(' + NL +
           '        entity: ConversationRow,' + NL +
           '        validAssistantIds: Set<String>,' + NL +
           '        defaultAssistantId: String,' + NL +
           '        validFolderIds: Set<String>,' + NL +
           '    ): ConversationRow {')
    new = ('    /** P3：悬挂引用兜底——助手不存在则挂到默认助手，文件夹不存在则移出。 */' + NL +
           '    // rh518: 再补一条——父对话不在"本地 + 本次写入"里，就把 parent_chat_id 清空，' + NL +
           '    // 否则子对话会挂在看不见的父上（既进不了列表也点不开）。' + NL +
           '    private fun sanitizeEntity(' + NL +
           '        entity: ConversationRow,' + NL +
           '        validAssistantIds: Set<String>,' + NL +
           '        defaultAssistantId: String,' + NL +
           '        validFolderIds: Set<String>,' + NL +
           '        validConversationIds: Set<String>,' + NL +
           '    ): ConversationRow {')
    text = replace_once(text, old, new, 'applier.sanitize.signature')

    old = ('        if (fixed.folderId.isNotEmpty() && fixed.folderId !in validFolderIds) {' + NL +
           '            fixed = fixed.copy(folderId = "")' + NL +
           '        }' + NL +
           '        return fixed')
    new = ('        if (fixed.folderId.isNotEmpty() && fixed.folderId !in validFolderIds) {' + NL +
           '            fixed = fixed.copy(folderId = "")' + NL +
           '        }' + NL +
           '        // rh518: 父对话不存在 -> 断开父子关系，按顶层对话导入' + NL +
           '        if (fixed.parentChatId.isNotEmpty() && fixed.parentChatId !in validConversationIds) {' + NL +
           '            Log.w(TAG, "对话 " + fixed.id + " 的父对话 " + fixed.parentChatId + " 不存在，按顶层对话导入")' + NL +
           '            fixed = fixed.copy(parentChatId = "")' + NL +
           '        }' + NL +
           '        return fixed')
    text = replace_once(text, old, new, 'applier.sanitize.parent')

    # 5.7 mergeVersionsWithLocal 返回值 + 失败保留本地
    old = ('    /** MERGE_VERSIONS：用事务前预读的本地节点做版本并集；结构已变则返回 null（降级保留本地）。 */' + NL +
           '    private fun mergeVersionsWithLocal(' + NL +
           '        importedConv: ImportedConversation,' + NL +
           '        localData: Pair<Long, List<MessageNodeEntity>>?,' + NL +
           '    ): List<ImportedNode>? {')
    new = ('    /** rh518: 合并版本的结果（节点列表 + 因 JSON 读不出来而保留本地的节点数）。 */' + NL +
           '    private data class MergedVersions(val nodes: List<ImportedNode>, val keptLocal: Int)' + NL + NL +
           '    /** MERGE_VERSIONS：用事务前预读的本地节点做版本并集；结构已变则返回 null（降级保留本地）。 */' + NL +
           '    private fun mergeVersionsWithLocal(' + NL +
           '        importedConv: ImportedConversation,' + NL +
           '        localData: Pair<Long, List<MessageNodeEntity>>?,' + NL +
           '    ): MergedVersions? {')
    text = replace_once(text, old, new, 'applier.merged.signature')

    old = ('        val backupNewer = importedConv.entity.updateAt > localUpdateAt' + NL +
           '        return importedConv.nodes.map { backupNode ->' + NL +
           '            val localNode = localById.getValue(backupNode.id)' + NL +
           '            val merged = NodeVersionMerger.merge(' + NL +
           '                localMessagesJson = localNode.messages,' + NL +
           '                localSelectIndex = localNode.selectIndex,' + NL +
           '                backupMessagesJson = backupNode.messages,' + NL +
           '                backupSelectIndex = backupNode.selectIndex,' + NL +
           '                preferBackupSelection = backupNewer,' + NL +
           '            )' + NL +
           '            if (merged == null) {' + NL +
           '                backupNode' + NL +
           '            } else {' + NL +
           '                backupNode.copy(messages = merged.first, selectIndex = merged.second)' + NL +
           '            }' + NL +
           '        }' + NL +
           '    }')
    new = ('        val backupNewer = importedConv.entity.updateAt > localUpdateAt' + NL +
           '        var keptLocal = 0' + NL +
           '        val nodes = importedConv.nodes.map { backupNode ->' + NL +
           '            val localNode = localById.getValue(backupNode.id)' + NL +
           '            val merged = NodeVersionMerger.merge(' + NL +
           '                localMessagesJson = localNode.messages,' + NL +
           '                localSelectIndex = localNode.selectIndex,' + NL +
           '                backupMessagesJson = backupNode.messages,' + NL +
           '                backupSelectIndex = backupNode.selectIndex,' + NL +
           '                preferBackupSelection = backupNewer,' + NL +
           '            )' + NL +
           '            if (merged == null) {' + NL +
           '                // rh518: 合并不了（某一侧 JSON 读不出来）时保留本地原样。' + NL +
           '                // 旧实现这里写回 backupNode，等于用备份的坏数据顶掉本地好内容。' + NL +
           '                keptLocal++' + NL +
           '                ImportedNode(' + NL +
           '                    id = localNode.id,' + NL +
           '                    conversationId = localNode.conversationId,' + NL +
           '                    nodeIndex = localNode.nodeIndex,' + NL +
           '                    messages = localNode.messages,' + NL +
           '                    selectIndex = localNode.selectIndex,' + NL +
           '                )' + NL +
           '            } else {' + NL +
           '                backupNode.copy(messages = merged.first, selectIndex = merged.second)' + NL +
           '            }' + NL +
           '        }' + NL +
           '        return MergedVersions(nodes, keptLocal)' + NL +
           '    }' + NL + NL +
           '    /**' + NL +
           '     * rh518: 「合并版本」只替换消息节点，不动对话行。' + NL +
           '     * 旧实现走 writeConversation（整行 REPLACE），会把本地改过的标题、置顶、文件夹、' + NL +
           '     * 自定义提示词、会话配置、父对话一起换成备份里的旧值。' + NL +
           '     */' + NL +
           '    private fun writeMergedVersions(' + NL +
           '        target: SupportSQLiteDatabase,' + NL +
           '        entity: ConversationRow,' + NL +
           '        nodes: List<ImportedNode>,' + NL +
           '        localUpdateAt: Long,' + NL +
           '    ) {' + NL +
           '        val exists = target.query("SELECT 1 FROM ConversationEntity WHERE id = ? LIMIT 1", arrayOf(entity.id))' + NL +
           '            .use { it.moveToFirst() }' + NL +
           '        if (exists) {' + NL +
           '            // 只更新节点 id 列表与时间（让它排到最新），其它列保持本地值' + NL +
           '            target.update(' + NL +
           '                "ConversationEntity",' + NL +
           '                ContentValues().apply {' + NL +
           '                    put("nodes", entity.nodes)' + NL +
           '                    put("update_at", maxOf(localUpdateAt, entity.updateAt))' + NL +
           '                },' + NL +
           '                "id = ?",' + NL +
           '                arrayOf(entity.id),' + NL +
           '            )' + NL +
           '        } else {' + NL +
           '            insertConversationRow(target, entity)' + NL +
           '        }' + NL +
           '        target.delete("message_node", "conversation_id = ?", arrayOf(entity.id))' + NL +
           '        nodes.forEach { node -> insertNodeRow(target, node.copy(conversationId = entity.id)) }' + NL +
           '    }')
    text = replace_once(text, old, new, 'applier.merged.body')

    # 5.8 对话行两列
    old = ('        val folderId: String,' + NL +
           '        val chatModelId: String,' + NL +
           '    )')
    new = ('        val folderId: String,' + NL +
           '        val chatModelId: String,' + NL +
           '        // rh518: 这两列以前从不读也不写 -> 会话配置回退、子对话变孤儿' + NL +
           '        val config: String = "",' + NL +
           '        val parentChatId: String = "",' + NL +
           '    )')
    text = replace_once(text, old, new, 'applier.row')

    # 5.9 读两列
    old = ('                        chatModelId = cursor.string("chat_model_id").orEmpty(),' + NL +
           '                    ),' + NL +
           '                    nodes = readNodes(source, id),')
    new = ('                        chatModelId = cursor.string("chat_model_id").orEmpty(),' + NL +
           '                        config = cursor.string("config").orEmpty(),' + NL +
           '                        parentChatId = cursor.string("parent_chat_id").orEmpty(),' + NL +
           '                    ),' + NL +
           '                    nodes = readNodes(source, id),')
    text = replace_once(text, old, new, 'applier.read.cols')

    # 5.10 写两列
    old = ('            put("chat_model_id", entity.chatModelId)' + NL +
           '        }' + NL +
           '        target.insert("ConversationEntity", SQLiteDatabase.CONFLICT_REPLACE, values)')
    new = ('            put("chat_model_id", entity.chatModelId)' + NL +
           '            put("config", entity.config)' + NL +
           '            put("parent_chat_id", entity.parentChatId)' + NL +
           '        }' + NL +
           '        target.insert("ConversationEntity", SQLiteDatabase.CONFLICT_REPLACE, values)')
    text = replace_once(text, old, new, 'applier.write.cols')

    # 5.11 记忆读 conversation_id
    old = ('                result += ImportedMemory(' + NL +
           '                    assistantId = assistantId,' + NL +
           '                    content = cursor.string("content").orEmpty(),' + NL +
           '                )')
    new = ('                result += ImportedMemory(' + NL +
           '                    assistantId = assistantId,' + NL +
           '                    content = cursor.string("content").orEmpty(),' + NL +
           '                    conversationId = cursor.string("conversation_id").orEmpty(),' + NL +
           '                )')
    text = replace_once(text, old, new, 'applier.memory.read')

    old = ('    data class ImportedMemory(' + NL +
           '        val assistantId: String,' + NL +
           '        val content: String,' + NL +
           '    )')
    new = ('    data class ImportedMemory(' + NL +
           '        val assistantId: String,' + NL +
           '        val content: String,' + NL +
           '        // rh518: 空串 = 长期/全局记忆；非空 = 某会话的短期记忆（以前合并时被无条件抹成空）' + NL +
           '        val conversationId: String = "",' + NL +
           '    )')
    text = replace_once(text, old, new, 'applier.memory.row')

    # 5.12 记忆写 conversation_id
    old = ('    private fun mergeMemories(' + NL +
           '        target: SupportSQLiteDatabase,' + NL +
           '        memories: List<ImportedMemory>,' + NL +
           '        validAssistantIds: Set<String>,' + NL +
           '        defaultAssistantId: String,' + NL +
           '    ) {')
    new = ('    private fun mergeMemories(' + NL +
           '        target: SupportSQLiteDatabase,' + NL +
           '        memories: List<ImportedMemory>,' + NL +
           '        validAssistantIds: Set<String>,' + NL +
           '        defaultAssistantId: String,' + NL +
           '        validConversationIds: Set<String>,' + NL +
           '    ) {')
    text = replace_once(text, old, new, 'applier.memory.signature')

    old = ('            val ownerId = if (memory.assistantId in validAssistantIds) memory.assistantId else defaultAssistantId' + NL +
           '            target.query(' + NL +
           '                "SELECT 1 FROM MemoryEntity WHERE assistant_id = ? AND content = ? LIMIT 1",' + NL +
           '                arrayOf(ownerId, memory.content),' + NL +
           '            ).use { existing ->')
    new = ('            val ownerId = if (memory.assistantId in validAssistantIds) memory.assistantId else defaultAssistantId' + NL +
           '            // rh518: 会话短期记忆只在目标会话存在时保留归属，否则才降级为长期记忆' + NL +
           '            val ownerConversation =' + NL +
           '                if (memory.conversationId.isNotEmpty() && memory.conversationId in validConversationIds) {' + NL +
           '                    memory.conversationId' + NL +
           '                } else {' + NL +
           '                    ""' + NL +
           '                }' + NL +
           '            target.query(' + NL +
           '                "SELECT 1 FROM MemoryEntity WHERE assistant_id = ? AND content = ? AND conversation_id = ? LIMIT 1",' + NL +
           '                arrayOf(ownerId, memory.content, ownerConversation),' + NL +
           '            ).use { existing ->')
    text = replace_once(text, old, new, 'applier.memory.dedupe')

    old = ('                    put("assistant_id", ownerId)' + NL +
           '                    put("content", memory.content)' + NL +
           '                },')
    new = ('                    put("assistant_id", ownerId)' + NL +
           '                    put("content", memory.content)' + NL +
           '                    put("conversation_id", ownerConversation)' + NL +
           '                },')
    text = replace_once(text, old, new, 'applier.memory.put')

    old = '                mergeMemories(target, importedMemories, validAssistantIds, defaultAssistantId) // rhMergeMem263'
    return replace_once(text, old, '                mergeMemories(target, importedMemories, validAssistantIds, defaultAssistantId, validConversationIds) // rhMergeMem263', 'applier.memory.call')


def main():
    texts = {}
    for path in TOUCHED:
        texts[path] = read(path)

    if 'rh518' in texts[APPLIER]:
        print('SKIP rh518b (already applied)')
        sys.exit(0)

    texts[SCANNER] = patch_scanner(texts[SCANNER])
    texts[APPLIER] = patch_applier(texts[APPLIER])

    for path, text in texts.items():
        write(path, text)

    print('RESULT:OK rh518b applied')
    print('  scanner  -> fallback needs lineage')
    print('  applier  -> branch keeps both, merge_versions keeps local row, config/parent/memory conversation')


if __name__ == '__main__':
    main()
