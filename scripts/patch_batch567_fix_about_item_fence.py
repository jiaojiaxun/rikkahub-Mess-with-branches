#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh567 修复 rh541 把「关于」页版本项的参数表插坏了（编译过不去）。

现象（run967）：`SettingAboutPage.kt:157 MIXING_NAMED_AND_POSITIONAL_ARGUMENTS`。
根因：rh541 的 item 是插在「版本」这一项的参数表**里面**的 ——

    item(
        ...,
        headlineContent = { Text(stringResource(R.string.about_page_version)) },
        item(                      // ← 这里还是上一个 item 的实参位置
            ...
        )
        )                          // ← 和上一行凑成两个右括号
        item( ...

括号数量是平的，但结构不对：两个 item 变成嵌套 + 实参表里塞了个调用。

这一批只做一件事：把版本项的右括号补在它该在的位置，并删掉多出来的那个。
  - 不删 rh541 的功能，成人内容开关照样在；
  - 如果上游自己修好了（找不到这个坏形态），本脚本静默 SKIP，不添乱。

用法：python3 patch_batch567_fix_about_item_fence.py <tree_root> [--dry]（CI 无参时用 cwd）
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh567'

PAGE = 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingAboutPage.kt'

# 版本项结尾 + rh541 注释（坏形态：中间没有右括号）
BREAK_OLD = NL.join([
    '                        headlineContent = { Text(stringResource(R.string.about_page_version)) },',
    '                        // rh541: 点图标开关成人内容拦截',
])
BREAK_NEW = NL.join([
    '                        headlineContent = { Text(stringResource(R.string.about_page_version)) },',
    '                        // ' + MARK + ': rh541 的 item 挤在版本项的实参表里了，先把版本项收口',
    '                        )',
    '                        // rh541: 点图标开关成人内容拦截',
])

# rh541 块的结尾：多出来的第二个右括号
DUP_OLD = NL.join([
    '                            headlineContent = { Text(stringResource(R.string.rh541_about_title)) },',
    '                        )',
    '                        )',
    '                        item(',
])
DUP_NEW = NL.join([
    '                            headlineContent = { Text(stringResource(R.string.rh541_about_title)) },',
    '                        )',
    '                        item(',
])


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def main():
    root = sys.argv[1] if sys.argv[1:] and not sys.argv[1].startswith('--') else os.getcwd()
    dry = '--dry' in sys.argv

    path = os.path.join(root, PAGE)
    if not os.path.isfile(path):
        fail('missing file: ' + path)
    text = load(path)
    base = text

    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    if text.count(BREAK_OLD) != 1 or text.count(DUP_OLD) != 1:
        # 上游自己修好了 / 换写法了：不动，别把对的改坏
        print('SKIP ' + MARK + ' (rh541 layout not in the broken shape, nothing to repair)')
        return

    text = text.replace(BREAK_OLD, BREAK_NEW, 1)
    text = text.replace(DUP_OLD, DUP_NEW, 1)

    for open_ch, close_ch in (('(', ')'), ('{', '}'), ('[', ']')):
        d0 = base.count(open_ch) - base.count(close_ch)
        d1 = text.count(open_ch) - text.count(close_ch)
        if d0 != d1:
            fail('bracket drift ' + open_ch + close_ch + ' base=' + str(d0) + ' new=' + str(d1))
    if text.count(BS) != base.count(BS):
        fail('backslash delta')

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(path, text)
    print('APPLIED ' + MARK + ' -> SettingAboutPage.kt')


if __name__ == '__main__':
    main()
