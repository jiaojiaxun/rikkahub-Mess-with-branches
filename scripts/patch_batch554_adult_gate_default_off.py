#!/usr/bin/env python3
"""rh554: 成人内容拦截改成默认关闭，并把开关写盘改成同步落盘。

用户 2027-01-02 明确要求「还是默认关闭吧」。rh541 当时按默认开启注入
（getBoolean(KEY_ENABLED, true)），因为它必须默认在岗才能兑现「检测到就拦」。
本批只做两件事：
  1. 默认值 true 改 false —— 装完不生效，得自己进「设置 → 关于」点一下才开；
  2. 写盘 apply() 改 commit() —— 点完关闭马上杀进程也不会回滚成开启。
其余一律不动，命中词表、卡片、Toast、两个出口的语义完全不碰。

另记：分支被反复整树重写，rh541 的脚本曾在两次出包（run950 / run962）的窗口里
不在树上，那两个包因此查不到本功能。本批重新触发一次构建，让当前树上的
541 + 554 真正进包。
"""

import pathlib
import sys

TARGET = "app/src/main/java/me/rerere/rikkahub/data/contentgate/AdultContentGate.kt"
EDITS = [
    (
        "default-off",
        "getBoolean(KEY_ENABLED, true)",
        "getBoolean(KEY_ENABLED, false)",
    ),
    (
        "sync-write",
        "putBoolean(KEY_ENABLED, enabled).apply()",
        "putBoolean(KEY_ENABLED, enabled).commit()",
    ),
]


def main(root):
    path = pathlib.Path(root) / TARGET
    if not path.exists():
        print("::error::rh554 target missing: " + TARGET)
        return 0
    text = path.read_text(encoding="utf-8")
    changed = 0
    for name, old, new in EDITS:
        if new in text:
            print("rh554: " + name + " already applied")
            continue
        count = text.count(old)
        if count != 1:
            print("::error::rh554 " + name + " anchor count=" + str(count) + " (expect 1), skipped")
            continue
        text = text.replace(old, new, 1)
        changed += 1
        print("rh554: " + name + " applied")
    if changed == 0:
        print("rh554: nothing to change")
        return 0
    path.write_text(text, encoding="utf-8")
    print("rh554: 默认关闭 + 同步落盘 已写入 AdultContentGate.kt")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
