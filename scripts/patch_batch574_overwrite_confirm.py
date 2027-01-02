#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh574 覆盖式恢复前二次确认（WebDAV / S3 / 本地导入三个入口）。

现场：三个 Tab 的「选择恢复方式」弹窗里，`覆盖` 那个按钮点下去就直接整库替换。
这一步不可逆：恢复成功后旧数据只剩一份 `rikka_hub.pre-restore` 快照（rh549/568 管着），
用户手滑一次就是"我全部对话没了"。合并那条路本来就有差异确认页，覆盖这条路什么都没有。

这一批只做一件事：覆盖前先问一句。
   - 新增 `RestoreOverwriteConfirmDialog`（同包，`internal`，三个 Tab 直接调用，不必加导入）；
   - 三个 Tab 的覆盖按钮不再直接干活，先把待恢复项挪到 `pendingOverwrite*` 状态；
   - 确认弹窗里"覆盖恢复"才执行原来的逻辑，"取消"清空状态（导入 Tab 还要清临时文件与候选记录）。

不动的部分：合并（MERGE）路径原样保留；失败/回滚/取消语义一字不改。

用法：python3 patch_batch574_overwrite_confirm.py <tree_root> [--dry]（CI 无参用 cwd）
"""

import io
import os
import re
import sys

MARK = 'rh574'
NL = chr(10)
BS = chr(92)
TABS = 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup/tabs'
DIALOG_FILE = TABS + '/RestoreOverwriteConfirmDialog.kt'

DIALOG_SRC = NL.join([
    'package me.rerere.rikkahub.ui.pages.backup.tabs',
    '',
    'import androidx.compose.material3.AlertDialog',
    'import androidx.compose.material3.Text',
    'import androidx.compose.material3.TextButton',
    'import androidx.compose.runtime.Composable',
    '',
    '// ' + MARK + ': 覆盖式恢复是整库替换，点一下不该直接动手',
    '@Composable',
    'internal fun RestoreOverwriteConfirmDialog(',
    '    fileName: String,',
    '    onConfirm: () -> Unit,',
    '    onDismiss: () -> Unit,',
    ') {',
    '    AlertDialog(',
    '        onDismissRequest = onDismiss,',
    '        title = { Text("确认覆盖恢复") },',
    '        text = {',
    '            Text(',
    '                "将用「" + fileName + "」替换当前全部对话、设置与文件。" +',
    '                    "恢复前的数据库会自动留一份快照，失败能回滚；恢复成功之后就无法撤销了。"',
    '            )',
    '        },',
    '        confirmButton = { TextButton(onClick = onConfirm) { Text("覆盖恢复") } },',
    '        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } },',
    '    )',
    '}',
    '',
])

TRIPLE = ['WebDavTab.kt', 'S3Tab.kt', 'ImportExportTab.kt']


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def block_end(lines, start):
    depth = 0
    for i in range(start, len(lines)):
        depth += lines[i].count('{') - lines[i].count('}')
        if i > start and depth <= 0:
            return i
    return -1


def find_line(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    return -1


def patch_tab(root, name, from_var, to_var, item_expr, dismiss_before, dismiss_after):
    path = os.path.join(root, TABS, name)
    if not os.path.isfile(path):
        fail('missing tab: ' + name)
    text = load(path)
    if MARK in text:
        print('SKIP ' + MARK + ' ' + name)
        return
    lines = text.split(NL)

    # 1) 状态：在 showRestoreMode 声明后面加一个"待确认"变量
    i_mode = find_line(lines, 'var showRestoreMode by remember')
    if i_mode < 0:
        fail(name + ': 找不到 showRestoreMode 声明')
    i_item = find_line(lines, 'var pendingRestoreItem by remember')
    if i_item < 0:
        i_item = find_line(lines, 'var pendingRestoreFile by remember')
    if i_item < 0:
        fail(name + ': 找不到待恢复项声明')
    m = re.search(r'mutableStateOf<([^>]+)>', lines[i_item])
    if not m:
        fail(name + ': 解析不出待恢复项的类型')
    item_type = m.group(1).rstrip('?')
    indent = lines[i_mode][:len(lines[i_mode]) - len(lines[i_mode].lstrip())]
    decl = indent + 'var ' + to_var + ' by remember { mutableStateOf<' + item_type + '?>(null) } // ' + MARK + ': 等确认的覆盖恢复'
    insert_at = max(i_mode, i_item) + 1
    lines.insert(insert_at, decl)

    # 2) 覆盖按钮：不再直接干活，只把待恢复项挪进"待确认"
    i_label = find_line(lines, '}) { Text(BackupRestoreMode.OVERWRITE.displayName()) }')
    if i_label < 0:
        fail(name + ': 找不到覆盖按钮')
    i_start = -1
    for i in range(i_label, -1, -1):
        if lines[i].strip() == 'Button(onClick = {':
            i_start = i
            break
    if i_start < 0:
        fail(name + ': 找不到覆盖按钮的 onClick 起点')
    body_indent = lines[i_start][:len(lines[i_start]) - len(lines[i_start].lstrip())]
    inner = body_indent + '    '
    body = lines[i_start + 1:i_label]
    if not body:
        fail(name + ': 覆盖按钮里没有东西可搬')
    # 把按钮里的代码整体搬到弹窗里：先去掉原来的缩进，再统一按弹窗层缩进
    body_now = [line.replace(from_var, to_var) for line in body]
    lead = min(len(line) - len(line.lstrip()) for line in body_now if line.strip())
    moved = [('                ' + line[lead:]) if line.strip() else line for line in body_now]

    new_button = [
        lines[i_start],
        inner + '// ' + MARK + ': 覆盖是破坏性操作，先弹确认，不直接动手',
        inner + to_var + ' = ' + from_var,
        inner + from_var + ' = null',
        inner + 'showRestoreMode = false',
        lines[i_label],
    ]
    lines[i_start:i_label + 1] = new_button

    # 3) 在 if (showRestoreMode) {...} 之后追加确认弹窗
    i_if = find_line(lines, 'if (showRestoreMode) {')
    if i_if < 0:
        fail(name + ': 找不到恢复方式弹窗')
    i_if_end = block_end(lines, i_if)
    if i_if_end < 0:
        fail(name + ': 恢复方式弹窗括号不闭合')

    dialog = [
        '',
        '    // ' + MARK + ': 覆盖恢复的二次确认',
        '    ' + to_var + '?.let { pending ->',
        '        RestoreOverwriteConfirmDialog(',
    ]
    if item_expr == 'file':
        dialog.append('            fileName = pending.name,')
    else:
        dialog.append('            fileName = pending.displayName,')
    dialog.append('            onConfirm = {')
    dialog.extend(moved)
    dialog.append('            },')
    dialog.append('            onDismiss = {')
    for extra in dismiss_before:
        dialog.append('                ' + extra.replace('@VAR@', to_var))
    dialog.append('                ' + to_var + ' = null')
    for extra in dismiss_after:
        dialog.append('                ' + extra.replace('@VAR@', to_var))
    dialog.append('            },')
    dialog.append('        )')
    dialog.append('    }')

    lines[i_if_end + 1:i_if_end + 1] = dialog
    save(path, NL.join(lines))
    print('APPLIED ' + MARK + ' ' + name)


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    dialog_path = os.path.join(root, DIALOG_FILE)
    if dry:
        for name in TRIPLE:
            p = os.path.join(root, TABS, name)
            if not os.path.isfile(p):
                fail('missing tab: ' + name)
            if MARK in load(p):
                print('DRY ' + name + ' already applied')
        print('DRY OK ' + MARK + ' 三个 Tab 都在，未动手')
        return

    if not os.path.isfile(dialog_path):
        parent = os.path.dirname(dialog_path)
        if not os.path.isdir(parent):
            fail('missing dir: ' + TABS)
        save(dialog_path, DIALOG_SRC)
        print('CREATED ' + MARK + ' RestoreOverwriteConfirmDialog.kt')
    else:
        print('SKIP ' + MARK + ' 确认弹窗已存在')

    patch_tab(root, 'WebDavTab.kt', 'pendingRestoreItem', 'pendingOverwriteWebDav', 'item', [], [])
    patch_tab(root, 'S3Tab.kt', 'pendingRestoreItem', 'pendingOverwriteS3', 'item', [], [])
    patch_tab(
        root, 'ImportExportTab.kt', 'pendingRestoreFile', 'pendingOverwriteLocal', 'file',
        [
            'me.rerere.rikkahub.data.sync.PendingBackupDeleteStore.clearCandidate(context) // rhBackupDel280',
            '@VAR@?.delete()',
        ],
        [
            'isRestoring = false',
            'vm.reportProgress(null)',
        ],
    )


if __name__ == '__main__':
    main()
