#!/usr/bin/env python3
'''batch396: 修 WorkspaceSshEditorVM 新建时必崩

现象（用户真机堆栈）：
  Could not create instance for '[Factory: WorkspaceSshEditorVM]'

根因：
  di/ViewModelModule.kt 里这个 VM 的 id 是 String?（新建工作区时为 null），
  页面传的是 parametersOf(id)。Koin 4.2.2 的 ParametersHolder.get<T>()
  对 null 值会强解包，直接抛异常，被 InstanceFactory.create 包成
  "Could not create instance"。

  同文件其它 VM（WorkspaceDetailVM 等）的 id 都是非空 String，
  所以只有这一个在"新建"入口必崩，编辑已有条目反而正常。

改法：
  params.get() -> params.getOrNull<String>()（Koin 4.2.2 字节码确认存在该重载）。
  页面侧 parametersOf(id) 不必改：传 null 进去，getOrNull 返回 null，语义正确。

加固：锚点缺失一律 raise SystemExit(1)，因为 build-apk.yml 会 sed 掉 exit(1)。
'''
from pathlib import Path

ROOT = Path.cwd()
VM = "app/src/main/java/me/rerere/rikkahub/di/ViewModelModule.kt"

MARK = "id = params.getOrNull<String>(),"


def fail(msg):
    print("::error file=" + VM + "::batch396 " + str(msg)[:900])
    raise SystemExit(1)


p = ROOT / VM
if not p.exists():
    fail("file not found")
s = p.read_text(encoding="utf-8")

if MARK in s:
    print("batch396: already applied")
    print("batch396 ssh editor fix OK")
    raise SystemExit(0)

old = (
    "    viewModel<WorkspaceSshEditorVM> { params ->\n"
    "        WorkspaceSshEditorVM(\n"
    "            id = params.get(),\n"
    "            repository = get(),\n"
    "        )\n"
    "    }"
)
new = (
    "    viewModel<WorkspaceSshEditorVM> { params ->\n"
    "        // id 是 String?：新建工作区时页面传 parametersOf(null)，\n"
    "        // 而 ParametersHolder.get() 对 null 会强解包抛异常（InstanceCreationException），\n"
    "        // 表现为一进 SSH 编辑页就崩。getOrNull 才是这个位置的正确取值方式。\n"
    "        WorkspaceSshEditorVM(\n"
    "            id = params.getOrNull<String>(),\n"
    "            repository = get(),\n"
    "        )\n"
    "    }"
)

if old not in s:
    fail("anchor missing: WorkspaceSshEditorVM block")
s = s.replace(old, new, 1)

p.write_text(s, encoding="utf-8")
print("batch396: " + VM + " -> getOrNull")

# ---------- 自检 ----------
final = p.read_text(encoding="utf-8")
if MARK not in final:
    fail("selfcheck: getOrNull 未写入")
if "            id = params.get(),\n            repository = get()," in final:
    fail("selfcheck: 仍有未改的 params.get() 组合")
# 只该出现一次：新写法
if final.count("params.getOrNull<String>()") != 1:
    fail("selfcheck: getOrNull 出现次数异常")

print("batch396 ssh editor fix OK")