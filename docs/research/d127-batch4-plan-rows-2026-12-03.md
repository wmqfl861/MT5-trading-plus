# D127 生产端第四批④：行生产适配器——实现说明（2026-12-03）

主会话（D45，`src/mt5quant/prob/` 唯一写者）。分支 `d127-batch4-rows`，起点 `52a4f99`（第三批③的顶；第三批合入 main 之后本批才合入）。

**模型留痕（D129；codex 2026-12-03 裁决 Q7，`docs/reviews/2026-12-03-d129-plan-codex-ruling.md`）**：实现与本文——主会话（GLM-5.4、思考等级 max）。首次独立评审记录 `docs/reviews/2026-12-03-d127-batch4-review.md`（`3d5a7b6`）由 GLM-5.3-Flash／思考等级 max 完成，原文保留，按裁决不作为合入依据；GLM-5.4／max 的复审记录另见 `docs/reviews/2026-12-03-d127-batch4-review-glm54.md`。

## 0. 依据、范围与提交

**依据**（codex 2026-12-02 裁决 D127，`docs/reviews/2026-12-02-t236c-sign-codex-ruling.md` 第四节批次表第四批，原文）：「实现合成可验的行生产适配器。白名单放行并进入标签流程的触发事前登记，`day_id` 只取信号根 UTC 开盘日，用 `date.fromisoformat(day_id).toordinal()` 转核内整数，验决策或成交跨日。按 D-1 留缺失、按 S3 对账毛 R，构造真正的 `d61_v2a.PlanRow` 后交 `estimate_v2a`。训练分母不得从 `enter` 记录倒推。真实产品产数仍归 T236-g。」

**接口规格**：T236-c 规格 §2.2–2.4（`docs/research/t236-c-interfaces.md`，在 main）；参考实现是研究侧的 `scripts/research/t236/sparse.py`（本批不改它）。核是 `src/mt5quant/prob/d61_v2a.py`（本批不改）。

| 提交 | 内容 | 改动面 |
| --- | --- | --- |
| `95b1e72` | 红测 `tests/test_prob_plan_rows.py` 与父红档 | 只加两个文件 |
| `14f5fab` | 实现 `src/mt5quant/prob/plan_rows.py`（新，385 行） | 只加一个文件 |
| `1221c5a` | 变异自查后补两条测试（§5） | 只改测试 |
| （本文所在提交） | 实现说明 | 只加本文 |
| （勘误提交，2026-12-03） | 按 codex 裁决 Q5 与 Flash 评审 N3–N5：补一条多行登记序测试（§5 末）、本文勘误（§9）与模型留痕 | 只改测试与本文；`plan_rows.py` 零改动 |
| （第二次勘误提交，2026-12-03） | 按 GLM-5.4／max 复审记录（`docs/reviews/2026-12-03-d127-batch4-review-glm54.md`，`7b50533`）的 R1–R4：补三条测试——亚秒时刻序、`counts()` 拒未知格、特征冲突后特征表未污染（§5 末）；更正 §3 的 N4 段并补首败用例（§9）；§4、§8、§9 的补充 | 只改测试与本文；`plan_rows.py` 零改动 |

**不做**：真实产品产数（T236-g）；合成域默认支持契约（`PlanBook(support=…)` 必填）；`plan_rows.py` 之外 `src/` 零改动；核 `d61_v2a.py`、`decision_v2.py`、T217 钉死五文件零改动（blob 与 main 逐一相同，见 §8）；没有生产调用方接入。

## 1. 条款与落点

| 条款 | 函数 | 规则 | 代表用例 |
| --- | --- | --- | --- |
| 信号根 UTC 开盘日是 `day_id` 的唯一来源 | `utc_open_date` | tz-aware datetime 或带偏移 RFC 3339 → UTC → `YYYY-MM-DD`；naive、无偏移、解析失败一律拒 | `test_utc_open_date_ruling_hand_example`、`…_accepts_z_string_and_aware_datetime`、`…_rejects`（8 例） |
| 外部串 ↔ 核内整数的唯一转换 | `day_ordinal`、`date_from_ordinal` | `date.fromisoformat(validate_day_id(day_id)).toordinal()`；逆变换 `date.fromordinal(i).isoformat()`，范围 `1..date.max` | `test_day_ordinal_ruling_hand_example`、`…_roundtrip_matches_stdlib`、`…_rejects_non_strict`（10 例）、`test_date_from_ordinal_rejects`（7 例） |
| 验决策或成交跨 UTC 日 | `signal_event_crosses_utc_day`；`PlanRowRef.crosses_decision_day`／`crosses_fill_day`；`PlanBook.crossing_rows` | 信号根与事件的 UTC 日期不同即跨日；`day_id` 仍取信号根日 | `test_signal_event_crosses_utc_day_hand_example`、`…_same_utc_day_is_not_crossing`、`test_register_day_id_follows_signal_root_when_events_cross_utc_day`、`test_crossing_rows_lists_only_rows_whose_events_cross` |
| 触发事前登记 | `PlanBook.register` | 签名只有触发事实与两个可选时刻，没有结局、没有 `day_id`；格须在白名单内（局面 S1/S2 × 动作 A1/A2 × 特征 f0/f1/na）；决策不早于信号根开盘、成交不早于决策（同时刻放行）；同（局面, 动作, 计划日）特征冲突即拒；坏登记不留半行、不污染特征表 | `test_register_signature_has_no_outcome_and_no_day_id`、`…_returns_sequential_ids_and_rows_snapshot`、`…_same_day_multiple_triggers_share_one_planned_day`、`…_feature_conflict_rejected_atomically`、`…_rejects_non_whitelisted`（9 例）、`…_rejects_naive_or_bad_event_times_and_stays_atomic`、`…_rejects_decision_before_signal`、`…_rejects_fill_before_decision` |
| 必填支持契约（S2） | `PlanBook(support=…)`、`check_support` | 恰含 win/loss/time；每项严格递增的闭区间；端点是有限 binary64 数（整数须无损）；可见收益落在闭区间内（端点放行），越界即停、保留原值、不裁剪 | `test_plan_book_requires_explicit_support`、`…_support_validation`（10 例）、`…_support_converts_and_is_isolated`、`test_check_support_closed_interval_endpoints_accepted`、`…_outside_rejected_with_value_in_message`（6 例）、`…_rejects_bad_outcome_or_value`（8 例）、`…_rejects_invalid_support` |
| 毛 R（S3） | `gross_r_exact`、`gross_r_from_engine_trade`、`PlanBook.settle_from_engine_trade` | 毛 R = 扣费前毛利 ÷ 初始风险金额；与引擎 A 的 `Trade` 对账：扣费前毛利 = `gross + slippage_cost + spread_cost`（`gross` 已含点差与滑点），净额 = `gross − commission + swap`；成本只扣一次；入核的是毛 R | `test_gross_r_exact`、`…_rejects`（12 例）、`test_gross_r_from_engine_trade_hand_example`、`…_adds_back_costs_once_in_engine_sign`、`…_rejects`（8 例）、`test_settle_from_engine_trade_hand_example`、`…_outside_support_changes_nothing` |
| 结算一次一件 | `PlanBook.settle`、`_open_entry` | 结局词表内、毛 R 在该结局的闭区间内；已结算的行不得再结算；拒绝不改行 | `test_settle_visible_outcome_reflected_in_rows_and_finalize`、`test_settlement_is_single_use_and_exclusive`（4 例）、`test_settle_rejects_bad_outcome_or_gross`（10 例）、`test_settle_rejects_bad_row_id`（5 例） |
| 结局有、计划行无 | `_open_entry`、`audit_settlement_keys_against_plan` | 越界 `row_id` 抛 IndexError、不建行（名单先于结局）；审计返回没有对应计划行的结算键（原样保留键对象），审计本身不产行 | `test_settle_unknown_row_raises_index_error_and_adds_nothing`、`test_audit_returns_orphans_as_given_and_adds_no_rows`、`…_rejects_bad_key_shape`（6 例）、`…_rejects_invalid_day_id_and_non_book` |
| D-1 留缺失 | `PlanBook.settle_missing` | 原因词表 `purge`／`end_of_data`／`followup_incomplete`；行保留、结局与收益留空；与 `settle` 互斥；未结算的行在 `finalize()` 里同样是 `(None, None)` | `test_settle_missing_keeps_row_with_none_none`（3 例）、`…_rejects_reason_outside_vocabulary`（7 例） |
| 同日多信号 | `PlanBook.counts` | 各记一行、日只计一个计划日；计数照录核 `_aggregate`：`planned_days` = 不同计划日数、`visible_days` = 有可见行的日数、`missing` 按行计（含未结算行）、`outcome_counts` 按 win/loss/time 序 | `test_register_same_day_multiple_triggers_share_one_planned_day`、`test_counts_hand_example`、`test_counts_match_kernel_aggregate_on_mixed_book` |
| 构造真正的 `PlanRow` 交核 | `PlanBook.finalize`、`estimate_from_book` | 按登记序构造 `d61_v2a.PlanRow`，`day_id` = 核内 ordinal；`estimate_from_book` 用书自己的支持契约直调 `d61_v2a.estimate_v2a`，核的 ValueError 收为 ModelSchemaError；查询格须在核的白名单内（`S2:A1` 的行可登记、入池，但不可查询） | `test_finalize_rows_are_kernel_rows_with_builtin_int_ordinals`、`test_estimate_from_book_equals_kernel_on_finalized_rows`、`…_accepts_missing_rows_as_kernel_does`、`…_rejects_non_whitelisted_or_nonunit_z`（4 例）、`…_requires_plan_book`、`test_s2_a1_rows_register_and_pool_but_are_not_queryable`、`test_action_layer_days_are_shared_across_situations_in_kernel` |
| 训练分母不从 `enter` 记录倒推 | `counts`、`estimate_from_book` | 计划日数只来自登记的计划行（含缺失与未结算行） | `test_planned_days_not_derived_from_enter_records` |

## 2. 手算例（都可脱离代码复算）

- **裁决手例**：`2026-12-02T03:00:00+05:00` 是 UTC `2026-12-01T22:00:00Z` → `day_id = "2026-12-01"` → `date(2026, 12, 1).toordinal() = 739951`。
- **跨日**：信号根 `2026-12-01T23:00:00Z`、决策 `2026-12-02T00:30:00Z` → 跨日 True，`day_id` 仍是 `2026-12-01`；决策 `2026-12-01T23:59:59Z` → False。偏移写法 `2026-12-02T05:30:00+05:00` 规范化后是 `2026-12-02T00:30:00Z`。
- **S3 对账（T236-c §2.4 的签定向量）**：gross −90、滑点 −5、点差 −5、佣金 10、swap 2、风险 100 → 扣费前毛利 = −90 + (−5) + (−5) = −100 → 毛 R `−1.0`；净额 = −90 − 10 + 2 = −98 → 净 R `−0.98`（两值都与字面量 8 字节相同）。
- **S3 对账（引擎 A 的正量口径）**：`Trade.slippage_cost`、`spread_cost` 是已含在 `gross` 里的正的拆分金额（`engine_a.py` 构造 Trade 处）。gross 8、滑点 1、点差 1、佣金 0.5、swap 0、风险 10 → 毛 R `(8+1+1)/10 = 1.0`、净 R `(8−0.5)/10 = 0.75`；佣金改成 5、swap 改成 −2 → 毛 R 仍 `1.0`、净 R `0.1`（成本只扣一次、佣金与隔夜费不进毛 R）。
- **计数手例一**（`test_counts_hand_example`）：第 0 日两行（一行 win 可见、一行 `purge` 缺失），第 1 日一行 loss 可见，第 2 日一行未结算 → `row_count 4`、`planned_days 3`、`visible_days 2`、`outcome_counts (1, 1, 0)`、`missing_count 2`。
- **计数手例二**（`test_counts_match_kernel_aggregate_on_mixed_book`，60 日；5 的倍数日登记 f1、其余日登记 f0；4 的倍数日两行、7 的倍数日未结算、其余可见）：f0 = 计划日 48、行 60、可见日 43、缺失 17；f1 = 计划日 12、行 15、可见日 11、缺失 4；两特征计划日不重合，合计计划日 60。
- **动作层按日跨局面合并**（核的现状）：同一日既有 `S2:A1` 又有 `S1:A1` 的可见行，动作层只计一个可见日（10 行、5 个计划日、5 个可见日）。

## 3. 读数

| 运行 | 提交／状态 | 读数 | 时段（UTC） |
| --- | --- | --- | --- |
| 父红（父提交 `52a4f99` 的独立检出，测试文件原样拷入） | 父版 | 整文件收集错误 1 error（`ImportError: cannot import name 'plan_rows'`）——全新模块，父版红只能是收集错误 | 12-03 00:02:38–00:02:41 |
| 实现版首跑 | `14f5fab` 的工作树 | 153 过 2 败 | 12-03 00:00:34–00:00:37 |
| 实现版（测试修正后） | `14f5fab` | 156 过 | 12-03 00:02:06–00:02:09 |
| 回归集 | `14f5fab` | 866 过 3 跳 | 12-03 00:03:31–00:04:28 |
| 变异自查 | `14f5fab` | 20 个变异 18 杀 2 存活（§5） | 12-03 00:06–00:08 |
| 补测后的实现版＋三守卫 | `1221c5a` | 237 过 3 跳（新文件 157 过） | 12-03 00:09:37–00:10:10 |
| 两个存活变异复验 | `1221c5a` | 各 1 红 | 12-03 00:10:10–00:10:15 |
| 补测（勘误提交；codex 裁决 Q5、Flash 评审 N5） | 勘误提交的工作树 | 158 过（新增 1 例）；反转 `finalize()` 登记序的变异在该例上 1 败 / 157 过（`git archive` 临时副本，用后删除） | 12-03 02:13:33–02:13:40 |
| 补测（第二次勘误提交；GLM-5.4／max 复审 R1–R3） | 第二次勘误提交的工作树 | 168 过（新增 10 例：1 + 8 + 1）；复审存活的四个变异 y4、y4b、y5、y6a 在该测试文件上分别 1 败／167 过、1 败／167 过、4 败／164 过、1 败／167 过（`%TEMP%` 临时副本，用后删除） | 12-03 04:56:51；04:57:59–04:58:10 |

回归集文件：`tests/test_prob_plan_rows.py`、`tests/test_prob_model_v2.py`、`tests/test_prob_d61_whitelist.py`、`tests/test_prob_label_end_of_data.py`、`tests/test_prob_day_cost.py`、`tests/test_prob_opportunity_id.py`、`tests/test_d61_v2a.py`、`tests/test_prob_decision_v2.py`、`tests/test_t237_1_p2v2_fixtures.py`、`tests/test_t237_4_acceptance.py`，加 `tests/test_repo_hygiene.py`、`tests/test_t209_terminal_guard.py`、`tests/test_t217_static_gate.py`。全部经互斥包装前台串行。

**实现版首跑的两处失败都是测试自身的笔误**（实现不动，只改测试）：

1. `test_counts_match_kernel_aggregate_on_mixed_book` 最初的写法在已经登记 f0 的同（局面, 动作, 计划日）上再登记 f1——这本就该按特征冲突拒掉（`ModelSchemaError: … 特征冲突`）。改成 5 的倍数日登记 f1、其余日登记 f0。
2. `test_s2_a1_rows_register_and_pool_but_are_not_queryable` 最初把 `S1:A1` 的三行登记在 `S2:A1` 已占用的日 0–2 上，期望动作层可见日 `123`；核的 `_aggregate` 按计划日跨局面合并，同日只计一个可见日，实际 `120`。改成登记在不相交的日 200–202 上，并另立 `test_action_layer_days_are_shared_across_situations_in_kernel` 把核的这个现状钉住。

父红是在这两处修正**之后**、用最终提交的测试文件重取的。

**两处自报读数的分列（Flash 评审 N4；codex 裁决 Q5）**：①变异 m1 的「首败位置」——自报「11 过后首败」，独审复跑为 85 过后首败；两个自报数字各自为真，差异来自变异放置而非 `-x` 计数口径——改 `day_ordinal()` 时 11 过后首败于 `test_day_ordinal_ruling_hand_example`，改 `register` 时 85 过后首败于 `test_register_returns_sequential_ids_and_rows_snapshot`（GLM-5.4／max 复审 R4 更正；本句原文「首败用例相同，差异来自 `-x` 首败即停的计数口径」不实，见 §9）；原始输出未存档。②实现版首跑「153 过 2 败」合计 155，与修正后的 156 例之间有 1 例缺口；原始输出未存档，**无法核实**（修正两处笔误时是否另增一例不能排除）。两处都以最终受控版本的独立复跑为准（下表与复审记录）。

## 4. 与参考实现的差异

参考实现是研究侧的 `scripts/research/t236/sparse.py`（在 main）。同名函数的算法、公式、拒绝面照录；下表是逐项对照（读的是 main 上那份的 L191–L512）：

| 项 | 参考实现（研究侧） | 本模块（生产端） |
| --- | --- | --- |
| `PlanBook` 的支持契约 | `support=None` 时取合成域默认 `DEFAULT_SUPPORT` | 必填关键字参数，不带默认（S4：真实支持集须由责任方另签） |
| 支持端点 | 有限数；`下端 > 上端` 拒（相等放行） | 有限 binary64 数（整数须无损）；须严格 `下端 < 上端`（与核 `_validate` 同口径；D127「生产端对各结局的支持端点执行 `lo < hi`」） |
| `register` 的参数 | 信号根时间 + 格键 | 另收 `decision_utc`、`fill_utc` 两个可选时刻并核时刻序（争议 2） |
| `PlanRowRef` | `settled` 是字段 | `settled` 是属性；另带信号根、决策、成交的规范时刻与两个跨日标志 |
| `finalize()` | 核形 **字典** 序列（`PlanRow` 的位置序） | 真正的 `d61_v2a.PlanRow` 序列（D127「构造真正的 `d61_v2a.PlanRow`」） |
| `counts()` | 返回研究侧自己的 `LayerCounts` | 返回核的 `d61_v2a.LayerCounts` |
| `expected_layer()` | 有（读侧期望回退层，供构造侧与测试对账） | 没有——层由核决定，生产端不另写一份选层规则 |
| 交核 | 无（T236-d 的估计入口负责把字典构造成 `PlanRow`） | `estimate_from_book`（直调 `d61_v2a.estimate_v2a`） |
| 引擎成交结算 | 无（只有 `settle`） | `settle_from_engine_trade`（S3 对账后结算） |
| 跨日清单 | 无 | `crossing_rows()` |
| schema 类拒绝的异常 | 裸 `ValueError` | `ModelSchemaError`（`ValueError` 子类，与 `model_v2` 同口径）；越界 `row_id` 仍是 IndexError、形状错误仍是 TypeError（与参考实现相同） |
| 时刻比较 | 无时刻比较 | 用解析后的 datetime，不用规范串的字典序——带亚秒与不带亚秒的规范串，字典序与时间序不一致（`…00.500Z` 字典序小于 `…00Z`，时间上却更晚） |
| 溢出 | 大整数在 `math.isfinite` 处抛 `OverflowError`；金额相加溢出不拦 | 都受控收为 ModelSchemaError |
| `check_support` 的核验范围 | 只核所查结局的端点——所查结局缺键时 `ValueError`，其它结局的键与端点不核 | 每次调用都对**全部结局**核验支持契约（恰含 win/loss/time、每项严格递增的闭区间、端点有限 binary64）——残缺或非法的 support 直调即拒，合法端点可取（收紧方向；Flash 评审 N3、codex 裁决 Q5 核销表） |
| `counts()` 的格核验 | 不核格键是否在白名单内——未知格返回全零计数 | 先过 `_require_cell`（白名单之外 `ModelSchemaError`，收紧方向；复审 R7 补列；`test_counts_rejects_non_whitelisted`） |
| `check_support` 的返回值 | 返回 `None` | 返回 binary64 值（`settle` 存的就是它；复审 R7 补列） |

## 5. 变异自查

做法：对 `14f5fab` 的 `plan_rows.py` 逐个施加单点变异（每次一个，改完即跑 `tests/test_prob_plan_rows.py`，跑完从 git 还原），经互斥包装。`-x` 首败即停，所以「首败位置」是首败前通过的用例数。

| 变异 | 首跑结果 | 补测后 |
| --- | --- | --- |
| m1 ordinal 多 1 | 杀（11 过后首败） | — |
| m2 跨日判定取反 | 杀（30） | — |
| m3 成本相减而非加回 | 杀（46） | — |
| m4 毛 R 与净 R 对调 | 杀（46） | — |
| m5 支持端点允许相等 | 杀（78） | — |
| m6 闭区间改开区间 | 杀（56） | — |
| m7 不拒特征冲突 | 杀（88） | — |
| m8 允许重复结算 | 杀（101） | — |
| **m9 越界上界 `>=` 改 `>`** | **存活** | 杀（116） |
| m10 缺失行填假结局 | 杀（123） | — |
| m11 只有未结算行的日不计缺失 | 杀（123） | — |
| m12 决策跨日标志恒 False | 杀（86） | — |
| m13 缺失词表收窄为只剩 `purge` | 杀（103） | — |
| m14 审计永不报孤儿键 | 杀（141） | — |
| **m15 允许决策早于信号根** | **存活** | 杀（98） |
| m16 溢出守卫失效 | 杀（44） | — |
| m17 `day_id` 取自决策时刻 | 杀（86） | — |
| m18 已标缺失的行可再结算 | 杀（103） | — |
| m19 允许成交早于决策 | 杀（97） | — |
| m21 核的 ValueError 不包装 | 杀（136） | — |

两条存活的处置（`1221c5a`，只改测试）：m9——恰为行数的 `row_id` 在变异体上仍是 IndexError（下标越界），只是丢了受控消息；补「恰为行数」一例并核消息含「名单先于结局」。m15——「决策早于信号根开盘」的检查实现了，但原有用例只覆盖了「成交早于信号根」；新增 `test_register_rejects_decision_before_signal`。

没有做的等价变异（说明理由）：`settle` 存原值还是存 `check_support` 的返回值——对被接受的 int／float 输入两者数值相同，核的 `_number` 两种都收，行为等价。

**评审自加变异 x6（反转 `finalize()` 的登记序）的补测**（勘误提交；codex 裁决 Q5、Flash 评审 N5）：行序是调用方可观察的契约，核聚合逐位相同只回答了数值后果。新增 `test_finalize_keeps_registration_order_with_distinguishable_rows`——五行、内容可区分（计划日 4/1/4/2/1、两个局面、三种特征，win／loss／缺失／time 结算都有），登记序既不是按日序也不是按格序；同时断言 `rows()` 与 `finalize()` 的逐位顺序，以及与反转序列、按（日, 局面, 特征）排序的序列都不等。变异体（`for e in reversed(self._entries)`）上恰 1 败 / 157 过（02:13:36–02:13:40 UTC，`git archive` 临时副本）。

**复审存活的四个变异的补测**（第二次勘误提交；GLM-5.4／max 复审 R1–R3）：y4、y4b——`register` 的时刻序核验改用规范串字典序；y5——`counts()` 去掉格核验；y6a——特征表在冲突核验之前被改写。新增 `test_register_time_order_compares_moments_not_canonical_strings`、`test_counts_rejects_non_whitelisted`（8 个参数）、`test_register_feature_conflict_leaves_feature_table_unpolluted`；四个变异体上分别 1 败／167 过、1 败／167 过、4 败／164 过、1 败／167 过（04:57:59–04:58:10 UTC）。§5 表的编号没有 m20：自查时 m20 是「结算键类型放宽」、与 m8 重复，合并进 m8 后编号未重排（复审 R7）。

## 6. 自报争议（请独审逐条裁）

1. **S3 手例里滑点、点差的符号**：T236-c §2.4 的签定向量把滑点、点差写成 −5、−5；引擎 A 实际把它们记成**正的**拆分金额（`slippage_cost = (入场滑点 + 出场滑点) × 手数 × 合约大小`，已含在 `gross` 内）。公式 `gross + slippage_cost + spread_cost` 是签定的，本批照录；按引擎的真实符号，同一公式把成本加回（`…_adds_back_costs_once_in_engine_sign`）。签件向量按引擎口径读相当于「负的成本金额」，物理上不会出现。建议在接口文档给手例加一句符号说明（纯文档，改不改请裁）；本批没有动签件文档。
2. **`register` 的时刻序核验超出了签件与参考实现**（参考实现的 `register` 没有时刻参数）。选了 fail-closed：决策不早于信号根开盘、成交不早于决策，同时刻放行（bar 收盘 = 下一根开盘的口径）。若裁定不要这道检查，删三行加两条用例即可。
3. **`counts()` 复刻了核 `_aggregate` 的计数逻辑**而没有调用核的私有函数——`counts()` 要能用于不可查询的格（`S2:A1`），且核的 `_aggregate` 吃的是 Fraction 值对。一致性由 60 日混合册上的逐项相等（含手算 48/60/43/17 与 12/15/11/4）与 `estimate_from_book(...).cell` 钉住。
4. **父红只有收集错误**——全新模块拿不到逐例的行为红。判别力由 §5 的变异自查承担：20 个变异全部被杀，其中 2 个是先存活后补测的。
5. **动作层按日跨局面合并是核的现状**，本批只钉不改；它意味着同一日里 `S2:A1` 与 `S1:A1` 都有可见行时动作层只计一个可见日。是否符合 K 系条款的意图请裁（不属于本批范围，但会影响 T236-d/e 的计量口径）。
6. **`check_support` 每次调用都重新核一遍支持契约**——`settle` 热路径上多一次映射核验；没有缓存是为了不持有可能被调用方改动的引用。量级是每行一次三键核验，未做性能测量。

## 7. D125

本模块的公开名字共十一个：`utc_open_date`、`day_ordinal`、`date_from_ordinal`、`signal_event_crosses_utc_day`、`gross_r_exact`、`gross_r_from_engine_trade`、`check_support`、`PlanRowRef`、`PlanBook`、`audit_settlement_keys_against_plan`、`estimate_from_book`。前十个与参考实现同名，`estimate_from_book`（及方法 `crossing_rows`、`settle_from_engine_trade`）是本批新增。全仓 `git grep -l -F` 逐名核对：在仓库里引用这些名字的只有 `tests/test_prob_plan_rows.py` 与 `tests/test_t236_sparse.py`——后者用 `spec_from_file_location` 按文件路径装载研究侧那份（模块名 `t236c_sparse`，经 `sp.` 引用），与本模块没有 import 关系；并入 main 后两者同名不同模块并存。没有改任何既有函数的签名或调用方式。

## 8. 哈希（口径：`git show <提交>:<路径>` 原始字节）

| 路径 | 提交 | blob | 字节 | 原始字节 SHA-256 |
| --- | --- | --- | ---: | --- |
| `src/mt5quant/prob/plan_rows.py` | `14f5fab` | `2ae1bc58…8ce07d` | 19,508 | `db97f4359cdbabc4d70fc86458db5a0475795533b485996c6bcc26827c621064` |
| `tests/test_prob_plan_rows.py` | `1221c5a` | `825c79b3…1b051e` | 32,117 | `362eb9f7e48387afb1c1a649a3b9fd2c6f660214cf146cc844106361a552d405` |
| `docs/reviews/probes/2026-12-03-d127-batch4-parent-red.txt` | `95b1e72` | `e7d85ddc…0c43b0` | 1,802 | `8775f5cc195a8d4213a93c44755297999f4d13d2f2d880a9a1a8e36839b9114a` |
| `src/mt5quant/prob/d61_v2a.py`（未改，与 main 同） | `1221c5a` | `aa58e328…30d6b0` | 10,795 | `9ca551ca57ec8f764a10bf549d4b44b2dbc03c4dfc4d72425eae86fa6c3f70e9` |
| `src/mt5quant/prob/decision_v2.py`（未改，与 main 同） | `1221c5a` | `a352fe03…cd5a1d` | 41,135 | `91da496f70982b4eca7fd97e61bf9a44d42e9f3cbcb8bc640082781f8f3e3e9f` |
| `src/mt5quant/prob/model_v2.py`（未改，与第三批顶同） | `1221c5a` | `deb02e0d…022e73` | 106,874 | `9b81cc02c57a6ad20f8c3c2a88e205fcaf7cfb46725176eb98fe5176de80f5c1` |

T217 钉死五文件在 `1221c5a` 的 blob 前缀：`level_decision.py` `ce0b9541`、`tables.py` `892666e4`、`decision.py` `d68326a7`、`candidates.py` `861a8b23`、`prob_mode.py` `49520a8e`——与 main 逐一相同。

勘误提交不改 `plan_rows.py`：`src/mt5quant/prob/plan_rows.py` 相对 `14f5fab` 零改动。

勘误提交 `a3a5934`：`tests/test_prob_plan_rows.py` blob `47a329bb…`、本文 blob `3d5bda95…`（复审记录 §3.5 已补；复审 R11）。第二次勘误提交：`tests/test_prob_plan_rows.py` blob `abb6ab43…`；本文 blob 以合入提交为准。

## 9. 勘误（2026-12-03；codex 裁决 Q5 与 Flash 评审 `3d5a7b6` 的非阻断项）

| 来源 | 处置 |
| --- | --- |
| Flash 评审 N1（S3 手例的符号） | 由 codex 裁决 Q5 第 2 项闭合：T236-c 接口 §2.4 加日期勘误——「−5／−5、swap +2」是带符号的算术校验向量；引擎 A 的 `slippage_cost`、`spread_cost` 是已含在 `gross` 内的拆分成本金额，按引擎口径以 `gross + slippage_cost + spread_cost` 还原扣费前毛利、以 `gross − commission + swap` 得净额，再分别除以风险额。签件手例的 `−1.0R／−0.98R` 与引擎正量手例的 `1.0R／0.75R` 都保留；本文 §2 的两个手例不变。 |
| Flash 评审 N2（动作层按日跨局面合并） | codex 裁决 Q5 第 4 项认领现核行为：同一动作在同一全局计划日的跨局面行共用一个动作层日权重，该日有可见行则动作层计一个可见日；判别例（两局面合计 10 行、5 个计划日、5 个可见日）由 T236-d 在接口说明与独审读数中明列，由 e 在行定义与输出中区分原查询格与实际回退层；`C_all` 始终对原查询格的 θ 判覆盖。本文 §2 末条（动作层按日跨局面合并）与 `test_action_layer_days_are_shared_across_situations_in_kernel` 不变。 |
| Flash 评审 N3（`check_support` 全量核验） | 保留（收紧方向）；§4 差异表补列一行。 |
| Flash 评审 N4（两处自报读数无档案） | §3 分列两处读数，缺原始载体的原因记「无法核实」；以最终受控版本的独立复跑为准。 |
| Flash 评审 N5（`finalize()` 按登记序无多行用例） | §5 末补一条多行、内容可区分的登记序断言，确认反转 `finalize()` 的变异 x6 被杀。 |
| 本文 §6 自报争议 2（`register` 的时刻序核验超出签件） | codex 裁决 Q5 第 3 项：保留——对实际提供的时刻核「信号根开盘 ≤ 决策 ≤ 成交」，只给成交时核「信号根开盘 ≤ 成交」，允许相等与合法跨日；比较解析后的 UTC 时刻，倒序原子拒绝，`day_id` 始终取信号根 UTC 开盘日。实现与既有用例不变。 |
| S1（机会 ID 变体收紧，不属本批） | codex 裁决 Q5 第 1 项：生产与研究参考读端对新机会 ID 命名空间同步收紧，单列小提交、共用同一预期表。另立，不在本批。 |
| 复审 R4（§3 的 N4 段表述不实） | 更正：m1 按变异放置有两种读数（改 `day_ordinal()` 时 11 过后首败于 `test_day_ordinal_ruling_hand_example`；改 `register` 时 85 过后首败于 `test_register_returns_sequential_ids_and_rows_snapshot`），两个自报数字各自为真；codex Q5 要求的首败用例同时补上。 |
| 复审 R1–R3（测试强度缺口） | 补三条测试（§5 末），复审存活的 y4、y4b、y5、y6a 全部被杀；`plan_rows.py` 零改动。 |
| 复审 R7（§4 差异表漏列、§5 编号跳号） | §4 补 `counts()` 的格核验与 `check_support` 的返回值两行；§5 说明没有 m20 的原因。 |
| 复审 R8（只给成交且早于信号根时的消息措辞） | 记录备查，本批不改：消息把信号根开盘时刻称作「决策时刻」（`plan_rows.py` `register` 的成交序分支）；措辞修正归后续批次。 |
| 复审 R11（§8 未录勘误提交的 blob） | §8 补 `a3a5934` 与第二次勘误提交的测试文件 blob。 |
| 复审 R13（合入次序） | 按 codex Q3：最终代码独签（`7b50533`，绑 `a3a5934`；第二次勘误只改测试与本文）→ 并入最新 main → 在待合入的固定提交上过分支 CI → 主会话合入并做集成回归与旧卡逐位回归。 |
| 复审 R6、R9、R10（除法上溢、`_normalize_timepoint` 的宽松、`-0.0` 毛 R） | 记录备查；R6 建议跟进批或 T236-g 接线前给两个商加 `math.isfinite` 守卫或在文档写明范围；R10 是否延伸到毛 R 由跟进批裁。 |
