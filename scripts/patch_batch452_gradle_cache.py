#!/usr/bin/env python3
"""batch452 - turn on Gradle's build cache, and write down how to undo any of this.

Two things, both reversible by reverting one commit.

1. `org.gradle.caching` was never set, and the workflow only persisted
   `~/.gradle/caches` (downloaded dependencies). Task outputs - Kotlin compile,
   R8, dex, resource merge - were thrown away after every run. Configuration cache
   was already on, so the build was paying for the cheap half of Gradle's caching
   story and skipping the half that matters. `~/.gradle/build-cache` is now
   persisted too, so modules the patch chain does not touch (`common`, `ai`,
   `material3`, `search`, `speech`) can be reused instead of recompiled.

2. `docs/ROLLBACK.md`: every change in this hardening pass is one commit and one
   patch script, so undoing it is `git revert <sha>` or checking out
   `backup/pre-hardening-771` - the exact tree that produced run771, a green build
   whose six dex markers were verified by hand.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhGradleCache452'
NL = chr(10)
hits = []

ROLLBACK = '''# Rolling back

Nothing in this repository is one-way. Every change is a single commit that adds
a single `scripts/patch_batch<NNN>_*.py`, so undoing it never means reconstructing
lost code: the script is additive, the source of truth is the base tree, and the
previous state is always one git operation away.

## The safety net that already exists

| What | Where | What it is |
|---|---|---|
| Known-good branch | `backup/pre-hardening-771` | the exact commit that built run771: green, six dex markers verified by hand |
| Every change | one commit | `batch<N>` script + docs, no source edits committed by hand |
| Verification | `Verify feature markers in APK` | a build that drops a feature fails before publishing |

## Rolling back one batch

```bash
git revert --no-edit <sha-of-the-batch-commit>
```

That restores the previous `scripts/` and `.github/` state. The next build replays
the chain without that script, and the marker gate fails loudly if the reverted
batch was load-bearing for a feature - which is the point: a rollback that silently
removes a feature is worse than a red build.

## Rolling back everything

```bash
git checkout fix/batch1
git reset --hard backup/pre-hardening-771
git push --force-with-lease origin fix/batch1
```

Use it when a whole hardening pass turns out to be a mistake. `--force-with-lease`
refuses if someone else pushed in the meantime, which is the behaviour we want.

## What this repository will not do

These are the actions that would make a mistake unrecoverable, so nothing in this
repo does them without an explicit instruction:

- **No history rewriting on a branch that produced a release.** Releases are
  tagged per run; rewriting history orphans the tags.
- **No deleting patch scripts to "clean up".** Measured twice: scripts that look
  like no-ops can be the only source of a feature (`patch_batch284`). A deleted
  script cannot be un-deleted by a revert if the deletion itself was squashed.
- **No `git push --force` without `--lease`.**
- **No keystore, secret or APK in git.** `.gitignore` covers them; the release
  keystore only ever exists in the runner's temp directory.

## If a build goes red

1. Read the one `PatchHealth` summary annotation - it lists the failing scripts.
2. If the failure came from the newest batch, `git revert` it and rebuild.
3. If the chain itself looks wrong, compare against `backup/pre-hardening-771`
   (`git diff backup/pre-hardening-771 -- scripts/ .github/`).
4. Do not "fix forward" by deleting scripts; add a new batch instead.

## Rebuilding a known-good artifact

`backup/pre-hardening-771` plus its scripts reproduces run771 in content, but not
in signature: signing keys are generated per run, so the APK hash differs on every
build by design.
'''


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


def main():
    props = read('gradle.properties')
    if 'org.gradle.caching=true' in props:
        hits.append(('gradle-caching', 'already'))
    else:
        anchor = 'org.gradle.configuration-cache=true'
        if anchor not in props:
            raise SystemExit('gradle.properties: configuration-cache line missing')
        if not props.endswith(NL):
            props += NL
        write('gradle.properties', props + 'org.gradle.caching=true' + NL)
        hits.append(('gradle-caching', 'ok'))

    yml = read('.github/workflows/build-apk.yml')
    if '~/.gradle/build-cache' in yml:
        hits.append(('cache-path', 'already'))
    else:
        old = '          path: ~/.gradle/caches' + NL
        if yml.count(old) != 1:
            raise SystemExit('yml: expected 1 gradle cache path, found %d'
                             % yml.count(old))
        new = ('          path: |' + NL +
               '            ~/.gradle/caches' + NL +
               '            ~/.gradle/build-cache' + NL)
        yml = yml.replace(old, new)
        write('.github/workflows/build-apk.yml', yml)
        hits.append(('cache-path', 'ok'))

    path = os.path.join(ROOT, 'docs', 'ROLLBACK.md')
    if os.path.exists(path):
        hits.append(('rollback-doc', 'already'))
    else:
        write('docs/ROLLBACK.md', ROLLBACK)
        hits.append(('rollback-doc', 'written'))

    for label, state in hits:
        print('%-16s %s' % (label, state))
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
