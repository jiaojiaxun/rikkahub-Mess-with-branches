#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh539 fix imports: restore-time backfill must not collide with the 34->38 migrations.

用户可见行为
  用官方兼容包、官方 2.4.14 包或老 fork 包做一次"覆盖"恢复后，应用能正常启动（以前每次启动都崩）。
  没有做过恢复的用户不受影响：这几步迁移本来就没有冲突。

改了什么
  1. AppDatabase.kt 的 34->38 四步迁移改成"先查 PRAGMA table_info 再 ALTER"，
     导入校对器已经补过列时直接跳过，不再抛 duplicate column name。
  2. ImportedDatabaseReconciler.kt 回填 parent_chat_id 时用 NOT NULL DEFAULT ''，
     与实体（ConversationEntity.parentChatId 默认空串）和 34->35 迁移保持一致，
     否则迁移跑完后 Room 的 schema 校验会因为"可空"而拒绝。

铁律：本文件零反斜杠；双跑必须全 SKIP。
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh539'

DB = 'app/src/main/java/me/rerere/rikkahub/data/db/AppDatabase.kt'
REC = 'app/src/main/java/me/rerere/rikkahub/data/db/ImportedDatabaseReconciler.kt'

HELPER = (
    '// ' + MARK + ': 恢复导入的库可能已经被 ImportedDatabaseReconciler 补齐过列；' + NL
    + '// 迁移前先确认列不存在，避免 duplicate column name 让恢复后的应用起不来。' + NL
    + 'private fun SupportSQLiteDatabase.addColumnIfMissing(table: String, column: String, ddl: String) {' + NL
    + '    val present = query("PRAGMA table_info(`" + table + "`)").use { cursor ->' + NL
    + '        val nameIndex = cursor.getColumnIndex("name")' + NL
    + '        var found = false' + NL
    + '        if (nameIndex >= 0) {' + NL
    + '            while (!found && cursor.moveToNext()) {' + NL
    + '                found = cursor.getString(nameIndex) == column' + NL
    + '            }' + NL
    + '        }' + NL
    + '        found' + NL
    + '    }' + NL
    + '    if (!present) {' + NL
    + '        execSQL(ddl)' + NL
    + '    }' + NL
    + '}' + NL
)

HELPER_ANCHOR = '// rhParentChat (batch55): v35 adds parent_chat_id'

PARENT_DDL = "ALTER TABLE conversationentity ADD COLUMN parent_chat_id TEXT NOT NULL DEFAULT ''"
SHELL_DDL = "ALTER TABLE workspaces ADD COLUMN shell_status TEXT NOT NULL DEFAULT 'DISABLED'"
SHELL_MODE_DDL = 'ALTER TABLE workspaces ADD COLUMN shell_compatibility_mode INTEGER NOT NULL DEFAULT 0'
MEMORY_DDL = "ALTER TABLE memoryentity ADD COLUMN conversation_id TEXT NOT NULL DEFAULT ''"
CONFIG_DDL = "ALTER TABLE conversationentity ADD COLUMN config TEXT NOT NULL DEFAULT ''"
TYPE_DDL = "ALTER TABLE workspaces ADD COLUMN type TEXT NOT NULL DEFAULT 'LOCAL'"
SSH_DDL = 'ALTER TABLE workspaces ADD COLUMN ssh_config TEXT'


def guarded(table, column, ddl):
    return (
        '        db.addColumnIfMissing(' + NL
        + '            "' + table + '",' + NL
        + '            "' + column + '",' + NL
        + '            "' + ddl + '",' + NL
        + '        ) // ' + MARK + NL
    )


RULES = [
    ('34_35 parent_chat_id', '        db.execSQL("' + PARENT_DDL + '")', guarded('conversationentity', 'parent_chat_id', PARENT_DDL)),
    ('35_36 shell_status', '        db.execSQL("' + SHELL_DDL + '")', guarded('workspaces', 'shell_status', SHELL_DDL)),
    ('35_36 shell_mode', '        db.execSQL("' + SHELL_MODE_DDL + '")', guarded('workspaces', 'shell_compatibility_mode', SHELL_MODE_DDL)),
    ('36_37 memory.conversation_id', '        db.execSQL("' + MEMORY_DDL + '")', guarded('memoryentity', 'conversation_id', MEMORY_DDL)),
    ('36_37 conversation.config', '        db.execSQL("' + CONFIG_DDL + '")', guarded('conversationentity', 'config', CONFIG_DDL)),
    ('37_38 workspaces.type', '        db.execSQL("' + TYPE_DDL + '")', guarded('workspaces', 'type', TYPE_DDL)),
    ('37_38 workspaces.ssh_config', '        db.execSQL("' + SSH_DDL + '")', guarded('workspaces', 'ssh_config', SSH_DDL)),
]

REC_OLD = '                            db.execSQL("ALTER TABLE `ConversationEntity` ADD COLUMN `parent_chat_id` TEXT")'
REC_NEW = (
    '                            db.execSQL("ALTER TABLE `ConversationEntity` ADD COLUMN `parent_chat_id` TEXT NOT NULL DEFAULT '
    + chr(39) + chr(39) + '") // ' + MARK
)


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
    # CI 里是 `python3 scripts/patch_batchNNN_*.py` 无参跑、cwd 就是仓库根；
    # 本地验证时显式传树根。两种都必须能跑，否则补丁链静默跳过。
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    root = args[0] if args else os.getcwd()
    dry = '--dry' in sys.argv

    db_path = os.path.join(root, DB)
    rec_path = os.path.join(root, REC)
    for p in (db_path, rec_path):
        if not os.path.isfile(p):
            fail('missing file: ' + p)

    db_text = load(db_path)
    rec_text = load(rec_path)

    if MARK in db_text and MARK in rec_text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    if MARK not in db_text:
        if db_text.count(HELPER_ANCHOR) != 1:
            fail('db: helper anchor count=' + str(db_text.count(HELPER_ANCHOR)))
        i = db_text.find(HELPER_ANCHOR)
        db_text = db_text[:i] + HELPER + NL + db_text[i:]
        for name, old, new in RULES:
            db_text = replace_once(db_text, old, new, 'db:' + name)
        # 每组守卫后不要多出空行（贴着 migrate 的右花括号）
        db_text = db_text.replace(') // ' + MARK + NL + NL + '    }', ') // ' + MARK + NL + '    }')

    if MARK not in rec_text:
        rec_text = replace_once(rec_text, REC_OLD, REC_NEW, 'rec:parent_chat_id-backfill')

    for tag, base, cur in (('db', load(db_path), db_text), ('rec', load(rec_path), rec_text)):
        for ch in [('(', ')'), ('{', '}')]:
            d0 = base.count(ch[0]) - base.count(ch[1])
            d1 = cur.count(ch[0]) - cur.count(ch[1])
            if d0 != d1:
                fail('bracket drift ' + tag + ch[0] + ': base=' + str(d0) + ' new=' + str(d1))

    for tag, cur in (('db', db_text), ('rec', rec_text)):
        if BS in cur:
            fail('backslash leaked into ' + tag)

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(db_path, db_text)
    save(rec_path, rec_text)
    print('APPLIED ' + MARK + ' -> AppDatabase.kt + ImportedDatabaseReconciler.kt')


if __name__ == '__main__':
    main()
