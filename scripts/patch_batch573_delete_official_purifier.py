#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh573 删掉死代码 OfficialPurifier（492 行，全仓库零引用）。

来历：它服务过一个「纯官方格式导出」（PURE_OFFICIAL）模式，那个模式后来被砍成三档，
   对象本身留在了 `data/sync/webdav/` 里：`internal object OfficialPurifier`，两个公开方法
   `purifyDatabase` / `purifySettings`，没有任何调用点（`grep -rn OfficialPurifier app/src` 只命中它自己）。

这一批只做一件事：删掉这个文件。删之前先自己扫一遍引用，扫到就不删（宁可不动，也不制造编译错）。

已知连带影响（写在这里，免得以后有人当成新 bug）：
   `scripts/patch_batch401_magazine_font.py` 把 `OfficialPurifier.kt` 当锚点文件，它的
   `patch_purifier()` 会 `isFile` 失败 → 打一条 `::error title=batch401::FAIL target missing` 再 `exit(0)`。
   CI 的补丁链是 warn-only，构建不受影响；401 后面的 type/theme/strings 三步都是"已打过就 return"，
   在当前树上本来也不会再有改动。要彻底消掉那条噪音就得改 401 自己的锚点，那是别人的批次文件，按规矩不动。

用法：python3 patch_batch573_delete_official_purifier.py <tree_root> [--dry]（CI 无参用 cwd）
"""

import io
import os
import sys

MARK = 'rh573'
TARGET = 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/OfficialPurifier.kt'
SCAN_ROOT = 'app/src/main/java'
SYMBOL = 'OfficialPurifier'


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def load(path):
    return io.open(path, encoding='utf-8').read()


def kt_users(root, target_abs):
    """扫所有 .kt，找还有谁提到这个符号；命中就返回 [(相对路径, 行号)]。"""
    hits = []
    for dirpath, dirnames, filenames in os.walk(os.path.join(root, SCAN_ROOT)):
        dirnames[:] = [d for d in dirnames if d not in ('build', '.gradle')]
        for name in filenames:
            if not name.endswith('.kt'):
                continue
            full = os.path.join(dirpath, name)
            if os.path.abspath(full) == os.path.abspath(target_abs):
                continue
            try:
                text = load(full)
            except (OSError, UnicodeDecodeError):
                continue
            if SYMBOL not in text:
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                if SYMBOL in line:
                    hits.append((os.path.relpath(full, root), idx))
    return hits


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    path = os.path.join(root, TARGET)
    if not os.path.isfile(path):
        print('SKIP ' + MARK + ' (OfficialPurifier.kt 已不在)')
        return

    users = kt_users(root, path)
    if users:
        where = '; '.join(p + ':' + str(n) for p, n in users[:5])
        fail('还有 ' + str(len(users)) + ' 处在用这个符号，先别删：' + where)

    lines = len(load(path).splitlines())
    if dry:
        print('DRY OK ' + MARK + ' 可删（' + str(lines) + ' 行，零引用），未动手')
        return

    os.remove(path)
    print('REMOVED ' + MARK + ' OfficialPurifier.kt（' + str(lines) + ' 行，零引用）')


if __name__ == '__main__':
    main()
