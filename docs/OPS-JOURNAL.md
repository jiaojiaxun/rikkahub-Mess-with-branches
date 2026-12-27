# 操作日志与同步助手（batch468 – 486）

备份页 WebDAV 分区顶部新增 **同步助手** 面板。它由一个后台"操作日志"驱动，不改数据库、不加依赖、不写 gradle。

## 记录什么

| 触发点 | 注入位置 | 记录内容 |
| --- | --- | --- |
| 改任意设置 | `SettingsStore.updateInternal()` 写盘成功之后 | 差异归类：`切换主题 → <id>` / `修改助手配置或权限（N 个助手）` / `修改 WebDAV 备份设置` / `切换对话模型`，都归不进就是 `修改了应用设置` |
| 编辑自定义主题 / 模型服务 | 同一个设置钩子 | `编辑自定义主题（N 个）` / `修改模型服务配置（N 个）`（477，只记条数，不落 key / baseUrl）；纯新增 / 纯删除供应商单列 `新增模型供应商：<名>` / `删除模型供应商：<名>`（485） |
| 发一条消息 | `ChatService.sendMessage()` 早退之后 | `发送消息：<前 40 字>`，非文本记 `发送了一条非文本消息` |
| 重命名 / 删除会话 | `ConversationRepository.renameConversation()` / `deleteConversation()` | `重命名会话：<标题前 30 字>` / `删除会话：<标题前 30 字>`（485） |
| 助手级开关 / 工作区授权 | `describeSettingsChange` 的 `assistants` 分支 + `WorkspaceRepository.setToolApproval()` | `开启/关闭本地工具（<工具>，<助手>）` / `修改 MCP 服务绑定（N 个，<助手>）` / `修改启用技能（N 个，<助手>）` / `开启/关闭 联网搜索·长期记忆·短期记忆·快速路由（<助手>）`，最多 6 条，说不清才退回 `修改助手配置或权限（N 个助手）`；工作区级授权记 `工作区工具授权免确认：<工具>` / `工作区工具改为每次确认：<工具>`（486） |
| 开关工具权限 | `ToolApprovalPreferences` 的 `setYolo` / `grantAlways` / `revoke` / `revokeAll` / `grantMcpServerAlways` / `revokeMcpServerAlways` | `开启全局自动批准（YOLO）` / `允许工具始终通过：<名>` / `撤销工具始终通过：<名>` / `清空所有工具授权` / `始终允许 MCP 服务：<键>` / `撤销 MCP 服务始终允许：<键>` |
| 启动 / 一直开着 | `RouteActivity.onCreate()` 起一个每分钟对表的协程 | 只做同步判断，不记录 |

日志落在 `files/ops_journal.jsonl`，一行一条 JSON（`ts` / `kind` / `detail`），单条 `detail` 最多 120 字；文件超过 96 KB 才裁剪一次（保留尾部 400 行 + 所有未同步行，硬上限 2000 行），避免每次写盘都全文重写。

`launchCount`、`providerLastUsedAt`、`backupReminderConfig.lastBackupTime` 这几个只由程序自己改的字段被 `isNoiseOnlyChange()` 排除，否则每次冷启动或每次备份完都会凭空开一轮计时。

## 计时语义

1. 本轮计时从**这一轮的第一条操作**开始（写进 SharedPreferences `ops_journal_state`，进程被杀也在）。
2. 满 30 分钟 → 上传一次；APP 关着也没关系，下次启动对表，超时立刻同步。
3. 上传成功后清空本轮起点；**只有再来新操作才开新一轮**，没有新操作就一直不同步 —— 不存在空转定时器。
4. 上传失败退避 5 分钟再试，避免 WebDAV 挂了以后每分钟砸一次。

## 上传的包

- 路径：`<配置的 path>/ops/ops-yyyyMMdd-HHmmss.json`（先 `MKCOL` 根目录，再 `MKCOL ops`）。
- 内容只有一个 JSON：`app` / `schema` / `kind=ops-journal` / `syncedAt` / `windowStart` / `count` / `ops[]`。
- `ops[]` **只装这一轮还没同步过的条目**（`ts > lastSyncAt`），包不随使用时间膨胀；远端每轮落一个文件，天然是审计流水（batch470）。
- **不含**数据库、附件、媒体、provider 密钥；典型几 KB。
- 复用现成的 `WebDavClient`（`ensureCollectionExists` / `put(path, bytes, contentType)`），不碰 `WebDavSync.backup()` 的整包逻辑。

## 已知边界（对抗性检查结论）

1. **上传窗口**：先取 `cutoff` 再读日志，上传途中新写入的记录不会被标成已同步；它们会自己开启下一轮（`pendingSince = 最旧的未上传条目`）。首版这里是"先读日志再取时间"，会让窗口内的新记录被误标为已同步，已由 batch469 修。
2. **手动同步**会立即结束本轮（起点清零），之后的操作重新计时；没有待同步条目时直接返回 `没有待同步的操作`，不为"看起来成功"上传空包。
3. **未配置 WebDAV** 时不会发网络请求（`url.isBlank()` 直接报错），只留一条 `Log.w`，面板上会显示失败原因。
4. **失败退避不持久化**：重启后立刻重试一次，这是有意的（用户可能刚修好账号密码）。
5. **日志写到主线程**：一次 append 几 KB 以内，包在 `runCatching` 里，磁盘满/只读不会崩，只记一条警告。
6. **没有 Activity 时**：`record(null, …)` 依赖 `OpsJournal.attach()` 存下的 Application；设置写入路径通过 `get<Context>()` 兜底，两者都拿不到就丢弃（不崩）。
7. **崩溃窗口**：进程在"追加日志行"与"落盘窗口起点"之间被杀，`attach()` 会对账（有 `ts > lastSyncAt` 的条目就把起点补成最旧那条），这一轮不会漏（batch470）。
8. **并发上传**：`syncNow()` 用 `AtomicBoolean.compareAndSet` 做闸门，Activity 重建 / 手动按按钮 / 到点补同步撞在一起也只会有一次 PUT（batch471）。
9. **日志灌满**：同一 `(kind, detail)` 在 2 秒内连续写入合并成一条，拖滑块之类的高频设置写不会把日志刷满（batch471）。
10. **Activity 生命周期**：后台对表协程挂在 `lifecycleScope`，Activity 真正销毁后循环随之结束；再进前台立即对表补同步，这一轮不会丢，只是"关着的时候不联网"。
11. **单轮条目上限**：裁剪保留「尾部 400 行 + 所有未同步行」，所以一轮内超过 400 条不同操作也不会把没上传的丢掉（481 修）。但未配 WebDAV 时这些未同步行会一直留着，482 追加行数硬上限 `HARD_MAX = 2000`：真顶到上限时丢最老的未同步行，这是**有意的有损边界**，宁可丢也不把存储吃光。
12. **标题类记录的边界**：消息只记"发送消息：前 40 字"，不带会话 id；485 起按需求额外记"重命名会话 / 删除会话"的**标题前 30 字**——这两条会随小包上传到 WebDAV，等于把会话**标题**（不是内容）留在远端；不需要的话可以只删这一处 `record`。全日志任何位置都不写会话 id、不写消息正文。
13. **workspace 工具授权另走一路**：`WorkspaceRepository.setToolApproval` 属于工作区级授权，不在 `ToolApprovalPreferences` 的 6 个入口里——468 初版列为不记录，486 起已纳入（记"免确认 / 每次确认"）。
14. **整包备份不含这份日志**：`ops_journal.jsonl` 落在 `files/` 根目录，而整包备份只扫 `uploads` / `fonts` / `skills` / `images` / `tool_outputs` / `workspaces` / `scripts` 这些子目录，所以它既不会把整包撑大，也不会混进普通备份。
15. **对表循环不再被单次异常带走**：`syncIfDue` 外层 `try` 只吞普通异常（放行 `CancellationException`），一次失败不会让这个进程后续都不再自动同步（476）。
16. **标记门禁仍是 report-only**：`verify_apk_markers.py` 现在盯 23 条（474 起 14 条，478 起 15 条，485 起 19 条，486 起 23 条），但步骤是 `continue-on-error`；要等它连续绿一阵再变 `--strict`，这是它自己写的规则。

## 472 补齐：权限开关与读窗口

- **助手/工具权限不在 Settings 里**：工具审批写的是独立 DataStore（`tool_approval`），所以只挂 `SettingsStore.updateInternal` 抓不到"开关权限"。472 在 `ToolApprovalPreferences` 的 6 个写入口补记录：`setYolo`、`grantAlways`、`revoke`、`revokeAll`、`grantMcpServerAlways`、`revokeMcpServerAlways`。
- **读窗口与裁剪阈值对齐**：`syncNow` / 启动对账改读最近 4096 条（原来 400），日志裁剪阈值从 512 KB 降到 96 KB，避免"超过 400 条的老条目没上传却被判为已同步"。
- **attach 全程自防**：纯 JVM 单测里 `Context` 是 stub，`attach` 抛异常不能连带把设置写入或权限开关一起打挂。

## 476 / 477 收尾

- **对表循环**：`RouteActivity` 的每分钟循环原来一旦 `syncIfDue` 抛异常就整体结束（这个进程内再也不会自动同步），现在按单次 `try/catch` 处理并放行取消异常。
- **面板**：失败文案限 3 行省略（HTTP 响应体可能几百字），列表加了"最近记录（最新在上，✓ 已同步 / ○ 待同步）"一行说明。
- **归类更细**：自定义主题编辑 → `编辑自定义主题（N 个）`；模型服务配置 → `修改模型服务配置（N 个）`（只记条数）。

## 478 / 479 / 480：面板与空轮

- **主线程 IO**：面板原来每 5 秒在 composition 里调 `entries(8)` + `pendingCount()`，等于主线程每 5 秒两次读盘 + 两次 JSON 解析（日志最多 96 KB / 4096 行）。478 改成 `OpsJournal.snapshot()` 在 `Dispatchers.IO` 上一次读盘，同时算出列表 / 待同步 / 累计。
- **空轮**：479 修了三处会让一轮"开着却永远传不出去"的洞 —— ① 被 2 秒去重吃掉的记录不再开窗口；② `syncNow` 发现日志为空或没有待同步条目时先收掉窗口再报错（原来只报错，面板会永远停在"即将同步"，还每 5 分钟白重试一次）；③ 同步成功后清掉去重状态，紧跟着做同一个操作不会被当成重复丢掉。
- **文案**：从未同步不再显示 1970 年，改成"还没有同步过"；480 额外显示"上次同步文件：ops-*.json"，自动同步也能看出到底传了什么。

## 481 / 482 / 483：逐行复审的第二轮

第一轮（468–480）是"能跑通"，这一轮是拿放大镜逐行读 `OpsJournal.kt` / `OpsSyncCard.kt` 再改。

- **对账只扫一次**：`attach()` 原来把"读整份日志找最早未同步项"放在 `synchronized(lock)` 里，而 `attach` 在 `onCreate` 的主线程上——每次 Activity 重建都要在主线程解析最多 96 KB 的 JSONL。481 加 `@Volatile reconciled` 每进程只扫一次，且读盘移出锁。
- **取消要上抛**：`syncNow` 原来用 `runCatching` 把整个 suspend 体包住，`CancellationException` 也被吞掉，取消之后还会继续走记账。481 改成 `try { runCatching { … } } finally { uploading.set(false) }`，末尾判到取消就重抛。
- **水位取实际最新条目**：`lastSyncAt` 原来写 `cutoff`（取时钟那一刻），设备时钟回跳时会把没上传的条目标成已同步。改成 `minOf(cutoff, todo.first().ts)`。
- **别白吃退避**：已有上传在飞时定时器不再调 `syncNow`（否则被闸门拒一次还要等 5 分钟）。
- **裁剪不再丢数据**：原实现只留尾部 400 行——一轮内超过 400 条不同操作，没上传的直接被裁掉，这是真的丢数据。改成「尾部 400 行 **或** `ts > lastSyncAt` 全保留」，写盘用临时文件 + `renameTo`（写一半被杀不会截断整份日志），并加 60 秒限速避免反复全文重读。482 再补 `HARD_MAX = 2000` 兜住"从不配 WebDAV"的无限增长。
- **读全量**：`entries(…, 4096)` 当上限时，未同步条目超过 4096 会让最老的几条被跳过、同步后又被标成已同步。481 引入 `READ_ALL = Int.MAX_VALUE`，`attach` / `snapshot` / `syncNow` 全部按全量读（483 把面板那次也统一了），真正的大小上限交给裁剪。
- **面板轮询不死**：5 秒一次的 `snapshot` 原来没有兜底，抛一次这个 effect 就结束、面板永不刷新。现在按单次 `catch(Throwable)` 处理、放行取消异常。
- **文案与细节**：`同步失败：null` → `同步失败：未知错误`；删掉三个已被 `snapshot` 取代的死接口（`pendingCount` / `pendingSinceMillis` / `lastSyncAtMillis`）；截断到 120 / 40 字符时不再切在代理对中间（`brief()`，`clip()` 复用它），JSON 里不会出现孤立代理。
- **锁里不做 IO**：同步成功后那次"重算 `pendingSince`"的全量读盘挪到锁外，锁里只做内存赋值（483）。
- **面板两处诚实性**：手动同步后那次 `snapshot` 没有兜底，抛一次就是 `rememberCoroutineScope` 里的未捕获异常，现在包在 `runCatching` 里；"累计记录 N 条"其实是"日志文件里还有多少行"（裁剪会清掉已同步的老行），标签改成"日志内累计记录 N 条　待同步 M 条"（484）。

## 485：会话与供应商

- **会话两类都落在仓库层**：抽屉改名走 `ChatDrawerVM → ChatService.renameConversation → repo`，删除走 `ChatVM` / `HistoryVM` / 助手删除 → `repo.deleteConversation`，所以只挂 `ConversationRepository` 两个方法就全覆盖，不会因为换了个入口就漏记。
- **供应商增删按 id 集合判**：`describeSettingsChange` 原来只要 `providers` 变了就一条"修改配置（N 个）"，加/删供应商看不出区别。485 用 `before/after` 的 id 差集判断：纯新增写"新增模型供应商：<名>"，纯删除写"删除模型供应商：<名>"，两者都空（只是改配置）才退回原来的"修改配置"；名字只取显示名、最多两个 + "等 N 个"，仍然不落 apiKey / baseUrl。
- **批量删除的真实代价**：删助手会 `deleteConversationOfAssistant` 逐个调 `deleteConversation`，所以一次删 30 个会话就是 30 行。这是有意的——"删了哪些"正是要看的东西；2 秒去重只合并同名标题。
- **标记门禁扩到 19 条**：新增 `重命名会话：` / `删除会话：` / `新增模型供应商：` / `删除模型供应商：`（连同已有的 15 条）。仍然 report-only。

## 486：助手级开关与工作区授权

- **为什么助手这一层要单独拆**：485 之前 `assistants` 一变就只有一条"修改助手配置或权限（N 个助手）"，开一个助手的联网搜索和改它的系统提示词长得一模一样。486 按 id 对齐前后两份 `Assistant`，只报**开关类**字段：`localTools` 的增删逐条说（每侧最多 3 条）、`mcpServers` / `enabledSkills` 报数量、`enableWebSearch` / `enableMemory` / `enableShortMemory` / `fastPathRouterEnabled` 各报一行"开启/关闭 X（助手名）"。纯文案、提示词、温度这类改动刻意不逐条报，仍旧落在概括条目里——不然拖一次滑杆就是十几行噪音。
- **整批封顶 6 条**：一次设置写入理论上能同时动多个助手，`assistantSwitches` 返回后统一截断到 6 条。宁可少说，也不让一条设置刷满整个面板。
- **工作区级授权原来明确不记**（468 的初版把 `setToolApproval` 列为"不记录"，理由是它是工作区维度、不是全局工具白名单）。实际用起来这一层才是"这个工具要不要每次确认"最常点的地方，486 把它纳入，记"免确认 / 每次确认"两个方向，工具名截 24 字。
- **标记门禁扩到 23 条**：新增 `开启本地工具（` / `关闭本地工具（` / `工作区工具授权免确认：` / `工作区工具改为每次确认：`（CI 侧），本地 `vam.py` 同步维护同一份清单。仍然 report-only。
- **对抗性检查同步加固**：检查器 6 号（锚点唯一性）原来用正则静态抽取 `*_OLD` 块时不还原补丁脚本里的 `\"` 转义，导致 486 的 `J_HELPER` 假报"命中 0 次"；已改成抽取后先把 `\"` 还原成 `"` 再比对，现在 6 级重放的锚点全部命中恰好 1 次。

## 验证档位（写清口径，不合并）

- ✅ **编译通过**：run813（`1acc856`）15m51s、run814（`be47885`）15m48s、run815（`144bd1f`）14m06s、run817（`37799b2`，含 472）、run820（`44b0a0a`，含 473 + 标记门禁 + 474）14m47s、run821（`9a7df08`，含 475）19m51s、run825（`1ae2534`，含 476–479）16m56s、run826（`6ae6b2a`，含 480）19m49s、run829（`80a7392`，含 481–483）19m41s、run830（`04520f6`，含 484）14m10s，均 SUCCESS，R8 真跑，产物 48.1 MB。
- ✅ **产物含本功能**：run820 / run821 的 APK 用 `scripts/verify_apk_markers.py` 跑出 **14/14 标记 ok**（原 10 条 + `ops_journal.jsonl` / `同步助手` / `清空所有工具授权` / `即将同步`），结构冒烟同时过：只有 `arm64-v8a`、21 个 so 里 8/8 必需齐、`classes.dex`+`classes2.dex`+`resources.arsc` 都在、48.1 MB 未超 80 MB 上限。另逐条在 dex 里搜到 6 条权限记录文案与 `同步已在进行中` / `没有待同步的操作` / `还没有记录到操作`。
- ⚠️ **run818 / run819 红的原因（与本功能无关）**：`patch_batch355b_remote_terminal_emulator.py` 从 `raw.githubusercontent` 拉 Termux 源文件，网络抖一下就在 `open(SESSION)` 上抛 `FileNotFoundError`——异常体不走 `exit(1)→exit(0)` 的 warn-only 转换，于是整个构建红。474 已改成 raw + jsdelivr 双源、每源两轮、退避 4s，全挂时先写 `ci_diag_batch355b_remote.txt` 再干净失败。
- ⚠️ **装机/运行时未验证**：CI runner 是 x86_64，APK 只有 arm64-v8a，跑不起来；30 分钟计时、被杀后补同步、真实 WebDAV 上传都需要在真机上手动确认（改一次设置或关一次权限 → 等 30 分钟 → 看 `ops/` 目录出现 `ops-*.json`）。
- ℹ️ **run831 没有结论**：推 batch486 时被 `cancel-in-progress` 取消，485 的编译证据以 run832 为准。
- ✅ **编译通过（485+486）**：run832（`8146d84`，含 485 + 486）14m44s SUCCESS，R8 真跑，产物 48.1 MB。
- ✅ **产物含 485/486**：run832 的 APK 跑 `verify_apk_markers.py` 是 **23/23 标记 ok**（含 `重命名会话：` / `删除会话：` / `新增模型供应商：` / `删除模型供应商：` / `开启本地工具（` / `关闭本地工具（` / `工作区工具授权免确认：` / `工作区工具改为每次确认：`），结构冒烟同时过。
- ℹ️ **run827 / run828 没有结论**：这两轮分别在推 482、483 时被 `concurrency.cancel-in-progress` 取消（新推送会砍掉在跑的旧构建），所以 481–483 的编译证据以 run829 为准，484 以 run830 为准。
- ⚠️ **单测是 advisory**：CI 里 `continue-on-error`，job 绿不等于测试跑过。
- ✅ **产物含 481–484**：run830 的 APK 在 dex 里逐条搜到 `日志内累计记录` / `上次同步文件：` / `本轮起点：` / `最近记录（最新在上` / `还没有同步过` / `发送消息：`，14 条结构标记全过、结构冒烟 ok。
- ✅ **产物含 478–480**：run826 的 APK 在 dex 里逐条搜到 `上次同步文件：` / `累计记录` / `上次同步：还没有同步过` / `编辑自定义主题` / `修改模型服务配置`，14 条结构标记全过（CI 侧 478 起是 15 条，多一条 `累计记录`）。
