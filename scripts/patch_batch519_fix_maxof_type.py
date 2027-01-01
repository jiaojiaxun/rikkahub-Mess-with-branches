#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch519: 修一个让整条构建变红的 Kotlin 类型推断错误。

现象（CI 真实日志，run=53127238518，来自 diag-log 分支）：
    Kotlin compiler: TYPE_INTERSECTION_AS_REIFIED_ERROR
    Type argument for reified type parameter 'T' was inferred to the intersection of
    ['Comparable<*>', 'Serializable'] ...
    Location: .../data/sync/merge/MergeDecisionApplier.kt line 276

原因：rh518d 写的那行
    arrayOf(entity.nodes, maxOf(localUpdateAt, entity.updateAt), entity.id)
arrayOf 的 vararg 元素会预期成 Array<out Any?>，于是 maxOf 的 reified T 得不到 Long
这个具体类型，只能退化成 Long 的公共父类型（Comparable & Serializable），编译器按
warning-as-error 直接失败。

修法就是错误信息里建议的那句：显式给出类型参数 —— maxOf<Long>(...)。语义完全不变，
只是把推断结果钉死成 Long。

只在文件存在且锚点唯一时动手；否则跳过，绝不硬改别人的合并代码。
'''

import io
import os
import sys

REL = 'app/src/main/java/me/rerere/rikkahub/data/sync/merge/MergeDecisionApplier.kt'

OLD = 'arrayOf(entity.nodes, maxOf(localUpdateAt, entity.updateAt), entity.id),'
NEW = 'arrayOf(entity.nodes, maxOf<Long>(localUpdateAt, entity.updateAt), entity.id),'


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    path = os.path.join(root, REL)
    if not os.path.exists(path):
        print('rh519: skip (file absent, merge batch not applied)')
        print('RESULT: SKIP')
        return 0

    text = io.open(path, encoding='utf-8').read()
    if NEW in text:
        print('rh519: already applied')
        print('RESULT: OK')
        return 0

    count = text.count(OLD)
    if count != 1:
        print('rh519: skip (anchor count=' + str(count) + ')')
        print('RESULT: SKIP')
        return 0

    io.open(path, 'w', encoding='utf-8').write(text.replace(OLD, NEW, 1))
    print('rh519: pinned maxOf<Long> in ' + REL)
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
