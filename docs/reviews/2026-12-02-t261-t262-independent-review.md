# T261 + T262 独立代码评审（D118 路径）——B2 成本身义第二批（reserve 前强校验、两路径拒零、复用帧口径）

- 分支 `t261-b2-cost-identity`，评审顶 `8b77036`（= 实现顶 `d3408af` + 合并 main `974c52c`）；父版（被测基线）`fee96e1`；线性四点 `57b806c` → `a227e8c` → `717f663` → `d3408af`。
- 评审时间：2026-12-02T18:14Z 起、2026-12-02T21:56Z 止（`date -u`；其中 19:50–21:36Z 为评审环境 API 中断暂停——暂停期间无任何写入与状态变化，恢复后重核 HEAD 与 `git status --porcelain` 均未变）。
- 评审人：独立代码评审（D62：未参与实现）。只回答：实现者是否按 2026-12-02 codex 裁决（`docs/reviews/2026-12-02-hline-check-codex-ruling.md`「二、T257 的八条建议」①⑤⑥与「真实 2017 起库的适用性」一行）闭合 T261（①⑤、删 xfail、3a①②）与 T262（⑥、适用性标注），且未引入新缺陷、未改变不该变的行为；代码评审能否签出。
- 方法：全部对抗探针与红档重放跑在 `git archive 8b77036` / `git archive fee96e1` 的 `<TEMP>` 副本上（评审后已删除自己的临时目录）；工作树除本记录文件及其提交外零写入（评审前后 `git status --porcelain` 均空）；pytest 全部经互斥包装 `pytest_one.py` 前台串行、`-p no:cacheprovider`、一次一份。基线核对：`git diff --name-status main HEAD` 只含 8 个预期文件（`scripts/bt.py`、`b2_entry.py`、`spread_input.py`、`tests/test_b2_cost_assembly.py`、新增 `tests/test_b2_cost_identity.py`、`tests/test_iterate_cards_b2.py`、说明文档、父版红档）——候选、卡、`config/gates.toml`、`config/sessions.toml`、T247 签认记录、R247 历史证据、U15 操作单零改动。

## 一句话结论

**签出（可合并）。** 裁决 ①⑤⑥ 与 3a①②、删 xfail、适用性标注七项全部按裁决闭合，并经评审人自设计的 12 个判别反例形态 + 7 个正例/边界形态 + 6 个证据场景（脚本级 83 条 check，全部 PASS）验证；父版红档属实（全量重放 12 failed/14 passed 同数同名，11 条判别红首失败断言逐一吻合）；合并态回归 856 passed 4 skipped 0 failed；说明文档「未做/争议五点」逐条裁定均为非阻断且申报属实；T217 钉死五文件与 main 逐字节相同；未发现新缺陷、未发现越界改动。**无阻断项。**

## 逐项对抗性重跑表

每项均为评审人自设计（非照抄钉测）。判别 = 验证「父版放行 → 本版拒绝/本版行为正确」；正例 = 合法输入放行/复用成立；证据 = 接线、顺序、现状、不回退证明。

| 裁决项 | 判别反例（要点） | 正例 / 边界 | 证据 | 结果 |
|---|---|---|---|---|
| ① reserve 前强校验 | 换一份**自洽**快照冒充冻结件（全表统计 ×2.0、model_sha256 重算、水位不动——不同于实现者 ×1.5 的自设计形态）→ `[B2 成本身份]` 硬拒绝：rc=1、占位 1 不变（同 reservation_id）、runs/gates 零新增、无「新建占位」；复用路径 `--costs zero` → 拒零零写入（T247「runs 列=编排器成本、metrics=zero-v0」形态不可复得）；复用路径 + 通用 auto（去掉 `--b2`）→ 拒绝、零写入（合成根经父版既有 fail-closed 守卫；真实库上由三处相等校验拒——源码 `cmd_gate` 复用段） | 2019 库复用正例：沿用原 reservation_id、1→1；**三处相等**：编排器 `identity["cost"]` == gate `runs.cost_model_version` == metrics 执行串（逐字比对）；runs `data_sha256` == 编排器身份的 data_sha256 | Ask 腿逐笔复算证明：自设计**非均匀模型**（入桶 NY 8 时 p90=4e-5、错桶 NY 10 时 p90=8e-5）下把多头成交改成按错桶计价 → 逐笔复算拒绝（「实扣 ≠ 装配复算」）；清零/篡改金额拒、空表不核（同判据复核）；断言在 `record_run` 之前（源码位核对）；仅加双列不算闭合——本实现是硬拒绝 + 三处相等钉死，非双列 | 5 反例 check + 正例/证据全过 |
| ⑤ 两路径拒 `--costs zero` | 显式 `--b2 --costs zero`（非复用）→ rc=1「[B2 拒零]」、零占位/零运行/零关卡；复用路径（无 `--b2`、台账有编排器占位）`--costs zero` → rc=1、占位不变、runs/gates 零新增、既不沿用也不新建 | — | 通用形态不受封：无 `--b2`、无编排器行的 gate `--costs zero` 照常运行写 `zero-v0`（`ZeroCosts` 类未改——`run_backtest.py` 在 fee96e1 与 8b77036 逐字节相同）；合法 B2 禁入并集：薄桶 3 ∪ 缺桶 17 在**装配层**进 `forbidden_hours_ny`（`entry_policy_for` 消费 B2 有效模型），sessions 窗 [16:55, 18:00) NY 边界逐点（16:54 放 / 16:55 拒 / 17:59 拒 / 18:00 放——终点排他），M5 同根行情端到端 55 笔：并集内不开仓、并集外开仓含 16 时与 18:00 整点 | 过 |
| 删 xfail | — | `test_mainline_zero_costs_should_keep_thin_hour_entry_ban` 真过（批 A 61 过内；断言保持原样、未被改松；六个文件已无任何 xfail 标记——父版同文件含 2 处 `xfail(strict=True)`） | 父版 `--runxfail` 真红复现：`1 failed, 7 passed`、`assert (3 in frozenset())` | 过 |
| 3a① 负 p90 拒装 | 有效桶（21 时，210 天覆盖）p90 = −1e-9 → `assemble_b2_costs` 与编排器 `build_costs` 同拒（报文含「负」）；预筛（`--b2-freeze`）端到端 rc=1、无预筛 JSON、台账零行（负值与小时均不同于实现者用例） | 单个有效桶 p90 = 0（其余正）放行；p90 = 1e-13 放行（按价缩放后可复算）；**薄桶负 p90 不阻**（薄桶已被 `effective_model` 剔除、不在判据——thin=[3] 实测，装配放行） | ⑧ 不回退：全部有效桶 p90 = 0 仍拒装（恰零判据与负值判据在同一函数、先负后零） | 过 |
| 3a② 显式非零成本参数 | gate `--b2 --commission 3.25` → rc=1、报文「不接受显式非零成本参数」、runs/gates/trial_reservations 三处零写入；预筛 `--commission 2.5` → rc=1、零写入；screen `--b2 --commission 1.5` → rc=1、零 runs（三处接线均验） | gate 显式 `--commission 0` 照常入账（runs=1、无拒报文）——显式 0 与缺省同口径 | 无 `--b2` 的 gate `--commission 5.0` 不触发 B2 报文（3a② 只在 `--b2`/`--b2-freeze` 分支接线；custom 根上唯一拒绝是父版既有 fail-closed 守卫「无 tick 库却存在点差缓存」，两提交同文、与佣金无关）——通用轮次不受影响 | 过 |
| ⑥ 复用核对帧口径 | 改合格窗内一根价格（开发段最后一根 close +1.0）→ 「身份不一致」+「新建占位」、旧 trial_key 原样、占位 1→2；改一处有效缺口（meta known_gaps 合格窗内加段）→ 同拒；改实际截止点（移除开发段最后一根 bar、meta.rows 同步）→ 同拒 | 2019 库 1→1 且换 `--end 2021-06-15` 仍沿用原占位；**稀疏前缀库（2014–2016 日线级）上复用成立**——gate runs 行 `data_first` = 2017-01-02（资格起点帧，非 2014）、`data_last` = 2023-10-23T23:00:00（开发视图末根，**非** --end 截断帧） | 执行帧真切换（不是只改提示、也不是只切哈希帧）：`bars = _b2_reuse["bars"]` 在回测之前（源码位核对），`--end 2021-06-15` 下 gate 实际跑满开发视图——运行时覆盖「实际年数 7.455054」、runs 首末时间与编排器帧一致；真正的编排器七名额 7→7 与三处相等实例由 `test_b2_reuse_sparse_prefix_library_7_to_7` + 批 B 承载 | 过 |
| 适用性标注 | — | — | T241 引文逐字核：`b2-dev-view-freeze-2026-12-01.md` A-0 行「物理窗 [2017-01-01, 2023-10-24) / 有效 H1 起点 2017-03-01 / 过渡起点 2017-02-27」、`b2-exposure-disclosure-2026-11-30.md`「39,378 根、v2:69511fc2ed5b…」；说明文档 §7 把 **T241 有效 H1 起点（数据事实）**与 **`qualified_start` 按年规则（代码规则，真实库开发视图上预期恒等映射）**分别标明、不混用；已实测（稀疏前缀 7→7、2019 库 1→1、三反向检出）与留 U15 到件后实测（真实库复用是否成立、D67 库 A SHA 对比、真实 qualified_start 复核）分列；明写「误拒会占用预算并改变 u」、未下「SHA 必同/必异」结论 | 过 |

**探针计数口径**：脚本级 check 共 83 条（复用/帧 58、负 p90 10、显式成本参数 15），全部 PASS（其中两处 FAIL 为评审探针自身笔误——时间串格式、错桶序号——修正后重跑全过，与实现无关）。分列：判别反例形态 12（×2.0 自洽快照、复用+zero、复用+通用 auto、改合格窗价格、改缺口、改截止、有效桶负 p90 装配层、负 p90 预筛零写入、全零 p90 仍拒〔⑧ 回归钉〕、gate 佣金 3.25、预筛佣金 2.5、screen 佣金 1.5）；合法正例/边界形态 7（2019 库复用正例、稀疏库换 --end 帧同切、单桶 p90=0、p90=1e-13、薄桶负 p90 不阻、gate 显式佣金 0、并集外合法小时开仓）；证据场景 6（通用 zero 照常 `zero-v0`、并集逐点+M5 端到端、Ask 腿错桶错价拒+空表不核、非 B2 不接 3a② 且父版守卫同状、三处相等实例、运行时覆盖 7.455054 年）。每项满足并超出「两反例 + 一正例」下限。

## 争议五点裁定（说明文档 §9「未做与可能有争议的点」）

1. **screen 未封 `--b2 --costs zero`——裁定：非阻断。** 裁决⑤验收对象写明是「**正式 B2 gate** 在复用、非复用两条路径都拒」；screen 的 B2 分支只在 `--costs auto` 下走 B2 装配（源码位核对），`--costs zero` 落通用 `ZeroCosts` 路径、不宣称任何 B2 语义（既有通用零语义，非本批引入）；正式 gate 两路径拒零后，该形态产生的行无法被正式 gate 复用。实现者如实申报并给出一行增量方案；若 A1 认为应同封，属行为收紧另案。
2. **非复用 B2 gate 的执行帧未切开发视图——裁定：非阻断。** 裁决⑥的对象是**复用核对**的帧口径（编排器 vs gate 复用成立时）；其反向检出条款明示身份不一致时「按现有规则走新占位」。非复用路径按 gate 装载帧运行与记账是父版既有语义（`--end` 是 gate 的显式截止参数）；复用成立时本批已把执行帧、data SHA、首末时间全部切到编排器帧（探针实证）。若要求一切 B2 gate 都按开发视图装载，属行为收紧需另案。
3. **「通用 auto + 复用路径」未构造端到端用例——裁定：非阻断。** 显式滑点已由 T260-③ 拒（本批新文件里有 wrong-slippage 零写入钉测）、显式佣金已由 3a② 拒；通用 auto 的装配串（slip=0.1）与编排器身份串（slip=0.0）必不等，复用成立判定后的三处相等校验（源码 `cmd_gate` 复用段）必拒。评审在合成根实测该形态被拒（经父版既有 fail-closed 守卫、零写入）；equality-reject 路径仅在真实研究库可达——机制在、方向 fail-closed，与实现者申报一致，缺端到端用例不构成缺陷。
4. **⑥ 验收用 `G0`——裁定：非阻断。** 复用判定发生在任何关卡计算与 `record_run` 之前（源码位核对）；全形态 `G0,G3,V3` + 双 N 530/308 + 重放一致由 `tests/test_iterate_cards_b2.py::test_sealed_card_reuses_orchestrator_reservation_and_formal_v3_double_n` 在成本形态适配（`--costs zero` → `--b2 --costs auto`）后继续承载（批 B 12 过内含它）。
5. **`_trial_key` 参数选择段 `dsha` 在复用成立时仍用 gate 帧——裁定：非阻断。** 复用成立时 `_gate_tk` 直接沿用编排器 `trial_key`（源码位核对），`dsha` 不进占位键；参数选择段的 `dsha` 只在非 single_spec 卡的选择键里用，B2 七卡全是 single_spec（恒等采用）。未来若出 B2 网格卡需另行对齐——实现者已如实申报。

**附加核查（受保护语义）**：对**历史**台账或 R247 历史证据的回写——无（`git diff --name-status main HEAD` 只含 8 个预期文件；cards_b2 适配只改 argv 与一条断言，注释明示「R247 历史证据文档不回写」）；通用轮次成本装配行为改变——无（`ZeroCosts` 类与 `run_backtest.py` 两提交同字节、通用 `--spread-fraction` 缺省 0.1 分支未动、非 B2 路径无新检查）。

## 红档抽查

- 红档 `docs/reviews/probes/2026-12-02-t261-t262-parent-red.txt`：宣称 `--runxfail` 1 failed/7 passed + 全量 12 failed/14 passed（26 条 = identity 16 + assembly 10，逐条首失败断言）。
- **全量重放**：fee96e1 代码 + 8b77036 的 `tests/test_b2_cost_identity.py`、`tests/test_b2_cost_assembly.py`（其余文件保持父版原样）在 `<TEMP>` 副本 → **12 failed, 14 passed in 344.04s——与红档同数同名**（重放用最终提交版测试文件；红档采集时工作树测试内容与之相同由同数同名实证）。
- **判别红抽查 11 条**（≥8，覆盖 ①⑤⑥ 与 3a①②），逐一核首失败断言，全部与红档一致：
  1. `TestT261NegativeP90::test_negative_valid_bucket_p90_refuses_assembly` → `Failed: DID NOT RAISE SpreadInputError`（3a①）
  2. `TestT261NegativeP90::test_negative_p90_prescreen_rejects_with_zero_writes` → `assert 2 == 1`（3a①：父版照常写 JSON+台账）
  3. `TestT261ExplicitCostParams::test_b2_gate_explicit_commission_rejected` → `assert 0 == 1`（3a②：父版照常写 runs）
  4. `TestT261ExplicitCostParams::test_b2_prescreen_explicit_commission_rejected` → `assert 2 == 1`（3a②）
  5. `TestT261AskLegProof::test_ask_leg_proof_passes_on_real_fills` → `ImportError: cannot import name 'assert_ask_leg_spread_charged'`（①：能力缺失型）
  6. `TestT261ReusePath::test_b2_reuse_path_rejects_costs_zero_before_reserve` → `assert 0 == 1`（⑤复用：父版沿用占位真跑零成本）
  7. `TestT261ReusePath::test_b2_reuse_wrong_snapshot_rejected_before_reserve` → `assert 0 == 1`（①：父版退回新占位继续跑并写行）
  8. `TestT262ReuseFrame::test_b2_reuse_sparse_prefix_library_7_to_7` → `assert '沿用编排器占位' in out`，父版实际输出「B2 跨入口身份不一致」——**稀疏前缀库被帧口径误拒的现状复现**（⑥）
  9. `TestT262ReuseFrame::test_b2_reuse_2019_library_frame_is_dev_view_end_independent` → `assert '沿用编排器占位' in out2`（⑥：父版换 `--end` 即误拒）
  10. `tests/test_b2_cost_assembly.py::test_b2_gate_rejects_costs_zero_formal_entry` → `assert 0 == 1`（⑤非复用：父版输出「G0 ✓ 通过」真跑零成本）
  11. xfail 真红（父版测试文件 `--runxfail`）：`1 failed, 7 passed in 3.43s`、`assert (3 in frozenset())`
- 定性：**非收集错误、非夹具错**（26 条全部收集成功、各跑到断言/导入点）；新面用例（新函数）呈能力缺失型红、既有面呈真实行为红（零成本 G0 通过、稀疏库帧误拒），与红档自述一致、无夸大。父版绿对照组（wrong-slippage 钉测、显式 0 佣金、三条反向检出——fail-safe 方向）在全量重放的 14 passed 内，与红档一致。
- 采集事故段（红档 §三：第一次 16f/10p 因并发编辑与夹具错作废重采）与重采读数自洽，本评审重放支持重采结论。

## 测试计数与用时（互斥包装、前台串行、`-p no:cacheprovider`；工作树 = 分支顶 `8b77036`）

| 批 | 文件 | 结果 | 用时 |
|---|---|---|---|
| A 本批四文件 | test_b2_cost_identity / test_b2_cost_assembly / test_b2_entry_costs / test_b2_cost_gates | **61 passed** | 339.45s（5:39） |
| B | test_iterate_cards_b2 | **12 passed** | 526.53s（8:46） |
| C | test_iterate_round1 | **65 passed** | 747.51s（12:27） |
| D 守卫三件 | test_t209_terminal_guard / test_t217_static_gate / test_repo_hygiene | **80 passed, 3 skipped** | 32.34s |
| E1 D125 其余 | test_iterate_spread_input / test_iterate_evaluator / test_build_cost_model / test_run_backtest_script / test_calibrate_costs / test_costs_audit / test_costs_swap / test_validation_events / test_t83_swap_basis / test_h_readonly_precheck / test_export_research_store / test_research_bt_script | **374 passed, 1 skipped** | 258.21s（4:18） |
| E2 D125 其余 | test_iterate_walkforward / test_mt5live_paper / test_p10_cross_line / test_prob_bt_fit / test_prob_calibration / test_prob_p1_cli / test_t73b_walkforward | **164 passed** | 480.95s（8:00） |
| 红放（副本） | fee96e1 代码 × 本批红测两文件 | 12 failed, 14 passed（= 父版红） | 344.04s |

合计（批 A–E）：**856 passed, 4 skipped, 0 failed**。计数注：批 D 实测 80+3 高于实现者报的 49+3——+31 全部来自合并 main（`974c52c`）带入的 `tests/test_t217_static_gate.py` F401 本地回退守卫（该文件 +316 行；8b77036 三个守卫文件与 main 逐字节相同，`git diff main 8b77036` 为空），实现者的读数在预合并态 `d3408af` 实测，两边均零失败，非计数错误。

**D125 grep 清单**（`rg -l -F -- '<函数名>' tests/`，对 `git diff fee96e1 d3408af -- scripts/ src/` 的被改/新增函数名）：`assert_ask_leg_spread_charged` → identity（批 A）；`cmd_candidate_check` → t73b_walkforward（E2）；`cmd_gate` → p10_cross_line、prob_bt_fit（E2）；`_require_nonzero_effective_p90`、`_b2_reuse_identity`、`_b2_reject_explicit_nonzero_costs`、`B2CostIdentityMismatch`、`cmd_screen` 零直接命中（私有助手/经 `bt main(["screen"…])` 间接覆盖）——补消费者超集 grep（`effective_model` / `assemble_b2_costs` / `entry_policy_for` / `build_costs` / `load_spread_model`）得并集 **26 个测试文件**，全部入批 A/B/C/D/E1/E2 跑齐、零失败。

## 哈希表（`git show 8b77036:<路径>` 原始字节 SHA-256；blob 取 `git ls-tree 8b77036`）

| 路径 | SHA-256 | blob |
|---|---|---|
| scripts/bt.py | `53bf8c32a12504bebe16c696f2f24b9d88d6de0ab9f052fa3c0c423e142e619b` | `8554f9d27d29` |
| src/mt5quant/research/iterate/b2_entry.py | `01ea40fa96f4a48c4c4917826a263c3e9e8bb4379fa39264ba2349957f7a2a04` | `76f055cb9a39` |
| src/mt5quant/research/iterate/spread_input.py | `ab6f63a743ed6c0b8523a69be5194848d29a8d59fc3f1179fed912c6141ede69` | `d30eb77f18dd` |
| tests/test_b2_cost_assembly.py | `d1677b5734b5dda6fc8b03925d385b356f455d8c7583179b240cd8fe2978ff89` | `a834dc8f7a9d` |
| tests/test_b2_cost_identity.py | `424d48b47f34c89d9dccc8a99940f9713c1163ffd4e670de54bebd87c0edd9a5` | `dc86ea4da671` |
| tests/test_iterate_cards_b2.py | `228db1939e7f94abe31083d1b62fde15c726c206a3dd9764a93bcc21aeddb06c` | `3df80741dd18` |

T217 钉死五文件在 `8b77036` 与 `main` blob 逐字节相同：`strategies/library/prob/level_decision.py` = `ce0b9541c026`、`prob/tables.py` = `892666e477f0`、`prob/decision.py` = `d68326a70b34`、`research/candidates.py` = `861a8b23adbc`、`validation/prob_mode.py` = `49520a8e635d`（与第一批评审记录所载前缀一致）。

**F401 复核**：自写 AST 检查器（模块级 + 逐函数作用域、函数内导入与 `as _` 别名都算、`__future__` 豁免）对六个 .py 在 `8b77036` 的原始字节全量检查 → **零未用导入候选**。T217 守卫（含 F401 本地回退守卫）在批 D 全绿；主会话所称两处 F841 近似误报位于 bt.py 本批未改动区域（diff 未触及），与本批无关。

## 阻断 / 非阻断清单

- **阻断：无。**
- 非阻断（记录在案；均与实现者申报一致）：
  1. screen `--b2 --costs zero` 未拒（争议点 1；裁决文本只要求正式 gate；若 A1 要求同封属一行增量、另案）。
  2. 非复用 B2 gate 的执行帧未切开发视图（争议点 2；父版既有语义、裁决⑥反向检出条款明示按现有规则走新占位）。
  3. 「通用 auto + 复用路径」无端到端用例（争议点 3；三处相等校验在、方向 fail-closed，真实研究库上才可达）。
  4. 守卫三件计数口径差（实现者 49+3 预合并态 vs 本评审 80+3 合并态；+31 来自 main 的 T217 F401 守卫扩展，两边零失败）。
  5. （方法留痕，非代码问题）归档副本无 `.git`，D23 策略指纹守卫会拒一切端到端 gate——本评审给两个探针副本各建 scratch git（内联身份提交、不改任何 git 配置、工作树不动）后探针/红放才可达真实行为路径；红放与红档同数同名证明该做法未改变被测行为。

## 执行过的命令（评审侧）

- 基线核对：`git rev-parse`/`git status --porcelain`（评审开始、API 中断恢复后、记录写入前共 5 次，均 `8b77036` + 空）、`git log --stat fee96e1..d3408af`、`git diff --name-status main HEAD`、`git diff fee96e1 d3408af -- <逐文件>`、`git show fee96e1:<路径>`（守卫同文性与父版接线核对）。
- 副本与探针：`git archive 8b77036 | tar -x`、`git archive fee96e1 | tar -x` 至 `<TEMP>/t261_review/{new,par,redrun}`；红放目录 = par 代码 + 8b77036 两个红测文件；评审探针 7 个 Python 脚本（复用/帧 11 场景、负 p90 5 场景、显式成本参数 6 场景、F401 AST 检查器）全部在副本上执行，夹具借用被测批次测试文件的 T247/T260 形态（`_fx`/`_seed_orchestrator_identity`/`_prescreen_root` 等），断言与场景为评审人自设计。
- pytest（互斥包装、前台、串行）：批 A–E 如上表；红放三跑（全量、抽查 7 条 `--tb=short`、抽查 3 条 `--tb=short`）；xfail 真红一跑（par + `--runxfail`）。批 C 超工具前台时限被转后台，按指示不干预令其自然结束（12:27）。
- 只读查询：`rg -l -F` 14 次（D125 清单）；`grep`/`sed` 读裁决、说明文档、红档、T241 冻结文档、引擎与装配源码；`git ls-tree`/`git rev-parse`（哈希表与钉死五文件）；`date -u`。
- 收尾：删除本评审的全部临时目录（`<TEMP>/t261_review`）——探针副本、红放目录、scratch git 均在其中；工作树内只新增本记录文件并提交。

## 边界自查

工作树唯一写入＝本记录文件及其提交（评审前后 `git status --porcelain` 均空）；未改任何代码或测试、未改 T217 钉死五文件、候选、卡、`config/gates.toml`、`config/sessions.toml`；全部合成输入（临时目录合成库/缓存/台账）；未读真实 tick、行情、锁箱、留出段、生产台账；未访问生产根；未连终端；未 `import MetaTrader5`；未运行 `download_ticks.py`；未联网；未 `pip install`；未结束任何非本人直接子进程（D124，无 TaskStop 使用；后台两段为工具自动转入、自然结束）；pytest 只经互斥包装前台串行（D125，等锁未绕过）；未推送、未合并（除已由实现者完成的 `8b77036` 合并外无新合并）、未改 git 配置（scratch git 用内联 `-c` 身份、位于 `<TEMP>` 副本内）；仓库文件无本机绝对路径、账号、服务器名。
