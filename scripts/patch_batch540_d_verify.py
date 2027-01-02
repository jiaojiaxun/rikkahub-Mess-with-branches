# -*- coding: utf-8 -*-
# rh540-d（6/6）：把 540 的 4 条验包标记追加进 verify_apk_markers.py。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
VERIFY = os.path.join(ROOT, "scripts/verify_apk_markers.py")




def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def index_of(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    return -1


def block(text):
    return text.split(NL)


MARKERS = [
    "    # rh540: 同步助手手动化 / 过期清理 / 云端拉回",
    "    ('sync assistant manual only', 'rhSync540-manual'),",
    "    ('remote ops prune old packages', 'rhSync540-prune'),",
    "    ('remote ops pull newer ops', 'rhSync540-pull'),",
    "    ('remote ops conversation merge', 'rhSync540-merge'),",
]


def main():
    text = read(VERIFY)
    if "rhSync540" in text:
        print("rh540-d: 验包标记已在")
        return 0
    lines = text.split(NL)
    start = -1
    for i, line in enumerate(lines):
        if line.startswith("MARKERS = ["):
            start = i
            break
    if start < 0:
        print("rh540-d: 找不到 MARKERS")
        return 1
    end = start
    while end + 1 < len(lines) and lines[end].strip() != "]":
        end += 1
    lines = lines[:end] + MARKERS + lines[end:]
    write(VERIFY, NL.join(lines))
    print("rh540-d: 验包标记已追加 4 条")
    return 0

if __name__ == "__main__":
    sys.exit(main())
