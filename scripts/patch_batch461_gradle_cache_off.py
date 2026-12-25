#!/usr/bin/env python3
"""batch461 - undo the Gradle build cache, keep the dependency cache.

batch452 turned on `org.gradle.caching` and pointed `actions/cache` at both
`~/.gradle/caches` and `~/.gradle/build-cache`. The intent was "compile once, reuse
the output". The measurement says otherwise:

    no cache (452 not yet in)    769 20m34s   770 14m05s   771 15m41s   773 16m15s
    cache on (452/453 in)        772 19m32s   778 15m51s   779 20m59s

Two of the three cache samples sit at the slow end and none is faster than the
14-16 minute baseline. `~/.gradle/caches` is a multi-gigabyte tree, so every build
pays a restore and a save of it, and the build cache itself is worth little here:
this job starts from a clean checkout and compiles the whole app every time, so
almost nothing it stores can be a hit.

So: `org.gradle.caching` goes back to its default (off), and the cache step keeps
only the parts that provably save work - downloaded dependencies (`modules-2`) and
the wrapper distribution. Those are the bytes that would otherwise be fetched over
the network, which is the failure mode this repo has actually hit (run 774).

This does not touch the download cache (batch453) or the CDN fallback (batch458);
those live in `.netcache` and are unrelated.

If a later measurement shows the build cache paying off, put the two lines back -
that is exactly what `git revert` of this commit restores.
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhGradleCacheOff461'
NL = chr(10)

PROPS = os.path.join(ROOT, 'gradle.properties')
FLOW = os.path.join(ROOT, '.github', 'workflows', 'build-apk.yml')

DOC = '''
## 12. The Gradle build cache was measured and taken back out

batch452 turned on `org.gradle.caching` and gave `actions/cache` both
`~/.gradle/caches` and `~/.gradle/build-cache`. Samples since then:

| Cache | Runs | Times |
|---|---|---|
| off | 769, 770, 771, 773 | 20m34s, 14m05s, 15m41s, 16m15s |
| on | 772, 778, 779 | 19m32s, 15m51s, 20m59s |

Nothing got faster, and the expensive part is the multi-gigabyte `~/.gradle/caches`
tree being restored and saved on every run. A clean checkout compiles everything
anyway, so there is little for the build cache to hit. batch461 turns
`org.gradle.caching` back off and narrows the cache step to `modules-2` and the
wrapper - the downloaded bytes, which is what an offline-ish runner actually needs.
The download cache (`.netcache`, batch453) and the jsDelivr fallback (batch458) are
untouched.
'''

OLD_PATH = """          path: |
            ~/.gradle/caches
            ~/.gradle/build-cache
"""

NEW_PATH = """          # batch461: only the downloaded bytes. `~/.gradle/caches` as a whole is
          # gigabytes of restore-and-save per run, and a clean checkout makes most of
          # the build cache unreachable anyway. modules-2 is the dependency store, and
          # the wrapper distribution is the other thing that would be re-downloaded.
          path: |
            ~/.gradle/caches/modules-2
            ~/.gradle/wrapper
"""

CACHING_LINE = 'org.gradle.caching=true' + NL


def main():
    props = io.open(PROPS, encoding='utf-8').read()
    if CACHING_LINE in props:
        io.open(PROPS, 'w', encoding='utf-8').write(props.replace(CACHING_LINE, '', 1))
        print('%-24s ok' % 'build cache off')
    elif 'org.gradle.caching' not in props:
        print('%-24s already' % 'build cache off')
    else:
        raise SystemExit('gradle.properties has an unexpected caching line')

    flow = io.open(FLOW, encoding='utf-8').read()
    if NEW_PATH in flow:
        print('%-24s already' % 'cache path')
    elif OLD_PATH in flow:
        io.open(FLOW, 'w', encoding='utf-8').write(flow.replace(OLD_PATH, NEW_PATH, 1))
        print('%-24s ok' % 'cache path')
    else:
        raise SystemExit('the Gradle cache step does not look like batch452 left it')

    # 重读一遍确认结果，顺便保证 yaml 还认得出来（不引入新语法）。
    flow = io.open(FLOW, encoding='utf-8').read()
    for needle in ('~/.gradle/caches/modules-2', '~/.gradle/wrapper'):
        if needle not in flow:
            raise SystemExit('cache path lost %s' % needle)
    if '~/.gradle/build-cache' in flow:
        raise SystemExit('build-cache is still in the cache path')
    print('%-24s ok' % 'path verified')

    doc_path = os.path.join(ROOT, 'docs', 'MAINTENANCE.md')
    doc = io.open(doc_path, encoding='utf-8').read() if os.path.exists(doc_path) else ''
    if '## 12. The Gradle build cache was measured' in doc:
        print('%-24s already' % 'maintenance')
    else:
        io.open(doc_path, 'w', encoding='utf-8').write(doc.rstrip() + NL + DOC)
        print('%-24s ok' % 'maintenance')

    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
