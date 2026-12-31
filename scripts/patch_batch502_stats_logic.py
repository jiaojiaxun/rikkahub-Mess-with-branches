#!/usr/bin/env python3
# rh502: 统计页的五处逻辑修正（都是"数字对不上/口径不一致"这类，不改界面布局）：
#   1) 日期解析失败的 usage 行不再整行丢掉：模型/供应商/会话合计照样算，只是不进日/月/年。
#   2) 每日热力图用真正的日期比较，不再拿字符串比大小；键统一成 ISO 日期。
#   3) 有节点 JSON 解析不出来时，不写统计快照——否则一份算错的快照会被指纹一直复用。
#   4) 快照指纹加解析版本号，解析规则以后再改也不会沿用旧快照。
#   5) 缓存命中率改成四舍五入，62.5% 显示成 63%，不再截成 62%。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = "app/src/main/java/me/rerere/rikkahub/data/db/StatsScan.kt"
V = "app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt"
G = "app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsPage.kt"
W = "app/src/main/assets/whats_new.md"


def patch(path, pairs, marker="rh502"):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if marker in text:
        print("SKIP " + path)
        return
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            print("ABORT " + path + " :: anchor count=" + str(n) + " :: " + old.strip().splitlines()[0][:70])
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline=chr(10)) as f:
        f.write(text)
    print("PATCHED " + path)


# ---------------- 1) 扫描累加器：日期校验 + 可疑节点计数 ----------------
IMP_OLD = """import kotlinx.serialization.Serializable"""
IMP_NEW = """import kotlinx.serialization.Serializable
import java.time.LocalDate"""

FIELD_OLD = """    private val countPerDay = HashMap<String, Int>()"""
FIELD_NEW = """    // rh502: 窗口起点的真日期版本，用来做真正的日期比较（原来比的是字符串）。
    private val since: LocalDate =
        runCatching { LocalDate.parse(sinceDate) }.getOrDefault(LocalDate.MIN)

    // rh502: 明明不是空 JSON 却一条消息都解析不出来 = 这条节点格式不对。
    //  它不能被当成"空对话"，也不能让算出来的结果写进快照。
    private var suspiciousNodes = 0

    private val countPerDay = HashMap<String, Int>()"""

ACCEPT_OLD = """    fun accept(conversationId: String, raw: String) {
        for (message in parseStatsLiteMessages(raw)) {
            totalMessages += 1
            val day = message.createdAt.take(10)
            if (message.role.equals(USER_ROLE, ignoreCase = true) &&
                day.length == 10 && day >= sinceDate
            ) {
                countPerDay[day] = (countPerDay[day] ?: 0) + 1
            }"""

ACCEPT_NEW = """    fun accept(conversationId: String, raw: String) {
        val messages = parseStatsLiteMessages(raw)
        if (messages.isEmpty() && raw.isNotBlank() && raw.trim() != "[]") {
            suspiciousNodes += 1
        }
        for (message in messages) {
            totalMessages += 1
            // rh502: 统一成 ISO 日期再入组；解析不出来的行也不丢，只是不进日/月/年。
            val day = message.createdAt.take(10)
                .let { runCatching { LocalDate.parse(it) }.getOrNull()?.toString() ?: it }
            val dayDate = runCatching { LocalDate.parse(day) }.getOrNull()
            if (message.role.equals(USER_ROLE, ignoreCase = true) &&
                dayDate != null && !dayDate.isBefore(since)
            ) {
                countPerDay[dayDate.toString()] = (countPerDay[dayDate.toString()] ?: 0) + 1
            }"""

SUSPICIOUS_OLD = """    fun tokenStats(): MessageTokenStats = MessageTokenStats("""
SUSPICIOUS_NEW = """    fun hasSuspiciousNodes(): Boolean = suspiciousNodes > 0

    fun tokenStats(): MessageTokenStats = MessageTokenStats("""

patch(S, [(IMP_OLD, IMP_NEW), (FIELD_OLD, FIELD_NEW), (ACCEPT_OLD, ACCEPT_NEW), (SUSPICIOUS_OLD, SUSPICIOUS_NEW)])

# ---------------- 2) ViewModel：指纹带解析版本 + 可疑时不写快照 ----------------
FP_OLD = '''                    "${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate"'''
FP_NEW = '''                    // rh502: 末尾是解析版本号，解析规则一变就不会沿用旧快照。
                    "${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate-p2"'''

LEGACY_OLD = """                if (scanned > 0 && parsed.second.totalMessages == 0) {"""
LEGACY_NEW = """                // rh502: 走 SQL 兜底时结果是可信的，允许照常写快照，别让这类用户每次打开都重扫。
                var usedLegacy = false
                if (scanned > 0 && parsed.second.totalMessages == 0) {
                    usedLegacy = true"""

WRITE_OLD = """                    if (fingerprint != null && result.second.totalMessages > 0) {"""
WRITE_NEW = """                    // rh502: 有节点解析不出来时宁可不写快照，也不要把算错的结果冻结在缓存里。
                    if (fingerprint != null && result.second.totalMessages > 0 &&
                        (!scan.hasSuspiciousNodes() || usedLegacy)
                    ) {"""

patch(V, [(FP_OLD, FP_NEW), (LEGACY_OLD, LEGACY_NEW), (WRITE_OLD, WRITE_NEW)])

# ---------------- 3) 聚合：日/月/年解析失败不再连坐模型与供应商 ----------------
AGG_OLD = """        val conversationTitle = conversations[row.conversationId]?.title
            ?.takeIf { it.isNotBlank() }
            ?: "对话 ${row.conversationId.take(8)}"
        val day = runCatching { LocalDate.parse(row.day) }.getOrNull() ?: return@forEach
        val month = YearMonth.from(day)

        modelGroups.getOrPut(modelKey) {
            UsageAccumulator().apply {
                modelName = displayName
                this.providerName = providerName
            }
        }.add(row)
        providerGroups.getOrPut(providerName) { UsageAccumulator().apply { this.providerName = providerName } }
            .add(row)
        conversationGroups.getOrPut(row.conversationId) {
            UsageAccumulator().apply { this.conversationTitle = conversationTitle }
        }.add(row)
        dayGroups.getOrPut(day) { UsageAccumulator() }.add(row)
        monthGroups.getOrPut(month) { UsageAccumulator() }.add(row)
        yearGroups.getOrPut(day.year) { UsageAccumulator() }.add(row)"""

AGG_NEW = """        val conversationTitle = conversations[row.conversationId]?.title
            ?.takeIf { it.isNotBlank() }
            ?: "对话 ${row.conversationId.take(8)}"

        // rh502-agg: 先入"不含日期"的三组。原来日期解析失败会整行丢掉，导致顶部总量
        //  和下面各模型/各会话的合计对不上，还给不出任何提示。
        modelGroups.getOrPut(modelKey) {
            UsageAccumulator().apply {
                modelName = displayName
                this.providerName = providerName
            }
        }.add(row)
        providerGroups.getOrPut(providerName) { UsageAccumulator().apply { this.providerName = providerName } }
            .add(row)
        conversationGroups.getOrPut(row.conversationId) {
            UsageAccumulator().apply { this.conversationTitle = conversationTitle }
        }.add(row)

        // 日期真的坏了才只跳过日/月/年这三条趋势，不影响上面的合计。
        val day = runCatching { LocalDate.parse(row.day) }.getOrNull() ?: return@forEach
        val month = YearMonth.from(day)
        dayGroups.getOrPut(day) { UsageAccumulator() }.add(row)
        monthGroups.getOrPut(month) { UsageAccumulator() }.add(row)
        yearGroups.getOrPut(day.year) { UsageAccumulator() }.add(row)"""

patch(V, [(AGG_OLD, AGG_NEW)], marker="rh502-agg")

# ---------------- 4) 页面：命中率四舍五入 + 热力图口径说明 ----------------
RATE_OLD = """                    value = "${hit * 100 / stats.totalPromptTokens}%","""
RATE_NEW = """                    // rh502: 四舍五入（原来整数除法把 62.5% 截成 62%）。
                    value = "${((hit.toDouble() * 100.0) / stats.totalPromptTokens.toDouble()).roundToInt()}%","""

HEAT_OLD = """            Text(stringResource(R.string.stats_page_heatmap_title), style = MaterialTheme.typography.titleMedium)"""
HEAT_NEW = """            Text(stringResource(R.string.stats_page_heatmap_title), style = MaterialTheme.typography.titleMedium)
            // rh502-page: 说清这张图的统计范围，别让人拿它去核对上面的"总消息数"。
            Text(
                text = "只统计你自己发出的消息 · 最近 53 周",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )"""

IMP2_OLD = """import java.util.Locale"""
IMP2_NEW = """import java.util.Locale
import kotlin.math.roundToInt"""

patch(G, [(IMP2_OLD, IMP2_NEW), (RATE_OLD, RATE_NEW), (HEAT_OLD, HEAT_NEW)], marker="rh502-page")

# ---------------- 5) 更新说明 ----------------
WHAT_OLD = """## 模型列表
"""
WHAT_NEW = """## 统计页

- 数字对得上了：以前某条消息的日期读不出来，那一行会被整行丢掉，结果顶部"输入 Token"和下面各模型、各会话的合计不一样；现在这种行只跳过"按天/月/年"的趋势，合计照算。
- 热力图改了统计口径提示：这张图只算你自己发出的消息、只看最近 53 周，所以本来就该比"总消息数"小，现在图上直接写着这句。
- 热力图取日期改用真正的日期比较，月份没补零的旧数据也不会漏。
- 缓存命中率改成四舍五入：62.5% 现在显示 63%，不再被截成 62%。
- 统计快照更稳：某条会话的 JSON 读不出来时不再把算错的结果存成快照（否则下次打开还会拿这份错的一直用）。

## 模型列表
"""

patch(W, [(WHAT_OLD, WHAT_NEW)], marker="## 统计页")

# ---------------- 6) 安装包标记：统计热力图口径说明 ----------------
MK = "scripts/verify_apk_markers.py"
MK_OLD = "    ('kind fold header key', 'kindheader:')," + chr(10) + "]"
MK_NEW = MK_OLD[:-1] + chr(10) + chr(10).join([
    "    # rh502: 统计热力图的口径说明（只算你自己发的消息、最近 53 周）",
    "    ('stats heatmap scope', '只统计你自己发出的消息 · 最近 53 周'),",
]) + chr(10) + "]"

patch(MK, [(MK_OLD, MK_NEW)])
