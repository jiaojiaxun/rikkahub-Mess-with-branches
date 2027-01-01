#!/usr/bin/env python3
"""rh524b: 补上 BackupVM 缺的那一行 import。

run#900 的错：`Unresolved reference 'OpsJournal'`，位置 BackupVM.kt 第 81 行——
rh524 在 BackupVM 里用 OpsJournal 却没加 import。补丁脚本式改动最容易漏的就是 import，
这次改成"插在 data.sync.merge 那组 import 之前"，幂等。

零反斜杠：换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()
VM = 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup/BackupVM.kt'
NEED = 'import me.rerere.rikkahub.data.ops.OpsJournal'
ANCHOR = 'import me.rerere.rikkahub.data.sync.merge.ConversationMergeDecision'


def main():
    full = os.path.join(ROOT, VM)
    t = io.open(full, encoding='utf-8').read()
    if NEED in t:
        print('SKIP rh524b (import already present)')
        return
    if ANCHOR not in t:
        print('::warning title=rh524b::anchor miss')
        return
    t = t.replace(ANCHOR, NEED + NL + ANCHOR, 1)
    io.open(full, 'w', encoding='utf-8').write(t)
    print('rh524b: OpsJournal import added')


main()
