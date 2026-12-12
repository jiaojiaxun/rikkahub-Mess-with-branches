#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch399: Rootfs 安装失败时在界面显示完整堆栈。"""
import os
import sys

MARK = "rh-batch399"
DIAG_NAME = "ci_diag_batch399_install_log.txt"
DIAG = []
NL = chr(10)

ROOT = os.getcwd()
VM_REL = "app/src/main/java/me/rerere/rikkahub/ui/pages/extensions/workspace/WorkspaceInstallVM.kt"
CARD_REL = "app/src/main/java/me/rerere/rikkahub/ui/pages/extensions/workspace/WorkspaceInstallCard.kt"


def log(msg):
    line = "[batch399] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write(NL.join(DIAG) + NL)
    except OSError:
        pass


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch399::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def apply_one(path, old, new, label):
    src = read(path)
    count = src.count(old)
    if count == 0:
        fail("anchor missing (" + label + "): " + os.path.basename(path))
    if count > 1:
        fail("anchor not unique (" + label + "): count=" + str(count))
    write(path, src.replace(old, new, 1))
    log("patched " + label)


def patch_vm():
    path = os.path.join(ROOT, VM_REL)
    if not os.path.isfile(path):
        fail("target missing: " + VM_REL)
    if MARK in read(path):
        log("vm already applied")
        return

    apply_one(path,
        "    private val _installError = MutableStateFlow<String?>(null)" + NL +
        "    val installError = _installError.asStateFlow()",
        "    private val _installError = MutableStateFlow<String?>(null)" + NL +
        "    val installError = _installError.asStateFlow()" + NL + NL +
        "    // rh-batch399: 完整失败现场，界面可展开查看" + NL +
        "    private val _installDetail = MutableStateFlow<String?>(null)" + NL +
        "    val installDetail = _installDetail.asStateFlow()",
        "vm-detail-state")

    apply_one(path,
        "            _installError.value = null" + NL +
        "            _installProgress.value = RootfsInstallProgress(stage = RootfsInstallStage.DOWNLOADING)",
        "            _installError.value = null" + NL +
        "            _installDetail.value = null" + NL +
        "            _installProgress.value = RootfsInstallProgress(stage = RootfsInstallStage.DOWNLOADING)",
        "vm-reset")

    apply_one(path,
        "            } catch (e: Exception) {" + NL +
        "                _installError.value = e.message ?: \"安装失败\"" + NL +
        "            } finally {",
        "            } catch (e: Exception) {" + NL +
        "                // rh-batch399: 保留完整现场，message 常常是空的" + NL +
        "                val phase = _installProgress.value?.stage?.name ?: \"UNKNOWN\"" + NL +
        "                val header = e.javaClass.name + \": \" + (e.message ?: \"(no message)\")" + NL +
        "                _installError.value = e.message ?: \"安装失败\"" + NL +
        "                _installDetail.value = buildString {" + NL +
        "                    appendLine(\"阶段: \" + phase)" + NL +
        "                    appendLine(\"地址: \" + url)" + NL +
        "                    appendLine(header)" + NL +
        "                    appendLine()" + NL +
        "                    append(e.stackTraceToString())" + NL +
        "                }" + NL +
        "            } finally {",
        "vm-catch")

    apply_one(path,
        "    fun dismissError() {" + NL +
        "        _installError.value = null" + NL +
        "    }",
        "    fun dismissError() {" + NL +
        "        _installError.value = null" + NL +
        "        _installDetail.value = null" + NL +
        "    }",
        "vm-dismiss")

    if MARK not in read(path):
        fail("vm marker missing after patch")


def patch_card():
    path = os.path.join(ROOT, CARD_REL)
    if not os.path.isfile(path):
        fail("target missing: " + CARD_REL)
    if MARK in read(path):
        log("card already applied")
        return

    apply_one(path,
        "import androidx.compose.foundation.layout.Arrangement",
        "import androidx.compose.foundation.layout.Arrangement" + NL +
        "import androidx.compose.foundation.rememberScrollState" + NL +
        "import androidx.compose.foundation.text.selection.SelectionContainer" + NL +
        "import androidx.compose.foundation.verticalScroll",
        "card-imports")

    apply_one(path,
        "    val installError by vm.installError.collectAsStateWithLifecycle()" + NL +
        "    var showDialog by remember { mutableStateOf(false) }",
        "    val installError by vm.installError.collectAsStateWithLifecycle()" + NL +
        "    val installDetail by vm.installDetail.collectAsStateWithLifecycle()" + NL +
        "    var showDialog by remember { mutableStateOf(false) }" + NL +
        "    // rh-batch399: 完整日志弹窗" + NL +
        "    var showDetail by remember { mutableStateOf(false) }",
        "card-state")

    apply_one(path,
        "            installError?.let { err ->" + NL +
        "                Text(" + NL +
        "                    text = err," + NL +
        "                    style = MaterialTheme.typography.bodySmall," + NL +
        "                    color = MaterialTheme.colorScheme.error," + NL +
        "                )" + NL +
        "            }",
        "            installError?.let { err ->" + NL +
        "                Text(" + NL +
        "                    text = err," + NL +
        "                    style = MaterialTheme.typography.bodySmall," + NL +
        "                    color = MaterialTheme.colorScheme.error," + NL +
        "                )" + NL +
        "            }" + NL +
        "            if (installDetail != null) {" + NL +
        "                TextButton(onClick = { showDetail = true }) {" + NL +
        "                    Text(\"查看完整日志\")" + NL +
        "                }" + NL +
        "            }",
        "card-log-button")

    apply_one(path,
        "            dismissButton = {" + NL +
        "                TextButton(onClick = { showDialog = false }) {" + NL +
        "                    Text(\"取消\")" + NL +
        "                }" + NL +
        "            }," + NL +
        "        )" + NL +
        "    }" + NL +
        "}",
        "            dismissButton = {" + NL +
        "                TextButton(onClick = { showDialog = false }) {" + NL +
        "                    Text(\"取消\")" + NL +
        "                }" + NL +
        "            }," + NL +
        "        )" + NL +
        "    }" + NL + NL +
        "    // rh-batch399: 完整安装日志，可长按选中复制" + NL +
        "    if (showDetail) {" + NL +
        "        AlertDialog(" + NL +
        "            onDismissRequest = { showDetail = false }," + NL +
        "            title = { Text(\"安装日志\") }," + NL +
        "            text = {" + NL +
        "                SelectionContainer {" + NL +
        "                    Text(" + NL +
        "                        text = installDetail.orEmpty()," + NL +
        "                        style = MaterialTheme.typography.bodySmall," + NL +
        "                        modifier = Modifier.verticalScroll(rememberScrollState())," + NL +
        "                    )" + NL +
        "                }" + NL +
        "            }," + NL +
        "            confirmButton = {" + NL +
        "                TextButton(onClick = { showDetail = false }) {" + NL +
        "                    Text(\"关闭\")" + NL +
        "                }" + NL +
        "            }," + NL +
        "        )" + NL +
        "    }" + NL +
        "}",
        "card-log-dialog")

    if MARK not in read(path):
        fail("card marker missing after patch")


def main():
    patch_vm()
    patch_card()
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
