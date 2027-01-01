#!/usr/bin/env python3
"""rh517: 导入分享对话遇到「别的 App 的 JSON」时给人话，不再抛序列化原文。

现状：decode() 只要首个非空字符是 { 就交给 decodeJson，
而 decodeJson 第一行直接 JsonInstant.decodeFromString<...>(text)。
若用户选中的是别处导出的 JSON（字段完全对不上），
kotlinx.serialization 会抛 MissingFieldException / SerializationException，
文案形如 "Field 'conversation' is required ..."，用户看不懂。
本补丁只包一层 try/catch，把它换成一句能读懂的提示；
format / version / 空消息这三条校验仍原样保留在下面。

作者备注：本文件刻意零反斜杠（换行一律用 chr(10) 拼），
因为远端粘贴通道会吃掉反斜杠。
"""

import io
import os
import sys

NL = chr(10)

TARGET = "app/src/main/java/me/rerere/rikkahub/data/export/SharedConversation.kt"

HELP_CONST = NL.join([
    'private const val SHARED_JSON_HELP =',
    '    "这个 JSON 里没有本应用的对话结构，可能不是 RikkaHub 导出的分享文件"',
    '',
])

ANCHOR_HEAD = 'private const val SHARED_CONVERSATION_VERSION = 1' + NL

ANCHOR_DECODE = '        val payload = JsonInstant.decodeFromString<SharedConversationPayload>(text)' + NL

NEW_DECODE = NL.join([
    '        val payload = try {',
    '            JsonInstant.decodeFromString<SharedConversationPayload>(text)',
    '        } catch (e: Exception) {',
    '            if (e is IllegalArgumentException) throw e',
    '            throw IllegalArgumentException(SHARED_JSON_HELP)',
    '        }',
    '',
])

MARKER = 'SHARED_JSON_HELP'


def fail(msg):
    print('rh517: ' + msg)
    sys.exit(2)


def main():
    if not os.path.exists(TARGET):
        fail('missing ' + TARGET)
    src = io.open(TARGET, encoding='utf-8').read()
    if src.count(MARKER) > 0:
        print('rh517: already applied')
        return
    if src.count(ANCHOR_HEAD) != 1:
        fail('anchor head count ' + str(src.count(ANCHOR_HEAD)))
    if src.count(ANCHOR_DECODE) != 1:
        fail('anchor decode count ' + str(src.count(ANCHOR_DECODE)))
    src = src.replace(ANCHOR_HEAD, ANCHOR_HEAD + HELP_CONST, 1)
    src = src.replace(ANCHOR_DECODE, NEW_DECODE, 1)
    io.open(TARGET, 'w', encoding='utf-8').write(src)
    print('rh517: json import error message')
    print('rh517: done')


if __name__ == '__main__':
    main()
