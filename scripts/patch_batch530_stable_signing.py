#!/usr/bin/env python3
# rh530: fixed test signing. The repo carries one test keystore (base64); when CI has no real
#   secrets we sign with it, so every build shares one certificate and a newer APK can install
#   over the older one without wiping conversations, providers or stats. Real secrets still win.
#   Every change here is an extra fallback branch; if the file is missing the old behaviour is intact.
import base64
import io
import os
import sys

ROOT = os.getcwd()
GRADLE = os.path.join(ROOT, "app", "build.gradle.kts")


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def patch_gradle(text):
    if "rh530RepoSigningActive" in text:
        return text, "already"

    # rh530: 在 .kts 里 java 是 Gradle 的 java 扩展，写全名 java.util.Base64 会解析失败，
    #   必须在文件顶部 import，正文里只用短名。
    if "import java.security.KeyStore" not in text:
        text = (
            "import java.security.KeyStore" + chr(10)
            + "import java.util.Base64" + chr(10)
            + chr(10) + text
        )

    precompute_lines = [
        "",
        "// rh530: 仓库自带的测试签名。同一个证书的包可以覆盖安装，聊天记录、供应商、",
        "//   统计都留着，不用先卸载再导备份。真密钥（CI Secrets）存在时优先用真的。",
        "//   这里只在四个密钥属性都没配时兜底；解码或校验失败就当作没有，不会把构建搞红。",
        "val rh530RepoSigningB64 = rootProject.layout.projectDirectory.file(" + chr(34) + "scripts/rh_signing.jks.b64" + chr(34) + ").asFile",
        "val rh530RepoKeystoreFile = layout.buildDirectory.file(" + chr(34) + "rh-signing/rh_signing.jks" + chr(34) + ").get().asFile",
        "val rh530RepoSigningActive: Boolean = run {",
        "    if (!rh530RepoSigningB64.isFile) return@run false",
        "    runCatching {",
        "        val decoded = Base64.getMimeDecoder().decode(rh530RepoSigningB64.readText())",
        "        rh530RepoKeystoreFile.parentFile?.mkdirs()",
        "        rh530RepoKeystoreFile.writeBytes(decoded)",
        "        val ks = KeyStore.getInstance(" + chr(34) + "PKCS12" + chr(34) + ")",
        "        rh530RepoKeystoreFile.inputStream().use { inner -> ks.load(inner, " + chr(34) + "rikkahub" + chr(34) + ".toCharArray()) }",
        "        ks.containsAlias(" + chr(34) + "rikkahub" + chr(34) + ")",
        "    }.getOrDefault(false)",
        "}",
        "",
    ]

    anchor_android = chr(10) + "android {" + chr(10)
    if anchor_android not in text:
        return text, "no android block"
    text = text.replace(
        anchor_android,
        chr(10) + chr(10).join(precompute_lines) + "android {" + chr(10),
        1,
    )

    old_signing = (
        "            if (hasFixedReleaseSigning) {" + chr(10) +
        "                storeFile = file(releaseStoreFile!!)" + chr(10) +
        "                storePassword = releaseStorePassword" + chr(10) +
        "                keyAlias = releaseKeyAlias" + chr(10) +
        "                keyPassword = releaseKeyPassword" + chr(10) +
        "            }" + chr(10)
    )
    new_signing = (
        old_signing.rstrip(chr(10)) + " else if (rh530RepoSigningActive) {" + chr(10) +
        "                // rh530: 固定测试签名兜底，证书每次一样，新版能直接覆盖装。" + chr(10) +
        "                storeFile = rh530RepoKeystoreFile" + chr(10) +
        "                storeType = " + chr(34) + "PKCS12" + chr(34) + chr(10) +
        "                storePassword = " + chr(34) + "rikkahub" + chr(34) + chr(10) +
        "                keyAlias = " + chr(34) + "rikkahub" + chr(34) + chr(10) +
        "                keyPassword = " + chr(34) + "rikkahub" + chr(34) + chr(10) +
        "            }" + chr(10)
    )
    if old_signing not in text:
        return text, "no signing block"
    text = text.replace(old_signing, new_signing, 1)

    old_cond = (
        "            signingConfig = if (hasFixedReleaseSigning) {" + chr(10)
    )
    new_cond = (
        "            signingConfig = if (hasFixedReleaseSigning || rh530RepoSigningActive) {" + chr(10)
    )
    if old_cond not in text:
        return text, "no signingConfig condition"
    text = text.replace(old_cond, new_cond, 1)
    return text, "patched"


def main():
    if not os.path.isfile(GRADLE):
        print("rh530: app/build.gradle.kts not found")
        sys.exit(1)
    text = read(GRADLE)
    text, status = patch_gradle(text)
    if status == "already":
        print("rh530: stable signing already present")
        return
    if status != "patched":
        print("rh530: " + status)
        sys.exit(1)
    write(GRADLE, text)
    print("rh530: repo test signing wired as fallback (cert stays identical across builds)")


if __name__ == "__main__":
    main()
