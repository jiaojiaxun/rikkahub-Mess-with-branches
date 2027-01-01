#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh511: 应用清单 / Activity 清单 / 启动 三合一的本地工具 app_inventory。

需求原话：「AI 可以调动起所安装手机里面的应用程序以及所有活动列表」。

现状：仓库已经有 app_control，但那是"改 RikkaHub 自己的设置"的网关，跟手机里装了
什么应用、每个应用有哪些页面无关。也有 get_app_usage（使用时长），但那是统计，不是清单。

这一批加一个本地工具，落在 data/ai/tools/local/AppInventoryTool.kt，四个动作：
  list_apps       —— 有桌面图标、能点开的应用（默认不含系统应用）
  list_packages   —— 全部已安装包，含没有启动入口的，标出 has_launcher
  list_activities —— 指定包的 Activity 全表：名字、是否导出、是否启用、是否有图标、权限
  launch          —— 点开某个应用或某个具体 Activity

要不要 Shizuku：这一批不需要。清单里 QUERY_ALL_PACKAGES 早就声明了、queries 里也有
MAIN/LAUNCHER，PackageManager 本身就能列全量包与 Activity；启动用 startActivity 即可
（进程里有可见界面时不受后台启动限制）。Shizuku 只在要做"启动非导出组件、批量杀进程、
冻结应用"时才值得引入，那需要额外依赖和用户装 Shizuku，这一批不掺。

权限设计：
  - 读清单默认不需要审批（和 list-installed-apps 一样属于低风险读）。
  - launch 有副作用（会把界面切走），由工具自己的 needsApproval 按 action 判断，
    不塞进 ToolApprovalDefaults.ALWAYS_ASK，否则连"列一下装了什么"都要点允许。
"""

import io
import os
import sys

ROOT = os.getcwd()
NL = chr(10)

TOOL_PATH = 'app/src/main/java/me/rerere/rikkahub/data/ai/tools/local/AppInventoryTool.kt'
LOCAL_TOOLS = 'app/src/main/java/me/rerere/rikkahub/data/ai/tools/LocalTools.kt'
CHAT_SERVICE = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
PERM_CENTER = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhPermissionCenter.kt'
TOOL_PAGE = 'app/src/main/java/me/rerere/rikkahub/ui/pages/assistant/detail/AssistantLocalToolPage.kt'
MARKERS = 'scripts/verify_apk_markers.py'
INDEX = 'scripts/README-batches.md'

TOOL_CODE = '''/*
 * 橘瓣 OrangeChat
 * 衍生自 RikkaHub (https://github.com/rikkahub/rikkahub)，原作者 RE
 * 本项目基于 GNU AGPL v3 开源，详见根目录 LICENSE 文件
 */

package me.rerere.rikkahub.data.ai.tools.local

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import me.rerere.ai.core.InputSchema
import me.rerere.ai.core.Tool
import me.rerere.ai.ui.UIMessagePart

/**
 * rh511: 应用清单工具。
 *
 * 让模型看得见手机里装了什么、每个应用有哪些页面，并能替你点开。四个动作：
 * list_apps（有桌面入口的应用）、list_packages（全部包）、list_activities（某包的 Activity 全表）、
 * launch（点开应用或具体 Activity）。
 *
 * 只读动作不需要审批；launch 会把界面切走，所以按 action 单独要求审批。
 */
private data class AppLaunchEntry(
    val packageName: String,
    val activityName: String,
    val label: String,
    val system: Boolean,
)

/** 有 MAIN/LAUNCHER 入口的应用。Android 11+ 的包可见性由清单里的 QUERY_ALL_PACKAGES 与 queries 保证。 */
private fun rhLaunchEntries(context: Context): List<AppLaunchEntry> {
    val pm = context.packageManager
    val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
    val resolved = runCatching { pm.queryIntentActivities(intent, 0) }.getOrDefault(emptyList())
    return resolved.map { info ->
        val activityInfo = info.activityInfo
        val appFlags = activityInfo.applicationInfo?.flags ?: 0
        AppLaunchEntry(
            packageName = activityInfo.packageName,
            activityName = activityInfo.name,
            label = runCatching { info.loadLabel(pm).toString() }
                .getOrDefault(activityInfo.packageName),
            system = (appFlags and ApplicationInfo.FLAG_SYSTEM) != 0,
        )
    }.sortedBy { it.label.lowercase() }
}

private fun rhComponentOf(pkg: String, raw: String): ComponentName {
    val pkgPart = if (raw.contains("/")) raw.substringBefore("/") else pkg
    val clsPart = if (raw.contains("/")) raw.substringAfter("/") else raw
    val fullClass = if (clsPart.startsWith(".")) pkgPart + clsPart else clsPart
    return ComponentName(pkgPart, fullClass)
}

fun createAppInventoryTool(context: Context): Tool = Tool(
    name = "app_inventory",
    description = """
        查看手机里安装了哪些应用、每个应用有哪些页面（Activity），并可以点开它们。
        action=list_apps：有桌面入口、能点开的应用（默认不含系统应用，可用 include_system 打开）；
        action=list_packages：全部已安装包，含没有启动入口的，用 has_launcher 区分；
        action=list_activities：指定 package_name，返回该包 Activity 全表（名字、是否导出、是否启用、是否有桌面入口、所需权限）；
        action=launch：点开应用（package_name）或具体页面（component，形如 包名/.类名 或 包名/全类名）。
        query 支持按应用名或包名模糊过滤；limit 控制返回条数。
        只读动作不需要审批；launch 会把你的界面切走，所以会先问一句。
    """.trimIndent(),
    needsApproval = { args ->
        val action = runCatching {
            args.jsonObject["action"]?.jsonPrimitive?.contentOrNull
        }.getOrNull() ?: "list_apps"
        action.trim() == "launch"
    },
    // rh511: 把「始终允许」细化到动作粒度——允许过一次 launch，不会顺带把清单读取也标成已授权。
    approvalKey = { args ->
        val action = runCatching {
            args["action"]?.jsonPrimitive?.contentOrNull
        }.getOrNull()?.trim().orEmpty().ifBlank { "list_apps" }
        "app_inventory@" + action
    },
    parameters = {
        InputSchema.Obj(
            properties = buildJsonObject {
                put("type", "object")
                put(
                    "action",
                    buildJsonObject {
                        put("type", "string")
                        put(
                            "description",
                            "list_apps / list_packages / list_activities / launch",
                        )
                    },
                )
                put(
                    "query",
                    buildJsonObject {
                        put("type", "string")
                        put("description", "按应用名或包名模糊过滤")
                    },
                )
                put(
                    "package_name",
                    buildJsonObject {
                        put("type", "string")
                        put("description", "list_activities / launch 的目标包名")
                    },
                )
                put(
                    "component",
                    buildJsonObject {
                        put("type", "string")
                        put("description", "launch 可指定具体页面：包名/.类名")
                    },
                )
                put(
                    "include_system",
                    buildJsonObject {
                        put("type", "boolean")
                        put("description", "是否包含系统应用，默认 false")
                    },
                )
                put(
                    "limit",
                    buildJsonObject {
                        put("type", "integer")
                        put("description", "最多返回多少条，默认 60")
                    },
                )
            },
            required = listOf("action"),
        )
    },
    execute = { args ->
        val params = runCatching { args.jsonObject }.getOrNull() ?: JsonObject(emptyMap())
        val action = params["action"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
            .ifBlank { "list_apps" }
        val query = params["query"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
        val pkgParam = params["package_name"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
        val includeSystem = params["include_system"]?.jsonPrimitive?.booleanOrNull ?: false
        val limit = (params["limit"]?.jsonPrimitive?.intOrNull ?: 60).coerceIn(1, 500)

        val payload: JsonObject = runCatching {
            when (action) {
                "list_apps" -> {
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
                        put("include_system", includeSystem)
                        put(
                            "apps",
                            buildJsonArray {
                                entries.forEach { entry ->
                                    add(
                                        buildJsonObject {
                                            put("label", entry.label)
                                            put("package_name", entry.packageName)
                                            put("activity", entry.activityName)
                                            put("system", entry.system)
                                        },
                                    )
                                }
                            },
                        )
                    }
                }

                "list_packages" -> {
                    val pm = context.packageManager
                    val launcherPackages = rhLaunchEntries(context).map { it.packageName }.toSet()
                    val installed = runCatching { pm.getInstalledPackages(0) }
                        .getOrDefault(emptyList())
                    val rows = installed
                        .filter {
                            includeSystem ||
                                ((it.applicationInfo?.flags ?: 0) and ApplicationInfo.FLAG_SYSTEM) == 0
                        }
                        .map { pkgInfo ->
                            val label = pkgInfo.applicationInfo?.let { appInfo ->
                                runCatching { pm.getApplicationLabel(appInfo).toString() }
                                    .getOrDefault(pkgInfo.packageName)
                            } ?: pkgInfo.packageName
                            Triple(pkgInfo.packageName, label, launcherPackages.contains(pkgInfo.packageName))
                        }
                        .filter {
                            query.isBlank() ||
                                it.second.contains(query, ignoreCase = true) ||
                                it.first.contains(query, ignoreCase = true)
                        }
                        .sortedBy { it.second.lowercase() }
                        .take(limit)
                    buildJsonObject {
                        put("action", "list_packages")
                        put("returned", rows.size)
                        put(
                            "packages",
                            buildJsonArray {
                                rows.forEach { row ->
                                    add(
                                        buildJsonObject {
                                            put("label", row.second)
                                            put("package_name", row.first)
                                            put("has_launcher", row.third)
                                        },
                                    )
                                }
                            },
                        )
                    }
                }

                "list_activities" -> {
                    val pm = context.packageManager
                    val target = pkgParam.ifBlank {
                        if (query.isBlank()) {
                            ""
                        } else {
                            rhLaunchEntries(context).firstOrNull {
                                it.label.contains(query, ignoreCase = true) ||
                                    it.packageName.contains(query, ignoreCase = true)
                            }?.packageName.orEmpty()
                        }
                    }
                    if (target.isBlank()) {
                        buildJsonObject {
                            put("action", "list_activities")
                            put("error", "需要 package_name（或用 query 命中唯一应用）")
                        }
                    } else {
                        val launcherActivities = rhLaunchEntries(context)
                            .filter { it.packageName == target }
                            .map { it.activityName }
                            .toSet()
                        val activities = runCatching {
                            @Suppress("DEPRECATION")
                            pm.getPackageInfo(target, PackageManager.GET_ACTIVITIES).activities
                        }.getOrNull() ?: emptyArray()
                        buildJsonObject {
                            put("action", "list_activities")
                            put("package_name", target)
                            put("activity_count", activities.size)
                            put(
                                "activities",
                                buildJsonArray {
                                    activities.forEach { activityInfo ->
                                        add(
                                            buildJsonObject {
                                                put("name", activityInfo.name)
                                                put(
                                                    "short_name",
                                                    activityInfo.name.removePrefix(target),
                                                )
                                                put("exported", activityInfo.exported)
                                                put("enabled", activityInfo.enabled)
                                                put(
                                                    "launcher",
                                                    launcherActivities.contains(activityInfo.name),
                                                )
                                                put("permission", activityInfo.permission)
                                            },
                                        )
                                    }
                                },
                            )
                        }
                    }
                }

                "launch" -> {
                    if (pkgParam.isBlank()) {
                        buildJsonObject {
                            put("action", "launch")
                            put("error", "需要 package_name")
                        }
                    } else {
                        val rawComponent = params["component"]?.jsonPrimitive?.contentOrNull
                            ?.trim().orEmpty()
                        val component = if (rawComponent.isNotBlank()) {
                            rhComponentOf(pkgParam, rawComponent)
                        } else {
                            val entry = rhLaunchEntries(context)
                                .firstOrNull { it.packageName == pkgParam }
                                ?: throw IllegalStateException(
                                    "这个包没有可点开的入口，可以用 component 指定具体页面：" + pkgParam,
                                )
                            ComponentName(entry.packageName, entry.activityName)
                        }
                        val intent = Intent(Intent.ACTION_MAIN)
                            .setComponent(component)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        context.startActivity(intent)
                        buildJsonObject {
                            put("action", "launch")
                            put("launched", true)
                            put("component", component.flattenToString())
                        }
                    }
                }

                else -> buildJsonObject {
                    put("action", action)
                    put(
                        "error",
                        "未知 action，可用 list_apps / list_packages / list_activities / launch",
                    )
                }
            }
        }.getOrElse { error ->
            buildJsonObject {
                put("action", action)
                put("error", error.message ?: error::class.java.simpleName)
            }
        }

        listOf(UIMessagePart.Text(payload.toString()))
    },
)
'''

OPTION_OLD = '''    @Serializable @SerialName("app_version")        data object AppVersion            : LocalToolOption() // rhAppVersionGate225'''
OPTION_NEW = OPTION_OLD + NL + '''    @Serializable @SerialName("app_inventory")      data object AppInventory         : LocalToolOption() // rh511'''

BUILD_OLD = '''        if (options.contains(LocalToolOption.AppControl)) {
            tools.addAll(
                me.rerere.rikkahub.data.ai.tools.appcontrol.createAppControlTools(
                    settingsStore = settingsStore,
                )
            )
        }'''
BUILD_NEW = BUILD_OLD + NL + '''        if (options.contains(LocalToolOption.AppInventory)) { // rh511
            tools.add(me.rerere.rikkahub.data.ai.tools.local.createAppInventoryTool(context))
        }'''

# 注意：ChatService 里这一行出现两次，缩进不同（8 / 20 空格）。若锚点只写后半截，
# 8 空格锚点会把 20 空格那行也算进去（子串匹配），所以锚点一律带前导换行。
SVC_OLD_1 = NL + '''        if (assistant.localTools.contains(me.rerere.rikkahub.data.ai.tools.LocalToolOption.AppVersion)) { add(me.rerere.rikkahub.data.ai.tools.local.appVersionTool(context)) } // rhAppVersionGate225'''
SVC_NEW_1 = SVC_OLD_1 + NL + '''        if (assistant.localTools.contains(me.rerere.rikkahub.data.ai.tools.LocalToolOption.AppInventory)) { add(me.rerere.rikkahub.data.ai.tools.local.createAppInventoryTool(context)) } // rh511'''

SVC_OLD_2 = NL + '''                    if (assistant.localTools.contains(me.rerere.rikkahub.data.ai.tools.LocalToolOption.AppVersion)) { add(me.rerere.rikkahub.data.ai.tools.local.appVersionTool(context)) } // rhAppVersionGate225'''
SVC_NEW_2 = SVC_OLD_2 + NL + '''                    if (assistant.localTools.contains(me.rerere.rikkahub.data.ai.tools.LocalToolOption.AppInventory)) { add(me.rerere.rikkahub.data.ai.tools.local.createAppInventoryTool(context)) } // rh511'''

PERM_LIST_OLD = '''    LocalToolOption.AppVersion,
    LocalToolOption.SubAgents,'''
PERM_LIST_NEW = '''    LocalToolOption.AppVersion,
    LocalToolOption.AppInventory,
    LocalToolOption.SubAgents,'''

PERM_TITLE_OLD = '''    LocalToolOption.AppVersion -> "版本信息"'''
PERM_TITLE_NEW = PERM_TITLE_OLD + NL + '''    LocalToolOption.AppInventory -> "应用清单"'''

TOOL_PAGE_OLD = '''            item( // rhAppVersionSwitch225
                headlineContent = { Text("版本查看") },
                supportingContent = { Text("允许 AI 查看当前 App 版本号与 CI 构建号") },
                trailingContent = {
                    Switch(
                        checked = assistant.localTools.contains(LocalToolOption.AppVersion),
                        onCheckedChange = { toggleLocalTool(LocalToolOption.AppVersion, it) }
                    )
                }
            )'''
TOOL_PAGE_NEW = TOOL_PAGE_OLD + NL + '''            item( // rh511
                headlineContent = { Text("应用清单") },
                supportingContent = { Text("允许 AI 列出手机里的应用与各应用页面，并点开它们（点开前会先问你）") },
                trailingContent = {
                    Switch(
                        checked = assistant.localTools.contains(LocalToolOption.AppInventory),
                        onCheckedChange = { toggleLocalTool(LocalToolOption.AppInventory, it) }
                    )
                }
            )'''

MARKER_OLD = '''    ('compaction running bubble', 'rh508-compaction-bubble'),'''
MARKER_NEW = MARKER_OLD + NL + '''    ('app inventory tool', 'app_inventory'),'''

INDEX_OLD = '| 510 | `patch_batch510_compaction_guards.py` | rh510: 压缩失败不再作废整轮；摘要长度、输出预算、分块三道闸门。 |'
INDEX_NEW = INDEX_OLD + NL + '| 511 | `patch_batch511_app_inventory.py` | rh511: 新工具 app_inventory，列出应用/Activity 并能点开。 |'


def fail(msg):
    print('::error title=rh511::' + msg)
    sys.exit(0)


def replace_once(path, old, new, label):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        fail(label + ' missing file ' + path)
        return
    text = io.open(full, encoding='utf-8').read()
    count = text.count(old)
    if count != 1:
        fail(label + ' anchor count=' + str(count) + ' in ' + path)
    io.open(full, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('rh511: patched ' + path + ' :: ' + label)


def main():
    if os.path.exists(os.path.join(ROOT, TOOL_PATH)):
        text = io.open(os.path.join(ROOT, TOOL_PATH), encoding='utf-8').read()
        if 'rh511' in text:
            print('SKIP rh511 (already applied)')
            sys.exit(0)

    target = os.path.join(ROOT, TOOL_PATH)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    io.open(target, 'w', encoding='utf-8').write(TOOL_CODE)
    print('rh511: created ' + TOOL_PATH)

    replace_once(LOCAL_TOOLS, OPTION_OLD, OPTION_NEW, 'local tool option')
    replace_once(LOCAL_TOOLS, BUILD_OLD, BUILD_NEW, 'build tools')
    replace_once(CHAT_SERVICE, SVC_OLD_1, SVC_NEW_1, 'chat service tools (main)')
    replace_once(CHAT_SERVICE, SVC_OLD_2, SVC_NEW_2, 'chat service tools (rerun)')
    replace_once(PERM_CENTER, PERM_LIST_OLD, PERM_LIST_NEW, 'permission center list')
    replace_once(PERM_CENTER, PERM_TITLE_OLD, PERM_TITLE_NEW, 'permission center title')
    replace_once(TOOL_PAGE, TOOL_PAGE_OLD, TOOL_PAGE_NEW, 'assistant tool switch')
    replace_once(MARKERS, MARKER_OLD, MARKER_NEW, 'apk marker')
    replace_once(INDEX, INDEX_OLD, INDEX_NEW, 'batch index')

    print('rh511: done')


main()
