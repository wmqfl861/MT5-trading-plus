# T237 P2 离线工程规格：用合成数据贯通"信号时可见信息 → 各动作概率 → 净 EV 下界 → 选择或 A0 → 冻结模型 → T78 离线装载"（2026-12-01）

> **v2，按 12-01 第四、五份裁决修订**：第四份裁决第三部分（T237 八项裁定）与第五份裁决第三部分"八处必须钉住的点"已逐条写进对应条款（①–⑧ 的落点在各节标明）；首版验收改为"分别签 T78 的 **v1 真入口**和 v2 的**研究侧重放**"；文末 §10 给 v2 修订记录，§11–§12 给 T237-1、T237-2 的实现任务书草案。

- **性质**：纸面工程规格，**只做离线工程、只用合成数据**。只读代码和文档；没有读任何行情，没有运行估计器、策略、装载器或测试（只按任务说明在最后跑一次两个文档测试）。本稿不授予真实数据读取、P1/P2 主张或解封 T92 的许可；不改 `src/`、`config/`、主蓝图、P 线蓝图和 STATUS。
- **依据**：第三份裁决 `docs/reviews/2026-12-01-pline-round3-codex-ruling.md` 第一部分任务表的 T237 行（"用合成数据贯通……验收至少包含概率变化导致策略选择变化、同向别名、反向冲突、待入场和弃权；复用现有概率表、模型工件和 T78 装载能力，v2 增量单独审。先交可重放的合成样例。真实 T237 仍须 P1 通过、D61 产品资格通过、合格独立验证段及该轮 A1"）与第二部分"决策表、模板和参照"表（决策时点表与 `trade_key`、概率和下界、P2 参照与多动作数、A0 验收）；**第四份裁决第三部分**（`docs/reviews/2026-12-01-pline-round4-codex-ruling.md`，T237 的八项裁定与"九项用例保留、三处断言要改"）；**第五份裁决第三部分**（`docs/reviews/2026-12-01-pline-round5-codex-ruling.md`，批准开工与"八处必须钉住的点"及"给评审者"四条重点）——两份裁决的条款编号 ①–⑧ 在本稿对应节标明；设计 v2 `docs/research/pline-restart-designs-v2-2026-12-01.md` §3（时点表的 schema 与三条规则）、§4（模板冻结表）；**设计 v3** `docs/research/pline-restart-designs-v3-2026-12-01.md`（v2 修订时已在库；`trade_key` 完整规则见其 §3.2，时点表列见其 §3.1，三个数见其 §5——本稿 v1 写作时"设计 v3 尚不存在"的说法已过时，按裁决⑧勘误）；P 线蓝图 §2.2–§2.5、§3.3、D40–D44、附录 A/B；T236-a 方案 `docs/research/d61-v2-t236a-plan-2026-12-01.md`；T78 装载评审 `docs/reviews/2026-11-05-t78-model-loading-review.md` 与说明 `docs/ops/t78-model-loading-2026-11-05.md`；T121 离线入口 `docs/research/t121-offline-entry-2026-11-03.md`（合成输入与身份的做法）；主蓝图 D118、铁律 15／21／22。
- **代码（只读）**：`src/mt5quant/prob/{tables,artifact,decision,labels,p1,counting,d61_v2a}.py`、`src/mt5quant/strategies/library/prob/{actions,features,level_decision,situations}.py`、`scripts/live_runner.py`、`src/mt5live/config.py`、`src/mt5quant/validation/walkforward.py`、`src/mt5quant/backtest/engine_a.py`（`Trade` 字段）；B2 的合成研究库 `src/mt5quant/research/iterate/synthetic.py` **只在 `b2-iteration` 分支**，本稿只用 `git show` 读了它的接口与文件头。
- **标注**：**【规则】** 裁决、蓝图或决策里有原文；**【记录】** 已有审核记录里的陈述；**【读码结论】** 来自阅读代码，未运行；**【纸面算术】** 标准库复算；**【提案】** 本稿建议、替 codex 做的协议级取舍，要 codex 定并附理由；**【待核实】** 需要他人核实。本稿没有【已验证】项。

## 0. 结论先行

1. **范围**：只做离线工程，用合成数据把六段链路接通并验收；**第一交付物是一个可重放的合成样例**（固定种子、固定输入、固定输出）。真实历史、P1 的任何主张、解封 T92 都不在本规格内。【规则】
2. **复用**【读码结论】：概率表 `ProbTable`、模型工件 `save_model`／`load_model`（规范化 JSON 哈希、原子写、fail-closed）、标签器 `label_triggers`、局面与动作库 v1（S1–S3／A1–A4）、特征 v1、`LevelDecisionV1` 的 fit／with_model／decision_start 骨架、T78 装载链 `load_live_strategy → with_model → SignalRunner → PaperBroker`（离线 paper 正路径 `--paper --dry-run --offline`）、walk-forward 骨架 `run_g3_fittable`、T78 测试的手写合成行情夹具。
3. **新建**【读码结论 + 提案】：`trade_key` 与决策适配器（`prob/decision_v2.py`，新模块，不改 `choose` 的旧结果）、模型 schema v2 的构造与校验（`prob/model_v2.py`）、策略类 `LevelDecisionV2`（新模块，不改 V1）、研究侧合成样例生成器与夹具、`load_live_strategy` 的 v2 分支（**实盘代码路径，D118**）、计划日行生产者与毛 r 生产者（T236-c／g 的交付物，本规格只定接口）、待入场动作的下界提供者（v2 增量，单独审）。
4. **v2 增量单独审**：动作目录 v2（十二个模板尚未冻结、v2 编号暂缓发放）、决策适配器、条件入场的未成交质量——三样各有独立的规格审与代码审，不与"接通现有链路"混在一次审核里。【规则 + 提案】
5. **与 T236 的接口**：模型文件逐格标明估计器版本、日数、回退层、成本（§5）；T236-a 的效用结论决定本规格产品准入条件怎么写——若 U3 在产品的目标格日数下纸面判退或实测 NO_GO，P2 卡只能按"该日数下几乎不开门"来登记预期，并把 A0 占比与多动作时点数并列报告（§5.2）。【规则 + 提案】

## 1. 范围

### 1.1 做什么

用**合成** H1 行情与**手写的冻结模型**（不经真实拟合），把下面六段接成一条可测试的离线链，每段有输入、输出、所在文件与验收：

```
信号时可见信息 → 各动作概率 → 净 EV 下界 → 选择或 A0 → 冻结模型 → T78 离线装载
```

- 每个决策时点产出一张**时点表**：全部适用候选各一行、一项最终决定、一个原因码（§3.1）。
- 决策规则是 D41 的原样：净 EV 下界 ≥ 2 倍来回成本才有资格；同向取优；反向同时过门取 A0；都不满足取 A0；不抽签。
- 冻结模型按附录 B 的格式加 v2 扩展（§2.3），哈希与原子写复用现有 `artifact`。
- T78 离线装载走现有正路径（`--paper --dry-run --offline`），验证成功与失败两条路径。
- **首版用 v1 动作目录**（A1–A4）接通链路；v2 目录、别名与待入场用**抽象标签的占位目录**测适配器（§3.2–§3.5），真目录等 T231 冻结后另审。

### 1.2 明确不做【规则】

- **不读真实历史**：已暴露历史可以服务工程诊断，但"已暴露"本身不授予读取、打标签或拟合权限（裁决第一部分）；本规格只用合成数据。若日后确需真实历史查时钟、装载或决策行为，另签固定版本、物理区间、字段、输出和用途，标 `observed_in_sample`，只回答工程问题。
- **不做 P1 的任何主张**：合成样例里的局面、触发、概率都是构造的，不构成任何局面有效性的证据；P1 假设登记不在本规格内。
- **不解封 T92**：真实 T237 仍须 P1 通过、D61 产品资格通过（T236 的 a–e、g 全部 PASS，含 U3）、合格独立验证段及该轮 A1。本规格的工程 PASS 不改变 T92 阻断、旧 P2-10 RED 或 D61 状态。
- **不改旧路径的结果**：`LevelDecisionV1`、`choose`、旧卡的信号逐位不变（§4 用例 9）。
- **不进实盘、不连终端、不做计划任务**：T78 的离线 paper 路径不触网关。

## 2. 数据流与模块

### 2.1 端到端数据流

```
[1] 合成行情（种子 → H1 bars，带合成标记）
      │
[2] 信号时可见信息：局面事件 → 动作触发 → 特征 → trade_key
      │   （只用决策时点之前已收盘的根；铁律 3）
[3] 各动作概率：标签 → ProbTable（v1 路径）或 V2-A 核（v2 路径，T236 之后）→ 每候选一张 ActionQuote
      │
[4] 净 EV 下界：ev_lower（Wald，v1）或 lower − c_j（V2-A，v2）
      │
[5] 选择或 A0：decide_timepoint → 时点表（全部候选行 + 一行最终决定 + 原因码）
      │
[6] 冻结模型：model dict（schema v2）→ artifact.save_model → <sha256>.json
      │
[7] T78 离线装载：LiveConfig(model_path, model_sha256, card_path, experiment_sha256, experiment)
      → load_live_strategy → with_model → SignalRunner → PaperBroker（--paper --dry-run --offline）
```

### 2.2 逐环节：输入、输出、所在文件

| # | 环节 | 输入 | 输出 | 现有（复用） | 新增 | 标注 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 合成行情 | 种子、交易日历、生成规则（漂移／波动／簇） | H1 bars（`time/open/high/low/close`，UTC、唯一、有序）；合成标记文件 | 风格参照 `b2-iteration:src/mt5quant/research/iterate/synthetic.py`（种子常量、`synth_*` 纯函数、`synthetic.json` 标记、留出段 NaN 哨兵）；T121 的合成输入身份做法（`kind=synthetic`、`purpose`、`payload_sha256`） | 研究侧生成器 + 固定夹具（§4 用例 7） | 读码结论 + 提案 |
| 2 | 可见信息 | bars、策略类常量（局面、括号、网格、接近参数、动作参数、特征） | 触发表：`situation, action, side, level, kind, anchor, bar, time, ny_hour` + 特征列 + `trade_key` | `situations.py`（`find_level_events`、价位行）、`actions.py`（`action_triggers`）、`features.py`（`trend_sma200`、`atr_pct_2000`，窗口未满返回 `None`）、`counting.level_rows_for_situation`（只构造价位，不读结局） | `trade_key` 构造函数（§3.2） | 读码结论 |
| 3 | 各动作概率 | 触发表、bars、成本、bracket → 标签 → 表 | 每候选一张 `ActionQuote`（§3.1）；拟合期的概率表 | `labels.label_triggers`（引擎同口径、按 bar 下标 purge、`skipped` 行带原因）、`tables.ProbTable.fit/lookup`、`d61_v2a.estimate_v2a`（核，一次一格） | **计划日行生产者**（已计划 + 缺失标记）、**毛 r 生产者**（T236-c 规格、T236-g 实现；本规格只定接口，首版用 v1 路径）；`ActionQuote` 数据类 | 规则（裁决第 6 项）+ 提案 |
| 4 | 净 EV 下界 | `CellEstimate` + z（v1）；V2-A `lower` + `c_j`（v2） | `lower_net`（R） | `decision.ev_lower`（Wald 一倍标准误、含成本净 r） | 下界提供者接口（v1／v2 同一签名） | 读码结论 |
| 5 | 选择或 A0 | `ActionQuote` 列表 + 策略常量（白名单、平手序、门倍数、持仓状态） | 时点表：候选行 + 最终决定行 + 原因码 + 三个计数（§3.6） | D41 规则本身；`level_decision.generate_signals` 的状态机（持仓 K 根、`forced_zero`、`decision_start`）可照搬 | **决策适配器** `prob/decision_v2.py::decide_timepoint`（D45：`prob/` 研究角色只读，改动归主会话）；`strategies/library/prob/level_decision_v2.py::LevelDecisionV2` | 规则 + 读码结论 |
| 6 | 冻结模型 | model dict（schema v2，§2.3） | `<sha256>.json`；manifest（`created_utc`、代码哈希） | `artifact.save_model/load_model`（规范化 JSON：键排序、UTF-8、无多余空白、`allow_nan=False`；原始字节 SHA-256 不符即 `ModelIntegrityError`；原子写） | `prob/model_v2.py`（构造、校验、与 v1 的互斥判定） | 读码结论 + 提案 |
| 7 | T78 离线装载 | `LiveConfig` 的模型组（`model_path/model_sha256/card_path/experiment_sha256/experiment`）、合成 bars、`--paper --dry-run --offline` | 装配后的策略实例 → 信号 → paper 成交或空仓；失败时返回 2 且无状态副作用 | `scripts/live_runner.py::load_live_strategy`（字节哈希校验 → 卡解析 → 装配指纹 → `with_model` 新实例）、`_validate_live_probability_table`（R1 修复的语义校验）、`mt5live/config.py` 的模型字段、`research.gate.experiment_fingerprint` | `load_live_strategy` 的 **v2 分支**（schema 2、无 `na` 格、估计器块）；`tests/test_t78_model_loading.py` 的 v2 用例 | 读码结论；**实盘代码路径（D118）** |

### 2.3 模型文件格式与哈希（附录 B 及扩展提案）

**附录 B 现有格式**【记录】：`schema_version = 1`、`prob_version`、`card`、`strategy_ref`、`strategy_sha`、`symbols`、`timeframe`、`fit_window`、`purge_bars`、`data_sha256`、`cost_model_version`、`bracket`、`tables`、`base_rates`、`created_utc`；哈希按规范化 JSON（键排序、UTF-8、无多余空白）。**实际代码产出的 v1 模型**【读码结论】键为：`schema_version, prob_version, symbols, timeframe, fit_window, purge_bars, bracket, situations, features, policy, allowed_hypotheses, cost_r_by_situation_action, prob_table`（`prob_table` 内含 `group_by, prior_strength, min_cell, base_rates, parents, cells`），**没有** `created_utc`、`data_sha256`、`strategy_sha`——附录 B 的这几个字段只在蓝图里，代码没产出。

**不足之处**：裁决要求"D40 概率行与 D61 毛收益下界分别标明版本、日数、回退层和成本"、"支持契约进模型哈希"（第 5 项）、计划日与 `day_id`（第 6 项）、特征不可用 → A0（第 8 项）；T78 要求模型能自证"装的是哪张卡、哪个目录、哪套择优规则"。附录 B 装不下这些。

**扩展提案：schema v2**（旧 `schema_version = 1` 的模型不受影响，`LevelDecisionV1` 继续只认 1）：

```json
{
  "schema_version": 2,
  "prob_version": "2.0.0",
  "card": "<卡 id>", "strategy_ref": "<模块:类>", "strategy_sha": "<代码指纹>",
  "symbols": ["<品种>"], "timeframe": "H1",
  "fit_window": {"start": "<ISO>", "end": "<ISO>"}, "purge_bars": 26,
  "data_sha256": {"<品种>": "<哈希>"},
  "cost_model_version": "<版本串>",
  "bracket": {"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 24},
  "catalog": {"version": "actions-v1", "tie_order": ["A1", "A2", "A3", "A4"],
              "trade_key_rules": "tk-v1", "allowed": ["S1:A3"]},
  "features": {"names": ["trend_sma200", "atr_pct_2000"], "warmup_bars": 2000,
               "unavailable": "A0"},
  "estimator": {"name": "wald-v1", "lb_z": 1.0, "unit": "row",
                "support": null,
                "per_cell": [{"situation": "S1", "action": "A3",
                              "feature": {"trend_sma200": "above", "atr_pct_2000": "high"},
                              "n": 412, "planned_days": null, "selected_layer": "cell"}]},
  "cost": {"unit": "R", "weighting": "row",
           "per_pair": {"S1|A3": {"c": 0.05, "n": 412, "spread_p90": 0.03, "slippage": 0.01, "commission": 0.01}}},
  "prob_table": {"...": "现有 ProbTable.to_dict() 的内容；v2 下无 na 格"},
  "abstention_vocabulary": ["A0_no_trigger", "A0_ev_below", "A0_opposite_conflict",
                            "A0_already_holding", "A0_pending_unpriced",
                            "A0_feature_unavailable", "A0_no_model_row", "A0_no_cost"]
}
```

| 块 | 作用 | 标注 |
| --- | --- | --- |
| `catalog` | 动作目录版本、平手序（显式输入，不写死在代码里——修订稿 §3.3 第 4 点）、`trade_key` 规则版本、获准集合 | 提案 |
| `features` | 特征名、预热根数、不可用时的行为（`A0`）——v2 的产品行为变化写进模型身份（裁决第 8 项"升卡／模型版本"） | 提案 |
| `estimator` | 估计器名（`wald-v1` ｜ `v2a`）、`lb_z`、计量单位（`row` ｜ `day`）、支持契约（V2-A 必填；`null` 表示 Wald 式没有支持集）、**逐格的日数与回退层**（§5.1） | 规则（要标明）+ 提案（字段名） |
| `cost` | 单位 R、加权口径（`row` ｜ `day`）、逐对的 `c_j` 与分子分母（§5.1；T236-a K10／K11） | 规则（方向）+ 提案（字段名） |
| `prob_table` | 现有 `ProbTable.to_dict()` 原样；v2 语义下不含 `na` 格（预热不足行不进拟合） | 提案 |
| `abstention_vocabulary` | 弃权原因码词表（§3.6），模型与报告共用 | 提案 |
| `created_utc` | **不进**被哈希的 dict（同一模型每次生成的字节与哈希要相同——`save_model` 的现有约定），写在旁置 manifest 里 | 提案（附录 B 把它列在格式里，与"同一输入两次生成的字节与哈希相同"冲突） |

哈希：整份 dict 走现有 `artifact._canonical_bytes` 再 SHA-256——上表所有块**自动进哈希**，"支持契约进模型哈希"由此满足；文件名 = 哈希；`load_model` 原始字节校验不变。

## 3. 决策适配器规格

### 3.1 时点表【规则 + 提案】

裁决第二部分："**一张时点表保留所有适用候选、一项最终决定和原因**。"每个决策时点：

- **候选行**（每个适用动作一行，含 A0 不单列）：`决策时点（UTC 时间戳、纽约小时、星期）`、`局面`、`动作`、`方向`、`trade_key`、`entry_kind（立即 ｜ 待入场）`、`p_win/p_loss/p_time` 与标准误（或 V2-A 的 `lower/guard/radius`）、`r̄_win/r̄_loss/r̄_time`（含成本，R）、`lower_net`、`c_j`、`门槛 2c_j`、`过门（bool）`、`alias_of（同向别名折叠后指向的代表）`、`层（cell/parent/action）`、`版本（概率行版本、估计器版本、日数）`——设计 v2 §3.2 的列加上裁决要求的"版本、日数、回退层和成本"。
- **最终决定行**（恰一行）：`决定（enter_<动作> ｜ A0）`、`selected_trade_key`、`原因码`、`时点是否入分母`（预热期 false）。
- **规则**（设计 v2 §3.3，裁决采纳）：同一信息、方向、入场、障碍和到期规则只产生同一笔交易；入场条件不同就不能共用概率；尚待触发的动作要计入没有入场的质量。

### 3.2 `trade_key` 规则【规则（裁决第二部分）+ 提案（字段）】

`pline-restart-designs-v3` 尚不存在，按裁决第二部分"决策时点表与 `trade_key`"一行：

| 规则 | 原文要点 | 落点 |
| --- | --- | --- |
| 去重范围 | "`trade_key` 在固定品种、卡版本、同一信息时点内去重" | 键含品种、卡版本、时点；同一时点内同键的候选是**别名** |
| 跨卡绑定 | "跨卡时还要绑定品种、入场政策及有效期、ATR 参考根、实际障碍和成交／到期语义" | 键含入场政策、有效期、ATR 参考根时间、SL/TP/K、到期语义 |
| 待入场 | "等待回踩时只能用**决策时已知的入场规则**作键，实际成交根 `e′` 属于日后标签" | `entry_kind = pending` 时键里的入场规则 = 决策时已知的规则（区间、最长等待、取消条件）的规范化哈希；不含 `e′` |
| 只执行一次 | "相同交易只执行、记收益一次" | 折叠后的代表候选进状态机一次（§3.3） |
| 假设不合并 | "不同局面定义或对照产生的 P1 假设仍分别登记，即使在某一天碰巧触发同一笔交易" | `trade_key` 只用于**执行与记账**；假设登记表不做别名合并 |

**提案的键**：`trade_key = (symbol, card_version, timepoint_utc, side, entry_kind, entry_rule_hash, atr_ref_bar_time, sl_rule, tp_rule, horizon_bars, expiry_rule, entry_policy_hash)`；`entry_kind = "market_next_open"` 时 `entry_rule_hash` 为常量。【待核实：codex 定字段的取舍——尤其 `entry_policy_hash` 是否进键（禁入窗变化会让同一笔交易变两笔）】

### 3.3 同向别名折叠【规则 + 提案】

- 同一时点、同 `trade_key` 的候选（例：两个局面在同根、同方向、同括号下触发）在时点表里各保留一行，`alias_of` 指向代表；**概率行共用**（同一笔交易只有一个概率行）。
- **代表的选法**【提案】：同键候选的概率行若**不完全相同**（例如分属不同格），取 `lower_net` **最低**者作代表（保守：别名不能靠挑格抬高下界），并在时点表里记录差异；若完全相同，按平手序取首个。
- 折叠后代表进状态机**一次**：信号只置一次、持有 K 根、只一笔交易、只记一次收益。
- 诊断计数（裁决"P2 参照与多动作数"）：报告三个数——可定价的不同非 A0 动作 ≥ 2 的时点数、同向可择优（两个不同 `trade_key` 都过门）的时点数、双向过门冲突的时点数。**当前立即入场、同卡同括号的规格下，同向立即动作都折成一笔，同向择优的机会数结构性为零**——适配器必须把它报成零，不能隐藏。

### 3.4 反向冲突取 A0【规则】

过门的候选里同时含 `+1` 与 `−1` → 本时点 A0，原因码 `A0_opposite_conflict`；两个方向的估计各自没有考虑对方（P 线蓝图 §2.5 第 4 条；裁决"反向同时过门取 A0"）。冲突时点照常入分母并计数。

### 3.5 待入场动作的未成交概率质量【规则 + 提案】

裁决："条件入场须记录未成交的概率质量。未成交收益按零处理时，动作价值为 `P(成交 | I)·E[R_net | 成交, I]`。**下界须联合有效**，条件 EV 可能为负时尤其不能直接乘两个下界。"

| 条款 | 内容 | 标注 |
| --- | --- | --- |
| 记录 | 待入场候选必须带 `p_fill`（成交概率的点估计与下界，若可得）与 `p_nofill = 1 − p_fill`；时点表记录未成交质量 | 规则 |
| 估值 | 下界提供者须给出**未成交记零后的无条件净 EV 下界** `lower_net_uncond`（直接对 `R_net·1{成交}` 这个有界变量取下界，成交与收益的依赖含在其中）；适配器**只**消费 `lower_net_uncond`，**不**计算 `p_fill_lower × lower_cond` 的乘积 | 提案（"联合有效"的落法：把乘积变成单个变量的下界，就不需要两个下界相乘） |
| 弃权 | 提供者给不出 `lower_net_uncond`（或只给条件 EV 且其下界 ≤ 0）→ `A0_pending_unpriced`，该候选不参与择优 | 规则（设计 v2 §3.3 第 3 条："`P(最终入场)` 未知或没有下界时，记 `A0_pending_unpriced`"） |
| 与 T236 的关系 | "未来才知道的未成交须按已冻结估计对象进入未成交质量或缺失处理"（裁决第 6 项）：未成交日在计划日框架里是**已计划、收益为零**的日（不是缺失），其概率质量进概率行；本规格只定接口，估计对象归 T236-c | 规则 + 待核实（T236-c 是否接受"未成交 = 计划日、收益零"的口径） |
| 首版 | 首版目录没有待入场动作；用抽象标签的占位候选测适配器（§4 用例 4） | 提案 |

### 3.6 弃权原因的分类计数【规则 + 提案】

裁决："A0 的正式验收仍是合格 P2 样本外时点中 **A0 超过一半**，并报时间加权空仓率、各弃权原因和多动作时点中的实际选择。"词表【提案】：

| 原因码 | 含义 | 入分母 |
| --- | --- | --- |
| `enter_<动作>` | 最终决定入场（不是弃权，列为对照） | 是 |
| `A0_no_trigger` | 该时点无任何适用候选 | 是 |
| `A0_ev_below` | 有候选，全部未过门 | 是 |
| `A0_opposite_conflict` | 反向同时过门 | 是 |
| `A0_already_holding` | 持仓期内的新触发（信号层状态机忽略） | 是（裁决 B："已有持仓"单列） |
| `A0_pending_unpriced` | 待入场且无联合有效下界 | 是 |
| `A0_feature_unavailable` | 已完成预热的时点上必需特征不可得（运行时缺失） | 是（裁决第 8 项） |
| `A0_no_model_row` | 候选无概率行（现行代码 `KeyError → continue`，**未计数**——读码结论） | 是 |
| `A0_no_cost` | 候选无成本估计（现行 `continue`，未计数） | 是 |
| `A0_warmup` | 预热期内的时点 | **否**（"预热期本身不入合格分母"） |
| `A0_catalog_excluded` | 白名单外的候选 | 否（只作诊断） |

每个时点恰一个原因码；分类计数之和 = 入分母的时点数；另报时间加权空仓率（信号为 0 的根数 ÷ 合格根数）。

## 4. 验收用例

每条写输入、预期输出、断言。全部用合成数据与手写冻结模型；`fit` 一旦在装载路径被调用即测试失败（沿用 `tests/test_t78_model_loading.py` 的做法）。

| # | 用例 | 输入 | 预期输出 | 断言 |
| --- | --- | --- | --- | --- |
| 1 | **概率变化导致策略选择变化** | 同一段合成行情；三份冻结模型只在 `S1:A3` 一格的 `p_win/p_loss` 不同——甲 `.41/.52`、乙 `.44/.49`、丙 `.37/.56`（SE 均为 win .03、loss .03，`r̄ = 1.95/−1.05/.10`，`c = .05R`，门 `.10R`） | 甲 `ev_lower = .1705R ≥ .10` → `enter_A3`；乙 `.2605R` → `enter_A3`；丙 `.0505R < .10` → `A0_ev_below`、信号 0 | (a) 甲的 `ev_lower` 恰为 **.1705R**（裁决对设计 v2 示例的更正：旧式在 z = 1 下给 .1705，不是 `.08`）；(b) 同一行情下甲、乙产生非零信号、丙产生 `A0_ev_below` 且信号为 0——**概率变了，选择就变**；(c) 三者的信号差异只出现在该格触发的时点 |
| 2 | **同向别名只执行一次** | 同一根上 `S1:A3` 与 `S2:A3` 同向触发（同括号、同入场） | 时点表两行候选、`alias_of` 同指一个代表；一行最终决定；信号只置一段；引擎输出恰一笔交易 | 候选行数 = 2；`trade_key` 相同；交易数 = 1；P1 假设登记表里两条假设**仍各一条**（不合并） |
| 3 | **反向同时过门取 A0** | 同一根上 `S1:A1`（多）与 `S1:A3`（空）都过门 | `A0_opposite_conflict`；信号 0；冲突计数 +1 | 最终决定 = A0；原因码正确；两行候选都标 `过门 = true` |
| 4 | **待入场动作的估值与弃权** | 三个占位待入场候选：(a) 提供 `lower_net_uncond = .12R ≥ 2c`；(b) 只提供 `p_fill_lower = .6` 与条件 `lower_cond = .30R`（乘积 .18 ≥ 门，但**不是**联合有效）；(c) 条件下界 `−.05R` | (a) 可被选中；(b)、(c) `A0_pending_unpriced` | 适配器从不计算乘积：给 (b) 一个"乘积过门"的夹具，断言它**不**过门；(a) 被选中时 `selected_trade_key` 的 `entry_kind = pending` 且键不含成交根 |
| 5 | **特征缺失直接 A0（预热不足行不进拟合）** | 合成行情前 2,100 根（SMA 200 与 ATR 排名 2,000 都未满）+ 之后 500 根；在第 2,300 根注入 `close = NaN` 一根制造运行时特征缺失 | 预热期内的时点 `A0_warmup`、不入分母；第 2,300 根附近的时点 `A0_feature_unavailable`、入分母；拟合出的模型**没有 `na` 格 | `prob_table.cells` 里没有特征值为 `na` 的行；`A0_warmup` 计数 = 预热期时点数；`A0_feature_unavailable` 计数 ≥ 1；分类计数之和 = 入分母时点数 |
| 6 | **冻结模型的哈希校验与 T78 离线装载的成功／失败路径** | (a) `save_model` 产出的 v2 模型 + 匹配的卡、`LiveConfig`（`--paper --dry-run --offline`）；(b) 翻一字节；(c) `experiment_sha256` 错；(d) `schema_version = 1` 的旧模型装到 V2 策略；(e) v2 模型含 `na` 格；(f) 卡的平手序与模型 `catalog.tie_order` 不一致 | (a) 装载成功、`with_model` 返回新实例、合成行情产生信号与 0.01 手成交或空仓、`fit` 未被调用；(b)–(f) 在 `guarded_main` 之前返回 2、无 HALT/exit 文件、无状态副作用 | (a) 装配指纹复算等于配置值；(b) `ModelIntegrityError`；(d) 拒绝且**不**静默回退到 V1 路径；(e) 拒绝；(f) 拒绝 |
| 7 | **可重放的合成样例** | 固定种子、固定日历、固定模型夹具 | 决策时点表（规范化 JSON）、信号序列、模型文件与其 SHA-256、装配指纹 | 与仓库内夹具**逐字节**相同；重新生成两次字节相同；夹具带 `synthetic` 标记与 `purpose = T237-offline-engineering`；样例不含任何真实行情字段 |
| 8 | **时点表完整性与三个计数** | 用例 7 的样例 | 每个入分母的时点恰一行最终决定；原因码全在词表内；三个计数可复算 | 候选行覆盖全部适用候选（与触发表逐行对得上）；同向择优时点数**报为 0**（§3.3）；分类计数之和 = 入分母时点数 |
| 9 | **旧卡逐位不变** | `LevelDecisionV1` + v1 模型 + 用例 7 的行情 | 信号序列与改动前的提交逐位相同 | 回归夹具的 SHA 相同；`test_prob_tables.py`／`test_prob_decision.py` 两文件的 27 项基线不变（计算核说明的记录） |

用例 1 的算术【纸面算术】：Wald 式 `ev_lower = (p_win − z·se_win)·r_win + (p_loss + z·se_loss)·r_loss + (1 − 前两项)·r_time`，`z = 1`。甲：`.38·1.95 + .55·(−1.05) + .07·.10 = .741 − .5775 + .007 = .1705R`；乙：`.41·1.95 + .52·(−1.05) + .07·.10 = .7995 − .546 + .007 = .2605R`；丙：`.34·1.95 + .59·(−1.05) + .07·.10 = .663 − .6195 + .007 = .0505R`。

## 5. 与 T236 的接口

### 5.1 模型文件怎么标【规则 + 提案】

裁决第二部分："D40 概率行与 D61 毛收益下界分别标明版本、日数、回退层和成本。"

| 要标明的 | 落在模型文件哪里 | v1（Wald，首版） | v2（V2-A，T236-g 之后） |
| --- | --- | --- | --- |
| 估计器版本 | `estimator.name` | `wald-v1` | `v2a`（加核的版本标识与 `ln` 常数版本——T236-a K16） |
| 日数 | `estimator.per_cell[].planned_days`（计划日）与 `n`（v1 是行数；v2 的 `visible_days`） | `planned_days = null`，`n` = 行数 | 两者都填 |
| 回退层 | `estimator.per_cell[].selected_layer` | `cell`（`lookup` 的实际层） | `cell/parent/action/none`（核的 `selected_layer`） |
| 成本 | `cost.per_pair`（`c_j`、分子分母）、`cost.weighting` | `weighting = row`（现行按行平均） | `weighting = day`（T236-a K10） |
| 支持契约 | `estimator.support` | `null` | 三结局的 `[a_o, b_o]` 与来源哈希——进哈希（T236-a S2） |
| 开放线 | `cost_model_version` 与 `estimator.name` 共同决定 | 净 r、`2c` | 毛 `lower ≥ 3c`（等价净 `≥ 2c`，T236-a K1） |

T78 的 v2 分支按 `schema_version` 分流：1 → 现有校验；2 → v2 校验（§2.3 的块齐全、`na` 格不存在、`catalog.tie_order` 与卡一致、`features.unavailable = A0`）。

### 5.2 T236-a 的效用结论怎样影响这里的产品准入条件【规则 + 提案】

- **规则**：T237 真实 P2 以 T236 的 a–e、g 全部 PASS（含 U3）为前置；"若在产品可得日数下识别不了预写的强正效应，不能签'D61 已满足'或解封 T92"。
- **本规格能做的**【提案】：P2 卡草案必须登记**目标格日数 `D*`**（按局面 × 动作 × 特征分格后的每格计划日数），并与 T236-a 的 U3 对照：
  - `D*` 落在 U3 已通过的日数段 → 卡可以主张"v2 估计器在该格有识别强优势的能力"；
  - `D*` 落在纸面判退段（T236-a §4.2 的 A 段）→ 卡草案**明写**"v2 在该格的 A0 占比接近 100% 是估计器的性质，不是行情的性质"（修订稿 U3 的原话），并把 A0 过半的验收与"多动作时点中的实际选择"并列报告，**不**把"A0 过半"当作系统有效的证据；
  - 两者之间 → 等 T236-e 的实测。
- 这不改变 T237 的工程范围（§1），只改变真实 P2 卡草案的预期怎么写；本规格的合成样例对三种情形各给一个可重放样例（`D*` 小／中／大）【提案】。

## 6. 审核点

| 步骤 | 内容 | 规矩 |
| --- | --- | --- |
| 规格审（codex） | 本规格：时点表列、`trade_key` 字段、别名代表的选法、待入场的联合有效下界、schema v2、原因码词表 | 替 codex 做的协议级取舍都标了提案（§3.2–§3.6、§2.3）；v2 增量（动作目录 v2、适配器、条件入场）**单独审**（裁决 T237 行） |
| 实现 | 按模块带**父提交上失败的红测**（先写用例、在父提交上跑红、再实现） | **D118 只列实盘代码路径**（`src/mt5live`、`src/mt5gw`、`scripts/live_*.py`、`scripts/risk_process.py`、`scripts/demo_run.ps1`、`scripts/demo_check.py`）——`scripts/live_runner.py` 的 v2 分支归它：红测 + `docs/reviews/` 独立评审记录；**研究侧**（`src/mt5quant/prob/`、`strategies/library/prob/`、`src/mt5quant/research/`）按研究线的规矩：D45（`prob/` 研究角色只读，改动归主会话）、D62（每模块独立审核、开发者不得自我批准） |
| 独立评审 | 每个模块：Spec PASS／Quality PASS 两栏；适配器与产品是同一份代码（所测即所交易）；T78 v2 分支的评审并入 T78 装载评审的续篇 | 审核者未参与实现；读 diff、跑红绿对照、合成探针 |
| 合入 | 主会话同步、全量回归、推送、绿色 CI（§8 的 P 线推送规则） | 旧卡逐位不变（用例 9）作为合入门槛；`docs/STATUS.md`、蓝图的同步归主会话 |

## 7. 任务拆分建议【提案】

| 子任务 | 交付物 | 依赖 | 审核点 | 路径归属 |
| --- | --- | --- | --- | --- |
| T237-1 合成样例与可重放夹具 | 研究侧生成器（种子常量、`synth_*` 纯函数、合成标记）；三份可重放样例（`D*` 小／中／大）；夹具文件；用例 7、8 | 本规格审 | 独立代码审（小型、可手算） | 研究侧 |
| T237-2 `trade_key` 与决策适配器 | `prob/decision_v2.py`：`trade_key()`、`decide_timepoint()`、`ActionQuote`、原因码词表；用例 1–4 | 规格审（§3）；主会话执行（D45） | 独立代码审；与 T236-d 的择优函数**同一份代码**（T236-a §8.1 d） | `prob/`（D45） |
| T237-3 模型 schema v2 | `prob/model_v2.py`：构造（从 fit 产出与策略常量）、校验（块齐全、无 `na`、目录一致）、哈希复用；用例 6(a)(b)(e)(f) | T237-2（平手序、目录块）；T236-c 的接口字段 | 独立代码审；字段取舍由规格审定 | `prob/`（D45） |
| T237-4 策略类 V2 | `strategies/library/prob/level_decision_v2.py::LevelDecisionV2`：fit 排除预热不足行、决策时特征不可用 → A0、状态机照搬、时点表输出与计数；用例 5、9 | T237-2、3 | 独立代码审；旧卡逐位不变为门槛 | 策略库（D45：研究角色可写，计入代码指纹） |
| T237-5 T78 离线装载 v2 分支 | `scripts/live_runner.py::load_live_strategy` 的 `schema_version = 2` 分支；`tests/test_t78_model_loading.py` 的 v2 用例；用例 6 | T237-3、4 | **D118**：父提交红测 + 独立评审记录 | 实盘代码路径 |
| T237-6 v2 增量（单独审） | 动作目录 v2 的接入点（等 T231 冻结目录与 v2 编号）；待入场的下界提供者（§3.5）；别名在真目录下的用例 | T231 目录冻结；T237-2；T236-c（未成交质量的估计对象） | **单独的规格审与代码审**（裁决 T237 行"v2 增量单独审"） | `prob/` + 策略库 |

依赖链：`1 ∥ 2 → 3 → 4 → 5`；`6` 在 T231 冻结后并行启动。T237 整体不挡 T231–T236；真实 T237 的前置见 §1.2。

## 8. 要 codex 或审核定的问题

1. **`trade_key` 的字段**（§3.2）：`entry_policy_hash` 是否进键；`atr_ref_bar_time` 进键是否会让"同一笔交易"在不同卡版本间分裂。
2. **别名代表的选法**（§3.3）：取 `lower_net` 最低者（保守）还是按平手序取首个。
3. **待入场的联合有效下界**（§3.5）：以 `R_net·1{成交}` 的单个下界替代两个下界的乘积，是否接受；"未成交 = 已计划、收益零的日"的口径归 T236-c 定。
4. **schema v2 的字段名与 `created_utc` 不进哈希**（§2.3）；附录 B 要不要同步改。
5. **原因码词表**（§3.6）：九个码够不够；`A0_no_model_row`／`A0_no_cost` 从"静默跳过"改为"计数弃权"是否算产品行为变化（本稿认为算，须进 T78 回归）。
6. **T237-5 归 D118** 是否正确理解（`scripts/live_runner.py` 在 D118 列的 `scripts/live_*.py` 里）。
7. **`D*` 三档的可重放样例**（§5.2）要不要进首版，还是等 T236-e。
8. **walk-forward 的接法**：首版只做"一个训练窗 → 一个冻结模型 → 一次装载"，多窗 walk-forward 留给真实 T237——是否接受。

## 9. 本稿没有做的事

没有读任何行情、模型文件、台账或真实配置；没有运行策略、装载器、估计器、生成器或测试套件（只按任务说明在最后跑一次 `tests/test_p6_docs.py` 与 `tests/test_repo_hygiene.py`）；没有下载、联网、连接终端、操作计划任务、安装包；没有改 `src/`、`config/`、蓝图、STATUS 或任何旧文档；没有写任何代码或夹具。§4 用例 1 的两个数是 Wald 式的标准库复算。§2、§7 的"现有"来自读码，没有运行；`b2-iteration` 分支的 `synthetic.py` 只用 `git show` 读了接口与文件头，没有检出。所有【提案】都未经审核，所有【待核实】都还没有核实。

## 10. v2 修订记录【骨架占位，正文由后续提交填充】

## 11. T237-1 实现任务书草案【骨架占位，正文由后续提交填充】

## 12. T237-2 实现任务书草案【骨架占位，正文由后续提交填充】
