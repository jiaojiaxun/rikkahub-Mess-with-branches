#!/usr/bin/env python3
# rh500: 同步助手不再只传"做了什么"，同一次同步里再传一份完整备份（含对话内容）。
#  用户口径：传到 WebDAV 就是要包含对话，方便换设备/换手机能直接恢复。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
C = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"
W = "app/src/main/assets/whats_new.md"


def patch(path, pairs):
    full = os.path.join(ROOT, path)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rh500" in text:
        print("SKIP " + path)
        return
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            print("ABORT " + path + " :: anchor count=" + str(n) + " :: " + old.strip().splitlines()[0][:60])
            sys.exit(1)
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + path)


# 1) 常量
P1 = ('''    private const val K_PAUSED = "paused_until"''',
      '''    private const val K_PAUSED = "paused_until"
    // rh500: 最近一次完整备份（含对话/设置/文件）在远端的名字与大小
    private const val K_FULL_NAME = "last_full_name"
    private const val K_FULL_SIZE = "last_full_size"''')

# 2) Snapshot 字段
P2 = ('''        // rh495: 暂停截止时刻，0 = 未暂停
        val pausedUntil: Long,
    )''',
      '''        // rh495: 暂停截止时刻，0 = 未暂停
        val pausedUntil: Long,
        // rh500: 完整备份（含对话）最近的远端文件名与字节数
        val lastFullName: String,
        val lastFullBytes: Long,
    )''')

# 3) snapshot 读取
P3 = ('''            pausedUntil = pausedUntil(),
        )''',
      '''            pausedUntil = pausedUntil(),
            lastFullName = runCatching { prefs(context.applicationContext).getString(K_FULL_NAME, "").orEmpty() }
                .getOrDefault(""),
            lastFullBytes = runCatching { prefs(context.applicationContext).getLong(K_FULL_SIZE, 0L) }
                .getOrDefault(0L),
        )''')

# 4) 同步里加"完整包"
P4 = ('''                    contentType = "application/json",
                ).getOrThrow()''',
      '''                    contentType = "application/json",
                ).getOrThrow()
                // rh500: 只传"做了什么"不够——同一次同步里再传一份完整备份：
                // 数据库（所有对话与消息）、设置、附件都在里面，换设备能直接恢复。
                val full = runCatching { uploadFullBundle(config, client, cutoff) }
                full.exceptionOrNull()?.let { Log.w(TAG, "full bundle failed: " + it.message) }
                val fullName = full.getOrNull()?.first ?: ""
                val fullBytes = full.getOrNull()?.second ?: 0L''')

# 5) 落盘
P5 = ('''                    prefs(context.applicationContext).edit().putString(K_NAME, name).apply()''',
      '''                    prefs(context.applicationContext).edit()
                        .putString(K_NAME, name)
                        .putString(K_FULL_NAME, fullName)
                        .putLong(K_FULL_SIZE, fullBytes)
                        .apply()''')

# 6) 完整包上传函数
P6 = ('''    fun timestampText(ts: Long): String =''',
      '''    /**
     * rh500: 打一份完整备份（FULL 格式：数据库 + 设置 + 文件）放到 ops/ 下。
     * 和手动备份用的是同一个 WebDavSync.prepareBackupFile，所以包是能恢复的那种，
     * 不是自己编的自定义格式。文件传完就删，不在缓存里堆。
     */
    private suspend fun uploadFullBundle(
        config: me.rerere.rikkahub.data.datastore.WebDavConfig,
        client: WebDavClient,
        cutoff: Long,
    ): Pair<String, Long> {
        val sync = runCatching {
            org.koin.core.context.GlobalContext.get()
                .get<me.rerere.rikkahub.data.sync.webdav.WebDavSync>()
        }.getOrElse { error("完整备份组件不可用：${it.message}") }
        val file = sync.prepareBackupFile(config)
        try {
            if (!file.exists() || file.length() <= 0L) error("完整备份打包为空")
            val path = "ops/full-" + nameFmt.format(Instant.ofEpochMilli(cutoff)) + ".zip"
            client.put(path = path, file = file, contentType = "application/zip").getOrThrow()
            return path.substringAfterLast('/') to file.length()
        } finally {
            runCatching { file.delete() }
        }
    }

    fun timestampText(ts: Long): String =''')

patch(J, [P1, P2, P3, P4, P5, P6])

# 7) 面板：读字段
C1 = ('''    val lastName = s?.lastName ?: ""''',
      '''    val lastName = s?.lastName ?: ""
    // rh500: 完整备份（含对话）的远端文件与体积
    val lastFullName = s?.lastFullName ?: ""
    val lastFullBytes = s?.lastFullBytes ?: 0L''')

C2 = ('''import me.rerere.rikkahub.data.ops.OpsJournal''',
      '''import me.rerere.rikkahub.data.ops.OpsJournal
import me.rerere.rikkahub.utils.fileSizeToString // rh500''')

C3 = ('''            if (entries.isEmpty()) {
                Text(
                    text = "还没有记录到操作",''',
      '''            Text(
                // rh500: 记录之外还有一份完整备份（含对话），这里把它的名字和大小摊开
                text = if (lastFullName.isEmpty()) {
                    "完整备份（含对话内容）：还没有传过"
                } else {
                    "完整备份（含对话内容）：$lastFullName　" + lastFullBytes.fileSizeToString()
                },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (entries.isEmpty()) {
                Text(
                    text = "还没有记录到操作",''')

patch(C, [C1, C2, C3])

# 8) 更新说明
ASSET_OLD = "- 每半小时自动打包一次，把这段时间还没上传的记录打成几 KB 的小文件，传到 WebDAV 的 ops 目录。只含时间、类型、一句话描述，不含密钥、不含完整路径、不含对话内容。"
ASSET_NEW = ("- 每半小时自动同步一次：先传这一段还没上传的记录（几 KB，只有时间、类型、一句话描述，不含密钥、不含完整路径），"
             "紧接着把一份完整备份一起传到 WebDAV 的 ops 目录——那份里有全部对话、设置和附件，换手机能直接拿它恢复。")
ASSET_OLD2 = "- 备份包仍然只带最基本的东西，体积小；操作记录单独走那个几 KB 的小包。"
ASSET_NEW2 = ("- 手动导出的备份包仍然只带最基本的东西，体积小；操作记录单独走那个几 KB 的小包；"
              "而自动同步会额外把一份完整备份（含对话）放进 ops 目录。")
ASSET_OLD3 = "3. 开着终端去删这个工作区，现在应该能删掉，不会报目录被占用。"
ASSET_NEW3 = ("3. 开着终端去删这个工作区，现在应该能删掉，不会报目录被占用。\n"
              "4. 去 WebDAV 的 ops 目录，除了 ops- 开头的小 JSON，还应该多一个 full- 开头的 zip，里面就是完整备份。")

afull = os.path.join(ROOT, W)
with io.open(afull, encoding="utf-8") as f:
    a = f.read()
if "有全部对话、设置和附件" in a:
    print("SKIP " + W)
else:
    for old, new in ((ASSET_OLD, ASSET_NEW), (ASSET_OLD2, ASSET_NEW2), (ASSET_OLD3, ASSET_NEW3)):
        if a.count(old) != 1:
            print("ABORT " + W + " :: anchor count=" + str(a.count(old)))
            sys.exit(1)
        a = a.replace(old, new, 1)
    with io.open(afull, "w", encoding="utf-8", newline="\n") as f:
        f.write(a)
    print("PATCHED " + W)

print("RESULT:OK rh500")
