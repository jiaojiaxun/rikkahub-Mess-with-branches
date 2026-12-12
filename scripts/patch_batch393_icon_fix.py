#!/usr/bin/env python3
'''batch393: 设置页三处图标换掉、折叠箭头对齐

问题：
  1. 「高级服务」右侧展开箭头 ArrowUp01/ArrowDown01 没设 tint，
     默认吃 LocalContentColor（近乎纯白），而其他行的 chevron 是
     colorScheme.outline（灰）。同一列里一白一灰，看着像两种控件。
  2. 「高级服务」图标 Settings03 是六边形套圆点，笔画粗、跟同卡片
     其他线性图标不是一套。
  3. 「关于」用 Clapping01（两只手鼓掌），跟语义无关。
  4. 「请求日志」用 Bookshelf01（书架），也不对，日志该是文档/代码。

改动：
  - 箭头加 tint = outline、size = 18.dp，与其他行一致
  - 高级服务 -> Gears，关于 -> InformationCircle，请求日志 -> DocumentCode
  - 同步增删 import

加固：锚点缺失一律 raise SystemExit(1)，因为 build-apk.yml 会 sed 掉 exit(1)。
'''
from pathlib import Path

ROOT = Path.cwd()
SP = "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPage.kt"

MARK = "HugeIcons.Gears"


def fail(msg):
    print("::error file=" + SP + "::batch393 " + str(msg)[:900])
    raise SystemExit(1)


p = ROOT / SP
if not p.exists():
    fail("file not found")
s = p.read_text(encoding="utf-8")

if MARK in s:
    print("batch393: already applied")
    print("batch393 icon fix OK")
    raise SystemExit(0)


def sub(old, new, label):
    global s
    if old not in s:
        fail("anchor missing: " + label)
    s = s.replace(old, new, 1)


# ---------- 1. 高级服务图标 ----------
sub(
    '                        leadingContent = { Icon(HugeIcons.Settings03, null) },\n'
    '                        supportingContent = { Text(stringResource(R.string.setting_page_advanced_services_desc)) },',
    '                        leadingContent = { Icon(HugeIcons.Gears, null) },\n'
    '                        supportingContent = { Text(stringResource(R.string.setting_page_advanced_services_desc)) },',
    "advanced services icon",
)

# ---------- 2. 折叠箭头颜色与尺寸对齐 ----------
sub(
    "                                imageVector = if (advancedExpanded) HugeIcons.ArrowUp01 else HugeIcons.ArrowDown01,\n"
    "                                contentDescription = null,\n"
    "                            )",
    "                                imageVector = if (advancedExpanded) HugeIcons.ArrowUp01 else HugeIcons.ArrowDown01,\n"
    "                                contentDescription = null,\n"
    "                                tint = MaterialTheme.colorScheme.outline,\n"
    "                                modifier = Modifier.size(18.dp),\n"
    "                            )",
    "advanced arrow tint",
)

# ---------- 3. 关于 ----------
sub(
    "leadingContent = { Icon(HugeIcons.Clapping01, null) },",
    "leadingContent = { Icon(HugeIcons.InformationCircle, null) },",
    "about icon",
)

# ---------- 4. 请求日志 ----------
sub(
    "leadingContent = { Icon(HugeIcons.Bookshelf01, null) },",
    "leadingContent = { Icon(HugeIcons.DocumentCode, null) },",
    "request log icon",
)

# ---------- 5. import 增删 ----------
sub(
    "import me.rerere.hugeicons.stroke.Console\n",
    "import me.rerere.hugeicons.stroke.Console\nimport me.rerere.hugeicons.stroke.DocumentCode\n",
    "import DocumentCode",
)
sub(
    "import me.rerere.hugeicons.stroke.GlobalSearch\n",
    "import me.rerere.hugeicons.stroke.Gears\nimport me.rerere.hugeicons.stroke.GlobalSearch\n",
    "import Gears",
)
sub(
    "import me.rerere.hugeicons.stroke.InLove\n",
    "import me.rerere.hugeicons.stroke.InformationCircle\nimport me.rerere.hugeicons.stroke.InLove\n",
    "import InformationCircle",
)
for gone in ("import me.rerere.hugeicons.stroke.Bookshelf01\n",
             "import me.rerere.hugeicons.stroke.Clapping01\n"):
    if gone not in s:
        fail("anchor missing: " + gone.strip())
    s = s.replace(gone, "", 1)

p.write_text(s, encoding="utf-8")
print("batch393: " + SP + " -> 图标与箭头修正")

# ---------- 自检 ----------
final = p.read_text(encoding="utf-8")
for need, label in (
    ("HugeIcons.Gears", "Gears 图标"),
    ("HugeIcons.InformationCircle", "InformationCircle 图标"),
    ("HugeIcons.DocumentCode", "DocumentCode 图标"),
    ("tint = MaterialTheme.colorScheme.outline,\n                                modifier = Modifier.size(18.dp),", "箭头样式"),
    ("import me.rerere.hugeicons.stroke.Gears\n", "Gears import"),
    ("import me.rerere.hugeicons.stroke.InformationCircle\n", "InformationCircle import"),
    ("import me.rerere.hugeicons.stroke.DocumentCode\n", "DocumentCode import"),
):
    if need not in final:
        fail("selfcheck missing: " + label)

for gone in ("HugeIcons.Clapping01", "HugeIcons.Bookshelf01",
             "import me.rerere.hugeicons.stroke.Clapping01", "import me.rerere.hugeicons.stroke.Bookshelf01"):
    if gone in final:
        fail("selfcheck residual: " + gone)

print("batch393 icon fix OK")