#!/usr/bin/env python3
# rhOps489: 冒烟审计发现两处"假覆盖"——
# 1) StorageVolumeGrantStore.remove() 在应用里没有任何调用点，整段被 R8 剥掉，
#    留痕是死代码；真正的撤销发生在 reconcile()（用户在系统设置里撤销授权后）。
#    这里把 remove() 的注入撤回，改挂 reconcile()。
# 2) PluginRepository.setPluginEnabled() 的调用链终点 PluginManagePage 没有导航入口，
#    整条链都被剥掉；记录保留（有入口后自动生效），但标记门禁不再要求它。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRANT = "app/src/main/java/me/rerere/rikkahub/data/storage/StorageVolumeGrantStore.kt"
VAM = "scripts/verify_apk_markers.py"

# ---------- 1) 撤回 remove() 上的死注入 ----------
G_REVERT_OLD = """    suspend fun remove(contentUri: String) {
        // rhOps488: 撤销目录授权留痕（只记末段，不落完整路径）
        runCatching {
            OpsJournal.record(
                context,
                "permission",
                "撤销存储目录授权：" + OpsJournal.brief(contentUri.substringAfterLast('/'), 20)
            )
        }
        store.edit { p ->
"""
G_REVERT_NEW = """    suspend fun remove(contentUri: String) {
        store.edit { p ->
"""

# ---------- 2) 挂到真正的撤销点 reconcile() ----------
G_RECON_OLD = """        if (survivors.size != current.size) {
            store.edit { p -> p[K_GRANTS] = serialize(survivors) }
        }
        return survivors
"""
G_RECON_NEW = """        if (survivors.size != current.size) {
            store.edit { p -> p[K_GRANTS] = serialize(survivors) }
            // rhOps489: 用户在系统设置里撤销后，这里是"撤销"真正发生的地方
            val dropped = current.filterNot { it.contentUri in held }
            runCatching {
                val names = dropped.take(2).joinToString("、") { it.displayName.ifBlank { it.authority } }
                OpsJournal.record(
                    context,
                    "permission",
                    "系统撤销存储目录授权：" + dropped.size + " 个（" + OpsJournal.brief(names, 24) + "）"
                )
            }
        }
        return survivors
"""

# ---------- 3) 标记：去掉被 R8 剥掉的插件文案，补真撤销点 ----------
VAM_OLD = """    ('ops plugin enable', '启用插件：'),
    ('ops chat skin', '开启聊天皮肤'),
    ('ops storage grant', '授权存储目录：'),
]
"""
VAM_NEW = """    ('ops chat skin', '开启聊天皮肤'),
    ('ops storage grant', '授权存储目录：'),
    # 插件管理页当前无导航入口（整条链被 R8 剥掉），记录保留但不作门禁
    ('ops storage revoke', '系统撤销存储目录授权：'),
]
"""

TARGETS = [
    (GRANT, "rhOps489: 用户在系统设置", [(G_REVERT_OLD, G_REVERT_NEW), (G_RECON_OLD, G_RECON_NEW)]),
    (VAM, "ops storage revoke", [(VAM_OLD, VAM_NEW)]),
]


def apply(rel, mark, pairs):
    full = os.path.join(ROOT, rel)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if mark in text:
        print("SKIP " + rel)
        return
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT count=" + str(text.count(old)) + " in " + rel + " :: " + repr(old[:60]))
            sys.exit(1)
    for old, new in pairs:
        text = text.replace(old, new, 1)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + rel)


for rel, mark, pairs in TARGETS:
    apply(rel, mark, pairs)

print("RESULT:OK rhOps489")
