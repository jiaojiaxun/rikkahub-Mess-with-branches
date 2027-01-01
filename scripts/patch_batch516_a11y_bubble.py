#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''
batch516: give the in-flight compaction preview real accessibility semantics.

Repo reality check (2027-01-01): the earlier CompactionBubble.kt no longer
exists on fix/batch1; the running-compaction UI that actually ships is
ui/components/ai/CompactionStreamPreview.kt. So this patch targets that file
and marks its title line as a heading, so screen readers can jump straight to
the “compacting” card and announce where they landed. The streamed body text
stays fully readable: no clearAndSetSemantics and no live region, because the
body changes on every token and a live region there would talk over the user.
'''
import io, os, sys

REL = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/CompactionStreamPreview.kt'
NL = chr(10)

I_SEM = 'import androidx.compose.ui.semantics.semantics'
I_HEAD = 'import androidx.compose.ui.semantics.heading'

OLD_TITLE = NL.join([
    '            Text(',
    '                text = stringResource(R.string.compaction_stream_title),',
    '                style = MaterialTheme.typography.labelMedium,',
    '                color = MaterialTheme.colorScheme.primary,',
    '            )',
])

NEW_TITLE = NL.join([
    '            Text(',
    '                text = stringResource(R.string.compaction_stream_title),',
    '                style = MaterialTheme.typography.labelMedium,',
    '                color = MaterialTheme.colorScheme.primary,',
    '                modifier = Modifier.semantics { heading() },',
    '            )',
])


def main():
    if len(sys.argv) < 2:
        print('usage: patch_batch516_a11y_bubble.py <tree>')
        return 2
    root = sys.argv[1]
    path = os.path.join(root, REL)
    if not os.path.exists(path):
        print('a11y heading: SKIP ' + REL + ' not found (nothing to do)')
        print('RESULT: SKIP')
        return 0

    text = io.open(path, encoding='utf-8').read()
    if 'Modifier.semantics { heading() }' in text:
        print('a11y heading: already applied')
        print('RESULT: OK')
        return 0

    if OLD_TITLE not in text:
        print('a11y heading: FAIL title block not found in ' + REL)
        print('RESULT: FAIL')
        return 0

    anchor = 'import androidx.compose.ui.res.stringResource'
    if I_HEAD not in text:
        if I_SEM in text:
            text = text.replace(I_SEM, I_HEAD + NL + I_SEM, 1)
        else:
            text = text.replace(anchor, anchor + NL + I_HEAD, 1)
    if I_SEM not in text:
        text = text.replace(anchor, anchor + NL + I_SEM, 1)

    text = text.replace(OLD_TITLE, NEW_TITLE, 1)
    io.open(path, 'w', encoding='utf-8').write(text)
    print('a11y heading: 1 处标题语义已补 ' + REL)
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
