#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""batch390: iOS 26 Liquid Glass UI（纯白玻璃，只改界面不动功能）。

补丁来源已从外部短链（aka.doubaocdn.com，2026-12-11 实测 404）改为仓库内
固定文件 `ios26-liquid-glass.patch.gz.b64`。下载/解码/校验任何一步失败都
直接失败（fail closed），不再静默跳过。

完整性校验：解码后的补丁 SHA-256 必须等于 PINNED_SHA256。
幂等：ui/theme/Glass.kt 已存在则跳过。
"""
import base64
import gzip
import hashlib
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/theme/Glass.kt')
SOURCE_B64 = os.path.join(ROOT, 'ios26-liquid-glass.patch.gz.b64')
PINNED_SHA256 = '7a3d6a1f810cd22feeed4dabf503a53d19e2ca1645f8c1bf3c0609ad113aaa63'


def fail(message):
    print('::error title=batch390::%s' % message)
    return 1


def load_patch():
    if not os.path.isfile(SOURCE_B64):
        raise RuntimeError('pinned patch source missing: %s' % SOURCE_B64)
    with open(SOURCE_B64, 'rb') as handle:
        raw = handle.read()
    try:
        patch = gzip.decompress(base64.b64decode(raw, validate=True))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError('cannot decode %s: %s' % (SOURCE_B64, exc))
    if b'diff --git' not in patch:
        raise RuntimeError('decoded payload is not a git patch')
    digest = hashlib.sha256(patch).hexdigest()
    if digest != PINNED_SHA256:
        raise RuntimeError('sha256 mismatch: %s != %s' % (digest, PINNED_SHA256))
    return patch


def main():
    if os.path.exists(MARKER):
        print('batch390: already applied, skip')
        return 0
    try:
        patch = load_patch()
    except Exception as exc:  # noqa: BLE001
        return fail(str(exc))

    handle, patch_path = tempfile.mkstemp(prefix='ios26-', suffix='.patch')
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write(patch)
        for args in (
            ['git', 'apply', '--3way', '--whitespace=nowarn', patch_path],
            ['git', 'apply', '-p1', '--whitespace=nowarn', patch_path],
        ):
            if subprocess.run(args, cwd=ROOT).returncode == 0:
                print('batch390: APPLIED ios26 liquid glass ui')
                return 0
        return fail('patch did not apply cleanly (anchor drift)')
    finally:
        try:
            os.unlink(patch_path)
        except OSError:
            pass


if __name__ == '__main__':
    raise SystemExit(main())
