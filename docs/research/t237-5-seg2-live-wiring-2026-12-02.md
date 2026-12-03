# T237-5 第二段：schema v2 装载分支与 v2 运行记录哈希——实现说明（2026-12-02）

- **性质**：D118 路径实现（主会话按 D64 写 `scripts/live_runner.py` 与 `src/mt5live/runner.py`）。只写本段实际改动；全部输入为合成 bars、手写冻结模型与合成卡，不连终端、不 `import MetaTrader5`、不读真实行情、锁箱或生产台账。
- **依据**：codex 2026-12-02 裁决 D127 `docs/reviews/2026-12-02-t236c-sign-codex-ruling.md` 第四节 (d)「开工与签收」——第一批以审过的提交合入并纳入 T237-5 基线后开工；每个触及实盘路径的提交另交其直接父版的行为红测、本版绿测和绑定该提交的独审；最终按 D126 三项签收，只签离线装载。T237-5 第一段实现说明 §7 交接清单第 1–6 条。
- **分支与提交链**：`t237-5-seg2`。`e03ba16` 红测（第一段以 `xfail(strict=True)` 钉住的十条第二段用例去 xfail；夹具 `v2_experiment_sha` 由 v1 六维算法占位值改为 v2 指纹 `experiment_fingerprint_v2`；父红档 `docs/reviews/probes/2026-12-02-t237-5-seg2-parent-red.txt`：main `c3afab3` 上 10 failed / 181 passed，十条都红在「仅支持 LevelDecisionV1 策略族」）→ `9452521` 夹具修正（V2 合成卡 `version = 2`、`parent = "P978-v1"`）→ `7cbca83` 并入 main（含 D127 第一批）→ **`0886610` 实现**（直接父版 `7cbca83` 上的行为红测：10 failed / 181 passed，十条都红在「仅支持 LevelDecisionV1 策略族」，红档 `docs/reviews/probes/2026-12-02-t237-5-seg2-direct-parent-red.txt` 随实现提交入库）→ 本说明。

## 1. 装载分支：`load_live_strategy` → `_load_live_strategy_v2`

`load_live_strategy` 在「fittable 策略必须显式配置模型」之后加一处分流：`isinstance(strategy, LevelDecisionV2)` 即走 `_load_live_strategy_v2`；其后的 v1 原路径逐字节未动，`main` 未改（fittable 在线拒绝是策略族无关的前置，在读卡、读模型之前返回 2）。v2 分支的顺序，任一步失败即拒、不进下一步：

| 步 | 规则 | 拒绝消息标记 |
| --- | --- | --- |
| 1 | 模型字节哈希 = `model_sha256`，JSON 可解析（`artifact.load_model`） | `哈希` |
| 2 | `schema_version` 恰为整数 2（bool、浮点、字符串、1 均拒；v1 工件装到 V2 策略不回退） | `schema` |
| 3 | `estimator.name == "wald-v1"`（v2a 尚无决策入口，12-01 裁决第 3 项） | `v2a` |
| 4 | `validate_model_v2` 全量校验（即 `load_model_v2` 的校验步；与第 1 步拆开，是为了让第 2、3 步的拒绝指位） | 各字段名 |
| 5 | `validate_params`、`lookback_bars ≥ required_data.lookback_bars`、策略与模型的 SYMBOLS／TIMEFRAME 对配置 | 同 v1 |
| 6 | 卡字节只读一次：`validate_card`（文件名主干 = id；版本后缀与 `version` 对上；`version ≥ 2` 须给 `parent`）；卡↔配置↔模型交叉核对（strategy、symbols、timeframe、evaluation_mode、segment、`model.card`）；params 对卡参数网格；`[prob]` 十项对策略常量（bracket、situations、features、level_grid、approach、breakout_atr、retest_window_bars、prior_strength、min_cell、lb_z）；hypotheses 对策略获准集合 | `card` |
| 7 | `verify_strategy_sha_v2`：闭包入口项 = 策略类定义模块的 v2 文本哈希、`model.strategy_sha` 等于入口项、`model.strategy_ref` 等于装载策略；闭包为空或缺入口拒 | `闭包` |
| 8 | `experiment_fingerprint_v2`（code：v2 文本哈希闭包 + 仓库相对 POSIX 键 + 入口键 + 推导版本标记；data：`experiment.bars_meta`；params：运行参数 + 卡字节 SHA-256 + 冻结模型；features；cost：`cost_version` + `sessions_sha`；evaluator：可选 `evaluator_sha`）与 `experiment_sha256` 比对 | `experiment_sha256` |
| 9 | `with_model_v2` 返回同类型新实例（`validate_model_v2` + 类身份交叉核对 + 预热 `warmup_bars == FEATURE_WARMUP_BARS` 在其中） | `预热` |
| 10 | `validate_live_strategy`（实盘未实现的出场规则拒）→ `_check_exit_rules_consistency` | 同 v1 |

拒绝一律 `print("模型策略预检失败：…")` + 返回 2，不取锁、不写心跳、意图或 paper 状态（`assert_rejected_without_effects` 把 `guarded_main`、`MagicInstanceLock`、`HeartbeatWriter`、`PaperBroker`、`load_bars` 都换成必失败桩，并比对配置目录快照前后不变）。

## 2. 运行记录哈希：`SignalRunner`

- `Decision` 新增 `v2_run_sha256: str | None = None`（带缺省，既有位置参数构造不受影响）；`to_dict()` 只在它非 `None` 时带出——v1 策略的心跳字节不变。
- `SignalRunner._generate`：策略有可调用的 `generate_signals_v2` 时经它取**同一次**决策运行（信号序列与运行记录出自同一次计算，不另跑一遍），`v2_run_sha256 = SHA-256(json.dumps(run_to_jsonable(run), sort_keys=True, ensure_ascii=False, separators=(",", ":")))`，随 `Decision` 进心跳 `last_decision`；否则走原 `generate_signals`，哈希为 `None`。
- `run_to_jsonable(run)` 含信号序列、计数、逐时点表与机会记录（机会 ID 在内）——所以该哈希绑定的是「含机会 ID 的决策记录」。

## 3. 用例与读数

| 文件 | 例数 | 说明 |
| --- | ---: | --- |
| `tests/test_t78_model_loading.py` | 191 | 十条第二段用例：paper 离线端到端（rc 0、信号 −1、落纸面空单 0.01、`last_error` null）；`with_model_v2` 新实例且装载期禁 fit（`SignalRunner` 消费的是新实例）；paper 记录与研究重放逐字节一致（`last_decision.signal == run.signals.iloc[2113]`、`v2_run_sha256` 相同）；错卡／错模型字节／错装配指纹／闭包缺失／交叉 schema／预热不符／未支持的 v2a 七条拒载且无副作用。第一段的 181 条不变 |

| 运行 | 位置 | 读数 |
| --- | --- | --- |
| 父红 | main `c3afab3` + 红测 `e03ba16`（实现未改） | 10 failed / 181 passed，都红在「仅支持 LevelDecisionV1 策略族」 |
| 夹具修正后的首两轮绿测 | 实现补丁 + 夹具 version=2（未带 parent） | 第一轮 6 failed / 278 passed（十条里过了四条拒载）；红因统一是卡解析——`validate_card` 的谱系规则先后拒「版本后缀与 version 不符」「version ≥ 2 缺 parent」；补 parent 后直接探针：端到端 rc 0、哈希逐字节相同 |
| 夹具修正后绿测 | 实现补丁 + `9452521` | `test_t78_model_loading.py` + `test_t78_joint_paper.py` + `test_t237_4_acceptance.py` + `test_mt5live_runner.py`：284 passed |
| 直接父版红 | `7cbca83`（并入 main 9a8493f 后、实现未提交） | 10 failed / 181 passed，十条都红在「仅支持 LevelDecisionV1 策略族」 |
| 实现绿 | `0886610` | `test_t78_model_loading.py`、`test_t78_joint_paper.py`、`test_t237_4_acceptance.py`、`test_mt5live_runner.py`、`test_mt5live_integration.py`、`test_mt5live_executor.py`、`test_costs_audit.py`、`test_t78_line_caps.py`：534 passed；`test_t110_health.py`、`test_t140_rejection.py`、`test_t220_gap_skip.py`、`test_t222_startup_readiness.py`、`test_demo_check.py`、`test_mt5live_monitor.py`、`test_mt5live_riskproc.py`、`test_t141_disconnect.py`、`test_t142_loop_grading.py`、`test_t184_account_window.py`、`test_live_ack_execution.py`：352 passed；守卫与卫生 `test_t209_terminal_guard.py`、`test_t217_static_gate.py`、`test_repo_hygiene.py`：80 passed / 3 skipped |

夹具修正只动合成卡的两个字段，断言未改：第一段写夹具时这十条用例是 xfail，卡从未被真正的装载端解析过。

**D125 清单**（`rg -l -F -- '<名称>' tests/`，逐个核过）：`SignalRunner` → `test_mt5live_integration.py`、`test_mt5live_runner.py`、`test_t110_health.py`、`test_t209_terminal_guard.py`、`test_t220_gap_skip.py`、`test_t222_startup_readiness.py`、`test_t78_joint_paper.py`、`test_t78_model_loading.py`；`Decision(` → `fakes_live.py`（测试替身）、`test_costs_audit.py`、`test_mt5live_executor.py`；`load_live_strategy` → `test_t237_4_acceptance.py`、`test_t78_model_loading.py`；`v2_run_sha256` → 仅 `test_t78_model_loading.py`；`last_decision` → `test_demo_check.py`、`test_mt5live_executor.py`、`test_mt5live_integration.py`、`test_mt5live_runner.py`、`test_t140_rejection.py`、`test_t222_startup_readiness.py`、`test_t237_4_acceptance.py`、`test_t78_joint_paper.py`、`test_t78_model_loading.py`；`write_heartbeat` → `test_mt5live_integration.py`、`test_mt5live_monitor.py`、`test_mt5live_riskproc.py`、`test_mt5live_runner.py`、`test_t110_health.py`、`test_t141_disconnect.py`、`test_t142_loop_grading.py`、`test_t184_account_window.py`、`test_t220_gap_skip.py`、`test_t78_joint_paper.py`、`test_t78_line_caps.py`；`HeartbeatWriter` → `test_mt5live_runner.py`、`test_t209_terminal_guard.py`、`test_t220_gap_skip.py`、`test_t222_startup_readiness.py`、`test_t78_joint_paper.py`、`test_t78_model_loading.py`；`mt5live.runner` → `fakes_live.py`、`test_live_ack_execution.py`、`test_mt5live_integration.py`、`test_mt5live_runner.py`、`test_t220_gap_skip.py`、`test_t222_startup_readiness.py`、`test_t78_model_loading.py`；`_load_live_strategy_v2`、`_v2_run_sha256` → 无命中（新名字）。以上测试文件（`fakes_live.py` 是替身模块，随引用它的测试一起跑到）全部在上表的绿测里。`SignalRunner` 的签名未变（只多一个实例属性），`Decision` 多一个带缺省的关键字字段，既有 15 个位置参数的构造不受影响。

**闭包**：第一段基线上 V2 策略的闭包是 31 个文件（`prob` 8、`strategies` 13、`costs` 8、`backtest` 1、`sizing` 1）；并入 D127 第一批后是 32 个（`prob` 9——第一批新增的 `opportunity_id.py` 被策略模块 import）。装载端的 `verify_strategy_sha_v2` 与测试夹具的 `experiment_fingerprint_v2` 都在运行时活算闭包，所以不需要重生成任何冻结夹具；入口模块 `level_decision_v2.py` 在第一批里改过，其 v2 文本哈希随之变化，同样由夹具活算。

## 4. 第一段说明的笔误

`docs/research/t237-5-seg1-fingerprint-2026-12-02.md` §1「当前检出的实据」的闭包子分布小计（`prob` 7 个、`strategies` 12 个，合计 29）改为第一段独审实算的 `prob` 8 个、`strategies` 13 个（合计 31 不变）——第一段独审的非阻断项，随本段修正。并入第一批后的 32 个见 §3 末。

## 5. 未做与争议

**未做**：在线装载（只签离线）；v2a 估计器的决策入口；机会 ID 之外的四层记录落盘形态（本段只落运行记录哈希）；D127 第三、四批；T237-6 的产品提供者。

**实现者自报的争议**（请评审逐条裁）：

1. **读模型拆成 `load_model` + `validate_model_v2` 两步**，没有直接调 `load_model_v2`——为了让 `schema_version` 与 `estimator.name` 两条拒绝在通用校验之前指位；语义与 `load_model_v2` 相同（同一次读字节、同一个哈希核对、同一个校验函数）。
2. **装载路径不核显式 `__fit__.strategy_sha`**：D126 第 2 项写「核策略定义模块、模型 `strategy_sha` 及显式 `__fit__.strategy_sha`」。schema v2 模型文件不携带 `__fit__`（它是 fit 的入参），装载端只能核前两处；`verify_strategy_sha_v2` 的第三处只在传入 `fit_params` 时生效，本段不传。若要求装载端核第三处，须先规定 `__fit__` 的落盘位置。
3. **以鸭子类型识别 v2 策略**（`getattr(strategy, "generate_signals_v2", None)` 可调用即走 v2 路径），没有在 `mt5live.runner` 里 `isinstance(…, LevelDecisionV2)`——避免实盘运行模块顶层依赖研究库；V2 子类若覆写 `generate_signals` 而不覆写 `generate_signals_v2`，运行器会绕过覆写（现无此类子类）。
4. **`v2_run_sha256` 只在非 `None` 时进 `to_dict()`**——v1 心跳字节不变；代价是心跳 `last_decision` 的键集随策略族而异。
5. **夹具修正**（卡 `version = 2` + `parent`）是测试夹具改动而非断言改动，单独成提交。

## 6. 哈希表（`git show 0886610:<路径>` 原始字节）

| 路径 | blob | 字节 | 原始字节 SHA-256 |
| --- | --- | ---: | --- |
| `scripts/live_runner.py` | `c699ffac…3a4467` | 75,079 | `caeb4df0f641c7c5ff9e884025dca88b9a7a7393c314c4beeb302fbf6060a95c` |
| `src/mt5live/runner.py` | `7782aba7…2114ea` | 44,807 | `35f8322f532ed18befc2c9c0be4c63636a620dce0b69f584d5b36d774ca3b48c` |
| `tests/test_t78_model_loading.py` | `4283613e…ce66f2` | 61,228 | `52b44a54e3721444f98d25a38d798b00f6e1f527c1475e1e27c6f32da82bcd2c` |
| `docs/reviews/probes/2026-12-02-t237-5-seg2-direct-parent-red.txt` | `1d01ba1e…a7df80` | 10,618 | `a7c56e1ff27ecef9838df5d12df657f508030fef09e5afc7b46e3a815f8201ec` |

直接父版 `7cbca83` 上的两个实盘文件（供对照）：`scripts/live_runner.py` blob `14b6ad2a…10b3ab`、68,610 B、SHA-256 `16705780f70f731991159735d5b6bd48eb9114bff3e16efdfc0be22660078f69`；`src/mt5live/runner.py` blob `e764a013…cd49bf`、43,155 B、SHA-256 `674d51fdf41419646d6fa73c96d6c8854fad8f69e7c848ce3275f510e281dbc2`。
