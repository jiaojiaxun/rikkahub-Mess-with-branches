#!/usr/bin/env python3
"""batch459 - say out loud what the chain is made of, without changing it.

The chain is 459 scripts applied in filename order. Three facts about it are easy
to forget and expensive to rediscover:

1. Order is `sort -V` on the filename, so `patch_batch1.py`, `patch_batch10.py` and
   `patch_batch100.py` sort in that order and a script added later with a smaller
   number silently runs earlier. Nothing enforces that a new batch is numbered
   after the last one.
2. Several numbers are reused (`batch34` has two files, `batch355` has seventeen).
   That is fine - they run in alphabetical order inside the same number - but it
   means "the batch number" is not a unique key, and a bug report that names one
   number can point at more than one file.
3. A script that prints `RESULT:FAIL` but exits 0 is invisible to the CI step that
   rewrites `exit(0)` into `exit(0)`, and a script that exits 2 is invisible to it
   too but fatal. Both shapes exist in this repo - 24 scripts call `sys.exit(2)`,
   and batch390 writes a verdict file that no exit code reflects.

This batch does not touch a single source file. It prints an inventory - counts,
reused numbers, the four named entry points, and every script whose exit code is not
0/1 - and writes it to `ci_diag_chain459.txt` so the number is recorded per build
instead of living in someone's head.
"""

import io
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhChainAudit459'
NL = chr(10)
SCRIPTS = os.path.join(ROOT, 'scripts')
DIAG = os.path.join(ROOT, 'ci_diag_chain459.txt')

ENTRIES = [
    'patch_chat_ui_tools.py',
    'patch_local_tool_page.py',
    'patch_skin_store_init.py',
    'patch_chat_page_html.py',
]

DOC = '''
## 11. The chain is a filename, not a plan

`build-apk.yml` applies four named entry scripts and then `$(ls scripts/patch_batch*.py
| sort -V)`. Order is decided by `sort -V` on the filename, which means a new batch
numbered lower than an existing one runs earlier than it - silently. `batch34` is two
files, `batch355` is seventeen, and no script is a unique key: "batch 355 is broken"
can mean any of them. batch459 prints the inventory (total scripts, reused numbers,
the entry points, and every script whose exit code is not 0/1) into
`ci_diag_chain459.txt` on every build, so the shape of the chain is a recorded fact
rather than folklore.

It also records the two exit shapes that the warn-only rewrite cannot see. 24 scripts
call `sys.exit(2)` - batch431 is one of them, and that is what failed run 776 - so
their anchors are contracts, not suggestions. batch390 writes its own verdict file
and exits 0 either way.
'''


def main():
    names = sorted(n for n in os.listdir(SCRIPTS) if n.startswith('patch_') and n.endswith('.py'))
    batches = [n for n in names if re.match(r'^patch_batch\d+', n)]
    numbers = {}
    for name in batches:
        match = re.match(r'^patch_batch(\d+)', name)
        numbers.setdefault(match.group(1), []).append(name)
    dupes = sorted(k for k, v in numbers.items() if len(v) > 1)
    gaps = [n for n in range(1, max(int(k) for k in numbers) + 1) if str(n) not in numbers]

    odd_exits = []
    for name in names:
        text = io.open(os.path.join(SCRIPTS, name), encoding='utf-8', errors='replace').read()
        codes = set(int(c) for c in re.findall(r'sys\.exit\((\d+)\)', text))
        if codes - {0, 1}:
            odd_exits.append('%s:%s' % (name, ','.join(str(c) for c in sorted(codes))))

    missing = [e for e in ENTRIES if not os.path.exists(os.path.join(SCRIPTS, e))]

    lines = [
        'scripts:%d' % len(names),
        'batches:%d' % len(batches),
        'reused-numbers:%d' % len(dupes),
        'reused:%s' % ' '.join('%s(x%d)' % (k, len(numbers[k])) for k in dupes[:20]),
        'gaps:%d' % len(gaps),
        'gaps-head:%s' % ' '.join(str(g) for g in gaps[:20]),
        'entries-missing:%d' % len(missing),
        'odd-exit-codes:%d' % len(odd_exits),
        'odd:%s' % ' '.join(odd_exits[:12]),
    ]
    io.open(DIAG, 'w', encoding='utf-8').write(NL.join(lines) + NL)
    for line in lines:
        print(line)

    # 断言只守"链还在"这一件事：四个入口必须在，脚本数不能是 0。
    # 重复号与空号只报告，不判死 —— 历史原因就在那里，改号等于重排整条链。
    if missing:
        print('::error title=batch459::entry script missing: ' + ' '.join(missing))
        raise SystemExit(1)
    if not batches:
        print('::error title=batch459::no batch scripts found')
        raise SystemExit(1)

    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
