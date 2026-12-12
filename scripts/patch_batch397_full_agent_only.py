#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rhBatch397 -- FULL 备份只导出 agent 原生数据库，去掉官方兼容副本。

背景：
  FULL 原来同时生成两份数据库快照：
    1. 根目录 rikka_hub.db（转成 RikkaHub 2.4.14 官方 schema），只为让官方 App 能导入
    2. rikkahub_agent/agent_rikka_hub.db（本分支原生 schema 全量）
  而 BackupArchiveRestorer 恢复时只要发现 agent 快照就直接用它顶替根目录那份，
  再删掉根目录的 wal/shm —— 也就是根目录那份永远不会被读，纯占体积。

本批只改 FULL：
  * FULL 不再生成官方兼容副本，根目录不再有 rikka_hub.db / -wal / -shm
  * OFFICIAL、LITE 走 else 分支，行为和以前一致，不受影响
  * 恢复端无需改动：agent 快照存在时本来就会 move 到 stagedDb

规则：
  * 幂等 marker：rh-batch397
  * 替换后读回校验：FULL 分支必须为 null，createOfficialDatabaseSnapshot 仍保留在 else 分支
"""
import os
import sys

MARK = "rh-batch397"
DIAG_NAME = "ci_diag_batch397_full_agent_only.txt"
DIAG = []

ROOT = os.getcwd()
REL = "app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt"


def log(msg):
    line = "[batch397] " + str(msg)
    print(line)
    DIAG.append(line)


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch397::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write("\n".join(DIAG) + "\n")
    except OSError:
        pass


OLD = """                officialDb = if (full) {
                    // The fork's own snapshot is what matters for a FULL backup; a failed
                    // conversion only drops the official-app compatibility of this archive.
                    runCatching { createOfficialDatabaseSnapshot(dbRoot) }
                        .onFailure {
                            Log.w(TAG, "official-compatible snapshot failed; FULL backup continues", it)
                            officialWarning = it.message
                        }
                        .getOrNull()
                } else {"""

NEW = """                officialDb = if (full) {
                    // rh-batch397: FULL 只写 agent 原生数据库，不再生成官方兼容副本
                    null
                } else {"""


def main():
    path = os.path.join(ROOT, REL)
    if not os.path.isfile(path):
        fail("target missing: " + REL)
    with open(path, encoding="utf-8") as f:
        src = f.read()

    if MARK in src:
        log("already applied: " + REL)
        log("DONE")
        write_diag()
        return

    if OLD not in src:
        fail("anchor not found in " + REL)
    if src.count(OLD) != 1:
        fail("anchor not unique: count=" + str(src.count(OLD)))

    out = src.replace(OLD, NEW, 1)

    if "officialDb = if (full) {\n                    // rh-batch397" not in out:
        fail("read-back: FULL branch not rewritten")
    if "createOfficialDatabaseSnapshot" not in out:
        fail("read-back: official snapshot creation lost entirely")
    if len(out) >= len(src):
        fail("read-back: length did not shrink " + str(len(src)) + " -> " + str(len(out)))

    with open(path, "w", encoding="utf-8") as f:
        f.write(out)

    with open(path, encoding="utf-8") as f:
        back = f.read()
    if MARK not in back:
        fail("read-back lost marker")
    if back.count("createOfficialDatabaseSnapshot") != out.count("createOfficialDatabaseSnapshot"):
        fail("write verification mismatch")

    log("patched " + REL + " (" + str(len(src)) + " -> " + str(len(out)) + " chars)")
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
