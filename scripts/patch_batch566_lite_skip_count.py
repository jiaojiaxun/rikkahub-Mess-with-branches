#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh566 精简备份跳过文件时要报数（不许静默丢文件）。

问题：LITE 格式按 3MB 上限和「是否带图片」剔文件，剔掉多少从来不说。
用户以为"备份完成 = 全都在"，换机恢复后才发现大文件没了 —— 典型的假成功。

这一批只做一件事：把被剔掉的文件数出来，写进导出完成的提示里。
  - backupFileEntries 从表达式体改成块体，多返回一个"跳过计数"（原 body 整体缩进一级）；
  - 两个 walkTopDown 过滤改成"先收全，再逐个判断"，把超限/被排除的计入；
  - 完成提示里带「另有 N 个文件被精简格式跳过」。

用法：python3 patch_batch566_lite_skip_count.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh566'

SYNC = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt'

SIG_OLD = '    private fun backupFileEntries(full: Boolean, maxFileSize: Long = Long.MAX_VALUE, includeImages: Boolean = true): List<Pair<File, String>> = buildList {'
SIG_NEW = NL.join([
    '    // ' + MARK + ': 多返回一个「被剔掉的文件数」，别让精简格式静默丢文件',
    '    private fun backupFileEntries(full: Boolean, maxFileSize: Long = Long.MAX_VALUE, includeImages: Boolean = true): Pair<List<Pair<File, String>>, Int> {',
    '        var skippedFiles = 0',
    '        val entries = buildList {',
])

# 函数结尾：三个右括号之后紧接 restoreFromBackupFile
END_OLD = NL.join([
    '                add(file to "$archiveRoot/${file.relativeTo(root).invariantSeparatorsPath}")',
    '            }',
    '        }',
    '    }',
    '',
    '    private suspend fun restoreFromBackupFile(',
])
END_NEW = NL.join([
    '                    add(file to "$archiveRoot/${file.relativeTo(root).invariantSeparatorsPath}")',
    '                }',
    '            }',
    '        }',
    '        return Pair(entries, skippedFiles)',
    '    }',
    '',
    '    private suspend fun restoreFromBackupFile(',
])

LOOP1_OLD = NL.join([
    '                root.walkTopDown().filter { it.isFile && it.length() <= maxFileSize && (includeImages || it.extension.lowercase() !in IMAGE_EXTS) }.forEach { file ->',
    '                    val relative = file.relativeTo(root).invariantSeparatorsPath',
])
LOOP1_NEW = NL.join([
    '                root.walkTopDown().filter { it.isFile }.forEach { file ->',
    '                    // ' + MARK + ': 超限或图片被排除的文件不是「没有」，要计数报出去',
    '                    if (file.length() > maxFileSize || !(includeImages || file.extension.lowercase() !in IMAGE_EXTS)) {',
    '                        skippedFiles += 1',
    '                        return@forEach',
    '                    }',
    '                    val relative = file.relativeTo(root).invariantSeparatorsPath',
])

LOOP2_OLD = NL.join([
    '                root.walkTopDown().filter { it.isFile && it.length() <= maxFileSize && (includeImages || it.extension.lowercase() !in IMAGE_EXTS) }.forEach { file ->',
    '                    val leaf = file.name.lowercase()',
])
LOOP2_NEW = NL.join([
    '                root.walkTopDown().filter { it.isFile }.forEach { file ->',
    '                    // ' + MARK + ': 同上，这里也别静默',
    '                    if (file.length() > maxFileSize || !(includeImages || file.extension.lowercase() !in IMAGE_EXTS)) {',
    '                        skippedFiles += 1',
    '                        return@forEach',
    '                    }',
    '                    val leaf = file.name.lowercase()',
])

CALL_OLD = '            val fileEntries = if (includeFiles) backupFileEntries(full, liteMax, includeImages) else emptyList()'
CALL_NEW = NL.join([
    '            // ' + MARK + ': 第二个返回值是被精简格式剔掉的文件数',
    '            val (fileEntries, skippedFiles) = if (includeFiles) {',
    '                backupFileEntries(full, liteMax, includeImages)',
    '            } else {',
    '                Pair(emptyList<Pair<File, String>>(), 0)',
    '            }',
])

WARN_OLD = '            val warning = officialWarning?.let { "；官方兼容部分生成失败（$it），此备份只能由本分支恢复" }.orEmpty()'
WARN_NEW = NL.join([
    '            // ' + MARK + ': 剔掉的文件必须在提示里出现，别让用户以为全都备份了',
    '            val skippedNote = if (skippedFiles > 0) "；另有 ${skippedFiles} 个文件被精简格式跳过（超过体积上限或图片类型被排除）" else ""',
    '            val warning = officialWarning?.let { "；官方兼容部分生成失败（$it），此备份只能由本分支恢复" }.orEmpty() + skippedNote',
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


def reindent_block(text):
    """把 backupFileEntries 的表达式体整体缩进一级，改成块体。"""
    i = text.find(SIG_OLD)
    if i < 0:
        fail('signature missing')
    j = text.find(END_OLD, i)
    if j < 0:
        fail('function end anchor missing')
    body = text[i + len(SIG_OLD):j]          # 从 `{` 之后到结尾三括号之前
    tail = text[j + len(END_OLD):]
    lines = body.split(NL)
    if lines and lines[0].strip() == '':
        lines = lines[1:]                    # 去掉紧跟 `{` 的空行
    out = []
    for ln in lines:
        out.append(('    ' + ln) if ln.strip() else ln)
    body = NL.join(out)
    body = replace_once(body, LOOP1_OLD, LOOP1_NEW, 'loop1')
    body = replace_once(body, LOOP2_OLD, LOOP2_NEW, 'loop2')
    new = SIG_NEW + NL + body + END_NEW + tail
    return text[:i] + new


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    path = os.path.join(root, SYNC)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    base = text
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    text = reindent_block(text)
    text = replace_once(text, CALL_OLD, CALL_NEW, 'call-site')
    text = replace_once(text, WARN_OLD, WARN_NEW, 'warning')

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
    print('APPLIED ' + MARK + ' -> WebDavSync.kt')


if __name__ == '__main__':
    main()
