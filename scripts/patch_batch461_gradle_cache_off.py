#!/usr/bin/env python3
"""batch461 - retired in place. Batch467 revisited the measurement.

What this script used to do: undo batch452 by removing `org.gradle.caching` from
`gradle.properties` and pointing the workflow cache back at the dependency cache
only, on the evidence of these runs:

    no cache     769 20m34s   770 14m05s   771 15m41s   773 16m15s
    cache on     772 19m32s   778 15m51s   779 20m59s

Why that evidence does not hold up: the spread inside the no-cache arm alone is
6.5 minutes, which is larger than the effect being measured, and the cache arm was
writing to `~/.gradle/build-cache` - not the directory Gradle actually uses
(`~/.gradle/caches/build-cache-1`). The experiment cached nothing useful and paid
the full restore cost.

batch467 keeps the flag on, caches the directory Gradle reads, and drops the
`--no-daemon` flag that was making four separate JVMs pay configuration four
times. If a future measurement shows the new wiring losing, revert the batch467
commit - that restores this script's behaviour in one operation.

This file stays in the tree because deleting scripts is how features get lost
(see docs/MAINTENANCE.md rule 4). It changes nothing and says so.
"""
import sys

MARK = 'rhGradleCache461retired'


def main():
    print('::notice::batch461 retired: the build cache is configured by batch467, not toggled by scripts')
    print('RESULT:OK %s' % MARK)
    return 0


if __name__ == '__main__':
    sys.exit(main())
