#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh571 合并模式「零命中」不许报「合并完成」。

问题：`applyStagedMerge` 最后无条件 `onProgress("合并完成", result.summary())`。
可 merge 完全可能什么都没命中：
  - 用户在确认页把每一项都设成「跳过」；
  - plan 里本来就是空的（对方文件里没有可合并的东西）；
  - 只勾了数据库，但对比下来全是一样的对话。
这时 UI 上写着「合并完成：导入 0，替换 0，保留本地 0，并存 0，合并版本 0，跳过 0」，
用户以为对话都合进来了，回去一看一条没多 —— 和 rh551 拦的"空恢复"是同一类假成功。

这一批只做一件事：把"到底改动了什么"数清楚，全为 0 就抛错说清楚，不再报完成。

用法：python3 patch_batch571_merge_zero_hit_guard.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh571'

RESTORER = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'

SETTINGS_OLD = NL.join([
    '            if (staged.importedSettings != null && plan.settings != null) {',
    '                onProgress(BackupProgress("合并设置", detail = "按确认结果应用供应商、助手与偏好"))',
    '                applyMergeSettings(staged.importedSettings, plan.settings)',
    '            }',
])
SETTINGS_NEW = NL.join([
    '            var settingsApplied = false // ' + MARK + ': 设置到底写没写，后面要用它判"零命中"',
    '            if (staged.importedSettings != null && plan.settings != null) {',
    '                onProgress(BackupProgress("合并设置", detail = "按确认结果应用供应商、助手与偏好"))',
    '                applyMergeSettings(staged.importedSettings, plan.settings)',
    '                settingsApplied = true',
    '            }',
])

FILES_OLD = NL.join([
    '            if (staged.config.items.contains(me.rerere.rikkahub.data.datastore.WebDavConfig.BackupItem.FILES)) {',
    '                copyStagedFilesToApp(staged.stagingDir, onProgress)',
    '            }',
])
FILES_NEW = NL.join([
    '            // ' + MARK + ': 文件也要计数，否则"只勾了文件、但文件全是 0"也算成功',
    '            val mergeAppliedFiles = if (staged.config.items.contains(',
    '                    me.rerere.rikkahub.data.datastore.WebDavConfig.BackupItem.FILES',
    '                )',
    '            ) {',
    '                copyStagedFilesToApp(staged.stagingDir, onProgress)',
    '            } else {',
    '                0',
    '            }',
])

PREFS_OLD = NL.join([
    '            staged.servicePrefs?.let { raw ->',
    '                onProgress(BackupProgress("恢复高级服务", detail = "工具授权、定时任务、浏览器开关"))',
    '                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)',
    '                Log.i(TAG, "高级服务偏好写回 " + applied + " 项")',
])
PREFS_NEW = NL.join([
    '            var mergeServicePrefs = 0 // ' + MARK,
    '            staged.servicePrefs?.let { raw ->',
    '                onProgress(BackupProgress("恢复高级服务", detail = "工具授权、定时任务、浏览器开关"))',
    '                val applied = me.rerere.rikkahub.data.sync.ServicePrefsBackup.restore(context, raw)',
    '                mergeServicePrefs = applied',
    '                Log.i(TAG, "高级服务偏好写回 " + applied + " 项")',
])

DONE_OLD = '            onProgress(BackupProgress("合并完成", detail = result.summary()))'
DONE_NEW = NL.join([
    '            // ' + MARK + ': 四类都 0 就是"什么都没变"，不能报完成（和 rh551 拦空恢复同一个道理）',
    '            val nothingApplied = !settingsApplied && mergeAppliedFiles == 0 && mergeServicePrefs == 0 &&',
    '                result.imported == 0 && result.replaced == 0 && result.keptLocal == 0 &&',
    '                result.forked == 0 && result.versionsMerged == 0',
    '            require(!nothingApplied) {',
    '                "这次合并没有改动任何内容（对话、设置、文件、高级服务都是 0）。" +',
    '                    "如果你在确认页把每一项都设成了「跳过」，那就等于没合并；换个选择再试一次。"',
    '            }',
    DONE_OLD,
])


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

    path = os.path.join(root, RESTORER)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    base = text
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    text = replace_once(text, SETTINGS_OLD, SETTINGS_NEW, 'settings-flag')
    text = replace_once(text, FILES_OLD, FILES_NEW, 'files-count')
    text = replace_once(text, PREFS_OLD, PREFS_NEW, 'prefs-count')
    text = replace_once(text, DONE_OLD, DONE_NEW, 'zero-hit-guard')

    for open_ch, close_ch in (('(', ')'), ('{', '}')):
        d0 = base.count(open_ch) - base.count(close_ch)
        d1 = text.count(open_ch) - text.count(close_ch)
        if d0 != d1:
            fail('bracket drift ' + open_ch + close_ch + ' base=' + str(d0) + ' new=' + str(d1))
    if text.count(BS) != base.count(BS):
        fail('backslash delta')

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(path, text)
    print('APPLIED ' + MARK + ' -> BackupArchiveRestorer.kt')


if __name__ == '__main__':
    main()
