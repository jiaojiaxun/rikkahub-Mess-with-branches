'''batch436: 修 Select 放进 ListItem.trailing 把左边文字压成竖排

【现象】
设置 → 手机操控 →「确认方式」那张卡片里，左边一行文字变成竖排，
一个字一行，卡片被撑得极高：

    写
    操
    作
    的
    确
    认
    ...

【根因】
Select 内部的 Row 写了 Modifier.fillMaxWidth()。它单独用时没问题（需要撑满一行），
但被放进 Material3 ListItem 的 trailingContent 时，会向父级要「整行宽度」，
而 ListItem 内部是 Row { Column(weight(1f)) { 标题 }; trailing } ——
weight(1f) 是「剩余空间」，trailing 先把自己要的撑满了，剩余就成了 0，
标题列宽 0 → 每个字都换行 → 竖排。

【同一份代码里的三处调用】
    SettingPage.kt 颜色模式           ← 没给宽度，同样竖排
    SettingPage.kt 配色风格           ← 有 Modifier.width(120.dp)，正常
    SettingPhoneControlPage.kt 确认方式 ← 没给宽度，就是截图这个

后两处说明当时有人踩到过坑、只补了一个地方。

【修法】
1. 三处 Select 一律显式给宽度，让它内部的 fillMaxWidth 撑在给定宽度里：
       颜色模式      132dp（跟随系统 / 浅色 / 深色，最长 4 字）
       确认方式      160dp（本任务只问一次，7 字 + 图标）
       配色风格      120dp（原来就有，不动）
2. 在 Select 的注释里写清：放进 ListItem.trailingContent 必须给宽度，
   否则会把标题列压成 0。这个坑不写下来，下一个人还会踩。
3. 顺手统一文案：下拉里的「本任务免确认」、副标题里的「本任务只问一次」
   说的是同一个档位（ConfirmMode.TASK：第一次确认时提供「本任务内不再问」），
   统一成「本任务只问一次」，和副标题一致，也避免被读成「完全不问」。

【不改的】
- CardGroup 的布局不动：trailing 的元素宽度本来就该由调用方决定，
  在组件里硬塞 widthIn 会影响所有卡片（包括只需要 52dp 的 Switch）。
- 顶部那张「2 · 通知」卡片里的截图不是页面元素，是别的应用的悬浮窗，
  不属于本项目的排版问题。

【验证锚点】
编译通过；三处 Select 都有显式宽度；下拉选项文字与副标题一致。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")
SETTING = os.path.join(JAVA, "ui/pages/setting/SettingPage.kt")
PHONE = os.path.join(JAVA, "ui/pages/setting/SettingPhoneControlPage.kt")
SELECT = os.path.join(JAVA, "ui/components/ui/Select.kt")

MARK = "batch436"
errs = []


def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    if skip_if and skip_if in src:
        print("    %-30s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-30s patched" % label)


def main():
    print("== " + MARK + ": Select 宽度")

    # 1. 颜色模式：132dp
    edit(
        SETTING,
        """                                },
                                optionToString = {
                                    when (it) {
                                        ColorMode.SYSTEM""",
        """                                },
                                // batch436: 不给宽度的话，Select 内部的 fillMaxWidth 会向 ListItem
                                // 要整行宽度，把左边“颜色模式”那一列压成 0，文字逐字换行。
                                modifier = Modifier.width(132.dp),
                                optionToString = {
                                    when (it) {
                                        ColorMode.SYSTEM""",
        "颜色模式加宽度",
        skip_if="batch436: 不给宽度的话",
    )

    # 2a. 补 width 的 import（这个文件原来没用过 width）
    edit(
        PHONE,
        "import androidx.compose.foundation.layout.padding\n",
        "import androidx.compose.foundation.layout.padding\nimport androidx.compose.foundation.layout.width\n",
        "补 width import",
        skip_if="import androidx.compose.foundation.layout.width\n",
    )

    # 2b. 确认方式：160dp（原来只有 padding）
    edit(
        PHONE,
        """                                modifier = Modifier.padding(start = 8.dp),
                            )
                        },
                    )
                    item(
                        headlineContent = { Text("允许操作系统设置") },""",
        """                                // batch436: 同上。这里原来只有 padding，Select 内部会撑满整行，
                                // 把“写操作的确认”压成一字一行。
                                modifier = Modifier.padding(start = 8.dp).width(160.dp),
                            )
                        },
                    )
                    item(
                        headlineContent = { Text("允许操作系统设置") },""",
        "确认方式加宽度",
        skip_if="batch436: 同上。这里原来只有 padding",
    )

    # 3. 文案统一：本任务免确认 -> 本任务只问一次
    edit(
        PHONE,
        """                                        me.rerere.rikkahub.phone.ConfirmMode.TASK -> "本任务免确认\"""",
        """                                        me.rerere.rikkahub.phone.ConfirmMode.TASK -> "本任务只问一次\"""",
        "确认方式文案统一",
        skip_if='ConfirmMode.TASK -> "本任务只问一次"',
    )

    # 4. Select 注释，把坑写下来
    edit(
        SELECT,
        """@Composable
fun <T> Select(
    options: List<T>,""",
        """/**
 * 下拉选择。
 *
 * 注意宽度：内部 Row 用了 fillMaxWidth()，单独使用时是“撑满所在容器”，
 * 但塞进 Material3 ListItem 的 trailingContent 时，它会向 ListItem 要整行宽度，
 * 而 ListItem 的标题列是 weight(1f) —— 剩余空间被挤成 0，标题会一个字一行地竖排。
 * 放在 trailing 里请务必自己给宽度（Modifier.width(xxx.dp)）或宽度上限。
 */
@Composable
fun <T> Select(
    options: List<T>,""",
        "Select 注释",
        skip_if="注意宽度：内部 Row 用了 fillMaxWidth()",
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    # 汇总自检
    setting_src = io.open(SETTING, encoding="utf-8").read()
    phone_src = io.open(PHONE, encoding="utf-8").read()
    select_src = io.open(SELECT, encoding="utf-8").read()

    if "modifier = Modifier.width(132.dp)" not in setting_src:
        errs.append("颜色模式宽度没落地")
    if ".width(160.dp)" not in phone_src:
        errs.append("确认方式宽度没落地")
    if '"本任务免确认"' in phone_src:
        errs.append("旧文案还在")
    if "注意宽度：内部 Row 用了 fillMaxWidth()" not in select_src:
        errs.append("Select 注释没落地")

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
