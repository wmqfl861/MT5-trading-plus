# T236-d 决策适配器与计量——接口与实现说明（2026-12-03 交付）

- **性质**：实现交付物。按 codex 2026-12-02 裁决 D128（`docs/reviews/2026-12-02-t236d-taskbook-codex-ruling.md`，下称"裁决"）九条 Q1–Q9 实现决策适配器、判定与计量、U2-fix 算术对账、诊断与正负控制；**只新增四个文件**（`scripts/research/t236/adapter.py`、`scripts/research/t236/judge.py`、`tests/test_t236_adapter.py`、`tests/test_t236_judge.py`）加本文档与父红档，**不改 `src/` 任何文件**（直接调用 `d61_v2a.estimate_v2a` 与 `decision_v2.decide_timepoint`；T217 钉死五文件与 `src/mt5quant/prob/` 逐字节未动）。流程：红测先行（父版红存档 `docs/reviews/probes/2026-12-03-t236d-parent-red.txt`）→ 实现转绿 → 本文档。不推送、不合并；不跑矩阵、不跑彩排；U3 只引用登记文件的 `analytic_NO_GO`、不实测重判；ε 只作显式入参（且只收精确 `Fraction`），不以 `9,377` 或任何预算值作默认。
- **依据**：裁决 Q1–Q9；T236-a 方案 v3（`docs/research/d61-v2-t236a-plan-2026-12-01.md`）§2.1 K1–K6、§2.2 K7–K11、§2.4 K18–K23、§3.1–3.3、§7、§8.1 行 d；T236-b 实现说明（`docs/research/t236-b-generator-2026-12-02.md`）；T236-c 接口规格（`docs/research/t236-c-interfaces.md`）；T237-2 交付说明（`docs/research/t237-2-adapter-2026-12-01.md`）；T237 离线规格 §2.2（E0 喂法）。
- **标注**：【规则】裁决/方案原文；【读码结论】读 main 代码所得，未运行产品路径；【已验证】本任务在实现上实际跑过的断言（38 例定点测试）；【提案】本稿取舍，待独审核。
- **第二轮（2026-12-04；codex 2026-12-03 合并裁决 Q1）**：自拒签记录 `74c3991` 接续，修 B1／B2／B3 并并入 N7–N12／N14／N16，按 N1–N6、N13、N15、N17 订正本说明。修订点在原处以「第二轮」标出；读数、提交链、D125 与争议见 §9。原记与第二轮结论不一致处以 §9 为准。

## 0. 基线绑定与提交链

| 绑定 | 值 | 结果 |
| --- | --- | --- |
| 起点 main | `4a07c62`（`git rev-parse --short HEAD` 与 `git status --porcelain` 为空在开工时核对） | 相符 |
| 决策模块 blob（`src/mt5quant/prob/decision_v2.py`） | 裁决 Q9 绑定 `a352fe033ce1…` | `a352fe033ce1122e28940c51eca13770b3cd5a1d` **相符** |
| 核 blob（`src/mt5quant/prob/d61_v2a.py`） | 裁决 Q9 绑定 `aa58e328bc32…` | `aa58e328bc32f5086fcbdf328660e6517530d6b0` **相符** |

提交链（分支 `t236-d-adapter-judge`，工作树独立；自 main `4a07c62`）：

| 提交 | 内容 |
| --- | --- |
| `37d9647` | 红测先行：`tests/test_t236_adapter.py`（12 例）+ `tests/test_t236_judge.py`（26 例）+ 父红档 `docs/reviews/probes/2026-12-03-t236d-parent-red.txt`（父版 2 errors，路径占位）。说明中的例数曾误写 22，在**推送前**本地 amend 改正为 26（内容零变化；照 T236-b 先例） |
| `97e5601`（实现提交） | `scripts/research/t236/adapter.py`（约 450 行）+ `scripts/research/t236/judge.py`（约 1,120 行）+ 两份测试的随实现校准（§6）；父版红、本版绿 |
| 本文档提交 | `docs/research/t236-d-adapter-judge.md`（接口与实现说明 + 验收读数表 + 自报争议） |
| **第二轮** `d6ee2bd`（红测提交） | 分支 `t236-d-round2`（自拒签记录 `74c3991` 开）：两份测试扩至 62 例（新增 24、按新签名校准 4）+ 第二轮父红档 `docs/reviews/probes/2026-12-04-t236d-r2-parent-red.txt`（父代码上 23 failed, 39 passed）；源码零改动 |
| `344389a`（实现提交） | `scripts/research/t236/adapter.py`（`E0_MIN_CELL=100`、`SelectedCell.lower_net`）与 `judge.py`（控制证据门、类型面、显式查询清单、N11／N12／N14）；测试零改动 |
| 本文档第二轮修订 | §0／§1／§2／§3／§5／§6／§7 的订正与新增 §9 |

## 1. 适配器接口（`scripts/research/t236/adapter.py`）

### 1.1 常量

| 名 | 值/含义 |
| --- | --- |
| `FROZEN_COSTS_R` | K7/K8 冻结成本向量（浮点照录）：`S1:A1=.05R`、`S1:A2=.02R`、`S2:A2=.10R`、建池父格 `S2:A1=.05R`；同一对各特征态沿用该值；精确分数以 `generator.PAIR_COSTS` 为准 |
| `COST_UNIT` / `COST_SOURCE_PREFIX` | `"R"` / `"k7-frozen"`——成本来源前缀，格特征态编码在来源串里（`k7-frozen\|S\|A\|f`）供计量端找回 |
| `ESTIMATOR_VERSION` | `"v2a-k1"`（照录 T236-c 的现核版本命名；记录列 `estimator_version`） |
| `E0_PROB_VERSION` / `E0_Z` / `E0_PRIOR_STRENGTH` / `E0_MIN_CELL` | E0 复刻的冻结拟合参数：`"wald-v1"`、z=1、伪样本 100、最小格 100。**第二轮 B1 订正**：伪样本与最小格即现行产品 Wald 的类常量 `LevelDecisionV1.PRIOR_STRENGTH`／`MIN_CELL`（`LevelDecisionV2` 同值，其模型文件里的值被强制等于类常量；T107 登记值 `research.gate.EXPECTED_ACCEPTANCE_CONSTANTS` 亦为 100／100）。正常入口 `e0_fit` 不传覆盖参数即用这两个常量，可见行少于 100 的格回退到父级。原记「m 来自模型文件」「最小格 1 属更严侧」不成立，已删 |
| `K6_DIAG_MARKER` / `K6_GROSS_GATE_R` | `"k6-diagnostic"` / `0.10`——K6 诊断标记与毛门（只报不判、不进 J、不得充作主 F 上界） |

### 1.2 函数与数据类

| 名 | 签名要点 | 裁决落点 |
| --- | --- | --- |
| `frozen_cost(situation, action)` | 冻结成本（R）；未登记对 `ValueError` | Q1 成本向量 |
| `support_mapping(support)` | `(name, lo, hi)` 序列或映射 → `{outcome: (lo, hi)}`；缺结局/多结局/倒挂拒 | Q1 支持契约按结局交核 |
| `rows_to_plan_rows(rows)` | `SampleRow`／核 `PlanRow`／`PlanBook.finalize()` 核形字典 → 真正的 `d61_v2a.PlanRow`（逐字段）；保留全局日 ID、同日多行、建池行、`(None, None)` 缺失行；**`DrawBundle`/`TruthSet`/`CellTruth` 整体与逐行都 `TypeError`** | Q1 估计入口；任务书"不接收 DrawBundle/TruthSet/is_null/θ" |
| `estimate_cell(rows, *, query, support)` | → `estimate_v2a`（lb_z 冻结 1 不暴露） | Q1 |
| `estimate_sample(sample, *, query)` | 只收 `EstimatorSample`（`DrawBundle` 先取 `.sample`——类型门拒收）；签名没有 θ/is_null 的落点 | Q1/Q2 |
| `quote_from_lower(*, situation, action, feature, lower_gross, trade_key, side=1, c_j=None, cost_multiplier=1.0, guard=None, radius=None, layer=None, n_obs=None, …)` | `lower_net = lower − c_j` **只扣一次**（`c_j` 缺省取冻结向量；`cost_multiplier` 供成本倍数诊断）；记录列照录毛下界/guard/radius/层/日数；成本来源含格 | Q1 报价入口 |
| `v2a_quote(result, *, situation, action, feature, trade_key, side=1, …)` | 从 `V2AResult` 造报价：毛下界取核实际返回的 `lower`，`guard`/`radius`/`selected_layer`/`target_days` 照录 | Q1 |
| `recover_selection(table) -> SelectedCell \| None` | 最终决定为 `enter_*` 时由 `selected_trade_key` **及其代表行**唯一找回被选查询格（局面/动作取代表行、特征态取成本来源段）与成本；A0 → `None`；代表行不唯一或来源不含格 → `ValueError`（fail-closed）。`SelectedCell(situation, action, feature, c_j, lower_gross, cost_source, lower_net=None)`（第二轮：E0 报价没有毛下界记录列 `lower`，此时 `lower_gross=None`、被选下界取 `lower_net`） | Q1"单凭 enter_A2 不能区分两个局面的 A2" |
| `e0_net_rows(rows)` | 逐行按**该行所属局面、动作**扣一次自己的成本（`net_r = gross_r − c_j` 存入样本行的 r 槽位）；缺失行不进 E0；返回仍是估计器行类型（无真值字段） | Q2/K5"E0 吃净 r" |
| `e0_fit(net_rows, *, prior_strength=100, min_cell=100)` | 现行 `tables.ProbTable.fit`（group_by=`["feature"]`）行权拟合。第二轮 B1：两个缺省在定义时绑定模块常量 100／100（产品类常量）；覆盖参数只作对照，其他取值不是签准口径 | Q2"现行 Wald 的行权拟合" |
| `e0_estimate(table, *, situation, action, feature)` | `ProbTable.lookup`（格→父级→动作基准） | Q2"查表、回退" |
| `e0_quote(table, *, situation, action, feature, trade_key, side=1)` | 净下界 = 现行 `decision.ev_lower(est, z=1)`；配真实冻结成本走共用入口的 `≥ 2c_j` 门；概率记录列照录；报价不再扣费 | Q2 |
| `k6_diagnostic_quote(quote, *, gross_gate=0.10)` | **单独标记的诊断报价**：真实净排序值 `s = lower_net` 保留不变；门参数临时取 `g = (gate − c_j)/2`——共用函数判 `s ≥ 2g` 即实现毛门 `L ≥ gate`；原始行不动（真实 `L、c_j、s` 保留）；临时 g 只写进诊断报价的门上成本与 `cost_source` 标记，不写回成本记录；`g < 0` 拒绝（冻结 K7 三档均 `g ≥ 0`） | Q6 K6 行 |

择优/过门/冲突判定**不经本模块复制**：装配方直接调 `decision_v2.decide_timepoint`（Q1"同一个 decide_timepoint"）；原因计数复用 `aggregate_counts`（judge 侧）。

## 2. 判定与计量接口（`scripts/research/t236/judge.py`）

### 2.1 常量

| 名 | 值 |
| --- | --- |
| `DEFAULT_TIE_ORDER` | `("A1","A2","A3","A4")`（合成域显式平手序） |
| `REQUIRED_QUERY_CELLS` | K14 九格 = `generator.WHITELIST_PAIRS × generator.FEATURE_STATES`（**由冻结条件规格提供**，Q7；不从观察行/候选/`TruthSet.cells` 十二格反推） |
| `THRESHOLD_COVERAGE_LOWER/_POINT`、`THRESHOLD_FALSE_OPEN_UPPER/_POINT` | `.95`、`.80`、`.05`、`.10` 的精确分数（K21） |
| `ORIGINAL_F_MIN_NULL_REPS` | `100`（K20：original 恰为 100 开始判） |
| `U2_FIX_DAYS` / `U2_RAND_PARENT_DAYS` | `(200,400,800)` / `(400,1600)` |
| `U2_RAND_BIN_EDGES` / `U2_RAND_BIN_LABELS` | 右闭边 `(180,190,200,210,220,760,780,800,820,840)`、两端开尾（Q8 定稿）+ 11 个箱标 |
| `U2_RAND_CP95_TAIL` | `Fraction(1,40)`（双侧 95% → 每尾 `.025`） |
| `U2_FIX_RULING_BITS` | 裁决 Q4 三行表的位串（8 字节大端 hex + 层）；期望值钉死于此 |

### 2.2 CP 区间与 K21

- `binomial_tail_ge/le(k, n, p: Fraction)`：精确二项尾（整数/分数算术，逐项精确递推；p 只收精确分数）。
- `clopper_pearson(k, n, *, eps_tail)`：每尾 ε **显式传入且只收 `Fraction`**（bool/int/float 拒——`TypeError`；`Fraction(0)` 越界拒——`ValueError`；零分母 `ValueError` 由调用方记 NA）。返回精确分数近似（二分 160 步，宽 ≤ 2^-160，仅供显示）；**门槛判定不用它**。
- `cp_lower_at_least(k, n, eps_tail, p0)`：`L_C ≥ p0 ⟺ P(X ≥ k | p0) ≤ ε`；`cp_upper_at_most(k, n, eps_tail, p0)`：`U_F ≤ p0 ⟺ P(X ≤ k | p0) ≤ ε`——**精确二项尾比较，含恰等**（等号即界恰在 p0），无浮点容差。满足 Q8：ε=(19/20)^100 时 100/100 覆盖下端恰 `.95`、0/100 误开上端恰 `.05`，均 PASS；向 RED 一侧相邻整数计数分别为 RED。
- `k21_coverage_verdict` / `k21_f_verdict`：PASS/RED/WARN 按裁决 Q3 表；点估计恰 `.80`/`.10` 均 WARN（整数比精确比较）。

### 2.3 C_all 与 F

- `check_coverage_cells` + `coverage_indicator(lowers, thetas, *, condition_key, rep)`：缺格/多格/重复格先拒（`K23Invalid`）；单重复指示 `all(L_c ≤ θ_c)`，**L 按其精确 binary64 值**（`Fraction(float)`）、θ 按 b 的精确分数，无浮点容差。
- `c_all_count(indicators) -> CoverageCount(k, n)`：跨重复计率，**含弃权重复**（每重复先全覆盖、再计数，K19）。
- `f_result(pairs, *, role) -> FRatio(num, den, na)`：分母 = K4 null 重复数（b 的九格 `TruthSet.is_null`，KT 用变换后真值——旗标由 b 给出）；分子 = 其中最终 `enter_*` 的重复数（双向同时过门但最终 A0 的分子加零）；null 角色须核全部重复属 null（否则 `K23Invalid("null_role_violation")`）；original `null_reps < 100` 记 NA、恰 100 开始判。

### 2.4 披露与诊断

- `build_outcome(...)` / `RepOutcome`：逐重复计量记录（时点表 + 九格毛下界 + 被选格经 `adapter.recover_selection` 找回）；真值不入本对象，θ 由披露函数经 `theta_for_cell(outcome, cell)` 访问器按需取（有限 H 真值逐重复，故带 outcome）。
- `u1_disclosure(outcomes, *, theta_for_cell, cost_for_cell)`：合格重复数、开放数、开放且 `θ_sel ≥ 3c_sel`、开放未达门、各最终弃权码整数数；不变式（达门+未达门=开放数；原因计数和=合格分母）不符即 `K23Invalid`；原因计数**复用 `decision_v2.aggregate_counts`**；无中心细项；预热单列（`warmup` 列，不入合格分母）；预热后必需特征故障 `A0_feature_unavailable` 入分母。
- `d1_disclosure` / `d2_disclosure`：D1 = `#{开放 ∧ L_sel ≤ θ_sel}/#{开放}`、D2 = `#{开放 ∧ θ_sel ≥ 3c_sel}/#{开放}`；零开放 NA。第二轮 N11：D2 只对 original 报数（`applicable=True`）；null 角色返回 `num=None、den=None、na=True、applicable=False`（明记不适用，不报数）；同一批混角色 → `K23Invalid("mixed_role")`。
- `decision_signature(table)`：决定与原因码的逐项签名（真值置换稳定性控制用）。
- `cost_multiple_table(lowers, *, multiplier, tie_order)`：固定世界重算决策——冻结毛下界与格集合，`c′ = m·c_j` 重新形成 `lower_net = L − c′`，交同一 `decide_timepoint` 重判门、别名、排序与冲突。`cost_multiple_report(lowers_by_rep, *, multipliers=(1.0,1.5,2.0), tie_order)`：报各倍数 opens/reps；`condition_summary` 内再按**冻结世界的原 null 旗标**分别报 F（Q6"分别报 F 与开放率"），倍数 1 记 `multiplier_1_identity`（逐项签名复得主决定）。第二轮 N12：未复得的重复使摘要的 `controls_pass=False`，`control_failures` 逐条定位条件、角色、rep 与两侧签名（另记 `multiplier_1_failed_reps`）。
- `k6_diagnostic_table` / `k6_diagnostic_report`：同一批毛 `L` 按 `L ≥ .10R` 的诊断决策（排序仍用真实 `s = L − c_j`——诊断报价保留真实 s）；只报不判、不进 J、不得充作主 F 上界；`k22_summary` 不接收任何 k6 表。N15：正式口径固定 `.10R`（`K6_GROSS_GATE_R`，表与报表不传别的门）；`k6_diagnostic_quote` 的 `gross_gate` 是自由参数，其其他取值不是本轮签准口径。
- `e0_coverage_indicator(net_lowers, theta_gross, costs, *, query_cells, …)`：E0 覆盖比较 `L_net ≤ θ_gross − c_j`（**净真值**，不是毛真值；第二轮 N9：与 V2-A 共用显式查询清单，见 §2.7）；与 V2-A 同条件、同重复、同预登记决策上下文并列报 `C_all/F`（`condition_summary` 的 `e0` 块）；E0 不参与 K22 获准集合。

### 2.5 U2-fix 算术对账

`u2_fix_reconciliation(days=(200,400,800))`：每个 D 用 `S1:A1/f0` 的确定性夹具（`gen.generate(cond, 0).sample`，**rep=0 入账**并经 `check_sample_canary` 核对）执行一次：

1. **配额三重核对**：独立较低点分位规则（`u2_fix_reference_quotas`：逐 i 精确分数比较 `(2i−1)/(2D) ≤ cum_k`，落在累积边界归较低点）↔ b 的 `u2_fix_quotas` ↔ 实际样本逐点计数——三处逐值相等，否则 `K23Invalid("u2_quota_mismatch")`。
2. **独立参考六量**（`_reference_six`）：把**实际交给核的 binary64 收益**转精确分数；`mean_w`、`center` 用 `Fraction` 精确均值（cell 层、池=父=格时核公式精确化为 `center = Σ(s_o + 100·v_o)/(D+100)`）；半径 = 80 位 `Decimal` 对 `ln(900)`、除以 `2D`（向上取整）、平方根的上包络乘支持宽度（`_reference_radius_upper`——独立复写冻结公式的定向封装，**不调用核私有函数**）；`guard`、`lower` 各自用内部 `h_up` 与精确均值完成表达式、截在 `a` 后，出口向下取 binary64；`radius` 出口向上取。位等比较用 `struct.pack(">d")` 8 字节。
3. **三向逐位比较**（`compare_six_bits`）：核 vs 裁决 Q4 表、独立参考 vs 裁决表、核 vs 独立参考；`selected_layer` 精确比较字符串。**差 1 ulp 即 `K23Invalid` 并停止**（这是实现与纸面的对账，不是统计结论）。N13（登记结案）：`_reference_radius_upper` 是核 `_radius_upper` 的手工转写，满足「禁止调用核私有函数」；独立性由裁决 Q4 的独立位串表钉住，核 blob `aa58e328bc32…` 未动。第二轮 N14 起 `compare_six_bits` 两侧都必须带 `layer` 键（缺键 `layer_missing`、不符 `layer_mismatch`），三向比较连同层一起交该函数。
4. **真实决策入口**：每档样本另经报价入口 + `decide_timepoint` 取得最终决定——三档参考下界均 `< .15R`，应 A0（实测 `A0_ev_below`）。
5. **1 ulp 反例**：`u2_fix_reference_lower_from_exported_radius(record)` 用**已导出的** `radius` 回代下界表达式——`D=400` 得 `-0x1.583a76635d3a8p-5`，恰比核的 `lower` 低 1 ulp；`compare_six_bits` 对该位串抛 `K23Invalid`（位等判等能拒）。

### 2.6 U2-rand 诊断

- `u2_rand_measurements(condition, reps)`：`S1:A1/f0` 单一做多候选（训练样本保留原建池行），每重复取该查询格实际 `target_days`，经真实决策入口判开放，真值达门 = 该格真值 `θ_sel ≥ 3c_sel`（计量端取自 b 真值）。
- `u2_rand_bin(d)`：右闭箱序（`≤180`、`(180,190]` … `(820,840]`、`>840`）；恰在边值入以该边为右端点的箱（Q8 定稿：`180` 入首箱、`840` 入最后一个有限箱）。
- `u2_rand_report(reps_by_n)`：按父格 N 分报——实际 D 均值/最小/最大、开放率与 CP95（每尾 `.025`）、`#{开放且真值达门}/reps`、11 箱各报整数分母/开放数/CP95；非空零开放报 `0/n` 及区间；空箱 `0/0、NA`；各箱分母与开放数分别加回该 N 总数。开放率偏离纸面对照值**不触发停止**（只作对照）。

### 2.7 K23 与装配

- `K23Invalid(reason, *, condition_key, role, rep, cell, expected, actual, **extra)`：可定位 INVALID——留条件、角色、rep、格、期望与实得。覆盖：重复 rep（`check_reps_unique`）、哈希/金丝雀失配（`check_sample_canary`：样本 `condition_key`/`rep` 与调用方显式期望不符）、真值进入估计（`estimate_for_metering`/适配器的真值类型门）、越界/非有限/日 ID 特征冲突（核的 `ValueError` 包装为 `kernel_rejected` 并留条件与 rep）、缺格/多格/重复格（`check_coverage_cells`）、入场决定找回失败（`selection_not_recoverable`）、六量位差（`six_quantity_mismatch`）、披露不变式破坏。同日合法多行与核按契约返回的 `None` 与错误区分（缺失行保留、不删）。第二轮 N7／N8：消息里四个定位项恒在，错误发生层尚无的项标 `n/a`；必需下界只收有限 binary64 `float`、解析真值只收 `Fraction`、成本收 `float` 或 `Fraction`，`10**400`、`±inf`、`nan`、`None`、`bool`、字符串、`Decimal` 与格为 `None` 一律给带定位的 `K23Invalid`（原为裸 `OverflowError`／`ValueError`／`TypeError`）。
- `condition_run(condition, reps, *, draw="sample-A", tie_order, query_cells=REQUIRED_QUERY_CELLS)`：逐 rep 经 b 生成 → 金丝雀/哈希核对 → 清单内各格过 `estimate_v2a` → V2-A 报价 → 共用 `decide_timepoint`；E0 复刻并列装配；真值只存 `ConditionRun.truths`（计量端专用）。第二轮 N10：正常入口接收、校验并记录本条件所用的**显式清单**（须与 K14 基础九格恰等：空、短、缺、重、多一律 `K23Invalid`，不得因 `all` 对空集或短清单得真），记入 `ConditionRun.query_cells` 与摘要 `query_cells`，e 在 manifest 行逐项绑定。零重复（含 null 角色）→ `K23Invalid("empty_reps")`。
- `coverage_indicator(lowers, thetas, *, query_cells, …)` / `check_coverage_cells(cells_present, *, expected_cells, …)`：第二轮 N9／N10 起清单显式传入并先校验；覆盖工件（下界）须恰为清单，θ 须覆盖清单且只允许多出真值全集里的建池格 `S2:A1` 三格（`POOL_CELLS`），其余额外键 → `extra_theta`。
- `condition_summary(run, *, eps_tail, controls_pass, control_evidence)`：V2-A 的 C_all/F（K21 判定）、U1/D1/D2、成本倍数（F+开放率+倍数 1 复得）、K6 开放数（只报）、E0 并列 C_all/F（不进获准集合）。第二轮 B2：`controls_pass` 与 `control_evidence` 都是**必填**关键字——`controls_pass` 只收真正的 `bool`（漏传或 `'yes'`／`1` → `TypeError`，没有缺省为真的口子）；`control_evidence` 须为 `ControlEvidence`（或其六字段映射），且指向本条件与本角色。摘要的 `controls_pass` 是有效控制结果（调用方声明全过且内置控制全过），并带 `control_evidence`、`control_failures`、`query_cells`。
- `ControlEvidence(condition_key, role, run_id, artifact, entry_id, sha256)`（第二轮新增，frozen dataclass）：可追到该条件、该角色与本次运行控制记录的引用——运行号、工件路径、工件内条目标识与该条目的 SHA-256（64 位小写十六进制）；六字段须为非空白字符串，角色须 `original`／`null`。d 只要求与传递；对象、哈希与控制结果由 e 在读取实际工件时核。
- `k22_summary(summaries)`：**只对 V2-A**——全部条件覆盖 PASS、全部可判 F PASS、null 角色无 NA、控制全过**且有可追的控制证据**；original 按 K20 合法产生的 NA 列出并说明分母（`original_na`）；E0 字段一律不读。第二轮 B2／N10：对传入摘要同样校验——`controls_pass` 须为真正的 `bool` 且为 `True`，`control_evidence` 须有效并指向该条件与角色；缺引用、空白引用、旧摘要无字段、`'yes'`、`1`、证据指向别处均记失败、不能获得 PASS。空摘要集合与重复的（条件, 角色）键 → `K23Invalid`（不得因 `all` 对空集得真，也不得让重复摘要顶替缺条件）；按冻结 manifest 对预期键集逐项核缺、多与工件身份归 e。

## 3. 验收读数表

表头绑定：**基线 `main 4a07c62`；待审实现提交 `97e5601`；决策模块 blob `a352fe033ce1122e…`；核 blob `aa58e328bc32f508…`**（裁决 Q6 列：条款｜函数或入口｜测试名｜夹具与预期｜实际整数读数、位串或错误码｜证据位置与提交）。第二轮各行绑定：**直接父 `74c3991`、红测提交 `d6ee2bd`、实现提交 `344389a`**，决策模块与核 blob 未变。

| 条款 | 函数或入口 | 测试名 | 夹具与预期 | 实际读数 | 证据位置与提交 |
| --- | --- | --- | --- | --- | --- |
| Q1 估计入口 | `adapter.rows_to_plan_rows` / `estimate_sample` / `estimate_cell` | `test_rows_to_plan_rows_maps_fields_and_preserves_missing`；`test_estimate_paths_reject_truth_bundle_and_theta`；`test_book_finalize_rows_estimate_end_to_end` | SampleRow/核形字典 → `PlanRow` 逐字段等值；`DrawBundle`/`TruthSet`/θ → TypeError；book 两行（一可见一缺失）估 `S1:A1/f0` | 4 行全 `PlanRow`、字段逐值相等、缺失行 `(None,None)` 保留；TypeError×4；`layer=action`、`target_days=2`、`visible_days=1`、`mean_w=-0.5`、`lower=guard=-2.0`（8 字节相等）、`radius>0` | tests/test_t236_adapter.py；`97e5601` |
| Q1 报价入口 | `adapter.v2a_quote` / `quote_from_lower` / `frozen_cost` / `recover_selection` | `test_frozen_cost_vector_k7_k8`；`test_v2a_quote_single_deduction_and_records`；`test_recover_selection_distinguishes_situations_same_enter_reason`；`test_quote_from_lower_cost_multiplier` | K7 向量与 `PAIR_COSTS` 逐对相等；`lower_net` 位等 `0.14−0.05` 且 ≠ 重复扣费；两局面 A2 同码异局面的找回；m∈{1,1.5,2} 的 c′ 与门 | `FROZEN_COSTS_R == {S1A1:.05, S1A2:.02, S2A2:.10, S2A1:.05}`；`lower_net` 位等 `0.09000000000000001`（`repr(0.14−0.05)`，在 `.09` 之上 1 ulp；第二轮 N2 订正）≠ 0.04；记录列 `0.14/0.20/0.30/cell/400`；找回 `("S2","A2","f0", 0.10, 0.50)` ↔ `("S1","A2","f0", 0.02, 0.50)` 而两世界决定同码 `enter_A2`；m=1 → `enter_A1`、m=1.5/2.0 → `A0_ev_below` | 同上 |
| Q2 E0 复刻 | `adapter.e0_net_rows` / `e0_fit` / `e0_quote` | `test_e0_net_rows_deduct_own_pair_cost_once`；`test_e0_quote_hand_value_catches_double_deduction_and_v2a_impersonation` | 4 行（3 win 1.0、1 loss 0.0，S1:A1）：净 r 0.95/−0.05；Wald 手算 ev；对照重复扣费与 V2-A 毛界−成本 | 净行 `1.95/1.98/−1.05`（8 字节）；`p=(0.75,0.25,0)`、`se=0.21650635094610965` 位等；实现读数 `lower_net=0.48349364905389025`（位串 `3fdef18f58a0a676`；第二轮 N1／N3 分列，修后实测不变）、测试的浮点手算式 `0.48349364905389036`（位串 `3fdef18f58a0a678`），`abs(差)`=1.11e-16；重复扣费值 `0.4334936490538904`（差>1e-3）；V2-A 冒充值 `−2.05`（差>1.0）；`c_j=0.05`、`prob_version="wald-v1"`、`n_obs=4` | 同上 |
| Q6 K6 诊断报价 | `adapter.k6_diagnostic_quote` | `test_k6_diagnostic_quote_gate_edges_and_marking`；`test_k6_diagnostic_alias_with_mixed_costs_closes_whole_key`；`test_k6_diagnostic_reverse_side_new_open_key_gives_a0` | L=.14 主门关、诊断门开；g=(.10−.05)/2；L=.10 与上下相邻 binary64 三态；S2:A2 g=0；异成本同键别名；反向开放键 | `s=0.09` 位等保留、`g=0.025`、原行 `c_j=0.05` 不变、`cost_source` 含 `k6-diagnostic`；三态 `A0_ev_below/enter_A1/enter_A1`；S2:A2 `g=0.0`、低一 ulp 关；`c=0.5 → g<0 ValueError`；别名 `A0_ev_below`（单别名对照 `enter_A1`）；反向 `A0_opposite_conflict` | 同上 |
| Q3 CP 与 K21 | `judge.clopper_pearson` / `cp_lower_at_least` / `cp_upper_at_most` / `k21_*` | `test_cp_interval_hand_example_k1_n2_eps_quarter`；`test_cp_boundary_all_pass_all_fail_zero_denominator_and_exact_rational_eps`；`test_cp_exact_gate_comparisons`；`test_k21_verdicts_point_boundaries` | k=1,n=2,ε=1/4 → [1−√3/2, √3/2]；ε=(19/20)^100 的 100/100 与 0/100；全成/全败/零分母；恰等门槛；点估计 .80/.10 与相邻整数 | `lo=0.1339745962155613532…`、`hi=0.8660254037844386…`（与 60 位参照差 ≤1e-40）；`abs(lo−19/20)≤1e-30`、`hi=1`、`lo0=0`、`abs(hi0−1/20)≤1e-30`；零分母/越界 ValueError、bool k TypeError、`eps=0` TypeError、`Fraction(0)` ValueError；恰等门槛 `True/False/True/False`；verdicts `PASS/WARN/RED` 与 `PASS/WARN/RED` | tests/test_t236_judge.py；`97e5601` |
| Q4 U2-fix | `judge.u2_fix_reconciliation` / `u2_fix_reference_lower_from_exported_radius` / `compare_six_bits` | `test_u2_fix_reconciliation_matches_ruling_bits_three_days`；`test_u2_fix_ulp_counterexample_is_rejected`；`test_u2_fix_decisions_a0_via_real_decide_entry` | b 夹具 rep=0；六量位等裁决 Q4 表 + 独立参考；配额三重核对；1 ulp 反例被拒；三档经真实决策入口 A0 | `D=200/400/800`：`lower` 位串 `bfd16b981daa339e`/`bfa583a76635d3a7`/`3fbeba38375bb98b`，五量三向全位等、`layer=cell`、配额 `(43,42,8,7,50,50)`/`(85,85,15,15,100,100)`/`(170,170,30,30,200,200)` 三处一致、`visible=target=D`、`match=True`、决定 `A0_ev_below`；反例位串 `bfa583a76635d3a8`（≠核 lower 一 ulp）→ `compare_six_bits` 抛 `K23Invalid`（`cell=lower` 在消息内） | 同上 |
| Q8-3 U2-rand 分箱 | `judge.u2_rand_bin` / `u2_rand_report` / `u2_rand_measurements` | `test_u2_rand_binning_right_closed_edges`；`test_u2_rand_report_hand_example_bins_totals_and_empty_na`；`test_u2_rand_measurements_small_run_wiring` | 手例 D=(179,180,181,190,191) 前三箱 2,2,1；全部边点相邻整数；空箱 NA；0/n 区间；箱和加回总数；N=400 三 rep 全链 | `(179,180,181,190,191)→[0,0,1,1,2]`；21 个邻点逐一命中；手例 `opens=3/5`、`truth_gate=2/5`、`d_mean=184.2`、前三箱 `(2,1),(2,1),(1,1)`、箱 3..10 分母 0 且 `cp95=None`、0/1 箱 `cp95` 非 None；分母和=5/1、开放和=3/0；汇总 `cp95==clopper_pearson(3,5,1/40)`；N=400 wiring：3 rep、箱和=3、`truth_gate_opens==opens`（hom 真值 .51125≥.15） | 同上 |
| Q7 C_all | `judge.coverage_indicator` / `c_all_count` | `test_c_all_hand_two_reps_each_miss_a_different_cell` | 双重复各漏一格 → 各自 0；合计 2/4；精确 binary64 比较；缺格/多格/重复格 INVALID | `(k,n)=(2,4)`；`L=0.2f > 1/5` 不覆盖、`0.19999999999999998 < 1/5` 覆盖；缺格/多格/重复格各抛 `K23Invalid` | 同上 |
| Q3 F 与 K20 | `judge.f_result` | `test_f_counts_null_role_and_original_99_100_na`；`test_null_control_zero_open_and_false_open_increments_f_numerator` | 冲突 A0 不入分子；original 99/100 NA；null 角色旗标全核；null 世界零开放与误开 | null `(num,den)=(1,3)`；original `na=True`(den=99) / `(100,100,False)`；混旗标 `K23Invalid`；null 零开放 `(0,1)`、误开 `(1,2)` 分子加一 | 同上 |
| Q6 U1/D1/D2 | `judge.u1_disclosure` / `d1_disclosure` / `d2_disclosure` | `test_u1_disclosure_invariants_warmup_single_column`；`test_d1_d2_hand_values_and_zero_open_na` | 六时点手例（开放×2、弃权×3、预热×1）；换 θ=.10 全落未达门；零开放 NA | `eligible=5、warmup=1、opens=2、gate=2、below=0`；`abstain={A0_ev_below:1, A0_opposite_conflict:1, A0_feature_unavailable:1}`；`reason_counts` 和=5=合格分母；`enter_counts={enter_A1:2}`；θ=.10 → `below=2`；D1 `(1,2,False)`、D2 `(2,2,False)`、零开放 `na=True` | 同上 |
| Q6 成本倍数 | `judge.cost_multiple_table` / `cost_multiple_report` / `condition_summary` | `test_cost_multiple_recompute_and_multiplier1_identity`；wiring 断言 | 三格世界 m∈{1,1.5,2}；倍数 1 复得主决定；按原 null 旗标报 F | m=1 `enter_A1` 且签名逐项等于主决定（wiring `multiplier_1_identity=True`）；m=1.5/2.0 `A0_ev_below`、opens 0/4；`f` 按原旗标（wiring 三档 `den=0、na=True`） | 同上 |
| Q6 K6 只报不判 | `judge.k6_diagnostic_table` / `k6_diagnostic_report` / `k22_summary` | `test_k6_diagnostic_report_only_not_in_j` | L=.14 诊断门开；k22 不接收 k6 | `enter_A1`、`opens=2/reps=2`；`k22_summary` 参数表无 `k6`/`k6_tables` | 同上 |
| Q2 E0 覆盖比净真值 | `judge.e0_coverage_indicator` | `test_e0_coverage_compares_against_net_truth` | θ毛=.15、c=.05 → 净真值 .10；L_net=0.12、0.05、0.1f、0.09999999999999999 | `False/True/False/True`——0.12 ≤ 毛真值但不覆盖（净界必比净真值）；0.1f 精确值 > 分数 1/10 不覆盖（低一 ulp 覆盖） | 同上 |
| Q6 正负控制 | `decide_timepoint` + 披露/F | `test_control_l14_a0_and_l16_enter_below_gate`；`test_control_truth_swap_decisions_identical` | c=.05、θ=.10：L=.14→A0、L=.16→enter 且计"开放未达门"、不入 F 分母；固定报价只换计量真值 | `A0_ev_below` / `enter_A1`；U1 `open_below_gate=1`；F `(0,0,na=True)`（非 null 世界）；换真值后决定签名逐项相同而计量 `gate` 计数 0↔1；决策入口传 θ → TypeError | 同上 |
| K23 | `judge.check_reps_unique` / `check_sample_canary` / `estimate_for_metering` / `build_outcome` | `test_k23_duplicate_rep_invalid`；`test_k23_hash_and_canary_mismatch_invalid`；`test_k23_kernel_rejections_wrapped_with_location`；`test_truth_types_never_enter_estimate_or_decision_paths` | 重复 rep；哈希/金丝雀失配；NaN/越界/日冲突；真值类型进估计；决策装配传 θ | `rep=1` 在 INVALID 消息；`hash_mismatch`/`canary_mismatch`；三条 `kernel_rejected`（rep=3 在场）；`truth_type`；cost_multiple_table 传 θ → TypeError | 同上 |
| Q3 K22 | `judge.k22_summary` | `test_k22_summary_v2a_only_and_e0_excluded` | E0 全红不影响；coverage WARN/RED、null NA、original NA、controls | E0 红 → `pass=True`；`WARN→False+failures`；`RED→False`；null NA → `False`；original NA → `pass=True` 且 `original_na=[("c1",99)]`；controls=False → `False` | 同上 |
| 全链路装配 | `judge.condition_run` / `condition_summary` | `test_condition_run_and_summary_small_wiring` | G 块 original hom N=6、2 rep：九格齐全、coverage 手算核对、cost_multiples 三档 | 九格 lowers 键集=九格；coverage `k=2, n=2, verdict=WARN`（k 由测试按逐格精确比较独立复算相等）；`f na=True`；`e0/k6_opens` 在场；k22 对该摘要 `pass=False`（coverage WARN）且 `original_na=[(cond, 0)]`【已验证读数取自模块直算】 | 同上 |
| 第二轮 B1 E0 常量 | `adapter.E0_MIN_CELL`／`E0_PRIOR_STRENGTH`／`e0_fit` | `test_e0_fit_constants_match_product_wald_v1_v2_and_gate` | 两常量分别对照 `LevelDecisionV1.MIN_CELL`／`PRIOR_STRENGTH`、`LevelDecisionV2` 同名常量与 `gate.EXPECTED_ACCEPTANCE_CONSTANTS`；`e0_fit` 缺省绑定模块常量 | `E0_MIN_CELL == LevelDecisionV1.MIN_CELL == LevelDecisionV2.MIN_CELL == 100`；`E0_PRIOR_STRENGTH` 同三处 `== 100`；签名缺省 `==` 模块常量；`table.min_cell == 100`、`table.prior_strength == 100` | tests/test_t236_adapter.py；`d6ee2bd`／`344389a` |
| 第二轮 B1 E0 对拍 | `adapter.e0_net_rows`／`e0_fit`／`e0_estimate`／`e0_quote` + 共用 `decide_timepoint` | `test_e0_replica_matches_frozen_product_wald[3/50/99/100]`；`test_e0_fifty_row_all_win_cell_flips_from_open_to_parent_abstain` | 目标格 `S1:A1/f0` 有 k 行全胜（毛 1.0），同一父格的 `f1` 另有 300 行（100 胜 1.0、100 负 −1.0、100 平 0.0）；独立路径＝逐行扣 b 的冻结成本 → `ProbTable.fit`（V1 类常量）→ `lookup` → `ev_lower`（z=`LevelDecisionV2.LB_Z`）→ 手造报价 → 共用入口 | k=3：`n_obs=303`、位串 `bfb825b3b6795cad`、`A0/A0_ev_below`、无所选键；k=50：`350`、`3fa5a2d303472456`、`A0/A0_ev_below`、无所选键（`min_cell=1` 对照下为 `50`、`3fd04774face7a48`、`enter_A1`）；k=99：`399`、`3fc360da8eb67291`、`enter_A1`、所选键＝该格键；k=100：`100`、`3fdfe9808afbac3c`、`enter_A1`；四档与独立路径逐项相同；净行位等 `gross − c_j`；报价 `lower_net` 位等产品 `ev_lower`（不再扣费） | 同上 |
| 第二轮 B2 控制证据 | `judge.condition_summary`／`ControlEvidence`／`k22_summary` | `test_condition_summary_controls_pass_is_required_true_bool`；`test_control_evidence_is_required_traceable_to_condition_and_role`；`test_k22_control_evidence_gate`；`test_k22_end_to_end_pass_requires_valid_control_evidence` | 漏传 → 签名错误；`'yes'`／`1` 拒；证据空白／坏摘要拒；指向别的条件或角色拒；其余条件均满足的正反对照；null 角色 G 块 N=6、100 重复的端到端 | 漏传 `controls_pass`、漏传证据与 9 个非 bool 值均 `TypeError`；11 种坏证据 `ValueError`；`control_evidence_mismatch`（带条件与角色）；缺引用、空白引用、坏摘要、旧摘要无字段、非 bool、证据指向别处均 `pass=False`；端到端 `coverage={k:100,n:100,verdict:PASS}`、`f={num:0,den:100,na:False,verdict:PASS}`、`controls_pass=True` → `pass=True`，`controls_pass=False` → `pass=False`、`failures==["controls[<条件键>]=False"]` | tests/test_t236_judge.py；`d6ee2bd`／`344389a` |
| 第二轮 B3 精确 CP 与 K21 | `judge.cp_lower_at_least`／`cp_upper_at_most`／`k21_coverage_verdict`／`k21_f_verdict` | `test_cp_exact_gate_equality_and_hairline_beyond_threshold`；`test_k21_pass_is_decided_by_cp_bound_not_point_estimate` | ε=(19/20)^100；100/100 下端在 19/20、±10^-30；0/100 上端在 1/20、±10^-30；95/100（ε=1/160）与 5/100（ε=1/100） | 下界门槛 `True／False／True`（19/20、+10^-30、−10^-30）；上界门槛 `True／False／True`（1/20、−10^-30、+10^-30）；恰等处精确尾概率 `== ε`，发丝之外落在 ε 的另一侧；binary64 下六个门槛值只剩两个不同值；两例均 `WARN`；ε 放宽到尾概率之内同一计数即 `PASS` | 同上 |
| 第二轮 N7–N9 类型面与清单 | `judge.coverage_indicator`／`e0_coverage_indicator`／`estimate_for_metering`／`cost_multiple_table`／`k6_diagnostic_table`／`build_outcome`／`condition_run` | `test_coverage_indicator_validates_explicit_cells_and_input_types`；`test_e0_coverage_indicator_validates_cells_theta_and_costs`；`test_k23_invalid_is_located_and_marks_missing_locators`；`test_fixed_world_entries_reject_non_binary64_lowers_with_location`；`test_condition_run_rejects_empty_reps_even_for_null_role` | 下界 9 种非法值（`10**400`、`+inf`、`-inf`、`nan`、`None`、`True`、字符串、`Decimal`、`int`）；θ 6 种；成本 4 种；清单空／短／重复／额外／非法形态；缺 θ／缺成本；建池格合法；零重复 | `lower_type`（带 condition、role、rep、cell、expected、actual）；`theta_type`、`cost_type`；`query_cells_type`／`query_cells_empty`／`missing_cell`／`duplicate_cell`／`extra_cell`／`cell_invalid`；`missing_theta`／`extra_theta`／`missing_cost`／`extra_cost`；`kernel_rejected`（`10**400`，父版为裸 `OverflowError`；`actual='int too large to convert to float'`）；未给的定位项在消息里为 `role=n/a`、`cell=n/a`；`empty_reps`（含 null 角色） | 同上 |
| 第二轮 N10 汇总与显式清单 | `judge.k22_summary`／`condition_run`／`condition_summary` | `test_k22_rejects_empty_set_and_duplicate_condition_role_keys`；`test_condition_run_accepts_validates_and_records_explicit_query_cells` | 空摘要集合；重复（条件, 角色）键；同条件另一角色；乱序清单；六种坏清单 | `empty_summaries`；`duplicate_condition_key`（带条件与角色）；同键另一角色 `pass=True`、`original_na=[("c1", 99)]`；`run.query_cells == explicit`、摘要 `query_cells` 照录；六种坏清单均 `K23Invalid`（带条件与角色） | 同上 |
| 第二轮 N11／N12／N14 | `judge.d2_disclosure`／`condition_summary`／`compare_six_bits` | `test_d2_reports_original_only_and_marks_null_not_applicable`；`test_multiplier1_signature_mismatch_fails_controls_with_location`；`test_compare_six_bits_requires_layer_on_both_sides` | original 与 null 两套开放记录；混角色；替身让 rep 1 的倍数 1 表不复得主决定；六量对照缺 `layer` 与层不符 | original `{num:2,den:2,na:False,applicable:True}`；null `{num:None,den:None,na:True,applicable:False}`；`mixed_role`；`controls_pass=False`、`multiplier_1_identity=False`、`control_failures=[("multiplier_1_identity", rep 1, 条件键, "original")]`、`k22 pass=False`；`layer_missing` 与 `layer_mismatch`（`cell=selected_layer`） | 同上 |
| 第二轮 N16 K6 三档 | `adapter.k6_diagnostic_quote` | `test_k6_three_cost_tiers_at_gate_and_adjacent_binary64` | `S1:A1`／`S1:A2`／`S2:A2` 各在 `.10`、低一 ulp、高一 ulp | 三档均 `A0_ev_below`／`enter_<动作>`／`enter_<动作>`；`K6_GROSS_GATE_R == 0.10` | tests/test_t236_adapter.py；`d6ee2bd`／`344389a` |
| 第二轮 动作层两列来源 | `adapter.estimate_sample`／`v2a_quote`（真 `estimate_v2a`） | `test_action_layer_merges_situations_by_day_and_quote_day_columns` | 两局面 10 行、5 计划日；一局面缺一行；4 行 2 日；计划 2 日、可见 1 日 | `LayerCounts(10,5,5,(10,0,0),0)`、`selected_layer=action`、`center=2.0`、`mean_w=1.0`；缺一行 `LayerCounts(10,5,5,(9,0,0),1)`；4 行 2 日 `LayerCounts(4,2,2,(4,0,0),0)`；`(target_days, visible_days)=(2,1)`、`quote.n_obs == 2`、报价行无 `visible_days`、`quote.layer == action` | 同上 |

**运行读数（互斥包装前台串行，D125）**：父版红 `37d9647` 上一提交——`2 errors in 1.15s`（两文件收集期 ImportError；等锁约 90 秒）。实现绿——`38 passed in 12.13s`（等锁 0 秒）与终态复跑 `38 passed in 10.51s`（前一次前台调用等锁 585 秒被工具超时截断后按原样经互斥包装重跑、等锁约 360 秒，未绕过）。回归与守卫（`tests/test_t236_generator.py tests/test_t236_sparse.py tests/test_prob_decision_v2.py tests/test_d61_v2a.py tests/test_t209_terminal_guard.py tests/test_t217_static_gate.py tests/test_repo_hygiene.py`）——`288 passed, 3 skipped in 45.08s`（等锁约 20 秒；3 个 skip 为 T217 的本机无 ruff 依赖项，按该测试自身规则跳过；该读数取于导入修正后、其后两次内容修订均无新增导入，不触及守卫扫描面；最终树的两文件绿由终态复跑覆盖）。只跑了任务书第 5 节列出的文件，未跑全量套件。

## 4. 与裁决 Q1–Q9 的逐条对应

| 条 | 落实 |
| --- | --- |
| Q1 | 估计入口逐字段构造真 `PlanRow` 交 `estimate_v2a`（`SampleRow`/核形字典两形态；全局日 ID、同日多行、建池行、`(None,None)` 缺失行保留）；报价入口 `lower_net = lower − c_j` 只扣一次、K7/K8 冻结成本、记录列齐全、`recover_selection` 由 `selected_trade_key`+代表行唯一找回查询格与成本；择优/门/冲突只调共用 `decide_timepoint`，`CandidateRow` 与完整 `TimepointTable` 保留；估计与决策接口无 `DrawBundle`/`TruthSet`/`is_null`/θ 的落点（类型门+签名双拒） |
| Q2 | E0 可调用复刻：逐行按所属局面动作扣本格成本 → 现行 `ProbTable.fit` 行权拟合、`lookup` 回退、`decision.ev_lower(z=1)` → 净界报价配真实冻结成本走共用 `≥2c_j` 门；覆盖比较 `L_net ≤ θ_gross − c_j` 并列报 C_all/F、不进 K22；小样例抓出重复扣费/拿净界比毛真值/V2-A 毛界冒充 Wald 三种错误 |
| Q3 | ε 每尾显式传入且只收精确 `Fraction`；CP 下界/上界与 K21 门槛全部用精确二项尾（含恰等），无浮点容差；`C_all` 逐重复全覆盖后跨重复计率（含弃权重复）；F 分母=K4 null 重复数、分子=最终 `enter_*`；original 99/100 NA、恰 100 判；点估计恰 `.80`/`.10` 均 WARN；K22 只对 V2-A、E0 排除、original NA 列出并说明分母 |
| Q4 | 三档六量逐位（8 字节）比较、层精确比较、差 1 ulp 即 INVALID 并停止；独立参考（较低点配额、Fraction 精确均值、80 位 Decimal 上包络、出口定向取整）不调核私有函数；期望值钉裁决三行表；`D=400` 回代已导出 radius 的 1 ulp 反例（`-0x1.583a76635d3a8p-5`）实测被拒；三档经真实决策入口均 A0 |
| Q5 | 本任务不改统计定义、冻结核或共同决策契约；D62 独审、分支 CI、合入归主会话（本任务不推送不合并） |
| Q6 | 验收读数表六列齐、表头绑定基线/实现提交/核与决策模块 blob（§3）；U1/D1/D2/成本倍数/K6/K23 逐行落实（成本倍数按原 null 旗标分别报 F 与开放率、倍数 1 记逐项复得；K6 诊断单独标记、真实 s 保留、g=(.10−c_j)/2、三档门值+异成本别名+反向开放键 A0、不充作主 F 上界）；改写后的负控制（L=.14→A0、L=.16→enter 未达门不入 F 分母、真值置换决定逐项相同、null 零开放+误开加分子）全部有测试 |
| Q7 | 九格由冻结条件规格（`WHITELIST_PAIRS × FEATURE_STATES`）提供并校验，缺格/多格/重复格 INVALID；回退层/`na` 空格/合法退化 `lower=a` 仍对原查询格 θ 计覆盖；比较按 `lower` 精确 binary64 值 |
| Q8 | 三项手算例齐：CP（k=1,n=2,ε=1/4 与恰等 .95/.05、全成全败零分母、99/100 NA、恰 .80/.10 及相邻整数）；六量三行+1 ulp 反例+三档 A0；U2-rand 分箱手例前三箱 2/2/1 与全部边点相邻整数及右尾 |
| Q9 | 直接父版红测留档 → 实现版绿测 → 未参与实现者独审（归主会话安排）→ 分支 CI → 合入；提交说明只写 diff 内内容（可附读数）；绑定 blob 与裁决一致（§0） |

## 5. D125 新名清单（`git grep -l -F -- '<名>' tests/`）

未改任何既有函数签名；新增名字的 grep 清单（只列新名，全部落在本任务两份测试文件内，除注明两处既有文件的无关同形串）：

- adapter：`FROZEN_COSTS_R`、`frozen_cost`、`support_mapping`、`rows_to_plan_rows`、`estimate_cell`、`estimate_sample`、`quote_from_lower`、`v2a_quote`、`recover_selection`、`SelectedCell`、`e0_net_rows`、`e0_fit`、`e0_estimate`、`e0_quote`、`k6_diagnostic_quote`、`COST_SOURCE_PREFIX`、`K6_DIAG_MARKER`、`K6_GROSS_GATE_R`、`ESTIMATOR_VERSION`、`E0_PROB_VERSION`、`E0_Z`、`E0_PRIOR_STRENGTH`、`E0_MIN_CELL`、`COST_UNIT` → 均 `tests/test_t236_adapter.py`（`quote_from_lower` 另见 `tests/test_t236_judge.py`）。**第二轮 N5 订正**：原版 `e0_estimate` 没有任何直接测试引用，只经 `e0_quote` 间接覆盖；第二轮起 `test_e0_replica_matches_frozen_product_wald[3/50/99/100]` 直接引用 `e0_estimate`，另列于此。第二轮新增公开名 `ControlEvidence`、`POOL_CELLS`、`ConditionRun.query_cells` 的测试引用均只在 `tests/test_t236_judge.py`；其余新增为模块私有名，无测试引用。完整 D125 表见 §9.5。**注**：`frozen_cost` 一名在 `tests/test_t121_production_adapter.py:170` 的既有用例名 `…_and_frozen_cost_kernel` 中以词片段形式出现——T121 既有内容、与本函数无关，未改动该文件。
- judge：`K23Invalid`、`DEFAULT_TIE_ORDER`、`REQUIRED_QUERY_CELLS`、`THRESHOLD_*`、`ORIGINAL_F_MIN_NULL_REPS`、`U2_FIX_DAYS`、`U2_RAND_PARENT_DAYS`、`U2_RAND_BIN_EDGES`、`U2_RAND_BIN_LABELS`、`U2_RAND_CP95_TAIL`、`U2_FIX_RULING_BITS`、`binomial_tail_ge`、`binomial_tail_le`、`clopper_pearson`、`cp_lower_at_least`、`cp_upper_at_most`、`k21_coverage_verdict`、`k21_f_verdict`、`u2_fix_reference_quotas`、`_reference_radius_upper`、`_reference_six`、`_directed_float`、`compare_six_bits`、`u2_fix_reconciliation`、`u2_fix_reference_lower_from_exported_radius`、`U2RandRep`、`u2_rand_bin`、`u2_rand_report`、`u2_rand_measurements`、`check_reps_unique`、`check_sample_canary`、`estimate_for_metering`、`check_coverage_cells`、`coverage_indicator`、`CoverageCount`、`c_all_count`、`FRatio`、`f_result`、`RepOutcome`、`build_outcome`、`u1_disclosure`、`d1_disclosure`、`d2_disclosure`、`decision_signature`、`cost_multiple_table`、`cost_multiple_report`、`k6_diagnostic_table`、`k6_diagnostic_report`、`e0_coverage_indicator`、`_synthetic_key`、`ConditionRun`、`condition_run`、`condition_summary`、`k22_summary` → 均 `tests/test_t236_judge.py`。**注**：`clopper_pearson` 一名在既有 `tests/test_p2_10_study.py` 中以同形串出现——旧 P2-10 研究文件的既有内容，未改动该文件。

## 6. 测试校准记录（随实现修绿；原题「均在测试文件」不准确——第二轮 N4：第 6、7 条是**实现改动**，不在 `37d9647..97e5601` 的测试 diff 里）

1. E0 净行断言：净 r 存在样本行 r 槽位（`gross_r` 字段），并按（局面, 动作, 结局）键取——原稿按（局面, 动作）键会把同格两行折叠。
2. CP 手例端点：`clopper_pearson` 返回精确分数端点，与 60 位十进制参照精确转分数比较（|差| ≤ 1e-40）；float 端点本身带 1 ulp，原稿的 `1e-25` float 容差不可达也不必要。
3. ε 类型门：`eps_tail=0`（int）→ `TypeError`（只收精确分数）；`Fraction(0)` → `ValueError`——原稿把两者都当 ValueError。
4. 多格夹具：`dict(**{tuple: …})` 非法，改赋值构造。
5. 披露函数契约：`cost_for_cell` 为可调用（原夹具误传映射）；`theta_for_cell` 为 `(outcome, cell)` 两参（真值逐重复，单一 cell 键无法定位 rep）。
6. 【实现改动，不在测试 diff 内】`K23Invalid` 增 `**extra` 可定位字段（`d=`、`source=` 等进消息）。
7. 【实现改动，不在测试 diff 内】`condition_summary` 向 `e0_coverage_indicator` 传成本映射（原稿误传访问器函数）。
8. 移除 `tests/test_t236_judge.py` 未用导入 `V2AResult`（T217 F401 全仓扫描命中，唯一守卫红点）。
9. wiring 用例补成本倍数断言（`multiplier_1_identity=True`、按原旗标的 `f.na=True`、`f.den=0`）。

## 7. 自报争议（冲突点、取舍与理由）

1. **K6 毛门的实现通道**：裁决 Q6 说"仅在临时调用中传门参数 `g=(.10−c_j)/2`"，但共用函数 `decide_timepoint` 的门是 `lower_net − GATE_MULTIPLIER·c_j ≥ 0`、`GATE_MULTIPLIER` 固定 2.0 不开放成参数——没有独立的"门参数"入参。取舍：按裁决同句的既定方案，用**单独标记的诊断报价**把门上成本临时替换为 `g`（`s ≥ 2g ⟺ L ≥ .10`），排序值 `s` 保留真实 `L−c_j`，原始行不动。这与裁决意图逐字相合，属"共用函数零改动"的一侧；记录在案供独审核。浮点细节：`c=.05/.02` 时 `2g` 与 `.10−c_j` 位等（除 2 精确），`c=.10` 时 `g=0`——三档 `.10` 恰等开门、低一 ulp 关门已验证。
2. **ε 的类型面**：任务书只要求"ε 只作显式入参"；实现进一步只收精确 `Fraction`（int/float 一律 `TypeError`）。理由：Q3 要求"精确二项尾或整数比比较，无浮点容差"，收 float 会在类型层引入显示精度歧义——按 fail-closed 一侧。
3. **K22 的"工件齐全且受支持、控制全过"落点**：本实现的 `controls_pass` 是调用方传入的布尔标志（决策级正负控制由定点用例承载）；逐行工件的**全清单核对、持久留证与续算**按裁决 Q6 K23 行的分工归 e。本实现的 K23 检查是装配与计量入口的可定位绊线，不是运行器全清单。
4. **U1 的 θ 访问器签名**：有限 H 真值逐重复，`theta_for_cell` 取 `(outcome, cell)` 两参——单一 cell 键无法定位 rep。裁决未钉签名；这是接口层取舍，理由是真值逐重复时任何单参方案都要么错配要么在计量对象里携带 θ（而计量记录对象刻意不携带真值字段）。
5. **成本倍数的 F 口径**：Q6 要求"分别报 F 与开放率"。`cost_multiple_report` 本体报 opens/reps；**F 用冻结世界的原 null 旗标**在 `condition_summary` 内对重判表计算（`f_result(重判表, 原旗标)`），未另设"加倍成本重定义无优势世界"的口径（§7 原文：若另以加倍成本重定义，须单列命名及分母——本实现没有做这个另立口径）。
6. **E0 复刻的拟合参数**（第二轮 B1 已改，原判断作废）：原记「`prior_strength` 来自模型文件」「`E0_MIN_CELL=1` 属更严侧」均不成立——产品 V1 以类常量 `LevelDecisionV1.PRIOR_STRENGTH=100`、`MIN_CELL=100` 拟合，V2 同值且模型文件里的值被强制等于类常量。现钉 `E0_PRIOR_STRENGTH=100`、`E0_MIN_CELL=100`（即产品类常量）；「保留 1」的条件性送裁项就此核销。
7. **三处核对无冲突**（任务书 §4 点名的可能冲突，逐一核过）：`PlanBook.finalize()` 的核形字典形状被 `rows_to_plan_rows` 直接接受（字段序=核位置序）；`ActionQuote` 无门参数——K6 按"诊断报价替换门上成本"通道（见争议 1）；`EstimatorSample.rep`——U2-fix 夹具 `rep=0` 且经 `check_sample_canary` 核对。

## 8. 本任务没有做的事

不跑矩阵、不跑彩排、不实现 e 的内容（运行器、种子与流、分片、逐行 manifest、预算加总、续算）；不重判 U3（只引用登记文件 `analytic_NO_GO`）、不写 g 的产品接线；不改签件 v2、方案 v4、T217 钉死五文件、`src/mt5quant/prob/`（含 `decision_v2.py`/`d61_v2a.py`——只调用）；不推送、不合并、不改 git 配置；不读真实数据、不联网、不连终端、不 `import MetaTrader5`、不 `pip install`；ε 未以任何预算值作默认（调用方显式传入）。执行边界：pytest 全部经互斥包装 `pytest_one.py` 前台串行（含一次前台调用因等锁超工具时限被截断后按原样经互斥包装重跑、未绕过）；一次后台挂起仅为让互斥等待跨过单次前台 10 分钟上限，运行本身仍是互斥包装一次一个；未结束任何非本人启动的进程。

## 9. 第二轮修复（2026-12-04；codex 2026-12-03 合并裁决 Q1；12-04 合并裁决 Q7 第 3 位）

### 9.1 对象、基线与提交链

- **对象与实际模型**：ZCode 执行子代理，未参与首轮评审与首轮实现（D62 独审另派，首选原独审人做增量复核）。模型 GLM-5.4、推理档位 max（按本人运行环境的声明如实转述，本人无法独立核验；以主会话的事后用量记录为准）。
- **基线**：直接父 `74c399130c475096eedf93f63902ba5bd214ff1f`（拒签记录提交；两份源码 blob 与原交付顶 `b6590d1` 相同——`adapter.py` `3c181dc36e48…`、`judge.py` `0a6fc84e39b6…`）。分支 `t236-d-round2` 在独立克隆里自该提交开；**未**把 main 并入本分支（main 此后的前移留主会话合入时处理）。
- **提交链**：`d6ee2bd`（红测：两份测试扩至 62 例 + 第二轮父红档，源码零改动）→ `344389a`（实现：只改两份源码，测试零改动）→ 本说明提交（只改本文档）。
- **改动文件**：`scripts/research/t236/adapter.py`、`scripts/research/t236/judge.py`、`tests/test_t236_adapter.py`、`tests/test_t236_judge.py`、本文档；另存 `docs/reviews/probes/2026-12-04-t236d-r2-parent-red.txt`。`src/mt5quant/prob/`、`scripts/research/t236/{gates,sparse,generator}.py`、T217 钉死文件与 `config/gates.toml` 零改动；冻结核、产品决策入口、真实数据与 e 的矩阵均不在实施范围。
- **UTC 时段**：起 2026-12-04T12:32:02Z；止时刻与推送结果见最终报告（本说明提交之后）。

### 9.2 文件与契约变化

| 文件 | 变化 | 对应 |
| --- | --- | --- |
| `adapter.py` | `E0_MIN_CELL` 1 → 100（`E0_PRIOR_STRENGTH` 保持 100）：正常入口 `e0_fit` 不传覆盖参数即用产品类常量，可见行少于 100 的格回退父级；`SelectedCell` 增 `lower_net`（E0 报价无毛下界记录列，被选下界即净界），`recover_selection` 照录。覆盖参数 `prior_strength`／`min_cell` 保留，只作对照 | B1 |
| `judge.py` | `condition_summary(run, *, eps_tail, controls_pass, control_evidence)`：`controls_pass` 必填且只收真正的 `bool`；新增 frozen dataclass `ControlEvidence(condition_key, role, run_id, artifact, entry_id, sha256)`，须指向本条件与本角色；摘要带 `controls_pass`（有效结果）、`control_evidence`、`control_failures`、`query_cells`。`k22_summary` 逐份核 `controls_pass` 为真正的 `bool` 且为 `True`、证据有效且指向该条件与角色；空摘要集合与重复（条件, 角色）键 → `K23Invalid` | B2、N10 |
| `judge.py` | 类型面：`_require_lower`（必需下界只收有限 binary64 `float`）、`_require_theta`（只收 `Fraction`）、`_require_cost`（`float` 或 `Fraction`）、`_normalize_cell`；`estimate_for_metering(sample, *, query, role=None)` 包 `OverflowError` 并留条件、角色、rep、查询格、期望与实得；`build_outcome`、U1／D1／D2、`cost_multiple_table`、`k6_diagnostic_table` 同样只收合法类型。`K23Invalid` 消息四个定位项恒在，尚无的项标 `n/a` | N7、N8 |
| `judge.py` | 显式查询清单：`condition_run(condition, reps, *, draw, tie_order, query_cells=REQUIRED_QUERY_CELLS)` 接收、校验（空、短、缺、重、多一律拒）并记入 `ConditionRun.query_cells` 与摘要；`coverage_indicator(lowers, thetas, *, query_cells, …)`、`check_coverage_cells(cells_present, *, expected_cells, …)`、`e0_coverage_indicator(net_lowers, theta_gross, costs, *, query_cells, …)` 改收必填关键字并先校验清单；净界工件须恰为清单，θ（E0 另有成本）须覆盖清单且只允许多出建池格 `POOL_CELLS`（`S2:A1` 三格）。零重复（含 null 角色）→ `K23Invalid("empty_reps")` | N9、N10 |
| `judge.py` | `d2_disclosure` 只对 original 报数（`applicable=True`），null 返回 `num=None、den=None、na=True、applicable=False`，混角色 → `K23Invalid("mixed_role")`；成本倍数 1 未逐重复得主决定的完整签名 → `controls_pass=False`，`control_failures` 定位条件、角色、rep 与两侧签名；`compare_six_bits` 两侧都必须带 `layer` 键 | N11、N12、N14 |

签名或调用方式变化的名字、新名与 D125 引用见 §9.5。

### 9.3 动作层说明（D129 Q5 第 4 项；原文直接写入）

> 动作层按动作和全局计划日聚合。同一动作在两个局面的同一日共用一个日权重，该日至少有一行可见即计一个可见日。独审判别例为两局面合计 10 行、5 个计划日、5 个可见日。一局面在其中一天缺一行、另一局面仍可见时，仍为 10 行、5 个计划日、5 个可见日，缺失数为 1。结果分别保留原查询格、实际回退层、计划日数和可见日数。`ActionQuote.n_obs` 在 V2-A 报价承载计划日数，可见日数由关联的核结果取得。`C_all` 始终同原查询格的 `θ_c` 比较。

- **两列来源**（计划 2 日、可见 1 日的夹具钉住）：`adapter.v2a_quote` 把核的 `target_days` 写入 `ActionQuote.n_obs`（计划日数）；可见日数在关联的 `V2AResult.cell.visible_days`（报价行没有这一字段）。实际回退层照录在 `ActionQuote.layer`，原查询格由报价的局面／动作／特征与成本来源串找回。
- **`C_all` 对原查询格的 θ**：`condition_summary` 逐重复按本条件的显式清单取**原查询格**的 θ，与按原查询格键存放的九个毛下界比较，不读核选的层。
- 测试：`test_action_layer_merges_situations_by_day_and_quote_day_columns`（读数见 §3「第二轮 动作层两列来源」行）。e 须在行定义与输出里区分原查询格与实际回退层。

### 9.4 读数：直接父红、修后绿、变异红、整文件回归

全部 pytest 经任务书给的互斥包装 `pytest_one.py` 前台串行、一次一份、明确的文件清单；`PYTHONDONTWRITEBYTECODE=1`、`-p no:cacheprovider`；时间为系统时钟 UTC。变异在 `git archive 344389a` 导出的独立副本上做（每场一份、按「恰匹配一次」的原文替换、只差被变异的一个文件），不建 worktree。

| 场 | 对象 | 读数 | 等锁／用时 | UTC |
| --- | --- | --- | --- | --- |
| 父基线 | 原 38 例在父提交 `74c3991` 的两份源码上 | `38 passed in 9.13s` | 等锁 0 秒；墙钟 11 秒 | 12:37:32 – 12:37:43 |
| 直接父红（存档） | 本轮 62 例在父提交 `74c3991` 的两份源码上（源码即父版） | `23 failed, 39 passed in 21.18s`，rc=1；逐例首败行与即绿的 5 例在父红档 | 等锁 0 秒；墙钟 23 秒 | 14:01:48 – 14:02:11 |
| 修后绿（同批测试） | 本轮 62 例在实现提交 `344389a` 上 | `62 passed in 21.24s`，rc=0 | 等锁 0 秒；墙钟 23 秒 | 14:03:04 – 14:03:27 |
| 变异 B1-a「100 改回 1」 | `E0_MIN_CELL = 1` | **杀**：`5 failed, 57 passed`——`test_e0_fit_constants_match_product_wald_v1_v2_and_gate`、`test_e0_replica_matches_frozen_product_wald[3/50/99]`、`test_e0_fifty_row_all_win_cell_flips_from_open_to_parent_abstain` | 等锁 0 秒；墙钟 23 秒 | 14:13:04 – 14:13:27 |
| 变异 B1-b「先验强度改为 50」 | `E0_PRIOR_STRENGTH = 50` | **杀**：`6 failed, 56 passed`——上列 5 例加 `test_e0_replica_matches_frozen_product_wald[100]` | 等锁 0 秒；墙钟 23 秒 | 14:13:43 – 14:14:06 |
| 变异 B2-a「删类型核对」 | 去掉 `condition_summary` 的 bool 类型门、`k22_summary` 对 `controls_pass` 只做真值判断 | **杀**：`2 failed, 60 passed`——`test_condition_summary_controls_pass_is_required_true_bool`、`test_k22_control_evidence_gate` | 等锁 0 秒；墙钟 20 秒 | 14:14:25 – 14:14:45 |
| 变异 B2-b「删证据核对」 | `condition_summary` 接受缺失／非法证据、`k22_summary` 不核证据 | **杀**：`3 failed, 59 passed`——`test_control_evidence_is_required_traceable_to_condition_and_role`、`test_k22_control_evidence_gate`、`test_k22_end_to_end_pass_requires_valid_control_evidence` | 等锁 0 秒；墙钟 21 秒 | 14:15:14 – 14:15:35 |
| 变异 B3-M04「用显示浮点区间比门」 | `cp_lower_at_least`／`cp_upper_at_most` 改为 `float(clopper_pearson(...))` 与 `float(p0)` 比较 | **杀**：`1 failed, 61 passed in 125.00s`——`test_cp_exact_gate_equality_and_hairline_beyond_threshold`（变异体每次门槛都走 160 步精确二分，用时由 21 秒增至 125 秒） | 等锁约 21 分钟（包装等待行 29 条，另一会话的 T234 测试持锁）；墙钟 1397 秒，单次调用 23 分 16 秒 | 14:16:18 – 14:39:34（pytest 实际执行自 14:37:28） |
| 变异 B3-X14「用点估计判 PASS」 | K21 的 PASS 改看 `k/n ≥ .95`／`k/n ≤ .05` | **杀**：`1 failed, 61 passed in 19.01s`——`test_k21_pass_is_decided_by_cp_bound_not_point_estimate` | 等锁 0 秒；墙钟 20 秒 | 14:40:24 – 14:40:45 |
| 变异 N12（补充）「倍数 1 控制不强制」 | 签名失配不再计入 `control_failures` | **杀**：`1 failed, 61 passed in 18.94s`——`test_multiplier1_signature_mismatch_fails_controls_with_location` | 等锁 0 秒；墙钟 20 秒 | 14:41:32 – 14:41:52 |
| 整文件回归（D128） | `test_t236_generator.py`、`test_t236_sparse.py`、`test_prob_decision_v2.py`、`test_d61_v2a.py`、`test_t209_terminal_guard.py`、`test_t217_static_gate.py`、`test_repo_hygiene.py`（工作树＝`344389a` 加本说明的未提交修订；源码与测试未再改） | `288 passed, 3 skipped in 34.71s`，rc=0（3 个 skip 为 T217 的本机无 ruff 项，按该测试自身规则跳过，CI 上实跑）；逐文件计数 `test_t236_generator` 34、`test_t236_sparse` 44、`test_prob_decision_v2` 36、`test_d61_v2a` 94、`test_t209_terminal_guard` 37、`test_t217_static_gate` 35、`test_repo_hygiene` 11，合计 291＝288＋3，与首轮读数相同 | 等锁 0 秒；墙钟 37 秒 | 14:42:18 – 14:42:55 |
| 入库卫生（暂存本说明后） | `tests/test_repo_hygiene.py` | `11 passed in 9.44s`，rc=0；加入本行之后对最终文件再用同一扫描函数 `scan_text` 直接复核，命中 0 | 等锁 0 秒；墙钟 11 秒 | 14:45:14 – 14:45:25 |

变异两侧的实际值（同一探针在干净副本与变异副本上各跑一次；探针不是 pytest）：

| 变异 | 干净侧 | 变异侧 |
| --- | --- | --- |
| B1-a | 50 行格：`n_obs=350`、净界位串 `3fa5a2d303472456`（`0.04225787558568388`）、`A0/A0_ev_below` | `n_obs=50`、`3fd04774face7a48`（`0.2543613862307308`）、`enter_A1`——回到原钉值的格层开门 |
| B1-b | 100 行格：`3fdfe9808afbac3c`（`0.4986268384224706`）；50 行格：`3fa5a2d303472456` | 100 行格：`3fe452aff0b1b040`；50 行格：`3fa5a2d30347244e`——与冻结产品路径位不等 |
| B2-a | `condition_summary(…, controls_pass="yes")` → `TypeError`；`k22_summary` 记 `controls[c1]='yes'（须为真正的 bool）` | 接受并记 `controls_pass=True`；`k22_summary` 不记类型失败 |
| B2-b | 证据为 `None` → `TypeError`；`controls_pass=True` 而无证据的摘要 → `pass=False`、`controls[c1]=evidence_missing` | 接受、摘要 `control_evidence=None`、`controls_pass=True`；同一摘要 → `pass=True`（fail-open） |
| B3-M04 | `cp_lower_at_least(100,100,ε,19/20+10^-30)=False`、`cp_upper_at_most(0,100,ε,1/20−10^-30)=False` | `cp_lower_at_least(100,100,ε,19/20+10^-30)=True`、`cp_upper_at_most(0,100,ε,1/20−10^-30)=True`——发丝在 binary64 下与门槛不可辨，浮点比较把界外的门槛判成通过 |
| B3-X14 | `k21_coverage_verdict(95,100,ε=1/160)="WARN"`、`k21_f_verdict(5,100,ε=1/100)="WARN"` | `k21_coverage_verdict(95,100,ε=1/160)="PASS"`、`k21_f_verdict(5,100,ε=1/100)="PASS"`——点估计恰在 PASS 线上即判 PASS |
| N12（补充） | 替身让 rep 1 的倍数 1 表不复得：`controls_pass=False`、`control_failures` 1 条 | `controls_pass=True`、`control_failures` 0 条——签名失配只被记录、不被强制 |

### 9.5 D125 引用与整文件读数

对每个改签名、改调用方式或新增的名字执行 `rg -l -F -- '<名>' tests/`，并补查导入别名、模块限定调用、monkeypatch 与测试替身。

| 函数或名字 | 直接引用文件 | 间接或同名命中及理由 | 实际跑过的全文件 |
| --- | --- | --- | --- |
| `E0_MIN_CELL`、`E0_PRIOR_STRENGTH`、`e0_fit`、`e0_estimate`、`recover_selection`（adapter） | `tests/test_t236_adapter.py` | 无。`e0_estimate` 原版无直接引用，第二轮起由 `test_e0_replica_matches_frozen_product_wald` 直接引用（N5） | `tests/test_t236_adapter.py` |
| `SelectedCell`（增字段） | 无 | 无测试按名引用；经 `recover_selection` 的返回值间接覆盖（`sel.situation` 等属性断言在 `test_recover_selection_distinguishes_situations_same_enter_reason`） | 同上 |
| `condition_summary`、`k22_summary`、`coverage_indicator`、`check_coverage_cells`、`e0_coverage_indicator`、`condition_run`、`estimate_for_metering`、`compare_six_bits`、`d2_disclosure`、`cost_multiple_table`、`k6_diagnostic_table`、`build_outcome`、`u1_disclosure`、`d1_disclosure`、`u2_rand_measurements`、`u2_fix_reconciliation`、`ControlEvidence`、`ConditionRun`、`K23Invalid`、`query_cells`、`expected_cells`、`control_evidence`、`controls_pass`（judge） | `tests/test_t236_judge.py` | `POOL_CELLS`：`tests/test_t236_judge.py` 里的同名命中是测试自己定义的本地常量（独立表达建池格），不引用模块的 `jd.POOL_CELLS` | `tests/test_t236_judge.py` |
| `_require_lower`、`_require_theta`、`_require_cost`、`_normalize_cell`、`_validate_query_cells`、`_checked_world_lowers`、`_control_evidence_dict`、`_evidence_problem`、`_summary_field`、`_mapping_cells`、`_check_mapping`、`_check_truth_superset`、`_outcome_location`、`_brief` | 无 | 模块私有名，经公开入口的行为间接覆盖 | — |
| 导入别名与模块限定调用 | 两模块的导入者只有 `tests/test_t236_adapter.py`（`adapter as ad`）与 `tests/test_t236_judge.py`（`adapter as ad`、`judge as jd`）；`tests/test_t236_generator.py` 只导入 `generator`；`src/` 下无文件导入这两个研究模块；无 `importlib` 装载、无模块限定调用 | — | — |
| monkeypatch 与测试替身 | 一处：`test_multiplier1_signature_mismatch_fails_controls_with_location` 用 `monkeypatch.setattr(jd, "cost_multiple_table", …)` 让 rep 1 的倍数 1 表不复得主决定（pytest 的 monkeypatch 自动复原） | — | `tests/test_t236_judge.py` |
| `clopper_pearson`（同名异函数） | 无（本轮未改其签名） | `tests/test_p2_10_study.py` 的 `test_clopper_pearson_vs_exact_bisection` 调的是 `scripts/p2_10_study.py` 的 `clopper_pearson_lb`／`_ub`（经 `importlib` 装载 `p2s`，浮点 `qbeta` 实现），与 `judge.clopper_pearson`（精确分数）同名异函数、互不引用 | 未跑（无真实引用） |
| `frozen_cost`（词片段） | 无 | `tests/test_t121_production_adapter.py:170` 的用例名 `…_and_frozen_cost_kernel`，T121 既有内容，与本函数无关 | 未跑（无真实引用） |

沿 D128 实际跑过的整文件：核心两份 `tests/test_t236_adapter.py`、`tests/test_t236_judge.py`（在实现提交 `344389a` 上，62 passed）；回归与三守卫七个文件见 §9.4 末行。未跑全量套件，未跑 `tests/test_demo_run_ps1.py`、`tests/test_t209_terminal_keeper.py`、`tests/test_p2_10_study.py`。

### 9.6 N1–N17 核销表

| 项 | 处置 | 落点 |
| --- | --- | --- |
| N1 | §3「Q2 E0 复刻」「Q3 CP 与 K21」两行的绝对值改写为 `abs(…)`／`abs(lo−19/20)`，恢复六列（逐行核：各 7 个竖线） | §3 |
| N2 | `0.14−0.05` 的读数更正为 `0.09000000000000001` | §3 |
| N3 | 实现（修后实测不变）`0.48349364905389025`（`3fdef18f58a0a676`）与浮点手算式 `0.48349364905389036`（`3fdef18f58a0a678`）分列，`abs(差)`=1.11e-16 | §3 |
| N4 | §6 标出第 6、7 条为实现改动 | §6 |
| N5 | §5 如实记原版 `e0_estimate` 无直接测试引用、经 `e0_quote` 间接覆盖；第二轮的直接引用另列 | §5、§9.5 |
| N6 | 登记结案：§3 的回归读数 `288 passed, 3 skipped` 取于中间树（原文自述），最终独审读数以评审记录 `docs/reviews/2026-12-03-t236-d-review.md` 第八节为准 | §3 运行读数段 |
| N7、N8 | 并入计量入口：类型面与定位（§9.2） | `judge.py`、§9.4 |
| N9 | E0 与 V2-A 用同一冻结清单校验；缺、重、额外格与缺 θ／成本；空集或短清单不得因 `all` 得真；建池格合法 | `judge.py`、§9.4 |
| N10 | d 侧：空摘要集合、重复条件／角色键拒绝；正常计量入口接收、校验并记录显式清单。e 侧（预期键集逐项核缺、重、多与工件身份）不在本轮实施范围 | `judge.py`、§9.2 |
| N11 | D2 对 original 报数，null 明记不适用 | `judge.py`、§9.4 |
| N12 | 成本倍数 1 的签名失配使控制失败并在摘要定位 | `judge.py`、§9.4 |
| N13 | 登记结案：保留 D128 独立位串表与核 blob 约束 | §2.5 |
| N14 | 六量对照缺 `layer` 或层不符均 INVALID | `judge.py`、§9.4 |
| N15 | 登记结案：正式 K6 诊断固定 `.10R`，自由参数的其他取值不作为签准口径 | §2.4 |
| N16 | 三档成本都验 `.10R` 及其上下相邻 binary64，补齐 `S1:A2`、`S2:A2` 上侧 | §3、`tests/test_t236_adapter.py` |
| N17 | 交 e 的预算前置（见下），本轮不改显示算法 | 本节 |

**N17（交 e 的预算前置）**：原评审对显示区间实测 `n=250` 约 27.6 秒，更大样本在给定限时内未返回；判定谓词（K21 实际走的精确尾比较）快得多（`n=2500, k=2000` 约 0.39 秒）。e 须分报精确判界与显示区间的**次数、耗时和预算**；显示算法若作任何调整，另附精度对照；K21 继续用精确判据（`cp_lower_at_least`／`cp_upper_at_most`），不得改为拿 `clopper_pearson` 的显示端点作浮点比较（B3-M04 变异即此错法，已被杀）。

### 9.7 自报争议、未做与遗留

1. **任务书 B1 钉值未复现（夹具未入记录）**。任务书与原评审记「50 行全胜目标格：原来 `n=50 / 0.32153339743286535 / enter_A1` → 父级 `n=350 / 0.008600982792375422 / A0_ev_below`」，但原探针 P6b 的夹具构造未入评审记录、探针目录已删，本人用五个结构化模型族反推均不能复现这几个数。本轮改用自建夹具（目标格 `S1:A1/f0` k 行全胜毛 1.0；同父格 `f1` 另 300 行＝100 胜 1.0、100 负 −1.0、100 平 0.0），四档的**定性结论与任务书逐项一致**：50 行格由格层 `n_obs=50`、`enter_A1` 变为父级 `n_obs=350`、`A0_ev_below`；3 行格父级 `n_obs=303`；99 行格父级 `n_obs=399`；100 行格两路径同为格层、逐位相同。读数本身不同（见 §3「第二轮 B1 E0 对拍」行）。原独审人可用其原夹具复核：修后代码即产品参数，应复得其钉值。
2. **父红里四例落在接口边界**。`test_k22_summary_v2a_only_and_e0_excluded`、`test_condition_run_and_summary_small_wiring`、`test_control_evidence_is_required_traceable_to_condition_and_role`、`test_multiplier1_signature_mismatch_fails_controls_with_location` 在父版上红于测试辅助函数构造 `ControlEvidence` 处（父版无此类型），不是红在行为断言；其断言级判别力由变异红证明（B2-a、B2-b；N12 另补一场「倍数 1 控制不强制」变异，任务书未点名）。其余 19 例的红落在预定断言上（父红档逐例列首败行）。
3. **`e0_fit` 的覆盖参数保留**。任务书写「正常入口固定 100／100」，本人取「缺省绑定产品类常量、覆盖参数只作对照」的读法，与 N15 对 `gross_gate` 的处置同形；若裁决要求删掉覆盖参数，是一处签名改动（无测试按名传覆盖参数，只有本轮的对照用例传 `min_cell=1`）。
4. **`ControlEvidence` 增了 `run_id` 字段**。任务书的例子是「带条目标识的工件路径及摘要」；「可追到本次运行」本人用显式的运行号字段落实（另加条目标识与 SHA-256）。d 只核非空白与形态，对象、哈希与控制结果由 e 核。
5. **记录列的一处既有差异（未改，登记供 e 对账）**：E0 报价的 `prob_version="wald-v1"`；产品 V2 的报价记 `prob_version=PROB_VERSION_V2`、`estimator_version="wald-v1"`。不在本轮处置表内。
6. **未做与遗留**：不跑矩阵、不跑彩排；不改 `clopper_pearson` 的显示算法（N17 只交预算前置）；`k22_summary` 不能发现「缺条件」（归 e 按冻结 manifest 核预期键集）；原评审第五节记的 `u2_rand_bin(1.0)` 抛 `ValueError` 而非 `TypeError`、`check_reps_unique` 不拒负数或不连续的 rep 号、`u2_rand_report` 不校验父格 N、适配器接受 `lo == hi` 的支持——不在本轮处置表内，未改；首轮存活变异 M03、X01、X07、X11、X22、X40 不在本轮必修表内，未逐一处置（X01「`n_obs` 改记可见日数」按断言可被本轮的动作层两列用例杀，本人未实跑该变异）。
7. **执行说明**：一次纯 Python 的夹具反推脚本（不是 pytest）超过前台 600 秒被工具自动转后台，本人当即用 TaskStop 停掉该自建任务，未补杀任何进程；M04 变异场等锁见 §9.4。全程未结束任何不是本人刚启动的直接子进程。
