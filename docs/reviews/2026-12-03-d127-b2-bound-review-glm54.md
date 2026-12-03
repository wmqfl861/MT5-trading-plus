# 2026-12-03 · D127 生产端批② B-1 修复（`d127-b2-bound` @ `e385ea2`，提交链 `c654368` → `604cb11` → `e385ea2`）· GLM-5.4／max 独立评审（D62）——**B-1 闭合；仅四键路径的新增上界成立；C-M11 已杀；无阻断项**

- **评审人**：D62 独立评审（ZCode 执行子代理）。**未参与该实现**——实现者是主会话（D45，`src/mt5quant/prob/` 的唯一写者）；本评审人只读代码，测试、探针、变异全部在 `%TEMP%\<自建目录>` 里的 `git archive` 副本中进行，工作树的唯一写入是本文件及其提交。
- **评审模型与思考等级**：GLM-5.4／max。依据是本会话运行环境的自述（模型 GLM-5.4、推理档位 max）与项目规则 D129；评审人在会话内无法独立核验后端实际模型，按 D129 由主会话以实际请求或用量记录核验本任务时段。
- **脱敏会话标识**：`b2rev-7c31…`（运行环境未向本会话提供代理标识；此为自建临时目录的随机后缀，供主会话对照派发记录）。
- **UTC 时段（系统时钟）**：2026-12-03T19:21:28Z 起（核对 HEAD 与 porcelain）至本记录入库；最后一次非入库卫生的测试读数取于 2026-12-03T20:13:30Z，入库卫生读数取于 20:22:24Z。
- **基线与被审提交**：评审工作树 `<工作树>`，分支 `d127-b2-bound`；顶 `e385ea22eaad1c79b6c3320f878fb192cbe928ed`（开始与每次在工作树跑测试前后核对 `git status --porcelain` 均为空）；提交链 `c654368`（红）→ `604cb11`（绿）→ `e385ea2`（文档）；直接父 main `f8f8dc1abe30aef6ee79e4cc482c60e5567c8d29`。
- **改动面（`f8f8dc1..e385ea2`）**：9 个文件，+197／−5。`src/` 只动 `src/mt5quant/prob/model_v2.py`（+19／−2，全在 `_validate_d61` 及其 docstring）；`tests/test_prob_d61_whitelist.py`（文末新节五条用例）、`tests/test_prob_day_cost.py`（拒绝表加一项、新用例一条）；父红档一份；文档五份（实现说明新建，批①②③说明各加一段，T237-3 规格加「2026-12-03 同步」）。T217 钉死五文件、核 `d61_v2a.py`（`aa58e328`）、`decision_v2.py`（`a352fe03`）、`config/gates.toml`、`level_decision_v2.py`、`plan_rows.py`、`scripts/live_runner.py` 的 blob 与父相同。
- **依据**：GLM-5.4／max 第一至三批定点补审（`docs/reviews/2026-12-03-d127-batch1-3-supplement-review-glm54.md`）的 B-1、N-6、N-8、N-12、C-M11；codex 2026-12-03 合并裁决（`docs/reviews/2026-12-03-d129-batch3-codex-ruling.md`）的「各任务书共用派发条款」与 Q2；实现说明 `docs/research/d127-b2-bound-2026-12-03.md`；父红档 `docs/reviews/probes/2026-12-03-d127-b2-bound-parent-red.txt`。
- **分支 CI**：任务书明示不在评审范围内，本记录未据它下任何结论。

## 结论

**一句话结论。** B-1 在 `e385ea2` 闭合：带四键的两条路径上复得的 `L`、`G` 均须不高于 `max(b_o)`，双写的 `lower_gross` 随位等落在 `[a, max(b_o)]`；直接父红 4 败／2 过复现、修后全绿、探针 74 过 0 败；仅四键路径的上界是新增收紧且成立；C-M11 已被两条新用例杀死；三个下游的可签范围见第四节。实现与说明基本相符，有一处 D125 漏列；新增代码有一处 fail-closed 的异常类型泄漏（超出量溢出 binary64 时抛 `OverflowError` 而非 `ModelSchemaError`）与四处错误文案未被已提交用例钉住，均非阻断。**T237-5 第二段有一处与任务书预期不符**：实际离线装载入口对任何 `v2a` 模型都在估计器闸门先拒（`ValueError`），到不了 `validate_model_v2`；任务书写的 `ModelSchemaError` 只出现在 schema 层入口。

| 维度 | 结论 |
| --- | --- |
| **Spec** | 相符：裁决 Q2 第 1–4 项逐条落证（见第一节）。一处出入：Q2 第 3 项「T237-5 第二段……从实际离线装载入口验证拒载」——拒载与零副作用成立，但拒因是估计器闸门，异常类型是 `ValueError`，不是 B-1 的 `ModelSchemaError`（见四.2 与自报争议 1）。 |
| **Quality** | 通过：父红复现（四条均为 `DID NOT RAISE ModelSchemaError`）；修后绿（六文件 619 过、七文件 810 过）；变异 12 个中 7 杀、5 存活（1 个等价变异，4 个消息文案未被用例钉住）；N-6 变异恰两条新用例红、旧测试文件下全绿；探针修后 74 过／0 败／5 观察。 |
| **阻断项及所阻依赖** | **无阻断项。** 非阻断 5 项见第七节。 |

## 一、Spec 对照（裁决 Q2 第 1、2 项与共用条款）

| # | 裁决要求 | 证据 | 结论 |
| --- | --- | --- | --- |
| 1 | 复用已核的 `a`、`b_max` 和精确二进制值的有理数比较 | 新增两处比较写作 `Fraction(lower_exact) > b_max`、`Fraction(guard_exact) > b_max`，`a`、`b_max` 沿用函数内既有两行（`model_v2.py` 第 628–630 行），未另算 | 相符 |
| 2 | 凡提供 `lower_gross` 即核闭区间 | 直存路径既有 `a <= Fraction(lower) <= b_max` 未动（探针 P17 七例、父版与修后读数相同）；双写时 `lower_gross` 与 `L` 位等且 `L ≤ b_max`，闭区间随之成立 | 相符 |
| 3 | 凡提供四键即保留版本、四键精确键集、有限无损数、`radius>0`、既有定向舍入及 `guard/G` 位等核验 | 新增代码位于两处位等之后，之前的各门一行未改；白名单文件原有 81 例在修后副本全过 | 相符 |
| 4 | 双写另须 `lower_gross/L` 八字节相同 | 既有核对未动；探针 P4（`lower_gross=2.25` 而复得 `L=3.25` → 位等先拒，错误不提上界） | 相符 |
| 5 | 错误点名记录位置和超出的量 | 消息以 `estimator.per_cell[i].d61：` 起头，带最大上端与 `超出 X`；`X` 与标准库精确差逐位相同（探针 P8，6 例含 ulp 例 `4.440892098500626e-16`）。**例外**：精确差超出 binary64 时 `float(精确差)` 抛 `OverflowError`（探针 P10，见非阻断 N-1） | 相符，附一处非阻断例外 |
| 6 | 下端为什么不核（两者都取 `max(a, …)`）是否成立 | 成立。`max(a, t) ≥ a`，`_down64` 取不大于精确值的最大浮点且单调，故复得值恒 ≥ `a`；截在 `a` 的自洽四键照收（探针 P13：`a=-0.0` 与 `a=5e-324`）。`a=-0.0` 时复得 `+0.0`，位等规则既有 | 相符 |
| 7 | 直接父行为红至少包括 `L=G=3.25` 与 `L=G=3.0000000000000004`；同值直存作对照 | 父副本（`f8f8dc1` 加红提交的测试侧文件）四条红，见第二节 | 相符 |
| 8 | 新增收紧另验仅四键、仅 `G` 越界两例 | `test_four_key_only_record_above_max_upper_bound_is_rejected`（`center=3.0, mean_w=3.5, radius=0.25` 得 `L=2.25, G=3.25`）在父版 `DID NOT RAISE`、修后过；探针 P1 另验 `L=3.0` 恰在上端而 `G=3.25` 越界 | 相符 |
| 9 | 上端恰等、合法三形态、符号零位差、既有必须直存的舍入手例、核的真实导出均回归 | 任务书点名的六组 14 例，连同同文件的手算二进值例与无损整数半径例共 19 例，在父副本与绿副本上同为 19 过：`test_recomputed_values_at_the_max_upper_endpoint_are_accepted`、`test_signed_zero_is_compared_by_bits`、`test_codex_hand_example_must_take_direct_store`、`test_reader_recomputes_with_down64_not_round_to_nearest`、`test_kernel_exports_stay_inside_the_support_bounds`、三种合法形态各例 | 相符（接受面不变） |
| 10 | 用正常模型装载入口验证整条拒绝 | 已提交用例 `test_hand_crafted_dual_write_is_rejected_by_the_normal_loading_entry`（`load_model_v2`）；探针 P15 另验 `check_model_identity_v2`、`build_model_v2`，P6 验 `save_model_v2` 写出前拒且目标目录零文件 | 相符 |

## 二、四项结论

### 1. B-1 闭合

- **修法**：`_validate_d61` 在 `guard/G`、`lower_gross/L` 两处 8 字节位等之后新增两道核对——`Fraction(lower_exact) > b_max` 即拒（双写时点名 `lower_gross` 与复得的 `L`），`Fraction(guard_exact) > b_max` 即拒（点名 `frozen.guard` 与复得的 `G`）。
- **直接父红复现**（父副本，`-k "max_upper_bound or max_upper_endpoint or inside_the_support_bounds or normal_loading_entry"`）：`4 failed, 2 passed, 81 deselected`，与父红档逐条相同；`--tb=line` 复跑确认四条均为 `Failed: DID NOT RAISE ModelSchemaError`（测试文件第 447 行两参数、第 461 行、第 501 行）：

  | 失败用例（父版） | 失败点 |
  | --- | --- |
  | `test_dual_write_record_above_max_upper_bound_is_rejected[3.5-3.5-0.25-0.25]` | 双写 `L=G=3.25` 被收 |
  | `test_dual_write_record_above_max_upper_bound_is_rejected[3.2500000000000004-3.2500000000000004-0.25-4.440892098500626e-16]` | 双写差一 ulp 被收 |
  | `test_four_key_only_record_above_max_upper_bound_is_rejected` | 仅四键只有 `G` 越界被收 |
  | `test_hand_crafted_dual_write_is_rejected_by_the_normal_loading_entry` | `load_model_v2` 装下越界双写 |

  两条绿是接受面回归（上端恰等、核的真实导出），原版即绿。
- **修后绿**：绿副本（`604cb11`）同一选择 6 过；六文件 619 过；顶副本（`e385ea2`）七文件 810 过。
- **每个 schema 层入口都拒**（顶副本，探针 P6、P7、P15）：`validate_model_v2`、`load_model_v2`（读文件、核哈希、校验）、`save_model_v2`（写出前拒、目标目录零文件）、`build_model_v2`（构造即校验）、`check_model_identity_v2`、`with_model_v2` 所依赖的同一校验；坏记录放在 `per_cell` 的第 1 格或末格都拒，错误位置点名 `per_cell[i].d61`。
- **结论：闭合。**

### 2. 仅四键路径的新增上界

- **成立且确为新增收紧**：删掉同一记录的 `lower_gross` 走仅四键路径，父版收下（探针 P4、P9、P12、P14、P15 的仅四键各例在父副本全部「收」），修后拒并点名 `guard` 或「按四键复得的毛下界 L」（仅四键的消息不点名 `lower_gross`，探针 P8）。
- **上端恰等不是越界**：`b_max=3.0`、`3.1`、`-2.0` 下 `L=G=b_max` 三种形态都收，`0.1` 下仅四键收；高一 ulp 拒且超出量为精确 ulp（探针 P3、P9、P12）。`>` 改 `>=` 的三个变异体都被 `test_recomputed_values_at_the_max_upper_endpoint_are_accepted` 杀死。
- **核产不出越界值**：随机支持 × 随机行 150 次核，导出全在 `[a, max(b_o)]` 内，直存全收，位等成立的 128 例三种形态全收（探针 P11）；已提交用例 `test_kernel_exports_stay_inside_the_support_bounds` 同向。
- **记录是否到位**：实现说明 §2「接受面的变化」与 T237-3「2026-12-03 同步」都注明仅四键路径的上界是本次新增收紧；父红档里 `test_four_key_only_record_above_max_upper_bound_is_rejected` 即其父红。历史三行表的原审结论未被改写（批②说明以「2026-12-03 勘误」追加，原文保留）。
- **结论：成立。**

### 3. C-M11 已杀

- 变异：`validate_day_id` 的 `if parsed.isoformat() != value:` 改为 `if False:`（专用副本，diff 仅此一行）。
- 新测试文件（`604cb11`）：整文件 `2 failed, 194 passed`，红的是 `test_validate_day_id_rejects_non_strict[2027-W01-1]` 与 `test_day_id_round_trip_gate_rejects_iso_week_spelling`；`-k day_id` 为 `2 failed, 26 passed, 168 deselected`，与实现说明自报的「2 败／26 过」一致。
- 同一变异体换成 `f8f8dc1` 的旧测试文件：`194 passed`——此前没有任何已提交用例钉住这道闸门，判别力来自本次新增的两条用例。
- 还原后 `196 passed`。
- **结论：已杀。**

### 4. 三个下游的可签范围（裁决 Q2 第 3 项）

| 下游 | 可签 | 待签 |
| --- | --- | --- |
| `plan_rows.estimate_from_book` | 行生产、日聚合与核对接：该函数只把 `finalize()` 的核形行与书自己的支持契约交 `estimate_v2a`、返回 `V2AResult`，不读写 `d61` 记录；`tests/test_prob_plan_rows.py` 168 过、核 `tests/test_d61_v2a.py` 94 过。生产侧没有任何带值 `d61` 记录的写端（唯一的估计器构造点 `level_decision_v2.py` 第 546 行写 `wald-v1`、d61 全空），唯一读端是 `_validate_d61`，在 `e385ea2` 上闭合。经 `build_model_v2`／`save_model_v2` 写模型的任何后续写端天然继承拒绝 | 「合入态回归」待本分支合入 main 并作集成回归后签；T236-d 属研究侧，本评审未审，同理处理 |
| T237-5 第二段 | ① 实际离线装载入口对含越界双写的 `v2a` 模型拒载、返回码 2、零启动／交易副作用（哨兵文件与整树快照不变，`guarded_main`／实例锁／心跳／纸面券商／读行情／`fit`／网关构造／子进程一处都没碰到）——既有用例 `test_t237_5_seg2_unsupported_v2a_estimator_rejected` 加本评审探针 L2／L3。② 合法 `wald-v1` 的 v2 模型照常装载、旧 v1 模型走 v1 入口照常装载（探针 L5；`tests/test_t78_model_loading.py` 191 过）。③ schema 层入口 `load_model_v2` 对含坏双写的 `v2a` 文件抛 `ModelSchemaError`（已提交用例；探针 P15、L1、L2） | 「含坏双写的 `v2a` 模型经 `_validate_d61` 在**实际装载入口**被拒」在当前入口不可达：`_load_live_strategy_v2` 第 420 行的估计器闸门先于第 424 行的 `validate_model_v2`，对任何 `v2a` 模型（含合法对照）都在前者拒，`validate_model_v2` 调用 0 次、异常是 `ValueError`。待 v2a 获得决策入口后在该入口重验。`wald-v1` 模型的 d61 须全空，双写记录塞入后同样被拒（探针 L4，到了 `validate_model_v2`），与 B-1 无关 |
| T237-3 的 `d61` 行 | 「2026-12-03 同步」第 1 条与代码一致：直存的闭区间、仅四键与双写的两处位等和复得值上界、任一处不符整条拒绝、仅四键上界注明为新增 | 无 |

## 三、父红／修后绿／变异红读数与 T237-5 离线装载

全部 pytest 经唯一互斥包装（`<venv>` 的 python 加 `<互斥包装>`）前台串行、一次一份；`-p no:cacheprovider`、`PYTHONDONTWRITEBYTECODE=1`；在副本里跑时把副本的 `src` 与仓库根加进 `PYTHONPATH`、`--basetemp` 指向副本内。**每一次开始时锁都空闲，全程等锁 0 秒。** 共 31 次调用（含 1 次 `--collect-only` 与入库卫生 1 次），单次最长 156 秒。

| # | 位置 | 对象 | 读数 | 起–止（UTC） | 用时 |
| --- | --- | --- | --- | --- | --- |
| 1 | 父副本 | 白名单 `-k` 四关键词 | 4 败／2 过／81 未选 | 19:27:36–19:27:38 | 0.91 s |
| 2 | 父副本 | 同上，`--tb=line` | 同上；四条 `DID NOT RAISE` | 19:28:02–19:28:05 | 0.95 s |
| 3 | 父副本 | `test_prob_day_cost.py` 整文件 | 196 过 | 19:28:05–19:28:08 | 1.48 s |
| 4 | 绿副本 | 白名单 `-k` 四关键词 | 6 过／81 未选 | 19:28:54–19:28:56 | 1.06 s |
| 5 | 绿副本 | 六文件 | 619 过 | 19:28:56–19:29:08 | 10.45 s |
| 6 | 父副本 | 接受面回归 19 例 | 19 过／68 未选 | 19:29:34–19:29:37 | 1.37 s |
| 7 | 绿副本 | 接受面回归 19 例 | 19 过／68 未选 | 19:29:37–19:29:40 | 1.33 s |
| 8 | 变异副本 | 白名单整文件未变异基线 | 87 过 | 19:58:38–19:58:44 | 4.41 s |
| 9 | 变异副本 | 变异 M1–M10（13 次调用，含 M6 的无效首跑与重跑） | 见第六节 | 19:58:44–20:01:05 | 每次 4.3–5.4 s |
| 10 | 变异副本 | N-6 变异：新测试整文件／`-k day_id`／旧测试整文件／还原后 | 2 败 194 过／2 败 26 过／194 过／196 过 | 20:01:40–20:01:52 | 1.40／0.88／1.29／1.33 s |
| 10a | 变异副本 | `--collect-only -k day_id`（只为核对实现说明的 28 例） | 28／196 | 约 20:01:35 | 0.78 s |
| 11 | 顶副本 | 七文件（白名单、日成本、`model_v2`、`plan_rows`、`end_of_data`、`decision_v2`、`t78_model_loading`） | 810 过 | 20:05:11–20:07:47 | 154.65 s |
| 12 | 顶副本 | `tests/test_t237_4_acceptance.py` 整文件（D125 补出） | 48 过 | 20:08:03–20:08:15 | 10.61 s |
| 13 | 工作树 | 守卫三件 | 80 过／3 跳 | 20:08:41–20:09:15 | 31.86 s |
| 14 | 顶副本 | 旧卡夹具、核、报告、写端切换四文件 | 162 过 | 20:13:17–20:13:30 | 10.57 s |

七文件的逐文件读数：白名单 87、日成本 196、`decision_v2` 36、`end_of_data` 22、`model_v2` 110、`plan_rows` 168、`t78_model_loading` 191。3 跳均为 `tests/test_t217_static_gate.py:97` 本机无 ruff 的既有跳过。「`test_t78_model_loading.py` 加三守卫 271 过／3 跳」＝191＋80，与实现说明自报一致。旧卡逐位用例（`TestCase9OldCardsBitIdentical` 四条）在 `test_t237_4_acceptance.py` 里通过。

入库卫生：本文件暂存后在工作树跑一次 `tests/test_repo_hygiene.py`，读数见下一行；该行写入后对最终内容再跑一次，第二次读数记在交件报告里。

入库卫生（第一次，暂存稿）：`11 passed`（9.38 s），2026-12-03T20:22:13–20:22:24Z，等锁 0 秒。

非 pytest 的探针（`python -I -B -X utf8`，脚本放自建目录、副本根作参数，先断言被审模块来自副本且 `MetaTrader5` 未被加载）：对抗探针三副本各一次（19:46:33–19:46:49，每次 5–6 秒）；T237-5 离线装载探针顶副本与父副本各一次（19:54:17–19:54:59，每次约 21 秒）；T237-3 同步对照与一次补核（约 20:10–20:14）。

**T237-5 第二段的离线装载读数**（顶副本 `e385ea2`；沿用 `tests/test_t78_model_loading.py` 的装载方式：`spec_from_file_location` 装载 `scripts/live_runner.py`，合成卡、合成模型、合成配置；硬闸 `sys.modules["MetaTrader5"] = None`；全程不连终端、不启动进程）：

| 用例 | 实际入口 `main`（`--once --dry-run --offline --paper`） | `validate_model_v2` 调用次数 | schema 层 |
| --- | --- | --- | --- |
| 含越界双写（`L=G=3.25`）的 `v2a` 模型文件 | 返回 2；零副作用；「模型策略预检失败：未支持的估计器 estimator.name='v2a'……」 | 0 | `load_model_v2` 抛 `ModelSchemaError`，点名 `lower_gross` 与最大上端 |
| 仅四键、只有 `G` 越界的 `v2a` 模型文件 | 同上 | 0 | 抛 `ModelSchemaError`，点名 `guard` |
| 合法 `v2a`（直存，对照） | 同样在估计器闸门拒 | 0 | 通过 |
| `wald-v1` 模型塞入双写 `d61` 记录 | 返回 2；零副作用；「……d61.version 在 wald-v1 估计器下必须为 null」 | 1 | — |
| 合法 `wald-v1` 的 v2 模型 | — | 2 | `_load_live_strategy_v2` 返回 `LevelDecisionV2T78` 新实例，不 `fit`，数据根未创建 |
| 旧 v1 模型 | — | — | `load_live_strategy` 返回 `LevelDecisionS1Demo`，不 `fit` |

直接调 `_load_live_strategy_v2` 装载含越界双写的 `v2a` 模型：抛 `ValueError`（估计器闸门），`validate_model_v2` 调用 0 次。父副本在实际入口的读数相同；差别只在 schema 层——父版 `validate_model_v2` 收下同一模型、`load_model_v2` 装下同一文件（即 B-1 缺口）。

## 四、对抗探针表（17 组；修后 74 过／0 败／5 观察；父版 44 过／30 败／4 观察）

标准库 `fractions`／`math`／`struct` 独立复算；`down64` 先用相邻浮点自检（20,008 例，反例 0）。父版的 30 项失败全部是「原版收下应拒的记录」，即这些探针的区分力所在。

| 组 | 做法 | 修后（`604cb11` 与 `e385ea2` 读数相同） | 父版 |
| --- | --- | --- | --- |
| P1 | `L=3.0` 恰在上端而 `G=3.25` 越界（`center=3.375, mean_w=3.5, radius=0.25`）：仅四键、双写；`lower_gross=2.25` 不位等 | 3 过：两形态都拒、点名 `guard`、超出 0.25；不位等先拒 | 2 收 1 拒 |
| P2 | 「`G` 恰在上端而 `L` 越界」能否构造 | 过：54,668 组随机四键恒有 `L ≤ G`（`c − |c−m| ≤ m`），不可构造 | 过 |
| P3 | `b_max=3.1` 与 `0.1` 及 ulp 邻域 | 11 过：恰等三形态收；高一 ulp 拒、超出量为精确 ulp；低一 ulp 收 | 3 收 8 过 |
| P4 | 位等先于上界；双写 `L=G=3.25` 点名 `lower_gross`；仅四键 `L=G=3.25` 与 ulp 例 | 5 过 | 3 收 2 过 |
| P5 | 四键与 `lower_gross` 的 NaN／±Inf／bool／字符串／null／容器／有损整数 39 例；JSON 的 NaN 字面量 | 2 过：既有门先拒，无泄漏 | 2 过 |
| P6 | `save_model_v2` 四种坏记录 | 5 过：写出前拒、目标目录零文件；合法对照写出 1 个文件 | 1 过 4 收（父版把坏模型写了出去） |
| P7 | 坏记录放第 1 格、末格；`wald-v1` 行塞 `d61` 记录三例 | 7 过 | 5 过 2 收 |
| P8 | 「超出 X」与标准库精确差逐位相同（6 例）；消息点名位置、`lower_gross`、`L`、最大上端、闭区间；仅四键不点名 `lower_gross` | 3 过 | 3 收 |
| P9 | `b_max=-2.0`：核真实导出、手造 `-1.75`、恰等 `-2.0`、高一 ulp | 7 过 | 4 过 3 收 |
| P10 | `b_max=-1.6e308`、`L≈1e308`：精确差超出 binary64 | 1 过 3 观察：仅四键、双写、经 `load_model_v2` 都拒，但抛 `OverflowError: integer division result too large for a float`；同值走直存是受控的 `ModelSchemaError` | 2 观察（收）1 过 |
| P11 | 随机支持 × 随机行 150 次核 | 过：导出全在支持内；位等成立的 128 例三种形态全收 | 过 |
| P12 | 非对称支持（上端 1.0／3.0／0.5） | 7 过 | 4 过 3 收 |
| P13 | 截在 `a`（`a=-0.0`、`5e-324`）；`guard=-0.0`、`lower_gross=-0.0` | 5 过 | 5 过 |
| P14 | 有损整数上端 `2**53+3` | 1 过 1 观察：实现取 `b_max=2**53+4`（最近舍入、比真实上端大 1），直存与仅四键同口径；再高一步拒 | 1 收 1 观察 |
| P15 | `load_model_v2` 四种坏记录；`check_model_identity_v2`、`build_model_v2` | 8 过 | 2 过 6 收 |
| P16 | 研究侧镜像 `scripts/research/t236/sparse.py::check_frozen_consistency` 对同一 B-1 双写 | 观察：只核两位等、不核范围，双写收 `(3.25, 3.25)`；同值直存 `validate_direct_lower_gross` 拒 | 观察（同） |
| P17 | 直存七例（恰等、高 1 ulp、低 1 ulp、`a`、NaN、bool、上端下一 ulp） | 7 过 | 7 过（直存路径未变） |

## 五、变异表（专用副本 `604cb11`；每次只跑 `tests/test_prob_d61_whitelist.py` 整文件 87 例）

| 变异 | 内容 | 读数 | 杀它的用例 | 结论 |
| --- | --- | --- | --- | --- |
| M1 | 删 `L` 的上界核对 | 2 败／85 过 | `test_dual_write_record_above_max_upper_bound_is_rejected`（两参数；断言消息含 `lower_gross`） | 杀 |
| M2 | 删 `G` 的上界核对 | 1 败／86 过 | `test_four_key_only_record_above_max_upper_bound_is_rejected` | 杀 |
| M3a | `L` 的 `>` 改 `>=` | 1 败／86 过 | `test_recomputed_values_at_the_max_upper_endpoint_are_accepted` | 杀 |
| M3b | `G` 的 `>` 改 `>=` | 1 败／86 过 | 同上 | 杀 |
| M3c | 两处都改 | 1 败／86 过 | 同上 | 杀 |
| M4 | `b_max` 换成 `a` | 9 败／78 过 | `test_frozen_only_is_accepted_when_reader_recomputation_matches[rows0-bounds0]`、`test_both_forms_are_accepted_when_each_matches[rows0-bounds0]`、`test_hand_example_with_dyadic_values_both_forms`、`test_frozen_key_set_must_be_exact`、`test_lossless_json_integers_are_accepted_as_binary64[1]`、`test_reader_recomputes_with_down64_not_round_to_nearest`、`test_four_key_only_record_above_max_upper_bound_is_rejected`、`test_recomputed_values_at_the_max_upper_endpoint_are_accepted`、`test_kernel_exports_stay_inside_the_support_bounds` | 杀 |
| M5 | 有理数比较换浮点比较（`lower_exact > float(b_max)`） | 87 过 | — | 存活；**等价变异**：`b_max` 恒为某个 binary64 值（`Fraction(_require_finite(...))`），两式同值，不可杀 |
| M6 | 错误消息去掉「超出 X」 | 87 过 | — | 存活；测试强度（非阻断 N-2） |
| M7 | `G` 的核对挪到 `L` 之前 | 2 败／85 过 | `test_dual_write_record_above_max_upper_bound_is_rejected`（两参数） | 杀 |
| M8 | `L` 的核对只对双写生效 | 87 过 | — | 存活；行为等价（`L ≤ G`，越界必被 `G` 的核对拦下），差别只在仅四键的消息点名，无用例钉 |
| M9 | 仅四键的消息也点名 `lower_gross` | 87 过 | — | 存活；测试强度 |
| M10 | 闭区间文案两端写反 | 87 过 | — | 存活；测试强度 |
| N6 | `validate_day_id` 往返闸门改 `if False:` | 日成本整文件 2 败／194 过；`-k day_id` 2 败／26 过 | `test_validate_day_id_rejects_non_strict[2027-W01-1]`、`test_day_id_round_trip_gate_rejects_iso_week_spelling` | 杀；同一变异体在旧测试文件下 194 全过 |

12 个 B-1 变异：7 杀、5 存活（1 个等价、4 个消息文案）。每个变异体施加时断言片段恰好命中一处，跑完还原并核 SHA-256 回到原值；M6 与 N6 另核了语法与差异。

## 六、D125 引用与整文件读数

按名 `git grep -l -F -- '<名字>' tests/`，另查模块别名（`from mt5quant.prob import model_v2 as mv`）、按路径装载与 monkeypatch 目标串。

| 函数 | 直接引用文件 | 间接或同名命中及理由 | 实际跑过的全文件（读数） |
| --- | --- | --- | --- |
| `_validate_d61` | `tests/test_prob_d61_whitelist.py`（仅模块 docstring 提及） | 调用点只有 `validate_model_v2` 一处，签名与调用方式未变；经它间接覆盖的文件同下一行的模型类测试 | `tests/test_prob_d61_whitelist.py`（87 过）；间接：`test_prob_model_v2.py`（110）、`test_prob_plan_rows.py`（168）、`test_prob_label_end_of_data.py`（22）、`test_prob_decision_v2.py`（36）、`test_t78_model_loading.py`（191）、`test_t237_4_acceptance.py`（48） |
| `validate_day_id` | `tests/test_prob_day_cost.py`（别名 `mv.validate_day_id`，7 处） | `src/mt5quant/prob/plan_rows.py` 导入（3 处）→ `tests/test_prob_plan_rows.py` 间接；`scripts/research/t236/sparse.py` 的同名函数是研究侧自有定义，`tests/` 无按名引用 | `tests/test_prob_day_cost.py`（196 过）、`tests/test_prob_plan_rows.py`（168 过） |
| `load_model_v2` | `tests/test_prob_d61_whitelist.py`、`tests/test_prob_model_v2.py`、`tests/test_t237_4_acceptance.py`（三者为导入加调用）、`tests/test_t78_model_loading.py`（monkeypatch 目标串） | `src/`、`scripts/` 里只有 docstring 提及（`scripts/live_runner.py` 第 398 行、`level_decision_v2.py` 第 6 行）；无别名导入 | 四文件整文件：87、110、48、191 过 |

**`tests/test_t237_4_acceptance.py` 不在任务书点名的七个文件里**（它对 `load_model_v2` 有四处真实调用），按共用条款第 3 条「新增真实引用一并跑全」补跑，48 过。

## 七、非阻断项与自报争议

**非阻断（不阻断 B-1 闭合的签出，也不阻断第四节的可签范围）。**

| # | 发现 | 证据 | 建议 |
| --- | --- | --- | --- |
| N-1 | 新增代码行的异常类型泄漏：错误消息里 `float(Fraction(lower_exact) - b_max)`、`float(Fraction(guard_exact) - b_max)` 在精确差超出 binary64 范围时抛 `OverflowError`（`integer division result too large for a float`），不是 `ModelSchemaError`；经普通 JSON 文件与 `load_model_v2` 可达，与 `load_model_v2` docstring「只抛 `ModelIntegrityError`／`ModelSchemaError`」不符。仍拒、无放水；实际离线装载入口 `main` 对预检段是 `except Exception` → 返回 2，行为无差别；受影响的只是直接调用 `validate_model_v2`／`load_model_v2` 且只接 `ModelSchemaError` 的调用方。触发条件极端（上端约 `≤ -0.8e308` 的支持配 `L ≈ +1e308` 的四键），核产不出 | 探针 P10；对照：同值直存是受控的 `ModelSchemaError` | 取超出量时兜住 `OverflowError`，回退为精确有理数文本或「超出 binary64 范围」；可并入下一次小提交。与补审 N-3、N-4 同类 |
| N-2 | 测试强度：错误文案的四个要素没有被已提交用例钉住——超出的量（M6）、仅四键的消息不得点名 `lower_gross`（M9）、闭区间文案（M10）、仅四键时点名 `L` 而非 `G`（M8）。裁决要求「错误点名记录位置和超出的量」，实现做到了（探针 P8），用例只匹配「最大上端」与 `lower_gross`／`guard` 子串 | 变异表 | 加三四条消息断言即可（如 `超出 0.25`、`超出 4.440892098500626e-16`） |
| N-3 | 文档：实现说明 §4 的 D125 段写「`load_model_v2` → `tests/test_prob_model_v2.py`、`tests/test_t78_model_loading.py` 与本次新增用例」，漏列 `tests/test_t237_4_acceptance.py`（第 56 行导入，第 782、809、874、1114 行调用） | 第五节 | 说明勘误一行；本评审已整文件补跑 |
| N-4 | 范围外观察：研究侧 `scripts/research/t236/sparse.py::check_frozen_consistency` 与修复前的 `_validate_d61` 同构（只核两位等、不核范围），对同一 B-1 双写仍收。裁决 Q2 把修复面限定在 `model_v2.py::_validate_d61`，本评审不把它计为反例 | 探针 P16 | 是否同步研究侧请 codex 裁定 |
| N-5 | 观察：`b_max` 取 `_require_finite` 舍入后的浮点，上端写作有损整数时可比真实上端大 1 个单位（`2**53+3` → `2**53+4`），直存与新增核对同口径 | 探针 P14 | 既有口径，与裁决「复用已核的 `b_max`」一致，无需处置 |

另备案两条文档观察：三份说明的补列只列 `model_v2` 的七个名字，`tests/test_t78_model_loading.py` 还引用 `generate_signals_v2`、`LevelDecisionV2`、`run_to_jsonable`（批① D125 行里的名字），补审 N-12 未点到；提交标题所称「批② 的日期勘误」在 diff 里是一段标注 2026-12-03 的规则勘误（内容是 B-1），没有改任何日期数字。

**自报争议。**

1. **T237-5 第二段的异常类型。** 任务书写「核整条拒载（`ModelSchemaError`）且零启动／交易副作用」。实际离线装载入口对任何 `v2a` 模型都在估计器闸门先拒，异常是 `ValueError`，`validate_model_v2` 根本不会被调到；`ModelSchemaError` 只能在 schema 层入口（`load_model_v2`／`validate_model_v2`）复现。本记录把「拒载、返回码 2、零副作用」记为成立，把「经 `_validate_d61` 在实际入口拒」记为当前不可达、待签。是否接受「估计器闸门拒＋schema 层 `ModelSchemaError`」作为该段的签收依据，请主会话与 codex 裁定。
2. **`L` 的上界核对的判别力是结构性的弱。** `L ≤ G` 恒成立（探针 P2），所以 `L` 的核对对「拒不拒」没有独立贡献，只决定消息点名；删掉它（M1）只被「消息含 `lower_gross`」的断言杀死。裁决要求 `L`、`G` 都核、错误点名记录位置，实现满足；这里只说明它的验证只能经消息进行。
3. **M5 的存活不计测试缺口。** 浮点比较与有理数比较在此处同值（`b_max` 与两个复得值都是 binary64），是等价变异。
4. **未用分支 CI。** 按任务书，本记录的所有读数来自本机副本与工作树。

## 八、文档核对

- **实现说明 `docs/research/d127-b2-bound-2026-12-03.md`**：§1 缺口表四行与父版读数一致；§2 修法与代码一致，「下端不必再核、上端恰等不是越界」成立；§3 读数「4 败／2 过」「619 过」「N-6 变异 2 败／26 过」「271 过／3 跳」逐项复现；§2「接受面的变化」与探针一致；§4 D125 段漏列一个文件（非阻断 N-3）；§5 下游三处与裁决一致；头部「独审：待派」留待签收时补。
- **父红档**：命令行、读数、四条失败 ID 与本评审的复现逐条相同；「日 ID 组 28 过」即 `-k day_id` 的 28 例。
- **T237-3「2026-12-03 同步」**：第 1 条（`d61` 三种写法）与代码一致；第 2 条（机会串规则）用 19 例对照——严格 v1 原串收、大写十六进制拒、真实旧模板（无亚秒与非零六位微秒）收、三位小数与带偏移时点拒、动作 `A5` 拒、未知 `tk-` 版本拼成旧模板拒、`tk-v1` 拼成旧模板拒、前导空白与全角冒号与大小写变体拒、命名空间外非空白旧串保留、空串与纯空白拒，全部一致；`.000000`（零微秒）被拒与「时点须规范化回同一串」一致；BOM、NUL、零宽空格前缀目前归 legacy，与该条自述「Q3 的扩展待后续小提交落地」相符。读入口与建桥同用 `classify_opportunity_id`。第 3 条：`DAY_COST_KEYS` 五键、`_DAYS_ID.fullmatch` 全串匹配、`validate_day_id` 往返闸门，一致。
- **三批说明**：补列的七个名字在 `tests/test_t78_model_loading.py` 里都有真实引用（`build_model_v2`、`cost_pair`、`d40_row`、`d61_bound`、`per_cell_entry`、`save_model_v2` 为导入加调用，`load_model_v2` 为 monkeypatch 目标串）；「评审在工作树补跑整文件 191 过」是补审的历史读数，归属未改；批②说明的「2026-12-03 勘误」与代码一致、原文保留；批③说明关于 N-6／C-M11 的表述与本评审的变异读数一致。

## 九、未做及遗留、证据路径、越限声明

- **未做**：未评审 T236-d 与跟进批的推进部分；未用分支 CI；本机无 ruff，守卫里依赖它的 3 例跳过；N-1 的泄漏只在 `validate_model_v2`、`load_model_v2` 与 `main` 三处验证，未逐一核对其它直接调用 `validate_model_v2` 的调用方；研究侧 `sparse.py` 的同一缺口只做了 1 例观察；没有在父版上重跑区分性探针以外的测试组合。
- **证据路径**：读数全部记在本记录；原始输出与探针、变异脚本在 `%TEMP%\<自建目录>`，评审结束时按任务书删除。
- **git（全只读，除本文件外）**：`rev-parse`、`status --porcelain`、`log`、`show`、`diff --stat`／`--numstat`、`grep`、`archive`、`hash-object`、`config --get core.autocrlf`（一次，只为确认副本行尾）。写入工作树的命令只有 `git add` 本文件与 `git commit --only -- <本文件>`；不推送、不合并、不改 git 配置、不建 worktree、不 amend／rebase。
- **pytest**：31 次调用，全部经互斥包装、前台串行、一次一份，单次最长 156 秒，等锁 0 秒；工作树里的两次（守卫三件、入库卫生）带 `-p no:cacheprovider`、不写字节码、`--basetemp` 指向工作树之外，跑前后 porcelain 为空。
- **探针与变异**：只在 `git archive` 的副本里做；探针以 `python -I -B -X utf8` 运行，硬闸 `sys.modules["MetaTrader5"] = None`；变异只改副本里的 `model_v2.py`，先行备份、逐次还原并核 SHA-256。
- **过程披露**：探针与变异脚本有过几处我自己的笔误，都当场修正且只影响探针，不影响被审代码的读数——探针里的 `break` 条件、`import struct`、`c − |c−m|` 的化简、P3／P5／P9／P14 的预期取值、`dataclass` 模块的 `sys.modules` 登记、成功返回值的格式化、正则里的切片写法；M6 的首跑因为我漏了一个右括号而语法不通（读数无效），修正后核过语法与差异再重跑。
- **越限声明**：无越界。未访问生产根目录；未连终端；未 `import MetaTrader5`；未操作计划任务；未读真实 tick、行情、锁箱、留出段、生产台账；未联网；未 `pip install`；未结束任何进程（没有 taskkill、Stop-Process、kill，也没有用到 TaskStop）；时间取系统时钟 UTC；提交身份用工作树现有配置。本记录不含本机绝对路径、账号、服务器名、主机名、生产根目录名。
