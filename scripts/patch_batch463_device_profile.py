#!/usr/bin/env python3
"""batch463 - what "optimise for a 120 Hz Xiaomi on Android 17" actually means here.

The device in question is a 23117RK66C (Redmi K70 Ultra class: 1220x2712, 120 Hz,
Dimensity 9300+, HyperOS on top of API 37). Before writing any code I checked the
shipped APK for the things that actually break on a new SDK, and three of the four
were already fine - so this batch only adds what was genuinely missing, and
`docs/DEVICE.md` records the receipts so the next person does not have to re-derive
them:

    arm64-v8a only                          check: one ABI in lib/
    16 KB zip alignment                     check: zipalign -c -P 16 -v 4
    16 KB ELF segment alignment             check: p_align of PT_LOAD == 0x4000
    targetSdk 37 / minSdk 26                check: aapt2 dump badging
    enableOnBackInvokedCallback="true"      check: manifest
    dynamic colour (Material You)           check: Theme.kt dynamicLight/DarkColorScheme
    edge-to-edge                            check: enableEdgeToEdge() in RouteActivity
    ACCESS_LOCAL_NETWORK declared           check: manifest (API 37 local-network gate)

What was missing, and what this batch does:

1. High refresh on touch. API 35 added `Window.setFrameRateBoostOnTouchEnabled`,
   which is the switch that decides whether the panel is allowed to jump to its
   maximum rate while a finger is on the glass. Some OEM builds ship it off and
   only their own launcher/first-party apps get the boost. Calling it explicitly
   is one line, costs nothing when it is already on, and only affects the frames
   that follow a touch - idle screens keep whatever rate the system picked, so this
   is not "lock the panel at 120 Hz" (that would be a battery bug, not an
   optimisation).

2. Xiaomi's power saver. This is the one that actually bites a chat app: a long
   streaming answer dies when you switch away, because HyperOS trims the process.
   The manifest already declares REQUEST_IGNORE_BATTERY_OPTIMIZATIONS and
   PermissionHelper already knows how to open the exemption dialog - but nothing in
   the UI ever called it, so the permission was decorative. The general settings
   page now grows one row, visible only on Xiaomi/Redmi/POCO, that opens that
   dialog (and falls back to the battery-optimisation list if the OEM activity is
   not exported).

3. Drawer list reuse. `LazyColumn` there mixes three item shapes (date header,
   pinned header, conversation) under one `items()` call with no `contentType`, so
   Compose has to assume they are interchangeable and re-subcompose on every scroll
   hop. Declaring the type is what lets it reuse the right slot; it matters most
   exactly where this device lives - a 120 Hz panel scrolling hundreds of rows.

Deliberately NOT done, with reasons, because they are the usual cargo cult:

  * Setting `preferredRefreshRate` to 120 - a hint the platform (and HyperOS'
    refresh governor) is free to ignore; the app is not a game and has no frame
    deadline of its own.
  * Flipping `setFrameRatePowerSavingsBalanced` - same family of API, but its
    exact trade-off is undocumented; guessing at a power knob is not an
    optimisation.
  * `largeHeap` / `hardwareAccelerated` - already set, and meaningless to repeat.
  * Anything that only shows up in a microbenchmark on this SoC. Without a device
    in the loop, "faster" would be a claim, not a measurement.
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhDevice463'
NL = chr(10)

ACT = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/RouteActivity.kt')
GEN = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingPreferencesGeneralPage.kt')
LIST = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ConversationList.kt')
STR_EN = os.path.join(ROOT, 'app/src/main/res/values/strings.xml')
STR_ZH = os.path.join(ROOT, 'app/src/main/res/values-zh/strings.xml')
DOC = os.path.join(ROOT, 'docs/DEVICE.md')

NAV_ANCHOR = """    private fun disableNavigationBarContrast() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            window.isNavigationBarContrastEnforced = false
        }
    }
"""

NAV_ADD = """
    // rhDevice463: 120Hz 面板在部分 HyperOS 版本上默认不给第三方应用「触摸升帧」，
    // 这里显式打开一次。只影响手指按在屏幕上的那几帧，静止画面仍按系统自己的策略走，
    // 所以这不是把屏幕锁死在 120Hz（那是耗电 bug，不是优化）。API 35 以下没这个开关。
    private fun enableHighRefreshOnTouch() {
        if (Build.VERSION.SDK_INT < 35) return
        try {
            window.setFrameRateBoostOnTouchEnabled(true)
        } catch (t: Throwable) {
            Log.w("RouteActivity", "frame rate boost unavailable: ${t.message}")
        }
    }
"""

CALL_ANCHOR = """        enableEdgeToEdge()
        disableNavigationBarContrast()
"""
CALL_NEW = """        enableEdgeToEdge()
        disableNavigationBarContrast()
        enableHighRefreshOnTouch()
"""

IMPORT_ANCHOR = "import android.os.Bundle" + NL
IMPORT_ADD = "import android.util.Log" + NL

GEN_IMPORT_ANCHOR = "import androidx.compose.ui.unit.dp" + NL
GEN_IMPORT_ADD = ("import android.content.Intent" + NL
                  + "import android.os.Build" + NL
                  + "import androidx.compose.ui.platform.LocalContext" + NL
                  + "import me.rerere.rikkahub.data.ai.tools.local.PermissionHelper" + NL)

CTX_ANCHOR = "    val scrollBehavior = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()" + NL
CTX_NEW = CTX_ANCHOR + "    val context = LocalContext.current" + NL

TTS_ANCHOR = """                    item(
                        headlineContent = { Text(stringResource(R.string.setting_display_page_auto_play_tts_title)) },
                        supportingContent = { Text(stringResource(R.string.setting_display_page_auto_play_tts_desc)) },
                        trailingContent = {
                            Switch(
                                checked = displaySetting.autoPlayTTSAfterGeneration,
                                onCheckedChange = {
                                    updateDisplaySetting(displaySetting.copy(autoPlayTTSAfterGeneration = it))
                                }
                            )
                        },
                    )
"""

TTS_ADD = """                    // rhDevice463: 小米/红米/POCO 的省电策略会在切后台时掐掉长回答的流式请求，
                    // 权限和 Intent 早就有了（PermissionHelper），只是界面上一直没有入口。
                    if (isXiaomiFamily()) {
                        item(
                            onClick = {
                                val request = PermissionHelper.requestIgnoreBatteryOptimizationsIntent(context)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                val opened = runCatching { context.startActivity(request) }.isSuccess
                                if (!opened) {
                                    runCatching {
                                        context.startActivity(
                                            PermissionHelper.batteryOptimizationsListIntent()
                                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                        )
                                    }
                                }
                            },
                            headlineContent = { Text(stringResource(R.string.setting_device_battery_title)) },
                            supportingContent = { Text(stringResource(R.string.setting_device_battery_desc)) },
                        )
                    }
"""

HELPER_ANCHOR = "/**" + NL + " * Parses the paste-long-text-as-file threshold field."
HELPER_ADD = """/**
 * rhDevice463: 只用来决定「省电豁免」那一行是否显示。小米系 ROM 的省电策略最激进，
 * 别的厂商不需要被塞这条，所以按制造商/品牌认，不按 SDK 版本认。
 */
private fun isXiaomiFamily(): Boolean {
    val brand = (Build.MANUFACTURER + " " + Build.BRAND).lowercase()
    return brand.contains("xiaomi") || brand.contains("redmi") || brand.contains("poco")
}

"""

CT_OLD = """                }
            }
        ) { index ->"""
CT_NEW = """                }
            },
            contentType = { index ->
                when (conversations[index]) {
                    is ConversationListItem.DateHeader -> "date_header"
                    is ConversationListItem.PinnedHeader -> "pinned_header"
                    is ConversationListItem.Item -> "conversation"
                }
            }
        ) { index ->"""

STRINGS = {
    STR_EN: '''    <string name="setting_device_battery_title">Keep long answers alive</string>
    <string name="setting_device_battery_desc">Xiaomi / Redmi / POCO only: opens the battery-optimisation dialog. Without it the system can cut a long streaming answer the moment you switch apps.</string>
''',
    STR_ZH: '''    <string name="setting_device_battery_title">别让系统掐断长回答</string>
    <string name="setting_device_battery_desc">小米 / 红米 / POCO 专用：跳转「电池优化」白名单。不加的话，长回答生成到一半切到别的应用，系统会把它掐掉。</string>
''',
}

DOC_BODY = """# Device profile - Xiaomi 23117RK66C, Android 17 (SDK 37)

Written for batch 463. Everything below was measured against a shipped APK, not
against a README. Re-run the checks after any toolchain bump.

| Property | Requirement | This build |
|---|---|---|
| ABI | arm64 only | `lib/arm64-v8a` only |
| Zip alignment | 16 KB pages | OK (`zipalign -c -P 16 -v 4`) |
| ELF alignment | `PT_LOAD` `p_align == 0x4000` | OK |
| targetSdk / minSdk | 37 / 26 | 37 / 26 |
| Predictive back | opted in | `enableOnBackInvokedCallback="true"` |
| Edge-to-edge | enforced from API 35 | `enableEdgeToEdge()` |
| Dynamic colour | Material You | `dynamicLight/DarkColorScheme` |
| Local network | API 37 gate | `ACCESS_LOCAL_NETWORK` |
| High refresh | boost on touch | `enableHighRefreshOnTouch()` |
| Xiaomi power saver | exemption from UI | general settings row |
"""


def replace_once(path, old, new, label, marker):
    text = io.open(path, encoding='utf-8').read()
    if marker in text:
        print('%-20s already' % label)
        return 0
    if text.count(old) != 1:
        raise SystemExit('%s: anchor matched %d times' % (label, text.count(old)))
    io.open(path, 'w', encoding='utf-8').write(text.replace(old, new, 1))
    print('%-20s ok' % label)
    return 1


def main():
    changed = 0

    # 1. 触摸升帧
    changed += replace_once(ACT, NAV_ANCHOR, NAV_ANCHOR + NAV_ADD, 'refresh function', 'enableHighRefreshOnTouch')
    changed += replace_once(ACT, CALL_ANCHOR, CALL_NEW, 'refresh call', NL + '        enableHighRefreshOnTouch()')
    text = io.open(ACT, encoding='utf-8').read()
    if 'import android.util.Log' not in text:
        io.open(ACT, 'w', encoding='utf-8').write(text.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + IMPORT_ADD, 1))
        print('%-20s ok' % 'log import')
        changed += 1
    else:
        print('%-20s already' % 'log import')

    # 2. 设置页：小米省电豁免入口
    changed += replace_once(GEN, GEN_IMPORT_ANCHOR, GEN_IMPORT_ANCHOR + GEN_IMPORT_ADD,
                            'settings imports', 'PermissionHelper')
    changed += replace_once(GEN, CTX_ANCHOR, CTX_NEW, 'settings context', 'val context = LocalContext.current')
    changed += replace_once(GEN, TTS_ANCHOR, TTS_ANCHOR + TTS_ADD, 'settings row', 'setting_device_battery_title')
    changed += replace_once(GEN, HELPER_ANCHOR, HELPER_ADD + HELPER_ANCHOR, 'xiaomi helper', 'private fun isXiaomiFamily')

    # 3. 抽屉列表复用类型
    changed += replace_once(LIST, CT_OLD, CT_NEW, 'drawer contentType', 'contentType = { index ->')

    # 4. 文案
    for path, body in STRINGS.items():
        text = io.open(path, encoding='utf-8').read()
        if 'setting_device_battery_title' in text:
            print('%-20s already' % os.path.basename(os.path.dirname(path)))
            continue
        if text.count('</resources>') != 1:
            raise SystemExit('%s: resources close tag not unique' % path)
        io.open(path, 'w', encoding='utf-8').write(text.replace('</resources>', body + '</resources>', 1))
        print('%-20s ok' % os.path.basename(os.path.dirname(path)))
        changed += 1

    # 5. 设备档案：仓库里已有就以仓库为准，脚本不再覆盖
    if os.path.exists(DOC):
        print('%-20s already' % 'docs/DEVICE.md')
    else:
        io.open(DOC, 'w', encoding='utf-8').write(DOC_BODY)
        print('%-20s ok' % 'docs/DEVICE.md')
        changed += 1

    # 6. 结构后置条件：Kotlin 花括号/圆括号必须仍然成对
    for path, label in ((ACT, 'RouteActivity'), (GEN, 'GeneralPage'), (LIST, 'ConversationList')):
        text = io.open(path, encoding='utf-8').read()
        if text.count('{') != text.count('}') or text.count('(') != text.count(')'):
            raise SystemExit('%s: bracket count changed shape' % label)
    text = io.open(GEN, encoding='utf-8').read()
    if text.count('if (isXiaomiFamily())') != 1 or text.count('private fun isXiaomiFamily') != 1:
        raise SystemExit('GeneralPage: xiaomi helper wired wrong')
    if io.open(STR_EN, encoding='utf-8').read().count('setting_device_battery_title') != 1:
        raise SystemExit('en string missing')
    if io.open(STR_ZH, encoding='utf-8').read().count('setting_device_battery_title') != 1:
        raise SystemExit('zh string missing')
    print('%-20s ok' % 'post conditions')

    print('changed:%d' % changed)
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
