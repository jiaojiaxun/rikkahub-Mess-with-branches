#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh506: 会话标题对话框只剩一份。

问题（用户截图）：同一个会话，聊天页顶栏点“编辑标题”弹出的对话框没有
“重新生成标题”，侧边栏长按的“重命名”却有。两份实现各自长，顶栏那份还少了
空标题保护（标题删空也能保存）。

做法：抽一个 RhConversationTitleDialog，两处都调它，标题文案统一成“编辑标题”。

Idempotent: 任何一处已经是 rh506 状态就整体 SKIP。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = 'rh506'

CHROME = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhDshChrome.kt'
CHAT_PAGE = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'
DRAWER = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatDrawer.kt'
CHAT_VM = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatVM.kt'
WHATS_NEW = 'app/src/main/assets/whats_new.md'
MARKERS = 'scripts/verify_apk_markers.py'


def apply(rel, pairs):
    p = ROOT / rel
    if not p.exists():
        print('ABORT missing file :: %s' % rel)
        sys.exit(1)
    s = p.read_text(encoding='utf-8')
    if MARKER in s:
        print('SKIP %s' % rel)
        return s
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            print('ABORT %s :: anchor count=%d :: %s' % (rel, n, old.splitlines()[0][:80]))
            sys.exit(1)
        s = s.replace(old, new)
    p.write_text(s, encoding='utf-8')
    print('OK %s' % rel)
    return s


CHROME_PARAM_OLD = '''    onUpdateTitle: (String) -> Unit,
    onImportSharedConversation: () -> Unit,'''
CHROME_PARAM_NEW = '''    onUpdateTitle: (String) -> Unit,
    onRegenerateTitle: () -> Unit, // rh506: 与抽屉里的重命名同一个动作
    onImportSharedConversation: () -> Unit,'''

CHROME_STATE_OLD = '''    var titleEdit by remember { mutableStateOf<String?>(null) }'''
CHROME_STATE_NEW = '''    var titleEditOpen by remember { mutableStateOf(false) } // rh506'''

CHROME_MENU_OLD = '''                    titleEdit = title'''
CHROME_MENU_NEW = '''                    titleEditOpen = true // rh506'''

CHROME_DIALOG_OLD = '''    val editing = titleEdit
    if (editing != null) {
        AlertDialog(
            onDismissRequest = { titleEdit = null },
            title = { Text("编辑标题") },
            text = {
                OutlinedTextField(
                    value = editing,
                    onValueChange = { titleEdit = it },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    onUpdateTitle(editing)
                    titleEdit = null
                }) { Text("保存") }
            },
            dismissButton = {
                TextButton(onClick = { titleEdit = null }) { Text("取消") }
            },
        )
    }'''

CHROME_DIALOG_NEW = '''    if (titleEditOpen) {
        // rh506: 与抽屉共用同一个对话框，两边一起有“重新生成标题”
        RhConversationTitleDialog(
            initialTitle = title,
            onDismiss = { titleEditOpen = false },
            onSave = {
                onUpdateTitle(it)
                titleEditOpen = false
            },
            onRegenerate = {
                onRegenerateTitle()
                titleEditOpen = false
            },
        )
    }'''

CHROME_IMPORT_OLD = '''import androidx.compose.ui.res.stringResource'''
CHROME_IMPORT_NEW = '''import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource'''

CHROME_TAIL_OLD = '''        Text(label, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
'''

CHROME_TAIL_NEW = '''        Text(label, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/**
 * rh506: 会话标题只有一个对话框。
 *
 * 聊天页顶栏的“编辑标题”和侧边栏长按的“重命名”本来是两份实现：抽屉那份有
 * “重新生成标题”和空标题保护，顶栏那份两样都没有，两处只会越走越远。
 * 现在两边都调这一个组件，改一次两边一起变。
 */
@Composable
fun RhConversationTitleDialog(
    initialTitle: String,
    onDismiss: () -> Unit,
    onSave: (String) -> Unit,
    onRegenerate: () -> Unit,
) {
    var title by remember(initialTitle) { mutableStateOf(initialTitle) }
    AlertDialog(
        onDismissRequest = onDismiss,
        modifier = Modifier.testTag("rh506-title-dialog"),
        title = { Text(stringResource(R.string.chat_page_edit_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )
                TextButton(onClick = onRegenerate) {
                    Text(stringResource(R.string.chat_page_regenerate_title))
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onSave(title) }, enabled = title.isNotBlank()) {
                Text(stringResource(R.string.chat_page_save))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.chat_page_cancel))
            }
        },
    )
}
'''

PAGE_OLD = '''                    onUpdateTitle = { vm.updateTitle(it) },'''
PAGE_NEW = '''                    onUpdateTitle = { vm.updateTitle(it) },
                    onRegenerateTitle = { vm.generateTitle(conversation, true) }, // rh506'''

DRAWER_OLD = '''    // 重命名会话对话框
    conversationToRename?.let { conversation ->
        var title by remember(conversation.id) { mutableStateOf(conversation.title) }
        AlertDialog(
            onDismissRequest = { conversationToRename = null },
            title = { Text(stringResource(R.string.chat_page_rename_chat)) },
            text = {
                Column(
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = title,
                        onValueChange = { title = it },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                    )
                    TextButton(
                        onClick = {
                            vm.generateTitle(conversation, true)
                            conversationToRename = null
                        }
                    ) {
                        Text(stringResource(R.string.chat_page_regenerate_title))
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        drawerVm.renameConversation(conversation.id, title)
                        conversationToRename = null
                    },
                    enabled = title.isNotBlank()
                ) { Text(stringResource(R.string.chat_page_save)) }
            },
            dismissButton = {
                TextButton(onClick = { conversationToRename = null }) {
                    Text(stringResource(R.string.chat_page_cancel))
                }
            }
        )
    }'''

DRAWER_NEW = '''    // 重命名会话对话框（rh506：与聊天页顶栏共用同一个组件）
    conversationToRename?.let { conversation ->
        me.rerere.rikkahub.ui.components.ai.RhConversationTitleDialog(
            initialTitle = conversation.title,
            onDismiss = { conversationToRename = null },
            onSave = {
                drawerVm.renameConversation(conversation.id, it)
                conversationToRename = null
            },
            onRegenerate = {
                vm.generateTitle(conversation, true)
                conversationToRename = null
            },
        )
    }'''

VM_TITLE_OLD = '''            chatService.generateTitle(_conversationId, conversationFull, force)'''
VM_TITLE_NEW = '''            // rh506: 写回被点的那一条，而不是当前打开的那一条
            chatService.generateTitle(conversation.id, conversationFull, force)'''

VM_SUG_OLD = '''            chatService.generateSuggestion(_conversationId, conversation)'''
VM_SUG_NEW = '''            // rh506: 同上，建议跟着被点的那一条走
            chatService.generateSuggestion(conversation.id, conversation)'''

WN_OLD = '''## 你可以试这三件事'''
WN_NEW = '''## 会话标题

- 聊天页顶栏的“编辑标题”和侧边栏长按的“重命名”其实是同一件事，现在用的是同一个对话框：两边都有“重新生成标题”，标题删空以后“保存”也点不动。
<!-- rh506 -->

## 你可以试这三件事'''

MK_OLD = '''    ('stats snapshot recalced', '首次打开会按新口径重算'),
]'''
MK_NEW = '''    ('stats snapshot recalced', '首次打开会按新口径重算'),
    # rh506: 顶栏与抽屉共用一个标题对话框（testTag 是活的字符串，能进 dex）
    ('conversation title dialog unified', 'rh506-title-dialog'),
]'''


def main():
    apply(CHROME, [
        (CHROME_IMPORT_OLD, CHROME_IMPORT_NEW),
        (CHROME_PARAM_OLD, CHROME_PARAM_NEW),
        (CHROME_STATE_OLD, CHROME_STATE_NEW),
        (CHROME_MENU_OLD, CHROME_MENU_NEW),
        (CHROME_DIALOG_OLD, CHROME_DIALOG_NEW),
        (CHROME_TAIL_OLD, CHROME_TAIL_NEW),
    ])
    apply(CHAT_PAGE, [(PAGE_OLD, PAGE_NEW)])
    apply(DRAWER, [(DRAWER_OLD, DRAWER_NEW)])
    apply(CHAT_VM, [(VM_TITLE_OLD, VM_TITLE_NEW), (VM_SUG_OLD, VM_SUG_NEW)])
    apply(WHATS_NEW, [(WN_OLD, WN_NEW)])
    apply(MARKERS, [(MK_OLD, MK_NEW)])
    print('rh506 done')


if __name__ == '__main__':
    main()
