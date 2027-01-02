#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh548: 搜索页的交互不再自己和自己打架。

三处用户能摸到的问题：
1. 点"重建索引"跑完之后，列表还是重建前的命中。索引修好了，屏幕没变。
2. 切排序时另起一个协程直接查，和 300ms 防抖里那次并发；谁后到谁覆盖，
   偶尔看到的是旧排序的结果。
3. 结果最多 50 条，界面不说，用户以为"只有这些"。
"""

import io
import sys

NL = chr(10)

APP = 'app/src/main/java/me/rerere/rikkahub'
FTS = APP + '/data/db/fts/MessageFtsManager.kt'
VM = APP + '/ui/pages/search/SearchVM.kt'
PAGE = APP + '/ui/pages/search/SearchPage.kt'
STR_EN = 'app/src/main/res/values/strings.xml'
STR_ZH = 'app/src/main/res/values-zh/strings.xml'


def fail(msg):
    print('::error title=rh548::' + msg)
    sys.exit(0)


def read(path):
    return io.open(path, encoding='utf-8').read()


def write(path, text):
    io.open(path, 'w', encoding='utf-8', newline=NL).write(text)


def replace_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fail(tag + ' anchor count=' + str(n))
    return text.replace(old, new)


NEW_VM_BODY = NL.join([
    '    // rh548: 查询请求把"关键词 + 排序"绑在一起走同一条防抖管道。',
    '    // 原来切排序是另起一个协程直接查，会和防抖里那次并发，谁后到谁覆盖。',
    '    private data class SearchRequest(val text: String, val sort: MessageSearchSort)',
    '',
    '    var searchQuery by mutableStateOf("")',
    '        private set',
    '    var sortOrder by mutableStateOf(',
    '        runCatching {',
    '            MessageSearchSort.valueOf(',
    '                context.readStringPreference(SORT_ORDER_PREF_KEY, MessageSearchSort.RELEVANCE.name)!!',
    '            )',
    '        }.getOrDefault(MessageSearchSort.RELEVANCE)',
    '    )',
    '        private set',
    '    private val _request = MutableStateFlow(SearchRequest("", sortOrder))',
    '    var results by mutableStateOf<List<MessageSearchResult>>(emptyList())',
    '        private set',
    '    var isLoading by mutableStateOf(false)',
    '        private set',
    '    var isRebuilding by mutableStateOf(false)',
    '        private set',
    '    var rebuildProgress by mutableStateOf(0 to 0)',
    '        private set',
    '',
    '    init {',
    '        viewModelScope.launch {',
    '            @OptIn(kotlinx.coroutines.FlowPreview::class)',
    '            _request',
    '                .debounce(300L)',
    '                .collectLatest { request -> performSearch(request.text, request.sort) }',
    '        }',
    '    }',
    '',
    '    fun onQueryChange(query: String) {',
    '        searchQuery = query',
    '        _request.value = SearchRequest(query, sortOrder)',
    '    }',
    '',
    '    fun onSortChange(sort: MessageSearchSort) {',
    '        if (sortOrder == sort) return',
    '        sortOrder = sort',
    '        context.writeStringPreference(SORT_ORDER_PREF_KEY, sort.name)',
    '        // rh548: 走同一条管道重发当前查询，排序和结果不会再互相覆盖',
    '        _request.value = SearchRequest(searchQuery, sort)',
    '    }',
    '',
    '    fun search() {',
    '        viewModelScope.launch {',
    '            performSearch(searchQuery, sortOrder)',
    '        }',
    '    }',
    '',
    '    fun rebuildIndex() {',
    '        viewModelScope.launch {',
    '            isRebuilding = true',
    '            rebuildProgress = 0 to 0',
    '            try {',
    '                conversationRepo.rebuildAllIndexes { current, total ->',
    '                    rebuildProgress = current to total',
    '                }',
    '            } catch (e: kotlinx.coroutines.CancellationException) {',
    '                throw e',
    '            } catch (e: Exception) {',
    '                android.util.Log.w("SearchVM", "rebuildIndex failed", e)',
    '            } finally {',
    '                isRebuilding = false',
    '            }',
    '            // rh548: 重建完必须重跑一次，否则列表还是重建前的命中',
    '            performSearch(searchQuery, sortOrder)',
    '        }',
    '    }',
    '',
    '    private suspend fun performSearch(query: String, sort: MessageSearchSort) {',
    '        if (query.isBlank()) {',
    '            results = emptyList()',
    '            return',
    '        }',
    '        isLoading = true',
    '        try {',
    '            results = conversationRepo.searchMessages(query, sort)',
    '        } finally {',
    '            isLoading = false',
    '        }',
    '    }',
    '}',
])

NEW_ITEMS_TAIL = NL.join([
    '                            items(vm.results) { result ->',
    '                                SearchResultItem(',
    '                                    result = result,',
    '                                    onClick = {',
    '                                        navigateToChatPage(',
    '                                            navController,',
    '                                            chatId = Uuid.parse(result.conversationId),',
    '                                            nodeId = Uuid.parse(result.nodeId),',
    '                                        )',
    '                                    }',
    '                                )',
    '                            }',
    '                            // rh548: 上限是 50 条，界面必须说出来，否则用户以为只有这些',
    '                            if (vm.results.size >= MESSAGE_SEARCH_LIMIT) {',
    '                                item {',
    '                                    Text(',
    '                                        text = stringResource(R.string.search_page_limit_hint, MESSAGE_SEARCH_LIMIT),',
    '                                        style = MaterialTheme.typography.labelSmall,',
    '                                        color = MaterialTheme.colorScheme.onSurfaceVariant,',
    '                                        textAlign = TextAlign.Center,',
    '                                        modifier = Modifier',
    '                                            .fillMaxWidth()',
    '                                            .padding(vertical = 12.dp),',
    '                                    )',
    '                                }',
    '                            }',
])


def patch_fts(path):
    text = read(path)
    if 'rh548' in text:
        return
    text = replace_once(
        text,
        'private const val TAG = "MessageFtsManager"',
        NL.join([
            'private const val TAG = "MessageFtsManager"',
            '',
            '// rh548: 一次最多返回多少条。界面要靠它判断"是不是被截断了"。',
            'const val MESSAGE_SEARCH_LIMIT = 50',
        ]),
        'fts.limit',
    )
    text = replace_once(
        text,
        '            LIMIT 50',
        '            LIMIT ${MESSAGE_SEARCH_LIMIT}',
        'fts.sql-limit',
    )
    write(path, text)


def patch_vm(path):
    text = read(path)
    if 'rh548' in text:
        return
    start = text.index('    private val _searchQuery = MutableStateFlow("")')
    text = text[:start] + NEW_VM_BODY + NL
    write(path, text)


def patch_page(path):
    text = read(path)
    if 'rh548' in text:
        return
    old = NL.join([
        '                            items(vm.results) { result ->',
        '                                SearchResultItem(',
        '                                    result = result,',
        '                                    onClick = {',
        '                                        navigateToChatPage(',
        '                                            navController,',
        '                                            chatId = Uuid.parse(result.conversationId),',
        '                                            nodeId = Uuid.parse(result.nodeId),',
        '                                        )',
        '                                    }',
        '                                )',
        '                            }',
    ])
    text = replace_once(text, old, NEW_ITEMS_TAIL, 'page.items')

    text = replace_once(
        text,
        'import androidx.compose.ui.text.SpanStyle',
        NL.join([
            'import androidx.compose.ui.text.SpanStyle',
            'import androidx.compose.ui.text.style.TextAlign',
        ]),
        'page.imports',
    )
    text = replace_once(
        text,
        'import me.rerere.rikkahub.data.db.fts.MessageSearchResult',
        NL.join([
            'import me.rerere.rikkahub.data.db.fts.MESSAGE_SEARCH_LIMIT',
            'import me.rerere.rikkahub.data.db.fts.MessageSearchResult',
        ]),
        'page.limit-import',
    )
    write(path, text)


def patch_strings(path, anchor, line, tag):
    text = read(path)
    if 'search_page_limit_hint' in text:
        return
    text = replace_once(text, anchor, anchor + NL + line, tag)
    write(path, text)


def main():
    if all('rh548' in read(p) for p in (FTS, VM, PAGE)):
        print('SKIP rh548 (already applied)')
        sys.exit(0)

    patch_fts(FTS)
    patch_vm(VM)
    patch_page(PAGE)
    patch_strings(
        STR_EN,
        '  <string name="search_page_no_results">No results</string>',
        '  <string name="search_page_limit_hint">Showing the first %1$d results. A more specific keyword narrows it down.</string>',
        'str.en',
    )
    patch_strings(
        STR_ZH,
        '  <string name="search_page_no_results">无结果</string>',
        '  <string name="search_page_limit_hint">只显示前 %1$d 条结果，换个更具体的词能缩小范围。</string>',
        'str.zh',
    )

    for path in (FTS, VM, PAGE):
        if 'rh548' not in read(path):
            fail('marker missing after patch: ' + path)
    print('RESULT:OK rh548')


if __name__ == '__main__':
    main()
