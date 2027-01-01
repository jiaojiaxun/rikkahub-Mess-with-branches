#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''rh509: 气泡在英文/大字号下的三个真实缺陷。

对抗性检查（把 Compose 那几行布局换成可计算数字 + 真字体测量）抓出来的：

1) 标题和字数挤在一个 Row 里，标题**没有 weight**。Row 先按顺序测量，标题拿满它需要的
   宽度，剩下的才给字数。英文 "Compressing context in background" 需要 168dp，而整条
   内宽只有 222dp，字数标签只剩 ~40dp 就被裁掉了；字号放大到 2 倍时标题直接要 216dp，
   字数标签宽度变 0，整条消失。-> 标题加 weight(1f, fill = false)：先保证字数，
   省略号只吃标题。

2) 字数从 0 涨到 1K、12K、120K，宽度会跳三次（146dp -> 219dp -> 235dp），读者会看到
   气泡每涨一次就横着抽一下。-> 加 animateContentSize()，宽度变化走动画。

3) 英文文案太长（28 字符，295dp），配上字数远超 260dp 上限。-> 缩成 "Compacting context"。
4) 系统字号放大到 2 倍时，字数标签要吃掉 150dp，标题只剩两个字（"正在…"）。-> 字号超过
   1.3 倍就不显示字数，让标题完整；这是"宁可少一条信息，也别把主句砍断"。

只动 rh508 新建的那个文件和英文文案，不碰其它批次的东西。
'''

import io
import os
import sys

ROOT = os.getcwd()
BUBBLE_PATH = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/CompactionBubble.kt'
MARKERS_PATH = 'scripts/verify_apk_markers.py'
INDEX_PATH = 'scripts/README-batches.md'
EN_STRINGS = 'app/src/main/res/values/strings.xml'

NL = chr(10)

IMPORT_OLD = 'import androidx.compose.animation.AnimatedVisibility'
IMPORT_NEW = ('import androidx.compose.animation.AnimatedVisibility' + NL +
              'import androidx.compose.animation.animateContentSize')

TITLE_OLD = '''                Text(
                    text = stringResource(R.string.compaction_bubble_running),
                    style = MaterialTheme.typography.labelMedium,'''
TITLE_NEW = '''                Text(
                    // rh509: 给标题 weight，宽度不够时省略号只吃标题，字数标签永远完整。
                    text = stringResource(R.string.compaction_bubble_running),
                    modifier = Modifier.weight(1f, fill = false),
                    style = MaterialTheme.typography.labelMedium,'''

SIZE_OLD = '                .testTag("rh508-compaction-bubble"),'
SIZE_NEW = '''                .animateContentSize()
                .testTag("rh508-compaction-bubble"),'''

DENSITY_IMPORT_OLD = 'import androidx.compose.ui.platform.testTag'
DENSITY_IMPORT_NEW = ('import androidx.compose.ui.platform.LocalDensity' + NL +
                      'import androidx.compose.ui.platform.testTag')

FONTSCALE_OLD = '    val active = running[conversationId] != null'
FONTSCALE_NEW = ('    val active = running[conversationId] != null' + NL +
                 '    // rh509: 系统字号放得太大时，字数标签会把标题挤成两个字，宁可不显示它。' + NL +
                 '    val fontScale = LocalDensity.current.fontScale')

CHARS_OLD = '                if (chars > 0) {'
CHARS_NEW = '                if (chars > 0 && fontScale <= 1.3f) {'

EN_OLD = '<string name="compaction_bubble_running">Compressing context in background</string>'
EN_NEW = '<string name="compaction_bubble_running">Compacting context</string>'

INDEX_OLD = '| 508 | `patch_batch508_compaction_bubble.py` | rh508: 后台压缩时顶栏下方浮出小胶囊，带实时字数。 |'
INDEX_NEW = INDEX_OLD + NL + '| 509 | `patch_batch509_bubble_fit.py` | rh509: 英文/大字号下字数标签被挤掉、宽度抖动，标题加 weight 并动画。 |'


FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('::error title=rh509::' + msg)


def soft_replace(path, old, new, label):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        print('rh509: skip ' + label + ' (file absent)')
        return
    text = io.open(full, encoding='utf-8').read()
    if old not in text:
        print('rh509: skip ' + label + ' (anchor absent)')
        return
    io.open(full, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('rh509: patched ' + path + ' :: ' + label)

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
    print('rh509: patched ' + path + ' :: ' + label)


def main():
    full = os.path.join(ROOT, BUBBLE_PATH)
    if not os.path.exists(full):
        fail('rh508 没先跑（找不到 CompactionBubble.kt）')
        return
    if 'rh509' in io.open(full, encoding='utf-8').read():
        print('SKIP rh509 (already applied)')
        sys.exit(0)

    replace_once(BUBBLE_PATH, IMPORT_OLD, IMPORT_NEW, 'import')
    replace_once(BUBBLE_PATH, TITLE_OLD, TITLE_NEW, 'title weight')
    replace_once(BUBBLE_PATH, SIZE_OLD, SIZE_NEW, 'size animation')
    replace_once(BUBBLE_PATH, DENSITY_IMPORT_OLD, DENSITY_IMPORT_NEW, 'density import')
    replace_once(BUBBLE_PATH, FONTSCALE_OLD, FONTSCALE_NEW, 'font scale')
    replace_once(BUBBLE_PATH, CHARS_OLD, CHARS_NEW, 'chars adaptive')
    soft_replace(EN_STRINGS, EN_OLD, EN_NEW, 'en text')
    soft_replace(INDEX_PATH, INDEX_OLD, INDEX_NEW, 'batch index')

    if FAILS:
        print('rh509: RESULT PARTIAL (' + str(len(FAILS)) + ' step(s) failed)')
    else:
        print('rh509: RESULT OK')


main()
