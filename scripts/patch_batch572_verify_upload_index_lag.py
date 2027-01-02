#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh572 上传校验：索引刷新慢的服务器别再被判「上传失败」。

现场：`WebDavSync.backup` 上传完会 `client.verifyUploaded(file.name, file.length())`，
本意是防"PUT 返回 200 但服务器没真存"。可 `verifyUploaded` 只查一次（head 失败就 list 一次），
有些 WebDAV（Nextcloud 的目录缓存、走 S3 网关的网盘）PUT 已经落盘，索引要过几百毫秒才刷出来。
这时它抛 404，用户看到「备份失败」，其实文件好好的；再点一次就好了——典型的假失败。

这一批只做一件事：把"查不到"改成有界等待（400ms / 1200ms，最多三次），
   查到就继续；三次都查不到仍然抛原来的 404 文案。
   **大小不符仍然立刻抛 409，不重试** —— 那是真截断，重试只会拖时间、还可能掩盖。

用法：python3 patch_batch572_verify_upload_index_lag.py <tree_root> [--dry]（CI 无参用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh572'

CLIENT = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavClient.kt'

CONST_OLD = 'private const val DEFAULT_COPY_BUFFER_SIZE = 16 * 1024'
CONST_NEW = NL.join([
    CONST_OLD,
    '// ' + MARK + ': 上传后校验给"索引刷新慢"的服务器三次机会（400/1200ms），不再一次查不到就判失败',
    'private const val VERIFY_MAX_ATTEMPTS = 3',
    'private const val VERIFY_RETRY_BASE_DELAY_MS = 400L',
])

LOOKUP_OLD = NL.join([
    '            val headInfo = head(path).getOrNull()',
    '            val remoteInfo = headInfo ?: list().getOrThrow().firstOrNull { resource ->',
    "                resource.displayName == path.substringAfterLast('/') ||",
    "                    resource.href.trimEnd('/').substringAfterLast('/') == path.substringAfterLast('/')",
    '            } ?: throw WebDavException(',
    '                "Uploaded file is not visible on the WebDAV server: $path",',
    '                404,',
    '                "PUT returned success, but HEAD/LIST could not find the resource",',
    '            )',
])
LOOKUP_NEW = NL.join([
    '            // ' + MARK + ': 有的服务器 PUT 已经落盘，目录索引要过一会儿才刷出来；',
    '            //   以前立刻查不到就当失败，用户重试一次又好了 —— 假失败比假成功更烦人。',
    "            val verifyLeaf = path.substringAfterLast('/')",
    '            var remoteInfo: WebDavResourceInfo? = null',
    '            var verifyWaitMs = VERIFY_RETRY_BASE_DELAY_MS',
    '            for (attempt in 1..VERIFY_MAX_ATTEMPTS) {',
    '                remoteInfo = head(path).getOrNull() ?: list().getOrNull()?.firstOrNull { resource ->',
    '                    resource.displayName == verifyLeaf ||',
    "                        resource.href.trimEnd('/').substringAfterLast('/') == verifyLeaf",
    '                }',
    '                if (remoteInfo != null) break',
    '                if (attempt < VERIFY_MAX_ATTEMPTS) {',
    '                    Log.w(TAG, "verifyUploaded: " + path + " 还查不到（可能索引还没刷新），" +',
    '                        verifyWaitMs + "ms 后再看一次")',
    '                    delay(verifyWaitMs)',
    '                    verifyWaitMs *= 3',
    '                }',
    '            }',
    '            val uploaded = remoteInfo ?: throw WebDavException(',
    '                "Uploaded file is not visible on the WebDAV server: $path",',
    '                404,',
    '                "PUT returned success, but HEAD/LIST could not find the resource",',
    '            )',
])

SIZE_OLD = NL.join([
    '            if (remoteInfo.contentLength > 0L && remoteInfo.contentLength != expectedSize) {',
    '                throw WebDavException(',
    '                    "Remote backup size mismatch for $path: expected $expectedSize, " +',
    '                        "found ${remoteInfo.contentLength}",',
    '                    409,',
    '                    "The server acknowledged PUT but stored a different byte count",',
    '                )',
    '            }',
])
SIZE_NEW = NL.join([
    '            // ' + MARK + ': 大小不符是真截断，照旧立刻抛，不进重试',
    '            if (uploaded.contentLength > 0L && uploaded.contentLength != expectedSize) {',
    '                throw WebDavException(',
    '                    "Remote backup size mismatch for $path: expected $expectedSize, " +',
    '                        "found ${uploaded.contentLength}",',
    '                    409,',
    '                    "The server acknowledged PUT but stored a different byte count",',
    '                )',
    '            }',
])

LOG_OLD = '            Log.d(TAG, "verifyUploaded success: $path (${remoteInfo.contentLength} bytes reported)")'
LOG_NEW = NL.join([
    '            // ' + MARK + ': 到这儿说明服务器终于认得这个文件了，大小也对上了',
    '            Log.d(TAG, "verifyUploaded success: $path (${uploaded.contentLength} bytes reported)")',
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

    path = os.path.join(root, CLIENT)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    base = text
    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    text = replace_once(text, CONST_OLD, CONST_NEW, 'verify-constants')
    text = replace_once(text, LOOKUP_OLD, LOOKUP_NEW, 'lookup-retry')
    text = replace_once(text, SIZE_OLD, SIZE_NEW, 'size-check')
    text = replace_once(text, LOG_OLD, LOG_NEW, 'success-log')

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
