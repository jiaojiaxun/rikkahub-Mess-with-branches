'''batch439: 模型列表标出「这个模型是哪把密钥拉来的」

改前: batch438 把两把钥匙的模型合成一张表，但列表里看不出谁属于第二把。
改后: keyIndex>0 的模型名后面跟一个小标签「密钥 2」（第一把不标，保持列表干净）。
effects: 只影响供应商详情页的模型选择列表，不改数据、不改请求。
'''
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingProviderDetailPage.kt')
Q = chr(34)
NL = chr(10)
errs = []


def edit(path, old, new, label, skip_if=None, count=1):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-28s already applied' % label)
        return
    n = src.count(old)
    if n != count:
        errs.append('%s: anchor %d (want %d)' % (label, n, count))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, count))
    print('    %-28s patched' % label)


def main():
    print('== batch439: 密钥归属标签')
    ind = ' ' * 40
    old = NL.join([
        ind + 'ModelAbilityTag(',
        ind + '    model = modelMeta,',
        ind + ')',
        ' ' * 36 + '}',
    ])
    new = NL.join([
        ind + 'ModelAbilityTag(',
        ind + '    model = modelMeta,',
        ind + ')',
        ind + '// batch439: 第二把及以后的钥匙单独标出来，第一把不标。',
        ind + 'if (it.keyIndex > 0) {',
        ind + '    Text(',
        ind + '        text = ' + Q + '密钥 ${it.keyIndex + 1}' + Q + ',',
        ind + '        style = MaterialTheme.typography.labelSmall,',
        ind + '        color = MaterialTheme.colorScheme.tertiary,',
        ind + '    )',
        ind + '}',
        ' ' * 36 + '}',
    ])
    edit(PAGE, old, new, '模型行加密钥标签', skip_if='batch439')

    src = io.open(PAGE, encoding='utf-8').read()
    if 'batch439' not in src:
        errs.append('batch439 没落地')
    if src.count('{') != src.count('}'):
        errs.append('花括号不平衡')
    if src.count('(') != src.count(')'):
        errs.append('圆括号不平衡')

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
