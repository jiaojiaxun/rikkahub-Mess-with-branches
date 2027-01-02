#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh550 导出上限预检：不再产出"自己恢复不了"的备份包。

用户可见行为
  数据超过恢复端上限时，导出会当场拦住并说明原因（条目数 / 单条目 / 总大小各报一行），
  而不是默默生成一个恢复时被拒的 zip；正常大小的数据导出行为完全不变。

为什么要拦
  BackupArchiveRestorer 一侧硬卡 512MB/条目、2GB 总量、20000 条目，导出端却完全不看这三条，
  结果是用户能点"导出成功"，恢复时 100% 失败。这里把三个数抄成导出端常量并在写 zip 之前核对，
  三个问题一次报全，不逐个挤牙膏。

铁律：本文件零反斜杠；双跑必须全 SKIP。
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh550'

F = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt'

CONSTS = (
    '// ' + MARK + ': 这三个数必须和 BackupArchiveRestorer 的 MAX_ENTRY_BYTES / MAX_TOTAL_UNCOMPRESSED_BYTES / MAX_ENTRY_COUNT 一致，' + NL
    + '//   导出端用同一把尺子先量一遍，才不会产出恢复端必然拒绝的包' + NL
    + 'private const val BACKUP_RESTORE_MAX_ENTRY_BYTES = 512L * 1024L * 1024L' + NL
    + 'private const val BACKUP_RESTORE_MAX_TOTAL_BYTES = 2L * 1024L * 1024L * 1024L' + NL
    + 'private const val BACKUP_RESTORE_MAX_ENTRIES = 20_000' + NL
)

PRECHECK = (
    '            // ' + MARK + ': 写 zip 之前先按恢复端的尺子量一遍，超了当场拦下' + NL
    + '            val restoreLimitEntryCount = dbEntries.size + fileEntries.size + 1 +' + NL
    + '                (if (agentSettings != null) 1 else 0) + (if (agentServicePrefs != null) 1 else 0)' + NL
    + '            val restoreLimitBiggestEntry = (dbEntries + fileEntries).maxOfOrNull { it.first.length() } ?: 0L' + NL
    + '            val restoreLimitProblems = buildList {' + NL
    + '                if (restoreLimitEntryCount > BACKUP_RESTORE_MAX_ENTRIES) {' + NL
    + '                    add("条目数 $restoreLimitEntryCount 个，超过恢复端上限 $BACKUP_RESTORE_MAX_ENTRIES 个")' + NL
    + '                }' + NL
    + '                if (restoreLimitBiggestEntry > BACKUP_RESTORE_MAX_ENTRY_BYTES) {' + NL
    + '                    add("单个条目 " + restoreLimitBiggestEntry.fileSizeToString() + "，超过恢复端单条上限 " + BACKUP_RESTORE_MAX_ENTRY_BYTES.fileSizeToString())' + NL
    + '                }' + NL
    + '                if (totalBytes > BACKUP_RESTORE_MAX_TOTAL_BYTES) {' + NL
    + '                    add("总大小 " + totalBytes.fileSizeToString() + "，超过恢复端上限 " + BACKUP_RESTORE_MAX_TOTAL_BYTES.fileSizeToString())' + NL
    + '                }' + NL
    + '            }' + NL
    + '            if (restoreLimitProblems.isNotEmpty()) {' + NL
    + '                throw IllegalStateException(' + NL
    + '                    "本次备份超出可恢复上限，生成的包恢复时会被直接拒绝：" + restoreLimitProblems.joinToString("；") +' + NL
    + '                        "。请改用精简格式，或在备份项里先去掉文件后重试。",' + NL
    + '                )' + NL
    + '            }' + NL
)

EDITS = [
    (
        'limit-consts',
        'private const val LITE_MAX_FILE_SIZE = 3L * 1024 * 1024 // rhLiteThreshold' + NL,
        'private const val LITE_MAX_FILE_SIZE = 3L * 1024 * 1024 // rhLiteThreshold' + NL + CONSTS,
    ),
    (
        'precheck-before-zip',
        '                dbEntries.sumOf { it.first.length() } + fileEntries.sumOf { it.first.length() }' + NL + NL
        + '            var completedBytes = 0L',
        '                dbEntries.sumOf { it.first.length() } + fileEntries.sumOf { it.first.length() }' + NL + NL
        + PRECHECK + NL + '            var completedBytes = 0L',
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
    print('APPLIED ' + MARK + ' -> WebDavSync.kt')


if __name__ == '__main__':
    main()
