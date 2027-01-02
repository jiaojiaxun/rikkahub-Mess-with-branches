#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh557: 长代码块的折叠/展开按钮不再被文本选择层抢走点击。

根因（静态链路看透）：
  历史消息（生成结束、loading=false）整段内容在 ChatMessage.kt 被包进
  SelectionContainer { textContent() }。代码块的折叠按钮也在这个选择容器内部，
  SelectionContainer 的触摸/选择手势抢先于按钮的 clickable，表现为按钮看得见、
  点不动；展开后再点"折叠"收不回去。

修复（一件事：让按钮可点）：
  1. 折叠按钮外层包 DisableSelection，把它从外层 SelectionContainer 的选择手势里
     隔离出来（行号列本来就是这个用法，文件已 import 该组件）。
  2. 按钮图标补可读的 contentDescription（折叠/展开文案复用已有字符串），
     TalkBack 不再读到空描述。

不改：代码自动折叠开关的默认值、折叠行数阈值、代码高亮与预览路径。
"""

import io
import os
import sys

NL = chr(10)
MARK = 'rh557'

FILE = 'app/src/main/java/me/rerere/rikkahub/ui/components/richtext/HighlightCodeBlock.kt'

OLD = NL.join([
    '                    if (settings.displaySetting.codeBlockAutoCollapse && codeLines.size > COLLAPSE_LINES) {',
    '                        Box(',
    '                            modifier = Modifier',
    '                                .onClick {',
    '                                    isExpanded = !isExpanded',
    '                                }',
    '                                .fillMaxWidth(),',
    '                        ) {',
    '                            Row(',
    '                                modifier = Modifier',
    '                                    .align(Alignment.Center)',
    '                                    .padding(vertical = 4.dp),',
    '                                horizontalArrangement = Arrangement.spacedBy(4.dp),',
    '                                verticalAlignment = Alignment.CenterVertically',
    '                            ) {',
    '                                Icon(',
    '                                    imageVector = if (isExpanded) HugeIcons.ArrowUp01 else HugeIcons.ArrowDown01,',
    '                                    contentDescription = null,',
    '                                    tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.5f),',
    '                                    modifier = Modifier.size(textStyle.fontSize.toDp())',
    '                                )',
    '                                Text(',
    '                                    text = if (isExpanded) {',
    '                                        stringResource(id = R.string.code_block_collapse)',
    '                                    } else {',
    '                                        stringResource(id = R.string.code_block_expand)',
    '                                    },',
    '                                    fontSize = textStyle.fontSize,',
    '                                    lineHeight = textStyle.lineHeight,',
    '                                )',
    '                            }',
    '                        }',
    '                    }',
])

NEW = NL.join([
    '                    if (settings.displaySetting.codeBlockAutoCollapse && codeLines.size > COLLAPSE_LINES) {',
    '                        DisableSelection { // ' + MARK + ': 折叠按钮脱离外层 SelectionContainer，点击不被文本选择手势抢占',
    '                            Box(',
    '                                modifier = Modifier',
    '                                    .onClick {',
    '                                        isExpanded = !isExpanded',
    '                                    }',
    '                                    .fillMaxWidth(),',
    '                            ) {',
    '                                Row(',
    '                                    modifier = Modifier',
    '                                        .align(Alignment.Center)',
    '                                        .padding(vertical = 4.dp),',
    '                                    horizontalArrangement = Arrangement.spacedBy(4.dp),',
    '                                    verticalAlignment = Alignment.CenterVertically',
    '                                ) {',
    '                                    Icon(',
    '                                        imageVector = if (isExpanded) HugeIcons.ArrowUp01 else HugeIcons.ArrowDown01,',
    '                                        contentDescription = stringResource(',
    '                                            id = if (isExpanded) R.string.code_block_collapse else R.string.code_block_expand',
    '                                        ),',
    '                                        tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.5f),',
    '                                        modifier = Modifier.size(textStyle.fontSize.toDp())',
    '                                    )',
    '                                    Text(',
    '                                        text = if (isExpanded) {',
    '                                            stringResource(id = R.string.code_block_collapse)',
    '                                        } else {',
    '                                            stringResource(id = R.string.code_block_expand)',
    '                                        },',
    '                                        fontSize = textStyle.fontSize,',
    '                                        lineHeight = textStyle.lineHeight,',
    '                                    )',
    '                                }',
    '                            }',
    '                        }',
    '                    }',
])


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def main():
    if len(sys.argv) < 2:
        fail('usage: patch_batch557_code_block_toggle_selection.py <tree_root>')
    root = sys.argv[1]
    path = os.path.join(root, FILE)
    if not os.path.isfile(path):
        fail('missing file: ' + path)

    text = io.open(path, encoding='utf-8').read()

    if MARK in text:
        print('SKIP ' + MARK + ' (already applied)')
        return

    n = text.count(OLD)
    if n != 1:
        fail('anchor count=' + str(n) + ' (expected 1) at ' + FILE)

    base_paren = text.count('(') - text.count(')')
    base_brace = text.count('{') - text.count('}')

    patched = text.replace(OLD, NEW, 1)

    # 自检 1：DisableSelection 必须包住按钮
    if 'DisableSelection { // ' + MARK not in patched:
        fail('selfcheck: DisableSelection marker missing')
    # 自检 2：按钮图标不再是空描述
    button_icon_null = NL.join([
        '                                    Icon(',
        '                                        imageVector = if (isExpanded) HugeIcons.ArrowUp01 else HugeIcons.ArrowDown01,',
        '                                        contentDescription = null,',
    ])
    if button_icon_null in patched:
        fail('selfcheck: button icon still has null contentDescription')
    # 自检 3：括号净差与基线一致
    if patched.count('(') - patched.count(')') != base_paren:
        fail('selfcheck: paren drift base=' + str(base_paren))
    if patched.count('{') - patched.count('}') != base_brace:
        fail('selfcheck: brace drift base=' + str(base_brace))
    # 自检 4：插入块不引入反斜杠
    if chr(92) in NEW:
        fail('selfcheck: backslash in inserted block')

    io.open(path, 'w', encoding='utf-8', newline=NL).write(patched)
    print('APPLIED ' + MARK + ' -> ' + FILE)


if __name__ == '__main__':
    main()
