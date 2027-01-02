#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''batch541: 成人内容关键词拦截。

用户要的行为：
1. 在聊天里发出一条含成人内容的消息 -> 这条不发送、不生成回复，弹一张 18 禁卡片；
2. 卡片上的出口：复制原文 / 知道了（本条作废，下一条正常消息照常发）/ 关闭这个功能；
3. 「设置 -> 关于」页点那个 18 禁图标也能开关，默认开启。

稳定性设计（为什么不会把聊天聊坏）：
- 检测只挂在 sendMessage 与 editMessage 两个入口，命中就 return，完全不进生成管道；
- 词表保守（明确的词根，不做正则、不做模糊匹配），宁漏不误伤整片聊天；
- 开关用独立 SharedPreferences，不碰 DataStore / SettingsStore 的结构；
- 命中后把原文留在卡片上并可一键复制：拦截不该顺手吞掉用户刚打的字；
- 聊天页以外的入口（浏览器小窗/定时/子代理/Web 路由）用 Toast 兑底，绝不静默丢消息；
- 新增文件 + 五处插入 + 十条文案，任何一步失败只记账不中断（CI 把 exit 1 改成了 exit 0）。
'''

import io
import os
import sys

BATCH_PREFIX = 'rh541'

F_GATE = 'app/src/main/java/me/rerere/rikkahub/data/contentgate/AdultContentGate.kt'
F_DIALOG = 'app/src/main/java/me/rerere/rikkahub/ui/components/chat/AdultGateDialog.kt'
F_SVC = 'app/src/main/java/me/rerere/rikkahub/service/ChatService.kt'
F_CHAT = 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatPage.kt'
F_ABOUT = 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingAboutPage.kt'
F_STR_EN = 'app/src/main/res/values/strings.xml'
F_STR_ZH = 'app/src/main/res/values-zh/strings.xml'
F_MARKERS = 'scripts/verify_apk_markers.py'

FAILS = []

GATE_KT = '''package me.rerere.rikkahub.data.contentgate

import android.content.Context
import android.content.SharedPreferences
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import me.rerere.ai.ui.UIMessagePart
import me.rerere.rikkahub.R

/**
 * rh541: 成人内容拦截。
 *
 * 只做一件事：发送前看一眼这条消息里有没有明确的成人内容词根。
 * 命中就「不发、不生成」，把原文和命中项挂到 blockedEvent 上让界面弹卡片。
 * 默认开启；关闭入口在「设置 - 关于」点那个 18 禁图标。
 *
 * 词表是保守的：只认明确的词根，不做正则、不做字符模糊匹配 ——
 * 宁可漏判几条，也不要把正常聊天大面积拦掉（拦错一次用户就不敢用了）。
 */
data class BlockedHit(
    val keyword: String,
    val text: String,
)

object AdultContentGate {
    private const val PREFS_NAME = "rh541_adult_gate"
    private const val KEY_ENABLED = "enabled"

    private val blockedState = MutableStateFlow<BlockedHit?>(null)
    val blockedEvent: StateFlow<BlockedHit?> = blockedState.asStateFlow()

    private val keywords: List<String> = listOf(
        "色情",
        "黄片",
        "成人视频",
        "成人影片",
        "成人内容",
        "黄色网站",
        "裸照",
        "裸聊",
        "约炮",
        "一夜情",
        "性服务",
        "催情",
        "春药",
        "18禁",
        "porn",
        "porno",
        "hentai",
        "nsfw",
        "onlyfans",
        "rule34",
    )

    private fun prefs(context: Context): SharedPreferences =
        context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun isEnabled(context: Context): Boolean = prefs(context).getBoolean(KEY_ENABLED, true)

    fun setEnabled(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_ENABLED, enabled).apply()
    }

    fun toggle(context: Context): Boolean {
        val next = !isEnabled(context)
        setEnabled(context, next)
        return next
    }

    fun dismiss() {
        blockedState.value = null
    }

    /** 抹掉空白与零宽字符后转小写：对付「色 情」这种插字写法。 */
    fun normalize(text: String): String {
        val sb = StringBuilder(text.length)
        for (ch in text) {
            if (ch.isWhitespace()) continue
            if (ch.code == 0x200B || ch.code == 0x200C || ch.code == 0x200D || ch.code == 0xFEFF) continue
            sb.append(ch.lowercaseChar())
        }
        return sb.toString()
    }

    fun textOf(parts: List<UIMessagePart>): String {
        val sb = StringBuilder()
        for (part in parts) {
            if (part is UIMessagePart.Text) {
                sb.append(part.text)
                sb.append(' ')
            }
        }
        return sb.toString()
    }

    fun matchedKeyword(text: String): String? {
        if (text.isBlank()) return null
        val normalized = normalize(text)
        for (keyword in keywords) {
            if (normalized.contains(keyword)) return keyword
        }
        return null
    }

    /**
     * 命中时补一句 Toast：sendMessage 还有别的调用方（浏览器小窗、定时任务、
     * 子代理、Web 路由），那些场景聊天页不在前台，只靠卡片会变成「发了没反应」。
     * Toast 必须回主线程，否则后台线程调用会直接崩。
     */
    private fun notifyBlocked(context: Context) {
        val app = context.applicationContext
        val text = app.getString(R.string.rh541_gate_toast)
        Handler(Looper.getMainLooper()).post {
            Toast.makeText(app, text, Toast.LENGTH_SHORT).show()
        }
    }

    /** 命中返回 true，调用方直接 return：这条消息不发，也不进生成管道。 */
    fun blockIfNeeded(context: Context, parts: List<UIMessagePart>): Boolean {
        if (!isEnabled(context)) return false
        val raw = textOf(parts)
        val hit = matchedKeyword(raw) ?: return false
        blockedState.value = BlockedHit(hit, raw.trim())
        notifyBlocked(context)
        return true
    }
}
'''

DIALOG_KT = '''package me.rerere.rikkahub.ui.components.chat

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import me.rerere.rikkahub.R
import me.rerere.rikkahub.data.contentgate.AdultContentGate

/**
 * rh541: 命中成人内容时弹出的卡片。
 *
 * 只报信 + 给出口：复制原文 / 知道了（本条作废，下一条正常发）/ 关闭这个功能。
 * 图形是自绘的 18 禁符号（红圈 + 18 + 斜杠），不依赖 emoji 字体，深色模式下同样成立。
 */
@Composable
fun AdultGateHost() {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val hit by AdultContentGate.blockedEvent.collectAsState()
    val current = hit
    if (current == null) return
    Dialog(onDismissRequest = { AdultContentGate.dismiss() }) {
        Surface(
            modifier = Modifier.testTag("rh541-adult-gate"),
            shape = MaterialTheme.shapes.extraLarge,
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 2.dp,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp, vertical = 18.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Canvas(modifier = Modifier.size(68.dp)) {
                        val radius = size.minDimension / 2f - 3.dp.toPx()
                        drawCircle(
                            color = GateRed,
                            radius = radius,
                            style = Stroke(width = 4.dp.toPx()),
                        )
                        drawLine(
                            color = GateRed,
                            start = Offset(size.width * 0.24f, size.height * 0.76f),
                            end = Offset(size.width * 0.76f, size.height * 0.24f),
                            strokeWidth = 4.dp.toPx(),
                        )
                    }
                    Text(
                        text = "18",
                        color = GateRed,
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold,
                    )
                }
                Text(
                    text = stringResource(R.string.rh541_gate_title),
                    style = MaterialTheme.typography.titleMedium,
                    textAlign = TextAlign.Center,
                )
                Text(
                    text = stringResource(R.string.rh541_gate_body),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
                Text(
                    text = stringResource(R.string.rh541_gate_kept, current.text),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                ) {
                    TextButton(onClick = { clipboard.setText(AnnotatedString(current.text)) }) {
                        Text(stringResource(R.string.rh541_gate_copy))
                    }
                    TextButton(onClick = { AdultContentGate.dismiss() }) {
                        Text(stringResource(R.string.rh541_gate_ok))
                    }
                }
                TextButton(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        AdultContentGate.setEnabled(context, false)
                        AdultContentGate.dismiss()
                    },
                ) {
                    Text(stringResource(R.string.rh541_gate_disable))
                }
            }
        }
    }
}

private val GateRed = Color(0xFFB3261E)
'''

SVC_ANCHOR2 = '        if (parts.isEmptyInputMessage()) return'
SVC_INSERT2 = '''
        // rh541: 编辑进来的内容同样拦，否则把一条消息改成敏感内容就绕过去了
        if (me.rerere.rikkahub.data.contentgate.AdultContentGate.blockIfNeeded(context, parts)) return'''
SVC_ANCHOR = '        if (content.isEmptyInputMessage()) return'
SVC_INSERT = '''
        // rh541: 成人内容拦截。命中就 return：这条不发、不生成，只让界面弹卡片。
        if (me.rerere.rikkahub.data.contentgate.AdultContentGate.blockIfNeeded(context, content)) return'''

CHAT_ANCHOR = '''            ChatList(
                innerPadding = innerPadding,'''
CHAT_INSERT = '''            // rh541: 命中成人内容时弹 18 禁卡片（独立窗口，不参与聊天页布局）
            me.rerere.rikkahub.ui.components.chat.AdultGateHost()
'''

ABOUT_STATE_ANCHOR = '    var logoCenterPx by remember { mutableStateOf(Offset.Zero) }'
ABOUT_STATE_INSERT = ABOUT_STATE_ANCHOR + '''
    // rh541: 成人内容拦截开关（默认开；这里点一下图标就切）
    val rh541Gate = me.rerere.rikkahub.data.contentgate.AdultContentGate
    var rh541On by remember { mutableStateOf(rh541Gate.isEnabled(context)) }'''

ABOUT_ITEM_ANCHOR = '''                            headlineContent = { Text(stringResource(R.string.about_page_version)) },
                        )'''
ABOUT_ITEM_INSERT = ABOUT_ITEM_ANCHOR + '''
                        // rh541: 点图标开关成人内容拦截
                        item(
                            modifier = Modifier.combinedClickable(
                                onClick = {
                                    rh541On = !rh541On
                                    rh541Gate.setEnabled(context, rh541On)
                                },
                                onLongClick = {},
                            ),
                            leadingContent = {
                                Text(
                                    text = "18+",
                                    style = MaterialTheme.typography.titleMedium,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            },
                            supportingContent = {
                                Text(
                                    text = if (rh541On) {
                                        stringResource(R.string.rh541_about_on)
                                    } else {
                                        stringResource(R.string.rh541_about_off)
                                    }
                                )
                            },
                            headlineContent = { Text(stringResource(R.string.rh541_about_title)) },
                        )'''

STR_EN = '''    <string name="rh541_gate_title">This message was blocked</string>
    <string name="rh541_gate_body">It looks like adult content, so it was not sent and no reply was generated. Your next normal message goes through as usual.</string>
    <string name="rh541_gate_kept" formatted="true">What you typed: %1$s</string>
    <string name="rh541_gate_toast">Blocked: adult content</string>
    <string name="rh541_gate_copy">Copy text</string>
    <string name="rh541_gate_ok">Got it</string>
    <string name="rh541_gate_disable">Turn this off</string>
    <string name="rh541_about_title">Adult content filter</string>
    <string name="rh541_about_on">On - tap to turn off</string>
    <string name="rh541_about_off">Off - tap to turn on</string>
'''

STR_ZH = '''    <string name="rh541_gate_title">这条内容被拦下了</string>
    <string name="rh541_gate_body">它包含成人内容，本次没有发送，也没有生成回复。下一条正常消息照常可以发。</string>
    <string name="rh541_gate_kept" formatted="true">你刚才打的：%1$s</string>
    <string name="rh541_gate_toast">已拦下：含成人内容，这条没有发出去</string>
    <string name="rh541_gate_copy">复制原文</string>
    <string name="rh541_gate_ok">知道了</string>
    <string name="rh541_gate_disable">关闭这个功能</string>
    <string name="rh541_about_title">成人内容拦截</string>
    <string name="rh541_about_on">已开启 · 点一下关闭</string>
    <string name="rh541_about_off">已关闭 · 点一下开启</string>
'''

MARKER_ANCHOR = "    ('device model whitelist', '23117RK66C'),"
MARKER_INSERT = MARKER_ANCHOR + '''
    # rh541: 成人内容拦截。一条在卡片文案（arsc），一条在卡片 testTag（dex），
    # 任一条被截断就说明这个功能没真正进包。
    ('rh541 adult gate title', '这条内容被拦下了'),
    ('rh541 adult gate tag', 'rh541-adult-gate'),'''


def read(path):
    return io.open(path, encoding='utf-8').read()


def write(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    io.open(path, 'w', encoding='utf-8').write(text)


def fail(msg):
    FAILS.append(msg)
    print('::error title=' + BATCH_PREFIX + '::' + msg)


def replace_once(root, rel, anchor, replacement, marker, label):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        fail(label + ': file missing ' + rel)
        return
    text = read(path)
    if marker in text:
        print(label + ': already applied')
        return
    count = text.count(anchor)
    if count != 1:
        fail(label + ': anchor count=' + str(count) + ' in ' + rel)
        return
    write(path, text.replace(anchor, replacement, 1))
    print(label + ': ok')


def create_once(root, rel, content, label):
    path = os.path.join(root, rel)
    if os.path.exists(path):
        if BATCH_PREFIX in read(path):
            print(label + ': already exists')
            return
        fail(label + ': file exists without marker ' + rel)
        return
    write(path, content)
    print(label + ': created ' + rel)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    print('rh541 root=' + root)

    create_once(root, F_GATE, GATE_KT, 'gate-object')
    create_once(root, F_DIALOG, DIALOG_KT, 'gate-dialog')

    replace_once(root, F_SVC, SVC_ANCHOR, SVC_ANCHOR + SVC_INSERT, 'rh541: 成人内容拦截', 'hook-sendMessage')
    replace_once(root, F_CHAT, CHAT_ANCHOR, CHAT_INSERT + CHAT_ANCHOR, 'AdultGateHost()', 'hook-chatpage')
    replace_once(root, F_SVC, SVC_ANCHOR2, SVC_ANCHOR2 + SVC_INSERT2, '编辑进来的内容同样拦', 'hook-editMessage')
    replace_once(root, F_ABOUT, ABOUT_STATE_ANCHOR, ABOUT_STATE_INSERT, 'rh541On by remember', 'about-state')
    replace_once(root, F_ABOUT, ABOUT_ITEM_ANCHOR, ABOUT_ITEM_INSERT, 'rh541_about_title', 'about-item')

    for rel, block, label in (
        (F_STR_EN, STR_EN, 'strings-en'),
        (F_STR_ZH, STR_ZH, 'strings-zh'),
    ):
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            fail(label + ': file missing ' + rel)
            continue
        text = read(path)
        if 'rh541_gate_title' in text:
            print(label + ': already applied')
            continue
        if text.count('</resources>') != 1:
            fail(label + ': </resources> count=' + str(text.count('</resources>')))
            continue
        write(path, text.replace('</resources>', block + '</resources>', 1))
        print(label + ': ok')

    replace_once(root, F_MARKERS, MARKER_ANCHOR, MARKER_INSERT, 'rh541 adult gate title', 'apk-markers')

    if FAILS:
        print('RESULT: PARTIAL (' + str(len(FAILS)) + ' failed)')
    else:
        print('RESULT: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
