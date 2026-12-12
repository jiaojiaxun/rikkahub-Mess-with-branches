#!/usr/bin/env python3
'''batch395: 首页抽屉的蓝色描边统一到玻璃语言

问题：这一屏混了两套设计语言。
  - 设置页那套是液态玻璃：白底、中性灰白描边
  - 首页抽屉这套还留着早期定制：描边和圆钮底色都用品牌蓝
    （primary #007AFF 加 25%~35% 透明度），浅色主题下就是一排淡蓝边，
    跟旁边纯白的玻璃卡片摆在一起，色相完全不同。

处理：只换色，不动结构和尺寸。
  - 所有 primary 描边 -> outlineVariant 55%
  - 圆钮 primaryContainer 底 -> surface 90%
  - 底部四宫格卡 surfaceContainerHigh 82%（浅色下是灰卡）-> surface 88%
  - 快捷入口圆钮 -> surfaceVariant 70%，比纯白低一档，留出层次

保留不动：ConversationList 里选中行的 primary 12% 高亮，那是 iOS 原生做法
（systemBlue 12%），属于选中态而非装饰，不在这次统一范围内。

加固：锚点缺失一律 raise SystemExit(1)，因为 build-apk.yml 会 sed 掉 exit(1)。
'''
from pathlib import Path

ROOT = Path.cwd()
CD = "app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ChatDrawer.kt"

MARK = "outlineVariant.copy(alpha = 0.55f)"


def fail(msg):
    print("::error file=" + CD + "::batch395 " + str(msg)[:900])
    raise SystemExit(1)


p = ROOT / CD
if not p.exists():
    fail("file not found")
s = p.read_text(encoding="utf-8")

if MARK in s:
    print("batch395: already applied")
    print("batch395 color unify OK")
    raise SystemExit(0)


def swap(old, new, expect):
    global s
    n = s.count(old)
    if n != expect:
        fail("expected " + str(expect) + " of '" + old + "', got " + str(n))
    s = s.replace(old, new)


# 1. 三档 primary 描边 -> 中性
swap("MaterialTheme.colorScheme.primary.copy(alpha = 0.25f)",
     "MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.55f)", 1)
swap("MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)",
     "MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.55f)", 2)
swap("MaterialTheme.colorScheme.primary.copy(alpha = 0.30f)",
     "MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.55f)", 2)

# 2. 搜索/历史圆钮：淡蓝底 -> 白底
swap("MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.9f)",
     "MaterialTheme.colorScheme.surface.copy(alpha = 0.9f)", 2)

# 3. 快捷入口圆钮：淡蓝底 -> 低一档的灰白
swap("MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.55f)",
     "MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f)", 1)

# 4. 底部四宫格卡：浅色下是灰卡，跟上面的白卡不是一家
swap("MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.82f)",
     "MaterialTheme.colorScheme.surface.copy(alpha = 0.88f)", 1)

p.write_text(s, encoding="utf-8")
print("batch395: " + CD + " -> 描边与圆钮底色统一")

# ---------- 自检 ----------
final = p.read_text(encoding="utf-8")
for bad in ("primary.copy(alpha = 0.25f", "primary.copy(alpha = 0.30f",
            "primary.copy(alpha = 0.35f", "primaryContainer.copy(alpha = 0.9f",
            "primaryContainer.copy(alpha = 0.55f", "surfaceContainerHigh.copy(alpha = 0.82f"):
    if bad in final:
        fail("selfcheck residual: " + bad)

if final.count(MARK) != 5:
    fail("selfcheck: 描边应统一成 5 处，实际 " + str(final.count(MARK)))

print("batch395 color unify OK")