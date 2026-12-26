package me.rerere.rikkahub.ui.pages.backup

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import io.ktor.client.HttpClient
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import me.rerere.rikkahub.data.datastore.SettingsStore
import me.rerere.rikkahub.data.ops.OpsJournal
import org.koin.compose.koinInject

/**
 * rhOps468: 备份设置里的"同步助手"面板。
 * 只做三件事：说明本轮从何时开始、列出记录3 哪些操作/对话、标出哪些已经同步过。
 */
@Composable
fun OpsSyncCard() {
    val context = LocalContext.current
    val httpClient = koinInject<HttpClient>()
    val settingsStore = koinInject<SettingsStore>()
    val scope = rememberCoroutineScope()
    var tick by remember { mutableIntStateOf(0) }
    var syncing by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        OpsJournal.attach(context)
        while (true) {
            delay(5_000L)
            tick++
        }
    }

    // tick 参与 key，保证列表与倒计时随记录刷新
    val entries = remember(tick) { OpsJournal.entries(context, 8) }
    val pendingSince = remember(tick) { OpsJournal.pendingSinceMillis() }
    val lastSyncAt = remember(tick) { OpsJournal.lastSyncAtMillis() }
    val pending = remember(tick) { entries.count { !OpsJournal.isEntrySynced(it) } }
    val dueIn = remember(tick) { OpsJournal.dueInMillis() }

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text(
                text = "同步助手",
                style = MaterialTheme.typography.titleMedium,
            )
            Text(
                text = "改动设置、开关助手权限、切换主题、发消息都会在后台记一行；这一轮从第一次操作起满 30 分钟同步一次，只传这份操作日志（几 KB）。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                text = if (pendingSince > 0L) {
                    "本轮起点：${OpsJournal.timestampText(pendingSince)}　待同步 $pending 条"
                } else {
                    "当前没有待同步的操作"
                },
                style = MaterialTheme.typography.bodySmall,
            )
            Text(
                text = if (dueIn < 0L) {
                    "上次同步：${OpsJournal.timestampText(lastSyncAt)}"
                } else {
                    "上次同步：${OpsJournal.timestampText(lastSyncAt)}　约 ${(dueIn / 60_000L) + 1} 分钟后同步"
                },
                style = MaterialTheme.typography.bodySmall,
            )
            if (entries.isEmpty()) {
                Text(
                    text = "还没有记录到操作",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                entries.forEach { entry ->
                    val synced = OpsJournal.isEntrySynced(entry)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = if (synced) "✓" else "○",
                            style = MaterialTheme.typography.bodySmall,
                            color = if (synced) MaterialTheme.colorScheme.primary
                            else MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Text(
                            text = "${OpsJournal.timestampText(entry.ts)}　${entry.detail}",
                            style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
            }
            if (status.isNotEmpty()) {
                Text(
                    text = status,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
            OutlinedButton(
                onClick = {
                    if (!syncing) {
                        syncing = true
                        status = "正在同步…"
                        scope.launch {
                            val result = OpsJournal.syncNow(context, settingsStore, httpClient)
                            status = result.fold(
                                onSuccess = { "已同步：$it" },
                                onFailure = { "同步失败：${it.message}" },
                            )
                            syncing = false
                            tick++
                        }
                    }
                },
                enabled = !syncing,
            ) {
                Text(if (syncing) "同步中…" else "立即同步")
            }
        }
    }
}
