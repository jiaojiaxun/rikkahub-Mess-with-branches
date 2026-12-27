## Fork changelog (batch 1 onwards)

486 ordered patches sit on top of the agent layer. These are the ones a user can actually notice. This file is the long form; README.md carries the summary.

### Interface
- **iOS 26 Liquid Glass skin** - pure white / black canvas, layered glass surfaces, iOS radius scale and large-title behaviour (batch390, 391).
- **Claude magazine preset** - warm cream and terracotta, 24 dp corners, no bounce animation (batch400), plus a **Magazine typography** preset with serif headings and sans body (batch401).
- **Global font preset switcher** - choose a font preset independently of the theme (batch166, 401).
- Settings spacing unified to a single 16 dp gutter, three icons replaced, collapse arrows aligned (392, 393); drawer conversation names are readable on dark glass (398).
- Chat top bar rebuilt as `RhDshChrome` with a shared dock width (300, 318).
- **The iOS look is a switch, not the default** - a master toggle (427) and the last spots that ignored it now follow it (428); one accent colour expands into four palette styles ported from `prism_ui` (429).
- Contrast, measured rather than guessed: user-bubble text (432), a foreground picker that chooses the clearer of black/white (433), glass borders at the 3:1 non-text ratio (434), secondary text at 4.5:1 (435).

### Chat
- **Smooth streaming** - steady typewriter pacing, finished blocks frozen, new blocks fading in (288); re-entering a live stream no longer replays the whole message (290).
- **Thought drawer** - drawer-style chain-of-thought, collapsed by default even while streaming, timer freezes when the block ends, live current-activity header (286, 289, 293, 294, 295).
- **Long-context stutter fix** - removed O(n^2) context estimation during streaming (238, 241); Markdown freezes already-closed blocks (242).
- Plan bar comes first (237); the fold bar expands in place instead of opening a dialog (136).
- Tool rows show the MCP server avatar (261) and the AI's own display purpose (229, 317).
- **Generated images land at the bottom of the bubble**, laid out like the images a web search returns, instead of being folded into a collapsed tool card (437).

### Reply prefix and transcript
- **A regex can force the reply to open with a word, and the model then sees it** - an output regex now rewrites the finished message through `onGenerationFinish`, which is the hook whose return value gets stored. On the next turn the prefix is part of the assistant history the model reads back (419, 420). This is a post-hoc rewrite, not a prefill: the model still starts its reply from whatever it chose; what changes is the stored transcript.
- **Only the reply just produced is rewritten** - `generateText` hands the transformer the whole conversation, so rewriting every assistant message would retroactively prefix the stored history and show a history the database does not contain. Both hooks now act on `last()` only (422).
- Output regexes no longer touch the reasoning block: an output rule shapes the visible reply, not the model's private thinking (419).

### Models and memory
- **Per-conversation model** with one master switch, and a hard rollback to the old global behaviour when it is off (285, 286, 287, 299).
- **Short-term memory**, private to each conversation (230, 231, 240).
- The provider list folds per provider and remembers the state (12); the model picker searches model name, provider, API key and base URL at once (124).
- **Two API keys per provider** - each key fetches its own model list and the lists are shown together, with every model remembering which key it came from (438); the second key's models are tagged in the picker (439); Gemini text requests follow the model's key instead of alternating keys (440).
- New model support: Claude Opus / Sonnet 5.5, Gemini 4 (10).

### Speed
- **The stats page scans once** - three full-table passes became one, and each message is parsed once rather than once per aggregate (441); a snapshot cache makes the second open instant (442), with the cache key fixed to include the date window it was built for (444).
- **Backup export** - media that is already compressed is stored instead of deflated, buffers are 256 KB, the deflater runs at `BEST_SPEED` (443), and the STORED branch returns defensively (445).

### Workspace, terminal, phone
- **Rootfs download with multi-mirror fallback** - eight mirrors, a dead or crawling source switches automatically, slow-stream detection below roughly 25 KB/s (236).
- **Install failures are visible** - the failing stage and the stack are shown instead of a progress bar that disappears (399, 416).
- Workspace aligned with upstream: the busybox farm and the speed cap are gone, timeouts restored (402, 409).
- **Phone control** - accessibility screen reading plus tap, type and swipe (326 to 336).
- Local terminal wired into the workspace (359, 362).

### Backup
- **LITE backup** - text and images only, nothing uploaded (6, 114).
- WebDAV / S3 uploads run in the background with real progress (9, 135); the "succeeds instantly" bug is fixed (317).
- Export stats with an ETA prediction (407, 408); after a restore it asks whether to delete the archive (239).
- Memory ownership after a merged backup is fixed (263).
- **A silent ops journal that ships itself every 30 minutes** - a setting change, an assistant/tool permission toggle, a theme switch or a sent message writes one line to `files/ops_journal.jsonl`; the first action of a round starts a 30-minute window, and when it expires only the not-yet-synced lines go up as a few-KB JSON to `<path>/ops/ops-*.json` on WebDAV. The app being closed does not lose the round: the next launch compares the clock and syncs immediately if it is overdue (468-471).
- **The permission path was a separate store** - tool approvals live in their own DataStore, so wiring only `SettingsStore` recorded nothing; all six approval writers now journal too, and the read window was widened so old unsynced lines can never be marked as sent (472).
- **"Sync assistant" panel** on the WebDAV tab: round start, real pending count (not the 8-row preview), last sync, the recent lines with a ✓/○ mark each, and a manual button behind a one-upload-at-a-time gate (468, 471, 473).
- The 30-minute table loop survives a single failure instead of dying for the rest of the process, and a long error body no longer stretches the card (476); custom-theme edits and provider-config edits are classified instead of falling back to the generic label (477).
- **The panel stopped reading the disk on the main thread** - it used to parse the journal twice every 5 seconds while visible; one IO-thread snapshot now feeds the list, the pending count and the total, and the card also names the last file that reached WebDAV (478-480).
- **A round can no longer get stuck open** - a deduplicated write no longer opens a window, an empty window is closed before the "nothing to sync" error instead of leaving the card on "即将同步" forever, and a successful sync resets the dedupe state so the same action right after it still gets recorded (479).
- **Line-by-line review pass two** - the round-start reconcile no longer re-reads the whole journal on the main thread at every activity recreation; a cancelled sync now re-throws instead of being swallowed by `runCatching`; the sync watermark is the newest line actually uploaded, not the clock reading; the 400-line trim keeps every unsynced line (a round of 400+ actions could lose data) and writes through a temp file; reads are full-length instead of a 4096-row window; the panel's 5-second snapshot can no longer kill itself on one throw; truncation never splits an emoji (481). A hard cap of 2000 lines stops the journal growing without bound on a device that never configures WebDAV (482), and the post-upload re-read moved out of the lock while the snapshot reads the same full length as the sync path (483). The card's own count was also relabelled to say what it really counts - lines currently in the journal, not a lifetime total - and the post-manual-sync refresh can no longer throw out of the composition scope (484).
- **Two more record surfaces, chosen by what the user actually asked for** - renaming and deleting a conversation are journalled in `ConversationRepository`, so every entry point (drawer, chat list, history, deleting an assistant in bulk) is covered by one hook; provider add/remove is told apart from provider edits by comparing the id sets, so the log says `新增模型供应商：<名>` instead of one more `修改模型服务配置（N 个）` (485).
- **Assistant-level switches are named one by one** - a single `assistants` diff used to collapse into `修改助手配置或权限（N 个助手）`, so enabling web search on one assistant looked exactly like editing its system prompt. The journal now pairs assistants by id and reports only switch-shaped fields (local tools added/removed, MCP bindings, enabled skills, web search, long/short-term memory, fast routing), capped at six lines per write; prompt and temperature edits deliberately stay in the summary line. Workspace-level tool approval, previously excluded on purpose, is journalled too as `工作区工具授权免确认：<工具>` / `工作区工具改为每次确认：<工具>` (486).

### Text and localization
- **Chinese coverage reaches roughly 84 %** of visible strings, with 300+ entries filled across settings, local tools, OAuth and streaming (245, 246, 247, 248, 403).
- Only **English and Simplified Chinese** are packaged; the remaining locales were dropped to shrink the APK (301).
- Request-log copy now reads **HTTP / HTTPS**, because the interceptor records both (417, 418).
- The stale claim that built-in tools only work with Gemini is corrected (404).

### This device
- **The drawer says no conversations in a readable colour** and centres the empty state (462).
- **Switching assistant keeps the conversation** - picking another assistant moves the open chat instead of creating an empty one, and a toast says so (466).
- **Device profile for Xiaomi 23117RK66C** - high refresh rate while scrolling, a shortcut to the battery-optimisation exemption, and a placeholder row in the drawer (463, 464); the same model list gates the extras, so another phone gets none of them (465).

### Build health
- Patch failures are no longer silent: they are recorded and surfaced (410), and successful patches report as notices rather than errors (414).
- Missing `string/title_activity_safe_mode` restored - the single root cause behind a long run of red builds (415).
- **The build can no longer publish an APK that contains none of the patches** - checkout is pinned to `fix/batch1`, the release tag carries `target_commitish`, and a gate reads `RegexOutputTransformer.kt` after the patch chain and fails the job when either change is missing. Three earlier runs published green releases built from the default branch, which has no `scripts/` directory at all (421).
- Two CI gates that could never pass were replaced by checks that can (446); two permanently-red workflows were cleaned (447) and then removed from the branch (448).
- The workflow that read CI logs now works without an API token.
- **The patch chain has an audit** (449-461 landed the notes, `docs/PATCH-AUDIT.md` carries the result): of 467 scripts, 16 print a failure line and none of them is a missing feature - they are stale anchors whose work a later batch re-did elsewhere.
- **Build cost is measured, not assumed** (`docs/BUILD-COST.md`): the Gradle daemon is kept alive between steps, the cache holds dependencies and the batch133 download instead of the whole caches tree, `org.gradle.caching` is off with the reason written down, and doc-only pushes no longer start a 20-minute build (467).
- **The APK audit now covers the ops journal too** - `scripts/verify_apk_markers.py` looks for 23 markers (the first four were `ops_journal.jsonl`, `同步助手`, `清空所有工具授权`, `即将同步`; 485/486 added the eight conversation, provider and permission strings) and the structural smoke check runs beside it; the gate is still report-only, by its own rule (474).
- **A network flake no longer turns the build red** - batch355b used to download Termux sources from `raw.githubusercontent` only and crashed on `open()` when that host faltered (run818/819); it now tries raw and jsDelivr, twice each, and writes `ci_diag_batch355b_remote.txt` before failing cleanly (474).
