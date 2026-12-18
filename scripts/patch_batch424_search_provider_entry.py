'''batch424: the search row finally has a provider entry again

【现象】
输入框「＋」菜单里的「联网搜索」只有两个动作：右侧 Switch 开关，以及整行 clickable
做的是同一件事 - 取反 enableWebSearch。所以用户看到的是「只能开关，没法选服务商」。

【为什么之前的入口没了】
SearchPickerButton（带「本地搜索 / 模型搜索」两张卡和 SearchProviderPicker 列表）
在 batch343 把 ChatInput 的 ＋ 菜单去重后就**没有任何调用点**了。R8 会把整个
SearchPicker.kt 当作不可达代码裁掉，所以改那个文件对 APK 完全没有影响
（run734 与 run736 的 classes.dex 逐指令一致，只有 versionName 不同）。

【本批做什么】
就地接回服务商列表，不改任何函数签名：
  1. SearchPicker.kt: SearchProviderPicker 由 private 改 internal（同包复用）
  2. FilesPicker.kt:
     - 行体 clickable 改为打开 SearchProviderPicker 弹层（不再取反开关）
     - 右侧 Switch 保持原有开关语义，互不干扰
     - supportingContent 显示当前服务商，并带「点此更换搜索服务商」提示
     - 选中服务商后写 searchServiceSelected，并在搜索未开时顺手打开
       （不然选了也不生效 - ChatService 看的是 assistant.enableWebSearch）

【为什么用 SettingsStore 直取】
FilesPicker 没有 viewModel，但 SettingsStore 在 Koin 里（DataSourceModule 已注册）。
它自带 suspend update(fn) 与 updateAssistantWebSearch(id, enabled)，正好够用，
因此不必给 FilesPicker 加参数，也就不必动 ChatPage 的调用点 —— 少一个会锚点失败的环节。

【验证锚点】
APK 的 dex 里应能搜到字符串「点此更换搜索服务商」。搜不到即本批未生效。
'''

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES_PICKER = os.path.join(
    ROOT, "app/src/main/java/me/rerere/rikkahub/ui/components/ai/FilesPicker.kt"
)
SEARCH_PICKER = os.path.join(
    ROOT, "app/src/main/java/me/rerere/rikkahub/ui/components/ai/SearchPicker.kt"
)

MARK = "batch424"
HINT = "点此更换搜索服务商"


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def patch_search_picker():
    src = read(SEARCH_PICKER)
    if "internal fun SearchProviderPicker" in src:
        print("    searchpicker: already internal")
        return True
    old = "private fun SearchProviderPicker("
    if old not in src:
        raise ValueError("searchpicker: SearchProviderPicker signature not found")
    if src.count(old) != 1:
        raise ValueError("searchpicker: ambiguous signature")
    src = src.replace(old, "internal fun SearchProviderPicker(")
    write(SEARCH_PICKER, src)
    print("    searchpicker: SearchProviderPicker -> internal")
    return True


def patch_files_picker():
    src = read(FILES_PICKER)
    if "showSearchProvider" in src:
        print("    filespicker: already applied")
        return True

    # --- 1. imports ---------------------------------------------------------
    if "import me.rerere.rikkahub.data.datastore.SettingsStore" not in src:
        anchor = "import me.rerere.rikkahub.data.datastore.Settings\n"
        if anchor not in src:
            raise ValueError("filespicker: Settings import anchor missing")
        src = src.replace(
            anchor,
            anchor + "import me.rerere.rikkahub.data.datastore.SettingsStore\n",
            1,
        )
    if "import androidx.compose.runtime.rememberCoroutineScope" not in src:
        anchor = "import androidx.compose.runtime.mutableStateOf\n"
        if anchor not in src:
            raise ValueError("filespicker: mutableStateOf import anchor missing")
        src = src.replace(
            anchor,
            "import androidx.compose.runtime.rememberCoroutineScope\n" + anchor,
            1,
        )
    if "import kotlinx.coroutines.launch" not in src:
        anchor = "import kotlin.uuid.Uuid\n"
        if anchor not in src:
            raise ValueError("filespicker: uuid import anchor missing")
        src = src.replace(
            anchor, "import kotlinx.coroutines.launch\n" + anchor, 1
        )

    # --- 2. state + store ---------------------------------------------------
    anchor = "    val settings = LocalSettings.current\n"
    if anchor not in src:
        raise ValueError("filespicker: LocalSettings anchor missing")
    state = (
        anchor
        + "\n"
        + "    // batch424: the row opens the provider list; the switch keeps toggling.\n"
        + "    val showSearchProvider = remember { mutableStateOf(false) }\n"
        + "    val settingsStore: SettingsStore = koinInject()\n"
        + "    val pickerScope = rememberCoroutineScope()\n"
    )
    src = src.replace(anchor, state, 1)

    # --- 3. supporting text shows the current provider ----------------------
    old_support = '            supportingContent = { Text("开启后本轮使用搜索工具") },\n'
    new_support = (
        "            supportingContent = {\n"
        "                val curService =\n"
        "                    settings.searchServices.getOrNull(settings.searchServiceSelected)\n"
        "                Text(\n"
        "                    if (assistant.enableWebSearch) {\n"
        '                        "点此更换搜索服务商 · 当前：" + (curService?.displayName ?: "未选择")\n'
        "                    } else {\n"
        '                        "开启后本轮使用搜索工具 · 点此更换搜索服务商"\n'
        "                    }\n"
        "                )\n"
        "            },\n"
    )
    if old_support not in src:
        raise ValueError("filespicker: search supportingContent anchor missing")
    src = src.replace(old_support, new_support, 1)

    # --- 4. row body opens the picker instead of toggling -------------------
    old_click = (
        "                .clickable {\n"
        "                    onUpdateAssistant(assistant.copy(enableWebSearch = !assistant.enableWebSearch))\n"
        "                },\n"
    )
    new_click = (
        "                .clickable {\n"
        "                    showSearchProvider.value = true\n"
        "                },\n"
    )
    if old_click not in src:
        raise ValueError("filespicker: search row clickable anchor missing")
    if src.count(old_click) != 1:
        raise ValueError("filespicker: ambiguous row clickable")
    src = src.replace(old_click, new_click, 1)

    # --- 5. the sheet, inserted right after the search row -----------------
    next_row = (
        "        ListItem(\n"
        "            leadingContent = {\n"
        "                Icon(\n"
        "                    imageVector = HugeIcons.Brain02,\n"
    )
    if next_row not in src:
        raise ValueError("filespicker: reasoning row anchor missing")
    sheet = (
        "\n"
        "        // batch424: provider list reachable from the row body.\n"
        "        if (showSearchProvider.value) {\n"
        "            ModalBottomSheet(\n"
        "                onDismissRequest = { showSearchProvider.value = false },\n"
        "                sheetState = rememberBottomSheetState(\n"
        "                    initialValue = SheetValue.Hidden,\n"
        "                    enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)\n"
        "                )\n"
        "            ) {\n"
        "                SearchProviderPicker(\n"
        "                    settings = settings,\n"
        "                    onUpdateSearchService = { index ->\n"
        "                        pickerScope.launch {\n"
        "                            settingsStore.update { it.copy(searchServiceSelected = index) }\n"
        "                            if (!assistant.enableWebSearch) {\n"
        "                                settingsStore.updateAssistantWebSearch(assistant.id, true)\n"
        "                            }\n"
        "                        }\n"
        "                        showSearchProvider.value = false\n"
        "                    },\n"
        "                    onBack = { showSearchProvider.value = false }\n"
        "                )\n"
        "            }\n"
        "        }\n"
        "\n"
    )
    src = src.replace(next_row, sheet + next_row, 1)

    # --- 6. assertions ------------------------------------------------------
    if HINT not in src:
        raise ValueError("filespicker: hint string missing after patch")
    if "showSearchProvider.value = true" not in src:
        raise ValueError("filespicker: row no longer opens the picker")
    if src.count("showSearchProvider") < 4:
        raise ValueError("filespicker: state wiring incomplete")
    if src.count("{") != src.count("}"):
        raise ValueError("filespicker: brace balance drift")

    write(FILES_PICKER, src)
    print("    filespicker: provider entry wired to the row body")
    return True


def main():
    print("== " + MARK + ": search provider entry")
    ok = True
    try:
        patch_search_picker()
    except Exception as exc:  # noqa: BLE001
        print("    searchpicker FAILED: " + str(exc))
        ok = False
    try:
        patch_files_picker()
    except Exception as exc:  # noqa: BLE001
        print("    filespicker FAILED: " + str(exc))
        ok = False
    if not ok:
        print("    RESULT:FAIL")
        sys.exit(1)
    print("    RESULT:OK")


if __name__ == "__main__":
    main()
