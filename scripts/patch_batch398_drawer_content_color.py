#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rhBatch398 -- 抽屉会话名在深色背景上看不见。

现象：
  抽屉里的日期分组标题清晰可见，但每条会话的名称几乎和背景同色，读不出来。

根因：
  ChatDrawer 的 ModalDrawerSheet 只设了 drawerContainerColor，而且用的是
  MaterialTheme.colorScheme.surface.copy(alpha = 0.88f)。copy 之后得到的是一个全新的
  Color 实例，不再等于 colorScheme.surface，Material3 内部的 contentColorFor() 匹配不上
  任何标准槽位，于是返回 Color.Unspecified，LocalContentColor 退化成黑色。
  深色玻璃抽屉 + 黑字 = 看不见。

修法：
  显式给 drawerContentColor = MaterialTheme.colorScheme.onSurface。
  深色主题下是白字，浅色主题下是黑字，跟随主题变化。
"""
import os
import sys

MARK = "rh-batch398"
DIAG_NAME = "ci_diag_batch398_drawer_content_color.txt"
DIAG = []

ROOT = os.getcwd()
REL = "app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatDrawer.kt"

OLD = """        drawerContainerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.88f),
    ) {"""

NEW = """        drawerContainerColor = MaterialTheme.colorScheme.surface.copy(alpha = 0.88f),
        // rh-batch398: 带 alpha 的容器色会让 contentColorFor 匹配失败, 文字回落成黑色
        drawerContentColor = MaterialTheme.colorScheme.onSurface,
    ) {"""


def log(msg):
    line = "[batch398] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write("\n".join(DIAG) + "\n")
    except OSError:
        pass


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch398::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def main():
    path = os.path.join(ROOT, REL)
    if not os.path.isfile(path):
        fail("target missing: " + REL)
    with open(path, encoding="utf-8") as f:
        src = f.read()

    if MARK in src:
        log("already applied")
        log("DONE")
        write_diag()
        return

    count = src.count(OLD)
    if count == 0:
        fail("anchor not found in " + REL)
    if count > 1:
        fail("anchor not unique: count=" + str(count))

    out = src.replace(OLD, NEW, 1)
    if "drawerContentColor = MaterialTheme.colorScheme.onSurface" not in out:
        fail("read-back: drawerContentColor missing")
    if out.count("drawerContainerColor") != 1:
        fail("read-back: container color disturbed")

    with open(path, "w", encoding="utf-8") as f:
        f.write(out)

    log("patched " + REL + " (" + str(len(src)) + " -> " + str(len(out)) + " chars)")
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
