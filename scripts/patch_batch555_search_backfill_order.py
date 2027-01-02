#!/usr/bin/env python3
"""rh555: 自愈回填的顺序反了，与"很早的聊天记录"这个诉求正好相反。

rh546 的回填队列按 update_at DESC（最新先补）。用户投诉的恰恰是"很早之前的
会话搜不到"，而每轮 12 个、每启动最多 80 轮（=960 个会话），会话数超过 960 的
人（导入过官方包/长期重度使用）最老那批要跨好几次冷启动才轮到 —— 症状会被
误判成"没修好"。

改成 ASC：一次冷启动先把最老的 960 个补掉。新近会话本来在保存时就写了索引，
队列里剩下的主要是老会话，所以 ASC 不牺牲新近的可搜性。
"""

import io
import sys

TARGET = 'app/src/main/java/me/rerere/rikkahub/data/repository/ConversationRepository.kt'
MARK = 'rh555'

OLD = '"SELECT id, update_at FROM conversationentity ORDER BY update_at DESC"'
NEW = ('"SELECT id, update_at FROM conversationentity ORDER BY update_at ASC"'
       ' // rh555: 老会话先补，用户投诉的是"很早的记录搜不到"')


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def main(root):
    path = root + '/' + TARGET
    try:
        text = io.open(path, encoding='utf-8').read()
    except OSError as exc:
        fail('target missing: ' + str(exc))
        return

    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    count = text.count(OLD)
    if count != 1:
        fail('anchor count=' + str(count) + ' (expected 1)')
        return

    io.open(path, 'w', encoding='utf-8').write(text.replace(OLD, NEW, 1))
    print(MARK + ': backfill queue now oldest-first')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
