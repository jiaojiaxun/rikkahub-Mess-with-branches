#!/usr/bin/env python3
"""rh525: 模型列表改成"同一种模型放在一起"，并在每行标出供应商。

rh501 当初理解错了需求：它按"种类"（聊天 / 图片 / 嵌入）分组，而用户要的是
**同名模型归到一组**——比如三家供应商都提供 gpt-4o，就归成一组，组里每行是其中一家，
行上写清是哪个供应商。种类分组顺带还有个副作用：供应商名彻底看不见了。

本批只动三处：
  1) ModelList.kt：分组键从 ModelType 换成"模型名（trim + 小写）"，组标题显示模型名；
     行内多一个供应商小标；折叠状态仍存原来的 SharedPreferences 键（老值 CHAT/IMAGE 无害）。
     只有"真的有多家"才画组标题，一家一份的模型直接平铺（75 个模型就不能出 75 个标题）。
  2) ModelItem：新增 providerLabel 参数，渲染成一个小 Tag；不传就不画。
  3) 设置页文案：标题与说明改成"同一种模型放在一起"。

零反斜杠：换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()
ML = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/ModelList.kt'
THEME = 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPreferencesThemePage.kt'


def read(p):
    return io.open(os.path.join(ROOT, p), encoding='utf-8').read()


def write(p, t):
    io.open(os.path.join(ROOT, p), 'w', encoding='utf-8').write(t)


GROUP_NEW = '''    // rh525: 分组键 = 模型名（去首尾空格 + 小写）——同一种模型不管来自哪家供应商，归同一组。
    // 组内每行仍是一个 (模型, 供应商)，行上标出供应商名；组顺序按首次出现的先后。
    val rhModelSections = remember(providers, modelType, searchKeywords, rhKindMode) {
        if (!rhKindMode) {
            emptyList<Pair<String, List<Pair<Model, ProviderSetting>>>>()
        } else {
            val rhQuery = searchKeywords.trim()
            val flat = providers.flatMap { provider ->
                provider.models
                    .filter { item ->
                        item.matchesPickerType(modelType) &&
                            (rhQuery.isEmpty() ||
                                item.displayName.contains(rhQuery, true) ||
                                // rh505: 搜索并入 API Key / BaseUrl，和按供应商模式一致
                                rhProviderSearchExtras(provider).contains(rhQuery, true))
                    }
                    .map { item -> item to provider }
            }
            val order = mutableListOf<String>()
            val buckets = LinkedHashMap<String, MutableList<Pair<Model, ProviderSetting>>>()
            flat.forEach { row ->
                val key = row.first.displayName.trim().lowercase()
                if (!buckets.containsKey(key)) {
                    order.add(key)
                    buckets[key] = mutableListOf()
                }
                buckets.getValue(key).add(row)
            }
            // 收起只是不画模型行，组标题必须留着，否则收起来就再也点不开了。
            order.mapNotNull { key ->
                val rows = buckets[key].orEmpty()
                if (rows.isEmpty()) null else rows.first().first.displayName.trim() to rows.toList()
            }
        }
    }
'''

RENDER_NEW = '''        if (rhKindMode) {
            rhModelSections.forEach { section ->
                val title = section.first
                val rows = section.second
                // rh525: 只有"真的有多家"才画组标题；一家一份的模型直接平铺，
                // 否则 75 个模型就是 75 个标题，比原来更难扫。
                if (rows.size > 1) {
                    stickyHeader(key = "modelgroup:" + title) {
                        Row(
                            modifier = Modifier
                                .padding(horizontal = 8.dp)
                                .padding(bottom = 4.dp, top = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = title,
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary,
                            )
                            Spacer(modifier = Modifier.weight(1f))
                            Text(
                                text = if (title in collapsedKindKeys) "已收起 " + rows.size + " 家" else "共 " + rows.size + " 家",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.extendColors.gray6,
                            )
                            IconButton(
                                onClick = {
                                    setKindCollapsed(title, title !in collapsedKindKeys)
                                },
                                modifier = Modifier.size(24.dp),
                            ) {
                                Text(
                                    text = if (title in collapsedKindKeys) "▸" else "▾",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            }
                        }
                    }
                }
                if (rows.size <= 1 || title !in collapsedKindKeys) {
                    items(
                        items = rows,
                        key = { "mg:" + title + ":" + it.first.id.toString() },
                    ) { row ->
                        val groupModel = row.first
                        val groupProvider = row.second
                        val groupFavorite = settings.value.favoriteModels.contains(groupModel.id)
                        ModelItem(
                            model = groupModel,
                            onSelect = onSelect,
                            modifier = Modifier.animateItem(),
                            providerSetting = groupProvider,
                            providerLabel = groupProvider.name,
                            select = currentModel == groupModel.id,
                            onDismiss = {
                                onDismiss()
                            },
                            tail = {
                                IconButton(
                                    onClick = {
                                        coroutineScope.launch {
                                            settingsStore.update { current ->
                                                if (groupFavorite) {
                                                    current.copy(
                                                        favoriteModels = current.favoriteModels.filter { it != groupModel.id }
                                                    )
                                                } else {
                                                    current.copy(
                                                        favoriteModels = current.favoriteModels + groupModel.id
                                                    )
                                                }
                                            }
                                        }
                                    }
                                ) {
                                    if (groupFavorite) {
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
'''


def patch_model_list():
    t = read(ML)
    if 'rh525' in t:
        print('SKIP rh525 ModelList (already applied)')
        return
    # 1) 替换整段种类分组
    start_marker = '    // 每组 = 一个种类 + 该种类下所有供应商的模型'
    end_marker = '    val providerPositions = remember('
    s = t.find(start_marker)
    e = t.find(end_marker)
    if s < 0 or e < 0 or e < s:
        print('::warning title=rh525::group block miss s=' + str(s) + ' e=' + str(e))
        return
    t = t[:s] + GROUP_NEW + NL + t[e:]

    # 2) 整段渲染换掉：分组只为"多家同名"画标题，一家一份直接平铺
    render_start = '        if (rhKindMode) {'
    render_end = '        (if (rhKindMode) emptyList<ProviderSetting>() else providers)'
    rs = t.find(render_start)
    re_ = t.find(render_end)
    if rs < 0 or re_ < 0 or re_ < rs:
        print('::warning title=rh525::render block miss s=' + str(rs) + ' e=' + str(re_))
        return
    t = t[:rs] + RENDER_NEW + t[re_:]

    # 3) ModelItem 增加 providerLabel 参数与渲染
    t = t.replace('''    modifier: Modifier = Modifier,
    tail: @Composable RowScope.() -> Unit = {},
    dragHandle: @Composable (RowScope.() -> Unit)? = null
) {''',
                  '''    modifier: Modifier = Modifier,
    // rh525: 分组模式下每行要标出供应商，不然三家同一个模型分不清谁是谁
    providerLabel: String? = null,
    tail: @Composable RowScope.() -> Unit = {},
    dragHandle: @Composable (RowScope.() -> Unit)? = null
) {''')
    t = t.replace('''                        ModelTypeTag(model = model)''',
                  '''                        providerLabel?.let { label ->
                            Tag {
                                Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }

                        ModelTypeTag(model = model)''')
    write(ML, t)
    print('rh525: ModelList regrouped by model name')


def patch_theme_copy():
    t = read(THEME)
    old_title = '        headlineContent = { Text("模型列表按种类折叠") },'
    new_title = '        headlineContent = { Text("同一种模型放在一起") },'
    old_desc = '        supportingContent = { Text("开启后模型列表按聊天 / 图片 / 嵌入分组，组标题可收起；聊天顶部的模型气泡旁会显示供应商") },'
    new_desc = '        supportingContent = { Text("开启后同名模型归到一组，组里每行标出是哪个供应商，可收起；一家一份的模型照旧平铺") },'
    if new_title in t:
        print('SKIP rh525 theme copy (already applied)')
        return
    miss = []
    if old_title in t:
        t = t.replace(old_title, new_title, 1)
    else:
        miss.append('title')
    if old_desc in t:
        t = t.replace(old_desc, new_desc, 1)
    else:
        miss.append('desc')
    write(THEME, t)
    if miss:
        print('::warning title=rh525::theme copy miss ' + ','.join(miss))
    print('rh525: theme copy updated')


MARKER_LABEL = 'model name grouping'
MARKER_NEEDLE = '开启后同名模型归到一组'


def patch_marker():
    p = 'scripts/verify_apk_markers.py'
    t = read(p)
    if MARKER_LABEL in t:
        print('SKIP rh525 marker (already present)')
        return
    lines = t.split(NL)
    last = -1
    for i, ln in enumerate(lines):
        if ln.startswith('    (') and ln.rstrip().endswith('),'):
            last = i
    if last < 0:
        print('::warning title=rh525::marker table anchor miss')
        return
    row = '    (' + chr(39) + MARKER_LABEL + chr(39) + ', ' + chr(39) + MARKER_NEEDLE + chr(39) + '),'
    lines.insert(last + 1, row)
    write(p, NL.join(lines))
    print('rh525: marker appended')


patch_model_list()
patch_theme_copy()
patch_marker()
