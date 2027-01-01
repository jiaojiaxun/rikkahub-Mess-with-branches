#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh518c: 合并准备阶段的宽容解码 + 确认页把"分支"和"不同对话"分开说 + 包内标记与更新说明。

承接 rh518a（BRANCH / UNRELATED 枚举由 a 定义）、rh518b（写库安全），CI 按 sort -V 顺序跑 c 最后。

零反斜杠：换行一律 chr(10)。重跑 SKIP。
"""

import io
import os
import sys

NL = chr(10)

TREE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/data/sync/merge')
UI = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup')
RESTORER = os.path.join(TREE, 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/BackupArchiveRestorer.kt')
DIALOG = os.path.join(UI, 'MergeConfirmDialog.kt')
VM = os.path.join(UI, 'BackupVM.kt')
MARKERS = os.path.join(TREE, 'scripts/verify_apk_markers.py')
BATCHES = os.path.join(TREE, 'scripts/README-batches.md')
WHATSNEW = os.path.join(TREE, 'app/src/main/assets/whats_new.md')

TAG = 'rh518c'

TOUCHED = [RESTORER, DIALOG, VM, MARKERS, BATCHES, WHATSNEW]


def fail(msg):
    print('::error title=' + TAG + '::' + msg)
    sys.exit(0)

def read(path):
    if not os.path.isfile(path):
        fail('file missing: ' + path)
    return io.open(path, encoding='utf-8').read()

def write(path, text):
    with io.open(path, 'w', encoding='utf-8', newline=chr(10)) as handle:
        handle.write(text)

def replace_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fail(tag + ' anchor count=' + str(n) + ' (expected 1)')
    return text.replace(old, new, 1)


# ----------------------------------------------------------------- 6. 设置解码容错

def patch_restorer(text):
    old = ('                        agentSettings = json.decodeFromString(' + NL +
           '                            SettingsJsonMigrator.migrate(rawOutput.toByteArray().toString(Charsets.UTF_8))' + NL +
           '                        )')
    new = ('                        // rh518: 与 restore 路径一致用宽容解码——一个下架的 provider 类型' + NL +
           '                        // 不该让整次"合并"在准备阶段就失败（数据库都还没开始扫）。' + NL +
           '                        agentSettings = SettingsBackupDecoder.decode(' + NL +
           '                            json,' + NL +
           '                            rawOutput.toByteArray().toString(Charsets.UTF_8),' + NL +
           '                        )')
    text = replace_once(text, old, new, 'restorer.agent.settings')

    old = ('                            val raw = rawOutput.toByteArray().toString(Charsets.UTF_8)' + NL +
           '                            importedSettings = json.decodeFromString(SettingsJsonMigrator.migrate(raw))')
    new = ('                            val raw = rawOutput.toByteArray().toString(Charsets.UTF_8)' + NL +
           '                            // rh518: 同上，宽容解码，失败则这次只合并对话与文件' + NL +
           '                            importedSettings = SettingsBackupDecoder.decode(json, raw)')
    return replace_once(text, old, new, 'restorer.settings')


# ----------------------------------------------------------------- 7. 确认页

def patch_dialog(text):
    old = '                val newOnly = plan.conversations.count { it.relation == ConversationMergeRelation.NEW }'
    new = ('                // rh518: 新对话 = 本地没有的；"与本地无关的对话"（UNRELATED 且本地没有同 id）' + NL +
           '                // 也是直接加入，它不是冲突，不该占一张需要拍板的卡片。' + NL +
           '                val newOnly = plan.conversations.count {' + NL +
           '                    it.relation == ConversationMergeRelation.NEW ||' + NL +
           '                        (it.relation == ConversationMergeRelation.UNRELATED && it.local == null)' + NL +
           '                }')
    text = replace_once(text, old, new, 'dialog.newonly')

    old = ('                    val diverged = plan.conversations.filter {' + NL +
           '                        it.relation == ConversationMergeRelation.DIVERGED' + NL +
           '                    }')
    new = ('                    // rh518: 需要拍板的只剩"同一条对话的不同分支"（以及旧计划的 DIVERGED）；' + NL +
           '                    // 无关对话不进来：本地有同 id 的默认"都保留"，本地没有的直接加入。' + NL +
           '                    val diverged = plan.conversations.filter {' + NL +
           '                        it.relation == ConversationMergeRelation.BRANCH ||' + NL +
           '                            it.relation == ConversationMergeRelation.DIVERGED ||' + NL +
           '                            (it.relation == ConversationMergeRelation.UNRELATED && it.local != null)' + NL +
           '                    }')
    text = replace_once(text, old, new, 'dialog.diverged')

    old = '                        item { SectionHeader("需要你来决定（${diverged.size} 个对话分叉）") }'
    new = '                        item { SectionHeader("需要你来决定（${diverged.size} 个：同一条对话的不同分支）") }'
    text = replace_once(text, old, new, 'dialog.header')

    old = ('        ConversationMergeRelation.VERSIONS_MODIFIED -> listOf(' + NL +
           '            ConversationMergeDecision.MERGE_VERSIONS to "合并版本",' + NL +
           '            ConversationMergeDecision.USE_BACKUP to "用备份",' + NL +
           '            ConversationMergeDecision.KEEP_LOCAL to "保留本地",' + NL +
           '            ConversationMergeDecision.KEEP_BOTH to "都保留",' + NL +
           '        )')
    new = ('        ConversationMergeRelation.VERSIONS_MODIFIED -> listOf(' + NL +
           '            ConversationMergeDecision.MERGE_VERSIONS to "合并版本",' + NL +
           '            ConversationMergeDecision.USE_BACKUP to "用备份",' + NL +
           '            ConversationMergeDecision.KEEP_LOCAL to "保留本地",' + NL +
           '            ConversationMergeDecision.KEEP_BOTH to "都保留",' + NL +
           '        )' + NL + NL +
           '        // rh518: 分支默认"都保留"；"只要一支"会丢另一支，所以放后面并写明。' + NL +
           '        ConversationMergeRelation.BRANCH -> listOf(' + NL +
           '            ConversationMergeDecision.KEEP_BOTH to "都保留",' + NL +
           '            ConversationMergeDecision.USE_BACKUP to "只要备份这支",' + NL +
           '            ConversationMergeDecision.KEEP_LOCAL to "只要本地这支",' + NL +
           '        )' + NL + NL +
           '        // rh518: 与本地无关的对话：本地没有就是"加入"，本地有同 id 才是"另存一份"。' + NL +
           '        ConversationMergeRelation.UNRELATED -> if (item.local == null) {' + NL +
           '            listOf(' + NL +
           '                ConversationMergeDecision.IMPORT to "加入",' + NL +
           '                ConversationMergeDecision.SKIP to "不加入",' + NL +
           '            )' + NL +
           '        } else {' + NL +
           '            listOf(' + NL +
           '                ConversationMergeDecision.KEEP_BOTH to "都保留",' + NL +
           '                ConversationMergeDecision.USE_BACKUP to "用备份",' + NL +
           '                ConversationMergeDecision.KEEP_LOCAL to "保留本地",' + NL +
           '            )' + NL +
           '        }')
    text = replace_once(text, old, new, 'dialog.chips')

    old = ('    ConversationMergeRelation.VERSIONS_MODIFIED -> "版本变化"' + NL +
           '    ConversationMergeRelation.DIVERGED -> "已分叉"')
    new = ('    ConversationMergeRelation.VERSIONS_MODIFIED -> "版本变化"' + NL +
           '    // rh518: "分支"和"不同对话"必须分开说，用户才知道该不该都留' + NL +
           '    ConversationMergeRelation.BRANCH -> "同一对话的两个分支"' + NL +
           '    ConversationMergeRelation.UNRELATED -> "不同对话"' + NL +
           '    ConversationMergeRelation.DIVERGED -> "已分叉"')
    text = replace_once(text, old, new, 'dialog.label')

    # 7.5 活字符串进包（给 verify_apk_markers 当证据）
    old = ('    Card(modifier = Modifier.fillMaxWidth()) {' + NL + '        Column(' + NL + '            modifier = Modifier.padding(12.dp),' + NL +
           '            verticalArrangement = Arrangement.spacedBy(8.dp),' + NL)
    new = ('    Card(modifier = Modifier.fillMaxWidth().testTag("rh518-merge-branch")) {' + NL +
           '        Column(' + NL +
           '            modifier = Modifier.padding(12.dp),' + NL +
           '            verticalArrangement = Arrangement.spacedBy(8.dp),' + NL)
    text = replace_once(text, old, new, 'dialog.testtag')

    old = 'import androidx.compose.ui.Modifier' + NL
    new = ('import androidx.compose.ui.Modifier' + NL +
           'import androidx.compose.ui.platform.testTag' + NL)
    return replace_once(text, old, new, 'dialog.import')


# ----------------------------------------------------------------- 8. 批量按钮

def patch_vm(text):
    old = ('            val d = when (item.relation) {' + NL +
           '                ConversationMergeRelation.NEW -> ConversationMergeDecision.IMPORT' + NL +
           '                ConversationMergeRelation.SAME -> ConversationMergeDecision.KEEP_LOCAL' + NL +
           '                else -> ConversationMergeDecision.USE_BACKUP' + NL +
           '            }')
    new = ('            // rh518: "分支"和"无关对话"不能被"全部用备份"一键抹掉：' + NL +
           '            // 分支 -> 都保留；无关 -> 加入（本地有同 id 才另存）。只有单向可覆盖的才用备份。' + NL +
           '            val d = when (item.relation) {' + NL +
           '                ConversationMergeRelation.NEW -> ConversationMergeDecision.IMPORT' + NL +
           '                ConversationMergeRelation.SAME -> ConversationMergeDecision.KEEP_LOCAL' + NL +
           '                ConversationMergeRelation.BRANCH -> ConversationMergeDecision.KEEP_BOTH' + NL +
           '                ConversationMergeRelation.UNRELATED ->' + NL +
           '                    if (item.local == null) ConversationMergeDecision.IMPORT else ConversationMergeDecision.KEEP_BOTH' + NL +
           '                else -> ConversationMergeDecision.USE_BACKUP' + NL +
           '            }')
    return replace_once(text, old, new, 'vm.bulk')


# ----------------------------------------------------------------- 9. 包内标记

def patch_markers(text):
    # 锚点必须是列表头。早先钉在"某一条已存在条目 + 右方括号"上，结果每来一个
    # 新批次往列表尾追加标记，这个锚点就失配一次，补丁正文也就一次都写不进去。
    if 'rh518-merge-branch' in text:
        return text
    old = 'MARKERS = [' + NL
    new = ('MARKERS = [' + NL +
           "    # rh518: 备份合并把分支与无关对话分开处理（testTag 是活字符串，能进 dex）" + NL +
           "    ('merge branch semantics', 'rh518-merge-branch')," + NL)
    return replace_once(text, old, new, 'markers.entry')


def patch_docs(batches, whats_new):
    if 'patch_batch518a_merge_relation.py' not in batches:
        line = ('| 518 | `patch_batch518a_merge_relation.py` / `patch_batch518b_merge_applier.py` / ' +
                '`patch_batch518c_merge_ui.py` | ' +
                'rh518: 备份合并分三种关系——相同不写库、不同当新对话加入、分支两边都留。 |' + NL)
        if not batches.endswith(NL):
            batches = batches + NL
        batches = batches + line
    if '<!-- rh518 -->' not in whats_new:
        section = (NL + '## 备份合并' + NL + NL +
                   '- 以前合并备份，"两边内容完全不一样"和"同一条对话聊出两个分支"被当成一回事，' + NL +
                   '  默认都拿备份覆盖，本地多聊出来的那半截会被删掉。' + NL +
                   '- 现在分开处理：内容一模一样的不写库；完全不同的当成新对话加进来；' + NL +
                   '  同一条对话的两个分支两边都留着（标题带 +1），删不删由你决定。' + NL +
                   '- 顺手补回合并时丢的三样：会话配置、子对话归属、某条对话自己的短期记忆。' + NL +
                   '<!-- rh518 -->' + NL + NL)
        anchor = '## 你可以试这三件事'
        if anchor in whats_new:
            whats_new = replace_once(whats_new, anchor, section + anchor, 'docs.whatsnew')
        else:
            whats_new = whats_new + section
    return batches, whats_new


def main():
    texts = {}
    for path in TOUCHED:
        texts[path] = read(path)

    if 'rh518' in texts[DIALOG]:
        print('SKIP rh518c (already applied)')
        sys.exit(0)

    # 每改完一个文件就落盘。原来写的是"五个都成功才统一写盘"，于是包内标记
    # 那一处锚点一旦失配，前面已经算好的确认页与批量按钮就被整段丢弃，
    # CI 上表现为"只有一条 ::error，界面一个字没变"。
    texts[RESTORER] = patch_restorer(texts[RESTORER])
    write(RESTORER, texts[RESTORER])
    texts[DIALOG] = patch_dialog(texts[DIALOG])
    write(DIALOG, texts[DIALOG])
    texts[VM] = patch_vm(texts[VM])
    write(VM, texts[VM])
    texts[MARKERS] = patch_markers(texts[MARKERS])
    write(MARKERS, texts[MARKERS])
    done_batches, done_whats = patch_docs(texts[BATCHES], texts[WHATSNEW])
    write(BATCHES, done_batches)
    write(WHATSNEW, done_whats)

    print('RESULT:OK rh518c applied')
    print('  restorer -> tolerant settings decode')
    print('  ui       -> branch label + decision chips + bulk button')
    print('  markers  -> rh518-merge-branch')
    print('  docs     -> batches index + whats_new')


if __name__ == '__main__':
    main()
