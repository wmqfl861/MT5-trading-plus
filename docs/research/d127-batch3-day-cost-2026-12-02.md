# D127 生产端第三批③：日权成本构造、模型校验与计价侧分母对账——实现说明（2026-12-02）

- **性质**：D45 路径实现（`src/mt5quant/prob/` 由主会话独占写）。只写本批实际改动；全部输入为合成夹具（手写的成本映射、机会与计价记录），不连终端、不 `import MetaTrader5`、不读真实行情、锁箱或生产台账。
- **依据**：codex 2026-12-02 裁决 D127 `docs/reviews/2026-12-02-t236c-sign-codex-ruling.md` 第三节 3（`denominator_id` 与日权成本）与第四节批次表第三批（「日权成本构造、模型校验与计价侧分母对账。覆盖小数分子、零成本、同日多信号和错误日集合」）；T236-c 接口规格 `docs/research/t236-c-interfaces.md` §2.5（`day_equal_weight_cost`、`denominator_id_for_days` 的参考实现）；T236-a K10（同风险单位、同机会、同日加权）。
- **分支与提交链**：`d127-batch3-cost`（自第二批顶 `11d4ec0`）。`c477f64` 红测（`tests/test_prob_day_cost.py`，157 例；父红档 `docs/reviews/probes/2026-12-02-d127-batch3-parent-red.txt`：148 failed / 9 passed）→ `3c6a0a1` 测试校准（七条用例，实现不动；§3）→ `6bc1f3c` 实现（直接父版 `3c6a0a1` 上校准后的红：148 failed / 9 passed，红档 `docs/reviews/probes/2026-12-02-d127-batch3-calibrated-red.txt`；本版 454 passed）→ `d7a02ef` 补件红测（11 例；父版 9 failed / 159 passed，红档 `docs/reviews/probes/2026-12-02-d127-batch3-followup-parent-red.txt`；§4）→ `72a396f` 补件（465 passed）→ 本说明。

## 1. 落点与规则

改动面：`src/mt5quant/prob/model_v2.py`（+234／−7，相对 `11d4ec0`）、`tests/test_prob_day_cost.py`（新，484 行）、两份既有夹具的输入跟进（`tests/test_prob_model_v2.py`、`tests/test_prob_d61_whitelist.py`，断言零改动）、三份红档、本说明。T217 钉死五文件、`d61_v2a.py`、`decision_v2.py` 零改动。

| 裁决条款（D127 三-3） | 实现（`src/mt5quant/prob/model_v2.py`） | 拒绝面 |
| --- | --- | --- |
| `denominator_id` = `d61c-days-v1:` + SHA-256(UTF-8 紧凑 JSON 数组 of 去重升序严格 `YYYY-MM-DD`) 前 16 位；手例 `["2027-01-04","2027-01-05"]` → `d61c-days-v1:87d9aaf7c6519a54` | `DAYS_ID_PREFIX`、`DAYS_ID_RE`；`denominator_id_for_days(day_ids)`：逐个 `validate_day_id` → 集合去重升序 → `json.dumps(days, ensure_ascii=False, separators=(",", ":"))` → SHA-256 `hexdigest()[:16]` | 非可迭代、字符串／字节串、空集合、任一非严格日期 |
| 严格机会日 | `validate_day_id(value)`：须为长度 10 的字符串，`date.fromisoformat` 后 `isoformat()` 须得原串 | 基本格式 `20270104`、周历日 `2027-W01-1`、带时间的串、空白、非字符串、非法日期 |
| `PricingRecord` 声明 `weighting == "day"` 须给合格 ID，`re.fullmatch(r"d61c-days-v1:[0-9a-f]{16}", value)` | `PricingRecord.__post_init__`：先核 `weighting ∈ WEIGHTINGS`，日权已计价记录的 `denominator_id` 用 `_DAYS_ID.fullmatch` 全串匹配；行权沿用既有 `_require_str` | 自由串、15／17 位、大写、首尾空白、尾随换行、错前缀、错版本、非字符串 |
| `_validate_cost`／`cost_pair` 日权 `per_pair` 恰收 `c,n,source,numerator,denominator` | `DAY_COST_KEYS`／`ROW_COST_KEYS`；`_validate_cost` 按 `cost["weighting"]` 取键集；`cost_pair(*, c, n, source, numerator=None, denominator=None)` 须成对给出 | 行权下带分子分母、日权下缺分子分母、只给其一、额外键 |
| 只有 `denominator` 是新增的正整数（拒 bool） | `_require_int(…, minimum=1)`（经 `_int_raw` 拒 bool） | 0、负数、浮点、bool、字符串、None |
| `numerator` 非负有限 R（允许小数与零） | `_require_finite` + `≥ 0`；零须为 `+0.0`（8 字节位等里 `-0.0 ≠ +0.0`） | 负、NaN、Inf、bool、字符串、`-0.0` |
| `c` 须等于 binary64 商；禁从 `c*n` 补造 | `_validate_day_cost_entry`：`_same_binary64(c, numerator / denominator)`（8 字节相同），错误消息写明商并注明「禁止从 c*n 补造」 | `c = 0.06 × n` 这类由样本数放大出来的值、任一端差 1 ulp |
| 行权 `per_pair` 仍恰收 `{c,n,source}` | `ROW_COST_KEYS`；`cost_pair` 不给分子分母即三键 | 行权下多出分子分母键 |
| 生产／对账入口拿到源机会集合时核：同一批、逐日聚合、日数、复算 ID、`source` 桶 | `reconcile_day_pricing(pricing, opportunities, cost_of, *, source=None, model=None)`（§1.1） | 见 §1.1 |

日权成本的构造：`day_equal_weight_cost({日: [该日各信号成本]})` → 冻结的 `DayEqualCost(numerator, denominator, c, day_ids, per_day_means)`——每个 UTC 日一份权重：日均值 = `fsum(该日成本) / 个数`，`numerator = fsum(逐日均值)`，`denominator = 参与日数`，`c = numerator / denominator`；求和用 `math.fsum`（与输入顺序无关）。`day_cost_pair(costs_by_day, *, n, source)` 由同一映射直接产出日权 `per_pair` 值（分子、分母、商出自同一次计算）。

### 1.1 对账入口 `reconcile_day_pricing`

1. `pricing` 须为日权（`weighting == "day"`）的已计价记录；`cost_of` 须可调用（否则 `TypeError`）。
2. `opportunities` 须为非空列表／元组，逐个 `Opportunity`（否则 `TypeError`），`opportunity_id` 不重复，同属一个 局面|动作，且 `pricing.opportunity_id` 在其中。
3. 逐日聚合由这批机会自己驱动：每个机会经 `cost_of(opportunity)` 出一份成本（非负有限），按 `day_id` 归日——短哈希证明不了日内信号相同，所以日数与日内信号数都不由调用方另给。
4. `pricing.denominator_id` 须等于这批机会日集合的复算 ID；`pricing.c_opportunity` 与复算的商 8 字节相同。
5. 给了 `source` 须为非空串；给了 `model`：成本块先全量过 `_validate_cost`（键集、单位、逐对条目、分子分母与商——§4），再取该对的条目核 `source` 桶（给了 `source` 时）、`numerator`、`denominator`、`c`。返回复算的 `DayEqualCost`。

本批没有任何生产调用方接 `reconcile_day_pricing`：它是为第四批（行生产适配器）和对账入口准备的入口，只有测试在调。

## 2. 手例与读数

| 手例 | 值 |
| --- | --- |
| D1（2027-01-04）三信号各 `.05R` + D2（2027-01-05）一信号 `.07R` | 日均值 `M1 = fsum([.05,.05,.05]) / 3 = 0.05000000000000001`、`M2 = 0.07`；分子 `fsum([M1, M2]) = 0.12000000000000002`；分母 2；商 `0.06000000000000001`（≈ `.06R`）。按行平均的 `.055R` 不是这个口径 |
| 同一批日期、不同的日内信号 | `{D1: [.02, .04], D2: [.10]}` 商 `.065`；`{D1: [.02], D2: [.10, .10]}` 商 `0.060000000000000005`——ID 相同、商不同 |
| 裁决 ID 手例 | `denominator_id_for_days(["2027-01-05", "2027-01-04", "2027-01-04"])` = `d61c-days-v1:87d9aaf7c6519a54`（测试文件用标准库独立复算） |

| 运行 | 位置 | 读数 |
| --- | --- | --- |
| 父红 | 红测提交 `c477f64`（实现未改） | 148 failed / 9 passed；9 条绿是父版既有行为（行权 `cost_pair` 三键、wald 行权模型、未计价记录不需日 ID、已计价记录分母标识必填、行权自由串 ID、合格 ID 本就可接受） |
| 实现补丁 + 原测试（校准前） | 工作树（未提交） | 七个文件合跑 447 passed / 7 failed——七条都是测试手算笔误（§3） |
| 校准后的父红 | 测试校准提交 `3c6a0a1`（实现未改） | 148 failed / 9 passed（与校准前同数；失败原因：模块无该属性的 `AttributeError` 95、`cost_pair` 不认 `numerator` 的 `TypeError` 34、应拒未拒 13、键集不符 6） |
| 实现绿 | `6bc1f3c` | `test_prob_day_cost.py`、`test_prob_model_v2.py`、`test_prob_d61_whitelist.py`、`test_prob_label_end_of_data.py`、`test_prob_opportunity_report.py`、`test_opp_id_writer_switch.py`、`test_t237_4_acceptance.py`：454 passed |
| 补件父红 | 补件红测提交 `d7a02ef`（实现提交之上、补件未改） | `test_prob_day_cost.py`：9 failed / 159 passed（`KeyError` 四条、未拒三条、`AttributeError` 一条、`OverflowError` 一条） |
| 补件绿 | `72a396f` | 同七个文件：465 passed |

## 3. 测试校准（实现前自查，七条；断言只收紧）

实现补丁落盘后的第一轮绿测 447 过 7 红，逐条判定为测试手算笔误，实现不动。校准单独成提交 `3c6a0a1`，排在实现提交之前：

- **(a) 四条——手例分子常量**：`NUM` 原取 `math.fsum([0.05, 0.07])`，等于默认 D1 三信号的均值是精确的 `.05`；按定义 D1 均值是 `fsum/3 = 0.05000000000000001`，分子 `0.12000000000000002`，商 `0.06000000000000001`。常量改为按定义独立复算（`M1`、`M2`、`NUM`）并钉住三个字面值；均值／分子／商的断言由 `==` 近似值改为 8 字节位等。涉及：手例、`day_cost_pair` 助手构造、对账一致批、`source` 与模型桶。
- **(b) 一条——例子不成立**：「同一批日期、不同的日内信号则商不同」原例 `{D1: [.02,.02], D2: [.10]}` 与 `{D1: [.02], D2: [.10,.10]}` 的逐日均值都是 `(0.02, 0.1)`，商本就应相同。换成 D1 均值 `.03` 对 `.02` 的例子，写明两商的独立复算并断言位等与不等。
- **(c) 两条——夹具传参**：`_day_pricing` 把覆盖项与固定项同名传参（`denominator_id`、`opportunity_id`），直接 `TypeError`。改为字典合并。

校准后的文件在父版上仍是 148 红 / 9 绿（§2），失败点未变。

## 4. 实现后自查补件

实现提交后自查发现两处不 fail-closed，补件红测 `d7a02ef`（11 例）→ 补件 `72a396f`：

1. **对账入口给了 `model` 时没有全量核成本块**：条目只有 `c`、行权三键形、缺分子或缺分母时向下取键泄漏 `KeyError`；`per_pair` 非 dict 时对 `.get` 的调用泄漏 `AttributeError`；条目带额外键、成本块单位不是 R 或带额外键时直接放行（未拒三条）。补件：成本块先过 `_validate_cost`，再取该对条目。键形错误与合格的最小成本块两条钉住既有行为。
2. **逐日聚合的精确和溢出**：三个 `1e308` 都有限且非负，但 `math.fsum` 的中间结果溢出，泄漏 `OverflowError`。补件：`_fsum_exact` 把 `OverflowError` 转 `ModelSchemaError`，用于日均值与分子。

## 5. D125 清单

`cost_pair` 的签名只增两个带缺省的关键字参数（向后兼容）；`_validate_cost` 签名未变、行为按加权口径收紧；`PricingRecord` 字段未增。`rg -l -F -- '<名称>' tests/`：

- `cost_pair` → `tests/test_prob_d61_whitelist.py`、`tests/test_prob_day_cost.py`、`tests/test_prob_model_v2.py`、`tests/test_t237_4_acceptance.py`
- `denominator_id`、`weighting="day"` → `tests/test_prob_day_cost.py`、`tests/test_prob_model_v2.py`
- `_validate_cost`、`reconcile_day_pricing`、`day_equal_weight_cost`、`denominator_id_for_days`、`validate_day_id`、`DayEqualCost`、`day_cost_pair`、`DAYS_ID` → 仅 `tests/test_prob_day_cost.py`（新名字）
- **2026-12-03 补列（第一至三批定点补审 N-12）**：`tests/test_t78_model_loading.py` 对 `build_model_v2`、`cost_pair`、`d40_row`、`d61_bound`、`per_cell_entry`、`save_model_v2`、`load_model_v2` 有真实引用，不在上列；评审在工作树补跑整文件 191 过。`validate_day_id` 的往返闸门此前没有已提交用例钉住（N-6、变异 C-M11），由 `docs/research/d127-b2-bound-2026-12-03.md` 补测试闭合。
- `src/` 里 `cost_pair` 的调用方只有 `src/mt5quant/strategies/library/prob/level_decision_v2.py`（写端，行权三键形，调用方式未变）与 `model_v2.day_cost_pair`。

上列测试文件全部在 §2 的绿测里（另加 `test_prob_label_end_of_data.py`、`test_prob_opportunity_report.py`、`test_opp_id_writer_switch.py`）。

## 6. 未做与争议

**未做**：第四批（行生产适配器）与 `reconcile_day_pricing` 的生产／对账调用方；策略侧 `level_decision._labels_for_symbol` 的 `cost_acc` 仍是按行平均（改日等权归 T236-g，K10）；逐桶（点差 p90、滑点、佣金各自）的分子分母——K11 的提案落点，由调用方按 `day_equal_weight_cost` 分桶复算、`source` 追到桶；旧报告读端对日权五键条目的兼容（旧模型只有行权三键，不受影响）。

**实现者自报的争议**（请评审逐条裁，共七条）：

1. **`reconcile_day_pricing` 本批没有生产调用方**——裁决写的是「生产／对账入口拿到源机会集合时核」，入口已备、只有测试在调；第四批的适配器是第一个调用方。
2. **`day_equal_weight_cost` 收「日 → 该日成本序列」的映射，不直接收机会**——「机会 → 成本」是调用方的知识（点差、滑点、佣金怎么合成一个 R 数）；对账入口用 `cost_of` 回调从一批机会自己驱动聚合，免得调用方另给日数。
3. **日均值与分子是两步舍入**（`fsum/len` 再 `fsum`）——与参考实现同口径；测试用位等钉住，裁决只要求「`c` 等于 binary64 商」，没有规定日均值的算法。
4. **对账入口对模型成本块做全量校验**（所有对的条目都要合格，不只是被对账的那一对）——比裁决的「`source` 桶」更严；模型若已过 `validate_model_v2`，这一步是幂等的。
5. **测试校准提交在实现之前**——校准只动测试、父版读数不变；评审请核 (a)(b)(c) 三类判定是否成立，尤其 (a) 是否有「改断言迁就实现」之嫌（实现者的依据：裁决只定义了商，日均值由 `fsum/len` 给出，测试原值是手算时把 `.05×3/3` 当成了精确值）。
6. **两个实现提交各有直接父版红**（实现 `6bc1f3c`、补件 `72a396f`）——补件是实现提交后的自查产物，没有并进实现提交，是为了让每个红→绿各自可核。
7. **日内成本序列只收 `collections.abc.Sequence`**（列表、元组）——numpy 数组被拒（消息「须为非空数值序列」），调用方须先转列表；`-0.0` 作为成本输入被接受（非负），`math.fsum` 的和给 `+0.0`，所以零成本的条目仍是 `+0.0`。

## 7. 哈希表（`git show 72a396f:<路径>` 原始字节）

| 路径 | blob | 字节 | 原始字节 SHA-256 |
| --- | --- | ---: | --- |
| `src/mt5quant/prob/model_v2.py` | `deb02e0d…022e73` | 106,874 | `9b81cc02c57a6ad20f8c3c2a88e205fcaf7cfb46725176eb98fe5176de80f5c1` |
| `tests/test_prob_day_cost.py` | `54da7b39…855c2b` | 22,877 | `782f368b1674d2839f1617d2bfa9a0b4caa47ed115bcaec9714cd4ee130d8eda` |
| `tests/test_prob_model_v2.py` | `63a6002b…b8a61a` | 52,920 | `b6166cc343b70234655ff77312b13de14b1f8c05a97d91e57f0c12213e82615e` |
| `tests/test_prob_d61_whitelist.py` | `956bf3d1…9a7fc0` | 18,530 | `4a780c021bc943c5ff72731357c271f3fe4b8b856fe917c596fc6231249fcb1a` |
| `docs/reviews/probes/2026-12-02-d127-batch3-parent-red.txt` | `242e2d4f…ce8a0d` | 46,732 | `c35894903348a21fff36d7b391aa17f29e92913e911595dc4b21d358f1955bde` |
| `docs/reviews/probes/2026-12-02-d127-batch3-calibrated-red.txt` | `77c70a3e…8d2168` | 45,504 | `45dc4cfc9f9f0b4dac13f3a0ecb5fa0a34ca3b9ece768e06dbb8f464f3671267` |
| `docs/reviews/probes/2026-12-02-d127-batch3-followup-parent-red.txt` | `45578f78…1a9b58` | 2,482 | `125ddfd6dc7550692f186a133471adc0ceeafe6811b9da4fd336b2f79fb8a863` |
