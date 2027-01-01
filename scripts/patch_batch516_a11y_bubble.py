#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''
batch516: accessibility semantics for the background-compaction UI.

Two independent edits, each skipped safely if its file is not there:

1) CompactionBubble.kt (created by batch508, tweaked by batch509): the capsule is
   pure visuals, so with TalkBack on, a background compaction is silent. Give the
   capsule one node: polite live region + the same label as the visible title, so
   the screen reader says it once when it appears and never talks over the user.
   clearAndSetSemantics also stops the pulsing dot from being announced.

2) CompactionStreamPreview.kt (inside the compress dialog): mark the title as a
   heading so screen-reader users can jump straight to the running compaction.
   The streamed body stays readable on purpose: it changes every token, and a live
   region there would interrupt the user continuously.

Ordering matters: CI applies patch_batch508 then 509 then this one, so anchors are
matched after batch509 has already added weight/animateContentSize to the capsule.
Runs with no arguments too (CI calls patch scripts with no argv), using cwd as root.
'''
import io
import os
import sys

NL = chr(10)
Q = chr(34)

BUBBLE = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/CompactionBubble.kt'
PREVIEW = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/CompactionStreamPreview.kt'

IMPORT_ANCHOR = 'import androidx.compose.ui.platform.testTag'
IMPORTS = [
    'import androidx.compose.ui.semantics.LiveRegionMode',
    'import androidx.compose.ui.semantics.clearAndSetSemantics',
    'import androidx.compose.ui.semantics.contentDescription',
    'import androidx.compose.ui.semantics.liveRegion',
]

ACTIVE = '    val active = running[conversationId] != null'
LABEL_LINE = '    val label = stringResource(R.string.compaction_bubble_running)'

TITLE_OLD = '                    text = stringResource(R.string.compaction_bubble_running),'
TITLE_NEW = '                    text = label,'

TESTTAG_OLD = '                .testTag(' + Q + 'rh508-compaction-bubble' + Q + '),'
SEMANTICS = NL.join([
    '                .testTag(' + Q + 'rh508-compaction-bubble' + Q + ')',
    '                .clearAndSetSemantics {',
    '                    liveRegion = LiveRegionMode.Polite',
    '                    contentDescription = label',
    '                },',
])

PREVIEW_TITLE_OLD = NL.join([
    '            Text(',
    '                text = stringResource(R.string.compaction_stream_title),',
    '                style = MaterialTheme.typography.labelMedium,',
    '                color = MaterialTheme.colorScheme.primary,',
    '            )',
])
PREVIEW_TITLE_NEW = NL.join([
    '            Text(',
    '                text = stringResource(R.string.compaction_stream_title),',
    '                style = MaterialTheme.typography.labelMedium,',
    '                color = MaterialTheme.colorScheme.primary,',
    '                modifier = Modifier.semantics { heading() },',
    '            )',
])


def read(root, rel):
    p = os.path.join(root, rel)
    if not os.path.exists(p):
        return None
    return io.open(p, encoding='utf-8').read()


def write(root, rel, text):
    io.open(os.path.join(root, rel), 'w', encoding='utf-8').write(text)


def patch_bubble(root):
    text = read(root, BUBBLE)
    if text is None:
        return 'SKIP (no CompactionBubble.kt, batch508 absent)'
    if 'clearAndSetSemantics' in text:
        return 'already applied'
    for anchor, why in ((ACTIVE, 'active flag'), (TITLE_OLD, 'title text'), (TESTTAG_OLD, 'testTag')):
        if anchor not in text:
            return 'FAIL anchor missing: ' + why
    if IMPORT_ANCHOR not in text:
        return 'FAIL anchor missing: testTag import'

    text = text.replace(TITLE_OLD, TITLE_NEW, 1)

    idx = text.find(ACTIVE)
    line_end = text.find(NL, idx)
    text = text[:line_end] + NL + LABEL_LINE + text[line_end:]

    text = text.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + NL + NL.join(IMPORTS), 1)
    text = text.replace(TESTTAG_OLD, SEMANTICS, 1)
    write(root, BUBBLE, text)
    return 'OK (1 capsule)'


def patch_preview(root):
    text = read(root, PREVIEW)
    if text is None:
        return 'SKIP (no CompactionStreamPreview.kt)'
    if 'Modifier.semantics { heading() }' in text:
        return 'already applied'
    if PREVIEW_TITLE_OLD not in text:
        return 'FAIL anchor missing: preview title'
    head = 'import androidx.compose.ui.semantics.heading'
    sem = 'import androidx.compose.ui.semantics.semantics'
    if head not in text:
        text = text.replace('import androidx.compose.ui.res.stringResource',
                            'import androidx.compose.ui.res.stringResource' + NL + head + NL + sem, 1)
    text = text.replace(PREVIEW_TITLE_OLD, PREVIEW_TITLE_NEW, 1)
    write(root, PREVIEW, text)
    return 'OK (1 heading)'


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    r1 = patch_bubble(root)
    r2 = patch_preview(root)
    print('a11y bubble: ' + r1)
    print('a11y heading: ' + r2)
    bad = 'FAIL' in r1 or 'FAIL' in r2
    print('RESULT: ' + ('FAIL' if bad else 'OK'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
