#!/usr/bin/env python3
# rhOps477: 把两个常见但归不进四类的改动单独归类。
# - 自定义主题编辑（customThemes）：用户说"切换主题"时，改主题配色/背景也算主题操作。
# - 模型服务配置（providers）：加/删提供方、换 API Key、改 baseUrl 都会走到这里；
#   detail 只写条数，不写 key 内容。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

EDITS = [
    (
        "        val out = ArrayList<Pair<String, String>>(4)",
        "        val out = ArrayList<Pair<String, String>>(6)",
    ),
    (
        "        if (before.themeId != after.themeId) out.add(\"theme\" to (\"切换主题 → \" + after.themeId))",
        "        if (before.themeId != after.themeId) out.add(\"theme\" to (\"切换主题 → \" + after.themeId))\n"
        "        // rhOps477: 自定义主题的配色/背景编辑也算主题操作\n"
        "        if (before.customThemes != after.customThemes) {\n"
        "            out.add(\"theme\" to (\"编辑自定义主题（\" + after.customThemes.size + \" 个）\"))\n"
        "        }\n"
        "        // rhOps477: 模型服务配置只记条数，不落 key / baseUrl\n"
        "        if (before.providers != after.providers) {\n"
        "            out.add(\"provider\" to (\"修改模型服务配置（\" + after.providers.size + \" 个）\"))\n"
        "        }",
    ),
]

full = os.path.join(ROOT, JOURNAL)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "rhOps477" in text:
    print("SKIP " + JOURNAL)
else:
    for old, new in EDITS:
        if old not in text:
            print("ABORT anchor missing: " + repr(old[:60]))
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + JOURNAL)
print("RESULT:OK rhOps477")
