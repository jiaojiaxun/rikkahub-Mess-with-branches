# -*- coding: utf-8 -*-
# rh560（1/2）：多密钥拉模型列表——钥匙之间留间隔、单把失败重试一次、失败序号留痕。
import io
import os
import sys

NL = chr(10)
ROOT = os.getcwd()
TRACE = os.path.join(ROOT, "ai/src/main/java/me/rerere/ai/util/ModelFetchTrace.kt")
PROVIDERS = [
    "ai/src/main/java/me/rerere/ai/provider/providers/openai/OpenAIProvider.kt",
    "ai/src/main/java/me/rerere/ai/provider/providers/google/GoogleProvider.kt",
    "ai/src/main/java/me/rerere/ai/provider/providers/claude/ClaudeProvider.kt",
]

TRACE_SRC = """package me.rerere.ai.util

import android.util.Log

/**
 * rh560: 记下最近一次模型列表抓取里，哪几把钥匙没拉到模型。
 *
 * 背景：拉模型是每把钥匙各请求一次再合并，单把失败被 runCatching 静默吞掉，
 * 只要有一把成功就不报错，所以第 3 把起失败时界面上完全看不出来。
 * 这里留一份痕迹，设置页读完列表顺手提示一句。
 */
object ModelFetchTrace {
    private const val TAG = "rh560"

    @Volatile
    private var lastProviderId: String = ""

    @Volatile
    private var lastFailed: List<Int> = emptyList()

    fun report(providerId: String, failedKeys: List<Int>) {
        lastProviderId = providerId
        lastFailed = ArrayList(failedKeys)
        if (failedKeys.isNotEmpty()) {
            Log.w(TAG, "rh560-key-retry failed=" + failedKeys.size)
        }
    }

    fun failedKeys(providerId: String): List<Int> =
        if (providerId == lastProviderId) lastFailed else emptyList()

    fun clear(providerId: String) {
        if (providerId == lastProviderId) {
            lastFailed = emptyList()
        }
    }
}
"""

OLD_LOOP = (
    "        var lastError: Throwable? = null" + NL
    + "        for ((index, key) in keys.withIndex()) {" + NL
    + "            val result = runCatching { listModelsWithKey(providerSetting, key) }" + NL
    + "                .onFailure { lastError = it }" + NL
    + "                .getOrElse { emptyList() }"
)

NEW_LOOP = (
    "        var lastError: Throwable? = null" + NL
    + "        // rh560: 哪几把钥匙没拉到模型，最后一起报给设置页" + NL
    + "        val failedKeys = ArrayList<Int>()" + NL
    + "        for ((index, key) in keys.withIndex()) {" + NL
    + "            // rh560: 钥匙之间留一点间隔，连着打同一个域名会被限流" + NL
    + "            if (index > 0) kotlinx.coroutines.delay(400L)" + NL
    + "            var result = runCatching { listModelsWithKey(providerSetting, key) }" + NL
    + "                .onFailure { lastError = it }" + NL
    + "                .getOrElse { emptyList() }" + NL
    + "            // rh560: 空结果或抛错都再试一次，单把失败不该悄悄漏掉" + NL
    + "            if (result.isEmpty()) {" + NL
    + "                kotlinx.coroutines.delay(800L)" + NL
    + "                result = runCatching { listModelsWithKey(providerSetting, key) }" + NL
    + "                    .onFailure { lastError = it }" + NL
    + "                    .getOrElse { emptyList() }" + NL
    + "            }" + NL
    + "            if (result.isEmpty()) failedKeys.add(index)"
)

OLD_TAIL = "        if (merged.isEmpty()) lastError?.let { throw it }"

NEW_TAIL = (
    "        me.rerere.ai.util.ModelFetchTrace.report(providerSetting.id.toString(), failedKeys)" + NL
    + OLD_TAIL
)


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def main():
    done = []
    for rel in PROVIDERS:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            print("rh560: 缺少 " + rel)
            return 1
        text = read(path)
        if "rh560" in text:
            done.append("SKIP " + os.path.basename(rel))
            continue
        if OLD_LOOP not in text:
            print("rh560: 循环锚点没命中 " + rel)
            continue
        if text.count(OLD_LOOP) != 1 or text.count(OLD_TAIL) != 1:
            print("rh560: 锚点不唯一 " + rel + " loop=" + str(text.count(OLD_LOOP)) + " tail=" + str(text.count(OLD_TAIL)))
            continue
        text = text.replace(OLD_LOOP, NEW_LOOP, 1)
        text = text.replace(OLD_TAIL, NEW_TAIL, 1)
        write(path, text)
        done.append(os.path.basename(rel))
    if not os.path.exists(TRACE) or "rh560" not in read(TRACE):
        write(TRACE, TRACE_SRC)
        done.append("ModelFetchTrace.kt")
    print("rh560: " + " ".join(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
