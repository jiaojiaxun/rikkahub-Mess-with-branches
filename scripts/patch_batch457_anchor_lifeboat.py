#!/usr/bin/env python3
"""batch457 - keep anchors older scripts patch against; make them inert, not gone.

Run 776 failed after two minutes with no compiler involved. I had rewritten
`patch-health.yml` into a 50-line manual job and deleted the step named
`Cancel the APK build for this commit`. batch431 inserts its idempotency probe in
front of that step and calls `sys.exit(2)` when it cannot find it; batch446 reads
a specific comment line and cuts the file there, and reported `RESULT:FAIL` when
it was gone. `build-apk.yml` rewrites `exit(0)` to `exit(0)` before running the
chain but never touches `sys.exit(2)`, and `Apply source patches` is fail-fast, so
one missing anchor turned into a red build.

The rule this batch records:

  * Never delete text another patch script anchors on.
  * To neutralise a step, change its trigger or let a later script cut it, and
    keep the text intact so the older anchors still match.
  * After touching a workflow that older scripts patch, replay the chain the way
    CI does (fail-fast) and count non-zero exits. That is the only check that
    sees `sys.exit(2)`.

This script asserts the two anchors batch431 and batch446 need are present exactly
once, and that the workflow cannot run on a push. It reads the file from HEAD
because batch448 deletes it from the working tree further down the chain.
"""

import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhAnchorLifeboat457'
REL = '.github/workflows/patch-health.yml'
NL = chr(10)

ANCHORS = [
    ('batch431 probe anchor', '      - name: Cancel the APK build for this commit'),
    ('batch446 cut anchor',
     '      # The APK build takes 15-20 min and this audit takes 2-3, so cancelling here lands'),
]


def read_committed(rel):
    try:
        out = subprocess.check_output(['git', 'show', 'HEAD:' + rel],
                                      cwd=ROOT, stderr=subprocess.DEVNULL)
        return out.decode('utf-8')
    except Exception:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            raise SystemExit('%s is neither committed nor on disk' % rel)
        with open(path, encoding='utf-8') as handle:
            return handle.read()


def main():
    text = read_committed(REL)

    if 'on:' + NL + '  workflow_dispatch:' not in text:
        raise SystemExit('%s is not manual-only' % REL)
    if 'on:' + NL + '  push:' in text:
        raise SystemExit('%s still runs on push' % REL)
    print('%-22s ok' % 'manual-only')

    for label, anchor in ANCHORS:
        count = text.count(anchor)
        if count != 1:
            raise SystemExit('%s matched %d times (want 1)' % (label, count))
        print('%-22s ok' % label)

    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
