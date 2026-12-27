#!/usr/bin/env python3
# rh492: 工作区边界加固（一）。
#  1) WorkspaceLayout 的"安全区免审批"判定只做字符串前缀比较, `/workspace/../../x`
#     会被当成在安全区内 → 写工具跳过审批, 而 shell 落盘时 `..` 是真解析的。
#  2) SSH moveFile 的 overwrite=false 没生效: 只加了 -f, mv 默认就是覆盖。
#  3) 删工作区先删记录再删文件, 删文件抛异常会跳过助手解绑, 助手工具静默变空。
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = "workspace/src/main/java/me/rerere/workspace/WorkspaceBackend.kt"
TOOLS = "app/src/main/java/me/rerere/rikkahub/data/ai/tools/WorkspaceTools.kt"
REPO = "app/src/main/java/me/rerere/rikkahub/data/repository/WorkspaceRepository.kt"


def read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def write(rel, text):
    with io.open(os.path.join(ROOT, rel), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def patch(rel, pairs):
    text = read(rel)
    if "rh492" in text:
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


LAYOUT_OLD = '''    /** 存储区内的相对路径转成环境内的绝对路径 */
    fun absolutePath(area: WorkspaceStorageArea, path: String): String {
        val relative = path.trim('/')
        return when (area) {
            WorkspaceStorageArea.FILES -> if (relative.isEmpty()) workspaceDir else "$workspaceDir/$relative"
            WorkspaceStorageArea.LINUX -> "/$relative"
        }
    }

    /** 文件区内的绝对路径转成相对文件区的路径, 不在文件区内时原样返回 */
    fun relativeToWorkspace(path: String): String =
        path.removePrefix("$workspaceDir/").removePrefix(workspaceDir)

    fun isWritable(path: String): Boolean {
        val normalized = path.trimEnd('/').ifBlank { "/" }
        return writableRoots.any { root -> normalized == root || normalized.startsWith("$root/") }
    }
}
'''

LAYOUT_NEW = '''    /** 存储区内的相对路径转成环境内的绝对路径（词法归一化, 拒绝 `..` 逃逸） */
    fun absolutePath(area: WorkspaceStorageArea, path: String): String {
        val relative = path.trim('/').lexicallyClamped()
        return when (area) {
            WorkspaceStorageArea.FILES -> if (relative.isEmpty()) workspaceDir else "$workspaceDir/$relative"
            WorkspaceStorageArea.LINUX -> "/$relative"
        }
    }

    /** 文件区内的绝对路径转成相对文件区的路径, 不在文件区内时返回空串（=根） */
    fun relativeToWorkspace(path: String): String {
        val normalized = normalizePath(path)
        val base = normalizePath(workspaceDir)
        if (normalized == base) return ""
        return if (normalized.startsWith("$base/")) normalized.removePrefix("$base/") else ""
    }

    /**
     * 免强制审批的安全区判定。
     * rh492: 先归一化再比较。原来直接 startsWith, 传 `/workspace/../../data/data/...` 会被
     * 当成"在安全区内"从而跳过审批, 而真正落盘的 shell 会把 `..` 解析成真实路径。
     */
    fun isWritable(path: String): Boolean {
        val normalized = normalizePath(path)
        return writableRoots.any { root ->
            val base = normalizePath(root)
            normalized == base || normalized.startsWith("$base/")
        }
    }
}

/**
 * 纯词法归一化: 折叠重复斜杠与 `.`/`..`, 不触碰文件系统。
 * 绝对路径越界时丢弃多余的 `..`（`/a/../..` == `/`）, 相对路径保留前导 `..`。
 */
internal fun normalizePath(raw: String): String {
    val trimmed = raw.trim()
    val absolute = trimmed.startsWith("/")
    val out = ArrayList<String>()
    for (segment in trimmed.split('/')) {
        when (segment) {
            "", "." -> Unit
            ".." -> if (out.isNotEmpty() && out.last() != "..") out.removeAt(out.size - 1) else if (!absolute) out.add("..")
            else -> out.add(segment)
        }
    }
    val joined = out.joinToString("/")
    return if (absolute) "/" + joined else joined
}

/** 相对路径归一化后若仍向上逃逸则直接拒绝, 避免拼出 `dir/../../x`。 */
internal fun String.lexicallyClamped(): String {
    val normalized = normalizePath(this).trimStart('/')
    require(!normalized.startsWith("..")) { "Path escapes the workspace: $this" }
    return normalized
}
'''

TRUNC_OLD = '''    if (result.truncated) {
        error("$action output is too large")
    }
'''
TRUNC_NEW = '''    if (result.truncated) {
        // rh492: 结果是"先落盘再读 stdout"; 截断只说明输出没读全, 命令很可能已经生效,
        // 不能报成"什么都没发生", 否则模型会盲目重试写出重复内容。
        error("$action output was truncated (the command may already have taken effect; verify before retrying)")
    }
'''

READ_DESC_OLD = '''        Read a file using the assistant's bound workspace. Paths must be absolute inside the workspace environment.
        Use ${layout.workspaceDir} for the workspace files area.
        Supports UTF-8 text files and image files (png, jpg, jpeg, gif, webp, bmp, svg, heic, heif, avif, ico).
'''
READ_DESC_NEW = '''        Read a file using the assistant's bound workspace. Paths must be absolute inside the workspace
        environment. Use ${layout.workspaceDir} for the workspace files area. Reads are deliberately not
        limited to the writable area - any path the shell can see may be read, and only writes outside
        the writable roots require an extra approval.
        Supports UTF-8 text files and image files (png, jpg, jpeg, gif, webp, bmp, svg, heic, heif, avif, ico).
'''

APPROVAL_OLD = '''    suspend fun setToolApproval(id: String, toolName: String, needsApproval: Boolean): Boolean {
        val workspace = dao.getById(id) ?: return false
        // rhOps486: 工作区级工具授权也要留痕（原来这条路径明确不记）
        runCatching {
            OpsJournal.record(
                null,
                "permission",
                (if (needsApproval) "工作区工具改为每次确认：" else "工作区工具授权免确认：") +
                    OpsJournal.brief(toolName, 24)
            )
        }
        val overrides = workspace.toolApprovalOverrides() + (toolName to needsApproval)
        dao.upsert(
            workspace.copy(
                toolApprovals = JsonInstant.encodeToString(overrides),
                updatedAt = System.currentTimeMillis(),
            )
        )
        return true
    }
'''
APPROVAL_NEW = '''    suspend fun setToolApproval(id: String, toolName: String, needsApproval: Boolean): Boolean {
        val workspace = dao.getById(id) ?: return false
        val overrides = workspace.toolApprovalOverrides() + (toolName to needsApproval)
        dao.upsert(
            workspace.copy(
                toolApprovals = JsonInstant.encodeToString(overrides),
                updatedAt = System.currentTimeMillis(),
            )
        )
        // rhOps486: 工作区级工具授权也要留痕（原来这条路径明确不记）
        // rh492: 先落库再留痕 —— 反过来写, 落库失败会留下一条"改过"的假记录
        runCatching {
            OpsJournal.record(
                null,
                "permission",
                (if (needsApproval) "工作区工具改为每次确认：" else "工作区工具授权免确认：") +
                    OpsJournal.brief(toolName, 24)
            )
        }
        return true
    }
'''

RENAME_OLD = '''            ?: error("rhBatch416: 工作区记录不存在，无法安装（id=" + id + "）")'''
RENAME_NEW = '''            ?: error("rhBatch416: 工作区记录不存在（id=" + id + "）")'''


def patch_repo():
    rel = REPO
    text = read(rel)
    if "rh492" in text:
        print("SKIP " + rel)
        return
    pairs = [
        (APPROVAL_OLD, APPROVAL_NEW),
        (RENAME_OLD, RENAME_NEW),
        ('''            val force = if (overwrite) "-f " else ""
''',
         '''            // rh492: mv 默认就是覆盖, 关掉覆盖必须显式 -n; 但 -n 会静默跳过并返回 0,
            // 所以先探一次目标, 存在就直接报错, 免得把"没动"报成成功。
            val force = if (overwrite) "-f " else "-n "
            if (!overwrite) {
                val probe = backend.executeCommand(
                    command = "test -e " + dst.shellLiteral(),
                    cwd = "",
                    timeoutMillis = WorkspaceManager.DEFAULT_COMMAND_TIMEOUT_MS,
                    stdin = null,
                )
                if (probe.exitCode == 0) error("Target already exists: " + target)
            }
'''),
        ('''    suspend fun delete(id: String): Boolean {
        val workspace = dao.getById(id) ?: return false
        dao.deleteById(id)
        withContext(Dispatchers.IO) {
            sshPool.close(id)
            if (workspace.capabilities().localFiles) {
                manager.deleteWorkspace(workspace.root)
            }
        }
        cleanupAssistantReferences(id)
        return true
    }
''',
         '''    suspend fun delete(id: String): Boolean {
        val workspace = dao.getById(id) ?: return false
        // rh492: 顺序反过来 —— 先把 ssh 连接和工作区目录放掉, 再删记录。
        // 原来先删记录: 目录删不掉时异常会跳过下面的助手解绑, 助手仍指向一个不存在的
        // workspace, 它的工作区工具会静默变成空列表。
        withContext(Dispatchers.IO) {
            runCatching { sshPool.close(id) }
                .onFailure { Log.w(TAG, "delete: closing ssh sessions failed, id=" + id, it) }
            if (workspace.capabilities().localFiles) {
                runCatching { manager.deleteWorkspace(workspace.root) }
                    .onFailure {
                        Log.w(TAG, "delete: removing workspace files failed, root=" + workspace.root, it)
                    }
            }
        }
        dao.deleteById(id)
        cleanupAssistantReferences(id)
        return true
    }
'''),
    ]
    for old, new in pairs:
        if text.count(old) != 1:
            print("ABORT " + rel + " count=" + str(text.count(old)) + " :: " + repr(old[:60]))
            sys.exit(1)
    for old, new in pairs:
        text = text.replace(old, new, 1)
    write(rel, text)
    print("PATCHED " + rel)


patch(BACKEND, [(LAYOUT_OLD, LAYOUT_NEW)])
patch(TOOLS, [(TRUNC_OLD, TRUNC_NEW), (READ_DESC_OLD, READ_DESC_NEW)])
patch_repo()
print("RESULT:OK rh492")
