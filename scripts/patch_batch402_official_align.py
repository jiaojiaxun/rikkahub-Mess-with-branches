#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch402: workspace 行为对齐官方——摘掉 busybox 农场、去掉限速、恢复超时。"""
import os
import sys

MARK = "rh-batch402"
DIAG_NAME = "ci_diag_batch402_official_align.txt"
DIAG = []
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()
PS_REL = "workspace/src/main/java/me/rerere/workspace/ProotShellRunner.kt"
RI_REL = "workspace/src/main/java/me/rerere/workspace/RootfsInstaller.kt"
WM_REL = "workspace/src/main/java/me/rerere/workspace/WorkspaceManager.kt"


def log(msg):
    line = "[batch402] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write(NL.join(DIAG) + NL)
    except OSError:
        pass


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch402::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().split(NL)


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        f.write(NL.join(lines))


def drop_block(path, marker, close_indent):
    lines = read_lines(path)
    idx = -1
    for i, line in enumerate(lines):
        if marker in line:
            idx = i
            break
    if idx < 0:
        fail("marker missing: " + marker)
    j = idx + 1
    while j < len(lines):
        if lines[j].rstrip() == close_indent + "}":
            break
        j += 1
    if j >= len(lines):
        fail("block not closed: " + marker)
    del lines[idx:j + 1]
    write_lines(path, lines)
    log("dropped block: " + marker)


def drop_line_with(path, needle):
    lines = read_lines(path)
    out = [l for l in lines if needle not in l]
    if len(out) == len(lines):
        fail("line missing: " + needle)
    write_lines(path, out)
    log("dropped line containing: " + needle)


def replace_line_with(path, needle, new_line):
    lines = read_lines(path)
    hit = 0
    for i, line in enumerate(lines):
        if needle in line:
            lines[i] = new_line
            hit += 1
    if hit != 1:
        fail("replace line hit=" + str(hit) + " for: " + needle)
    write_lines(path, lines)
    log("replaced line: " + needle)


def replace_text(path, old, new, label):
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if src.count(old) != 1:
        fail("anchor count=" + str(src.count(old)) + " (" + label + ")")
    with open(path, "w", encoding="utf-8") as f:
        f.write(src.replace(old, new, 1))
    log("patched " + label)


def mark_file(path):
    with open(path, encoding="utf-8") as f:
        cur = f.read()
    if MARK in cur:
        return
    header = "// " + MARK + ": 行为对齐官方 workspace" + NL
    with open(path, "w", encoding="utf-8") as f:
        f.write(cur.replace("package me.rerere.workspace",
                            header + "package me.rerere.workspace", 1))
    log("marked " + os.path.basename(path))


def patch_shell_runner():
    path = os.path.join(ROOT, PS_REL)
    if not os.path.isfile(path):
        fail("target missing: " + PS_REL)
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if MARK in src:
        log("shell runner already applied")
        return

    # 1) 摘掉 preflight 里的农场硬门槛（官方只看 rootfs 和 proot 二进制）
    drop_block(path, "if (!WorkspaceBusybox.isReady(context.linuxDir, nativeLibraryDir)) {", "        ")

    # 2) 去掉为农场准备的 bind mount
    drop_line_with(path, "WorkspaceBusybox.RH_LIBS,")

    # 3) 入口从 busybox 顶替改回 rootfs 自己的 shell（execute 与 terminal 两套 argv 都要改）
    replace_line_with(path, "argv += WorkspaceBusybox.EXEC_PATH",
                      "        argv += WorkspaceManager.rootfsShell(context.linuxDir)")
    drop_line_with(path, "argv += " + Q + "sh" + Q)

    # 3b) 交互终端那条路径同样摘掉农场依赖
    drop_line_with(path, "if (!WorkspaceBusybox.isReady(context.linuxDir, nativeLibraryDir)) return null")
    replace_line_with(path, "args += WorkspaceBusybox.EXEC_PATH",
                      "        args += WorkspaceManager.rootfsShell(context.linuxDir)")
    drop_line_with(path, "args += " + Q + "sh" + Q)

    mark_file(path)


def patch_installer():
    path = os.path.join(ROOT, RI_REL)
    if not os.path.isfile(path):
        fail("target missing: " + RI_REL)
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if MARK in src:
        log("installer already applied")
        return

    # 4) 安装不再铺 busybox 农场（官方流程里没有这一步）
    drop_block(path, "WorkspaceBusybox.ensureFarm(staging, nativeLib)", "            ")

    # 5) 超时恢复官方值 30s / 60s
    replace_text(path, "private const val CONNECT_TIMEOUT_MS = 12_000",
                 "private const val CONNECT_TIMEOUT_MS = 30_000", "connect-timeout")
    replace_text(path, "private const val READ_TIMEOUT_MS = 30_000",
                 "private const val READ_TIMEOUT_MS = 60_000", "read-timeout")

    # 6) 删掉自造的限速判定（官方 download 是纯 read 循环）
    drop_block(path, "if (now - windowStart >= RATE_WINDOW_MS) {", "                        ")

    mark_file(path)


def patch_manager():
    path = os.path.join(ROOT, WM_REL)
    if not os.path.isfile(path):
        fail("target missing: " + WM_REL)
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if MARK in src:
        log("manager already applied")
        return
    # 7) rootfs 健康判定不再要求农场，只认 bin/sh
    replace_text(path, "        return shPresent && WorkspaceBusybox.hasFarm(dir)",
                 "        // " + MARK + ": 官方口径只认 bin/sh，不再要求 busybox 农场" + NL +
                 "        return shPresent", "manager-hasrootfs")
    mark_file(path)


def verify():
    ps = os.path.join(ROOT, PS_REL)
    ri = os.path.join(ROOT, RI_REL)
    wm = os.path.join(ROOT, WM_REL)
    checks = [
        (ps, "WorkspaceBusybox.", False),
        (ps, "rootfsShell(context.linuxDir)", True),
        (ri, "WorkspaceBusybox.ensureFarm(", False),
        (ri, "RATE_MIN_BYTES,", False),
        (ri, "CONNECT_TIMEOUT_MS = 30_000", True),
        (ri, "READ_TIMEOUT_MS = 60_000", True),
        (wm, "WorkspaceBusybox.hasFarm", False),
    ]
    bad = 0
    for path, needle, want in checks:
        with open(path, encoding="utf-8") as f:
            present = needle in f.read()
        if present != want:
            log("CHECK FAIL " + os.path.basename(path) + " :: " + needle + " expect=" + str(want))
            bad += 1
        else:
            log("CHECK OK " + needle)
    if bad:
        fail("verify failed, bad=" + str(bad))


def main():
    patch_shell_runner()
    patch_installer()
    patch_manager()
    verify()
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
