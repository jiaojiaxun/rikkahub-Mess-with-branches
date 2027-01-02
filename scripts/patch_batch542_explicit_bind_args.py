#!/usr/bin/env python3
"""rh542: MessageFtsManager 混合类型 bind 参数显式化（兜底，不与 rh546 抢活）。

rh546 引入 message_fts_state 时写下
    arrayOf(conversationId, conversation.updateAt.toEpochMilli())
第一个实参 String、第二个 Long，reified 的 arrayOf 把 T 推成 Comparable<*> 与
Serializable 的交集，K2 报 TYPE_INTERSECTION_AS_REIFIED_ERROR，整条 release 编译红。
rh546 自己已经顺手改成 arrayOf<Any?>；本批只做兜底：若那一行还是裸 arrayOf 就补上
显式类型参数（SQLiteDatabase.execSQL 的 bindArgs 就是 Array<out Any!>，语义不变），
已经是显式形态就安静跳过，不在 CI 日志里留红字。
"""

import pathlib
import sys

TARGET = "app/src/main/java/me/rerere/rikkahub/data/db/fts/MessageFtsManager.kt"
OLD = "arrayOf(conversationId, conversation.updateAt.toEpochMilli())"
FIXED = [
    "arrayOf<Any>(conversationId, conversation.updateAt.toEpochMilli())",
    "arrayOf<Any?>(conversationId, conversation.updateAt.toEpochMilli())",
]
NEW = FIXED[0]


def main(root):
    path = pathlib.Path(root) / TARGET
    if not path.exists():
        print("rh542: target missing, skip")
        return 0
    text = path.read_text(encoding="utf-8")
    for fixed in FIXED:
        if fixed in text:
            print("rh542: SKIP (already explicit: " + ("Any?" if "Any?" in fixed else "Any") + ")")
            return 0
    count = text.count(OLD)
    if count == 0:
        print("rh542: SKIP (anchor absent, nothing to do)")
        return 0
    if count != 1:
        print("::error::rh542 anchor count is " + str(count) + " (expect 1), skipped")
        return 0
    path.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("rh542: 裸 arrayOf 改为显式 arrayOf<Any>")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
