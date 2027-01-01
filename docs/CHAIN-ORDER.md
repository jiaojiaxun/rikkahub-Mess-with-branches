# 补丁链的执行顺序（以及那颗踩过的雷）

## 一、机制

`.github/workflows/build-apk.yml` 里 `Apply source patches` 这一步：

每一步都是“取文件列表 -> 逐个 python3 执行”：

```text
列表 = 4 个具名补丁 + (ls scripts/patch_batch*.py | sort -V)
对列表里每个文件：python3 文件
```

两个关键事实：

1. **顺序完全由文件名决定**，其中 batch 脚本靠 `sort -V` 排。没有任何依赖声明、没有拓扑排序。
2. **失败不拦**：更早的一步 `Convert scripts to warn-only` 会把所有补丁里的 `exit(1)` 改成 `exit(0)`，于是补丁 ABORT 时只是打一行 `::error::` 然后继续。这是有意为之（历史上一个补丁挂了会带走整条构建），代价是**静默失败**。

## 二、`sort -V` 的坑

`sort -V` 是“版本号排序”，字母被当成版本后缀，而且 **`_` 排在所有小写字母之后**：

```text
patch_batch501b_kind_search_fix.py     <-- 先跑
patch_batch501_kind_fold.py            <-- 后跑（它才是 501b 依赖的那支）
```

同理 `506b` 会排在 `506` 之前。凡是“数字 + 字母后缀”的命名，都会插到同号纯数字脚本**前面**。

## 三、真实事故：501b 从 run852 起从未生效

- `patch_batch501b_kind_search_fix.py` 的作用：按种类折叠模型列表时，搜索要能搜到 API Key / BaseUrl，不只是供应商名。
- 它要改的那段代码是 `patch_batch501_kind_fold.py` **刚插进去的**。
- 但因为排序，它先跑，锚点不存在 -> `ABORT ... anchor count=0` -> 被 warn-only 吞掉 -> 构建绿灯。
- 标记表里没有覆盖这一条的标记，所以“48 条标记全在”也照样绿灯。
- 结果：run852 到 run857，每个包都缺这一条，用户侧表现为“同一个搜索词，按供应商排列能搜到，按种类排列搜不到”。

发现方式：本地把仓库 HEAD 完整源码拉下来、按 CI 真实顺序重放，发现重放出来的 `ModelList.kt` 与本地手工树**不一致**，顺着 diff 定位到 `rhProviderSearchExtras(...)` 那一行被换回了 `provider.name.contains(...)`。

修复：逻辑搬到 `patch_batch505_kind_search_fix.py`（505 比 503/504 大，一定在 501 之后跑），旧的 `501b` 退化成打印一句 SKIP 的空操作，留着当事故现场。

## 四、以后怎么避免（三条，缺一不可）

1. **命名**：只用递增数字；字母后缀必须“独立可跑”，不依赖同号脚本。
2. **顺序审计**：`python3 docs/tools/audit_chain_order.py <树> --strict`，专抓“同号 + 字母后缀”。
3. **干净树重放**：任何一次“我本地绿了”都不算数，必须在干净源码上按 CI 顺序重放再比对：

```bash
/home/user/w/tools/replay_chain.sh <commit>
# 产出 /home/user/w/tree/tree-<commit>，再把检查器挨个跑一遂
```

重放脚本会打印每条 `ABORT`——**看到 ABORT 就当成红灯处理**，即使 CI 是绿的。

## 五、现有检查器（都在本机 `tools/`，仓库里只放了标记门禁）

| 脚本 | 覆盖 | 用法 |
| --- | --- | --- |
| `chk501.py` | 模型列表按种类折叠（15 项） | `python3 chk501.py <树>` |
| `chk502.py` | 统计页五处口径（12 项） | 同上 |
| `chk503.py` | Token 多步累计、SQL 兜底、cron 边界（16 项） | 同上 |
| `chk504.py` | 快照版本/指纹、百万单位、计数进位（12 项） | 同上 |
| `chk506.py` | 标题对话框统一、写回目标（14 项） | 同上 |
| `mut5xx.py` | 对应检查器的变异自测（真改坏一处，必须咬住） | `python3 mut506.py` |
| `verify_apk_markers.py` | 出包后 48 条标记 + 结构冒烟 | `python3 verify_apk_markers.py <apk> --strict` |
| `replay_chain.sh` | 干净树按 CI 顺序重放 | 见上 |
| `audit_chain_order.py` | 顺序/命名审计 | 见上 |

判断标准：检查器如果**锚点消失时会崩**，那它报的“没咬住”就是假绿——`chk506` 第一版
就栽在这上面（`s.index(...)` 缺锚点直接抛异常），后来统一改成“缺锚点必须 FAIL”。
