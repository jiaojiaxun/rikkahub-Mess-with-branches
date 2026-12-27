#!/usr/bin/env python3
# retry844: 843 因 setup-java 拉 JDK 撞 GitHub API 限流而红，重推触发；逻辑不变。
# rh498: 换助手开新对话之后，把「默认助手」也对齐到目标助手。
#  不修的话：顶部助手卡还在显示旧助手，＋新对话也还挂在旧助手下面，
#  与"我现在在 B 下面"这件事自相矛盾。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = "app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatDrawer.kt"

OLD = '''                                        navigateToChatPage(navController, chatId = newId)
                                        toaster.show("已在 " + name + " 下开新对话", type = ToastType.Success)
'''

NEW = '''                                        // rh498: 默认助手同步对齐，否则顶部助手卡与「＋新对话」还停在旧助手
                                        assistantState.setSelectAssistant(assistant)
                                        navigateToChatPage(navController, chatId = newId)
                                        toaster.show("已在 " + name + " 下开新对话", type = ToastType.Success)
'''


def run():
    full = os.path.join(ROOT, D)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rh498" in text:
        print("SKIP " + D)
        print("RESULT:OK rh498")
        return
    n = text.count(OLD)
    if n != 1:
        print("ABORT " + D + " :: anchor count=" + str(n))
        sys.exit(1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace(OLD, NEW, 1))
    print("PATCHED " + D)
    print("RESULT:OK rh498")


run()
