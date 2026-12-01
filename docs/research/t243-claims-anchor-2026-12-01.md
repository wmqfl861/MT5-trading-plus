# T243-a：B2 领取表的库外锚——模块边界、锚文件格式、保管域与生产 0–5 步（实现者交付说明，2026-12-01 UTC）

- **规格**：`docs/reviews/2026-12-01-t243-claims-anchor-codex-ruling.md`（codex 设计裁决，五节）+ 实现者任务书。本文件是 T243-a（H 线 B2 第 4 步）的交付说明：给主会话照做的生产 0–5 步命令形态与断言、锚文件格式、模块边界、已知限制。
- **实现**：分支 `t243a-claims-anchor`（自 main `0a31691`）。不碰生产库、不建生产表；所有演练在临时目录的合成库与临时 SQLite 台账上完成（`b2-claims-anchor-drill-2026-12-01.md`）。
- **沙盒演练**：六类全部通过；测试 `tests/test_iterate_claims_anchor.py` 18 条全绿；既有 `test_iterate_official.py` + `test_iterate_round1.py` + `test_ledger_anchor.py` + `test_iterate_data.py` 119 条全绿（适配层加了显式沙盒开关，见 §7）。

## 1. 模块边界（全部 ≤300 行，D71）

| 模块 | 行数 | 职责（裁决对应节） |
| --- | --- | --- |
| `src/mt5quant/research/iterate/claims_anchor.py` | 298 | 核心基元：v1 规范化摘要（`canonical`/`rows_digest`，空摘要常量）、锚对象与 `anchor_hash`、锚文件 JSONL I/O、库实例凭据（受控主机标签/规范路径标签/`st_dev`/`st_ino`）、`mode=ro`+显式 `BEGIN` 快照、`mode=rw` 只对已存在文件、封存快照（backup API，"备份镜像 SHA"）、台账锚解析与 `>` 注记（§2/3/4） |
| `claims_schema.py` | 106 | schema 凭据与 `:memory:` 参考：源 DDL 及 SHA、实际 `sqlite_schema.sql` 及 SHA、`user_version`/`application_id` 实值、11 列/两键/触发器核验（§2） |
| `claims_setup.py` | 309（>300，模块 docstring 带 D71 尾注） | `--create-empty`（备份→`<pre>.pre.json`→`BEGIN IMMEDIATE` 内执行**原** `_CLAIMS_DDL`）、`--check-empty`、`--init`（领取初锚：互引台账锚组尾哈希 + **新鲜度断言**——最近一组 (rows, head, events≤) ≠ 当前三表即拒，`--allow-stale` 显式豁免留痕；落锚后注记缺失的对账补注记恢复；二次初始化不产生第二个创世锚）（§1/2/4/5） |
| `claims_history.py` | 215 | `--verify` ①核历史：逐条复算、序号/前驱、两组不可变比对（领取行八字段逐字节 + 九项锚身份凭据 `IMMUTABLE_FIELDS`，见 §6.1 分清）、状态机与时间规则（**同状态改写已填时间原文也拒绝**，评审必改 1）、跳步/删行/终态互换/残缺/截短拒绝（§2） |
| `claims_verify.py` | 233 | `--verify` ②核现状（单只读快照、逐字段等于最新锚、表不存在单独报错）③核三链（按 `events≤` 前缀重放——**复用** `scripts/ledger_anchor.py` 的 `_replay_head_at`，不复制算法；不倒退；整链与后缀完整）④实例凭据 + 封存快照复验 + 未决分类（§2/3） |
| `claims_custody.py` | 109 | 保管域操作日志 `ops.jsonl`（追加式、自链哈希）：register/bind/confirm/cancel；一次性放行编号登记态查询（§2） |
| `claims_actions.py` | 301（>300 一行，D71 尾注） | 状态锚动作：`anchor_claim`/`anchor_release`/`anchor_finish` + 生产适配层 `on_released` 发放钩子 + `cancel_pending`；`seal()` 封存快照带孤儿对账（SHA 相符收编/不符拒并给人工处置指引，评审建议 3）（§2/5） |
| `scripts/research/b2_claims_anchor.py` | 243 | CLI：裁决第 5 节的接口约定（七模式互斥 + `--custody-cancel` + `--allow-stale`） |

适配层改动（`official.py`，T242-a 的 `primary_n_outside_round` 一带未动）：
- 构造参数新增 `sandbox: bool = False`（**缺省=生产语义**）与 `on_released=None`；
- 生产模式下缺表一律抛 `ClaimsTableMissingError`（`claims()` 不再静默返回 `[]`；懒建表只在显式 `sandbox=True` 发生）；**构造时即查表 fail-fast**（评审建议 7：不等整轮计算后的汇总阶段才抛；轮次校验在前，错误优先级不变）。彩排命令 `b2_iterate.py` 的 rehearsal 模式构造时用沙盒语义，real 模式保持生产语义；
- `release_holdout`：生产模式未注册钩子 → **写库之前**拒绝发放；钩子在 COMMIT 之后、本方法返回之前同步调用 `on_released(claim_id)`（裁决第 5 节：先手工 release 再调 loader 仍被拒，现状保留）；
- `data.py` **零改动**（`load_holdout` 经 `ledger.release_holdout` 间接触发钩子，读数前锚已落）。

## 2. 锚文件与对象格式

- **领取锚文件**（`--anchor <ba>`，建议 `docs/ops/b2-holdout-claims.md` 名下的 JSONL——为不与现有 Markdown 解析器混装，实际是纯 JSON Lines）：每行 `{"anchor_hash": <64hex>, "anchor": {…}}`（canonical JSON + LF）。
- **锚对象字段**（裁决第 2 节逐项）：`format_version=1`、`seq`（0 起连续）、`utc`、`ledger`（`{host_label, path_label, st_dev, st_ino}`——**只有标签与两个整数，没有主机名/绝对路径**）、`chains`（`runs`/`gates`/`lockbox_uses` 各 `{rows, head, events_le}`）、`schema`（`ddl`+`ddl_sha256`、`sqlite_schema_sql`+`sqlite_schema_sql_sha256`、`user_version`、`application_id`）、`row_count`、`rows_sha256`、`records`（完整 11 列行，`claim_id` BINARY 升序）、`snapshot`（封存快照 `{sha256, bytes, utc, method:"备份镜像 SHA", label}`）、`evidence`（`{action: genesis|claim|release|finish, op_id, claim_id, release_ref, final_status}`；创世锚另含 `allow_stale` 布尔——`--allow-stale` 豁免新鲜度断言时为真，**参与哈希留痕**，不只在 stdout）、`prev_anchor`（首条 64 个 `0`）、初锚另有 `ledger_anchor_ref`（`{path_label, last_anchor_hash}` = 引用的台账锚组尾哈希）。
- `anchor_hash = SHA256(canonical(对象))`；自身哈希不入对象。`rows_sha256` = 每行 `canonical(row)+"\n"` 拼接的 SHA-256；空表固定 `e3b0c442…7852b855`。
- **建表前快照**：`<pre>.pre.json`（`format_version`、`operation`、`utc`、库实例凭据、`backup`（镜像 SHA/字节/UTC/方式）、三链快照、两个 PRAGMA、建表前 `sqlite_master` 目录清单）。
- **台账锚反向注记**：`> b2-claims-anchor: <ba 标签> seq=0 anchor_hash=<完整哈希> utc=… ledger_anchor_tip=<la 尾哈希>`——`>` 行不参与原锚哈希（已核 `scripts/ledger_anchor.py` 的 `_ROW_RE` 只收 `|` 起头表格行，解析器忽略）。

## 3. 保管域（独立保管域目录）

- **建议位置（占位符，主会话替换）**：`<生产根>\custodian\b2-claims\`——必须在生产库与工作树**之外**（回退工作树不能一并回退保管回执，裁决第 4 节）。结构：`ops.jsonl`（自链操作日志）+ `snapshots\snap-seq<N>.sqlite`（每次锚定的封存 SQLite 镜像，"备份镜像 SHA"，供 `--verify` 按 SHA 复验）。
- **孤儿封存快照的处置（评审建议 3）**：上次在"快照已写、锚未落"处中断留下的 `snap-seq<N>.sqlite`，重跑同一命令时按 SHA 对账——与当前库镜像相符即收编（`--verify` 只按 SHA 复验封存物，不受影响）；不符即拒绝并给人工处置指引（核对两份镜像来源后二选一保留，不得静默覆盖）。
- 待办登记在动作**前**（`register`：前一锚头 + 唯一操作号 + 固定身份/claim_id + 书面放行编号），确认在锚落**后**（`confirm`：新 seq + 新头哈希）；`--verify` 报未决待办（退出码 4）。
- 恢复 = **重跑同一条动作命令**：它只对账（身份/claim_id/放行编号/前一锚头）和补证（补绑定/补锚/补确认），绝不登记新待办。未执行的待办可 `--custody-cancel --op-id … --reason …` 撤销（仅当领取表与最新锚完全一致）；已提交的差异不可撤销，只能补证。

## 4. 生产操作 0–5 步（命令形态与放行断言——给主会话）

设 `$py` = 生产主树 Python，`$db` = 生产台账绝对路径（只出现在命令行，不进任何 git 文件），`$la` = `docs/ops/ledger-anchors.md`，`$ba` = 领取锚文件（新文件），`$pre` = 尚不存在的受控备份目标，`$cust` = 保管域目录（§3 占位符），`$host` = 受控主机标签（先登记，不是主机名）。`$b2` = `scripts/research/b2_claims_anchor.py`。生产库路径在仓库根下 → `--path-label` 缺省即 `data/research/ledger.sqlite`；不在仓库根下必须显式给相对标签。

| 顺序 | 命令形态 | 放行到下一步的断言 |
| --- | --- | --- |
| 0 | 沙盒演练记录 + `& $py -B scripts/ledger_anchor.py --ledger $db --anchor $la --verify` | 演练六类逐项通过（drill 文档）；生产旧锚校验退出 0。**停写窗口内执行 1–4**（原脚本链头与事件高水位取自多条 SQL，写锚路径无显式 BEGIN——停写是同一逻辑状态的前提）。 |
| 1 | `& $py -B $b2 --ledger $db --create-empty --backup $pre --host-label $host` | 退出 0；打印备份镜像 SHA/字节；`$pre.pre.json` 已写。若中断：重跑同一条命令——续办须对上原备份与同一库对象，对不上即停。已有非空表/异构表 → 停止初始化。 |
| 2 | `& $py -B $b2 --ledger $db --check-empty --pre $pre.pre.json --host-label $host` | 退出 0；表存在、COUNT=0、11 列与两键、目录 SQL 与同版本 `:memory:` 参考一致、空摘要 `e3b0c442…`；三链/PRAGMA/实例凭据与建表前相同；全程零试领、零 G5 增量。 |
| 3 | `& $py -B scripts/ledger_anchor.py --ledger $db --anchor $la`，随后同参数加 `--verify` | 两次均退出 0；若幂等返回"未重复写"，核对最近一组匹配当前三表状态再引用。 |
| 4 | `& $py -B $b2 --ledger $db --init --ledger-anchor $la --anchor $ba --custodian-dir $cust --host-label $host`（`$ba` 在仓库根下可省 `--anchor-label`）<br>随后 `& $py -B $b2 --ledger $db --verify --anchor $ba --expected-tip <上一步打印的初锚头> --custodian-dir $cust --host-label $host` | `--init` 退出 0：seq=0、前驱全零、空行集与空摘要、引用台账锚组尾哈希、`$la` 末尾出现 `> b2-claims-anchor:` 注记；`--verify` 退出 0。再次 `--init` **退出 0** 且输出"创世锚与 `>` 注记均已存在——无变更"、锚文件仍恰一条（幂等收编，bb7ff46 起）；破坏性情形（多条锚/残缺行/异领取锚注记/创世锚口径不符）才退出 1——不得产生第二个创世锚。 |
| 5 | 送签：冻结 `docs/research/b2-claims-custodian-signing-<日期>.md`（模板按 D50 先例），附件 = `$ba`、`$pre.pre.json`、drill 文档、`$la`（含注记）、代码提交号；独立方按 `git cat-file blob <提交>:<路径>` 原始字节复算 SHA | 送签件列：执行人、UTC、提交、库实例（host/path 标签 + st_dev/st_ino）、备份与建后快照 SHA、DDL、PRAGMA、双锚头、`--verify` 输出、演练记录、拒签视图与未核项目。交付时核领取数=0、发放数=0（`--verify` 退出 0 且保管域无待办）。 |

真实领取/发放/结算（初锚签收、A1 批准、正式开轮、冻结胜者齐备之后，经唯一保管入口）：

```
& $py -B $b2 --ledger $db --anchor $ba --custodian-dir $cust --host-label $host `
    --anchor-claim --data-root <研究库根> --round-id <已开启轮次> `
    --claim-custodian <保管方> --frozen-ref <冻结卡/规格引用> [--purpose …]
& $py -B $b2 --ledger $db --anchor $ba --custodian-dir $cust --host-label $host `
    --anchor-release --claim-id <凭证号> --release-ref <一次性书面放行编号> --round-id <轮次>
& $py -B $b2 --ledger $db --anchor $ba --custodian-dir $cust --host-label $host `
    --anchor-finish --claim-id <凭证号> --final-status revealed|failed --round-id <轮次>
每次动作后：& $py -B $b2 --ledger $db --verify --anchor $ba --custodian-dir $cust --host-label $host
```

退出码约定：`0` 通过；`1` 损坏/不符/拒绝（含缺表、缺钩子、放行编号已核销、实例凭据不符、截短）；`4` **未决**（保管域有待办、库里已提交而锚未落且待办对得上——恢复只对账和补证）。发放钩子在 `load_holdout()` 内部的 `release_holdout` COMMIT 之后、返回读数之前同步完成发放锚——生产适配器必须经 `mt5quant.research.iterate.claims_actions.make_release_hook` 注册钩子并**先登记待办**再调用 `load_holdout`；未注册钩子时生产适配层直接拒绝发放。

## 5. 已知限制（如实）

1. **未锚后缀**：原台账三条链在 B2 锚定后的合法增长不归本锚管（`--verify` 只核前缀重放 + 整链完整性 + 不倒退）；共享合法前缀、后缀不同的换库由实例凭据（`st_ino`）拦截——就地覆盖且所有受核状态完全相同时，仅据应用快照无法证明曾发生覆写（裁决第 3 节原文照录）。
2. **事件高水位**：初锚记录实测 `events_le`；旧台账锚文件（现 18 组，无 `events≤` 列）的历史口径保留，B2 锚只与自己的 `events_le` 比较。
3. **时间原文**：锚内时间戳取系统时钟 UTC（`datetime.now(timezone.utc).isoformat()`）。"按时刻非递减"只约束**领取行内的记录时间**（`claimed_utc ≤ released_utc ≤ finished_utc`）；锚对象自身的 `utc` 是系统时钟原文，不参与序比较——时钟回拨不会让合法锚被拒。已填记录时间的原文一旦入锚永久固定，同状态改写时间原文也被拒绝（独立评审 2026-12-02 必改 1）。
4. **单行约束**：B2 固定身份终生只准 0 或 1 行写进了核验（行数 >1 即损坏）；若未来裁决允许多身份行，须改 `claims_history.check_step` 并升 `format_version`。
5. **`scripts/` 导入**：`claims_anchor.ledger_anchor_module()` 按仓库布局（`parents[4]/scripts/ledger_anchor.py`）加载 T88 前缀重放；包安装形态（非仓库运行）不可用——本仓库研究代码始终在仓库内运行。
6. **并发**：保管域动作假定唯一保管入口串行执行（待办登记的前一锚头核对会把并发落锚拦下）；两个进程抢领由台账 `UNIQUE(holdout_identity)` + `BEGIN IMMEDIATE` 保证恰一行（演练①）。
7. **本机近似**：本机未装 ruff——`py_compile`（E9）+ AST 近似（F401/F821/F841）对全部改动文件报 0；`from __future__ import annotations` 被近似脚本误报 F401 属口径差（ruff 豁免 `__future__`），`test_iterate_official.py:309` 的类属性赋值同理非 F841。
8. **`sandbox=True` 的调用方**：既有测试与 `b2_rehearse.py` 的沙盒正式库改传显式 `sandbox=True`（它们的懒建表与无钩子发放是沙盒语义）；`scripts/research/b2_iterate.py`（生产迭代命令）保持缺省生产语义——它不触领取路径，`runner` 报告的 `claims()` 在生产要求表已建。

## 6. 需要主会话/裁决注意的两点

1. **两组"不可变字段"要分清（独立评审 2026-12-02 必改 2 后的口径）**：裁决"题列八个不可变字段逐字节相同"指的是**领取行的八个基础列**（`claim_id`、`holdout_identity`、`content_sha256`、`round_id`、`purpose`、`custodian`、`frozen_ref`、`claimed_utc`），分别落在两处比对——历史行级 `claims_history.check_step`（`DDL_COLUMNS[:8]` 循环；同状态下的已填时间原文固定也在 `_check_transition`）与现状侧 `claims_verify._check_state_ahead`（同样 `DDL_COLUMNS[:8]`）。**另有一组九项"锚身份凭据"**（`claims_history.IMMUTABLE_FIELDS`：格式版本、host/path 标签、st_dev、st_ino、两个 PRAGMA、源 DDL SHA、实际 schema SQL SHA）——这是本实现从严加的"相邻锚之间锚身份不得变"，不是裁决所指的那八个；后人不得按本文档把行级比对放宽成九项，也不得把身份凭据误当行级八字段。
2. **`--verify` 未决的退出码**：裁决只说"普通核验报未决"；本实现给未决单列退出码 4（1 仍留给损坏），便于恢复脚本分流。若要求未决并入 1，改 `scripts/research/b2_claims_anchor.py` 的 `E_PENDING` 即可。
