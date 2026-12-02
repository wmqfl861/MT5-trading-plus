# 2026-12-02（UTC）· T236-c 独立规格审：**签出**——参考实现与接口规格按裁决与 T237 规格成立；`d61.frozen` 白名单与 `denominator_id` 命名按裁决自身流程保持「提案待签」；生产端五项清单点对齐全；无阻断项，附四条非阻断修正随生产端落实

- **审人**：P 线独立规格审（未参与 T236-c 实现）。**对象**：分支 `t236c-sparse` 顶 `c183254`（= 实现三提交 `41b348e`/`48d9568`/`1a99830` + 回填 `425df0c` + 合并 main `b87919b`；开始前核 HEAD 相符、`git status --porcelain` 为空）。
- **依据原文**：codex 2026-12-02 并行开工裁决（「T236-c 现在开工」行与「T237-5 的延后原因和放行边界」）；12-01 T237 待定问题裁决第 2、4、9、10、12 项；T237 规格 §7 与 round-6 四层字段表；T236-a 方案 v3（blob `15c38f2a…`）§2.1/§5/§6.1/§8.1；U3 登记（blob `e0859168…`）§1.2。基线 blob 两枚均独立复核相符；`model_v2.py`/`decision_v2.py`/`d61_v2a.py`/`artifact.py` 在 `b742ef1` 与 main `b87919b` 逐字节相同（blob 核对），字段对照对两个基线同时成立。
- **结论**：规格审**签出**。裁决验收口径的每一条都在实现与测试里成立并经独立复算/对抗核验；接口文档对 main 现状的读码结论逐条属实；「提案」性质的三处（§4 白名单、`denominator_id` 命名、D-1 词表处置）正是裁决自身规定的待签流程，不构成偏离。四条非阻断项（§7）随「待主会话落实」清单处理。

## 1. 手算向量独立复算

复算工具：标准库 `hashlib`/`json`（`python -I -B -X utf8`），规范化串从接口文档 §3.2 与测试常量逐字节取，不经被测代码。

| 向量 | 复算输入 | 复算 SHA-256 | 实现者声明 | 结果 |
| --- | --- | --- | --- | --- |
| 向量 1（全 ASCII） | `CANON1` 规范串（UTF-8） | `118fb15cb245820f1ecfae9cc02bda2281c60cd86e387f1a8c32e712f14df571` | 同 | **相符** |
| 向量 2（非 ASCII，`entry_rule_hash` 含中文） | `CANON_UNICODE` 规范串 | `dad6e5b49c427bc28be1d07244da7e700390d1e1bff5485e3f287091a808e925` | 同 | **相符**（钉 `ensure_ascii=False` 成立） |
| 第三向量（审人自构：`symbol=EURUSD`、`entry_kind=pending`、微秒时间 `…22:05:09.000123Z`、`side=-1`、`sl_rule` 传 int `2`） | 经 `canonical_trade_key_fields` 归一 | `sl_rule` int 2 ≡ float 2.0（归一为 `2.0`）；`+0.0`/`−0.0`/int 0 同键且 ≠ 非 0 键（编码折叠为 `0.0`）；aware datetime、带偏移串（含 `+05:30`）与 Z 串同键；微秒差 1µs 成异键；无亚秒归一不带小数节 | 与实现所述等价类一致 | **相符** |
| `denominator_id` 手例 | `json.dumps(["2027-01-04","2027-01-05"], ensure_ascii=False, separators=(",",":"))` 的 SHA-256 前 16 位 | `d61c-days-v1:87d9aaf7c6519a54` | 实现对同一输入同值；与顺序无关、去重、增删一日即变 | **相符** |

## 2. 边界对抗（`git archive c183254` 临时副本，审人自写探针 246 断言；副本已删）

| 组 | 断言数 | 结果 | 要点 |
| --- | --- | --- | --- |
| N 网格 | 15 | 全过 | 0/3/98/101/−1/−100/True/False/1.0/99.0/"99"/None 全拒；1/2/99/100 收；16 条件两次调用逐项相等；非条件对象 TypeError、真条件越界 N/H ValueError、坏起始日拒 |
| H 档 | 15 | 全过 | "HOM"/"Hom"/"hom "（尾空格）/50/"4"/200.0/4.0/True/False/None/[200] 全拒；hom/200/40/4 收 |
| 回退层骑边 | 5 | 全过 | cell=99、parent=99 → action；cell=100 → cell；cell=99+parent=100 → parent；cell=98+parent=99 → action；池可见 0 → none（父层恰在 100/99 两态的自构样本） |
| 缺一日让位 | （并入上行） | 过 | 100 计划、1 purge → 可见 99，父层 100 可见接住 → parent；父层 99 → action |
| 跨 UTC 日 | 5 | 全过 | `2026-12-02T03:00:00+05:00` → 外部 `2026-12-01`、核内 `739951`、往返一致；信号 12-01T23Z + 决策 12-02T00:30Z 探测 True 且 day_id 仍取信号根日 |
| 时间格式 | 16 | 过（附记录性行为） | naive `2026-12-01T13:00:00`、`2026-12-01T12:00`、`20261201`、纯日期、空格分隔无偏移、尾随空格、越界月日、非串、空串全拒；**带偏移的空格分隔串与基本格式带偏移串被接受**——与 main `decision_v2._normalize_timepoint` 同语义（fromisoformat 3.11+），归一后同一 Z 键，非缺陷（接口文档已声明同语义） |
| day_id 严格性 | 14 | 全过 | `2026-12-1`、`20261201`、`2026/12/01`、前导空格、**尾随换行**、带时刻、`2026-02-30`、`0000-01-01`、int、None 全拒（正则 + isoformat 往返双闸，换行闸住 `$` 锚的例外）；ordinal 边界 1/3652059 收、0/3652060/bool 拒 |
| 计划行/结算防线 | 40 | 全过 | row_id bool/负/浮点/越界/字符串拒；重复结算、缺失行再结算/再标记拒；缺失原因词表恰三条、词表外/None/空/大写/int 拒；register 词表外局面/动作/特征/大写变体拒；同格同日异特征拒、同特征多行合法且冲突不破坏特征记录；审计认出无计划行键且原样保留对象、不建行、键形/日期格式/非书参数拒 |
| 毛 R 与支持 | 17 | 全过 | 手例 (−90−5−5)/100=−1.0R、(−90−10+2)/100=−0.98R；风险 ≤0/bool/非有限拒；支持闭区间端点过、越界（含 4.000000000000001）拒且带原值；非有限/缺结局/下端>上端的支持契约拒 |
| 成本分子分母 | 17 | 全过 | 空/空序列/负/NaN/bool/字符串/坏键/带时刻键/字符串序列全拒；D1 三信号 .05 + D2 一信号 .07 → 分子 .12、分母 2、c=.06、日序排序；denominator_id 空集拒、去重、独立 hashlib 手例对上 |
| 机会 ID 拒绝面 | 44 | 过（含 1 处松懈，见 §7-N1） | 缺一字段、多一字段、None/空串值、bool 顶 side/sl_rule/horizon、side 0/2、NaN/Inf/空串规则值、naive 时间、词表外与大小写变体 entry_kind、非映射输入、生产端与 verify 同拒全过；ID 串 `opp:tk-v2:`/63/65 位/非 hex/大写哈希/大写前缀/错分隔符/空哈希段/前后空白全拒；**`opp:tk-v1:<64hex>` 尾随换行被 classify 判为 v1（松懈 N1）**；`opp;`、前导空格、全角冒号、`opportunity:` 归 legacy（按文档规则，且不与真 v1 串碰撞）；空串归 legacy（记录 N2） |
| verify/桥/联结 | 19 | 全过 | 同函数既产又核正例过、扰动 horizon/symbol/短串/异 ID/非 str 拒；桥 legacy→v1、同一旧 ID 绑两键拒、绑同键两次合法、空桥合法、桥键带 opp: 前缀拒；join 容忍 int/float 归一、字段子集/缺一/超集/空桥拒；`full_key_tuple` 按 15 字段序 |
| `d61.frozen` 白名单 | 39 | 全过 | 正例过、int 归一 float；额外键/缺 center/缺 radius/字符串/bool/dict/list/NaN/Inf/−Inf/空 dict/None/list 值全拒；`v2a-k9`/空串/大写版本/None/int/tuple 版本外全拒；精确手例 .75/.75/.25/a=−2 → lower=guard=.5 位等；lower_gross 差一 ulp（上下两向）拒、frozen.guard 差一 ulp 拒、不供 lower_gross 仍核 guard 自洽；a 压过复算值取 a；support_a NaN/bool 拒；D=400 九位显示值量级 ≈ −.042020065（|差|≤1e-9）但过不了位等门（印证方案「不能拿显示小数判逐位相等」） |

## 3. 规格对照三态表

对照口径：12-02 裁决 T236-c 行 + T237-5 放行边界段；12-01 裁决第 2、4、9、10、12 项；T237 规格 §7、round-6 四层字段表（逐字段对 `git show main` 的 `model_v2.py`/`decision_v2.py`/`d61_v2a.py`/`artifact.py` 实际定义）。

| 条 | 口径 | 状态 | 核验 |
| --- | --- | --- | --- |
| 1 | `N∈{1,2,99,100}×H` 边界（T236-a §8.1 c + K18） | **一致** | 网格 16 条件确定序、四边界值收、其余全拒（§2 对抗） |
| 2 | 按信号根 UTC 开盘日**事前**建计划行（P1/P2） | **一致** | `register` 签名无结局落点；跨 UTC 日仍取信号根日；同格同日异特征拒（核前置同款，`d61_v2a._validate` 对读确认） |
| 3 | 日期到 ordinal 唯一转换（第 12 项） | **一致** | `date.fromisoformat(...).toordinal()` / `date.fromordinal(...).isoformat()` 与裁决逐字同；手例 739951；严格 `YYYY-MM-DD`；跨 UTC 日探测在 |
| 4 | 缺失语义三情形（P3/裁决③） | **一致** | 行保留 (None,None) 不删；结局有计划行无 → IndexError + 审计函数不事后建行；同日多信号各记一行、日计一个计划日（`counts()` 与核 `_aggregate` 口径逐条对读一致） |
| 5 | 毛 R（S3 对账式） | **一致** | `扣费前毛利 = gross + slippage_cost + spread_cost`、`净 = gross − commission + swap`（与 T236-a S3 及 `engine_a.Trade` 读码结论同）；手例复算相符；支持契约闭区间越界即停不裁剪（核 `_validate` 现状同款） |
| 6 | 同机会日等权成本分子分母（第 4 项） | **一致** | 分子=逐日平均成本之和、分母=UTC 日数、c 可复算、行权 .055 口径证不同；`denominator_id` 由确切日集合复算对上；`n` 留计价层、产数归 T236-g 均照录 |
| 7 | 四层字段与 T237 对齐 | **一致** | 机会层 14 项、标签层 11 项、计价层 17 项、模型层 D40/D61/cost/support 逐字段与 `model_v2.Opportunity/LabelRecord/PricingRecord` 及 `decision_v2.TradeKey`（15 字段定义序完全一致）对读无冲突；`link_records` 已在（ID 位等核对） |
| 8 | 冻结机会 ID 联结规则（第 9 项） | **一致** | `opp:tk-v1:<64 位小写 SHA-256>`；恰 15 具名字段、缺一多一 None 拒；编码= `artifact._canonical_bytes` 同参规范 JSON（逐参对读相同）；时间折叠、±0→0.0、int→float、`allow_nan=False`；同函数既产又核；旧串 legacy 原样保留；跨版联结凭完整键、拒子集 |
| 9 | 按版本 `d61.frozen` 白名单（第 2 项） | **规格未定 → 提案待 codex 签（裁决自身流程，非偏离）** | 键集/类型/单位/空值条件、复算式（与核 cell/parent 冻结公式同形）、双路径位等、额外与缺失键均拒、`created_utc` 不入键集、只存 `lower_gross` 仍合法、合成例 center/guard 不自行升格——第 2 项各要求逐条有着落；签前 `_validate_d61` 不动（清单②） |
| 10 | v2 代码身份指纹（第 10 项） | **规格未定 → 不在本任务范围** | 归 T237-5（裁决明示单走 D118）；接口文档未冒认，正确 |
| 11 | 合成条件的周末/交易日历过滤 | **规格未定** | 实现明示不做、归 T236-b 生成器侧（接口文档争议 5 已披露）；方案 §8.1 c 未明文，处置合理，待 b 侧裁定 |
| 12 | T237-5 放行边界（生产端/读端统一、旧报告仍可读、跨版联结凭完整键） | **一致** | §3 全覆盖；生产端落点按 D45 列清单（§6），本任务未改 `src/` 正确 |

## 4. D-1…D-6 裁定

| 编号 | 裁定 | 依据 |
| --- | --- | --- |
| D-1 | **真缺口 + 合理提案（非误读）**：P3 原文点名 `end_of_data`，main `model_v2.MISSING_REASONS=("purge","followup_incomplete")` 确无它（读码核对）；行生产侧与标签层的词表落点必须二选一（扩词表保 P3 区分，或适配器映射 `purge`）。参考实现自持三原因词表自洽，缺口只在行生产适配器落 `LabelRecord` 时物质化。归清单④随本审定案 | `d61-v2-t236a-…md` §6.1 P3；`model_v2.py:114` |
| D-2 | **勘正属实（非缺口）**：`cf061b4` 提交主题即「合入 T237-4」，非 T237-2 本体；适配器字段现状以 main `decision_v2.py`/`model_v2.py` 为准——本审逐字段对读无冲突，且四文件在 `b742ef1` 与 `b87919b` 逐字节相同 | `git log cf061b4`；blob 核对 |
| D-3 | **保持正确（非缺口）**：`ActionQuote.pending_marginals` 是适配器侧旁注；计价层确无落点（`PricingRecord` 17 字段读码核对），只有两边际 → `A0_pending_unpriced`（裁决③原文同款） | `model_v2.py` PricingRecord；round-6 ② |
| D-4 | **保持正确（非缺口）**：`ny_hour`/`weekday` 是时点元数据，四层冻结字段表（round-6）不含它们；本稿未新增，正确 | round-6 四层表 |
| D-5 | **保持正确（非缺口）**：`TradeKey` 15 字段读码核对确无 `signal_bar_open_utc` 落点；`Opportunity` 携带它（名字分歧②已冻结），实现未改键结构 | `decision_v2.py:216`；`model_v2.py:1134` |
| D-6 | **保持正确（非缺口）**：核 `d61_v2a.PlanRow.day_id` 是非负 int、行词表 S1/S2×A1/A2×f0/f1/na、同 (局面,动作,日) 特征冲突即拒——参考实现照录且转换归行生产适配器（清单④） | `d61_v2a.py::_validate` |

## 5. 生产端清单审（「待主会话落实」五项）

| 项 | 点位核对 | 意见 |
| --- | --- | --- |
| ① 机会 ID 生产端/读端统一（`Opportunity.__post_init__` 加格式+完整键核验） | 点对：main `__post_init__` 现只 `_require_str`（读码核对）；`link_records` 已在无需改 | **是 T237-5 接线前置，排第一正确**。附 N3：清单给的捷径「`trade_key_to_dict()` + `artifact._canonical_bytes` 复算同一字节」**不会折叠 ±0**（`trade_key()` 经 `_require_finite` 得 float，`-0.0` 原样进 JSON 字节）——§3 的 ±0→`0.0` 规则必须显式随迁，否则与 sparse.py 向量不同键。建议生产端直接采纳 §3 全规则或补一行 `+ 0.0` 折叠 |
| ② `_validate_d61` 白名单收紧 | 点对：main 现 frozen 键任意字符串、值允许有限**字符串**、无版本键集、无位等核（读码核对） | 待 codex 签 §4 后落；与 wald 全空路径（frozen 必 None）不冲突的提醒在 |
| ③ `_validate_cost`/`cost_pair` 日权必填 numerator/denominator | 点对：main `_keys(entry, ("c","n","source"))` 恰三键（读码核对）；`PricingRecord.denominator_id` 现确为自由 str（`_require_str`） | 「禁 c*n 补造」「weighting=="row" 沿用」与第 4 项原文同款；命名按 §2.5 提案核或主会话另定（保持可复算对上即可——接口文档已声明这点） |
| ④ 行生产适配器（day_id 转换、缺失原因词表、核形行接 `estimate_v2a`） | 点对：`d61_v2a.PlanRow.day_id` 非负 int；`estimate_v2a` 入参即核形行 | D-1 的裁定随此项；跨 UTC 日探测（§2.2）也在此落 |
| ⑤ 旧报告读端与完整键桥 | 点对：classify/bridge/join 参考实现已给；main 无既有 opp: 读端（机会 ID 现为自由非空串） | 顺序合理（⑤ 依赖 ① 的函数落 src） |

**完整性**：未发现遗漏的生产端改动面。`artifact._canonical_bytes` 与 §3 编码逐参相同（无需改 artifact）；`link_records` 无需改；标签/计价层 ID 经 `link_records` 位等核对即可，无需各自重算哈希。建议清单随落时带走 §7 的 N1（正则锚）、N3（±0）两条修正。

## 6. 阻断/非阻断清单

**阻断**：无。

**非阻断**（随生产端清单处理，不挡签出）：

- **N1**：`classify_opportunity_id` 对 `opp:tk-v1:<64hex>` + 尾随换行判为 `("v1", <带换行哈希段>)`——`_HEX64_RE` 的 `$` 锚在尾换行前也匹配，接口文档「其余一律拒绝」的自述在此一例未闭环。verify/join 两道真门仍 fail-closed（实测拒），影响限于 classify 的路由层。生产端第①项移植时改 `re.fullmatch`/`\Z` 锚（参考实现如修同款一行）。
- **N2**：空字符串按文档规则归 legacy，`bridge_legacy_to_v1` 会接受 `("", 完整键)` 建桥——旧 ID 侧无最低格式闸。属上游数据质量闸，建议生产端建桥处拒空串/纯空白。
- **N3**：清单①的 `trade_key_to_dict()` + `_canonical_bytes` 捷径缺 ±0 折叠（见 §5①）——§3 规则为准。
- **N4**（记录性）：`PlanBook` 支持契约允许 `lo == hi`（`下端 ≤ 上端`），核 `d61_v2a` 要求严格递增（`lo >= hi` 即拒）；参考实现较核宽松，仅合成域参考用，生产适配器落核前按核口径。另记录：带偏移的空格分隔/基本格式时间串被接受，与 main `_normalize_timepoint` 同语义（非缺陷）。

## 7. 测试与守卫

- 四套件（互斥包装前台串行，一次运行）：`tests/test_t236_sparse.py tests/test_t209_terminal_guard.py tests/test_t217_static_gate.py tests/test_repo_hygiene.py` → **81 passed, 3 skipped in 17.13s**（墙钟 19s；等锁约 0——无等待行；skip = 本机无 ruff 的 T217 三项）。运行带 `-p no:cacheprovider` 与 `PYTHONDONTWRITEBYTECODE=1`，运行后 `git status --porcelain` 仍为空、工作树无本次新写文件（库内既有 `__pycache__` 为实现者更早运行所留，未动）。
- `test_t236_sparse.py` 恰 32 个用例函数；父版红档（`docs/reviews/probes/2026-12-02-t236c-parent-red.txt`）内容与声称一致：父提交上整文件收集失败 `1 error in 0.72s`（`FileNotFoundError`），本机路径已换占位写法。
- 审人探针 246 断言（`python -I -B`，`git archive c183254` 临时副本，已删）：见 §2。

## 8. 哈希表（`git show c183254:<路径>` 原始字节）

| 文件 | blob | 字节 | SHA-256 |
| --- | --- | --- | --- |
| `scripts/research/t236/sparse.py` | `fb6fa7e5ae911421f782fe552684269579456f42` | 38,470（799 行） | `a190d50c91142798779b80e5669129cede945a08769cc3a8b69aab95e2ac34b6` |
| `tests/test_t236_sparse.py` | `0d51d6e3b754d80831eb2595966dfe1bd1ce2b99` | 29,834（32 例） | `568c814a9aa78fbb906eeec41e3c67c4e73fb9621f22c3eee843eed7118a3cd0` |
| `docs/research/t236-c-interfaces.md` | `2fcd8312002dfd156c69cae416b912c00ab669d9`（= 回填提交 `425df0c` 后的审版；其 §8 自钉的首版 `1a99830` 字节 blob `bdaa2337…`、36,171 B、`e5e19d66…` 经独立复算**相符**） | 36,546（259 行） | `de97a61dbd75d93160cedf41943e85e13cd98185df8177b2ac878280ec58bba9` |
| `docs/reviews/probes/2026-12-02-t236c-parent-red.txt` | `6d7bc103b85db9ffb5864f6685a795339f6de42d` | 1,514 | `e955c9121cedfb83cc8a836ce78d9e7fb8b1d4e230fd7d702c8ef726f02823cb` |

实现者自报的 sparse.py 与测试文件两行哈希与本表逐字符相符。

**T217 钉死五文件**（gate.py `EXPECTED_ACCEPTANCE_SOURCE_SHA256` 清单）在 `c183254` 与 main 逐字节相同：`strategies/library/prob/level_decision.py`（`b81b1b39…`）、`prob/tables.py`（`52248e1e…`）、`prob/decision.py`（`705a7e05…`）、`research/candidates.py`（`fb788db8…`）、`validation/prob_mode.py`（`30da71bd…`）。

## 9. 审人执行过的命令与越界声明

`git rev-parse`（HEAD、分支、blob、`<提交>:<路径>`）、`git status --porcelain`（本任务书明确要求的工作树核对；非 codex 白名单场景）、`git diff --no-ext-diff --name-status main...HEAD`、`git log`（分支/单提交/单文件）、`git merge-base`、`git show <ref>:<具名文件>`（裁决、规格、方案、登记、`model_v2.py`、`decision_v2.py`、`d61_v2a.py`、`artifact.py`、`gate.py`、`pyproject.toml`、四个新文件、钉死五文件）、`git archive c183254 | tar -x`（%TEMP% 副本，用后已删）、`git grep 钉死五文件 main -- docs/ tests/ pyproject.toml`、`git config user.name/user.email`（只读取）、标准库 `python -I -B -X utf8`（向量复算与探针）、互斥包装 pytest 一次（前台）。**写入仅本记录文件及其提交**；未改任何代码/测试/配置；未推送、未合并、未改 git 配置；未结束任何进程；未读真实行情/台账/锁箱/留出段、未连终端、未联网、未 `pip install`；`src/mt5quant/prob/` 零改动。无越界。

## 10. 审后修正增量复核（2026-12-02 UTC；只核修正提交 `3c9909a`→`4bf2941`→`99e1780`，不重审全量）

**一句话结论：增量复核通过**——N1/N2 修正恰如规格审 §6 所列、只有这两处行为改动、父红绿闭环属实、对抗 49 断言全过、文档随迁与哈希回填属实、四套件 114 过 3 跳；修正后维持签出。

**复核对象链**：`fe66ed6`（本记录）→ `a2eb323`（合并 main `9a1ff58`，带入 T217 F401 守卫与日志/STATUS，与本任务四文件无交集——`git diff` 对本任务文件核对为零改动）→ `3c9909a`（只加两条测试，+22 行）→ `4bf2941`（`sparse.py` 修 N1/N2 + 接口文档 §3.3/§8/§10 随迁 + 新红档）→ `99e1780`（哈希两行回填，`git diff 4bf2941 99e1780 --stat` 恰 2 行）。

**修正 diff 要点**（`git diff a2eb323 99e1780 -- scripts/research/t236/sparse.py`，仅两处）：

| 处 | 修正 | 核验 |
| --- | --- | --- |
| N1（原 `sparse.py:645` `_split_v1`） | `_HEX64_RE.match` → `_HEX64_RE.fullmatch`（整段精确匹配，附注释） | 无签名/导入/其它行为改动；`opp:` 前缀路由与大小写变体处置不变 |
| N2（`bridge_legacy_to_v1`） | `kind` 核后加 `if not legacy_id.strip(): raise ValueError(...)`（与「绑两键」同型），docstring 随迁 | 非 str 仍先经 classify 的 TypeError；非空白旧串原样保留、不规范化 |

**父红复现**（审人在 `git archive 3c9909a` 的 %TEMP% 副本、互斥包装前台复跑两条用例）：`2 failed in 0.82s`，两条均 `Failed: DID NOT RAISE ValueError`（N2 停在 `tests/test_t236_sparse.py:572`，与红档行号一致；N1 停在其 `pytest.raises`）；副本的 `sparse.py` 经核为修前字节（SHA-256 `a190d50c…`、645 行仍是 `.match`、无 `strip()` 闸）。红档 `docs/reviews/probes/2026-12-02-t236c-n1n2-parent-red.txt` 与本次复现相符（红档自报 `2 failed in 0.92s`、等锁约 800 秒；审人本次等锁约 756 秒）。

**对抗表**（审人自写探针，`git archive 99e1780` 的 %TEMP% 副本，49 断言全过；副本已删）：

| 组 | 断言数 | 结果 |
| --- | --- | --- |
| N1 尾随字符 | 12 | 全过：`"\n"`/`"\r\n"`/`"\r"`/`" "`/`"\t"`/`"\x0b"`/`"\x0c"`/`"\u00a0"`/`"\u2028"`/`"  \n\t"`/`"x"`/`"\x00"` 全部 ValueError 且不判 legacy（不混入旧串键空间） |
| 既有处置回归 | 10 | 全过：`OPP:`/`Opp:` 变体仍拒；`opp;`/`opportunity:`/前导空格仍归 legacy（既有设计）；63/65 位、非 hex、大写哈希、`tk-v2`、空哈希段仍拒；合法 v1 仍判 `("v1", <64hex>)`；verify 对尾随换行 ID 仍拒 |
| 向量不变 | 2 | 全过：两条手算向量 ID 逐字符不变（`118fb15c…`/`dad6e5b4…`） |
| N2 建桥空白闸 | 11 | 全过：`""`/`" "`/`"\n"`/`"\t"`/`" \t\n"`/`"\r\n"`/`"\u00a0"`/`"\u2028"`/`"\x0b"`/`"\x0c"`/`"   \n  "` 全拒 |
| N2 非空白保留 | 6 | 全过：`"  legacy-x  "` 原样保留为键（不规范化）、映射到正确 v1 ID、与 `"legacy-x"` 是两个不同旧 ID（同一桥两键共存、不误判绑两键）；带 `opp:` 前缀键、绑两键、非 str 旧 ID 既有防线不变 |
| join 不变 | 6 | 全过：完整键联结、int/float 归一容忍、字段子集/超集/空桥拒、`full_key_tuple` 15 元组序不变 |

**文档核对**：§3.3 新增两句与实现逐字相符（N1 整段精确匹配＋「其余一律拒绝」含尾随空白闭环；N2 空串/纯空白拒、非空白原样保留不规范化）；§8 提交表加 `3c9909a` 与提交 2 两行、哈希表「提交 2」两行经审人从 `git show 4bf2941:<路径>` 独立复算**逐字符相符**（见下表），回填提交 `99e1780` 恰只改这两行占位；§10 如实指向本记录 §6，N3 归生产端清单第 1 项、N4 归清单第 4 项的转述正确，32→34 例与「不改任何函数签名、不动 N3/N4」属实。

**测试计数与用时**（互斥包装前台串行）：父红复现 `2 failed in 0.82s`（等锁约 756 秒）；四套件 `tests/test_t236_sparse.py tests/test_t209_terminal_guard.py tests/test_t217_static_gate.py tests/test_repo_hygiene.py` → **114 passed, 3 skipped in 32.12s**（墙钟 64 秒，等锁约 0；34 例版 + 守卫；skip = 本机无 ruff 的 T217 三项）。运行后工作树 `git status --porcelain` 仍空；库内既有 `__pycache__`（01:51/01:53 +0800）为实现者更早运行所留，非本次写入。

**修正后哈希**（`git show 4bf2941:<路径>` 原始字节；`99e1780` 与 `4bf2941` 的两文件 blob 相同）：

| 文件 | blob | 字节 | SHA-256 |
| --- | --- | --- | --- |
| `scripts/research/t236/sparse.py` | `080e10f14b11dbc12a77121f34205b675a1b5bc7` | 39,015 | `a7ceb356912cf28d21d521854c71cb5710eeb64404ad1ee71bb2839529e7d8e3` |
| `tests/test_t236_sparse.py` | `a87b2eafeda507c618cd26d265264374ccd59bbe` | 30,965 | `1a04cd9fa7505d5456b561aa57c19f8193cc7d6509edd8200ba773454f81e753` |

实现者自报两行与本表逐字符相符。**增量复核后维持签出**；N3/N4 仍按 §6 归生产端清单随落。

## 11. 最终增量结论（2026-12-02 UTC；签名连续——本节由原规格审人出具，覆盖第一组 N1/N2 终态与第二组 D127 定向补件 S1–S5，对象分支顶 `f4a1bab`）

**一句话结论：签出。** 第一组（N1/N2 修正 `3c9909a`→`4bf2941`→`99e1780`）终态未回退（`fullmatch` 在终版 `sparse.py:654`、`strip()` 空白门在 `:771`，§10 结论继续有效）；第二组（D127 定向补件 S1–S5）逐句落实裁决三-1/四/六，父红五节全部由审人在各父副本逐节复现成功、终态绿、文档字段表同步；无阻断项，三条非阻断观察随生产端四批落实。

**复核链**：`49748a3`（§10）→ `e738035`（并入 main `974c52c`，带入 D127 裁决记录与蓝图行——与本任务四文件无交集，逐提交 name-only 核对）→ S1 `77d06b9`/`c88c6d5` → S2 `afd3485`/`1f2a060` → S3 `379a344`/`af65241` → S4 `edfc4fd`/`c82113a` → S5 `d4489da`/`053186b`（笔误修正）/`c2f8c43` → 回填 `f4a1bab`。每提交改动面仅 `scripts/research/t236/sparse.py`、`tests/test_t236_sparse.py`、`docs/research/t236-c-interfaces.md` 与红档（回填提交只动文档）；T217 钉死五文件在 `f4a1bab` 与 main 逐字节相同（SHA 独立比对）；`src/` 零改动。

### 11.1 逐项对照表（裁决 → 实现/文档 → 审核结果）

| 项 | 裁决要求（D127 三/四/六） | 实现与文档落点 | 结果 |
| --- | --- | --- | --- |
| S1 真实旧串识别与桥接 | 读码钉死真实模板；历史读入口按已知旧格式识别、原串保留、有对应字段时原样重建核对；`opp:tk-v1:` 坏哈希/尾随换行/大小写变体/未知 `tk` 版本拒绝不降级；缺完整键可展示不可联结；同串绑两键拒歧义；首批验收用主线旧写法合成报告走读端→建桥→与新输出联结 | 审人独立核 main `level_decision_v2.py:852-853`（全仓 `git grep "opp:"` 唯一写端）与 `LEGACY_OPP_ID_RE` 一致：卡版本段 `[^:\n]+`（生产端 `_require_card_version` `:995-1000` 只要求非空，空白合法）、时点段规范化 Z 串经 `normalize_z_time` 往返核、动作段 `A[1-4]`＝`V2_ALL_ACTIONS`（`:90`）、卡版本段不进 `tk-` 命名空间；`parse_legacy_opportunity_id` 给三元组；`classify` 真实模板判 legacy 原样保留（Unicode 原形——裁决六.1）、其余一切 `opp:` 串拒；桥收 `(旧串,键[,动作名])` 做原样重建核对（键的 card_version/timepoint_utc 按规范化 Z 串比对＋动作一致＋重建串逐字符相同）；§3.3 同步含生产行号 | **一致**（探针 67 断言含 22+ 条拒绝面；`test_synthetic_legacy_report_bridge_and_join_acceptance` 即裁决四首批验收的参考实现层） |
| S2 `mean_w` 口径订正 | 目标格全部计划日的等权毛均值（每计划日可见行取毛 R、缺失行取 `a`、按该日全部计划行求均值、再对全部计划日等权；回退层也取目标格）；「可见日毛均值」改正；与核对读确认一致 | `D61_FROZEN_MEANINGS` 签准含义表恰四键；白名单常量与 `recompute_lower_guard_from_frozen` docstring 换订正口径；§4 重写为签准稿。审人对读核 `d61_v2a._aggregate`（逐日缺失行计 `a`、该日全部计划行求均值、计划日等权、恒取 cell `:187/:188/:199/:251`）——订正后文字与核**一致** | **一致** |
| S3 四键类型与半径拒绝面 | 值只收有限 binary64；整数无损转换（\|n\|≤2**53）才收；布尔/字符串/null/容器/NaN/±Inf/溢出/有损整数拒；空/缺/多键拒；`radius>0` 条件（有目标计划日且支持严格递增）；`a` 取自支持契约不写死 `−2` | `_require_finite_binary64`；`frozen_whitelist_check`/`check_frozen_consistency` 加显式 `has_planned_days`/`support_strictly_increasing`（缺省 True=生产常态；显式关掉不放宽 planned_days≥1）；`a` 仍为参数（用例钉 a=−2 与 a=−1.6 随 a 变）；§4 记 D125 grep（两函数名在 tests/ 均只列本测试文件） | **一致** |
| S4 有符号零位等 | 两处 `!=` 改 8 字节比较（`struct.pack(">d")`）；差一 ulp、零符号位不同均拒；`down64` 各出口一次、精确零得 `+0.0`；只存 `lower_gross` 也须核版本 | `_bits64`；`check_frozen_consistency` 两处改位等（guard 锚＋lower_gross 双写）；`_directed_down(Fraction(0))` 得 `+0.0` 用例钉住；§4 位等行同步 | **一致** |
| S5 带实际核值的直存回退 | 直存路径核验（版本先核、`lower_gross` 有限、`a ≤ lower_gross ≤ max(b_o)`、不写死 `−2`、不要求持计划行/补四键/再跑估计器）；用核实际返回值写用例——双写不等则断言拒并写实测 ulp 差，相等则断言收；两路径截在 `a` 位等的正例 | `validate_direct_lower_gross`（版本门在 `frozen=null` 不豁免；支持契约三结局恰好覆盖、逐端点类型门）；核实际值经 %TEMP% 探针取自 main `d61_v2a`（只合成行）。审人探针独立复核：400 格核 lower/guard=`0x1.2e724f684da45p-7`、四键复得 `0x1.2e724f684da40p-7`、**实测 5 ulp** 与裁决手例逐位一致→双写拒、直存收；1 格双截 `a=−2.0` 位等→双写收 | **一致**（自报「与裁决手例逐位一致」属实） |
| 文档同步 | §1 D-1 标已裁；§2.5 签准口径；§4 签准稿；§3.3 真实模板；§5.3 `p_fill`；§6 改四批表；§9 争议 3/5 标已裁；新增定向补件小节 | §1 D-1 行、§5.5 D-1 行均标「D127 三-2 已裁，生产端落实归主会话」；§2.5 补 D127 三-3 全文；§3.3/§4 见上；§5.3 `p_fill` 行与 `denominator_id` 行补签准；§6 改 D127 四批表（含「第一批必须改 `LevelDecisionV2._build_opportunity`」、首批验收、v1 逐位回归合入门、T237-5 开工门）并给出原六项→四批收账映射；§9 争议 1–5 全部标注已裁/已签准；§11 新增五项小节 | **一致**（§5.2 `missing_reason` 仍写两值词表＝main 现状【读码结论】并指向 §5.5 已裁 D-1——与「待生产端落实」口径一致，非缺陷） |

### 11.2 父红复现与绿跑读数（审人在 `git archive` 各父副本独立复现；互斥包装前台串行）

| 节 | 父副本 | 复现命令（-k 选择器同红档） | 审人复现读数 | 红档自报 | 一致性 |
| --- | --- | --- | --- | --- | --- |
| S1 | `77d06b9` | `real_legacy_template or legacy_template_bridge or synthetic_legacy_report or legacy_without_full_key` | `4 failed, 34 deselected in 0.56s`（ValueError：真实旧模板被当非 v1 拒） | `4 failed … in 1.13s` | 相符 |
| S2 | `afd3485` | `mean_w_definition` | `1 failed, 38 deselected in 0.57s`（`assert None is not None`，行 734） | 同 | 相符 |
| S3 | `379a344` | `value_type_and_radius` | `1 failed, 39 deselected in 0.63s`（`DID NOT RAISE`，行 785＝父版接受 2**53+1） | 同 | 相符 |
| S4 | `edfc4fd` | `signed_zero` | `1 failed, 40 deselected in 0.58s`（`DID NOT RAISE`，行 847＝父版放行 −0.0 guard） | 同 | 相符 |
| S5 | `053186b` | `direct_store or core_values_double_write or clamp_at_a` | `2 failed, 1 passed, 41 deselected in 0.73s`（`assert None is not None` 行 927、`AttributeError` 行 971；clamp 用例按设计父版绿——红档已如实说明） | `2 failed, 1 passed … in 0.85s` | 相符 |

五节均为行为红（断言/抛出失败，非收集或导入错误），复现等锁：S1 约 426 秒、S2/S5 约 0、S3 约 11 秒、S4 约 6 秒。**绿跑**（工作树，互斥包装一次）：`tests/test_t236_sparse.py + test_t209_terminal_guard + test_t217_static_gate + test_repo_hygiene` → **124 passed, 3 skipped in 34.63s**（墙钟 51 秒，等锁约 0；44 例版＋守卫；skip＝本机无 ruff 的 T217 三项）——与自报 `124 passed / 3 skipped` 一致；运行后树干净。

### 11.3 审人探针表（`git archive f4a1bab` 副本，67 断言；副本用后已删）

| 组 | 数 | 要点 |
| --- | --- | --- |
| S1 正则拒绝面 | 24 | 卡版本带冒号/空段拒（四段歧义）；卡版本含空格/制表＝生产端合法字符→真实模板判 legacy 原样保留（对照 `_require_card_version` 只非空——审人首版预期误写、已按生产口径改正）；动作段空白与尾随空白拒；时点非规范九态（亚秒非 6 位/缺秒/偏移/基本格式/小写 z/空格分隔/非法月/非法时/7 位亚秒）全拒；`tk-` 命名空间四态（`tk-foo`/`TK-v1`/`tk-v1` 无哈希/`tk-v2`）全拒；A4 合法；非 ASCII 卡版本原形 |
| 桥歧义与重建 | 10 | 三元组建桥映射 v1；同串绑两键拒；重建核对（时点/卡版本/动作名不符各拒）；非模板串给动作名拒；二元组现行规则可用；四元组/单元素记录项拒；空串/纯空白拒（N2 不回退） |
| S2/S3 | 7 | 含义表恰四键、mean_w 计划日口径、docstring 无旧口径；2**53 无损收/2**53+1 拒；radius=+0.0 缺省条件拒、显式关掉不作要求 |
| S4 位等 | 5 | guard 存 −0.0 拒、lower_gross 存 −0.0 拒、同 +0.0 过、差一 ulp 拒（既有不回归）、`struct.pack` 位等语义对照 |
| S5 直存与 5 ulp | 21 | 直存接受核 lower（a=−2、max(b_o)=4）；版本门（v2a-k2/wald-v1/空/None）拒；复得值 `0x1.2e724f684da40p-7` 逐字符；**实测 ulp 差＝5**；5 ulp 例双写拒＋单供 frozen 拒；1 计划日格双截 a=−2 位等双写收；直存越界（>max(b_o)、<a）与缺结局支持契约拒 |

### 11.4 阻断/非阻断与自报核对

**阻断：无。**

**非阻断（观察，不挡签出）**：
- **O1** 接口文档两处旧指针滞后：§5.3 `weighting` 行仍指「§6 清单第 3 项」、§5.5 D-6 行仍指「§6 第 4 项」——§6 已改四批表，但 §6 末段有「原第 3 项→第三批、原第 4 项→第四批」的收账映射，可解；生产端落实时顺手改为「第三批/第四批」即可。
- **O2** D127 三-2（标签层词表扩 `end_of_data`）落在四批表的哪一批（§6 表内第四批提及、`model_v2.py` 改动本身未显式标注批次）——裁决原文亦未显式分派批次，随主会话排批时写明即可。
- **O3** `classify_opportunity_id` 对「前缀大小写变体＋真实模板形」（如 `OPP:P001-v1:…:A1`）按裁决「大小写变体拒绝不降级」处理（测试已钉）——生产历史读入口移植时保持同判。

**与自报不符之处**：无实质不符。自报的全部读数（父红五节、`124 passed/3 skipped`、`5 ulp` 与裁决手例逐位一致、三文件 blob/字节/SHA-256、44 例）经独立复算/复跑逐项相符；唯一勘误是审人自己探针首版对「卡版本含空白」的预期（生产端只要求非空，空白合法——实现正确）。

### 11.5 哈希表（`git show c2f8c43:<路径>` 原始字节；`f4a1bab` 的 sparse.py/测试 blob 相同，文档因自引用回填而异——终态文档 blob `47dc6464…`）

| 文件 | blob | 字节 | SHA-256 |
| --- | --- | --- | --- |
| `scripts/research/t236/sparse.py` | `846bcc33cf034f98e0288fb31243423d4ef36432` | 52,203 | `75e9df42035c206f3ea8a8162dfffc113a585571dfae71a62a10e6c424437202` |
| `tests/test_t236_sparse.py`（44 例） | `eac6c72085aefe2b0c3ba4b041666ca8619453d4` | 50,423 | `c423403a34ab75adbc41ad9013286dd0174d05759e5995a537eb2be8e7f0995b` |
| `docs/research/t236-c-interfaces.md`（S5 实现提交版） | `87011cef602ce1cde6b12236b1ea983b0e2654a7` | 62,839 | `84d3b14560c66943138d6a4aca0de7ea3462f476e041f5a710323729af0ac905` |
| `docs/reviews/probes/2026-12-02-t236c-d127-parent-red.txt` | `e97557a46b6db5b695421e120a445a32ec829e1d` | 15,551 | `fab81f6caa0128a193ae193083caca5c8bc0d65fb0c24db8b2a7a2811a28e23a` |

实现者自报终态三行与本表逐字符相符。

### 11.6 审人本轮命令与越界声明

`git rev-parse`/`status --porcelain`/`log`/`show <ref>:<具名文件>`（裁决、红档、`level_decision_v2.py`、`actions.py`、`decision_v2.py`、四任务文件）/`diff`/`grep`（`opp:` 全仓唯一写端、`V2_ALL_ACTIONS`、`_require_card_version`）/`archive|tar`（六个 %TEMP% 副本，用后已删）；标准库 `python -I -B -X utf8`（探针 67 断言）；互斥包装 pytest 六次前台串行（父红五节＋绿跑一次）。写入仅本记录文件的本节追加及其提交；未改任何代码/测试/接口文档；未推送、未合并、未改 git 配置、未结束任何进程；未读真实行情/台账/锁箱/留出段、未连终端、未联网、未 `pip install`；`src/` 与 T217 钉死五文件零改动；仓库文件无本机绝对路径/账号/主机名。无越界。
