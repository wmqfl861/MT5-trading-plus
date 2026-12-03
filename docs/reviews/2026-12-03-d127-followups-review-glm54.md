# 2026-12-03 · D127 生产端跟进批（前三批评审非阻断项 F1–F4）D62 独立复审（GLM-5.4／max）——**签出，最终结论绑定 `a0d248d`**（对 `a50d5b9` 的签出见 §一–§九，对 `a0d248d` 的增量独签见 §十）：Spec／Quality 双栏通过，无阻断；F1–F4 逐条对出处落实，`a50d5b9` 的增量（F1 消息断言 8 例＋实现说明勘误）独立复核成立；父红、绿测、官方六变异、哈希七项与前向兼容读数全部独立复现；Flash 记录的四条非阻断与四条争议裁定经复核同意（第②条的理由有订正）；新记非阻断六条，其中一条是 F1 的同类残留——超范围整数放在 `denominator` 时五条路径仍外泄 `OverflowError`（既有、`a50d5b9` 未闭合，建议的直接父红测法实测 5 红）；**增量独签 `a0d248d`：主会话按「直接父红 → 修复 → 文档」闭合该残留（`d9c83aa` → `b6988bd` → `a0d248d`），修复与 §五 N1 的最小修法逐行一致、无夹带，合法输入行为逐位不变，N2 的存活变异现被杀；无阻断**

- **评审人**：D62（未参与本批实现的独立复审人；`a50d5b9` 的复审与 `a0d248d` 的增量独签均为同一评审人，同样未参与 `d9c83aa`／`b6988bd`／`a0d248d` 的实现）。
- **评审模型与思考等级**：GLM-5.4／思考等级 max（均为运行环境自报的模型名与推理档位；主会话可据实际请求或用量记录核验，D129）。
- **时间**（`date -u`，UTC）：对 `a50d5b9` 的复审——2026-12-03T02:01:46Z 起；02:45Z 之后因编码套餐用量上限中断，04:06Z 续做（经过见 §九）；终稿 2026-12-03T05:00Z。**增量独签（`a0d248d`）**——2026-12-03T05:26:47Z 起，终稿 2026-12-03T06:41Z；时段内无用量中断（上下文压缩一次，经过见 §十留痕）。
- **可回查的脱敏会话标识**：`sess_subagent_agent_108fc73b-cbb4-40d0-…`（三段同一会话）。
- **对象**：分支 `d127-followups`。对 `a50d5b9` 的复审：**待合入固定顶 `a50d5b9`**（父 `e0e92d2`）。提交链：`9755d38`（起点）→ `56846ff`（红测＋证据档）→ `7c82bb9`（实现）→ `cfabf9a`（实现说明）→ `e0e92d2`（Flash 评审记录）→ `a50d5b9`（勘误：F1 消息断言 8 例＋实现说明勘误，`model_v2.py` 零改动）→ `31f2ec3`（本记录首次提交）。其后主会话按本记录 §五 N1、N2 闭合：`d9c83aa`（直接父红：两条新用例＋父红档）→ `b6988bd`（修复：只改 `_validate_day_cost_entry`）→ `a0d248d`（文档）。**最终结论绑定 `a0d248d`（§十）**；`e0e92d2` 与 `a50d5b9` 的读数保留为对照。
- **依据**：复审任务书与原任务书（主会话）；codex 2026-12-03 裁决（main `ee79673`：Q3 跟进批行与每支顺序、Q5 核销表、Q7 留痕）；Flash 评审记录 `docs/reviews/2026-12-03-d127-followups-review.md`（`e0e92d2`）；实现说明 `docs/research/d127-followups-2026-12-03.md`（`cfabf9a` 版与 `a50d5b9` 勘误版）；证据档 `docs/reviews/probes/2026-12-03-d127-followups-parent-red.txt`；出处：第三批评审 §五 N1–N3、第二批评审 §五 N1；主会话 02:25Z（评审对象更新为 `a50d5b9`）与 04:05Z（续做）两份通知；增量独签（`a0d248d`）：主会话 05:26Z 的通知、新父红档 `docs/reviews/probes/2026-12-03-d127-followups-denominator-parent-red.txt`（`d9c83aa`）、实现说明 `a0d248d` 版。
- **基线核对**：
  - `e0e92d2`：`git rev-parse --short HEAD` = `e0e92d2`、`git status --porcelain` 为空（开始时）；`git diff --name-only 9755d38 e0e92d2` 恰六个文件（`src/mt5quant/prob/model_v2.py`、`tests/test_prob_day_cost.py`、`tests/test_prob_d61_whitelist.py`、证据档、实现说明、Flash 评审记录）；numstat：`model_v2.py` +10／−6（三个 hunk）、两份测试 +62／+30、证据档 +57、实现说明 +74、Flash 记录 +139。
  - `a50d5b9`：`git diff --name-only 9755d38 a50d5b9` 仍是同一组六个文件；`git diff --numstat e0e92d2 a50d5b9` = 实现说明 +19／−1、`tests/test_prob_day_cost.py` +29，无其它文件；`model_v2.py` 的 blob 在 `7c82bb9`、`e0e92d2`、`a50d5b9` 同为 `0d2df548…ab3590`；`git status --porcelain` 在 02:25Z、04:06Z 两次核对均为空。
  - 核与钉死文件：`d61_v2a.py`、`decision_v2.py`、`opportunity_id.py`、T217 钉死五文件（`level_decision.py`、`prob/tables.py`、`prob/decision.py`、`research/candidates.py`、`validation/prob_mode.py`）及 `level_decision_v2.py`、`config/gates.toml` 的 blob 在 `9755d38` 与 `e0e92d2` 逐一相同（`git rev-parse <提交>:<路径>` 比对；`a50d5b9` 相对 `e0e92d2` 只改两文件，故同样相同）；D118 路径、`tests/fixtures_p2v2/` 零改动（diff 清单覆盖）。
  - `a0d248d`：`git status --porcelain` 开始时为空；`git diff --name-only 31f2ec3 a0d248d` 恰四个文件（实现说明 +10、新父红档 +7、`src/mt5quant/prob/model_v2.py` +13／−5、`tests/test_prob_day_cost.py` +36）；相对起点 `9755d38` 共八个文件，`model_v2.py` 累计 +21／−9；钉死文件与白名单测试的 blob 未变（详见 §10.1）。
  - 哈希七项独立复算（只从 `git show 7c82bb9:<路径>` 原始字节算）见 §二.5；`a0d248d` 的增量文件哈希见 §10.1。
- **方式**：工作树只读；探针、变异与测试一律在 `%TEMP%` 下自建目录 `%TEMP%\zc-d127-rr-glm54-20261203` 的 `git archive` 副本里做（`parent`＝`9755d38`＋`56846ff` 两份测试、`impl`＝`e0e92d2`、`mut`＝`e0e92d2` 变异靶、`fwd`＝`e0e92d2`＋`dd29b67` 两份文件、`a50`＝`a50d5b9`（兼作 `a50d5b9` 变异靶与前向兼容）、`b4`＝`dd29b67` 自身树）；pytest 全部经互斥包装前台串行（`<venv>` python＋互斥包装脚本，`-p no:cacheprovider`，`PYTHONDONTWRITEBYTECODE=1`），一次一份；探针脚本放自建 `probes` 目录、副本根作参数，以 `python -I -B -X utf8` 运行；变异经自写施加器施加（每个模式先核 old 串在 pristine 里恰出现一次），每跑完从 pristine 还原并核 SHA-256。注意：本机 `core.autocrlf=true`，`git archive` 解出的文件是 CRLF 物化（与工作树检出相同）；为让变异基线与 blob 逐字节一致，各副本的 `model_v2.py` 与放入的测试文件均以 `git show` 原始字节（LF）覆盖，覆盖后 SHA-256 与 §二.5 一致。增量独签（`a0d248d`）另建同级自建目录 `%TEMP%\zc-d127-rr2-glm54-20261203`（副本 `p31`、`fix`，做法相同，见 §十留痕）；两个自建目录都在结束后删除。唯一写入：本文件。

## 结论

**最终结论：签出，绑定 `a0d248d`（增量独签见 §十；阻断无）。** 下面是对 `a50d5b9` 的签出正文，保留为对照，其中 §五 的 N1、N2 已在 `a0d248d` 闭合、N6 的 §6 两处已更正（处置见 §十.5）。

**签出（`a50d5b9`）。** 四条跟进项逐条闭合：F1——`_require_finite` 对超出 binary64 范围的整数一律 `ModelSchemaError`，消息＝指位前缀＋「溢出」＋原值 repr，四个入口与模型、记录层的全部调用点收口，`a50d5b9` 新增的 8 例把「类型恰为 `ModelSchemaError`／指位／含原值」三条断言各自钉住；F2——`c` 与 `numerator` 须非负且 8 字节不是 −0.0，3×3×3 矩阵与行权三值全部按预期，`+0.0` 与整数 0 照旧合法；F3——两条判别格用例确实区分逐项累加与 `math.fsum`，「3.12 起 `sum()` 是补偿求和」在 3.12.10 实测属实；F4——m5 用例单靠显式 `radius > 0` 门承重（施加 m5 后该模型被接受），m6 判别格恰差 1 ulp（施加 m6 后接受与拒绝对调），两条用例与既有用例互补不重复。直接父版红 5 红／251 过、实现版与勘误版绿测、官方六变异、哈希七项、前向兼容 157 过全部独立复现。无阻断项；新记非阻断六条（§五），其中 N1 是 F1 的同类残留，附最小修法与直接父红测法。

| 栏 | 结论 | 依据 |
| --- | --- | --- |
| Spec | 通过（F1–F4 逐条对出处落实；`a50d5b9` 增量成立，见 §一、§八） | 代码落点＋已提交测试＋评审探针＋变异＋直接父红复现 |
| Quality | 通过（见 §二–§四、§六） | 父红复核、29 次变异运行、七组探针、文档一致性与入库卫生、哈希复算、前向兼容实验 |

**阻断清单：无。**

## 一、F1–F4 对照表

| # | 出处的要求 | 落点（`src/mt5quant/prob/model_v2.py`，+10／−6；`a50d5b9` 未动） | 证据（本复审实测） | 结论 |
| --- | --- | --- | --- | --- |
| F1 | 第三批 N1：超范围整数经 `_require_finite` 泄漏 `OverflowError` 而非 `ModelSchemaError` | `_require_finite` 加 `except OverflowError` → `_err(f"{name} 的整数超出 binary64 范围（溢出），收到 {value!r}")` | `10**400`、`-(10**400)`、`2**1024`、`-(2**1024)` 在 `_require_finite` 直调、日权条目、`cost_pair`、`day_equal_weight_cost`、`validate_model_v2`、`reconcile_day_pricing` 一律 `ModelSchemaError`，消息带指位前缀、「溢出」与原值 repr（§二.3 表 A／B）；`1e308`、`10**308`、`2**1024−2**971`、`2**53+2` 照常接受；父版同位全部外泄 `OverflowError`（parent 副本对照）。一处改动覆盖全部调用点：`bracket.sl_atr`、`estimator.lb_z`、`support.bounds` 两端、`prob_table` 两处、`d40` 两处、`LabelRecord` 三项、`PricingRecord` 四项共 15 处由 `OverflowError` 变为 `ModelSchemaError`（探针 P1 节 E）。测试：父红四例；`a50d5b9` 新增 8 例；变异 f1 在 `e0e92d2` 4 红、在 `a50d5b9` 12 红，sh（改抛普通 `ValueError`）4／12 红，sa／sa2／sa3（消息去原值／去「溢出」／去指位）各 8 红，sa4（取绝对值）4 红（§二.2）。**同类残留 R1**：超范围整数放在 `denominator` 时，日权条目、`cost_pair`、`_validate_cost`、`validate_model_v2`、`reconcile_day_pricing(model=…)` 五条路径仍外泄 `OverflowError`（既有，见 §五 N1） | 通过（按出处描述的触发位）；R1 记非阻断 |
| F2 | 第三批 N2：纯 schema 层 `{c: -0.0, numerator: -0.0, denominator: 1}` 可过全量校验 | `_validate_cost`：`if c < 0.0 or _same_binary64(c, -0.0)`（两口径共用）；`_validate_day_cost_entry`：`numerator` 同式 | 日权 `_validate_cost` 与 `cost_pair` 两面 3×3×3 矩阵（§二.3 表 C）：恰在 `c ∈ {+0.0, 整数 0}` 且 `numerator ∈ {+0.0, 整数 0}` 时接受，其余全拒，分母 1／2／5 无差别；行权：`+0.0`、整数 0 接受，`-0.0` 拒（父版接受）；模型级（`build_model_v2` 构造即校验）同上，JSON 往返后 `-0.0` 保持 `-0.0`、仍被拒。整数 0 按 `+0.0` 接受（`float(0)` 的 8 字节为全零）。既有 `test_day_entry_zero_must_be_positive_zero` 仍绿。变异 f2num／f2c 各 1 红（`a50d5b9` 上失败行 `:545` `cost_pair` 面、`:547` 行权面），sb 1 红、se 2 红、sg 3 红 | 通过 |
| F3 | 第三批 N3：`fsum/len` 对逐项累加的纯舍入轴无用例 | `tests/test_prob_day_cost.py` 追加 `_sequential_sum` 与两例（实现不动） | 标准库实测（3.12.10）：`[1e16,1.0,1.0]` 逐项累加 `4341c37937e08000`（`1e+16`）、`math.fsum` 与 `sum()` 均 `4341c37937e08001`；`[0.1]*10` 逐项累加 `3fefffffffffffff`（`0.9999999999999999`）、`fsum` 与 `sum()` 均 `3ff0000000000000`（`1.0`）；两例的日均值位型都不同——判别成立；「3.12 起 `sum()` 对浮点用补偿求和」属实。变异 m2：4 红（两条新用例＋既有的 `test_day_equal_cost_rejects_overflowing_sum`、`test_day_equal_cost_adding_a_signal_changes_only_that_days_mean`） | 通过 |
| F4 | 第二批 N1：变异 m5（`radius > 0` 门移除）、m6（`_down64` 退化为就近舍入）不被现有 78 例区分 | `tests/test_prob_d61_whitelist.py` 追加两条 | m5（探针 P4）：核输出 `mean_w = guard` 位等关系不成立（`mean_w=0.035750000000000004`、`guard=-0.37920254842770473`）；`radius=±0.0` 时 `down64(max(a, mean_w − ±0.0))` 与 `mean_w` 位等（两格），guard 自洽、位等后备不会拒；pristine 拒且消息指 `frozen.radius`；**施加 m5 后同两格被接受**。m6：判别格 `exact = Fraction(0.1) − Fraction(1.2)`，就近舍入 `bff1999999999999`（`-1.0999999999999999`）、down64 `bff199999999999a`（`-1.1`），`Fraction(nearest) > exact > Fraction(down)` 真、恰差 1 ulp；pristine 接受 down64、拒就近；**施加 m6 后两者对调**。被审 `mv._down64` 与测试文件自带实现在 20000 个随机有理数上位等。互补性：既有 `test_radius_must_be_strictly_positive` 的 guard 保持核导出值，施加 m5 后改由 guard 位等后备拒（无法归因）；既有接受用例所在格（400 行×TEST 的 L／G、30 行×WIDE）就近舍入与 down64 恰好相同或截在 a，故抓不到 m6。变异 m5 2 红（恰两条新例）、m6 1 红、sd（`_down64` 改向上定向）1 红（仅新 m6 例） | 通过 |
| 不该做的没做 | — | — | 核与钉死文件 blob 全同（基线核对）；S1（`classify_opportunity_id` 变体收紧）在分支上无代码或测试改动（codex Q5 第 1 项另立）；构造层 `day_equal_weight_cost` 对输入 `-0.0` 零改动——`{D1:[-0.0]}`、`{D1:[-0.0,-0.0]}`、`{D1:[0,-0.0]}`、`{D1:[-0.0],D2:[-0.0,0.0]}` 的分子、商、逐日均值 8 字节均为 `0000000000000000`（`math.fsum([-0.0])` 给 `+0.0`），`day_cost_pair` 产出条目过 `_validate_cost`（探针 P3；父版与实现版输出逐字相同） | 通过 |

## 二、Quality

### 2.1 父红复核

在 `git archive 9755d38` 副本里放入 `56846ff` 的两份测试（`git show` 原始字节，逐文件核 SHA-256），经互斥包装跑这两份：**5 failed / 251 passed（6.02s，等锁 0s，02:23:55–02:24:03Z）**——`test_out_of_range_integers_are_controlled_rejections[entry/construct/model/reconcile]` 四例 `OverflowError: int too large to convert to float`（`decision_v2.py:147`）＋ `test_signed_zero_cost_pair_is_rejected_even_when_the_quotient_matches` `DID NOT RAISE ModelSchemaError`（`test_prob_day_cost.py:513`）。失败名单、异常类型、行号与证据档节 A 逐行一致。实现说明自报的第一次父红（6 红／249 过，含 F3 一例测试自身错）无载体，无法复核，只核计数自洽（6＝入档 5＋1）。

### 2.2 变异表（靶：副本内 `model_v2.py`；每次改完即跑、跑完还原并核 SHA-256＝pristine）

| 变异 | 内容 | `e0e92d2`（两份测试） | `a50d5b9`（两份测试） | 与证据档／Flash |
| --- | --- | --- | --- | --- |
| m2（官方） | `_fsum_exact` 的 `math.fsum(values)` → 显式朴素循环 | 杀：4 失败／252 过 | 杀：4 失败／260 过 | 一致 |
| m5（官方） | `if not nums["radius"] > 0.0:` → `if False:` | 杀：2 失败／254 过 | 杀：2 失败／262 过 | 一致 |
| m6（官方） | `_down64` 的 `if Fraction(result) > exact:` → `if False:` | 杀：1 失败／255 过 | 杀：1 失败／263 过 | 一致 |
| f1（官方） | `_require_finite` 的 `except OverflowError` → `except KeyError` | 杀：4 失败／252 过 | 杀：12 失败／252 过 | 一致（`a50d5b9` 多 8 例） |
| f2num（官方） | `numerator` 的 `_same_binary64(…, -0.0)` 门移除 | 杀：1 失败／255 过（`cost_pair` 面） | 杀：1 失败／263 过（失败行 `:545`） | 一致 |
| f2c（官方） | `c` 的 `_same_binary64(…, -0.0)` 门移除 | 杀：1 失败／255 过（行权面） | 杀：1 失败／263 过（失败行 `:547`） | 一致 |
| sa（Flash 自加） | F1 分支消息去掉 `{value!r}` | **存活**：256 全过 | **杀**：单跑 `test_prob_day_cost.py` 8 失败／175 过；两份 8 失败／256 过（均停 `:535`） | Flash 存活；`a50d5b9` 自报 8／175 ✓ |
| sb（Flash 自加） | `numerator` 门 `or` → `and` | 杀：1 失败／255 过（`:516`，`cost_pair` 面） | 未另跑 | 一致 |
| sc（Flash 自加） | `_fsum_exact` 的 `except OverflowError` → `except KeyError` | 杀：1 失败／255 过（溢出用例） | 未另跑 | 一致 |
| sd（Flash 自加） | `_down64` 改向上定向 | 杀：1 失败／255 过（仅新 m6 例） | 未另跑 | 一致 |
| se（Flash 自加） | `c` 门 `< 0.0` → `<= 0.0` | 杀：2 失败／254 过 | 未另跑 | 一致 |
| sf（本复审） | `_validate_cost` 去掉 `c < 0.0`（只留 −0.0 位等门） | 两份内**存活**（256 全过）；回归集 11 文件上杀：1 失败／678 过（`tests/test_prob_model_v2.py::test_cost_unit_and_pair_validation`） | 未另跑 | — |
| sg（本复审） | `_same_binary64` → 浮点 `==` | 杀：3 失败／253 过 | 未另跑 | — |
| sh（本复审） | F1 分支改抛普通 `ValueError` | 杀：4 失败／252 过 | 杀：12 失败／252 过 | — |
| sn（本复审） | `_validate_day_cost_entry` 去掉 `numerator < 0.0` | 两份内**存活**（256 全过）；回归集 11 文件上**存活**（679 全过） | 未另跑 | — |
| sa2（本复审） | F1 消息去掉「溢出」 | — | 杀：8 失败／256 过（`:535`） | — |
| sa3（本复审） | F1 消息去掉指位前缀 | — | 杀：8 失败／256 过（`:534`） | — |
| sa4（本复审） | F1 消息写 `abs(value)!r` | — | 杀：4 失败／260 过（`sign=-1` 四例，`:535`） | — |

官方六个全杀且读数逐项相同；Flash 自加五条全部复现。本复审新得两条存活：sf（负的行权 `c` 的拒绝只被回归集第三份文件钉住，两份测试内不钉）与 sn（见 §五 N2）。

### 2.3 对抗探针（标准库＋副本内分支自身代码；`python -I -B -X utf8`；P1–P5 在 `a50d5b9` 副本上的输出与 `e0e92d2` 逐字相同）

**表 A　溢出类型表**（`MSE`＝`ModelSchemaError`；`A`＝接受；其余为外泄的异常类名）

| 值 | `_require_finite` | `_require_binary64` | 日权条目 | `day_equal_weight_cost` | `cost_pair` | `validate_model_v2` | `reconcile`（`cost_of` 返回值） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `10**400` | MSE | MSE | MSE | MSE | MSE | MSE | MSE |
| `-(10**400)` | MSE | MSE | MSE | MSE | MSE | MSE | MSE |
| `2**1024`、`-(2**1024)` | MSE | MSE | MSE | MSE | MSE | MSE | MSE |
| `1e308`（float） | A | A | A | A | A | A | MSE（四枚 1e308 精确和溢出；单枚 1e308＋对齐的 `pricing.c` 则接受） |
| `10**308`（int） | A（→1e308） | MSE（有损） | A | A | A | A | 同上 |
| `2**1024−2**971`（int，最大有限值） | A | A | A | A | A | A | 同上 |
| `2**53+1`（int，有损） | A（→`9007199254740992.0`） | MSE（有损） | A | A | A | A | MSE（夹具默认 `c_opportunity` 与复算商不符，非溢出） |
| `-(2**53+1)` | A | MSE | MSE | MSE | MSE | MSE | MSE |
| `2**53+2`（int，无损） | A | A | A | A | A | A | MSE（同上，非溢出） |
| `True`、`inf`、`-inf`、`nan`、`'1'`、`None`、`0.05j` | MSE | MSE | MSE | MSE | MSE | MSE | MSE |

父版对照：四个溢出值在除 `_require_binary64` 外的各列一律 `OverflowError`。全程无 `TypeError`／`KeyError` 外泄。

**表 B　F1 消息**：`10**400`、`-(10**400)`、`2**1024` 在直调与四入口的消息均以指位前缀开头（`x`、`e.numerator`、`cost['2027-01-04']`、`cost.per_pair['S1|A3'].c`、`cost_of(…)`）、含「溢出」、含原值 repr（负号保留）。

**表 B′　同类残留（R1）：超范围整数放在 `denominator`**（走 `_require_int`，不经 `_require_finite`；`e0e92d2`／`a50d5b9`／父版三者相同，15 格逐一实测）

| 入口 | `denominator = 10**400` | `denominator = 2**1024` | `denominator = -(10**400)` |
| --- | --- | --- | --- |
| `_validate_day_cost_entry({"c": 0.0, "numerator": 0.0, "denominator": d})` | **`OverflowError`** | **`OverflowError`** | MSE（`须 ≥ 1`） |
| `cost_pair(c=0.0, n=1, …, numerator=0.0, denominator=d)` | **`OverflowError`** | **`OverflowError`** | MSE |
| `_validate_cost`（日权） | **`OverflowError`** | **`OverflowError`** | MSE |
| `validate_model_v2`（`build_model_v2` 构造） | **`OverflowError`** | **`OverflowError`** | MSE |
| `reconcile_day_pricing(…, model=…)` | **`OverflowError`** | **`OverflowError`** | MSE |

行权条目的 `n = 10**400` 被接受（`n` 只核 ≥1、不参与算术）；`denominator = 2**53+1` 被接受（有损整数日数，商为 0）。原因：`numerator / denominator` 一行在把大整数转 float 处抛 `OverflowError`（标准库事实：`0.0 / 10**400` 即抛），F1 的修法只包了 `_require_finite`。

**表 C　负零矩阵**（`A`＝接受，`R`＝`ModelSchemaError`；日权 `_validate_cost` 与 `cost_pair` 两面逐格相同；分母 1／2／5 无差别）

| `c` ＼ `numerator` | `+0.0` | `-0.0` | 整数 0 |
| --- | --- | --- | --- |
| `+0.0` | A | R | A |
| `-0.0` | R | R（父版 A——N2 缝） | R |
| 整数 0 | A | R | A |

行权 `_validate_cost`：`+0.0` A、`-0.0` R（父版 A）、整数 0 A。模型级 12 格与上表一致；记录层与对账层（本批未改、父版与实现版相同）：`LabelRecord(cost_r=-0.0)` 接受且 `to_dict`／`from_dict` 往返保持 `-0.0`；`PricingRecord(c_opportunity=-0.0)` 接受（行权、日权皆然）；对账时 `cost_of` 返回 `-0.0` 被接受且复算商为 `+0.0`，`pricing.c_opportunity=-0.0` 被商的位等拦下（§五 N5）。

**其余各组**：

- 构造层（P3）：见 §一「不该做的没做」；`-5e-324` 这类真负值被「须 ≥ 0」拒。生产写端 `level_decision_v2.py` 的行权成本写法是 `c = sum(v) / len(v)`——`sum()` 从整数 0 起累加，对 `[-0.0]`、`[-0.0]*5`、`[-0.0, 0.05]` 等都得 `+0.0`（8 字节全零），故行权口径拒 `-0.0` 的延伸打不到唯一的生产写者。
- 回归面（P5）：wald 行权、v2a 日权、白名单直存三个最小合法模型在父版与实现版都通过（含 JSON 往返）；带 `1e308` 的字段（行权 `c`、`bracket.sl_atr`、`estimator.lb_z`、`prob_table.r_win`、日权 `c=numerator=1e308, denominator=1`、`support.bounds` 上端、`d40.r_win`）照常通过。
- 两种口径（codex Q5 点名，P1 节 F 与 P0）：`2**53+1`——`_require_finite` 接受并转最近 float（`9007199254740992.0`），`_require_binary64` 拒；溢出整数 `10**400`、`2**1024`——两者都拒且都是 `ModelSchemaError`；`2**53+2`——两者都接受。见 §三.2②。
- F3／F4 的标准库事实：见 §一。
- 无 `.git` 副本里的守卫三件（环境观察）：在 `e0e92d2` 副本实跑 **7 failed / 73 passed / 3 skipped（8.98s）**，七例全是 `subprocess.CalledProcessError`（`git ls-files`、`git show <钉死提交>:<路径>`、`git ls-files -- '*.py' '*.pyi'` 返回 128），即副本没有 `.git`；73＋7＝80，与工作树的 80 过对上。

### 2.4 代码质量

改动最小（+10／−6，三个 hunk，无新导入；`a50d5b9` 未动实现）；错误消息指位并带原值；`_require_finite`、`_validate_day_cost_entry` 的 docstring 与实现一致（前者写明收 `OverflowError`，后者写明负零按 8 字节拒的理由）。T217 的 F401 守卫：本机共享 `<venv>` 未装 ruff，该例在本地是既有跳过（3 跳之一），CI 上才真跑；本批 diff 不涉及任何导入语句，不会新增 F401。

### 2.5 文档一致性与哈希表（口径 `git show 7c82bb9:<路径>` 原始字节；评审独立复算）

| 路径 | 原始字节 SHA-256 | 字节 | blob | 与自报 |
| --- | --- | ---: | --- | --- |
| `src/mt5quant/prob/model_v2.py` | `408f806a92bf491fb001e975ba5ec7e56ed67ad089cc4845141d71905121dc07` | 107,391 | `0d2df548…ab3590` | 一致 |
| `tests/test_prob_day_cost.py`（`7c82bb9`／`56846ff`／`e0e92d2` 同一 blob） | `312858c69d7852fc50bd3cc421cdef1e97e8e8c204e6560c193938a5fe857ebb` | 26,036 | `bc328c5b…639a32` | 一致 |
| `tests/test_prob_d61_whitelist.py` | `a4af3c450d2a02224f41a2a62c3ff0e4486856c6b582df3f7ae5e70b17ed0194` | 20,160 | `a1c3ddd5…600709` | 一致 |
| 证据档 | `f524cde7e6d2098dc08e10640dae8a1f00c8b07e87e6c89ad8f1e1e49953f6dc` | 4,019 | `d3b2bb9f…f3d552` | 一致 |
| `src/mt5quant/prob/d61_v2a.py`（未改） | `9ca551ca57ec8f761a10bf549d4b44b2dbc03c4dfc4d72425eae86fa6c3f70e9` | 10,795 | `aa58e328…30d6b0` | 一致 |
| `src/mt5quant/prob/decision_v2.py`（未改） | `91da496f70982b4eca7fd97e61bf9a44d42e9f3cbcb8bc640082781f8f3e3e9f` | 41,135 | `a352fe03…cd5a1d` | 一致 |
| `src/mt5quant/prob/opportunity_id.py`（未改） | `4ec3f1b9d7392246c47e905ce8a5609ec78db90965e0bd99d320c81785b6bddd` | 11,282 | `eb6d628a…c048d0` | 一致 |

`a50d5b9` 增量两文件（自报未给哈希，评审实算备查）：`tests/test_prob_day_cost.py` 27,357 字节、blob `add5ddc0`、SHA-256 `4ef7ab7179aa5afe6103b6d42aa1a0424d35aa73ef1b7efd6eacdea36d94ef6c`；实现说明 11,634 字节、blob `7f57563b`、SHA-256 `2238c4be1787fd0c394298fa21d1c89a8d33bb7ce6be3811c36b0527d0a1cd51`。前向兼容用 `dd29b67:src/mt5quant/prob/plan_rows.py` SHA-256 `db97f4359cdbabc4…`（19,508 字节）、`dd29b67:tests/test_prob_plan_rows.py` `362eb9f7e48387af…`（32,117 字节）。

自报读数核对：实现说明 §2 的「重取 5 红／251 过」✓（逐行）、「实现版 759 过 3 跳」＝组 1 的 366＋组 2 的 313＋守卫 80／3 ✓（366、313 本复审在 `e0e92d2` 副本实测；80／3 在工作树 `a50d5b9` 实测，`e0e92d2` 的守卫读数未直接复测）、「六个全杀」✓（逐项同数）；`a50d5b9` 的「`test_prob_day_cost.py` 183 过」✓、「sa 8 败／175 过」✓；第一次父红 6／249 无载体、只核计数自洽。文档措辞的两处不精确见 §三.2③ 与 §五 N6。

### 2.6 入库卫生

`a50d5b9` 的六个文件（原始 blob）里无本机绝对路径、盘符路径、账号、服务器名、主机名、IP（逐文件扫描，零命中）；证据档与 Flash 记录的路径写作 `<工作树>`、`<venv>`、`%TEMP%` 占位符。

## 三、对 Flash 评审记录（`e0e92d2`）的逐条裁定

本复审不预设该记录正确；按原任务书完整重做后逐条对照。按 codex Q3，该记录保留为 Flash 评审记录、不作合入依据；本节给出它的结论里哪些经独立复核成立。

### 3.1 Spec／Quality 结论

**同意，全部可复现**：F1 四入口溢出收口、`1e308` 照常接受、异常类型无外泄（就其所探的触发位而言）；F2 3×3×3 矩阵逐格相同；F3 两例判别格与 `sum()` 补偿求和属实；F4 两例分别单钉半径门与 down64 方向、与既有用例互补；父红 5／251 逐行相同；实现版组 1 366 过、组 2 313 过；官方六变异读数逐项相同；自加 sa–se 五条全部复现（sa 存活，其余杀）；哈希七项逐项相符。不能复现或未复测的只有等锁与用时（无载体）和 `e0e92d2` 的工作树守卫读数（工作树已移到 `a50d5b9`；在 `a50d5b9` 复测为 80 过 3 跳）。一处措辞不准：它把 m2 的四红写成「两条新用例＋既有手例位等两条」，实测另两条是溢出用例 `test_day_equal_cost_rejects_overflowing_sum` 与均值用例 `test_day_equal_cost_adding_a_signal_changes_only_that_days_mean`。它没有覆盖到的两处：R1（`denominator` 位的溢出外泄）与 sn（见 §五 N1、N2）。

### 3.2 非阻断四条

| # | Flash 的记录 | 本复审裁定 |
| --- | --- | --- |
| ① | F1 错误消息内容无用例钉住（sa 存活）；建议加轻量断言，不构成合入条件 | **事实成立**（`e0e92d2` 上 sa 存活，256 全过）。codex Q5 已裁定补断言，`a50d5b9` 已落实：新增 8 例，sa 在其上 8 红。**已闭合**，不再是合入条件 |
| ② | `_require_finite` 接受 `2**53+1`（转最近 float），`_require_binary64` 须无损；两类口径合理，要统一另送裁决 | **结论同意（非阻断），理由有订正。** 两种口径确能区分：`2**53+1` 前者接受、后者拒；溢出整数两者都拒且都是 `ModelSchemaError`。字段分工本身自洽，codex Q5 已裁定保留（R 数字段沿用普通数值转换，冻结四键等走 `_require_binary64`、要求无损，因为它们进精确有理数复算）——**不构成缺陷**。但「有损大整数被静默接受」对日权成本的 `c`／`numerator`／`denominator` 语义并非全无影响：`numerator` 为 `2**53+1`、`denominator` 为 3 时，校验器比较的是「先转 float 再除」的 `3002399751580330.5`，而所存分子除以分母的正确舍入商是 `3002399751580331.0`——前者被接受（与所存值正确舍入的商差 1 ulp），后者反被拒，与 docstring「`c` 须等于所存分子除以分母的 binary64 商」的字面不符；抽样扫描 `n∈[2**53+1, 2**53+2**12)` 的奇数 × `d∈[1,256]`，349954／524288 格如此，而 `|n|≤2**53` 全部位等。量级荒谬（分子 ≥ 9×10¹⁵ R）、构造层不可达（`day_equal_weight_cost` 产出 float），**非阻断**，记 §五 N3 供台账取舍；不要求本批处理 |
| ③ | 实现说明 §6 两处措辞不精确 | **属实，确切位置**（`cfabf9a` 版 §6）：(a)「`_validate_day_cost_entry`（只在 `model_v2.py`）」——`56846ff` 起 `tests/test_prob_day_cost.py` 已直调它；(b)「`scripts/h_assemble_n1_precheck.py`、`scripts/h_readonly_precheck.py`、`src/mt5quant/h_readonly_precheck.py` 里的同名函数」——实名为 `_validate_cost_model`（`git grep -n "def _validate_cost"`：前者 `:792`、后者 `:215`；`-w` 形式的 `git grep -l -w -F -- '_validate_cost'` 只命中 `model_v2.py` 与 `tests/test_prob_day_cost.py`）。`a50d5b9` 已按 codex Q5 改正，经 `git grep` 复核属实。Flash 顺带的一句解释（`_require_finite`「全仓引用只在 `model_v2.py` 内部」应理解为 model_v2 这一份的调用方）也成立，但该句字面仍不准（见 §五 N6） |
| ④ | 三守卫在无 `.git` 的副本必然红，属环境性 | **属实，属环境性。** 本复审在无 `.git` 的 `e0e92d2` 副本实跑守卫三件：7 failed / 73 passed / 3 skipped，七例全是 `subprocess.CalledProcessError`（`git ls-files`、`git show <钉死提交>:<路径>` 返回 128），与被审代码无关；同一组在工作树 `a50d5b9` 上是 80 过 3 跳。改进建议：codex Q5 已裁定「在有 Git 历史的受控检出上跑、记录环境原因」，`a50d5b9` 的 §6 已照记，不必改代码；可选做法是这三件在检出缺 `.git` 时改成带原因的 `pytest.skip`，免得副本里的环境红与真红混在一起（不要求） |

### 3.3 对四条自报争议的裁定（Flash 的裁定 → 本复审）

| # | 争议 | Flash | 本复审 | 理由 |
| --- | --- | --- | --- | --- |
| 1 | 行权口径的 `c` 一并拒 `-0.0` | 非阻断，同意延伸 | **同意** | 父版行权 `c=-0.0` 确能过全量校验（探针 P2 模型级：父版接受）；同一类值、同一条规则；构造层不可达，唯一的生产写者 `level_decision_v2.py` 写的是 `sum(v)/len(v)`，不可能产出 `-0.0`（P3）；codex Q5 已采纳该取舍 |
| 2 | F3、F4 以变异证据代替直接父版红 | 非阻断，同意 | **同意** | 两项出处都是「实现行为正确、仅测试强度」，父版本就绿；变异红是唯一有意义的红，本复审复现 m2 4 红、m5 2 红、m6 1 红，并以 P4 直接探针证实行为差（施加 m5 后模型被接受；施加 m6 后接受与拒绝对调） |
| 3 | 「`sum/len`」描述的订正 | 非阻断，订正属实 | **同意** | 3.12.10 实测两例 `sum()` 与 `math.fsum` 8 字节位等（P0） |
| 4 | S1 暂缓 | 非阻断，同意 | **同意** | S1 动的是 `opportunity_id.py`（钉死文件）并与研究侧 `sparse.py` 成对；codex Q5 第 1 项已裁定两端同步收紧、单列小提交、另立不在本批 |

### 3.4 机械读数

父红 5 失败／251 过 ✓；实现版 366＋313＋（守卫 80／3）＝759 过 3 跳 ✓；官方六个 m2／m5／m6／f1／f2num／f2c 全部复现且同数 ✓；自加 sa–se 五条全部复现 ✓；哈希七项独立复算逐项相符 ✓（§二.5）。

## 四、前向兼容实验

在 `git archive e0e92d2` 副本里放入 `git show dd29b67:src/mt5quant/prob/plan_rows.py` 与 `git show dd29b67:tests/test_prob_plan_rows.py`（保持相对路径，逐文件核 SHA-256），跑 `tests/test_prob_plan_rows.py`：**157 passed（1.30s，等锁 0s，04:10:35–04:10:38Z），无红**。对照：`dd29b67` 自身树（其 `model_v2.py` 仍是起点版 blob `deb02e0…`，即 F1 未落地）上同一份测试 **157 passed（1.31s，等锁约 17–18 分钟）**；`a50d5b9` 副本加同样两文件 **157 passed（1.29s，等锁约 2.5 分钟）**。三者读数相同。

说明：`plan_rows._finite` 包装捕获 `_require_finite` 的 `OverflowError` 并转成 `ModelSchemaError`，消息格式 `f"{name} 的整数超出 binary64 范围（溢出），收到 {value!r}"` 与 F1 落地后 `_require_finite` 自己抛的消息逐字相同。探针 P6 在 `dd29b67` 自身树与「`e0e92d2`＋两份文件」上对 `_finite(10**400)`、`gross_r_exact(10**400, 100.0)`、`gross_r_exact(1.0, 10**400)`、`check_support('win', 10**400, …)` 四个调用对外给出的异常类型与消息逐字相同。F1 落地后 `_finite` 的 `except OverflowError` 成为不可达的冗余分支，无害；两支都不需要为对方改动。合入次序按 codex Q3（第四批在前、跟进批在后或反之）均无行为差。

## 五、阻断／非阻断清单

**阻断：无。**

非阻断（本记录对 `a50d5b9` 新记；不阻合入，供跟进台账取舍。**处置更新：N1、N2 已在 `a0d248d` 闭合，N6 的 §6 两处已更正，见 §十.5**）：

- **N1（实现：F1 的同类残留，既有）**——超范围整数放在日权条目的 `denominator` 时，`_validate_day_cost_entry` 的 `numerator / denominator` 一行外泄 `OverflowError`（`int too large to convert to float`），覆盖 `_validate_day_cost_entry` 直调、`cost_pair`、`_validate_cost`、`validate_model_v2`、`reconcile_day_pricing(model=…)` 五条路径；父版 `9755d38`、`e0e92d2`、`a50d5b9` 相同。最小复现：`mv._validate_day_cost_entry({"c": 0.0, "numerator": 0.0, "denominator": 10**400}, "e")`。定性：仍拒绝、无放水；输入荒谬（日数 ≥ 1.8×10³⁰⁸）；F1 的出处（第三批 N1）只描述了 `_require_finite` 这一条路径，F1 按出处闭合；与第三批评审对同类问题的处置（非阻断 N1 → 跟进项）一致，故记**非阻断**。但第三批 N1 的验收句「三路对 `10**400` 一律 `ModelSchemaError`」在这一位并未达成，codex Q5 又写「若新独审发现契约失守，应登记为该固定顶的阻断」——是否改按阻断处理属主会话／codex 的取舍，本复审列为自报争议。最小修法（约 4 行）：在 `_validate_day_cost_entry` 里把商的计算包起来，`try: quotient = numerator / denominator`，`except OverflowError as e: raise _err(f"{where}.denominator 的整数超出 binary64 范围（溢出），收到 {denominator!r}") from e`，后面的位等比较与错误消息改用 `quotient`。直接父红测法（已写成临时测试在两份副本实跑后删除）：参数化五个入口，各 `with pytest.raises(ModelSchemaError)` 并断言 `type(info.value) is ModelSchemaError`、消息含 `denominator` 与原值 repr——在父版副本 **5 失败**（`OverflowError` @ `model_v2.py:707`），在 `a50d5b9` 副本 **5 失败**（@ `:711`），即它在待合入的固定顶上是一份真红；修复后应 5 过。
- **N2（测试强度）**——变异 sn（去掉 `numerator < 0.0`，只留 −0.0 位等门）在两份测试与 11 文件回归集上都存活（256／679 全过）：`cost_pair(c=-0.12, n=1, source=…, numerator=-0.12, denominator=1)` 与 `_validate_day_cost_entry({"c": -0.12, "numerator": -0.12, "denominator": 1}, "e`) 在变异体上被接受（模型级仍被 `c` 门拦下）。本批改写了这一行，建议在既有拒绝用例里补一条上述形态的断言。同类的 sf（去掉 `c < 0.0`）在两份测试内存活、被 `tests/test_prob_model_v2.py::test_cost_unit_and_pair_validation` 抓到。
- **N3（口径的边角后果，既有）**——见 §三.2②：有损整数分子下商的核对是双重舍入；另 `b_max` 经 `_require_finite` 可向上舍入（`2**53+3 → 2**53+4`），直存路径的范围比较随之放宽一个单位（探针 P5：上界 `2**53+3`、`lower_gross=2**53+4` 被接受；第二批评审对 `b_max` 的理由「只会更紧」在向上舍入时不成立）。量级荒谬，不要求本批处理；若要收紧，把 `numerator`、`c`、`b_max` 三处改走 `_require_binary64`（对浮点与 `|v|≤2**53` 的整数行为不变）。
- **N4（环境依赖）**——F3 新用例把 `sum(costs)` 与 `math.fsum(costs)` 位等写成断言，这在 Python ≥ 3.12 成立；CI 只在 3.12 上测，本地 `<venv>` 为 3.12.10，无影响，换个旧解释器会红。
- **N5（一致性观察）**——记录层的 `LabelRecord.cost_r` 与 `PricingRecord.c_opportunity` 仍只核 `< 0.0`，`-0.0` 被接受（父版与实现版相同）；不在 N2 与 codex Q5 采纳的「成本字段」范围内，对账时由商的位等拦下。
- **N6（文档）**——`a50d5b9` 的 §6 仍写「经 `cost_pair`、`validate_model_v2`、`reconcile_day_pricing`、`day_equal_weight_cost` 间接引用的测试文件都在上面的回归集里逐文件跑过」：`tests/test_t78_model_loading.py` 经 `cost_pair`、`build_model_v2` 间接引用被改的函数，却不在回归集清单里（本复审在 `a50d5b9` 副本补跑：181 过、10 xfailed，141.59s）。同段「`_require_finite`（全仓引用只在 `model_v2.py` 内部）」字面不准：`decision_v2.py`、`level_decision_v2.py`、`scripts/research/t236/sparse.py` 各有自己的同名定义（`git grep -l -F` 命中四个文件，无测试文件按名引用）。
- **D125 引用面核对结果（无问题，附此备查）**——五个名称的 `git grep -l -F -- '<名称>' -- tests src scripts`：`_require_finite` 无测试文件按名引用；`_validate_cost` 的测试引用只有 `tests/test_prob_day_cost.py`（`-w` 形式亦然；H 线三个文件是 `_validate_cost_model` 的子串命中）；`_validate_day_cost_entry`：`model_v2.py` 与 `tests/test_prob_day_cost.py`；`_fsum_exact`：只在 `model_v2.py`；`_down64`：`model_v2.py` 与 `tests/test_prob_d61_whitelist.py`（该文件自写的同名实现）。引用的测试文件都在 D 组 1 里。

## 六、测试读数与用时（全部经互斥包装、前台串行、一次一份；不跑全量套件）

| 运行 | 位置 | 读数 | 用时 | 等锁 | UTC |
| --- | --- | --- | --- | --- | --- |
| 父红复核（两份测试） | `parent` 副本 | 5 failed / 251 passed | 6.02s | 0s | 02:23:55–02:24:03 |
| D 组 1（3 文件） | **工作树 `a50d5b9`** | 374 passed | 6.39s | <5s | 02:24:13–02:24:27 |
| D 组 2（8 文件） | 工作树 `a50d5b9` | 313 passed | 22.77s | 0s | 结束 02:31:10 |
| D 组 3（守卫三件） | 工作树 `a50d5b9` | 80 passed / 3 skipped | 37.01s | 0s | 02:31:44–02:32:22 |
| 组 1（`e0e92d2` 对照） | `impl` 副本 | 366 passed | 6.70s | <5s | 结束 02:32:49 |
| 组 2（`e0e92d2` 对照） | `impl` 副本 | 313 passed | 22.18s | 0s | 结束 02:33:13 |
| `test_prob_day_cost.py` 单跑 | `a50` 副本 | 183 passed | 1.55s | 0s | 结束 02:33:46 |
| 同文件单跑 | `impl` 副本 | 175 passed | 1.38s | 0s | 结束 02:33:49 |
| 变异 15 次（两份测试，`e0e92d2`） | `mut` 副本 | 见 §二.2 | 每次 5.0–5.9s | 多数 0s，个别 <10s | 02:37:06–02:43:10 |
| sf、sn 对回归集 11 文件 | `mut` 副本 | 1 failed / 678 passed；679 passed | 25.24s；31.00s | 约 20s；0s | 结束 02:44:48；02:45:22 |
| 变异 11 次（两份测试，`a50d5b9`） | `a50` 副本 | 见 §二.2 | 每次 5.2–5.9s | 多数 0s，f1 约 10s | 04:06:49–04:09:42 |
| sa 单跑 `test_prob_day_cost.py` | `a50` 副本 | 8 failed / 175 passed | 1.35s | <30s | 结束 04:08:46 |
| 前向兼容 `test_prob_plan_rows.py` | `fwd` 副本（`e0e92d2`＋两文件） | 157 passed | 1.30s | 0s | 04:10:35–04:10:38 |
| 同文件（对照） | `b4` 副本（`dd29b67` 自身树） | 157 passed | 1.31s | 约 17–18 分钟（打印至 1035s 后获锁） | 结束 04:29:13 |
| 同文件（绑定用） | `a50` 副本（`a50d5b9`＋两文件） | 157 passed | 1.29s | 约 2.5 分钟（打印至 135s 后获锁） | 结束 04:33:12 |
| `test_t78_model_loading.py`（D125 补跑） | `a50` 副本 | 181 passed / 10 xfailed | 141.59s | 0s | 结束 04:35:36 |
| 建议的 `denominator` 直接父红测法（临时测试） | `parent` 副本；`a50` 副本 | 5 failed；5 failed | 0.93s；0.87s | 0s | 结束 04:37:50；04:37:52 |
| 守卫三件（无 `.git` 副本，环境观察） | `impl` 副本 | 7 failed / 73 passed / 3 skipped | 8.98s | 约 17 分钟（打印至 990s 后获锁） | 结束 04:56:46 |

合计：`a50d5b9` 工作树三组 374＋313＋80＝**767 passed / 3 skipped**（＝`e0e92d2` 自报的 759＋新增 8 例）；`e0e92d2` 本复审实测 366＋313＝679（守卫在 `a50d5b9` 实测 80／3）。3 跳均为 `tests/test_t217_static_gate.py:97`（本机未装 ruff 的既有跳过）。两次前台调用超过 10 分钟上限被工具自动转后台（`b4` 对照与无 `.git` 守卫），均因等锁，按任务书未干预。中断：02:45:22Z 之后至 04:06Z（§九）。

## 七、执行过的命令与越界声明

命令类（全部只读或作用于自建临时目录）：`git rev-parse`／`status --porcelain`（含 `--ignored`，前后比对）／`branch --show-current`／`log`／`show`／`diff`（`--name-only`、`--numstat`、逐文件）／`cat-file -s|-t`／`merge-base --is-ancestor`／`grep -l -F`、`grep -l -w -F`、`grep -n`；`git archive <提交> | tar -x -C`（六次，目标均在 `%TEMP%` 自建目录）；互斥包装 pytest（清单见 §六，共 44 次）；`python -I -B -X utf8` 探针（P0 标准库事实、P1／P1b 溢出表与残留、P2／P2b 负零矩阵与记录层、P3 构造层、P4 白名单事实（含施加 m5／m6 后的对照）、P5 回归面、P6 前向兼容等价、存活变异体放行面）与变异施加器（18 个模式逐一预检后才用于变异跑）；`sha256sum`、`date -u`、`ls`、`cp`、`mv`、`rm`（限自建目录）。

过程披露：(1) 一份临时测试（建议的 `denominator` 直接父红测法）我误写进了主会话放任务书的共享目录，不到一分钟即移入自建目录并从那里删除，只动了这一个刚建的文件；(2) 三支探针脚本各有一次我自己的笔误（接受分支对返回值切片、变量名、确认未成交例误带 `fill_time_utc`），都在当轮修正重跑，与被审代码无关；P2 里「规范字节含 `-0.0`」一列是夹具串 `flat-0.05R` 的误命中，作废不报；(3) 变异施加器首版 `sa4` 的匹配串出现 9 次被拒绝施加，改为完整消息串后恰好一次；(4) 一条管道里的 `sed` 表达式写坏导致两份日志的终端输出被吞，读数取自落盘日志；(5) `a50d5b9` 上的 sb、sc、sd、se、sf、sg、sn 七条未另跑，只在 `e0e92d2` 上跑过。

越界声明：**无。** 工作树只读（唯一写入：本文件；`git add` 仅此文件，`git commit --only`）；未改实现、测试或任何配置；未推送、未合并、未改 git 配置、未建 worktree；未结束任何进程（无 taskkill／Stop-Process／kill；两条被工具转后台的调用由其自然结束）；未读真实 tick、行情、锁箱、留出段、生产台账；未访问生产根目录；未连终端；未 `import MetaTrader5`；未联网；未 `pip install`；未操作计划任务；本记录不含本机绝对路径、账号、服务器名、主机名与生产根目录名（路径写占位符）。自建临时目录在结束后整体删除，只删自建的。

## 八、`a50d5b9` 增量独签

`a50d5b9`（父 `e0e92d2`）只改两个文件：`tests/test_prob_day_cost.py` +29（新增参数化用例 `test_out_of_range_rejection_names_location_and_original_value`）与实现说明 +19／−1；`model_v2.py`、`test_prob_d61_whitelist.py` 的 blob 不变，故 §二.3 的探针在 `a50d5b9` 副本上的输出与 `e0e92d2` 逐字相同，§一的 F1–F4 结论原样成立。

**(a) 新用例的判别性**：四个入口 × 正负两个超范围整数共 8 例，三条断言各自承重——`:533` `assert type(info.value) is ModelSchemaError`（sh 12 红、f1 12 红）；`:534` `assert message.startswith(location)`（sa3「去掉指位前缀」8 红）；`:535` `assert "溢出" in message and repr(huge) in message`（sa「去掉原值」8 红、sa2「去掉溢出」8 红、sa4「取绝对值」`sign=-1` 四例红）。在 pristine 的 `git archive a50d5b9` 副本里复现 sa 被杀：单跑 `test_prob_day_cost.py` **8 失败／175 过**（与自报逐字相同），两份合跑 8 失败／256 过，八例全部停在 `:535`。局限如实记：`construct` 的前缀只钉到 `cost[`、`reconcile` 只钉到 `cost_of(`（轻量断言，与 codex Q5 的要求相符）。

**(b) §7 勘误与 §6 更正的转述**：对照 codex Q5 核销表原文逐行核对——「跟进批 §六第 1、2 项」行：补断言 ✓、保留字段分工与「独审以 `2**53+1` 与溢出整数区分」✓；「第 3、4 项」行：§6 列入测试对 `_validate_day_cost_entry` 的直调 ✓（`git grep` 复核）、H 线函数实名 `_validate_cost_model` ✓、三守卫依赖 Git 历史的环境原因 ✓、「行权与日权成本字段拒 `-0.0`、接受 `+0.0` 与整数零」✓；S1「两端同步收紧、单列小提交、共用同一预期表、另立不在本批」✓（Q5 第 1 项）；头部模型留痕引用 Q7 ✓。自报读数（183 过；sa 8 败／175 过）✓。两处仍不准的字面见 §五 N6（间接引用面漏 `tests/test_t78_model_loading.py`；`_require_finite`「全仓引用只在 `model_v2.py` 内部」）；另「冻结四键走 `_require_binary64`」不完整——`lower_gross` 与全局下端 `a` 也走它（codex 原文同样只写四键，不算转述错）。头部对实现者与 Flash 评审的模型归属是主会话与 codex 裁决的陈述，本复审无凭据核验，记「未核」。

**(c) 两种口径的独立判断**：见 §三.2② 与 §五 N3——分工自洽、codex 已裁定保留，**不构成缺陷**；有损整数在日权分子与 `b_max` 两处的边角后果如实记档，不要求本批处理。

## 九、中断说明

本复审在 02:45:22Z（`sn` 对回归集 11 文件的实跑结束）之后因编码套餐 5 小时用量上限（主会话告知的错误 1308，约 02:45Z 触发；03:07:07Z 重置）中断，04:05Z 前后主会话通知续做，04:06:18Z 核对现场后续做。中断发生在：官方六变异、Flash 自加五条与本复审自加 sf／sg／sh／sn 在 `e0e92d2` 上跑完、sf 与 sn 对回归集 11 文件的两次实跑刚返回结果之后；`a50d5b9` 增量独签的变异复验、探针 P2–P6、前向兼容实验与 D125 补跑之前。中断期间没有 pytest 在跑（最后一次运行已正常结束并释放锁），自建临时目录、副本、探针与日志全部完好，`mut` 副本已还原为 pristine（SHA-256 核对），无需重建任何部分。续做后的工作树仍为 `a50d5b9`、干净、无部分提交。中断前后两段的所有读数都取自落盘日志与本记录 §六，没有重做已完成的部分。

## 十、增量独签（`a0d248d`）

**留痕**：评审人 D62，同上（GLM-5.4／max，运行环境自报；会话标识同上）；**未参与 `d9c83aa`／`b6988bd`／`a0d248d` 的实现**。时段 2026-12-03T05:26:47Z–06:41Z；无用量中断。约 06:08–06:18Z 之间上下文压缩一次：压缩发生在 §十 写入之前（§十 是压缩后写的），压缩前的全部读数都有落盘日志；压缩后把 §十 里凭记忆写下的读数逐项回日志与 git 复核（提交时间戳、累计行数、blob 与 SHA-256、两版 P10 的 14 行差异、P11 位型、各次运行的用时与等锁），并补跑 P12、P13 两枚只读取完整拒因的探针。复核没有推翻任何读数，订正的只是措辞与章节引用（变异用时区间改为实测 4.72–5.61s）。依据：主会话 05:26Z 的通知（增量独签请求）、codex 裁决 Q3「核并入最新基线引起的差异（行为变化才补增量独审）」、本记录 §五 N1／N2／N6。方式同前：工作树只读；在 `%TEMP%` 下自建目录 `%TEMP%\zc-d127-rr2-glm54-20261203` 的两个副本里做（`p31`＝`git archive 31f2ec3`＋`git show d9c83aa:tests/test_prob_day_cost.py`；`fix`＝`git archive a0d248d`，兼作变异靶；放入的文件均以 blob 原始字节覆盖并核 SHA-256）；pytest 只经互斥包装、前台串行、一次一份；探针以 `python -I -B -X utf8` 运行、副本根作参数。

**结论：签出，最终结论绑定 `a0d248d`；阻断无。**

### 10.1 基线核对

- `git rev-parse --short HEAD` = `a0d248d`，`git status --porcelain` 开始时为空、提交前只有本记录一行修改；提交链 `31f2ec3` → `d9c83aa`（05:08:31Z）→ `b6988bd`（05:08:51Z）→ `a0d248d`（05:22:43Z）。
- `git diff --name-only 31f2ec3 a0d248d` 恰四个文件：实现说明（+10）、新父红档 `docs/reviews/probes/2026-12-03-d127-followups-denominator-parent-red.txt`（+7）、`src/mt5quant/prob/model_v2.py`（+13／−5）、`tests/test_prob_day_cost.py`（+36）。逐提交：`d9c83aa` 只动测试与父红档（代码零改动）；`b6988bd` 只动 `model_v2.py`；`a0d248d` 只动实现说明——与通知一致。
- `git diff --name-only 9755d38 a0d248d`＝原六个文件＋本记录＋新父红档，共八个；核与钉死文件（`d61_v2a.py`、`decision_v2.py`、`opportunity_id.py`、T217 五文件、`level_decision_v2.py`、`config/gates.toml`）的 blob 在 `9755d38` 与 `a0d248d` 逐一相同；`tests/test_prob_d61_whitelist.py` 仍是 `56846ff` 的 blob `a1c3ddd5`。
- 增量文件的哈希（评审实算，`git show <提交>:<路径>` 原始字节）：`model_v2.py` @ `a0d248d` blob `d396b46d`、107,833 字节、SHA-256 `6473df1328d132a4bd3d4c7d591e0e5434c95952ca29e74427cd29fe2b8d32e7`；`tests/test_prob_day_cost.py` @ `a0d248d`＝`d9c83aa` blob `358114b7`、29,467 字节、`9f7157ed6750594f153025d562463a0bc44dd639793a1deca585a0f9b2add7bd`；实现说明 @ `a0d248d` blob `6827555b`、14,950 字节、`aca50c8dddebdcbf50ece9ef5fcc641c1fd553f952297faaf3320d33b80e2130`；新父红档 blob `b51fbaa6`、1,691 字节、`9c85f9ab6dd061eb235cef7b32bbab56f8f001e587ed91a7911b1f8c0b42acb7`。相对起点，`model_v2.py` 累计 +21／−9、测试文件 +127。

### 10.2 第（1）项：修复与 N1 的最小修法一致、无夹带；行为变化只在「超范围正分母」一格

- **diff 逐行对应**：`b6988bd` 只改 `_validate_day_cost_entry`——`numerator / denominator` 先算入 `quotient`；`except OverflowError as e: raise _err(f"{where}.denominator 的整数超出 binary64 范围（溢出），收到 {denominator!r}") from e`；位等比较与原错误消息改用 `quotient`；docstring 补一句。与 §五 N1 所写最小修法逐行一致，无其它改动。校验顺序未变（分子门 → `_require_int(denominator, minimum=1)` → `c` → 商）：分母超范围且 `c` 也超范围时仍先报 `c`（探针 P11，两版相同）。
- **五条路径现在都是受控拒**（探针 P10：`31f2ec3` 与 `a0d248d` 两版输出逐行 diff）：

| `denominator`（`numerator = c = 0.0`） | 父版 `31f2ec3` | `a0d248d` |
| --- | --- | --- |
| `2**1024−2**970`、`2**1024`、`10**400`（超范围正整数） | 五条路径全部外泄 `OverflowError` | 五条路径全部 `ModelSchemaError`：「`e.denominator`／`cost_pair.denominator`／`cost.per_pair['S1|A3'].denominator` 的整数超出 binary64 范围（溢出），收到 <原值 repr>」 |
| `-(10**400)`、`-1`、`0` | `ModelSchemaError`「须 ≥ 1」 | 逐字相同 |
| `True`、`2.0`、`None`、`'2'` | `ModelSchemaError`「须为整数」（`cost_pair` 的 `None` 是「须成对出现」） | 逐字相同 |
| `1`、`2`、`5`、`2**53+1`、`10**300`、`7**100`、`2**1024−2**971`（最大有限整数） | 接受；对账路径在 `denominator ≠ 1` 时另拒：「模型 cost.per_pair 的 … 与这批机会的复算（0.0、1、0.0）不符」——探针给的模型分母与这批单个机会复算出的日数 1 不符，属探针构造所致（P12 取完整消息） | 逐字相同 |

  新分支的消息：类型恰为 `ModelSchemaError`；以 `{where}.denominator 的整数超出 binary64 范围（溢出），收到 ` 开头，含「溢出」与分母的原值 repr；`__cause__` 是 `OverflowError`。溢出分界与 Python 整数转 float 一致：`2**1024−2**971`、再加 1、直到 `2**1024−2**970−1` 都能转（走商的位等规则），`2**1024−2**970` 起转溢出（走新分支）。
- **合法输入行为逐位不变**（同一探针，两版摘要逐字相同）：`numerator` 为 float 的 600 例（量级 10⁻³²⁰–10³⁰⁰，含 0；分母 13 种，含 `2**53+1`、`10**300`、最大有限整数）＋每例把 `c` 上下各扰 1 ulp，判定与消息文本的摘要 `4750794d…` 两版相同；`numerator` 为 int 的 91 例（含 `2**53+1` 这类有损整数、`2**60+1`、`10**100`、`10**300`、最大有限整数 × 7 种分母）摘要 `43ee0765…` 相同；构造层 `day_cost_pair` 五种映射的分子／商位型与模型级判定摘要 `e5f4b58d…` 相同，合法模型对账两版都接受。`denominator = 2**53+1`、大整数分子配正常分母：两版判定相同（含 §五 N3／§三.2② 记的有损整数分子双重舍入格，仍如旧，不属本次改动）。两版输出各 56 行，只有 14 行不同：标签行 1 行，其余 13 行全是超范围正分母的格（P10 第 1 节三行、第 3 节七行、第 6 节三行；分母 `2**1024−2**970`、`2**1024`、`10**400`、`10**403`）。
- **补证（P12、P13；两版输出除标签行外逐字相同）**：P12 取对账路径的完整拒因（上表末行）；P13 取 P10 第 7 节「装进模型」一格的完整拒因——五个映射在两版都因 `estimator.per_cell[0].d40.cost_source` 与 `cost.per_pair['S1|A3'].source` 不一致被拒（探针构造所致），把来源串换成模型来源后五个映射两版都接受。

### 10.3 第（2）项：两条新测试的判别力

- **直接父红复现**：`31f2ec3` 代码＋`d9c83aa` 测试文件，`-k "huge_denominator or negative_numerator"` → **10 failed / 1 passed / 183 deselected（1.02s）**；十个失败都是 `test_huge_denominator_is_a_controlled_rejection[…]` 的 `OverflowError: int too large to convert to float`（`model_v2.py:711`），与父红档所记一致；`test_negative_numerator_with_matching_quotient_is_rejected` 在父版即绿（钉住用例）。
- **变异**（靶：`a0d248d` 副本内 `model_v2.py`；两份测试；每次跑完还原并核 SHA-256）：

| 变异 | 内容 | 结果 | 停在哪条断言 |
| --- | --- | --- | --- |
| x_try（通知点名） | 去掉 `try/except`（即回到父版行为） | 杀：10 失败／265 过 | 十例全是 `OverflowError`（变异体 `:712`） |
| sn（通知点名） | 去掉 `numerator < 0.0` | **杀**：1 失败／274 过 | `test_prob_day_cost.py:566` `DID NOT RAISE`；在 11 文件回归集上同样杀（1 失败／697 过；此前在 `e0e92d2` 上是 679 全过） |
| x_norepr（通知点名） | 新分支消息去掉原值 repr | 杀：10 失败／265 过 | `:559`（`"溢出" in message and repr(huge) in message` 的 repr 半边） |
| x_except_key（本复审） | `except OverflowError` → `except KeyError` | 杀：10 失败／265 过 | `OverflowError` 重现 |
| x_noword（本复审） | 新分支消息去掉「溢出」 | 杀：10 失败／265 过 | `:559`（「溢出」半边） |
| x_noloc（本复审） | 新分支消息去掉指位前缀 | 杀：10 失败／265 过 | `:558`（`"denominator" in message`） |
| x_valueerror（本复审） | 新分支改抛普通 `ValueError` | 杀：10 失败／265 过 | `pytest.raises(ModelSchemaError)` 接不住 |

  新用例的三条断言各自承重：`:557` 类型恰为 `ModelSchemaError`、`:558` 含 `denominator`、`:559` 含「溢出」与原值 repr。负分子用例的两格（`(-0.12, -0.12, 1)`、`(-0.04, -0.12, 3)`）商都与 `c` 位等（P11：`bfbeb851eb851eb8`、`bfa47ae147ae147b`），即只靠 `numerator < 0.0` 的门拒，用它钉这道门是干净的。局限如实记：`:558` 只断言子串 `denominator`、没钉到完整指位，轻量断言，与 F1 消息用例同一尺度。
- 官方六变异与 §二.2 的其余变异未在 `a0d248d` 上另跑：`b6988bd` 只动商的计算一处，不触及它们的靶行。

### 10.4 第（3）项：文档更正属实

- **父红档**：读数「10 failed / 1 passed / 183 deselected、`model_v2.py:711`、05:05:51–05:07:38 UTC」与本复审复现一致；路径为相对路径，无敏感串。一处转述不准：它写复审人在 `a50d5b9` 副本上的读数是「五入口**各** 5 failed（`:711`）」，§五 N1 的原意是五入口**共** 5 failed（一个五例的参数化测试）；「父版 `9755d38` 副本 5 failed（`:707`）」无误。
- **实现说明**：提交表新增 `d9c83aa`、`b6988bd` 与「第二次勘误提交」三行 ✓；§6 更正段与 N6 相符（`tests/test_t78_model_loading.py` 不在回归集清单、`_require_finite` 在另三个文件各有同名定义、`_validate_day_cost_entry` 引用面不变——`git grep -l -w -F` 在 `a0d248d` 复核仍是 `model_v2.py` 与 `tests/test_prob_day_cost.py`）✓；§7 的 N1、N2、N3–N5、N6 与中断五条处置行对本记录的转述属实 ✓。
- **自报读数**：`tests/test_prob_day_cost.py` 194 过 ✓；「十二个文件 891 过 3 跳 10 xfailed」按它的文件组成（提交说明里列的九个非守卫文件＋守卫三件）复现为 811 过／10 xfailed ＋ 80 过／3 跳 ✓。该组成比原任务书回归集少三个文件（`tests/test_prob_opportunity_report.py`、`tests/test_opp_id_writer_switch.py`、`tests/test_t237_1_p2v2_fixtures.py`），本复审补跑这三个文件 68 过。全集（回归集 11＋`test_t78_model_loading.py`＋守卫三件）在 `a0d248d` 为 **959 passed / 3 skipped / 10 xfailed**。
- **入库卫生**：本记录在提交前经仓库自带的 `tests/test_repo_hygiene.py` 复跑通过（守卫三件 80 过／3 跳，§10.6；复跑之后只再补了终稿时刻、§10.6 末行与本条）；另以固定串扫过本机盘符路径、账号、主机名、工作区标识与 IPv4 形态，零命中。增量四个文件同样零命中。
- **仍存的小处**（非阻断）：实现说明 §5 的哈希表仍只钉在 `7c82bb9`（`model_v2.py` 的 `408f806a…`），没有延伸到修复提交——最终顶的哈希见 §10.1；父红档的「各 5 failed」措辞。

### 10.5 处置与阻断／非阻断

**阻断：无。** 非阻断：§10.4 末尾的两条文档小处。对 §五 的处置更新：N1 闭合（第三批 N1 的验收句「三路对 `10**400` 一律 `ModelSchemaError`」在 `denominator` 位也成立）；N2 闭合；N6 的 §6 两处已更正；N3、N4、N5 按 §7 的处置行记录备查、本批不改（同意）。

### 10.6 测试读数与用时（互斥包装，前台串行，一次一份；本段共 15 次，含 §10.7(2) 的一次误起重复）

| 运行 | 位置 | 读数 | 用时 | 等锁 | UTC |
| --- | --- | --- | --- | --- | --- |
| 直接父红（`31f2ec3`＋`d9c83aa` 测试，`-k "huge_denominator or negative_numerator"`） | `p31` 副本 | 10 failed / 1 passed / 183 deselected | 1.02s | 约 87s | 结束 05:30:48 |
| `tests/test_prob_day_cost.py` | `fix` 副本 | 194 passed | 1.52s | 约 15s | 结束 05:32:09 |
| 主会话自报的九个非守卫文件 | `fix` 副本 | 811 passed / 10 xfailed | 147.73s | 约 5 分钟 | 结束 05:39:59 |
| 其清单外的三个回归集文件 | `fix` 副本 | 68 passed | 8.28s | 约 6 分钟 | 结束 05:46:33 |
| 守卫三件 | **工作树 `a0d248d`** | 80 passed / 3 skipped | 31.65s | 0s | 05:46:34–05:47:07 |
| 变异 7 次（两份测试） | `fix` 副本 | 见 §10.3 | 每次 4.72–5.61s | 即时或仅一次轮询；`x_norepr` 约 40s、`x_except_key` 约 4 分钟 | 05:48:36–05:56:51 |
| sn 对回归集 11 文件 | `fix` 副本 | 1 failed / 697 passed | 25.54s | 约 5s | 结束 05:58:43 |
| 守卫三件（提交前对本记录复跑，含 `tests/test_repo_hygiene.py` 的入库卫生） | **工作树 `a0d248d`**（本记录已改、未提交） | 80 passed / 3 skipped | 32.59s | 一次轮询（<45s） | 06:33:24–06:34:09 |

3 跳仍全是 `tests/test_t217_static_gate.py:97`（ruff 缺失）。合计 `a0d248d`：959 passed / 3 skipped / 10 xfailed（15 个文件）。

### 10.7 执行过的命令与越界声明

命令类同 §七（只读 git 命令、`git archive` 两次、互斥包装 pytest、`python -I -B -X utf8` 探针 P10／P11／P12／P13 与变异施加器的 7 个模式预检、`sha256sum`、`date -u`）。

过程披露：(1) 本段第一条 pytest 命令（直接父红）没有跑起来——我接在管道尾部的 `sed` 表达式写坏，包装脚本在第一行输出时被 SIGPIPE 终止，没有取锁、没有留日志；原样重跑后得到 §10.6 的读数。(2) **一次违背「不后台」的误操作**：跑 `x_norepr` 的那条命令里我误留了一行 `… & break`，在第一轮前台周期已正常结束（10 失败／265 过、已还原）之后，又以**后台**方式重复起了一次同变异的周期（05:49:53Z 起，05:50:50Z 取锁，pytest 5.18s，约 05:51:00Z 结束并还原副本）。它是我刚启动的直接子进程、几秒内自然结束，我没有结束任何进程；期间没有另起任何 pytest，「一次一份」未被破坏；它的读数与前台那次相同，日志覆盖了前台那次的日志。(3) 探针 P10 第 7 节「装进模型」一格我用了不匹配的成本来源串，两版同样因来源不符被拒（P13 取完整消息并换成模型来源后复核，见 §10.2 补证），不影响对照结论。

越界声明：**除上述 (2) 的后台误操作外无。** 工作树只读（唯一写入：本文件；`git commit --only -- <本文件>`）；未改实现、测试或任何配置；未推送、未合并、未改 git 配置、未建 worktree；未结束任何进程；未读真实 tick、行情、锁箱、留出段、生产台账；未访问生产根目录；未连终端；未 `import MetaTrader5`；未联网；未 `pip install`；未操作计划任务；本节不含本机绝对路径、账号、服务器名、主机名与生产根目录名。自建临时目录 `%TEMP%\zc-d127-rr2-glm54-20261203` 在结束后整体删除。
