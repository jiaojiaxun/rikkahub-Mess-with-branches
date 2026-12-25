#!/usr/bin/env python3
"""Contrast audit for the theme presets - report only, never fails a build.

Every preset under `app/src/main/java/me/rerere/rikkahub/ui/theme/presets/`
declares light and dark colours as `Color(0xFFRRGGBB)` literals. Those literals
are the real colours that end up on screen; a `primary` that is too light to read
on `surface` is the classic "why can't I see this link" bug, and it comes back
whenever somebody tweaks a preset by eye.

This walks the pairs that actually sit on top of each other (text on its own
container, links on surfaces, hints on the background) and computes WCAG 2.1
relative-luminance contrast. Thresholds:

* 4.5 - body text
* 3.0 - large text (18 pt, or 14 pt bold) and meaningful UI edges

It is a report, not a gate: run it, read it, decide. Exits 0 always, so it is safe
to call from CI next to the hygiene check.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESETS = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/theme/presets')

COLOR_RE = re.compile(r'^\s*(?:private\s+)?val\s+(\w+?)\s*=\s*Color\(0x([0-9A-Fa-f]{8})\)')

# (foreground, background, minimum ratio, what it is)
PAIRS = [
    ('onPrimary', 'primary', 4.5, 'button label'),
    ('onPrimaryContainer', 'primaryContainer', 4.5, 'tonal chip label'),
    ('onSecondary', 'secondary', 4.5, 'secondary button label'),
    ('onSecondaryContainer', 'secondaryContainer', 4.5, 'secondary chip label'),
    ('onTertiary', 'tertiary', 4.5, 'tertiary button label'),
    ('onTertiaryContainer', 'tertiaryContainer', 4.5, 'tertiary chip label'),
    ('onError', 'error', 4.5, 'error button label'),
    ('onErrorContainer', 'errorContainer', 4.5, 'error text on container'),
    ('onBackground', 'background', 4.5, 'chat body text'),
    ('onSurface', 'surface', 4.5, 'card body text'),
    ('onSurface', 'surfaceContainer', 4.5, 'body text on raised card'),
    ('onSurfaceVariant', 'surface', 4.5, 'timestamps, hints'),
    ('onSurfaceVariant', 'surfaceContainer', 4.5, 'hints on raised card'),
    ('onSurfaceVariant', 'surfaceVariant', 4.5, 'chips'),
    ('primary', 'surface', 4.5, 'links / accent text'),
    ('primary', 'background', 4.5, 'links / accent text'),
    ('error', 'surface', 4.5, 'error text'),
    ('outline', 'surface', 3.0, 'visible border (light theme complaint)'),
    ('outline', 'background', 3.0, 'visible border'),
    ('outlineVariant', 'surface', 1.5, 'hairline divider'),
]


def luminance(hex_rgb):
    channels = []
    for shift in (16, 8, 0):
        value = ((hex_rgb >> shift) & 0xFF) / 255.0
        channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def read_presets():
    out = {}
    if not os.path.isdir(PRESETS):
        return out
    for name in sorted(os.listdir(PRESETS)):
        if not name.endswith('.kt'):
            continue
        values = {}
        with open(os.path.join(PRESETS, name), encoding='utf-8') as handle:
            for line in handle:
                match = COLOR_RE.match(line)
                if not match:
                    continue
                key = match.group(1)
                # presets name their slots `primaryLight` / `primaryDark`
                for suffix, dimension in (('Light', 'light'), ('Dark', 'dark')):
                    if key.endswith(suffix) and len(key) > len(suffix):
                        values.setdefault(dimension, {})[key[:-len(suffix)]] = int(match.group(2), 16) & 0xFFFFFF
                        break
                else:
                    values.setdefault('light', {})[key] = int(match.group(2), 16) & 0xFFFFFF
        if values:
            out[name[:-3]] = values
    return out


def main():
    presets = read_presets()
    if not presets:
        print('contrast: no presets found at %s' % PRESETS)
        return 0

    failures = 0
    checked = 0
    for preset, dimensions in presets.items():
        for dimension, values in sorted(dimensions.items()):
            rows = []
            for fg, bg, minimum, label in PAIRS:
                if fg not in values or bg not in values:
                    continue
                checked += 1
                ratio = contrast(values[fg], values[bg])
                if ratio + 1e-9 < minimum:
                    failures += 1
                    rows.append((ratio, minimum, label, fg, bg))
            if rows:
                print('%s (%s)' % (preset, dimension))
                for ratio, minimum, label, fg, bg in sorted(rows):
                    print('  %.2f < %.1f  %-32s %s on %s'
                          % (ratio, minimum, label, fg, bg))
    print('contrast: %d preset(s), %d pair(s) checked, %d below threshold'
          % (len(presets), checked, failures))
    return 0


if __name__ == '__main__':
    sys.exit(main())
