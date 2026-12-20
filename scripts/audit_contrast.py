'''配色对比度闸门：按 WCAG 2.2 AA 验关键组合，不达标就让 CI 红。

检查三类：
1. SC 1.4.11 非文本（AA，3:1）——玻璃描边是分组卡片的轮廓线，浅色白底、
   深色深底上都必须 ≥ 3.0，低于这个值就是"看得见但看不清"。
2. SC 1.4.3 正文（AA，4.5:1）——onX 系列压在自己的 X 上。色板原值允许不达标，
   但经过 batch433 的运行时兜底（readableOnColor 在黑/白里择优）之后必须 ≥ 4.5。
3. SC 1.4.3 次要文字（AA，4.5:1）——onSurfaceVariant 经 batch435 校准后，
   对 surface 家族里最亮的容器也必须 ≥ 4.5。

阈值按原始值直接比，不做取整：4.49 就是不够。
说明：WCAG 本身只定义阈值，没有明文写"不得四舍五入"；这条是做工具时的实践
（WebAIM 等对比度工具均保留两位小数比较），写在这里是为了让判读口径固定。
'''

import glob
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAVA = os.path.join(ROOT, "app/src/main/java/me/rerere/rikkahub")
GLASS = os.path.join(JAVA, "ui/theme/Glass.kt")
PRESETS = os.path.join(JAVA, "ui/theme/presets")

# 兜底用的墨色，与 Theme.kt 里 readableOnColor 的 ink 保持一致
INK = "111114"
WHITE = "FFFFFF"


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rgb(h):
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def luminance(h):
    r, g, b = _rgb(h)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def composite(fg, alpha, bg):
    """把 fg 以 alpha 叠在 bg 上，返回合成色 hex。"""
    return "".join(
        "%02X" % round(f * alpha + b * (1 - alpha))
        for f, b in zip(_rgb(fg), _rgb(bg))
    )


def check_border(fails, notes):
    """SC 1.4.11：玻璃描边两侧都要 ≥ 3.0"""
    src = io.open(GLASS, encoding="utf-8").read()
    if "fun glassBorderBrush" not in src:
        notes.append("glassBorderBrush not found in Glass.kt, skipped")
        return

    body = src[src.index("fun glassBorderBrush"):]
    body = body[:body.index("\n}")]

    cases = [
        ("浅色", "Black", WHITE, "FFFFFF"),
        ("深色", "White", "1C1C1E", "1C1C1E"),
    ]
    for label, colour, bg, bg_name in cases:
        m = re.search(r"Color\.%s\.copy\(alpha\s*=\s*([0-9.]+)f\)" % colour, body)
        if not m:
            if "SolidColor" in body:
                fails.append("%s描边: 用了 SolidColor 但没找到 Color.%s.copy(alpha=)" % (label, colour))
            else:
                notes.append("%s描边: 仍是渐变 Brush，无法单一取值，跳过" % label)
            continue
        alpha = float(m.group(1))
        fg = "000000" if colour == "Black" else "FFFFFF"
        merged = composite(fg, alpha, bg)
        c = contrast(merged, bg_name)
        ok = c >= 3.0
        print("  %s描边  alpha=%.2f  合成 #%s  对 #%s = %.2f : 1  %s"
              % (label, alpha, merged, bg_name, c, "PASS" if ok else "FAIL(<3.0)"))
        if not ok:
            fails.append("%s描边 %.2f : 1 < 3.0（非文本对比）" % (label, c))


def _parse_theme(path):
    src = io.open(path, encoding="utf-8").read()
    symbols = {}
    for m in re.finditer(r"(?:private\s+)?val\s+(\w+)\s*=\s*Color\(0x[Ff]{2}([0-9A-Fa-f]{6})\)", src):
        symbols[m.group(1)] = m.group(2).upper()

    schemes = {}
    for name in ("lightColorScheme", "darkColorScheme"):
        for m in re.finditer(name + r"\(", src):
            i, depth = m.end(), 1
            while i < len(src) and depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            fields = {}
            for fm in re.finditer(r"^\s*(\w+)\s*=\s*(.+?),?\s*$", src[m.end():i - 1], re.M):
                key, expr = fm.group(1), fm.group(2).strip().rstrip(",")
                h = re.search(r"Color\(0x[Ff]{2}([0-9A-Fa-f]{6})\)", expr)
                if h:
                    fields[key] = h.group(1).upper()
                elif expr in symbols:
                    fields[key] = symbols[expr]
            if fields:
                schemes[name.replace("ColorScheme", "")] = fields
    return schemes


def check_foregrounds(fails, notes):
    """SC 1.4.3：433 兜底后 onX 对 X 必须 ≥ 4.5"""
    targets = [
        ("onPrimary", "primary"),
        ("onSecondary", "secondary"),
        ("onTertiary", "tertiary"),
        ("onError", "error"),
    ]
    checked = 0
    for path in sorted(glob.glob(os.path.join(PRESETS, "*.kt"))):
        theme = os.path.basename(path)[:-3].replace("Theme", "")
        for mode, fields in _parse_theme(path).items():
            for on_key, bg_key in targets:
                if on_key not in fields or bg_key not in fields:
                    continue
                bg = fields[bg_key]
                # 模拟 batch433：在黑与白之间选对比更高者
                best = max((INK, WHITE), key=lambda ink: contrast(ink, bg))
                c = contrast(best, bg)
                checked += 1
                if c < 4.5:
                    fails.append("%s/%s %s 压 #%s：兜底后最优 %.2f : 1 < 4.5"
                                 % (theme, mode, on_key, bg, c))
    if checked == 0:
        notes.append("没有解析到任何 onX/primary 组合，检查解析逻辑")
    else:
        print("  文本对比（兜底后）: %d 组已验" % checked)


def _readable_on(fg, bg, target=4.5):
    """复刻 Theme.kt 里 batch435 readableOn 的行为，用于验证它确实能兜住。"""
    if contrast(fg, bg) >= target:
        return fg, 0
    darken = luminance(bg) > 0.5
    r, g, b = _rgb(fg)

    def clamp(v):
        return max(0, min(255, v))

    for n in range(1, 65):
        if darken:
            r, g, b = r * 0.94, g * 0.94, b * 0.94
        else:
            r, g, b = r + (255 - r) * 0.10, g + (255 - g) * 0.10, b + (255 - b) * 0.10
        cur = "%02X%02X%02X" % tuple(round(clamp(x)) for x in (r, g, b))
        if contrast(cur, bg) >= target:
            return cur, n
    return "%02X%02X%02X" % tuple(round(clamp(x)) for x in (r, g, b)), 64


CONTAINERS = (
    "surface", "background",
    "surfaceContainerLowest", "surfaceContainerLow", "surfaceContainer",
    "surfaceContainerHigh", "surfaceContainerHighest", "surfaceVariant",
)


def check_surface_variant(fails):
    """SC 1.4.3：次要文字经 435 校准后，对最亮的容器也要 >= 4.5"""
    checked = 0
    for path in sorted(glob.glob(os.path.join(PRESETS, "*.kt"))):
        theme = os.path.basename(path)[:-3].replace("Theme", "")
        for mode, fields in _parse_theme(path).items():
            fg = fields.get("onSurfaceVariant")
            if not fg:
                continue
            cands = [fields[k] for k in CONTAINERS if k in fields]
            if not cands:
                continue
            lightest = max(cands, key=luminance)
            out, steps = _readable_on(fg, lightest)
            c = contrast(out, lightest)
            checked += 1
            if c < 4.5:
                fails.append("%s/%s onSurfaceVariant 校准 %d 次后仍 %.2f : 1（对最亮容器 #%s）"
                             % (theme, mode, steps, c, lightest))
    print("  onSurfaceVariant（435 校准后）: %d 组已验" % checked)


def main():
    print("== WCAG 2.2 AA 配色闸门 ==")
    fails, notes = [], []

    print("\n[1] 非文本对比（SC 1.4.11, 3:1）")
    check_border(fails, notes)

    print("\n[2] 正文对比（SC 1.4.3, 4.5:1）")
    check_foregrounds(fails, notes)

    print("\n[3] 次要文字（SC 1.4.3, 4.5:1，batch435 校准后）")
    check_surface_variant(fails)

    for n in notes:
        print("  note: " + n)

    print()
    if fails:
        print("RESULT: FAIL — %d 处不达标" % len(fails))
        for f in fails:
            print("  - " + f)
        sys.exit(1)
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
