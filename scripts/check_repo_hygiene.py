#!/usr/bin/env python3
"""Hermetic repository linter. Report only: never exits non-zero.

Deliberately limited to facts that can be read off the working tree. Nothing here
needs the network, a JDK, or a patch replay, so it can run as a notice in the
build job where the numbers show up next to the green build that produced them.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    print('::group::repository hygiene')
    scripts = sorted(glob.glob(os.path.join(ROOT, 'scripts', 'patch_*.py')))
    batches = [s for s in scripts if os.path.basename(s).startswith('patch_batch')]
    print('patch scripts: %d (batch: %d, entry: %d)'
          % (len(scripts), len(batches), len(scripts) - len(batches)))

    numbers = {}
    for path in batches:
        m = re.match(r'patch_batch(\d+)', os.path.basename(path))
        if m:
            numbers.setdefault(m.group(1), []).append(os.path.basename(path))
    shared = {k: v for k, v in numbers.items() if len(v) > 1}
    if shared:
        print('shared batch numbers: %d (ordering falls back to name suffix)'
              % len(shared))

    absolute = []
    networked = []
    unguarded = []
    for path in scripts:
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            text = fh.read()
        name = os.path.basename(path)
        if re.search(r"['\"]/(home|Users)/", text):
            absolute.append(name)
        if re.search(r'\burllib\b|\brequests\.|\bcurl\s+http', text):
            networked.append(name)
        if 'def report' not in text and 'assert ' not in text and 'anchor' not in text:
            unguarded.append(name)

    print('hardcoded home paths: %d %s' % (len(absolute), absolute[:5]))
    print('network calls: %d %s' % (len(networked), networked[:5]))
    print('no guard machinery: %d' % len(unguarded))

    total = sum(os.path.getsize(p) for p in scripts)
    print('patch scripts size: %.1f MiB' % (total / 1048576.0))
    for path in sorted(scripts, key=os.path.getsize, reverse=True)[:3]:
        print('  %6.1f KiB  %s' % (os.path.getsize(path) / 1024.0,
                                   os.path.basename(path)))

    junk = [p for p in glob.glob(os.path.join(ROOT, '*'))
            if re.search(r'(ci_diag|\.patch_out|\.patch_failures|head\.txt|runs\.json)$',
                         os.path.basename(p))]
    print('stray diagnostics in root: %d %s'
          % (len(junk), [os.path.basename(p) for p in junk]))
    print('::endgroup::')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # report only, never break the build
        print('hygiene check skipped: %s' % exc)
    sys.exit(0)
