#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh515: 让「导入分享对话」认得出平台导出的 .md 文件。

现状（审查结论）：SharedConversation.kt 里的 decodeMarkdown 只认一种格式——
本应用自己导出的 `**User**:` / `**Assistant**:`（来自 ui.pages.chat.Export.kt）。
用户手里真正多的是这类文件：

    # {标题}
    > 来源: {分享链接}
    > 平台: {doubao|deepseek|kimi|qwen|zhipu|wenxin}
    > 导出时间: ...
    ## 👤 用户
    *2026-12-30 09:12:31*      <- DeepSeek/Kimi 有，豆包/文心没有
    {正文，原样 Markdown}
    ---
    ## 🤖 助手
    ...

拿这种文件去导入，现在会直接报「不是 RikkaHub 聊天 Markdown 分享文件」。

三条实测出来的硬规则（写错任何一条都会把消息切烂）：
1. `---` 不能当分隔线。它既是消息分隔线，也是 AI 自己画水平线的写法，正文里就有。
2. 正文自带 `#`/`##` 标题，甚至自带「## 用户」。所以只认「整行 # + 角色词」，
   并且要跳过代码块内部的行（代码块里真会有字符串 "## 用户"）。
3. 消息头下面那行斜体时间戳是可选的，缺了必须能正常接。

实现方式：不用正则（Kotlin 正则里的转义容易被粘贴吃掉），改成按行扫描 + 字符判定。
判定顺序与 tools/sim_import_md.py 完全一致，那份影子实现在真实样本 + 5 组变异上 16/16 通过。
"""

import io
import os
import sys

ROOT = os.getcwd()
SHARED = 'app/src/main/java/me/rerere/rikkahub/data/export/SharedConversation.kt'
CHAT_PAGE = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'
MARKERS = 'scripts/verify_apk_markers.py'
INDEX = 'scripts/README-batches.md'
NL = chr(10)

HELPERS = '''/* rh515-import-md: 导入文件的识别层
 * 原来的 decodeMarkdown 只认本应用导出的 **User**: / **Assistant**:。
 * 用户手里多的文件是平台导出模板：
 *   # 标题
 *   > 来源: ... / > 平台: ... / > 导出时间: ...
 *   ## 👤 用户
 *   *2026-12-30 09:12:31*      <- DeepSeek/Kimi 有，豆包/文心没有
 *   正文（原样 Markdown，可能自带 # / ## / --- / 代码块）
 *   ---
 *   ## 🤖 助手
 * 三条硬规则：--- 不当分隔线；只认整行「# + 角色词」且跳过代码块内部；斜体时间戳可有可无。
 */
private const val SHARED_MARKDOWN_HELP =
    "没认出对话消息头。支持 ## 👤 用户 / ## 🤖 助手（平台导出模板），也支持 **User**: / **Assistant**:（本应用导出）"

private enum class MarkdownSpeaker { USER, ASSISTANT }

private val markdownUserLabels = setOf("用户", "user", "human", "我", "提问", "问题")
private val markdownAssistantLabels = setOf("助手", "ai", "assistant", "模型", "bot", "深度思考", "回答", "答")
private val markdownNonEmojiFirst = setOf('#', '*', '-', '|', '>', '`', '_', '(', ')', '[', ']')

private fun markdownNormalize(text: String): String {
    val bom = 0xFEFF.toChar()
    val cr = 13.toChar()
    val lf = 10.toChar()
    val noBom = if (text.isNotEmpty() && text[0] == bom) text.substring(1) else text
    return noBom.replace(cr.toString() + lf.toString(), lf.toString()).replace(cr, lf)
}

private fun markdownClassify(label: String): MarkdownSpeaker? {
    val key = label.lowercase()
    return when {
        markdownUserLabels.contains(key) -> MarkdownSpeaker.USER
        markdownAssistantLabels.contains(key) -> MarkdownSpeaker.ASSISTANT
        else -> null
    }
}

private fun markdownHeaderRole(line: String): MarkdownSpeaker? {
    val text = line.trim()
    if (text.isEmpty()) return null
    if (text.startsWith(">")) return null
    if (text.startsWith("```") || text.startsWith("~~~")) return null
    if (text.startsWith("**")) {
        if (text.startsWith("**User**")) return MarkdownSpeaker.USER
        if (text.startsWith("**Assistant**")) return MarkdownSpeaker.ASSISTANT
        return null
    }
    val hashCount = text.takeWhile { it == '#' }.length
    if (hashCount == 0) {
        val first = text[0]
        if (first.isLetter() || markdownNonEmojiFirst.contains(first)) return null
        val label = text.filter { it.isLetter() }
        if (label.isEmpty() || label.length > 12) return null
        return markdownClassify(label)
    }
    val label = text.substring(hashCount).trim().filter { it.isLetter() }
    if (label.isEmpty() || label.length > 12) return null
    return markdownClassify(label)
}

private fun markdownIsTimestamp(line: String): Boolean {
    val core = line.trim().trim('*', '_').trim()
    if (core.isEmpty()) return false
    if (core.count { it.isDigit() } < 8) return false
    return core.all {
        it.isDigit() || it == '-' || it == '/' || it == ':' || it == ' ' || it == 'T' || it == '.'
    }
}

'''

OLD_DECODE = '''    private fun decodeMarkdown(text: String): Conversation {
        val title = markdownTitleRegex.find(text)?.groupValues?.get(1)?.trim().orEmpty()
        val headers = markdownMessageRegex.findAll(text).toList()
        require(headers.isNotEmpty()) { "不是 RikkaHub 聊天 Markdown 分享文件" }

        val nodes = headers.mapIndexedNotNull { index, header ->
            val bodyStart = header.range.last + 1
            val bodyEnd = headers.getOrNull(index + 1)?.range?.first ?: text.length
            val body = text.substring(bodyStart, bodyEnd)
                .trim()
                .removeSuffix("---")
                .trim()
            if (body.isBlank()) null else {
                val message = if (header.groupValues[1] == "User") {
                    UIMessage.user(body)
                } else {
                    UIMessage.assistant(body)
                }
                MessageNode(id = Uuid.random(), messages = listOf(message), selectIndex = 0)
            }
        }
        require(nodes.isNotEmpty()) { "分享文件中没有聊天消息" }
        return Conversation(
            id = Uuid.random(),
            assistantId = Uuid.random(),
            title = title.ifBlank { "Imported chat" },
            messageNodes = nodes,
        )
    }'''

NEW_DECODE = '''    /**
     * rh515-import-md: 同时认「平台导出模板」与本应用旧导出格式。
     *
     * 判定顺序与 tools/sim_import_md.py 一致：先按消息头切块（跳过代码块内部），
     * 再逐块剥掉块尾的 --- 与可选时间戳，正文原样保留，不做任何 Markdown 清洗。
     */
    private fun decodeMarkdown(text: String): Conversation {
        val lf = 10.toChar()
        val lines = markdownNormalize(text).split(lf)
        val roles = lines.map { markdownHeaderRole(it) }
        val firstHeader = roles.indexOfFirst { it != null }
        if (firstHeader < 0) {
            throw IllegalArgumentException(SHARED_MARKDOWN_HELP)
        }

        val title = lines.subList(0, firstHeader)
            .map { it.trim() }
            .firstOrNull { it.startsWith("# ") && !it.startsWith("## ") }
            ?.substring(2)?.trim()
            .orEmpty()

        val blocks = mutableListOf<Pair<MarkdownSpeaker, MutableList<String>>>()
        var inFence = false
        for (index in firstHeader until lines.size) {
            val raw = lines[index]
            val trimmed = raw.trim()
            if (trimmed.startsWith("```") || trimmed.startsWith("~~~")) {
                inFence = !inFence
                blocks.lastOrNull()?.second?.add(raw)
                continue
            }
            val role = roles[index]
            if (!inFence && role != null) {
                blocks.add(role to mutableListOf<String>())
                continue
            }
            blocks.lastOrNull()?.second?.add(raw)
        }

        val nodes = blocks.mapNotNull { block ->
            val body = block.second
            while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)
            if (body.isNotEmpty() && body.last().trim() == "---") {
                body.removeAt(body.size - 1)
                while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)
            }
            while (body.isNotEmpty() && body.first().isBlank()) body.removeAt(0)
            if (body.isNotEmpty() && markdownIsTimestamp(body.first())) {
                body.removeAt(0)
                while (body.isNotEmpty() && body.first().isBlank()) body.removeAt(0)
            }
            val content = body.joinToString(lf.toString()).trimEnd(lf)
            if (content.isBlank()) return@mapNotNull null
            val message = if (block.first == MarkdownSpeaker.USER) {
                UIMessage.user(content)
            } else {
                UIMessage.assistant(content)
            }
            MessageNode(id = Uuid.random(), messages = listOf(message), selectIndex = 0)
        }
        require(nodes.isNotEmpty()) { "分享文件中没有聊天消息" }
        return Conversation(
            id = Uuid.random(),
            assistantId = Uuid.random(),
            title = title.ifBlank { "Imported chat" },
            messageNodes = nodes,
        )
    }'''

ANCHOR_OBJECT = 'object SharedConversationCodec {'

PICKER_OLD = 'sharedConversationImportLauncher.launch(arrayOf("text/*", "application/json"))'
PICKER_NEW = 'sharedConversationImportLauncher.launch(arrayOf("text/*", "application/json", "application/octet-stream")) // rh515: 有些文件管理器把 .md 报成 octet-stream'

MARKER_OLD = "    ('app inventory tool', 'app_inventory'),"
MARKER_NEW = MARKER_OLD + NL + "    ('markdown platform import', '## 🤖 助手'),"

INDEX_OLD = '| 511 | `patch_batch511_app_inventory.py` | rh511: 新工具 app_inventory，列出应用/Activity 并能点开。 |'
INDEX_NEW = INDEX_OLD + NL + '| 515 | `patch_batch515_import_markdown.py` | rh515: 导入分享对话认平台导出 .md（## 👤 用户 / ## 🤖 助手）。 |'


def fail(msg):
    print('::error title=rh515::' + msg)
    sys.exit(0)


def replace_once(path, old, new, label):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        fail(label + ' missing ' + path)
        return
    text = io.open(full, encoding='utf-8').read()
    count = text.count(old)
    if count != 1:
        fail(label + ' anchor count=' + str(count) + ' in ' + path)
    io.open(full, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('rh515: patched ' + path + ' :: ' + label)


def main():
    shared = os.path.join(ROOT, SHARED)
    if not os.path.exists(shared):
        fail('missing ' + SHARED)
        return
    if 'rh515-import-md' in io.open(shared, encoding='utf-8').read():
        print('SKIP rh515 (already applied)')
        sys.exit(0)

    replace_once(SHARED, ANCHOR_OBJECT, HELPERS + ANCHOR_OBJECT, 'helpers')
    replace_once(SHARED, OLD_DECODE, NEW_DECODE, 'decodeMarkdown')
    replace_once(CHAT_PAGE, PICKER_OLD, PICKER_NEW, 'file picker mime')
    replace_once(MARKERS, MARKER_OLD, MARKER_NEW, 'apk marker')
    replace_once(INDEX, INDEX_OLD, INDEX_NEW, 'batch index')

    print('rh515: done')


main()
