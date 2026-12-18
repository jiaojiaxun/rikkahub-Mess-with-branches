'''batch431: 对抗性自检发现的四个问题，一次修掉

【1. patch427 不是幂等的（真 bug，已复现）】
427 的 edit() 用 `if new in src and old not in src` 判断「已应用」。但它的
new 往往原样保留了 old（例如 Settings 字段 = 原块 + 新字段），于是 old 永远
还在 src 里，判断失效，第二次重放会**重复插入**。
本地实测：连跑两次后 `val iosDesignEnabled` 和设置页那一行各出现 2 次，
`import ...LocalIosTheme` 也重复。CI 的 build-apk 只跑一次所以没炸，但
patch-health 会重放，迟早炸成「重复声明」编译失败。
本批给 427 的 edit() 加 skip_if，用独立标记判断，并修好三处调用。

【2. 设置页文案与功能不符】
「iOS 风格界面」开关在**没选 iOS 主题**时显示「已回退到 Material 3 原版」，
可那时候本来就没有 iOS 样式，开关根本没生效——成交互假象。
改成按 themeId 分三种文案。

【3. README / CHANGELOG 的补丁数过时】
文档里 4 处写死「422 个补丁」，实际已经 431 个。改成不带数字的表述，
以后再也不会对不上。

【4. patch-health 不检查幂等】
它只统计「静默失败」（锚点丢失），查不出重复插入。加一个只报告的
幂等探针：重放一遍补丁，比对 tree 变更行数，不一致就发警告。
先不阻塞构建——历史上可能还有别的非幂等脚本，直接卡死会挡掉发版。

【本批不改】
keystore 私钥以 base64 提交进了公开仓库，任何人拿到都能签一个同包名
（excp.rikkahub）的 APK 来伪装成更新。这是有意的取舍（没有它就没法覆盖
安装），但属于真实风险，需由使用者知情。本批不做改动。

【验证锚点】
连跑 431 两次，`val iosDesignEnabled` 计数必须保持 1。
'''

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")

P427 = os.path.join(ROOT, "scripts/patch_batch427_ios_design_toggle.py")
SETTING_PAGE = os.path.join(JAVA, "ui/pages/setting/SettingPage.kt")
README = os.path.join(ROOT, "README.md")
CHANGELOG = os.path.join(ROOT, "docs/FORK-CHANGELOG.md")
HEALTH = os.path.join(ROOT, ".github/workflows/patch-health.yml")

MARK = "batch431"
errs = []


def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    if skip_if and skip_if in src:
        print("    %-26s already applied" % label)
        return
    n = src.count(old)
    if n != count:
        errs.append("%s: anchor matched %d times (want %d)" % (label, n, count))
        return
    io.open(path, "w", encoding="utf-8").write(src.replace(old, new, count))
    print("    %-26s patched" % label)


def main():
    print("== " + MARK + ": fix what the self-audit found")

    # 1. 修 427 的幂等
    edit(
        P427,
        """def edit(path, old, new, label, count=1):
    src = io.open(path, encoding="utf-8").read()
    if new in src and old not in src:""",
        """def edit(path, old, new, label, count=1, skip_if=None):
    src = io.open(path, encoding="utf-8").read()
    # batch431: old 往往是 new 的子串（new = 新增内容 + old），只看 old 会让
    # 「已应用」检测失效，第二次重放就会重复插入。必须用独立标记判断。
    if skip_if and skip_if in src:
        print("    %-22s already applied" % label)
        return
    if new in src and old not in src:""",
        "427 edit()",
        skip_if="skip_if and skip_if in src",
    )
    edit(
        P427,
        """        "Settings 字段",
    )""",
        """        "Settings 字段",
        skip_if="val iosDesignEnabled",
    )""",
        "427 Settings 调用",
        skip_if='skip_if="val iosDesignEnabled"',
    )
    edit(
        P427,
        """        "Switch import",
    )""",
        """        "Switch import",
        skip_if="import me.rerere.rikkahub.ui.theme.LocalIosTheme",
    )""",
        "427 Switch import 调用",
        skip_if='skip_if="import me.rerere.rikkahub.ui.theme.LocalIosTheme"',
    )
    edit(
        P427,
        """        "设置页开关",
    )""",
        """        "设置页开关",
        skip_if='Text("iOS 风格界面")',
    )""",
        "427 设置页调用",
        skip_if="skip_if='Text(\"iOS 风格界面\")'",
    )

    # 2. 文案与功能对齐
    edit(
        SETTING_PAGE,
        """                            Text(
                                if (settings.iosDesignEnabled) {
                                    "液态玻璃、圆角分组、iOS 开关与弹窗"
                                } else {
                                    "已回退到 Material 3 原版"
                                }
                            )""",
        """                            Text(
                                // batch431: 没选 iOS 主题时开关本来就不生效，别再写「已回退」
                                when {
                                    settings.themeId != "ios" -> "当前主题不含 iOS 样式，这个开关对它无效"
                                    settings.iosDesignEnabled -> "液态玻璃、圆角分组、iOS 开关与弹窗"
                                    else -> "已回退到 Material 3 原版"
                                }
                            )""",
        "设置页文案",
        skip_if='settings.themeId != "ios" -> "当前主题不含 iOS 样式',
    )

    # 3. 文档去掉写死的补丁数
    edit(
        README,
        "builds the app by replaying 422 ordered `scripts/patch_*.py` scripts over",
        "builds the app by replaying the ordered `scripts/patch_*.py` scripts over",
        "README 第36行",
        skip_if="replaying the ordered `scripts/patch_*.py`",
    )
    edit(
        README,
        "422 ordered patches sit on top of the agent layer.",
        "The ordered patch scripts sit on top of the agent layer.",
        "README 第42行",
        skip_if="The ordered patch scripts sit on top",
    )
    edit(
        README,
        "→ 422 patch scripts →",
        "→ patch scripts →",
        "README 第281行",
        skip_if="→ patch scripts →",
    )
    edit(
        README,
        "`scripts/patch_*.py`（422 个）",
        "`scripts/patch_*.py`（按编号顺序）",
        "README 第314行",
        skip_if="`scripts/patch_*.py`（按编号顺序）",
    )
    edit(
        CHANGELOG,
        "## Fork changelog (batch 1 - 422)",
        "## Fork changelog (batch 1 onwards)",
        "CHANGELOG 标题",
        skip_if="## Fork changelog (batch 1 onwards)",
    )

    # 4. patch-health 加幂等探针（只报告，不阻塞）
    edit(
        HEALTH,
        "      - name: Cancel the APK build for this commit",
        """      - name: Idempotency probe (report only)
        # Replaying the whole patch set must not change the tree any further.
        # A patch whose "already applied" guard is wrong re-inserts its block,
        # which only surfaces much later as a duplicate declaration at compile
        # time. Report only for now: older scripts may not all be idempotent yet.
        continue-on-error: true
        run: |
          set -uo pipefail
          before=$(git diff --numstat | awk '{a+=$1+$2} END {print a+0}')
          for s in scripts/patch_*.py; do python3 "$s" >/dev/null 2>&1 || true; done
          after=$(git diff --numstat | awk '{a+=$1+$2} END {print a+0}')
          echo "tree delta before=$before after=$after"
          if [ "$after" -ne "$before" ]; then
            echo "::warning::replaying patches added $((after-before)) changed lines - a patch is not idempotent"
          else
            echo "::notice::all patches are idempotent"
          fi

      - name: Cancel the APK build for this commit""",
        "patch-health 幂等探针",
        skip_if="Idempotency probe",
    )

    if errs:
        print("    FAILED:")
        for e in errs:
            print("      - " + e)
        print("    RESULT:FAIL")
        sys.exit(2)

    # 汇总自检
    p = io.open(P427, encoding="utf-8").read()
    if p.count("skip_if=") < 4:
        print("    FAILED: 427 still lacks skip_if guards")
        print("    RESULT:FAIL")
        sys.exit(2)
    rd = io.open(README, encoding="utf-8").read()
    if "422" in rd:
        print("    FAILED: README still mentions 422")
        print("    RESULT:FAIL")
        sys.exit(2)
    h = io.open(HEALTH, encoding="utf-8").read()
    if "Idempotency probe" not in h:
        print("    FAILED: health probe missing")
        print("    RESULT:FAIL")
        sys.exit(2)

    print("    RESULT:OK")


if __name__ == "__main__":
    main()
