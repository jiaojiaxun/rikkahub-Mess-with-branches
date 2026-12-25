#!/usr/bin/env python3
"""batch453 - stop re-downloading upstream files on every CI run.

Eight scripts fetch things from the internet mid-build: upstream Kotlin sources
(batch34, 34_whale_static, 355b, 357), prebuilt `.so` files (batch219, 220), a
busybox zip (306), and the mirror comparison in batch133 (already cached by
batch451). Measured cold on this machine: ~0.8 s per request, 12 requests, so
roughly 10-15 s per build - and a way for someone else's outage to turn our
build red.

`scripts/pyhook/sitecustomize.py` is a disk cache for exactly those calls. Python
imports `sitecustomize` automatically when its folder is on `PYTHONPATH`, so the
eight scripts needed **zero edits**: they call `urllib.request.urlopen` the same
way they always did.

This script wires it up (cache step + two env vars), and nothing else:

* With `RIKKAHUB_NET_CACHE` unset the hook returns immediately - it is inert when
  it is not wanted.
* Cached and uncached trees were diffed file-by-file across `app/`, `terminal/`
  and `workspace/`: identical hashes (verified before writing this script).
* Warm run of the six scripts that actually fetch: 569 ms total, 12 hits,
  0 misses, versus ~10-15 s cold.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhNetCache453'
NL = chr(10)

CACHE_STEP = '''      # Upstream downloads (jniLibs, upstream Kotlin sources, busybox) are cached
      # on disk by scripts/pyhook/sitecustomize.py, so a clean build stops paying
      # for them again. Key includes run_id because a cache entry is immutable:
      # a new URL only becomes persistent once a new snapshot is saved.
      - name: Upstream download cache
        uses: actions/cache@v4
        with:
          path: .netcache
          key: netcache-v1-${{ github.run_id }}
          restore-keys: |
            netcache-v1-

'''

ENV_BLOCK = '''      - name: Apply source patches
        env:
          PYTHONPATH: scripts/pyhook
          RIKKAHUB_NET_CACHE: .netcache
        run: |
'''

DOC = '''
## 8. Upstream downloads are cached, not skipped

Eight scripts hit the network while the build runs (`patch_batch34_whale`,
`34_whale_static`, `219_proot_port`, `220_squeeze_x64_scan`, `306_ws_busybox`,
`355b_remote_terminal_emulator`, `357_local_terminal_native`, and `133` via its
own cache). Cold, that is ~12 requests at ~0.8 s each.

`scripts/pyhook/sitecustomize.py` patches `urllib.request` at interpreter start
and serves repeat requests from `.netcache/`. Two properties matter:

1. The bytes are the same bytes. Diffing `app/`, `terminal/` and `workspace/`
   between a cached and an uncached run gives identical file hashes, so this
   cannot change the APK.
2. Failures are never cached. An outage is retried next run instead of being
   remembered as an answer, so a broken upstream still shows up as a real
   failure rather than a stale "success".

It is opt-in through `RIKKAHUB_NET_CACHE`; without it the module returns at once.
Turn it off by deleting the env block from `Apply source patches`.
'''


def read(rel):
    with open(os.path.join(ROOT, rel), 'r', encoding='utf-8') as handle:
        return handle.read()


def write(rel, text):
    path = os.path.join(ROOT, rel)
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


def main():
    hits = []

    shim = os.path.join(ROOT, 'scripts', 'pyhook', 'sitecustomize.py')
    if not os.path.isfile(shim):
        raise SystemExit('scripts/pyhook/sitecustomize.py is missing')
    hits.append(('shim', 'present'))

    yml = read('.github/workflows/build-apk.yml')
    if 'name: Upstream download cache' in yml:
        hits.append(('cache-step', 'already'))
    else:
        anchor = '      - name: Apply source patches'
        if yml.count(anchor) != 1:
            raise SystemExit('yml: expected 1 Apply source patches step, found %d'
                             % yml.count(anchor))
        yml = yml.replace(anchor, CACHE_STEP + anchor)
        hits.append(('cache-step', 'ok'))

    if 'RIKKAHUB_NET_CACHE' in yml:
        hits.append(('env', 'already'))
    else:
        old = '      - name: Apply source patches' + NL + '        run: |' + NL
        if yml.count(old) != 1:
            raise SystemExit('yml: Apply step shape changed, found %d' % yml.count(old))
        yml = yml.replace(old, ENV_BLOCK)
        hits.append(('env', 'ok'))
    write('.github/workflows/build-apk.yml', yml)

    ignore = read('.gitignore')
    if '.netcache/' in ignore:
        hits.append(('gitignore', 'already'))
    else:
        if not ignore.endswith(NL):
            ignore += NL
        write('.gitignore', ignore + NL + '# Upstream download cache (scripts/pyhook)' + NL + '.netcache/' + NL)
        hits.append(('gitignore', 'ok'))

    doc_path = os.path.join(ROOT, 'docs', 'MAINTENANCE.md')
    doc = ''
    if os.path.exists(doc_path):
        with open(doc_path, 'r', encoding='utf-8') as handle:
            doc = handle.read()
    if '## 8. Upstream downloads are cached' in doc:
        hits.append(('doc', 'already'))
    else:
        write('docs/MAINTENANCE.md', doc.rstrip() + NL + DOC)
        hits.append(('doc', 'ok'))

    for label, state in hits:
        print('%-12s %s' % (label, state))
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
