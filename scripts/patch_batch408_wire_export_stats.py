#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch408: re-apply the export-stats wiring.

batch407 shipped the model files (ExportStats.kt / ExportStatsStore.kt / test) but its
wiring script died on stale anchors, so BackupVM / ImportExportTab / AppModule were
never touched. This script does that wiring against the current tree and is idempotent.
"""
import os
import sys

NL = chr(10)
MARK = "rh-batch408"
VM = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/BackupVM.kt"
TAB = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/tabs/ImportExportTab.kt"
APP = "app/src/main/java/me/rerere/rikkahub/di/AppModule.kt"
STATS = "app/src/main/java/me/rerere/rikkahub/data/sync/ExportStats.kt"
STORE = "app/src/main/java/me/rerere/rikkahub/data/sync/ExportStatsStore.kt"


def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def wr(p, s):
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def die(m):
    print("::error title=batch408::FAIL " + str(m))
    sys.exit(0)


def need(text, needle, tag):
    if needle not in text:
        die(tag)
    return text


EXPORT_OLD = (
    "        val file = runWithProgress { report ->" + NL
    + "            webDavSync.prepareBackupFile(" + NL
    + "                settings.value.webDavConfig.copy(items = WebDavConfig.BackupItem.entries)," + NL
    + "                report," + NL
    + "                format = format," + NL
    + "            )" + NL
    + "        }"
)

EXPORT_NEW = '''        val startedAt = System.currentTimeMillis()
        var maxTotal = 0L
        val file = runWithProgress { report ->
            webDavSync.prepareBackupFile(
                settings.value.webDavConfig.copy(items = WebDavConfig.BackupItem.entries),
                onProgress = { p ->
                    if (p.total > maxTotal) maxTotal = p.total
                    val estimate = ExportPredictor.estimate(
                        history = exportStatsStore.stats.value,
                        format = format.name,
                        currentInputBytes = maxTotal,
                        fraction = p.fraction,
                        elapsedMs = System.currentTimeMillis() - startedAt,
                    )
                    exportEta.value = estimate.etaMs?.let {
                        "预计还需 " + ExportPredictor.formatDuration(it)
                    }
                    report(p)
                },
                format = format,
            )
        }
        val duration = System.currentTimeMillis() - startedAt
        exportEta.value = null
        runCatching {
            exportStatsStore.record(
                ExportStat(
                    timestamp = System.currentTimeMillis(),
                    format = format.name,
                    durationMs = duration,
                    inputBytes = maxTotal,
                    zipBytes = file.length(),
                    apkBytes = exportStatsStore.apkBytes(),
                )
            )
        }'''

HISTORY_FN = '''

@Composable
private fun ExportHistoryCard(history: List<ExportStat>) {
    val recent = remember(history) { history.takeLast(3).reversed() }
    CardGroup {
        item(
            headlineContent = { Text("导出记录") },
            supportingContent = {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    recent.forEach { stat ->
                        val time = remember(stat.timestamp) {
                            java.text.SimpleDateFormat(
                                "MM-dd HH:mm",
                                java.util.Locale.getDefault(),
                            ).format(java.util.Date(stat.timestamp))
                        }
                        Text(
                            time +
                                " · " + stat.format +
                                " · 耗时 " + ExportPredictor.formatDuration(stat.durationMs) +
                                " · 包 " + formatBytes(stat.zipBytes) +
                                " · 压缩率 " + ExportPredictor.ratioText(stat.compressionRatio) +
                                " · 占APK " + ExportPredictor.ratioText(stat.zipToApkRatio)
                        )
                    }
                }
            },
        )
    }
}
'''


def wire_vm():
    vm = rd(VM)
    if MARK in vm:
        print("[batch408] BackupVM already wired")
        return
    vm = need(vm, "import me.rerere.rikkahub.data.sync.BackupRestoreMode", "vm import")
    vm = vm.replace(
        "import me.rerere.rikkahub.data.sync.BackupRestoreMode",
        "import me.rerere.rikkahub.data.sync.BackupRestoreMode" + NL
        + "import me.rerere.rikkahub.data.sync.ExportPredictor" + NL
        + "import me.rerere.rikkahub.data.sync.ExportStat" + NL
        + "import me.rerere.rikkahub.data.sync.ExportStatsStore",
        1,
    )
    vm = need(vm, "import kotlinx.coroutines.flow.MutableStateFlow", "vm flow import")
    vm = vm.replace(
        "import kotlinx.coroutines.flow.MutableStateFlow",
        "import kotlinx.coroutines.flow.MutableStateFlow" + NL
        + "import kotlinx.coroutines.flow.StateFlow",
        1,
    )
    ctor_old = "    private val appScope: AppScope,  // rhBgBackup" + NL + ") : ViewModel() {"
    ctor_new = (
        "    private val appScope: AppScope,  // rhBgBackup" + NL
        + "    private val exportStatsStore: ExportStatsStore," + NL
        + ") : ViewModel() {"
    )
    vm = need(vm, ctor_old, "vm ctor")
    vm = vm.replace(ctor_old, ctor_new, 1)

    field_old = "    val progress = MutableStateFlow<BackupProgress?>(null)"
    field_new = (
        field_old + NL
        + "    // countdown text shown while an export runs, null when idle" + NL
        + "    val exportEta = MutableStateFlow<String?>(null)" + NL
        + "    val exportHistory: StateFlow<List<ExportStat>> = exportStatsStore.stats"
    )
    vm = need(vm, field_old, "vm progress field")
    vm = vm.replace(field_old, field_new, 1)

    vm = need(vm, EXPORT_OLD, "vm exportToFile body")
    vm = vm.replace(EXPORT_OLD, EXPORT_NEW, 1)

    tag_line = "private const val TAG = " + chr(34) + "BackupVM" + chr(34)
    vm = need(vm, tag_line, "vm tag line")
    vm = vm.replace(tag_line, "// " + MARK + " export stats wiring" + NL + tag_line, 1)
    wr(VM, vm)
    print("[batch408] BackupVM wired")


def wire_tab():
    tab = rd(TAB)
    if "ExportHistoryCard" in tab:
        print("[batch408] ImportExportTab already wired")
        return
    imp = "import me.rerere.rikkahub.ui.pages.backup.BackupVM"
    tab = need(tab, imp, "tab import")
    tab = tab.replace(
        imp,
        "import me.rerere.rikkahub.data.sync.ExportPredictor" + NL
        + "import me.rerere.rikkahub.data.sync.ExportStat" + NL
        + imp,
        1,
    )
    state_old = "    val progress by vm.progress.collectAsStateWithLifecycle()"
    state_new = (
        state_old + NL
        + "    val exportEta by vm.exportEta.collectAsStateWithLifecycle()" + NL
        + "    val exportHistory by vm.exportHistory.collectAsStateWithLifecycle()"
    )
    tab = need(tab, state_old, "tab state")
    tab = tab.replace(state_old, state_new, 1)

    card_old = (
        "        progress?.let { value ->" + NL
        + "            item { BackupProgressCard(value) }" + NL
        + "        }"
    )
    card_new = (
        "        progress?.let { value ->" + NL
        + "            item { BackupProgressCard(value, eta = exportEta) }" + NL
        + "        }" + NL
        + "        if (exportHistory.isNotEmpty()) {" + NL
        + "            item { ExportHistoryCard(exportHistory) }" + NL
        + "        }"
    )
    tab = need(tab, card_old, "tab progress card")
    tab = tab.replace(card_old, card_new, 1)

    sig_old = "private fun BackupProgressCard(progress: BackupProgress) {"
    sig_new = "private fun BackupProgressCard(progress: BackupProgress, eta: String? = null) {"
    tab = need(tab, sig_old, "tab card signature")
    tab = tab.replace(sig_old, sig_new, 1)

    pct_old = '                    Text("${progress.percent ?: 0}% · ${progress.detail}")'
    pct_new = (
        pct_old + NL
        + "                    if (!eta.isNullOrBlank()) {" + NL
        + "                        Text(eta)" + NL
        + "                    }"
    )
    tab = need(tab, pct_old, "tab percent line")
    tab = tab.replace(pct_old, pct_new, 1)

    tab = tab.rstrip() + NL + HISTORY_FN
    wr(TAB, tab)
    print("[batch408] ImportExportTab wired")


def wire_koin():
    app = rd(APP)
    if "ExportStatsStore" in app:
        print("[batch408] AppModule already registered")
        return
    imp = "import kotlinx.serialization.json.Json"
    app = need(app, imp, "appmodule import")
    app = app.replace(
        imp,
        imp + NL + "import org.koin.android.ext.koin.androidContext",
        1,
    )
    single_old = "    single<Json> { JsonInstant }"
    single_new = (
        single_old + NL
        + "    // " + MARK + ": export history + ETA learning" + NL
        + "    single { me.rerere.rikkahub.data.sync.ExportStatsStore(androidContext()) }"
    )
    app = need(app, single_old, "appmodule single")
    app = app.replace(single_old, single_new, 1)
    wr(APP, app)
    print("[batch408] AppModule registered")


def main():
    for p in (VM, TAB, APP, STATS, STORE):
        if not os.path.isfile(p):
            die("missing file " + p)
    wire_vm()
    wire_tab()
    wire_koin()

    problems = 0
    checks = [
        (VM, "exportStatsStore: ExportStatsStore"),
        (VM, "ExportPredictor.estimate("),
        (VM, "recordBackupTime()"),
        (TAB, "ExportHistoryCard"),
        (TAB, "eta = exportEta"),
        (APP, "ExportStatsStore(androidContext())"),
    ]
    for path, needle in checks:
        if needle not in rd(path):
            print("[batch408] CHECK FAIL " + path + " missing " + needle)
            problems += 1
    if problems:
        die("verify failed, problems=" + str(problems))
    print("[batch408] CHECK OK all")
    print("[batch408] DONE")


if __name__ == "__main__":
    main()
