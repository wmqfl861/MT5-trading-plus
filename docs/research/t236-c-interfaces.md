# T236-c 接口规格：稀疏格计划行、机会 ID 联结规则与 `d61.frozen` 按版本白名单（2026-12-02 并行开工裁决；2026-12-03 交付）

- **性质**：P 线 T236-c 的**产品接口规格 + 参考实现**。参考实现 `scripts/research/t236/sparse.py`（纯标准库、不 import `mt5quant`、不读行情、不连终端、不联网）；定点测试 `tests/test_t236_sparse.py`（32 例，父版红 → 实现绿）。`src/mt5quant/prob/` 受 D45 约束，**本任务未改它**——生产端落点全部写在 §6「待主会话落实」清单里，由主会话在规格审通过后独占落实。
- **依据**：codex 2026-12-02 并行开工裁决（T236-c 行、T237-5 延后原因与放行边界、其余暂缓项）；12-01 T237 待定问题裁决第 1–13 项（尤其第 2、4、7、9、12 项）；第六份裁决四层表（T236-c/T237-3 共用字段）；T237 规格 §3.2（trade_key）、§3.5（待入场）、§5.1（模型怎么标）；T236-a 方案 v3 §2.1–§2.2（K1/K7/K10）、§5（S2/S3）、§6.1（P1–P5）、§8.1（步骤 c）；U3 登记文件 §1.2（合成域支持契约）；`decision_v2.py`/`model_v2.py`/`d61_v2a.py`/`artifact.py`（main `b742ef1` 只读读码）。
- **标注**：【规则】裁决/蓝图/方案原文；【记录】已有评审或登记材料的陈述；【读码结论】读 main 代码所得，未运行；【提案】本稿建议，待 codex 签；【已验证】本任务在参考实现上实际跑过的断言（30 例定点测试）。
- **验收口径**（裁决原文）：验 `N∈{1,2,99,100}×H` 边界；按信号根 UTC 开盘日事前建计划行，核日期到 ordinal、缺失语义、毛 R、同机会日等权成本分子分母；四层字段与 T237 对齐，冻结机会 ID 联结规则及按版本的 `d61.frozen` 白名单；做独立规格审。D118 不适用。

## 0. 基线绑定与起点【记录】

开工时（2026-12-03）`git rev-parse main:<路径>` 核对：

| 绑定 | 值 | 结果 |
| --- | --- | --- |
| 起点 main | `b742ef1fb832bf705309ad4a908b4fc7d2e278f0` | 与任务书「`b742ef1` 或其后」相符 |
| T236-a 勘误正文 v3 blob（`docs/research/d61-v2-t236a-plan-2026-12-01.md`） | `15c38f2adc2e78b3c2008226fc3a9e343e45a963` | 与绑定 `15c38f2a…` 相符 |
| U3 两栏登记 blob（`docs/research/d61-v2-u3-product-registration-2026-12-01.md`） | `e0859168596a09897332e6fbe592f33b3061fd7e` | 与绑定 `e0859168…` 相符 |

工作树 `t236c-sparse`（独立 worktree，从 main `b742ef1` 建），分支 `t236c-sparse`；主工作区只读。提交清单见 §8。

## 1. 参考实现的公共词表（与 main 现状逐一对表）【读码结论 + 已验证】

| 词表 | 参考实现常量 | main 现状 | 一致性 |
| --- | --- | --- | --- |
| 局面/动作/特征 | `PLAN_SITUATIONS=("S1","S2")`、`PLAN_ACTIONS=("A1","A2")`、`PLAN_FEATURES=("f0","f1","na")` | `d61_v2a` 的生成域（`_QUERY_PAIRS` ⊆ S1/S2×A1/A2；特征 f0/f1/na） | 照录；目录扩展须另立版本 |
| 结局 | `OUTCOMES=("win","loss","time")` | `model_v2.OUTCOMES_V2` 同值同序 | 一致 |
| 入场种类 | `ENTRY_KINDS=("market_next_open","pending")` | `decision_v2.ENTRY_KINDS` 同值同序 | 一致 |
| 机会层排除码 | （文档引用）`null ∪ {"A0_catalog_excluded"}` | `model_v2.EXCLUSION_REASONS` | 一致（裁决第 1 项维持） |
| 时点级原因码/优先序 | （文档引用，不另立） | `decision_v2.REASON_VOCABULARY`、`FINAL_REASON_PRIORITY` | 一致（第六份裁决①） |
| 回退层阈值 | `CELL_PARENT_MIN_VISIBLE_DAYS=100` | T236-a §2.1 冻结量（cell/parent 各 100 可见日）；`d61_v2a.estimate_v2a` 选层 | 一致 |
| 合成域支持契约 | `DEFAULT_SUPPORT`：win `[0,4]`、loss `[−2,0]`、time `[−1,1]` | U3 登记 §1.2（生成器支持）、核的闭区间核验 | 一致；真实支持集归 S4 另签 |
| 计划行缺失原因 | `MISSING_REASONS=("purge","end_of_data","followup_incomplete")` | `model_v2.MISSING_REASONS=("purge","followup_incomplete")` | **分歧点 D-1——D127 三-2 已裁**：扩标签层词表，`model_v2.MISSING_REASONS` 改 `("purge","end_of_data","followup_incomplete")`（同步类型注解、错误文案与字段表；观察段尽头由行生产者原样传为 `end_of_data`，保留计划行、核形行给 `(None, None)`），生产端落实归主会话（§6 四批表） |

## 2. 稀疏格计划行接口（参考实现 `sparse.py`）

### 2.1 条件网格与边界【已验证】

- `SPARSE_PLANNED_DAYS=(1,2,99,100)` × `HETERO_PARAMS=("hom",200,40,4)` → `sparse_conditions()` 给出 16 个条件的确定性清单（两次调用逐项相等，可作矩阵行清单）。`validate_sparse_planned_days` 只收 1/2/99/100（0、3、98、101、−1、bool 全拒）；`validate_hetero` 只收 hom/200/40/4（`"HOM"`、50、`"4"`、bool 全拒）。
- `build_condition_book(cond, start_day_id=…)`：自起始日连续日历日、每日一个触发，**构造保证目标格恰有 N 个不同计划日**（U2-fix 同法：由构造保证，不靠随机平分）。合成条件不做真实交易日历过滤（无周末剔除）；真实数据的逐日资格（≥20 根 H1 等）归计数入口，不归本接口。
- N=99/100 正好骑在回退层阈值上：100 个可见日 → `cell`；99 个 → `parent`（若父层 ≥100）否则 `action`；池可见 0 → `none`（§2.4）。

### 2.2 事前建计划行与日期到 ordinal【规则（P1/P2）+ 已验证】

- `PlanBook.register(signal_bar_open_utc, *, situation, action, feature)` 只收**触发事实**——签名里没有结局的落点，计划行在知道任何结局之前确定（T236-a §6.1 P1：名单先于结局；每个被白名单放行、进入标签流程的触发一行）。
- **`day_id` 唯一来源是触发信号根的 UTC 开盘日期**：`utc_open_date()` 解析（tz-aware datetime 或带偏移 RFC 3339，naive 拒）→ UTC → 该日 `YYYY-MM-DD`；`day_ordinal()` 固定 `date.fromisoformat(day_id).toordinal()`、`date_from_ordinal()` 固定 `date.fromordinal(i).isoformat()`——外部串与核内整数的**唯一**转换（12-01 裁决第 12 项；所有局面、动作共用，禁止各格各自从零编号）。手例（裁决原文）：`2026-12-02T03:00:00+05:00` → 外部 `2026-12-01`、核内 `739951`（测试 `test_utc_open_date_and_ordinal_hand_example_from_ruling`）。
- `validate_day_id` 只收严格 `YYYY-MM-DD`（`fromisoformat` 在 3.11+ 也收 `20261201` 与带时刻的串——经 `isoformat()` 往返不一致即拒）。
- `signal_event_crosses_utc_day(signal, event)` 认出信号根与后续决策/成交跨 UTC 日的情形（裁决第 12 项的误取日期回归探测）：`2026-12-01T23:00:00Z` 的信号根 + `2026-12-02T00:30:00Z` 的决策 → True，而 day_id 仍取信号根日（测试 `test_day_id_follows_signal_root_not_later_events`）。

### 2.3 缺失语义（三条各怎么记）【规则（P3/裁决③）+ 已验证】

| 情形 | 记法 | 依据 |
| --- | --- | --- |
| 计划行有、结局无（purge / 观察段尽头 / 随访未完，或根本无结算到达） | 行保留、`finalize()` 里 (outcome, gross_r) = (None, None)；该日计入计划日数、不计入可见日数；显式缺失用 `settle_missing(row_id, reason)`，原因词表见 §1 的分歧点 D-1 | P3「保留缺失标记、跨界价格不读」；不删行（K23 不丢行） |
| 结局有、计划行无 | `settle` 对越界 row_id 抛 IndexError（不得入样本、不得事后建行）；`audit_settlement_keys_against_plan(book, keys)` 对外来结算键逐个核对，返回**没有**对应计划行的键（原样保留），审计本身不产生行 | P1 名单先于结局；裁决第 7 项「训练分母不能从 enter 记录倒推」 |
| 同日多信号 | 各记一行（同格同日多触发合法、异格同日各占一行），日只计**一个**计划日（`counts()` 照录核 `_aggregate` 口径：planned_days=不同日数、visible_days=有可见行的日数、missing 按行计、outcome_counts 按 win/loss/time 序）；同（局面, 动作, 计划日）特征冲突即拒（照录核的聚合前置） | P2「跨局面、跨动作共用 day_id，同日先聚合」 |

结算一次一件：`settle` 与 `settle_missing` 互斥，重复结算、词表外结局、非有限毛 R、缺失行再结算全拒（测试 `test_settlement_validation_and_single_use`）。

### 2.4 毛 R 与支持契约【规则（S2/S3）+ 已验证】

- `gross_r_exact(profit, initial_risk)`：毛 R = 扣费前毛利（账户货币）÷ 初始风险金额；风险金额须 > 0、有限。
- `gross_r_from_engine_trade(gross, slippage_cost, spread_cost, commission, swap, initial_risk)`（S3 对账式）：`扣费前毛利 = gross + slippage_cost + spread_cost`（引擎 `Trade.gross` 已含点差与滑点）、`引擎净额 = gross − commission + swap`；各除以初始风险金额。手例：gross −90、滑点 −5、点差 −5、佣金 10、swap 2、风险 100 → 毛 R = **−1.0R**、净 R = **−0.98R**（测试 `test_gross_r_reconciliation_hand_example`）。止损越幅损失属毛收益负向部分、成本只扣一次（S3 原文口径）。
- `check_support(outcome, gross_r, support)`：可见收益须在结局的**闭区间** [a_o, b_o] 内；越界即停（ValueError 带原值、不裁剪——照录核 `_validate` 现状）。默认合成域契约 `DEFAULT_SUPPORT`（U3 登记 §1.2；全局下端 a=−2R）；真实支持集须由产品执行与成本责任方给出可审硬约束（S4），给不出则核限于合成域、产品接线继续受阻（S5）。
- **日期勘误（2026-12-03；codex 裁决 `docs/reviews/2026-12-03-d129-plan-codex-ruling.md` Q5 第 2 项批准，主会话落笔）**：本节 `−5／−5、swap +2` 是带符号的算术校验向量。引擎 A 的 `slippage_cost`、`spread_cost` 记录已含在 `gross` 内的拆分成本金额，按引擎口径以 `gross + slippage_cost + spread_cost` 还原扣费前毛利，以 `gross − commission + swap` 得净额，再分别除以风险额。签件手例的 `−1.0R／−0.98R` 与引擎正量手例的 `1.0R／0.75R` 都保留（生产端 `src/mt5quant/prob/plan_rows.py` 的 `gross_r_from_engine_trade` 与其两条手例测试）。本项由文档勘误闭合（生产端第四批 Flash 评审 N1）；以上原文保留不改。

### 2.5 同机会日等权成本分子分母【规则（裁决第 4 项）+ 已验证】

- `day_equal_weight_cost({day_id: [该日各信号成本]})` → `DayEqualCost(numerator, denominator, c, day_ids, per_day_means)`：
  - **分子** = 同一机会集合内、按日内规则得到的**逐日平均成本之和**（R）：每个 UTC 日贡献该日各信号成本的平均值；
  - **分母** = 参与日等权平均的 UTC 日数（正整数）；
  - `c = numerator / denominator` 可复算；`n`（样本数含义）留在计价层。
  - **同一机会日内的信号共享同一份分母**——手例：D1 三信号各 .05R + D2 一信号 .07R → numerator=.12R、denominator=2、c=.06R；按行平均的 .055R 是错误口径，接口不出它（测试 `test_day_equal_weight_cost_numerator_denominator_hand_example`）。单日多信号加信号不改分母只改该日均值。
  - 空映射、空日、负成本、非有限数、bool、非严格日期键全拒。
- `denominator_id_for_days(day_ids)` → `"d61c-days-v1:" + SHA-256(排序去重日清单的规范 JSON) 前 16 位`：计价层 `denominator_id` 由**确切的机会日集合**复算对上（裁决第 4 项「T236-c 要把机会集合与计价层 denominator_id 对上」）；集合同序不敏感、增删一日即变。逐桶分子分母（点差 p90、滑点、佣金各自 K11）由调用方按同一函数分桶复算，`source` 追到桶。
- **D127 三-3 签准（2026-12-02）**：`denominator_id = d61c-days-v1:<16 位小写十六进制>`——输入为实际参与日权成本的非空 UTC 机会日集合，每项须为严格往返一致的 `YYYY-MM-DD`，去重、升序排列、按 UTF-8 紧凑 JSON 数组编码，取 SHA-256 `hexdigest()` 前 16 字符（`["2027-01-04","2027-01-05"]` → `d61c-days-v1:87d9aaf7c6519a54`）；计价记录声明 `weighting=="day"` 时须给该 ID，用 `re.fullmatch(r"d61c-days-v1:[0-9a-f]{16}", value)` 核全串。`_validate_cost`/`cost_pair` 的日权 `per_pair` 恰收 `c,n,source,numerator,denominator`：**只有 `denominator` 是新增的正整数字段**（实际参与的不同 UTC 日数，拒 bool）；`numerator` 是非负有限 R 数（允许小数和零，= 同一机会集合逐日平均成本之和）；`c` 须等于所存分子除以分母的 binary64 商，禁从 `c*n` 补造；`n` 保留样本数含义；行权仍收 `{c,n,source}`。`cost.per_pair` 没有 `denominator_id` 键，格式检查落在持有该字段的计价记录。能取得源机会集合的生产/对账入口另核同一批机会、逐日聚合、日数、复算 ID 与 `source` 所指成本桶；两个机会集合可以恰好覆盖相同日期，短哈希本身不能证明日内信号相同。本接口 `day_equal_weight_cost`/`denominator_id_for_days` 的口径与该签准一致。
- 本接口只签口径；产品日权产数归 T236-g（裁决第 4 项末句）。

## 3. 机会 ID：`opp:tk-v1:<SHA-256>` 联结规则【规则（裁决第 9 项）+ 已验证】

### 3.1 规范化规则（逐字写死）

输入必须**恰为 15 个具名字段**（`decision_v2.TradeKey` 的字段）：`symbol, card_version, timepoint_utc, side, entry_kind, entry_rule_hash, entry_policy_hash, atr_ref_bar_time, sl_rule, tp_rule, horizon_bars, expiry_rule, cancel_rule, gap_rule, reentry_rule`。

| 条目 | 规则 |
| --- | --- |
| 字段顺序 | 身份序 = 上列字段序；**编码序 = 规范 JSON 的字节序**（`json.dumps(sort_keys=True)`），编码之外不引入别的顺序 |
| 类型 | `symbol/card_version/entry_kind/entry_rule_hash/entry_policy_hash/expiry_rule/cancel_rule/gap_rule/reentry_rule` 非空 str；`side` 整数 ±1（bool 拒）；`horizon_bars` 整数 ≥ 1（bool 拒）；`sl_rule/tp_rule` 非空 str 或有限数（bool 拒） |
| 缺失值编码 | **没有**——15 字段必填，缺字段、多字段、`None` 值一律拒绝（fail-closed） |
| 时间字段 | `timepoint_utc`、`atr_ref_bar_time` 解析后统一 UTC：`'YYYY-MM-DDTHH:MM:SS[.ffffff]Z'`（有亚秒才带小数节；naive、无偏移、解析失败拒）——同一时刻的异写法同键 |
| 数值规则 | 数值型 `sl_rule/tp_rule` 归一为 float 且**正负零统一写 `0.0`**（裁决第 9 项：与已有键相等语义一致；int 归一为 float，故 `tp_rule=2` 与 `2.0` 同键） |
| UTF-8 / 分隔符 | `json.dumps(canon, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")`——即 `artifact._canonical_bytes` 同一规范化（裁决第 9 项指定的编码规则；非 ASCII 原样 UTF-8，不转 `\uXXXX`） |
| 哈希与格式 | `opp:tk-v1:` + SHA-256 十六进制**小写** 64 位；`side` 等整数按 JSON 整数编码，浮点按 `repr` 最短表示 |

### 3.2 手算测试向量（独立可复算）

向量 1（全 ASCII；`tests/test_t236_sparse.py::test_opportunity_id_v1_hand_vector` 钉死串与哈希）：

```
输入（15 字段）：
symbol=XAUUSD  card_version=P001-v1  timepoint_utc=2026-12-01T13:00:00Z
side=1  entry_kind=market_next_open
entry_rule_hash=er:v1:market_next_open  entry_policy_hash=ep:h-0001
atr_ref_bar_time=2026-12-01T12:00:00Z  sl_rule=1.0  tp_rule=2.0
horizon_bars=24  expiry_rule=signal_flat_at_k  cancel_rule=none
gap_rule=skip_gap_open  reentry_rule=after_signal_change

规范化后的编码串（逐字节）：
{"atr_ref_bar_time":"2026-12-01T12:00:00Z","cancel_rule":"none","card_version":"P001-v1","entry_kind":"market_next_open","entry_policy_hash":"ep:h-0001","entry_rule_hash":"er:v1:market_next_open","expiry_rule":"signal_flat_at_k","gap_rule":"skip_gap_open","horizon_bars":24,"reentry_rule":"after_signal_change","side":1,"sl_rule":1.0,"symbol":"XAUUSD","timepoint_utc":"2026-12-01T13:00:00Z","tp_rule":2.0}

SHA-256 = 118fb15cb245820f1ecfae9cc02bda2281c60cd86e387f1a8c32e712f14df571
机会 ID = opp:tk-v1:118fb15cb245820f1ecfae9cc02bda2281c60cd86e387f1a8c32e712f14df571
```

向量 2（非 ASCII；只把 `entry_rule_hash` 换成 `er:v1:待入场-回踩0.25ATR`，钉 `ensure_ascii=False` 的 UTF-8 编码——若实现改成 `ensure_ascii=True` 此哈希即失配）：SHA-256 = `dad6e5b49c427bc28be1d07244da7e700390d1e1bff5485e3f287091a808e925`，机会 ID = `opp:tk-v1:dad6e5b4…`（串见测试文件 `CANON_UNICODE`）。两组向量可用任何 SHA-256 工具独立复算。

等价类（同一 ID）：键插入序任意；`tp_rule` int/float 同值；带偏移时间串与 aware datetime 折叠；`sl_rule` 的 `+0.0/−0.0/int 0` 同键（且 ≠ `1.0` 键）。异键类（不同 ID）：任一字段取值不同（含 `horizon_bars` 差一）、`symbol`/`entry_policy_hash`/等待规则变化（裁决第 9 项「同键换代表仍得同 ID，品种、入场政策或等待规则变化则得不同 ID」）。

### 3.3 生产端与读端一致；旧串处置；跨版联结

- **同一函数既产又核**：`opportunity_id_v1(fields)` 生产；`verify_opportunity_id(opp_id, fields)` 与生产端走同一规范化、同一哈希再比对——格式不合法或与完整键不符即拒（裁决第 9 项「机会构造时核 ID 与完整键相符，标签和计价引用同一 ID」）。现状缺口【读码结论】：`model_v2.Opportunity.__post_init__` 目前只核 `opportunity_id` 非空——格式与完整键核验是 §6 清单第 1 项。
- **旧报告仍可读**：`classify_opportunity_id(s)` 把**任何非 `opp:` 前缀**的字符串判为 `("legacy", 原样保留)`——旧可读机会串原样保留、不混入 v1 键空间；`opp:` 前缀（任何大小写变体）进严格解析，`opp:tk-v1:<64 小写 hex>` 才是 v1，其余（错版本、短哈希、非 hex、大写哈希、大写前缀）一律拒绝——防伪造前缀变体混进 legacy。哈希段按 `re.fullmatch` **整段精确匹配**（审后修正 N1）：合法哈希段之后的任何尾随字符（换行、回车、空格、制表）都落进同一畸形拒绝分支——「其余一律拒绝」含尾随空白，在此闭环。
- **跨版联结凭完整键**：`bridge_legacy_to_v1([(旧可读串, 完整 15 字段)])` 从携带完整键的旧记录建桥（单凭旧字符串无法可靠转换——裁决第 9 项原文）；`join_by_full_key(bridge, fields)` 只接受完整 15 字段键，字段子集/超集一律拒绝（不凭前缀或可读片段联结）；同一旧 ID 绑两个不同完整键 → 桥拒绝。桥的旧 ID 侧另有最低格式闸（审后修正 N2）：空串/纯空白旧 ID 一律拒绝（同型 ValueError）；非空白的带空白旧串原样保留、不规范化（裁决第 9 项）。完整键元组 `full_key_tuple(fields)` = 规范化后 15 值按字段序。
- **真实旧写端模板的识别与重建核对（D127 定向补件 S1）**【规则（D127 三-1/四）+ 已验证】：主线策略实际写出的旧 ID 也以 `opp:` 开头——读码钉死（main 只读，全仓 `git grep "opp:" -- src/ scripts/` 唯一写端）：`level_decision_v2.py:852-853` 的 `opportunity_id=f"opp:{tk.card_version}:{tk.timepoint_utc}:{quote.action}"`，其中 `tk.timepoint_utc` 经 `decision_v2._normalize_timepoint`（`decision_v2.py:163-192`，`trade_key()` 构造时调用）规范化为 `'YYYY-MM-DDTHH:MM:SS[.ffffff]Z'`（亚秒恰 6 位、零微秒不带小数节），`quote.action` ∈ 生产动作目录 `V2_ALL_ACTIONS=("A1","A2","A3","A4")`（`level_decision_v2.py:90`），`card_version` 是卡级常量（`_require_card_version`，`level_decision_v2.py:995-1000`，只要求非空 str）。据此参考实现钉死识别正则 `LEGACY_OPP_ID_RE = opp:(卡版本段):(时点段):(动作段)`（整段 `fullmatch`）：卡版本段不含 `:`（含冒号四段即歧义）且不进 `tk-` 版本命名空间（可含非 ASCII，Unicode 原形——裁决六.1）；时点段须能经 `normalize_z_time` 往返一致（真实旧写端的时点来自规范化 Z 串）；动作段恰为 `A[1-4]`。`classify_opportunity_id`：严格 v1 判 v1；真实旧模板判 `("legacy", 原串)`（已知旧记录格式，原样保留）；其余一切 `opp:` 前缀（含任何大小写变体）串——坏哈希、尾随换行/空白、大小写变体、未知 `tk` 版本、`opp:tk-v1:` 后多字段、错分隔符、目录外动作、亚秒非 6 位、非法时月、空段——一律拒绝，**不得解析失败就降级为 legacy**；非 `opp:` 开头的串沿用现行 legacy 处置（测试 `test_real_legacy_template_recognized_and_bad_variants_rejected`，22 条拒绝面样例）。`parse_legacy_opportunity_id(s)` 给读端可重建核对：识别成功返回 (卡版本, 时点串, 动作名) 三元组。建桥升级：`bridge_legacy_to_v1` 每项可为 `(旧串, 完整键)`（现行规则）或 `(旧串, 完整键, 动作名)`——动作名不在 15 字段键内，由调用方显式传入；给全三元的项做**原样重建核对**：键规范化后的 `card_version`/`timepoint_utc` 与三元组一致（时点按规范化 Z 串比较，异写法折同一 Z 串）、动作名与旧串解析动作一致、由三元组重建的 `opp:{卡}:{时点}:{动作}` 与旧串逐字符相同——任一不符即拒；给不出对应字段按现行规则建桥（旧串只用于查找映射）。同一旧串绑两个不同完整键仍拒；旧记录缺完整键仍可分类展示，但联结必须有完整 15 字段（测试 `test_legacy_template_bridge_reconstruction_join_and_ambiguity`、`test_synthetic_legacy_report_bridge_and_join_acceptance`——裁决四首批验收：主线旧写法合成报告 → 历史读入口逐行分类全判 legacy 原串保留 → 带键建桥 → 与新策略输出 v1 ID 联结同一笔交易对上；`test_legacy_without_full_key_displayable_but_not_joinable`）。
- **日期勘误（2026-12-03；codex 裁决 Q5 ①，蓝图 §8「D127 补充」S1；主会话落笔，实现说明 `docs/research/s1-dual-end-2026-12-03.md`）**【已验证】：本节上两条关于 `classify_opportunity_id` 的两句——「把任何非 `opp:` 前缀的字符串判为 `("legacy", 原样保留)`」与「其余一切 `opp:` 前缀（含任何大小写变体）串一律拒绝；非 `opp:` 开头的串沿用现行 legacy 处置」——自本提交起按下述规则收紧，原文保留不改。生产端 `src/mt5quant/prob/opportunity_id.py` 与本参考实现共用同一预期表 `tests/fixtures/opp_id_classify_vectors.json`（63 条向量，两端逐条同结果）。① **属于 `opp:` 命名空间的串** = 去掉前导空白、取前 4 个字符做 NFKC 与小写后等于 `opp:`——带前导空白、全角冒号（`opp：`）、全角字母、大小写变体都算；命名空间内的串只有在**原串**上整段精确匹配严格 v1 或真实旧写端模板才是 v1／legacy，其余一律拒绝，不得降级为旧串（前导空白、全角冒号、全角字母、大小写各变体都不落在「非 `opp:` 旧串」分支）。② **真实旧写端模板的三个分量都不含空白**：卡版本段正则由 `[^:\n]+` 收紧为 `[^:\s]+`。③ **空串／纯空白在分类处即拒绝**（原只在 `bridge_legacy_to_v1` 处拒绝；桥上的闸保留不动）。非空白的带空白旧串（如两侧带空格的旧可读串）仍原样保留、不规范化。
- **日期勘误（2026-12-03；S1 后续小提交，codex 合并裁决 `docs/reviews/2026-12-03-d129-batch3-codex-ruling.md` Q3；主会话落笔，读数见 `docs/research/s1-dual-end-2026-12-03.md` §9）**【已验证】：识别 `opp:` 命名空间时的前导跳过由「空白」扩为「`str.isspace()` 为真或 Unicode 类别为 `Cc`、`Cf` 的字符」（NUL、BOM、零宽空格、零宽不连字、词连接符、软连字符等），组合标记 `Mn`／`Me` 与串中间的字符不在此列；带这些前缀的串进入严格判定并在原串上被拒，不能靠清洗变成合法 ID；不在命名空间的带格式字符旧串原样保留；空串、纯空白、纯前导控制／格式字符一律拒。`tk-` 版本段保留：唯一已知的新格式是原串 `opp:tk-v1:<64 位小写十六进制>`，未知版本即使拼成真实旧模板的段数、时点和动作也拒；时点须规范化回同一串（零微秒却带 6 位小数节即拒）。共用预期表 63 → 99 条；读入口 `opportunity_from_report` 对带前导控制／格式字符的仿冒串，即使记录带完整 15 字段键也拒绝（原版把 BOM + v1 串读成 `LegacyOpportunity` 并可建桥）。`legacy_opp_template` 的写／读不对称另行登记（只被 `verify_legacy_opp` 内部调用，无生产影响）。生产端 `src/mt5quant/prob/opportunity_id.py` 与研究端 `scripts/research/t236/sparse.py` 的规则与拒因措辞相同。

## 4. `d61.frozen` 按版本白名单【规则（D127 三-1 签准，2026-12-02 codex 裁决）+ 已验证】

12-01 裁决第 2 项：「具体键集由 T236-c 提案、Codex 签。……直接保存 `lower_gross` 仍合法。若同时提供冻结量，两条路径须复得同一个按核规则定向舍入的下界。现有合成例里的 `center/guard` 不能自行升格为正式键集。」D127 已签准四键白名单（签准稿订正 `mean_w` 统计口径、要求真正的 binary64 位等比较、接受生产者经常走的 `lower_gross` 直存）。签准要点：

| 项 | 签准值 |
| --- | --- |
| 版本先核 | `v2a` 分支**先核 `d61.version` 精确等于 `"v2a-k1"`，再分派数值路径**；只存 `lower_gross` 也须核版本（`v2a-k1` 之外的版本拒，即使 `frozen` 为 `null`）。`k1` 绑定现核的 `ln 900`（公式与数值链的 Spec/Quality PASS 绑定固定提交 `0626dd7`）；改核按 K16 另立版本、种子基和独审，`"v2a-k2"` 等名称在另签前一律拒绝；`wald-v1` 走既有显式空块规则，七个 D61 专属字段均为 `null`，照核 `cost_unit`/`cost_source` |
| 必填键（恰四个，无条件键） | `frozen` 非 `null` 时必须是键集**精确等于** `{"center","mean_w","guard","radius"}` 的 JSON 对象；四项均以 R 为单位，全必填，无条件键。签准含义：`center`=核在实际选中层得到的毛收益中心（以导出的 binary64 值记录）；`mean_w`=**目标格全部计划日的等权毛均值**（每个计划日内可见行取毛 R、缺失行取全局支持下端 `a`、按该日全部计划行求均值，再对全部目标格计划日等权平均；回退到父层或动作层也取目标格的 `mean_w`——对读核实际算法一致：`d61_v2a._aggregate` 逐日缺失行计 `a`、按该日全部计划行求均值（`d61_v2a.py:187-188`）、对全部计划日等权平均（`:199`），结果恒取目标格 cell 的 mean_w（`:251`)）；`guard`=核实际导出的、已向下定向舍入的保护下界；`radius`=核对内部高精度半径向上封装所得的 binary64 值，**有目标计划日且支持区间严格递增时须大于零**（核 `d61_v2a.py:242-247`、支持严格递增 `:138`） |
| 类型 | 值只收**有限 binary64 数**。JSON 整数若能**无损**转为有限 binary64（绝对值 ≤ 2**53）可按该数接收；布尔、字符串、`null`、容器、NaN、正负无穷、转换溢出或有损的整数均拒绝。空对象、缺键、多键均拒绝；`created_utc` 只进旁置 manifest（裁决第 2/4 项与规格 §2.3）。参考实现的类型门 `_require_finite_binary64` + radius>0 条件门挂在 `frozen_whitelist_check`/`check_frozen_consistency` 的显式参数 `has_planned_days`/`support_strictly_increasing` 上（缺省 True = 生产常态：模型行要求 `planned_days≥1`、核要求支持区间严格递增；显式关掉即不作半径正性要求——零计划日模型行仍被 `planned_days≥1` 约束在别处拒绝，本次不放宽）。D125 签名变更 grep：`rg -l -F -- 'frozen_whitelist_check' tests/` 与 `rg -l -F -- 'check_frozen_consistency' tests/` 均只列 `tests/test_t236_sparse.py`（在绿跑范围） |
| 复算 | `validate_model_v2` 把已经核过、且与 `estimator.support` 一致的支持契约传给 `_validate_d61`；取 `a = min(bounds[o][0])`——**`a` 取自支持契约，不得在校验器里写死 `−2`**，并按核要求核其可精确表示为有限 binary64（核 `d61_v2a.py:141-144`）。把 `a` 和四键中的 binary64 数按其**精确二进制值**转为有理数，计算 `L = down64(max(a, center − abs(center − mean_w) − radius))`、`G = down64(max(a, mean_w − radius))`；`down64` 只在**各表达式出口执行一次**，取不大于精确结果的最大 binary64（精确有理数 → 一次向下舍入，精确零得 `+0.0`）（参考实现 `recompute_lower_guard_from_frozen`/`_directed_down`） |
| 位等 | `frozen.guard` 必须与 `G` 的 **8 字节**相同；`lower_gross` 也在场时必须与 `L` 的 8 字节相同；可用 `struct.pack(">d", x)` 比较——`+0.0` 与 `−0.0` 数值相等但 8 字节不同，判等必须是位等（差一 ulp、零的符号位不同均拒绝）；已有一条路径合格时也不得忽略随附的坏 `frozen`（参考实现 `check_frozen_consistency` 的 `_bits64` 8 字节比较；父版两处 `!=` 会放行 `−0.0`——D127 S4 已修，测试 `test_frozen_guard_lower_signed_zero_bit_equality`：guard 存 `−0.0`/`lower_gross` 存 `−0.0` 而复算 `+0.0` 均拒、同值 `+0.0` 对照可过、`_directed_down(Fraction(0))` 精确零得 `+0.0`；核位 `d61_v2a.py:187`、`:243`） |
| 三种合法写法 | 外层 `lower_gross`、`frozen` 两个键都保留，以 `null` 表示该路径缺省：**（有，`null`）** 接受核实际返回的有限 `lower`——核版本、层、日数、成本来源及支持范围仍须合法，且 `a ≤ lower_gross ≤ max(b_o)`，**不要求**装载端持有原始计划行、补四键或再跑估计器；**（`null`，有）** 读端核四键及 `guard`、以复得的 `L` 还原毛下界——写端在丢弃实际 `lower` 前，须已把复算的 `L/G` 与本次核返回的 `lower/guard` 逐位核对（只靠包内 `guard` 自洽无法证明省去的 `lower` 就是核采用的值）；**（有，有）** 两条路径全部核对，任一处不符整条记录拒绝。`v2a` 两者皆 `null` 即拒；核没有中心时用 `frozen=null`、`lower_gross=a`；目标格零计划日时核也返回 `a`（`d61_v2a.py:240-247`），但当前模型行要求 `planned_days≥1`，**本次不放宽**该行约束，也不填造中心或半径 |
| 拒绝面 | 额外键、缺失键、非法类型、非有限数、空 dict、白名单外版本全部拒绝（fail-closed） |
| 与「center/guard 不自行升格」的关系 | 现合成例的 `{"center":…, "guard":…}`（`tests/test_prob_model_v2.py:161`）**不**因白名单自动合法：键集从两键变四键、加位等一致性核；核返回的 float 标为诊断值的现状由白名单+位等核收紧 |

测试读数：精确手例 center=mean_w=.75、radius=.25、a=−2.0 → lower=guard=**.5**（binary64 精确可表）位等通过，`nextafter(.5)` 的 `lower_gross` 拒；U2-fix D=400 的九位显示值（meanW=center=.51125、radius=.553270065）复算量级 ≈ −.042020065（|差| ≤ 1e-9），但拿显示值当冻结 `guard` 过不了位等核——印证方案 §3.2「九位值是显示值，不能拿显示小数直接判逐位相等」的警告（测试 `test_frozen_recompute_d400_display_sanity_and_display_rejection`）。带实际核值的读数（2026-12-02 探针取自 main 的核、按文件路径加载、只用合成行、探针用完即删；详见 §11 S5）：400 计划日格核返回 lower=guard=`0x1.2e724f684da45p-7`、center=mean_w=`0x1.2000000000000p-1`（9/16）、radius=`0x1.1b4636c25ec97p-1`；用导出 radius 走四键复算复得 `0x1.2e724f684da40p-7`，与核 lower 实测相差 **5 ulp**——与裁决三-1(c) 手例逐位一致；该格双写被拒，直存路径接受核 lower。1 计划日格两条路径都截在 a=−2.0 且逐位相等（radius=`0x1.6217c472f67bdp+3`）→ 双写被接受、四键路径可用。

## 5. 四层字段与 T237 对齐

四层框架照第六份裁决（round-6）第二部分的共用字段表；逐字段的名字、类型、来源与 consumer 列在 §5.1–§5.4。字段定义与 T237-2 决策适配器的字段现状（main `b742ef1` 的 `decision_v2.py`；`cf061b4` 是 12-02 的 **T237-4 合并提交**，机会层 `Opportunity`/`LabelRecord`/`PricingRecord` 与 trade_key 对齐经该提交及后续修订落到 main）一致；差异点单列 §5.5。

### 5.1 第一层：决策时已知的机会（`model_v2.Opportunity`，冻结 14 项）【读码结论 + 本稿补充】

| 字段 | 类型 | 来源 | consumer |
| --- | --- | --- | --- |
| `opportunity_id` | str，`opp:tk-v1:<64 小写 hex>`（§3 冻结） | 机会构造（白名单放行、进标签流程的触发），产与核同一函数（§3.3） | 标签层/计价层联结键；T237-5 装载重放一致性；T236-d |
| `day_id` | str `YYYY-MM-DD`（触发信号根 UTC 开盘日；核内整数 ordinal 由行生产适配器转，§2.2） | 机会构造 | 计划行/日内聚合（核按全局 day_id）；跨局面动作共用 |
| `signal_bar_open_utc` | str（规范化 Z 串） | 信号根 | 仅机会层携带（`TradeKey` 无落点）；`day_id` 唯一来源 |
| `decision_utc` | str（规范化 Z 串）＝`trade_key.timepoint_utc` | 适配器时点 | 与键字段同一时刻两个名字（构造强制相等） |
| `symbol` / `card_version` | str | 卡 | 适配器键字段同名直对 |
| `trade_key` | `TradeKey` 15 字段可哈希元组 | `decision_v2.trade_key()` | 别名折叠、机会 ID（§3）、标签/计价引用 |
| `situation` / `action` | str 词表 | 策略触发 | D40 查表行、候选行 |
| `target_cell` | dict `{situation, action, features}`（features 值非空 str、禁 `na`） | 查表处 | 模型层 target_cell 对应 |
| `entry_kind` | `market_next_open` ｜ `pending` | 卡/目录 | 适配器键字段；待入场质量走 §5.3 |
| `entry_policy_hash` | str（有效政策哈希） | 卡 | 适配器键字段（裁决①） |
| `planned` | bool | 机会构造（事前） | 计划行登记（P1） |
| `exclusion_reason` | `null` ∪ `{"A0_catalog_excluded"}` | 目录过滤 | 只旁注（裁决第 1 项维持） |

### 5.2 第二层：事后标签与可见性（`model_v2.LabelRecord`，冻结 11 项）【读码结论】

| 字段 | 类型 | 来源 | consumer |
| --- | --- | --- | --- |
| `opportunity_id` | str（§3） | 标签器照录 | 与机会层联结（`link_records` 位等核对） |
| `followup_cutoff_utc` | str（规范化 Z 串） | 随访窗 | 缺失判定 |
| `fill_status` | `filled/confirmed_nofill/unknown` | 标签器（e′） | 未成交质量（§5.3）；确认未成交不得编码成 `time` 或缺失 |
| `fill_time_utc` | str或null（`filled` 必有；其余禁） | 标签器 | **实际成交根 e′ 只进本层**（键与机会层无落点） |
| `fill_visible` / `payoff_visible` | bool（`fill_visible == (status != "unknown")`） | 标签器 | 可见性记账；unknown 时 payoff_visible 必 False |
| `missing_reason` | `null` ∪ `{"purge","followup_incomplete"}` | 标签器 | 缺失语义（分歧点 D-1 见 §5.5） |
| `outcome_if_filled` | `null` ∪ `{"win","loss","time"}`（unknown 时必 null） | 标签器 | 条件结局；确认未成交无费→三收益零、有费据实 |
| `gross_r` / `cost_r` / `net_r` | float或null（成组；未观察完留缺失） | 标签器 | 毛 R 对账（§2.4 S3）；费用只扣一次 |

### 5.3 第三层：机会计价与成本（`model_v2.PricingRecord`，冻结 17 项）【读码结论 + 裁决第 4 项】

| 字段 | 类型 | 来源 | consumer |
| --- | --- | --- | --- |
| `opportunity_id` | str（§3） | 计价侧照录 | 联结键 |
| `p_fill` / `p_nofill` | float或null（成对；各自 ∈[0,1] 非布尔有限；`p_nofill=1−p_fill` 容差 1e-9）——**D127 五已裁：字段层整对可空；正式已定价的待入场候选必填点估计对**（要作为已定价候选发布必须携带点估计对，有估计而漏写是记录错误拒收；确实取不到可保留整对 `null` 的未定价记录、候选记 `A0_pending_unpriced`，不填造 0/1；立即入场记录可整对缺省；条件必填在持有 `Opportunity.entry_kind` 与提供者结果的生产/联结入口执行；这条不代签 T237-6 的产品提供者） | 待入场估计对象（T236-c 签、T236-g 产数） | 未成交质量单列、可与成交对账 |
| `p_fill_lower` | float或null（如有时配 `p_fill`） | 同上 | 两个边际下界的行级旁注来源 |
| `p_win_cond/p_loss_cond/p_time_cond` + `cond_denominator` | 三 float 成组（和 1，容差）+ 正整数分母 | 同上 | 条件三结局与 `p_fill` 对账 |
| `lower_net_uncond` | float或null | 下界提供者 | 适配器**唯一**消费的下界（裁决③；不算乘积） |
| `c_opportunity` | float ≥ 0 | 同上（与下界同一机会分母） | 门上成本（`ActionQuote.c_j` 的待入场取值） |
| `denominator_id` | str（`d61c-days-v1:<16hex>`，D127 三-3 签准） | 本稿 §2.5（`denominator_id_for_days`） | 机会集合 ↔ 成本分母可复算对上 |
| `weighting` | `"row"` ∪ `"day"` | 计价侧 | `weighting=="day"` 时 `cost.per_pair` 必填 `numerator/denominator`（§2.5；裁决第 4 项——`_validate_cost` 尚未收这两个键，§6 清单第 3 项） |
| `n_planned/n_visible/n_missing/n_filled/n_confirmed_nofill` | 五整数成组；`n_planned=n_visible+n_missing`、`n_filled+n_confirmed_nofill≤n_visible` | 计价侧 | 计划/可见/缺失、成交/确认未成交守恒 |

### 5.4 第四层：模型可复算性（`model_v2` 的 `estimator.per_cell[].d40/d61` 与 `cost` 块）【读码结论】

| 字段组 | 内容 | 与 T236-c 的接口 |
| --- | --- | --- |
| D40 | `version, target_cell, selected_layer, planned_days/visible_days（v2a）或 n_rows（wald）, p_win/p_loss/p_time, se_win/se_loss, r_win/r_loss/r_time, cost_unit, cost_source` | `selected_layer` 照核 lookup 语义（§2.4 阈值）；wald 八浮点容差核（裁决第 5 项）；v2a 按计划/可见日数 |
| D61 | `version, selected_layer, n_rows, planned_days, visible_days, lower_gross, frozen, cost_unit, cost_source` | `frozen` 按版本白名单（§4 签准稿）；wald 路径全空显式 null |
| cost | `unit="R", weighting ∈ {row,day}, per_pair{"局面|动作": {c, n, source}}` | `weighting=="day"` 时 per_pair 必填 `numerator/denominator`（§2.5 口径）；`source` 追到点差/滑点/佣金桶的分子分母（K11） |
| support | `estimator.support`（三结局 `[a_o,b_o]` 与来源哈希） | §2.4 的支持契约进模型哈希（S2）；越界即停 |

### 5.5 与 T237-2/cf061b4 的差异点单列

| 编号 | 差异 | 处置 |
| --- | --- | --- |
| D-1 | 行生产侧缺失原因词表 `{purge, end_of_data, followup_incomplete}`（本稿 §1；P3 原文点名 end_of_data）vs 标签层 `model_v2.MISSING_REASONS={purge, followup_incomplete}` | **D127 三-2 已裁**：标签层扩 `end_of_data`（`model_v2.MISSING_REASONS` 改 `("purge","end_of_data","followup_incomplete")`，保持 P3 的区分：观察段尽头 ≠ purge；成交状态未知或已知成交但退出被截尾均可写 `end_of_data`）；生产端落实归主会话（§6 四批表） |
| D-2 | `cf061b4` 是 T237-4 合并提交而非 T237-2 本体（任务书用语）；适配器字段现状以 main `b742ef1` 的 `decision_v2.py`/`model_v2.py` 为准 | 本稿已按 main 现状对齐；无字段级冲突 |
| D-3 | `ActionQuote.pending_marginals` 是适配器侧旁注，计价层没有落点（只有两边际的候选记 `A0_pending_unpriced`） | 保持：适配器永不读它做算术（裁决③）；计价层不加字段 |
| D-4 | 适配器侧 `ny_hour`/`weekday` 是时点元数据，不在四层冻结字段内 | 保持（时点表层，非机会层）；本稿不新增 |
| D-5 | `TradeKey` 结构上没有 `signal_bar_open_utc` 落点（名字分歧②已在 main 冻结：由机会层携带） | 保持；本稿未改键结构 |
| D-6 | 核的 `d61_v2a.PlanRow` 只收 S1/S2×A1/A2×f0/f1/na 且 `day_id` 是非负整数 ordinal | 参考实现照录该生成域；`day_id` 串↔整数的唯一转换归行生产适配器（§2.2、§6 第 4 项） |

## 6. 生产端落点：主会话按 D127 四批落实（D45——本任务未改 `src/`）

D127 四(a)(b)：`src/mt5quant/prob/` 由主会话按 D45 独占写入（T217 钉死五文件逐字节守卫）；每批均执行直接父版行为红测、实现版绿测、未参与实现者的 D62 独立 Spec／Quality 双栏评审、待合入固定提交的分支 CI，再由主会话合入并做集成回归。⑥从第一批起全程生效。T237-5 第二段尚未放行——第一批以审过的提交合入并纳入 T237-5 基线后，主会话才可写 `scripts/live_runner.py::load_live_strategy`（②③④、T236-d/e/g 和 T234 三批均不构成这个开工门）。

| 批次 | 同批交付与验收（D127 四表照录 + 本稿钉死的落点） |
| --- | --- |
| 第一批 **①＋⑤** | 共用规范化、生产、验证、分类与完整键桥。策略真实写端切换，新 `Opportunity` 严格核验，旧报告从正常历史读入口可读，作为一个可独立使用的版本合入。**第一批必须改 `LevelDecisionV2._build_opportunity`**——main `:852-853` 现生成 `opp:{tk.card_version}:{tk.timepoint_utc}:{quote.action}`（本稿 §3.3 钉死的真实旧模板；参考测试用的 `S1/A3/2026-12-01T13Z/XAUUSD` 没有覆盖它）。**首批验收**：用主线旧写法做合成报告，走历史读入口、建桥，再与新策略输出联结（参考实现层同型验收见 §11 S1；旧报告读端按已知旧记录格式识别真实模板、保留原串、有对应字段时原样重建旧串核对；新写入口只收新 ID；`opp:tk-v1:` 坏哈希、尾随换行、大小写变体、未知 `tk` 版本拒绝不降级；旧记录缺完整键仍可展示、跨版联结必须有完整 15 字段；同一旧串绑两个不同完整键拒绝歧义）。采纳 §3 的完整规范化语义：可复用 `trade_key()` 校验和 `artifact._canonical_bytes` 编码，但两者之间必须显式规范化——恰取 15 个具名字段、两时间折 UTC `Z`、数值型 `sl_rule/tp_rule` 做 int→float 并将正负零折为 `0.0`、再做规范 JSON 和 SHA-256；生产与核验调用同一函数；新 `Opportunity.__post_init__` 核全串格式及完整键复算值（现只核非空），标签和计价照录同一 ID，由 `link_records` 核相等。 |
| 第二批 **②** | 按本裁决收紧 `_validate_d61`：版本先核（只存 `lower_gross` 也须核版本）、覆盖直存、仅四键、双写、错版本、位差、无中心和 Wald 空块——§4 签准稿全项（类型面含无损整数、radius>0 条件、8 字节位等、`a` 取自支持契约不写死 −2、`validate_model_v2` 把已核过且与 `estimator.support` 一致的支持契约传进来）。 |
| 第三批 **③** | 日权成本构造、模型校验与计价侧分母对账（§2.5 的 D127 三-3 签准口径：`denominator_id=d61c-days-v1:<16hex>` 全串正则核、`per_pair` 恰收 `c,n,source,numerator,denominator`）；覆盖小数分子、零成本、同日多信号和错误日集合。 |
| 第四批 **④** | 实现合成可验的行生产适配器：白名单放行并进入标签流程的触发事前登记；`day_id` 只取信号根 UTC 开盘日，用 `date.fromisoformat(day_id).toordinal()` 转核内整数，验决策或成交跨日（§2.2）；按 D-1 留缺失（D127 三-2：标签层词表扩 `end_of_data`）；按 S3 对账毛 R，构造真正的 `d61_v2a.PlanRow` 后交 `estimate_v2a`（§2.3）；训练分母不得从 `enter` 记录倒推。真实产品产数仍归 T236-g。 |

本稿首版六项清单按 D127 收进上表：原第 1 项（机会 ID 生产端与读端统一）入第一批、原第 2 项（`_validate_d61` 白名单收紧）入第二批、原第 3 项（日权成本分子分母）入第三批、原第 4 项（行生产适配器）入第四批、原第 5 项（旧报告读端）入第一批；原第 6 项照旧——**钉死文件**：T217 钉死五文件（`level_decision.py`、`tables.py`、`decision.py`、`candidates.py`、`prob_mode.py`）一个字节不动；`decision_v2.py`/`model_v2.py` 不在钉死清单但受 D45——均由主会话独占。**v1 逐位回归是合入门**（D127 四(f)）：四批没有获准改变 v1 信号、冻结模型字节或其身份语义，以原 v1 夹具从真实入口核信号逐位相同、模型字节及 SHA 相同、六维指纹按原算法相符；不要更新 v1 基准来消化差异。

## 7. 验收对照（用例名与读数）

| 验收条 | 用例（`tests/test_t236_sparse.py`） | 读数 |
| --- | --- | --- |
| `N∈{1,2,99,100}×H` 边界 | `test_sparse_conditions_grid_is_exactly_n_times_h`；`test_sparse_planned_days_rejects_non_boundary_values`；`test_hetero_param_rejects_unknown_values`；`test_condition_book_constructs_exactly_n_distinct_planned_days` | 16 条件确定性清单；N∈{0,3,98,101,−1,True} 拒；H∈{"HOM",50,"4",True,None} 拒；N=1/2/99/100 各构造恰 N 个不同计划日 |
| 日期到 ordinal | `test_utc_open_date_and_ordinal_hand_example_from_ruling`；`test_utc_open_date_rejects_naive_and_malformed`；`test_day_id_follows_signal_root_not_later_events` | `2026-12-02T03:00:00+05:00`→`2026-12-01`→`739951`（裁决手例）；naive/越界/宽松格式拒；跨 UTC 日探测 True/False 且 day_id 取信号根日 |
| 事前建计划行+缺失语义 | `test_plan_rows_persist_without_settlement_as_missing`；`test_settlement_without_plan_row_rejected_and_audited`；`test_settlement_validation_and_single_use`；`test_same_day_multiple_signals_share_one_planned_day`；`test_conflicting_feature_same_cell_day_rejected` | 未结算行 (None,None) 不删行（planned=2, visible=0, missing=2）；越界 row_id 抛、审计认出无计划行键且不建行；同日两行一日、A1 格 outcome_counts=(1,0,1)；同格同日异特征拒 |
| 毛 R | `test_gross_r_reconciliation_hand_example`；`test_gross_r_rejects_bad_risk_and_nonfinite`；`test_visible_gross_r_support_boundary_inclusive_stop_no_clip` | (−90−5−5)/100=−1.0R、(−90−10+2)/100=−0.98R；风险 ≤0/非有限拒；支持闭区间端点过、越界停且带原值 |
| 同机会日等权成本 | `test_day_equal_weight_cost_numerator_denominator_hand_example`；`test_day_equal_weight_cost_single_day_and_day_mean`；`test_day_equal_weight_cost_rejects_empty_and_bad_values`；`test_denominator_id_binds_exact_day_set` | numerator=.12R/denominator=2/c=.06R（行权 .055R 被证不同）；单日分母=1；空/负/坏键拒；denominator_id 绑定确切日集合 |
| 机会 ID | `test_opportunity_id_v1_hand_vector`；`test_opportunity_id_normalization_equivalences`；`test_opportunity_id_rejects_incomplete_or_illtyped_fields`；`test_verify_same_function_produces_and_checks`；`test_legacy_readable_string_identified_and_preserved`；`test_malformed_opp_prefixed_strings_rejected`；`test_cross_version_join_requires_complete_key` | §3.2 两组手算向量；等价类同 ID、±0 同键；缺/多/坏类型/naive/词表外拒；同函数核验过/扰动拒；legacy 原样保留；opp: 畸形全拒；字段子集联结拒 |
| `d61.frozen` 白名单 | `test_frozen_whitelist_accepts_v2a_k1_required_keys`；`test_frozen_whitelist_rejects_illegal_entries`；`test_frozen_recompute_exact_hand_vector_bit_equality`；`test_frozen_recompute_d400_display_sanity_and_display_rejection` | v2a-k1 四必填键过；额外/缺失/字符串/bool/dict/NaN/Inf/空/坏版本拒；.75/.75/.25/a=−2→.5 位等、差一 ulp 拒；D=400 显示值量级对、位等门拒 |
| 回退层骑边（稀疏格语义） | `test_expected_layer_boundary_99_vs_100_and_none`；`test_expected_layer_missing_day_drops_cell_to_parent` | 99 个可见计划日→`action`、100 个→`cell`、池可见 0→`none`；缺一日（purge）把 f0 从 100 压到 99 让位父层（f0∪f1=249 可见日 ≥100），f1 格自身 150 可见日仍 `cell` |

## 8. 提交与哈希表

提交清单（分支 `t236c-sparse`；起点 main `b742ef1`）：

| 提交 | 内容 |
| --- | --- |
| `41b348e` | tests/test_t236_sparse.py（32 例）+ docs/reviews/probes/2026-12-02-t236c-parent-red.txt（父版红证据；本机路径换占位写法） |
| `48d9568` | scripts/research/t236/sparse.py（参考实现） |
| 本文档提交 | docs/research/t236-c-interfaces.md（`1a99830`） |
| 回填提交 | 本文档自身行的 blob/字节 SHA-256 回填（自引用不可能在提交前钉住；照 `dfd0a98`「先提交 JSON 再回填自身 SHA」先例，机械提交一次） |
| `3c9909a` | tests/test_t236_sparse.py 追加两例审后红测（规格审 §6 N1：classify 拒尾随空白；N2：建桥拒空串/纯空白旧 ID）；`sparse.py` 未改，供父版红测 |
| 提交 2（本提交） | scripts/research/t236/sparse.py 修 N1/N2（哈希段 `re.fullmatch` 整段精确匹配；建桥旧 ID 侧拒空串/纯空白）+ 本文档随迁（§3.3、§8、§10 审后修正小节）+ docs/reviews/probes/2026-12-02-t236c-n1n2-parent-red.txt（两例父版红证据，路径占位写法）；紧随的机械提交只回填下方哈希表两行「待回填」 |
| D127 定向补件本轮（2026-12-02/03，裁决 `docs/reviews/2026-12-02-t236c-sign-codex-ruling.md`）：||
| `e738035` | [MERGE] main（D127 裁决记录与蓝图 §8 D127 行）并入 t236c-sparse——供定向补件引用裁决原文（含裁决文档与蓝图 D127 行，共 5 文件；main 顶 `974c52c`） |
| `77d06b9` | S1 测试先行：test_t236_sparse.py 追加四例 D127 红测（真实旧模板识别与拒绝面、建桥原样重建核对与联结歧义、裁决四首批验收合成报告、缺完整键可展示不可联结）；sparse.py 未动 |
| S1 实现（本提交） | scripts/research/t236/sparse.py：新增 `LEGACY_OPP_ID_RE`/`parse_legacy_opportunity_id`（真实旧模板整段精确识别，main `level_decision_v2.py:852-853`），`classify_opportunity_id` 真实旧模板判 legacy 原串保留、其余 `opp:` 串拒绝不降级，`bridge_legacy_to_v1` 收三元组做原样重建核对；本文档 §3.3 随迁 + docs/reviews/probes/2026-12-02-t236c-d127-parent-red.txt（S1 节父版红证据，4 failed，路径占位写法） |
| `afd3485` | S2 测试先行：test_t236_sparse.py 追加一例红测（`D61_FROZEN_MEANINGS` 四键签准含义表、mean_w 订正口径钉死、「可见日毛均值」不得再现）；sparse.py 未动 |
| S2 实现（本提交） | scripts/research/t236/sparse.py：新增 `D61_FROZEN_MEANINGS`（四键签准含义，mean_w=目标格全部计划日的等权毛均值——对读核 `d61_v2a._aggregate` 一致）+ 白名单常量注释与复算 docstring 换订正口径；本文档 §4 按裁决重写（版本先核、签准含义含 mean_w 订正、类型规则含无损整数、radius>0、a 取自支持契约、精确有理数+down64、8 字节比较、三种合法写法表、直存路径接受、planned_days≥1 不放宽）+ §5.4/§6 指向改签准稿 + §8 追加；红档 S2 节（afd3485 上 1 failed 断言红，路径占位写法） |
| `379a344` | S3 测试先行：test_t236_sparse.py 追加一例红测（无损整数收/有损整数拒、布尔/字符串/null/容器/NaN/±Inf 拒、radius>0 条件核与显式参数门、a 取自支持契约不写死 −2）；sparse.py 未动 |
| S3 实现（本提交） | scripts/research/t236/sparse.py：新增 `_require_finite_binary64` 类型门（无损整数 |n|≤2**53 才收、布尔/字符串/null/容器/NaN/±Inf/溢出或有损整数拒），`frozen_whitelist_check`/`check_frozen_consistency` 加显式参数 `has_planned_days`/`support_strictly_increasing`（缺省 True）挂 radius>0 条件门；本文档 §4 类型行补参考实现参数与 D125 grep 结果 + §8 追加；红档 S3 节（379a344 上 DID NOT RAISE 行为红、等锁约 450 秒，路径占位写法） |
| `edfc4fd` | S4 测试先行：test_t236_sparse.py 追加一例红测（guard/lower_gross 存 −0.0 复算 +0.0 均拒、同值 +0.0 对照可过、精确零经 down64 得 +0.0）；sparse.py 未动 |
| S4 实现（本提交） | scripts/research/t236/sparse.py：新增 `_bits64`（`struct.pack(">d")` 8 字节表示），`check_frozen_consistency` 两处 `!=` 比较改 8 字节位等——父版会把 `+0.0`/`−0.0` 判成相同，差一 ulp 与零的符号位不同均拒；`_directed_down` 对精确零返回 `+0.0`（用例钉住）；本文档 §4 位等行补实现与用例 + §8 追加；红档 S4 节（edfc4fd 上 DID NOT RAISE 行为红、等锁约 1260 秒，路径占位写法） |
| `d4489da` | S5 测试先行：test_t236_sparse.py 追加三例红测（核实际返回值常量取自临时目录探针——main 的核按文件路径加载、只用合成行；直存函数存在性与版本门、导出 radius 四键复算 5 ulp 双写拒、双截在 a 位等四键可用）；sparse.py 未动 |
| `053186b` | S5 测试笔误修正：clamp 用例两处断言误写 `core["lower"]`（`_core_frozen` 只含四键）改对核值常量断言；首跑红档里该例 KeyError 属测试笔误非行为红，修正后重跑 2 failed + 1 passed（红档如实记两段） |
| S5 实现（本提交） | scripts/research/t236/sparse.py：新增 `validate_direct_lower_gross`（版本先核 v2a-k1 之外拒即使 frozen 为 null、lower_gross 有限 binary64、a ≤ lower_gross ≤ max(b_o) 取自支持契约不写死 −2、返回 (a, max(b_o))）+ 模块 docstring 直存路径与位等句；本文档 §4 测试读数补核实际值、§1/§5.5 D-1 标已裁（扩 `end_of_data`）、§2.5 补 D127 三-3 签准、§5.3 补 p_fill 与 denominator_id 签准、§6 改 D127 四批表（含第一批必须改 `LevelDecisionV2._build_opportunity` 与首批验收、v1 逐位回归合入门）、§9 争议 1–5 标已裁/已签准、新增 §11 定向补件小节（五项落实+用例名+S5 实测读数）+ §8 追加；红档 S5 节（d4489da+053186b 上 2 failed 行为红 + 1 按设计父版绿，路径占位写法） |

哈希表（blob 从 `git rev-parse <提交>:<路径>`、原始字节 SHA-256 从 `git show <提交>:<路径>` 的字节算）：

| 文件 | 提交 | blob（git） | 字节数 | 原始字节 SHA-256 |
| --- | --- | --- | --- | --- |
| `tests/test_t236_sparse.py` | `41b348e` | `0d51d6e3b754d80831eb2595966dfe1bd1ce2b99` | 29,834 | `568c814a9aa78fbb906eeec41e3c67c4e73fb9621f22c3eee843eed7118a3cd0` |
| `scripts/research/t236/sparse.py` | `48d9568` | `fb6fa7e5ae911421f782fe552684269579456f42` | 38,470 | `a190d50c91142798779b80e5669129cede945a08769cc3a8b69aab95e2ac34b6` |
| `docs/research/t236-c-interfaces.md` | `1a99830`（本文档首个提交） | `bdaa2337a1a60c774bf42b9615b39e5efcadf3d5` | 36,171 | `e5e19d663a146ad1a9293eacff1ca423a41344b9fb1cc98c0183e540082791d8` |
| `scripts/research/t236/sparse.py` | 提交 2 | `080e10f14b11dbc12a77121f34205b675a1b5bc7` | 39,015 | `a7ceb356912cf28d21d521854c71cb5710eeb64404ad1ee71bb2839529e7d8e3` |
| `tests/test_t236_sparse.py` | 提交 2 | `a87b2eafeda507c618cd26d265264374ccd59bbe` | 30,965 | `1a04cd9fa7505d5456b561aa57c19f8193cc7d6509edd8200ba773454f81e753` |
| `scripts/research/t236/sparse.py` | `c2f8c43`（D127 定向补件终态） | `846bcc33cf034f98e0288fb31243423d4ef36432` | 52,203 | `75e9df42035c206f3ea8a8162dfffc113a585571dfae71a62a10e6c424437202` |
| `tests/test_t236_sparse.py` | `c2f8c43`（D127 定向补件终态，44 例版） | `eac6c72085aefe2b0c3ba4b041666ca8619453d4` | 50,423 | `c423403a34ab75adbc41ad9013286dd0174d05759e5995a537eb2be8e7f0995b` |
| `docs/research/t236-c-interfaces.md` | `c2f8c43`（D127 定向补件终态；回填提交自身改动后的字节以本提交为准，自引用不回填——同上先例） | `87011cef602ce1cde6b12236b1ea983b0e2654a7` | 62,839 | `84d3b14560c66943138d6a4aca0de7ea3462f476e041f5a710323729af0ac905` |

D127 回填说明：上表新加三行钉的是 `c2f8c43`（S5 实现提交）里三个文件的字节——blob 从 `git rev-parse c2f8c43:<路径>`、原始字节 SHA-256 只从 `git show c2f8c43:<路径>` 的原始字节算；紧随 `c2f8c43` 的机械提交只回填这三行并补「并入 main」行的提交哈希、别无其它改动（照 `dfd0a98`/提交 2 先例）。

回填说明：上一行的哈希钉的是 `1a99830` 里本文档的字节（首个文档提交）；回填提交本身只加这一行说明并更新「待回填」占位，属机械提交（照 `dfd0a98`「先提交 JSON 再回填自身 SHA」先例）。

审后修正回填说明：上表新加两行「待回填」钉的是提交 2 里 `sparse.py` 与 `tests/test_t236_sparse.py` 的字节（blob 从 `git rev-parse 提交2:<路径>`、原始字节 SHA-256 只从 `git show 提交2:<路径>` 的原始字节算）；紧随提交 2 的机械提交只回填这两行占位、别无其它改动（同上先例）。

测试计数与用时（互斥包装前台串行；终态复跑）：父版红——`1 error in 0.72s`（整文件收集失败，`FileNotFoundError`，无等锁）；实现绿——`32 passed in 0.63s`（等锁 225 秒后获锁）；守卫四套件同跑（终态 32 例版）——`81 passed, 3 skipped in 17.37s`（skip = 本机无 ruff 的 T217 三项与 real_terminal_probe 标记项；`MT5_STRICT_DEPS` 下不跳）。D126 AST 近似（stdlib，覆盖函数内导入、`as _` 不豁免、`__future__` 豁免）对两个新 .py：E9/F401/F821/F841 全干净。

## 9. 本稿没有做的事与可能仍有争议

**没有做**：没有改 `src/`、`config/`、蓝图、STATUS、任何既有文件；没有读真实 tick、行情、锁箱、留出段、生产台账；没有连终端、`import MetaTrader5`、联网、`pip install`；没有推送、合并、改 git 配置；T236-b/T234/H 线在制文件与 T217 钉死五文件未触碰。D118 不适用（未触任何 `scripts/live_*.py`、`src/mt5live`、`src/mt5gw` 路径）。

**可能仍有争议**（D127 后逐项标注；仍有争议的只有 §11 列明的增量复核范围）：
1. D-1（缺失原因词表 `end_of_data` 的标签层落点）——**已裁**（D127 三-2）：扩标签层词表，见 §1/§5.5；生产端落实归主会话。
2. §4 白名单——**已签准**（D127 三-1）：键集、位等一致性门（8 字节）、`v2a-k1` 版本命名、`mean_w` 口径订正、无损整数、radius>0、直存路径均为签准稿内容；生产端 `_validate_d61` 归第二批（§6）。
3. 机会 ID 的 `ensure_ascii=False`（非 ASCII 原样 UTF-8）与桥的旧 ID 侧不规范化——**已裁，原样保留足够**（D127 六.1）：桥按旧报告解码所得的原字符串辨认，保留大小写、首尾非空白内容及 Unicode 原形，不做 NFC/NFKC、转写或裁剪；原件字节照存；跨版身份由完整交易键重算，旧串只用于查找该映射。
4. `denominator_id` 命名——**已签准**（D127 三-3）：`d61c-days-v1:<16 位小写十六进制>`，规则见 §2.5。
5. 合成条件不做周末过滤——**已裁**（D127 六.2）：合成验证采用连续 UTC 日历日；N 计不同计划日、每个合成日推进一次全局日序、同一重复内各格共用该日驱动；周末可作为合成计划日，T236-b、T236-c 均不加周一至周五或交易所日历过滤参数；真实产品的开市日、有效 H1 根数和触发资格归真实行生产口径。

## 10. 审后修正（规格审 N1/N2）

独立规格审（`docs/reviews/2026-12-02-t236-c-spec-review.md` §6）列四条非阻断项，其中两条落在参考实现自身，本分支在合入前带父版红测修掉（§3.3 已随迁）：

1. **N1**：`_split_v1` 的哈希段匹配改 `re.fullmatch` **整段精确匹配**——`$` 锚在尾换行前也匹配，父版会把 `opp:tk-v1:<64hex>` + 尾随换行漏判为 `("v1", <带换行哈希段>)`；修后任何尾随字符（换行、回车、空格、制表）都落进既有畸形拒绝分支，`opp:` 前缀大小写变体的既有处置不变。红测 `test_classify_rejects_trailing_whitespace_after_hash`（父版红档 `docs/reviews/probes/2026-12-02-t236c-n1n2-parent-red.txt`）。
2. **N2**：`bridge_legacy_to_v1` 对旧 ID 侧空串/纯空白一律拒绝（与「同一旧 ID 绑两键」同型 ValueError）——空串按文档规则归 legacy，父版会接受 `("", 完整键)` 建桥；非空白的带空白旧串原样保留、不规范化（裁决第 9 项）。红测 `test_bridge_rejects_empty_or_blank_legacy_ids`。

定点测试 32→34 例（两例父版红 → 修后绿）；不改任何函数签名，不动 N3/N4：**N3**（清单①的 `trade_key_to_dict()` + `_canonical_bytes` 捷径不折叠 ±0）归生产端清单第 1 项随生产端落实；**N4**（记录性：`PlanBook` 支持契约允许 `lo == hi`，核 `d61_v2a` 严格 `lo < hi`）归清单第 4 项，生产适配器落核前按核口径。

## 11. 定向补件（D127：合入的是修正版）

codex 裁决 `docs/reviews/2026-12-02-t236c-sign-codex-ruling.md`（D127）裁定 **T236-c 合入的是修正版**——同步参考实现、相关用例和接口文字，增量复核除 N1/N2（§10）外还须覆盖五项。本节逐项列落实与用例（全部按「测试提交 → 父版红 → 实现与文档提交」流程；父版红档 `docs/reviews/probes/2026-12-02-t236c-d127-parent-red.txt`，本机路径占位写法；父版红均为行为红）：

| 项 | 落实 | 用例（`tests/test_t236_sparse.py`） |
| --- | --- | --- |
| S1 真实旧串的识别与桥接 | §3.3：读码钉死真实旧写端模板 `opp:{卡版本}:{时点Z串}:{动作}`（main `level_decision_v2.py:852-853`，全仓 `git grep "opp:" -- src/ scripts/` 唯一写端）；`LEGACY_OPP_ID_RE` 整段 `fullmatch` + 时点 `normalize_z_time` 往返一致 + 卡版本不含 `:` 且不进 `tk-` 命名空间；`classify_opportunity_id` 真实旧模板判 legacy 原串保留（非 ASCII Unicode 原形）、其余一切 `opp:` 串拒绝不降级；`parse_legacy_opportunity_id` 给读端 (卡版本, 时点串, 动作名) 三元组；`bridge_legacy_to_v1` 收三元组做**原样重建核对**（键的 card_version/timepoint_utc 与三元组按规范化 Z 串比较、动作名由调用方显式传、重建串逐字符相同，任一不符即拒）；同一旧串绑两键仍拒 | `test_real_legacy_template_recognized_and_bad_variants_rejected`（22 条拒绝面样例）；`test_legacy_template_bridge_reconstruction_join_and_ambiguity`；`test_synthetic_legacy_report_bridge_and_join_acceptance`（裁决四首批验收：主线旧写法合成报告 → 逐行分类全判 legacy 原串保留 → 带键建桥 → 与新策略输出 v1 ID 联结同一笔交易对上）；`test_legacy_without_full_key_displayable_but_not_joinable` |
| S2 `mean_w` 口径订正 | §4 签准稿重写 + `D61_FROZEN_MEANINGS` 四键签准含义表：mean_w = **目标格全部计划日的等权毛均值**（每计划日内可见行取毛 R、缺失行取全局支持下端 a、按该日全部计划行求均值、再对全部目标格计划日等权平均；回退层也取目标格 mean_w）；对读核实际算法**一致**：`d61_v2a._aggregate` 逐日缺失行计 a、按该日全部计划行求均值（`d61_v2a.py:187-188`）、对全部计划日等权平均（`:199`）、结果恒取目标格 cell 的 mean_w（`:251`）——订正后文字与核相符（不一致才需只报告，此处一致） | `test_frozen_mean_w_definition_is_planned_days_equal_weight_gross` |
| S3 四键的类型与半径拒绝面 | `_require_finite_binary64`：值只收有限 binary64，整数能无损转换（绝对值 ≤ 2**53）才按该数接收，布尔/字符串/null/容器/NaN/±Inf/溢出或有损整数拒；radius>0 条件门挂 `frozen_whitelist_check`/`check_frozen_consistency` 显式参数 `has_planned_days`/`support_strictly_increasing`（缺省 True=生产常态：模型行 `planned_days≥1`、核支持区间严格递增 `d61_v2a.py:138`；核的向上封装半径恒为正 `:242-247`）；`a` 取自支持契约参数、不写死 −2（用例钉 a=−2 与 a=−1.6 复算随 a 变）。D125 签名变更 grep：两个函数名在 `tests/` 均只列 `test_t236_sparse.py` | `test_frozen_value_type_and_radius_surface` |
| S4 D61 的有符号零位等 | `check_frozen_consistency` 两处 `!=` 改 `_bits64`（`struct.pack(">d", x)`）8 字节位等——父版把 `+0.0`/`−0.0` 判成相同；差一 ulp、零的符号位不同均拒；`_directed_down` 精确有理数 → 各出口一次向下舍入、精确零得 `+0.0`（负零只能来自写端，用例钉住）；既有差一 ulp 拒绝用例保留 | `test_frozen_guard_lower_signed_zero_bit_equality` |
| S5 带实际核值的直存回退 | `validate_direct_lower_gross`：版本先核（v2a-k1 之外的版本拒，即使 frozen 为 null）、lower_gross 有限 binary64（类型门同四键）、`a ≤ lower_gross ≤ max(b_o)`，a/max(b_o) 取自支持契约不写死 −2；返回 (a, max(b_o))；不要求持原始计划行、补四键或再跑估计器。核实际值经临时目录探针取自 main 的 `mt5quant.prob.d61_v2a`（按文件路径加载、只用合成行；探针用完即删） | `test_direct_store_path_accepts_core_lower_and_version_gated`；`test_four_key_path_with_core_values_double_write_rejected_5ulp`；`test_both_paths_clamp_at_a_four_key_path_usable` |

**S5 实测读数（如实报告，未凑裁决手例的数）**：目标格 400 个计划日各一行、毛收益均 `9/16 R`、默认支持契约（a=−2、b=4、selected_layer=cell）——核返回 `lower=guard=0x1.2e724f684da45p-7`、`center=mean_w=0x1.2000000000000p-1`（9/16）、`radius=0x1.1b4636c25ec97p-1`（核导出什么取什么）；用导出 radius 走四键复算复得 `0x1.2e724f684da40p-7`，与核 lower **实测相差 5 ulp**——与裁决三-1(c) 手例**逐位一致**（该格应直存核下界）；据此断言**双写被拒**（`check_frozen_consistency` 两条路径不位等即整条 ValueError），直存路径接受核 lower。另加一例：目标格 1 个计划日，两条路径都截在 a=−2.0 且逐位相等（radius=`0x1.6217c472f67bdp+3`）→ **双写被接受、四键路径可用**。

提交序列（并入 main → 各项「测试提交 → 父版红 → 实现与文档提交」→ 全量跑绿 → 哈希回填）：并入 main（§8 表）→ S1 测试 `77d06b9` / 实现 `c88c6d5` → S2 `afd3485` / `1f2a060` → S3 `379a344` / `af65241` → S4 `edfc4fd` / `c82113a` → S5 测试 `d4489da` + 笔误修正 `053186b` / 实现（本提交）。父版红读数：S1 4 failed（classify 拒真实旧模板/建桥解包失败）、S2 1 failed（`assert None is not None`）、S3 DID NOT RAISE（父版接受 2**53+1）、S4 DID NOT RAISE（父版放行 −0.0 guard）、S5 2 failed + 1 passed（直存函数不存在；clamp 用例按设计父版绿——它钉的是必须存续的合格行为；首跑中该用例的 KeyError 属测试笔误，修正提交 `053186b` 后重跑，红档如实记录两段）。定点测试 34→44 例（S1 +4、S2 +1、S3 +1、S4 +1、S5 +3）。

## 12. 2026-12-04 同步上界（codex 合并裁决 Q3 ③）

- **性质**：研究端镜像 `scripts/research/t236/sparse.py::check_frozen_consistency` 的独立研究提交（分支 `t236c-mirror-bound`，自 main `af5b1af`；GLM-5.4／max 执行者，未评审自己的实现——D62 另派）。裁决原文见 `docs/reviews/2026-12-04-d129-batch4-codex-ruling.md` Q3 ③；**本节落笔时「依赖该镜像的双写安全主张」仍挂起**，待独审与主会话合入。
- **参照**：生产端 `src/mt5quant/prob/model_v2.py::_validate_d61`（main `af5b1af` 只读；B-1 修复 `e06573c`）。本次未改 `src/`。
- **标注**：【已验证】本节读数均为在参考实现上经互斥包装前台串行实际跑过的结果；克隆在 `<临时目录>`（占位写法）。

### 12.1 勘误（追加；上文原文保留不改）

**勘误（2026-12-04；codex 合并裁决 Q3 ③）**【已验证】：上文 §11 S3 行的「`a` 取自支持契约参数、不写死 −2（用例钉 a=−2 与 a=−1.6 复算随 a 变）」——「支持契约参数」是修前签名第三参 `support_a`（只收全局下端、没有上端可核），该参数自本提交起不存在，只传下端的旧用法不再受理；`a` 与 `max(b_o)` 改由调用方传入的完整支持契约导出。另：上文 §4 把三种写法的范围核只写在直存一格（「且 `a ≤ lower_gross ≤ max(b_o)`」），§11 S5 实测读数的「`check_frozen_consistency` 两条路径不位等即整条 ValueError」也只点了位等——修前的研究端镜像确实只核位等、不核范围（独审探针 P16／N-4：同一 B-1 双写收 `(3.25, 3.25)`）。自本提交起研究端镜像与生产端 B-1 修复同口径：带四键的两条路径在位等之后另核 `L ≤ max(b_o)`、`G ≤ max(b_o)`，§4「拒绝面」相应另含「复得的 `L` 或 `G` 高于 `max(b_o)`」与「支持契约缺失、形状不符、含非有限数」。§4 其余各句（版本先核、必填键、类型、复算公式、位等、直存范围）不受影响。`docs/reviews/` 下的历史评审记录与探针红档不改写。

### 12.2 改动与签名

| | 签名 |
| --- | --- |
| 修前（main `af5b1af`） | `check_frozen_consistency(version, frozen, support_a, *, lower_gross=None, has_planned_days=True, support_strictly_increasing=True) -> (lower, guard)` |
| 修后（`f64891c`） | `check_frozen_consistency(version, frozen, support, *, lower_gross=None, has_planned_days=True, support_strictly_increasing=True) -> (lower, guard)` |

- **第三参**：由标量全局下端 `support_a` 改为**必填的完整支持契约** `support`——三结局各有 `[下界, 上界]` 的映射。没有缺省值（没有无穷上界），没有可选的上端旁路参数；不保留 `support_a` 参数或兼容别名（按位置传标量 → `ValueError`，关键字 `support_a=` → `TypeError`）。关键字参数集与返回值 `(L, G)` 不变。
- **契约校验**（新增私有 `_support_envelope(support) -> (a, max(b_o))`，数值口径同 `validate_direct_lower_gross`）：须为 Mapping；键集恰为 `{win, loss, time}`；每个结局的界恰为二元序列（元组或 JSON 数组，字符串不算）；两端都是有限 binary64 数（整数须无损转换，`_require_finite_binary64`）；下界 ≤ 上界。`a = min(下界)`、`max(b_o) = max(上界)`。契约缺失（`None`）、形状不符、含非有限数一律 `ValueError`。
- **核验顺序**：白名单核 → 契核准出 `(a, max(b_o))` → `_recompute_v2a_k1(nums, a)`（定向舍入与 `max(a, …)` 截断不变）→ `frozen.guard` 与 `G`、在场的 `lower_gross` 与 `L` 的 8 字节位等（不变）→ **新增**：`L` 高于 `max(b_o)` 即拒，再核 `G` 高于 `max(b_o)` 即拒。`L`、`G` 都取 `max(a, …)` 且出口向下舍入，恒有 `a ≤ L ≤ G`，下端不必再核；既有下端行为（截在 `a`）未删。
- **拒因文案**：`L` 越界——「lower_gross 与按四键复得的毛下界 L (3.25) 高于支持契约最大上端 max(b_o) = 3.0；须落在闭区间 [a, max(b_o)] = [-1.5, 3.0] 内（四键互相自洽不等于落在支持内——越界的自洽值核产不出，一律拒）」，仅四键时不带开头的「lower_gross 与」；`G` 越界——「frozen.guard 与按四键复得的保护下界 G (3.25) 高于支持契约最大上界 max(b_o) = 3.0；须落在闭区间 … 内（…）」。文案不含超出量。
- **未改**：`validate_direct_lower_gross`（契约校验同口径，代码各自一份）、`recompute_lower_guard_from_frozen` 与 `_recompute_v2a_k1`（仍只收 `a` 的纯复算原语，不核位等也不核范围，不是「承诺验证完整冻结记录的入口」）。
- **提交链**（分支 `t236c-mirror-bound`，自 main `af5b1af`）：`bebfe23` 红测（只改 `tests/test_t236_sparse.py`：新增 39 例，既有 6 个用例的 12 处调用迁到新签名）→ `f64891c` 实现（只改 `scripts/research/t236/sparse.py`）→ 说明（本提交，只改本文档）。

### 12.3 直接父红读数（红测提交 `bebfe23`；其 `sparse.py` 即 main `af5b1af` 的 blob `c93a83b8`）

命令：`<venv python> %TEMP%\zc-disk\pytest_one.py tests/test_t236_sparse.py -q -rA --tb=line -p no:cacheprovider`（互斥包装前台串行；未等锁）。读数：**21 failed, 177 passed in 1.50s**（2026-12-04 11:22:20–11:22:23 UTC）。支持契约 `{"win": (0.0, 3.0), "loss": (-1.5, 0.0), "time": (-1.0, 1.0)}`：`a = −1.5`、`max(b_o) = 3.0`。

六种直接父红（`test_upper_bound_rejects_self_consistent_records_above_max_b`；四键自洽、复得值越界；父版按旧用法只传 `a = −1.5` 照收，用例以 `pytest.fail` 报「父版只收 support_a、没有上端可核」）：

| 取值 | 四键 | 复得 (L, G) | 形态 | 父版 |
| --- | --- | --- | --- | --- |
| `L = G = 3.25` | center=mean_w=3.5、guard=3.25、radius=0.25 | (3.25, 3.25) | 双写（`lower_gross=3.25`） | 被收 `(3.25, 3.25)` |
| 同上 | 同上 | 同上 | 仅四键 | 被收 `(3.25, 3.25)` |
| 高一 ulp | center=mean_w=3.2500000000000004、guard=3.0000000000000004、radius=0.25 | (3.0000000000000004, 3.0000000000000004) | 双写 | 被收同值 |
| 同上 | 同上 | 同上 | 仅四键 | 被收同值 |
| 仅 `G = 3.25` | center=3.0、mean_w=3.5、guard=3.25、radius=0.25 | (2.25, 3.25)——`L` 在界内 | 双写（`lower_gross=2.25`） | 被收 `(2.25, 3.25)` |
| 同上 | 同上 | 同上 | 仅四键 | 被收 `(2.25, 3.25)` |

其余 15 项失败：

- 行为红 4 项：`test_check_frozen_consistency_rejects_missing_or_bad_support_contract` 的三条按位置只传标量（`old-positional-scalar-a`、`old-positional-scalar-default-a`、`scalar-b-is-not-a-contract`）DID NOT RAISE——父版受理只传下端的旧用法；`test_check_frozen_consistency_signature_takes_required_full_contract`（`At index 2 diff: 'support_a' != 'support'`）。
- 迁移红 11 项（父版没有契约参数，传映射即 `support_a 须为有限数`，拒因与修后不同）：`test_frozen_recompute_exact_hand_vector_bit_equality`、`test_frozen_guard_lower_signed_zero_bit_equality`、`test_both_paths_clamp_at_a_four_key_path_usable`、`test_upper_bound_exact_equality_accepted_in_three_forms`、`test_upper_bound_edge_neighbors_only_g_at_bound_and_one_ulp_below`、`test_check_frozen_consistency_derives_a_and_b_max_from_contract`、`test_bit_equality_is_checked_before_upper_bound`、`test_real_core_export_inside_bound_passes_in_all_three_forms[1-action／99-action／400-cell]`、`test_real_core_export_one_ulp_off_rejected_by_bit_equality_not_bound`。

父版绿 177 项：按设计父版绿的新用例 21 项——契约拒绝面 20 条（父版把映射当 `support_a` 拒于类型门，拒因与修后不同）与 `test_direct_store_and_four_key_paths_agree_on_upper_bound`（直存门未改）；迁移的既有用例 3 项因同一句「`support_a` 须为有限数」而过（`test_frozen_value_type_and_radius_surface`、`test_frozen_recompute_d400_display_sanity_and_display_rejection`、`test_four_key_path_with_core_values_double_write_rejected_5ulp`，不构成父版行为证据）；其余 153 项与本次无关的既有用例照过。

### 12.4 修后读数（逐文件、互斥包装前台串行）

| 文件 | 读数 | 时刻（UTC）／等锁 |
| --- | --- | --- |
| `tests/test_t236_sparse.py`（实现提交 `f64891c`） | **198 passed in 1.41s**，0 失败、0 跳过 | 11:24:14–11:24:17／未等锁 |
| `tests/test_repo_hygiene.py`（说明提交前的工作树） | **11 passed in 10.34s**，0 失败、0 跳过 | 11:27:10–11:27:22／未等锁 |
| `tests/test_t217_static_gate.py`（说明提交前的工作树） | **32 passed, 3 skipped in 16.31s**，0 失败（3 跳 = 本机无 ruff 的三项） | 11:28:00–11:28:18／未等锁 |

后两行取自说明提交前的工作树（除本表这两行读数外，与说明提交同内容）；D125 没有列出其他引用文件，故逐文件跑全的就是这三个文件。

修后逐类：六种直接父红全部转拒，拒因点名「最大上端」与越界者（`L` 或 `frozen.guard`／`G`），双写的 `L` 例另点名 `lower_gross`、仅四键不提，且都不提「位等」；上端恰等（`L = G = 3.0`）的双写、仅四键、直存三形态都收；仅 `G` 恰在上端（`L = 2.5`）两种带四键形态收；低一 ulp（2.9999999999999996）收；契约缺失／形状不符／含非有限数 23 例在仅四键与双写形态下都 `ValueError`；签名参数恰为 `version／frozen／support／lower_gross／has_planned_days／support_strictly_increasing`、`support` 必填；`a` 取下端最小值（−1.6，不写死 −2）、`max(b_o)` 取上端最大值、JSON 形态照收；既不自洽又越界的记录仍按位等拒（位等先于上界）。

核的真实合法导出（直接调用隔离核 `mt5quant.prob.d61_v2a`：按文件路径加载、只用合成行——n 个计划日各一行、结局按 win/loss/time 轮转、毛收益 1.0／−1.0／0.1、支持契约同上；数值取自临时目录探针，与用例同一输入）：

| n | 选中层 | 核 lower = guard | 四键复得 | 修后 |
| --- | --- | --- | --- | --- |
| 1 | action | −1.5（截在 a） | 位等 | 仅四键、双写、直存三形态都收 |
| 99 | action | −0.8007526720827122 | 位等 | 三形态都收 |
| 400 | cell | −0.37920254842770473 | 位等 | 三形态都收 |
| 100 | cell | −0.7869050968554094 | −0.7869050968554095（差一 ulp） | 双写与仅四键仍按**位等**拒（值在界内，拒因不提上界）；直存照过 |

既有用例迁移后语义不变：`DEFAULT_SUPPORT`（a=−2、max(b_o)=4）下原接受／拒绝逐一保持——S5 的 5 ulp 格双写与仅四键仍拒、1 计划日格双写仍收、直存路径接受核 lower。

### 12.5 D125 清单（签名变更；于实现提交 `f64891c` 的树上检索）

- `rg -l -F -- 'check_frozen_consistency' tests/` → **只列 `tests/test_t236_sparse.py`**。别名与替身补查：`rg -n -F -e 'check_frozen' -e 'frozen_consistency' -e 'frozen_check' tests/` 在该文件之外只命中无关的同前缀名字（`check_frozen_lineage`、`check_frozen_spec`、`check_frozen_config`、`_candidate_frozen_check`，分属 `tests/test_iterate_dual_lineage.py`、`tests/test_iterate_official.py`、`tests/test_preflight_integrity.py`、`tests/test_prob_p1_cli.py`、`tests/test_rehearse.py`）；`tests/` 里加载 `scripts/research/t236/sparse.py` 的只有该文件，没有 `monkeypatch` 式替身；其余提到该模块的 `tests/opp_id_vectors.py`、`tests/test_prob_opportunity_id.py`、`tests/fixtures/opp_id_classify_vectors.json` 只涉机会 ID 向量。故逐文件跑全的引用文件只有 `tests/test_t236_sparse.py`（读数见 12.4）。
- `rg -n -F -- 'check_frozen_consistency' scripts/ src/ docs/` → 调用点只有定义本身（`scripts/research/t236/sparse.py`：`af5b1af` 在第 982 行、修后在第 1020 行）；`scripts/` 与 `src/` 没有其他调用点。文档提及：`docs/STATUS.md:3`、`docs/ops/phase-f-log.md:3125`、`docs/research/d127-b2-bound-2026-12-03.md:54、70`、本文档 `:134、136、256、258、312、313、316`、`docs/reviews/2026-12-02-t236-c-spec-review.md:163、164`、`docs/reviews/2026-12-03-d127-b2-bound-review-glm54.md:144、188`、`docs/reviews/2026-12-04-d129-batch4-codex-ruling.md:58`、`docs/reviews/probes/2026-12-02-t236c-d127-parent-red.txt:141`。描述旧签名的句子以 12.1 的追加勘误更正；历史评审记录不改写。

### 12.6 未做与自报

**未做**：没有改 `src/`、`config/gates.toml`、T217 钉死文件、锁箱与留出数据、真实 tick／市场数据；没有改 `validate_direct_lower_gross`、`recompute_lower_guard_from_frozen`、`_recompute_v2a_k1`；没有做变异表或自审（D62 另派）；没有合并、没有改写历史评审记录；没有更新 `docs/STATUS.md` 与 `docs/ops/phase-f-log.md` 里的提及。

**自报**：

1. 分支基于任务书点名的 main `af5b1af`；开工核对时 main 已前移到 `f574c73`（仅文档合并，第一父 `af5b1af`），经主会话确认不改基，合入由主会话用合并提交处理。
2. 父红取证块：`test_upper_bound_rejects_self_consistent_records_above_max_b` 保留一段只在被测入口仍带 `support_a` 参数（父版签名）时才执行的旧用法调用（按位置只传 `a = −1.5`），用来取得「父版照收」的直接父红；修后签名下不可达，`scripts/` 里没有旧用法。
3. `_support_envelope` 比直存门多一条显式的「界恰为二元序列」形状检查（直存门对不可解包的界抛解包错误）；数值口径相同。两处代码各自一份，未为去重而改直存门。
4. 真实核导出的正例依赖具体格：n=1、99、400 四键复得与核位等，n=100 差一 ulp（S5 同型）；核若变更（K16），用例的前置断言会失效。
5. 拒因文案不含超出量（生产端另行钉「超出 0.25」等）；镜像只点名越界值、最大上界与闭区间。

### 12.7 裁决登记（2026-12-04，codex 第五批 Q2，`docs/reviews/2026-12-04-d129-batch5-codex-ruling.md`）

维持 main `c170196` 的签收：对合法支持契约，`check_frozen_consistency` 的双写位等与 `L`、`G` 上界核验可以作为下游依据（33 条定点向量 32 条同判，实际核导出的 1,486 次比较全部同判）。原始输入的接受范围按下列登记：

- **有损整数上端**：`2**53+3` 在研究端契约门拒绝，生产端按已签 Q3 ⑤ 舍入为 `2**53+4` 后核闭区间——镜像保持更严；可无损表示整数的双端正例保留。将来若统一原始 JSON 整数语义，另评存量模型、直存、仅四键和双写三入口。
- **界的形状与严格递增**：另立一个研究端小提交，同时覆盖冻结门和已签直存门（两门共用一份契约校验；每个结局只收长度为 2 的 `list`／`tuple`，逐结局要求 `lo < hi`；结果值仍核闭区间 `[a, max(b_o)]`，合法结果恰等上端应收）。改到已签直存门须有固定 SHA 的独立 D62、D125 引用文件回归和分支 CI。
- **父红取证块**：现版保留——它保存六例在旧签名下真正照收的证据；以后清理时先把父提交、旧调用、六例实得值和红测落点固化到父红档，再删条件块。
- **校验重复与拒因**：去重并入上条小提交；同次补一条能检出闭区间端点颠倒的消息断言，并核 `L` 与仅 `G` 越界的字段点名。镜像已有越界值、上端和区间，超出量只登记、不新增格式化计算。文档串订正（`frozen` 必填、直存另有入口、纯复算函数只返回复算值）随该小提交。

### 12.8 界的形状与严格递增（codex 第五批 Q2 (ii)(iv)）

- **性质**：研究端小提交（分支 `t236c-contract-shape`，自 main `2181dc9`；GLM-5.4／max 执行者，未评审自己的实现——D62 另派、固定 SHA）。裁决原文见 `docs/reviews/2026-12-04-d129-batch5-codex-ruling.md` Q2 (ii)(iv)。**本提交改到已签的直存门** `validate_direct_lower_gross`：合入前须有待合入固定 SHA 的独立 D62、D125 引用文件回归与分支 CI——D62 另派，分支 CI 归主会话（本节落笔时未做）；D125 引用文件回归的读数见下（实现提交 `c494c3d`）。
- **参照**：生产端 `src/mt5quant/prob/plan_rows.py::_validated_support`（只收 `tuple`／`list` 二元组、端点无损有限 binary64、严格 `lo < hi`），只读；本次未改 `src/`。
- **标注**：【已验证】本节的 pytest 读数均为经互斥包装前台串行实际跑过的结果；探针读数（不经 pytest 的直接调用）另注。克隆在 `<临时目录>`（占位写法）。

#### 勘误（追加；上文原文保留不改）

**勘误（2026-12-04；codex 第五批 Q2 (ii)(iv)）**【已验证】：上文 §12.2「契约校验」行的「每个结局的界恰为二元序列（元组或 JSON 数组，字符串不算）」「下界 ≤ 上界」、同节「未改」行的「`validate_direct_lower_gross`（契约校验同口径，代码各自一份）」、§12.6 自报第 3 条（`_support_envelope` 比直存门多一条形状检查、两处代码各自一份）——自本提交起不再成立：契约校验只有一份 `_validated_support_contract`，两门都走它；界的形状收紧为只收长度为 2 的 `list`／`tuple`，逐结局要求下端 < 上端。§12.2 的两条越界拒因文案（「须落在闭区间 … 内」）、§12.3 的父红取证块与 §12.7 的裁决登记不受影响。

#### 改动与签名

| 函数 | 修前（main `2181dc9`） | 修后（`c494c3d`） |
| --- | --- | --- |
| `_validated_support_contract`（新增私有） | 不存在（两门各写一份） | `_validated_support_contract(support) -> dict[str, tuple[float, float]]`：只核契约本身，返回归一为 float 的 `{结局: (下端, 上端)}` |
| `_support_envelope` | 自带契约循环（二元 `Sequence`、下端 ≤ 上端） | `_support_envelope(support) -> tuple[float, float]`（签名不变）：调用共用校验，只导出 `(a, max(b_o))` |
| `check_frozen_consistency`（冻结门） | 契约校验在 `_support_envelope` 里（见上一行） | 签名、核验顺序、拒因文案都不变；经 `_support_envelope` 走共用校验 |
| `validate_direct_lower_gross`（直存门） | 自带契约循环（靠解包取两端） | 签名不变：删去自带的契约循环，改调 `_support_envelope(support)`；版本先核、`lower_gross` 类型门、闭区间核与返回值不变 |

- **共用校验的受理范围**（两门逐字相同）：契约须为 Mapping；键集恰为 `('win', 'loss', 'time')`；每个结局的界**只收 `list`／`tuple` 且长度为 2**——`bytes`、`bytearray`、`memoryview`、字符串、集合与其它序列（`range`、`array`、`deque` 等）一律拒；两端经 `_require_finite_binary64`（非布尔整数绝对值 ≤ 2**53 按该数收、有限 float 收；布尔、NaN、±Inf、有损整数、字符串、`Decimal`、`Fraction`、`None` 拒）；逐结局下端 < 上端（退化界、反向界都拒）。
- **拒因文案**（两门逐字相同，都点名结局）：非 Mapping——「支持契约须为三结局各有 [下端, 上端] 的映射（入口收完整契约，不只收全局下端 a），收到 float 3.0」；键集——「支持契约须恰好覆盖 ('win', 'loss', 'time')，收到 […]」（不变）；形状——「support['win'] 须为长度为 2 的 list 或 tuple（[下端, 上端]），收到 bytes b'03'」，`list`／`tuple` 错长时写「收到长度 1 的 tuple (3.0,)」；端点——沿用 `_require_finite_binary64` 的文案；顺序——「support['win'] 须严格递增（下端 < 上端），收到 (3.0, 3.0)」。
- **行为不变的部分**：结果值仍核闭区间 `[a, max(b_o)]`，上端恰等照收（双写／仅四键／直存三形态的正例保留，另加四种合法形状下的同一断言）；两门的签名、核验顺序、越界拒因文案都不变；§12.3 的父红取证块原样保留；既有 198 例无一需要迁移（它们用到的契约全是严格递增的 `list`／`tuple`）。
- **文档串订正清单**（(iv)，只改说明文字）：① 模块说明补「带四键的入口 `frozen` 必填——只存 `lower_gross` 的直存另有入口 `validate_direct_lower_gross`」「`recompute_lower_guard_from_frozen` 是纯复算函数、只返回复算值」「支持契约两门共用一份校验」；② `check_frozen_consistency`：「`lower_gross` 与 `frozen` 至少核其一」改为「`frozen`（四键）必填……`lower_gross` 可选（双写）」，「完整、已校验的支持契约」改为「完整支持契约（本入口自己校验……）」，拒绝面补「退化或反向」；③ `recompute_lower_guard_from_frozen`：补「纯复算函数：只返回复算值 `(L, G)`——不核位等、不核支持上界或闭区间，也不是承诺验证完整冻结记录的入口」；④ `_recompute_v2a_k1`：补 docstring「纯复算原语……只返回复算值」；⑤ `_support_envelope` 与 `validate_direct_lower_gross`：说明改为引用共用校验。
- **提交链**（分支 `t236c-contract-shape`，自 main `2181dc9`）：`e6da101` 红测（只改 `tests/test_t236_sparse.py`，新增 153 例；blob `5daad95f`）→ `c494c3d` 实现（只改 `scripts/research/t236/sparse.py`；blob `48f3728b`；父版 blob `5d978070`）→ 说明（本提交，只改本文档）。

#### 两门的对照表（`win` 的界；其余两结局合法）

| `win` 的界 | 冻结门 修前 | 直存门 修前 | 修后（两门相同） |
| --- | --- | --- | --- |
| `b"03"` | 拒（形状门，点名结局） | **照收**：解包成 48、51，`max(b_o)` 成了 51.0 | 拒（形状门） |
| `bytearray(b"03")` | **照收**：是 `Sequence`，当成 `(48.0, 51.0)` | **照收** | 拒 |
| `memoryview(b"03")` | **照收** | **照收** | 拒 |
| 退化界 `(3.0, 3.0)`／`[3.0, 3.0]`／`(-0.0, 0.0)` | **照收** | **照收** | 拒（须严格递增） |
| 反向界 `(3.0, 0.0)`／`[3.0, 0.0]` | 拒（「下端须 ≤ 上端」） | 拒（同左） | 拒（「须严格递增」） |
| 错长 `(3.0,)`／`[3.0]` | 拒（形状门） | **漏出**解包 `ValueError`（不点名结局） | 拒（形状门，写明长度 1） |
| 错长 `(0.0, 1.0, 3.0)`／`[…]` | 拒（形状门） | **漏出**解包 `ValueError` | 拒（写明长度 3） |
| 合法列表 `[0.0, 3.0]` | 收 `(0.5, 0.5)` | 收 `(-1.5, 3.0)` | 收，返回值不变 |
| 合法元组 `(0.0, 3.0)` | 收 | 收 | 收 |
| 字符串 `"03"` | 拒（形状门） | 拒（端点类型门：解包成 `'0'`、`'3'`） | 拒（形状门） |
| 集合 `{0.0, 3.0}`／`frozenset` | 拒（不是 `Sequence`） | **照收**（解包顺序无保证） | 拒 |
| `range(0, 2)`／`array('d', …)`／`deque(…)` | **照收**（是 `Sequence`） | **照收** | 拒 |
| 不可迭代 `3.0`／`None` | 拒（形状门） | **漏出** `TypeError` | 拒 |
| 端点 bool／NaN／±Inf／有损整数／字符串／`Decimal`／`Fraction`／`None` | 拒（端点门） | 拒（端点门） | 拒（文案不变） |
| 无损整数端点（含上端 `2**53`） | 收 | 收 | 收 |

#### 直接父红读数（红测提交 `e6da101`；其 `sparse.py` 即 main `2181dc9` 的 blob `5d978070`）

命令：`<venv python> %TEMP%\zc-disk\pytest_one.py tests/test_t236_sparse.py -q -rA --tb=line -p no:cacheprovider`（互斥包装前台串行）。读数：**72 failed, 279 passed in 2.01s**（2026-12-04 14:37:21–14:37:25 UTC；等锁 385 秒）。

裁决点名的九类，逐条（行为用例 `test_support_contract_shape_behaves_the_same_in_both_gates`；坏契约须受控 `ValueError` 且点名结局，合法须照收）：

| 类别 | 冻结门（父版） | 直存门（父版） |
| --- | --- | --- |
| `b"03"` | 绿（父版已拒，文案点名结局） | **红**：照收 |
| `bytearray(b"03")` | **红**：照收 | **红**：照收 |
| `memoryview(b"03")` | **红**：照收 | **红**：照收 |
| 退化界（元组／列表） | **红**：照收 | **红**：照收 |
| 反向界（元组／列表） | 绿（父版已拒） | 绿（父版已拒） |
| 错长 1（元组／列表） | 绿（父版已拒） | **红**：漏出解包 `ValueError` |
| 错长 3（元组／列表） | 绿（父版已拒） | **红**：漏出解包 `ValueError` |
| 合法列表／元组 | 绿 | 绿 |

行为用例合计 74 例（37 × 两门）：**27 红／47 绿**。27 红 = 照收 19（冻结门 8：`bytearray`、`memoryview`、退化界 ×3、`range`、`array`、`deque`；直存门 11：`bytes`、`bytearray`、`memoryview`、退化界 ×3、集合、`frozenset`、`range`、`array`、`deque`）+ 漏异常 8（直存门：错长与空序列 6 例漏出解包 `ValueError`、`3.0` 与 `None` 2 例漏出 `TypeError`）。47 绿 = 父版已拒且点名结局的 17 例（冻结门 14：`bytes`、反向界 ×2、错长与空序列 ×6、字符串、集合、`frozenset`、不可迭代 ×2；直存门 3：反向界 ×2、字符串）+ 两门各 10 例端点（20）+ 两门各 5 例合法正例（10）。

其余失败 45 项：

- 拒因文案用例 `test_support_contract_rejection_names_outcome_and_what_was_received` 44 红／20 绿（32 × 两门）。44 红 = 上面 19 例照收的同一批 + 文案红 25（父版已拒，但文案不满足新断言：冻结门 14——`bytes`、反向界 ×2、错长 ×4、字符串、集合、`frozenset`、空序列 ×2、不可迭代 ×2 写的是「二元序列」或「下端须 ≤ 上端」；直存门 11——反向界 ×2、错长 ×4、字符串、空序列 ×2、不可迭代 ×2 是解包错误、`TypeError` 或端点门文案）。20 绿 = 两门的 10 例端点（`_require_finite_binary64` 的文案未改）。
- 存在性红 1：`test_both_gates_route_through_one_shared_contract_validator`（父版没有 `_validated_support_contract`）。

父版绿 279 项 = 行为用例 47 绿与文案用例 20 绿（见上）+ (iv) 的 10 例消息断言（闭区间次序 6 + 3、换契约 1——父版文案本来就对，按设计绿；检出力见下面的变异探针）+ 四种合法形状 4 例 + 与本次无关或契约本就合法的既有 198 例。

#### 修后读数（实现提交 `c494c3d`；逐文件、互斥包装前台串行）

| 文件 | 读数 | 时刻（UTC）／等锁 |
| --- | --- | --- |
| `tests/test_t236_sparse.py` | **351 passed in 1.62s**，0 失败、0 跳过 | 14:44:11–14:44:14／未等锁 |
| `tests/test_prob_opportunity_id.py` | **166 passed in 0.96s** | 14:47:30–14:47:32／未等锁 |
| `tests/test_t236_generator.py` | **34 passed in 2.60s** | 14:47:40–14:47:44／未等锁 |
| `tests/test_repo_hygiene.py` | **11 passed in 10.60s** | 14:48:03–14:48:15／未等锁 |
| `tests/test_t217_static_gate.py` | **32 passed, 3 skipped in 15.77s**（3 跳 = 本机无 ruff 的三项） | 14:48:34–14:48:51／未等锁 |
| `tests/test_repo_hygiene.py`（说明提交前的工作树，含本文档改动） | **11 passed in 10.86s** | 14:57:26–14:57:38／未等锁 |
| `tests/test_t217_static_gate.py`（同上） | **32 passed, 3 skipped in 17.25s** | 14:57:48–14:58:07／未等锁 |

末两行取自说明提交前的工作树（除写入这两行读数外，与说明提交同内容）。

修后逐类：行为 74 例全绿（两门对同一份 37 例契约表的受理一致：5 例合法形状照收并返回同一包络，32 例坏契约都拒）；文案 64 例全绿；(iv) 10 例与合法形状 4 例绿；既有 198 例绿。另用一份只读探针（临时目录、直接调用两门、不经 pytest）在修前与修后各跑 48 份契约（含坏在别的结局、整份契约缺失或键集不对的）：修前冻结门收 14／拒 34、直存门收 18／拒 30；修后两门都是收 4／拒 44，收的只有 `legal-tuple`／`legal-list`／`legal-json-ints`／`ep-big-int-2-53` 四份。

#### (iv) 的断言与检出力（变异探针）

新增断言 `_assert_interval_lower_end_first(message, a, b_max)`：要求 `a < b_max` 且拒因含 `[{a!r}, {b_max!r}]`——两端取测试侧独立算出的值（`a = min(下端)`、`max(b_o) = max(上端)`，不经被测模块）。用到它的用例：`test_upper_bound_rejection_names_the_field_and_writes_interval_in_order`（`_UPPER_RED` 三种 × 双写／仅四键：闭区间次序、`max(b_o)`、字段点名——双写的 `L` 越界点名 `lower_gross`、仅四键不点名、仅 `G` 越界点名 `frozen.guard` 且不提 `lower_gross` 与 `L`）、`test_direct_gate_rejection_names_lower_gross_and_writes_interval_in_order`（直存门高于上端 0.25、高一 ulp、低于下端三例）、`test_rejection_interval_follows_the_callers_contract`（换一份契约，两门的区间随之变）。

在 `c494c3d` 的工作树上逐支临时变异、跑完 `git checkout` 还原（树已核净）；选择式 `-k "interval_in_order or interval_follows or self_consistent_records_above_max_b"`，共 16 例：

| 变异 | 临时改动 | 读数 |
| --- | --- | --- |
| M1 | 冻结门 `inside` 写成 `[max(b_o), a]`（端点颠倒） | **7 败 9 过**：新用例 6 例全红、换契约 1 例红；直存门 3 例与既有 `test_upper_bound_rejects_self_consistent_records_above_max_b` 6 例照绿——既有用例不核区间次序，颠倒只有新断言能检出（14:45:12–14:45:13，未等锁） |
| M2 | 直存门「越出支持契约范围 [max(b_o), a]」 | **4 败 12 过**：直存门 3 例全红、换契约 1 例红（14:45:29–14:45:31，等锁 15 秒） |
| M3＋M4 | 双写 `L` 文案去掉「lower_gross 与」；`G` 文案去掉「frozen.guard 与」 | **9 败 7 过**：既有用例 4 例与新用例同 4 例（双写 `L` ×2、仅 `G` ×2）红、换契约 1 例红；仅四键 `L` ×2 照绿（14:45:32–14:45:33，未等锁） |
| M5 | 仅四键 `L` 文案也写「lower_gross 与」 | **5 败 11 过**：既有用例 2 例与新用例 2 例（仅四键 `L` ×2）红、换契约 1 例红（14:45:34–14:45:36，未等锁） |

#### 超出量登记（只登记；文案不含超出量，不新增格式化计算）

| 用例 | 越界者 | 值 | 界 | 超出量 |
| --- | --- | --- | --- | --- |
| `L = G = 3.25` | `L`（先核）、`G` | 3.25 | `max(b_o) = 3.0` | 0.25 |
| 高一 ulp | `L`、`G` | 3.0000000000000004 | 3.0 | 2**-51（4.44e-16） |
| 仅 `G` | `G` | 3.25 | 3.0 | 0.25（`L = 2.25` 在界内） |
| 直存高于上端 | `lower_gross` | 3.25 | 3.0 | 0.25 |
| 直存高一 ulp | `lower_gross` | 3.0000000000000004 | 3.0 | 2**-51 |
| 直存低于下端 | `lower_gross` | −1.75 | `a = −1.5` | 低于下端 0.25 |
| 换契约 `[−1.75, 2.5]` | `L = G = 2.75` | 2.75 | 2.5 | 0.25；直存 3.0 超出 0.5 |

镜像的拒因只写越界值、最大上端与闭区间（生产端另算超出量），本提交没有给它加格式化计算。

#### D125 清单（于实现提交 `c494c3d` 的树上检索）

| 函数 | 直接引用文件（`rg -l -F -- '<函数名>' tests/`） | 间接或同名命中及理由 | 实际跑过的全文件 |
| --- | --- | --- | --- |
| `_validated_support_contract`（新增） | `tests/test_t236_sparse.py` | 无其它文件；本文件一处 `monkeypatch.setattr(sp, "_validated_support_contract", spy)`——路由用例，spy 包住真函数后原样转调，不替换行为 | `tests/test_t236_sparse.py`（351 过） |
| `_support_envelope`（签名不变，改调共用校验） | `tests/test_t236_sparse.py` | 记号 `support_envelope` 在 `tests/` 无其它文件 | 同上 |
| `validate_direct_lower_gross`（签名不变，调用方式变：改经 `_support_envelope`） | `tests/test_t236_sparse.py` | 记号 `direct_lower_gross` 无其它文件；`lower_gross` 的其它命中 `tests/test_prob_d61_whitelist.py`、`tests/test_prob_model_v2.py` 是生产端 `d61` 块的字段名，不引用研究镜像 | 同上 |
| `check_frozen_consistency`（签名与调用方式不变，只订正 docstring） | `tests/test_t236_sparse.py` | 记号 `frozen_consistency` 无其它文件（§12.5 的同前缀名字结论不变） | 同上 |
| `recompute_lower_guard_from_frozen`、`_recompute_v2a_k1`（只加 docstring） | `tests/test_t236_sparse.py` | 记号 `recompute_lower` 无其它文件 | 同上 |
| `_require_finite_binary64`（未改；共用校验新调用它） | 无（`rg` 空输出） | —— | 由第一行的文件覆盖 |

- **加载方式**：`tests/` 里按路径加载 `scripts/research/t236/sparse.py` 的只有 `tests/test_t236_sparse.py`（`spec_from_file_location("t236c_sparse", …)`，别名 `sp`）；记号 `t236c_sparse` 无其它文件。提到该路径的另三处（`tests/opp_id_vectors.py`、`tests/test_prob_opportunity_id.py`、`tests/fixtures/opp_id_classify_vectors.json`）只涉机会 ID 预期表。
- **与任务书的一处出入**：任务书说 `tests/test_prob_opportunity_id.py`「按路径加载同一份 `sparse.py`」——现版该文件只在注释里提到它（第 4、188 行），导入的是生产端 `opportunity_id` 与共用预期表；照跑全文件（166 过）。
- **任务书点名的另三文件**：`tests/test_t236_generator.py` 导入 `scripts.research.t236.generator`，`generator.py` 不引用 `sparse.py`；`tests/test_repo_hygiene.py` 与 `tests/test_t217_static_gate.py` 是守卫（卫生扫描、钉死文件）。四个文件都照跑全文件，读数见上表。
- **`scripts/`、`src/`**：调用点只有 `sparse.py` 自己（`_validated_support_contract(` 在第 1045 行的 `_support_envelope` 里；`_support_envelope(` 在第 1079 行的 `check_frozen_consistency` 与第 1139 行的 `validate_direct_lower_gross` 里）。

#### 未做与自报

**未做**：没有改 `src/`、`config/gates.toml`、T217 钉死文件、锁箱与留出数据；没有改 `PlanBook`／`check_support` 的契约口径（它们不是本裁决的两门；§10 的 N4 记录项原样留存）；没有做自审（D62 另派）；没有跑分支 CI（克隆的 origin 是本地仓库，CI 须由主会话在待合入 SHA 上触发）；没有合并、没有改写历史评审记录；本机没有 ruff，E9／F401／F821／F841 未真跑（只用标准库 AST 做了 F401 近似：两个改动的 `.py` 除 `from __future__ import annotations` 外无未用导入）；没有更新 `docs/STATUS.md` 与 `docs/ops/phase-f-log.md` 里的提及。

**自报**：

1. `list`／`tuple` 的子类照收（与生产端 `isinstance(pair, (tuple, list))` 同口径）；没有改成精确类型判定。
2. 退化界与反向界共用一句「须严格递增（下端 < 上端）」——两者的区别只在收到的端点里；没有另写「退化」字样。
3. 行为用例与文案用例分开：前者只在父版照收或漏异常时红（27 例，直接父红）；后者另有 25 例在父版是文案红（父版已拒）——两者在 12.8 的父红表里分开计。
4. 取证探针（只读）与变异探针（逐支改工作树、跑完还原）放在临时目录；变异的四次 pytest 也经互斥包装前台串行，等锁照常记录（父红一次等 385 秒、变异 M2 等锁 15 秒，其余未等）。
5. 共用校验的私名 `_validated_support_contract` 被路由用例（monkeypatch）与本文档钉住；改名须同改。

#### 订正（追加；codex 2026-12-04 第六批 Q2；上文原文保留不改）

**订正一（N-3，研究端整数端点；裁决可入库文字，逐字）**【已验证】：研究端对整数类型端点采用连续精确整数区间 `abs(n) ≤ 2**53`。`±2**53` 可收。`2**53+2`、`2**54` 及相应负值虽可精确表示，研究端仍拒，生产 `plan_rows._validated_support` 按实际无损往返可收。”拒因写“超出研究端整数区间”，避免将这些数误报为转换有损。第五批另记的模型支持上端 `2**53+3` 舍入规则保留其原字段归属（§12.7 第一条）。——受理范围没有变（上文「非布尔整数绝对值 ≤ 2**53 按该数收」仍成立）；变的是拒因：自 §12.9 的实现提交起，契约端点写「`support['win'] 上端 超出研究端整数区间（研究端对整数类型端点采用连续精确整数区间 abs(n) ≤ 2**53，±2**53 可收），收到 9007199254740994`」，不再把可精确表示的整数说成转换有损。上文与本节各处转述的 `_require_finite_binary64` 旧文案「（转换溢出或有损即拒）」自该提交起只适用于冻结四键（`frozen_whitelist_check` 未改，见 §12.9「未做与自报」）。

**订正二（N-6，归一与拒因；改动范围止于支持契约）**【已验证】：自 §12.9 的实现提交起，① 上文「拒因文案」行里非 Mapping 的「收到 float 3.0」改为「收到 float」——只写收到的类型，不带原对象 repr（`__repr__` 会抛错的非 Mapping 也得到受控 `ValueError`）；② 上文「改动与签名」表与共用校验文档串里的「返回归一为 float」对 float 子类端点也成立——契约端点出口把已验的 float 子类归一为内建 float，位串不变（此前返回的是子类实例，独审 `g12`）。上文「未做」里「没有改 `PlanBook`／`check_support` 的契约口径」「§10 的 N4 记录项原样留存」两句自 §12.9 起不再成立。

### 12.9 `PlanBook`／`check_support` 走共用契约校验（codex 第六批 Q2）

- **性质**：研究端小提交（分支 `t236c-planbook-contract`，自 main `4288204`；GLM-5.4／max 执行者，未评审自己的实现——D62 另派、固定 SHA）。裁决原文见 `docs/reviews/2026-12-04-d129-batch6-codex-ruling.md` Q2：N-5（本节主体），并入 N-1、N-2 的测试强度与 N-6；N-3 的文字订正记在上节「订正」块。**本提交改到 `check_support` 这道已签的门**：合入前须有待合入固定 SHA 的独立 D62、D125 引用文件回归与分支 CI——D62 另派，分支 CI 归主会话（本节落笔时未做）；D125 引用文件回归的读数见下（实现提交 `df17807`）。
- **参照**：生产端 `src/mt5quant/prob/plan_rows.py` 的 `_validated_support` 与 `check_support`（先验完整契约、再核闭区间、成功返回收益值），只读；本次未改 `src/`。
- **标注**：【已验证】本节的 pytest 读数均为经互斥包装前台串行实际跑过的结果；探针读数（不经 pytest 的直接调用）另注。克隆在 `<临时目录>`（占位写法）。

#### 勘误（追加；上文原文保留不改）

**勘误（2026-12-04；codex 第六批 Q2 N-5）**【已验证】：§2.4 的 `check_support(outcome, gross_r, support)` 一行补一句——先验完整三结局契约（与两门、`PlanBook` 同一份 `_validated_support_contract`），再按所查结局的闭区间核收益；所查结局合法而别的结局坏也拒。§10 的 N4 记录项「`PlanBook` 支持契约允许 `lo == hi`」自本提交起在研究端不再成立（逐结局下端 < 上端，与核、与生产端同口径）。§2.3 所列结算语义不受影响（登记、结算、缺失行、`finalize()` 的代码未改，既有用例照绿）。

#### 改动与签名

| 函数 | 修前（main `4288204`） | 修后（`df17807`） |
| --- | --- | --- |
| `PlanBook.__init__` | `dict(support)` → 键集 → 逐结局解包 → `_require_finite` → 下端 ≤ 上端（键值对迭代器经 `dict(...)` 洗成合法 Mapping；退化界照收） | 签名不变：`support=None` 的既有缺省（`DEFAULT_SUPPORT`）先行处理，之后把调用方传入的**原对象**交 `_validated_support_contract` |
| `check_support` | 缺结局 → 解包 → `_require_finite` → 所查结局的闭区间（只核所查结局） | 签名与返回值不变（成功返回 `None`）：先过完整三结局契约（`_validated_support_contract`），再按所查结局的闭区间核收益 |
| `_contract_endpoint`（新增私有） | 不存在 | `_contract_endpoint(value, name) -> float`：契约端点出口——类型与数值口径沿用 `_require_finite_binary64`，只做两件契约专属的事：整数落在研究端整数区间之外时拒因点名「超出研究端整数区间」（N-3；受理范围不变）；已验的 float 子类归一为内建 float（N-6；取端点的原始 binary64 值，不经子类改写的 `__float__`） |
| `_validated_support_contract` | 两端直接调 `_require_finite_binary64`；非 Mapping 拒因带原对象 repr | 签名不变：两端改经 `_contract_endpoint`；非 Mapping 拒因只写收到的类型 |
| `check_frozen_consistency`、`validate_direct_lower_gross`、`_support_envelope`、`_require_finite_binary64`、`frozen_whitelist_check` | —— | 代码未改（两门经共用校验间接受到 N-3 文案与 N-6 归一的影响） |

- **行为不变的部分**：`PlanBook` 的 `register`、`settle`、`settle_missing`、`rows`、`finalize`、`counts`、`expected_layer` 一行未改；`settle` 仍调 `check_support`，越界结算被拒后行保持未结算、之后仍可按合法值结算；`check_support` 的核验次序仍是「结局词表 → `gross_r` 有限 → 契约 → 闭区间」，越界拒因文案不变（保留原值、不裁剪），成功仍返回 `None`；合法契约的受理面不变（列表、元组、整数端点、dict 之外的 Mapping）。
- **受理面收紧的部分**（都是裁决明文）：`PlanBook` 不再收键值对迭代器与其它非 Mapping；`PlanBook` 与 `check_support` 都不再收退化界（下端 = 上端）、`bytes` 一类与其它能解包的序列、有损整数端点；`check_support` 不再只核所查结局（别的结局坏、键集缺或多都拒）。
- **文档串随改**：模块说明（共用校验的四处入口、契约端点出口归一）、`PlanBook` 类说明（补 `support` 一条）、`check_support` 与 `_validated_support_contract` 的说明。
- **提交链**（分支 `t236c-planbook-contract`，自 main `4288204`）：`866f0ba` 红测（只改 `tests/test_t236_sparse.py`，新增 185 例；blob `f9f8f24c`，基线 `5daad95f`）→ `df17807` 实现（只改 `scripts/research/t236/sparse.py`；blob `2f29c4f1`，父版 blob `48f3728b`）→ 说明（本提交，只改本文档）。

#### 两处入口的对照表（`win` 的界；其余两结局合法；`check_support` 所查结局为 `win`）

| `win` 的界（或契约） | `PlanBook` 修前 | `check_support` 修前 | 修后（两处相同，也与共用校验相同） |
| --- | --- | --- | --- |
| `b"03"`／`bytearray(b"03")`／`memoryview(b"03")` | **照收**：解包成 48、51，`_support['win']` 成了 `(48.0, 51.0)`，之后 `settle(win, 50.0)` 结算成功、`settle(win, 2.0)` 反被拒 | **照收**（收益 50.0 落在误解区间 [48, 51]）；收益 1.0 时拒，但拒因是「可见毛 R 1.0 越出结局 'win' 的支持契约 [48.0, 51.0]」——区间核在拒 | 拒（形状门，点名 `support['win']`；与收益值无关） |
| 退化界 `(3.0, 3.0)` | **照收** | **照收**（收益 3.0） | 拒（须严格递增） |
| `range(0, 2)`／`array('d', …)`／`deque(…)`／`{0.0, 3.0}`／生成器 | **照收**（解包取两端） | **照收** | 拒（形状门） |
| `dict` 界 `{0: 0.0, 1: 3.0}` | **照收**：解包取到键 0、1，成了 `(0.0, 1.0)` | **照收**（收益 0.5） | 拒（形状门） |
| 有损整数上端 `(0.0, 2**53+1)` | **照收**：舍入为 `9007199254740992.0` | **照收** | 拒（端点门） |
| 错长 `(3.0,)`／`(0.0, 1.0, 3.0)` | **漏出**解包 `ValueError`（不点名契约） | **漏出**解包 `ValueError` | 拒（形状门，写明长度） |
| 不可迭代 `3.0`／`None`（界的值） | **漏出** `TypeError` | **漏出** `TypeError` | 拒（形状门） |
| 反向界 `(3.0, 0.0)` | 拒（「下端须 ≤ 上端」） | 拒——由**区间核**拒，拒因里的区间写反成 `[3.0, 0.0]` | 拒（「须严格递增（下端 < 上端）」） |
| 字符串 `"03"` | 拒（解包成 `'0'`、`'3'`，端点门「须为有限数」） | 拒（同左） | 拒（形状门） |
| 布尔端点 `(False, 3.0)` | 拒（端点门「须为有限数，收到 False」） | 拒（同左） | 拒（端点门「须为有限 binary64 数，收到布尔 False」） |
| 所查结局合法、另一个结局坏（`loss=(3.0, 3.0)`；`time=b"03"`） | **照收** | **照收**（只查 `support['win']`） | 拒，点名先坏的那个结局（`support['loss']`、`support['time']`） |
| 键值对迭代器（列表、元组、集合、生成器、迭代器、`dict.items()` 视图） | **照收**（`dict(...)` 洗成合法 Mapping） | 拒——拒因是「支持契约缺结局 'win'」，不写收到的类型 | 拒（「支持契约须为三结局各有 [下端, 上端] 的映射（入口收完整契约，不只收全局下端 a），收到 list」等） |
| 键集缺 `time`／多 `scratch` | 拒（键集，文案已对） | **照收**（所查结局 `win` 在） | 拒（键集：「支持契约须恰好覆盖 ('win', 'loss', 'time')，收到 […]」） |
| 合法列表、元组、混用、整数端点；`mappingproxy`、`OrderedDict`、`UserDict` | 收 | 收，返回 `None`；闭区间两端恰等照收、两端各越一 ulp 即拒 | 同左，返回值不变；`PlanBook.settle` 走同一份契约 |
| `support=None`（仅 `PlanBook`） | 取 `DEFAULT_SUPPORT` | —— | 不变（既有缺省先行处理，`None` 送到共用校验的是 `DEFAULT_SUPPORT`） |

前三行到「有损整数上端」是独审点名的「原先照收」11 类，「错长」与「不可迭代」两行是「原先泄漏非受控异常」4 类，「反向界」「字符串」「布尔端点」三行是「原已受控拒」3 类；合计 18 类坏契约。评审探针的向量表没有入库，这张表按评审记录（`docs/reviews/2026-12-04-t236c-contract-shape-review-glm54.md` 争议 (c)、N-5）点名的类名复建；`check_support` 的收益值取在父版误解区间之内（评审探针用 1.0，`bytes` 一类 3 例当时是被区间核拒的），所以这里 `check_support` 的「原先照收」是 11 类。

#### 直接父红读数（红测提交 `866f0ba`；其 `sparse.py` 即 main `4288204` 的 blob `48f3728b`）

命令：`<venv python> %TEMP%\zc-disk\pytest_one.py tests/test_t236_sparse.py -q -rA --tb=line -p no:cacheprovider`（互斥包装前台串行）。读数：**158 failed, 378 passed in 3.26s**（2026-12-04 21:27:55–21:28:00 UTC；未等锁）。新增 185 例里 158 红、27 绿；既有 351 例全绿。

| 用例 | 例数 | 父版红 | 父版绿 | 父版失败点 |
| --- | --- | --- | --- | --- |
| `test_bad_contract_is_rejected_with_controlled_value_error_at_both_entries` | 36 | **30** | 6 | 原先照收 11 类 × 两入口 = 22 红（`DID NOT RAISE ValueError`）；原先泄漏 4 类 × 两入口 = 8 红（错长 4 例红在「拒因不点名契约」——解包错误恰是 `ValueError` 类；`3.0`、`None` 4 例红在漏出 `TypeError`）。绿 6 = 原已受控拒 3 类 × 两入口（**对照**） |
| `test_both_entries_rejection_message_is_the_shared_validator_message` | 36 | 36 | 0 | 上面的 30 例同批；另 6 例是受控拒的文案红（`PlanBook`：反向界「下端须 ≤ 上端」、字符串与布尔端点「须为有限数」；`check_support`：反向界是越界文案、字符串与布尔端点「须为有限数」） |
| `test_bytes_like_bounds_are_rejected_at_the_contract_not_at_the_range` | 6 | 6 | 0 | 收益 50.0（误解区间内）× 3：`DID NOT RAISE`——直接父红；收益 1.0 × 3：父版拒因「可见毛 R 1.0 越出结局 'win' 的支持契约 [48.0, 51.0]」 |
| `test_whole_contract_is_validated_even_when_queried_outcome_is_legal` | 4 | 4 | 0 | `DID NOT RAISE`（两入口都照收） |
| `test_planbook_hands_…`、`test_check_support_hands_…`（路由） | 2 | 2 | 0 | `len(seen) == 2` 实得 0——两处入口不调用共用校验 |
| `test_explicit_key_value_iterables_are_not_washed_into_a_mapping` | 12 | 12 | 0 | `PlanBook` 6：`DID NOT RAISE`（洗成 Mapping 照收）；`check_support` 6：拒因「支持契约缺结局 'win'」不写收到的类型 |
| `test_non_mapping_rejection_names_the_contract_and_the_type_only` | 29 | 29 | 0 | 共用校验、冻结门、直存门 18：拒因带原对象 repr（「收到 float 3.0」）；`PlanBook` 5：照收 1、`dict(...)` 漏出 `TypeError` 2、`dict(...)` 的 `ValueError` 1、拒因无类型名 1；`check_support` 6：漏出 `TypeError` 4、拒因无类型名 2 |
| `test_non_mapping_whose_repr_raises_still_gets_a_controlled_value_error` | 5 | 5 | 0 | 共用校验、冻结门、直存门 3：漏出 `RuntimeError`；`PlanBook`、`check_support` 2：漏出 `TypeError` |
| `test_key_set_rejection_names_expected_and_received_keys` | 15 | 3 | 12 | `check_support` 3 红：空契约的拒因是「支持契约缺结局 'win'」；缺 `time`、多 `scratch` 照收。其余四入口 12 例父版文案已对（绿） |
| `test_integer_endpoint_outside_research_interval_is_named_as_such` | 30 | 30 | 0 | 共用校验、冻结门、直存门 18：文案是「（转换溢出或有损即拒）」；`PlanBook`、`check_support` 12：照收 8、漏出 `OverflowError` 2（`10**400`，两处入口各一）、负值 2 例父版分别由「下端须 ≤ 上端」与区间核拒（文案不符） |
| `test_float_subclass_endpoints_are_normalized_to_builtin_float_with_same_bits` | 1 | 1 | 0 | 返回的是 float 子类实例 |
| `test_legal_contract_shapes_keep_closed_interval_at_both_entries` | 7 | 0 | 7 | 对照：合法形状父版本就照收 |
| `test_integer_endpoints_come_out_as_builtin_float` | 1 | 0 | 1 | 强度用例（父版本就归一；检出力见下面的 V4） |
| `test_integer_endpoints_at_the_research_interval_ends_are_accepted` | 1 | 0 | 1 | 口径保留的对照 |
| 合计 | 185 | 158 | 27 | 30 + 36 + 6 + 4 + 2 + 12 + 29 + 5 + 3 + 30 + 1 = 158；6 + 12 + 7 + 1 + 1 = 27 |

**直接父红与对照的划分**（行为用例，按裁决的三类）：原先照收 22 例、原先泄漏 8 例是直接父红，共 30 例；原已受控拒 6 例是对照（修前修后都拒，修后拒因改出自共用校验——这 6 例的文案差异记在文案用例里，不混入直接父红）。`b"03"` 一类的拒点证明：收益 50.0 与 1.0 在修后的拒因逐字相同，都是形状门，不含「越出」。

#### 修后读数（实现提交 `df17807`；逐文件、互斥包装前台串行）

| 文件 | 读数 | 时刻（UTC）／等锁 |
| --- | --- | --- |
| `tests/test_t236_sparse.py` | **536 passed in 2.55s**，0 失败、0 跳过 | 21:32:15–21:32:19／未等锁 |
| `tests/test_t236_adapter.py`（D125 直接引用：`sp.PlanBook()`、`sp.DEFAULT_SUPPORT`） | **20 passed in 2.97s** | 21:32:19–21:32:24／未等锁 |
| `tests/test_prob_plan_rows.py`（D125 同名命中：生产端 `PlanBook`／`check_support`） | **168 passed in 1.36s** | 21:32:24–21:32:27／未等锁 |
| `tests/test_prob_opportunity_id.py` | **166 passed in 1.01s** | 21:32:38–21:32:40／未等锁 |
| `tests/test_t236_generator.py` | **34 passed in 2.67s** | 21:32:40–21:32:44／未等锁 |
| `tests/test_repo_hygiene.py` | **11 passed in 10.63s** | 21:32:44–21:32:56／未等锁 |
| `tests/test_t217_static_gate.py` | **32 passed, 3 skipped in 17.00s**（3 跳 = 本机无 ruff 的三项） | 21:32:57–21:33:15／未等锁 |
| `tests/test_repo_hygiene.py`（说明提交前的工作树，含本文档改动） | **11 passed in 10.99s** | 21:38:58–21:39:11／未等锁 |
| `tests/test_t217_static_gate.py`（同上） | **32 passed, 3 skipped in 16.30s** | 21:39:11–21:39:29／未等锁 |

末两行取自说明提交前的工作树（含本文档；受测稿与本提交只差自报第 8 条所列的几句文字，定稿上的复跑结果不写进本文件）。修后逐类：新增 185 例全绿（行为 36、文案 36、`b"03"` 一类 6、另一个结局坏 4、路由 2、键值对迭代器 12、非 Mapping 29、repr 抛错 5、键集 15、整数区间外 30、float 子类 1、合法形状 7、整数端点归一 1、±2**53 1）；既有 198 例与 §12.8 的 153 例全绿。

只读探针（临时目录、直接调用、不经 pytest；同一组向量交五处入口）：修后 18 类坏契约在 `PlanBook`、`check_support`、共用校验、冻结门、直存门五处都是受控 `ValueError`，两处新入口的文案与共用校验逐字相同（文案用例对 18 类 × 两入口逐字断言；18 类都点名 `support['win']` 的形状、顺序或端点）；整数端点契约 `{win: [0, 3], loss: [-2, 0], time: [-1, 1]}` 的六个端点与直存门包络都是内建 float，位串与修前相同；float 子类端点的六个端点由子类实例变为内建 float，位串不变（`8000 0000 0000 0000`、`3ff0 0000 0000 0001`、`c000 0000 0000 0000`、全零、`bff0 0000 0000 0000`、`3ff0 0000 0000 0000`）。

#### 测试强度的检出力（变异探针；杀 V4、V9）

在 `df17807` 的工作树上逐支临时变异（按字节替换，断言目标片段恰有一处，先过语法）、经互斥包装跑 `tests/test_t236_sparse.py` 整文件 536 例、`git checkout` 还原并核 SHA-256 回到原值。

| 变异 | 临时改动 | 读数 | 杀它的用例与断言 |
| --- | --- | --- | --- |
| V4 | 共用校验返回原始端点（`bounds[outcome] = (pair[0], pair[1])`），不归一为 float | **3 败／533 过**（21:33:49–21:33:53，未等锁） | `test_integer_endpoints_come_out_as_builtin_float`：`all(type(x) is float for … in bounds.values() …)` 与直存门包络的 `type(a) is float and type(b_max) is float`（整数端点下实得 `int`）；`test_integer_endpoints_at_the_research_interval_ends_are_accepted`：同型的类型断言；`test_float_subclass_endpoints_are_normalized_to_builtin_float_with_same_bits`：子类实例的类型断言 |
| V9a | 非 Mapping 的拒因去掉类型名、保留原对象 repr（独审 V9 的同型） | **44 败／492 过**（21:33:53–21:33:58，未等锁） | `test_non_mapping_rejection_names_the_contract_and_the_type_only` 29 例：`message.endswith(f"收到 {type(obj).__name__}")`；`test_non_mapping_whose_repr_raises_still_gets_a_controlled_value_error` 5 例：repr 抛错即漏出 `RuntimeError`；`test_explicit_key_value_iterables_are_not_washed_into_a_mapping` 12 例里 10 例：`f"收到 {type(obj).__name__}" in message`（`dict_items` 的 repr 里恰含类型名，那 2 例照绿） |
| V9b | 非 Mapping 的拒因只去掉类型名（不带 repr） | **46 败／490 过**（21:33:58–21:34:02，未等锁） | 同上三用例 29 + 5 + 12 例全红 |

独审的 V4、V9 在上一提交各自存活（351 过），本提交并入的 N-1、N-2 断言把它们杀掉。

#### D125 清单（于实现提交 `df17807` 的树上检索，`rg` 14.1.1）

| 函数 | 直接引用文件（`rg -l -F -- '<函数名>' tests/`） | 间接或同名命中及理由 | 实际跑过的全文件 |
| --- | --- | --- | --- |
| `PlanBook`（签名不变；`__init__` 调用方式变：原对象交共用校验） | `tests/test_t236_sparse.py`、`tests/test_t236_adapter.py`、`tests/test_prob_plan_rows.py` | `tests/test_t236_adapter.py:61` 以 `from scripts.research.t236 import sparse as sp` 导入研究模块，`:163` `sp.PlanBook()`、`:170` `sp.DEFAULT_SUPPORT`——真实引用（上一轮评审记「按路径加载的只有 `tests/test_t236_sparse.py`」说的是按路径加载；包导入另有一处）。`tests/test_prob_plan_rows.py` 的 `PlanBook`、`check_support` 是生产端 `pr`（`mt5quant.prob.plan_rows`）——同名，不引用研究模块 | 三个文件全跑 |
| `check_support`（签名与返回值不变；调用方式变：先验完整契约） | `tests/test_t236_sparse.py`、`tests/test_prob_plan_rows.py` | 同名：生产端（上一行） | 同上 |
| `_validated_support_contract`（签名不变；两端改经 `_contract_endpoint`，非 Mapping 拒因去 repr） | `tests/test_t236_sparse.py` | 无其它文件。本文件三处 `monkeypatch.setattr(sp, "_validated_support_contract", spy)`——§12.8 的路由用例一处、本提交两处；spy 都包住真函数后原样转调，不替换行为。`getattr(sp, "_validated_support_contract", None)` 一处是存在性检查 | `tests/test_t236_sparse.py` |
| `_contract_endpoint`（新增私有） | 无（`rg` 空输出） | 只经 `_validated_support_contract` 覆盖；用例不直接引用它 | 由上一行覆盖 |
| `validate_direct_lower_gross`、`check_frozen_consistency`、`_support_envelope`（代码未改，经共用校验间接受影响） | `tests/test_t236_sparse.py` | 无其它文件 | 同上 |
| `_require_finite_binary64`（未改） | 无（`rg` 空输出） | —— | —— |
| `DEFAULT_SUPPORT`（未改；`PlanBook` 的缺省仍取它） | `tests/test_t236_sparse.py`、`tests/test_t236_adapter.py` | —— | 两文件全跑 |

- **加载方式**：按路径加载 `scripts/research/t236/sparse.py` 的是 `tests/test_t236_sparse.py`（`spec_from_file_location("t236c_sparse", …)`，别名 `sp`）；按包导入的是 `tests/test_t236_adapter.py`（别名也是 `sp`）。提到该路径的另三处（`tests/opp_id_vectors.py`、`tests/test_prob_opportunity_id.py`、`tests/fixtures/opp_id_classify_vectors.json`）只涉机会 ID 预期表。`tests/test_t236_generator.py` 导入的是 `generator`，`generator.py`、`adapter.py`、`judge.py` 都不导入 `sparse`。
- **`scripts/`、`src/`**：没有模块导入研究端 `sparse`；`_validated_support_contract(` 的调用点只有 `sparse.py` 自己（`PlanBook.__init__`、`check_support`、`_support_envelope` 三处），`_contract_endpoint(` 只在 `_validated_support_contract` 里两处；`src/mt5quant/prob/plan_rows.py` 与 `opportunity_id.py` 只是文档性提及该参考实现的路径。生产端 `check_support` 的调用点在生产端 `PlanBook.settle`（`src/` 未改）。
- **任务书点名的五文件**全部照跑全文件；另加 D125 查出的 `tests/test_t236_adapter.py` 与同名命中的 `tests/test_prob_plan_rows.py`。读数见上表。

#### 未做与自报

**未做**：没有改 `src/`、`config/gates.toml`、T217 钉死文件、锁箱与留出数据；没有做自审（D62 另派）；没有跑分支 CI（克隆的 origin 是本地仓库，CI 须由主会话在待合入 SHA 上触发）；没有跑全量套件；没有合并、没有改写历史评审记录；本机没有 ruff，E9／F401／F821／F841 未真跑（守卫的本地回退 F401 扫描随 `tests/test_t217_static_gate.py` 跑过；另用标准库 `symtable` 做了 F821／F841 近似：两个改动的 `.py` 没有 F821 命中，F841 的候选只有「赋值后在嵌套作用域里引用」的既有同型）；没有更新 `docs/STATUS.md` 与 `docs/ops/phase-f-log.md` 里的提及。**冻结四键的整数拒因没有改**：`frozen_whitelist_check` 仍用 `_require_finite_binary64` 自己的文案「（转换溢出或有损即拒）」，`center=2**54` 这类可精确表示的整数在那里仍被说成转换有损——按裁决 N-6 行「改动范围止于支持契约」，是否随订正请主会话送裁。

**与裁决的一处出入（交主会话送裁）**：裁决 N-5 写「`check_support` 验完整三结局契约，再按指定结局的闭区间核收益，成功仍返回 `None`」。研究端 `sparse.check_support` 的现行返回值就是 `None`，本提交保持不变并以用例钉住（`assert sp.check_support(…) is None`）。生产端同名函数 `plan_rows.check_support` 成功时返回收益的 binary64 值（`tests/test_prob_plan_rows.py` 的 `test_check_support_closed_interval_endpoints_accepted` 断言 `== 0.0` 等）——裁决文字对生产端不成立；本提交不动 `src/`，两端在这一点上仍不同。

**自报**：

1. **红测提交 amend 过一次**（推送之前、本地私有分支）。首稿红测 `05dafd9` 在父版上取到 159 败／378 过（21:21:28–21:21:33 UTC）后写实现；修后头两跑（21:24:30–21:24:35 的 12 败、21:26:00–21:26:05 的 2 败）暴露三处测试自身的错：手写位串里 −2.0 的一条零数错了、`None` 被排进 `PlanBook` 的非 Mapping 表（`support=None` 是既有缺省）、memoryview 与生成器的拒因带地址而两处用了不同对象。订正后 amend 成 `866f0ba`（测试文件 blob `f9f8f24c`），在它上面重取父红 158／378（上表）；实现提交的 `sparse.py` 与订正前逐字节相同。订正没有放宽断言（位串改成 4 位一组的写法并加长度前置；非 Mapping 表去掉 `None` 一例、29 例；「不含 repr」由子串断言改成 `endswith`）。
2. 独审 18 类向量的表是按评审记录点名的类名复建的（评审探针未入库）；`check_support` 一侧的收益值取在父版误解区间之内，与评审探针的取值不同（见对照表下的一段）。
3. 归一用 `float.__float__(x)` 取端点的原始 binary64 值，不用 `float(x)`——后者会调用子类改写的 `__float__`；用一例改写了 `__float__` 的子类钉住。归一在比较下端 < 上端之前完成，比较用的是内建 float。
4. N-3 的文案只在契约端点出口改（`_contract_endpoint` 把 `_require_finite_binary64` 的拒因转写），受理范围仍由 `_require_finite_binary64` 一处决定；冻结四键的文案未改（见「未做」）。
5. 非 Mapping 拒因的括注「入口收完整契约，不只收全局下端 a」来自冻结门的历史语境，没有改；`PlanBook`／`check_support` 报出的也是这一句。
6. 行为用例与文案用例分开计：直接父红是行为用例里的 30 例（照收 22 + 泄漏 8）；受控拒 6 例是对照，它们的 6 例文案红记在文案用例里。
7. 取证探针（只读）与变异探针（逐支改工作树、跑完还原并核 SHA-256）放在临时目录；全部 pytest 经互斥包装前台串行、一次一份，本节读数没有一次等锁。
8. 上表末两行的卫生与守卫读数取于 21:38:58–21:39:29 UTC 的工作树（当时这两格还是占位符）。此后只订正了本节的三处文字（订正一的引文补全、探针一段的类数、自报第 1 条的时刻）并填入这两格；定稿上的复跑结果不写进本文件（写进来又要再跑），见最终报告。
