#!/usr/bin/env python3
# rhOps483: 第三轮逐行复审后的三处收口
# 1) 面板 snapshot 仍按 4096 读，和"全量"口径不一致 -> 统一 READ_ALL
# 2) syncNow 成功后第二次 entries() 全量读盘在锁里做 -> 挪到锁外，先把值算好再进锁
# 3) 发消息的 40 字截断可能切在代理对中间 -> 统一走 brief()，clip() 复用同一实现
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CHAT = "app/src/main/java/me/rerere/rikkahub/service/ChatService.kt"

J1_OLD = """        val all = entries(context, 4096)
"""
J1_NEW = """        // rhOps483: 和同步口径一致，读全量（上限由日志硬上限兜住）
        val all = entries(context, READ_ALL)
"""

J2_OLD = """                synchronized(lock) {
                    // rhOps481: 水位取"真正传出去的最新一条"，不取时钟那一刻——
                    // 时钟回跳时按时间戳封界会把没上传的条目标成已同步。
                    lastSyncAt = minOf(cutoff, todo.first().ts)
                    // 上传途中又冒出来的操作不算已同步，它们自己开启下一轮计时
                    pendingSince = entries(context, READ_ALL).lastOrNull { it.ts > lastSyncAt }?.ts ?: 0L
                    retryAt = 0L
"""
J2_NEW = """                // rhOps481: 水位取"真正传出去的最新一条"，不取时钟那一刻——
                // 时钟回跳时按时间戳封界会把没上传的条目标成已同步。
                val newLast = minOf(cutoff, todo.first().ts)
                // rhOps483: 上传途中又冒出来的操作不算已同步（它们自己开启下一轮计时）。
                // 这次读盘放到锁外：锁里只做内存赋值，别让别的线程等一次全量读。
                val nextPending = entries(context, READ_ALL).lastOrNull { it.ts > newLast }?.ts ?: 0L
                synchronized(lock) {
                    lastSyncAt = newLast
                    pendingSince = nextPending
                    retryAt = 0L
"""

J3_OLD = """    /** rhOps481: 截断时不切在代理对中间，避免 JSON 里出现孤立代理。 */
    private fun clip(text: String): String {
        if (text.length <= 120) return text
        val cut = text.substring(0, 120)
        return if (cut.last().isHighSurrogate()) cut.substring(0, cut.length - 1) else cut
    }
"""
J3_NEW = """    /** rhOps481: 截断时不切在代理对中间，避免 JSON 里出现孤立代理。 */
    private fun clip(text: String): String = brief(text, 120)

    /** rhOps483: 调用方拼前缀前用同一套截断，emoji 不会被切成半个。 */
    fun brief(text: String, max: Int = 40): String {
        if (text.length <= max) return text
        val cut = text.substring(0, max)
        return if (cut.last().isHighSurrogate()) cut.substring(0, cut.length - 1) else cut
    }
"""

C1_OLD = """                if (text.isEmpty()) "发送了一条非文本消息" else "发送消息：" + text.take(40)
"""
C1_NEW = """                if (text.isEmpty()) "发送了一条非文本消息" else "发送消息：" + OpsJournal.brief(text)
"""


def apply(path, mark, pairs):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if mark in text:
        print("SKIP " + path)
        return
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT count=" + str(text.count(old)) + " in " + path + " :: " + repr(old[:60]))
            sys.exit(1)
    for old, new in pairs:
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + path)


apply(JOURNAL, "rhOps483: 和同步口径一致", [(J1_OLD, J1_NEW)])
apply(JOURNAL, "rhOps483: 上传途中又冒出来的操作", [(J2_OLD, J2_NEW)])
apply(JOURNAL, "rhOps483: 调用方拼前缀前", [(J3_OLD, J3_NEW)])
apply(CHAT, "OpsJournal.brief(text)", [(C1_OLD, C1_NEW)])

print("RESULT:OK rhOps483")
