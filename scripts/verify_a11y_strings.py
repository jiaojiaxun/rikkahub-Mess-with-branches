#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''verify_a11y_strings.py — 校验 a11y 补丁是否真的进了 APK。

原理：a11y 描述是字符串常量，编译后以 UTF-8 字节存在于 classes*.dex。
逐个在 dex 里做字节搜索，命中即证明该描述进了包；缺失说明对应 Icon 没改到
（或被下游补丁覆盖）。默认只报告，--strict 时缺失即 exit 1。

用法: python3 scripts/verify_a11y_strings.py <apk> [--strict]
'''

import sys
import zipfile

DESCS = [
    '取消选择',
    '全选',
    '导出所选消息',
    '导出主题',
    '编辑主题',
    '删除主题',
    '从模型列表导入',
    '选择这个模型',
    '取消选择这个模型',
    '拖动排序',
    '展开或收起余额详情',
    '恢复默认余额设置',
    '生成设置',
    '测试连接',
    '全屏输入',
]


def dex_blob(apk):
    out = []
    z = zipfile.ZipFile(apk)
    for n in z.namelist():
        if n.startswith('classes') and n.endswith('.dex'):
            out.append(z.read(n))
    return b''.join(out)


def main():
    if len(sys.argv) < 2:
        print('usage: verify_a11y_strings.py <apk> [--strict]')
        return 2
    apk = sys.argv[1]
    strict = '--strict' in sys.argv
    blob = dex_blob(apk)
    print('dex bytes: %d' % len(blob))
    miss = 0
    for s in DESCS:
        ok = s.encode('utf-8') in blob
        if not ok:
            miss += 1
        print('%-6s %s' % ('OK' if ok else 'MISS', s))
    total = len(DESCS)
    print('RESULT: %s (%d/%d)' % ('FAIL' if miss else 'PASS', total - miss, total))
    if strict and miss:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
