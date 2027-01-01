#!/usr/bin/env python3
"""rh521b: 把 rh521 的估算闸门改成「先听用户，再谈兜底」。

rh521 给「服务端不报 usage」的模型加了 90% 窗口闸门，但把用户在设置里
显式填的结对阈值（TOKENS 模式）也一并盖掉了：用户写「32k 就压」，实际却要
等到窗口 90% 才动。结对阈值是用户亲手下的指令，不该被兜底逻辑降级。

改成：
  · TOKENS 模式 -> 直接用 automaticCompactionTriggerTokens（用户写的数）；
  · PERCENT 模式 -> 仍然取上下文窗口的 90%（比例阈值本身是"占比"，
    对不报 usage 的模型按 90% 兜底，比让人等到报错更合理）；
  · 模型没填 contextLength -> null，保持旧行为。

零反斜杠：换行一律 chr(10)。
"""

import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
TARGET = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
MARKER = 'rh521b'

OLD_HELPER = NL.join([
    '    private fun noUsageCompactionTriggerTokens(model: Model): Int? {',
    '        val length = model.contextLength?.takeIf { it > 0 } ?: return null',
    '        return (length.toLong() * 90L / 100L).coerceAtLeast(1L).toInt()',
    '    }',
])

NEW_HELPER = NL.join([
    '    private fun noUsageCompactionTriggerTokens(settings: Settings, model: Model): Int? {',
    '        // rh521b: 用户在设置里显式写死的结对 token 闸门优先，兜底逻辑不许改写它。',
    '        if (settings.autoCompactionThresholdMode == AutoCompactionThresholdMode.TOKENS) {',
    '            return automaticCompactionTriggerTokens(settings, model)',
    '        }',
    '        val length = model.contextLength?.takeIf { it > 0 } ?: return null',
    '        return (length.toLong() * 90L / 100L).coerceAtLeast(1L).toInt()',
    '    }',
])

OLD_CALL = '                            noUsageCompactionTriggerTokens(model)'
NEW_CALL = '                            noUsageCompactionTriggerTokens(settings, model)'


def fail(msg):
    print('::error title=rh521b::' + msg)
    sys.exit(0)


def main():
    full = os.path.join(ROOT, TARGET)
    if not os.path.exists(full):
        fail('missing ' + TARGET)
        return
    src = io.open(full, encoding='utf-8').read()
    if MARKER in src:
        print('SKIP rh521b (already applied)')
        return
    if src.count(OLD_HELPER) != 1:
        fail('helper anchor count=' + str(src.count(OLD_HELPER)))
        return
    if src.count(OLD_CALL) != 1:
        fail('call anchor count=' + str(src.count(OLD_CALL)))
        return
    src = src.replace(OLD_HELPER, NEW_HELPER, 1)
    src = src.replace(OLD_CALL, NEW_CALL, 1)
    io.open(full, 'w', encoding='utf-8').write(src)
    print('rh521b: TOKENS 模式按用户阈值，PERCENT 模式才用 90% 兜底')
    print('rh521b: done')


main()
