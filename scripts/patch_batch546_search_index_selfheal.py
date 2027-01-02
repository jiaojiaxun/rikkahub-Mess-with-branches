#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rh546: 让每条消息都进搜索索引。

用户侧症状：很早以前的聊天记录，搜一个词搜不到。
根因（静态可证）：message_fts 只在"保存会话"时写入。FTS 上线前就存在的会话、
从旧版/官方包导入的会话、以及上次写索引失败的会话，在表里一行都没有；启动时
只有 CREATE TABLE IF NOT EXISTS，没有任何回填。搜索页的"重建索引"能救，但那是
用户得先知道并手动点的一次操作。

本批做四件事，都属于"让索引完整且可信"这同一件事：
1. 新增 message_fts_state(conversation_id, stamped_at) 普通表，记录每个会话的
   索引对应到哪一版内容；
2. indexConversation 改成单事务批量写 + 写状态行，并把每行 update_at 改存消息
   自己的时间（原来存会话时间，导致"最新优先"排的是会话新旧）；
3. 启动后后台按状态表补齐缺索引/落后的会话，分批、可续、失败不炸；
4. 单条消息索引长度 10k -> 40k，长消息尾部也能被搜到。
"""

import io
import sys

NL = chr(10)
TRIPLE = '"' * 3

APP = 'app/src/main/java/me/rerere/rikkahub'
FTS = APP + '/data/db/fts/MessageFtsManager.kt'
REPO = APP + '/data/repository/ConversationRepository.kt'
DI_REPO = APP + '/di/RepositoryModule.kt'
DI_DATA = APP + '/di/DataSourceModule.kt'
MARKERS = 'scripts/verify_apk_markers.py'


def fail(msg):
    print('::error title=rh546::' + msg)
    sys.exit(0)


def read(path):
    return io.open(path, encoding='utf-8').read()


def write(path, text):
    io.open(path, 'w', encoding='utf-8', newline=NL).write(text)


def replace_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        fail(tag + ' anchor count=' + str(n))
    return text.replace(old, new)


STATE_DDL = NL.join([
    'const val MESSAGE_FTS_STATE_CREATE_SQL = ' + TRIPLE,
    '    CREATE TABLE IF NOT EXISTS message_fts_state (',
    '        conversation_id TEXT NOT NULL PRIMARY KEY,',
    '        stamped_at INTEGER NOT NULL',
    '    )',
    TRIPLE,
])

NEW_INDEX_FN = NL.join([
    '    suspend fun indexConversation(conversation: Conversation) = withContext(Dispatchers.IO) {',
    '        appContext?.let { SimpleDictManager.ensureRegistered(it, db) }',
    '        ensureStateTable()',
    '        val conversationId = conversation.id.toString()',
    '        // rh546: 整个会话一次事务提交。原来每插一行就是一次独立写入（各带一次落盘），',
    '        // 500 条消息的会话要落 500 次盘；删旧行与插新行之间被打断还会留下半个索引。',
    '        db.beginTransaction()',
    '        try {',
    '            db.execSQL("DELETE FROM message_fts WHERE conversation_id = ?", arrayOf(conversationId))',
    '            val insert = db.compileStatement(',
    '                "INSERT INTO message_fts(text, node_id, message_id, conversation_id, title, update_at) VALUES (?, ?, ?, ?, ?, ?)"',
    '            )',
    '            conversation.messageNodes.forEach { node ->',
    '                node.messages.forEach { message ->',
    '                    val text = message.extractFtsText()',
    '                    if (text.isNotBlank()) {',
    '                        insert.clearBindings()',
    '                        insert.bindString(1, text)',
    '                        insert.bindString(2, node.id.toString())',
    '                        insert.bindString(3, message.id.toString())',
    '                        insert.bindString(4, conversationId)',
    '                        insert.bindString(5, conversation.title)',
    '                        // rh546: 存这条消息自己的时间，排序才叫"最新/最旧"',
    '                        insert.bindLong(6, message.createdAt.toInstant(TimeZone.currentSystemDefault()).toEpochMilliseconds())',
    '                        insert.executeInsert()',
    '                    }',
    '                }',
    '            }',
    '            // rh546: 状态戳记的是"索引对应的会话内容版本"，自愈用它判断谁落后',
    '            db.execSQL(',
    '                "INSERT OR REPLACE INTO message_fts_state(conversation_id, stamped_at) VALUES (?, ?)",',
    '                arrayOf<Any?>(conversationId, conversation.updateAt.toEpochMilli())',
    '            )',
    '            db.setTransactionSuccessful()',
    '        } finally {',
    '            db.endTransaction()',
    '        }',
    '    }',
])

NEW_DROP_FN = NL.join([
    '    suspend fun dropAndRecreate() = withContext(Dispatchers.IO) {',
    '        appContext?.let { SimpleDictManager.ensureRegistered(it, db) }',
    '        db.execSQL("DROP TABLE IF EXISTS message_fts")',
    '        db.execSQL(MESSAGE_FTS_CREATE_SQL.trimIndent())',
    '        // rh546: 表都重建了，旧状态戳必须一起清掉，否则自愈会以为"已经索引过"',
    '        ensureStateTable()',
    '        db.execSQL("DELETE FROM message_fts_state")',
    '    }',
])

NEW_DELETE_FN = NL.join([
    '    suspend fun deleteConversation(conversationId: String) = withContext(Dispatchers.IO) {',
    '        db.execSQL("DELETE FROM message_fts WHERE conversation_id = ?", arrayOf(conversationId))',
    '        ensureStateTable()',
    '        db.execSQL("DELETE FROM message_fts_state WHERE conversation_id = ?", arrayOf(conversationId))',
    '    }',
])

NEW_DELETE_ALL = NL.join([
    '    suspend fun deleteAll() = withContext(Dispatchers.IO) {',
    '        db.execSQL("DELETE FROM message_fts")',
    '        ensureStateTable()',
    '        db.execSQL("DELETE FROM message_fts_state")',
    '    }',
])

NEW_STAMPS = NL.join([
    '    /**',
    '     * rh546: conversationId 到"这一版索引对应的会话 update_at"。缺行=从没索引过，',
    '     * 落后=索引写完之后会话又改过。启动自愈与重建都用它判断谁该重做。',
    '     */',
    '    suspend fun indexedStamps(): Map<String, Long> = withContext(Dispatchers.IO) {',
    '        ensureStateTable()',
    '        val map = HashMap<String, Long>()',
    '        db.query("SELECT conversation_id, stamped_at FROM message_fts_state").use { cursor ->',
    '            while (cursor.moveToNext()) {',
    '                map[cursor.getString(0)] = cursor.getLong(1)',
    '            }',
    '        }',
    '        map',
    '    }',
    '',
    '    private fun ensureStateTable() {',
    '        if (stateTableReady) return',
    '        synchronized(stateTableLock) {',
    '            if (stateTableReady) return',
    '            db.execSQL(MESSAGE_FTS_STATE_CREATE_SQL.trimIndent())',
    '            stateTableReady = true',
    '        }',
    '    }',
    '',
])

NEW_REPO_FUNCS = NL.join([
    '',
    '    /**',
    '     * rh546: 搜索索引自愈。按状态表找出"没索引过 / 索引落后于会话内容"的会话，',
    '     * 一次补 limit 个，返回还剩多少个。老聊天记录搜不到就是靠这一步救回来的。',
    '     */',
    '    suspend fun repairSearchIndexOnce(limit: Int = 12): Int {',
    '        val stamps = try {',
    '            messageFtsManager.indexedStamps()',
    '        } catch (e: kotlinx.coroutines.CancellationException) {',
    '            throw e',
    '        } catch (e: Exception) {',
    '            Log.w(TAG, "repairSearchIndex: cannot read index state", e)',
    '            return 0',
    '        }',
    '        val backlog = ArrayList<String>()',
    '        try {',
    '            database.openHelper.readableDatabase.query(',
    '                "SELECT id, update_at FROM conversationentity ORDER BY update_at DESC"',
    '            ).use { cursor ->',
    '                while (cursor.moveToNext()) {',
    '                    val id = cursor.getString(0)',
    '                    val updateAt = cursor.getLong(1)',
    '                    val stamped = stamps[id]',
    '                    if (stamped == null || stamped < updateAt) backlog.add(id)',
    '                }',
    '            }',
    '        } catch (e: Exception) {',
    '            Log.w(TAG, "repairSearchIndex: cannot list conversations", e)',
    '            return 0',
    '        }',
    '        if (backlog.isEmpty()) return 0',
    '        var repaired = 0',
    '        for (id in backlog.subList(0, minOf(limit, backlog.size))) {',
    '            val entity = try {',
    '                conversationDAO.getConversationById(id)',
    '            } catch (e: Exception) {',
    '                null',
    '            } ?: continue',
    '            val nodes = loadMessageNodes(entity.id)',
    '            val conversation = conversationEntityToConversation(entity, nodes)',
    '            try {',
    '                messageFtsManager.indexConversation(conversation)',
    '                repaired++',
    '            } catch (e: kotlinx.coroutines.CancellationException) {',
    '                throw e',
    '            } catch (e: Exception) {',
    '                Log.w(TAG, "repairSearchIndex: index failed", e)',
    '            }',
    '        }',
    '        return backlog.size - repaired',
    '    }',
    '',
    '    /**',
    '     * rh546: 循环补到没有欠账为止（每轮 12 个，轮间让出 200ms 给前台）。',
    '     * 单轮失败就整体停下，下次冷启动接着补，不阻塞首屏。',
    '     */',
    '    suspend fun repairSearchIndexLoop(maxRounds: Int = 80) {',
    '        var round = 0',
    '        while (round < maxRounds) {',
    '            val remaining = try {',
    '                repairSearchIndexOnce()',
    '            } catch (e: kotlinx.coroutines.CancellationException) {',
    '                throw e',
    '            } catch (e: Exception) {',
    '                Log.w(TAG, "repairSearchIndexLoop stopped", e)',
    '                return',
    '            }',
    '            if (remaining <= 0) return',
    '            round++',
    '            delay(200L)',
    '        }',
    '    }',
])


def patch_fts(path):
    text = read(path)
    if 'rh546' in text:
        return

    text = replace_once(
        text,
        NL.join([
            "        tokenize = 'simple'",
            '    )',
            TRIPLE,
        ]),
        NL.join([
            "        tokenize = 'simple'",
            '    )',
            TRIPLE,
            '',
            '// rh546: 每个会话的索引版本戳。普通表，不用虚拟表，避免动 FTS schema。',
            STATE_DDL,
        ]),
        'fts.ddl',
    )

    text = replace_once(
        text,
        '    private val db get() = database.openHelper.writableDatabase',
        NL.join([
            '    private val db get() = database.openHelper.writableDatabase',
            '',
            '    // rh546: 状态表只建一次；进程内单例，所以用实例级标记',
            '    @Volatile',
            '    private var stateTableReady = false',
            '    private val stateTableLock = Any()',
        ]),
        'fts.fields',
    )

    text = replace_once(
        text,
        NL.join([
            '    suspend fun dropAndRecreate() = withContext(Dispatchers.IO) {',
            '        appContext?.let { SimpleDictManager.ensureRegistered(it, db) }',
            '        db.execSQL("DROP TABLE IF EXISTS message_fts")',
            '        db.execSQL(MESSAGE_FTS_CREATE_SQL.trimIndent())',
            '    }',
        ]),
        NEW_DROP_FN,
        'fts.drop',
    )

    text = replace_once(
        text,
        NL.join([
            '    suspend fun indexConversation(conversation: Conversation) = withContext(Dispatchers.IO) {',
            '        appContext?.let { SimpleDictManager.ensureRegistered(it, db) }',
            '        val conversationId = conversation.id.toString()',
            '        db.execSQL("DELETE FROM message_fts WHERE conversation_id = ?", arrayOf(conversationId))',
            '        conversation.messageNodes.forEach { node ->',
            '            node.messages.forEach { message ->',
            '                val text = message.extractFtsText()',
            '                if (text.isNotBlank()) {',
            '                    db.execSQL(',
            '                        "INSERT INTO message_fts(text, node_id, message_id, conversation_id, title, update_at) VALUES (?, ?, ?, ?, ?, ?)",',
            '                        arrayOf(',
            '                            text,',
            '                            node.id.toString(),',
            '                            message.id.toString(),',
            '                            conversationId,',
            '                            conversation.title,',
            '                            conversation.updateAt.toEpochMilli().toString(),',
            '                        )',
            '                    )',
            '                }',
            '            }',
            '        }',
            '    }',
        ]),
        NEW_INDEX_FN,
        'fts.index',
    )

    text = replace_once(
        text,
        NL.join([
            '    suspend fun deleteConversation(conversationId: String) = withContext(Dispatchers.IO) {',
            '        db.execSQL("DELETE FROM message_fts WHERE conversation_id = ?", arrayOf(conversationId))',
            '    }',
        ]),
        NEW_DELETE_FN,
        'fts.delete',
    )

    text = replace_once(
        text,
        NL.join([
            '    suspend fun deleteAll() = withContext(Dispatchers.IO) {',
            '        db.execSQL("DELETE FROM message_fts")',
            '    }',
        ]),
        NEW_DELETE_ALL,
        'fts.deleteAll',
    )

    text = replace_once(
        text,
        '    suspend fun search(',
        NEW_STAMPS + '    suspend fun search(',
        'fts.stamps',
    )

    text = replace_once(
        text,
        '        .take(10_000)',
        NL.join([
            '        // rh546: 10k 太短，长回答的尾巴（结论、链接）原来根本不在索引里',
            '        .take(40_000)',
        ]),
        'fts.take',
    )

    text = replace_once(
        text,
        'import java.time.Instant',
        NL.join([
            'import kotlinx.datetime.TimeZone',
            'import kotlinx.datetime.toInstant',
            'import java.time.Instant',
        ]),
        'fts.imports',
    )

    write(path, text)


def patch_data_source(path):
    text = read(path)
    if 'rh546' in text:
        return
    old = '                        db.execSQL(me.rerere.rikkahub.data.db.fts.MESSAGE_FTS_CREATE_SQL.trimIndent())'
    new = NL.join([
        '                        db.execSQL(me.rerere.rikkahub.data.db.fts.MESSAGE_FTS_CREATE_SQL.trimIndent())',
        '                        // rh546: 索引版本戳表，普通表，随库一起建',
        '                        db.execSQL(me.rerere.rikkahub.data.db.fts.MESSAGE_FTS_STATE_CREATE_SQL.trimIndent())',
    ])
    text = replace_once(text, old, new, 'data.onOpen')
    write(path, text)


def patch_repository(path):
    text = read(path)
    if 'rh546' in text:
        return

    text = replace_once(
        text,
        'import kotlinx.coroutines.flow.Flow',
        NL.join([
            'import kotlinx.coroutines.delay',
            'import kotlinx.coroutines.flow.Flow',
        ]),
        'repo.imports',
    )

    old = NL.join([
        '    suspend fun searchMessages(',
        '        keyword: String,',
        '        sort: MessageSearchSort = MessageSearchSort.RELEVANCE,',
        '    ) = messageFtsManager.search(keyword, sort)',
    ])
    new = NL.join([
        '    suspend fun searchMessages(',
        '        keyword: String,',
        '        sort: MessageSearchSort = MessageSearchSort.RELEVANCE,',
        '    ) = messageFtsManager.search(keyword, sort)',
    ]) + NEW_REPO_FUNCS
    text = replace_once(text, old, new, 'repo.searchMessages')

    write(path, text)


def patch_di_repo(path):
    text = read(path)
    if 'rh546' in text:
        return
    text = replace_once(
        text,
        'import java.io.File',
        NL.join([
            'import kotlinx.coroutines.Dispatchers',
            'import kotlinx.coroutines.launch',
            'import me.rerere.rikkahub.AppScope',
            'import java.io.File',
        ]),
        'di.imports',
    )
    old = NL.join([
        '    single {',
        '        ConversationRepository(get(), get(), get(), get(), get(), get(), get())',
        '    }',
    ])
    new = NL.join([
        '    single {',
        '        val conversationRepository = ConversationRepository(get(), get(), get(), get(), get(), get(), get())',
        '        // rh546: 冷启动后台补齐搜索索引。老会话在 message_fts 里一行都没有，',
        '        // 不补的话用户搜任何词都搜不到；这里只在 IO 线程慢慢补，不挡首屏。',
        '        get<AppScope>().launch(Dispatchers.IO) {',
        '            conversationRepository.repairSearchIndexLoop()',
        '        }',
        '        conversationRepository',
        '    }',
    ])
    text = replace_once(text, old, new, 'di.single')
    write(path, text)


def patch_markers(path):
    text = read(path)
    if 'rh546' in text:
        return
    head = 'MARKERS = ['
    if text.count(head) != 1:
        fail('markers.head')
    i = text.index(head)
    j = text.index(NL + ']', i)
    add = NL.join([
        '',
        '    # rh546: 索引自愈。message_fts_state 是活 SQL 字符串，R8 剥不掉',
        "    ('rh546 search index state table', 'message_fts_state'),",
    ])
    write(path, text[:j] + add + text[j:])
def main():
    if all('rh546' in read(p) for p in (FTS, DI_DATA, REPO, DI_REPO, MARKERS)):
        print('SKIP rh546 (already applied)')
        sys.exit(0)

    patch_fts(FTS)
    patch_data_source(DI_DATA)
    patch_repository(REPO)
    patch_di_repo(DI_REPO)
    patch_markers(MARKERS)

    for path in (FTS, DI_DATA, REPO, DI_REPO, MARKERS):
        body = read(path)
        if 'rh546' not in body:
            fail('marker missing after patch: ' + path)
    print('RESULT:OK rh546')


if __name__ == '__main__':
    main()
