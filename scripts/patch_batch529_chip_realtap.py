#!/usr/bin/env python3
"""rh529: 528 那个"整条气泡可点"其实没修好，这里改成真的整条可点。

复盘（自我审查发现的问题）：
  528 把调用方的 modifier 接到了 ModelSelector 内部的 IconButton 上，
  以为 fillMaxSize 会让点击区铺满气泡。实际上 Material3 的 IconButton 内部是
  modifier.minimumInteractiveComponentSize().size(StateLayerSize) —— 它自己的 size()
  写在调用方 modifier 之后，会把 fillMaxSize 覆盖掉，点击区还是中间那 ~40dp 一小块。
  也就是说 528 那版装上去，点文字、点边缘依然没反应，只是头像不再露出来了。

改法：不再借原生 selector 那层透明壳接点击，而是把状态提到顶栏自己接：
  - rememberModelListState(...) 建一个状态；
  - 气泡那颗 Box 整条 clickable，点哪儿都 open()；
  - 面板仍然用原生的 ModelListSheet（搜索、分组、收藏、供应商标全都在），
    只是改成由顶栏统一渲染；
  - 顺手把原来那层 alpha(0.01f) 的 ModelSelector 删掉：它既是空点击区，
    又存在"fillMaxSize 被 size() 覆盖"的隐患。

验包针改用新证据：'rh529 chip tap opens model list'（testTag，ASCII，dex 里搜得到）。

零反斜杠，换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()

CHROME = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhDshChrome.kt'
TABLE = 'scripts/verify_apk_markers.py'

PAIRS = [
    (
        '    var showModels by remember { mutableStateOf(false) }',
        '    var showModels by remember { mutableStateOf(false) }' + NL +
        '    // rh529: 气泡整条点击自己接。原生选择器内部那个 IconButton 的 size() 会覆盖掉' + NL +
        '    //   外层 fillMaxSize，把 modifier 传进去也铺不满气泡，点文字点边缘依旧没反应。' + NL +
        '    //   状态提到这里，气泡整条 clickable，面板仍用原生的 ModelListSheet 渲染。' + NL +
        '    val rhChipModelState = rememberModelListState(' + NL +
        '        modelId = modelId,' + NL +
        '        providers = settings.providers,' + NL +
        '        type = ModelType.CHAT,' + NL +
        '    )',
    ),
    (
        '                    .testTag("rh528 model name keeps punctuation"), // rh528' + NL +
        '                contentAlignment = Alignment.Center,' + NL +
        '            ) {',
        '                    .testTag("rh528 model name keeps punctuation") // rh528' + NL +
        '                    .testTag("rh529 chip tap opens model list") // rh529' + NL +
        '                    .clickable { rhChipModelState.open() }, // rh529: 整条可点' + NL +
        '                contentAlignment = Alignment.Center,' + NL +
        '            ) {',
    ),
    (
        '                // 原生选择器：透明承接点击，面板/搜索/分组/收藏全部沿用原版' + NL +
        '                ModelSelector(' + NL +
        '                    modelId = modelId,' + NL +
        '                    providers = settings.providers,' + NL +
        '                    onSelect = onSelectModel,' + NL +
        '                    type = ModelType.CHAT,' + NL +
        '                    onlyIcon = true,' + NL +
        '                    modifier = Modifier' + NL +
        '                        .fillMaxSize()' + NL +
        '                        .alpha(0.01f),' + NL +
        '                )',
        '                // rh529: 原来这里垫一层透明 ModelSelector 接点击，但它的 IconButton' + NL +
        '                //   会用自己的 size() 盖掉外层 fillMaxSize，点击区只剩中间一小块。' + NL +
        '                //   现在整条气泡自己 clickable，面板在函数末尾统一渲染。',
    ),
    (
        '    if (showModels) {' + NL +
        '        RhDshModelSheet(',
        '    // rh529: 气泡点开的就是原生那个模型面板（搜索、分组、收藏都在）' + NL +
        '    ModelListSheet(' + NL +
        '        state = rhChipModelState,' + NL +
        '        onSelect = onSelectModel,' + NL +
        '    )' + NL + NL +
        '    if (showModels) {' + NL +
        '        RhDshModelSheet(',
    ),
]

full = os.path.join(ROOT, CHROME)
with io.open(full, encoding='utf-8') as fh:
    t = fh.read()
changed = False
for i, (old, new) in enumerate(PAIRS):
    if new in t:
        continue
    if old not in t:
        print('::warning title=rh529::anchor miss ' + str(i) + ' in RhDshChrome')
        continue
    t = t.replace(old, new, 1)
    changed = True
if changed:
    with io.open(full, 'w', encoding='utf-8') as fh:
        fh.write(t)
    print('rh529: chrome patched')
else:
    print('rh529: chrome skip')

table = os.path.join(ROOT, TABLE)
with io.open(table, encoding='utf-8') as fh:
    lines = fh.read().split(NL)
LABEL = 'top bar chip whole clickable'
NEEDLE = 'rh529 chip tap opens model list'
hit = -1
for i, ln in enumerate(lines):
    if ln.startswith('    (' + chr(39) + LABEL + chr(39) + ','):
        hit = i
if hit < 0:
    print('::warning title=rh529::marker row missing')
else:
    row = '    (' + chr(39) + LABEL + chr(39) + ', ' + chr(39) + NEEDLE + chr(39) + '),'
    if lines[hit] == row:
        print('rh529: marker ok')
    else:
        lines[hit] = row
        with io.open(table, 'w', encoding='utf-8') as fh:
            fh.write(NL.join(lines))
        print('rh529: marker needle moved to rh529 evidence')
