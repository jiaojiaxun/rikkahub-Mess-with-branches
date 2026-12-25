#!/usr/bin/env python3
"""batch456 - make a clean build survive a bad minute on the network, and take
the two self-harming workflows off the push path.

What actually broke today (run 774, commit fa5cd4e):

    terminal/src/main/java/com/termux/terminal/TerminalEmulator.java:255:
    error: cannot find symbol  class TerminalColors

`TerminalColors.java` is not tracked - `patch_batch355b` downloads nine Java files
from raw.githubusercontent.com on every clean build. One request failed (the same
runner IP had already been rate-limited by setup-java minutes earlier: "API rate
limit exceeded for 3.42.157.119"), the script caught the exception, skipped the
file, and the failure only surfaced two steps later as a Java compile error that
looks like a code bug.

Three fixes, all reversible by reverting one commit:

1. `scripts/pyhook/sitecustomize.py` now retries temporary failures (408, 429,
   5xx, connection resets) four times with exponential backoff, honouring
   `Retry-After`. Anything else still fails immediately - a 404 must not be
   retried into a slow, confusing timeout. Verified locally: three attempts on a
   refused connection take 3.0 s and then raise; the cache still stores only
   successes, so an outage is never remembered as an answer.

2. `patch-health.yml` no longer runs on push. It failed on every push, and its
   last step tried to *cancel the APK build for the same commit*. It never managed
   to, because it searched for a workflow named "Build APK (app-control v2)" and
   this repo's builder is "Build APK (dual-mode chat)" - one string away from
   deleting releases instead of noise. The per-push signal it wanted is already
   produced in `build-apk.yml` by the PatchHealth annotation (batch451).

3. `fetch-logs.yml` no longer runs on push, for the same reason: it failed on
   every push and its job is already done by `diag-on-failure.yml`, which writes
   the failed build's log to `refs/heads/diag-log/diag_report.txt` where it can be
   read without a token.

batch457: the first version of check 2 required the cancel step to be *absent*.
That is what broke run 776 - see `patch_batch457_anchor_lifeboat.py`. The step
stays in the file and the trigger is what neutralises it.
"""

import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhBuildRobust456'
NL = chr(10)

DOC = '''
## 9. Why the build stopped trusting the network, and what is manual now

**Retries.** Nine terminal/Java/Kotlin files are downloaded on every clean build
(`patch_batch355b`, `357_local_terminal_native`, `219`, `220`, `306`, `34`). Run
774 proved the failure mode: one refused request, the script skipped the file, and
the build died later as `cannot find symbol: class TerminalColors`. The download
cache (`scripts/pyhook/sitecustomize.py`) now retries 408/429/5xx and connection
errors four times with backoff and prints every retry, while cache hits skip the
network entirely. A genuine 404 still fails at once.

**Manual-only workflows.** `patch-health.yml` and `fetch-logs.yml` are now
`workflow_dispatch`. Both failed on every push; the first also contained a step
that cancelled the in-flight APK build for the same commit and only failed to do
so because it looked for the workflow name `Build APK (app-control v2)` while this
repo's builder is `Build APK (dual-mode chat)`. The signal they were after now
lives inside the build: the PatchHealth annotation lists the failing scripts, and
`diag-on-failure.yml` publishes the failed log to `diag-log/diag_report.txt`.

**Anchors are contracts (batch457).** The cancel step is still in that workflow on
purpose: batch431 inserts its probe in front of it and batch446 cuts the file at a
comment above it. Renaming or deleting either anchor makes those two scripts exit
non-zero, and `sys.exit(2)` is not covered by the rewrite that turns `exit(1)` into
`exit(0)` - so the build fails before it compiles anything. To retire a step, change
its trigger or let a later script cut it; never delete the text.

**Two contrast scripts, on purpose.** `audit_contrast.py` gates the values the app
actually renders (after batch433/435 runtime correction). `check_contrast.py`
audits the literals in `theme/presets/` - it is the one that found the invisible
light-mode borders. One answers "is the screen readable", the other "is the palette
wrong before the runtime patches it".
'''


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as handle:
        return handle.read()


def read_committed(rel):
    """Read a file as committed, not as left by earlier scripts.

    batch448 deletes patch-health.yml and fetch-logs.yml from the working tree
    during the same step this script runs in, so opening the file directly would
    fail for reasons that have nothing to do with this batch.
    """
    try:
        out = subprocess.check_output(['git', 'show', 'HEAD:' + rel],
                                      cwd=ROOT, stderr=subprocess.DEVNULL)
        return out.decode('utf-8')
    except Exception:
        if os.path.exists(os.path.join(ROOT, rel)):
            return read(rel)
        raise SystemExit('%s is neither committed nor on disk' % rel)


def write(rel, text):
    path = os.path.join(ROOT, rel)
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def main():
    shim = read('scripts/pyhook/sitecustomize.py')
    checks = [
        ('retry-env', 'RIKKAHUB_NET_RETRY'),
        ('retry-loop', 'def _retry('),
        ('retry-status', '_RETRY_STATUS = (408, 429, 500, 502, 503, 504)'),
    ]
    for label, needle in checks:
        if needle not in shim:
            raise SystemExit('shim is missing %s (%r)' % (label, needle))
        print('%-16s ok' % label)

    health = read_committed('.github/workflows/patch-health.yml')
    # batch457: the cancel step stays in the file. Deleting it is what broke run
    # 776 - batch431 and batch446 anchor on its text and exit non-zero when it is
    # gone. It is inert instead: the workflow is workflow_dispatch only, so nothing
    # in it runs on a push, and batch446 truncates the file at that step anyway.
    if '- name: Cancel the APK build for this commit' not in health:
        raise SystemExit('the batch431/446 anchor is missing - do not delete that step')
    if 'workflow_dispatch' not in health:
        raise SystemExit('patch-health.yml is not manual-only')
    if 'on:' + NL + '  push:' in health:
        raise SystemExit('patch-health.yml still runs on push')
    print('%-16s ok' % 'patch-health')

    logs = read_committed('.github/workflows/fetch-logs.yml')
    if 'on:' + NL + '  push:' in logs:
        raise SystemExit('fetch-logs.yml still runs on push')
    print('%-16s ok' % 'fetch-logs')

    doc_path = os.path.join(ROOT, 'docs', 'MAINTENANCE.md')
    doc = read('docs/MAINTENANCE.md') if os.path.exists(doc_path) else ''
    if '## 9. Why the build stopped trusting the network' in doc:
        print('%-16s already' % 'doc')
    else:
        write('docs/MAINTENANCE.md', doc.rstrip() + NL + DOC)
        print('%-16s ok' % 'doc')

    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
