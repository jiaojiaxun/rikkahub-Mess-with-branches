#!/usr/bin/env python3
"""batch460 - the README still advertises a patch count, and its own link is dead.

batch431 removed four hardcoded counts from the README and the CHANGELOG, but it
left two behind:

    ## Fork changelog (batch 1 - 449)                  <- count, wrong as of 450
    [Fork changelog](#fork-changelog-batch-1---418)     <- 418, and the heading above
                                                           makes this anchor a 404

So the one link a reader is most likely to click is broken, and the number next to
it is 42 batches out of date. A patch chain that grows by the hour cannot carry a
count in prose - the count is `ls scripts/patch_*.py | wc -l`, and anything written
down is wrong tomorrow.

The heading becomes `(batch 1 onwards)`, matching what batch431 did to the
CHANGELOG, and both references point at the anchor that heading actually produces.
`docs/MAINTENANCE.md` gets the same treatment: "not 449 imperative scripts" ->
"not a pile of imperative scripts", because the argument there is about shape, not
about a number that keeps moving.
"""

import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhReadmeAnchor460'
NL = chr(10)

README = os.path.join(ROOT, 'README.md')
MAINT = os.path.join(ROOT, 'docs', 'MAINTENANCE.md')

EDITS = [
    (README, '## Fork changelog (batch 1 - 449)', '## Fork changelog (batch 1 onwards)'),
    (README, '#fork-changelog-batch-1---418', '#fork-changelog-batch-1-onwards'),
    (MAINT, 'not 449 imperative', 'not a pile of imperative'),
]


def main():
    changed = 0
    for path, old, new in EDITS:
        if not os.path.exists(path):
            print('%-28s missing' % os.path.basename(path))
            continue
        text = io.open(path, encoding='utf-8').read()
        if new in text and old not in text:
            print('%-28s already' % old[:28])
            continue
        if old not in text:
            # 允许别人先把这一处改好；只在"旧句子还在"时才算失败。
            raise SystemExit('%s: anchor not found (%r)' % (os.path.basename(path), old[:40]))
        io.open(path, 'w', encoding='utf-8').write(text.replace(old, new, 1))
        print('%-28s ok' % old[:28])
        changed += 1

    # 后置断言：不允许任何"batch 1 - 数字"的写法再回到 README。
    readme = io.open(README, encoding='utf-8').read()
    stale = re.findall(r'batch 1\s*-\s*\d+', readme)
    if stale:
        raise SystemExit('README still carries a patch count: %r' % stale)
    print('%-28s ok' % 'no patch count')

    # 锚点必须与标题同源：标题一旦再被改，这里会立刻报出来。
    if '## Fork changelog (batch 1 onwards)' not in readme:
        raise SystemExit('README heading changed - update the anchor too')
    if '#fork-changelog-batch-1-onwards' not in readme:
        raise SystemExit('README anchor was not updated')
    print('%-28s ok' % 'anchor matches')

    print('changed:%d' % changed)
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
