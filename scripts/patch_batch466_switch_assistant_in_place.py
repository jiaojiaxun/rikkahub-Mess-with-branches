#!/usr/bin/env python3
"""batch466 - 切助手不再要求新开一个对话。

改前（当前行为）：抽屉顶部卡片 → 选另一个助手 → 只改 `settings.assistantId`，当前这条对话
仍然挂在老助手身上。抽屉列表按 `assistantId` 过滤，于是切完看到的是「没有对话记录」，
想跟新助手说话只能点「新建」——这就是用户说的「每次切换助手都要创建一个新对话」。

改后：选另一个助手时，把当前这条对话**就地改挂**到新助手（`ChatVM.moveConversationToAssistant`，
上一版已经存在、本来只给「移动到助手」菜单用）。对话内容、附件、消息树都留在原地，
换的只是人设 / 模型 / 工具面，并弹一条 toast 说明「已切到 XX，当前对话保留」。

顺带修一个显示错误：那个 sheet 原来高亮的是 `settings.assistantId`，而这跟「这条对话到底
用谁」可以是两个值。现在高亮按 `current.assistantId` 走，和实际生效的人设一致。

刻意不做的事：
* 不在「已经就是这个助手」时重复改挂（会白扫一遍库、白清一次 chat 级工具授权）。
* 不去动「移动到助手」那个二级菜单：它仍然用于把**别的**历史对话搬过去，语义没变。
* 不动 `create_new_conversation_on_start` 这个偏好：它是「冷启动要不要开新对话」，和切助手无关。
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhSwitchAssistant466'

DRAWER = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatDrawer.kt')
STR_EN = os.path.join(ROOT, 'app/src/main/res/values/strings.xml')
STR_ZH = os.path.join(ROOT, 'app/src/main/res/values-zh/strings.xml')

HIGHLIGHT_OLD = "                            isCurrentAssistant = assistant.id == assistantState.currentAssistant.id,\n"
HIGHLIGHT_NEW = ("                            // rhSwitchAssistant466: 高亮跟着这条对话实际用的人设走，\n"
                 "                            // 而不是 settings.assistantId——两者可以不一致。\n"
                 "                            isCurrentAssistant = assistant.id == current.assistantId,\n")

CLICK_OLD = """                            onClick = {
                                assistantState.setSelectAssistant(assistant)
                                showAssistantSheet = false
                            },
"""

CLICK_NEW = """                            onClick = {
                                showAssistantSheet = false
                                // rhSwitchAssistant466: 就地改挂，不新开对话。内容/附件/分支都还在，
                                // 换的只是人设、模型和工具面。
                                if (current.assistantId == assistant.id) {
                                    assistantState.setSelectAssistant(assistant)
                                } else {
                                    vm.moveConversationToAssistant(current, assistant.id)
                                    val name = assistant.name.ifBlank {
                                        context.getString(R.string.assistant_page_default_assistant)
                                    }
                                    toaster.show(
                                        context.getString(R.string.rh_switch_assistant_kept, name),
                                        type = ToastType.Success,
                                    )
                                }
                            },
"""

ROLLBACK = os.path.join(ROOT, 'docs/ROLLBACK.md')
ROLLBACK_SECTION = '''
## Batch 466 - switching assistant in place

| what | where | revert |
| --- | --- | --- |
| picking another assistant moves the current conversation instead of leaving it behind | `ChatDrawer.kt` `rhSwitchAssistant466` | revert the `onClick` block: back to `assistantState.setSelectAssistant(assistant)` only |
| sheet highlights the assistant the conversation actually uses | same | restore `assistant.id == assistantState.currentAssistant.id` |
| toast `rh_switch_assistant_kept` | `values/`, `values-zh/` | drop the two strings |

Undoing this cannot lose a chat: it only changes which assistant a conversation points at,
and the old assistant is one pick away in the same sheet.
'''

STRINGS = {
    STR_EN: '    <string name="rh_switch_assistant_kept">Switched to %1$s, this chat stays</string>\n',
    STR_ZH: '    <string name="rh_switch_assistant_kept">已切到 %1$s，当前对话保留</string>\n',
}


def sub(path, old, new, label, marker):
    text = io.open(path, encoding='utf-8').read()
    if marker in text:
        print('%-16s already' % label)
        return 0
    if text.count(old) != 1:
        raise SystemExit('%s: anchor matched %d times' % (label, text.count(old)))
    io.open(path, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('%-16s ok' % label)
    return 1


def main():
    changed = 0
    changed += sub(DRAWER, HIGHLIGHT_OLD, HIGHLIGHT_NEW, 'highlight', 'rhSwitchAssistant466')
    changed += sub(DRAWER, CLICK_OLD, CLICK_NEW, 'click', 'rhSwitchAssistant466: 就地改挂')

    for path, body in STRINGS.items():
        text = io.open(path, encoding='utf-8').read()
        if 'rh_switch_assistant_kept' in text:
            print('%-16s already' % os.path.basename(os.path.dirname(path)))
            continue
        if text.count('</resources>') != 1:
            raise SystemExit('%s: resources close not unique' % path)
        io.open(path, 'w', encoding='utf-8').write(text.replace('</resources>', body + '</resources>', 1))
        print('%-16s ok' % os.path.basename(os.path.dirname(path)))
        changed += 1

    # 回滚说明跟着脚本走，免得仓库文档和补丁各说一套
    if os.path.exists(ROLLBACK):
        doc = io.open(ROLLBACK, encoding='utf-8').read()
        if 'Batch 466' not in doc:
            io.open(ROLLBACK, 'w', encoding='utf-8').write(doc.rstrip('\n') + '\n' + ROLLBACK_SECTION)
            print('%-16s ok' % 'rollback doc')
            changed += 1
        else:
            print('%-16s already' % 'rollback doc')

    drawer = io.open(DRAWER, encoding='utf-8').read()
    if drawer.count('{') != drawer.count('}') or drawer.count('(') != drawer.count(')'):
        raise SystemExit('drawer: bracket balance broken')
    for needle in ('moveConversationToAssistant(current, assistant.id)',
                   'current.assistantId',
                   'rh_switch_assistant_kept'):
        if needle not in drawer:
            raise SystemExit('drawer: missing %s' % needle)
    if 'assistantState.currentAssistant.id,' in drawer:
        raise SystemExit('drawer: old highlight still present')
    for path in (STR_EN, STR_ZH):
        if io.open(path, encoding='utf-8').read().count('rh_switch_assistant_kept') != 1:
            raise SystemExit('%s: string missing' % path)

    print('changed:%d' % changed)
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
