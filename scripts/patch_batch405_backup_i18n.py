#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch405: wire backup LITE row back to string resources."""
import os
import sys

MARK = "rh-batch405"
DIAG_NAME = "ci_diag_batch405_backup_i18n.txt"
DIAG = []
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()
KT = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/tabs/ImportExportTab.kt"
EN = "app/src/main/res/values/strings.xml"
ZH = "app/src/main/res/values-zh/strings.xml"
TW = "app/src/main/res/values-zh-rTW/strings.xml"

PROGRESS_EN = '<string name="backup_page_exporting_progress">Exporting: %1$s</string>'
PROGRESS_ZH = '<string name="backup_page_exporting_progress">正在导出：%1$s</string>'
PROGRESS_TW = '<string name="backup_page_exporting_progress">正在匯出：%1$s</string>'


def log(msg):
    line = "[batch405] " + str(msg)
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
    print("::error title=batch405::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def read(path):
    if not os.path.isfile(path):
        fail("missing: " + path)
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    src = read(KT)
    if MARK in src:
        log("already applied")
        write_diag()
        return

    old_title = 'Text(' + Q + '轻量备份（不含附件）' + Q + ')'
    new_title = 'Text(stringResource(R.string.backup_page_local_backup_export_pure))'
    if src.count(old_title) != 1:
        fail("title anchor count=" + str(src.count(old_title)))
    src = src.replace(old_title, new_title, 1)

    old_desc = Q + '只备份对话数据和设置，不含 uploads/ 附件，体积小' + Q
    new_desc = 'stringResource(R.string.backup_page_local_backup_export_pure_desc)'
    if src.count(old_desc) != 1:
        fail("desc anchor count=" + str(src.count(old_desc)))
    src = src.replace(old_desc, new_desc, 1)

    old_prog = Q + '正在导出：${progress?.detail.orEmpty()}' + Q
    new_prog = 'stringResource(R.string.backup_page_exporting_progress, progress?.detail.orEmpty())'
    n = src.count(old_prog)
    if n != 3:
        fail("progress anchor count=" + str(n))
    src = src.replace(old_prog, new_prog)

    if 'import androidx.compose.ui.res.stringResource' not in src:
        fail("stringResource import missing")

    write(KT, src)

    for path, entry in ((EN, PROGRESS_EN), (ZH, PROGRESS_ZH), (TW, PROGRESS_TW)):
        text = read(path)
        if 'name="backup_page_exporting_progress"' in text:
            log("progress key already in " + path)
            continue
        if "</resources>" not in text:
            fail("no resources close in " + path)
        text = text.replace("</resources>", "    " + entry + NL + "</resources>", 1)
        write(path, text)

    zh = read(ZH)
    zh = zh.replace("</resources>", "  <!-- " + MARK + " -->" + NL + "</resources>", 1)
    write(ZH, zh)

    problems = 0
    after = read(KT)
    if '轻量备份（不含附件）' in after:
        log("CHECK FAIL hardcoded lite title remains")
        problems += 1
    if '只备份对话数据和设置' in after:
        log("CHECK FAIL hardcoded lite desc remains")
        problems += 1
    if '正在导出：' in after:
        log("CHECK FAIL hardcoded progress remains")
        problems += 1
    if after.count('backup_page_exporting_progress') != 3:
        log("CHECK FAIL progress usage count != 3")
        problems += 1
    for path in (EN, ZH, TW):
        t = read(path)
        if t.count('name="backup_page_exporting_progress"') != 1:
            log("CHECK FAIL key count in " + path)
            problems += 1
    if problems:
        fail("verify failed, problems=" + str(problems))
    log("CHECK OK all")
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
