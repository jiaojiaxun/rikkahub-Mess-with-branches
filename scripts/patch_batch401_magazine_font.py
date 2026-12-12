#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch401: 新增「杂志排版」字体预设（标题衷线 + 正文黑体）。"""
import os
import sys

MARK = "rh-batch401"
DIAG_NAME = "ci_diag_batch401_magazine_font.txt"
DIAG = []
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()
PREF_REL = "app/src/main/java/me/rerere/rikkahub/data/datastore/PreferencesStore.kt"
CHATFONT_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/ChatFont.kt"
SETTING_REL = "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPreferencesUIPage.kt"
PURIFIER_REL = "app/src/main/java/me/rerere/rikkahub/data/sync/webdav/OfficialPurifier.kt"
TYPE_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/Type.kt"
THEME_REL = "app/src/main/java/me/rerere/rikkahub/ui/theme/Theme.kt"
STRINGS_REL = "app/src/main/res/values/strings.xml"


def log(msg):
    line = "[batch401] " + str(msg)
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
    print("::error title=batch401::" + line)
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


def patch_enum():
    path = os.path.join(ROOT, PREF_REL)
    if not os.path.isfile(path):
        fail("target missing: " + PREF_REL)
    if MARK in read(path):
        log("enum already applied")
        return
    apply_one(path,
              "    @SerialName(" + Q + "monospace" + Q + ")" + NL +
              "    MONOSPACE,",
              "    @SerialName(" + Q + "monospace" + Q + ")" + NL +
              "    MONOSPACE," + NL + NL +
              "    // " + MARK + ": 标题衷线、正文黑体的复合预设" + NL +
              "    @SerialName(" + Q + "magazine" + Q + ")" + NL +
              "    MAGAZINE,",
              "enum-value")


def patch_chatfont():
    path = os.path.join(ROOT, CHATFONT_REL)
    if not os.path.isfile(path):
        fail("target missing: " + CHATFONT_REL)
    if MARK in read(path):
        log("chatfont already applied")
        return
    apply_one(path,
              "    ChatFontFamily.MONOSPACE -> FontFamily.Monospace",
              "    ChatFontFamily.MONOSPACE -> FontFamily.Monospace" + NL +
              "    // " + MARK + ": 正文仍是黑体，标题由 Typography 换衷线" + NL +
              "    ChatFontFamily.MAGAZINE -> FontFamily.Default",
              "chatfont-resolve")


def patch_setting_ui():
    path = os.path.join(ROOT, SETTING_REL)
    if not os.path.isfile(path):
        fail("target missing: " + SETTING_REL)
    if MARK in read(path):
        log("setting ui already applied")
        return
    apply_one(path,
              "    ChatFontFamily.MONOSPACE -> stringResource(R.string.setting_display_page_chat_font_family_monospace)",
              "    ChatFontFamily.MONOSPACE -> stringResource(R.string.setting_display_page_chat_font_family_monospace)" + NL +
              "    ChatFontFamily.MAGAZINE -> stringResource(R.string.setting_display_page_chat_font_family_magazine)",
              "setting-label")
    apply_one(path,
              "    ChatFontFamily.MONOSPACE -> FontFamily.Monospace",
              "    ChatFontFamily.MONOSPACE -> FontFamily.Monospace" + NL +
              "    ChatFontFamily.MAGAZINE -> FontFamily.Serif",
              "setting-preview")


def patch_purifier():
    path = os.path.join(ROOT, PURIFIER_REL)
    if not os.path.isfile(path):
        fail("target missing: " + PURIFIER_REL)
    if MARK in read(path):
        log("purifier already applied")
        return
    old = "    private val FONT_FAMILIES = setOf(" + Q + "default" + Q + ", " + Q + "serif" + Q + ", " + Q + "monospace" + Q + ", " + Q + "custom" + Q + ")"
    new = "    private val FONT_FAMILIES = setOf(" + Q + "default" + Q + ", " + Q + "serif" + Q + ", " + Q + "monospace" + Q + ", " + Q + "custom" + Q + ", " + Q + "magazine" + Q + ")"
    apply_one(path, old, new, "purifier-whitelist")


def patch_type():
    path = os.path.join(ROOT, TYPE_REL)
    if not os.path.isfile(path):
        fail("target missing: " + TYPE_REL)
    src = read(path)
    if MARK in src:
        log("type already applied")
        return
    block = (
        NL +
        "// " + MARK + ": 杂志排版——只有标题换衷线，正文保持黑体免得发冷" + NL +
        "val MagazineTypography = Typography.copy(" + NL +
        "    displayLarge = Typography.displayLarge.copy(fontFamily = FontFamily.Serif)," + NL +
        "    displayMedium = Typography.displayMedium.copy(fontFamily = FontFamily.Serif)," + NL +
        "    displaySmall = Typography.displaySmall.copy(fontFamily = FontFamily.Serif)," + NL +
        "    headlineLarge = Typography.headlineLarge.copy(fontFamily = FontFamily.Serif)," + NL +
        "    headlineMedium = Typography.headlineMedium.copy(fontFamily = FontFamily.Serif)," + NL +
        "    headlineSmall = Typography.headlineSmall.copy(fontFamily = FontFamily.Serif)," + NL +
        "    titleLarge = Typography.titleLarge.copy(fontFamily = FontFamily.Serif)," + NL +
        ")" + NL
    )
    write(path, src + block)
    log("patched type-magazine")


def patch_theme():
    path = os.path.join(ROOT, THEME_REL)
    if not os.path.isfile(path):
        fail("target missing: " + THEME_REL)
    if MARK in read(path):
        log("theme already applied")
        return
    apply_one(path,
              "import me.rerere.rikkahub.ui.hooks.rememberAmoledDarkMode",
              "import me.rerere.rikkahub.data.datastore.ChatFontFamily" + NL +
              "import me.rerere.rikkahub.ui.hooks.rememberAmoledDarkMode",
              "theme-import")
    apply_one(path,
              "    val rhGlobalTypography = remember(rhGlobalFontFamily) {" + NL +
              "        if (rhGlobalFontFamily == FontFamily.Default) Typography" + NL +
              "        else Typography.withCustomFontFamily(rhGlobalFontFamily)" + NL +
              "    }",
              "    // " + MARK + ": 选了杂志排版，或选了杂志风主题且没另设字体，就走衷线标题" + NL +
              "    val magazineType = settings.displaySetting.chatFontFamily == ChatFontFamily.MAGAZINE ||" + NL +
              "        (settings.themeId == " + Q + "claude_magazine" + Q + " &&" + NL +
              "            settings.displaySetting.chatFontFamily == ChatFontFamily.DEFAULT)" + NL +
              "    val rhGlobalTypography = remember(rhGlobalFontFamily, magazineType) {" + NL +
              "        if (magazineType) MagazineTypography" + NL +
              "        else if (rhGlobalFontFamily == FontFamily.Default) Typography" + NL +
              "        else Typography.withCustomFontFamily(rhGlobalFontFamily)" + NL +
              "    }",
              "theme-typography")


def patch_strings():
    path = os.path.join(ROOT, STRINGS_REL)
    if not os.path.isfile(path):
        fail("target missing: " + STRINGS_REL)
    src = read(path)
    if MARK in src:
        log("strings already applied")
        return
    apply_one(path,
              "  <string name=" + Q + "theme_name_claude_magazine" + Q + ">Claude Magazine</string>",
              "  <string name=" + Q + "theme_name_claude_magazine" + Q + ">Claude Magazine</string>" + NL +
              "  <!-- " + MARK + " -->" + NL +
              "  <string name=" + Q + "setting_display_page_chat_font_family_magazine" + Q + ">Magazine (serif titles)</string>",
              "strings-font-name")


def main():
    patch_enum()
    patch_chatfont()
    patch_setting_ui()
    patch_purifier()
    patch_type()
    patch_theme()
    patch_strings()
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
