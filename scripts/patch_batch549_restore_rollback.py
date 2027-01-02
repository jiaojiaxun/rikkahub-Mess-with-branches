#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh549 恢复安全网：覆盖换库前留快照，换库后任何一步失败自动退回。

用户可见行为
  覆盖恢复失败时（磁盘满、设置写不进去、文件复制中断），原来的数据还在，重新打开应用还是恢复前那个样子；
  失败提示写明"已回滚到恢复前的数据，请重启应用"。成功恢复行为不变，只是磁盘上多一份 rikka_hub.pre-restore。

改了什么
  1. replaceDatabaseAtomically() 在 atomicReplace 之前把现有 rikka_hub(+wal/shm) 复制成快照，并返回快照路径；
  2. restore() 把换库之后的步骤（修工作区目录 / 设置 / 高级服务 / 文件）整体包了 catch：
     失败就把快照原子替换回去，再把原异常抛出去（CancellationException 同样会抛，不会吞）；
  3. 快照复制失败只记日志，不让"备份不成功"变成"恢复失败"。

铁律：本文件零反斜杠；双跑必须全 SKIP。
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh549'

F = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'

SNAP_BLOCK = (
    '        // ' + MARK + ': 先给现有库拍快照，再换库（顺序不能反）' + NL
    + '        val snapshot = File(db.parentFile, "rikka_hub.pre-restore")' + NL
    + '        var snapshotReady = false' + NL
    + '        if (db.isFile) {' + NL
    + '            runCatching {' + NL
    + '                db.copyTo(snapshot, overwrite = true)' + NL
    + '                val liveWal = File(db.parentFile, "rikka_hub-wal")' + NL
    + '                val liveShm = File(db.parentFile, "rikka_hub-shm")' + NL
    + '                if (liveWal.isFile) {' + NL
    + '                    liveWal.copyTo(File(db.parentFile, "rikka_hub.pre-restore-wal"), overwrite = true)' + NL
    + '                }' + NL
    + '                if (liveShm.isFile) {' + NL
    + '                    liveShm.copyTo(File(db.parentFile, "rikka_hub.pre-restore-shm"), overwrite = true)' + NL
    + '                }' + NL
    + '            }.onSuccess {' + NL
    + '                snapshotReady = true' + NL
    + '            }.onFailure {' + NL
    + '                snapshot.delete()' + NL
    + '                Log.w(TAG, "覆盖前备份原数据库失败，本次失败无法回滚", it)' + NL
    + '            }' + NL
    + '        }' + NL
)

ROLLBACK_FUN = (
    '    // ' + MARK + ': 把覆盖前的库原子放回去；失败只记日志，不掩盖原始异常' + NL
    + '    private fun rollbackDatabaseToSnapshot(snapshot: File): Boolean {' + NL
    + '        val db = context.getDatabasePath("rikka_hub")' + NL
    + '        return runCatching {' + NL
    + '            runCatching { appDatabase.close() }' + NL
    + '            File(db.parentFile, "rikka_hub-wal").delete()' + NL
    + '            File(db.parentFile, "rikka_hub-shm").delete()' + NL
    + '            atomicReplace(snapshot, db)' + NL
    + '            val snapWal = File(db.parentFile, "rikka_hub.pre-restore-wal")' + NL
    + '            val snapShm = File(db.parentFile, "rikka_hub.pre-restore-shm")' + NL
    + '            if (snapWal.isFile) atomicReplace(snapWal, File(db.parentFile, "rikka_hub-wal"))' + NL
    + '            if (snapShm.isFile) atomicReplace(snapShm, File(db.parentFile, "rikka_hub-shm"))' + NL
    + '            ImportedDatabaseReconciler.reconcile(context)' + NL
    + '            true' + NL
    + '        }.getOrElse {' + NL
    + '            Log.e(TAG, "回滚到恢复前的数据库失败", it)' + NL
    + '            false' + NL
    + '        }' + NL
    + '    }' + NL + NL
)

EDITS = [
    (
        'staged-vars',
        '        // rh-batch4:agent-full' + NL + '        val stagedAgentDb = File(staging, "agent_rikka_hub.db")',
        '        // rh-batch4:agent-full' + NL + '        val stagedAgentDb = File(staging, "agent_rikka_hub.db")' + NL
        + '        // ' + MARK + ': 覆盖换库后失败要能退回去，所以先记下快照路径' + NL
        + '        var preRestoreDbBackup: File? = null',
    ),
    (
        'signature',
        '    private fun replaceDatabaseAtomically(stagedDb: File, stagedWal: File, stagedShm: File) {',
        '    private fun replaceDatabaseAtomically(stagedDb: File, stagedWal: File, stagedShm: File): File? {',
    ),
    (
        'snapshot-before-swap',
        '        val db = context.getDatabasePath("rikka_hub")' + NL + '        db.parentFile?.mkdirs()' + NL
        + '        atomicReplace(stagedDb, db)',
        '        val db = context.getDatabasePath("rikka_hub")' + NL + '        db.parentFile?.mkdirs()' + NL
        + SNAP_BLOCK + '        atomicReplace(stagedDb, db)',
    ),
    (
        'return-snapshot',
        '        if (stagedShm.isFile) atomicReplace(stagedShm, shm) else shm.delete()' + NL
        + '        ImportedDatabaseReconciler.reconcile(context)' + NL + '    }',
        '        if (stagedShm.isFile) atomicReplace(stagedShm, shm) else shm.delete()' + NL
        + '        ImportedDatabaseReconciler.reconcile(context)' + NL
        + '        return if (snapshotReady) snapshot else null // ' + MARK + NL + '    }',
    ),
    (
        'call-site',
        '                    replaceDatabaseAtomically(stagedDb, stagedWal, stagedShm)' + NL
        + '                    repairWorkspaceDirectoriesFromDatabase()',
        '                    preRestoreDbBackup = replaceDatabaseAtomically(stagedDb, stagedWal, stagedShm)' + NL
        + '                    repairWorkspaceDirectoriesFromDatabase()',
    ),
    (
        'catch-rollback',
        '        } finally {' + NL + '            staging.deleteRecursively()' + NL + '        }',
        '        } catch (error: Throwable) { // ' + MARK + NL
        + '            val snapshot = preRestoreDbBackup' + NL
        + '            if (snapshot != null && rollbackDatabaseToSnapshot(snapshot)) {' + NL
        + '                throw IllegalStateException(' + NL
        + '                    "恢复失败，已回滚到恢复前的数据，请重启应用：" + (error.message ?: "未知错误"),' + NL
        + '                    error,' + NL
        + '                )' + NL
        + '            }' + NL
        + '            throw error' + NL
        + '        } finally {' + NL + '            staging.deleteRecursively()' + NL + '        }',
    ),
    (
        'rollback-fun',
        '    private fun repairWorkspaceDirectoriesFromDatabase() {',
        ROLLBACK_FUN + '    private fun repairWorkspaceDirectoriesFromDatabase() {',
    ),
]


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def main():
    # CI 是无参调用（cwd = 仓库根），本地验证才传树根；缺参绝不能再变成"静默跳过"
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    root = args[0] if args else os.getcwd()
    dry = '--dry' in sys.argv

    path = os.path.join(root, F)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    for name, old, new in EDITS:
        n = text.count(old)
        if n != 1:
            fail(name + ': anchor count=' + str(n) + ' (expected 1)')
        text = text.replace(old, new, 1)

    base = load(path)
    for ch in [('(', ')'), ('{', '}')]:
        d0 = base.count(ch[0]) - base.count(ch[1])
        d1 = text.count(ch[0]) - text.count(ch[1])
        if d0 != d1:
            fail('bracket drift ' + ch[0] + ': base=' + str(d0) + ' new=' + str(d1))
    for name, _old, new_text in EDITS:
        if BS in new_text:
            fail(name + ': backslash leaked into injected block')
        if '!!' in new_text:
            fail(name + ': null assertion in injected block')

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(path, text)
    print('APPLIED ' + MARK + ' -> BackupArchiveRestorer.kt')


if __name__ == '__main__':
    main()
