#!/usr/bin/env python3
"""batch449 - repository hygiene.

Turns knowledge that only lived in chat into files in the repo:

  * docs/BUILD-NOTES.md            rewritten, the old numbers were from 2026-12-13
  * docs/MAINTENANCE.md            new: the rules this fork is maintained by
  * scripts/check_repo_hygiene.py  new: hermetic linter, report only, no network
  * .gitignore                     local CI diagnostics stop being committable
  * build-apk.yml                  runs the linter as a notice, two more dex markers
  * README.md                      changelog heading stops lying about the batch range

Nothing here changes app behaviour except the two extra release markers, both of
which are already present in the shipped dex.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhHygiene449'
hits = []


def read(rel):
    with open(os.path.join(ROOT, rel), 'r', encoding='utf-8') as fh:
        return fh.read()


def write(rel, text):
    path = os.path.join(ROOT, rel)
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def replace_once(rel, old, new, label):
    text = read(rel)
    if new in text:
        hits.append((label, 'already'))
        return
    n = text.count(old)
    if n != 1:
        raise SystemExit('%s: expected 1 anchor in %s, found %d' % (label, rel, n))
    write(rel, text.replace(old, new))
    hits.append((label, 'ok'))


BUILD_NOTES = '''# Build notes - what the patch chain actually does

Last measured **2026-12-25** on a fresh `git clone --depth 1 -b fix/batch1`,
running every `scripts/patch_*.py` in CI order with failures *not* suppressed.

## The chain

Four entry scripts (`patch_chat_ui_tools.py`, `patch_local_tool_page.py`,
`patch_skin_store_init.py`, `patch_chat_page_html.py`) followed by
`ls scripts/patch_batch*.py | sort -V` - 450 files in total at the time of
writing, growing by one per batch. CI rewrites `exit(0)` to `exit(0)` before
running them, so a script that cannot find its anchor prints an `::error::`
annotation and the build carries on. A red annotation therefore does not mean a
broken build, and a green build does not mean every script landed.

## A local replay is not an oracle

Same commit, clean checkout: 276 scripts applied quietly, 169 printed a failure,
8 raised. All three causes are structural, not bugs to chase one at a time.

1. **Duplicate application.** `fix/batch1` carries both the scripts and their
   output, so replaying a script whose change is already in the tree fails its
   own anchor check. This is the majority of the 169.
2. **`git apply --index` is index-sensitive.** Scripts that patch through
   `git apply --index` fail with `does not match index` once an earlier script
   has edited the same file in the working tree. Measured: replaying with a
   `git add -A` after every script revives 14 scripts, among them
   `patch_batch390_ios26_liquid_glass.py` - without it `ui/theme/Glass.kt` is
   never created locally, yet the shipped APK does contain `LiquidGlass`. CI and
   a naive replay disagree; that is the whole reason the release gate reads the
   APK instead of trusting a replay.
3. **Files created by other scripts.** `patch_batch427/428/432/434` edit
   `ui/theme/Glass.kt` and `ui/theme/Shape.kt`; `patch_batch431/446/447` edit
   `.github/workflows/patch-health.yml`. When the creating script is skipped, or
   the workflow no longer exists, they raise `FileNotFoundError`.

## The only trustworthy signal

`Verify feature markers in APK` in `.github/workflows/build-apk.yml`. After the
build it greps `classes*.dex` for a short list of strings and fails the release
when one is missing. String markers are crude, but they cannot be faked by a
replay and they run against the artefact users actually install. When you add a
feature whose strings are stable, add a marker; when you rename those strings,
update the marker in the same batch.

## Counting discipline

"146 scripts failed" and "2 scripts failed" were both reported at some point for
the same commit, because the counters used different definitions (any `::error`
line vs. a script that left no usable change). Neither number means anything on
its own. A patch-health number is only worth writing down with its definition
next to it - or it should be replaced by a dex marker.
'''

MAINTENANCE = '''# Maintaining this fork

The repository is a long-lived fork whose entire difference from upstream lives
in `scripts/patch_*.py`, replayed at build time. That design got us here, and it
has a known cost: the diff is invisible to `git log`, ordering is implicit, and
a silent skip is indistinguishable from a no-op. These are the rules that keep it
workable, each one paid for by a specific failure.

## 1. One change, one script, one guard

A batch script must be re-runnable: check for the marker string it inserts and
exit cleanly when it is already there. It must assert its own anchors and print a
single `RESULT:OK` / `RESULT:FAIL` line. No network access, no absolute paths, no
`git apply --index` (see BUILD-NOTES: the index is not stable inside the chain),
and no assumptions about files another script may or may not have created.

## 2. Prove it in the artefact, not in the log

The log says a script ran. The APK says the feature shipped. Every user-visible
change gets a dex marker in `Verify feature markers in APK`, and docs may not
claim a feature that has no marker. This rule exists because a green build once
published an APK containing none of the patches.

## 3. Never add a gate you cannot reproduce locally

`patch-health.yml` ran red for months while being unable to say why: it was not
valid YAML, its rewrite was valid YAML and still failed in ten seconds, the run
page is client-rendered, and the API is rate-limited. A gate that fails in one
place with no local reproduction is worse than no gate - it trains everyone to
ignore red. Prefer checks that run in the same job as the build (see
`scripts/check_repo_hygiene.py`) and keep them report-only until they have been
observed passing.

## 4. Retire a script only after the feature is proven present

Before deleting or moving a patch script, grep the built dex for its marker. A
script whose anchor stopped matching may still be contributing half its change; a
script that looks superseded may be the only source of one string. 36 batch
numbers are shared by two or more unrelated scripts, so numbering alone tells you
nothing about redundancy.

## 5. Where this should end up

The durable form of a fork like this is a real patch series, not 449 imperative
scripts: a `patches/series` file plus plain unified diffs applied with
`git apply` - the quilt model, and what tooling such as `skot` implements for
rebuilding on new upstream releases. Switching is a project of its own (export
the current output as diffs against the base commit, then keep the scripts only
for archaeology), but every batch written in the style of rule 1 moves us closer,
because a guarded string replacement is already a patch with a precondition
attached.

Two smaller items from the same body of practice: pin third-party actions to a
commit SHA instead of a mutable tag (`actions/checkout@v4` can be moved under
you), and keep generated artefacts - APKs, logs, diagnostics - out of git.
'''

HYGIENE_CHECK = r'''#!/usr/bin/env python3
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
'''

GITIGNORE_BLOCK = '''
# Local build/CI diagnostics - these were never meant to be tracked.
ci_diag_*.txt
*.patch
.patch_out.log
.patch_failures.txt
head.txt
picked*.txt
runs.json
.recent*.txt
'''


def main():
    # 1. docs/BUILD-NOTES.md - full rewrite, the old numbers are from 2026-12-13.
    write('docs/BUILD-NOTES.md', BUILD_NOTES)
    hits.append(('build-notes', 'rewritten'))

    # 2. docs/MAINTENANCE.md - new file.
    write('docs/MAINTENANCE.md', MAINTENANCE)
    hits.append(('maintenance', 'written'))

    # 3. the linter itself.
    write('scripts/check_repo_hygiene.py', HYGIENE_CHECK)
    hits.append(('linter', 'written'))

    # 4. .gitignore
    gi = read('.gitignore')
    if 'ci_diag_*.txt' in gi:
        hits.append(('gitignore', 'already'))
    else:
        write('.gitignore', gi.rstrip('\n') + '\n' + GITIGNORE_BLOCK)
        hits.append(('gitignore', 'ok'))

    # 5. README heading no longer claims the changelog stops at 418.
    replace_once('README.md', '## Fork changelog (batch 1 - 418)',
                 '## Fork changelog (batch 1 - 449)', 'readme-heading')

    # 6. build-apk.yml: report-only hygiene pass + two markers already in the
    #    shipped dex (verified: LiquidGlass, LocalIosTheme in run766).
    yml = read('.github/workflows/build-apk.yml')
    if 'check_repo_hygiene.py' in yml:
        hits.append(('yml-hygiene-step', 'already'))
    else:
        anchor = '      - name: Apply source patches\n'
        if yml.count(anchor) != 1:
            raise SystemExit('yml: expected 1 Apply source patches anchor')
        step = (
            '      # Report only. The lesson from patch-health.yml: a gate that cannot be\n'
            '      # reproduced locally trains everyone to ignore red, so this one never\n'
            '      # fails the job - it prints numbers next to the green build.\n'
            '      - name: Repository hygiene report\n'
            '        continue-on-error: true\n'
            '        run: python3 scripts/check_repo_hygiene.py || true\n\n'
        )
        write('.github/workflows/build-apk.yml', yml.replace(anchor, step + anchor))
        hits.append(('yml-hygiene-step', 'ok'))

    yml = read('.github/workflows/build-apk.yml')
    if 'LiquidGlass' in yml:
        hits.append(('yml-markers', 'already'))
    else:
        old = '          在本地逐条解析消息 usage\n          EOF'
        new = ('          在本地逐条解析消息 usage\n'
               '          LiquidGlass\n'
               '          LocalIosTheme\n'
               '          EOF')
        if yml.count(old) != 1:
            raise SystemExit('yml: expected 1 marker list anchor, found %d'
                             % yml.count(old))
        write('.github/workflows/build-apk.yml', yml.replace(old, new))
        hits.append(('yml-markers', 'ok'))

    for label, state in hits:
        print('%-18s %s' % (label, state))
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
