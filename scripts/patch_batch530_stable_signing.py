#!/usr/bin/env python3
# rh530: fixed test signing. The repo carries one test keystore (base64); python decodes it into
#   app/build/rh-signing.jks and gradle signs with it when no real secrets are configured, so every
#   build shares one certificate and a newer APK installs over the older one without wiping data.
#   All changes are extra fallback branches: with real secrets the old path wins, and when the
#   keystore file is absent the previous debug-signing fallback stays exactly as it was.
#   Nothing here imports java.* into the gradle script (that was the first failure: java.util
#   resolves to the Gradle java extension inside kts), so the script change is three plain vals.
import base64
import io
import os
import sys

ROOT = os.getcwd()
GRADLE = os.path.join(ROOT, "app", "build.gradle.kts")
B64 = os.path.join(ROOT, "scripts", "rh_signing.jks.b64")
KEYSTORE = os.path.join(ROOT, "app", "build", "rh-signing.jks")


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def decode_keystore():
    # rh530: 只在文件真的能解码、而且像 DER/PKCS12 内容时才落盘，避免半截数据把签名搞坏。
    if not os.path.isfile(B64):
        print("rh530: no repository test keystore, keeping the debug-signing fallback")
        return False
    try:
        raw = base64.b64decode(read(B64).strip(), validate=False)
    except Exception as exc:
        print("rh530: keystore base64 invalid, keeping the debug-signing fallback: " + str(exc))
        return False
    if len(raw) < 1000 or raw[0] != 0x30:
        print("rh530: keystore bytes look wrong, keeping the debug-signing fallback")
        return False
    parent = os.path.dirname(KEYSTORE)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(KEYSTORE, "wb") as f:
        f.write(raw)
    print("rh530: wrote fixed test keystore (" + str(len(raw)) + " bytes)")
    return True


def patch_gradle(text):
    if "rh530SigningActive" in text:
        return text, "already"

    old_anchor = (
        "        !releaseKeyPassword.isNullOrBlank()" + chr(10)
    )
    new_anchor = (
        "        !releaseKeyPassword.isNullOrBlank()" + chr(10) + chr(10) +
        "    // rh530: 仓库自带的固定测试签名（补丁脚本解码到 app/build/rh-signing.jks）。" + chr(10) +
        "    //   证书每次一样，新版能直接覆盖安装，聊天记录/供应商/统计都留着。" + chr(10) +
        "    //   真密钥（CI Secrets）存在时优先用真的；文件不在就走原来的 debug 兜底。" + chr(10) +
        "    val rh530KeystoreFile = rootProject.file(" + chr(34) + "app/build/rh-signing.jks" + chr(34) + ")" + chr(10) +
        "    val rh530SigningActive = !hasFixedReleaseSigning && rh530KeystoreFile.isFile" + chr(10)
    )
    if old_anchor not in text:
        return text, "no signing anchor"
    text = text.replace(old_anchor, new_anchor, 1)

    old_signing = (
        "            if (hasFixedReleaseSigning) {" + chr(10) +
        "                storeFile = file(releaseStoreFile!!)" + chr(10) +
        "                storePassword = releaseStorePassword" + chr(10) +
        "                keyAlias = releaseKeyAlias" + chr(10) +
        "                keyPassword = releaseKeyPassword" + chr(10) +
        "            }" + chr(10)
    )
    new_signing = (
        old_signing.rstrip(chr(10)) + " else if (rh530SigningActive) {" + chr(10) +
        "                storeFile = rh530KeystoreFile" + chr(10) +
        "                storePassword = " + chr(34) + "rikkahub" + chr(34) + chr(10) +
        "                keyAlias = " + chr(34) + "rikkahub" + chr(34) + chr(10) +
        "                keyPassword = " + chr(34) + "rikkahub" + chr(34) + chr(10) +
        "            }" + chr(10)
    )
    if old_signing not in text:
        return text, "no signing block"
    text = text.replace(old_signing, new_signing, 1)

    old_cond = "            signingConfig = if (hasFixedReleaseSigning) {" + chr(10)
    new_cond = "            signingConfig = if (hasFixedReleaseSigning || rh530SigningActive) {" + chr(10)
    if old_cond not in text:
        return text, "no signingConfig condition"
    text = text.replace(old_cond, new_cond, 1)
    return text, "patched"


def main():
    if not os.path.isfile(GRADLE):
        print("rh530: app/build.gradle.kts not found")
        sys.exit(2)
    decode_keystore()
    text = read(GRADLE)
    text, status = patch_gradle(text)
    if status == "already":
        print("rh530: stable signing already present")
        return
    if status != "patched":
        print("rh530: " + status)
        sys.exit(2)
    write(GRADLE, text)
    print("rh530: repo test signing wired as fallback (cert stays identical across builds)")


if __name__ == "__main__":
    main()
