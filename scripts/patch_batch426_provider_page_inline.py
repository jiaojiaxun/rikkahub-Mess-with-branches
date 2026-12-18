'''batch426: open the provider list inside the sheet, and never render it blank

【现象】
batch424 把供应商列表挂在「联网搜索」行上，但点进去要么看不到东西，要么像没反应。

【两个原因】
1. batch424 在 FilesPicker 内部又开了一个 ModalBottomSheet。FilesPicker 本身已经
   在 ChatPage 的 ModalBottomSheet 里，等于 sheet 套 sheet。项目里
   InjectionQuickConfigSheet 是这么用的，但那是运气好而不是保证 —— 嵌套 sheet 的
   高度约束和层级在 Compose Material3 上一直是最脆的一环。
2. 更常见的情况：settings.searchServices 为空。SearchProviderPicker 只有
   LazyVerticalGrid + 返回箭头，列表为空时整块就是一片空白，看上去就是"打不开"。

【本批做法】
不再弹第二个 sheet，直接在本 sheet 内部换内容（渲染一定成立）：
  - showSearchProvider 为真时，先渲染服务商页并 return
  - searchServices 为空时给明确空态：「还没有配置搜索服务商」+「去添加」（跳
    Screen.SettingSearch）+「返回」，不再是空白
  - 非空时渲染 SearchProviderPicker，选中后写 searchServiceSelected，
    并在搜索关闭时顺手打开
  - 删掉 batch424 那段嵌套 ModalBottomSheet
  - 行体点击仍只负责打开，右侧 Switch 仍只管开关

【验证锚点】
dex 里应能搜到「还没有配置搜索服务商」。搜不到即本批未生效。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP = os.path.join(
    ROOT, "app/src/main/java/me/rerere/rikkahub/ui/components/ai/FilesPicker.kt"
)

MARK = "batch426"
EMPTY_HINT = "还没有配置搜索服务商"

OLD_SHEET = """
        // batch424: provider list reachable from the row body.
        if (showSearchProvider.value) {
            ModalBottomSheet(
                onDismissRequest = { showSearchProvider.value = false },
                sheetState = rememberBottomSheetState(
                    initialValue = SheetValue.Hidden,
                    enabledValues = setOf(SheetValue.Hidden, SheetValue.Expanded)
                )
            ) {
                SearchProviderPicker(
                    settings = settings,
                    onUpdateSearchService = { index ->
                        pickerScope.launch {
                            settingsStore.update { it.copy(searchServiceSelected = index) }
                            if (!assistant.enableWebSearch) {
                                settingsStore.updateAssistantWebSearch(assistant.id, true)
                            }
                        }
                        showSearchProvider.value = false
                    },
                    onBack = { showSearchProvider.value = false }
                )
            }
        }

"""

COLUMN_ANCHOR = """    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
"""

BODY = """    // batch426: show the provider list inside this sheet instead of stacking a second
    // ModalBottomSheet on top of it. Swapping the body always renders, and an empty
    // searchServices list gets an explicit empty state with a way out instead of a
    // blank panel that reads as "the button does nothing".
    if (showSearchProvider.value) {
        if (settings.searchServices.isEmpty()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    text = "还没有配置搜索服务商",
                    style = MaterialTheme.typography.titleMedium
                )
                Text(
                    text = "先添加一个（例如 Tavily），之后就能在这里切换",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                TextButton(onClick = {
                    showSearchProvider.value = false
                    onDismiss()
                    navController.navigate(Screen.SettingSearch)
                }) { Text("去添加") }
                TextButton(onClick = { showSearchProvider.value = false }) { Text("返回") }
            }
        } else {
            SearchProviderPicker(
                settings = settings,
                onUpdateSearchService = { index ->
                    pickerScope.launch {
                        settingsStore.update { it.copy(searchServiceSelected = index) }
                        if (!assistant.enableWebSearch) {
                            settingsStore.updateAssistantWebSearch(assistant.id, true)
                        }
                    }
                    showSearchProvider.value = false
                },
                onBack = { showSearchProvider.value = false }
            )
        }
        return
    }

"""


def main():
    print("== " + MARK + ": provider page rendered in place")
    src = io.open(FP, encoding="utf-8").read()

    if EMPTY_HINT in src:
        print("    filespicker: already applied")
        print("    RESULT:OK")
        return

    if "showSearchProvider" not in src:
        print("    FAILED: batch424 state missing - run 424 first")
        print("    RESULT:FAIL")
        sys.exit(1)

    if OLD_SHEET not in src:
        print("    FAILED: batch424 sheet block not found verbatim")
        print("    RESULT:FAIL")
        sys.exit(1)
    src = src.replace(OLD_SHEET, "\n", 1)

    if src.count(COLUMN_ANCHOR) != 1:
        print("    FAILED: main Column anchor not unique")
        print("    RESULT:FAIL")
        sys.exit(1)
    src = src.replace(COLUMN_ANCHOR, BODY + COLUMN_ANCHOR, 1)

    # assertions
    if EMPTY_HINT not in src:
        print("    FAILED: empty state missing")
        print("    RESULT:FAIL")
        sys.exit(1)
    if "ModalBottomSheet(" in src.split("private fun InjectionQuickConfigSheet")[0].split("internal fun FilesPicker")[1]:
        print("    FAILED: nested sheet still present inside FilesPicker")
        print("    RESULT:FAIL")
        sys.exit(1)
    if src.count("SearchProviderPicker(") != 1:
        print("    FAILED: expected exactly one SearchProviderPicker call")
        print("    RESULT:FAIL")
        sys.exit(1)
    if src.count("{") != src.count("}"):
        print("    FAILED: brace balance drift")
        print("    RESULT:FAIL")
        sys.exit(1)
    if "return\n    }\n\n    Column(" not in src:
        print("    FAILED: early return not wired")
        print("    RESULT:FAIL")
        sys.exit(1)

    io.open(FP, "w", encoding="utf-8").write(src)
    print("    filespicker: inline provider page + empty state")
    print("    RESULT:OK")


if __name__ == "__main__":
    main()
