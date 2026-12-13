#!/usr/bin/env python3
"""batch415: restore the missing string/title_activity_safe_mode.

AndroidManifest.xml registers .ui.activity.SafeModeActivity with
android:label="@string/title_activity_safe_mode", but neither
res/values/strings.xml nor res/values-zh/strings.xml declares it, so AAPT
fails :app:processReleaseResources for both the debug and release variants.
This is what kept every build red since the activity was added: run715 still
reports "AAPT: error: resource string/title_activity_safe_mode ... not found".

Idempotent: an existing entry is left untouched.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(os.path.dirname(ROOT), "app", "src", "main", "res")
TARGETS = [("values", "Safe mode"), ("values-zh", "安全模式")]


def patch(folder, text):
    path = os.path.join(RES, folder, "strings.xml")
    if not os.path.isfile(path):
        print("[batch415] MISS %s" % path)
        return False
    src = io.open(path, encoding="utf-8").read()
    if "title_activity_safe_mode" in src:
        print("[batch415] already present: %s" % folder)
        return True
    if "</resources>" not in src:
        print("[batch415] FAIL no closing tag in %s" % folder)
        return False
    entry = '    <string name="title_activity_safe_mode">%s</string>\n</resources>' % text
    io.open(path, "w", encoding="utf-8").write(src.replace("</resources>", entry, 1))
    print("[batch415] added to %s" % folder)
    return True


ok = True
for name, value in TARGETS:
    ok = patch(name, value) and ok
print("[batch415] RESULT: %s" % ("OK" if ok else "FAIL"))
sys.exit(0 if ok else 2)
