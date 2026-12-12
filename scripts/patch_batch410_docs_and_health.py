#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch410: make silent patch failures visible + document the batch scripts.

The sed 'exit(1) -> exit(0)' step keeps the patch chain alive, but it also hid a real
anchor drift (batch407 never wired the backup UI) for hours. This script keeps the
warn-only policy and adds an explicit failure ledger so a broken anchor always shows
up as a red annotation and in .patch_failures.txt.
It also generates scripts/README-batches.md so 415 scripts stop being a black box.
"""
import os
import re
import glob
import sys

NL = chr(10)
MARK = "rh-batch410"
WF = ".github/workflows/build-apk.yml"
Q = chr(34)

OLD_FAIL = (
    "                echo " + Q + "::error title=Patch failed: $f::$msg" + Q + NL
    + "                exit 1"
)
NEW_FAIL = (
    "                echo " + Q + "::error title=Patch failed: $f::$msg" + Q + NL
    + "                echo " + Q + "$f" + Q + " >> .patch_failures.txt"
)

OLD_TAIL = (
    "              tail -n 2 .patch_out.log || true" + NL
    + "            fi" + NL
    + "          done"
)
NEW_TAIL = (
    "              tail -n 2 .patch_out.log || true" + NL
    + "            fi" + NL
    + "          done" + NL
    + "          if [ -s .patch_failures.txt ]; then" + NL
    + "            echo " + Q + "::error title=PatchHealth::anchors failed: $(paste -sd' ' .patch_failures.txt)" + Q + NL
    + "            cat .patch_failures.txt" + NL
    + "          else" + NL
    + "            echo " + Q + "::notice title=PatchHealth::all patch scripts applied" + Q + NL
    + "          fi"
)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def describe(path):
    try:
        head = read(path).split(NL)[:14]
    except OSError:
        return ""
    for line in head:
        s = line.strip()
        if s.startswith(Q * 3) and len(s) > 6:
            return s[3:].strip()
    for i, line in enumerate(head):
        if line.strip().startswith(Q * 3):
            for nxt in head[i + 1:]:
                if nxt.strip():
                    return nxt.strip()
    return ""


def batch_no(path):
    m = re.search("patch_batch([0-9]+)", path)
    return int(m.group(1)) if m else 9999


def build_readme():
    files = sorted(glob.glob("scripts/patch_batch*.py"), key=batch_no)
    lines = [
        "# 补丁脚本索引",
        "",
        "> 本文件由 `patch_batch410_docs_and_health.py` 生成，请勿手改。",
        "> 每个脚本都是锚点式、幂等的；CI 按编号从小到大依次执行（`sort -V`）。",
        "",
        "执行策略：`build-apk.yml` 先把脚本里的 `exit(1)` 改写成 `exit(0)`（warn-only），",
        "再由 batch410 引入的 `.patch_failures.txt` 记录任何锚点失配，",
        "并以 `::error title=PatchHealth::` 的形式在构建页面上暴露，不会静默吞掉。",
        "",
        "| 编号 | 脚本 | 说明 |",
        "|---|---|---|",
    ]
    for p in files:
        n = batch_no(p)
        d = describe(p).replace("|", "/")
        lines.append("| " + str(n) + " | `" + os.path.basename(p) + "` | " + d + " |")
    lines.append("")
    write("scripts/README-batches.md", NL.join(lines) + NL)
    return len(files)


def patch_workflow():
    if not os.path.isfile(WF):
        return "workflow missing"
    wf = read(WF)
    if MARK in wf:
        return "already applied"
    if OLD_FAIL not in wf:
        return "FAIL fail-anchor"
    wf = wf.replace(OLD_FAIL, NEW_FAIL, 1)
    if OLD_TAIL not in wf:
        return "FAIL tail-anchor"
    wf = wf.replace(OLD_TAIL, NEW_TAIL, 1)
    wf = wf.replace("name: Build APK (dual-mode chat)", "name: Build APK (dual-mode chat)  # " + MARK, 1)
    write(WF, wf)
    return "ok"


def main():
    count = build_readme()
    print("[batch410] README-batches.md lists " + str(count) + " scripts")
    result = patch_workflow()
    print("[batch410] workflow: " + result)
    if result.startswith("FAIL"):
        print("::error title=batch410::FAIL " + result)
        sys.exit(0)
    problems = 0
    wf = read(WF)
    if ".patch_failures.txt" not in wf:
        print("[batch410] CHECK FAIL ledger missing")
        problems += 1
    if "PatchHealth" not in wf:
        print("[batch410] CHECK FAIL health annotation missing")
        problems += 1
    if not os.path.isfile("scripts/README-batches.md"):
        print("[batch410] CHECK FAIL readme missing")
        problems += 1
    if problems:
        print("::error title=batch410::FAIL verify problems=" + str(problems))
        sys.exit(0)
    print("[batch410] CHECK OK all")
    print("[batch410] DONE")


if __name__ == "__main__":
    main()
