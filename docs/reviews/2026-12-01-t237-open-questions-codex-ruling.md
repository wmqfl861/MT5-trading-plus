# 2026-12-01 · 裁决：P 线 T237 的 13 个待定问题——词表与接口冻结（机会层排除码维持；`d61.frozen` 改为版本化白名单；日权成本的分子分母必填；D40 八个浮点字段改容差；`opportunity_id` 冻结为键哈希；v2 代码身份走版本化推导；预热边界补核；`day_id` 对外统一日期串；两份评审的十条建议逐条处置）（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：T237-3、T237-4 合入 main 后，两份独立评审留下的 5 + 6 个待定问题与建议档，加上 `day_id` 类型一处，由主会话送 codex 裁决。
- **审核基线**：main `8659b47`。
- **方式**：`codex exec`，只读。下面是裁决原文（本机路径已去掉），之后是主会话按裁决做的事。
- **关系**：续 `docs/reviews/2026-12-01-pline-round6-codex-ruling.md`；评审记录 `docs/reviews/2026-12-01-t237-3-review.md` §6–§7、`docs/reviews/2026-12-01-t237-4-review.md` §6–§7。

## 裁决原文

**T237 裁决总表（本地 `main@8659b47`）**

| 编号 | 裁决 | 落地任务 | 四层表同步 | T78 回归 |
|---|---|---|---|---|
| 1 | 维持 | T236-c 引用现有原因码常量，订正规格 §3.1 的旧提案 | 机会层注明排除码取值域 | T237-5 验缺模型、缺成本及最终原因优先序 |
| 2 | 改 | T236-c 提交 `d61.frozen` 版本化白名单，最迟在 K16 签出时冻结 | 模型可复算性层 | 获准装载该核时验错键、错版本 |
| 3 | 维持 | T237-3 保留内层 v1 形表，T237-5 按估计器能力分流 | 模型层注明两类估计器的取值来源 | 验外层版本和未支持估计器拒载 |
| 4 | 改 | T236-c 冻结日权成本分子、分母，T236-g 承担产品产数 | 计价与成本层、模型层 | 日权版本获准装载时验缺项和复算 |
| 5 | 改 | 现在补 T237-3 研究侧校验，T237-5 复用 | 计价层、模型层注明容差 | 验 Wald 浮点近差放行、实质差异拒载 |
| 6 | 维持 | T237-4 冻结归零根语义，T237-5 沿用 | 无字段变更 | 验归零触发、原因码和信号 |
| 7 | 维持 | T237-4 只建入场机会，T236-c 单独定义事前计划样本 | 机会层注明两种记录的范围 | 验每次入场恰一条机会 |
| 8 | 维持 | T237-4 冻结触发 bar 分母，T237-5 沿用 | 无字段变更 | 验时点分母与仓位重放各自的口径 |
| 9 | 改 | T236-c 冻结规范键哈希，T237-5 前统一生产和读取 | 机会、标签、计价三层的关联键 | 验离线重放 ID 一致 |
| 10 | 改 | T237-5 冻结 v2 代码身份推导，走 D118 | 模型身份口径，无新增列 | 验跨检出一致、代码漂移拒载、v1 兼容 |
| 11 | 改 | 现在补 T237-4 的 fit 和装载检查，T237-5 复用 | 模型层注明预热边界对计划样本的约束 | 验预热声明不符拒载及边界行为 |
| 12 | 改 | T236-c 冻结外部日期串到核内整数的唯一转换 | 机会层 `day_id` 类型与转换 | 整数转换在核适配侧验，无单独 T78 项 |
| 13 | 改 | T237-3 的 S1–S5 均已闭合。T237-4 的 S1–S3 现在改，S4 不改，S5 在 T237-5 前改 | 无新增列 | 报告覆盖回退层和持仓期故障行 |

“现在改”指主会话在 **T236-c 字段清单冻结前**落实研究侧修补。表中 T78 项均为后续验收要求。T237-5 的 v2 装载仍单走 D118，T237-6 的目录和待入场提供者仍按独立前置签出。[t237-p2-offline-engineering-spec-2026-12-01.md:285](docs/research/t237-p2-offline-engineering-spec-2026-12-01.md:285)

### A．T237-3 的五项

**1．维持。冻结 `Opportunity.exclusion_reason ∈ {null, "A0_catalog_excluded"}`。** 预热触发只留 `A0_warmup` 时点行，分母标志为假，不建机会。可执行词表已经有单一来源 `decision_v2.REASON_VOCABULARY`，模型按顺序逐项校验。其完整存储顺序为 `enter_<action>`、`A0_no_trigger`、`A0_ev_below`、`A0_opposite_conflict`、`A0_already_holding`、`A0_pending_unpriced`、`A0_feature_unavailable`、`A0_no_model_row`、`A0_no_cost`、`A0_warmup`、`A0_catalog_excluded`。入场模板展开为选中动作。末项只作目录旁注或机械排除，不能作时点最终原因。[decision_v2.py:61](src/mt5quant/prob/decision_v2.py:61) · [model_v2.py:119](src/mt5quant/prob/model_v2.py:119) · [model_v2.py:794](src/mt5quant/prob/model_v2.py:794)

词表的**存储顺序**与最终决定的**判定顺序**各有用途。规格 §3.1 的优先序标为旧提案，规范依据取 round-6 ①。先处理预热，合格时点依次判持仓、必需特征故障、开放键双向冲突、有开放键则入场、完整定价键均不过门、不可定价、无适用候选。不可定价内部固定 `pending_unpriced > no_model_row > no_cost`。规格和 T236-c 引用现有常量与裁决即可。[规格:141](docs/research/t237-p2-offline-engineering-spec-2026-12-01.md:141) · [2026-12-01-pline-round6-codex-ruling.md:72](docs/reviews/2026-12-01-pline-round6-codex-ruling.md:72) · [decision_v2.py:651](src/mt5quant/prob/decision_v2.py:651)

**2．改。现在裁定收紧，具体键集由 T236-c 提案、Codex 签。** T236-c 首版字段清单须按 `d61.version` 列出必填键、条件键、类型、单位、空值条件，并说明仅凭这些量怎样复得核实际采用的毛下界。最迟在 **T236-c/K16 独立签出前**冻结，并由主会话写入 `_validate_d61`。额外键和缺失的必填键均拒绝，`created_utc` 只进旁置 manifest。直接保存 `lower_gross` 仍合法。若同时提供冻结量，两条路径须复得同一个按核规则定向舍入的下界。现有合成例里的 `center/guard` 不能自行升格为正式键集，核返回的若干 `float` 本身就标为诊断值。若把 `ln 900` 改成 `ln(100·n_cell)`，按 K16 另立核版本、种子基并独立审。[model_v2.py:521](src/mt5quant/prob/model_v2.py:521) · [d61_v2a.py:40](src/mt5quant/prob/d61_v2a.py:40) · [d61-v2-t236a-plan-2026-12-01.md:65](docs/research/d61-v2-t236a-plan-2026-12-01.md:65)

**3．维持。外层 schema v2 长期保留内层 `prob_table.schema_version=1`。** `wald-v1` 按行，`v2a` 按日，两者是独立的估计器。共用表形继续要求 `group_by == features.names`、无 `na` 格、格唯一、父格与单元格的局面动作对在 `allowed` 内。Wald 逐项核对 D40 与实际 lookup 层。v2a 的日权 D40、D61 以各自版本化子块为准。当前策略装配 `ProbTable` 后直接调用 Wald 的 `ev_lower`，所以在只实现 Wald 的策略入口及 T237-5 分支，应显式拒绝把 `v2a` 装成可决策策略。通用 schema 可以继续校验、还原 v2a 工件。[model_v2.py:344](src/mt5quant/prob/model_v2.py:344) · [model_v2.py:706](src/mt5quant/prob/model_v2.py:706) · [model_v2.py:775](src/mt5quant/prob/model_v2.py:775) · [level_decision_v2.py:780](src/mt5quant/strategies/library/prob/level_decision_v2.py:780)

**4．改。`weighting == "day"` 时，每个 `cost.per_pair["局面|动作"]` 必填 `numerator`、`denominator`。** `numerator` 是同一机会集合内、按已签日内规则得到的逐日平均成本之和，单位 R。`denominator` 是实际参与日等权平均的 UTC 日数，须为正整数。`c` 必须可由两者相除复算，`n` 保留样本数含义。T236-c 要把机会集合与计价层 `denominator_id` 对上，并让 `source` 可追到点差、滑点、佣金各桶的分子分母。可确认的无费未成交保留零，有费按实记，purge 或未观察完按缺失规则处理。旧的 `{c,n,source}` 不足以反推出日权分子，禁止用 `c*n` 补造。`weighting=="row"` 沿用其现有字段。T236-c 签接口，产品日权产数归 T236-g。[model_v2.py:549](src/mt5quant/prob/model_v2.py:549) · [d61-v2-t236a-plan-2026-12-01.md:54](docs/research/d61-v2-t236a-plan-2026-12-01.md:54) · [round-6 四层表:85](docs/reviews/2026-12-01-pline-round6-codex-ruling.md:85)

**5．改。D40 的八个浮点字段现在改容差，T237-5 从首次装载起就用同一规则。** 对已通过各自取值域校验的有限数 `x,y`，接受条件为 `abs(x-y) <= 1e-9 * max(1, abs(x), abs(y))`，等号放行。适用范围是 `p_win/p_loss/p_time`、`se_win/se_loss`、`r_win/r_loss/r_time`。`n_rows`、层、键、版本、哈希继续精确核对。Wald 决策统一消费 `prob_table.lookup` 的值，开门比较和 D61 定向舍入均按原规则执行。[model_v2.py:832](src/mt5quant/prob/model_v2.py:832) · [model_v2.py:863](src/mt5quant/prob/model_v2.py:863)

`p_nofill` 的位等已在 `fda2010` 修掉。在 `[0,1]` 内，上式就是现有的绝对容差 `1e-9`，`0.83/0.17` 的差为约 `2.78e-17`，已有正向用例。**现在要补的是两边各自的概率域检查**。当前构造器单独检查了 `p_fill`，对 `p_nofill` 直接做差，`NaN` 或接近零的负数能绕过这一行。两者成对出现时均须为非布尔有限数且在 `[0,1]` 内，然后再核互补关系。[model_v2.py:1433](src/mt5quant/prob/model_v2.py:1433) · [test_prob_model_v2.py:1188](tests/test_prob_model_v2.py:1188)

### B．T237-4 的六项

**6．维持。第 `i+K` 根有触发时，最终原因固定为 `A0_already_holding`。** 该根结束上一段目标仓位，信号强制为零，状态机忽略该根的新开仓触发。这个原因码表达的是“本段占用开仓资格”。归零根没有触发就没有时点行。有触发则照常入分母，仓位是否已实际归零由仓位重放记录。无需增列 `A0_forced_zero_trigger`。[level_decision_v2.py:680](src/mt5quant/strategies/library/prob/level_decision_v2.py:680) · [decision_v2.py:654](src/mt5quant/prob/decision_v2.py:654)

**7．维持。T236-c 不增设“落选或冲突候选的反事实执行与盈亏”记账。** `V2DecisionRun.opportunities` 继续每个 `enter_<动作>` 恰一条，取选中的代表键。同键别名保留候选行，执行机会只记一次。落选和冲突仍可从全候选时点表还原。另有一项已经签过的义务：T236-c 须在看结局前，为白名单放行且进入标签流程的每个触发登记计划行。**训练分母不能从 `enter` 记录倒推**，落选本身也不能编码成 `confirmed_nofill`、零收益或 purge。四层表加这一条范围说明即可。[level_decision_v2.py:699](src/mt5quant/strategies/library/prob/level_decision_v2.py:699) · [round-6 四层表:83](docs/reviews/2026-12-01-pline-round6-codex-ruling.md:83) · [T236-a 计划日 P1:221](docs/research/d61-v2-t236a-plan-2026-12-01.md:221)

**8．维持。按 `decision_start` 起、白名单过滤前有触发的 bar 建时点表。** 同一张卡、同一根上多个候选只计一个时点。预热触发留表但不入合格分母，预热后的触发入分母。只剩目录外候选且无更高优先原因时记 `A0_no_trigger`。全程安静的 bar 不增加 A0 计数。时间加权空仓率用观察窗内逐根重放的实际仓位算，有自己的分母。[level_decision_v2.py:676](src/mt5quant/strategies/library/prob/level_decision_v2.py:676) · [p2v2_synthetic.py:664](tests/p2v2_synthetic.py:664) · [test_t237_4_acceptance.py:1012](tests/test_t237_4_acceptance.py:1012)

**9．改。新写 `opportunity_id` 冻结为 `opp:tk-v1:<64位小写SHA-256>`。** 哈希输入是经 `trade_key()` 校验、规范化后的 **15 个具名字段**。用 `trade_key_to_dict()` 转对象，再按 `artifact._canonical_bytes` 的 UTF-8、键排序、紧凑 JSON 规则编码。两个时间字段统一为 UTC `Z`，数值型 `sl_rule/tp_rule` 的正负零统一写 `0.0`，从而与已有键相等语义一致。代表动作名、局面、成交根、标签和模型 SHA 都不额外入 ID。同键换代表仍得同 ID，品种、入场政策或等待规则变化则得不同 ID。当前可读串缺少这些区别。[decision_v2.py:228](src/mt5quant/prob/decision_v2.py:228) · [model_v2.py:1106](src/mt5quant/prob/model_v2.py:1106) · [artifact.py:24](src/mt5quant/prob/artifact.py:24) · [level_decision_v2.py:822](src/mt5quant/strategies/library/prob/level_decision_v2.py:822)

T236-c 同时冻结写入与联结规则。机会构造时核 ID 与完整键相符，标签和计价引用同一 ID。旧报告按原格式读取。需要跨版本联结时，从旧机会记录携带的完整 `trade_key` 建映射，单凭旧字符串无法可靠转换。[model_v2.py:1156](src/mt5quant/prob/model_v2.py:1156) · [model_v2.py:1590](src/mt5quant/prob/model_v2.py:1590)

**10．改。T237-5 对 v2 统一逐文件文本哈希，入口模块与整个闭包分别绑定。** 逐个源文件按 UTF-8 解码，`CRLF` 和单独 `CR` 统一为 `LF`，再以 UTF-8 编码取 SHA-256。`strategy_sha` 必须等于 `experiment_fingerprint.components.code.files` 中**策略类定义模块那一项**。显式传入的 `__fit__.strategy_sha` 也要复算核对。指纹继续收齐传递依赖，文件键用仓库相对 POSIX 路径。仅依赖文件变化时，整个实验指纹应变化，入口模块的 `strategy_sha` 可以相同。[level_decision_v2.py:458](src/mt5quant/strategies/library/prob/level_decision_v2.py:458) · [level_decision_v2.py:1000](src/mt5quant/strategies/library/prob/level_decision_v2.py:1000) · [cards.py:846](src/mt5quant/research/cards.py:846)

当前 `experiment_fingerprint` 用 `p.read_bytes()`，且路径来自 `resolve()`。上述改法必须走**版本化的 v2 推导**，已有 v1 六维指纹仍按原算法复算。T78 验两个检出根、LF/CRLF 等价、依赖漂移、入口哈希不符和闭包缺失。`bt.py::_verdict_code_identity` 继续单列运行身份，摘要取三条路径的 Git tree/blob 与日历成分，提交号另存作溯源。[gate.py:405](src/mt5quant/research/gate.py:405) · [live_runner.py:369](scripts/live_runner.py:369) · [bt.py:1592](scripts/bt.py:1592)

**11．改校验，维持模型声明为决策依据。** 当前 fit 确实把类常量写入模型，装载器也确实读出 `features.warmup_bars`。但 `with_model_v2` 核了 `features.names` 和 `unavailable`，**没有核预热根数与卡常量相等**。fit 的筛选也只看特征是否已经可用。若特征在卡声明的预热期内提前就绪，该触发可以进入标签与成本。这两处使评审所称的三角核对尚未闭合。[level_decision_v2.py:361](src/mt5quant/strategies/library/prob/level_decision_v2.py:361) · [level_decision_v2.py:409](src/mt5quant/strategies/library/prob/level_decision_v2.py:409) · [level_decision_v2.py:529](src/mt5quant/strategies/library/prob/level_decision_v2.py:529) · [level_decision_v2.py:550](src/mt5quant/strategies/library/prob/level_decision_v2.py:550)

令 `W = features.warmup_bars`。同一卡版本装载时要求 `W == FEATURE_WARMUP_BARS`，不符即拒。fit 按**原始触发 bar 下标**筛 `bar >= W`，再检查特征就绪，标签与成本共用此筛选。决策端按模型 `W` 执行 `i < W` 预热，`i >= W` 的故障走 round-6。合成验收须含“特征提前就绪但仍在 `W-1`”、`W` 边界、模型与卡不符三例。现有 fit 正例把 `train_end` 放在下标 2099，应给它留出预热后且满足 purge 的训练触发。[round-6 裁决:75](docs/reviews/2026-12-01-pline-round6-codex-ruling.md:75) · [test_t237_4_acceptance.py:1090](tests/test_t237_4_acceptance.py:1090)

### C．类型与建议项

**12．改。对外统一 `YYYY-MM-DD` 字符串，T236-c 的 `PlanRow` 行生产适配器负责转整数。** 唯一日期来源是 `signal_bar_open_utc` 先转 UTC 后的开盘日期。发送给现核时固定用 `date.fromisoformat(day_id).toordinal()`，反向用 `date.fromordinal(i).isoformat()`。所有局面、动作共用这套映射，禁止各格各自从零编号。核继续接受原有的非负整数，已有核内合成编号也无需迁移。现有跨时区手例 `2026-12-02T03:00:00+05:00` 对应外部 `2026-12-01`、核内 `739951`。另在适配器验“信号根与后续决策或成交跨 UTC 日”，以便发现误取后者日期的回归。[model_v2.py:1161](src/mt5quant/prob/model_v2.py:1161) · [d61_v2a.py:152](src/mt5quant/prob/d61_v2a.py:152) · [test_prob_model_v2.py:1017](tests/test_prob_model_v2.py:1017) · [T237-4 评审:72](docs/reviews/2026-12-01-t237-4-review.md:72)

**13．两份评审的十条建议逐条处置。** T237-3 以 §11 对 `fda2010` 的增量确认为准，原 §7 记录的是修补前的发现。[2026-12-01-t237-3-review.md:119](docs/reviews/2026-12-01-t237-3-review.md:119)

| 建议 | 时点裁决 | 主会话执行口径与依据 |
|---|---|---|
| T237-3 S1 | **不改，已落实** | `fill_status="unknown"` 已强制 `outcome_if_filled=None`，直接构造已有正反用例。[model_v2.py:1322](src/mt5quant/prob/model_v2.py:1322) |
| T237-3 S2 | **不改，已落实** | 互补概率已用 `1e-9`。第 5 项新增的是 `p_nofill` 自身的类型和范围检查。[test_prob_model_v2.py:1188](tests/test_prob_model_v2.py:1188) |
| T237-3 S3 | **不改，已落实** | 行值已更正为八项，`schema_version=True` 已走类型错误文案。[model_v2.py:469](src/mt5quant/prob/model_v2.py:469) · [model_v2.py:630](src/mt5quant/prob/model_v2.py:630) |
| T237-3 S4 | **不改，已落实** | 实现文档已分别记载初版 104、修补后 107。这是原评审记录的结果。[t237-3-schema-v2-2026-12-01.md:119](docs/research/t237-3-schema-v2-2026-12-01.md:119) |
| T237-3 S5 | **不改，已落实** | 已改为扰动 `se_win`，能单独检出 D40 双写不一致。第 5 项放宽浮点校验后仍须保留这个超差反例。[test_prob_model_v2.py:687](tests/test_prob_model_v2.py:687) |
| T237-4 S1 | **现在改** | 修实现文档。基准 bar 2301 只剩目录外候选，但处在 2296 起的持仓段，最终为 `A0_already_holding`，基准 `A0_no_trigger` 计数为零。[t237-4-strategy-v2-2026-12-01.md:93](docs/research/t237-4-strategy-v2-2026-12-01.md:93) · [test_t237_4_acceptance.py:1021](tests/test_t237_4_acceptance.py:1021) |
| T237-4 S2 | **现在改** | 在策略决策入口构造可辨认的 `cell/parent/action` 三档，断言候选及序列化后的 `quote.layer`。至少覆盖 `n == min_cell`、稀疏格回父层、父层缺席回动作层。预期取独立夹具和真实 lookup 顺序，避免用 `_lookup_layer` 自证。[tables.py:164](src/mt5quant/prob/tables.py:164) · [level_decision_v2.py:217](src/mt5quant/strategies/library/prob/level_decision_v2.py:217) |
| T237-4 S3 | **现在改** | 持仓根和强制归零根都传 `fault=i in snap.fault_bars`。分别验两例：白名单内故障候选行记 `A0_feature_unavailable`、无报价，最终行仍记 `A0_already_holding`，分母照计。这样 T236-c 与 T78 都能信任候选行。[level_decision_v2.py:680](src/mt5quant/strategies/library/prob/level_decision_v2.py:680) · [level_decision_v2.py:747](src/mt5quant/strategies/library/prob/level_decision_v2.py:747) |
| T237-4 S4 | **不改** | 抽取 V1/V2 公共基类会扩大旧路径的行为回归范围，本次接口冻结没有这项依赖。[2026-12-01-t237-4-review.md:88](docs/reviews/2026-12-01-t237-4-review.md:88) |
| T237-4 S5 | **T237-5 前改** | 将恒抛的 `with_model` 返回注解改为 `typing.NoReturn`，保留显式拒绝。它属于装载入口类型契约，T236-c 无需等待。[level_decision_v2.py:418](src/mt5quant/strategies/library/prob/level_decision_v2.py:418) |

### 实际命令与限制

本次通过本机非交互管道执行了以下命令，同类读取合并列示。

- `Get-Location | Select-Object -ExpandProperty Path`、`Get-ChildItem -Force -Name` 各一次。
- `rg --files` 按文件名筛选两次。`rg -n` 检索指定文档、源码和测试文本 25 次，部分输出用 `Select-Object -First/-Last` 截取。`Get-Content -LiteralPath … -Encoding utf8` 配合内存行号切片读取 27 次。
- `git --no-optional-locks log -1 --format='%h %d %s'`，以及 `git --no-optional-locks log -n 7 --format='%h %s' -- <两份实现和两份评审的路径>`。
- `python -I -B -S -` 一次，仅用标准库在内存复核互补概率误差、`NaN` 和轻微越界的比较、UTC 日期序数往返、JSON 正负零表示。

**没有越出限制。** 本次未写文件、提交、切分支或改动工作树，未下载、联网、连接 MT5 或远程终端、操作计划任务。未打开行情数据、真实模型或台账实例，未运行项目代码、测试套件、回测或研究任务，未计算收益。
