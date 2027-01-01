#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch522: 把 maxOf(localUpdateAt, entity.updateAt) 的类型钉成 Long。

为什么还要这一批：batch519 把锚点钉在 `arrayOf(nodes, maxOf(...), id),` 这整行连尾逗号，
只要上游脚本把同一句拆成多行、或去掉尾逗号，锚点就变成 0 处，补丁静默跳过，
CI 于是继续红在：

    e: MergeDecisionApplier.kt:276: Type argument for reified type parameter 'T' was
       inferred to the intersection of ['Comparable<*>', 'Serializable']

这里只认表达式本身，不认它前后的写法，所以单行、多行、尾逗号有无都能命中。
'''

import io
import os
import sys

NL = chr(10)
TAG = 'rh522'
REL = 'app/src/main/java/me/rerere/rikkahub/data/sync/merge/MergeDecisionApplier.kt'
OLD = 'maxOf(localUpdateAt, entity.updateAt)'
NEW = 'maxOf<Long>(localUpdateAt, entity.updateAt)'


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    path = os.path.join(root, REL)
    if not os.path.exists(path):
        print(TAG + ': skip (MergeDecisionApplier.kt absent)')
        print('RESULT: SKIP')
        return 0

    text = io.open(path, encoding='utf-8').read()
    n = text.count(OLD)
    if n == 0:
        print(TAG + ': already pinned or expression changed (count=0)')
        print('RESULT: SKIP')
        return 0

    with io.open(path, 'w', encoding='utf-8', newline=NL) as handle:
        handle.write(text.replace(OLD, NEW))
    print(TAG + ': pinned maxOf<Long> at ' + str(n) + ' site(s)')
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
