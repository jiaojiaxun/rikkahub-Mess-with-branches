<div align="center">

<img src="docs/icon.png" width="96" height="96" alt="RikkaHub Agent" style="border-radius: 24px" />

# RikkaHub Agent

**Your phone, automated — now wearing iOS 26 glass.**

A fork of [RikkaHub](https://github.com/rikkahub/rikkahub) that keeps the native Android LLM chat client and grows it into an on-device agent: 80+ device tools, AI-authored workflows, scheduled jobs, an in-app browser the AI drives, keyless web search, a Linux workspace, SSH, screen automation, file manager, music player, voice transcription, downloadable on-device LLMs, and a remote Telegram bot. All opt-in.

<p>
  <a href="https://github.com/jiaojiaxun/rikkahub-Mess-with-branches/releases"><img src="https://img.shields.io/badge/release-fix--batch1--run*%20prerelease-blue?style=flat-square" alt="Release" /></a>
  <img src="https://img.shields.io/badge/platform-Android%208%2B-3DDC84?style=flat-square&logo=android&logoColor=white" alt="Android 8+" />
  <img src="https://img.shields.io/badge/ABI-arm64--v8a-lightgrey?style=flat-square" alt="arm64-v8a" />
  <img src="https://img.shields.io/badge/UI-iOS%2026%20Liquid%20Glass-black?style=flat-square" alt="iOS 26 UI" />
</p>

<a href="#features">Features</a> ·
<a href="#ios-26-liquid-glass-ui">UI</a> ·
<a href="#quick-start">Quick Start</a> ·
<a href="#building-from-source">Build</a> ·
<a href="#release-pipeline">Releases</a>

</div>

---

## About this fork

This repository is not a plain mirror. It runs three things on top of upstream:

| | |
|---|---|
| **Agent layer** | The full on-device agent feature set described below (tools, workflows, workspace, Telegram, MCP, sub-agents). |
| **iOS 26 UI** | A Liquid Glass redesign of the interface — pure white canvas, glass surfaces, iOS large-title behaviour. Visual only: no feature was changed to get it. See [iOS 26 Liquid Glass UI](#ios-26-liquid-glass-ui). |
| **Patch-driven build** | `fix/batch1` builds the app by replaying 422 ordered `scripts/patch_*.py` scripts over the source tree, then compiling. Every run is reproducible from the same commit. See [Release pipeline](#release-pipeline). |

---

## Fork changelog (batch 1 - 418)

422 ordered patches sit on top of the agent layer. The short version:

| Area | What changed |
|---|---|
| **Interface** | iOS 26 Liquid Glass skin (390, 391); Claude magazine preset (400) and a Magazine typography preset (401); global font preset switcher (166); spacing, icons and drawer contrast cleaned up (392, 393, 398). |
| **Chat** | Smooth streaming - typewriter pacing, frozen blocks, fade-in (288); thought drawer, collapsed by default, timer freeze, live activity header (286, 289, 293-295); O(n^2) streaming fix (238, 241). |
| **Models & memory** | Per-conversation model with a master switch and a hard rollback (285-287, 299); short-term memory private to a conversation (230, 231, 240); provider folding (12); multi API keys (121). |
| **Workspace** | Rootfs download with an eight-mirror fallback and slow-stream detection (236); install failures now show the failing stage and stack (399, 416); busybox farm and speed cap removed (402). |
| **Phone & terminal** | Accessibility-based phone control - tap, type, swipe (326-336); local terminal wired into the workspace (359, 362). |
| **Backup** | LITE backup (6, 114); background WebDAV/S3 with real progress (9, 135); export stats with ETA (407, 408). |
| **Text** | Chinese coverage to roughly 84 %, 300+ entries (245-248, 403); only English and Simplified Chinese are packaged (301); request-log copy corrected to HTTP / HTTPS (417, 418). |

Full breakdown with every batch number: [docs/FORK-CHANGELOG.md](docs/FORK-CHANGELOG.md).

---

## What can it do?

Tell it what to do in plain language. The phone runs it in the background while you live your life.

> *"Every weekday at 9am, summarize my unread WhatsApp into one Telegram message."*
> *"If my home server's disk fills up, ping me."*
> *"Watch my notifications. If anything from my boss comes in, forward it to Telegram."*
> *"Find the PDF on my phone that mentions 'invoice' and read me the first paragraph."*
> *"Take a screenshot every 30 minutes for the next 4 hours so I can see what I actually did all afternoon."*
> *"When I plug in headphones at home WiFi after 7pm, start my evening playlist."*
> *"Spin up two researches in parallel: one finds the cheapest one-way flight to Tokyo this month, the other lists hotels in Shibuya under $100."*

Each of those is a one-line setup.

---

## iOS 26 Liquid Glass UI

The whole interface was redone in the iOS 26 visual language. It is a skin, not a rewrite — every agent capability below behaves exactly as before.

- **Pure white canvas.** No tinted wallpaper, no colour blobs. Light mode is `#FFFFFF`, dark mode is `#000000`, so glass surfaces have a stable backdrop to sit on.
- **Layered glass instead of flat cards.** Surfaces are separated by a 10 dp shadow (6 % ambient / 10 % spot) plus a 1 dp highlight stroke at 15 % white, not by borders or fills.
- **iOS radius scale.** 10 / 14 / 18 / 22 / 26 / 28 / 32 / 36 dp, with cards at 26 dp, sheets at 28 dp, message bubbles at 20 dp and input fields at 26 dp.
- **Large title behaviour.** Scroll collapses the 34 pt title into the bar; the top bar is transparent and shares the page backdrop, so there is no grey-to-white seam where the header meets the list.
- **44 dp minimum touch targets.** Switches, send button and list rows all meet the iOS minimum.

The theme is opt-in through the theme picker — the stock presets are still there, and switching to another theme restores the original Material styling completely.

---

## Features

### Device Control

Tap, swipe, scroll, type, take screenshots, open apps, adjust brightness/volume, post notifications, check battery/WiFi/signal/location/sensors, read contacts & SMS, send SMS, set wallpaper, read/write NFC tags, sign and encrypt data with the Android Keystore, access external storage and SD cards, and manage ZIP archives. **80+ tools**, all built into Android. Each one stays off until you flip it on.

### Chat

When a reply ends in an error or comes back with no visible text, a continue chip appears among the suggestions so you can nudge it forward with one tap. Tap any tool call in a message to open its details and re-run it with the same arguments, without spending a new turn. Tap a composer attachment before sending to preview it: images open in a swipeable viewer, other files open through the system chooser.

### Shizuku

Install [Shizuku](https://github.com/RikkaApps/Shizuku/releases/latest) and the assistant can run shell commands at a higher privilege level than a normal app, without root and without Termux. Settings shows live status so you can tell whether Shizuku is installed, running, and authorized. Off by default on every assistant, behind Local Tools → Privileged tools.

### Workflows & Schedules

**Workflows** — Describe a trigger and action in plain language: *"when I get home, turn the ringer off."* 19 triggers (WiFi, Bluetooth, headphones, geofence, app launch, notifications, time, charging, screen state, and more) and 14 conditions decide when each fires. Receivers register only when needed, so battery drain stays minimal.

**Schedules** — Run tasks on any cadence: *"every Monday at 8am"*, *"every two hours"*, *"next Friday at 3pm."* Survives reboots and battery saver.

### Telegram Bot

Talk to your assistant from anywhere. Send a question, photo, PDF, or voice note. Approval prompts use simple Yes/No buttons. Where Telegram is blocked, point the bot at a SOCKS5 or HTTP proxy in its settings.

### In-App Browser

A real browser built into the app. The AI clicks through cookie banners, fills search boxes, scrolls, and reads pages back to you. A live action trail above the page shows each step, with a Stop button to interrupt the run mid-task.

### Web Search & Fetch

Search works with no API key out of the box: the **Built-in** engine (DuckDuckGo) is the default. The engine picker lists 19 in total if you'd rather bring your own key: Tavily, Exa, Brave, Perplexity, Jina, Firecrawl, SearXNG, Bing, Serper, Ollama, and more.

`web_fetch` retrieves and paginates a page; `web_extract` strips nav and boilerplate down to article text. Both are capped at 30 seconds and blocked from private network targets at DNS resolution time.

### File Manager

Find files, read them, save new ones, copy, move, rename, delete. System folders outside your app's sandbox are off-limits, even if you ask.

### Workspace

A real Linux environment on the phone. The AI runs shell commands, reads, writes, and patches files in it, and browses the tree in a built-in file manager. Long-running work survives across turns through `workspace_run_background` / `workspace_background_status` / `workspace_background_kill`.

### SSH

Save your servers once. Run commands, upload files, pull backups, check disk space, tail logs — all from chat. Works on WiFi or cell.

### Music & Media

Play music through Android's normal media controls: lock-screen art, headphone keys, the works. Your queue survives force-stops via snapshot fallback.

### Skills

Drop a Markdown skill file and the AI gains a new playbook. A bundled catalog ships with a QR generator, Wikipedia query box, piano, interactive map, and more.

### Sub-Agents

For long tasks, the main assistant dispatches focused sub-agents into clean side-contexts, optionally on smaller, cheaper models. Run multiple in parallel; each result comes back as a single summary. `/stop` cascades cancellation through every active child.

### Context Compaction

Long agent runs fill the context window and eventually fail. Compaction summarizes older turns automatically when usage crosses a threshold you set, keeping recent tool calls and their results.

### Doctor

A built-in health checkup: permissions, background services, database integrity, network, Termux, Shizuku, MCP servers, sub-agent profiles, skills, workspaces, the Telegram proxy and context compaction. Tap auto-fix to grant permissions, restart services, or rebuild search indexes.

### MCP Servers

Connect [Model Context Protocol](https://modelcontextprotocol.io) servers and the AI gains whatever tools they expose. Every change is approval-gated.

### Safety & Privacy

1. **Per-assistant toggles** — Every tool starts off. Flip on only what you want.
2. **Per-call approval** — Tools that change something ask before running.
3. **HARDLINE floor** — Genuinely dangerous commands (wipe, reboot, fork bombs, system file destruction) are blocked unconditionally.

Passwords and API keys never hit log files. Cloud backups skip saved credentials. Web fetches are refused at DNS resolution if they resolve to a private network address.

---

## Quick Start

### 1. Install

Grab the newest `app-release.apk` from [Releases](https://github.com/jiaojiaxun/rikkahub-Mess-with-branches/releases). Pre-release builds are named `fix/batch1 build (run N)`.

> **Signing warning.** CI falls back to a throwaway debug keystore when no release signing secrets are configured, so two builds do not always share a certificate. If an install fails with a signature mismatch, uninstall the old build first and restore from a backup — and back up your chats before uninstalling.

> **App ID** is `excp.rikkahub`, so this fork installs alongside upstream RikkaHub.

### 2. Add an LLM Provider

**Settings → Providers → pick one → paste your API key.**

- **OpenRouter** — auto-detected model capabilities, pricing, routing, plus fallback models tried in order
- **Codex** — sign in with your ChatGPT account
- **Grok** — sign in with your xAI account
- **Local · LiteRT** — download a local model (Gemma, Qwen). No key, no network
- **AICore** — Gemini Nano on Pixel 8/9/10+, requires the AICore Beta

### 3. Turn On What You Want

**Settings → Assistants → tap your assistant → Local Tools.** If you don't turn anything on, the app behaves exactly like vanilla RikkaHub.

### 4. (Optional) Telegram Bot

1. Message [@BotFather](https://t.me/BotFather) with `/newbot` to get a token
2. Message [@userinfobot](https://t.me/userinfobot) with `/start` to get your numeric user ID
3. Tell the assistant: *"Set up the Telegram bot. Token is `<token>`. My user id is `<id>`."*

---

## Requirements

| | |
|---|---|
| **Architecture** | `arm64-v8a` only |
| **Android** | 8.0+ (minSdk 26), targetSdk 37, compileSdk 37 |
| **Size** | ~50 MB APK, roughly 100–130 MB once installed |
| **LLM Provider** | Any OpenAI-compatible endpoint, OpenAI, Google, Anthropic, OpenRouter, Codex, Grok, Ollama, or a local LiteRT model |

---

## Languages

The packaged build ships **English and 简体中文** only. Upstream carries seven locales; batch301 dropped the rest (日本語, 한국어, Русский, العربية, 繁體中文) to cut the APK size, and the current locale filter keeps just `zh` and `en`. Traditional Chinese strings still exist in the tree but are no longer packaged.

---

## Building from Source

### Toolchain

| | |
|---|---|
| JDK | 21 |
| Android SDK | Platform 37, Build-Tools 37.0.0 |
| NDK | 28.2.13676358 |
| Web UI deps | [bun](https://bun.sh) |
| Web UI bundle | [pnpm](https://pnpm.io) — `:web:buildWebUi` shells out to `pnpm run build` on Linux |

Both `bun` and `pnpm` must be on `PATH`: bun installs `web-ui/` dependencies, pnpm produces the static bundle that gets copied into `web/src/main/resources/static`.

Submodules must be initialised, including `material3/material-color-utilities` and `llama-cpp/native/llama.cpp`:

```bash
git clone --recurse-submodules https://github.com/jiaojiaxun/rikkahub-Mess-with-branches.git
cd rikkahub-Mess-with-branches
git checkout fix/batch1
```

### Apply the patch series first

The source tree on `fix/batch1` is assembled by the patch scripts, in order. The workflow rewrites each script's `exit(1)` to `exit(0)` so a skip never blocks the build, then runs them all:

```bash
sed -i 's/exit(1)/exit(0)/g' scripts/patch_*.py
for f in scripts/patch_chat_ui_tools.py \
         scripts/patch_local_tool_page.py \
         scripts/patch_skin_store_init.py \
         scripts/patch_chat_page_html.py \
         $(ls scripts/patch_batch*.py | sort -V); do
  python3 "$f"
done
```

If you skip this step the project will not compile — the patches add classes the Kotlin sources reference.

> **Note:** `fix/batch1` carries both the patch scripts and their output. Replaying the scripts on an already-patched tree makes most of them fail on anchors — that is a duplicate application, not a missing feature. See [scripts/README-batches.md](scripts/README-batches.md).

### Build

```bash
cd web-ui
bun install --registry=https://registry.npmjs.org
pnpm run build
cd ..
./gradlew :app:assembleRelease
```

The APK lands in `app/build/outputs/apk/release/app-release.apk`.

> Building the release variant runs R8, which needs roughly 3 GB of heap. On a 4 GB machine it gets killed by the OOM reaper — either raise the heap or build with `-x lintVitalRelease -x lintVitalAnalyzeRelease` and a minimal `max-workers`.

---

## Release pipeline

`.github/workflows/build-apk.yml` builds and publishes automatically.

| | |
|---|---|
| **Triggers** | push to `fix/**`, `port/**`, `feat/chat-dual-mode-html`, or manual `workflow_dispatch` |
| **Steps** | submodules → JDK 21 + bun + pnpm → signing → rewrite `exit(1)` → 422 patch scripts → snapshot branch → compile / R8 / unit tests → locale audit → publish |
| **Tag** | `fix-batch1-run<GITHUB_RUN_NUMBER>` |
| **Release title** | `fix/batch1 build (run N)`, marked pre-release |
| **Asset** | `app-release.apk` |
| **Version stamp** | `versionCode = 181 × 100000 + run`, `versionName = 2.4.14+runN` |

The version stamp comes from `scripts/patch_batch132.py`, so every artifact from CI is monotonic and can upgrade over the previous one — provided both were signed with the same key.

---

## Credits

Stands on the shoulders of giants:

| Project | Role |
|---|---|
| [RikkaHub](https://github.com/rikkahub/rikkahub) | The upstream chat client this forks |
| [ExTV/rikkahub-agent](https://github.com/ExTV/rikkahub-agent) | The agent layer this fork builds on |
| [cron-utils](https://github.com/jmrozanec/cron-utils) | Cron parser for the scheduler |
| [whisper.cpp](https://github.com/ggerganov/whisper.cpp) | On-device speech-to-text |
| [Termux](https://github.com/termux/termux-app) | Shell + package manager |
| [JSch (mwiede fork)](https://github.com/mwiede/jsch) | Native SSH client |
| [FlorisBoard](https://github.com/florisboard/florisboard) | Base for the companion agent keyboard |

This fork is unaffiliated with upstream RikkaHub maintainers. All credit for the underlying chat client, provider abstraction and UI design goes to the upstream team.

代码部分衍生自 [ExTV/rikkahub-agent](https://github.com/ExTV/rikkahub-agent) 与 [AAAelina/rikkahub-agent](https://github.com/AAAelina/rikkahub-agent)（AGPL-3.0）。

### 中文速览

- **这是什么**：RikkaHub 的 Agent 增强分支，`fix/batch1` 是主发布线。
- **界面**：iOS 26 Liquid Glass 皮肤，纯白背景 + 玻璃分层；只改外观，功能不变，主题可切换回原版。
- **怎么装**：去 Releases 下载最新的 `app-release.apk`。**装不上就先卸载旧版**——CI 的签名不一定和上一版相同，卸载前记得备份聊天记录。
- **怎么编**：需要 JDK 21 + SDK 37 + NDK 28，并同时装好 **bun 和 pnpm**；先按顺序跑完 `scripts/patch_*.py`（422 个），再 `./gradlew :app:assembleRelease`，否则编译不过。
- **这版改了什么**：见 [Fork changelog](#fork-changelog-batch-1---418) 与 [docs/FORK-CHANGELOG.md](docs/FORK-CHANGELOG.md)。重点是 iOS 26 玻璃界面、Claude 杂志风预设、思考抽屉、流式平滑、每对话独立模型、短期记忆、rootfs 多镜像回退、手机操控，以及把中文覆盖率补到约 84%。
- **语言**：包里只有**英文和简体中文**，其余语言已剔除以减小体积。

---

## License

GNU AGPL-3.0, inherited from [upstream](https://github.com/rikkahub/rikkahub). See [LICENSE](LICENSE).
