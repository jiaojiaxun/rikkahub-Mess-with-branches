#!/usr/bin/env python3
"""rh553: 修 rh552 注入的行尾注释吃掉右括号。

rh552 把归档时间戳改成毫秒精度时，新文本尾部带了一句行尾说明
    DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS") // rh552
放在原来那行的最内层，于是 ofPattern 的右括号落进注释里，K2 报
    Syntax error: Expecting ')'
连带着后面的 backupFile 也变成 Unresolved reference，整条 release 编译红。
rh552 自己的括号配平检查抓不到这个 —— 注释只是多了两个斜杠，字符还在。
本批只做一件事：把那句行尾注释去掉，右括号重新变成代码。
"""

import pathlib
import sys

TARGET = "app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt"
OLD = 'DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS") // rh552'
NEW = 'DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS")'


def main(root):
    path = pathlib.Path(root) / TARGET
    if not path.exists():
        print("::error::rh553 target file missing: " + TARGET)
        return 0
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count == 0:
        print("rh553: nothing to fix (rh552 not applied or already fixed)")
        return 0
    if count != 1:
        print("::error::rh553 anchor count is " + str(count) + " (expect 1), skipped")
        return 0
    path.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("rh553: 去掉行尾注释，ofPattern 的右括号回到代码里")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
