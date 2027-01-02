#!/usr/bin/env python3
# rh537: 修正 536 的版本号选择。
#   536 把 agent_service_prefs.json 的 version 从 1 提到 2，本意是标记格式变化；
#   但 531-535 的旧构建读到 version=2 会整段跳过（老代码是 version > VERSION 就 return 0），
#   于是降级 + 导入时连工具授权、定时任务、浏览器开关、存储授权、聊天皮肤选择都恢复不了。
#   prefs 段是纯增量的：老构建不认识 "prefs" 键，只会忽略它，stores 照常读。
#   所以版本号必须留 1。这个补丁只改那一行常量，别的什么都不动。
import io
import os
import sys

PREFS = "app/src/main/java/me/rerere/rikkahub/data/sync/ServicePrefsBackup.kt"

OLD = "    private const val VERSION = 2 // rh536: 第二段 prefs 上线，老 v1 包照样能读"
NEW = "    private const val VERSION = 1 // rh537: 版本号留 1 —— prefs 是纯增量段，老构建要能继续读 stores"


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main():
    if not os.path.isfile(PREFS):
        print("rh537: ServicePrefsBackup missing")
        sys.exit(2)
    text = read(PREFS)
    if NEW in text:
        print("rh537: already version 1")
        return
    if text.count(OLD) != 1:
        print("rh537: version anchor missing, left untouched (536 没落地时这里什么都不做)")
        return
    write(PREFS, text.replace(OLD, NEW, 1))
    print("rh537: prefs entry version back to 1 (downgrade keeps reading stores)")


if __name__ == "__main__":
    main()
