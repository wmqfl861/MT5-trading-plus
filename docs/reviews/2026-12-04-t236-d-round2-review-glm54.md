# 2026-12-04（UTC）· T236-d 第二轮修复独立评审（D62，Spec／Quality 双栏；增量复核）：**签出**——B1／B2／B3 与 N1–N17 逐项相符，任务书点名的六场变异全杀；B1 的浮点钉值因原夹具未入记录而不可复现（定性翻转成立，送 codex 备案）；无阻断

- **评审人**：ZCode 执行子代理，D62 独立评审人（增量复核）。**未参与首轮实现、首轮评审与本轮实现；原独审人不可续派，由本人承接同一验收表。**
- **评审模型与思考等级**：模型 GLM-5.4、思考等级 max（按本人运行环境的声明如实转述，本人无法独立核验）。
- **接续点与被审提交**：接续点（直接父）`74c399130c475096eedf93f63902ba5bd214ff1f`（首轮拒签记录）。被审分支 `t236-d-round2` 顶 `774562b6777f5c43d1705dc8174415ea3cbfb08b`，提交链 `d6ee2bdd532eb0c6d23e8e3645f9fa070069ef50`（红测与第二轮父红档）→ `344389af4f29a78da03a4e2601c481af95805fcf`（实现）→ `774562b6777f5c43d1705dc8174415ea3cbfb08b`（说明）。与 main 的合并基 `4a07c62e5a7dd04b5ecbdc0799838766358f1c4c`；main 未并入分支（自合并基起分支上的 7 个提交均不可从 main 到达）。
- **会话标识（脱敏，可回查）**：`sess_subagent_agent_23276361…950b`。
- **评审 UTC 时段（2026-12-04，系统时钟）**：14:52:22Z 开工；评审临时目录建立于 14:55:27Z；取证止于 16:48Z；本记录的入库卫生测试 16:57:59–16:58:10Z；提交与推送在其后数分钟内（精确时刻见最终报告）。
- **依据原文**：codex 2026-12-03 合并裁决 `docs/reviews/2026-12-03-d129-batch3-codex-ruling.md`（两份裁决文件只在 main 上，取自克隆内 main `8f20fb5306b8…` 的 blob `564b1eeadf61…`）第 15–22 行「各任务书共用派发条款」与第 24–51 行「Q1 T236-d 第二轮修复任务书」；codex 2026-12-04 合并裁决 `docs/reviews/2026-12-04-d129-batch4-codex-ruling.md`（blob `1a27526d3ed9…`）Q7 第 3 行；首轮评审记录 `docs/reviews/2026-12-03-t236-d-review.md`（`74c3991`）；实现说明 `docs/research/t236-d-adapter-judge.md`；第二轮父红档 `docs/reviews/probes/2026-12-04-t236d-r2-parent-red.txt`。
- **基线核对**：克隆后 `git rev-parse HEAD` = `774562b6777f5c43d1705dc8174415ea3cbfb08b`、`git status --porcelain` 为空；`git diff --name-only 74c3991 774562b` 恰为任务书允许的六个文件；冻结核 `src/mt5quant/prob/decision_v2.py` blob `a352fe03…`、`d61_v2a.py` blob `aa58e328…` 与裁决 Q9 绑定一致；T217 钉死五文件与 `config/gates.toml` 在 `74c3991` 与 `774562b` 两处 blob 相同，`src/`、`config/` 下零改动（第七节）。

## 结论

**签出。** Spec 栏与 Quality 栏均通过：B1、B2、B3 三项必修逐条读数相符，N1–N17 按核销表落实，动作层说明与裁决原文逐字相同；直接父红 `23 failed / 39 passed` 与修后 `62 passed` 本人复得，任务书点名的六场变异（「100 改回 1」「先验强度 50」「删类型核对」「删证据核对」、M04、X14）全部被杀并取到两侧实际值。唯一未逐位复得的是 B1 钉值 `0.008600982792375422`：它出自首轮评审未入记录的夹具，本人按四族结构反推均不能重建，结论为「钉值的具体数字不可复现，定性翻转成立」（第三节 (a)），送 codex 备案，不构成阻断。

| 栏 | 结论 | 要点 |
| --- | --- | --- |
| Spec | **通过** | B1：常量 100／100 与 V1、V2 类常量及 `gate.EXPECTED_ACCEPTANCE_CONSTANTS` 相等；冻结产品拟合、查表、`ev_lower` 与共用决策入口独立对拍成立；98／99 行回退父级、100／101 行取格层；逐原行扣成本位等、报价保留净界；50 行全胜格由 `min_cell=1` 时的 `n=50 / enter_A1` 翻为 `n=350 / A0_ev_below`。钉值数字不可复现（第三节 (a)）。B2：`controls_pass` 与 `control_evidence` 均为必填关键字，只收真正的 `bool`；36 个反例无一获得 K22 PASS；正对照通过。B3：ε=(19/20)^100 的四个恰等／发丝读数与本人独立精确尾一致，`95/100` 与 `5/100` 均 WARN。N1–N17 逐项相符 |
| Quality | **通过** | 父红 23 例中 14 例红在预定断言、9 例落在接口边界（5 例 `query_cells` 签名 TypeError、4 例构造 `ControlEvidence` 的 AttributeError）；后 9 例里带新断言内容的 6 例，判别力由变异红证明——实现者的 B2-b、N12 覆盖 2 例，本人补做的六场 Q-* 变异覆盖其余 4 例（第二节）。本人共跑 20 场变异：15 场被杀，5 场存活全部是首轮遗留且不在本轮验收表内的 M03、X07、X11、X22、X40。计量入口拒绝面 17/17 带定位拒绝；`K23Invalid` 四个定位项恒在；显式清单先校验后记录。提交说明只写 diff 内内容；说明 §3／§9 与代码一致，另有三处首轮文字未随第二轮更新（非阻断） |

**须送 codex 的事项（1 项，不阻签出）**：争议点 (a)。判别条件：若 codex 认定 B1 的浮点钉值是硬性验收条件，须由原独审人补出能产出 `n=350 / 0.008600982792375422 / A0_ev_below` 的行构造，并在修后顶上逐位复得；在此之前该项按「数字不可复现、定性翻转成立」登记。

**阻断清单**：无。

## 一、Spec 栏逐项读数（对照验收表第 24–51 行）

### 1.1 B1　E0 复刻产品 Wald

| 验收点 | 读数 | 证据 |
| --- | --- | --- |
| `E0_MIN_CELL=100`、`E0_PRIOR_STRENGTH=100` | `ad.E0_MIN_CELL == LevelDecisionV1.MIN_CELL == LevelDecisionV2.MIN_CELL == EXPECTED_ACCEPTANCE_CONSTANTS["min_cell"] == 100`；`E0_PRIOR_STRENGTH` 对三处同样 `== 100`；登记值 `{min_cell 100, prior_strength 100, lb_z 1.0, threshold_mult 2.0}`；`e0_fit` 的两个覆盖参数为仅关键字、缺省在定义时绑定模块常量，拟合出的表记 `(prior_strength, min_cell) = (100, 100)` | `test_e0_fit_constants_match_product_wald_v1_v2_and_gate`；本人探针 8 项检查全过。附带：`E0_Z=1.0` 与 `LevelDecisionV2.LB_Z` 相等（任务书未要求对照，测试未钉，见非阻断 O-9） |
| 冻结产品拟合、查表、`ev_lower` 与共用决策入口独立对拍 | 测试的独立路径不经适配器 E0 函数（逐行扣 b 的冻结成本 → `ProbTable.fit` 取 V1 类常量 → `lookup` → `ev_lower(z=V2.LB_Z)` → 手造报价 → `decide_timepoint`），四档逐项相同。本人另写不抄实现的 Wald 复算（`Fraction` 精确求和、60 位开方），四档与适配器读数的绝对差为 6.9e-17、1.4e-16、8.3e-17、5.6e-17——都在双精度逐步舍入的量级内（`k=50` 一档有相消，故 ulp 数偏多而绝对差仍为 1.4e-16），层一致 | `test_e0_replica_matches_frozen_product_wald[3/50/99/100]`；本人探针 |
| 四档读数（实现者夹具：目标格 `S1:A1/f0` k 行全胜毛 1.0；同父格 `f1` 另 300 行＝100 胜 1.0、100 负 −1.0、100 平 0.0） | k=3：`n_obs=303`、位串 `bfb825b3b6795cad`（−0.09432528691228255）、`A0/A0_ev_below`、无所选键；k=50：`350`、`3fa5a2d303472456`（0.04225787558568388）、`A0/A0_ev_below`、无所选键；k=99：`399`、`3fc360da8eb67291`（0.15139324158089498）、`enter_A1`、所选键为该格键；k=100：`100`、`3fdfe9808afbac3c`（0.4986268384224706）、`enter_A1`。`min_cell=1` 对照：k=50 得 `50`、`3fd04774face7a48`（0.2543613862307308）、`enter_A1` | 同上；`test_e0_fifty_row_all_win_cell_flips_from_open_to_parent_abstain`；本人两侧取值探针 |
| 99 行回退、100 行取格层 | 冻结 `lookup` 语义下：k=98、99 → 父级（`n=398`、`399`）；k=100、101 → 格层（`n=100`、`101`） | 本人探针 |
| 50 行全胜格的翻转 | `min_cell=1`：`n=50 / enter_A1`；产品参数：`n=350 / A0_ev_below`——决定翻转成立。任务书钉的 `0.32153339743286535 → 0.008600982792375422` 两个数不可复现（第三节 (a)） | 同上 |
| 逐原行扣成本、报价保留净界 | 四个局面动作对（`.05`、`.02`、`.10`、`.05`）各扣各的成本，净 r 位等 `gross − c_j`；缺失行不进 E0；`FROZEN_COSTS_R` 与 `float(PAIR_COSTS)` 逐对相等。报价 `lower_net` 位等 `ev_lower(est)`，不等于再扣一次成本的值；`c_j` 为冻结成本；共用入口门 `净界 ≥ 2c_j` 与决定一致 | `test_e0_net_rows_deduct_own_pair_cost_once`；本人探针 |
| 变异「100 改回 1」「先验强度 50」 | 均被杀（第二节） | 本人复施 |

### 1.2 B2　K22 的控制证据

| 验收点 | 读数 |
| --- | --- |
| `controls_pass` 必填关键字、只收真正的 `bool` | 签名 `condition_summary(run, *, eps_tail, controls_pass, control_evidence)`：后三个仅关键字、无缺省、无 `**kwargs`。漏传 `controls_pass`、漏传证据、按位置传、漏传 ε 均 `TypeError`。`True`、`False` 接受；`'yes'`、`'True'`、`''`、`1`、`0`、`2`、`1.0`、`0.0`、`None`、`[True]`、`(True,)`、`{'v': True}`、`b'1'`、NumPy 布尔两种、`Decimal`、`Fraction`、复数共 18 个非 `bool` 值全部 `TypeError` |
| 摘要携带可追到该条件、角色和本次运行控制记录的引用 | `ControlEvidence(condition_key, role, run_id, artifact, entry_id, sha256)`：六字段须为非空白字符串、角色须 `original`／`null`、`sha256` 须 64 位小写十六进制（15 种坏值 `ValueError`，含空白、大小写、63／65 位、非法角色与非字符串字段）；须指向本条件与本角色，否则 `K23Invalid("control_evidence_mismatch")`，带 `condition_key`、`role`、`expected`、`actual`。六字段映射同样接受并重新校验；缺字段、多字段、`None`、字符串、列表 `TypeError`。摘要的 `control_evidence` 逐字段等于传入证据，`controls_pass` 为真正的 `bool` |
| `k22_summary` 同样校验 | 36 个反例全部 `pass=False` 且带失败标记：`controls_pass=False`；`'yes'`、`1`、`1.0`、`None`、`[True]`、`0`、`'True'`；缺 `controls_pass`；缺 `control_evidence`；旧摘要（两字段都无）；五个字段各取空白与空串共 10 种；坏摘要 5 种；证据为 `None`、字符串、列表、整数、缺字段映射、多字段映射、指向别的条件、别的角色、非法角色、非字符串字段。空摘要集合与空元组 → `K23Invalid("empty_summaries")`；重复（条件, 角色）→ `duplicate_condition_key`；非映射摘要、非法角色、缺条件键、缺 `coverage`／`f` 各给对应 `K23Invalid` |
| 正反对照 | 正对照：其余条件满足的摘要 `pass=True`、`failures=[]`。端到端：null 角色 G 块 N=6、100 个重复在 ε=(19/20)^100 下 `coverage={k:100,n:100,PASS}`、`f={0,100,PASS}`、`controls_pass=True` → `pass=True`；`controls_pass=False` → `pass=False`、`failures` 恰为 `controls[…]=False`；声称全过而无证据 → `TypeError` |
| 删类型核对、删证据核对各打红 | 均被杀（第二节） |

### 1.3 B3　精确 CP 与 K21

| 读数 | 修后顶（精确二项尾） | 本人独立精确尾（`math.comb` + `Fraction` 直接求和） |
| --- | --- | --- |
| `cp_lower_at_least(100,100,ε,19/20)` | `True` | 尾概率 `== ε`（`p^100`） |
| 同上，`19/20+10^-30` | `False` | 尾概率 `> ε` |
| 同上，`19/20−10^-30` | `True` | 尾概率 `< ε` |
| `cp_upper_at_most(0,100,ε,1/20)` | `True` | 尾概率 `== ε`（`(1−p)^100`） |
| 同上，`1/20−10^-30` | `False` | 尾概率 `> ε` |
| 同上，`1/20+10^-30` | `True` | 尾概率 `< ε` |
| `k21_coverage_verdict(95,100,ε=1/160)` | `WARN` | 点估计 `19/20`，`P(X≥95｜19/20) > 1/160`，不在 PASS；点估计不低于 `.80` |
| `k21_f_verdict(5,100,ε=1/100)` | `WARN` | 点估计 `1/20`，`P(X≤5｜1/20) > 1/100`，不在 PASS；点估计不高于 `.10` |

六个门槛值转成 binary64 后只剩 `0.95`、`0.05` 两个不同的值（发丝在显示精度下不可辨）。模块的 `binomial_tail_ge`／`le` 在上述各点与本人的和逐位相等。M04、X14 施加后均红（第二节）。

### 1.4 N1–N17 逐项

| 项 | 读数 |
| --- | --- |
| N1 | 说明 §3 表 28 行（含表头与分隔行）未转义竖线均为 7 个（六列），逐行核过 |
| N2 | §3 写 `0.09000000000000001`；本人复得 `repr(0.14 − 0.05) = '0.09000000000000001'` |
| N3 | 修后实测：实现输出 `0.48349364905389025`（位串 `3fdef18f58a0a676`），测试的浮点手算式 `0.48349364905389036`（`3fdef18f58a0a678`），`abs(差)` = 1.11e-16；说明里两个数与位串分列 |
| N4 | §6 标题与第 6、7 条均标「实现改动，不在测试 diff 内」 |
| N5 | §5 如实记原版 `e0_estimate` 无直接测试引用（父 `74c3991` 的 `tests/` 里零命中）；第二轮 `tests/test_t236_adapter.py:463` 直接引用 |
| N6、N13、N15 | 说明里登记结案（§3 运行读数段、§2.5、§2.4、§9.6） |
| N7、N8 | 计量入口类型面与 `K23Invalid` 定位，见第二节 2.4 |
| N9 | E0 与 V2-A 共用 `_validate_query_cells`：空、短、缺、重、多、非法形态一律 `K23Invalid`；缺 θ／缺成本定位到格；建池格 `S2:A1` 三格随真值全集合法出现；其余额外键 `extra_theta`／`extra_cost`。空下界工件落在 `missing_cell`，空清单得真不可能 |
| N10 | d 侧：空摘要集合、重复（条件, 角色）键拒绝；`condition_run` 接收、校验并记录显式清单（乱序照录，摘要 `query_cells` 逐项等于传入清单；乱序与正序的摘要读数相同）。e 侧的预期键集核对不在本轮范围（说明已写明） |
| N11 | D2 对 original 报数（`applicable=True`）；null 返回 `num=None, den=None, na=True, applicable=False` 且不读 θ／成本；混角色 `mixed_role` |
| N12 | 倍数 1 的完整决定签名失配使 `controls_pass=False`，`control_failures` 定位 `check`、条件键、角色、rep 与两侧签名，另记 `multiplier_1_failed_reps`；K22 不 PASS |
| N14 | `compare_six_bits` 两侧缺 `layer` 键 `layer_missing`、层不符（含 `None`、`parent`、大小写）`layer_mismatch`，`cell=selected_layer` |
| N16 | 三档成本在 `.10R`、低一 ulp、高一 ulp 分别为关／开／开；本人用「诊断毛门缺省上移一个 ulp」变异证实判别力 |
| N17 | 只写预算前置（§9.6），显示算法未改 |

### 1.5 动作层说明与夹具；独审复得

- **说明原文**：§9.3 的动作层段落与裁决第 47 行逐字相同（237 字，裁决行多出的只是引用标记）。
- **计划 2 日、可见 1 日夹具**：`test_action_layer_merges_situations_by_day_and_quote_day_columns` 钉住 `(target_days, visible_days) = (2, 1)`、`ActionQuote.n_obs == 2`、报价行无 `visible_days` 字段、`quote.layer == "action"`。
- **本人直调核复得判别数**（手构 `PlanRow`，不经适配器）：两局面 10 行 → `LayerCounts(10, 5, 5, (10, 0, 0), 0)`、`selected_layer=action`、`center=2.0`、`mean_w=1.0`；一局面在一日缺一行 → `LayerCounts(10, 5, 5, (9, 0, 0), 1)`；反例 4 行 2 日 → `LayerCounts(4, 2, 2, (4, 0, 0), 0)`；计划 2 日可见 1 日 → `(2, 1)`。适配器路径与直调核的 `lower`、`guard`、`radius`、`mean_w`、`center` 位等，层与三层计数相等。
- **链路对齐**（合成样本 → 真 `estimate_v2a` → 逐候选成本装配 → 同一 `decide_timepoint` → `build_outcome` → `condition_summary`）：G／original／N=6 重复 (0,1)、G／null／N=30 重复 (0,1,2)、G／original／N=300 重复 (0) 三个夹具逐重复对齐——`rows_to_plan_rows` 与本人逐字段手构的 `PlanRow` 相等；适配器估计与本人直调核逐位相同；每格 `lower_net` 位等 `lower − c_j` 且不等于双重扣费值；门 `lower_net − 2c_j ≥ 0` 与行的 `gate_pass` 零不一致；决定、原因码、所选键、开键数、逐行 `key_open`／`alias_of`／代表行／`gate_pass`、表级 `in_denominator` 与本人直调同一函数的结果相同；入场时被选格与成本经 `recover_selection` 找回；U1 的 `eligible` 等于 `in_denominator` 之和，原因计数之和等于 `eligible`；`C_all` 的 k 由本人按逐格精确比较重算相等；F 分母等于 null 重复数。函数对象级绑定：`judge.decide_timepoint` 即 `decision_v2.decide_timepoint`（同一对象、同一 `__module__`、无 `__wrapped__`），`judge.aggregate_counts`、`adapter.estimate_v2a`、`adapter.decision_v1`、`adapter.ProbTable` 同理；`GATE_MULTIPLIER == 2.0`；AST 核对 `adapter.py` 无 `decide_timepoint` 的调用或导入、`judge.py` 无同名局部定义、无对 `GATE_MULTIPLIER`／`FINAL_REASON_PRIORITY` 的赋值、无对核私有名的调用。两重复的动态计数：`estimate_v2a` 18、`decide_timepoint` 18、`aggregate_counts` 1、`ev_lower` 18，与首轮读数相同。探针合计 272 项检查，0 失败。
- **U2 三档六量**：三档配额 `(43,42,8,7,50,50)`、`(85,85,15,15,100,100)`、`(170,170,30,30,200,200)` 由样本逐点计数复得；`mean_w` 位串 `3fe053f7ced91688`、`3fe05c28f5c28f5d`、`3fe05c28f5c28f5d` 与裁决表相同，`center` 与 `mean_w` 位同；`radius` 是精确值之上的上包络（高出 1.06e-16、1.0e-17、5.3e-17）；`guard`／`lower` 定向向下且不超过「半径富余加 1 ulp」；三档经真实决策入口 `A0_ev_below`。
- **`C_all`／F 手例**：两重复各漏一格 → `(k, n) = (2, 4)`；`L=0.2`（binary64）`> 1/5` 不覆盖，低一 ulp 覆盖；F 的 null `(1, 3)`（冲突 A0 不入分子），original 99 个 null 重复 NA、恰 100 起判。

## 二、Quality 栏逐项读数

### 2.1 直接父红、修后绿、整文件回归

全部 pytest 经任务书给的互斥包装、前台、一次一份、明确的文件清单，带 `-p no:cacheprovider` 与 `PYTHONDONTWRITEBYTECODE=1`；23 场等锁均为 0 秒（包装未打印等待行）。时间为系统时钟 UTC。

| 场 | 对象 | 读数 | 用时 | UTC |
| --- | --- | --- | --- | --- |
| 修后绿 | 分支顶 `774562b`（克隆检出）跑两份核心测试 | `62 passed in 20.82s`，rc=0；逐文件 `test_t236_adapter` 20、`test_t236_judge` 42 | 20.82 秒 | 15:07:03–15:07:26 |
| 直接父红 | 父 `74c3991` 的两份源码（blob `3c181dc3…`、`0a6fc84e…`）＋顶上的两份测试（与 `d6ee2bd` 同 blob），`git archive` 导出 | `23 failed, 39 passed in 19.96s`，rc=1；父版通过数逐文件 15、24 | 19.96 秒 | 15:08:29–15:08:51 |
| D128 整文件 | `test_t236_generator.py`、`test_t236_sparse.py`、`test_prob_decision_v2.py`、`test_d61_v2a.py`、`test_t209_terminal_guard.py`、`test_t217_static_gate.py`、`test_repo_hygiene.py`，分支顶 | `288 passed, 3 skipped in 40.27s`，rc=0；3 个 skip 为 T217 的本机无 ruff 项 | 40.27 秒 | 16:11:24–16:12:06 |

父红逐例核对：23 条首败行与父红档的多重集相同，行号相同。红因分类——行为断言红 14 例（B1 5 例：`assert 1 == 100`、`(3, 3) == (303, 303)`、`(50, 50) == (350, 350)`、`(99, 99) == (399, 399)`、`assert 50 == 350`；B2 3 例：两处 `DID NOT RAISE TypeError`、一处 `evidence_missing`；N7 2 例：裸 `OverflowError` 与 `DID NOT RAISE K23Invalid`；N10 2 例、N11 1 例、N14 1 例均 `DID NOT RAISE` 或字段不符）；接口边界红 9 例（5 例 `TypeError: … unexpected keyword argument 'query_cells'`，4 例在测试辅助函数构造 `ControlEvidence` 处 `AttributeError`）。父版即绿 5 例与父红档所列相同：`…frozen_product_wald[100]`、动作层两列来源、K6 三档、K21 点估计、CP 恰等与发丝。实现者自报 `23 failed / 39 passed`、`62 passed`、`288 passed, 3 skipped` 与本人读数计数一致。

### 2.2 变异表

做法：每场从分支顶的 `git archive` 干净导出复制一份独立副本，按「恰匹配一次」的原文替换施加变异，核对该副本与干净导出只差目标文件，经互斥包装前台跑两份核心测试（`--tb=short -rf`），记录读数后保留副本供两侧取值探针使用。受控检出（克隆）里的两份源码自始至终未改动：收尾时六个文件的 SHA-256 与开工时相同、`git status --porcelain` 为空（第七节、第八节）。

| 编号 | 变异 | 结果 | 失败例（首败位置） | 用时 | UTC |
| --- | --- | --- | --- | --- | --- |
| **任务书点名六场** | | | | | |
| B1-a | `E0_MIN_CELL = 100` → `1` | **杀** `5 failed, 57 passed` | `test_e0_fit_constants_match_product_wald_v1_v2_and_gate`（436 行 `assert 1 == 100`）；`…frozen_product_wald[3]`、`[50]`、`[99]`（469 行 `(3, 3) == (303, 303)`、`(50, 50) == (350, 350)`、`(99, 99) == (399, 399)`）；`test_e0_fifty_row_all_win_cell_flips_from_open_to_parent_abstain`（493 行 `assert 50 == 350`） | 22.81 秒 | 15:54:22–15:54:47 |
| B1-b | `E0_PRIOR_STRENGTH = 100` → `50` | **杀** `6 failed, 56 passed` | constants（439 行 `assert 50 == 100`）；`[3]`、`[50]`、`[99]`、`[100]`（470 行位串不等）；fifty-row（494 行位串不等） | 22.90 秒 | 15:54:49–15:55:13 |
| B2-a | 删类型核对：`condition_summary` 去掉 bool 类型门改做真值转换，`k22_summary` 只做真值判断 | **杀** `2 failed, 60 passed` | `test_condition_summary_controls_pass_is_required_true_bool`（867 行 `DID NOT RAISE TypeError`）；`test_k22_control_evidence_gate`（943 行，`controls[c1]`） | 22.53 秒 | 15:57:11–15:57:35 |
| B2-b | 删证据核对：`condition_summary` 接受缺失／非法证据且不核条件与角色，`k22_summary` 不核证据 | **杀** `3 failed, 59 passed` | `test_control_evidence_is_required_traceable_to_condition_and_role`（884 行 `DID NOT RAISE TypeError`）；`test_k22_control_evidence_gate`（920 行，`evidence_missing`）；`test_k22_end_to_end_pass_requires_valid_control_evidence`（975 行 `assert True is False`） | 22.68 秒 | 15:57:37–15:58:02 |
| B3-M04 | `cp_lower_at_least`／`cp_upper_at_most` 改为 `float(clopper_pearson(...))` 与 `float(p0)` 比较 | **杀** `1 failed, 61 passed in 146.38s` | `test_cp_exact_gate_equality_and_hairline_beyond_threshold`（232 行 `assert True is False`，被测 `cp_lower_at_least(100, 100, ε, 19/20+10^-30)`） | 146.38 秒（变异体每次门槛都走 160 步精确二分） | 16:03:03–16:05:31 |
| B3-X14 | K21 的 PASS 改看 `k/n ≥ .95`／`k/n ≤ .05` | **杀** `1 failed, 61 passed` | `test_k21_pass_is_decided_by_cp_bound_not_point_estimate`（256 行 `assert 'PASS' == 'WARN'`） | 22.66 秒 | 15:58:04–15:58:28 |
| **评审补做九场**（判别力取证；均不在任务书点名之内） | | | | | |
| N12 | 倍数 1 控制不强制（签名失配只记录、不计入控制失败） | **杀** `1 failed, 61 passed` | `test_multiplier1_signature_mismatch_fails_controls_with_location`（1235 行） | 22.51 秒 | 15:58:55–15:59:19 |
| X01 | `v2a_quote` 的 `n_obs` 改记可见日数 | **杀** `1 failed, 61 passed` | `test_action_layer_merges_situations_by_day_and_quote_day_columns`（554 行 `assert 1 == 2`） | 21.96 秒 | 15:59:22–15:59:45 |
| K6 门 | K6 诊断毛门缺省上移一个 ulp（常量不动） | **杀** `2 failed, 60 passed` | `test_k6_diagnostic_quote_gate_edges_and_marking`（320 行 `g` 不等）；`test_k6_three_cost_tiers_at_gate_and_adjacent_binary64`（575 行） | 24.10 秒 | 15:59:48–16:00:13 |
| Q-lower | 删必需下界的类型核对 | **杀** `3 failed, 59 passed` | `test_e0_coverage_indicator_validates_cells_theta_and_costs`（691 行）；`test_coverage_indicator_validates_explicit_cells_and_input_types`（1032 行）；`test_fixed_world_entries_reject_non_binary64_lowers_with_location`（1101 行，裸 `OverflowError`） | 20.31 秒 | 16:40:25–16:40:46 |
| Q-theta | 删解析真值的类型核对 | **杀** `2 failed, 60 passed` | 上述两份 validates 用例（696、1042 行 `DID NOT RAISE`） | 20.16 秒 | 16:40:49–16:41:10 |
| Q-cells | 显式清单不校验（空／短／重／多一律放行） | **杀** `3 failed, 59 passed` | 两份 validates 用例（655、992 行）；`test_condition_run_accepts_validates_and_records_explicit_query_cells`（1183 行） | 20.01 秒 | 16:41:13–16:41:34 |
| Q-record | 装配不记录显式清单 | **杀** `1 failed, 61 passed` | `…records_explicit_query_cells`（1172 行清单不等） | 20.16 秒 | 16:41:36–16:41:58 |
| Q-na | `K23Invalid` 消息里不标 `n/a` | **杀** `1 failed, 61 passed` | `test_k23_invalid_is_located_and_marks_missing_locators`（1081 行） | 20.06 秒 | 16:42:01–16:42:22 |
| Q-summary-cells | 摘要不带 `query_cells` | **杀** `2 failed, 60 passed` | `test_condition_run_and_summary_small_wiring`（832 行）；`…records_explicit_query_cells`（1176 行） | 20.19 秒 | 16:42:24–16:42:46 |
| **首轮存活变异复跑五场**（不在本轮验收表内，只登记） | | | | | |
| M03 | `coverage_indicator` 加回 `θ_c ≤ U_c`（以 `U := 1R` 模拟） | 存活 `62 passed` | — | 23.01 秒 | 16:00:16–16:00:40 |
| X07 | `recover_selection` 去掉 `alias_of is None` | 存活 `62 passed` | — | 23.07 秒 | 16:00:43–16:01:07 |
| X11 | U1 真值门 `≥` 改严格 `>` | 存活 `62 passed` | — | 22.62 秒 | 16:01:24–16:01:48 |
| X22 | `condition_summary` 把每个重复都计入 F 分母 | 存活 `62 passed` | — | 22.35 秒 | 16:01:51–16:02:14 |
| X40 | D1 改严格 `<` | 存活 `62 passed` | — | 23.06 秒 | 16:02:17–16:02:41 |

合计 20 场：杀 15、存活 5（全部是首轮遗留、不在本轮表内）。

**父红 23 例的判别力归属**（对照共用派发条款第 2 条）：

- 行为断言红 14 例：父版代码本身就是「变异体」，红已落在预定断言上。
- 接口边界红 9 例：`test_coverage_indicator_validates_explicit_cells_and_input_types` 与 `test_e0_coverage_indicator_validates_cells_theta_and_costs` ← Q-lower／Q-theta／Q-cells；`test_condition_run_accepts_validates_and_records_explicit_query_cells` ← Q-cells／Q-record／Q-summary-cells；`test_condition_run_and_summary_small_wiring` ← Q-summary-cells；`test_control_evidence_is_required_traceable_to_condition_and_role` ← B2-b；`test_multiplier1_signature_mismatch_fails_controls_with_location` ← N12。另三例 `test_k22_summary_v2a_only_and_e0_excluded`、`test_c_all_hand_two_reps_each_miss_a_different_cell`、`test_e0_coverage_compares_against_net_truth` 是首轮既有用例，本轮只改了新签名的调用方式，没有新断言内容。
- 父版即绿 5 例（原实现行为已对的补强，须用变异红证明判别力）：`…frozen_product_wald[100]` ← B1-b；动作层两列来源 ← X01；K6 三档 ← K6 门；K21 点估计 ← X14；CP 恰等与发丝 ← M04。

实现者自报、本人复跑计数一致的变异红共七场（B1-a、B1-b、B2-a、B2-b、M04、X14、N12）；接口边界红里 N7／N8／N9／N10 与 wiring 用例的变异红不在其自报之内，由本人补齐（非阻断 O-11）。

### 2.3 变异两侧的实际值（同一探针在干净导出与变异副本上各跑一次；探针不是 pytest）

| 变异 | 干净侧 | 变异侧 |
| --- | --- | --- |
| B1-a | k=50：`n_obs=350`、`3fa5a2d303472456`（0.04225787558568388）、`A0/A0_ev_below`、无所选键；k=3：`303`、`bfb825b3b6795cad`；k=99：`399`、`3fc360da8eb67291` | k=50：`n_obs=50`、`3fd04774face7a48`（0.2543613862307308）、`enter_A1`、有所选键；k=3：`3`、`bfe1d85bb7b96c75`（−0.5576609218945935）；k=99：`99`、`3fdfb14ef2f635af`（0.49519704558118866） |
| B1-b | k=100：`3fdfe9808afbac3c`（0.4986268384224706）；k=50：`3fa5a2d303472456` | k=100：`3fe452aff0b1b040`（0.6350936604553752）；k=50：`3fa5a2d30347244e`（0.04225787558568382）；`n_obs` 四档不变 |
| B2-a | `condition_summary(…, controls_pass='yes')` 与 `controls_pass=1` → `TypeError`；`k22_summary` 对 `controls_pass='yes'` 的摘要记 `'yes'（须为真正的 bool）`、`pass=False` | 两处均接受并记 `controls_pass=True`；同一摘要 `pass=True`、`failures=[]` |
| B2-b | 证据为 `None` → `TypeError`；证据指向别的条件 → `K23Invalid("control_evidence_mismatch")`；`controls_pass=True` 而无证据的摘要 → `pass=False`、`controls[…]=evidence_missing` | 均接受：摘要 `controls_pass=True`；无证据或证据为 `None` 的摘要 `pass=True` |
| B3-M04 | `cp_lower_at_least(100,100,ε,19/20+10^-30) = False`；`cp_upper_at_most(0,100,ε,1/20−10^-30) = False`；其余四个读数 `True／True／True／True` | 两个发丝读数变 `True`；其余四个仍为 `True` |
| B3-X14 | `k21_coverage_verdict(95,100,ε=1/160) = "WARN"`；`k21_f_verdict(5,100,ε=1/100) = "WARN"` | 两例均 `"PASS"` |
| N12 | 替身让 rep 1 的倍数 1 表不复得主决定：`controls_pass=False`、`control_failures` 1 条、`multiplier_1_identity=False`、K22 失败项含 `controls[…]=False` | `controls_pass=True`（`control_failures` 仍 1 条、`multiplier_1_identity` 仍 `False`）、K22 失败项不再含控制项 |
| X01 | 计划 2 日、可见 1 日：`(target_days, visible_days, quote.n_obs) = (2, 1, 2)` | `(2, 1, 1)` |
| K6 门 | 三档在 `.10`：`('enter_A1', 'enter_A2', 'enter_A2')` | `('A0_ev_below', 'A0_ev_below', 'A0_ev_below')` |
| M03（存活） | `coverage_indicator`（θ=2R，L=−2）`True` | `False` |
| X07（存活） | 开放别名组的 `recover_selection` 返回 `(('S1', 'A1', 'f1'), 0.05)` | `ValueError`「代表行不唯一（2 行）」 |
| X11（存活） | U1（`θ_sel` 恰等 `3c_sel`）`(达门, 未达门) = (1, 0)` | `(0, 1)` |
| X22（存活） | original、零 null 重复的 F：`den=0` | `den=2`（`na` 仍为 `True`，故测试不红） |
| X40（存活） | D1（`L_sel` 恰等 `θ_sel`）`num=1` | `num=0` |

### 2.4 计量入口拒绝面、`K23Invalid` 定位项、`query_cells`（本人对抗探针 307 项检查，0 失败）

- **必需下界**（`coverage_indicator`、`e0_coverage_indicator`、`build_outcome`、`cost_multiple_table`、`k6_diagnostic_table`）：`10**400`、`+inf`、`-inf`、`nan`、`None`、`True`、`False`、字符串、`Decimal`、`int`（`1` 与 `0`）、`float32`、`float64`、NumPy 整数、`Fraction`、列表、字典共 17 种值，17/17 给 `K23Invalid("lower_type")`，带 `condition_key`、`role`、`rep`、`cell`、`expected`、`actual`。
- **估计入口** `estimate_for_metering`：`gross_r` 为 `10**400`、`±inf`、`nan`、`None`、字符串、布尔、`Decimal`、越出支持、`10**308` → `kernel_rejected`，带条件、rep、角色、查询格、期望与实得，消息里 `condition=syn role=null rep=3 cell=('S1', 'A1', 'f0')`；真值载体、`None`、行列表 → `truth_type`／`sample_type`；非法查询格包装并定位。合法缺失行 `(None, None)` 仍被接受。核返回的 `lower`、`guard`、`radius`、`mean_w`、`center` 都是 Python `float`，与「只收真正的 `float`」相合。
- **解析真值与成本**：非 `Fraction` 的 θ → `theta_type`；成本只收 `float` 或 `Fraction`，`bool`、`None`、字符串、`Decimal`、`int` → `cost_type`；U1、D1、D2 同样带定位。
- **null 角色零重复**：`condition_run`、`u2_rand_measurements`、直接构造的零重复装配在 `condition_summary` 均给 `empty_reps`，带条件键与角色。
- **`K23Invalid`**：四个定位项恒在消息里，`None` 标 `n/a`，`rep=0` 照印；附加项、期望与实得按传入照录。
- **`query_cells`**：只收 `tuple`／`list`（集合、字典、生成器、`None`、字符串 → `query_cells_type`）；空 → `query_cells_empty`；短 → `missing_cell`；重复 → `duplicate_cell`；多出建池格或未知格 → `extra_cell`；非法形态 → `cell_invalid`。`condition_run` 在生成任何样本之前校验并把归一后的清单记入 `ConditionRun.query_cells` 与摘要；`condition_summary` 对手改过的短清单装配再校验并给 `missing_cell`。

### 2.5 提交说明与说明文档

- **提交说明只写 diff 内内容**：`d6ee2bd`（两份测试与父红档，逐条列出新增用例与读数）、`344389a`（两份源码，逐条对应 B1、B2、N7–N12、N14 的改动点）、`774562b`（只改说明，逐条对应订正点）——逐条与 diff 对照无出入；读数属可附内容。逐文件例数 `12 → 20`、`26 → 42` 与本人逐文件计数一致。
- **说明 §3／§9 与代码一致**：§3 第二轮九行的读数（四档位串、B2 反例计数 9 与 11、下界 9 种／θ 6 种／成本 4 种、错误码清单）与本人探针一致；§9.2 的六个签名与 AST 读出的实际签名一致；§9.4 的父红、修后、变异计数与本人复跑一致（M04 一场的 pytest 用时本人为 146.38 秒，实现者 125.00 秒，机器负载不同）；§9.5 的 D125 表与本人核对一致（含 `POOL_CELLS` 在测试里是同名本地常量）。
- **未随第二轮更新的首轮文字**（非阻断 O-1、O-2）：§2.3 行 83 的 `coverage_indicator` 签名缺必填 `query_cells`、比较描述仍是 `Fraction(float)`；§5 行 173 开头「未改任何既有函数签名」；§7 行 194 第 3 条未像第 6 条那样标注已被 B2 取代。文首已声明「原记与第二轮结论不一致处以 §9 为准」。

## 三、争议点 (a)–(f) 逐条裁定

### (a) B1 钉值未复现——**须送 codex（登记性质）；数字不可复现，定性翻转成立**

**线索**只有原评审记录里的三处文字：B1 的「50 行格／350 行父格的全胜夹具」与八个读数（格层 `n=3 / 50 / 99 / 100` 对应 −0.349770318676202、0.32153339743286535、0.600189026660724、0.6042533840533999；父级 `n=303 / 350 / 399` 对应 −0.16061385977192216、0.008600982792375422、0.14448064820185902），以及 X31 行的「先验强度 50 时 100 行格 0.7730298849612317」。夹具的行构造不在记录里，原探针目录按其自述已在评审结束时删除。本人另只读查看了 `%TEMP%` 下残留的首轮探针目录 `%TEMP%\t236d_d62\scripts`（文件时间早于原评审开工约 20 分钟，头注是另一趟 D62 运行），其中没有 E0 夹具。

**重建尝试**（冻结产品路径 `ProbTable.fit` → `lookup` → `ev_lower`，只用它算、不经适配器 E0 函数）：

1. 实现者夹具四档本人用冻结路径逐位复得（−0.09432528691228255、0.04225787558568388、0.15139324158089498、0.4986268384224706），与原评审八读数**四处全都不同**——两种夹具确属不同构造。
2. 自然结构族穷举：目标格 k 行全胜毛 1.0、同父格另 300 行按（胜 a、负 b、平 c）三类各取单一毛收益（胜 `0.5/1/1.5/2/3`、负 `−3/−2/−1.5/−1/−0.5/0`、平 `−1/−0.5/0/0.5/1`），动作基准即这 k+300 行。6,817,650 次求值，对两个 50 行钉值的联合误差无一低于 5e-4；最小 0.0531（父级可到 0.00861，格层只到 0.2684，对不上 0.3215）。
3. 同族放宽：三类的均值连续化、计数取步长 10 的 496 种组合、四种起点做坐标下降——七个钉值的最小残差 0.270。方法自检：把实现者夹具的读数当作目标，同一流程的残差噪声底不超过 0.01。
4. 动作基准含另一局面（建池父格 `S2:A1`）的行：池行规模 100／200／300、粗网格，874,944 次求值——两个 50 行钉值可以同时逼近（例：池 50 胜 2.0＋150 平 0.0、兄弟 30 负 −1.0＋270 平 0.0 得 0.006808 与 0.322508），但七钉值残差不低于 0.245。
5. 由四个格层读数反推动作基准（胜率、负率、三类均值五个量连续拟合）：最小残差 0.136——k=3 与 k=99 两点能对上，k=50 那点只能到 0.4558。

**结论**：原夹具不在上述任何一族里，钉值的具体数字不可复现。可复得的是定性结论：50 行全胜格在 `min_cell=1` 下走格层 `n=50`、开门；在产品参数下取父级 `n=350`、`A0_ev_below`；3 行与 99 行格取父级（`n=303`、`n=399`）；100 行格两条路径同为格层。

**哪一种才是 B1 的验收对象**：B1 条文的验收对象是常量 100／100、回退行为与翻转，不是某个浮点数；实现者夹具满足「50 行全胜目标格、父格 350 行、决定由 `enter_A1` 翻为 `A0_ev_below`」，且与冻结产品路径独立对拍逐位相同，是合法的验收对象。钉值数字出自首轮评审未入记录的夹具，属首轮评审记录的证据缺陷，不是本轮实现的缺陷。送 codex 是为了给任务书里这个数字加注，不阻签出。

### (b) 四例父红落在接口边界——**可接受（已补证）**

四例（`test_k22_summary_v2a_only_and_e0_excluded`、`test_condition_run_and_summary_small_wiring`、`test_control_evidence_is_required_traceable_to_condition_and_role`、`test_multiplier1_signature_mismatch_fails_controls_with_location`）在父版红于测试辅助函数构造 `ControlEvidence` 处，属实且父红档已如实列出。断言级判别力：后两例分别被实现者的 B2-b、N12 杀；`test_condition_run_and_summary_small_wiring` 被本人的 Q-summary-cells 杀；`test_k22_summary_v2a_only_and_e0_excluded` 是首轮既有用例，本轮只换了辅助函数。另需补一句：父红里还有 5 例落在 `query_cells` 的签名 `TypeError` 上，实现者的自报未把它们计入「接口边界」，其判别力由本人的 Q-lower／Q-theta／Q-cells／Q-record 补齐。

### (c) `e0_fit` 的覆盖参数保留、只作对照——**可接受**

任务书写「正常入口固定 `E0_MIN_CELL=100`、`E0_PRIOR_STRENGTH=100`」：实现的两个覆盖参数是仅关键字、缺省在定义时绑定模块常量，`condition_run` 的正常入口不传参；测试钉住签名缺省等于模块常量、拟合表参数等于 100／100，「100 改回 1」与「先验强度 50」两场变异均被杀，说明缺省值被钉死。对照用例显式传 `min_cell=1` 是 B1 的对照臂（「复刻若走格层会开门」），与 N15 对 `gross_gate` 的处置同形。若 codex 要求删去覆盖参数，是一处签名改动，另案处理。

### (d) `ControlEvidence` 多了 `run_id` 字段——**可接受**

任务书的例示是「带条目标识的工件路径及摘要」，要求是「可追到该条件、角色和本次运行控制记录的引用」。`run_id` 落实「本次运行」，`entry_id` 落实「条目标识」，`sha256` 落实「摘要」，`condition_key` 与 `role` 落实「该条件、角色」，且在 `condition_summary` 入口强制指向本条件与本角色。d 只核非空白与形态，对象、哈希与控制结果由 e 核，分工与裁决一致。

### (e) N12 补充变异不在任务书点名之内——**可接受**

N12 在核销表内（「成本倍数 1 的完整决定签名失配使控制失败，并在摘要定位」），任务书没有为它点名变异；但它的父红落在接口边界，按共用派发条款第 2 条需要一场变异红证明判别力，补做正好补上。本人复跑同样 `1 failed, 61 passed`。

### (f) 首轮存活变异 M03、X07、X11、X22、X40——**不属于本轮验收表；登记**

逐条核对验收表第 24–51 行：B1、B2、B3 与 N1–N17 的正文都没有提到这五项。它们是首轮评审第四节列出的存活变异与「建议补的测试」，codex 的 Q1 任务书没有把它们采纳进来，因而不属于本轮验收范围。本人复跑五场，在修后顶上仍全部存活（`62 passed`）；两侧取值探针能区分它们（第二节 2.3）。登记为非阻断遗留 O-8，由后续任务书决定是否补测试。首轮存活的 X01 同样不在本轮表内，但已被本轮的动作层用例杀（本人实跑）。

## 四、D125 引用与整文件读数

方法：用 AST 对比父 `74c3991` 与顶 `774562b` 两模块的每个顶层名字（新增／改签名／只改体／未变），逐名 `rg -l -F -- '<名>' tests/`（与 `git grep -l -F` 结果相同），并补查导入别名、模块限定调用、monkeypatch 与测试替身。

| 类别 | 名字 | 直接引用文件 | 实际跑过的全文件 |
| --- | --- | --- | --- |
| 改签名（6 个，均在 `judge.py`） | `estimate_for_metering`（增 `role=None`）、`check_coverage_cells`（增必填 `expected_cells`）、`coverage_indicator`（增必填 `query_cells`）、`e0_coverage_indicator`（增必填 `query_cells`）、`condition_run`（增 `query_cells`）、`condition_summary`（`controls_pass` 改必填、增必填 `control_evidence`） | 均只有 `tests/test_t236_judge.py` | `tests/test_t236_judge.py` |
| 缺省值随常量改变 | `e0_fit`（签名文字不变，`min_cell` 缺省由 `E0_MIN_CELL` 决定）、`E0_MIN_CELL`、`recover_selection`、`SelectedCell`（增 `lower_net`）、`e0_estimate` | `E0_MIN_CELL`、`e0_fit`、`e0_estimate`、`recover_selection` → `tests/test_t236_adapter.py`；`SelectedCell` 无按名引用，经 `recover_selection` 返回值间接覆盖 | `tests/test_t236_adapter.py` |
| 新增公开名 | `ControlEvidence` → `tests/test_t236_judge.py`；`POOL_CELLS` 在 `tests/test_t236_judge.py` 的命中是测试自己定义的同名本地常量（第 139、674、675、1020 行），模块的 `jd.POOL_CELLS` 无直接引用，经「建池格可随真值全集出现」的断言间接覆盖 | — | `tests/test_t236_judge.py` |
| 新增模块私有名（14 个）与 `_TRUTH_FULL_CELLS`、`_SHA256_HEX`、`_LOWER_EXPECTED`、`_THETA_EXPECTED` | 无测试引用，经公开入口的行为间接覆盖 | — | — |
| 只改体（`K23Invalid`、`compare_six_bits`、`u2_fix_reconciliation`、`u2_rand_measurements`、`build_outcome`、`u1_disclosure`、`d1_disclosure`、`d2_disclosure`、`cost_multiple_table`、`k6_diagnostic_table`、`ConditionRun`、`k22_summary`） | 均只有 `tests/test_t236_judge.py` | — | `tests/test_t236_judge.py` |
| 导入别名与模块限定调用 | 顶上导入这两个模块的只有 `scripts/research/t236/judge.py`（`adapter as ad`）、`tests/test_t236_adapter.py`（`adapter as ad`）、`tests/test_t236_judge.py`（`adapter as ad`、`judge as jd`）；别名只有 `ad`、`jd`；`src/` 下无文件导入；无 `importlib` 装载、无 `sys.modules` 改写、无模块限定调用 | — | — |
| monkeypatch 与测试替身 | 一处：`tests/test_t236_judge.py:1232` `monkeypatch.setattr(jd, "cost_multiple_table", sabotaged)`（`condition_summary` 在调用时从模块全局解析该名，替身生效；N12 变异证明该用例有判别力） | — | `tests/test_t236_judge.py` |
| 同名命中（本轮未改这些名字，未跑） | `clopper_pearson` 另见 `tests/test_p2_10_study.py`（`scripts/p2_10_study.py` 的浮点实现，同名异函数，分列不跑）；`frozen_cost` 在 `tests/test_t121_production_adapter.py:170` 是用例名里的词片段；`_ROLES`、`_F`、`_SITUATIONS`、`_ACTIONS`、`_cost_source` 在其他测试文件里是无关同形串 | — | 未跑 |

实际跑过的整文件：核心两份（`62 passed`）与 D128 七文件（`288 passed, 3 skipped`），见第二节 2.1。未跑全量套件；未跑 `tests/test_p2_10_study.py`、`tests/test_demo_run_ps1.py`、`tests/test_t209_terminal_keeper.py`。

## 五、入库卫生

- **三份提交的改动范围**：`d6ee2bd` 只动 `tests/test_t236_adapter.py`、`tests/test_t236_judge.py` 与父红档；`344389a` 只动两份源码；`774562b` 只动说明。六个文件恰为任务书允许的范围。
- **扫描**：对三份提交的新增行（1,060、606、147 行）与完整提交说明、以及六个文件在顶上的最终内容，按「Windows 绝对路径、用户目录名、主工作区目录名、主机名样式、IPv4、令牌类词、带数字的账号键、电子邮件、会话标识、`AppData`／`%TEMP%`」十类模式扫描，命中 0；用仓库自带的 `tests/test_repo_hygiene.py::scan_text` 对六个文件直接复核，命中均为 0。父红档里的路径以 `<工作树>`（23 处）、`<venv python>`、`<包装目录>` 占位。
- **会话标识**：说明与父红档里没有把工作区目录名当会话标识的写法（说明 §9.1 只写角色与模型）。
- **本记录**：入库前先经同一 `scan_text` 直接复核，暂存后再经互斥包装前台跑 `tests/test_repo_hygiene.py` 一次（读数见第八节）。

## 六、阻断与非阻断清单

**阻断**：无。

| 编号 | 非阻断项 | 建议处置 |
| --- | --- | --- |
| O-1 | 说明 §2.3 行 83：`coverage_indicator(lowers, thetas, *, condition_key, rep)` 缺必填 `query_cells`，比较描述仍是首轮的 `Fraction(float)`（§2.7 行 117 与 §9.2 已写对） | 随下次文档提交订正 |
| O-2 | 说明 §5 行 173「未改任何既有函数签名」与 §7 行 194 第 3 条「`controls_pass` 是调用方传入的布尔标志」是首轮文字，本轮改了 6 个签名、B2 已改证据门 | 同上，或各加一句「第二轮起见 §9」 |
| O-3 | `k22_summary` 不交叉核对 `control_failures` 与 `controls_pass`：`controls_pass=True` 且 `control_failures` 非空的摘要仍得 `pass=True`。`condition_summary` 自产的摘要恒一致，只有读入外部摘要时才会出现 | e 读实际工件时核；或在 `k22_summary` 补一条核对 |
| O-4 | 辅助入口的裸异常（不在正常装配路径上）：`k22_summary(None)`、`c_all_count([1])`、`u2_rand_report([])` 抛 `TypeError`；适配器直调 `e0_fit`（`10**400` 行）抛 `OverflowError`、`e0_quote` 对无该动作的表抛 `KeyError`（经 `condition_run` 时均包装为 `e0_fit_rejected`／`e0_quote_rejected`） | 记录即可 |
| O-5 | `K23Invalid` 在 `expected`／`actual` 为 `None` 时消息里省略这两项（属性仍为 `None`）；四个定位项恒在并标 `n/a`。首轮既有的 `rep_type`、`is_null_flag_type`、`table_type`、金丝雀的 `truth_type` 只带实得 | 记录即可 |
| O-6 | E0 报价记 `prob_version="wald-v1"`，产品 V2 报价记 `prob_version="2.0.0"`、`estimator_version="wald-v1"`；首轮既有差异，本轮零触碰 | 登记供 e 对账 |
| O-7 | `tests/test_t236_judge.py` 的 `_hand_counts` 是未使用的辅助函数（父版已有） | 下次动该文件时清理 |
| O-8 | 首轮存活变异 M03、X07、X11、X22、X40 不在本轮表内、修后顶上仍存活 | 由后续任务书决定是否补恰等与边界用例 |
| O-9 | `E0_Z=1.0` 未与 `LevelDecisionV2.LB_Z` 在测试里对照（本人探针核过相等，`gate` 登记值亦为 1.0） | 可在常量对照用例里加一行 |
| O-10 | 评审简报把 `judge.py` 的改动规模写作「+727／−204」：按 numstat 是 +580／−147（727 是该文件的增删合计，204 是六个文件的删除合计） | 更正简报口径 |
| O-11 | 实现者自报的变异红对接口边界父红不完整（N7／N8／N9／N10 与 wiring 用例无变异红）；本人已补八场（Q-lower、Q-theta、Q-cells、Q-record、Q-na、Q-summary-cells、X01、K6 门） | 登记即可 |

## 七、哈希与位串

哈希从 `git show <提交>:<路径>` 的原始字节算（LF；blob 为 `git rev-parse`）。克隆的工作树与 `git archive` 导出因 `core.autocrlf=true` 为 CRLF，收尾时核对的 SHA-256 是工作树字节（`adapter.py` `694a77faaa56…`、`judge.py` `9e00f9271db2…`，与开工时相同）。

| 文件（`774562b`） | blob | SHA-256（LF 字节） |
| --- | --- | --- |
| `scripts/research/t236/adapter.py` | `a7ffcfc9c5f9d699bf3b78cc97cebcbb5caf9307` | `3d483e800dc310d824be1bb8bc01be0bb97bf3c7baf7d2c290361035cc11d2da` |
| `scripts/research/t236/judge.py` | `e9f0f51f7e8b670e43ee8f7cd697f26bf8ead247` | `194ddac415b1fa444cab0cf224f8a2ae1bdb2222f7405a1f7b6413aa11649eeb` |
| `tests/test_t236_adapter.py` | `8b03ad75435e8b4f1e82a47631de31c4df269941` | `654cf5875a57f6a2cb72fd862b9771b47a78bcbb40ccfae346ec6f2c76a94a6b` |
| `tests/test_t236_judge.py` | `3e39df870b358c7fcb00477b58eead6677df84d2` | `623b45d7d2942a7ce2e397091fe45cc4ad437c28323ba965ba77ba3533cc9fa9` |
| `docs/research/t236-d-adapter-judge.md` | `3e0393607c349b6fc43345cd817959d20d4356ec` | `9caec12f3e9f061c414988f129f8d70c2d7b00f2f0213a599d512937d1e3bdc2` |
| `docs/reviews/probes/2026-12-04-t236d-r2-parent-red.txt` | `39f7ea76b65b7f31ed3a3eb429fe51521608ac7e` | `03a10d73c7f17c243f652d1daa099f51a564ee7d51befc80e24ba5d619e73d35` |

父 `74c3991` 的两份源码：`adapter.py` blob `3c181dc36e4816368350795e79d20f3f9189c1e5`、SHA-256 `3ce9e6e04a78e5e882b12f8030bb2739d8416f40ae6afac9cf53070ae4ae2da2`；`judge.py` blob `0a6fc84e39b6c250dc4c4994a2bbfa620d3be069`、SHA-256 `a798c43fc05d59b9ec2e9926c5f6447cd2cb97bdaa40d4d5a801b36b9a3cc1f5`（与首轮评审记录第九节相同）。

冻结对象在 `74c3991` 与 `774562b` 两处 blob 相同：`src/mt5quant/prob/decision_v2.py` `a352fe033ce1122e…`、`src/mt5quant/prob/d61_v2a.py` `aa58e328bc32f508…`、`src/mt5quant/prob/tables.py` `892666e477f0095e…`、`src/mt5quant/prob/decision.py` `d68326a70b343dac…`、`scripts/research/t236/generator.py` `d8b932f6f7c16a76…`、`scripts/research/t236/sparse.py` `846bcc33cf034f98…`；T217 钉死五文件 `level_decision.py` `ce0b9541c026…`、`tables.py`、`decision.py`、`candidates.py` `861a8b23adbc…`、`prob_mode.py` `49520a8e635d…` 与 `config/gates.toml` `fc8e7af4da26…` 同样两处相同。

## 八、执行过的命令、读数与过程偏离自报

**读数汇总（均为互斥包装、前台、一次一份）**：24 场 pytest（修后绿 1、父红 1、D128 七文件 1、变异 20、本记录入库卫生 1），等锁全部 0 秒。另有纯 Python 探针（不是 pytest）：夹具重建四族、两侧取值、`spec_b1`（88 项 0 失败）、`spec_chain`（272 项 0 失败）、`spec_b2`（307 项 0 失败、14 条备注）、说明核对、D125 名字分类、入库卫生扫描、未用导入近似检查。

**只读与取证命令**：`git clone --no-hardlinks`、`git rev-parse`、`git status --porcelain`、`git show`、`git diff`、`git log`、`git merge-base`、`git archive`、`git grep -l -F`、`rg -l -F`、`git ls-tree`、`date -u`、`sha256sum`、`cygpath`。pytest 命令形如 `<venv python> -B <包装器> <文件…> -q … -p no:cacheprovider`，`PYTHONPATH` 指向检出或导出的 `src`。

**需要如实说明的几处**：

1. **一次纯 Python 探针被工具自动转后台**：夹具重建的第一次搜索（冻结路径逐点求值，6 位有效数字级别的慢）超过前台 600 秒上限，约 15:27Z 被工具自动转后台。本人随即用所属任务的 TaskStop 停掉（任务状态 killed），并用只读的进程命令行查询确认没有引用评审临时目录的 python 进程残留（15:28:25Z）；未结束任何不是本人刚启动的进程，未补杀。之后改用快速浮点模型完成搜索。
2. **变异施加在导出副本上**：任务书要求「不改受控代码（变异施加后必须复原并核 SHA-256 回到原值）」。本人的做法是每场变异各用一份 `git archive` 导出的独立副本，受控检出（克隆）里的源码自始至终零改动；收尾时对克隆的六个文件做 `sha256sum -c`，全部与开工时相同，`git status --porcelain` 为空，「复原」由「从未改动」等价满足。
3. **只读查看了评审临时目录之外的两处**：任务书指定的 `%TEMP%\zc-disk\brief_t236d_r2_review.md` 与 `pytest_one.py`（任务书点名）；以及为寻找原夹具线索而只读列目录、读脚本头注的 `%TEMP%` 下若干首轮残留目录（第三节 (a)）。没有写入、移动或删除其中任何内容。
4. **本人探针的笔误**：多份探针脚本在撰写中有过语法错误、参数拼错、字典键用法错误与判据过严（如 B1 复算最初用 16 ulp 的相对容差，在相消的 k=50 一档误报；U2 的下界包络判据最初未计入内部上包络的富余），都在运行中发现并改正，最终读数以改正后的脚本为准；没有一处是实现缺陷。探针 `spec_b1` 第一轮输出里一处门槛标签显示错位，断言本身正确，已改正后重跑。
5. **未做的**：未跑全量套件与 CI；本机无 ruff，T217 的 ruff 项按该测试自身规则跳过，未用导入以 AST 近似检查代替（四个文件只标出 `from __future__ import annotations`，无真未用）；未重建原 B1 夹具；未复跑首轮其余变异（M01–M13、X 系列）；无法独立核验本人所用模型与思考等级。
6. **入库卫生测试**：`git add` 仅本文件后，经互斥包装前台跑 `tests/test_repo_hygiene.py` 一次——`11 passed in 10.07s`，返回码 0；等锁 0 秒；2026-12-04 16:57:59–16:58:10 UTC。加入本行之后，对最终文件再用仓库自带的扫描函数 `scan_text` 直接复核，命中 0。

**越界声明**：无越界。未改任何受控文件（唯一写入是本文件）；未改 git 配置；未建 worktree；未 `pip install`、未联网；未操作计划任务、未重启；未连终端、未 `import MetaTrader5`、未做可导入性探测；未读真实 tick／行情／锁箱／留出段／生产台账，未访问生产根目录；未请求 G5、未改写公开历史、未填 `approved_by`、未动 `config/gates.toml`、T217 钉死文件与两条基线的冻结参数；未结束任何不是本人刚启动的直接子进程。推送仅限新分支 `t236-d-round2-review`（任务书明写）。评审临时目录（克隆、导出副本、探针与输出）在提交并推送后由本人删除，未删除其它任何数据。
