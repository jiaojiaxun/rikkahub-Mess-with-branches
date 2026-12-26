# scripts/

Everything this fork changes lives here. The repository tree itself is upstream
plus this directory: CI checks out the base tree, then replays these scripts in a
fixed order, then compiles. Nothing is edited by hand into `app/src` for real
features — if a change is not produced by a script, the next build has it missing
and the dex marker audit goes red.

## Order of the chain

`.github/workflows/build-apk.yml` runs exactly this, in this order:

```
python3 scripts/patch_chat_ui_tools.py
python3 scripts/patch_local_tool_page.py
python3 scripts/patch_skin_store_init.py
python3 scripts/patch_chat_page_html.py
for f in $(ls scripts/patch_batch*.py | sort -V); do python3 "$f"; done
```

The four entry scripts come first because later batches assume their output
exists. Everything else is ordered by `sort -V` on the file name, which is why
batch numbers matter: `patch_batch48.py` runs before `patch_batch465_*.py`, and a
number reused by two scripts falls back to comparing the rest of the name.

## Adding a batch

1. `scripts/patch_batch<NNN>_<short_name>.py`, `NNN` above the highest in use.
2. On start: if the marker string is already in the tree, print `already` and
   exit 0. Never patch twice.
3. Assert every anchor with `text.count(old) == 1` before replacing; abort
   otherwise. A skipped anchor is a silent feature loss.
4. End with one `RESULT:OK <marker>` / `RESULT:FAIL` line.
5. Add a marker literal to `MARKERS` in `scripts/verify_apk_markers.py` so the
   APK, not the log, decides whether the feature shipped. The workflow runs it as
   `Audit APK markers (report-only)` - report-only until the list has been green
   for a while, then `--strict`.
6. Append a row to `docs/ROLLBACK.md` saying how to undo it.

No network access, no absolute paths, no `git` calls inside a batch script. The
build runs them on a fresh checkout where none of that is available.

## What this costs

Measured on the current chain (467 scripts, 3.7 MiB):

| item | time | note |
| --- | --- | --- |
| whole chain | ~187 s | one process per script, ~0.29 s each |
| `patch_batch133.py` | ~53 s | downloads the workspace/prOOT payload from jsDelivr unless `~/.batch133-upstream` exists |
| `patch_batch131.py` | ~17 s | large image/asset rewrites |
| `patch_batch227.py` | ~8 s | |
| `verify_apk_markers.py` | ~2 s | unzips the APK, greps `classes*.dex` |

CI now caches `.batch133-upstream`, so warm builds skip the 53 s download.

## Verifying locally

Never run the chain on an already-patched tree; every script will report a
missing anchor and the failure is meaningless. Clone, copy the script in, then:

```bash
git clone -b fix/batch1 <repo> a && cd a
sed -i 's/exit(1)/exit(0)/g' scripts/patch_*.py   # CI runs them warn-only
for f in scripts/patch_chat_ui_tools.py scripts/patch_local_tool_page.py \
         scripts/patch_skin_store_init.py scripts/patch_chat_page_html.py \
         $(ls scripts/patch_batch*.py | sort -V); do
  python3 "$f" >/dev/null || echo "FAIL $f"
done
```

Zero `FAIL` lines is the only acceptable result. A script chain that is textually
balanced still may not compile — see `docs/BUILD-NOTES.md`.

## Still true, and still ugly

467 scripts is a patch series wearing an imperative disguise. `patch_batch284`
looked like a no-op and was the only source of a feature; 36 batch numbers are
shared by two or more scripts. Rule 5 in `docs/MAINTENANCE.md` is what this
directory should become.
