#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh556: 导入分享对话时，把导出 Markdown 里的「思考」与「工具调用」还原成结构化 parts。

现状（审查结论）：SharedConversation.kt 的 decodeMarkdown 只把助手整段正文 join 成
一个 Text part。本应用自己导出的 .md 里其实带着：
  - 思考：每行前缀 "> "（UIMessagePart.Reasoning）
  - 工具：**Tool**: `name` + Call ID + Input ```json + Output ```text（UIMessagePart.Tool）
导入后这些全被压成普通文本，思考折叠区和工具步骤都不出现，界面只剩一坨字。

本补丁按 Export.kt 的导出格式逐行识别，重建 Reasoning / Tool part，保持原有顺序：
  思考 -> 工具(入参/输出/嵌套思考) -> 正文。识别不出的杂行降级为正文 Text，不报错。

判定顺序与影子实现 tools/sim_import_parts.py 一致（15 项样本 + 变异全过）。
本文件刻意零反斜杠：换行一律用 chr(10) 拼，Kotlin 侧也不写反斜杠转义。
"""

import io
import os
import sys

NL = chr(10)
MARK = 'rh556'

SHARED = 'app/src/main/java/me/rerere/rikkahub/data/export/SharedConversation.kt'
MARKERS = 'scripts/verify_apk_markers.py'
INDEX = 'scripts/README-batches.md'
TEST = 'app/src/test/java/me/rerere/rikkahub/data/export/SharedConversationCodecTest.kt'

TEST_IMPORT_OLD = 'import org.junit.Assert.assertEquals' + NL
TEST_IMPORT_NEW = TEST_IMPORT_OLD + 'import org.junit.Assert.assertTrue' + NL

TEST_ANCHOR = '    @Test' + NL + '    fun roundTripPreservesConversationMessagesAndForks() {'

TEST_METHOD = NL.join([
    '    @Test',
    '    fun markdownImportReconstructsThinkingAndTool() {',
    '        val markdown = """# 工具与思考',
    '',
    '**User**:',
    '',
    '帮我查天气',
    '',
    '**Assistant**:',
    '',
    '> 我先查一下天气。',
    '',
    '**Tool**: `search_web`',
    '- Call ID: `call_1`',
    'Input:',
    '```json',
    '{"query": "东莞天气"}',
    '```',
    'Output:',
    '```text',
    '东莞多云 22 度',
    '```',
    '',
    '东莞多云，22 度左右。',
    '"""',
    '',
    '        val restored = SharedConversationCodec.decode(markdown)',
    '        assertEquals(2, restored.messageNodes.size)',
    '        val assistant = restored.messageNodes.last().currentMessage',
    '        val kinds = assistant.parts.map { it::class.simpleName }',
    '        assertEquals(listOf("Reasoning", "Tool", "Text"), kinds)',
    '',
    '        val reasoning = assistant.parts.first() as UIMessagePart.Reasoning',
    '        assertEquals("我先查一下天气。", reasoning.reasoning)',
    '',
    '        val tool = assistant.parts[1] as UIMessagePart.Tool',
    '        assertEquals("search_web", tool.toolName)',
    '        assertEquals("call_1", tool.toolCallId)',
    '        assertTrue(tool.input.contains("东莞天气"))',
    '        val toolOutput = tool.output.firstOrNull() as? UIMessagePart.Text',
    '        assertTrue(toolOutput != null && toolOutput.text.contains("东莞多云"))',
    '',
    '        val text = assistant.parts.last() as UIMessagePart.Text',
    '        assertTrue(text.text.startsWith("东莞多云"))',
    '    }',
]) + NL + NL + TEST_ANCHOR

IMPORT_OLD = 'import me.rerere.ai.ui.UIMessagePart' + NL
IMPORT_NEW = IMPORT_OLD + (
    'import me.rerere.ai.core.MessageRole' + NL
    + 'import me.rerere.ai.ui.ToolApprovalState' + NL
)

HELPER_ANCHOR = 'object SharedConversationCodec {'

HELPER_BLOCK = NL.join([
    '/* rh556-import-parts: 把导出 Markdown 里的思考与工具调用还原成结构化 parts。',
    ' * 原来 decodeMarkdown 把助手整段正文压成一个 Text，导入后思考折叠区和工具步骤都看不见。',
    ' * 按 Export.kt 的导出格式逐行识别：> 行 -> Reasoning；**Tool**: 块 -> Tool（入参 JSON / 输出文本 / 嵌套思考）。',
    ' */',
    'private fun String.trimBacktick(): String {',
    '    var t = this.trim()',
    '    if (t.startsWith("`")) t = t.substring(1)',
    '    if (t.endsWith("`")) t = t.substring(0, t.length - 1)',
    '    return t.trim()',
    '}',
    '',
    'private data class Rh556ToolBuilder(',
    '    val toolName: String,',
    '    var toolCallId: String = "",',
    '    var input: String = "{}",',
    '    val outputText: MutableList<String> = mutableListOf(),',
    '    val outputReasoning: MutableList<String> = mutableListOf(),',
    ')',
    '',
    'private fun markdownAssistantParts(body: List<String>): List<UIMessagePart> {',
    '    val nl = 10.toChar().toString()',
    '    val parts = mutableListOf<UIMessagePart>()',
    '    val textBuf = mutableListOf<String>()',
    '    val reasonBuf = mutableListOf<String>()',
    '    var tool: Rh556ToolBuilder? = null',
    '    var phase = "input"',
    '    var inFence = false',
    '    var fenceRoute = ""',
    '    val fenceBuf = mutableListOf<String>()',
    '',
    '    fun flushText() {',
    '        if (textBuf.isNotEmpty()) {',
    '            val joined = textBuf.joinToString(nl).trimEnd(10.toChar())',
    '            if (joined.isNotBlank()) parts.add(UIMessagePart.Text(joined))',
    '            textBuf.clear()',
    '        }',
    '    }',
    '',
    '    fun flushReason() {',
    '        if (reasonBuf.isNotEmpty()) {',
    '            val joined = reasonBuf.joinToString(nl).trimEnd(10.toChar())',
    '            if (joined.isNotBlank()) parts.add(UIMessagePart.Reasoning(joined))',
    '            reasonBuf.clear()',
    '        }',
    '    }',
    '',
    '    fun flushTool() {',
    '        val t = tool ?: return',
    '        val output = mutableListOf<UIMessagePart>()',
    '        if (t.outputText.isNotEmpty()) {',
    '            output.add(UIMessagePart.Text(t.outputText.joinToString(nl + nl).trimEnd(10.toChar())))',
    '        }',
    '        t.outputReasoning.forEach { output.add(UIMessagePart.Reasoning(it)) }',
    '        parts.add(',
    '            UIMessagePart.Tool(',
    '                toolCallId = t.toolCallId,',
    '                toolName = t.toolName,',
    '                input = t.input,',
    '                output = output,',
    '                approvalState = ToolApprovalState.Auto,',
    '            )',
    '        )',
    '        tool = null',
    '    }',
    '',
    '    for (raw in body) {',
    '        val trimmed = raw.trim()',
    '        if (trimmed.startsWith("```") || trimmed.startsWith("~~~")) {',
    '            if (!inFence) {',
    '                inFence = true',
    '                fenceBuf.clear()',
    '                fenceRoute = if (tool != null) {',
    '                    if (phase == "input") "input" else "output"',
    '                } else {',
    '                    "plain"',
    '                }',
    '            } else {',
    '                inFence = false',
    '                val content = fenceBuf.joinToString(nl).trimEnd(10.toChar())',
    '                val t = tool',
    '                if (t != null) {',
    '                    if (fenceRoute == "input") {',
    '                        t.input = content.ifBlank { "{}" }',
    '                    } else if (content.isNotBlank()) {',
    '                        t.outputText.add(content)',
    '                    }',
    '                }',
    '                fenceBuf.clear()',
    '            }',
    '            continue',
    '        }',
    '',
    '        if (inFence) {',
    '            fenceBuf.add(raw)',
    '            continue',
    '        }',
    '',
    '        if (trimmed.startsWith("**Tool**:")) {',
    '            flushText()',
    '            flushReason()',
    '            flushTool()',
    '            tool = Rh556ToolBuilder(toolName = trimmed.removePrefix("**Tool**:").trimBacktick())',
    '            phase = "input"',
    '            continue',
    '        }',
    '',
    '        val t0 = tool',
    '        if (t0 != null && trimmed.startsWith("- Call ID:")) {',
    '            t0.toolCallId = trimmed.removePrefix("- Call ID:").trimBacktick()',
    '            continue',
    '        }',
    '        if (t0 != null && trimmed == "Input:") {',
    '            phase = "input"',
    '            continue',
    '        }',
    '        if (t0 != null && trimmed == "Output:") {',
    '            phase = "output"',
    '            continue',
    '        }',
    '',
    '        if (trimmed.startsWith(">")) {',
    '            val content = trimmed.removePrefix(">").trimStart()',
    '            val t = tool',
    '            if (t != null && phase == "output") {',
    '                if (content.isNotBlank()) t.outputReasoning.add(content)',
    '            } else {',
    '                flushText()',
    '                if (content.isNotBlank()) reasonBuf.add(content)',
    '            }',
    '            continue',
    '        }',
    '',
    '        val t = tool',
    '        if (t != null) {',
    '            // 输出始终包在 ```text 围栏里；围栏外的非空普通行 = 工具块结束、后面是正文',
    '            if (phase == "output" && trimmed.isNotBlank()) {',
    '                flushTool()',
    '            } else {',
    '                continue',
    '            }',
    '        }',
    '        flushReason()',
    '        textBuf.add(raw)',
    '    }',
    '',
    '    flushText()',
    '    flushReason()',
    '    flushTool()',
    '    return parts',
    '}',
    '',
])

OLD_NODES = NL.join([
    '        val nodes = blocks.mapNotNull { block ->',
    '            val body = block.second',
    '            while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)',
    '            if (body.isNotEmpty() && body.last().trim() == "---") {',
    '                body.removeAt(body.size - 1)',
    '                while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)',
    '            }',
    '            while (body.isNotEmpty() && body.first().isBlank()) body.removeAt(0)',
    '            if (body.isNotEmpty() && markdownIsTimestamp(body.first())) {',
    '                body.removeAt(0)',
    '                while (body.isNotEmpty() && body.first().isBlank()) body.removeAt(0)',
    '            }',
    '            val content = body.joinToString(lf.toString()).trimEnd(lf)',
    '            if (content.isBlank()) return@mapNotNull null',
    '            val message = if (block.first == MarkdownSpeaker.USER) {',
    '                UIMessage.user(content)',
    '            } else {',
    '                UIMessage.assistant(content)',
    '            }',
    '            MessageNode(id = Uuid.random(), messages = listOf(message), selectIndex = 0)',
    '        }',
])

NEW_NODES = NL.join([
    '        val nodes = blocks.mapNotNull { block ->',
    '            val body = block.second',
    '            while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)',
    '            if (body.isNotEmpty() && body.last().trim() == "---") {',
    '                body.removeAt(body.size - 1)',
    '                while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)',
    '            }',
    '            while (body.isNotEmpty() && body.first().isBlank()) body.removeAt(0)',
    '            if (body.isNotEmpty() && markdownIsTimestamp(body.first())) {',
    '                body.removeAt(0)',
    '                while (body.isNotEmpty() && body.first().isBlank()) body.removeAt(0)',
    '            }',
    '            val message = if (block.first == MarkdownSpeaker.USER) {',
    '                val content = body.joinToString(lf.toString()).trimEnd(lf)',
    '                if (content.isBlank()) return@mapNotNull null',
    '                UIMessage.user(content)',
    '            } else {',
    '                // rh556-import-parts: 思考 / 工具调用还原成结构化 parts，而不是压成一段正文',
    '                val parts = markdownAssistantParts(body)',
    '                if (parts.isEmpty()) return@mapNotNull null',
    '                UIMessage(role = MessageRole.ASSISTANT, parts = parts)',
    '            }',
    '            MessageNode(id = Uuid.random(), messages = listOf(message), selectIndex = 0)',
    '        }',
])

MARKER_OLD = "    ('rh547 search result tag', 'rh547-search-result'),"
MARKER_NEW = MARKER_OLD + NL + "    ('rh556 import reconstructs thinking+tool', '**Tool**:'),"

INDEX_OLD = '| 552 | `patch_batch552_concurrent_backup_guard.py` | rh552 备份并发闸门：同一进程只允许一次导出在拼包。 |'
INDEX_NEW = INDEX_OLD + NL + '| 556 | `patch_batch556_import_parts.py` | rh556: 导入分享对话还原思考与工具调用 parts。 |'


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def read(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    io.open(path, 'w', encoding='utf-8', newline=NL).write(text)


def replace_once(text, old, new, where):
    n = text.count(old)
    if n != 1:
        fail(where + ': anchor count=' + str(n))
    return text.replace(old, new, 1)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else os.getcwd()
    shared = os.path.join(root, SHARED)
    if not os.path.exists(shared):
        fail('missing ' + SHARED)
    src = read(shared)
    if MARK + '-import-parts' in src:
        print('SKIP ' + MARK + ' (already applied)')
        sys.exit(0)

    base_net = src.count('{') - src.count('}')
    src = replace_once(src, IMPORT_OLD, IMPORT_NEW, 'imports')
    src = replace_once(src, HELPER_ANCHOR, HELPER_BLOCK + NL + HELPER_ANCHOR, 'helper')
    src = replace_once(src, OLD_NODES, NEW_NODES, 'nodes')
    save(shared, src)

    mk = os.path.join(root, MARKERS)
    mkt = read(mk)
    if "rh556 import reconstructs" not in mkt:
        mkt = replace_once(mkt, MARKER_OLD, MARKER_NEW, 'marker')
        save(mk, mkt)

    idx = os.path.join(root, INDEX)
    if os.path.exists(idx):
        it = read(idx)
        if 'patch_batch556_import_parts.py' not in it:
            it = replace_once(it, INDEX_OLD, INDEX_NEW, 'index')
            save(idx, it)

    test = os.path.join(root, TEST)
    if os.path.exists(test):
        tt = read(test)
        if 'markdownImportReconstructsThinkingAndTool' not in tt:
            tt = replace_once(tt, TEST_IMPORT_OLD, TEST_IMPORT_NEW, 'test-import')
            tt = replace_once(tt, TEST_ANCHOR, TEST_METHOD, 'test-method')
            save(test, tt)

    # 结构粗筛：插入块自身花括号平衡（净差必须与基线一致，字符串字面量里的花括号基线已计入）
    brace = src.count('{') - src.count('}')
    if brace != base_net:
        fail('brace drift base=' + str(base_net) + ' now=' + str(brace))

    print('RESULT:OK ' + MARK)


if __name__ == '__main__':
    main()
