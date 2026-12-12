#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch400: 注册 Claude 杂志风预设（配色 + 24px 圆角 + 不弹跳动效）。"""
import os
import sys

MARK = "rh-batch400"
DIAG_NAME = "ci_diag_batch400_claude_magazine.txt"
DIAG = []
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()
PRESET_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/PresetTheme.kt"
THEME_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/Theme.kt"
SHAPE_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/Shape.kt"
STRINGS_REL = "app/src/main/res/values/strings.xml"
KT_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/presets/ClaudeMagazineTheme.kt"


def log(msg):
    line = "[batch400] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write(NL.join(DIAG) + NL)
    except OSError:
        pass


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch400::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def apply_one(path, old, new, label):
    src = read(path)
    count = src.count(old)
    if count == 0:
        fail("anchor missing (" + label + "): " + os.path.basename(path))
    if count > 1:
        fail("anchor not unique (" + label + "): count=" + str(count))
    write(path, src.replace(old, new, 1))
    log("patched " + label)


def check_kt():
    path = os.path.join(ROOT, KT_REL)
    if not os.path.isfile(path):
        fail("preset file missing: " + KT_REL)
    text = read(path)
    if "claude_magazine" not in text:
        fail("preset file has no claude_magazine id")
    if "ClaudeMagazineThemePreset" not in text:
        fail("preset file has no ClaudeMagazineThemePreset")
    log("preset file ok, bytes=" + str(len(text)))


def patch_preset_registry():
    path = os.path.join(ROOT, PRESET_REL)
    if not os.path.isfile(path):
        fail("target missing: " + PRESET_REL)
    if MARK in read(path):
        log("registry already applied")
        return
    apply_one(path,
              "import me.rerere.rikkahub.ui.theme.presets.ClaudeThemePreset",
              "import me.rerere.rikkahub.ui.theme.presets.ClaudeMagazineThemePreset" + NL +
              "import me.rerere.rikkahub.ui.theme.presets.ClaudeThemePreset",
              "registry-import")
    apply_one(path,
              "        ClaudeThemePreset,",
              "        ClaudeThemePreset," + NL +
              "        ClaudeMagazineThemePreset,",
              "registry-list")


def patch_shapes():
    path = os.path.join(ROOT, SHAPE_REL)
    if not os.path.isfile(path):
        fail("target missing: " + SHAPE_REL)
    if MARK in read(path):
        log("shapes already applied")
        return
    block = (
        "// " + MARK + ": Claude 杂志风——圆角给足 24dp，卡片像浮在奶油纸上" + NL +
        "val ClaudeShapes = Shapes(" + NL +
        "    extraSmall = RoundedCornerShape(10.dp)," + NL +
        "    small = RoundedCornerShape(14.dp)," + NL +
        "    medium = RoundedCornerShape(18.dp)," + NL +
        "    large = RoundedCornerShape(24.dp)," + NL +
        "    extraLarge = RoundedCornerShape(28.dp)," + NL +
        "    largeIncreased = RoundedCornerShape(28.dp)," + NL +
        "    extraLargeIncreased = RoundedCornerShape(32.dp)," + NL +
        "    extraExtraLarge = RoundedCornerShape(36.dp)," + NL +
        ")" + NL + NL
    )
    apply_one(path,
              "val IosShapes = Shapes(",
              block + "val IosShapes = Shapes(",
              "shapes-block")


def patch_theme():
    path = os.path.join(ROOT, THEME_REL)
    if not os.path.isfile(path):
        fail("target missing: " + THEME_REL)
    if MARK in read(path):
        log("theme already applied")
        return
    apply_one(path,
              "    val isIosDesign = settings.themeId == " + Q + "ios" + Q,
              "    val isIosDesign = settings.themeId == " + Q + "ios" + Q + NL +
              "    // " + MARK + ": 杂志风走 24dp 圆角 + 不弹跳的动效" + NL +
              "    val isClaudeDesign = settings.themeId == " + Q + "claude_magazine" + Q,
              "theme-flag")
    apply_one(path,
              "            shapes = if (isIosDesign) IosShapes else Shapes(),",
              "            shapes = when {" + NL +
              "                isIosDesign -> IosShapes" + NL +
              "                isClaudeDesign -> ClaudeShapes" + NL +
              "                else -> Shapes()" + NL +
              "            },",
              "theme-shapes")
    apply_one(path,
              "            motionScheme = if (isIosDesign) MotionScheme.standard() else MotionScheme.expressive()",
              "            motionScheme = if (isIosDesign || isClaudeDesign) MotionScheme.standard() else MotionScheme.expressive()",
              "theme-motion")


def patch_strings():
    path = os.path.join(ROOT, STRINGS_REL)
    if not os.path.isfile(path):
        fail("target missing: " + STRINGS_REL)
    src = read(path)
    if MARK in src:
        log("strings already applied")
        return
    apply_one(path,
              "  <string name=" + Q + "theme_name_claude" + Q + ">Claude</string>",
              "  <string name=" + Q + "theme_name_claude" + Q + ">Claude</string>" + NL +
              "  <!-- " + MARK + " -->" + NL +
              "  <string name=" + Q + "theme_name_claude_magazine" + Q + ">Claude Magazine</string>",
              "strings-name")


def main():
    check_kt()
    patch_preset_registry()
    patch_shapes()
    patch_theme()
    patch_strings()
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
