#!/usr/bin/env python3
'''batch391: iOS26 玻璃列表的中文排版与卡片节奏校正

batch390 把分组列表换成液态玻璃之后留下三处瑕疵：
  1. 分组标题沿用了英文全大写的 0.6sp 字距，中文会被拉散
  2. 无标题分组（高级服务）少了标题占位，上下节奏从 32dp 掉到 16dp
  3. CardGroupListItem 的 count 参数从未使用，分隔线 inset 写死 56.dp

加固：
  - 每个替换幂等，靠 mark 判断是否已应用
  - 锚点缺失一律 raise SystemExit(1) 而不是 exit(1)，
    因为 build-apk.yml 会 sed 掉所有 exit(1)，非零退出才能让构建真的红
'''
from pathlib import Path

ROOT = Path.cwd()
CG = "app/src/main/java/me/rerere/rikkahub/ui/components/ui/CardGroup.kt"
SP = "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPage.kt"
SH = "app/src/main/java/me/rerere/rikkahub/ui/theme/Shape.kt"


def fail(path, msg):
    print("::error file=" + path + "::batch391 " + str(msg)[:900])
    raise SystemExit(1)


def sub(path, mark, old, new):
    p = ROOT / path
    if not p.exists():
        fail(path, "file not found")
    s = p.read_text(encoding="utf-8")
    if mark in s:
        print("batch391: " + path + " already (" + mark + ")")
        return
    if old not in s:
        fail(path, "anchor missing: " + mark)
    p.write_text(s.replace(old, new, 1), encoding="utf-8")
    print("batch391: " + path + " -> " + mark)


# ---------- 1. Shape.kt：把两个魔法数收进 IosMetrics ----------
sub(
    SH,
    "separatorInsetWithIcon",
    "    val separatorInset = 16.dp\n}",
    "    val separatorInset = 16.dp\n"
    "\n"
    "    /** 行首有图标时，分隔线让到文字起始位置：16 边距 + 24 图标 + 16 间距。 */\n"
    "    val separatorInsetWithIcon = 56.dp\n"
    "\n"
    "    /** 无标题分组的顶部留白，与有标题分组的标题上边距对齐。 */\n"
    "    val untitledGroupTopGap = 16.dp\n"
    "}",
)

# ---------- 2. CardGroup.kt：去掉英文大写字距 ----------
sub(
    CG,
    "ProvideTextStyle(MaterialTheme.typography.labelMedium)",
    "            // iOS 分组标题：13pt、systemGray、全大写（Settings 的 \"GENERAL\" 样式）\n"
    "            ProvideTextStyle(\n"
    "                MaterialTheme.typography.labelMedium.copy(\n"
    "                    letterSpacing = 0.6.sp,\n"
    "                )\n"
    "            ) {",
    "            // iOS 分组标题：13pt、systemGray。中文不套英文全大写那套字距，\n"
    "            // letterSpacing 保持 0，否则汉字会被拉散。\n"
    "            ProvideTextStyle(MaterialTheme.typography.labelMedium) {",
)

# ---------- 3. CardGroup.kt：无标题分组补节奏 ----------
sub(
    CG,
    "untitledGroupTopGap)",
    "                    ) {\n"
    "                        title()\n"
    "                    }\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "        // iOS 26：分组列表是一整块悬浮的液态玻璃卡片",
    "                    ) {\n"
    "                        title()\n"
    "                    }\n"
    "                }\n"
    "            }\n"
    "        } else {\n"
    "            // 无标题分组补一段与标题等高的留白，否则上下节奏会从 32dp 掉到 16dp\n"
    "            Spacer(modifier = Modifier.height(IosMetrics.untitledGroupTopGap))\n"
    "        }\n"
    "        // iOS 26：分组列表是一整块悬浮的液态玻璃卡片",
)

# ---------- 4. CardGroup.kt：补 height 导入 ----------
sub(
    CG,
    "import androidx.compose.foundation.layout.height\n",
    "import androidx.compose.foundation.layout.heightIn",
    "import androidx.compose.foundation.layout.height\nimport androidx.compose.foundation.layout.heightIn",
)

# ---------- 5. CardGroup.kt：删掉从未使用的 count ----------
sub(
    CG,
    "    item: CardGroupItem,\n    index: Int,",
    "    item: CardGroupItem,\n    count: Int,\n    index: Int,",
    "    item: CardGroupItem,\n    index: Int,",
)

sub(
    CG,
    "fastForEachIndexed { index, item ->\n                    CardGroupListItem(item = item, index = index)",
    "                val count = scope.items.size\n"
    "                scope.items.fastForEachIndexed { index, item ->\n"
    "                    CardGroupListItem(item = item, count = count, index = index)",
    "                scope.items.fastForEachIndexed { index, item ->\n"
    "                    CardGroupListItem(item = item, index = index)",
)

# ---------- 6. CardGroup.kt：分隔线 inset 用 token ----------
sub(
    CG,
    "IosMetrics.separatorInsetWithIcon else",
    "start = if (item.leadingContent != null) 56.dp else IosMetrics.separatorInset",
    "start = if (item.leadingContent != null) IosMetrics.separatorInsetWithIcon else IosMetrics.separatorInset",
)

# ---------- 7. CardGroup.kt：sp 导入已无用 ----------
_cg = ROOT / CG
_s = _cg.read_text(encoding="utf-8")
if "import androidx.compose.ui.unit.sp\n" in _s:
    _cg.write_text(_s.replace("import androidx.compose.ui.unit.sp\n", "", 1), encoding="utf-8")
    print("batch391: " + CG + " -> drop unit.sp import")
else:
    print("batch391: " + CG + " already (drop unit.sp import)")

# ---------- 8. SettingPage.kt：手机操控不再重复组标题 ----------
_sp = ROOT / SP
_s = _sp.read_text(encoding="utf-8")
_dup = '                    title = { Text("手机操控") },\n'
if _dup in _s:
    _sp.write_text(_s.replace(_dup, "", 1), encoding="utf-8")
    print("batch391: " + SP + " -> 手机操控 去重复组标题")
else:
    print("batch391: " + SP + " already (手机操控 去重复组标题)")

# ---------- 9. SettingPage.kt：状态文案只说状态 ----------
sub(
    SP,
    '"未开启"\n',
    '"未开启 · 点这里配置"',
    '"未开启"',
)

# ---------- 自检 ----------
checks = [
    (SH, "separatorInsetWithIcon = 56.dp", "metric"),
    (CG, "untitledGroupTopGap)", "spacer"),
    (CG, "IosMetrics.separatorInsetWithIcon else", "inset"),
    (SP, "title = { Text(\"手机操控\") }", "SP 仍有重复组标题"),
]
for path, needle, label in checks:
    s = (ROOT / path).read_text(encoding="utf-8")
    if label == "SP 仍有重复组标题":
        if needle in s:
            fail(path, "selfcheck: " + label)
    elif needle not in s:
        fail(path, "selfcheck missing: " + label)

if "letterSpacing = 0.6.sp" in (ROOT / CG).read_text(encoding="utf-8"):
    fail(CG, "selfcheck: 0.6sp letter spacing still present")

print("batch391 ui polish OK")
