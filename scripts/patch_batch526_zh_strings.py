#!/usr/bin/env python3
"""rh526: 把漏翻的两条设置说明补成中文。

现象（用户截图）：设置里"快速路径路由"标题是中文，说明还是整段英文。
查过三套语言包后发现，真正"整句没翻"的只有两条，其余 48 条无中文的都是
API Key / URL / MCP / 供应商名 / 语言名 / 占位符这类本来就该保持英文的：

  1) assistant_page_fast_path_router_desc
  2) setting_page_tool_approvals_yolo_dialog_body

顺带做了一次同源核对：values-zh 里"与英文一字不差且含 3 个以上英文词"的条目只有 6 条，
其中 4 条是 URL / 字段名占位，剩下就是上面这两条。所以这里补完，中文包里就没有整句英文了。

只改 values-zh 与 values-zh-rTW；values/（英文默认）不动。
零反斜杠：换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()

EN_FAST = ('Skip the model for high-confidence requests such as battery, time, or '
           'recent-chat lookup. Ambiguous requests still go to the model.')
EN_YOLO = ('Every enabled tool will run without asking for confirmation. Use this only when '
           'you trust the model and the current assistant configuration. Safety checks still apply.')

ZH_FAST = '电量、时间、最近聊过什么这类十拿九稳的问题，直接本地回答，不叫模型；拿不准的才交给模型。'
ZH_YOLO = '所有已开启的工具都不再逐次询问，直接执行。只在你完全信任当前模型和这个助手的配置时才打开。安全检查照旧生效。'
TW_FAST = '電量、時間、最近聊過什麼這類十拿九穩的問題，直接本地回答，不叫模型；拿不準的才交給模型。'
TW_YOLO = '所有已開啟的工具都不再逐次詢問，直接執行。只在你完全信任目前模型和這個助手的設定時才開啟。安全檢查照舊生效。'

TARGETS = [
    ('app/src/main/res/values-zh/strings.xml', EN_FAST, ZH_FAST),
    ('app/src/main/res/values-zh/strings.xml', EN_YOLO, ZH_YOLO),
    ('app/src/main/res/values-zh-rTW/strings.xml', EN_FAST, TW_FAST),
    ('app/src/main/res/values-zh-rTW/strings.xml', EN_YOLO, TW_YOLO),
]

MARKERS = [
    ('fast path router zh', '十拿九稳'),
    ('yolo dialog zh', '安全检查照旧生效'),
]


def main():
    for path, old, new in TARGETS:
        full = os.path.join(ROOT, path)
        t = io.open(full, encoding='utf-8').read()
        if new in t:
            print('SKIP rh526 ' + path + ' (' + new[:6] + ')')
            continue
        if old not in t:
            print('::warning title=rh526::anchor miss in ' + path)
            continue
        t = t.replace(old, new, 1)
        io.open(full, 'w', encoding='utf-8').write(t)
        print('rh526: translated one string in ' + path)

    table = os.path.join(ROOT, 'scripts/verify_apk_markers.py')
    vt = io.open(table, encoding='utf-8').read()
    lines = vt.split(NL)
    added = 0
    for label, needle in MARKERS:
        if label in vt:
            continue
        last = -1
        for i, ln in enumerate(lines):
            if ln.startswith('    (') and ln.rstrip().endswith('),'):
                last = i
        if last < 0:
            print('::warning title=rh526::marker table anchor miss')
            break
        row = '    (' + chr(39) + label + chr(39) + ', ' + chr(39) + needle + chr(39) + '),'
        lines.insert(last + 1, row)
        added += 1
    if added:
        io.open(table, 'w', encoding='utf-8').write(NL.join(lines))
    print('rh526: markers added ' + str(added))


main()
