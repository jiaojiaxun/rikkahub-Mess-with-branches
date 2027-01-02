#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh568 恢复成功后清掉 `rikka_hub.pre-restore*` 快照。

问题：rh549 给覆盖恢复加了"恢复前快照"，失败能回滚，这很好；但**成功之后没人清**。
每次覆盖恢复都会在 app 目录里留下 rikka_hub.pre-restore / -wal / -shm 三份旧库，
几十 MB，越攒越多，而且用户从文件管理器看到会以为"这是备份"，删错就麻烦。

这一批只做一件事：成功路径末尾清掉快照；失败路径一个字都不动（快照要留给回滚）。

用法：python3 patch_batch568_discard_snapshot_after_success.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh568'

RESTORER = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'

# 成功收尾：报告「恢复完成」这一句之后
DONE_OLD = '            report("恢复完成", "数据库、设置和文件已处理：" + appliedParts.joinToString("、"), totalBytes)'
DONE_NEW = NL.join([
    DONE_OLD,
    '            // ' + MARK + ': 恢复真成功了，恢复前的库快照就没用了；留着等于每次恢复都往 app 目录塞三份旧库',
    '            discardPreRestoreSnapshot()',
])

# 回滚函数之前插入清理函数
HELPER_ANCHOR = '    // rh549: 把覆盖前的库原子放回去；失败只记日志，不掩盖原始异常'
HELPER_NEW = NL.join([
    '    // ' + MARK + ': 只有确认成功才清快照；失败路径的快照必须留着给用户回滚',
    '    private fun discardPreRestoreSnapshot() {',
    '        val db = context.getDatabasePath("rikka_hub")',
    '        var removed = 0',
    '        listOf("rikka_hub.pre-restore", "rikka_hub.pre-restore-wal", "rikka_hub.pre-restore-shm").forEach { name ->',
    '            val file = File(db.parentFile, name)',
    '            if (file.isFile) {',
    '                if (file.delete()) removed += 1 else Log.w(TAG, "恢复成功后清理快照失败：" + name)',
    '            }',
    '        }',
    '        if (removed > 0) Log.i(TAG, "恢复成功，已清理恢复前的数据库快照 " + removed + " 个")',
    '    }',
    '',
    HELPER_ANCHOR,
])


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def replace_once(text, old, new, where):
    n = text.count(old)
    if n != 1:
        fail(where + ': anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    path = os.path.join(root, RESTORER)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    base = text
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    text = replace_once(text, DONE_OLD, DONE_NEW, 'done-report')
    text = replace_once(text, HELPER_ANCHOR, HELPER_NEW, 'helper')

    for open_ch, close_ch in (('(', ')'), ('{', '}')):
        d0 = base.count(open_ch) - base.count(close_ch)
        d1 = text.count(open_ch) - text.count(close_ch)
        if d0 != d1:
            fail('bracket drift ' + open_ch + close_ch + ' base=' + str(d0) + ' new=' + str(d1))
    if text.count(BS) != base.count(BS):
        fail('backslash delta')

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(path, text)
    print('APPLIED ' + MARK + ' -> BackupArchiveRestorer.kt')


if __name__ == '__main__':
    main()
