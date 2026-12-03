# 2026-12-03 · D127 生产端第四批④（行生产适配器）GLM-5.4／max 独立复审（D62，Spec／Quality 双栏；按 codex Q3 对 Flash 评审 `3d5a7b6` 重审）——**签出，绑定 `a3a5934`**：Spec／Quality 双栏通过、无阻断；裁决「第四批 ④」行与 N3 逐条落实（事前登记无结局无 `day_id`、`day_id` 只取信号根 UTC 开盘日、`fromisoformat().toordinal()` 唯一转换、跨日探测、D-1 词表同一对象、S3 两口径 8 字节、真正 `PlanRow` 交核且九格 40 叶逐位相同、训练分母只来自登记行、严格 `lo < hi` 与端点放行、`support` 必填）；父红 1 error 复现；dd29b67 上 29 个变异 23 杀 6 存活、a3a5934 上 x6 与四种行序变异被新用例杀（1 败 / 157 过）；自写探针 P1–P12 全过；对 Flash 记录：结论同意，N4 的「首败用例相同」与 Flash 记录 §七 的「sparse 45 例」不同意（m1 的 11／85 之差来自变异放置，sparse 实为 44 例），N5 应作合入前补测条件（a3a5934 已闭合）；前向兼容实验 325 过无红，`plan_rows._finite` 在跟进批合入后成为死代码、建议届时删除；非阻断十三条（三条测试强度缺口、§3 N4 段表述不实、§2.4 勘误载体未落地、辅助函数除法上溢未受控等）；评审中途因编码套餐用量上限中断一次（02:44–04:05 UTC），恢复后临时目录完好、已得读数未重做

- **评审人**：D62（未参与该实现的独立评审）。
- **评审模型与思考等级**：GLM-5.4／max——子代理运行环境自报的模型与推理档位；单一模型全程、无中途切换。子代理只能如实转述运行环境的声明，实际请求模型须由主会话按 D129 第④款以该子会话的请求或用量记录核验。
- **会话标识（脱敏）**：子代理会话 `agent_1d89d666-cd45-4e7a-a3ea-54805d186616`；工作区目录名 `664d5945-068c-46aa-ba82-7141f134aa13`（路径略）。
- **时间（UTC，系统时钟）**：第一段 2026-12-03T02:00:36Z–02:44:28Z；中断（编码套餐 5 小时用量上限，错误 1308，约 02:44Z 触发，03:07:07Z 重置）；第二段 2026-12-03T04:05:54Z 起，终读提交时间见本记录提交。
- **基线与被审提交**：工作树 `<工作树>`，分支 `d127-batch4-rows`。开始时顶 `dd29b67`（合并提交，父 `3d5a7b6` 与 main `e203a95`），复审任务书以此顶下达；复审期间主会话提交勘误 `a3a5934`（父 `dd29b67`；只改 `tests/test_prob_plan_rows.py`（+32）与实现说明（+23）），并要求把最终结论绑定 `a3a5934`。**本记录的结论绑定 `a3a5934`；`dd29b67` 的读数保留为对照。** 评审期间 main 由 `e203a95` 推进到 `596bd48`（仅文档提交）。
- **依据**：复审任务书（`%TEMP%` 下文件，要点：原任务书全部 Spec／Quality 栏＋复审增补 B／C／D＋边界＋记录格式）；原任务书（父红复核、笔误判定、变异与七组对抗探针清单、六条争议）；codex 2026-12-02 裁决 D127（`docs/reviews/2026-12-02-t236c-sign-codex-ruling.md` 四(a) 批次表「第四批 ④」行、四 N3、四(f)）；codex 2026-12-03 裁决（`docs/reviews/2026-12-03-d129-plan-codex-ruling.md`，main `ee79673`，Q3、Q5、Q7）；Flash 评审记录 `docs/reviews/2026-12-03-d127-batch4-review.md`（`3d5a7b6`，待裁定对象）；实现说明 `docs/research/d127-batch4-plan-rows-2026-12-03.md`（`dd29b67` 版与 `a3a5934` 勘误版）；父红档 `docs/reviews/probes/2026-12-03-d127-batch4-parent-red.txt`；接口规格 `docs/research/t236-c-interfaces.md` §2.2–2.4；研究侧参考实现 `scripts/research/t236/sparse.py`（L162–L179、L191–L512）；核 `src/mt5quant/prob/d61_v2a.py`（`_validate` L123–172、`_aggregate` L175–200、`estimate_v2a` L203–256）；`src/mt5quant/backtest/engine_a.py`（`Trade` 字段 L183–199、构造处 L504–527）；`src/mt5quant/prob/model_v2.py`（`_err`／`_require_*`／`_instant`／`validate_day_id`）与 `decision_v2.py`（`_normalize_timepoint` L163–192）；跟进批顶 `e0e92d2` 的 `model_v2.py` 差异。
- **基线核对**：02:00:36Z `git rev-parse --short HEAD` = `dd29b67`、分支 `d127-batch4-rows`、`git status --porcelain` 为空。`git diff --name-only e203a95 dd29b67` 恰五个文件（均为新增）：`src/mt5quant/prob/plan_rows.py`、`tests/test_prob_plan_rows.py`、父红档、实现说明、Flash 评审记录；`e203a95..a3a5934` 仍是这五个文件。**不该动的没动**（blob 与 `e203a95` 逐一相同，`dd29b67` 与 `a3a5934` 均核）：核 `d61_v2a.py` `aa58e328`、`decision_v2.py` `a352fe03`、`opportunity_id.py` `eb6d628a`、`model_v2.py` `deb02e0d`、T217 钉死五文件（`level_decision.py` `ce0b9541`、`tables.py` `892666e4`、`decision.py` `d68326a7`、`candidates.py` `861a8b23`、`prob_mode.py` `49520a8e`）、`config/gates.toml` `fc8e7af4`；D118 路径（`scripts/live_*.py`、`src/mt5live`、`src/mt5gw`、`scripts/risk_process.py`）与 `tests/fixtures_p2v2/`、`config/` 相对 `e203a95` 零改动。`a3a5934` 相对 `dd29b67` 只多两个提交内文件；`plan_rows.py` 的 blob 自 `14f5fab` 起一直是 `2ae1bc58`；Flash 记录 blob `711c0dad` 未被改动。本批未触及 v1 路径任何文件，(f) 的旧卡逐位回归仍由主会话的合并态回归承担。
- **方式**：工作树只读，唯一写入是本文件。探针、变异、父红、前向兼容实验全部在 `%TEMP%` 下自建目录里的 `git archive` 副本中进行（`52a4f99`＋`95b1e72` 测试文件、`dd29b67`×3、`a3a5934`），均在 02:08:59–02:09:07Z 与 02:20:29–02:20:32Z 从提交对象导出，与工作树状态无关。pytest 一律经互斥包装前台串行、一次一份，`-p no:cacheprovider`、`PYTHONDONTWRITEBYTECODE=1`；探针以 `python -I -B -X utf8` 运行，只用标准库与副本自身代码，路径作参数。变异用精确锚串单点替换、逐次还原并核 SHA-256。时间从系统时钟取 UTC。

## 结论

**签出（绑定 `a3a5934`）。** 第四批④按裁决逐条落实：`PlanBook.register` 只收触发事实（签名无结局、无 `day_id`），格不在白名单／时刻坏／特征冲突／时刻序四类失败全部原子拒、不留半行、不污染特征表；`day_id` 的唯一来源是信号根 UTC 开盘日（裁决手例 `2026-12-02T03:00:00+05:00` → `2026-12-01` → `739951` 经标准库独立复算一致），`day_ordinal`／`date_from_ordinal` 是外部串与核内整数的唯一转换；跨 UTC 日的决策与成交被认出而 `day_id` 仍取信号根日，时刻用解析后的 datetime 比较（亚秒规范串的字典序陷阱独立证实存在且被实现规避）；D-1 词表就是 `model_v2.MISSING_REASONS` 同一对象，缺失与未结算行保留为 `(None, None)`；S3 两口径（签件带符号向量 −1.0R／−0.98R、引擎正量口径 1.0R／0.75R）8 字节钉住，入核的是毛 R；`finalize()` 产出真正的 `d61_v2a.PlanRow`，`estimate_from_book` 与直调核在九个白名单查询格、三种选中层上全字段逐位相同；训练分母只来自登记的计划行；支持端点严格 `lo < hi`、可见毛 R 恰在闭区间端点放行、越界即停不裁剪；`support` 必填，全仓无生产调用方。父红 1 error 复现；`a3a5934` 的新用例把反转 `finalize()` 登记序的变异杀掉。对 Flash 评审记录：签出结论同意；它的两处读数陈述不成立（m1 的「首败用例相同」、`test_t236_sparse.py`「45 例」）；它对 N5「无行为后果」的定性我只同意数值一面。无阻断项；非阻断十三条见 §五。

| 栏 | 结论 | 依据 |
| --- | --- | --- |
| Spec | 通过（裁决第四批④行 + N3 + (f) + 接口规格 §2.2–2.4 逐条落实，见 §一） | 代码落点 + 已提交测试（a3a5934：158 例）+ 评审探针 P1–P11 |
| Quality | 通过（见 §二、§四、§八） | 父红复核、笔误独立判定、dd29b67 上 29 个变异、a3a5934 上 11 个、探针、参考实现对照、哈希复算、入库卫生；ruff 缺席处以 AST 检查代跑 |

**阻断清单：无。**

## 一、Spec 对照表（裁决 → 落点 → 证据 → 结论）

落点均在 `src/mt5quant/prob/plan_rows.py`（`14f5fab` 起未改，下称本模块）。

| # | 要求 | 落点 | 证据（已提交测试 + 评审探针） | 结论 |
| --- | --- | --- | --- | --- |
| 1 | 事前登记：白名单放行并进入标签流程的触发事前登记；签名只有触发事实与两个可选时刻，没有结局、没有 `day_id` | `PlanBook.register`（L233–268）：`[self, signal_bar_open_utc, situation, action, feature, decision_utc, fill_utc]`，后五 keyword-only | `test_register_signature_has_no_outcome_and_no_day_id`；四类失败：`…rejects_non_whitelisted`（8 例）、`…rejects_naive_or_bad_event_times_and_stays_atomic`、`…feature_conflict_rejected_atomically`、`…rejects_decision_before_signal`／`…rejects_fill_before_decision`；探针 P4（21 项）：五类失败后 `rows()`／`crossing_rows()`／`finalize()` 皆空，同（局面, 动作, 计划日）登记另一特征与同一特征都成功；冲突被拒后原特征仍可登记、冲突特征仍被拒 | 通过 |
| 2 | `day_id` 只取信号根 UTC 开盘日；naive／无偏移／小写 z／解析不了都拒 | `utc_open_date`（L52–56）、`_moment`（L41–45）、register L252 | 裁决手例：探针 P9 纯标准库复算（UTC `2026-12-01T22:00:00Z` → `2026-12-01`）；P3(g) 在 `register` 内复现；`test_utc_open_date_rejects` 8 例；P10 与参考实现在 26 个时刻输入上接受／拒绝面逐一相同 | 通过 |
| 3 | `date.fromisoformat(day_id).toordinal()` 唯一转换；严格 `YYYY-MM-DD`（周历日、基本格式、带时刻、空白、非法日期都拒） | `day_ordinal`（L59–62，经 `model_v2.validate_day_id`）、`date_from_ordinal`（L65–68，范围 1..`date.max`） | 手例 `739951`（P9）；`test_day_ordinal_rejects_non_strict` 10 例；P10 的 26 个日期输入（含全角与阿拉伯-印度数字、周历日两种写法、长度 11 的串）与参考实现逐一相同；`date_from_ordinal(10**400)` 本模块受控拒、参考实现泄漏 `OverflowError` | 通过 |
| 4 | 验决策或成交跨日；跨日时 `day_id` 仍取信号根日；偏移写法规范化后同日 | `signal_event_crosses_utc_day`（L71–75）、行上 `crosses_decision_day`／`crosses_fill_day`（L265–266）、`crossing_rows()`（L317–320） | `test_signal_event_crosses_utc_day_hand_example` 等三条、`test_register_day_id_follows_signal_root_when_events_cross_utc_day`、`test_crossing_rows_lists_only_rows_whose_events_cross`；探针 P3（23 项）：亚秒对（信号 `…T23:00:00Z`、决策 `…T23:00:00.500Z`）放行且不误判跨日，倒序对拒；跨日行 `day_id` 不变；`+05:30`／`-05:00` 写法规范化；同时刻放行；只给成交按信号根量跨日；`crossing_rows()` 按登记序；行上标志与公开谓词逐行一致 | 通过（注：亚秒字典序陷阱只有探针核过，已提交测试无对应用例，见 §五 R1） |
| 5 | D-1 留缺失：词表恰 `purge`／`end_of_data`／`followup_incomplete`（与 `model_v2.MISSING_REASONS` 同一对象）；行保留、`(None, None)`；与 `settle` 互斥；未结算行同留空 | `settle_missing`（L299–305）；`MISSING_REASONS` 自 `model_v2` 导入（L26） | `test_vocab_matches_kernel_and_label_layer`；P11：`pr.MISSING_REASONS is mv.MISSING_REASONS`、`PLAN_FEATURES is d61_v2a._FEATURES`、`OUTCOMES is d61_v2a._OUTCOMES`；`test_settle_missing_keeps_row_with_none_none` 3 例、`…rejects_reason_outside_vocabulary` 7 例；P5：三种原因的行在 `finalize()` 都是 `(None, None)`；`test_settlement_is_single_use_and_exclusive` 4 组合 + P5 四组合第二步拒且行不变 | 通过 |
| 6 | S3 对账毛 R：扣费前毛利 = `gross + slippage_cost + spread_cost`，净额 = `gross − commission + swap`，各除以初始风险金额（> 0）；入核的是毛 R | `gross_r_exact`（L90–96）、`gross_r_from_engine_trade`（L99–116）、`settle_from_engine_trade`（L288–297） | 签件向量 −1.0R／−0.98R 与引擎正量口径 1.0／0.75（及佣金 5、swap −2 → 净 0.1）经 P9 纯算术 8 字节复算；`…hand_example`、`…adds_back_costs_once_in_engine_sign`；风险 ≤ 0、NaN/Inf、bool、字符串、`10**400` 共 20 例拒；相加溢出 4 路受控（P5、P10）；`test_settle_from_engine_trade_hand_example`（入核毛 R）+ P5（越支持契约行未结算） | 通过（注：除法上溢未受控，见 §五 R6） |
| 7 | 构造真正的 `d61_v2a.PlanRow` 后交 `estimate_v2a`；`estimate_from_book` 与直调核在九个白名单查询格逐位相同 | `finalize()`（L322–327）、`estimate_from_book`（L375–385） | `test_finalize_rows_are_kernel_rows_with_builtin_int_ordinals`、`test_estimate_from_book_equals_kernel_on_finalized_rows`；**探针 P1**：80 日混合册（种子 540127；143 行 = 101 可见／21 缺失／21 未结算；13 行决策跨日、15 行成交跨日；44 个多行日；四对 × 三特征；Z 串／aware datetime／偏移串混给）九格 × 40 叶 = 360 叶，`estimate_from_book` 与「评审自建 `PlanRow` 直调核」逐位相同（浮点 8 字节），1164 项；400 日册（660 行，选中层 action／parent）2715 项、1500 日册（2597 行，九格全选 `cell`）8526 项同样全同；行序反转后直调核亦逐位相同 | 通过 |
| 8 | 训练分母不得从 `enter` 记录倒推：`planned_days` 只来自登记的计划行（含缺失与未结算）；越界 `row_id` 抛 IndexError 且不建行；审计返回孤儿键且不产行 | `counts()`（L329–348）、`_open_entry`（L270–280）、`audit_settlement_keys_against_plan`（L354–372） | `test_planned_days_not_derived_from_enter_records`、`test_counts_hand_example`、`test_counts_match_kernel_aggregate_on_mixed_book`（手算 48/60/43/17 与 12/15/11/4 经 P9 暴力复算一致）、`test_settle_unknown_row_raises_index_error_and_adds_nothing`、`test_audit_returns_orphans_as_given_and_adds_no_rows`；**探针 P2**（两册各 41 项）：12 个格的 `counts()` == 评审独立计数器（取自评审自己的登记记录）== 独立计数器（取自 `rows()`），9 个可查询格 == 核 `cell`，`S2:A1` == 核私有 `_aggregate`；三特征计划日不重合时 `parent` 的行数／可见日／缺失／结局计数 == 各特征之和 | 通过 |
| 9 | N3：支持端点严格 `lo < hi`；可见毛 R 恰在闭区间端点放行；越界即停、保留原值、不裁剪 | `_validated_support`（L136–137）、`check_support`（L149–151） | `test_plan_book_support_validation` 10 例、`test_check_support_closed_interval_endpoints_accepted`、`…outside_rejected_with_value_in_message` 6 例；P7：三结局两端点都放行，越界消息带原值、结局名与区间；P10：参考实现放行相等端点、本模块拒（差异表第 2 行方向属实） | 通过 |
| 10 | 真实产品产数仍归 T236-g：无生产调用方；`PlanBook(support=…)` 必填、不带合成域默认 | `PlanBook.__init__`（L223，keyword-only 无默认） | `test_plan_book_requires_explicit_support`；P7 签名核对；`git grep -n -F plan_rows a3a5934 -- src scripts` 零命中（`src/`、`scripts/` 内无任何文件 import 或提及本模块） | 通过 |
| 11 | 不该做的没做：没有 T236-g、没有改核、没有改 T217 钉死文件、没有改 v1 路径 | — | 基线核对（头部）：blob 逐一比对；改动面恰五个文件，唯一的源码改动是无人 import 的新模块 | 通过 |
| 12 | 与参考实现对照：实现说明 §4 差异表逐行核；同名函数在等价输入上行为一致 | §4 表（`dd29b67` 12 行 + `a3a5934` 1 行） | **探针 P10**：210 项 = 等价输入 187 项逐一相同（值按 8 字节、异常按族；`ModelSchemaError` 归入 `ValueError` 族）+ 23 项按成文差异的方向核实（见 §2.6）；差异表 13 行逐行属实；另有两处成文未列的收紧（见 §五 R7） | 通过 |

## 二、Quality

### 2.1 父红复核（`52a4f99` 副本 + `95b1e72` 测试文件原样拷入，实跑）

| 项 | 自报 | 我复跑 | 判定 |
| --- | --- | --- | --- |
| 父红 | 整文件收集错误 1 error（`ImportError: cannot import name 'plan_rows'`） | **1 error in 1.13s**，同一 ImportError，`tests/test_prob_plan_rows.py:27` 顶层 import（02:18:22–02:18:25Z） | 逐字一致 |
| 「全新模块的父红只能是收集错误」 | — | 父副本无 `src/mt5quant/prob/plan_rows.py`（`find_spec('plan_rows')` 为 None）；测试文件顶层 import 使整文件在收集期失败 | 说法成立 |
| 绿（`dd29b67` 副本） | 新文件 157 过 | **157 passed**（`mut` 副本基线 02:23:57–02:24:10Z；`final` 副本与 `test_t236_sparse.py` 合跑 201 = 157 + 44） | 一致 |

「判别力由变异自查承担」是否足够：对新模块，逐例行为红在父版物理上不可得，这一说法成立；但「变异自查承担判别力」只有在变异面足够宽时才成立。实跑结果：实现自报的六个（含 m1 的两种放置）与 Flash 自加的七个读数全部复现；我自己加的 14 个里在 `dd29b67` 上有 5 个存活（连同 x6 共 6 个），说明 `dd29b67` 的 157 例对「行序」「亚秒字典序」「`counts()` 的格核验」「冲突被拒后的特征表」四类行为没有钉住。实现正确性由探针独立证实；`a3a5934` 补了行序一条，其余三条列非阻断（§五 R1–R3）。

### 2.2 实现版首跑两处失败的独立判定（实现说明 §3；原写法无提交载体，按自报描述独立复算——探针 P8）

| # | 自报 | 我的独立复算 | 裁定 |
| --- | --- | --- | --- |
| 1 | `test_counts_match_kernel_aggregate_on_mixed_book` 最初在同（局面, 动作, 计划日）已登记 f0 后再登记 f1，本就该按特征冲突拒 | P8(a)：同格同日先 f0 后 f1 → `ModelSchemaError`（特征冲突）；接口规格 §2.3 成文「特征冲突即拒」 | **测试笔误属实**。原写法构造的输入不可能通过任何正确实现；修正只改输入构造（f1 挪到 5 的倍数日），断言（48/60/43/17、12/15/11/4、parent 各和）未放宽 |
| 2 | `test_s2_a1_rows_register_and_pool_but_are_not_queryable` 最初把 S1:A1 三行登记在 S2:A1 已占用的日 0–2 上，期望动作层可见日 123，实际 120 | P8(b)：动作层 123 行 / **120 可见日** / 120 计划日；P8(d)：绕开适配器直接构造 `PlanRow` 交核，同日 S1/S2 各一行 → 动作层 10 行 / 5 计划日 / 5 可见日；参考实现 `expected_layer` 的池可见日跨局面按日合并（5）；P8(c)：挪到不相交的日 200–202 → 123/123 | **测试笔误属实**。原期望值 123 与核、参考实现双方口径矛盾；修正改输入构造并**新增**一条钉核现状的断言，只收紧 |

**综合裁定：两处都不是「改断言迁就实现」。** 旁证：`1221c5a` 相对 `14f5fab` 只改 `tests/test_prob_plan_rows.py`（19 增 1 删），实现零改动。

### 2.3 变异复验表（`dd29b67` 副本，最终版 157 例，`-x` 首败即停；「N 过」= 首败前通过数）

**2.3.1 实现说明 §5 的六个（m1 按两种放置各跑一次）**

| 变异 | 内容 | 首败用例（通过数） | 与自报／Flash 对照 | 结论 |
| --- | --- | --- | --- | --- |
| m1A | `day_ordinal()` 返回 `toordinal() + 1`（函数层） | `test_day_ordinal_ruling_hand_example`（**11** 过后） | 与实现自报「11 过后首败」一致 | 杀 |
| m1B | `register` 存 `day_ordinal(day_id) + 1`（登记层） | `test_register_returns_sequential_ids_and_rows_snapshot`（**85** 过后） | 与 Flash 复跑（85）一致 | 杀 |
| m3 | 成本相减而非加回 | `test_gross_r_from_engine_trade_hand_example`（46） | 自报 46、Flash 46 | 杀 |
| m6 | 闭区间改开区间 | `test_check_support_closed_interval_endpoints_accepted`（56） | 自报 56、Flash 56 | 杀 |
| m9 | 越界上界 `>=` 改 `>` | `test_settle_unknown_row_raises_index_error_and_adds_nothing`（116） | 自报 116、Flash 116 | 杀 |
| m15 | 允许决策早于信号根 | `test_register_rejects_decision_before_signal`（98） | 自报 98、Flash 98 | 杀 |
| m17 | `day_id` 取自决策时刻 | `test_register_day_id_follows_signal_root_when_events_cross_utc_day`（86） | 自报 86、Flash 86 | 杀 |

**2.3.2 Flash 自加的七个（x5 按两种读法各跑一次）**

| 变异 | 内容 | 首败用例（通过数） | 与 Flash 对照 | 结论 |
| --- | --- | --- | --- | --- |
| x1 | `crosses_fill_day` 恒 False | `test_register_day_id_follows_signal_root_when_events_cross_utc_day`（86） | 一致 | 杀 |
| x2 | `counts()` 的 `planned_days` 按行数计 | `test_register_same_day_multiple_triggers_share_one_planned_day`（87） | 一致 | 杀 |
| x3 | `settle_from_engine_trade` 把净 R 入核 | `test_settle_from_engine_trade_hand_example`（122） | 一致 | 杀 |
| x4 | `_require_cell` 放行 S3 | `test_register_rejects_non_whitelisted[cell0]`（89） | 一致 | 杀 |
| x5 | 支持契约核验完全不核键集 | `test_check_support_rejects_invalid_support`（71） | 首败位与通过数不同——见 x5b | 杀 |
| x5b | 支持契约核验只核子集（缺结局拒、多结局放行） | `test_plan_book_support_validation[bad3]`（76） | 与 Flash（76，`[bad3]`）一致——Flash 的 x5 是这一读法 | 杀 |
| x6 | `finalize()` 行序反转 | **无首败，157 全过** | 一致 | **存活** |
| x7 | `_open_entry` 不核 `row_id` 类型 | `test_settle_rejects_bad_row_id[-1]`（117） | 一致 | 杀 |

**2.3.3 评审自加的十四个（任务书建议的七个已被 Flash 占用，另起 y 系）**

| 变异 | 内容 | 首败用例（通过数） | 结论与行为后果 |
| --- | --- | --- | --- |
| y1 | `rows()` 行序反转 | `test_register_returns_sequential_ids_and_rows_snapshot`（85） | 杀 |
| y2 | `finalize()` 按（日, 局面, 特征）排序 | **157 全过** | **存活**（`a3a5934` 被新用例杀） |
| y3 | `crossing_rows()` 反转 | `test_register_day_id_follows_signal_root_when_events_cross_utc_day`（86） | 杀 |
| y4 | `register` 决策序核验改用规范串字典序 | **157 全过** | **存活**。后果：带亚秒的合法登记会被误拒（`…00.500000Z` 字典序小于 `…00Z`）；实现用的是 datetime 比较，正确，只是无用例钉住 |
| y4b | `register` 成交序核验改用规范串字典序 | **157 全过** | **存活**，同上 |
| y5 | `counts()` 去掉格核验 | **157 全过** | **存活**。后果：未知格返回全零计数而不是拒；实现正确（P11：`S3`／`A3`／`f2`／`s1` 均 `ModelSchemaError`），无用例钉住 |
| y6a | 特征表在冲突核验之前被改写（被拒的登记污染特征表） | **157 全过** | **存活**。后果：冲突被拒后该格记成被拒的特征，原特征再登记会被误拒；实现正确（P4），无用例钉住 |
| y6b | 特征表先于时刻序核验落账（且冲突核验因此失效） | `test_register_feature_conflict_rejected_atomically`（88） | 杀 |
| y6c | 冲突核验与特征落账整体前移到时刻序核验之前 | `test_register_rejects_naive_or_bad_event_times_and_stays_atomic`（97） | 杀——已提交测试钉住了「时刻序失败不污染特征表」 |
| y7 | `estimate_from_book` 忽略 `lb_z` | `test_estimate_from_book_rejects_non_whitelisted_or_nonunit_z[over3]`（155） | 杀 |
| y8 | 审计不核 `day_id` | `test_audit_rejects_invalid_day_id_and_non_book`（149） | 杀 |
| y9 | `check_support` 只核所查结局的端点（参考实现行为） | `test_check_support_rejects_invalid_support`（71） | 杀 |
| y10 | 删去 `_finite` 的 `OverflowError` 包装 | `test_gross_r_exact_rejects[10**400-100.0]`（44） | 杀（`dd29b67` 的 `model_v2` 下包装是必需的；跟进批之后见 §四） |
| y12 | 只给成交时跳过成交序核验 | `test_register_rejects_naive_or_bad_event_times_and_stays_atomic`（97） | 杀——codex Q5 第 3 项「只给成交时核信号根开盘 ≤ 成交」有用例钉住 |

**`dd29b67` 合计 29 个变异：23 杀 6 存活**（存活：x6、y2、y4、y4b、y5、y6a）。另有两个变异体第一版是我自己的语法错误（x1 少一个右括号、y10 留下无 `except` 的 `try`），各得「1 error（收集）」，记为无效尝试、作废后改正重跑，不计入。

### 2.4 `a3a5934` 上的变异（158 例）

| 变异 | 结果 | 说明 |
| --- | --- | --- |
| x6（反转 `finalize()`） | **1 failed, 140 passed**，首败 `test_finalize_keeps_registration_order_with_distinguishable_rows` | 与主会话自报「1 败 / 157 过」一致（140 + 17 = 157 过） |
| y2（按（日, 局面, 特征）排序） | 1 failed, 140 passed，同上 | 新用例也杀 |
| y2b（仅按日稳定排序）／y2c（左旋一位）／y2d（按（局面, 动作, 特征）排序） | 各 1 failed, 140 passed，同上 | 新用例对任意重排都有效 |
| y1／y3 | 85／86，首败仍是旧用例 | 杀 |
| y4／y4b／y5／y6a | 各 158 全过 | **仍存活**（§五 R1–R3） |

合计 11 个：7 杀 4 存活。

### 2.5 对抗探针表（评审自写，`dd29b67` 副本，`python -I -B -X utf8`，标准库 + 副本自身代码；全部通过）

| 探针 | 做法 | 读数 |
| --- | --- | --- |
| P1 核逐位对照 | 三本确定性伪随机册（80／400／1500 日；每日 1–3 行、同格同日单特征、约 70% 可见／15% 缺失／15% 未结算、15% 跨 UTC 日、约 20% 带亚秒；信号以 Z 串／aware datetime／偏移串混给；约 30% 经 `settle_from_engine_trade` 结算）；九个白名单查询格逐一比较 `estimate_from_book`、评审自建 `PlanRow` 直调核、行序反转后直调核的全部 40 个叶字段（浮点 8 字节）；另核快照与评审自己的登记记录逐行一致 | 1164／2715／8526 项全过；九格在三种选中层（action／parent／cell）下都逐位相同 |
| P2 计数对照 | `counts()` 对评审独立计数器（登记记录版与 `rows()` 版）、对核 `cell`、对核私有 `_aggregate`（`S2:A1`）；三特征计划日不重合时 `parent` 各项 == 各特征之和 | 两册各 41 项全过 |
| P3 时刻边界 | 字典序陷阱（标准库与规范输出形 `.500000Z`）、亚秒对放行与倒序拒、跨日保 `day_id`、偏移写法、同时刻、只给成交／只给决策、`crossing_rows()` 登记序、标志与谓词一致、可选时刻的坏输入 | 23 项全过 |
| P4 原子性 | 五类失败登记之后无行、同格异特征与同特征都能再登记；冲突被拒后原特征可登记、冲突特征仍被拒、别的动作／别的日不受影响 | 21 项全过 |
| P5 结算矩阵 | 四种先后组合第二步拒且行不变；越支持契约行未结算；`10**400` 与金额相加溢出 6 路都是 `ModelSchemaError`，无 `OverflowError`／`KeyError`／`AttributeError` 外泄；形状错误 `TypeError`；整数毛 R 存成内置 float | 76 项全过 |
| P6 审计 | 返回同一键对象、不产行、一次性迭代器可用、12 种坏键形与 4 种坏容器都是 `TypeError`、7 个非法日 `ModelSchemaError` | 31 项全过 |
| P7 支持契约隔离 | 改调用方字典与改返回副本都不影响书；`OrderedDict`／`MappingProxyType`／列表二元组可用；`2**53` 放行、`2**53+1` 与布尔端点拒；每次调用重核全部结局；消息指位 | 36 项全过 |
| P8 首跑两处笔误 | 见 §2.2 | 5 项全过 |
| P9 手例复算 | 纯标准库：裁决手例、跨日、S3 两口径 8 字节、60 日计数手例暴力复算、动作层 10/5/5 | 17 项全过 |
| P10 参考实现对照 | 同名函数在 210 个输入上的接受／拒绝面与值 | 187 项逐一相同 + 23 项成文差异方向核实（见 §2.6） |
| P11 杂项 | `PlanRow` 无 `row_id`（位置是核行与计划行的唯一对应）；辅助函数除法上溢返回 `inf`、书路径被 `check_support` 拦住；`-0.0` 毛 R 带符号位存入而核输出逐位不变；`np.float64` 收为内置 float、`np.int64` 与 `np.datetime64` 拒；`counts()` 未知格拒；核的 `ValueError` 消息原样透传；词表是同一对象；快照不可变 | 29 项全过 |
| P12 静态检查（代跑本机缺席的 ruff） | AST 版 E9／F401／F821／F841，先在埋了 4 处违规的文件上自测（全部命中） | `plan_rows.py`、测试文件（`dd29b67` 与 `a3a5934` 两版）：0 发现 |

### 2.6 代码质量

- **fail-closed**：全模块只有两处 `except`——`_finite` 把 `OverflowError` 收为 `ModelSchemaError`，`estimate_from_book` 把核的 `ValueError` 收为 `ModelSchemaError`（消息原样透传，P11）；无裸 `except`、无吞异常、无静默回退。结算、登记、审计的每条拒绝路径都由已提交测试或探针核过。
- **错误信息**：支持契约、越界、格不在白名单、行越界、特征冲突的消息都带定位信息（结局名、端点、原值、格键、行号），P7／P11 抽核。一处措辞不实：只给成交、且成交早于信号根时，消息写「成交时刻 X 早于决策时刻 <信号根开盘时刻>」——被比较的是信号根开盘而不是决策时刻（§五 R8）。
- **docstring 与实现**：`register`、`finalize`、`counts`、`settle_missing`、`check_support` 的表述与实现一致；`_finite` 的 docstring 在跟进批合入后不再属实（§四）。
- **未用导入**：无（P12）。T217 的 F401 守卫本机因 ruff 缺席跳过，CI 上会跑。
- **跨模块引用私有名**：本模块从 `model_v2` 引 `_err`／`_instant`／`_require_*`，并以 `d61_v2a._FEATURES`／`_OUTCOMES` 取词表。包内既有写法相同：`model_v2.py` 自 `decision_v2` 引 `_normalize_timepoint`、`_require_finite as _finite_raw`、`_require_int as _int_raw`、`_require_str as _str_raw`，自 `artifact` 引 `_atomic_write_bytes`、`_canonical_bytes`；`production_adapter.py` 引 `_input_reasons`、`_run_feasibility_kernel` 与 `mt5data.sessions._session_policy_from_dict`；`h_readonly_precheck.py` 引 `mt5data.ext.merge` 的私有名。与既有写法一致。
- **别名与可变状态**：`support` 属性每次返回副本；`_validated_support` 每次重建 `bounds`，不持有调用方的引用（P7）。

### 2.6.1 与参考实现的成文差异逐行核（实现说明 §4；探针 P10 的 23 项方向核实）

| §4 行 | 参考实现 | 本模块 | 核实 |
| --- | --- | --- | --- |
| 支持契约 | `None` 取 `DEFAULT_SUPPORT` | 必填 | 属实（D1：`PlanBook(support=None)` 参考放行、本模块拒） |
| 支持端点 | `下端 > 上端` 拒、相等放行 | 严格 `下端 < 上端` | 属实（D2：`check_support` 与 `PlanBook` 各一例） |
| `register` 参数 | 无时刻参数 | 多两个可选时刻并核时刻序 | 属实 |
| `PlanRowRef` | `settled` 是字段 | 属性 + 时刻与跨日标志 | 属实 |
| `finalize()` | 字典序列 | 真正 `PlanRow` | 属实（P10 按字段逐项相同） |
| `counts()` | 研究侧 `LayerCounts` | 核的 `LayerCounts` | 属实（6 个格逐项相同） |
| `expected_layer()` | 有 | 无 | 属实 |
| 交核／引擎结算／跨日清单 | 无 | `estimate_from_book`／`settle_from_engine_trade`／`crossing_rows` | 属实 |
| 异常 | 裸 `ValueError` | `ModelSchemaError`（子类），IndexError／TypeError 不变 | 属实（接受／拒绝面逐一相同） |
| 时刻比较 | 无 | datetime 比较 | 属实（P3）；已提交测试无用例钉住（y4／y4b 存活） |
| 溢出 | 大整数在 `math.isfinite` 泄漏 `OverflowError`（`date.fromordinal(10**400)` 亦然）；相加溢出不拦、返回 `inf` | 都收为 `ModelSchemaError` | 属实（D13a 六例、D13b 四例）。注：只覆盖大整数与相加溢出，商的上溢未受控（§五 R6） |
| `check_support` 核验范围（`a3a5934` 新增行） | 只核所查结局的端点，缺键 `ValueError`，其它结局不核 | 每次核全部结局 | 属实（D14 四例：缺其它结局、多结局、其它结局倒序或相等——参考放行、本模块拒） |

成文未列、P10 查出的两处收紧（都是无害的收紧，建议补进差异表，§五 R7）：`counts()` 对格键做白名单核验（参考实现不核、返回全零计数；D15）；`check_support` 返回该收益的 binary64 值（参考实现返回 `None`；D16）。

### 2.6.2 文档一致性

- **实现说明（`dd29b67` 版）**：§1 条款表与实现一致；§2 手例经 P9 复算一致；§3 读数中 1 error、157、237 = 157 + 80、158（`a3a5934`）与我的实跑相符；「回归集 866 过 3 跳」是在 `14f5fab`（测试 156 例）上取的，我没有在 `14f5fab` 上复跑，按 `dd29b67` 读数同一文件集是 787 + 80 = **867 过 3 跳**（十文件 = 157 + 563 + 67，`dd29b67` 上多出的 1 例就是 `1221c5a` 补的 `test_register_rejects_decision_before_signal`）；§5 变异表 20 行（m1–m19、m21；**编号跳过 m20**，无 m20 行）自报的 m1／m3／m6／m9／m15／m17 六个读数全部复现；§7 D125 与我的 `git grep` 一致（见下）；§8 哈希六项逐项相符（见 §3.5）。
- **D125（`a3a5934` 与 `dd29b67` 结果相同）**：十一个公开名逐个 `git grep -l -w -F`（`tests src scripts`）。`utc_open_date`、`day_ordinal`、`date_from_ordinal`、`signal_event_crosses_utc_day`、`gross_r_exact`、`gross_r_from_engine_trade`、`check_support`、`PlanBook`、`audit_settlement_keys_against_plan` 九名命中 `{sparse.py, plan_rows.py, test_prob_plan_rows.py, test_t236_sparse.py}`；`PlanRowRef` 只命中两个实现模块（两个测试文件都不按名引用它）；`estimate_from_book`（及 `crossing_rows`、`settle_from_engine_trade`）只命中本模块与其测试。引用这些名字的测试文件 `tests/test_prob_plan_rows.py` 与 `tests/test_t236_sparse.py` 都在测试组里跑过；后者以 `spec_from_file_location("t236c_sparse", …)` 按路径装载研究侧参考实现，`sparse.py` 不 import `mt5quant`，两者与本模块没有 import 关系。没有改任何既有函数的签名或调用方式。
- **实现说明（`a3a5934` 勘误版）**：见 §八(c)。

### 2.7 入库卫生

`a3a5934` 上五个新增文件（经 `git show` 原始内容）按 `tests/test_repo_hygiene.py` 的五条正则（`account_at_server`、`exness_server`、`local_path`、`ipv4`、`account_number`）扫描：**零命中**。父红档里的路径全部是占位符（`<venv>`、`<pytest_one>`、`<工作树>`、`<标准库>`）。本记录同样只用占位符。

## 三、对 Flash 评审记录（`3d5a7b6`）的逐条裁定

### 3.1 Spec／Quality 结论复核

| Flash 的结论 | 我的独立复核 | 裁定 |
| --- | --- | --- |
| Spec 通过；裁决行逐条落实（其 §一 12 行） | 12 行逐条独立核实（§一）；落点行号与函数名相符 | **同意** |
| Quality 通过；父红 1 error 复现；13 变异 12 杀 1 存活；探针 216 项；哈希六项相符 | 父红与哈希复现；13 个变异的读数除 m1 的说明与 x5 的读法外全部复现（§3.4）；探针结论（核逐位、计数、时刻、原子性、结算、审计、隔离、参考对照）我都独立复算成立 | **同意签出结论**；支撑读数有三处不成立，见 §3.2 N4、§3.4 |
| 「对 385 行新模块这个判别强度充分」 | `dd29b67` 上我另有 5 个存活变异（除 x6 外），判别强度没有它说的那么充分；实现本身经探针核实正确 | **不同意这一句的强度**；不影响签出 |
| 「存活者 x6 无行为后果」 | 数值上成立（行序反转后直调核九格逐位相同，P1）；但 `PlanRow` 没有 `row_id`，位置是核行与计划行的唯一对应，行序是调用方可观察的契约 | **部分不同意**，见 N5 |

### 3.2 非阻断 N1–N5 逐条

| 项 | Flash 的定性 | 我的裁定 | 理由 |
| --- | --- | --- | --- |
| N1（S3 手例的滑点、点差符号；建议给签件加符号说明） | 非阻断，实现正确 | **同意，非阻断** | 我自己读了 `engine_a.py`：`Trade` 字段注释（L193–198）写明 `gross` 已含价差与滑点、`slippage_cost`／`spread_cost` 是「拆分用，已含在 gross 内」、swap ≤ 0、`net = gross − commission + swap`；构造处 L504 `gross = (exit − entry) × dir × lots × cs`，出场价已扣 `slip`（空头再加 `spr`），L524–525 的两个拆分金额是正的。实现者的读码属实，公式在两种符号约定下都是「把已含在 gross 里的成本加回」，本批照录签定公式并用 8 字节钉住两个口径，实现无错。codex Q5 第 2 项已批准给接口 §2.4 加日期勘误；**该勘误截至本评审时尚未写入** `docs/research/t236-c-interfaces.md`（该文件 blob `47dc6464` 在分支、main `596bd48`、跟进批三处相同，不含勘误文字）——闭合载体待主会话落地（§五 R5） |
| N2（动作层按日跨局面合并，转 T236-d 注意） | 非阻断，本批正确 | **同意，非阻断** | 核 `_aggregate`（L175–200）只按 `day_id` 全局分组，`action_rows`（L209）只按 `action` 过滤，所以同日两个局面的可见行共享一个动作层可见日；P8(d) 绕开适配器直调核复证 10/5/5，参考实现 `expected_layer` 同口径。本批只钉不改，不影响本批正确性。codex Q5 第 4 项已认领现核行为 |
| N3（`check_support` 全量核验未列入差异表） | 非阻断，记录在案 | **同意，非阻断；`a3a5934` 已补列** | §4 新增行对参考实现的描述属实（P10 D14）。另有两处同类未列的收紧（`counts()` 格核验、`check_support` 返回值），建议一并补列 |
| N4（m1 首败位 11 对 85；首跑 155 对 156） | 非阻断；「首败用例相同、数不同」；差异归因于自报按红测版 156 例前缀计 | **非阻断同意；两处陈述不同意** | ① 我把「ordinal 多 1」按两种放置各跑一次：改 `day_ordinal()` 函数 → 首败 `test_day_ordinal_ruling_hand_example`，**11 过**（= 自报）；改 `register` 的 `ordinal` → 首败 `test_register_returns_sequential_ids_and_rows_snapshot`，**85 过**（= Flash 的读数）。两个数字各自为真，**首败用例并不相同**；差异来自变异放置，不是 `-x` 的计数口径，红测版与终版在这两个位置之前的用例序列相同。② 「153 + 2 = 155 对 156」无原始载体，确实无法核实；`dd29b67` 上 157 = `1221c5a` 新增 1 例 + 156，与「修正后 156」自洽。以最终受控版本的独立复跑为准，同意 |
| N5（`finalize()` 按登记序无用例；x6 存活） | 非阻断；「无行为后果，仅违背 docstring 的表观顺序」；建议日后补一条 | **非阻断同意；「应否作为合入前补测条件」——我认为应当** | (1) 行序是 docstring 写明的调用方可观察契约；(2) `PlanRow` 不带 `row_id`，`finalize()[i]` 与 `rows()[i]` 的位置对应是下游追溯核行的唯一手段，反转它会断掉这条对应；(3) 实现说明 §6 争议 4 以「变异自查 20 个全部被杀」承担判别力，x6 存活说明这句话被高估；(4) 补测成本一条用例。codex Q5 第 5 项也是这样裁的。`a3a5934` 已闭合：x6 在新用例上 1 败 / 157 过（§八 b） |

### 3.3 实现者六条自报争议——对 Flash 裁定的同意／不同意

| # | 争议 | Flash 的裁定 | 我的裁定 | 对 Flash |
| --- | --- | --- | --- | --- |
| 1 | S3 手例的滑点、点差符号 | 非阻断，实现正确；建议签件加符号说明 | 同（读码见 N1）；勘误载体尚未落地 | 同意 |
| 2 | `register` 的时刻序核验超出签件与参考实现 | 非阻断，同意保留；同时刻放行合理 | 同。跨日探测的前提是事件时刻可信；决策早于信号根是物理上不可能的数据，放行会产出「不跨日但决策先于信号」的自相矛盾行。只给成交时核「信号根开盘 ≤ 成交」也有用例（y12 被杀）。codex Q5 第 3 项已裁保留 | 同意 |
| 3 | `counts()` 复刻核 `_aggregate` 的计数而不调核私有函数 | 非阻断，同意 | 同。核的 `_aggregate` 吃 `(PlanRow, Fraction)` 对且为不可查询格（`S2:A1`）没有公开路径；一致性有 P2 的三重对照（独立计数器、核 `cell`、核私有 `_aggregate`） | 同意。补充：`counts()` 比参考实现多一道格核验，成文未列、也无用例（y5） |
| 4 | 父红只有收集错误 | 非阻断；判别强度充分 | 「只能是收集错误」同意；「判别强度充分」不同意其强度——`dd29b67` 上另有 5 个我加的变异存活 | 部分不同意 |
| 5 | 动作层按日跨局面合并是核的现状，只钉不改 | 非阻断；请转 T236-d 注意 | 同（N2） | 同意 |
| 6 | `check_support` 每次调用重核支持契约 | 非阻断 | 同。不缓存即不持有可能被改动的引用（P7 的双向隔离同一动机）；每行一次三键核验是小常数 | 同意 |

### 3.4 机械读数复现

- **官方变异**：m1（两种放置：11 与 85）、m3（46）、m6（56）、m9（116）、m15（98）、m17（86）——六个全部复现，首败用例与通过数逐一相同。
- **Flash 自加变异 x1–x7**：七个全部复现（x1 86、x2 87、x3 122、x4 89、x5 按「只核子集」读法 76、x6 存活、x7 117）。
- **「私有名引用与包内既有写法一致」**：复算成立（§2.6）。
- **「与直调核在九个白名单查询格逐位相同」**：复算成立，且比 Flash 的比较更宽（每格 40 个叶字段全比；三种选中层；80／400／1500 日三册）。
- **「80 日混合册全字段对照」**：复算成立（我的 80 日册是另一颗种子、另一本册）。
- **与 Flash 实算不符的数字**：(1) m1「首败用例相同」不成立（N4）；(2) Flash 记录 §七「`test_t236_sparse.py` 应恰 45 例」「831 = 786（十文件）+ 45」不成立：实为 **44 例**，831 = **787 + 44**；它的「闭合」之所以数字对得上，是因为拿 `4624e95` 的 831 去对 `14f5fab` 的 866（差着 `1221c5a` 补的 1 例）；(3) D125「前十名命中…两个测试文件」对 `PlanRowRef` 不成立（两个测试文件都不按名引用它）。

### 3.5 哈希（口径 `git show <提交>:<路径>` 原始字节；独立复算）

| 路径 | 提交 | blob | 字节 | 原始字节 SHA-256 |
| --- | --- | --- | ---: | --- |
| `src/mt5quant/prob/plan_rows.py` | `14f5fab`（至 `a3a5934` 不变） | `2ae1bc58003ec123205d37ac6e3adc63b58ce07d` | 19,508 | `db97f4359cdbabc4d70fc86458db5a0475795533b485996c6bcc26827c621064` |
| `tests/test_prob_plan_rows.py` | `1221c5a`（= `dd29b67`） | `825c79b330c18abf055ea4d3ee793781a01b051e` | 32,117 | `362eb9f7e48387afb1c1a649a3b9fd2c6f660214cf146cc844106361a552d405` |
| `docs/reviews/probes/2026-12-03-d127-batch4-parent-red.txt` | `95b1e72` | `e7d85ddc240de149e1657bef3b270d5eb70c43b0` | 1,802 | `8775f5cc195a8d4213a93c44755297999f4d13d2f2d880a9a1a8e36839b9114a` |
| `src/mt5quant/prob/d61_v2a.py`（未改） | `1221c5a` | `aa58e328bc32f5086fcbdf328660e6517530d6b0` | 10,795 | `9ca551ca57ec8f764a10bf549d4b44b2dbc03c4dfc4d72425eae86fa6c3f70e9` |
| `src/mt5quant/prob/decision_v2.py`（未改） | `1221c5a` | `a352fe033ce1122e28940c51eca13770b3cd5a1d` | 41,135 | `91da496f70982b4eca7fd97e61bf9a44d42e9f3cbcb8bc640082781f8f3e3e9f` |
| `src/mt5quant/prob/model_v2.py`（未改，= 第三批顶） | `1221c5a` | `deb02e0de21fda02243e1ea54c1700a5ab022e73` | 106,874 | `9b81cc02c57a6ad20f8c3c2a88e205fcaf7cfb46725176eb98fe5176de80f5c1` |

实现说明 §8 的六项与 Flash §八 的六项：blob、字节数、SHA-256 **全部与我的复算相同**（六项在 `dd29b67` 与 `a3a5934` 上 blob 未变）。补记（成文未录）：

| 路径 | 提交 | blob | 字节 | 原始字节 SHA-256 |
| --- | --- | --- | ---: | --- |
| `tests/test_prob_plan_rows.py` | `a3a5934` | `47a329bbe8e9cd6156379349a099b180ef1bedf6` | 33,862 | `bdc4ad7abdeafcd9acf57059616e56e4212554550f5ce13a74caba1d4b97e68f` |
| `docs/research/d127-batch4-plan-rows-2026-12-03.md` | `a3a5934` | `3d5bda9599527da26dd979c2b298a374d6c14278` | 25,551 | `88efeda6cb545f6fbc3b450f3fcf8394a6d9e5de9a0af1176d5f35017794a7fd` |
| `docs/reviews/2026-12-03-d127-batch4-review.md`（Flash 记录） | `a3a5934` | `711c0dade037e9369b96abf27829a0e6630a0af8` | 41,879 | `a7fdd3c99b76cb9053ba79be4d9dae832214d71bb641083d0ba477284697c53a` |
| `tests/test_prob_plan_rows.py`（红测版） | `95b1e72` | `e4907fd1556d3d57525c9354f43f1d6b437e3f46` | 30,991 | `b8dc9f556a3b900c7a27bcc0c618f078719fa30c7b7d461226b460c10b714b2d` |
| `src/mt5quant/prob/model_v2.py`（跟进批顶） | `e0e92d2` | `0d2df5481210d6987be45fe072bac81363ab3590` | 107,391 | `408f806a92bf491fb001e975ba5ec7e56ed67ad089cc4845141d71905121dc07` |

## 四、前向兼容实验（只读；`dd29b67` 副本，用 `git show e0e92d2:src/mt5quant/prob/model_v2.py` 原始字节覆盖同一文件）

- **读数**：`tests/test_prob_plan_rows.py tests/test_prob_day_cost.py` → **325 passed in 2.45s**（157 + 168），**无红**（02:18:30–02:18:34Z）。跑的是 `dd29b67` 的两份测试文件（跟进批自己也扩了 `test_prob_day_cost.py`，那份不在本实验范围）。跟进批对 `model_v2.py` 的三处收紧（`_require_finite` 把 `OverflowError` 收为 `ModelSchemaError`；`_validate_cost`／`_validate_day_cost_entry` 拒 `-0.0`）与第四批的用例没有冲突。
- **`plan_rows._finite` 对 `OverflowError` 的包装**：
  - 在 `dd29b67` 的 `model_v2` 下它是**必需的**：删掉包装（y10）后 `test_gross_r_exact_rejects[10**400-100.0]` 首败（44 过后），`OverflowError` 外泄。
  - 在跟进批的 `model_v2` 下它是**死代码**：同一变异在 `fwd` 副本上 157 全过。跟进批的 `_require_finite` 自己把 `OverflowError` 收为 `ModelSchemaError`，消息文本与本模块包装的逐字相同（`{name} 的整数超出 binary64 范围（溢出），收到 {value!r}`），所以删去包装后异常类型与消息都不变。
  - **意见**：第四批先合入时包装必须保留。跟进批集成时建议在同一提交里删去 `_finite`（连同那段届时不再属实的 docstring「超出 binary64 范围的大整数在 `math.isfinite` 处抛 OverflowError，一并收为…」）、三处调用直接用 `_require_finite`；现有的 `10**400` 用例继续钉住受控异常类型，不另加用例。若跟进批集成时不想动本模块，保留也无害，只是留一段永不执行的 `except` 与一句过时的说明——两种做法都非阻断。

## 五、阻断／非阻断清单

**阻断：无。**

非阻断（不阻合入；R1–R3 建议合入前顺手补测，三条合计约二十行）：

- **R1（测试强度）**：`register` 的时刻序核验用 datetime 比较而不用规范串字典序——`_moment` 的 docstring 与 §4 都把它当设计要点，但已提交测试没有亚秒用例；把比较改成字符串序的变异（y4、y4b）在 `dd29b67` 与 `a3a5934` 上都存活。实现正确（P3）。建议各补一例：信号 `…T23:00:00Z` + 决策 `…T23:00:00.500Z` 放行；成交同理。
- **R2（测试强度）**：`counts()` 对未知格 fail-closed（参考实现返回全零计数），无用例钉住（y5 存活）。建议补一例参数化用例。
- **R3（测试强度）**：特征冲突被拒后特征表未被污染——裁决行要求「坏登记不留半行、不污染特征表」，已提交测试只核了行数不变；让被拒的登记改写特征表的变异（y6a）存活。实现正确（P4）。建议在冲突用例后补「原特征可再登记、冲突特征仍被拒」两句断言。
- **R4（文档，`a3a5934` 实现说明 §3 的 N4 段）**：「首败用例相同，差异来自 `-x` 首败即停的计数口径」不实。应改为：m1 按变异放置有两种读数——改 `day_ordinal()` 时 11 过后首败于 `test_day_ordinal_ruling_hand_example`，改 `register` 时 85 过后首败于 `test_register_returns_sequential_ids_and_rows_snapshot`；两个自报数字各自为真。codex Q5 要求的「附首败用例」同时补上。
- **R5（N1 闭合载体待落地）**：codex Q5 第 2 项批准的 T236-c 接口 §2.4 日期勘误尚未写入 `docs/research/t236-c-interfaces.md`（分支、main `596bd48`、跟进批三处 blob 相同，均无该文字）。§9 的「闭合」目前只是处置路径，不是已完成事实。
- **R6（辅助函数的除法上溢未受控）**：`gross_r_exact(1.0, 5e-324)` 与 `gross_r_from_engine_trade(…, initial_risk=5e-324)` 返回 `inf` 而不抛；`gross_r_exact(5e-324, 1e308)` 静默下溢为 `0.0`。书路径由 `check_support` 拦住（行不变），参考实现行为相同。§4「溢出」行只覆盖大整数与相加溢出。建议跟进批或 T236-g 接线前给两个商加 `math.isfinite` 守卫，或在文档写明范围。
- **R7（文档完整性）**：§4 差异表漏两处收紧——`counts()` 对格键做白名单核验（参考实现不核）、`check_support` 返回 binary64 值（参考实现返回 `None`）；§5 变异表编号跳过 m20（20 行里没有 m20）。
- **R8（错误消息措辞）**：只给成交且成交早于信号根时，消息把信号根开盘时刻称作「决策时刻」。
- **R9（既有宽松，非本批引入）**：`decision_v2._normalize_timepoint`（参考实现同）经 `datetime.fromisoformat` 接受基本格式 `20261201T230000Z`、空格分隔、无秒的写法，与「RFC 3339」的表述不完全一致；两端一致，记录备查。
- **R10（带符号零）**：`-0.0` 毛 R 被接受并带符号位存入；核输出对零的符号不变（P11）。跟进批对成本分子拒 `-0.0` 的取舍是否延伸到毛 R，由跟进批裁。
- **R11（哈希表）**：实现说明 §8 未录勘误提交自己的两个 blob（`47a329bb…`、`3d5bda95…`）；本记录 §3.5 已补。
- **R12（流程，已消解）**：复审期间工作树被主会话并发写入（见 §九），守卫三件第一次是在脏工作树上跑的，`a3a5934` 提交后在干净工作树上重跑，读数相同。
- **R13（合入次序）**：main 已推进到 `596bd48`（相对 `e203a95` 只有文档提交）；按 codex Q3 的次序，分支须并入最新 main 后在待合入的固定提交上过分支 CI，再由主会话合入并做集成回归与旧卡逐位回归（(f)）。

## 六、测试读数与用时

| # | 位置 | 命令对象 | 读数 | pytest 用时 | 等锁 | 时段（UTC） |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 工作树（当时含主会话未提交的两文件改动，内容即 `a3a5934`，见 §九） | 组 1：`test_prob_plan_rows.py` + `test_t236_sparse.py` | 202 passed（158 + 44） | 2.15s | 无 | 02:15:03–02:15:06 |
| 2 | 同上 | 组 2（七文件） | 563 passed | 26.21s | 无 | 02:15:15–02:15:43 |
| 3 | 同上（脏） | 组 3 守卫 `-rs` | 80 passed / 3 skipped | 36.94s | 无 | 02:15:50–02:16:29 |
| 4 | `dd29b67` 副本 | 组 1 | **201 passed**（157 + 44） | 2.03s | 无 | 02:17:53–02:17:56 |
| 5 | `52a4f99` 副本 + `95b1e72` 测试文件 | 父红 | **1 error**（收集，ImportError） | 1.13s | 无 | 02:18:22–02:18:25 |
| 6 | `dd29b67` 副本 + `e0e92d2` `model_v2.py` | 前向兼容：`test_prob_plan_rows.py` + `test_prob_day_cost.py` | **325 passed** | 2.45s | 无 | 02:18:30–02:18:34 |
| 7 | `dd29b67` 副本 | 变异基线 | 157 passed | 1.34s | 约 11s | 02:23:57–02:24:10 |
| 8 | `dd29b67` 副本 | 变异 29 次（§2.3）+ 2 次无效尝试 | 见 §2.3 | 每次 0.9–1.6s | m6 约 12s、y8 约 27s，其余 ≤ 3s | 02:24:10–02:34:26 |
| 9 | `a3a5934` 副本 | 变异基线 | **158 passed** | 1.52s | 约 21s | 02:32:06–02:32:29 |
| 10 | `a3a5934` 副本 | 变异 11 次（§2.4） | 见 §2.4 | 每次 1.1–1.6s | y2b 约 21s，其余 ≤ 3s | 02:32:29–02:34:00 |
| 11 | 工作树（`a3a5934`，干净） | 组 1 | **202 passed**（158 + 44） | 1.97s | 无 | 02:35:15–02:35:19 |
| 12 | 工作树（`a3a5934`） | 组 2 | **563 passed** | 25.32s | 无 | 02:35:19–02:35:46 |
| 13 | 工作树（`a3a5934`） | 组 3 守卫 `-rs` | **80 passed / 3 skipped**（3 跳均为 `test_t217_static_gate.py:97` 本机无 ruff） | 34.11s | 无 | 02:36:13–02:36:49 |
| 14 | `dd29b67` 副本 | 原任务书 D 组另两文件：`test_prob_label_end_of_data.py`、`test_prob_opportunity_id.py`（复审任务书 D 清单未列，为核对回归集计数而跑） | 67 passed | 1.02s | 约 16s | 02:37:17–02:37:34 |
| 15 | `a3a5934` 副本 | 只选新用例（`-k`）对 x6／y1／y2 各一次 | x6：**1 failed, 157 deselected**（首败断言是 `finalize()` 整序列等值——反转后首元素是最后登记的行）；y1：1 failed, 157 deselected（首败断言是 `rows()` 的计划日序）；y2：1 failed, 157 deselected（`finalize()` 整序列等值） | 1.14s／1.03s／1.03s | x6 那次**约 13.5 分钟**（04:15:46–04:29:19Z；工具因超过前台上限把它自动转后台续跑，未干预，自然完成）；其余两次无等待 | 04:15:46–04:29:24Z |
| 16 | 工作树（本记录暂存后） | 守卫三件（含入库卫生对本文件的扫描） | 读数不写入本文件（写入即改动被扫对象），在交接报告里给出 | — | — | — |

- 3 跳都是 ruff 缺席的既有跳过，CI 上会跑；F401／F821／F841 以 P12 的 AST 检查代跑，零发现。本文件在写入后按入库卫生的五条正则自查过一遍。
- 回归集计数（`dd29b67`）：十文件 787 = 157 + 563 + 67；加守卫 80 = 867 过 3 跳（`a3a5934` 上为 788 + 80 = 868 过 3 跳）。自报 866 过 3 跳取自 `14f5fab`（156 例），我没有在 `14f5fab` 上复跑；自报「237 过 3 跳（新文件 157 过）」= 157 + 80，自洽。Flash 的 831 = 787 + 44。
- 等锁：中断前 56 次调用总等锁约两分钟，单次最长约 27 秒，没有一次超时或被转后台。中断后第 15 行的三次：一次等锁约 13.5 分钟（在 30 分钟上限内）。全程没有结束任何进程。

## 七、执行过的命令与越界声明

- git（全只读，除本文件的新增与提交）：`rev-parse`、`status --porcelain`（多次）、`log`、`diff --name-only／--name-status／--stat`、`rev-parse <提交>:<路径>`（blob 比对）、`show <提交>:<路径>`（读文件、哈希）、`grep -l／-n -w -F`（D125、调用方、既有私有名写法）、`ls-tree`、`merge-base`、`cat-file -e`、`config --get`（只读查 autocrlf）、`archive <提交> | tar -x -C`（五次，目标都在 `%TEMP%` 下自建目录）。
- pytest：全部经 `<venv>` python + 互斥包装脚本前台运行，`-p no:cacheprovider`、`PYTHONDONTWRITEBYTECODE=1`，一次一份。中断前 56 次（测试组 12、父红 1、前向兼容 1、变异基线 2、变异 42、回归集补两文件 1），中断后 4 次（§六 第 15 行 3 次、第 16 行 1 次）。第 15 行的第一次因等锁超过工具前台上限被工具自动转后台续跑，未干预，自然完成。没有一次杀进程。
- 探针：P1–P12 共 13 个自写脚本，放 `%TEMP%` 自建 probes 目录，以 `python -I -B -X utf8 <脚本> <副本根>` 运行，不占互斥锁。探针自身的错（P1 的册子同格同日给了两个特征；P2 结局与区间不配；P3 成交早于决策、规范串期望写成 `.500Z` 而实际是 `.500000Z`；P4 两次；P11 比较时把路径标签一并比了；P12 把 `__future__` 与函数名当成未用导入／未定义名；P8 一行误写）都改正后重跑，被审代码零改动。
- 变异：只改副本内的 `plan_rows.py`（备份的原始字节 SHA-256 先核，再精确锚串替换，跑完还原并核 SHA-256）；`dd29b67` 副本 31 次（29 次有效 + 2 次无效尝试）、`a3a5934` 副本 12 次、`fwd` 副本 2 次，终态都是原始字节。
- 哈希：一律从 `git show <提交>:<路径>` 原始字节算。
- 唯一写入：本文件（`git add` 仅此文件；`git commit --only` 只提交此文件；不推送、不合并、不改 git 配置、不建新 worktree）。本记录提交后即删除 `%TEMP%` 下自建目录（交接报告里确认）。
- **越界声明：无。** 未读真实 tick、行情、锁箱、留出段、生产台账；未访问生产目录；未连终端；未 `import MetaTrader5`；未联网；未 `pip install`；未操作计划任务；未结束任何不是自己启动的进程（D124）；工作树除本文件外零写入；本记录不含本机绝对路径、账号、服务器名、主机名。
## 八、`a3a5934` 增量独签

**(a) 新用例 `test_finalize_keeps_registration_order_with_distinguishable_rows` 能否区分登记序。** 五行的内容互不相同（计划日 4/1/4/2/1、两个局面、三种特征、win／loss／缺失／time 四种结算都有），登记序既不是按日序也不是按格序。判别性的断言是：三条 `rows()` 序列断言（计划日序、格序、结算三元组序）钉住 `rows()` 的登记序；`finalize()` 对登记序的整序列等值断言钉住核行序；`finalized != finalized[::-1]` 与 `finalized != sorted(...)` 两条不是判别断言，而是夹具的非空校验（保证前一条等值断言对「反转」与「排序」两种变异有牙）。变异证据：x6、y2、y2b（仅按日稳定排序）、y2c（左旋一位）、y2d（按局面／动作／特征排序）五个行序变异的首败都是这条用例（各 1 败 / 140 过）。只选这一条用例单独跑（157 deselected）：x6 与 y2 落在 `finalize()` 整序列等值断言上，y1（`rows()` 反转）落在 `rows()` 计划日序断言上——这条用例单独就足以杀掉这三种行序变异。

**(b) x6 在 `a3a5934` 的 pristine 副本上被该用例杀。** `git archive a3a5934` 副本，施加 `for e in reversed(self._entries)`，跑 158 例：**1 failed, 140 passed**，首败即新用例。与主会话自报一致。

**(c) §9 勘误对 codex Q5 与 Flash N1–N5 的转述（对照裁决原文 `ee79673`）。**

| §9 行 | 对照 | 裁定 |
| --- | --- | --- |
| N1（S3 手例符号） | 对 Q5 第 2 项的转述逐句属实（带符号的算术校验向量；按引擎口径还原；两个手例都保留） | 转述准确；但「闭合」的载体——接口 §2.4 的日期勘误——**尚未写入**（§五 R5） |
| N2（动作层按日跨局面合并） | 对 Q5 第 4 项的转述属实（共用日权重；10 行／5 计划日／5 可见日；d 明列、e 区分；`C_all` 对原查询格判覆盖）；漏末句「若改变聚合单位，按 K16 另立版本送裁」 | 准确，漏一句无关紧要的保留条款 |
| N3（`check_support` 全量核验） | 属实；§4 新增行已补 | 准确 |
| N4（两处读数） | §9 行指向 §3 的分列段。§3 段写「首败用例相同，差异来自 `-x` 首败即停的计数口径」，并说原始输出未存档、无法核实 | **不实**（§五 R4）：两种放置的首败用例不同（见 N4）；Q5 要求「附首败用例」，§3 两个用例名都没有给 |
| N5（`finalize()` 登记序） | 属实；§5 末的补测说明（五行可区分、同时断言 `rows()` 与 `finalize()`、与反转序及排序序不等、变异体 1 败 / 157 过）与代码和我的复跑一致 | 准确 |
| 争议 2（`register` 时刻序） | 对 Q5 第 3 项的转述属实；漏末句「可选时刻继续可缺，登记资格只取当时可知的触发事实」 | 准确 |
| S1（机会 ID 变体收紧，不属本批） | 对 Q5 第 1 项的转述属实 | 准确 |

另核：模型留痕段写「实现与本文——主会话（GLM-5.4、思考等级 max）」是主会话的自我声明，与 codex Q2「主会话亲写的生产端单列其实际 GLM-5.4／max」一致，我无法独立核验用量记录；对 Flash 记录「GLM-5.3-Flash／max、不作合入依据」的表述与 Q3 一致。提交表新增行与读数表新增行（158 过；1 败 / 157 过）属实。§8 哈希表未录 `a3a5934` 自己的两个 blob（本记录 §3.5 补记）。

**(d) §4 新增行对参考实现的描述。** 属实。`sparse.py` 的 `check_support`（L493–509）：结局词表核验 → `_require_finite(gross_r)` → 所查结局缺键时 `ValueError`（「支持契约缺结局」）→ 只取所查结局的两个端点做 `_require_finite` → 闭区间核验；其它结局的键与端点都不核。P10 的四例（缺其它结局、多结局、其它结局倒序、其它结局相等）参考实现都放行、本模块都拒。

## 九、中断与工作树并发写入（如实记录）

- **中断**：评审在 02:44:28Z 中断，原因是编码套餐 5 小时用量上限（错误 1308，主会话告知约 02:44Z 触发、03:07:07Z 重置）。当时已完成：依据阅读、基线核对、哈希六项、全部测试组与父红／前向兼容读数、`dd29b67` 上 29 个与 `a3a5934` 上 11 个及 `fwd` 上 1 个变异、探针 P1；正在调试图的计数探针（P2）与时刻边界探针（P3）——两者当时的失败都是我自己探针的错（P2 给结局配了支持区间外的值；P3 让成交早于决策），不是被审代码的问题。没有部分提交。04:05:54Z 恢复：工作树顶仍是 `a3a5934`、干净；自建临时目录完好（五个副本、56 份日志、探针脚本俱在，关键文件的 SHA-256 与中断前相同）；没有丢失任何读数，已完成的部分未重做。恢复后的工作：改正并跑完 P2–P12、D125、入库卫生扫描、`a3a5934` 哈希补记、§八 的核对，以及 §六 第 15–16 行的补跑。
- **工作树并发写入**：02:00:36Z 开始时 `git status --porcelain` 为空。02:16:45Z 复核时发现两个文件被改为未提交状态——`tests/test_prob_plan_rows.py`（mtime 02:12:19Z）与实现说明（mtime 02:16:30Z）——不是我写的，我也没有动它们。处置：评审对象继续绑定提交对象（副本都是从提交导出的，不受工作树影响）；02:17Z 把情况报给主会话；02:19:04Z 核得主会话已把它们提交为 `a3a5934`，工作树重新干净。受影响的读数只有 §六 第 1–3 行（跑的是内容等于 `a3a5934` 的测试文件与脏工作树），已在干净的 `a3a5934` 工作树上重跑（第 11–13 行），读数相同；`dd29b67` 的读数取自 pristine 副本（第 4 行）。此后在工作树多次复核 porcelain 均为空（02:36:49Z、04:05:54Z、04:27:37Z）。

