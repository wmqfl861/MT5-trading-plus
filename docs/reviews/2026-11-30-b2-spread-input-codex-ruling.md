# 2026-11-30 · 研究线裁决（四）：B2 首轮的点差输入从哪里来；已跑过的探索轮怎么登记（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：裁决（三）把"可用的点差输入"列为 B2 开轮的前提；本机 XAUUSD 的 tick 只有 2026 年（全在锁箱期之后）。主会话送裁了
  甲/乙/丙/丁四种做法，并问已跑过的探索轮（37 个配置、74 次运行）怎么登记。
- **审核基线**：`main 2f00bf6`。
- **方式**：`codex exec`，只读。下面是裁决原文（本机路径已去掉），之后是主会话按裁决做的事。

## 裁决原文

## 1. 点差输入

**结论：选丙，现阶段继续停在合成彩排。** 收到并核验截止日前可溯源的 Bid/Ask tick 后，再冻结成本模型并提交 A1 复核，才考虑启动真实历史首轮。

甲不能作为主成本口径。M1 的 `spread` 是区间最小值，逐分钟最小值的 p90 仍是成交点差的下界。现有非锁箱资料没有可溯源的系数能把这个下界校准成成交时 p90。可把它披露为下界参考，不能凭任意倍数把它变成正式成本输入。

乙不批准为例外。模型来自截止日之后的 tick，用它设成本假设仍会把锁箱期信息带入开发、预筛或敏感性分析。×1.5 和 ×2 压力不能改变模型的来源。

丙的执行条件如下。

- Tick 样本严格截在 `2023-10-24 00:00 UTC` 之前。披露券商与账户、终端导出方式、时间戳口径、起止时间、缺口、样本水位和文件哈希。按现有纽约小时相对点差口径建模，报告每个小时的覆盖天数。覆盖不足 20 天的小时按既有缺桶规则处理。
- 披露成本模型用 2023 年样本代表较早开发折和留出段点差的假设。它不是 2017 年起逐折实测的历史成本。A1 应审查这一外推是否足以支撑首轮。
- 开发段和两年留出段使用同一份冻结模型，不用留出段重建或调整模型。这样留出段仍只由独立保管方对冻结候选复核一次。
- 基础成本仍按完整点差计入 Ask 腿，隔夜费、佣金和基准额外滑点为零。保留×1.5压力的正式否决力，另跑并报告×2压力。每侧 `0.1 × p90` 的额外滑点敏感性单列。若要赋予×2正式否决力，须在开跑前写进轮次规则。
- `scripts/build_cost_model.py` 经 `load_ticks` 读取 tick 库，并不直接把终端 CSV 当输入。需使用现有导入方式或受控的临时转换路径，确认生成的 tick 输入只含截止日前数据。此处不需要改仓库文件。

两项补充裁决如下。

**(a) 留出段成本输入与开发段相同。** 使用同一份冻结的、仅由留出段开始前数据构建的模型，不从留出结果反向调整成本。

**(b) 不把 HistData 2009–2017 并入本轮开发段。** Bid-only OHLC 没有足够信息重建 Ask 或点差。没有同期、可溯源的 Bid/Ask 成本来源前，不应臆造点差或用任意倍数回填。保留裁决中的 2017 年开发起点。

依据是 `2f00bf6` 的[裁决（三）](docs/reviews/2026-11-30-b2-protocol-codex-ruling.md)、[重采样代码](src/mt5data/resample.py)和[点差模型构建脚本](scripts/build_cost_model.py)。

## 2. 已跑探索轮的登记

**结论：把 37 个配置和 74 次运行登记为既往真实历史暴露，不补记成正式轮次试次。** 候选材料和轮次材料都要声明暴露，并在正式主检验 N 中保守计入。

具体做法如下。

- 在受影响候选的既往暴露披露中，引用 `aee36de` 的 `docs/research/b2-iteration-2026-11-30.md` 和临时台账，记录 37 个主配置、37 个敏感性运行、开发区间、使用的 2026 点差模型及其水位，并注明主会话和研究子代理已经看过结果。
- 在轮次的 `observed_in_sample` 披露中再次说明这些运行不是正式轮次，结果不能作为新证据，也不能冒充未暴露的首轮结果。具体细节放在一份可追溯的既往暴露记录中，并由候选与轮次文件引用。
- 不把这些运行回填为正式台账的成功 `runs` 或正式 `reserve_trial`。它们发生在轮次外，临时台账不能改写成正式运行记录。

**正式 N 的保守复算方式**是先按现有 `primary_test_n` 规则计入正式轮次内跨轮去重的研究试次，再加上该组合实际延续的 H002 与 H005 谱系中尚未计入的轮次外研究试次去重并集，最后加上未进入正式台账的 B2 暴露。没有证据证明 37 次敏感性运行是预先规定且不会影响选择的诊断前，保守取 B2 暴露增量为 74。最终 `N_eff = max(2, N)`。

不能把 H002 的 97 次和 H005 的 142 次直接相加。候选登记将二者标为标定样品，分别记为 `C901` 和 `C904`，并标注 calibration/specimen 身份。正式 N 是否纳入某次运行，要按台账里的运行类别、谱系和去重键核定。即使不计入 N，历史运行和谁看过结果仍须披露。

首轮 8 个名额中，**至少 Donchian `20/4` 和 `bb_mr(20,2.0)` 已在探索报告中出现，不能再作为未暴露的新候选槽位**。报告还评估过状态到策略的路由，因此把新效率比阈值改为 `0.35` 或 `0.50` 也不能自动恢复该路由机制的盲性。BuyHold 也已作为参考暴露。它们如按新成本模型重跑，应标成既往暴露后的延续开发，不得宣称为全新确认性结果。原 8 项清单不能临时换入其他配置，修订清单需重新预注册并复核。

H002/H005 的具体运行日期、数据区间、指标和谁看过留出段，我本次没有查询正式 SQLite 台账，因此仍未核实。仓库研究角色说明只允许通过规定的 `bt ledger stats` 接口做只读统计，原始 SQLite 查询不在该角色的命令白名单内。**这项正式台账核查应由主会话以 `mode=ro` 执行。** 台账若没有记录实际阅览者，缺少记录不能当成无人看过，需对照既往暴露披露和其他审计记录。

依据包括 B2 探索报告 `aee36de`、[正式台账计数实现](src/mt5quant/research/ledger.py)、[研究角色权限说明](docs/p6/research-agent.md)、[C901](research/candidates/C901.toml)和[C904](research/candidates/C904.toml)。

## 执行命令与限制核对

实际执行的命令如下。所有 Git 命令均带 `--no-optional-locks`。

```text
git --no-optional-locks rev-parse --show-toplevel --verify '2f00bf6^{commit}'
git --no-optional-locks rev-parse --verify 'b2-iteration^{commit}'
git --no-optional-locks rev-parse refs/heads/main
git --no-optional-locks ls-tree -r --name-only 2f00bf6 -- docs/research scripts src/mt5research src/mt5data/resample.py

git --no-optional-locks show '2f00bf6:docs/reviews/2026-11-30-b2-protocol-codex-ruling.md'
git --no-optional-locks show '2f00bf6:docs/p6/research-agent.md'
git --no-optional-locks show '2f00bf6:scripts/build_cost_model.py'
git --no-optional-locks show '2f00bf6:src/mt5quant/costs/spread.py'
git --no-optional-locks show '2f00bf6:src/mt5data/resample.py' | rg -n 'spread'
git --no-optional-locks show '2f00bf6:src/mt5quant/research/ledger.py' | Select-Object -Skip 1923 -First 58
git --no-optional-locks show '2f00bf6:research/candidates/C901.toml'
git --no-optional-locks show '2f00bf6:research/candidates/C904.toml'
git --no-optional-locks show '2f00bf6:research/rounds/R1.toml' | Select-Object -First 48

git --no-optional-locks grep -n -E 'observed_in_sample|prior_exposure|prior_data|primary_test_n|count_successful_research' 2f00bf6 -- research/candidates/C901.toml research/candidates/C904.toml src/mt5quant/research/ledger.py src/mt5quant/research/rounds.py research/rounds

git --no-optional-locks show 'aee36de:docs/research/b2-iteration-2026-11-30.md' | rg -n '(^#|74|37|2023-10|留出|候选|台账|区间|敏感性)'
git --no-optional-locks show 'aee36de:docs/research/b2-iteration-2026-11-30.md' | Select-Object -Skip 115 -First 28
git --no-optional-locks show 'aee36de:docs/research/b2-iteration-2026-11-30.md' | Select-String -Pattern 'donchian\(20\s*,\s*4\)|mean|bb_mr|buy.?hold|M15'
```

没有修改文件、提交、切分支、下载数据、打开行情 parquet 或 tick 样本、运行计算、测试、回测、彩排、连接 MT5 或操作计划任务。**没有越出你列出的限制。** 正式台账和 H002/H005 的逐次运行及留出段阅览者尚未核实，因此当前不能报告实际主检验 N，也不能断言项目从未有人看过留出段。


## 主会话按裁决做的事（2026-11-30 12:58 UTC）

1. **点差输入选丙**：B2 停在合成彩排，等用户从 MT5 终端导出一段严格早于 2023-10-24 00:00 UTC 的 XAUUSD tick 历史（终端品种窗口
   的手工操作，只有用户能做）；收到后核对起止、缺口、水位和哈希，按现有的纽约小时相对点差口径建模并报告每小时的覆盖天数，
   冻结之后送 A1 复核。开发段和留出段用同一份冻结模型。甲（M1 最小点差）只作下界参考；乙（2026 年模型作成本假设）不批准。
   HistData 2009–2017 不并入本轮开发段。
2. **探索轮的登记**：37 个配置、74 次运行登记为既往真实历史暴露——不回填为正式台账的试次；正式主检验 N 保守计入（B2 暴露
   增量取 74，`N_eff=max(2,N)`）。唐奇安 20/4、`bb_mr(20,2.0)`、状态→策略的路由、买入持有都已暴露，不能再当"未暴露的新候选"；
   原 8 项清单不能临时换配置，修订清单要重新预注册并复核；按新成本模型重跑的，标成"既往暴露后的延续开发"。
3. **H002/H005 的既往暴露核查**（运行日期、数据区间、指标、谁看过留出段）由主会话以 SQLite 只读模式（`mode=ro`）做；台账里
   没有记录阅览者的，缺记录不能当成无人看过。
4. **下一步**：研究子代理在合成数据上按裁决（三）（四）改基础设施并做彩排（点差在 Ask 腿计完整 p90、24/6/6 滚动、包含端点、
   ×1.5 和 ×2 压力、缺桶规则），写既往暴露披露和修订清单的预注册草案；真实历史上的任何计算在点差输入冻结并过 A1 之前不做。
