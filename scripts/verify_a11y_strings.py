#!/usr/bin/env python3
# probe 2027-01-01 a11y-batch recheck
# -*- coding: utf-8 -*-
"""
校验 a11y 补丁是否真的进了 APK：在 classes*.dex 里按 UTF-8 字节搜中文描述。
用法: python3 scripts/verify_a11y_strings.py <apk> [--strict]
"""
import sys, zipfile

BATCH515 = [
    "取消选择",
    "全选",
    "导出所选消息",
    "导出主题",
    "编辑主题",
    "删除主题",
    "从模型列表导入",
    "取消选择这个模型",
    "选择这个模型",
    "拖动排序",
    "展开或收起余额详情",
    "恢复默认余额设置",
]
BATCH516 = [
    "正在后台压缩对话上下文",
]

def dex_blob(apk):
    z = zipfile.ZipFile(apk)
    out = b""
    for n in z.namelist():
        if n.startswith("classes") and n.endswith(".dex"):
            out += z.read(n)
    return out

def main():
    if len(sys.argv) < 2:
        print("usage: verify_a11y_strings.py <apk> [--strict]")
        return 2
    apk = sys.argv[1]
    strict = "--strict" in sys.argv
    blob = dex_blob(apk)
    print("dex bytes: %d" % len(blob))
    miss = 0
    for grp, items in (("515", BATCH515), ("516", BATCH516)):
        for s in items:
            ok = s.encode("utf-8") in blob
            if not ok:
                miss += 1
            print("[%s] %-6s %s" % (grp, "OK" if ok else "MISS", s))
    total = len(BATCH515) + len(BATCH516)
    print("RESULT: %s (%d/%d)" % ("FAIL" if miss else "PASS", total - miss, total))
    if strict and miss:
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
