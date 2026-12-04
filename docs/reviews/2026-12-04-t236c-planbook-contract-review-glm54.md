# 2026-12-04 · 研究端小提交 N-5——`PlanBook`／`check_support` 走共用契约校验，并入 N-1／N-2／N-6 与 N-3 登记（`t236c-planbook-contract` @ `9b9f7f5`，提交链 `866f0ba` → `df17807` → `9b9f7f5`）· GLM-5.4／max 独立评审（D62，固定 SHA）——**签出；无阻断项**

- **评审人**：D62 独立评审（ZCode 执行子代理）。**未参与该实现**——实现者是研究执行者（另一子代理）；本评审人只读被审代码，测试、探针、变异全部在 `%TEMP%\<自建目录>` 里的独立 `git clone --no-hardlinks` 克隆与 `git show` 副本中进行；克隆工作树里的受控代码只在十支变异探针期间临时改动，每支跑完即 `git checkout` 还原并核 SHA-256 回到原值；唯一的写入是本文件及其提交。
- **评审模型与思考等级**：GLM-5.4／max。依据是本会话运行环境的自述（模型 GLM-5.4、推理档位 max）与项目规则 D129；评审人在会话内无法独立核验后端实际模型，按 D129 由主会话以实际请求或用量记录核验本任务时段。
- **脱敏会话标识**：`n5rev-faaa03…`（运行环境未向本会话提供代理标识；此为自建的随机后缀，供主会话对照派发记录）。
- **UTC 时段（系统时钟）**：2026-12-04T21:45:13Z 起（核对工作区、克隆、检出分支、核三个提交）至本记录入库；被审代码上的最后一次 pytest 读数取于 2026-12-04T21:57:00Z（变异 S7），只读探针止于 21:58:50Z，本记录自身的卫生与守卫读数见第六节。
- **基线与被审提交**：基线 main `4288204ea1daed3db0c8250b6788db3bd00a64cd`（克隆后 `git merge-base main t236c-planbook-contract` 即此；main 此后前移到 `ea4ed2cfa9c1b267980cf95a8ef07929e76fc188`，其间各提交只改 `docs/STATUS.md`、`docs/ops/phase-f-log.md`、`docs/research/d127-b2-bound-2026-12-03.md`、`docs/reviews/2026-12-04-d127-n4-int-subclass-review-glm54.md`、`src/mt5quant/prob/model_v2.py`、`tests/test_prob_d61_whitelist.py`，与本分支的三个文件零交集；合入态读数归主会话，本记录未取）。被审分支 `t236c-planbook-contract`，顶 `9b9f7f5e92d465ba1709d3d2c3aea39bd76b9a55`（克隆后 `git rev-parse HEAD` 相符）；提交链 `866f0ba55b72b9bdac9324b33e4f31c83e467df2`（红测，只改 `tests/test_t236_sparse.py`，+411／−2）→ `df17807e5bec7b8ceb241db4b2ef5ac5d8626387`（实现，只改 `scripts/research/t236/sparse.py`，+53／−32）→ `9b9f7f5`（说明，只改 `docs/research/t236-c-interfaces.md`，+140／−0；§12.8 末的订正块与 §12.9）。改动面合计 3 个文件，+604／−34。
- **blob 绑定**：`sparse.py` 在 `4288204` 与 `866f0ba` 同为 `48f3728b`，在 `df17807` 与 `9b9f7f5` 同为 `2f29c4f1`；测试文件在 `4288204` 为 `5daad95f`，在三个被审提交同为 `f9f8f24c`；接口文档只在 `9b9f7f5` 变（`0cb82a61` → `ed48afc3`）。`src/` 的树对象在 `4288204` 与 `9b9f7f5` 同为 `efb17071…`（`git diff --stat 4288204 9b9f7f5 -- src/` 为空）；`plan_rows.py` blob `05f389d9`、`model_v2.py` blob `f74435f7` 在四个提交相同——**`src/` 未被本提交改动**。工作树 `sparse.py`（CRLF 检出形态）在分支顶的 SHA-256 为 `e1100e82…`，在红测提交为 `3af74b12…`（与上一轮评审记录的数值相同）。
- **提交时刻与身份**：`866f0ba` 作者时刻 21:23:02Z、提交者时刻 21:27:45Z（两者不同，与自报的「推送前 amend 过一次」相符）；`df17807` 21:31:12Z；`9b9f7f5` 21:40:51Z。三提交身份同为 `zcode-main <zcode-main@local>`。
- **依据**：codex 2026-12-04 第六批裁决（`docs/reviews/2026-12-04-d129-batch6-codex-ruling.md`）Q2 的 N-3、N-5、N-1／N-2、N-6 四行与验收段；出处评审 `docs/reviews/2026-12-04-t236c-contract-shape-review-glm54.md`（非阻断 N-1、N-2、N-3、N-5、N-6；「18 类坏契约」探针）；实现说明 `docs/research/t236-c-interfaces.md` §12.7–§12.9；评审任务书（`%TEMP%` 下文件）。生产端只读参照 `src/mt5quant/prob/plan_rows.py`（blob `05f389d9`）。
- **分支 CI**：任务书称已派发，本记录未据它下任何结论。

## 结论

**一句话结论。** 签出。`df17807` 让研究端 `PlanBook`（在 `support=None` 的既有缺省之后）与 `check_support` 都把调用方传入的**原对象**交 `_validated_support_contract`——键值对迭代器不再被 `dict(...)` 洗成合法 Mapping，`check_support` 先验完整三结局契约、再按所查结局的闭区间核收益、成功仍返回 `None`；新增私有 `_contract_endpoint` 作为契约端点出口（已验的 float 子类归一为内建 float、取原始 binary64 值；整数落在 `abs(n) ≤ 2**53` 之外时拒因点名「超出研究端整数区间」，受理范围不变），非 Mapping 的拒因只写收到的类型；冻结门、直存门、`_support_envelope`、`_require_finite_binary64`、`frozen_whitelist_check` 与 `PlanBook` 其余方法的代码逐段未改。直接父红 158 败／378 过复现（新增 185 例里 30 例照收与泄漏＝11 类＋4 类各两入口、6 例受控拒为对照，其余为文案、路由与 N-1／N-2／N-6／N-3 断言的红），修后 536 过，D125 另六文件 20／168／166／34／11／32 过 3 跳；18 类向量与出处评审的类名一一对应，「11 类对 9 类」的来源确是收益值；十支变异（V4、V9a、V9b 与自设七支）全部被杀，前三支的读数与实现者逐数相同。**无阻断项**；非阻断 6 项见第七节，其中两项建议送 codex（都在本提交范围之外或裁决已明文限定范围）。实现说明 §12.9 的对照表、父红与修后读数、变异读数、D125 清单与本评审的复跑逐项相符；§12.8 订正一与裁决文字有两处非逐字的编辑性出入（非阻断 N-1）。

| 维度 | 结论 |
| --- | --- |
| **Spec** | 相符：裁决四行逐条落证（第一节）。N-5 的路由、不洗 Mapping、先验整份契约、既有语义不变均有读数；N-6 的归一不改道、位串不变、非 Mapping 拒因不带 repr 均有读数；N-1／N-2 的断言在位并各有变异坐实检出力；N-3 的拒因与受理范围相符，§12.8 订正一的文字有两处编辑性出入 |
| **Quality** | 通过：父红复现（158／378）；修后绿（536 与另六文件）；十支变异全杀并复原；`src/` 与五个未改函数逐段核实；入库卫生零命中 |
| **阻断项及所阻依赖** | **无阻断项。** 裁决所称「固定 SHA 的 D62、D125 全文件回归」两项读数由本记录给出；分支 CI 与合入态读数归主会话，本记录未据它们下结论 |

## 一、Spec 对照（裁决 Q2 四行）

| 行 | 要求 | 证据（读码与只读探针；探针时刻见第二节） | 结论 |
| --- | --- | --- | --- |
| N-5 | `PlanBook` 在处理 `support=None` 的既有缺省后，把**原对象**交 `_validated_support_contract`；键值对迭代器不得先经 `dict(...)` 洗成合法 Mapping | 读码：`PlanBook.__init__`（`sparse.py:318–325`）只有一句 `self._support = _validated_support_contract(DEFAULT_SUPPORT if support is None else support)`，自带的「`dict(...)` → 键集 → 解包 → `_require_finite` → 下端 ≤ 上端」循环已删。探针（替身包住真函数后原样转调）：`PlanBook(support=obj)` 送到共用校验的就是 `obj` 本身，`PlanBook()` 送的是 `DEFAULT_SUPPORT`，`PlanBook(pairs)` 送到的是 `pairs` 本身并拒（`…收到 list`），`check_support("win", 1.0, obj)` 送的是 `obj` 本身；基线四处入口调用共用校验 0 次。键值对迭代器六种（列表、元组、集合、生成器、列表迭代器、`dict.items()`）× 两入口：基线 `PlanBook` 六种全照收（洗成 Mapping），基线 `check_support` 六种拒因都是「支持契约缺结局 'win'」（不写类型）；修后两入口十二种读数都是「支持契约须为三结局各有 [下端, 上端] 的映射（…），收到 list／tuple／set／generator／list_iterator／dict_items」 | 相符 |
| N-5 | `check_support` 验完整三结局契约，再按指定结局的闭区间核收益，成功仍返回 `None` | 读码：`check_support`（`:500–515`）次序为「结局词表 → `gross_r` 有限 → `_validated_support_contract(support)` → `lo <= value <= hi`」，与生产端 `plan_rows.check_support`（`plan_rows.py:134–144`）同序，末尾无 `return`。探针：「所查结局合法、另一个结局坏」四例（`loss` 退化界、`time=b"03"`、缺 `loss`、多 `scratch`）× `PlanBook`／`check_support("win")`／`check_support("loss")`，修后全部受控拒并点名先坏的结局或键集；基线 `PlanBook` 对前两例照收，基线 `check_support("win")` 四例都照收。`b"03"` 一类收益取 50.0、48.0、51.0、49.5（旧误解区间 `[48, 51]` 之内）与 1.0（之外）：修后五份拒因都与共用校验的形状门逐字相同、不含「越出」；基线对前四个照收、对 1.0 才由区间核拒（「越出…[48.0, 51.0]」）。成功返回值：基线与修后都是 `None`，生产端返回收益值。变异 S3（只核所查结局）3 败、S7（改返回收益值）9 败 | 相符 |
| N-5 | 登记、结算、缺失行与 `finalize()` 的正常语义保留 | AST 逐段比对（基线对分支顶，58 段里 54 段逐字相同）：变的只有 `PlanBook.__init__`、`PlanBook`（类说明）、`check_support`、`_validated_support_contract`，新增 `_contract_endpoint`；`register`、`settle`、`settle_missing`、`_row_at`、`rows`、`finalize`、`counts`、`expected_layer` 与 `DEFAULT_SUPPORT` 逐字相同。探针：18 步脚本（登记、同格同日特征冲突、词表外、结算、重复结算、越界结算、NaN、词表外结局、标缺失、缺失后再结算、无行结算的 `IndexError`、`rows`、`finalize`、`counts`、`expected_layer`）基线对修后按内容逐步相同；八种合法契约（元组对、列表对、混用、整数端点、`support=None`、`mappingproxy`、`OrderedDict`、`UserDict`）的 `_support` 位串、六行两端恰等结算后的 `finalize()`、越界结算的拒因与行状态基线对修后相同；`DEFAULT_SUPPORT` 不被建书改动。既有 198 例与 §12.8 的 153 例在父版与修后都绿；`tests/test_t236_adapter.py`（`sp.PlanBook()`）20 过 | 相符 |
| N-6 | 契约端点出口把已验的 float 子类归一为内建 float（子类实例断言类型和位串；子类重写 `__float__` 时不能改道、位串不变） | 读码：`_contract_endpoint`（`:992–1011`）末句 `return float.__float__(endpoint)`，`endpoint` 是 `_require_finite_binary64` 的返回值（整数已转内建 float，float 子类原样返回）。探针：十个向量（−0.0、1+2**−52、−2.0、0.0、−1.0、1.0、最小次正规数、最大有限数、0.1、最小正规数；期望位串由探针手写）× 四个子类（不改写、`__float__` 返回 1e308、`__float__` 抛 `RuntimeError`、改写 `__lt__`／`__gt__`）共 40 份，归一后都是内建 float 且位串与手写值相同；直存门包络与 `PlanBook._support` 的端点也都是内建 float。`float(FLiar(1.0))` 改道成 1e+308、`float(FRaising(1.0))` 抛错，而 `float.__float__` 对两者都得 1.0。基线的共用校验对 float 子类端点返回的是子类实例。在用例里：`test_float_subclass_endpoints_are_normalized_to_builtin_float_with_same_bits` 以子类实例断言类型与六条位串，并有一例改写 `__float__` 的子类；变异 S2（改用 `float(x)`）1 败 | 相符 |
| N-6 | 非 Mapping 拒因只需实际类型、去掉原对象 `repr`；`__repr__` 会抛错的非 Mapping 仍得到受控 `ValueError` | 读码：`_validated_support_contract` 的非 Mapping 分支（`:1027–1030`）只写 `type(support).__name__`。探针：八种非 Mapping（float、`None`、str、空元组、键值对列表、bytes、`__repr__` 抛错的对象、`__repr__` 返回醒目串的对象）× 五处入口（共用校验、冻结门、直存门、`PlanBook`、`check_support`；`PlanBook` 的 `None` 是既有缺省，另计）：修后 39 份读数都是恰为 `ValueError`、含「支持契约」、以「收到 <类型名>」结尾，醒目串不出现在拒因里；`__repr__` 抛错的对象在五处入口都得到受控 `ValueError`（基线在共用校验与两门漏出 `RuntimeError`，在两处新入口漏出 `TypeError`）。生产端 `_validated_support` 对同一对象同样只写类型 | 相符 |
| N-1／N-2 | 整数端点分别对共用校验的端点及直存门返回的包络断言 `type(x) is float`（杀 V4）；非 Mapping 拒因断言「支持契约」和收到的类型，缺键、多键断言期望与收到的键集（杀 V9） | 在用例里：`test_integer_endpoints_come_out_as_builtin_float`（共用校验六个端点 `all(type(x) is float …)`，直存门包络 `type(a) is float and type(b_max) is float`）；`test_non_mapping_rejection_names_the_contract_and_the_type_only`（29 例，`"支持契约" in message` 与 `message.endswith(f"收到 {type(obj).__name__}")`）；`test_key_set_rejection_names_expected_and_received_keys`（3 × 5 入口，期望 `('win', 'loss', 'time')` 与收到的键集）。探针：整数端点契约下共用校验六个端点、直存门包络 `(−2.0, 3.0)`、冻结门 `(L, G)`、`PlanBook._support` 的类型都是内建 float；键集三例 × 五入口都点名期望与收到的键集。检出力见第四节：V4 3 败、V9a 44 败、V9b 46 败 | 相符 |
| N-3 | §12.8 的订正块逐字采用裁决的可入库文字；共用校验对整数端点的拒因点名「超出研究端整数区间」而不再误报为转换有损；受理范围仍 `abs(n) ≤ 2**53` | 拒因与范围（探针）：`±2**53` 收为内建 float（位串 `4340000000000000`、`c340000000000000`）；`2**53+1`、`2**53+2`、`2**54`、`10**16`、`-(2**53+1)`、`-(2**53+2)`、`-(2**54)`、`±10**400` 九份都拒，拒因含「超出研究端整数区间」与收到的值、不含「有损」「溢出」，受理与否与基线逐份相同；非整数端点的十一份拒因（布尔两端、NaN、±Inf、字符串、`Decimal`、`Fraction`、`None`、复数、列表）基线对修后逐字相同；冻结四键的拒因未改（争议 (e)）。文字：**不是逐字**——订正一相对裁决单元格的文字有两处编辑性出入（缺开引号「“」；末句句号前插入了「（§12.7 第一条）」），其余字符逐字相同、语序不变（第七节 N-1） | 拒因与范围相符；订正块两处非逐字（非阻断） |

## 二、读数

全部 pytest 经互斥包装 `<venv python> %TEMP%\zc-disk\pytest_one.py <参数>` 前台串行、一次一份；`PYTHONPATH` 指向克隆的 `src`；`-p no:cacheprovider`、不写字节码、`--basetemp` 指向自建目录。入库卫生前的 18 次调用（分支顶七文件 7 次、直接父红 1 次、变异 10 次）**等锁全部 0 秒**（包装没有打印一行等待），单次最长 16.56 秒。只读探针用 `python -I -B -X utf8` 运行（不经 pytest）：脚本放在自建目录，被审副本的路径作参数，加载前先断言被测模块字节的 git blob 哈希等于绑定值（基线 `48f3728b`、分支顶 `2f29c4f1`、生产端 `plan_rows.py` `05f389d9`）；硬闸 `sys.modules["MetaTrader5"] = None` 设在每个探针的首位，结束时断言哨兵原样（断言全部通过；探针结束时已加载的 `mt5quant` 模块只有 `mt5quant`、`mt5quant.prob` 及其下 `artifact`、`d61_v2a`、`decision_v2`、`model_v2`、`opportunity_id`、`plan_rows`）。探针时刻：18 类探针 21:53:59Z、Spec 探针 21:55:15Z、两侧实值探针 21:58:50Z、计时探针 22:01:19Z。

### 1. 修后读数（分支顶 `9b9f7f5`；`sparse.py` 与测试文件的 blob 与 `df17807` 相同）

| 文件 | 读数 | 时刻（UTC）／等锁 |
| --- | --- | --- |
| `tests/test_t236_sparse.py` | **536 passed in 2.57s**，0 失败、0 跳过 | 21:48:42–21:48:46／0 秒 |
| `tests/test_t236_adapter.py` | **20 passed in 3.10s** | 21:48:56–21:49:00／0 秒 |
| `tests/test_prob_plan_rows.py` | **168 passed in 1.38s** | 21:49:00–21:49:03／0 秒 |
| `tests/test_prob_opportunity_id.py` | **166 passed in 0.93s** | 21:49:03–21:49:05／0 秒 |
| `tests/test_t236_generator.py` | **34 passed in 2.64s** | 21:49:12–21:49:16／0 秒 |
| `tests/test_repo_hygiene.py` | **11 passed in 10.79s** | 21:49:16–21:49:28／0 秒 |
| `tests/test_t217_static_gate.py` | **32 passed, 3 skipped in 16.56s**（3 跳＝本机没有 ruff 的三项；只读核对 `python -m ruff --version` 报 `No module named ruff`） | 21:49:28–21:49:46／0 秒 |

与 §12.9「修后读数」表逐格相同。

### 2. 直接父红（红测提交 `866f0ba`，分离头指针检出；其 `sparse.py` 即基线 blob `48f3728b`）

命令：`tests/test_t236_sparse.py -q -rA --tb=line -p no:cacheprovider`。读数：**158 failed, 378 passed in 3.60s**，2026-12-04T21:50:01–21:50:06Z，等锁 0 秒。与实现者自报（158 败 378 过）逐例相同。

| 用例 | 例数 | 父版红 | 父版绿 | 父版失败点（`--tb=line`） |
| --- | --- | --- | --- | --- |
| `test_bad_contract_is_rejected_with_controlled_value_error_at_both_entries` | 36 | **30** | 6 | 照收 11 类 × 两入口＝22 例 `DID NOT RAISE ValueError`；泄漏 4 类 × 两入口＝8 例——错长 4 例红在「拒因不点名契约」（解包错误恰是 `ValueError` 类），`3.0`、`None` 4 例红在漏出 `TypeError`。绿 6 例＝原已受控拒 3 类 × 两入口（对照） |
| `test_both_entries_rejection_message_is_the_shared_validator_message` | 36 | 36 | 0 | 上面的 30 例同批；另 6 例是受控拒的文案红 |
| `test_bytes_like_bounds_are_rejected_at_the_contract_not_at_the_range` | 6 | 6 | 0 | 收益 50.0 的 3 例 `DID NOT RAISE`；收益 1.0 的 3 例父版由区间核拒（「越出…[48.0, 51.0]」） |
| `test_whole_contract_is_validated_even_when_queried_outcome_is_legal` | 4 | 4 | 0 | `DID NOT RAISE`（两入口都照收） |
| `test_planbook_hands_…`、`test_check_support_hands_…`（路由） | 2 | 2 | 0 | 两处入口不调用共用校验（`len(seen)` 实得 0） |
| `test_explicit_key_value_iterables_are_not_washed_into_a_mapping` | 12 | 12 | 0 | `PlanBook` 6 例洗成 Mapping 照收；`check_support` 6 例拒因「支持契约缺结局 'win'」不写类型 |
| `test_non_mapping_rejection_names_the_contract_and_the_type_only` | 29 | 29 | 0 | 共用校验与两门 18 例拒因带原对象 repr；`PlanBook` 5 例与 `check_support` 6 例是照收、`dict(...)` 的异常、`TypeError` 或拒因无类型名 |
| `test_non_mapping_whose_repr_raises_still_gets_a_controlled_value_error` | 5 | 5 | 0 | 共用校验与两门 3 例漏出 `RuntimeError`；两处新入口 2 例漏出 `TypeError` |
| `test_key_set_rejection_names_expected_and_received_keys` | 15 | 3 | 12 | `check_support` 3 例：空契约的拒因不写键集，缺 `time`、多 `scratch` 照收；其余四入口 12 例父版文案已对 |
| `test_integer_endpoint_outside_research_interval_is_named_as_such` | 30 | 30 | 0 | 共用校验与两门 18 例是旧文案「（转换溢出或有损即拒）」；两处新入口 12 例照收 8、`10**400` 漏出 `OverflowError` 2、负值 2 例文案不符 |
| `test_float_subclass_endpoints_are_normalized_to_builtin_float_with_same_bits` | 1 | 1 | 0 | 返回的是 float 子类实例 |
| `test_legal_contract_shapes_keep_closed_interval_at_both_entries` | 7 | 0 | 7 | 对照：合法形状父版本就照收 |
| `test_integer_endpoints_come_out_as_builtin_float` | 1 | 0 | 1 | 强度用例（父版本就归一） |
| `test_integer_endpoints_at_the_research_interval_ends_are_accepted` | 1 | 0 | 1 | 口径保留的对照 |
| 合计 | 185 | 158 | 27 | 既有 351 例全绿 |

与 §12.9「直接父红读数」表逐格相同。行为用例的 30 例红＝照收 22＋泄漏 8，是裁决「原先照收／原先泄漏解包异常」两类的直接父红；6 例受控拒是对照。

## 三、18 类向量对照与「11 类对 9 类」的来源

出处评审的探针向量表没有入库；本评审另按它争议 (c) 与 N-5 点名的类名复建一份（取值与实现者 `_PARENT_18` 表相同），在基线与分支顶各跑一遍（探针 21:53:59Z）。

| `win` 的界（类名） | 基线 `PlanBook` | 基线 `check_support`（实现者取的收益） | 基线 `check_support`（收益一律 1.0） | 分支顶（两入口，与共用校验逐字相同） |
| --- | --- | --- | --- | --- |
| `b"03"` | 照收，`_support['win']` 成了 `(48.0, 51.0)` | 照收（50.0） | **区间核拒**（越出 `[48.0, 51.0]`） | 拒（形状门） |
| `bytearray(b"03")` | 照收 `(48.0, 51.0)` | 照收（50.0） | 区间核拒 | 拒 |
| `memoryview(b"03")` | 照收 `(48.0, 51.0)` | 照收（50.0） | 区间核拒 | 拒 |
| 退化界 `(3.0, 3.0)` | 照收 `(3.0, 3.0)` | 照收（3.0） | 区间核拒（越出 `[3.0, 3.0]`） | 拒（须严格递增） |
| `range(0, 2)` | 照收 `(0.0, 1.0)` | 照收 | 照收 | 拒 |
| `array('d', [0.0, 3.0])` | 照收 | 照收 | 照收 | 拒 |
| `deque([0.0, 3.0])` | 照收 | 照收 | 照收 | 拒 |
| 集合 `{0.0, 3.0}` | 照收 | 照收 | 照收 | 拒 |
| 生成器 | 照收 | 照收 | 照收 | 拒 |
| `dict` 界 `{0: 0.0, 1: 3.0}` | 照收 `(0.0, 1.0)` | 照收（0.5） | 照收 | 拒 |
| 有损整数上端 `(0.0, 2**53+1)` | 照收 `(0.0, 9007199254740992.0)` | 照收 | 照收 | 拒（点名「超出研究端整数区间」） |
| 错长 `(3.0,)` | 漏出解包 `ValueError` | 同左 | 同左 | 拒（写明长度 1） |
| 错长 `(0.0, 1.0, 3.0)` | 漏出解包 `ValueError` | 同左 | 同左 | 拒（写明长度 3） |
| 标量 `3.0` | 漏出 `TypeError` | 同左 | 同左 | 拒 |
| `None` | 漏出 `TypeError` | 同左 | 同左 | 拒 |
| 反向界 `(3.0, 0.0)` | 受控拒（「下端须 ≤ 上端」） | 区间核拒（区间写反成 `[3.0, 0.0]`） | 同左 | 拒（须严格递增） |
| 字符串 `"03"` | 受控拒（「须为有限数，收到 '0'」） | 同左 | 同左 | 拒 |
| 布尔端点 `(False, 3.0)` | 受控拒（「须为有限数，收到 False」） | 同左 | 同左 | 拒 |

- **类名一一对应**：复建的 18 类＝照收 11（`b"03"`、`bytearray`、`memoryview`、退化界、`range`、`array`、`deque`、集合、生成器、`dict`、有损整数上端）＋泄漏 4（错长两例、标量、`None`）＋受控拒 3（反向界、字符串、布尔端点），与出处评审争议 (c) 点名的类名逐类相同；基线 `PlanBook` 的读数 11／4／3 复现，§12.9 对照表的逐格陈述（`b"03"` 成 `(48.0, 51.0)`、`dict` 界成 `(0.0, 1.0)`、有损整数舍入成 `9007199254740992.0`、反向界由区间核拒且区间写反）逐条复现。向量的具体取值（如 `range(0, 2)`、`{0: 0.0, 1: 3.0}`）无从与原表对照。
- **「11 类对 9 类」的来源**：确是收益值。基线 `check_support` 对 `bytes` 一类的拒不是契约校验在拒，而是收益值越出了被误读的 `[48, 51]`：收益取进该区间（实现者取 50.0）时基线照收，计 11 类；收益一律取 1.0 时，`b"03"`、`bytearray`、`memoryview` 三类与退化界被区间核拒，基线只照收 7 类（`range`、`array`、`deque`、集合、生成器、`dict`、有损整数）。出处评审记的「9 类」按入库材料**不能复现**——它自己的文字（`bytes` 一类 3 例被区间核拒，11 类里去 3 类）应是 8 类；这是上一份记录的计数，向量表未入库，不影响本提交：本提交对 `check_support` 的「原先照收 11 类」已由探针与直接父红（22 例照收）坐实。
- **生产端参照**（blob `05f389d9`，即分支上的 `src/`）：`PlanBook`、`check_support`、`_validated_support` 对 18 类全部受控拒（`ModelSchemaError`）。
- **归一的只读读数**：整数端点契约 `{win: [0, 3], loss: [-2, 0], time: [-1, 1]}` 的六个端点、直存门包络与 `PlanBook._support` 在分支顶都是内建 float，位串与基线相同（基线对整数端点本就归一）；float 子类端点的六个端点由子类实例变为内建 float，位串不变（`8000 0000 0000 0000`、`3ff0 0000 0000 0001`、`c000 0000 0000 0000`、全零、`bff0 0000 0000 0000`、`3ff0 0000 0000 0000`）。

## 四、变异表

在克隆工作树上逐支临时变异（按字节替换，断言目标片段在文件里恰有一处，先过语法），经互斥包装跑 `tests/test_t236_sparse.py` 整文件 536 例，跑完 `git checkout` 还原并核 SHA-256 回到原值 `e1100e82…`（blob `2f29c4f1` 的 CRLF 检出形态）与 `git status --porcelain` 为空；十支全部施加成功、复原后核对十次全部相符。两侧实值取自 pytest 的 `--tb=line` 行，另在自建目录里的变异副本上以只读探针（21:58:50Z，不触及受控树）补读类型与返回值。

| 变异 | 临时改动 | 读数 | 杀它的用例与断言（两侧实值） |
| --- | --- | --- | --- |
| V4 | 共用校验返回原始端点（`bounds[outcome] = (pair[0], pair[1])`） | **3 败／533 过**（21:55:55–21:55:59Z） | `test_integer_endpoints_come_out_as_builtin_float`（L1877 `all(type(x) is float …)`）与 `test_integer_endpoints_at_the_research_interval_ends_are_accepted`（L1888 同型）：期望 float，实得 `int`（端点 `0, 3, −2, 0, −1, 1`；`±2**53` 亦为 `int`）；`test_float_subclass_endpoints_…`（L1939）：期望 float，实得子类实例。包络断言（L1880）排在 L1877 之后故未及触发；探针实得该变异下直存门包络也是 `int` `(−2, 3)`，断言单独有效。与实现者读数相同 |
| V9a | 非 Mapping 的拒因去掉类型名、保留原对象 repr | **44 败／492 过**（21:56:05–21:56:10Z） | `test_non_mapping_rejection_names_…` 29 例：`message.endswith("收到 <类型名>")` 为假，实得消息以原对象 repr 结尾（`收到 3.0`、`收到 None`、`收到 'win'`、`收到 ()`…）；`test_non_mapping_whose_repr_raises_…` 5 例：漏出 `RuntimeError`；键值对迭代器 12 例里 10 例：`收到 <类型名>` 不在拒因里（`dict_items` 的 repr 恰含类型名，那 2 例照绿）。与实现者读数相同 |
| V9b | 非 Mapping 的拒因只去掉类型名（不带 repr） | **46 败／490 过**（21:56:10–21:56:15Z） | 同上 29 例与 12 例全红；`repr` 抛错一例改红在 `收到 _ReprRaises` 不在拒因里（实得消息以「不只收全局下端 a）」结尾）。与实现者读数相同 |
| S1（自设） | `PlanBook` 先 `dict(...)` 再交共用校验 | **13 败／523 过**（21:56:21–21:56:25Z） | 路由用例 L1752：`seen[0] is contract` 为假，实得 `{'win': [0.0, 3.0], …}` 这个字典副本而非传入的 `mappingproxy`；键值对迭代器 `PlanBook` 6 例 `DID NOT RAISE`；非 Mapping `PlanBook` 5 例与 `repr` 抛错 1 例是 `dict(...)` 漏出的 `TypeError`、照收或拒因不含类型 |
| S2（自设） | 归一改用 `float(endpoint)` | **1 败／535 过**（21:56:26–21:56:30Z） | `test_float_subclass_endpoints_…` 的改写 `__float__` 一例：期望 `(0.0, 3.0)`，实得抛 `ValueError: … 须严格递增（下端 < 上端），收到 (1e+308, 1e+308)`（两端都被子类改道） |
| S3（自设） | `check_support` 跳过别的结局的界、只核所查结局 | **3 败／533 过**（21:56:31–21:56:35Z） | 「所查结局合法、另一个结局坏」的 `check_support` 2 例 `DID NOT RAISE`；`check_support` 路由用例 L1779：替身收到的是代入合法哑界的字典 `{'win': [0.0, 3.0], 'loss': (0.0, 1.0), 'time': (0.0, 1.0)}`，不是原对象 |
| S4（自设） | N-3 文案对 `2**63` 以下的整数不可达（旧文案回来） | **25 败／511 过**（21:56:36–21:56:40Z） | `test_integer_endpoint_outside_research_interval_is_named_as_such`：五个取值 × 五入口，期望含「超出研究端整数区间」，实得「…（转换溢出或有损即拒）」；`10**400` × 5 入口照绿（仍在 `2**63` 之上） |
| S5（自设） | `PlanBook` 不再处理 `support=None` | **11 败／525 过**（21:56:46–21:56:51Z） | 既有 10 例与路由用例：`PlanBook()` 抛 `ValueError: … 收到 NoneType`——既有用例本就钉住缺省 |
| S6（自设） | 严格递增放宽成 `lo > hi` | **18 败／518 过**（21:56:51–21:56:55Z） | 退化界 × 两门的行为与文案各 6 例、两处新入口的行为与文案各 2 例、另一个结局退化 2 例，全部 `DID NOT RAISE` |
| S7（自设） | `check_support` 成功时返回收益值 | **9 败／527 过**（21:56:56–21:57:00Z） | `is None` 断言：七种合法形状实得 `0.0`（L1701）、路由用例实得 `3.0`（L1775）、`±2**53` 一例实得 `9007199254740992.0`（L1890） |

十支全杀，无存活。V4 与 V9 在上一提交各自存活（351 过），本提交并入的 N-1、N-2 断言把它们杀掉。

## 五、实现者自报的争议点逐条裁定

| # | 争议点 | 证据 | 裁定 |
| --- | --- | --- | --- |
| (a) | 红测提交推送前 amend 过一次 | `866f0ba` 的作者时刻（21:23:02Z）与提交者时刻（21:27:45Z）不同，与自报相符；首稿 `05dafd9` 在本克隆里不可达，其内容无从核对。三处订正在定稿文本里逐条可见且都不是放宽：−2.0 的位串 `c000 0000 0000 0000` 写对；`PlanBook(support=None)` 是既有缺省，从非 Mapping 表去掉 `None` 一例是对的（本评审探针同样把它另计）；memoryview 与生成器的拒因带地址，两处入口改用同一个契约对象比较文案是必要的；「不含 repr」由子串断言改成 `endswith("收到 <类型名>")`，对 V9a 的检出力坐实（44 败）。订正后的提交上重取的直接父红 158／378 由本评审复现；amend 发生在推送之前的私有分支上，没有改写公开历史 | **可接受。** 不须送 codex |
| (b) | 18 类向量是按类名复建的（评审探针未入库） | 第三节：类名与出处评审逐类一一对应（11＋4＋3），基线 `PlanBook` 11／4／3 与 `check_support` 11 类照收都复现；实现者的任务书只写「重用独审的 18 类坏契约」而没有附向量表，复建是唯一可行做法 | **可接受。** 不须送 codex |
| (c) | 归一用 `float.__float__` 而非 `float(x)`，并加一例改写 `__float__` 的子类（超出裁决字面） | 裁决 N-6 要求把「已验的」float 子类归一为内建 float 并以位串断言；`float(x)` 会调用子类改写的 `__float__`，得到的已不是已验的值（探针：`float(FLiar(1.0))` 得 1e+308，`float(FRaising(1.0))` 抛错），`float.__float__` 取原始 binary64 值。四十份子类向量位串不变；改动在契约端点出口内，符合「改动范围止于支持契约」；S2 被那一例钉住。附一处正面的副作用：归一在「下端 < 上端」的比较之前完成，改写 `__lt__` 的子类不再能让退化界过门（基线的共用校验会照收 `(3.0, 3.0)` 的这种子类界，分支顶拒） | **可接受**，是裁决意图的忠实实现。不须送 codex |
| (d) | 非 Mapping 拒因的括注「入口收完整契约，不只收全局下端 a」来自冻结门的历史语境，两处新入口也报这一句 | 读码与探针：四个入口共用同一条文案（去重的直接结果；上一提交已把「两门拒因逐字相同」作为设计）。裁决 N-6 只要求去掉原对象 repr、只写实际类型，没有要求改括注。对 `PlanBook`／`check_support` 的调用方，这句括注略带历史色彩，但信息无误（入口确实收完整契约） | **可接受。** 不须送 codex。日后若要改措辞，只在共用校验里改一处，四个入口随之变 |
| (e) | 冻结四键的整数拒因未改（`frozen_whitelist_check` 对 `center=2**54` 仍写「转换溢出或有损即拒」） | 探针：`frozen_whitelist_check("v2a-k1", {"center": 2**54, …})` 在基线与分支顶的拒因逐字相同，仍是旧文案；同一份契约的上端取 `2**54` 时冻结门报的是新文案。裁决 N-3 的「拒因写“超出研究端整数区间”」写在「研究端整数端点」一行，N-6 又明文「改动范围止于支持契约」，`_require_finite_binary64` 与 `frozen_whitelist_check` 未改是合规的；§12.8 订正一也已写明旧文案「自该提交起只适用于冻结四键」。留下的是一处已知的不贴切：可精确表示的整数在冻结四键处仍被说成转换有损 | **本提交可接受；须送 codex。** 判别条件：`frozen_whitelist_check("v2a-k1", {"center": 2**54, "mean_w": 0.0, "guard": 0.0, "radius": 1.0})` 现报「…（转换溢出或有损即拒）」；是否另立一个只改文案的小提交把冻结四键的整数拒因也对齐成「超出研究端整数区间」，请 codex 裁 |
| (f) | 裁决写 `check_support`「成功仍返回 `None`」——研究端现行即返回 `None`，生产端同名函数返回收益值 | 探针：研究端 `check_support("win", 1.0, 合法契约)` 在基线与分支顶都返回 `None`，生产端 `plan_rows.check_support` 返回 `1.0`。裁决 N-5 一行的主语是「研究端 `PlanBook`、`check_support`」，这句话对研究端成立，本提交保持不变并以 9 处 `is None` 断言钉住（S7 9 败）。实现者所指的「出入」是两端同名函数返回值不同这一既有差异，裁决没有对生产端作任何陈述 | **可接受；无须送 codex 裁决。** §12.9 已把两端差异如实登记，足够 |

## 六、质量：未改代码、D125、提交说明与入库卫生

- **未改代码逐段核实**：AST 逐段比对（基线对分支顶）58 段里 54 段逐字相同，其中 `check_frozen_consistency`、`validate_direct_lower_gross`、`_support_envelope`、`_require_finite_binary64`、`frozen_whitelist_check`、`_require_finite`、`_bits64`、`recompute_lower_guard_from_frozen`、`_recompute_v2a_k1`、`_directed_down`、`PlanBook` 的 `register`／`settle`／`settle_missing`／`_row_at`／`rows`／`finalize`／`counts`／`expected_layer` 与 `DEFAULT_SUPPORT` 全部相同；`PlanBook` 类段的变化只在类说明。`src/` 树对象相同（见头部）。
- **D125 清单**（于分支顶的树，`rg` 14.1.1，`rg -l -F -- '<函数名>' tests/`）：

| 函数 | 直接引用文件 | 间接或同名命中及理由 | 实际跑过的全文件 |
| --- | --- | --- | --- |
| `PlanBook`（签名不变；`__init__` 改调共用校验） | `tests/test_t236_sparse.py`、`tests/test_t236_adapter.py`、`tests/test_prob_plan_rows.py` | `tests/test_t236_adapter.py:61` 以 `from scripts.research.t236 import sparse as sp` 包导入研究模块，`:163` `sp.PlanBook()`、`:170` `sp.DEFAULT_SUPPORT` 是真实引用；`tests/test_prob_plan_rows.py` 的 `PlanBook` 是生产端同名类，不引用研究模块 | 三个文件全跑 |
| `check_support`（签名与返回值不变；先验完整契约） | `tests/test_t236_sparse.py`、`tests/test_prob_plan_rows.py` | 同名：生产端 | 同上 |
| `_validated_support_contract`（签名不变；两端改经 `_contract_endpoint`，非 Mapping 拒因去 repr） | `tests/test_t236_sparse.py` | 无其它文件。本文件三处 `monkeypatch.setattr(sp, "_validated_support_contract", spy)`（上一提交一处、本提交两处）都是替身包住真函数后原样转调；一处 `getattr(sp, …)` 是存在性检查 | `tests/test_t236_sparse.py` |
| `_contract_endpoint`（新增私有） | 无（`rg` 空输出） | 只经 `_validated_support_contract` 覆盖；`scripts/`、`src/` 无其它调用点 | 由上一行覆盖 |
| `validate_direct_lower_gross`、`check_frozen_consistency`、`_support_envelope`（代码未改） | `tests/test_t236_sparse.py` | 无其它文件 | 同上 |

  加载方式：按路径加载 `scripts/research/t236/sparse.py` 的只有 `tests/test_t236_sparse.py`（别名 `sp`）；按包导入的只有 `tests/test_t236_adapter.py`（别名也是 `sp`）。提到该路径的另三处（`tests/opp_id_vectors.py`、`tests/test_prob_opportunity_id.py`、`tests/fixtures/opp_id_classify_vectors.json`）只涉机会 ID 预期表。`scripts/` 下没有任何模块导入 `sparse`（`rg` 零命中）；`src/mt5quant/prob/plan_rows.py` 与 `opportunity_id.py` 只是文档性提及。与 §12.9 的 D125 清单逐项相符。
- **提交说明只写 diff 里有的东西**：三份逐条核对。`866f0ba` 的用例清单（18 类与三类的划分、收益 50.0、另一个结局坏、路由、六种键值对迭代器、七种合法形状、N-1／N-2／N-6／N-3 的断言面、「`sparse.py` 未改」）与测试 diff 及 blob 相符；`df17807` 的改动面（`PlanBook.__init__`、`check_support`、新增 `_contract_endpoint`、`_validated_support_contract` 两端与非 Mapping 拒因、四处文档串）与实现 diff 相符，五个「代码未改」的名字与 AST 比对相符；`9b9f7f5` 所列 §12.9 与订正块的内容、三个 blob、父红读数与构成（158／378，30＝22＋8，27）、修后七文件读数、三支变异读数、D125 清单与「与裁决的一处出入」都与文档及本评审的复跑一致。唯一不实的措辞是说明提交与订正一标题里的「逐字」（第七节 N-1）。没有发现 diff 里没有的陈述。
- **入库卫生**：三个提交的提交说明与新增 604 行全文扫描（Windows 绝对路径、`/Users/`／`/home/`、本机账号名、主机名样式、IPv4、令牌／密钥字样、工作区目录名、32 位以上的十六进制串）：零命中（唯一一条「盘符冒号」命中是 `-p no:cacheprovider` 的误报）。占位写法只有 `<venv python>`、`%TEMP%\zc-disk\pytest_one.py`（一处，上一轮评审已裁可接受）与 `<临时目录>`。分支顶 `tests/test_repo_hygiene.py` 11 过（第二节）。
- **本记录自身的入库卫生读数**（评审分支上，本文件已暂存；命令同上，逐文件）：`tests/test_repo_hygiene.py` **11 passed in 10.98s**，2026-12-04T22:06:36–22:06:48Z；`tests/test_t217_static_gate.py` **32 passed, 3 skipped in 16.73s**，22:06:54–22:07:12Z；等锁均 0 秒。受测稿与入库稿只差本句里的读数，定稿上的复跑结果写在给主会话的最终报告里。入库前另对本文件自扫本机路径、账号名、工作区目录名、临时目录名、IPv4 与「账号@服务器」：零命中。说明提交的定稿文档与本记录同树，这两行读数同时覆盖 `9b9f7f5` 定稿文本的卫生与守卫（实现说明 §12.9 自报第 8 条留空的那一格）。

## 七、阻断项与非阻断项

**阻断项：无。**

**非阻断（不阻断签出）。**

| # | 发现 | 证据 | 建议 |
| --- | --- | --- | --- |
| N-1 | §12.8 订正一自称「裁决可入库文字，逐字」，实际有两处编辑性出入：开头的引号「“」缺失（闭引号还在，引号不配对）；末句「保留其原字段归属」与句号之间插入了「（§12.7 第一条）」。说明提交的提交说明与订正一标题同样写了「逐字」 | 以裁决 N-3 单元格「保留当前口径，补 §12.8。」之后的文字与订正一引用段逐字符比对：差异恰为这两处，其余字符与语序相同，语义未变 | 随下一次文档提交订正：补回开引号，把「（§12.7 第一条）」移到句号之后（或删去）。判别条件：订正一的引用段与裁决单元格文字逐字符相同 |
| N-2 | 冻结四键的整数拒因仍把可精确表示的整数说成转换有损（争议 (e)） | `frozen_whitelist_check` 对 `center=2**54` 的拒因在基线与分支顶相同 | **送 codex**（裁定见第五节 (e)） |
| N-3 | 出处评审记录的「`check_support` 照收 9 类」按入库材料不能复现（复建向量、收益一律 1.0 时本评审得 7 类；该记录自己的文字应是 8 类） | 第三节 | 上一份记录的计数问题，向量表未入库；不需要改本提交。日后若把 18 类向量表入库（如放进测试文件注释或探针红档），可避免再次复建 |
| N-4 | `check_support` 每次调用都重验整份契约，单次耗时由约 2.12 微秒升到约 7.98 微秒（20 万次调用、五轮取最快；`PlanBook.settle` 每行调用一次） | 只读计时探针 22:01:19Z | 裁决明文要求先验完整契约，属设计内的代价；量级对研究运行无影响，无须改。若日后 `settle` 成为热点，可在 `PlanBook` 里缓存已验的契约 |
| N-5 | **范围外观察**：研究端 `_require_finite_binary64`（未改）用 `abs(value) > 2**53` 判整数区间，改写了 `__abs__` 的 int 子类可绕过——`__abs__` 返回 0 的 `int` 子类承载 `2**53+1` 时被照收并舍入成 `9007199254740992.0`（基线与分支顶相同；冻结四键走同一函数）。普通 int 子类不受影响（`isinstance` 判定，照拒）。JSON 产生不了子类 | 只读探针（第二节所述 Spec 探针里的观察向量，21:55:15Z） | 不在本提交与裁决 N-6 的文字之内（裁决 N-4 管的是生产端）。供主会话酌情送裁：研究端是否也要「按内建整数本值」判 |
| N-6 | **范围外观察**：`scripts/research/t236/adapter.py::support_mapping` 保留自己的契约归一（`_require_finite`、下端 ≤ 上端、收 `(outcome, lo, hi)` 序列），与 `sparse.py` 现在统一的口径不是一套 | 读码 `adapter.py:121–148`（未评审、未跑） | 按其文档串是刻意的入口设计，且不在 N-5 点名的两处之内；无须随本提交改 |

## 八、过程偏离自报、未做、越限声明

**过程偏离自报。**

1. **探针与辅助脚本自身的错（都只影响探针输出，不影响被审代码的读数，均当场修正后重跑，只保留末次输出）**：18 类探针首跑有语法错误；首个成功跑对 memoryview 与生成器每次调用新建对象，拒因里的地址不同而使「两入口与共用校验逐字相同」误报 2 类不符，改为同一个契约对象交三处后重跑为 18 类全同；同一探针的合法形状对照把缺省契约下的 `settle(3.5)` 当成越界（`[0, 4]` 之内其实合法），改为按内容比较后重跑。Spec 探针首跑在基线上取 `seen[0]` 越界（基线本就不调用共用校验），改写后重跑；其 N-6 向量用 `(v−1, v)` 在最大有限数处退化，改为 `nextafter` 后重跑；N-3 循环把负整数放在上端（区间倒挂），改到下端后重跑；场景对照直接比较两个模块的数据类实例（跨模块永不相等），改为按内容比较后重跑。两侧实值探针首跑两次失败（变异脚本被当模块导入时执行了主流程；数据类解析字符串注解需要先登记 `sys.modules`），修正后重跑。变异输出的汇总脚本改了三版才正确分组；它只读 pytest 的输出文件，读数（败／过总数）取自 pytest 输出本身。
2. **任务书点名材料之外的两处读取**：为实现说明 §12.9 的读数搭了一次计时探针（任务书未要求）；读了主会话给实现者的任务书（`%TEMP%\zc-disk\brief_n5.md`），只为核对 18 类向量表是否曾提供给实现者（结论：没有）；另按文件名列了一次 `%TEMP%\zc-disk` 目录找上一轮评审的探针（未找到，未读其它文件）。
3. **变异在克隆工作树上施加**（任务书允许）：十支施加成功的变异，每次之后都 `git checkout` 还原并核 SHA-256 回到原值 `e1100e82…`，十次核对全部相符，`git status --porcelain` 每次为空。

**未做。** 没有跑全量套件；本机无 ruff，守卫里依赖它的 3 例跳过；没有用分支 CI；没有取合入态读数（main 已前移到 `ea4ed2c`，与本分支文件零交集，合入态回归归主会话）；没有复现出处评审的 88 份向量探针与 18 类向量的原表（均未入库）；没有核对红测首稿 `05dafd9`（不可达）；没有评审 `adapter.py`、T236-d／e 及其他任务；没有裁定两端返回值、文案是否对齐。

**pytest。** 入库卫生前的 18 次调用，全部经互斥包装、前台串行、一次一份，单次用时最长 16.56 秒，等锁全部 0 秒；没有后台副本，没有运行 `tests/test_demo_run_ps1.py`（含 `-k t245`）与 `tests/test_t209_terminal_keeper.py`。本记录入库卫生的调用见第六节。

**探针与计时。** `python -I -B -X utf8` 运行，脚本放在自建目录、被审副本的路径作参数，先断言被测模块来自绑定到具体提交的副本；硬闸 `sys.modules["MetaTrader5"] = None` 设在首位，结束时断言哨兵原样（四个探针脚本都是如此，断言全部通过）。

**git。** 克隆里除本文件外全只读：`rev-parse`、`status`、`log`、`show`、`diff`、`grep`、`checkout`（检出被审分支、分离头指针检出红测提交、变异后的还原）、`branch`。写入只有：建评审分支 `t236c-planbook-contract-review`（自 `t236c-planbook-contract` 顶）、`git add` 本文件（入库卫生测试只扫已跟踪文件）、`git commit --only -- <本文件>`、把这一支推到克隆的 origin。不合并、不改 git 配置、不建 worktree、不 amend／rebase。提交身份用单次 `-c user.name=zcode-main -c user.email=<主工作区配置>`，不写入配置。

**越限声明。** 无越界。未 `import MetaTrader5`、未做可导入性探测（探针只设硬闸，没有尝试导入）；未访问生产根目录及任何数据／归档目录；未连接终端；未操作计划任务；未读真实 tick、行情、锁箱、留出段、生产台账；未联网；未 `pip install`；未结束任何进程（没有 taskkill、Stop-Process、kill，也没有用到 TaskStop）；未改 `%LOCALAPPDATA%\T234\runs`；未碰 T217 哈希钉住的文件与 `config/gates.toml`；时间取系统时钟 UTC。本记录不含本机绝对路径、账号、服务器名、主机名、生产根目录名、IP、令牌；自建临时目录在评审结束时删除。
