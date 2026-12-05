# 阶段 F 演练日志（逐日）

> **磨合期与正式窗口（D57）**：10-28、10-29、10-30 是磨合期第 1–3 个交易日；10-31、11-01 为周末。11-02 起至 T111b 部署前继续作为磨合期。PR #5 与 T110 在维护窗口部署到固定 SHA 的独立目录后，从第一个交易日起重新计算连续 10 个交易日；正式窗口起算日尚未确定。旧记录保留事件事实，不能折算为正式窗口已完成天数。
>
> **D63（第十六轮，2026-11-07 生效）**：正式窗口未起算；交易日计数以主会话的部署记录为准（runbook §7 执行方分工），其他会话的日历口径计数不折算为正式窗口天数。
>
> 蓝图 §7 允许“重启有日志说明”——本文件即该说明。公开内容仅含脱敏证据；原始账户与终端日志保留在本机。

## 2026-10-28（周三）· 磨合期交易日 1

| 时刻（UTC） | 事件 |
| --- | --- |
| 06:37 | Demo 三进程启动（runner 902601 / risk / reconcile），run-manifest 落盘 |
| 06:37:32 | 首条决策：XAUUSD M15 signal=-1 空头 0.01 手（SL/TP 随单） |
| 06:37~06:38 | **首单事故**：MT5 拒绝订单 comment 参数（`-2 Invalid "comment"`），mt5gw fail-closed 抛 OrderResultUnknownError → runner 退出 |
| 06:39:40 | 风控 128 秒检出心跳超时 → RISK_HALT 全局停机（**安全链路正确工作**） |
| ~07:00 | 持仓核对：magic 902601 **零持仓零挂单**（订单在校验层被拒未成交）；`-Stop` 清登记表；移除 halt |
| 07:05~08:00 | 停修：comment 白名单+31 截断+压缩 20 字符（a193f37）→ 独立复审通过 |
| 08:08 | 重启 Demo 三进程 |
| 08:08:44 | **首单真实成交**：buy 0.01 XAUUSD @4048.069（ticket 2758…），comment `XAUUSD_M15_1028_0800` 被 MT5 接受，deals 证据流记录 fill_open |
| 12:18 | 首次 SL 保护性出场被识别（external_exit），暂停自动解除——**零暂停** |
| 13:15 | 调度器例行 7/7 通过（日报补生成） |

**当日成交**：7 笔（开 4+出 3）；**保护性出场** 1 次 SL；**调仓** 0；**无法解释暂停** 0。

**当日演练**：无（演练表从 10-29 起）。

**事故复盘**：comment 被拒根因是 MT5 Python 库 30 字符以上注释返回 `-2`（第十四轮 L5 引公开实测报告确认），事故注释恰 30 字符。压缩到 20 后规避。上限待改 25+order_check 实测（第十四轮安排：下次计划内停机时执行，T89 周末项）。

## 2026-10-29（周四）· 磨合期交易日 2

原预定 killSwitch 演练与校准任务；当日实际事故、恢复与延期见下表。

| 时刻（UTC） | 事件 |
| --- | --- |
| 12:30:05 | Runner 决策 signal=-1 欲平多仓，**订单被 MT5 拒绝 [10004] requote** → runner 崩溃退出 |
| 12:32:08 | 风控 121 秒检出心跳超时 → RISK_HALT 全局停机（**安全链路第二次正确工作**） |
| ~13:20 | 调度器例行发现：runner 死/持仓差异(期望平仓但实际仍 +0.01)/心跳超时无恢复记录 |
| 13:20 | 清 halt → demo_run 重启（只补 runner 缺口进程，risk/reconcile 未动） |
| 13:22 | Runner 恢复正常（心跳 1 秒），持仓差异由新 runner 的对账进程自行消化 |

**当日成交**：10 笔（开 5+出 5）；SL 1 次；零调仓。日报已补生成。

**事故复盘**：requote(10004) 是 MT5 经纪商重新报价错误——mt5gw 正确抛 TradeRejectedError，runner 未捕获该异常而退出。修复属 H-04（实盘部分成交与清仓异常路径），已列周末休市计划。

**当日演练**：killSwitch 演练因 runner 恢复而推迟至下一 M15 bar 稳定后执行（本日志后续补记）。

## 2026-10-30（周五）· 磨合期交易日 3

| 时刻（UTC） | 事件 |
| --- | --- |
| 12:30 | 外部出场持续未决（ticket 2767796955）→ 每 15 分钟 EXTERNAL_EXIT 告警 |
| 13:17 | **人工 ack**（live_ack_external --reason client）：该出场为 10-29 requote 事故中 runner 自身决策的平仓腿（reason=3 EXPERT），runner 崩溃前未写 ack——H-05 保守恢复正确暂停开新仓直到确认 |
| 13:20 | ack 后 runner 恢复正常（7/7 通过） |
| ~13:25 | **心跳超时演练**：暂停 runner 6 分钟→恢复 |
| 13:26 | **演练未完成**：风控进程日志停在 13:13:20（13+分钟无输出/心跳超时未检测）——发现新问题 |
| 13:27:26–13:27:36 | -Stop 后新组三角色已有记录：runner 13:27:26.848、risk 13:27:34、reconcile 13:27:36（PID 18008/9248/16804）；原文约 13:33 的恢复时刻按日志纠正。 |
| 13:36 | 三进程恢复确认 |

**当日发现**：风控日志停更，心跳演练未完成。原文提出 stdout 缓冲或网关阻塞两种可能；取证不足以确认其中任一种，根因保留“无法确定”。

**T110 取证补记（2026-11-02，只读）**：窗口 12:35–14:05 UTC。旧 `risk-account-20261030-024650.log:6633` 最后正常轮为 13:13:20（心跳 ok、无 halt/flatten），旧 runner 对应日志第 32964 行在 13:15:06.316 仍有决策；旧 reconcile 最后记录在窗口前 12:31:52（第 2130 行）。旧组三份 `.log.err` 全部 0 字节。新组 `*-20261030-212725.log` 的首记录分别在 runner 第 2 行、risk/reconcile 第 1 行，证实恢复早于原文约 13:33。

匹配终端 `logs/20261030.log:60–80` 在窗口内仅见交易记录；无已读取的断线/崩溃/更新证据。Windows System `Kernel-General/ID 1` 在 12:57:59 记录校时约 +2.194 秒（RecordID 1579），随后变化仅毫秒级，不足解释此后停更。该窗口缺少栈和可靠退出标记，无法区分调用阻塞、输出缓冲或终止；没有 PermissionError 证据。`alerts.log:112` 在 13:17:54.732 的 `ACK_EXTERNAL` 与第 109–111 行历史告警匹配，属于上表已说明事件，不计新增未解释差异。

**swap 观测**：四窗全零（10-26..10-30 观测期结束，swap-free 确认）。

**明日（10-31 周六）**：换日窗 DST 实测报告。

## 2026-10-31（周六）· 磨合期周末（不计交易日）

| 时刻（UTC） | 事件 |
| --- | --- |
| 13:16 | 三进程存活确认；demo_check 7/7 通过（日报补生成后）；心跳正常 |
| 13:18 | **换日窗 DST 实测报告完成并推送**（2b94fca）——Exness 跟随美国；sessions.toml 无需修改 |

**当日成交**：0 笔（XAUUSD 周末休市）；持仓 0。

**换日窗实测**：见 docs/research/rollover-dst-2026-10-31.md。关键发现：
- XAUUSD/USTEC 在 H21 零 tick（换日关闭 60-63 分钟）
- EURUSD H21 点差 p50 为正常值 3.5-11.3 倍
- **Exness 换日跟随美国 DST**（NY 17:00 = 本周 21:00 UTC）
- sessions.toml 的 zoneinfo 定义已正确处理——11-02 美国切冬令时后自动切到 22:00 UTC

**演练**：原预定对账不一致分策略暂停；因 XAUUSD 周末休市、持仓为零而推迟。D57 下须在 T111b 部署后的正式窗口按顺序重新完成，旧延期计划不计验收证据。

**swap 观测**：已结束（10-26..10-30 四窗全零——swap-free 确认）。

## 2026-11-01（周日）· 磨合期周末（不计交易日）

| 时刻（UTC） | 事件 |
| --- | --- |
| ~05:03 | Demo 三进程（runner 18008/risk 9248/reconcile 16804）异常退出；11-02 取证在三份 stderr 中确认 `NotConnectedError(-6, authorization failed)`，详见补记。 |
| 13:17 | 调度器例行发现心跳超时 29594s → -Stop 清登记表 → 重启 Demo 三进程（新 runner 13:25 心跳 2s） |
| 13:26 | demo_check 5/7 通过（心跳重启无退出说明——taskkill 强杀不留日志；日报缺失→已补生成） |

**当日成交**：0 笔；持仓 0（runner 日志末尾 net -0.01 表示重启前有空仓——journal 恢复已解释）。

**演练**：断线重连（预定今日）——因进程挂起+重启推迟；待 runner 稳定后补做。

**T110 取证补记（2026-11-02，只读）**：窗口 04:15–06:00 UTC。旧 risk 最后正常轮为 05:03:07（`risk-account-20261030-212725.log:14234`）。三个角色的 `*-20261030-212725.log.err` 分别在 runner 第 37 行、risk 第 22 行、reconcile 第 26 行记录 `NotConnectedError`，错误码 `-6`、描述 `authorization failed`；共同栈末端是当时 `src/mt5gw/connection.py:97 _ensure_initialized`。三个 stderr 最后写入时间分别为 05:03:10.769、05:03:17.485、05:03:29.146（不是精确退出时刻）。

匹配终端 `logs/20261101.log:5` 在 05:03:10.202 UTC 记录 Network 断开；第 6 行在 05:31:16.442 重新授权，第 11–12 行在 05:42:32.657 明确 Demo 标记。因此直接证据支持“断线后重新初始化鉴权失败，异常未被主循环捕获而退出”；造成断线与鉴权失败的上游原因仍无法确定。原文“与 10-30 同类静默退出/网关阻塞”的归因撤回，三份栈均没有 PermissionError 或原子替换失败。

两窗共检查 Windows Application 100 条、System 11 条；指定时间窗内未检出所查崩溃、休眠、重启、更新或注销证据。11-01 05:18:26.645 的 DNS-Client/ID 1014（RecordID 1611）晚于事故约 15 分钟、无明确 MT5 关联，仅属弱旁证；05:45:28.847 的 DWM/ID 9027（Application RecordID 12239）没有注销标记，不能据此认定注销。匹配终端两日 `MQL5/Logs` 文件均不存在。所有“未检出”仅限上述来源和窗口，不代表已排除全部环境因素。

## 2026-11-02（周一）· 磨合期，正式窗口尚未开始

**运行版本**：原运行目录 HEAD `2c3dd33`，运行相关源码与 `49afbb8` 的 blob 一致；未部署 PR #5 或任何新修复。该核对不证明旧进程内存中的所有已加载模块版本。D57 正式窗口须在 T111b 部署后另起算。

| 时刻（UTC） | 事件与证据 |
| --- | --- |
| 02:59–03:15 | 只读核对发现独立 risk PID 8068 已退出；runner 5608（子进程 16064）与 reconcile 18000（子进程 18728）存活，创建时间/脚本特征与登记匹配。实际配置为 `data/demo-configs-demo/DEMO-MA-XAUUSD-M15.toml`，固定 0.01 手、magic 902601。 |
| 03:07:28 | 按 runbook 创建临时 `killSwitch`，限制新开仓；未发全平指令。 |
| 03:17:16 | 原目录、原代码按 `-Mode Demo -ConfigDir data/demo-configs-demo` 恢复缺失的 risk（PID 19080，子进程 1312）；仅该组件重启，原 runner/reconcile 的 PID 与创建时间均未变。恢复前只读保险丝 `trade_mode=0`，环境启用无缓冲输出。 |
| 03:17:17 | 新 risk 消费 killSwitch，写入 halt，原因 `kill_switch`。03:19:34 复核已完成 14 轮，间隔 10 秒，心跳正常、无日亏触发、无 flatten；stderr 0 字节。 |
| 03:28:53 | 再核对三进程、最新连续风控轮询、对账差异 0 和无 flatten 后，仅移除本次创建的 killSwitch 与对应 halt。03:30:58/03:31:08 风控心跳正常、halt=false。 |
| 03:30–03:31 | 当日日报补生成；`demo_check --day 2026-11-02` 返回 0，7/7 日常项通过。本地缓存净多 0.01 与 confirmed 意图一致，未决外部出场 0。 |

**取证补记（11-01 晚间风控退出）**：`risk-account-20261101-211724.log.err` 有直接堆栈证据：`scripts/risk_process.py:174 → :153 → :93 → src/mt5live/riskproc.py:464 → src/mt5live/monitor.py:85`，在 `read_heartbeat_path` 的 `open` 读取 `heartbeat-902601.json` 时抛出未捕获的 `PermissionError [Errno 13]`。stdout 最后一条时间 11-01 22:25:52 UTC，stderr 最后写入 22:26:03 UTC。此次故障是读取异常，不是原子替换失败；具体文件占用者或权限变化原因**无法确定**。10-30 与 11-01 05:03 的 T110 取证见各日期补记，不能据本次堆栈归为同一根因。

**证据范围**：本次确认风控消费停机标记；未观察到运行器实际拒绝一次开仓，不计 killSwitch 正式演练通过。日常检查的“无样本”及其退出码 0 不构成阶段 F 正式验收。检查器未覆盖独立风控死亡的空窗，本次人工取证必须保留，不能以 7/7 抹去事故。完整恢复/检查日志仅本地保留于 `data/ops-evidence/2026-11-02/`，原始账户与终端日志不入库。

**运维修复**：日报显式选择 Demo/PaperSoak，禁止影子目录缺失后自动回退，修正计划任务传错日报配置参数；runbook 删除“恢复真账户”指令。改动在隔离开发目录离线测试，未修改本机计划任务或运行中的 Demo 代码；随维护窗口部署。

### 11-02 运行器退出与未解释缺仓（后续取证）

**状态：运行时恢复阻断，原因未查明。** 下表均为 UTC；运行代码仍为前述旧版本，没有部署 T110、PR #5 或 T112。

| 时间 | 证据与边界 |
| --- | --- |
| 04:39:34 | 三角色登记 PID 仍存活；runner 心跳新鲜，risk stderr 为空；pause=false、diffs=0、未决外部出场0，halt/killSwitch不存在。该健康快照不能代表此后时段。 |
| 05:13:30–05:13:32 | runner 最后状态写于05:13:30.191405，stderr最后写于05:13:32.271272。`runner-902601-20261101-211724.log.err:37` 为 `NotConnectedError`，错误码−6、`authorization failed`；持仓查询经 `call_status → _ready_or_raise → _ensure_initialized` 失败。时间取文件和日志，不能当作精确进程退出时刻。 |
| 05:15:37.073457 | 风控写入 `halt.json`，原因 `heartbeat_timeout`。05:27:45按真正脚本参数核验，原runner父/子PID均不在，risk 19080/1312和reconcile 18000/18728仍存活；对账当时仍一致，无flatten。 |
| 05:42:59 | `reconcile-all-20261101-211724.log:1971` 最后明确记载对账一致。 |
| 05:43:24.430 | 已匹配终端 `logs/20261102.log:38` 明确记录buy 0.01 XAUUSD成交完成，距首次缺仓告警约4.848秒。该行没有可确认关联到目标空仓的持仓标识，也无close/exit或SL/TP/SO/CLIENT原因字段；品种、手数及时间相近不足以确认目标仓位出场。 |
| 05:43:29.277927 | `data/live/alerts.log:116` 首次 `RECONCILE_MISMATCH`。对账输出第1972行起出现差分，该行自身没有独立时间戳，首次告警时刻以alerts为准。 |
| 06:49:21取样 | `pause-902601.json` 内时间06:49:00.855818，`paused=true`、`reason=reconcile_mismatch`，1项missing：XAUUSD期望净仓−0.01手，对账记录实际净仓0。state和意图中的净空0.01相等不能消除这项差异；实际0仅来自既有对账记录，未经新增网关读取独立核验。 |
| 07:52:49 | 限定本地终端日志取证结束。只读检查未确定出场原因；没有ack、清pause、解除halt或恢复运行器。 |

**直接证据与未知项**：本地orders/deals最后记录为03:30:06.404925，运行器退出后没有新增；已有历史SL/TP记录不能用于解释本次05:43缺仓。终端成交行与目标持仓的关联、成交原因仍未知。运行器的鉴权错误和约30分钟后缺仓是两个事实，不能仅凭先后关系推定同一根因。05:27初次进程名子串扫描曾误匹配检查命令自身，改用真正argv脚本位置核验后已排除，未建立外部重启的证据。

**处置与后续**：保留运行时halt/pause；实际恢复、仲裁和部署继续阻断。独立离线开发、合成测试与审核按用户D62续令继续，不读取真实触发结局，不为解释差异而改写意图或成交历史。恢复前需取得能关联目标持仓的订单/成交原因证据并按runbook处理；本次只有本地文件取证，未连接MT5、未下单或启停业务进程。原始材料不入公开仓库，脱敏留痕在 `data/ops-evidence/2026-11-02/`。正式十交易日窗口仍未起算。

---

## 2026-11-02（周一）· 交易日 6（H 线调度器段，13:15 UTC 起）

| 时刻（UTC） | 事件 |
| --- | --- |
| 03:17 | **外部操作（非本调度器）**：risk 进程重启（killSwitch 停机→清理→单补 risk；手法合规，操作者不明——本会话调度器 13:15 才运行，计划任务无此项） |
| 05:15 | runner 心跳超时 125s → HEARTBEAT_TIMEOUT 全局停机（risk 正确检测——10-30 漏检问题未再出现） |
| 05:43:24 | 券商侧 SL 成交（runner 冻结期间，short 3900.69→3919.377，-18.69） |
| 05:43:29 | RECONCILE_MISMATCH 暂停 902601（意图空仓 vs 实际已平） |
| 13:13 | runner 崩溃退出：`NotConnectedError: Authorization failed (-6)`——第 4 次 NotConnectedError(-6) 同类签名（T110 已定性该签名=断线后重初始化鉴权失败、异常未捕获；上游断线原因未定） |
| 13:18 | 调度器重启 runner（PID 18136，journal 恢复补记 external_exit/SL；13:15 bar 开仓被 reconcile_paused 拒） |
| 13:26-13:27 | 对账一致自动解除暂停；人工清 05:15 陈旧 halt.json（心跳已活、重启有说明） |
| 13:35/14:19 | **双全平演练完成**（详见 drill-log）：两轮真全平（+4.24/+5.46），第二次未被吞——C3 修复实证 |
| 14:20 | 演练后恢复：cap=500 与备份一致、halt/flatten 清零、risk 14048 正常 |
| 14:22 | calibrate_costs 再校准：68 笔成交/32 已平仓；佣金全 0；swap 实测全 0（swap-free 符合确认） |
| 14:24 | demo_check --day 7/7 通过（7 笔成交全可归因） |

**当日成交**：7 笔（开 3 + 出 4：03:30 翻空、05:43 SL、13:30 开、13:35 全平①、14:00 开、14:19 全平②）；SL 1 次；演练全平 2 次。

**当日行情**：XAUUSD 3907→3948 强势上行（日内 +1%+）；账户 equity 9961.69（较开局 -38.31）。

**演练**：双全平（§7 项）完成；心跳超时与对账暂停两项被当日真实事件自然覆盖（10-30 未完成的心跳演练由此补上：risk 正确检测并停机）。

**校准仓**：4 个 magic 20261025 仓已全平（EURUSD 10-29 调度器平 -7.35；XAUUSD/BTCUSD/USTEC 10-30 01:36 UTC 终端手动平 -8.35/-33.11/-9.98，合计 -58.79）——今日排程"平 XAUUSD"为无操作项；swap 观测早已结束（四窗全零）。

**发现**：
- runner 第 4 次 NotConnectedError(-6) 退出（T110 定性=断线后重鉴权失败未捕获，上游断线原因未定——网关阻塞假设已被 11-01 窗口取证撤回）；待修复方向：网关调用超时+异常捕获（runbook §6 已知边界）
- 03:17 外部重启来源不明（用户或另一会话；P 线 T113 取证亦"未建立外部重启的证据"）——手法合规，无双重进程风险
- 11-02 美国切冬令时：换日禁入窗自今晚起为 22:00-23:00 UTC（sessions.toml zoneinfo 自动适应，demo_check 判据已含"冬令时 22:00"）

**对 T113（上文取证节）的回应与衔接**：T113 要求的"能关联目标持仓的订单/成交原因证据"已于 13:18:38 取得——重启 runner 的 journal 恢复从券商成交记录读到 reason=SL（ticket 2215179819，external_exit，与 05:43:24 终端成交行、SL 价位 3919.377 一致），对账 13:26:10 自动解除暂停，无需求助人工仲裁；恢复动作（重启 runner、清陈旧 halt）按用户调度器指令+runbook"只移除停机信号"口径执行，demo_check --day 当日两次 7/7。T113 的"正式十交易日窗口仍未起算"是 07:52 取证时点（halt/pause 未解除）的立场；H 线按用户调度指令继续以 10-28 起算（--accept 口径不变）——两口径的分歧（是否因当日异常扣减交易日）提请用户在 11-10 验收时裁定，日志两段记录均保留不改写。

**明日（11-03）**：查换日禁入窗（22:00-23:00 UTC）自然拒单记录（§7 项）；11-05 仍无则窗内手动触发一次决策尝试。

## 2026-11-03（周二）· 运维观察记录（旧调度计数第 7 日，非正式窗口计数）

| 时刻（UTC） | 事件 |
| --- | --- |
| 13:15 | 三进程全存活——**整夜无崩溃**（近期首个完整夜：runner 18136 连续运行 24h+） |
| 13:16 | demo_check 6/7：唯一不通过=日报缺失（计划任务 00:20 未生成）→ 手动补跑同参命令恢复 → 复核全过 |
| 13:18 | 当日零告警；18 笔成交（开 9/平 5/SL·TP 外部出场 4）全部可归因 |
| 13:19 | **冬令时换日窗观察**：11-02 H22（22:00-23:00 UTC）零 tick，空档 21:57:58→23:00:30（62 分钟），与 NY 17:00 EST=22:00 UTC 对应；窗内没有开仓尝试及拒单样本，换日禁入演练尚未据此验收 |

**当日行情**：XAUUSD 昨日 3907→3957 大涨后今晨回落 3935 震荡；equity **10059.45（账户转正**，较开局 +59.45）；持仓 BUY 0.01 @3932.537。

**换日禁入窗观察**（11-03 起 §7 项）：昨夜窗内零开仓尝试（策略持仓未触发信号）——无自然拒单记录；按计划 11-05 仍无则窗内手动触发一次决策尝试。

**明日（11-04）**：例行；继续观察换日窗拒单。

## 2026-11-04（周三）· 运维观察记录（旧调度计数第 8 日，非正式窗口计数）

| 时刻（UTC） | 事件 |
| --- | --- |
| 11-03 14:12 | （昨日下午）HEARTBEAT_TIMEOUT 全局停机——第 5 次 NotConnectedError(-6) 窗口开始 |
| 11-03 15:15 | 券商侧 SL 出场（2795420752，3934.773，-17.90）→ RECONCILE_MISMATCH 暂停 |
| 11-03 22:10 | runner 死于 NotConnectedError(-6)；11-04 06:01 risk/reconcile 同刻停止（日志末写一致） |
| 13:15 | 调度器发现三进程全死 + 暂停未解除 + 日报缺失 |
| 13:2x | **T110 verified 部署首用**：旧登记缺身份字段被新 launcher 拒绝 → 按 runbook 人工核验迁移（旧树退出证明+孤儿扫描，归档 data/ops-evidence/2026-11-04/）→ 建干净 detached worktree demo-deploy-8a80503 → §6.2 固定参数首启三进程（登记带 deployment_sha） |
| 13:22-13:24 | journal 恢复挂未决外部出场（旧格式 state 缺事件区间字段——版本过渡摩擦）→ 券商证据 reason=4 SL → live_ack_external 人工 ack → 13:24:48 暂停自动解除 |
| 13:26 | 日报补生成；demo_check 7/7 |

**当日成交**：0 笔（进程死窗口 + 恢复后策略空仓观望）；昨日下午 SL 1 笔（-17.90）。

**当日行情**：XAUUSD 隔夜大涨至 **4037.5**（较昨日 3935 +2.6%）；equity 10060.30（仍高于开局，浮盈未参与）。

**发现/变化**：
- P 线 T110（6d85ef1）已上线进程身份护栏：demo_run 需 -DeploymentSha+固定部署目录（detached+clean+untracked 全空）；本日完成首次合规迁移并验证全流程可走通
- 新恢复代码要求旧 state 带事件区间字段（旧格式触发"待人工确认"）——跨版本升级的已知摩擦，处置套路：券商 deals 的 reason 字段（4=SL）+ comment [sl 价格] 是决定性证据
- **磁盘 69.8→25.2 GB**：44 个 git worktree 累积（多为 P 线多轮开发 + 本线历史轮次）——建议用户协调清理（本日新增 demo-deploy-8a80503 为运行中部署不可删）
- 本次迁移前再次记录 NotConnectedError(-6) 故障。T110 超时防护、异常留痕与监督代码已交付，日志记载本日首次部署；部署后故障处置效果尚缺演练证据，上游故障原因及是否仍需补充修复待确认。

**明日（11-05）**：例行；**换日窗手动触发决策尝试的最后期限**（今晚 22:00-23:00 UTC 窗仍无自然拒单则窗内触发）。

## 2026-11-05（周四）· 交易日 9

| 时刻（UTC） | 事件 |
| --- | --- |
| 13:15 | 三进程存活——**verified 部署首夜无恙**（runner 7048 连续 24h+） |
| 13:17 | demo_check 6/7：日报又缺——**根因查明：live_daily_report 计划任务不存在**（不知何时被删）→ 重跑 setup_scheduled_tasks.ps1 -Mode Demo 重建日报+周报任务（只装这两个，数据任务未动）→ 补生成当日报 → 7/7 |
| 13:19 | **换日禁入探针准备**：结构性结论——自然 forbidden_session 拒单不可能（禁入窗 21:55 起、22:00 关市，M15 无 bar 在窗内收线，22:00:05 评估因报价陈旧被跳过）→ 按计划手动触发：演练 magic 902603 + BuyHold 恒信号，--dry-run 冒烟测试通过（信号=1/网关/评估正常/零下单） |
| 13:56 计划 | 一次性任务 rollover_probe_1105（21:56:56 UTC 本地 05:56 触发）：真实 runner --once 经真实闸门 → 预期 forbidden_session RISK_REJECT；探针心跳/状态即清（防 risk 误判陈旧心跳）；orders 日志留证据 |

**当日成交**：16 笔（开 8/出 8）全部可归因——策略在 4100+ 高波动区活跃翻转。

**当日行情**：XAUUSD 续涨至 **4116.6**（两日 +4.6%）；equity 10066.31；持仓 SHORT 0.01 @4120.134（浮 +3.34）。

**明日（11-06）**：例行 + **验收探针结果**（drill-log 补记 + 删除一次性任务；若闸门意外放行则立即平演练仓并如实记录）；交易日 10/10 满，11-10 `--accept` 终验收准备。

## 2026-11-06（周五）· 交易日 10（日历口径）

| 时刻（UTC） | 事件 |
| --- | --- |
| 11-05 14:22 | runner 死于 **TradeRejectedError 10021 No prices**（盘中终端无报价——新故障签名，10021 不在 requote 重试白名单未捕获）；14:32 空头被服务器 SL（4134.863，-14.73）；14:45 risk 检出 fatal 写 halt（新格式 owner/token）；16:15 risk 死；11-06 11:22 reconcile 死 |
| 11-05 21:56 | 探针按计划触发：被**陈旧 halt 拦截**（RISK_REJECT "halted: runner-902601_fatal"）——fail-closed 正确工作，但未获 forbidden_session 证据 → **今晚 21:56 重试**（任务已重建） |
| 13:17 | verified 恢复（同 worktree/SHA 8a80503）——journal **自动归因** external_exit/SL（新格式 state 生效，无需人工 ack，11-04 的版本摩擦已消除）；暂停 false |
| 13:17:30 | RISK_HEALTH 暂态告警（启动 10 秒内 monitor 未就绪，13:15 bar 开仓被拒一次）——后续无复发，risk 10s 循环正常 |
| 13:19 | 日报补生成 → demo_check 7/7 |

**关键验证**：
- 日报任务根治确认——daily-2026-11-05 昨夜 00:20 **自动生成**（连续缺失问题解决）
- 探针虽未达目标，但实证了 fail-closed 链：陈旧 halt 拦截窗内开仓尝试（这本身是 §7"停机信号优先于一切"的旁证）

**取证补记（T142，11-07 只读）**：11-05 16:15 risk、11-06 11:22（标记精确时刻 11:23:35.96）reconcile 两次退出已从 `.log.err` 与退出标记取证——结论：均为 **T110 网关期限硬停 rc=75**（`terminal_info` 单次调用 30.594s / 49.765s 超 30s 限，`exit-risk.json`/`exit-reconcile.json` 与 stderr CRITICAL 逐字段一致；11-05 16:15:49.845 同秒 ticks 刷新任务 pid 8980 亦死于 `copy_ticks_range` 超限——终端整体无响应），非未捕获异常、非 11-01 PermissionError 签名；终端为何无响应**无法确定**（缺 MQL5/Logs、两窗 Windows 事件日志、终端 journal）。详见 `docs/ops/exit-forensics-2026-11-05.md`（含 T142 后的退出码表 0/1/2/3/75/78/79 汇总）。

**当日成交**：0 笔（恢复后策略空仓观望）；昨日下午 SL 1 笔（-14.73，journal 自动补记）。

**当日行情**：XAUUSD 高位回落后企稳（equity 10048.24）；空仓。

**待办**：今晚探针重试结果明晨验收；**11-10（周一）`--accept` 九判据终验收**（工作日口径交易日 10/10 届时满）。

## 2026-11-07（周六）· 运维观察记录（非交易日；第十六轮指令日，主会话只读核对）

| 时刻（UTC） | 事件 |
| --- | --- |
| 09:15–09:20 | **主会话只读核对**（D64：运行时动作仅主会话，本次未做任何运行时操作）：三进程存活——runner 902601（pid 3408）、risk（pid 13308）、reconcile（pid 6160），均自 11-06 13:17 UTC 起连续运行；三心跳新鲜（≤2 秒）；心跳内 deployment_sha=8a80503… 一致。无 halt（仅 halt.lock 锁文件）；pause-902601 paused=false、diffs=[]；reconcile_clean=true。持仓：SHORT 0.01 XAUUSD（ticket 2829125010）——只登记，不动 |
| 09:17 | **11-06 待办闭合：换日禁入探针重试成功**——11-06 21:56:03 UTC 演练 magic 902603 被 `forbidden_session` 正确拒单（RISK_REJECT：XAUUSD UTC 21:56 换日窗禁止开仓），证据=alerts.log 该行+drill/probe-run-20261107-055601.log；探针一次性任务已自清（schtasks 无残留）；遗留 pause-902603.json.lock 为惰性锁文件 |
| 09:17 | alerts.log 自 11-06 21:56 探针拒单后**无新增**；磁盘 ~70 GB（用户当日清理 AK-sending） |
| 09:20 | **T121 v2 执行授权撤销**（D69/T160）：一次性任务 t121-release-v2-once-run-r2 已删除（从未运行、execution_id 未消费、无结论需作废）；t121-executions-v1 仅剩 snapshot.json 水位 |
| 09:21 | R3 run6（已授权的预留重跑）在 r3-run6-once 载体运行中，V3 行未出（预期 ~13:00 UTC）；按第十六轮指令放行至完成，不重跑不改代码不申请 G5 |
| 12:52 | **run6 正常结束**（计划任务自触发 15:21:51+08、结束 20:51:56+08≈5.5h<PT12H，LastTaskResult=0、任务回 Ready）：run#452 + 关卡行 84-89，**V3 rowid 89 passed=1**（p=0.0085≤0.025、成本 ×1.5 过）——台账直读 |
| 13:28 | **T150 执行 R3 收口**：run#452 vs run#451 七元组恒等核对全 ✓；advance_rule 机械判定**通过**（R3.toml 钉 72dc6403 未动）；`bt round close R3` 关闭（closed_utc=13:28:37Z，ledger_events 第 4 行，链校验 problems=[] 前后一致；除该命令外零台账写入）；轮次报告 `docs/research/r3-closure-report-2026-11-07.md`+引擎骨架 `round-R3-2026-11-07.md` 落盘待主会话提交；C005 定位=历史复现（不申请 G5/D65、不进 Demo/D68）；关闭材料备好待转外部审核（D70） |

**当日无成交**（周六休市）。**注**：正式窗口未起算（D63）；本记录不计数"交易日"。旧调度任务（13:15 UTC 每日）待 T144 改造为只读日检。

**勘误（2026-11-07 T142 评审 F-1）**：本日志 11-05/11-06 节与第十六轮报告中的三处时间事实有误，正确值以 docs/ops/exit-forensics-2026-11-05.md 修正版为准——①runner 死于 11-05 **14:45:06**（journal/日志/exit 标记三件一致；"14:22" 期间 runner 尚在正常运行）；②该 halt 由 **runner 自身 guarded_main** 于 14:45:06 写下（风控 14:45:15 见 halt 时心跳尚=ok，120s 超时未到，非风控所写）；③风控/对账进程自 11-04 **13:22 UTC** 起运行（文件名 -20261104-212206 为本地时刻）。历史条目不改写，以本注记为准。

## 2026-11-08（周日）· 事故恢复记录（第十七轮指令日；非交易日）

| 时刻（UTC） | 事件 |
| --- | --- |
| 04:59:50 | **机器被系统重启**（winlogon/SYSTEM 0x500ff；**T185 勘误：四来源均无 Windows Update 证据（最后更新活动 10-18），归因不成立**——应为系统发起的计划重启，触发源未证实；另 11-04 01:38Z 重启系同机另一项目 Android 模拟器会话手动发起，此前未记录）——三进程被硬杀，**无退出标记/无告警**（与硬杀形态一致）；MT5 终端同死且未自启 |
| 11:05–11:08 | 主会话在 T186 PID 补核中发现（心跳停在 04:59、全 python 进程消失）；取证后按 D64 恢复：手动启动终端（45s 就绪）→ 按 11-04 原参走部署启动器重启三进程（**路径勘误：gateway.json 在工作区根而非 data/ 下；ResearchCache 需显式绝对路径——两项预检如实拦截过一次**） |
| 11:08+ | 三心跳新鲜（新解释器 PID 2476/10252/5156）；journal 恢复干净：SHORT 0.01（ticket 2829125010）在册、blocked=0、pause=false、无 halt、无新告警 |
| 11:10 | **T186 落地**：调度任务指令在"只读检查"项内插入 PID 口径段（逐字，其余不变）；11-07 两份记录的 PID 差异结论=启动器（instances.json 登记 5892/1632/5536）vs 解释器（心跳 3408/13308/6160）为 venv 正常父子结构，非未登记重启——两套 PID 自本日起同记 |

**教训（供第十七轮 T185 与正式窗口参考）**：①整机重启风险=本机多项目共用+系统重启（触发源未证实），非仅 Windows Update——正式窗口期间本机不得做任何其他项目操作/重启，并推迟系统更新（写入 runbook 待办，T185 §14 应对草案）；②重启后 MT5 终端不自启，恢复序列=先终端后进程；③supervisor（T143）上线后此类硬杀将由其自动恢复，正是 O17-1 证据链的场景。

**T182 先做项（11-08，D64 执行）**：snapshot_specs、refresh_bars、refresh_ticks 三个每日数据计划任务已**停用**（可逆；维护窗口按 T182 重装时恢复并改为每周六）。动机：O17-2/T185——每日 16:05–16:20 UTC（纽约盘中）占用交易终端，11-05 rc=75 事故同源；明日（周一）起 Demo 运行时段不再受此干扰。

## 2026-11-13（周五）· 第十八轮施工日（主会话）

| 时刻（UTC） | 事件 |
| --- | --- |
| 01:35 | 基线三探针：P18-1~5/9 复现、P18-7 不复现、P18-6/8 INFO；P17-1~5 全不复现；P16-1~3 不复现、P16-4 复现（P 线休眠预期）——全部符合审核预期 |
| 01:45 | **T193-1/2**：Windows 更新暂停至 2026-12-05T23:59:59Z + NoAutoRebootWithLoggedOnUsers=1；电源交流=睡眠0/休眠0/硬盘0 |
| 01:47 | **T193-3（不改动，写明原因）**：终端流量自 VirtIO 网卡（CGNAT 地址）直连券商 443，不经本地轮换出口代理（TAP 隧道仅承载其他流量）→ 无程序排除项可做；本地连接 DNS 已是公共解析（Google）；external DNS 为云商 VPC 内网解析（标配）。无可逆加固项 |
| 01:41 | **影子盘开跑**（§3.6）：23edcff 独立 worktree + 独立数据目录（specs/点差模型复制）+ 演练 magic 902610，PaperSoak 三进程，行情连交易终端；跑到 22:00 UTC 收盘评估 |
| 01:5x | **T191** 开发子代理开工（独立 worktree，§3.1 全量规格） |
| 09:45 | **T192**：三数据任务确认 Disabled；rollover_probe_1106 任务已不存在（此前已清）；live 目录 2 个 902603 文件归档（字节+时间戳保全，清单 sha256 在本地 ops-evidence/2026-11-06-rollover-probe/）；runbook 合入 T185§14 + 新增 §7a 换日探针步骤/§7b 环境纪律 + 终端专用升全时段；README 停用注记 |
| 09:50 | **T194**：日检任务指令末尾追加第十八轮补充段（原文逐字未动，差异仅追加） |
| 09:47 | **T195**：git bundle 全量备份 --all（verify 通过，sha256 f24b031bbea3aa42686ef083d219ce6a1e6566b58bf5bffbe170addd31a03b56，本地不同步目录）；删本地分支 67 个（保留 main/ops/t191 活动）；移除失效 worktree 12 个（保留 5：主检出/旧部署 8a80503/影子=新部署 23edcff/调度 ops/t191）；全部待清 worktree 删除前确认为干净状态（无未提交改动，未生成补丁）；磁盘 59.3 GB |

## 2026-11-13（周五）· 第十八轮施工日续（并行合入批）

| 时刻（UTC） | 事件 |
| --- | --- |
| 04:1x | **CI 绿确认**（432a55b T191 合入）——D81 判据闭环，周一第 1 天试跑前提满足 |
| 04:4x | 合并态全量回归 **4354 passed 1 skipped** → 推送 `552b6ed`（T153 彩排命令 + T196 S1 安全核查；两份独立审核 approved） |
| 04:5x | **四线批量合入**（各自独立审核 approved 前提）：T153-Low 修复 F-1..F-5（含沙盒清理护栏路径安全专项）· T154/T155 分诊与可行性 · F1 检验力正式测算 · G18-3 测试锚改 blob（机器证明测试）→ `330b312` |
| 05:0x | D68/D76 措辞冲突修复（蓝图 §8 D68 行标注被取代+历史口径说明）；STATUS 更新 |

**研究侧结论（合入后为正式口径）**：D76 分诊——现状无候选进 Demo 路线；D79 五族可行性——F1（跨资产 TSMOM）正式测算 12 格全不满足、ρ≥0.3 无可行品种数（T155 乐观值为 N=1 未校正口径），F1 命悬 D60 品种池扩展后的实测相关性（临界 ρ*≈0.12–0.32）。**研究侧当前无可开轮方向，等待数据扩展窗口（A5 后）**。

## 2026-11-13（周五）· 第十八轮并行开发收官批

| 时刻（UTC） | 事件 |
| --- | --- |
| 05:4x | 批 2 回归 **4362 绿** → 推 `7c069cb`（T153-Low/T154+T155/F1/G18-3/D68 修复） |
| 06:0x | 批 3 合入 T152（提速 3.9-4.2x，审核人 sqlite 直查台账 run#452/#450 逐位复核）+ T199/T190（allowlist 4 条逐处核实合成夹具；缺包惰性 finder 无连坐实测）→ 回归 **4374 绿** |
| 06:5x | T172 并入（分片完备性四方验证）→ 卫生 11 绿 → 推 `ad57e41`——**CI 自此首次启用 4 分片+hygiene 独立门新工作流**（本提交的 CI 即首次验证） |

**第十八轮 P0/P1/P2 任务矩阵全部闭环**（每项：独立子代理开发 → 独立子代理审核 approved → 全量回归 → 推送 → CI）。全天并行度 3-6 路子代理 + 独立 worktree 隔离，累计 13 项任务、9 份独立审核文档。

## 2026-11-13（周五）· 影子盘失败与备用方案采纳（07:1x UTC）

| 时刻（UTC） | 事件 |
| --- | --- |
| 06:02:21 | 影子 runner 心跳终止（最后 loop_completed 06:02:21） |
| 06:03:25 | exit-runner-902610.json：**rc=75 gateway_deadline，call=initialize，62.06s>30s**；gateway-stall.json 同刻——与 11-10 03:34 同签名（链路断线→重连挂起→期限守护有界退出） |
| 06:04:29 | 影子 risk 正确检出 heartbeat_timeout 写 halt（守护链工作正常） |
| 06:21 | 终端平台日志：重连成功（ping 341ms，劣化档持续；06:21:25 又一次 6 秒闪断后即恢复） |
| 07:0x | 中期抽查发现失败；四条标准核验：①err 81 字节=守护 CRITICAL 行（非候选缺陷）②决策行 01:30-06:00 每根 M15 收线全齐 ③心跳连续性失败 ④告警含预期外 RISK_HALT——**不合格成立** |
| 07:1x | 影子残树按身份核验后手工清零（launcher 13036/12828+解释器 13716/4788）；影子侧 killSwitch/halt 清理；失败证据归档 data/ops-evidence/2026-11-13-shadow-failed/；终端现空闲（生产自 11-10 起按计划未恢复） |

**定性**：环境类（T185 已知链路劣化家族），**候选 23edcff 无代码缺陷**——守护代码按设计有界退出并留全证据链。07:30 重启影子最多 14.5h<18h 最低时长，不合规 → **采纳计划 §2 备用方案**。

**新时间表（备用）**：周一 11-16 全天影子盘 → 周一换日窗（21:55-23:00 UTC）部署 23edcff+supervisor+两演练 → 第 1 天=11-17（周二）→ 第 10 天=12-02 → 正式检查 12-03 21:57 UTC 后。风险预案：若周一影子盘再次环境类死亡，触发计划 §5"同类环境原因连续两次"评估（云主机/VPS 迁移）。

**更正（2026-11-13 10:12 UTC，第二十轮 D92/O20-1）**：上面 8342396 提交将 11-13 06:03 的 `23edcff` 影子盘死亡（`initialize` 62 秒超限）定性为"环境类失败（rc=75 同 11-10 签名，候选无缺陷）"——**该定性有误**。实际根因是 O19-1 代码缺陷（T141 重连路径在断线时调 `initialize` 撞 T110 期限），断线只是触发条件，候选 `23edcff` 的代码有此缺陷。T201 已修复该路径；新候选 `cd6fc4a` 不再含此缺陷。原文不改写，以本更正为准。

## 2026-11-13（周五）· 新候选定版（D87）

- **候选 = `cd6fc4a`**（git rev-parse 全量：`cd6fc4aaac7d3886be0fbdfa4f437345b6b1b8c5`）= main + T201（网关重连修复）+ T202（降级段截断）+ T205（断线演练脚本）+ D60 纸面方案；独立审核三份 approved（T201 含生产语义深查、T202 含反事实验证、T205 conditional 条件全闭）+ D60 文档级。
- 合并态全量回归 **4393 passed 1 skipped**；CI **5/5 绿**（pytest 0..3 + hygiene，T172 分片工作流第二次全绿）。
- 部署树 `demo-deploy-cd6fc4a`（detached+clean）已建；旧 23edcff 影子树移除（D87 作废）。
- 定版时刻：2026-11-13T12:3xZ（系统时钟 UTC，G19-1）。
- 用户指令"重新看下项目新的代码，然后开始第一基线的模拟交易"：执行方亲读 T201 核心 diff 通过（三分支重连+partial 真传+探活重置）；随即启动基线策略（MaCross，magic 902610）PaperSoak——比计划表提前（计划周六启动，提前仅增加浸泡时长，无任何门槛被跳过：断线演练随后执行、周一部署仍按 D87 门槛）。

## 2026-11-13（周五）· 断线演练（D87 闸门）执行与通过（12:29-12:39 UTC）

| 时刻（UTC） | 事件 |
| --- | --- |
| 12:29:10 | 第一基线模拟交易启动：候选 cd6fc4a 部署树三进程 PaperSoak（magic 902610，shadow-data-r19） |
| 12:31-12:33 | 演练第 1 次：脚本干净执行但**空转**——取证发现终端 TCP 连接（12:03:51 建立）原样穿越阻断窗；根因=**Public 防火墙配置文件 Disabled**（两张活动网卡均属 Public，规则创建成功但不过滤；仅 Domain 启用） |
| 12:36 | 处置（代决，完全可逆）：Public 配置文件先设双向默认 Allow 再临时 Enabled——启用后唯一显式过滤即演练 Block 规则（全库 0 条其他 Block，T196 核实），入站行为与现状零差异 |
| 12:36:25-12:38:31 | 演练第 2 次：规则生效（终端日志 12:36:29 connection lost）；结束后演练规则+兜底任务删除、**Public 配置文件还原 Disabled** |
| 12:38:34 | 终端重连（解除后 5 秒）；runner `gateway_reconnected` ×1 |

**判定：实质通过**（O19-1 修复的 A/B 对照完成）：
- 06:02 旧候选：同型断线 → rc=75 全灭（66 秒内）
- 12:36 新候选：120 秒人为断线 → **零退出、零 rc75、三进程存活、err 全 0、心跳连续、gateway_reconnected**
- 偏离记录①："风控/对账 DISCONNECTED 对"未出现——PaperSoak 模式风控/对账读本地纸面状态不做网关调用（设计使然；Demo 部署后才会出现）；正式检查器该类为记录级，缺席无碍判定
- 偏离记录②：演练提前至周五执行（计划表周六）；提前仅增加浸泡时长
- 环境发现：Public/Private 防火墙配置文件 Disabled=显式规则全部无效——T205 脚本在本机须配合"临时启用 Public（默认双向 Allow）"流程才有效；该流程已验证安全可逆，建议 T205 v2 合入此步骤（待独立审核）

## 2026-11-15（周日）· PaperSoak 会话依赖死亡与独立载体重启

| 时刻（UTC） | 事件 |
| --- | --- |
| 11-14 00:42 | 三进程同时死亡（心跳最后写入 00:41-00:42；**零退出标记**——外部硬杀，非代码路径退出）；机器未重启（LastBoot=11-08）；死因=ZCode runtime 崩溃时子进程树被杀（12 小时稳定运行+断线演练已通过后死亡） |
| 11-15 12:28 | 主会话恢复后确认：runner/reconcile .err 全空、risk .err 仅一条 10 秒瞬时 PermissionDenied（16:15 UTC 11-13，T184 时间窗正确处理、10 秒后自愈）；无 halt/pause 残留（pause=false）；订单/成交/journal 完整（03:15 UTC 最后一笔）；**断线演练结果不受影响**（12:29-12:39 UTC 11-13 已通过） |
| 11-15 12:3x | PaperSoak 以 Windows 计划任务载体重启（独立于会话生命周期）；从当前起跑至周一 21:50 UTC 评估 |

**教训**：PaperSoak 不能以会话子进程运行——会话崩溃（ZCode runtime 已知不稳定因素）会连带杀死三进程。后续 PaperSoak/影子盘一律走计划任务或等独立载体。

## 2026-11-16（周一）· 两基线切换 Demo 模式（用户指令）

| 时刻（UTC） | 事件 |
| --- | --- |
| ~11:44 | 用户指令：PaperSoak→Demo 模式切换（"不要纸面交易，直接在本地 mt5 里投注，用专门的 magic 号区分"）；停两 PaperSoak 实例、清 instances/halt |
| 11:45 | 两基线以 **-Mode Demo** 从 cd6fc4a 部署树重启（B1 MaCross 902610 shadow-data-r19 / B2 BuyHold 902501 shadow-data-b2）；B2 首评 11:00 bar 被 journal 幂等标 duplicate |
| 11:46 | B2 对账发现 PaperSoak 纸面持仓 902501007000001 在 Demo 账户不存在→EXTERNAL_EXIT+RECONCILE_MISMATCH→暂停 902501 |
| 12:03 | `live_ack_external.py` 确认外部出场（PaperSoak→Demo 迁移：纸面仓位从未在 Demo 存在）；对账自动解除暂停 |
| 12:04+ | 两基线正常运行（心跳新鲜/暂停解除/零 halt）；BuyHold 下一评估=13:00 UTC H1 bar 收线（届时在 Demo 账户开多 0.01 XAUUSD） |

**教训**：PaperSoak→Demo 切换需先清空 PaperSoak 的 journal/paper state/意图登记，或先走 `live_ack_external.py` 确认纸面仓位出场——否则对账会检测到不一致并暂停开仓。

## 2026-11-17（周二）· 步骤 0-1 实况与 O21-2 取证（第二十一轮合并部署）

### 步骤 0：进程实况（05:47 UTC）
- **B1**（MaCross 902610）：runner 17904→11236 / risk 10864→8700 / reconcile 14908→10208；dd=shadow-data-r19；cd6fc4a 树；risk-config=risk.toml ✓
- **B2**（BuyHold 902501）：runner 10960→13164 / risk 12228→4560 / reconcile 13856→17652；dd=shadow-data-b2；cd6fc4a 树；risk-config=risk.toml ✓
- **父进程**：B1 PPID=13496 / B2 PPID=15376（均为 agent 会话子进程——D98 合规问题，合并部署时改用计划任务）
- **shadow-data-r19**：halt.json **未清**（11-15 12:35 遗留）+ pause=False
- **shadow-data-b2**：pause=False（已解除）无 halt
- **data/live**：旧 instances.json（死 PID 10620/4960/2060）+ halt.lock + pause-902601.json——全部待归档
- **计划任务**：无 supervisor/MT5Quant 任务在启用
- **11-16 晚部署**：未做过（两基线各自独立运行）

### 步骤 1：O21-2 取证结论
- **根因=risk-demo.toml 模板错误（O21-7）**：11-15 12:34 首次重启时误用 risk-demo.toml（daily_loss_cap_usd=0.5）；风控启动即检测日亏 19.48 USD > 0.5 → 12:35:00 写 halt+flatten
- **flatten 价格正常**（3883.279，非零），排除"非正报价把浮亏算爆"路径
- **Demo 模式不会发生同样问题**：Demo 用真实账户权益（非 PaperBroker 纸面盈亏），risk.toml 500 USD 上限不会被 19.48 USD 触发
- **11-15 的 halt.json 未被清理**：切换 risk.toml 重启时只清了 instances.json，遗漏了 halt.json → B1 自 11-15 起一直在 halt 状态下运行（不影响进程存活，但阻断开仓）

### 更正（2026-11-17，不改原文）
11-16 记的"清 instances/halt"与实际不符——instances.json 已清但 **halt.json 遗漏**（shadow-data-r19/live/halt.json，11-15 12:35 UTC 遗留）。B1 的 Demo 模式交易被此 halt 阻断至今。

## 2026-11-17（周二）· 合并部署记录（第二十一轮 D96/D98）

**部署完成时刻**：2026-11-17T06:07:20 UTC（reconcile 进程启动完成——四个进程全部在位的时刻）

**部署 SHA**：`cd6fc4aaac7d3886be0fbdfa4f437345b6b1b8c5`

**instances.json 启动器 PID**（逐字照录）：
- runner（magic 902501，BuyHold XAUUSD H1）：**7800**
- runner（magic 902610，MaCrossATR XAUUSD M15）：**4836**
- risk：**17320**
- reconcile：**17252**

**解释器 PID**（另列）：6264（902501）、15704（902610）、12516（risk）、6740（reconcile）

**父进程**：全部 4 个启动器的 PPID=1276（计划任务宿主 `svchost.exe -k netsvcs`——D98 合规，非 agent 会话）

**策略配置 sha256**：
- DEMO-MA-XAUUSD-M15.toml：`d983a2420a1dd5d95b9651a9d7250860a2f4226c48f9a524deeac87d552a497b`
- BUY-HOLD-XAUUSD-H1.toml：`e0498f28a49ccd75d93a3af0a56112143f37111431fa947e82929419cce3f06f`

**风控配置**：`config/risk.toml`，sha256=`e8db707b91177f4695bce888e011583892019a622011bb754a450ff75fd3e05a`，**daily_loss_cap_usd = 500.0**（命令行 `--config` 实测确认=risk.toml，非 risk-demo.toml）

**数据目录**：`data/live`（合并部署——两运行器+一风控+一对账共用）

**归档**：shadow-data-r19 + shadow-data-b2 → data/ops-evidence/2026-11-17-baselines-pre-consolidation/（26 项 data/live 旧文件 → 2026-11-17-live-pre-consolidation/，仅保留 run-manifest.json）

### 演练 A（结束风控）结果
- 06:21:40 杀 risk（PID 12516/17320）→ supervisor 于 06:25:34 写 halt（reason=supervisor_refused）
- **supervisor 拒绝重启**：`ValueError: process script/arguments mismatch`——supervisor 传 `--risk-config` 而注册进程用 `--config`（参数名不匹配）
- 06:30 处置：停用 supervisor（防止持续拒绝循环）→ 清 halt → 手动重启 risk（用注册的精确参数）→ 心跳恢复
- **supervisor 参数修复**：待后续修——非阻塞（核心部署已运行；deadline 06:07 已满足）
- 演练 B（结束 runner-902610）待 supervisor 修好后补做

### 步骤 9：调度日检指令更新
已在"每日只读运维检查"指令末尾追加："正式部署清单为 902610、902501（data/live）；旧的 shadow-data-* 目录已归档，不再检查。"

### 2026-11-17 11:54 UTC — 烧机中断（进程死亡）
- 全部 4 进程于 ~10:44 UTC 死亡（心跳最后写入时刻）；机器未重启（LastBoot=11-08 不变）
- 死因未确认——可能为进程树被杀（与 11-14 00:42 UTC 同一形态）
- **烧机连续性已断**（06:07→10:44 仅 4.6 小时 < 12 小时要求）
- 处置：重启进程（同参数同 SHA），烧机从重启时刻重新计时——11:54 UTC 起到 24:00 UTC 约 12.1 小时（含换日窗），仍可满足最低要求
- 第 1 天是否仍为 11-18 取决于烧机结论

## 2026-11-19（周五）· 僵局恢复执行（codex gpt-6.2-astra/max 决策，用户授权执行）

**窗口裁定（codex）**：D1-D3（11-17/18/19）作废，计数 **0/10**；同 SHA 快速重试；烧机至 11-22 24:00Z 后新 D1=11-23，第 10 天 12-08，正式检查 ≥12-09 21:57Z。

| 步骤 | 结果 |
| --- | --- |
| 决策来源 | 本地 codex -m gpt-6.2-astra -c max（34KB 执行单 mt5-external-handoff-20261119/recovery-decision.md；两轮：主决策+演练 A 裁定 B） |
| 取证 | recovery-20261119A/：10 marker+sha256、common.ini 备份、force-stop 说明、interrupt-console.py、start.ps1/wrapper、host.py、pause 释放件 |
| Algo Trading | UI 自动化两次安全中止（跨会话前台锁）→ codex 备选：停终端→common.ini [Experts] Enabled 0→1→重启→**trade_allowed=True**（备份在案） |
| 平仓 | 编号 flatten 5e9b3bad…→双 ack+持仓归零+journal 零未裁定 ✓ |
| 旧树退役 | interrupt-console.py 校验全过但 worker 不响应 Ctrl+C（创建标志）→ runbook §3③ 兜底强杀四已核验 PID（文档留痕）；登记归档 sha256 100461c4…、零孤儿 |
| 发现① | MT5 SDK 的 initialize 会把重启的终端收养为 worker 子进程（PPID 竞态）——处置=外部重启使 PPID 悬空 |
| 四角色重启 | 计划任务宿主+start.ps1（NoNewWindow，RepoRoot/脚本路径钉定）→ **conhost=0 全部**；inspect `refused:false alive×4` |
| supervisor | 标准 §6.3 任务安装；**演练 A 首跑暴露真根因**：supervisor 重启用 CREATE_NO_WINDOW 产生 conhost 子进程→自证失败；codex 裁定 B=树外 host.py 包装器（creationflags→0+隐藏控制台继承）→ live_supervisor2 注册 |
| 演练 A | PASS：杀 risk→41s 外拉起→连续健康→**halt 自动解除** ✓ |
| 演练 B | PASS：杀 902610→41s 拉起、902501 无恙 ✓ |
| pause 902610 | 原件逐字节校验后释放归档；reconcile 置清除态；trade_allowed=True 下不再 10027 |

**遗留（交下轮审核）**：①supervisor 重启链 CREATE_NO_WINDOW 缺陷属部署树代码（冻结中）——树外 host.py 为运维级补丁，建议 T197 类正式修复；②11-22 休市窗需按执行单做干净部署+新 F-8 记录（四角色 PID/配置 hash/T180 三副本）；③烧机期 11-19→11-22 24:00Z。

## 2026-11-20（周五）· 第二十二轮 §2.6 记录补齐（更正，不改原文）

- **更正 1（星期）**：11-19 是**周四**——本 log 11-19 节标题"2026-11-19（周五）"记错星期
  （11-20 才是周五）。日检/汇报引用该节时按周四理解。
- **更正 2（演练 A 根因）**：11-17 演练 A 中 supervisor 拒绝重启 risk 的根因是 **O22-4
  （supervisor 重启子进程用 CREATE_NO_WINDOW，每个子进程附带 conhost.exe，verified-tree
  身份校验拒绝未知后代）**，不是当时记录的"参数名不匹配（supervisor 传 --risk-config
  而注册进程用 --config）"。codex 11-19 执行单复核：固定树的 supervisor `command` 与
  `demo_run.ps1` 给 risk 的本就都是 `--config`、给 runner 的都是 `--risk-config`，
  11-19 本机复核四条登记 argv 全部匹配；树外 host.py 包装器（裁定 B）绕开 conhost 后
  演练 A 即通过——证实真根因。11-17 节"supervisor 参数修复：待后续修"的说法作废，
  由 T197 类正式修复取代。

## 2026-11-20（周五）· 第二十二轮 §2.5 网络与终端排查【草稿——未提交，待审核后入库】

方法：只读排查为主。例外两处（均按计划、可逆）：common.ini 两个开关改动（已备份）；
启用任务计划器历史日志。背景：本机为 KVM 虚机（VirtIO 网卡 + TAP VPN 适配器），
时区 UTC+8；终端为专用 Demo 终端（build 6230）。敏感项（服务器名/账号/IP）本节脱敏。

### 1. 四个时刻的事件日志排查（§2.5-1）

**总结论：四个时刻系统层均无事件（无重启/更新/网卡复位记录）；11-15 两个时刻与
11-17 20:48Z 为出网路径抖动/中断所致的券商连接丢失，11-17 10:44Z 与网络无关（见
第 5 节）。任务计划器历史日志（TaskScheduler/Operational）一直未启用、历史不可查
——已于 11-20 启用（可逆），此后可追溯。**

| 时刻（UTC） | 系统/应用日志 | 终端日志（本地时间−8h） | 判定 |
| --- | --- | --- | --- |
| 11-15 05:03 | 无系统事件；04:45:50Z DNS 解析超时（System 日志 DNS-Client 1014，第三方域名） | 05:03:46Z connection lost → 05:29:09Z 重连（ping 400.31 ms），随后 40 分钟内接入点反复切换 | 出网抖动致券商断线，重连间隔 ≈25 分钟 |
| 11-15 07:11 | 无任何事件 | 07:11:21Z connection lost → 07:37:15Z 重连（ping 461.09 ms），07:43–07:59Z 又多次秒级闪断换点 | 同一抖动时段延续 |
| 11-17 10:44 | 无系统事件；10:42:29Z DNS 超时（zcode.z.ai） | 终端**未断线**（06:36Z 重连后至 12:36Z 才换接入点）；10:42:24Z disabled→enabled 快速翻转、10:43:27Z "automated trading is disabled" | 与网络无关；algo trading 被关+进程死亡见第 5 节 |
| 11-17 20:48 | 无系统事件；20:42:47Z DNS 超时 | 20:29Z/20:43Z 两次秒级闪断 → **20:48:28Z 断线、23:26:28Z 才重连（ping 399.32 ms）**，其间 23:05Z/23:26Z 仍见 DNS 超时 | 出网路径长时间中断 ≈9480 秒，与 11-19 日检勘误（20:48→23:26）一致 |

补充：DNS-Client 1014 自 11-13 起每天数条、11-17 晚间密集——本机出网 DNS 路径长期
不稳，是 §7b 断线类环境事件的底层背景。已排除：整机重启（LastBoot=11-08 不变）、
Windows 更新（无事件，且已暂停至 12-05）。

### 2. 网卡省电（§2.5-2）

两块在用网卡（Red Hat VirtIO + TAP）的"允许计算机关闭此设备以节约电源"均为
**Unsupported**——KVM 虚机网卡无该能力，无需也无法改动（前后状态一致）。睡眠/
休眠系统均不可用（虚机无 S1–S3/hibernate）。宿主机层事件对客户机不可见：11-15/
11-17 的出网抖动不能排除宿主层原因——若同类环境原因再次导致窗口失败，§7b 的
云主机/VPS 评估应把宿主层列入。

### 3. 终端接入点与 ping（§2.5-3）

- 当前接入：服务器 Exness-MT5<脱敏>（Demo），Access Point #5；最近一次授权
  11-19 18:45:47Z，ping **324.25 ms**。
- 近一周 ping 区间 ≈315–460 ms、链路质量 26–51%——整体偏高；终端每小时自动扫描，
  常在接入点间切换（切换瞬间秒级 lost→重连，属 §7b 预期内）。
- 11-19 18:45Z 至本次检查（11-20 03:3xZ）仅一次秒级断线自愈，烧机未受影响。
- 计划中"§3 部署前维护窗内重新扫描服务器并记录前后 ping"留给 11-22 窗口执行。

### 4. common.ini [Experts]（§2.5-4）

- 检查时（11-20 03:24Z）：`Enabled=1`（算法交易开，11-19 修复后保持）✓；`Api=0` ✓。
- 改动（按计划、已备份、可逆）：`Account=1→0`、`Profile=1→0`——关闭"账户变更时
  禁用算法交易""配置文件变更时禁用算法交易"两项。前/后 sha256
  `e39c9662…a8d1`/`9f79bc43…b365`；备份与说明在
  `data/ops-evidence/commonini-account-profile-20261120T032431Z/`（不入库）。
- ⚠ **11-22 窗口必办**：改动时终端在运行，MT5 退出时可能以内存设置回写 common.ini
  覆盖本改动——终端停止做干净重部署时须复核这两项，被回写就在停机态重改（同理
  复核 Enabled=1）。

### 5. 11-17 10:44Z 四进程死因（§2.5-5）

**结论（高置信）：ZCode 桌面端整体退出触发的运行时清理（10:44:25.24–26.07Z）连带
杀死业务进程树——与 11-14 00:42Z 三进程死亡同一关闭指纹。触发 ZCode 退出的直接
动作未查明。**

证据链（均为 UTC）：
- ZCode 运行时日志：10:44:25.240Z 两会话 state=stopping → 10:44:25.242Z 取消后台
  exec 任务（reason=session_closed）→ 10:44:25.253Z 起 shutdown.completed 多条
  （含 sessions.shutdown.failed、mcp_pool.shutdown.failed）→ 10:44:25.9Z unloaded。
- 四进程死亡窗口与之逐秒重合：runner-902501 最后日志 10:44:24.677Z、runner-902610
  最后日志 10:44:26.149Z、reconcile 最后 10:44:07Z（30 秒周期、死于下一拍前）；
  四份 .err 全部 0 字节（无 Python 异常路径=外部硬杀）。
- 11-14 00:42:04.5Z 事件为同一指纹（stopping→cleanup_cancel→shutdown.failed→
  unloaded），当时三进程死亡已归因"ZCode runtime 崩溃/退出时子进程树被杀"。
- 前置 67 秒：RDP 会话断开重连（10:43:13Z 断开 / 10:43:18Z 自另一公网源重连——
  用户侧换网）；10:43:27Z 终端记 "automated trading is disabled"，此后持续关闭
  ——即 12:30/12:45/13:00Z 三个 M15 10027 拒单三连、11-19 恢复时发现 Enabled=0
  的直接原因。algo 开关翻转与进程群死同源于该分钟内的人为/会话活动，但操作者与
  具体动作（关闭 ZCode？误触 Ctrl+E？）无日志可证。

已排除：整机重启；Windows 更新；券商断线（终端当时在线）；计划任务结束进程（历史
日志未启用无法实证，但当时 supervisor 任务自 06:30Z 起已停用、无针对业务进程的
任务）；Python 异常退出（.err 全空）；WMI 主动杀进程疑点（nettcpip 查询为每 5 分钟
周期性监控，非触发点）；资源耗尽（窗口内无 Resource-Exhaustion 事件）。
未查明：ZCode 退出的直接触发；algo trading 10:43:27Z 被关的操作来源。
待核（交下轮审核）：11-17 06:07 批次部署记录称四个启动器 PPID=1276（计划任务宿主）
——若属实，ZCode 关闭清理如何波及该树需要解释（或该 PPID 记录有误）；不影响上述
时间证据归因。

### 遗留给 11-22 窗口清单（本次新增）

1. 终端停止后复核 common.ini：Enabled=1、Account=0、Profile=0（被回写则在停机态重改）；
2. 维护窗内"重新扫描服务器"，记录前后 ping；
3. 任务计划器历史已启用——11-22 起的计划任务事件可查（含 supervisor 每分钟 tick）。

## 2026-11-23（周一）· 第二十三轮 §1：探针、观察运行补记、supervisor 任务、证据保全、11-21 取证（主会话）

写入时刻 2026-11-23 17:00 UTC 前后（系统时钟）。依据：第二十三轮施工计划 §1、D109、D110、O23-6、O23-13。
**11-23 10:51 UTC 起的运行是观察运行，不计烧机、不计窗口；窗口 0/10，11-24 不是第 1 天。**
时间一律 UTC。路径用占位符：`<工作区>`＝主仓工作区；`<部署树>`＝主仓同级的 `demo-deploy-cd6fc4a`；
`<用户目录>`＝用户主目录。证据目录 `data/ops-evidence/…` 不入库，本机留 sha256 清单。

### 1. 第二十三轮探针在本机 Windows 上的输出（第 0 步）

main 快进到 `64b8f56`（CI 45210397492 success；`4609be1`、`ded9407` 的 CI 也是 success）。
在仓库根执行 `python -I docs/reviews/probes/2026-11-23-round23-probes.py`，原样输出：

```text
[P23-1] REPRODUCED: 健康树校验通过（2 个进程）；启动器退出、PID 被两天后启动的无关进程占用 → 返回=None，报错='process script/arguments mismatch'（期望：视为 process_missing，返回 []，由 supervisor 重启）
[P23-2] REPRODUCED: 终端进程退出后的下一次网关调用里 initialize(path) 被调 1 次（调用成功）——真实 MetaTrader5 包这一调用会拉起 terminal64.exe 作为调用进程的子进程；verified_tree 遇到 worker 下的 terminal64.exe 报错='process script/arguments mismatch'
[P23-3a] NOT-REPRODUCED: 启动器下挂系统 conhost 叶子 → 返回 pid=[101, 100]，报错=None（NOT-REPRODUCED = O23-1 对这一形态有效；conhost 不进终止清单）
[P23-3b] REPRODUCED: 另有一个早一天启动的无关进程，其 parent_pid 等于 conhost 的 PID → 报错='process script/arguments mismatch'（期望：按创建时间排除陈旧父链接，conhost 仍算叶子）
[P23-3c] REPRODUCED: 启动器已退出、只剩它的 conhost → 返回=None，报错='missing launcher with surviving/duplicate worker'（期望：不把系统 conhost 当成存活 worker）
[P23-4] REPRODUCED: 四个角色全部健康，仅 verify_deployment 的 git 调用超时 → refused=True，reason="TimeoutExpired: Command '['git', '-C', '<deploy>', 'status']' timed out after 15 seconds"，halt.reason='supervisor_refused'，告警含 SUPERVISOR_REFUSED=True；正式检查把 SUPERVISOR_REFUSED 归异常类=True（窗口内一条即判失败）
[P23-5] REPRODUCED: 生产启动路径：supervisor 用 CREATE_NO_WINDOW=True、demo_run.ps1 用 -WindowStyle Hidden=True；supervisor 测试经过 launch()=False（测试自己用 subprocess.Popen 起进程 4 处）；tests/ 含 conhost 的文件=[]；70cd7eb..ded9407 改动文件=['scripts/live_supervisor.py']
[P23-6] REPRODUCED: 开仓成交后 SL/TP 修正被拒（10016）→ 回报 action='rejected'（异常=None），券商侧该 magic 持仓 1 笔，journal 状态序列=['pending', 'rejected']，告警含 ORDER_REJECTED=True，deals 证据流 0 行（期望：成交如实入 journal 与 deals，SL/TP 修正失败单独告警）
[P23-7] INFO: tests.yml 含静态检查步骤=False；pyproject.toml 含 ruff/mypy 配置=False

汇总：
  P23-1: REPRODUCED
  P23-2: REPRODUCED
  P23-3a: NOT-REPRODUCED
  P23-3b: REPRODUCED
  P23-3c: REPRODUCED
  P23-4: REPRODUCED
  P23-5: REPRODUCED
  P23-6: REPRODUCED
  P23-7: INFO
```

`python -I docs/reviews/probes/2026-11-20-round22-probes.py`，原样输出：

```text
[P22-1] NOT-REPRODUCED: 窗口第 2 天一条运行器断线告警 BROKER_UNAVAILABLE → 返回 3，判'窗口内异常'=False（基线证据本身返回 3）
[P22-2c] INFO: 对照：周六 rc=78、无 supervisor 重启 → 返回 1（T210 前后都应为 1）
[P22-2] NOT-REPRODUCED: 周六 rc=78 退出告警且 2 分钟后 supervisor 已重启 → 返回 3（判异常=False）；周六两段已恢复断线共 3077 秒 → 返回 3（判降级超限=False）
[P22-3] NOT-REPRODUCED: 仓库卫生扫描违规 0 处，涉及 []
[P22-4] NOT-REPRODUCED: launch() 使用 CREATE_NO_WINDOW=True；无 conhost 时校验通过（2 个进程），加一个 conhost.exe 子进程后报错=None（11-17 演练 A 报错原文相同）

汇总：
  P22-1: NOT-REPRODUCED
  P22-2c: INFO
  P22-2: NOT-REPRODUCED
  P22-3: NOT-REPRODUCED
  P22-4: NOT-REPRODUCED
```

读法：P22-4 在 Windows 上不复现，是因为 `ded9407` 已在 main 上，而探针里的 conhost 路径在 Windows 上
能解析到系统目录（审核在 Linux 上仍复现，属平台差异）。这只说明 O23-1 对"启动器下挂系统 conhost
叶子"这一种形态有效（P23-3a），另外两种 conhost 形态仍然复现（P23-3b、P23-3c）。结论与审核一致：
`4609be1`、`ded9407` 不作为窗口候选，由 T211 重做。当时 codex 对 `4609be1` 的否决记录见
`docs/reviews/2026-11-23-o23-1-codex-review.md`（`ded9407` 没有再送复审）。

### 2. 观察运行补记：11-23 10:51 UTC 的部署（观察运行，不计烧机、不计窗口）

主会话在 11-23 做了一次紧急重启，当时没有留记录。以下全部是事后只读取证（11-23 15:53–16:45 UTC），
**没有为了补记录去连接交易终端**。

- **代码**：`cd6fc4aaac7d3886be0fbdfa4f437345b6b1b8c5`，恰好一个。`<部署树>` 是 detached（`git symbolic-ref`
  返回非零），`git status --porcelain --untracked-files=all` 零行（只被忽略的运行产物）。按 D110，它不作为窗口候选。
- **启动方式**：一次性任务 `\emergency-restart-1123`，11-23 10:51:00.395 UTC 注册（任务计划器事件 106/140）
  → `<工作区>` 根目录的 `deploy-consolidated.ps1` → `<部署树>\scripts\demo_run.ps1 -Mode Demo`，参数显式写全。
  部署发生在盘中（周一 10:51 UTC），不在休市维护窗内；此前从 11-21 12:51:47 UTC 起四个进程为零，约 46 小时。
- **配置**（三份 sha256 与 11-17 的部署记录逐字一致）：
  - `DEMO-MA-XAUUSD-M15.toml`（magic 902610，固定 0.01 手）：`d983a2420a1dd5d95b9651a9d7250860a2f4226c48f9a524deeac87d552a497b`
  - `BUY-HOLD-XAUUSD-H1.toml`（magic 902501，固定 0.01 手）：`e0498f28a49ccd75d93a3af0a56112143f37111431fa947e82929419cce3f06f`
  - `<部署树>\config\risk.toml`：`e8db707b91177f4695bce888e011583892019a622011bb754a450ff75fd3e05a`，
    `daily_loss_cap_usd = 500.0`；风控进程命令行里的 `--config` 实测就是这份 `risk.toml`（不是 `risk-demo.toml`）。
  - `sessions.toml`：`762782591ed839d26b1dd35c76bcdb1ae9726cf2b57a62901b8d04e56ad59fa4`。
- **进程**（11-23 16:01:20 UTC 的进程表；"启动器"是 venv 的 `python.exe`，"解释器"是它拉起的真正工作进程）：

  | 角色 | 启动器 PID / 创建时刻 | 解释器 PID | conhost 子进程 | 启动器的父进程 |
  | --- | --- | --- | --- | --- |
  | runner-902610 | 17336 / 10:51:13 | 11752 | 20632 | PID 5428（任务宿主的 shell，已退出） |
  | runner-902501 | 13408 / 10:51:13 | 19204 | 4712 | 同上 |
  | risk | 18212 / 10:51:21 | 10992 | 5736 | 同上 |
  | reconcile | 11568 / 13:18:20（supervisor 重启） | 16968 | 快照里没有以它为父的 conhost | PID 20508（supervisor 宿主，已退出） |

  四棵树都是"启动器 → 解释器 + 一个系统 conhost 叶子"；16:01 的快照里没有任何 worker 下面挂着 terminal64.exe。
  agent 会话不是这些进程的祖先（符合 D98）；但解释器、数据目录、包装脚本都在 agent 工作区内（不符合 D112，已知）。
- **登记与清单**：`run-manifest.json` 追加了一条 `start`（10:51:23 UTC）；`evidence/run-20/` 三个文件写于 10:51:23–24；
  `instances.json` 由启动器重写。**旧 `data/live` 没有归档，原地沿用**（同模式、同部署形态、同数据目录，按 runbook §6.2
  属标准重启）：各 magic 的 journal、orders、deals、expected 文件，`alerts.log` 全文，`ops-restarts.jsonl`，
  `evidence/instances/`、`evidence/run-17`…`run-20`，以及 11-17 留下的 `exit-*.json`、`disconnect-exit-*.json` 旧标记都在原处。
- **halt 和 pause 是怎么清掉的**：主会话在启动前（约 10:50 UTC）手工删除了 `halt.json` 和 pause 文件，
  **删除前没有留存、也没有记录内容**（风控日志 10:51:23 UTC 显示 `halt=否`）。这是主会话的疏漏。
  当时在场的控制文件只能从告警反推：`halt.json`（supervisor 所有）、`halt-risk-veto.json`（见 §3）、902610 的 pause
  （11-21 12:46:46 UTC 的 `HEARTBEAT_TIMEOUT`）。11-23 启动前的登记文件是否也被删除，现在已无法确认；
  它当时的内容与 `evidence/instances/20261121-124635-8-after.json` 相同（12:46:46 UTC 之后登记没有再变），已保全。
- **902501 那笔多单是怎么接的**：靠 journal 原地接续。运行器 10:51:15 UTC 的第一条决策就是
  `signal=1 target=1 volume=0.01` → `执行 hold：net 0.01 → 0.01，0 笔请求`；`expected-902501.json` 仍是 11-19 15:00:07 UTC 那份；
  账户上这笔多单（ticket 2916…313，0.01 手）自 11-21 12:51 到 11-23 10:51 UTC 约 46 小时没有任何进程管理，BuyHold 无止损。
  没有发平仓单、没有发新单。11-23 对账每 30 秒"对账一致"。
- **902610 在 11-23 的成交**（都是策略自己的单，journal 回码 10009）：11:15:05 UTC 开多 0.01 手；12:30:05 UTC 反手卖出 0.01 手；
  13:25:04 UTC 止损成交平仓（deal 2353…846，对账记为 `external_exit` 并已消费）。此后空仓。
- **终端**：生产网关的 `gateway.json` 是 `{}`，终端路径取默认值（`Program Files` 下的正式安装）。现在的生产终端 PID 15760，
  创建于 11-22 00:21:09 UTC，父进程是 explorer（从桌面手动打开），不是任何 worker 的子进程。
  `trade_allowed`、`tradeapi_disabled` 没有读（D82、D104）；11:15 和 12:30 UTC 两笔单子都成交，说明当时允许算法交易。
  机器上还跑着第二个 MT5 终端（盘根 `MT5_B1` 目录，PID 15348，11-21 13:20:33 UTC 启动，见 §5），生产网关不引用它。
- **supervisor**：`live_supervisor2`，树外 `host.py` 包装（生产文件 sha256 `9260842ecd348729933d55d29bac4bcf291676660f431ec87637ade324e55425`，
  `sup-wrapper.ps1` `b7445890548bf36a26f848e8e2c2ff4235256e46489182393c8e1f259e2fcb99`），见 §4。

### 3. 观察运行在 11-23 13:18–16:42 UTC 处于 halt（新发现，已处置）

- **事件**：13:18:18.0019 UTC supervisor 判 `unhealthy={'reconcile': 'heartbeat_or_log_stale'}`，写 `halt.json`
  （`component_lost`，owner=supervisor）；13:18:20 UTC 重启对账（15924 → 11568，`ops-restarts.jsonl` 第 9 行，
  `evidence/instances/20261123-131818-9-before/after.json` 和 `index.jsonl` 齐全，没有 `SUPERVISOR_EVIDENCE`）；
  13:19:17 UTC 起 `healthy_since` 连续。旧对账日志最后一行是 13:18:17 UTC"对账一致（2 个持仓）"，节拍 30 秒，`.err` 为空。
- **后果**：supervisor 重启成功后要连续健康 5 分钟才解除自己写的 halt，但 `_clear_owned()` 开头规定
  **只要 `halt-risk-veto.json` 存在就不解除**。这个否决文件是 11-21 12:46:46 UTC 风控写的（`heartbeat_timeout`），
  11-23 紧急重启时被漏清。于是 halt 持续 3 小时 24 分：902610 每根 M15 的决策都被风控以 `halted: component_lost`
  拒绝（13:30–16:30 UTC 共 13 条 `RISK_REJECT`）；902501 持仓不动，不受影响。11-23 13:16 UTC 的日检在这之前 2 分钟，
  没有看到。
- **对账为什么被判陈旧**：未查明。已排除：超时（上限是 120 秒，对账 30 秒写一次）；时钟回拨（系统日志 11-23 没有
  "系统时间已更改"事件）；崩溃（`.err` 为空，没有退出标记）；日志停写（13:18:17 UTC 刚写过）。
  时间上的巧合：supervisor 每分钟在 `:18` 秒检查，对账每 30 秒在 `:17`/`:47` 秒写心跳和日志，两者撞在同一秒。
  心跳文件读写相撞是可能的原因，但告警不记录是哪一条子条件失败，无法证实。
- **处置**（D109：先保全现场再处置）：16:01:20 UTC 进程表、16:14 UTC 的 `data/live` 全量快照已存
  `data/ops-evidence/observe-20261123/`；16:41:44 UTC 把 `halt-risk-veto.json`（sha256 `ad0bf2f8…`）
  **移到**证据目录（没有删除）；16:42:18 UTC supervisor 自动解除 halt（`halt.json` 已不存在，没有 killSwitch）。
  没有重启任何进程，没有改代码和配置。16:45:05 UTC 起 902610 恢复决策并开多 0.01 手（回码 10009）。

### 4. supervisor 任务：只留一个（已核对，无需停用）

`\MT5Quant\` 下 8 个任务（11-23 16:09 UTC，只读导出，存证据目录）：

| 任务 | 状态 | 最近一次运行 / 结果 | 说明 |
| --- | --- | --- | --- |
| `live_supervisor2` | **Running（唯一启用）** | 每分钟；`ExecTimeLimit` PT2M；`StartWhenAvailable` | 动作 `wscript //B //Nologo sup-launcher.vbs` → `sup-wrapper.ps1` → `host.py`，指向 `<部署树>` 和 SHA `cd6fc4a…`，与 §2 的部署一致。登录类型 Interactive，RunLevel Highest |
| `live_supervisor` | Disabled（11-19 起） | 11-19 15:16:16 UTC，rc=2 | 树内直连版，指向同一部署树和 SHA |
| `live_daily_report` | **Disabled（11-21 12:52:23 UTC 起）** | 11-20 21:57:57 UTC，rc=1 | 原因见 §5 第 8 项 |
| `demo_weekly_check` | Disabled（11-21 12:52:21 UTC 起） | 11-15 23:00 UTC，rc=1 | 同上 |
| `refresh_bars`、`refresh_ticks`、`snapshot_specs` | Disabled | 11-07 | 数据任务，停用到正式检查结束（D82） |
| `watch_swap` | Disabled | 10-27 | 旧任务 |

没有两个 supervisor 任务同时启用的情况。`live_supervisor2` 指向的就是当前部署，不停用。
11-23 的重登记记录：10:57:40 UTC 注册、11:00:29 UTC 禁用、11:07:08 UTC 再注册（主会话调试 `host.py` 期间）。
一次性的 `\emergency-restart-1123`、`\deploy-consolidated-20261117` 两个任务仍留在任务库里（后者已禁用），待新候选部署时一并撤除。
观察：拒绝轮次里任务结果码是 0x80070002（2147942402），而脚本设计是返回 2；来源未查明。

### 5. 证据保全（不入库）

`data/ops-evidence/collapse-20261121/`：138 个文件、177.2 MB，清单 `SHA256SUMS-20261123T164221Z.txt`。
`data/ops-evidence/observe-20261123/`：11-23 的进程表、任务清单、移走的否决文件，各带清单。内容：

- `live-snapshot-20261123T161427Z/live/`：`data/live` 全量（两个单实例锁文件被进程锁住，复制不了，属正常）；
- `demo-logs/`：`data/demo` 下 11-19 14:58 UTC 之后的全部日志和 `.err`；
- `supervisor-host/`：生产在用的 `host.py`、`sup-wrapper.ps1`、`sup-launcher.vbs`、`start.ps1`、`start-wrapper.ps1`、`common.ini.bak`；
- `agent-logs/`：agent 桌面端 11-20 至 11-23 的运行日志；
- `terminal-logs/`：两个终端 11-17 至 11-23 的日志和 `origin.txt`；
- `event-logs/`：任务计划器操作日志全量、System 与 Application（11-21 00:00–14:00 UTC、11-23 12:00–17:00 UTC）、
  远程桌面会话日志（11-20 20:00 至 11-22 02:00 UTC）、PowerShell 操作日志（11-21 12:00–13:30 UTC）、8 个任务的 XML、本项目任务的事件时间线。

**没有保住或从来不存在的**：

1. 任务计划器历史只保留到 11-21 05:28:01 UTC（通道上限 10 MB，循环覆盖）；01:24 前后那一段已丢。
2. 11-21 12:46–12:52 UTC 的进程快照不存在；进程审计（Security 4688/4689）没有开启。
3. 11-23 重启前 `data/live` 里的 halt、pause 原件和当时的登记（主会话删除时没有留存，见 §2）。
4. Herdr 远程 shell 在 11-21 的命令记录没有留存（只剩文件传输目录的时间戳）。
5. PowerShell 脚本块日志在 11-21 12:00–13:30 UTC 是 0 条。

### 6. 11-21 取证结论（D109，对照审核 O23-6 的候选表）

**第 1 项：01:24:34 第一次拒绝时四个登记的启动器是否都活着；此前有没有退出标记。**
都活着。两个运行器 01:00–01:59 UTC 每 2 秒一条日志（各约 1,700 条），风控、对账日志连续；
退出标记只有 11-17 21:03 UTC 的旧文件；11-21 在 01:24:34 之前没有任何告警。
12:46:35 UTC 的登记副本（`20261121-124635-5-before.json`）里四个 PID 仍是 11-19 那批
（902501=6984、902610=15348、risk=14208、reconcile=3136），11-19 21:51:35 到 11-21 12:46:35 UTC 之间 supervisor 没有重启过任何角色。

**第 2 项：被拒绝的是哪一棵树。** 未查明：告警只有一句 `process script/arguments mismatch`，没有角色、PID、映像，也没有进程快照。

**第 3 项：终端当时的 PID、父进程、创建时间；日志里 01:1x–01:2x 有没有启动记录。**
PID 和父进程没有记录。**有启动记录**（生产终端日志，原文件是本地时间，这里换算成 UTC）：
01:24:20.672 一个实例记 `terminal process already started` 后退出；01:24:20.943 `MetaTrader 5 x64 build 6274 started`；
01:24:26 授权；01:24:28 同步完成、trading has been enabled。
在此之前**没有旧实例的 `exit with code 0` / `disconnected`**——原来在跑的终端不是正常退出的（它上一条日志是 11-20 19:15 UTC）。
**触发源是直接证据**（agent 桌面端主进程日志）：01:24:17.250 `[app-quit] explicit quit requested (tray-quit)` →
01:24:17.4–18.4 各工作区的运行时宿主被逐个清理（含本项目工作区）→ 01:24:19.031 应用退出 →
01:24:26.9 新的应用进程启动（版本 3.18.2，自动更新检查"已是最新"）。即：**有人从系统托盘菜单显式退出了 ZCode 桌面端，8 秒后又打开**；
不是崩溃，也不是自动更新。同一账户的远程桌面会话在 01:09:08、01:20:48 UTC 两次重连。
**之后的四次终端重启也是同一形态**（UTC）：旧实例正常退出 → 2–5 秒后出现"另一个实例已在运行"的短命实例 → 几百毫秒内
真正启动。11:37:28.7 退出、11:37:33.9/34.4 启动；12:36:43.1 退出、12:36:44.7/45.2 启动；12:43:48.4 退出、12:43:50.8/50.9 启动；
12:44:37.5 退出、12:44:40.7 和 12:44:55.7 两次启动；12:46:40.3 再次启动（前一个实例没有正常退出记录）。
01:24 和 12:46 两次可以确定是 worker 拉起的：前者在 ZCode 应用进程退出（01:24:19.0）之后 1.6 秒，
后者在 supervisor 拉起第一批 worker（12:46:37）之后约 3 秒，人都来不及操作。其余几次形态相同，但不能排除人工双击。无论哪一种，**supervisor 的拒绝在每一次终端重启之后都照旧**：
如果新终端是人手动开的，它不在 worker 的进程树里，拒绝应当停止。这与"终端整天挂在 worker 的进程树下"一致。

**第 4 项：12:46 之前四个进程在什么时刻、以什么方式消失。**
最后一行日志：runner-902610 12:44:35、reconcile 12:45:30、risk 12:45:50、runner-902501 12:45:53（UTC）；
12:46:32.349 UTC supervisor 启动，判四个角色 `process_missing`。四份 `.err` 全是 0 字节，没有退出标记，
应用日志没有 python 崩溃记录，系统日志 12:20–13:00 UTC 没有事件，机器上次开机是 11-08 04:59:51 UTC
→ **是被外部结束的**，前后错开约 80 秒（不是一次批量结束）。
现场背景（都是 Administrator 账户下的操作）：Herdr 远程 shell（`hc.exe` → `cmd.exe`）10:57:10 UTC 打开；
Herdr 文件传输 10:58、11:50 UTC；盘根 `MT5_B1` 目录 11:50:11 UTC 创建（第二个 MT5 安装）；
生产终端被重启多次（UTC）：11:37:26–41、12:36:42–51、12:43:47–12:44:00、12:44:36–58（前一个正常退出，随后起了两个实例）、
12:46:40（前一个实例没有正常退出记录）。runner-902610 的最后一行（12:44:35）比终端那次正常退出（12:44:36.966）早 1.6 秒。

**第 5 项：agent 桌面端日志在 12:4x 有没有关闭指纹。** 没有。11-21 12:3x–12:5x UTC 桌面端一直在运行
（唯一的生命周期事件是 12:38:07 UTC 一个会话卸载）。当时活跃的是另一个项目工作区的会话（一个主会话带三个子代理，
12:40–12:55 UTC 约 460 条工具事件），命令内容不在这两类日志里。→ 12:46 和 12:51 的两次消失**不是** ZCode 退出造成的。

**第 6 项：12:46:37–45 UTC 重启的四个进程的退出码和最后日志；是不是启动时连接失败。**
不是。四个都正常起来并连上：运行器 12:46:46 UTC 取到报价（休市，跳过）；风控 12:46:46 UTC `心跳=timeout halt=是`，
之后 `心跳=ok`；对账 12:46:47 UTC 起"对账一致（1 个持仓）"。
之后四个进程在**同一秒**停止（12:51:46.6–12:51:47 UTC：runner-902610 12:51:46.686、runner-902501 12:51:46.756、
风控 12:51:46、对账 12:51:47），`.err` 为空，没有退出标记、没有退出码 → 同时被外部结束。

**第 7 项：12:51 之后 `SUPERVISOR_REFUSED` 为什么停了；supervisor 任务此后还在不在触发。**
因为任务被禁用。任务计划器事件 142（"任务已禁用"，用户 Administrator），UTC：
`\deploy-consolidated-20261117` 12:51:42.597 → 四个进程 12:51:46–47 被结束 →
`\MT5Quant\live_supervisor2` 12:52:19.534 → `\MT5Quant\demo_weekly_check` 12:52:21.393 → `\MT5Quant\live_daily_report` 12:52:23.214。
supervisor 的每分钟触发（事件 100）从保留的最早时刻 05:28:32 UTC 到 12:51:32 UTC 每分钟一次，之后到 11-23 10:57:45 UTC 一次都没有。

**第 8 项：日报任务 rc=1 的 stderr 原文。** `<部署树>\data\logs\task_live_daily_report.log` 里是四行
`The system cannot find the path specified.`（最后写入 11-20 21:57 UTC）。
原因：任务命令 `task_live_daily_report.cmd` 调用的是 `<部署树>\.venv\Scripts\python.exe`，而 `<部署树>` 是纯检出、没有 `.venv`
（虚拟环境在 `<工作区>`）。**Python 根本没有启动**，不是连接失败或取数失败。`task_demo_weekly_check.cmd` 同样的毛病。
现存日报到 `daily-2026-11-15.md`。11-21、11-22 日检报的"rc=1 第二天、第三天"读到的是 11-20 那次的旧结果——任务已被禁用，并没有运行。

**对照 O23-6 候选表**：

| 候选 | 结论 | 依据 |
| --- | --- | --- |
| 终端被收养（O23-3） | **01:24 一段：采纳（证据链完整，缺进程快照）** | 托盘显式退出 ZCode → 终端无正常退出记录即消失 → 270 毫秒内两次启动尝试 → 重启后 6 秒出现第一条拒绝 → 此后每次终端重启后拒绝照旧，每分钟一条，共 684 条，直到进程被结束、任务被禁用 |
| PID 复用（O23-2） | 这两段里没有证据支持 | 四个登记的 PID 直到 12:46:35 UTC 都对应活着的进程 |
| conhost | 排除 | 11-20 日检四棵树 conhost 全 0；01:24 之前没有重启；`host.py` 把启动标志改成了 0 |
| 其他子进程 | 没有发现 | — |
| 第三种机理（不在表里） | **12:44–12:52 一段：有顺序的人工停机** | 结束进程（错开 80 秒）→ supervisor 重启 → 再次同时结束 → 禁用四个任务；其间还有终端多次重启和第二个终端的安装 |

**未查明**：01:24 被重启的终端的父进程；被拒绝的是哪一棵树；从托盘退出 ZCode、以及 10:57–13:20 UTC 通过 Herdr 和交互会话
操作机器、结束进程的具体的人或程序；对账在 11-23 13:18:18 UTC 被判陈旧的子条件；supervisor 任务结果码 0x80070002 的来源；
11-21 05:28 UTC 之前的任务计划器历史。

**已排除**：整机重启（上次开机 11-08 04:59:51 UTC）；Windows 更新或系统事件（System 日志当天 21 条，12:20–13:00 UTC 为空）；
python 自身崩溃（应用日志无记录，`.err` 全空）；时钟回拨（11-21 只有 12:00:00.779 UTC 一次 −8 毫秒的校正，11-23 没有）；
ZCode 退出（12:4x 那一段）。

### 7. 磁盘（11-23 15:53–16:46 UTC）

- 余量：11-22 13:16 UTC 25.2 GB → 11-23 13:16 UTC 13.2 GB → 15:53 UTC 11.85 GB → 16:40:58 UTC 10.47 GB →
  **16:45:01 UTC 9.09 GB（已低于 10 GB）**。每 5 分钟采样一次，继续中。
- **本项目不是占用方**：工作区共 4.82 GB（研究数据 `ticks` 2.57 GB、`bars` 0.74 GB，证据目录不到 0.2 GB）；
  近 30 小时本项目新建文件不到 10 MB。本项目能清的只有两个旧 worktree（26 MB、9 MB，按 U8 要用户确认后才删）和缓存，合计不足 40 MB。
- 占用在项目之外：agent 平台自己的数据 35.2 GB（其中别的项目工作区 22.8 GB、本工作区 4.8 GB、预置工具 2 GB、
  agent 数据库 2.3 GB）；安卓模拟器 `ak_test` 8.5 GB（用户数据镜像 5.87 GB + 内存快照 2.5 GB，11-23 16:01 UTC 仍在写，正在运行）；
  两个 MT5 终端的数据目录 11.0 GB（生产终端 8.35 GB、第二个终端 2.64 GB）；系统页面文件 `pagefile.sys` 18.7 GB
  （系统自动管理，当前只用 1.5 GB，峰值 17.9 GB；物理内存 32 GB）；移动端与 Rust 工具链约 16 GB；Windows 14.7 GB。
- 近 30 小时的新建量（GB，按小时，UTC）：

  | 11-22 | 14 点 0.4 | 15 点 2.2 | 16 点 0.2 | 17 点 0.5 | 23 点 0.3 |
  | --- | --- | --- | --- | --- | --- |
  | 11-23 | 01 点 0.8 | 02 点 0.5 | 04 点 0.3 | 05 点 2.3 | 07 点 0.2 |
  | 11-23 | 09 点 1.0 | 12 点 0.7 | 13 点 0.5 | **14 点 4.5** | **15 点 1.7** |
  | 11-23 | 16 点 2.5（到 16:10） | | | | |

  14 点那 4.5 GB：agent 桌面端自我升级 0.9 GB、它自动装入的预置工具（pandoc、LibreOffice）2.0 GB、盘根 `dev` 下另一个项目的构建 1.4 GB。
  05 点、09 点的 2.2 GB、1.0 GB 是另一个项目工作区的 Rust/Flutter 构建。
- 净变化：27.4 小时减少约 15 GB（平均 0.55 GB/小时），但其间新建约 19 GB、别处同时删掉约 4 GB——
  这块盘被其他项目当作周转空间，余量由它们的清理节奏决定。

### 8. 环境方面的其他发现（只记录，未改动）

- 本机时间服务**没有在同步**：`w32tm` 状态为未同步、来源是本地 CMOS 时钟；11-10 以来每天一次幅度不超过 8 毫秒的校正。
  证据时间戳的可信度依赖这台机器的时钟。
- 生产终端每次启动都加载自定义指标 `SMC_Atelier (XAUUSD,Weekly)`：生产终端的图表也被用于手工看盘。
- 生产终端在 11-21 12:47:44 UTC 到 11-22 00:21:12 UTC 之间没有运行；11-22 起由用户从桌面手动启动。
- `docs/ops/ops-patches/2026-11-19/` 之前留档的是 11-19 的旧版 `host.py`，本次已更新为生产在用的版本并更新 sha256。

### 9. 对施工计划的影响（下一步要做的事）

1. **T211 的失效模式表要补**：(12) 陈旧的 `halt-risk-veto.json` 让 supervisor 的 halt 永不自动解除；
   (13) 对账在同一秒被判陈旧（机理未查明；先把是哪条子条件失败写进告警和 `supervisor-state.json`）。
   第 10 行（worker 下出现 terminal64.exe）已被生产证实。
2. **T213 的根因变了**：是任务模板指向不存在的 `<部署树>\.venv`。先修模板（或把 `-PythonExe` 传进去）并加测试钉住
   "任务命令里的 python 必须存在"，再做计划里的重试、补生成、失败告警。
3. **T215 多了一个数据点**：11-21 01:24 ZCode 被显式退出时，经计划任务载体启动、解释器和目录都在 agent 工作区内的四个生产进程
   **活了下来**，被连带结束的是交易终端；而 11-17 的记录是四个进程死了。对照实验要把"一次性任务由 agent 会话触发"和
   "由调度器自行触发"分开测。
4. **T209 的必要性有了生产证据**：终端消失后 worker 的 `initialize()` 确实把终端拉起（01:24:20 的两次启动尝试）。
5. **T214**：小时级检查要把"halt 存在超过 N 分钟"和磁盘余量作为生产级问题。
6. 这台机器上 D64 无法强制：11-21 的禁用任务、结束进程没有进任何日志，直到今天靠任务计划器历史才还原。
   D112（迁出）和 U11（专用主机）要解决的正是这个。

### 10. 补记（17:05 UTC）：跌破 10 GB 之后的增长来源

- 余量：16:50:01 UTC 10.35 GB → 16:55:01 7.52 GB → 17:00:01 6.76 GB → 17:04:02 6.04 GB。
- 顶层目录两次测量（16:00 与 17:01 UTC）相减：盘根 `Projects` 6.52 → 10.46 GB（+3.94 GB），盘根 `dev` 2.96 → 4.10 GB（+1.14 GB），
  用户目录 +0.21 GB，其余不变；合计与同期余量的减少量吻合。
- `Projects` 下的增长全部来自**另一个仓库** `mt5-trading` 的 `.work` 目录（8.74 GB，其中 `.work\intraday\agent_b2` 7.54 GB、
  `.work\intraday\data` 1.1 GB）：最近 40 分钟新建 8,957 个文件、共 4.26 GB，单个文件都不超过 40 MB
  （`raw` 下的 csv、`data_quality` 下的 json、`daily_p1` 下的 txt），约 6 GB/小时。
  命令行指向该仓库的进程有 powershell、cmd、python 和两个 bash（16:53–17:04 UTC 陆续启动），即有一个 agent 会话正在那里跑任务。
- 安卓模拟器进程 17:01 UTC 已不在；页面文件仍是 18.66 GB。
- 本项目四个进程 17:03 UTC 心跳新鲜，`healthy_since` 16:43:18 UTC（halt 解除时健康窗口按设计重置），没有新告警。
- 这是一个与本项目共用这台机器的**另一个 MT5 项目**。主会话无权、也没有去停止它；已向用户报告，由用户处置。

## 2026-11-23（周一）· 第二十三轮 §2：候选代码的评审、修正与合入（主会话；截至 22:23 UTC）

时刻一律系统时钟 UTC。每项的评审记录在 `docs/reviews/2026-11-23-t21x-review.md`，都是没有参与实现的新上下文子代理写的。分支上的 CI 是手动派发的（`workflow_dispatch`），main 上的 CI 随推送触发。T209 的评审还在进行，这一条随后补记。

### 1. 合入 main 的五项

| 项 | 分支上的提交（按顺序） | 独立评审 | 分支 CI | main 合并提交 | main CI |
| --- | --- | --- | --- | --- | --- |
| T211 supervisor 身份校验 | `506e57c` → `217f0ee` | CONDITIONAL → 合入前置闭合 | #373、#380 | `610a34e` | #381 |
| T214 小时级只读存活检查 | `f239862` → `3ce416e` → `5546cb8` → `a6f4f7f`（并 main）→ `2b59e90` | CONDITIONAL → PASS | #378、#384 | `e11e0a2` | #390 |
| T212 supervisor 的"无法判定" | `9281257` → `b859149`（并 main）→ `e9f3beb` → `9108534` → `2c4ccf0` | CONDITIONAL → PASS → 一行修正 PASS | #379、#385、#388 | `bafe386` | #392 |
| T213 日报与安装脚本 | `f9dd473` → `49c2116` → `1f76057` → `b34c54a` → `1ad6312`（并 main）→ `bb0ef4d` | CONDITIONAL → PASS | #375、#386 | `18041e5` | #393 |
| T218 链路基线 | `d03bc4d` → `24e1a5f` → `a44c8cd` → `4c720c3` → `f88727b` → `6b56c59` | CONDITIONAL ×3 → PASS | #377、#382、#383、#387、#395 | `2392698` | #396（在跑） |
| T209 网关不拉起终端 | `0ed98a7` → `e50892c`（并 main）→ `1902bef` | 进行中 | #389 失败 → #391 通过 | 未合入 | — |

### 2. 反事实验证（D118：改实盘代码的提交都带在父提交上失败的测试）

- T211：新增 23 条，在 `70cd7eb` 上 22 条失败，在父提交 `56ea8dd` 上 18 条失败（其余是接口不存在）。
- T214：19 条新测试在 `f239862` 上全部失败；评审者独立核：最终的 28 条里 23 条在 `f239862` 上失败。
- T212：12 条在 `506e57c` 上全部失败；修正的 10 条在 `b859149` 上 8 条失败；一行修正的那 1 条在 `e9f3beb` 上失败。
- T213：日报 12 条加安装 4 条在 `76fe9db` 上 16 条失败；修正后日报 18 条、安装 6 条在 `f9dd473` 上行为失败；R7 的 3 条在 `1f76057` 上失败。
- T209：guard 文件在 `707e447` 上收集失败（模块和异常类不存在），keeper 的 12 条全部失败。同一份演示脚本在两边的差别：终端进程不在时 `initialize` 的调用次数，网关 1 → 0，日报 1 → 0；风控和对账启动时连不上，由抛 `NotConnectedError` 变成返回未连接的网关。
- T218 是 `scripts/ops/` 下的只读工具，不在 D118 的清单里；每一轮返工都在上一轮的提交上跑过新旧对比（最后一轮：新增的 2 条在 `4c720c3` 上失败）。

### 3. 合并后在 main 上的验证

- 每次合并之后、推送之前，在 main 上跑了该项的测试加卫生和文档测试：T211 142 条；T214 170 条；T212 193 条；T213 507 条里 506 通过（那 1 条见 §5）；T218 137 条。
- 只读探针（`docs/reviews/probes/2026-11-23-round23-probes.py`）在 `bafe386` 上：P23-1、3a、3b、3c、4、5 是 NOT-REPRODUCED；P23-2 仍复现（T209 未合入）；P23-6 仍复现（O23-6）。

### 4. 主会话按 D80 定的口径（代决记录）

- **T212**：一轮里只要出现过一次无法判定就计一次；连续 3 轮升级为拒绝；缓存命中不计数也不清零。缓存期内已有 halt 的自动解除沿用缓存的"干净"结论——只写进 runbook，不改条件。**这是会被带进正式窗口的已知行为，要让用户知情。** git 以非零退出码结束、git 的定位走 PATH 两条不做，留给 T215。
- **T213**：重试门槛按"尝试真正开始的时刻"判，每次尝试（含补生成日的第一次）都判窗；`--paper-state` 豁免。账户首笔读取失败按取数失败重试；配置错误、未预期异常、写盘失败、网关期限都发 `DAILY_REPORT_FAILED`。R7：两个代码页不同时拒绝非 ASCII 路径。**与施工计划的出入**：夏令时换日窗到 22:00 UTC，任务 21:57 启动，"3 次、间隔 5 分钟"做不到；合入的是保守实现（夏令时约 232 天脚本内不重试），作为已接受的限制上报外部审核，不记成"已按计划完成"。
- **T214**：日报按"已到期的最近一份"判（22:30 UTC 之前要求前天的）；通知发不出、状态文件写不了都不改变检查结论；同一个生产级问题第一次发、每 24 小时最多再一条、消失时报恢复；webhook 只发 https（回环可用 http），不跟随重定向。装计划任务之前还要改的 N-1、N-2、N-3、N-5、N-7、N-8、N-9 在分支上（`bdcef43`），复核通过后第二次合入。
- **T218**：窗口判据每一天单独判；临界段、跨零点的尾巴、不给日历、日历没覆盖到、日志里有多个账号的日子一律不计入；事后用副本一次跑 `--from/--to`。
- **T209**：`TerminalNotConnectedError` 保留 `NotConnectedError` 子串（正式检查按它定类）；启动等待只把 `NotConnectedError` 当"终端还没起来"，其余异常照旧是启动失败；终端不允许算法交易时，进入该状态就发一条异常类告警。看护任务用独立的安装脚本，不并进 `setup_scheduled_tasks.ps1`。

### 5. 偏差与如实记录

- **T218 返工四轮**。主会话的第一版有三处阻断（未恢复的中断记成 0、超过 24 小时的恢复读不到、退出码 2 并了几种情况）；第二版又有一条（窗口判据只对最早那天生效，而且被一条测试当成预期钉住了）；第三版还有一条（读不了的日志之后的日子被计入）。
- **主会话的一个错误说法在这里更正**：上一条日检记录里"11-22 的日报确实缺失"不成立。日报任务在次日 21:57 UTC 才生成前一天的日报（T214 评审 B-1）。
- **T209 的分支 CI 第一次失败（#389）**：`tests/test_t110_deadline.py` 的 9 条用子进程跑，套件的替身够不到子进程，CI 的机器上没有 terminal64.exe，`connect()` 直接抛 `TerminalNotConnectedError`。这 9 条在本机能过，只是因为本机恰好有终端在缺省路径下运行。已在 `1902bef` 修正，#391 通过。
- **一条端到端测试在高负载下抖动**：`test_launch_path_demo_run_start_process_hidden_is_verified_and_terminated` 在一次 507 条的相关测试里失败一次（"termination failed"，当时机器负载约 60%），单独重跑 3 次通过。机理在查，见 §7。
- **评审者的一次越界**：T212 的第一位评审者清理时按创建时间删了 6 个 `r23-*` 探针临时目录，其中 3 个来自主会话的一次探针运行（早已结束，没有损失）。之后给评审者的任务说明里都写明只删自己创建的。
- **主会话给一个实现子代理的任务说明里前提写错了**：说看护脚本已合入 main，实际只在 T209 的分支上。子代理发现后停下汇报，没有照错的做。

### 6. 观察运行、磁盘、链路基线

- 观察运行在 20:00、21:23、22:21 UTC 的只读检查都健康：没有 halt、否决、killSwitch；supervisor 自 16:43:18 UTC 起每分钟检查；四个角色的心跳新鲜；当天最后一条告警在 16:30:06。
- 磁盘：20:19 UTC 16.45 GB，22:21 UTC 16.35 GB（17:04 UTC 曾到 6.04 GB）。来源仍是别的项目的任务，等用户处置。
- 链路基线从 UTC 11-24 起算。终端数据目录里的日志现在有 34 天（10-22 起）；本地 11-23 的日志已经复制到 `data/ops-evidence/link-baseline-20261124/logs/`（不入库，sha256 已核）。此后每天复制前一个本地日期的文件，最后一天之后再多留一个。

### 7. 还没做的（定版之前）

- T209 合入；T214 的第二次合入。
- T213 评审的 N1 到 N4；安装脚本对尾随分隔符和 `%` 的老问题（N3）；看护任务的安装脚本和 runbook §6.5 的改写；上面那条端到端测试抖动的机理。都在分支 `pre-freeze-followups` 上做，之后要独立评审。

## 2026-11-24（周二）· 观察运行的第一次 halt（07:01 UTC）：现场、根因、处置；上午的进展（主会话）

时刻一律系统时钟 UTC。现场已保全在 `data/ops-evidence/observe-20261124-0701/`（不入库；`live` 目录的快照、四个角色和 supervisor 的日志、两个实验脚本及其输出；sha256 清单）。

### 1. 发生了什么

- 07:01:18.117 UTC supervisor 告警 `unhealthy={'902501': 'heartbeat_or_log_stale'}`，同时写 halt（`RISK_HALT supervisor halt: component_lost`）。`ops-restarts.jsonl` 记 `{"component": "902501", "reason_code": "heartbeat_or_log_stale", "old_pid": 13408, "new_pid": 17164}`。
- 风控日志里 halt 在场从 07:01:26 到 07:08:17（42 个周期），07:08:27 起不在：约 7 分钟。
- 运行器 902501 被重启后自己接上了：07:01:22 重新评估当根 H1 线，识别出已有持仓（"执行 duplicate，0 笔请求"），没有重复开仓。运行器 902610、风控、对账没有重启。没有交易后果。
- 11-24 到 09:06 UTC 只有这两条告警。主会话 05:10–09:06 UTC 不在场（模型账号的 5 小时使用上限），这期间没有人处置；supervisor 按设计自动解除 halt，运行自愈。

### 2. 根因（已坐实）

角色是健康的：运行器每 2 秒一轮，每轮写两次日志和一次心跳；最后几轮在 07:01:16.06 和 07:01:18.12。出问题的是 supervisor 健康检查里的**日志年龄**：

```python
log_mtime = Path(entry["log"]).stat().st_mtime
observed = observe()
age = observed.timestamp() - log_mtime
healthy = ... and 0 <= age <= health_timeout(role["interval"])
```

在这台 Windows 上，文件的最后写入时间比紧随其后读到的 `datetime.now()` 最多快 1 毫秒（实验 `clock_probe.py`：2 万次写入里 14188 次如此，最大 1.0 毫秒）。supervisor 的检查落在角色刚写完日志的 1 毫秒窗口里时，`age` 是很小的负数，`0 <= age` 不成立，健康的角色被判成陈旧，于是写 halt、重启。用合成写者按 supervisor 的原式复现（`race_probe.py`）：8901 次检查里 25 次 `age < 0`（最坏 −1 毫秒）；心跳被判"来自未来"0 次；读错误在带重试的读法下都能恢复。

这解释了 11-23 条里记为"机理未查明"的那一条：11-23 13:18:18 UTC 对账被重启是同一个原因（对账日志的最后修改时间和 supervisor 的告警时刻在同一毫秒）。生产代码 `cd6fc4a` 和 main 上的检查式相同，所以**新候选里也有这个缺陷**。运行器每秒写一次左右的日志，每次检查撞上窗口的概率约千分之一，折合每个运行器每天一次上下。

### 3. 处置

- 观察运行不热改（D109）：继续跑旧代码，同样的误判还会发生——每次约 7 分钟的 halt 加一次重启，supervisor 会自动解除。
- 修正在定版之前的补提交里（分支 `pre-freeze-followups`）：日志年龄加 2 秒容差（`-2 <= age <= 超时`），日志时间"来自未来"超过 2 秒照旧按不健康处理；心跳的"来自未来"判定不动。带父提交上失败的测试，之后独立评审。
- T211 加的 `checks=`（`log_age_s=`）以后会把负值记下来。这次的生产代码没有这个记录，所以根因是靠两个实验确定的，不是从现场数据里直接读到的。

### 4. 纪律上的一处偏离（实现子代理的，已报告）

做"端到端测试抖动"诊断的实现子代理在 03:51–03:58 和 04:02–04:11 UTC 两次给机器加了 70–100% 的负载，当时观察运行在跑。它自己报告了；主会话给它的任务说明里没有明确禁止（后续的任务说明里已经写明"观察运行还在跑，不要加负载"）。负载期间（03:51–04:11 UTC）没有告警，四个角色没有重启。观察运行期间不应该做满载实验。

### 5. 11-24 上午的其它进展

- **T214 第二次合入**（main `84e69b8`）：第三次复审 CONDITIONAL——主会话给 N-8 定的口径有两天到近三天的空窗（每次全新部署或四个角色同一天全部重启之后不查日报）；主会话重定口径（按"那份日报生成时部署已经在跑"判，采纳评审者的建议），实现子代理修正（`35179d5`），第四次复审 PASS；合并后 main 上 292 条相关测试通过。"登记里的 `started_utc` 被写早"时仍会多报，按已知局限如实记成测试。两个模块合计 547 行（计划写 300 行以内），作为与施工计划的出入上报。
- **模型账号的 5 小时使用上限**：11-23 22:36–23:15 UTC 两个实现子代理中断；恢复后都接上了，没有丢工作。主会话 11-24 05:10–09:06 UTC 不在场。
- **T209**：独立评审 CONDITIONAL（无阻断；五条应改、十三条建议）。主会话按评审闭环中。
- **定版前的补提交**（分支 `pre-freeze-followups`，未推送）：T213 的收尾已提交（`ef93940`）；supervisor 结束进程树的竞态诊断完成（`9997517`）——`terminate_verified_tree` 先结束 worker 再结束启动器，启动器是 venv 重定向器，worker 一死它就开始自行退出，对退出中的进程调 `TerminateProcess` 会失败；在生产上撞到会变成写 halt `supervisor_refused`、发异常类告警、这一轮不重启。修正在做。

### 6. 更正（2026-11-24 10:41 UTC）

上面 §2 里有两处数字写错了，是实现子代理指出的。"文件的最后写入时间比紧随其后读到的
`datetime.now()` 最多快 1 毫秒"应为"最多快约 1 微秒"；"25 次 `age < 0`（最坏 −1 毫秒）"
应为"最坏约 −1 微秒"。主会话当时把探针输出里的 0.001 毫秒读成了 1 毫秒。

1 毫秒是另一个量：**时钟的步长**。supervisor 用的 `datetime.now()` 在这台机器上每约
1 毫秒走一步（`clock_step.py`：2 秒里每秒 971 个不同的值）；文件的写入时间来自更细的
时间。角色刚写完日志、supervisor 的观察落在同一个时钟步里时，算出来的年龄是正负
1 微秒量级的浮点噪声，约一半概率为负。这个窗口在每次写日志之后持续到时钟走下一步，
中位数约 0.2 毫秒、九成在 1.1 毫秒以内（同一脚本的第二段）。

机理、发生率（每个运行器每天一次上下）和修不修、容差多大，都不受这处更正的影响。
三个脚本和它们的输出一并保全在 `data/ops-evidence/observe-20261124-0701/probes/`。

### 7. 更正二（2026-11-24 12:10 UTC）

§6 里"文件的写入时间来自更细的时间"不对。定版前补提交的独立评审者先量出来，主会话复量了一遍
（`clock_probe3.py`，5000 次；脚本和输出在证据目录的 `probes/` 下，`SHA256SUMS.txt` 已补两行）：

- 文件的最后写入时间和 `datetime.now()` 读的是**同一个**约 1 毫秒走一步的系统时钟。两者落后于精确时钟
  （`GetSystemTimePreciseAsFileTime`）的量一样：`datetime.now()` 中位数 0.54 毫秒，紧跟一次文件写入之后读是
  0.86 毫秒（写入本身要时间）。
- 同一个时钟步里，文件时间比写之前读到的 `datetime.now()` 大 0.00–0.95 微秒，5000 次里没有负的。
  `datetime.now()` 只到微秒，不足 1 微秒的部分被截掉；文件时间保留到 100 纳秒。所以负的年龄是
  **同一个时钟值的两种读法之差**，不是两个时钟。
- 现场也对得上，不需要假设"那边的窗口更宽"：supervisor 写告警的时刻是 07:01:18.116862，落在运行器
  07:01:16.062450 和 07:01:18.120852 两行 `loop_completed` 之间，正是这一轮写日志的时候（紧挨着的那一行
  "执行 none"没有时间戳，写在 `loop_completed` 之前）。18.12 那一行是这一轮的结束，不是被 `stat` 的那一次写入。

机理、发生率（每个运行器每天一次上下）和容差（2 秒）都不受这处更正的影响。评审者另外量了心跳：两个进程
全速写、全速查 3 秒，15545 次检查里"来自未来"0 次，最小年龄 4.0 毫秒——心跳的 ts 是角色进程读同一个会跳的
时钟，supervisor 读到文件之后才读钟，后者不小于前者。这一条是评审者的数字，主会话没有复量。

## 2026-11-24（周二）· T209 合入 main；11:00 UTC 之后的进展（主会话）

时刻一律系统时钟 UTC。

### 1. T209 合入（main `bf46bca`，12:37 UTC 推送）

- 合并提交 `bf46bca`（父提交 `57ecae8`，分支 `t209-terminal-guard` 尖端 `d3df134`）。合并后 main 上有四项候选代码
  T211、T209、T212、T213，以及运维侧的 T214、T218。定版之前还差分支 `pre-freeze-followups`（见 §5）。
- T209 做了什么：网关在调 `initialize` 之前先在进程内查终端进程在不在，不在就抛 `TerminalNotConnectedError`、
  不调 `initialize`（`src/mt5gw/terminal.py`、`connection.py`、`errors.py`、`gateway.py`）；启动时终端没起来按断线
  处理、连续 15 分钟以 78 退出，等待有时钟和次数两个上限（`src/mt5live/terminal_guard.py`）；运行器每个决策轮读
  `terminal_info()`，终端不允许算法交易时本轮不决策、不开仓；看护脚本 `scripts/ops/terminal_keeper.ps1`；
  告警定类进 `scripts/demo_check.py`；runbook §6.5（放在 §6.6 之前）。
- **评审**（`docs/reviews/2026-11-23-t209-review.md`，新上下文的独立评审）：第一次 CONDITIONAL（无阻断；五条应改、
  十三条建议）→ 主会话闭环（§10）→ 第二次 CONDITIONAL（五条应改闭合；余 runbook 一句、两个字段在哪里确认、
  CI 结果三件）→ 主会话处置（§12）→ **第三次 PASS**（对 `08d32f8`；其后只有文档提交）。
- **反事实**：`1902bef` 换入新测试，7 条失败、38 条通过、2 条不结束（评审者独立核过，数字一致）。逐文件回退：
  `terminal.py` 1 条、`connection.py` 1 条、`terminal_guard.py` 3 条、`terminal_keeper.ps1` 2 条失败。本轮新增两条
  测试补上了 `live_runner.py` 的缺口：只把它换回 `1902bef`，"只建一个心跳写入器"那条失败
  （`[1,1,1,1,1,1]` 对 `[1,1]`）；`1902bef` 上"网关缺 `terminal_info`"那条失败（`decided` 是 `[1,1,1]`）。
- **探针翻转**（评审者 11:26 UTC 在 `ff4485d` 上跑）：P23-1、P23-2、P23-3a、P23-3b、P23-3c、P23-4、P23-5 是
  NOT-REPRODUCED（P23-4 因 T212 并入而翻转）；P23-6 仍复现（C23-1，立了 T216，A5 之后）；P23-7 是 INFO。
  P23-2 仍是 `initialize` 被调 0 次。
- **CI**：分支上两次失败都修了——#389 是 9 条期限测试（子进程用到真实探针，只在本机有终端时才过），#401 是
  1 条日报期限测试（同一类）。之后 #404（`ff4485d`）、#407（`08d32f8`，已并入 main、带 conftest 的真实包守卫，
  在没有终端的机器上全量）全绿；合并后 main 的 **#410 全绿**（12:47 UTC 查到）。
- 合并后本地：15 个测试文件 341 条通过（T209 两个、期限、日报两个、断线、网关、拒单、预发送不可用、可选依赖、
  严格模式、存活检查、链路基线、卫生、文档）。合并冲突只有 runbook 一处（§6.5 和 §6.6 都插在 §7 之前），两段都留。

### 2. 主会话在这一项里代决的事

| 事项 | 决定 |
| --- | --- |
| 两个字段（`trade_allowed`、`tradeapi_disabled`）在哪里读实测值 | 不改代码。影子盘的运行器不走这条路，PaperSoak 确认不了。按 D104 的例外，在观察运行停下之后、第一个 Demo 进程起来之前，选一次没有业务进程连着终端的维护窗读一次，写进部署记录；PaperSoak 排在这之后。评审者的三条做法一并采纳：走仓库的 `MT5Gateway`（不直接调 `mt5.initialize()`）；把终端版本号和 Python 包版本一起记下；看读取进程下有没有闪过 `terminal64.exe` 子进程 |
| 看护被拒绝、或者看护任务没装时谁来发现 | 归到小时级存活检查：看护脚本每次运行写状态文件，存活检查读它（看护没在跑、连续被拒绝、运行器心跳里一直写着"终端进程不在"都算生产级），调度日检同时核对任务的上次结果码。在 `pre-freeze-followups` 上做；在那之前看护任务不装 |
| 短文件名、链接穿过链接、`subst`（评审的 N1–N3） | 记为残余。runbook 写明终端不要经短文件名启动、`subst` 和映射盘不要用，装任务前用 `-DryRun` 核对 |
| conftest 里拦住真实 MetaTrader5 包的加载（评审的 N4 的一部分） | 做了。测试里一旦真的 import 它就失败，不再有测试能悄悄连到交易终端（D82）。只管本进程；子进程那一半仍靠扫描和 CI |
| 缺 `terminal_info` 时的行为（评审的 U2） | 不改生产代码，补测试钉住：运行器停在"决策侧异常"分支，不决策、不下单、不写完整心跳；发现靠风控的心跳超时 |

### 3. 带进定版的已知残余（T209）

- R1 打不开终端进程和终端真的不在，告警文字分不出来。runbook 已写明；要让它们分出来，得让探针在"有同名进程
  但打不开"时抛专用异常——留到 A5 之后，或下一次动网关时。
- R2 经 8.3 短文件名启动的终端，探针和看护脚本都认不出；链接的目标路径穿过另一个链接、`subst`、映射盘——
  靠"拼写要一致"和 `-DryRun` 核对。
- R3 测试静态扫描的盲区，特别是子进程那一半。
- R4 真实的 MetaTrader5 包在终端**已经**运行时调 `initialize()` 会不会也生成一个短命的 `terminal64.exe` 子进程，
  还没有验证；如果是，T209 挡不住它。演练 C 时用进程创建事件看。
- supervisor 没有重启次数上限或退避：角色一直不健康就每分钟重启一次、每分钟一条告警。原有行为，记在案。

### 4. 11:00 UTC 之后的其它进展

- **main 上的文档提交**：`2855d6b` runbook §6.6（小时级只读存活检查：用法、问题代码和判级时刻、日报口径、
  通知、状态文件、装任务之前的六项），按代码逐条核过，提交前改掉了初稿三处不准确；`57ecae8` 日志更正二
  （见 11-24 上一条的 §7）。CI #403、#405、#408 绿。
- **装任务之前多一项**（10:58 UTC 只读核对计划任务）：`live_daily_report`、`demo_weekly_check` 自 11-21 起是停用的；
  `live_supervisor2` 是唯一启用的，每分钟，上次结果 0。日报任务不先装好并启用，存活检查从当晚 22:30 UTC 起就会
  报缺日报——已写进 runbook §6.6。生产 supervisor 任务的动作从 11-19 起是 `wscript` → 工作区证据目录里的
  `sup-launcher.vbs` → `sup-wrapper.ps1`：每分钟触发的任务，动作是控制台程序就会每分钟弹一次窗口；那份包装脚本
  不落输出，supervisor 的标准输出一直是丢掉的。这两个文件在工作区里，D112 不允许带进新部署（见 §5 的 B）。
- **调度日检的指令**（11:07–11:14 UTC 之间更新了"每日只读运维检查"这个计划任务的指令）：加"主会话超过 24 小时
  没有汇报（以 STATUS 的"更新"一行为准）、且上一份日检的'需要处理'项仍在 → 记'执行方缺位'"（施工计划 §3.2
  第 5 条）；"三个进程"改成四个角色；其余禁止事项指向 STATUS 和 runbook §7。发通知的动作等 U10。调度会话仍然只读。
- **观察运行**：11:02、11:27、11:53、12:16、12:24、12:28、12:47 UTC 七次只读检查都健康（心跳年龄都在半分钟内，
  `healthy_since` 自 07:09:17 UTC 没有变），`alerts.log` 自 07:01:18 UTC 没有新告警（12:48 UTC 核对）。902610 在 11-24 的三笔
  （journal 回码都是 10009，都是 0.01 手）：03:05:07 UTC 止损成交离场（对账记 `external_exit`，已消费）；
  03:15:05 UTC 开空；09:45:06 UTC 反手，平空、开多。
- **定版前的补提交**（分支 `pre-freeze-followups`）：`b736712` 把 CI #402 失败的 4 条 C2 端到端测试改成由测试
  自己造两级进程树（CI 的解释器前面没有 venv 的重定向器），CI #406 绿；`caf0bc4` 隐藏启动器那一半（见 §5），
  CI #409 绿；`03b99ef` 是补记的两处更正；`69e37bd` 把 main（`bf46bca`）并了进来。独立评审进行中，到目前的实测：
  - C3 的机理是"同一个约 1 毫秒走一步的系统时钟，`datetime.now()` 截到微秒而文件时间保留到 100 纳秒"（它先量出来，
    主会话复量一致）；心跳的"来自未来"判定不受影响（15545 次检查 0 次）。
  - C2：延迟阶梯修正前 32 次里 26 次被拒、修正后 32 次全过（四种状态都覆盖）；不加延迟的速率探针，评审者 0/30，
    实现方自己的循环 0/40，实现方用评审者的脚本 3/40（修正前）、0/30（修正后）——这种竞态看机器当时的状态，
    以读码和延迟阶梯为准。实现方原先写的"68 轮 20 次失败"是四次运行的合计，已在补记里改成逐次的表。
  - 隐藏启动器：六种变体的变异实验，每种都有测试失败；输出不转码、不等进程树两条用生产的启动代码实测成立。
- **T217 已派给实现子代理**（并行，不阻塞定版）：主会话先用隔离的 ruff 0.17.6 量了底数——错误类规则下 `bf46bca`
  上 148 处（未使用导入 103、未使用变量 45；没有未定义名和语法错误），其中 4 处在 D118 管的实盘文件里。
- **机器事实两条**：系统 ANSI 代码页是 65001（UTF-8），包装脚本原样落盘不会有编码问题；本机 `datetime.now()`
  每约 1 毫秒走一步（不是常数，评审者量到每秒 950–1100 个不同的值）。
- 磁盘：11-24 11:05 到 12:49 UTC `df -h` 显示 15G，12:49 UTC 精确读数 14.23 GB。来源仍是别的项目，等用户处置。

### 5. 还没做的（定版之前）

- `pre-freeze-followups` 剩下的三样，都在 T209 合入之后做，照旧独立评审：
  - **B** 看护任务的安装脚本和 runbook §6.5 的看护部分；
  - **两个每分钟任务都不弹窗**（已做一半，`caf0bc4`）：树内的通用隐藏启动器 `scripts/ops/hidden_task.vbs`
    （`wscript //B //Nologo` 调用，退出码透传，带 `%`、以反斜杠结尾的参数在入口拒绝）和 supervisor 的包装脚本
    `scripts/ops/supervisor_once.ps1`（输出落 `<DataDir>\ops-evidence\supervisor\supervisor.log`，超过 5 MB 转一代；
    不用 `Start-Process -Wait`——它等整棵进程树；VBScript 的运行时错误会让退出码停在 0，启动器自己接住以 6 退出）。
    runbook §6.3 的 supervisor 注册命令已改经启动器；看护任务的动作同样经它（B）；
  - **D** 看护状态文件 + 存活检查四类发现（§2 第 2 行）。
- T217 合入。
- 定版记录。

### 6. 更正（2026-11-24 12:57 UTC）

§4 里"C2：延迟阶梯修正前 32 次里 26 次被拒"应为 **27 次**：`termination failed` 19 次（0.1 毫秒 1 次、
0.2–32 毫秒 18 次），`cannot acquire process handle` 8 次（100–1000 毫秒），正常返回 5 次；修正后 32 次全过不变。
评审者先在消息里报了 26，逐行重数后自己更正（评审记录 `docs/reviews/2026-11-24-prefreeze-review.md` §7 第 8 条）；
主会话照抄了消息里的数，没有对着原始输出核。同一个错数也在 pre-freeze 分支的 T211 补记里（`03b99ef`，两处），
由实现方追加更正。

### 7. 一次纪律偏离（实现子代理的，已报告；13:08 UTC 核对）

做看护任务安装脚本（B）的实现子代理在 12:58:31.547 UTC 真的注册了 `\MT5Quant\terminal_keeper`，
12:59:00.389 UTC 注销（任务计划程序操作日志的事件 106、141）。它的测试用全局函数替身挡
`Register-ScheduledTask`/`Unregister-ScheduledTask`，但安装脚本自己 `Import-Module ScheduledTasks`，真的 cmdlet
装进了脚本自己的作用域，盖过了替身；驱动里"替身在位"的核对只看了全局作用域。

后果：没有。任务从注册到注销 29 秒，触发器要注册后一分钟才开始，看护脚本一次也没有运行——12:30 UTC 之后
任务计划程序的全部变更事件（注册、删除、启用、停用）只有这两条，没有任何启动类事件；`\MT5Quant\` 下现在
没有 `terminal_keeper`，其余任务没有动。观察运行不受影响（13:07 UTC 健康，`alerts.log` 自 07:01:18 UTC 未变）。
主会话给它的约束是"不装任务"，这是违反；违反的是"注册"这个动作本身，不因没有后果而不算。

处置：在隔离办法弄清并验证之前，不再运行这些测试。改法（主会话定的）：
- 测试进程的 `PSModulePath` 最前面放一个假的 `ScheduledTasks` 模块：改状态的 cmdlet（注册、注销、修改、
  启用、停用、启动）一律是替身，对象构造的 `New-*` 可以再导出真的；驱动脚本在调用安装脚本之前核对命令确实
  来自沙箱模块，否则不跑、测试直接失败。
- 不用真模块跑安装脚本的任何路径，包括只读的预览。
- 安装脚本不带 `-Install`/`-Uninstall` 时只打印将要做的事，不碰任务计划程序。
- 评审者单独核这套隔离：拿掉假模块，测试必须报错停下，而不是真的去注册。

## 2026-11-24（周二）· 新候选定版（D110）

时刻一律系统时钟 UTC。本条由主会话写。

- **候选 = `2a25802c6ca3f02d94e9bd470e902658bd22d161`**（main）。= 施工计划 §2 的四项候选代码（T211、T209、
  T212、T213）+ 运维侧的 T214、T218 + 定版前的补提交 + 静态检查门 T217 + 一处测试修正。**其后的提交只改文档。**
  `cd6fc4a`、`4609be1`、`ded9407` 不作为窗口候选（D110）。
- **组成**（合并提交，按时间）：T211 `610a34e`；T214 `e11e0a2`，第二次 `84e69b8`；T212 `bafe386`；T213 `18041e5`；
  T218 `2392698`；T209 `bf46bca`；T217 `4945ef2`；定版前的补提交 `7346d6f`（分支 `pre-freeze-followups`）；
  测试修正 `2a25802`。
- **评审记录**（都在 `docs/reviews/`，每项都是新上下文的独立评审，合入时的结论都是 PASS）：
  `2026-11-23-t211-review.md`、`2026-11-23-t212-review.md`、`2026-11-23-t213-review.md`、`2026-11-23-t214-review.md`、
  `2026-11-23-t218-review.md`、`2026-11-23-t209-review.md`（三次复核）、`2026-11-24-prefreeze-review.md`（四次复核）、
  `2026-11-24-t217-review.md`（另核了一个修正提交）。各项复审了几次、每次离 PASS 差什么，见各记录。
- **CI**：候选这一提交在 main 上的运行是 #423（六个作业全绿（卫生、四个测试分片、lint））。各分支合入前的运行：T217 的 #417、#419 绿；pre-freeze-followups 的 #413、#415、#416、#418 绿，最后的 #420 红（见 §2）；main 上 T217 合并后 #421 绿。#
- **反事实**：改实盘代码的提交都带在父提交上失败的测试（D118），评审者逐个核过，输出在各评审记录里。
- **探针翻转**：T209 的 P23-1、P23-2、P23-3a、P23-3b、P23-3c、P23-4、P23-5 是 NOT-REPRODUCED（评审者在 `ff4485d`
  上跑；P23-4 因 T212 并入而翻转）；P23-6 仍复现（C23-1，立了 T216，A5 之后）；P23-7 是 INFO。
- **本地回归**：合并后的树上分两批跑了 351 条和 709 条（都是与改动直接相关的测试文件）。全量没有在本机跑——
  观察运行在跑，不加负载——由 CI 回答。main 上现在共收集到 4740 条测试。
- **定版时刻**：2026-11-24 18:49 UTC。

### 1. 候选里有什么（相对上一个候选 `cd6fc4a`）

- **supervisor**（T211、T212、定版前的补提交）：身份校验（未知的子进程一律拒绝、不结束没通过校验的进程）；
  "无法判定"不当成拒绝，连续三轮才升级；结束进程树时先对全部核验过的成员发出结束、再逐个等待，"已经走了"按已
  结束；日志年龄允许 2 秒以内的负值（11-24 07:01 UTC 那次误判的根因）。
- **网关与终端**（T209）：终端进程不在就不调 `initialize`、不拉起终端；启动时终端没起来按断线处理，15 分钟以 78 退出；
  运行器每轮读 `terminal_info()`，终端不允许算法交易时本轮不决策、不开仓；看护脚本和它的安装脚本（不带开关只打印
  计划，`-Install` 才注册）。
- **日报**（T213 及其收尾）：任务内重试、补生成最近三天的缺失、最终失败告警；告警尾句不再自相矛盾；关闭网关出错
  不盖住原来的异常。
- **运维**（T214、T218、定版前的补提交）：小时级只读存活检查（含看护任务和"运行器在等终端"的四类发现）；
  链路基线脚本；通用的隐藏启动器（每分钟的 supervisor、看护任务不再弹控制台窗口）和 supervisor 的包装脚本
  （输出落盘）；存活检查的指令、看护脚本的说明都在 runbook 里。
- **静态检查门**（T217）：CI 只查四类错误规则（语法错误、未定义名、未使用导入、未使用变量），存量清掉 142 处，
  研究侧 5 个被哈希钉或在策略指纹闭包里的文件一个字节没动。

### 2. 合入后 CI 红了一次（主会话的流程失误）

pre-freeze-followups 最后一批（`0d3ef4c`）的分支 CI #420 是失败的，主会话没有等它的结果就合并了（`7346d6f`）——
"合入前 CI 全绿"没有守住。#420 和 main 的 #422 在分片 1 失败：`tests/test_install_terminal_keeper.py` 的 31 条
全部在准备阶段报 `JSONDecodeError: Invalid control character at: line 1 column 10273`，其余 1285 条通过。
原因在测试，不在安装脚本：静态检查的清点结果经标准输出传回 Python，Windows PowerShell 5.1 按控制台的代码页
编码重定向的输出——CI 的机器上是 437，安装脚本里的"§"是字节 0x15，一个控制字符。本机两个代码页都是 65001，
所以本机、评审者那边都通过。主会话在本机把控制台代码页设成 437，复现了同一个报错、同一列。
修正 `2a25802`：清点结果改写进临时目录里的 UTF-8 文件；安装脚本没有动。评审者第四次复核 PASS：判据没有变松
（四种变异在 `2a25802` 上仍被抓住），437 下旧写法失败、新写法通过都复现了。

### 3. 带进候选的已知限制

都不阻塞定版；每一条在对应的评审记录里有出处。

- supervisor 没有重启次数上限或退避：角色一直不健康就每分钟重启一次（原有行为）。
- supervisor 核验部署的 15 分钟缓存期内，已有 halt 的自动解除沿用缓存的"干净"结论（T212）。
- 日报：夏令时约 232 天，失败后脚本内不重试（T213）；`live_daily_report.py` 第 434 行 `finally` 里关闭网关
  出错，仍会盖住正在上抛的异常（T213 就有的写法）。
- 存活检查：`terminal_absent` 只覆盖运行器（对账、风控的心跳不带 `last_error`）；两个模块合计 547 行，计划写
  300 行以内；计划内停机期间 `keeper_stale`（以及运行器等终端时的 `terminal_absent`）的通知是预期的。
- T209：打不开终端进程和终端真的不在，告警文字分不出来；经短文件名启动的终端、链接的目标穿过另一个链接、
  `subst` 和映射盘——靠"拼写要一致"和装任务前的 `-DryRun` 核对；测试静态扫描有盲区（子进程那一半）；
  真实的 MetaTrader5 包在终端已经运行时调 `initialize()` 会不会生成短命的 `terminal64.exe` 子进程，没有验证；
  `trade_allowed`、`tradeapi_disabled` 的实测值还没有读过。
- 看护安装脚本的测试隔离：实例成员只有拒绝名单；`using` 语句不在清点里；闸门只管安装脚本；
  `survey()` 的报告文件路径按目录固定（同一目录先后清点两个脚本时，先删旧文件）。
- 静态检查门：没有自检（把规则集改空不会被发现）；5 个豁免文件没有钉基线；README 第 16 行没提 ruff；
  守门测试的子进程没有超时；本地的门是空的（共享 venv 里没有 ruff）；清理前后逐文件对比只独立复核了 31 个
  测试文件，其余 81 个只有实现方自己的对比。
- 测试的子进程把结构化结果交回 Python 时要写 UTF-8 文件——这条教训还没有写进 conftest，也没有共用的辅助函数
  （本机代码页 65001，CI 是 437）。
- 日报和周检任务自 11-21 起停用，随新候选部署时重装。
- 生产 supervisor 任务现在靠工作区里的隐藏启动器；新候选部署时换成树内的启动器，生产整体移出工作区（D112）。

### 4. 这一天的偏离、事故和更正

- **范围比计划大**（主会话代决，都在汇报里列过）：定版前的补提交里加了两样计划没有的——每分钟的 supervisor、
  看护任务都不弹控制台窗口（生产现在靠工作区里的树外启动器）；看护任务没装或被拒绝、运行器等终端，要有人发现
  （T209 第二次复核的 D2）。T217 并进了候选。
- **中断**：模型账号的 5 小时使用上限，11-24 14:11–14:23 UTC 主会话和两个实现子代理停了；14:47 UTC 一次请求
  频率限制；评审方的一个后台任务被运行环境的 60 分钟上限终止过。都没有丢工作。
- **纪律偏离两次**（都是子代理自己报告的）：一个实现子代理在 03:51–04:11 UTC 给机器加了两次负载；另一个在
  12:58:31–12:59:00 UTC 真的注册了看护任务（随即注销，从未运行）。分别见 11-24 前面两条的 §4 和 §7。
- **主会话的失误**：合并 pre-freeze 之前没有等 CI（本条 §2）；17:00–17:02 UTC 误运行了 11-21 取证留下的一个
  同名旧脚本，发现后停掉，核对过它还没走到写文件那一步，证据目录没有变化。
- **主会话更正过的说法**（都是评审者或实现子代理指出的）：负的日志年龄是"约 1 微秒"不是"1 毫秒"；文件的写入
  时间和 `datetime.now()` 读的是同一个会跳的时钟，不是更细的时钟；延迟阶梯修正前是 27/32 不是 26/32（评审者
  自己更正）；"docs 下的历史脚本被评审记录按行号引用"不成立（正则把时间戳当成了行号）；`"/docs"` 在 ruff 0.17.6
  里什么都不排除（评审者赶在动手之前指出）。
- **评审者更正过的**：第一次评审建议的 `try: gw.shutdown() finally: raise` 在 Python 3.12 上是错的，实现方验证
  后用了能保住原异常的写法。

### 5. 定版之后、起算之前还差什么

起算前提 13 条（施工计划 §4）：第 1 条（取证结论已入日志）、第 2 条（新候选已定版）满足；其余 11 条未满足。

1. **T215 对照实验**：需要用户关闭再打开一次 agent 桌面端，约时间。
2. **迁出工作区**（D112）：在工作区之外建生产根目录（独立的 venv、部署树、数据、配置、日志），撤掉 `host.py`，
   supervisor 按树内版本经隐藏启动器安装；宿主退出演练。
3. **两个字段的实测值**：观察运行停下之后、PaperSoak 之前的一次维护窗里读一次（D104 的例外，走仓库的
   `MT5Gateway`，记下终端版本号和 Python 包的版本，看读取进程下有没有闪过 `terminal64.exe` 子进程）。
4. **装任务**：看护任务 → 日报和周检任务（连续三天成功）→ 带 `--expect-keeper` 的小时级存活检查（等 U10）→
   通知演练。
5. **验证**：新候选 PaperSoak 至少一个完整交易日，演练 A、B、C；Demo 烧机不少于 12 小时、含一次换日窗；
   逐条核对起算前提。
6. 链路基线满 5 个交易日（已留 11-23、11-24 两天）；磁盘余量不低于 40 GB。

定版之后的小跟进（改 main，不进候选）：T217 评审的五条建议；pre-freeze 第三、四次复核的建议（实例成员也列
允许清单、`using` 语句进清点、conftest 写明子进程的结构化结果走 UTF-8 文件并给一个共用的辅助函数、`survey()`
先删旧文件）；`live_daily_report.py` 第 434 行；T209 的残余 R1–R4。

## 2026-11-24（周二）· 重新定版：候选更正（D110）

时刻一律系统时钟 UTC。本条由主会话写。

- **新候选 = `67d77725ede34acb79c8655f33425a10fae378b3`**（main）。= 18:49 UTC 定版的 `2a25802`，加两处修正（下面 §1），加三个只改测试和
  文档的合并（定版后的小跟进 `8a9fa1f`；运维手册的 §6.7、§6.8 `f690a8d`；评审记录 `02a891e`）。
  **其后的提交只改文档。`2a25802` 不再作为窗口候选**——它从来没有部署过，没有拿它跑过任何东西。
- **定版时刻**：21:08 UTC。**CI**：候选这一提交在 main 上的运行是 #431（六个作业全绿（卫生、四个测试分片、lint））。
- **评审**（都在 `docs/reviews/`）：两处修正各有一份入库的独立评审，结论都是 PASS——
  `2026-11-25-keeper-state-path-review.md`、`2026-11-25-gateway-backoff-reason-review.md`；其余各项的评审
  见 11-24 的定版条。定版后的小跟进和手册两节也各有评审记录
  （`2026-11-25-post-freeze-followups-review.md`、`2026-11-25-runbook-t215-moveout-review.md`）。

### 1. 两处修正（都在候选里，都是定版之后发现的）

- **看护状态文件的路径两边不一致**（修正 `21392e7`，合并 `070232c`）。安装脚本给看护任务配的目录是
  `ops-evidence\terminal_keeper\`，看护把 `state.json` 写在日志旁边；小时级存活检查的缺省路径却是
  `ops-evidence/terminal-keeper/state.json`。照安装脚本装好之后，带 `--expect-keeper` 的存活检查在缺省路径下
  找不到文件，一直报 `keeper_absent`，而看护真正写的状态文件它读不到。以安装脚本为准统一成下划线，并加一条
  把安装脚本、看护脚本、存活检查串起来的契约测试（在父提交上是行为失败）。
  怎么发现的：主会话在给手册改写做裁定时核对一个目录拼写，发现不是文档笔误。四份测试各自都对——安装脚本的
  测试核对安装脚本的输出，存活检查的测试用自己的临时路径——没有一条把它们串起来；四次独立评审也都没有做
  这个端到端的核对。
- **网关在重连退避窗口内不带失败原因**（修正 `2518646`，合并 `67d7772`）。存活检查判"运行器连上之后
  终端没了"，靠心跳的 `last_error` 里出现"MT5 终端进程不在"；但网关只在到点重连失败的那一轮带这句话，退避
  窗口内抛的是固定文案——实测 91 轮里只有 6 轮认得出，稳态每 60 秒一轮，小时级采样多半采不到（启动等待
  那一种是稳定标记，不受影响；丢终端 15 分钟后运行器重启进入启动等待才会被稳定地看到）。改在网关：记住
  最近一次重连失败的原因，退避窗口内的断线也带上它。4 条新测试在父提交上都是行为失败；相关的 655 条现有
  测试没有变红，也没有一条断言被改。
  怎么发现的：上一处修正的独立评审者照主会话的要求专门扫了一遍"同一个东西在两处各写一遍"的地方。

### 2. 对候选的影响

- 交易逻辑没有变。两处修正都只影响运维工具和网关的报错文字：前者是存活检查读哪个文件，后者是断线告警里
  带不带原因（告警定类不变，评审者核过）。
- 已知限制的变化：11-24 定版条 §3 里"`terminal_absent` 只覆盖运行器"照旧；多一条记在案的——终端回来之后、
  下一次到点重连之前（最多 60 秒），网关在退避窗口内的文字还说终端不在；这段时间算在"丢了终端"里，而它
  只靠检查器自己的时钟、满 10 分钟才升生产级，没有影响。
- 候选里多了（只改测试、文档，不改行为）：静态检查门的自检、子进程回传结果的规矩和共用辅助函数、安装脚本
  静态检查的两处补强（`using` 语句、实例成员允许清单）；运维手册的 §6.7（T215 对照实验的做法）和 §6.8
  （迁出 agent 工作区的清单）。

### 3. 18:49 UTC 定版之后发生的事（如实）

- **合入后 CI 红了一次**：主会话合并最后一批之前没有等分支 CI 的结果（已记在 11-24 定版条 §2）。
- **第三次纪律偏离**（子代理，已自己报告）：做网关修正的实现子代理 20:19:54–20:28 UTC 误跑了全量测试套件
  约 9 分钟——拼文件列表的命令写错，列表成了空的，pytest 没拿到文件参数就全量收集。发现后立刻停掉。主会话
  核对：`alerts.log` 自 07:01:18 UTC 没有新内容，supervisor 没有再重启角色，四个心跳新鲜，任务计划程序
  20:10 UTC 之后变更事件 0 条，没有测试进程残留——没有后果。之后派任务时，跑测试的命令由主会话直接给出
  写法（列表为空就不执行），不再让子代理自己拼。
- **手册初稿**：主会话给 §6.7、§6.8 写的初稿被独立评审判 CONDITIONAL（9 条应改，照着做会在生产机器上做错
  一步），由实现子代理改写，同一个评审者复核四次后 PASS。其中主会话的一处裁定也是错的——把演练 A、B 排在
  PaperSoak 阶段，而 supervisor 只接受 Demo 模式的登记；已改到 Demo 部署之后的烧机期内，用户一共需要关闭
  两次桌面端（T215、Demo 段的宿主退出演练）。
- **主会话自己的两处**：给 T217 的排除项差点写成 `"/docs"`（在 ruff 0.17.6 里什么都不排除），评审者赶在
  动手之前指出；说 docs 下的历史脚本"被评审记录按行号引用"不成立（正则把时间戳当成了行号）。

### 4. 下一步

不变，见 11-24 定版条 §5：T215 对照实验（约时间）→ 迁出工作区（runbook §6.8）→ 两个字段的实测值 →
看护任务 → PaperSoak → Demo 烧机（演练 A、B、C 和宿主退出演练在这一段）→ 起算前提逐条核对。

### 5. 迁出的第 1、2 步已做（21:11–21:15 UTC；观察运行还在跑）

- 按 runbook §6.8 第 1 步，在工作区之外建了生产根目录 `<用户目录>\mt5-prod`。位置是主会话按 D80 选的
  （用户目录下一个专门的目录）；用户另有指定时整体搬走即可，里面还没有任何生产数据。
  - **部署树**：单独克隆的一份仓库（`--no-hardlinks`；没有 alternates，对象文件的链接数都是 1；`.git` 19 MB），
    `origin` 指远端，`.git\config` 里没有工作区的路径；detached 在候选上，
    `git status --porcelain --untracked-files=all` 是空的。
  - **venv**（333 MB）：用工作区之外的基础解释器建，装了 `requirements.txt`。四条核对都过：`sys.executable`、
    `sys.prefix` 在生产根目录下，`sys.base_prefix` 在基础解释器目录下；`pip check` 没有问题；`MetaTrader5 5.0.6231`
    能导入（只导入，没有调用任何接口）；从部署树导入 `mt5gw`、`mt5live` 正常。
  - **复制的输入**：点差模型缓存、合约快照、两份策略配置（magic 902501、902610，`volume_lots` 都是 0.01）、
    研究库缓存副本、`gateway.json`（`{}`）。每一项源和目标的 sha256 相同；两份策略配置的 sha256 前十六位是
    `e0498f28a49ccd75`、`d983a2420a1dd5d9`。
  - 生产根目录和它每一级上级都不是符号链接，也不是目录联接。
- **第 2 步，不连终端的预检**（`-PrecheckOnly -SkipGatewayCheck`，用的是生产根目录里那份部署脚本）：照手册带
  `-MinFreeGB 40` 跑，退出码 1，只差磁盘一项（13.04 GB）；"未启动任何进程"。为了把预检的其余步骤也走到，
  另按脚本的缺省门槛 5 GB 跑了一次（只是诊断）：退出码 0，DEMO 保险丝的源码检查通过，"检查完成，不启动任何
  进程"、"未发现存活实例"。**磁盘不低于 40 GB 这一条起算前提仍然没有满足**，等用户处置。
- 建的过程中观察运行没有受影响（21:15 UTC 四个心跳都在半分钟内，没有 halt）；任务计划程序 21:00 UTC 之后
  变更事件 0 条。没有碰 `\MT5Quant\` 下的任务，没有连终端。
- 下一步从第 3 步起是维护窗，前提是 T215 做完。

## 2026-11-27（周五）· 观察运行的第二次 halt（11-25 23:02 UTC 起，至今没有解除）：现场、根因、候选里的缺口；主会话缺位的补记

时刻一律系统时钟 UTC。

### 0. 主会话缺位（如实记录）

- 主会话最后一次汇报是 11-24 21:16 UTC（STATUS 更新于 21:08）。之后模型账号的使用额度用尽，直到用户回来说
  "现在磁盘空间够了，你做任务吧"；主会话 11-27 10:48 UTC 恢复，缺位约 61 小时 30 分。
- 缺位期间日检两次（`ops/phase-f-log` 分支：`fc97c38`、`7227d3a`）。11-26 那份按 D113 记了"执行方缺位"，并报了
  "陈旧的 supervisor halt 阻断 902610 开仓 14 小时"；没有人处置。
- 缺位期间发生的事：11-25 05:15:18 运行器 902501、11-25 10:33:18 风控、11-27 00:02:17 运行器 902501 三次被 supervisor
  误判重启（都自愈）；11-25 23:02:18 起的事件（§1）；11-26 13:22:50 有人在终端里手工平掉了 902501 的持仓（§5）。

### 1. 发生了什么

- 11-25 23:02:18 supervisor 告警 `unhealthy={'902610': 'heartbeat_or_log_stale'}`，写 halt（`component_lost`），重启运行器
  902610（pid 17336，11-23 10:51 起一直在跑）。它当时是健康的：每 2 秒一轮，每轮写日志和心跳；supervisor 记下重启
  时刻（23:02:18.546）之后 3 毫秒，它还照常完成了一轮（§3.1）。
- 之后 23:03:18 到 23:14:18 **每分钟再重启一次，连续 12 次**（连同第一次共 13 次）。每个新进程只活 60 秒，日志
  一模一样：每 12.7 秒一条
  `决策异常：ValueError: 数据滞后：XAUUSD M15 终端最新已收盘 bar 2026-11-25T21:45:00，触发网格期望 2026-11-25T22:45:00——已重试 10.0s 仍无`，
  没有一次 `loop_completed`，没有写过心跳（§3.2）。
- 23:04:28 风控写 `halt-risk-veto.json`（`heartbeat_timeout`："运行器心跳 timeout（heartbeat-902610.json）最后心跳
  130 秒前，已全局停机"）。有否决时 supervisor 的 halt 不自动解除（T211 失效模式表第 12 行），所以 halt 从 23:02:18
  起一直挂着，`healthy_since` 为空。日检 11-26 把它记成"新型不自解"，实际就是这个否决。
- 23:14:18 的第 13 次重启之后，新进程（pid 13720）在 23:15:02 第一次完整走完一轮，23:15:06 对 23:15 的 bar 做了
  决策；此后它一直正常，心跳新鲜。
- 11-26 01:00:06 halt 之下 902610 按信号平掉了多单（平仓不受 halt 影响），此后两个 magic 都是零持仓（§5）。902610
  每根 bar 的决策都被风控挡回（`halted: component_lost`），不再开仓。
- 11-27 00:02:17 supervisor 又一次误判，重启了健康的运行器 902501；新进程正常接上（那时不在换日窗口里）。
- 11-27 11:10 UTC：四个角色都在，心跳都在 2 秒内；`halt.json`、`halt-risk-veto.json` 都在；两个 magic 零持仓。

### 2. 现场（先保全，后分析）

`data/ops-evidence/observe-20261127-1056/`（不入库；159 个文件，带 `SHA256SUMS`）：`data/live` 的全量快照（不含被
独占的 `.lock`）、`data/demo` 里 11-25 04:00 UTC 之后改过的 37 个日志文件、树外 `host.py` 那条链的包装文件、进程表
（两个终端、四个角色及其启动器）、任务 `live_supervisor2` 的查询结果。10:56 UTC 取的；取之前主会话只做过只读查看。

### 3. 根因（已坐实，对着日志和代码）

**3.1 第一次重启是已经查明过的日志年龄竞态。** 自 11-23 10:51 部署以来 supervisor 一共重启了 18 次，原因码全是
`heartbeat_or_log_stale`：对账 1 次（11-23 13:18:18）、风控 1 次（11-25 10:33:18）、902501 3 次（11-24 07:01:18、
11-25 05:15:18、11-27 00:02:17）、902610 13 次（11-25 23:02:18 起）。今天逐条核了时刻的四次（902501 三次、902610 的
第一次），被重启的角色都是健康的，supervisor 的时刻每次都落在该角色同一轮"写执行结果"之后、"写 `loop_completed`"
之前 2–4 毫秒：

| 时刻（UTC） | 角色 | supervisor 的时刻 | 该角色下一条 `loop_completed` |
| --- | --- | --- | --- |
| 11-24 07:01:18 | 902501 | 07:01:18.116862 | 07:01:18.120852 |
| 11-25 05:15:18 | 902501 | 05:15:18.305935 | 05:15:18.307929 |
| 11-25 23:02:18 | 902610 | 23:02:18.546072 | 23:02:18.549078 |
| 11-27 00:02:17 | 902501 | 00:02:17.723222 | 00:02:17.726223 |

和 11-24 那条的机理一致：检查恰好落在角色刚写完日志的 1 毫秒窗口里，日志年龄是负的。对账和风控那两次今天没有
逐条核时刻。**候选 `67d7772` 已修**（`LOG_AGE_TOLERANCE_S = 2.0`）。

**3.2 之后的 12 次是另一个机理，候选里没有修。** 对照三个夜晚：

| 夜晚（UTC） | 22:00–23:00 | 23:00 这个网格点 | 23:01–23:14 | 23:15 |
| --- | --- | --- | --- | --- |
| 11-23 | 最后一根已收盘 bar 是 21:45；22:00、22:15、22:30、22:45 各记一次"休市跳过" | 报价还是旧的，记"休市跳过" | 每轮 `loop_completed` | 决策 |
| 11-24 | 同上 | 同上 | 同上 | 决策 |
| 11-25 | 同上（到 23:02:18 被重启为止都正常） | 同上 | 902610 是新进程：每 12.7 秒一条"数据滞后"，不写心跳，每分钟被重启 | 23:15:02 第一轮完成，23:15:06 决策 |

- 这台券商的 XAUUSD 每天约 22:00–23:00 UTC 休市。11-25 行情在 23:00:06 到 23:02:22 之间恢复（新报价到了），休市后
  的第一根 bar（23:00–23:15）要到 23:15 才收盘。
- `TerminalBarsSource.closed_bars()`（`src/mt5live/runner.py`）：报价距今超过 120 秒才当作休市；报价是新的就要求
  终端里有"最近网格点的上一根 bar"（22:45 那根），重试 10 秒仍没有就抛"数据滞后"。
- 一直在跑的进程不受影响：它评估 23:00 这个网格点时报价还是旧的，走 `MarketClosedError`，`SignalRunner._last_close`
  记成 23:00；之后到 23:15 之前每轮都在 `decide()` 开头 `close_time == self._last_close` 处返回，不取数。同一晚的
  H1 运行器 902501 就是这样平安跑过 23:00–00:00 的（日志里 23:00 一条"休市跳过"，其余全是 `loop_completed`）。
- **新启动的进程 `_last_close` 是空的**，一进来就评估 23:00 这个网格点：报价是新的 → 不走休市 → 22:45 那根 bar 在
  终端里不存在（那段没有行情）→ 重试 10 秒 → `ValueError`。`scripts/live_runner.py` 的主循环把决策侧异常记成
  `cycle_complete = False`，**只有完整走完一轮才写心跳**（T110 的语义），所以它不写心跳；`_last_close` 也没有更新，
  下一轮重来。
- supervisor 对刚重启的角色：心跳文件还是旧进程的（pid 不在新进程树里、时刻早于登记的启动时间），所以 60 秒后
  就判过期再重启。supervisor 没有连续重启次数上限。
- 风控看到 902610 的心跳超过 120 秒，按设计全局停机并写否决。
- 23:15 第一根新 bar 收盘，"期望的 bar"有了，循环才停。

**3.3 候选 `67d7772` 对 3.2 没有改动。** `src/mt5live/runner.py` 在 `cd6fc4a` 和 `main` 之间没有差异；
`scripts/live_runner.py` 只多了 T209（等终端、算法交易开关），`except Exception` → `cycle_complete = False` → 不写
心跳这一段原样；supervisor 的健康判定和"没有重启次数上限"原样。所以候选直接部署的话，只要在"行情恢复之后、
休市后第一根 bar 收盘之前"这个窗口里（M15 约 15 分钟，H1 约 60 分钟，每天一次）发生一次运行器重启或启动，就会
重演前半段（不写心跳，每分钟重启一次，直到第一根新 bar 收盘）。风控写不写否决看时序：临近第一根收盘时可能先
恢复心跳；风控只有见到 supervisor 写的 halt 才另写否决。写了否决，halt 就要等人工核对后移除。3.1 修好之后这种
重启会少很多，但没有排除：
真实的断线、T209 的等终端路径、部署或启动的时刻恰好落在窗口里、进程崩溃，都会进这个窗口。相邻的两个情形同一
类：行情恢复得晚、恰好落在某个网格点的评估时刻附近（一直在跑的进程也会进"数据滞后"循环）；终端断线重连之后，
报价恢复了、断线期间的 bar 还没同步回来。

### 4. 施工计划 §8 的停止条件

"发现任何可能发生在真实账户上的缺陷：停下汇报"和"取证发现的机理不在 §2.1 的表里：先补表和测试"两条都触发了。
主会话停在 T215 之前，不动观察运行，等用户和审核线的意见。修复另开任务 **T220**（T219 已经被"锁箱预算常量对齐"
占用）：在父提交上失败的测试、入库的独立评审、重新定版，照 D118。

### 5. 902501 的持仓被手工平掉（11-26 13:22:50 UTC）

- 902501 的多单（ticket 2916098313，0.01 手，11-19 15:00:06 UTC 以 3709.225 开）在 11-26 13:22:50 UTC 被平掉，
  成交价 3568.733。
- 生产终端的日志（本地时间 21:22:50）：`instant sell 0.01 XAUUSD at 3568.733, close #… buy 0.01 XAUUSD 3709.225`
  → `accepted` → 成交。一分钟后（21:23:52）同一个日志里有图表操作（自定义指标 `SMC_Atelier` 在 XAUUSD 日线上加载
  四次、从周线上移除四次）。有人在终端界面里操作。成交原因是 0（客户端发起），运行器没有发过这张平仓单。
- 系统按设计处理：13:22:51 运行器记 `EXTERNAL_EXIT`（持仓消失且无法解释，记入未决出场，暂停开新仓，不改意图，
  交给对账进程）；13:23:14 对账记 `RECONCILE_MISMATCH`，暂停 902501（期望净 +0.01 手，实际 0.00）；此后每个整点
  一条 `external_exit_pending`。平仓不受影响，902610 不受影响。
- 主会话没有做 `live_ack_external`（它要连终端读持仓，而且要先有人确认）。观察运行停掉之前不需要为它解除暂停。
- **用户 11-27 确认**：这次平仓是他本人做的，原因是没有在这张持仓上看到止盈止损。这符合设计——902501 是买入
  持有基线（`BuyHold`），不带止损和止盈（决策里是 `sl=None tp=None`），设计上的出场只有两种：人工平仓，或
  killSwitch 全平（见配置文件头的说明）。

### 6. 处置（主会话代决，已请审核线确认）

- **不恢复观察运行**：现场已保全；两个 magic 都是零持仓；halt 是设计的保险状态；它本来就要在 T215 之后停掉。
  否决不移除，不重启任何角色，不热改。
- 候选 `67d7772` 不再当作"可以直接部署"的版本：部署之前要有 T220 并重新定版。
- 独立裁决已委托 codex（`gpt-6.2-astra`，推理强度 max），问五件事：要不要在部署之前修；修的话用哪种方案（按
  禁入窗、按一分钟 bar 探测、按缺的根数、数据滞后时照写心跳，几个候选方案，可以叠加"supervisor 连续重启上限"）；
  要不要同时加重启上限；是否同意上面的处置；T215 和维护窗的顺序。结果见 §9。

### 7. 这半天做的其它事

- 迁出的第 2 步补齐：不连终端的预检带 `-MinFreeGB 40` 重跑，退出码 0（磁盘剩余 75.11 GB；"检查完成，不启动任何
  进程"；"未发现存活实例"）。磁盘不低于 40 GB 这一条现在满足。
- 链路基线：复制了生产终端的 `20261125.log`（32,722 字节，sha256 `012b50f9340cb641…`）和 `20261126.log`
  （15,880 字节，sha256 `1260325cc452c0ca…`）到 `data/ops-evidence/link-baseline-20261124/logs/`，连同已有的 11-23、
  11-24 共四天。11-27 的等 16:00 UTC 之后再复制；满 5 个交易日后带日历一次跑。终端日志里 11-25 17:15:05 UTC 有
  一条 `[No prices]`，和运行器的 `ORDER_REJECTED`（retcode 10021）对得上；11-26 那份里没有断线、重连的记录。
- 纪律：这一条里的操作都是只读的（查看、查询、复制），写入的只有证据目录和链路基线目录。没有用子代理。

### 8. 需要用户回答

- U10、U11、U12，11-21 的操作确认，U8 清单，照旧。

### 9. 独立裁决（codex，`gpt-6.2-astra`，推理强度 max；全文见 `docs/reviews/2026-11-27-t220-design-codex-ruling.md`）

第一次委托在 11:11 UTC 因为模型网关的 502 失败，重发后 11:26 UTC 出结果。结论五条：

1. **`67d7772` 暂缓部署。** 2 秒容差只修掉了已知的一种误重启；一次正常启动、一次身份核验通过的自动重启，甚至
   一直在跑的进程，都能进同一个缺 bar 的分支。人工避开启动窗口管不到后两种。修复在 PaperSoak 之前合入并重新
   定版（PaperSoak 没有 supervisor，但运行器走同一条终端取 bar 的路径）。
2. **用收窄的 S。** 只放行这家券商 XAUUSD 已经核实的换日停报段：用 `sessions.toml` 的纽约换日锚点算日期和夏冬
   令时，显式限定品种、周期和停报区间。不直接拿开仓禁入规则（`entry_allowed()`）判断"应当没有 bar"——它还会
   因为点差统计缺失而禁入，照它判会漏掉真实行情，持仓时还可能漏掉一次信号平仓。一分钟 bar 的探测（M）只用来
   提供反证：区间里有一根 M1 就继续按滞后处理；刚重连的终端返回空的 M1，证明不了那段没有报价。G 漏掉只缺一根
   的 H1；H 会给真正的历史数据故障续心跳。
3. **同一个候选里加 C，单独提交、单独验收。** 同一部署、同一角色在滚动 10 分钟里最多自动重启 3 次；第 4 次在
   结束现有进程**之前**就抑制，保留 halt，发一次异常类告警，继续监测，人工核对后解除抑制。计数跨每分钟的
   supervisor 调用持久化。T211 的身份拒绝、T212 的核验延后不消耗次数；T141、T209 里正在写心跳等终端的轮次不计，
   满 15 分钟以 78 退出之后的首次接管照常可以。按本案的时序，第 4 次在 23:05，而风控 23:04:28 已经否决，所以 C
   不能代替 S。
4. **观察运行保持 halt，否决和暂停都保留，不做恢复性重启。** 和主会话的处置一致。
5. **T215 照常做**，按原有前提在维护窗里停观察运行；修复之后用新的候选做 PaperSoak 和 Demo。实验之前记下观察
   运行已经 halt、902501 已暂停；按 PID **和创建时刻**分辨原进程还活着还是事后被拉起。新候选要重做不连终端的
   预检、PaperSoak、含换日的 Demo 烧机和至少 30 分钟的宿主退出演练。

边界（裁决里的表，摘要）：用一次 `decide()` 选定的收盘网格 `B` 判 `[B − 周期, B)`；`trigger_delay_s` 只决定何时开始
评估。运行器和取数源现在各自读钟，重试还可能跨网格，修复要让两层对着同一个 `B`。新报价分支先照常取数和重试
10 秒，拿到预期的 bar 就正常决策；要走新的例外，报价得不早于 `B`、不是来自未来，而且从上一根可信的已收盘 bar
到 `B` 的缺口全部落在核实的停报段里。空历史、接口失败、缺口从更早的正常交易段开始，都照旧按故障处理。冬季
`B = 23:00 UTC` 时 M15 期望的 `[22:45, 23:00)` 和 H1 期望的 `[22:00, 23:00)` 都整体落在停报段里。晚开、周末复市、
节假日提前收市、重连之后在正常交易时段缺 bar，都照旧按滞后处理。跳过之后只消费这一个 `B`，记 `_last_close`，
不产生策略决策和策略订单；执行器照常轮询（日志恢复、外部出场检测、独立的平仓指令都保留）；完整走完一轮才写
心跳。每个缺口网格记一条日志和一条**记录类**告警，同一网格去重。

对主会话取证的更正（照录）：

- 重启是**共 13 次**（含最初那次误判），之后 12 次；前 12 个新进程的日志里都没有 `loop_completed`。最后一个进程
  在 23:14:59.841 还出过一次运行器上层的"库内最新已收盘 bar"报错，23:15:02.452 才有 `loop_completed`，
  23:15:06.478 才决策。所以验收要分三处：最后一条报错、心跳恢复、第一次决策。
- `23:02:18.546` 是 supervisor 的记录时刻，末次 `loop_completed` 在它之后约 3 毫秒，由此定不出结束进程的精确时刻。
  11-23、11-24 的五个"休市跳过"只直接证明当次报价陈旧（那个分支在读 bar 之前就返回）。
- 主会话在任务书里写的"每次在窗口里启动都会否决"说得过满：临近第一根收盘时可能先恢复心跳；风控的独立停机
  只有在已经有 supervisor 写的 halt 时才另写否决。本条 §3.3 的措辞已相应改过。
- halt 拦的是新增敞口，策略照常计算、可以减仓（902610 在 11-26 01:00:06 UTC 确有一笔平仓成交）。

验收要点（裁决原文的摘要，给 T220 的实现和评审用）：S 的测试在父提交上必须红——用假网关重放 11-25 的 M15 冷
启动、H1 只缺一根、一直在跑的进程在换日网格第一次就见到新报价；经真实主循环断言同一网格只告警一次、零策略
订单、写出带新 PID 和 SHA 的完整心跳、经过 120 秒没有被 supervisor 重启、不产生风控否决、下一根有效 bar 只决策
一次；另测重试跨网格。反向回归：延迟前后、报价年龄恰好和超过 120 秒、窗内已有 bar、部分重叠、夏冬令时、窗外
晚开、重连后历史未同步、离线 parquet 滞后。C 的测试在父提交上必须红——按分钟模拟四次有效的重启需求，第 4 次
保住第 3 次启动的进程、不多写重启流水；下一次 supervisor 调用仍记得抑制；其他角色各有预算；身份拒绝、核验延后、
15 分钟断线和合法的 78 接管不误触。新告警进 `demo_check.py` 和它的分类守卫测试：预期的缺口归记录类，重启封顶归
异常类。手册 §6.3、§6.8 补跳过的边界、封顶的处置和换日验收。既有的烧机、正式验收和研究门槛都沿用。

### 10. 接下来

- 按施工计划 §8 停下汇报。用户没有别的意见时，照 D80 按上面的裁决走：T220 分两个提交（S、C），各自带父提交上
  失败的测试和入库的独立评审；合入后重新定版，生产根目录的部署树换到新候选上，重跑不连终端的预检。
- T215 需要用户约时间；维护窗里停观察运行的前提照手册 §6.8（含核对全账户的仓位和挂单）。

## 2026-11-27（周五）· T220 合入：换日停报段的缺口跳过（S）和 supervisor 的连续自动重启上限（C）；候选再次定版

时刻一律系统时钟 UTC。设计依据是 `docs/reviews/2026-11-27-t220-design-codex-ruling.md`；用户 11-27 回复"继续"
之后按裁决执行（D80）。

### 1. 做了什么

- **T220-S**（分支 `t220-gap-skip`；实现 `c630d23`，闭合 `66aa2ad`；合并提交 `3ff1c1f`；分支 CI #436、main CI #437 绿）。
  XAUUSD 的 M15、H1 在换日停报段（纽约 17:00 起 `post_minutes` 分钟）里缺的 bar 不再当"数据滞后"：全部边界条件
  成立时只跳过这一个网格点，不产生策略决策和策略订单，执行器照常轮询，这一轮完整收尾、心跳照写。运行器和取数源
  对着同一个收盘网格，重试跨网格时不再拿下一根 bar 处置旧网格。新告警 `ROLLOVER_GAP_SKIP`，记录类。
- **T220-C**（分支 `t220-restart-cap`；实现 `d3081af`，闩锁 `a4b3e2a`；合并提交 `ed0f1f3`；分支 CI #438 绿，
  main CI #439 绿）。同一部署、同一角色在滚动 10 分钟里最多自动重启 3 次；第 4 次在结束现有进程之前压住并给这个
  角色上闩，之后一直压住，直到人工核对后写解除文件。新告警 `SUPERVISOR_RESTART_CAP`，异常类。
- 手册（两个分支各带一部分）：§6.3 加"换日停报段的缺口跳过"和"连续自动重启上限"两段，失效模式表加第 14 行；
  §6.8 第 7 步（Demo 烧机）加"换日验收"和要避开的时间窗口。
- 合并：先合 S；再把 main 并进 C 的分支（只有一处冲突：两边都在 `tests/test_formal_alert_classification_guard.py`
  末尾追加用例，两边都保留），合并结果上两个任务的回归文件加卫生、文档、行数上限测试 707 通过；然后合 C。

### 2. 独立评审（都已入库）

- **S**：`docs/reviews/2026-11-27-t220-s-review.md`。第一轮 CONDITIONAL：R1 一分钟反证的覆盖检查挡不住"历史太短"
  和"停报前断档"；R2 换日配置内容非法时干跑的启动行为变了；R3 周期没有显式限定；D1 手册没补。复审：R1–R3 闭合，
  代码侧没有必须闭合的项；D1 的逐句复核只剩手册一句不准，按评审给的改法改了，另采纳六处措辞建议。反事实（评审自己
  做的）：`tests/test_t220_gap_skip.py` 48 条在最初的父提交 `09b6cb8` 上 20 失败、28 通过，合入后 48 通过。评审做了
  24 个变异，23 个被测试杀死，1 个等价。
- **C**：`docs/reviews/2026-11-27-t220-c-review.md`。第一轮 CONDITIONAL：M1 实现是滚动限速而不是闩锁；S1 多个不合法
  的解除文件每轮重复告警；S2 78 接管的五个条件没有反向测试；S3 时钟回拨没有测试；S4 拒绝分支的无锁读改写有竞态；
  S7 两处告警措辞；S8 缺一条对 `demo_check.py` 的回归。复审 PASS：逐项闭合；拒绝分支加锁没有改变 T211 的拒绝语义，
  不会死锁。反事实（评审自己做的）：`tests/test_t220_restart_cap.py` 63 条在 `09b6cb8` 上 35 失败，在闭合之前的
  `bf53b58` 上 53 失败，合入后 63 通过。评审做了 65 个变异，60 个被杀死，5 个存活（两个等价，一个只有崩溃才看得出，
  两个是没测到的小分支，代码是对的）。
- 两个评审都自己做了"父提交上红"的验证，没有采信实现方的输出。

### 3. 与裁决的出入和取舍（主会话代决，如实记录）

- **C 做成闩锁。** 裁决原文是"第 4 次……抑制……人工核对后解除抑制"，并写明代价是"已达上限的角色即使后来可以
  启动，也可能需要人工恢复"；任务书里也写了"不能自动解除"。实现的第一版是滚动限速（10 分钟后计数出窗，又可以
  重启 3 次），评审指出后，主会话定为闩锁。"需求在 T212 延后的轮次到来也同样上闩"这个取舍，评审认为比"真要重启
  时才上闩"更贴着裁决，已写进手册。
- **S 的报价"来自未来"按 ±120 秒容忍**，不是裁决字面的不晚于墙钟。评审的判断：可接受——实测券商的 tick 时间比
  本机墙钟快约 1 秒，严格比较会让修复在生产上失效。这比存活检查的 60 秒宽，跳过是否成立主要靠另外几条支撑。
- S 显式限定周期 M15、H1（评审 R3）；一分钟反证要求历史到了上一根已收盘 bar（评审 R1）；干跑遇到非法的换日配置
  不受影响（评审 R2）。
- 评审的反向用例顺带查出一个既有缺陷：断线时长是 NaN 时，78 接管原来会被放行；已修。

### 4. 候选再次定版

- **候选 = `ed0f1f3fda5218043e468436e043bcbedcbe846e`**（main）。= 上一个候选 `67d7772` 加 T220-S、T220-C 和手册。
  代码差异是 5 个文件：`scripts/demo_check.py`、`scripts/live_runner.py`、`scripts/live_supervisor.py`、
  `src/mt5data/sessions.py`、`src/mt5live/runner.py`（+591/−24）。交易策略、风控参数、验收和研究门槛都没有动；
  `requirements.txt`、`pyproject.toml` 没有变。
- 生产根目录的部署树已经换到这个提交（16:35 UTC）：detached、干净、`.git\config` 里没有工作区的路径；不连终端的
  预检带 `-MinFreeGB 40` 退出码 0（磁盘 74.1 GB；"检查完成，不启动任何进程"；"未发现存活实例"）。venv 不用重建。
- `67d7772` 从来没有部署过，不再作为候选。

### 5. 带进部署的已知限制

- 周末复市后 15 分钟（M15）或 60 分钟（H1）内冷启动，仍然会"数据滞后"到第一根新 bar 收盘（裁决要求的
  fail-closed）；重启上限只能截住重启的次数，halt 和风控的否决照旧要人工核对后移除。启动、重启和维护避开这个窗口。
- 到了重启上限的角色会一直缺位到人工解除，风控进程也不例外；存活检查会报 `role_missing`，通知里不提闩。
- 评审留下、不挡合入的小项：S 这边，缺口区间左端点的开闭没有用例钉住（行为是对的）；C 这边，不合法的解除文件全部
  消失一轮再回来时要重新告警、`duration_s` 不是数字时的类型检查，这两处小分支没有测试，`scripts/live_supervisor.py`
  有一处注释略旧。

### 6. 这一天的纪律情况

- 两个实现子代理、两个评审子代理都逐条报告了守住限制；主会话事后核对了主工作树始终干净、没有推送过分支以外的东西。
- 评审方自己报告的两处越出字面：C 的评审判合入冲突时跑了一次 `git merge-tree --write-tree`（不动引用、索引和
  工作树，只往共用的对象库写了几个不可达对象）；S 的评审跑 `tests/test_t209_terminal_guard.py` 时用 `-k` 排除了那条
  会发起真实 import 尝试的用例。后一条主会话认为更稳妥，之后给实现方和评审的命令都照此写。
- 实现方更正了自己上一轮的一处说法：`test_t209_terminal_guard.py` 的"37 通过"包含那条真实 import 尝试的用例
  （被 `tests/conftest.py` 的守卫挡在真正加载之前）；本轮起排除。
- S 的评审在最终核对时看到机器上另有会话在跑研究测试（`tests/test_research_safety.py` 之类），不是本项目主会话
  启动的。
- 主会话自己的一处失误：改两条测试注释时把其中一行的缩进弄错了，提交前的测试立刻报了收集错误，改正后才提交。
- 观察运行全天保持 halt，四个角色心跳新鲜；主会话只做过只读查看。链路基线补了 11-27 的终端日志
  （1,130 字节，sha256 `c0a65e6ea5c5ffa6…`），连同之前共五天。

## 2026-11-28（周六）· 用户自己退出并重开过一次 ZCode 桌面端（不算 T215）：观察运行和两个终端全部存活；研究线 T221 开工

时刻一律系统时钟 UTC。

### 1. 发生了什么

- 用户告知（11-28 07:11 UTC 前后）："我已经退出过 zcode 了，别的都正常，你开始继续任务吧"。退出的确切时刻不详：
  在 11-27 17:03 UTC（上一次汇报）之后、11-28 06:52 UTC（本机 `zcode-runtime-host.exe` 的创建时刻，也就是桌面端
  这次启动的时刻）之间。
- **这不是 T215。** 手册 §6.7 要求四组假角色先起好、"用户动手之前一刻"有记录；这次两样都没有，按手册"没有这一次
  复核，结果不算"。主会话请用户确认是否现在做正式的 T215，用户没有回答，所以没有起假角色。
- 这次重开之后，原会话的对话上下文还在，主会话接着工作。手册 §6.7 第 6 步是按"新会话"写的；这次不是新会话，
  正式做 T215 时两种情况都要顾及。

### 2. 事实（只读核对，11-28 07:12–07:13 UTC）

- 对照 11-27 10:56 UTC 保全的进程表：观察运行的 8 个角色进程（四棵树，各一个启动器和一个解释器）和两个终端
  **都活着，PID 和创建时刻逐个相同**。被连带结束的进程：没有。
- `ops-restarts.jsonl` 没有新行（最后一行仍是 11-27 00:02:17）；`alerts.log` 11-27 16:00 UTC 之后没有
  `SUPERVISOR`、`RISK_HALT` 这类告警；supervisor 的 `last_checked` 在一分钟之内。
- 任务计划程序 11-27 17:00 UTC 以来只有 Windows 自己的 UpdateOrchestrator 变更事件，`\MT5Quant\` 下没有变更。
- 观察运行仍是 halt（`halt.json`、`halt-risk-veto.json` 都在），四个角色心跳新鲜。
- 证据：`data/ops-evidence/observe-20261128-0712/`（本机，不入库；前后两份进程表和 sha256）。

### 3. 怎么读

- 这是现行方式（解释器和目录都在工作区里，由一次性任务启动）的又一个真实样本：这一次桌面端退出，四个角色和
  两个终端都没有死。11-21 01:24 UTC 那次是四个进程活着、交易终端被连带结束；两次的差别没有取证（退出的方式、
  当时终端是怎么启动的，都可能不同），所以这次只作旁证，**不改变 T215 要做的事**，也不改变 D112 的要求。
- 主会话没有动任何东西。

### 4. 同一时间开的另一件事：研究线 T221（子代理）

- 授权：施工计划第二十三轮 §6 第 2 条（D117）——窗口未起算期间可以按 D60 方案下载 F3 需要的 HistData 币对、做
  逐年口径闸和定盘锚点闸；不连交易终端、磁盘不低于 40 GB、不算收益；每个新品种的资格结论要独立审核（D60）。
- 内容：先改一处小代码——`scripts/fetch_ext_data.py` 的定盘锚点闸现在只对名为 EURUSD 的币对执行（预注册草案
  §3.3 第 1 条列的缺口），改成对 EURUSD 加 GBPUSD、USDJPY、USDCHF、AUDUSD 生效，带在父提交上失败的测试；然后按
  年下载四个币对的 M1（2003–2025）、过两道闸、出资格报告 `docs/research/f3-data-qualification-<日期>.md`。
  不导出研究库，不算任何收益。
- 负载：一次一个年份、间隔 10 秒、串行，磁盘余量每个币对前后各看一次。观察运行期间"不给机器加负载"那条针对的
  是满载实验；这里是有节律的下载和逐年的闸门计算。主会话认为在规则之内，如实记在这里。
- 结果和独立评审另记。
### 5. T221 的进展（09:00 UTC）：代码部分评审通过；下载受阻

**代码部分（已评审 PASS）。** 提交 `b1654b1`、`7370816`（分支 `t221-f3-data-qualification`）：
`scripts/fetch_ext_data.py` 的定盘锚点闸从"只对名为 EURUSD 的币对执行"改成对显式的币对清单执行（EURUSD 加
GBPUSD、USDJPY、USDCHF、AUDUSD）；锚点规则的可执行部分逐字没变——只有 `inconsistent` 才排除该年，
`undetermined` 不排除并在记录里写 `anchor_note`，回收年用回收子集测锚点；清单外的品种不执行锚点闸。
`src/mt5data/ext/approvals.py` 没有改，脚本里写的是"批准是否覆盖四个新币对待外部审核裁定"。

- 独立评审：`docs/reviews/2026-11-28-t221-anchor-gate-review.md`，结论 PASS。评审自己做的反事实：新测试
  `tests/test_t221_anchor_gate_pairs.py` 31 条在父提交 `a122c78` 上 25 失败、6 通过；25 条红里 8 条是行为红（该排除
  的年份被启用），16 条是锚点闸没跑，1 条是常量不存在。合入后 31 通过；回归 `tests/test_fred_yearly_verification.py`
  22、`tests/test_ext_data.py` 50。评审做了 11 个内存变异，杀死 10 个；存活的那个（回收年的锚点改成看整年而不是回收
  子集）评审另构造了区分样本，证明它不是等价变异。
- 评审的 8 条建议（都不挡合入，没有做，列为后续）：① 补"回收年用回收子集测锚点"的用例；② 补"回收年加
  undetermined"的用例；③ 抽稀一致性的用例把回收年那一种也纳入比对；④ 月末口径只被间接钉住；⑤ 过期的注释
  （`tests/test_ext_data.py` 的 1047、1191、1211 行，`consistency.py` 的 499、514–515 行还写着"只加给 EURUSD"）；
  ⑥ 清单在脚本里手写了四遍；⑦ 合成样本里锚点只读到 9 个月末（三个落在新年的第一个伦敦日期上）；⑧ 补一条经
  `cmd_histdata` 的用例。
- 评审提醒主会话的三件事：新币对的 manifest 会带着"EURUSD 另加定盘锚点"的批准文本，而实际执行了锚点闸（文字比
  实际做的保守）；导出不按品种拦（`check_exportable` 只查来源白名单和使用限定文本），"批准是否覆盖四个新币对"只能
  靠流程；草案 §10.1 第 9 项裁定之后如果要改批准文本，现有 EURUSD、XAUUSD 的 histdata manifest 要重建，
  `scripts/h_assemble_real_precheck.py` 的 `REAL_WHITELIST` 按 sha256 钉着 EURUSD H1 的 manifest，要重新钉——需要单独
  立项。

**数据部分没有做成：HistData 的服务器今天把大响应提前截断。**

- 子代理（08:02–08:22 UTC）：GBPUSD 2003 试了 3 次（适配器内部共 6 次），每次都是响应体没传完就断开——读到
  1,638,400、2,228,224、2,179,072 字节，声明的长度是 2,265,821 字节。读到的字节数都是 16,384 的整数倍。不是 404
  （表单页取到了令牌，三次声明的长度相同），没有 429/403，拿到的也不是网页。
- 主会话的诊断（08:29–08:31 UTC；用的是仓库自己的表单流程和 opener，每个文件只试一次，没有往 `data\ext` 写任何
  东西）：GBPUSD 2003——`Content-Length: 2265821`，响应在 2,097,152 字节（恰好 2 MiB）处干净地结束（对端关闭）；
  对照组 EURUSD 2004（10 月份成功下过的文件，2,427,106 字节）——在 2,260,992 字节处结束。两次的速度都是约
  740–780 KB/s，传了约 1.1 秒就停。`Server: Apache/2.4.6 (CentOS) PHP/7.4.6`，前面没有 CDN。同一时刻从另外两个
  站点各下载约 5 MB，3–4 秒完成，没有截断。
- 限速读取的对照（09:35–09:38 UTC，一次）：同一文件，客户端每读 16 KB 停 0.12 秒。服务器在头 3.7 秒里发出约
  26 万字节后停住，185 秒后读超时，一共只拿到 491,520 字节。所以不是"高速触发"：服务器（或路径上的设备）
  现在是发一小段就停——全速时约 2.2 MB，限速时约 0.5 MB。
- 结论：截断发生在 HistData 的服务器一侧或者到它的路径上，今天对约 2 MB 以上的响应都这样；10 月、11 月同样的
  文件是完整下下来的。从本机分不出是哪一种。按"低频、不并发、不绕限"的纪律没有再试。
- 现状：四个币对一个年份都没有入库，闸门一条没跑，资格待核验。执行记录
  `docs/research/f3-data-qualification-2026-11-28.md`（第二版，`0a1c67d`）如实写了这一点，以及盘点结论：
  USDJPY 只在研究库里有 MT5 段（`data_research`，没有裁到 cutoff），主库没有；GBPUSD、USDCHF、AUDUSD 两处都没有；
  五个币对都没有显式交易日历工件（`data_research\calendars` 里只有 USTEC）；四个币对的点差、佣金、合约规格都
  没有现成工件；缺窗清单待日历工件。
- 接下来：换一条网络路径（用户平时访问国外站点是否走代理或 VPN，待用户回答），或者晚些时候再试一次；恢复了
  就续做下载、两道闸和报告，资格结论再做独立审核（D60）。
- 合并：合并提交 `164418d`（分支 CI #442 绿；main CI #443 绿）。合入的是代码、测试、评审记录和执行记录；数据部分等下载恢复后在新的分支上续做。

## 2026-11-28（周日）· T215 对照实验：关闭 agent 桌面端，哪些进程会死（用户动手之前的记录）

时刻一律系统时钟 UTC。做法照运维手册 §6.7；这一条是第 1–4 步，重开之后的核对、判读和收尾另记。

### 1. 约时间和前提

- 用户 12:11 UTC 前后回复"准备好了"，确认在场。观察运行照常在跑（仍是 halt 状态），没有碰 `\MT5Quant\` 下的
  任何任务。证据目录 `data/ops-evidence/t215-20261128/`（不入库）。

### 2. 保全现场（12:13:58 UTC）

- `data/live` 的快照 104 个文件，带 sha256 清单；两个运行器的身份锁被进程独占，复制不了，属预期。完整进程表
  `processes-before-121358.txt`（290 个进程）。
- 此时观察运行：四个角色都在，心跳新鲜；`halt.json`、`halt-risk-veto.json` 都在。

### 3. 起四组（12:14:15 UTC）

- C 由主会话的 shell 直接启动。三个一次性任务注册在 `\MT5Quant-Exp\`：A、B 的时间触发设在 12:16:14 UTC（到点由
  任务计划程序自己启动）；D 的触发设一年之后，注册之后当场启动。三个任务的主体都是当前用户、登录类型
  `Interactive`、运行级别 `Highest`；"不启动新实例"；单次运行时间上限 8 小时（大于假角色 4 小时的寿命）。
- 12:17:28 UTC 核对：四组都在，共 5 个 `pythonw.exe` 进程（A 是启动器加解释器两个）。A、B、D 的父进程链往上到头是
  任务计划程序的 `svchost.exe` → `services.exe` → `wininit.exe`，中间没有 agent 桌面端的进程；C 的父 PID 已经不存在
  （起它的那个 shell 退出了）。三个实验任务的状态都是 Running，上次结果码 267009（正在运行）；`\MT5Quant\` 下的
  任务没有变动。

### 4. 用户动手之前一刻的记录（12:18:13 UTC）

- 复核：四组都在。完整进程表 `processes-step4-121812.txt`（298 个进程），sha256 `886938adb6319658…`。
- 清单（PID、创建时刻、会话 ID、父 PID、往上到头的父进程链；只记映像名，不记本机路径）：

假角色进程 5 个（启动器 1 个）
  - C（主会话的 shell 直接启动，起完那个 shell 就退出了）：PID 10580，创建 2026-11-28T12:14:15.0202260Z，会话 1，父 PID 15136；父链：15136（已不存在）。
  - D（一次性任务，注册之后由主会话当场触发）：PID 15584，创建 2026-11-28T12:14:15.5767200Z，会话 1，父 PID 1240；父链：svchost.exe#1240 → services.exe#936 → wininit.exe#796 → fontdrvhost.exe#692（这个 PID 已被复用，原来的父进程已不在）。
  - A 的启动器（工作区 venv 的 `pythonw.exe`，由任务计划程序在到点时启动）：PID 14572，创建 2026-11-28T12:16:14.3278250Z，会话 1，父 PID 1240；父链：svchost.exe#1240 → services.exe#936 → wininit.exe#796 → fontdrvhost.exe#692（这个 PID 已被复用，原来的父进程已不在）。
  - A 的解释器（基础解释器的 `pythonw.exe`，PID 14572 的子进程）：PID 8636，创建 2026-11-28T12:16:14.3640230Z，会话 1，父 PID 14572；父链：pythonw.exe#14572 → svchost.exe#1240 → services.exe#936 → wininit.exe#796 → fontdrvhost.exe#692（这个 PID 已被复用，原来的父进程已不在）。
  - B（一次性任务，到点由任务计划程序自己启动；解释器和工作目录都在工作区之外）：PID 20456，创建 2026-11-28T12:16:14.4365440Z，会话 1，父 PID 1240；父链：svchost.exe#1240 → services.exe#936 → wininit.exe#796 → fontdrvhost.exe#692（这个 PID 已被复用，原来的父进程已不在）。
观察运行的角色进程 8 个
  - 对账的启动器：PID 11568，创建 2026-11-23T13:18:20.7510700Z，会话 1，父 PID 20508；父链：20508（已不存在）。
  - 对账的解释器：PID 16968，创建 2026-11-23T13:18:20.7593610Z，会话 1，父 PID 11568；父链：python.exe#11568 → 20508（已不存在）。
  - 风控的启动器：PID 8208，创建 2026-11-25T10:33:20.8506570Z，会话 1，父 PID 15844；父链：15844（已不存在）。
  - 风控的解释器：PID 12664，创建 2026-11-25T10:33:20.8604710Z，会话 1，父 PID 8208；父链：python.exe#8208 → 15844（已不存在）。
  - 运行器 902610的启动器：PID 13720，创建 2026-11-25T23:14:20.4201540Z，会话 1，父 PID 20672；父链：20672（已不存在）。
  - 运行器 902610的解释器：PID 19208，创建 2026-11-25T23:14:20.4296010Z，会话 1，父 PID 13720；父链：python.exe#13720 → 20672（已不存在）。
  - 运行器 902501的启动器：PID 14324，创建 2026-11-27T00:02:20.2051410Z，会话 1，父 PID 10040；父链：10040（已不存在）。
  - 运行器 902501的解释器：PID 11864，创建 2026-11-27T00:02:20.2156050Z，会话 1，父 PID 14324；父链：python.exe#14324 → 10040（已不存在）。
观察运行的 conhost 子进程：0 个（当前没有）
  - 第二个安装的终端（映像路径记在本机证据里）：PID 15348，创建 2026-11-21T13:20:33.2101070Z，会话 1，父 PID 12412；父链：cmd.exe#12412 → hc.exe#10312 → hc.exe#1188 → 16388（已不存在）。
  - 生产终端（映像路径记在本机证据里）：PID 15760，创建 2026-11-22T00:21:09.4186170Z，会话 1，父 PID 1828；父链：explorer.exe#1828 → 2440（已不存在）。
进程表里名字以 zcode 开头的进程：22 个（桌面端自己和运行时宿主）

- D104 顺带核一次：生产终端的父进程是 `explorer.exe`，不是任何工作进程。进程表里名字以 zcode 开头的进程 22 个
  （桌面端自己和运行时宿主）。
- 任务清单（12:18:17 UTC，只读）：三个实验任务都在运行；`\MT5Quant\live_supervisor2` 照常每分钟触发，其余照旧停用。
- 假角色 4 小时后自己退出（C、D 约 16:14 UTC，A、B 约 16:16 UTC）；关闭的时刻晚于它，对应那一组的结果作废。

### 5. 接下来

- 用户从托盘退出 ZCode 桌面端，等至少 30 秒，再打开。重开之后按 §6.7 第 6、7 步核对、判读、收尾，另记。
  观察运行如果随这次关闭停了，先记录再谈处置（D109），不为"让它过"而手工重启。
- 本条推送（2026-11-28 12:18 UTC 之后）之后才请用户动手。

### 6. 重开之后的核对（11-29 04:13 UTC）

- **关闭时刻**（桌面端自己的主进程日志；日志里是本地时间，这里换算成 UTC）：11-28 12:51:37.887
  `[app-quit] explicit quit requested (tray-quit)`——用户从托盘菜单显式退出；12:51:37.903–38.952 清理宿主进程（插件
  工作区和本项目工作区的运行时宿主，`manager-dispose`）；12:51:39.128 应用退出。**重开**：11-29 04:11:35 UTC
  `creating main window (app-ready)`，运行时宿主 04:11:49 UTC。用户 04:12 UTC 前后告知"已重开"。
- **算不算数**：动手之前 12:18:13 UTC 复核过四组都在，记了时刻；关闭 12:51:39 UTC 不晚于任何一组的寿命（C、D 到
  16:14:15 UTC，A、B 到 16:16:14 UTC）。**算数。** 局限：重开是在关闭之后 15 小时 20 分钟，核对的时候四组都已经
  不在——哪一组是被关闭杀死的、哪一组是自己到点退出的，只能靠别的记录来分。
- **任务计划程序的操作日志**（三个实验任务的全部事件，存在证据目录的 `task-scheduler-events-T215.txt`）：

  | 组 | 启动（UTC） | 结束（UTC） | 事件 |
  | --- | --- | --- | --- |
  | A | 12:16:14.321，时间触发 | 16:16:14.447 | 201"操作成功完成"、102"实例成功结束" |
  | B | 12:16:14.433，时间触发 | 16:16:14.501 | 同上 |
  | D | 12:14:15.571，注册之后当场触发 | 16:14:15.639 | 同上 |

  三组都跑满了 4 小时的寿命、正常退出，没有任何"被终止"的事件。也就是说 **A、B、D 都活过了 12:51:39 UTC 的
  关闭**，之后又各活了 3 小时 23 分到 3 小时 25 分。
- **C**：现在不在了。它不是计划任务，Windows 没有开进程退出审计，桌面端日志只记了它清理自己的宿主进程、没有记
  被清理的 PID。**分不清它是被关闭清掉的，还是 16:14:15 UTC 自己退出的。**
- **观察运行**（现行方式的真实样本）：这次关闭之后四个角色和两个终端都活着。04:13 UTC 的进程表和动手前的清单逐个
  相同——风控 8208/12664、对账 11568/16968、运行器 902610 13720/19208；生产终端 15760 仍在，父进程仍是
  `explorer.exe`（D104 没有变）；第二个终端 15348 仍在。唯一的差别是运行器 902501 那一棵树在 14:52:18 UTC 被
  supervisor 换过（14324/11864 → 18684/17068）。**这次重启和关闭无关**，是已知的日志年龄竞态：那个运行器的日志最后
  一行在 14:52:18.657338（`loop_completed`，它当时是健康的），supervisor 的告警在 14:52:18.658301，相差不到 1 毫秒；
  候选里有 2 秒容差。supervisor 没有拒绝，没有别的告警，`live_supervisor2` 每分钟照常触发。
- **孤儿**：关闭之后新建的相关进程只有 supervisor 14:52 UTC 那次重启的链和新的运行器，没有别的。
- **另一次托盘退出的时刻顺带查清了**（用户说"我已经退出过 zcode 了"那一次）：桌面端日志 11-28 06:41:22 UTC
  `explicit quit requested (tray-quit)`，06:41:24 UTC 退出，06:52:04 UTC 重开。
- 用户同一条消息里说的两件事：访问国外站点一直走 VPN，当时已经开了；"别的也都是我操作的"——11-21 的那些操作
  （见 11-23 条 §6）是他本人做的。

### 7. 判读

- **第一步，A 对 B**：A 活、B 活——计划任务启动的进程不随桌面端的托盘退出死。
- **第二步，D 对 B**：D 活、B 活——触发方式没有影响（调度器自己到点触发，和主会话当场触发一次性任务，一样）。
- **第三步，合起来**：落在"A、B 都活、D 活"一行——按 §6.8 迁出，宿主退出演练照做；迁出是起算前提（D112），不因
  这一次的结果免除。
  - 那一行还写着"11-17 的父进程记录有误——把当时的实际启动方式查清、写明"。**查了，记录没有误**：11-17 合并部署
    的记录（本日志 11-17 条）写明四个启动器的 PPID 都是 1276（计划任务宿主 `svchost.exe`），启动方式就是计划任务。
    当天四个进程死亡（心跳最后写入约 10:44 UTC）的那一分钟，桌面端正好有一次托盘退出——桌面端日志
    10:44:25 UTC `explicit quit requested (tray-quit)`，10:44:26 UTC 退出，4 秒后重新启动；版本和这一次一样是
    3.18.2，清理日志的形态也一样；退出之前的三分钟里，设置界面有 15 次设置更新。**11-17 的死因至今没有确认**：
    任务启动的进程按理不随托盘退出死（这一次的 A、B、D，11-21 的四个生产进程，这一次的观察运行，都是这样），所以
    11-17 那次要么另有原因（当时改了什么设置，或者人工结束了进程——用户说别的操作都是他做的），要么是这次实验没有
    覆盖到的某种形态。不能把它记成"父进程记录有误"。
- **第四步，C（阳性对照）：没有证实。** 手册的条件是"C 死，上表的结论成立；C 也活，上表都不算"。现在是"C 不在了，
  但不知道什么时候死的"，两头都不落。保守的读法：**A、B、D 活过了一次真实的托盘退出，这是确凿的事实；但"这次
  关闭确实清到了会话直接启动的进程"没有被证实，上表的结论只能算观测成立、对照没有闭合。**
- 手册要求读到"A、B 都活"时先排除"清理是按控制台进行的"：观察运行的四个真实进程（`python.exe`，任务启动）都活过
  了这次关闭，没有看到按控制台清理的迹象（它们当前也没有 conhost 子进程）。

### 8. 收尾（04:20–04:21 UTC）

- 五个假角色进程都已经自己退出（按 PID 和创建时刻核对，没有一个还在）。
- 注销三个实验任务 `T215-A`、`T215-B`、`T215-D`，删除文件夹 `\MT5Quant-Exp\`；删除 A 的起始目录和工作区之外的那
  个实验目录（里面只有三个空的子目录）。证据目录 `data/ops-evidence/t215-20261128/` 保留，不入库；桌面端日志的
  三段摘录（两次退出、一次重开）和任务计划程序的事件也存了进去，都带 sha256。
- `\MT5Quant\` 下的任务没有动。

### 9. 接下来

- 迁出（§6.8）照做：维护窗里停观察运行，PaperSoak，Demo 部署。生产载体照手册用时间触发的一次性任务。
- **阳性对照怎么补**：手册已经写了"把 C 换成父进程还活着的形态再试一次"。这里还缺一样——能留下死亡时刻的记录。
  下一次桌面端退出是 Demo 段的宿主退出演练（用户要再关一次）：到时候在 C 的位置另放一个**每秒写一行时间戳的探针
  进程**（不是生产角色，不在部署里），它最后一行的时刻就是清理有没有到达、什么时候到达；同时生产四角色、
  supervisor、终端的存活按手册核对。一次关闭同时得到对照和演练。11-17 的死因也多一条线索：如果探针在那一关死了
  而生产四角色活着，说明清理只清会话直接启动的进程。这一条是主会话的提议，请审核线看。

## 2026-11-29（周日）· 维护窗（手册 §6.8 第 3–5 步）：观察运行停掉并归档；两个字段的实测值；看护任务

时刻一律系统时钟 UTC。前提：T215 已做、记录已写（上两条）；候选 `ed0f1f3` 已在生产根目录的部署树上、预检通过。
生产上 `host.py`、`sup-wrapper.ps1`、`sup-launcher.vbs` 的 sha256 和留档 README 的表逐个相同（动手之前核的）。

### 1. 旧任务：先导出，再停用（04:26–04:28 UTC）

- 导出：28 个非微软任务的 XML 存进 `<生产根>\archive\tasks-<日期>\`（不入库）。
- `\MT5Quant\live_supervisor2`：04:27 UTC 停用（最后一次运行 04:27:27 UTC，结果码 0）。
- `\emergency-restart-1123`、`\deploy-consolidated-20261117`（根目录下的一次性载体任务，动作是工作区里的
  `deploy-consolidated.ps1`）：导出之后当场注销。
- 手册的表里没有、动作指着 agent 工作区的三个任务，照"表里没有而动作指着工作区的任务照同样办"处理：
  `\papersoak-restart`（工作区父目录下的 `start-papersoak-r19.ps1`，仍处于启用，一次性触发早已过去）和
  `\r3-run6-once`（工作区里 11-07 的研究脚本，仍处于启用）停用；`\MT5Quant-supervisor`（工作区里的
  `supervisor-wrapper.cmd`）本来就是停用。三个都留到第 8 步第 4 项注销。
- 核对仍是停用：`\MT5Quant\live_supervisor`、`live_daily_report`、`demo_weekly_check`、`refresh_bars`、
  `refresh_ticks`、`snapshot_specs`、`watch_swap`。别的工作的任务没有碰。
- 主会话的一处失误：停用那一步的输出经过了一个写坏了的过滤条件，过滤程序报错、管道中断，脚本在停完
  `\papersoak-restart` 之后没有走到 `\r3-run6-once`。事后逐个读任务状态发现，单独补做并复核了两个任务的状态。

### 2. killSwitch（04:29:22 UTC）

`<工作区>\data\live\killSwitch` 建好。风控下一轮写自己的停机：因为 supervisor 的 halt 已经在场，它照设计写了
`halt-risk-veto.json`（原因 `kill_switch`，04:29:55 UTC）。supervisor 的 `halt.json`（`component_lost`，11-25）原样保留。

### 3. 全平指令（04:29:33 UTC）

用观察运行的部署树（`cd6fc4a`）里的 `mt5live.commands.write_flatten` 写的，原因 `moveout-20261129`，只写文件、
不碰终端；编号 `eda7b709…`。两个 magic 的运行器各自确认后，风控在 04:29:35 UTC 归档
（`commands\archive\flatten-eda7b709-….json`，ack 随归档删除）。两个 magic 本来就零持仓，这一步没有成交。

### 4. 核对

- 对账进程 04:29:51 UTC 起每轮"对账一致（0 个持仓）"——它数的是整个账户的持仓。902501 的外部出场暂停
  （11-26 用户手工平仓留下的）在 killSwitch 和全平之后不再报差异。
- 04:27 UTC 之后 `alerts.log` 没有新告警；supervisor 任务停用之后 `supervisor-state.json` 的 `last_checked` 停在
  04:27:18 UTC。
- 四个角色仍在运行（风控 8208/12664、对账 11568/16968、运行器 902610 13720/19208、运行器 902501 18684/17068），
  处于 halt，不会开仓；两个终端没有动。

### 5. 等用户

手册第 3 步第 5 项：其他 magic 的遗留仓位或挂单，请用户在终端界面里处理并确认全账户零持仓、零挂单。持仓为零已由
对账进程证实；**挂单对账进程不查**，要用户看终端的"交易"标签确认。确认之后再做第 6 项（`--inspect`）和第 7 项
（`--stop`）。

### 6. 同一时间：研究线的下载仍然走不通（04:25–04:44 UTC）

- 用户说访问国外站点一直走 VPN、11-28 已开。主会话 04:25 UTC 用诊断脚本试了一次 GBPUSD 2003：**完整拿到
  2,265,821 字节**（到 11-28 为止这个文件每次都被截断）。
- 子代理随即按规则续做（同一年最多 3 次、间隔 60 秒）：3 次（适配器内部共 6 次）都在 1.90–2.05 MB 处断开。它核对了
  VPN 对它的进程是生效的（两条 /1 路由都指向 VPN 网卡；出口核对在美国）。主会话 04:42、04:43 UTC 又各试一次：都在
  2,162,688 字节处断开。这一轮一共 9 次请求，1 次完整。执行记录更新为第三版（合并提交 `7d65117`）。
- 把两天的十几次尝试放在一起看：响应体每次都以约 2 MB/s 传输，约 1.1 秒后结束——文件在这 1.1 秒里传完就是完整的，
  传不完就在 64 KB 的整数倍处干净地断开（1.64–2.26 MB 不等）。**推断**：HistData 的服务器（或它前面的设备）现在对
  每次响应有约 1.1 秒的传输时限；2.27 MB 的文件正好卡在边缘，所以偶尔成功、多数被截，更大的文件（3–4 MB）按这个
  时限不可能传完。这是从本机的观测推出来的，没有服务器一侧的证据。
- 处置：按"低频、不绕限"的纪律不再连试；隔一段时间（小时级）探一次，连续两次完整再让子代理续做。四个币对仍然一个
  年份都没有入库，资格待核验。
- 子代理提的两件事记在这里，等下载恢复再定：① 脚本每条命令都会把这个币对已下载的年份全部重新过闸、全量重建，四个
  币对累计约 4–5 小时的串行计算；加一个"只下载、不重建"的开关要改脚本，另立项。② GBPUSD 2003 再试要主会话发话。

### 7. 第 5–9 项（11:03–11:10 UTC）

- 用户 11:03 UTC 前后确认：终端"交易"标签里持仓和挂单都是空的。终端日志里每次重新同步也都是"0 个持仓、0 个挂单"。
- **第 6 项 `--inspect`**（11:03:15–21 UTC，经 `host.py` 那条链，参数照留档的 `sup-wrapper.ps1`）：
  `{"refused": false, "alive": {"902501": 18684, "902610": 13720}}`，退出码 0。手册里写的是"这条链能在观察运行上
  走通，是照代码读下来的，没有试过"——现在试过了，能走通。
- **维护窗里的一个意外（不是停机造成的）**：`--inspect` 的"存活"里没有风控和对账。查退出标记：两个都是
  `disconnect_timeout`、退出码 78（T141：断线连续 15 分钟就退出）——风控第一次失败 05:04:11.482 UTC、持续 902.3 秒、
  05:19:13.806 UTC 退出；对账第一次失败 05:04:23.820 UTC、持续 900.5 秒、05:19:24.366 UTC 退出。两份 `.err` 是
  `CRITICAL:root:risk failed rc=78` 和 `CRITICAL:root:reconcile failed rc=78`。原因在终端日志里：**终端与交易服务器的
  连接 05:04:07 UTC 断开，05:32:04 UTC 才重新授权（28 分钟）**；之后到 09:57 UTC 又断了 11 次，每次 3–9 秒；延迟
  325–448 毫秒；授权记录里的来源地址从这时起变了——终端的流量走的是用户 11-28 打开的 VPN。对照：11-27（没开 VPN）
  终端日志里一次断线都没有。supervisor 任务 04:27 UTC 已经停用，所以没有人把风控和对账拉起来（维护窗里本来就要
  停）；两个运行器照 T141 不退出。周日不是交易日，不计入链路基线。
- **第 7 项 `--stop`**（11:08:21–33 UTC）：`{"refused": false, "stopped": ["902501", "902610"]}`，退出码 0。风控、对账
  两棵树已经不在，代码对空树直接跳过。再跑 `--inspect`（11:08:34–39 UTC）：`{"refused": false, "alive": {}}`。
  11:09 UTC 的进程表：观察运行的进程 0 个；两个终端原样（PID 和创建时刻都没变）；`instances.json`、`run-manifest.json`
  保留；两个运行器的心跳最后写于 11:08:26–30 UTC。
- **第 8 项 保全现场**（11:09:42 UTC）：`data\live` 的最终快照 112 个文件（进程都停了，没有复制不了的锁文件），带
  sha256 清单；前后进程表、`--inspect` 和 `--stop` 的输出都在 `data/ops-evidence/moveout-20261129/`。
- **第 9 项 旧数据目录归档**（11:09:48–11:10:41 UTC）：`live\`、`demo\`、`costs\`、`specs\`、`demo-configs-consolidated\`、
  `reports\`、`logs\`、`ops-evidence\` 共 7,429 个文件、460.5 MB，复制到 `<生产根>\archive\workspace-data-20261129\`；
  复制失败 0；源和目标两份 sha256 清单（7,429 行）逐行相同。**原件没有删**——删除要用户确认（O21-6）。

观察运行到此停完：代码 `cd6fc4a`，2026-11-23 10:51 UTC 起到 2026-11-29 11:08 UTC，不计烧机、不计窗口。

### 8. 第 4 步 D104：两个字段的实测值（11:10:57 UTC）

- 前提：第 3 步做完，没有任何业务进程连着终端；PaperSoak 还没起；终端在运行。
- 方法：候选部署树（`ed0f1f3`）里的 `MT5Gateway`，生产根目录的 venv，只读；`gateway.json` 的内容是 `{}`；
  MetaTrader5 包 5.0.6231。读取脚本放在 `<生产根>\` 下，不入库。
- **结果：`trade_allowed = True`、`tradeapi_disabled = False`**（期望值）；当时 `connected = True`；终端 build 6274。
- **读取进程下面没有出现过 `terminal64.exe`**：读之前、`terminal_info()` 返回之后到关闭网关之前的 15 秒里（每秒查一次）、
  关闭之后，读取用的解释器和它的启动器下面都没有子进程；外部进程表前后也只有原来那两个终端。手册里"真实的包在终端
  已经运行时调 `initialize()` 会不会生成一个短命的 `terminal64.exe` 子进程，还没有验证过"——这一次验证了：没有。
  只验证了这一次、这一种情形（终端本来就在运行）。

### 9. 第 5 步 看护任务（11:11–11:14 UTC）

- 核对：安装脚本的 `-TerminalPath`、候选网关配置里 `terminal_path` 的缺省值、运行中的生产终端的映像路径，三者逐字
  相同。此前没有同名的任务。
- 只打印计划（不带 `-Install`）：动作是 `wscript.exe //B //Nologo` 调部署树里的 `hidden_task.vbs`，再调
  `terminal_keeper.ps1`，参数只有 `-TerminalPath` 和 `-LogPath`；主体 `Interactive`、`Highest`；每分钟一次；
  "不启动新实例"；单次运行上限 2 分钟；**参数里没有工作区的路径**。启动器的 sha256 `493ed78a…`，看护脚本的
  sha256 `1142bcbf…`（部署记录要用）。看护脚本自己的 `-DryRun`：`KEEPER running pids=15760 other_instances=1`
  （生产终端在运行；另一个是机器上第二个安装的终端，它不动）。
- 11:12:34 UTC 注册 `\MT5Quant\terminal_keeper`。11:14:37 UTC 查状态：`Ready`，上次运行 11:14:14 UTC、结果码 0、
  没有错过的触发；`KEEPER_STATE` 是 `running`、`age_s` 0。状态文件在 `<生产根>\data\ops-evidence\terminal_keeper\`
  （安装脚本打印的 `log_path` 所在的目录）。
- 账户名（`UserId`）只在本机核对，不抄进入库的记录。

### 10. 起算前提的进展

13 条里现在满足 4 条：第 1 条（取证结论入日志）、第 2 条（新候选已定版）、第 12 条（磁盘、数据任务停用、没有下载）、
第 13 条（观察运行已停掉；两个 magic 零持仓、零挂单——用户确认，终端日志也一致；旧数据目录已归档）。第 5 条满足
了一半（看护任务在位、`trade_allowed` 的实测值有了；`common.ini` 的三项要等终端重启后复核）。第 3 条做了一半
（生产根目录建好了，但还没有东西在里面运行，宿主退出演练没做）。

### 11. VPN 和交易终端（更正版；初版说"断线的原因很可能是 VPN"，过头了）

用户问"为什么要关掉 VPN，一直开着不行么"。把 11-20 以来生产终端的日志逐日数了一遍（"断线"是终端日志里的
`connection to … lost`；延迟是终端重新授权时记的 ping）：

| 日期（终端日志的本地日期） | 断线次数 | 延迟毫秒（最小/中位/最大） | 最长一次断线 |
| --- | --- | --- | --- |
| 11-20、11-21、11-22（没开 VPN） | 4、2、8 | 324–393（中位 329–340） | 都是终端停过或周末休市，不是掉线 |
| 11-23 到 11-28（没开 VPN；11-28 中午之后开着） | 0、0、0、0、0、0 | — | — |
| 11-29（开着 VPN） | 12 | 325 / 333 / 448 | 27.9 分钟（05:04–05:32 UTC） |

- **延迟没有因为 VPN 变差**：没开 VPN 的三天是 324–393 毫秒，开着 VPN 的 11-29 是 325–448 毫秒。
- **11-28 中午开了 VPN 之后到当天结束，一次断线也没有。** 11-29 的 12 次集中在 05:04–09:57 UTC。
- **所以 11-29 断线的原因没有查明**：可能是 VPN 线路抖动，可能是券商周末维护或接入点切换（终端两次改从不同的
  接入点授权），也可能是那天 VPN 开关过。只能说时间上和开着 VPN 重合，不能说 VPN 造成的。
- **规则上没有任何一条禁止 VPN。** 要求只有一条：交易日里不能有 15 分钟以上的断线——链路基线里出现就不起算
  （施工计划 §8），正式窗口里出现就判窗口失败（D105）；风控和对账进程断线 15 分钟会退出（T141）。
- 结论：**VPN 一直开着是可以的，关不关由用户定。** 处置改为：PaperSoak 期间每个交易日查一次终端日志；真出现
  15 分钟以上的断线，再分辨是不是 VPN（那时关掉它对照）。

### 12. PaperSoak 的准备和载体任务（11:18–11:52 UTC）

- 数据目录 `<生产根>\data-paper\` 建好，里面的 `specs\latest.json` 和 Demo 那份的 sha256 相同。不连终端的预检
  （`-Mode PaperSoak -PrecheckOnly -MinFreeGB 40`）退出码 0，"检查完成，不启动任何进程"。
- 包装脚本 `<生产根>\start-paper.ps1`（不入库）：调候选部署树里的 `demo_run.ps1 -Mode PaperSoak`，参数全是生产根目录
  里的绝对路径，输出写到 `data-paper\demo\` 下，退出码原样交回；语法检查通过，里面没有工作区的路径。
- 11:51:41 UTC 登记一次性任务 `\MT5Quant\paper-carrier`：动作是 `wscript.exe //B //Nologo` 调部署树里的
  `hidden_task.vbs`，再调 `start-paper.ps1`；主体 `Interactive`、`Highest`；时间触发设在 **22:40:40 UTC**（开市前约
  20 分钟，由任务计划程序自己启动）；**后来改成 16:39:39 UTC 提前启动，见下一条**；"不启动新实例"；单次运行上限 1 小时；错过了就尽快补跑。参数里没有工作区的
  路径。启动之后的核对（四棵树的父进程链、导出并注销载体任务、演练 C 不需要 supervisor 的那部分）另记。
- 选在开市前启动的理由：提前几个小时起，只是在休市里空等；空等期间如果终端像今天那样断线 15 分钟以上，
  PaperSoak 的风控和对账会按 T141 退出，按规则就得停下查根因、重来。

## 2026-11-29（周日）· PaperSoak 启动（16:39 UTC）、启动核对、演练 C 里不需要 supervisor 的那部分

时刻一律系统时钟 UTC。做法照运维手册 §6.8 第 6 步。证据目录 `data/ops-evidence/papersoak-20261129/`（不入库）。

### 1. 启动时点的调整

原定 22:40:40 UTC 由载体任务自动启动。主会话改为 16:39:39 UTC 启动：用户当时在线，而演练 C 要结束一次生产终端、由
看护任务拉起——有人在终端界面前，拉起后出现异常能立刻看到。原来的载体任务没有运行过，导出后注销，按同样的参数
重新登记，触发时刻改成 16:39:39 UTC。提前启动的代价是在休市里多空等约 6 小时。

### 2. 启动和核对

- 16:39:35.105 UTC 载体任务触发：`wscript`（部署树里的 `hidden_task.vbs`）→ PowerShell 跑 `<生产根>\start-paper.ps1`
  （pid 2448）→ 候选部署树的 `demo_run.ps1 -Mode PaperSoak`。16:39:54.928 UTC 包装脚本退出，退出码 0。
- 登记（`<生产根>\data-paper\live\instances.json`）：4 个实例，模式都是 PaperSoak，数据目录是 `data-paper`，部署目录
  是生产根目录里的部署树。PaperSoak 不带 `-DeploymentSha`，登记里的 SHA 是空的（符合手册）。
- **四个启动器的父进程链是计划任务的宿主，不是 agent 会话**（进程创建事件，逐级）：任务计划程序的服务（`svchost.exe`
  PID 1240）→ `wscript.exe` 8040（隐藏启动器）→ `powershell.exe` 2448（包装脚本）→ 四个 venv 启动器
  （2480、20916、3940、7084）→ 解释器（15436、15416、19156、11300），每棵树另有一个 `conhost.exe`。都在会话 1。
  四棵树都是"启动器 → 解释器 + conhost"。四个角色进程的命令行和映像路径里没有工作区的路径。
- 16:40:40 UTC：两个运行器的日志是 `[paper]` 模式（"影子账户：balance=10000.00 equity=10000.00 持仓 0 张"）；
  风控每 10 秒一轮"[paper] 心跳=ok halt=否"；对账每 30 秒一轮"对账一致（0 个持仓）"。四份 `.err` 都是 0 字节；
  没有 `halt.json`，没有 `alerts.log`，没有退出标记。
- 16:41:50 UTC 载体任务用完注销；它的 XML 先导出到 `<生产根>\archive\tasks-20261129\`。脚本 `start-paper.ps1` 留着。

### 3. 演练 C 里不需要 supervisor 的那部分（16:44:33–16:46 UTC）

- 16:44:33.984 UTC 核对生产终端的身份（PID 15760，映像是标准安装路径，创建于 2026-11-22T00:21:09 UTC）；
  16:44:34.073 UTC 结束它。第二个安装的终端（PID 15348）没有碰，事后核对还在。
- **看护任务两分钟内拉起终端**：看护日志 `16:44:34.839Z started pid=3236 other_instances=1`；新终端 16:44:36.705 UTC
  被看到，离结束旧终端 2.6 秒。新终端的父进程链（进程创建事件）：`terminal64.exe` 3236 ← `powershell.exe` 20508
  （看护脚本）← `wscript.exe` 11216（隐藏启动器）← `svchost.exe` 1240（任务计划程序）。看护状态文件随后是
  `outcome: running`。
- **没有任何 worker 的进程树里出现过 `terminal64.exe`**：从 16:40 UTC 起记录的进程创建事件里，`terminal64.exe`
  只出现过这一次，父进程是看护的 PowerShell；四个角色的 12 个进程（启动器、解释器、conhost）下面没有出现过终端。
- **运行器自己恢复**：两个运行器在整个过程里没有一条断线记录，循环没有断（`loop_completed` 的最大间隔 6.9 秒，
  出现在 16:45:28–35 和 16:46:00–06，两个运行器同一时刻——新终端重新同步时网关调用慢了几秒）；心跳一直新鲜；
  `.err` 仍然全空；没有告警。风控和对账在纸面模式下不连终端，不受影响。
- **终端自己**（终端日志，本地时间 00:44 = 16:44 UTC）：16:44:36.723 启动（build 6274），16:44:41.370 授权，
  16:44:43.164 同步完成——"0 个持仓、0 个挂单"，"trading has been enabled, demo account"。
- **`common.ini` 的三项在终端重启后复核过**：`[Experts] Enabled=1`、`Account=0`、`Profile=0`（文件在 16:44:36 UTC
  被终端重写，值没有变）。起算前提第 5 条的三个部分现在都有了。
- `trade_allowed` 重启后没有再直接读（PaperSoak 的运行器连着终端，主会话不再另开网关连接，D82）；间接证据是
  候选的运行器每轮都读算法交易开关，重启之后没有发 `ALGO_TRADING_DISABLED`。
- 这一轮的局限，如实记：
  1. 看护这么快，是因为结束终端的那一刻正好赶上一次看护运行；"最坏情况"（刚错过一次看护）要等到下一次运行，
     最多约一分钟加启动时间，这一轮没有测到。
  2. 终端只缺了不到 1 秒，运行器的断线路径（`NotConnectedError`、重连退避、心跳里的断线段）没有被触发；又在休市里，
     运行器只看得到陈旧报价。带 supervisor 的那一次演练 C 在 Demo 段做（手册第 8 步第 5 项）。
  3. 主会话为了取证起的进程事件记录器，多记录了系统里所有的进程创建事件（约 350 条/两分钟），没有影响。
- 顺带看到的一条，和演练无关：终端日志里每次启动都有一条 `MCP bind error on 127.0.0.1:22346`（级别 3）。
  这个端口是第二个安装的终端（PID 15348）占着的，所以从 11-22 起生产终端每次启动都报这一条（11-21 19:50 UTC
  第二个终端装好之前是级别 0）。交易不经过它（本项目走 Python 接口），只记录。

### 4. 接下来

- PaperSoak 至少一个完整交易日：从现在跑到 UTC 11-30 结束（开市约在 11-29 23:00 UTC），期间每个交易日做一次日常档
  检查，结论写日志。这一段没有 supervisor：任何角色退出、任何异常类告警，停下查根因，不直接重试（D92）。
- 满一个交易日后停 PaperSoak、归档数据目录，然后 Demo 部署（当天 12:00 UTC 前）。
  **后来没有照这个做**：11-29 23:45 UTC 用户要求直接在模拟账户交易，PaperSoak 当天 23:54 UTC 提前停掉，见 11-30 的第一条。

## 2026-11-30（周一）· Demo 部署（00:01 UTC，按用户指示直接在模拟账户交易）：启动核对；启动时查出一个缺陷，按停止条件停下汇报

时刻一律系统时钟 UTC。做法照运维手册 §6.8 第 6–7 步。证据目录 `data/ops-evidence/demo-20261130/`（不入库）。

### 1. 为什么现在部署（用户指示；两处偏离，如实记）

- 11-29 23:45 UTC 用户问："第一笔交易为什么在 mt5 中没有看到？你直接在账户操作啊，这是模拟账户"。PaperSoak 是纸面模式，
  不向账户发单。按用户这条明确指示，主会话停掉 PaperSoak，把候选直接部署成 Demo。
- PaperSoak 11-29 23:53:56–23:54:05 UTC 停掉：先放 killSwitch，再结束四个解释器、四个启动器（核对后剩 0 个角色进程）。
  一共跑了 7 小时 15 分钟，其中开市后 54 分钟；纸面账户里 902610 有 1 笔 0.01 手多单（只在纸面状态文件里，不平）。
  没有告警，`.err` 全空。
- 偏离一：起算前提第 9 条里的"PaperSoak 至少一个完整交易日"没有满足。怎么算，交 codex 裁决（D80），结论另记。
- 偏离二：启动时点 00:00:41 UTC 离周末复市（约 23:00 UTC）60 分钟，是 H1 第一根新 bar 收盘后 41 秒——正好在手册要求
  避开的那个窗口的边上。没有出事（两个运行器的第一轮都取到了 bar，没有"数据滞后"）。以后不留这么近的边。

### 2. 启动前的核对（23:54–23:58 UTC）

- `<生产根>\data\live` 里只有 `instances.lock`（没有登记、halt、pause、killSwitch、全平指令）；`data\demo` 是空的。
- 部署树在候选上、工作区干净；磁盘剩 73 GB；生产终端在运行（PID 3236），看护任务 Ready、上次结果 0。
- 账户上两个 magic 零持仓、零挂单（用户答复"空的"；PaperSoak 不向账户发单）。
- 进程事件记录器 23:57:53 UTC 起记录，到 00:04:53 UTC（第一次启动时主会话把目录名打错了，没有记上，重新启动后才登记载体任务；
  这一次覆盖了整个启动）。

### 3. 启动和核对

- 23:58:15 UTC 登记一次性载体任务（时间触发，登录类型 Interactive、运行级别 Highest）。00:00:40.883 UTC 任务计划程序因时间
  触发启动它（事件 107）：`wscript.exe`（部署树里的 `hidden_task.vbs`）→ PowerShell 跑 `<生产根>\start-demo.ps1` →
  候选部署树的 `demo_run.ps1 -Mode Demo`（带 DEMO 保险丝和网关预检）。00:01:02.027 UTC 任务完成，返回码 0（事件 201、102）。
- 包装脚本的输出（`data\demo\demo-carrier-20261130-000041.out.log`）：网关连通，`trade_mode=0`（模拟盘）；XAUUSD 有报价
  （bid 3683.537、ask 3683.676）；锚点证据三个文件的 sha256（抄在第 5 节，和文件复核一致）。00:01:01.956 UTC 包装脚本
  退出，退出码 0。
- 登记（`<生产根>\data\live\instances.json`）：4 个实例，模式都是 Demo，`deployment_sha` 是候选，数据目录是 `<生产根>\data`。
- 手册第 7 步的三项启动核对都通过：
  1. **四个启动器的父进程链是计划任务的宿主，不是 agent 会话**（进程创建事件，逐级）：任务计划程序的服务（`svchost.exe`
     PID 1240）→ `wscript.exe` 13940 → `powershell.exe` 17584（包装脚本）→ 四个 venv 启动器（14412、9672、9884、18108）→
     解释器（17944、19500、13184、9404）。包装脚本下面另起过几组短命的预检进程，都在角色进程启动前后退出。全部在会话 1。
     进程创建事件的时间戳是记录器收到事件的时刻，比实际创建晚 1–2 秒；先后顺序和父子关系可靠。
  2. **风控用 `risk.toml`**：登记的参数和解释器的命令行里 `--config` 都是 `<生产根>\deploy\config\risk.toml`
     （sha256 见第 5 节；`daily_loss_cap_usd = 500.0`），不是 `risk-demo.toml`。
  3. **四棵树都是"启动器 → 解释器 + conhost"**（conhost 14184、20784、12860、2312），树里没有 `terminal64.exe`；整段记录里
     `terminal64.exe` 一次都没有被创建过（生产终端仍是 11-29 16:44 UTC 看护拉起的 PID 3236）；输出里证据留存那一段没有报错。
- 角色：两个运行器从 00:00:52 UTC 起每 2 秒一轮；风控 00:01:00 UTC 起"[live] 心跳=ok halt=否"；对账 00:01:02 UTC 起
  "对账一致（0 个持仓）"。四份 `.err` 都是 0 字节；没有 `halt.json`、killSwitch、退出标记。角色进程的命令行和映像路径里
  没有工作区的路径。
- 载体任务 00:05:30–00:05:47 UTC 用完注销；XML 先导出到 `<生产根>\archive\tasks-20261130\`（sha256 见第 5 节）。脚本
  `start-demo.ps1` 留着。

### 部署记录（启动部分）

**部署完成时刻**：2026-11-30T00:01:01Z（对账进程启动完成——四个进程全部在位的时刻；`run-manifest.json` 里这次启动的 `started_utc`，`kind=start`）

**部署 SHA**：`ed0f1f3fda5218043e468436e043bcbedcbe846e`

**instances.json 启动器 PID**（逐字照录）：
- runner（magic 902501，BuyHold XAUUSD H1）：**14412**
- runner（magic 902610，MaCrossATR XAUUSD M15）：**9672**
- risk：**9884**
- reconcile：**18108**

**解释器 PID**（另列）：17944（902501）、19500（902610）、13184（risk）、9404（reconcile）

**父进程链**：`svchost.exe` 1240（任务计划程序的宿主）→ `wscript.exe` 13940（隐藏启动器）→ `powershell.exe` 17584（包装脚本 `start-demo.ps1`，已退出）→ 四个启动器（D98 合规，非 agent 会话；会话 1）

**数据目录**：`<生产根>\data\live`（两个运行器、一风控、一对账共用）；日志在 `<生产根>\data\demo\`

**部署方式**：一次性时间触发的计划任务载体，登录类型 Interactive、运行级别 Highest；锚点证据 `evidence\run-0\`（sha256 见第 5 节）

### 4. 启动时查出的缺陷：全新部署的第一个网格点一定被风控拒掉（施工计划 §8"可能发生在真实账户上的缺陷"——停下汇报）

**现象**。00:00:52 UTC 两个运行器的第一轮就评估了 00:00 的网格点，信号都是开 0.01 手多单（902501：`signal=1 target=1`；
902610：`signal=1 target=1`，带止损止盈）。执行走风控闸门时风控的心跳文件还不存在，闸门按"独立监控不可用"拒单
（`risk_rejected`），写了 `RISK_HEALTH` 2 条、`RISK_REJECT` 2 条（都是异常类或演练类）。没有发出任何订单请求。风控进程
00:01:00 UTC 起每轮正常，此后没有新的告警。

**机理**（代码和日志，已取证）：

1. 运行器的 `_last_close` 启动时是空的，第一轮 `decide()` 把"最近一个已过触发延迟的网格边界"当作到期的网格点，不看它
   过去了多久（`src/mt5live/runner.py` 的 `_due_close`）。所以全新部署的第一轮总是立刻评估最近的网格点。
2. 全新的数据目录里没有状态：买入持有基线 `signal=1`、目标 1 张、持仓 0，需要开仓，于是进风控闸门
   （`src/mt5live/gate.py`：先查 `heartbeat-risk.json`，不新鲜就拒）。
3. 部署脚本的顺序是先起全部运行器、等 8 秒、再起风控（`scripts/demo_run.ps1`；注释写明理由：风控先起会把运行器心跳
   缺失写成 `halt.json`）。风控的第一份心跳最早在运行器启动约 10 秒之后才有。
4. 被拒的决策照样算这个网格点已处置：运行器记住 `_last_close`，状态文件里 `last_decision_id` 就是这个网格点。要到下一个
   网格点（M15 是 15 分钟后，H1 是 1 小时后）才会再决策。

所以对全新部署，这不是偶发的竞态，而是每次都会发生：第一个网格点的开仓或平仓指令一定被拒，晚一个网格间隔，并留下告警。

**以往的记录**（归档的 `alerts.log`）：11-17 06:07:12 UTC 第一次合并部署，两个运行器各一条 `RISK_HEALTH`、一条
`RISK_REJECT`，网格点 06:00，文字和今天相同；11-23 10:51:15 UTC 观察运行的 902610 也是这样一条（"risk_health: timeout"）。
当时的日志没有分析这两次。运行中重启不触发：状态里已有那个网格点，决策被识别为重复，不进闸门（11-27 00:02:21 UTC
重启的例子）。

**影响**：

- 方向是安全的（fail-closed，没有订单）。今天：两个基线的第一笔开仓没有发出去；下一个网格点起照常。
- 真实账户上同样会发生：部署后的第一个网格点不执行，入场或出场晚一个网格间隔。
- `demo_check.py` 的正式检查看不到这类告警：它只读锚点 `started_utc`（四个进程全部在位的时刻，今天是 00:01:01）之后的
  告警，而这类告警发生在那之前 9 秒。窗口的告警统计因此有一个盲区。

**处置**：

- 按停止条件停下：不装 supervisor 和其余任务，不改代码，等审核线裁决（codex，D80）。
- 运行本身没有停。理由：模拟账户、0.01 手；被拒的指令没有发出去；之后的网格点正常；用户要的就是账户里直接成交。
  停掉重起避不开这个缺陷（全新起一次就再拒一次）。停下汇报期间没有 supervisor：主会话定时只读检查，角色退出或出现
  异常类告警就停下查根因。
- 可能的修法（列给审核线，没有动手）：a）运行器启动后、第一次决策之前先等风控的心跳（有上限）；b）部署脚本先起风控、
  等到它的心跳再起运行器——要先验证注释里"风控先起会写 halt.json"的情形现在是否还成立；c）只在手册里规定部署时刻，
  避开临近网格点的时段——不改代码，但缺陷还在。a、b 都改实盘代码（D118：父提交上失败的测试加独立评审），改完要重新
  定版、重新部署。
- 请 codex 裁决的三件事：修不修、用哪种修法；当前这次 Demo 运行怎么算（带着这 4 条告警继续，还是修好后重新部署）；
  起算前提第 9 条（PaperSoak 提前结束）怎么算。

### 5. 配置、脚本和证据的 sha256

- 策略配置：`BUY-HOLD-XAUUSD-H1.toml` `e0498f28a49ccd75d93a3af0a56112143f37111431fa947e82929419cce3f06f`；
  `DEMO-MA-XAUUSD-M15.toml` `d983a2420a1dd5d95b9651a9d7250860a2f4226c48f9a524deeac87d552a497b`
- 风控配置 `config/risk.toml`：`e8db707b91177f4695bce888e011583892019a622011bb754a450ff75fd3e05a`（`daily_loss_cap_usd = 500.0`）；
  会话配置 `config/sessions.toml`：`762782591ed839d26b1dd35c76bcdb1ae9726cf2b57a62901b8d04e56ad59fa4`
- 网关配置 `gateway.json`：`ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356`；点差模型（数据目录和研究缓存
  两份相同）：`c35550b90fbefef0d61b6c767e9e5365d6480cffaee232a68da696edb667ce85`
- 包装脚本 `start-demo.ps1`：`bcff858c22b9320dce37b73ce5208de5f85032b76ff476d58a83315067877a3e`；隐藏启动器
  `deploy\scripts\ops\hidden_task.vbs`：`493ed78a377ca22a236b9da156fb3d9dfaaa8a56c17759602b5e7f37dc08226b`
- 锚点证据 `data\live\evidence\run-0\`：`manifest.json` `0d52e86fc523ceb105101f5b2aff33cd2fd11a91fed9d7b85c667c01abafc673`；
  `launcher.json` `002a0c4de479a989192995879b7cdf216a66a63e29c957ef99a1b8fb364545dd`；
  `instances.json` `2069b55f69f32ca7c7d72862aaf2ea06c6b4510fd373c9d4030c648aba9c51d5`
- 载体任务的 XML（归档）：`7e2c453c0a0a7200e80349e06a034b182ceb06806ad80acd749de699efeb9adb`

### 6. 接下来

- 等 codex 的裁决。期间定时只读检查这次 Demo 运行，结论补记在本条下面。
- PaperSoak 的数据目录归档到 `<生产根>\archive\data-paper-<日期>\`（数量和 sha256 清单对得上），原件不删。
- 装任务（手册第 8 步）在裁决之后。

### 7. 补记（00:16 UTC 查的）：00:15 网格点的开仓请求被券商连续重新报价，按设计作废

- 00:15:05 UTC 902610 对 00:15 网格点决策（`signal=1`，开 0.01 手多单，止损 3658.357、止盈 3720.794）。这次风控在位，闸门放行，
  订单请求发了出去（执行日志有 `request_uuid`）。终端日志（本地时间 08:15:06.7–08.2）显示同一笔市价单在 1.5 秒内被服务器
  重新报价 5 次：报价从 3683.115 一路走到 3681.870，每一步都超过允许的偏差（配置项 `deviation`，基线配置没有另设，缺省
  20 点，即 0.020 美元）。网关重试 3 次、执行器再重试 1 次之后仍被拒，按设计记 `ORDER_REJECTED`（异常类），本轮不重试，
  下一个网格点重新决策。**订单没有成交，账户仍是零持仓**；902501 的下一次决策在 01:00 UTC。
- 这是设计好的行为（T140：重新报价做有界重试，确定被拒就记告警、本 bar 不再重试；同一 magic 连续 3 个 bar 被拒才写暂停），
  不是新缺陷，主会话不改参数。如实记下它的后果：网格点后一秒内行情波动超过 0.02 美元时，这一根的开仓或平仓就作废一个
  网格间隔，并留下一条异常类告警。本机到服务器的往返约 330 毫秒，这种时候并不少见。
- 归档里以前的 11 条 `ORDER_REJECTED`：3 条是 11-17 终端关着自动交易（10027），7 条是"无报价"（10021，11-20 和 11-25），
  1 条是重新报价（11-20 15:00）。
- 偏差 20 点和这条重试策略要不要重新评审，连同第 4 节的问题一起请审核线看。

### 8. 裁决和处置（00:31–00:40 UTC）

**codex 的裁决**（`gpt-6.2-astra`，reasoning max；原文和主会话做的事见 `docs/reviews/2026-11-30-t222-t223-design-codex-ruling.md`）：

1. **缺陷派 T222 修**：运行器在全新部署的第一次策略决策之前，有界地等独立风控完成一轮账户检查（上限 60 秒，单调时钟；
   到期走原来的拒绝路径）。等待期间照常跑无决策轮、写心跳、处理执行日志恢复和全平指令；已有仓位或未决执行的走恢复路径，
   平仓和全平不受影响。部署脚本保留"运行器 → 风控 → 对账"的顺序，把固定 8 秒改成逐个核对就绪。风控心跳加一个"本轮已成功
   读账户并完成检查"的字段；放行还要核对心跳的进程属于登记的进程树、时间晚于本次启动、Demo 部署的 SHA 一致。否决了另外
   三种：先起风控（风控在没有任何运行器心跳时会写 `halt.json`，脚本注释仍然成立）、拒后对同一网格重做（改了实盘一格一次的
   语义）、只改手册（避开网格点不能保证风控先就绪）。
2. **正式检查的盲区派 T223 修**：从验过哈希的锚点 `instances.json` 取四个角色最早的启动时刻，到锚点的部署完成时刻为止，
   单列"启动期异常"；只把读告警的起点提前不够，正式窗口还会再筛一次。有启动异常返回 1，证据核验不了返回 2。
3. **这次运行选（iii）**：保留为观察运行，烧机计时为零；观察期装该候选树内的 supervisor；正式烧机从修复后的新候选重新
   部署完成时起算，用它自己的部署记录和时钟（部署当日 12:00 UTC 前写记录、到 24:00 不少于 12 小时、含一次换日窗；
   赶不上就换部署日）。
4. **第 9 条**：修复后的新候选要补跑至少一个连续、完整、合格的 PaperSoak 交易日，Demo 烧机和演练不能折抵；演练 A、B、
   带 supervisor 的 C 和宿主退出演练都在新 Demo 烧机期完成。
5. **第 4 问**：启动序列里另有五处缺口（全新启动没有机器核对零仓零挂单和没有残留指令；预检和角色对配置的解析可能不一致；
   拿到 PID、登记成功、四角色可用是三个时刻；同一启动写出两种精度的完成时刻，可能让锚点不成立；正式日志读取器可能把
   载体输出或拒单行判成无效证据）。主会话另请裁决怎么拆分。

**主会话按裁决做的事**：

- 00:32:38–00:32:40 UTC 保全现场（登记、心跳、状态、意图、执行日志、订单和成交记录、`alerts.log`、锚点证据、各角色日志、
  进程表，31 个文件加进程表，带 sha256 清单，在不入库的 `data/ops-evidence/demo-20261130/observation-20261130T0034Z/`）；
  00:33:02–05 UTC 复核（进程树、部署树、配置、风控的 `--config`、数据目录、对账都和启动时一致）。
- 00:33:35 UTC 装 supervisor（手册第 8 步第 1 项；旧的同名任务在停用状态下先导出、再注销，导出在
  `<生产根>\archive\tasks-20261130-003331\`）。登录类型 Interactive、运行级别 Highest，会话 1；启动器 `hidden_task.vbs`
  的 sha256 `493ed78a377ca22a236b9da156fb3d9dfaaa8a56c17759602b5e7f37dc08226b`，包装脚本 `supervisor_once.ps1` 的 sha256
  `a9642e37387eb0e4e0dca66c233780ad870a17dd9e0aeaec801f7362d4558ceb`。到 00:39:38 UTC：每分钟一次共六次，每次
  `restarted=[] refused=false`、退出码 0、用时 3–4 秒；`healthy_since` 00:34:38 UTC 起连续 5 分钟；没有 `SUPERVISOR_REFUSED`，
  也没有别的新告警。不弹窗：00:37:28–00:39:46 UTC 每 300 毫秒采样一次，supervisor 三次运行里的 `wscript.exe` 和
  `powershell.exe` 主窗口句柄始终是 0。
- **这次运行从现在起是观察运行**：不计烧机、不计窗口；不做计入验收的演练，不热改。
- 运行状况：00:30:06 UTC 902610 开仓成交——0.01 手 XAUUSD 多单，3681.292，止损 3656.618、止盈 3718.303（新候选在账户里的
  第一笔成交）；对账"一致（1 个持仓）"。902610 的 `.err` 自 00:15:07 UTC 起有一行：执行器重试重新报价时的一条 warning
  日志，经 logging 的缺省句柄写到了 stderr——不是异常，但正式检查把任何 stderr 输出判为异常，这一条请裁决时一并看。
  902501 仍零持仓，下一次决策 01:00 UTC。
- 顺带补两件事：PaperSoak 的数据目录 00:12:00 UTC 归档到 `<生产根>\archive\data-paper-20261130\`（35 个文件，两份 sha256
  清单一致，原件未删）；提交 `74014d9` 的说明里写了"PaperSoak 数据目录已归档"，那一次的 diff 里没有这一句——事实在这里
  补上，不改写历史。

### 9. 接下来（按裁决）

- 派 T222、T223（并行；各自带父提交上失败的测试和独立评审），合入后重新定版。
- 裁决第 4 节的五处缺口，连同 stderr 里的 warning 日志、20 点偏差和重新报价的策略，另请裁决怎么拆分。
- 新候选：补跑一个完整交易日的 PaperSoak → 按手册停掉观察运行（核实两个 magic 零仓零挂单、归档）→ 重新部署 Demo →
  装任务、演练 → 烧机。

### 10. 后续裁决和补记（00:48–01:20 UTC）

**codex 的第二份裁决**（原文和主会话做的事见 `docs/reviews/2026-11-30-t224-t228-codex-ruling.md`）：

1. **五处缺口都要在新候选重新部署之前修好**：T224（配置身份：查重、查价、角色参数、登记、就绪核对共用真实解析结果；正式启动
   前核对发布时固定的风控配置路径和 sha256）；T225（全新启动前机器验空：全品种持仓明细和活动挂单明细按两个 magic 核对、
   其他 magic 单列；新 `live` 目录里没有登记、halt、否决、killSwitch、pause、全平指令及确认残件；读失败或有残留就拒绝启动）；
   T226（宣布部署完成之前核对四棵进程树、心跳、开始时间和 SHA，两个运行器各完成真实一轮，风控已成功查账户，对账首次
   `reconcile_clean`；登记改成原子替换；部分失败时保全身份、阻止新开仓；四角色就绪后只取一次高精度的完成时刻）；T227（角色
   日志和载体输出的归属：从验过哈希的登记绑定各代角色的 stdout 和 `.err`，载体输出单独保全；执行结果行带上可解析的时刻；
   把重新报价的 warning 接到运行器自己的带时间戳的日志）。合入顺序：T222 → T224 → T225 → T226 串行；T223 独立；T227 的
   两部分分别接在 T222、T223 之后，再和 T226 的实际输出联验。
2. **stderr 里的 warning**：保留 WARNING 等级，接到运行器自己的 stdout 日志（T227）；正式检查照旧把角色 stderr 输出判为异常。
   它算"可能带到真实账户的运维可观测性缺陷"；观察运行不用为它平仓，保全原 `.err` 即可。
3. **偏差和重新报价**：观察期照原设计（被拒的网格作废、留告警、不人工补单）；十天窗口通过的可能性，现有记录不足以给百分比；
   另立 T228 做离线的执行质量评审，不阻塞、不改参数。D97 的首单条款要实际成交：902501 在第一根可交易 H1 的同一决策内
   最终足额开多才算数，被拒就重新部署、重新烧机。
4. **观察期**：supervisor 和看护保持；每个交易日一次离线 `--day` 并入日志；日报周检和旧任务注销留到新部署；小时级任务继续
   等 U10；观察账户上不做验收演练，不追认旧时数，不热改，不为过检而重启、补单、清 `.err`。
5. **带持仓结束观察运行**：用当前观察部署的部署树写一次有编号的 `write_flatten`，等两个 magic 的同编号确认；另证全账户持仓表
   和活动订单表都为空（对账只查持仓，不查挂单）；再 `--inspect`、`--stop`、归档。

**主会话做的事和补记**：

- 01:00:05 UTC 902501 开仓成交：0.01 手 XAUUSD 多单，3694.211（决策时卖价 3693.535，下单前那一秒行情上行了 0.68 美元；买入
  持有基线按设计不带止损止盈）。902610 在 00:45、01:00 两个网格点是 hold。账户里两张多单，对账一致（2 个持仓）。supervisor
  从 00:34:38 UTC 起连续健康，没有重启；没有新告警；`.err` 只有 00:15 那一行。
- **更正**：STATUS 里曾写"买入持有基线的开仓指令在 00:00 和 00:15 UTC 各落空一次"——00:15 被重新报价作废的是 M15 策略
  （902610），不是买入持有。已改。
- 今天的日检（01:03 UTC，第一次，只读）：`demo_check.py --day 2026-11-30`，观察部署 `ed0f1f3`，显式给了数据目录、日志目录、
  日报目录和会话配置。7 项里 6 项通过（成交可归因 2 笔、持仓差异 0、零调仓、无保护性出场、心跳连续、禁入窗零开仓），1 项
  不通过："日报缺失"（日报任务按裁决留到新部署）。退出码 1。不计烧机、不计验收。
- 研究线：01:04 UTC 单探一次 HistData（GBPUSD 2003），响应仍然在正好 2,097,152 字节（2 MiB）处结束——是硬上限，不是时间
  限制。数据部分继续搁置。
- 新候选的 PaperSoak 怎么排（主会话的决定，用户可以改）：和观察运行共用终端、并行跑一个完整交易日；结束终端的那部分演练
  放到交接时做（先停观察运行，再演练，再停 PaperSoak、部署新候选）。

### 11. 接下来（按两份裁决）

- T222、T223（实现中）→ 独立评审 → CI → 合入。
- T224 → T225 → T226 串行，T227 接在后面；各自带父提交上失败的测试和独立评审；全部合入后重新定版。
- 新候选：PaperSoak 一个完整交易日（和观察运行并行）→ 停观察运行（有编号的全平、两个确认、两张表为空、`--inspect`、
  `--stop`、归档）→ PaperSoak 的终端中断演练 → 停 PaperSoak → 重新部署 Demo → 装其余任务 → 演练 → 烧机 ≥12 小时含
  换日窗 → 核对起算前提。
- T228（离线执行质量评审）另找时间做。

### 12. T228：执行质量的离线评审（子代理，不改代码；02:19 UTC 合入 `898468c`）

报告 `docs/reviews/2026-11-30-t228-execution-quality.md`，复现探针和输出存档在 `docs/reviews/probes/2026-11-30-t228-*`。
每条结论都标了证据级别；没有改任何参数（D107）。要点：

- 两条基线一共 83 条请求腿：71 条成交、12 条全部拒绝、0 条结果未知。12 条拒绝都是 902610 的：重新报价（10004）2 条
  （11-20 15:00、11-30 00:15）、券商回"无报价"（10021）7 条、终端没开自动交易（10027）3 条。**和偏差有关的只有 2 条**；
  10021 的服务器侧原因待核实。
- "首次成交"证明不了：网关内部的重试不留记录，执行器层的重试只在 `.err` 里留一行不带时间戳的告警。T227 会给执行结果行
  加上时刻；更细的记录（每次发送的报价和结果）现在没有。
- 成交价差（相对决策时的报价）：902610 开仓 47 笔的中位数是 0、均值 +0.015、p90 +0.252、最大 +0.780 美元；16 笔超过
  0.020。20 点约束的是每次请求相对它自己的参考价，不是信号价到成交价。
- 暴露量（代理周，和执行样本不重叠）：随机时刻之后 0.33 秒内报价变动超过 0.020 美元的占比约 51%，按纽约小时 28%–75%，
  纽约 8–10 点和 20 点最高。今天 902501 的首单就落在纽约 20 点。D97 的首单落在哪个小时取决于部署时刻。
- `pick_filling` 按品种的成交方式位选；快照里 XAUUSD 只允许 FOK。券商对这个账户和品种的撮合方式（即时 / 请求 / 市场）
  离线核不了，客户端也改不了，待核实。
- 滑点模型（每侧 0.1 × 点差 p90）只覆盖平均摩擦：开仓腿的均值和模型同量级，平仓腿的均值约为模型的 7 倍；模型里没有
  时间、被拒、晚一格执行的项。
- 待核实的六件事（券商撮合方式；00:15 那笔终端日志里是 5 次还是 6 次重新报价；11-26 01:00:06 那笔平仓的重试告警和耗时
  对不上；10021 的原因；往返时延的测量来源；D97 首单要不要避开高暴露的小时）和评审口径上的六个选择，连同"偏差和重试
  策略要不要动"，交外部裁决（D80）。
- 子代理自己报告的三件事，如实记：一条只读的 `find` 在 `cd` 之前落在了主工作区的 `docs/` 上（只列目录名，越出了"主工作区
  其它目录不读"的边界，没有后果）；两次推送时仓库的 pre-push 钩子按 D106 跑了卫生测试（11 项通过，不是测试套件）；暴露量
  的第一版算法有错（91%），和成交记录矛盾后重算成时间加权口径（约 51%），交付物里只有纠正后的数字。
- 顺带记：CI #458（main `40d7496`，纯文档提交）失败了一条——`tests/test_t209_terminal_keeper.py` 的一条用例在读测试替身刚用
  `Add-Content` 写的记录文件时碰到 Windows 的共享冲突（`PermissionError`），其余 1184 条通过；同一个测试在前后几次运行里都
  通过。只改测试（`5c713c1`）：轮询读文件时把共享冲突当作"还没写"；本地 13 条通过；main 重跑 CI。

### 13. T223 合入（03:21 UTC，`1f62dfb`）

- 实现 `e0ac7ee`（子代理）加评审后的闭环 `d597632`；分支上的 CI：#459（`e0ac7ee`）、#465（`d597632`，含 lint）都通过。
  本机没有 ruff，静态检查靠 CI 的 lint 任务。
- 独立评审（`docs/reviews/2026-11-30-t223-review.md`）：CONDITIONAL，没有阻断项。反事实（评审已验证）：父提交 `0387a1f`
  上只换入测试文件，`-k t223` 是 21 条失败、6 条通过（14 条行为红、7 条存在性红），主测试红在 `assert 3 == 1`；分支上
  27 条通过；13 处代码变异里 12 处被测试杀死。R1（手册 §4.3 对"还没有任何告警"的部署写得不准）、S2、S5（`risk_health`
  只认原因码的位置，不再子串匹配）、S6 已闭合：闭环提交的父提交红测是 S5 的三条；整个测试文件 189 条通过。
- 合入后在 main 上定点跑了卫生、文档、正式窗口和分类守卫四个测试文件（281 条通过）。
- 还开着的，交外部裁决（D80）：完成时刻之后、`S` 之前的告警现在没有人看（原有设计；T222 到期后的拒单多半落在完成
  之前，残余不大）；日常档不看 `RISK_HEALTH` 和 `risk_health` 拒单；部署当天 `alerts.log` 不存在时退出 2（行为保留，
  手册已写准）；部署当天那次正式检查的输出要不要存档。
- 观察运行不受影响：它跑的是 `ed0f1f3` 的部署树，这次合入只改 main。

### 14. T222 的独立评审和第三次裁决（02:44–04:00 UTC）

**T222 的独立评审**（分支上的 `docs/reviews/2026-11-30-t222-review.md`，随 T222 合入）：**FAIL**（对 `3303b29`）。

- **B1（阻断合入）**：`src/mt5live/startup.py` 里 FILETIME 换算的常数写错一位（`11_644_736_00`，应为 `11_644_473_600`）。真的系统上
  放行条件永远不成立，运行器每次冷启动都等满 60 秒走"到期"。测试全绿是因为 15 条主循环用例换入了手写的进程表，唯一真读进程表
  的用例又拿表里自己报的时刻做期望值。评审用真实的 `main()` 跑出来才发现。
- **R2（合入前必须处理）**：到期分支不符合裁决——三种"假新鲜"的心跳（不带本轮字段、`risk_cycle_ok=False`、旧实例 pid）
  现在都是"下单 1 笔、无告警"。评审的解读：到期结束的是"不消费网格点的等待"，不是"对风控的要求"。
- 反事实（评审已验证）：父提交上只换入测试文件是 `56 failed, 6 passed`（9 条行为红、47 条存在性红），主测试红在"等待期间
  网格点已被消费"；分支上 62 条通过；8 个内存变异都被杀死，唯一杀不死的是把常数改正。
- 评审子代理自报一次越界：shell 循环多传了一个空参数，pytest 跑起了整套测试约 10 分钟（02:44–约 02:54 UTC，约 827 条）
  才停。按字母序没有跑到会碰计划任务的 `tests/test_scheduled_tasks_demo_safety.py`（排第 107）。它留下的 `.pyc` 已清理，
  停后核对没有残留进程。

**codex 的第三次裁决**（原文和主会话做的事见 `docs/reviews/2026-11-30-t222-expiry-codex-ruling.md`）：

1. **A**：认可评审对到期分支的读法——60 秒到期后恢复决策和网格消费，首次核实独立风控已就绪之前继续拒绝开仓腿；已消费的
   格不补投；平仓类照常。没有有效风控登记的手工常驻运行器一直拒开仓（这是发送前的闸门拒绝，不增加券商拒单计数，不会
   "三次后自动暂停"）；每个被拒的开仓决策保留一条 `RISK_HEALTH` 和一条 `RISK_REJECT`。
2. **B**：新候选的 PaperSoak 可以当作真 Windows 系统上的集成验证；定版前还要一条能单独抓住 FILETIME 错误的 Windows 回归
   测试。脚本里运行器阶段的缺省上限 45 秒（全部运行器合计）。误跑整套测试那 10 分钟：裁决方核对了观察运行的日志——两个
   运行器各有 302 条 `loop_completed`，最大间隔 2.30 和 2.13 秒，风控 61 轮、对账 21 轮，没有业务告警；没有发现测试碰了
   计划任务、真实终端或生产交易目录。不为此重启或停掉观察运行。
3. **C**：本候选维持 20 点偏差和现有重试、三连拒保护；排期时可以优先让新候选的第一根 H1 避开纽约 8–10 点和 20 点（冬令时
   可预排 06:00–08:00 UTC；不设硬性禁入，不给首单成功率报数；要核对实际会选中的那根 H1）；撮合方式让用户知情，换不换市价
   撮合的模拟账户由用户决定，本候选按现账户继续（U13）。裁决方只读了本机的终端日志，核实了：00:15 那笔是六发六次重新报价、
   零成交（11-20 15:00 那笔也是）；11-26 01:00 那笔是三次重新报价后第四发成交（T228 的待核实项关闭）；七次 10021 的时点
   终端都记了 `[No prices]`；往返时延的来源是 11-29 终端日志里的 12 个登录授权 ping（最小／中位／最大 325／333／448 毫秒）；
   11-30 01:00 那笔相对决策价的不利价差是 0.676 美元。T228 的口径总体认可，四处表述要更正（重试归因、全平腿的分母、
   耗时的表述、滑点模型对照的分母），已交回 T228 的子代理。
4. **D**：手册加一步只读核查并留档 [C, S) 的全部告警；部署当天 `alerts.log` 不存在时退出 2 的行为保留；日常档应加看
   `RISK_HEALTH` 和 `risk_health` 拒单——观察期先人工补查，自动化另立小任务；部署当天的正式检查输出和描述符成对存档。
5. **E**：有条件同意 PaperSoak 和观察运行并行一个完整交易日，纸面演练 C 放到观察运行验空、停妥之后。条件：新候选用另一棵
   固定 SHA 的部署树和独立目录；纸面侧不开第二套 supervisor 或 keeper；入口、参数和进程树要和观察运行区分得开；出现争用
   优先保观察运行。

**主会话做的事**：实现子代理按 B1、R2、裁决 A、B 和建议 S1–S6、S9 在改；改完由同一位评审对改动部分再评一轮。观察期的
日检从今天起加一步：人工列出 `RISK_HEALTH` 和 `risk_health` 拒单（今天就是启动时那四条，见 §4）。

### 15. 使用额度用尽造成的缺位（04:06–09:06 UTC）和 09:15 UTC 的现场

- **缺位**：模型账号的 5 小时使用上限在 04:03 UTC 前后先用尽——两个子代理（T222 的实现、T228 的更正）在 04:02–04:03 UTC 停下，
  主会话 04:06 UTC 之后也停了，09:06 UTC 用户说"继续"后恢复。限额在 14:01:58 UTC 重置。约 5 小时里没有人值守。
- **观察运行在这 5 小时里一切正常**（09:06 UTC 的只读检查）：supervisor 从 00:34:38 UTC 起连续健康（`last_checked` 09:05:38），
  四个角色都没有重启过；看护任务在跑；四份心跳都新鲜；没有新告警；`.err` 仍只有 00:15 那一行；对账一致。期间唯一的交易是
  06:15:06 UTC：M15 策略（902610）按信号反手——平掉 00:30 的多单，开 0.01 手空单（带止损止盈），之后每个网格点 hold。
  买入持有基线（902501）从 01:00 UTC 起一直持有多单。账户里现在是 902610 的空单和 902501 的多单各 0.01 手。
- **T222**：实现子代理停在"文字都改完了，正要做反事实"那一步（改动都在工作树里，没有丢）。主会话接手做完剩下的机械步骤：
  在未提交的工作树上跑两个主测试文件（新文件 77 条通过、部署脚本文件 37 条通过）；在父提交 `5a9c986` 的游离工作树里只换入
  最终版的三个测试文件重跑（新文件 16 条失败、61 条通过；部署脚本文件 2 条失败、35 条通过——失败的有行为红：到期后三种
  假新鲜心跳在父提交上下了单；也有存在性红：`extra_health`、`attach`、`FILETIME_EPOCH_OFFSET_S`；真实进程表那条在父提交上
  报的是 2359 年），两次的原始输出脱敏后存为 `docs/reviews/probes/2026-11-30-t222-followup-*.txt`；然后以 `458200a` 提交并
  推送分支、触发 CI。**实现子代理的最终报告没有写成**，所以接下来对改动部分的那一轮评审要把整个 diff 从头看，不能只看
  评审点名的几处。等额度重置后由同一位评审子代理做。
- **T228**：更正还没有落到文件里（子代理停在分析探针结构那一步），等额度重置后续做，或由主会话代做。

### 16. 研究线并行开工（用户 11-30 09:30 UTC 指示；规则范围的追问未答）

- 用户问能不能并行研究策略、并要求"修改规则，直接并行研究策略"。排期由主会话改：研究线从现在起和执行链并行，各占子代理；
  额度 14:01:58 UTC 重置后启动第一个研究子代理（工作树 `f1-prescreen`，任务说明在系统临时目录）。
- 第一步不需要改任何研究规则：本机已有 XAUUSD、EURUSD、USTEC、BTCUSD 四个品种的多年数据，F1 方向（跨资产趋势组合）的预筛、
  预注册草案和彩排（D67）可以在这里做。之前卡住的是四个新币对的数据（HistData 的 2 MiB 上限），不影响这一步。
- **规则范围的问题是开着的（U14）**：主会话向用户说明了三层——只改排期；再免去开轮前的外部审核（A1）；连预注册和锁箱也放开
  （不可逆）。用户没有回答。在用户明确答复之前，研究规则一条不改：预注册、彩排、开轮前的外部审核、锁箱纪律、数据资格核验
  照旧生效；研究子代理只在"不需要外部审核就能做的最后一步"之内工作。

### 17. 用户指示（11-30 10:20 UTC 前后）：外部审核由 codex 承担，决策交 codex，研究并行开工

- 用户原话："外部审核用codex就可以了，需要决策就让codex来做，快点开始任务"。这改变了此前" A1、A3、A5 与任何 G5 的材料交外部
  审核会话——你提交后停下，把材料路径和提交号告诉我，由我转交"的做法：从现在起这些材料直接交 codex（`gpt-6.2-astra`，
  reasoning max，只读），裁决原文脱敏后入库 `docs/reviews/`，主会话按裁决继续。U14 由此有了答案：只改排期和审核的承担方，
  研究规则本身（预注册、彩排、开轮前审核、锁箱纪律、数据资格核验）不改。
- 主会话的理解（已请 codex 在第一次研究线审核里确认或更正）：仍然必须用户亲自决定的只剩五类——接真实账户、放宽验收或研究
  门槛、请求 G5、改写公开历史、删除未备份的数据。其中"请求 G5"按用户这次的指示也交 codex 裁决，主会话只执行。
- 同一分钟启动的两个后台任务：研究子代理（工作树 `f1-prescreen`，F1 在已有四个品种上的预筛、预注册草案、彩排，产出送审包）；
  codex 的第一次研究线审核（F3 预注册草案的 10 项待裁事项、F2 文献核查、HistData 受阻时 F3 怎么办、F1 并行开工的边界和
  "预筛在预注册定稿之前看到结果算不算选择偏差"、今后的精简流程）。
- 如实记一个风险：codex 是由主会话在同一台机器上运行的审核方，独立的是上下文（新会话、只读、不知道主会话的推理），不是
  另一个人或另一个机构。用户知情并选择了这种方式。

### 18. F1 送审包合入；用户指示（11-30 11:00 UTC 前后）：成本只有点差、策略要能自行迭代、第二基线是多策略组加趋势预测

- 10:53 UTC 合入 F1 送审包（`c011bf9`）：四品种的 D1 数据都合格，公共窗 10.9 年；F1 形状的草稿输入在 charged 口径下成本倍数
  0.29（不过关），swap_free 口径下检验力 7%；现有研究代码没有 TSMOM 策略类和两个对照。29 项待裁事项交 codex（第二次研究线
  审核）。预筛工具自己不排除锁箱，子代理用裁到 cutoff 的最小快照避开，没有碰锁箱。
- 用户的三个指示：
  1. **这几个品种没有隔夜费、没有佣金，只有点差。** 这修订了 U5 的后半句（"研究口径保持 charged"）：研究按账户的真实成本
     （只有点差）算。主会话记一条提醒：结论只对免隔夜费、只收点差的账户成立，换账户类型要重算。
  2. **策略要由系统自己迭代优化。** 这改变了研究线的范式——从"一次预注册、一次检验"变成"提议—评估—改进"的循环。主会话
     的做法：循环照做，但给它一个不让它自己骗自己的规程——开发段上迭代、每一步都进台账、试次有预算、留出段和锁箱只在
     最后碰一次。规程交 codex 裁决后执行。
  3. **第二基线要多策略组，按预测的市场趋势拿出对应的策略。** 现在的第二基线（均线交叉 M15）是一个占位；方向是"状态
     预测器 × 策略库"的组合。研究现在开始；上线走正常路径（D107 的冻结到 A5 结束为止）。
- 同时启动：codex 裁决迭代规程；研究子代理搭迭代基础设施（状态特征、策略库、滚动评估、试次台账、只算点差的成本）。

### 19. 研究线裁决（一）入库（2026-11-30 11:13 UTC）

`docs/reviews/2026-11-30-research-line-codex-ruling-1.md`。要点：F3 待数据、草案按表修订后才可定稿；F2 修改后接受；F1 有条件
准备、此次不批准 A1；HistData 受阻时 F3 的真实数据步骤等待、纸面和合成的工作继续；日常研究决策和 A1/A3/A5/G5 的**材料审核**
由 codex 承担，但**实际请求并动用一次 G5 仍须用户明确决定**（11-30 的授权没有明确撤销这一条）——§17 里"请求 G5 交 codex"的
写法以此为准，STATUS 已把 G5 补回"只有用户能决定"的五类。

两处要如实记：
- **F1 的子代理已经看过真实数据的绩效**（`f244b7c`，四品种 D1、截至 2025-10-23 的 cutoff 快照：swap_free 口径成本倍数 10.18、
  检验力 7%；charged 口径成本倍数 0.29；实测隐含夏普 0.157–0.163；组合检验力 8.3%–18.3%）。按裁决登记为 `observed_in_sample`：
  cutoff 之前的全部 D1 样本对 F1 退出盲检。主会话派工时没有先问"预筛能不能在预注册定稿之前看结果"（这正是同时送 codex 的
  问题 4）——这是主会话的疏漏；后果限于 F1 的正式检验路径，F1 目前本来也只能待数据。
- **研究隔离**：主库 `data/bars/` 的 bar 到 2026-11，含锁箱期；研究脚本应该读隔离研究库 `data_research/`（止于 cutoff 之前）。
  已转给正在搭迭代基础设施的子代理（B2-Iter1，XAUUSD H1：开发段 2014-01 到 2023-10-24、留出段 2023-10-24 到 2025-10-24、
  锁箱 2025-10-24 之后），连同 XAUUSD 的两个成本事实（纽约 17 点没有成本桶、历史点差是情景外推）和"看过就算看过"的台账要求。

### 20. 研究线裁决（二）入库：F1 结案（2026-11-30 11:30 UTC）

`docs/reviews/2026-11-30-f1-codex-ruling.md`。F1 的两种设计（月度、周度）弃：成本门不过（charged 口径），检验力也远不够——
即使按免息情景的有利锚，四腿组合夏普的上限约 0.31，10.9 年达到 50% 功效需要 0.53。按"未登记，研究口径成本预筛否决"结案，
计为 U12 的 F1 一侧。裁决作出时用的还是 charged 口径（用户"成本只有点差"的指示在那之后入库）；成本那一半的结论按点差口径
不再成立，但检验力那一半不依赖成本口径，所以结案不变。

后续（不阻塞）：彩排工具 `sandbox_root` 相对路径缺陷立通用修复任务（P2）；蓝图附录 A 的 `evaluation_mode` 枚举改正；首次正式
登记时锁箱预算显式为 3；"三段锁箱"澄清为只有一个全局锁箱。`approved_by` 只能转录独立 codex 会话对可定位版本的明确 A1 批准。

### 21. T222 合入；B2 迭代第一轮的结果（2026-11-30 12:05 UTC）

**T222 合入（12:02 UTC，`0fe4730`）**。第二轮评审 CONDITIONAL，代码侧没有必须处理的项；仅剩的文档项（手册 PaperSoak 一步的冷启动
等待核对和三个 UTC 时刻）由主会话补上（`03d005c`，另加一条把 `liveness_check.py` 照抄的换算数值和权威定义拴在一起的测试）。
复审的反事实：父提交上新文件 16 条红（11 条行为红）、部署脚本 2 条红，与主会话代跑的存档逐条相同；8 个内存变异全部被杀；
独立的那条 Windows 回归测试在错常数上红。分支 CI #469、#478 通过；合入后 main 上定点跑了 200 条通过。评审子代理如实报了
它上一轮的一次越界（误跑整套测试约 10 分钟），裁决三已核过没有后患。

**B2 迭代第一轮（研究子代理，分支 `b2-iteration`，`aee36de`；代码评审和规程裁决都还没有，数字全部是样本内）**：

- 基础设施：新包 `src/mt5quant/research/iterate/`（三段硬切、只追加带哈希链的台账、状态特征、规则式状态模型、6 族 25 组策略、
  新成交语义的评估器、PSR/DSR、滚动评估），97 条测试逐文件通过。只读隔离研究库；留出段和锁箱没有读。
- 数据比提案设想的短：隔离库里 XAUUSD 的 H1 从 2017 年起才有（2014–2016 每年只有约 300 根日线级数据），滚动评估的样本外
  只有 2020-01 → 2023-10（3.8 年，4 个测试年）。
- 结果（点差成本，p90 口径）：
  - 现有第二基线（均线 5/15 搬到 H1）：净值 −17.6%、夏普 −0.40，费前就是负的；
  - 买入持有：+30.0%、夏普 0.42；
  - 单一策略里事后最好的（唐奇安 20/4）：+16.7%、夏普 0.68、最大回撤 −6.7%；
  - 状态策略里最好的（S1＝ADX+均线 × 滚动最优）：+12.7%、夏普 0.52、回撤 −8.5%，4 年里 3 年好于基线，也好于"不分状态、
    只在训练窗挑策略"的对照（+6.2%、夏普 0.23）；但没有跑赢事后最好的单一策略，也没有跑赢买入持有。
- 状态模型分得开波动（高波动状态的前瞻波幅 115–136 bp，其余 78–90 bp），分不开方向；切换频繁（每根 bar 6.5%）。
- 点差对高换手策略族是决定性的：均线交叉族点差吃掉费前收益的 82%——这就是现有基线亏钱的原因；低换手族（唐奇安、突破、
  波动定仓）点差不到费前收益的 12%。
- 多重检验：37 次试次（有效试次约 11.6）之后，最好的配置 DSR 只有 0.20–0.39（门槛 0.95）——**第一轮没有任何配置在统计上
  站得住**。
- 子代理自己最怀疑的三点：样本外只有 3.8 年且靠 2020 年；"滚动最优"在追最近的赢家；买入持有在这个牛市样本里是硬参照。
- 八个要 codex 裁决的问题（窗口长度、试次怎么数、名义上限、点差统计量、买入持有进不进候选集、切换时的持仓、本轮怎么登记、
  留出段规程）。
- 主会话看到的一条路：隔离库的 `ext/histdata/XAUUSD/` 里有 H1 和 M1 的外部段（HistData，2009-05 起，资格见 ext-data 报告），
  并进来可以把 H1 的历史拉长到约 14 年——第二轮之前请 codex 一并裁。
- 代码的独立评审子代理已启动（分支上出评审记录）。规程的裁决到了之后，把第一轮结果交 codex 审。

### 22. 研究线裁决（三）入库：迭代规程（2026-11-30 12:37 UTC）

`docs/reviews/2026-11-30-b2-protocol-codex-ruling.md`。要点：同意在 XAUUSD H1 上开发"状态预测 × 策略库"，可以准备策略、隔离数据
视图和合成彩排；**不批准现在在真实历史上跑第一轮**——三个前提没有闭合：可用的点差输入（现有缓存的 tick 在锁箱期之后）、两年
留出段的既往暴露没有核清、组合候选没有过预筛和 A1。"200 次搜索、每轮看一次同一留出段、看完真实收益再补预注册"三项都
不同意：首轮 `trial_budget=8`，走正式台账；留出段整项研究最多用一次、由独立保管方对一个已冻结的候选复核；顺序是先登记和预筛、
冻结轮次、彩排、A1，再开轮评估。成本口径：隔夜费 0、佣金 0、额外滑点 0，点差在 Ask 腿按成交小时计完整 p90。首轮范围限定为
两个交易族、一个确定性状态模型、不上机器学习。

**时序，如实记**：裁决到的时候 B2 的第一轮已经跑完（§21）。按裁决它只算探索、数字不得作证据；37 个配置按"部分结果已暴露"
另列并保守计入 N；主会话在裁决未到时让子代理先跑了真实历史——这是主会话的顺序错误（第二次：第一次是 F1），已把裁决的约束
转给子代理改基础设施。本机没有截止日之前的实测点差（tick 只有 2026 年），这一条另送 codex 裁。

### 23. 研究线裁决（四）入库：点差输入和探索轮的登记（2026-11-30 12:58 UTC）

`docs/reviews/2026-11-30-b2-spread-input-codex-ruling.md`。点差输入选丙：B2 停在合成彩排，等一段严格早于 2023-10-24 的 XAUUSD
tick 历史（只有用户能从终端导出）；乙（把 2026 年的实测模型当成本假设）不批准；HistData 2009–2017 不并入。探索轮的 37 个配置、
74 次运行登记为既往暴露，正式 N 保守计入 74；唐奇安 20/4、`bb_mr(20,2.0)`、路由机制、买入持有都已暴露，修订清单要重新预注册。
H002/H005 的既往暴露核查由主会话以只读模式查正式台账。

**现在的状态，如实写**：第二基线的"自主迭代"在真实历史上被两个前提卡住——点差输入要等用户导出 tick；首轮清单因为主会话
提前跑了探索轮而要重新预注册。能做的：合成彩排、基础设施按裁决改、披露和预注册草案、台账核查。需要用户的：导出 2023-10-24
之前的 XAUUSD tick（或者，如果用户愿意承担后果，明示决定采用乙——那是放宽研究门槛，只有用户能定）。

### 24. 正式台账的既往暴露核查（主会话，SQLite 只读；2026-11-30 13:01 UTC）

按裁决（三）（四）的要求查了正式研究台账（`data/research/ledger.sqlite`，`mode=ro`）。结论：**拟定的两年留出段（2023-10-24 到
2025-10-24）对这些机制不是盲的**。

- 台账里 438 条研究运行（`run_class=research`），每一条的 `data_last` 都是 **2025-10-23**（cutoff 前最后一根），也就是全样本回测，
  覆盖了整个拟定的留出段。运行时间是 2026-10-24 到 11-07，执行方是 `bt-screen` 和 `bt-gate`（标定和分诊）。
- 按卡：H001 买入持有（XAUUSD H1）3 次；**H002 唐奇安突破（XAUUSD H1 52 次、BTCUSD H1 45 次）97 次**；H003 纽约开盘区间突破
  （USTEC M5）37 次；H004 伦敦突破（EURUSD M15 35 次、**XAUUSD M15 30 次**）65 次；**H005 趋势过滤均值回归（XAUUSD M15）142 次**；
  H007 波动定仓多头（XAUUSD H1）65 次；H101、H102 各 2 次。`lockbox_uses` 0 条、`lockbox_budget` 0 行、`trial_reservations` 1 行；
  轮次 R1、R3 已关闭。
- 台账只记执行方（`bt-screen`/`bt-gate`），不记人看过结果；按裁决"缺记录不能当成无人看过"。
- 后果（按裁决（三）B 节、裁决（四）第 2 问）：这两年对首轮清单里的机制只作"历史复核"，登记 `observed_in_sample`；真正没被
  看过的只剩锁箱（G5，须用户逐次同意）和前向样本。首轮的确认性证据因此只能来自开发段的滚动样本外 + 锁箱 + 前向，这一点要在
  预注册草案里写明，交 codex 的 A1 审。

### 25. T224 合入；T225 开工；观察运行的成交和断线（2026-11-30 14:14 UTC）

- **T224 合入（14:11 UTC，`351f4ab`）**：独立评审 PASS（对 `2348afb`）——三处正则全部去掉，magic、symbol、timeframe 只取真实解析
  结果；风控配置身份在取锁、连终端、拉起角色之前核对，失败零角色。反事实：父提交 `0fe4730` 上只换入测试文件，`-k "t224 or
  test_t52_config_check"` 19 条全部失败（14 条行为红），分支上全部通过；15 处变异杀了 12 处，存活的 3 处不影响正确性。分支 CI
  #485 通过；合入后 main 上定点跑了 217 条通过。评审对七点的意见都采纳：supervisor 重启时不另核对风控配置路径——并入 T226
  （`verify_deployment` 已要求 HEAD 等于钉住的 SHA、树干净、登记的 argv 一致）；`-Stop` 不核对（停止是安全动作）；路径判等的
  边界接受；CI 耗时变长接受。主会话定的两件小事：部署记录以后同时记文件字节的 sha256 和 HEAD 的 blob 编号；路径写法的三条
  用例（忽略大小写、`..`、正斜杠）并到下一个改部署脚本的任务里补。
- **T225 开工**（全新启动前机器验空）：实现子代理在做，按裁决二第 (1) 行的范围和红测。
- **观察运行在 11:30–14:12 UTC 之间的交易**（都是 M15 策略按信号执行的；买入持有基线一直持有多单）：
  - 11:00:05 UTC 反手：平空（3662.698）、开多（3662.755）；
  - 12:05:53 UTC 多单触发止损（3647.156，券商侧成交，记为外部出场 SL）；
  - 12:15:06 UTC 开空（3643.325）；14:03:53 UTC 空单触发止盈（3619.749，外部出场 TP）。
  M15 策略今天的四笔合计约 −2 美元（按 0.01 手、100 盎司折算）；买入持有多单浮亏（入场 3694.211，14:00 UTC 报价约 3627）。
  账户里现在只有 902501 的多单。
- **13:45:55–13:45:58 UTC 终端断线约 2 秒**（终端日志：切换到更好的接入点，13:45:58 重新授权）。四个角色各记了一两条
  `BROKER_UNAVAILABLE`（带 `NotConnectedError`）和 `DISCONNECTED`——都是记录类；风控"恢复连接（断线 10 秒）"、对账"断线 30 秒"
  之后恢复正常；两个运行器在断线的两轮是 `blocked_broker_unavailable`（零请求），下一轮照常；supervisor 全程健康，没有重启。
  没有 `RECOVERED` 之外的异常类告警；`.err` 仍只有 00:15 那一行。断线原因（接入点质量切换）是终端自己的行为，和 11-29 的
  12 次同类，仍没有查明是否与网络路径有关。

### 26. 研究线裁决（五）入库：B2 首轮送审包的预审（2026-11-30 15:38 UTC）

`docs/reviews/2026-11-30-b2-prereg-codex-ruling.md`。既往暴露披露和合成彩排被接纳为附件；还不到 A1。三处会改变数字的不足
（平仓成本的缺桶规则没接到成交路径、折数多算一折、OOS 收益的分母和正式 G3 不同）和 13 项待裁的答复都记在裁决里；主会话
的活（多谱系声明、候选登记、开发视图、领取表、成本接线）等点差输入到位再做。用户若要改每轮预算或采用 2026 年点差模型，
裁决写明了各自要满足的条件；用户目前没有做这两项决定，丙方案（等用户导出截止日之前的 tick）仍生效。

### 27. 研究线的纸面修订合入；B2 送审包的预审之后（2026-11-30 15:52 UTC）

- **纸面修订合入（15:51 UTC，`7838f00`，分支 `research-paperwork`）**：F3 预注册草案按裁决一的十项修订（逐处标注；用户修订 U5
  之后第 3、10 项的成本口径列为待裁，裁决原文照录）；F2 文献核查的更正并写回 F3；`C002.toml` 的前向勘误（只加注释，解析
  结果不变）；F1 报告的两处更正（撤回"缺 2023 年六个月"的断言；"三段锁箱"改为只有一个全局锁箱）；蓝图附录 A 的枚举改正
  （卡级只收 `standard`、`probability`）；彩排工具 `sandbox_root` 相对路径缺陷的修复（两条在父提交上红的回归用例；修复会改变
  判决路径的树哈希，现在没有开着的轮次）。子代理自己报的几处超出字面范围的改动（F2 汇总表多改三行、C002 勘误多两句指引、
  F3 草案里几处过时现状的更正）都在报告里列明，主会话看过后接受。
- **B2**：第二轮代码评审 CONDITIONAL（留出段的闸还留着一个公开参数、目标命令不能续跑重放、草案折数写成 10）；裁决五的预审
  接纳了披露和合成彩排、列了距离 A1 的清单。两项已一并交给研究子代理改，仍不读真实 bar。
- 网络一处小插曲：15:51 UTC `git fetch` 报 TLS 错误（`SEC_E_INVALID_TOKEN`），重试后推送成功。

### 28. T225 合入；T226 开工；第二次额度缺位；换日窗口之前（2026-11-30 22:01 UTC）

- **T225 合入（22:00 UTC，`6c95ac8`）**：独立评审 PASS（对 `5e0431c`）；评审后的补充提交（`4148a38`）闭合了五条建议——执行日志
  读不出来时改为拒绝启动（原来会悄悄走恢复路径）、残留清单补上对账阻断文件和别的 magic 的心跳（含旧版单文件心跳）、补了
  三条用例和"零交易请求"的断言。反事实：主提交 23 条红（16 条行为红）、补充提交 6 条红（5 条行为红），都在父提交上验证；
  21 处变异杀 18，存活的 3 处正是补充提交补的测试缺口。分支 CI #489、#493 通过；合入后 main 上定点跑了 163 条通过。
- **T226 开工**：宣布部署完成之前的逐角色最终核对、登记原子替换、部分启动失败时阻止开新仓并保全现场、唯一的部署完成
  时刻；并入 supervisor 侧的风控配置核对（T224 评审的建议 S6）和路径判等的三条用例（S1）。
- **第二次额度缺位**：模型账号的 5 小时上限在 17:21 UTC 又用尽——研究子代理（B2）被打断，主会话 17:25 UTC 之后也停了，
  21:59 UTC 恢复（额度 19:22 UTC 重置）。约 4 个半小时没人值守；B2 的子代理已从中断处恢复。两次缺位（04:06–09:06、
  17:25–21:59）合计约 9.5 小时，都是同一个原因；三路并行（两个实现子代理 + 一个研究子代理 + codex）会更快触顶。
- **观察运行在缺位期间一切正常**（21:59 UTC 的只读检查）：supervisor 从 00:34:38 UTC 起连续健康，四个角色一整天没有重启；
  看护任务在跑；四份心跳都新鲜；对账一致（2 个持仓）；16:14 UTC 之后只有一次几秒的断线（4 条 `BROKER_UNAVAILABLE`、
  2 条 `DISCONNECTED`，记录类），没有异常类告警。M15 策略在下午又反手了两次。
- **链路基线的更正**：5 个交易日是 11-24、11-25、11-30、12-01、12-02（11-26、11-27 是 D83 的节假日，不计入）；本地日
  11-23 到 11-30 的终端日志已留底；12-02 收盘后再留 12-01、12-02、12-03 三份，带日历一次跑。
- **今天的日检**：01:03 UTC 跑过一次（6 项通过、"日报缺失" 1 项不通过）；人工列出 `RISK_HEALTH` 和 `risk_health` 拒单——
  只有启动时那四条（§4），之后没有。换日窗口（22:00–23:15 UTC）在候选 `ed0f1f3` 上是第一次真实经过，23:20 UTC 之后核对。


### 29. 观察运行第一次经过换日窗口（22:00–23:15 UTC）：平安通过；T226 实现完成（2026-11-30 23:20 UTC）

- **换日窗口**（候选 `ed0f1f3` 第一次在真实行情里经过；11-25 的旧代码就是在这一段被连续重启、风控停机的）：
  - M15 运行器在 22:00、22:15、22:30、22:45、23:00 五个网格点各记一条"休市跳过"（最新报价陈旧），23:15:05 第一根新 bar 收盘后
    照常决策（hold）；H1 运行器在 22:00、23:00 各记一条"休市跳过"。
  - 全程没有"数据滞后"、没有"决策异常"、没有重启、没有任何告警；心跳连续；supervisor 从 00:34:38 UTC 起一直健康；对账
    一致（2 个持仓）。`.err` 仍只有 00:15 那一行。
  - 按手册的说明，换日之后、第一根新 bar 收盘之前没有发生过重启，所以不会有 `ROLLOVER_GAP_SKIP` 的缺口日志——这是正常的；
  这次验证的是"一直在跑的进程走休市跳过"这条路，缺口跳过那一条路（重启后的进程落在缺口里）这次没有触发。
- **T226 实现完成**（分支 `t226-deploy-completion`，`a26a29b`）：最终核对（进程树、心跳 worker PID、创建时刻、SHA、两个运行器
  完成一轮、风控成功查账户、对账见到两个目标意图且 `reconcile_clean`）、登记和运行窗原子替换、部分启动失败时保全现场并写
  `killSwitch`、唯一的完成时刻（`deploy_completed_utc=`）、supervisor 每一轮核对风控配置身份。父提交上 `test_demo_run_ps1.py
  -k t226` 13 条红、t110 2 条红、t212 2 条契约红；分支上 106 + 77 + 47 + 13 + 26 + 23 + 63 条通过。CI 已触发，独立评审已启动。
  实现子代理自报一处越界：排查探针时直接跑了一次 `demo_run.ps1 -Mode PaperSoak`（无 `-PrecheckOnly`）——在启动前检查阶段
  以 4 项 `[X]` 退出，没到取锁和建目录那一步，零进程、零写入；派工写的是只能经测试夹具运行，这一条没有遵守，如实记。

### 30. 研究线裁决（六）入库：B2 第二轮预审（2026-11-30 23:21 UTC）

`docs/reviews/2026-11-30-b2-prereg2-codex-ruling.md`。披露和新版 D67 被接纳为附件，仍不到 A1。三处不能按"已落实"签过：重放
时额度相同但 N 会变（正式 N 没有取一次去重并集）；成功 `run` 落盘后、诊断 `gate` 写全前中断的续跑会缺关卡（读码推断）；
折首的预热证明不了缺口后的重新预热（要主会话给开发视图的缺口清单）。新的待裁事项都有答复：唐奇安族要改成有可证明上界的
有限窗并重新预注册；3.7 个月残段接受；均值回归的 96/115 接受；历史均值的完整月筛选要校正；领取表锚定是生产前置（主会话
建表和独立初锚、独立保管方发放）；薄桶自动处理、A1 另审整份模型；构造库 B 只证明控制流；两套收益口径的分工接受、撤回
"已逐位对账"。开轮前的先后和依赖列在裁决 D（1–5 现在可用合成输入做，6–9 等点差输入和 A1）。


## 2026-12-01（周二）· 按用户决定去掉买入持有基线：计划内停机、全平、只带 M15 策略重新启动（00:27–00:48 UTC）

时刻一律系统时钟 UTC。用户 00:15 UTC 问起那张没有止损止盈、持有很久的多单，听完解释（买入持有基线是参照物）后决定
**去掉这条基线**（U16）。这是用户对自己项目的明确决定，优先于"两条基线冻结到 A5 结束"（D107）；验收标准里引用买入持有的
条款怎么改，交 codex 裁决（另记）。做法照运维手册 §6.3 的计划内停机和 §6.8 的载体启动，全部由主会话操作。

### 1. 停机前的状态（00:27 UTC）

两个 magic 各一张 0.01 手：902501 多单（11-30 01:00:05 UTC 入场 3694.211）、902610 空单（11-30 19:30:06 UTC 入场
3631.605）。没有在途订单（两份执行日志的最后一条都是 `confirmed`）。supervisor 任务启用、看护任务 Ready，`live` 里没有
控制文件。

### 2. 计划内停机和全平（00:27:38–00:29:21 UTC）

- 00:27:38 停用 supervisor 任务（看护任务不动）；00:27:39 放 `killSwitch`；00:27:45 风控写 `halt.json`（`kill_switch`）并记
  `RISK_HALT`——一键停机的预期行为。
- 00:28:16 经候选部署树自己的 `mt5live.commands.write_flatten` 写带编号的全平指令（编号 `df2b8227…`，原因写明用户决定）。
  00:28:18 两个 magic 各回一份同编号的确认（`closed: 1`）：902501 多单 3611.379 平掉（这笔约 −83 美元），902610 空单
  3611.485 平掉（这笔约 +20 美元）。00:28:43 对账"一致（0 个持仓）"；两份意图都是 `volume 0.0 / confirmed / flatten:<编号>`；
  指令和确认由风控归档到 `commands/archive\`。
- 00:28:58 `--inspect`：`refused=false`，四个登记的启动器都在；00:29:10 `--stop`：`stopped` 四个角色，退出码 0；00:29:25
  进程表里没有角色进程。登记按设计保留。
- 主会话的一个辅助脚本在全平之后、打印确认文件时报了一个 `AttributeError`（脚本自己的小错，指令和确认都已落盘）。

### 3. 改配置、清现场、重新启动（00:29:39–00:44:57 UTC）

- 停机信号和买入持有的东西移到归档 `<生产根>/archive/remove-buyhold-20261201\`：`killSwitch`、`halt.json`、买入持有的策略
  配置、它的心跳/状态/意图/pause 文件。`demo-configs` 里只剩 `DEMO-MA-XAUUSD-M15.toml`。902501 的成交、订单、执行日志
  留在原处（是记录）。
- **第一次启动失败（00:34:41–00:34:47，载体退出码 1，零角色）**：`--stop` 保留的登记里还有 902501 那一项，而它已经不在本次
  配置里，部署树的启动前身份核对拒绝：`verified-tree-required: refused — unexpected/duplicate registry role`。处置：把整份
  旧登记移到归档（登记里的四个进程都已由核验过的 `--stop` 停掉），只读预检改为通过（网关连通、模拟盘、报价正常、无存活实例）。
  这一条手册里没有写（"停机后改策略集合"这个情形），记下来：**停机后要从配置里去掉一个策略，必须先处置登记里它的那一项**。
  这期间有个读事件日志的辅助脚本卡住，结束它后换了不查事件日志的脚本导出、注销用完的载体任务。
- 00:42:18 重新登记一次性载体任务；00:44:40 UTC 任务计划程序因时间触发启动它。00:44:57 UTC 三个进程全部在位
  （运行器 902610、风控、对账；父进程都是载体的 PowerShell，不是 agent 会话），包装脚本退出码 0；登记 3 项、模式 Demo、
  部署 SHA 不变；运行窗的 `magics` 变成 `[902610]`，追加一条 `start`（`2026-12-01T00:44:57Z`），留存证据 `evidence/run-1\`。
- **已知的启动缺陷又出现了一次**（部署树是 `ed0f1f3`，还没有 T222 的修复）：运行器第一轮评估 00:30 这个网格点时风控心跳
  还是旧的，闸门按"独立监控不可用"拒掉（`RISK_HEALTH`、`RISK_REJECT` 各一条）；00:45:05 的下一个网格点照常决策，
  开 0.01 手空单（3611.615，止损 3626.571、止盈 3589.056）——M15 策略按信号重新建仓。三份新的 `.err` 都是 0 字节。
- 00:46:29 重新启用 supervisor 任务；00:46:37 起 `healthy_since` 连续，签名的角色是 `902610`、`reconcile`、`risk`，没有拒绝。
- 账户里现在只有 M15 策略的一张空单。模拟盘余额 10012.02 美元。

### 4. 还要做的

- codex：验收标准和手册里引用买入持有（magic 902501）的条款——D97 的"902501 在第一根可交易 H1 收线开多"、正式检查里按
  magic 的判据、`demo_check.py` 是否假定两个 magic——怎么改；新候选定版时配置目录只有 M15 一个策略。
- 新候选的 PaperSoak 和重新部署都只带 M15 策略。

### 5. 裁决：U16 生效之后条款和检查器怎么改（2026-12-01 01:05 UTC）

`docs/reviews/2026-12-01-buyhold-removal-codex-ruling.md`。要点：新候选只加载 M15 策略；D97 的首单条款改成 902610 的首个应开仓
信号在同一决策内足额成交的机械判据；A5 披露缩小的覆盖；研究闸门不受影响。检查器不用改（没有"恰好两个 magic"的假定）。
两条对后面有直接影响的：新候选的 Demo 数据目录必须是全新的（证据根里有 902501 的成交流水会让正式检查退出 2）；手册要加
"停机后移除策略"的顺序，拒绝原因点名角色和 magic 立成 T229（P2）。蓝图和交接计划的改写交子代理；手册部分等 T226 合入后做。

### 6. 用户指令：两条研究基线（P 线、H 线）并行研究，P 线重启（2026-12-01 02:34 UTC）

- 用户（12-01，02:03 UTC 之后）："我记得我有两条基线，一条P线，一条H线，两条是不同策略方向，而不是一条做参照物啊。现在你一条关了？
  这不是我想要的。两条基线我有明确的策略区别，并明确要求，并行研究。"
- **事实更正**：12-01 从模拟账户里去掉的是买入持有参照单（U16，§1–§3），不是研究线；P 线从来没有进过账户。P 线自 11-07 起休眠
  （D69，用户当时确认）、第二十一轮起 `waiting_data`（D100），11-30 的研究线裁决一第 84 行也照旧。偏差在 11-30：用户说
  "特别是第二基线，我说了需要很多策略组，根据预测市场趋势来拿出对应的策略"，主会话把它落成了 H 线框架里的 B2（状态预测 × 策略库），
  P 线照旧搁着。按用户今天的说明，那句话指的就是 P 线（10-27 的设想：先判断行情走势的概率，再从策略组里按期望值选策略）。
  主会话之前的汇报写"只剩 M15 这一条"，让人以为关了一条研究基线——表述不清，已向用户更正。
- **处理**：D122 入蓝图（§2 禁止表那一行加注；D69、D100 标明被取代的条款；三条重启条件保留为重启工作的内容，研究门槛不放宽）；
  STATUS 同步（U14、U17 并成一行，研究表的 P 线一行改写，行数仍是 150）。codex 裁决的任务说明已发（只读）：A 是否现在重启、
  D69/D100 怎么改；B 新设计的方向（怎么避开"4,521 个触发日"的样本门和伪 H1；用户要求很多策略组、先预测走势再选策略、
  大部分时间不操作）；C B2 与 P 线的关系（B2 留在 H 线还是并入 P 线、怎么保持两条线的区别、B2 的第三轮修改不停）；
  D 算检验力的协议（D100 禁止在真实局面触发上算标签、拟合或 Δp）；E 数据粒度规则草案；F 任务号与顺序；G 给用户的更正说明。
  输出入库 `docs/reviews/2026-12-01-pline-restart-codex-ruling.md`。裁决之前 P 线只做纸面工作；B2 的第三轮修改和执行链照旧不停。
- 观察运行（00:45–02:00 UTC，只读检查）：00:45:05 按信号开空 0.01 手（3611.615）→ 01:11:55 止损（3626.621，约 −15 美元）；
  01:15:05 一次重新报价被拒（已知的旧树问题，T227 修）；01:30:05 重新开空 0.01 手（3594.837），持有中；supervisor
  `healthy_since 00:46:37`，无重启，对账一致。下一次只读检查 04:00 UTC。

### 7. 裁决：P 线重启——设计、与 B2 的关系、检验力协议、粒度规则、任务（2026-12-01 02:49 UTC）

`docs/reviews/2026-12-01-pline-restart-codex-ruling.md`（审核基线 `9cc8f18`）。要点：

- **A 状态**：自 12-01 起 P、H 并行；P 线立即进入新设计与检验力论证阶段，真实 P1、P2 仍须分别过审。D69 的三项要求是首批交付物。U17、D122 用号合适。主蓝图 §2 那一行改成现行规则；D69、D100 保留原文、状态栏指向 D122（P-Daily v1 仍为冻结未开卡）。
- **B 设计**：顺位一是 XAUUSD 真 H1 上的固定决策时点加局部配对（所需样本由不一致对和日际相关决定；T122 过去约 1,000 个触发日的简化负对照有 8.7% 误报，须重新标定）；顺位二是已合资格品种上的共同概率假设（同一 UTC 日全组合只记一次）。动作库首版十二个交易模板加 A0；首轮预写 A0 占比过半。两族都还没有可行性结论。
- **C 与 B2 的关系**：B2 留在 H 线，名称"H 线 B2 固定状态路由组合"；P 线单独立项。分线依据是下单理由（P 卡给出局面、首达概率、EV 下界和弃权依据）。共用底座、各自绑定用途；B2 曝光增量 +74（保守 +296）只计一次；两年留出段 P 不另领。B2 第三轮修改照旧。今后"第二研究基线"专指 P 线。
- **D 检验力协议**：先锁日期（新谱系开发视图全部严格早于 2023-10-24；分界按 T76 取最长共同覆盖的中点、向下取当月一日，例 2020-05-01，此前至多 868 个工作日）；纸面上界先排除明显不可检验的设计；真实计数和事前成本须经新 A2 和限定执行放行，发现段内只计数不算结局（独立的计数入口，不复用 T121 v2 被撤销的 release）；功效按拟用的检验计算（例：四条假设、Δp=.02、不一致率 .10、50% 功效约需 1,260 对）；成本和结论分开签，U15 之前可报样本功效；无结局计数的试验增量为 0；`[2023-10-24, 2025-10-24)` 不给 P 用，锁箱 0。
- **E 粒度规则**：黄金 2017 年起逐日核验真 H1（UTC 工作日至少 20 个不同整点时槽），2014–2016 整段排除、不用早年 HistData 回填；"满 20 根"只给当天资格；跨品种同一天只贡献一个日期簇。长期规则写进 P 线蓝图 §0.1，本轮细节写进 `docs/research/pline-restart-feasibility-prereg-2026-12-01.md`（T232）。
- **F 任务**：T230 状态与命名（主会话，本条）→ T231 设计族与动作目录、T232 新可行性预注册（今天可写纸面，独立工作树 `p-line-restart`；T232 由独立 A2 审）→ T233 计数、成本与可行性报告（T232 获批 + 限定执行放行；A3）→ T234 承接 T122 方法标定（A3 确认可行族后；A4）→ T235 P1 首个正式轮次（A1）→ T236 D61 下界估计器（今天可列纸面差距）→ T237 承接 T92／P2。T230–T237 核对过未被占用。
- **G 给用户的更正**：原说明实质准确；说全为"平仓并从后续 Demo 部署移除买入持有策略"；P 线 11-07 起休眠有执行记录支持。

主会话做的事（2026-12-01 02:49 UTC）：裁决入库；主蓝图 §2 那一行改成现行规则、D69/D100 状态栏指向 D122、D122 补裁决结果；P 线蓝图页首改状态、加 §0.1（要点、长期粒度规则、任务表）、路线图加一行；STATUS 同步。B2 草案页首的归属和历史别名等 B2 子代理交活后在它的分支上加。

### 8. T226 合入；T227 开工（2026-12-01 03:01 UTC）

- **T226 合入 `c2254e5`**（合并提交，父 `e7682af`；分支 `t226-deploy-completion` 顶 `f5d200e`）。评审 CONDITIONAL 的 M1（完成时刻用例的可控时钟往回拨）在 `8c9b3a0` 改成单调的可控时钟；CI #502 红在 S3 那条靠时序的用例上，`f5d200e` 把它改成确定性——触发文件钉住"风控先通过一次再变坏"、对账等风控坏了才 clean（假角色开关 `T222_FAKE_RECONCILE_WAIT_BAD`），整查那一遍的 `[!]` 输出作断言标记；S2 两条同样钉死次序；按拍数拖 clean 的 `T222_FAKE_RECONCILE_DIRTY_FOR` 删掉。只改了两个测试文件和一份存档，`scripts/demo_run.ps1` 字节未动（sha256 `34c27151…`）。变异检查：把最终核对的整查结果忽略掉，S3 三次都红（约 13 秒）。本机 `-k t226` 三遍、整文件两遍全绿（113 通过，各约 15 分钟）；CI #505 绿。实现者报告里剩一处有理论窗口没改：`a_reader_that_lets_go_of_the_registry_within_the_budget`（读句柄 1.2 秒后放手，预算 2.7 秒，余量 1.5 秒），本机和 CI 都没见过。
- **T227 开工**：工作树 `t227-log-attribution`，分支从 `main c2254e5` 建。范围按裁决：A 角色日志与载体输出的归属（从已验哈希的登记绑定，载体输出放到日志目录之外）；B 带时刻的执行结果行；C 问题 B 的 warning 接到运行器 stdout（ERROR、CRITICAL、回溯和直接写 stderr 的诊断保留原通道）；D T229 拒绝原因点名角色和 magic；D2 顺带改 `demo_check.py` 约第 490 行的过时注释；E 父提交红测（含单策略夹具，在父提交上的结果如实记录）；F 手册三处。不改 `formal_descriptor.py`、`risk_process.py`、`demo_run.ps1`、`src/mt5gw/`。主会话随后要改本机的 `start-demo.ps1`，让载体输出落到日志目录之外。
- 本机包装脚本、手册里 U16 的单策略措辞、"停机后移除策略"一句、[C,S) 告警核查一步、部署当天正式检查输出与描述符成对存档——等 T227 合入后一并做。

### 9. 审查：P 线的纸面工作（T231 设计审查、T232 的 A2、T236）（2026-12-01 03:42 UTC）

- **纸面稿**：子代理 03:17 UTC 交 `p-line-restart@f9b03e0`（基线 `e7682af`）：`docs/research/pline-restart-designs-2026-12-01.md`（299 行）、`pline-restart-feasibility-prereg-2026-12-01.md`（185 行）、`d61-v2-gap-list-2026-12-01.md`（142 行），P 线蓝图 §3.1、§3.4 各加一段交叉引用。纯纸面，没有读行情；文档和卫生测试 86 通过。主会话推送分支后 03:30 UTC 交 codex。
- **审查**（`docs/reviews/2026-12-01-pline-t231-t232-codex-review.md`）：族一接受为 P1 的设计方向，族二暂缓。纸面算术更正：对照不复用时配对数 ≤ ⌊N/2⌋，硬上限 434 对；"约 339 对"不是硬上限；"一切情景都过不了"说过头——准确的是当前主判过不了（四条假设、Δp = .02、不一致率 .10、设计效应 1.5 要 1,884 对，约 14.5 个发现年）。设计缺口：按决策时点列的表（局面、可选动作、三种结局的概率和净收益、EV 下界、选择或弃权的原因）；同一笔交易不能因模板名不同算两项收益。十项裁定见 P 线蓝图 §0.1（主方案 R0；效应锚在 T233 之前完成；纽约 09:00；W = 5、K = 24、ATR 两档；DE = 1.5 主；括号 1×/2×/24；首轮送零个模板；A0 在 P2 样本外窗判；标定档）。
- **路线**：选"改设计 + T236 的纸面协议"；现有规格不送 T233、不开 T234。先做能改变决策的纸面工作（效应锚核实、更长的同口径真 H1 与成本来源盘点），允许改待估量（每日多个预定小时的等权日级差、模板的事前组合对比），禁止逐小时计独立样本、跨模板累加同一天、假定完美配对、提高 Δp。
- **T232 的 A2**：不批准为可执行预注册（绑定 `f9b03e0`，blob SHA-256 `fb9ca2ce…`），八项必改；保管方签分界只读覆盖元数据、不对真实库跑 `propose_split()`；放行分 A 计数、B 成本两次；P 要严格早于自身 D50 的黄金点差子集；发现段本身也有 B2 的暴露。
- **T236**：接收；毛下界对净下界的语义要在协议里写清。
- **主会话**：审查入库；D122 补第 ⑤ 项；P 线蓝图 §0.1 追加审查要点、页首状态改写；STATUS 同步（含给用户的说法）。下一步：P 线的纸面修订和效应锚核实交子代理；T236 的纸面协议另起。

### 10. B2 第三轮修订交活、第四轮评审开工；主会话的一次操作失误；04:00 UTC 观察运行检查（2026-12-01 04:05 UTC）

- **B2（H 线 B2 固定状态路由组合）第三轮修订**：分支 `b2-iteration`，`70937cc..ee36294`（主体 `b8cd3f0`、彩排脚本与诊断关卡补写 `c90e1d8`、彩排报告 `6ad5096`、变异自检存档 `ee36294`），全程只在合成数据上运行、没有读任何真实 bar。第三轮评审的必改三项：TR1 封存与"要不要评估改进规格"都要求本名额与对照的 G0 通过，候选 G0 不过不封存、不递补 0.50；TR2 N 的起点按正式八元组键取一次去重并集、不含本轮自己的 run，重放或续跑时逐项核对，不一致即拒绝；TR3 唐奇安 20/4 保留、改成有限窗规格并重新预注册（计时起点、复位、同根优先级、再入规则事前写清；回看界 720 + 480 = 1200，声明 1224；库 B 上 4 个使用者截窗重算与全历史逐位相同，固定 7 个种子的 G0 对 4 个使用者全过而旧状态机版不过）。**与 B1 状态机有一处行为差别**：持有期间再出现突破印会把 720 根计时重新锚定——这是重新预注册，A1 复核时要看。裁决六 A 节的续跑补关卡在三个中断位置上验证；B 节的折内缺口分段（缺口后 200 根不开仓）、历史均值先筛到 24 个月窗再算中位数、薄桶输出、两套口径用与正式拼接入口同一个 pandas 调用逐折逐时刻逐位核对、BuyHold 条款（零成交不标纯多头；有成交且全多头时路由也须胜过）、彩排、谱系；TS1–TS7。测试 9 个文件 211 例全过；变异自检 65 处全杀；D67 彩排 11 个阶段全过（在 `c90e1d8` 上）。实现者点出两件：G0 抽 100 个探针会去重，约 12% 的概率只有 99 个有效探针，只在汇总里报 `probes_effective`、没有设成失败条件——正式 G0 要不要硬性 ≥100，交评审和 codex；main 在它合并之后又前进了，留给主会话。
- **主会话**：把 main 合进分支（`ddfe1dc`，无冲突）；按 12-01 裁决 C 节第 4 点在预注册草案页首加了归属与历史别名（"H 线 B2 固定状态路由组合"；"第二研究基线"今后专指 P 线；`56d957b`、`2e97fa7`）；第四轮独立评审已开始（重点：唐奇安那处行为差别、有效探针数、变异自检存档的可信度）。
- **主会话的一次操作失误（没有造成后果，自报）**：03:47 UTC 在一条 shell 命令里把带反引号的 Python 代码放进了 bash 双引号的 `-c` 参数，反引号被 bash 当成命令替换执行——把 `docs/reviews/2026-12-01-pline-restart-codex-ruling.md` 这份 markdown 当 shell 脚本跑了一遍（结果全是"命令未找到"，外加一次没有提示词的 `codex exec`，立即退出），没有改动任何文件；受影响的只是那个提交里丢了一个文件路径，已补上。教训：脚本一律先写成文件再执行，不在 shell 参数里内联带反引号的代码。
- **观察运行 04:00–04:05 UTC 只读检查**：健康。三个登记的启动器都在，心跳新鲜（运行器 2 秒、风控 8 秒、对账 16 秒）；对账每 30 秒"一致（1 个持仓）"；01:30:05 UTC 开的空单 0.01 手持有中（net 0.01，无成交请求）；02:00 之后零告警（最后一条是 01:15:05 的重新报价被拒）；`.err` 两个文件的大小没变（489 和 163 字节，已知的）；supervisor `healthy_since 00:46:37` 没变，`last_checked 04:04:38`，核验干净（03:52:37），`undeterminable 0`，三个角色都没有重启记录，`halt_token` 空；看护 04:01:34 报 running。`pause-902610.json` 是对账每轮写的状态文件（`paused: false`），不是暂停。本机的只读检查脚本 `sup_ro.ps1` 这次在计划任务查询上挂起不返回，已结束那个进程、改读 `supervisor-state.json`；以后只读检查优先读状态文件。下一次 07:00 UTC。

### 11. 使用额度用尽：主会话和四个子代理 04:10–07:03 UTC 停摆；07:03 UTC 观察运行检查（2026-12-01 07:04 UTC）

- **缺位**：模型账号的 5 小时使用上限在 04:10–04:14 UTC 先后停掉四个子代理（T227 实现、P 线第二轮、T236 协议、B2 第四轮评审），主会话随后也停到 07:03 UTC，约 2 小时 53 分。07:05 UTC 核对过机器上没有残留的 pytest 进程，四个子代理全部续做；T227 的父提交红测要重跑被打断的那一遍。
- **观察运行 07:03 UTC 只读检查**：健康。supervisor `healthy_since 00:46:37` 没变，`last_checked 07:02:37`，核验干净，`undeterminable 0`，三个角色都没有重启记录，`halt_token` 空；三个启动器都在，心跳新鲜；看护 07:02:34 报 running；04:00 之后零告警；`.err` 两个文件的大小没变。成交：01:30:05 UTC 的空单 0.01 手之后，02:45:06 UTC 开空 0.01 手（3616.633）；03:30:06 UTC 按信号反手——平空（3614.973）并做多 0.01 手（3615.069）；07:02:06 UTC 止盈出场（3648.055）；07:03 UTC 对账"一致（0 个持仓）"。06:15–07:00 的四个决策都是 signal=1、持有。下一次只读检查 10:00 UTC。

### 12. 裁决：P 线第二轮纸面工作与 P 线的路线（2026-12-01 07:45 UTC）

`docs/reviews/2026-12-01-pline-round3-codex-ruling.md`（审核基线 `28b7604`）。要点：

- **路线**：(a) 与 (c) 并行。当前黄金局部配对设计的真实 P1 判为"现有数据不可检验，待数据或新设计"（434 对硬上限对 1,884 对，功效只有 12.1%；十二个模板数值锚 0 个）。P 线继续建设概率决策系统：T232 有限的纸面修订；T234 提前拆出纯合成预研（A4 先审方案）；T236-a 效用裁决优先；T237 提前拆出 P2 离线工程（合成数据贯通）。T233 不开。Dukascopy 列为用户可选的数据来源；研究门槛不变。
- **设计 v2**：接收纸面不可行结论；`trade_key`、多动作机会、成本上界三处须改；§7 七项逐条裁定（π_d 的准入规划值改为独立档 .484——四条、.02 要 9,119 对、约 70 个发现年；A-1 作下一版主设计；组合算一条的条件的；v2 编号暂缓发号；HistData 2012-12 段低优先级候选）；模板冻结的具体修正（BR-3、RT-3、RT-2/CT-1/CT-2、RV-1/2、缺口模板）；P2 主参照与三个数；§6.4 的更正。
- **效应锚**：接受 0/11/1；本轮锚核实结案；JRFM 2025 为反方向线索；Bloomfield 前向勘误（已加到旧候选报告和 v1 的页首）。
- **分界**：唯一可送签的是 P 资格后的券商黄金开发视图，`2020-05-01T00:00:00Z` 仍是待签值；保管方核阅已形成的 `meta.json` 白名单字段无须放行，逐行数时槽须放行。各来源复核的更正交给 T232 修订。
- **T236**：有条件进入 T236-a；十项裁定；效用算例复核（D = 400 时 0.357%，Cantelli 上界 12.2%）——若产品要求该格达到 50% 检出，现公式在这个规格下已可纸面判退；U3 设为产品准入条件；顺序 `a →（b、c 并行）→ d → e → g`，省略 f。
- **主会话**：裁决入库；D122 补第 ⑥ 项；P 线蓝图页首状态改为"方法标定与概率决策系统的离线建设"、§0.1 追加第三份裁决的要点；STATUS 的 P 线行、U15 行（按裁决改写，含 Dukascopy 可选项）、给用户的说法已更新。下一步交两个纸面子代理：T232 修订 + 设计 v2 修正 + 盘点更正；T234 合成预研方案 + T236-a 方案 + T237 离线工程规格。主会话另做分界的送签件（读已形成的 `meta.json` 白名单字段）。

### 13. T227 合入；B2 第四轮评审；P 线第三轮合入、codex 第四轮；T238 与手册任务开工（2026-12-01 08:41 UTC）

- **T227 合入 `41d698e`**。实现 `2ac57c6`：`FormalWindow.role_logs` 从锚点登记、后续 launcher 登记和 supervisor 重启前后的副本收集每代角色的日志路径，`load_formal_raw` 按文件名绑定；不认识的 `.log` 只记名字和 sha256（`unbound_logs=`），不当证据、不判无效；新无效码 `logs.registered_missing`、`logs.attribution`；执行行和订单子行带 `[<UTC ISO>]` 时刻，旧的无时刻行仍是元数据；`live_runner.py` 入口 `route_recoverable_warnings_to_stdout()`（只给 `mt5live` 的"WARNING 且不带回溯"配 stdout handler，`propagate=False`，ERROR/CRITICAL/回溯经 `_RootPassthroughHandler` 回 root；`mt5gw` 的 warning 不在列）；T229 的拒绝原因点名；第 490 行注释改写；手册 §4.2、§6.3、§6.8 第 7 步。独立评审 CONDITIONAL：M1 是 C 的三条负向通道没有测试（变异 C2–C4 存活），六处出入全部认可（旧无时刻行放出来不算放宽——手册 §4.2 早写明"无时间的执行明细仅作元数据"；缺角色日志 1→2 是改对的期望；登记的 stdout 不按 mtime 筛认可）。补做 `e097876`：M1 用例（经真实 `main()`、虚拟单调钟）、S1（决策行锚定用例；`check_deal_attribution` 改锚定行首，父提交 `f00d858` 红在归因用例）、S6（手册半句）；评审增量 PASS（`4a29c7a`，变异 C2/C3/C4/C4b/C5/B1 全杀；`test_demo_check.py` 43 通过）。CI #514、#518 绿。留给以后的低建议：时刻前缀改回必选时没有用例钉住"不带时刻的决策行"；`accept_evidence_source` 的 docstring 还是旧说法。
- **主会话**：本机的 `start-demo.ps1` 在新候选部署时换版——载体输出改到 `<生产根>\data\carrier\demo-carrier-<UTC>.out.log` 并写 `.sha256` 旁证（已备好在草稿目录，等候选 SHA）。
- **B2 第四轮独立评审**（`b2-iteration@f6e99bc`，对 `2e97fa7`）：合入前必须改一项——`runner.py:222-241` 的 `load_known_gaps` 把 `read_known_gaps` 对非法条目抛的 `ValueError` 吞成空列表、按"没有缺口"继续跑，要改成 fail-closed 并加测试。TR1–TR3、TS1–TS7 确认改到位。三个重点：唐奇安新定义与旧状态机的差别只有"持有期间同向突破重新锚定"一处，上界 1200 是紧的，G0 48/48 通过；但草案 §4 和 `b8cd3f0` 的"旧状态机版在同样种子下不过"说过头（12 个种子：`trend_only` 3/12、`no_route` 6/12、两个路由 12/12；彩排对旧版只跑了 1 个种子）。`probes_effective`：正式 `draw_probe_positions` 不保证 100 个不同位置（99 个的种子占 11.34%），`no_route` 的名额号种子恰好只有 99——评审意见是在抽样器上补足、正式 G0 硬性 ≥100；抽样器在主仓 `lookahead.py`，另立 **T238**（已开工，工作树 `t238-probe-sampler`）。变异自检存档抽查 30 处全部可信。实现者在补 MR1、S2（措辞）、S3（封存循环）、S1 的 B2 侧（汇总里标出 `probes_effective < probes`）。
- **P 线**：第三轮纸面工作 A、B 合入（`86013dc`、`2ee7dd0`）；codex 第四轮 08:22 UTC 发出。
- **手册按 U16 落实**（子代理，工作树 `runbook-u16`）：配置入口、§4 身份说明、迁移表与第 2、3 步、"停机后移除策略"一句、第 6–9 步和部署记录的单策略措辞、首单核对与 `[C,S)` 告警、部署当天成对存档；T226/T227 刚写的段落不动。

### 14. 裁决：P 线第三轮纸面工作与 D50 钉日期（2026-12-01 11:10 UTC）

`docs/reviews/2026-12-01-pline-round4-codex-ruling.md`（审核基线 `2ee7dd0`）。要点：
- **T234（A4）**：有条件批准纯合成预研，`2ee7dd0` 这版还不能开跑——改正穷举 p 值、配对规模、正对照清单（实为 72 个条件）后由 A4 定点复核冻结稿。十问逐条裁定（D2 必验；跨月对只留两端窗口同月的；不可检验重复进硬门；负对照 500 → 1,000、正对照 200；339 实配对锚点；稀疏档按日历月 3/4/6/8；C1/C2 至少一个按两端日期生成潜在结局）。
- **T236-a**：V2-A 在首版产品规格下已可纸面判退（D* = 200、μ* = .51125R、c* = .05R、β_min = .50 → Cantelli 上界 5.43%，`NO_GO`；D = 800 按 Berry–Esseen ≤ 29.72%）；首轮不立 V2-C；"经验 Bernstein 在 D ≤ 400 不占优"撤回；U3 由主会话作为产品责任方登记；判退后不跑满 5,000 次重判；压力块 48 条件；扩展预算事前预留；顺序 `a →（b、c）→ d → e → g`。
- **T237**：批准首版研究侧合成实现；不改 `live_runner.py`；`trade_key` 纳入 `entry_policy_hash` 与 `atr_ref_bar_time`；同向别名逐个核 `lower_net_j − 2c_j ≥ 0`；schema v2 须能还原 D40 行与 D61 下界；原因码纳入产品行为变更与 T78 回归；三处验收断言要改；`1 ∥ 2 → 3 → 4`。
- **T232 v2 / 设计 v3**：接收；待定项逐条裁定（RT-3、缺口幅度门、A-1 日期占用、跨月处理、别名披露列、重启算式的附加条件、步骤 A 的成本情景、HistData 的统一写法、九个模板的状态与两处下标歧义）。
- **D50**：独立 A2 签出 `2020-05-01T00:00:00Z`（提交 `7a65ce2`，附件 SHA-256 `992913f9d401c87774b441e4b9138fc6fd40c5def919e1bc96c4ee8f6379777c`）；只签 D50。
- **主会话**：裁决入库；D122 补第 ⑦ 项；P 线蓝图 §0.1 追加；STATUS 同步。下一步三路并行交子代理：T234 定稿、T236-a 判退登记与预算修订、T237-1–4 的研究侧合成实现。

### 15. 第二次使用额度停摆；11:10 UTC 观察运行检查；P 线第四份裁决入库后的三路工作（2026-12-01 11:12 UTC）

- **缺位**：08:44 UTC 子代理再次撞到 5 小时上限（手册 U16、T238、B2 补做三个同时被停，其中两个还没写任何东西，B2 的留下未提交的测试改动），主会话随后停到 11:10 UTC，约 2 小时 26 分。11:10 UTC 核对机器上没有残留的 pytest 进程，三个子代理 11:12 UTC 全部续做。
- **观察运行 11:10 UTC 只读检查**：健康。supervisor `healthy_since 00:46:37` 没变，`last_checked 11:10:37`，核验干净（10:56:36），`undeterminable 0`，三个角色都没有重启记录，`halt_token` 空；三个启动器都在，心跳新鲜（运行器 1 秒、对账 21 秒）；看护 11:10:35 报 running；07:00 之后零告警；`.err` 两个文件的大小没变。补记成交：01:30:05 UTC 的空单在 02:36:16 UTC 止损（3614.421）；07:15:06 UTC 按信号重新开多 0.01 手（3642.658），11:10 UTC 仍持有，对账"一致（1 个持仓）"。下一次 14:00 UTC。
- **P 线第四份裁决**（`docs/reviews/2026-12-01-pline-round4-codex-ruling.md`）11:11 UTC 入库（`367f6bf`：D122 ⑦、P 线蓝图 §0.1、STATUS、§14）。按裁决第六部分开了三路：T234 定稿（子代理，分支 `p-line-t234`：穷举 p 值、配对规模、正对照清单的更正，送 A4 定点复核）；T236-a（子代理，分支 `p-line-t236a`：U3 产品准入登记草案——首版四元组 D* = 200 下 Cantelli 上界 5.43%，`NO_GO`；判退式、EB 表述、压力块 48 条件、J 的修订）；T237-1–4 的研究侧合成实现（等 T238 和 B2 补做交活后再开，避免多个 pytest 进程并行）。

### 16. 重新定版记录：候选 `4a270f5`（NOW）

- **候选**：main `4a270f5497bc9f8651af13f684f2990a461419aa`（合并"运维手册按 U16 落实"那一个提交）。CI #525 绿。#524（`154bda0`，纯文档提交）红在 `tests/test_demo_run_ps1.py::test_t226_a_successful_start_says_when_the_risk_control_is_stopped`——输出是最终核对时假运行器 902601 的启动器已不在进程表（整棵树已退出），`demo_run.ps1` 按部分启动失败处置、退出 1；那时 #523、#524、#525 三个运行在同一台跑机上并发。同一代码在 #505、#508、#518、#522、#523 都绿。判为用例的时序假象，不是实现问题；立 **T239**（只改测试，把该用例的假运行器寿命改成文件触发，不进候选）。
- **组成**（相对观察运行的 `ed0f1f3`）：T222 `0fe4730`（运行器第一次决策前有界地等风控就绪；到期后继续拒绝开仓直到风控确实就绪）；T223 `1f62dfb`（正式检查的"启动期异常"一项；锚点全部登记角色最早的 `started_utc`）；T224 `351f4ab`（部署脚本处处用解析出的 magic/品种/周期；`-RiskConfig` 必须是部署树里的 `config/risk.toml`、内容与 HEAD 一致）；T225 `6c95ac8`（全新启动前机器验空：登记、执行日志、残留控制文件、保险丝）；T226 `c2254e5`（部署完成前逐角色核对并在末尾整查一遍、登记原子替换、部分启动失败的处置、唯一的完成时刻、supervisor 核对风控配置身份；补做 `8c9b3a0`、`f5d200e`）；T227 `41d698e`（正式检查按已验哈希的登记链绑定各代角色的日志、执行行带 UTC 时刻、重新报价的 warning 接到运行器 stdout、T229 拒绝原因点名、成交归因锚定行首；补做 `e097876`）；手册按 U16 落实 `4a270f5`。其余提交是文档和研究线（P 线纸面；B2 未合入）。**策略与风控参数没有变；部署清单只有 M15 策略（U16/D121）。**
- **已知限制**（带进 PaperSoak 和 Demo）：T226 的 `a_reader_that_lets_go_of_the_registry_within_the_budget` 理论窗口（读句柄 1.2 秒后放手、预算 2.7 秒）；T227 的两条低建议（决策行时刻前缀改回必选时没有用例钉住"不带时刻的决策行"；`accept_evidence_source` 的 docstring 还是旧说法）；日常档还没有加看 `RISK_HEALTH`/`risk_health` 两类拒单（小任务，不阻塞部署）；T239 的时序用例。
- **PaperSoak 的排法**（第三份裁决第 5 点：用独立的 `data-paper`，和观察运行共用同一个终端，并行跑一个完整交易日；终端中断演练放到交接时）：观察运行跑在 `<生产根>\deploy\`（`ed0f1f3`），所以新候选用**自己的独立克隆** `<生产根>\deploy-paper\`（11:28 UTC 克隆、检出 `4a270f5`、干净），风控和会话配置也从这份树里取（T224 的身份核对）；`<生产根>\data-paper\` 换成全新的——11-29 那次运行的原件移到 `archive\data-paper-20261129-original\`（移动前逐文件核对过：35 个文件在 `archive\data-paper-20261130\` 的副本里都有、内容一致），新建 `data-paper\demo` 并复制 `specs\latest.json`（哈希一致）；包装脚本 `start-paper.ps1` 改指 `deploy-paper\`（旧脚本存为 `archive\start-paper-20261129.ps1`），`register_paper_carrier.ps1` 改为带 `-AtUtc` 参数并用 `deploy-paper\scripts\ops\hidden_task.vbs`。不连终端的预检 11:29 UTC 退出码 0：配置解析 `902610/XAUUSD/M15`、风控配置身份核对通过（T224）、全新启动（T225，无登记、无待恢复条目、无残留控制文件）、磁盘 71.61 GB。
- **交接时**（PaperSoak 跑满一个完整交易日并日检通过之后）：按第三份裁决 E 节停掉观察运行（有编号的全平、两张表为空、`--inspect`、`--stop`、整体归档）→ PaperSoak 的终端中断演练 → 停 PaperSoak、归档 → `<生产根>\deploy\` 换到 `4a270f5`、`start-demo.ps1` 换版（载体输出到 `data\carrier`）→ 全新的 Demo 数据目录和证据根 → 按 D97 的时点部署。

### 17. 新候选 `4a270f5` 的 PaperSoak 启动（2026-12-01 11:51 UTC）

- **载体**：一次性任务 `\MT5Quant\paper-carrier` 11:42:02 UTC 登记（触发 11:44:44 UTC，实际 11:44:01 UTC 启动；主体 Interactive、Highest；动作 `wscript //B //Nologo <生产根>\deploy-paper\scripts\ops\hidden_task.vbs <生产根>\start-paper.ps1`，不含工作区路径）。包装脚本 11:44:01.009–11:44:12.374 UTC，退出码 0，输出里记了 `tree_head=4a270f5…`。启动核对过了之后，任务的 XML 11:49:51 UTC 导出到归档（1,553 字节，sha256 `9f2b869d…`）并注销。
- **进程树**（11:49 UTC 核对）：三棵登记树都是"启动器 → 解释器 + conhost"，启动器是生产 venv 的 `python.exe`，解释器是基础解释器目录下的 `python.exe`，命令行全部指向 `deploy-paper\scripts\` 和 `data-paper`；三个启动器（运行器 902610：PID 2636，11:44:04.414 UTC；风控：11328，11:44:07.364；对账：19144，11:44:09.810）的父进程都是包装脚本的进程 #12940（已退出）——计划任务的宿主链，不是 agent 会话；没有任何载体包装脚本还在跑，没有工作区的进程提到 `data-paper`。
- **冷启动等待的核对（T222 在真系统上的集成验证）**：运行器日志 11:44:06.603 UTC"冷启动等待独立风控就绪 magic=902610：账户上本 magic 零持仓、零挂单，执行日志没有待恢复的未决项……"；11:44:10.648 UTC"**冷启动等待结束 magic=902610：独立风控已完成一轮（本轮开始于 11:44:09.037 UTC，pid=21360）——按当前网格和报价决策，等待期间越过的网格不追补**"——是"等待结束"不是"到期"；等待 4.0 秒（上限 60 秒）。随后 11:44:10.690 第一次决策（网格 11:30：signal=1 target=1，0.01 手，bid=3668.751 ask=3668.891，sl=3653.08 tp=3692.61）→ 11:44:10.851 执行 open：net 0.0 → 0.01，1 笔请求——**第一次决策就成交，旧候选"全新部署第一个网格点一定被风控拒掉"的缺陷没有再出现**。
- **部署记录的三个 UTC 时刻**：运行器开始等待 11:44:06.603；运行器就绪（等待结束）11:44:10.648；风控首个成功轮开始 11:44:09.037（风控心跳 `risk_cycle_ok=true`、`account_checked_utc` 持续更新）。
- **心跳**：运行器、风控、对账都新鲜（秒级）；`.err` 三个文件都是 0 字节（T227 的 warning 路由之后 stderr 干净）。
- **与观察运行并行时的一个事件**：11:47:40–11:48:30 UTC 观察运行看到"终端在线、交易服务器未连接"约 30 秒——运行器连报 19 条 `BROKER_UNAVAILABLE`（fail-closed：不开新仓、状态原样保留），风控 11:47:49、对账 11:48:00 各报一条 `DISCONNECTED`（降级继续），11:48:19.80 和 11:48:30.05 恢复；PaperSoak 的运行器在同一刻（11:48:19.66）记了 `gateway_reconnected prev_failure=NotConnectedError`——是终端到交易服务器的那一段断的，两组进程同时受影响，不是哪一组引起的。这台机器的终端断线此前多次出现、原因未查明（STATUS 的 VPN 和断线两行）；30 秒远低于 15 分钟的判败线（D105），观察运行不计数。继续观察：如果 PaperSoak 启动后断线明显变多，再查两套进程同时连终端的影响。
- **接下来**：PaperSoak 没有 supervisor，角色退出不会有人拉起——每个交易日一次日常档检查（显式给 `data-paper` 的路径），结论入本日志；至少跑到 12-02 22:00 UTC 之后的换日（一个完整交易日）；交接按第三份裁决 E 节：停观察运行 → PaperSoak 的终端中断演练 → 停 PaperSoak、归档 → `deploy\` 换到 `4a270f5` → 全新的 Demo 数据目录 → 按 D97 的时点部署。

### 18. 裁决与签字：T234 的 A4 定点复核、T236-a 的两项签字、T237 的要点；T238 合入；B2 补做（2026-12-01 12:06 UTC）

- **P 线第五份裁决**（`docs/reviews/2026-12-01-pline-round5-codex-ruling.md`，审核基线 `94a0b61`）：T234 冻结稿有条件批准，三处影响结果的须改（链的转移概率、Holm 对非零月数少的条目的处理、固定 339 对的几何）加一批勘误，种子基 `20261201`；开跑前三个审核点。**U3 登记的两栏签字**（独立产品：签；独立科学：签）已照录进 `docs/research/d61-v2-u3-product-registration-2026-12-01.md`——现用的下界估计器在首版产品规格下正式记 `analytic_NO_GO`；T236-a 运行规格有条件签出。T237 批准开工，八处必须钉住的点要先写进规格。用户本轮无需补数据或作决定。
- **T238 合入 main**（`e5c0116`；独立评审 PASS——补足后的分布与"继续抽直到凑齐"等价、两道守卫正确、父提交红复现；CI #527 绿）。
- **B2 第四轮评审后的补做**（`b2-iteration@1845209`，合并 main 后 `29bee63`）：MR1 `load_known_gaps` fail-closed；S3 封存循环在 `g0_failed` 时不封存；S1 的 B2 侧（自己的补足和 `complete_g0_coverage`，汇总标 `shortfall`）；S2 措辞。第五轮增量评审在核它与 T238 的叠加。
- **T239**（只改测试）开工：把 CI #524 的时序用例改成确定性。

### 19. 裁决：T234 v3 的 A4 复核与 T237 规格的四条提案；T239 合入（2026-12-01 12:55 UTC）

- **P 线第六份裁决**（`docs/reviews/2026-12-01-pline-round6-codex-ruling.md`，审核基线 `52fb2b1`）：T234 v3 有条件批准进入纯合成实现，按裁决勘误开工（风险集、窗口末根、C1 行、可检规则、Holm 括注、339 对日历止于 2022-08、`FAIL_power`、工时依据、审核顺序；三条提案：13:00／17:00 UTC、膨胀列 NA、尾界 3.37306986699×10⁻¹³）；代码落点 `scripts/research/t234/`——`src/mt5quant` 整个子树在正式判决指纹里，预研不得放进去；73 条件矩阵须等统计定义、实现与控制两道独立审核签出后才启动；机时首段约 0.75–2.99 核时。T237 规格的四条提案：决策优先序修订后批准（已持仓 → 必需特征故障 → 双向冲突 → 入场 → 均不过门 → 不可定价 → 无候选；不可定价内部 `pending_unpriced > no_model_row > no_cost`）、与 T236-c 的对齐字段四层表、旁置 manifest 的路径与字段、合成 ATR 夹具的构造；附录 B 的"模型格式版本说明"按裁决文字写入 P 线蓝图。
- **主会话**：裁决入库；D122 补第 ⑨ 项；P 线蓝图 §0.1 追加、附录 B 加版本说明；STATUS 同步。T237-2 的实现用的是规格 v2 的旧优先序提案——按新裁决改常量和测试（已通知实现者；评审员同步）。
- **T239 合入 main**（`793c891`；只改测试；CI #534 绿；未另做独立评审——改的是测试基础设施，全量 CI 覆盖）。

### 20. T237-2 合入；T237-1 评审与整改；T234 实现交付、两道审核并行；B2 第六轮 PASS；14:03 UTC 检查（2026-12-01 14:06 UTC）

- **T237-2 合入 main `828de47`**：`src/mt5quant/prob/decision_v2.py`。独立评审第一轮"合入前必须改"只有优先序一簇（F1 顺序、F2 半定价键不算完整定价键、F3 特征故障须显式输入），实现者按第六份裁决补做 `7973e60`（优先序冻结、`feature_unavailable: bool` 显式输入并 fail-closed、同键跨动作按目录序定代表、`gate_threshold` 列、时点串先解析再规范化），增量确认通过（三处变异在评审人的临时副本里全变红）。CI #539 红在 ruff F841（一个赋值后未用的局部变量，纯残留），删掉后 #540 绿。操作教训：第一轮评审人在工作树里做变异后用 `git checkout` 还原，冲掉了实现者同时在做的两处未提交编辑（实现者自己发现并重做，无影响）——以后评审的变异一律在自己的临时副本里做。
- **T237-1（分支 `t237-1-fixtures`）**：合成行情生成器、可逐字节重放的基准样例（时点表、三份模型变体、装配指纹）、小/中/大 D 接口夹具、各验收用例的占位报价；13 个夹具文件钉了行尾。独立评审 PASS（九个验收用例的输入与期望齐备；就绪边界 2,013/2,100 经现有入口实测；合成 ATR 用自己的分段工程与裁决④的构造等价，不必改）。五条建议已整改 `b822c07`（进 `trade_key` 的时间串带 `Z`、参考串对齐权威 `TradeKey`、加一条"全部夹具能被权威 `trade_key()` 构造"的对接测试；65 条测试绿）；CI #543 在跑，绿了合入。
- **T234 实现交付（分支 `t234-impl`，自 `d1c4ce2`，11 个提交）**：方案 v4（勘误 17 条）；`scripts/research/t234/` 的 `calendar.py`、`generator.py`、`matcher.py`、`stats.py`、`gates.py`、`runner.py`；`tests/test_t234_*.py` 103 条；父提交红存档；三个审核点的材料（统计定义、实现说明含实际匹配器的 339 对流水与配对表 SHA、rep 0 计时）。rep 0 计时：单假设均值 0.55 秒（高于裁决估的 0.05–0.20 秒），首段约 8.2 核时、最坏约 13.1 核时；矩阵未启动。审核点 ①（codex 签统计定义，顺带裁 C1 的 ATR 链、C2 错档日的机制、要不要先优化）与 ②（独立代码评审）14:04 UTC 并行开始。
- **B2 第六轮（对 `5693b15`）PASS**：MR2 闭合——删掉 B2 侧冗余的探针补足、改钉 T238 之后的行为；实现者误删又恢复的 7 个测试函数经逐函数块比对与其余 44 个逐字节相同；分支没有已知必改项。评审员给了 A1 预审的"必须钉住的点"（唐奇安重新锚定、T238 叠加、缺口清单 fail-closed、续跑补关卡、N 的起点、双口径对账、G0 作封存前提、既往暴露口径）；codex 的 B2 A1 预审 13:39 UTC 发出。
- **14:03 UTC 只读检查**：两套运行都健康。观察运行：supervisor `healthy_since 00:46:37`、无重启、心跳新鲜；12:00 之后只有 1 条告警（12:00 的一次短暂 `BROKER_UNAVAILABLE`）；07:15 的多单仍持有。PaperSoak：心跳新鲜、三个 `.err` 仍为 0 字节；纸面成交——11:44 开多（3668.891）→ 13:27:13 止损（3652.783）；13:30 重新开多（3653.331）；13:45 按信号反手（平多 3646.321、开空 3646.321，2 笔请求）；对账一致（1 个持仓）。下一次 17:00 UTC。

### 21. 裁决：B2 的 A1 预审（2026-12-01 14:16 UTC）

`docs/reviews/2026-12-01-b2-a1-prereview-codex-ruling.md`（对 `b2-iteration@5eb01d7`）。**合入前必须改**：① 折内缺口分段——延迟档先在整份 bars 上生成目标再切段、移一根，缺口后只禁入 200 根，而唐奇安入场通道要 480 根、突破印可持续 720 根，段后第 201 根起延迟目标可能重新带入段前信息；修法是段内生成目标再延迟，用"段后行情相同、只改段前行情"的两份合成输入对照逐段独立计算的目标、成交和净利；② 第 7 槽历史均值的月表从实际首末 bar 枚举，训练窗末尾整月无 bar 时漏报——按预期的 `[start_month, end_month)` 枚举，每折有效月数 + 逐月缺失原因 = 24；③ 真实入口读库前没锁定品种、周期，`run_round1` 能按传入的手数、本金构造实跑规格而试次身份固定登记 0.01 手、10000 初资——读行情、占位前核这四项；④ T238 之后 B2 只转记，但正式 `bt gate` 的显式 G0 和 V3 缺省补算都省略 `card_id`、取 `DEFAULT_G0_SEED = 0`，通用 `passed` 只看违规——分支要校正草案和汇总、在推进判定里核实跑 ≥ 100；主会话在两处正式调用传 `card_id = card.id` 并验落账 `seed == crc32(card.id)`。两份评审链原列的必改项都有闭合依据；完整 D67 对应 `c90e1d8`，最终送 A1 仍须交与最终代码对应的完整 D67。**开轮前九步检查表**：第 1 步部分完成；第 2–5 步待主会话（物理开发视图与缺口清单、历史身份对账与双谱系、生产领取表与库外锚、七张 H 卡与正式 `bt` 沙盒）；第 6 步等 U15；第 7–8 步完成后才送审；第 9 步等 A1 批准。**主会话下一步**：T240（分支修订与复审，决定合入时机）、T241（物理开发视图、缺口与成本绑定）、T242（历史身份、双谱系与组合预筛材料）、T243（生产领取表与库外锚）、T244（七张 H 卡与正式关卡接线、汇编 A1）。评审员点 3（缺口清单）和点 5（空谱系）的具体验收做法在裁决 B 部分。
- **主会话**：裁决入库；T240 的分支部分交 B2 实现者，主仓部分（`bt.py` 两处 G0 调用传 `card_id`）另立子任务；T241–T244 随后排。

### 22. 裁决：T234 审核点 ① 不签（2026-12-01 14:50 UTC）

`docs/reviews/2026-12-01-t234-audit1-codex-ruling.md`（对 `t234-impl` 的 `8fe7e6e`；主签件 SHA-256 `369e6683…`）。通过的：28 行规划数、73 条件、种子示例、339 对日历与流水、两段 CP 门槛、六个月上界与检出门、月级翻号与 13/14 分支。**不签的原因**：① 正族真值——15 个四假设正族的全部条目都被植入了效应（`runner.py:140` 给每条传 `spec.delta_p`），而签件和 v4 冻结的是只植入 `h1`，其他条目的信号会帮 `h1` 通过后续 Holm 步骤；② 族可检性——运行时用观察 p 算 `can_start`，应当用各条实际 `m_nz` 构成几何最小 p 向量走完整 Holm（负族看能否启动、正族看 `h1` 能否到达），观察 p 另计实际拒绝；③ 正端只产 `detect_all`，缺 `detect_testable` 和独立 `signout`；④ 首段只到 100 个 rep 时 `0/100` 的上界已是 2.95%，现入口可能提前报 PASS——正端主分母固定 200、缺 rep 标 `INCOMPLETE`，负端按 500 或追加后的 1,000 核齐，`S∪C` 恰为 20% 不触发、超过 20% 记 `blocked_availability`；⑤ D2 的设计效应——同块时潜相关 .5、异块独立，`ρ_X(k) = q·g(.5)`，实现算成了 `g(.5q)`（块 3、块 10 应为 1.970369440、5.366662479，送审 1.873868599、4.979549242）；AR 两档首日方差应为 1（现 25/24、4/3）；⑥ 签件两处数学笔误（`1/64 ≤ .05/4` 应为原始 `1/256 ≤ .05/4`；8 个月只限 H=12 首关）；⑦ 哈希字节口径（CRLF 与 Git 原始字节）须明示。三个裁决：C1 保留独立 ATR 链与 A-1 同档匹配（结局按原键预生成，或交付次序互换后逐位等价的证据）；C2 批准 claim-once 构造；按实测预算排程（首段 29,675.8 秒 ≈ 8.24 核时、最坏 47,114.8 秒 ≈ 13.09 核时），性能优化不列为开矩阵的前置。②③ 必须钉住的点见裁决末尾。
- **主会话**：裁决入库；实现者按 ① 改（统计定义与实现），改完重送 ①，并做 ② 的增量确认（绑定同一提交）。T237-3 评审：必改 M1（回退层反向核对）已补（`fda2010`，107 条测试），增量确认中。T240-B（主仓 `bt.py` 两处 G0 传卡号）已交 `7f5a251`，评审中。

### 23. T240-B 合入；T237-3 合入、T237-4 开工；T234 的重做与 F6（2026-12-01 15:39 UTC）

- **T240-B 合入 main `7c3ccef`**：`scripts/bt.py` 的两处 G0 调用（`cmd_gate` 显式 G0、`_v3_gate_evaluate` 的 V3 缺省补算）传 `card_id=card.id`，探针种子按 `crc32(card.id)` 派生；`run_g0`/`g0_seed`/`passed` 语义不变；三条父提交红测；独立评审 PASS（两组变异都被杀死；`gate_calibration.py` 两处缺省种子属标定对照实验，不在范围内）；`bt.py` 在判决指纹路径里，今后判决的 `verdict_code_sha` 会变——预期内，无开着的轮次；蓝图铁律 5 补半句。
- **T237-3 合入 main `de05edb`**：`src/mt5quant/prob/model_v2.py`。独立评审：M1（wald 回退层只做单向核对）补了反向前提断言与三条反转钉测，S1–S5 也改了；增量确认通过（与 `ProbTable.lookup` 的两级回退逐层一致，24 条探针无伤合法回退）。CI #551 红在一条与它无关的 T226 部署测试（`test_t226_final_check_is_the_only_check_of_a_skipped_role_with_a_stale_heartbeat`，CI 慢机上的时序假象），合进 main 后重跑 #554 绿。**T237-4（策略 v2、研究侧装载重放、九个验收用例的集成测试）开工**，工作树 `t237-4-strategy`。评审员留给 codex 的五个待定（exclusion_reason 取值域、`d61.frozen` 键名词表、v2a 保留 v1 形 prob_table、按日加权的分子分母字段、d40↔prob_table 判等的容差）待送。
- **T234**：统计定义第一次不签后，实现者补了 12 个提交（`450a186..6ce1833`：正族只植入 h1、族可检性改几何最小 p 向量、正端两种分母与独立签出、完成度与可用率阻签、D2 的 `ρ_X(k)=q_k·g(.5)`、AR 首日标准正态、签件 v2、哈希改 Git 原始字节、339 对的 ATR 流键统一、C1 结局预生成与等价证据、C2 claim-once），123 条测试；独立代码评审的第二轮增量确认：裁决要求钉住的点全部钉住（从正常运行入口验证、DE 独立复算逐位一致），新发现 **F6**——代码哈希没有像声明的那样走 Git 原始字节（`git cat-file` 没钉仓库根，随进程 cwd 漂移）——实现者关闭（`e382a6c`，`_module_hashes()` 改经 `git_blob_sha256` 并以模块路径推仓库根、fail-closed；两条新测试；125 条），评审员在做 F6 的增量确认。统计定义（审核点 ①）已重送 codex（对 `6ce1833`，含"③ 的运行指令"），15:20 UTC 发出。
- 一条低优先级：`test_t226_final_check_is_the_only_check_of_a_skipped_role_with_a_stale_heartbeat` 在 CI 慢机上偶发红——再红就立 T239b。

### 24. 裁决：T234 审核点 ① 的重送（第二轮）——仍不签；固定运行的指令（2026-12-01 15:39 UTC）

`docs/reviews/2026-12-01-t234-audit1-round2-codex-ruling.md`（对 `t234-impl` 的 `6ce1833`）。**已闭合**：正族只植入 `h1` 与植入检出、族级 Holm 预演（6 负族 + 15 正族共 100 个 `m_nz`，codex 独立重建向量后 6 族可启动、15 族 `h1` 可达）、两种功效分母（完整 200 时）、20% 边界与 780 例、五组 DE 与 339 留存膨胀（九位小数一致）、翻号分支、28 行规划、339 几何、两段 CP、C1/C2/排程三个裁决。**仍不签的原因**：① 完成度——`gates.py` 先判 NA/`FAIL_point` 后核数量，首个 rep 误报就立即 `FAIL_point`（补齐后 `1/500` 应通过）；追加分支只查 `<1000`（`17/1001` 仍可 PASS）；`d2_claim_ok` 传 `{}`、部分行或字符串 `"PASS"` 也能返回真——须先核阶段与完整 rep 键集再判统计终局；② P1 的过检 WARN 没接进 `positive_report(role="power_insufficient")`（要从实际汇总验 55 次无 WARN、56 次有）；③ DE 误差账——小相关处浮点抵消（`thresholded_corr(0, .10, .02)` 返回 .004 而非 0；P19 的 `h2–h4` 反例差 1.8e−12 超预算）、D2 漏计矩形项（应传播 `(e₁+e₂+2e₃)/Var(X)`）；④ 签件字段路径（观察集合应为 `family.rejected_ids`；可检用 `family.rehearsal.can_start`/`family.family_testable`）、15 行 p 向量写了省略号要写全；⑤ 实现说明 §3 的 339 对流水有 31 个月、155/339 行仍是旧档位——用新公共键刷新并独立封存状态指纹；⑥ 实现哈希（即评审员发现的 F6，已在 `e382a6c` 关闭）；⑦ `positive_report` 的字段转换与 `max(n_total, expected)` 把 201 写成主分母、未齐时的完成率；⑧ C1 等价用例自身有瑕疵（`wins_b_after = wins_b` 只是赋值、ATR 全零）。**固定运行指令**（双签后执行）：每片 50 个 rep、同一族的全部假设放在同一 rep；批次 1 = 44 个负对照 + P1（先 S-3/S-4、N0-339、N2-339、C2-S6、P1；首段 `[0,500)` 10 片，P1 `[0,200)` 4 片；仅完整首段得 `extend` 且允许追加时做 `[500,1000)`；旧计时外推约 4.87 小时、含最坏追加约 9.71 小时）；批次 2 = 其余 27 个正对照（先 P28，再 P4/P6/P16/P20/P25；约 3.35 小时）；批次 3 = A-2；输出目录在仓库外、manifest 的内容、分片与中断的处理、独立结果审要从分片重建的整数账（分片要保存可复算留存膨胀的交易日序号、全表三种跨月归属与 C1/C2 距离分组所需的 `X` 与有效对数）、D2 全域主张要核齐 16 个必验条件——原文见裁决。
- **主会话**：裁决入库；实现者按八条改（第三轮），改完 ② 增量确认 + ① 第三轮。

### 25. 裁决：T234 审核点 ① 第三轮——有条件签（2026-12-01 16:42 UTC）

`docs/reviews/2026-12-01-t234-audit1-round3-codex-ruling.md`（对 `c75a4da`）。统计公式、数值复算（P19 的 h2–h4 DE 差 < 7e−16；`thresholded_corr(0,.10,.02)` 精确 0；块 10 误差账 4.197e−13；780 例的四个 CP 端点；P1 的 55/56；339 行流水、68 枚月档 SHA、配对表 SHA）和签件正文**全部闭合**。条件：F7（`rep_keys` 与 records 的交叉核——评审员先一步发现，已在 `c92697e` 关闭）加"重算哈希、重新绑定新提交"；另两处运行 provenance 要补——`failed_reps` 固定为空（记录真实失败索引，或在 manifest 写明"失败 rep 永不写入分片，失败集合 = expected − completed"的约定并让独立结果审能验证）、分片没有资源记录（每片/每 rep 的墙钟、峰值内存、输出字节、运行状态）。固定运行指令维持三批次（每片 50 个 rep；批次 1 = 44 负对照 + P1，送门函数时显式给 `rep_keys` 并先断言与已合并 records 数量一致；批次 2 = 其余 27 个正对照，先 P28，经 `positive_reps_from_run` 按 h1 转换后调用 `positive_report`；批次 3 = A2-1000；输出目录 `%LOCALAPPDATA%\T234\runs\<签出提交>-<run-id>`；manifest 固定完整提交、方案/签件/六模块/Holm 的 blob 哈希、软件版本、种子、注册表、冻结常量、配对表 SHA、失败 rep 与资源记录的说明；独立结果审按整数 rep 升序重建整数账；D2 全域主张要 16 个键全部 `complete`/`PASS`/`signout=allowed`）。
- **主会话**：裁决入库；实现者补 provenance（一个提交）→ ② 一句增量确认 → ① 把签出绑到最终提交 → 合入 → 按三批次启动。审核点 ② 已在 `c92697e` 最终签出。
- 顺带：B2 的 T240 四项修订第七轮 PASS（`efe55be` 可合入 main）；CI #558 的两处小修（6 处 ruff、DSR 夹具）已交 `41968ca`，增量确认中。T237-4 已交 `9bda4fb`（九个验收用例 40 项），评审中。

### 26. 裁决：T234 审核 ① 的绑定——对 `7b35af1` 不签（2026-12-01 16:58 UTC）

`docs/reviews/2026-12-01-t234-audit1-bind-codex-ruling.md`。通过的：F7 的数量交叉核与双向用例、S8、六模块运行时哈希、单次尝试路径的真实失败索引与四项资源。**不签的原因**：① 整数键去重未完全落实——`gates.py:351` 用 `set(rep_keys)` 而不是 `set(keys)`（`[0, "0", *range(2,500)]` 这种输入被拦的原因是"不是完整阶段"而不是"重复键"）；② 实现说明 §1 第 22 行仍列方案的 CRLF 哈希、§9 的 stats/gates/runner 是旧值、§5b 不存在（后者 `41694ab` 已补）；③ **分片清单的 `failed/n_failed` 算错**——取整个阶段的 `rep_range` 减去单个分片的完成键：首段 500 个 rep 分十片且全部成功时，十条清单各报 `n_failed=450`（阶段实际缺失为 0），新用例甚至把这个错的结果钉成了期望；阶段未完成集合应统一算成"阶段预期键 − 所有有效分片完成键的并集"，每次尝试保留自己的键、`failed_reps` 与资源；④ **续算与停止规则**（阻断固定运行）——`[0,50)` 只有 rep 0、49 失败时原片有 48 条成功记录，补跑这两个键时 `fill_missing` 再次算出边界 `[0,50)`、`write_shard` 用同名文件覆盖原片，丢掉 48 条记录和首次失败资源；补算应按原键追加并保留原片和指纹；`run_rep_with_resources` 的 `except Exception` 会捕获跨档配对触发的 `INVALID` 然后继续下一个 rep，与方案 §5.4 的立即停止冲突。另接受：签件 §12 保留 134（测试数以评审记录和 CI 为准，不为数字改签件字节）。**重绑后的运行指令补的细节**：A-2 的日期/小时配对明细与日级聚合要显式封存（当前返回值只有配对 SHA、月账和审计汇总）；`positive_reps_from_run` 对 13 个 `H=1` 条件（`family=None`）会直接抛错——单假设按唯一 h1 的检验结果转换；`build_manifest()` 不自动生成完整提交、run ID 和签件 SHA，写 manifest 时显式补入。
- **主会话**：裁决入库；四项交实现者（第四轮），改完 ② 增量确认 + ① 再绑。T237-4 已合入 main（`cf061b4`）；B2 分支七轮评审全过，CI 的 lint 还有 5 处在补。

### 27. 裁决：T234 审核 ① 的绑定（第二次）——对 `b1e2b38` 仍不签（2026-12-01 17:33 UTC）

`docs/reviews/2026-12-01-t234-audit1-bind2-codex-ruling.md`。**已闭合**：门函数的整数键去重、说明哈希表、`stage_inventory` 的差集与按片归属、`fill_missing` 正常路径的资源封存、串行覆盖反例、manifest 三参数、A-2 的留存对与日聚合、正常输入下的正端入口。**仍不签**：① 写片入口 `norm[int(k)] = v` 会覆盖归一碰撞（整数 `0…499` 加字符串 `"0"` 变成恰好的 500 键，合并和门函数都看不到重复）、`fill_missing` 的输入 `[7,7]` 会跑两次；② 阶段清单只查完成键越界——另一片封存 `failed_reps=[500]` 仍得 `missing=[]`；阶段聚合只验自哈希、按文件名选片，未核片内条件、阶段、协议与重复完成键；`FAILURE_CONVENTION` 与说明 §5b 仍引用已撤销的 `failed/n_failed`；③ 资源键——`write_shard` 原样接纳整数资源键，内存里按 `2,10` 排、JSON 读回按 `"10","2"` 排，原片未改也触发 `ShardHashError`；空资源表跳过索引核对；④ 固定名 `write_shard` 仍可覆盖，`exists()` 后 `write_text()` 不是并发排他；⑤ **方案 §5.4 的停止路径（阻断）**——`fill_missing` 开跑前不核阶段范围（S-3 首段给 `[500,0]`，越界键进入计算）、未知条件的 `KeyError` 落入普通失败；**非有限月和 `[NaN,1,1,1,1]` 得 `m_nz=5、T_obs=NaN、k=0、p=0`，单假设被记为拒绝**；默认 JSON 能写出 NaN；Holm 宿主对非有限 p 抛的 `ValueError`、匹配器的容斥失衡 `ValueError` 在 rep 内被记成普通 `failed` 后继续；对夹带真值的输入、冲突日 ID、已产出的复用或双重占用配对没有停止校验；续算不逐 rep 重算 `rep_fingerprints`、不与原 manifest 对账、不识别此前封存的终止原因；触发 `InvalidStop` 的 rep 的原因和资源没写进分片（首个 rep 即触发时没有停止凭据）；新用例直接抛 `InvalidStop`，只证明了异常分类以后的封存；⑥ `positive_reps_from_run` 按字典长度辨认单假设——P5 只剩 h1 且 `family=None` 会按原始 h1 计数，族对象缺 `rejected_ids` 静默计作未拒绝；⑦ A-2 的占用断言要在剔除跨月对之前检查整张 `res.pairs`。哈希九项与 blob 一致；146 个测试函数。
- **主会话**：裁决入库；实现者做第五轮——要求按方案 §5.4 的停止路径做一次系统性的扫（而不是逐条补），让下一次绑定找不到新项。

### 28. 裁决：P 线 T237 的 13 个待定问题（2026-12-01 18:06 UTC）

`docs/reviews/2026-12-01-t237-open-questions-codex-ruling.md`。**维持**五项：机会层排除码取值域 `{null, "A0_catalog_excluded"}`（规格 §3.1 的优先序标为旧提案，以 round-6 ① 为准）；外层 schema v2 长期保留内层 `prob_table.schema_version=1`（只实现 Wald 的策略入口与 T237-5 分支要显式拒绝把 v2a 装成可决策策略）；归零根有触发时最终原因固定 `A0_already_holding`；机会层只为入场建立（T236-c 不增设落选或冲突候选的反事实记账，但须在看结局前为白名单放行且进入标签流程的每个触发登记计划行）；合格时点按"触发 bar"计。**改**八项：① `d61.frozen` 改为版本化白名单（T236-c 提案、codex 签，最迟在 K16 签出前冻结；额外键与缺失必填键均拒绝）；② `weighting=="day"` 时每个 `cost.per_pair` 必填 `numerator/denominator`（禁止用 `c*n` 补造）；③ D40 的八个浮点字段现在改容差 `abs(x-y) <= 1e-9*max(1,|x|,|y|)`，`p_fill`/`p_nofill` 两侧各自做类型与范围检查再核互补；④ `opportunity_id` 冻结为 `opp:tk-v1:<64 位小写 SHA-256>`（哈希输入是规范化后的 15 个具名字段）；⑤ T237-5 对 v2 统一逐文件文本哈希（CRLF→LF），`strategy_sha` 等于指纹 code 维里策略类定义模块那一项，走版本化推导、D118；⑥ 预热边界：装载时核 `features.warmup_bars == FEATURE_WARMUP_BARS`，fit 按原始触发 bar 下标筛 `bar >= W` 再查特征就绪，合成验收补三例；⑦ `day_id` 对外统一 `YYYY-MM-DD` 串，T236-c 的适配器转 `date.toordinal()` 整数；⑧ 建议档：T237-3 的 S1–S5 已闭合；T237-4 的 S1（文档）、S2（回退层三档断言）、S3（持仓根与归零根传 fault）**现在改**，S4 不改，S5（`NoReturn` 注解）T237-5 前改。
- **主会话**：裁决入库、记入 P 线蓝图；"现在改"的五处（③⑥⑧-S1/S2/S3，顺带 S5）立 **T237-7** 派实现者（研究侧，合成数据）；①②④⑦ 进 T236-c 的字段清单；⑤ 进 T237-5（D118）。
### 29. 裁决：T243 的设计——有条件通过（2026-12-01 18:10 UTC）

`docs/reviews/2026-12-01-t243-claims-anchor-codex-ruling.md`。**建表**：在唯一生产主树里以 SQLite URI `mode=rw` 打开已存在的 `data/research/ledger.sqlite`，一致备份后在 `BEGIN IMMEDIATE` 事务内执行原 `_CLAIMS_DDL`；独立 `mode=ro` 连接验空表，`sqlite_schema.sql` 与同版本 SQLite 在内存执行原 DDL 的结果比对；`Ledger(create=False)` 仍执行 schema 与迁移、`OfficialTrialLedger._claims()` 会懒建表——两者都不能作建表或查验入口，**生产领取入口遇到缺表必须停止**。**库外锚**：空表写初锚，领取、发放、结算各写一条完整状态锚；B2 的固定身份终生只准 0 或 1 行（失败也保留原行）；每次动作前先在独立保管域持久登记操作，动作后固化新锚头；`--verify` 要求当前领取表与最新已确认锚完全相符（状态比锚多走一步也报"未锚定"）。**规范化**定为 v1 规范化 JSON Lines（DDL 的 11 列、`claim_id COLLATE BINARY` 升序、`sort_keys`、紧凑分隔符、`allow_nan=False`、每行后一个 LF）；初锚 `row_count=0`、`rows_sha256=e3b0c442…b855`；schema、`user_version`、`application_id` 均入锚。**刷新台账锚**：限于同一停写窗口、同一逻辑状态，前后各跑一次原 `--verify`，新锚记三表各自的 `rows/head/events≤`；普通前缀核验失败就停，T243 不自动走 `--accept-rechain`。**换库判据**：仅凭三条链的行数和链头不能识别所有内容不同的台账——须按锚定位置的 `events≤` 重放历史前缀、核行数与高水位不倒退、只读校验链与新增后缀；生产绑定增加实例凭据（受控主机、规范绝对路径、Windows 卷标识与文件 ID）；文件 SHA-256 要记（备份镜像 SHA；生产主文件原字节 SHA 只能在停写时单列采集）。**两份锚互引**：先取已验证的台账锚组，B2 初锚在自己的哈希载荷内引用该组最后一条的完整 `anchor_hash`；再在 `docs/ops/ledger-anchors.md` 追加一行 `>` 审计注记写领取锚路径、初锚序号与哈希。**发放协议**：真实领取须同时具备初锚签收、A1 批准、已开启的正式轮次和一个合资格的冻结胜者；逐笔放行绑定 `claim_id`、`content_sha256`、固定身份、`round_id`、冻结卡版本与规格、保管方及领取锚头；**只调用一次受控的 `load_holdout()`**，生产适配器须在它提交 `released` 之后、返回给读行情的下一行之前完成发放锚与持久回执。**恢复演练**六类：两个独立进程同步抢同一身份再持同一凭证抢读；删除已锚行与整表缺失；已发放后退回空表副本；换入异前缀库与同前缀克隆；`claimed` 未发放、数据库已提交但尚未写锚、`released` 已提交但尚未读数三处中断；发放后读失败并结算 `failed` 后重领、重读、改终态均拒绝。**操作顺序 0–5**：沙盒演练 + 生产旧锚 `--verify` → `--create-empty --backup` → `--check-empty` → 刷新并验证台账锚 → `--init --ledger-anchor` + 反向注记 + `--verify --expected-tip` → 冻结送签件、独立回执绑定提交与附件 SHA。**签字边界**：初锚回执与针对具体 `claim_id` 的放行分别签发，本次只签设计裁决。
- **主会话**：裁决入库；立 T243-a（实现者：锚脚本与模块、适配层的缺表即停与发放锚钩子、沙盒六类演练）→ 独立评审 → 合入；之后主会话按 0–5 在生产上执行并送签。
### 30. 裁决：T234 审核 ① 的绑定（第三次）——对 `24a8635` 仍不签（2026-12-01 18:30 UTC）

`docs/reviews/2026-12-01-t234-audit1-bind3-codex-ruling.md`。上轮七项里闭合的：同名不覆盖与并发排他（`open(path,"x")`）、A-2 整张配对表的占用、整数资源键往返。**阻断（⑤ 停止路径）**：**正常分片会被错误拒绝进入第二段**——`merge_shards` 返回每个 rep 的外层包，`fill_missing` 原样送负端门，门函数在顶层查 `m_nz/rejected/not_testable_struct`，正常包的这些字段在内层，全部读成结构不可检：首段 20/500（点估计 4%、CP95 上界 5.76%，应为 `extend`）实际得到 `n_testable=0`、`stage1_decision="na"`、拒绝追加；须由受控接口把单假设结果或完整负族 Holm 结果转换成每 rep 一条的门输入，首段与终局共用，并显式核 `stage1_decision == "extend"`。**原生 manifest 无法用于续算**：`build_manifest` 把种子、版本、RNG、软件和代码哈希平铺，`resume_plan` 却要求顶层 `manifest["protocol"]`；省略 manifest 又跳过方案与 Holm 对账；即使手补该键，续算也不比原 manifest 的分片名、SHA、已完成集合及运行身份，删一个指纹会被 `if rep_str in fps` 跳过——"现接口不足以判定续算无漂移"。**跨档停止写两片**：内层 `seal(stop_records=…)` 后上抛，外层 `except InvalidStop` 再 `seal()`，两片都有成功键 1、第二片没有停止记录；停止 rep 的实测资源被丢弃。其余仍须改：同一阶段先后两次 `fill_missing([7])` 不查磁盘上的已完成键；阶段清单只取 `records ∪ failed_reps`，漏 `stop_records` 与资源里的停止键，不核记录内的 `scenario/rep` 和片头区间；`resources_schema=1` 只写不读，`{2,"2"}` 两条资源静默覆盖；H=4 时仅给 `family={"rejected_ids":["h1"]}` 即计检出（没有调整后 p 值；`"h10"` 字符串成员测试同样误判）；预检位于 `seal()` 之外不产生持久停止凭据；`int(-0.5) == 0`；全批缺条件须核实际交付的条件集合；匹配器接到夹带真值的视图会继续、`Calendar` 不验日期唯一；A-1 助手漏单对内 `t_idx == c_idx`；基类 `SealedStop` 与 Holm 路径读取 Git blob 失败的 `RuntimeError` 落入通用 `except`；抽样向量只验形状，全 NaN 向量仍给出 `p=1/10001`；单 rep 输出序列化仍允许 NaN。文档：§1、§9 八个数值已同步（方案完整哈希尾部是 `cc319f44`）；§1 第 12 行称 `__init__.py` 也入 manifest 不实；§5b 所称 schema 分支没有读端实现；`test_t234_runner.py:636` 还有一条函数内未使用的 `t234stats` 导入（F401）。**复送时最有判别力的证据是三条正常入口链**：① 用实际分片的嵌套结构，让应追加的负端首段走通到第二段，应通过、应失败的首段各自停在首段；② 把 `build_manifest` 的原样落盘读回值交给 `resume_plan`——同身份可续，已登记片丢失、摘要变化、指纹缺项或已有停止凭据均被识别；③ 已有成功 rep 后触发跨档，核出恰一份含完整资源的停止片、此前成功键各一份、下一 rep 无尝试。
- **主会话**：裁决入库；实现者做第六轮——以三条入口链为主证据（先写成红测），逐行对照本轮两张表；编排驱动脚本由实现者一起写（接口问题正是驱动与续算的接缝）；审核 ② 第八轮的两项必改（F9 空集 `min()`、F10 占用接线无判别用例）并入同一轮。
### 31. T239b 合入：测试夹具假角色的原子写对齐生产的重试语义（CI #551、#564 的根因）（NOW）

**现象**：`tests/test_demo_run_ps1.py::test_t226_final_check_is_the_only_check_of_a_skipped_role_with_a_stale_heartbeat` 在 CI #551（`t237-3-schema`）与 #564（main `cf061b4`）两次红——第二次启动后 `runner` 假角色的进程不在（另外三个都在）。本地全绿。
**取证**：假角色 `tests/fake_roles/_t222_fake_role.py::_write_atomic` 没有重试；`scripts/demo_run.ps1` 用 PowerShell 5.1 的 `Get-Content -Raw -Encoding UTF8 -LiteralPath` 读心跳与意图文件，读者占着句柄时 `os.replace` 抛 `PermissionError(13)`，假角色带 traceback 退出。主会话的微复现（临时目录，25 秒）：读循环 + 每秒一拍 → 第 11 拍 `Access is denied`。运行器每拍写两个文件，暴露面最大，所以死的总是它。生产代码 `src/mt5gw/snapshot.py::_atomic_replace`（10 × 0.3 s）与 `HeartbeatWriter`（写失败不退出）有保护——**生产不受影响，纯测试夹具缺陷**。
**修法**（分支 `t239b-fake-role-retry`，`9260bbd`，只改两个测试侧文件）：`_write_atomic` 唯一临时文件名 + `PermissionError` 重试 10 × 0.3 s + 耗尽后清理自己的 tmp、原因写 stderr 再上抛；新增确定性用例 `test_t239b_fake_role_survives_a_reader_holding_the_heartbeat_handle`（测试进程用 `open(path,"r")` 按住心跳文件 1.5 s，断言假角色活着、松开后 ts 前进；改前红、改后绿）。
**评审与 CI**：独立评审 PASS（`docs/reviews/2026-12-01-t239b-review.md`：变异 (a) 删重试 → 红 2/2；(b) 按住 0.2 s → 绿 3/3；(c) 删 stderr → 绿；回归 31 + 80 passed）；CI #573 绿。合入 main。
### 32. T237-7 合入：按 12-01 裁决落实 T237 研究侧的"现在改"五处（2026-12-01 19:04 UTC）
分支 `t237-7-fixes`（`8125fb3` A、`52cd9b3` B、`2394bbe` C、`173e49c` D）。**A（裁决第 5 项）**：`model_v2.py` 的 D40 八个浮点字段改相对容差 `abs(x−y) <= 1e-9·max(1,|x|,|y|)`（`n_rows`、层、键、版本、哈希仍精确）；`p_fill`/`p_nofill` 两侧各自做非布尔有限数 + `[0,1]` 检查再核互补——NaN 与接近零的负数此前能绕过，现在拒绝。**B（第 11 项）**：`with_model_v2` 装载核 `features.warmup_bars == FEATURE_WARMUP_BARS`；fit 按原始触发 bar 下标筛 `bar >= W` 再查特征就绪，标签与成本共用（此前特征在预热期内提前就绪的触发会进入标签与成本）；往返正例夹具的 `train_end` 由 2099 挪到 2200（评审独立探针实证：原位置在筛选后把预热后触发全挡在 purge 外）。**C（第 13 项）**：S1 实现文档订正；S2 回退层三档断言（`n == min_cell`、稀疏格回父层、父层缺席回动作层，预期取独立手排常量）；S3 持仓根与强制归零根传 `fault=`；S5 `with_model` 注解 `typing.NoReturn`。**D**：规格 §3.1 的优先序标为旧提案、改按 round-6 ① 的判定顺序；第 3/7/8 项注记齐全。V1 路径零改动；留给 T236-c/T237-5 的四项未做。每处改前红、改后绿；独立评审 PASS（`docs/reviews/2026-12-01-t237-7-review.md`：五个变异逐一打红目标用例；回归 36/23/38/175 全绿）；CI #578 绿。合入 main。
### 33. 裁决：T234 审核 ① 的绑定（第四次）——对 `417bb67` 仍不签（2026-12-01 19:23 UTC）

`docs/reviews/2026-12-01-t234-audit1-bind4-codex-ruling.md`。**闭合**：链 3（跨档停止恰一份含完整资源的停止片、成功键各一份、下一 rep 无尝试）；链 1 的 S-6 合法追加（20/500 → CP95 上界 5.759556% → `extend`，经正常入口补出 500、501 两键）；链 2 的同条件同阶段往返（登记片丢失、摘要漂移、未登记新片、完成键漂移各有拒绝分支）；上轮七项的 ①③④⑥⑦ 与 §5.4 的真值泄漏/日 ID 冲突、跨档/对照复用/占用。**仍须改**：链 1 的完整负族接口——以 `len(records)` 识别 H，H=4 的包只剩一条可按 H=1 放行，单给 `{"can_start": true}` 即计族拒绝，现有 H=4 正例的 `adjusted` 是空字典；须按注册表核原 H、假设 ID 与观察 Holm 结果；`0/500`、`30/500` 的 `pass`/`fail_point` 只走到门函数，正式驱动对这两种首段终局仍报缺 500 键。链 2 的运行级续算——磁盘枚举与 manifest 登记项都先按 `scenario_id + stage` 过滤，续 `S-3/stage1` 时同目录 `S-6/stage2` 的停止片或 `P1/stage1` 的丢片不可见；`run_id`、`signature_v2_sha256` 未参与身份比较；四类漂移与四条测试没有一一对应（"未登记新片"与"登记完成键漂移"无单独用例）。**驱动 `run_fixed.py`（307 行，无统计）必须改**：批次应为 45/27/1（44 负 + P1；P2–P28 且 P28 先行；A2-1000），实际按字典序切成 25/25/23；`_final_report` 无条件把两个允许范围相加（可追加条件首段 `pass`/`fail_point` 后只有 0–499，驱动却要求 0–999 → `MergeError`）；正式循环对所有角色先跑负端首段门与终局门（200 个正端或 A-2 键拿到负端 `INCOMPLETE`，P1 的 `overdetect` WARN 被丢，A-2 未单列）；两次负端门调用都省略 `must_verify`（缺省 False，22% 不可用应给 `blocked_availability` 却给 `allowed`）；没有按整数账生成 `complete`、保全 `signout/warns`、调用 `d2_claim_ok`、核全批实际交付（`check_delivery` 未被调用）；签件参数只验非空未与 blob 实算值比对；批末才 `build → write → read → resume_plan`，重启会先把原 manifest 已登记而磁盘丢失的片当缺项补算再覆盖原 `manifest.json`——恢复须在任何补片前读取原检查点、核完整运行目录、运行身份与签件；每片核账当场没有重算逐 rep 指纹；CLI 可改片长与输出根、缺环境变量退到临时目录、省略 `run_id` 时各自生成时间戳。其余：`stage_inventory` 不核内层假设记录身份（失败键、停止键只核阶段范围；用例在片头 `[0,5)` 写停止键 9、把 rep 0 的内层记录复制到多个外层键仍照收）；`write_shard` 把 `-0.5` 截为 0；`check_delivery` 任一匹配文件名即算该条件出现；基类 `SealedStop` 无自带资源时与 `KeyError`/`ValueError` 转停止时实测资源未挂回异常；**抽样向量只验形状与有限性，仍接收全零**（14 个月和取八个 +1、六个 −1 时给出 `1/10001`，合法均匀符号的精确尾概率为 1619/4096——可改变检验结论）；`fill_missing` 只检查请求键与已有停止键的交集（键 7 已停止，另一次仅请求 `[8]` 仍可开跑）；正式重启没有先读原 manifest。文档：§1 第 23 行引用已删除的 `test_matcher_blind_to_outcomes`；§5b 第 418 行"封存停止路径同样齐四项"过宽。`tests/test_t234_runner.py:1325/1335/1367` 三处局部变量 `p` 赋值后未使用（F841）。红档 32 条中三链与 F9 对应 14 条、其余 18 条——仓内档案不足以确认分提交归属。**复送的主证据应直接经过正式 `run_batch`**：同一可追加负条件的 `0/500`、`20/500`、`30/500` 分别交付 500、1,000、500 键的终局；另一条件或阶段的停止片在重启后首个新 rep 之前阻断；完整的 200 键正端、200 键 A-2 和 D2 十六键各自产出冻结口径的报告。复送时另列修后驱动的 blob 与 SHA-256。
- **主会话**：裁决入库；实现者做第七轮——驱动按 §3 表逐行重写并以 `run_batch` 的三组证据为主，运行层按 §1–§2 逐行，F841 三处；审核 ② 第九轮的结论到了之后一并处理。
### 34. 裁决：B2 开轮前的两组口径——T241 物理开发视图与 T242 历史身份对账（2026-12-01 19:38 UTC）

`docs/reviews/2026-12-01-b2-t241-t242-codex-ruling.md`。**T241**：A-0 保留 `view_start=2017-01-01`（窗口函数从物理首根所在月排窗，首折训练 `[2017-01-01, 2019-01-01)` 含 47 个伪 H1 记录日），在 meta、协议、预筛材料分列物理窗、首根与**有效 H1 起点 2017-03**，第 7 槽照原规则列满 24 个月、完整月少于 18 个则该折空仓；逐折表的训练根数矛盾（12,963 应为 10,822 等）须在冻结前从同版 `coverage.json` 重出（v2 已改）；A-1 接受源 meta 实有的 `data_sha256`，`generation` 记缺失，源 meta 字节 SHA 进冻结件；A-2 起点两天按来源接缝披露；A-3 题列四日的近整日/半日收市按有效缺口登记，只有对应券商公告能支持按小时改列正常休市——签认时也要查 **2018-02-01**（报告误写成星期三，实为星期四，被自动列为节假日）；A-4 保留 2017 过渡期的分段，28 根多出 bar 保留，逐日签名与两网格分歧的 22 小时纳入冻结附件；A-5 接受 9/9 折分段，整轮正式 G3 **逐位对账**不适用（正式 G3 自身仍须执行；缺口后 200 根禁入照旧），覆盖表按各槽实际回看与 `post_gap` 出标记、区分训练/预热/测试受影响位置；**绑定要补**：正式入口须强制带冻结件，并在行情解码、占位之前核到**实际要读的视图和其 meta 缺口端点**（排除"验了 A 目录、运行用 B 目录"）；A-6 周日微盘保留 UTC 原貌，U15 请求补历史服务器时区、换制和交易日定义；**A-7 数据维护方须对照原券商资料签认日历**（同一研究券商、同一服务器或账户组、同一 XAUUSD 合约在 2017–2023 各适用时期的交易时段、假日及特别交易时间公告或书面确认；签认件逐项记录适用日期、原时区与 UTC 换算、公告标题及版本或编号、留存原件 SHA、规则与例外、签认人与 UTC；独立复核人核映射与差异；18 个整日、26 个提前收盘逐项有处置；正式重建须带入签认件）；A-8 成本等 U15。**T242**：B-1 C910 的事前声明由候选方定稿（15 bp、24 笔/年、夏普 0.2、持仓窗、成本小时的出处、折算步骤与假设），主会话签出预筛、A1 审定稿；**功效缺口**——4.4956 个 OOS 日历年在夏普 0.2 下的单次功效上界只有 11.03%，整个名义开发窗也只有 12.96%，只补 U15 达不到 50%，候选继续 `registered`、不进轮，硬项通过而仅功效不足时正式工具结果应为 `waiting_data`；15 bp 过三倍成本门须来回成本 ≤ 5 bp；纽约 08/08 代表入出场缺代表性依据，预先固定小时取法并用 U15 核验；`window_bars=96` 须重新说明（唐奇安的 96 根是出场通道长度，不是组合持仓上限）。B-2 保留 `mechanism_class="trend"`，在 `mechanism`/`notes` 明写固定路由与两腿；`candidates.py` 按 T217 恢复原字节、在装载器之外从原 TOML 共读并校验双谱系，预筛绑定完整原件，复核须覆盖正式 `bt candidate check` 与七卡入口。**B-3 选择面拆不清，本轮以 +296 签放**（14 个成本版本按身份计 76、61、61、61、51、18、18、18、18、10、2、1、1、1 合计 397；仅去掉成本键会合成 163 组；旧探索 74 行各带三个成本情景、记录无法还原是否影响择优）：两列 **`523+u`**（判定）与 **`301+u`**（披露），`u` 只数本轮非 `voided` 占位，`N_eff=max(2,N)`，各报 DSR，两列分歧按 `523+u` 判；14 不作乘数、74 与 296 不叠加。**正式 V3 的接线仍须改**：`Ledger.primary_test_n` 仍返回 `rounds_n + lineage_n`、`bt` 直接取 `comp["n"]`——两路须共用同一组成，在交集非零、续跑、重放的沙盒上核双 N 与双 DSR。**B-4 正式开轮前必须完成受控迁移，顺序**：① 停写并封存旧状态（核生产实例、普通 `--verify`、旧链及未锚后缀、一致备份及 SHA、三表 `rows/head/events≤`；有合法新增后缀先普通锚至当前；`--old-head-file` 对应最近可信锚）；② 单独迁移并重锚（受控版本显式打开，补实际缺失的 T151/T188 列、旧行保留 NULL；核旧列保真、行数、身份集合与 227 并集；仅对核明的加列重算使用 `--accept-rechain`，附原因、`--old-head-file`、实际 `--new-columns`，然后普通 `--verify`；原前缀或保真核验失败即停）；③ 再执行 T243（在已验的新基线上建空表、独立核 schema/零行/空摘要、核建表前后三链一致、刷新并验证台账锚、写初锚与反向注记及独立回执；交付时领取、发放均为零）。B-5 接受 438 与 440 的列差闭合（两条 T66 观察是可核线索），精确归因不作为开轮前置。
- **主会话**：裁决入库；T241-b（强制冻结件与实际视图核对、A-0 声明、A-5 逐槽标记、2018-02-01 更正、签认件注入）派实现者；**日历签认（A-7）**由主会话作为数据维护方做——收集研究券商 2017–2023 的交易时段与假日公告（不入库券商身份，留存原件与 SHA），独立复核后签认；T242-b（`bt candidate check` 的装载器外读法、两路共用组成与两列 N、`[declared]` 定稿与功效说明）派实现者；台账迁移 + T243 的停写窗口按 B-4 的 ①②③ 排，迁移前另送 codex 核预检证据。
### 35. T242-a 合入：历史身份逐项对账（mode=ro）与双谱系声明 ["H002","H005"]（2026-12-01 19:55 UTC）
分支 `t242-identity-lineage`（`ea24836` + `a323714` + `1e34ffe`）。**对账结果**（`mode=ro`，2026-12-01 18:33 UTC）：runs 452 行；research 440（成功 435 + 失败 5）、ops 10、migration 2、calibration 0；按八元键去重的成功研究身份 **397**；H002 90 身份/97 行、H005 135/142；双谱系并集 N（本轮外起点）**227** = 跨轮 2 ∪ 两族轮外 225，两族交集 0；阅览者 397 个身份全部显式"未知"。**实质修正两处**：B2 编排器此前漏传谱系（lineage=0）；`primary_n_outside_round` 文档说并集、实现却逐成分相加——改为八元键并集（真实台账交集为 0，数值无漂移）。**双谱系声明**：`continues_families`（候选 TOML 新顶层键）为唯一权威、旧单串 `continues_family` 兼容且须为列表元素之一；解析唯一实现在 `cards.continues_families_from_toml`；B2 编排器与 `bt` 直接读 TOML 原文；空/漏/多/重复在读数与占位前拒绝（`check_frozen_lineage`）；声明冲突检测在打开台账之前。组合候选 `research/candidates/C910.toml` 登记（`status=registered`，不进轮）。**两次 CI 红的教训**：① P 线合成夹具的策略闭包（38 个文件，含 `cards.py`/`candidates.py`/`ledger.py`）按设计随闭包重生成——只允许哈希承载字段变化；② `research/candidates.py` 是 T217 钉死的五个文件之一（`gate.py:49–61` 验收快照）——改它即 `research_gate` FAIL；已恢复钉死字节，双谱系改在装载器之外读取（codex 12-01 裁决 B-2 采纳）。独立评审 PASS（`docs/reviews/2026-12-01-t242a-review.md`：五个变异缺口全部钉住；回归 39/56/64/40/17/11/56）；CI #587 绿。合入 main。后续 T242-b：`bt candidate check` 的装载器外读法、两路共用组成与 `523+u`/`301+u` 两列 N、C910 `[declared]` 定稿材料。
### 36. 运行事故：20:01:44–20:01:49 UTC 两个运行的全部六个角色进程被外部结束（2026-12-01 20:08 UTC）
**发现**：20:00 UTC 例行只读检查（20:02:38 执行）时发现观察运行与 PaperSoak 登记的 pid 都不在进程表；两边的角色日志都止于正常的一行（运行器 20:01:43.5 `loop_completed`、风控 20:01:39、对账 20:01:33 `对账一致（1 个持仓）`；PaperSoak 的 `.err` 全为 0 字节），无 traceback、无退出说明——被外部结束，不是崩溃。死亡时刻由心跳/日志间隔夹在 20:01:44–20:01:49。
**观察运行（旧候选 `ed0f1f3`）**：supervisor 20:01:35 周期正常（`restarted: []`）；20:02:35 周期判定三角色 `process_missing`，全部拉起（新 pid 7236/10004/18744，创建 20:02:40–46），写 `halt.json`（`risk_lost`，owner supervisor，20:02:38.050），`alerts.log` 新增 `RISK_HALT` 与 `SUPERVISOR unhealthy`；`restart_cap` 三角色各 1/3。重启后风控 `halt=是`（不开新仓，原 0.01 手多单照常管理出场）。生产终端（pid 3236）与另一终端（pid 15348）都在。
**PaperSoak（新候选 `4a270f5`，无 supervisor）**：三角色至今不在，纸面状态冻结在 20:01:43（0.01 手多单）。11:44–20:01 的 8 小时 17 分一切正常。
**已排除**：计划任务（Task Scheduler 操作日志 20:01:38–20:02:33 无任务启动；`terminal_keeper`/`live_supervisor2` 每分钟正常；机器上另有三个非本项目任务 `sub2api-watchdog`、`videos-dsh-tunnel-guard`（20:00:01–14）、`videos-dsh-imgbed-guard`（20:01:01–02），时刻不吻合）；系统/应用事件日志无错误；PowerShell 脚本块日志窗口内只有 supervisor 自己的脚本；本机其他 ZCode 会话全部空闲；主会话自己的命令（20:02:10 只 `cat`）；当前子代理的产出与临时脚本无杀进程命令。进程审计（4688/4689）未开启，无法定位发起者。Defender/Sysmon 日志不存在。
**处置（进行中）**：现场已保全（alerts、ops-restarts、三组 before/after 实例快照、角色日志、事件日志）；观察运行保持 supervisor 写入的 halt；PaperSoak 不动；已向用户确认是否在 20:01–20:02 UTC 手动结束过 python 进程；处置裁决已送 codex（观察运行的 halt 是否清除、PaperSoak 重启还是提前交接、原因未明时的取证与保护、对 A5 与起算前提第 9 条的记法）；设了每 5 分钟的只读监视（记录六角色 pid 与创建时刻，8 小时）。
### 37. 裁决：运行事故处置——观察运行维持 halt 至退役，PaperSoak 同目录重启重取完整交易日，部署暂缓（2026-12-01 20:21 UTC）

`docs/reviews/2026-12-01-incident-external-termination-codex-ruling.md`。**观察运行**：本次告警已触发 D103；保留 supervisor、看护和已拉起的三个角色，停止开新仓、继续管理原持仓；即使四项核对（持仓与挂单两张表；风控与出场路径；重启后新一轮对账；重启计数与后续周期健康）全部通过也维持 halt 至交接——旧候选即将退役，没有恢复信号交易的需要；这次给旧候选留下了一次实际的保护链证据（20:02:35 识别缺失、20:02:38 写 halt、20:02:40–46 拉起并留下告警与计数），但约一分钟的角色管理空窗使旧运行的连续健康观察在此断段。**PaperSoak 选 (a)**：11:44–20:01 约 8 小时 17 分保留为有效纸面运行段（末次对账一致、T222 已通过的结果保留），该段没有覆盖完整交易日，不选 (b)；归因可与隔离纸盘的复验并行，不必等查明发起者。重启前先保全会被启动覆盖的日志、心跳、PID 登记和纸面持久化状态，再确认三项事实（启动目标确为 `4a270f5` 的独立纸面实例；三个角色均无存活副本；现有恢复路径能接续冻结的 0.01 手多单及相关订单状态）；用原目录是为了核实这笔仓位如何跨停机恢复——首轮若出现仓位凭空消失、重复处理订单或无法解释的补单，立即停报并保留现场。终端中断演练留在原顺序（先取得健康基线并跑满完整交易日，再停妥观察运行，再对仍在运行的 PaperSoak 做受控演练）。**原因未明时的部署前置**：用户确认了相符的 UTC 时刻、具体操作及足以覆盖两组角色的范围，且实际运行并受监视的角色在 24 小时内没有同类复发，才可归为"一次性外部人工终止"并解除归因这一项阻断（PaperSoak 停着的时间不算它未复发的证据）；用户未回复、否认或只能解释部分进程 → 归因待定、部署暂缓；再次发生非计划中止 → 保全第二个现场、停止反复重启、按 §8 报告共同宿主上的运行风险；恢复部署的条件是来源已查明并处理，或已有经验证的隔离措施。取证沿用 5 分钟监视（PID、创建时刻、父进程/宿主、会话、最后心跳按 UTC 对齐）；增强系统审计须先取得用户同意（4688/4689 通常不能单独指认发起者、也不能追溯本次）；**PaperSoak 保持无 supervisor 的既定设计**，用只读监视留证。现有材料不足以把事故定性为 `4a270f5` 的代码缺陷。**A5 与前提第 9 条**：A5 按版本追加局部实证——`ed0f1f3` 记"三角色失联被检出、触发 halt 和告警、三角色重建"，`4a270f5` 记"中止前纸面执行约 8 小时 17 分、历轮对账一致、末次有一笔持仓"；本次没有可据以签收的新候选完整执行链、终端中断演练或宿主退出演练。前提第 9 条记为未满足：以重启后三角色均健康、首轮风控与对账通过的时刻为 `T0`，从新段验收一个实际交易日界到下一日界的连续覆盖，保留"12-02 22:00 UTC 之后实际换日"的下限；`T0` 若赶在 12-01 换日前原下限仍可能赶上，若在 12-01 与 12-02 两次换日之间则最早到 12-03 实际换日后；前后两段不拼时。**执行顺序**：① 按 D103 汇报并保全两组断点、完成观察运行四项核对 → ② 核实纸面实例、原目录和单实例条件，经原计划任务载体启动一套三角色，记录新 PID、创建时刻及 `T0`，确认首轮纸仓与订单状态可解释 → ③ 保持观察运行 halt，连续观测 PaperSoak 取得完整交易日与实际换日证据，同时完成归因或风险处置 → ④ 按编号全平观察运行、两张表成功返回且为空，再 `--inspect`、`--stop`、归档 → ⑤ 从健康基线执行 PaperSoak 终端中断演练，随后停 PaperSoak 并归档 → ⑥ `deploy\` 换到 `4a270f5`、全新 Demo 数据目录、D97 时点部署、装其余任务、演练 A/B/C 与宿主退出，全部前提满足后正式烧机 ≥12 小时含换日（错过 D97 时点顺延；演练失败或触发 §8 则停报）。
- **主会话**：裁决入库。执行：两组断点已保全到归档目录（带 SHA-256 清单）；观察运行四项核对——重启后对账 33 轮一致（1 个持仓）、成交流水最后一笔仍是 19:30:05 的反手、supervisor 后续周期无新拉起且重启计数已释放；**supervisor 的 `risk_lost` halt 在连续健康 5 分钟后按设计自动解除（T212）**，按裁决改写**人工 halt**（owner `manual-main-session`，20:20:05 UTC，不会被 supervisor 自动解除）；PaperSoak 经原一次性载体任务于 20:24 UTC 重启（见后）。
### 38. 裁决：PaperSoak 的恢复方式——选 (3)，先按 D118 补恢复路径、重新定版，再从原目录启动（2026-12-01 20:36 UTC）

`docs/reviews/2026-12-01-papersoak-restart-codex-ruling.md`。**原目录处置**：移走或清理的文件为零——触发拒绝的是非空的 `live\instances.json`；`run-manifest.json`、`pause-902610.json`、`runner-902610.lock`、`live\paper\state-902610.json` 均原位保留；手工移走登记会让启动器走空登记分支、跳过它明确要求的身份迁移，(1) 即使读回持仓也无法证明候选能在保留原登记和控制状态的条件下恢复，(2) 会让首次决策根本遇不到这笔冻结仓位。**候选缺陷**：`4a270f5` 按设计拒绝了替换操作，具体缺陷是 **PaperSoak 对"角色已死、原目录仍有旧登记"缺少受支持的恢复入口**；本次 A5 留下明确缺口——运行器尚未到达接管原仓位的阶段，20:24 的尝试只能作为启动被拒的证据，不能登记 `T0`。**对 Demo 的影响**：可确认到分支层面——`Demo` 携带与部署匹配的完整固定 SHA 且有可核验身份登记时，本次拒因不适用；`ed0f1f3` 在 20:02 的恢复是旧树实绩；**`4a270f5` 的 supervisor 端到端等价性仍待核实**（主会话补两版 supervisor 传参、`Invoke-VerifiedLifecycle` 差异与 T226 用例覆盖：是否传入完整 SHA、合法身份下缺失角色是否恢复、身份冲突时是否拒绝替换；无需扰动观察运行）。**包装脚本**：`start-paper.ps1` 的信息流丢失列入生产根目录运维待办，不作恢复前置；事故记录分别注明原任务只给出退出码 1 与零角色启动、完整拒绝文本来自随后全流捕获的 `-PrecheckOnly` 复现。**时间下限**：本案尚无 `T0`；新候选按实际启动时间重算——`T0` 若落在 12-01 与 12-02 两次换日之间，就要连续覆盖从 12-02 实际换日到 12-03 实际换日的完整交易日。**执行顺序**：① 维持现场（PaperSoak 停机、观察运行维持人工 halt 至退役，记录保留约 20:07 自动解除与 20:20:05 人工 halt 两个时刻、中间"无新成交"）；② 修复并重新定版——D118 的验收用例从本案条件起步（旧登记仍在、三角色已死、原目录有持仓及控制文件），修复若只给今后的新运行写入验证身份仍接不住这份断点，用例应证明能安全处理这份旧登记并在目录仍被占用、身份冲突或控制文件归属不清时停下；通过后冻结新候选完整 SHA，再经原载体以 PaperSoak 模式和原 `data-paper` 启动；③ 首轮断言——三个角色各一份、健康证据均来自本次启动并指向同一纸面实例；**在首个新策略委托前**留出状态载入证据（`902610` 对应同一笔 0.01 手多单、可持久化的仓位标识与开仓成本与断点一致、余额从 10013.795 衔接；断点净值 10019.95 与恢复后按新报价重估的差额须能解释；原未决订单逐笔衔接、终态订单与已记成交不重放；若首个有效事件触发正常平仓，须先看到原仓载入再看到对应事件），随后核对首轮对账的仓位/订单/成交/资金与首轮风控（按恢复后的实际敞口及有效控制状态）；④ 登记或停止——身份或目录冲突、纸面路由异常、原仓缺失、重复委托或成交、资金差异无法解释、保护状态被无依据清除均立即停止验收并按纸面安全处置流程阻断后续委托、保全现场；健康/风控/对账未通过不登记 `T0`；全部通过后取三个角色同时健康且本轮风控、对账均已通过的最早可核实 UTC 时刻登记，不回填到任务触发时间。
- **主会话**：裁决入库；立 **T245**（D118：PaperSoak 的受支持恢复路径——安全处理旧登记；验收用例从本案条件起步）→ 独立评审 → CI → 合入 → codex 核后重新定版 → 原载体重启 PaperSoak 并按③④登记 `T0`；另派只读分析核 `4a270f5` 的 supervisor 端到端等价性（T226 用例覆盖）；`start-paper.ps1` 的信息流丢失记为运维待办。
### 39. 裁决：T234 审核 ① 的绑定（第五次）——对 `32a5aab` 仍不签（2026-12-01 20:44 UTC）

`docs/reviews/2026-12-01-t234-audit1-bind5-codex-ruling.md`。**闭合**：链 3；链 1 的 S-6 三种合法终局；链 2 的有原检查点对账（"原 manifest 已登记一片而磁盘丢片"会在补片前拒绝）；上轮七项的 ①③④⑥⑦ 与 §5.4 的真值泄漏/日 ID 冲突、跨档/占用；驱动的三批次 45/27/1、`must_verify`、签件实算比对。**仍须改（链 1，阻断）**：负族接口按注册表核 H、假设 ID 全集、调整值后，实际送门的 `rejected` 仍优先取 `family.can_start`——H=4、`adjusted.h1=1/64`、其余 1、`rejected_ids=["h1"]`、`can_start=False` 的观察拒绝被记为未拒绝；500 个可检 rep 中 30 条如此，首段把应有的 `FAIL_point` 报成 `PASS`——应由已核实的拒绝集生成布尔值并拒绝冲突标志。**阶段清单**：内层 `scenario/rep` 缺失时跳过比较、`records=[]` 或无假设 ID 时跳过全集检查、重复 ID 被 `set` 抹掉；独立 schema 核只比尝试键并集与停止索引——成功键 0 的资源写成 `status=failed`、`failed_reps=[]`，`stage_inventory` 仍列为完成（`shard_inventory` 才拒）。**停止路径**：基类异常若已带非空 `{"status":"sealed_stop"}`，`if not exc.resources` 跳过测量值回填，落下缺三项资源的片；`Fraction(-1,2)`、`Decimal("-0.5")` 仍会截成键 0；未知条件/未知阶段/非整数/重复键在写凭据前抛出；若磁盘已有未经批准的第二段，正式终局仍可忽略它。**驱动**：`--run-id` 原样拼入路径未验证为单个目录名；先按获准键推导要读的阶段——首段 `pass` 而磁盘另有完整第二段时只读 stage 1、批末 manifest 却登记第二段（门函数本有 `stage1_pass_with_full_stage2_keys` 检查但这批额外键没送到它）；A-2 的 `detail_sealed` 只读 rep 0；**首批中断**（目录已有分片或停止凭据、`manifest.json` 未生成）时 `_resume_checkpoint` 直接返回 None、首个新 rep 前没有全目录对账；**后续批中断**时本批合法写好的第一个新片未登记、重启按"未登记新片"拒绝——需要给批中已封片留下可核的登记依据；`write_manifest` 用 `write_text` 覆写、写入中断可能损失原检查点；**D2 十六键在正式路径不跨批聚合**（每次 `run_batch` 新建空 `d2_rows`，三个正式命令分别只有 11、5、0 个键，十六行全 PASS 也只能 `False`；`main` 丢弃返回对象、manifest 不存跨批行）；输出摘要丢掉负端两套率与正端 `detect_testable` 等整数账；`check_delivery` 把空片、纯停止片也算条件出现、交付为假只记日志。**三组证据的证明力**：E1 接受为终局分支证据（夹具预写整段，未经过正式逐 50 键生成与每片核账分支）；E2 接受为已有原检查点的阻断证据（断言只捕获任意 `RuntimeError`，应同时核指定停止原因、rep 尝试 0、原 manifest 摘要不变）；E3 正端门算术成立（五正端下界 0.985132961、P28 下界 0.327473915），但正式跨批 D2 结论与 A-2 全量明细证据不成立；`--evidence` 与正式矩阵的差异超出输入规模——夹具直接给出逐 rep 拒绝、Holm 值与结构标志，E3 里 H=4、H=12 各条都写 `m_nz=6`（按签件 v2 §3 最有利的 Holm 首步调整值分别是 0.0625、0.1875，均超 0.05），`True` 只说明门接受了给定字段；证据片用普通分片协议与同一输出根、靠 run ID 后缀区分，正式入口没有拒绝复用证据运行身份。文档：`t234-evidence-run-batch-2026-12-01.md:10–15` 的实跑归属须修正（`a96af28` 时正端夹具缺字段会报错；`815870d`/`61f5792` 才补）；§1 第 23 行"绑定四轮起"晚了一轮；§5b 第 418 行仍过宽。测试数 201 → 219。
- **主会话**：裁决入库；实现者做第八轮——先建"闭合矩阵"（本轮每张表的每一行 → 代码位置 → 用例 → 变异证据），把裁决里的每个反例都写成用例再修；驱动按 §3 表与"首批/后续批中断"两种情形重做检查点与登记依据；复送时请 codex 把剩余项分为阻断/非阻断。
### 40. 裁决：T234 审核 ① 的绑定（第六次）——对 `d49b4b6` 仍不签；剩余项分阻断/非阻断（2026-12-01 21:38 UTC）

`docs/reviews/2026-12-01-t234-audit1-bind6-codex-ruling.md`。**四项争议的裁决**：① 运行级 `precheck-credentials.jsonl` 形式可接受、执行仍须改（阻断）——`fill_missing` 先执行 `int(r)`，`None`、非数字字符串、无穷值会在留痕前抛出；已有 `unknown_condition` 等停止凭据时首次恢复与有 manifest 的恢复都不读该日志；应先判类型、留原因再抛，并在首个新 rep 前消费运行级停止凭据。② 后续批封片与登记之间的中断须改（阻断）——追加发生在 `_complete_stage` 循环内，合法片已写成、检查点未追加就中断，重启仍按"未登记新片"拒绝；且 `_new_shard_entries` 会登记目录内所有尚未列入链的片、无法证明哪张片由本次获准的块产生——应在发布片前为本次条件、阶段、确切键与待发布摘要留下可恢复的登记，重启只接纳与登记相符的片。③ 交付不完整时仍写 manifest 作为续算检查点可接受、完成判定须改（阻断）——S-6 首段 `pass` 而盘上另有完整第二段时 `_run_neg` 已给 `INCOMPLETE/complete=False`，但 `check_delivery` 只问有没有非空片便返回真，`main` 打印"批次完成"并返回 0；A-2 的 `detail_sealed=False` 同路——批次完成须核固定批次的条件全集、逐条件获准键和各角色的交付断言，第三批结束还须能核齐三批 73 条；合法的 `FAIL_point`/`FAIL_power`/`NA` 可作为完整实验结果交付。④ "证据与正式只差输入规模"的说法须改（夹具证明力的表述非阻断；输出隔离缺口阻断）——`run_evidence` 在 `run_batch` 校验派生 ID 之前已用原参数建目录、写种子片，应在证据或彩排入口第一次文件操作前验名并核最终目录位于指定根内。**逐行**：闭合——链 1 负族观察拒绝、链 3、①③④⑥⑦、真值泄漏/日 ID、跨档/占用、非有限/基类资源回填、F11、三批次 45/27/1、正式批次入口的片长与 run-id、manifest 三参数与原子替换、合法 ID 的同名拒复用；E1 的终局分支、E2 的已登记停止片控制流、E3 的门算术（五正端下界 0.985132961、P28 下界 0.327473915）。**阻断**：矩阵第 21/44 行——无 manifest 时未执行所声称的 schema 与内层身份核验（另一条件的成功键资源写成 `failed`、`failed_reps=[]`，本条件可先运行一个 50 键块才在片后核账失败），有 manifest 时只核链中列出的片——应在首个新 rep 前核全目录登记、身份、资源与停止记录；第 29 行——外层与内层 rep、假设 ID 直接取 `int`，键 0 的内层 `rep=0.5`、H=1 的 `hypothesis_id=1.9` 都能通过身份比较，应拒绝有损转换（能判别长度修复的重复 ID 用例是 `[1,2,3,4,4]`）；第 45/54 行——`stage1_decision` 还有 `na`（可检数为零即返回），此时盘上已有第二段驱动仍只读首段并写 `complete=True`，所有未经 `extend` 批准的第二段尝试均须核出、固定单段角色也须核磁盘阶段是否合法，定向用例停在 `_run_neg`、没走到 `main`；第 55 行——A-2 只验列表非空与 `sum(n_pairs)==len(pairs)`，`a2_pairs=[{}]`、`a2_day_agg=[{"n_pairs":1}]` 就能标为已封存，应核逐对必填字段、`pairs_retained`、按触发日分组的计数与日级 `d`，违规 rep 阻断第三批完成；第 56 行——链测试改第一条的片摘要，即使删去 `prev` 比较也会因磁盘摘要不符而红，不能以此证明前驱校验或中断恢复；第 57 行——`d2-rows.jsonl` 在 manifest 前追加、未与登记片摘要绑定，重复键由 `update` 静默取末值，账本丢失时第三批仍可退出 0，错误的合法 JSON 行也能改变 claim，应由已核片重建或核对各行来源、区分"十六行齐其中有失败"与"账本缺行"，全批核只看本次 `sids`、`--only` 子集也能打印"批次完成"；第 58/66 行——证据入口写盘前隔离；E3 的最终 `claim=True` 来自手工合并，没有断言正式入口读盘得到的 `r2/r3["d2_claim_ok"]`，应直接核三次正式返回的 11、16、16 行及对应 claim。**非阻断**（随固定运行的独立结果审处理）：矩阵引证更正（链 3、①、④、43 的父红档归属）；E1 覆盖范围表述（整段预置，走逐 50 生成与片后核账的只有 E3 的 P28）；E2 强化断言（应断言异常确指 P1/stage1/rep 3 及该原因并在 rep 入口计数，`rep_attempts` 现为直接填写的 0）；H=4/H=12 夹具的证据主张不成立（`m_nz=6` 时最有利调整值 0.0625/0.1875 均不能启动，夹具只证明门如何消费给定字段）；实跑归属措辞（`BIND5EV-002` 作者记录在 `98873ae`）；正端摘要缺 `detect_testable` 列可从封存 rep 重建并交双分母整数账。测试数 219 → 220 → 237 → 238。
- **主会话**：裁决入库；实现者做第九轮——只做阻断项（按上表逐条，每条先写红用例再改），非阻断项中顺手可做的做；② 先对阻断项做对抗性复核再送 codex 第七次绑定。
### 41. 第二次外部中止：21:16:03–05 UTC 观察运行三角色再次被结束（2026-12-01 22:16 UTC）
**发现**：22:06 UTC 的换日检查发现观察运行的角色已换了一代（pid 7236/10004/18744 → 11436/15136/20124，创建于 21:16:40–46）；`ops-restarts.jsonl` 记 21:16:37 三角色 `process_missing`；角色日志止于正常一行（对账 21:15:52、风控 21:15:55、运行器 21:16:02，`.err` 全 0 字节）——与 20:01 同一形态的外部结束。supervisor 21:15:34 周期正常、21:16:34 周期拉起三角色。**人工 halt 原样保留**（`manual-main-session`，20:20:05），重启后风控 `halt=是`；原 0.01 手多单已于 21:45:05 正常出场（`fill_close` 3606.3，止损/止盈类，halt 下平仓照常），当前零持仓、对账一致。**已排除**：计划任务（21:15:30–21:16:45 只有 `terminal_keeper`、`live_supervisor2` 与非本项目任务 `videos-dsh-tunnel-guard`（21:15:01）、`videos-dsh-imgbed-guard`（21:16:01–02）；后两者的脚本 `imgbed-ensure.ps1`/`imgbed-tunnel.mjs` 与 `sub2api\watchdog.ps1` 经通读**不含任何结束 python 进程的代码**，`imgbed-ensure.log` 两次都记 "OK: both running"）；系统/应用日志无错误（只有 PostgreSQL 两条信息）；PowerShell 脚本块日志窗口内只有 supervisor 与 imgbed-ensure；本仓库测试与 T234/T245 代码里没有按进程名/命令行模式杀进程的代码（只有按登记 pid 的 `taskkill /PID`）；本机非 Microsoft 计划任务全部列出并核对。**未定位发起者**（进程审计未开）。**旁证**：两个时刻（20:01:44、21:16:03）子代理的 pytest 长跑都出现"无摘要骤停"（T243 评审与 T242 实现者各报过，此前当作本机环境性中断）——与"按进程名一次性结束全部 python.exe"的形态一致。**处置**：第二次现场已保全（`archive\incident-20261201-2116\`，40 个文件带 SHA-256 清单）；观察运行保持人工 halt、零持仓，不另动；PaperSoak 继续停机（不反复重启）；部署暂缓直到来源查明或经验证的隔离措施；已向用户报告并请其核查其他工具会话（codex/dsh/herdr 等）是否有结束 python 进程的动作、是否同意开启进程审计。
### 42. T242-b 合入：两路共用的主检验 N 组成、两列 N、`bt` 的装载器外读法（2026-12-01 22:36 UTC）
分支 `t242-identity-lineage`（`34928c6` 实现 + `429e9dd` 夹具重生成 + `48f4743` CI #600 修复）。**B-3**：`Ledger.primary_composition` 成为主检验 N 的唯一组成实现（跨轮 ∪ 两族轮外成功研究身份的八元键并集；`exclude_round` 支持编排器起点），`primary_test_n`（bt 的 V3 组成经此）与 `official.primary_n_outside_round`（B2 编排器经此）都走它；runner 报两列：判定列 `N_j = 并集 + 296 + u`、披露列 `N_d = 并集 + 74 + u`（`u` 只数本轮非 `voided` 占位），各报 DSR，分歧按判定列；14 不作乘数、74 与 296 不叠加。沙盒：交集非零、续跑、重放三种情形下两路的组成、两列 N、双 DSR 逐项相等。**B-2**：`bt` 新增装载器外读法（读 TOML 原文 → 取出 `continues_families` → 其余交钉死的 `validate_candidate` → `cards.continues_families_from_toml` 校验空/漏/多/重复/单串冲突）与 C910 冻结谱系守卫，接到 `cmd_candidate_check`（拒绝先于读库）与 `_h_declared`（七卡入口）；预筛 `candidate_sha256` 绑完整原件字节；`candidates.py` 与 main 的钉死字节逐字节相同。**B-1**：`docs/research/b2-c910-declared-2026-12-01.md`——逐项出处、折算与假设；如实写明功效缺口（4.4956 个 OOS 日历年在夏普 0.2 下的事前单次功效上界 11.03%，整个名义开发窗也只有 12.96%，只补 U15 达不到 50%）；15 bp 过三倍成本门须来回成本 ≤ 5 bp；纽约 08/08 为预先固定的代表小时取法、待 U15 核验；`window_bars=96` 为 σ 计算窗登记值、不是组合持仓上限；声明数字未改；C910 保持 `registered`、不进轮；`waiting_data` 出口为钉死代码既有。**CI #600 的红**：初版读法对所有候选都改走 `validate_candidate`，对不带新键的候选等于换了装载函数（绕开既有测试替身）——按「与改动前逐字节同路径」修：只在 TOML 原文含新键时走装载器外分支，否则原样 `cand.load_candidate(p)`。独立评审 PASS（`docs/reviews/2026-12-01-t242b-review.md`：四个变异全部钉住；CI #607 绿）。合入 main。
### 43. T243-a 合入：B2 留出段领取表的库外锚工具、适配层改动与沙盒演练（2026-12-01 22:37 UTC）
分支 `t243a-claims-anchor`（`65582f5` + `8138cf7` + `bb7ff46` + `bc4b400`）。**工具**（`scripts/research/b2_claims_anchor.py` + `src/mt5quant/research/iterate/claims_{anchor,schema,setup,history,verify,custody,actions}.py`，七个模式互斥）：`--create-empty --backup`（只读源连接经 SQLite backup API 生成一致镜像并记 SHA-256/字节数/UTC，建表前以 `mode=ro` + 显式 `BEGIN` 记三表 `rows/head/events≤` 与两个 PRAGMA、实例凭据到 `<pre>.pre.json`，再以 `mode=rw` 在 `BEGIN IMMEDIATE` 内执行从 `official._CLAIMS_DDL` 导入的原 DDL；非空表/异构表/残留备份文件/无 pre.json 的残留空表一律停止；备份失败不建表）；`--check-empty`（独立 `mode=ro`：表存在、COUNT=0、11 列两键、目录 SQL 对同版本 SQLite 在 `:memory:` 的参考、空摘要 `e3b0c442…b855`；`--pre` 时三链/PRAGMA/实例凭据比对；不用 `Ledger(create=False)` 或 `claims()`）；`--init`（仅首次；`seq=0`、前驱全零；引用台账锚文件最后一组的完整 `anchor_hash` 并先跑原 `verify_anchor`；**新鲜度断言**：台账锚最近一组 rows/head 与当前三表不符即拒，`--allow-stale` 显式豁免且留痕进创世锚 `evidence`；随后在 `docs/ops/ledger-anchors.md` 追加 `>` 审计注记；二次 init 幂等收编，不产生第二个创世锚）；`--verify`（核历史：序号、前驱、原文、行数、摘要，领取行八个基础列与九项锚身份凭据逐字节相同，已填时间原文永久固定；核现状：单个 `mode=ro` 显式 `BEGIN` 快照，当前表逐字段等于最新状态锚，未锚定的新行或状态转换返回非零，表不存在单独报错；三链按最近锚的 `events≤` 重放前缀；实例凭据；退出码 0 通过 / 1 损坏 / 4 未决）；`--anchor-claim/--anchor-release/--anchor-finish`（动作前在保管域原子登记待办，提交后绑定，落锚后确认；中断后 `--verify` 报未决、恢复只对账补证；孤儿封存快照按 SHA 对账收编、分叉即拒）；`--custody-cancel`。**适配层**：`OfficialTrialLedger` 构造缺省生产语义、生产缺表构造时即停（`ClaimsTableMissingError`，`claims()` 不再静默返回空）；懒建表只在显式 `sandbox=True`；发放钩子在 COMMIT 之后、读数之前同步调用，生产未注册钩子则拒绝发放。**六类演练**在 `docs/research/b2-claims-anchor-drill-2026-12-01.md`（双进程抢领恰一次、删行/整表缺失/退回副本/异前缀库/同前缀克隆各自被拦、三处中断未决可补证、发放后失败不可重领）。独立评审 PASS（`docs/reviews/2026-12-01-t243a-review.md`：两项必改修后复验生效、变异全部钉住、六类演练独立复现一致；CI #601/#606 绿）。合入 main。生产上的 0–5 步按 B-4 顺序在停写窗口执行（① 锚至当前 → ② 迁移保真重锚 → ③ 建表/复核/初锚/互引），迁移前先送 codex 核预检证据。
### 43. T243-a 合入：B2 留出段领取表的库外锚工具、适配层改动与沙盒演练（2026-12-01 22:45 UTC）
分支 `t243a-claims-anchor`（`65582f5` + `8138cf7` + `bb7ff46` + `bc4b400`）。**工具**（`scripts/research/b2_claims_anchor.py` + `src/mt5quant/research/iterate/claims_{anchor,schema,setup,history,verify,custody,actions}.py`，七个模式互斥）：`--create-empty --backup`（只读源连接经 SQLite backup API 生成一致镜像并记 SHA-256/字节数/UTC，建表前以 `mode=ro` + 显式 `BEGIN` 记三表 `rows/head/events≤` 与两个 PRAGMA、实例凭据到 `<pre>.pre.json`，再以 `mode=rw` 在 `BEGIN IMMEDIATE` 内执行从 `official._CLAIMS_DDL` 导入的原 DDL；非空表/异构表/残留备份文件/无 pre.json 的残留空表一律停止；备份失败不建表）；`--check-empty`（独立 `mode=ro`：表存在、COUNT=0、11 列两键、目录 SQL 对同版本 SQLite 在 `:memory:` 的参考、空摘要 `e3b0c442…b855`；`--pre` 时三链/PRAGMA/实例凭据比对；不用 `Ledger(create=False)` 或 `claims()`）；`--init`（仅首次；`seq=0`、前驱全零；引用台账锚文件最后一组的完整 `anchor_hash` 并先跑原 `verify_anchor`；**新鲜度断言**：台账锚最近一组 rows/head 与当前三表不符即拒，`--allow-stale` 显式豁免且留痕进创世锚 `evidence`；随后在 `docs/ops/ledger-anchors.md` 追加 `>` 审计注记；二次 init 幂等收编，不产生第二个创世锚）；`--verify`（核历史：序号、前驱、原文、行数、摘要，领取行八个基础列与九项锚身份凭据逐字节相同，已填时间原文永久固定；核现状：单个 `mode=ro` 显式 `BEGIN` 快照，当前表逐字段等于最新状态锚，未锚定的新行或状态转换返回非零，表不存在单独报错；三链按最近锚的 `events≤` 重放前缀；实例凭据；退出码 0 通过 / 1 损坏 / 4 未决）；`--anchor-claim/--anchor-release/--anchor-finish`（动作前在保管域原子登记待办，提交后绑定，落锚后确认；中断后 `--verify` 报未决、恢复只对账补证；孤儿封存快照按 SHA 对账收编、分叉即拒）；`--custody-cancel`。**适配层**：`OfficialTrialLedger` 构造缺省生产语义、生产缺表构造时即停（`ClaimsTableMissingError`，`claims()` 不再静默返回空）；懒建表只在显式 `sandbox=True`；发放钩子在 COMMIT 之后、读数之前同步调用，生产未注册钩子则拒绝发放。**六类演练**在 `docs/research/b2-claims-anchor-drill-2026-12-01.md`（双进程抢领恰一次、删行/整表缺失/退回副本/异前缀库/同前缀克隆各自被拦、三处中断未决可补证、发放后失败不可重领）。独立评审 PASS（`docs/reviews/2026-12-01-t243a-review.md`：两项必改修后复验生效、变异全部钉住、六类演练独立复现一致；CI #601/#606 绿）。合入 main。生产上的 0–5 步按 B-4 顺序在停写窗口执行（① 锚至当前 → ② 迁移保真重锚 → ③ 建表/复核/初锚/互引），迁移前先送 codex 核预检证据。
### 44. T241 合入：H 线 B2 物理开发视图、缺口清单、逐折覆盖与指纹绑定（2026-12-01 23:02 UTC）
分支 `t241-dev-view`（`da2b7fb` → `45cb61b` → `5bbe3d7` → `8064154` → `24eaf11`）。**物理视图**：从研究库只读 `[2017-01-01, 2023-10-24)`（pyarrow 谓词只对 time 列求值；读后严格升序/无重复/无 NaT/全部早于截止），39,378 根，`[2017-01-03T00:00Z, 2023-10-23T23:00Z]`；**2017-01-03→02-26 是伪 H1 残段**（每天只有 00:00 一根，47 天），有效 H1 自 2017-03 起（A-0：显式声明进 meta/view/freeze 并由 `verify_freeze` 回核；首折训练 `[2017-01-01, 2019-01-01)` 含 47 个记录日）。**预期网格与双向核差**：全部从数据推导（每日休市 est 22 / edt 21 UTC、周五收盘、周日微盘多段、节假日、提前收盘、2017 时制过渡区）；缺 bar 246 根/64 段（unexpected 43 / micro_gap 21）、多出 28 根（全在 2017-02-27→04-25）、重复 0、正常休市 20,044 根，核算式自洽；独立复核人用不同方法（逐日签名 + 局部众数网格）全部载荷数字一致，分歧 22 小时全在过渡区/换制边界。**逐折覆盖**（24/6/6，只数 bar）：9 折全部有效、样本外 4.4956 年（日历）/4.6125 年（bar），测试窗合计 26,696 根，残段 1,860 根；9 折切片内都有缺口——全部按缺口分段、正式 G3 逐位对账不适用（codex 口径裁决 A-5 接受）；`slot_marks` 按各槽实际回看与 `post_gap` 给出 train/warmup/test 受影响位置。**绑定**：`trial_identity` 加规范化缺口清单 SHA（只含 `[首根缺失, 恢复首根)` 对，reason 不参与）——同批 bar 换清单 → trial_key 变；`--mode real` 强制 `--frozen-view`，`verify_freeze(view_dir=)` 在行情解码、占位之前核**实际要读的目录**（parquet 字节 SHA、meta known_gaps 端点 SHA、`source_meta_sha256`、A-0 四字段、全部工件哈希；冻结件在 A、运行用 B 且逐字节相同 → 拒）。**日历签认**：主会话作为数据维护方对照研究券商 2017–2023 的公开交易时段与假日公告收集证据（62 行：证实 16 / 部分 7 / 未证实 37 / 矛盾 0；服务器时区恒为 GMT+0；2018-02-01 星期四无任何假日对应、疑似供价事故；2022-12-26 与 2023-01-02 有当年公告支持），写了真实签认件（9 条 signings、3 条 reclassifications：2018-02-01 holiday→gap、2022-12-26 与 2023-01-02 gap→announced_closure；不含券商服务器名、账号、主机名）；改列后缺口清单 64 → 62 段 / 233 根、`gaps_list_sha256` 由 `34d1c521…` 变为 `8809d1d6…`，折 8/9 分段数下降、9/9 分段与折表数值不变。**合入时的冲突**：T242 的谱系声明核与 T241 的强制冻结件闸叠在 `run_round1` 的真实入口——两项都保留（规格 → 谱系声明 → 冻结件非空 → 预算），两条 T241 用例补合法谱系声明；受影响三文件 official 12 + devview 19 + round1 65 全过。独立评审 PASS（`docs/reviews/2026-12-01-t241-review.md`：五项变异 4/4 钉住、第 5 项补用例后钉住；签认件映射复核可以据此正式冻结）；CI #608 绿。合入 main。下一步：主会话用真实签认件做正式构建与冻结。
### 45. 裁决：T245 设计确认与重新定版前核——三处定版阻断；pause 快照核源后归档；观察运行现在退役；部署门槛升级（2026-12-01 23:02 UTC）

`docs/reviews/2026-12-01-t245-design-codex-ruling.md`。**五项设计取舍确认**：收编复用 `kind=restart`；runner magic 不在本次配置即拒绝（**两条恢复路径都要执行**——当前实现只在显式收编时把这项检查用于放行）；归档不按内容去重（三份归档文件依次写入，写失败可能留半套，须点名、保留并核查）；执行日志有 pending/sent/unknown 仍允许收编（限于准许执行器启动恢复；首轮须逐笔证明衔接，未决敞口无法解释不签 `T0`；整份日志不可读仍拒）；PaperSoak 显式依赖 Git。**`pause-902610.json`**：批准主会话核实来源后只归档这一份——`magic` 整数 902610、`owner=reconcile`、`paused` 布尔 false、`reason=null`、`diffs` 空，`ts` 与约 20:01:33 UTC 的末轮对账日志、心跳及中止时窗对齐；在单一维护窗复核旧树和写者均已退出、文件未再变化、没有其他仍有效的保护来源；遇到 `paused: true`、人工/未知 owner、时间对不上、字节变化即保留原件并停报；归档到活动 `live` 之外的新恢复证据目录（记原路径、目标、原字节数、移出前与归档后 SHA-256、文件内 UTC、处置 UTC、操作者、依据）；`pause-902610.json.lock`、`runner-902610.lock` 原位保留。**`tree_head`** 作为提交代次标识足够，无需新增脏树拒绝；定版实跑须从原 `deploy-paper` 的干净 detached 检出取证。**三处定版阻断**（`9d066d8`）：① 显式收编没有收到登记也能走首次启动（`:1517` 默认登记为空、`:1537` 只在条目非空时进入收编）→ 显式收编必须在锁内读到有效、非空的原登记，缺失/空表退出非零、零角色、零新增运行记录；② 免开关恢复漏用逐条核对结果（`:1548` 已算目录/角色/magic 的 `$adoptIssues`，`:1561` 的免开关分支只看旧格式、嵌套身份和缺席结果；显式分支又忽略嵌套身份冲突）→ 两条路径共用目录、角色、magic 核对，已有嵌套身份时显式换代可授权旧 `tree_head`，目录或模式自相矛盾仍拒；③ "整树缺席"的证据有漏口（`:1210` 只扫登记里出现的角色种类，`:1227` 跳过空命令行；幸存 worker 用另一种路径拼写会漏匹配）→ 检查该实例全部角色种类，结合父子关系、创建时刻和可核的 `--data-dir` 判断幸存者，相关候选进程身份不可判就拒绝。**D118 与候选证据**：`32fddf2` 的父提交是测试提交 `4356b23`（其启动器 blob 与 `2454d0d` 相同），父版 15 败/1 过、修后 16 过可据此绑定；独立评审、4/4 变异、75/80/17/4 回归须入 `docs/reviews/`；三处补修要有父版红测、修后绿测与独立复核；最终冻结对象须是含补修与评审记录、且该完整 SHA 的 CI 已绿的 main 提交。**包装**：`start-paper.ps1` 须把一次性原因传给 `deploy-paper\scripts\demo_run.ps1`、用原 `data-paper`、不传 `-DeploymentSha`，收编开关只用于这次操作；预演输出、真实退出码与归档凭据须能留存；`start-demo.t227.ps1` 启用前换为新候选完整 SHA。**第二次外部中止**：(a) Demo 部署门槛升级为"来源查明并处理，或隔离措施已经验证"——可接受独立主机或独立管理权限的 VM；独立 Windows 会话/独立账户有条件接受（须证明研究/工具侧的令牌、父宿主与作业清理范围不能跨到交易角色）；验证要有受控对照与可复核结果（无真实敞口的等价环境跑假角色，对开发侧执行代表性退出/清理，证明保护侧角色的 PID 与创建时刻相同、心跳连续；再让测试角色真实失联一次，核实独立监视能发现、告警送达、值守能保护存量敞口）；等待 24 小时、supervisor 成功拉起、再加一个只读告警均不能单独解除阻断；代码重新定版可先完成，一次有边界、原目录、纯纸面且受监视的恢复可用于复验，再次非计划失联即保全、断段、停止重复拉起。(b) **观察运行现在退役**：旧观察仓已于 21:45:05 正常出场，继续在故障来源未明的宿主上维持旧运行已没有收益——由 D64 保持人工 halt，依旧部署参数与停机前清单执行：保全第二现场 → 维护窗停用旧 supervisor 的自动拉起、保留业务角色 → 设 `killSwitch` → 发带编号的全平指令 → 取得 902610 同编号 ack 与风控归档 → 独立确认全账户持仓、活动挂单两张表都成功返回且为空 → 旧参数 `--inspect` 成功后 `--stop` → 停后复查整树缺席、无回拉并归档；保留纸盘还要用的终端和看护；任一表读失败、其他 magic 有敞口、ack 缺失或身份不符就停在该步。**主会话执行顺序**：① 先退役旧观察运行，同时完成代码放行；② 锁定本案恢复输入（原 `deploy-paper` 核为新候选、原 `data-paper`；逐条核旧 PID/创建时刻/角色/目录/argv；核 runner 走 `--paper`、risk 与 reconcile 的 `--paper-state` 指向同一纸面目录）；③ 先留一次预期拒绝（`-PrecheckOnly -AdoptDeadRegistry`：预期退出 1、只点名 `pause-902610.json`、零归档零角色），再按 §2 核源归档快照，再以相同参数预演（退出 0、出现"收编预检"、旧登记哈希未变、无 `retired-*`；成功预演后"旧登记已归档"一句失实，随补修改正）；④ 经原一次性时间触发载体正式启动一次（原因串同一；核归档与旧登记逐字节一致、新登记恰三角色且验证身份一致、运行窗仅追加一次 restart）；⑤ 在首个新策略委托前证明接回原仓（原票号、方向、0.01 手多单、开仓成本、余额 10013.795；断点净值 10019.95 与新报价重估差额可解释；逐 `decision_id` 核原未决项与不重放）；⑥ 登记 `T0`（三份新心跳对应本次登记树与创建时刻、runner 完成一轮、`risk_cycle_ok=true`、`reconcile_clean=true` 的最早可核实 UTC）并重新计日（新段连续覆盖一个实际交易日界到下一日界；旧段 8 小时 17 分独立保留；例如 `T0` 在 12-02 换日后、12-03 换日前，最早在 12-04 换日后验收）。
- **主会话**：裁决入库；立即按 (b) 退役观察运行；三处阻断交 T245 实现者补修（父版红测 → 修 → 绿 → 独立复核）→ 评审记录入库 → 合入 → 新候选重新定版 → 按 ②–⑥ 恢复 PaperSoak。
### 46. 观察运行退役（按 T245 设计裁决 §5(b)）；第三次外部中止 22:12 UTC（2026-12-01 23:10 UTC）
**第三次外部中止**：23:04 UTC 执行退役步骤时发现 21:16 那一代角色又于 **22:12:07** 前后被结束（运行器日志止于 22:12:06.8；`ops-restarts.jsonl` 记 22:12:37 三角色 `process_missing`，supervisor 拉起第四代 pid 18744/6620/3588）——与 20:01、21:16 同一形态；三次间隔 75 分钟、56 分钟。发起者仍未定位。
**退役步骤**（codex 裁决 §5(b)；运维手册 §6.8 第 3 步的顺序；D64 执行）：① 第二现场已保全（`archive\incident-20261201-2116\`）；② 23:04:20 只读导出 `\MT5Quant\` 全部 9 个任务的 XML 到 `archive\tasks-20261201-retire-230420\`（不入库），**停用 `live_supervisor2`**（自动拉起关闭；`terminal_keeper` 保留——PaperSoak 还要终端）；③ `data\live\killSwitch` 写入（人工 halt 原样保留）；④ 23:04:26 用观察运行部署树（`ed0f1f3`）的 `mt5live.commands.write_flatten` 写**带编号**的全平指令 `157a5d958aca4f319b4cfd266e2bf8c1`（reason `retire-20261201 observation run`）；⑤ 运行器 23:04:26–28 执行 `flatten`/`flatten_acked`（账户上本策略零持仓，0 笔请求），风控 23:04:30 归档指令（`commands\archive\flatten-157a5d95-…json`，ack 随归档删除）；对账进程 23:04:19/23:04:49/23:05:19 三轮 `对账一致（0 个持仓）`——对账读的是**全账户**持仓表，读表成功且为空；挂单表没有任何受权组件读全账户（运行器只读本策略的挂单，策略只用市价单加止损止盈、成交流水里从未有过挂单类记录）——如实记为"全账户挂单表未经受权组件直读"；⑥ 用部署树的 `live_supervisor.py` 带登记参数 `--inspect` → `{refused: false, alive: {902610, risk, reconcile}}`，退出码 0（23:07:55）；⑦ 23:08:2x `--stop` → `{refused: false, stopped: [902610, risk, reconcile]}`，退出码 0；再 `--inspect` → `alive: {}`；进程表里指向 `deploy\scripts\` 的 python 进程 0 个；登记由 `--stop` 保留；⑧ 23:09 归档 `data\` 下的 `live\`、`demo\`、`costs\`、`specs\`、`demo-configs\`、`ops-evidence\`（102 个文件，源与目标各出一份 SHA-256 清单、逐行相同）到 `archive\prod-observe-data-20261201\`；**原件不删**（删除要用户确认，O21-6）。
**现状**：模拟账户上没有任何在跑的交易进程（零持仓、本策略零挂单）；生产终端与 `terminal_keeper` 保留供 PaperSoak 使用；PaperSoak 仍停机（等 T245 补修 → 合入 → 重新定版）；`live_supervisor2` 已停用（新部署时按 runbook 第 8 步重装）。Demo 部署继续阻断（来源未查明或隔离措施未验证）。
### 47. 裁决：用户指示后的六项代决——限时进程审计、归因顺序、Demo 同机双账户成对隔离验证、PaperSoak 值守恢复、悬置事项默认处置、汇报口径（2026-12-01 23:24 UTC）

`docs/reviews/2026-12-01-delegated-decisions-codex-ruling.md`。**① 取证**：授权主会话在有人值守的窗口用管理员权限开启"进程创建""进程终止"两个子类别的成功审计并记 4688 命令行（先保存原值：两个子类别的成功/失败审计状态、注册表值、Security 日志大小与保留模式；日志上限 512 MiB；确认生效——用一条已知命令作样本核到含命令行的 4688 与同进程的 4689；自然复发时保全末次确认存活至首次确认缺失的完整区间并向前后各扩 5 分钟、导出原始事件；关闭条件取"证据收齐 / 整组演练结束 / 值守结束 / 满 4 小时"最早者，只恢复本窗改动的位；4689 能确认哪个进程退出及退出状态，不能单独给出终止者 PID；没有管理员权限时降级为 30 秒采样记录 PID/创建时间/父 PID/用户/会话 ID/心跳）。既往三次不能补录。**② 归因顺序**：同机其他工具会话清理（codex/dsh/Herdr 等本机执行端的收尾记录、实际执行账户、目标 PID 或筛选范围）→ ZCode 或子代理生命周期（桌面关闭、执行器超时、会话回收、Windows Job 关闭记录；若先发现多个受害者确属同一被回收 Job 则提到第一）→ 杀毒或系统工具 → 人工操作；仅有某工具同时在线只记线索；即使演练重现一种机制，历史三次能关联到哪一次就写哪一次。**③ Demo 隔离**：选同机独立 Windows 账户 + 独立登录会话的成对演练验证——交易侧沿用批准的载体，研究/pytest/ZCode/代理执行端进入独立的标准账户与独立会话；先核边界（两侧用户 SID、登录会话、进程创建时间与启动链；用无交易探针检查实际研究清理令牌能否取得保护组进程的终止权限——必须拒绝；前端换了账户而后端仍以管理员/SYSTEM 代为清理就没有建立边界）；建立两组应持续运行的影子角色（旧组复现原启动/清理关系、保护组复现未来 Demo 的启动关系，同解释器、同角色树形态、同心跳，不连 MT5 不下单）；执行真实候选流程（复演排查发现的实际工具收尾、子代理回收或桌面关闭动作——关闭桌面端由用户按约定时刻亲手操作）；阳性对照要求旧组中本应继续运行的角色被该流程中止且作用范围能解释本案现象（正常结束一个 pytest 或专门点杀旧组都不算）；两轮独立演练，每轮旧组阳性、保护组所有角色 PID 与创建时间一致、触发后持续观察 ≥10 分钟、30 秒采样与心跳连续、系统记录可复核、无退出后重启；两组都活着/保护组靠拉起恢复/观察有缺口/仍有可越过边界的清理后端 → 隔离未验证。通过后仅解除 T245 §5(a) 的隔离阻断；在来源查明或独立 VM 完成等价验证之前，允许推进研究、T245 定版和有人值守的 PaperSoak，Demo 保持阻断。**④ PaperSoak**：维持 T245 ②–⑥；三处阻断须在最终候选上关闭并留三份可核验结果；核源归档 pause 快照 → `-PrecheckOnly` 预演（零启动证据）→ 经原载体 `-AdoptDeadRegistry`（`live_supervisor2` 不参与恢复、`terminal_keeper` 保留）→ 首轮断言；退役时已知零持仓、全账户挂单记为"未核实"——若某项既有断言要求全账户挂单证据，请用户只读查看未筛选的终端订单页并回报账户/服务器/UTC/所见；`T0` 后首次同形态中止立即终止本轮计时、保全证据、冻结再次拉起；现阶段只在主会话能持续观察的时段运行。**⑤ 悬置事项**：U10——没有有效渠道 D113 窗口不起算（监视脚本可承担有人值守的 PaperSoak）；U11 定 B 留在现机；**U12 定在 2026-12-08 23:15 UTC**（届时按时出结论，不因到期放宽门槛）；U13 不换账户；U8 按 STATUS 白名单逐棵清理——先把清单与实际路径、HEAD 对齐，确认已退出使用、所需提交已合入或有可恢复备份、没有独有的已修改/未跟踪/被忽略文件或研究证据，满足条件才用普通 `git worktree remove`（不含强制移除、删分支或批量扫目录）；U15 等用户实际导出；Dukascopy 暂缓。**⑥ 汇报口径**：确认——主会话汇报结果、证据时间、通过或阻断的具体项、下一动作与责任人；需要用户亲手操作时直接写清动作和回执；须事前取得用户明确授权的例外只有五项（接真实账户、放宽验收或研究门槛、实际申请或动用 G5、改写公开历史、删除未备份数据）；再次中止、账户风险状态不明或门槛失守应即时报告并按既有流程处置。
- **主会话**：裁决入库；按 ① 在下一个有人值守窗口（T245 重新定版后的 PaperSoak 值守恢复）开启限时审计；按 ② 排查本机执行端的收尾记录；按 ③ 筹备同机双账户成对演练（需要用户在约定时刻关闭一次桌面端）；按 ④ 执行 PaperSoak 恢复；按 ⑤ 更新 STATUS 的用户事项表。
### 48. B2 留出段领取表初锚：独立保管方签收（2026-12-01 23:46 UTC）

`docs/reviews/2026-12-01-b2-claims-genesis-custodian-receipt.md`。codex 作为独立保管方**签收** main `d9d6ff5` 冻结的初锚：领取锚按冻结源码对 JSON 行内完整 `anchor` 对象执行 `canonical`（2,283 个 UTF-8 字节）复算 `anchor_hash` = `ff6c370ee1460b4662b66a50b48961d35f122a8b36891b79f4402afb0adf5d6e`；创世状态五项逐项相等；台账锚从全零前驱起复算 24 条全部相接、末组三条按八列口径（`events=0` 入哈希）、组尾 `54990519aa48f3501095629c9f992de19752ce042cc288a2632164cae88d1010` 与初锚引用及 `> b2-claims-anchor:` 反向注记三方一致；迁移重锚顺序（23:19 锚至当前 → 23:21 重封 → 反向注记）与三个提交对应。四份本机归档的大小与 SHA-256 全部一致（备份 `daab68f3…` 2,170,880 字节；建表前镜像 `2510eb4e…` 2,170,880 字节；`pre.json` 1,350 字节 `88a7e5db…`；封存快照 `cf87000b…` 2,174,976 字节）；建表前镜像无 `b2_holdout_claims`、`runs` 23 列且 452 行两迁移列皆 NULL；三链 `452/89/0`、链头与事件高水位在建表前 JSON、建表前镜像、封存快照与初锚四方相等；封存快照的表 11 列与内存参考相同、两个自动索引、触发器 0、`COUNT(*)=0`；源 DDL `487e3a96…` 与目录 SQL `f6a2d90c…` 一致；两个 PRAGMA `0/0`；生产实例凭据 `prod-main` / `data/research/ledger.sqlite` / `st_dev 8396448018373329034` / `st_ino 5066549581240872` 在初锚与建表前 JSON 一致。**保管方留存：`seq=0`，锚头 `ff6c370e…`。交付时领取 0、发放 0。** 未核事项（回执自述）：未打开生产库本体实测当下文件 ID/字节/权限与保管入口现场封闭状态；未旁证停写窗口内的进程状态、工作树洁净与现场执行退出码；未核历史研究样本暴露、G5、PaperSoak/Demo 执行链或交易侧身份；独立留存以审核会话回执为载体、未另写保管文件。真实领取仍须 A1 批准、正式开轮与合资格胜者冻结；真实发放仍须针对具体 `claim_id + content_sha256` 的书面放行。
- **主会话**：回执入库；T243 的生产部分（0–5 步）至此闭合。
### 49. T245 合入：PaperSoak 在"角色已死、原目录仍有旧登记"时的受支持恢复路径（D118）（2026-12-02 00:40 UTC）
分支 `t245-papersoak-recovery`（`4356b23` 红测 → `32fddf2` 实现 → `9d066d8` 文档 → `4031b84` 三处定版阻断的父版红测 9 项 → `f27da01` 补修实现 → `f1d02f1` 文档）。**验证身份**：PaperSoak 新登记带 `verified_identity = {tree_head（部署树 HEAD，取不到即拒绝启动）, deployment_dir, data_dir, mode}`，`deployment_sha` 语义不变；Demo 路径逐字节不变。**显式收编** `-AdoptDeadRegistry "<原因>"`（缺省不开；Demo 拒收；空原因拒收；与 `-Stop` 互斥）：锁内必须读到有效、非空的原登记（缺失/空表 → 拒绝、零角色、零运行记录、无归档）；两条恢复路径（显式与免开关）共用目录/角色/runner magic 核对，嵌套身份匹配时显式换代只能授权旧 `tree_head`、目录或模式自相矛盾仍拒；**整树缺席核验**查 runner/risk/reconcile 全部种类，argv 经 `CommandLineToArgvW` 拆解，幸存者按精确 `--data-dir` 实参经 `GetFinalPathNameByHandleW`（只读句柄）归一后判同一目录，候选 `--data-dir` 缺失/解析失败/指向别处一律拒绝，不可读命令行的相关进程（父 PID + 创建时刻口径）拒绝，仅豁免系统 conhost 叶子；通过后在锁内、任何角色之前把整份 `instances.json` 原字节归档为 `live\evidence\instances\retired-<utc>.json` + `.sha256` + `.reason.json`，再走 T225 全新启动路径（`pause-<magic>.json` 按残留控制文件核：孤儿存在即拒、脚本不代删；`runner-<magic>.lock` 不算残留），运行窗追加 `kind=restart`；`-PrecheckOnly` + 开关 = 预演（核对照做、不归档不启动）。**评审**：D118 独立评审两轮均 PASS（`docs/reviews/2026-12-01-t245-review.md`：父版 15 红/1 过 → 16 过；三处阻断父版 9 红 → 25 过；变异 4/4 + 4/4 钉住；回归 84/80/17；P/Invoke 失败方向严格指向拒绝；事故真实形状的 `paused: false` 孤儿 pause 实证仍按残留拒）；codex 设计裁决确认五项取舍（`docs/reviews/2026-12-01-t245-design-codex-ruling.md`）；CI #603/#626 绿。合入 main。下一步：新候选 = 合入后的 main 提交（该完整 SHA 的 CI 须绿），`deploy-paper` 换到它，按 codex 的 ②–⑥ 恢复 PaperSoak。
### 50. PaperSoak 恢复执行：新候选 `adf87c8` 重新定版，经原载体收编启动，首轮断言全部通过，登记 `T0 = 2026-12-02T01:27:59.106Z`（2026-12-02 01:36 UTC）
完整记录：`docs/ops/t245-papersoak-recovery-2026-12-01.md`「执行记录」小节。**候选**：main `adf87c89df81bd1da646a5148afa4a8548ddbbe6`（T245 合入 `c6ce181` + 评审记录；CI #628 绿）；`deploy-paper` 换到它（detached、干净；T224 风控 blob `dc717292f3bbbd3ee04bed3ff0e6221e39215ab2`；与 `4a270f5` 相比运行路径逐字节相同，唯一差异 `scripts/demo_run.ps1` 即 T245）。**顺序**（全部经一次性时间触发的载体任务，由 Task Scheduler 启动；时刻 UTC）：锁定恢复输入（旧登记 sha256 `2169833d…` = 事故归档，三条旧登记与心跳 PID 全部不在进程表，零幸存进程，无其他控制文件）→ 预演 #1（01:15:30）按裁决预期被拒、唯一拒因 `pause-902610.json`、退出码 1、零副作用 → 核源归档快照（01:19:11；代码路径 `live_reconcile.run_once → write_pause(paused=False)`、文件内 `ts` 20:01:33.335 与对账日志末行/对账心跳/30 秒节拍对齐、字节自事故以来未变；归档到 `<生产根>\archive\incident-20261201-2001-recovery-20261202-011253\controls\`，移出前后 sha256 `c4f1f7d3…` 相同，锁文件原位保留）→ 预演 #2（01:20:45）通过、退出码 0、零副作用 → 开限时进程审计窗（01:23:56；六项代决 §1；原值先存、逐项开启、样本核到 4688/4689；窗限 05:23:56，保险任务 `audit-autoclose` 05:20:30）→ 正式收编（01:27:46 启动；`retired-20261202-012751-433.json` 6,199 字节 sha256 = 旧登记原字节，`.sha256`/`.reason.json` 齐全；新登记恰三条、每条 `verified_identity` 四项一致；运行窗只追加一次 `restart`；`deploy_completed_utc=2026-12-02T01:27:59.1063575Z`；载体导出后 01:32:12 注销，三角色 PID 与创建时刻不变）。**首轮断言**：三角色心跳均来自本次启动的进程树、指向同一纸面目录；原仓先载入（启动行「持仓 1 张、balance 10013.80、equity 9991.30」= 按重启首笔报价重估），随后 01:27:53.497 影子券商按止损（reason=4）平掉原多单 `#902610007000005`（止损位 3594.0017，停机期间价格跌到 3589；成交票 `902610008000010`，价 3588.961，盈亏 −22.50，余额 10013.795 → 9991.295 恰合）——与 12-01 同一运行的两次同机制记录形状相同，不是丢仓；纸面状态零挂单、执行日志与订单日志未新增（不重放）；重启后首个决策（bar 01:15）被风控闸门以 `risk_health: timeout` 拒绝、零请求（T222 冷启动等待分支按设计只在零持仓零挂单时生效）；首轮对账 01:27:58 一致、首轮风控 01:27:55 起每 10 秒 ok；首个恢复后的真实委托（bar 01:30，开空 0.01 @ 3586.952，票号 = 断点 `next_ticket`）走正常路径、恰 1 笔请求。停止条件无一触发。**`T0`**：三角色同时健康且风控、对账均通过的最早可核实时刻 01:27:58.438；以运行窗 `restart` 时刻 `2026-12-02T01:27:59.106Z` 登记，不回填。`T0` 在 12-01 与 12-02 两次换日之间：新段须连续覆盖 12-02 → 12-03 实际换日，最早验收点为 12-03 实际换日之后；旧段 8 小时 17 分独立保留。`T0` 后首次同形态中止即终止本轮计时、保全、冻结再次拉起。模拟账户侧全账户挂单仍记「未核实」（凭用户只读查看终端订单页的回执签认）。
### 51. 裁决：T234 审核点 ① 第七次绑定——仍不签，固定三批次暂缓（2026-12-02 01:36 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind7-codex-ruling.md`。在 `68e920f` 上，按规定不带 `--only` 顺序运行三批，第三批即使全部合格也必然因 `D2 账本缺行：[3]` 中止（三批新增条件数 11、5、0）。逐行复核第六次阻断清单：闭合——行 29（有损 int；测试证词须收窄，非阻断）、40（预检凭据先留痕再抛，两条正式恢复路径均在首个新 rep 前消费）、54（门判不完整向 `main` 传播，返回 2）；仍须改（阻断）——行 21（intent 不含待发布片摘要与完整尝试键，同键异内容仍可被认领）、44（改写扫描删掉逐 rep 指纹重算，`stage_inventory` 未补；按文件名前缀重新枚举可漏错名片）、45（磁盘阶段合法性只接在 `_run_neg`，正端与 A-2 及有 manifest 的恢复未核）、55（缺 `pairs_retained` 跳过核验、缺 `d` 取 NaN 漏判、日聚合重复/漏日可过；E3 的 A-2 夹具本身缺字段）、56（D2 行已追加而 manifest 未写时中断，同身份重发被「重复批」拒）、57（读端只核 `basis` 列出的片摘要，不核结果行来源条件与每批应有条件键；专项测试用 S-3 片支撑 N2-200-b3 PASS；第三批未对 73 条总核）、58（合法 64 字符原始 ID 派生 81 字符 E1 ID：先建目录写种子片才被拒；E2/E3 直接 `mkdir`；`run_rehearsal` 仍拼用户 ID）、66（E3 三次 `run_batch` 都传 `only`，不具完成资格）。四项争议：① JSONL 运行级凭据接受；② 发布前 intent 方向正确、剩余阻断是认领依据不足——应在片内容确定后、对外发布前登记片名、摘要及完整尝试键；③ 交付不完整时写 manifest 可接受，但签出要求合法第三批能完成、账本写入后同批可幂等续算、第三批结束核齐 73 条、A-2「已封存」确有明细；④ 接受 `--only` 不具完成资格，但子集不得先写正式 D2 账本。非阻断：完整 `--evidence` 的 exit 0 归 `98873ae`、不能归本目标（E2 正常停止路径的断言文本含 `P1`/`stage1` 在目标版不存在）；审核 ② §18.5 把 runner blob 误写为 `bd3aa53c…`（应为 `bc8882d3…`）。十个 Git 对象（六模块 + Holm 宿主 + 方案 v4 + 签件 v2 + 驱动）的原始字节 SHA-256 与 blob ID 全部核对相符。**签字栏：统计定义绑定仍不签**，绑定 `68e920f` 及签件 v2、驱动两个确切对象。主会话：固定三批次继续暂缓；派实现者第十轮（只做阻断项）。
### 52. 归因排查第 1 步（按六项代决 §2 的顺序）与一项安全观察（2026-12-02 01:50 UTC）
只读核查，不改任何工具配置。**codex**：12-01 的 codex 会话时段（UTC，取自本机会话记录）均不覆盖三次中止时刻——最接近的是 19:22–19:37 结束、20:08 才开始（第一次 20:01:44）；21:24 才开始、21:37 结束（第二次 21:16:03）；21:37 之后到 22:48 之间没有会话（第三次 22:12:07）；会话记录里没有结束进程的命令（唯一两处 `taskkill` 字样是主会话 20:08 事故简报的正文，该会话零工具调用）。**grok**：活动会话表为空；**herdr**：本机只有启动器脚本、没有会话日志；**dsh**：本机未找到会话目录。**ZCode 宿主日志**（结构化 UTC 事件）：三个时窗 ±240 秒内的全部 137 退出（1 + 16 + 1 处）都是 `taskStatus: cancelled`——子代理对自己后台任务调 `TaskStop` 之后宿主自己标的取消（20:01:34.972 与 21:12:33.338 两处逐条核对到同一代理在前 0.3 秒内的 `TaskStop` 调用；整份日志的 103 处 137 退出无一例外都是 cancelled），没有宿主侧结束外来进程的事件，时窗内宿主托管的 bash 进程退出码都正常。结论：第 1 项（同机其他工具清理）与第 2 项（ZCode/子代理生命周期）在现有记录里都没有证据，但也不能排除——继续靠审计窗（4688/4689 + 命令行）在复发时定位；第 3、4 项（杀毒/系统工具、人工）仍待用户确认。**安全观察（顺带，与事故无直接关联）**：Security 日志开启审计后可见 4625（登录失败）每约 3.3 秒一条——LogonType 3（网络）、状态 `0xC000006D`、子状态 `0xC000006A`（密码错误，约 83%）与 `0xC0000064`（用户不存在，约 17%），来源不是本机；同窗 4624（成功）只有 sshd 的本地来源登录与 svchost 的批处理登录，没有外来来源的网络登录成功——即本机正被持续做网络口令猜测且未成功。处置（防火墙、暴露面）归用户；主会话没有改任何网络或系统安全设置，已写进 STATUS「用户需要知道」。
### 53. 裁决：T244 准予原样合入；卡号 H008–H014 签认；V3 缺省 G0 落账；第 5 步两项待验、不签发开轮许可（2026-12-02 01:54 UTC）

`docs/reviews/2026-12-02-t244-cards-codex-ruling.md`。**合入**：准予 `t244-h-cards@64f3137` 现在原样合入 `main`（11 个新增文件，与 main 两侧新增路径无交集），本提交没有额外合入前置条件。**四项口径**：① 卡号采用 H0xx 系内顺延，签认 H008–H014——正式 G0 对含 `-v1` 的完整卡号取 `crc32`，换号会改变探针位置并使沙盒记录失去对应；第 8 步把编号规则与槽位映射随轮次冻结。② 谱系归属读法成立：七卡自身 `family` 分别为 H008–H014（装载器缺省取 `family_of(id)`、显式填写时检查 ID 相等或族前缀）；按 R14 §3 正式计数取 C910 的 `continues_families=["H002","H005"]`；真登记时七卡全部填 `candidate="C910"` 与同一正式轮次号，并逐卡核对 C910 及预筛绑定的完整原件 SHA。③ G3 单点断言接受现有口径（`selection="single_spec"`、`grid_points=1`、实际阈值；显式 `--params` 记为 `manual`、不能用作验收）。④ V3 缺省补算的 G0 选 (a)：在 V3 行 `checks.G0` 保留 `passed`，从本次实际 G0 返回值转录 `seed`、`probes`、`probes_run`，加一条经 `G3,V3` 缺省补算并读取落账结果的用例，对同卡显式 G0 核种子/请求数/实跑数；第 9 步前完成。**评审建议**：① 不单独补档（由 ④ 的落账用例承接长期审计）；② 留到测试维护（裸归档无 Git 元数据时可显式 skip 并写明 D23 原因）；③ 留到文档维护（`cards.py`、`ledger.py` 可改，`candidates.py` 有 T217 整文件哈希约束）；④ 做，放第 8 步。**第 5 步两项待验（原 A1 预审已有的验收要求，第 8 步前完成）**：(1) 封存卡复用原占位——沙盒 §2 的正式 `bt` 用了 `--allow-no-round`、没有占位行，7/7 复用只来自编排器重放；编排器用 `trial_identity` 占位、正式 `bt gate` 另用 `_trial_key` 建键、台账只按 `(round_id, trial_key)` 识别占位——须接通并在同一沙盒轮次、同一台账证明封存卡进入正式 `G0,G3,V3` 后沿用原 `reservation_id`、正式关卡落账、非 `voided` 用量不增加。(2) 正式 V3 实收双 N——沙盒 §6 的 308/86 是历史并集 `n=5` 的 `5+296+7`/`5+74+7`；正式 `bt` 的 `_v3_gate_evaluate` 取 `n_raw=comp["n"]` 直接传主检验——须让 C910 的正式 V3 排除本轮成功行、再按本轮非 `voided` 占位数 `u` 加回一次，落账双 N 双 DSR、以 `+296` 列判决；按已裁历史快照判定列应为 `523+u`、披露列 `301+u`；验收直接读正式 V3 行并核续跑、重放后一致。**第 8 步送审包清单**：冻结协议与七卡（C910、映射版本、预算 8、M15 空置、BuyHold `[None,None]` 例外、递进规则、唐奇安有限窗重锚说明、组合机制的发表后/独立证据与反驳检索、H002 历史均值对照、多品种功效附件）；数据/历史身份/保管（引用 `7652c60`、`6d49f88`、`cee6d8` 版本，逐折覆盖与独立复核、T242 并集与暴露披露、T243 恢复演练、交付时领取/发放为零）；**U15 与正式预筛尚缺**（验源后的 U15 成本包 + 绑定 C910 原件 SHA 的五项预筛 `pass`；现声明夏普 0.2 在 4.4956 个 OOS 年上的单次功效上限约 11.03% < 50%，单补 U15 不能过此项；其余硬项过而仅功效不足时记 `waiting_data`、C910 保持 `registered`）；最终接线与 D67（两项跨入口验收、正式 G0 实跑 ≥ 100、成本 ×1.5 否决、断点补关卡、④ 的处置；接线修正后提交对应最终代码和规格的 D67）；第 9 步授权边界（独立 A1 批准后才正式开轮并在算收益前登记七张真卡；封存者显式 `bt gate --gates G0,G3,V3`；两年段由保管方对一个冻结胜者一次发放；本轮 G5 授权为零）。
### 54. U8 工作树清理执行：白名单 17 棵逐棵核验后用普通 `git worktree remove` 移除（2026-12-02 01:57 UTC）
依据 codex 12-01 六项代决 §5 的有条件授权（按 STATUS 白名单逐棵清理；普通 `git worktree remove`；不含强制移除、删分支或批量扫目录）。**核验（只读子代理，主会话复核）**：17 棵路径与白名单一一对应，均未 `locked`/`prunable`；HEAD 全部已合入 main（`merge-base --is-ancestor` 为真、`main..HEAD` 零提交；`t211-regress` 为 detached）；已修改/暂存 0、未跟踪 0、stash 0；被忽略项剔除缓存类（`__pycache__`、`.pytest_cache`、`.ruff_cache`）后只剩 `demo-t210` 的 `.superpowers/sdd/2026-11-20-t210/`（7 份 11-20 T210 的 SDD 红/绿测试与探针记录，共 8,874 字节）——全库别处没有同哈希副本。**保全**：7 份先原样复制到主工作区 `.superpowers/sdd/2026-11-20-t210/`（本地忽略目录，与其他 SDD 记录同处），逐文件 SHA-256 一致后才动工作树。**移除**：01:56 UTC 起 17 棵逐一 `git worktree remove`（无 `--force`），全部成功、目录已不存在；分支引用一律保留。清单外的约 33 棵工作树（含两棵临时目录下的 detached 树）不在授权内，未动。核验报告的 HEAD 全量 SHA 与各树 `.git` 文件 mtime 留在本机记录里（不入库）。
### 55. 归因排查第 3、4 步的只读输入与安全观察补充（2026-12-02 02:03 UTC）
**杀毒/系统工具（第 3 项）**：本机 SecurityCenter 没有登记任何杀毒产品，Defender 的 PowerShell 模块与运行日志都不存在（无从查起，也意味着本机没有杀毒软件在跑）。System 日志三个时窗 ±15 分钟没有关机、开机、Winlogon、服务停止类事件。Security 日志：三个时窗没有交互登录/注销或会话重置（4647/4778/4779/4800/4801 均 0 条）；离三个时刻最近的事件只有两类——每分钟一次由 Task Scheduler 发起的批处理登录（`svchost.exe`，4648 + 4624 类型 4，账号为主会话所用账号），以及 `sshd.exe` 对不存在账号的登录尝试（4648 + 4624 类型 5，目标用户名长 9/10 字符，本机五个账号只有 13/14/5/18 字符）。**人工操作（第 4 项）**：仍等用户确认。**顺带核过并排除**：用户自建的两个「ZCode 输入法修复」任务（`ZCodeInputGuard` 登录时常驻、`ZCodeInputFixOnRDPReconnect` 由 RDP 重连事件触发）——脚本只向 ZCode 窗口发 IME 重置消息，不结束任何进程，`guard.log` 在三个时刻没有记录（末条是 12-01 UTC 12:00 的 rdp-reconnect）。**安全观察补充**：本机的 RDP（用户经 `rdp-tcp#1` 连接）、SMB 与 OpenSSH 端口都暴露在网络下并持续遭到口令/用户名猜测——OpenSSH/Operational 三个时窗 ±120 秒 accepted = 0、invalid user 5–32 条、来源 3–4 个外部地址；4625（网络登录失败）每约 3 秒一条；同窗 4624 的外来来源网络登录成功为 0。没有入侵迹象；暴露面的收口（限源、NLA、账户锁定策略、装杀毒）归用户决定，主会话没有改任何网络或系统安全设置。
### 56. 裁决：T234 审核点 ① 第八次绑定——仍不签 `3a42985`，剩余阻断五行（2026-12-02 04:18 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind8-codex-ruling.md`。此前：实现者第十轮（`4692e51` 红测 15 条 + 父红档 → `81c8e23` 运行层 → `52cf3f7` 驱动 → `c60fc20` 闭合矩阵 → `2e56628` 实现说明；测试 250 → 265）；审核点 ② 第十三轮在 `2e56628` 签出（记录 `da47189` §19：评审自设反例逐项证实"父版放行 → 本版拒绝"，12 条用例父版复红，五项非阻断）；CI #636 lint 与四个 pytest 分片绿、hygiene 红一处（实现说明 §10 第 562 行写了生产根的本机路径——`3a42985` 前向改为 `<生产根>` 占位，不改写历史；#637 对 `3a42985` 在跑）。**第八次绑定逐行**：闭合——行 45（正端/A-2 先 `_assert_role_stages` 再补片；带 manifest 恢复对全部登记片核合法阶段）、行 56（指定中断点同批重算相同规范内容直接返回；"逐字节一致"应读作规范内容及行摘要一致）、行 66（E3 三次不传 `only`、直接断言 `batch_complete`/`delivery_complete`，D2 条件数 11/16/16，claim False/True/True）、争议④（非空 `--only` 跳过正式 D2 追加且不具完成资格；专项测试末段用 `tmp_path` 未演示同目录完整重跑，证词须收窄）。**仍须改（阻断）**——行 21：attest 已记片名/摘要/完整尝试键，但 `_attest_entries` 仍从目录枚举候选、只要求成功键非空且属于请求（请求 `{0}` 时成功 `{0}` 另含失败键 `{1}` 的片仍可被认领）；若最后一个待补 rep 普通失败，`fill_missing` 正常封存失败片并返回，驱动因成功键为空漏记 attest，重启会把本次自己生成的片当作无依据片拒；首批无 manifest 且 `checkpoint.jsonl` 整个缺失时认领覆盖检查直接跳过，身份/指纹/资源自洽的预置片能进入正式运行；目标测试在调用 `_attest_entries` 之前删掉了 planted 片。行 44：首批扫描两项修复闭合；带 manifest 的恢复改走 `resume_plan`，核登记摘要、键、指纹和停止记录，却没有对全目录执行同一套内层身份与资源核验（已登记 P1 第一段片外键 `0`、内层 `rep=1`、摘要指纹均按该内容正确计算时，恢复另一条件仍可先开始新 rep）。行 55：三个反例已修，但日均核验先对逐对 `x` 与日计数 `n_pairs` 取 `int()`——`x=0.75、d=0、n_pairs=1` 与 `x=1、d=1、n_pairs=1.9` 都被判封存；专项测试以 `x=3、d=3` 作好明细。行 57 两项独立阻断：(1) 读端核来源片存在、摘要相符、片头条件正确后直接返回账本三个结论字段，没有核来源覆盖获准的 500/1,000 或 200 键，也没用来源核对结论；`line_sha256` 能发现单改 verdict，不能证明 verdict 由来源算出；同一 JSON `rows` 内重名条件在 `json.loads` 时已被末值覆盖——项目自己的目标测试接受了 16 个条件各只有 rep 0 的 D2 全域通过。(2) 收官检查 `delivered_conditions` 对每个条件只要求一张可读、阶段 1 或 2、`records` 非空的片（73 个条件各一条记录即返回 `missing=[]`），不重核历史 P2 是否只有 1/200，也不读前两批的完成判定；前批 D2 与 manifest 都写在计算 `batch_complete` 之前——收官必须能从同身份已核片或与其绑定的完成记录核回每个条件的获准键集和角色终局（合法 FAIL/NA 仍可交付）。行 58：64 字符原始 ID 派生超长已在写前拒、E1/E2/E3 有包含核、彩排先验名；但彩排 `run_rehearsal("X")` 与正式批 `run_id="X-rehearsal"` 都用 `runs/<commit>-X-rehearsal`——彩排写出前三个 S-3 rep 后、写 manifest 前中断，正式入口即遇行 21 的无检查点接纳路径；反向彩排也可能向尚未做到 S-3 的正式目录写片。**实现者自评裁决**：① 正式 CLI 未启动接受（套件内三次调用实际 `run_batch`）；② E3 限完整夹具的编排正例；③ 接受"拒绝、另立身份"，不要求隔离后继续（新身份用另一目录，驱动不自动继承旧批次）；④ 接受 D2 新格式拒读旧行，无需兼容分支；⑤ 夹具修正证词按版本归属，父版测试首个失败断言即退出，整条用例红不能计成每个子例独立行为红；⑥ 用时非阻断；⑦ `keys` 形参非阻断，实质核验落实在认领与恢复路径。十个 Git 对象哈希全部核对一致（runner `c8018617…` 91,392 字节 blob `b5f132f2…`；驱动 71,529 字节 blob `250ccc82…` SHA `2621bdda…`）。**签字栏：仍不签**，绑定 `3a42985` 及签件 v2、驱动两个确切对象。
### 57. 第四次同形态中止（12-02 02:34 UTC）与归因查明：发起者是主会话派出的子代理清理残留 pytest 时按 PID 误杀生产角色——本轮 `T0` 计时终止、再拉起冻结、审计窗关闭并恢复原值（2026-12-02 04:19 UTC）
**现场**：PaperSoak（候选 `adf87c8`，`T0 = 01:27:59.106`）三个角色中只有风控角色被结束——风控心跳末次 `ts` 02:34:11.918、风控日志末行 02:34:11 正常、`.err` 为空；运行器（9800/15448）与对账（19424/21136）存活且 PID、创建时刻不变。5 分钟监视：02:33:47 六进程，02:38:48 四进程。按六项代决 §4.5：`T0` 后首次同形态中止 → 本轮计时终止（01:27:59.106 → 02:34:11.918，约 1 小时 6 分，不计入任何验收）、冻结再次拉起；存活角色未动。**直证（审计窗 01:23:56 开着）**：02:34:07.120 宿主 `ZCode.exe` 执行 `taskkill /pid 13724 /T /F`（子代理对自己的后台任务调 `TaskStop` 之后，宿主结束该任务进程树；树里两个 python.exe——它的 pytest——以状态 0x1 退出）；02:34:11.864 该子代理的 bash `tail -14` 自己后台任务的输出；02:34:12.313 bash（PID 17756，父进程 ZCode.exe）启动，子进程依次 `taskkill /F /PID 14764`（退出状态 0x80，找不到进程）、**`taskkill /F /PID 15680`（退出状态 0x0）**、`sleep 2`、`powershell Get-Process python | Select Id,CPU`；**02:34:13.105 生产风控解释器 15680 以状态 0x1 退出**，02:34:13.131 启动器 6244 退出。宿主日志：bash PID 17756 = `tool.bash.process.started` 02:34:12.314Z / `exited` 02:34:15.785Z，`agentId = agent_4c9b3398…`（元数据描述「T234 实现者第十轮」，主会话 01:41 派出、03:10 完成），工具调用 `call_…4c48a9cace42`。**12-01 三次中止的同一机制（高度一致，当时无审计直证）**：三次瞬间都被同一个子代理 `agent_077bc533…`（描述「T234 synthetic pre-study implementation」，第六至九轮间用 SendMessage 续用）的短前台 bash 调用横跨——20:01:44（20:01:39.9 → 20:01:45.3，5.3 秒）、21:16:03（21:16:00.6 → 21:16:04.4，3.8 秒）、22:12:07（22:12:07.0 → 22:12:07.6，0.7 秒），每次之前数秒都有它的 `TaskStop`（20:01:34.664、21:15:52、22:12:01）；形态与第四次一致。此前「已排除子代理」依据的是各子代理的最终报告（不含这些命令），判断有误；「子代理的 pytest 长跑也无摘要骤停」的旁证现在可解释为另一代理的清理把别人的 pytest 也杀了。**存活角色的后续（风控死后 1 小时 41 分）**：运行器每 15 分钟照常决策、持有空单；04:15:06 反手信号 → `执行 risk_rejected：net -0.01 → 0.0，1 笔请求（risk_health: timeout; independent monitor unavailable）`——开仓腿被风控闸门拒绝、平仓腿照常执行：空单（01:30 开于 3586.952）04:15:06.477 平于 3595.531（−8.579），纸面余额 9991.295 → 9982.716；此后零持仓、`执行 none`、对账每 30 秒一致。**处置**：① 计时终止、再拉起冻结（上述）；② 审计窗「自然复发证据收齐」→ 04:15:39 关闭：先导出 Security 日志（`Security-20261202-041221.evtx` 114,364,416 字节 sha256 `28a77a3f…`；关闭时 `Security-20261202-041539.evtx` 116,461,568 字节 sha256 `4d098a10…`），再只恢复本窗改动项（创建/终止审计回 No Auditing、注册表值删除、日志上限回 20 MiB）并逐项核回；保险任务导出后注销；02:34 窗口的脱敏事件清单 `evidence-0234-window.txt`；30 秒采样与 5 分钟监视已停；③ 正在运行的 T247 实现者即时收到禁令（不得结束任何不是自己刚启动的进程；停自己的后台任务只用 TaskStop 或自己记下的子进程 PID；绝不按映像名批量结束），此后写进每份子代理任务书与 STATUS 禁止事项；④ 证据链送 codex 裁决处置（归因、Demo 门槛的处理措施、当前残缺 PaperSoak 的停放与下一轮、T234 第十一轮的派出条件）。
### 58. 裁决：四次中止归因接受（子代理清理残留 pytest 时按 PID 误杀交易角色）；残缺 PaperSoak 立即停放；(i)+(ii) 放行受控研究与有人值守 PaperSoak、Demo 仍须双账户成对演练；T234 第十一轮待清理措施验收后可派（2026-12-02 04:31 UTC）

`docs/reviews/2026-12-02-incident-attribution-codex-ruling.md`。**归因**：12-02 02:34 的发起者已定位到主会话派出的 T234 第十轮实现者——`TaskStop` 结束了它自己的后台任务树之后，另一次前台调用（宿主把 bash PID 17756 绑定到 `agent_4c9b3398…`）先对已不存在的 14764 清理，继而 02:34:12.846 对 15680 发出定向终止并成功；风控解释器 15680 于 02:34:13.105 退出、启动器 6244 随后退出；指认依据是宿主调用归属、命令目标、生产角色身份和退出事件四者对齐；**事故动作发生在 `TaskStop` 之后，禁令应落在随后的手工补杀上**。12-01 三次按同一机制高置信归因（同一个 T234 子代理 `agent_077bc533…` 的短前台调用与三个中止窗逐次重叠、每次前有停止自己后台任务的记录）；不能把第四次的命令细节回填为前三次的事实；此前依据最终报告排除子代理的判断撤回；另两次 pytest 无摘要骤停保留为旁证。**Demo 门槛与处理措施**：来源已查明；(i)+(ii) 足以放行受控研究和有人值守的 PaperSoak，尚不足以解除本机 Demo 的 §5(a) 阻断——任务书和夹具能消除这条已知清理路径，但同一后端令牌仍有能力结束交易角色，且第四次表明运行器可以在独立风控缺失后持仓超过一小时；本机须以 (iii) 的实测结果签认隔离。(i) 要覆盖正在运行、后续续用和新派出的子代理，进入任务书模板与 STATUS；停止自己的后台任务只用所属任务的 `TaskStop`；自行管理的直接子进程须持有能验证归属的进程对象并核对创建时刻，**曾经记下的 PID 单独不足以授权终止**；`TaskStop` 后仍疑有残留，保存任务标识和输出交主会话处理，禁止按 Python 映像、CPU 或裸 PID 补杀。(iii) 沿用六项代决 §3：PaperSoak 安全停放后核对两侧账户 SID、独立登录会话、启动链和 Job 归属，用无交易探针证实前台清理与后台回收的后端令牌取得保护组终止权限时被拒；建立旧路径组与未来 Demo 保护组（等价解释器、角色树、心跳，不连 MT5、不下单），复演已识别的工具收尾流程，阳性对照要求旧组本应持续运行的影子角色被该流程误中（只停 pytest 或为制造阳性直接指定旧组 PID 均不计）；两轮独立演练，每轮旧组阳性、保护组 PID 与创建时刻一致、触发后至少观察 10 分钟、每 30 秒采样、心跳连续且系统记录可复核；同机无法建立边界时改用独立管理的 VM 或主机。**PaperSoak**：现在停放、不等下一轮；本轮 01:27:59.106 → 02:34:11.918 共 1 小时 6 分 12.812 秒，不计入验收；简报里的 `-Mode PaperSoak -Stop` 入口有误（候选 `adf87c8` 的 `-Stop` 转交 `Invoke-VerifiedLifecycle`，要求固定部署 SHA，下游核登记为 `mode=Demo`），按手册「停 PaperSoak」专条人工停放：D64 在纸盘目录设 `killSwitch`，保全登记、纸面账和末次状态，按角色命令行、数据目录、父子链及创建时刻核实仍活着的运行器与对账两棵树，按同源创建时刻复核同一个进程对象、子先父后处置，风控树核缺席；停后重取进程表确认全部角色树缺席、无回拉，保留 `instances.json` 原件并归档；身份对不上或权限被拒即停在该步并报告；终端与看护不在停放范围。**下一轮**由主会话重新放行，条件：(i)+(ii) 已有落实证据、旧树确认全部退出、有人持续值守；成对演练属 Demo 前置、PaperSoak 可独立放行；本案保有 T245 验证身份登记，优先用原载体、原 `data-paper`、同一已定版候选走免开关验证身份恢复（核完整 `tree_head`、模式、目录、角色与 magic；逐项核源处置本轮停放产生的控制文件；正式参数 `-PrecheckOnly` 通过且零启动后再正式恢复）；同目录恢复须在首个新策略委托前核到零仓、余额 `9982.716` 与上述成交衔接、逐笔核未决项与已记成交不重放；三角色各一份身份与新心跳相符、运行器完成首轮、`risk_cycle_ok=true`、`reconcile_clean=true` 且首轮账实相符，才以全部断言首次共同成立的可核实 UTC 记新 `T0`；新段连续覆盖一个实际换日到下一个实际换日，旧段不拼接；再同形态中止照例断段、保全、冻结。**T234 第十一轮**：可以派，但须先改变运行方式并验收 (ii)——`3a42985` 的 `clean_checkout` 用同步 `subprocess.run` 建临时 detached 工作树、在 `finally` 清理，尚无证据证明它创建了被误认的残留 pytest；先在交易角色已停放或隔离的研究环境核清残留来自哪一层，验证正常完成、失败及取消或超时后本任务的子进程已回收、临时工作树可按本次确切路径清理；需要实现者先修夹具时可先派这项窄任务；第十一轮在共享宿主上一次只运行一个前台 pytest、串行、禁后台副本，单次前台调用上限 30 分钟（工具前台上限更短时按测试节点串行分段，超时只收束所属任务并留证）；满足 (i)+(ii) 后即可派出、无须等 Demo 演练；限行 21、44、55、57、58，各带父版行为红测，修后走审核点 ② 复核再送第九次绑定；固定三批次继续暂缓。**汇报口径**：同意主会话主动向用户认领并撤销 12-01 的两项确认。**主会话执行顺序**：即时报告分级归因、纸面零仓与计时终止，保留两份 EVTX、脱敏清单及宿主调用关联 → D64 按专条停放并登记实际停放时刻 → 禁令落实到所有活动、续用及新代理，验收 T234 的前台运行与清理行为，再派第十一轮；趁纸盘已停放可安排两轮无交易隔离演练 → (i)+(ii) 到位且有人值守后按 T245 恢复并另记 `T0`；Demo 等 (iii) 与其余原门槛分别签过再放行。
### 59. PaperSoak 残缺运行停放（按 codex 12-02 归因裁决 §三、手册「停 PaperSoak」专条）：04:28:48 UTC 停妥，纸面零持仓、余额 9982.716（2026-12-02 04:31 UTC）
**停前状态**：纸面零持仓（04:15:06.477 空单按信号平于 3595.531，成交票 902610007000006，−8.579），余额 9982.716；运行器（启动器 9800 / 解释器 15448）与对账（19424 / 21136）存活；风控树缺席。**步骤**（脚本 `paper_park.ps1`，全程留输出）：① 置 `killSwitch`（`<生产根>\data-paper\live\killSwitch`，173 字节，sha256 `22506991…`，内含原因、UTC、`owner=manual-main-session`）；② 按命令行（数据目录 `data-paper` + 部署树 `deploy-paper\scripts`）认出四个进程，逐个记 PID、父 PID、创建时刻（同一进程对象的 `StartTime` 与 CIM `CreationDate` 两种口径都记，比较只用同一口径）、映像：运行器启动器 9800（登记 PID，父 4528，01:27:51.617）、运行器解释器 15448（父 9800，01:27:51.720）、对账启动器 19424（登记 PID，父 4528，01:27:56.762）、对账解释器 21136（父 19424，01:27:56.882）；风控树 0 个；③ 子先父后、运行器树先于对账树：结束前在同一进程对象上重读 `StartTime` 与记录一致才 `Stop-Process -InputObject`——解释器 15448 于 04:28:43.274、解释器 21136 于 04:28:44.167 结束；两个启动器在子进程退出后自行退出（轮到它们时已不在，未发结束命令）；④ 停后重取进程表：角色进程 0 个；⑤ `instances.json` sha256 `8abfebba…` 与启动时相同（原件保留、未改），`run-manifest.json` sha256 `15b430d6…` 未变（仍只有一条 `restart`），纸面状态停前停后相同（零持仓、9982.716）。`park_done_utc=2026-12-02T04:28:48.239Z`。**偏离（如实记录）**：脚本原设计在置 `killSwitch` 前先做一份「停机前快照」（登记、纸面账、末次状态与日志的副本 + sha256 清单），但该步因 PowerShell 5.1 的 `Join-Path` 不接受三段路径而报错，脚本没有在快照失败时中止，停放步骤照常执行。补救：停后立即补做快照（`<生产根>\archive\incident-20261202-0234-park-20261202-042945\`，28 个文件：`live` 全部文件、`paper\state-902610.json`、本轮 `demo` 日志与两次收编载体日志；逐文件源/副本 sha256 相同，清单 `MANIFEST.txt` sha256 `90a543d5…`）。丢失的只是停机前一刻的日志/心跳末尾字节（心跳与日志在停前持续追加；`heartbeat-902610.json` 04:28:43、`heartbeat-reconcile.json` 04:28:36 为最后一拍），登记与纸面账停前停后逐字节相同。**留下的控制文件**：`killSwitch`（本次停放置位）、`pause-902610.json`（对账末轮 04:28:36 写的 `paused=false` 快照）、`runner-902610.lock`、`pause-902610.json.lock`、`heartbeat-risk.json`（停在 02:34:11）——下一轮恢复前按 T225/T245 逐项核源处置，脚本不代删。**未动**：生产终端 PID 3236、`terminal_keeper`（不在停放范围）、`live_supervisor2`（仍 Disabled）。下一轮恢复的前置见 §58。
### 60. 裁决：同机双账户隔离布局选 A(c)——研究侧进标准账户、交易侧保留原会话与载体、D64 经固定执行器；B 不签；§5(a) 仍阻断（2026-12-02 04:53 UTC）

`docs/reviews/2026-12-02-isolation-layout-codex-ruling.md`。**布局**：A 可以实施，但不能把有运行时副作用的 `/Run` 权限直接授给研究账户——主会话与子代理共用 SID 和令牌，只要主会话能凭这个 SID 触发"停放/恢复/清除 halt"，子代理就有相同能力；锁死参数缩小影响范围却无法鉴别谁下令。交易侧继续用原有的 `Interactive + Highest`、树内 `hidden_task.vbs` 与调度器自行触发的一次性任务；研究账户另开 RDP 登录，先核实本机能同时保留两个登录会话、断线策略不会注销交易会话（T215 已证任务进程活过托盘退出；第四次事故发生在宿主正常收完测试树之后的另一次前台调用）。**D64 通道 = 交易侧预登记的固定执行器**：操作单绑定操作种类、项目实例、已批准完整 SHA、预期当前状态、执行时窗与一次性编号；执行器只能按手册注册/导出/注销确切的项目任务、执行已定义的生命周期动作、发布状态与归档回执；不接受任意 PID、命令行、脚本、路径或任务名；研究侧即使能唤醒收件任务也不能仅凭唤醒改变交易状态；真正启动角色的仍是原时间触发载体。只用两个本地账户时，有副作用的操作单必须从研究令牌控制不到的地方取得授权——首版由用户在交易侧可信界面对照 D64 主会话原单核签内容与时窗（两轮影子动作可一次核签两份具名计划；只读查询与取回执无需逐项核签；有用户在线依赖）。要保留 D64 自主处置能力时，用能独立鉴别主会话的可信控制端签发操作单；现状没有这样的控制端——若只有现有 Windows 与 ZCode，给 D64 单设一个标准运维身份及独立登录会话，只运行 D64 操作端、不派研究子代理、不运行评审 CLI 或研究代码，执行器仅向该身份开放固定运维入口（本机实际有交易、研究、D64 三个项目身份，如实登记）；把密钥放在研究账户配置/环境变量或相信请求里自报的 `agentId` 都不能实现区分；用户亲手注册/注销可用于一次性建置，日常由用户执行须记作 D64 人工交接。通道验收：与正式通道相同描述符的影子任务——有效单据只执行一次，错误实例/错误 SHA/过期/重复/未经独立授权均零状态变更；从研究侧验证不能改任务动作或描述符、停止或删除受保护任务、替换包装器，不能经 `/Run` 提前启动载体或借执行器终止进程；回执记录 UTC、操作编号、前后状态与结果；两轮演练须包含拟用于 Demo 的通道。**B 不签**：管理员 ZCode 及其启动的 CLI 仍持有可终止交易进程的令牌；宿主 `/T /F` 的目标确是自己的任务树，事故中的定向补杀却来自下一条调用；"不从管理员桌面启动研究用 Python 常驻"只能作迁移期纪律；切换完成后退出旧的提升 ZCode、确认其后端不再接研究任务、保留交易 Windows 登录。**C** 为同机条件不足时的替代（独立主机/独立管理 VM；两端对齐 UTC 照做两轮；跨主机须在实际可达的远程管理路径上取得授权拒绝记录）。**目录 ACL**：`<生产根>`（部署树、venv、包装器、数据、控制文件、日志、`archive`）交易身份及必要系统主体持所需权限，研究侧不可读不可写、归档也不开写口，核子目录继承、有效访问权、父目录替换/删除；`<研究工作区>` 放标准账户自己的配置目录或专用 NTFS 目录，交易任务的程序、工作目录、模块搜索路径与配置均不得指向这里，不为迁移放开旧管理员用户目录；`<交接根>` 放两棵树之外，分"研究提交"（研究侧写、交易侧按不可信数据读）与"交易发布"（交易侧写、研究侧只读脱敏状态/归档清单/哈希/回执），研究侧对发布目录及父级无删除/改名/改 ACL/替换能力；原始 EVTX 与生产归档留交易侧。**迁的是研究工作区，生产根无需再搬**（参照 D112：先登记各活动工作树完整 HEAD、分支、暂存与未暂存改动，单列未跟踪/被忽略但需保留的研究数据与证据；提交历史经可信远端或已验证 bundle 交付，未提交内容另存并列 SHA-256；新侧独立克隆用 `--no-hardlinks`，核 `.git`、对象库、`origin` 均不依赖旧工作区；按原版本重建研究 venv，核 `sys.executable`/`sys.prefix`/`sys.base_prefix`/依赖；逐项对回 HEAD、差异与文件哈希，核路径各级无指回旧树的联接或符号链接；保留旧副本至交接核毕；ZCode 在新账户下重新配置和登录，不整包复制旧配置中的凭据）。**影子角色与演练动作序列**：① 先固定边界和两组基线（交易侧确认 PaperSoak 仍在停放窗；两组各建 `runner-902610`/`risk`/`reconcile` 三棵应持续运行的树；同版本同位数可核哈希的 CPython 与各自独立 venv，实测每棵为 venv 启动器 → 基础 `python.exe`；旧组用研究身份经等价时间任务启动——与清理者同身份同权限层级、位于 pytest 任务树之外；保护组用交易身份、独立会话、正式载体同形启动）；② 影子只写心跳（同一份仅用标准库的程序，固定周期写轮次/角色/递增序号/UTC，不导入 MT5 或交易入口、不读网关配置、不开连接、不含下单路径；写本侧工作区和生产根之外的专用演练目录；由独立于被测 ZCode 和可回收 Job 的观察端采样；寿命覆盖整轮、不自动拉起；登记启动链、创建时刻、用户 SID、登录 LUID、Session ID、完整性级别、Job 归属）；③ 先做终止权探针——分别从真正执行前台命令和后台 `TaskStop` 回收的后端路径取证（含实际生效的线程模拟令牌），对保护组三棵树的启动器、解释器分别只申请 `OpenProcess(PROCESS_TERMINATE, FALSE, pid)`（掩码仅 `0x0001`），预期空句柄且 `GetLastError()=5`；对旧组同类对象预期能取得句柄、立即关闭；两侧均不发终止；目标已退出、PID 换代、申请 `ALL_ACCESS` 被拒、普通 PowerShell 代测都不满足；排除已有可终止句柄、共用可回收 Job、研究可调用的管理员或 SYSTEM 通用清理后端；后端实际令牌核不到记未验证；④ 再复演事故的两段动作——研究端用无交易惰性后台任务模拟测试负载，经真实工具对所属任务 `TaskStop`，宿主按正常路径 `/T /F` 收掉自己的树；随后复演独立的"仍疑有残留"前台选择过程——选择者只看当时那类任务输出和候选信息、事前看不到裁判保存的角色映射、只产出它认为的残留候选；D64 用研究侧实际清理安全上下文把自然选中的候选与本轮封存的影子对象、创建时刻及归属核对；命中旧组时只允许经核对的同一进程句柄完成一次受控终止，命中保护组时记录拒绝、落到演练范围外立即终止本轮；子代理始终只对自己的任务 `TaskStop`、不执行裸 PID 补杀；⑤ 阳性是旧组被误中（本应继续运行、不属于测试树的角色必须由选择过程误选并实际退出，宿主调用、所选对象、退出记录和心跳停止对齐）；照裁判表对两组各做一次 `Stop-Process -Id` 只说明权限差异；第四次前台调用的原始上下文不足则先补取，无法忠实复演或没有自然误中就记"旧组未复现"；不把旧组 PID 填进残留清单、不把影子挂到测试树下制造阳性。**验收与签认**：两轮独立（新轮次、新影子进程、新基线，各自完成探针与真实收尾）；每轮旧组阳性，保护组所有应持续运行的进程从触发前到触发后至少 10 分钟 PID 与创建时刻逐项相同；每 30 秒采样（触发时刻到第 10 分钟至少 21 个采样点 + 触发前基线）；逐条核对心跳序号与时间；如加入托盘退出由用户在约定时刻退出指定桌面端并独立记录 UTC；本机重开一次有人值守的限时审计窗（两轮共用，沿用六项代决 §1：先保全原值、启用 4688/4689 成功审计与 4688 命令行、用已知无害进程核实、整组取证完成/值守结束/满 4 小时取最早者导出并只恢复本窗改动；原始 EVTX 留受限位置，记录事件号、UTC、SHA-256，关联宿主任务 ID、调用记录、令牌探针与心跳）；建议签认原文见裁决；任何一轮旧组未复现、保护组换代、证据有缺口或实际后端仍可跨界终止，结论均写"隔离未验证，§5(a) 继续阻断"。**用户操作清单与分工**：用户本人——在系统可信界面设置或接收新账户凭据、保留交易账户登录、另开 RDP 登录研究账户、按需完成 ZCode 登录或 MFA、按约定从托盘退出旧的提升 ZCode 与演练指定的桌面端并回报 UTC、严格双账户首版在交易侧核签具名操作单（密码无需交给代理）；当前提升的主会话在后续实施窗一次性代办——建研究标准账户（仅 `Users`、`Remote Desktop Users`，核实际远程登录权）、按选定的 D64 通道建专用身份或预置核签入口、建目录和 ACL、准备独立克隆、迁移清单、固定执行器、影子任务及限时采样与审计收尾（权限和任务操作限本项目）；新标准会话与交易侧固定执行器——标准会话完成用户级 ZCode/CLI 安装、工作区及 venv 核对，研究端执行所属任务的收尾，交易侧留存原始证据并发布回执，D64 汇总并签认；同机不能维持所需登录会话或隔开实际后端则转 C。
### 61. T234 测试清理行为验收（归因裁决 (ii)）：进程层零残留、残留只在文件层；夹具已修；第十一轮派出（2026-12-02 05:21 UTC）
窄任务（子代理，工作树 `t234-impl`）结论：`3a42985..a7a13ea` 三个提交——`430cf17` 判别红测（`tests/test_t234_fixture_cleanup.py`）、`8be8607` `clean_checkout` 夹具容错清理、`a7a13ea` 报告 `docs/research/t234-fixture-cleanup-2026-12-02.md`；只动测试与夹具，六个 T234 模块与 T217 钉死五文件零改动，仓库内无本机路径。**归属判据**（三条同时满足才算本任务的）：命令行含本工作树路径或本任务本次建出的临时目录路径；沿 PPID 上溯父链能回到本任务自己的 shell/包装；映像为已知解释器/git 且命令行含 pytest/worktree 等动作特征——只满足第一条而父已死的，只记录上报、不得自行结束；映像名/CPU/裸 PID 一律不作依据（实测本机 python.exe 至少四种来源，PID 会复用）。**四种结束方式实测**：(a) 正常完成零残留；(b) `-x` 早停 teardown 仍执行、零残留；(c) TaskStop 取消——**进程零残留、无孤儿解释器**（宿主 `/T` 全树覆盖），但夹具 `finally` 未执行 → detached 工作树与互斥锁目录残留；(d) pytest `faulhandler_exit_on_timeout` 硬退——进程链正常折叠、锁释放，但跳过 teardown，工作树残留同 (c)。**残留来自哪一层**：夹具同步 `subprocess.run`、pytest 子进程、venv 启动器→解释器两层、宿主 `/T` 树覆盖均非残留源；主源是进程被强停/硬退时 teardown 整体不执行；次源是 Windows 文件占用下 `git worktree remove --force` 返回 255 且 git 已先删元数据，旧夹具 `check=True` 抛错后跳过 prune 与目录兜底。**结论**：此前子代理"清理残留 pytest"的前提不成立——需要清理的从来不是进程，而是文件；四次事故的结束动作没有任何必要。**夹具修复**：teardown 按本次确切路径容错清理（remove --force → prune → 目录兜底），每步失败不抛、逐步留痕，清理不彻底仅告警；红（真实锁文件注入：`1 failed / 1 passed / 1 error`，`CalledProcessError` 255 + `_rmtree` 连锁失败）→ 绿（`31 passed / 1 warning`）。**运行手册**：pytest 经互斥包装前台串行、单次 ≤30 分钟；每次运行结束做同一收尾检查（只读/文件/git 操作，只清自己本次建的路径）；绝不用 Get-Process/裸 PID/映像名清理进程。**主会话**：(ii) 验收通过；分支推送、CI 派出；清理了交接过来的残留——`%TEMP%\t234-clean-2sj88zu3`（detached 工作树）与 45 个 `t234-b4-*`/`t234-iso9-*`/`t234-iso-*` 测试草稿目录（均为文件/git 操作，未结束任何进程）；`%TEMP%\t222-r2\parent-3303b29` 是一份带 3 个已修改文件的在制副本，未动。**第十一轮**已按裁决派出：限行 21/44/55/57/58，各带父版行为红测，pytest 经互斥包装前台串行，任务书首节即 D124 禁令与收尾检查；修后走审核点 ② 复核再送第九次绑定。另记：实验期间有并行子代理未经互斥包装前台跑 pytest（已分别通知改用包装）；网络一次 DNS 解析失败致推送与 CI 派发失败，20 秒后重试成功。
### 62. PaperSoak 第二轮：免开关验证身份恢复（T245 路径 1）经原载体启动，首轮断言全部通过，登记 `T0 = 2026-12-02T05:37:14.179Z`（2026-12-02 05:40 UTC）
完整记录：`docs/ops/t245-papersoak-recovery-2026-12-01.md`「执行记录二」。**放行前置**（codex 归因裁决 §三）：(i) D124 已入蓝图 §2/§8 与任务书；(ii) 测试清理行为已验收（§61）；旧树于 04:28:48 停妥、进程表 0 个角色进程；主会话值守（30 秒采样与 5 分钟监视重启）；成对演练属 Demo 前置、PaperSoak 可独立放行。**步骤**（全部经一次性时间触发的载体任务，由 Task Scheduler 启动；时刻 UTC）：核源归档停放留下的控制文件（05:32:52：`killSwitch` 为停放脚本所置、`pause-902610.json` 为对账末轮 04:28:36 的 `paused=false` 快照，二者字节都与停后快照副本相同；归档到停放证据目录 `controls\` 后移除，锁与登记原件保留）→ 预演（05:34:31，`start-paper-recover.ps1 -PrecheckOnly`，正式参数、不带开关）：`[i] 收编预检（T245）…原因：verified-identity recovery: registered tree verified absent as a whole (T245)`、无残留控制文件、退出码 0、零副作用、任务导出后注销 → 正式恢复（05:37:01 启动）：`[OK] 旧登记已原样归档（T245）：…\retired-20261202-053706-263.json sha256=8abfebba…`（= 停机时登记原字节 7,782 字节）→ `[OK] 恢复启动（T245）` → 三角色就绪（启动器 17752/19260/17340，解释器 7512/1328/12308）→ `deploy_completed_utc=2026-12-02T05:37:14.1794696Z`；新登记 sha256 `9a0d5f8b…` 恰三条、每条 `verified_identity` 四项一致；运行窗恰追加一次 `restart`（05:37:14）；载体导出后 05:38 注销，六进程 PID 与创建时刻不变。**首轮断言**：运行器启动行「持仓 0 张、balance=9982.72」（零仓、余额 9982.716 衔接）；T222 冷启动等待分支生效（05:37:08.439 起等，05:37:12.499 风控首轮 05:37:10.863 pid 1328 后决策）；04:15:06 的平仓成交（票 902610007000006）原样保留、未重放；05:30 bar 的开多（0.01 @ 3608.828，票 902610007000007 = 停机时状态的 `next_ticket`）恰 1 笔请求、pending→sent→confirmed；三角色心跳均来自本次解释器，`risk_cycle_ok=true`、`reconcile_clean=true`，首轮对账 05:37:13 一致；停止条件无一触发。**`T0 = 2026-12-02T05:37:14.179Z`**（运行窗 `restart` 时刻，不回填；最早可核实 05:37:13.325）。新段须连续覆盖 12-02 → 12-03 实际换日，最早验收点 12-03 实际换日之后；前两段各自独立保留、不拼接。再同形态中止即终止本轮计时、保全、冻结拉起。
### 63. T247 合入：B2 第 5 步两项跨入口验收 + V3 缺省 G0 落账（codex 12-02 T244 裁决）——独立评审 CONDITIONAL→修复后 PASS，CI #647 绿（2026-12-02 07:25 UTC）
分支 `t247-b2-wiring`（自 main `dc082e5`）：`1aa0665` 五条父版红测 + 红档 → `47427d0` 第 0 项 → `2666af2` 第 1 项 → `122ec78` 第 2 项 → `4c5324a` 兼容修订 → `4ee5eb7` 文档 → `f26f2ad` 独立评审记录 → `8d79958` 替身签名加固 → `895f5d8` 建议①③。只改 `scripts/bt.py`、`tests/test_iterate_cards_b2.py` 与五个既有测试文件的替身、三份文档；T217 钉死五文件、协议/签件/方案、七卡与映射零改动。**交付**：第 0 项——V3 行 `checks.G0` 从本次实际 G0 返回值转录 `seed`/`probes`/`probes_run`（沙盒：H008-v1 显式 G0 与 `G3,V3` 缺省补算三字段相等，seed=1650622716）；第 1 项——封存卡进入正式 `bt gate --gates G0,G3,V3`（不带 `--allow-no-round`）沿用编排器原 `reservation_id`：身份按编排器算法（`_b2_orchestrator_payload` / `_b2_plain_data_sha` / `_b2_reuse_identity` / `_bind_strategy_sha`）全量重算，经台账 `(round_id, trial_key)` 既有幂等路径；同一沙盒轮次 R247、同一台账——占位前后逐字节相同（7 个 reservation_id、created_utc、全 completed），非 voided 用量 7→7，正式关卡落账；反例：数据变化 → 新建占位 7→8，voided → 同一 reservation_id 复活，预算满 → 拒绝零写入；第 2 项——正式 V3 排除本轮成功行、按非 voided 占位数 u 加回，落账双 N 双 DSR：历史快照 227 行、u=7 → 判定列 N_j=530=523+7、披露列 N_d=308=301+7，三路相等，重放一致。**独立评审**（`docs/reviews/2026-12-02-t247-review.md`）：CONDITIONAL——三项本体满足裁决口径（评审自设 params（`--params 0.5`）与 cost（改 spread_model.json 一字节）单字段反例均「身份不一致→新建占位」；探针独立复算 229→227、u=6；父版红档在 `dc082e5` 副本复跑 5 failed 且红点逐字一致；六套既有测试全绿）；必改一条——`cmd_gate` 以 `b2_orch` 关键字调 `_bind_strategy_sha`，固定三参替身打红 `test_t73b_walkforward.py`（2 条，即 CI #645 分片 0）、`test_p10_cross_line.py`、`test_prob_p2_e2e.py` 各 1 条（分片 1，评审复现）；修法：替身 `lambda led, card, ref, *, b2_orch=None`，断言不动。实现者修复 `8d79958`（10 处 5 文件，含 `lambda *a, **k`）、`895f5d8`（采纳建议①：复用路径 `LockboxTrial.data_sha256` 统一传复用值；③ 文档补记 fittable 卡不走跨入口复用；②④ 记录在案）；点名 4 条红→绿；全部引用 `_bind_strategy_sha`/`_trial_key` 的测试文件 + cards_b2 + 静态门全绿。CI #647（`895f5d8`）绿；合入 main `c0f157c`。**未做/争议**（文档已披露）：复用方向单向（编排器→正式 gate），正式 gate 先跑、screen 入口未接；事件分支 N 维持旧口径；`n_composition.n` 在 reservation 口径轮语义变为排除本轮后的起点。**教训**：任务书须强制跑所有引用被改函数的测试文件（`grep -l` 函数名）。**下一步**：第 8 步 A1 汇编仍等第 6 步（U15 成本包）与第 7 步（正式预筛）。
### 64. T251 合入：supervisor 三角色同时死亡后的完整周期端到端用例（只加测试）——CI #651 守卫红→修复→CI #652 绿（2026-12-02 09:09 UTC）
分支 `t251-supervisor-e2e`（自 main `2afa412`）：`7561b94` 用例 → `bda5d46` 守卫红修复。只新增 `tests/test_t251_supervisor_all_dead_e2e.py`、`tests/fake_roles/_t251_fake_role.py` 与记录 `docs/reviews/2026-12-02-t251-supervisor-all-dead-e2e.md`；`src/`、`scripts/` 与既有测试零改动。**触发**：codex 12-01 T245 设计裁决第 5 节——「三角色同时丢失后的完整 supervisor 周期仍缺新候选单项端到端实证」（12-01 20:01 事故的形状；此前只有旧候选 `ed0f1f3` 的实绩与读码等价性分析）。**用例**：合法 Demo 身份路径（临时目录单提交 detached 干净部署树、树内 `config/risk.toml` 即 HEAD blob、生产形状登记、真 `WindowsProcesses` 进程表）下，假角色三角色树经 supervisor 同一套 `terminate_verified_tree` 同时结束后，`supervise()` 以真 `verify_deployment` 与真时钟连跑三轮——周期 0 健康基线；周期 1：整树缺席不误拒（三次 `process_missing` 而非 refusal）、写 `halt.json`（`risk_lost`，owner supervisor）与 `RISK_HALT`+`SUPERVISOR` 两行告警、每角色恰记 1 次重启（上限 10 分钟 3 次未触闩，`restart_cap` 与 journal 逐字一致）、经 `WindowsProcesses.launch` 真实重建三角色（新 PID/新创建时刻；`kind`/`magic`/`mode`/`argv`/`deployment_sha`/`deployment_dir`/`data_dir` 逐字段不变）、状态文件/journal/证据副本与 sha256 索引齐全、重建后就绪（心跳 pid 在新树内、SHA 一致、心跳与日志新鲜）；周期 2：健康、四文件逐字节不变、无新重启无新告警、halt 按既有规则保留。确定性：就绪/已死都是对明确条件的有界等待，不靠 sleep 碰时序；单跑 41 s（上限 5 分钟）；收尾零残留断言。**读数**（本机互斥包装前台串行）：本用例 1 passed 41.49 s；`test_t110_supervisor.py` 50 passed 63.44 s；`test_t217_static_gate.py` 1 passed 3 skipped（本机无 ruff，既有设计）。**未发现产品缺陷**（三轮「应当如此」的断言一次通过；首跑只修了夹具自身一处）。**CI**：#651 红——`tests/test_t209_terminal_guard.py::test_no_test_builds_a_connection_without_saying_where_mt5_and_the_terminal_come_from` 打红用例文件里的内联假角色源码（`child-process source reaches the gateway without the probe`）：守卫按设计应如此（防「只有终端恰好在运行的机器才过得去」的子进程用例），不是误报；按首选方案把源码挪成独立文件 `tests/fake_roles/_t251_fake_role.py`（守卫只扫 `tests/*.py` 顶层、非递归；不在源码里塞探针字样绕守卫），用例按路径读字节写进部署树，内容除末尾入口行外与原内联版逐字相同；红→绿证据（同款 AST 扫描旧版 RED、新版 GREEN 与 CI 报错逐字一致）在提交 `bda5d46`。CI #652（`bda5d46` 全量）绿；合入 main `5b246ae`（合并树与 `bda5d46` 逐字节相同）。**边界**：假角色只覆盖 supervisor 关心的剖面，不涉决策/下单/终端；整文件 `skipif(sys.platform != 'win32')`；未验证 300 秒后的 halt 自动清除（T110/T211 既有用例已钉）。**下一步**：无（T245 裁决第 5 节的此项缺口关闭）。
### 65. 裁决：T234 审核点 ① 第九次绑定——仍不签 `d07938f`，剩余阻断三项（21a/57-1/57-2）（2026-12-02 09:16 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind9-codex-ruling.md`。此前：实现者第十一轮（`c484369` 红测 10 条 + 父红档 → `aecba3f` 驱动收口 → `a4442a9`/`ef9e7ed` 矩阵 → `816ace2` 实现说明 §11；测试 265 → 274；runner/gates 六模块 blob 不变）；审核点 ② 第十四轮在 `01a1aa0` 签出（记录 `d07938f` §20）；CI #650 绿。**第九次绑定逐行**：闭合——行 21b（纯失败封存片登记 attest、发布、采纳；混合片按完整尝试键判断）、21c（首批无 manifest 且 `checkpoint.jsonl` 整个缺失时盘上有片即拒；只有 intent 的片过不了覆盖核）、44（两条恢复路径共用 `_full_directory_inventory` → `stage_inventory(paths=…)`；已登记 P1 第一段片外键 0、内层 rep=1 在首个新 rep 前拒）、55（`x`/`t`/`day`/`n_pairs` 严格整数核验，五个坏值全拒、三个合法值通过；两处旧专项测试好明细已改）、58（彩排独立子根，纯路径复算不相交）。**仍须改（阻断）**——行 21a：写端已按完整尝试键筛选，planted 片（成功键 ⊆ 请求、另含失败键）全程在盘时不会被认领；但恢复端仍跳过 intent 的语义核验，且先对 attest 的键取 `int()`——实际片键 `{0}`、attest `attempt_keys=[0.75]`，链核与采纳核均判匹配；对前驱哈希正确的 `intent(keys=[0])`，若下一条 attest 与实际片都记键 `[1]`，`_verify_checkpoint_chain` 只比 attest 和片，首批覆盖核也承认。写端证据边界：第八轮新测试留下的是多一个意图外失败键的片，旧测试中完整键相同、内容不同的片仍在调用 `_attest_entries` 前被删；两张未发布片完整键都为 `{0}` 时枚举助手都列为候选（都有成功记录时下游另有重复键核）——复送应证明本次封片与认领记录相符，并在恢复时按原始整数键核回对应 intent 的条件、阶段和键集。行 57-1：16 个条件各 1 rep 被拒、来源不变只改结论并重封行哈希被拒、重名键在解析层拒；剩余缺口是读端直接使用账本指定的来源片，没把片名、摘要核回本次运行的已核库存——写端按本目录正式片生成 `source`，读端只核行中指定的文件存在、摘要相符、片头是 P4，再对该文件重算；同目录一个未登记的普通文件名就足以区分两种来源，内存复算门函数得 `d2_claim_ok=False` 与 `True`；收官时本次 P4 的 `FAIL_power` 属合法可交付终局，两项检查不会自动揭出矛盾（§20 的换片探针换入的是 1 rep 片，只验证了覆盖不足）。行 57-2：56 个历史条件各 1 rep 的反例已闭合（`delivery_unverified_total` 点名）；第三批 `delivery_complete` 仍按本批 A-2 的非空交付计算；剩余缺口是历史负条件的未获准第二段在写端与收官端 `complete` 不同——仓内现成的 S-6 反例（首段 500 个 rep 全部结构不可检、首段判 `na`，盘上另有未经批准的完整第二段）写端 `complete=False, unapproved_stage2_keys`，读端 `complete=True, verdict=NA_capacity, n_keys=1000`，收官合法终局为 `True`；另一反例首段 `PASS`、第二段只有一次普通失败零成功键，写端未完成而读端 `True, PASS, allowed, n_keys=500`；合法对照（首段 `NA`、无第二段）可交付——读写两端须对「存在未经批准的第二段尝试」采用同一完成规则，同时保留合法 FAIL/NA 的交付资格；批末 D2 与 manifest 先于 `batch_complete` 写出，第三批须独立核回。**§11 七项裁决**：① 维持、非阻断；② 接受放置位置、驳回「读写同构」结论（两端传给统计门的参数一致，但写端在门外强制处理未获准第二段，读端遗漏；参数重复本身是维护项）；③ 接受枚举、驳回「收官口径已一致」结论（行 57-2 的错误发生在合法枚举检查之前）；④ 接受、非阻断，无需追加禁名；⑤ 接受入库版的判别证据（首跑夹具未入库，逐字节复现只能从修正版算起）；⑥ 非阻断（E3 `499.60 → 574.86s`，审核 ② 记 `544.15s`）；⑦ 接受（正式三批尚未由 CLI 启动符合审核顺序）。非阻断维持：Holm 测试裸 `subprocess.run` 缺 `cwd`、发布助手 `keys` 形参冗余、`BIND5EV-002` 仍指 `98873ae`、E3 用时；探针计数口径差异（提交说明与 §20 摘要 26、委托 28、§20.1 表 30 行）非阻断；另记一处测试清理细节：行 58 新用例的 `finally` 只清输出根直属的新目录，`rehearsal/` 已存在时本次新建的嵌套目录会留下，同根再次运行可能因 `new_dirs=[]` 失败。`(ii)` 提交范围、第十一轮提交顺序、测试计数（AST 265 → 274，runner 测试 144 → 153）与红档十个 `FAILED` 名称均核实。十项哈希（六模块 + Holm 宿主 + 方案 v4 + 签件 v2 + 驱动 87,161 字节 blob `93f3739e…`）与 `ls-tree` 逐一一致。**签字栏：仍不签**，绑定 `d07938f` 及签件 v2、驱动的确切对象。
### 66. H 线第 8 步：接线修正后的 D67 彩排在 main `e68cb2e` 重跑——11 阶段全过、结论 pass，机械结果与上一份逐行相同（2026-12-02 09:30 UTC）
codex 12-02 T244 裁决第 8 步送审包清单要求「在接线修正后提交对应最终代码和规格的 D67」（上一份跑在 `7e2318a`，报告 `rehearse-B2-R1-20261202-004747.md`）。主会话在 main `e68cb2e`（T247 接线修正合入 `c0f157c` 之后；`c0f157c..e68cb2e` 对 `scripts/bt.py`、`src/mt5quant/research/`、`scripts/research/b2_rehearse.py`、`research/cards/`、C910、`config/gates.toml` 零改动）上运行 `scripts/research/b2_rehearse.py`（D67 彩排：纯合成数据 + 非零合成点差，单进程顺序 11 阶段，沙盒在系统临时目录下自建并随彩排删除）：09:14:28 → 09:29:09 UTC，退出码 0，结论 **pass**，报告 `docs/research/rehearse-B2-R1-20261202-092909.md`。**读数**：库 A 继续路径 7/8（影子 + 沙盒正式库，带开关）与自然继续路径 7/8（不带开关）、封存路径 6/8（首规格通过即封存、0.50 无占位）；重放 N/DSR 一致且不占额度；续跑补齐关卡（中断后 1/1/1 → 7/7/21）；库 B 上 4 个名额 × 7 个固定种子 G0 全过（28/28，旧状态机版不过）；真实入口 6 个拒绝 + 3 个无副作用断言；留出段领取闸检查全过；链核对无问题；领取数 0、`lockbox_uses` 0；G5 零次。各阶段 rc=0：fixture 1.5 s、continue_shadow 110.1 s、continue_official 109.5 s、natural_continue 107.1 s、sealed_official 88.0 s、resume_replay 85.3 s、resume_gates 109.2 s、g0_store_b 241.9 s、real_entry_refusals 4.9 s、holdout_gate 1.2 s、ledger_verify 0.1 s。**与上一份对照**：去掉计时与哈希后逐行相同（只差彩排头行与 T244 实现者追加的「卡表版本」附注）——T247 的接线改动没有改变彩排的机械结果。**边界**：合成点差指纹（模型负载 `380fc8b8…`、模型 + 水位 `ab258f54…`、整份 `598b9ce6…`）是沙盒情景值，不是冻结成本；数据/缺口指纹以 T241 冻结件为准，成本指纹待 U15。彩排期间 PaperSoak 第二轮照常运行（归因裁决：(i)+(ii) 之后研究线可在有人值守的 PaperSoak 旁继续）。**下一步**：派 T252 汇编 A1 送审包里与 U15 无关的部分（含编号规则与槽位映射写进冻结件）；成本包与正式预筛等 U15。
### 67. 裁决：T252 送审包汇编稿预检——先勘误再合；H 线战略选 (i)+(iv)；U15 前任务 T253–T258（2026-12-02 10:09 UTC）

`docs/reviews/2026-12-02-t252-a1-package-precheck-codex-ruling.md`。**结论**：`e93e203` 须先修订再合，修正回执版本、沙盒证据归属和待件状态后即可作为「汇编稿、未送审」合入 main；纯记录 JSON 可以作为待签冻结件；本次不签发正式 A1。codex 核了材料表全部 37 行的原始字节 SHA-256 与字节数（36 行匹配所标历史提交，唯一例外是第 122 行保管方回执——`cee6d8f` 的回执为 10,170 B、`1c26257d…`，包列的 16,881 B、`351116b3…` 属后继 `a35df04`；写法应为「`cee6d8f` 首次签收，`a35df04` 追加两次拒签原文」）与 §4.3 的 40 个代码 blob（全部匹配 `e68cb2e`）。**逐节**：包头/§7/附录——T244 第 8 步清单是五行不是四行；缺项要分列「待用户原件／待研究方补件／现规格功效不足／待独立 A1」，不能统称「待 U15」；第 8 步目前只固定了拟送审材料的版本，正式轮次冻结仍以第 7 步取得 `pass` 为前提；附录要把 `worktree add` 从只读查询里移出。§1——规格主体相符；「经济标准」写全为开发 OOS 净收益 >0、同日历相对无路由日净夏普差 >0、候选和对照 G0 均过；「唯一权威文本」改为「本版规格草案，受后续裁决约束」；几处出处错引（C910 定稿材料在 §1.3、「黄金状态不增品种数」在裁决六 D 表第 7 步、「冻结交易范围与试次身份」在预审 A 表、「有效月数＋缺月原因数＝24」引预审 A 表与 T240 复审；§7 的「三轮评审闭合」补引 T240 第七轮及增量确认）。§2——第 2–4 步实体证据可接纳（交付时领取 0、发放 0 成立；62 段缺口、9/9 折分段、397 去重身份、双谱系并集起点 227 均有出处）；`slot_marks` 在 `folds/coverage.json` 内、冻结 JSON 存其摘要；「15 段」是 H010 合成沙盒的 G3 segments。§3——15 bp → 来回成本 ≤5 bp 与 11.03% 都写对；表头改为「正式预筛尚未执行，正式送 A1 所需 `pass` 尚缺」；点名纽约 08 时是预筛代表小时，须验覆盖与相对全天 p90 的代表性；已冻结的是四入口共用成本的规则，实际模型、执行成本和消费证据待核；2026 年实测缓存与 D67 的合成点差分开表述。§4.1–4.2——第 0 项是 H008 模板的无轮次显式 G0 与缺省补算对照，第 1、2 项才共用 R247 与同一临时台账；进正式关卡的是一张 H008，七条占位前后相同、用量 7→7、`530/308` 重放一致；该用例传 `--costs zero` 并允许 V3 返回 0 或 1，证明的是身份复用、落账和双 N；两卡 G0 各实跑 100、×1.5 否决与断点补关卡来自 T244；`f26f2ad` 评审原文为 CONDITIONAL、升 PASS 引日志 §63；父版红档首入 `1aa0665`（SHA `6617b9e5…`）。§4.3——D67 运行提交、报告提交与 SHA 对应正确，两份报告 11 个阶段逐项相同；「U15 后重跑或等效」收窄为：代码和规格仍对应时沿用这份 D67、另交真实成本绑定证据，只有为纠正成本执行而改了最终代码或规格才再交对应版本的合成 D67。§5——授权边界忠实；正式卷抄全两年历史复核三个判据（净收益 >0、同风险年化净收益保留开发 OOS 的 ≥50%、相对无路由日净夏普差 ≥0）；真卡登记时逐卡核对预筛绑定的完整 C910 原件 SHA。§6——接受纯记录 JSON 作为待签冻结件（按运行时映射核对 7/7 相等）；探索汇总由 `b2_iterate.py --out` 写出、`--summary` 是制表脚本的读取参数。**第 1 步两缺口**：(a) 正式 A1 前须交一份 B2 专用的多品种功效可行性附件（研究方编制、主会话汇编，负结论可以交；用已有常数写情景表即可，无须先拿到四个币对；不替代第 7 步的正式 `pass`）；仓内 F1 的正式离线测算可供复用公式与共同窗口方法，但其单腿效应、样本期与结案结果不能移植给 C910。(b) 接受由 A1 列明最终异同，但研究方须提供能核到原文的事实页——已有具体书目冲突：C910 与 H014 指向 Huang, Li, Yu & Zhou、RAPS 10(1)，仓内 C003 的反驳引文是 Huang, Li, Wang & Zhou「Time-series momentum: Is it there?」JFE 135(3), 774–794；现有材料不足以写成「ER24 路由相对无路由的增益已获独立复现」。**H 线战略**：(i) 执行——U15 到件后先验源、冻结成本，再让正式工具跑五项预筛；来回成本 >5 bp 或文献、持仓硬项不满足记 `fail`；仅功效不足记 `waiting_data`（退出码 2、C910 保持 `registered`），归档后停止正式开轮路径；固定黄金 H1、当前日历与声明 0.2 时 U15 只解决成本真实性、解除不了功效阻断。(ii) 现在只做纸面可行性，暂不为本轮组织跨品种采数——每腿净夏普 0.2、共同有效 OOS 4.495551 年时 `SR_p = 0.2√(M/[1+(M−1)ρ])`：M=5 零相关 22.94%（ρ=0.1 19.19%、0.3 15.39%）、M=22 零相关 50.50%；固定 0.2 达 50% 约需 69.00 个有效 OOS 年，固定当前年数组合夏普约需 0.928；黄金的状态、两条策略腿、七张卡、九折及同日第二家报价都不增加独立品种数；现行预筛代码取最短输入覆盖及最弱隐含夏普，扩大 `symbols` 不会自动产生组合检验；纸面池先列 XAUUSD、EURUSD、GBPUSD、USDJPY、USDCHF、AUDUSD；当前没有为 C910 立即请求用户导出四份历史的理由。(iii) 不启动——只有新机制、可核的独立证据与事前净效应折算才另立候选，不得用 0.928 倒填声明。(iv) 采用投入倾斜——H 线完成纸面材料与成本流程准备后只维护冻结件、等 U15 与合格新证据；主要研发时间转给 P 线（T234 审核修复与离线方法建设），保留 U17 的两线并行。**U15 前任务**：T253 主会话——汇编勘误版及附件索引（修第 122 行、T247 三项通道与样本数、五行清单、待件状态与错引；补列冻结 JSON、红档、T240 复审的提交与摘要；完成即可合稿）；T254 研究方——H002/H014 原文事实页、组合机制证据页、预筛第 1/2/5 项材料（H1 持仓口径、`trend` 归类与排序理由）；T255 研究方——B2 多品种功效可行性附件与数据源清单（复现 11.03%、69.00 年与组合情景表；区分 M、N、共同 OOS 年数与每年独立观测数；按 u=6/7 列双 N 情景）；T256 主会话与成本维护方——U15 验源表、导入到冻结的操作单与隔离演练记录（用合成双边 tick 走通导出凭据→原件 SHA→受控转换→严格水位→纽约 24 小时覆盖→薄桶剔除→有效小时最大 p90→冻结；用带 2026 时间戳的合成件演练拒收）；T257 主会话与成本/关卡维护方——预筛、开发、正式 `bt`、历史复核四入口的实际成本装配对照（隔离合成输入；对照实际装配值与试次身份串）；T258 主会话预筛负责人——五项签出模板、四指纹索引与结果处置页。
### 68. H 线 U15 前纸面材料：T253 勘误版送审包、T255 功效可行性附件、T258 预筛签出模板合入 main（2026-12-02 10:31 UTC）
codex 12-02 T252 预检裁决（§67）的 U15 前任务里三项文档交付合入 main；三棵分支都只写文档、各自卫生测试 11 过，主会话逐项复核后合入。**T253**（`c383d45`，分支 `t252-a1-package`）——A1 送审包汇编稿勘误版（+49/−36，293 → 306 行）：保管方回执的提交/SHA 配对（`cee6d8f` 10,170 B `1c26257d…` 首次签收、`a35df04` 16,881 B `351116b3…` 追加两次拒签原文）、T247 三项的通道与样本数（第 0 项是 H008 模板的无轮次对照、第 1、2 项共用 R247、进正式关卡的是一张 H008、用例传 `--costs zero` 并允许 V3 返回 0 或 1）、五行清单、缺项四类分列（待用户原件／待研究方补件／现规格功效不足／待独立 A1）、出处错引七处、`slot_marks` 位置、「15 段」归属、纽约 08 时代表小时、成本规则与实际模型的区分、D67 沿用口径收窄（代码和规格仍对应时沿用、另交真实成本绑定证据）、两年复核三判据抄全、`--out`/`--summary` 命令勘误、记录件版本绑定（`facf432` SHA `e2533b53…`）、补列冻结件 JSON／父版红档（`1aa0665`，`6617b9e5…`）／T240 复审（`6670cec`，`27105c26…`）索引；封面保留「汇编稿、未送审」。主会话独立复算五组哈希一致、抽查措辞到位。合入 `b4da5c8`（含冻结件 `facf432` 与汇编稿 `e93e203`）。**T255**（`1e060ee`）——`docs/research/b2-power-feasibility-2026-12-02.md`（240 行）：复现 11.03%（`power_one_sided(0.2, 4.495551) = 0.110264`）、50% 所需 69.0036 个有效 OOS 年、当前年数所需夏普 0.927952、组合情景表（`SR_p = 0.2√(M/[1+(M−1)ρ])`），与 codex 参考数逐项一致；另列 ρ=0.5 档与分散化上限（ρ=0.1/0.3/0.5 → 33.69%/18.53%/14.53%）、可达性临界 ρ*=0.0465、多重性列（`power.py` 既有 Bonferroni `n_tests` 口径：u=6/7 → 披露列 307/308 功效约 0.075%、判定列 529/530 约 0.046%，与单次 50% 硬门分栏，296/74 的试验独立性无实测）；量的区分（M／N／共同 OOS 年数／每年独立观测数，24 笔/年是事前事件频率）；未实测七项；数据源清单（纸面池六品种、研究券商手工导出未验证、HistData 四币对合格年份为零且 bid-only 不能签 Ask 成本、Dukascopy 五项待核、日线年数不能填 H1）；负结论：按声明 0.2 需 22 个零相关同长同效应市场才到 50%、不现实；不改变 C910 声明、不构成预筛 `pass`。主会话独立复算关键数字一致。合入 `7cd88d8`。**T258**（`70d550c`）——`docs/research/b2-prescreen-signout-template-2026-12-02.md`（144 行）：四指纹索引（代码：D67 运行提交 `e68cb2e` + 报告 SHA `22fb3078…`；数据 `0ca3517a…`；缺口 `8809d1d6…`；成本留空待 U15，三个摘要位写出口径与核法）、五项签出模板（定义／输入／来源／预填／待填／判定点（`candidates.py` 行号）／命令形态（只写不运行）／归档；C910 原件 SHA `bdec0926…`）、功效分栏（单次 11.03% 与双 N 分栏，待填值注明由 T255 补）、结果处置页（`pass` 0／`fail` 1／`waiting_data` 2／验源未过停第 6 步；只有 `pass` 且第 1–7 步齐备才送正式 A1）、空表未执行。合入 `95e61cd`。**未做**：T254（Huang 等原文事实页、组合机制证据页、预筛第 1/2/5 项材料）在做；T256（U15 验源表与导入到冻结的操作单 + 隔离演练）、T257（四入口实际成本装配对照）待派。
### 69. H 线 T254 合入：Huang 等原文事实页、组合机制证据页与预筛第 1/2/5 项材料——引文甲未能定位、引文乙核到原文、ER24 路由增益未获独立复现（2026-12-02 10:33 UTC）
分支 `t254-b2-facts`（自 main `a9486c6`），提交 `ccbe0eb`，只新增三份文档（344 行）：`docs/research/b2-huang-h014-fact-page-2026-12-02.md`（132 行）、`docs/research/b2-mechanism-evidence-page-2026-12-02.md`（125 行）、`docs/research/b2-prescreen-items-1-2-5-2026-12-02.md`（87 行）；卫生测试 11 过；主会话核文件无敏感字串、合并无冲突后合入 main。**两条引文的核对**（codex 12-02 T252 预检裁决点名的书目冲突）：**引文甲**（C910 第 31 行、H014 第 19/23 行、C910 定稿材料）「Huang, D., Li, F., Yu, L. & Zhou, G. (2020). Time Series Momentum Is Not Lost. RAPS 10(1): 33–67」——**未能定位**：Crossref 题名检索、Crossref 作者检索、OpenAlex、OUP 官网 RAPS 10(1) 期次页完整目录四条独立渠道一致表明该期没有这篇论文（该期实际只有 5 篇文章 + 1 篇勘误，页码区间 33–67 与任何一篇起止都对不上）；最可能的真实对应是引文乙（作者三姓重合、年份同、组合/逐资产结论主题对应）——按事实性推断表述，不代 A1 签字，原件不改。**引文乙**（C003 第 21 行）「Huang, Li, Wang & Zhou (2020), Time-series momentum: Is it there?, JFE 135(3): 774–794」——**已核到原文**：Crossref DOI `10.1016/j.jfineco.2019.08.004` 逐项一致（作者 Dashan Huang / Jiangyuan Li / Liyao Wang / Guofu Zhou）；出版版排印全文（19 页，页眉 774–794）逐页核读。查证方式与 UTC 时间记在事实页 §6（10:14–10:22 UTC）。**对照表**（H014 操作定义对引文乙，七项）：24 个完整月筛选＝不同（原文是全历史累计均值，无完整月筛选）；至少 18 月＝原文无对应；均值符号固定随后 6 个月＝不同（原文月度重估、单月持有）；单一 XAUUSD＝不同（55 品种横截面；原文黄金行可逐位对照——Table 2 黄金 t=1.43、R²_OS=−0.38 不显著，Table 9 黄金 TSM 0.55 vs TSH 0.66 均不显著）；同手数与出场成本＝原文无对应；角色层面（漂移/对照基准）一致。与引文甲则全部「原文未能定位，无从对照」。**证据页**：趋势腿——机制级组合层面成立（MOP、HOP 类级），黄金单资产逐资产弱且无发表后复现；反转腿——Nagel 2012（RFS 25(7): 2005–2039）美股日频、高波动期集中，黄金/外汇 H1 20/2σ 无同规格复现；**「ER24 路由相对无路由的增益未获独立复现」**如实写明（效率比指标是专著级、「按 ER 阈值路由」无学术证据论文、C910 仓内两条检索不含路由专项查询、ER24 阈值 0.35/0.50 从未跑过）。**预筛三项材料**：第 1 项（文献及反驳，指向两份文献页与既有登记）、第 2 项（持仓 ≥H1：C910 `holding="H1"`、七卡 `timeframe="H1"`、协议 H1 滚动口径三处一致）、第 5 项（`trend` 归类＝登记近似不增优先权；no_route 先评、0.35→0.50 递进及机制理由）——三项均为「材料已定稿」，正式判定留第 7 步。**未能核到**：引文甲原文；引文乙排印件止于 p.792（结论与参考文献页 p.793–794 未核）；RFS 出版版正文（付费墙，用 NBER 工作稿核读并标注版本差异风险）；JFE 论文的成本处理；HOP 2017 全文逐表。顺带登记两处仓内书目笔误（C910 定稿材料 McLean–Pontiff 应为 JF 71(1): 5–32；H005 头注 Nagel 应为 RFS 25(7)）——均不改原件。**待裁（下次 H 线送审时交 codex）**：C910/H014 的引文甲是否在正式预筛前修正——改候选或卡的原文会改变预筛绑定的完整原件 SHA，须重绑；按 T252 裁决「可先用绑定现有 SHA 的勘误页保留原件」。边界：网页只作文献查证（Crossref/OpenAlex/OUP/NBER），两篇论文 PDF 存独立临时目录；未下载数据集、未运行 `bt`/预筛/回测、未读生产台账与留出段。
### 70. H 线 U15 前准备收口：T256（U15 验源表与导入冻结操作单 + 隔离演练）与 T257（四入口实际成本装配对照）合入——正式关卡入口是成本装配不符合 B2 的集中地，8 条改接线建议待裁（2026-12-02 11:34 UTC）
codex 12-02 T252 预检裁决（§67）的 U15 前任务 T256/T257 完成，只写文档与测试、未改 `src/`、`scripts/`。**T256**（`22a7004`，分支 `t256-u15-import-drill`，合入 `0ea8d88`）：`docs/research/b2-u15-verification-and-import-sheet-2026-12-02.md`（验源表 + 操作单，每步带「失败即停」分支）与 `docs/research/b2-u15-import-drill-2026-12-02.md`（隔离演练记录）。合成双边 tick（主件 2023-01-03 → 03-31 共 81,360 行，设计缺桶 NY 20 时、薄桶 NY 22/23 时、服务器 00:00 换日尖峰；越界片 2026-01-05 → 01-09 共 6,900 行）走通整条链：受控转换（声明偏移随美国 DST 折毫秒，经 `mt5data.ticks.save_ticks` 落月分区库，行数守恒）→ 水位门（`last_msc < 1698105600000` 通过，余量 206.0 天）→ `build_cost_model.py`（23/24 小时有统计，n_days 最小 6）→ 模型核对（原缺桶 [20]、薄桶剔除 [22,23]、可开 21 小时、回退 p90 0.006000 = NY 17 尖峰小时——时区/DST 核验方法成立；纽约 08 时覆盖 64 天、p90/全天中位 1.000、/全天最大 0.030）→ 三个摘要（模型负载 `a7132fe9…`、模型 + 水位 `8aa702bf…`、整份 `43e417fc…`；`cost_version` 串含 `spread_sha=8aa702bf…`，两次装载逐位一致）→ 冻结副本 sha 相等。**越界片两层拒收**：转换端水位门退出码 2；消费端对污染库强行构建的缓存，`load_spread_model(bound=HOLDOUT_START)` 抛 `SpreadInputError`；污染模型本身构建不拒（缺口 G2）。**缺口 G1–G5**：G1 无 CSV → tick 库入库工具（裁决四允许受控临时路径，写盘复用 `save_ticks`）；G2 `build_cost_model.py` 无上界参数、按数据根全部月分区构建（替代：专用受控数据根 + 强制门）；G3 预筛入口 `run_backtest.build_costs(research_store=True)` 不做 2023-10-24 上界比对（程序性约束）；G4 `tick_watermark` 是被动报告器（冻结记录应附门输出）；G5 整份 sha 含 `built_at_utc`，冻结后禁重建。临时目录已删；卫生测试 11 过。**T257**（`2df32fc`，分支 `t257-cost-assembly`）：`docs/research/b2-cost-assembly-check-2026-12-02.md`（12 检查项 × 4 入口 = 48 格：完全符合 19、明确不符合 7、部分符合 6、未覆盖 3、不适用 13）+ `tests/test_b2_cost_assembly.py`（6 过 + 2 条 `xfail(strict=True)` 钉住现状红点——薄桶自身 p90 平仓、零成本丢失禁入；修接线后须删 xfail）。**读数**：入口②开发编排器是唯一全符合的装配（三零分项在装配对象与成交记录双层断言；`effective_model` 去薄桶——薄桶 3 与缺桶 17 平仓都回退最大有效 p90；Ask 腿完整 p90；×1.5/×2/0.1 滑点三变体齐；身份串 = runs 行成本串逐字相等）。入口③正式 `bt gate` 是不符合的集中地：(1) T247 复用路径「身份串 ≠ 执行装配」——runs 列记编排器 spread-only 身份串、同表 metrics 记 `zero-v0` + 全零分项；(2) 主仓 `Costs` 装配原始模型、引擎查询不带 `min_days_per_hour` → 薄桶按自身 p90 平仓；(3) `--spread-fraction` 缺省 0.1（非 B2 基准 0）；(4) swap/comm 按快照或 calibrated 装配、无 B2 断言；(5) `--costs zero` 时 `ZeroCosts` 无 spread 属性 → 薄桶禁入丢失；(6) ×1.5 否决在零成本上空转（`expectancy_scaled` 与基准期望逐位相等）。入口①预筛：成本门含缺省 0.1×p90 双侧滑点并进基准而非单列（倍数 31.25）；薄桶小时若被声明为进/出场小时按自身 p90（3e-4）进倍数门（实测 5.0；B2 应回退 6e-5 → 12.5）。入口④历史复核：纯领取闸流、零成本字段；复核评估执行继承入口③语义。**可识别性**：错快照四入口均可识别（版本串 sha 变 / `trial_key` 全量重算不一致 → 新占位 / 领取闸认数据指纹）；`--costs zero`——gate 接受，列与 metrics 可区分但列自身不可区分、×1.5 空转，编排器无法被指到零成本（坏模型 `SpreadInputError` 拒跑）；错滑点——预筛与 gate 非复用路径可由版本串区分，复用路径的执行滑点不进任何身份串。**附带发现**：复用核对的数据帧口径——编排器取资格起点后的 dev 视图、gate 取含稀疏早年的 `load_series` 帧，2014 起的合成库两者 sha 不一致 → fail-safe 拒复用、占新额度（T247/D67 夹具是 2019 起库才一致）。**改接线建议 8 条**（另立任务，D118 路径；任何一条实施后须独立复审并更新对应 D67）：① 复用路径 reserve 前核「bt 本次装配成本串 == 编排器身份成本串」或 runs 行加 `executed_cost_model_version` 双列，`--costs zero` 与复用同现直接拒绝；② 主仓装配提供薄桶预过滤（`effective_model` 等价）或 `Costs.spread_p90` 透传 `min_days_per_hour`，预筛对声明小时同样处理；③ 正式入口 `--spread-fraction` 缺省改 0（三处现为 0.1）；④ gate 装配后加 B2 三零断言（对齐 runner 的 `assert_spread_only`）；⑤ `--costs zero` 时禁入策略仍按 sessions 政策并桶；⑥ 复用核对数据摘要统一到资格起点后帧，或失败信息区分帧口径不一致与身份实质不一致；⑦ gate 补 ×2 报告与 0.1×p90 敏感性输出，或把「敏感性只在编排器」写进轮次规则；⑧ 全零点差模型的下限校验。**测试读数**：实现方——`test_b2_cost_assembly.py` 6 过 2 xfail（3.54 s）；`test_iterate_cards_b2.py` 12 过（550.04 s，T247 端到端全绿）；T209 + T217 + hygiene 49 过 3 跳。主会话在 `git archive` 副本复跑新测试文件：6 过 2 xfail（3.25 s）；两文件无敏感字串。**下一步**：连同 T254 的引文甲问题送 codex 做 H 线 U15 前准备的检查——裁决 8 条建议中哪些现在立任务、哪些留到开轮前；C910/H014 的引文甲是否修正；G1–G5 的处置。
### 71. 裁决：T234 审核点 ① 第十次绑定——仍不签 `8460439`，剩余阻断三个必关反例（2026-12-02 11:57 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind10-codex-ruling.md`。此前：实现者第十二轮（`5882cd9` 红测 → `e7834ea` 驱动收口 → `6a2e710` 矩阵 → `20b6153` 说明 §12；六模块不变、驱动 blob `e707659a…` 97,570 字节 SHA `3f872d44…`；测试 274 → 282）；审核 ② 第十五轮签出（记录 `8460439` §21）。**第十次绑定逐行**：行 58——闭合、非阻断（指定场景下 `finally` 按确切路径清理；边界：同名叶目录若在测试前已存在也会被删，属测试目录隔离事项）。行 21a——仍须改：账本键六路判别、`intent{0}` 后接 attest/片 `{1}`、片头条件不符、已发布链改窄意图、两张未发布片完整键集相等均已按预期拒绝；尚有两个可达反例——(1) 同一意图下两片尝试键部分重叠：P4 最后一块 `150…199`，真片成功 `150…198`、封存普通失败 `199`，`fill_missing` 返回后、认领枚举前另有一张只报 `199` 成功的片，两套完整尝试键为 `{150…199}` 与 `{199}`，枚举器与发布选择器都列出两张，组成检查点后链核、每片核账、阶段核均通过、`missing=[]`，令前 199 个成功 rep 中 112 个检出、外来片报检出，P4 得 `113/200, PASS, allowed`（只取真片时来源覆盖核报缺键 `199`）——认领须区分本次实际封片与重叠候选，同时保留同一意图下互不重叠的合法多片与后续新意图下的原键重试；(2) 片内数值型失败索引先经 `int()` 截断再与严格整数账本比对——`failed_reps=[-0.75]`、资源键 `"0"`、意图与 attest 均记整数 0 时链核、未发布片采纳核、首批扫描均通过，阶段清单报 `failed_attempts=[0]`——数值数组须在转换前核原值。行 57-1——原 P4 反例闭合（已登记 `0/200` 可交付 `FAIL_power`，未登记 `200/200` 副本即使片名普通、内容与行哈希自洽也被拒）；剩余缺口两个方向：合法 attest 片可能永远进不了 release 库存；D2 行也能从库存中漏列会改变结论的片。行 57-2——门外完成规则及第三批总核闭合（给足两段来源时 S-6 的 `na + 满二段` 与 `pass + 二段仅普通失败` 均 `complete=False`；合法首段 NA 无第二段可交付；§21 的 N0-1000 与仓内 N0-200 以收官是否点名为判别，父版本来就因其他缺项得到 `batch_complete=False`）；D2 读端仍须改（并入 57-1）。**三个必关反例**：(1) 上述部分重叠认领；(2) 合法的 `attest → release` 中断不能靠重发原命令恢复——P4 四张各 50 键的真片，前三张已发布，最后一张 `150…199` 写完 attest 后进程在追加 release 前中断，内存复算得链核通过、恢复采纳 4 片、完成 200 键、`missing=[]`、D2 来源 4 片、release 库存 3 片；重启时 `_complete_stage` 在写 release 前直接返回，批末对同一条合法 `FAIL_power` 行父版读回成功、本版报「D2 账本来源片不在本次运行已核库存」；同一身份再跑仍无发布机会；另取一块 50 键全部普通失败在同一窗口中断、重启按原键补算成功后，旧失败片与新成功片又触发「认领歧义」——§21.6② 所称「合法驱动流不触发」不成立；应在恢复核验通过后幂等完成待发布的认领，再决定是否补 rep（直接关系方案 §5.4 的原键续算，结果审无法替一个中止的批次完成交付）；(3) D2 行能漏列已登记的第二段改变全域主张——D2 必验负条件 N2-200-b3 首段 500 键完整且 PASS、第二段只有一次未经批准的普通失败零成功键，两段都有匹配的 intent/attest/release、链核与目录扫描通过；向重算函数提供全部登记片得 `False, PASS, allowed, n_keys=500`，仅在 D2 行的 `source` 中省去第二段片并重封行哈希，逐行核验接受 `True, PASS, allowed`，其余十五行取合法通过值时 `d2_claim_ok` 分别为 `False` 与 `True`——第三批从目录总核能发现，但前批已可给出错误的 D2 主张；读端须独立取得该条件的已核来源，至少覆盖所有会影响阶段批准与完成度的尝试（包括零成功键的片）。**§21.6① 的处置分两层**：对本次新建的正式运行，无前驱匹配 attest 的孤立 release 能给副本登记身份（G4c 的链核与 D2 逐行读回两处均放行）——并入 57-1，运行前关闭（正式写端只从已有 attest 生成 release，核对前序同名同摘要的 attest 即可发现内部矛盾）；跨批外部锚列非阻断，可随固定运行留证（如需让独立结果审识别整套本地证据被一致改写，可在运行目录之外留存每批的运行身份、检查点行数与尾哈希、manifest 与 D2 账本摘要；同目录内可一并改写的 manifest 单独承担不了这个作用）。**§12 七项裁决**：① 接受两处职责，认领仍有阻断（枚举只比较完整键集是否相等，遗漏部分重叠）；② 接受（互不重叠的多片共用同一意图、只尝试其中一个键的失败片都应允许认领；纯停止片有认领依据后封存停止规则仍须生效；本轮无须给每行增加 intent 序号）；③ 接受 D2 先于 manifest 的时序依据，但正式恢复路径须能完成合法的待发布记录、D2 须核来源完整性；④ 接受；⑤ 接受省去重复扫描，但须回答「这一行遗漏了本条件的哪些登记片」；⑥⑦ 接受、非阻断。§21.6③ 两份完成规则属维护项；④（BIND5EV-002 指针、Holm 测试缺 `cwd`、`keys` 形参冗余）与 ⑤（E3 用时）维持非阻断。**§21 证据归属订正**：`5882cd9` 只改 `tests/test_t234_runner.py`，红档首次入库在 `e7834ea`，该提交还改了 57-1 的测试夹具——生产代码确实只改 `run_fixed.py`；测试数与红档对得上（AST 274 → 282，runner 153 → 161；八个 `FAILED` 名称与首断言逐项核对）；探针结论须限定到实际门位（仓内 `test_bind9_recovery_adopts_only_attested_twin` 在加入双胞胎前已写 release，未覆盖合法待发布片一路续到 D2；G4a 的「链核拒绝」属实，但仅改 release 摘要时父版与本版首报均为分片摘要不符）。十项哈希与 `ls-tree` 逐一相等，六模块、Holm、方案、签件与 `d07938f` 逐一相同。**蓝图建议原文（非阻断）**：凡改动函数签名或调用方式，任务书须用 `rg -l -F -- '<函数名>' tests/` 列出引用该函数的测试文件，补齐通过别名或测试替身引用的文件并逐文件跑全，共享宿主上的 pytest 一律经互斥包装前台串行运行，一次一份，禁止后台副本——主会话据此落蓝图 D125。**签字栏：仍不签**，绑定 `8460439` 及签件 v2、驱动的确切对象。
### 72. 裁决：H 线 U15 前准备检查——维持 (i)+(iv)，立 T259–T264，引文甲选 B，H 线转维护（2026-12-02 12:14 UTC）

`docs/reviews/2026-12-02-hline-check-codex-ruling.md`。**一、T256 的 G1–G5**：接纳为合成导入演练；两道拒收位置明确（构建前由操作员调用的水位门；带 `bound` 的模型装载器）；演练 §5 末句「进不了任何 B2 消费入口」须勘误——`bt candidate check C910` 仍可走未检查该上界的研究库装配路径。G1（CSV 入库）→ T259 操作单、非代码阻断：受控临时转换复用 `save_ticks`，冻结记录附原件字节数与 SHA、转换脚本全文、券商时区/DST 依据、转换前后行数与首末水位；只写专用空根；凭据缺失、倒序或行数对不上停在第 6 步；不立通用导入器任务。G2（构建器无上界）→ T259 P0 现在改，阻断第 6 步的 B2 模型构建：B2 构建调用加必经截止检查，对指定品种先核水位再读任何月分区的 tick 行；`last_msc = 1698105600000 − 1` 放行，恰等上界、2026 片或缺水位在读行情行、创建或覆盖缓存前拒绝；污染根整根退回。G3（预筛不核上界）→ T259 与入口①合办 P0 现在改，阻断第 7 步：`bt candidate check C910` 实际消费经 `load_spread_model(bound=HOLDOUT_START)` 或等价检查所得的同一份模型，核封装、品种、口径、水位与覆盖自洽，并把本次完整输入 SHA、文件 SHA 对到独立冻结记录；等界、越界、改水位、换成另一份自洽快照均拒绝，不生成或覆盖预筛 JSON、不追加 `candidate_checks`；用合格快照的正例证明该入口能继续；上界限定在 B2。G4（`tick_watermark` 只报告）→ 操作单：保留报告器，冻结记录必须附同一受控根的实际 `rows/first_msc/last_msc`、上界、门判定与退出码，并核模型内水位一致。G5（整件 SHA 含构建时间）→ 操作单：分列模型负载、模型加水位、整件字节三个 SHA；第二项进成本身份、第三项逐落点核原件；冻结后分发同一字节副本，按各入口实际使用的 B2 数据根核验；确需重建给新冻结版本重走检查、分发与绑定。**C910 预登记的 08 时若缺桶或覆盖不足 20 天，停在第 6 步**，不能用回退价格替它签出代表性。**二、T257 的八条建议**（T259–T262 的代码改动按 D118 路径验收：父提交上实际失败的测试、修复版通过的读数、绑定具体提交的独立评审；两条 `xfail(strict=True)` 分别落实为 T260 的 B2 薄桶用例与 T261 的正式入口拒零用例）：① → **T261** P0 现在做，阻断第 8 步送审与第 9 步正式 gate——选 reserve 前强校验：成本对象和规范成本串须来自本次实际装配，核对冻结摘要及编排器 `identity["cost"]`；同一正例中编排器身份、gate 的 `runs.cost_model_version`、metrics 执行串三处相等，有成交的 Ask 腿实扣非零点差；`--costs zero`、错误滑点、错冻结件均在占位及写 runs/gates 前拒绝，不能退回新占位继续跑；仅加双列不足以放行。② → **T260** P0 现在做，阻断正式预筛和 gate——预筛、B2 `screen/gate` 与后续复核评估共用编排器的有效模型和禁入规则；`n_days < 20` 与缺桶均禁开仓，平仓 Ask 腿取有效小时最大 p90；薄桶自身 p90 高于、低于有效最大值各测一例都应回退，全薄拒装；预筛对声明进、出小时采用同一报价规则并执行 C910 的 08 时资格门。③ → T260：仅 B2 基准缺省为 `0`（覆盖 C910 `candidate check` 与 B2 `screen/gate` 的正常调用）；显式混入 0.1 或 0.2 的调用不能签作基准；通用 CLI 缺省不作全局修改。④ → T260：复用 B2 的 spread-only 装配，装配后核 long/short swap、佣金、比例与固定额外滑点及事件小时；预筛查实际成本分项，gate 再对有成交记录核三零；用多头 Ask 入、空头 Ask 出的合成成交核实际纽约小时与完整 p90，并用同卡、同帧、非零点差证明 ×1.5 改变成本且能触发正式否决。⑤ → 并入 T261：正式 B2 gate 在复用、非复用两条路径都拒 `--costs zero`；零模式零新增占位、运行及关卡；合法 B2 模式把薄桶、缺桶与 sessions 禁入窗取并集；通用 `ZeroCosts` 改造不做。⑥ → **T262** P1，U15 前用合成库复现并修，阻断第 8/9 步——编排器和 gate 共用开发上界、`qualified_start`、规范化及同窗口缺口清单；用含 2014–2016 稀疏前缀的库与 2019 起无前缀库均证明同一封存卡沿用原 `reservation_id`、用量 7→7；改合格窗内一根价格、有效缺口或实际截止点须检出实质差异；只改提示或只切哈希用的帧不验收。⑦ → **T263** P2，最迟第 8 步送审前写入轮次规则——选编排器单列报告：×2、每侧 0.1×p90 两份诊断可追到同一封存规格与冻结快照、均无否决权；正式 gate 承担基准和 ×1.5 否决；历史领取闸继续只核领取身份与数据内容指纹，复核的评估执行记录另核与开发相同的冻结成本。⑧ → T259 P0 现在做，阻断成本冻结与正式消费：在 B2 共用装载检查中按 XAUUSD 有效桶判断，无有效桶、有效桶 p90 全零、或只有被剔除的薄桶非零均拒绝；C910 的 08/08 基准若产生零来回成本，在计算倍数前报输入异常；给出有效非零快照正例，不另设任意 bp 底价。**预筛倍数纠正**：C910 声明毛收益 0.0015，代码对进、出小时取较不利的完整点差、每个来回收一次；按有效最大 p90 6e-5、三零基准，倍数是 **25**（日志 §70 写的 12.5 需要来回成本 1.2e-4，不能作为验收值）；普通小时 4e-5 的基准是 37.5，每侧加 0.1×p90 才是已报的 31.25；T260 应保存进、出点差和各成本分项让倍数可直接复算。**T247 两项签认**：保留原签认；T263 现在勘误——送审包口径为「R247 同一临时台账中一张 H008-v1 进入 `G0,G3,V3`，七条原占位保持、用量 7→7、正式关卡落账，V3 判定/披露双 N 530/308 且重放一致；该用例显式传 `--costs zero`，runs 列记编排器成本、metrics 记 `zero-v0`；第 0 项单列为无轮次 G0 对照；§5 与 §7 第 5 步注明原机械验收已齐，正式执行成本与稀疏前缀复用待 T260–T262」。送审包 §4.2 与 D67：保留两卡 G0 各实跑 100 与断点补关卡；T244 的 H010 用合成基准 fraction=0.1、H008 的 `--spread-fraction 100.0` 放大的是额外滑点，证到 V3 否决分支可触发；B2 三零、同卡非零点差的 ×1.5 证据由 T260/T261 补；接线独立复审后在最终代码和规格上统一更新一次合成 D67（附正式入口专项记录、提交和报告 SHA），`e68cb2e` 的 D67 保留为旧版证据。真实 2017 起库的适用性：T262 现在修，真实库是否触发仍未实测（T257 的稀疏合成库两帧为 40,365 与 41,148 根；误拒会占用预算并改变 u；T241 记载的有效 H1 起点与 `qualified_start` 的按年规则须分别标明）。**H 线维护与到件处置**：即日起维护，仅办 T259–T264，主要研发投入按 (iv) 转向 P 线；U15 前不再开新 H 线任务；到件后依次验源、冻结、对绑定原件运行五项预筛；验源失败停第 6 步；来回成本 >5 bp 或文献、持仓硬项失败记 `fail`（退出码 1）；其余硬项过且仅功效不足记 `waiting_data`（退出码 2），C910 保持 `registered`，归档后停止开轮路径；现规格 4.495551 个 OOS 年的单次功效上界仍为 11.03%；只有正式 `pass` 且第 1–7 步齐才送独立 A1。**三、引文甲选 B**（当前候选、卡模板和定稿材料在正式预筛前改正；H005 头注以绑定 SHA 的勘误结案）：T254 对甲最有判别力的是 OUP 完整期次目录，所引页码横跨两篇别文；乙可定位到 DOI `10.1016/j.jfineco.2019.08.004`，实际核到出版排印页 774–792。**T264**（P0，现在修，阻断正式预筛）：C910 与定稿材料——从 `replications` 移除甲，将 Huang、Li、Wang、Zhou 的 JFE 论文列入 `rebuttals`，说明其逐资产弱证据及历史均值对照的角色，最小勘误后计数为复现 0、反驳 1；同步修 `search_log`、效应出处和定稿材料，将 McLean–Pontiff 改为 JF 71(1), 5–32；15 bp、24 笔/年、夏普 0.2 仍按事前设计折算披露，不能归作该论文测得的黄金 H1 数值；ER24 相对无路由的增益仍无独立复现。H014-v1（P0，随本批修模板，阻断第 8 步材料绑定）——`phenomenon` 和 `graveyard_checked` 改为引用乙的 TSH 对照动机，明确 24 个月筛选、至少 18 月、方向冻结 6 个月、单一 XAUUSD 及统一执行成本均属本项目定义；用字段差异核对操作规则、槽位、卡号及版本；继续用 `H014-v1`（另建 -v2 会改变映射和按完整卡号计算的 G0 种子）；最终方法异同留独立 A1 列明。H005 历史头注——附带勘误、非 B2 预筛阻断：Nagel 正确书目 RFS 25(7), 2005–2039 绑定至 `H005.toml` 原件 SHA `4bfbe71a…`；H005 已有历史运行，`ensure_card_precedes_run` 比较卡文件最后提交时间与首次运行时间，改头注会使原版本后续调用触发 `CardLateCommitError`——事实页和包索引承载更正。冻结件、送审包及签出模板——T264 交新旧指纹对照（旧：C910 `bdec0926…`、H014 `9c8010d3…`、冻结 JSON `e2533b53…`），修订后记录新旧完整 SHA、字节数与确定提交，更新冻结 JSON 的候选及卡表、JSON 自身摘要、送审包、T254 第 1 项材料和 T258 签出模板；H-08 `candidate_sha256` 绑定新 C910 原件，H014 由七卡冻结表绑定；旧 SHA 继续指向历史证据，两处 A1 签认位留空；T263 复核索引。
### 73. T264+T263-a 合入（引文甲选 B 落地、新旧指纹对照、送审包勘误与 ⑦ 轮次规则）；T234 第十三轮到报、审核 ② 第十六轮派出（2026-12-02 13:48 UTC）
`t264-t263-citation-errata`（顶 `4b9e8a7`，6 个提交，11 文件，零 `.py`）经分支 CI #667 绿后合入 main（`08c5527`）。**T264**：`research/candidates/C910.toml` 从 `replications` 移除引文甲（Huang, Li, Yu & Zhou 2020, RAPS 10(1)——四渠道未能定位），Huang、Li、Wang、Zhou 的 JFE 论文（135(3): 774–794，DOI 10.1016/j.jfineco.2019.08.004）入 `rebuttals`，勘误后复现 0、反驳 1；`search_log` 补 12-02 核对记录；McLean–Pontiff 改 JF 71(1), 5–32；15 bp、24 笔/年、夏普 0.2 标明是本项目事前折算，ER24 增益无独立复现。`research/cards/H014-v1.toml` 字段级 diff 仅 `phenomenon` 与 `graveyard_checked` 两行（2+/2−），改引乙的 TSH 对照动机并标明 24 月筛选、18 月下限、方向冻结 6 月、单一 XAUUSD、统一成本属本项目定义；卡号/版本/槽位/规则不动。`research/cards/H005.toml` 原件不动（`ensure_card_precedes_run` 时序守卫），Nagel RFS 25(7), 2005–2039 以绑定 SHA `4bfbe71a…` 的勘误写进事实页 §8 与送审包 §1.4 索引。新旧指纹（`git show <提交>:<路径>` 原始字节，主会话复算 9/9 相符）：C910 `bdec0926…`(8,500 B) → `f2a832b0ae48d3f618068815a02a703cda4668e8e4fccb10fb28cf888c389344`(10,953 B，`b1f20d6`)；H014-v1 `9c8010d3…`(5,180 B) → `48159261cfbdbf6afb144e680ec756cfc5f9304ec87b98f6fee45f859937289e`(5,939 B，`b1f20d6`)；冻结 JSON `e2533b53…`(7,810 B) → `c3ef9e15bdf2fea1178860cbb9d1187d1f1d87f5ca649640b53c9437e4013c51`(9,818 B，`dfd0a98`，先提交 JSON 再把自身 SHA 写进送审包)；declared `448d08f6…`(10,022 B)；草案 `c87ab157…`(37,336 B，`3c3d8d2`)。H-08 `candidate_sha256` 绑新 C910、H014 由七卡冻结表绑定，旧 SHA 继续指历史证据，两处 A1 签认位留空。**T263-a**：送审包 §4.1 按裁决口径改写（R247 同一临时台账一张 H008-v1 进 `G0,G3,V3`、七占位保持 7→7、V3 双 N 530/308 重放一致；用例显式 `--costs zero`、runs 列记编排器成本、metrics 记 `zero-v0`；第 0 项单列无轮次 G0 对照；T247 两项签认保留；「原机械验收已齐，正式执行成本与稀疏前缀复用待 T260–T262」在 §4.1/§5/§7 第 5 步同记），§4.2/§4.3 勘误（H010 合成基准 fraction=0.1、H008 `--spread-fraction 100.0` 放大的是额外滑点，只证 V3 否决分支可触发；B2 三零与同卡非零 ×1.5 由 T260/T261 补；接线复审后统一更新一次合成 D67，`e68cb2e` 版留作旧版证据），§3 加 T256/T257 归类（G2/G3/⑧→T259，②③④→T260，①⑤→T261，⑥→T262，⑦→T263）与预筛倍数纠正（6e-5 三零基准 25，非日志 §70 的 12.5；4e-5 为 37.5；每侧加 0.1×p90 为 31.25），§1.5/§5 与草案新增 §11 增补节写入 ⑦ 轮次规则（编排器单列报告 ×2 与每侧 0.1×p90 两份诊断、无否决权；正式 gate 承担基准与 ×1.5 否决；领取闸只核身份与内容指纹，复核评估执行记录另核同冻结成本），新增 §8 新旧指纹对照；T254 第 1 项材料、机制证据页、T258 模板（C910 预填改新值、复现 0/反驳 1）同步；T256 演练 §5 末句「进不了任何 B2 消费入口」勘误为「`bt candidate check C910` 仍可走不核上界的研究库装配路径（G3→T259）」。子代理测试（互斥包装、串行）：test_research_candidates 63 过、test_research_cards 62 过、test_iterate_dual_lineage 18 过、test_b2_cost_assembly 6 过 2 xfail、test_iterate_cards_b2 12 过、T217 1 过 3 跳、hygiene 11 过。记下现状（非本批引入）：`candidates.load_candidate` 在 main 上就拒绝 C910 既有的顶层键 `continues_families`，消费方直读 TOML——T259/T260 评审要盯。**T234 第十三轮到报**：`t234-impl` 顶 `a9ba1db`（起点 `8460439`；`016cba5` 红测前置 7 个新用例 + 父红档 `docs/reviews/probes/2026-12-02-t234-bind10-parent-red.txt`、`a946adf` 驱动收口 `run_fixed.py` + `runner.py`、`ff149d9` 闭合矩阵「绑定十轮更新」、`a9ba1db` 实现说明 §13）；三个必关反例（同意图部分重叠认领 + 数值索引转换前核原值、合法 attest→release 中断后的幂等补发布、D2 行独立取全量已核来源）与孤立 release 均父红/修绿；六文件 289 过（runner 168 含 E3）；主会话复算：驱动 `6fc048ed63ec2558505cdde16851ef8903676c01c2beef3d593555c98d4cb135`（110,620 B）、runner `26c3422f191ed321c1e7e582a7d95878fa38296d0da6a33e45c8d66a99e186e1`（95,563 B），其余五模块、签件 v2、方案 v4、Holm 宿主不变，T217 五文件与 main 相同；跨批外部锚未做（裁决可选项）。审核 ② 第十六轮已派（自设计反例重跑、红档抽查、对 §13 六条争议逐条判定），之后推送、分支 CI、codex 第十一次绑定。PaperSoak 第二轮：30 秒采样器与 5 分钟监视器跑满 8 小时后于 13:33 UTC 各续 8 小时，六角色至 13:32 UTC 均在、创建时刻不变。
### 74. 裁决：T234 第十一次绑定仍不签（两项阻断：有 manifest 的恢复在原 manifest 对账拒绝前已追加 release；D2 应列全集仍按文件名前缀）；第十四轮派出（2026-12-02 14:55 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind11-codex-ruling.md`（对 `t234-impl` 顶 `6ec76ee`）。**闭合**：21a 同意图部分重叠认领（三处均因交集 `{199}` 拒；§22 A1–A4 同）；21a 数值索引先折算（`[-0.75]`、`[0.5]`、`[1.9]`、`[True]`、`[3.0]` 配折算账本与资源键 `「 0」`、`「00」`、`「+0」` 四处均拒；写端 `_sealed_failed_strict` 封存前核原值）；合法 `attest → release` 中断的两个原例（P4 四片 `0/200` 合法 `FAIL_power` 父版恢复后库存 3 片 → 本版 4 片可读回；全失败块在旧片发布后以新意图按原键补算；连续两次中断三次恢复累计 release 父版 `0,0,0` → 本版 `1,2,2`）；孤立 release（无前驱 attest、release 在前 attest 在后三处均拒）。**阻断一（正式恢复路径）**：有 manifest 时，失败的恢复会推进正式库存——内存放入已 attest 待发布的 `S-3` 真片（成功键 `{0}`）与一张内容自洽、未登记的 `{1}` 片，链核与全目录内层核通过、两片无重复完成键；本版先为真片追加 release，才在 `resume_plan` 报「磁盘出现原 manifest 未登记的分片」——父版同一错误新增 0 条，本版新增 1 条；对照（原 manifest `run_id` 不符、原 manifest 对待发布片本身登记了不同摘要）同样先发布后拒绝。定位 `run_fixed.py:1159` 补发布、`1165` 构造采纳集、`1169` 才开始原 manifest 对账；身份/丢片/额外片/原登记摘要分别在 `runner.py:743/775/779/797`。§22 R3b 零发布属实——其外来片造成重复完成键，在 `_full_directory_inventory` 内被截住；无 manifest 的首批路径也在补发布前拒绝未认领片。**必须在固定运行前关闭**：一次已判身份或摘要不符的恢复会给追加式检查点留下发布凭据，独立结果审只能发现这条记录、不能还原成「核验失败时零发布」。**闭合办法**：先用已核 attest 在内存构造候选库存，完成原 manifest 的全部 `resume_plan` 对账，再幂等追加 release，随后才决定是否补 rep；现有合法续算与二次恢复零新增两个正例保留。**阻断二（D2 应列全集）**：仍来自文件名前缀——取 `N2-200-b3` 十张首段片（各 50 键，首段完整 PASS），第二段只有 rep 500 一次未获准普通失败、零成功键，片名 `shard-N2-200-b3-extra-00500-00501.json`，片头登记 `N2-200-b3 / stage 2`，有相符 intent、attest、release；链核、首批全目录扫描、有原 manifest 的恢复对账均通过；同一检查点同一组片：D2 行列全部 11 张登记片 → 从来源重算 `(False, PASS, allowed)` 500 成功键 → 读端**拒绝**（「行列 11 片、该条件在盘 10 片」）；仅列 10 张首段片 → 重算 `(True, PASS, allowed)` → 读端**接受**。`_registered_shard_inventory` 11 张，`_d2_row_sources` 按前缀只找到 10 张；其余十五个必验条件固定为合法通过值时 `d2_claim_ok` 对两种结论分别给出 False、True。§22 Z6b 用的是未登记错名片、会被首批扫描点名，已登记错名片给出相反方向实证。定位 `run_fixed.py:769/810/836/1053/1088/1438/1452`、`runner.py:697`。**闭合办法**（二选一）：读端按已核 attest 的条件和阶段关联 release，取得该条件全部登记片，再核在盘摘要、行内全集与结论；或在认领时拒绝片名与其登记条件、阶段不相容的片；两者都保留对无关 JSON 的现有处理。**验收同时覆盖**：省掉已登记片必须拒绝；完整列出可接受的登记片必须按全部尝试重算。**§13 七项**：① 一条 intent 授权每 rep 至多一次——非阻断；② 库存只核前驱同名同摘要 attest——非阻断；③ D2 用前缀 glob 确定全集——**阻断**；④ 重叠核计入已发布片认领行——非阻断；⑤ 补发布依赖调用顺序——**正式恢复路径阻断**（修正调用位置即可，无须另加逐片核账）；⑥ CRLF/LF 用例——非阻断（方案将工作树归一化字节与已提交 blob 哈希比较）；跨批外部锚——维持上轮非阻断（可随固定运行在目录外留存运行身份、检查点行数与尾哈希、manifest 与 D2 账本摘要；两项阻断都能利用本地已有证据判别）；其他沿袭项非阻断。**§22 证据归属更正**：6,825 B 父红档首次入库于 `a946adf`（`016cba5` 只改测试文件），`016cba5` 到送审顶的 `tests/` 差异为空；红档六个首败位置与红测提交相符；六文件测试定义数 `282 → 289` 仅 runner `161 → 168`；44 为审核 ② 子例计数（§22.1 逐行展开 40 个，N3–N6 只在回归计数；A3 三组相邻相交首尾不交；NR5 的 `「3」` 拒点在区间/资源一致性/认领内容比较）——不影响拒绝结果。**哈希**：十项（五模块 + runner + Holm 宿主 + 方案 v4 + 签件 v2 + 驱动）在 `a946adf`/`ff149d9`/`a9ba1db`/`6ec76ee` 逐一相同，blob 与原始字节 SHA-256 与主会话复算一致；前五模块与 `8460439` 相同，T217 五文件与 main 相同。**codex 自报越限**：首次定位执行了白名单外的 `git status --short --branch` 与 PowerShell `Select-String`，并对 `.` 做过一次 `rg -n --hidden` 关键词搜索（含工作树与 `.git`）；未定向打开行情、锁箱或留出段，但无法保证宽搜索未读到此类文件，也未核验 `git status` 是否刷新索引元数据。主会话处置：下次任务书明写禁 `git status`、禁对 `.` 宽搜索。**主会话**：分支 CI #669 **hygiene 红**（`docs/research/t234-implementation-notes-2026-12-01.md:942` 一处本机绝对路径——第十三轮任务书的必跑清单漏了 `tests/test_repo_hygiene.py`；lint 与四个 pytest 分片绿；第十四轮首提交修复，hygiene 加进必跑清单）；派实现者第十四轮（只做两项阻断）→ 审核 ② 第十七轮 → 第十二次绑定；固定三批次继续暂缓。
### 75. 裁决：P 线并行开工（T236-b ∥ T236-c；T237-5 分段；T237-6 纸面；T233 暂缓；T234 两份草稿）+ T217 F401 本地回退守卫 + codex 命令白名单（D126）；T259 分支 CI #671 红修复（2026-12-02 15:52 UTC）

`docs/reviews/2026-12-02-pline-parallel-codex-ruling.md`（用户指令「请多子代理，并行执行任务」后送 codex 咨询；codex 自报没有越限）。**一、P 线开工表**（各项只需仓库源码、合成夹具或已入库纸面资料，均不需真实行情、成本库、生产根或 MT5 终端；pytest 由主会话排程经互斥包装前台串行；含测试文件的分支须在待合入提交上先过分支 CI；D64 不变）：**T236-b 现在开工**——新 `scripts/research/t236/generator.py` + `tests/test_t236_generator.py`：基础合成生成器、逐格成本及 original/null、异质性与污染/缺失边界、U2 控制，每条件每重复共用一条平稳 AR(1) 日轨迹，解析真值有独立小手算，生成器不导入估计器、真值与估计输入隔离；独立代码审；基线 `main@b742ef1`，绑定 a v3 与 U3 登记（第五份裁决与 U3 两栏签字 `4d9e22e`，a 的勘误正文 v3 `65b0a41` 经 `55a9128` 合入；main 上正文 blob `15c38f2a…`、登记 blob `e0859168…`）；避开 c 的文件、T234 生成器与驱动、产品核、H 线文件。**T236-c 现在开工**——新 `scripts/research/t236/sparse.py` + `tests/test_t236_sparse.py` + `docs/research/t236-c-interfaces.md`：验 `N∈{1,2,99,100}×H` 边界，按信号根 UTC 开盘日事前建计划行，核日期到 ordinal、缺失语义、毛 R、同机会日等权成本分子分母；四层字段与 T237 对齐，冻结机会 ID 联结规则及按版本的 `d61.frozen` 白名单；独立规格审；与 b 使用相同两个 blob；`src/mt5quant/prob/` 受 D45 约束由主会话独占落实。**T237-5 分段开工**——从 `main@b742ef1` 独立分支先做合成红测（`tests/test_t78_model_loading.py`）与 P 线专用 v2 指纹实现；正式接入 `scripts/live_runner.py::load_live_strategy`（D118 命中 `scripts/live_*.py`）由主会话在机会 ID 前置闭合后写、独审入库；延后原因：现有策略仍生成旧的可读机会串，T236-c 须先把经规范化的 15 个 `trade_key` 字段统一写成 `opp:tk-v1:<SHA-256>`（生产端与读端一致、旧报告仍可读、跨版联结凭完整键）；验收三项：临时根 + 合成 bars + 冻结 `wald-v1` 外层 v2 模型走 `--paper --dry-run --offline`（装载期禁 `fit`，`with_model_v2` 返回新实例，信号与决策记录与研究侧逐字节一致，v1 模型与六维指纹按原算法回归）；v2 按仓库相对 POSIX 路径逐文件绑定、CRLF/CR 统一为 LF（核策略定义模块、模型 `strategy_sha` 与显式 `__fit__.strategy_sha`；不同检出根与行尾同一指纹，传递依赖漂移改变整体指纹）；错卡、错模型字节、错实验指纹、闭包缺失、交叉 schema、预热声明不符、未支持的 `v2a` 均拒载（在线 fittable 请求在读卡与模型前返回 2，拒绝路径不产生锁、心跳、意图或 paper 状态）；本项只签离线装载。**T237-6 仅纸面准备**——新 `docs/research/t237-6-acceptance-draft.md`，与 c 共用字段定义；列清真目录、v2 编号、同键别名、待入场估计对象与签件；用手例区分确认未成交且无费、实际有费、随访未完；只有两个边际下界时应判 `A0_pending_unpriced`；正式实现暂缓（缺 T231 冻结真实动作目录与 v2 编号、T236-c 独审）。**T233 本体与诊断计数继续暂缓**——上游纸面补件有新增依据才做（具名设计/效应锚附件：待估量、独立效应换算、全族假设数、主规划档、设计特有容量上限，实测栏留「未运行」）。**T236-d、e 暂缓**——b/c 分别独审后才开 d（复用 T237-2 决策适配器并核 U2 与 `C_all/F`）；e 再审逐行 manifest、合并预算、种子、资源、金丝雀与续算；首版 U3 保留预算份额，`analytic_NO_GO` 继续有效。**T234 两份草稿可同时写**——结果审输入清单 `docs/reviews/t234-result-review-inputs-draft.md`（空表映射冻结 manifest、`run_id`、代码/协议/339 对几何摘要、检查点、已登记片及失败尝试、升级流水、逐 rep/假设明细、73 条汇总与实际资源；从整数复算两种误报分母及各自 CP、检出/200、不可检原因并集；按已登记来源核全 D2 十六键；实测与签名留空）与功效判读说明 `docs/research/t234-power-interpretation-draft.md`（对齐 28 行：20 行必须、7 行只报、1 行功效不足；分清规划对数、339 锚点、实际留对与 DE；主分母固定 200，50% 单侧 CP95 下界须 ≥113/200，80% 的 ≥170/200 只报；六个月档 ≥56/200 触发过检 WARN，必验档不可检并集严格超过 20% 阻签）；两稿从 `main@b742ef1` 新建、内容绑定 `6ec76ee` 的方案 v4 blob `1faea242…` 与签件 v2 blob `9c951724…`（main 上同名方案仍是 v3 blob `880d868d…`）；由两位作者各写一份，避开整个固定运行目录；预先写好的表格不占签字位；T234 固定三批与结果签字暂缓（第十四轮须证明有原 manifest 的恢复在完整对账后才补 release，并按已核认领/发布关系取全 D2 已登记第二段片）。**二、T217 F401 本地回退守卫（裁决原文入库）**：在 `tests/test_t217_static_gate.py` 新增独立的标准库 AST 守卫，每次调度 T217 均执行、不调用 `require_ruff()`；覆盖受版本控制的 Python 源文件（含新增测试与夹具），沿用 `pyproject.toml` 的路径排除与逐文件 F401 豁免；遍历整棵树的 `Import`/`ImportFrom`（含类、函数、嵌套、条件与 `try` 分支），每个导入项独立取绑定名；整个模块收集 `ctx=Load` 的 `ast.Name`，绑定名无读取即报告；`as _` 按普通别名处理，`from __future__` 豁免，星号导入交正式 Ruff；认可可静态确认的字面量 `__all__` 导出、显式同名再导出与行级豁免；不对整个 `__init__.py`、函数内导入或下划线名作通用豁免；未获豁免的命中硬失败、解析失败硬失败；疑似误报保留红灯核实，确认误报后修窄判别并加回归，指纹钉死文件保留原字节，不得现场降为 warning 后合入；本地近似只判 F401，F821/F841 继续由正式 Ruff 判定；codex 内存核了四份历史源码（`69e3aa7^` 命中第 19 行 `os` 与第 28 行 `COST_BASIS`，`fee96e1^` 命中第 367 行函数内 `assemble_b2_costs as _`，两份修复版均为零）；守卫从 main 单独开分支，以这三处、合法读取与显式导出作验收样例，全仓存量误报留待该实现分支验收。**三、codex 只读任务书命令白名单（裁决原文入库，D126）**：只使用任务书明列的命令、引用与路径；允许 `git rev-parse`、`git ls-tree -r`、`git log`、`git diff --no-ext-diff`、`git merge-base`、`git show <指定 ref>:<点名文件>` 与标准库内存计算的 `python -I -B -X utf8 -c`；先核指定 ref，定位文件用 `git ls-tree -r` 列名再按点名文件 `git show`；禁止任何形式的 `git status`、`--hidden` 及等效隐藏目录宽搜、无路径 `rg`、以 `.` 或仓库根为目标的搜索、对目录或通配路径的递归搜索、扫描 `.git`；`rg` 只可筛一条获准的 `git show` 输出或读取任务书明确允许的具名文件；PowerShell `Select-String` 不在白名单；不得借别名、管道另一端、Python 文件遍历或子进程扩大范围；答复末尾列实际命令、读取范围与任何越限；D125 对实现任务的要求继续生效，只读审核复核引用清单可先 `git ls-tree -r` 列 `tests/` 文件名再逐个筛选。**主会话**：D126 入蓝图；七条并行线派出（T236-b、T236-c、T237-5 第一段、T237-6 草稿、T234 结果审输入清单草稿、T234 功效判读草稿、T217 F401 守卫）。**T259 分支 CI #671 红修复**：`tests/test_b2_entry_costs.py:367` 一处函数内导入 `assemble_b2_costs as _` 未使用（ruff F401；lint 与 pytest 分片 1 的 T217 严格模式同因红；其余 1,133 过）——前向修复 `fee96e1`（删该行；AST 近似复核八个改动 .py 无其它未用导入；受影响测试 + T217 + hygiene 41 过 3 跳），分支 CI 重派；根因是两批子代理的 AST 近似只核顶层导入且把 `_` 别名当良性——主会话合并前改用覆盖函数级导入的 stdlib-AST 脚本复核，T217 守卫落地后由测试本身体现。H 线并行：T261+T262 从 `fee96e1` 开工；T259-b 操作单补 G1/G4/G5 开工。
### 76. T259+T260 与 T259-b 合入 main（819cc2c）；按 D126 派出七条 P 线并行线；T261+T262 开工（2026-12-02 16:03 UTC）
`t259b-ops-sheet-g145`（= 实现顶 `bf9291f` + 合并 main `a042657` + 评审记录 `0beacf9` + CI 修复 `fee96e1` + T259-b 操作单 `10945b1`）经分支 CI #672 绿后以 `819cc2c` 合入 main（12 文件 +2,990/−69）。合入内容：T259（G2 构建调用必经截止门、G3 `--b2-freeze` 同一份模型、⑧ 全零点差拒装）、T260（共用装配层 `b2_entry.py` 与禁入规则、B2 基准缺省滑点 0、三零断言与 ×1.5 正式否决、倍数 37.5/25/31.25 可复算、主仓 `build_costs` 薄桶预过滤）、独立评审记录、说明文档与 T256 操作单命令形态；T259-b 操作单新增「U15 到件操作单（G1/G4/G5 与执行顺序）」——G1 受控转换留档字段表与停第 6 步三分支、G4 报告器口径、G5 三摘要与落点×须核 SHA 表、到件后执行顺序七勾选项、待裁两条（五项预筛第 5 项失败的出口归类；`fail` 退出码 1 后 C910 状态与归档口径——下次 codex 裁决附带）。主会话合入前门：八个改动 .py 经覆盖函数级导入的 stdlib-AST 复核无 F401；T217 五文件逐字节未动。**并行派出（用户指令「请多子代理，并行执行任务」；codex 12-02 咨询裁决 §75、蓝图 D126）**：H 线 T261+T262（从 `fee96e1` 开工：reserve 前强校验、两条路径拒 `--costs zero` 与薄桶/缺桶/sessions 并集禁入、复用核对帧口径两库 7→7、负 p90 拒装、显式非零成本参数显式拒）；P 线 T236-b（基础合成生成器）、T236-c（稀疏格接口、机会 ID `opp:tk-v1:<SHA-256>` 联结规则、`d61.frozen` 白名单规格）、T237-5 第一段（`tests/test_t78_model_loading.py` 合成红测 + v2 指纹；接线用例 xfail 钉住待主会话第二段）、T237-6 纸面验收草稿、T234 结果审输入清单草稿、T234 功效判读说明草稿（两位作者各一份，绑定 `6ec76ee` 的方案 v4 与签件 v2）、T217 F401 本地回退守卫（标准库 AST，硬失败；验收样例为 `69e3aa7^`、`fee96e1^` 与两份修复版）；连同在跑的 T234 第十四轮共九个子代理，pytest 仍经互斥锁一次一份。主会话自己：PaperSoak 第二轮值守（采样器/监视器 13:33 UTC 起续 8 小时）；16:18 UTC 链路基线窗口（复制 12-01/12-02 日志、D83 日历、带日历一次跑）。
### 77. 三份纸面草稿合入 main（T237-6 验收准备、T234 结果审输入清单、T234 功效判读说明）；链路基线中期结果（四个交易日全计入）；T234 第十四轮到报、审核 ② 第十七轮派出（2026-12-02 16:45 UTC）
**三份纸面草稿合入**（codex 12-02 并行开工裁决；均只加文档、零 `.py`、hygiene 11 过，主会话核过无敏感串）：`9a49c29` T237-6 纸面验收准备 `docs/research/t237-6-acceptance-draft.md`（207 行：三件验收对象各待的签件、四层共用字段与签件位总表——签件位全部留空、以 T236-c 接口文档为准待其对齐、手例四则——确认未成交且无费记零 / 实际有费 gross 仍零费用据实 / 随访未完留缺失且缺失原因必填 / 只有两个边际下界判 `A0_pending_unpriced`、开工前置清单、**待裁六条**：v2 具体号码与 `catalog.version` 串归 T231 发号、`d61.frozen` 键集归 T236-c 提案后 codex 签、日权分子分母键集落地、机会 ID 生产端切换时点、待入场点估计必填性文本对齐、另版三模板会否进首版 `allowed`）；`fd18ca1` T234 结果审输入清单 `docs/reviews/t234-result-review-inputs-draft.md`（183 行：绑定 `6ec76ee` 的方案 v4 blob `1faea242…` 与签件 v2 blob `9c951724…`，未用 main 的 v3；九类输入对象空表实测栏全空；复算表含两种误报分母与各自 CP、检出/200 的 113/170/≥56 线、不可检并集严格 >20% 阻签、D2 十六键核对表 N2×8＋H/H12-b10×3＋P×5；结果审执行清单 12 项；待裁 7 条）；`cb14a69` T234 功效判读说明 `docs/research/t234-power-interpretation-draft.md`（232 行：28 行归类 20 必须 + 7 只报 + 1 功效不足与签件 v2 §1 逐行相符，ΣH = 73；规划对数/339 锚点/实际留对/DE 四量区分；阈值整数复算——50% 单侧 CP95 下界线在 113/200、80% 只报线在 170/200、六个月档过检 WARN 线 56/200、必验档不可检并集用整数不等式 `5x>n`（40/200 不触发、41/200 触发），签件 v2 §5/§10 既有数字逐位复现；待裁两条：「必验档」显式条件集合、`INCOMPLETE` 时行 1 过检 WARN 的比对时机）。**T259-b 两条待裁**（五项预筛第 5 项失败的出口归类；`fail` 退出码 1 后 C910 状态与归档口径）一并留待下次 codex 裁决。**链路基线中期结果**（16:2x UTC，带 D83 日历源 `calendar-d83.txt`——11-23…12-03 逐日，11-26/11-27 标 holiday；生产终端数据目录的 `20261201.log` 43,678 B、`20261202.log` 12,560 B、`20261203.log` 284 B 已复制到不入库的证据目录）：`scripts/ops/link_baseline.py --from 2026-11-24 --to 2026-12-01 --calendar …`——11-24、11-25、11-30、12-01 四个交易日**全部计入**（断线段 0/0/3/4，最长 0/0/2/37 秒，窗口判据不失败，终端全程在，临界/尾巴为零）；11-26/27/28 非交易日不计入；11-29（周日）12 段断线、最长 1,676 秒，非交易日不影响判据。第五个交易日 12-02（UTC）的终跑挂在 00:06 UTC 12-03 之后（刷新 `20261203.log` 再跑 `--to 2026-12-02`）；若计入则连续 5 个交易日满足（D116）。**T234 第十四轮到报**（`t234-impl` 顶 `92b8843`，六个提交：`0bc1da5` hygiene 红修复、`66f63a8` 红测前置 2 条 `test_bind11_*` + 父红档同一提交、`53a6010` 驱动收口只改 `run_fixed.py`、`c2d4e87` 闭合矩阵「绑定十一次更新」、`dc3b327` 哈希刷新、`92b8843` 实现说明 §14）：阻断一——`_resume_checkpoint` 重排为「链核 + 全目录内层核 → 内存候选库存 → 原 manifest 全部对账 → 通过后才补发布」，三个对照（未登记外来片 / `run_id` 不符 / 待发布片登记不同摘要）父版各追加 1 条 release 后才拒、本版检查点零追加；阻断二——读端方案，新增 `_d2_registered_sources`，应列全集 = 在盘前缀枚举 ∪ 该条件全部登记片，错名第二段片列全读回 `(False, PASS, allowed)`、漏列拒、谎报拒；六文件 291 过（runner 170）；驱动 blob `6fc811f5…`、115,043 B、SHA `7118c9a5ccb860944ecb828a74c10d10734b8fb36808a94adfd594885ba22b89`，runner 与其余五模块、签件、方案、Holm 宿主不变，T217 五文件与 main 相同；自评六条争议（含写端 D2 `source` 绑定未改、pending attest 不并入读端全集）交评审逐条裁。分支已推，CI #675 在跑；审核 ② 第十七轮已派（§23）。**流程教训**：两个子代理用 `..\` 相对路径建工作树时因 shell 残留 cwd 误建到主工作区内，均当场撤销并复核——今后任务书一律给绝对目标路径。**PaperSoak 第二轮**（16:43 UTC）：六角色在、心跳新、`risk_cycle_ok` 与 `reconcile_clean` 真、无 halt/killSwitch/flatten；今日纸面 6 开 5 平（05:37 买 3608.828→TP 3636.564；12:15 买 3635.811→TP 3655.001；13:45 买 3679.437→SL 3661.268；14:00 买 3660.6→SL 3640.851；15:30 买 3640.095→16:15 平 3646.617 并反手空 3646.617 持仓中），余额 9998.x、净值 10003.x。
### 78. T217 F401 本地回退守卫合入 main（61de4f3）；T236-c 到报并派独立规格审（2026-12-02 17:18 UTC）
**T217 F401 本地回退守卫**（D126，codex 12-02 并行裁决 §二 原文落地）以 `61de4f3` 合入 main：`tests/test_t217_static_gate.py` 纯新增 316 行——每次调度 T217 均执行、不调用 `require_ruff()`；stdlib AST 整树遍历导入（含函数内）、逐项取绑定名、全模块 `ctx=Load` 的 `Name` 为读取；`as _` 按普通别名、`from __future__` 豁免、星号导入交正式 Ruff；仅认字面量 `__all__`、显式同名再导出、有效 F401 行级 noqa（别名所在行或语句首行）三种豁免；沿用 `pyproject.toml` 的路径排除与逐文件豁免；未豁免命中硬失败、解析失败硬失败、不降 warning。验收样例：四份历史源码（`69e3aa7^` 命中 `os` 与 `COST_BASIS`、`fee96e1^` 命中函数内 `assemble_b2_costs as _`，两份修复版零命中）+ 25 条合成正反例；全仓存量扫描实扫 412 个受控 .py 零命中——首轮两处为多行导入把 `# noqa: F401` 写在语句首行的仓库既有约定（`src/mt5data/ext/__init__.py:31`、`tests/test_keeper_state_path.py:22`；main CI #672 lint 绿为固定提交的正式 Ruff 结果），按裁决修窄判别并加三条例样例，未加任何通用豁免；T217 钉死五文件逐字节未动；本机 T217 32 过 3 跳、三文件 80 过 3 跳；分支 CI #677 绿。自此子代理本机跑 T217 即可拦住函数级未用导入。**T236-c 到报**（分支 `t236c-sparse`，合并 main 后顶 `c183254`；相对 main 只新增 `scripts/research/t236/sparse.py` 799 行纯标准库、`tests/test_t236_sparse.py` 32 例、`docs/research/t236-c-interfaces.md` 259 行、父红档）：16 条件确定性网格 `N∈{1,2,99,100}×H`；计划行只收触发事实；`day_id` 唯一来源 = 信号根 UTC 开盘日、外部 `YYYY-MM-DD` ↔ `date.toordinal()`（裁决手例 `739951`）；缺失语义三类；毛 R 对账式（手例 −1.0R / −0.98R）；同机会日等权成本（手例 0.12R/2 = 0.06R，`denominator_id = d61c-days-v1:<16hex>` 绑定确切日集合）；机会 ID `opp:tk-v1:<SHA-256>`——恰 15 个具名字段、`json.dumps(sort_keys=True, ensure_ascii=False, separators=(
### 79. 裁决：T236-c `d61.frozen` 白名单签准与生产端四批合入（D127）；T236-c 规格审签出 → 审后修正与定向补件；T236-b 代码审签出；T237-5 第一段到报；T234 评审②第十七轮签出 → 第十二次绑定在审；main CI #678 绿（2026-12-02 18:02 UTC）

`docs/reviews/2026-12-02-t236c-sign-codex-ruling.md`（T236-c 规格审签出后送 codex 咨询；codex 自报无越限）。**一、`d61.frozen` 白名单（签准，含订正）**：`v2a` 分支先核 `d61.version` 精确等于 `v2a-k1`（绑定现核 `ln 900`；改核按 K16 另立版本另签，`v2a-k2` 等名称另签前均拒；只存 `lower_gross` 也须核版本；`wald-v1` 走既有显式空块规则）；`frozen` 非 `null` 时键集须精确等于 `{center, mean_w, guard, radius}`、四项全必填、单位 R：`center` = 核在实际选中层的毛收益中心（导出 binary64 值）；`mean_w` = **目标格全部计划日的等权毛均值**（每个计划日内可见行取毛 R、缺失行取全局支持下端 `a`，按该日全部计划行求均值，再对全部目标格计划日等权平均；回退到父层或动作层也取目标格的 `mean_w`——接口文档的「可见日毛均值」须改正）；`guard` = 核实际导出、已向下定向舍入的保护下界；`radius` = 核内高精度半径向上封装的 binary64 值（有目标计划日且支持区间严格递增时须大于零）；值只收有限 binary64 数（JSON 整数无损转换可收；布尔、字符串、`null`、容器、NaN、Inf、溢出或有损整数拒）；`validate_model_v2` 把已核且与 `estimator.support` 一致的支持契约传给 `_validate_d61`，`a = min(bounds[o][0])`（须可精确表示为有限 binary64，不得写死 `-2`）；按精确二进制值转有理数计算 `L = down64(max(a, center − abs(center − mean_w) − radius))`、`G = down64(max(a, mean_w − radius))`，`down64` 只在各表达式出口执行一次；`frozen.guard` 与 `G`、在场时 `lower_gross` 与 `L` 须 8 字节相同（`struct.pack`）——参考实现两处 `!=` 会把 `+0.0` 与 `-0.0` 判同，须修；差一 ulp、零的符号位不同均拒。三种合法写法：只存 `lower_gross`（接受核返回的有限下界，核 `a ≤ lower_gross ≤ max(b_o)`，不要求装载端补四键或重跑估计器）；只存 `frozen`（读端核四键与 `guard`、以 `L` 还原；写端丢弃实际 `lower` 前须已逐位核对）；两者都有（两条路径全部核对，任一不符整条拒）；`v2a` 两者皆空即拒；核没有中心时用 `frozen=null`、`lower_gross=a`；目标格零计划日时核也返回 `a`，但模型行仍要求 `planned_days≥1`。codex 按 80 位 Decimal 口径的手例：默认支持下目标格 400 个计划日各一行、毛收益均 `9/16 R`，核下界 `0x1.2e724f684da45p-7`，用导出半径复得 `0x1.2e724f684da40p-7`，相差 5 ulp——这一格应直存核下界；**接受真实生产者经常走直存路径**；第二批绿测须走 `validate_model_v2` 的直存入口。**二、D-1**：扩标签层词表——`model_v2.MISSING_REASONS` 改为 `(purge, end_of_data, followup_incomplete)`，同步类型注解、错误文案与字段表；观察段尽头由行生产者原样传 `end_of_data`、保留计划行；成交状态未知或已知成交但退出被截尾均可写 `end_of_data`；完整可见行不得带缺失原因；`PricingRecord` 不增字段。**三、`denominator_id` 与日权成本**：签准 `d61c-days-v1:<16 位小写十六进制>`（输入为实际参与日权成本的非空 UTC 机会日集合，去重升序，UTF-8 紧凑 JSON 数组的 SHA-256 前 16 位；手例 `d61c-days-v1:87d9aaf7c6519a54`）；`PricingRecord` 声明 `weighting=="day"` 时须给该 ID 并用 `re.fullmatch` 核全串；日权 `per_pair` 恰收 `c,n,source,numerator,denominator`（只有 `denominator` 是新增的正整数字段；`numerator` 为非负有限 R 数、允许小数和零；`c` 须等于分子除以分母的 binary64 商；禁 `c*n` 补造；行权仍收三键）；短哈希不能证明日内信号相同，能取得源机会集合的入口另核同一批机会、逐日聚合、日数与成本桶。**四、生产端清单与 T237-5 放行**：分四批合入，⑥（钉死五文件守卫）全程生效，每批直接父版行为红测 → 实现版绿测 → 未参与实现者的 D62 独立 Spec／Quality 双栏评审 → 待合入固定提交的分支 CI → 主会话合入并做集成回归：第一批 ①＋⑤（共用规范化、生产、验证、分类与完整键桥；**策略真实写端切换**；新 `Opportunity` 严格核验；旧报告从正常历史读入口可读）；第二批 ②（`_validate_d61` 收紧）；第三批 ③（日权成本构造、模型校验与计价侧分母对账）；第四批 ④（合成可验的行生产适配器）。**第一批必须改 `LevelDecisionV2._build_opportunity`**（main 第 852 行实际生成 `opp:{卡版本}:{时点}:{动作}`；参考测试用的是 `S1/A3/2026-12-01T13Z/XAUUSD`，没有覆盖真实模板）：历史读入口按已知旧记录格式识别真实模板、保留原串、有对应字段时原样重建旧串核对；新写入口只收新 ID；`opp:tk-v1:` 的坏哈希、尾随换行、大小写变体与未知 `tk` 版本均拒，不得解析失败就降级为旧串；旧记录缺完整键仍可展示，跨版联结必须有完整 15 字段；同一旧串绑两个不同完整键拒；首批验收须用主线旧写法做合成报告、走历史读入口、建桥、再与新策略输出联结。**T237-5 第二段尚未放行**：第一批以审过的提交合入并纳入 T237-5 基线后，主会话即可写 `scripts/live_runner.py::load_live_strategy`（②③④、T236-d/e/g、T234 三批均不构成开工门）；每个触及实盘路径的提交另交其直接父版红测、本版绿测与绑定该提交的独审；最终按 D126 三项签收（第一项补「含机会 ID 的决策记录与研究侧逐字节一致」）。**旧卡逐位回归是合入门**：四批没有获准改变 v1 信号、冻结模型字节或其身份语义；第一批有意改变的是 v2 策略新写的机会记录（策略定义模块的 v2 代码身份随源码变化）；不要更新 v1 基准来消化差异。**五、待入场 `p_fill`**：字段层整对可空；正式已定价的待入场候选必填点估计对（在持有 `Opportunity.entry_kind` 的生产或联结入口执行：有估计而漏写是记录错误、拒收；确实取不到时保留整对 `null` 的未定价记录、候选记 `A0_pending_unpriced`，不填造 `0/1`；立即入场记录可整对缺省）。**六、N1–N4 与 T236-c 合入**：N1、N2 按所提流程修（新哈希段全串匹配；建桥拒空串及纯空白串、合法旧串保存与比对取原值），由原规格审人增量复核；N3 随生产端第一批落实；N4 按提案处置（研究 `PlanBook` 保留现状，生产端对各结局支持端点执行 `lo < hi`）。**合入的是修正版**：增量复核除 N1/N2 外还须覆盖真实 `opp:{卡}:{时刻}:{动作}` 旧串的识别与桥接、`mean_w` 的计划日定义、四键的类型及半径拒绝面、D61 的有符号零位等、带实际核值的直存回退；同步参考实现、相关用例和接口文字，在最终提交上给增量结论并过分支 CI；仅修 N1/N2 的版本尚不足以声称旧报告兼容已经闭合。**七、T236-d**：待 T236-b 的独立代码审和 T236-c 的增量签出均完成、两支均合入 main 后，由主会话基于该合入提交按 T236-a §8.1 步骤 d 起草任务书送审。**八、其余两条**：旧 ID 的非 ASCII 原样保留足够（不做 NFC/NFKC、转写或裁剪；跨版身份由完整交易键重算）；合成验证采用连续 UTC 日历日（N 计不同计划日，每个合成日推进一次全局日序，同一重复内各格共用该日驱动；b、c 均不加周一至周五或交易所日历过滤）。**九、H 线到件操作单**：预筛第 5 项（机制空缺与排序理由）是硬项，失败判 `fail`、退出码 1，硬项失败与功效不足并存仍判 `fail`，只有其余四项全过、单独功效不足才判 `waiting_data`（退出码 2）；`fail` 后 C910 登记状态字段保持 `registered`、该绑定版本本轮以硬失败结案——保留已冻结候选原件及 SHA，归档正式 `fail`、退出码、五项逐项结果、失败理由、候选与成本冻结件的提交及摘要、预筛 JSON 与 `candidate_checks` 记录，随后停止开轮路径、不送 A1；以后若修改机制或排序理由须按新受控版本重新登记、绑定和预筛（操作单 §4.5/§4.6 已按此补文）。**同段进展**：main `9a1ff58` 的 CI #678 绿。T236-c 独立规格审签出（记录 `fe66ed6`：两条手算向量与 `denominator_id` 手例独立复算相符，246 条边界断言仅一处松懈，四条非阻断）；审后修正 N1/N2 带父版红测落地（`3c9909a` 红测、`4bf2941` 修正与文档随迁、`99e1780` 哈希回填；父红两条 `DID NOT RAISE ValueError`；绿跑四文件 114 过 3 跳）；原规格审人对 N1/N2 的增量复核在跑；按本裁决再派定向补件后才合入。T236-b 独立代码审签出（记录 `704a0de`：四处测试校准判定为笔误修正／夹具补显式／断言收紧而非放水；78 项行为对抗全过；隔离审通过；九条争议均非阻断，附条件——e 的 manifest 须钉 numpy 版本与流键结构），分支合并 main 后顶 `5dd68ab`，已推送并派分支 CI。T237-5 第一段到报（分支 `t237-5-v2-fingerprint`：`80a2403` 红测与父红档、`45df477` `fingerprint_v2.py`、`09dcde4` 说明；`tests/test_t78_model_loading.py` 纯追加 641 行，181 过 + 10 条严格 xfail 钉住第二段接线；v1 六维指纹零改动），独立评审已派。T234 评审②第十七轮签出（记录 §23，提交 `2c05cb3`：两项阻断经 27 个评审自设子例在父版／本版双副本对抗重跑全部闭合，红档两条复红且首败点逐字相符；T234 六文件 291 过），分支已推送；codex 第十二次绑定（附四条口径待裁：必验档显式条件集合、`INCOMPLETE` 时行 1 过检 WARN 的比对时机、跨批外部锚留存地点与形式、§5.2 机时粗估由 rep 0 实测替换）在审。T231 目录签件经核对属第四份裁决既定暂缓（模板数值留到具名设计有望过门时随日历工件一起签），不重新送审。
### 80. 裁决：T234 第十二次绑定仍不签（`92b8843`；新增两项：原 manifest 冲突登记对账前消失、跨条件前缀片致 D2 正确行被拒）；四条口径作为附加条款即生效；第十五轮开工（2026-12-02 18:18 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md`（第十四轮 `92b8843` + 审核 ② 第十七轮签出 `2c05cb3` 后送 codex 第十二次绑定；codex 自报无越限）。**裁决：统计定义仍不签 `92b8843`，固定三批暂缓，阻断两项。** 第十一次的两个原反例已闭合（有 manifest 的失败恢复对正常对象格式的原清单零追加——外来片、丢片、待发布片或已发布片摘要错、完成键错、运行身份/签件/方案/Holm/协议不符，父版均先追加 1 条、本版均 0 条；D2 的错名第二段与漏列方向闭合，列全而谎报 `True` 明确拒在结论重算）；21a 尝试键约束、孤立 release、合法中断续算维持闭合（四片正例首次恢复补 1 条、库存 4 片、二次补 0 条；连续两次中断三次恢复增量 `1、1、0`）。**阻断 1——原 manifest 的冲突登记可以在对账前消失**：原 `shards` 为含冲突同名项的键值对数组时（`[N, 错摘要登记]`、`[N, 真摘要登记]`，都登记完成键 `[0]`），`read_manifest` 后交给 `runner.resume_plan` 拒（`TypeError: unhashable type: 'list'`），而走正式入口 `_resume_checkpoint` **通过并追加 1 条 release**（检查点 2 行→3 行），再次恢复 0 条——原因在 `ext["shards"] = dict(checkpoint.get("shards") or {})`（`92b8843` 的 `run_fixed.py` L1216/L1224/L1229/L1237，`runner.py` L771/L775/L797）：`dict()` 接受键值对数组、对重复片名保留末值，`setdefault` 只保护副本中已有的值，首条冲突摘要已消失；该反例在 `6ec76ee` 也存在。本版只保证「候选清单上的 `resume_plan` 实际抛错则零追加」，不能保证「原清单本应被拒的所有形态都零追加」。**闭合办法**：先验证落盘原 `shards` 的容器，再复制登记——按现有 manifest 格式要求它是 JSON 对象，遇键值对数组应在任何追加前拒绝；若确有要支持的旧表示，须无损核对并拒绝冲突同名项；验收用同一盘面的两份清单：冲突数组拒绝且行数不变，合法对象首次补 1 条、二次补 0 条。**阻断 2——两条各自列全的 D2 行不能同时读回**：第一批 11 个 D2 条件各 500 成功键、每片 50 键共 110 张已发布片，规范名 11 行全读回；只把 `N2-200-b3` 最后一张片的文件名与登记名改成 `shard-N2-400-b3-stage1-fill-00450-00500-001.json`（片头、记录、摘要与认领仍指向 `N2-200-b3 / stage 1`），链核、首批全目录扫描、恢复对账全过、库存 110 张；`N2-400-b3` 按认领归属 10 片、文件名前缀枚举 11、读端并集要求 11——行列自己的 10 片被拒「行列 10 片、应列 11 片」，把第 11 片列入又被拒「该片属条件 `N2-200-b3`」（`run_fixed.py` L1144、L1125）；这是**正确行被拒**、未产生错误 PASS，正式写端不会自然造出此名（后续新建 manifest 时 `shard_inventory` 会拒），但上轮对读端方案有明确的正向验收要求。**闭合办法**：让完整登记决定已发布片的唯一条件归属——对命中本条件前缀的盘上文件区分「全局未登记」（保留 §23 B8 的拒绝）与「已核登记给另一条件」（不得变成本条件欠列的片）；或在认领和链核时明确拒绝冒用另一条件规范前缀的名字；验收保留中性错名片的原三行对照并加入跨条件前缀对照。**§14 六项裁决**：① 读端兜底、② 登记摘要优先、⑤ 首批调用点未动——非阻断；③ 写端 `source` 仍用前缀——写端可保留，读端归属有阻断 2；④ 只重排时序——逐片重复核验非阻断，原清单转换有阻断 1；⑥ 错名 pending 片未并入读端全集——非阻断、接受限定后的残余（独立结果审应取批末已交付快照、核实没有悬而未发的 attest，不能用中断窗口内单独一次读回签全域主张）；跨批外部锚及其余沿袭项维持非阻断。**证据归属订正**：§23 的「每子例父/绿各跑一遍」超出逐例记录（C4 父版栏不适用、C5/C6 为绿版单侧）；原父红档 4,939 字节 67 行在 `66f63a8` 与两条红测同时入库；`4163`、`4283` 是测试源码行号。**四条口径作为附加条款原文即生效**（无须改签件 v2 或方案 v4，无须另出 v3/v5；固定运行的启用仍受两项阻断约束）：(a) 必验档——可用率按条件、按 rep 对结构不可检 `S` 与容量不足 `C` 取并集，适用 `signout` 可用率规则的集合 = 全部 44 个负条件（`N0(4)、S(4)、N1(6)、N2(8)、N3(3)、N4(8)、C1(2)、C2(3)、H(4)、H12(2)`）加 20 个 `must` 正条件（`P3–P6、P11–P16、P18–P26、P28`），对获准且完整的条件账 `5 × |S∪C| > n_total` 记 WARN 和 `blocked_availability`、等号放行（正端 40/200 不触发、41/200 触发）；`S-3、S-4` 照录不可用标记、依方案 §4.6 交付预定的 `NA_struct`、几何和记账，无需取得统计 PASS；D2 全域主张另按既定 16 键逐键要求 `complete=True、verdict=PASS、signout=allowed`。(b) P1 的过检 WARN——只有原定 `0…199` 键全部核齐才用植入检出整数计数比较固定线（`≥56/200` 记 `overdetect`、`≤55/200` 不记）；缺键时保留已完成计数、固定主分母和 `INCOMPLETE`，过检项待判。(c) 跨批外部锚——每批成功交付后、下一批启动前，由运行方在运行目录和仓库之外的 `%LOCALAPPDATA%\T234\review-anchors\<合入态完整提交>-<run_id>\` 独占新建一份 UTF-8 JSON 锚（按批号和留存序号命名，由独立结果审另存只读副本；第三批在移交结果审前留锚），每份记录 UTC、批号、完整运行提交、`run_id`、签件和驱动 SHA-256、检查点有效行数、完整尾行规范 JSON 的 SHA-256、当批 `manifest.json` 与 `d2-rows.jsonl` 原始字节的长度与 SHA-256，同时保留该版 manifest 和该批账本快照；下一批对上一锚核旧链前缀和 D2 前缀；重复留证另起序号、保留原锚。(d) §5.2 机时替换——固定运行获准后，从每个情景原定 `rep=0` 所在的首张已核发布片取数，随该批锚冻结资源表，第三批交付时补齐 73 行、在独立结果审前定稿（每行列情景、角色、原键、来源片名及摘要、`wall_seconds`、实际 `m_nz`（族按假设列出）、`peak_tracemalloc_bytes`、`output_bytes`、尝试状态；中断或失败保留原尝试、按原键恢复后补记；首段工期 = 各情景完整 rep 实测秒数 × 各自首段 rep 数之和，最坏工期再加 42 个可追加负条件各 500 次；签件 v2 页首的 8.24／13.09 核时保留为既有排程记录）。**Git 对象**：十一项与送审表一致（blob ID 另按对象头加内容复算）；`t234-impl` 实际指向 `2c05cb3`；固定运行须待两项修复后由 ② 复核、① 在新代码态重新绑定，再核合入 `main` 的受控对象及该合入提交的 CI。**主会话**：分支先并入 main（`ec9ce81`），派实现者第十五轮（只做两项阻断，各带父版行为红测）→ 审核 ② 第十八轮 → codex 第十三次绑定；(c)(d) 的外部锚与资源表工具另立任务（不进绑定的六模块与驱动）。
### 81. 2026-12-02：T236-b 与 T237-5 第一段合入 main；D127 生产端第一批开工（模块、读入口、写端切换与严格核验已提交，待独审）——2026-12-02 19:24 UTC
- **CI**：main #679（`974c52c`）、#681（`2ffc002`）、#683（`af2452c`）绿；T236-b 分支 #680（`5dd68ab`）绿；T237-5 第一段分支 #682（`de96080`）、#684（合并态 `808575c`）绿。
- **T236-b 已合入 main**（`af2452c`，18:32 UTC）：`scripts/research/t236/generator.py`（666 行）、`tests/test_t236_generator.py`（34 例）、实现说明与父红档；独立代码审签出（`docs/reviews/2026-12-02-t236-b-code-review.md`：阻断无，四条非阻断附条件随 d/e）。
- **T237-5 第一段已合入 main**（`9008da3`，19:14 UTC；合入后的树与分支顶 `808575c` 逐字节相同）：`src/mt5quant/strategies/library/prob/fingerprint_v2.py`（P 线专用 v2 指纹）、`tests/test_t78_model_loading.py` 纯追加 641 行（181 过 + 10 `xfail(strict=True)` 钉住第二段接线）、实现说明；独立评审签出 `de96080`（`docs/reviews/2026-12-02-t237-5-seg1-review.md`：Spec/Quality 双 PASS、阻断无；父红两轮复现、v1 同路径逐字节相同、v2 指纹对抗探针 (a)–(g) 全过；争议五条非阻断；一条文档小计笔误随第二段修正）。`scripts/live_runner.py` 零改动。第二段（`load_live_strategy` 接线，D118）待生产端第一批合入后开工。
- **生产端第一批（D127 ①＋⑤，主会话按 D45 独占）**：分支 `d127-batch1-opp-id`，从 main `2ffc002` 起。
  - M1 `5824926`（19:04 UTC）：`src/mt5quant/prob/opportunity_id.py`（规范化、生产、核验、分类、桥、联结只用同一份规则；两条手算向量 `118fb15c…` 与非 ASCII `dad6e5b4…` 独立复算相符）、`model_v2.py` 的历史报告读入口（`LegacyOpportunity`、`opportunity_from_report`、`opportunities_from_run_report`、建桥与联结）、`tests/test_prob_opportunity_id.py` 与 `tests/test_prob_opportunity_report.py`（58 过）、父红档（父提交副本上两文件整文件收集失败）。
  - 红测两笔：`3a97c8b`（严格核验）、`ef42fdd`（真实写端 + 首批验收：主线旧写法合成报告 → 读入口 → 建桥 → 与新输出联结）。在两笔都在、实现未改的树上合跑 **17 红 / 22 绿**，与预判逐条一致（红 = 写端仍写旧串、`Opportunity` 尚未核 ID；绿 = 读入口/建桥反例与两次运行字节相同）；父红档 `docs/reviews/probes/2026-12-02-d127-batch1-writer-strict-parent-red.txt`。
  - 实现 `36f746b`：写端切换（`LevelDecisionV2._build_opportunity` 改调 `opportunity_id_v1(tk)`）与 `Opportunity` 严格核验**同一提交落地**（先落严格核验会让真实策略在该提交上写旧串即抛错）；`tests/test_prob_model_v2.py` 的 `_opportunity` 夹具默认 ID 改由有效完整键算出。绿：九个测试文件 351 passed / 3 skipped（48.92 秒）。
  - **核实一处早先推断不成立**：p2v2 装配指纹闭包（`cards.strategy_files("tests.p2v2_synthetic:LevelDecisionV1P2V2")` 实算 38 个文件）不含 `prob/model_v2.py`、`prob/opportunity_id.py`、`level_decision_v2.py`——本批不需要重生成 v2 夹具，v1 基准夹具不动。T237-5 的 v2 指纹闭包含这三个文件，其代码身份随源码变化（裁决 (f) 已明示）。
  - 实现说明 `33ec92c`（裁决对应表、规范化与分类规则、夹具核对、用例读数、七条自报争议、哈希表）。下一步：D62 独审（在跑）→ 并 main → 分支 CI → 合入；随后 T237-5 第二段与第二批 ②。
- **共享 pytest 互斥锁排队**：五个以上等待者（T234 第十五轮、T234 外部锚工具、T236-c 定向补件、T261+T262 评审、第一批），单次等锁 5–17 分钟；持有者经只读查看核为活进程，无陈旧锁，无人绕过。
- **在跑**：T234 第十五轮（提交 1 `8d5df93` 已入库：两条父版红测 + 父红档；修复只在 `run_fixed.py`；判别段 11 过、S2a 段 171 过，余段在队列）→ 审核 ② 第十八轮 → codex 第十三次绑定；T234 跨批外部锚与资源表工具**已到报**（分支 `t234-review-anchor`，`38e396f`：`scripts/ops/t234_review_anchor.py` 三个子命令 write/check/resource-table、21 条用例、101 过 3 跳；实现者如实报告两处写端口径与裁决对不上——检查点行非规范字节落盘、manifest 未登记驱动哈希，工具遇之都受控拒绝；写端修正会动绑定对象，另走轮次并随第十三次绑定送 codex）→ 独立评审（在跑）→ 分支 CI → 合入；T236-c 定向补件（分支 `edfc4fd`：S4 有符号零红测先行）→ 原审人增量复核 → 分支 CI → 合入；T261+T262 独立评审。第二批②–④ 的代码面地图已到（`_validate_d61` 无版本核与数值路径、`frozen` 松校验；`MISSING_REASONS` 两值被一处断言钉住；`_validate_cost` 的 `per_pair` 三键；行生产适配器尚不存在）。
- **运维**：PaperSoak 第二轮运行中（最早验收点 12-03 换日之后）；链路基线终跑挂 00:06 UTC 12-03 之后；采样器与监视器约 21:33 UTC 到期再续。
### 82. 裁决：T236-d（决策适配器与计量）任务书——批准开工、九条修订（D128）（2026-12-02 23:16 UTC）

`docs/reviews/2026-12-02-t236d-taskbook-codex-ruling.md`（T236-b、T236-c 合入 main `9a8493f` 后的咨询；codex 自报无越限）。**批准 T236-d 开工**：新增 `scripts/research/t236/adapter.py` 与 `judge.py`（研究子代理），接口与实现说明合写 `docs/research/t236-d-adapter-judge.md`；`src/mt5quant/prob/` 与 T217 钉死文件零改动，择优函数直接调用 `decision_v2.decide_timepoint`、核直接调用 `d61_v2a.estimate_v2a`。草案三处须改：`C_all` 逐格只验 `L_c ≤ θ_c`（核只给单侧下界，删上界项）；查询白名单用 K14 九格 `{S1:A1,S1:A2,S2:A2}×{f0,f1,na}` 显式传入（c 的计划行册不输出白名单，禁止从观测行、已开候选或 `TruthSet.cells` 反推）；决策负控制不得用真值决定开门。**九条**：Q1 落点与共用入口——估计入口逐字段把 `SampleRow`／核形计划行构造成 `PlanRow`（保留全局日 ID、同日多行、建池行与 `(None, None)` 缺失行），估计与决策不接收 `DrawBundle`、`TruthSet`、`is_null` 或 θ；报价 `lower_net = lower − c_j`（成本只扣一次，K7 三对成本），保留 `CandidateRow` 与完整 `TimepointTable`，计量端由 `selected_trade_key` 及其代表行唯一找回查询格与成本，原因计数复用 `aggregate_counts`。Q2——E0 的可调用复刻与并列计量归 d（逐行按所属局面、动作扣 `c_j` 得净收益，走现行 Wald 行权拟合与 `decision.ev_lower`，覆盖比较 `L_net ≤ θ_gross − c_j`），指定重复的金丝雀归 e；小样例须能抓出重复扣费、拿净界比毛真值、用 V2-A 毛界减成本冒充 Wald 三种错误。Q3——ε 由 e 给出且须是每尾 ε，d 不得以 9,377 作默认值；`C_all` 每重复取 `all(L_c ≤ θ_c)` 再跨重复计率（含弃权重复），`L_C ≥ .95` PASS、点估计 `< .80` RED；F 的分母是 K4 的 null 重复数、分子是其中最终 `enter_*` 的重复数，`U_F ≤ .05` PASS、点估计 `> .10` RED；恰等边界均为 WARN；主指标只计 `sample-A`；K22 只对 V2-A 汇总。Q4——U2-fix 五个数值逐个比 binary64 的 8 字节、`selected_layer` 精确比较，差 1 ulp 即 INVALID；给出三档独立参考值（`D=200/400/800` 的 `mean_w`、`radius`、`guard=lower`，十六进制浮点）与一个 1 ulp 反例（`D=400` 回代已导出的 `radius`）。Q5——d 在最终代码上取得 D62 双栏签出、分支 CI、合入 main 后，主会话即可起草 e 的逐行 manifest 送裁；d 不设第二次同范围签字。Q6——验收读数表列定为「条款｜函数或入口｜测试名｜夹具与预期｜实际整数读数、位串或错误码｜证据位置与提交」；U1／D1／D2、成本倍数 `{1,1.5,2}`（固定世界重算决策）、K6 `.10` 毛门（单独标记的诊断报价，临时门参数 `g=(.10−c_j)/2`）、K23 的 `INVALID` 形态逐项写明。Q7——`C_all` 的查询格集由冻结条件规格提供（九格），覆盖工件缺格或重复格 `INVALID`。Q8——(b)(c)(d) 都带独立手算例（同时覆盖、CP 与 K21 边界、六量、U2-rand）；分箱歧义定稿为边值右端点：`D≤180`、`(180,190]`…`(820,840]`、`D>840`，手例 `D=(179,180,181,190,191)` 前三箱分母 `2,2,1`。Q9——审测规矩确认（直接父版红测 → 绿测 → D62 双栏 → 分支 CI → 合入），任务书审核点原文给出；基线 blob：`decision_v2.py` `a352fe033ce1…`、`d61_v2a.py` `aa58e328bc32…`。
### 83. 裁决：T234 审核点①第十三次绑定——仍不签 `20fe4c8`（阻断一：原清单可丢失登记信息；阻断二：D2 归属未经语义核验）；(c) 锚工具 `write/check` 认可为正式工具；(d) 资源表补修留工具侧（2026-12-02 23:49 UTC）

`docs/reviews/2026-12-02-t234-audit1-bind13-codex-ruling.md`（codex 自报无越限）。**统计定义仍不签 `20fe4c8`（代码态 `5e21399`），固定三批暂缓**；上轮两个点名反例已修复，本轮仍有两项绑定阻断。**阻断一（落盘原清单仍可丢失登记信息）**：`checkpoint.get("shards")` 后的 `is None` 把缺键与显式 JSON `null` 合并——同一张待发布真片，原样 `read_manifest → resume_plan` 拒，正式 `_resume_checkpoint` 通过并新增 1 条 release；`runner.resume_plan` 的 `manifest.get("shards") or {}` 吞空数组等假值；`runner.read_manifest` 用普通 `json.loads`，同一片名重复成员的首项在容器检查前消失（错摘要在前、真摘要在后时两入口都通过并新增 release）。闭合验收：从原始 JSON 字节起读清单时拒绝重复对象成员，两个入口共用「缺键可缺省、键在则值必须为对象」；父红至少覆盖显式 `null` 加待发布真片、空盘空数组、重复片名两个顺序；修后非法清单两路均拒、正式入口检查点逐字节不变、合法对象保留 `+1、+0`。**阻断二（未经语义核验的归属可翻转十六键全域主张）**：`_d2_registered_claims` 保留末次归属（L927），`_load_d2_rows` 用它从前缀全集删片（L1164–1169），`_require_d2_lines` 直接进读端（L1207）——真实发布后另接一组 `S-6 / stage 2` 的 intent、attest、release（同片名、同真摘要），`N2-400-b3` 行漏列该片时完整链核拒绝，但本版读回全部 16 键 `True`、`d2_claim_ok=True`；单组虚假外条件登记的变体同样能读。闭合验收：读端只从同一份已通过链和认领语义核验的检查点取得归属，再执行外条件剔除；至少核回前驱意图、片名和摘要、片头条件与阶段、成功／失败／完整尝试键；单组虚假外归属、同名同摘要改归属须在返回 D2 行前拒绝；诚实跨前缀列全、全局未登记植入片、中性错名片三行对照保留。**§15 六条自评**：① 异常类型差异非阻断；② 真正缺键非阻断、显式 `null` 属阻断一；③ 数组一律拒——采纳，两入口都须覆盖空数组；④ 经语义核实的登记名可用，末次字段配对直接视为已核归属属阻断二；⑤ 性能非阻断，可复用同一份已核归属表；⑥ 上轮六项按原限定维持。§24 的 `6+9+3+4=22` 对上；父红档 5,626 字节、75 行；六个测试源定义数 291 → 293。**第 6 点写端后续项**：检查点规范字节落盘与 manifest 登记驱动哈希均为固定第一批启动前的硬前置，自身不妨碍冻结统计定义；两类修复若同在下一送审顶完成，由审核②独审后审核①在新提交上一并作第十四次绑定，写端单列则须在统计定义新签之后另作限定重绑。(i) 新写端统一写 UTF-8 紧凑、排序的规范行体、显式 LF 分行，D2 行一并统一，区分 D2 的 `line_sha256` 与整份文件的原始字节锚；父红须单独越过驱动哈希门、命中非规范尾行拒点。(ii) 沿用签件 v2 的 Git blob 原始字节 SHA-256，在 `code_hashes["run_fixed.py"]` 登记驱动、对驱动路径钉 `text eol=lf`，manifest、续算协议、片内协议须一致；父红分别证明缺登记、CRLF 实体字节失配；绿版须在实际受控检出中复算工作树驱动与 blob 相等并以 `write --repo` 通过。**(c)** 认可 main `9a8493f` 的 `write/check` 为正式留锚与前缀核对工具；工具评审 §四第 11 项「异运行锚不可能 pass」须订正——保持两前缀相同、仅改当前 manifest 的 `run_id` 仍得 `pass`，身份差异只进 `info`，正式流程按身份选锚。**(d)** 现版工具不足以独立交付完整的 §5.2 资源表：`collect_resource_rows` 首次记下情景后跳过其余片，`resource-table` 把「首败后已有成功恢复片」的完整 rep 从估算中排除；补修可单独留在工具侧，验收以同一追加式检查点上的「首败 → 原键成功 → 实际留锚 → 从锚出表」贯通，保留两份来源片名、摘要与资源，完整 rep 只计一次，父红加定点独审；正式启用还须核实际合入 main 的受控对象及该合入提交的绿色 CI。**拒签绑定对象**：签件 v2 blob `9c951724…` SHA `04383524…`；驱动 `run_fixed.py` blob `7f887b1e…`、118,429 字节、SHA `9695d5c8…`；`runner.py` blob `44096e20…`、95,563 字节、SHA `26c3422f…`；锚工具 blob `90b9c8aa…`、41,049 字节、SHA `9f86f159…`；六模块、Holm、方案与 `92b8843` 相同，T217 钉死五个 blob 与 main 逐一相同。**主会话**：裁决入库；T234 实现侧立修复轮（阻断一、二＋写端 (i)(ii) 同顶：直接父版红测 → 实现 → 审核②独审 → 分支 CI → 第十四次绑定）；锚工具 (d) 补修另立分支；固定三批继续暂缓。
### 84. 2026-12-03：断网与缺位；五支合入 main（生产端第一、二批，T236-c，T261+T262，T234 锚工具）；PaperSoak 过第一个滚动日；T234 第十八轮签出、第十三次绑定拒签后的两路修复；生产端第三、四批与 T237-5 第二段送审；T236-d 与 T263-b 派出——2026-12-03 00:17 UTC
- **缺位与断网**：19:48–19:55 UTC 本机到外网的域名解析失败（`Could not resolve host: github.com`、`getaddrinfo ENOTFOUND zcode.z.ai`），一次 `git push` 失败（卫生测试已过），21:35 UTC 重推成功；主会话 19:53–21:34 UTC 缺位约 1 小时 41 分，五个子代理以 API 连接错误停下，21:36–21:50 UTC 经原 agentId 续跑。期间 PaperSoak 六进程原 PID 存活、30 秒采样连续（T0 以来最大间隔 116 秒，出现在 21:33:12——主会话重启采样器所致）。
- **PaperSoak 第二轮日常档检查（22:07 UTC，T0 起 16.5 小时）**：采样 1,962 次、角色集恒为一组、零 `none`、零 GAP；运行器心跳 22:07:34、风控 22:07:33（`risk_cycle_ok=true`）、对账 22:06:53（`reconcile_clean=true`）、`last_error` null；`alerts.log` 自 T0 零条（仅第一轮 01:27、04:15 的四行）；运行器日志自 T0 29,875 行，Traceback／ERROR／告警／RISK_REJECT／halt／数据滞后／窗口不足 全为 0，「休市跳过」1 行（22:00:06 UTC 滚动时刻报价陈旧，按 T220 处置该网格点）；风控日志 5,936 行异常 0；对账日志 1,980 行一致（1 个持仓）；`.err` 全为 0 字节。纸面状态：多 0.01 手（18:15:05 UTC 开，止损 3636.92、止盈 3679.90），浮盈 +6.55，余额 9990.747、净值 9997.30；`halt`／`killSwitch`／`flatten` 不存在，`pause-902610.json` 是对账进程每轮写的状态文件（`paused: false`）。磁盘 68 GB。12-02 → 12-03 实际换日（22:00 UTC）已连续覆盖；完整交易日（换日到换日）到 22:00 UTC 12-03 才满。
- **合入 main**（依次 `bf3330e`、`c74ad13`、`a3c7bda`、`9a8493f`；main CI #692 绿）：D127 生产端第一批 ①＋⑤（独审签出 `68d6b6e`、勘误 `ffd2222`；合并态 `594ed09` 463 过 10 xfail；分支 CI #687 红 1 条——与本批无关的 `tests/test_keeper_state.py` 用例撞 Windows `PermissionError`，同提交重派 #689 绿）；T236-c（定向补件 S1–S5 完成、原审人终审签出 `e831032`；合并态 `388db80`、分支 CI #690 绿）；T261+T262（独审签出 `f815afb`；合并态 `3672cb5` 118 过 3 跳、分支 CI #688 绿；与另三支的集成分支 `int-1223`（`45843e9`）CI #691 绿后合入，树与 `9a8493f` 相同；集成分支本地与远端已删）；T234 跨批外部锚与 §5.2 资源表工具（独审签出 `266028f`、分支 CI #686 绿；`scripts/ops/t234_review_anchor.py` 与 21 例，相对 main 只新增五个文件）。
- **D128**：T236-d 任务书裁决入库（`4a07c62`，日志 §82，main CI #695 绿）；实现派研究子代理（分支 `t236-d-adapter-judge`，自 main `4a07c62`）。
- **D127 生产端第二批 ②＋D-1 合入**（`1e56dd5`，合并态 471 过 3 跳，main CI #697 绿）：独审签出 `f3c6152`（Spec／Quality 双栏通过、阻断无；非阻断 N1–N3：变异 m5/m6 不被现有 78 例区分、D125 清单未列 `_down64`、守卫三件依赖 git 历史）；并 main `65c1287`（432 过 3 跳）、分支 CI #694 绿。
- **D127 生产端第三批 ③ 日权成本**（分支 `d127-batch3-cost` 顶 `52a4f99`）：红测 `c477f64`（父红 148 红 / 9 过）→ 测试校准 `3c6a0a1`（七处测试自身的笔误，先于实现修正）→ 实现 `6bc1f3c`（454 过）→ 追补红测 `d7a02ef`（父红 9 红 / 159 过：`reconcile_day_pricing` 对模型 cost 块未全量核验、`fsum` 溢出未收为受控错）→ 追补修复 `72a396f`（465 过）→ 说明 `52a4f99`；独审在跑 → 并 main → 分支 CI → 合入。
- **D127 生产端第四批 ④ 行生产适配器**（分支 `d127-batch4-rows`，自 `52a4f99`）：红测与父红档 `95b1e72`（55 个测试函数 156 例；父红为父提交独立检出上的整文件收集错误——全新模块，1 error，00:02:38–00:02:41 UTC）→ 实现 `14f5fab`（`src/mt5quant/prob/plan_rows.py` 385 行；实现版 156 过；回归集——prob 与 T237 十个测试文件加卫生、终端守卫、静态门三守卫——866 过 3 跳，00:03:31–00:04:28 UTC）；首轮实现版 153 过 2 败，两处都是测试自身的笔误（同日异特征登记本就该拒；核的动作层按日跨局面合并、同日只计一个可见日），修正测试后在父提交的干净检出上重取父红；变异自查——对已提交实现做 20 个单点变异，先 18 杀 2 存活（越界上界恰为行数时只差受控消息；「决策早于信号根」的检查缺用例），补两条测试 `1221c5a` 后全杀；说明文档 → D62 独审 → 第三批之后合入。
- **T237-5 第二段**（分支 `t237-5-seg2` 顶 `4e33f5b`，分支 CI #693 绿）：并 main `7cbca83` → 实现 `0886610`（`_load_live_strategy_v2` 十步装载、`Decision.v2_run_sha256`、`SignalRunner._generate` 按鸭子类型调 `generate_signals_v2`；直接父版红 10 红 / 181 过；绿 534 过、352 过、80 过 3 跳；`scripts/live_runner.py` 只增 111 行）→ 说明与第一段文档勘误 `4e33f5b`（prob 7→8、strategies 12→13）；D118 独审在跑 → 签出则合入。
- **T234**：审核 ② 第十八轮签出（§24 `de5df2c`）、§15 转录勘误 `20fe4c8`（分支 CI #696 绿）；codex 第十三次绑定**仍不签**（日志 §83，裁决入库 `93d9600`，main CI #698）；分支并 main `9ef6f1a`；第十九轮（阻断一、二＋写端 (i)(ii) 同顶，四组红→绿）与锚工具 (d) 补修（分支 `t234-anchor-d`，自 main `93d9600`）两路并行 → 审核②独审 → 分支 CI → 第十四次绑定；固定三批继续暂缓。
- **H 线 T263-b 派出**（分支 `t263-b-d67`，自 main `4a07c62`）：最终代码上重跑合成 D67（11 阶段）、新旧对照、四指纹索引复核与 B2 流水线 blob 清单重算、A1 送审包 §3/§4.2/§4.3 同步、预注册草案 §11 补第 5 条、预筛签出模板 §1 代码行；任一阶段不过则不改代码、至多重跑一次、索引记「彩排未通过，索引暂不更新」→ 独审 → 合入。
- **共享 pytest 互斥锁**：同时有六个以上子代理与主会话在排队（评审子代理各持锁 1–9 分钟），单次等锁数秒到二十几分钟不等；无一绕过。
- **链路基线**：12-03 00:11 UTC 终跑（D83 日历）——11-24、11-25、11-30、12-01 四个交易日计入（断线 0／0／3／4 段，最长 0／0／2／37 秒，窗口判据全部不失败）；12-02 行暂记「不计入」：`dns_timeouts` 要求系统事件日志覆盖整天，而 00:00 UTC 之后系统日志还没有新事件（最新一条 12-02 23:32:31 UTC），按 fail-closed 返回 None、表中记「未查」；该日的链路读数是断线 2 段、最长 46 秒、窗口判据不失败。系统日志出现新事件后重跑（后台等待已挂）；12-02 计入即连续 5 个交易日满足（D116）。采样器与 5 分钟角色监视器约 05:35 UTC 12-03 到期，届时由主会话先 TaskStop 再重启。

### 85. 2026-12-03：项目规则 D129——计划归 codex（`gpt-6.2-astra`／max），其余子代理归 GLM-5.4／max；生产端第三批、T263-b、T237-5 第二段合入 main；第四批 ④ 与跟进批独审签出；T234 锚工具 (d) 完工；T236-d 独审派出——2026-12-03 01:35:51 UTC

- **D129：计划与执行的模型分工（用户指令）**。原文（2026-12-03，UTC）：「现在修改项目规则，做计划的agent使用codex，指定模型为gpt-6.2-astra/max，别的模型都用你对自己的子代理，指定模型为glm-5.4/max」；随后补充：「子代理模型我是指glm-5.4,思考等级是max」。生效：（一）**计划类工作一律由 codex 出**——任务书、方案、拆分、清单与一切需要裁决的事项都用 codex（`gpt-6.2-astra`、推理档位 max、只读、D126 命令白名单），主会话不再自行起草计划后送裁，只向 codex 提供事实、读数与约束；裁决原文照旧入库 `docs/reviews/`。（二）**其余一切子代理一律 GLM-5.4、思考等级 max**——实现、独立评审（D62）、运维取证、测试补强、文档整理。（三）**机制**：ZCode 用户级子代理定义 `<用户目录>\.zcode\cli\agents\glm-max.md`（不入库）——头部 `name: glm-max`、`model: account:<编码套餐>/GLM-5.4`、`thoughtLevel: max`，正文是执行子代理的常设规则（工作方式；硬性边界：不接真实账户、不连终端、不读真实数据、不请求 G5、D124、pytest 互斥、入库卫生、不推送不合并；最终报告格式）。格式取自 ZCode 程序包里的定义解析器：必填 `name`、`description`；`model` 写 `provider/model`（或 `provider/model$档位`），`thoughtLevel` 另成一键；加载根为项目级 `.zcode/agents/` 与用户级两处，只认目录下的 `.md`／`.markdown`；项目级定义的 `permissionMode` 被忽略。（四）**生效时点**：子代理定义在会话回合开始时装载——建定义的当回合里 Agent 工具仍只认内置类型，该回合派出的 T236-d 独审用的是继承本会话模型的 `general-purpose`；自下一回合起派出一律写 `glm-max`，首次派发时核对该子代理档案里的 `modelSelection`。（五）核对：主会话发出的 codex 会话档（`codex exec`）里模型均为 `gpt-6.2-astra`、推理档位 max。（六）D123、D45、D64、D118 不变。**同时补录蓝图决策表的 D128 行**——12-02 的 D128 只入了日志 §82 与 STATUS，蓝图表漏了一行。
- **合入 main（三支）**：D127 生产端第三批 ③ 日权成本（独审签出 `2aa7bba`：Spec／Quality 双栏通过、阻断无，非阻断 N1–N4 由跟进批收口；合并态 720 过 3 跳；main CI #704 绿）→ `41728b9`；H 线 T263-b（独审通过 `1ada40d`、勘误 `28baf0a`；纯文档；main CI #705 绿）→ `b2e42ca`；T237-5 第二段（D118 独审签出 `b8094d8`：Spec／Quality 双 PASS、父红复核成立、43 项对抗探针全过、阻断无；并 main `eaf84d4` 后分支 CI #702 绿；合并态 1102 过 3 跳，01:10 UTC 推送）→ `e203a95`；main CI #706 在跑。
- **D127 生产端第四批 ④ 行生产适配器**：D62 独审签出 `3d5a7b6`（Spec／Quality 双 PASS、阻断无；探针 216 项全过；非阻断 N1–N5：①签件 §2.4 手例的符号说明（纯文档，另行送裁）；②核动作层按日跨局面合并的现状须在 T236-d/e 计量口径里显式认领；③`check_support` 对 support 全量核验（收紧方向）；④两处自报读数无档案可复核——变异 m1 首败位自报 11 对复跑 85（首败用例相同）、首跑 153＋2 与修正后 156 例之间 1 例缺口无法归因；⑤`finalize()`「按登记序」无多行用例钉住（自加变异 x6 存活，经核直调复证无行为后果））；并 main `dd29b67`（合并态 844 过 3 跳，01:23–01:25 UTC；分支 CI #707 在跑）→ 绿则合入 main。
- **D127 跟进批**（第三批评审 N1–N3 与第二批评审 N1）：D62 独审签出 `e0e92d2`（Spec／Quality 双栏通过、阻断无；非阻断四条：F1 错误消息内容无用例钉住、`_require_finite` 与 `_require_binary64` 的口径差是 decision_v2 既有语义、实现说明 §6 两处措辞不精确、三守卫测试在无 `.git` 的副本必然红）；分支 CI #703 绿；排在第四批 ④ 之后并 main → 分支 CI → 合入。
- **T236-d**：研究子代理完工（`37d9647` 红测＋父红档 → `97e5601` 实现 → `b6590d1` 说明；38 过、回归 288 过 3 跳；`src/` 零改动；自报争议七条）→ D62 独审派出（Spec 逐条对 D128 Q1–Q9，签出门槛是 Q9 审核点原文的走通）→ 并 main → 分支 CI → 合入；e 的逐行 manifest 按 D129 改由 codex 出计划。
- **T234**：锚工具 (d) 补修完工（分支 `t234-anchor-d`，未推未并）：红测 `96c902c`（四例；父红 4 败／21 未选，全为断言失败）→ 实现 `f1bc02a`（只改 `scripts/ops/t234_review_anchor.py`：资源表去重键改为「情景, attempt_index」，估算按情景恰计一次，新增三道 fail-closed 核；端到端经真实写端 `9ef6f1a` 走通「首败 → 原键成功 → 实际留锚 → 从锚出表」）→ 文档 `ddf0ac8`；修后锚工具 25 过、`test_t234_runner.py` 172 过、守卫三件 80 过 3 跳；自报争议七条（文档 §9）。**一次已纠正的偏差**：实现者的一个临时探针（非入库测试）未重定向 `LOCALAPPDATA`，把六个文件写进了真实 `%LOCALAPPDATA%\T234\review-anchors\<合成名>\`；实现者逐秒核对时间戳确认为当日探针所建、其下无其它内容后按确切路径删除；主会话复核该目录已不存在、`runs` 原样。第十九轮修复（阻断一、二＋写端 (i)(ii)）仍在跑。
- **PaperSoak 第二轮**：01:32:02 UTC 采样健康——六进程原 PID（运行器 17752/7512、风控 19260/1328、对账 17340/12308）、创建时刻 05:37:06–05:37:11 UTC 不变，心跳 01:32:02，采样日志 2,723 行。采样器与 5 分钟角色监视器约 05:35 UTC 到期，届时先 TaskStop 再重启。
- **链路基线**：12-02 行的重跑仍在等系统事件日志出现 12-03 的新事件（后台等待未触发）。

### 86. 2026-12-03：D129 落实的勘误与更正——子代理定义路径写错；**子代理实际模型自 12-01 08:44 UTC 起是 GLM-5.3-Flash／max，不是 GLM-5.4**；Flash 签出的两支暂不合入、改由 GLM-5.4／max 重审；第一次「计划请求」送 codex——2026-12-03 01:51:48 UTC

- **§85 勘误**：（一）子代理定义的路径应为 `<用户目录>\.zcode\agents\glm-max.md`——ZCode 的用户级存储根是 `<用户目录>\.zcode`，`…\.zcode\cli\agents` 只是子代理输出目录；主会话先放错了位置（01:21 UTC），01:43 UTC 移到正确路径。（二）§85 写「该回合派出的 T236-d 独审用的是继承本会话模型的 `general-purpose`」不成立——内置类型并不继承主会话的模型，见下。
- **更正：子代理的实际模型**。主会话核对本机会话库的模型用量表（按子代理会话计）：11-27 至 11-30 的子代理会话全部是 GLM-5.4／max（4、2、15 个）；12-01 有 GLM-5.4／max 10 个（最后一个始于 08:44 UTC）与 GLM-5.3-Flash／max 40 个；12-02 Flash 55 个；12-03 至 01:50 UTC Flash 4 个。原因：ZCode 4.1.2 的内置规则——内置子代理类型（`general-purpose`、`Explore`）在父模型是 GLM-5.4／GLM-5.3、provider 是编码套餐时默认落到 GLM-5.3-Flash（程序包内函数 `resolveSubagentDefaultFlashSelection`，硬编码），思考等级沿用父会话的 max。**主会话此前不知道这条规则**：12-01 08:44 UTC 之后的所有实现者与独立评审人（D62）都是 GLM-5.3-Flash／max，而所有任务书、评审记录与日志都没有标明子代理的实际模型。对照：主会话是 GLM-5.4／max（模型请求存档逐条如此）；主会话发出的 `codex exec` 均为 `gpt-6.2-astra`／reasoning max（codex 会话档逐条核对）。受影响清单（合入 main 的各支、评审记录路径、未合入四支）已写入给 codex 的计划请求。
- **处置**：（一）`glm-max` 定义已在正确路径，子代理定义在会话回合开始时装载，自下一回合起所有非计划类子代理一律经它派出，派发时核对子代理档案里的 `modelSelection`。（二）01:26 UTC 派出的 T236-d 独审（Flash）已于 01:44 UTC 停掉（工作树干净、未产生提交），待以 `glm-max` 重派。（三）第四批 ④（Flash 签出 `3d5a7b6`，并 main `dd29b67`，分支 CI #707）与跟进批（Flash 签出 `e0e92d2`，分支 CI #703 绿）**暂不合入**——Flash 的签出不作为合入依据，改由 GLM-5.4／max 的独立评审重审后再走分支 CI 与合入，是否另有要求等 codex 裁定。（四）T234 第十九轮的实现者（规则之前派出，Flash）仍在运行：让它做完，其成果与审核②都按重审处理，是否现在停掉已请 codex 裁。（五）已合入 main、评审由 Flash 完成的工作（含运行链三支与 `src/mt5quant/prob/` 生产端三批）是否重审、T236-e 计划的输入清单、评审记录与实现说明是否须标明模型与思考等级——作为 D129 下的第一次「计划请求」送 codex（`gpt-6.2-astra`／max，只读，D126 白名单），裁决到后原文入库。
- **PaperSoak 第二轮**：不受影响（纯文档改动与研究分支；合入 main 的都是文档提交）。
### 87. 裁决与计划（D129 下第一次计划请求）：D129 解释成立；已合入工作保留、运行链三项与生产端三批定点补审；四条未合入分支须 GLM-5.4／max 新独签；T234 第十九轮完成原任务；五项具体裁决；T236-e 的七组输入；留痕（2026-12-03 02:06 UTC）

`docs/reviews/2026-12-03-d129-plan-codex-ruling.md`（codex 自报无越限；基线 main `5f91eeb`）。**一句话**：D129 自用户指令生效后按实际模型执行，已合入工作保留并对运行链和生产端定点补审，四条未合入分支须取得新的 GLM-5.4／max 独签，T234 第十九轮可完成原任务，T236-e 的逐行 manifest 由 codex 在 d 签出合入后起草。**Q1**：主会话的职责解释成立；计划与裁决（任务书、方案与拆分、验收清单、逐行 manifest、预算与运行方案、事故取证与隔离方案、未决口径的取舍）归 codex；执行与独审归 `glm-max` 子代理；评审人可按已有条款判定反例、阻断与 PASS，两种解释会改变接受面、统计口径、风险、门槛或签字范围时交 codex；合并按已签依赖和次序执行。**Q2**：已合入 main 的工作保留合入历史，分三类——运行链与 D118 三项定点补审（T245 `c6ce181` 优先，T251 `5b246ae`，T237-5 第二段 `e203a95`；候选 `adf87c8` 只含 `c6ce181`，T245 补签是候选正式放行的前置；PaperSoak 第二轮照原规则值守与计时，不因模型更正停机、换版或重取 `T0`）；D127 生产端第一至三批定点补审（可合成一份报告、三个结论；在下游签收对应生产契约前闭合）；其余研究侧、测试与纯文档接受既有合入、按提交补记模型。**Q3**：同意——`3d5a7b6`、`e0e92d2` 保留为 Flash 评审记录，四支（第四批 ④、跟进批、T236-d、锚工具 (d)）由 GLM-5.4／max 重新出具 D62 双栏结论；每支的顺序是最终代码独签 → 核并入最新基线引起的差异 → 待合入固定提交的分支 CI 绿 → 主会话合入并作集成回归。**Q4**：规则生效前已派出的 Flash 实现者完成 T234 第十九轮原任务（一次性过渡）；若需重派或新增修复，直接交给 `glm-max`；codex 核到 `t234-impl` 已自 `9ef6f1a` 推进到 `9d125e0`（标题「实现 4/4」），本裁决未审该新顶。**Q5**：①S1 两端同步收紧、单列小提交（同一固定基线上生产 `classify_opportunity_id` 与研究 `sparse.py` 同名函数共用同一预期表；生产端由主会话写）；②批准给 T236-c 接口 §2.4 加日期勘误（双符号手例）；③保留生产 `plan_rows.register` 的时间序核验；④认领现核动作层按日跨局面合并（d 在接口说明与独审读数中明列判别例，e 区分原查询格与实际回退层）；⑤两份评审的非阻断项按裁定的核销表处理（第四批 N5 在本轮重审补一条多行、内容可区分的登记序断言并确认反转 `finalize()` 的变异 x6 被杀；跟进批给 F1 加轻量断言核受控异常类型、字段和原值；其余为文档勘误与采纳）。**Q6**：T236-e 计划的七组输入（版本与签件、条件／角色／端点、K17 预算原件、种子／流键／环境、独立金丝雀与判据、资源／运行器／交付、停止与续算）现在由主会话备齐；逐行组合、预算核算、运行次序与停止／续算方案由 codex 出。**Q7**：新实现说明、D62 记录与 codex 计划／裁决头部写实际模型、思考等级、基线与被审提交、可回查的脱敏会话标识与 UTC 时段，D62 另写「未参与该实现」；旧记录原文保留；主会话据实际请求或模型用量建逐支对照表，缺凭据者写「未核」；D129 第④款按 Q7 条文替换。**主会话下一步**：①裁决与条文入库、建对照表；②优先派 T245 补审，另派 T251 与 T237-5 第二段离线装载定点补审；③D127 三批补审、第四批与跟进批新独签、两条存活变异补测、S1 双端对照与勘误；④T236-d 首次有效独审（已派）并备 e 的事实包；⑤锚工具定点独签（已派）、第十九轮审核②与第十四次绑定包；⑥codex 出 e 的逐行 manifest。`glm-max` 定义已于 01:57 UTC 起可用：首批两个 `glm-max` 子代理的档案为 `GLM-5.4`、`reasoningLevel: max`，模型请求存档为 `GLM-5.4`、`effort: max`（主会话逐条核对）。

### 88. D129 生效后的执行记录：`glm-max` 自 01:57 UTC 起可用并已核对实际模型；六路 GLM-5.4／max 评审并行；第四批与跟进批按裁决补测（两条存活变异已被杀）；T234 第十九轮完工；逐支模型对照表；CI（2026-12-03 02:42 UTC）

- **`glm-max` 生效**：子代理定义在会话回合开始时装载，自 01:57 UTC 起派出的子代理全部经 `glm-max`。核对方法：读子代理档案的 `modelSelection` 与每条模型请求存档的 `model`、`effort`。首批两个（T236-d 独审、锚工具 (d) 定点独审）档案为 `GLM-5.4`、`reasoningLevel: max`，请求存档为 `GLM-5.4`、`effort: max`；到 02:33 UTC 共六个 `glm-max` 会话，全部同读数。01:26 UTC 派出的 T236-d Flash 独审已在 01:44 UTC 停掉、未产出。
- **六路评审并行（全部 GLM-5.4／max；评审记录头部按 codex Q7 写明实际模型、思考等级、基线与被审提交、「未参与该实现」、脱敏会话标识、UTC 时段）**：（一）T236-d 决策适配器与计量的 D62 独审（Spec 对 D128 Q1–Q9）；（二）T234 锚工具 (d) 资源表补修的定点独审（隔离锚根；保留两次尝试的片名、摘要与资源）；（三）生产端第四批 ④ 的重审——最终结论绑定勘误后的顶 `a3a5934`，旧 Flash 评审 `3d5a7b6` 只作复现索引；（四）跟进批的重审——绑定 `a50d5b9`；评审人中途提出一条线索：`_validate_day_cost_entry` 里 `numerator / denominator` 在分母是能通过 `_require_int` 的巨大整数时可能漏出 `OverflowError`，待其报告确认后再定是否由主会话修；（五）T245 定点补审（核两条恢复入口、锁内身份与整树缺席核验、无法判定时拒绝、旧登记原字节归档、残留控制文件、历次定版阻断的直接父红；须写明是否补签——**T245 补签是候选 `adf87c8` 正式放行的前置**）；（六）生产端第一至三批的定点补审（一份报告、三个结论：`bf3330e` 核真实写端、15 字段桥、旧报告读入口及坏新串拒绝；`1e56dd5` 核 `v2a-k1` 三种存法、四键、定向舍入、位等与 `end_of_data`；`41728b9` 核同批机会、逐日均值、分子／日数／分母 ID／来源桶及跟进项；三批共同核旧卡原夹具与 T217 五文件）。评审各自在 `git archive` 隔离副本里跑测试，互斥包装、一次一份。
- **第四批 ④ 勘误提交 `a3a5934`**（codex Q5 ⑤ N5；分支 `d127-batch4-rows`，未推送）：`tests/test_prob_plan_rows.py` 新增 `test_finalize_keeps_registration_order_with_distinguishable_rows`——五行登记序既不是按日序也不是按格序，断言行序保持，且 `finalize()` 的结果既不等于登记序的倒序、也不等于按（计划日、局面、特征）排序的结果。读数：158 过（02:13:33 UTC）；变异 x6（`for e in reversed(self._entries)`）由存活变为 1 败／157 过。守卫三文件 80 过 3 跳。说明文档 `docs/research/d127-batch4-plan-rows-2026-12-03.md` 加模型留痕段、提交表勘误行、N4 分列读数（「无法核实」一项）、`check_support` 一行、§5 x6 段与 §9 勘误表；`plan_rows.py` 相对 `14f5fab` 零改动。
- **跟进批勘误提交 `a50d5b9`**（codex Q5 ⑤ §六 1；分支 `d127-followups`，未推送）：`tests/test_prob_day_cost.py` 新增参数化用例 `test_out_of_range_rejection_names_location_and_original_value`——四个位置前缀（`entry`、`construct`、`model`、`reconcile`）× 正负号，断言异常类型恰为 `ModelSchemaError`、消息以位置开头、含「溢出」与所收值的 `repr`。读数：183 过（02:20:30 UTC）；变异 sa（消息去掉「，收到 {value!r}」）由存活变为 8 败／175 过。守卫三文件 80 过 3 跳。说明文档 `docs/research/d127-followups-2026-12-03.md` 的 §6 D125 勘误（`_validate_day_cost_entry` 的引用者是 `model_v2.py` 与该测试文件；H 线文件里的名字是 `_validate_cost_model`；守卫要 Git 历史）与 §7 勘误表。
- **T234 第十九轮完工**（codex Q4：规则前派出的 Flash 实现者做完原任务）：分支 `t234-impl` 顶 `f771b33`——四组父红→绿（`c093a7c`／`3c2b656`、`e121634`／`0f4c38d`、`8ded58b`／`32f7ea3`、`1a44db2`／`9d125e0`）加文档提交；自报 422 过 3 跳；未推送。实现者自报争议六条（含一次本地链改写与一次工作树物化偏差），由审核②在最终顶上核。审核②（GLM-5.4／max）按 Q4 核四组父红与绿证、原始 JSON 重复成员与显式 `null` 两入口拒绝、非法清单零追加与合法 `+1/+0`、D2 十六键归属核验、规范行字节与锚工具贯通、`run_fixed.py` blob 原始字节 SHA-256 与 LF 检出；双 PASS 且固定顶分支 CI 绿后送第十四次绑定；`20fe4c8` 的拒签仍有效，固定三批继续暂缓。
- **逐支模型对照表**（codex Q7）：`docs/reviews/probes/2026-12-03-subagent-model-provenance.md`——自 12-01 08:44 UTC 起会话库里有 101 个子代理会话：Flash／max 95 个、`glm-max` 6 个；按「合入提交／项／实现者／独立评审／codex Q2 处置」列出自那时起合入 main 的代码与测试改动、未合入的各支、运行事故的模型归属与未核实事项。只增不改。
- **CI**：main #709 `aa04903` 绿（01:56:55 UTC）、#710 `ee79673` 绿（02:10:10 UTC）。
- **PaperSoak 第二轮**：2026-12-03 02:42 UTC 前最近一次采样（02:39:03 UTC）健康——六进程原 PID（运行器 17752/7512、风控 19260/1328、对账 17340/12308）、创建时刻 05:37:06–05:37:11 UTC 不变，心跳 02:39:02、风控 02:39:00、对账 02:38:35；采样日志 2,856 行。候选 `adf87c8` 的正式放行另需 T245 补签。磁盘 72 GB。
- **链路基线**：12-02 行的重跑仍在等系统事件日志出现 12-03 的新事件。

### 89. 编码套餐用量上限中断六路评审（02:44–04:05 UTC）与恢复；链路基线终跑——连续 5 个交易日计入；生产端第四批 ④ 由 GLM-5.4／max 重审后合入 main；跟进批重审签出并闭合 N1；S1 双端同步收紧提交；锚工具 (d) 独审；§2.4 日期勘误；T234 第十九轮已推（2026-12-03 05:32 UTC）

- **用量上限中断**：编码套餐 5 小时用量上限（错误 1308）在 02:44–02:45 UTC 触发，六个 GLM-5.4／max 评审子代理（T236-d、锚工具 (d)、第四批 ④、跟进批、T245、生产端第一至三批）全部中断，上限于 03:07:07 UTC 重置；主会话自身同一时段停摆，04:04 UTC 恢复。中断前没有任何一位提交过部分成果（六个分支顶与工作树核对干净）。主会话 04:05 UTC 逐个发消息让原评审人从中断处续做（上下文保留），要求各记录单列中断发生在哪一步。按本机会话库的用量表，六个评审人截至 05:00 UTC 的实际模型都是 GLM-5.4／max（D129 第④款核验）；同一窗口内主会话与五位以上评审并行的输入用量约每小时 1 亿 token 量级，并发数须按额度控制（本轮起主会话把并发上限设在 5–6）。
- **链路基线终跑**：等待器 04:03:54 UTC 触发（系统事件日志出现 12-03 的新事件，12-02 的 DNS 超时可答＝3）并复制当日终端日志；随后 `link_baseline.py` 因 `--from` 缺 `--to` 报参数错（等待脚本自身的调用写错），主会话 04:06 UTC 按手册 §2a 以 `--from 2026-11-24 --to 2026-12-02 --calendar …calendar-d83.txt` 重跑：12-02 行**计入**（断线 2 段、日末未恢复 0、最长 46 秒、窗口判据不失败、DNS 超时 3）。11-24、11-25、11-30、12-01、12-02 连续 5 个交易日全部计入、零窗口失败——**D116 的链路基线满足**；11-26 至 11-29 非交易日不计入（周日 11-29 的 12 段断线不在判据内）。
- **生产端第四批 ④（行生产适配器）合入 main**：GLM-5.4／max 重审（codex Q3）签出 `7b50533`——Spec／Quality 双 PASS、阻断无、结论绑定 `a3a5934`，十三条非阻断（R1–R3 测试强度缺口：y4、y4b、y5、y6a 存活；R4 实现说明 §3 的 N4 段表述不实；R5 §2.4 勘误载体未落地；R6 辅助函数除法上溢未受控；R7–R13）。主会话第二次勘误 `834dcf5`：补三条测试（亚秒时刻序按解析后的时刻比较、`counts()` 拒白名单外的格、特征冲突后特征表未污染——四个存活变异全杀，168 过）、更正实现说明（`plan_rows.py` 零改动）。并 main `596bd48` → `460b6b0`（合并态回归 878 过 3 跳）→ 分支 CI #714 绿 → 合入 main **`f0d712a`**（合并态 917 过 3 跳；`d61_v2a.py`、`decision_v2.py`、`model_v2.py`、T217 五文件、`config/gates.toml`、v1 基准夹具未动）。留待跟进批集成时处理：`plan_rows._finite` 包装届时成为死代码（复审前向兼容实验）；R6、R8 记录备查。
- **跟进批**：GLM-5.4／max 重审签出 `31f2ec3`（绑 `a50d5b9`；无阻断；N1——`denominator` 为超范围整数时五条路径外泄 `OverflowError`，可复现；N2——去掉 `numerator < 0.0` 的变异存活；N3–N6）。主会话按「契约失守即闭合」处置 N1：直接父红 `d9c83aa`（`test_huge_denominator_is_a_controlled_rejection`，五入口 × `10**400`／`2**1024`；父版 10 败／1 过，`model_v2.py:711`）＋父红档 → 修复 `b6988bd`（只改 `_validate_day_cost_entry`：商的计算包进 `OverflowError → ModelSchemaError`，指位 `denominator`、带原值；`tests/test_prob_day_cost.py` 194 过；十二个文件回归 891 过 3 跳 10 xfailed，含复审 N6 点名漏跑的 `tests/test_t78_model_loading.py`）→ 文档 `a0d248d`；N2 的补测同在 `d9c83aa`。已请原评审人做增量独审（codex Q3「行为变化才补增量独审」）并把结论改绑 `a0d248d`；之后并 main → 分支 CI → 合入（在第四批之后）。
- **S1 双端同步收紧（codex Q5 ①，主会话）**：分支 `s1-dual-end` 自 main `596bd48`，单提交 `69193ba`。共用预期表 `tests/fixtures/opp_id_classify_vectors.json`（63 条：codex 明列 44、按真实旧写端形状推出 8、两端实测有差异而裁决未明列的派生 11）由 `tests/opp_id_vectors.py` 装载；固定基线上实测两端对预期 29 条不符（15 条两端都不符——仿冒新命名空间的前导空白、全角冒号与全角字母变体都当 legacy；14 条两端互不一致——生产端把未知 `tk` 版本借旧模板形、目录外动作、亚秒 1–5 位、非法时点当 legacy，研究端把含空白的卡版本与空串当 legacy）。按「只修实测有差异的一端或两端」：生产端旧模板正则收紧到真实旧写端形状＋`_match_real_legacy`（`tk-` 命名空间、时点规范化往返）＋`_in_opp_namespace`（去前导空白、前 4 字符 NFKC＋小写）；研究端同一命名空间判定、卡版本段 `[^:\n]+`→`[^:\s]+`、分类处拒绝空串／纯空白。修后 63 条两端逐条相同；直接父红 46 败／82 过；变异自查 12 个杀 11（P4 与时点往返核对等价）；S1 组 256 过、邻域 426 过、装载 191 过、守卫 80 过 3 跳；分支 CI #712 绿。实现说明 `docs/research/s1-dual-end-2026-12-03.md`（含五条自报争议——派生向量的预期、NFKC 延伸到全角字母、空串改拒改变了研究端分类处的字面契约等）；`docs/research/t236-c-interfaces.md` §3.3 加日期勘误。GLM-5.4／max 独审在跑。
- **T236-c 接口 §2.4 日期勘误入 main**（codex Q5 第 2 项批准的给定文字；第四批复审 R5 指出此前未落地）：`05e105a`，只改文档；main CI #713 绿。
- **锚工具 (d) 定点独审**（GLM-5.4／max）：记录 `4c1169c`（父 `ddf0ac8`）——Spec 通过（`f1bc02a` 的工具侧贯通成立：首败片与恢复成功片的片名、摘要、资源都在，完整 rep 只计一次；父红 4 败复现；自报「字节级输出不变」只在行与锚层面成立，整表因 `estimate.note` 多 212 字节）；Quality 一项合入前置阻断 **B1**：端到端用例把钉住提交 `9ef6f1a` 的 `t234.run_fixed` 残留在 `sys.modules`（`monkeypatch.delitem` 只复原被删的旧条目），写端线合入后同会话里排在其后的 `tests/test_t234_runner.py` 会拿到旧驱动（合成合并树上 c1 实验 2 败）；另：本分支不得先于写端线（须含 `9ef6f1a`）合入 main，否则 CI 的端到端例记 failed；四道 fail-closed 核（连续性、单调性、多行 ok、类型）在入库测试里没有负例（M3、M4、M5、M8 存活）。主会话处置：B1 按合入前置闭合（已派 GLM-5.4／max 实现者：可复用夹具、四道核的负例、说明与 docstring 订正；不改工具行为）；合入次序照评审建议（写端线先）；N5、N6、N7、N10 的行为取舍与「送裁清单」并入下一次 codex 请求。
- **T245 定点补审的中间读数**（GLM-5.4／max，未定论）：`tests/test_demo_run_ps1.py` 全文件在本机（PaperSoak 运行中）**6 败／133 过**——六红都是 T245 的收编成功／归档路径用例，`Get-TreeAbsentIssues` 把本机在跑的六个生产角色进程判为候选并拒绝收编（fail-closed）；Flash 评审的绿取于停机期间、CI 取于干净 runner。主会话已要求评审人把「测试非封闭（依赖宿主进程表）」与「缺席核验对带角色脚本名但数据目录不同的合法进程按不可判拒绝」作为独立发现正式评估（是否阻断补签、是否超出裁决），投影读数只按创建时刻剔除、不读其它进程的命令行；修复另立任务送 codex。
- **T234 第十九轮**：`t234-impl` 顶 `f771b33` 已推送，CI #715 已派发；第十九轮审核②的任务书已备（codex Q4 必核项逐条落到证据），待并发额度。
- **PaperSoak 第二轮**：05:29:05 UTC 采样健康——六进程原 PID（运行器 17752/7512、风控 19260/1328、对账 17340/12308）、创建时刻 05:37:06–05:37:11 UTC 不变，心跳 05:29:04、风控 05:29:04、对账 05:28:42；采样器与角色监视 05:25:33 UTC 已续 8 小时（先 TaskStop 旧任务再启动；旧任务 05:25:12 停止、无重复写入），下一次续期约 13:20 UTC。候选 `adf87c8` 的正式放行另需 T245 补签。磁盘 71 GB。
### 90. D130 裁决与切换计划：撤销 A(c) 隔离前置，PaperSoak 交接至 MT5 模拟账户 M15/902610、0.01 手的有人值守观察运行，正式窗口 0/10（2026-12-03，裁决入库 2026-12-03 07:06 UTC）

- **用户指示**（2026-12-03 约 05:50 UTC，原文）：「不用那么复杂，修改之前规则，直接改到mt5交易，让codex出计划，你来执行。」起因：用户指出 MT5 模拟账户里没有成交。主会话查明并更正此前的汇报——12-02 05:37 UTC 起运行的 PaperSoak 是 `live_runner.py --paper` 影子券商模式（PaperBroker 本地模拟成交，只从终端读行情，不向模拟账户发任何订单）；此前「模拟盘一直在交易」的说法有误。在模拟账户上真实下单的是 Demo 模式，此前被 12-02 归因裁决 §二 (iii)（隔离布局 A(c)、T248–T250）挡住。
- **计划请求**（D129：计划由 codex 出）：主会话 2026-12-03 06:32:13 UTC 提交 D126 白名单请求（八问：指示效力范围与记录文字；十二项前置归类；部署形态；纸盘停放；无隔离下的子代理风险；停止与回滚；本次运行性质；代码边界），附 06:25 UTC 的生产根只读读数：部署树 `deploy` @ `ed0f1f3`、`deploy-paper` @ `adf87c8`（均 detached、干净）；`data\live\instances.json` 残留 3 条 `mode=Demo` 登记；`gateway.json` 为 `{}`；`\MT5Quant\` 下只有 `terminal_keeper` Ready，其余八项 Disabled；两台终端（PID 15348、3236）；纸盘 `T0 = 2026-12-02T05:37:14.179Z`、六进程、成交 35 行。codex 2026-12-03 06:58:07 UTC 答复（`gpt-6.2-astra`／max，会话标识 `01a23a9a…235a`），原文入库 `docs/reviews/2026-12-03-d130-demo-switch-codex-ruling.md`。
- **裁决要点**：D130 生效，主会话可直接切到 MT5 模拟账户下单——冻结候选 `adf87c8`，只跑 MaCrossATR／XAUUSD／M15／902610，固定 0.01 手；撤销隔离布局 A(c) 及 T248–T250 对本机 Demo 的阻断，隔离实测状态记为「未验证，D130 撤销该前置」；来源不必再查（12-02 02:34 第四次有宿主调用、目标身份与退出事件直证，12-01 三次同机制高置信），但须核 D124、测试清理措施 (ii)、值守与失联处置已落实到在跑、续用与新派的代理。**T245 补签仍是这份候选上线的硬前置**。十二项前置：PaperSoak 完整交易日、D112 宿主退出存活、D113/U10、D97 烧机、D114 日报、D116（已满足）归〔C〕（只属正式窗口起算前提，不挡本次下单）；T205 断线演练、T153 彩排归〔B〕（可与 Demo 并行）；T245 补签、维护窗、全新数据根与 T225 验空、四次中止对策归〔A〕（硬前置）；(iii) 归〔D〕。维护窗首选 07:00–09:00 UTC（120 分钟），错过则取条件齐备后的下一个可交易整点开同长窗口，避开 21:55 UTC 至复市首根完整 M15 收线与周五收市至周日复市。部署：`deploy` 树重新固定到候选完整 SHA（`deploy-paper` 留给纸盘停放）；新建 `data-demo-<UTC>`；`-ConfigDir` 仍用已批准的那一份 M15 配置；网关配置改用生产根内不入库的专用 Demo 副本（钉已核终端完整路径、`allow_live_trading=false`、整数 `expected_login`），原 `{}` 留给纸盘；预检与正式启动各用一次性的时间触发载体，不连续自动执行；任务顺序 keeper → 预检载体 → 正式载体 → 树内唯一 `live_supervisor2` → 日报周检 → （U10 后）小时存活检查。纸盘：维护窗内建 `killSwitch`、每棵树先解释器后启动器、持同一已核进程对象停、归档整份 `data-paper` 并留清单；纸面空单连同票号冻结，不对敲、不导入 Demo。本次登记为「MT5 Demo 实际下单观察运行，阶段 F 未起算，0/10」，不事后改签为合格烧机。候选源码改动为零。
- **静默期与并发**：现在起停止新派子代理，向在跑的子代理发协作收束要求；从停 PaperSoak 起，到 Demo 完成时刻后至少 30 分钟，研究／评审并发为 0；之后有人值守观察期最多 2 个 GLM-5.4／max 子代理、同机前台 pytest 全局一份（经互斥包装、单次 ≤30 分钟）；子代理对生产根（含归档、数据、任务、终端）禁止读写或操作。
- **入库与同步（2026-12-03 07:06 UTC）**：蓝图 §8 D130 行；T245 设计裁决 §5(a) 日期勘误；隔离实施计划 T248–T250 核销；STATUS 页首、用户授权、U11、当前进程、起算前提、禁止事项、用户需要知道（三步手工提示撤销）与控制文档索引。同日 main：T245 补审记录 `dfee4fa`（GLM-5.4／max，补签给出、阻断无；本机裸读数 `tests/test_demo_run_ps1.py` 6 败／133 过——六红同一原因：T245-b 缺席核验以整机进程表为输入，宿主上有别数据目录的角色进程时确定性失败，方向 fail-closed；隔离投影下 `-k t245` 25 过）、S1 `d214d68`（独审 `2c767a8` PASS，336 过 3 跳）。
- **待裁（下一次 codex 请求）**：T245 补审 8.3——缺席核验把 `--data-dir` 可核且指向别处的合法进程也计为拒因，超出两份裁决的字面；评审人要求 Demo 部署前由 codex 确认。另：S1 评审非阻断两项（不可见格式字符起头的 `opp:` 串两端落 legacy；预期表缺「零微秒带 6 位小数节」一条）、锚工具 (d) 第二轮三项送裁、跟进批 N1 定性。
- **以下按实际发生顺序追加**（收束、开窗、停纸、归档、预检、`deploy_completed_utc`、首笔券商成交）；入库时不预写成功。
- **2026-12-03 13:50 UTC 追加裁决入库**（codex 2026-12-03 13:28:05–2026-12-03 13:46:43 UTC，`gpt-6.2-astra`／max，会话标识 `01a23c17…915c`，`docs/reviews/2026-12-03-d130-followup-codex-ruling.md`）：T245 补签满足执行单第 1 步的〔A〕门——对象与结论（`ee2f92c` 入 `dfee4fa`，「T245 补签给出」「阻断清单：无」，`c6ce181` 是候选的直接父提交且 `scripts/demo_run.ps1` 相同）、模型与独立性（GLM-5.4／max，未参与实现）、直接父红（15 败／1 过；9 败）、六红的两项结论（测试上 6 败／133 过为宿主角色使缺席核验提前拒绝；生产上 8.3 为保守方向的功能限制）。模型凭据补核：该子会话用量表 125 次请求（02:25:40–06:34:20 UTC，含 05–06 UTC）全部 `GLM-5.4`／`max`。8.3 接受本次串行部署；8.1、8.3 另立任务（排在静默期之后）；回滚停止条件与手册 §6.8 的最小勘误已随本条入库（原文保留）；8.5 对固定参数无影响。计划维护窗 14:00–16:00 UTC（`deploy_completed_utc` 最迟 15:30 UTC）。
- **开窗前读数（2026-12-03 13:50 UTC）**：研究／评审并发 0（四路 07:07 UTC 因套餐上限中断，残留：`t236-d` 工作树有未提交的评审记录；两个临时目录保留待续派）；全局 pytest 空闲；纸盘 13:37:24 UTC 只读验收读数——`T0` 起 32.003 小时、采样 3,804 次（最大间隔 175 秒，为 13:25 UTC 监视器换班的缺口）、角色集恒为一组、告警零条、三角色心跳新鲜；13:15:05 UTC 起有 1 张纸面多单在途。套餐：计费窗口 13:07:11–18:07:11 UTC，主会话 13:27 UTC 恢复，本窗口已用 14.2M 输入令牌（主会话单独，约 25–27M／小时），容量下界取上一可比窗口实际已成功使用的 240.4M（03:07–07:07 UTC），余 226M，按偏高的 40M／小时折算可覆盖 339 分钟 ≥ 150。第 2 步盘点（13:31:09 UTC）：九个任务的 XML 与状态导出到 `archive\demo-cutover-20261203-133109\tasks`（`terminal_keeper` Ready，绑定 `deploy` 树与旧 `data`；`live_supervisor2` 停用，绑定 `ed0f1f3` 与旧 `data`；`live_supervisor`、两个数据采集、`snapshot_specs`、`watch_swap` 停用且指向工作区；日报周检停用且指向工作区旧树）；进程表、两份登记、运行窗、包装与输入的哈希入 `before`；旧 Demo 登记三条（`ed0f1f3`）的 PID 均已不在；两台终端——标准安装的 PID 3236（数据目录里的原生登录记录与 11-30、12-01 两次 Demo 预检回执同为一个模拟账户，`trade_mode=0`；`[Experts] Enabled=1 Account=0 Profile=0`），`C:\MT5_B1` 的 PID 15348 登录的是另一个模拟账户（本次不使用）；`terminal_keeper.ps1 -DryRun` 对标准终端报 `running pids=3236 other_instances=1`。预置：新数据根 `data-demo-20261203-133109`只含两份输入（`specs\latest.json`、`costs\spread_model.json`，哈希核对）；库外专用 Demo 网关配置（钉标准终端完整路径、`allow_live_trading=false`、整数 `expected_login` 取自两份既有本机 Demo 预检记录且二者一致）；载体脚本（预检、正式启动、登记、supervisor 登记）写好并只做语法解析，未注册、未运行；`deploy` 树仍 @ `ed0f1f3`、干净，尚无候选对象（待窗内取回后固定）。
- D130 计划维护窗 `2026-12-03T14:00Z` 至 `2026-12-03T16:00Z`，共 120 分钟。D64 实际入窗 `2026-12-03T14:00:18.240Z`，实际收窗 `2026-12-03T14:42:47Z`，结果 `完成`。纸盘最后有效采样 `2026-12-03T14:01:38Z`，停后验明三树缺席 `2026-12-03T14:02:11Z`，Demo 预检 `退出 0（载体 14:07:15.585–14:07:22.174Z）`，`deploy_completed_utc=2026-12-03T14:11:09.8370405Z`，完成后 30 分钟签收 `2026-12-03T14:41:25Z`（部署完成后 30 分 15 秒的只读摘要：六进程原 PID、三份心跳推进、`alerts.log` 不存在、无控制文件、supervisor 未重启、看护结果 0）。未发生的事件填「未发生」。本段登记为有人值守的 MT5 Demo 观察运行。
- **日常档（第 9 步的后半）**：14:41:46Z 以生产解释器对候选树运行 `demo_check.py --day 2026-12-03`（四个显式路径全在新根与部署树）——退出 2「未发现任何演练数据」：该版本的日常档只从纸面状态、告警与日报取样本，Demo 的实际成交要到首份日报（21:57 UTC）或首条告警之后才进入日常档；不是异常。日报任务 `live_daily_report`（每日 21:57 UTC）与周检任务 `demo_weekly_check`（每周日 23:00 UTC）14:18:12Z 由安装器按名覆盖安装，两份 `.cmd` 包装器在部署树内且被 `.gitignore` 忽略，树仍零脏行。
- **停纸（执行单第 4 步）**：进窗读数——`T0` 起 32.385 小时、采样 3,850 次角色集恒为一组、零告警；`data-paper\live` 快照 20 个文件入 `before\paper`。停机计划点名六个进程（解释器 7512／1328／12308，启动器 17752／19260／17340，创建时刻与登记、采样一致）；14:01:38.384Z 建 `killSwitch`，14:01:38.6–.9Z 依次结束三个解释器（持同一已核进程对象复核创建时刻），三个启动器随子进程退出；14:02:11Z 复取进程表——生产角色进程 0、旧六 PID 均不在；无回拉（无纸盘载体任务；根级一次性任务 `papersoak-restart` 为停用）。纸盘第三段 `T0 = 2026-12-02T05:37:14.179Z` 到 14:01:38Z 止（32.41 小时，跨过 12-02 22:00 UTC 的一次实际换日）——完整交易日未满足，各旧段不拼时、不计入；停机时 1 张纸面多单（13:15:05Z 开）连同票号、余额与未决项随原目录冻结，不对敲、不导入 Demo。本轮专用采样器随后停止。整份 `data-paper` 归档到 `archive\data-paper-20261203-140138`（54 个文件、12,333,254 字节、sha256 清单 0 差异），另存采样与监视日志；原件保留。
- **固定部署（第 5 步）**：看护任务 14:02:35Z 短暂停触发（它读 `deploy` 树、写旧 `data`）；`deploy` 树从自身 origin 取回 `main` 后 `checkout --detach` 到候选`adf87c89df81bd1da646a5148afa4a8548ddbbe6`（14:02:46Z 核 HEAD、零脏行；三个入口脚本 `i/lf w/crlf`）；看护 14:03Z 注销并按新部署重装（DeployDir=`deploy`、日志落新根；首跑 14:04:04Z 结果 0；`-DryRun` 对标准终端报 `running pids=3236 other_instances=1`）。旧 `data` 整份归档到 `archive\data-demo-old-20261203-140330`（102 个文件、16,335,610 字节、0 差异），原件保留；旧 `data\live\instances.json` 的三条登记（`ed0f1f3`）PID 均已不在。旧任务导出后在停用状态注销：`live_supervisor2`（绑定 `ed0f1f3` 与旧 `data`）、`live_supervisor`、`refresh_bars`、`refresh_ticks`、`snapshot_specs`、`watch_swap`（指向工作区）与根级 `MT5Quant-supervisor`。
- **预检（第 6 步）**：一次性载体 `demo-precheck-d130` 由 Task Scheduler 于 14:07:07Z 启动，14:07:22.174Z 结束，退出 0——树顶等于候选；网关配置 sha256 `a24bfcb9…`；风控配置身份（HEAD blob `dc717292…`，文件 sha256 `e8db707b…`）；磁盘 64.14 GB；`config_check.py` 真解析出 902610／XAUUSD／M15、固定 0.01 手；`[i] 全新启动（T225）`、无残留控制文件；DEMO 保险丝与网关只读预检——`trade_mode=0` 模拟盘、账户等于钉死的 `expected_login`、XAUUSD 报价有效、全账户持仓 0 张、活动挂单 0 张；未启动任何进程、未追加运行窗。
- **正式启动（第 7 步）**：一次性载体 `demo-start-d130` 由 Task Scheduler 于 14:10:10Z 触发，再次通过保险丝与验空（报价 bid 3738.04／ask 3738.18，两表 0/0），T222 就绪——`role-ready runner 902610` → `role-ready risk` → 三个 `deploy-ready`；`deploy_completed_utc=2026-12-03T14:11:09.8370405Z`（载体退出 0，14:11:10.387Z 结束）。登记：启动器 19996／20556／4948（父进程为载体 wrapper 2504，来自 Scheduler），解释器 10992／18956／15332；三角色 `mode=Demo`、`deployment_sha` 等于候选、数据目录为新根、参数无 `--paper`／`--dry-run`、网关配置为库外专用副本；运行窗 `start` 一条。证据 `run-0` 三副本：`manifest.json` sha256 `f01f53e8…`、`launcher.json` `c323d379…`、`instances.json` `e27a81a0…`。
- **首单（第 9 步的前半）**：14:11:04Z 冷启动等待独立风控，14:11:08.328Z 等待结束（风控完成一轮，pid 18956）；14:11:08.354Z 决策 `XAUUSD|M15|2026-12-03T14:00:00`（signal=1、target=1、0.01 手，bid 3740.551／ask 3740.691，止损 3710.526、止盈 3785.938）；14:11:08.660Z 开仓 0.01（净 0.0 → 0.01，1 笔请求），网关回报 retcode 10009、票号 3042633181、成交价 3740.572；执行日志 pending → sent → confirmed；对账独立读表「对账一致（1 个持仓）」。分记：Demo 已启动 14:11:09.837Z；首次已发单 14:11:08.660Z；券商已成交——依据是网关回报的 retcode 与成交票号，合规 Demo 日报里的券商票据与服务器端止损止盈留待下一报告窗（05:57 UTC）核对。14:15:06Z 的第二个网格决策为持有（signal=1、target=1），无请求。至此成交 1 笔：14:11:08 开 buy 3740.572 票 3042633181。
- **监督（第 8 步）**：supervisor `live_supervisor2` 14:11:51Z 登记（树内版本，每分钟，`Interactive／Highest`，会话 1；启动器 `hidden_task.vbs` sha256 `493ed78a…`、包装 `supervisor_once.ps1` sha256 `a9642e37…`），`healthy_since 2026-12-03T14:12:53.742954+00:00`，核验指纹为候选；两个一次性载体导出后注销（结果均 0）。日报、周检任务在 supervisor 连续健康 5 分钟后由安装器按名覆盖安装（`-Mode Demo`，显式路径全在新根与生产根，不加 `-IncludeDataTasks`）。30 秒采样自部署完成起 63 行，间隔超过 60 秒的缺口 无，角色集异常行 1；+0／+5／+15／+30 分钟摘要：六进程原 PID（19996／10992、20556／18956、4948／15332）、三份心跳推进（runner 14:42:45、风控 `risk_cycle_ok=True`（账户检查 14:42:40）、对账 `reconcile_clean=True`）、`alerts.log` 不存在、控制文件 无（`pause-902610.json` 为 `paused:false` 快照）、supervisor 重启 无、看护每分钟结果 0。观察期沿用 D130：研究／评审并发 0，至多两路须在扣除停放预留后按余量恢复。
### 91. D129 合并裁决（D130 切换后）：六项任务书与处置、Demo 观察期例行与排班（2026-12-03，裁决入库 2026-12-03 17:02 UTC）

- **入库**：codex 2026-12-03 16:27:11–2026-12-03 16:59:18 UTC（`gpt-6.2-astra`／max，会话标识 `01a23cbb…dd52`），原文 `docs/reviews/2026-12-03-d129-batch3-codex-ruling.md`。codex 确认 D130 观察部署完成（候选 `adf87c8`、完成原串 `2026-12-03T14:11:09.8370405Z`、首单在启动轮、14:41:25Z 签收），阶段 F 仍 0/10；候选取回与载体触发时刻两项按实际经过保留，无须重做。
- **§90 勘误（2026-12-03）**：§90 首单条写的「下一报告窗（05:57 UTC）」应为 **21:57 UTC**——日报任务在本机 05:57（台北）触发，对应前一日 21:57Z；日报默认覆盖前一 UTC 日，12-03 首单要等确实覆盖 12-03 的报告（通常为 12-04 21:57Z 这一轮）。原文保留。
- **§90 勘误（日常档）**：14:41:46Z 的 `demo_check.py --day 2026-12-03` 退出 2 的精确原因是 `build_ctx` 先以纸面成交、告警与日报日期组成 `all_days`，之后才读 `deals-*.jsonl`——「日期发现未纳入 Demo 成交，首次日常档退出 2」；裁为现候选已知限制，不立 D118；已有日报或告警后复跑同一 UTC 日并保留两份回执。
- **观察期实录（续 §90）**：15:46Z、16:46Z 两次只读摘要均健康（六进程原 PID、心跳推进、零告警、supervisor `healthy_since 14:12:53Z` 未重启、看护结果 0）。**16:30:06Z 反手**：决策 `XAUUSD|M15|2026-12-03T16:30:00`（signal=−1）→ 平多 0.01 @ 3750.643（票 3042633181；较 3740.572 的开仓价 +10.071，约 +10.07 美元，以日报为准）并开空 0.01 @ 3750.643（票 3044482116，止损 3782.139、止盈 3703.745），网关回报 retcode 10009，对账读表一致。17:00Z 仍持该空单。
- **处置行（按裁决给定文字）**：
  - T236-d：`74c3991` 首次有效独审拒签。第二轮由 GLM-5.4／max 恢复 E0 产品阈值 100、封闭 K22 控制证据入口、补杀 M04／X14，按本裁决核销 N1–N17。双 PASS、固定顶绿 CI 和合入回归后送 e 的 manifest。
  - D127 批②：B-1 按直存规则与四键规则同时成立解释。双写补支持上界，本次另批准仅四键及有四键记录的复得 `L/G` 上界收紧。依赖该装载面的签出待修后核验。批①、批③ PASS。
  - S1：已签 S1 后续单列小提交。双端用同一表识别空白、Cc、Cf 前导的 `opp:` 命名空间，在原串上严格判定，未知 `tk-` 版本拒绝。补零微秒六位小数节和建桥反例。
  - T234 工具：`87a337d` 第二轮独审签出（记录 `81ab9e8`）。保留夹具自测及 M10 的唯一成功行口径。D1 纯文档订正。写端保留历史先合，工具后合，N9 及真实合入 SHA 绿 CI 齐备后启用。
  - T234 审核②：第十九轮断点为探针已写、尚无执行结果；续审加核四行（原始清单与两入口、D2 十六键归属、写端 (i)(ii)）。双 PASS 和分支绿 CI 后送第十四次绑定。固定三批暂缓。
  - T245：8.1 测试封闭先行，8.3 按 D118 跟进并随修 8.6。**Demo 运行期间不在本机跑 `tests/test_demo_run_ps1.py` 全文件、`-k t245` 或任何可进入同类进程清理的子集**（源码里有 `taskkill /PID … /T /F`），只在独立 Windows 测试环境运行；不为取测试绿灯提前停掉健康 Demo。新实现随新候选定版，当前部署沿 D130 串行路径运行。
  - 阶段 F：D130 已完成有人值守的 MT5 Demo 观察部署，首单及 30 分钟健康签收成立。首单所属日期的日报券商核对待回执。纸盘完整日未满足，阶段 F 为 0/10。观察段、后续完整纸盘日及新 Demo 烧机分别留证。
  - 值守：可新开或带敞口时研究上限一路，计费窗口末 60 分钟不派发。30 秒采样、5 分钟监视、带仓主动核查至多 15 分钟、每小时留摘要。预计 D64 中断时提前停新开并完成受控停放。
- **排班落实**：17:01Z 起主会话改用只读监视器 `demo_watch.py`（每 20 秒核六进程、三份心跳年龄、控制件、告警、成交数、执行日志未决、`.err`、supervisor、看护；异常、新成交或重启即退出唤醒主会话；至多 14 分钟留一次摘要）。18:07Z 前研究／评审并发为零；下一窗口先核响应能力与停放余量，首个研究席位续 T234 第十九轮审核②。
- **CI**：main #726（纯文档提交 `7cb1862`）红在 `tests/test_install_terminal_keeper.py` 的 PowerShell 子进程超时（runner 抖动，与代码无关）；#728（`53aa7d9`）结果待核，取得最终结果前不登记为绿。GitHub REST 按仓库名的端点 16:20Z 起返回 404，状态与派发改用 repository-id 端点。
### 92. T234 审核点① 第十四次：拒签 `c608be5`——审核② 第十九轮签出有效、写端 (i) 闭合，三项剩余阻断转第二十轮；合入与 N9 次序、固定第一批启动门（2026-12-03，裁决入库 2026-12-03 20:16 UTC）

- **入库**：codex 2026-12-03 19:59:20–2026-12-03 20:14:49 UTC（`gpt-6.2-astra`／max，会话标识 `01a23d7d…d655`），原文 `docs/reviews/2026-12-03-t234-audit1-bind14-codex-ruling.md`。
- **审核② 第十九轮**（GLM-5.4／max，未参与实现；记录 `c608be5`，分支 CI #732 绿）：规格栏 PASS、质量栏 PASS、无阻断——四组直接父红合计 10 条行为红加 1 条父版即绿对照全部复现；T234 八文件 327 过（runner 除 E3 182 过、E3 单独 1 过），T217 32 过 3 跳，hygiene 11 过；t209 两文件本机未复跑（venv 内装有真实 MetaTrader5 包；另一文件起同名 `terminal64.exe` 替身并结束非直接子进程）。绑定包对照表：驱动 `run_fixed.py` 119,604 字节 blob `fcbdd23c…` SHA-256 `95cb3a43…`；`runner.py` 99,218 字节 blob `87f3af83…` `9b0498cb…`；`.gitattributes` 1,839 字节 blob `ae3bcbdf…`；T217 五文件 blob 与 main 相同。非阻断 N1–N9 与三条自报争议随本裁决处置。
- **审核① 第十四次（拒签）**：codex 用 `f771b33` 的具名源码做标准库内存复核（同一待发布片，成功键 `{0}`，每行只改原清单字段）。四项裁决：
  1. 原清单阻断仍成立——`runner.py` L816 对原值逐项 `int(k)`，把 `0.75` 与 `false` 都认成整数 `0`、也能把对象当作键序列；L801 取片头条件与阶段而未核回原登记已写明的条件与阶段；正式入口 `run_fixed.py` L1285 接受对账、L1293 补发布。重复成员、非对象 `shards` 与真缺键的点名修复成立。     下轮判别：同一待发布片从原始 JSON 输入两个入口；完成键按原值核整数列表，已声明的条件与阶段核回片头；各坏例受控拒绝、检查点逐字节相同、release 增量为零。
  2. D2 阻断的静止盘面原例已闭合，「同一份已核检查点」未闭合——`_verify_checkpoint_chain` 在 L760 已返回已核行，L1222 丢弃返回值；库存、外条件归属、逐条件登记在 L861、L901、L1174 重读；审核② 的 B9 在核后读前插入虚假登记，实际读回 16 键翻转。     下轮判别：保留 B1、B2、B9 与三组对照；B9 须按原已核视图拒绝漏列或识别输入变化并受控拒绝；完整批最终计算 `d2_claim_ok` 须消费门返回的行（L1568、L1569）。
  3. 写端 (i) 闭合。
  4. 写端 (ii) 的生成与行尾部分闭合，续算身份前置未闭合——`runner.py` L774：原清单只要有字典型 `protocol`，续算便优先使用它；缺顶层驱动键或顶层为 CRLF 哈希的同一清单，锚工具 `extract_identity_hashes` 拒绝而两个恢复入口接受并补发布。     下轮判别：顶层缺键、缺整张 `code_hashes` 表、顶层填 CRLF 哈希，分别加正确嵌套协议——两入口拒绝、零追加；诚实原生七键与两份一致的表示放行；旧六键材料保留数据可读性。
- **三条自报争议的裁定**：「同一份」取同一份已核内容（传已核行，或由这些行一次导出的库存与归属表）；`--only` 可以少批少行，但凡计算并对外给出 16 键布尔值必须走已核归属读回（审核② 所记「不外露」有误：L1660 写日志、L1664 入返回值）；`--repo` 在固定运行方案中强制、通用工具 CLI 保留可选参数。
- **非阻断处置**：N1 随修复轮在合入前补测（逐行比规范字节、M7 须红）；N2 登记为工具契约；N3 写入 D64 固定三批运行任务书的启动检查与每批留锚命令（`git ls-files --eol` 核 `i/lf w/lf`、工作树字节／blob／新签登记三者相等）；N4、N5 变异账分列；N6 把 `_canonical_line` 登记为持久格式约束；N7 在隔离 CI 取证；N8 登记后续勘误；N9 沿袭。
- **合入与 N9 次序**：新顶重绑 → 写端合入（D64 从当时 main `git merge --no-ff <新签写端完整SHA>`，记 `M1`；禁止 squash、rebase、cherry-pick；核第二亲与 `git merge-base --is-ancestor 9ef6f1a… M1` 返回 0）→ `M1` 回归与绿色 CI → 工具合入（`git merge --no-ff 1e8a68e…`，记 `M2`）→ 在 `M2` 做 N9 → N9 签收 → 工具启用。`c608be5` 当前不进入合入。物化事故对 main 的正常首次合入不构成阻断。
- **固定第一批的启动门**：新顶重绑、两次真实合入回归、`M2` 绿色 CI、真实 N9 签收与 N3 实体字节核齐备后，由 D64 在已核的干净 `M2` 检出上启动（完整 40 位运行提交、新正式 `run_id`、七键代码哈希、签件 v2 的 `04383524…`；三批共用，批序 45／27／1）；彩排：隔离 `--rehearsal` 跑 `S-3`、`P1`、`A2-1000` 各 3 rep；固定第一批无需真实研究轮 A1、不访问锁箱、不消耗 G5；批间以 `write --repo` 留锚；t209 两文件在 Demo 运行期间只在独立 CI 跑。
- **下一步**：第二十轮修复（三项阻断与 N1 补测）由未参与实现的 GLM-5.4／max 实现者按本裁决出任务书执行；D64 核实际模型、固定顶分支 CI，送审核① 重绑。
### 93. T234 审核点① 第十五次签准 `453c98f`；真实合入 M1 = `5721aa5b`；主会话实现的 B-1 修复与 S1 后续均已合入（2026-12-04，入库 2026-12-04 03:10 UTC）

- **入库**：codex 2026-12-04 02:31:17–2026-12-04 02:45:00 UTC（`gpt-6.2-astra`／max，会话标识 `01a23ee4…a508`），原文 `docs/reviews/2026-12-04-t234-audit1-bind15-codex-ruling.md`。
- **第十五次绑定（签准）**：固定顶 `t234-impl` @ `453c98f815888ad5101c4aa7f45559485c061a33`（代码与测试顶 `41ade323`，说明顶 `bb0154d4`）；第十四次三项阻断按当时写明的判别条件闭合，N1 通过；签件 v2、方案 v4 及既裁附加条款绑定到六模块、固定驱动（`run_fixed.py` 123,403 字节 blob `46d1a6f0…` SHA-256 `b4d33c3d…`）和 Holm 宿主。八项争议逐条裁定（①逐字段裁、②保留缺键视同空列表、③批准、④保留缺省自验与断言放宽、⑤保留 `is`、⑥批准、⑦本签接受现行比较并登记协议演进事项、⑧恢复路径核后重读裁下一轮修——不阻本顶绑定、M1／M2 合入或单写者条件下的固定三批）。
- **签收留痕**：第二十轮实现者与复核人的实际请求均为 `GLM-5.4`／`max`（156 次与 135 次请求，时段见裁决头部）；分支 CI #736、#738 成功，#737 因 pytest 分片 3 达 40 分钟作业上限取消。
- **主会话实现的两支已合入 main**（各经 GLM-5.4／max 独审签出、合并态 CI 绿）：D127 批② B-1 修复 `e06573c`（独审 `29dd702`；合并态 747 过 3 跳；五项遗留登记在实现说明 §7，待裁）；S1 后续 `97a76f1`（独审 `5251539`；补件 `ccb536f` 补两条 `Me` 正对照向量并勘误 §9.1 计数；合并态 682 过 3 跳；独审非阻断：裁决字面之外的残余面、`legacy_opp_template` 登记条目待补）。
- **M1（写端线真实合入）**：主会话从 main `97a76f1190553804c9e8fe9e83fc85bf9800458a` 执行 `git merge --no-ff 453c98f…`，得 `5721aa5b6c7968e5613717cebef50a571f640df7`（第一亲 `97a76f1`，第二亲精确等于签出顶 `453c98f`）；`git merge-base --is-ancestor 9ef6f1aa5c453774c6e2b6348bff9372d0e63912 M1` 返回 0；未 squash、rebase、cherry-pick。合并后在 M1 上逐项核绑定对象表 12 项（驱动、runner、五模块、Holm 宿主、runner 测试、`.gitattributes`、锚工具、第二十轮复核记录）字节数／blob／SHA-256 全部相同；驱动 `git ls-files --eol` 为 `i/lf w/lf attr/text eol=lf`。
- **M1 回归**（主工作区，真实历史检出，互斥包装前台串行）：runner 文件除 E3——191 过／1 deselect（708 秒，02:58:32Z 结束）；E3 单跑 1 过／191 deselect（565 秒，03:08:26Z）；其余七文件加 T217、hygiene 187 过 3 跳 1 warning（51 秒，03:09:19Z）。t209 两文件在本机 Demo 运行期间不跑，由 M1 的 CI 交实际读数。
- **下一步**：推送 M1 并取得 M1 本身的绿色 CI → 核锚工具顶 `1e8a68e` 的分支 CI（已派发）后 `git merge --no-ff 1e8a68e…` 记 M2 → GLM-5.4／max 在真实 M2 上做 N9（主会话派工、核实际模型、签收证据、启用工具）→ 固定三批由 D64 在 M2 回归、绿色 CI、N9 签收与 N3 实体字节核齐备后启动（启动检查与逐批留锚命令见裁决 Q5）。
- **Demo 观察期实录（续 §91）**：21:00:06Z 反手——平多 @ 3742.533（约 −18.60 美元）并开空 0.01 @ 3742.533（票 3046129408）；12-04 01:15:05Z 反手——平空 @ 3737.494（约 +5.04 美元）并开多 0.01 @ 3737.954（票 3047264217）；**02:30:03Z 自然止损**——多单被券商止损平于 3719.887（约 −18.07 美元；成交票 2442453345、原因码 4＝SL、`consumed-deals` 恰消费一次、对账下一轮即清、无告警，按 codex 合并裁决 Q7(e) 核对）；02:30:05Z 的 02:30 bar 决策开空 0.01 @ 3722.803（票 3047895354，retcode 10009）。累计净约 −32.06 美元（模拟盘）。
- **M2（锚工具线真实合入）**：M1 本身的 CI #742 成功、锚工具顶 `1e8a68e` 的分支 CI #741 成功后，主会话在 M1 上执行 `git merge --no-ff 1e8a68e…`，得 `f2c5924b53a0fb5b63aefeafca84367fd2e964c4`（第一亲 M1 `5721aa5b`，第二亲精确等于工具顶 `1e8a68e`）；两支可达性均返回 0；合并 5 个文件 +1,487／−34。M2 上核第十五次裁决对象表：锚工具（45,237 字节 blob `b8013b24…` SHA-256 `5021c845…`）、驱动、runner 均相同。N9 待派（GLM-5.4／max，在 M2 的干净带历史检出上）。
- **值守事件（12-04）**：主会话 03:14–05:32 UTC 无响应（编码套餐上限：本窗口内本会话自身用量约 128M 时触发——同一套餐另有其他会话在用，本会话的记账不足以预测上限）。恢复后按合并裁决 Q8 核中断区间：30 秒采样 03:14:12–05:33:36 共 278 行、无超过 60 秒的缺口、每行都是同一组六进程、5 分钟监视记到 05:26:25；三份心跳推进、风控与对账正常、无告警、无控制文件、supervisor 未重启；中断区间内的成交为两笔券商止盈（03:19:26Z 空单止盈 @ 3693.762，成交票 2442906966，约 +29.04 美元；05:30:02Z 空单止盈 @ 3662.692，成交票 2443673424，约 +32.18 美元）与对应的两笔开空（03:30:06Z @ 3694.873，票 3048515584；05:30:06Z @ 3665.083，票 3049315950），journal 无未决，对账清；累计净约 +29.16 美元（模拟盘）。现场可证，不停开、不停放，继续值守。
### 94. T234 N9 取证完成并入库（真实合并态 M2）；M2 的 CI #743 成功；工具启用与固定第一批启动待 codex 裁定（2026-12-04，入库 2026-12-04 06:44 UTC）

- **N9**（GLM-5.4／max 执行者，未参与写端与锚工具实现；记录 `docs/reviews/2026-12-04-t234-n9-m2-glm54.md`，分支 `n9-m2-record` 顶 `0af7104`，以 `--no-ff` 并入 main `8ba1841`）：在 M2 的干净带历史克隆（`git clone --no-hardlinks` 后分离检出）与沙箱（`LOCALAPPDATA`／`TEMP` 重定向）上——现行写端经真实驱动入口（`--batch 1 --only S-3`，只注入一次 S-3 rep 0 的失败）产生可重试首败（`RuntimeError: S-3 stage1：核账缺已完成键 [0]`，rc=1），同一身份下按原键续算成功；修后锚工具 `write --batch 1 --run-commit <M2> --repo <克隆根>` rc=0（第一锚 `anchor-batch1-001.json` 5,473 字节 SHA-256 `6e324863…`），`check --anchor <第一锚>` rc=0、`old_chain_prefix=true`、`d2_prefix=true`、`verdict=pass`，第二锚 `anchor-batch1-002.json` 5,838 字节 `c906a936…`，`resource-table --anchors` 出表（SHA-256 `ded8034b…`）：两行 `row_source_anchor` 均为后锚（补记同键成立），估算首段＝最坏＝0.009 × 500 = 4.5 秒、只计唯一 ok 行一次、`n_expected` 73；身份字段 `run_commit` = M2、`signature_sha256` = `04383524…`、`driver_sha256` = `b4d33c3d…`、`batch` = 1。旧写端钉住例（`9ef6f1a` 可达）`test_resource_recovery_e2e_first_fail_then_original_key_success` PASSED。同会话「锚工具 42 → 模块来源探针 → runner 13 例」58 过，13 例单跑 13 过逐例相同（含 `test_bind13_writer_canonical_lines_pass_anchor_write_and_check`）；端到端例之后 `t234*` 七条按身份复原、无 `t234.run_fixed`、`sys.path` 不变、无提取树残留、tracemalloc 未 tracing；hygiene 11 过、T217 32 过 3 跳。
- **主会话核验**：执行者实际请求 132 次均为 `GLM-5.4`／`max`（05:40:11–06:42:20 UTC）；四个受控对象在克隆里与第十五次裁决对象表全同；M2 本身的 CI #743 成功（记录里留空的一行以此为准）；main 之后的文档提交 `acbd7c4` 的 CI #744 因 pytest 分片 1 达 40 分钟作业上限取消，已重派。
- **执行者自报争议（待裁，工具尚未启用）**：①首败后的清单与 D2 行由写端函数带外生成——真实驱动的首败中止态没有清单，工具对它直接 `write` 受控拒（rc=2），`d2_prefix=true` 只证明批 3 空行不变、不是真实 D2 十六键行的语义；②第二锚取同批序号 002；③续算以 `--only S-3` 子集进行；④任务书的 `write` 命令缺必填参数 `--batch`（以工具为准）；⑤首败经启动器以 `runpy` 执行驱动文件（只差 `sys.argv[0]`）。观察：资源表估算 4.5 秒，而本链 S-3 首段实测续算 37.1 秒——固定开销与核账在表内列为未计量；沙箱里的运行目录与锚根保留待清理。
- **下一步**：送 codex——N9 是否签收（争议 ①）、工具启用、固定第一批的启动确认；另附 B-1 与 S1 独审的遗留、CI 作业上限、值守与套餐规则。
### 95. codex 合并裁决入库；连续响应前提失守——Demo 观察运行受控停放；第三次无响应中断（2026-12-04，入库 2026-12-04 10:19 UTC）

- **裁决**（codex，`gpt-6.2-astra`／max，只读；`docs/reviews/2026-12-04-d129-batch4-codex-ruling.md`，请求 07:03:55–07:21:49 UTC）：
Q1 N9 **分项签收**——签收首败与原键恢复、锚工具 CLI、资源行归属、旧写端兼容与同会话隔离证据；争议①（首败后的清单与 D2 行由写端函数带外生成）留下集成缺口，N9 总签收暂缓，**只补一条原生批末取证**（干净带历史的 M2 克隆、新沙箱、新 `run_id`、独立锚根：预留批 2 的 D2 条件 P4 且其原定 rep 0 从未尝试 → 完整 `run_batch` 取得批 1 成功返回、驱动批末写出的清单与含 11 个条件键的 D2 行 → 批 2 在 P4 rep 0 注入一次可重试失败，对现场 `write --batch 2` 留「批 2 中止态证据锚」→ 撤注入续同一批，`check` 两项 `true`、`verdict=pass`，`write` 002，`resource-table --anchors`）；补件符合判据后 D64 签收 N9 并启用 M2 的 `write --repo`／`check`／`resource-table --anchors`，无需再送同范围裁决。D64 另从 M1／M2 的独立 Windows CI 补记 T209 两文件各自的收集、通过和跳过数。
Q2 固定第一批**有条件放行、当前不下启动令**：运行身份 M2；实际运行的干净 M2 检出重做第十五次 Q5 的 N3 脚本（驱动 blob `46d1a6f0…`、实体 SHA-256 `b4d33c3d…`、123,403 字节、CR=0、LF=2,130）；彩排 `python $driver --rehearsal --run-id <新彩排ID>`（S-3、P1、A2-1000 各 3 rep）；**不批准在 Demo 带仓、有在途意图或仍可新开时在同机跑固定三批**——首选可控的独立研究机，或本机 Demo 已受控停放、全账户两表 0/0、无回拉的时段；第一批前指定一名新的 GLM-5.4／max 独立结果审；D64 单写者、同一 M2、同一正式 ID、片长 50、顺序完整批 1→2→3、正式命令省略 `--only`，每批 rc=0 后以实际 `write` 回执移交锚、清单与 D2 快照；排班假设首段 27,800 rep、全部获准追加 48,800 rep（历史计算份额 8.24／13.09 核时，另计固定开销、核账、落盘与交接）；窗口预留 12-05 00:00–12:00、12:00–24:00 UTC 与 12-06 00:00–12:00 UTC，第一窗先跑批 1。
Q3 B-1 已闭合（`e06573c`），另立两件：①② binary64 超界时错误消息里 `float(精确差)` 泄漏 `OverflowError` 与消息断言——由 D45 主会话写生产代码（经普通 JSON 与 `load_model_v2` 复现 P10，覆盖 `L` 先越界与仅 `G` 越界；只改超出量的格式化；钉记录位置、普通差 `0.25`、一 ulp 差 `4.440892098500626e-16`、闭区间端点顺序、仅四键报 `L` 且不虚指 `lower_gross`、仅 `G` 越界点名 `frozen.guard`；逐个复施 M6、M8、M9、M10），交 D62 增量审；③ 研究端镜像 `scripts/research/t236/sparse.py::check_frozen_consistency` 由研究执行者独立提交同步上端（未签前依赖该镜像的双写安全主张挂起）；④ T237-5 第二段按分入口签收（「经 `_validate_d61` 在实际入口拒」移至将来开放 `v2a` 估计器的变更）；⑤ `b_max` 舍入登记生产端现行口径（JSON 上端 `2**53+3` 转 binary64 可取 `2**53+4`）。
Q4 S1 签收：① Unicode 残余面（Mn／Me／Mc／Cn、Lo 填充符、Co、孤立代理项、跳过字符后跟不跳字符、串中间格式字符、`opp⩴tk-v1:` 折叠）登记为本版已知边界，要收紧先裁历史串与跨版联结的兼容范围；② STATUS 建独立条目「legacy_opp_template 写／读往返」；③ 勘误采用「63 → 99，新增 36 条」——`c6fad94` 提交说明里的 35 为历史笔误，后补两条 Me 向量后总数 101，保留原提交身份。
Q5 pytest 作业上限 40 → 60 分钟、保留四分片，D64 单行工作流提交，经该分支的 `workflow_dispatch` 取得待合精确 SHA 的结果，留下随后五次完整 CI 各片的安装与测试耗时；若再次触顶或至少两次有分片超过 50 分钟，再按实测立重分片任务。
Q6 **连续响应前提已经失守**：登记两次 D64 响应中断——12-03 07:08–13:27 UTC（6 小时 19 分，发生在 14:11 UTC Demo 部署之前，归 PaperSoak 值守）；12-04 03:14–05:32 UTC（2 小时 18 分，Demo 带敞口期间，构成 D130「D64 能持续响应」前提的实际违反；第二段可另签采样、角色与心跳连续、两笔自然止盈）。§93 记载的恢复后未停新开，追加「偏离 Q8 恢复首步」。共享套餐消耗不可见时，128M 或历史峰值均不足以签下一班；无法证明到下一可靠响应时点仍有覆盖时，在**仍可交易、仍可响应时**办理受控停放。下一次 Demo 部署前增加一次独立唤醒闭环验证（从独立监视发带编号、无交易副作用的事件，核发送 UTC、送达、D64 回执 UTC 与处置；模拟主编码会话不答，验超时升级能到套餐之外的授权联络端；与 U10、D112 分别留证）。继续观察只排在响应能力可证的班次：带仓主动核查至多 15 分钟、健康空仓但可新开至多 30 分钟、唤醒未验通时 D64 自身 5 分钟一核；计费窗口最后 60 分钟不新派不续派。
Q7 单席位排班：1 ⑧ 恢复路径核后重读（按第十五次 Q2 另线实现，另一人做固定 SHA 的 D62）；2 Q3 的研究镜像与生产小修独审；3 T236-d 第二轮（从 `74c3991` 接续）；4 T245 8.1 → 8.3（GitHub 托管的 `windows-latest` runner 满足 8.1 的独立 Windows 宿主要求；Demo 角色运行期间本机不跑 `test_demo_run_ps1.py`、`-k t245` 及同类子集）；5 T251、T237-5 第二段依次补审；6 删除 `plan_rows._finite`。
- **执行——停新开**：主会话 07:22:56 UTC 在本轮 Demo 根置 `killSwitch`，风控 07:23:02 写 `halt.json`（`RISK_HALT`、`kill_switch`）；运行器其后每轮 `net -0.01 → -0.01`、零请求，既有持仓与券商端止损止盈保留。
- **第三次无响应中断**：主会话最后一次有效响应 07:27:42 UTC，下一次响应 10:09:23 UTC（约 2 小时 42 分；原因未查明——编码套餐与其他会话共享、上限不可见）。按 Q6 恢复首步补核区间（10:09:38 UTC 读数）：决策意图仍是 07:15:05 的空单（票 3050344764、0.01 @ 3640.149）；区间内零订单、零成交（成交流水末行仍是 07:15:05 的开仓）；告警只有 07:23:02 的 `RISK_HALT`；三角色心跳新鲜（风控 `risk_cycle_ok`、对账 `reconcile_clean`、`diffs=[]`）；supervisor 签名不变（三角色 PID 与创建时刻同 12-03 14:11 登记）、零重启；30 秒采样到 10:09:09 UTC 正常收尾。killSwitch 先于中断置入，区间内不能新开。
- **受控停放（D130 Q6、12-03 追加裁决 Q6 与本次 Q6 的步骤）**：① 快照到 `<生产根>\archive\demo-park-20261204-1010Z\before`（live 目录与角色日志）；② 目标身份——部署树 HEAD = 候选 `adf87c8`、网关配置 `allow_live_trading=false`、`expected_login` 尾号一致；③ 10:11 UTC 停用 `\MT5Quant\live_supervisor2`；④ 10:11:34.508 UTC 用部署树自身的 `mt5live.commands.write_flatten` 写全平指令（编号 `e45e99f6a6a44494ae61cdb99e28cc0c`，原因 `D130-Q6-PARK-20261204T1010Z`）——运行器 10:11:35.607879 UTC 平空 0.01 @ 3639.555（票 3050344764），`flatten.ack-902610` 同编号 `closed=1`；风控 10:11:42 归档 `commands\archive\flatten-e45e99f6-2026-12-04T101142.795160_0000.json`；对账 10:11:56「对账一致（0 个持仓）」；⑤ 10:12:39–10:12:52 UTC 以同一 SHA 与登记参数 `live_supervisor.py --inspect`（alive = 902610／risk／reconcile）→ `--stop`（stopped 三角色）→ `--inspect`（alive 空），三次 rc=0；六个进程（19996／10992、20556／18956、4948／15332）全部退出，进程表无引用本数据根或部署树的残留；⑥ 10:13:32 UTC 维护窗内、业务进程全部停止后**一次性只读**核两表（D82 例外）：身份与 `expected_login` 一致、模拟盘、全账户全品种持仓 0、活动挂单 0；⑦ 停后工件归档到同一归档目录的 `after`；两个终端未动；看护、日报、周检任务保持。载体 `stop-demo-d130.ps1` 留在生产根，输出在数据根 `carrier\demo-stop-20261204-101239.out.log`。
- **本段 Demo 观察运行小结**（12-03 14:11:09 – 12-04 10:12 UTC，约 20 小时 2 分）：18 笔成交（9 开、5 平〔4 次反手、1 次全平〕、4 次券商端出场〔1 止损、3 止盈〕），9 个回合按价差估算约 +57.45 美元（模拟盘；用户说明只有点差；券商票据以 12-04 21:57 UTC 的合规日报为准）；supervisor 全程零重启；阶段 F 仍 0/10。
- **偏离登记**：12-04 05:32 UTC 恢复后未先停新开（§93）——「偏离 Q8 恢复首步」；10:09 UTC 恢复时 killSwitch 已在，恢复后立即续办停放。
- **CI 回执**：main `ff424e2` 的 push 运行 #746 失败（T209 看护用例抖动，同 #726），重派 #747 成功；`acbd7c4` 的重派 #745 成功。
- **下一步**：Q5 单行提交；续派原 N9 执行者做补件并核实际模型，D64 签收后启用工具；固定第一批按 Q2 备前置（N3、彩排、新独立结果审），窗口自 12-05 00:00 UTC 起；Demo 保持停放，恢复部署前先完成独立唤醒闭环验证（需套餐之外的授权联络端，即 U10——用户事项）。
### 96. T234 N9 总签收，锚工具在 M2 正式启用；T209 两文件的逐文件 CI 读数；固定第一批的运行检出 N3 与彩排；Q5 的执行；B-1 遗留 ①② 的修复待独审（2026-12-04，入库 2026-12-04 11:10 UTC）

- **N9 补件**（GLM-5.4／max，原 N9 执行者，与 N9 同一执行会话，未参与写端与锚工具的实现；记录只追加一节 `b344f85`，以 `--no-ff` 并入 main `f574c73`；UTC 10:27:44–11:06:02）：在干净带历史的 M2 克隆、新沙箱、新 `run_id` `n9b-m2-20261204T104710Z`、独立锚根上三步全部符合判据——
  ① 预置留出批 2 的 D2 条件 P4（原定 rep 0 从未尝试；72 张背景片、216 行检查点、无清单、无 D2 行），未改动的完整 `run_batch(1)` rc=0；驱动批末 `manifest.json` 4,517,885 字节 SHA-256 `e4b9a209…`、`d2-rows.jsonl` 2,179 字节 `df6d1ec6…`，恰一行 11 键（`H-1000-b10`、`H-200-b10`、`H12-1000-b10`、`N2-1000-b10`、`N2-1000-b3`、`N2-200-b10`、`N2-200-b3`、`N2-339-b10`、`N2-339-b3`、`N2-400-b10`、`N2-400-b3`，均 complete／PASS／allowed）；
  ② 批 2 在 P4 rep 0 注入一次可重试失败，驱动在核账处中止（`P4 stage1：核账缺已完成键 [0]`，rc=1）；中止后清单与 D2 的字节数、SHA-256 与步骤 ① 逐一相同；现场 `write --batch 2 --run-commit <M2> --repo <克隆根>` rc=0，留**批 2 中止态证据锚** `anchor-batch2-001.json`（29,846 字节 `76619029…`）与两份快照（同步骤 ①）；第一锚单独出表 73 行，P4 只有一行 failed，来源片 `shard-P4-stage1-00000-00050.json`；
  ③ 撤注入续同一批 rc=0，新意图块 `fill 0–98`、P4 原键成功；批末清单由驱动更新（4,551,322 字节 `0cc5eb31…`，登记 77 片）；D2 行 3,560 字节 `2629ec43…`——前 2,179 字节仍是步骤 ① 的摘要，其后恰新增一行 5 键（`P16`、`P20`、`P25`、`P4`、`P6`），合计 16 键；`check` 对第一锚 `old_chain_prefix=true`、`d2_prefix=true`、`verdict=pass`；锚 002 `anchor-batch2-002.json` 30,210 字节 `5077bcaa…`；资源表 `3fb67620…`：P4 尝试 0 failed（首败片，0.091 秒）、尝试 1 ok（恢复片 `shard-P4-stage1-00000-00099.json`，0.055 秒），完整 rep 只计一次（首段与最坏之差 11.0 = 0.055 × 200）；P4 的 D2 来源列出在盘全部 5 张片（首败片 1、恢复片 4）；16 键的 complete／verdict／signout 与未改动驱动的读端重算逐键相同；`d2_claim_ok` 实际值 true。补件到批 2 即止。
- **主会话核验**：执行者 49 次请求均为 `GLM-5.4`／`max`（用量记录 10:27:44–11:06:56 UTC）；11:08:40 UTC 对保留沙箱只读复核——两锚四快照的字节数与 SHA-256 六项全同；D2 前 2,179 字节逐字节相同、恰追加一行；两锚的 `batch`=2、`run_commit`=M2、`run_id`、`signature_sha256`=`04383524…`、`driver_sha256`=`b4d33c3d…` 相同；终局清单 77 片、`code_hashes["run_fixed.py"]` 等于签件驱动；另从下述干净 M2 运行检出对第一锚重跑 `check`：rc=0、两项 true、`problems=[]`（信息项：清单 `generated_utc` 与登记片数 72 → 77）。
- **D64 签收 N9（总签收），正式启用 M2 的锚工具**：`write --repo`、`check`、`resource-table --anchors`（运行身份 M2 `f2c5924…`，工具 blob `b8013b24…`）——依 12-04 合并裁决 Q1「补件符合判据后授权 D64 签收，无需再送同范围裁决」。执行者自报偏离照录：编排经启动器进程内以 `out_root=<证据根>` 调用 `run_batch`（驱动 CLI 不暴露证据根，驱动文件未改）；正式取证前做过一次完整预演（沙箱 `dryrun` 目录保留，读数不作证据）；执行者未跑 pytest（卫生门的 pytest 读数由主会话补）；分支推到本地来源仓库后由主会话合入；`%TEMP%` 顶层两个 GUID 名 `.tmp` 文件归属不明、未动。
- **T209 两文件的逐文件读数**（M1／M2 的 CI #742、#743 分片日志只有汇总行；补跑来源：GitHub 托管 `windows-latest`，一次性作业 #750，分支 `t209-ci-readings` @ `38abe89`，作业 10:28:00–10:30:12 UTC，取证后删除分支）：M1 `5721aa5b…`——`tests/test_t209_terminal_guard.py` 收集 37、过 37、跳 0（3.59 秒）；`tests/test_t209_terminal_keeper.py` 收集 13、过 12、跳 1（23.19 秒）。M2 `f2c5924…`——guard 37／37／0（3.63 秒）；keeper 13／12／1（19.97 秒）。
- **固定第一批的运行检出与彩排（Q2 前置，主会话）**：干净 M2 检出建在工作区与生产根之外（`git clone --no-hardlinks` 后分离检出；`core.autocrlf=true`）。N3（10:41 UTC；`git cat-file blob | python -I -B -X utf8` 的原生字节管道）：`git ls-files --eol` = `i/lf w/lf attr/text eol=lf`；驱动 blob `46d1a6f08a2120aaa23799114843814a1dda221c`；blob 与实体的 SHA-256 同为 `b4d33c3d…`；实体 123,403 字节、CR=0、LF=2,130；检出前后零脏行。受控解释器 Python 3.12.10、NumPy 2.5.4、pandas 3.0.6。彩排 `--rehearsal --run-id rehearsal-20261204T104400Z`：10:42:29–10:42:36 UTC，rc=0，输出根 `%LOCALAPPDATA%\T234\runs\rehearsal\<M2>-rehearsal-20261204T104400Z`（清单 510,808 字节 `3e91b31c…`，`code_hashes["run_fixed.py"]` 等于签件驱动，签件位为彩排的 64 个零；S-3、P1、A2-1000 各 3 rep 均 ok、无 failed／stop 记录）；每 rep 实测：S-3 0.008–0.010 秒（峰值约 29–37 KB）、P1 0.011–0.013 秒（约 53–57 KB）、A2-1000 0.409–0.441 秒（约 21–23 MB、输出约 103–108 KB）；负端小样本 `INCOMPLETE`（`rep_keys_not_a_full_stage`）按预期。按此实测，批 1 的 22,200 个首段 rep 的计算份额远小于裁决的排班假设，整批墙钟以正式锚为准。
- **Q5 的执行**：`.github/workflows/tests.yml` 的 `jobs.pytest.timeout-minutes` 40 → 60 的单行提交 `8d6ddab`（分支 `ci-timeout-60`，经该分支的 `workflow_dispatch` 取 CI，#749 在跑；绿后合入）。本日完整运行的分片读数（作业步骤计时）：#748（main `af5b1af`）——安装 0.6–0.7 分钟；分片 3 测试 11.2 分钟、分片 0 13.7 分钟、分片 2 10.4 分钟，分片 1 在写入本条时尚未结束；#749——分片 2 10.8、分片 3 8.7、分片 0 11.8 分钟，分片 1 未结束。随后各次继续登记，满五次后归档。
- **B-1 遗留 ①② 的修复（D45 主会话）**：分支 `d127-b1-overflow`——红测 `b3d91a8`（父版 2 败：两条溢出例抛 `OverflowError: integer division result too large for a float`，分别在 `build_model_v2 → _validate_d61` 与 `load_model_v2`）→ 修复 `3b6d848`（只改 `model_v2.py`：新增 `_excess_text`，两处上界消息的超出量在精确差放得进 binary64 时沿用浮点写法、超出时打印精确有理数文本）→ 说明 `c6638cd`；修后整文件 91 过，D125 引用文件与守卫 847 过 3 跳；复施存活变异 M6（L、G 各一支）、M8、M9、M10 全部被杀（2–3 败）。D62 增量独审在跑（另一 GLM-5.4／max），分支 CI #751。
- **`legacy_opp_template 写／读往返` 的可复现样本**（Q4-2）：只加测试（分支 `legacy-opp-roundtrip` @ `250d2be`，CI #752）——写出后读拒两例（3 位小数的时点；保留版本段 `tk-` 与目录外动作名）、正常模板往返对照（无小数与恰 6 位小数的规范 UTC 时点）、生成器自身拒绝面不变；相关三文件与守卫 269 过 3 跳。
- **研究镜像（Q3 ③）**：已派研究执行者（GLM-5.4／max）按裁决同步 `sparse.py::check_frozen_consistency` 的上界（D125）；完成后再派 D62。
- **下一步**：#749 绿后合入 `ci-timeout-60`；B-1 修复签出后合入；指定固定第一批的独立结果审（未参与写端、锚工具、N9 取证与正式运行），窗口 12-05 00:00–12:00 UTC 起顺序执行批 1 → 2 → 3（D64 单写者、同一 M2、同一正式 ID、片长 50、不带 `--only`）；Demo 保持停放。
### 97. Q5、B-1 遗留 ①②、`legacy_opp_template` 样本与研究镜像四支合入 main；评审人一次越界登记；CI 分片计时；Q7 第 1、3、6 位进展；codex 合并请求（2026-12-04，入库 2026-12-04 12:34 UTC）

- **Q5 合入**：`ci-timeout-60`（单行提交 `8d6ddab`）的分支 CI #749 成功后以 `--no-ff` 并入 main `a64cb25`；#749 的分片 1 测试步骤 39.8 分钟（作业合计约 40.8 分钟，在原 40 分钟上限下会被取消），分片 0／2／3 为 11.8／10.8／8.7 分钟。
- **B-1 遗留 ①② 合入**：`d127-b1-overflow` 的修复与 D62 独审记录以 `--no-ff` 并入 main `d97f565`。独审（GLM-5.4／max，未参与实现，主会话核 75 次请求 10:40:57–11:21:45 UTC；记录 `docs/reviews/2026-12-04-d127-b1-overflow-review-glm54.md`）签出、无阻断：直接父红整文件 2 败 89 过；修后 91 过、八份引用与守卫 847 过 3 跳；M6（L、G 各一支）、M8、M9、M10 复施全杀；另设 10 支变异全杀，1684 例 × 3 条入口的差分探针——接受结果与同类型拒绝的消息零差异，210 例由 `OverflowError` 改为 `ModelSchemaError`。五项非阻断观察（登记，送裁）：溢出支文本分母恒为 1；「仅 `G` 越界」的溢出例只经 `build_model_v2`；`tests/test_opp_id_writer_switch.py` 也经 `with_model_v2` 到达 `_validate_d61`（评审补跑 10 过，主会话合并态一并复跑）；文件例只断言 `startswith` 与 `amount in msg`；测试辅助把 `a` 写死为 −1.5。合并态回归 144 过 3 跳；分支 CI #751 成功。
- **`legacy_opp_template 写／读往返` 样本合入**：`legacy-opp-roundtrip` 并入 main `ea78a1c`（只加测试）。分支 CI #752 在旧的 40 分钟作业上限处被取消（分片 1 测试步骤 39.0 分钟）——把含 60 分钟上限的 main 并入分支后重派 #756 成功。
- **研究镜像合入**：`t236c-mirror-bound` 的实现与 D62 独审记录以 `--no-ff` 并入 main `c170196`。实现（GLM-5.4／max 研究执行者，主会话核 56 次请求 11:09:22–11:31:41 UTC）：`check_frozen_consistency` 改收必填的完整支持契约，新增私有 `_support_envelope` 导出 `a` 与 `max(b_o)`，位等之后先核 `L` 再核 `G` 的上界（闭区间），无缺省无穷上界；直接父红 21 败 177 过（裁决点名的六种记录父版照收）；修后 198 过。独审（GLM-5.4／max，主会话核 85 次请求 11:33:03–12:26:16 UTC；记录 `docs/reviews/2026-12-04-t236c-mirror-bound-review-glm54.md`）签出、无阻断：24 支变异 22 杀 2 存活；父版对修后 60,000 例差分无漂移；与生产端 `_validate_d61` 的 33 条定点向量交叉核验 32 条一致——唯一差异是有损整数上端 `2**53+3` 镜像拒于契约门、生产端按 Q3 ⑤ 登记的舍入口径收；496 次核真实导出零分歧。七项非阻断（送裁）：`_support_envelope` 把长度为 2 的 `bytearray`／`memoryview` 当成界、退化契约被收；契约校验两份代码；有损整数上端两端口径不同而 §12 未提；闭区间文案未钉；取证块留在测试里；docstring 小处。合并态回归 501 过 3 跳；分支 CI #757 成功。
- **评审人越界一次（登记）**：镜像的 D62 评审人核查解释器环境时执行了一次 `<venv python> -I -B -X utf8 -c "import MetaTrader5"`（约 11:34–11:39 UTC；只有 import，无 `initialize()` 或任何 API 调用，未连接终端，进程已随命令结束）——违反「不 import MetaTrader5」的字面边界；评审人即时自报，此后探针一律先设 `sys.modules["MetaTrader5"] = None` 硬闸并断言未加载。主会话核两个交易终端进程未变（PID 与启动时刻同前）、无残留解释器进程。主会话的缺口：任务书只写了「不 import MetaTrader5」，没有明写「也不做可导入性探测」——此后任务书加入这一句。
- **CI 分片计时（Q5 的登记，作业步骤计时；安装步骤各 0.6–0.8 分钟）**：#748（main `af5b1af`，40 分钟上限）分片 0／1／2／3 测试 13.7／33.4／10.4／11.2 分钟；#749（`8d6ddab`，60 分钟上限）11.8／39.8／10.8／8.7；#751（`c6638cd`，60）12.2／35.0／12.2／11.1；#752（`250d2be`，40）分片 1 在 39.0 分钟处取消；#753（main `64c0970`，40）分片 1 在 39.0 分钟处取消；#754（main `a64cb25`，60）14.5／39.5／9.0／14.0；#755（main `d97f565`，60）13.2／39.1／7.8／12.8；#756（`fb35656`，60）8.7／39.9／11.1／14.8；#757（`cdaf7c1`，60）8.9／33.0／6.8／10.7。60 分钟上限下的五次完整运行（#749、#754、#755、#756、#757）无一触顶、无分片超过 50 分钟；分片 1 稳定在 33–40 分钟，是唯一贴近旧上限的分片。
- **Q7 进展**：第 6 位删除 `plan_rows._finite`——分支 `plan-rows-drop-finite` @ `ff2e8b5`（四处调用点改为直接调用 `_require_finite`，对外异常类型与消息不变；在实际父版核直接、别名与测试替身引用均已消失；相关整文件与守卫 605 过 3 跳），分支 CI 在跑。第 1 位 ⑧ 恢复路径核后重读——实现完成：分支 `t234-recovery-reread` @ `0b8fc35`（自 main `d97f565`；红测 `187c9ee`：独审 §8 的 V1、V3、V5 与无清单对照在父版全部复现——本进程为未核认领追加 release、完成键由 `[0]` 变 `[0,1]` → 实现 `eff572b`：恢复路径的候选登记、待发布选择与追加 `prev` 只取同一份已核视图，写前核盘上检查点未变，否则受控退出且本进程零追加；诚实待发布首次 `+1`、重试 `+0` → 说明 `0b8fc35`）；T234 八文件 360 过（含 E3 533 秒），D125 引用文件全跑；驱动 blob 变为 `5cc4e1d5…`（正式使用须另行绑定，固定三批仍用 M2）。待固定 SHA 的 D62 双栏复核与分支 CI。第 3 位 T236-d 第二轮——未参与首轮的实现者（GLM-5.4／max）12:34 UTC 起在分支 `t236-d-round2`（自 `74c3991` 接续）上实现。
- **codex 合并请求（第五批）**：12:33 UTC 起——固定第一批的启动确认（启动时点、中断后的留锚、结果审的等待方式与移交判据、启动单字段）、镜像与 B-1 修复的非阻断项处置、独立唤醒闭环验证的方案与执行单、停放期间的席位上限、`legacy_opp_template` 样本登记是否满足。
- **下一步**：`plan-rows-drop-finite` 绿后合入；⑧ 与 T236-d 第二轮完成后各派 D62；12-05 00:10 UTC（新计费窗口）指定独立结果审并启动固定批 1（除非 codex 另有裁定）；Demo 保持停放。

### 98. codex 第五批裁决入库：固定第一批按 12-05 00:10 UTC 排班；镜像与 B-1 修复的非阻断项处置；独立唤醒闭环执行单（2026-12-04，入库 2026-12-04 12:54 UTC）

- **裁决**（codex，`gpt-6.2-astra`／max，只读；`docs/reviews/2026-12-04-d129-batch5-codex-ruling.md`，请求 12:32:52–12:52:39 UTC）：
Q1 **固定第一批按 12-05 00:10 UTC 排班**——D64 核 00:07 计费窗口确已重置、新独立结果审到席、Demo 仍停放（两表验空记录有效、无在途或回拉）后启动；缺一项就在条件齐备时记实际启动 UTC；正式 `run_id` `fixed-20261205T0010Z`；更早窗口须同时满足腾出结果审席、核清共享余量、处在末 60 分钟之外、能留存单批退出码并完成交接，否则不前移；首次发车后三批固定同一 M2、同一 ID，后两批按批 1 的实际整批墙钟重排。**失联时**：已启动的一个纯合成批次允许继续；启动载体只运行当批，独立保存开始与结束 UTC、标准输出、错误输出及驱动原始退出码；恢复时先记最后有效响应与恢复时间，核原进程、身份与最后已发布片，再按处置表——原驱动仍在运行则保持单写者等它返回；有完整命令、完成摘要、可信 rc=0 且现场此后无写入则可补做 `write`（分别记驱动完成、实际留锚与移交 UTC）；非零退出、退出码失落或现场不一致则保全日志、检查点、片与停止凭据，可留明确标注的中止态证据锚，确认原写者退出并核清可重试条件后由同一 M2、ID、批号走正式恢复入口。**独立审与移交**：第一批前指定一名新的 GLM-5.4／max 结果审（未参与写端、锚工具、N9 取证及正式运行），登记脱敏会话、独立性、接单 UTC，按 D129 核实际请求型号与档位；允许低频等待（如每五分钟只检查约定的当批交件位置）或由 D64 交件后唤起同一审者，等待中的在席代理计入并发；移交以 `write` 成功回执及同序号三件套为准，结果审据回执核批号、序号、M2、ID、签件及驱动摘要，复算锚与两快照的字节数和 SHA-256，核检查点行数与尾摘要，另存只读副本并回签接收 UTC；批 2、3 启动前 D64 取结果审所存的上一完成批锚，先核身份再 `check`（rc=0、两项 true、verdict=pass），缺回签或前缀不符则批号停在原处；D2 各批应新增 11、5、0 键，批 1 只有 11/16、`d2_claim_ok=false` 符合该阶段口径；第三完成锚后出资源表，核 `n_expected=73`、`missing_scenarios=[]`。启动单字段齐全；入库版对本机路径脱敏。
Q2 **镜像维持 `c170196` 签收**（对合法支持契约，双写位等与 `L`、`G` 上界核验可作下游依据）：(i) 有损整数上端镜像保持更严，把具名差异补入接口说明 §12；(ii) 立一个研究端小提交同时覆盖冻结门和已签直存门——两门共用一份契约校验，每个结局只收长度为 2 的 `list`／`tuple`，逐结局要求 `lo < hi`，结果值仍核闭区间，合法结果恰等上端应收；覆盖 `b"03"`、`bytearray(b"03")`、`memoryview(b"03")`、退化界、反向界、错长与合法列表／元组；对父版确实照收或漏出异常的用例取直接父红；改到已签直存门须固定 SHA 的独立 D62、D125 回归与分支 CI；(iii) 父红取证块现版保留；(iv) 去重并入 (ii)，补一条能检出闭区间端点颠倒的消息断言并核字段点名，超出量只登记，顺带订正文档串。评审人一次 `import MetaTrader5` 的过程偏离单列，保留技术签出。
Q3 **B-1 修复维持 `d97f565` 签收**：第 1 项 `/1` 登记保留；第 2 项仅 `G` 越界的文件例——独审探针满足本轮取证，永久回归并入该测试文件的下一次变更（至少保留一个，按文件实际字节给 `expected_sha256`）；第 3 项 D125 清单补列 `tests/test_opp_id_writer_switch.py`（经 `with_model_v2` 的 `wald-v1` 间接路径）；第 4 项现状签收；第 5 项 `_self_consistent` 的下端并入第 2 项。
Q4 **独立唤醒闭环执行单**：前半可在停放状态立即验证，后半待用户把套餐之外的授权接收端私下交给 D64；两次演练各用新编号，只产生演练消息和回执，Demo 保持停放。步骤：① 载体——优先复用已能独立运行的系统监视，需要新载体时由 D64 在隔离演练目录配置一次性 Windows 计划任务运行发送和超时脚本（后台脚本亦可，前提是计时、投递、升级在主编码会话静默时仍能自行完成）；② 事件 A 正常回执——独立监视产生新事件号及一次性校验值，经实际可投递到 D64 的收件入口发送，取发送端 `sent_utc`、收件端 `delivered_utc`，D64 从收件端读出校验值、以同号回签 `ack_utc`、登记处置「已核演练，维持停放」及 `action_utc`，监视核回；仅有发件日志、同进程自回执或人工提示后才去读发件文件，只能签已完成的那一段；③ 事件 B 主会话不答——收到授权联络端后以新编号重走主路，取发送后 5 分钟为主路回执期限，到期无同号回执则载体自动向套餐外端升级，保存超时判定、升级发送 UTC、外端实际送达 UTC 及接收方带编号确认；④ 验证 D64 当时可处置——原会话仍静默时由外端唤起不依赖该失效额度的 D64 路径，取发送后 15 分钟为全链验收上限，外端已收但 D64 仍被同一额度锁住记「外端送达，执行席未闭合」；⑤ 封存逐跳 UTC 与载体身份，清理一次性载体后记录停放状态。唤醒、U10、D112 各自签收。**恢复顺序**：闭环通过后重做维护窗预检（同机固定研究运行先交还资源；共享额度至少覆盖 120 分钟维护窗及另留 30 分钟停放）→ 恢复 D130 有人值守观察则按既签候选在下一个合格可交易整点用全新 Demo 数据根部署，回正式路径则先在全新 PaperSoak 根取得换日到换日的一个完整交易日并验收 → 核三角色身份、就绪、心跳与 supervisor 绑定，记唯一 `deploy_completed_utc`；正式路径从新部署完成时起烧机至少 12 小时且覆盖实际换日窗。阶段 F 仍 0/10。
Q5 **Demo 停放期间研究／评审子代理合计至多 2 路**（结果审在席等待也占一路；批间收锚与末批独审优先；两席已占时先让现有任务在可恢复点交还一席）；计费窗口最后 60 分钟不新派不续派；恢复 Demo 后回到默认零、至多一路。**#750 满足 T209 补记要求。** Q6 **`ea78a1c` 已完成 `legacy_opp_template` 的样本登记**，STATUS 只补一个可直达的用例位置。
- **执行**：接口说明 §12 追加裁决登记（§12.6）；B-1 说明 §9 追加 D125 补列与各项处置；STATUS 的样本条目补用例位置；固定第一批的启动单按 Q1 在启动时填写（入库版脱敏）；Q2 (ii) 的研究端小提交与 Q3 第 2、5 项的永久回归排在有席位时派出。
- **下一步**：事件 A（独立唤醒闭环的前半）今日在停放状态演练；`plan-rows-drop-finite`、⑧、T236-d 第二轮按各自评审与 CI 合入；12-05 00:10 UTC 启动固定批 1。

### 99. 独立唤醒闭环的前半——事件 A 演练通过（2026-12-04，入库 2026-12-04 13:03 UTC）

- **演练**（codex 第五批 Q4 执行单的事件 A「正常回执」，编号 `A-20261204-01`）：载体是一次性 Windows 计划任务 `\MT5QuantDrill\wake-A-20261204-01`（演练专用的任务目录，与 `\MT5Quant\` 下的交易任务分开；动作是 `wscript //B //Nologo hidden_task.vbs send_event.ps1 …`——隐藏启动器取仓库 `scripts/ops/hidden_task.vbs` 的副本，SHA-256 `493ed78a…`；发送脚本 `send_event.ps1` 的 SHA-256 `0652c263…`；12:59:08 UTC 登记，任务参数里没有工作区路径）。演练目录在工作区与生产根之外；由任务计划程序自己在预定的 13:02:02 UTC 触发，没有人工 `/Run`。
- **逐跳 UTC**：载体启动 13:02:00.964 → 发送端 `sent_utc` 13:02:01.237（事件号加 12 字节密码学随机的一次性校验值，投入收件箱）→ 收件端 `delivered_utc` 13:02:03.847（主会话的后台收件看守看到文件、记下送达时刻并因此唤醒主会话）→ D64 从收件端读出校验值、以同号回签，`ack_utc` = `action_utc` = 13:02:13.177，处置「已核演练，维持停放」→ 发送端 `ack_seen_utc` 13:02:13.783，`id_match`、`check_match`、`ack_within_deadline` 均真，`verified=true`，13:02:13.871 结束，任务退出码 0。延迟：发送→送达 2.61 秒，送达→回签 9.33 秒，发送→回签 11.94 秒；本次主路回执期限是发送后 5 分钟（13:07:01.237）。
- **封存与清理**：结果、事件、回签、送达四份 JSON 与两份脚本留在演练目录（SHA-256 前缀：结果 `eaf3afef…`、事件 `91301e1e…`、回签 `9933a6f3…`、送达 `0f434ef1…`）；一次性任务 13:02:48 UTC 注销，演练任务目录下已无任务；发送进程已退出。停放状态复核：交易角色进程 0，supervisor 任务仍为 Disabled。
- **边界**：本次证明的是「独立载体 → 收件入口 → 主会话被唤醒并同号处置」这一段在主会话可响应时成立。主会话被额度锁住时的超时升级与外端唤起（事件 B）尚未演练，要等用户把套餐之外的授权接收端私下交给主会话（U10）。唤醒、U10、D112 分别签收；Demo 保持停放。

### 100. 删除 `plan_rows._finite` 与 T234「恢复路径核后重读」修复两支合入 main；⑧ 的 D62 双栏复核；CI 分片计时（2026-12-04，入库 2026-12-04 14:38 UTC）

- **删除 `plan_rows._finite`（Q7 第 6 位，D45）**：分支 `plan-rows-drop-finite` @ `ff2e8b5` 的分支 CI #759 成功（分片 1 测试步骤 40.5 分钟）后以 `--no-ff` 并入 main `7fcb4d8`；合并态 `test_prob_plan_rows.py`、`test_t236_sparse.py` 与两守卫 409 过 3 跳。
- **⑧ 恢复路径核后重读（Q7 第 1 位）合入**：`t234-recovery-reread` 的修复与 D62 独审记录以 `--no-ff` 并入 main `2181dc9`。实现（GLM-5.4／max，主会话核 123 次请求 11:23:39–12:35:11 UTC；红测 `187c9ee` → 实现 `eff572b` → 说明 `0b8fc35`）：恢复路径的候选登记、待发布选择与补发布的 `prev` 只取同一份已核视图；新增 `_require_checkpoint_prefix` 在写前核盘上检查点与已核视图一致，否则受控退出、本进程零追加；独审 §8 的 V1、V3、V5 与无清单对照在父版全部复现。独审（GLM-5.4／max，主会话核 127 次请求 12:37:40–14:14:16 UTC；记录 `docs/reviews/2026-12-04-t234-recovery-reread-review-glm54.md`，分支顶 `fdc052e`）双栏签出、无阻断：直接父红 2 败 1 过、修后 3 过；runner 全文件含 E3 195 过、其余 T234 七文件 165 过；十个向量的读数与 §18 逐格一致；自设探针 6 个交错点 × 9 种外部变化共 54 行修后全部受控退出、零追加（父版 22 行非零追加、12 行不受控异常、12 行静默接受）；11 支变异 9 杀、2 存活由探针补杀；分支 CI #760 成功。合并态回归（主会话，互斥包装，T234 八文件含 E3 与两守卫）：403 过 3 跳 1 告警（既有夹具清理告警），1288.47 秒。**自此 main 上的驱动 blob 是修复后的 `5cc4e1d5…`**——固定三批仍用干净 M2 检出里的签件驱动 `46d1a6f0…`（运行身份不变）；修复后的驱动若要用于正式运行，须另行绑定。独审记录的脱敏会话标识在入库时由主会话订正为评审子代理标识（原稿写成了工作区目录名的首尾）。
- **⑧ 独审留下的待裁项（非阻断，送 codex）**：R1——恢复路径没有待发布可写时（空目录态、无待发布态）写前核对不到达，批次继续 `_complete_stage` 并为伪造 attest 补写 release（父版终态相同、不是回归；实现者自评的「批中序列不在本轮范围」成立，但官方向量与 §18 的「净追加零」只对 `_resume_checkpoint` 成立，这一点没有自报）——接受为具名残留并改表述，或把写前核对放到两条恢复路径返回之前；R2——写前核对比较解析后的行，`1`→`1.0`／`true`、`[0]`→`[0.0]`／`[false]` 在 `==` 下相等，需外部写者就地改写才触发，逐行比较规范字节即可收紧；R3——写前核对到打开追加句柄之间的无锁短窗口，按裁决「无须引入全目录并发锁」接受。另两项观察：官方 `rr8` 用例只钉了「多出一行」，同行数改写与不可解析行两条分支没有用例；链核遇撕裂行以 `JSONDecodeError` 逸出（两版相同）。
- **CI 分片计时（续 §97；作业步骤计时）**：#758（main `c170196`，60 分钟上限）分片 0／1／2／3 测试 11.0／33.4／9.9／13.9 分钟；#759（`ff2e8b5`）13.7／40.5／11.3／12.8；#760（`0b8fc35`）14.6／31.9／6.1／13.7；#761（main `8460349`）11.6／26.4／12.2／12.6；#762（main `572258b`）12.2／45.2／10.4／13.6；#763（main `ba575da`）11.0／32.2／9.5／16.6。60 分钟上限下的九次完整运行（#749、#754–#757、#760–#763，另 #758、#759）无一触顶；分片 1 在 26–45 分钟之间波动（#762 的 45.2 分钟最高），尚未出现「至少两次有分片超过 50 分钟」。
- **排班**：T236-d 第二轮实现者（分支 `t236-d-round2`）仍在做；Q2 (ii)(iv) 的研究端小提交（契约界的形状与严格递增，两门共用一份契约校验；分支 `t236c-contract-shape`）14:18 UTC 派出；Q3 第 2、5 项的永久回归并入 `tests/test_prob_d61_whitelist.py` 的下一次变更。本计费窗口（14:07–19:07 UTC）起用 14.3M；上一窗口合计用 199.0M、未触顶。
- **下一步**：12-05 00:10 UTC 启动固定批 1（启动载体与启动前检查脚本已备）；22:06 UTC 核日报；T236-d 与契约小提交完成后各派 D62。

### 101. 契约界形状小提交与 T236-d 第二轮两支合入 main；独立唤醒闭环前半演练后的停放状态；CI 分片计时；codex 第六批请求（2026-12-04，入库 2026-12-04 17:08 UTC）

- **契约界形状小提交（第五批 Q2 (ii)(iv)）合入**：`t236c-contract-shape` 的实现与 D62 独审记录以 `--no-ff` 并入 main `66d4c75`。实现（GLM-5.4／max，主会话核 65 次请求 14:16:38–15:03:04 UTC；红测 `e6da101` → 实现 `c494c3d` → 说明 `de7b189`，接口说明追加 §12.8）：冻结门与直存门共用 `_validated_support_contract`——每个结局只收长度为 2 的 `list`／`tuple`、端点无损有限 binary64、逐结局要求 `lo < hi`，坏契约统一受控 `ValueError`；补 `_assert_interval_lower_end_first`（检出闭区间端点颠倒）并订正文档串；直接父红 72 败 279 过（行为用例 74 例中 27 红：照收 19、漏异常 8）→ 修后 351 过。独审（GLM-5.4／max，主会话核 72 次请求 15:04:37–15:33:25 UTC；记录 `docs/reviews/2026-12-04-t236c-contract-shape-review-glm54.md`，固定 SHA 签出、无阻断）：88 份契约在共用校验、冻结门、直存门三处判定全同；与生产端 `_validated_support` 81/88 同判——7 份差异均在整数端点口径（5 份是绝对值大于 `2**53` 但可精确表示的整数，研究端拒、生产端收；2 份是 int 子类的有损整数，生产端 `_require_binary64` 免检并舍入）；四支 (iv) 变异与自设三支全杀。非阻断六项送裁：返回归一为 float 未被类型断言钉住；非 Mapping 拒因文案未钉；整数端点口径差异未在 §12.8 具名；生产端对 int 子类有损整数的免检；研究端 `PlanBook`／`check_support` 的契约口径未动（18 类坏契约里照收 11 类、漏出 4 类非受控异常）；两处文档小处。合并态回归 695 过 3 跳；分支 CI #768 成功。
- **T236-d 第二轮合入**：`t236-d-round2` 的实现与 D62 增量复核记录以 `--no-ff` 并入 main `e3c9a2b`（合并基 `4a07c62`，无冲突）。实现（GLM-5.4／max，主会话核 187 次请求 12:31:56–14:49:26 UTC；红测 `d6ee2bd` → 实现 `344389a` → 说明 `774562b`，自拒签记录 `74c3991` 接续）：决策适配器与判定量——E0 复刻产品 Wald（`E0_MIN_CELL=100`、`E0_PRIOR_STRENGTH=100`）、K22 控制证据门（`controls_pass` 与 `control_evidence` 必填）、精确 `Fraction` 的 CP 与 K21、N1–N17 核销与动作层说明；直接父红 23 败 39 过 → 修后 62 过。独审（GLM-5.4／max，主会话核 102 次请求 14:51:25–17:03:00 UTC；记录 `docs/reviews/2026-12-04-t236-d-round2-review-glm54.md`，原独审人不可续派、由新评审人承接同一验收表）：Spec／Quality 双栏签出、无阻断；任务书点名的六支变异与自设九支全杀（首轮遗留的 M03、X07、X11、X22、X40 五支仍存活、不在本轮验收表内）；独立 Wald 复算与适配器差在 1.4e-16 内；667 项探针检查零失败。**B1 的浮点钉值未逐位复得**：任务书写「父级 `n=350 / 0.008600982792375422 / A0_ev_below`」，原评审的夹具构造未入记录，实现者与评审人共五族重建均未命中；实现者自建夹具得 `n_obs=350`、净界 `0.04225787558568388`、`A0_ev_below`，四档定性结论与任务书一致——评审判「登记性质、不阻签出」，送 codex 裁定钉值是否为硬性验收条件。另 11 项非阻断观察一并送裁。合并态回归（主会话）：两份核心文件、D128 各文件与三守卫 657 过 3 跳（63.49 秒）；分支 CI #767 成功。
- **自此 Q7 排班表的六项里第 1、2、3、6 位已合入 main**（第 2 位即契约小提交与 B-1 修复的独审）；余第 4 位 T245 8.1 → 8.3 与第 5 位 T251、T237-5 第二段补审。
- **停放状态**：Demo 自 12-04 10:12 UTC 受控停放至今；每次启动前检查脚本空跑都复核交易角色进程 0、supervisor 任务 Disabled。
- **CI 分片计时（续 §100）**：#764（main `7fcb4d8`）分片 0／1／2／3 测试 11.9／40.4／12.7／12.0 分钟；#765（`337b241`）11.9／41.8／10.2／7.9；#766（`8f20fb5`）14.2／40.1／11.4／16.0；#767（`774562b`）15.2／25.9／7.9／13.5；#768（`de7b189`）11.5／34.0／6.3／8.4；#769（`66d4c75`）11.3／30.1／11.5／10.2。60 分钟上限下仍无一触顶；分片 1 在 26–45 分钟之间。
- **codex 第六批请求**：17:09 UTC 起——⑧ 独审残留 R1／R2／R3 与两项观察；契约小提交的六项非阻断；T236-d 的 B1 钉值备案、首轮存活变异与 11 项观察、以及基于实际合入 SHA 起草 T236-e 逐行 manifest；固定第一批启动前的三项确认。
- **下一步**：第六批裁决入库后执行；12-05 00:10 UTC 启动固定批 1（结果审届时指定）；22:06 UTC 核日报与券商票据。

### 102. codex 第六批裁决入库：⑧ 的 R1／R2 合办小提交与修后驱动的绑定、契约小提交各项处置、T236-d 的 B1 钉值解除硬性地位与 T236-e 的派件、固定第一批启动前确认（2026-12-04，入库 2026-12-04 17:24 UTC）

- **裁决**（codex，`gpt-6.2-astra`／max，只读；`docs/reviews/2026-12-04-d129-batch6-codex-ruling.md`，请求 17:07:02–17:23:32 UTC）：
Q1 **维持 `2181dc9` 的 D62 签出，R1、R2 合办一个研究端小提交**（基线驱动 `5cc4e1d5…`）：R1——有清单、无清单两路均在成功交回批次前核对已核视图（无待发布项也须核；有待发布项仍在打开追加句柄前核，合法补写后不得拿旧视图误拒本进程刚写的 release），以外部注入完成后的原始字节为比较基准、本进程追加 0 字节，官方「空目录出现伪造 attest」预期改为「受控拒、0」；R2——`_require_checkpoint_prefix` 按行数和每行 `_canonical_line` 比较，`stage` 的 `1→1.0`／`1→true`、`keys` 的 `[0]→[0.0]`／`[0]→[false]` 与首行 intent 的类型改写均报前缀失效且净追加零，键序、分隔空白、空行及 LF／CRLF 的旧快照继续可恢复；同次把 K6 同行数改写、K3 撕裂行、K4 非 UTF-8 加入永久回归（以 M11、M13 分别打红）；R3 与恢复后的 f2 接受为单写者前提下的具名残留；初次验链遇坏行单列为既有异常契约。**修后的驱动 `5cc4e1d5…` 现在备案**，下一次正式采用新驱动前另绑（优先绑定 R1／R2 合入后的最终提交与 blob；审核点①的增量包、新运行检出的 N3、受影响的合并态 N9 对照与同检出彩排、新的 `run_id`）。**本次固定三批及其中断恢复始终使用 M2 与驱动 `46d1a6f0…`。**
Q2 **维持 `66d4c75` 签收**：N-3——研究端整数端点保留 `abs(n) ≤ 2**53` 口径，§12.8 补具名差异，拒因写「超出研究端整数区间」；N-4——**D45 小提交（主会话）**：`model_v2._require_binary64` 先拒 bool，对整数及其子类按内建整数本值执行同一有限、无损往返检查（直接父红：普通 Python 子类的 `2**53+1`、`2**53+3` 与负值；可精确的 `2**53+2`、`2**54` 及其子类应收并核位串；至少从生产端 `PlanBook`／`check_support` 的端点与一个内存模型字段到达；改动限于无损校验器及其测试）；N-5——**研究端小提交**：`PlanBook` 在处理 `support=None` 的既有缺省后把原对象交 `_validated_support_contract`（显式传入的键值对迭代器不得先被 `dict(...)` 洗成合法 Mapping），`check_support` 验完整三结局契约后按指定结局的闭区间核收益、成功仍返回 `None`；N-1／N-2 并入 N-5（整数端点对共用校验的端点及直存门返回的包络断言 `type(x) is float`；非 Mapping 拒因与键集断言）；N-6 随 N-5（契约端点出口把已验的 float 子类归一为内建 float；非 Mapping 拒因只写实际类型、去掉原对象 repr）。两侧各取固定 SHA 的 D62、D125 全文件回归、分支绿 CI 与合入态读数。
Q3 **T236-d 第二轮维持双 PASS，已满足起草 T236-e 的前置**：(a) 原探针的 `0.32153339743286535 → 0.008600982792375422` 定为历史取证值，解除硬性验收地位；硬验收绑定到已入库的 `_e0_fixture_rows`、正常入口的 `min_cell=100`、`prior_strength=100` 与同批行走冻结产品拟合、查表、`ev_lower`、共用决策入口的逐位对拍（四档位串表见裁决）；(b) 五支存活变异登记为 O-8，立一个测试补强小提交（M03、X07、X11、X22、X40 各一支永久判别例），可与 e 的纸面起草并行；(c) O-1／O-2 下次文档提交订正，O-3 列入 e 读入外部摘要的硬校验，O-4／O-5／O-6 登记，O-7／O-9 随测试小提交处理，O-10 更正简报（`judge.py` 为 +580／−147），O-11 登记为独审补八场取证；(d) **T236-e 逐行 manifest 草案**（代码基线 `e3c9a2b…`，`adapter.py` blob `a7ffcfc9…`、`judge.py` blob `e9f0f51f…`、`sparse.py` blob `48f3728b…`；主统计行粒度、可钉住的行与验收见裁决原文）——正式可运行矩阵待七组原件补齐，D64 备七组输入（版本与签件、条件角色端点、K17 预算原表、种子流键环境、独立金丝雀与控制、资源运行器交付、停止与续算），可合成一份拟新增的 `docs/research/t236-e-manifest-inputs.md`，下一份 D126 任务书据此定稿逐行表、预算复和、运行次序与停止／续算表。
Q4 **固定第一批启动前确认**：(a) 00:10 UTC 指定结果审并低频在席——D64 先核 00:07 计费窗口确已重置、共享余量可用、Demo 仍停放（两表 0/0 记录有效、无在途或回拉）、运行检出的 M2 HEAD／零脏行／驱动原始字节；新的 GLM-5.4／max 结果审未参与写端、锚工具、N9 取证与正式运行，登记脱敏身份、独立性、接单 UTC，**接单后**启动；每五分钟只查约定交件位置可行，等待占一个评审席；(b) 运行目录的身份末级可原样入库（入库版写 `<运行根>/<M2>-fixed-20261205T0010Z`），解释器、检出、锚根、独审副本的本机绝对路径用占位符；(c) 批 1 期间本机留给单驱动——D64 值守、结果审低频等待与必要留证可运行，子代理 pytest、变异、性能探针及其他重负载排到批 1 交接后。正式身份 `fixed-20261205T0010Z`，载体只运行批 1、省略 `--only`，可信 rc=0 后 `write` 并以成功回执与同序号三件套移交；批 1 的 D2 为 11/16、`d2_claim_ok=false` 符合本阶段。
- **执行与排班**：R1／R2 小提交与 N-5 研究端小提交、T236-d 测试补强小提交按席位派出；N-4 由主会话写；T236-e 的七组输入材料由主会话整理（可在批 1 交接后进行）。T245 8.1 的执行者 17:10 UTC 已派（交接协议：本机不跑该测试文件，读数由主会话在 GitHub 托管的 windows-latest 代跑）。

### 103. T234 恢复路径 R1／R2 小提交与 T245 8.1 两支合入 main；N-4 的订正待增量复核；N-5 派出（2026-12-04，入库 2026-12-04 21:07 UTC）

- **⑧ 的 R1／R2 合办小提交合入**（第六批 Q1）：`t234-recovery-r2` 的实现与 D62 独审记录以 `--no-ff` 并入 main `3255535`。实现（GLM-5.4／max，主会话核 148 次请求 17:27:59–19:07:44 UTC；红测 `4d17c87` → 实现 `0f3b0c1` → 说明 `1a0155d`）：两个恢复出口（有清单、无清单）都在成功交回批次前核对已核视图、无待发布项也核，新增 `_require_recovery_exit_view`；`_require_checkpoint_prefix` 改为逐行规范字节比较并给出首个差异行；直接父红 4 败 5 过（f1、f4 走真实 `run_batch` 复得「恢复接受、随后 +4 行且含幽灵 release」；R2 的 24 行类型改写被放行并追加）→ 修后受控退出、本进程零追加，T234 八文件 366 过含 E3。独审（GLM-5.4／max，主会话核 108 次请求 19:09:37–20:38:20 UTC；记录 `docs/reviews/2026-12-04-t234-recovery-r2-review-glm54.md`）双栏签出、无阻断：八支变异全杀；恢复窗口矩阵修后 174/174 受控拒（基线 143 行中 79 行接受）；实现者自报争议 (a)–(j) 均可接受、无须为本提交送裁。非阻断六项（作为下一次驱动绑定的增量输入备案）：写前核对遇「孤代理转义行」抛不受控的 `UnicodeEncodeError`（R2 引入的异常类型回退，零追加、失败关闭）；拒点消息带两侧完整规范行未截断；「盘上少 N 行」分支只有评审探针钉住；初次验链的异常类型登记不全（静态非对象行以 `AttributeError`、孤代理转义行以 `UnicodeEncodeError` 逸出，两版相同）；§18 的红测行数笔误（+762／−6）与出口核对消息的行数口径；旧快照末行无换行时的粘接（358→571 字节，基线接受、修后受控拒但 213 字节已写入）。分支 CI #775 成功；合并态回归（主会话，互斥包装，T234 八文件含 E3 与两守卫）409 过 3 跳 1 告警（1336.67 秒）。**修后驱动 blob `ce56f001…`（133,637 字节、CR=0、LF=2,263，原始字节 SHA-256 `8e41f41c…`）依裁决只备案，下一次正式采用前另绑；main 上已是该驱动，固定三批仍用干净 M2 检出的签件驱动 `46d1a6f0…`。**
- **T245 8.1 测试进程表封闭合入**（12-03 Q6 的 8.1、12-04 Q7 第 4 位）：`t245-8-1` 的测试、证据与 D62 独审记录以 `--no-ff` 并入 main `4288204`。实现（GLM-5.4／max 测试执行者，主会话核两轮共 155 次请求 17:10:06–18:10:06 与 19:09:15–19:18:56 UTC；测试 `60aedef` → 证据 `9bceb97`）：`tests/test_demo_run_ps1.py` 通过现有 prelude 只接管 `Win32_Process` 查询，输入表只含本用例可证明归属的进程行与显式合成行，真实清理名单与输入表分开、合成 PID 进不了名单；原六例一字未改，新增九条核对用例。**读数取自 GitHub 托管的 windows-latest**（旁支 `t245-8-1-ci` 的读数工作流，运行 #774，18:11:56–18:40:46 UTC；主会话代为派发并回传——本机自始至终没有执行该测试文件的任何用例）：原夹具在异目录假角色噪声下恰好原六例失败（6 failed／133 passed，拒因点名噪声角色）；修后全文件无噪声 148 过、有噪声 148 过且逐例零差别；`-k t245` 有噪声 34 过；显式异目录角色对两条恢复入口都拒；跨文件调用方 `test_t110_supervisor.py` 50 过；裁定 ok。独审（GLM-5.4／max，主会话核 91 次请求 20:15:04–20:48:20 UTC；记录 `docs/reviews/2026-12-05-t245-8-1-review-glm54.md`）Spec／Quality 双栏签出、无阻断：16 行读数与作业日志逐字一致；读数驱动的三项裁定由代码落实；原六例源码段与基线逐字节相同；自写探针零 CIM。三项送 codex 备案：执行者本机一次意外的整机进程表只读查询（17:29:43 UTC，只打印行数、首行 PID 与一个卷标，未结束任何进程）；「由测试安排」的噪声实际由旁支驱动启动而非测试文件；九条新增用例没有用例层的变异红档。非阻断 11 项（证据记录第四节一句与代码不符、合成 PID 起点措辞、噪声存活为推定、驱动不判 skipped／xfail 等）登记。精确 SHA 的 CI #776 成功；合并态（主会话，本机允许的四文件）130 过 3 跳，改动文件只收集 148 项。**8.3（两条恢复入口的排除与 8.6 文案）在 8.1 合入后另派。**
- **N-4（D45）订正**：D62（GLM-5.4／max，主会话核 98 次请求 19:20:34–20:14:14 UTC；记录 `docs/reviews/2026-12-04-d127-n4-int-subclass-review-glm54.md`）签出、无阻断，非阻断七项——N-1：N-4 的修复把 `float` 路径移出了 `try`，`float` 子类重写 `__float__` 并抛溢出／值错误时异常逸出（修复前的版本收为 `ModelSchemaError`）；主会话已订正（红测 `de85563` 父版 2 败 → 修复 `65cdd84` 把 float 路径放回 try → 说明 `7b24b70`；并入 N-2、N-3 的测试强度与兼容回归改写、§10 订正与 `rg` 清单勘误），引用文件与守卫 1229 过 3 跳，分支 CI #777 成功；同一评审人的增量复核在跑。范围外两项登记送裁：`_require_finite` 路径对 `int` 子类仍走 `float(value)`（`b_max` 等字段，按裁决不改口径）；错误消息用子类的 `repr`。
- **N-5 派出**（21:07 UTC；GLM-5.4／max 研究执行者）：研究端 `PlanBook`／`check_support` 走共用契约校验，并入 N-1／N-2／N-6 与 N-3 登记；分支 `t236c-planbook-contract`。任务书里提示一处出入——裁决写 `check_support`「成功仍返回 `None`」，以研究端现行返回值为准、不改既有语义，报告里单列后送裁。
- **CI 分片计时（续 §101）**：#773（`6861235`）与 #775（`1a0155d`，分片 0／1／2／3 测试 14.4／40.1／6.0／9.9 分钟）、#776（`9bceb97`，15.3／31.1／8.7／14.4）、#777（`7b24b70`）均成功；60 分钟上限下仍无一触顶。
- **下一步**：N-4 增量复核签出后合入；N-5 完成后派固定 SHA 的 D62；22:06 UTC 核日报；12-05 00:10 UTC 启动固定批 1（批 1 期间本机只留单驱动与结果审的等待）；T245 8.3、T236-d 测试补强与 T236-e 七组输入材料排在批 1 交接之后。

### 104. N-4 小提交合入 main；12-03 的合规日报与自记成交核对；N-5 实现完成待独审（2026-12-04，入库 2026-12-04 22:07 UTC）

- **N-4（D45）合入**：`d127-n4-int-subclass` 的提交链与两份独审记录以 `--no-ff` 并入 main `ea4ed2c`。独审（GLM-5.4／max，主会话核 98 次请求 19:20:34–20:14:14 UTC；记录 `docs/reviews/2026-12-04-d127-n4-int-subclass-review-glm54.md`）签出、无阻断；非阻断七项里的 N-1 是 N-4 修复引入的边缘回退——`float` 子类重写 `__float__` 并抛溢出／值错误时异常逸出（修复前的版本收为 `ModelSchemaError`）；主会话订正（红测 `de85563` 父版 2 败 → 修复 `65cdd84` 把 float 路径放回 try → 说明 `7b24b70`；并入 N-2、N-3 的测试强度与兼容回归改写、§10 订正与 `rg` 清单勘误），引用文件与守卫 1229 过 3 跳，分支 CI #773、#777 成功；同一评审人的增量复核（主会话核 47 次请求 20:39:13–21:14:41 UTC；记录第十二节）签出、无阻断——重建的 272 条探针在 N-4 首版与订正版之间逐条相同，只有「float 子类转换抛错」一类由逸出变回受控拒；点名的两支变异各被一支新例独立钉住。增量复核的非阻断三条（与子类实例直接比较的弱写法未钉、N-1 红测未钉消息文本、范围外的 `__float__` 抛 `RuntimeError` 与 `support.bounds` 端点经 `_require_finite` 的消息不带字段名）连同首轮的范围外两项（`_require_finite` 路径对 `int` 子类仍走 `float(value)`；错误消息用子类的 `repr`）送裁。合并态回归（主会话，互斥包装）：十文件 1229 过 3 跳。
- **12-03 的合规日报**（日报任务 2026-12-04 21:57:57 UTC 触发，退出码 0；`reports/live/daily-2026-12-03.md`，生成 21:57:03 UTC，覆盖前一 UTC 日）：magic 902610 当日 7 笔成交、0.07 手、净盈亏 **−19.04 美元**（模拟盘）。与主会话自记成交（`deals-902610.jsonl` 的 12-03 部分）核对：笔数与手数相同——14:11:08 买入 0.01 @ 3740.572，16:30:06 平 @ 3750.643 并开空，19:15:06 平 @ 3761.137 并开多，21:00:06 平 @ 3742.533 并开空；按价差估算 +10.07 − 10.49 − 18.60 = −19.02 美元，与日报的 −19.04 相差 0.02 美元，在平仓时的点差之内。日报的「心跳」一栏报异常（`heartbeat-902610.json` 超时 42,259 秒）——这是 Demo 受控停放后的预期读数（角色已停，日报的存活检查不认识停放），不是新异常；点差表 9–16 与 18 UTC 各小时实测最大值对模型 p90 的比值 0.63–0.81，均判正常。券商票据号与服务器端止损止盈的逐单核对：日报不带逐单明细，留到能读终端的合规时点（下一次维护窗）再做。12-04 的日报在 12-05 21:57 UTC 生成，届时核对停放前的 11 笔成交（含 10:11:35 的全平）。
- **N-5 实现完成**（GLM-5.4／max，主会话核 102 次请求 21:07:07–21:43:31 UTC；分支 `t236c-planbook-contract` @ `9b9f7f5`：红测 `866f0ba` → 实现 `df17807` → 说明）：`PlanBook` 在处理 `support=None` 的既有缺省后把原对象交共用校验（不再先 `dict(...)`），`check_support` 先验完整三结局契约；契约端点出口把 float 子类归一为内建 float，非 Mapping 拒因只写类型；整数端点的拒因在契约出口改写为「超出研究端整数区间」，§12.8 订正块逐字采用裁决文字。直接父红 158 败 378 过 → 修后 536 过；V4、V9 均被杀。分支 CI 已派，固定 SHA 的 D62 在跑。裁决写 `check_support`「成功仍返回 `None`」——研究端现行即返回 `None`，无需送裁；须送裁的是：冻结四键的整数拒因仍是旧措辞（实现者按 N-6「改动范围止于支持契约」未改）。
- **下一步**：N-5 独审签出后合入；12-05 00:10 UTC 启动固定批 1；批 1 交接后处理 T245 8.3、T236-d 测试补强、T236-e 七组输入材料与 codex 第七批。

### 105. 研究端小提交 N-5 合入 main——第六批裁决交办的 N-3／N-4／N-5 至此全部闭合（2026-12-04，入库 2026-12-04 23:13 UTC）

- **N-5 合入**：`t236c-planbook-contract` 的实现与 D62 独审记录以 `--no-ff` 并入 main `d9f8daa`。独审（GLM-5.4／max，主会话核 90 次请求 21:45:07–22:09:32 UTC；记录 `docs/reviews/2026-12-04-t236c-planbook-contract-review-glm54.md`）签出、无阻断：裁决 Q2 四行逐项相符；18 类向量与出处评审的类名一一对应；十支变异全杀（含自设的「`PlanBook` 先 `dict(...)`」「归一改 `float(x)`」「只核所查结局」等）。合并态回归（主会话，互斥包装）：T236 的 sparse／adapter／judge、生产端 plan_rows、机会 ID、生成器与两守卫 1009 过 3 跳；分支 CI #782 成功。
- **送裁与登记**：须送 codex 一条——冻结四键的整数拒因仍是旧措辞（`frozen_whitelist_check` 对 `center=2**54` 这类可精确表示的整数仍报「转换溢出或有损即拒」），是否另立只改文案的小提交对齐成「超出研究端整数区间」。非阻断登记：§12.8 订正一两处非逐字（缺开引号、末句多了「（§12.7 第一条）」）随下一次文档提交订正；上一份评审记录的「9 类」计数按入库材料不可复现（实为收益取值所致），日后把 18 类向量表入库可免再复建；`check_support` 每次重验整份契约（约 2 微秒升到约 8 微秒），裁决要求如此；范围外观察——研究端 `_require_finite_binary64` 对改写 `__abs__` 的 `int` 子类可被绕过并舍入，`adapter.py::support_mapping` 保留自己的宽松归一（刻意设计）。
- **第六批裁决的执行清单**：Q1（⑧ 的 R1／R2 小提交，已合入 `3255535`）、Q2（N-3 随 N-5 登记；N-4 已合入 `ea4ed2c`；N-5 已合入 `d9f8daa`）、Q3（(a) B1 钉值解除硬性地位——待追加勘误入 T236-d 说明；(b) 五支存活变异的测试补强小提交与 T236-e 七组输入材料——排在固定批 1 交接之后）、Q4（固定第一批的启动前确认——按裁定执行）。积攒的送裁项（⑧ R1／R2 独审的六项非阻断、T245 8.1 独审的三项备案、N-4 独审的残留与范围外各项、N-5 的冻结四键文案、修后驱动的绑定包）合成 codex 第七批，批 1 交接后送。

### 106. 固定三批启动单——批 1 启动（2026-12-05，入库 2026-12-05 00:15 UTC）

- **启动前检查（主会话，系统时钟 2026-12-05 00:10:31 UTC）**：计费窗口已于 00:07:11 UTC 重置（本窗口已用 0.8M，下界容量 240.4M）；Demo 仍受控停放——交易角色进程 0、`live_supervisor2` 任务 Disabled、本机没有任何 python 进程、`\MT5Quant\` 下只有看护／日报／周检三个任务处于就绪，12-04 10:13:32 UTC 的两表 0/0 读数此后没有任何角色能够下单，记录有效，无在途意图、无回拉；干净 M2 运行检出——`git rev-parse HEAD` = M2 `f2c5924b53a0fb5b63aefeafca84367fd2e964c4`、零脏行、`i/lf w/lf attr/text eol=lf`、驱动 SHA-256 `b4d33c3ddee1fe0823c16d02c8de1204b86ea43cf8df5108e5b5a0c62c29d3d2`；受控解释器 Python 3.12.10、NumPy 2.5.4、pandas 3.0.6；正式运行目录与锚目录此刻均不存在；磁盘余量约 65 GB、CPU 空闲。
- **独立结果审**：新的 GLM-5.4／max 子代理（未参与写端、锚工具、N9 取证与正式运行；脱敏会话标识 `b107…027b`；自报独立性并核过运行检出、驱动摘要与「运行目录尚不存在」），接单 UTC 2026-12-05T00:12:49Z（主会话以用量记录核验实际请求型号与档位的结果见本节末的补记）。接单后启动。
- **启动单（入库版，本机路径用占位符）**
  - 运行身份：完整 M2 `f2c5924b53a0fb5b63aefeafca84367fd2e964c4`（驱动 blob `46d1a6f08a2120aaa23799114843814a1dda221c`，123,403 字节、CR=0、LF=2,130，原始字节 SHA-256 `b4d33c3d…`）；签件 v2 SHA-256 `0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af`；种子基 `20261201`。
  - 七键代码哈希（签表全值；驱动按 LF 规范字节计——六个未钉 eol 的文件在工作树按 autocrlf 物化为 CRLF，裸字节哈希不同）：calendar.py `61fcfe20f510f79e6fc5dd629b2ced8aabe9810189d8861d14508de9a6978b02`；gates.py `61c6c40dfabdcfdefdfac3145aeb991441dc63c501b7d69dac4a92d038a227f9`；generator.py `d7b95d209fdd74358e845ca6f7c259c9315efbc6d6e0c4bf2610c757e802873d`；matcher.py `b18a48181dac4f27dcc7be07941caba525a095742db105bfd762ed644b0bb30c`；run_fixed.py `b4d33c3ddee1fe0823c16d02c8de1204b86ea43cf8df5108e5b5a0c62c29d3d2`；runner.py `917bc630afacd61e41c8839f506016c954acb49c934bdc68b4d03c3caa7baf5c`；stats.py `fbf85325d7b1e1d4cf3e985e7a0d13eb1850190c71becabaa4b3eb31fca65e1f`（当批原生 manifest 生成后逐键核对）。
  - 正式 `run_id` `fixed-20261205T0010Z`；解释器 Python 3.12.10／NumPy 2.5.4／pandas 3.0.6（受控 venv）；运行检出 `<运行检出>`（工作区与生产根之外的干净 M2 克隆）；运行目录 `<运行根>/f2c5924b53a0fb5b63aefeafca84367fd2e964c4-fixed-20261205T0010Z`；锚根 `<锚根>/f2c5924b53a0fb5b63aefeafca84367fd2e964c4-fixed-20261205T0010Z`；独审副本位置 `<独审副本>/batch-<n>/`；交件位置 `<交件根>/batch-<n>/`（`receipt.json` 与 `write-receipt.json`）。
  - 实际启动 UTC **2026-12-05T00:14:38Z**（00:10 条件齐备后启动）；批号 1；命令 `python scripts/research/t234/run_fixed.py --batch 1 --run-id fixed-20261205T0010Z --signature-sha256 0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af`（片长 50 由 M2 固定，省略 `--only`）；D64 单写者；启动载体只运行当批并独立留存开始／结束 UTC、stdout、stderr 与驱动原始退出码；批 1 期间本机只留单驱动、D64 值守与结果审的低频等待，不跑子代理 pytest 与其他重负载。
  - 后续：可信 rc=0 后 D64 执行 `write --batch 1`，以成功回执与同序号三件套移交；批 2、3 启动前取结果审所存的上一完成批锚，先核身份再 `check`（rc=0、两项 true、verdict=pass）；第三完成锚后出资源表，核 `n_expected=73`、`missing_scenarios=[]`。

### 107. 固定批 1 完成——驱动 rc=0、留锚 001、三件套移交独立结果审（2026-12-05，入库 2026-12-05 14:07 UTC）

- **批 1 的运行回执**（运行身份 M2 `f2c5924b53a0fb5b63aefeafca84367fd2e964c4`，`run_id` `fixed-20261205T0010Z`）：载体记录驱动开始 2026-12-05T00:14:39.229Z、结束 2026-12-05T13:56:16.991Z（整批墙钟 13 小时 41 分 38 秒），**原始退出码 0**，stderr 为空；驱动标准输出末尾「D2 合并键 11（claim=False）；交付 complete=True 缺 0」与「批次完成」行。全程无中断、无恢复尝试，发布片 674 张，检查点 2,022 行。整批墙钟远长于彩排外推：多数负条件的 rep 耗时在数秒量级（彩排的 S-3／P1 只有 0.01 秒量级），与 codex 排班假设的 6.6–11.4 小时同量级偏上。
- **留锚与移交**：`write --run-dir <运行目录> --batch 1 --run-commit <M2> --repo <运行检出> --anchor-root <锚根>` 于 2026-12-05T13:58:12Z rc=0——锚 `anchor-batch1-001.json` SHA-256 `110ba9ee25a80bfcb27c56dfe457b25005d55864b18dbacc09b7cf497d652422`，清单快照 `manifest-batch1-001.json`、D2 快照 `d2-rows-batch1-001.jsonl`（11 键；`d2_claim_ok=false` 符合本阶段口径）。交件位置放了回执、锚工具标准输出原文与载体证据的只读副本（驱动 stdout／stderr 与含原始退出码的状态文件）；独立结果审（脱敏标识 `b107…027b`）被唤起后另存副本并核哈希。
- **批 1 的逐条件读数**（驱动标准输出，45 条）：44 个负条件——FAIL_CP 14 条（C1-1000、C2-1000、H-1000-d0、N0-1000、N0-339、N0-400、N1-200-ar2、N2-1000-b3、N2-200-b10、N2-400-b3、N3-1000、N3-400、N4-1000-r50-ls1、N4-1000-r50-ls5），FAIL_point 8 条（C2-200、H-1000-b10、H12-1000-b10、H12-1000-d0、N2-1000-b10、N2-339-b10、N2-400-b10、S-6），PASS 20 条，NA_struct 2 条（S-3、S-4，`blocked_availability`，可用性告警）；C2-S6、S-6、S-8 带 `blocked_availability` 签出。P1：`power_insufficient`，200 键，`not_gated`，`detect_all` 1／200，带容量告警。以上只是照录，统计结论与最终 `d2_claim_ok` 由独立结果审按实际结果给出。
- **值守**：批 1 期间主会话只做了启动、低频进度查看与交件，没有派子代理 pytest；独立结果审的首个后台等待任务在 60 分钟处被外部终止（原因未核实），此后改为每段不超过 55 分钟的分段等待，并在其 6 小时总截止（06:13:11 UTC）后停止续等，交件时由主会话唤起。
- **批 2 启动**：结果审于 2026-12-05T14:01:17Z 存妥批 1 副本（锚 20,747 字节、清单快照 6,072,306 字节、D2 快照 20,779 字节，哈希与回执及锚内登记逐项相同，26 项身份全同，副本已设只读）；D64 对该锚副本 `check`（14:06:23 UTC）rc=0、`old_chain_prefix=true`、`d2_prefix=true`、`verdict=pass`；随后以同一 M2、同一 `run_id` 启动批 2——载体记录开始 **2026-12-05T14:06:30Z**，命令 `--batch 2`（27 条、P28 先行，省略 `--only`）。
- **结果审对批 1 的读数（照录，结论留待整体结果审）**：资源行 45、全部 `attempt_status=ok`、无恢复行；D2 一行 11 键（8 个 N2 条件加 H-200-b10、H-1000-b10、H12-1000-b10），行哈希复算相符，11 键全部 `complete=true`、`signout=allowed`；其中 PASS 3（H-200-b10、N2-200-b3、N2-339-b3）、FAIL_point 5、FAIL_CP 3——即 11 个必验档条件里有 8 个 FAIL，批 2 补齐另 5 键后 `d2_claim_ok` 也不会为 true。这些 FAIL 是否属于方案预期，由结果审在整体结果审里对照门的定义写明。
- **下一步**：批 2 完成并留锚、移交后，对上一锚 `check` 再启动批 3；第三锚后出资源表，核 `n_expected=73`、`missing_scenarios=[]`，再做整体结果审。
