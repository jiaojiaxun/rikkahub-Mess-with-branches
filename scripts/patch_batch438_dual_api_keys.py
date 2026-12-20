'''batch438: 一个厂商两把密钥——各拉一次模型、合并展示、每个模型记住自己是哪把钥匙

改前: 密钥框本来就支持多把（换行/空格/逗号分隔），但 listModels 只随机挑一把，
      第二把钥匙永远看不到自己的模型；Model 也没有字段记录来源，聊天仍随机轮询。
改后: 1) 暴露 parseApiKeys/apiKeyAt；2) Model 加 keyIndex（默认 0=第一把，老数据不变）；
      3) OpenAI/Claude/Google 的 listModels 外层遍历每把钥匙、内层沿用原单钥请求，
         合并去重，同 modelId 保留序号最小的；只错一把时另一把照常可用；
         Google 的 Vertex 服务账号模式无密钥，直接单次请求；
      4) 文本请求按 model 绑定的钥匙取 key（OpenAI chat/responses、Claude）；
      5) 生图/向量/余额没有模型绑定，保持原轮询。
effects: 两把钥匙的模型出现在同一张表里；选哪个模型就用它那把钥匙。
'''
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AI = os.path.join(ROOT, 'ai/src/main/java/me/rerere/ai')
KR = os.path.join(AI, 'util/KeyRoulette.kt')
MD = os.path.join(AI, 'provider/Model.kt')
PS = os.path.join(AI, 'provider/ProviderSetting.kt')
OA = os.path.join(AI, 'provider/providers/openai/OpenAIProvider.kt')
CA = os.path.join(AI, 'provider/providers/openai/ChatCompletionsAPI.kt')
RA = os.path.join(AI, 'provider/providers/openai/ResponseAPI.kt')
CL = os.path.join(AI, 'provider/providers/claude/ClaudeProvider.kt')
GG = os.path.join(AI, 'provider/providers/google/GoogleProvider.kt')
Q = chr(34)
NL = chr(10)
errs = []


def edit(path, old, new, label, skip_if=None, count=1):
    src = io.open(path, encoding='utf-8').read()
    if skip_if and skip_if in src:
        print('    %-28s already applied' % label)
        return
    n = src.count(old)
    if n != count:
        errs.append('%s: anchor %d (want %d)' % (label, n, count))
        return
    io.open(path, 'w', encoding='utf-8').write(src.replace(old, new, count))
    print('    %-28s patched' % label)


def merge(setting_type, key_type):
    return NL.join([
        '    // batch438: 每把钥匙各拉一次，合并成一张表；同 modelId 保留钥匙序号最小的。',
        '    private suspend fun listModelsForAllKeys(providerSetting: ' + setting_type + '): List<Model> {',
        '        val keys = me.rerere.ai.util.parseApiKeys(providerSetting.apiKey)',
        '        if (keys.isEmpty()) return emptyList()',
        '        val merged = LinkedHashMap<String, Model>()',
        '        var lastError: Throwable? = null',
        '        for ((index, key) in keys.withIndex()) {',
        '            val result = runCatching { listModelsWithKey(providerSetting, key) }',
        '                .onFailure { lastError = it }',
        '                .getOrElse { emptyList() }',
        '            for (m in result) {',
        '                val keyed = m.copy(keyIndex = index)',
        '                val prev = merged[m.modelId]',
        '                if (prev == null || keyed.keyIndex < prev.keyIndex) merged[m.modelId] = keyed',
        '            }',
        '        }',
        '        // 一把都没成功才报错；只错一把时，另一把的模型照样能用。',
        '        if (merged.isEmpty()) lastError?.let { throw it }',
        '        return merged.values.toList()',
        '    }',
        '',
        '    private suspend fun listModelsWithKey(',
        '        providerSetting: ' + setting_type + ',',
        '        key: ' + key_type + ',',
        '    ): List<Model> =',
    ])


def main():
    print('== batch438: 两把密钥')

    edit(KR, 'private class DefaultKeyRoulette : KeyRoulette {', NL.join([
        '/** batch438: 把一串密钥拆成列表（换行/空格/逗号都算）。 */',
        'fun parseApiKeys(keys: String): List<String> = splitKey(keys)',
        '',
        '/** 取第 index 把钥匙；越界取边界那把，拆不出东西时原样返回入参。 */',
        'fun apiKeyAt(keys: String, index: Int): String {',
        '    val list = splitKey(keys)',
        '    if (list.isEmpty()) return keys',
        '    return list[index.coerceIn(0, list.size - 1)]',
        '}',
        '',
        'private class DefaultKeyRoulette : KeyRoulette {',
    ]), 'KeyRoulette 拆钥匙', skip_if='fun parseApiKeys(keys: String)')

    edit(MD, '    val priceCompletionPerToken: Double? = null,' + NL + ')',
         '    val priceCompletionPerToken: Double? = null,' + NL +
         '    // batch438: 这个模型是哪把密钥拉回来的（0 = 第一把）。' + NL +
         '    val keyIndex: Int = 0,' + NL + ')',
         'Model 加 keyIndex', skip_if='val keyIndex: Int = 0')

    tail = 'val AICORE_DEFAULT_MODELS: List<Model> = listOf(AICORE_NANO_FAST_MODEL, AICORE_NANO_FULL_MODEL)' + NL
    edit(PS, tail, tail + NL + NL.join([
        '/** batch438: 按模型绑定的钥匙取密钥；老模型 keyIndex=0，行为跟以前一样。 */',
        'fun ProviderSetting.keyForModel(model: Model): String {',
        '    val keys = when (this) {',
        '        is ProviderSetting.OpenAI -> apiKey',
        '        is ProviderSetting.Google -> apiKey',
        '        is ProviderSetting.Claude -> apiKey',
        '        else -> ' + Q + Q,
        '    }',
        '    if (keys.isBlank()) return ' + Q + Q,
        '    return me.rerere.ai.util.apiKeyAt(keys, model.keyIndex)',
        '}',
        '',
    ]), 'ProviderSetting keyForModel', skip_if='fun ProviderSetting.keyForModel')

    edit(OA,
         '    override suspend fun listModels(providerSetting: ProviderSetting.OpenAI): List<Model> =' + NL +
         '        withContext(Dispatchers.IO) {' + NL +
         '            val key = keyRoulette.next(providerSetting.apiKey, providerSetting.id.toString())' + NL,
         '    override suspend fun listModels(providerSetting: ProviderSetting.OpenAI): List<Model> =' + NL +
         '        listModelsForAllKeys(providerSetting)' + NL + NL +
         merge('ProviderSetting.OpenAI', 'String') + NL +
         '        withContext(Dispatchers.IO) {' + NL,
         'OpenAI listModels', skip_if='listModelsForAllKeys')

    for path, label in ((CA, 'ChatCompletions'), (RA, 'Responses')):
        edit(path, 'keyRoulette.next(providerSetting.apiKey, providerSetting.id.toString())',
             'keyRoulette.next(providerSetting.keyForModel(params.model), providerSetting.id.toString())',
             label + ' 按模型取钥匙', skip_if='keyForModel(params.model)', count=2)

    edit(CL,
         '    override suspend fun listModels(providerSetting: ProviderSetting.Claude): List<Model> =' + NL +
         '        withContext(Dispatchers.IO) {' + NL +
         '            val request = Request.Builder()' + NL +
         '                .url(' + Q + '${providerSetting.baseUrl}/models' + Q + ')' + NL +
         '                .addHeader(' + Q + 'x-api-key' + Q + ', keyRoulette.next(providerSetting.apiKey, providerSetting.id.toString()))' + NL,
         '    override suspend fun listModels(providerSetting: ProviderSetting.Claude): List<Model> =' + NL +
         '        listModelsForAllKeys(providerSetting)' + NL + NL +
         merge('ProviderSetting.Claude', 'String') + NL +
         '        withContext(Dispatchers.IO) {' + NL +
         '            val request = Request.Builder()' + NL +
         '                .url(' + Q + '${providerSetting.baseUrl}/models' + Q + ')' + NL +
         '                .addHeader(' + Q + 'x-api-key' + Q + ', key)' + NL,
         'Claude listModels', skip_if='listModelsForAllKeys')

    edit(CL, 'keyRoulette.next(providerSetting.apiKey, providerSetting.id.toString())',
         'keyRoulette.next(providerSetting.keyForModel(params.model), providerSetting.id.toString())',
         'Claude 按模型取钥匙', skip_if='keyForModel(params.model)', count=2)

    edit(GG,
         '    private suspend fun transformRequest(' + NL +
         '        providerSetting: ProviderSetting.Google,' + NL +
         '        request: Request' + NL +
         '    ): Request {',
         '    private suspend fun transformRequest(' + NL +
         '        providerSetting: ProviderSetting.Google,' + NL +
         '        request: Request,' + NL +
         '        // batch438: 指定了就用这把（按模型绑定的钥匙），没指定沿用原来的轮询。' + NL +
         '        keyOverride: String? = null,' + NL +
         '    ): Request {',
         'Google transformRequest', skip_if='keyOverride: String? = null')

    edit(GG,
         '            val key = keyRoulette.next(providerSetting.apiKey, providerSetting.id.toString())',
         '            val key = keyOverride ?: keyRoulette.next(providerSetting.apiKey, providerSetting.id.toString())',
         'Google 取钥匙可覆盖', skip_if='keyOverride ?: keyRoulette.next(')

    head = ('            val url = buildUrl(providerSetting = providerSetting, path = ' + Q + 'models?pageSize=100' + Q + ')' + NL +
            '            val request = transformRequest(' + NL +
            '                providerSetting = providerSetting,' + NL +
            '                request = Request.Builder()' + NL +
            '                    .url(url)' + NL +
            '                    .get()' + NL +
            '                    .build()')
    edit(GG,
         '    override suspend fun listModels(providerSetting: ProviderSetting.Google): List<Model> =' + NL +
         '        withContext(Dispatchers.IO) {' + NL + head + NL + '            )',
         '    override suspend fun listModels(providerSetting: ProviderSetting.Google): List<Model> =' + NL +
         '        listModelsForAllKeys(providerSetting)' + NL + NL +
         '    // batch438: Vertex 服务账号模式没有密钥，直接单次请求；否则每把钥匙各拉一次再合并。' + NL +
         '    private suspend fun listModelsForAllKeys(providerSetting: ProviderSetting.Google): List<Model> {' + NL +
         '        if (providerSetting.vertexAI && providerSetting.useServiceAccount) {' + NL +
         '            return listModelsWithKey(providerSetting, null)' + NL +
         '        }' + NL +
         NL.join(merge('ProviderSetting.Google', 'String?').split(NL)[2:16]) + NL +
         '        if (merged.isEmpty()) lastError?.let { throw it }' + NL +
         '        return merged.values.toList()' + NL +
         '    }' + NL + NL +
         '    private suspend fun listModelsWithKey(' + NL +
         '        providerSetting: ProviderSetting.Google,' + NL +
         '        key: String?,' + NL +
         '    ): List<Model> =' + NL +
         '        withContext(Dispatchers.IO) {' + NL + head + ',' + NL +
         '                keyOverride = key,' + NL +
         '            )',
         'Google listModels', skip_if='listModelsForAllKeys')

    imp = 'import me.rerere.ai.provider.keyForModel' + NL
    for path, label in ((CA, 'ChatCompletionsAPI'), (RA, 'ResponseAPI'), (CL, 'ClaudeProvider')):
        edit(path, 'import me.rerere.ai.provider.ProviderSetting' + NL,
             'import me.rerere.ai.provider.ProviderSetting' + NL + imp,
             label + ' 导入 keyForModel', skip_if=imp)

    src = {p: io.open(p, encoding='utf-8').read() for p in (KR, MD, PS, OA, CA, RA, CL, GG)}
    checks = []
    for p, s in src.items():
        if s.count('{') != s.count('}'):
            checks.append('%s 花括号不平衡' % os.path.basename(p))
        if s.count('(') != s.count(')'):
            checks.append('%s 圆括号不平衡' % os.path.basename(p))
    if 'fun parseApiKeys' not in src[KR]:
        checks.append('拆钥匙没落地')
    if 'val keyIndex: Int = 0' not in src[MD]:
        checks.append('keyIndex 没落地')
    if 'fun ProviderSetting.keyForModel' not in src[PS]:
        checks.append('keyForModel 没落地')
    if 'providerSetting.apiKey' in src[CA] or 'providerSetting.apiKey' in src[RA]:
        checks.append('还有裸 apiKey')
    for p in (OA, CL, GG):
        if src[p].count('private suspend fun listModelsForAllKeys') != 1:
            checks.append('%s listModelsForAllKeys 不是恰好一个' % os.path.basename(p))
    if src[CL].count('keyForModel(params.model)') != 2:
        checks.append('Claude 取钥匙处数不对')

    errs.extend(checks)
    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()
