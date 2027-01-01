#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh518a: 备份合并的关系判定改成三分法（关系档位 + 消息指纹 + 判定 + 血缘 API）。

这一批拆成三个脚本，CI 按 sort -V 顺序重放，必须 a -> b -> c：
  rh518a  MergePlan / MessageSignature / ConversationMergeAnalyzer（定义 BRANCH / UNRELATED 与血缘 API）
  rh518b  BackupMergeScanner / MergeDecisionApplier（回落血缘校验 + 合并写库安全）
  rh518c  BackupArchiveRestorer / MergeConfirmDialog / BackupVM / 包内标记 / 更新说明

用户要的三件事：
  1. 内容完全相同的会话 -> 合二为一（不重复、不写库）
  2. 内容完全不同的会话 -> 作为新对话加入（绝不覆盖本地）
  3. 同一条对话的不同发展方向（分支）-> 两边都保留

判据：不信标题，不信节点/消息 id（fork、重建、跨设备都会变），只信消息内容的语义指纹。
零反斜杠：换行一律 chr(10)。重跑 SKIP。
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

TAG = 'rh518a'

TOUCHED = [PLAN, SIG, ANALYZER]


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


def main():
    texts = {}
    for path in TOUCHED:
        texts[path] = read(path)

    if 'rh518' in texts[ANALYZER]:
        print('SKIP rh518a (already applied)')
        sys.exit(0)

    texts[PLAN] = patch_plan(texts[PLAN])
    texts[PLAN] = patch_plan_count(texts[PLAN])
    texts[SIG] = patch_signature(texts[SIG])
    texts[ANALYZER] = patch_analyzer(texts[ANALYZER])

    for path, text in texts.items():
        write(path, text)

    print('RESULT:OK rh518a applied')
    print('  enum     -> BRANCH / UNRELATED')
    print('  plan     -> divergedCount counts BRANCH too')
    print('  lineage  -> message fingerprints (MessageSignature.fingerprints)')
    print('  analyzer -> no common node: fingerprint split; content diff: BRANCH')


if __name__ == '__main__':
    main()
