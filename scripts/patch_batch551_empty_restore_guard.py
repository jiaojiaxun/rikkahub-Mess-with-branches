#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh551 空备份不许报成功：恢复结束时必须有"真的落进 App"的内容。

用户可见行为
  选错文件（相册 ZIP、别人的聊天记录包、被裁剪过的包）不再弹"恢复完成"并强制重启；
  界面直接报"这个备份里没有可恢复的内容（数据库 / 设置 / 高级服务 / 文件 都为 0），请确认选对了文件"。
  正常备份恢复时的成功提示不变，只是后面多一句"已恢复：数据库、设置、文件 12 个"。

改了什么
  1. copyStagedFilesToApp() 返回实际写进 App 目录的文件数（以前返回 Unit，谁也不知道写了几个）；
  2. restore() 里分别记下 数据库 / 设置 / 高级服务 / 文件 四类是否真的应用了；
  3. 四类都为 0 时 require 失败，异常沿原有的 onFailure -> showError 路径显示给用户（本地导出、WebDAV、S3 三个入口都已接好）。

铁律：本文件零反斜杠；双跑必须全 SKIP。
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh551'

F = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'

COUNT_DECL = '        var restoredFiles = 0 // ' + MARK + ': 只有真写进 App 目录才算"恢复到了文件"' + NL
COUNT_INC = '                restoredFiles += 1 // ' + MARK + NL
COUNT_RET = '        return restoredFiles // ' + MARK + NL

EDITS = [
    (
        'files-fn-signature',
        '    ) {' + NL + '        val roots = listOf(' + NL + '            FileFolders.UPLOAD,',
        '    ): Int {' + NL + '        val roots = listOf(' + NL + '            FileFolders.UPLOAD,',
    ),
    (
        'files-counter-decl',
        '        val totalBytes = files.sumOf { it.second.length().coerceAtLeast(0L) }.coerceAtLeast(1L)' + NL,
        '        val totalBytes = files.sumOf { it.second.length().coerceAtLeast(0L) }.coerceAtLeast(1L)' + NL + COUNT_DECL,
    ),
    (
        'files-counter-inc',
        '                moveReplacing(tmp, target)' + NL + '        }' + NL
        + '        onProgress(BackupProgress("恢复文件", totalBytes, totalBytes, "文件恢复完成"))',
        '                moveReplacing(tmp, target)' + NL + COUNT_INC + '        }' + NL
        + '        onProgress(BackupProgress("恢复文件", totalBytes, totalBytes, "文件恢复完成"))' + NL + COUNT_RET,
    ),
    (
        'db-applied',
        '            if (config.items.contains(me.rerere.rikkahub.data.datastore.WebDavConfig.BackupItem.DATABASE) && stagedDb.isFile) {' + NL
        + '                ImportedDatabaseReconciler.reconcileDatabaseFile(stagedDb)',
        '            // ' + MARK + ': 先记下这次到底有没有库要恢复，零命中时不能报成功' + NL
        + '            val appliedDatabase = config.items.contains(me.rerere.rikkahub.data.datastore.WebDavConfig.BackupItem.DATABASE) && stagedDb.isFile' + NL
        + '            if (appliedDatabase) {' + NL
        + '                ImportedDatabaseReconciler.reconcileDatabaseFile(stagedDb)',
    ),
    (
        'settings-applied',
        '            importedSettings?.let { incoming ->',
        '            val appliedSettings = importedSettings != null // ' + MARK + NL
        + '            importedSettings?.let { incoming ->',
    ),
    (
        'prefs-count',
        '            servicePrefs?.let { raw ->' + NL + '                report("恢复高级服务", "工具授权、定时任务、浏览器开关")' + NL
        + '                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)',
        '            var appliedServicePrefs = 0 // ' + MARK + NL
        + '            servicePrefs?.let { raw ->' + NL + '                report("恢复高级服务", "工具授权、定时任务、浏览器开关")' + NL
        + '                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)' + NL
        + '                appliedServicePrefs = applied',
    ),
    (
        'empty-guard',
        '            if (config.items.contains(me.rerere.rikkahub.data.datastore.WebDavConfig.BackupItem.FILES)) {' + NL
        + '                copyStagedFilesToApp(staging, onProgress)' + NL
        + '            }' + NL
        + '            report("恢复完成", "数据库、设置和文件已处理", totalBytes)',
        '            val appliedFiles = if (config.items.contains(me.rerere.rikkahub.data.datastore.WebDavConfig.BackupItem.FILES)) {' + NL
        + '                copyStagedFilesToApp(staging, onProgress)' + NL
        + '            } else {' + NL
        + '                0' + NL
        + '            }' + NL
        + '            // ' + MARK + ': 相册 ZIP / 不对的包以前照样弹"恢复完成"并强制重启，这里要求至少一类真的落进 App' + NL
        + '            val appliedParts = buildList {' + NL
        + '                if (appliedDatabase) add("数据库")' + NL
        + '                if (appliedSettings) add("设置")' + NL
        + '                if (appliedServicePrefs > 0) add("高级服务 " + appliedServicePrefs + " 项")' + NL
        + '                if (appliedFiles > 0) add("文件 " + appliedFiles + " 个")' + NL
        + '            }' + NL
        + '            require(appliedParts.isNotEmpty()) {' + NL
        + '                "这个备份里没有可恢复的内容（数据库 / 设置 / 高级服务 / 文件 都为 0），请确认选对了文件"' + NL
        + '            }' + NL
        + '            report("恢复完成", "数据库、设置和文件已处理：" + appliedParts.joinToString("、"), totalBytes)',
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
    # CI 无参调用（cwd = 仓库根）；本地验证才传树根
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
