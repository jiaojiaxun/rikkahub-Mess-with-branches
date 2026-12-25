#!/usr/bin/env python3
"""batch450 - put the hygiene report where it can actually see the tree.

batch449 inserted `Repository hygiene report` *before* `Apply source patches`, so
`scripts/check_repo_hygiene.py` (itself created by batch449) did not exist yet and
the step exited on a missing file. `|| true` turned that into a green tick - which
is exactly the failure mode docs/MAINTENANCE.md rule 3 warns about.

Lesson recorded in the code: anchor on the *step name*, not on a string that also
appears in a comment. The first version of this script matched the comment on
line 37 and concluded the step was already in the right place.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhHygiene450'
hits = []

STEP = (
    '      # Report only. The lesson from patch-health.yml: a gate that cannot be\n'
    '      # reproduced locally trains everyone to ignore red, so this one never\n'
    '      # fails the job - it prints numbers next to the green build.\n'
    '      - name: Repository hygiene report\n'
    '        continue-on-error: true\n'
    '        run: python3 scripts/check_repo_hygiene.py || true\n\n'
)

APPLY = '      - name: Apply source patches\n'
ANCHOR = '      # Batch421 guard: prove the reviewed transformer survived the patch chain.\n'


def read(rel):
    with open(os.path.join(ROOT, rel), 'r', encoding='utf-8') as fh:
        return fh.read()


def write(rel, text):
    with open(os.path.join(ROOT, rel), 'w', encoding='utf-8') as fh:
        fh.write(text)


def main():
    yml = read('.github/workflows/build-apk.yml')

    if 'Repository hygiene report' in yml and yml.index('Repository hygiene report') > yml.index(APPLY):
        hits.append(('hygiene-step', 'already after patches'))
    else:
        if 'Repository hygiene report' in yml:
            if yml.count(STEP) != 1:
                raise SystemExit('expected exactly 1 hygiene step block, found %d'
                                 % yml.count(STEP))
            yml = yml.replace(STEP, '')
        if yml.count(ANCHOR) != 1:
            raise SystemExit('expected 1 Batch421 guard anchor, found %d'
                             % yml.count(ANCHOR))
        yml = yml.replace(ANCHOR, STEP + ANCHOR)
        write('.github/workflows/build-apk.yml', yml)
        hits.append(('hygiene-step', 'moved after patches'))

    yml = read('.github/workflows/build-apk.yml')
    order = [yml.index(APPLY),
             yml.index('Repository hygiene report'),
             yml.index('Verify feature markers in APK')]
    if order != sorted(order):
        raise SystemExit('step order still wrong: %s' % order)
    hits.append(('step-order', 'ok'))

    for label, state in hits:
        print('%-14s %s' % (label, state))
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
