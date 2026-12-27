#!/usr/bin/env python3
# rhOps491: 把 batch490 的气泡大图也纳入 APK 标记门禁。
# 490 只改 UI，编译过不代表 R8 没把下载按钮那段吃掉，所以把它的
# contentDescription 字面量加进标记清单，跟其余 31 条一起每轮审计。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAM = "scripts/verify_apk_markers.py"

OLD = """    ('ops storage revoke', '系统撤销存储目录授权：'),
]"""
NEW = """    ('ops storage revoke', '系统撤销存储目录授权：'),
    # rhOps490: 单张生成图的气泡大图 + 左下角下载按钮（contentDescription 字面量）
    ('ops bubble save image', '保存图片'),
]"""

full = os.path.join(ROOT, VAM)
with io.open(full, encoding="utf-8") as f:
    text = f.read()
if "ops bubble save image" in text:
    print("SKIP " + VAM)
    sys.exit(0)
if text.count(OLD) != 1:
    print("ABORT count=" + str(text.count(OLD)))
    sys.exit(1)
text = text.replace(OLD, NEW, 1)
with io.open(full, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("PATCHED " + VAM)
print("RESULT:OK rhOps491")
