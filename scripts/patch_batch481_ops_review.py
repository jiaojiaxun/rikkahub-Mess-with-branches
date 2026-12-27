#!/usr/bin/env python3
# rhOps481: 逐行复审后的修正（日志本体 + 面板）。
# 1) attach() 每次 Activity 重建都在主线程读整份日志做对账；改成每进程只扫一次，且读盘不持锁。
# 2) syncNow 用 runCatching 会把 CancellationException 一起吞掉，破坏结构化并发。
# 3) 同步水位从"取时钟那一刻"改成"真正上传出去的最新一条"，避免时钟回跳时出现
#    "标成已同步却没上传"。
# 4) 已经有上传在飞时，定时器不再白等 5 分钟退避。
# 5) trim 注释还写着 512 KB；且原实现只留尾巴 400 行，一轮超过 400 条会把没上传的条目裁掉。
#    现在未同步的行一律保留，写盘改临时文件 + rename（被杀不会截断整个日志），并限速。
# 6) 面板 5 秒轮询里的 snapshot 没兜底，抛一次就再也不刷新；失败文案可能为 null。
# 7) 删掉三个已被 snapshot 取代的死接口；截断不再切在代理对中间。
# syncNow 整函数重写（靠首尾锚点定位，不依赖函数体原文），顺带把缩进补齐。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

OLD_ATTACH = """            synchronized(lock) {
                if (pendingSince == 0L && lastSyncAt == 0L) {
                    val p = prefs(ctx)
                    pendingSince = p.getLong(K_PENDING, 0L)
                    lastSyncAt = p.getLong(K_LAST, 0L)
                }
                // 对账：进程在"写日志"与"落盘起点"之间被杀时，这里把这一轮补起来
                if (pendingSince == 0L) {
                    val fresh = entries(ctx, 4096).filter { it.ts > lastSyncAt }
                    val oldest = fresh.lastOrNull()?.ts ?: 0L
                    if (oldest > 0L) {
                        pendingSince = oldest
                        persist(ctx)
                    }
                }
            }
"""

NEW_ATTACH = """            synchronized(lock) {
                if (pendingSince == 0L && lastSyncAt == 0L) {
                    val p = prefs(ctx)
                    pendingSince = p.getLong(K_PENDING, 0L)
                    lastSyncAt = p.getLong(K_LAST, 0L)
                }
            }
            // 对账：进程在"写日志"与"落盘起点"之间被杀时，这里把这一轮补起来。
            // rhOps481: 每进程只扫一次，且不在锁里读盘——否则每次 Activity 重建都要在主线程
            // 把日志整份读进来解析一遍。
            if (!reconciled) {
                reconciled = true
                if (pendingSince == 0L) {
                    val boundary = lastSyncAt
                    val oldest = entries(ctx, READ_ALL).lastOrNull { it.ts > boundary }?.ts ?: 0L
                    if (oldest > 0L) {
                        synchronized(lock) {
                            if (pendingSince == 0L) {
                                pendingSince = oldest
                                persist(ctx)
                            }
                        }
                    }
                }
            }
"""

NEW_FLAGS = """    @Volatile private var lastAt = 0L
    // rhOps481: 对账扫描每进程只做一次，避免每次 Activity 重建都读整份日志
    @Volatile private var reconciled = false
    // rhOps481: 裁剪限速（未同步条目多到裁不掉时，别每次写都全文重读）
    @Volatile private var lastTrimAt = 0L
    // rhOps481: 读全量——拿 4096 当上限时，未同步条目超过它会让最老的几条被跳过，
    // 同步后又被标成已同步（真丢数据）。上限交给文件大小本身。
    private const val READ_ALL = Int.MAX_VALUE
"""

OLD_DEAD1 = """    fun pendingSinceMillis(): Long = pendingSince

    fun lastSyncAtMillis(): Long = lastSyncAt

"""

OLD_DEAD2 = """    /** 真正还没同步的条数：面板上那个数字不能拿 8 条预览去数。 */
    fun pendingCount(context: Context? = null): Int {
        val ctx = context ?: return 0
        return entries(ctx, 4096).count { it.ts > lastSyncAt }
    }

"""

OLD_IFDUE = """        if (System.currentTimeMillis() < retryAt) return null
        if (dueInMillis() != 0L) return null
"""
NEW_IFDUE = """        if (System.currentTimeMillis() < retryAt) return null
        // rhOps481: 已经有上传在飞就别再打一次（否则会白吃一个 5 分钟退避）
        if (uploading.get()) return null
        if (dueInMillis() != 0L) return null
"""

NEW_TRIM = '''    private fun trim(file: File) {
        // 便宜的体积判断：没到 96 KB 就不读文件，避免每次写都全文扫一遍
        if (file.length() < 96L * 1024L) return
        // 真要读的时候也限速：未同步条目多到裁不掉时，否则每次写都会把整份日志重读一遍
        val now = System.currentTimeMillis()
        if (now - lastTrimAt < 60_000L) return
        lastTrimAt = now
        val lines = file.readLines()
        if (lines.size <= MAX) return
        // rhOps481: 还没同步的行一律留着——原实现只留尾部 400 行，一轮里超过 400 条就会
        // 把没上传的操作直接裁掉，这是真的丢数据。
        val keepFrom = lines.size - MAX
        val boundary = lastSyncAt
        val kept = ArrayList<String>(lines.size)
        lines.forEachIndexed { index, line ->
            if (index >= keepFrom || tsOf(line) > boundary) kept.add(line)
        }
        // 先写临时文件再 rename：写一半被杀掉时不会把整份日志截断
        val temp = File(file.parentFile, file.name + ".tmp")
        temp.writeText(kept.joinToString("\\n", postfix = "\\n"))
        if (!temp.renameTo(file)) {
            runCatching { file.writeText(kept.joinToString("\\n", postfix = "\\n")) }
            temp.delete()
        }
    }

    /** 从一行 JSON 里抠出 ts；抠不出就返回 0（当作很旧的条目）。 */
    private fun tsOf(line: String): Long {
        val key = "\\\"ts\\\":"
        val at = line.indexOf(key)
        if (at < 0) return 0L
        var i = at + key.length
        var value = 0L
        while (i < line.length && line[i].isDigit()) {
            value = value * 10 + (line[i] - '0')
            i++
        }
        return value
    }

    /** rhOps481: 截断时不切在代理对中间，避免 JSON 里出现孤立代理。 */
    private fun clip(text: String): String {
        if (text.length <= 120) return text
        val cut = text.substring(0, 120)
        return if (cut.last().isHighSurrogate()) cut.substring(0, cut.length - 1) else cut
    }
'''

NEW_SYNC = '''    ): Result<String> = withContext(Dispatchers.IO) {
        if (!uploading.compareAndSet(false, true)) {
            return@withContext Result.failure(IllegalStateException("同步已在进行中"))
        }
        val outcome: Result<String> = try {
            runCatching {
                attach(context)
                val config = settingsStore.settingsFlow.value.webDavConfig
                if (config.url.isBlank()) error("WebDAV 地址为空，请先在备份页填写")
                // 先取时间界再读日志：界之后写入的记录留给下一轮，避免漏传却标成已同步
                val cutoff = System.currentTimeMillis()
                val all = entries(context, READ_ALL)
                if (all.isEmpty()) {
                    // rhOps479: 空日志却开着窗口，必须收掉，否则面板永远停在"即将同步"
                    synchronized(lock) { pendingSince = 0L; persist(context.applicationContext) }
                    error("还没有记录到任何操作")
                }
                // 只装没同步过的条目：包不随时间膨胀
                val todo = all.filter { it.ts > lastSyncAt }
                if (todo.isEmpty()) {
                    // rhOps479: 没有待同步条目就结束这一轮，不留悬挂窗口
                    synchronized(lock) { pendingSince = 0L; persist(context.applicationContext) }
                    error("没有待同步的操作")
                }
                val windowStart = if (pendingSince > 0L) pendingSince else todo.last().ts
                val payload = buildJsonObject {
                    put("app", "rikkahub-fork")
                    put("schema", 1)
                    put("kind", "ops-journal")
                    put("syncedAt", cutoff)
                    put("windowStart", windowStart)
                    put("count", todo.size)
                    put(
                        "ops",
                        buildJsonArray {
                            todo.forEach { e ->
                                add(
                                    buildJsonObject {
                                        put("ts", e.ts)
                                        put("kind", e.kind)
                                        put("detail", e.detail)
                                    }
                                )
                            }
                        }
                    )
                }.toString()
                val name = "ops-" + nameFmt.format(Instant.ofEpochMilli(cutoff)) + ".json"
                val client = WebDavClient(config, httpClient)
                client.ensureCollectionExists().getOrThrow()
                client.ensureCollectionExists("ops").getOrThrow()
                client.put(
                    path = "ops/" + name,
                    data = payload.toByteArray(Charsets.UTF_8),
                    contentType = "application/json",
                ).getOrThrow()
                synchronized(lock) {
                    // rhOps481: 水位取"真正传出去的最新一条"，不取时钟那一刻——
                    // 时钟回跳时按时间戳封界会把没上传的条目标成已同步。
                    lastSyncAt = minOf(cutoff, todo.first().ts)
                    // 上传途中又冒出来的操作不算已同步，它们自己开启下一轮计时
                    pendingSince = entries(context, READ_ALL).lastOrNull { it.ts > lastSyncAt }?.ts ?: 0L
                    retryAt = 0L
                    // rhOps479: 同步完清掉去重状态，紧接着做同一个操作要能记下来
                    lastKind = ""
                    lastDetail = ""
                    lastAt = 0L
                    // rhOps480: 记下这次传到远端的具体文件，面板上能看出自动同步传了什么
                    prefs(context.applicationContext).edit().putString(K_NAME, name).apply()
                    persist(context.applicationContext)
                }
                Log.i(TAG, "synced " + name + " (" + payload.length + " bytes)")
                name
            }
        } finally {
            uploading.set(false)
        }
        // rhOps481: runCatching 会把 CancellationException 一起吞掉，取消必须往上抛
        val cancelled = outcome.exceptionOrNull()
        if (cancelled is kotlinx.coroutines.CancellationException) throw cancelled
        outcome
    }

'''

CARD_OLD = """            // rhOps478: 读盘已在 IO 线程，且只读一次
            snap = OpsJournal.snapshot(context, 8)
            delay(5_000L)
"""
CARD_NEW = """            // rhOps478: 读盘已在 IO 线程，且只读一次
            // rhOps481: 抛一次不能让 5 秒轮询死掉
            try {
                snap = OpsJournal.snapshot(context, 8)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Throwable) {
                android.util.Log.w("OpsJournal", "panel snapshot: " + e.message)
            }
            delay(5_000L)
"""

PAIRS = [
    ("    @Volatile private var lastAt = 0L\n", NEW_FLAGS),
    ("        val text = detail.take(120)\n", "        val text = clip(detail)\n"),
    (OLD_ATTACH, NEW_ATTACH),
    (OLD_DEAD1, ""),
    (OLD_DEAD2, ""),
    (OLD_IFDUE, NEW_IFDUE),
]

full = os.path.join(ROOT, JOURNAL)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps481" in text:
    print("SKIP " + JOURNAL)
else:
    for old, new in PAIRS:
        if text.count(old) != 1:
            print("ABORT " + JOURNAL + " count=" + str(text.count(old)) + " " + repr(old[:50]))
            sys.exit(1)
        text = text.replace(old, new, 1)

    start_marker = "    ): Result<String> = withContext(Dispatchers.IO) {\n"
    end_marker = "\n    fun timestampText(ts: Long): String ="
    if text.count(start_marker) != 1 or text.count(end_marker) != 1:
        print("ABORT syncNow markers " + str(text.count(start_marker)) + "/" + str(text.count(end_marker)))
        sys.exit(1)
    start = text.index(start_marker)
    end = text.index(end_marker)
    if end < start:
        print("ABORT syncNow order")
        sys.exit(1)
    text = text[:start] + NEW_SYNC + "    fun timestampText(ts: Long): String =" + text[end + len(end_marker):]

    trim_start = "    private fun trim(file: File) {"
    if text.count(trim_start) != 1 or not text.endswith("    }\n}\n"):
        print("ABORT trim markers " + str(text.count(trim_start)))
        sys.exit(1)
    text = text[:text.index(trim_start)] + NEW_TRIM + "}\n"

    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + JOURNAL)

card = os.path.join(ROOT, CARD)
with io.open(card, encoding="utf-8") as f:
    ctext = f.read()
if "panel snapshot" in ctext:
    print("SKIP " + CARD)
else:
    if ctext.count(CARD_OLD) != 1:
        print("ABORT " + CARD + " count=" + str(ctext.count(CARD_OLD)))
        sys.exit(1)
    ctext = ctext.replace(CARD_OLD, CARD_NEW, 1)
    bad = 'onFailure = { "同步失败：${it.message}" },'
    if ctext.count(bad) == 1:
        ctext = ctext.replace(bad, 'onFailure = { "同步失败：" + (it.message ?: "未知错误") },', 1)
    with io.open(card, "w", encoding="utf-8", newline="\n") as f:
        f.write(ctext)
    print("PATCHED " + CARD)

print("RESULT:OK rhOps481")
