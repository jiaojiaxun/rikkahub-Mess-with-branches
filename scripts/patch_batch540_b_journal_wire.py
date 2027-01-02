# -*- coding: utf-8 -*-
# rh540-b（4/6）：把上面那段接进老代码——手动总闸 + Snapshot 多四个字段。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
JOURNAL = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt")

GATE = """        if (MANUAL_ONLY) {
            // rh540: 手动模式——自动上传一律不做，只到点把云端比自己新的操作拉回来
            Log.i(TAG540, "rhSync540-manual due loop")
            runCatching { autoPull(context, settingsStore, httpClient) }
                .onFailure { Log.w(TAG540, "loop pull: " + it.message) }
            return null
        }"""

SNAP = """        // rh540: 云端那一侧——拉到哪、上次拉到哪个包、累计并进来多少条、以及那份只读记录
        val remotePulledAt: Long,
        val remotePulledName: String,
        val remotePulledOps: Long,
        val remoteEntries: List<Entry>,"""

CTOR = """            remotePulledAt = runCatching { prefs(context.applicationContext).getLong(K_REMOTE_AT, 0L) }
                .getOrDefault(0L),
            remotePulledName = runCatching {
                prefs(context.applicationContext).getString(K_REMOTE_NAME, "").orEmpty()
            }.getOrDefault(""),
            remotePulledOps = runCatching { prefs(context.applicationContext).getLong(K_REMOTE_OPS, 0L) }
                .getOrDefault(0L),
            remoteEntries = runCatching { remoteEntries(context, 4) }.getOrDefault(emptyList()),"""


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def index_of(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    return -1


def block(text):
    return text.split(NL)


def main():
    text = read(JOURNAL)
    if "if (MANUAL_ONLY) {" in text:
        print("rh540-b: 已打过，跳过")
        return 0
    lines = text.split(NL)

    gate_at = index_of(lines, "        // rh495: 用户手动暂停了这一段时间，到点之前一次自动同步都不做")
    if gate_at < 0:
        print("rh540-b: 找不到 syncIfDue 闸门锚点")
        return 1
    lines = lines[:gate_at] + block(GATE) + lines[gate_at:]

    snap_at = index_of(lines, "        val convSyncedCount: Long,")
    if snap_at < 0:
        print("rh540-b: 找不到 Snapshot 字段锚点")
        return 1
    lines = lines[: snap_at + 1] + block(SNAP) + lines[snap_at + 1 :]

    ctor_at = index_of(lines, "            convSyncedCount = convSyncedCount,")
    if ctor_at < 0:
        print("rh540-b: 找不到 Snapshot 构造锚点")
        return 1
    lines = lines[: ctor_at + 1] + block(CTOR) + lines[ctor_at + 1 :]
    write(JOURNAL, NL.join(lines))
    print("rh540-b: 闸门与 Snapshot 已接好")
    return 0

if __name__ == "__main__":
    sys.exit(main())
