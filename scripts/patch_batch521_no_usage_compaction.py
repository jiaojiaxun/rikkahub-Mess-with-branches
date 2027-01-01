#!/usr/bin/env python3
"""rh521: C15 —— 服务端不报 usage 的模型，自动压缩过去等于不存在。

现状（ChatService.kt 里两处注释其实互相印证）：
  · 请求前那条路：`if (!force) return view` —— 自动压缩刻意不在请求前估算，
    只接受两种触发源：工具回合结束后「服务端报的 promptTokens」、或真正的
    context-limit 报错后强制重试。
  · 于是老代码写成 `if (actualPromptTokens == null || ...) null`：
    本地模型 / 自建网关基本不回 usage，这条判断直接把压缩闸门焊死，
    只能等上下文真的撑爆、报错、再整轮重来。

改法（只动「没有 usage」这一支，报 usage 的模型一个字节都不变）：
  · 有 usage  -> 仍然用 automaticCompactionTriggerTokens（原阈值）；
  · 没 usage  -> 换成 noUsageCompactionTriggerTokens：上下文窗口的 90%。
    90% 比用户设置的比例阈值更晚，意思是"不到快撑爆不压缩"，
    既不让估算变成常态触发，也不至于永远不触发。
  · 模型没填 contextLength 时仍然返回 null（保持旧行为），并在日志里说明原因。

零反斜杠：换行一律 chr(10)。
"""

import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
TARGET = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
MARKER = 'rh521'

OLD_GATE = NL.join([
    '                        val triggerTokens = automaticCompactionTriggerTokens(settings, model)',
    '                        if (actualPromptTokens == null ||',
    '                            triggerTokens == null ||',
    '                            nextRequestTokens < triggerTokens',
    '                        ) {',
    '                            null',
    '                        } else {',
    '                            Log.i(',
    '                                TAG,',
    '                                "Actual prompt usage reached compaction threshold after tool execution: " +',
    '                                    "$actualPromptTokens reported, $nextRequestTokens including tool results " +',
    '                                    ">= $triggerTokens",',
    '                            )',
    '',
])

NEW_GATE = NL.join([
    '                        val triggerTokens = automaticCompactionTriggerTokens(settings, model)',
    '                        // rh521: 不报 usage 的服务端（本地模型、自建网关）原来永远不压缩，',
    '                        // 只能等 context-limit 报错后整轮重来。这里补一条保守估算闸门：',
    '                        // 只在估算输入逼近上下文窗口时触发；报 usage 的模型行为完全不变。',
    '                        val effectiveTrigger = if (actualPromptTokens != null) {',
    '                            triggerTokens',
    '                        } else {',
    '                            noUsageCompactionTriggerTokens(model)',
    '                        }',
    '                        if (effectiveTrigger == null ||',
    '                            nextRequestTokens < effectiveTrigger',
    '                        ) {',
    '                            null',
    '                        } else {',
    '                            if (actualPromptTokens == null) {',
    '                                Log.i(',
    '                                    TAG,',
    '                                    "Provider reported no prompt usage; compacting on local estimate: " +',
    '                                        "$nextRequestTokens >= $effectiveTrigger",',
    '                                )',
    '                            }',
    '                            Log.i(',
    '                                TAG,',
    '                                "Actual prompt usage reached compaction threshold after tool execution: " +',
    '                                    "$actualPromptTokens reported, $nextRequestTokens including tool results " +',
    '                                    ">= $effectiveTrigger",',
    '                            )',
    '',
])

ANCHOR_HELPER = '    private fun automaticCompactionTriggerTokens(settings: Settings, model: Model): Int? =' + NL

HELPER = NL.join([
    '    /**',
    '     * rh521: 估算闸门，只给「服务端不报 usage」的模型用。',
    '     * 取上下文窗口的 90%：比用户设置的比例阈值更晚，目的是让"本来永远不会压缩"的',
    '     * 模型在撑爆之前有一次机会，而不是把估算变成常态触发。',
    '     * 模型没填 contextLength 时返回 null，保持旧行为。',
    '     */',
    '    private fun noUsageCompactionTriggerTokens(model: Model): Int? {',
    '        val length = model.contextLength?.takeIf { it > 0 } ?: return null',
    '        return (length.toLong() * 90L / 100L).coerceAtLeast(1L).toInt()',
    '    }',
    '',
    '',
])


def fail(msg):
    print('::error title=rh521::' + msg)
    sys.exit(0)


MARKERS = 'scripts/verify_apk_markers.py'
MARKER_NEEDLE = 'Provider reported no prompt usage'
MARKER_LINE = ('    (' + chr(39) + 'no-usage compaction fallback' + chr(39) + ', '
               + chr(39) + MARKER_NEEDLE + chr(39) + '),')


def add_marker():
    """把这条功能写进包内标记表；表被别的批次改动过也能落位（插在最后一个元组后面）。"""
    full = os.path.join(ROOT, MARKERS)
    if not os.path.exists(full):
        print('::warning title=rh521::missing ' + MARKERS)
        return
    text = io.open(full, encoding='utf-8').read()
    if MARKER_NEEDLE in text:
        return
    lines = text.split(NL)
    last = -1
    for i, l in enumerate(lines):
        t = l.strip()
        if t.startswith('(' + chr(39)) and t.endswith('),'):
            last = i
    if last < 0:
        print('::warning title=rh521::no tuple anchor in marker table')
        return
    lines.insert(last + 1, MARKER_LINE)
    io.open(full, 'w', encoding='utf-8').write(NL.join(lines))
    print('rh521: marker added')


def main():
    full = os.path.join(ROOT, TARGET)
    if not os.path.exists(full):
        fail('missing ' + TARGET)
        return
    src = io.open(full, encoding='utf-8').read()
    if MARKER in src:
        print('SKIP rh521 (already applied)')
        return

    if src.count(OLD_GATE) != 1:
        fail('gate anchor count=' + str(src.count(OLD_GATE)))
        return
    if src.count(ANCHOR_HELPER) != 1:
        fail('helper anchor count=' + str(src.count(ANCHOR_HELPER)))
        return

    src = src.replace(ANCHOR_HELPER, HELPER + ANCHOR_HELPER, 1)
    src = src.replace(OLD_GATE, NEW_GATE, 1)
    io.open(full, 'w', encoding='utf-8').write(src)
    add_marker()
    print('rh521: no-usage compaction fallback (90% of context window)')
    print('rh521: done')


main()
