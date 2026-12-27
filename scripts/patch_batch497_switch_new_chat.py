#!/usr/bin/env python3
# rh497: 换助手改成"开新对话"——A 换到 B 时在 B 下面新建一条对话；
#  当前这条原样留在 A 下面（内容/附件/分支都不搬），靠显式写库避免 settings 时序竞态。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = "app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatDrawer.kt"
W = "app/src/main/assets/whats_new.md"

OLD = '''                            onClick = {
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
'''

NEW = '''                            onClick = {
                                showAssistantSheet = false
                                // rh497: 换助手 = 在目标助手下面开一条新对话。
                                // 当前这条原样留在它自己的助手下面，内容/附件/分支都不搬走；
                                // 新对话显式写库（assistantId + 预设消息），不靠 settings 的时序。
                                val name = assistant.name.ifBlank {
                                    context.getString(R.string.assistant_page_default_assistant)
                                }
                                if (current.assistantId == assistant.id) {
                                    // 已经在这个助手的对话里：只对齐默认助手，不再多开一条
                                    assistantState.setSelectAssistant(assistant)
                                } else {
                                    scope.launch {
                                        val newId = Uuid.random()
                                        val created = runCatching {
                                            repo.insertConversation(
                                                Conversation.ofId(
                                                    id = newId,
                                                    assistantId = assistant.id,
                                                    newConversation = true,
                                                ).updateCurrentMessages(assistant.presetMessages)
                                            )
                                        }
                                        if (created.isFailure) {
                                            toaster.show(
                                                "新建对话失败：" + (created.exceptionOrNull()?.message ?: "未知错误"),
                                                type = ToastType.Error,
                                            )
                                            return@launch
                                        }
                                        navigateToChatPage(navController, chatId = newId)
                                        toaster.show("已在 " + name + " 下开新对话", type = ToastType.Success)
                                    }
                                }
                            },
'''

ASSET_OLD_KEY = "换助手不再另起"
ASSET_NEW = '- 换助手会在新助手下面开一条新对话：原来那条原样留在旧助手下面，不会被搬走。'


def run():
    full = os.path.join(ROOT, D)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rh497" in text:
        print("SKIP " + D)
    else:
        n = text.count(OLD)
        if n != 1:
            print("ABORT " + D + " :: onClick count=" + str(n))
            sys.exit(1)
        with io.open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(OLD, NEW, 1))
        print("PATCHED " + D)

    afull = os.path.join(ROOT, W)
    with io.open(afull, encoding="utf-8") as f:
        lines = f.read().split("\n")
    hits = [i for i, l in enumerate(lines) if ASSET_OLD_KEY in l]
    if len(hits) != 1:
        print("SKIP/ABORT " + W + " :: hits=" + str(len(hits)))
        if len(hits) == 0 and any("换助手会在新助手下面开一条新对话" in l for l in lines):
            print("RESULT:OK rh497")
            return
        sys.exit(1)
    lines[hits[0]] = ASSET_NEW
    with io.open(afull, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("PATCHED " + W)
    print("RESULT:OK rh497")


run()
