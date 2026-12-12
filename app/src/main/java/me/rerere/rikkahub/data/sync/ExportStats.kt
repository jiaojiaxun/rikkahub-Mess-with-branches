package me.rerere.rikkahub.data.sync

import kotlinx.serialization.Serializable

/** One finished export, used to learn how long the next one will take. */
@Serializable
data class ExportStat(
    val timestamp: Long = 0L,
    val format: String = "",
    val durationMs: Long = 0L,
    /** uncompressed input bytes reported by the backup pipeline */
    val inputBytes: Long = 0L,
    /** resulting zip size */
    val zipBytes: Long = 0L,
    /** installed apk size at the time of export */
    val apkBytes: Long = 0L,
) {
    /** zip size divided by installed apk size */
    val zipToApkRatio: Double
        get() = if (apkBytes > 0L) zipBytes.toDouble() / apkBytes.toDouble() else 0.0

    /** zip size divided by raw input size */
    val compressionRatio: Double
        get() = if (inputBytes > 0L) zipBytes.toDouble() / inputBytes.toDouble() else 0.0
}

data class ExportEstimate(
    val totalMs: Long?,
    val etaMs: Long?,
    val samples: Int,
    val avgMs: Long?,
)

/**
 * Very small online model:
 *  - keeps the last MAX_SAMPLES runs of the same format (falls back to all runs)
 *  - weights recent runs higher (linear weight ramp)
 *  - rescales by raw input bytes so a bigger dataset is predicted proportionally
 *  - blends the learned total with live linear extrapolation, trusting the learned
 *    number early and the live slope late
 *  - caps the result so a backgrounded export cannot produce a runaway ETA
 */
object ExportPredictor {
    const val MAX_SAMPLES = 8
    private const val MIN_FRACTION = 0.05f
    private const val HANDOFF_FRACTION = 0.15f
    private const val CAP_FACTOR = 4.0

    fun estimate(
        history: List<ExportStat>,
        format: String,
        currentInputBytes: Long,
        fraction: Float?,
        elapsedMs: Long,
    ): ExportEstimate {
        val sameFormat = history.filter { it.format == format && it.durationMs > 0L }
        val pool = (if (sameFormat.size >= 2) sameFormat else history.filter { it.durationMs > 0L })
            .takeLast(MAX_SAMPLES)
        if (pool.isEmpty()) {
            return ExportEstimate(null, null, 0, null)
        }
        val avgMs = pool.sumOf { it.durationMs } / pool.size

        var weighted = 0.0
        var weightSum = 0.0
        pool.forEachIndexed { index, stat ->
            val weight = (index + 1).toDouble()
            weighted += weight * stat.durationMs.toDouble()
            weightSum += weight
        }
        val learnedMs = if (weightSum > 0.0) weighted / weightSum else avgMs.toDouble()

        val withBytes = pool.map { it.inputBytes }.filter { it > 0L }
        val avgInput = if (withBytes.isEmpty()) 0.0 else withBytes.sum().toDouble() / withBytes.size
        val scaled = if (currentInputBytes > 0L && avgInput > 0.0) {
            learnedMs * (currentInputBytes.toDouble() / avgInput)
        } else {
            learnedMs
        }

        val f = fraction
        if (f == null) {
            return ExportEstimate(scaled.toLong(), null, pool.size, avgMs)
        }
        if (f < MIN_FRACTION || elapsedMs <= 0L) {
            val eta = (scaled - elapsedMs).coerceAtLeast(0.0)
            return ExportEstimate(scaled.toLong(), eta.toLong(), pool.size, avgMs)
        }

        val linear = elapsedMs.toDouble() / f.toDouble()
        val fused = if (f < HANDOFF_FRACTION) {
            scaled * 0.7 + linear * 0.3
        } else {
            linear * 0.7 + scaled * 0.3
        }
        val cap = maxOf(scaled * CAP_FACTOR, elapsedMs.toDouble())
        val total = fused.coerceAtMost(cap).coerceAtLeast(elapsedMs.toDouble())
        return ExportEstimate(
            totalMs = total.toLong(),
            etaMs = (total - elapsedMs).coerceAtLeast(0.0).toLong(),
            samples = pool.size,
            avgMs = avgMs,
        )
    }

    fun formatDuration(ms: Long): String {
        val seconds = (ms / 1000L).coerceAtLeast(0L)
        if (seconds < 60L) return seconds.toString() + " 秒"
        val m = seconds / 60L
        val s = seconds % 60L
        if (s == 0L) return m.toString() + " 分钟"
        return m.toString() + " 分 " + s.toString() + " 秒"
    }

    fun ratioText(value: Double): String {
        if (value <= 0.0) return "—"
        return ((value * 1000.0).toInt() / 10.0).toString() + "%"
    }
}
