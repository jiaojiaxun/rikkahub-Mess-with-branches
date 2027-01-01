#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh518d: 修 rh518b 留下的两处编译错误（构建 run874/run876 的真实死因）。

证据（run876 的 job 注解，不是猜的）：
  MergeDecisionApplier.kt#L271-278  error: No value passed for parameter 'whereArgs'
      —— SupportSQLiteDatabase 没有 update(table, values, whereClause, whereArgs) 这个四参重载；
         四参版是 android.database.sqlite.SQLiteDatabase 的，SupportSQLiteDatabase 只有
         三参（无 where）与五参（table, conflictAlgorithm, values, where, args）。
  BackupMergeScanner.kt#L69-70     error: NON_LOCAL_SUSPENSION_POINT
      "Suspension functions can only be called within coroutine body"
      —— List.asSequence() 之后是 Sequence，Sequence.mapNotNull / firstOrNull 都不是 inline，
         在它们的 lambda 里调 suspend 的 snapshotOf 直接编译失败；Iterable 的那两个是 inline，可以调。

修法：
  1. 去掉 .asSequence()，直接在 List 上用 inline 的 mapNotNull / firstOrNull；
  2. 合并版本那两列用带绑定参数的 UPDATE（execSQL）改写，不引入任何整行 REPLACE。

改完的产物与 rh518b 的意图完全一致，只是能编译过。重跑 SKIP。
零反斜杠：换行一律 chr(10)。
"""

import io
import os
import sys

NL = chr(10)

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/data/sync/merge')
SCANNER = os.path.join(MERGE, 'BackupMergeScanner.kt')
APPLIER = os.path.join(MERGE, 'MergeDecisionApplier.kt')
BATCHES = os.path.join(TREE, 'scripts/README-batches.md')

TAG = 'rh518d'


def fail(msg):
    print('::error title=' + TAG + '::' + msg)
    sys.exit(0)


def read(path):
    if not os.path.isfile(path):
        fail('file missing: ' + path)
    return io.open(path, encoding='utf-8').read()


def write(path, text):
    io.open(path, 'w', encoding='utf-8', newline=chr(10)).write(text)


def replace_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fail(tag + ' anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


def patch_scanner(text):
    # Sequence 的 lambda 不是 suspend 上下文；Iterable 的 inline 扩展才是
    old = ('                    localIdByBaseTitle[stripForkSuffix(backupConv.title)]' + NL +
           '                        ?.asSequence()' + NL +
           '                        ?.mapNotNull { candidateId ->')
    new = ('                    localIdByBaseTitle[stripForkSuffix(backupConv.title)]' + NL +
           '                        // rh518d: 不能走 asSequence——Sequence 的 mapNotNull/firstOrNull 不是 inline，' + NL +
           '                        // 在 lambda 里调 suspend 的 snapshotOf 会报 NON_LOCAL_SUSPENSION_POINT。' + NL +
           '                        ?.mapNotNull { candidateId ->')
    return replace_once(text, old, new, 'd.scanner.seq')


def patch_applier(text):
    old = ('            target.update(' + NL +
           '                "ConversationEntity",' + NL +
           '                ContentValues().apply {' + NL +
           '                    put("nodes", entity.nodes)' + NL +
           '                    put("update_at", maxOf(localUpdateAt, entity.updateAt))' + NL +
           '                },' + NL +
           '                "id = ?",' + NL +
           '                arrayOf(entity.id),' + NL +
           '            )' + NL)
    new = ('            // rh518d: SupportSQLiteDatabase 没有 update(table, values, where, args) 四参重载' + NL +
           '            // （那是 SQLiteDatabase 的），用带绑定参数的 UPDATE 只改这两列，' + NL +
           '            // 标题/置顶/文件夹/提示词/config/父对话保持本地值。' + NL +
           '            target.execSQL(' + NL +
           '                "UPDATE ConversationEntity SET nodes = ?, update_at = ? WHERE id = ?",' + NL +
           '                arrayOf(entity.nodes, maxOf(localUpdateAt, entity.updateAt), entity.id),' + NL +
           '            )' + NL)
    return replace_once(text, old, new, 'd.applier.update')


def patch_batches(text):
    if 'patch_batch518d_merge_compile_fix.py' in text:
        return text
    anchor = '`patch_batch518c_merge_ui.py`'
    i = text.find(anchor)
    if i < 0:
        return text
    eol = text.find(NL, i)
    if eol < 0:
        eol = len(text)
    line = (NL + '| 518d | `patch_batch518d_merge_compile_fix.py` | ' +
            'rh518d: 修 rh518b 的两处编译错误（Sequence 里调 suspend / 四参 update 不存在）。 |')
    return text[:eol] + line + text[eol:]


def main():
    scanner = read(SCANNER)
    applier = read(APPLIER)
    batches = read(BATCHES)

    if 'UPDATE ConversationEntity SET nodes = ?, update_at = ? WHERE id = ?' in applier and \
            '?.asSequence()' not in scanner:
        print('SKIP rh518d (already applied)')
        sys.exit(0)

    scanner = patch_scanner(scanner)
    applier = patch_applier(applier)
    batches = patch_batches(batches)

    write(SCANNER, scanner)
    write(APPLIER, applier)
    write(BATCHES, batches)

    print('RESULT:OK rh518d applied')
    print('  scanner  -> Iterable.mapNotNull / firstOrNull (inline, suspend-safe)')
    print('  applier  -> execSQL UPDATE of nodes + update_at only')
    print('  batches  -> 518d index line')


if __name__ == '__main__':
    main()
