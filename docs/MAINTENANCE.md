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

`scripts/check_repo_hygiene.py` prints the current numbers; at batch450 it says:
450 patch scripts (446 batch + 4 entry), 3.6 MiB total, 36 shared batch numbers,
131 scripts with no guard machinery, 10 scripts containing network calls, 1
script with a hardcoded home path (`patch_batch352a_remote_editor.py`), and no
stray diagnostics in the repository root.
