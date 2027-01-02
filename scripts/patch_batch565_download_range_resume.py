#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh565 下载断点续传（Range）+ 下完的长度校验。（含修正：补 io.ktor.client.request.header 导入）

问题：备份包动辄几十 MB，网一断就得从 0 重下；而且下载被截断时，
旧代码照样报 success —— 用户得到一个坏 ZIP，恢复时才炸。

这一批只做一件事：让下载"能接着下"，并且"没下完就说没下完"。
  - 有半个文件就带 Range: bytes=N- 续；
  - 只有 206 才算续上；回 200 说明服务器忽略了 Range，必须删掉重写（否则前半段是旧数据）；
  - 回 416 说明断点比远端还大，丢弃断点从头来；
  - 下完必须长度对得上，否则抛 IOException（外层 rh563 会重试，且从新断点续）；
  - 不伪造 Content-Range：WebDAV 的 PUT 没有标准续传语义，上传仍整份重传。

用法：python3 patch_batch565_download_range_resume.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh565'

CLIENT = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavClient.kt'

IMPORT_ANCHOR = 'import java.io.File'
IMPORT_NEW = IMPORT_ANCHOR + NL + 'import java.io.FileOutputStream // ' + MARK

# 这一行是 CI 抓出来的：HttpRequestBuilder.header 是 ktor 的扩展函数，本文件原本只导了 headers{}
KTOR_ANCHOR = 'import io.ktor.client.request.headers'
KTOR_NEW = 'import io.ktor.client.request.header // ' + MARK + NL + KTOR_ANCHOR

OLD = NL.join([
    '            httpClient.prepareRequest(url) {',
    '                method = HttpMethod.Get',
    '                basicAuth(config.username, config.password)',
    '            }.execute { response ->',
    '                if (!response.status.isSuccess()) {',
    '                    val errorBody = response.bodyAsText()',
    '                    Log.e(TAG, "downloadToFile failed: ${response.status} - $errorBody")',
    '                    throw WebDavException("Failed to download: ${response.status}", response.status.value, errorBody)',
    '                }',
    '',
    '                val channel = response.bodyAsChannel()',
    '                val total = response.contentLength() ?: -1L',
    '                var completed = 0L',
    '                targetFile.parentFile?.mkdirs()',
    '                targetFile.outputStream().use { outputStream ->',
])

NEW = NL.join([
    '            // ' + MARK + ': 上一次尝试写到一半断开时磁盘上还留着半个文件，从断点续而不是从头再来。',
    '            val resumeFrom = if (targetFile.isFile) targetFile.length() else 0L',
    '            if (resumeFrom > 0L) Log.i(TAG, "downloadToFile 从 $resumeFrom 字节处续传")',
    '            httpClient.prepareRequest(url) {',
    '                method = HttpMethod.Get',
    '                basicAuth(config.username, config.password)',
    '                if (resumeFrom > 0L) header("Range", "bytes=$resumeFrom-") // ' + MARK,
    '            }.execute { response ->',
    '                if (response.status.value == 416) {',
    '                    // ' + MARK + ': 断点比远端还大（文件被换成小的了）→ 丢掉半个文件从头下',
    '                    Log.w(TAG, "downloadToFile 收到 416：断点失效，丢弃后从头下载")',
    '                    targetFile.delete()',
    '                    throw WebDavException("断点比远端文件还大，已丢弃断点重下", response.status.value, "")',
    '                }',
    '                if (!response.status.isSuccess()) {',
    '                    val errorBody = response.bodyAsText()',
    '                    Log.e(TAG, "downloadToFile failed: ${response.status} - $errorBody")',
    '                    throw WebDavException("Failed to download: ${response.status}", response.status.value, errorBody)',
    '                }',
    '',
    '                // ' + MARK + ': 只有 206 才算真续上；回 200 说明服务器忽略了 Range，必须整份重写',
    '                val resumed = resumeFrom > 0L && response.status.value == 206',
    '                if (!resumed && targetFile.isFile) targetFile.delete()',
    '                val channel = response.bodyAsChannel()',
    '                val remaining = response.contentLength() ?: -1L',
    '                val total = if (remaining > 0L) remaining + (if (resumed) resumeFrom else 0L) else -1L',
    '                var completed = if (resumed) resumeFrom else 0L',
    '                targetFile.parentFile?.mkdirs()',
    '                FileOutputStream(targetFile, resumed).use { outputStream ->',
])

TAIL_ANCHOR = '                Log.d(TAG, "downloadToFile success: downloaded ${targetFile.length()} bytes")'
TAIL_NEW = NL.join([
    '                // ' + MARK + ': 长度对不上就是没下完，抛 IOException 让外层重试（还会从新断点续）',
    '                val expected = if (total > 0L) total else -1L',
    '                if (expected > 0L && targetFile.length() != expected) {',
    '                    throw java.io.IOException("下载不完整：期望 $expected 字节，实际 ${targetFile.length()} 字节")',
    '                }',
]) + NL + TAIL_ANCHOR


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

    path = os.path.join(root, CLIENT)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    base = text
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    text = replace_once(text, IMPORT_ANCHOR, IMPORT_NEW, 'import')
    text = replace_once(text, KTOR_ANCHOR, KTOR_NEW, 'import-ktor-header')
    text = replace_once(text, OLD, NEW, 'download-body')
    text = replace_once(text, TAIL_ANCHOR, TAIL_NEW, 'length-check')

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
    print('APPLIED ' + MARK + ' -> WebDavClient.kt')


if __name__ == '__main__':
    main()
