#!/usr/bin/env python3
"""batch452 - retired in place. Batch467 owns the build cache now.

What this script used to do: set `org.gradle.caching=true` and add
`~/.gradle/build-cache` to the workflow's `actions/cache` paths, so task outputs
(Kotlin compile, R8, dex, resource merge) would survive between runs.

Why it is retired rather than replayed: batch461 took it back out after three
builds measured no gain, and the reason turns out to be a directory mistake, not
a verdict on caching. Gradle's local build cache lives in
`~/.gradle/caches/build-cache-1`; `~/.gradle/build-cache` is a path nothing
writes to. So those runs cached an empty directory and still paid a multi-gigabyte
restore and save of `~/.gradle/caches` - which is exactly the shape of "slower
with cache on".

batch467 fixed the wiring instead of toggling the flag: `org.gradle.caching=true`
lives in `gradle.properties`, the cache step persists `~/.gradle/caches` (which
does contain `build-cache-1`) plus the wrapper distribution and the batch133
payload, and the daemon is no longer thrown away between Gradle invocations.

This file stays in the tree because deleting scripts is how features get lost
(see docs/MAINTENANCE.md rule 4). It changes nothing and says so.
"""
import sys

MARK = 'rhGradleCache452retired'


def main():
    print('::notice::batch452 retired: org.gradle.caching and the cache paths are owned by batch467')
    print('RESULT:OK %s' % MARK)
    return 0


if __name__ == '__main__':
    sys.exit(main())
