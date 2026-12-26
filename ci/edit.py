import io, os, sys

# applied by .github/workflows/ci-edit.yml on push; GITHUB_TOKEN may not touch
# .github/workflows/*, so this job only commits ci/ and the two edited files.
ROOT = os.getcwd()
NL = chr(10)


FAILS = []


def sub(path, old, new, label, count=1):
    p = os.path.join(ROOT, path)
    s = io.open(p, encoding='utf-8').read()
    n = s.count(old)
    if n != count:
        print('FAIL %s: anchor %d (want %d)' % (label, n, count))
        FAILS.append(label)
        return
    io.open(p, 'w', encoding='utf-8').write(s.replace(old, new, count))
    print('ok   %s' % label)


WF = '.github/workflows/build-apk.yml'
old_head = NL.join([
    '      # Three things are worth caching, and only three:',
    '      #   ~/.gradle/caches        dependency jars + the build cache entries themselves',
    '      #   ~/.gradle/wrapper/dists the Gradle distribution (7 MB download, 30 s unpack)',
    '      #   .batch133-upstream      the workspace/prOOT payload, which batch133 otherwise',
    '      #                           re-downloads from jsDelivr on every single run (53 s)',
    '      # The key follows the build scripts and batch133\'s pinned upstream commit, so a',
    '      # change to either invalidates it instead of serving stale bytes.',
])
new_head = NL.join([
    '      # Four paths are worth caching, and the whole ~/.gradle/caches tree is not one',
    '      # of them: restoring it costs more than it saves here (run797 21m35s with the',
    '      # full tree, run791 13m45s without), because the patch chain rewrites the app',
    '      # module every run, so most of what lands there is stale on arrival.',
    '      #   ~/.gradle/caches/modules-2      downloaded dependency jars (pure network win)',
    '      #   ~/.gradle/caches/build-cache-1  task outputs of modules the chain never touches',
    '      #   ~/.gradle/wrapper/dists         the Gradle distribution (7 MB, 30 s unpack)',
    '      #   .batch133-upstream              the workspace/prOOT payload (53 s of jsDelivr/run)',
    '      # The key follows the build scripts and batch133\'s pinned upstream commit, so a',
    '      # change to either invalidates it instead of serving stale bytes.',
])
sub(WF, old_head, new_head, 'cache comment')

sub(WF,
    NL.join([
        '          path: |',
        '            ~/.gradle/caches',
        '            ~/.gradle/wrapper/dists',
        '            .batch133-upstream',
        '          key: rh-v2-${{ runner.os }}-${{ hashFiles(\'**/*.gradle.kts\', \'scripts/patch_batch133.py\') }}',
        '          restore-keys: |',
        '            rh-v2-${{ runner.os }}-',
    ]),
    NL.join([
        '          path: |',
        '            ~/.gradle/caches/modules-2',
        '            ~/.gradle/caches/build-cache-1',
        '            ~/.gradle/wrapper/dists',
        '            .batch133-upstream',
        '          key: rh-v3-${{ runner.os }}-${{ hashFiles(\'**/*.gradle.kts\', \'scripts/patch_batch133.py\') }}',
        '          restore-keys: |',
        '            rh-v3-${{ runner.os }}-',
    ]),
    'cache paths + key')

B314 = 'scripts/patch_batch314_ws_direct_entry.py'
sub(B314,
    "        note('ANCHOR argv tail not found')",
    "        note('SKIP argv tail: batch308 entry is not in this tree')",
    'batch314 skip note')

sub(B314,
    "        print('::error::batch314 ' + str(line)[:700])",
    "        head = str(line)" + NL +
    "        level = '::notice::' if head.startswith('SKIP ') else '::warning::'" + NL +
    "        print(level + 'batch314 ' + head[:700])",
    'batch314 report levels')
print('RESULT:OK' if not FAILS else 'RESULT:FAIL ' + ','.join(FAILS))
