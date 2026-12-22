'''batch444: 修 442 的快照缓存键漏了日期窗口

batch442 的指纹只有「节点数 + messages 总长度 + 最大 rowid」。但统计的按天窗口是从
startDate（今天所在周的周日往前推 52 周）算起的，日期一变窗口就变，而数据没变时指纹不变，
于是缓存会把旧窗口继续用下去：停聊一周以上再打开统计，每日趋势会少掉最近这一周。

改法：把 startDate 拼进指纹。旧缓存里的指纹串少了这一段，自然全部判为未命中、重扫一次。
'''
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VM = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt')
Q = chr(34)
NL = chr(10)
errs = []


def main():
    print('== batch444: 快照指纹带上日期窗口')

    src = io.open(VM, encoding='utf-8').read()
    old = '                    ' + Q + '${f.nodeCount}-${f.bytes}-${f.maxRowid}' + Q + NL
    new = ('                    // batch444: 按天窗口从 startDate 起算，日期一变缓存必须作废，\n'
           '                    // 否则停聊一周后再打开统计，最近一周的每日趋势会缺失。\n'
           '                    ' + Q + '${f.nodeCount}-${f.bytes}-${f.maxRowid}-$startDate' + Q + NL)
    if 'f.maxRowid}-$startDate' in src:
        print('    %-32s already applied' % '指纹带 startDate')
    else:
        n = src.count(old)
        if n != 1:
            errs.append('指纹锚点 %d (want 1)' % n)
        else:
            io.open(VM, 'w', encoding='utf-8').write(src.replace(old, new, 1))
            print('    %-32s patched' % '指纹带 startDate')

    src = io.open(VM, encoding='utf-8').read()
    if 'f.maxRowid}-$startDate' not in src:
        errs.append('指纹没带上 startDate')
    if 'snapshotStore.read' not in src:
        errs.append('442 的读缓存被弄丢了')
    if src.count('{') != src.count('}'):
        errs.append('StatsVM.kt 花括号不平衡')

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
