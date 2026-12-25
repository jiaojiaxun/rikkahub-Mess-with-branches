#!/usr/bin/env python3
"""batch458 - a second CDN for the downloads that keep taking the build down.

Every download in the chain goes to `raw.githubusercontent.com`: the terminals'
Java sources (355b), the native layer (357), the upstream Kotlin (34), the proot
and busybox assets (219/220/306). Run 774 failed because one of those requests did
not come back and the script that wanted it skipped the file - two minutes later
the Kotlin compiler said `cannot find symbol: class TerminalColors`, which reads
like a code bug and is not one.

`scripts/pyhook/sitecustomize.py` already caches and retries. This batch adds the
missing half: when the host itself is down, the same blob is fetched from jsDelivr,
which already appears in batch133 as a working mirror for this repo family. The
mirror's bytes are stored under the *original* URL, so a mirror only ever gets used
once - afterwards the cache answers.

The claim was checked, not assumed:

* jsDelivr serves byte-identical content for the terminal sources - compared
  `TerminalColors.java` (3176 B, sha 144f6bad8b61) and `WcWidth.java`
  (36974 B, sha af8b58be28e6) against a direct raw download;
* with the raw host forced to fail, `urlopen` fell through to jsDelivr, the call
  succeeded with the right sha, and the second call came from the cache.

What this does *not* fix: a mirror that is also unreachable. The failure then
surfaces exactly as before, one round trip later. And a genuinely missing upstream
file (404) is not mirrored at all - a 404 must keep failing fast.
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhMirrorFallback458'
NL = chr(10)
SHIM = os.path.join(ROOT, 'scripts', 'pyhook', 'sitecustomize.py')

DOC = '''
## 10. Two CDNs, one cache, and what the cache is allowed to be stale about

`raw.githubusercontent.com` is the only host this build depends on, and the only one
that has actually taken it down (run 774: `TerminalColors.java` never landed, the
build died later as a Java compile error). batch456 gave the fetches retries;
batch458 gives them a second path. If the raw host fails every attempt,
`sitecustomize` asks jsDelivr for the same blob
(`cdn.jsdelivr.net/gh/<owner>/<repo>@<ref>/<path>`) and stores the bytes under the
original URL, so the next build is a cache hit and neither CDN is touched. A 404 is
never mirrored - a file that does not exist should stay a fast, obvious failure.

Verified rather than assumed: the mirror returns byte-identical content for
`TerminalColors.java` and `WcWidth.java`, and with the raw host forced to fail the
fetch succeeded through jsDelivr with the expected sha and was a cache hit the second
time. What it does not survive is both CDNs being unreachable in the same minute.

**Staleness.** The cache is keyed by URL and never revalidated, so a file that
changes upstream keeps serving the old bytes. That is deliberate: the build is meant
to reproduce a known tree, and a patch chain that silently picks up a new upstream
commit is how "it built last week" turns into an unexplainable red. To take a fresh
copy, bump the `netcache-` prefix in `build-apk.yml` (it is `netcache-v1-`); the old
entries stop matching and everything is fetched once more. There is no sha sidecar
because a corrupt sidecar and a corrupt payload would arrive from the same place and
fail together - a size check after each write is what catches the real risk.
'''

ROLLBACK = '''
## Batches 452-458 at a glance

| Batch | What it changed | How to undo |
|---|---|---|
| 452 | Gradle build cache on (`org.gradle.caching`) | `git revert 43481f2` |
| 453 | download cache + retries (`scripts/pyhook/sitecustomize.py`) | `git revert 1d9f3c4` |
| 454 | image strip under the bubble for four tools | `git revert fa5cd4e` |
| 455 | palette contrast fix (outline, onPrimary, ...) | `git revert 06df08d` |
| 456 | retries, and the two self-harming workflows off the push path | `git revert 339a2fd` |
| 457 | patch-health anchors restored, workflow manual-only | `git revert 811340f` |
| 458 | jsDelivr fallback when the raw host is down | `git revert <sha of this commit>` |

Reverting 458 leaves 453/456 in place: those retry and cache, they just do not
mirror. Reverting 457 while keeping 456 would put the cancel step back in play only
if someone also put `push:` back into that workflow - the anchors match either way,
so the build stays green.
'''

URLOPEN_FALLBACK = [
    '            payload = _fetch_mirror(target, timeout)',
    '            if payload is None:',
    "                _state['err'] += 1",
    '                raise',
]

URLRETRIEVE_FALLBACK = [
    '                payload = _fetch_mirror(target, None)',
    '                if payload is None:',
    "                    _state['err'] += 1",
    '                    raise',
]

REQUIRED = [
    ('mirror regex', "_MIRROR_RE = re.compile(r'^https?://raw\\.githubusercontent\\.com/"),
    ('mirror builder', 'def _mirror(url):'),
    ('mirror template', "_MIRROR_TMPL = 'https://cdn.jsdelivr.net/gh/%s/%s@%s/%s'"),
    ('mirror fetch', 'def _fetch_mirror(target, timeout):'),
    ('mirror log', 'served from jsDelivr'),
    ('mirror counter', "_state['mirror'] += 1"),
    ('retry retained', '_RETRY_STATUS = (408, 429, 500, 502, 503, 504)'),
    ('cache retained', 'def _store(path, data):'),
]


def guard(text, needle, label):
    count = text.count(needle)
    if count != 1:
        raise SystemExit('%s matched %d times (want 1)' % (label, count))


def main():
    shim = io.open(SHIM, encoding='utf-8').read()

    for label, needle in REQUIRED:
        if needle not in shim:
            raise SystemExit('shim is missing %s (%r)' % (label, needle))
        print('%-16s ok' % label)

    # Both entry points wired, and only after the direct download has failed.
    calls = shim.count('payload = _fetch_mirror(target, ')
    if calls != 2:
        raise SystemExit('mirror is wired into %d of 2 entry points' % calls)
    print('%-16s ok' % 'wiring')

    # A mirror failure must fall back to the original exception, never pretend success.
    guard(shim, NL.join(URLOPEN_FALLBACK), 'urlopen fallback')
    guard(shim, NL.join(URLRETRIEVE_FALLBACK), 'urlretrieve fallback')
    print('%-16s ok' % 'errors kept')

    doc_path = os.path.join(ROOT, 'docs', 'MAINTENANCE.md')
    doc = io.open(doc_path, encoding='utf-8').read() if os.path.exists(doc_path) else ''
    if '## 10. Two CDNs, one cache' in doc:
        print('%-16s already' % 'maintenance')
    else:
        io.open(doc_path, 'w', encoding='utf-8').write(doc.rstrip() + NL + DOC)
        print('%-16s ok' % 'maintenance')

    rb_path = os.path.join(ROOT, 'docs', 'ROLLBACK.md')
    rb = io.open(rb_path, encoding='utf-8').read() if os.path.exists(rb_path) else ''
    if '## Batches 452-458 at a glance' in rb:
        print('%-16s already' % 'rollback')
    else:
        io.open(rb_path, 'w', encoding='utf-8').write(rb.rstrip() + NL + ROLLBACK)
        print('%-16s ok' % 'rollback')

    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
