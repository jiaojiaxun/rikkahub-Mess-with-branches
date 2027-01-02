# -*- coding: utf-8 -*-
# rh540-a2（2/6）：第 2 部分——把远端包里的会话按 id 补齐（只补本机没有的）。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
JOURNAL = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt")

K2 = """    /** rh540: 包里带的会话按 id 补齐——只补本机没有的，本机已有的一律不动。 */
    private suspend fun mergeRemoteConversations(
        convs: JsonArray,
        settingsStore: SettingsStore,
    ): Int {
        if (convs.isEmpty()) return 0
        val db = runCatching {
            org.koin.core.context.GlobalContext.get()
                .get<me.rerere.rikkahub.data.db.AppDatabase>()
        }.getOrNull() ?: return 0
        val localIds = runCatching {
            settingsStore.settingsFlow.value.assistants.map { it.id.toString() }.toSet()
        }.getOrDefault(emptySet())
        val localAssistant = localIds.firstOrNull() ?: "0950e2dc-9bd5-4801-afa3-aa887aa36b4e"
        val conversationDao = db.conversationDao()
        val nodeDao = db.messageNodeDao()
        var added = 0
        convs.forEach { element ->
            val obj = element as? JsonObject ?: return@forEach
            val id = obj["id"]?.jsonPrimitive?.content.orEmpty()
            if (id.isBlank()) return@forEach
            if (runCatching { conversationDao.existsById(id) }.getOrDefault(true)) return@forEach
            val updateAt = obj["updateAt"]?.jsonPrimitive?.content?.toLongOrNull()
                ?: System.currentTimeMillis()
            val nodeArray = obj["nodes"] as? JsonArray ?: JsonArray(emptyList())
            val rows = ArrayList<me.rerere.rikkahub.data.db.entity.MessageNodeEntity>(nodeArray.size)
            nodeArray.forEachIndexed { position, nodeEl ->
                val node = nodeEl as? JsonObject ?: return@forEachIndexed
                rows.add(
                    me.rerere.rikkahub.data.db.entity.MessageNodeEntity(
                        id = java.util.UUID.randomUUID().toString(),
                        conversationId = id,
                        nodeIndex = node["index"]?.jsonPrimitive?.content?.toIntOrNull() ?: position,
                        messages = (node["messages"] ?: JsonArray(emptyList())).toString(),
                        selectIndex = node["select"]?.jsonPrimitive?.content?.toIntOrNull() ?: 0,
                    )
                )
            }
            val rawAssistant = obj["assistantId"]?.jsonPrimitive?.content.orEmpty()
            // 远端助手在本机不一定存在；找不到就落到本机第一个助手，免得会话成孤儿看不见
            val assistantId = if (rawAssistant.isNotBlank() && localIds.contains(rawAssistant)) {
                rawAssistant
            } else {
                localAssistant
            }
            val entity = me.rerere.rikkahub.data.db.entity.ConversationEntity(
                id = id,
                assistantId = assistantId,
                title = obj["title"]?.jsonPrimitive?.content.orEmpty().ifBlank { "来自其他设备" },
                nodes = "[]",
                createAt = updateAt,
                updateAt = updateAt,
                chatSuggestions = "[]",
                isPinned = false,
            )
            val ok = runCatching {
                conversationDao.insert(entity)
                if (rows.isNotEmpty()) nodeDao.insertAll(rows)
            }.isSuccess
            if (ok) {
                added += 1
                Log.i(TAG540, "rhSync540-merge conversation " + id)
            } else {
                // 只插进去半个比没插更糟：会话在、消息没了，等于一个空壳。删掉重来。
                runCatching { conversationDao.deleteById(id) }
                Log.w(TAG540, "merge conversation failed: " + id)
            }
        }
        return added
    }

    /**"""

SENTINEL = "    // rhSync540-a2-anchor"


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def index_of(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    return -1


def block(text):
    return text.split(NL)


def main():
    text = read(JOURNAL)
    if "rhSync540-a2-anchor" not in text:
        print("rh540-a2: 没有哨兵行（前一段可能已处理），跳过")
        return 0
    lines = text.split(NL)
    at = index_of(lines, SENTINEL)
    if at < 0:
        print("rh540-a2: 找不到哨兵行")
        return 1
    lines = lines[:at] + block(K2) + [SENTINEL] + lines[at + 1 :]
    write(JOURNAL, NL.join(lines))
    print("rh540-a2: OpsJournal 第 2 段已插入")
    return 0

if __name__ == "__main__":
    sys.exit(main())
