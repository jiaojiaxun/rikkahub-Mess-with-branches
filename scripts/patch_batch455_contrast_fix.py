#!/usr/bin/env python3
"""batch455 - fix the contrast failures `scripts/check_contrast.py` can see.

The audit found 20 pairs below their threshold across four presets. Two of them
are the bugs people actually reported:

* `outline` in the light palettes sits at 1.6-2.3 against `surface`, which is why
  the card borders and settings field outlines are invisible in light mode;
* `onSecondary` in BlackTheme's light palette is 1.97 - a button whose label is
  harder to read than the disabled state next to it.

The rest are edges: `outlineVariant` hairlines near 1.2-1.4, ClaudeTheme's accent
used as link text at 3.70, its button label at 3.90.

The fix moves only the foreground colour, only as far as the threshold requires,
and never touches `surface`, `background` or a palette that already passes. Hue is
preserved because blending is toward black or white in sRGB, not a hue rotation.
Re-running the script is a no-op once everything passes.
"""

import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESETS = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/theme/presets')
MARK = 'rhContrast455'

COLOR_RE = re.compile(r'^(\s*(?:private\s+)?val\s+)(\w+?)(\s*=\s*Color\(0x)([0-9A-Fa-f]{8})(\).*)$')

# foreground slot -> (background slot, target ratio)
# Order matters: a surface-side colour is fixed before the label that sits on it,
# so a white label stays white and the accent gets darker instead.
TARGETS = [
    ('primary', 'surface', 4.5),
    ('primary', 'background', 4.5),
    ('error', 'surface', 4.5),
    ('outline', 'surface', 3.0),
    ('outline', 'background', 3.0),
    ('outline', 'surfaceContainer', 3.0),
    ('outlineVariant', 'surface', 1.5),
    ('onPrimary', 'primary', 4.5),
    ('onPrimaryContainer', 'primaryContainer', 4.5),
    ('onSecondary', 'secondary', 4.5),
    ('onSecondaryContainer', 'secondaryContainer', 4.5),
    ('onTertiary', 'tertiary', 4.5),
    ('onTertiaryContainer', 'tertiaryContainer', 4.5),
    ('onError', 'error', 4.5),
    ('onErrorContainer', 'errorContainer', 4.5),
]


def luminance(rgb):
    out = []
    for shift in (16, 8, 0):
        value = ((rgb >> shift) & 0xFF) / 255.0
        out.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def ratio(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def blend(rgb, anchor, amount):
    out = 0
    for shift in (16, 8, 0):
        channel = (rgb >> shift) & 0xFF
        towards = (anchor >> shift) & 0xFF
        mixed = int(round(channel + (towards - channel) * amount))
        out |= max(0, min(255, mixed)) << shift
    return out


def fix(fg, bg, target, snap=False):
    """Return `fg` adjusted just enough to clear `target` on `bg`.

    Labels snap to plain white or black when that already passes, because a
    label that drifts to #151515 still looks like a mistake, while everything
    else is blended toward black or white in small steps and stops at the first
    value that clears the bar.
    """
    if ratio(fg, bg) >= target:
        return fg
    if snap:
        for extreme in (0xFFFFFF, 0x000000):
            if ratio(extreme, bg) >= target:
                return extreme
    for step in range(1, 61):
        amount = step / 60.0
        for anchor in (0x000000, 0xFFFFFF):
            candidate = blend(fg, anchor, amount)
            if candidate != fg and ratio(candidate, bg) >= target:
                return candidate
    return fg


def hex_of(rgb):
    return 'FF%06X' % rgb


def process(path):
    with io.open(path, encoding='utf-8') as handle:
        lines = handle.read().split('\n')

    entries = {}
    for index, line in enumerate(lines):
        match = COLOR_RE.match(line)
        if not match:
            continue
        name = match.group(2)
        for suffix, dimension in (('Light', 'light'), ('Dark', 'dark')):
            if name.endswith(suffix) and len(name) > len(suffix):
                entries.setdefault(dimension, {})[name[:-len(suffix)]] = index
                break
        else:
            entries.setdefault('light', {})[name] = index

    changes = []
    for dimension, slots in entries.items():
        values = {}
        for slot, index in slots.items():
            values[slot] = int(COLOR_RE.match(lines[index]).group(4), 16) & 0xFFFFFF
        for fg_slot, bg_slot, target in TARGETS:
            if fg_slot not in values or bg_slot not in values:
                continue
            before = values[fg_slot]
            after = fix(before, values[bg_slot], target, snap=fg_slot.startswith('on'))
            if after == before:
                continue
            index = slots[fg_slot]
            match = COLOR_RE.match(lines[index])
            lines[index] = match.group(1) + match.group(2) + match.group(3) + hex_of(after) + match.group(5)
            values[fg_slot] = after
            changes.append((os.path.basename(path), dimension, fg_slot,
                            before, after, ratio(before, values[bg_slot]),
                            ratio(after, values[bg_slot])))
    if changes:
        io.open(path, 'w', encoding='utf-8').write('\n'.join(lines))
    return changes


def main():
    if not os.path.isdir(PRESETS):
        raise SystemExit('preset folder missing: %s' % PRESETS)
    total = []
    for name in sorted(os.listdir(PRESETS)):
        if not name.endswith('.kt'):
            continue
        total.extend(process(os.path.join(PRESETS, name)))
    for preset, dimension, slot, before, after, old_ratio, new_ratio in total:
        print('%-22s %-5s %-18s %06X -> %06X  %.2f -> %.2f'
              % (preset, dimension, slot, before, after, old_ratio, new_ratio))
    print('%d colour(s) adjusted' % len(total))

    yml_path = os.path.join(ROOT, '.github/workflows/build-apk.yml')
    yml = io.open(yml_path, encoding='utf-8').read()
    if 'check_contrast.py' in yml:
        print('ci-report       already')
    else:
        anchor = '        run: python3 scripts/check_repo_hygiene.py || true\n'
        if yml.count(anchor) != 1:
            raise SystemExit('yml: hygiene step shape changed (%d)' % yml.count(anchor))
        yml = yml.replace(anchor, anchor + '      - name: Contrast report (light + dark palettes)\n'
                                      '        continue-on-error: true\n'
                                      '        run: python3 scripts/check_contrast.py || true\n')
        io.open(yml_path, 'w', encoding='utf-8').write(yml)
        print('ci-report       ok')

    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
