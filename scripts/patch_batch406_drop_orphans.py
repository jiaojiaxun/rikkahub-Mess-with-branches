#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch406: drop unreferenced string resources across all locales.

Orphan set is computed at runtime so later batches never get clobbered.
No backslashes anywhere in this file (keeps JSON transport lossless).
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

MARK = "rh-batch406"
DIAG_NAME = "ci_diag_batch406_orphans.txt"
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()
JAVA_DIR = "app/src/main/java"
RES_DIR = "app/src/main/res"
FILES = [
    "app/src/main/res/values/strings.xml",
    "app/src/main/res/values-zh/strings.xml",
    "app/src/main/res/values-zh-rTW/strings.xml",
]
MIN_EXPECT = 40
MAX_EXPECT = 260

DIAG = []


def log(msg):
    line = "[batch406] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write(NL.join(DIAG) + NL)
    except OSError:
        pass


def read(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def collect_keys(text):
    return set(re.findall("<string name=" + Q + "([^" + Q + "]+)" + Q, text))


def collect_used():
    used = set()
    for dirpath, dirs, files in os.walk(JAVA_DIR):
        for fn in files:
            if not fn.endswith(".kt"):
                continue
            content = read(os.path.join(dirpath, fn)) or ""
            used.update(re.findall("R[.]string[.]([A-Za-z0-9_]+)", content))
    for dirpath, dirs, files in os.walk(RES_DIR):
        for fn in files:
            if not fn.endswith(".xml"):
                continue
            if "values" in dirpath and fn == "strings.xml":
                continue
            content = read(os.path.join(dirpath, fn)) or ""
            used.update(re.findall("@string/([A-Za-z0-9_]+)", content))
    return used


def main():
    zh_path = os.path.join(ROOT, FILES[1])
    zh_text = read(zh_path)
    if zh_text is None:
        log("FATAL: no zh strings")
        write_diag()
        sys.exit(1)
    if MARK in zh_text:
        log("already applied")
        write_diag()
        return

    zh_keys = collect_keys(zh_text)
    used = collect_used()
    orphans = sorted(zh_keys - used)
    log("zh keys=" + str(len(zh_keys)) + " referenced=" + str(len(used)) + " orphans=" + str(len(orphans)))

    if len(orphans) < MIN_EXPECT or len(orphans) > MAX_EXPECT:
        log("FATAL: orphan count outside expected range, abort to avoid mass deletion")
        write_diag()
        sys.exit(1)

    total = 0
    for rel in FILES:
        path = os.path.join(ROOT, rel)
        text = read(path)
        if text is None:
            log("skip missing " + rel)
            continue
        removed = 0
        for name in orphans:
            pat = re.compile(
                "[ ]*<string name=" + Q + name + Q + "[^>]*?(?:/>|>.*?</string>)[ ]*" + NL,
                re.S,
            )
            new, n = pat.subn("", text, count=1)
            if n:
                text = new
                removed += 1
        write(path, text)
        log(rel + " removed=" + str(removed))
        total += removed

    zh_after = read(zh_path) or ""
    zh_after = zh_after.replace("</resources>", "  <!-- " + MARK + " -->" + NL + "</resources>", 1)
    write(zh_path, zh_after)

    problems = 0
    for rel in FILES:
        t = read(os.path.join(ROOT, rel))
        if t is None:
            continue
        try:
            ET.fromstring(t.encode("utf-8"))
        except Exception as exc:
            log("CHECK FAIL invalid xml " + rel + ": " + str(exc))
            problems += 1
        left = sum(1 for n in orphans if "<string name=" + Q + n + Q in t)
        if left:
            log("WARN still present in " + rel + ": " + str(left))

    remaining = orphans and (set(orphans) & collect_keys(read(zh_path) or ""))
    if remaining:
        log("CHECK FAIL still in zh: " + str(len(remaining)))
        problems += 1

    if total == 0:
        log("CHECK FAIL nothing removed")
        problems += 1
    if problems:
        log("FAILED")
        write_diag()
        sys.exit(1)
    log("CHECK OK total_removed=" + str(total))
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
