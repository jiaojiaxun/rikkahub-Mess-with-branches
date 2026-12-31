#!/usr/bin/env python3
# rh503: 把"统计/计费这类数字口径"的同类问题一次收干净：
#   1) 统计页原来只读 usage（一次回复的最后一步），工具多步回复被少算一大堆 token。
#      改为一律优先读每步累计值 totalXxx，旧消息（累计为 0）才回退 usage。
#   2) SQL 兜底同样只读 usage，且按天筛选用的是字符串比较；两处一起对齐。
#   3) 聊天仪表里的缓存命中率只累计最后一步的缓存量，命中率被压低；改为按累计值。
#   4) 热力图分档门槛在低活跃时三档相等，颜色全塌成最深色；改为严格递增。
#   5) 999_999 个 token 会显示成 1000.0K；改为进位成 1.00M。
#   6) 费用显示是截断，0.999 元显示成 0.99；改为四舍五入。
#   7) cron 表达式里周日写 7 被判成非法，任务永不触发；闰日表达式也只往后找 366 天。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = "app/src/main/java/me/rerere/rikkahub/data/db/StatsScan.kt"
D = "app/src/main/java/me/rerere/rikkahub/data/db/dao/MessageNodeDAO.kt"
C = "app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhDshChrome.kt"
P = "app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsPage.kt"
PRICE = "app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhDshPricing.kt"
CRON = "app/src/main/java/me/rerere/rikkahub/data/model/CronJob.kt"
W = "app/src/main/assets/whats_new.md"
MK = "scripts/verify_apk_markers.py"


def patch(path, pairs, marker):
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


# ---------------- 1) 扫描器：优先读每步累计值 ----------------
LITE_OLD = """internal data class StatsLiteUsage(
    val promptTokens: Int = 0,
    val completionTokens: Int = 0,
    val cachedTokens: Int = 0,
)"""
LITE_NEW = """internal data class StatsLiteUsage(
    val promptTokens: Int = 0,
    val completionTokens: Int = 0,
    val cachedTokens: Int = 0,
)

// rh503-scan: 一条回复如果有多个请求步骤（工具调用），usage 只留最后一步，
//  真正该统计的是这三个累计字段。旧消息没有这三个字段，读出 0，回退 usage。"""

MSG_OLD = """    val modelId: String? = null,
    val usage: StatsLiteUsage? = null,
)"""
MSG_NEW = """    val modelId: String? = null,
    val usage: StatsLiteUsage? = null,
    val totalPromptTokens: Int = 0,
    val totalCompletionTokens: Int = 0,
    val totalCachedTokens: Int = 0,
)"""

ACC_OLD = """            val usage = message.usage ?: continue
            promptTokens += usage.promptTokens.toLong()
            completionTokens += usage.completionTokens.toLong()
            cachedTokens += usage.cachedTokens.toLong()
            val key = UsageKey(conversationId, message.modelId, day)
            val slot = usageGroups.getOrPut(key) { LongArray(4) }
            slot[0] += 1
            slot[1] += usage.promptTokens.toLong()
            slot[2] += usage.completionTokens.toLong()
            slot[3] += usage.cachedTokens.toLong()"""

ACC_NEW = """            val usage = message.usage ?: continue
            // rh503: 多步骤回复要按累计值算，只读 usage 会让统计页比聊天里少一大截。
            val prompt = (if (message.totalPromptTokens > 0) message.totalPromptTokens else usage.promptTokens).toLong()
            val completion = (if (message.totalCompletionTokens > 0) message.totalCompletionTokens else usage.completionTokens).toLong()
            val cached = (if (message.totalCachedTokens > 0) message.totalCachedTokens else usage.cachedTokens).toLong()
            promptTokens += prompt
            completionTokens += completion
            cachedTokens += cached
            val key = UsageKey(conversationId, message.modelId, day)
            val slot = usageGroups.getOrPut(key) { LongArray(4) }
            slot[0] += 1
            slot[1] += prompt
            slot[2] += completion
            slot[3] += cached"""

patch(S, [(LITE_OLD, LITE_NEW), (MSG_OLD, MSG_NEW), (ACC_OLD, ACC_NEW)], marker="rh503-scan")

# ---------------- 2) SQL 兜底：同一口径 + 日期归一 ----------------
TK_OLD = """    "SELECT COUNT(*) AS totalMessages, " +
        "COALESCE(SUM(CAST(json_extract(j.value, '$.usage.promptTokens') AS INTEGER)), 0) AS promptTokens, " +
        "COALESCE(SUM(CAST(json_extract(j.value, '$.usage.completionTokens') AS INTEGER)), 0) AS completionTokens, " +
        "COALESCE(SUM(CAST(json_extract(j.value, '$.usage.cachedTokens') AS INTEGER)), 0) AS cachedTokens " +"""

TK_NEW = """    // rh503-dao: 和内存扫描器保持同一口径：优先每步累计值，旧消息回退 usage。
    "SELECT COUNT(*) AS totalMessages, " +
        "COALESCE(SUM(COALESCE(NULLIF(CAST(json_extract(j.value, '$.totalPromptTokens') AS INTEGER), 0), " +
        "CAST(json_extract(j.value, '$.usage.promptTokens') AS INTEGER), 0)), 0) AS promptTokens, " +
        "COALESCE(SUM(COALESCE(NULLIF(CAST(json_extract(j.value, '$.totalCompletionTokens') AS INTEGER), 0), " +
        "CAST(json_extract(j.value, '$.usage.completionTokens') AS INTEGER), 0)), 0) AS completionTokens, " +
        "COALESCE(SUM(COALESCE(NULLIF(CAST(json_extract(j.value, '$.totalCachedTokens') AS INTEGER), 0), " +
        "CAST(json_extract(j.value, '$.usage.cachedTokens') AS INTEGER), 0)), 0) AS cachedTokens " +"""

US_OLD = """    "COUNT(*) AS messageCount, " +
        "COALESCE(SUM(CAST(json_extract(j.value, '$.usage.promptTokens') AS INTEGER)), 0) AS promptTokens, " +
        "COALESCE(SUM(CAST(json_extract(j.value, '$.usage.completionTokens') AS INTEGER)), 0) AS completionTokens, " +
        "COALESCE(SUM(CAST(json_extract(j.value, '$.usage.cachedTokens') AS INTEGER)), 0) AS cachedTokens " +"""

US_NEW = """    "COUNT(*) AS messageCount, " +
        "COALESCE(SUM(COALESCE(NULLIF(CAST(json_extract(j.value, '$.totalPromptTokens') AS INTEGER), 0), " +
        "CAST(json_extract(j.value, '$.usage.promptTokens') AS INTEGER), 0)), 0) AS promptTokens, " +
        "COALESCE(SUM(COALESCE(NULLIF(CAST(json_extract(j.value, '$.totalCompletionTokens') AS INTEGER), 0), " +
        "CAST(json_extract(j.value, '$.usage.completionTokens') AS INTEGER), 0)), 0) AS completionTokens, " +
        "COALESCE(SUM(COALESCE(NULLIF(CAST(json_extract(j.value, '$.totalCachedTokens') AS INTEGER), 0), " +
        "CAST(json_extract(j.value, '$.usage.cachedTokens') AS INTEGER), 0)), 0) AS cachedTokens " +"""

DAY_OLD = """                "AND json_extract(j.value, '$.createdAt') >= ? " +"""
DAY_NEW = """                "AND date(substr(json_extract(j.value, '$.createdAt'), 1, 10)) >= ? " +"""

patch(D, [(TK_OLD, TK_NEW), (US_OLD, US_NEW), (DAY_OLD, DAY_NEW)], marker="rh503-dao")

# ---------------- 3) 聊天仪表：命中率按累计值 ----------------
CH_OLD = """            cached += usage.cachedTokens"""
CH_NEW = """            // rh503-chrome: 命中率的分子也按全部步骤累计，只取最后一步会把命中率压低。
            cached += if (message.totalCachedTokens > 0) message.totalCachedTokens else usage.cachedTokens"""

patch(C, [(CH_OLD, CH_NEW)], marker="rh503-chrome")

# ---------------- 4) 统计页：热力图分档 + 大数进位 + 口径说明 ----------------
HM_OLD = """    val activeCounts = conversationsPerDay.values.filter { it > 0 }.sorted()
    val q1 = activeCounts.getOrElse((activeCounts.size * 0.25).toInt()) { 1 }
    val q2 = activeCounts.getOrElse((activeCounts.size * 0.50).toInt()) { 2 }
    val q3 = activeCounts.getOrElse((activeCounts.size * 0.75).toInt()) { 3 }"""

HM_NEW = """    val activeCounts = conversationsPerDay.values.filter { it > 0 }.sorted()
    // rh503-page: 原来三档直接取分位值，低活跃时三档全相等（常常都是 1），
    //  于是"发了 2 条"和"发了 20 条"画成同一个最深色，分级等于没有。
    //  这里强制三档严格递增，相邻档至少差 1 条。
    val q1 = activeCounts.getOrElse((activeCounts.size * 0.25).toInt()) { 1 }
    val q2raw = activeCounts.getOrElse((activeCounts.size * 0.50).toInt()) { 2 }
    val q3raw = activeCounts.getOrElse((activeCounts.size * 0.75).toInt()) { 3 }
    val q2 = maxOf(q2raw, q1 + 1)
    val q3 = maxOf(q3raw, q2 + 1)"""

TK2_OLD = """            count >= 1_000_000 -> "%.2fM".format(count / 1_000_000.0)
            count >= 1_000 -> "%.1fK".format(count / 1_000.0)
            else -> count.toString()"""

TK2_NEW = """            count >= 1_000_000 -> "%.2fM".format(count / 1_000_000.0)
            count >= 1_000 -> {
                // rh503: 999_999 以前打成 1000.0K，现在进位成 1.00M。
                val k = count / 1_000.0
                if (k >= 999.95) "%.2fM".format(count / 1_000_000.0) else "%.1fK".format(k)
            }
            else -> count.toString()"""

GRID_OLD = """            StatCard(
                modifier = Modifier.weight(1f),
                icon = HugeIcons.Rocket01,
                label = stringResource(R.string.stats_page_launch_count),
                value = formatCount(stats.launchCount.toLong()),
            )
        }
    }
}"""

GRID_NEW = """            StatCard(
                modifier = Modifier.weight(1f),
                icon = HugeIcons.Rocket01,
                label = stringResource(R.string.stats_page_launch_count),
                value = formatCount(stats.launchCount.toLong()),
            )
        }
        // rh503-page: 把 Token 的统计口径写在页面上，数值和聊天里对不上时先看这句。
        Text(
            text = "Token 按每次回复的全部步骤累计 · 缓存部分已含在输入里",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}"""

patch(P, [(HM_OLD, HM_NEW), (TK2_OLD, TK2_NEW), (GRID_OLD, GRID_NEW)], marker="rh503-page")

# ---------------- 5) 费用显示：四舍五入 ----------------
PR_IMP_OLD = """import kotlinx.datetime.DayOfWeek"""
PR_IMP_NEW = """import kotlin.math.roundToInt
import kotlinx.datetime.DayOfWeek"""

PR_OLD = """        val rounded = (value * 100).toLong() / 100.0"""
PR_NEW = """        // rh503-price: 原来是截断，0.999 元显示成 0.99；改四舍五入。
        val rounded = (value * 100.0).roundToInt() / 100.0"""

patch(PRICE, [(PR_IMP_OLD, PR_IMP_NEW), (PR_OLD, PR_NEW)], marker="rh503-price")

# ---------------- 6) cron：周日 7 + 查找窗口 ----------------
CR_OLD = """            val weekdayPattern = parseField(parts[4], 0, 6) ?: return null"""
CR_NEW = """            // rh503-cron: 周日写 0 或 7 都合法，原来 7 被判成非法表达式，任务直接不跑。
            val weekdayPattern = (parseField(parts[4], 0, 7) ?: return null)
                .map { if (it == 7) 0 else it }
                .toSet()"""

CR2_OLD = """            for (i in 0 until 366 * 24 * 60) {"""
CR2_NEW = """            // rh503-cron: 原来只往后找 366 天，2 月 29 日这种四年一次的表达式会被算成永不触发。
            for (i in 0 until 1500 * 24 * 60) {"""

patch(CRON, [(CR_OLD, CR_NEW), (CR2_OLD, CR2_NEW)], marker="rh503-cron")

# ---------------- 7) 更新说明 ----------------
WHAT_OLD = """## 统计页
"""
WHAT_NEW = """## Token 口径

- 统计页的数字跟聊天里对齐了：一次回复只要中途调用过工具，就会分好几步向模型要答案，以前统计页只算最后一步，比聊天里显示的少一大截；现在按全部步骤累计。
- 页面上直接写清了这句话，两个数字对不上时先看那行小字。
- 缓存命中率也一样按全部步骤算，不会再被单步的缓存量压低。
- 热力图的深浅重新分了档：以前活跃度低的时候，几乎每个有消息的日子都画成最深色，看不出差别；现在按"1 条 / 2 条 / 3 条 / 更多"分开。
- 数字显示修了两处小毛病：999999 个 token 之前显示成 1000.0K，现在进位成 1.00M；费用之前是截断，0.999 元显示成 0.99，现在四舍五入。
- 定时任务：cron 里周日写 7 现在也认了（以前会当成无效表达式、任务永远不跑）；闰日这类四年一次的表达式也能算出来了。

## 统计页
"""

patch(W, [(WHAT_OLD, WHAT_NEW)], marker="## Token 口径")

# ---------------- 8) 安装包标记 ----------------
MK_OLD = """    ('stats heatmap scope', '只统计你自己发出的消息 · 最近 53 周'),"""
MK_NEW = """    ('stats heatmap scope', '只统计你自己发出的消息 · 最近 53 周'),
    # rh503: 统计页 Token 口径说明（每步都算、缓存含在输入里）
    ('stats tokens all steps note', 'Token 按每次回复的全部步骤累计'),
    ('stats cached inside prompt note', '缓存部分已含在输入里'),"""

patch(MK, [(MK_OLD, MK_NEW)], marker="stats tokens all steps note")
