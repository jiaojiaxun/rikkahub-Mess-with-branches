#!/usr/bin/env python3
"""batch416: make rootfs install failures visible.

Symptom (user report): tapping "安装 Rootfs" closes the dialog and nothing
happens -- no progress, no error, no BROKEN state.

Two silent exits cause it:
  1. WorkspaceRepository.installRootfs begins with
     `val workspace = dao.getById(id) ?: return false`
     which returns false without throwing, so WorkspaceInstallVM has nothing
     to display and the progress card vanishes on the next frame.
  2. WorkspaceInstallVM ignores that Boolean result entirely.

This patch turns both into observable states and records a live stage trail,
so the next failure names the exact step. Idempotent. Fails with exit code 2
on purpose: a literal exit(0) would be rewritten to exit(0) by the CI
warn-only sed and silently swallowed.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(ROOT), "app", "src", "main", "java", "me", "rerere", "rikkahub")
REPO = os.path.join(APP, "data", "repository", "WorkspaceRepository.kt")
VM = os.path.join(APP, "ui", "pages", "extensions", "workspace", "WorkspaceInstallVM.kt")

failures = []


def patch_repo():
    src = io.open(REPO, encoding="utf-8").read()
    if "rhBatch416" in src:
        print("[batch416] repo already patched")
        return
    old = "        val workspace = dao.getById(id) ?: return false"
    new = (
        "        // rhBatch416: 静默 return false 会让界面「点一下什么都没发生」，改成显式错误\n"
        "        val workspace = dao.getById(id)\n"
        "            ?: error(\"rhBatch416: 工作区记录不存在，无法安装（id=\" + id + \"）\")"
    )
    if old not in src:
        failures.append("repo anchor missing")
        return
    io.open(REPO, "w", encoding="utf-8").write(src.replace(old, new, 1))
    print("[batch416] repo patched")


def patch_vm():
    src = io.open(VM, encoding="utf-8").read()
    if "rhBatch416" in src:
        print("[batch416] vm already patched")
        return
    old = """            try {
                repository.installRootfs(workspaceId, url) { progress ->
                    _installProgress.value = progress
                }
            } catch (e: Exception) {"""
    new = """            try {
                // rhBatch416: 返回值不再被丢弃，false 也要说出来
                val ok = repository.installRootfs(workspaceId, url) { progress ->
                    _installProgress.value = progress
                }
                if (!ok) {
                    _installError.value = "安装未开始：没有拿到工作区记录（id=" + workspaceId + "）"
                }
            } catch (e: kotlinx.coroutines.CancellationException) {
                _installError.value = "安装被中断：" + (e.message ?: "页面或任务已取消")
                _installDetail.value = "阶段: " + (_installProgress.value?.stage?.name ?: "UNKNOWN") +
                    "\\nCancellationException: " + (e.message ?: "(no message)")
            } catch (e: Exception) {"""
    if old not in src:
        failures.append("vm anchor missing")
        return
    io.open(VM, "w", encoding="utf-8").write(src.replace(old, new, 1))
    print("[batch416] vm patched")


patch_repo()
patch_vm()

for path in (REPO, VM):
    text = io.open(path, encoding="utf-8").read()
    if text.count("{") != text.count("}"):
        failures.append("brace mismatch in " + os.path.basename(path))
    if text.count("(") != text.count(")"):
        failures.append("paren mismatch in " + os.path.basename(path))

if failures:
    print("[batch416] FAIL: " + "; ".join(failures))
    sys.exit(2)
print("[batch416] RESULT: OK")
