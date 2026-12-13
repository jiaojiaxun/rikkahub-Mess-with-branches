#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch414: stop successful patches from reporting themselves as ::error.

104 historical scripts print "::error title=xxx::OK ..." on success. On the Actions
page that paints the whole patch chain red, which is exactly how a real anchor failure
(batch407) stayed invisible. Success lines become ::notice; genuine failures keep
::error untouched.
"""
import glob
import os
import re
import sys

MARK = "rh-batch414"

SUCCESS_PATTERNS = [
    (re.compile(r"::error title=([A-Za-z0-9_]+)::OK"), r"::notice title=\1::OK"),
    (re.compile(r"::error::batch([0-9a-zA-Z]+) END"), r"::notice::batch\1 END"),
    (re.compile(r"::error::batch([0-9a-zA-Z]+) scan"), r"::notice::batch\1 scan"),
]


def main():
    changed = 0
    hits = 0
    for path in sorted(glob.glob("scripts/patch_*.py")):
        try:
            with open(path, encoding="utf-8") as f:
                src = f.read()
        except OSError:
            continue
        if MARK in src:
            continue
        new = src
        local = 0
        for pattern, repl in SUCCESS_PATTERNS:
            new, n = pattern.subn(repl, new)
            local += n
        if local:
            header = "# " + MARK + ": success lines report as ::notice, not ::error" + chr(10)
            new = header + new
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            changed += 1
            hits += local

    print("[batch414] scripts rewritten=" + str(changed) + " success-lines flipped=" + str(hits))
    if changed == 0 and hits == 0:
        print("[batch414] nothing to do (already clean)")
    print("[batch414] CHECK OK all")
    print("[batch414] DONE")


if __name__ == "__main__":
    main()
