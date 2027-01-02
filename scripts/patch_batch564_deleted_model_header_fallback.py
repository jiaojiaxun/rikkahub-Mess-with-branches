#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh564: 删除模型后，历史回复的头像与模型名不再整条消失。

问题：聊天头部组件用 `model != null || useAssistantAvatar` 作为整条头部是否渲染的前提。
消息只持久化模型的 uuid，不存模型名；模型被删掉后，`modelById[uuid]` 解析为 null，
若该助手本身又没开「助手头像」，既不进助手分支也不进模型分支，图标 + 模型名整条消失。

这一批只做一件事：头部加一条回退链——
  1. 实时模型在 -> 模型品牌图标 + 模型名（行为不变）
  2. 助手头像开启 -> 助手分支（行为不变）
  3. 模型已删除/未解析且未开助手头像 -> 通用 AI 占位图标 + 助手名（缺省回退默认助手文案）
旧消息当初没存模型名快照，被删模型的原标签无法还原，这里回退到助手身份兜底。

用法
  python3 patch_batch564_deleted_model_header_fallback.py <tree_root>          # 真打
  python3 patch_batch564_deleted_model_header_fallback.py <tree_root> --dry    # 只校验锚点
"""

import io
import os
import sys

NL = chr(10)
BS = chr(92)
MARK = 'rh564'

AVATAR = 'app/src/main/java/me/rerere/rikkahub/ui/components/message/ChatMessageAvatar.kt'


def load(path):
    return io.open(path, encoding='utf-8').read()


def save(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def fail(msg):
    print('::error title=' + MARK + '::' + msg)
    sys.exit(0)


def replace_once(text, old, new, where):
    n = text.count(old)
    if n != 1:
        fail(where + ': anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


def main():
    if len(sys.argv) < 2:
        fail('usage: patch_batch564_deleted_model_header_fallback.py <tree_root> [--dry]')
    root = sys.argv[1]
    dry = '--dry' in sys.argv

    avatar_path = os.path.join(root, AVATAR)
    if not os.path.isfile(avatar_path):
        fail('missing file: ' + avatar_path)

    avatar = load(avatar_path)

    # 幂等：标记已在，整套 SKIP
    if MARK in avatar:
        print('SKIP ' + MARK + ' (already applied)')
        return

    base = avatar

    # ---- 改动 1：放宽头部显示条件，并准备回退用的助手名 -------------------------
    old_condition = NL + '    if (message.role == MessageRole.ASSISTANT && (model != null || useAssistantAvatar)) {'
    new_condition = NL + NL.join([
        '    val fallbackName = assistant?.name?.takeIf { it.isNotBlank() }',
        '    if (message.role == MessageRole.ASSISTANT) {',
    ])
    avatar = replace_once(avatar, old_condition, new_condition, 'avatar:condition')

    # ---- 改动 2：模型分支之后补一个 else 兜底分支（图标 + 文字都保留） ----------
    old_tail = NL.join([
        '                            text = model.displayName,',
        '                            style = MaterialTheme.typography.labelLargeEmphasized,',
        '                            maxLines = 2,',
        '                            overflow = TextOverflow.Ellipsis,',
        '                        )',
        '                    }',
        '                }',
        '            }',
    ])
    new_tail = NL.join([
        '                            text = model.displayName,',
        '                            style = MaterialTheme.typography.labelLargeEmphasized,',
        '                            maxLines = 2,',
        '                            overflow = TextOverflow.Ellipsis,',
        '                        )',
        '                    }',
        '                }',
        '            } else {',
        '                // ' + MARK + ': 模型已删除/未解析，保留通用占位头部，图标与文字都不消失。',
        '                if (showIcon) {',
        '                    AutoAIIcon(',
        '                        name = fallbackName ?: "AI",',
        '                        modifier = Modifier.size(28.dp),',
        '                        loading = loading',
        '                    )',
        '                }',
        '                Row(',
        '                    modifier = Modifier.weight(1f),',
        '                    verticalAlignment = Alignment.CenterVertically,',
        '                    horizontalArrangement = Arrangement.spacedBy(6.dp),',
        '                ) {',
        '                    if (settings.displaySetting.showModelName) {',
        '                        Text(',
        '                            text = fallbackName ?: stringResource(R.string.assistant_page_default_assistant),',
        '                            style = MaterialTheme.typography.labelLargeEmphasized,',
        '                            maxLines = 2,',
        '                            overflow = TextOverflow.Ellipsis,',
        '                        )',
        '                    }',
        '                }',
        '            }',
    ])
    avatar = replace_once(avatar, old_tail, new_tail, 'avatar:model-tail')

    # ---- 结构粗筛：括号净差与基线一致；不得漏进反斜杠 ---------------------------
    for ch in [('(', ')'), ('{', '}')]:
        d0 = base.count(ch[0]) - base.count(ch[1])
        d1 = avatar.count(ch[0]) - avatar.count(ch[1])
        if d0 != d1:
            fail('bracket drift ' + ch[0] + ch[1] + ': base=' + str(d0) + ' new=' + str(d1))
    if BS in avatar:
        fail('backslash leaked into source')

    if dry:
        print('DRY OK ' + MARK + ' anchors valid, nothing written')
        return

    save(avatar_path, avatar)
    print('APPLIED ' + MARK + ' -> ' + AVATAR)


if __name__ == '__main__':
    main()
