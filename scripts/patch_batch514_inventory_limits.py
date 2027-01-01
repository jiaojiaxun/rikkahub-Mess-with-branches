#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh514: 让 list_activities 也受 limit 约束，并把"总数 / 返回数 / 是否截断"说清楚。

为什么值得改：一个大应用（微信、淘宝）自己就有两三百个 Activity，全量吐给模型是几万
字符，白烧上下文；而工具说明里写着 limit 控制返回条数，实际只有 list_apps / 
list_packages 听话，list_activities 一条不落——说明和实现对不上，属于会误导模型的那种
不一致。改完三个列表口径统一：都返回 total/returned/truncated。
"""

import io
import os
import sys

ROOT = os.getcwd()
TOOL_PATH = 'app/src/main/java/me/rerere/rikkahub/data/ai/tools/local/AppInventoryTool.kt'

OLD = '''                        val activities = packageInfo?.activities ?: emptyArray()
                        buildJsonObject {
                            put("action", "list_activities")
                            put("package_name", target)
                            put("activity_count", activities.size)'''

NEW = '''                        val allActivities = packageInfo?.activities ?: emptyArray()
                        val activities = allActivities.take(limit)
                        buildJsonObject {
                            put("action", "list_activities")
                            put("package_name", target)
                            put("activity_count", allActivities.size)
                            put("returned", activities.size)
                            put("truncated", allActivities.size > activities.size)'''

OLD_DESC = '''        query 支持按应用名或包名模糊过滤；limit 控制返回条数。'''
NEW_DESC = '''        query 支持按应用名或包名模糊过滤；limit 控制每个列表返回条数（默认 60）。
        每个列表都会给 total_matched / returned / truncated，被截断时不要当成"只有这么多"。'''


def fail(msg):
    print('::error title=rh514::' + msg)
    sys.exit(0)


def main():
    path = os.path.join(ROOT, TOOL_PATH)
    if not os.path.exists(path):
        fail('missing ' + TOOL_PATH)
        return
    text = io.open(path, encoding='utf-8').read()
    if 'rh514' in text:
        print('SKIP rh514 (already applied)')
        sys.exit(0)

    for old, new, label in (
        (OLD, NEW, 'activities limit'),
        (OLD_DESC, NEW_DESC, 'description honesty'),
    ):
        count = text.count(old)
        if count != 1:
            fail(label + ' anchor count=' + str(count))
            return
        text = text.replace(old, new, 1)
        print('rh514: patched ' + label)

    marker_old = ' * rh512: 清单返回 total_matched / truncated，避免"只装了 60 个"的误判。'
    if text.count(marker_old) == 1:
        text = text.replace(
            marker_old,
            ' * rh514: 三个列表口径统一——total / returned / truncated，且都听 limit 的。' + chr(10) + marker_old,
            1,
        )
    io.open(path, 'w', encoding='utf-8').write(text)
    print('rh514: done')


main()
