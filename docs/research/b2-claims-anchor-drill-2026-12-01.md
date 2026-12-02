# T243-a 沙盒六类演练记录：B2 领取表的库外锚（2026-12-01 UTC，`date -u`）

- **执行人**：T243-a 实现者（子代理）；**环境**：Windows + Git Bash，仓库 `t243a-claims-anchor` 分支（自 main `0a31691`），venv Python 3.12.10 / SQLite 3.49.1。
- **范围**：全部在系统临时目录自建的沙盒（合成研究库 + 临时 SQLite 台账 + 保管域临时目录）；**不碰生产库、不读真实行情、不建生产表**。生产正式台账 `data/research/ledger.sqlite` 未以任何模式打开。
- **工具**：`scripts/research/b2_claims_anchor.py`（T243-a 新增 CLI）+ `scripts/ledger_anchor.py`（只调用）+ 生产适配层 `OfficialTrialLedger`（T243-a 后语义）。演练驱动与辅助进程脚本放在仓库外临时目录（不入库）；入库的是本记录。
- **判定**：退出码 `0`=通过，`1`=拒绝/损坏，`4`=未决（保管域有待办、库里已提交而锚未落且待办对得上）。**每类故障点记录：命令形态、退出码、领取行数、实际读数次数。**
- **结果总览**：六类全部通过；各沙盒建表/复核/初锚的公共前缀（`--create-empty`/`--check-empty`/`--init`）每类均退出 0（共 47+8 条 CLI 命令，非 0/1/4 退出码 0 条）。

## 公共前缀（每个沙盒）

| 命令形态 | 退出码 | 说明 |
| --- | --- | --- |
| `$b2 --ledger <沙盒库> --create-empty --backup <pre> --host-label sandbox-drill --path-label sandbox/research/ledger.sqlite` | 0 | 备份镜像 SHA + `<pre>.pre.json`；事务内建空表 |
| `$b2 --ledger … --check-empty --pre <pre>.pre.json --host-label …` | 0 | 表存在、COUNT=0、11 列两键、目录 SQL=`:memory:` 参考、空摘要、三链/PRAGMA/实例凭据与建表前同 |
| `$b2 --ledger … --init --ledger-anchor <la> --anchor <ba> --custodian-dir <cust> --ledger-anchor-label sandbox/docs/ops/ledger-anchors.md --anchor-label sandbox/docs/ops/b2-holdout-claims.md` | 0 | 初锚 seq=0/前驱全零/空摘要；引用台账锚组尾哈希；`>` 注记已追加 |
| `$b2 --ledger … --verify --anchor <ba> --custodian-dir <cust> --host-label …` | 0 | 历史/现状/三链/实例凭据全过 |

## ① 两个独立进程同步抢同一身份，再持同一凭证抢读

子进程 A/B 同时等 `go` 文件后并发：A1/A2 = `OfficialTrialLedger(sandbox=True).claim_holdout(同一身份)`；B1/B2 = `data.load_holdout(同一凭证)`。

| 断言 | 结果 |
| --- | --- |
| 抢领：恰 1 成功、1 拒绝 | ✓ 拒绝方 `HoldoutAlreadyClaimedError: 这段留出段已被领取过（整项研究只能用一次；失败也计用）` |
| 领取行数 | **1** |
| 抢读：恰 1 个进程读到、1 个被拒 | ✓ 拒绝方 `HoldoutAccessError`（UPDATE … WHERE status='claimed' rowcount≠1） |
| 实际读数次数 | **1**（读到 11799 行留出段合成行）；状态=released |

## ② 删除已锚行、整表缺失 → 均拒绝

| 故障点 | 命令形态 | 退出码 | 领取行数 | 读数次数 |
| --- | --- | --- | --- | --- |
| 删除已锚行（claim 锚定后 `DELETE FROM b2_holdout_claims`） | `$b2 … --verify --anchor <ba> --custodian-dir <cust>` | **1**（`已锚行被删`） | 0 | 0 |
| 整表缺失（`DROP TABLE b2_holdout_claims`） | `$b2 … --verify --anchor <ba>` | **1**（`表不存在（表缺失单独报错——不是空表）`） | —（无表） | 0 |

## ③ 已发放后退回空表副本、released 退回 claimed → 均拒绝

| 故障点 | 命令形态 | 退出码 | 领取行数 | 读数次数 |
| --- | --- | --- | --- | --- |
| released 锚定后，同一路径换入**空表副本**（新文件对象） | `$b2 … --verify --anchor <ba> --custodian-dir <cust>` | **1**（2 处：已锚行被删 + 实例凭据 st_ino 不符） | 0 | 0 |
| 同一文件对象上把 released 篡改回 claimed（`released_utc` 置 NULL） | `$b2 … --verify --anchor <ba> --custodian-dir <cust>` | **1**（状态超出合法路径：released → claimed） | 1 | 0 |

## ④ 同一路径分别换入异前缀库、同前缀克隆 → 按裁决第 3 节分别验出

| 故障点 | 命令形态 | 退出码 | 拦截点 |
| --- | --- | --- | --- |
| 换入**异前缀库**（已锚领取行内容被改、行数不变） | `$b2 … --verify --anchor <ba>` | **1** | 现状核验：与锚相比基础列 purpose 被改 + 实例凭据 st_ino 不符 |
| 换入**同前缀克隆**（共享合法前缀 + 未锚 run 后缀不同） | `$b2 … --verify --anchor <ba>` | **1** | **链核验放行**（前缀重放相符、增长合法）；**实例凭据拒绝**（`实例凭据不符：st_ino（同路径换入新的文件对象）`）——裁决第 3 节"仅凭三条链的行数和链头不能识别所有内容不同的台账"的互补实证 |

## ⑤ 三处中断（子进程在指定位点 `os._exit(9)` 自退），重启后核实际读数次数与未决回执

| 中断点 | 子进程形态 | 重启后 `--verify` | 恢复命令 | 恢复后 `--verify` | 领取行数 | 实际读数次数 |
| --- | --- | --- | --- | --- | --- | --- |
| ⑤a `claimed` 未发放（发放待办已登记、动作未执行） | register(release) 后自退 rc=9 | **4**（未决 1 项：`op-drill-pend`） | `$b2 … --anchor-release --claim-id <cid> --release-ref RR-5A --round-id …` → 0（续办执行发放并落锚） | **0** | 1 | **0**（读数在发放之后，未发生） |
| ⑤b 数据库已提交但尚未写锚（领取已提交、bind 已写、锚未落） | register(claim)+claim_holdout+bind 后自退 rc=9；领取行数=1 | **4**（未决 2 项；`新增行未锚定…有未决领取待办对上这次差异——补证/续办`） | `$b2 … --anchor-claim …` → 0（`中断续办：对账+补证`，补锚不重领） | **0**（seq1 落在续办） | 1 | **0**（领取不读数，未发放） |
| ⑤c `released` 已提交但尚未读数（发放锚已由钩子落好） | register(release)+钩子落锚后自退 rc=9 | **0**（无未决：confirm 已写） | 重读尝试：`load_holdout` → `HoldoutAccessError: …是 released——数据已发放`，拒绝 ✓ | 0 不变 | 1 | **0**；未决回执=0 |
| ⑤c2 released 已提交但钩子中断（锚未落） | register(release)+sandbox 直发（无钩子）后自退 rc=9；领取行数=1 | **4**（未决 2 项，待办解释 released-未锚差异） | `$b2 … --anchor-release --release-ref RR-5C2` → 0（`中断续办：对账+补证`） | **0** | 1 | **0**（续办只补锚不补读） |

## ⑥ 发放后读失败并结算 `failed` → 重领、重读、改终态均拒绝

发放走唯一生产路径：独立子进程 register(release) → `OfficialTrialLedger(on_released=make_release_hook)` → `load_holdout()` 内部 `release_holdout`（钩子同步落发放锚）→ 读留出段。事先把合成库 `meta.rows` 改成 ≠ parquet 页脚（撕裂快照）。

| 步骤 | 命令形态 | 退出码 | 领取行数 | 实际读数次数 |
| --- | --- | --- | --- | --- |
| 发放+读失败 | 子进程 `dread_load`（见上）；发放锚 seq2 由钩子落 | —（子进程返回 JSON） | 1 | **0**（`StoreConsistencyError: parquet 页脚 54948 行 ≠ meta.rows 54955——撕裂快照或半截文件`，一致性断言拒绝返回；状态=released） |
| 结算 failed | `$b2 … --anchor-finish --claim-id <cid> --final-status failed --round-id …` | **0**（seq3 落锚） | 1（失败也保留原行） | 0 |
| 复核 | `$b2 … --verify --anchor <ba> --custodian-dir <cust>` | **0** | 1 | 0 |
| 重领 | `$b2 … --anchor-claim …` | **1**（`该固定身份已有锚定领取（状态 failed）——B2 终生只准 0 或 1 行，重领拒绝`） | 1 | 0 |
| 重读 | `load_holdout` 子进程 | — | 1 | **0**（`HoldoutAccessError: …是 failed——数据已发放或已结算，不能再读`） |
| 改终态 | `$b2 … --anchor-finish --final-status revealed` | **1**（`在最新锚里不是 released——无可锚定的结算差异`） | 1 | 0 |

## 覆盖边界（如实）

- 演练的"生产路径"发生在沙盒正式库（临时 SQLite + 已登记轮次）上；真实生产 0–5 步（含停写窗口、送签）由主会话执行。
- ①的抢发是两个 `claim_holdout` 进程级并发；同一进程内两连接的时序用例已在 `tests/test_iterate_official.py`（现 `sandbox=True`）覆盖。
- ④的"同前缀克隆"以合法未锚后缀构造（追加 run）；byte 级相同的克隆同样被实例凭据拒绝（单元测试 `test_instance_identity_rejects_replaced_or_mislabeled`）。
- ⑤的三处中断用 `os._exit(9)` 自退模拟"进程消失"；未模拟断电/磁盘级损坏（SQLite 页级完整性归 SQLite 与台账自身链核验）。
- 单元层（25 条，`tests/test_iterate_claims_anchor.py`）覆盖演练之外的规格点：规范化摘要口径、二次初始化幂等收编（退出 0 报"均已存在"；多条/残缺/异注记才拒绝），跳步/删行/终态互换/残缺/截短/换头的每一类历史拒绝、未锚定新行与状态多走一步、表不存在、缺表即停（生产模式五个入口）、钩子缺失拒绝发放、钩子在 COMMIT 后读数前、一次性放行编号核销、撤销只对未执行待办、CLI 退出码。
