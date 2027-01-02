#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh547: 让搜索结果"说的和看到的"是同一句话。

三件本来会伤害用户的事，同一个根：结果片段没有可靠的标注方式，出错又被吞到崩溃。
1. 片段里的命中位置原来是拿方括号标的，和正文里的 markdown 链接 / 引用下标 [1] / 代码
   下标 a[0] 撞车：卡片上正文方括号被删掉，无关片段被标成命中；同一个片段还喂给
   conversation_search，模型会把 [1] 当命中关键词。
   -> 换成正文里不会出现的两个字符（U+2401/U+2402），解析改成单遍切分，正文一个字不改。
2. 用户往搜索框里敲一个引号、一个括号、一串 emoji，jieba_query 可能返回空表达式，
   FTS5 的 MATCH 遇到空表达式直接抛 SQLiteException；三个入口（搜索页 / 工具 / Web）
   都没兜底，搜索页那条会直接把 App 带崩。
   -> 在仓库层这一个漏斗上挡：没有可搜字符直接返回空；SQL 异常记日志返回空。
3. 命中词只靠底色区分，灰度和色弱环境下等于没标。
   -> 命中段再加粗，仍然保留底色。
"""

import io
import os
import sys

NL = chr(10)
Q = chr(34)
TRIPLE = '"' * 3
OPEN = chr(0x2401)
CLOSE = chr(0x2402)

APP = 'app/src/main/java/me/rerere/rikkahub'
FTS = APP + '/data/db/fts/MessageFtsManager.kt'
REPO = APP + '/data/repository/ConversationRepository.kt'
PAGE = APP + '/ui/pages/search/SearchPage.kt'
MARKUP = APP + '/ui/pages/search/SnippetMarkup.kt'
TEST = 'app/src/test/java/me/rerere/rikkahub/ui/pages/search/SnippetMarkupTest.kt'
MARKERS = 'scripts/verify_apk_markers.py'


def fail(msg):
    print('::error title=rh547::' + msg)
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


MARKUP_SRC = NL.join([
    'package me.rerere.rikkahub.ui.pages.search',
    '',
    '/**',
    ' * rh547: 搜索结果片段的命中标注。',
    ' *',
    ' * 命中区间由 SQL 侧的 simple_snippet 用两个标记字符标出来。标记必须选正文里不可能',
    ' * 出现的字符：原来用方括号时，正文里的 markdown 链接 [文字](url)、引用下标 [1]、',
    ' * 代码下标 a[0] 会被当成命中标记吃掉，还会把无关片段标成命中。',
    ' *',
    ' * 这里只做切分，不碰正文：除了两个标记字符，其余字符原样保留（包括方括号）。',
    ' */',
    'object SnippetMarkup {',
    '    const val OPEN = "' + OPEN + '"',
    '    const val CLOSE = "' + CLOSE + '"',
    '',
    '    data class Segment(val text: String, val matched: Boolean)',
    '',
    '    fun segments(raw: String): List<Segment> {',
    '        val result = ArrayList<Segment>()',
    '        val buffer = StringBuilder()',
    '        var matched = false',
    '        for (ch in raw) {',
    '            if (ch == OPEN[0] || ch == CLOSE[0]) {',
    '                if (buffer.isNotEmpty()) {',
    '                    result.add(Segment(buffer.toString(), matched))',
    '                    buffer.setLength(0)',
    '                }',
    '                matched = ch == OPEN[0]',
    '            } else {',
    '                buffer.append(ch)',
    '            }',
    '        }',
    '        if (buffer.isNotEmpty()) {',
    '            result.add(Segment(buffer.toString(), matched))',
    '        }',
    '        return result',
    '    }',
    '}',
    '',
])

TEST_SRC = NL.join([
    'package me.rerere.rikkahub.ui.pages.search',
    '',
    'import org.junit.Assert.assertEquals',
    'import org.junit.Assert.assertTrue',
    'import org.junit.Test',
    '',
    '/**',
    ' * rh547: 片段切分的回归测试。守两件事：正文一个字都不许少；命中区间只认标记。',
    ' */',
    'class SnippetMarkupTest {',
    '    private val open = SnippetMarkup.OPEN',
    '    private val close = SnippetMarkup.CLOSE',
    '',
    '    private fun text(raw: String) = SnippetMarkup.segments(raw).joinToString("") { it.text }',
    '',
    '    private fun hits(raw: String) = SnippetMarkup.segments(raw).filter { it.matched }.map { it.text }',
    '',
    '    @Test',
    '    fun bracketsInTheSnippetSurviveUntouched() {',
    '        val raw = "见 " + open + "缓存" + close + " 与 [1] 以及 [文档](https://x.y) 的差别"',
    '        assertEquals("见 缓存 与 [1] 以及 [文档](https://x.y) 的差别", text(raw))',
    '        assertEquals(listOf("缓存"), hits(raw))',
    '    }',
    '',
    '    @Test',
    '    fun severalHitsAreMarkedSeparately() {',
    '        val raw = open + "甲" + close + " 和 " + open + "乙" + close',
    '        assertEquals("甲 和 乙", text(raw))',
    '        assertEquals(listOf("甲", "乙"), hits(raw))',
    '    }',
    '',
    '    @Test',
    '    fun nothingIsLostWhenThereIsNoHit() {',
    '        val raw = "数组 a[0] 与 map[key] 的区别..."',
    '        assertEquals(raw, text(raw))',
    '        assertTrue(hits(raw).isEmpty())',
    '    }',
    '',
    '    @Test',
    '    fun emptySnippetYieldsNoSegment() {',
    '        assertTrue(SnippetMarkup.segments("").isEmpty())',
    '    }',
    '',
    '    @Test',
    '    fun danglingOpenMarkerKeepsTheRestOfTheText() {',
    '        val raw = "前缀 " + open + "尾巴"',
    '        assertEquals("前缀 尾巴", text(raw))',
    '    }',
    '',
    '    @Test',
    '    fun closeBeforeOpenKeepsTextUnmarked() {',
    '        val raw = close + "异常"',
    '        assertEquals("异常", text(raw))',
    '        assertTrue(hits(raw).isEmpty())',
    '    }',
    '}',
    '',
])

NEW_SNIPPET_BLOCK = NL.join([
    '    // rh547: 命中区间只认两个标记字符，正文（含方括号）原样显示；命中段再加粗，',
    '    // 不再只靠底色区分（灰度、色弱环境下底色几乎看不见）',
    '    val segments = remember(result.snippet) { SnippetMarkup.segments(result.snippet) }',
    '    val snippetText = buildAnnotatedString {',
    '        segments.forEach { segment ->',
    '            if (segment.matched) {',
    '                withStyle(SpanStyle(background = highlightColor, fontWeight = FontWeight.SemiBold)) {',
    '                    append(segment.text)',
    '                }',
    '            } else {',
    '                append(segment.text)',
    '            }',
    '        }',
    '    }',
])


def patch_fts(path):
    text = read(path)
    old = "                   simple_snippet(message_fts, 0, '[', ']', '...', 30) AS snippet"
    new = "                   simple_snippet(message_fts, 0, '" + OPEN + "', '" + CLOSE + "', '...', 30) AS snippet"
    text = replace_once(text, old, new, 'fts.snippet')
    write(path, text)


def patch_fts_marker(path):
    """在 search() 上方留一条 rh547 注释，作为本批在 FTS 文件里的幂等标记。"""
    text = read(path)
    old = '    suspend fun search('
    new = NL.join([
        '    // rh547: 片段标记换成正文不会出现的字符；查询兜底在仓库层统一做',
        '    suspend fun search(',
    ])
    text = replace_once(text, old, new, 'fts.search-marker')
    write(path, text)


def patch_repo(path):
    text = read(path)
    old = NL.join([
        '    suspend fun searchMessages(',
        '        keyword: String,',
        '        sort: MessageSearchSort = MessageSearchSort.RELEVANCE,',
        '    ) = messageFtsManager.search(keyword, sort)',
    ])
    new = NL.join([
        '    suspend fun searchMessages(',
        '        keyword: String,',
        '        sort: MessageSearchSort = MessageSearchSort.RELEVANCE,',
        '    ): List<MessageSearchResult> {',
        '        // rh547: 三个入口（搜索页 / conversation_search 工具 / Web 路由）都收敛到这里。',
        '        // FTS5 的 MATCH 遇到空表达式会直接抛异常（MATCH 空串就是语法错误），而',
        '        // 一个引号、一个括号、一串 emoji 都能让 jieba_query 返回空表达式。',
        '        if (!hasSearchableChar(keyword)) return emptyList()',
        '        return try {',
        '            messageFtsManager.search(keyword.trim(), sort)',
        '        } catch (e: kotlinx.coroutines.CancellationException) {',
        '            throw e',
        '        } catch (e: Exception) {',
        '            Log.w(TAG, "searchMessages failed", e)',
        '            emptyList()',
        '        }',
        '    }',
        '',
        '    // rh547: 至少要有一个字母/数字/汉字才算能搜，纯符号不交给 FTS5',
        '    private fun hasSearchableChar(keyword: String): Boolean = keyword.any { it.isLetterOrDigit() }',
    ])
    text = replace_once(text, old, new, 'repo.search')

    text = replace_once(
        text,
        'import me.rerere.rikkahub.data.db.fts.MessageSearchSort',
        NL.join([
            'import me.rerere.rikkahub.data.db.fts.MessageSearchResult',
            'import me.rerere.rikkahub.data.db.fts.MessageSearchSort',
        ]),
        'repo.imports',
    )
    write(path, text)


def patch_page(path):
    text = read(path)

    old = NL.join([
        '    val snippetText = buildAnnotatedString {',
        '        val snippet = result.snippet',
        '        var index = 0',
        '        while (index < snippet.length) {',
        "            val start = snippet.indexOf('[', index)",
        '            if (start == -1) {',
        '                append(snippet.substring(index))',
        '                break',
        '            }',
        '            if (start > index) {',
        '                append(snippet.substring(index, start))',
        '            }',
        "            val end = snippet.indexOf(']', start + 1)",
        '            if (end == -1) {',
        '                append(snippet.substring(start))',
        '                break',
        '            }',
        '            val matched = snippet.substring(start + 1, end)',
        '            withStyle(SpanStyle(background = highlightColor)) {',
        '                append(matched)',
        '            }',
        '            index = end + 1',
        '        }',
        '    }',
    ])
    text = replace_once(text, old, NEW_SNIPPET_BLOCK, 'page.snippet')

    text = replace_once(
        text,
        NL.join([
            '    Surface(',
            '        onClick = onClick,',
            '        color = CustomColors.listItemColors.containerColor,',
        ]),
        NL.join([
            '    Surface(',
            '        onClick = onClick,',
            '        modifier = Modifier.testTag(' + Q + 'rh547-search-result' + Q + '),',
            '        color = CustomColors.listItemColors.containerColor,',
        ]),
        'page.tag',
    )

    text = replace_once(
        text,
        'import androidx.compose.ui.text.SpanStyle',
        NL.join([
            'import androidx.compose.ui.platform.testTag',
            'import androidx.compose.ui.text.SpanStyle',
            'import androidx.compose.ui.text.font.FontWeight',
        ]),
        'page.imports',
    )
    write(path, text)


def patch_markers(path):
    text = read(path)
    if 'rh547' in text:
        return
    head = 'MARKERS = ['
    if text.count(head) != 1:
        fail('markers.head')
    i = text.index(head)
    j = text.index(NL + ']', i)
    add = NL.join([
        '',
        '    # rh547: 片段标记换字符 + 结果卡片 testTag',
        "    ('rh547 search result tag', 'rh547-search-result'),",
    ])
    write(path, text[:j] + add + text[j:])
def main():
    guard_ok = (
        os.path.exists(MARKUP)
        and os.path.exists(TEST)
        and ("simple_snippet(message_fts, 0, '" + OPEN) in read(FTS)
        and 'hasSearchableChar' in read(REPO)
        and 'SnippetMarkup.segments' in read(PAGE)
        and 'rh547-search-result' in read(MARKERS)
    )
    if guard_ok:
        print('SKIP rh547 (already applied)')
        sys.exit(0)

    if not ("simple_snippet(message_fts, 0, '" + OPEN) in read(FTS):
        patch_fts(FTS)
    if 'rh547' not in read(FTS):
        patch_fts_marker(FTS)
    if 'hasSearchableChar' not in read(REPO):
        patch_repo(REPO)
    if 'SnippetMarkup.segments' not in read(PAGE):
        patch_page(PAGE)
    if 'rh547-search-result' not in read(MARKERS):
        patch_markers(MARKERS)
    if not os.path.exists(MARKUP):
        write(MARKUP, MARKUP_SRC)
    if not os.path.exists(TEST):
        os.makedirs(os.path.dirname(TEST), exist_ok=True)
        write(TEST, TEST_SRC)

    for path in (FTS, REPO, PAGE, MARKUP, TEST):
        body = read(path)
        if 'rh547' not in body:
            fail('marker missing after patch: ' + path)
    print('RESULT:OK rh547')


if __name__ == '__main__':
    main()
