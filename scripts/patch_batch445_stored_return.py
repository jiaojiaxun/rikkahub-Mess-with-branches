'''batch445: 给 443 的 STORED 分支补一个防御性返回

443 里 addStoredFileToZip 写完条目后 `return written == measured`。问题在于此时条目已经
进了 ZIP 流：一旦真出现 written != measured，调用方会拿到 false 并改走 deflate 路径，
同一个 entryName 再写一次——ZIP 里出现重复条目，解包工具行为不确定。
长度不符的情况 closeEntry() 本身会抛 ZipException，轮不到这个返回值；所以这里统一返回 true。
'''
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FILE = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt')
NL = chr(10)
errs = []


def main():
    print('== batch445: STORED 分支返回值收口')
    src = io.open(FILE, encoding='utf-8').read()
    old = '        return written == measured' + NL
    new = ('        // batch445: 条目已经写进 ZIP 流了，这里再返回 false 会让调用方用 deflate 写同名条目，' + NL +
           '        // 得到一个有重复 entry 的包；长度不符的情况 closeEntry() 自己会抛异常。' + NL +
           '        return true' + NL)
    if 'batch445: 条目已经写进 ZIP 流了' in src:
        print('    %-32s already applied' % 'STORED 返回 true')
    else:
        n = src.count(old)
        if n != 1:
            errs.append('返回值锚点 %d (want 1)' % n)
        else:
            io.open(FILE, 'w', encoding='utf-8').write(src.replace(old, new, 1))
            print('    %-32s patched' % 'STORED 返回 true')

    src = io.open(FILE, encoding='utf-8').read()
    if 'return written == measured' in src:
        errs.append('旧返回值还在')
    if 'var written = 0L' not in src:
        errs.append('written 计数被误删')
    if src.count('{') != src.count('}'):
        errs.append('WebDavSync.kt 花括号不平衡')

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
