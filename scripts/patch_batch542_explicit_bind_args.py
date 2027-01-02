#!/usr/bin/env python3
"""rh542: 修 Kotlin 2 的 TYPE_INTERSECTION_AS_REIFIED_ERROR。

MessageFtsManager 第 120 行是 rh546 引入 message_fts_state 时写下的
    arrayOf(conversationId, conversation.updateAt.toEpochMilli())
第一个实参是 String，第二个是 Long，reified 的 arrayOf 于是把 T 推断成
Comparable<*> 与 Serializable 的交集，K2 直接报错，整条 release 编译失败。
改法是把类型参数显式写成 Any（SQLiteDatabase.execSQL 的 bindArgs 就是
Array<out Any!>），绑定语义一个字节都不变，stamped_at INTEGER 也照旧收 Long。
"""

import pathlib
import sys

TARGET = "app/src/main/java/me/rerere/rikkahub/data/db/fts/MessageFtsManager.kt"
OLD = "arrayOf(conversationId, conversation.updateAt.toEpochMilli())"
NEW = "arrayOf<Any>(conversationId, conversation.updateAt.toEpochMilli())"


def main(root):
    path = pathlib.Path(root) / TARGET
    if not path.exists():
        print("::error::rh542 target file missing: " + TARGET)
        return 0
    text = path.read_text(encoding="utf-8")
    if NEW in text:
        print("rh542: already applied (explicit arrayOf<Any> present)")
        return 0
    count = text.count(OLD)
    if count != 1:
        print("::error::rh542 anchor count is " + str(count) + " (expect 1), skipped")
        return 0
    path.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("rh542: conversationId + Long 的 bind 参数改为显式 arrayOf<Any>")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
