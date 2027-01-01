#!/usr/bin/env python3
"""rh527: 统计页两处"多算"。

1) 未知模型：认不出来的模型原来按 modelId 各开一行，每行都叫"未知模型"，
   看着像好几家，其实该合成一行。
2) 分支/重新生成的重复：一个消息节点里存着这一位置的"每一版"（重新生成、改过、
   建过分支），统计把每一版都累加；而"另建分支对话"又是把前面整段消息连 id 一起
   复制过去，同一个 id 在两条会话里各算一遍 —— 同一段内容的 token 算了两遍。

修法：
   - 分页 SQL 多带 select_index，只算当前选中的那一版；
   - 按消息 id 全局去重，副本不再重复计入；
   - 兜底 SQL（json_each）也加上 select_index 过滤；
   - 未知模型合并成一行；
   - 口径变了：指纹加 p4、快照版本 2 -> 3，旧快照自动失效重算。

零反斜杠（MCP 推文件会吃掉反斜杠），换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()


def patch(rel, pairs, tag):
    full = os.path.join(ROOT, rel)
    raw = io.open(full, encoding='utf-8')
    t = raw.read()
    raw.close()
    changed = False
    for i, (old, new) in enumerate(pairs):
        if new in t:
            continue
        if old not in t:
            print('::warning title=' + tag + '::anchor miss ' + str(i) + ' in ' + rel)
            continue
        t = t.replace(old, new, 1)
        changed = True
    if changed:
        io.open(full, 'w', encoding='utf-8').write(t)
        print(tag + ': patched ' + rel)
    else:
        print(tag + ': skip ' + rel)


DAO = 'app/src/main/java/me/rerere/rikkahub/data/db/dao/MessageNodeDAO.kt'
SCAN = 'app/src/main/java/me/rerere/rikkahub/data/db/StatsScan.kt'
VM = 'app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt'
STORE = 'app/src/main/java/me/rerere/rikkahub/data/db/StatsSnapshotStore.kt'

patch(DAO, [
    (
        '    @Query(' + NL +
        '        "SELECT conversation_id AS conversationId, messages AS messages " +' + NL +
        '            "FROM message_node ORDER BY rowid LIMIT :limit OFFSET :offset"' + NL +
        '    )',
        '    @Query(' + NL +
        '        "SELECT conversation_id AS conversationId, messages AS messages, " +' + NL +
        '            "select_index AS selectIndex " +' + NL +
        '            "FROM message_node ORDER BY rowid LIMIT :limit OFFSET :offset"' + NL +
        '    )',
    ),
    (
        'data class MessagePageRow(' + NL +
        '    val conversationId: String,' + NL +
        '    val messages: String,' + NL +
        ')',
        'data class MessagePageRow(' + NL +
        '    val conversationId: String,' + NL +
        '    val messages: String,' + NL +
        '    // rh527: 节点里存着这一位置的每一版，只有 select_index 那版在对话里生效。' + NL +
        '    val selectIndex: Int = 0,' + NL +
        ')',
    ),
    (
        '        "FROM message_node mn, json_each($VALID_MESSAGES_JSON) j"' + NL +
        ')' + NL + NL +
        'suspend fun MessageNodeDAO.getTokenStats()',
        '        "FROM message_node mn, json_each($VALID_MESSAGES_JSON) j " +' + NL +
        '        // rh527: 兜底 SQL 也只看选中的那一版，别把分支的每一版都算进去。' + NL +
        '        "WHERE CAST(j.key AS INTEGER) = mn.select_index"' + NL +
        ')' + NL + NL +
        'suspend fun MessageNodeDAO.getTokenStats()',
    ),
    (
        '                "AND date(substr(json_extract(j.value, ' + chr(39) + '$.createdAt' + chr(39) + '), 1, 10)) >= ? " +',
        '                "AND CAST(j.key AS INTEGER) = mn.select_index " +' + NL +
        '                "AND date(substr(json_extract(j.value, ' + chr(39) + '$.createdAt' + chr(39) + '), 1, 10)) >= ? " +',
    ),
    (
        '        "WHERE json_extract(j.value, ' + chr(39) + '$.usage' + chr(39) + ') IS NOT NULL " +',
        '        "WHERE json_extract(j.value, ' + chr(39) + '$.usage' + chr(39) + ') IS NOT NULL " +' + NL +
        '        "AND CAST(j.key AS INTEGER) = mn.select_index " +',
    ),
], 'rh527-dao')

patch(SCAN, [
    (
        'internal data class StatsLiteMessage(' + NL +
        '    val role: String = "",',
        'internal data class StatsLiteMessage(' + NL +
        '    // rh527: 消息 id 用来跨会话去重（分支对话是把消息连 id 一起复制的）。' + NL +
        '    val id: String = "",' + NL +
        '    val role: String = "",',
    ),
    (
        '    fun accept(conversationId: String, raw: String) {' + NL +
        '        val messages = parseStatsLiteMessages(raw)',
        '    // rh527: 同一个 id 的消息只算一次。会话"另建分支"是把前面整段消息连 id 一起' + NL +
        '    //   复制过去的，不按 id 去重，同一条回复的 token 会跟着副本再算一遍。' + NL +
        '    private val seenMessageIds = HashSet<String>()' + NL + NL +
        '    fun accept(conversationId: String, raw: String, selectIndex: Int = 0) {' + NL +
        '        val messages = parseStatsLiteMessages(raw)',
    ),
    (
        '        for (message in messages) {' + NL +
        '            totalMessages += 1',
        '        // rh527: 一个节点里存着这一位置的每一版（重新生成过、改过、建过分支），' + NL +
        '        //   真正在对话里生效的只有 selectIndex 那一版，其余都不该算进统计。' + NL +
        '        val selected = messages.getOrNull(selectIndex) ?: messages.lastOrNull()' + NL +
        '        val selectedMessages: List<StatsLiteMessage> =' + NL +
        '            if (selected == null) emptyList() else listOf(selected)' + NL +
        '        for (message in selectedMessages) {' + NL +
        '            if (message.id.isNotEmpty() && !seenMessageIds.add(message.id)) continue' + NL +
        '            totalMessages += 1',
    ),
], 'rh527-scan')

patch(VM, [
    ('scan.accept(row.conversationId, row.messages)',
     'scan.accept(row.conversationId, row.messages, row.selectIndex)'),
    ('"${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate-p3"',
     '"${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate-p4"'),
    ('                                version = 2,',
     '                                version = 3,'),
    (
        '        val normalizedRowModelId = ModelNameNormalizer.key(row.modelId.orEmpty())' + NL +
        '        val modelKey = if (model == null) {' + NL +
        '            "unknown:${normalizedRowModelId.ifBlank { "model" }}"' + NL +
        '        } else {',
        '        // rh527: 认不出来的模型全并成一行，别按 id 各开一行、每行都叫"未知模型"。' + NL +
        '        val modelKey = if (model == null) {' + NL +
        '            "unknown"' + NL +
        '        } else {',
    ),
], 'rh527-vm')

patch(STORE, [
    ('        const val SNAPSHOT_VERSION = 2',
     '        const val SNAPSHOT_VERSION = 3'),
], 'rh527-store')

TABLE = 'scripts/verify_apk_markers.py'
MARKERS = [
    ('stats dedupe fork', 'rh527: 同一个 id 的消息只算一次'),
    ('stats branch selected only', 'rh527: 真正在对话里生效的只有 selectIndex 那一版'),
    ('unknown model merged', 'rh527: 认不出来的模型全并成一行'),
]
vt = io.open(os.path.join(ROOT, TABLE), encoding='utf-8').read()
lines = vt.split(NL)
added = 0
for label, needle in MARKERS:
    if label in vt:
        continue
    last = -1
    for i, ln in enumerate(lines):
        if ln.startswith('    (') and ln.rstrip().endswith('),'):
            last = i
    if last < 0:
        print('::warning title=rh527::marker table anchor miss')
        break
    lines.insert(last + 1, '    (' + chr(39) + label + chr(39) + ', ' + chr(39) + needle + chr(39) + '),')
    added += 1
if added:
    io.open(os.path.join(ROOT, TABLE), 'w', encoding='utf-8').write(NL.join(lines))
print('rh527: markers added ' + str(added))
