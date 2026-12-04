# 2026-12-04 · T236-c 支持契约的界的形状与严格递增（`t236c-contract-shape` @ `de7b189`，提交链 `e6da101` → `c494c3d` → `de7b189`）· GLM-5.4／max 独立评审（D62，固定 SHA）——**签出；无阻断项**

- **评审人**：D62 独立评审（ZCode 执行子代理）。**未参与该实现**——实现者是研究执行者（另一子代理）；本评审人只读被审代码，测试、探针、变异全部在 `%TEMP%\<自建目录>` 里的独立 `git clone --no-hardlinks` 克隆与 `git show`／`git archive` 副本中进行；克隆工作树里的受控代码只在变异探针期间临时改动，每支跑完即 `git checkout` 还原并核 SHA-256 回到原值；唯一的写入是本文件及其提交。
- **评审模型与思考等级**：GLM-5.4／max。依据是本会话运行环境的自述（模型 GLM-5.4、推理档位 max）与项目规则 D129；评审人在会话内无法独立核验后端实际模型，按 D129 由主会话以实际请求或用量记录核验本任务时段。
- **脱敏会话标识**：`csrev-ZmyuTi…`（运行环境未向本会话提供代理标识；此为自建临时目录的随机后缀，供主会话对照派发记录）。
- **UTC 时段（系统时钟）**：2026-12-04T15:05:04Z 起（核对工作区、分支与三个提交）至本记录入库；最后一次测试读数取于 2026-12-04T15:23:18Z（变异 M5），入库卫生读数见第七节。
- **基线与被审提交**：基线 main `2181dc957db5f385cb03f488ae8c8ed106c6b510`（克隆后 `git merge-base main t236c-contract-shape` 即此；main 此后前移到 `8f20fb5306b80d8daf38a5cad529daafacf2f911`，其间的两个提交只改 `docs/STATUS.md`、`docs/ops/phase-f-log.md` 与另一份评审记录，与被审的三个文件零交集）。被审分支 `t236c-contract-shape`，顶 `de7b189f43c8e716cad9418636b17062674dd3e2`（克隆后 `git rev-parse HEAD` 相符）；提交链 `e6da101a88f27a89dea5539a0b4bfb0474d50a97`（红测，只改 `tests/test_t236_sparse.py`）→ `c494c3dab2a7f1f351c6b03492b17db6c91163f0`（实现，只改 `scripts/research/t236/sparse.py`）→ `de7b189f43c8e716cad9418636b17062674dd3e2`（说明，只改 `docs/research/t236-c-interfaces.md`，文件末尾追加 §12.8）。
- **改动面（`2181dc9..de7b189`）**：3 个文件，+463／−57（`sparse.py` +78／−56，`test_t236_sparse.py` +243／−1，接口文档 +142／−0）。blob 绑定：`sparse.py` 在 `e6da101` 与 `2181dc9` 同为 `5d978070`，在 `c494c3d` 与 `de7b189` 同为 `48f3728b`；测试文件在三个提交同为 `5daad95f`（基线 `e1f6a12e`）；接口文档只在 `de7b189` 变（`53eb34f7` → `0cb82a61`）。
- **生产端绑定的提交**：main `8f20fb5`（`git archive` 取 `src/mt5quant` 共 103 个 `.py`，行尾归一后逐个与该提交的 blob 比对，0 个不符）；`plan_rows.py` blob `05f389d9`、`model_v2.py` blob `f74435f7`、核 `d61_v2a.py` blob `aa58e328`。前两个 blob 在 `2181dc9`、`e6da101`、`c494c3d`、`de7b189`、main 五处相同——**`src/` 未被本提交改动**。
- **依据**：codex 2026-12-04 第五批裁决（`docs/reviews/2026-12-04-d129-batch5-codex-ruling.md`）Q2 的 (ii)(iv) 两行与「维持 `c170196` 签收」；前一轮镜像的评审记录 `docs/reviews/2026-12-04-t236c-mirror-bound-review-glm54.md`（N-1、N-2、N-3、N-5、N-7）；实现说明 `docs/research/t236-c-interfaces.md` §12.8；评审任务书（`%TEMP%` 下文件）。
- **分支 CI**：任务书未列，本记录未据它下任何结论。

## 结论

**一句话结论。** 签出。`c494c3d` 把支持契约的校验收成一份私有 `_validated_support_contract`（Mapping、键集恰为三结局、每个结局只收长度为 2 的 `list`／`tuple`、端点经 `_require_finite_binary64`、逐结局下端 < 上端、坏契约统一受控 `ValueError`），冻结门经 `_support_envelope` 走它、直存门删去自带的解包循环改调 `_support_envelope`——两门对同一组 88 份契约判定 88／88 一致、67 条拒因逐字相同，没有任何一份契约是「冻结门收、直存门拒」或反过来的；直接父红 72 败／279 过复现（行为用例 27 红＝照收 19＋漏异常 8，文案用例 44 红，存在性 1），修后 351 过，D125 另四文件 166／34／11／32 过 3 跳；(iv) 的区间次序断言真能检出端点颠倒（M1 7 败、M2 4 败，既有 6 例照绿）；与生产端 `_validated_support`（main `8f20fb5`）同组向量 81／88 同判，7 条差异全部落在整数端点口径且逐条可解释；9 支变异 7 杀 2 存活（两支都是测试强度缺口：返回值的 float 归一与整份契约层面的拒因文案没有被用例钉住，不是实现缺陷）。**无阻断项**；非阻断 6 项见第八节，其中三项建议送 codex（都不在本提交范围内或裁决已明文允许）。实现说明 §12.8 与代码、与本评审复跑读数逐项相符。

| 维度 | 结论 |
| --- | --- |
| **Spec** | 相符：任务书第 2 节第 1 项的九条要求逐条落证（第一节）。两处与生产端的口径差别都在整数端点（第三节）：`abs(n) ≤ 2**53` 的保守近似（裁决 (ii) 明文「按研究端口径」）与 int 子类（生产端更宽） |
| **Quality** | 通过：父红复现（72／279）；修后绿（351／166／34／11／32+3 跳）；交叉核验 81／88 同判、差异可解释；变异 9 支 7 杀 2 存活；(iv) 四支 M1–M5 读数与实现者逐支相同 |
| **阻断项及所阻依赖** | **无阻断项。** 裁决 (ii) 所称「改到已签直存门，须有固定 SHA 的独立 D62、D125 引用文件回归和分支 CI」里的 D62 与 D125 两项，读数由本记录给出；分支 CI 归主会话，本记录未据它下结论 |

## 一、Spec 对照（任务书第 2 节第 1 项）

探针向量编号见第三节（`r` 裁决点名的九类、`s` 其余形状、`k` 子类、`e` 端点拒绝面、`g` 合法端点、`x` 整数口径差异、`q` 键集、`m` 非 Mapping、`p` 其它 Mapping、`o` 坏在别的结局）。

| # | 要求 | 证据 | 结论 |
| --- | --- | --- | --- |
| 1 | 冻结门（经 `_support_envelope`）与直存门走同一份 `_validated_support_contract`；直存门自带的契约循环已删 | 读码：`_validated_support_contract(` 的调用点只有 `sparse.py:1045`（`_support_envelope` 内），`_support_envelope(` 的调用点只有 `:1079`（冻结门）与 `:1139`（直存门）；直存门函数体里不再有 `support[outcome]` 的解包。路由用例 `test_both_gates_route_through_one_shared_contract_validator`（monkeypatch spy）绿。探针：88 份契约在共用校验、冻结门、直存门三处判定 88／88 相同，67 份被拒契约的拒因三处逐字相同 | 相符 |
| 2 | 每个结局只收长度为 2 的 `list`／`tuple`；`bytes`、`bytearray`、`memoryview`、字符串、集合、`range`／`array`／`deque`、其它序列一律拒 | 探针 `r01–r03`、`r09–r12`、`s01–s14`、`k04` 修后两门全拒，消息点名结局与收到的类型名和形状（`list`／`tuple` 错长时另写长度）；另有 §12.8 表未列的两类——生成器界 `s08` 与 `dict` 界 `s10`——基线直存门照收，修后拒。放宽形状的变异 V1 被杀（20 败） | 相符 |
| 3 | 端点无损有限 binary64：拒 bool、NaN／Inf、有损整数、字符串、`Decimal`、`Fraction`、`None` | 探针 `e01–e15` 修后两门全拒，文案沿用 `_require_finite_binary64`；合法端点 `g01–g12`（无损整数含 `2**53`、次正规数、最大有限 float、下端 −0.0）照收。丢掉无损整数检查的变异 V3 被杀（5 败） | 相符；与生产端口径的差别见第三节 |
| 4 | 逐结局 `lo < hi`：退化界与反向界都拒 | 探针 `r04–r08`（含符号零退化 `(-0.0, 0.0)`）修后两门全拒。放宽严格递增的变异 V2 被杀（12 败） | 相符 |
| 5 | 键集恰为三结局 | 探针 `q01–q05`（空、缺、多、大小写变体、拼错键）修后两门拒，受控 `ValueError`，消息列出收到的键 | 相符 |
| 6 | 坏契约统一受控 `ValueError`，消息点名结局与收到的形状或端点 | 探针 88／88 的拒绝恰为 `ValueError`（无子类、无 `TypeError`、无 `KeyError`），含非 Mapping 8 例、键集 5 例、坏在别的结局 4 例（其中两例多结局同坏）；基线直存门漏出的 9 例（解包错误 7、`TypeError` 2）修后全部转受控拒。坏在别的结局时点名那个结局（`o01`、`o02`）；多结局同坏按 win→loss→time 先报先者（`o03`、`o04`），与生产端同序 | 相符；整份契约层面的拒因文案未被用例钉住（N-2） |
| 7 | 结果值仍核闭区间 `[a, max(b_o)]`，合法结果恰等上端应收 | `test_legal_contract_shapes_keep_closed_interval_and_exact_upper_end`（四种合法形状 × 上端恰等的三形态，直存值恰等下端照收、两端各越一 ulp 即拒）与既有恰等、邻域、位等先于上界的用例全绿；冻结门函数体在 `c494c3d` 未改（diff 只有 docstring），直存门的范围核一行未改 | 相符 |
| 8 | 既有合法用例迁移后语义不变 | 测试 diff 只有追加（+243／−1，删的 1 行是模块说明的一句）；探针：21 份合法向量在两门的返回值父版对修后逐字相同 21／21；「基线拒而修后收」的向量 0（没有放宽） | 相符 |
| 9 | 父红取证块保留 | `tests/test_t236_sparse.py:1084–1104`（`_parent_has_support_a` 与其下的六例取证调用）原样 | 相符 |

## 二、读数

全部经互斥包装 `<venv python> %TEMP%\zc-disk\pytest_one.py <参数>` 前台串行、一次一份；`PYTHONPATH` 指向克隆的 `src`；`-p no:cacheprovider`、不写字节码、`--basetemp` 指向自建目录；**等锁全部 0 秒**（包装没有打印一行等待），含入库卫生的 22 次调用里单次 pytest 最长 16.71 秒。探针用 `python -I -B -X utf8` 运行（不经 pytest）：脚本放在自建目录、被审副本的路径作参数，先断言被测模块行尾归一后的 blob 等于绑定值，硬闸 `sys.modules["MetaTrader5"] = None` 设在探针首位并在结束时断言仍在（探针结束时已加载的 `mt5quant` 模块只有 `mt5quant`、`mt5quant.prob` 及其下 `artifact`、`d61_v2a`、`decision_v2`、`model_v2`、`opportunity_id`、`plan_rows` 八个纯标准库模块）。

### 1. 直接父红（红测提交 `e6da101`，分离头指针检出；`sparse.py` blob 即基线 `5d978070`）

命令：`tests/test_t236_sparse.py -q -rA --tb=line -p no:cacheprovider`。读数：**72 failed, 279 passed in 2.16s**，2026-12-04T15:09:54–15:09:57Z。与实现者自报（72 败 279 过）逐类相同。

| 类别 | 用例数 | 父版失败点（`--tb=line` 原文要点） |
| --- | --- | --- |
| 行为红·照收（冻结门 8） | `test_support_contract_shape_behaves_the_same_in_both_gates`：`bytearray-b03`、`memoryview-b03`、退化界元组／列表／符号零、`range`、`array`、`deque` | `Failed: DID NOT RAISE ValueError`（父版把 `bytearray`／`memoryview` 当成 `(48.0, 51.0)`、把退化界与其它 `Sequence` 当成合法界收下） |
| 行为红·照收（直存门 11） | 同上：`bytes-b03`、`bytearray-b03`、`memoryview-b03`、退化界 ×3、`set`、`frozenset`、`range`、`array`、`deque` | 同上（解包取两端后照收） |
| 行为红·漏异常（直存门 8） | 同上：错长 1／3 的元组与列表 4 例、空序列 2 例、`scalar`、`none` | 前 6 例漏出解包 `ValueError`（`not enough / too many values to unpack`，不点名结局）；后 2 例漏出 `TypeError: cannot unpack non-iterable float / NoneType object`（父版 `sparse.py:1109`） |
| 文案红·与照收同批（19） | `test_support_contract_rejection_names_outcome_and_what_was_received`：同上面 19 例 | `Failed: DID NOT RAISE ValueError` |
| 文案红·父版已拒但措辞不同（25） | 同上：冻结门 14（`bytes`、反向界 ×2、错长与空序列 ×4＋2、字符串、集合 ×2、不可迭代 ×2）；直存门 11（反向界 ×2、错长 ×4、字符串、空序列 ×2、不可迭代 ×2） | 冻结门写的是「须为 [下界, 上界] 二元序列」或「下端须 ≤ 上端」；直存门是解包错误、`TypeError` 或端点门文案 |
| 存在性红（1） | `test_both_gates_route_through_one_shared_contract_validator` | `AssertionError: 父版没有共用的契约校验函数（两门各写一份）` |

27 ＝ 19 ＋ 8；44 ＝ 19 ＋ 25；27 ＋ 44 ＋ 1 ＝ 72。父版绿 279 ＝ 行为用例 47 绿（父版已拒且点名结局的 17 例＋两门各 10 例端点＋两门各 5 例合法正例）＋ 文案用例 20 绿（两门的端点例，`_require_finite_binary64` 的文案未改）＋ (iv) 的 10 例消息断言（父版文案本来就对，按设计绿；检出力见第四节）＋ 四种合法形状 4 例 ＋ 既有 198 例；47 ＋ 20 ＋ 10 ＋ 4 ＋ 198 ＝ 279。

### 2. 修后读数（分支顶 `de7b189`；`sparse.py` 与测试文件的 blob 与 `c494c3d` 相同）

| 文件 | 读数 | 时刻（UTC）／等锁 |
| --- | --- | --- |
| `tests/test_t236_sparse.py` | **351 passed in 1.99s**，0 失败、0 跳过 | 15:10:43–15:10:46／0 秒 |
| `tests/test_prob_opportunity_id.py` | **166 passed in 0.90s** | 15:10:57–15:10:59／0 秒 |
| `tests/test_t236_generator.py` | **34 passed in 2.85s** | 15:10:59–15:11:03／0 秒 |
| `tests/test_repo_hygiene.py` | **11 passed in 10.76s** | 15:11:03–15:11:15／0 秒 |
| `tests/test_t217_static_gate.py` | **32 passed, 3 skipped in 16.36s**（3 跳＝本机没有 ruff 的三项；只读核对 `python -m ruff --version` 报 `No module named ruff`） | 15:11:16–15:11:33／0 秒 |

与 §12.8「修后读数」表逐格相同。修后逐类：行为 74 例、文案 64 例、存在性 1 例、(iv) 10 例、合法形状 4 例全绿，既有 198 例绿；74 ＋ 64 ＋ 1 ＋ 10 ＋ 4 ＋ 198 ＝ 351。

### 3. D125 清单（于 `de7b189` 的树，`rg` 14.1.1）

- `rg -l -F -- '<函数名>' tests/`：`_validated_support_contract`、`_support_envelope`、`validate_direct_lower_gross`、`check_frozen_consistency`、`recompute_lower_guard_from_frozen`、`_recompute_v2a_k1`、`frozen_whitelist_check`、`_directed_down` 八个名字**都只列 `tests/test_t236_sparse.py`**；`_require_finite_binary64` 与 `_bits64` 无命中（与 §12.8 一致）。子串记号 `support_envelope`、`direct_lower_gross`、`frozen_consistency`、`recompute_lower`、`t236c_sparse` 在 `tests/` 也无其它文件。记号 `support_contract` 另命中 `tests/test_t236_generator.py:617`（`test_support_contract_in_rows`，生成器自己的用例）、`tests/p2v2_synthetic.py:1000` 与 `tests/fixtures_p2v2/interface_d_star.json`（另一条线的字段名），都不引用研究模块。
- 签名与调用方式：`_validated_support_contract(support) -> dict[str, tuple[float, float]]`（新增私有）；`_support_envelope(support) -> tuple[float, float]`（签名不变，改调共用校验）；`validate_direct_lower_gross(version, lower_gross, support) -> tuple[float, float]`（签名不变，删自带循环、改调 `_support_envelope`）；`check_frozen_consistency(version, frozen, support, *, lower_gross=None, has_planned_days=True, support_strictly_increasing=True)`（签名与调用方式不变，只订正 docstring）。
- 调用者：`scripts/`、`src/` 里这四个名字的调用点只有 `sparse.py` 自身（定义、docstring 提及与 `:1045`、`:1079`、`:1139` 三处调用）；`src/mt5quant/prob/plan_rows.py:11`、`opportunity_id.py:7、:25` 只是文档性提及该参考实现的路径，没有模块导入它。
- 加载方式：`tests/` 里按路径加载 `scripts/research/t236/sparse.py` 的只有 `tests/test_t236_sparse.py:39`（`spec_from_file_location("t236c_sparse", …)`，别名 `sp`）。提到该路径的另三处——`tests/opp_id_vectors.py:4`、`tests/test_prob_opportunity_id.py:4、:188`、`tests/fixtures/opp_id_classify_vectors.json`——都只涉机会 ID 预期表：现版 `tests/opp_id_vectors.py` 只导入 `json` 与 `pathlib`，**不再按路径加载 `sparse.py`**（前一轮评审记录里「`tests/opp_id_vectors.py` 按路径加载同一份 `sparse.py`」的说法在现版已不成立）。§12.8 对任务书「一处出入」的自报属实。`tests/test_t236_generator.py:48` 导入的是 `generator`，`generator.py` 不引用 `sparse`。
- 替身与别名：没有针对这些名字的替身，没有模块限定调用（`sparse.xxx` 之类）；`getattr(sp, …)` 三处（`:743` `D61_FROZEN_MEANINGS`、`:937` `validate_direct_lower_gross`、`:1429` `_validated_support_contract`）都是存在性检查；`monkeypatch.setattr(sp, "_validated_support_contract", spy)`（`:1437`）是路由用例，spy 包住真函数后原样转调，不替换行为。
- 实际跑过的全文件：上表五个（任务书点名的清单）。未跑全量套件。

## 三、九类两入口的修前／修后与交叉核验

探针 2026-12-04T15:15:11Z：同一组 88 份契约向量分别交研究端基线两门（`git show 2181dc9:…sparse.py`，blob `5d978070`）、修后的共用校验与两门（`git show de7b189:…sparse.py`，blob `48f3728b`）与生产端 `_validated_support`（main `8f20fb5` 的 `git archive` 副本）。记录取自洽四键 `L = G = 0.5`、直存值 `0.5`，落在任何只改一个结局的契约的包络内，受理与否只取决于契约校验；除注明外只改 `win`，其余两结局 `loss = (-1.5, 0.0)`、`time = (-1.0, 1.0)`。

### 1. 裁决点名的九类（两入口分别报修前／修后）

| `win` 的界 | 冻结门 修前 | 直存门 修前 | 修后（两门逐字相同） | 父红里两门的红绿 |
| --- | --- | --- | --- | --- |
| `b"03"` | 拒（形状门，点名结局） | **照收 `(-1.5, 51.0)`**（解包成 48、51） | 拒（形状门） | 冻结门绿、直存门红 |
| `bytearray(b"03")` | **照收 `(0.5, 0.5)`**（当成 `(48.0, 51.0)`） | **照收 `(-1.5, 51.0)`** | 拒 | 两门红 |
| `memoryview(b"03")` | **照收 `(0.5, 0.5)`** | **照收 `(-1.5, 51.0)`** | 拒 | 两门红 |
| 退化界 `(3.0, 3.0)`／`[3.0, 3.0]`／`(-0.0, 0.0)` | **照收 `(0.5, 0.5)`** ×3 | **照收** `(-1.5, 3.0)`／`(-1.5, 3.0)`／`(-1.5, 1.0)` | 拒（须严格递增） | 两门红 |
| 反向界 `(3.0, 0.0)`／`[3.0, 0.0]` | 拒（「下端须 ≤ 上端」） | 拒（同） | 拒（「须严格递增」） | 两门绿 |
| 错长 `(3.0,)`／`[3.0]` | 拒（形状门） | **漏出**解包 `ValueError`（不点名结局） | 拒（写明长度 1） | 冻结门绿、直存门红 |
| 错长 `(0.0, 1.0, 3.0)`／`[…]` | 拒（形状门） | **漏出**解包 `ValueError` | 拒（写明长度 3） | 冻结门绿、直存门红 |
| 合法列表 `[0.0, 3.0]` | 收 `(0.5, 0.5)` | 收 `(-1.5, 3.0)` | 收，返回值不变 | 两门绿 |
| 合法元组 `(0.0, 3.0)` | 收 `(0.5, 0.5)` | 收 `(-1.5, 3.0)` | 收，返回值不变 | 两门绿 |

与 §12.8「两门的对照表」和「直接父红读数」逐格相符。§12.8 的表未列、本探针补记的两类：基线直存门还照收生成器界（返回 `(-1.5, 3.0)`）与 `dict` 界 `{0: 0.0, 1: 3.0}`（返回 `(-1.5, 1.0)`，解包取到键 0、1），修后都拒。

### 2. 修后研究端对生产端（88 份）

| 组 | 向量 | 修后研究端共用校验 | 生产端 `_validated_support` | 一致 |
| --- | --- | --- | --- | --- |
| 裁决九类与其余形状（28） | `r01–r14`、`s01–s14` | 2 份收（合法列表与元组）、26 份拒 | 同 | 全部一致 |
| `list`／`tuple` 子类（4） | `k01` list 子类、`k02` tuple 子类、`k03` namedtuple、`k04` 错长的 list 子类 | 前三份收、后一份拒 | 同（两端都是 `isinstance` 判定，子类同收）；收时返回值相等且逐位相等 | 一致 |
| 端点拒绝面（15） | `e01–e15` | 全拒 | 全拒 | 一致 |
| 合法端点（12） | `g01–g12` | 全收 | 全收；返回值相等、逐位相等。元素类型只 `g12`（float 子类）不同：研究端返回子类实例，生产端纯 float | 判定一致 |
| 其它 Mapping（4） | `p01–p04`（`mappingproxy`、`OrderedDict`、`UserDict`、`defaultdict`） | 收 | 收 | 一致 |
| 键集（5）、非 Mapping（8） | `q01–q05`、`m01–m08` | 拒 | 拒 | 一致 |
| 坏在别的结局（4） | `o01–o04` | 拒，点名先坏的结局 | 同 | 一致 |
| **整数口径（8）** | `x01–x08` | 全拒 | `x01–x07` **收**、`x08` 拒 | **7 份不一致** |

**88 份中 81 份判定一致。差异逐条解释：**

1. **`x01–x05`（5 份）：绝对值大于 `2**53` 但能精确表示的整数**——`2**53 + 2`、`2**54`、`2**63`、`10**16`、`-(2**53 + 2)`。研究端 `_require_finite_binary64` 用 `abs(value) > 2**53` 判「无损」，是保守近似；生产端 `_require_binary64` 用往返检查（`Fraction(float(value)) != value` 才拒），这类整数照收。方向是研究端更严；裁决 (ii) 明文「端点按研究端无损有限 binary64 口径」，且 `_require_finite_binary64` 在本提交里一行未改（只新增了对它的调用），**不阻断**。两端对 `2**53` 与 `-(2**53)`（`g03`、`g04`）一致收，对真有损的 `2**53 + 1`（`e06`、`e07`）与溢出的 `10**400`（`e14`）一致拒。登记为 N-3：这条具名差异 §12.8 没有列，拒因里「转换溢出或有损即拒」对这类整数两个词都不贴切。
2. **`x06`、`x07`（2 份）：int 子类的有损整数**（`2**53 + 1`、`2**53 + 3`）。生产端 `_require_binary64` 只对 `type(value) is int` 做有损检查，int 子类免检——照收并被舍入（`9007199254740993 → 9007199254740992.0`、`…995 → …996.0`）；研究端用 `isinstance`，连子类一起查，拒。这是**生产端**的口子，不在本提交范围（本提交不改 `src/`），登记为 N-4 送 codex。JSON 解析产生不了 int 子类，只有 Python 调用方直接构造才会出现。
3. **异常类**：研究端抛 `ValueError`，生产端抛 `ModelSchemaError`（`ValueError` 的子类）。设计如此。
4. **拒因文案**：研究端写 `support['win'] 须为…`，生产端写 `支持契约 'win' 须为…`；顺序类研究端写收到的 `(lo, hi)`，生产端写 `[lo, hi]`；非 Mapping 时研究端带类型名与原值 repr，生产端只带类型名。只是文案，接受面除上面两条外相同。
5. **返回值归一**：两端都接受的 21 份向量返回值相等且逐位相等，元素类型都是纯 float——只 `g12`（float 子类端点）研究端返回子类实例。登记为 N-6 的一处（文档串写「归一为 float」，对 float 子类未归一；JSON 形态产生不了）。

## 四、变异表

在克隆工作树上逐支临时变异（按字节替换，断言目标片段在文件里恰有一处，先过语法）、经互斥包装跑 `tests/test_t236_sparse.py` 整文件 351 例、`git checkout` 还原并核 SHA-256 回到原值 `3af74b12…`（blob `48f3728b` 的 CRLF 检出形态）；九支施加成功的变异与一次未施加的调用，复原后核对十次全部相符；V3、V4、V9、M5 之后与写本文件之前（15:24:18Z）另核 `git status --porcelain` 为空。

| 变异 | 内容 | 读数 | 杀它的用例 | 结论 |
| --- | --- | --- | --- | --- |
| M1 | 冻结门 `inside` 的闭区间两端写反 | **7 败／344 过**（15:16:48–15:16:51Z） | 新区间次序用例 6 例全红、换契约 1 例红；直存门 3 例与既有 `test_upper_bound_rejects_self_consistent_records_above_max_b` 6 例照绿——既有用例不核区间次序，颠倒只有新断言能检出 | 杀；与实现者「7 败 9 过」换算一致 |
| M2 | 直存门「越出支持契约范围」的区间两端写反 | **4 败／347 过**（15:17:05–15:17:08Z） | 直存门 3 例全红、换契约 1 例红 | 杀；与实现者一致 |
| M3＋M4 | 双写 `L` 文案去掉「lower_gross 与」；`G` 文案去掉「frozen.guard 与」 | **9 败／342 过**（15:17:21–15:17:24Z） | 既有 4 例与新用例同 4 例（双写 `L` ×2、仅 `G` ×2）、换契约 1 例；仅四键 `L` ×2 照绿 | 杀；与实现者一致 |
| M5 | 仅四键的 `L` 文案也写「lower_gross 与」 | **5 败／346 过**（15:23:14–15:23:18Z） | 既有 2 例与新用例 2 例（仅四键 `L` ×2）、换契约 1 例 | 杀；与实现者一致 |
| V1 | 共用校验里放宽形状（回到父版的二元 `Sequence`、只排除 str／bytes） | **20 败／331 过**（15:17:39–15:17:43Z） | `bytearray`、`memoryview`、`range`、`array`、`deque` × 两门 × 行为与文案 | 杀。前一轮存活的 M18（「`bytes` 排除没有被用例钉住」）缺口由 `bytes-b03` 等用例补上 |
| V2 | 共用校验里放宽严格递增（`not lo < hi` 改 `lo > hi`） | **12 败／339 过**（15:17:55–15:17:58Z） | 退化界 ×3 × 两门 × 行为与文案 | 杀 |
| V3 | 共用校验里丢掉无损整数检查（两端改走会舍入有损整数的 `_require_finite`） | **5 败／346 过**（15:18:10–15:18:14Z） | 既有 `lossy-int-upper` 1 例、新 `upper-lossy-int` × 两门 × 行为与文案 | 杀 |
| V4 | 共用校验返回原始端点、不归一为 float | **351 过**（15:18:48–15:18:52Z） | — | **存活；非等价**：只读探针（15:19:20Z）实得整数端点契约 `{win: (0, 3), loss: (-1, 0), time: (-1, 1)}` 下变异体的包络与直存门返回 `(-1:int, 3:int)`，父版与修后是 `(-1.0, 3.0)` 两个 float；数值相等所以 `==` 断言全过（N-1） |
| V9 | 非 Mapping 的拒因去掉类型名（回到冻结门父版的写法，保留原值 repr） | **351 过**（15:19:56–15:20:00Z） | — | **存活**：整份契约层面的拒因只钉住了「受控 `ValueError`」，文案没有被用例约束（N-2） |

9 支里 7 杀 2 存活；两支存活都不是等价变异，但缺口在测试强度，不在实现：修后代码返回的就是归一后的 float、拒因文案也与 §12.8 相符。

## 五、(iv) 的断言、字段点名与文档串订正（任务书第 2 节第 4 项）

- **闭区间端点颠倒的检出**：新增断言 `_assert_interval_lower_end_first(message, a, b_max)` 先要求 `a < b_max`（相等时正写与颠倒写同串，检不出），再要求拒因含 `[{a!r}, {b_max!r}]`，两端取测试侧独立算出的值（不经被测模块）。M1、M2 证明两门的区间各写反时它都红；既有 6 例上界用例不核区间次序（M1 下照绿），检出只靠这条新断言。
- **字段点名**：双写且 `L` 越界点名 `lower_gross`（M3 去掉即红）；仅四键不点名（M5 虚指即红）；仅 `G` 越界点名 `frozen.guard` 且不提 `lower_gross` 与 `L`（M4 去掉即红）；换一份契约，两门拒因里的区间随之变（不是写死的常数，换契约用例在 M1、M2、M3＋M4、M5 下都红）。
- **超出量只登记**：`check_frozen_consistency` 的函数体与 `validate_direct_lower_gross` 的范围核一行在 `c494c3d` 里未改（diff 只有 docstring 与契约循环的删换）；两条上界拒因与直存门拒因里没有任何差值的格式化计算。§12.8 的超出量登记表只是登记。
- **文档串订正与代码一致**（逐条读码）：① 模块说明「带四键的入口 `frozen` 必填——只存 `lower_gross` 的直存另有入口 `validate_direct_lower_gross`」——`check_frozen_consistency` 的 `frozen` 是无缺省的位置参数，`frozen_whitelist_check` 要求非空 dict；「`recompute_lower_guard_from_frozen` 是纯复算函数、只返回复算值」——函数体只有一句 `return _recompute_v2a_k1(frozen_whitelist_check(…), support_a)`；「支持契约两门共用一份校验」见第一节第 1 行。② `check_frozen_consistency` 的 docstring 由「`lower_gross` 与 `frozen` 至少核其一」改为「`frozen`（四键）必填……`lower_gross` 可选（双写）」，与签名一致（前一轮 N-7 指出的不符句已订正）；「完整支持契约（本入口自己校验……）」与调用顺序一致。③ `recompute_lower_guard_from_frozen` 与 ④ `_recompute_v2a_k1` 的「纯复算……不核位等、不核范围」与函数体一致。⑤ `_support_envelope` 与 `validate_direct_lower_gross` 的说明改为引用共用校验、「拒因与冻结门逐字相同」由探针坐实（67／67）。

## 六、实现者自报的五个争议点逐条裁定

| # | 争议点 | 证据 | 裁定 |
| --- | --- | --- | --- |
| (a) | 行为红与文案红分开计（25 例文案红在父版已被拒、只是措辞不同） | 父红 72 ＝ 行为 27（照收 19＋漏异常 8）＋ 文案 44（19 与照收同批＋25 措辞不同）＋ 存在性 1，逐 id 复现（第二节 1）。裁决 (ii)「对父版确实照收或漏出异常的用例取直接父红」——直接父红恰是这 27 例及其在文案用例里的同批 19 例；另 25 例是红测应有的红，§12.8 如实标注、没有混计 | **可接受。** 不须送 codex |
| (b) | 退化界与反向界共用一句「须严格递增（下端 < 上端）」 | 退化界被拒的行为有用例钉住（V2：12 败）；两类的区别在「收到 `(lo, hi)`」里；生产端 `_validated_support` 同样一句（`须严格递增（下端 < 上端），收到 [lo, hi]`） | **可接受。** 不须送 codex |
| (c) | `PlanBook`／`check_support` 的契约口径未动 | 读码：研究端 `PlanBook.__init__`（`sparse.py:311–325`）与 `check_support`（`:502–518`）仍是 `lo, hi = bounds` 解包加 `_require_finite`。只读探针（15:20:40Z，18 类坏契约）：研究端 `PlanBook` 照收 11 类（`b"03"` 被当成 `(48.0, 51.0)`、`bytearray`、`memoryview`、退化界、`range`、`array`、`deque`、集合、生成器、`dict`、有损整数上端）、漏出 4 类非受控异常（错长的 2 例漏出解包 `ValueError`，标量与 `None` 2 例漏出 `TypeError`）、受控拒 3 类（反向界、字符串、布尔端点）；`check_support` 走同一段解包与 `_require_finite`，同样照收退化界与其它 `Sequence`、集合、生成器、`dict`、有损整数（9 类）、漏出同样的 4 类，它对 `bytes` 一类 3 例的拒不是契约校验在拒，而是值 1.0 越出了被当成 `[48.0, 51.0]` 的区间。生产端同名函数走 `_validated_support`，18 类全部受控拒。这是基线即有的出入（规格审 §10 的 N4 记录项：`PlanBook` 允许 `lo == hi`），本提交未引入、也未修。裁决 (ii) 只点名「冻结门和已签直存门」 | **可接受，本提交不须改；须送 codex。** 判别条件：一旦有调用方把研究端 `PlanBook._support` 或 `check_support` 没抛异常当作契约已校验的凭据，须改。本模块现在有两套契约口径（两门严格、`PlanBook`／`check_support` 宽松），是否另立小提交让这两处也改调 `_validated_support_contract`（会收紧一个已签的研究端入口，须自带红测与 D62），请 codex 裁 |
| (d) | 直存门对非 Mapping 契约的拒因现在带原值 repr（父版只有类型名） | 去重的自然结果：直存门改走冻结门已有的文案，冻结门的文案自 `f64891c` 起就带原值 repr、已随前一轮签出；受理面不变（基线与修后对 8 份非 Mapping 向量都拒）。生产端只写类型名。读码：这段文案没有用例约束——既有 `_BAD_CONTRACTS` 的非 Mapping 例只断言受控 `ValueError`，新用例表没有非 Mapping 向量；V9 存活 | **可接受。** 拒因里多出的原值是调用方传入的契约对象（配置，不是成交或账户数据）。附两点观察（N-2、N-6）：文案未钉住；repr 抛异常的对象会漏出非受控异常（JSON 形态产生不了）。不须送 codex，除非要与生产端对齐成只写类型名 |
| (e) | §12.8 的命令行写了 `%TEMP%\zc-disk\pytest_one.py` | `%TEMP%` 是项目规则列明的占位写法；`zc-disk` 是互斥包装所在的主会话临时子目录名，不是工作区目录名，不含账号、主机名或绝对路径；卫生测试的五类模式（账号@服务器、Exness 服务器名、本机路径、IPv4、账号数字）都不触发，分支顶卫生 11 过；仓库里（含 §12.8）有 12 个入库文件同一写法（接口文档 §12 此前的命令行、前一轮镜像评审记录及多份 T234 记录与探针红档） | **可接受。** 不须送 codex。若要收紧（只写 `%TEMP%\<互斥包装>`），全仓同一写法一并改，单改一处没有意义 |

## 七、入库卫生（任务书第 2 节第 6 项）

三个提交的提交说明与新增行全文扫描：Windows 绝对路径 0、`/Users/`／`/home/` 0、本机账号名 0、主机名 0、IPv4 0、令牌／密钥类字样 0、工作区目录名 0；新增的 463 行里占位写法只有 `<venv python>`、`%TEMP%\zc-disk\pytest_one.py`（一处，见争议 (e)）与 `<临时目录>`。提交身份三提交同为 `zcode-main <zcode-main@local>`。分支顶 `tests/test_repo_hygiene.py` 11 过（第二节 2）。

提交说明只写 diff 里有的东西：三份逐条核对——`e6da101` 的用例清单（九类、其余形状、端点拒绝面与正例、行为／文案／路由用例、四种合法形状下的恰等与一 ulp、(iv) 的消息断言）与 `tests.diff` 相符，「`sparse.py` 未改」由 blob 坐实；`c494c3d` 的受理范围、去重、「签名、核验顺序与闭区间核验不变」与五条文档串订正和 `impl.diff` 相符；`de7b189` 所列 §12.8 内容与文档相符，其中的 blob（`5daad95f`／`48f3728b`／`5d978070`）、父红读数与构成（72／279、27／47、44／20、1）、修后五文件读数（351／166／34／11／32+3）、四支变异读数（M1 7、M2 4、M3＋M4 9、M5 5）、D125 清单与「`tests/test_prob_opportunity_id.py` 现版不按路径加载」都与本评审的复跑、检索一致。**没有复现的一项**：§12.8 的「只读探针 48 份契约的修前修后受理数」——向量表没有入库，本评审另设 88 份（第三节），方向一致但数字不可比。没有发现 diff 里没有的陈述。

本记录自身的入库卫生读数（克隆的评审分支上，本文件已暂存；命令同上，逐文件）。第一次（受测稿里本行还是占位符）：`tests/test_repo_hygiene.py` **11 passed in 10.15s**，2026-12-04T15:28:18–15:28:30Z；`tests/test_t217_static_gate.py` **32 passed, 3 skipped in 15.36s**，15:28:30–15:28:46Z；等锁均 0 秒。第二次（除本行里的读数外与入库稿相同）：卫生 **11 passed in 10.31s**，15:29:44–15:29:56Z；守卫 **32 passed, 3 skipped in 16.71s**，15:29:56–15:30:14Z；等锁均 0 秒。第三次（通读校对后的最终文本；受测稿与入库稿只差本句里的读数）：卫生 **11 passed in 10.29s**，15:31:37–15:31:49Z；守卫 **32 passed, 3 skipped in 16.15s**，15:31:49–15:32:07Z；等锁均 0 秒。入库前另对本文件自扫本机路径、账号名、工作区目录名、临时目录名、IPv4 与「账号@服务器」：零命中；卫生测试的扫描结果即上面的 11 过。

## 八、阻断项与非阻断项

**阻断项：无。**

**非阻断（不阻断签出）。**

| # | 发现 | 证据 | 建议 |
| --- | --- | --- | --- |
| N-1 | 测试强度：共用校验「返回归一为 float」只被数值断言钉住，没有被类型断言钉住 | 变异 V4 存活（351 过）且非等价：整数端点契约下直存门返回值的类型由 float 变 int | 在合法整数端点的用例里补一句 `all(type(x) is float for x in …)`（对 `_validated_support_contract` 的返回值与 `validate_direct_lower_gross` 的返回值各一句）。**判别条件**：V4（`bounds[outcome] = (pair[0], pair[1])`）现 351 过，补断言后须红 |
| N-2 | 测试强度：整份契约层面的拒因文案（非 Mapping 的类型名与原值 repr、键集错误）只钉住了「受控 `ValueError`」 | 变异 V9 存活（351 过）；读码：`_BAD_CONTRACTS` 的非 Mapping 例只断言异常类，新用例表没有非 Mapping 与键集向量 | 另加两三例消息断言（点名「支持契约」与收到的类型名或键） |
| N-3 | 研究端「无损整数」是 `abs(n) ≤ 2**53` 的保守近似：绝对值大于 `2**53` 但能精确表示的整数（`2**53 + 2`、`2**54`、`10**16` 等）研究端拒、生产端 `_validated_support` 收 | 交叉核验 `x01–x05`；`_require_finite_binary64` 本提交未改，裁决 (ii) 明文按研究端口径 | **送 codex**：是否在接口说明 §12 补一行具名差异（裁决 (i) 对有损整数已这样登记过），并把拒因里「转换溢出或有损即拒」对这类整数不贴切的说法顺带订正 |
| N-4 | **生产端**（范围外）：`model_v2._require_binary64` 只对 `type(value) is int` 查有损，int 子类的有损整数被照收并舍入 | 交叉核验 `x06`、`x07`（main `8f20fb5`） | **送 codex**：是否另立生产端小提交（`isinstance(value, int)` 或先 `int(value)` 再查）。本提交不改 `src/`，不阻本提交 |
| N-5 | 研究 `PlanBook`／`check_support` 的契约口径未动，与生产端同名函数、与本模块刚统一的共用校验都不一致（争议 (c)） | 只读探针：`PlanBook` 对 18 类坏契约照收 11 类、漏出 4 类非受控异常，`check_support` 照收 9 类、漏出 4 类；生产端两者 18 类全受控拒 | **送 codex**：是否另立小提交让这两处也走 `_validated_support_contract`（须自带红测与 D62） |
| N-6 | 文档串小处：`_validated_support_contract` 写「返回归一为 float」，对 float 子类端点返回的是子类实例（`g12`）；非 Mapping 拒因带原值 repr，repr 抛异常的对象会漏出非受控异常 | 交叉核验 `g12`；读码 | 随下次改动顺带（与前一轮 N-7 同型；JSON 形态产生不了这两类输入） |

## 九、过程偏离自报、未做、越限声明

**过程偏离自报。**

1. **探针与驱动的笔误（都只影响探针自己，不影响被审代码的读数，均当场修正后重跑）**：生产端副本的 blob 核对首版用 `git hash-object --no-filters` 比对 `git archive` 导出件，报 103 个假不符（导出件是 CRLF、树上是 LF），改为行尾归一后 0 个不符；交叉核验探针首跑结尾的硬闸断言写错（自己设了 `None` 哨兵，又断言键不存在），断言失败退出码 1，88 份向量的主体已跑完，改断言后重跑退出码 0；同探针「基线漏出」的判据把键集类与非 Mapping 类的受控拒误标成漏出（13 个假漏出），修正判据后重跑；`PlanBook` 探针首版的 `none` 行误用了生成器哨兵、另有一个残留的无用函数，修正后重跑并改为落盘读取（首跑的控制台输出因代码页显示为乱码）。
2. **一次变异没有施加：** 变异 M5 的第一次调用里，内联的 Python 片段含单引号截断了 shell 字符串，变异没有写入（施加后的 SHA-256 仍是原值），随后跑出的 351 过（15:22:53–15:22:57Z）是未变异的原版读数，**作废**；改为脚本文件施加并加「文件已变」闸后重做（15:23:14–15:23:18Z，5 败 346 过）。
3. **变异在克隆工作树上施加**（任务书允许）：九支施加成功的变异与一支未施加的调用，每次之后都 `git checkout` 还原并核 SHA-256 回到原值 `3af74b12…`，十次核对全部相符。
4. **任务书清单之外的补做**：争议 (c) 的 `PlanBook`／`check_support` 两端对照探针、实现者 M3＋M4 与 M5 的复现、自设的 V4 与 V9（任务书只要求三支自设变异）。

**未做。** 没有跑全量套件；本机无 ruff，守卫里依赖它的 3 例跳过；没有用分支 CI；没有复现 §12.8 的 48 份契约探针读数（向量表未入库，另设 88 份）；没有评审 T236-d 及其他任务；没有裁定两端文案是否对齐。

**pytest。** 入库卫生前的 16 次调用，全部经互斥包装、前台串行、一次一份，单次用时最长 16.36 秒，等锁全部 0 秒；没有后台副本，没有运行 `tests/test_demo_run_ps1.py`（含 `-k t245`）与 `tests/test_t209_terminal_keeper.py`。本记录入库卫生的调用见第七节。

**探针与变异。** `python -I -B -X utf8` 运行，脚本放在自建目录、被审副本的路径作参数，先断言被测模块来自绑定到具体提交的副本；硬闸 `sys.modules["MetaTrader5"] = None` 设在首位，结束时断言仍在（导入被审或生产端模块的三个探针脚本都是如此，断言全部通过；生产端副本的 blob 核对脚本只读文件字节，不导入任何被审模块）。

**git。** 克隆里除本文件外全只读：`rev-parse`、`status`、`log`、`show`、`diff`、`grep`、`ls-tree`、`hash-object`、`checkout`（分离头指针检出红测提交、检出分支顶、变异后的还原）、`archive`。写入只有：建评审分支 `t236c-contract-shape-review`（自 `t236c-contract-shape` 顶）、`git add` 本文件（入库卫生测试只扫已跟踪文件）、`git commit --only -- <本文件>`、把这一支推到克隆的 origin。不合并、不改 git 配置、不建 worktree、不 amend／rebase。提交身份用单次 `-c user.name=zcode-main -c user.email=<主工作区配置>`，不写入配置。

**越限声明。** 无越界。未 `import MetaTrader5`、未做可导入性探测（探针只设硬闸，没有尝试导入）；未访问生产根目录及任何数据／归档目录；未连接终端；未操作计划任务；未读真实 tick、行情、锁箱、留出段、生产台账；未联网；未 `pip install`；未结束任何进程（没有 taskkill、Stop-Process、kill，也没有用到 TaskStop）；未改 `%LOCALAPPDATA%\T234\runs`；未碰 T217 哈希钉住的文件与 `config/gates.toml`；时间取系统时钟 UTC。本记录不含本机绝对路径、账号、服务器名、主机名、生产根目录名、IP、令牌；自建临时目录在评审结束时删除。
