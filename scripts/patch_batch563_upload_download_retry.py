#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh563 上传/下载遇到网络抖动自动重试（不带续传，续传是下一批）。

问题：Wi-Fi 抖一下、云盘 503 一下，整个备份上传就失败回滚，用户得从头再点；
下载同理。这一批只做一件事：给两条大流量路径加"有判断的重试"。

设计取舍（写进检查器，别改坏）：
  - 最多 3 次尝试，退避 800 / 1600 / 4000ms（封顶 4s），不无限重试；
  - 只重试"再试一次真有可能好"的：超时/连接中断（IOException）、
    408 / 425 / 429 / 500 / 502 / 503 / 504；
  - 绝不重试 401 / 403（密码错）、404（路径错）、507（配额满）、501 等 —— 多等只会更烦；
  - 只包 put(file) 与 downloadToFile 两条大流量路径，元数据小请求保持原样。

用法：python3 patch_batch563_upload_download_retry.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh563'

CLIENT = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavClient.kt'

# ---- 常量 -----------------------------------------------------------------
CONST_ANCHOR = 'private const val TAG = "WebDavClient"'
CONST_BLOCK = NL.join([
    '',
    '// ' + MARK + ': 网络抖一下不该整包重来。3 次尝试，800/1600/4000ms 退避。',
    'private const val RETRY_MAX_ATTEMPTS = 3',
    'private const val RETRY_BASE_DELAY_MS = 800L',
    'private const val RETRY_MAX_DELAY_MS = 4000L',
    '// ' + MARK + ': 只有这些状态码值得再试；401/403/404/507 不在列，重试只是让人多等。',
    'private val TRANSIENT_STATUS = setOf(408, 425, 429, 500, 502, 503, 504)',
])

# ---- import ---------------------------------------------------------------
IMPORT_ANCHOR = 'import kotlinx.coroutines.Dispatchers'
IMPORT_NEW = IMPORT_ANCHOR + NL + 'import kotlinx.coroutines.delay // ' + MARK

# ---- 重试帮手 -------------------------------------------------------------
PUT_HEAD_ANCHOR = NL.join([
    '    suspend fun put(',
    '        path: String,',
    '        data: ByteArray,',
])
HELPER_BLOCK = NL.join([
    '    /**',
    '     * ' + MARK + ': 只对"再试一次真有可能好"的失败重试；鉴权/路径/配额类错误立即返回。',
    '     * 每次都从头再来（续传是另一批的事），进度回调会从 0 重新报，UI 不会卡死。',
    '     */',
    '    suspend fun <T> retryOnTransient(what: String, block: suspend () -> Result<T>): Result<T> {',
    '        var attempt = 0',
    '        while (true) {',
    '            val outcome = block()',
    '            val error = outcome.exceptionOrNull()',
    '            if (outcome.isSuccess || attempt >= RETRY_MAX_ATTEMPTS - 1 || !isTransient(error)) return outcome',
    '            val waitMs = (RETRY_BASE_DELAY_MS shl attempt).coerceAtMost(RETRY_MAX_DELAY_MS)',
    '            Log.w(TAG, "retry $what in ${waitMs}ms（第 ${attempt + 1} 次失败，共 $RETRY_MAX_ATTEMPTS 次）: ${error?.message}")',
    '            delay(waitMs)',
    '            attempt += 1',
    '        }',
    '    }',
    '',
    '    private fun isTransient(error: Throwable?): Boolean = when (error) {',
    '        null -> false',
    '        is WebDavException -> error.statusCode in TRANSIENT_STATUS',
    '        is java.io.IOException -> true',
    '        else -> false',
    '    }',
    '',
    '',
]) + PUT_HEAD_ANCHOR

# ---- 上传包起来 -----------------------------------------------------------
PUT_FILE_OPEN_ANCHOR = NL.join([
    '        file: File,',
    '        contentType: String = "application/octet-stream",',
    '        onProgress: (completed: Long, total: Long) -> Unit = { _, _ -> },',
    '    ): Result<Unit> = withContext(Dispatchers.IO) {',
])
PUT_FILE_OPEN = PUT_FILE_OPEN_ANCHOR + NL + '        retryOnTransient("上传 $path") { // ' + MARK

PUT_FILE_TAIL_ANCHOR = NL.join([
    '            Log.d(TAG, "put(file) success: $path (${file.length()} bytes)")',
    '            Unit',
    '        }',
    '    }',
])
PUT_FILE_TAIL = NL.join([
    '            Log.d(TAG, "put(file) success: $path (${file.length()} bytes)")',
    '            Unit',
    '        }',
    '        } // ' + MARK + '_end',
    '    }',
])

# ---- 下载包起来 -----------------------------------------------------------
DOWN_OPEN_ANCHOR = NL.join([
    '        targetFile: File,',
    '        onProgress: (completed: Long, total: Long) -> Unit = { _, _ -> },',
    '    ): Result<Unit> = withContext(Dispatchers.IO) {',
])
DOWN_OPEN = DOWN_OPEN_ANCHOR + NL + '        retryOnTransient("下载 $path") { // ' + MARK

DOWN_TAIL_ANCHOR = NL.join([
    '                Log.d(TAG, "downloadToFile success: downloaded ${targetFile.length()} bytes")',
    '            }',
    '            Unit',
    '        }',
    '    }',
])
DOWN_TAIL = NL.join([
    '                Log.d(TAG, "downloadToFile success: downloaded ${targetFile.length()} bytes")',
    '            }',
    '            Unit',
    '        }',
    '        } // ' + MARK + '_end',
    '    }',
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

    text = replace_once(text, CONST_ANCHOR, CONST_ANCHOR + CONST_BLOCK, 'const')
    text = replace_once(text, IMPORT_ANCHOR, IMPORT_NEW, 'import-delay')
    text = replace_once(text, PUT_HEAD_ANCHOR, HELPER_BLOCK, 'helper')
    text = replace_once(text, PUT_FILE_OPEN_ANCHOR, PUT_FILE_OPEN, 'put-open')
    text = replace_once(text, PUT_FILE_TAIL_ANCHOR, PUT_FILE_TAIL, 'put-tail')
    text = replace_once(text, DOWN_OPEN_ANCHOR, DOWN_OPEN, 'down-open')
    text = replace_once(text, DOWN_TAIL_ANCHOR, DOWN_TAIL, 'down-tail')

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
