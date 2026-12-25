# Rolling back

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
