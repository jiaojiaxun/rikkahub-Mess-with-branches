#!/usr/bin/env python3
"""rh524: 导入/恢复备份时那一堆"改动"不该进操作日志。

现场：备份与恢复 → 同步助手里，恢复一次备份就刷出十几条"新增模型供应商：xxx 等 57 个""删除模型供应商 12 个"
"切换主题""新增 MCP 服务"，全都同一秒。这些不是用户操作，是恢复过程把整份设置整体覆盖造成的差异。

做法：给 OpsJournal 加一个"静默计数"（可重入，成对 begin/end，异常路径 finally 兜住），
在恢复/导入的 5 条设置写入路径外面套一层 quietImport。记录函数在最前面就返回，
连"开 30 分钟同步轮"的计时都不碰——否则恢复完立刻多一轮空同步。

覆盖的路径（全部在 BackupVM 里，一个文件改完）：
  1) WebDAV 恢复      webDavSync.restore(...)
  2) 本地文件恢复     webDavSync.restoreFromLocalFile(...)
  3) S3 恢复          s3Sync.restoreFromS3(...)
  4) 合并恢复的应用   webDavSync.applyMergeRestore(...) { ... }
  5) ChatBox 导入     settingsStore.update(providers = result.providers + ...)
  6) Cherry Studio    updateSettings(...) -> 改走 updateSettingsQuiet(...)

不动的地方：备份（导出）不动，它本来就不写设置；用户手动改设置照旧记录。
零反斜杠：换行一律 chr(10)。
"""

import io
import os

NL = chr(10)
ROOT = os.getcwd()
OPS = 'app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt'
VM = 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup/BackupVM.kt'
CARD = 'app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt'

Q3 = chr(39) * 3


def read(p):
    return io.open(os.path.join(ROOT, p), encoding='utf-8').read()


def write(p, t):
    io.open(os.path.join(ROOT, p), 'w', encoding='utf-8').write(t)


def wrap_statement(text, callee, anchor_after=None):
    """把 callee 那一条调用语句整体包进 OpsJournal.quietImport { ... }。"""
    if anchor_after is None:
        pos = text.find(callee)
    else:
        a = text.find(anchor_after)
        pos = text.rfind(callee, 0, a + len(anchor_after)) if a >= 0 else -1
    if pos < 0:
        return text, 'anchor-miss:' + callee
    line_start = text.rfind(NL, 0, pos) + 1
    indent = text[line_start:pos]
    if indent.strip():
        return text, 'not-line-start:' + callee
    paren = text.find('(', pos)
    depth = 0
    j = paren
    while j < len(text):
        c = text[j]
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                break
        j += 1
    end = j + 1
    k = end
    while k < len(text) and text[k] in ' ':
        k += 1
    if k < len(text) and text[k] == '{':
        depth = 0
        while k < len(text):
            c = text[k]
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    break
            k += 1
        end = k + 1
    block = text[line_start:end]
    inner = ''.join('    ' + ln + NL for ln in block.split(NL))
    wrapped = indent + 'OpsJournal.quietImport {' + NL + inner + indent + '}'
    return text[:line_start] + wrapped + text[end:], 'ok'


QUIET_API = '''    // rh524: 静默计数——导入/恢复备份期间整段不记操作。
    // 用计数而不是布尔：合并恢复会在恢复里再套一层，布尔会被内层提前解除。
    private val importDepth = java.util.concurrent.atomic.AtomicInteger(0)

    fun beginImport() {
        importDepth.incrementAndGet()
    }

    fun endImport() {
        // 只会成对调用；万一某条异常路径漏减，也不许掉成负数把静默变成漏记
        while (true) {
            val now = importDepth.get()
            if (now <= 0) return
            if (importDepth.compareAndSet(now, now - 1)) return
        }
    }

    fun isImporting(): Boolean = importDepth.get() > 0

    /** 导入/恢复期间的设置写入：不是用户操作，不进日志、不开同步计时。 */
    suspend fun <T> quietImport(block: suspend () -> T): T {
        beginImport()
        try {
            return block()
        } finally {
            endImport()
        }
    }

'''


def patch_ops_journal():
    t = read(OPS)
    if 'rh524' in t:
        print('SKIP rh524 OpsJournal (already applied)')
        return
    anchor = '    /** 记一条操作；context 可为空'
    if anchor not in t:
        print('::warning title=rh524::OpsJournal anchor miss')
        return
    t = t.replace(anchor, QUIET_API + anchor, 1)
    rec = '    fun record(context: Context?, kind: String, detail: String) {'
    if rec not in t:
        print('::warning title=rh524::record anchor miss')
        return
    t = t.replace(rec, rec + NL + '        if (isImporting()) return', 1)
    write(OPS, t)
    print('rh524: OpsJournal quiet API installed')


def patch_vm():
    t = read(VM)
    if 'rh524' in t:
        print('SKIP rh524 BackupVM (already applied)')
        return
    # 0) 带静默的设置写入通道（Cherry Studio 的导入不是 suspend 函数，只能走这条）
    decl = '    fun updateSettings(settings: Settings) {'
    if decl not in t:
        print('::warning title=rh524::updateSettings anchor miss')
        return
    quiet = (
        '    // rh524: 导入别家备份时用这条——写设置的过程不对操作日志可见' + NL
        + '    fun updateSettingsQuiet(settings: Settings) {' + NL
        + '        viewModelScope.launch {' + NL
        + '            OpsJournal.quietImport { settingsStore.update(settings) }' + NL
        + '        }' + NL
        + '    }' + NL + NL
    )
    t = t.replace(decl, quiet + decl, 1)

    misses = []
    steps = [
        ('webDavSync.restore(', None),
        ('webDavSync.restoreFromLocalFile(', None),
        ('s3Sync.restoreFromS3(', None),
        ('webDavSync.applyMergeRestore(', None),
        ('settingsStore.update(', 'providers = result.providers + settings.value.providers'),
    ]
    for callee, after in steps:
        t, res = wrap_statement(t, callee, after)
        if res != 'ok':
            misses.append(callee + ' -> ' + res)

    # Cherry Studio：换成带静默的通道
    cherry = ('        updateSettings(' + NL
              + '            settings.value.copy(' + NL
              + '                providers = importProviders + settings.value.providers,')
    if cherry in t:
        t = t.replace(cherry, cherry.replace('updateSettings(', 'updateSettingsQuiet(', 1), 1)
    else:
        misses.append('updateSettings cherry')

    write(VM, t)
    if misses:
        print('::warning title=rh524::partial ' + '; '.join(misses))
    print('rh524: BackupVM wrapped')


def patch_card():
    t = read(CARD)
    old = '这一轮从第一次操作起满 30 分钟同步一次，只传这份操作日志（几 KB）。'
    new = '这一轮从第一次操作起满 30 分钟同步一次，只传这份操作日志（几 KB）。导入或恢复备份时顺带改掉的那些不算你的操作，不记。'
    if new in t:
        print('SKIP rh524 card copy (already applied)')
        return
    if old not in t:
        print('::warning title=rh524::card anchor miss')
        return
    write(CARD, t.replace(old, new, 1))
    print('rh524: card copy updated')


MARKER_LABEL = 'import quiet journal'
MARKER_NEEDLE = '导入或恢复备份时顺带改掉的那些不算你的操作'


def patch_marker():
    p = 'scripts/verify_apk_markers.py'
    t = read(p)
    if MARKER_LABEL in t:
        print('SKIP rh524 marker (already present)')
        return
    lines = t.split(NL)
    last = -1
    for i, ln in enumerate(lines):
        if ln.startswith('    (') and ln.rstrip().endswith('),'):
            last = i
    if last < 0:
        print('::warning title=rh524::marker table anchor miss')
        return
    row = '    (' + chr(39) + MARKER_LABEL + chr(39) + ', ' + chr(39) + MARKER_NEEDLE + chr(39) + '),'
    lines.insert(last + 1, row)
    write(p, NL.join(lines))
    print('rh524: marker appended')


patch_ops_journal()
patch_vm()
patch_card()
patch_marker()
