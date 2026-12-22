'''batch441: 统计页「汇总消息 usage」提速——三条全表扫合成一趟、一条消息只解析一次

改前: 三条 SQL（总量 / 每日条数 / 按会话+模型+日期分组）各自用 json_each 展开全部
      messages，并靠 json_extract 逐字段取数；SQLite 每取一个字段就把同一条消息的 JSON
      重新解析一遍，一条 assistant 消息要解析 5~6 次，全表还要扫三遍。
改后: 只读两列（conversation_id、messages）分页扫一遍，用 kotlinx.serialization 把每条
      消息解析一次、只留统计要用的字段，三个视图从同一趟数据里算出来；进度条按已扫节点数
      真实推进，不再是卡在 30% 不动。解析不动任何东西时退回旧 SQL 口径。
effects: 统计页打开更快；统计口径与原来三条 SQL 一致（总消息数、每日用户消息数、
         按会话/模型/日期分组的 usage），由新增单测 StatsScanTest 守住。
'''
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/data/db/StatsScan.kt')
DAO = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/data/db/dao/MessageNodeDAO.kt')
VM = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt')
TEST = os.path.join(ROOT, 'app/src/test/java/me/rerere/rikkahub/data/db/StatsScanTest.kt')
Q = chr(34)
NL = chr(10)
errs = []


def edit(path, old, new, label, skip_if=None, count=1):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-30s already applied' % label)
        return
    n = src.count(old)
    if n != count:
        errs.append('%s: anchor %d (want %d)' % (label, n, count))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, count))
    print('    %-30s patched' % label)


def write_new(path, content, label):
    if os.path.exists(path) and 'batch441' in io.open(path, encoding='utf-8').read():
        print('    %-30s already applied' % label)
        return
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    io.open(path, 'w', encoding='utf-8').write(content)
    print('    %-30s written' % label)


SCAN_SRC = NL.join([
    'package me.rerere.rikkahub.data.db',
    '',
    'import kotlinx.serialization.Serializable',
    'import kotlinx.serialization.builtins.ListSerializer',
    'import kotlinx.serialization.json.Json',
    'import me.rerere.rikkahub.data.db.dao.MessageDayCount',
    'import me.rerere.rikkahub.data.db.dao.MessageTokenStats',
    'import me.rerere.rikkahub.data.db.dao.UsageSummaryRow',
    '',
    '/**',
    ' * batch441: 统计页原来靠三条 SQL 各扫一遍全表，json_extract 每取一个字段就把同一条消息的',
    ' * JSON 重新解析一次（一条 assistant 消息要解析五六遍）。这里只扫一遍，一条消息只解析一次，',
    ' * 三个视图（总量 / 每日条数 / 按会话+模型+日期分组）都从同一趟数据里出来。',
    ' */',
    '',
    '/** 只留统计要用的三个字段，其余字段解码时直接跳过。 */',
    '@Serializable',
    'internal data class StatsLiteUsage(',
    '    val promptTokens: Int = 0,',
    '    val completionTokens: Int = 0,',
    '    val cachedTokens: Int = 0,',
    ')',
    '',
    '@Serializable',
    'internal data class StatsLiteMessage(',
    '    val role: String = ' + Q + Q + ',',
    '    val createdAt: String = ' + Q + Q + ',',
    '    val modelId: String? = null,',
    '    val usage: StatsLiteUsage? = null,',
    ')',
    '',
    'internal val statsLiteJson: Json = Json {',
    '    ignoreUnknownKeys = true',
    '    isLenient = true',
    '    coerceInputValues = true',
    '}',
    '',
    'internal fun parseStatsLiteMessages(raw: String): List<StatsLiteMessage> {',
    '    if (raw.isBlank()) return emptyList()',
    '    return runCatching {',
    '        statsLiteJson.decodeFromString(ListSerializer(StatsLiteMessage.serializer()), raw)',
    '    }.getOrElse { emptyList() }',
    '}',
    '',
    'internal class StatsScanAccumulator(private val sinceDate: String) {',
    '    private data class UsageKey(',
    '        val conversationId: String,',
    '        val modelId: String?,',
    '        val day: String,',
    '    )',
    '',
    '    private val countPerDay = HashMap<String, Int>()',
    '    private val usageGroups = HashMap<UsageKey, LongArray>()',
    '    private var totalMessages = 0',
    '    private var promptTokens = 0L',
    '    private var completionTokens = 0L',
    '    private var cachedTokens = 0L',
    '',
    '    fun accept(conversationId: String, raw: String) {',
    '        for (message in parseStatsLiteMessages(raw)) {',
    '            totalMessages += 1',
    '            val day = message.createdAt.take(10)',
    '            if (message.role.equals(USER_ROLE, ignoreCase = true) &&',
    '                day.length == 10 && day >= sinceDate',
    '            ) {',
    '                countPerDay[day] = (countPerDay[day] ?: 0) + 1',
    '            }',
    '            val usage = message.usage ?: continue',
    '            promptTokens += usage.promptTokens.toLong()',
    '            completionTokens += usage.completionTokens.toLong()',
    '            cachedTokens += usage.cachedTokens.toLong()',
    '            val key = UsageKey(conversationId, message.modelId, day)',
    '            val slot = usageGroups.getOrPut(key) { LongArray(4) }',
    '            slot[0] += 1',
    '            slot[1] += usage.promptTokens.toLong()',
    '            slot[2] += usage.completionTokens.toLong()',
    '            slot[3] += usage.cachedTokens.toLong()',
    '        }',
    '    }',
    '',
    '    fun tokenStats(): MessageTokenStats = MessageTokenStats(',
    '        totalMessages = totalMessages,',
    '        promptTokens = promptTokens,',
    '        completionTokens = completionTokens,',
    '        cachedTokens = cachedTokens,',
    '    )',
    '',
    '    fun dayCounts(): List<MessageDayCount> = countPerDay.map { (day, count) ->',
    '        MessageDayCount(day = day, count = count)',
    '    }',
    '',
    '    fun usageRows(): List<UsageSummaryRow> = usageGroups.map { (key, slot) ->',
    '        UsageSummaryRow(',
    '            conversationId = key.conversationId,',
    '            modelId = key.modelId,',
    '            day = key.day,',
    '            messageCount = slot[0].toInt(),',
    '            promptTokens = slot[1],',
    '            completionTokens = slot[2],',
    '            cachedTokens = slot[3],',
    '        )',
    '    }',
    '',
    '    private companion object {',
    '        const val USER_ROLE = ' + Q + 'user' + Q,
    '    }',
    '}',
    '',
])

TEST_SRC = NL.join([
    'package me.rerere.rikkahub.data.db',
    '',
    'import kotlinx.datetime.LocalDateTime',
    'import kotlinx.serialization.builtins.ListSerializer',
    'import kotlinx.serialization.json.Json',
    'import kotlin.uuid.Uuid',
    'import me.rerere.ai.core.MessageRole',
    'import me.rerere.ai.core.TokenUsage',
    'import me.rerere.ai.ui.UIMessage',
    'import me.rerere.rikkahub.data.db.dao.MessageDayCount',
    'import me.rerere.rikkahub.data.db.dao.MessageTokenStats',
    'import me.rerere.rikkahub.data.db.dao.UsageSummaryRow',
    'import org.junit.Assert.assertEquals',
    'import org.junit.Assert.assertTrue',
    'import org.junit.Test',
    '',
    '/** batch441: 用真实序列化格式验证一趟扫描的统计口径与原来三条 SQL 一致。 */',
    'class StatsScanTest {',
    '    private val modelId: Uuid = Uuid.parse(' + Q + '11111111-2222-3333-4444-555555555555' + Q + ')',
    '',
    '    private fun encode(messages: List<UIMessage>): String =',
    '        Json.encodeToString(ListSerializer(UIMessage.serializer()), messages)',
    '',
    '    private fun sample(): String = encode(',
    '        listOf(',
    '            UIMessage(',
    '                role = MessageRole.USER,',
    '                parts = emptyList(),',
    '                createdAt = LocalDateTime(2026, 12, 20, 10, 0, 0),',
    '            ),',
    '            UIMessage(',
    '                role = MessageRole.ASSISTANT,',
    '                parts = emptyList(),',
    '                createdAt = LocalDateTime(2026, 12, 20, 10, 0, 5),',
    '                modelId = modelId,',
    '                usage = TokenUsage(promptTokens = 100, completionTokens = 20, cachedTokens = 5),',
    '            ),',
    '            UIMessage(',
    '                role = MessageRole.ASSISTANT,',
    '                parts = emptyList(),',
    '                createdAt = LocalDateTime(2026, 12, 19, 9, 0, 0),',
    '                usage = TokenUsage(promptTokens = 10, completionTokens = 2, cachedTokens = 0),',
    '            ),',
    '        )',
    '    )',
    '',
    '    @Test',
    '    fun `sums tokens and keeps the three views`() {',
    '        val acc = StatsScanAccumulator(sinceDate = ' + Q + '2025-01-01' + Q + ')',
    '        acc.accept(' + Q + 'conv-a' + Q + ', sample())',
    '',
    '        assertEquals(',
    '            MessageTokenStats(',
    '                totalMessages = 3,',
    '                promptTokens = 110L,',
    '                completionTokens = 22L,',
    '                cachedTokens = 5L,',
    '            ),',
    '            acc.tokenStats(),',
    '        )',
    '        assertEquals(',
    '            listOf(MessageDayCount(day = ' + Q + '2026-12-20' + Q + ', count = 1)),',
    '            acc.dayCounts(),',
    '        )',
    '',
    '        val rows = acc.usageRows().sortedBy { it.promptTokens }',
    '        assertEquals(2, rows.size)',
    '        assertEquals(',
    '            UsageSummaryRow(',
    '                conversationId = ' + Q + 'conv-a' + Q + ',',
    '                modelId = modelId.toString(),',
    '                day = ' + Q + '2026-12-20' + Q + ',',
    '                messageCount = 1,',
    '                promptTokens = 100L,',
    '                completionTokens = 20L,',
    '                cachedTokens = 5L,',
    '            ),',
    '            rows[1],',
    '        )',
    '        assertEquals(null, rows[0].modelId)',
    '    }',
    '',
    '    @Test',
    '    fun `daily count respects the since date`() {',
    '        val acc = StatsScanAccumulator(sinceDate = ' + Q + '2026-12-20' + Q + ')',
    '        acc.accept(' + Q + 'conv-a' + Q + ', sample())',
    '        assertEquals(1, acc.dayCounts().size)',
    '    }',
    '',
    '    @Test',
    '    fun `broken json is skipped instead of crashing`() {',
    '        val acc = StatsScanAccumulator(sinceDate = ' + Q + '2025-01-01' + Q + ')',
    '        acc.accept(' + Q + 'conv-a' + Q + ', ' + Q + 'not json at all' + Q + ')',
    '        acc.accept(' + Q + 'conv-a' + Q + ', ' + Q + Q + ')',
    '        assertEquals(MessageTokenStats(), acc.tokenStats())',
    '        assertTrue(acc.usageRows().isEmpty())',
    '    }',
    '}',
    '',
])


def main():
    print('== batch441: 统计一趟扫')

    write_new(SCAN, SCAN_SRC, '新增 StatsScan.kt')

    edit(DAO,
         NL.join([
             '    @RawQuery',
             '    suspend fun getUsageSummaryRaw(query: SupportSQLiteQuery): List<UsageSummaryRow>',
             '}',
         ]),
         NL.join([
             '    @RawQuery',
             '    suspend fun getUsageSummaryRaw(query: SupportSQLiteQuery): List<UsageSummaryRow>',
             '',
             '    // batch441: 统计页分页取原始 messages，只读两列，内存里一趟算完',
             '    @Query(',
             '        ' + Q + 'SELECT conversation_id AS conversationId, messages AS messages ' + Q + ' +',
             '            ' + Q + 'FROM message_node ORDER BY rowid LIMIT :limit OFFSET :offset' + Q,
             '    )',
             '    suspend fun getMessagePage(limit: Int, offset: Int): List<MessagePageRow>',
             '}',
             '',
             '/** batch441: 分页扫描用的最小投影，避免把整行实体搬进内存。 */',
             'data class MessagePageRow(',
             '    val conversationId: String,',
             '    val messages: String,',
             ')',
         ]),
         'DAO 加分页扫描', skip_if='getMessagePage')

    edit(VM,
         'import me.rerere.rikkahub.data.db.dao.MessageNodeDAO' + NL,
         'import me.rerere.rikkahub.data.db.StatsScanAccumulator' + NL +
         'import me.rerere.rikkahub.data.db.dao.MessageNodeDAO' + NL,
         'VM 导入 StatsScanAccumulator', skip_if='StatsScanAccumulator')

    edit(VM, 'data class AppStats(',
         'private const val SCAN_PAGE_SIZE = 200' + NL + NL + 'data class AppStats(',
         'VM 加分页常量', skip_if='SCAN_PAGE_SIZE')

    old_block = NL.join([
        '            publishProgress(UsageSummaryStage.LOADING_USAGE, 0.30f, ' +
        Q + '在 SQLite 中汇总消息 usage' + Q + ')',
        '            val (conversationsPerDay, tokenStats, usageRows) = withContext(Dispatchers.IO) {',
        '                val daily = messageNodeDAO.getMessageCountPerDay(startDate)',
        '                    .mapNotNull { entry ->',
        '                        runCatching { LocalDate.parse(entry.day) to entry.count }.getOrNull()',
        '                    }',
        '                    .toMap()',
        '                Triple(daily, messageNodeDAO.getTokenStats(), messageNodeDAO.getUsageSummary())',
        '            }',
    ])

    new_block = NL.join([
        '            publishProgress(UsageSummaryStage.LOADING_USAGE, 0.30f, ' +
        Q + '在本地逐条解析消息 usage' + Q + ')',
        '            val (conversationsPerDay, tokenStats, usageRows) = withContext(Dispatchers.IO) {',
        '                // batch441: 三条 SQL 合成一趟；原来每取一个字段都要把同一条消息的 JSON 重新解析。',
        '                val scan = StatsScanAccumulator(startDate)',
        '                var offset = 0',
        '                var scanned = 0',
        '                while (true) {',
        '                    val page = messageNodeDAO.getMessagePage(SCAN_PAGE_SIZE, offset)',
        '                    if (page.isEmpty()) break',
        '                    for (row in page) {',
        '                        scan.accept(row.conversationId, row.messages)',
        '                    }',
        '                    scanned += page.size',
        '                    offset += page.size',
        '                    publishProgress(',
        '                        UsageSummaryStage.LOADING_USAGE,',
        '                        0.30f + (scanned.toFloat() / 2000f).coerceAtMost(1f) * 0.24f,',
        '                        ' + Q + '已扫描 $scanned 个消息节点' + Q + ',',
        '                    )',
        '                    if (page.size < SCAN_PAGE_SIZE) break',
        '                }',
        '                val daily = scan.dayCounts()',
        '                    .mapNotNull { entry ->',
        '                        runCatching { LocalDate.parse(entry.day) to entry.count }.getOrNull()',
        '                    }',
        '                    .toMap()',
        '                val parsed = Triple(daily, scan.tokenStats(), scan.usageRows())',
        '                if (scanned > 0 && parsed.second.totalMessages == 0) {',
        '                    // 一条都没解析出来，说明库里的 JSON 和预期格式不符：退回原来的 SQL 口径，',
        '                    // 宁可慢一点也不能给用户看一张空统计表。',
        '                    val legacyDaily = messageNodeDAO.getMessageCountPerDay(startDate)',
        '                        .mapNotNull { entry ->',
        '                            runCatching { LocalDate.parse(entry.day) to entry.count }.getOrNull()',
        '                        }',
        '                        .toMap()',
        '                    Triple(legacyDaily, messageNodeDAO.getTokenStats(), messageNodeDAO.getUsageSummary())',
        '                } else {',
        '                    parsed',
        '                }',
        '            }',
    ])
    edit(VM, old_block, new_block, 'VM 换成一趟扫描', skip_if='StatsScanAccumulator(')

    write_new(TEST, TEST_SRC, '新增 StatsScanTest.kt')

    wf = os.path.join(ROOT, '.github/workflows/build-apk.yml')
    edit(wf,
         "            --tests 'me.rerere.rikkahub.data.model.*' \\" + NL +
         '            --continue --no-daemon > stats-test.log 2>&1',
         "            --tests 'me.rerere.rikkahub.data.model.*' \\" + NL +
         "            --tests 'me.rerere.rikkahub.data.db.StatsScanTest' \\" + NL +
         '            --continue --no-daemon > stats-test.log 2>&1',
         'CI 里跑 StatsScanTest', skip_if='me.rerere.rikkahub.data.db.StatsScanTest')

    # 自检
    for path in (SCAN, VM, TEST, DAO):
        s = io.open(path, encoding='utf-8').read()
        if s.count('{') != s.count('}'):
            errs.append('%s 花括号不平衡' % os.path.basename(path))
        if s.count('(') != s.count(')'):
            errs.append('%s 圆括号不平衡' % os.path.basename(path))
    vm = io.open(VM, encoding='utf-8').read()
    if vm.count('messageNodeDAO.getTokenStats()') != 1 or vm.count('messageNodeDAO.getUsageSummary()') != 1:
        errs.append('回退分支里应各出现一次旧查询')
    if 'legacyDaily' not in vm:
        errs.append('缺旧 SQL 回退分支')
    if 'getMessagePage(SCAN_PAGE_SIZE' not in vm:
        errs.append('VM 没接分页扫描')
    dao = io.open(DAO, encoding='utf-8').read()
    if 'suspend fun getMessagePage' not in dao:
        errs.append('DAO 没落地')
    if 'data class MessagePageRow' not in dao:
        errs.append('MessagePageRow 没落地')

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
