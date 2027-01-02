#!/usr/bin/env python3
"""rh553: 兜底修「行尾注释吃掉右括号」这一种注入事故。

来龙去脉
  rh552 把归档时间戳改成毫秒精度时，把说明直接缀在原来那行的末尾：
      DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS") // rh552
  于是 ofPattern 的右括号落进注释里，K2 报 Syntax error: Expecting ')'，
  后面的 backupFile 连锁变成 Unresolved reference，release 编译整条红。
  那种写法自带的括号配平检查抓不到 —— 注释只多了两个斜杠，字符还在。
  上游后来自己把注释挪成独立行并回退了这次改动，本批因此转为纯兜底：
  真遇到这个形态就修掉，遇不到就安静跳过，不在 CI 日志里留红字。
"""

import pathlib
import sys

TARGET = "app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt"
OLD = 'DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS") // rh552'
NEW = 'DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss_SSS")'


def main(root):
    path = pathlib.Path(root) / TARGET
    if not path.exists():
        print("rh553: target missing, skip")
        return 0
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count == 0:
        print("rh553: SKIP (that form is not present, nothing to do)")
        return 0
    if count != 1:
        print("::error::rh553 anchor count is " + str(count) + " (expect 1), skipped")
        return 0
    path.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("rh553: 去掉行尾注释，ofPattern 的右括号回到代码里")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
