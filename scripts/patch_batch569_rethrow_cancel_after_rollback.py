#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh569 恢复被取消时，回滚照做、但别把取消包成「恢复失败」。

问题：`restoreFromBackupFile` 的 `catch (error: Throwable)` 把**所有**异常都包成
`IllegalStateException("恢复失败，已回滚到恢复前的数据")`。用户中途按取消 / 退出页面
导致协程被取消时，CancellationException 也会被这么包一层：
  - UI 上变成一条红色「恢复失败」，可其实什么都没坏；
  - 结构化并发被破坏：上层再也看不到取消信号。

这一批只做一件事：取消路径先回滚，然后把 CancellationException 原样抛回去；
其余失败仍是原来那条「已回滚」的文案。

用法：python3 patch_batch569_rethrow_cancel_after_rollback.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh569'

RESTORER = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'

IMPORT_ANCHOR = 'import kotlinx.coroutines.Dispatchers'
IMPORT_NEW = 'import kotlinx.coroutines.CancellationException // ' + MARK + NL + IMPORT_ANCHOR

CATCH_OLD = NL.join([
    '        } catch (error: Throwable) { // rh549',
    '            val snapshot = preRestoreDbBackup',
    '            if (snapshot != null && rollbackDatabaseToSnapshot(snapshot)) {',
    '                throw IllegalStateException(',
    '                    "恢复失败，已回滚到恢复前的数据，请重启应用：" + (error.message ?: "未知错误"),',
    '                    error,',
    '                )',
    '            }',
    '            throw error',
])

CATCH_NEW = NL.join([
    '        } catch (error: Throwable) { // rh549',
    '            val snapshot = preRestoreDbBackup',
    '            val rolledBack = snapshot != null && rollbackDatabaseToSnapshot(snapshot)',
    '            // ' + MARK + ': 用户取消（协程被取消）不是「恢复失败」—— 回滚照做，但取消要原样抛回去，',
    '            //   否则它会被包成一条红色错误，上层也再也收不到取消信号。',
    '            if (error is CancellationException) {',
    '                if (rolledBack) Log.i(TAG, "恢复被取消，已回滚到恢复前的数据")',
    '                throw error',
    '            }',
    '            if (rolledBack) {',
    '                throw IllegalStateException(',
    '                    "恢复失败，已回滚到恢复前的数据，请重启应用：" + (error.message ?: "未知错误"),',
    '                    error,',
    '                )',
    '            }',
    '            throw error',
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

    text = replace_once(text, IMPORT_ANCHOR, IMPORT_NEW, 'import')
    text = replace_once(text, CATCH_OLD, CATCH_NEW, 'restore-catch')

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
