# Build notes - what the patch chain actually applies

Measured on 2026-12-13 by running every `scripts/patch_*.py` locally with failures
*not* suppressed. The CI runner converts `exit(1)` into `exit(0)` before running
the chain (`Build APK` step "Convert scripts to warn-only"), so on CI a script
that cannot find its anchor prints an error annotation and the build carries on
without it. The APK still reports SUCCESS.

## Result

417 scripts applied. Three entry scripts (`patch_chat_ui_tools.py`,
`patch_local_tool_page.py`, `patch_skin_store_init.py`) were skipped locally
because their effects were already present in the tree.

Nine scripts failed and therefore contributed nothing to the artefact:

| Script | Failure |
|---|---|
| `patch_batch236_rootfs_mirror_fallback.py` | `anchor not found. head='            download(url, archive, onProgress)'` |
| `patch_batch242_markdown_stream_freeze.py` | anchor miss |
| `patch_batch326_phone_core.py` | failed first pass, succeeds on re-run (order-sensitive) |
| `patch_batch330_phone_tools.py` | anchor miss |
| `patch_batch335_phone_wire.py` | anchor miss |
| `patch_batch338_token_unit.py` | `steps ok=4/6` - **partial apply** |
| `patch_batch359_local_terminal_wire.py` | `RESULT:FAIL failures:anchor:workspace-kt:0` |
| `patch_batch362_terminal_page_local.py` | anchor miss |
| `patch_batch371_cron_presets.py` | anchor miss |

`batch338` is the dangerous one: it reports `partial apply`, so the tree carries
some of its edits and not others. A partial patch is worse than a missing one
because nothing downstream can tell the difference.

## What this means for the feature list

The changelog advertises a multi-mirror rootfs download (236), Markdown freezing
of closed blocks while streaming (242), phone control (326/330/335), the token
unit switch (338), the local terminal (359/362) and cron presets (371). On the
evidence above, several of those are not in the build. Either the scripts get
fixed against the current source, or the feature list gets corrected - the one
thing that must not happen is a green build and a feature list that disagrees
with it.

## Why an anchor drift is invisible on CI

The chain is warn-only by deliberate design: an anchor miss must not stop a 400
script run from producing an artefact. That policy is reasonable for shipping,
but it means "the build passed" says nothing about "the change is present". The
`RegexOutputTransformer` gate added in batch421 is the first step in fixing that
- it fails the job when a patch the APK depends on is absent. The same treatment
is what the nine scripts above need.

## Local build

`./gradlew :app:assembleRelease` was attempted on the 4 GB / no-swap cloud host
and did not finish: `load average 37`, `sy 60 %`, 41 MB free. The Kotlin and NDK
stages cannot share that box. CI remains the only working build path here.
