#!/usr/bin/env python3
"""batch465 - 机型识别：不是那台机器，就别吃按机型调过的东西。

用户的要求是「要支持识别机型，如果识别出来不是我给你发送的机型，这些可能没适配的功能就不要用」。
所以这里做三件事：

1. 新增 `utils/DeviceProfile.kt`：一份显式的「已实测机型」白名单（当前只有 23117RK66C），
   加上厂商/品牌判定。要加一台机器，只往白名单里加一行。
2. 把 batch463 加的两个设备专属动作挂到白名单上：
   * `RouteActivity.enableHighRefreshOnTouch()` —— 触摸升帧；
   * 设置页的小米省电豁免入口。
   非白名单机型上这两处直接不生效/不显示，等于回到上游默认行为。
3. 关于页的「系统」那一行补上识别结果（已适配 / 未适配），让用户一眼看出
   为什么这台机器上有那些开关、另一台没有。

刻意不做的事：
* 不识别机型去做「假优化」（比如按型号硬塞线程数）——没有实测数据支撑的按型号分支只是玄学。
* 不把已经通用的东西（edge-to-edge、16 KB 对齐、动态取色）也塞进白名单：那些是平台的正常要求，
  每台机器都该有。
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhDevice465'
NL = chr(10)

UTILS = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/utils')
PROFILE = os.path.join(UTILS, 'DeviceProfile.kt')
ACT = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/RouteActivity.kt')
GEN = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPreferencesGeneralPage.kt')
ABOUT = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingAboutPage.kt')
STR_EN = os.path.join(ROOT, 'app/src/main/res/values/strings.xml')
STR_ZH = os.path.join(ROOT, 'app/src/main/res/values-zh/strings.xml')

PROFILE_BODY = '''package me.rerere.rikkahub.utils

import android.os.Build

/**
 * rhDevice465: 机型识别。
 *
 * 只有出现在 [VERIFIED_MODELS] 里的机器才启用「按机型调过」的功能（触摸升帧、小米省电豁免入口）。
 * 别的机器一律走上游默认，避免把没实测过的调参塞给没适配的设备——那类开关一旦和某家的 ROM
 * 或驱动打架，表现是闪退或耗电，而不是慢一点。
 *
 * 要新增一台已适配机型：把它的 `Build.MODEL` 加进白名单即可，其余代码不用动。
 */
object DeviceProfile {
    /** 实测过的机型代号。注意是 `Build.MODEL`，不是营销名（23117RK66C = Redmi K70 Ultra）。 */
    private val VERIFIED_MODELS = setOf("23117RK66C")

    /** 当前设备的机型代号，例如 23117RK66C。 */
    val model: String get() = Build.MODEL.orEmpty()

    /** 当前设备的厂商，例如 Xiaomi。 */
    val manufacturer: String get() = Build.MANUFACTURER.orEmpty()

    /** 这台机器是不是我实测过的那台。 */
    val isVerified: Boolean
        get() = VERIFIED_MODELS.any { it.equals(model, ignoreCase = true) }

    /**
     * 小米系 ROM（小米/红米/POCO）。省电策略最激进的一家：
     * 切后台会裁进程，长回答的流式请求说断就断。
     */
    val isXiaomiFamily: Boolean
        get() {
            val brand = (manufacturer + " " + Build.BRAND).lowercase()
            return brand.contains("xiaomi") || brand.contains("redmi") || brand.contains("poco")
        }

    /** 关于页展示用：「Xiaomi 23117RK66C」。 */
    val label: String
        get() = (manufacturer + " " + model).trim()
}
'''

# --- RouteActivity ---
ACT_IMPORT_ANCHOR = "import me.rerere.rikkahub.data.datastore.SettingsStore" + NL
ACT_IMPORT_ADD = "import me.rerere.rikkahub.utils.DeviceProfile" + NL

ACT_GUARD_OLD = """    private fun enableHighRefreshOnTouch() {
        if (Build.VERSION.SDK_INT < 35) return
"""
ACT_GUARD_NEW = """    private fun enableHighRefreshOnTouch() {
        // rhDevice465: 只有实测过的机型才动刷新率；别人的机器走系统默认，别替它做主。
        if (!DeviceProfile.isVerified) return
        if (Build.VERSION.SDK_INT < 35) return
"""

# --- General page ---
GEN_IMPORT_ANCHOR = "import me.rerere.rikkahub.data.ai.tools.local.PermissionHelper" + NL
GEN_IMPORT_ADD = "import me.rerere.rikkahub.utils.DeviceProfile" + NL

GEN_HELPER_OLD = """private fun isXiaomiFamily(): Boolean {
    val brand = (Build.MANUFACTURER + " " + Build.BRAND).lowercase()
    return brand.contains("xiaomi") || brand.contains("redmi") || brand.contains("poco")
}
"""
GEN_HELPER_NEW = """private fun isXiaomiFamily(): Boolean =
    // rhDevice465: 机型白名单 + 小米系双条件。没实测过的机器不显示这条，
    // 免得把「可能没适配」的入口铺给所有人。
    DeviceProfile.isVerified && DeviceProfile.isXiaomiFamily
"""

# --- About page ---
ABOUT_IMPORT_ANCHOR = "import me.rerere.rikkahub.utils.openUrl" + NL
ABOUT_IMPORT_ADD = "import me.rerere.rikkahub.utils.DeviceProfile" + NL

ABOUT_OLD = """                            supportingContent = {
                                Text("${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL} / Android ${android.os.Build.VERSION.RELEASE} / SDK ${android.os.Build.VERSION.SDK_INT}")
                            },
"""
ABOUT_NEW = """                            supportingContent = {
                                // rhDevice465: 机型识别结果就地展示，免得「为什么这台有那些开关」说不清。
                                val deviceLine = "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}" +
                                    " / Android ${android.os.Build.VERSION.RELEASE} / SDK ${android.os.Build.VERSION.SDK_INT}"
                                val adapted = stringResource(
                                    if (DeviceProfile.isVerified) R.string.device_profile_verified
                                    else R.string.device_profile_unverified
                                )
                                Text("$deviceLine · $adapted")
                            },
"""

STRINGS = {
    STR_EN: '''    <string name="device_profile_verified">device-tuned features on</string>
    <string name="device_profile_unverified">not a tuned model, defaults only</string>
''',
    STR_ZH: '''    <string name="device_profile_verified">已适配（设备专属优化开启）</string>
    <string name="device_profile_unverified">未适配机型，走默认设置</string>
''',
}


def replace_once(path, old, new, label, marker):
    text = io.open(path, encoding='utf-8').read()
    if marker in text:
        print('%-18s already' % label)
        return 0
    if text.count(old) != 1:
        raise SystemExit('%s: anchor matched %d times' % (label, text.count(old)))
    io.open(path, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('%-18s ok' % label)
    return 1


def main():
    changed = 0

    # 1. 机型识别本体
    if os.path.exists(PROFILE) and MARK in io.open(PROFILE, encoding='utf-8').read():
        print('%-18s already' % 'DeviceProfile')
    else:
        io.open(PROFILE, 'w', encoding='utf-8').write(PROFILE_BODY)
        print('%-18s ok' % 'DeviceProfile')
        changed += 1

    # 2. Activity：触摸升帧挂白名单
    changed += replace_once(ACT, ACT_IMPORT_ANCHOR, ACT_IMPORT_ANCHOR + ACT_IMPORT_ADD,
                            'act import', 'utils.DeviceProfile')
    changed += replace_once(ACT, ACT_GUARD_OLD, ACT_GUARD_NEW, 'act guard', '!DeviceProfile.isVerified')

    # 3. 设置页：省电入口挂白名单
    changed += replace_once(GEN, GEN_IMPORT_ANCHOR, GEN_IMPORT_ANCHOR + GEN_IMPORT_ADD,
                            'gen import', 'utils.DeviceProfile')
    changed += replace_once(GEN, GEN_HELPER_OLD, GEN_HELPER_NEW, 'gen gate',
                            'DeviceProfile.isVerified && DeviceProfile.isXiaomiFamily')

    # 4. 关于页：识别结果可见
    changed += replace_once(ABOUT, ABOUT_IMPORT_ANCHOR, ABOUT_IMPORT_ANCHOR + ABOUT_IMPORT_ADD,
                            'about import', 'utils.DeviceProfile')
    changed += replace_once(ABOUT, ABOUT_OLD, ABOUT_NEW, 'about line', 'device_profile_verified')

    # 5. 文案
    for path, body in STRINGS.items():
        text = io.open(path, encoding='utf-8').read()
        if 'device_profile_verified' in text:
            print('%-18s already' % os.path.basename(os.path.dirname(path)))
            continue
        if text.count('</resources>') != 1:
            raise SystemExit('%s: resources close not unique' % path)
        io.open(path, 'w', encoding='utf-8').write(text.replace('</resources>', body + '</resources>', 1))
        print('%-18s ok' % os.path.basename(os.path.dirname(path)))
        changed += 1

    # 6. 结构后置条件
    for path, label in ((ACT, 'RouteActivity'), (GEN, 'GeneralPage'), (ABOUT, 'AboutPage'), (PROFILE, 'DeviceProfile')):
        text = io.open(path, encoding='utf-8').read()
        if text.count('{') != text.count('}') or text.count('(') != text.count(')'):
            raise SystemExit('%s: bracket balance broken' % label)
    profile = io.open(PROFILE, encoding='utf-8').read()
    if profile.count('setOf("23117RK66C")') != 1:
        raise SystemExit('whitelist should hold exactly the one tested model')
    if '!DeviceProfile.isVerified' not in io.open(ACT, encoding='utf-8').read():
        raise SystemExit('activity guard missing')
    for path in (STR_EN, STR_ZH):
        if io.open(path, encoding='utf-8').read().count('device_profile_verified') != 1:
            raise SystemExit('%s: string missing' % path)
    print('%-18s ok' % 'post conditions')

    print('changed:%d' % changed)
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
