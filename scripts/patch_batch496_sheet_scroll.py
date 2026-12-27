#!/usr/bin/env python3
# rh496: 主题设置加开关「面板可上下滑动」——文件与工具面板超高时不再被屏幕截断，
#  靠下的入口（压缩历史、实时心率…）能滑到最上面。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = "app/src/main/java/me/rerere/rikkahub/data/datastore/PreferencesStore.kt"
S = "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPage.kt"
F = "app/src/main/java/me/rerere/rikkahub/ui/components/ai/FilesPicker.kt"
J = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"

A = {}

# ---- 1) Settings 字段（默认关，保持现有观感） ----
A["field"] = (
    "    val iosDesignEnabled: Boolean = true,\n",
    "    val iosDesignEnabled: Boolean = true,\n"
    "    /** rh496: 文件与工具面板允许上下滑动。关着时按内容高度停住（现状）；\n"
    "     *  开着时面板内容可滚动，靠下的入口能滑到最上面。 */\n"
    "    val filesSheetScrollable: Boolean = false,\n",
)

# ---- 2) 主题设置里的开关 ----
A["switch"] = (
    "            item(\"phoneControl\") { // rhPhone348b: 缩成入口，配置在独立页\n",
    "            item(\"filesSheet\") { // rh496: 文件与工具面板能不能上下滑\n"
    "                CardGroup(\n"
    "                    title = { Text(\"面板\") },\n"
    "                ) {\n"
    "                    item(\n"
    "                        headlineContent = { Text(\"面板可上下滑动\") },\n"
    "                        supportingContent = {\n"
    "                            Text(\n"
    "                                if (settings.filesSheetScrollable) {\n"
    "                                    \"文件与工具面板可滚动，靠下的入口能滑到最上面\"\n"
    "                                } else {\n"
    "                                    \"面板按内容高度停住，超出屏幕的入口会被截断\"\n"
    "                                }\n"
    "                            )\n"
    "                        },\n"
    "                        trailingContent = {\n"
    "                            androidx.compose.material3.Switch(\n"
    "                                checked = settings.filesSheetScrollable,\n"
    "                                onCheckedChange = { enabled ->\n"
    "                                    vm.updateSettings { it.copy(filesSheetScrollable = enabled) }\n"
    "                                },\n"
    "                            )\n"
    "                        },\n"
    "                    )\n"
    "                }\n"
    "            }\n"
    "\n"
    "            item(\"phoneControl\") { // rhPhone348b: 缩成入口，配置在独立页\n",
)

# ---- 3) 面板内容加滚动（受开关控制，关着时行为与现在完全一致） ----
A["imports"] = (
    "import androidx.compose.foundation.interaction.MutableInteractionSource\n",
    "import androidx.compose.foundation.interaction.MutableInteractionSource\n"
    "import androidx.compose.foundation.rememberScrollState\n"
    "import androidx.compose.foundation.verticalScroll\n",
)
A["scroll"] = (
    "    Column(\n"
    "        modifier = Modifier\n"
    "            .fillMaxWidth()\n"
    "            .padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)\n"
    "    ) {\n",
    "    // rh496: 主题设置里的「面板可上下滑动」。先无条件 remember，避免条件调用 remember 引起的状态丢失；\n"
    "    // 关着时挂空 Modifier，布局与现在逐像素一致。\n"
    "    val sheetScrollState = rememberScrollState()\n"
    "    val sheetScrollModifier = if (settings.filesSheetScrollable) {\n"
    "        Modifier.verticalScroll(sheetScrollState)\n"
    "    } else {\n"
    "        Modifier\n"
    "    }\n"
    "    Column(\n"
    "        modifier = Modifier\n"
    "            .fillMaxWidth()\n"
    "            .then(sheetScrollModifier)\n"
    "            .padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)\n"
    "    ) {\n",
)

# ---- 4) 开关本身也留一条操作记录 ----
A["log"] = (
    "        if (before.webServerLocalhostOnly != after.webServerLocalhostOnly) {\n"
    "            globalToggle(out, \"Web 服务仅本机\", after.webServerLocalhostOnly)\n"
    "        }\n",
    "        if (before.webServerLocalhostOnly != after.webServerLocalhostOnly) {\n"
    "            globalToggle(out, \"Web 服务仅本机\", after.webServerLocalhostOnly)\n"
    "        }\n"
    "        // rh496: 面板可滑动也按开关记录，别混进\"修改了应用设置\"\n"
    "        if (before.filesSheetScrollable != after.filesSheetScrollable) {\n"
    "            globalToggle(out, \"面板可上下滑动\", after.filesSheetScrollable)\n"
    "        }\n",
)

FILES = {P: ["field"], S: ["switch"], F: ["imports", "scroll"], J: ["log"]}


def run():
    abort = False
    for rel, keys in FILES.items():
        full = os.path.join(ROOT, rel)
        with io.open(full, encoding="utf-8") as f:
            text = f.read()
        if "rh496" in text:
            print("SKIP " + rel)
            continue
        for k in keys:
            old = A[k][0]
            n = text.count(old)
            if n != 1:
                print("ABORT " + rel + " :: " + k + " count=" + str(n))
                abort = True
        if abort:
            continue
        for k in keys:
            old, new = A[k]
            text = text.replace(old, new, 1)
        with io.open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("PATCHED " + rel)
    if abort:
        sys.exit(1)
    print("RESULT:OK rh496")


run()
