package me.rerere.rikkahub.data.db

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** batch442: 快照缓存只需要保证「同指纹命中、异指纹失效、坏文件不炸」。 */
class StatsSnapshotStoreTest {
    @get:Rule
    val folder = TemporaryFolder()

    private fun sample(fingerprint: String) = StatsSnapshot(
        version = 1,
        fingerprint = fingerprint,
        totalMessages = 3,
        promptTokens = 110L,
        completionTokens = 22L,
        cachedTokens = 5L,
        days = listOf(StatsSnapshotDay(day = "2026-12-20", count = 1)),
        rows = listOf(
            StatsSnapshotRow(
                conversationId = "conv-a",
                modelId = null,
                day = "2026-12-20",
                messageCount = 1,
                promptTokens = 100L,
                completionTokens = 20L,
                cachedTokens = 5L,
            ),
        ),
    )

    @Test
    fun `same fingerprint hits and returns every view`() {
        val store = StatsSnapshotStore(folder.newFile("snap.json"))
        store.write(sample("fp-1"))

        val hit = store.read("fp-1")
        assertNotNull(hit)
        assertEquals(110L, hit!!.tokenStats().promptTokens)
        assertEquals(1, hit.dayCounts().size)
        assertEquals(1, hit.usageRows().size)
        assertEquals(100L, hit.usageRows()[0].promptTokens)
    }

    @Test
    fun `different fingerprint misses`() {
        val store = StatsSnapshotStore(folder.newFile("snap.json"))
        store.write(sample("fp-1"))
        assertNull(store.read("fp-2"))
    }

    @Test
    fun `broken file is treated as a miss`() {
        val file = folder.newFile("snap.json")
        file.writeText("not json at all")
        val store = StatsSnapshotStore(file)
        assertNull(store.read("fp-1"))
    }
}
