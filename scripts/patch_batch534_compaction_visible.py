#!/usr/bin/env python3
# rh534: 压缩"看不出结果"。
#   1) 手动压缩跑完只把摘要存库，聊天里什么都不出现（"窗口一关、什么都没变"）。
#      现在成功后会把摘要卡贴到压缩边界那条消息上，并回读验证一次。
#   2) 自动压缩的卡原来只认"正在生成的那条消息"，找不到就整张静默丢弃 → 退到最后一条助手消息。
#   3) 卡片以前只有一行标题、展开是空的。摘要本来就在 output 里，改成展开给一行小字、点开看全文。
#   4) updateCurrentMessages 按序号回写节点：上下文被摘要替换后生成结果只剩"尾巴"，
#      按序号写会把前半截节点整个改写，摘要边界随之失效并被静默清空 → 先按消息 id 对齐。
#   5) 摘要生效时打一行日志，能确认"到底替换了没有"。
import io
import os
import sys

KT = "app/src/main/java/me/rerere/rikkahub"
PRESENT = KT + "/data/ai/ContextCompactionPresentation.kt"
CHAT = KT + "/service/ChatService.kt"
CONV = KT + "/data/model/Conversation.kt"
TOOLUI = KT + "/ui/components/message/tools/ContextCompactionToolUI.kt"
VERIFY = "scripts/verify_apk_markers.py"

TQ = chr(34)
NL = chr(10)


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def one(text, anchor, where):
    n = text.count(anchor)
    if n != 1:
        print("rh534: anchor not unique (" + str(n) + ") at " + where)
        sys.exit(2)


TOOLUI_LINES = [
    "package me.rerere.rikkahub.ui.components.message.tools",
    "",
    "import androidx.compose.foundation.layout.Arrangement",
    "import androidx.compose.foundation.layout.Column",
    "import androidx.compose.foundation.layout.fillMaxHeight",
    "import androidx.compose.foundation.layout.fillMaxWidth",
    "import androidx.compose.foundation.layout.padding",
    "import androidx.compose.foundation.rememberScrollState",
    "import androidx.compose.foundation.verticalScroll",
    "import androidx.compose.material3.MaterialTheme",
    "import androidx.compose.material3.Text",
    "import androidx.compose.runtime.Composable",
    "import androidx.compose.runtime.remember",
    "import androidx.compose.ui.Modifier",
    "import androidx.compose.ui.graphics.vector.ImageVector",
    "import androidx.compose.ui.res.stringResource",
    "import androidx.compose.ui.text.style.TextOverflow",
    "import androidx.compose.ui.unit.dp",
    "import me.rerere.ai.ui.UIMessagePart",
    "import me.rerere.hugeicons.HugeIcons",
    "import me.rerere.hugeicons.stroke.MagicWand01",
    "import me.rerere.rikkahub.R",
    "import me.rerere.rikkahub.data.ai.ContextCompactionPresentation",
    "",
    "/** Renders context compression as an informative, non-interactive tool step. */",
    "internal object ContextCompactionToolUI : ToolUIRenderer {",
    "    override val toolName: String = ContextCompactionPresentation.TOOL_NAME",
    "",
    "    override fun icon(context: ToolUIContext): ImageVector = HugeIcons.MagicWand01",
    "",
    "    @Composable",
    "    override fun title(context: ToolUIContext): String =",
    "        stringResource(R.string.setting_model_page_prompt_compress)",
    "",
    "    // rh534: 以前这里只有一行标题，展开也是空的，压缩完等于什么都没看到。",
    "    //   摘要一直在 output 里，读出来显示即可。",
    "    override fun hasSummary(context: ToolUIContext): Boolean =",
    "        compactionSummaryText(context).isNotBlank()",
    "",
    "    @Composable",
    "    override fun Summary(context: ToolUIContext) {",
    "        val summary = remember(context.tool) { compactionSummaryText(context) }",
    "        if (summary.isBlank()) return",
    "        val headline = summary.lineSequence()",
    "            .firstOrNull { it.isNotBlank() }",
    "            ?.trim()",
    "            .orEmpty()",
    "        val replaced = context.arguments",
    "            .getStringContent(" + TQ + "replaced_nodes" + TQ + ")",
    "            ?.toIntOrNull() ?: 0",
    "        val label = if (replaced > 0) " + TQ + "已替换前 " + TQ + " + replaced + " + TQ + " 条" + TQ + " else " + TQ + "已压缩" + TQ,
    "        Text(",
    "            text = label + " + TQ + " · 摘要 " + TQ + " + summary.length + " + TQ + " 字" + TQ + ",",
    "            style = MaterialTheme.typography.labelSmall,",
    "            color = MaterialTheme.colorScheme.onSurfaceVariant,",
    "            maxLines = 1,",
    "            overflow = TextOverflow.Ellipsis,",
    "            modifier = Modifier.fillMaxWidth(),",
    "        )",
    "    }",
    "",
    "    @Composable",
    "    override fun Preview(context: ToolUIContext, onDismissRequest: () -> Unit) {",
    "        val summary = remember(context.tool) { compactionSummaryText(context) }",
    "        Column(",
    "            modifier = Modifier",
    "                .fillMaxHeight(0.8f)",
    "                .padding(16.dp)",
    "                .verticalScroll(rememberScrollState()),",
    "            verticalArrangement = Arrangement.spacedBy(10.dp),",
    "        ) {",
    "            Text(",
    "                text = stringResource(R.string.setting_model_page_prompt_compress),",
    "                style = MaterialTheme.typography.headlineSmall,",
    "            )",
    "            Text(",
    "                text = " + TQ + "这段摘要就是后面请求里替换掉前面那些消息的内容，" + TQ + " +",
    "                    " + TQ + "原始消息依然留在本地记录里，不会被删。" + TQ + ",",
    "                style = MaterialTheme.typography.labelSmall,",
    "                color = MaterialTheme.colorScheme.onSurfaceVariant,",
    "            )",
    "            Text(",
    "                text = if (summary.isBlank()) " + TQ + "这张卡没有带摘要内容" + TQ + " else summary,",
    "                style = MaterialTheme.typography.bodyMedium,",
    "            )",
    "        }",
    "    }",
    "}",
    "",
    "private fun compactionSummaryText(context: ToolUIContext): String =",
    "    context.tool.output",
    "        .filterIsInstance<UIMessagePart.Text>()",
    "        .joinToString(" + TQ + chr(92) + "n" + TQ + ") { it.text }",
    "",
]

TOOLUI_TEXT = NL.join(TOOLUI_LINES)


def main():
    if not os.path.isdir(KT):
        print("rh534: app source tree not found")
        sys.exit(2)

    # 1) 展示工具支持 mode（默认 automatic，老调用点不用改）
    present = read(PRESENT)
    if "mode: String" in present:
        print("rh534: presentation already parameterized")
    else:
        a1 = "    fun createTool(compaction: ConversationCompaction): UIMessagePart.Tool = UIMessagePart.Tool("
        one(present, a1, "createTool signature")
        present = present.replace(
            a1,
            "    fun createTool(" + NL
            + "        compaction: ConversationCompaction," + NL
            + "        mode: String = " + TQ + "automatic" + TQ + "," + NL
            + "        replacedNodes: Int = 0," + NL
            + "    ): UIMessagePart.Tool = UIMessagePart.Tool(",
            1,
        )
        a2 = "            put(" + TQ + "mode" + TQ + ", JsonPrimitive(" + TQ + "automatic" + TQ + "))"
        one(present, a2, "mode field")
        present = present.replace(
            a2,
            "            put(" + TQ + "mode" + TQ + ", JsonPrimitive(mode))" + NL
            + "            put(" + TQ + "replaced_nodes" + TQ + ", JsonPrimitive(replacedNodes))",
            1,
        )
        write(PRESENT, present)
        print("rh534: presentation createTool(mode, replacedNodes)")

    # 2+3) 服务层：卡片兜底 + 手动卡 + 生效日志
    chat = read(CHAT)
    if "手动压缩摘要上屏" in chat:
        print("rh534: chat service already patched")
    else:
        auto_old = NL.join([
            "    private fun attachAutomaticCompactionPresentation(",
            "        conversationId: Uuid,",
            "        messageId: Uuid,",
            "        compaction: ConversationCompaction,",
            "    ) {",
            "        updateConversationState(conversationId) { current ->",
            "            ContextCompactionPresentation.attachToMessage(",
            "                conversation = current,",
            "                messageId = messageId,",
            "                tool = ContextCompactionPresentation.createTool(compaction),",
            "            )",
            "        }",
            "    }",
        ])
        auto_new = NL.join([
            "    private fun attachAutomaticCompactionPresentation(",
            "        conversationId: Uuid,",
            "        messageId: Uuid,",
            "        compaction: ConversationCompaction,",
            "    ) {",
            "        updateConversationState(conversationId) { current ->",
            "            // rh534: 触发压缩的那条消息可能已经不在了（重生成、切分支、末尾是工具消息），",
            "            //   原来直接原样返回 → 整张压缩卡静默消失。这里退到最后一条助手消息再贴。",
            "            val target = current.messageNodes.firstOrNull { node ->",
            "                node.messages.any { message -> message.id == messageId }",
            "            } ?: current.messageNodes.lastOrNull { node ->",
            "                node.currentMessage.role == MessageRole.ASSISTANT",
            "            }",
            "            if (target == null) {",
            "                current",
            "            } else {",
            "                ContextCompactionPresentation.attachToMessage(",
            "                    conversation = current,",
            "                    messageId = target.currentMessage.id,",
            "                    tool = ContextCompactionPresentation.createTool(",
            "                        compaction = compaction,",
            "                        replacedNodes = current.messageNodes",
            "                            .indexOfFirst { it.id == compaction.sourceEndNodeId } + 1,",
            "                    ),",
            "                )",
            "            }",
            "        }",
            "    }",
            "",
            "    /**",
            "     * rh534: 手动压缩以前只把摘要写进库，聊天里什么都看不到。这里把摘要卡贴到压缩边界",
            "     * （被摘要覆盖的最后那条消息）上，落库后立刻回读验证一次，确认摘要真的生效。",
            "     */",
            "    private suspend fun attachManualCompactionPresentation(",
            "        conversationId: Uuid,",
            "        compaction: ConversationCompaction,",
            "    ) {",
            "        val current = getConversationFlow(conversationId).value",
            "        val boundaryIndex = current.messageNodes.indexOfFirst { node ->",
            "            node.id == compaction.sourceEndNodeId",
            "        }",
            "        val boundaryNode = current.messageNodes.getOrNull(boundaryIndex)",
            "        if (boundaryNode == null) {",
            "            Log.w(TAG, " + TQ + "手动压缩完成，但边界消息已不在会话里，摘要卡跳过" + TQ + ")",
            "            return",
            "        }",
            "        // 卡片只有挂在助手消息上才有地方显示；边界那条若是用户消息就往前收一条。",
            "        val cardNode = current.messageNodes.subList(0, boundaryIndex + 1)",
            "            .lastOrNull { it.currentMessage.role == MessageRole.ASSISTANT }",
            "            ?: boundaryNode",
            "        val updated = ContextCompactionPresentation.attachToMessage(",
            "            conversation = current,",
            "            messageId = cardNode.currentMessage.id,",
            "            tool = ContextCompactionPresentation.createTool(",
            "                compaction = compaction,",
            "                mode = " + TQ + "manual" + TQ + ",",
            "                replacedNodes = current.messageNodes",
            "                    .indexOfFirst { it.id == compaction.sourceEndNodeId } + 1,",
            "            ),",
            "        )",
            "        if (updated != current) {",
            "            saveConversation(conversationId, updated)",
            "        }",
            "        val view = ContextCompactionView.build(getConversationFlow(conversationId).value, compaction)",
            "        if (view.compaction != null) {",
            "            Log.i(",
            "                TAG,",
            "                " + TQ + "手动压缩摘要上屏：" + TQ + " + view.rawTailStartIndex + " + TQ + " 条消息被摘要替换，摘要 " + TQ + " +",
            "                    compaction.summary.length + " + TQ + " 字" + TQ + ",",
            "            )",
            "        } else {",
            "            Log.w(TAG, " + TQ + "手动压缩摘要已存入，但边界解析不了，下次请求仍会用完整历史" + TQ + ")",
            "        }",
            "    }",
        ])
        one(chat, auto_old, "auto attach helper")
        chat = chat.replace(auto_old, auto_new, 1)

        manual_old = NL.join([
            "                generateAndStoreCompaction(",
            "                    conversation = latestConversation,",
            "                    settings = settingsStore.settingsFlow.first(),",
            "                    messagesToCompress = messagesToCompress,",
            "                    rawTailStartIndex = rawTailStartIndex,",
            "                    additionalPrompt = additionalPrompt,",
            "                    // rh510: 手动入口同样按上限收敛，避免用户填 9999999k 时先撞 provider。",
            "                    targetTokens = targetTokens",
            "                        .coerceIn(1, COMPACTION_MAX_REQUEST_OUTPUT_TOKENS),",
            "                    isAuto = false,",
            "                )",
            "                Unit",
        ])
        manual_new = NL.join([
            "                val compaction = generateAndStoreCompaction(",
            "                    conversation = latestConversation,",
            "                    settings = settingsStore.settingsFlow.first(),",
            "                    messagesToCompress = messagesToCompress,",
            "                    rawTailStartIndex = rawTailStartIndex,",
            "                    additionalPrompt = additionalPrompt,",
            "                    // rh510: 手动入口同样按上限收敛，避免用户填 9999999k 时先撞 provider。",
            "                    targetTokens = targetTokens",
            "                        .coerceIn(1, COMPACTION_MAX_REQUEST_OUTPUT_TOKENS),",
            "                    isAuto = false,",
            "                )",
            "                attachManualCompactionPresentation(conversationId, compaction)",
            "                Unit",
        ])
        one(chat, manual_old, "manual compress block")
        chat = chat.replace(manual_old, manual_new, 1)

        load_old = NL.join([
            "        val view = ContextCompactionView.build(conversation, compaction)",
            "        if (view.compaction == null) {",
        ])
        load_new = NL.join([
            "        val view = ContextCompactionView.build(conversation, compaction)",
            "        if (view.compaction != null) {",
            "            Log.i(",
            "                TAG,",
            "                " + TQ + "摘要已生效，替换前 " + TQ + " + view.rawTailStartIndex + " + TQ + " 条，本次请求实际发送 " + TQ + " +",
            "                    view.messages.size + " + TQ + " 条" + TQ + ",",
            "            )",
            "        }",
            "        if (view.compaction == null) {",
        ])
        one(chat, load_old, "loadCompactedMessageView body")
        chat = chat.replace(load_old, load_new, 1)
        write(CHAT, chat)
        print("rh534: chat service patched (manual card + fallback + log)")

    # 4) 压缩卡把摘要显示出来
    write(TOOLUI, TOOLUI_TEXT)
    print("rh534: compaction card now shows summary")

    # 5) updateCurrentMessages 先按消息 id 对齐，再退回序号
    conv = read(CONV)
    if "rh534: 先按消息 id" in conv:
        print("rh534: updateCurrentMessages already id-aware")
    else:
        old = NL.join([
            "    fun updateCurrentMessages(messages: List<UIMessage>): Conversation {",
            "        val newNodes = this.messageNodes.toMutableList()",
            "",
            "        messages.forEachIndexed { index, message ->",
            "            val node = newNodes",
            "                .getOrElse(index) { message.toMessageNode() }",
            "",
        ])
        new = NL.join([
            "    fun updateCurrentMessages(messages: List<UIMessage>): Conversation {",
            "        val newNodes = this.messageNodes.toMutableList()",
            "",
            "        messages.forEachIndexed { index, message ->",
            "            // rh534: 先按消息 id 找它本来属于哪个节点。上下文被摘要替换后，生成结果只剩",
            "            //   " + TQ + "尾巴 + 新内容" + TQ + "，纯按序号回写会把被摘要覆盖的前半截节点整个改写，",
            "            //   摘要边界随之失效并被静默清掉。找不到同名 id 时才退回序号（重生成/新消息）。",
            "            val matchedIndex = newNodes.indexOfFirst { node ->",
            "                node.messages.any { candidate -> candidate.id == message.id }",
            "            }",
            "            val targetIndex = if (matchedIndex >= 0) matchedIndex else index",
            "            val node = newNodes",
            "                .getOrElse(targetIndex) { message.toMessageNode() }",
            "",
        ])
        one(conv, old, "updateCurrentMessages head")
        conv = conv.replace(old, new, 1)
        old_tail = NL.join([
            "            // 更新newNodes",
            "            if (index > newNodes.lastIndex) {",
            "                newNodes.add(newNode)",
            "            } else {",
            "                newNodes[index] = newNode",
            "            }",
        ])
        new_tail = NL.join([
            "            // 更新newNodes",
            "            if (targetIndex > newNodes.lastIndex) {",
            "                newNodes.add(newNode)",
            "            } else {",
            "                newNodes[targetIndex] = newNode",
            "            }",
        ])
        one(conv, old_tail, "updateCurrentMessages tail")
        conv = conv.replace(old_tail, new_tail, 1)
        write(CONV, conv)
        print("rh534: updateCurrentMessages now id-first")

    # 6) 标记表
    verify_text = read(VERIFY)
    if "manual compaction card" in verify_text:
        print("rh534: markers already extended")
    else:
        anchor = "    ('cron rearmed after restore', '重排定时任务'),"
        one(verify_text, anchor, "verify table")
        verify_text = verify_text.replace(
            anchor,
            anchor + NL
            + "    ('manual compaction card', '手动压缩摘要上屏')," + NL
            + "    ('compaction applies on load', '摘要已生效，替换前')," + NL
            + "    ('compaction card shows summary', '原始消息依然留在本地记录里'),",
            1,
        )
        write(VERIFY, verify_text)
        print("rh534: marker table extended to 66")


if __name__ == "__main__":
    main()
