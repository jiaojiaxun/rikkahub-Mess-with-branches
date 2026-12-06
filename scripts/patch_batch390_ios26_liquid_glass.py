#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""batch390: iOS 26 Liquid Glass UI（纯白玻璃，只改界面不动功能）。

从发布通道拉取补丁并 git apply。含 18 个 UI/主题文件，不含
app/build.gradle.kts（版本号仍由 batch132 盖戳）。
幂等：ui/theme/Glass.kt 已存在则跳过；失败只 WARN，不阻塞构建。
"""
import os
import subprocess
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/theme/Glass.kt')
LOCAL = os.path.join(ROOT, '.ios26_liquid_glass.patch')
URL = 'https://aka.doubaocdn.com/s/g82XiYlFZS'


def fetch():
    print('batch390: downloading ui patch')
    try:
        data = urllib.request.urlopen(URL, timeout=120).read()
    except Exception as exc:  # noqa: BLE001
        print('batch390: WARN download failed: %s' % exc)
        return None
    if len(data) < 20000 or b'diff --git' not in data:
        print('batch390: WARN unexpected payload (%d bytes), skip' % len(data))
        return None
    with open(LOCAL, 'wb') as handle:
        handle.write(data)
    return LOCAL


def main():
    if os.path.exists(MARKER):
        print('batch390: already applied, skip')
        return 0
    patch = fetch()
    if not patch:
        return 0
    for args in (
        ['git', 'apply', '--3way', '--whitespace=nowarn', patch],
        ['git', 'apply', '-p1', '--whitespace=nowarn', patch],
    ):
        if subprocess.run(args, cwd=ROOT).returncode == 0:
            print('batch390: APPLIED ios26 liquid glass ui')
            return 0
    print('batch390: WARN patch did not apply, UI stays stock')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
