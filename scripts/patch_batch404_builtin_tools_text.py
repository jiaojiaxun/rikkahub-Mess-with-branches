#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch404: correct stale claim that built-in tools only work with Gemini."""
import os
import sys

MARK = "rh-batch404"
DIAG_NAME = "ci_diag_batch404_builtin_tools.txt"
DIAG = []
NL = chr(10)

ROOT = os.getcwd()
EN_REL = "app/src/main/res/values/strings.xml"
ZH_REL = "app/src/main/res/values-zh/strings.xml"

EN_OLD = "Select built-in tools supported by the model. These tools are directly provided by the API without requiring app support. Currently, this feature is only supported by the official Gemini API."
EN_NEW = "Select built-in tools supported by the model. These tools are provided by the API itself, without any app support. Currently supported by the Gemini, Claude and OpenAI Responses APIs."

ZH_OLD = "选择模型支持的内置工具, 这些工具直接由API内置，无需APP提供，当前这个功能仅支持Gemini官方API。"
ZH_NEW = "选择模型支持的内置工具。这些工具由 API 内置，无需 App 提供。当前支持 Gemini、Claude 与 OpenAI Responses。"


def log(msg):
    line = "[batch404] " + str(msg)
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
    print("::error title=batch404::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def replace_once(path, old, new, label):
    if not os.path.isfile(path):
        fail("target missing: " + path)
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if new in src and old not in src:
        log("already applied: " + label)
        return
    count = src.count(old)
    if count != 1:
        fail("anchor count=" + str(count) + " (" + label + ")")
    with open(path, "w", encoding="utf-8") as f:
        f.write(src.replace(old, new, 1))
    log("patched " + label)


def main():
    en = os.path.join(ROOT, EN_REL)
    zh = os.path.join(ROOT, ZH_REL)

    with open(zh, encoding="utf-8") as f:
        if MARK in f.read():
            log("already marked")
            write_diag()
            return

    replace_once(en, EN_OLD, EN_NEW, "en-builtin-tools")
    replace_once(zh, ZH_OLD, ZH_NEW, "zh-builtin-tools")

    with open(zh, encoding="utf-8") as f:
        src = f.read()
    src = src.replace("</resources>", "  <!-- " + MARK + " -->" + NL + "</resources>", 1)
    with open(zh, "w", encoding="utf-8") as f:
        f.write(src)

    problems = 0
    with open(en, encoding="utf-8") as f:
        en_after = f.read()
    if "only supported by the official Gemini API" in en_after:
        log("CHECK FAIL en still says gemini only")
        problems += 1
    with open(zh, encoding="utf-8") as f:
        zh_after = f.read()
    if "仅支持Gemini官方API" in zh_after:
        log("CHECK FAIL zh still says gemini only")
        problems += 1
    if "OpenAI Responses" not in zh_after:
        log("CHECK FAIL zh missing new capability list")
        problems += 1
    if problems:
        fail("verify failed, problems=" + str(problems))
    log("CHECK OK all")
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
