#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh561 插件本体进备份包。

问题：插件装在 filesDir/orangechat/plugins/<id>/（manifest.json + 脚本），
备份的目录清单里从来没有它，所以换机恢复后「插件全没了」，对话里引用插件的
消息还在，点开是空。这一批只做一件事：让插件目录跟着 FULL 备份往返。

改三处，缺一处就废：
  1. 导出清单加 orangechat/plugins（只加 FULL，LITE 仍精简）
  2. 恢复端把 orangechat 认成已知根（否则走「未知前缀跳过」，文件全丢）
  3. 落地清单加 orangechat（否则暂存了不写回 App 目录 → rh533 那个老毛病）

用法：python3 patch_batch561_plugin_bundle.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh561'

SYNC = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt'
REST = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def replace_once(text, old, new, where):
    n = text.count(old)
    if n != 1:
        fail(where + ': anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    sync_path = os.path.join(root, SYNC)
    rest_path = os.path.join(root, REST)
    for p in (sync_path, rest_path):
        if not os.path.isfile(p):
            fail('missing file: ' + p)

    sync = load(sync_path)
    rest = load(rest_path)

    if MARK in sync and MARK in rest:
        print('SKIP ' + MARK + ' (already applied)')
        return

    # ---- 1. 导出：FULL 清单加插件目录 --------------------------------------
    old_tree = '                "plugin_data", // rh536: 插件存下来的文件'
    new_tree = old_tree + NL + '                "orangechat/plugins", // ' + MARK + ': 插件本体（manifest.json + 脚本），以前只备份了对话里对插件的引用'
    sync = replace_once(sync, old_tree, new_tree, 'sync:full-trees')

    # 插件目录里同名叶子（settings.json 之类）不进包，别让恢复端的兼容路径误读
    old_guard = '            val guarded = folder == "workspace" || folder == "chat-html" || folder == "plugin_data"'
    new_guard = old_guard + ' || folder.startsWith("orangechat") // ' + MARK
    sync = replace_once(sync, old_guard, new_guard, 'sync:guarded')

    # ---- 2. 恢复：orangechat 认成已知根（单段！值不能再带 /plugins）----------
    old_seg = '"chat-html", "plugin_data", "plugin-data") }) when (parts.lastOrNull()?.lowercase()) {'
    new_seg = '"chat-html", "plugin_data", "plugin-data", "orangechat") }) when (parts.lastOrNull()?.lowercase()) {'
    rest = replace_once(rest, old_seg, new_seg, 'rest:known-roots')

    old_alias = '            "plugin-data" to "plugin_data", // rh536'
    new_alias = old_alias + NL + '            "orangechat" to "orangechat", // ' + MARK + ': 插件本体，单段根，后面照原样保 plugins/'
    rest = replace_once(rest, old_alias, new_alias, 'rest:root-aliases')

    # ---- 3. 恢复：落地清单加 orangechat --------------------------------------
    old_land = '            "workspace", // rh536: 归档里的 agent-workspace 已经换成这个规范名'
    new_land = old_land + NL + '            "orangechat", // ' + MARK + ': 插件本体，暂存了要真写回 filesDir'
    rest = replace_once(rest, old_land, new_land, 'rest:landing-roots')

    # ---- 结构粗筛 ----------------------------------------------------------
    for path, base, new in ((sync_path, load(sync_path), sync), (rest_path, load(rest_path), rest)):
        for open_ch, close_ch in (('(', ')'), ('{', '}')):
            d0 = base.count(open_ch) - base.count(close_ch)
            d1 = new.count(open_ch) - new.count(close_ch)
            if d0 != d1:
                fail('bracket drift ' + path + ' ' + open_ch + close_ch)
        if new.count(BS) != base.count(BS):
            fail('backslash delta in ' + path)

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(sync_path, sync)
    save(rest_path, rest)
    print('APPLIED ' + MARK + ' -> WebDavSync.kt + BackupArchiveRestorer.kt')


if __name__ == '__main__':
    main()
