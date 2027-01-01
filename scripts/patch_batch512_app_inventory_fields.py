#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh512: 给 app_inventory 补两个诚实字段，并把一个注解挪到更稳的位置。

三条改动，全部只动 AppInventoryTool.kt：

1. list_apps / list_packages 原来只返回 returned=截断后的条数，模型看到 60 条
   就会以为"就装了 60 个应用"。现在分开返回 total_matched（过滤后总数）和
   truncated（是否被 limit 截断），并且列表体与计数字段同源（都用 take 后的列表）。

2. getPackageInfo 上的 @Suppress("DEPRECATION") 原来贴在 lambda 内的语句上，
   改成贴在局部 val 声明上——语义一样，但注解落点是语言规范里明确允许的位置。

锚点唯一性不足时直接 ::error 退出（不写文件），保证不会把源码改坏。
"""

import io
import os
import sys

ROOT = os.getcwd()
TOOL_PATH = 'app/src/main/java/me/rerere/rikkahub/data/ai/tools/local/AppInventoryTool.kt'
NL = chr(10)

OLD_APPS = '''                "list_apps" -> {
                    val entries = rhLaunchEntries(context)
                        .filter { includeSystem || !it.system }
                        .filter {
                            query.isBlank() ||
                                it.label.contains(query, ignoreCase = true) ||
                                it.packageName.contains(query, ignoreCase = true)
                        }
                        .take(limit)
                    buildJsonObject {
                        put("action", "list_apps")
                        put("returned", entries.size)
                        put("include_system", includeSystem)'''

NEW_APPS = '''                "list_apps" -> {
                    val matched = rhLaunchEntries(context)
                        .filter { includeSystem || !it.system }
                        .filter {
                            query.isBlank() ||
                                it.label.contains(query, ignoreCase = true) ||
                                it.packageName.contains(query, ignoreCase = true)
                        }
                    val entries = matched.take(limit)
                    buildJsonObject {
                        put("action", "list_apps")
                        put("total_matched", matched.size)
                        put("returned", entries.size)
                        put("truncated", matched.size > entries.size)
                        put("include_system", includeSystem)'''

OLD_PKGS = '''                        .sortedBy { it.second.lowercase() }
                        .take(limit)
                    buildJsonObject {
                        put("action", "list_packages")
                        put("returned", rows.size)
                        put(
                            "packages",
                            buildJsonArray {
                                rows.forEach { row ->'''

NEW_PKGS = '''                        .sortedBy { it.second.lowercase() }
                    val trimmed = rows.take(limit)
                    buildJsonObject {
                        put("action", "list_packages")
                        put("total_matched", rows.size)
                        put("returned", trimmed.size)
                        put("truncated", rows.size > trimmed.size)
                        put(
                            "packages",
                            buildJsonArray {
                                trimmed.forEach { row ->'''

OLD_SUPPRESS = '''                        val activities = runCatching {
                            @Suppress("DEPRECATION")
                            pm.getPackageInfo(target, PackageManager.GET_ACTIVITIES).activities
                        }.getOrNull() ?: emptyArray()'''

NEW_SUPPRESS = '''                        @Suppress("DEPRECATION")
                        val packageInfo = runCatching {
                            pm.getPackageInfo(target, PackageManager.GET_ACTIVITIES)
                        }.getOrNull()
                        val activities = packageInfo?.activities ?: emptyArray()'''


def fail(msg):
    print('::error title=rh512::' + msg)
    sys.exit(0)


def main():
    path = os.path.join(ROOT, TOOL_PATH)
    if not os.path.exists(path):
        fail('missing ' + TOOL_PATH + '（rh511 没应用上）')
        return
    text = io.open(path, encoding='utf-8').read()
    if 'rh512' in text:
        print('SKIP rh512 (already applied)')
        sys.exit(0)

    for old, new, label in (
        (OLD_APPS, NEW_APPS, 'list_apps totals'),
        (OLD_PKGS, NEW_PKGS, 'list_packages totals'),
        (OLD_SUPPRESS, NEW_SUPPRESS, 'suppress placement'),
    ):
        count = text.count(old)
        if count != 1:
            fail(label + ' anchor count=' + str(count))
            return
        text = text.replace(old, new, 1)
        print('rh512: patched ' + label)

    # 记账用：文件头注释加一行 rh512，既是幂等标记也是变更痕迹。
    marker_old = ' * launch（点开应用或具体 Activity）。'
    marker_new = marker_old + NL + ' * rh512: 清单返回 total_matched / truncated，避免"只装了 60 个"的误判。'
    if text.count(marker_old) == 1:
        text = text.replace(marker_old, marker_new, 1)
    io.open(path, 'w', encoding='utf-8').write(text)
    print('rh512: done')


main()
