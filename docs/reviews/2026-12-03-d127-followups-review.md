# 2026-12-03 · D127 生产端跟进批（前三批评审留下的非阻断项 F1–F4）D62 独立评审——**签出**：Spec／Quality 双栏均通过，无阻断；F1–F4 四项逐条核销（四处溢出入口全收口、负零门两口径覆盖 3×3×3 矩阵、F3 两例判别格与「3.12 起 `sum()` 是补偿求和」说法经标准库实测属实、F4 两条新用例分别单钉半径门与 down64 方向且与既有用例互补不重复）；直接父版红 5 红／251 过逐行复现，实现版三组合计 759 过 3 跳与自报一致；官方六个变异全杀且读数逐项相同，自加五条变异 4 杀 1 存活（存活项＝F1 错误消息内容无用例钉住，记非阻断）；七项哈希独立复算逐项相符；四条自报争议均裁非阻断；实现说明 §6 两处措辞不精确（`_validate_day_cost_entry` 的引用面、H 线函数实名 `_validate_cost_model`）记非阻断

- **评审人**：D62（未参与本批实现的独立评审）。
- **时间**：2026-12-03，UTC（`date -u`；终稿 01:27Z）。
- **对象**：分支 `d127-followups`，顶 `cfabf9a`；起点 `9755d38`（第三批③并入 main 后的顶，已在 main）。提交链 `56846ff`（两份测试的追加用例 + 证据档，只加测试与证据档）→ `7c82bb9`（实现，只改 `model_v2.py`）→ `cfabf9a`（实现说明，只加一个文件）。
- **依据**：实现说明 `docs/research/d127-followups-2026-12-03.md`；第三批评审 `docs/reviews/2026-12-02-d127-batch3-review.md` §五 N1–N3；第二批评审 `docs/reviews/2026-12-02-d127-batch2-review.md` §五 N1（变异 m5、m6）；证据档 `docs/reviews/probes/2026-12-03-d127-followups-parent-red.txt`；背景：第三批与第二批实现说明（本批不含其评审）。
- **基线核对**：`git rev-parse --short HEAD` = `cfabf9a`；`git status --porcelain` 为空（评审结束时复核仍为空）；`git diff --name-only 9755d38 cfabf9a` 恰五个文件（`src/mt5quant/prob/model_v2.py`、`tests/test_prob_day_cost.py`、`tests/test_prob_d61_whitelist.py`、证据档、实现说明），numstat：`model_v2.py` +10／−6（三处收紧，恰三个 hunk）、两份测试 +62／+30、证据档 +57，无其它文件；`d61_v2a.py`、`decision_v2.py`、`opportunity_id.py` 与 T217 钉死五文件（`level_decision.py`、`prob/tables.py`、`prob/decision.py`、`research/candidates.py`、`validation/prob_mode.py`）的 blob 与起点逐一相同（diff 清单未含它们，`git rev-parse <提交>:<路径>` 比对前三者证实）；D118 路径、`config/gates.toml`、`tests/fixtures_p2v2/` 零改动（同由 diff 清单覆盖）。
- **方式**：工作树只读；测试、自写探针与变异一律在 `%TEMP%` 下自建目录里的三个 `git archive` 临时副本（`parent`=9755d38、`impl`=cfabf9a、`mut`=cfabf9a 变异副本，另存 pristine 版 `model_v2.py` 供还原）进行；pytest 全部经互斥包装前台串行（`<venv>` python + 互斥包装脚本，`-p no:cacheprovider`，`PYTHONDONTWRITEBYTECODE=1`），一次一份；探针脚本放自建 probes 目录（与副本不同目录）、副本根路径作参数，以 `python -I -B -X utf8` 运行；变异经自建补丁器施加（每个模式恰好替换一处，11 个模式逐一预检后才用于变异跑），每跑完从 pristine 还原，全部结束后 diff 确认副本回原。数值复算用标准库 `fractions`/`math`/`struct`。唯一写入：本文件。结束前自建临时目录已删除。

## 结论

**签出。** 前三批评审的四条非阻断项逐条闭合：F1——`model_v2._require_finite` 对超出 binary64 范围的整数（`10**400`、`-(10**400)`、`2**1024`）一律 `ModelSchemaError`、消息带原值 repr、四处入口（日权条目、`day_equal_weight_cost`、`validate_model_v2`、`reconcile_day_pricing` 的 `cost_of` 返回值）加直调与 `cost_pair` 全收口、`1e308` 这类有限大值照常接受；F2——`c`（`_validate_cost`，两口径共用）与 `numerator`（`_validate_day_cost_entry`，覆盖 `_validate_cost` 与 `cost_pair` 两面）须「非负且 8 字节不是 −0.0」，`c` 与 `numerator` 同为 −0.0 的商位等缝被拒，`+0.0` 与 `int 0` 照旧按正零合法；F3——两条钉住用例的判别格（`[1e16,1.0,1.0]`、`[0.1]*10`）经标准库实测确能区分朴素累加与 `math.fsum`，且「3.12 起 `sum()` 是补偿求和」的说法在 3.12.10 实测属实（两例 `sum()` 与 `fsum` 位等）；F4——m5 用例的 guard 按半径自洽（`down64(max(a, mean_w − ±0.0)) == mean_w` 位等，m5 变异副本上该模型确被接受），单靠显式 `radius > 0` 门拒；m6 用例的判别格 `mean_w=0.1`、`radius=1.2` 经复算「就近舍入比向下定向恰多 1 ulp」（`nearest > exact > down`）。父红、绿测、变异、哈希四类自报读数全部独立复核相符；四条争议均非阻断；无阻断项。

| 栏 | 结论 | 依据 |
| --- | --- | --- |
| Spec | 通过（F1–F4 逐条对出处落实，见 §一） | 代码落点 + 已提交测试 + 评审自写探针 + 变异 |
| Quality | 通过（见 §二–§八） | 父红复核、11 条变异、五组探针、文档一致性与入库卫生、哈希复算 |

**阻断清单：无。**

## 一、F1–F4 逐条对照

| # | 出处的要求 | 落点（`src/mt5quant/prob/model_v2.py`，+10/−6） | 证据 | 结论 |
| --- | --- | --- | --- | --- |
| F1 | 第三批 N1：超范围整数经 `_require_finite` 泄漏 `OverflowError` 而非 `ModelSchemaError` | `_require_finite` 加 `except OverflowError` → `_err(f"{name} 的整数超出 binary64 范围（溢出），收到 {value!r}")`；`_finite_raw`（即 `decision_v2._require_finite`）在 `math.isfinite` 处抛溢出 | 新用例 `test_out_of_range_integers_are_controlled_rejections`（entry/construct/model/reconcile 四参数）父版全红（`OverflowError` @ `decision_v2.py:147`）；变异 f1 杀（4 红）。探针矩阵：`10**400`、`-(10**400)`、`2**1024` 在四入口 + `cost_pair` + 直调一律 `ModelSchemaError`，消息含原值 repr，无其它异常类型外泄；`1e308`（有限）四入口照常接受；`_require_binary64` 直调溢出也收（既有）。有损大整数：`2**53+1` 经 `_require_finite` **接受**为 `9007199254740992.0`（与 `decision_v2` 既有语义一致，本批未改该口径），`_require_binary64` 拒——两类助手口径不同是既有差异，见 §六.2 | 通过 |
| F2 | 第三批 N2：纯 schema 层 `{c:-0.0, numerator:-0.0, denominator:1}` 可过全量校验 | `_validate_cost`：`if c < 0.0 or _same_binary64(c, -0.0)`（两口径共用那一行）；`_validate_day_cost_entry`：`numerator` 同式 | 新用例 `test_signed_zero_cost_pair_is_rejected_even_when_the_quotient_matches`：分母 1/2/5 三格 + `cost_pair` 面 + 行权面，父版 `DID NOT RAISE`；变异 f2num／f2c 各杀 1 红（机制：`cost_pair` 的日权条目只过 `_validate_day_cost_entry`、不经过 `_validate_cost` 的 c 门——f2num 由 `cost_pair` 面抓、f2c 由行权面抓，各钉一面）。探针 3×3×3 矩阵（`c` ∈ {+0.0, −0.0, `int 0`} × `numerator` 同三值 × 分母 1/2/5，日权 `_validate_cost` 与 `cost_pair` 两口径逐一列表）与行权三值全部分按预期；`int 0` 按 `+0.0` 接受。既有 `test_day_entry_zero_must_be_positive_zero` 仍绿（在 366 过内） | 通过 |
| F3 | 第三批 N3：`fsum/len` 对逐项累加的纯舍入轴无用例 | `tests/test_prob_day_cost.py` 追加 `_sequential_sum`（显式循环）+ `test_day_mean_uses_the_exact_sum_not_a_sequential_sum`（两例，实现不动） | 标准库实测（3.12.10）：`[1e16,1.0,1.0]` 朴素累加 `1e16` vs `fsum` `1.0000000000000002e16`、日均值位不同；`[0.1]*10` 朴素 `0.9999999999999999` vs `fsum` `1.0`、均值位不同——两例都真区分。`sum()` 两例均与 `fsum` 8 字节位等（补偿求和属实，测试里也断言了这一事实）。变异 m2（把 `_fsum_exact` 的 `math.fsum(values)` 换成显式朴素循环）杀 4 红（两条新用例 + 既有手例位等两条） | 通过 |
| F4 | 第二批 N1：变异 m5（`radius > 0` 门移除）、m6（`_down64` 退化为就近舍入）不被现有 78 例区分 | `tests/test_prob_d61_whitelist.py` 追加两条 | m5 用例：预置断言 `_bits(res.guard) != _bits(res.mean_w)` 真；探针实算 `down64(max(a, mean_w − ±0.0))` 与 `mean_w` 位等（±0.0 两格）——guard 自洽、位等后备不会拒；原版拒且消息含 `radius`；**m5 变异副本上探针直接 ACCEPTED（±0.0 两格）**，pytest 变异跑 2 红（恰两条新用例，`DID NOT RAISE`）。m6 用例：复算 `exact = Fraction(0.1) − Fraction(1.2) = −1.0999999999999999500…`，`nearest = float(exact)` 比 `down64` 恰高 1 ulp、`Fraction(nearest) > exact > Fraction(down)` 真；原版接受按 down64 写的 guard、拒 nearest；变异跑 1 红（错误消息直接显示 guard `−1.1` vs 复得 `−1.0999999999999999`）。与既有 `test_radius_must_be_strictly_positive`（guard=核导出值，位等后备同时拒）和 `test_one_ulp_differences_are_rejected`（差 1 ulp）**互补不重复**：m5 是新判别格（自洽 guard=mean_w、后备失效），m6 是新舍入面（精确值向上进的格）；自加变异 sd（`_down64` 改向上定向）也只被 m6 用例单独抓到（1 红），互补性经变异证实 | 通过 |
| 不该做的没做 | — | — | 核（`d61_v2a.py`）、T217 钉死五文件、`decision_v2.py`、`opportunity_id.py` 零改动（blob 比对）；S1（`classify_opportunity_id` 变体收紧）未做——分支上无相关代码或测试改动；构造层 `day_equal_weight_cost` 对输入 −0.0 的处理零改动（探针：`{D1:[-0.0]}` 产出的分子与商 8 字节均为 `+0.0`，`{D1:[int 0, -0.0]}` 同） | 通过 |

## 二、父红复核

在 `git archive 9755d38` 副本里放入 `56846ff` 的两份测试文件（`git show` 逐字节复制，diff 核对无误），经互斥包装跑这两份：

- **5 failed / 251 passed（8.89s）**：F1 四例 `test_out_of_range_integers_are_controlled_rejections[entry/construct/model/reconcile]` 红（`OverflowError: int too large to convert to float` @ `decision_v2.py:147`）+ F2 `test_signed_zero_cost_pair_is_rejected_even_when_the_quotient_matches` 红（`DID NOT RAISE ModelSchemaError` @ `test_prob_day_cost.py:513`）。
- 与证据档节 A **逐行一致**（失败名单、异常类型、行号、读数全同）。
- 实现说明自报的第一次取红（6 红／249 过，含 F3 一例测试自身错）未入档、无法复核历史运行，只核计数自洽：6 = 5（入档五红）+ 1（`sum()` 当顺序求和的测试错，修正后即入档版）；其订正内容（3.12 的 `sum()` 补偿求和）已实测证实（§一 F3）。

## 三、变异复验（`mut` 副本；每次改完即跑两份测试、跑完从 pristine 还原）

| 变异 | 内容 | 结果 | 与证据档 |
| --- | --- | --- | --- |
| m2 | `_fsum_exact` 的 `math.fsum(values)` → 显式朴素循环 | **杀**（4 failed / 252 passed） | 一致 |
| m5 | `if not nums["radius"] > 0.0:` → `if False:` | **杀**（2 failed / 254 passed，恰两条新 m5 用例 `DID NOT RAISE`） | 一致 |
| m6 | `_down64` 的 `if Fraction(result) > exact:` → `if False:` | **杀**（1 failed / 255 passed，新 m6 用例，错误消息显示就近舍入复得值） | 一致 |
| f1 | `_require_finite` 的 `except OverflowError` → `except KeyError` | **杀**（4 failed / 252 passed，F1 四例重泄 `OverflowError`） | 一致 |
| f2num | `numerator` 的 `_same_binary64(…, -0.0)` 门移除 | **杀**（1 failed / 255 passed，`cost_pair` 面） | 一致 |
| f2c | `c` 的 `_same_binary64(…, -0.0)` 门移除 | **杀**（1 failed / 255 passed，行权面） | 一致 |
| sa（自加） | F1 分支的错误消息去掉 `{value!r}`（不带原值） | **存活**（256 全过） | — |
| sb（自加） | `numerator` 门 `or` → `and`（保持 −0.0 半边、破坏析取） | **杀**（1 failed / 255 passed，`cost_pair` 面） | — |
| sc（自加） | `_fsum_exact` 的 `except OverflowError` → `except KeyError` | **杀**（1 failed / 255 passed，既有 `test_day_equal_cost_rejects_overflowing_sum`——第三批的溢出面仍被钉住，本批未削弱） | — |
| sd（自加） | `_down64` 改向上定向（`<` + `nextafter(+inf)`） | **杀**（1 failed / 255 passed，仅新 m6 用例） | — |
| se（自加） | `c` 门 `< 0.0` → `<= 0.0`（过严，拒正零） | **杀**（2 failed / 254 passed，既有 `test_day_entry_accepted[entry0]` + 新 F2 用例的正零合法断言） | — |

官方六个全杀且读数与证据档节 B **逐项相同**；自加五条 4 杀 1 存活。sa 存活说明 F1 的**消息内容**（含原值）无用例钉住——探针证实当前消息确实带 `repr(原值)`，指位充分；这是测试强度观察，不是缺陷（§六.1）。

## 四、对抗探针（标准库 + 副本内分支自身代码；`python -I -B -X utf8`；脚本在 probes 目录、副本根作参数）

**4.1 溢出类型表**（入口 × 值；其余组合同为 `ModelSchemaError`）：

| 入口 | `10**400` | `-(10**400)` | `2**1024` | `1e308` |
| --- | --- | --- | --- | --- |
| `_require_finite` 直调 | ModelSchemaError | ModelSchemaError | ModelSchemaError | 接受 |
| `_validate_day_cost_entry` | ModelSchemaError | ModelSchemaError | ModelSchemaError | 接受 |
| `day_equal_weight_cost` | ModelSchemaError | ModelSchemaError | ModelSchemaError | 接受 |
| `cost_pair`（日权） | ModelSchemaError | ModelSchemaError | ModelSchemaError | 拒（商 ≠ `c`：`1e308/2=5e307`——商规则，非溢出） |
| `reconcile_day_pricing` 的 `cost_of` | ModelSchemaError | ModelSchemaError | ModelSchemaError | 拒（四枚 `1e308` 精确和中间溢出 → `_fsum_exact` 既有的 `ModelSchemaError`） |
| `validate_model_v2`（条目分子） | ModelSchemaError | ModelSchemaError | ModelSchemaError | 拒（同上商规则） |
| `_require_binary64` 直调（对照） | ModelSchemaError | ModelSchemaError | ModelSchemaError | 接受 |

消息带原值：`repr(10**400)` 在消息中（实测 True）；异常类型全程只有 `ModelSchemaError`（无 `TypeError`/`KeyError` 泄漏）。有损整数口径对照：`2**53` 两助手都接受且位等；`2**53+1` `_require_finite` 接受（转最近 float，无损=False）、`_require_binary64` 拒；`10**400` 两者都拒。

**4.2 负零矩阵**（日权 `_validate_cost` 与 `cost_pair` 两口径逐一列表；`拒`=ModelSchemaError）：

| c \ numerator | +0.0 | −0.0 | int 0 |
| --- | --- | --- | --- |
| +0.0 | 分母 1/2/5 全接受 | 全拒 | 全接受 |
| −0.0 | 全拒 | 全拒 | 全拒 |
| int 0 | 全接受 | 全拒 | 全接受 |

两口径判定一致（`cost_pair` 面由 `numerator` 门与商位等兜住：`(-0.0, +0.0)` 经商位等拒）；行权三值：`+0.0`/`int 0` 接受、`-0.0` 拒（实现者延伸面）。`int 0` 按 `+0.0` 接受证实。

**4.3 构造层**：`day_equal_weight_cost({D1: [-0.0]})` 的分子与商 8 字节均为 `0000000000000000`（`+0.0`）；`day_cost_pair` 产出的条目过 `_validate_cost`（是）。

**4.4 白名单 m5/m6 前置事实**：原版副本——`_bits(res.guard) != _bits(res.mean_w)` 真；`down64(max(a, mean_w − ±0.0))` 与 `mean_w` 位等（两格）；radius=±0.0 且 guard=mean_w 被拒、消息含 `radius` 且回显 ±0.0；guard=down64 接受、guard=nearest 拒。m5 变异副本——同两格 **ACCEPTED**（该用例单靠显式门）；m6 两格行为不变（两用例互不耦合）。

**4.5 回归面**：改动前后同一最小合法 v2a 模型（核合成 400 计划日 + 直存/仅四键）通过；`c=numerator=1e308, denominator=1`（商精确）的日权条目经 `validate_model_v2` 全量校验通过——`_require_finite` 改动对 `validate_model_v2` 其它字段（支持契约、D40 概率行、d61 四键）无副作用；常规成本块通过。

## 五、争议裁定

| # | 争议 | 裁定 | 理由 |
| --- | --- | --- | --- |
| 1 | 行权口径的 `c` 一并拒 `-0.0`（评审 N2 只点名日权条目） | **非阻断（同意延伸）** | 父版行权 `c=-0.0` 确有同缝（行权条目无分子分母可依，`c < 0.0` 对 −0.0 为 False——探针证实父版语义下可过）；同一类值、同一条规则，构造层不可达（`fsum` 给 `+0.0`）、真实模型不写 −0.0 成本，收紧只窄不宽；新用例已钉行权面（变异 f2c 由行权面抓）。若上游裁定不要延伸，删一行门 + 一条断言即可闭合，成本极小 |
| 2 | F3、F4 是钉住用例、没有直接父版红，以变异证据代替 | **非阻断（同意）** | N3（第三批）与 N1（第二批）原文都是「实现行为正确、仅测试强度」——父版本来就绿，直接父版红对这类项不存在；变异红是唯一有意义的红。节 B 六变异全杀已独立复验（读数逐项相同），m5 副本的直接接受探针补了「行为差真实存在」的直接证据 |
| 3 | 对「`sum/len`」变异描述的订正（3.12 起 `sum()` 是补偿求和） | **非阻断（订正属实）** | 在本机 3.12.10 实测：`sum([1e16,1.0,1.0])` 与 `sum([0.1]*10)` 均与 `math.fsum` 8 字节位等——3.12 的 `sum()` 对浮点用补偿求和，`sum/len` 变异体在纯舍入轴不退化。第三批评审「该变异靠溢出用例抓到」的记录与此一致，无追溯影响；本批变异体改用显式循环、纯舍入轴由 F3 抓，口径正确 |
| 4 | S1 未并入本批、待 codex 裁两端是否同步收紧 | **非阻断（同意暂缓）** | 本批任务书范围即 F1–F4；S1 动的是 `opportunity_id.py`（T217 钉死文件、与研究侧 `sparse.py` 同名函数成对），单端收紧会造成两端分叉，先送 codex 裁是正确次序。须保持在跟进台账上不丢失 |

## 六、阻断／非阻断清单

**阻断：无。**

非阻断（4 条）：

1. **F1 错误消息的内容无用例钉住**（自加变异 sa 存活：消息去掉原值仍 256 全过）。当前消息指位充分（`{name}` + `{value!r}`，探针证实）；如日后想钉，可在既有 F1 用例加 `match=` 一类的轻量断言，不构成本批要求。
2. **`_require_finite` 与 `_require_binary64` 对有损大整数的口径差**：前者接受 `2**53+1` 并转最近 float（`decision_v2` 既有语义，本批未改），后者要求无损。R 数字段（成本、概率值）转最近 float 可接受、冻结四键须逐位往返是合理的两类口径；如要统一另送专门裁决。
3. **实现说明 §6 两处措辞不精确**（零行为影响，下次更新文档时订正即可）：(a) 「`_validate_day_cost_entry`（只在 `model_v2.py`）」——本批新测试已在 `tests/test_prob_day_cost.py` 直调它，引用面实为两个文件；(b) 把 `scripts/h_*precheck*.py` 与 `src/mt5quant/h_readonly_precheck.py` 里的函数称「同名 `_validate_cost`」——实名为 `_validate_cost_model`（`git grep -l -w` 下两者不命中真名，§6 对真名引用面「只在 `model_v2.py` 与 `tests/test_prob_day_cost.py`」的描述经查正确）。`_require_finite` 的「全仓引用只在 `model_v2.py` 内部」应理解为 model_v2 这一份的调用方都在本模块内——`decision_v2.py`、`level_decision_v2.py`、`sparse.py` 各有自己的同名定义（互不影响），与实查一致。
4. **（环境观察）** 三守卫（T209／T217／仓库卫生）在无 `.git` 的 archive 副本里必然红（钉死历史源要 `git show`、卫生检查要 `git ls-files`）——这组须在工作树下跑；本评审已按此执行（80 过 3 跳）。属环境性失败，与被审代码无关。

## 七、测试读数与用时（全部经互斥包装、前台串行、一次一份）

| 运行 | 位置 | 读数 | 用时 / 等锁 |
| --- | --- | --- | --- |
| 父红复核（两份测试） | `9755d38` 副本 + `56846ff` 测试 | 5 failed / 251 passed | 8.89s；等锁 ≥540s（打印至 540s 后获锁） |
| 绿组 1（3 文件） | `cfabf9a` 副本 | 366 passed | 6.03s |
| 绿组 2（8 文件） | `cfabf9a` 副本 | 313 passed | 28.39s |
| 绿组 3（3 守卫文件） | 工作树（副本无 `.git` 跑不了，见 §六.4） | 80 passed / 3 skipped | 33.58s；等锁 0s |
| 变异 11 次（两份测试） | `cfabf9a` 变异副本 | 见 §三 | 各 5.6–6.2s；部分运行的等锁行被输出截取截去，未再见长等 |

三组合计 **759 passed / 3 skipped**，与实现说明自报「759 过 3 跳」一致。自报读数核对：第一次父红 6/249 无法复核（未入档），计数自洽；重取 5/251 ✓（逐行）；实现版 759/3 ✓；六变异全杀 ✓（逐项同数）。等锁与各次用时中本评审未留打印的部分以工具输出为准。变异跑中 f2num 首跑因**评审自建补丁器的缩进笔误**得 `IndentationError`（收集错误、无效运行，与被审代码无关），修正补丁后重跑计入 §三。

## 八、哈希表（口径 `git show 7c82bb9:<路径>` 原始字节 SHA-256，评审独立复算）

| 路径 | 实算 SHA-256 | 字节 | 与自报 |
| --- | --- | ---: | --- |
| `src/mt5quant/prob/model_v2.py` | `408f806a92bf491fb001e975ba5ec7e56ed67ad089cc4845141d71905121dc07` | 107,391 | 一致 |
| `tests/test_prob_day_cost.py` | `312858c69d7852fc50bd3cc421cdef1e97e8e8c204e6560c193938a5fe857ebb` | 26,036 | 一致 |
| `tests/test_prob_d61_whitelist.py` | `a4af3c450d2a02224f41a2a62c3ff0e4486856c6b582df3f7ae5e70b17ed0194` | 20,160 | 一致 |
| `docs/reviews/probes/2026-12-03-d127-followups-parent-red.txt` | `f524cde7e6d2098dc08e10640dae8a1f00c8b07e87e6c89ad8f1e1e49953f6dc` | 4,019 | 一致 |
| `src/mt5quant/prob/d61_v2a.py`（未改） | `9ca551ca57ec8f761a10bf549d4b44b2dbc03c4dfc4d72425eae86fa6c3f70e9` | 10,795 | 一致 |
| `src/mt5quant/prob/decision_v2.py`（未改） | `91da496f70982b4eca7fd97e61bf9a44d42e9f3cbcb8bc640082781f8f3e3e9f` | 41,135 | 一致 |
| `src/mt5quant/prob/opportunity_id.py`（未改） | `4ec3f1b9d7392246c47e905ce8a5609ec78db90965e0bd99d320c81785b6bddd` | 11,282 | 一致 |

blob 首尾片段（如 `0d2df548…ab3590`）七项亦逐项相符。

## 九、执行过的命令与越界声明

命令类（全部只读或作用于自建临时目录）：`git rev-parse`／`status`／`log`／`diff`／`numstat`／`grep`／`show`／`cat-file -s`／`archive`；`tar -x`（解 archive 到 `%TEMP%` 自建目录）；互斥包装 pytest（工作树一次、副本十余次，清单见 §七）；`python -I -B -X utf8` 探针三支（标准库事实、表面探针、变异补丁器）；`cp`/`diff`/`sed`（限自建目录）；`date -u`。副本内变异由补丁器施加并从 pristine 还原，结束后 `diff` 确认副本回原；未运行全量套件，只跑任务书列出的文件。

越界声明：**无。** 工作树只读（唯一写入：本文件；`git add` 仅此文件）；未改实现、测试或任何配置；未推送、未合并、未改 git 配置、未建 worktree；无任何进程结束操作（无 taskkill/Stop-Process/kill）；未联网、未 `pip install`、未 `import MetaTrader5`、未操作计划任务、未访问生产根目录或真实行情／锁箱／留出段／生产台账；评审记录不含本机绝对路径、账号、服务器名、主机名与生产根目录名（路径写占位符 `<工作树>`、`<venv>`、`%TEMP%`）。自建临时目录（archive 三副本 + probes 目录 + 记录文件）在结束后删除，只删自建的。
