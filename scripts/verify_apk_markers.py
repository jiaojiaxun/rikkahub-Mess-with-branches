#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Report which feature markers actually survived into the built APK, plus a
structural smoke check of the artefact itself.

Why this exists: docs/MAINTENANCE.md §2 says a feature is proven by the
artefact, not by the log, and then names a workflow step that does that check.
The step did not exist - the check was done by hand after every delivery, which
is exactly the kind of claim that rots. This script is that step.

Two halves, on purpose:

1. **Markers** - plain literals chosen because they are known to survive R8:
   string constants, a file name, and class names kept by a keep rule. Searched
   in the dex files *and* in resources.arsc, because a resource name (or the UI
   string behind it) never reaches dex - the first version of this script
   searched dex only and reported a false MISS for every dialog toast.
2. **Smoke** - the cheap structural facts that a stale or half-built APK gets
   wrong even when every marker is present: one ABI only, the native libraries
   the app cannot start without, a real resources.arsc, a classes.dex, and a
   size that has not quietly doubled. This is not a launch test - the artefact
   is arm64-only and the CI runners are x86_64, so nothing here can execute it;
   it is the part of a smoke test that a zip can answer.

Report-only on purpose (maintenance rule 3: keep a new gate report-only until it
has been observed passing). `--strict` turns a missing marker or a failed smoke
check into exit 1, for the day the list has been green for a while.
"""

import os
import sys
import zipfile

# (human label, literal that must appear in a dex file or in resources.arsc)
MARKERS = [
    ('usage aggregated in SQLite', '在本地逐条解析消息 usage'),
    ('stats snapshot cache file', 'stats_snapshot.json'),
    ('stats snapshot store', 'StatsSnapshotStore'),
    ('previous stats snapshot reuse', '读取上次的统计快照'),
    ('liquid glass surfaces', 'LiquidGlass'),
    ('iOS theme switch', 'LocalIosTheme'),
    ('device model whitelist', '23117RK66C'),
    # resource names and UI strings live in resources.arsc, not in dex
    # rh497: 换助手改成"开新对话"，旧的两条文案已随行为一起去掉，这里跟着换
    ('assistant switch new chat toast', '下开新对话'),
    ('assistant switch failure toast', '新建对话失败：'),
    ('device profile verified copy', 'device_profile_verified'),
    # rhOps468-473: 操作日志 / 同步助手。四个标记分别落在日志本体、面板、
    # 权限开关记录和到点文案上：任意一环被 R8 或锚点丢失吃掉都会在这里翻红。
    ('ops journal file', 'ops_journal.jsonl'),
    ('ops sync assistant panel', '同步助手'),
    ('ops permission record', '清空所有工具授权'),
    ('ops due countdown copy', '即将同步'),
    # rhOps478: 面板加了累计/已同步计数行，跟着一起盯
    ('ops synced counter copy', '累计记录'),
    # rhOps485: 会话重命名 / 删除会话 / 供应商增删 四条新文案
    ('ops conversation rename', '重命名会话：'),
    ('ops conversation delete', '删除会话：'),
    ('ops provider add', '新增模型供应商：'),
    ('ops provider remove', '删除模型供应商：'),
    # rh495/496/497: 同步暂停、面板可滑动、换助手开新对话
    ('ops sync pause button', '暂停自动同步'),
    ('ops sync paused copy', '自动同步暂停中'),
    ('files sheet scroll switch', '面板可上下滑动'),
    # rhOps486: 助手级开关 + 工作区级授权
    ('ops assistant tool on', '开启本地工具（'),
    ('ops assistant tool off', '关闭本地工具（'),
    ('ops workspace grant', '工作区工具授权免确认：'),
    ('ops workspace ask', '工作区工具改为每次确认：'),
    # rhOps487: 全局开关 + MCP 启停
    ('ops global on', '打开开关：'),
    ('ops global off', '关闭开关：'),
    ('ops mcp on', '启用 MCP 服务：'),
    ('ops mcp off', '停用 MCP 服务：'),
    # rhOps488: 浏览器工具 / 插件 / 聊天皮肤 / 存储授权
    ('ops browser tool', '开启浏览器工具：'),
    ('ops chat skin', '开启聊天皮肤'),
    ('ops storage grant', '授权存储目录：'),
    # 插件管理页当前无导航入口（整条链被 R8 剥掉），记录保留但不作门禁
    ('ops storage revoke', '系统撤销存储目录授权：'),
    # rhOps490: 单张生成图的气泡大图 + 左下角下载按钮（contentDescription 字面量）
    ('ops bubble save image', '保存图片'),
    # rh500: 同步包里带的是这一轮的对话正文（增量），不是一行摘要、也不是整库 zip
    ('ops sync conversation copy', '对话内容：已同步'),
    ('ops sync conversation first', '第一次同步会把现有会话一起带上'),
    ('ops sync conversation fallback', '数据库不可用：'),
]

# The APK ships arm64-v8a only; anything else means an ABI change slipped in.
EXPECTED_ABIS = {'arm64-v8a'}

# Native libraries the app cannot start without, by feature: llama.cpp (local
# GGUF), LiteRT (local LiteRT-LM), proot/busybox (workspace shell), mupdf (PDF),
# sqlite3x (the store), quickjs (JS tools).
REQUIRED_SO = [
    'libllama.so',
    'libggml-cpu.so',
    'liblitertlm_jni.so',
    'libproot_exec.so',
    'libbusybox.so',
    'libmupdf_java.so',
    'libsqlite3x.so',
    'libquickjs-android-wrapper.so',
]

# A release APK from this tree is ~50 MB. 80 MB means something large moved in.
MAX_APK_BYTES = 80 * 1024 * 1024


def searchable_blobs(apk):
    """Everything a marker can hide in: the dex files and the resource table."""
    with zipfile.ZipFile(apk) as z:
        names = [n for n in z.namelist()
                 if (n.startswith('classes') and n.endswith('.dex'))
                 or n == 'resources.arsc']
        for n in names:
            yield n, z.read(n)


def smoke(apk):
    """Return a list of failures; empty means the zip looks structurally right."""
    fails = []
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        size = os.path.getsize(apk)

        libs = [n for n in names if n.startswith('lib/') and n.endswith('.so')]
        abis = sorted({n.split('/')[1] for n in libs if n.count('/') >= 2})
        print('  abis        %s (%d native libs)' % (', '.join(abis) or 'none', len(libs)))
        if set(abis) != EXPECTED_ABIS:
            fails.append('abis %s, expected %s' % (abis, sorted(EXPECTED_ABIS)))

        present = {n.split('/')[-1] for n in libs}
        found = [so for so in REQUIRED_SO if so in present]
        for so in REQUIRED_SO:
            if so not in present:
                fails.append('missing %s' % so)
        print('  native      %d/%d required present' % (len(found), len(REQUIRED_SO)))

        dexes = sorted(n for n in names if n.endswith('.dex'))
        print('  dex         %s' % (', '.join(dexes) or 'none'))
        if 'classes.dex' not in dexes:
            fails.append('classes.dex absent')

        if 'resources.arsc' not in names:
            fails.append('resources.arsc absent')

        mb = size / (1024.0 * 1024.0)
        print('  size        %.1f MB' % mb)
        if size > MAX_APK_BYTES:
            fails.append('apk %.1f MB > %.0f MB ceiling' % (mb, MAX_APK_BYTES / 1048576.0))
    return fails


def main(argv):
    if len(argv) < 2:
        print('usage: verify_apk_markers.py <apk> [--strict]')
        return 2
    apk = argv[1]
    strict = '--strict' in argv[2:]
    if not os.path.exists(apk):
        print('::warning title=ApkMarkers::apk not found: %s' % apk)
        return 0 if not strict else 1

    haystacks = list(searchable_blobs(apk))
    dex_count = len([1 for n, _ in haystacks if n.endswith('.dex')])
    dex_total = sum(len(b) for n, b in haystacks if n.endswith('.dex'))
    print('apk: %s (%d dex files, %d dex bytes, %d searchable entries)'
          % (apk, dex_count, dex_total, len(haystacks)))

    missing = []
    for label, needle in MARKERS:
        raw = needle.encode('utf-8')
        hit = next((n for n, b in haystacks if raw in b), None)
        if hit:
            print('  ok    %-32s %s' % (label, hit))
        else:
            print('  MISS  %-32s %r' % (label, needle))
            missing.append(label)

    print('smoke:')
    smoke_fails = smoke(apk)
    for f in smoke_fails:
        print('  FAIL  %s' % f)
    if not smoke_fails:
        print('  ok    one arm64 abi, required native libs, dex + arsc, size in range')

    if missing and smoke_fails:
        print('::warning title=ApkAudit::%d marker(s) missing (%s); smoke: %s'
              % (len(missing), ', '.join(missing), '; '.join(smoke_fails)))
    elif missing:
        print('::warning title=ApkMarkers::%d marker(s) missing: %s'
              % (len(missing), ', '.join(missing)))
    elif smoke_fails:
        print('::warning title=ApkSmoke::%s' % '; '.join(smoke_fails))
    else:
        print('::notice title=ApkMarkers::all %d markers present, smoke ok' % len(MARKERS))

    return 1 if (missing or smoke_fails) and strict else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
