'''batch436: 修 Select 放进 ListItem.trailing 把左边文字压成竖排

【现象】
设置 → 手机操控 →「确认方式」那张卡片，左边一行文字变成竖排，一字一行，
卡片被撑得极高：

    写
    操
    作
    的
    确
    认
    ...

【根因】
Select 内部的 Row 写了 Modifier.fillMaxWidth()。单独用时没问题（撑满一行），
但被放进 Material3 ListItem 的 trailingContent 时，它会向父级要「整行宽度」，
而 ListItem 内部是 Row { Column(weight(1f)) { 标题 }; trailing } ——
weight(1f) 分的是「剩余空间」，trailing 先把自己撑满了，剩余就是 0，
标题列宽 0 → 每个字都换行 → 竖排。

【只改一处，因为只有一处真的坏了】
设置首页「颜色模式」的 Select 末尾本来就有 modifier = Modifier.width(150.dp)，
「配色风格」那处有 width(120.dp)，两者都正常。只有手机操控这处原来只写了
padding(start = 8.dp)，没有宽度。

[踩过的坑，记下来]
第一版 436 我只看 sed -n '190,215p' 那 25 行，没看到末尾已有的
modifier = Modifier.width(150.dp)，于是又补了一个 modifier = Modifier.width(132.dp)，
同一个调用里出现两个 modifier 参数 → 编译直接失败（run753 FAILURE）。
教训：判断「有没有某个参数」必须看完整的调用体，不能只看片段。

【修法】
1. 手机操控那处补宽度：160dp（能放下“本任务只问一次”7 字 + 图标 + 内边距）。
2. 补 import androidx.compose.foundation.layout.width —— 这个文件原来没用过 width。
3. 在 Select 的注释里写死这个坑：放进 ListItem.trailingContent 必须自己给宽度。
4. 统一文案：下拉里的「本任务免确认」与副标题的「本任务只问一次」说的是同一个档位
   （ConfirmMode.TASK：第一次确认时提供「本任务内不再问」），统一成「本任务只问一次」，
   避免被读成「完全不问」。
5. 断言设置首页那个 150dp 还在 —— 它是对的，以后谁都别删。

【不改的】
- 设置首页那两处 Select（150dp / 120dp 都正常）。
- CardGroup 的布局：trailing 宽度该由调用方决定，在组件里硬塞 widthIn
  会把只需要 52dp 的 Switch 也一起影响。
- 截图里「2 · 通知」卡片上的游戏画面是别的应用的悬浮窗，不是页面元素。

【验证锚点】
编译通过；手机操控的 Select 有 160dp；下拉选项文案与副标题一致；
设置首页 150dp 仍在；没有任何 Select 调用体里出现两个 modifier。
'''

import io
import os
import re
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

    # 1. 补 width 的 import
    edit(
        PHONE,
        "import androidx.compose.foundation.layout.padding\n",
        "import androidx.compose.foundation.layout.padding\nimport androidx.compose.foundation.layout.width\n",
        "补 width import",
        skip_if="import androidx.compose.foundation.layout.width\n",
    )

    # 2. 确认方式：160dp（原来只有 padding，没有宽度）
    edit(
        PHONE,
        """                                modifier = Modifier.padding(start = 8.dp),
                            )
                        },
                    )
                    item(
                        headlineContent = { Text("允许操作系统设置") },""",
        """                                // batch436: 这里原来只有 padding。Select 内部用 fillMaxWidth，
                                // 放进 ListItem.trailing 会索取整行宽度，把“写操作的确认”压成一字一行。
                                modifier = Modifier.padding(start = 8.dp).width(160.dp),
                            )
                        },
                    )
                    item(
                        headlineContent = { Text("允许操作系统设置") },""",
        "确认方式加宽度",
        skip_if=".width(160.dp)",
    )

    # 3. 文案统一
    edit(
        PHONE,
        """                                        me.rerere.rikkahub.phone.ConfirmMode.TASK -> "本任务免确认\"""",
        """                                        me.rerere.rikkahub.phone.ConfirmMode.TASK -> "本任务只问一次\"""",
        "确认方式文案统一",
        skip_if='ConfirmMode.TASK -> "本任务只问一次"',
    )

    # 4. Select 注释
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

    checks = [
        (".width(160.dp)" in phone_src, "确认方式宽度没落地"),
        ("import androidx.compose.foundation.layout.width\n" in phone_src, "width import 没落地"),
        ('"本任务免确认"' not in phone_src, "旧文案还在"),
        ("注意宽度：内部 Row 用了 fillMaxWidth()" in select_src, "Select 注释没落地"),
        ("modifier = Modifier.width(150.dp)" in setting_src, "设置首页颜色模式的 150dp 丢了"),
        (setting_src.count("options = ColorMode.entries") == 1, "颜色模式 Select 不止一处"),
    ]
    for ok, msg in checks:
        if not ok:
            errs.append(msg)

    # 逐个 Select 调用体里 modifier 不能重复（这就是 run753 失败的原因）
    for name, src in (("SettingPage", setting_src), ("SettingPhoneControlPage", phone_src)):
        for m in re.finditer(r"Select\(", src):
            depth, i = 1, m.end()
            while i < len(src) and depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            body = src[m.end():i - 1]
            n = body.count("modifier =")
            if n > 1:
                errs.append("%s 里有 Select 传了 %d 个 modifier" % (name, n))

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
