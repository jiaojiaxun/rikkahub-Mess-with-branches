#!/usr/bin/env python3
# rh493: 工作区边界加固（二）。
#  1) 删工作区前没人收终端会话: WorkspaceTerminalSessionManager.closeWorkspace 全仓库零调用,
#     PTY/proot 还占着目录 -> 删目录失败、进程成孤儿。接进 WorkspaceVM.delete。
#  2) WorkspaceVM 的 create/rename/delete 用 runCatching 吞掉异常, 界面点一下毫无反应。
#  3) 卷的"已授权"判定用 uuid 在 URI 里做子串匹配, 主卷 uuid 常为 null -> 永远显示未授权。
#  4) SAF 选择器起不来时 CompletableDeferred 永远留在 map 里。
#  5) 存储授权的留痕先于落库; reconcile 的过滤不在同一事务内, 会吞掉并发 add 的条目。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VM = "app/src/main/java/me/rerere/rikkahub/ui/pages/extensions/workspace/WorkspaceVM.kt"
PAGE = "app/src/main/java/me/rerere/rikkahub/ui/pages/extensions/workspace/WorkspacePage.kt"
EXT = "app/src/main/java/me/rerere/rikkahub/data/ai/tools/local/ExternalStorageTools.kt"
GRANT = "app/src/main/java/me/rerere/rikkahub/data/storage/StorageVolumeGrantStore.kt"


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def write(rel, text):
    with io.open(os.path.join(ROOT, rel), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def patch(rel, pairs):
    text = read(rel)
    if "rh493" in text:
        print("SKIP " + rel)
        return
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT " + rel + " count=" + str(text.count(old)) + " :: " + repr(old[:60]))
            sys.exit(1)
    for old, new in pairs:
        text = text.replace(old, new, 1)
    write(rel, text)
    print("PATCHED " + rel)


VM_NEW = '''package me.rerere.rikkahub.ui.pages.extensions.workspace

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import me.rerere.rikkahub.data.db.entity.WorkspaceEntity
import me.rerere.rikkahub.data.repository.WorkspaceRepository

// rh493: 删工作区前先收掉终端会话; 失败不再静默, 由页面弹一条消息。
class WorkspaceVM(
    private val repository: WorkspaceRepository,
    private val terminalSessions: WorkspaceTerminalSessionManager,
) : ViewModel() {
    val workspaces = repository.listFlow()
        .stateIn(viewModelScope, SharingStarted.Lazily, emptyList())

    private val _message = MutableStateFlow<String?>(null)
    val message = _message.asStateFlow()

    fun consumeMessage() {
        _message.value = null
    }

    fun create(name: String) {
        viewModelScope.launch {
            runCatching { repository.create(name) }
                .onFailure { report("新建工作区失败", it) }
        }
    }

    fun rename(workspace: WorkspaceEntity, name: String) {
        viewModelScope.launch {
            runCatching { repository.rename(workspace.id, name) }
                .onFailure { report("重命名失败", it) }
        }
    }

    fun delete(workspace: WorkspaceEntity) {
        viewModelScope.launch {
            // 终端会话占着 proot/PTY 与工作区目录, 不先结束会让删目录失败并留下孤儿进程
            runCatching { terminalSessions.closeWorkspace(workspace.root) }
                .onFailure { Log.w(TAG, "closeWorkspace failed: " + workspace.root, it) }
            runCatching { repository.delete(workspace.id) }
                .onFailure { report("删除工作区失败", it) }
        }
    }

    private fun report(action: String, error: Throwable) {
        Log.w(TAG, action + ": " + error.message, error)
        _message.value = action + "：" + (error.message ?: error.javaClass.simpleName)
    }

    companion object {
        private const val TAG = "WorkspaceVM"
    }
}
'''

PAGE_OLD = '''    val workspaces by vm.workspaces.collectAsStateWithLifecycle()
'''
PAGE_NEW = '''    val workspaces by vm.workspaces.collectAsStateWithLifecycle()
    // rh493: VM 里的失败不再静默, 统一从这里提示
    val vmMessage by vm.message.collectAsStateWithLifecycle()
    val toaster = LocalToaster.current
    LaunchedEffect(vmMessage) {
        vmMessage?.let { text ->
            toaster.show(text)
            vm.consumeMessage()
        }
    }
'''

IMPORT_OLD = '''import androidx.compose.runtime.setValue
'''
IMPORT_NEW = '''import androidx.compose.runtime.setValue
import androidx.compose.runtime.LaunchedEffect
'''

IMPORT2_OLD = '''import me.rerere.rikkahub.utils.plus
'''
IMPORT2_NEW = '''import me.rerere.rikkahub.ui.context.LocalToaster
import me.rerere.rikkahub.utils.plus
'''

EXT_OLD_1 = '''        val grantedAuthorities = runCatching {
            context.contentResolver.persistedUriPermissions.map { it.uri.toString() }
        }.getOrDefault(emptyList())
'''
EXT_NEW_1 = '''        // rh493: 判断"已授权"要看 tree 文档 id（primary: / <uuid>:），不能拿 uuid 在 URI 里做
        // 子串匹配：主卷 vol.uuid 常为 null，旧写法会让已授权的主卷永远显示未授权。
        val grantedTrees = runCatching {
            context.contentResolver.persistedUriPermissions.mapNotNull { permission ->
                runCatching { DocumentsContract.getTreeDocumentId(permission.uri) }.getOrNull()
            }.toSet()
        }.getOrDefault(emptySet())
'''

EXT_OLD_2 = '''                        // A volume is "granted" if any persisted tree URI is rooted under it.
                        val uuid = vol.uuid
                        val granted = uuid != null && grantedAuthorities.any { it.contains(uuid) }
                        put("granted", granted)
'''
EXT_NEW_2 = '''                        // A volume is "granted" if a persisted tree URI is rooted at that volume.
                        val uuid = vol.uuid
                        val granted = grantedTrees.any { treeId ->
                            when {
                                vol.isPrimary -> treeId.startsWith("primary:")
                                uuid != null -> treeId.startsWith("$uuid:")
                                else -> false
                            }
                        }
                        put("granted", granted)
'''

EXT_OLD_3 = '''        context.startActivity(intent)
'''
EXT_NEW_3 = '''        // rh493: 起不来（后台启动被拦 / 没有对应 Activity）时立刻结束这次请求,
        // 否则 buffer 里的 CompletableDeferred 会一直挂到进程退出
        runCatching { context.startActivity(intent) }
            .onFailure { failure ->
                buffer.complete(
                    requestId,
                    SafPickerResult.Error(
                        "cannot_open_picker: " + (failure.message ?: failure.javaClass.simpleName)
                    ),
                )
            }
'''

GRANT_ADD_OLD = '''    /** Add or replace a grant by content URI. */
    suspend fun add(grant: Grant) {
        // rhOps488: 授权一个目录（持久化 URI 权限）留痕，只记显示名
        runCatching {
            OpsJournal.record(
                context,
                "permission",
                "授权存储目录：" + OpsJournal.brief(grant.displayName.ifBlank { grant.authority }, 20)
            )
        }
        store.edit { p ->
            val current = deserialize(p[K_GRANTS].orEmpty())
                .filterNot { it.contentUri == grant.contentUri }
            p[K_GRANTS] = serialize(current + grant)
        }
    }
'''
GRANT_ADD_NEW = '''    /** Add or replace a grant by content URI. */
    suspend fun add(grant: Grant) {
        store.edit { p ->
            val current = deserialize(p[K_GRANTS].orEmpty())
                .filterNot { it.contentUri == grant.contentUri }
            p[K_GRANTS] = serialize(current + grant)
        }
        // rhOps488: 授权一个目录（持久化 URI 权限）留痕，只记显示名
        // rh493: 先落库再留痕，落库失败不再留下一条"已经授权"的假记录
        runCatching {
            OpsJournal.record(
                context,
                "permission",
                "授权存储目录：" + OpsJournal.brief(grant.displayName.ifBlank { grant.authority }, 20)
            )
        }
    }
'''

GRANT_REC_OLD = '''    suspend fun reconcile(): List<Grant> {
        val held = runCatching {
            context.contentResolver.persistedUriPermissions.map { it.uri.toString() }.toSet()
        }.getOrDefault(emptySet())
        val current = loadAll()
        val survivors = current.filter { it.contentUri in held }
        if (survivors.size != current.size) {
            store.edit { p -> p[K_GRANTS] = serialize(survivors) }
            // rhOps489: 用户在系统设置里撤销后，这里是"撤销"真正发生的地方
            val dropped = current.filterNot { it.contentUri in held }
            runCatching {
                val names = dropped.take(2).joinToString("、") { it.displayName.ifBlank { it.authority } }
                OpsJournal.record(
                    context,
                    "permission",
                    "系统撤销存储目录授权：" + dropped.size + " 个（" + OpsJournal.brief(names, 24) + "）"
                )
            }
        }
        return survivors
    }
'''
GRANT_REC_NEW = '''    suspend fun reconcile(): List<Grant> {
        val held = runCatching {
            context.contentResolver.persistedUriPermissions.map { it.uri.toString() }.toSet()
        }.getOrDefault(emptySet())
        // rh493: 过滤放进 edit 事务里做。原来"先 loadAll 再 edit", 并发 add 插进来的那一行
        // 会被这次写回整个覆盖掉, 授权还在 OS 侧, 店里却没了。
        var dropped: List<Grant> = emptyList()
        var survivors: List<Grant> = emptyList()
        store.edit { p ->
            val current = deserialize(p[K_GRANTS].orEmpty())
            survivors = current.filter { it.contentUri in held }
            dropped = current.filterNot { it.contentUri in held }
            if (dropped.isNotEmpty()) p[K_GRANTS] = serialize(survivors)
        }
        if (dropped.isNotEmpty()) {
            // rhOps489: 用户在系统设置里撤销后，这里是"撤销"真正发生的地方
            runCatching {
                val names = dropped.take(2).joinToString("、") { it.displayName.ifBlank { it.authority } }
                // rh493: 换设备恢复备份后 OS 侧本来就没有这些授权, 那不是"用户撤销", 分开说
                val prefix = if (held.isEmpty()) "存储目录授权在本机已失效：" else "系统撤销存储目录授权："
                OpsJournal.record(
                    context,
                    "permission",
                    prefix + dropped.size + " 个（" + OpsJournal.brief(names, 24) + "）"
                )
            }
        }
        return survivors
    }
'''

patch(VM, [(read(VM), VM_NEW)])
patch(PAGE, [(IMPORT_OLD, IMPORT_NEW), (IMPORT2_OLD, IMPORT2_NEW), (PAGE_OLD, PAGE_NEW)])
patch(EXT, [(EXT_OLD_1, EXT_NEW_1), (EXT_OLD_2, EXT_NEW_2), (EXT_OLD_3, EXT_NEW_3)])
patch(GRANT, [(GRANT_ADD_OLD, GRANT_ADD_NEW), (GRANT_REC_OLD, GRANT_REC_NEW)])
print("RESULT:OK rh493")
