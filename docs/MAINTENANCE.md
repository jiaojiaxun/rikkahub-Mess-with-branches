# Maintaining this fork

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
change gets a literal in `MARKERS` inside `scripts/verify_apk_markers.py`, and
docs may not claim a feature that has no marker.

This rule exists because a green build once published an APK containing none of
the patches. It also, until batch467, named a workflow step that did not exist:
the check was performed by hand and written down as if it were automated. The
step now exists (`Audit APK markers (report-only)`), which is the honest version
of the same rule - a claim about the artefact that the pipeline can contradict.

## 3. Never add a gate you cannot reproduce locally

`patch-health.yml` ran red for months while being unable to say why: it was not
valid YAML, its rewrite was valid YAML and still failed in ten seconds, the run
page is client-rendered, and the API is rate-limited. A gate that fails in one
place with no local reproduction is worse than no gate - it trains everyone to
ignore red. Prefer checks that run in the same job as the build (see
`scripts/check_repo_hygiene.py`) and keep them report-only until they have been
observed passing.

Corollary, paid for on 2026-12-25: a report-only step that runs *before* the file
it inspects exists is not a check, it is a green tick. batch449 shipped exactly
that and batch450 moved it.

## 4. Retire a script only after the feature is proven present

Before deleting or moving a patch script, grep the built dex for its marker. A
script whose anchor stopped matching may still be contributing half its change; a
script that looks superseded may be the only source of one string. 36 batch
numbers are shared by two or more unrelated scripts, so numbering alone tells you
nothing about redundancy.

## 5. Where this should end up

The durable form of a fork like this is a real patch series, not hundreds of
imperative scripts: a `patches/series` file plus plain unified diffs applied with
`git apply` - the quilt model, and what tooling such as `skot` implements for
rebuilding on new upstream releases. Switching is a project of its own (export
the current output as diffs against the base commit, then keep the scripts only
for archaeology), but every batch written in the style of rule 1 moves us closer,
because a guarded string replacement is already a patch with a precondition
attached.

Two smaller items from the same body of practice: pin third-party actions to a
commit SHA instead of a mutable tag (`actions/checkout@v4` can be moved under
you), and keep generated artefacts - APKs, logs, diagnostics - out of git.

## 6. Current known smells (reported, not hidden)

`scripts/check_repo_hygiene.py` prints the current numbers; at batch467 it says:
467 patch scripts (463 batch + 4 entry), 3.7 MiB total, 36 shared batch numbers,
134 scripts with no guard machinery, 11 scripts containing network calls, 1
script flagged for a hardcoded home path, and no stray diagnostics in the
repository root.

That last flag is a false positive: `patch_batch352a_remote_editor.py` contains
`"/home/user/project"` as a UI placeholder inside a Compose `TextField`, not as a
path the build touches. The checker matches the substring, which is the right
trade for the 1 case in 400 that is real.

## 7. What a build costs, and where the time goes

A build was 13-22 minutes across run779-run804, and the spread inside that range
is larger than anything the caches save. That is why an earlier A/B "the cache
made no difference" was not trustworthy, and also why the second attempt is
written down here as *not disproven by stopwatch* rather than "faster".

Where the time actually goes, measured on this tree:

| stage | cost | evidence |
| --- | --- | --- |
| patch chain (467 scripts) | ~187 s | wall clock, one Python process each |
| `patch_batch133.py` alone | ~53 s | re-downloads 14 files from jsDelivr per run |
| four Gradle invocations | ~4 x daemon start | `--no-daemon` threw the daemon away between steps |
| compile + R8 | the rest | Kotlin + CMake for llama.cpp / LiteRT / mupdf |

What is in the tree now, each revertible by reverting one commit:

1. **Daemon kept alive.** `--no-daemon` removed from all four Gradle calls, so one
   JVM serves compile, R8 and both test tasks instead of configuring four times.
   Batch441 edits this file and asserts on the test command, so its anchor was
   updated in the same commit - that is the only place the flag was load-bearing.
2. **A small, cheap cache.** `~/.gradle/caches/modules-2`, `~/.gradle/wrapper/dists`
   and `.batch133-upstream`, keyed on the build scripts and batch133's pinned
   commit. Caching the *whole* `~/.gradle/caches` tree was measured at 3.5 GB of
   restore, and run797 (restore) took 21m35s against run791 (no restore) 13m45s.
3. **`org.gradle.caching` is off again** and stays off. The workflow no longer
   persists `~/.gradle/caches/build-cache-1`, so the flag would only write hundreds
   of megabytes per run into a directory the job throws away.
4. **`paths-ignore` for `docs/**`, `**.md`, `LICENSE`**, plus a `concurrency`
   group that cancels a superseded build on the same branch. Doc-only pushes
   cannot change the APK, and a queued second build only delays the first.

The honest verdict: items 1, 3 and 4 are justified by mechanism (fewer JVM starts,
less useless I/O, fewer builds) and item 2 by the restore-size measurement. None
of them can be proved by wall clock on these runners - the same commit has taken
13m45s and 22m13s on two different runners. `docs/BUILD-COST.md` has the full
table and what a real A/B would require (5+ runs per arm, one variable at a time).

What is still not worth doing, having looked: ccache for the native builds (the
runner is cold every run and the objects do not survive), and merging the patch
scripts into one process (measured: ~0.29 s per script, of which process start-up
is a small fraction; the 53 s was the network, not Python).

The Gradle configuration cache is already on (`org.gradle.configuration-cache=true`)
and stays on: the patch chain finishes before the first `gradlew` call, so
configuration always sees the patched sources and the cached model stays valid.
