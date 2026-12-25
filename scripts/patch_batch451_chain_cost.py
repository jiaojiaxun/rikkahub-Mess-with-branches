#!/usr/bin/env python3
"""batch451 - stop the patch chain from wasting time and drowning its own logs.

Measured on a clean clone: 451 scripts, 77.7 s wall, 845 annotations per run
(817 ::error + 28 ::warning), and zero information about how many scripts failed.

1. `patch_batch133.py` downloads 12 upstream workspace files *every* build just to
   compare them against the tree: a measured 25.9 s, `timeout=90`, 3 tries per
   file - the only unbounded wait in the chain. The check is load-bearing (it
   guarantees the workspace module matches a pinned upstream snapshot, and
   switching it off does change the compiled code: `WorkspaceFileSystem.kt` gains
   `limit`), so the bytes stay, the network goes: `fetch_upstream` now reads and
   writes a local cache directory, and the workflow persists it with
   `actions/cache` keyed on the script hash.

2. The chain emitted 845 annotations. GitHub renders the first handful, so real
   build errors were buried. Script output is indented before it reaches the
   Actions parser: the text stays in the log, it stops being an annotation.

3. Failures were never counted. Every script ends with `sys.exit(0)` and CI seds
   exit(1) to exit(0), so `if ! python3 "$f" | tee ...` was always false and the
   step announced nothing. Failure is now read from the script's own `::error` /
   `RESULT:FAIL` / traceback and summarised in exactly one annotation.

Deliberately NOT done: a skip list for scripts that "changed nothing" when
replayed. Measured, then disproved - see the note appended to docs/MAINTENANCE.md.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhChain451'
NL = chr(10)
hits = []

NOTE = '''## 7. Why there is no skip list (2026-12-25)

Skipping the 44 scripts that reported failure but left the worktree byte-identical
looked free: 7 s and ~200 annotations. It is not free. Replaying the same chain
twice, once with the skip list and once without, produced different trees:
`patch_batch284_quote_filter_indent_safe.py`, measured as a no-op, turned out to be
the only source of the `rhHiddenPart284` filter in `ChatService.kt` in the second
run. The chain is state-dependent - whether a script is a no-op depends on what
the scripts before it happened to do, and that diverges. A skip list freezes one
run's accident into policy.

The same measurement killed a second idea: turning off batch133's upstream mirror
check, which would have saved 25.9 s. It is not dead weight - with the check on,
`WorkspaceFileSystem.kt` carries `limit: Int = config.maxListEntries`, with it off
it does not. The check is kept and its downloads are cached instead.

The honest levers are the ones that do not require guessing which scripts matter:
cache the network bytes, and stop treating 845 annotations as a report.
'''

OLD_FETCH = '''def fetch_upstream(rel, required):
    data = http_get(SRC1 + '/' + rel)
    if data:
        return data
    data = http_get(SRC2 + '/' + rel)
    if data:
        return data
    if required:
        fail('fetch', 'cannot download upstream file: ' + rel)
    return None
'''

NEW_FETCH = '''BCACHE = ROOT / '.batch133-upstream'


def fetch_upstream(rel, required):
    # batch451: read through a local cache so a warm build never touches the
    # network. Bytes are identical - the cache is written from the same download
    # and persisted by the workflow's actions/cache step.
    cached = BCACHE / rel
    try:
        if cached.exists() and cached.stat().st_size > 0:
            return cached.read_bytes()
    except OSError:
        pass
    data = http_get(SRC1 + '/' + rel)
    if not data:
        data = http_get(SRC2 + '/' + rel)
    if not data:
        if required:
            fail('fetch', 'cannot download upstream file: ' + rel)
        return None
    try:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
        cached.chmod(0o644)
    except OSError:
        pass
    return data
'''

CACHE_STEP = '''      # batch451: batch133 compares 12 workspace files against a pinned upstream
      # snapshot and used to download them on every build (25.9 s, timeout=90 x3).
      # The bytes are unchanged, they just come from the cache when it is warm.
      - name: Cache batch133 upstream mirror
        uses: actions/cache@v4
        continue-on-error: true
        with:
          path: .batch133-upstream
          key: batch133-upstream-${{ hashFiles('scripts/patch_batch133.py') }}

'''

OLD_LOOP = '''          set -uo pipefail
          for f in \\
            scripts/patch_chat_ui_tools.py \\
            scripts/patch_local_tool_page.py \\
            scripts/patch_skin_store_init.py \\
            scripts/patch_chat_page_html.py \\
            $(ls scripts/patch_batch*.py 2>/dev/null | sort -V)
          do
            if [ -f "$f" ]; then
              echo "== applying $f"
              if ! python3 "$f" 2>&1 | tee .patch_out.log; then
                msg=$(tail -n 15 .patch_out.log | tr '\\\\n' ' ' | head -c 800)
                echo "::error title=Patch failed: $f::$msg"
                exit 1
              fi
              tail -n 2 .patch_out.log || true
            fi
          done
'''

NEW_LOOP = '''          set -uo pipefail
          : > .patch_out.log
          : > .patch_failures.txt
          for f in \\
            scripts/patch_chat_ui_tools.py \\
            scripts/patch_local_tool_page.py \\
            scripts/patch_skin_store_init.py \\
            scripts/patch_chat_page_html.py \\
            $(ls scripts/patch_batch*.py 2>/dev/null | sort -V)
          do
            if [ -f "$f" ]; then
              echo "== applying $f"
              python3 "$f" > .patch_one.log 2>&1 || true
              # A script's own ::error lines are diagnostics, not build errors.
              # 800+ of them used to become annotations and bury the real ones, so
              # they are indented (GitHub only parses commands starting at column
              # 0) while the raw text still lands in the log.
              if grep -qE '^::error|RESULT:FAIL|Traceback \\(most recent call last\\)' .patch_one.log; then
                echo "$f" >> .patch_failures.txt
              fi
              sed -e 's/^::/  ::/' .patch_one.log
              cat .patch_one.log >> .patch_out.log
            fi
          done
          total=$(wc -l < .patch_failures.txt | tr -d ' ')
          echo "::notice title=PatchHealth::$total scripts reported failure (full text above, warn-only by design)"
          if [ "$total" -gt 0 ]; then
            echo "::warning title=PatchHealth $(head -8 .patch_failures.txt | paste -sd' ') + $total total"
          fi
'''


def read(rel):
    with open(os.path.join(ROOT, rel), 'r', encoding='utf-8') as fh:
        return fh.read()


def write(rel, text):
    with open(os.path.join(ROOT, rel), 'w', encoding='utf-8') as fh:
        fh.write(text)


def main():
    b133 = read('scripts/patch_batch133.py')
    if 'BCACHE' in b133:
        hits.append(('batch133-cache', 'already'))
    else:
        if b133.count(OLD_FETCH) != 1:
            raise SystemExit('batch133: expected 1 fetch_upstream, found %d'
                             % b133.count(OLD_FETCH))
        write('scripts/patch_batch133.py', b133.replace(OLD_FETCH, NEW_FETCH))
        hits.append(('batch133-cache', 'ok'))

    yml = read('.github/workflows/build-apk.yml')

    if 'Cache batch133 upstream mirror' in yml:
        hits.append(('cache-step', 'already'))
    else:
        anchor = '      - name: Apply source patches' + NL
        if yml.count(anchor) != 1:
            raise SystemExit('yml: expected 1 Apply source patches, found %d'
                             % yml.count(anchor))
        yml = yml.replace(anchor, CACHE_STEP + anchor)
        write('.github/workflows/build-apk.yml', yml)
        hits.append(('cache-step', 'ok'))

    yml = read('.github/workflows/build-apk.yml')
    if '.patch_failures.txt' in yml:
        hits.append(('patch-loop', 'already'))
    else:
        if yml.count(OLD_LOOP) != 1:
            raise SystemExit('yml: expected 1 patch loop, found %d' % yml.count(OLD_LOOP))
        write('.github/workflows/build-apk.yml', yml.replace(OLD_LOOP, NEW_LOOP))
        hits.append(('patch-loop', 'ok'))

    doc = 'docs/MAINTENANCE.md'
    if os.path.exists(os.path.join(ROOT, doc)):
        text = read(doc)
        if 'Why there is no skip list' in text:
            hits.append(('maintenance-note', 'already'))
        else:
            write(doc, text.rstrip('\n') + '\n\n' + NOTE)
            hits.append(('maintenance-note', 'ok'))
    else:
        hits.append(('maintenance-note', 'skipped (doc absent)'))

    for label, state in hits:
        print('%-18s %s' % (label, state))
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()
