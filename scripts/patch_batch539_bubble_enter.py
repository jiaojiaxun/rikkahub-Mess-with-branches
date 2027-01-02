# -*- coding: utf-8 -*-
# rh539: 新消息气泡入场动画（过冲回弹 0.86 -> 1.03 -> 1.00 / 360ms，底部锚点）。
# 只在本条消息“第一次出现”时播；打开会话、来回滚动历史都不重播。
# 纯增量：不改任何既有分支，旧构建读到的代码路径不受影响。
# v5: 两个标记改成“运行时一定会用到的字符串”（Log.d 的参数）。
# 原因：const val 的字符串当 remember 的常量 key 时，会被 Compose 编译器当成
# 常量 key 直接折掉，R8 顺手把字面量也删了——上次包里就是因此两个标记全落空。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
TARGET = os.path.join(
    ROOT, "app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatList.kt"
)
VERIFY = os.path.join(ROOT, "scripts/verify_apk_markers.py")


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def insert_after_line(lines, index, block):
    return lines[: index + 1] + block + lines[index + 1 :]


HELPER = [
    "",
    "// rhBubbleEnter539: 新消息气泡入场，参数对应预览页里选中的「过冲回弹」——",
    "// 起始 0.86、中间 1.03 过冲、360ms 落回 1.00，并从气泡底边那一侧长出来。",
    "// 只在「这一条第一次出现」时播一次；打开会话、上下滚回历史都不重播：",
    "// 每个会话保存一份上一次的条目 id 基准，只有基准里没有的才算新来的。",
    "// 首次见到某个会话时只建基准、不播放，所以打开会话不会整屏一起弹（新会话也适用：",
    "// 空会话先建空基准，你发出的第一条仍然是「新来的」）。",
    "private object RhBubbleEntered {",
    '    const val TAG539 = "rhBubbleEnter539"',
    '    const val TAG539_SYNC = "rhBubbleEnter539-sync"',
    "    private val lock = Any()",
    "    private val known = java.util.LinkedHashMap<String, Set<String>>()",
    "    private val pending = java.util.LinkedHashSet<String>()",
    "",
    "    fun sync(conversationId: String, ids: List<String>) {",
    "        synchronized(lock) {",
    "            pending.clear()",
    "            val previous = known[conversationId]",
    "            if (previous == null) {",
    '                android.util.Log.d(TAG539, TAG539_SYNC + " " + conversationId)',
    "                known[conversationId] = ids.toHashSet()",
    "                return",
    "            }",
    "            for (id in ids) {",
    "                if (!previous.contains(id)) pending.add(id)",
    "            }",
    "            known[conversationId] = ids.toHashSet()",
    "            if (known.size > 12) {",
    "                val iterator = known.keys.iterator()",
    "                while (known.size > 12 && iterator.hasNext()) {",
    "                    val key = iterator.next()",
    "                    if (key != conversationId) iterator.remove()",
    "                }",
    "            }",
    "        }",
    "    }",
    "",
    "    fun consume(id: String): Boolean = synchronized(lock) { pending.remove(id) }",
    "}",
    "",
    "@Composable",
    "private fun Modifier.rhBubbleEnter(id: String, mine: Boolean): Modifier {",
    "    val animateIn = remember(id, RhBubbleEntered.TAG539) { RhBubbleEntered.consume(id) }",
    "    val enterScale = remember(id) { Animatable(if (animateIn) 0.86f else 1f) }",
    "    if (animateIn) {",
    "        LaunchedEffect(id) {",
    '            android.util.Log.d(RhBubbleEntered.TAG539, RhBubbleEntered.TAG539 + " play " + id)',
    "            enterScale.animateTo(",
    "                targetValue = 1f,",
    "                animationSpec = keyframes {",
    "                    durationMillis = 360",
    "                    0.86f at 0",
    "                    1.03f at 232",
    "                    1f at 360",
    "                },",
    "            )",
    "        }",
    "    }",
    "    return this.graphicsLayer {",
    "        val current = enterScale.value",
    "        val progress = ((current - 0.86f) / 0.14f).coerceIn(0f, 1f)",
    "        scaleX = current",
    "        scaleY = current",
    "        alpha = progress",
    "        translationY = (1f - progress) * 8.dp.toPx()",
    "        transformOrigin = TransformOrigin(if (mine) 1f else 0f, 1f)",
    "    }",
    "}",
]

SYNC_CALL = [
    "    // rhBubbleEnter539: 条目数量变化时同步一次基准，只有新出现的 id 会被标成待播放。",
    "    remember(conversation.id, displayGroups.size, RhBubbleEntered.TAG539_SYNC) {",
    "        RhBubbleEntered.sync(conversation.id.toString(), displayGroups.map { it.id.toString() })",
    "    }",
]


def main():
    if not os.path.exists(TARGET):
        print("rh539: ChatList.kt 没找到，跳过")
        return 0

    lines = read(TARGET).split(NL)
    joined = NL.join(lines)

    # 幂等：已经打过就什么都不做
    if "rhBubbleEnter539" in joined:
        print("rh539: 已经打过，跳过")
        return 0

    # ---------- 1) 补 import ----------
    anchor = -1
    for i, line in enumerate(lines):
        if line.strip() == "import androidx.compose.animation.core.tween":
            anchor = i
            break
    if anchor < 0:
        print("rh539: tween import 锚点没命中，跳过")
        return 0
    lines = insert_after_line(
        lines,
        anchor,
        [
            "import androidx.compose.animation.core.Animatable",
            "import androidx.compose.animation.core.keyframes",
            "import androidx.compose.ui.graphics.TransformOrigin",
            "import androidx.compose.ui.graphics.graphicsLayer",
        ],
    )

    # ---------- 2) 工具对象 + 修饰符 ----------
    anchor2 = -1
    for i, line in enumerate(lines):
        if line.startswith("private const val ScrollBottomKey ="):
            anchor2 = i
            break
    if anchor2 < 0:
        print("rh539: ScrollBottomKey 锚点没命中，跳过")
        return 0
    lines = insert_after_line(lines, anchor2, HELPER)

    # ---------- 3) 条目数量变化时同步基准 ----------
    anchor3 = -1
    for i, line in enumerate(lines):
        if "val displayGroups = remember(conversation.messageNodes)" in line:
            anchor3 = i
            break
    if anchor3 < 0:
        print("rh539: displayGroups 锚点没命中，跳过")
        return 0
    end = anchor3
    while end + 1 < len(lines) and lines[end + 1].strip() != "}":
        end += 1
    # 插在 remember 代码块闭合花括号之后，别插进闭包体内
    lines = insert_after_line(lines, end + 1, SYNC_CALL)

    # ---------- 4) 把修饰符挂到消息条目上 ----------
    old_col = "Column(modifier = Modifier.animateItem(fadeInSpec = tween(220), fadeOutSpec = tween(220))) {"
    new_col = (
        "Column(modifier = Modifier.animateItem(fadeInSpec = tween(220), fadeOutSpec = tween(220))"
        ".rhBubbleEnter(group.id.toString(), node.currentMessage.role == me.rerere.ai.core.MessageRole.USER)) {"
    )
    hit = 0
    for i, line in enumerate(lines):
        if old_col in line and "rhBubbleEnter" not in line:
            lines[i] = line.replace(old_col, new_col)
            hit += 1
    if hit == 0:
        print("rh539: 消息条目 Column 锚点没命中，跳过挂载")
        return 0

    write(TARGET, NL.join(lines))
    print("rh539: ChatList.kt 已打补丁（挂载点 %d 处）" % hit)

    # ---------- 5) 追加验包标记 ----------
    if os.path.exists(VERIFY):
        vtext = read(VERIFY)
        if "rhBubbleEnter539" not in vtext:
            vlines = vtext.split(NL)
            start = -1
            for i, line in enumerate(vlines):
                if line.startswith("MARKERS = ["):
                    start = i
                    break
            if start >= 0:
                end = start
                while end + 1 < len(vlines) and vlines[end].strip() != "]":
                    end += 1
                marker = [
                    "    # rh539: 气泡入场动画（Log.d 的 tag/参数是运行时真实使用的字符串，剥不掉）",
                    "    ('bubble enter overshoot', 'rhBubbleEnter539'),",
                    "    ('bubble enter baseline sync', 'rhBubbleEnter539-sync'),",
                ]
                vlines = vlines[:end] + marker + vlines[end:]
                write(VERIFY, NL.join(vlines))
                print("rh539: 验包标记已追加")
    return 0


if __name__ == "__main__":
    sys.exit(main())
