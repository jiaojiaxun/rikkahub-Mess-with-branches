#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh510: 压缩链路的四处硬伤（不动总体架构，只补闸门）。

全部依据 tools/audit_compaction_chain.py 的 C1/C2/C3/C4 四条 FAIL：

C4 工具轮里的自动压缩没有任何兜底。同一件事在 context-limit 分支里是用 runCatching 包着的
   （ChatService.kt:1836-1839），而 onAfterToolExecution 里是裸调用（1516 起）。压缩可能抛的
   东西有六种：8 分钟超时(TimeoutCancellationException)、压缩模型没配、provider 被禁用、
   前缀在压缩期间被改动、摘要没生成出来、12 轮 reduce 没收敛。任意一种都会让整轮生成作废——
   工具已经执行完、结果已经落库，用户却只看到一张"生成出错"。修法：包 runCatching，
   失败就当作没压过（返回 null，沿用原上下文继续这一轮），并且记一条日志。

C1 分块是死代码。`fullSourceGroups = listOf(fullSources)` 的 size 恒为 1，
   `size > MAX_FULL_CONTEXT_MAP_GROUPS` 永远为假，于是 partitionSources / mapSourceText /
   inputBudgetTokens / COMPACTION_MAX_REQUEST_OUTPUT_TOKENS / 12 轮 reduce 全部跟着失效：
   历史再长也只发一个请求，而超过压缩模型预算的请求必失败——最需要压缩的时候必崩。
   修法用最保守的形状：先量一下整段装不装得下，装得下仍然一次请求（不改变现有开销），
   装不下才按既有分块逻辑切。量的时候逐条累加，不拼大字符串，避免翻倍占内存。

C2 摘要长度没有闸门。单组压缩走的是 `summaries.size == 1` 分支，模型吐多长就直接落库
   （2778-2785）。target 只是提示词里的一个数字，模型可以写 3 倍。摘要太长有两个后果：
   压缩后仍然超阈值、于是每 2 分钟冷却一过就再压一次；以及摘要本身把上下文又撑大。
   修法：算出来的摘要超过目标的两倍（且超过 reduce 输入预算）就当作需要归并，扔回既有的
   多轮 reduce 流程，那里本来就有 12 轮上限兜着。

C3 输出预算没有上限。请求处是 `maxTokens = requestedTargetTokens`（2670），而
   COMPACTION_MAX_REQUEST_OUTPUT_TOKENS(16384) 只死在上面的分块分支里；手动压缩的输入框
   能填到 9999999k 且不做收敛。修法：请求时按 16384 收敛，手动入口按同一口径收敛。
"""

import io
import os
import sys

ROOT = os.getcwd()
SVC = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
INDEX_PATH = 'scripts/README-batches.md'

NL = chr(10)

HOOK_OLD = '''                onAfterToolExecution = { generatedMessages ->
                    if (messageRange != null || !settings.enableAutoCompaction) {
                        null
                    } else {'''
HOOK_NEW = '''                onAfterToolExecution = { generatedMessages ->
                    if (messageRange != null || !settings.enableAutoCompaction) {
                        null
                    } else runCatching {'''

HOOK_END_OLD = '''                            compactedMessageView = compacted
                            compacted.messages
                        }
                    }
                },'''
HOOK_END_NEW = '''                            compactedMessageView = compacted
                            compacted.messages
                        }
                    }.onFailure { error ->
                        // rh510: 压缩失败不能连累这一轮。工具已经跑完、结果已经落库，
                        // 继续用未压缩的上下文把这一轮说完，比整轮作废强。
                        Log.w(TAG, "Auto compaction failed; continuing this turn uncompacted", error)
                    }.getOrNull()
                },'''

CHUNK_OLD = '''        val fullSources = messagesToCompress.map(ContextCompactionPlanner::sourceText)
        val fullSourceGroups = listOf(fullSources) // rhSingleCompress: 单请求不分块'''

CHUNK_NEW = '''        val fullSources = messagesToCompress.map(ContextCompactionPlanner::sourceText)
        // rh510: 先量整段装不装得下。装得下仍然走原来的"一次请求"（rhSingleCompress 的本意，
        // 不改变普通情况的请求数与开销）；装不下才按既有分块逻辑切，不然这个请求必然超限。
        // 逐条累加而不 join 成大字符串，避免为了估价把整段历史再复制一份。
        val fullSourceTokens = fullSources.sumOf {
            ContextCompactionPlanner.estimateTokens(it).toLong()
        }
        val fullSourceGroups = if (fullSourceTokens <= mapInputBudgetTokens.toLong()) {
            listOf(fullSources)
        } else {
            ContextCompactionPlanner.partitionSources(
                sources = fullSources,
                maxInputTokens = mapInputBudgetTokens,
            ).ifEmpty { listOf(fullSources) }
        }'''

SIZE_GATE_OLD = '''            if (
                summaries.size == 1 ||
                ContextCompactionPlanner.estimateTokens(combinedSummary) <= mapInputBudgetTokens
            ) {'''
SIZE_GATE_NEW = '''            // rh510: 摘要不该无条件接受。单组压缩不经过 reduce，模型吐多长都会直接落库；
            // 超过目标两倍（且超过归并预算）时按"还需要再归并一轮"处理，让下面既有的
            // 多轮 reduce（上限 12 轮）去处理，而不是把过长的摘要塞回上下文。
            val summaryCeiling = maxOf(
                mapInputBudgetTokens,
                modelSummaryTargetTokens * 2,
            )
            if (
                summaries.size == 1 &&
                ContextCompactionPlanner.estimateTokens(combinedSummary) <= summaryCeiling
            ) {
                finalSummary = combinedSummary
                continue
            }
            if (
                summaries.size > 1 &&
                ContextCompactionPlanner.estimateTokens(combinedSummary) <= mapInputBudgetTokens
            ) {'''

MAXTOK_OLD = '''            val compactionParams = backgroundTextGenerationParams(model).copy(
                maxTokens = requestedTargetTokens,
            )'''
MAXTOK_NEW = '''            // rh510: 输出预算按上限收敛。手动输入框允许填到 9999999k，直接照抄会请求一个
            // 超出模型 maxOutput 的上限，多数 provider 会 400 而不是截断。
            val compactionParams = backgroundTextGenerationParams(model).copy(
                maxTokens = requestedTargetTokens
                    .coerceAtMost(COMPACTION_MAX_REQUEST_OUTPUT_TOKENS),
            )'''

MANUAL_OLD = '''                generateAndStoreCompaction(
                    conversation = latestConversation,
                    settings = settingsStore.settingsFlow.first(),
                    messagesToCompress = messagesToCompress,
                    rawTailStartIndex = rawTailStartIndex,
                    additionalPrompt = additionalPrompt,
                    targetTokens = targetTokens.coerceAtLeast(1),
                    isAuto = false,
                )'''
MANUAL_NEW = '''                generateAndStoreCompaction(
                    conversation = latestConversation,
                    settings = settingsStore.settingsFlow.first(),
                    messagesToCompress = messagesToCompress,
                    rawTailStartIndex = rawTailStartIndex,
                    additionalPrompt = additionalPrompt,
                    // rh510: 手动入口同样按上限收敛，避免用户填 9999999k 时先撞 provider。
                    targetTokens = targetTokens
                        .coerceIn(1, COMPACTION_MAX_REQUEST_OUTPUT_TOKENS),
                    isAuto = false,
                )'''

INDEX_OLD = '| 509 | `patch_batch509_bubble_fit.py` | rh509: 英文/大字号下字数标签被挤掉、宽度抖动，标题加 weight 并动画。 |'
INDEX_NEW = INDEX_OLD + NL + '| 510 | `patch_batch510_compaction_guards.py` | rh510: 压缩失败不再作废整轮；摘要长度、输出预算、分块三道闸门。 |'


def fail(msg):
    print('::error title=rh510::' + msg)
    sys.exit(0)


def replace_once(path, old, new, label):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        fail(label + ' missing file ' + path)
        return
    text = io.open(full, encoding='utf-8').read()
    count = text.count(old)
    if count != 1:
        fail(label + ' anchor count=' + str(count) + ' in ' + path)
    io.open(full, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('rh510: patched ' + path + ' :: ' + label)


def main():
    text = io.open(os.path.join(ROOT, SVC), encoding='utf-8').read()
    if 'rh510' in text:
        print('SKIP rh510 (already applied)')
        sys.exit(0)

    replace_once(SVC, HOOK_OLD, HOOK_NEW, 'auto compaction runCatching (open)')
    replace_once(SVC, HOOK_END_OLD, HOOK_END_NEW, 'auto compaction runCatching (close)')
    replace_once(SVC, CHUNK_OLD, CHUNK_NEW, 'chunk only when oversized')
    replace_once(SVC, SIZE_GATE_OLD, SIZE_GATE_NEW, 'summary length gate')
    replace_once(SVC, MAXTOK_OLD, MAXTOK_NEW, 'output budget clamp (auto path)')
    replace_once(SVC, MANUAL_OLD, MANUAL_NEW, 'output budget clamp (manual path)')
    replace_once(INDEX_PATH, INDEX_OLD, INDEX_NEW, 'batch index')

    print('rh510: done')


main()
