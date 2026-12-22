'''batch443: 备份导出提速（不写 Rust，纯 Java 层三处改动）

改前: ZipOutputStream 用默认 deflate（level 6）+ 16 KB 缓冲；图片/音频/视频这些本来就是
      压缩格式的文件，还要被 deflate 从头到尾硬压一遍，导出几十 MB 的备份时 CPU 全耗在这。
改后:
  1) 压缩级别降到 BEST_SPEED（level 1），数据库快照这种文本收益大、速度快数倍；
  2) 已经是压缩格式的扩展名（jpg/png/mp4/mp3/zip/apk/pdf…）直接 STORED，不再 deflate；
  3) ZIP 写盘外面套 256 KB BufferedOutputStream，减少小 write 的系统调用。
这三处不改格式、不改恢复逻辑，产出的 ZIP 仍能被自己解析，也能被官方导入器读。

effects: 只影响「导出备份」这条路径的耗时与文件大小，不影响备份内容。
'''
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FILE = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/data/sync/webdav/WebDavSync.kt')
NL = chr(10)
errs = []


def edit(path, old, new, label, skip_if=None):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-32s already applied' % label)
        return
    n = src.count(old)
    if n != 1:
        errs.append('%s: anchor %d (want 1)' % (label, n))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, 1))
    print('    %-32s patched' % label)


def main():
    print('== batch443: 备份导出提速')

    edit(FILE,
         'import java.io.File' + NL,
         'import java.io.BufferedOutputStream' + NL + 'import java.io.File' + NL,
         'import BufferedOutputStream', skip_if='BufferedOutputStream')

    edit(FILE,
         'import java.util.zip.ZipEntry' + NL,
         'import java.util.zip.CRC32' + NL + 'import java.util.zip.Deflater' + NL +
         'import java.util.zip.ZipEntry' + NL,
         'import CRC32/Deflater', skip_if='java.util.zip.CRC32')

    edit(FILE,
         'private const val COPY_BUFFER_SIZE = 16 * 1024' + NL,
         'private const val COPY_BUFFER_SIZE = 16 * 1024' + NL +
         '// batch443: 导出提速用的大缓冲，和压缩级别一起决定 ZIP 写入的吞吐。' + NL +
         'private const val ZIP_BUFFER_SIZE = 256 * 1024' + NL +
         '// 这些扩展名本身已经是压缩格式，再 deflate 一遍只烧 CPU 几乎不缩体积。' + NL +
         'private val STORE_AS_IS_EXTENSIONS = setOf(' + NL +
         '    ' + chr(34) + 'jpg' + chr(34) + ', ' + chr(34) + 'jpeg' + chr(34) + ', ' +
         chr(34) + 'png' + chr(34) + ', ' + chr(34) + 'webp' + chr(34) + ', ' +
         chr(34) + 'gif' + chr(34) + ', ' + chr(34) + 'heic' + chr(34) + ', ' +
         chr(34) + 'avif' + chr(34) + ',' + NL +
         '    ' + chr(34) + 'mp4' + chr(34) + ', ' + chr(34) + 'm4v' + chr(34) + ', ' +
         chr(34) + 'mov' + chr(34) + ', ' + chr(34) + 'webm' + chr(34) + ', ' +
         chr(34) + 'mkv' + chr(34) + ',' + NL +
         '    ' + chr(34) + 'mp3' + chr(34) + ', ' + chr(34) + 'm4a' + chr(34) + ', ' +
         chr(34) + 'aac' + chr(34) + ', ' + chr(34) + 'ogg' + chr(34) + ', ' +
         chr(34) + 'opus' + chr(34) + ', ' + chr(34) + 'flac' + chr(34) + ',' + NL +
         '    ' + chr(34) + 'zip' + chr(34) + ', ' + chr(34) + 'apk' + chr(34) + ', ' +
         chr(34) + 'gz' + chr(34) + ', ' + chr(34) + 'pdf' + chr(34) + ',' + NL +
         ')' + NL,
         '加 ZIP 常量', skip_if='ZIP_BUFFER_SIZE')

    edit(FILE,
         '            ZipOutputStream(FileOutputStream(backupFile)).use { zip ->' + NL,
         '            ZipOutputStream(BufferedOutputStream(FileOutputStream(backupFile), ZIP_BUFFER_SIZE))' + NL +
         '                .use { zip ->' + NL +
         '                zip.setLevel(Deflater.BEST_SPEED)' + NL,
         'ZIP 用大缓冲 + 最快压缩', skip_if='setLevel(Deflater.BEST_SPEED)')

    edit(FILE,
         NL.join([
             '    private fun addFileToZip(',
             '        zip: ZipOutputStream,',
             '        file: File,',
             '        entryName: String,',
             '        onBytes: (Long) -> Unit,',
             '    ) {',
         ]),
         NL.join([
             '    private fun addFileToZip(',
             '        zip: ZipOutputStream,',
             '        file: File,',
             '        entryName: String,',
             '        onBytes: (Long) -> Unit,',
             '    ) {',
             '        if (shouldStoreAsIs(entryName) &&',
             '            addStoredFileToZip(zip, file, entryName, onBytes)',
             '        ) {',
             '            return',
             '        }',
         ]),
         '媒体文件走 STORED', skip_if='shouldStoreAsIs')

    edit(FILE,
         '            val buffer = ByteArray(COPY_BUFFER_SIZE)' + NL,
         '            val buffer = ByteArray(ZIP_BUFFER_SIZE)' + NL,
         'deflate 路径换大缓冲', skip_if='ByteArray(ZIP_BUFFER_SIZE)')

    edit(FILE,
         '    /**' + NL + '     * Standalone copy of the live database in this build' + "'" + 's own schema.',
         NL.join([
             '    /** batch443: 已经是压缩格式的内容再 deflate 一遍只会白烧 CPU。 */',
             '    private fun shouldStoreAsIs(entryName: String): Boolean {',
             '        val ext = entryName.substringAfterLast(' + "'" + '.' + "'" + ', ' + chr(34) + chr(34) + ').lowercase()',
             '        return ext.isNotEmpty() && ext in STORE_AS_IS_EXTENSIONS',
             '    }',
             '',
             '    /**',
             '     * batch443: STORED 条目必须提前给出 size 与 crc32，所以先流式算一遍 CRC 再写；',
             '     * 两趟都是流式读，不把文件读进内存。',
             '     */',
             '    private fun addStoredFileToZip(',
             '        zip: ZipOutputStream,',
             '        file: File,',
             '        entryName: String,',
             '        onBytes: (Long) -> Unit,',
             '    ): Boolean {',
             '        val crc = CRC32()',
             '        val buffer = ByteArray(ZIP_BUFFER_SIZE)',
             '        var measured = 0L',
             '        FileInputStream(file).use { input ->',
             '            while (true) {',
             '                val read = input.read(buffer)',
             '                if (read <= 0) break',
             '                crc.update(buffer, 0, read)',
             '                measured += read',
             '            }',
             '        }',
             '        // 算 CRC 期间文件被改写（比如还在写的录像），退回 deflate，宁慢不坏包。',
             '        if (measured <= 0L || measured != file.length()) return false',
             '        val entry = ZipEntry(entryName).apply {',
             '            method = ZipEntry.STORED',
             '            size = measured',
             '            compressedSize = measured',
             '            this.crc = crc.value',
             '        }',
             '        var written = 0L',
             '        FileInputStream(file).use { input ->',
             '            zip.putNextEntry(entry)',
             '            while (true) {',
             '                val read = input.read(buffer)',
             '                if (read <= 0) break',
             '                zip.write(buffer, 0, read)',
             '                onBytes(read.toLong())',
             '                written += read',
             '            }',
             '            zip.closeEntry()',
             '        }',
             '        return written == measured',
             '    }',
             '',
             '    /**',
             '     * Standalone copy of the live database in this build' + "'" + 's own schema.',
         ]),
         '加 store 写入与判定', skip_if='private fun addStoredFileToZip(')

    src = io.open(FILE, encoding='utf-8').read()
    if src.count('{') != src.count('}'):
        errs.append('WebDavSync.kt 花括号不平衡')
    if src.count('(') != src.count(')'):
        errs.append('WebDavSync.kt 圆括号不平衡')
    for marker in ('setLevel(Deflater.BEST_SPEED)', 'shouldStoreAsIs', 'addStoredFileToZip',
                   'ZIP_BUFFER_SIZE', 'ZipEntry.STORED'):
        if marker not in src:
            errs.append('缺 ' + marker)

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
