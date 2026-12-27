#!/usr/bin/env python3
# rhImgBig490: 单张生成图按参考样式铺在气泡里——整幅大图、16dp 圆角、
# 左下角半透明下载按钮、点图看大图。多张仍走原来的横排缩略图。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAT = "app/src/main/java/me/rerere/rikkahub/ui/components/message/ChatMessage.kt"

IMPORT_OLD = """import me.rerere.rikkahub.utils.fileSizeToString // rhAttachCard
"""
IMPORT_NEW = """import me.rerere.rikkahub.utils.fileSizeToString // rhAttachCard
import androidx.compose.material3.IconButton // rhImgBig490
import androidx.lifecycle.compose.LocalLifecycleOwner // rhImgBig490
import androidx.lifecycle.lifecycleScope // rhImgBig490
import kotlinx.coroutines.launch // rhImgBig490
import me.rerere.rikkahub.data.files.FilesManager // rhImgBig490
import me.rerere.rikkahub.ui.context.LocalToaster // rhImgBig490
import org.koin.compose.koinInject // rhImgBig490
import com.dokar.sonner.ToastType // rhImgBig490
"""

STRIP_OLD = """            if (generatedImages.isNotEmpty()) { // rhImageStrip454
                LazyRow(
"""
STRIP_NEW = """            if (generatedImages.isNotEmpty()) { // rhImageStrip454
                // rhImgBig490: 只有一张图时按参考样式铺满气泡，多张仍横排缩略图
                if (generatedImages.size == 1) {
                    GeneratedImageBubble(url = generatedImages.first())
                } else {
                LazyRow(
"""

STRIP_END_OLD = """                        )
                    }
                }
            }

            message.translation?.let { translation ->
"""
STRIP_END_NEW = """                        )
                    }
                }
                }
            }

            message.translation?.let { translation ->
"""

BUBBLE = """
// rhImgBig490: 单张生成图 = 气泡内一张大图 + 左下角半透明下载按钮（对齐参考样式）
@Composable
private fun GeneratedImageBubble(url: String) {
    val context = LocalContext.current
    val filesManager: FilesManager = koinInject()
    val toaster = LocalToaster.current
    val lifecycleOwner = LocalLifecycleOwner.current
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp)),
    ) {
        ZoomableAsyncImage(
            model = url,
            contentDescription = null,
            contentScale = ContentScale.FillWidth,
            modifier = Modifier.fillMaxWidth(),
        )
        IconButton(
            onClick = {
                lifecycleOwner.lifecycleScope.launch {
                    runCatching {
                        toaster.show(context.getString(R.string.image_preview_saving))
                        filesManager.saveMessageImage(context, url)
                        toaster.show(
                            message = context.getString(R.string.image_preview_saved),
                            type = ToastType.Success,
                        )
                    }.onFailure {
                        toaster.show(message = it.toString(), type = ToastType.Error)
                    }
                }
            },
            modifier = Modifier
                .align(Alignment.BottomStart)
                .padding(12.dp)
                .size(48.dp)
                .background(
                    color = MaterialTheme.colorScheme.surface.copy(alpha = 0.82f),
                    shape = RoundedCornerShape(12.dp),
                ),
        ) {
            Icon(
                imageVector = HugeIcons.Download01,
                contentDescription = "保存图片",
                tint = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.size(22.dp),
            )
        }
    }
}
"""


def apply():
    full = os.path.join(ROOT, CHAT)
    with io.open(full, encoding="utf-8") as f:
        text = f.read()
    if "rhImgBig490" in text:
        print("SKIP " + CHAT)
        return
    pairs = [(IMPORT_OLD, IMPORT_NEW), (STRIP_OLD, STRIP_NEW), (STRIP_END_OLD, STRIP_END_NEW)]
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT count=" + str(text.count(old)) + " :: " + repr(old[:50]))
            sys.exit(1)
    for old, new in pairs:
        text = text.replace(old, new, 1)
    text = text.rstrip("\n") + "\n" + BUBBLE
    with io.open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("PATCHED " + CHAT)


apply()
print("RESULT:OK rhImgBig490")
