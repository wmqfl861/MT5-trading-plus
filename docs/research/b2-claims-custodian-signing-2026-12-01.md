# B2 留出段领取表：初锚送签件（2026-12-01 UTC，数据维护方 = 主会话）

规格：codex 设计裁决 `docs/reviews/2026-12-01-t243-claims-anchor-codex-ruling.md` §5 步骤 5；顺序与口径裁决 `docs/reviews/2026-12-01-b2-t241-t242-codex-ruling.md` B-4。独立保管方（codex）的回执另行绑定本送签件所在提交与附件的 Git 原始字节 SHA-256。

## 1. 凭据表

| 项 | 值 |
|---|---|
| 执行者 | 主会话（D64）；执行窗口 2026-12-01T23:19:10Z – 23:23:17Z；期间没有任何研究代码写台账（无在跑的研究任务） |
| 代码提交 | main `126511a72510c1b07dd31915cbadb223efba76f8`（工作树干净；T243-a 合入 `ba2c162`，工具 `scripts/research/b2_claims_anchor.py` + `src/mt5quant/research/iterate/claims_*.py`） |
| 生产库实例 | 受控主机标签 `prod-main`、路径标签 `data/research/ledger.sqlite`（工作区内受控路径；本机绝对路径不入库）、Windows 卷标识与文件 ID 记在初锚 `ledger.st_dev/st_ino` |
| 停写窗口第①步 | 台账锚定到当前：2026-12-01T23:19:24.997910Z 组（runs 452 / gates 89 / lockbox_uses 0），锚前后 `--verify` 通过；提交 `a17bcc2`；备份 `<生产根>\archive\ledger-backup-20261201-pre-t151\ledger.sqlite`，SHA-256 `daab68f3053d76b27125dc773cab176466cfadc4a549496f3064a406a4eea57d` |
| 停写窗口第②步 | T151/T188 迁移（`runs` 加 `verdict_code_sha`、`verdict_commit`，旧行 NULL）：迁移前先在备份副本上演练并保真补证，再在生产文件上迁移、保真补证（前 452 行按旧列集合重算 == 旧头 `48e5f2f7…`；gates 89 == `42b98660…`）、`--accept-rechain`（附原因、旧头文件、新增列声明）；新 `runs` 链头 `e51c834f397d8f60521e9ca0027d43edad6b454c7740eb3fec81d2d43ff44b04`；锚后 `--verify` 通过；提交 `60e4188` |
| 停写窗口第③步 | ① 一致备份镜像 `<生产根>\archive\claims-pre-20261201\ledger-pre.sqlite`：SHA-256 `2510eb4edb1cd7a65065264033556603166db9eb28345ab229344541d46f6260`（2,170,880 字节，备份镜像 SHA，2026-12-01T23:22:01.683354Z）；建表前快照 `ledger-pre.sqlite.pre.json`（runs=452 gates=89 lockbox_uses=0，`user_version=0`，`application_id=0`）；② 事务内按原 `_CLAIMS_DDL` 建空表（11 列 + 两个自动索引）；③ 独立 `mode=ro` 复核：表存在、COUNT=0、11 列与两键、目录 SQL 与同版本 SQLite `:memory:` 参考一致、空摘要 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`、三链与建表前相同、两个 PRAGMA 相同；④ 领取初锚（见 §2）；⑤ `--verify --expected-tip` 通过 |
| DDL | 源 DDL SHA-256 `487e3a9610a99f3c051d09e19567b90851c7637ae4ca24b7b32b8702353e7b88`；实际 `sqlite_schema.sql` SHA-256 `f6a2d90c133d1ce6951861684205e6de517586d41bac51adfe0056d189040839`（SQLite 去掉了 `IF NOT EXISTS`） |
| 封存快照 | `snap-seq0.sqlite`（备份镜像 SHA）`cf87000bff59d012f6b75c316d23899fcd13a9b93dfb6ed5c51605acf4262dc4`，2,174,976 字节，2026-12-01T23:22:20.498734Z；保存在保管域 `<生产根>\custodian\b2-claims\snapshots\` |
| 领取初锚 | `docs/ops/b2-holdout-claims.md` seq=0，`anchor_hash` **`ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e`**，前驱全零，`row_count=0`、`rows_sha256=e3b0c442…b855`，`allow_stale=false`，UTC 2026-12-01T23:22:20.499733Z |
| 台账锚互引 | 初锚引用台账锚组尾 `anchor_hash` `54990519aa48f3501095629c9f992de19752ce042cc288a2632164cae88d1010`（`docs/ops/ledger-anchors.md` 的 23:21 重封组）；台账锚文件末尾已追加 `> b2-claims-anchor:` 审计注记（指向初锚）；入库提交 `6d49f88` |
| 演练记录 | `docs/research/b2-claims-anchor-drill-2026-12-01.md`（六类沙盒演练）；独立评审 `docs/reviews/2026-12-01-t243a-review.md` |
| 交付时状态 | **领取数 0、发放数 0**；保管入口封闭（真实 `claim_holdout` 须等初锚独立签收 + A1 批准 + 正式开轮 + 冻结胜者；`load_holdout` 另需针对该凭证的书面放行） |

## 2. 初锚对象（规范化 JSON 要点）

`chains`：runs {rows 452, head `e51c834f…`, events≤ 0}、gates {rows 89, head `42b98660…`, events≤ 0}、lockbox_uses {rows 0, head null, events≤ 0}；`evidence` {action genesis, allow_stale false, claim_id null, op_id null, release_ref null}；`format_version 1`；`schema` {user_version 0, application_id 0, ddl_sha256, sqlite_schema_sql_sha256}；`records []`。

## 3. 拒签视图（记录在案）

- 建表前备份目标已存在、残留 `.pre.json`、非空表、异构表——工具一律停止初始化（沙盒演练 ④/⑥ 已覆盖）。
- `--verify` 在"已锚行被删""同对象 released 退回 claimed""换入异前缀库""同前缀克隆""同状态改时间原文""改八字段之一"各情形均拒绝（演练 ③④ 与评审变异）。
- 本件不签：历史研究样本的暴露（沿用 `docs/research/b2-exposure-disclosure-2026-11-30.md` 与逐身份对账）、锁箱 G5（0/3，未用）、PaperSoak/Demo 的执行链（见事故记录）。

## 4. 没有核的、和下一步

- 生产库"同一服务器/账户组"之类的交易侧身份与本件无关（研究台账，不连终端）。
- 初锚经独立签收后，真实领取仍须 A1 批准与正式开轮；发放前须 codex 针对该 `claim_id + content_sha256` 的书面放行。
- 独立保管方的留存：请 codex 在回执里记下最新序号 0 与锚头 `ff6c370e…`，并在生产库与工作树之外留存。
