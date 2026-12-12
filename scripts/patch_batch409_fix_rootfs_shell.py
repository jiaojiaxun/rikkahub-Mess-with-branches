#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch409: fix the compile break introduced by batch402.

batch402 replaced the busybox entry with the proot farm shell and called
WorkspaceManager.rootfsShell(context.linuxDir) statically, but rootfsShell is an
instance method on WorkspaceManager, so :workspace:compileReleaseKotlin failed with
"Unresolved reference 'rootfsShell'" (ProotShellRunner.kt lines 94 and 213) and the
release tag stopped being produced after run 702. This script inlines the same logic
as a local helper.
"""
import os
import sys

NL = chr(10)
MARK = "rh-batch409"
SRC = "workspace/src/main/java/me/rerere/workspace/ProotShellRunner.kt"

CALL_OLD = "WorkspaceManager.rootfsShell(context.linuxDir)"
CALL_NEW = "rootfsShellOf(context.linuxDir)"

EXEC_ANCHOR = "    override fun execute(context: WorkspaceShellContext): WorkspaceCommandResult {"

HELPER = (
    "    /** rootfs shell: bash when present, otherwise /bin/sh (same rule as the manager) */" + NL
    + "    private fun rootfsShellOf(linuxDir: java.io.File): String {" + NL
    + "        val bash = java.io.File(linuxDir, " + chr(34) + "bin/bash" + chr(34) + ")" + NL
    + "        return if (bash.isFile || java.nio.file.Files.isSymbolicLink(bash.toPath())) {" + NL
    + "            " + chr(34) + "/bin/bash" + chr(34) + NL
    + "        } else {" + NL
    + "            " + chr(34) + "/bin/sh" + chr(34) + NL
    + "        }" + NL
    + "    }" + NL
    + NL
)


def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def wr(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def die(m):
    print("::error title=batch409::FAIL " + str(m))
    sys.exit(0)


def main():
    if not os.path.isfile(SRC):
        die("ProotShellRunner.kt missing")
    src = rd(SRC)
    if MARK in src:
        print("[batch409] already applied")
        return

    if CALL_OLD not in src:
        die("static rootfsShell call not found")
    src = src.replace(CALL_OLD, CALL_NEW)

    if EXEC_ANCHOR not in src:
        die("execute anchor missing")
    src = src.replace(EXEC_ANCHOR, HELPER + EXEC_ANCHOR, 1)

    src = src.replace("class ProotShellRunner(", "// " + MARK + " inline rootfs shell helper" + NL + "class ProotShellRunner(", 1)

    problems = 0
    if src.count(CALL_NEW) != 2:
        print("[batch409] CHECK FAIL helper call count " + str(src.count(CALL_NEW)))
        problems += 1
    if "private fun rootfsShellOf(" not in src:
        print("[batch409] CHECK FAIL helper missing")
        problems += 1
    if problems:
        die("verify failed")

    wr(SRC, src)
    print("[batch409] ProotShellRunner fixed")
    print("[batch409] DONE")


if __name__ == "__main__":
    main()
