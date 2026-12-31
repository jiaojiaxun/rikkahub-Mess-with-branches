#!/usr/bin/env python3
# rh504: 对抗性复查抓到的问题（都是 rh503 修完口径之后新暴露的）：
#   1) 统计快照的版本号没跟着口径走：升级后仍命中旧快照，看到的还是"只算最后一步"的旧数字。
#      版本 1 -> 2，指纹 -p2 -> -p3，强制重算一次。
#   2) 扫描器对"只有累计值、没有 usage 字段"的消息会整条 continue 掉，仍是丢行。
#   3) Token 单位切到"统一按百万"时，1000~9999 个 token 显示成 0.00M。
#   4) 对话数/消息数格式化在 999_999 时打成 1000.0K。
#   5) 页面口径说明补一句"首次打开会按新口径重算"，让人知道数字为什么变大。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE = "app/src/main/java/me/rerere/rikkahub/data/db/StatsSnapshotStore.kt"
V = "app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt"
S = "app/src/main/java/me/rerere/rikkahub/data/db/StatsScan.kt"
P = "app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsPage.kt"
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


# ---------------- 1) 快照版本跟着口径走 ----------------
ST_OLD = """        const val SNAPSHOT_VERSION = 1"""
ST_NEW = """        // rh504: 口径一改就必须让旧快照失效，否则升级后还会显示按旧口径算的数字（版本 2）。
        const val SNAPSHOT_VERSION = 2"""

patch(STORE, [(ST_OLD, ST_NEW)], marker="rh504:")

VM_V_OLD = """                                version = 1,"""
VM_V_NEW = """                                // rh504: 与 SNAPSHOT_VERSION 保持一致，口径变了旧快照不再命中。
                                version = 2,"""

VM_FP_OLD = '                    "${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate-p2"'
VM_FP_NEW = '                    "${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate-p3"'

patch(V, [(VM_V_OLD, VM_V_NEW), (VM_FP_OLD, VM_FP_NEW)], marker="rh504:")

# ---------------- 2) 只有累计值、没有 usage 的消息不再被整条丢掉 ----------------
S_OLD = """            val usage = message.usage ?: continue
            // rh503: 多步骤回复要按累计值算，只读 usage 会让统计页比聊天里少一大截。
            val prompt = (if (message.totalPromptTokens > 0) message.totalPromptTokens else usage.promptTokens).toLong()
            val completion = (if (message.totalCompletionTokens > 0) message.totalCompletionTokens else usage.completionTokens).toLong()
            val cached = (if (message.totalCachedTokens > 0) message.totalCachedTokens else usage.cachedTokens).toLong()"""

S_NEW = """            // rh504: 有的数据只有累计值、没有 usage 字段，原来 `usage ?: continue` 会把这种消息整条丢掉。
            val usage = message.usage
            // rh503: 多步骤回复要按累计值算，只读 usage 会让统计页比聊天里少一大截。
            val prompt = (if (message.totalPromptTokens > 0) message.totalPromptTokens else usage?.promptTokens ?: 0).toLong()
            val completion = (if (message.totalCompletionTokens > 0) message.totalCompletionTokens else usage?.completionTokens ?: 0).toLong()
            val cached = (if (message.totalCachedTokens > 0) message.totalCachedTokens else usage?.cachedTokens ?: 0).toLong()
            // 三样都没有才是真的没用量，这时才跳过。
            if (usage == null && prompt == 0L && completion == 0L && cached == 0L) continue"""

patch(S, [(S_OLD, S_NEW)], marker="rh504:")

# ---------------- 3) 百万单位的小值 + 4) 大数进位 ----------------
P_M_OLD = """    val millions = count / 1_000_000.0
    return when {
        millions >= 100.0 -> millions.toInt().toString() + "M"
        millions >= 10.0 -> "%.1fM".format(millions)
        else -> "%.2fM".format(millions)
    }"""

P_M_NEW = """    val millions = count / 1_000_000.0
    return when {
        // rh504: 不足 0.01M（1000~9999 个 token）别再显示成 0.00M，退回按 K 显示。
        millions < 0.01 -> "%.1fK".format(count / 1_000.0)
        millions >= 100.0 -> millions.toInt().toString() + "M"
        millions >= 10.0 -> "%.1fM".format(millions)
        else -> "%.2fM".format(millions)
    }"""

P_C_OLD = """private fun formatCount(count: Long): String = when {
    count >= 1_000_000 -> "%.1fM".format(count / 1_000_000.0)
    count >= 1_000 -> "%.1fK".format(count / 1_000.0)
    else -> count.toString()
}"""

P_C_NEW = """private fun formatCount(count: Long): String = when {
    count >= 1_000_000 -> "%.1fM".format(count / 1_000_000.0)
    count >= 1_000 -> {
        // rh504: 999_999 以前打成 1000.0K，和 Token 那边一样进位成 1.00M。
        val k = count / 1_000.0
        if (k >= 999.95) "%.2fM".format(count / 1_000_000.0) else "%.1fK".format(k)
    }
    else -> count.toString()
}"""

P_CAP_OLD = """            text = "Token 按每次回复的全部步骤累计 · 缓存部分已含在输入里","""
P_CAP_NEW = """            text = "Token 按每次回复的全部步骤累计 · 缓存部分已含在输入里 · 首次打开会按新口径重算","""

patch(P, [(P_M_OLD, P_M_NEW), (P_C_OLD, P_C_NEW), (P_CAP_OLD, P_CAP_NEW)], marker="rh504:")

# ---------------- 5) 更新说明 + 标记 ----------------
WHAT_OLD = """## 统计页
"""
WHAT_NEW = """## 重算说明

- 统计口径改过以后，第一次打开统计页会把旧快照作废重算一遍，数字会变大，这是把以前漏算的步骤补回来。
- Token 单位切到"统一按百万"时，1000 到 9999 个 token 以前显示成 0.00M，现在按 K 显示。

## 统计页
"""

patch(W, [(WHAT_OLD, WHAT_NEW)], marker="## 重算说明")

MK_OLD = """    ('stats cached inside prompt note', '缓存部分已含在输入里'),"""
MK_NEW = """    ('stats cached inside prompt note', '缓存部分已含在输入里'),
    # rh504: 口径变更后首次打开会重算（同时作为旧快照失效的证据）
    ('stats snapshot recalced', '首次打开会按新口径重算'),"""

patch(MK, [(MK_OLD, MK_NEW)], marker="stats snapshot recalced")
