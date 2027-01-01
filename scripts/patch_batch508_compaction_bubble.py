#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''rh508: 后台压缩时的顶部小气泡。

用户诉求（原话）："如果我开始压缩一个上下文，要在聊天框顶部生成一个小气泡，
展示正在进行压缩，也就是在后台压缩，然后不能非常挡视野，但是又要看得到。"

做法：
1) 新状态源 CompactionActivityStore —— 按会话计数"正在压缩"，begin/end 配对，
   所以手动压缩和自动压缩（同一支 generateAndStoreCompaction）都能被看到。
2) 新组件 CompactionBubble —— 顶栏下方居中的胶囊，7dp 呼吸圆点 + 一行字 + 已生成
   字数；压完自己淡出。zIndex 保证浮在消息列表之上，但它不可点击，不吃手势。
3) ChatService.generateAndStoreCompaction 外面套 try/finally 做 begin/end。
4) ChatPage 在内容区里挂一次（外层 Box 只做居中，不抢手势）。
5) 三种语言各加两条文案；标记表加一条；whats_new 加一节。
'''

import io
import os
import sys

ROOT = os.getcwd()

STORE_PATH = 'app/src/main/java/me/rerere/rikkahub/data/ai/CompactionActivityStore.kt'
BUBBLE_PATH = 'app/src/main/java/me/rerere/rikkahub/ui/components/ai/CompactionBubble.kt'
SERVICE_PATH = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
PAGE_PATH = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'
MARKERS_PATH = 'scripts/verify_apk_markers.py'
WHATSNEW_PATH = 'app/src/main/assets/whats_new.md'
INDEX_PATH = 'scripts/README-batches.md'

NL = chr(10)

STORE_KT = '''package me.rerere.rikkahub.data.ai

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlin.uuid.Uuid

/**
 * rh508: 谁在做上下文压缩，做完了没有。
 *
 * [CompactionPreviewStore] 只有在压缩模型吐出第一个字之后才有内容，所以它不能回答
 * "压缩到底开始了没有"。这个 store 是计数器：begin 加一、end 减一，减到零就从表里
 * 拿掉。手动压缩和自动压缩都走 ChatService.generateAndStoreCompaction，两处都只有
 * 一个入口，所以一个计数器就够。
 */
object CompactionActivityStore {
    private val _running = MutableStateFlow<Map<Uuid, Int>>(emptyMap())
    val running: StateFlow<Map<Uuid, Int>> = _running.asStateFlow()

    fun begin(conversationId: Uuid) {
        _running.update { all ->
            all + (conversationId to (all[conversationId] ?: 0) + 1)
        }
    }

    fun end(conversationId: Uuid) {
        _running.update { all ->
            val left = (all[conversationId] ?: 0) - 1
            if (left <= 0) all - conversationId else all + (conversationId to left)
        }
    }

    fun isRunning(conversationId: Uuid): Boolean = running.value[conversationId] != null
}
'''

BUBBLE_KT = '''package me.rerere.rikkahub.ui.components.ai

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import me.rerere.rikkahub.R
import me.rerere.rikkahub.data.ai.CompactionActivityStore
import me.rerere.rikkahub.data.ai.CompactionPreviewStore
import kotlin.uuid.Uuid

/**
 * rh508: 顶栏下沿那个"正在后台压缩"的小胶囊。
 *
 * 三条硬约束，来自用户原话"不能非常挡视野，但是又要看得到"：
 * - 只占一行、高度约 30dp、最大宽度 260dp，居中，不铺满整行；
 * - 半透明底色 + 细描边，压在消息上面也不闷；
 * - 不可点击，不吃手势，滚动、点消息都照常。
 *
 * 有实时字数就跟在后面（来自 [CompactionPreviewStore]），一眼能看出它真的在动，
 * 而不是一个假的转圈。
 */
@Composable
fun CompactionBubble(
    conversationId: Uuid,
    modifier: Modifier = Modifier,
) {
    val running by CompactionActivityStore.running.collectAsState()
    val previews by CompactionPreviewStore.previews.collectAsState()
    val active = running[conversationId] != null
    val chars = remember(previews, conversationId) {
        previews[conversationId].orEmpty().values.sumOf { text -> text.length }
    }

    AnimatedVisibility(
        visible = active,
        enter = fadeIn(tween(160)) + slideInVertically(tween(160)) { height -> -height / 4 },
        exit = fadeOut(tween(220)) + slideOutVertically(tween(220)) { height -> -height / 4 },
        modifier = modifier,
    ) {
        val pulse = rememberInfiniteTransition(label = "rh508pulse")
        val dotAlpha by pulse.animateFloat(
            initialValue = 0.3f,
            targetValue = 1f,
            animationSpec = infiniteRepeatable(
                animation = tween(760),
                repeatMode = RepeatMode.Reverse,
            ),
            label = "rh508dot",
        )
        Surface(
            shape = RoundedCornerShape(50),
            color = MaterialTheme.colorScheme.surfaceContainerHighest.copy(alpha = 0.92f),
            shadowElevation = 3.dp,
            modifier = Modifier
                .widthIn(max = 260.dp)
                .border(
                    width = 0.5.dp,
                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.22f),
                    shape = RoundedCornerShape(50),
                )
                .testTag("rh508-compaction-bubble"),
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(7.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(7.dp)
                        .alpha(dotAlpha)
                        .background(MaterialTheme.colorScheme.primary, CircleShape),
                )
                Text(
                    text = stringResource(R.string.compaction_bubble_running),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (chars > 0) {
                    val short = if (chars >= 1000) {
                        (chars / 1000).toString() + "K"
                    } else {
                        chars.toString()
                    }
                    Text(
                        text = stringResource(R.string.compaction_bubble_chars, short),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                    )
                }
            }
        }
    }
}
'''

SERVICE_HEAD_OLD = '    ): ConversationCompaction = withTimeout(COMPACTION_TOTAL_TIMEOUT_MS) {'
SERVICE_HEAD_NEW = '''    ): ConversationCompaction {
        // rh508: 让顶栏那个小胶囊知道压缩真的开始了（第一个字之前也算）。
        me.rerere.rikkahub.data.ai.CompactionActivityStore.begin(conversation.id)
        try {
            return withTimeout(COMPACTION_TOTAL_TIMEOUT_MS) {'''

SERVICE_TAIL_OLD = '        conversationRepo.upsertCompaction(compaction)' + NL + '        compaction' + NL + '    }'
SERVICE_TAIL_NEW = '''        conversationRepo.upsertCompaction(compaction)
        compaction
            }
        } finally {
            me.rerere.rikkahub.data.ai.CompactionActivityStore.end(conversation.id)
        }
    }'''

PAGE_IMPORT_OLD = 'import androidx.compose.foundation.layout.fillMaxSize'
PAGE_IMPORT_NEW = ('import androidx.compose.foundation.layout.fillMaxSize' + NL +
                   'import androidx.compose.foundation.layout.padding // rh508' + NL +
                   'import androidx.compose.ui.Alignment // rh508' + NL +
                   'import androidx.compose.ui.zIndex // rh508')

PAGE_MOUNT_OLD = '        ) { innerPadding ->' + NL + '            ChatList('
PAGE_MOUNT_NEW = '''        ) { innerPadding ->
            // rh508: 后台压缩的小气泡。外层 Box 只做居中定位，没有任何手势修饰符，
            // 不抢滚动和点击；zIndex 把它抬到消息列表之上，位置就在顶栏下方。
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .zIndex(3f),
                contentAlignment = Alignment.TopCenter,
            ) {
                me.rerere.rikkahub.ui.components.ai.CompactionBubble(
                    conversationId = conversation.id,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
            ChatList('''

MARKERS_OLD = 'MARKERS = [' + NL
MARKERS_NEW = 'MARKERS = [' + NL + "    ('compaction bubble mounted', 'rh508-compaction-bubble'),"

WHATSNEW_OLD = '## 你可以试这三件事'
WHATSNEW_NEW = '''## 后台压缩

- 上下文在后台压缩时，顶栏下面会浮出一个小胶囊，写着“正在后台压缩上下文”，后面跟着已经写出来的字数；压完它自己消失。它只占一行、半透明、点它没反应，不挡你翻消息。
<!-- rh508 -->

## 你可以试这三件事'''

INDEX_OLD = '| 507 | `patch_batch507_title_edit_source.py` | rh507: 编辑标题时别把顶栏的占位名存进去。 |'
INDEX_NEW = INDEX_OLD + NL + '| 508 | `patch_batch508_compaction_bubble.py` | rh508: 后台压缩时顶栏下方浮出小胶囊，带实时字数。 |'

STRINGS = [
    (
        'app/src/main/res/values/strings.xml',
        '</resources>',
        '    <string name="compaction_bubble_running">' + 'Compacting context' + '</string>' + NL +
        '    <string name="compaction_bubble_chars" formatted="true">' + '%1$s chars' + '</string>' + NL +
        '</resources>',
    ),
    (
        'app/src/main/res/values-zh/strings.xml',
        '</resources>',
        '    <string name="compaction_bubble_running">' + '正在后台压缩上下文' + '</string>' + NL +
        '    <string name="compaction_bubble_chars" formatted="true">' + '%1$s 字已生成' + '</string>' + NL +
        '</resources>',
    ),
    (
        'app/src/main/res/values-zh-rTW/strings.xml',
        '</resources>',
        '    <string name="compaction_bubble_running">' + '正在背景壓縮上下文' + '</string>' + NL +
        '    <string name="compaction_bubble_chars" formatted="true">' + '%1$s 字已產生' + '</string>' + NL +
        '</resources>',
    ),
]


FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('::error title=rh508::' + msg)


def write_file(path, text):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    io.open(full, 'w', encoding='utf-8').write(text)
    print('rh508: wrote ' + path + ' (' + str(len(text)) + ' chars)')


def soft_replace(path, old, new, label):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        print('rh508: skip ' + label + ' (file absent)')
        return
    text = io.open(full, encoding='utf-8').read()
    if old not in text:
        print('rh508: skip ' + label + ' (anchor absent)')
        return
    io.open(full, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('rh508: patched ' + path + ' :: ' + label)

def replace_once(path, old, new, label):
    full = os.path.join(ROOT, path)
    if not os.path.exists(full):
        fail(label + ' missing file ' + path)
        return
    text = io.open(full, encoding='utf-8').read()
    count = text.count(old)
    if count != 1:
        fail(label + ' anchor count=' + str(count) + ' in ' + path)
    io.open(full, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('rh508: patched ' + path + ' :: ' + label)


def main():
    full = os.path.join(ROOT, PAGE_PATH)
    if not os.path.exists(full):
        fail('not a rikkahub tree: ' + ROOT)
        return
    if 'rh508' in io.open(full, encoding='utf-8').read():
        print('SKIP rh508 (already applied)')
        sys.exit(0)

    write_file(STORE_PATH, STORE_KT)
    write_file(BUBBLE_PATH, BUBBLE_KT)

    replace_once(SERVICE_PATH, SERVICE_HEAD_OLD, SERVICE_HEAD_NEW, 'service begin')
    replace_once(SERVICE_PATH, SERVICE_TAIL_OLD, SERVICE_TAIL_NEW, 'service end')
    replace_once(PAGE_PATH, PAGE_IMPORT_OLD, PAGE_IMPORT_NEW, 'page import')
    replace_once(PAGE_PATH, PAGE_MOUNT_OLD, PAGE_MOUNT_NEW, 'page mount')

    for path, old, new in STRINGS:
        replace_once(path, old, new, 'string ' + os.path.basename(os.path.dirname(path)))

    soft_replace(MARKERS_PATH, MARKERS_OLD, MARKERS_NEW, 'marker')
    soft_replace(WHATSNEW_PATH, WHATSNEW_OLD, WHATSNEW_NEW, 'whats new')
    soft_replace(INDEX_PATH, INDEX_OLD, INDEX_NEW, 'batch index')

    if FAILS:
        print('rh508: RESULT PARTIAL (' + str(len(FAILS)) + ' step(s) failed)')
    else:
        print('rh508: RESULT OK')


main()
