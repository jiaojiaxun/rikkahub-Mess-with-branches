# What a build costs

This is the measurement behind batch467, kept because the first attempt at this
question ("does caching help?") produced a wrong answer from a bad experiment, and
a wrong answer that is written down is cheaper to correct than one that is not.

## The runs

Wall clock from the Actions run list (`timing.text`), same repository, same
branch, same workflow, `fix/batch1`:

| run | config | result |
| --- | --- | --- |
| 781 | baseline (no build cache, `modules-2`+wrapper cache, `--no-daemon` x4) | 14m19s |
| 782 | baseline | 15m10s |
| 783 | baseline | 20m56s |
| 784 | baseline | 16m44s |
| 785 | baseline | 17m03s |
| 788 | baseline | 19m05s |
| 789 | baseline | 19m58s |
| 790 | baseline | 16m31s |
| 791 | whole `~/.gradle/caches` cached, `org.gradle.caching=true`, daemon kept, **cache miss** | 13m45s |
| 792 | same as 791, ran concurrently with 791 | 22m13s |
| 797 | same as 791, **cache hit** (full-tree restore) | 21m35s |
| 803 | same as 791, cache hit | 18m18s |
| 804 | final wiring: `modules-2`+wrapper+`.batch133-upstream`, build cache off, daemon kept | 21m23s |

## What the numbers say

1. **Runner variance is 13m45s - 22m13s for the same code.** Any A/B on total wall
   clock needs 5+ runs per arm to see a 2-minute effect; every "improvement" in
   this table is smaller than the noise except the restore one.
2. **Restoring the whole `~/.gradle/caches` tree is expensive.** 791 (no restore)
   is the fastest run on record; 797 and 803 (restore) are 5-8 minutes slower.
   The tree is multi-gigabyte and the patch chain rewrites the app module every
   run, so most of what it contains is stale before it is read.
3. **`org.gradle.caching` cannot pay for itself here.** With the app module
   rewritten each run, the reusable surface is the few modules the chain does not
   touch, and it is smaller than the cost of persisting and restoring the entries.
4. **The stage costs are real and additive**: ~187 s patch chain, of which
   `patch_batch133.py` is ~53 s of jsDelivr download, plus four Gradle invocations
   that each used to start a fresh JVM.

## What is in the tree now, and why

| change | why it survives the doubling |
| --- | --- |
| `--no-daemon` removed from four Gradle calls | mechanism: one JVM, one configuration pass instead of four. Independent of runner speed. |
| cache = `modules-2` + wrapper + `.batch133-upstream` | removes network work (dependency jars, 7 MB distribution, 53 s of jsDelivr) at a restore size far smaller than the whole caches tree |
| `org.gradle.caching` off | it writes entries nothing reads back; the flag is documented in `gradle.properties` with the measurement |
| `paths-ignore` + `concurrency` | a doc-only push cannot change the APK, and a superseded build is cancelled instead of queued |

## If someone wants a real A/B

One variable at a time, same commit, five runs per arm, and read the per-step
times (`Compile Kotlin`, `Build release APK (R8)`, `Apply source patches`) rather
than the total - the total is dominated by runner speed and by queueing. Anything
that only moves the total by two minutes is not measurable here.

## Corrections

- Earlier revisions of this file, of the comment above the cache step in
  `build-apk.yml`, and of `MAINTENANCE.md` §7 quoted **3.5 GB** as the restore
  size. That figure is an *estimate of the cache tree's size*, not a measured
  restore size, and the word "measured" was applied to it in error (in §7, in the
  phrase "was measured at 3.5 GB of restore"). What was actually measured is the
  wall clock: 791 (no restore) 13m45s against 797 (full-tree restore) 21m35s and
  803 (restore) 18m18s. The conclusion does not depend on the byte count - the
  tree is multi-gigabyte by construction, it holds the transformed artifacts of a
  four-module Android build - but the number should not be quoted as a measurement.

## Known gaps in CI (found 2026-12-26, not yet fixed)

- **The unit-test steps are advisory.** Both `Unit tests (...)` steps carry
  `continue-on-error: true`, so a red test produces a warning, not a red build.
  Treat them as diagnostics; the hard gates are `Compile Kotlin`, `Build release
  APK (R8)`, `Verify transformer carries batch419+420` and `Fail when a build step
  failed`.
- **`StatsScanTest` does not actually run in CI.** `patch_batch441_stats_single_pass.py`
  inserts `--tests 'me.rerere.rikkahub.data.db.StatsScanTest'` into the test
  command *inside `build-apk.yml` at build time*. A workflow's step scripts are
  fixed when the run is dispatched, so that edit never affects the run that makes
  it, and it is thrown away with the runner - the committed workflow still lists
  three filters that do not cover `data.db`. Consequence: batch441's single-pass
  scan is covered by local verification runs, not by CI. Fixing it means editing
  the committed workflow (17 KB) through the API, because this environment has no
  git push credentials and `GITHUB_TOKEN` cannot push `.github/workflows/*` - so
  it is deferred deliberately, not forgotten.
- **The daemon is now shared across two test tasks.** Harmless today (they run
  sequentially), but if the steps are ever parallelised the shared daemon will
  serialise them anyway.
