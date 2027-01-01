#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch523: 把 arrayOf / maxOf 的类型钉死，并把现场打印成注解。

为什么还要这一批。CI 一直报同一条：
    e: MergeDecisionApplier.kt:276: TYPE_INTERSECTION_AS_REIFIED_ERROR
    Type argument for reified type parameter 'T' was inferred to the intersection of
    ['Comparable<*>', 'Serializable'] ...
而 batch519/522 已经把 maxOf 钉成 maxOf<Long>，本地重放出来的那一行也确实是
maxOf<Long>(...)。两边对不上，说明钉错了对象：真正做类型推断的是外面那层
`arrayOf(entity.nodes, <Long>, entity.id)`——它的实参混着 String? / Long / String，
reified 的 T 只能退化成 Comparable & Serializable，报的正是这条错。

所以这里：
1. 含 updateAt 的 maxOf(...) 钉成 maxOf<Long>(...)；
2. 同一行里的 arrayOf(...) 钉成 arrayOf<Any?>(...)，execSQL 的形参就是 Array<out Any?>；
3. 把每一处 maxOf 的行号与原文打到 ::error title=rh523:: 上——注解是世界可读的，
   CI 日志不是，这样无论下一条构建红还是绿，都能直接看到文件里长什么样。

不碰非 Long 的 maxOf，也不碰没有 maxOf 的 arrayOf（加了类型参数反而会引入新错误）。
'''

import io
import os
import re
import sys

NL = chr(10)
TAG = 'rh523'
REL_DIR = 'app/src/main/java/me/rerere/rikkahub/data/sync/merge'
CALL = re.compile(r'maxOf\(([^()]*)\)')
LONG_HINT = ('updateAt', 'UpdateAt', 'update_at')


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    base = os.path.join(root, REL_DIR)
    if not os.path.isdir(base):
        print(TAG + ': skip (merge dir absent)')
        print('RESULT: SKIP')
        return 0

    touched = 0
    report = []
    for name in sorted(os.listdir(base)):
        if not name.endswith('.kt'):
            continue
        path = os.path.join(base, name)
        text = io.open(path, encoding='utf-8').read()

        def repl(match):
            args = match.group(1)
            if not any(hint in args for hint in LONG_HINT):
                return match.group(0)
            return 'maxOf<Long>(' + args + ')'

        new_text = CALL.sub(repl, text)

        rebuilt = []
        for idx, line in enumerate(new_text.split(NL), 1):
            if 'arrayOf(' in line and 'maxOf' in line and 'arrayOf<Any?>(' not in line:
                line = line.replace('arrayOf(', 'arrayOf<Any?>(', 1)
                print(TAG + ': pinned arrayOf<Any?> at ' + name + ':' + str(idx))
            rebuilt.append(line)
        new_text = NL.join(rebuilt)

        for idx, line in enumerate(new_text.split(NL), 1):
            if 'maxOf' in line:
                report.append(name + ':' + str(idx) + ' ' + line.strip()[:200])

        if new_text != text:
            with io.open(path, 'w', encoding='utf-8', newline=NL) as handle:
                handle.write(new_text)
            touched += 1

    for entry in report:
        print('::error title=rh523::' + entry)

    if touched == 0:
        print(TAG + ': nothing to pin (all sites already typed)')
        print('RESULT: SKIP')
        return 0
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
