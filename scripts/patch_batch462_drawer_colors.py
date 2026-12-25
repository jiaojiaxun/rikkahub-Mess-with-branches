#!/usr/bin/env python3
"""batch462 - the drawer's empty state was a card the colour of its own background.

The complaint was "没有对话记录 这个位置的颜色有问题". It is not a subtle contrast
miss - the card and the drawer are literally the same colour:

    ChatDrawer.kt:229       color = MaterialTheme.colorScheme.surfaceContainerLow
    ConversationList.kt:132 color = MaterialTheme.colorScheme.surfaceContainerLow

In light mode the only thing separating that card from the panel is its shadow, and
on the glass/wallpaper background the drawer uses, the shadow is what disappears
first: a white slab with a string floating in it. Measured, the text itself was
fine (onSurface on that container is 12.6-17.0 across the presets) - so "darken the
text" would have been the wrong fix.

The empty state becomes plain centred text on the drawer colour. No card, no
border, nothing left to get wrong: `onSurfaceVariant` on `surfaceContainerLow`
measures 4.91-10.12 across the presets, so the 4.5 floor holds everywhere without a
new colour being invented.

Auditing the rest of that list turned up one real failure: `ClaudeTheme` light
`primary` on the drawer's `surfaceContainerLow` is 4.43, under the 4.5 body-text
floor, and that pair is exactly the date header and the pinned header (labelLarge
bold, 14pt - not "large text", so 4.5 applies). batch455 tuned `primary` against
`surface` and never against the container the drawer actually paints on.

The primary fix is ratio-driven rather than literal: it reads the current value,
darkens it until the pair clears 4.55, and writes it only if it has to. That way it
works both on the pre-batch455 tree and on the post-batch455 one, and re-running it
is a no-op. On the post-455 tree the result is #B2583A -> #AE5639 (2% darker, same
hue): 4.43 -> 4.60 on the drawer, 4.58 -> 4.76 on surface, white on it 4.83 -> 5.01.

`scripts/check_contrast.py` gains the three drawer pairs, so a later palette tweak
cannot quietly re-break the sidebar. The verdict below is scoped to those three
pairs on purpose: this script must stay runnable on a tree where earlier contrast
batches have not been applied yet, and failing it for somebody else's pair would be
a false alarm.
"""

import io
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhDrawerColors462'
NL = chr(10)

LIST = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ConversationList.kt')
CLAUDE = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/theme/presets/ClaudeTheme.kt')
CHECK = os.path.join(ROOT, 'scripts/check_contrast.py')

OLD_EMPTY = """            item {
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp),
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surfaceContainerLow
                ) {
                    Text(
                        text = stringResource(id = R.string.chat_page_no_conversations),
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.padding(16.dp)
                    )
                }
            }
"""

NEW_EMPTY = """            item {
                // rhEmptyDrawer462: 这里原本是一张 Surface，颜色和抽屉底完全一样
                // (都是 surfaceContainerLow)，浅色下卡片边界只剩一层阴影，看着就是一块白板。
                // 改成抽屉底色上的居中说明文字：不用边框也不会糊，onSurfaceVariant 对
                // surfaceContainerLow 在十个预设里 4.91-10.12，全部过 4.5。
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 48.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = stringResource(id = R.string.chat_page_no_conversations),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
"""

DRAWER_PAIRS = (
    "    # batch462: the drawer paints on surfaceContainerLow, not surface - these are\n"
    "    # the three pairs that actually show up in that panel.\n"
    "    ('onSurfaceVariant', 'surfaceContainerLow', 4.5, 'drawer empty state, hints'),\n"
    "    ('primary', 'surfaceContainerLow', 4.5, 'drawer date header, pinned header'),\n"
    "    ('onSurface', 'surfaceContainerLow', 4.5, 'drawer conversation title'),\n"
)
PAIR_ANCHOR = "    ('outlineVariant', 'surface', 1.5, 'hairline divider'),\n"

PRIMARY_RE = re.compile(r'^private val primaryLight = Color\(0xFF([0-9A-Fa-f]{6})\)', re.M)
CONTAINER_LOW = 0xF7F5EF      # ClaudeTheme light surfaceContainerLow
WHITE = 0xFFFFFF


def _lin(value):
    c = value / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    return (0.2126 * _lin((rgb >> 16) & 0xFF)
            + 0.7152 * _lin((rgb >> 8) & 0xFF)
            + 0.0722 * _lin(rgb & 0xFF))


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def fix_claude_primary():
    text = io.open(CLAUDE, encoding='utf-8').read()
    match = PRIMARY_RE.search(text)
    if not match:
        raise SystemExit('ClaudeTheme: primaryLight literal not found')
    rgb = int(match.group(1), 16)
    if contrast(rgb, CONTAINER_LOW) >= 4.55:
        print('%-18s already (%.2f)' % ('claude primary', contrast(rgb, CONTAINER_LOW)))
        return 0
    channels = [(rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF]
    for step in range(1, 61):
        cand = [max(0, round(c * (1 - step * 0.01))) for c in channels]
        cand_rgb = (cand[0] << 16) | (cand[1] << 8) | cand[2]
        if (contrast(cand_rgb, CONTAINER_LOW) >= 4.55
                and contrast(cand_rgb, 0xFAF9F5) >= 4.55      # surface
                and contrast(WHITE, cand_rgb) >= 4.55):       # onPrimary
            break
    else:
        raise SystemExit('ClaudeTheme: no darker primary satisfies all three pairs')
    old_line = match.group(0)
    new_line = ('private val primaryLight = Color(0xFF%06X)'
                ' // rhDrawerColors462: %.2f -> %.2f on surfaceContainerLow'
                % (cand_rgb, contrast(rgb, CONTAINER_LOW), contrast(cand_rgb, CONTAINER_LOW)))
    io.open(CLAUDE, 'w', encoding='utf-8').write(text.replace(old_line, new_line, 1))
    print('%-18s %06X -> %06X (%.2f)' % ('claude primary', rgb, cand_rgb,
                                         contrast(cand_rgb, CONTAINER_LOW)))
    return 1


ROLLBACK = '''
## Batch 462 - drawer colours

| What | Where | How to undo |
|---|---|---|
| empty state is centred `onSurfaceVariant` text instead of a card painted in the drawer's own colour | `ConversationList.kt` `rhEmptyDrawer462` | delete that `item { Box { ... } }` block, restore the old `Surface` |
| `ClaudeTheme` light `primary` 4.43 -> 4.60 on `surfaceContainerLow` | `presets/ClaudeTheme.kt` | `git revert` the batch commit, or set `primaryLight` back to the value the previous batch produced |
| three drawer pairs added to `scripts/check_contrast.py` | same | remove the three `surfaceContainerLow` rows |

Nothing here touches stored data or app state - it is all draw-time colour.
'''


def main():
    changed = 0

    # 1. 空状态：卡片 -> 居中文字
    text = io.open(LIST, encoding='utf-8').read()
    if 'rhEmptyDrawer462' in text:
        print('%-18s already' % 'empty state')
    else:
        if text.count(OLD_EMPTY) != 1:
            raise SystemExit('ConversationList: empty-state anchor matched %d times'
                             % text.count(OLD_EMPTY))
        io.open(LIST, 'w', encoding='utf-8').write(text.replace(OLD_EMPTY, NEW_EMPTY, 1))
        print('%-18s ok' % 'empty state')
        changed += 1

    # 2. Claude 浅色主色：按比例校验后微调
    changed += fix_claude_primary()

    # 3. 审计脚本补上抽屉三对
    check = io.open(CHECK, encoding='utf-8').read()
    if 'drawer date header' in check:
        print('%-18s already' % 'contrast pairs')
    else:
        if check.count(PAIR_ANCHOR) != 1:
            raise SystemExit('check_contrast.py: pair anchor matched %d times'
                             % check.count(PAIR_ANCHOR))
        io.open(CHECK, 'w', encoding='utf-8').write(
            check.replace(PAIR_ANCHOR, PAIR_ANCHOR + DRAWER_PAIRS, 1))
        print('%-18s ok' % 'contrast pairs')
        changed += 1

    # 4. 结构后置条件
    text = io.open(LIST, encoding='utf-8').read()
    if text.count('rhEmptyDrawer462') != 1:
        raise SystemExit('rhEmptyDrawer462 appears %d times' % text.count('rhEmptyDrawer462'))
    if 'color = MaterialTheme.colorScheme.surfaceContainerLow' in text.split('rhEmptyDrawer462')[1][:600]:
        raise SystemExit('empty state still paints on the drawer colour')
    print('%-18s ok' % 'marker once')

    # 5. 验收：只对本次负责的三对下结论
    out = subprocess.run(['python3', os.path.join(ROOT, 'scripts', 'check_contrast.py')],
                         cwd=ROOT, capture_output=True, text=True)
    tail = (out.stdout or '') + (out.stderr or '')
    overall = re.search(r'(\d+) below threshold', tail)
    if not overall:
        raise SystemExit('check_contrast.py produced no verdict: %s' % tail[-300:])
    drawer_failures = [line.strip() for line in tail.splitlines()
                       if line.startswith('  ') and 'surfaceContainerLow' in line]
    print('%-18s %s below threshold overall, %d of them drawer pairs'
          % ('contrast', overall.group(1), len(drawer_failures)))
    if drawer_failures:
        raise SystemExit('drawer pairs still failing:%s%s'
                         % (NL, NL.join(drawer_failures)))

    # 6. 回滚文档（追加式，没有锚点可失配）
    rb_path = os.path.join(ROOT, 'docs', 'ROLLBACK.md')
    rb = io.open(rb_path, encoding='utf-8').read() if os.path.exists(rb_path) else ''
    if '## Batch 462' in rb:
        print('%-18s already' % 'rollback doc')
    else:
        io.open(rb_path, 'w', encoding='utf-8').write(rb.rstrip() + NL + ROLLBACK)
        print('%-18s ok' % 'rollback doc')
        changed += 1

    print('changed:%d' % changed)
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
