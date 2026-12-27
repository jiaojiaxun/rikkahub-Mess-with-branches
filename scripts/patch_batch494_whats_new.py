#!/usr/bin/env python3
# rh494: 首次启动弹一次"更新说明"，关掉后不再出现。
#  内容随包内置在 assets/whats_new.md，不在 dex 里，改文案不用动代码；
#  "看过"用 SharedPreferences 一个布尔记住，只在第一次打开时读一次资源。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET = "app/src/main/assets/whats_new.md"
DIALOG = "app/src/main/java/me/rerere/rikkahub/ui/components/ui/WhatsNewDialog.kt"
ACT = "app/src/main/java/me/rerere/rikkahub/RouteActivity.kt"

CONTENT = """# 这个版本更新了什么

## 聊天

- 换助手不再另起一个空对话，当前这段对话会跟着走，底部提示"当前对话保留"。
- 生成出来的图片改成整幅铺在气泡里：单张图铺满宽度、圆角，左下角有下载按钮，点图能看大图。多张图才退回横排缩略图。
- 抽屉里"没有对话"那行字以前几乎看不清，现在颜色正常。

## 自动记录和同步助手

- 你在应用里做的操作会在后台被记一行：改设置、开关权限、换主题、发消息、重命名或删除会话、增删 AI 服务商、开关 MCP 服务、开关浏览器工具、换聊天皮肤、授权文件夹。
- 每半小时自动打包一次，把这段时间还没上传的记录打成几 KB 的小文件，传到 WebDAV 的 ops 目录。只含时间、类型、一句话描述，不含密钥、不含完整路径、不含对话内容。
- 应用被关掉也不丢：下次打开会先对时间，超时就立刻补传。
- 备份页多了"同步助手"面板：这一轮从什么时候开始、还剩几条没传、上次传到哪个文件，每条记录后面有已传或待传标记，也有"立即同步"按钮。

## 权限和开关说得清

- 打开或关闭了哪个开关会单独记一条，不再笼统写成"修改了应用设置"。
- MCP 服务、助手级开关、工作区工具授权、AI 服务商增删、会话重命名和删除，都记到具体名字。

## 工作区

- 写文件的"免确认"范围不会再被路径糊弄：用 ../.. 拐出去会被直接拒绝，而不是悄悄跳过审批。
- 删工作区前会先把它开着的终端关掉，不会再出现删不掉、进程还留着的情况。
- 删工作区不会再把助手弄成"哑巴"：解绑一定执行。
- 重命名、新建、删除工作区失败会弹出原因，不再"点一下什么都没发生"。
- 远程工作区里"不覆盖"的移动操作以前其实会覆盖，现在会拦住并提示目标已存在。
- 存储卷的"已授权"标记以前对内置存储永远显示未授权，现在按实际授权判断。

## 备份与恢复

- 备份包仍然只带最基本的东西，体积小；操作记录单独走那个几 KB 的小包。
- 恢复备份到新手机后，原来那些文件夹授权在本机不存在，会记成"在本机已失效"，不再误报成你撤销了授权。

## 这台手机

- 滚动时保持高刷新率、电池优化白名单快捷入口、抽屉里的设备说明，只对已验证的机型开放，换别的手机不会有。

## 稳定性

- 每次出包都会核对安装包里到底有没有这些功能，逐条检查，这次全部通过。
- 包体仍然只带一种 CPU 架构、约 48 MB。

## 你可以试这三件事

1. 让助手画一张图，看是不是整幅铺在气泡里、左下角按钮能不能存到相册。
2. 改一个开关，等半小时去 WebDAV 的 ops 目录看有没有新的小文件，或者直接点"立即同步"。
3. 开着终端去删这个工作区，现在应该能删掉，不会报目录被占用。
"""

KOTLIN = '''package me.rerere.rikkahub.ui.components.ui

import android.content.Context
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

// rh494: 首次打开弹一次更新说明，关掉后不再出现。
// 记住"看过"只用一个布尔，不按版本号区分 —— 用户要的是"一次就够"。
private const val PREFS = "whats_new_prefs"
private const val KEY_SEEN = "whats_new_seen_v1"
private const val ASSET = "whats_new.md"

@Composable
fun WhatsNewHost() {
    val context = LocalContext.current
    var body by remember { mutableStateOf<String?>(null) }
    var visible by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        if (seen(context)) return@LaunchedEffect
        val raw = withContext(Dispatchers.IO) {
            runCatching {
                context.assets.open(ASSET).bufferedReader().use { it.readText() }
            }.getOrNull()
        }
        val text = raw?.let(::plain)
        if (text.isNullOrBlank()) {
            // 资源读不到就不要用一个空弹窗把用户挡一次
            markSeen(context)
            return@LaunchedEffect
        }
        body = text
        visible = true
    }

    val text = body
    if (visible && text != null) {
        AlertDialog(
            onDismissRequest = {
                markSeen(context)
                visible = false
            },
            title = { Text("这个版本更新了什么") },
            text = {
                Column(modifier = Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
                    Text(text = text, style = MaterialTheme.typography.bodyMedium)
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    markSeen(context)
                    visible = false
                }) {
                    Text("知道了")
                }
            },
        )
    }
}

private fun prefs(context: Context) =
    context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

private fun seen(context: Context): Boolean = prefs(context).getBoolean(KEY_SEEN, false)

private fun markSeen(context: Context) {
    prefs(context).edit().putBoolean(KEY_SEEN, true).apply()
}

/** 把内置的简易 Markdown 抹成纯文本：标题去掉井号，列表换成圆点，去掉加粗与分隔线。 */
private fun plain(raw: String): String = raw
    .replace("**", "")
    .lineSequence()
    .map { it.trim() }
    .filter { it.isNotEmpty() && !it.startsWith("---") }
    .joinToString("\\n") { line ->
        when {
            line.startsWith("#") -> line.trimStart('#').trim()
            line.startsWith("- ") -> "· " + line.removePrefix("- ").trim()
            line.startsWith(">") -> line.removePrefix(">").trim()
            else -> line
        }
    }
'''

ACT_IMPORT_OLD = "import me.rerere.rikkahub.ui.components.ui.TTSController\n"
ACT_IMPORT_NEW = "import me.rerere.rikkahub.ui.components.ui.TTSController\nimport me.rerere.rikkahub.ui.components.ui.WhatsNewHost\n"

ACT_CALL_OLD = """                AppRoutes()
"""
ACT_CALL_NEW = """                // rh494: 首次打开弹一次更新说明（读过就不再弹，不按版本重复刷）
                WhatsNewHost()
                AppRoutes()
"""


def write_new(rel, text, marker=None):
    full = os.path.join(ROOT, rel)
    if os.path.exists(full):
        with io.open(full, encoding="utf-8") as f:
            old = f.read()
        # 新文件没有代码可打标记的（比如 assets 里的文案），用整份内容当签名
        if old == text or (marker is not None and marker in old):
            print("SKIP " + rel)
            return
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("CREATED " + rel)


text = read_act = None
with io.open(os.path.join(ROOT, ACT), encoding="utf-8") as f:
    text = f.read()
if "rh494" in text:
    print("SKIP " + ACT)
else:
    for old, new in [(ACT_IMPORT_OLD, ACT_IMPORT_NEW), (ACT_CALL_OLD, ACT_CALL_NEW)]:
        if text.count(old) != 1:
            print("ABORT " + ACT + " count=" + str(text.count(old)) + " :: " + repr(old[:50]))
            sys.exit(1)
    for old, new in [(ACT_IMPORT_OLD, ACT_IMPORT_NEW), (ACT_CALL_OLD, ACT_CALL_NEW)]:
        text = text.replace(old, new, 1)
    with io.open(os.path.join(ROOT, ACT), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + ACT)

write_new(ASSET, CONTENT)
write_new(DIALOG, KOTLIN, marker="rh494")
print("RESULT:OK rh494")
