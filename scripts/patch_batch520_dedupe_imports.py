#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch520: 去掉 ChatPage.kt 里重复的 import（它让整条构建红在编译阶段）。

现象（CI 真实注解，run=53128357435）：
    e: ChatPage.kt:59: Conflicting import: imported name 'Alignment' is ambiguous.
    e: ChatPage.kt:17: Conflicting import: imported name 'Alignment' is ambiguous.
Kotlin 不允许同一个简单名被 import 两次，哪怕是完全相同的包。

原因：rh508 那批为了插一个对齐常量，把 `import androidx.compose.ui.Alignment // rh508`
插到了文件头，而文件后面本来就有一行一模一样的 import，于是同一行出现两次。

修法：对 import 段做一次去重——同一行（忽略尾随 `//` 注释）只保留**最先出现的那个**，
后面的重复行删掉。保留第一次出现的，是因为带 `// rh508` 注释的那行在文件头，
删它会让别的批次的自检找不到自己的标记。

只动 import 段，不动任何代码行；没有重复行时什么都不做。
'''

import io
import os
import sys

NL = chr(10)
TAG = 'rh520'
REL = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    path = os.path.join(root, REL)
    if not os.path.exists(path):
        print('::error title=' + TAG + '::ChatPage.kt missing, cannot dedupe imports')
        print('RESULT: SKIP')
        return 0

    text = io.open(path, encoding='utf-8').read()
    lines = text.split(NL)
    seen = {}
    kept = []
    dropped = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('import '):
            head = stripped.split('//')[0].rstrip()
            if head in seen:
                dropped.append(head)
                continue
            seen[head] = True
        kept.append(line)

    if not dropped:
        print(TAG + ': no duplicate import')
        print('RESULT: SKIP')
        return 0

    with io.open(path, 'w', encoding='utf-8', newline=NL) as handle:
        handle.write(NL.join(kept))

    for head in dropped:
        print(TAG + ': dropped duplicate ' + head)
    print(TAG + ': kept ' + str(len(seen)) + ' distinct imports')
    print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
