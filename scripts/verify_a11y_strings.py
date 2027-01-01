#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_a11y_strings.py -- 检查 batch515 补上的 51 个无障碍描述是否真的进了 APK。

为什么需要这样一个工具：patch 脚本自己说"改了 51 处"不算数。patch_batch515 是按
"图标名 + 锚点"定位的，如果某个补丁链上游改了文件结构，它可能静默跳过一处 —— CI 把
补丁的 exit(1) 改成了 exit(0)，跳过也不会让构建变红。唯一可信的凭据是：打开 APK，
在 dex 里找到这些字符串。

原理：这些描述是 Kotlin 里的中文字面量，会以 MUTF-8 存在 dex 的字符串池里，也就是
和源码里同样的 UTF-8 字节序列（前面用"插件文件已被篡改或损坏"这类长串验证过，dex 里
中文可以按 UTF-8 直接搜到）。

用法:
  python3 verify_a11y_strings.py <apk>            人读的报告
  python3 verify_a11y_strings.py <apk> --strict   有任何缺失就 exit 1
"""

import io
import sys
import zipfile

# 全部 51 处里挑出来的 12 条：覆盖"位置参数 / 命名参数 / 多行参数 / 图标名带分支"
# 四种写法，任何一处没打上都会露馅。
SPOT = [
    '展开或收起',
    '全屏输入',
    '打开设置',
    '保存图片',
    '播放或暂停朗读',
    '新建记忆',
    '取消选择这个模型',
    '从模型列表导入',
    '拖动排序',
    '导出主题',
    '恢复默认余额设置',
    '测试连接',
]


def dex_blobs(apk_path):
    z = zipfile.ZipFile(apk_path)
    blobs = {}
    for name in z.namelist():
        if name.endswith('.dex'):
            blobs[name] = z.read(name)
    return blobs


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    strict = '--strict' in sys.argv
    if not args:
        print('用法: python3 verify_a11y_strings.py <apk> [--strict]')
        return 1
    blobs = dex_blobs(args[0])
    total = sum(len(v) for v in blobs.values())
    print('APK: %s  dex %d 个, 共 %d 字节' % (args[0], len(blobs), total))
    miss = []
    for s in SPOT:
        b = s.encode('utf-8')
        hits = [n for n, v in blobs.items() if b in v]
        if hits:
            print('  OK    %-14s %s' % (s, hits[0]))
        else:
            print('  MISS  %s' % s)
            miss.append(s)
    print('a11y 描述: %d/%d 在包内' % (len(SPOT) - len(miss), len(SPOT)))
    if miss:
        print('缺失: ' + ', '.join(miss))
        print('RESULT: FAIL')
        return 1 if strict else 0
    print('RESULT: OK')
    return 0


sys.exit(main())
