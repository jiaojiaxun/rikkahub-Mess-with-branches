#!/usr/bin/env python3
'''batch392: 设置页横向留白从「列表 8 + 卡片 8」两层并成一层 16

batch391 修完了排版细节，但横向内边距仍是两层叠出来的 16dp：
  LazyColumn contentPadding 给 8dp，每个 CardGroup 自己再 padding(horizontal = 8dp)。
  改任何一层都会东倒西歪，也看不出这 16dp 到底是谁给的。

这里把留白收进列表一处：
  1. contentPadding 横向 16dp、纵向 8dp
  2. 6 处 CardGroup 的 horizontal 8dp 全部去掉（modifier 有默认值，直接拿掉）
  3. ProviderConfigWarningCard 跟同一层对齐，只保留纵向 8dp

加固：锚点缺失一律 raise SystemExit(1)，因为 build-apk.yml 会 sed 掉 exit(1)。
'''
from pathlib import Path

ROOT = Path.cwd()
SP = "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPage.kt"

GUARD = "PaddingValues(horizontal = 16.dp, vertical = 8.dp)"


def fail(path, msg):
    print("::error file=" + path + "::batch392 " + str(msg)[:900])
    raise SystemExit(1)


p = ROOT / SP
if not p.exists():
    fail(SP, "file not found")
s = p.read_text(encoding="utf-8")

if GUARD in s:
    print("batch392: already applied")
    print("batch392 layout unify OK")
    raise SystemExit(0)

# ---------- 1. 列表统一给 16dp 横向留白，纵向仍 8dp ----------
old_cp = "            contentPadding = innerPadding + PaddingValues(8.dp),"
new_cp = (
    "            // 横向留白只在这里给一次：16dp。卡片自己不再加 horizontal padding。\n"
    "            contentPadding = innerPadding + PaddingValues(horizontal = 16.dp, vertical = 8.dp),"
)
if s.count(old_cp) != 1:
    fail(SP, "anchor missing/duplicated: contentPadding (" + str(s.count(old_cp)) + ")")
s = s.replace(old_cp, new_cp, 1)

# ---------- 2. 6 处 CardGroup 的 horizontal padding 直接去掉 ----------
dup = "                    modifier = Modifier.padding(horizontal = 8.dp),\n"
n = s.count(dup)
if n != 6:
    fail(SP, "expected 6 CardGroup padding lines, got " + str(n))
s = s.replace(dup, "")

# ---------- 4. 警告卡跟同一层对齐 ----------
old_warn = (
    "private fun ProviderConfigWarningCard(navController: Navigator) {\n"
    "    Card(\n"
    "        modifier = Modifier.padding(8.dp),"
)
new_warn = (
    "private fun ProviderConfigWarningCard(navController: Navigator) {\n"
    "    Card(\n"
    "        modifier = Modifier.padding(vertical = 8.dp),"
)
if old_warn not in s:
    fail(SP, "anchor missing: ProviderConfigWarningCard")
s = s.replace(old_warn, new_warn, 1)

p.write_text(s, encoding="utf-8")
print("batch392: " + SP + " -> 单层 16dp 留白")

# ---------- 自检 ----------
final = p.read_text(encoding="utf-8")
if GUARD not in final:
    fail(SP, "selfcheck: contentPadding 未改")
left = final.count("padding(horizontal = 8.dp)")
if left != 0:
    fail(SP, "selfcheck: " + str(left) + " 处 horizontal 8dp 残留")
if "innerPadding + PaddingValues(8.dp)" in final:
    fail(SP, "selfcheck: 旧 contentPadding 残留")
if "padding(vertical = 8.dp)," not in final:
    fail(SP, "selfcheck: 警告卡未对齐")

print("batch392 layout unify OK")