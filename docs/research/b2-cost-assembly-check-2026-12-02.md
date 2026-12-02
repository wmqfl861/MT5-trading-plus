# T257：预筛、开发、正式 `bt`、历史复核四入口的实际成本装配对照（2026-12-02）

- 任务出处：`docs/reviews/2026-12-02-t252-a1-package-precheck-codex-ruling.md`「U15 之前可安排的任务 T257」（codex 预检裁决）。
- 口径出处：`docs/reviews/2026-11-30-b2-spread-input-codex-ruling.md` §1——基础成本按**完整点差计入 Ask 腿**；隔夜费、佣金、基准额外滑点为零；×1.5 压力有正式否决力、×2 只报告；每侧 `0.1 × p90` 额外滑点敏感性单列；开发段与两年留出段共用同一份冻结模型；覆盖不足 20 天的小时按缺桶规则处理（薄桶禁开仓、不能按自身 p90 平仓）。
- 试次身份出处：T247 `docs/research/t247-b2-wiring-2026-12-02.md`「未做与可能有争议的点」第 2 点——复用路径的 runs 行 `cost_model_version` 语义是"试验身份的成本"，不是"bt 执行时装配的成本"，仅比对 `runs.cost_model_version` 不够。
- 分支 `t257-cost-assembly`（自 main 顶 `3b6a61e`），**只加文档与测试，不改 `src/`、`scripts/`**；行号均指该提交。
- 边界：全部探针只用隔离合成输入（`mt5quant.research.iterate.synthetic` 生成的合成研究库 + 系统临时目录下的临时 sqlite 台账，用完按确切路径删除）；不读真实 tick、行情、锁箱、留出段、生产台账；不连终端；不联网。探针脚本放系统临时目录（不入库），输出 JSON 同目录留档后随目录一并删除。

## 一、四个入口的成本装配代码定位（先定位再核）

| 入口 | 装配点 | 消费的快照与摘要 |
|---|---|---|
| ① 预筛 `bt candidate check` | `scripts/bt.py` `cmd_candidate_check`（L2591–2602）→ `_merged_costs`（L2338–2387）→ 主仓 `build_costs`（`scripts/run_backtest.py` L425–702，`research_store=True`）；成本判定 `src/mt5quant/research/candidates.py` `_ex_ante_cost_per_symbol`（L1024–1074）、`precheck` 条件 3（L1151–1169）与判定块（L1285–1299） | `{data-root}/costs/spread_model.json`（v2 封装：核 `model_sha256` 自洽、口径 relative/bar_open_m1/纽约分桶；**不做**水位新鲜度对照——由导出方把关，`run_backtest.py` L509–519）；成本身份 = `build_costs` 版本串（模型内容 sha 前 8 位 + slip 比例 + comm + swap 摘要 + missNY + sess），写进 precheck JSON 的 `cost_model_version`（bt.py L2684）与台账 `candidate_checks` |
| ② 开发编排器 `b2_iterate` → `run_round1` | `src/mt5quant/research/iterate/runner.py` L375–384：`spread_input.load_spread_model` → `evaluator.build_costs` → `assert_spread_only` → `entry_policy` → `cost_version`；变体在 `round1._fold`（L226–233） | 同一路径文件，但走**iterate 装配**（`spread_input.py` L117–182）：核 `model_sha256` + 口径 + 品种在表 + tick 水位存在且 `last_msc` **严格早于**留出段首根（L161–165）+ 水位-模型互核（L53–76）；三个指纹（模型负载 / 模型+水位 / 整件）进 `spread_input` 汇总（runner L648）与成本版本串（`spread_input_sha256` 前 16 位，`evaluator.py` L76–85） |
| ③ 正式关卡 `bt gate --gates G0,G3,V3` | `cmd_gate`（bt.py L5257–5277）：`--costs auto` → 主仓 `build_costs`（同①）+ `entry_policy_for`；`--costs zero` → `ZeroCosts()` + `cost_model_version="zero-v0"`；T247 复用核对 `_b2_reuse_identity`（L755–813）、复用接线（L5438–5462）；V3 ×1.5 否决 `_v3_gate_evaluate`（L1965–1975 事件 / L2096–2099+2128–2135 bar；`config/gates.toml` L40 `cost_scale_veto=1.5`）；试次键 `_trial_key`（L300–324，七元组+版本位） | auto：同①的研究库缓存语义；复用核对另用 **iterate `load_spread_model`**（bound=留出段首根）现算编排器成本串与全量身份 |
| ④ 历史复核（两年段，锁箱/领取闸） | `src/mt5quant/research/iterate/official.py` `claim_holdout`/`release_holdout`/`finish_holdout`（L358–426）+ `claims_*` 七模块 | **不做任何成本装配**：领取凭证只含 `holdout_identity`（品种/周期/两段区间的固定身份，`data.py` L163–170）与内容指纹 `series_identity()["export_sha256"]`（只读 meta.json 的 `data_sha256`，L149–160，不读任何 bar 行）；`claims_*.py` 全模块 grep 零 `spread/cost` 引用 |

## 二、对照矩阵（每格 = 实测读数 / 代码位置 / 判定）

判定口径：**符合 B2** = 与裁决四 §1 的装配规则一致；**不符合** = 装配语义与规则相悖；**未覆盖** = 该入口没有对应机制（需求方应在别的入口核或另立任务）。实测读数全部来自合成库探针（合成点差模型：纽约 17 点整桶缺失、3 点薄桶（5 天覆盖、p90=4e-5）、其余 210 天（16/18 点 p90=6e-5、其余 4e-5）；水位 2022-11-01 → 2023-10-20T21:59:59Z 严格早于留出段首根 2023-10-24）。

### 矩阵总表

| 检查项 | ① 预筛 | ② 开发编排器 | ③ 正式 bt gate | ④ 历史复核 |
|---|---|---|---|---|
| 消费的快照（文件/摘要） | 研究库缓存 v2，核模型 sha、**不核水位新鲜度**；版本串带模型 sha8 → precheck JSON + 台账。符合（预筛定位就是"只信缓存文件模型"） | 同一文件，iterate 侧核口径+水位严格早于上界+水位-模型互核；三指纹进身份。符合（且比①严） | auto 同①；复用核对时按 iterate 语义重读同一文件现算身份。符合 | 无成本快照；只有固定身份+meta 内容指纹。符合（本入口无装配） |
| 纽约小时表 | 只取声明的进/出场两小时（`_ex_ante_cost_per_symbol` L1045–1048）；无 24 小时表。**未覆盖**（声明小时外的时段异方差不在预筛视野；C910 以 8 点为代表小时的近似声明已在登记中披露） | 24 小时全表进汇总（`spread_summary`）；引擎按**成交 bar 的纽约小时**取完整 p90（Ask 腿）。符合 | 引擎按成交 bar 纽约小时取 p90（同②同一引擎 A）；无逐小时表输出（版本串只有 missNY 汇总位）。符合 | 不适用 |
| 薄桶禁入（<20 天小时不可开） | 不适用（无开仓语义）；但声明小时若是薄桶，按**自身 p90** 计成本（见下"平仓回退"行）——**不符合 B2 口径**（B2 把薄桶当缺桶） | **符合**：`effective_model` 先去薄桶（`spread_input.py` L93–114）→ `entry_policy` 并入禁入；实测禁入 {3,17} | **auto 符合**：`entry_policy_for`（`run_backtest.py` L744–760）按策略 `min_days_per_hour=20` 并桶，实测禁入 {3,17}。**`--costs zero` 不符合**：`ZeroCosts` 无 `spread` 属性 → 不并桶，薄桶禁入丢失（bt.py L5274–5277） | 不适用 |
| 平仓腿回退规则（缺桶/薄桶 → 有效小时最大 p90） | 声明出场小时：缺桶取全天最大 p90；**薄桶取自身 p90**（`Costs.spread_p90` 不带 `min_days_per_hour`，`costs/__init__.py` L82–85 → `spread.py` L295–327 缺省 0）。实测：薄桶 3 声明为进/出场小时时 `spread_entry_frac=3e-4`（自身 p90）而非 B2 回退值 6e-5。**不符合** | **符合**：实测薄桶 3 的查询 = 0.12（=6e-5×2000，最大有效 p90），不是自身 0.08（=4e-5×2000）；缺桶 17 同值（`evaluator.build_costs` 内部先 `effective_model`） | **不符合**：主仓 `Costs` 装配的是**原始**模型，引擎 A 的 `spread_p90` 调用（`engine_a.py` L487/561/614–624）不带 `min_days_per_hour`（缺省 0）→ 薄桶按**自身 p90** 平仓；实测 `h3_query=0.08 == 自身`，而 B2 应取 0.12。只有"整桶缺失"（17）回退最大 p90（0.12） | 不适用 |
| 隔夜费 = 0 | 装配按快照/calibrated（非零路径存在）；C910 声明 `overnight_nights=0.0` → 预筛数字不含隔夜费（实测 overnight=0）。**基准未强制**（是声明条件，非装配条件） | **符合**：`SwapModel(long=0, short=0)`；对 costs 对象断言（`assert_spread_only`，runner L175–190）+ 对成交记录断言（L193–200），实测两项全 0 | **未强制**：swap 取 calibrated/snapshot（探针 P5a：快照缺 swap 字段直接 ValueError 拒装——fail-closed；P5b：swap_mode=0 时为 0）。`--costs zero` 恒 0。装配层无"swap=0"的 B2 断言（对比②的 TS1 断言） | 不适用 |
| 佣金 = 0 | CLI 缺省 `--commission 0.0`（bt.py L6055），calibrated 实测优先（非零路径存在）；实测 0。同上，**基准未强制** | **符合**：`CommissionModel(default_per_lot=0.0)` + 双断言，实测 0 | 同隔夜费行：CLI 缺省 0，calibrated 可非零；无 B2 断言。`--costs zero` 恒 0 | 不适用 |
| 基准额外滑点 = 0 | **不符合 B2 基准**：`--spread-fraction` **缺省 0.1**（bt.py L6054），预筛来回成本默认含每侧 0.1×p90（实测：p1 基准 rt=4.8e-5 = 点差 4e-5 + 2×0.1×4e-5）。方向保守（成本门更紧），但"基准=0、0.1 单列"的口径在此入口不成立 | **符合**：`build_costs` 缺省 `slippage_fraction=0.0` + `fixed_price=0`（实测 [0.0, 0.0]）；0.1×p90 只在 `slippage` 变体单列 | **不符合 B2 基准**：`--spread-fraction` 缺省 **0.1**（bt.py L6321）→ gate auto 的基准装配含每侧 0.1×p90；`--costs zero` 则恒 0（但见身份行）。无中间的"点差-only"装配（除非 calibrated/snapshot 数据侧恰好全零） | 不适用 |
| Ask 成交腿计完整非零点差 | 是（完整 p90×参考价，进/出场取较不利一侧，L1049）；**基准（含滑点）非零**：若整份模型全零，装配不拒绝（无下限校验），但版本串/JSON 数字可区分（见"错快照"行） | **符合**：实测 8 点 4e-5×2000=0.08/手·腿；`spread_sha` 进身份；全零模型不拒绝装配但身份可区分（D 探针） | 是（同一引擎语义，相对模型 ×成交价）；零点差模型同②不拒绝、版本串可区分。**符合**（机制）/基准值取决于 `--costs` 选择 | 不适用 |
| ×1.5 有正式否决力 | 不适用（成本门是"每笔毛收益 ≥ 3×来回成本"的倍数门，`_COST_MULTIPLE_MIN=3.0`） | **符合**：变体 `x1.5` 每折必算（`round1._fold` L226–227），`cost_x15_positive_expectancy` 进诊断（runner L601） | **符合但可空转**：`ScaledCosts(costs, 1.5)`（实测比值恰 1.5）；**`--costs zero` 时 ×1.5 是空操作**——实测 V3 `cost_scale_x15.expectancy_scaled`（−0.01717985…）与基准 `expectancy` **逐位相等**（零点差 ×1.5 = 零点差），否决退化为基准期望检验 | 不适用 |
| ×2 只报告 | 不适用 | **符合**：变体 `x2` 每折必算、只进 `pressure` 报告（实测 pressure keys = [delay, slippage, x1.5, x2]） | **未覆盖**：gate 无 ×2 报告（V3 只有 ×1.5 否决）；×2 报告只存在于编排器汇总 | 不适用 |
| `0.1×p90` 滑点敏感性单列 | **不符合（口径并档）**：0.1 并进基准倍数门的来回成本（缺省），不是"敏感性单列"；显式传 `--spread-fraction 0.0` 才是纯点差口径 | **符合**：`slippage` 变体（`build_costs(..., slippage_fraction=0.1)`，每折单列，只报告） | **未覆盖**：gate 无滑点敏感性报告 | 不适用 |
| **实际装配值 vs 试次身份串** | 身份串（`cost_model_version`）= 主仓 `build_costs` 版本串，与预筛实际消费的模型/滑点比例**同一来源**（同一次 `build_costs` 调用）。**符合** | 身份串 = `cost_version(spread_info)`（`spread_input_sha256`+COST_BASIS+scale+slip），与 `build_costs` 同一 `spread_info`；runs 行 `cost_model_version` = 身份串（实测相等）。**符合** | **不符合（T247 点 2 实证）**：复用路径 runs **列** `cost_model_version` 记编排器身份串（spread-only…），而**执行**的是 `--costs zero`；同一行 metrics JSON 里 `cost_model_version="zero-v0"`、`total_spread=0.0`——"列=身份、metrics=执行"并存于同一 runs 行。非复用路径列=bt 自己的身份（自洽） | 不适用（无成本装配；复核评估若执行走入口③语义） |

### 关键实测读数（探针输出摘要）

1. **入口②装配层**（探针 1）：`effective_model` 后薄桶 3 与缺桶 17 都不在模型；薄桶 3 查询 = **0.12 = 6e-5×2000（回退）**，自身 p90 是 0.08——"薄桶不能按自己的 p90 平仓"在装配层成立；佣金/隔夜费/滑点 = [0, [0,0], [0.0,0.0]]、事件小时空；身份串 `spread-only(ask-leg full p90 by fill NY hour);swap=0;commission=0;extra_slippage=0;thin_hour=missing(no entry,exit at max valid p90);spread_sha=ab258f542f342c47;scale=1.0;slip=0.0`，与 runs 行 `cost_model_version` 逐字相等；pressure 四变体齐；成交记录六项零分项全 0（TS1 两层断言过）。
2. **入口③复用 + `--costs zero`**（探针 2，T247 同款 2019 起合成库、轮外并集 227、七名额编排器先跑）：打印 `— B2 跨入口占位复用（T247）：H008-v1 沿用编排器占位 trial_key=fa6b8f17f85a…`；gate runs 行（run#235）**列** `cost_model_version` = 编排器身份串（spread-only…ab258f54…，与编排器行 run#229 逐字相等），同表 `metrics_json` 内 `cost_model_version="zero-v0"`、`total_spread=total_slippage=total_commission=total_swap=0.0`、`net_profit=−42.486`（2473 笔）——**同一行两处成本口径并存**，"仅比对 runs.cost_model_version 不够"在本提交复现成立；V3 `n_composition` 双列 530/308 与 T247 记录一致。
3. **入口③ ×1.5 空转**：V3 `vetoes.cost_scale_x15.expectancy_scaled = −0.017179851605840023` == 同行 metrics `expectancy`（逐位）——零成本上 ×1.5 无边际（P5d：`ScaledCosts(ZeroCosts,1.5).spread_p90 = 0.0`）。
4. **入口③ 错快照**（同一批 bar、点差全表 ×1.5 的另一份模型）：复用被拒，打印 `身份不一致（trial_key 全量重算不一致（协议/槽位/参数/代码/成本/缺口清单之一变了））`→ 新占位（7→8），新 runs 行列 = `zero-v0`（bt 自己的身份）——错快照在正式关卡**可识别**（fail-safe 方向：不误复用，占新额度）。
5. **入口③ `--costs auto` 在合成/custom 根**：fail-closed `ValueError: …无 tick 库却存在点差缓存…环境异常`，零 runs 写入（装配失败在任何占位之前，bt.py L5278–5280）。
6. **入口③ 主仓装配层**（探针 5b，研究库语义 `research_store=True`）：版本串 `tick-spread-p90[rel@NY/bar_open_m1#380fc8b8]+slip0.1-comm0-cli-swap-snapshot[43920013]-no-overshoot-missNY[17]-sess[…]`；模型含薄桶 3（`h3_query=0.08==自身`，B2 应 0.12）；禁入策略并 {3,17}（`min_days=20`）；快照缺 swap 字段 → `ValueError` 拒装（P5a，fail-closed）。
7. **入口① 预筛**（探针 3，合成库 bar 止于开发段末根）：基准（slip 0.1）`multiple=31.25`、来回成本 4.8e-5（点差 4e-5 + 2×0.1×4e-5）、版本串 `…#380fc8b8+slip0.1-…`；`--spread-fraction 0.2` → `slip0.2`、`slip_e=8e-6`、`multiple=26.79`——**可区分**；错快照（点差 ×3）→ `#6ee9019c`、`spr_e=1.2e-4`、`multiple=10.42`——**可区分**（版本串与数字都变，决策可翻转）；薄桶小时 3 声明为进/出场小时 → `spr_e=3e-4`（自身 p90，B2 回退应为 6e-5）、`multiple=5.0`——**薄桶按自身 p90 进成本门**。
8. **入口④ 领取闸**（探针 4，合成哨兵）：`claim_binding` 只读 meta（`content_is_meta_digest_only=true`，不读任何 bar 行，含 NaN 哨兵行也未触碰）；claim → release → revealed 单向流正常；同身份二次领取 `HoldoutAlreadyClaimedError`；生产语义缺 `b2_holdout_claims` 表构造即停 `ClaimsTableMissingError`；凭证记录无任何成本字段（`cost_fields=[]`）。
9. **附带发现（复用核对的帧口径）**：编排器身份的数据摘要取**开发视图**（H1 资格起点过滤后，`runner.py` L357–361），复用核对现算取 **gate 装载帧**（`load_series` 到 `--end`，含资格起点前的稀疏早年，bt.py L743–752 `_b2_plain_data_sha`）。探针实测同一份 2014 起合成库（含 2014–2016 稀疏年）：dev sha `v2:2335c44d0…`（40365 根）≠ gate sha `v2:b7b70c341…`（41148 根）→ 复用被拒、占新额度；2019 起（无稀疏年，T247/D67 彩排同款）则逐位相等、复用成立。方向 fail-safe（不误复用），但意味着"库首年 ≠ 资格年"的真实库上复用核对会因帧口径而非身份实质不一致——记入建议清单。

## 三、可识别性探针汇总（`--costs zero` / 错快照 / 错滑点比例）

| 反例 | ① 预筛 | ② 开发编排器 | ③ 正式 bt gate | ④ 历史复核 |
|---|---|---|---|---|
| `--costs zero` | 不存在该开关（N/A）；滑点比例只能显式传 `--spread-fraction` | 不存在该开关；编排器恒从 `data_root/costs/spread_model.json` 装配，缺文件/坏封装/越界水位即 `SpreadInputError` 拒跑——**无法被指到零成本**（结构上符合 B2） | **接受且复用路径下与身份串并存**：列记编排器 spread-only 身份、metrics 记 `zero-v0`+全零分项（可区分，但列不可区分——须读 metrics）；V3 ×1.5 否决空转（期望逐位等于基准）。非复用路径列=`zero-v0`（自洽、可区分） | 不适用（无装配） |
| 错快照（另一份摘要不同的模型） | 版本串模型 sha 变（`#380fc8b8`→`#6ee9019c`）+ JSON 数字变（multiple 31.25→10.42）——**可区分**；无"与上次一致"的参照校验（预筛无冻结模型绑定，这是与②③的差距） | `spread_input_sha256` 变 → 身份串变 → 新 trial_key（实测 ab258f54→809e0301）——**可区分**（续跑/重放会因身份不同而新占额度或重放核对拒绝） | 复用核对拒绝（trial_key 全量重算不一致）→ 新占位、新 runs 行记 bt 自己的身份——**可识别** | 不适用（无成本快照；领取闸可识别的是数据内容指纹不同） |
| 错滑点比例（0.2×p90） | 版本串 `slip0.1`→`slip0.2`、JSON `slip_e` 4e-6→8e-6——**可区分** | 身份串 `slip=0.0` 恒定（基准）；0.1 只在 `slippage` 变体（单列报告，不进身份）——基准身份与执行一致，**符合** | 版本串 `+slip0.1`/`+slip0.2` 进 `_trial_key` 的 `cost_model_version`（非复用路径）——**可区分**；复用路径下 bt 执行滑点不进任何身份串（同 `--costs zero` 行） | 不适用 |

## 四、结论

### 不符合 B2 的格（现状接线，按影响排序）

1. **入口③ 复用路径"身份串 ≠ 实际执行装配"**（T247 未做点 2 的实证）：runs 列记编排器 spread-only 身份，执行可被 `--costs zero` 或 `--spread-fraction 0.2` 任意替换而不影响复用判定（身份复算只对文件与编排器算法，不对 bt 本次装配）；×1.5 否决在零成本上空转。台账内可区分（metrics_json），但"以列为身份"的任何消费方（对账、N 口径、审计）会被误导。
2. **入口③（与入口①）薄桶出场/成本按自身 p90**：主仓 `Costs` 装配原始模型、引擎查询不带 `min_days_per_hour` → 薄桶（5 天覆盖）按自身 p90 平仓/进成本门，违反"薄桶当缺桶、平仓回退有效小时最大 p90"。入口②的 `effective_model` 预过滤是唯一执行了该规则的装配。
3. **入口③/① 基准额外滑点缺省 0.1**：`--spread-fraction` 三处缺省 0.1，与"基准额外滑点=0、0.1 单列"相悖；正式关卡用缺省跑出的任何数字都不是 B2 基准口径。
4. **入口③ 隔夜费/佣金无 B2 断言**：swap/comm 按快照或 calibrated 装配（fail-closed 于缺数据，但非零值可进正式 gate），没有入口②式的"装配后断言三个零分项"。
5. **入口① 薄桶小时若被声明为进/出场小时，按自身 p90 进倍数门**（同 2 的预筛侧）。
6. **入口③ `--costs zero` 丢失薄桶禁入**（entry_policy_for 对无 spread 的 ZeroCosts 不并桶）。

### 未覆盖的格

- 入口③ 无 ×2 报告、无滑点敏感性报告（只在入口②）；入口① 没有 24 小时表/×1.5/×2 概念（其成本门是 3 倍来回倍数）；入口④ 本身不做装配（复核评估执行走入口③语义，若"同一冻结模型"要求成立，它继承入口③的全部不符合格）。
- 入口①/③ 的装配对"全零点差模型"不拒绝（无下限校验）——身份/版本串可区分，但没有任何入口核"点差非零"这一 B2 前提。
- 复核评估的三个判据（净收益>0、≥50% 保留、夏普差≥0）与成本绑定在工具层未接线（本轮只核到领取闸；正式复核执行在保管方流程，属独立复审范围）。

### 建议清单（另立任务，不在本任务改动）

1. （对 1）复用路径在 reserve 前增加"bt 本次装配成本串 == 编排器身份成本串"的一致性检查，或至少在 gate 输出与 runs 行加显式双列（`executed_cost_model_version`）；`--costs zero` 与复用路径同现时直接拒绝。
2. （对 2/5）主仓装配提供薄桶预过滤（`effective_model` 等价物）或让 `Costs.spread_p90` 透传 `min_days_per_hour`，使引擎出场回退与 B2 一致；预筛对声明小时做同样处理。
3. （对 3）正式入口（screen/gate/candidate check）的 `--spread-fraction` 缺省改 0，或在 B2 轮次内强制显式传值并记录。
4. （对 4）gate 装配后加 B2 断言（对齐 runner 的 `assert_spread_only` 语义），或提供显式的"B2 成本档"装配开关。
5. （对 6）`--costs zero` 时禁入策略仍按 sessions 政策并桶（禁入是可交易性规则，不依赖成本模型）。
6. （对附带发现 9）复用核对的数据摘要统一到"资格起点后帧"或在核对失败信息里区分"帧口径不一致"与"身份实质不一致"。
7. （对未覆盖）入口③ 补 ×2 报告与 0.1×p90 敏感性输出；或明确"敏感性只在编排器"并写进轮次规则（裁决允许：×2 的正式否决力须开跑前写进规则）。
8. 全零点差模型的下限校验（任一入口）。

以上建议全部需要独立复审后更新对应 D67（本任务未改任何 `src/`、`scripts/`、配置、候选或卡）。

## 五、钉测（tests/test_b2_cost_assembly.py）

新增 8 条用例（同提交）：
- 绿（现状即 B2）：编排器 `build_costs` 三零分项+薄桶移除；Ask 腿完整 p90 与薄桶/缺桶回退到最大有效 p90；`cost_version` 对模型与水位变化敏感（改水位元组即改身份）；`PRESSURE_SCALES=(1.5,2.0)`、`SLIPPAGE_SENSITIVITY=0.1`、`round1.VARIANTS` 含 x2/slippage；`ScaledCosts(ZeroCosts,1.5)` 恒 0（×1.5 空转的机理钉住）；领取闸凭证无成本字段、生产缺表 fail-fast。
- 红（xfail(strict=True) 钉住现状不符合 B2）：主仓 `Costs` 在薄桶小时按自身 p90（B2 应回退最大有效 p90）——`test_mainline_costs_thin_hour_exit_should_fall_back_to_max_valid_p90`；`--costs zero` 等价的零成本装配丢失薄桶禁入（B2 应仍禁入）——`test_mainline_zero_costs_should_keep_thin_hour_entry_ban`。
- 全部合成库（合成点差缓存或最小 meta 哨兵，与 `tests.test_iterate_round1.make_store` 同一份 `synthetic.synth_spread_payload`）、临时目录、不连终端、不读真实数据。
- 实测（经互斥包装前台串行）：`tests/test_b2_cost_assembly.py` **6 passed, 2 xfailed（3.54s）**——两条 xfail(strict=True) 按设计钉住红点（现状不符合 B2 的两处，修接线后须删 xfail 改断言）；借夹具回归 `tests/test_iterate_cards_b2.py` **12 passed（550.04s）**；守卫 `tests/test_t209_terminal_guard.py + tests/test_t217_static_gate.py + tests/test_repo_hygiene.py` **49 passed, 3 skipped（18.17s）**。T209 静态守卫过（本文件无内联子进程源）。

## 六、执行命令与边界自查

- 工作树：`git worktree add <工作区外>/t257-cost-assembly -b t257-cost-assembly main`（起点 `3b6a61e`，开工前后 `git status --porcelain` 为空）。
- 探针：venv 解释器运行 5 个临时目录内脚本（合成库构造 + `run_round1` 沙盒 + `bt gate`/`bt candidate check` 子进程（包装脚本仅 monkeypatch 卡文件 git 状态替身 + 调 `mod.main`，与 `tests/test_iterate_cards_b2.py` 同法）+ `OfficialTrialLedger(sandbox=True)` 领取闸 + 主仓 `build_costs` 直调）。每次运行只写系统临时目录，收尾按确切路径删除。
- 未读任何真实数据/生产台账/锁箱/留出段；未连终端；未 import MetaTrader5；未联网；未 `taskkill`/结束任何进程；未改 `src/`、`scripts/`、配置、候选、卡、T217 钉死五文件；未 pip install。
