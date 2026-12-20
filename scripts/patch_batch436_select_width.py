'''batch436: 修 Select 塞进 ListItem.trailing 把左边文字压成竖排

现象: 设置 → 手机操控 → 确认方式 那张卡片，左边标题一字一行竖排，卡片被撑得极高。
根因: Select 内部 Row 用了 fillMaxWidth()。单独用时是撑满所在容器；塞进
      Material3 ListItem 的 trailingContent 时，它向父级要整行宽度，而 ListItem
      的标题列是 weight(1f)，分的是剩余空间 —— 被挤成 0，每个字都换行成竖排。
      所以只有塞进 trailing 的这一处坏，设置首页那两处自己有宽度、正常。
坑1: 曾只看 sed 片段就补 modifier，同一调用里出现两个 modifier 参数，
      编译失败(run753)。判断有没有某参数必须看完整调用体。
坑2: 宽度不能掉着给。本任务只问一次 7 字约 98dp(14dp*7 + letterSpacing)，
      Select 内部占 62dp(水平 padding 16+16、间距 6、箭头 24)，160dp 只剩 98dp，
      差一点就折两行，按钮又变高。给 180dp，留 20dp 余量。
改动:
  1) 手机操控那处补 .width(180.dp)（原来只有 padding(start = 8.dp)），并补 width import。
  2) 文案: 本任务免确认 → 本任务只问一次（与副标题一致；TASK 语义是第一次确认时
     提供本任务内不再问，不是完全不问）。
  3) Select 加 KDoc，写死放进 trailing 必须自己给宽度。
不动: 设置首页颜色模式 150dp、配色风格 120dp 都正常；CardGroup 布局不动，
      trailing 宽度该由调用方决定，组件里硬塞 widthIn 会连带影响 Switch。
'''

import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub')
SETTING = os.path.join(JAVA, 'ui/pages/setting/SettingPage.kt')
PHONE = os.path.join(JAVA, 'ui/pages/setting/SettingPhoneControlPage.kt')
SELECT = os.path.join(JAVA, 'ui/components/ui/Select.kt')

Q = chr(34)
NL = chr(10)
W = '180.dp'
errs = []


def edit(path, old, new, label, skip_if=None, count=1):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-24s already applied' % label)
        return
    n = src.count(old)
    if n != count:
        errs.append('%s: anchor %d times (want %d)' % (label, n, count))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, count))
    print('    %-24s patched' % label)


def main():
    print('== batch436: Select 宽度')

    pad = 'import androidx.compose.foundation.layout.padding' + NL
    wid = 'import androidx.compose.foundation.layout.width' + NL
    edit(PHONE, pad, pad + wid, '补 width import', skip_if=wid)

    old = '                                modifier = Modifier.padding(start = 8.dp),' + NL
    new = ('                                // batch436: 原来只有 padding。Select 内部 fillMaxWidth 会索取整行宽度，' + NL +
           '                                // ListItem 标题列 weight(1f) 被挤成 0，标题就一字一行。' + NL +
           '                                // 180dp = 7 字 98dp + 内部 62dp 边距 + 20dp 余量，别往下调。' + NL +
           '                                modifier = Modifier.padding(start = 8.dp).width(' + W + '),' + NL)
    edit(PHONE, old, new, '确认方式加宽度', skip_if='.width(' + W + ')')

    edit(PHONE,
         'ConfirmMode.TASK -> ' + Q + '本任务免确认' + Q,
         'ConfirmMode.TASK -> ' + Q + '本任务只问一次' + Q,
         '确认方式文案统一',
         skip_if='ConfirmMode.TASK -> ' + Q + '本任务只问一次' + Q)

    kdoc = ('/**' + NL +
            ' * 下拉选择。' + NL +
            ' *' + NL +
            ' * 注意宽度：内部 Row 用了 fillMaxWidth()，单独使用时是撑满所在容器，' + NL +
            ' * 但塞进 Material3 ListItem 的 trailingContent 时，它会向 ListItem 要整行宽度，' + NL +
            ' * 而 ListItem 的标题列是 weight(1f) —— 剩余空间被挤成 0，标题会一个字一行地竖排。' + NL +
            ' * 放在 trailing 里请务必自己给宽度（Modifier.width(xxx.dp)）或宽度上限。' + NL +
            ' * 宽度按最长选项文字 + 内部 62dp（左右 padding 16+16、间距 6、箭头 24）来算，' + NL +
            ' * 不要掉着最小值给，窄一个像素就折行。' + NL +
            ' */' + NL)
    edit(SELECT,
         '@Composable' + NL + 'fun <T> Select(' + NL + '    options: List<T>',
         kdoc + '@Composable' + NL + 'fun <T> Select(' + NL + '    options: List<T>',
         'Select 注释',
         skip_if='注意宽度：内部 Row 用了 fillMaxWidth()')

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)

    setting_src = io.open(SETTING, encoding='utf-8').read()
    phone_src = io.open(PHONE, encoding='utf-8').read()
    select_src = io.open(SELECT, encoding='utf-8').read()

    checks = [
        ('.width(' + W + ')' in phone_src, '确认方式宽度没落地'),
        ('import androidx.compose.foundation.layout.width' + NL in phone_src, 'width import 没落地'),
        ('ConfirmMode.TASK -> ' + Q + '本任务免确认' + Q not in phone_src, '旧文案还在'),
        ('注意宽度：内部 Row 用了 fillMaxWidth()' in select_src, 'Select 注释没落地'),
        ('modifier = Modifier.width(150.dp)' in setting_src, '设置首页颜色模式的 150dp 丢了'),
        (setting_src.count('options = ColorMode.entries') == 1, '颜色模式 Select 不止一处'),
    ]
    for ok, msg in checks:
        if not ok:
            errs.append(msg)

    for name, src in (('SettingPage', setting_src), ('SettingPhoneControlPage', phone_src)):
        for m in re.finditer(r'Select\(', src):
            depth, i = 1, m.end()
            while i < len(src) and depth:
                depth += {'(': 1, ')': -1}.get(src[i], 0)
                i += 1
            body = src[m.end():i - 1]
            n = body.count('modifier =')
            if n > 1:
                errs.append('%s 里有 Select 传了 %d 个 modifier' % (name, n))

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)

    print('    RESULT:OK')


if __name__ == '__main__':
    main()
