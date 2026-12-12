package me.rerere.rikkahub.data.sync

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ExportPredictorTest {

    private fun stat(
        durationMs: Long,
        inputBytes: Long = 1000L,
        format: String = "FULL",
    ) = ExportStat(
        timestamp = 0L,
        format = format,
        durationMs = durationMs,
        inputBytes = inputBytes,
        zipBytes = inputBytes / 4,
        apkBytes = 50_000L,
    )

    @Test
    fun emptyHistoryGivesNoEstimate() {
        val result = ExportPredictor.estimate(emptyList(), "FULL", 1000L, null, 0L)
        assertNull(result.totalMs)
        assertNull(result.etaMs)
        assertEquals(0, result.samples)
    }

    @Test
    fun singleSamplePredictsItsOwnDuration() {
        val result = ExportPredictor.estimate(listOf(stat(6000L)), "FULL", 1000L, 0f, 0L)
        assertEquals(6000L, result.totalMs)
        assertEquals(6000L, result.etaMs)
    }

    @Test
    fun biggerInputScalesPrediction() {
        val result = ExportPredictor.estimate(listOf(stat(6000L, 1000L)), "FULL", 2000L, 0f, 0L)
        assertEquals(12000L, result.totalMs)
    }

    @Test
    fun halfWayLeavesHalfRemaining() {
        val result = ExportPredictor.estimate(listOf(stat(6000L)), "FULL", 1000L, 0.5f, 3000L)
        assertEquals(3000L, result.etaMs)
    }

    @Test
    fun finishedExportHasZeroEta() {
        val result = ExportPredictor.estimate(listOf(stat(6000L)), "FULL", 1000L, 1f, 6000L)
        assertEquals(0L, result.etaMs)
    }

    @Test
    fun recentSamplesWeighMore() {
        val history = listOf(stat(5000L), stat(6000L), stat(7000L))
        val result = ExportPredictor.estimate(history, "FULL", 1000L, 0f, 0L)
        val total = result.totalMs ?: 0L
        assertTrue("expected above arithmetic mean 6000, got " + total, total > 6000L)
        assertTrue("expected below newest 7000, got " + total, total < 7000L)
    }

    @Test
    fun backgroundedExportDoesNotRunAway() {
        val result = ExportPredictor.estimate(listOf(stat(6000L)), "FULL", 1000L, 0.5f, 99_000L)
        val eta = result.etaMs ?: -1L
        assertEquals(0L, eta)
    }

    @Test
    fun fractionNearOneNeverNegative() {
        val result = ExportPredictor.estimate(listOf(stat(6000L)), "FULL", 1000L, 0.99f, 5900L)
        assertTrue((result.etaMs ?: -1L) >= 0L)
    }

    @Test
    fun zeroInputBytesStillUsable() {
        val result = ExportPredictor.estimate(listOf(stat(6000L, 0L)), "FULL", 0L, null, 0L)
        assertEquals(6000L, result.totalMs)
    }

    @Test
    fun formatDurations() {
        assertEquals("0 秒", ExportPredictor.formatDuration(0L))
        assertEquals("42 秒", ExportPredictor.formatDuration(42_000L))
        assertEquals("1 分钟", ExportPredictor.formatDuration(60_000L))
        assertEquals("1 分 20 秒", ExportPredictor.formatDuration(80_000L))
    }
}
