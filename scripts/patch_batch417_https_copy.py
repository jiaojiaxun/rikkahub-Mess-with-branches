#!/usr/bin/env python3
"""batch417: the request-log copy claims HTTP but the interceptor logs HTTPS too.

RequestLoggingInterceptor is a plain OkHttp interceptor with no scheme filter:

    url = request.url.toString()
    tag = "HTTP"

so every request is recorded regardless of scheme, while the UI said
"查看 HTTP 请求日志" / "View HTTP request logs" and each log row was tagged
"HTTP". A user reading that would reasonably conclude HTTPS traffic is not
captured.

Fix the copy and the tag so the label matches behaviour:
  - zh desc -> 查看网络请求日志（HTTP / HTTPS）
  - en desc -> View network request logs (HTTP & HTTPS)
  - tag     -> HTTP(S)

Idempotent. Exit code 2 on failure (exit(0) would be rewritten by CI's
warn-only sed).
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(os.path.dirname(ROOT), "app", "src", "main", "res")
INTERCEPTOR = os.path.join(
    os.path.dirname(ROOT), "app", "src", "main", "java", "me", "rerere",
    "rikkahub", "data", "ai", "RequestLoggingInterceptor.kt")

failures = []


def swap(path, pairs):
    if not os.path.isfile(path):
        failures.append("missing " + path)
        return
    src = io.open(path, encoding="utf-8").read()
    original = src
    for old, new in pairs:
        if new in src:
            continue
        if old not in src:
            failures.append("anchor missing: " + old)
            continue
        src = src.replace(old, new)
    if src != original:
        io.open(path, "w", encoding="utf-8").write(src)
        print("[batch417] patched " + path)
    else:
        print("[batch417] no change " + path)


swap(os.path.join(RES, "values-zh", "strings.xml"), [
    ("<string name=\"setting_page_request_logs_desc\">查看 HTTP 请求日志</string>",
     "<string name=\"setting_page_request_logs_desc\">查看网络请求日志（HTTP / HTTPS）</string>"),
])

swap(os.path.join(RES, "values", "strings.xml"), [
    ("<string name=\"setting_page_request_logs_desc\">View HTTP request logs</string>",
     "<string name=\"setting_page_request_logs_desc\">View network request logs (HTTP &amp; HTTPS)</string>"),
])

if os.path.isfile(INTERCEPTOR):
    src = io.open(INTERCEPTOR, encoding="utf-8").read()
    if 'tag = "HTTP(S)"' in src:
        print("[batch417] interceptor already patched")
    else:
        count = src.count('tag = "HTTP"')
        if count != 2:
            failures.append("expected 2 tag literals, found %d" % count)
        else:
            io.open(INTERCEPTOR, "w", encoding="utf-8").write(
                src.replace('tag = "HTTP"', 'tag = "HTTP(S)"'))
            print("[batch417] interceptor patched (2 tags)")
else:
    failures.append("interceptor missing")

if failures:
    print("[batch417] FAIL: " + "; ".join(failures))
    sys.exit(2)
print("[batch417] RESULT: OK")
