#!/usr/bin/env python3
# rh538: 给 536 的 prefs 写回加一道名字安检。
#   536 恢复时会按归档里的文件名去 getSharedPreferences(name)，而 SharedPreferences 的名字
#   就是 shared_prefs 下的文件名：名字里带 / 或 .. 时，一个手工改过的归档就能让 App 在私有目录
#   里任意位置落一个 xml。前缀白名单挡不住 plugin_data_../../x 这种写法，所以要显式拒绝。
#   只收紧、不放松：正常备份里的名字（固定几份 + plugin_data_<id>）一个都受影响不到。
import io
import os
import sys

NL = chr(10)
PREFS = "app/src/main/java/me/rerere/rikkahub/data/sync/ServicePrefsBackup.kt"
VERIFY = "scripts/verify_apk_markers.py"

OLD = '''    /** 只认固定几份和 plugin_data 前缀，别让包里的任意文件名指挥我们写 prefs。 */
    private fun isAllowedPrefName(name: String): Boolean =
        prefFiles.any { it.name == name } || isPluginDataName(name)'''

NEW = '''    /** 只认固定几份和 plugin_data 前缀，别让包里的任意文件名指挥我们写 prefs。 */
    private fun isAllowedPrefName(name: String): Boolean {
        // rh538: 名字就是 shared_prefs 下的文件名，出现路径分隔符或 .. 一律拒绝，
        //   否则改过的归档能让 App 在私有目录里任意位置落文件。92 是反斜杠的字符码。
        if (name.contains('/') || name.indexOf(92.toChar()) >= 0 || name.contains("..")) return false
        return prefFiles.any { it.name == name } || isPluginDataName(name)
    }'''

LOG_OLD = '''    private fun restorePrefFiles(context: Context, json: JsonObject): Int {
        var applied = 0'''

LOG_NEW = '''    private fun restorePrefFiles(context: Context, json: JsonObject): Int {
        Log.i(TAG, "恢复：SharedPreferences 名字过安检，带路径分隔符的一律拒绝")
        var applied = 0'''

MARKERS = [
    "    ('prefs name guard', 'SharedPreferences 名字过安检'),",
]


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def one(text, anchor, where):
    n = text.count(anchor)
    if n != 1:
        print("rh538: anchor not unique (" + str(n) + ") at " + where)
        sys.exit(2)


def main():
    if not os.path.isfile(PREFS):
        print("rh538: ServicePrefsBackup missing")
        sys.exit(2)

    text = read(PREFS)
    if "rh538" in text:
        print("rh538: already guarded")
    else:
        one(text, OLD, "isAllowedPrefName")
        text = text.replace(OLD, NEW, 1)
        one(text, LOG_OLD, "restorePrefFiles head")
        text = text.replace(LOG_OLD, LOG_NEW, 1)
        write(PREFS, text)
        print("rh538: prefs name guard in place")

    verify = read(VERIFY)
    if "prefs name guard" in verify:
        print("rh538: marker already there")
    else:
        anchor = "    ('theme prefs restored', '恢复：颜色模式与纯黑偏好已写回'),"
        one(verify, anchor, "verify table")
        verify = verify.replace(anchor, anchor + NL + NL.join(MARKERS), 1)
        write(VERIFY, verify)
        print("rh538: marker table extended to 75")


if __name__ == "__main__":
    main()
