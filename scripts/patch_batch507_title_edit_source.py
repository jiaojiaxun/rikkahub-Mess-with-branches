#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh507: 编辑标题时别把顶栏的占位名存进去。

rh506 把两个对话框合成一个以后，顶栏那条路传进来的是“显示用”的标题：
会话还没起名时它是“未命名的对话”。于是点开编辑框，输入框里就摆着这五个字，
一按保存，会话真的被命名成“未命名的对话”。

修法：顶栏多一个 editTitle 参数，专门给“编辑”用（原始标题，可能是空），
显示仍走 title（空的时候显示占位名）。对话框的初值改用它。

Idempotent: 已经是 rh507 状态就整体 SKIP。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = 'rh507'

CHROME = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhDshChrome.kt'
CHAT_PAGE = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'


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


SIG_OLD = '''fun RhDshTopBar(
    title: String,'''
SIG_NEW = '''fun RhDshTopBar(
    title: String,
    editTitle: String, // rh507: 编辑用原始标题，别把占位名存进去'''

INIT_OLD = '''            initialTitle = title,'''
INIT_NEW = '''            initialTitle = editTitle, // rh507'''

PAGE_OLD = '''                    title = conversation.title.ifBlank { "未命名的对话" }, // rhTokenUnit338'''
PAGE_NEW = '''                    title = conversation.title.ifBlank { "未命名的对话" }, // rhTokenUnit338
                    editTitle = conversation.title, // rh507'''


def main():
    apply(CHROME, [(SIG_OLD, SIG_NEW), (INIT_OLD, INIT_NEW)])
    apply(CHAT_PAGE, [(PAGE_OLD, PAGE_NEW)])
    print('rh507 done')


if __name__ == '__main__':
    main()
