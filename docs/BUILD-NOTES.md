# Build notes - what the patch chain actually does

Last measured **2027-01-02** on a fresh sparse clone of `fix/batch1` (HEAD
`c0365ad`), replaying the four entry scripts and every
`scripts/patch_batch*.py` in CI order with failures *not* suppressed.

## The chain

Four entry scripts (`patch_chat_ui_tools.py`, `patch_local_tool_page.py`,
`patch_skin_store_init.py`, `patch_chat_page_html.py`) followed by
`ls scripts/patch_batch*.py | sort -V` - **554** patch scripts at this commit.
The highest plain batch number is **541**: batches 540 and 541 are split into
letter segments (`540_a1`..`540_d`, `541_*`), so the file count and the batch
number are two different numbers (54 files carry a letter suffix). CI rewrites
`exit(1)` to `exit(0)` before running them, so a script that cannot find its
anchor prints an `::error::` annotation and the build carries on. A red
annotation therefore does not mean a broken build, and a green build does not
mean every script landed.

## The branch carries the scripts, not their output

Measured on the clean tree: `app/src/main` has **627** Kotlin files / 135,550
lines, `git grep -n rhNNN` finds **nothing**, and the files the chain is
supposed to create (`ui/theme/Glass.kt`, `data/contentgate/AdultContentGate.kt`,
`data/ai/CompactionActivityStore.kt`, `ui/components/ai/CompactionBubble.kt`)
are all absent - `git log --all -- ui/theme/Glass.kt` is empty as well. They
exist only after a replay: 690 Kotlin files / 157,724 lines / 777 `rhNNN` hits.
Consequences: a script never meets its own output here, so this is *not* a
source of duplicate-application failures; and reading this branch directly
makes a shipped feature look like it was never implemented.

## A local replay: 390 quiet / 129 printed a failure / 2 raised

Causes, all structural:

1. **Anchors drifted.** Roughly 550 later scripts edited the same regions, so the
   original anchor text no longer matches (`anchor count=0`). This is the bulk of
   the 129.
2. **`git apply --index` is index-sensitive.** Scripts that patch through
   `git apply --index` fail with `does not match index` once an earlier script
   has edited the same file in the working tree. Measured: replaying with a
   `git add -A` after every script revives 14 scripts, among them
   `patch_batch390_ios26_liquid_glass.py` - without it `ui/theme/Glass.kt` is
   never created locally, yet the shipped APK does contain `LiquidGlass`.
3. **Files created by other scripts.** `patch_batch427/428/432/434` edit
   `ui/theme/Glass.kt` and `ui/theme/Shape.kt`; `patch_batch431/446/447` edit
   `.github/workflows/patch-health.yml`. When the creating script is skipped, or
   the workflow no longer exists, they raise `FileNotFoundError`.
4. **Scripts that need the repository.** `patch_batch456` and `patch_batch457`
   call `git show HEAD:` and therefore raise on a bare exported tree; replay
   inside a clone, not a copy.

The red lines are not a defect count. Compare artefacts instead: after the
2027-01-02 replay, `service/ChatService.kt` (3,485 lines / 167,574 chars),
`data/ai/tools/LocalTools.kt` and `ui/theme/Glass.kt` were **byte-identical**
to the verified tree that the gates run on. That is what makes a replay usable
as an oracle - compare files, not logs.

## The only trustworthy signal

`Verify feature markers in APK` in `.github/workflows/build-apk.yml`. After the
build it greps `classes*.dex` for a short list of strings and fails the release
when one is missing. The list in `scripts/verify_apk_markers.py` now holds **79**
markers. String markers are crude, but they cannot be faked by a replay and they
run against the artefact users actually install. When you add a feature whose
strings are stable, add a marker; when you rename those strings, update the
marker in the same batch. An older package legitimately misses markers added
after it was built (an `rh923`-era APK is missing 7 of the 79), so read the tag
before reading the count.

## Counting discipline

"146 scripts failed", "169 scripts failed" and "129 scripts failed" were all
reported at some point for the same chain, because the counters used different
definitions (any `::error` line vs. a script that left no usable change vs. a
script that exited non-zero). None of them means anything on its own. A
patch-health number is only worth writing down with its definition next to it -
or it should be replaced by a dex marker.
