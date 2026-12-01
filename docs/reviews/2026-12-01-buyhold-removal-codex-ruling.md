# 2026-12-01 · 裁决：用户去掉买入持有基线（U16）之后——条款、检查器、证据判据、停机后移除策略的做法（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：用户 12-01 决定去掉买入持有基线（U16），主会话已执行（`docs/ops/phase-f-log.md` 2026-12-01 条）。验收标准和手册里引用
  买入持有（magic 902501）的条款怎么改，交外部裁决方。
- **审核基线**：`main 95ee599`。
- **方式**：`codex exec`，只读（静态核对，没有运行脚本或测试）。下面是裁决原文（本机路径已去掉），之后是主会话按裁决做的事。

## 裁决原文

**裁决：U16 生效后，新候选的 PaperSoak 和 Demo 都只加载 `MaCrossATR / XAUUSD / M15 / 902610`。D97 改验它的首个应开仓信号是否在同一决策内足额成交，A5 披露无保护隔夜持仓及跨策略隔离的覆盖缺口，研究线继续使用回测 BuyHold。**

本地 `main` 与 `95ee599` 指向同一提交。按入库日志，`2026-12-01T00:44:57Z` 的 `run-1` 已是单策略**观察运行**。它的成交、全平和运行时长均不计入新候选的烧机或正式窗口。[12 月 1 日运维记录](docs/ops/phase-f-log.md:2591)

## A. 条款

**建议在蓝图 §8 追加 U16 的生效决策，可用拟号 D121，在 D96、D97、D107 的状态栏标明被取代的具体条款。** 已执行的部署、成交、事故和评审保留原文。下表行号均对应 `95ee599`。

| 位置 | 裁决及具体改法 |
|---|---|
| 蓝图 §2 第 65、80 行，§8 D96、D107 | **改部署清单和冻结对象。** 写为“本次部署只含 `902610`，一个运行器、一套风控、一套对账，共用一套 supervisor。到 A5 结束前冻结该 M15 配置，不加策略、不按 Demo 盈亏调参。”保留 `config/risk.toml`、500 美元上限和全平演练专用风控配置的区分。旧候选 `cd6fc4a` 不再作为部署指引。[D96](docs/blueprint.md:388) |
| 蓝图 §7 第 299–323 行，§8 D97、D101、D108、D110 | **替换首单子条款，保留时钟和起算前提。** D97 表格行本身没有写 `902501`，首单原文在第二十一轮 §3。从 D97 指向下文 C2。新候选仍须完成至少一个完整 PaperSoak 交易日，Demo 部署记录在当日 12:00 UTC 前写成，烧机到 24:00、不少于 12 小时且含一次换日。D101 的“三份配置与 11-19 一致”属旧部署安排。D1 按 D108 的条件确定。[蓝图 §7](docs/blueprint.md:299) |
| 蓝图 §3 第 143 行，§8 D112、D115 | **把“四个角色”改为“部署清单的全部业务角色”**，本次为 `runner-902610`、`risk`、`reconcile`。宿主退出后仍须连同 supervisor、终端存活至少 30 分钟。supervisor 的健康、失活及身份拒绝条件继续逐角色判。[D112、D115](docs/blueprint.md:404) |
| 蓝图 D76、D34，§6 第 258 行、附录第 461 行，D107 后半 | **保留。** D76 的四项候选准入条件、回测的纯多头 BuyHold 否决、事件模式例外、A5 后另开 B3/B4 覆盖窗口，均与账户是否部署 `902501` 独立。六张研究标定样品和已经完成的双策略影子盘也保留原记载。[D76](docs/blueprint.md:368) |
| 第二十一轮 §0、§2，第 13–18、53–76 行 | **删除现行清单里的 B2 配置。** 新部署目录只放已定版的 M15 文件，记录实际解析出的 magic 及文件 SHA-256。停旧部署时，按**停机前清单**逐 magic 收同编号全平确认，再独立核实全账户零持仓、零活动挂单。原“两套实例、六进程”、旧 `shadow-data-b2` 和早期 `902501` 文件清单只描述 11-17 那次合并。[第二十一轮 §2](docs/handoff/2026-11-17-round21-plan.md:53) |
| 第二十一轮 §2，第 87、90–103 行 | 父链和部署记录改为**全体登记启动器**，本次三个 PID 逐字照录，解释器 PID 另列。“两份策略配置的 sha256”改为每份实际启用配置各记一项，本次一份。调度日检清单改为 `[902610]`。结束风控、结束 `runner-902610` 两项 supervisor 演练均保留。[部署记录和日检指令](docs/handoff/2026-11-17-round21-plan.md:87) |
| 第二十一轮 §3，第 109–117 行 | 心跳、stdout 和 `.log.err` 核对本次全部角色，包含重启生成的各份日志。收线核对只要求 `902610` 的 M15 应评估网格，休市和有证据的换日缺口按既有规则处理。删除“第一根 H1 开多并持有”，采用 C2。“其后零调仓”的通用要求继续由蓝图 §7 逐笔核对。[D97 烧机原文](docs/handoff/2026-11-17-round21-plan.md:107) |
| 第二十一轮 §4，第 119–128 行 | **改分策略暂停演练。** 在 `902610` 上取得 `RECONCILE_MISMATCH`、该 magic 的暂停和后来同 magic 的解除，核实风控、对账仍在运行。删除“同时确认另一策略照常交易”。本窗不作跨策略隔离实测结论。保留心跳超时、重连、换日禁入和两轮全平。[窗口内演练](docs/handoff/2026-11-17-round21-plan.md:119) |
| 第二十二轮 §0、§2.4、§3、§4、§6，第 27、100、138–160、165、193 行 | 冻结、烧机及演练引用转到 U16 新条款。删除现行操作里的“B2 多单留着，由 journal 接续”。F-8 记录改为候选完整 SHA、唯一 UTC 完成时刻、全体启动器 PID、**一份策略配置**的哈希、风控哈希和上限。核对本候选实际文件的一致性。`902610、902501` 日检清单改为 `[902610]`。11-19 当时四个进程的事实保留。[第二十二轮部署增补](docs/handoff/2026-11-20-round22-plan.md:129) |
| 第二十三轮承接条款，第 6–9、85、156、185、192、229–239 行，以及 11-30 增补裁决 | 第二十三轮已取代 11-22 的部署安排，但继续引用第二十一轮烧机和第二十二轮 F-8。把现行的“四个心跳／四棵树／两个目标意图”改为每个配置的运行器及意图，加风控成功轮和首次干净对账。第 13 项要求**全账户**验空。T226/T227 在最终候选上按单策略形态联验。`STATUS.md` 第 80 行的“选首根 H1 时段”从待办删除，第 98 行冻结对象改为 M15，第 51 行旧交接勾选不能结转到新候选。11-13 第二基线计划、11-19 恢复单及历次评审保留历史措辞。[承接条款](docs/handoff/2026-11-23-round23-plan.md:6) · [T226/T227 原派工](docs/reviews/2026-11-30-t224-t228-codex-ruling.md:20) · [现行待办](docs/STATUS.md:80) |
| 手册 §1、§2、§6.2，第 26–35、123–140、628–652 行 | **校正配置入口。** 此版本手册 §2 是日检，没有“两份策略配置”这一条。两份配置的原文在第二十一轮 §2 和手册 §6.8 的迁移表。§1 两种模式的示例及 §6.2 的 `$configs` 应指向只含批准文件的生产 `data\demo-configs`。同名仓库示例 `DEMO-MA-XAUUSD-M15.toml` 第 20 行实际写的是 **`902601`**，须核对生产副本解析为 **`902610`**。§6.2 的 `902_501` 是 T224 的 TOML 解析回归例，可标为历史例。[手册配置变量](docs/ops/demo-runbook.md:625) · [仓库示例](demo-configs/DEMO-MA-XAUUSD-M15.toml:20) |
| 手册 §4.1–4.3、§6.3、§6.6、§6.7，第 322–345、398–425、435、759、1194、1355 行 | §4 写明本次 `magics=[902610]`，描述符仍接受任一合法非空部署集合。启动段起点改为**锚点全部登记角色最早的 `started_utc`**。存活、重启及宿主演练按登记取角色。四条显式离线路径、两轮全平、两份独立授权快照各有自己的含义。§6.7 已做的四组对照和当时四角色的实况保留。[正式检查身份说明](docs/ops/demo-runbook.md:322) |
| 手册 §6.8 迁移表及步骤 2、3，第 1393、1435、1440、1470–1477、1502、1521–1524、1541–1556 行 | 迁移表列实际 M15 文件及哈希。预检传这一目录。停机按旧清单收 ack，核实全账户两张表为空，逐棵确认旧树退出。加入 D 节的登记归档句。`cd6fc4a` 两个 runner 带 conhost、须走 `host.py` 是旧部署特例，现行操作应使用实际部署树核过身份的入口。[迁移表](docs/ops/demo-runbook.md:1435) · [全平与停机](docs/ops/demo-runbook.md:1517) |
| 手册 §6.8 步骤 6–9 和末尾部署记录，第 1611–1646、1652–1698、1724–1739、1757、1799–1800、1811–1828 行 | PaperSoak 和 Demo 共用已定版的只读 M15 配置，使用各自的数据及日志目录。将“两运行器、四启动器、四解释器、八进程”改为逐登记树核对，本次通常为三对启动器与解释器。冷启动等风控、父链、stderr、宿主退出均逐角色留证。换日重启只核实际 M15 缺口网格。末尾记录写三个启动器 PID、一个策略哈希，另列风控、会话哈希及风控上限。[PaperSoak 核对](docs/ops/demo-runbook.md:1611) · [部署记录清单](docs/ops/demo-runbook.md:1807) |
| 手册 §6.3、§7a，第 714–735、1841–1856 行 | **保留两处容易误删的说明。** 换日缺口代码支持 M15/H1 的技术说明仍准确。`drill-902603-buyhold.toml` 是独立的一次性禁入探针，留在演练目录，要求能归属的 `forbidden_session`、零订单、零成交，描述符用 `--drill-magic 902603`。它不进入常驻配置目录。[换日探针](docs/ops/demo-runbook.md:1841) |

## B. 代码和检查器

**在 `95ee599`，所问生产检查路径均未发现要求“恰好两个 magic”或“必须有 `902501`”的行为，切为单策略无需修改这些函数。** 有一处过时注释和一处值得改善的拒绝提示。

| 文件和函数 | 只读核对结果 |
|---|---|
| `demo_check.py` 的 `build_ctx`、`run_day`、`check_deal_attribution`、`accept_slippage` | 日常档扫描已有日志、状态、意图和成交流水。开仓归因按归一化的 bar 时刻，正式档还绑定同一 magic，滑点也按同 magic 的决策报价配对。日常档可读出历史 `902501`，日常返回 0 不能代替正式证据。[成交归因](scripts/demo_check.py:1950) |
| `check_zero_rebalance`、`check_protective_exit` | 零调仓逐日查 `UNEXPECTED_RESIZE`、非 `in/out` 成交和同 `(magic, position_id)` 重复入场。它同样适用于 M15。保护性出场逐个核对当日实际出场的 magic 有没有仍暂停或未决的外部出场。当天无保护性出场可以报无样本。[两项逐日判据](scripts/demo_check.py:2003) |
| `accept_sl_tp_samples`、`accept_drills`、`formal_current_state` | 正式窗要求 C-2 `external_exit` **SL 至少一笔、TP 至少一笔**，按全窗取样，本次两种都由 `902610` 提供。正式暂停演练要求同 magic 的后续解除，当前状态还逐 magic 核最新 mismatch。实现没有要求另一条策略同时成交。[SL/TP 与演练](scripts/demo_check.py:2378) |
| `accept_double_flatten` | “双”指**两个不同指令 ID**。每轮都要有当轮所有部署 magic 的关联 ack，且在指令后 1 小时内、正式窗结束前。本次每轮各一份 `902610` ack 即可，少一轮仍失败。符合协议的 `closed=0` 可作该轮的空仓证明。[双全平实现](scripts/demo_check.py:2496) |
| `validate_formal_descriptor`、`_instances`、`_manifest`、`resolve_formal_window`、`load_formal_raw`、`formal_process_liveness` | magic 集合须非空、唯一、为正整数。期望角色为该集合的所有 runner 加 `risk`、`reconcile`。第 490 行注释写“四个角色”，第 493 行实现已经对真实角色取 `min()`。可随以后相关改动校正注释。外来流水的拒绝见 C4。[集合校验](scripts/demo_check.py:189) · [启动区间](scripts/demo_check.py:489) |
| `formal_descriptor.py` 的 `_roles`、`main` | 从唯一一次全角色启动的留存 `instances` 快照提取 runner magic，与当前 manifest 的集合核对。`--deploy-lines` 的两个数是起止行号。一个 runner 可以生成描述符。[锚点及 magic 提取](scripts/formal_descriptor.py:167) |
| `live_daily_report.py` 的 `heartbeat_overview`、`generate_day` | 遍历实际心跳文件，按实际当日账户成交的 magic 聚合盈亏。旧交易发生日的日报可正常列出 `902501`。退役心跳若留在活动目录，会被读成陈旧心跳，因此这次归档它是必要的。[心跳聚合](scripts/live_daily_report.py:113) · [日报成交来源](scripts/live_daily_report.py:418) |
| 小时存活检查 | 基线中没有 `scripts/live_liveness_check.py`。实际入口是 `scripts/ops/liveness_check.py::main`，调用 `scripts/ops/liveness_logic.py::observe`、`assess`。`observe` 遍历 `instances.json`，按登记键读心跳，也扫描活动 `pause-*.json`。一个 runner 可以工作。[实际入口](scripts/ops/liveness_check.py:190) · [登记遍历](scripts/ops/liveness_logic.py:146) |
| `live_supervisor.py` 的 `components`、`_registered_trees`、`inspect_deployment`、`stop_deployment`、`supervise` | 每份 `.toml` 产生一个 runner，再加风控和对账。`_registered_trees` 在判断进程是否仍活着之前就拒绝清单外或重复的登记键。`--stop` 按设计保留登记。这两点共同解释了 12-01 的首次启动拒绝。[配置生成角色](scripts/live_supervisor.py:73) · [登记拒绝分支](scripts/live_supervisor.py:517) |

**候选联验建议。** 现有正式窗和 T180 端到端夹具使用 `[902601, 902602]`。T226/T227 合入时，保留双策略夹具，补一组单策略入口用例：完整材料预期退出 **3**，混入旧 magic 的流水预期 **2**，少一轮 ack 或缺一种 SL/TP 样本预期 **1**。这些是建议的断言，本次没有运行。当前实现已支持的单策略正例不能充作 D118 的父提交红测。D118 明列 `demo_check.py`、`demo_run.ps1` 和 `scripts/live_*.py`，没有列出 `formal_descriptor.py` 或这两个 `scripts/ops/liveness_*.py`。[现有正式窗夹具](tests/test_demo_formal_window.py:20) · [D118 原文](docs/blueprint.md:410)

## C. 证据与判据

**A5 接受并披露缩小的覆盖，D97 保留首个开仓机会的实际成交要求，正式证据从新候选自己的部署锚点取得。**

1. **隔夜覆盖。** A5 材料写明“本窗覆盖带 SL/TP 的 M15 策略，未验证无保护长持仓跨换日，也未实测两个常驻策略之间的暂停隔离”。M15 若自然持仓跨过券商换日点，可留同一持仓票号、换日前后持仓和对账、实际 swap，作为**带保护仓位跨换日**的补充证据。无需为取得样本强制留仓、撤保护或加入另一策略。蓝图 §7 的零调仓、换日禁入、隔夜费实况记录、SL 和 TP 两种实测出场继续验收。[蓝图 §7](docs/blueprint.md:299)

2. **D97 首单改成以下机械判据。**

   - **选网格。** 从本次全新 Demo 启动后 `runner-902610` 实际评估的第一个 M15 网格开始，按时序列出决策。初始账户为空，在会话允许开仓时，取第一个按策略目标应产生开仓腿的 `decision_id`，`signal=+1` 或 `-1` 均可。前序零信号、有证据的休市或换日缺口按原规则记录。部署完成时刻 `C` 前已经评估的启动轮也要核对，以免略过首次拒单。烧机时长仍从 `C` 计。
   - **判成交。** 同一 `decision_id` 在 `orders-902610.jsonl` 有对应 `open`，在 `deals-902610.jsonl` 有同 magic、同一归一化 `decision_bar`、方向一致的 `fill_open`，实际成交量合计 **0.01 手**，且执行日志可归因。同一决策内按现有规则有限重试后足额成交可通过。首个应开仓信号被 `risk_health` 拦住、终态拒单、结果未知、只有请求、成交不足，或到下一格才成交，均不能通过。
   - **判无样本。** 到当日 24:00 UTC 始终没有应开仓信号，记“无首单样本，烧机未验收”，D1 顺延，按 D97 取得下一次合格烧机记录。不得人工补单或从首笔成功成交倒选网格。首单核对随烧机记录留存，并补核 `[C,S)` 的告警，`S` 是正式窗口起点。现有 `--accept` 不代判这一项。按此口径，12-01 观察运行中 00:30 网格被拒、00:45 网格成交，两笔必须分开记。[决策行字段](scripts/live_runner.py:1089) · [请求与真实成交的写入条件](src/mt5live/executor.py:2078) · [原首单裁决](docs/reviews/2026-11-30-t224-t228-codex-ruling.md:44)

3. **研究闸门不受影响。** `v3_veto_buyhold` 调用 `robustness.buy_hold_check`。有交易且全部为多头时，它用同一 `spec`、`bars`、`costs` 运行 `BuyHold()`，要求策略 Sharpe **严格大于**同期回测 BuyHold Sharpe。它不读取 Demo 账户、magic 或 `data/live`。事件模式仍按冻结配置豁免。[v3 否决入口](src/mt5quant/validation/gates.py:753) · [回测比较实现](src/mt5quant/validation/robustness.py:450)

4. **混入旧流水会报错。** 正式检查以描述符和留存身份清单为准。进入正式原始流水读取后，`load_formal_raw` 先扫描 `deals-*.jsonl` 和 `orders-*.jsonl`，校验文件名 magic，再读取行。`build_accept_ctx` 在这之后才按 `[S,T]` 裁剪。因此 `[902610]` 的证据根里只要有 `deals-902501.jsonl` 或 `orders-902501.jsonl`，即便全在锚点前、甚至文件为空，也可能分别先报 `deals.magic` 或 `orders.magic`，**退出 2，证据无效**。旧 `state/pause/expected`、全平 ack 也有归属校验。`execution-journal-902501.jsonl` 本身不在这两个成交流水 glob 内。早期告警和角色日志有各自的时间规则，不能把那些例外套到成交流水上。[原始文件校验](scripts/demo_check.py:876) · [随后裁窗](scripts/demo_check.py:1034)

   **归档做法。** 11-30 至 12-01 的观察资料整体保全，含旧配置、订单、成交、执行日志、指令与 ack、manifest、各次 `evidence/run-*`、重启 journal 及其索引，记录文件清单和 SHA-256。新候选使用独立 PaperSoak 目录和全新的 Demo 数据、角色日志及正式证据根。描述符从**新候选全量启动**的三角色快照生成 `magics=[902610]`，绑定该次部署记录、日历及后续重启链。不得删旧行、重写 manifest 前缀、把观察 `run-1` 当正式锚点，或把已真实成交的 `902501` 填成 `drill_magic`。正式退出 3 仍只表示机械检查满足，A5 由独立审核裁定。[身份链与原件要求](docs/ops/demo-runbook.md:333)

## D. 停机后移除策略

**手册应补上“按旧配置停妥、归档整份旧登记、按新配置启动”这一顺序，建议另立低优先级提示改进任务。**

可直接写进 §6.2／§6.8 的一句话：

> 计划内移除策略时，先停用 supervisor，保留旧配置设置 `killSwitch` 并发出有编号的全平指令，取得旧清单每个 magic 的同编号确认并核实全账户零持仓、零活动挂单后，用旧参数完成 `--inspect`、`--stop` 和停后复核，确认全部旧角色树已退出，方可将 `--stop` 保留的整份 `instances.json` 连同退役配置及状态归档，按新清单预检、启动并核对新登记后恢复 supervisor。

**建议 T229（拟号，P2，不阻塞新候选）。** 在 `live_supervisor.py::_registered_trees` 分开报告 `unexpected registry role kind=runner magic=902501` 与 `duplicate registry role kind=runner magic=902610`。父提交红测分别构造“配置只有 902610，登记多出已退出的 902501”和“登记有两个 902610”，断言拒绝原因点名角色及 magic，拒绝时不启动或终止角色、不改写登记。再用合法单策略三角色作正对照。此项属于 D118 保护路径，应随提交提供父版失败记录及独立评审。现有拒绝行为应保留。[拒绝分支](scripts/live_supervisor.py:527) · [本次首次启动拒绝记录](docs/ops/phase-f-log.md:2620)

**实际命令与限制。** 以下按同类合并重复路径和检索式：

- `Get-Location`、`git --no-optional-locks rev-parse --show-toplevel`、`git --no-optional-locks rev-parse --verify 'main^{commit}'`、`git --no-optional-locks rev-parse --verify '95ee599^{commit}'`。
- `rg --files --hidden` 配合文件名 glob 定位文件，`git ls-tree -r --name-only 95ee599` 核对基线内路径，`git show 95ee599:<路径>` 读取文档、源码、配置和测试夹具。
- `git grep` 的 `-n`、`-l`、`-I`、`-i`、`-E`、`-F` 组合及 `rg` 文本管道检索 magic、角色数、函数、任务号和条款。部分输出用 `Select-Object -First/-Last`、`Sort-Object -Unique` 截取或去重。

**没有越出限制。** 未写文件、提交、切分支或改动工作树，未下载、连接 MT5、操作计划任务、运行项目脚本或测试套件。生产事实取自题述及入库日志，代码结论限于 `main 95ee599` 的静态核对。


## 主会话按裁决做的事（2026-12-01 01:05 UTC）

1. **状态**：U16 生效——新候选的 PaperSoak 和 Demo 只加载 `MaCrossATR / XAUUSD / M15 / 902610`；D97 改验 902610 的首个应开仓
   信号是否在同一决策内足额成交（判据见 C2）；A5 材料披露"未验证无保护长持仓跨换日、未实测两个常驻策略之间的暂停隔离"；
   研究闸门不受影响（回测里的 BuyHold 否决照旧）。
2. **检查器不用改**：所问的生产检查路径都没有要求"恰好两个 magic"或"必须有 902501"；一处过时注释（`demo_check.py` 约第 490 行
   "四个角色"）随以后的相关改动校正。
3. **文档（分两步）**：蓝图 §2/§3/§7/§8（追加 U16 的生效决策，拟号 D121；在 D96、D97、D107 标明被取代的条款）和三份交接计划里
   现行条款的改写——交子代理现在做；手册里和 T226/T227 重叠的部分（配置入口、单策略的核对措辞、停机后移除策略的一句话、
   D 节那句）等 T226 合入后做，避免和工作树里的改动冲突。STATUS 的第 80 行"选首根 H1 时段"和第 98 行冻结对象由主会话改。
4. **新候选的数据目录必须是全新的**：正式检查读到证据根里有 `deals-902501.jsonl` 或 `orders-902501.jsonl` 会退出 2——11-30 到
   12-01 的观察资料整体归档保全，新候选用全新的 Demo 数据目录和证据根，描述符从新候选全量启动的三角色快照生成。
5. **T229（拟号，P2，不阻塞新候选）**：`live_supervisor.py::_registered_trees` 的拒绝原因点名角色和 magic（现在只有
   `unexpected/duplicate registry role`）；父提交红测两种情形。排进 T227 之后的任务。
6. **手册要加的一句**（D 节）：计划内移除策略时，先停用 supervisor，保留旧配置设置 `killSwitch` 并发出有编号的全平指令，取得
   旧清单每个 magic 的同编号确认并核实全账户零持仓、零活动挂单后，用旧参数完成 `--inspect`、`--stop` 和停后复核，确认全部旧
   角色树已退出，方可将 `--stop` 保留的整份 `instances.json` 连同退役配置及状态归档，按新清单预检、启动并核对新登记后恢复
   supervisor。
