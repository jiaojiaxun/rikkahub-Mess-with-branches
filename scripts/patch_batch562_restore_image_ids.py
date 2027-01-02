#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh562 生成图片的 id 索引跟着备份往返。

问题：回复里的 `!img[<id>]` 靠 filesDir/rh_image_ids.json 才能变成图；这文件
不在备份里，换机恢复后图在包里、索引没了，于是整段回复全是破图。

这一批只做一件事：索引进 FULL 包，恢复时**合并**进本地（不覆盖），并让
RhImageIdRegistry 重新读盘。四条腿缺一条就等于没修：
  1. 导出：把 rh_image_ids.json 原样写进 rikkahub_agent/ 下
  2. 归一：这个条目要能被认出来（否则按「未知条目跳过」丢掉）
  3. 落地：合并去重 + 剔掉指向已不存在文件的条目
  4. 内存：RhImageIdRegistry.reload()，否则界面还在用旧 map

用法：python3 patch_batch562_restore_image_ids.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh562'

SYNC = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt'
REST = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt'
REG = 'app/src/main/java/me/rerere/rikkahub/utils/RhImageIdRegistry.kt'

ENTRY = 'rikkahub_agent/rh_image_ids.json'


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def replace_once(text, old, new, where, expect=1):
    n = text.count(old)
    if n != expect:
        fail(where + ': anchor count=' + str(n) + ' (expected ' + str(expect) + ')')
    return text.replace(old, new)


# ---- 导出侧 ---------------------------------------------------------------
E1_ANCHOR = '            val dbEntries = buildList {'
E1_BLOCK = NL.join([
    '            // ' + MARK + ': 生成图片的 id 索引以前没进包，换机后回复里的 !img[<id>] 全是破图。',
    '            //   原样字节进包，恢复端合并（见 mergeImageIdRegistry）。',
    '            val agentImageIds = if (full) {',
    '                File(context.filesDir, "rh_image_ids.json").takeIf { it.isFile }?.readBytes()',
    '            } else null',
    '',
])

E2_ANCHOR = '            val totalBytes = (officialSettings.size + (agentSettings?.size ?: 0) + (agentServicePrefs?.size ?: 0)).toLong() +'
E2_NEW = '            val totalBytes = (officialSettings.size + (agentSettings?.size ?: 0) + (agentServicePrefs?.size ?: 0) + (agentImageIds?.size ?: 0)).toLong() +'

E3_ANCHOR = '                report("写入设置", "已写入设置")'
E3_BLOCK = NL.join([
    '',
    '                agentImageIds?.let { // ' + MARK,
    '                    addBytesToZip(zip, AGENT_FULL_PREFIX + "rh_image_ids.json", it)',
    '                    completedBytes += it.size',
    '                }',
])

# ---- 恢复侧：两处条目白名单都要认这个名 -----------------------------------
R1_ANCHOR = '                        safeName.startsWith("plugin_data/") -> resolveStagedFile(staging, safeName) // rh536'
R1_BLOCK = R1_ANCHOR + NL + '                        safeName == "rh_image_ids.json" -> resolveStagedFile(staging, safeName) // ' + MARK

R2_ANCHOR = '            "rikka_hub-shm", "rikka_hub.sqlite-shm", "database.db-shm" -> return "rikka_hub-shm"'
R2_BLOCK = R2_ANCHOR + NL + NL.join([
    '            // ' + MARK + ': 生成图片 id 索引是单个小文件，单独归一出来，落地时合并而不是覆盖',
    '            "rh_image_ids.json" -> return "rh_image_ids.json"',
])

R3_ANCHOR = '        onProgress(BackupProgress("恢复文件", totalBytes, totalBytes, "文件恢复完成"))'
R3_BLOCK = NL.join([
    '        val stagedImageIds = File(staging, "rh_image_ids.json") // ' + MARK,
    '        if (stagedImageIds.isFile) mergeImageIdRegistry(stagedImageIds)',
    '',
]) + R3_ANCHOR

R4_ANCHOR = '    private fun replaceDatabaseAtomically('
R4_BLOCK = NL.join([
    '    /**',
    '     * ' + MARK + ': 备份里的生成图片 id 索引合并进本地，不整体覆盖。',
    '     * 同一 id 以备份为准；两边都先剔掉指向已不存在文件的条目，免得恢复后命中空路径。',
    '     */',
    '    private fun mergeImageIdRegistry(staged: File) {',
    '        val target = File(context.filesDir, "rh_image_ids.json")',
    '        val incoming = runCatching { json.parseToJsonElement(staged.readText()) as? JsonObject }.getOrNull()',
    '            ?: return',
    '        val current = if (target.isFile) {',
    '            runCatching { json.parseToJsonElement(target.readText()) as? JsonObject }.getOrNull()',
    '        } else null',
    '        val merged = LinkedHashMap<String, JsonElement>()',
    '        current?.forEach { (key, value) ->',
    '            val path = (value as? JsonPrimitive)?.contentOrNull',
    '            if (!path.isNullOrBlank() && File(path).isFile) merged[key] = value',
    '        }',
    '        var added = 0',
    '        incoming.forEach { (key, value) ->',
    '            val path = (value as? JsonPrimitive)?.contentOrNull',
    '            if (!path.isNullOrBlank() && File(path).isFile) {',
    '                merged[key] = value',
    '                added += 1',
    '            }',
    '        }',
    '        if (added == 0) return',
    '        runCatching {',
    '            target.writeText(JsonObject(merged).toString())',
    '            RhImageIdRegistry.reload(context)',
    '        }.onFailure { Log.w(TAG, "mergeImageIdRegistry failed", it) }',
    '    }',
    '',
    '',
]) + R4_ANCHOR

R5_ANCHOR = 'import me.rerere.rikkahub.utils.JsonInstant'
R5_NEW = R5_ANCHOR + NL + 'import me.rerere.rikkahub.utils.RhImageIdRegistry // ' + MARK

# ---- 索引单例：加 reload，把读盘逻辑抽出来 ---------------------------------
REG_OLD = NL.join([
    '    @Synchronized',
    '    fun init(context: Context) {',
    '        if (appContext != null) return',
    '        val app = context.applicationContext',
    '        appContext = app',
    '        val file = File(app.filesDir, FILE_NAME)',
    '        if (!file.isFile) return',
    '        runCatching {',
    '            val obj = json.parseToJsonElement(file.readText()) as? JsonObject ?: return',
    '            obj.forEach { (key, value) ->',
    '                val path = value.jsonPrimitive.contentOrNull',
    '                if (!path.isNullOrBlank()) ids[key] = path',
    '            }',
    '        }',
    '    }',
])

REG_NEW = NL.join([
    '    @Synchronized',
    '    fun init(context: Context) {',
    '        if (appContext != null) return',
    '        appContext = context.applicationContext',
    '        loadFromDisk() // ' + MARK,
    '    }',
    '',
    '    // ' + MARK + ': 恢复备份后索引文件被合并过，必须重新读盘（appContext 不动）',
    '    @Synchronized',
    '    fun reload(context: Context) {',
    '        appContext = context.applicationContext',
    '        loadFromDisk()',
    '    }',
    '',
    '    @Synchronized',
    '    private fun loadFromDisk() {',
    '        val app = appContext ?: return',
    '        val file = File(app.filesDir, FILE_NAME)',
    '        ids.clear() // ' + MARK,
    '        if (!file.isFile) return',
    '        runCatching {',
    '            val obj = json.parseToJsonElement(file.readText()) as? JsonObject ?: return',
    '            obj.forEach { (key, value) ->',
    '                val path = value.jsonPrimitive.contentOrNull',
    '                if (!path.isNullOrBlank()) ids[key] = path',
    '            }',
    '        }',
    '    }',
])


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    paths = {k: os.path.join(root, v) for k, v in (('sync', SYNC), ('rest', REST), ('reg', REG))}
    for p in paths.values():
        if not os.path.isfile(p):
            fail('missing file: ' + p)

    sync = load(paths['sync'])
    rest = load(paths['rest'])
    reg = load(paths['reg'])

    if MARK in sync and MARK in rest and MARK in reg:
        print('SKIP ' + MARK + ' (already applied)')
        return

    # 1. 导出：读索引字节
    sync = replace_once(sync, E1_ANCHOR, E1_BLOCK + E1_ANCHOR, 'sync:read-image-ids')
    # 2. 导出：算进总字节（进度条不出负数）
    sync = replace_once(sync, E2_ANCHOR, E2_NEW, 'sync:total-bytes')
    # 3. 导出：写进 ZIP
    sync = replace_once(sync, E3_ANCHOR, E3_ANCHOR + E3_BLOCK, 'sync:write-entry')

    # 4. 恢复：两处白名单都认这个条目名
    rest = replace_once(rest, R1_ANCHOR, R1_BLOCK, 'rest:entry-whitelist', expect=2)
    # 5. 恢复：归一
    rest = replace_once(rest, R2_ANCHOR, R2_BLOCK, 'rest:normalize')
    # 6. 恢复：合并调用
    rest = replace_once(rest, R3_ANCHOR, R3_BLOCK, 'rest:merge-call')
    # 7. 恢复：合并实现
    rest = replace_once(rest, R4_ANCHOR, R4_BLOCK, 'rest:merge-fn')
    # 8. 恢复：导入单例
    rest = replace_once(rest, R5_ANCHOR, R5_NEW, 'rest:import')

    # 9. 单例：reload + 抽读盘
    reg = replace_once(reg, REG_OLD, REG_NEW, 'reg:reload')

    # ---- 结构粗筛 ----------------------------------------------------------
    for key, path in paths.items():
        base = load(path)
        new = {'sync': sync, 'rest': rest, 'reg': reg}[key]
        for open_ch, close_ch in (('(', ')'), ('{', '}')):
            d0 = base.count(open_ch) - base.count(close_ch)
            d1 = new.count(open_ch) - new.count(close_ch)
            if d0 != d1:
                fail('bracket drift ' + key + ' ' + open_ch + close_ch + ' base=' + str(d0) + ' new=' + str(d1))
        if new.count(BS) != base.count(BS):
            fail('backslash delta in ' + key)

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(paths['sync'], sync)
    save(paths['rest'], rest)
    save(paths['reg'], reg)
    print('APPLIED ' + MARK + ' -> WebDavSync.kt + BackupArchiveRestorer.kt + RhImageIdRegistry.kt')


if __name__ == '__main__':
    main()
