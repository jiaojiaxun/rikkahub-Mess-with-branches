# 仓库卫生清单（2026-12-31 盘点）

这份不是“愿景”，是盘点结果：哪些东西该在仓库里、哪些是历史垃圾、怎么清、以后怎么不长回来。

## 一、现在的真实结构

| 位置 | 是什么 | 该不该在 |
| --- | --- | --- |
| `scripts/patch_batchNNN_*.py` | 补丁链本体，521 个 | **在**。CI 按 `sort -V` 依次执行，任一失败只报警不拦 |
| `scripts/patch_chat_ui_tools.py` 等 4 个 | 具名前置补丁，排在 batch 之前 | 在 |
| `scripts/verify_apk_markers.py` | 出包后的标记门禁（48 条） | 在，唯一能证明“功能真进包”的东西 |
| `scripts/check_repo_hygiene.py` | 老卫生检查 | 在，但覆盖面小 |
| `scripts/batch442/` | 某批的临时素材目录 | **不该**，应并入 `docs/ci-diag/` 或删 |
| `scripts/rh505_rebuild_probe.txt` | 为了重触发构建加的探针 | **不该**，删 |
| `scripts/patch_batch501b_kind_search_fix.py` | 已空转（逻辑挪到 505） | 留着当“事故现场”，注释已写明 |
| 根目录 `ci_diag_batch*.txt`（约 200 个） | 2025 年那批构建失败日志转储 | **不该**，全部并入 `docs/ci-diag/` |
| `docs/**` | 运维日志、变更记录、这份清单 | 在。`paths-ignore: docs/**` 保证改文档不触发构建 |
| `app/`、`ai/`、`common/` … | 源码 | 在 |

## 二、待清理（一条命令的事，需要有人有 push 权限跑一次）

`docs/tools/cleanup_repo_root.sh` 就是这份清单的可执行版本。它做的三件事：

1. 根目录 `ci_diag_*.txt` -> `docs/ci-diag/`（保留历史，但从根目录挪走；`docs/**` 不触发构建）
2. 删 `scripts/rh505_rebuild_probe.txt`
3. `scripts/batch442/` -> `docs/ci-diag/batch442/`

> 为什么没在这次直接清：本机只有“整文件写入”这一条写通道（MCP `push_files`），
> 没有批量删除/移动能力；200 个文件逐个删既慢又容易打出十几个 commit、每个都触发
> 一次 15 分钟的构建。脚本留在这里，等下一次真有代码改动时一起跑。

## 三、以后不要再长回来

- **构建失败日志不许落仓库根。** 现在的 `diag-on-failure.yml` 已经是写
  `diag-log` 分支的 `diag_report.txt`（`https://raw.githubusercontent.com/<owner>/<repo>/diag-log/diag_report.txt`，匿名可读）。老的 `ci_diag_*.txt` 是那条路之前留下的。
- **临时探针不进 `scripts/`。** 重触发构建用空提交或 `docs/` 下的文件即可。
- **补丁脚本命名：只用递增数字。** 字母后缀会踩 `sort -V` 的坑（见 `docs/CHAIN-ORDER.md`）。
  想表达“同一批的变形”，也必须保证它**独立可跑**、不依赖同号纯数字脚本先执行。
- **每批结束跑一次顺序审计**：`python3 docs/tools/audit_chain_order.py <树> --strict`。
  当前它会报 14 处“同号 + 字母后缀”，其中 `501b` 是真事故，其余是历史遗留（那几批
  是单个脚本自成一体，不依赖同号脚本，所以没炸）。

## 四、分支分工

| 分支 | 谁写 | 用途 |
| --- | --- | --- |
| `fix/batch1` | 我（MCP 整文件推送） | 交付分支，push 触发构建 |
| `snapshot` | CI（`git push --force`） | 每次构建把打完补丁的树存这里，`if: always()`，失败也有 |
| `diag-log` | CI（`diag-on-failure.yml`） | 失败日志，匿名可读 |
| `agent-2.4.14-final-public` | 上游同步 | 默认分支，不触发构建 |

## 五、本机工作区（与仓库无关，但也是“卫生”的一部分）

整理后的固定结构，别再造回一堆并列树：

```text
/home/user/w/
├── ops/            补丁脚本（本机副本，仓库里的才是权威）
├── tools/          chk*.py / mut*.py / replay_chain.sh / audit_chain_order.py / watch_latest.py
├── tree/current -> 干净源码重放出来的等价树（唯一可信的运行态）
├── cache/          源码 tarball 缓存（按 commit 存，重放不用重下）
└── archive/        旧草稿（md/txt/json），只读参考
```

旧规则里那 80 多个 `t467` 到 `t507` 并列树已经删掉：它们都能用 `tools/replay_chain.sh`
从仓库重放出来，留着只是占地方、还容易拿错树去验包。
