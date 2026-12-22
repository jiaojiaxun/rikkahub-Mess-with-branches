'''batch442: 统计页加一层快照缓存——第二次打开直接读结果，不再重扫

改前: 每次打开统计页都要把全部 messages 扫一遍（batch441 已经把它从三遍变一遍，但仍随
      消息总量线性增长，重度用户还是要等）。
改后: 先用一条极便宜的指纹查询（节点数 + messages 总长度 + 最大 rowid）判断数据有没有变；
      没变就直接读上次算好的快照（毫秒级），变了才重扫，扫完把结果写成快照；读写都包在
      runCatching 里，任何异常都退回「重扫」这条原有路径，不会因为缓存挂了就不出统计。

两个 Kotlin 文件原样放在 scripts/batch442/ 下，这里只负责拷到位 + 做几处小改动，
避免在 Python 里拼一大段 Kotlin。
effects: 只在统计页生效，不动消息写入路径、不改数据库 schema。
'''
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PAYLOAD = os.path.join(HERE, 'batch442')
DAO = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/data/db/dao/MessageNodeDAO.kt')
STORE = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/data/db/StatsSnapshotStore.kt')
VM = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/stats/StatsVM.kt')
DI = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/di/AppModule.kt')
TEST = os.path.join(ROOT, 'app/src/test/java/me/rerere/rikkahub/data/db/StatsSnapshotStoreTest.kt')
Q = chr(34)
NL = chr(10)
errs = []


def edit(path, old, new, label, skip_if=None, count=1):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-32s already applied' % label)
        return
    n = src.count(old)
    if n != count:
        errs.append('%s: anchor %d (want %d)' % (label, n, count))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, count))
    print('    %-32s patched' % label)


def copy_payload(src, dst, label):
    if os.path.exists(dst) and 'batch442' in io.open(dst, encoding='utf-8').read():
        print('    %-32s already applied' % label)
        return
    body = io.open(src, encoding='utf-8').read()
    d = os.path.dirname(dst)
    if not os.path.isdir(d):
        os.makedirs(d)
    io.open(dst, 'w', encoding='utf-8').write(body)
    print('    %-32s copied' % label)


def main():
    print('== batch442: 统计快照缓存')

    edit(DAO,
         NL.join([
             '    suspend fun getMessagePage(limit: Int, offset: Int): List<MessagePageRow>',
             '}',
         ]),
         NL.join([
             '    suspend fun getMessagePage(limit: Int, offset: Int): List<MessagePageRow>',
             '',
             '    // batch442: 极便宜的指纹查询，判断统计快照还能不能用',
             '    @Query(',
             '        ' + Q + 'SELECT COUNT(*) AS nodeCount, ' + Q + ' +',
             '            ' + Q + 'COALESCE(SUM(LENGTH(messages)), 0) AS bytes, ' + Q + ' +',
             '            ' + Q + 'COALESCE(MAX(rowid), 0) AS maxRowid ' + Q + ' +',
             '            ' + Q + 'FROM message_node' + Q,
             '    )',
             '    suspend fun getScanFingerprint(): ScanFingerprint',
             '}',
             '',
             '/** batch442: 数据没变就不用重扫。 */',
             'data class ScanFingerprint(',
             '    val nodeCount: Long,',
             '    val bytes: Long,',
             '    val maxRowid: Long,',
             ')',
         ]),
         'DAO 加指纹查询', skip_if='getScanFingerprint')

    copy_payload(os.path.join(PAYLOAD, 'StatsSnapshotStore.kt'), STORE, '放 StatsSnapshotStore')

    edit(VM,
         'import me.rerere.rikkahub.data.db.StatsScanAccumulator' + NL,
         'import me.rerere.rikkahub.data.db.StatsScanAccumulator' + NL +
         'import me.rerere.rikkahub.data.db.StatsSnapshot' + NL +
         'import me.rerere.rikkahub.data.db.StatsSnapshotDay' + NL +
         'import me.rerere.rikkahub.data.db.StatsSnapshotRow' + NL +
         'import me.rerere.rikkahub.data.db.StatsSnapshotStore' + NL,
         'VM 导入快照类型', skip_if='StatsSnapshotStore')

    edit(VM,
         '    private val settingsStore: SettingsStore,' + NL + ') : ViewModel() {',
         '    private val settingsStore: SettingsStore,' + NL +
         '    private val snapshotStore: StatsSnapshotStore,' + NL + ') : ViewModel() {',
         'VM 注入快照缓存', skip_if='snapshotStore: StatsSnapshotStore')

    old_head = NL.join([
        '                val scan = StatsScanAccumulator(startDate)',
        '                var offset = 0',
        '                var scanned = 0',
    ])
    new_head = NL.join([
        '                val fingerprint = runCatching {',
        '                    val f = messageNodeDAO.getScanFingerprint()',
        '                    ' + Q + '${f.nodeCount}-${f.bytes}-${f.maxRowid}' + Q,
        '                }.getOrNull()',
        '                val cached = fingerprint?.let { snapshotStore.read(it) }',
        '                if (cached != null) {',
        '                    publishProgress(',
        '                        UsageSummaryStage.LOADING_USAGE,',
        '                        0.54f,',
        '                        ' + Q + '读取上次的统计快照' + Q + ',',
        '                    )',
        '                    val cachedDaily = cached.dayCounts()',
        '                        .mapNotNull { entry ->',
        '                            runCatching { LocalDate.parse(entry.day) to entry.count }.getOrNull()',
        '                        }',
        '                        .toMap()',
        '                    Triple(cachedDaily, cached.tokenStats(), cached.usageRows())',
        '                } else {',
        '                val scan = StatsScanAccumulator(startDate)',
        '                var offset = 0',
        '                var scanned = 0',
    ])
    edit(VM, old_head, new_head, 'VM 先查快照', skip_if='snapshotStore.read')

    old_tail = NL.join([
        '                } else {',
        '                    parsed',
        '                }',
        '            }',
    ])
    new_tail = NL.join([
        '                } else {',
        '                    parsed',
        '                }.let { result ->',
        '                    if (fingerprint != null && result.second.totalMessages > 0) {',
        '                        snapshotStore.write(',
        '                            StatsSnapshot(',
        '                                version = 1,',
        '                                fingerprint = fingerprint,',
        '                                totalMessages = result.second.totalMessages,',
        '                                promptTokens = result.second.promptTokens,',
        '                                completionTokens = result.second.completionTokens,',
        '                                cachedTokens = result.second.cachedTokens,',
        '                                days = result.first.entries.map {',
        '                                    StatsSnapshotDay(it.key.toString(), it.value)',
        '                                },',
        '                                rows = result.third.map {',
        '                                    StatsSnapshotRow(',
        '                                        conversationId = it.conversationId,',
        '                                        modelId = it.modelId,',
        '                                        day = it.day,',
        '                                        messageCount = it.messageCount,',
        '                                        promptTokens = it.promptTokens,',
        '                                        completionTokens = it.completionTokens,',
        '                                        cachedTokens = it.cachedTokens,',
        '                                    )',
        '                                },',
        '                            )',
        '                        )',
        '                    }',
        '                    result',
        '                }',
        '                }',
        '            }',
    ])
    edit(VM, old_tail, new_tail, 'VM 扫完写快照', skip_if='snapshotStore.write')

    edit(DI,
         'val appModule = module {' + NL,
         'val appModule = module {' + NL +
         '    // batch442: 统计快照落在缓存目录，坏了也只是重扫一次' + NL +
         '    single {' + NL +
         '        me.rerere.rikkahub.data.db.StatsSnapshotStore(' + NL +
         '            java.io.File(get<android.content.Context>().cacheDir, ' +
         Q + 'stats_snapshot.json' + Q + ')' + NL +
         '        )' + NL +
         '    }' + NL,
         'DI 注册快照缓存', skip_if='StatsSnapshotStore')

    copy_payload(os.path.join(PAYLOAD, 'StatsSnapshotStoreTest.kt'), TEST, '放快照单测')

    wf = os.path.join(ROOT, '.github/workflows/build-apk.yml')
    edit(wf,
         "            --tests 'me.rerere.rikkahub.data.db.StatsScanTest' \\" + NL,
         "            --tests 'me.rerere.rikkahub.data.db.StatsScanTest' \\" + NL +
         "            --tests 'me.rerere.rikkahub.data.db.StatsSnapshotStoreTest' \\" + NL,
         'CI 里跑快照单测', skip_if='StatsSnapshotStoreTest')

    # 自检
    for path in (STORE, VM, TEST, DAO):
        s = io.open(path, encoding='utf-8').read()
        if s.count('{') != s.count('}'):
            errs.append('%s 花括号不平衡' % os.path.basename(path))
        if s.count('(') != s.count(')'):
            errs.append('%s 圆括号不平衡' % os.path.basename(path))
    vm = io.open(VM, encoding='utf-8').read()
    for marker in ('snapshotStore.read', 'snapshotStore.write', 'getScanFingerprint',
                   '读取上次的统计快照', 'Triple(cachedDaily'):
        if marker not in vm:
            errs.append('VM 缺 ' + marker)
    if 'private val snapshotStore: StatsSnapshotStore' not in vm:
        errs.append('VM 构造参数没加 snapshotStore')
    dao = io.open(DAO, encoding='utf-8').read()
    if 'data class ScanFingerprint' not in dao:
        errs.append('ScanFingerprint 没落地')
    di = io.open(DI, encoding='utf-8').read()
    if 'StatsSnapshotStore(' not in di:
        errs.append('DI 没注册')

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
