#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh513: 撑掉 ChatService 里重复注册的 app_inventory。

rh511 为了对齐 AppVersion 的写法，在 ChatService 的两处装配里也加了一行
createAppInventoryTool(context)。但 AppVersion 需要这样加，是因为 appVersionTool
不在 LocalTools.getTools 里；而 app_inventory 已经加进 getTools，而 ChatService
的两条路径本来就先 addAll(localTools.getTools(...))，于是同一个工具名被塞进去两次。

后果不是"多一个工具"这么轻：多数 provider 对同名工具会报错或只认一个，工具列表里
也会出现两个一模一样的 app_inventory，模型可能反复选到同一个。

所以这里只做减法：把 ChatService 里那两行删掉，保留 LocalTools.getTools 里那一处。
"""

import io
import os
import sys

ROOT = os.getcwd()
CHAT_SERVICE = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
NL = chr(10)

DUP_1 = NL + '        if (assistant.localTools.contains(me.rerere.rikkahub.data.ai.tools.LocalToolOption.AppInventory)) { add(me.rerere.rikkahub.data.ai.tools.local.createAppInventoryTool(context)) } // rh511'
DUP_2 = NL + '                    if (assistant.localTools.contains(me.rerere.rikkahub.data.ai.tools.LocalToolOption.AppInventory)) { add(me.rerere.rikkahub.data.ai.tools.local.createAppInventoryTool(context)) } // rh511'


def fail(msg):
    print('::error title=rh513::' + msg)
    sys.exit(0)


def main():
    path = os.path.join(ROOT, CHAT_SERVICE)
    if not os.path.exists(path):
        fail('missing ' + CHAT_SERVICE)
        return
    text = io.open(path, encoding='utf-8').read()
    if DUP_1 not in text and DUP_2 not in text:
        print('SKIP rh513 (already applied)')
        sys.exit(0)

    for dup, label in ((DUP_1, 'gate 8-space'), (DUP_2, 'gate 20-space')):
        count = text.count(dup)
        if count != 1:
            fail(label + ' anchor count=' + str(count))
            return
        text = text.replace(dup, '', 1)
        print('rh513: removed duplicate ' + label)

    io.open(path, 'w', encoding='utf-8').write(text)
    print('rh513: done')


main()
