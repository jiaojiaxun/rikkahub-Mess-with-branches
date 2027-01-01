#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch515：给“读屏只能念按钮”的图标按钮补上无障碍名字。

来源：docs/tools/audit_a11y.py 的 A1 规则（IconButton 家族里所有 Icon 的描述都是 null、
块内既没有文本也没有 semantics），逐条人工核对过上下文后写下用途。

只做一件事：把 Icon(...) 里的 null 描述换成中文字符串常量。
- 不改布局、不改行为、不加 id，因此不存在“看起来修好了但其实变了行为”的风险；
- 描述串里不放引号、反斜杠、换行，避免破坏 Kotlin 语法。

定位为什么不用死行号：这条链上先跑的补丁会改同一批文件（比如 patch_chat_ui_tools.py
动 ChatInput.kt），行号会漂。所以每条都带“期望的图标名”，在该文件里找“图标名匹配 +
描述为 null”的第一个 Icon；找不到就报 FAIL 跳过，绝不硬改。宁可少改一处，也不把
“删除”的描述贴到“分享”上。

用法: python3 patch_batch515_a11y_labels.py <仓库根>
'''

import io
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else '.'
BASE = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub')
NL = chr(10)
QUOTE = chr(34)
NULL_DESC = 'contentDescription = null'
PLAIN_NULL = ', null'

# (相对路径, 期望出现在 Icon 调用里的图标名, [描述, ...], 可选邻近锚点)
TABLE = [
    ('plugin/ui/PluginDetailPage.kt', 'HugeIcons.ArrowRight01', ['展开或收起']),
    ('ui/components/ai/ChatInput.kt', 'HugeIcons.FullScreen', ['全屏输入']),
    ('ui/components/ai/SearchPicker.kt', 'HugeIcons.Settings03', ['打开设置']),
    ('ui/components/ai/SearchPicker.kt', 'HugeIcons.ArrowLeft01', ['返回']),
    ('ui/components/message/ChatMessageCopySheet.kt', 'HugeIcons.Cancel01', ['关闭']),
    ('ui/components/ui/ImagePreviewDialog.kt', 'HugeIcons.Download01', ['保存图片']),
    ('ui/components/ui/ShareSheet.kt', 'HugeIcons.Share03', ['分享']),
    ('ui/components/ui/TTSController.kt', 'HugeIcons.Pause', ['播放或暂停朗读']),
    ('ui/pages/assistant/detail/AssistantMemoryPage.kt', 'HugeIcons.Add01', ['新建记忆']),
    ('ui/pages/assistant/detail/AssistantMemoryPage.kt', 'HugeIcons.Add01', ['新建记忆'], 'memoryDialogState.open(AssistantMemory(0,'),
    ('ui/pages/extensions/workspace/WorkspaceSshEditorPage.kt', 'HugeIcons.View', ['显示或隐藏密码']),
    ('ui/pages/assistant/detail/AssistantMemoryPage.kt', 'HugeIcons.PencilEdit01', ['编辑记忆']),
    ('ui/pages/assistant/detail/AssistantPromptPage.kt', 'HugeIcons.Refresh03', ['恢复默认消息模板']),
    ('ui/pages/assistant/detail/AssistantPromptPage.kt', 'HugeIcons.Cancel01', ['删除这条预设消息']),
    ('ui/pages/chat/ChatList.kt', 'HugeIcons.Cancel01', ['取消选择']),
    ('ui/pages/chat/ChatList.kt', 'HugeIcons.CursorPointer01', ['全选']),
    ('ui/pages/chat/ChatList.kt', 'HugeIcons.Tick01', ['导出所选消息']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.FileImport', ['导入提示词']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.Cancel01', ['取消删除']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.ArrowDown01', ['收起']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.FileImport', ['导入世界书']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.Cancel01', ['取消删除']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.ArrowDown01', ['收起']),
    ('ui/pages/extensions/PromptPage.kt', 'HugeIcons.Cancel01', ['移除这个关键词']),
    ('ui/pages/imggen/ImgGenPage.kt', 'HugeIcons.Tools', ['生成设置']),
    ('ui/pages/log/LogPage.kt', 'HugeIcons.Delete01', ['清空日志']),
    ('ui/pages/setting/SettingMcpPage.kt', 'HugeIcons.FileImport', ['导入 MCP 配置']),
    ('ui/pages/setting/SettingMcpPage.kt', 'HugeIcons.Add01', ['添加 MCP 服务器']),
    ('ui/pages/setting/SettingMcpPage.kt', 'HugeIcons.Cancel01', ['取消删除']),
    ('ui/pages/setting/SettingMcpPage.kt', 'HugeIcons.Delete01', ['删除']),
    ('ui/pages/setting/SettingMcpPage.kt', 'HugeIcons.Settings03', ['编辑']),
    ('ui/pages/setting/SettingPreferencesNetworkPage.kt', 'HugeIcons.View', ['显示或隐藏代理密码']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Share01', ['分享服务商配置']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Delete01', ['删除服务商']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.ArrowDown01', ['收起']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Cancel01', ['取消选择这个模型']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Add01', ['选择这个模型']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Package01', ['从模型列表导入'], 'showModal = true'),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Cancel01', ['取消']),
    ('ui/pages/setting/SettingProviderDetailPage.kt', 'HugeIcons.Cancel01', ['取消删除']),
    ('ui/pages/setting/SettingProviderPage.kt', 'HugeIcons.DragDropHorizontal', ['拖动排序']),
    ('ui/pages/setting/SettingProviderPage.kt', 'HugeIcons.FileImport', ['导入'], 'showImportDialog = true'),
    ('ui/pages/setting/SettingSpeechPage.kt', 'HugeIcons.DragDropHorizontal', ['拖动排序']),
    ('ui/pages/setting/SettingSpeechPage.kt', 'HugeIcons.DragDropHorizontal', ['拖动排序']),
    ('ui/pages/setting/SettingTTSPage.kt', 'HugeIcons.DragDropHorizontal', ['拖动排序']),
    ('ui/pages/setting/SettingThemePage.kt', 'HugeIcons.Copy01', ['导出主题']),
    ('ui/pages/setting/SettingThemePage.kt', 'HugeIcons.Edit02', ['编辑主题']),
    ('ui/pages/setting/SettingThemePage.kt', 'HugeIcons.Delete02', ['删除主题']),
    ('ui/pages/setting/components/BalanceOption.kt', 'HugeIcons.ArrowUp01', ['展开或收起余额详情']),
    ('ui/pages/setting/components/BalanceOption.kt', 'HugeIcons.ArrowDown01', ['展开或收起余额详情']),
    ('ui/pages/setting/components/BalanceOption.kt', 'HugeIcons.Refresh03', ['恢复默认余额设置']),
    ('ui/pages/setting/components/ProviderConnectionTester.kt', 'HugeIcons.Connect', ['测试连接']),
]


def block_end(text, paren_pos):
    depth = 0
    i = paren_pos
    while i < len(text):
        if text[i] == '(':
            depth += 1
        elif text[i] == ')':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def icon_spans(text):
    '''返回所有 Icon(...) 调用的 (起始, 结束, 块文本)，跳过 IconButton 之类。'''
    out = []
    pos = 0
    while True:
        i = text.find('Icon(', pos)
        if i < 0:
            break
        head = text[max(0, i - 8):i]
        if head.endswith('Button') or head.endswith('Filled') or head.endswith('Tonal'):
            pos = i + 5
            continue
        p = i + 4
        end = block_end(text, p)
        if end < 0:
            break
        out.append((i, end, text[i:end + 1]))
        pos = end + 1
    return out


def has_null_desc(block):
    if NULL_DESC in block:
        return True
    if PLAIN_NULL in block:
        return True
    for l in block.split(NL):
        if l.strip() in ('null', 'null,'):
            return True
    return False


def set_desc(block, desc):
    if NULL_DESC in block:
        return block.replace(NULL_DESC, 'contentDescription = ' + QUOTE + desc + QUOTE, 1)
    if PLAIN_NULL in block:
        return block.replace(PLAIN_NULL, ', ' + QUOTE + desc + QUOTE, 1)
    parts = block.split(NL)
    for li, l in enumerate(parts):
        st = l.strip()
        if st in ('null', 'null,'):
            tail = ',' if st.endswith(',') else ''
            indent = l[:len(l) - len(l.lstrip())]
            parts[li] = indent + QUOTE + desc + QUOTE + tail
            break
    return NL.join(parts)


def main():
    cache = {}
    order = []
    for entry in TABLE:
        rel = entry[0]
        if rel not in cache:
            path = os.path.join(BASE, rel)
            cache[rel] = io.open(path, encoding='utf-8').read() if os.path.exists(path) else None
            order.append(rel)

    ok = 0
    fails = []
    for entry in TABLE:
        rel, icon, descs = entry[0], entry[1], entry[2]
        anchor = entry[3] if len(entry) > 3 else None
        text = cache.get(rel)
        if text is None:
            fails.append((rel, icon, 'file missing'))
            continue
        hits = [(a, b, blk) for (a, b, blk) in icon_spans(text)
                if icon in blk and has_null_desc(blk)
                and (not anchor or anchor in text[max(0, a - 500):a])]
        if not hits:
            fails.append((rel, icon, 'no Icon(' + icon + ') with null description'))
            continue
        a, b, blk = hits[0]
        newblk = set_desc(blk, descs[0])
        cache[rel] = text[:a] + newblk + text[b + 1:]
        ok += 1

    for rel in order:
        text = cache.get(rel)
        if text is None:
            continue
        io.open(os.path.join(BASE, rel), 'w', encoding='utf-8').write(text)
    print('a11y labels: %d 处已补描述, %d 处失败' % (ok, len(fails)))
    for f in fails:
        print('  FAIL %s  %s  %s' % f)
    print('RESULT: ' + ('OK' if not fails else 'PARTIAL'))


main()
