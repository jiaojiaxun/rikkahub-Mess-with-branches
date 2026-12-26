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

## Batches 452-458 at a glance

| Batch | What it changed | How to undo |
|---|---|---|
| 452 | Gradle build cache on (`org.gradle.caching`) | `git revert 43481f2` |
| 453 | download cache + retries (`scripts/pyhook/sitecustomize.py`) | `git revert 1d9f3c4` |
| 454 | image strip under the bubble for four tools | `git revert fa5cd4e` |
| 455 | palette contrast fix (outline, onPrimary, ...) | `git revert 06df08d` |
| 456 | retries, and the two self-harming workflows off the push path | `git revert 339a2fd` |
| 457 | patch-health anchors restored, workflow manual-only | `git revert 811340f` |
| 458 | jsDelivr fallback when the raw host is down | `git revert <sha of this commit>` |

Reverting 458 leaves 453/456 in place: those retry and cache, they just do not
mirror. Reverting 457 while keeping 456 would put the cancel step back in play only
if someone also put `push:` back into that workflow - the anchors match either way,
so the build stays green.

## Batch 462 - drawer colours

| What | Where | How to undo |
|---|---|---|
| empty state is centred `onSurfaceVariant` text instead of a card painted in the drawer's own colour | `ConversationList.kt` `rhEmptyDrawer462` | delete that `item { Box { ... } }` block, restore the old `Surface` |
| `ClaudeTheme` light `primary` 4.43 -> 4.60 on `surfaceContainerLow` | `presets/ClaudeTheme.kt` | `git revert` the batch commit, or set `primaryLight` back to the value the previous batch produced |
| three drawer pairs added to `scripts/check_contrast.py` | same | remove the three `surfaceContainerLow` rows |

Nothing here touches stored data or app state - it is all draw-time colour.

## Batch 463 / 464 - device profile

| what | where | revert |
| --- | --- | --- |
| touch frame boost (API 35+) | `RouteActivity.enableHighRefreshOnTouch()` | delete the call in `onCreate` |
| Xiaomi battery whitelist row | `SettingPreferencesGeneralPage.kt` `isXiaomiFamily()` gate | delete the `item(...)` block |
| drawer `contentType` | `ConversationList.kt` | remove the keys (LazyColumn falls back to index) |

## Batch 465 - device model gate

| what | where | revert |
| --- | --- | --- |
| model whitelist | `utils/DeviceProfile.kt` (`23117RK66C`) | empty `VERIFIED_MODELS` -> every device-tuned feature goes dormant, nothing else breaks |
| boost + battery row gate | `RouteActivity`, `SettingPreferencesGeneralPage` | revert the two `DeviceProfile.isVerified` conditions |
| about-page status | `SettingAboutPage.kt` | drop the `· $adapted` suffix |
