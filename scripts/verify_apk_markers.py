#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Report which feature markers actually survived into the built APK.

Why this exists: docs/MAINTENANCE.md §2 says a feature is proven by the
artefact, not by the log, and then names a workflow step that does that check.
The step did not exist - the check was done by hand after every delivery, which
is exactly the kind of claim that rots. This script is that step.

Report-only on purpose (maintenance rule 3: keep a new gate report-only until it
has been observed passing). `--strict` turns a missing marker into exit 1, for
the day the list has been green for a while.

Markers are plain literals chosen because they are known to survive R8: string
constants, a file name, and a class name that is kept by a keep rule. A marker
that disappears because R8 inlined or renamed it is a false alarm, so the output
says which ones are missing instead of guessing.
"""

import os
import sys
import zipfile

# (human label, literal that must appear in some classes*.dex)
MARKERS = [
    ('usage aggregated in SQLite', '在本地逐条解析消息 usage'),
    ('stats snapshot cache file', 'stats_snapshot.json'),
    ('stats snapshot store', 'StatsSnapshotStore'),
    ('previous stats snapshot reuse', '读取上次的统计快照'),
    ('liquid glass surfaces', 'LiquidGlass'),
    ('iOS theme switch', 'LocalIosTheme'),
    ('device model whitelist', '23117RK66C'),
    ('assistant switch keeps chat', 'rh_switch_assistant_kept'),
]


def dex_blobs(apk):
    with zipfile.ZipFile(apk) as z:
        names = [n for n in z.namelist() if n.startswith('classes') and n.endswith('.dex')]
        for n in names:
            yield n, z.read(n)


def main(argv):
    if len(argv) < 2:
        print('usage: verify_apk_markers.py <apk> [--strict]')
        return 2
    apk = argv[1]
    strict = '--strict' in argv[2:]
    if not os.path.exists(apk):
        print('::warning title=ApkMarkers::apk not found: %s' % apk)
        return 0 if not strict else 1

    blobs = list(dex_blobs(apk))
    print('apk: %s (%d dex files, %d bytes)' % (apk, len(blobs), sum(len(b) for _, b in blobs)))

    missing = []
    for label, needle in MARKERS:
        raw = needle.encode('utf-8')
        hit = next((n for n, b in blobs if raw in b), None)
        if hit:
            print('  ok    %-32s %s' % (label, hit))
        else:
            print('  MISS  %-32s %r' % (label, needle))
            missing.append(label)

    if missing:
        # ::warning keeps the run green; the summary still lands as an annotation.
        print('::warning title=ApkMarkers::%d marker(s) missing: %s'
              % (len(missing), ', '.join(missing)))
        return 1 if strict else 0

    print('::notice title=ApkMarkers::all %d markers present' % len(MARKERS))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
