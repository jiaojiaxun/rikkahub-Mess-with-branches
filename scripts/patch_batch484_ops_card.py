#!/usr/bin/env python3
# rhOps484: 面板两处诚实性/健壮性修正
# 1) 手动同步后那次 snapshot 没兜底，抛一次就是 rememberCoroutineScope 里的未捕获异常
# 2) "累计记录"其实是"日志当前行数"——裁剪会掉已同步的老行，不能当终身计数
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"

C1_OLD = """                text = "累计记录 $total 条　已同步 ${if (total > pending) total - pending else 0} 条",
"""
C1_NEW = """                // rhOps484: 这数是"日志文件里还有多少行"，裁剪会把已同步的老行清掉，
                // 不能当终身累计；标签按真实口径写。
                text = "日志内累计记录 $total 条　待同步 $pending 条",
"""

C2_OLD = """                            syncing = false
                            snap = OpsJournal.snapshot(context, 8)
"""
C2_NEW = """                            syncing = false
                            // rhOps484: 这里抛出去就是 rememberCoroutineScope 的未捕获异常
                            runCatching { OpsJournal.snapshot(context, 8) }
                                .onSuccess { snap = it }
                                .onFailure { android.util.Log.w("OpsJournal", "refresh: " + it.message) }
"""

full = os.path.join(ROOT, CARD)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps484" in text:
    print("SKIP " + CARD)
else:
    for old, new in [(C1_OLD, C1_NEW), (C2_OLD, C2_NEW)]:
        if text.count(old) != 1:
            print("ABORT count=" + str(text.count(old)) + " :: " + repr(old[:50]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + CARD)

print("RESULT:OK rhOps484")
