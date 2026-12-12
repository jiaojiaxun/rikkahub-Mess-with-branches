#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch407: wire export stats + ETA prediction into the backup flow.

The three new Kotlin sources are committed directly by this batch.
This script only edits existing files and verifies the new ones are present.
"""
import os
import sys

MARK = "rh-batch407"
DIAG_NAME = "ci_diag_batch407_export_stats.txt"
NL = chr(10)
Q = chr(34)

ROOT = os.getcwd()

P_STATS = "app/src/main/java/me/rerere/rikkahub/data/sync/ExportStats.kt"
P_STORE = "app/src/main/java/me/rerere/rikkahub/data/sync/ExportStatsStore.kt"
P_TEST = "app/src/test/java/me/rerere/rikkahub/data/sync/ExportPredictorTest.kt"
P_VM = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/BackupVM.kt"
P_TAB = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/tabs/ImportExportTab.kt"
P_APP = "app/src/main/java/me/rerere/rikkahub/di/AppModule.kt"

DIAG = []


def log(msg):
    line = "[batch407] " + str(msg)
    print(line)
    DIAG.append(line)


def write_diag():
    try:
        with open(DIAG_NAME, "w", encoding="utf-8") as f:
            f.write(NL.join(DIAG) + NL)
    except OSError:
        pass


def fail(msg):
    line = "FAIL " + str(msg)
    print("::error title=batch407::" + line)
    DIAG.append(line)
    write_diag()
    sys.exit(0)


def read(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    for required in (P_STATS, P_STORE, P_TEST):
        if not os.path.isfile(os.path.join(ROOT, required)):
            fail("missing committed source: " + required)

    vm = read(P_VM)
    if vm is None:
        fail("BackupVM not found")
    if MARK in vm:
        log("already applied")
        write_diag()
        return

    old_import = "import me.rerere.rikkahub.data.sync.BackupRestoreMode"
    new_import = (
        old_import + NL
        + "import me.rerere.rikkahub.data.sync.ExportPredictor" + NL
        + "import me.rerere.rikkahub.data.sync.ExportStat" + NL
        + "import me.rerere.rikkahub.data.sync.ExportStatsStore"
    )
    if old_import not in vm:
        fail("vm import anchor missing")
    vm = vm.replace(old_import, new_import, 1)

    old_flow = "import kotlinx.coroutines.flow.MutableStateFlow"
    new_flow = old_flow + NL + "import kotlinx.coroutines.flow.StateFlow"
    if old_flow not in vm:
        fail("vm flow import anchor missing")
    vm = vm.replace(old_flow, new_flow, 1)

    old_ctor = "    private val filesManager: FilesManager," + NL + ") : ViewModel() {"
    new_ctor = (
        "    private val filesManager: FilesManager," + NL
        + "    private val exportStatsStore: ExportStatsStore," + NL
        + ") : ViewModel() {"
    )
    if old_ctor not in vm:
        fail("vm constructor anchor missing")
    vm = vm.replace(old_ctor, new_ctor, 1)

    old_field = "    val progress = MutableStateFlow<BackupProgress?>(null)"
    new_field = (
        old_field + NL
        + "    /** countdown text shown while an export runs, null when idle */" + NL
        + "    val exportEta = MutableStateFlow<String?>(null)" + NL
        + "    val exportHistory: StateFlow<List<ExportStat>> = exportStatsStore.stats"
    )
    if old_field not in vm:
        fail("vm progress field anchor missing")
    vm = vm.replace(old_field, new_field, 1)

    old_export = (
        "    suspend fun exportToFile(format: BackupExportFormat = BackupExportFormat.FULL): File {" + NL
        + "        val file = runWithProgress { report ->" + NL
        + "            webDavSync.prepareBackupFile(" + NL
        + "                settings.value.webDavConfig.copy(items = WebDavConfig.BackupItem.entries)," + NL
        + "                report," + NL
        + "                format = format," + NL
        + "            )" + NL
        + "        }" + NL
        + "        recordBackupTime()" + NL
        + "        return file" + NL
        + "    }"
    )
    new_export = '''    suspend fun exportToFile(format: BackupExportFormat = BackupExportFormat.FULL): File {
        val startedAt = System.currentTimeMillis()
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
        }
        recordBackupTime()
        return file
    }'''
    if old_export not in vm:
        fail("vm exportToFile anchor missing")
    vm = vm.replace(old_export, new_export, 1)

    marker_line = "private const val TAG = " + Q + "BackupVM" + Q
    vm = vm.replace(marker_line, "// " + MARK + NL + marker_line, 1)
    write(os.path.join(ROOT, P_VM), vm)
    log("BackupVM rewritten")

    tab = read(P_TAB)
    if tab is None:
        fail("ImportExportTab not found")

    anchor_imp = "import me.rerere.rikkahub.ui.pages.backup.BackupVM"
    new_imp = (
        "import me.rerere.rikkahub.data.sync.ExportPredictor" + NL
        + "import me.rerere.rikkahub.data.sync.ExportStat" + NL
        + anchor_imp
    )
    if anchor_imp not in tab:
        fail("tab import anchor missing")
    tab = tab.replace(anchor_imp, new_imp, 1)

    old_state = "    val progress by vm.progress.collectAsStateWithLifecycle()"
    new_state = (
        old_state + NL
        + "    val exportEta by vm.exportEta.collectAsStateWithLifecycle()" + NL
        + "    val exportHistory by vm.exportHistory.collectAsStateWithLifecycle()"
    )
    if old_state not in tab:
        fail("tab state anchor missing")
    tab = tab.replace(old_state, new_state, 1)

    old_card = (
        "        progress?.let { value ->" + NL
        + "            item { BackupProgressCard(value) }" + NL
        + "        }"
    )
    new_card = (
        "        progress?.let { value ->" + NL
        + "            item { BackupProgressCard(value, eta = exportEta) }" + NL
        + "        }" + NL
        + "        if (exportHistory.isNotEmpty()) {" + NL
        + "            item { ExportHistoryCard(exportHistory) }" + NL
        + "        }"
    )
    if old_card not in tab:
        fail("tab progress card anchor missing")
    tab = tab.replace(old_card, new_card, 1)

    old_sig = "private fun BackupProgressCard(progress: BackupProgress) {"
    new_sig = "private fun BackupProgressCard(progress: BackupProgress, eta: String? = null) {"
    if old_sig not in tab:
        fail("tab card signature anchor missing")
    tab = tab.replace(old_sig, new_sig, 1)

    old_line = '                    Text("${progress.percent ?: 0}% · ${progress.detail}")'
    new_line = (
        old_line + NL
        + "                    if (!eta.isNullOrBlank()) {" + NL
        + "                        Text(eta)" + NL
        + "                    }"
    )
    if old_line not in tab:
        fail("tab percent line anchor missing")
    tab = tab.replace(old_line, new_line, 1)

    history_fn = '''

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
                        val line = time +
                            " · " + stat.format +
                            " · 耗时 " + ExportPredictor.formatDuration(stat.durationMs) +
                            " · 包 " + formatBytes(stat.zipBytes) +
                            " · 压缩率 " + ExportPredictor.ratioText(stat.compressionRatio) +
                            " · 占APK " + ExportPredictor.ratioText(stat.zipToApkRatio)
                        Text(line)
                    }
                }
            },
        )
    }
}
'''
    tab = tab.rstrip() + NL + history_fn
    write(os.path.join(ROOT, P_TAB), tab)
    log("ImportExportTab updated")

    app = read(P_APP)
    if app is None:
        fail("AppModule not found")
    old_pref = "import kotlinx.serialization.json.Json"
    new_pref = old_pref + NL + "import org.koin.android.ext.koin.androidContext"
    if old_pref not in app:
        fail("appmodule import anchor missing")
    app = app.replace(old_pref, new_pref, 1)

    old_single = "    single<Json> { JsonInstant }"
    new_single = (
        old_single + NL
        + "    // " + MARK + ": export history + ETA learning" + NL
        + "    single { me.rerere.rikkahub.data.sync.ExportStatsStore(androidContext()) }"
    )
    if old_single not in app:
        fail("appmodule single anchor missing")
    app = app.replace(old_single, new_single, 1)
    write(os.path.join(ROOT, P_APP), app)
    log("AppModule registered")

    problems = 0
    checks = [
        (P_VM, "exportStatsStore: ExportStatsStore"),
        (P_VM, "ExportPredictor.estimate("),
        (P_VM, "recordBackupTime()"),
        (P_TAB, "ExportHistoryCard"),
        (P_TAB, "eta = exportEta"),
        (P_APP, "ExportStatsStore(androidContext())"),
    ]
    for path, needle in checks:
        body = read(os.path.join(ROOT, path)) or ""
        if needle not in body:
            log("CHECK FAIL " + path + " missing " + needle)
            problems += 1

    if problems:
        fail("verify failed, problems=" + str(problems))
    log("CHECK OK all")
    log("DONE")
    write_diag()


if __name__ == "__main__":
    main()
