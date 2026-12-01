# B2 迭代线第四轮独立代码评审（对 `2e97fa7`）

- **评审对象**：分支 `b2-iteration` 的提交 `2e97fa7`，范围 `70937cc..2e97fa7`。B2 自己的改动是 `b8cd3f0`（主体修订：按第三轮评审 TR1–TR3、TS1–TS7 与裁决六修订，协议 `b2-round1-v3`）、`c90e1d8`（彩排脚本：旧状态机版唐奇安放进模块级并补导入、诊断关卡补写）、`6ad5096`（彩排报告）、`ee36294`（变异自检存档 3 个文件）；其余是两次合并 main（`0424f87`、`ddfe1dc`，无冲突，带来的 T226 / P 线文档与脚本与本分支没有代码重叠）和两处纯文档（`56d957b`、`2e97fa7`：草案页首的归属说明）。评审时 HEAD 就是它，工作树干净；`origin/main` 现在是 `e57bfd8`。没有合入。
- **评审方式**：读码（`src/mt5quant/research/iterate/` 的 11 个模块、两个脚本、8 个测试文件、预注册草案、彩排报告、变异自检存档）；9 个测试文件逐个单独一个进程（211 通过）；评审方 6 个探针（唐奇安有限窗、G0 探针数、变异存档抽查、续跑 / 重放 / 补关卡的真实评估、裁决六 B 节、卫生）加 18 处自己的定向变异。**只在合成数据上验证**：没有读任何真实 bar、tick、parquet、sqlite；对研究库只读了 `bars/XAUUSD/H1/meta.json` 一个文件做卫生比对（值不打印）；正式台账没有连过；变异都是内存替换，没有改任何文件（无需 `git checkout` 还原）。
- **记录时间**：2026-12-01 08:36 UTC（取自系统时钟）。探针输出在 `docs/reviews/probes/2026-12-01-b2-iter1-round4-review-*.txt`，脚本在同目录的 `…-review-*.py`。
- **证据级别**：同前三轮——**已验证**（跑过、量过）/ **读码结论**（只读了代码或文档）/ **未验证**。严重度三档：**阻断合入 / 合入前必须改 / 建议**。**评审不等于批准。**
- **结论：合入前必须改——只有一项，改动很小；其余是建议，没有阻断合入的项。**
  - **MR1（合入前必须改）** `runner.load_known_gaps` 把 `known_gaps` 条目非法的错误吞成"没有缺口"（`src/mt5quant/research/iterate/runner.py:222-241`）。主仓的读取函数对非法条目宁可拒读，编排器却按"没有缺口"继续跑，汇总还会把对账标成"适用"——方向反了，应改为拒绝运行。已验证。
  - 其余：第三轮的 TR1–TR3、TS1–TS7 都真的改到位（真实评估下逐项核过）；裁决六落在代码里的事都对得上；唐奇安新定义与旧状态机的差别**只有重新锚定这一处**（13 条路径逐位相同），回看界 1200 是紧的且从定义推出，库 A、库 B 上截窗重算与全历史逐位相同，12 个种子的正式 `run_g0` 全过；变异自检存档抽查 30 处（占 65 处的 46%）全部与存档一致——都是被杀、且每处都核对过变异确实在进程里生效；去掉 `-k` 跑整个测试文件的 4 处也照样被杀。`probes_effective` 只有 99 的情形见第 5 节：不只是约 12% 的概率——按固定规则，**无路由对照（`no_route`）的名额号种子在开发段长度下恰好只有 99 个有效探针**。
  - 不在本分支、但**开轮前主仓必须改**的一项：正式 G0 的抽样器 `validation/lookahead.py::draw_probe_positions` 不保证 100 个不同位置（第 5 节）。它不阻断本分支合入；在它改好之前，`bt gate` 应把 `probes_effective < probes` 判为失败。

## 1. 对照裁决六逐项核

| 裁决六 | 状态 | 依据 |
|---|---|---|
| A1 组合候选与谱系（三处共读双谱系声明） | **B2 侧只做了文档；工具是主会话的**。读码结论 | 草案 §9-5 写明声明格式与读取方式（`continues_family` 接受字符串或字符串数组），"只能单值就选一个"不采用。代码里候选装载器、`Ledger.primary_test_n`、`bt._declared_continues_family` 仍只收单值；B2 的 `primary_n_outside_round()` 被调用时不传谱系，起点里谱系部分恒为 0（见建议 S5） |
| A2 趋势方向与波动率 | 已落实（本轮未改）。读码结论 | `regime.py` 没有改动 |
| A3 无路由对照 | 已落实（本轮未改）。读码结论 | `NoRouteMerge = sign(趋势 + 震荡)` |
| A4 第 7 槽历史均值：校正完整月筛选、写明月末判据、逐折报有效月数与缺月原因 | **已落实**。已验证（`…-probes-b.txt` B4-3） | `monthly_returns(bars, window=…)` 先筛到 24 个日历月窗再算 bar 数中位数；构造"12 个整月 + 9 个 240 根 + 3 个 150 根 + 训练窗前只带一根锚的月份"：窗内中位数 456 → 3 个 150 根的月是薄月 → 完整月 21；若把锚月也算进去中位数会掉到 240 → 没有薄月 → 24——筛选顺序有后果，代码走的是对的那种。模型报 `calendar_months`、`months_with_bars`、`missing_months`（逐月原因） |
| A5 N：正式去重并集、本轮非 voided 占位、已暴露未进成功行分别对账，报 `N_eff=max(2,N)` | **已落实（起点不含本轮）**。已验证（`…-probes-runner.txt` S0/S1） | 汇总 `prior_exposure` 报 `formal_primary_n_outside_round{n, project_n_dedup_rounds, lineage_n_dedup}`、`this_round_dedup_runs_at_start`、`this_round_non_voided`、`n_eff`、`n_eff_conservative`；74 / 296 并列。谱系部分待主会话（A1） |
| A6 正式 V3（主会话执行 `bt gate`） | 不在 B2 范围。读码结论 | B2 适配层写 `runs` + 三条诊断关卡；草案 §9-7、§10 列为主会话事项 |
| A7 两年段一次领取（机械部分） | 已落实（本轮加了 TS5）。读码结论 + 测试 | `claim_binding(data_root, symbol, timeframe)` 由库自己算固定身份与内容指纹；库没有指纹时领取即拒 |
| A8 初始权益与 BuyHold | **已落实**。已验证（B4-6） | 草案里"纯多头须胜过买入持有对路由策略不适用"已删（全文 0 处"不适用"）；`pure_long = 有成交且全多头`，买入持有按窗内入场计 0 笔 → `pure_long` 为假；买入持有的试次身份 `exits = [None, None]`，其余 `[2.0, 3.0]`；`buyhold_excess` 只在 `pure_long` 时给值 |
| A 节"重放额度相同 N 却可能改变" | **已落实**。已验证（S0/S1、S5、S7） | 见第 3 节 TR2 |
| A 节"断点恢复仍有缺口（run 落盘后、两条 gate 写全前中断）" | **已落实**。已验证（S5 b/c/d） | 见第 3 节 |
| A 节"折首预热不能证明缺口后重新预热" | **已落实（代码），但读缺口清单时 fail-open**。已验证（B4-1、B4-2） | `walkforward.fold_runs` 按已知缺口分段：缺口后 200 根不开仓、段末按 end_of_data 平仓、下一段从初始资金重新开始、跨缺口的价位跳变不进任何一段的收益（构造 +20% 跳变：登记缺口后 \|ret\| 最大 0.0019，不登记则 0.0198）；真实开发段哪些折受影响仍由主会话的缺口清单说明。MR1 |
| B1 唐奇安有限窗、G0 ≥ 100 个有效探针、封存要 G0、不递补 0.50 | **主体已落实；有效探针数只报不补**。已验证（第 4、5 节） | 见重点一、重点二 |
| B2 3.7 个月残段 | 已落实。读文档 | 草案 §2：残段不并入末窗、不另测、不计入 |
| B3 均值回归 96/115 | 已落实（本轮未改）。读码结论 | — |
| B4 历史均值 | 已落实。已验证 | 同 A4 |
| B5 领取表锚定 | 主会话。读文档 | 草案 §9-6、§10 |
| B6 薄桶自动执行、A1 另审、提交 24 小时摘要 | **已落实**。已验证（B4-4） | `spread_summary`：原缺桶 [17]、剔除的薄桶 [3]、可开 22 小时、回退 p90 = 6e-5、三个指纹、tick 水位；进汇总 `spread_table` 与彩排报告 |
| B7 库 B 的证明力；彩排保留库 B 并在库 A 补一遍不带开关的自然继续路径 | **已落实**。读彩排报告 | 十一个阶段退出码全 0；`natural_continue` 阶段 7/8、不封存；"覆盖边界"一节写明库 B 的数字不能当证据 |
| B8 双收益口径：撤回"已逐位对账"、两套标准都报、分歧按裁决、A1 前按正式 G3 segments 逐折逐时刻核 | **已落实**。已验证（B4-5，换了种子 11） | `oos_returns` 与正式 `run_g3` / `bt._stitch_oos_from_segments` 同一个 pandas 调用；两个路由单点的 G3 口径拼接序列与 bt 的拼接入口**逐位**相同（9 折），两个 N 下的 DSR 相等，B2 口径序列与它不同；G3 口径的比较栏按日复合；汇总报两套标准的结果与分歧标记 |

## 2. 对照第三轮 TR1–TR3、TS1–TS7

| 项 | 状态 | 依据 |
|---|---|---|
| TR1 封存与改进规格都要求 G0 通过；候选 G0 不过不封存、不递补 0.50 | **改到位**。已验证（S2/S3，真实评估） | `_dev_standard` 把本名额与对照的 G0 当必要条件；候选 G0 不过 → 不封存、不评估 0.50、其余诊断名额照评估、`decision.stopped` 记原因；对照 G0 不过 → 只评估对照即停。彩排强制全槽下有一处与规则字面不一致，见建议 S3 |
| TR2 N 的起点按正式身份取一次去重并集、不含本轮；重放/续跑逐项核对 | **改到位**。已验证（S0/S1/S5/S7） | 干净跑起点 0、N = 74 + 已用；重放 N、两个 N 下的 DSR、多重检验逐项相同；两遍之间正式台账多了别的轮的 run → ProtocolError 拒绝 |
| TR3 唐奇安改有限窗并重新预注册 | **改到位**。已验证（第 4 节） | 定义写在 `library.trend_target` / `donchian_window`、`strategies.py` 模块文档与草案 §4；回看界 1200 从定义推出、声明 1224；G0 对 4 个使用者 12 个种子全过 |
| TS1 spread-only 断言不漏、买入持有注明 | 改到位。已验证（读码 + 实现者变异 O-ZERO-COSTS） | `assert_spread_only` 对装配出的 costs 对象断言（佣金费率、隔夜费规则、滑点比例与固定值、滑点事件小时）；`assert_records_spread_only` 看两套成交的分项；买入持有逐折注明"按窗内入场计 0 笔、按窗内仍持仓计 1 笔" |
| TS2 彩排指向正式台账须显式确认 | 改到位。读码 + 测试 | `--allow-official-in-rehearsal`；`check_mode` 与 CLI `precheck` 两处 |
| TS3 编排器自己的 G0 不是正式 G0 的预演 | 改到位。读文档 | `G0_NOTE`、`g0_coverage`（种子规则、请求/有效探针数）、草案 §7 |
| TS4 补测试（DF8/DF9/DF10/DF14/F1） | 改到位。已验证（第 6 节抽查：HM-DF8/9/10、O-G3-SERIES、O-NET2 复跑都被杀） | `test_dev_standard_is_a_conjunction_of_g0_net_and_sharpe_diff` 用手搭字典把三个条件各自钉住 |
| TS5 领取接口自己算指纹 | 改到位。读码 + 测试 | `claim_binding`；两种台账的 `claim_holdout` 签名都改成接收 `data_root, symbol, timeframe` |
| TS6 文档里不存在的测试引用 | 改到位。读码 | `library.py` 的引用改成 `tests/test_iterate_features.py` |
| TS7 `months_in_window` 注明 | 改到位。读码 | 改名 `months_with_bars`，另加 `calendar_months` |

## 3. 续跑 / 重放 / 补关卡：真实评估下的结果。已验证（`…-probes-runner.txt`）

不用替身，直接跑真实的 `evaluate_slot`（库 B 从 2017 起、9 折；库 A 从 2019 起、5 折），临时正式库经适配层。

- **TR2（S0 / S1）**：库 B 干净跑 6/8、封存 `route_er035`；起点 0（本轮自己的 run 不计），N 主 80 / 保守 302（= 74 / 296 + 已用 6）；每条 run 三条诊断关卡（`B2.g0`、`B2.dev_segment`、`B2.diagnostics`），共 18 条。同一命令再跑一遍：6 个名额全部重放核对一致、没有续跑；N、两个 N 下的 DSR、多重检验、既往暴露（除"开始时本轮已有多少 run"这个合法会变的计数）与干净跑逐项相同；台账足迹完全不变（没有新行、没有新占位、关卡数不变）。上一轮的 TR2 是重放后 N 从 81 变 88——现在不会了。
- **TR1（S2 / S3）**：把 `route_er035` 的 G0 改成不过（数字不动；它在库 B 上经济标准本可通过——净收益 > 0、日夏普差 12.7）→ 不封存、不评估 0.50、其余诊断名额照评估（共 6 个名额）、`decision.stopped.reason = "g0_failed:route_er035"`、名额 6/8，它的开发段标准 `passed = False`、`g0_passed = False`。把无路由对照的 G0 改成不过 → 只评估了对照（1/8）即停，`stopped.reason = "g0_failed:no_route"`，不评估候选、不递补、不封存。上一轮的 TR1 是 G0 不过照样封存——现在不会了。
- **续跑补关卡（S5，库 A 2019 起、7 个名额；干净跑作参照）**：
  - (a) 评估名额 2 时 `KeyboardInterrupt` → 名额 1 completed（run + 两条关卡）、名额 2 停在 started；续跑：名额 1 重放、名额 2 从 started 接着算；足迹与干净跑逐项相同，N / DSR 相同。
  - (b) 名额 1 的 run 落盘后、第一条关卡写入前被杀 → run 1 条、关卡 0 条、占位停在 reached_primary；续跑：补齐关卡（每 run 3 条）、不新增 run、不占新名额；足迹与 N / DSR 与干净跑相同。
  - (c) 第一条关卡（`B2.g0`）写了、第二条（`B2.dev_segment`）写入前被杀 → run 1 条、关卡 1 条、占位停在 reached_primary；续跑：只补缺的那一条（已有的不重写），其余同上。这就是裁决六 A 节点名的那两个中断位置。
  - (d) 全部名额 completed、run 与两条关卡都在、诊断关卡写入前被杀 → run 7 条、关卡 14 条；重放：7 个名额全部重放核对一致、补写 7 条诊断关卡、不新增 run / 占位；足迹与 N / DSR 与干净跑相同。
- **N 在两遍之间变了（S7）**：干净跑之后别的轮落了一条研究 run → 起点从 0 变 1 → 重放时 ProtocolError"重放的多重检验诊断（N 的组成或 DSR）与台账里存的不一致"，拒绝。
- 一处与规则字面不一致（S3）：彩排强制全槽下首规格 G0 不过、改进规格经济标准与 G0 都过 → 封存 `route_er050`。真实入口拒绝强制全槽，正式路径不会出现。

## 4. 重点一：唐奇安有限窗规格。已验证（`…-probes-donchian.txt`、`…-probes-donchian-d2.txt`）

**差别是否只此一处——是。** 评审方写了一个参照：旧状态机（B1 同式）原样，只加一行"持有期间遇到同向突破印就把计时起点挪到该根"。在 13 条路径上（8 条不同波动与漂移的随机游走、单调上涨、涨—横—跌—横台阶、强趋势 + 低噪声横盘交替、库 A、库 B），新定义 `donchian_window` 与这个参照**逐位相同**（不同的位置 0 个）；新定义与旧状态机在 625 个位置上不同。第一次不同的位置上两台机器各在什么相位也看清了：新定义 -1（最近一根向下突破印 14 根前，< 720），旧状态机 0（上一笔空头从首次突破起算、刚满 720 根超时，其间 11 根新的突破印没有重算）。单调上涨的路径上两者相同——旧状态机在超时那一根就重新入场。差别的量级：库 A 上 0 个位置，库 B 上 377 个位置（0.93%）。

**草案 §4 写清了。** 计时起点 = 最近一根突破印；复位 = 出场印出现即归零、满 720 根也归零；同根出入场优先级（BL 与 XL 互斥、BL 必然同时是 XS）；再入只认新的突破印；**持有期间每一根新的突破印都把计时重新锚定**；回看界从定义推出（1200，声明 1224）；并写明"与 B1 状态机的差别只有一处"。`strategies.py` 与 `library.trend_target` 的文档字符串同文。§9-2 把这个差别列为请 A1 复核的事项。

**"有可证明上界"成立。** 证明：目标是最近 720 根印的纯函数（"最近一次印"用累加最大值求得，窗口外的印不影响结果——窗口外的退出印要么早于窗内突破印、要么没有），每根印只依赖该根及之前 480 根 bar（通道右移一根的滚动极值），所以 1200 根。实测：在 bar 上构造"向上突破印恰在 t−719、其后无新突破印也无出场印"——全历史为 1，用 1200 根重算为 1，用 1199 根重算为 0（那一根突破印需要再往前 480 根才算得出来）；界是紧的。t+1 不再持多（满 720 根归零）。实现者的测试 `test_donchian_lookback_bound_is_tight` 在 bar 上核了界的充分性（每 25 根抽 1）、在印序列上核了紧性；评审方补的是 bar 上的紧性构造。

**截窗重算与全历史逐位相同。** 库 A、库 B（都与彩排夹具同一调用生成）：`trend_only` **逐位置穷举**（各 39,142 个位置，声明 1224 根）全部相同，界 1200 根上每 7 根抽 1 也全部相同；`no_route`、`route_er035`、`route_er050` 每 5 根抽 1（各 7,829 个位置）全部相同。对照：旧状态机在库 B 的同一批穷举位置上不同 360 个。

**G0 新旧对比——新定义全过；"旧状态机版不过"要读准。** 正式 `run_g0`（截断 + 窗口不变性 100 探针 + 连续 500 根 + 静态扫描）在库 B 上：新定义 4 个使用者 × 12 个种子（名额号种子 + 11 个固定整数）**48/48 通过**，各类违规全 0。旧状态机（窗口不变性 + 连续 500 根；静态扫描不做，因为评审方的包装类在自己的探针文件里）同样的 12 个种子：`trend_only` 3/12、`no_route` 6/12、`route_er035` 12/12、`route_er050` 12/12。也就是说旧版过不过取决于抽到哪个位置——这正是第三轮评审说的"声明回看对带计时的状态机不成立"；新版对任何种子都过，因为每个位置都相同。彩排报告写的是"对照旧状态机版 {"passed": false, "window_violations": 1}"，是**单次运行**（名额号种子）的结果，属实；但草案 §4 与提交说明 `b8cd3f0` 的"旧状态机版在同样种子下不过"读起来像 7 个种子都不过——彩排的 `g0_store_b` 阶段对旧版只跑了 1 个种子（`scripts/research/b2_rehearse.py:395`）。措辞应改准（S2）。

## 5. 重点二：G0 抽 100 个探针会去重、`probes_effective` 可能只有 99。已验证（`…-probes-g0probes.txt`）

- **概率**：值域 39,142（开发段 40,365 根、回看 1224）时有放回抽 100 个，有效探针 < 100 的概率解析式 11.89%；用正式 `draw_probe_positions` 跑 20,000 个整数种子：100 个的占 87.97%，99 个的占 11.34%，≤ 98 个的占 0.69%（最少 97）。与实现者说的约 12% 一致。
- **不是假设情形**：按固定规则（种子 = `crc32(名额号)`）在开发段长度下算，**`no_route` 的有效探针恰好是 99**；其余 6 个名额都是 100。无路由对照是开发段标准的比较基准、是 G0 必要条件的一半。
- **实际覆盖**：即使随机探针只有 99 个，`run_g0` 还做末 500 根的逐根比对，核对的位置 ≥ 599 个。裁决六 B1 的原话是"须覆盖至少 100 个有效窗口探针，保留截断、连续 500 根和静态检查"——按字面，连续 500 根是另列的一道，不计入 100。
- `scripts/bt.py` 调 `run_g0` 两处，没有 `--probes` 参数（用缺省 100）：正式 G0 对每张正式卡都有约 12% 的概率只有 99 个有效随机探针。

**意见：正式 G0 应当硬性 ≥ 100 个有效探针，而且应该在抽样器上修，不要在失败条件上修。** 理由：这条是裁决写进预注册的数字、正式 G0 有否决力，"99 个也算过"会给 A1 留下一个字面上的把柄；而补足是零成本的确定性规则，不影响任何统计性质（多一个探针只会更严）。具体：

1. **主仓（正式关卡所在，开轮前必须改）**：`validation/lookahead.py` 的 `draw_probe_positions` 改成返回恰好 `probes` 个不同位置。推荐**沿同一条随机流补足**（抽完 `probes` 个后不够就继续抽，直到凑满）：5000 个种子里全部恰好 100 个、原抽到的位置一个不少、只有约 12% 的种子会多补 1 个——现有固定规则抽到的位置完全不变。无放回抽样（`rng.choice(…, replace=False)`）也行，但会改掉所有卡号抽到的位置。改之前，`bt gate` 若算出 `probes_effective < probes` 应当判失败（fail-closed），而不是放行。
2. **B2 侧（建议，不必做成失败条件）**：编排器自己的 G0 只是诊断，不该因为抽样碰撞让一个名额"不达标"。但预注册文本写的是"≥ 100 个有效探针"，代码就该做到：要么同一条补足规则（在 `evaluate_slot` 里对 `g0_coverage` 算出的缺口补做窗口核对，并把补的位置记进 coverage），要么把请求探针数改成 110（110 抽 100 的碰撞概率 ≈ 1e-14）。继续在汇总里报 `probes_requested` 与 `probes_effective`。
3. 实现者"只在汇总里报 `probes_effective`、没有设成失败条件"**这个决定本身是对的**（抽样碰撞不是策略的失败）；缺的是"报了 99 却按 100 的规则放行"这一步。

## 6. 重点三：变异自检存档的可信度。已验证（`…-probes-mutspot.txt`）

抽查 30 处（占 65 处的 46%），用实现者自己的插件（原样拷贝）与它自己的驱动里的（测试文件、`-k`）计划重跑，外加评审方的一个核对插件：变异若没在进程里生效（插件把生效的变异号记在 `builtins._MUT_APPLIED`，实现者的驱动没有读它），退出码置 7、记 NOT-APPLIED，不算杀也不算存活。

**结果：30 处全部与存档一致——都是被杀，且变异确实生效（0 处没生效、0 处驱动错误）**；每处变红的测试都是对应那条规则自己的测试，例如 O-NET2（去掉"净收益 > 0"）→ `test_dev_standard_requires_positive_net_and_positive_sharpe_diff`，O-G0-CTRL → `test_tr1_control_g0_failure_stops_the_round`，O-N0 → `test_tr2_n_and_dsr_are_identical_across_clean_run_replay_and_resume`，O-GATE-BACKFILL / O-GATE-BACKFILL1 → `test_resume_backfills_missing_diagnostic_gates_without_new_trials`，HM-DF8 / HM-DF9 / HM-DF10 → `test_hist_mean_month_rules_anchor_slice_end_thin`，D-WIN / D-EXIT → `test_donchian_window_definition_timer_reset_priority_and_reentry`，O-G3-PCT → `test_oos_returns_g3_is_bitwise_identical_to_the_formal_pandas_call`，O-PURELONG → `test_round1_end_to_end_with_shadow_ledger`。另对 D-WIN、GAP-CUT、O-G3-PCT、HM-DF10 去掉 `-k` 跑整个测试文件：都照样被杀（各 1 个用例变红）。逐处结果在 `…-probes-mutspot.txt`。

抽查的覆盖面：主仓引擎 A 上的 2 处（M05、M08——插件对冻结模块也能在导入时替换源码）；薄桶、水位、领取各 1 处；TR1 的 3 处；TR2 的 5 处（N 的起点、SQL 条件、诊断核对、两条关卡补齐）；缺口分段的 3 处；历史均值 4 处（含上一轮存活的 DF8 / DF9 / DF10 的等价变异）；唐奇安有限窗 3 处；两套口径 2 处（含上一轮存活的 DF14）；开发段标准的两个不等式边界 2 处（O-NET、O-DIFF）与上一轮存活的 F1 的等价变异 1 处（O-NET2）；BuyHold 2 处（O-EXITS、O-PURELONG）；TS2 的 1 处（O-TS2）。合计 30 处。

对驱动与插件的可信性（读码结论）：插件在模块导入时做字符串替换、锚文本找不到就抛错；驱动把"锚文本"或"error"记为 HARNESS-ERROR、不算杀；被杀只认汇总行含 failed；`-x` 在第一个失败处停。两个弱点，都不动摇"65 处全杀"：(a) 驱动不核对变异是否真的生效——若某次模块在插件装载前已被导入，变异不会生效，结果会记成"存活"而不是"被杀"，方向上是保守的；评审方复核的 30 处都生效。(b) 每处只跑驱动选定的用例，"被杀"说的是"至少有一条测试抓到它"，不代表别的相关测试也抓到——这是变异测试的常态。另：变异清单里有几处只动等号边界（O-NET、O-DIFF）或无放回地换分母（O-G3-PCT），它们被杀说明测试钉住了严格不等式与逐位相同，不是靠宽松的近似。

## 7. 裁决六 B 节及其它：评审方探针的结果。已验证（`…-probes-b.txt`）

- **折内缺口分段（B4-1）**：库 A 2019 起的合成 bar，在测试窗 [2021-01, 2021-07) 里挖掉 2021-03 整月、缺口后的价位整体抬 20%，用恒多策略跑 `walkforward.fold_runs`：登记缺口 → 两段（测试部分 897 + 1495 根），第二段从缺口后第一根（2021-04-01 00:00）开始、带 post_gap 标记；该段首笔入场在 2021-04-13 17:00，不早于段首 + 200 根（16:00）；缺口前那段的持仓在段末 2021-02-26 23:00 按 end_of_data 平掉、盈亏计入该段；第二段权益从 10,000 起步；两种跑法的样本外 bar 数相同（2392）。**+20% 的价位跳变：登记缺口后 \|ret\| 最大 0.0019（不进任何一段的收益），不登记则 0.0198**（0.01 手持过缺口的 2%）。`load_known_gaps` 读到登记的缺口（时区口径与 bar 一致）。目标命令层面按折报分段、对账标为不适用，由实现者的 `test_in_fold_known_gap_resets_through_the_target_command` 覆盖（基线通过）。
- **`known_gaps` 条目非法（B4-2）**：主仓 `read_known_gaps` 抛 `ValueError`；编排器 `load_known_gaps` 返回 `[]`。见 MR1。
- **历史均值（B4-3）**：构造 12 个整月（672–744 根）+ 9 个 240 根 + 3 个 150 根 + 训练窗前只带一根锚的月份：先筛窗再算中位数 = (240+672)/2 = 456 → 门槛 228 → 3 个 150 根的月是薄月 → 完整月 21，模型报 3 条 `thin_month` 缺月；若先算中位数后筛窗（锚月也算进去）= 240 → 门槛 120 → 没有薄月 → 24。筛选顺序有后果（21 对 24），代码走的是对的那种。
- **薄桶输出（B4-4）**：`spread_summary` 在合成库上给出 24 小时逐小时表（3 点：5 天、275 个样本、p90 4e-5、薄桶、不可开；17 点：没有任何统计）、原缺桶 [17]、剔除的薄桶 [3]、可开 22 小时、回退 p90 = 6e-5、三个指纹与 tick 水位。
- **两套口径（B4-5）**：换种子 11（实现者的测试用种子 3）：两个路由单点的 G3 口径拼接序列与 `bt._stitch_oos_from_segments` **逐位相同**（26,726 根、9 折），N ∈ {81, 88, 303, 310} 下的 DSR 相等，B2 口径序列与它不同。
- **BuyHold（B4-6）**：买入持有的试次身份 `exits = [None, None]`，其余 `[2.0, 3.0]`，协议版本 `b2-round1-v3`；买入持有 9 折按窗内入场计 0 笔 → `pure_long` 为假，按窗内仍持仓计 9 笔，逐折带说明；成本分项按"窗内仍持仓"那套成交加总（佣金 0、点差 0.2778 > 0——入场点差在预热段付的，这一套能看见）。
- **谱系（B4-7）**：别的轮的研究 run 进起点（去重后 1），谱系部分 0（编排器不传谱系；见 S5）。

## 8. 评审方自己的定向变异。已验证（`…-mutations.txt`）

18 处，针对本轮新代码（唐奇安有限窗、折内缺口分段、续跑补关卡、G0 必要条件、历史均值的月筛选、两套口径、薄桶输出）；插件沿用第一轮的（每处替换必须恰好命中期望次数，没生效的不算数）。

| 编号 | 变异 | 结果 |
|---|---|---|
| X1 | `trend_target` 计时窗口多含一根（720 → 721） | 杀：`test_donchian_window_definition_timer_reset_priority_and_reentry` |
| X2 | `donchian_window` 不把对侧突破并进出场印 | **存活，等价变异**（BS ⟹ XL、BL ⟹ XS 恒成立，合并是冗余的） |
| X3 | `fold_runs` 的"窗内仍持仓"不含恰在测试窗首根出场的那笔（`>=` 改 `>`） | **存活，测试缺口**（边界） |
| X4 | `EntryGate` 不拦（缺口后立即可以开仓） | 杀：`test_fold_runs_reset_signals_atr_and_cross_gap_returns` |
| X5 | `fold_segments` 切口提前一根 | 杀：`test_fold_segments_split_at_known_gaps_only_inside_the_slice` |
| X6 | G3 口径少带测试窗首根之前的那一根 | 杀：`test_fold_returns_match_run_g3` |
| X7 | 续跑时已有的 run 也重写一条 | 杀：`test_resume_backfills_missing_diagnostic_gates_without_new_trials` |
| X8 | 首规格经济标准不过也不评估改进规格 | 杀：`test_improvement_spec_only_when_first_fails_its_dev_standard` |
| X9 | 开发段标准不再要求对照的 G0 通过 | 杀：`test_dev_standard_is_a_conjunction_of_g0_net_and_sharpe_diff` |
| X10 | 历史均值的 bar 数中位数把没有 bar 的月（0 根）也算进去 | **存活，测试缺口** |
| X11 | G3 口径的日收益按日求和而不是复合 | 杀：`test_daily_returns_compounded_and_sharpe_difference_daily_argument` |
| X12 | 薄桶摘要把薄桶小时标成可开 | 杀：`test_spread_summary_reports_coverage_removal_tradable_fallback_and_fingerprints` |
| X13 | 延迟一根变体其实没延迟 | 杀：`test_fold_variants_are_what_they_say` |
| X14 | spread-only 断言不看滑点事件小时 | **存活，测试缺口**（琐碎：`build_costs` 从不设事件小时） |
| X15 | 关卡补齐的条件写反（缺的不补、有的重写） | 杀：`test_resume_backfills…` |
| X16 | 重放分支不带已知缺口重算（有折内缺口时重放必然对不上） | **存活，测试缺口** |
| X17 | 诊断关卡从不落盘 | 杀：`test_tr2_n_and_dsr_are_identical_across_clean_run_replay_and_resume` |
| X18 | `post_gap` 标记恒为假 | 杀：`test_fold_segments_split…` |

被杀 13 处，存活 5 处：X2 是等价变异；X3、X10、X14、X16 是测试缺口（S8）。

## 9. 卫生与提交说明。已验证（`…-probes-hygiene.txt`）；读提交说明

用研究库 `meta.json` 里真实的 `server` / `login` / `source_root`（只读、不打印）去对本轮改动的 28 个 B2 文件（含实现者的 3 个变异存档文件与本轮文档）、评审记录与前三轮的 70 个探针存档、我这一轮的 24 个存档文件：出现次数 0。通用样式：本机用户目录、`mt5-prod`、`terminal64`、IPv4 字面量、调试断点、`src/` 里的 `print`、TODO / FIXME 都是 0 处；本轮文档里反引号引用的文件都存在；源码、脚本、测试里引用的测试文件都存在（上一轮的 TS6 已改）。超过 300 行的 9 个文件（`data` 330、`ledger` 431、`library` 412、`official` 369、`round1` 330、`runner` 632、`strategies` 315、`walkforward` 383、`b2_rehearse` 784）都带了行数说明（D71）。

- **提交说明与 diff**：`b8cd3f0` 的说明逐条对得上 diff（TR1–TR3、裁决六 A / B 节、TS1–TS7）；其中"彩排加库 B 上 4 个名额 × 7 个固定种子的 G0 阶段（旧状态机版在同样种子下不过）"的括号说得比代码多——旧版只跑了 1 个种子（S2）。`c90e1d8` 如实写了上一提交里彩排脚本的 NameError 与修法；`6ad5096`（彩排报告）、`ee36294`（变异存档）、`56d957b` / `2e97fa7`（草案页首归属说明）都与各自的 diff 相符。彩排报告里的数字与评审方的复核一致：库 A 带开关 7/8、自然继续路径 7/8、库 B 6/8 封存 0.35、库 B 上 4 个名额 × 7 个种子的 G0 全过（评审方 12 个种子也全过）；报告里"对照旧状态机版 {passed: false, window_violations: 1}"是单次运行，写得准确。

## 10. 必须改的项（合入前）

**MR1 `known_gaps` 条目非法时被当成"没有缺口"。** 严重度：合入前必须改。证据级别：已验证（B4-2）。位置：`src/mt5quant/research/iterate/runner.py:222-241`（`load_known_gaps`，`except (OSError, ValueError): raw = []` 在第 228–229 行）。

- 事实：主仓 `mt5data/quality.py` 的 `read_known_gaps` 对非法条目抛 `ValueError`，文档写明"宁可拒读也不静默丢弃"；编排器的 `load_known_gaps` 把 `(OSError, ValueError)` 一律吞成空列表，`run_round1` 接着按"已知数据缺口 0 处"跑下去，汇总的 `reconciliation_with_formal_g3.applicable` 会是 `true`。评审方在合成库的 meta 里放了一条 `end` 不是时间的记录：主仓函数抛错，编排器返回 `[]`。
- 为什么必须改：缺口清单是"折内分段复位"的唯一依据（裁决六 A 节），读错了的后果是整折不做分段复位、跳变进了收益、汇总还说能对账——这正是该规则要防的事。fail-closed 是这条规则在主仓那头的既定方向。
- 改法：`except` 只留 `OSError`（文件不存在 / 读不出来 → 没有键的情形主仓本来就返回空列表），`ValueError` 包成 `ProtocolError` 往上抛；加一条测试（meta 里一条非法条目 → `run_round1` 拒绝、不占位）。改动约 5 行。

没有阻断合入的项。

## 11. 建议项

- **S1 `probes_effective` 的 B2 侧处理。** 严重度：建议（主仓的抽样器是开轮前必须改的事，见第 5 节）。按固定规则 `no_route` 的名额号种子恰好只有 99 个有效探针；建议编排器用同一条补足规则把有效探针补到 100（或请求 110 个），继续报实际覆盖；不要把 99 设成失败条件。
- **S2 措辞：旧状态机版"在同样种子下不过"。** 严重度：建议。证据级别：已验证。草案 §4（第 48 行）与提交说明 `b8cd3f0` 的这句话读起来像 7 个种子都不过，而彩排 `g0_store_b` 阶段对旧版只跑了名额号种子这一个（`scripts/research/b2_rehearse.py:395`）；评审方 12 个种子的结果是 `trend_only` 3/12、`no_route` 6/12、两个路由 12/12。改成"旧状态机版在名额号种子下不过（换种子有时能过——所以它的通过不能说明窗口不变性成立）"反而更有力。
- **S3 彩排强制全槽下的封存判定。** 严重度：建议。证据级别：已验证（`…-probes-runner.txt` S4）。位置：`src/mt5quant/research/iterate/runner.py:503-507`（封存循环）。`--rehearse-all-slots`（真实入口拒绝这个开关）下，若首规格 G0 不过而改进规格的经济标准与 G0 都过，封存判定会给出改进规格：评审方在库 B 上把 `route_er035` 的 G0 改成不过（数字不动）、强制全槽 → 评估了 7 个名额、封存 `route_er050`。正式路径不会出现；但裁决六 B1 写的是"正式 G0 失败也不得递补 0.50"，彩排报告的"封存"列会出现递补，与规则的字面不一致。建议封存循环在 `decision.stopped` 的原因以 `g0_failed` 开头时不封存（彩排与正式同一规则），并补一条测试——实现者的 `test_tr1_forced_all_in_rehearsal_still_never_seals_a_g0_failure` 只覆盖了两个规格 G0 都不过的情形。
- **S4 `known_gaps` 不进试次身份。** 严重度：建议。证据级别：读码结论 + 实现者测试 `test_in_fold_known_gap_resets_through_the_target_command` 末尾的断言。同一份 bar 登记不登记缺口，`trial_key` 相同而结果不同（分段与不分段）；两遍之间缺口清单变了，重放会以"结果不一致"拒绝——能挡住，但拒绝的原因写错了方向。建议把 known_gaps 的规范化摘要并进数据指纹或身份。
- **S5 起点的谱系部分与对主仓私有属性的依赖。** 严重度：建议。证据级别：读码结论。`runner` 调 `primary_n_outside_round()` 时不传谱系，`lineage_n_dedup` 恒为 0——双谱系声明与读取工具是主会话的事（裁决六 A1、草案 §9-5），但 B2 这边现在没有接收它的入口；主会话定了声明格式后，编排器要从封存规格的卡读取谱系传进去。另外 `primary_n_outside_round` 用了 `Ledger._RUN_COLS_FOR_STATS` 与 `Ledger._dedup_n` 两个私有名字（`official.py:229-231`），主仓改名时 B2 会在运行时出错（不会静默）；建议请主会话在 `Ledger` 上开一个公开的 `primary_test_n(..., exclude_round=…)`，B2 改调它。
- **S6 `B2.dev_segment` 关卡对无路由对照自己的写法。** 严重度：建议。证据级别：读码结论。对照自己的那条关卡以"对照未评估"的口径写（`diff=None`，`passed=False`）；重放补写时 `results` 里已有对照自己，同一道会按 `diff=0` 写——`passed` 一样是假，只是 details 不同。现在补写只发生在 `B2.diagnostics` 上，实际不会触发；记一笔，免得日后把补写扩到这条时踩到。
- **S7 `trades_open` 的命名。** 严重度：建议。证据级别：读码结论。`fold_runs` 里 `trades_open` 的口径是"出场时间 ≥ 测试窗首根"（含窗内入场、窗内出场的那批，是 `trades` 的超集），不是字面的"窗内仍持仓"。断言与报告里叫"测试窗内仍持仓（含预热段入场）"会让人以为是另一批成交；建议改名或在文档字符串里写明是超集。
- **S8 测试缺口（评审方 18 处变异里存活的 4 处）。** 严重度：建议。证据级别：已验证（第 8 节）。
  - X16：有折内缺口的那一遍跑完后重放，没有任何测试覆盖——重放分支若忘了带 `known_gaps`（评审方的变异），重算会不分段、与台账里的结果对不上、命令以"结果不一致"拒绝（方向是 fail-closed，不会静默算错），但没有测试证明"带上缺口的重放核对一致"。建议给 `test_in_fold_known_gap_resets_through_the_target_command` 加一句重放断言。
  - X10：训练窗里整月没有 bar 的情形没有测试（中位数不该把 0 根的月算进去）；真实开发段若登记了整月缺口，这一条会起作用。
  - X3：恰在测试窗首根出场的成交算不算"窗内仍持仓"（`>=` 的边界）没有测试；影响面很小。
  - X14：`assert_spread_only` 对滑点事件小时的那一项没有测试。

## 12. 执行过的命令与约束

全部在被评审的工作树里执行；解释器是 `<工作区>\.venv\Scripts\python.exe`，`PYTHONUTF8=1`，一律带 `-B`。

- git 与列目录（只读）：`git fetch origin`、`status`、`log`（含完整提交说明）、`show --stat`、`diff --stat`、`diff --name-only`、`rev-parse`、`ls-tree`；`grep`、`sed`、`cat`、`wc`、`ls`、`cp`（把第一轮的变异插件与实现者的插件拷到评审临时目录）。
- pytest：合计 61 个进程，全部串行、一次一个。基线 9 个（带 pathprobe；03:51–04:07 UTC 跑完，停摆前已完成、不需要重跑）；变异存档抽查 30 个（另 4 处去掉 `-k` 跑整个文件）；评审方自己的变异 18 个。
- 探针（Python 进程）：基线驱动 1 次；`probe_donchian4.py` 2 次（第一次评审方自己的期望写错——构造的路径在 t+1 那根回落、同根建立空头，检查却要求为 0；D4-2 单独重跑 1 次确认）；`probe_g0probes4.py` 1 次；`probe_mutspot4.py` 1 次；`probe_runner4.py` 2 次（第一次评审方按试次键排序后的顺序去断言占位阶段，写错了；结果本身一致）；`probe_b4.py` 4 次（第一次数一个类的导入路径写错，后两次是评审方自己的对照构造不产生翻转，改成"12 个整月 + 9 个 240 根 + 3 个 150 根"后成立）；`probe_mut4.py` 1 次；路径归类、组装存档、卫生各 1–2 次。
- 研究库的读取（只读）：只有 `bars/XAUUSD/H1/meta.json`（卫生比对取 `server` / `login` / `source_root` 的值，不打印）。**没有读任何真实 bar、tick、parquet、sqlite**；探针里的数据全在合成库里，正式台账没有连过。
- 正式台账：没有连过。pathprobe 的记录在 `…-paths.txt`：基线 56 次 sqlite 连接 + 127 次 parquet 读取、续跑探针（两次运行）81 次连接、B 节探针（四次运行）6 次连接，全部在系统临时目录下；形如 `data/research/ledger` 的路径 0 个。（归类器把 1 条记成"系统临时目录之外"：那是一个文件对象的字符串形式，repr 里带着临时目录下的路径，不是真实路径。）唐奇安、探针数、变异抽查三个探针不开任何 sqlite 库、只读合成数据（变异抽查只起 pytest 进程）——没有单独的路径记录。
- 没有越出的各项：没有改实现、测试、脚本、文档（提交前 `git status` 里只有 `docs/reviews/` 下我自己的新文件）；变异都是内存替换，工作树不需要 `git checkout` 还原（提交前核对 `git status --porcelain` 为空）；没有 `pip install`；没有下载、连终端、`import MetaTrader5`、计划任务操作；没有碰 `mt5-prod`；没有跑完整测试套件，没有并行跑多个 pytest；评审期间工作树里没有新增 `.pyc`（`-B` 与 `PYTHONDONTWRITEBYTECODE=1`）。
- 只删除自己建的东西：评审临时目录（系统临时目录下）在提交之后整个删除；各探针自己建的合成库、沙盒、临时正式库在运行末尾经 `Sandbox.remove()` 自删；变异抽查的插件目录随驱动删除。没有建临时工作树。所有 Python 进程串行；最重的是唐奇安探针（约 29 分钟）与续跑探针（约 15 分钟）。
- 评审中途主会话与子代理被停了约 3 小时（04:10–07:03 UTC）；停下时基线已经跑完（输出完整），恢复后先复核了分支位置、工作树干净与没有残留进程，再继续。
- 提交与推送：本记录与探针存档提交在 `b2-iteration` 上，推 `origin/b2-iteration`；没有推 main，没有合入。
# B2 迭代线第五轮（增量）评审（对 `1845209` 与合并 `29bee63`）

- **评审对象**：分支 `b2-iteration` 顶 `29bee63`。B2 自己的改动是 `1845209`（按第四轮评审补 MR1 与建议 S1（B2 侧）/ S2 / S3：`runner.py`、`round1.py`、彩排脚本 docstring、草案 §4/§7、4 个新测试、红绿存档 2 个文件）；其后主会话合并 main（`29bee63`，无冲突）——main 上多了 T238（`dd0c8db`：主仓 `validation/lookahead.py::draw_probe_positions` 沿同一随机流补足到 probes 个不同位置，`run_g0` 记 `probes` / `probes_available` / `probes_run` 并对偏离 fail-closed）及若干与本分支无代码重叠的文档。评审时 HEAD 就是它，工作树干净；`origin/main` 是 `e5c0116`。合并提交尚未推送（`origin/b2-iteration` 在 `1845209`）。
- **方式**：读 `1845209` 的 diff、T238 的 `lookahead.py`、红绿存档与 4 个新测试；跑 `tests/test_iterate_round1.py` 全文件（两个互斥 `-k` 段）、`tests/test_t238_probe_sampler.py`、`tests/test_validation_lookahead.py`、`tests/test_iterate_features.py`；评审方 1 个探针（MR1 fail-closed 影子与正式两条路径、S3 真实评估、S1×T238 交互、死循环边界）。**只在合成数据上验证**；正式台账只在评审临时目录的临时库上经适配层试。
- **记录时间**：2026-12-01 12:20 UTC（取自系统时钟）。探针输出与脚本在 `docs/reviews/probes/2026-12-01-b2-iter1-round5-review-*`。
- **证据级别**：同前四轮。**评审不等于批准。**
- **结论：合入前必须改一项（MR2，改动小）；MR1、S1 的数字、S2、S3 都闭合；B2 侧补足代码建议删除。**
  - **MR2（合入前必须改）** 合并把 main 的 T238 带进来之后，`1845209` 新增的测试 `test_s1_probe_positions_are_topped_up_along_the_same_random_stream` 在分支上**红**：它第 1159 行断言 `draw_probe_positions(...)` 恰好 99 个——那是 T238 **之前**的行为；T238 之后主仓抽样器自己补足、恰返回 100 个。分支上不能留一个钉着已被主仓有意改变的行为的常红测试。
  - MR1 **闭合**（已验证）：非法条目 → `ProtocolError`，影子路径无占位无留痕（只有 header、`used()==0`）、正式路径 0 占位 0 run；读不出来（`PermissionError`）同样拒绝（比第四轮建议的更严、文档写明）；合法条目与缺键照常。
  - S3 **闭合**（已验证，真实评估）：强制全槽下候选 G0 失败 → 改进规格照评估（7/8）、自己达标（G0 过、经济标准过）、`sealed_routing_spec is None`、`stopped.reason = g0_failed:route_er035`。
  - S1 的数字**没有算错**（已验证）：合并后 `no_route` 的 `run_g0` 顶层 `probes=100 / probes_available=39142 / probes_run=100`，coverage `probes_requested=100 / probes_effective=100 / shortfall=False`——两套记录一致，没有重复计数。但 `topped_up_positions` **不是 0**（`no_route` 为 `[12579]`），见第 3 节：它记录的是 B2 仿真"首抽 100 个有放回采样里的缺额"，而主仓 T238 已经自己补足并检查了全部 100 个位置——B2 对补足位置的重算是重复劳动，且两边补到的位置不同（主仓 `rng.choice` 补到 [12584]，B2 的 `integers` 仿真补到 [12579]）。
  - S2 **闭合**（读码）：草案 §4 与彩排脚本 docstring 改成事实（名额号种子下不过、其余种子有时能过，附第四轮的 12 种子实测）。
  - 死循环**已修**（已验证）：值域 60 个位置、请求 100 → 补到穷尽为止（60 个、补 12）终止；值域非法 → ValueError。

## 第五轮（对 `1845209` 与合并 `29bee63`）

- **评审对象**：分支 `b2-iteration` 顶 `29bee63`。B2 自己的改动是 `1845209`（按第四轮评审补 MR1 与建议 S1（B2 侧）/ S2 / S3：`runner.py`、`round1.py`、彩排脚本 docstring、草案 §4/§7、4 个新测试、红绿存档 2 个文件）；其后主会话合并 main（`29bee63`，无冲突）——main 上多了 T238（`dd0c8db`：主仓 `validation/lookahead.py::draw_probe_positions` 沿同一随机流补足到 probes 个不同位置，`run_g0` 记 `probes` / `probes_available` / `probes_run` 并对偏离 fail-closed）及若干与本分支无代码重叠的文档。评审时 HEAD 就是它，工作树干净；`origin/main` 是 `e5c0116`。合并提交尚未推送（`origin/b2-iteration` 在 `1845209`）。
- **评审方式**：读 `1845209` 的 diff、T238 的 `lookahead.py`、红绿存档与 4 个新测试；跑 `tests/test_iterate_round1.py` 全文件（两个互斥 `-k` 段）、`tests/test_t238_probe_sampler.py`、`tests/test_validation_lookahead.py`、`tests/test_iterate_features.py`；评审方 1 个探针（MR1 fail-closed 影子与正式两条路径、S3 真实评估、S1×T238 交互、死循环边界），15 项检查全过。**只在合成数据上验证**，正式台账只在评审临时目录的临时库上经适配层试；一次只跑一个 pytest 进程（机器上有 Demo 观察运行与 PaperSoak）。
- **记录时间**：2026-12-01 12:20 UTC（取自系统时钟）。探针输出与脚本在 `docs/reviews/probes/2026-12-01-b2-iter1-round5-review-*`。
- **证据级别**：同前四轮。**评审不等于批准。**
- **结论：合入前必须改一项（MR2）；MR1、S1 的数字、S2、S3 都闭合；B2 侧补足代码建议删除。**
  - **MR2（合入前必须改）** 合并把 main 的 T238 带进来之后，`1845209` 新增的测试 `test_s1_probe_positions_are_topped_up_along_the_same_random_stream` 在分支上**红**：它第 1159 行断言 `draw_probe_positions(...)` 恰好 99 个——那是 T238 **之前**的行为；T238 之后主仓抽样器自己补足、恰返回 100 个。分支上不能留一个钉着已被主仓有意改变的行为的常红测试。
  - MR1 **闭合**（已验证）：非法条目 → `ProtocolError`，影子路径无占位无留痕（只有 header、`used()==0`）、正式路径 0 占位 0 run；读不出来（`PermissionError`）同样拒绝（比第四轮建议的更严、文档写明）；合法条目与缺键照常。
  - S3 **闭合**（已验证，真实评估）：强制全槽下候选 G0 失败 → 改进规格照评估（7/8）、自己达标（G0 过、经济标准过）、`sealed_routing_spec is None`、`stopped.reason = g0_failed:route_er035`。
  - S1 的数字**没有算错**（已验证）：合并后 `no_route` 的 `run_g0` 顶层 `probes=100 / probes_available=39142 / probes_run=100`，coverage `probes_requested=100 / probes_effective=100 / shortfall=False`——两套记录一致，没有重复计数。但 `topped_up_positions` **不是 0**（`no_route` 为 `[12579]`），见 5.3：它记录的是 B2 仿真"首抽 100 个有放回采样里的缺额"，而主仓 T238 已经自己补足并检查了全部 100 个位置——B2 对补足位置的重算是重复劳动，且两边补到的位置不同（主仓 `rng.choice` 补到 [12584]，B2 的 `integers` 仿真补到 [12579]）。
  - S2 **闭合**（读码）：草案 §4 与彩排脚本 docstring 改成事实（名额号种子下不过、其余种子有时能过，附第四轮的 12 种子实测）。
  - 死循环**已修**（已验证）：值域 60 个位置、请求 100 → 补到穷尽为止（60 个、补 12）终止；值域非法 → `ValueError`。

### 5.1 MR1：known_gaps fail-closed。已验证（`…-round5-review-probes.txt` P1）

`load_known_gaps`（`src/mt5quant/research/iterate/runner.py:225-243`）的 `except` 现在两条都往上抛：`ValueError`（主仓对非法条目"宁可拒读"）包成 `ProtocolError`；`OSError`（meta 读不出来）也包成 `ProtocolError`——比第四轮建议的"只留 OSError 当没有键"更严，模块文档写明了理由（缺口清单是折内分段复位的唯一依据，拒绝猜测）。实测：合成库 meta 里放一条 `end` 不是时间的记录 → `load_known_gaps` 抛 `ProtocolError`；影子路径 `run_round1` 拒绝、无占位、无留痕（台账只有 header、`used()==0`）；正式路径（临时库）同样拒绝、0 占位 0 run——拒绝发生在任何留痕与占位之前。合法条目照常读取、没有键照常返回空列表。红存档的红因正对：`Failed: DID NOT RAISE ProtocolError`（父提交 `f6e99bc` 上，`tests/test_iterate_round1.py:1109`）。另两例的红因也对（S3：`assert 'route_er050' is None`；S1：两个新函数 ImportError）。红绿驱动本身脱敏正确（用户目录 → `<home>` 等），红段如实记了"已跟踪文件有未提交改动"（TDD 形态）。

### 5.2 S3：G0 失败停止推进后不封存。已验证（P2，真实评估）

`runner.py:513-518`：封存循环前先看 `decision.stopped` 的原因是否以 `g0_failed` 开头，是则不封存；`sealing_rule` 串写明 "no sealing once a G0 failure stopped the routing line"。评审方用**真实** `evaluate_slot`（库 A 2019 起、临时正式库、彩排强制全槽 + 把 `route_er035` 的 G0 改成不过、数字不动）：改进规格照评估（7 个名额、`used 7/8`）、它自己的开发段标准通过（G0 过、净收益与夏普差都过），`sealed_routing_spec is None`、`stopped.reason = "g0_failed:route_er035"`。第四轮的问题（彩排报告的封存列出现递补）闭合。新测试 `test_s3_forced_all_never_seals_when_the_first_spec_failed_g0` 用替身钉住同一行为，在本轮全文件跑里通过。

### 5.3 S1×T238：合并后两者叠加的行为。已验证（P3，真实 `evaluate_slot`）

合并前 `1845209` 的设计：B2 不改主仓抽样器，`round1` 自带 `probe_positions_topped_up`（沿同一随机流继续抽、补满 probes 个不同位置）与 `complete_g0_coverage`（对补到的位置逐一截窗重算，coverage 记 requested / effective / topped_up_positions / topped_up_checked / shortfall）。合并后主仓 T238 的 `draw_probe_positions` 自己做了同一件事（首抽 probes 个、不足 `min(probes, 值域)` 时对尚未抽到的位置 `rng.choice` 无放回补抽），且 `check_window_invariance` 与 `run_g0` 两处都有守卫：实际个数 ≠ `min(probes, 可用位置数)` 即抛错。实测（库 A 开发视图、40,365 根、回看 1224）：

| 记录 | `no_route`（首抽 99 个不同） | `trend_only`（首抽 100 个不同） |
|---|---|---|
| `run_g0` 顶层（T238）：probes / available / run | 100 / 39142 / 100 | 100 / 39142 / 100 |
| coverage（B2）：requested / effective / shortfall | 100 / 100 / False | 100 / 100 / False |
| coverage：topped_up_positions（checked） | [12579]（1） | []（0） |

- **没有把数算错、没有重复计数**：`probes_effective`（B2 仿真补足后的不同位置数）= 100 = 主仓 `probes_run`；shortfall 正确为 False。G0 通过。
- **`topped_up_positions` 不是 0**（回答送审问题）：它记录的是 B2 仿真"首抽 100 个有放回采样里的缺额"，不是"B2 在 `run_g0` 之外新增检查的位置"。主仓 T238 之后 `run_g0` 已经检查全部 100 个位置，B2 对 [12579] 的截窗重算是**重复劳动**（同一判据：截窗末位与全历史比对、同容差）。无覆盖缺口（B2 自己查了它），也无计数错误。
- **两份补足已经分叉**：主仓补抽用 `rng.choice(remaining, replace=False)`（确定性、无放回），B2 仿真用继续 `rng.integers(lo, hi+1, 1)` 抽到新位置为止——同一条流的**前 100 抽**相同，之后分叉；本机实测主仓补到 [12584]、B2 仿真补到 [12579]。也就是说 B2 重算的那个位置（12579）**不在**主仓 `run_g0` 检查的 100 个位置里（主仓查的是 12584）——不是缺口（B2 自己查了它），但 coverage 的"补足"叙事与主仓的检查集合已经对不上。
- **死循环已修**（P5）：`reachable = min(probes, hi−lo+1)`；值域 60 个位置、请求 100 → 返回全部 60 个、不再多抽（终止）；值域非法 → `ValueError`。`complete_g0_coverage` 的值域不足分支如实标 `shortfall=True`（实现者的单元测试与评审方探针都过）。
- 另一处差别，记一笔不另立条：`complete_g0_coverage` 的比对用 `np.isclose`（NaN ≠ NaN），主仓 `check_window_invariance` 把 NaN 与 NaN 视为相等——现有 7 个名额的信号是整数目标、不会是 NaN，无实际影响；若日后有 NaN 信号的策略，两边判据会不一致。

### 5.4 MR2（合入前必须改）：合并后新增测试红；B2 侧补足建议删除

**MR2-a 红测试。** `tests/test_iterate_round1.py:1159`（`test_s1_probe_positions_are_topped_up_along_the_same_random_stream`）断言 `len(draw_probe_positions(lo, hi, n, seed_no_route)) == 99`——钉的是 T238 **之前**的行为。合并之后主仓抽样器自己补足、恰返回 `min(probes, 值域)` = 100 个，这条断言 `assert 100 == 99` 失败。本轮实测：`tests/test_iterate_round1.py` 两个 `-k` 段合起来 55 例中 **1 红**（就是它；其余 54 过：快速段 49 过、端到端与对账段 5 过）。这是 `1845209` 与 T238 合并的直接交互后果——测试与实现写下的同一周，主仓把被钉的行为改掉了。分支上不能留一个与主仓冻结模块故意相悖的常红测试；`origin/b2-iteration` 还停在 `1845209`（合并提交未推），推送之前应当修。

**MR2-b（同一次修）：B2 侧补足已成主仓实现的第二份拷贝，建议删除。** 回答送审问题"留着作绊线还是删掉"：**删掉**（`probe_positions_topped_up` 整个函数；`complete_g0_coverage` 保留一个薄壳——把主仓 `run_g0` 顶层已有的 `probes` / `probes_available` / `probes_run` 转记进 coverage、`shortfall = probes_run < probes`，不再自己仿真补足、不再重算）。理由：

1. **主仓的守卫比 B2 的绊线更强**：抽样器回归时主仓是**拒绝**（`check_window_invariance` 与 `run_g0` 两处 RuntimeError，fail-closed），B2 的补足是**把少跑静默补掉**——回归发生时主仓的版本会把问题顶出来，B2 的版本会把它掩盖在 coverage 字段里。
2. **两份算法必然漂移，且已经漂了**：同一周内两边补到的位置已经不同（[12584] 对 [12579]），测试已经被合并弄红一次。留着第二份拷贝，每次主仓动抽样器都要再对齐一遍。
3. 补足后的有效探针数由主仓 fail-closed 保证（少跑即抛错），B2 重算补足位置不再增加任何覆盖。

要留的：`shortfall` 标记（值域整个不足 `probes` 个位置时 `probes_run = probes_available < probes`，主仓如实记录但不标——B2 的 shortfall 汇总标记仍有价值）；草案 §7 里"编排器自己的 G0 已按同一条规则沿同一条随机流补足……coverage 记 topped_up_positions / topped_up_checked"一句随删除改成"有效探针由主仓抽样器补足并 fail-closed（T238），编排器转记 probes / probes_available / probes_run 并标 shortfall"。配套把 MR2-a 的测试改成钉合并后的行为：`draw_probe_positions` 恰返回 `min(probes, 值域)` 个不同位置、首抽 99 的名额号种子补到 100、缺一个即抛错。改动合计约 40 行（删 50、加 15、改测试与文档）。

### 5.5 S2 措辞。已验证（读码）

草案 §4 与彩排脚本 `stage_g0_store_b` 的 docstring 都改成事实："旧状态机版（B1 同式）在**名额号种子**下不过、其余种子下有时能过（第四轮评审用 12 个种子实测：trend_only 3/12、无路由 6/12、两个路由 12/12；彩排对旧版只跑了名额号种子这 1 个）——所以状态机版的通过不能说明窗口不变性成立"。与第四轮评审的实测一致，不再夸大。

### 5.6 其余核对

- **红绿存档**（`…-round5-redgreen.txt` / `.py`）：红段在父提交 `f6e99bc` 上 4 例全红、红因各对（MR1 未抛 / S3 封存了 0.50 / S1 两函数 ImportError）；绿段 4 例全过；全文件复跑按两个互斥 `-k` 段串行完成（与本轮实测的运行方式相同）。驱动只允许 `tests/test_iterate_*.py`、输出脱敏（用户目录 → `<home>` 等）。
- **测试面**（本轮实测，HEAD = `29bee63`）：`tests/test_iterate_round1.py` 55 例 = 54 过 1 红（MR2-a）；`tests/test_t238_probe_sampler.py` 9 过；`tests/test_validation_lookahead.py` 29 过；`tests/test_iterate_features.py` 59 过（直接用 `run_g0` 的用例在 T238 后全过——有限窗定义对任何探针集合都恒等，主仓补足不改变结论）。
- **卫生**：`1845209` 触及的 7 个文件里真实标识、本机路径、`mt5-prod`、`terminal64`、TODO / FIXME 都是 0 处；红绿存档的脱敏核对过。提交说明逐条对得上 diff；"第一版死循环已修"如实在提交说明里写了。

### 5.7 必须改与建议

- **MR2（合入前必须改）**：见 5.4。a) 修红测试（钉 T238 之后的行为）；b) 删 B2 侧补足的第二份实现、coverage 改转记 + shortfall、草案 §7 对应一句改掉。a 是必须的（分支上不能留常红测试）；b 强烈建议与 a 同一个提交做——只修测试不删实现，会把"两份补足"的漂移面留在线上。
- **S9（建议）**：`complete_g0_coverage` 的比对判据与主仓差在 NaN（主仓 NaN==NaN 视为相等，B2 用 `np.isclose`）。若 5.4-b 采纳（删除重算），这一条自然消失；若保留，把判据改成与主仓同一行。
- **S10（建议）**：合并提交 `29bee63` 还没推（`origin/b2-iteration` 在 `1845209`）。MR2 修完连同合并提交一起推。

### 5.8 执行过的命令与约束

全部在被评审的工作树里执行；解释器 `<工作区>\.venv\Scripts\python.exe`，`PYTHONUTF8=1`，一律 `-B`。

- git（只读）：`fetch`、`status`、`log`、`show --stat` / `show`（`1845209`、`dd0c8db`、`29bee63`）、`diff 1845209..29bee63`（限定 B2 路径，为空）、`rev-parse`；`grep`、`sed`、`cat`、`wc`、`ls`、`cp`、`mkdir`。
- pytest 6 个进程，串行、一次一个：`-k "mr1_illegal or s3_forced_all_never_seals or s1_probe_positions or s1_g0_coverage"`（12s，3 过 1 红）；round1 快速段 `-k "not end_to_end and not reconciles and not in_fold_known_gap and not equals_formal"`（422s，49 过 1 红）；端到端段 `-k "end_to_end or reconciles or in_fold_known_gap or equals_formal"`（311s，5 过）；`tests/test_t238_probe_sampler.py`（3.5s，9 过）；`tests/test_validation_lookahead.py`（12s，29 过）；`tests/test_iterate_features.py`（95s，59 过）。
- 探针：`probe_r5.py` 4 次（前 3 次是评审方自己的探针 bug：用了已关闭的台账句柄查 `used()`、漏 `import pandas`；最后一次全绿，15 项检查、100s，含一次真实评估约 26s 与两个名额的真实 `evaluate_slot`）。
- 只在合成数据上验证：没有读任何真实 bar、tick、parquet、sqlite（正式库只在评审临时目录的临时库上经适配层试）；没有改工作树里的任何文件（探针与测试都不落盘到工作树；提交前 `git status --porcelain` 为空）；没有 `pip install`、下载、连终端、`import MetaTrader5`、计划任务操作；没有碰 `mt5-prod`；机器上有 Demo 观察运行与 PaperSoak，pytest 全程一次一个进程。
- 只删除自己建的东西：评审临时目录（系统临时目录下）在提交之后整个删除；探针的沙盒自删。最重的是 round1 快速段（7 分钟）。
- 提交与推送：本节追加进 `docs/reviews/2026-12-01-b2-iter1-round4-review.md`、探针存档新增 `docs/reviews/probes/2026-12-01-b2-iter1-round5-review-*`，提交在 `b2-iteration` 上，推 `origin/b2-iteration`；没有推 main，没有合入。

## 第六轮（对 `5693b15`）

- **评审对象**：MR2 的修复提交 `5693b15`（父 `63e4fc3`，已推同名分支）。只看这一个提交的 diff 与它与 T238 的交互。评审时 HEAD 就是它，工作树干净。实现者已停；本轮没有改任何工作树文件，变异没有做（不需要：本轮没有新逻辑，只有删除与转记）。
- **方式**：读 diff；对 `63e4fc3` 与 `5693b15` 的 `tests/test_iterate_round1.py` 做逐函数块比较（46 块对 47 块）；跑 `tests/test_iterate_round1.py` 全文件（两个互斥 `-k` 段，一次一个 pytest 进程）；一次实时抽查（真实 `evaluate_slot` 两个名额 + shortfall 分支确认）。只在合成数据上验证。
- **记录时间**：2026-12-01 13:40 UTC（取自系统时钟）。存档在 `docs/reviews/probes/2026-12-01-b2-iter1-round6-review-*`。
- **证据级别**：同前几轮。**评审不等于批准。**
- **结论：PASS（第五轮的 MR2 闭合，没有新的必改项）。** 两条建议（S11、S12）都不拦合入。

### 6.1 MR2-a：旧测试换成钉 T238 之后行为的测试。已验证（读码 + 全文件跑 + 逐函数块比较）

- 删除：`test_s1_probe_positions_are_topped_up_along_the_same_random_stream`（断言 `draw_probe_positions` 恰 99——T238 前的行为）、`test_s1_g0_coverage_marks_shortfall_and_checks_topped_up_positions`（引用已删除的补足字段）。
- 新增三条：`test_s1_probe_sampler_is_t238_topped_up_and_fail_closed`（恰 `min(probes, 值域)` 个不同位置；`no_route` 名额号种子首抽 99、补到 100、首抽位置一个不少；`trend_only` 与两个路由首抽即 100；值域 60 请求 100 返回全部 60；`probes=0` 与空区间返回空）、`test_s1_run_g0_records_probes_available_and_run`（`run_g0` 顶层记 `probes` / `probes_available` / `probes_run = min(100, 可用)`）、`test_s1_g0_coverage_transcribes_run_g0_and_marks_shortfall`（薄壳转记：requested / available / effective、`shortfall = probes_run < probes` 的正例与反例、缺顶层记录时 effective 回退 0 并如实标 shortfall 不猜、不覆盖窗口违规判定、种子规则不变）。
- **"误删 7 个函数已原样恢复"核实成立**：逐函数块比较（46 块对 47 块）——只在 a 的两条就是被删的旧 S1 测试，只在 b 的三条就是新 S1 测试；**其余 44 个函数块逐字节相同**，尾部函数名序列一致。对 `63e4fc3` 的 diff 里除 S1 块外没有别的测试函数改动。
- 文件里另有一处非 S1 的改动：`_assert_mechanically_complete` 的两条 coverage 断言改成新形状（`probes_requested == 100`、`probes_effective == 100 == probes_run == summary` 转记值、`shortfall is False`、`probes_available ≥ 100`）。这是 coverage 字典形状随 MR2-b 改变的必要跟随，属同一修复范围；逐行核过，没有放宽（旧断言 `≥ 90` 改成 `== 100`，更严）。

### 6.2 MR2-b：删第二份补足实现，`complete_g0_coverage` 改薄壳。已验证（读码 + 实时抽查）

- `probe_positions_topped_up` 整个函数已删；全仓库只剩 docstring 里"已删"的说明与一条测试断言 topped_up 字段不存在。`complete_g0_coverage` 现在只做转记：`probes_requested = g0["probes"]`、`probes_available`、`probes_effective = g0["probes_run"]`、`shortfall = probes_run < probes`（含 `shortfall_note`）、不读 bars/strategy/params（签名保留、`del` 掉，调用方不变）；不再仿真补足、不再重算截窗——第五轮 S9 的 NaN 判据差别随之消失。窗口违规与通过判定原样保留（测试钉住"转记不碰窗口判定"）。
- 实时抽查（真实 `evaluate_slot`，库 A 开发视图）：`no_route` 与 `trend_only` 的 `run_g0` 顶层 `100 / 39142 / 100`，coverage `100 / 39142 / 100`、`shortfall=False`、无 topped_up 字段、`probes_effective == probes_run`。shortfall 分支在真实开发视图上不会发生（值域不足 = 数据不足，凑不出 24 个月的训练窗，`evaluate_slot` 会先拒绝），由单元测试用构造的 `run_g0` 字典覆盖（正例、反例、缺顶层记录三种都钉住）。
- 草案 §7 与汇总 `G0_NOTE` 同步改成"转记 + shortfall"的说法；第五轮 5.3 的分叉问题随删除消失。
- 一处保留的函数：`g0_coverage`（种子规则说明 + seed 字段）不再被 src 调用，只剩测试用它核对种子规则；seed 信息在 `run_g0` 顶层仍有。无影响，记一笔。

### 6.3 红 / 绿存档。已验证（读码 + 亲自复算）

- 红段一（MR2-a）：父提交 `63e4fc3` 上旧断言 `assert 100 == 99` 失败——与本轮我在合并提交 `29bee63` 上实测的红完全同因，正对。
- 红段二（MR2-b）**与标签不符**：标签写"旧 S1 测试原样（含对 `probe_positions_topped_up` 的导入）在删除后的代码上 ImportError"，但存档的输出是又一次 `assert 100 == 99`（与红段一相隔 4 秒、同一独立红测文件）——那个独立文件里没有对已删函数的导入，删代码不会让它 ImportError。红本身成立（旧测试在改动后必然红），评审方也独立核实了删除确实发生（grep：函数与 topped_up 字段只存在于说明性文字与"断言不存在"的测试里）；但"ImportError"这一段没有按标签跑出来。**建议（S11，不拦合入）**：把红段二的标签改成与输出一致（"旧断言在删除后的代码上仍 `assert 100 == 99`——旧测试已是死代码"），或补一段真正带导入的 ImportError 输出。
- 绿段：全文件 56 例分两个互斥 `-k` 段——与评审方本轮实测一致（51 + 5，全过）。

### 6.4 测试面（本轮实测，HEAD = `5693b15`）

`tests/test_iterate_round1.py` 全文件 56 例 = 56 过 0 红（快速段 51 过 7:22、端到端与对账段 5 过 5:21；一次一个 pytest 进程）。其余文件本轮未跑（`5693b15` 没有触碰它们的实现：`data`、`ledger`、`official`、`spread_input`、`stats`、`evaluator`、`walkforward`、`features` 无 diff；第五轮已验 `t238` 9 过、`lookahead` 29 过）。

### 6.5 建议与结论

- **S11（建议，不拦合入）**：红段二标签与输出不符（见 6.3），改标签或补一段真正带导入的 ImportError 输出。
- **S12（建议，不拦合入）**：`g0_coverage` 在 src 侧已无调用方（只剩测试用）；要么删掉、要么在 docstring 注明"仅种子规则说明，覆盖记录以 `run_g0` 顶层为准"。
- **结论：PASS。** MR2 闭合；`5693b15` 之后分支上没有已知的必改项。B2 对第四轮 MR1、S1–S3 与第五轮 MR2 的处置全部核完；分支可以送 codex 做 A1 预审（材料清单见 6.6）。

### 6.6 给 A1 材料审核人的"必须钉住的点"

以下各条是 B2 分支上已经落地的机制，A1 预审时应逐条**钉住**（核材料里有、数字对得上、且没有被后续改动绕开）；每条附分支上的证据位置。

1. **唐奇安重新锚定（重新预注册的策略定义）**。唐奇安 20/4 是有限窗规格：计时起点 = 最近一根突破印（持有期间新的突破印**重新锚定** 720 根计时——与 B1 状态机"从首次突破起算"的唯一行为差别）；出场印复位、满窗复位、再入只认新突破印、同根 BL 兼 XS。可证明回看界 1200（声明 1224）。核：草案 §4（`docs/research/b2-prereg-draft-round1-2026-11-30.md`）的定义与代码 `src/mt5quant/research/iterate/library.py::trend_target` / `donchian_window`、`strategies.py::DonchianTrend` 逐字一致。分支证据：第四轮评审实测"旧状态机 + 重新锚定 ≡ 新定义（13 条路径逐位相同）"、库 A/B 逐位置穷举一致、12 种子正式 `run_g0` 48/48、库 B 反例（旧状态机名额号种子下 1 处不过）保留为回归保护。**A1 要钉**：预注册的就是这个含重新锚定的定义，不要与 B1 状态机混同；与 B1 的差别只有这一处、已在草案 §4 声明。
2. **probes_effective / T238 叠加后的最终形态**。主仓 `validation/lookahead.py::draw_probe_positions` 沿同一随机流补足到恰 `min(probes, 可用位置数)` 个不同位置；`check_window_invariance` 与 `run_g0` 两处 fail-closed（实际个数偏离即 RuntimeError）；`run_g0` 顶层记 `probes` / `probes_available` / `probes_run`。B2 侧（`round1.complete_g0_coverage`）只转记进 coverage 并标 `shortfall = probes_run < probes`，**没有第二份补足实现**（第五轮 MR2-b 删除；分叉实证：主仓补 12584、B2 仿真曾补 12579）。按固定规则（种子 = `crc32(名额号)`）`no_route` 首抽 99、补足后 100。**A1 要钉**：`probes_run == 100`（或如实 shortfall）、`bt gate` 的 G0 结果字典里 probes/available/run 三个数都在、种子规则固定不换种子；正式卡用正式卡号派生种子（编排器自己的 G0 用名额号种子、只是诊断）。
3. **MR1：known_gaps fail-closed**。`runner.load_known_gaps` 对 `ValueError`（主仓对非法条目拒读）与 `OSError` 都抛 `ProtocolError`；拒绝发生在任何留痕与任何占位之前（影子与正式两条路径的测试都断言 `used()==0`）。缺口清单是折内分段复位的唯一依据（`walkforward.fold_runs` 按缺口分段、缺口后 200 根不开仓、跨缺口价位跳变不进收益）。**A1 要钉**：主会话交付的物理开发视图里 known_gaps 清单本身的质量（条目合法、覆盖完整）——代码只能拒读非法条目，不能发现"漏登记"的缺口；有折内缺口的折不能再与正式 G3 逐位对账（汇总已标 `reconciliation_with_formal_g3.applicable`）。
4. **续跑补关卡（裁决六 A 节）**。成功 run 落盘后、三条诊断关卡（`B2.g0`、`B2.dev_segment`、`B2.diagnostics`）写全前中断 → 续跑按 `gates_of` 补写缺的关卡，不新增 run、不占名额；全 completed 后诊断关卡缺失 → 重放补写。第四轮评审在真实评估下验证了四个中断位置（评估中 KeyboardInterrupt → started；run 后关卡 0 条；1 条后；诊断关卡前），续跑/重放后每 run 三条关卡、无新 run、N/DSR 与干净跑相同。**A1 要钉**：沙盒证明材料里要有这几种"关卡缺口"情形各一次，且补写不重写已有关卡。
5. **N 的起点不含本轮自己的 run（TR2）**。`OfficialTrialLedger.primary_n_outside_round()`：轮次内跨轮去重（`round_id ≠ 本轮`）+ 延续谱系轮外历史，按正式键取一次去重并集；本轮非 voided 占位与 74/296 由编排器另加，`N_eff = max(2, N)`。干净跑/续跑/重放起点相同；每名额诊断（两个 N 下的 DSR、N 组成）落 `B2.diagnostics` 关卡（影子 trial_diag 行），重放时与重算逐项核对、不一致即拒绝；两遍之间正式 N 变了 → 拒绝。**A1 要钉**：N 的三部分分别对账、74 与 296 并列不相加；谱系部分——编排器现在传空谱系（`lineage_n_dedup = 0`），双谱系声明与读取工具在主会话侧（草案 §9-5、§10），材料里要如实写明这一现状。
6. **双口径对账（裁决六 B8）**。G3 口径与正式 `run_g3` / `bt._stitch_oos_from_segments` 是同一个 pandas 调用，两个路由单点在合成沙盒逐折逐时刻逐位对账（换种子复验过）、两个 N 下 DSR 相等；B2 口径只报开发段标准、不与正式 G3 对账；G3 口径比较栏按日复合（`stats.daily_returns_compounded`）；有折内缺口时标"不能逐位对账"。**A1 要钉**：对账适用性标记、两套口径下开发段标准并列报告、分歧处理按 B8（B2 失败/G3 通过 → 按 B2 失败走预写顺序；B2 通过/G3 失败 → 保留封存结果与分歧标记，不改分母、不重选）。
7. **G0 是封存与推进的前提（TR1 / S3）**。开发段标准 = 净收益 > 0 ∧ 日净夏普差 > 0 ∧ 本名额与对照的 G0 都通过；对照 G0 不过 → 整轮停止（只评对照）；候选 G0 不过 → 不封存、不递补 0.50、其余诊断名额照评；任何 `g0_failed:*` 停止后不封存（第五轮 S3 补的）。**A1 要钉**：封存判定、改进规格评估条件、停止原因三处都要看到 G0 必要条件；编排器自己的 G0 只是诊断、不是正式 bt gate 的预演（TS3）——正式 V3 的 G0 由 bt 对正式卡运行、有否决力。
8. **（背景）既往暴露与证据等级**。全部名额是既往暴露后的延续开发（74/296 并列不相加）；开发滚动 OOS 是预注册的开发判定、两年段是有否决力的历史复核（一次、一个冻结胜者）、独立确认只来自 G5 与冻结后前向。A1 预审时核披露文档与草案 §7 的口径没有被后续提交改动。

### 6.7 执行过的命令与约束

全部在被评审的工作树里执行；解释器 `<工作区>\.venv\Scripts\python.exe`，`PYTHONUTF8=1`，一律 `-B`。

- git（只读）：`fetch`、`status`、`log`、`show --stat` / `show`（`5693b15`）、`diff 63e4fc3..5693b15`（含逐函数块比较——用 `git show 63e4fc3:…` 与 `5693b15:…` 导出后在系统临时目录比对）；`grep`、`sed`、`python -c ast.parse`。
- pytest 2 个进程，串行、一次一个：round1 快速段 `-k "not end_to_end and not reconciles and not in_fold_known_gap and not equals_formal"`（442s，51 过）、端到端段 `-k "end_to_end or reconciles or in_fold_known_gap or equals_formal"`（321s，5 过）——全文件 56 例全过。
- 实时抽查：1 段 Python（非 pytest），真实 `evaluate_slot` 两个名额（`no_route`、`trend_only`）+ shortfall 分支确认（用截短的 bars 确认该分支在真实开发视图上不可达、由单元测试覆盖）；沙盒自删。
- 只在合成数据上验证；没有读任何真实 bar、tick、parquet、sqlite（正式台账没有连过）；没有改工作树里的任何文件（实现者已停，本轮零写入，提交的只有 `docs/reviews/` 下我自己的文件）；没有 `pip install`、下载、连终端、`import MetaTrader5`、计划任务操作；没有碰 `mt5-prod`；pytest 一次一个进程（机器上有 Demo 观察运行与 PaperSoak）。
- 提交与推送：本节追加进 `docs/reviews/2026-12-01-b2-iter1-round4-review.md`、存档新增 `docs/reviews/probes/2026-12-01-b2-iter1-round6-review-*`，提交在 `b2-iteration` 上，推 `origin/b2-iteration`；没有推 main，没有合入。

## 第七轮（对 `efe55be`；T240 四项"合入前改"的处置）

- **评审对象**：分支 `b2-iteration` 顶 `efe55be`，范围 `5eb01d7..efe55be`：合并 main（`a61d25a`，带入 A1 预审裁决 `docs/reviews/2026-12-01-b2-a1-prereview-codex-ruling.md` 与 P 线文档，与本分支代码无重叠）+ 四项修复（`47a09ae` 延迟档段内生成、`564ecd8` 缺月表按窗口枚举、`19034b2` 真实入口冻结规格、`8525d3b` 推进判定核实跑 ≥ 100）+ 收尾（`e8c57e9` S11 红段二标签更正、S12 删除无调用方的 `g0_coverage`、`_out` 替身补 `probes_run`）+ 新的 D67 报告（`efe55be`）。评审时 HEAD 就是它，工作树干净。实现者已停；本轮工作树零写入。
- **方式**：对照裁决 A 节"合入前改"四行逐条核（读 diff + 跑测试 + 评审方 1 个证伪探针）；跑 `tests/test_iterate_round1.py` 全文件 65 例（两个互斥 `-k` 段）、`tests/test_iterate_features.py`、`tests/test_iterate_official.py`，一次一个 pytest 进程（机器上有 Demo 观察运行与 PaperSoak）。**只在合成数据上验证**；正式台账没有连过；工作树只读。
- **记录时间**：2026-12-02 00:05 UTC（取自系统时钟；评审跨 12-01 15:46 – 12-02）。存档在 `docs/reviews/probes/2026-12-01-b2-iter1-round7-review-*`。
- **证据级别**：同前几轮。**评审不等于批准。**
- **结论：四项"合入前改"全部闭合，没有新的必改项；`efe55be` 可以按 T240 合入 main**（送正式 A1 仍按裁决 B 节九步清单，与合入无关）。两条建议（S13、S14）与一条 CI 备注（绑定 `efe55be` 的后续小提交待一句增量确认）都不拦合入。

### 7.1 T240 项 1：缺口后的延迟目标。已验证（`…-round7-review-probes.txt`，评审方自己的两份输入）

- **修复**（`47a09ae`，`round1._fold`）：延迟档不再整帧生成目标（旧代码 `values_full = runner.generate_signals(bars)` 覆盖整份开发视图，缺口后的段按 `values[start:stop]` 切——段后第 201 根（禁入 200 根）之后的延迟目标仍继承段前行情：唐奇安通道 480 根、突破印记忆 720 根都能越过缺口）。新代码按 `fold_segments` 的段界**在段内**生成目标、段内移一根（`values_delay`），再交给 `fold_runs`（shift=0）——与基础/压力档一致（它们由 `fold_runs` 在段内跑策略生成信号）。
- **裁决的验收是"段后行情相同、只改段前行情的两份合成输入"**。实现者的测试用了一组（缺口 2021-06→07，正弦 + 偶发 −8 扰动段前；窗口选 `test_start ≥ 缺口尾` 的首折——该折的段前段整段在测试窗之前，所以全长 OOS 比较与段后比较等价）。评审方换了一组自己的输入（缺口 2021-02→03，种子 777，余弦 + 偶发 +11 扰动段前；窗口取含缺口的折 [2021-01→2021-07)，其段前段含 2021-01-01→01-29 的 OOS 行情——那段两份输入本来就不同，比较只对**缺口后段**）：
  - **旧实现抓得住**：整帧生成 → `fold_runs(values=…, shift=1)`，两份输入的缺口后段延迟 OOS **2112 根里 1161 根不同（55.0%）**，段后成交 105 vs 98 笔、净利 −21.22 vs +20.96。
  - **新实现闭合**：同样的两份输入，缺口后段延迟 OOS **逐位相同**（2112 根、成交 92 vs 92、净利 −9.20 vs −9.20）。
  - 实现者红档的红因正对（父提交 `564ecd8` 上 `test_delay_variant_after_gap…` 的逐位断言红）。
- **基础/压力档未动**：`47a09ae` 在 `round1.py` 的新增行全部是延迟档相关（diff 逐行核过）；基础与 ×1.5 / ×2 / 滑点档走 `fold_runs(values=None)` 的段内跑策略路径，该路径未改。
- **无缺口回归**：无缺口时只有一个段、覆盖整条切片。评审方在同一份无缺口输入上对比新旧两种延迟 OOS：**形状相同**（3168 根，成交 118 vs 118 笔）；数值可以不同——旧方法整帧生成在切片起点是"暖"的（继承切片之前 480 根的历史），新方法与基础档一致从段首冷启动。这是与基础档对齐的语义修正：延迟档本来就是"基础档延迟一根"的敏感性口径，暖/冷不一致会让"延迟一根净利 > 0"（正式关卡否决项）的比较在每折切片的前 480 根失真；修正后才是干净的 1 根滞后比较。该口径变化已随 T240 项 1 进入预注册代码与最终 D67。
- 一个实现细节核过：新代码对段内目标先移一根再交给 `fold_runs`（`shift=0`），移一根只发生一次、段首补零；段的并集恰好覆盖切片，`values_delay` 的切片外位置恒 0、不会被读到。

### 7.2 T240 项 2：缺月表按窗口枚举。已验证（读码 + round1 测试）

`monthly_returns` 给 `window` 时按 `[start_month, end_month)` 枚举（`last = window[1] − MonthBegin(1)`），不再从实际首末 bar 枚举——训练窗**尾月整月无 bar** 的月现在进表（`reason="no_bars"`），不再漏报；窗前整月无 bar 的月同理。`HistMeanBaseline.fit` 仍传 `window=(start_month, end_month)`，模型报 `calendar_months`、`months_with_bars`、`n_months`、`missing_months`（逐月原因）。裁决的验收不变式 **有效月数 + 逐月缺失原因条数 = 24** 由新增测试钉住（两个构造：窗尾 2022-12 整月无 bar → `no_bars` 进表且 `n+missing == 24`；窗前 2013-12 无 bar / 2014-01 无锚 → 同一不变式）。`round1` 全文件跑里这些测试全过。

### 7.3 T240 项 3：真实入口冻结规格。已验证（读码 + 测试）

`runner.check_frozen_spec`（XAUUSD / H1 / 0.01 手 / 10000 初资——与 `trial_identity` 的登记一致）在 `run_round1` 里 `mode="real"` 时**最先**调用（先于 `check_mode`、读行情、留痕、占位）。参数化 4 例偏离（BTCUSD / M15 / 0.02 手 / 20000 本金）都在产生任何足迹前拒绝：影子台账只有 header、正式库 0 run 0 占位；合法默认值通行（走到下一道守卫"预算不符"，证明不是被规格拦住的）。影子/合成路径不受影响（彩排可用别的参数）——文档写明。

### 7.4 T240 项 4：推进判定核实跑 ≥ 100。已验证（读码 + 测试）

- `_dev_standard` 的 `g0_ok` 追加 `probes_run ≥ G0_PROBES(100)`：值域不足时主仓如实 `shortfall`、B2 不推进。
- 路由线停止判定对 `route_er035` 同样核（`probes_run < 100` → `g0_failed:route_er035`，不封存、不递补）。参数化 100（推进并封存）/ 99 / 60（不达标、按 g0_failed 停止）。
- 草案 §7 与汇总 `G0_NOTE` 文案校正：编排器传 `card_id = slot.slot_id`（种子 = `crc32(slot_id)`）；正式 G0 由 bt 对正式卡以 `crc32(card.id)` 为种子运行、有否决力；bt 侧此前省略 `card_id`、取 `DEFAULT_G0_SEED=0` 的接线由主会话 T240-B 完成（已在 main `7c3ccef` 附近合入，本轮核裁决引文与草案说法一致）；B2 的 G0 只是诊断。
- 一处记一笔（不是缺口）：无路由对照的停止分支只看 `g0.passed`，没有加 `probes_run` 守卫——`probes_run < 100` 只在开发视图短到凑不出任何 24 个月训练窗时才可能发生（那种输入 `evaluate_slot` 早已拒绝），而且即便发生，各名额自己的 `g0_ok` 也会是 False、什么都封存不了。真实路径不可达，记为外观上的不对称。

### 7.5 S11 / S12 收尾。已验证（读码）

- S11：`…-round6-redgreen.txt` 的红段二标签改为与输出一致（"此段运行时已按 MR2-b 删去对 `probe_positions_topped_up` 的导入"——所以红因是旧断言 `assert 100 == 99` 而不是 ImportError）。
- S12：`round1.g0_coverage`（无调用方）已删；测试里种子规则的断言改为注释说明（种子规则本身由主仓 `run_g0` 顶层 `seed` 字段承载）。

### 7.6 新的 D67 报告。已验证（读码；与最终代码对应）

`docs/research/rehearse-B2-R1-20261201-152854.md`：彩排时刻 2026-12-01T15:14:38Z，分支 `@ e8c57e9`（四项修复 + S11/S12 都已在其父链上）、干净树，十一阶段退出码全 0（无 `rc=1`）。四项修复都在彩排面内或被其守卫覆盖：冻结规格检查进入 `real_entry_refusals` 阶段的拒绝面（`--symbol/--timeframe` 等偏离被拒）；`probes_run ≥ 100` 进入推进判定（`g0` 列与汇总）；缺月表与延迟档在逐折路径上（两个合成库无登记缺口 → 单段，延迟档的段内生成与整帧生成在该形态下同判据）。报告覆盖边界一节照旧如实声明（库 B 数字不作证据、编排器 G0 不是正式预演）。**这份报告与最终代码对应**（代码在 `e8c57e9` 后无 B2 实现改动，`efe55be` 只是报告入库）。

### 7.7 CI #558 的两处红（绑定 `efe55be`；后续小提交待一句增量确认）

主会话 12-01 16:06 UTC 补充：CI 上 6 处 ruff F401/F841（T240 删掉 B2 侧补足后的残留导入与两个未用局部变量——`round1.py` 里 `draw_probe_positions` / `g0_seed` 等在补足与 `g0_coverage` 删除后失去调用方）和 `test_dsr_diagnostics_use_the_g3_series_not_the_b2_series`（CI 数值环境下两套口径的 DSR 都饱和到 0、字典相等而断言 `!=` 失败；本机绿——本轮 round1 全文件跑亦含它、通过）。**记进评审记录**：这条用例钉的是"标 V3 的 DSR 吃 G3 序列"的接线，性质本身是对的；它的分辨力依赖 DSR 值不饱和（浮点细节），夹具不牢——建议实现者随小提交把夹具换成 DSR 不饱和的序列（或直接断言接线传的是哪个数组，而不是断言两个饱和值不等）。实现者的补救提交（只改导入与两个测试文件、不碰 `docs/reviews/`）推送后，评审方再做一句增量确认；本轮结论绑定 `efe55be`。
（评审记录提交时的工作树注记：共享工作树里出现了**实现者未提交的** CI 修复补丁——`scripts/research/b2_rehearse.py`、`src/mt5quant/research/iterate/round1.py`、`tests/test_iterate_data.py`、`tests/test_iterate_round1.py` 四个文件的未提交改动加根目录补丁脚本 `.b2_patch.py`（内容与上述补救一致：DSR 夹具换"低夏普不饱和"序列、删残留导入）。**不是评审方的改动，本评审未核其内容、未包含进评审提交**；其正式增量确认待该提交推送后按 7.7 约定进行。）

### 7.8 测试面（本轮实测，HEAD = `efe55be`）

`tests/test_iterate_round1.py` 全文件 65 例 = 65 过 0 红（快速段 60 过 7:39、端到端与对账段 5 过 5:33）；`tests/test_iterate_features.py` 60 过；`tests/test_iterate_official.py` 11 过。一次一个 pytest 进程。

### 7.9 建议与结论

- **S13（建议，不拦合入）**：无路由对照的停止分支可加与 `route_er035` 相同的 `probes_run ≥ 100` 守卫（真实路径不可达，纯外观对称）。
- **S14（建议，不拦合入）**：DSR 接线测试的夹具按 7.7 加强（不依赖饱和与否的浮点细节）。
- **结论：四项"合入前改"闭合，没有新的必改项；`efe55be` 可以按 T240 合入 main。** 送正式 A1 仍按裁决 B 节九步清单（物理视图、对账、卡与接线、成本、预筛等），与本结论无关。CI 上 6 处 ruff + 1 条 DSR 夹具红的补救提交落地后，评审方补一句增量确认（不改变本结论，除非该提交触碰实现语义——其声明范围只有导入与两个测试文件）。

### 7.10 执行过的命令与约束

全部在被评审的工作树里执行；解释器 `<工作区>\.venv\Scripts\python.exe`，`PYTHONUTF8=1`，一律 `-B`。

- git（只读）：`fetch`、`status`、`log`、`show`（四个修复提交与 `e8c57e9`）、`diff 47a09ae^ 47a09ae`（核新增行全部是延迟档相关）；`grep`、`sed`、`wc`、`cp`、`mkdir`。
- pytest 4 个进程，串行、一次一个：round1 快速段 `-k "not end_to_end and not reconciles and not in_fold_known_gap and not equals_formal"`（459s，60 过）、端到端段 `-k "end_to_end or reconciles or in_fold_known_gap or equals_formal"`（333s，5 过）、`tests/test_iterate_features.py`（97s，60 过）、`tests/test_iterate_official.py`（20s，11 过）。
- 探针：`probe_t7.py` 5 次（前 4 次是评审方自己的探针 bug：pandas 布尔索引取标量的写法、选折条件两次选错——选中的折切片不含缺口就不会切段；以及漏定义 `finding`；最后一次全绿）。探针要点：评审方自己的两份合成输入（缺口 2021-02→03、种子 777、余弦 + 偶发 +11 扰动段前）。
- 只在合成数据上验证；没有读任何真实 bar、tick、parquet、sqlite（正式台账没有连过）；工作树只读（实现者已停），本轮零写入工作树，提交的只有 `docs/reviews/` 下我自己的文件；没有 `pip install`、下载、连终端、`import MetaTrader5`、计划任务操作；没有碰 `mt5-prod`；pytest 一次一个进程（机器上有 Demo 观察运行与 PaperSoak）。
- 提交与推送：本节追加进 `docs/reviews/2026-12-01-b2-iter1-round4-review.md`、存档新增 `docs/reviews/probes/2026-12-01-b2-iter1-round7-review-*`，提交在 `b2-iteration` 上，推 `origin/b2-iteration`；没有推 main，没有合入。

### 7.11 增量确认（对 `41968ca`，CI #558 的补救提交）。已验证（读码 + 全文件跑 + 一次变异复做）

- **6 处 ruff 全清**（已验证，读码 + AST 扫描）：`round1.py` 删掉失去调用方的 `from mt5quant.research.iterate import evaluator` 与 `from mt5quant.validation.lookahead import draw_probe_positions, g0_seed`（S12 删 `g0_coverage`、MR2-b 删补足后的残留；文件里只剩 `complete_g0_coverage` docstring 的一处说明性提及）；`b2_rehearse.py` 删掉未用的 `donchian_signal` 导入；`test_iterate_data.py` 删掉未用局部变量 `order = []`；`test_iterate_round1.py` 的重写顺带清了 `daily_returns` / `daily_returns_compounded` / `sharpe_difference` 的旧导入。
- **DSR 接线测试按第五轮 S14 的方向重写**（已验证，读码 + 变异复做）：不再比较 DSR 结果字典（CI 数值环境下两套序列的 DSR 都饱和到 0、字典相等会淹没接线差异），改为 **spy 捕获传给 `v3_primary_dsr_null_variance` 的序列**，断言逐名额等于该名额的 G3 口径序列、**不等于** B2 口径序列；夹具逐名额种子改开（同一进程内 `default_rng(abs(hash(slot_id)))` 互不相同）。评审方在 `git init` 化的临时副本（`git archive HEAD` 导出）里复做了关键变异——`series_g3` 改吃 `oos_series`：该测试变红（`AssertionError: ['<unknown>']`，捕获的数组匹配不到任何名额的 G3 序列）。**有牙。**
- 顺带说明（记一笔，S 级）：旧测试里还有三行断言"runner 的 G3 口径开发段标准按日复合"（`dev_standard_g3` / `sharpe_diff_vs_no_route_g3` 用 `daily_returns_compounded`、且与按日求和不同），这次重写没有保留——`tests/` 里已没有任何测试再走到 `_dev_standard(series_key="oos_series_g3")` 的日复合接线。覆盖减少是真实的：stats 层的日复合函数仍有测试（`test_iterate_stats.py:165`），runner 传参的三处源码本提交未动（grep 核过），但"编排器诊断层把日复合接进 G3 开发段标准"现在只靠读码。**建议（S15，不拦合入）**：补一条 `_dev_standard(..., series_key="oos_series_g3")` 的单测，用手搭的、按日求和与按日复合同值不可分的帧反例钉住 `daily=daily_returns_compounded` 那一行。
- **测试面**（本轮实测，HEAD = `41968ca`）：`tests/test_iterate_round1.py` 65 例全过（60 + 5，两个互斥 `-k` 段，一次一个 pytest 进程）；`tests/test_iterate_data.py` 24 过。
- **结论：`41968ca` 闭合 CI #558 的全部红点，DSR 接线测试的夹具升级有效、有牙；`41968ca` 可以合入 main**（连同 `efe55be` 的 T240 四项——第七轮 7.1–7.6 已全部闭合）。
