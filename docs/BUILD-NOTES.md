# Build notes - what the patch chain actually does

Last measured **2026-12-25** on a fresh `git clone --depth 1 -b fix/batch1`,
running every `scripts/patch_*.py` in CI order with failures *not* suppressed.

## The chain

Four entry scripts (`patch_chat_ui_tools.py`, `patch_local_tool_page.py`,
`patch_skin_store_init.py`, `patch_chat_page_html.py`) followed by
`ls scripts/patch_batch*.py | sort -V` - 450 files in total at the time of
writing, growing by one per batch. CI rewrites `exit(1)` to `exit(0)` before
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
