#!/usr/bin/env python3
# rhOps468: 把"操作自动记录 + 每轮 30 分钟小包同步 WebDAV + 备份页同步助手"接到现有代码上。
# 两个新文件（OpsJournal.kt / OpsSyncCard.kt）直接随仓库提交，本批次只做 4 处注入，不改 gradle。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "rhOps468"
ACT = "app/src/main/java/me/rerere/rikkahub/RouteActivity.kt"
PREFS = "app/src/main/java/me/rerere/rikkahub/data/datastore/PreferencesStore.kt"
CHAT = "app/src/main/java/me/rerere/rikkahub/service/ChatService.kt"
TAB = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/tabs/WebDavTab.kt"
JOURNAL = "app/src/main/java/me/rerere/rikkahub/data/ops/OpsJournal.kt"
CARD = "app/src/main/java/me/rerere/rikkahub/ui/pages/backup/OpsSyncCard.kt"


def read(path):
    with io.open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with io.open(os.path.join(ROOT, path), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def need_imports(path, imports):
    text = read(path)
    missing = [x for x in imports if x not in text]
    if not missing:
        print("SKIP imports " + path)
        return
    lines = text.split("\n")
    last = -1
    for i, line in enumerate(lines):
        if line.startswith("import "):
            last = i
    if last < 0:
        print("ABORT no import block in " + path)
        sys.exit(0)
    for x in reversed(missing):
        lines.insert(last + 1, x)
    write(path, "\n".join(lines))
    print("IMPORTS " + path + " +" + str(len(missing)))


def apply(path, edits):
    text = read(path)
    dirty = False
    for old, new in edits:
        if new in text:
            print("SKIP edit " + path)
            continue
        if old not in text:
            print("ABORT anchor missing in " + path + ": " + repr(old[:70]))
            sys.exit(0)
        text = text.replace(old, new, 1)
        dirty = True
    if dirty:
        write(path, text)
        print("PATCHED " + path)


# 0) 两个新文件必须随仓库存在，否则本批次无意义
for p in (JOURNAL, CARD):
    if not os.path.exists(os.path.join(ROOT, p)):
        print("ABORT missing " + p)
        sys.exit(0)
    if MARK not in read(p):
        print("ABORT " + p + " lacks marker")
        sys.exit(0)

# 1) RouteActivity：启动挂载 + 每分钟对表（到点同步 / 被杀后重启补同步）
need_imports(
    ACT,
    [
        "import androidx.lifecycle.lifecycleScope",
        "import io.ktor.client.HttpClient",
        "import kotlinx.coroutines.delay",
        "import kotlinx.coroutines.launch",
        "import me.rerere.rikkahub.data.ops.OpsJournal",
    ],
)
apply(
    ACT,
    [
        (
            "    private val settingsStore by inject<SettingsStore>()",
            "    private val settingsStore by inject<SettingsStore>()\n"
            "    private val rhOpsHttpClient by inject<HttpClient>()",
        ),
        (
            "        super.onCreate(savedInstanceState)",
            "        super.onCreate(savedInstanceState)\n"
            "        // rhOps468: 操作日志挂载；到点或重启后补一次同步\n"
            "        OpsJournal.attach(this)\n"
            "        lifecycleScope.launch {\n"
            "            while (true) {\n"
            "                OpsJournal.syncIfDue(this@RouteActivity, settingsStore, rhOpsHttpClient)\n"
            "                delay(60_000L)\n"
            "            }\n"
            "        }",
        ),
    ],
)

# 2) 设置写盘：主题 / 助手权限 / 其他设置都走这条路径
need_imports(PREFS, ["import me.rerere.rikkahub.data.ops.OpsJournal"])
apply(
    PREFS,
    [
        (
            "    private suspend fun updateInternal(settings: Settings) {",
            "    private suspend fun updateInternal(settings: Settings) {\n"
            "        // rhOps468: 写前快照，供操作日志做差异归类\n"
            "        val rhOpsBefore = settingsFlow.value",
        ),
        (
            "            preferences[SPONSOR_ALERT_DISMISSED_AT] = settings.sponsorAlertDismissedAt\n"
            "        }\n"
            "        settingsFlow.value = settings\n"
            "    }",
            "            preferences[SPONSOR_ALERT_DISMISSED_AT] = settings.sponsorAlertDismissedAt\n"
            "        }\n"
            "        settingsFlow.value = settings\n"
            "        // rhOps468: 写盘后记一条；本轮第一条开启 30 分钟计时\n"
            "        runCatching {\n"
            "            if (rhOpsBefore != settings &&\n"
            "                !OpsJournal.isNoiseOnlyChange(rhOpsBefore, settings)\n"
            "            ) {\n"
            "                val ctx = runCatching { get<android.content.Context>() }.getOrNull()\n"
            "                val changes = OpsJournal.describeSettingsChange(rhOpsBefore, settings)\n"
            "                if (changes.isEmpty()) {\n"
            "                    OpsJournal.record(ctx, \"setting\", \"修改了应用设置\")\n"
            "                } else {\n"
            "                    changes.forEach { OpsJournal.record(ctx, it.first, it.second) }\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "    }",
        ),
    ],
)

# 3) 发消息：记一行摘要
need_imports(CHAT, ["import me.rerere.rikkahub.data.ops.OpsJournal"])
apply(
    CHAT,
    [
        (
            "        if (content.isEmptyInputMessage()) return",
            "        if (content.isEmptyInputMessage()) return\n"
            "        // rhOps468: 发出一条消息时记一行，只留 40 字摘要\n"
            "        runCatching {\n"
            "            val text = content.filterIsInstance<UIMessagePart.Text>()\n"
            "                .joinToString(\" \") { it.text }\n"
            "                .trim()\n"
            "            OpsJournal.record(\n"
            "                context,\n"
            "                \"message\",\n"
            "                if (text.isEmpty()) \"发送了一条非文本消息\" else \"发送消息：\" + text.take(40)\n"
            "            )\n"
            "        }",
        ),
    ],
)

# 4) 备份页 WebDAV tab：插入同步助手面板
need_imports(TAB, ["import me.rerere.rikkahub.ui.pages.backup.OpsSyncCard"])
apply(
    TAB,
    [
        (
            "            BackupStatusCard(\n"
            "                title = stringResource(R.string.backup_page_webdav_backup),\n"
            "                lastBackupText = lastBackupText,\n"
            "                fileSummaryText = backupFileSummary\n"
            "            )",
            "            BackupStatusCard(\n"
            "                title = stringResource(R.string.backup_page_webdav_backup),\n"
            "                lastBackupText = lastBackupText,\n"
            "                fileSummaryText = backupFileSummary\n"
            "            )\n"
            "\n"
            "            OpsSyncCard()",
        ),
    ],
)

print("RESULT:OK rhOps468")
