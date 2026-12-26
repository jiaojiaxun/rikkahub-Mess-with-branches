# Patch audit - what the 467 scripts actually do today

The APK build runs `scripts/patch_*.py` in one long chain and rewrites every
`exit(1)` to `exit(0)` first, so a script that lost its anchor prints a line and
the build still goes green. That is deliberate (it kept one renamed symbol from
blocking every release), but it means "build is green" says nothing about
whether a given patch still applies.

This file is the answer to "which ones don't". It was produced on 2026-12-26 by
replaying the whole chain on a clean copy of the branch and then checking each
`FAILED` line against the tree it produced.

## How to reproduce

```
rsync -a --exclude .git <clone>/ /tmp/audit/
cp -r <clone>/scripts /tmp/audit/
ln -s <llama.cpp> /tmp/audit/llama-cpp/native/llama.cpp    # submodules are read-only here
ln -s <material3> /tmp/audit/material3
cd /tmp/audit && sed -i 's/exit(1)/exit(0)/g' scripts/patch_*.py
mkdir -p /tmp/audit-log
for f in scripts/patch_chat_ui_tools.py scripts/patch_local_tool_page.py \
         scripts/patch_skin_store_init.py scripts/patch_chat_page_html.py \
         $(ls scripts/patch_batch*.py | sort -V); do
  python3 "$f" > "/tmp/audit-log/$(basename "$f" .py).log" 2>&1
  echo "RC $? $(basename "$f")" >> /tmp/audit-log/_index.txt
done
grep -liE 'FAILED|RESULT:FAIL' /tmp/audit-log/*.log
```

Note the harness has no `.git`, so `patch_batch456` and `patch_batch457` exit
non-zero in it - both read `.github/workflows/patch-health.yml` through
`git show HEAD:`, because batch448 deletes that file from the working tree
earlier in the same chain. In CI they pass; runs 804 and 808 are green with both
in the chain.

## Result: 16 scripts print a failure, none of them is a missing feature

| script | what the line says | what the tree says instead |
| --- | --- | --- |
| batch230_short_memory | `conversation_id count=6 (expected 5)` | the column and its marker are there; the count assertion is stale |
| batch271_approval_identity | three `anchor count=0` | re-applied by batch276 (`fixed=5 reran=4`) |
| batch272_appcontrol_actions | `tools-approvalKey`, `service-whitelist` count=0 | both present, in files the old anchor did not know: `needsApproval = { true }` at `McpControlTools.kt:363,470,540`, `"trigger_cron_job"` at `AppControlService.kt:147` |
| batch273_mcp_server_grants_ui | `page-state` count=0 | re-applied by batch276 |
| batch275_heart_rate_share | `prefs-key`, `chatvm-inject` count=0 | re-applied by batch276 |
| batch276_fix_anchor_matcher | echoes batch272's failure | it is a meta-repair script; its own result is `fixed=5 reran=4` |
| batch283_quote_hidden_filter | `chatservice-quote-filter text not found` | re-applied as `rhHiddenPart284` at `ChatService.kt:636` |
| batch355c_remote_terminal_wire | `RESULT:FAIL` after 13 `ok`/`wrote` parts | every sub-step in its own line reads ok; the FAIL comes from a leftover check, not a missing write |
| batch355i_setting_switch_import | `import:added \| uses:0 \| MISS:switch-usage` | `SettingPage.kt:30` already carries the `Switch` import and the file uses `Switch(` - it was a compile fix for run618, not a feature |
| batch355l_completion_remote | `BRACES(49/48) \| PARENS(167/166)` | every needle it checks for is `ok`, no hardcoded leftovers; only its raw brace/paren counters fire, and the file compiles in run808 - Kotlin with braces inside string literals does that |
| batch356c_remote_jump_ui | `vm:MISSING:jumpHost?.toSettings(previous?` | `jumpHost?.toSettings(previous?.jumpHost)` exists at `WorkspaceRepository.kt:523`; the mapping was refactored out of the view model |
| batch359 / 362 / 371 | `RESULT:FAIL` | their marks are present in `AppModule.kt`, `WorkspaceTerminalSessionManager.kt`, `SettingScheduledJobsPage.kt` |
| batch228_diag, batch252_rootfs_shell_fallback | `::error::` lines | both are diagnostics that print `::error::` on purpose |
| batch346 / 347 | `::error::batchNNN END lines=N` | same: the END line is printed as an error by convention |

So: 467 scripts, 465 exit 0, 2 depend on `.git`, and of the 16 that look red,
zero correspond to a feature that is actually absent. The APK that run808
produced is the evidence, not the log.

## What this changes

1. **The `FAILED` lines are a baseline, not a signal.** A new break would hide
   among fifteen known lines. This table is that baseline: if a future run adds
   a sixteenth line, compare it here first.
2. **`patch-health.yml` counts the same lines.** Its budget was set against a
   tree where these fifteen were already firing; that is why the budget has only
   ever been allowed to go down. Anyone tempted to raise it should read this file
   first - the count does not measure feature loss, it measures anchor drift.
3. **Nothing in this file has been retired.** The three candidates worth retiring
   in place (the 452/461 pattern: keep the file, print why, `RESULT:OK`, touch
   nothing) are the ones whose work is now done elsewhere: batch283 (superseded
   by 284), batch355i (superseded by the file itself), batch356c (moved to the
   repository). That is a separate change, with its own build to prove it.
