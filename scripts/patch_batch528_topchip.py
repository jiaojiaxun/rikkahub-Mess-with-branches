#!/usr/bin/env python3
"""rh528: 顶栏那颗模型气泡两件事。

用户截图（1440x278）：顶栏中间是标题气泡，右边是"V4 1 Flash 1017"那颗模型气泡，
气泡上还糊着一头鲸鱼。

1) 只有小图标能点：那颗气泡底下垫的是原生 ModelSelector(onlyIcon = true)，
   而它内部那个 IconButton 根本没接 modifier —— 调用方给的
   .fillMaxSize().alpha(0.01f) 被忽略，透明点击区只有中间 48dp 一小块，
   所以点文字、点边缘都没反应；alpha 没生效的另一个后果是模型头像（鲸鱼）
   以全亮度和文字叠在一起。
2) 标点被吃掉：rhDshShortModelName 按 '-', '_', ' ', '.' 拆词再用空格拼回去，
   "V4.1-Flash-1017" 就显示成 "V4 1 Flash 1017"，看着像标点全没了。

修法：
   - ModelSelector 的 onlyIcon 分支把 modifier 接到 IconButton 上（默认 Modifier，
     其他调用点行为不变），顶栏于是整条气泡可点、头像也按 1% 透明藏起来；
   - rhDshShortModelName 只省 deepseek 那个长前缀，其余原样返回；
   - 两处打 testTag 当验包针（注释里写的针在 dex 里搜不到，527 已经踩过一次）。

零反斜杠，换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()


def patch(rel, pairs, tag):
    full = os.path.join(ROOT, rel)
    with io.open(full, encoding='utf-8') as fh:
        t = fh.read()
    changed = False
    for i, (old, new) in enumerate(pairs):
        if new in t:
            continue
        if old not in t:
            print('::warning title=' + tag + '::anchor miss ' + str(i) + ' in ' + rel)
            continue
        t = t.replace(old, new, 1)
        changed = True
    if changed:
        with io.open(full, 'w', encoding='utf-8') as fh:
            fh.write(t)
        print(tag + ': patched ' + rel)
    else:
        print(tag + ': skip ' + rel)


LIST = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/ModelList.kt'
CHROME = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/RhDshChrome.kt'

patch(LIST, [
    (
        'import androidx.compose.ui.platform.LocalHapticFeedback' + NL +
        'import androidx.compose.ui.res.painterResource',
        'import androidx.compose.ui.platform.LocalHapticFeedback' + NL +
        'import androidx.compose.ui.platform.testTag' + NL +
        'import androidx.compose.ui.res.painterResource',
    ),
    (
        '        IconButton(' + NL +
        '            onClick = {' + NL +
        '                state.open()' + NL +
        '            },' + NL +
        '        ) {' + NL +
        '            if (model != null) {',
        '        IconButton(' + NL +
        '            onClick = {' + NL +
        '                state.open()' + NL +
        '            },' + NL +
        '            // rh528: onlyIcon 的点击区交给调用方。以前这里不收 modifier，' + NL +
        '            //   顶栏那颗气泡的点击区只剩中间一小块，看着像只有图标能点。' + NL +
        '            modifier = modifier.testTag("rh528 model chip whole hit"),' + NL +
        '        ) {' + NL +
        '            if (model != null) {',
    ),
], 'rh528-list')

patch(CHROME, [
    (
        'fun rhDshShortModelName(raw: String): String {' + NL +
        '    var stripped = raw' + NL +
        '    if (raw.lowercase().startsWith("deepseek")) {' + NL +
        '        stripped = raw.substring(8)' + NL +
        '        while (stripped.startsWith("-") || stripped.startsWith("_") || stripped.startsWith(" ")) {' + NL +
        '            stripped = stripped.substring(1)' + NL +
        '        }' + NL +
        '    }' + NL +
        '    val words = stripped.split(' + chr(39) + '-' + chr(39) + ', ' + chr(39) + '_' + chr(39) + ', ' + chr(39) + ' ' + chr(39) + ', ' + chr(39) + '.' + chr(39) + ').filter { it.isNotEmpty() }' + NL +
        '    if (words.isEmpty()) return raw' + NL +
        '    val mapped = words.map { w ->' + NL +
        '        if (w.length == 1) w.uppercase() else w[0].uppercase() + w.substring(1)' + NL +
        '    }' + NL +
        '    return mapped.joinToString(" ")' + NL +
        '}',
        'fun rhDshShortModelName(raw: String): String {' + NL +
        '    // rh528: 名字里的点、横线、下划线是人写进去的标点，原样留着。' + NL +
        '    //   以前按横线、下划线、空格、点拆词再用空格拼回去，"V4.1-Flash-1017" 会变成' + NL +
        '    //   "V4 1 Flash 1017"，看着像标点全丢了。只有 deepseek 那个长前缀还照旧省掉。' + NL +
        '    val trimmed = raw.trim()' + NL +
        '    if (!trimmed.lowercase().startsWith("deepseek")) return trimmed' + NL +
        '    var stripped = trimmed.substring(8)' + NL +
        '    while (stripped.startsWith("-") || stripped.startsWith("_") || stripped.startsWith(" ")) {' + NL +
        '        stripped = stripped.substring(1)' + NL +
        '    }' + NL +
        '    return stripped.ifBlank { trimmed }' + NL +
        '}',
    ),
    (
        '                    .then(rhDshGlass(RoundedCornerShape(22.dp), shadow = 5.dp)), // rh341' + NL +
        '                contentAlignment = Alignment.Center,' + NL +
        '            ) {',
        '                    .then(rhDshGlass(RoundedCornerShape(22.dp), shadow = 5.dp)) // rh341' + NL +
        '                    .testTag("rh528 model name keeps punctuation"), // rh528' + NL +
        '                contentAlignment = Alignment.Center,' + NL +
        '            ) {',
    ),
], 'rh528-chrome')

TABLE = 'scripts/verify_apk_markers.py'
MARKERS = [
    ('top bar chip whole clickable', 'rh528 model chip whole hit'),
    ('model name keeps punctuation', 'rh528 model name keeps punctuation'),
]

with io.open(os.path.join(ROOT, TABLE), encoding='utf-8') as fh:
    lines = fh.read().split(NL)
added = 0
for label, needle in MARKERS:
    if any(chr(39) + label + chr(39) in ln for ln in lines):
        continue
    last = -1
    for i, ln in enumerate(lines):
        if ln.startswith('    (') and ln.rstrip().endswith('),'):
            last = i
    if last < 0:
        print('::warning title=rh528::marker table anchor miss')
        break
    lines.insert(last + 1, '    (' + chr(39) + label + chr(39) + ', ' + chr(39) + needle + chr(39) + '),')
    added += 1
if added:
    with io.open(os.path.join(ROOT, TABLE), 'w', encoding='utf-8') as fh:
        fh.write(NL.join(lines))
print('rh528: markers added ' + str(added))
