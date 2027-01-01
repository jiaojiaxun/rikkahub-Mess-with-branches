#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh518: 备份合并的关系判定改成"三分法"，并把合并时漏掉的数据补齐。

用户要的三件事：
  1. 内容完全相同的会话 -> 合二为一（不重复、不写库）
  2. 内容完全不同的会话 -> 作为新对话加入（绝不覆盖本地）
  3. 同一条对话的不同发展方向（分支）-> 两边都保留

旧实现把 2 和 3 都叫 DIVERGED，默认决策还是"用备份覆盖"：真分叉会删掉本地独有节点，
同名但无关的对话会被当成"已存在"而整条丢弃。本补丁：
  - 关系档位扩展：新增 BRANCH（有血缘的分支）与 UNRELATED（不同对话）。
    血缘用"消息指纹交集"判：不信标题、不只看节点 id（节点 id 在 fork/重建后会变），
    指纹里的运行期元数据（createdAt/modelId/usage/translation/工具 output）已剔除，跨设备稳定；
  - 默认决策：BRANCH -> 都保留；UNRELATED -> 新加入（本地有同 id 才另存）；
  - 标题回落匹配只当候选，必须指纹确认血缘，否则视为本地没有这条对话；
  - "合并版本"不再整行覆盖对话行（标题/置顶/文件夹/自定义提示词/config/父对话保持本地），
    JSON 读不出来时保留本地，不再拿备份的坏数据顶掉；
  - 补齐 config / parent_chat_id / 记忆的 conversation_id（会话配置、父子关系、短期记忆不再丢）；
  - 合并准备阶段的设置解码改用宽容解码（一个下架 provider 不再让整次合并失败）。

全部改动带 rh518 标记，重跑 SKIP。零反斜杠：换行一律 chr(10)。
"""

import io
import os
import sys

NL = chr(10)

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/data/sync/merge')
UI = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup')
PLAN = os.path.join(MERGE, 'MergePlan.kt')
SIG = os.path.join(MERGE, 'MessageSignature.kt')
ANALYZER = os.path.join(MERGE, 'ConversationMergeAnalyzer.kt')
SCANNER = os.path.join(MERGE, 'BackupMergeScanner.kt')
APPLIER = os.path.join(MERGE, 'MergeDecisionApplier.kt')
RESTORER = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt')
DIALOG = os.path.join(UI, 'MergeConfirmDialog.kt')
VM = os.path.join(UI, 'BackupVM.kt')
MARKERS = os.path.join(TREE, 'scripts/verify_apk_markers.py')
BATCHES = os.path.join(TREE, 'scripts/README-batches.md')
WHATSNEW = os.path.join(TREE, 'app/src/main/assets/whats_new.md')

TOUCHED = [PLAN, SIG, ANALYZER, SCANNER, APPLIER, RESTORER, DIALOG, VM, MARKERS, BATCHES, WHATSNEW]


def fail(msg):
    print('::error title=rh518::' + msg)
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


# ----------------------------------------------------------------- 1. 关系档位

def patch_plan(text):
    old = ('    /** 共有节点上的消息版本集合发生变化（如重生成新增版本），可自动合并版本数组。 */' + NL +
           '    VERSIONS_MODIFIED,' + NL + NL +
           '    /** 真分叉：两边存在互不包含的内容差异。 */' + NL +
           '    DIVERGED,')
    new = ('    /** 共有节点上的消息版本集合发生变化（如重生成新增版本），可自动合并版本数组。 */' + NL +
           '    VERSIONS_MODIFIED,' + NL + NL +
           '    /** rh518: 同一条对话的两个发展方向（有共同消息/共同节点，但两边各有新内容）。两边都保留。 */' + NL +
           '    BRANCH,' + NL + NL +
           '    /** rh518: 与本地这条没有一条相同的消息：是另一条对话，按新对话加入，不覆盖任何东西。 */' + NL +
           '    UNRELATED,' + NL + NL +
           '    /** 旧版"真分叉"档位。rh518 起 analyze 不再产出（已拆成 BRANCH / UNRELATED），保留只为兼容旧计划。 */' + NL +
           '    DIVERGED,')
    return replace_once(text, old, new, 'plan.enum')


def patch_plan_count(text):
    old = ('    /** 需要用户拍板的分叉对话数量。 */' + NL +
           '    val divergedCount: Int' + NL +
           '        get() = conversations.count { it.relation == ConversationMergeRelation.DIVERGED }')
    new = ('    /**' + NL +
           '     * 需要用户拍板的分叉对话数量。' + NL +
           '     * rh518: 分支（同一条对话两个方向）与"本地已有同 id 的不同对话"都要拍板，' + NL +
           '     * 只数 DIVERGED 会让这个数字永远是 0。' + NL +
           '     */' + NL +
           '    val divergedCount: Int' + NL +
           '        get() = conversations.count {' + NL +
           '            it.relation == ConversationMergeRelation.BRANCH ||' + NL +
           '                it.relation == ConversationMergeRelation.DIVERGED ||' + NL +
           '                (it.relation == ConversationMergeRelation.UNRELATED && it.local != null)' + NL +
           '        }')
    return replace_once(text, old, new, 'plan.count')


# ----------------------------------------------------------------- 2. 消息指纹

def patch_signature(text):
    anchor = '    /** 比较同一节点两侧的消息 JSON，给出语义关系。 */'
    block = ('    /**' + NL +
             '     * rh518: 消息语义指纹集合（角色 + 去掉 id 与运行期元数据后的 JSON）。' + NL +
             '     * 用来判断"两条对话是不是同一条"：节点 id、消息 id 在 fork / 重建 / 跨设备时都会变，' + NL +
             '     * 只有内容不会变。translation / usage / createdAt / modelId / 工具 output 一并剔除。' + NL +
             '     */' + NL +
             '    fun fingerprints(messagesJson: String, limit: Int = 400): Set<String> {' + NL +
             '        val array = runCatching { json.parseToJsonElement(messagesJson) as? JsonArray }' + NL +
             '            .getOrNull() ?: return emptySet()' + NL +
             '        val out = HashSet<String>()' + NL +
             '        for (element in array.take(limit)) {' + NL +
             '            val message = element as? JsonObject ?: continue' + NL +
             '            val role = (message["role"] as? JsonPrimitive)?.contentOrNull ?: ""' + NL +
             '            out.add(role + "|" + normalizeForLineage(message))' + NL +
             '        }' + NL +
             '        return out' + NL +
             '    }' + NL + NL +
             '    /** rh518: 血缘指纹专用：连 id 一起剔除，只留语义内容（与 compareNodeMessages 的口径互不影响）。 */' + NL +
             '    private fun normalizeForLineage(message: JsonObject): String {' + NL +
             '        val cleaned = LinkedHashMap<String, JsonElement>()' + NL +
             '        for ((key, value) in message) {' + NL +
             '            if (key in MESSAGE_VOLATILE_KEYS || key == "id") continue' + NL +
             '            if (key == "parts" && value is JsonArray) {' + NL +
             '                cleaned[key] = JsonArray(' + NL +
             '                    value.map { part ->' + NL +
             '                        val obj = part as? JsonObject' + NL +
             '                        if (obj == null) {' + NL +
             '                            part' + NL +
             '                        } else {' + NL +
             '                            val partCleaned = LinkedHashMap<String, JsonElement>()' + NL +
             '                            for ((partKey, partValue) in obj) {' + NL +
             '                                if (partKey in PART_VOLATILE_KEYS || partKey == "id") continue' + NL +
             '                                partCleaned[partKey] = partValue' + NL +
             '                            }' + NL +
             '                            JsonObject(partCleaned)' + NL +
             '                        }' + NL +
             '                    },' + NL +
             '                )' + NL +
             '            } else {' + NL +
             '                cleaned[key] = value' + NL +
             '            }' + NL +
             '        }' + NL +
             '        return JsonObject(cleaned).toString()' + NL +
             '    }' + NL + NL)
    return replace_once(text, anchor, block + anchor, 'signature.fingerprints')


# ----------------------------------------------------------------- 3. 判定

def patch_analyzer(text):
    # 3.1 无共同节点：按消息指纹分流；共同节点有内容冲突：分支
    old = ('        if (commonIds.isEmpty()) {' + NL +
           '            return ConversationRelationResult(' + NL +
           '                ConversationMergeRelation.DIVERGED, "两边没有共同节点，内容完全不同",' + NL +
           '                localOnly.size, backupOnly.size, versionChanged,' + NL +
           '            )' + NL +
           '        }' + NL +
           '        if (hasContentDiff) {' + NL +
           '            return ConversationRelationResult(' + NL +
           '                ConversationMergeRelation.DIVERGED, "共有节点的消息内容不同",' + NL +
           '                localOnly.size, backupOnly.size, versionChanged,' + NL +
           '            )' + NL +
           '        }')
    new = ('        // rh518: 分叉拆成两档。无共同节点时先比"消息指纹"：' + NL +
           '        // 有相同消息 = 同一条对话被重建过节点（分支）；一条都不相同 = 另一条对话（新增加入）。' + NL +
           '        if (commonIds.isEmpty()) {' + NL +
           '            val sharedMessages = sharedMessageCount(local, backup)' + NL +
           '            if (sharedMessages > 0) {' + NL +
           '                return ConversationRelationResult(' + NL +
           '                    ConversationMergeRelation.BRANCH,' + NL +
           '                    "两侧有 " + sharedMessages + " 条完全相同的消息，节点各自重建过，是同一条对话的两个分支",' + NL +
           '                    localOnly.size, backupOnly.size, versionChanged,' + NL +
           '                )' + NL +
           '            }' + NL +
           '            return ConversationRelationResult(' + NL +
           '                ConversationMergeRelation.UNRELATED, "两侧没有一条相同的消息，是两条不同的对话",' + NL +
           '                localOnly.size, backupOnly.size, versionChanged,' + NL +
           '            )' + NL +
           '        }' + NL +
           '        if (hasContentDiff) {' + NL +
           '            return ConversationRelationResult(' + NL +
           '                ConversationMergeRelation.BRANCH,' + NL +
           '                "同一条对话在两边被分别改过（" + commonIds.size + " 个共有节点里有内容冲突），两个分支都保留",' + NL +
           '                localOnly.size, backupOnly.size, versionChanged,' + NL +
           '            )' + NL +
           '        }')
    text = replace_once(text, old, new, 'analyzer.split')

    # 3.2 尾部 else（两边各有新内容）-> BRANCH
    old2 = ('            else -> ConversationRelationResult(' + NL +
            '                ConversationMergeRelation.DIVERGED,' + NL +
            '                buildString {' + NL +
            '                    append("两边分别有新内容")')
    new2 = ('            else -> ConversationRelationResult(' + NL +
            '                ConversationMergeRelation.BRANCH,' + NL +
            '                buildString {' + NL +
            '                    append("同一条对话两边各有新内容，两个分支都保留")')
    text = replace_once(text, old2, new2, 'analyzer.tail')

    # 3.3 默认决策
    old3 = ('        ConversationMergeRelation.VERSIONS_MODIFIED -> ConversationMergeDecision.MERGE_VERSIONS' + NL +
            '        ConversationMergeRelation.DIVERGED ->')
    new3 = ('        ConversationMergeRelation.VERSIONS_MODIFIED -> ConversationMergeDecision.MERGE_VERSIONS' + NL +
            '        // rh518: 分支默认"都保留"；本地没有的无关对话按新对话导入，本地已有同 id 的另存一份。' + NL +
            '        ConversationMergeRelation.BRANCH -> ConversationMergeDecision.KEEP_BOTH' + NL +
            '        ConversationMergeRelation.UNRELATED ->' + NL +
            '            if (local == null) ConversationMergeDecision.IMPORT else ConversationMergeDecision.KEEP_BOTH' + NL +
            '        ConversationMergeRelation.DIVERGED ->')
    text = replace_once(text, old3, new3, 'analyzer.decision')

    # 3.4 血缘计算
    anchor = '    /** 生成一侧的展示摘要。 */'
    block = ('    /**' + NL +
             '     * rh518: 两侧"完全相同的消息"条数（血缘证据）。' + NL +
             '     * 每侧最多扫 200 个节点、每节点前 200 条消息，避免超大库在扫描阶段被拖住。' + NL +
             '     */' + NL +
             '    fun sharedMessageCount(local: MergeConversationSnapshot, backup: MergeConversationSnapshot): Int {' + NL +
             '        val localPrints = fingerprintsOf(local)' + NL +
             '        if (localPrints.isEmpty()) return 0' + NL +
             '        var shared = 0' + NL +
             '        for (print in fingerprintsOf(backup)) {' + NL +
             '            if (print in localPrints) shared++' + NL +
             '        }' + NL +
             '        return shared' + NL +
             '    }' + NL + NL +
             '    /** rh518: 标题回落匹配的唯一凭据：有共同消息才算"同一条对话"。 */' + NL +
             '    fun isSameConversation(local: MergeConversationSnapshot, backup: MergeConversationSnapshot): Boolean =' + NL +
             '        sharedMessageCount(local, backup) > 0' + NL + NL +
             '    private fun fingerprintsOf(snapshot: MergeConversationSnapshot): Set<String> {' + NL +
             '        val out = HashSet<String>()' + NL +
             '        for (node in snapshot.nodes.take(LINEAGE_NODE_LIMIT)) {' + NL +
             '            out.addAll(MessageSignatureParser.fingerprints(node.messagesJson, LINEAGE_MESSAGE_LIMIT))' + NL +
             '        }' + NL +
             '        return out' + NL +
             '    }' + NL + NL)
    text = replace_once(text, anchor, block + anchor, 'analyzer.lineage')

    # 3.5 常量
    old5 = '    private const val PREVIEW_MAX = 80'
    new5 = ('    private const val PREVIEW_MAX = 80' + NL +
            '    // rh518: 血缘扫描上限（节点数 / 每节点消息数）' + NL +
            '    private const val LINEAGE_NODE_LIMIT = 200' + NL +
            '    private const val LINEAGE_MESSAGE_LIMIT = 200')
    return replace_once(text, old5, new5, 'analyzer.const')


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
