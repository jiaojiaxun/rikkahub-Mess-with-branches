#!/usr/bin/env python3
"""batch418: the Traditional Chinese request-log copy has the same HTTP bug.

batch417 fixed 简体 ("查看网络请求日志（HTTP / HTTPS）") but missed
values-zh-rTW, which still says 「檢視 HTTP 要求記錄」 while the interceptor
records both schemes. zh-rTW survives the locale filter of batch301, so
Traditional users still read the wrong claim.

Idempotent. Exit code 2 on failure.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(os.path.dirname(ROOT), "app", "src", "main", "res",
                    "values-zh-rTW", "strings.xml")
OLD = '<string name="setting_page_request_logs_desc">檢視 HTTP 要求記錄</string>'
NEW = '<string name="setting_page_request_logs_desc">檢視網路要求記錄（HTTP / HTTPS）</string>'

if not os.path.isfile(PATH):
    print("[batch418] MISS " + PATH)
    sys.exit(2)

src = io.open(PATH, encoding="utf-8").read()
if NEW in src:
    print("[batch418] already patched")
elif OLD in src:
    io.open(PATH, "w", encoding="utf-8").write(src.replace(OLD, NEW, 1))
    print("[batch418] patched zh-rTW")
else:
    print("[batch418] FAIL anchor missing")
    sys.exit(2)
print("[batch418] RESULT: OK")
