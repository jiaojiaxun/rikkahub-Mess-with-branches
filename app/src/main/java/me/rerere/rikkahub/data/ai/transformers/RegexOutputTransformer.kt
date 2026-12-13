package me.rerere.rikkahub.data.ai.transformers

import me.rerere.ai.core.MessageRole
import me.rerere.ai.ui.UIMessage
import me.rerere.ai.ui.UIMessagePart
import me.rerere.rikkahub.data.model.AssistantAffectScope
import me.rerere.rikkahub.data.model.replaceRegexes
import org.koin.core.component.KoinComponent

object RegexOutputTransformer : OutputMessageTransformer, KoinComponent {
    override suspend fun visualTransform(
        ctx: TransformerContext,
        messages: List<UIMessage>,
    ): List<UIMessage> {
        val assistant = ctx.assistant
        if (assistant.regexes.isEmpty()) return messages // No regexes, return original messages
        // batch422: only the message currently being produced.
        // generateText() hands this transformer the whole conversation, not the reply in
        // flight. Rewriting every assistant message here used to prefix the entire stored
        // history on each turn, and to show a rewritten history that the database did not
        // contain. The streaming path keeps the live reply last, so last() is the only
        // message this hook is entitled to touch.
        val last = messages.lastOrNull() ?: return messages
        if (last.role != MessageRole.ASSISTANT) return messages
        val scope = AssistantAffectScope.ASSISTANT
        return messages.dropLast(1) + last.copy(
            parts = last.parts.map { part ->
                when (part) {
                    is UIMessagePart.Text -> {
                        part.copy(text = part.text.replaceRegexes(assistant, scope, visual = false))
                    }

                    // Reasoning is deliberately left alone: an output regex is
                    // meant to shape the visible reply, not the model's thinking.
                    else -> part
                }
            }
        )
    }

    // batch420: commit the rewrite.
    // Same pass as visualTransform, but this hook runs after generation finished and
    // its result is what gets stored. Without it the prefix exists only on screen and
    // the model never learns it said it.
    //
    // This is a post-hoc rewrite, not a prefill: the model does not start its reply
    // from the prefix, it starts from whatever it chose. What changes is the stored
    // transcript, so on the next turn the prefix is part of the assistant history the
    // model reads back and continues from. This codebase has no assistant-prefill
    // channel, so this is the strongest form available here.
    override suspend fun onGenerationFinish(
        ctx: TransformerContext,
        messages: List<UIMessage>,
    ): List<UIMessage> = visualTransform(ctx, messages)
}
