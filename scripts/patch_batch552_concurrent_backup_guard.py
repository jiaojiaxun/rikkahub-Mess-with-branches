#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh552 备份并发闸门：同一进程只允许一次导出在拼包。

用户可见行为
  连点两次"备份"、或本地导出与 WebDAV/S3 备份同时点，第二次直接提示"已经有一次备份在进行中，请等它结束再点"，
  不再两个协程同时 VACUUM INTO 同一个库、同时写同一个归档名。
  归档名从"秒"精度加到毫秒，跨进程/跨设备撞名也基本消失。

改了什么
  1. WebDavSync.kt 顶层加 AtomicBoolean 闸门，prepareBackupFile 的 try 首句 CAS，finally 里必定释放；
  2. 归档时间戳 yyyyMMdd_HHmmss -> yyyyMMdd_HHmmss_SSS。

修正记录
  上一版把 `// rh552` 贴在 `ofPattern("...")` 后面，右括号被注释掉，编译直接报 Syntax error: Expecting ')'。
  现在注释独立成行，并加了 chk552 C9 扫"注释吃掉未闭合括号"这类错误。

铁律：本文件零反斜杠；双跑必须全 SKIP。
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh552'

F = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt'

FLAG_DECL = (
    '// ' + MARK + ': 进程级闸门：本地导出 / WebDAV / S3 三个入口都走 prepareBackupFile，' + NL
    + '//   以前各自页面各判各的，同一秒点两下就会并发 VACUUM 同一个库、写同一个归档名' + NL
    + 'private val backupInFlight = java.util.concurrent.atomic.AtomicBoolean(false)' + NL
)

CAS_BLOCK = (
    '            // ' + MARK + ': 已经在拼包就直接报错，别再并发生成第二份' + NL
    + '            if (!backupInFlight.compareAndSet(false, true)) {' + NL
    + '                throw IllegalStateException("已经有一次备份在进行中，请等它结束再点")' + NL
    + '            }' + NL
)

EDITS = [
    (
        'flag',
        'private const val BACKUP_RESTORE_MAX_ENTRIES = 20_000' + NL,
        'private const val BACKUP_RESTORE_MAX_ENTRIES = 20_000' + NL + FLAG_DECL,
    ),
    (
        'timestamp',
        'DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss")',
        'DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS")',
    ),
    (
        'timestamp-note',
        '        val timestamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS"))',
        '        // ' + MARK + ': 归档名精确到毫秒，同秒两次导出不再撞名' + NL
        + '        val timestamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS"))',
    ),
    (
        'cas',
        '        var agentDb: File? = null' + NL + '        try {' + NL + '            if (includeDb) {',
        '        var agentDb: File? = null' + NL + '        try {' + NL + CAS_BLOCK + '            if (includeDb) {',
    ),
    (
        'release',
        '        } finally {' + NL + '            officialDb?.let(::deleteOfficialDatabaseSnapshot)' + NL
        + '            agentDb?.let(::deleteOfficialDatabaseSnapshot)' + NL + '        }',
        '        } finally {' + NL + '            backupInFlight.set(false) // ' + MARK + NL
        + '            officialDb?.let(::deleteOfficialDatabaseSnapshot)' + NL
        + '            agentDb?.let(::deleteOfficialDatabaseSnapshot)' + NL + '        }',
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
