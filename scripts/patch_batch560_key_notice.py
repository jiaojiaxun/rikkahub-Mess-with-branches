# -*- coding: utf-8 -*-
# rh560（2/2）：设置页把“哪把钥匙没拉到模型”提示出来 + 验包标记。
import io
import os
import sys

NL = chr(10)
KQ = chr(34)
PQ = chr(39)
ROOT = os.getcwd()
PAGE = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub/ui/pages/setting/SettingProviderDetailPage.kt")
VERIFY = os.path.join(ROOT, "scripts/verify_apk_markers.py")

LOG_CALL = (
    "                    android.util.Log.d("
    + KQ + "rh560" + KQ + ", " + KQ + "rh560-key-notice failed=" + KQ + " + rh560Failed.size)"
)

OLD_UI = "            value = ModelListLoadState(models = sorted, phase = 4)"

NEW_UI = (
    OLD_UI + NL
    + "                // rh560: 哪几把钥匙没拉到模型，这里说一声，别静默" + NL
    + "                val rh560Failed = me.rerere.ai.util.ModelFetchTrace" + NL
    + "                    .failedKeys(providerSetting.id.toString())" + NL
    + "                if (rh560Failed.isNotEmpty()) {" + NL
    + LOG_CALL + NL
    + "                    toaster.show(" + NL
    + "                        message = " + KQ + "密钥 " + KQ
    + " + rh560Failed.joinToString(" + KQ + "、"
    + KQ + ") { (it + 1).toString() } + " + KQ + " 没拉到模型（已重试仍为空）" + KQ + "," + NL
    + "                        type = ToastType.Error," + NL
    + "                    )" + NL
    + "                }"
)

OLD_MARK = (
    "    (" + PQ + "stats snapshot cache file" + PQ + ", "
    + PQ + "stats_snapshot.json" + PQ + "),"
)

NEW_MARK = (
    OLD_MARK + NL
    + "    # rh560: 多密钥拉模型——钥匙之间留间隔、单把失败重试、失败序号提示到界面" + NL
    + "    (" + PQ + "rh560 key retry" + PQ + ", " + PQ + "rh560-key-retry" + PQ + ")," + NL
    + "    (" + PQ + "rh560 key notice" + PQ + ", " + PQ + "rh560-key-notice" + PQ + "),"
)


def read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def main():
    out = []
    text = read(PAGE)
    if "rh560" in text:
        out.append("SKIP page")
    elif text.count(OLD_UI) != 1:
        print("rh560b: 设置页锚点不唯一 count=" + str(text.count(OLD_UI)))
        return 1
    else:
        write(PAGE, text.replace(OLD_UI, NEW_UI, 1))
        out.append("page")

    text = read(VERIFY)
    if "rh560-key-retry" in text:
        out.append("SKIP verify")
    elif text.count(OLD_MARK) != 1:
        print("rh560b: 标记锚点不唯一 count=" + str(text.count(OLD_MARK)))
        return 1
    else:
        write(VERIFY, text.replace(OLD_MARK, NEW_MARK, 1))
        out.append("verify")
    print("rh560b: " + " ".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
