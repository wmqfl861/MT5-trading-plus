# T259 + T260 独立代码评审（D118 路径）——B2 成本装配修正第一批

- 分支 `t259-b2-cost-gates-m`，评审顶 `a042657`（= 实现顶 `bf9291f` + 合并 main `975af86`）；父版（被测基线）`2a79eaf`。
- 评审时间：2026-12-02T14:00–15:05Z（`date -u` 起讫；末次核对 15:04:59Z）。
- 评审人：独立代码评审（不替 codex 立规则；只核实现者是否按 2026-12-02 codex 裁决「一、T256 的 G1–G5」与「二、T257 的八条建议」闭合 T259 G2/G3/⑧ 与 T260 ②③④，且未引入新缺陷、未改变不该变的行为）。
- 方法：全部对抗探针跑在 `git archive a042657` / `git archive 2a79eaf` 的 `%TEMP%` 副本上（评审后已删除）；工作树除本记录文件及其提交外零写入（评审前后 `git status --porcelain` 均空）；pytest 全部经互斥包装 `pytest_one.py` 前台串行、`-p no:cacheprovider`。

## 一句话结论

**签出（可合并）。** T259 G2/G3/⑧ 与 T260 ②③④ 六项全部按裁决闭合、并经评审人独立设计的反例验证（探针脚本级 51 条 check：50 过，1 条为范围外观察而非本批缺陷）；父版红档属实（43 条 36 失败/7 过在副本原样复现，抽样 9 条首失败断言逐一吻合）；回归与守卫零失败（683 过 1 xfail 4 跳）；两条 `xfail(strict=True)` 去向符合裁决（薄桶平仓→删钉真过，零成本禁入→保留归 T261）；§9 三项争议均裁定非阻断。**无阻断项。**

## 逐项对抗性重跑表

每项均为评审人自设计（非照抄钉测）；探针 7 个脚本在副本执行，每条断言输出 PASS/FAIL。判别=验证「父版放行→本版拒绝/本版行为正确」的反例；正例=合法输入放行；证据=接线/顺序/现状证明。

| 项 | 判别反例（要点） | 正例 | 证据 | 结果 |
|---|---|---|---|---|
| G2 构建器截止门 | `--b2`/`--bound-ms` 拆开各一路（均 rc=1）；恰等上界（末笔=BOUND，预置缓存哨兵字节不动）；差 1 ms 越界（BOUND+1）；2026 越界片（`load_ticks` 换哨兵=被调即炸，仍以水位越界拒、缓存未建）；缺水位（目录在分区缺，哨兵证明未读行）；污染根整根退回（污染品种排首/排尾两种顺序都拒，合格品种无模型无缓存） | 双品种合格根放行并写双品种缓存；last=BOUND−1（末笔补插）放行且水位=BOUND−1 | 「先核全部品种再读行」：三品种根挂桩记录事件序列，首个读行前已发生 4 次 `tick_watermark`（门内 3 次＋读循环首品种 1 次），读行前门对**全部**品种跑完；同一污染根不带两 flag 的通用调用照常建出（通用行为不变） | 10/10 过 |
| G3 预筛上界门 | 恰等上界（冻结记录与该文件自洽仍拒，报「不早于」）；差 1 天越界；界内改水位（RS6 仍自洽）→ 与冻结记录不一致；换另一份自洽快照（重算 model_sha256）→ 拒且报文点名 `spread_model_sha256` 不符；冻结记录 kind/version/品种节缺失三种形态全拒；每次拒绝都核预筛 JSON 字节不动、台账零行 | 合格快照＋冻结记录 → `waiting_data`（rc=2）、预筛 JSON 覆写、台账恰 1 行、版本串内嵌该文件 `spread_input_sha256` 前 16 位（同一份模型的指纹证据） | 通用预筛（无 flag）在恰等上界的库照常签出（上界只限 B2）；现状核：raw `load_candidate` 仍拒 C910 顶层键 `continues_families`（既有现状、非本批引入；bt 经 `_load_candidate_with_lineage` 剥该键后走钉死 `validate_candidate`） | 8/8 过 |
| ⑧ 全零拒装 | 有效桶 p90 全零；只有被剔除薄桶非零（薄 1e-3）；全薄（无一有效小时）；C910 08/08 声明小时零来回（bt 端到端：报「来回成本为零」、零写入、台账零行） | p90=1e-9 放行；p90=1e-12 放行（恰零判据、无 bp 底价）；仅出小时为零、进小时非零 → 较不利侧非零放行 | 判据在 `effective_model` 去薄桶后的**有效桶**上（无有效桶/全零/仅薄桶非零同一判据）；预筛侧在算倍数前拒（装配层 `_require_nonzero_round_trip` 先于 `multiple`） | 7/8 过（负 p90 为范围外观察，见下） |
| ② 共用有效模型与禁入 | 换掉 `runner.assert_spread_only` → B2 装配即炸（非拷贝实现）；换掉 `spread_input.effective_model` → `evaluator.build_costs` 即炸；进 8 合格＋出 3 薄桶 → 「第 6 步」拒、零写入；进 8 合格＋出 17 缺桶 → 同拒；全薄拒装 | 薄桶 3 低于有效最大（自身 4e-5＜6e-5）→ 查询回退 6e-5；自设计载荷薄桶 9e-5＞有效最大 5e-5 → 仍回退 5e-5；禁入集=薄 3∪缺 17、有效 16/18 不禁；引擎端到端空头 Ask 出薄桶（自身 2e-4）记回退 4e-5 | bt `screen`/`gate`/`candidate check` 三处源码均经 `b2_entry.assemble_b2_costs`/`assemble_b2_prescreen` 单一实现（inspect 源码核） | 10/10 过 |
| ③ B2 基准缺省滑点 0 | B2 预筛显式 0.1/0.2/−0.1 → rc=1 报「基准」拒、JSON 字节不动、台账零行；B2 screen 显式 0.1 → 拒、零新增 runs | 显式 0 → 放行（`slip=0.0`）；candidate check/screen/gate 三子命令 argparse 缺省 None；通用回填 0.1（缺省倍数 31.25 钉住）；通用显式 0.2 → 26.7857142857（分项保存、可复算） | 助手函数五态矩阵（None/0/0.1/0.2/−0.1）；台账 `result_json` 分项与预筛 JSON 逐位一致、decimal 复算相等 | 8/8 过 |
| ④ 三零断言与 ×1.5 | 记录级：commission/slippage/swap 各注入非零＋负值＋混合 → 全抓住；装配级：佣金/long swap/short swap/比例/固定滑点/事件小时六注入 → 全抓住；换掉 B2 绑定的 `build_costs` 为带佣金版本 → 装配拒（断言真接线）；gate `summarize` 注入 commission 9.9 → 「[B2 三零]」拒、无 ok=1 的 runs、零 gates 行 | 引擎钉测（先空后多、Ask 腿按**实际纽约小时**记账：宽小时 16 记 7.5e-5、缺桶 17 记回退，三零分项为零）；×1.5（2.2e-4 非零点差、同卡同帧）：base 期望 0.03＞0、×1.5 −0.08＜0、点差总成本比值恰 1.5、真实 `v3_veto_cost_scale`＋`evaluate_v3` → `failed_vetoes == ["cost_scale_x15"]` | gate 三零断言仅在 `--b2 --costs auto` 生效（源码位核；零路径归 T261） | 7/7 过 |
| 预筛倍数复算 | — | 37.5（08/08，4e-5）/ 25（16/16，6e-5）/ 31.25（通用缺省 4.8e-5）：用 decimal 按 JSON/台账保存的 `spread_round_trip`＋`slippage_entry`＋`slippage_exit`＋`commission`＋`overnight` 复算 `0.0015/round_trip`，与保存的 `multiple` 全部吻合 | 另核通用显式 0.2 → 5.6e-5 → 26.785714…（=0.0015/(4e-5×1.4)）；37.5/25/31.25 三条均在台账 `candidate_checks.result_json` 里同样可复算 | 全部吻合 |

**探针计数口径**：脚本级 check 51 条（G2 10、G3 8、⑧ 8、② 10、③ 8、④ 7）——50 过、1 条「负 p90」为范围外观察（代码现状接受、父版同状，见非阻断清单）。同一 check 含多形态时按形态拆计：判别反例形态 40（G2 8／G3 7／⑧ 5／② 3／③ 4／④ 14，其中 ④ 含 5 注入＋6 注入＋wiring＋gate 各一）、合法正例形态 18（G2 2／G3 2／⑧ 3／② 4／③ 4／④ 3）、接线/顺序/现状证据 7（G2 1／G3 1／② 3／③ 2）、§9-① 主仓行为对照 3（new/par 两份 archive 同脚本机器读数 diff）。每项均满足并超出「两反例＋一正例」的下限。

## 红档抽查

- 红档 `docs/reviews/probes/2026-12-02-t259-t260-parent-red.txt`：43 items = 36 failed + 7 passed，与实现者宣称一致；`--runxfail` 展示的 T257 两条 `xfail(strict=True)` 真实断言失败在档：`assert 0.08 == 0.12000000000000001 ± 1.2e-07`（薄桶平仓，父版按自身 p90）与 `assert (3 in frozenset())`（零成本禁入）。
- 在副本（`2a79eaf` 代码＋本批测试文件）原样重放：**36 failed, 7 passed in 12.46s——与红档逐项同数**。布局差异说明：红档采集时测试未拆分（35 条在 `test_b2_cost_gates.py`），本批拆为 `test_b2_cost_gates.py` 6 条＋`test_b2_entry_costs.py` 29 条，条目并集相同；红档内本机路径已按仓库卫生要求消毒为占位符，断言行内容完整属实。
- 抽样 9 条判别红（覆盖 G2/G3/⑧/②③④）逐一核首失败断言，全部与红档一致：G2 `TypeError: build_cost_models() got an unexpected keyword argument 'b2_bound_ms'`、`SystemExit: 2`（argparse 拒未知 flag）；G3 `ImportError: cannot import name 'freeze_record'`；⑧ `ModuleNotFoundError: No module named 'mt5quant.research.iterate.b2_entry'`；② 真实行为红 `assert 0.08 == 0.12000000000000001 ± 1.2e-07`；③ `SystemExit: 2`（父版解析器无 `--b2`）；xfail 零成本禁入 `assert (3 in frozenset())`。
- 定性：**非收集错误、非夹具错**（43 条全部收集成功、各跑到断言/导入点）。新面用例（新模块/新参数）的父版红形态为「能力缺失型」（ImportError/ModuleNotFoundError/SystemExit），既有面用例呈真实**行为红**（0.08≠0.12、禁入集为空）；红档自称与此一致，无夸大。
- 两条 xfail 去向：`test_mainline_costs_thin_hour_exit_should_fall_back_to_max_valid_p90` 的 `xfail(strict=True)` 已删、断言改回退值、修后真过（批 A 的 42 过内）；`test_mainline_zero_costs_should_keep_thin_hour_entry_ban` 仍 `xfail(strict=True)`、修后仍 xfailed（批 A 的 1 xfail）——与裁决「两条 xfail 分别落实为②的 B2 薄桶用例和⑤的正式入口拒零用例」一致，⑤归 T261。

## §9 三项争议裁定

**① 主仓 `run_backtest.build_costs` 薄桶预过滤为缺省行为——裁定：非阻断（不要求本批回退；建议随 T261/T262 复核时在轮次规则补一句注明）。** 依据：

- (a) **既有轮次成本身份/用量**：自设计对照探针（同一缓存分别在父版与本版装配）：含薄桶库的成本版本串 model sha 由 `380fc8b8` 变 `223761da`、缺统计标记 `missNY[17]` 变 `missNY[3,17]`、薄桶小时出场 p90 由 0.08（自身 4e-5×2000）变 0.12（回退 6e-5×2000）——**含薄桶库的身份确实改变**；无薄桶库两版逐字节同串（`907208b5`）；退化全薄库两版同串（`31b96842`）。对 T247 R247 形态：`tests/test_iterate_cards_b2.py::test_sealed_card_reuses_orchestrator_reservation_and_formal_v3_double_n`（封存卡沿用原 `reservation_id`、`after == before` 零新增、本轮非 voided 用量 7、530/308 双 N 重放一致）与 `tests/test_iterate_round1.py::test_same_command_twice_replays_without_using_budget`、`::test_reserve_happens_before_any_computation`、`::test_exception_leaves_reservation_voided_before_primary` 在批 E/F 全绿——**同一封存卡沿用原 reservation_id、用量 7→7 成立**（轮次占位身份键在卡＋数据指纹，不在成本版本串；历史台账行不被改写，重跑轮次的成本串变化属「身份与实际消费同源」的更准确化）。
- (b) **退化数据回退原始模型**：全薄/全零缓存经 `effective_model` 拒 → 主仓按**原始模型**装配并打印注明（对照探针 C：两版同串、本版有「按原始模型装配」告警、同根 B2 装配层拒绝）。对照父版：父版本就不经 `effective_model`、直接装配原始模型——回退行为=父版行为，**不存在「父版可拒而本版装进」的快照**；裁决管辖的 B2 入口仍拒。
- (c) **是否越界「通用 CLI 缺省不作全局修改」**：该约束在裁决③专指 `--spread-fraction` 通用缺省（本批已逐位保持 0.1，探针验证）；裁决②的交付物要求「预筛、B2 screen/gate 与后续复核评估**共用**编排器的有效模型和禁入规则」，主仓 `build_costs` 正是 screen/gate/candidate auto 与复核评估的装配函数——不做该预过滤反而违背②。故此项属②的必要主仓侧改动，且实现者已按 D125 全清单回归并如实申报。分类：**非阻断**。

**② `--b2 --costs zero` 未拒——裁定：非阻断、按计划归 T261。** 裁决原文把「两条路径拒零」明确划入⑤→T261；说明文档 §9.1 如实申报；代码位核：`args.costs == "auto"` 分支才走 B2 装配与三零断言，zero 分支与父版相同。本批未在零路径宣称任何 B2 语义，无越界。

**③ screen/gate 未强制冻结记录——裁定：非阻断。** 裁决 G3 的冻结记录要求写在「`bt candidate check C910` 实际消费……对独立冻结记录」即预筛签出（第 7 步）头上；screen/gate 的 `--b2` 已代码强制同一装载语义（`bound=HOLDOUT_START`）、有效模型与装配级三零，成本身份串可追溯到 `spread_input_sha256`（③ 的复算探针即从该串验证）。实现者 §9.4 申报并给出增量方案。与裁决文本无冲突。

## 测试计数与用时（互斥包装、前台串行、`-p no:cacheprovider`；工作树=分支顶 `a042657`）

| 批 | 文件 | 结果 | 用时 |
|---|---|---|---|
| A 本批三文件 | test_b2_entry_costs / test_b2_cost_gates / test_b2_cost_assembly | **42 passed, 1 xfailed** | 9.5 s |
| B | test_build_cost_model / test_iterate_spread_input / test_iterate_evaluator / test_calibrate_costs / test_costs_audit / test_costs_swap / test_validation_events | **171 passed, 1 skipped** | 131 s |
| C | test_research_bt_script / test_run_backtest_script / test_t83_swap_basis / test_h_readonly_precheck / test_export_research_store | **203 passed** | 131 s |
| D | test_prob_bt_fit / test_prob_calibration / test_prob_p1_cli | **83 passed** | 75 s |
| E | test_iterate_round1 / test_iterate_walkforward | **77 passed** | 756.7 s（12:36） |
| F | test_iterate_cards_b2 / test_mt5live_paper / test_live_daily_report | **58 passed** | 521.1 s（8:41） |
| G 守卫三件 | test_t209_terminal_guard / test_t217_static_gate / test_repo_hygiene | **49 passed, 3 skipped** | 17.6 s |
| 红放 | `2a79eaf` 代码 × 本批测试文件（`--runxfail`） | 36 failed, 7 passed（=父版红） | 12.5 s |

合计（批 A–G）：**683 passed, 1 xfailed, 4 skipped，零失败**。批 G 计数注：实现者报「守卫三件 59 过 3 跳」，本评审对同样三个文件实测 collect 52（49 过 3 跳）——差 10 过无法由这三文件复得（疑其批次组合或参数化展开计数不同）；两边均零失败，不影响判定。

D125 grep 清单（`rg -l -F`）：`build_costs` 18 文件、`effective_model` 2、`build_cost_model` 6、`load_spread_model` 6、`b2_entry`／`assemble_b2_costs`／`assert_fill_records_three_zero`／`freeze_record` 各 1、`require_declared_hours_valid` 0（经 bt 预筛间接覆盖）——并集 **23 文件**（实现者报 18＝仅 `build_costs` 单 grep 清单；本评审按超集跑齐，批 A–F 即其分组：3＋7＋5＋3＋2＋3 = 23）。

## 哈希表（`git show a042657:<路径>` 原始字节 SHA-256；blob 取 `git ls-tree a042657`）

| 路径 | SHA-256 | blob |
|---|---|---|
| scripts/bt.py | `0d6c403872f5cb3888d71cc4fd2d87de56cef76a22ded2ac3bb61565013b226a` | `e79698b2…` |
| scripts/build_cost_model.py | `37d64f13b6eafd8b80482c3d8c0aa037f768a7551e62b64db4f91f17cb11bfbe` | `de3fd97e…` |
| scripts/run_backtest.py | `17c7a618b0bca90cf2987904bb95c09ee484b9419168916660c7c812bbb1af88` | `5813dd8a…` |
| src/mt5quant/research/iterate/b2_entry.py | `888dfaa3a4f7dd909d0156e0ee3d7caa62e13142534e0008d622da7d2ad7f70c` | `c5a363a3…` |
| src/mt5quant/research/iterate/spread_input.py | `09465d3bb75e695058d142e8fc4943d4e13dc1ec091e3bf7acb6684e27f830dd` | `f9e6398e…` |
| tests/test_b2_entry_costs.py | `eb992e03a5bad3ffe382bfff9d4023a95ae2b70b8f2b33386516b194cd4fea1e` | `02301ea8…` |
| tests/test_b2_cost_gates.py | `86945f6f5ce68af0b133cfa81f30d1842345ff87231927a418062f9a67387872` | `55c38301…` |
| tests/test_b2_cost_assembly.py | `72cadbeea9c4c2983a0ee896ed630e8a898060b0deb647f0250db4a7f52fc2da` | `89a47ec5…` |

T217 钉死五文件（`level_decision.py`／`tables.py`／`decision.py`／`candidates.py`／`prob_mode.py`）在 `a042657`、`975af86`、`main` 三处 blob 逐字节相同（`ce0b9541…`／`892666e4…`／`d68326a7…`／`861a8b23…`／`49520a8e…`）；`main`（`975af86`）是 `a042657` 的祖先，T264 的 C910/H014/送审包改动与本批 .py 零交集。

**AST 保守近似 E9/F401/F821/F841**（自写检查器，对 8 个改动 .py 与父版取差集）：E9 无；F821/F841 命中均为 comprehension 变量、`except … as e` 别名与 `_` 前缀刻意弃值局部（检查器不做作用域闭合的已知误报，父版同型同量、无新增真实项）。**F401 逐个核（命中 2 处均良性）**：`src/mt5quant/research/iterate/b2_entry.py:29` 的 `from __future__ import annotations`（仓库既有惯例，ruff 不查 `__future__` 导入）；`tests/test_b2_entry_costs.py:367` 的 `import assemble_b2_costs as _`（刻意单下划线别名＝只证可导入，pyflakes/ruff 对 `_` 别名豁免）。

## 阻断 / 非阻断清单

- **阻断：无。**
- 非阻断（记录在案；随 T261/T262 或另案处理）：
  1. **范围外观察（非本批缺陷）**：B2 装载路径不拒**负 p90**——自设计反例：自洽缓存单小时 p90=−2e-5 可通过装配（`SpreadStat` 无符号校验、`SpreadModel.spread_p90` 无符号检查；`hour_table` 有负值检查但该路径不经过）。父版同状、非本批引入；裁决⑧只规定恰零判据且明示不设底价；自洽手改缓存另有冻结记录三摘要与整件 sha 对账防线。建议 T261 顺手在装载/统计层补非负校验。
  2. `--b2` 下显式非零 `--commission` 被三零装配静默归零（`--spread-fraction` 有显式拒绝、commission 没有）——建议 T261 补同形显式值拒绝。
  3. §9-①(c) 的身份串影响面：含薄桶库的通用轮次若重跑，成本版本串与历史行不同（更准确、可解释；历史行不改写）——建议 T263-b 在轮次规则文本补一句注明。
  4. 红档采集时测试文件为拆分前布局（35 条在同一文件），与本批提交的拆分布局条目并集相同；红档内本机路径已消毒为占位符——均不影响红档证据力，仅在此留痕。
  5. 实现者回归读数与本次实测的差值两处：守卫三件 59+3 vs 实测 49+3（同三文件）；D125「18 文件」实为单 grep 清单（并集 23）——均为计数口径问题、非代码问题。

## 执行过的命令（评审侧）

- 基线核对：`git rev-parse HEAD`、`git status --porcelain`（评审前后共 8 次，均空）、`git log --format='%h %P %s'`、`git diff --stat 2a79eaf a042657`、逐文件 `git diff 2a79eaf a042657 -- <路径>`、`git cat-file -p a042657`。
- 副本与探针：`git archive a042657 | tar -x`、`git archive 2a79eaf | tar -x` 至 `%TEMP%/t259_review/{new,par}`；红放目录 `%TEMP%/t259_review/redrun`（par＋本批两个测试文件复制）；评审探针 8 个 Python 脚本（G2/G3/⑧/②/③/④ 判别重跑、主仓 new-par 对照、AST 检查）全部在副本上执行；`load_ticks`/`tick_watermark`/`assert_spread_only`/`effective_model`/`build_costs`/`summarize` 桩只挂副本进程；e2e 探针对 `cards` 模块守卫的替身按 `cards.py` 注明的测试注入点、运行后还原。
- pytest（互斥包装、前台、串行）：批 A–G 如上表；红放两跑（三文件全量 `--runxfail`；抽样 9 条 `--tb=short`）。批 E 超 10 分钟被工具转后台，按指示不干预令其自然结束（12:36 完成）。
- 只读查询：`rg -l -F` 七次（D125 清单）；`grep`/`sed` 读裁决原文、T256 操作单、说明文档 §9/§10、红档；`wc`/`tail` 看后台日志；`date -u`。
- 边界自查：工作树唯一写入＝本记录文件及其提交；未改 T217 钉死五文件、候选、卡、`config/gates.toml`、`config/sessions.toml`；全部合成输入（临时目录合成 tick/bars/缓存）；未读真实 tick、行情、锁箱、留出段、生产台账；未访问 mt5-prod；未连终端；未 `import MetaTrader5`；未运行 `download_ticks.py`；未联网；未 `pip install`；未结束任何非本人直接子进程（D124，仅用 TaskStop 停过自己的前台超时任务句柄之外的**无**——本评审无 TaskStop 使用）；未推送、未合并、未改 git 配置；仓库文件无本机绝对路径、账号、服务器名。
