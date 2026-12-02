# B2 正式 bt 合成沙盒记录（T244：七卡模板的正式关卡接线，裁决 2026-12-01 B 节第 5 行 / C 节 T244）

- 沙盒时刻：2026-12-01T23:20 → 2026-12-02T00:05 UTC（`date -u`）；分支 `t244-h-cards` @ `0d34335`（七卡模板与映射的提交；沙盒期间工作树除本记录与测试文件外无已跟踪改动）
- 沙盒位置：系统临时目录 `…\Temp\t244-sbx\`（`bt-formal.sqlite`、`or\*.sqlite` 与两套合成库；跑完保留待主会话核对，不属于仓库）
- 数据：全部合成——`mt5quant.research.iterate.synthetic` 的库 A（继续路径）/ 库 B（封存路径安慰剂 regimed）/ 测试款小库（2019 起）；`store-bt` 另补**合成 tick 月分区**（500 行，水位与点差缓存一致）与 swap 禁用快照（swap_mode=0），只为让 bt 的成本装配通道认出沙盒库——仍是纯合成物，一根真实行情都没读
- 台账：全部临时文件（`Ledger` + `OfficialTrialLedger sandbox=True` 或无轮次通道）；**没有写任何正式台账**，没有 `bt round open` 真实轮次，没有登记真卡（模板的 round/candidate 留空；守卫用例里的临时卡是模拟"批准后登记"的夹具）
- 卡表版本：`research/cards/H008-v1..H014-v1.toml` + `b2-round1-card-map.json`（提交 `0d34335`；`bt card check` 七卡全过、`validate_card_map` 通过）
- 机制说明（如实）：V3 关卡在"同一次调用不含 G0"时缺省补算 G0，其种子只进否决判定、不单独落 V3 关卡 details——沙盒用进程内观察壳（包装 `validation.lookahead.run_g0`，只记录不改行为）捕获补算的 `(card_id, seed)`，与同卡显式 G0 的台账 `gates.details.seed` 对账；`seed_match` 布尔在捕获当场计算

## 1. 显式 G0 与 V3 缺省补算 G0（两个不同正式样式卡号）

命令（合成库 B + 临时台账，无轮次通道 `--allow-no-round`；卡为已提交模板）：

```
python -B scripts/bt.py gate --gates G0 \
  --card research/cards/H008-v1.toml --strategy mt5quant.research.iterate.strategies:Er24Router \
  --data-root <sbx>\store-bt --allow-unbounded-data --allow-no-round \
  --ledger <sbx>\bt-formal.sqlite --volume-lots 0.01 --end 2023-10-23
# H010-v1 同式（--strategy …:DonchianTrend）
# V3 缺省补算：同命令改 --gates G3,V3（调用里不含 G0）
```

| 卡号 | 路径 | crc32(card.id) | 台账 G0 details.seed | 一致 | 探针 请求/可用/实跑 | G0 |
|---|---|---:|---:|---|---|---|
| H008-v1（route_er035，Er24Router 单点 0.35） | 显式 `--gates G0` | 1650622716 | 1650622716 | ✓ | 100 / 39,903 / 100（shortfall=False） | 过 |
| H008-v1 | V3 缺省补算（观察壳捕获） | 1650622716 | （V3 details 只有 checks.G0.passed=true；捕获 seed=1650622716） | ✓（=同卡台账 G0 行种子） | — | 过 |
| H010-v1（trend_only，DonchianTrend） | 显式 `--gates G0` | 2595652003 | 2595652003 | ✓ | 100 / 39,903 / 100（shortfall=False） | 过 |
| H010-v1 | V3 缺省补算（观察壳捕获） | 2595652003 | （同上；捕获 seed=2595652003） | ✓（=同卡台账 G0 行种子） | — | 过 |

判定：**过**——两个不同正式样式卡号的显式 G0 种子逐卡等于 `crc32(card.id)` 且入台账；V3 缺省补算取同一来源（T240-B 的接线在两条路径上都生效）。V3（H010-v1）判决：主检验/成本 ×1.5/延迟一根/买入持有超额全过、`failed_vetoes=[]`、N 组成按"卡不带 candidate（轮次制之前）——lineage 按全新机制计"如实标注。

## 2. 同卡重放（同一身份第二次跑）

- 正式 bt 路径：H010-v1 的 `--gates G3,V3` 同一条命令跑了首跑与重放（加显式 G0 共 3 次 runs 行，run_id 2/3/4）。三次 runs 行按行内 `strategy/params/symbol/timeframe/data_sha256/cost_model_version/strategy_sha` 重算 `bt._trial_key` → **同一 trial_key** `ebc68bc2cea2…f69481`（身份稳定：关卡集不同不换身份）。该通道无轮次（模板卡不带 round；X-06 显式合成夹具通道），runs 行 `round_id=NULL`、无占位行——**"占位复用、不新增名额"由编排器路径与 D67 重放阶段证明**（见 §4/§2'）。
- §2' 编排器路径（真实七卡映射 + 沙盒正式库）：同一条 CLI 命令第二遍 → `replayed_slots=['no_route','route_er035','route_er050','trend_only','range_only','buy_hold','hist_mean_baseline']`（7/7 重算核对一致）、`resumed_slots=[]`、`used` 仍 7、足迹前后 `trial_reservations=7 / runs=7 / gates=21` 逐项不变、`prior_exposure` 两列 N 逐项相同（D67 的 resume_replay 阶段在合成卡号上同证）。

判定：**过**——trial_key 相同、占位复用、不新增名额（两路径各证）。

## 3. 请求 / 可用 / 实跑数（<100 不能推进）

- 编排器沙盒（库 A，正式样式台账）：7 名额 `g0_coverage` 全部 `probes_requested=100`、`probes_available=39,142–40,365`、`probes_run=100`、`shortfall=False`（主仓抽样器补足后转记，MR2-b/S1 口径）。
- bt 正式 G0：`probes=100, probes_available=39,903, probes_run=100`（台账 gates.details 逐字段）。
- 可用不足时的实跑数与 `<100 不能推进`：由测试钉住——`tests/test_iterate_round1.py::test_s1_g0_coverage_transcribes_run_g0_and_marks_shortfall`（可用 11 → 实跑 11、`shortfall=True`、`probes_effective=11`）与 runner 的推进判定 `probes_run < 100 → g0_failed`（`tests/test_iterate_round1.py:465/486/1184` 的三个 `g0_failed:*` 停止用例）。本轮沙盒库值域充足，不另行构造值域不足的库。

判定：**过**（请求 100、可用/实跑如实转记；<100 不能推进由既有用例钉住）。

## 4. 同身份占位（reserve 在计算之前、预算从轮次读）

- 编排器（R-B2-T244，预算 8，正式适配层）：7 条占位全部在**计算之前**——台账时间戳逐名额 `trial_reservations.created_utc ≤ runs.created_utc`（1 号占位 23:48:24 → 1 号 run 23:48:41，……7 号占位 23:49:53 → 7 号 run 23:50:04）；runs 行卡号按评估顺序 = H012-v1（no_route）→ H008-v1 → H009-v1 → H010-v1 → H011-v1 → H013-v1 → H014-v1；每名额 3 条诊断关卡（`B2.g0`/`B2.dev_segment`/`B2.diagnostics`）共 21 条；全部 `completed`；`lockbox_uses=0`、领取 0。
- **预算从轮次读**：预算 7 的轮次上跑同一命令 → `ProtocolError: 台账预算 7 ≠ 首轮预注册的 8——拒绝运行`，足迹 0 占位 0 runs（调用方改不了预算）。
- OR-3 的中断腿另证占位先于关卡：中断后足迹 = 1 占位（`reached_primary`）+ 1 run + 1 关卡（见 §9）。

判定：**过**。

## 5. 成本（×1.5 否决）

- 基础合成点差（fraction 0.1）：V3（H010-v1）`vetoes.cost_scale_x15.passed=true`。
- 否决路径（见 §8）：放大合成点差（`--spread-fraction 100.0`，沙盒应力值）后 V3 的 `cost_scale_x15.passed=false`、`failed_vetoes` 含 `cost_scale_x15`、整体 `passed=false`——×1.5 有正式否决力、失败逐层列名。
- 编排器侧：7 名额压力档 `x1.5`（有否决力的口径）逐折照跑，`x2`/滑点单列（只报告）。

判定：**过**。

## 6. 双 N（bt V3 的 N 组成 = 适配层 = B2 编排器；含两谱系并集与暴露增量）

临时正式库（轮次 R-B2-T244N）预置 7 行历史：轮内（R0）两身份 + H002/H005 轮外三身份 + 跨族重复 1（同身份挂 H002-v1 与 H005-v2）+ 声明外 H999 1 行；临时卡（H008S，模拟登记：round/candidate 已填、candidate="C910"）读仓库真实 `C910.toml` 原文声明。

| 取数路 | n | 轮内并集 | 谱系并集（跨族重复只计一次） | 来源 |
|---|---:|---:|---:|---|
| bt `_v3_n_composition`（C910 声明） | 5 | 2 | 3 | "按候选登记 C910.toml 声明（≠卡自身谱系时以声明为准）" |
| 适配层 `primary_n_outside_round(["H002","H005"])` | 5 | 2 | 3 | 同上（`continues_families=["H002","H005"]`） |
| 编排器 `prior_exposure.formal_primary_n_outside_round` | 5 | 2 | 3 | `run_round1(continues_families=("H002","H005"))` |

- 三路相等 ✓；`pre_round_other_n_dedup=1`（H999）只报告不进门槛；`lineage_rounds_intersection=0`。
- 暴露增量两列：本轮 u=7 → 判定列 `N_j = 5 + 296 + 7 = 308`、披露列 `N_d = 5 + 74 + 7 = 86`（公式逐项核对 ✓；74/296 并列不相加）；名额诊断列与汇总相等 ✓。
- 无声明对照（§1 的 H010-v1 V3）：`continues_family_source="卡不带 candidate（轮次制之前）——lineage 按全新机制计"`，lineage 0——旧行为逐位不变。

判定：**过**（与 T242-a 的 B2 编排器结果相等；`Ledger.primary_composition` 唯一组成实现）。

## 7. G3 单点不择阈值

- 选择层（本沙盒的断言口径）：`_gate_choose_params` 对 `selection_rule="single_spec"` 卡恒等采用登记单点——H008-v1 → `{"er_threshold": 0.35}`，selection = `{"selection": "single_spec", "rule": "single_spec", "grid_points": 1, …}`，无 `selected_run_id`、无 screen 择参比较；网格 ≠1 组 fail-closed 拒绝（"参数网格有 2 组…不做网格挑选，拒绝运行"）。
- 关卡层：H010-v1 的 G3 gates.details `params_selection` 同式（`grid_points=1`），segments 15 段全部在登记单点上评估。
- 七卡映射约束同一口径：两张路由卡各只含本槽阈值单点（[0.35] / [0.50]），其余五卡零参数（协议 §4 冻结常量在代码）。

判定：**过**（G3 在登记单点上评估、无阈值挑选自由度；口径已列为需要裁决项，见文末）。

## 8. V3 否决路径至少一条

`--spread-fraction 100.0`（放大合成点差，沙盒应力值）+ `--gates G3,V3`（H008-v1）：

- `vetoes.cost_scale_x15.passed=false`；`failed_vetoes=["primary", "cost_scale_x15", "delay_1_bar"]`；`checks.G0.passed=true`、`checks.buyhold_excess.passed=true`；整体 `passed=false`（bt 退出码 1）；V3 补算 G0 种子捕获 = crc32("H008-v1")（同卡显式 G0 台账种子一致）。
- 对照：基础点差下同结构 V3 的 `cost_scale_x15.passed=true`（§1）——否决层的通过/失败随成本真实翻转，不是摆设。

判定：**过**（否决路径接通且逐层列名；失败不影响其余关卡的落盘与台账链）。

## 9. 断点续跑补关卡（成功 run 落盘后中断 → 续跑补写关卡、不新增 run）

进程内注入（第 2 条诊断关卡写入前抛 RuntimeError，与 D67 同法；正式样式台账 R-B2-T244G + 真实七卡映射）：

- 中断后足迹：`trial_reservations=1`（stage=`reached_primary`）、`runs=1`、`gates=1`——成功 run 已落盘、关卡不全。
- CLI 续跑同一命令：`resumed_slots=['no_route']`、`replayed_slots=[]`、`used=7`；最终足迹 `trial_reservations=7`（全部 `completed`）、`runs=7`、`gates=21`——**补齐缺关卡、不新增 run、不新增占位**。

判定：**过**（D67 的 resume_gates 阶段在合成卡号上同证）。

## 10. 七卡入口 C910 冻结谱系守卫（交付 0 / T242-b 评审建议；已写进测试）

正式 `bt gate` 的 `_h_declared` 七卡路径（临时卡 round/candidate 已填 = 模拟 A1 批准后的登记；候选 = 仓库 `C910.toml` 的副本变体；沙盒台账含轮次行与绑定原件 sha 的 pass 预筛行）：

| 用例 | 声明 | 结果 |
|---|---|---|
| 缺族 | `continues_families = ["H002"]` | 退出 1；`…谱系声明 ['H002'] ≠ 冻结双谱系 ['H002', 'H005']…缺 ['H005']…在读行情、占位之前拒绝`；**零 runs、零占位**（行情装载器被替换成必炸替身也到不了它——守卫在读行情之前） |
| 多族 | `continues_families = ["H002","H005","H006"]` | 同上，报 `H006`；零足迹 |
| 合法 | 仓库 C910 原文（`["H002","H005"]`） | 通过：装载器外读法返回声明 `("H002","H005")` + **完整原件 sha256**；gate 落 1 条 runs（H008-v1，单点 0.35）+ G0 关卡（种子 = crc32("H008-v1")、100/100 探针）；轮次占位 1 条 `completed`；预筛内容绑定 sha = 原件 sha（H-08） |

自动化：`tests/test_iterate_cards_b2.py`（缺族/多族两参数化用例 + 合法声明用例）。

## 11. 台账链核对

`bt ledger verify --ledger <sbx>\bt-formal.sqlite` → 退出 0（runs/gates 链完整；沙盒正式库的哈希链未被否决路径的失败行破坏）。

## 需要裁决 / 边界（如实列出）

1. **G3 单点的断言口径**：本沙盒取"选择层恒等采用 + `grid_points=1` + 关卡 details.params_selection 单点"为口径；若 A1 要求逐段核"G3 无跨阈值比较"，需另加对 run_g3 内部 selected 结构的断言（现 details 不含逐组合比较表）。
2. **卡号编号规则**：七卡按任务书文件名模板 `H0xx-v1.toml` 在 H0xx 系内顺延现有最大号（H007 → H008–H014）；另一读法是全库最大号 H102 → H103–H109。两者都不与既有谱系冲突，取了前者。
3. **谱系归属字段口径**：附录 A v2 装载器强制 `family = family_of(id)`（id 必须等于 family 或以其为前缀）——新 v1 卡的 `family` 只能是自身新谱系（H008–H014）；"路由槽/组合归 C910 双谱系、trend_only 归 H002、range_only 归 H005"按 R14 §3 写进卡文与登记后的 candidate 字段（正式 lineage N 以候选 C910 声明为准，§6 已核三路相等）。
4. 沙盒的合成 tick 月分区与 swap 禁用快照只存在于 `…\Temp\t244-sbx\store-bt`（仓库外临时物），不进仓库；正式路径的 tick 水位/成本冻结仍是 U15 的事。
5. 本记录不是 D67 完整彩排（另见 `docs/research/rehearse-B2-R1-*.md` 本分支新报告）；送 A1 的最终接线证据以两者合并为准。
