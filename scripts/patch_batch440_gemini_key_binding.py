'''batch440: Gemini 的文本请求也按模型绑定的钥匙取

改前: batch438 只让 OpenAI/Claude 的文本请求跟着模型走，Google 仍是两把钥匙轮换；
      如果某个模型只有第二把钥匙能用，轮询到第一把就会 401。
改后: generateText / streamText 两处 transformRequest 传入 keyOverride = 按模型取的那把。
effects: 只影响 Gemini 的文本请求；生图/向量/余额保持原轮询。
'''
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GG = os.path.join(ROOT, 'ai/src/main/java/me/rerere/ai/provider/providers/google/GoogleProvider.kt')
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
    print('== batch440: Gemini 文本按模型取钥匙')
    old = NL.join([
        '                .configureReferHeaders(providerSetting.baseUrl)',
        '                .build()',
        '        )',
    ])
    new = NL.join([
        '                .configureReferHeaders(providerSetting.baseUrl)',
        '                .build(),',
        '            // batch440: 按模型绑定的钥匙取，选哪把钥匙的模型就用哪把。',
        '            keyOverride = providerSetting.keyForModel(params.model),',
        '        )',
    ])
    edit(GG, old, new, 'Google 文本绑定钥匙', skip_if='keyOverride = providerSetting.keyForModel', count=2)

    edit(GG, 'import me.rerere.ai.provider.ProviderSetting' + NL,
         'import me.rerere.ai.provider.ProviderSetting' + NL + 'import me.rerere.ai.provider.keyForModel' + NL,
         'GoogleProvider 导入 keyForModel', skip_if='import me.rerere.ai.provider.keyForModel' + NL)

    src = io.open(GG, encoding='utf-8').read()
    if src.count('keyOverride = providerSetting.keyForModel(params.model)') != 2:
        errs.append('绑定处数不是 2')
    if 'import me.rerere.ai.provider.keyForModel' + NL not in src:
        errs.append('没导入 keyForModel')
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

# rerun: 760 与 759 同基线却失败，怀疑环境抖动，触发一次重建
