'''batch430: 固定签名，让后续版本能覆盖安装

【问题】
CI runner 每次都是全新环境，没有 ~/.android/debug.keystore，AGP 现场生成
随机密钥，于是每个 APK 的证书都不一样（实测 run734 / run736 / run737 三份
证书 SHA-256 全不同）。签名不一致的包想装到已装应用上，系统直接抛
INSTALL_FAILED_UPDATE_INCOMPATIBLE，在部分机型上表现为「装到一半停住」
或者「安装界面一闪就没了」。这也是每次升级都要卸载、聊天记录全丢的根因。

【做法】
把一个固定的 debug keystore（alias androiddebugkey / 密码 android，只用于
自签名构建）以 base64 形式提交进仓库，配置阶段解码到 build 目录。release
签名优先级变成：

  1. GitHub Secrets 里的正式签名（如果配了）
  2. 仓库内固定 keystore（本批新增）
  3. runner 临时 debug 密钥（最后兜底，只会在 keystore 文件缺失时命中）

【边界，必须说清楚】
本次之前的所有包（run734 - run741）都是随机签名，新包无法直接覆盖它们，
需要卸载一次重装。从这一版往后，所有包共用同一把钥匙，可以直接覆盖升级，
不再需要卸载。

【验证锚点】
apksigner verify --print-certs 输出的证书 SHA-256，在后续各版本间应保持不变。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRADLE = os.path.join(ROOT, "app/build.gradle.kts")
KEYSTORE = os.path.join(ROOT, "app/keystore/fixed-debug.jks.b64")

MARK = "batch430"
errs = []


def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    if skip_if and skip_if in src:
        print("    %-24s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-24s patched" % label)


def main():
    print("== " + MARK + ": stable signing key")

    if not os.path.exists(KEYSTORE):
        print("    FAILED: app/keystore/fixed-debug.jks.b64 missing")
        print("    RESULT:FAIL")
        sys.exit(2)
    if os.path.getsize(KEYSTORE) < 3000:
        print("    FAILED: keystore blob too small, likely truncated")
        print("    RESULT:FAIL")
        sys.exit(2)
    print("    %-24s ok (%d bytes)" % ("keystore blob", os.path.getsize(KEYSTORE)))

    edit(
        GRADLE,
        "import com.android.build.api.dsl.Packaging\n",
        "import java.util.Base64\nimport com.android.build.api.dsl.Packaging\n",
        "import Base64",
        skip_if="import java.util.Base64",
    )

    edit(
        GRADLE,
        """                keyPassword = releaseKeyPassword
            }
        }
    }

    buildTypes {""",
        """                keyPassword = releaseKeyPassword
            }
        }
        // batch430: 仓库内置的固定 debug 密钥，配置阶段解码到 build 目录。
        // 没有它，每个 runner 现场生成的密钥都不同，相邻两版互相装不上。
        create("fixedDebug") {
            val b64 = File(projectDir, "keystore/fixed-debug.jks.b64")
            if (b64.exists()) {
                val out = File(project.layout.buildDirectory.get().asFile, "fixed-debug.jks")
                if (!out.exists()) {
                    out.parentFile.mkdirs()
                    out.writeBytes(Base64.getMimeDecoder().decode(b64.readText()))
                }
                storeFile = out
                storePassword = "android"
                keyAlias = "androiddebugkey"
                keyPassword = "android"
            }
        }
    }

    buildTypes {""",
        "signingConfigs.fixedDebug",
        skip_if="create(\"fixedDebug\")",
    )

    edit(
        GRADLE,
        """            signingConfig = if (hasFixedReleaseSigning) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }""",
        """            // batch430: 正式签名 > 仓库固定密钥 > runner 临时密钥。
            signingConfig = if (hasFixedReleaseSigning) {
                signingConfigs.getByName("release")
            } else if (File(projectDir, "keystore/fixed-debug.jks.b64").exists()) {
                signingConfigs.getByName("fixedDebug")
            } else {
                signingConfigs.getByName("debug")
            }""",
        "release 签名优先级",
        skip_if="signingConfigs.getByName(\"fixedDebug\")",
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    g = io.open(GRADLE, encoding="utf-8").read()
    if g.count('create("fixedDebug")') != 1:
        print("    FAILED: fixedDebug block count wrong")
        print("    RESULT:FAIL")
        sys.exit(2)
    if 'signingConfigs.getByName("fixedDebug")' not in g:
        print("    FAILED: release does not use fixedDebug")
        print("    RESULT:FAIL")
        sys.exit(2)
    if g.count("implementation(libs.androidx.exifinterface)") > 1:
        print("    FAILED: unrelated dependency duplicated")
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
