#!/usr/bin/env python3
# rh501: 模型列表多一种排版——按“模型的种类”（聊天 / 图片 / 嵌入）折叠。
#  开关放在主题与显示页；打开后聊天顶部那个模型小气泡旁边再挂一个更小的气泡，
#  写着这个模型属于哪家供应商（因为按种类分组后，供应商名不再出现在分组标题里）。
#  关掉开关 = 完全回到原来的“按供应商分组”，一行都不改。
import io
import os
import sys

GLYPH_CLOSED = '"' + chr(0x25B8) + '"'
GLYPH_OPEN = '"' + chr(0x25BE) + '"'

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = "app/src/main/java/me/rerere/rikkahub/data/datastore/PreferencesStore.kt"
T = "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPreferencesThemePage.kt"
M = "app/src/main/java/me/rerere/rikkahub/ui/components/ai/ModelList.kt"
W = "app/src/main/assets/whats_new.md"


def patch(path, pairs, marker="rh501"):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if marker in text:
        print("SKIP " + path)
        return
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            print("ABORT " + path + " :: anchor count=" + str(n) + " :: " + old.strip().splitlines()[0][:70])
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline=chr(10)) as f:
        f.write(text)
    print("PATCHED " + path)


# ---------------- 1) 设置项：DisplaySetting 里加一个默认关闭的开关 ----------------
PREF_OLD = '''data class DisplaySetting(
'''

PREF_NEW = '''data class DisplaySetting(
    // rh501: 模型列表按“模型的种类”折叠（聊天 / 图片 / 嵌入）。默认关闭 = 老样子（按供应商）。
    //  打开后聊天顶部的模型气泡旁会再挂一个供应商小气泡。纯展示偏好，不参与同步/备份语义。
    val modelListGroupByKind: Boolean = false,
'''

# ---------------- 2) 主题与显示页：一个开关 ----------------
THEME_OLD = '''                    item(
                        headlineContent = { Text("吉祥物预览") },'''

THEME_NEW = '''                    item(
                        // rh501: 模型列表按种类折叠的开关，默认关。
                        headlineContent = { Text("模型列表按种类折叠") },
                        supportingContent = { Text("开启后模型列表按聊天 / 图片 / 嵌入分组，组标题可收起；聊天顶部的模型气泡旁会显示供应商") },
                        trailingContent = {
                            Switch(
                                checked = settings.displaySetting.modelListGroupByKind,
                                onCheckedChange = {
                                    vm.updateSettings(settings.copy(
                                        displaySetting = settings.displaySetting.copy(modelListGroupByKind = it)
                                    ))
                                }
                            )
                        },
                    )
''' + THEME_OLD

# ---------------- 3) ModelList.kt：种类分组 + 气泡小标 ----------------
# 3a) 常量与文案
K_OLD = '''private const val COLLAPSED_PROVIDERS_PREF_KEY = "collapsedModelListProviders"
'''

K_NEW = K_OLD + '''
/** rh501: 按种类折叠时，记住被收起的种类名（CHAT / IMAGE / EMBEDDING）。 */
private const val COLLAPSED_KINDS_PREF_KEY = "collapsedModelListKinds"

/** rh501: 分组标题文案。 */
private fun rhKindLabel(kind: ModelType): String = when (kind) {
    ModelType.CHAT -> "聊天"
    ModelType.IMAGE -> "图片"
    ModelType.EMBEDDING -> "嵌入"
}
'''

# 3b) 在 ModelSelector 里读出开关（气泡徽标要用）
SEL_OLD = '''        type = type,
    )
    val model = state.currentModel
'''

SEL_NEW = '''        type = type,
    )
    val model = state.currentModel
    // rh501: 气泡旁的供应商小标只在开关打开时出现，关掉不占位。
    val selectorSettings by koinInject<SettingsStore>().settingsFlow.collectAsStateWithLifecycle()
'''

# 3c) 气泡旁的小标
BADGE_OLD = '''            if (allowClear && model != null) {
                IconButton('''

BADGE_NEW = '''            // rh501: 开关打开时，模型气泡旁边再挂一个更小的气泡写供应商名。
            val rhBadgeProvider = if (selectorSettings.displaySetting.modelListGroupByKind) {
                model?.findProvider(providers = providers, checkOverwrite = false)
            } else {
                null
            }
            if (rhBadgeProvider != null) {
                Surface(
                    shape = RoundedCornerShape(50),
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    modifier = Modifier.padding(start = 4.dp),
                ) {
                    Text(
                        text = rhBadgeProvider.name,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSecondaryContainer,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                    )
                }
            }
''' + BADGE_OLD

# 3d) 种类分组的记忆与数据
STATE_OLD = '''    val haptic = LocalHapticFeedback.current
'''

STATE_NEW = STATE_OLD + '''
    // rh501: 按种类折叠。只在“聊天模型”列表里生效；图片 / 嵌入列表仍按供应商分组，
    //  因为那两个列表本身已经只剩一种类型，再按种类分组只会剩一个组，没意义。
    val rhKindMode = modelType == ModelType.CHAT && settings.value.displaySetting.modelListGroupByKind
    var collapsedKindKeys by remember {
        mutableStateOf(
            decodeCollapsedProviderIds(
                localContext.readStringPreference(COLLAPSED_KINDS_PREF_KEY)
            )
        )
    }
    fun setKindCollapsed(kind: String, collapse: Boolean) {
        val next = if (collapse) collapsedKindKeys + kind else collapsedKindKeys - kind
        collapsedKindKeys = next
        localContext.writeStringPreference(COLLAPSED_KINDS_PREF_KEY, next.joinToString(","))
    }
    // 每组 = 一个种类 + 该种类下所有供应商的模型（顺序仍按供应商，先到先排）。
    val rhKindSections = remember(providers, modelType, searchKeywords, rhKindMode) {
        if (!rhKindMode) {
            emptyList<Pair<ModelType, List<Pair<Model, ProviderSetting>>>>()
        } else {
            val rhQuery = searchKeywords.trim()
            ModelType.values().mapNotNull { kind ->
                val rows = providers.flatMap { provider ->
                    provider.models
                        .filter { item ->
                            item.matchesPickerType(modelType) &&
                                item.type == kind &&
                                (rhQuery.isEmpty() ||
                                    item.displayName.contains(rhQuery, true) ||
                                    provider.name.contains(rhQuery, true))
                        }
                        .map { item -> item to provider }
                }
                // 收起只是不画模型行，组标题必须留着，否则收起来就再也点不开了。
                if (rows.isEmpty()) null else kind to rows
            }
        }
    }
'''

# 3e) 渲染：种类分组 + 供应商分组二选一
LOOP_OLD = '''        providers.fastForEach { providerSetting ->
'''

LOOP_NEW = '''        if (rhKindMode) {
            rhKindSections.forEach { section ->
                val kind = section.first
                val rows = section.second
                stickyHeader(key = "kindheader:" + kind.name) {
                    Row(
                        modifier = Modifier
                            .padding(horizontal = 8.dp)
                            .padding(bottom = 4.dp, top = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = rhKindLabel(kind),
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
                        )
                        Spacer(modifier = Modifier.weight(1f))
                        Text(
                            text = if (kind.name in collapsedKindKeys) "已收起 " + rows.size + " 个" else "共 " + rows.size + " 个",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.extendColors.gray6,
                        )
                        IconButton(
                            onClick = {
                                setKindCollapsed(kind.name, kind.name !in collapsedKindKeys)
                            },
                            modifier = Modifier.size(24.dp),
                        ) {
                            Text(
                                text = if (kind.name in collapsedKindKeys) %s else %s,
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary,
                            )
                        }
                    }
                }
                if (kind.name !in collapsedKindKeys) {
                items(
                    items = rows,
                    key = { "kind:" + kind.name + ":" + it.first.id.toString() },
                ) { row ->
                    val kindModel = row.first
                    val kindProvider = row.second
                    val kindFavorite = settings.value.favoriteModels.contains(kindModel.id)
                    ModelItem(
                        model = kindModel,
                        onSelect = onSelect,
                        modifier = Modifier.animateItem(),
                        providerSetting = kindProvider,
                        select = currentModel == kindModel.id,
                        onDismiss = {
                            onDismiss()
                        },
                        tail = {
                            IconButton(
                                onClick = {
                                    coroutineScope.launch {
                                        settingsStore.update { current ->
                                            if (kindFavorite) {
                                                current.copy(
                                                    favoriteModels = current.favoriteModels.filter { it != kindModel.id }
                                                )
                                            } else {
                                                current.copy(
                                                    favoriteModels = current.favoriteModels + kindModel.id
                                                )
                                            }
                                        }
                                    }
                                }
                            ) {
                                if (kindFavorite) {
                                    Icon(
                                        HeartIcon,
                                        contentDescription = stringResource(R.string.chat_message_remove_favorite),
                                        modifier = Modifier.size(20.dp),
                                        tint = MaterialTheme.colorScheme.primary,
                                    )
                                } else {
                                    Icon(
                                        imageVector = HugeIcons.Favourite,
                                        contentDescription = stringResource(R.string.chat_message_add_favorite),
                                        modifier = Modifier.size(20.dp)
                                    )
                                }
                            }
                        },
                    )
                }
                }
            }
        }
        (if (rhKindMode) emptyList<ProviderSetting>() else providers).fastForEach { providerSetting ->
''' % (GLYPH_CLOSED, GLYPH_OPEN)

# 3f) 底部供应商 chips 在种类模式下没有对应锚点，直接不显示（否则点了会跳错位置）
CHIPS_OLD = '''    if (providers.isNotEmpty()) {
        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),'''

CHIPS_NEW = '''    // rh501: 种类分组下没有“供应商小标题”可跳，底部 chips 会跳错位置，所以不显示。
    if (providers.isNotEmpty() && !rhKindMode) {
        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),'''

# ---------------- 3g) 安装包标记：补 5 条 ----------------
V = "scripts/verify_apk_markers.py"
V_OLD = "    ('ops sync conversation fallback', '数据库不可用：')," + chr(10) + "]"

V_NEW = V_OLD[:-1] + chr(10) + chr(10).join([
    "    # rh501: 模型列表按种类折叠 + 聊天气泡旁的供应商小标",
    "    ('kind fold settings row', '模型列表按种类折叠'),",
    "    ('kind fold settings desc', '开启后模型列表按聊天 / 图片 / 嵌入分组'),",
    "    ('kind fold badge hint', '聊天顶部的模型气泡旁会显示供应商'),",
    "    ('kind fold prefs key', 'collapsedModelListKinds'),",
    "    ('kind fold header key', 'kindheader:'),",
]) + chr(10) + "]"

patch(V, [(V_OLD, V_NEW)])

# ---------------- 4) 更新说明 ----------------
WHAT_OLD = '''# 这个版本更新了什么

## 聊天
'''

WHAT_NEW = '''# 这个版本更新了什么

## 模型列表

- 模型列表多了一种排版：不再只按供应商排队，还能按“模型的种类”叠成几摞——聊天、图片、嵌入各一摞，点标题右边的三角就收起或展开。收起哪几摞会被记住，下次打开还是这样。
- 想要老样子就关掉开关：设置 → 主题与显示 → “模型列表按种类折叠”。
- 开关打开后，聊天顶部那个模型小气泡旁边会多一个更小的气泡，写着这个模型属于哪家供应商，一眼看出现在用的是谁家的。

## 聊天
'''

patch(P, [(PREF_OLD, PREF_NEW)])
patch(T, [(THEME_OLD, THEME_NEW)])
patch(M, [(K_OLD, K_NEW), (SEL_OLD, SEL_NEW), (BADGE_OLD, BADGE_NEW),
          (STATE_OLD, STATE_NEW), (LOOP_OLD, LOOP_NEW), (CHIPS_OLD, CHIPS_NEW)])
patch(W, [(WHAT_OLD, WHAT_NEW)], marker="## 模型列表")
