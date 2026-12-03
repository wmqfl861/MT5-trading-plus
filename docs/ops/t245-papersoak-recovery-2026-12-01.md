# T245 实现说明：PaperSoak 的受支持恢复路径——"角色已死、原目录仍有旧登记"（2026-12-01，date -u）

> **勘误指针（2026-12-03）**　现行口径见运维手册 `docs/ops/demo-runbook.md` §6.8 的「2026-12-03 勘误，适用于 `adf87c8`」（GLM-5.4／max 定点补审 `docs/reviews/2026-12-03-t245-supplement-review-glm54.md` 的 8.2–8.6；codex 追加裁决 `docs/reviews/2026-12-03-d130-followup-codex-ruling.md`）。本说明里的核法与 T245-b 九条测试表是 T245-a 旧口径，完整表格随后补齐；原文保留。

- **任务**：D118 路径（生产事故后的修复）。规格：codex 裁决 `docs/reviews/2026-12-01-papersoak-restart-codex-ruling.md`（选 (3)：不移走任何文件、不绕过检查，按 D118 补一条能处理旧登记的受支持恢复路径）。改动只有 `scripts/demo_run.ps1` 与 `tests/test_demo_run_ps1.py`；`src/mt5live`、`src/mt5gw`、`scripts/live_runner.py`、`scripts/risk_process.py`、`scripts/live_reconcile.py`、`scripts/demo_check.py`、`config/` 一律未动。
- **事故**（2026-12-01 UTC）：PaperSoak（独立部署树 `deploy-paper`、独立数据目录 `data-paper`、无 supervisor）11:44 起跑；20:01:44–49 三个角色进程被外部结束。`data-paper\live` 留下：`instances.json` 三条旧登记（`pid` 2636/11328/19144、`mode=PaperSoak`、`deployment_sha=""`——没有验证身份）、`run-manifest.json`、`pause-902610.json`（运行期状态文件，每拍重写）、`runner-902610.lock`、`paper\state-902610.json`（0.01 手多单、余额 10013.795、净值 10019.95）。20:24 经原载体重启在 3.5 秒内被拒：`demo_run.ps1` 没带 `-DeploymentSha` 时登记里有任何条目就拒（`verified-tree-required: legacy entries cannot authorize stop/replacement; retain registry and migrate verified identity`），而 PaperSoak 拒收 `-DeploymentSha`——这条路此前从未被走过。

## 设计

登记非空且不带 `-DeploymentSha` 时，PaperSoak 只有两条受支持的出路，其余一律拒绝（fail-closed，不自动收编）：

1. **验证身份恢复（不需要开关）**——本版起的登记（见下）角色死亡后再以同一部署树、同一数据目录、同一模式启动：逐条核 `verified_identity` 与本次一致 + 整棵树确证不在 → 整份 `instances.json` 原样归档 → 走 T225 的全新启动路径（残留控制文件核对照旧生效）→ 全新拉起全部角色。输出 `[OK] 恢复启动（T245）`。
2. **旧登记显式收编**——`-AdoptDeadRegistry "<原因>"`（只接受 `-Mode PaperSoak`、与 `-Stop`/`-DeploymentSha` 互斥、原因必带）。逐条核 `mode/data_dir/deployment_dir` 与本次一致、runner 的 magic 在本次配置里、整棵树确证不在；全部通过才归档（输出 `[OK] 收编完成（T245）`），然后同上全新启动。缺省不开：不带开关时旧登记仍按现状以同一行 `verified-tree-required: legacy entries …` 拒绝（事故预检捕获的那一行，逐字节保留）。

**Demo 不开放收编（选择"拒绝"而不是"无效忽略"）**：Demo 有更强的受支持恢复路径（`-DeploymentSha` + supervisor 的整树核验，T110/T226）；给 Demo 放开收编等于提供一条绕过最强身份核对的路径。所以 Demo + 开关 = 明确拒绝、退出 1、零角色。带 `-DeploymentSha` 的 Demo 路径行为逐字节不变（登记条目、预检、启动、证据留存都没有新增字段或分支）。

**整棵树确证不在的核法**（只读，不结束任何进程；`Get-TreeAbsentIssues`）：supervisor 的 inspect（`live_supervisor.py` 的 `verify_deployment` → `_registered_trees` → `verified_tree`）强依赖完整 `--sha`、detached/干净部署与 Demo 模式登记，PaperSoak 用不了；按裁决抽它可复用的"缺席"那一半口径（`_require_launcher_gone` 的意图）：登记 `pid` 不在进程表里，**且**进程表里没有命令行同时含登记的 `data_dir` 与该角色脚本（`live_runner.py`/`risk_process.py`/`live_reconcile.py`）的进程——启动器死了但 worker 幸存、或登记 pid 被复用的情形都能抓到；`conhost` 之类的系统叶子的命令行不含这两样，天然不匹配。进程表读不出来 = 核对不了 = 拒绝（fail-closed）。命令行子串比较大小写不敏感、正反斜杠归一（Windows 路径的两种拼写）。

**收编的附加条件**：runner 的 magic 必须在本次配置里——收编后不会有人拉起配置之外的角色，归档它的登记等于孤儿化那个策略，先拒绝。`mode` 冲突仍由既有的 mode conflict 一节先拒（保持既有输出）。

**残留控制文件先核，归档后置**：全部条目核对通过后、归档**之前**，先按 T225 的全新启动口径扫一遍残留控制文件（`Get-FreshStartResidue`，登记参数传空——收编本来就是要把这份登记退役）；有残留就不归档、不启动，`×` 行逐条点名。这样被拒的收编零副作用（登记原样、没有归档副本）。归档之后进入 T225 段时再核一遍是同一把尺（两次之间没有任何东西写进 live）。执行日志有未决项不影响收编：那决定执行器启动后的恢复动作，不决定控制文件的归属；执行日志整个读不出来仍按 T225 拒绝（收编不绕过）。

## 验证身份的定义

```
verified_identity = { tree_head, deployment_dir, data_dir, mode }
  tree_head      部署树 HEAD，脚本自己 git -C <部署树> rev-parse HEAD 取（40 位十六进制；取不到拒绝启动——
                 没有身份的登记死亡后就没有恢复路径，fail-closed）
  deployment_dir 部署树（脚本所在仓库根）
  data_dir       数据根（<DataDir> 解析后的绝对路径）
  mode           "PaperSoak"
```

PaperSoak 不能用 `-DeploymentSha` 的"固定部署"核对（那要求 Demo + 完整固定 SHA + detached + 干净），把树 HEAD 作为身份记进登记。写进每条新登记的 `verified_identity` 块；**不改现有 `deployment_sha` 字段语义**（保持 `""`）。换候选（HEAD 变了）之后，旧一代登记与本次身份对不上 → 拒绝（`verified-identity mismatch`，点名每条的 tree_head），要换代重跑就走显式收编。

## 归档格式

归档动作发生在 `instances.lock` 独占内、任何角色启动之前：

```
<live>\evidence\instances\
  retired-<utc>.json          instances.json 的原字节（逐字节相同，不删不改）
  retired-<utc>.sha256        一行 "<sha256>  retired-<utc>.json"（sha256sum 口径，便于手工核验）
  retired-<utc>.reason.json   {"utc","mode","reason","tree_head","data_dir","deployment_dir",
                              "entries","sha256","archived_from"}
                              reason：显式收编是 "operator adoption: <操作者给的原因>"；
                                      验证身份恢复是 "verified-identity recovery: registered tree
                                      verified absent as a whole (T245)"
```

`<utc>` 是 `yyyyMMdd-HHmmss-fff`（UTC）。**目标已存在 → 拒绝**（绝不覆盖归档，`× 归档目标已存在`）；写失败 → 拒绝启动并点名（可能留下的半截文件由维护流程核对处置，脚本不回滚、不静默删除）。归档后磁盘上的 `instances.json` 原样保留（内容还是旧的），直到第一个新角色注册时被原子替换——任何时刻读它要么是完整的旧内容、要么是完整的新内容（T226 机制照旧）。

## 与 T225 / T226 的关系

- **T225（全新启动前机器验空）**：收编/恢复归档之后走 T225 的全新启动路径——登记视为已退役（传空），执行日志的未决项照判；**残留控制文件核对照旧生效**，并且在归档之前就先核（见上）。运行期文件的归类结论：
  - `pause.json` / `pause-<magic>.json`：T225 清单里的**残留控制文件**（它会挡新开仓、风控按 `pause-*.json` 通配读它）。角色死后它是孤儿——树已确证不在、不会再被任何角色更新，但**脚本不代删**：由维护流程显式归档或移除、处置写进运维日志之后重新收编（重试时登记未归档过，会再完整核对一遍，安全）。本案现场恰好有 `pause-902610.json`，所以本案的恢复在收编之前多一步人工处置，这是裁决"控制文件归属不清时停下"的要求，不是缺陷。
  - `runner-<magic>.lock`（含 risk/reconcile 同类的 `<role>.lock`）：`mt5live.fileio`/`mt5live.runner` 的内核互斥锁残壳（`scripts/live_runner.py` 的 `runner-<magic>.lock`）。进程死后句柄释放、锁自动失效，新角色按同一文件重新持锁；T225 的残留清单不含它，**不算残留**，不拦收编也不拦全新启动。
- **T226（最终核对/部分启动失败/原子替换）**：收编恢复的启动照走 T222 逐个核对 → T226 最终核对 → 唯一完成时刻 → 原子写运行窗；启动阶段的失败处置不变（不停进程、killSwitch、撤运行窗记录）。运行窗这次启动的 `kind` 是 **`restart`**：`scripts/demo_check.py` 的 `manifest.run` 校验只认 `start|restart`，新造 kind 会破坏验收检查；语义上收编续的是同一份运行窗与纸面状态（重启不清窗），"本次启动延续了已存在的运行代"与既有 restart 语义一致，故复用而不新增。与旧 mechanical 定义（"有被跳过的存活实例"）的差异写在代码注释与本文件里。
- **T180（锚点证据留存）**：仍是 Demo 专属；PaperSoak 的归档件就是它自己的证据（sha256 打印在启动输出里，照录部署记录）。

## 首轮断言清单（收编/恢复启动之后、登记 `T0` 之前）

抄裁决第 3 步，逐项留证据（PaperSoak 的证据在 `data-paper\live\` 的心跳、纸面状态、决策/订单日志与启动输出里）：

1. **三个角色各一份健康证据，指向同一纸面实例**：`heartbeat-902610.json`、`heartbeat-risk.json`、`heartbeat-reconcile.json` 都来自本次启动（ts 不早于本次登记的 `started_utc`，写心跳的 pid 在本次登记的进程树里），且读写的都是 `data-paper\live\paper\` 下同一个 `state-902610.json`。
2. **首个新策略委托之前的状态载入证据**：
   - `902610` 对应**同一笔 0.01 手多单**（原仓载入先于任何新事件：若首个有效事件触发正常平仓，须能先看到原仓载入，再看到对应事件）；
   - 可持久化的仓位标识（票号）与开仓成本与断点一致；
   - 余额从 **10013.795** 衔接；
   - 恢复后按新报价重估的净值与断点净值 **10019.95** 的差额可解释（浮动盈亏随报价的变化）；
   - 原未决订单逐笔衔接；终态订单与已记成交不重放。
3. **首轮对账**：`reconcile_clean=true` 的那一轮对恢复后的仓位、订单、成交、资金核对通过。
4. **首轮风控**：`risk_cycle_ok=true` 的那一轮按恢复后的实际敞口及有效控制状态完成检查。
5. **停止条件**（出现即停，按裁决第 4 步）：身份或目录冲突、纸面路由异常、原仓缺失、重复委托或成交、资金差异无法解释、保护状态被无依据清除。
6. **`T0` 的取法**：三个角色同时健康、且本轮风控与对账均已通过的**最早可核实 UTC 时刻**；不回填到任务触发时间。健康、风控或对账未通过不登记 `T0`；按裁决第 4 步，新候选的实际换日从 `T0` 之后的第一个实际换日起算，须连续覆盖一个完整交易日。

## 测试（`tests/test_demo_run_ps1.py` 的 T245 节）

假网关 + 假角色夹具，不连终端、不跑生产路径；每条标注父提交（`2454d0d`）上红/绿：

| 用例 | 父提交 | 覆盖 |
| --- | --- | --- |
| `test_t245_adopt_retires_a_dead_legacy_registry_and_starts_verified` | 红 | 本案条件主案：显式收编成功、原样归档、验证身份、纸面状态字节不变、运行窗 restart、lock 不拦 |
| `test_t245_adopt_refuses_a_registered_pid_that_is_still_alive` | 红 | 登记 pid 仍活着 → 拒绝 |
| `test_t245_adopt_refuses_a_live_process_matching_the_data_dir_and_role_script` | 红 | 命令行含 data_dir+角色脚本的幸存进程 → 拒绝 |
| `test_t245_adopt_refuses_a_foreign_registry`（data_dir/deployment_dir/mode 三参数化） | 红 | 外来登记 → 拒绝（mode 走既有 mode conflict） |
| `test_t245_adopt_refuses_a_corrupt_registry` | 红 | instances.json 损坏 → 收编不绕过 fail-closed |
| `test_t245_adopt_refuses_when_the_archive_target_already_exists` | 红 | 归档目标已存在 → 拒绝（钉住 Get-Date 得到确定文件名） |
| `test_t245_without_the_switch_a_dead_legacy_registry_is_still_refused` | 绿（钉既有行为） | 不带开关 → 同一行 verified-tree-required 拒绝，不自动收编 |
| `test_t245_a_verified_identity_generation_recovers_without_the_switch` | 红 | 今后的运行：验证身份一致 + 树确证不在 → 免开关恢复 |
| `test_t245_verified_identity_refuses_then_the_switch_migrates`（tree-alive / stale-head） | 红 | 树活着拒绝；换代身份不符拒绝；显式收编迁移 |
| `test_t245_precheck_with_the_switch_reports_without_archiving` | 红 | -PrecheckOnly 预演：核对照做、不归档不启动 |
| `test_t245_adopt_refuses_an_orphaned_pause_file_and_says_the_disposal_rule` | 红 | pause-<magic>.json 是残留、不代删、处置规则可读 |
| `test_t245_adopt_switch_validation` | 红 | Demo 拒收、空原因拒收、与 -Stop 互斥 |
| `test_t245_static_pins_for_the_recovery_path` | 红 | 位置/边界静态钉（旧拒因逐字节保留、Demo 登记不变、收编在锁内 T225 之前、kind=restart） |

## 执行记录（2026-12-02 UTC；时刻取自系统时钟与各文件内时间戳）

按 codex 设计裁决（`docs/reviews/2026-12-01-t245-design-codex-ruling.md`）②–⑥ 与六项代决 §4 执行。候选 = main **`adf87c89df81bd1da646a5148afa4a8548ddbbe6`**（T245 合入 `c6ce181` + 评审记录；CI #628 绿）。

1. **锁定恢复输入（01:10:20 UTC，正式执行前 01:24:46 UTC 复核）**。`deploy-paper`（独立克隆、detached）`git fetch origin main` 后 FETCH_HEAD = origin/main = `adf87c8…`，检出后 HEAD 相等、`status --porcelain` 0 行；T224 风控 blob `dc717292f3bbbd3ee04bed3ff0e6221e39215ab2`（文件 sha256 `e8db707b…`）；与旧候选 `4a270f5` 相比，运行路径（`config/`、`src/mt5live`、`src/mt5gw`、`live_runner.py`、`live_reconcile.py`、`risk_process.py`、`demo_check.py`、`scripts/ops`）逐字节相同，唯一差异是 `scripts/demo_run.ps1`（即 T245）；配置目录只有 `DEMO-MA-XAUUSD-M15.toml`（magic 902610）。原 `data-paper\live`：`instances.json` 6,199 字节 sha256 `2169833d…` = 事故归档；三条旧登记（启动器 PID 2636/11328/19144，`mode=PaperSoak`，无 `verified_identity`，`deployment_sha=""`）与心跳里的解释器 PID 12592/21360/9384 全部不在进程表；命令行含 `data-paper`/`deploy-paper` 的进程 0 个；runner 走 `--paper`，risk 与 reconcile 的 `--paper-state` 都指向同一 `data-paper\live\paper`；无 `halt.json`、`killSwitch`、`flatten.json`、`pause.json`、`reconcile-block-*`、`commands\`。
2. **预演 #1——预期拒绝（载体任务 `\MT5Quant\paper-adopt-precheck`，一次性时间触发、Interactive + Highest，Task Scheduler 01:15:30.793 UTC 启动）**。输出：全部预检 OK（含 risk-config-identity、PaperSoak 验证身份 `tree_head=adf87c8…`），随后 `× 残留控制文件（收编恢复按 T225 全新启动口径核对）：pause-902610.json` 与 `× 收编被拒绝：……登记一条都没归档、一个角色都没启动`；真实退出码 1（任务末次结果 1）。零副作用：`instances.json`/`run-manifest.json`/`pause-902610.json`/纸面状态哈希均未变，`evidence\instances` 不存在，零角色。任务导出（`paper-adopt-precheck-1.xml`）后注销。
3. **核源归档 `pause-902610.json`（01:19:09–01:19:11 UTC）**。来源核验：代码路径 `scripts/live_reconcile.py::run_once` 每轮对无差分的 magic 调 `src/mt5live/reconcile.py::write_pause(paused=False, reason=None)`，写出的字段恰为 `magic, paused, reason, ts, diffs, owner`（`owner="reconcile"`）；文件内容 `magic` 整数 902610、`paused` 布尔 false、`reason` null、`diffs` 空、`ts` `2026-12-01T20:01:33.335292+00:00`；对账日志末行 `· 2026-12-01 20:01:33 UTC 对账一致（1 个持仓）`，对账心跳 `ts` 20:01:33.344、`reconcile_clean=true`、pid 9384，节拍 30 秒（19:58:33 … 20:01:33），风关心跳 20:01:39、运行器心跳 20:01:43.5，中止时窗 20:01:44–49——时间对齐；字节自事故以来未变（sha256 `c4f1f7d3…` 与事故归档副本及 MANIFEST 一致）；写者已退出；现场无其他保护来源。处置：复制到 `<生产根>\archive\incident-20261201-2001-recovery-20261202-011253\controls\pause-902610.json` → 归档后 sha256 相同、148 字节 → 移除活动路径副本；`pause-902610.json.lock`、`runner-902610.lock` 原位保留；处置记录 `pause-902610.disposal.json`（原路径、目标、字节数、移出前/归档后 sha256、文件内 UTC、处置 UTC、操作者、依据、对应事故清单）。
4. **预演 #2——通过（01:20:45.676 UTC 启动）**。`[i] 收编预检（T245）：逐条核对已通过、归档未执行……本次预检没有归档、没有启动任何进程`、`[OK] 收编预检（T245/T225）：……没有残留的控制文件`、`-PrecheckOnly：检查完成，不启动任何进程`；退出码 0。零副作用：旧登记哈希 `2169833d…` 未变、无 `retired-*`。任务导出（`…-2.xml`）后注销。两次预演与正式调用使用**同一串**原因。
5. **限时进程审计窗（六项代决 §1；01:23:56.204 UTC 开启）**。原值先存：进程创建/进程终止审计均 "No Auditing"；注册表值 `ProcessCreationIncludeCmdLine_Enabled` 不存在；Security 日志上限 20 MiB（20,971,520 字节）。逐项开启并核返回码：`wevtutil sl Security /ms:536870912`、`reg add …=1`、`auditpol /set` 创建与终止 `/success:enable` 均 0。样本核验：`cmd.exe` pid 15288 → 4688 记录号 1826327（命令行含样本标记，父进程 powershell.exe）、同一 PID 的 4689 记录号 1826329（状态 0x0）。窗限 **05:23:56 UTC**；保险：一次性任务 `\MT5Quant\audit-autoclose`（05:20:30 UTC）运行关闭脚本（先导出 Security 日志，再只恢复本窗改动项）；主会话若提前关闭则注销它。证据目录 `<生产根>\archive\incident-forensics-audit-20261202-012355\`（原始命令行只留在本机，汇报用脱敏摘录）。另起 30 秒只读采样（PID、创建时刻、父 PID、会话、三份心跳），首行 01:25:58 UTC。
6. **经原载体正式收编（`\MT5Quant\paper-adopt`，Task Scheduler 01:27:46.632 UTC 启动）**。原因串：`T245 incident-20261201-2001 三角色已核实退出，旧登记无 verified_identity，原 data-paper 接续 902610，pause 处置见 incident-20261201-2001-recovery-20261202-011253，候选 adf87c89df81bd1da646a5148afa4a8548ddbbe6`。输出 `[OK] 旧登记已原样归档（T245）：…\retired-20261202-012751-433.json sha256=2169833d…` → `[OK] 收编完成（T245）` → 三角色 `role-ready`/`deploy-ready`（启动器 PID 9800/6244/19424，解释器 PID 15448/15680/21136）→ `deploy_completed_utc=2026-12-02T01:27:59.1063575Z`，退出码 0。核对：`retired-20261202-012751-433.json` 6,199 字节、sha256 `2169833d…`（= 旧登记原字节）；`.sha256`（99 字节）、`.reason.json`（753 字节：`utc` 01:27:51.474、`mode`、`reason="operator adoption: …"`、`tree_head`、`data_dir`、`deployment_dir`、`entries=3`、`sha256`、`archived_from`）齐全；新登记 7,782 字节 sha256 `8abfebba…`，恰三条，每条 `verified_identity = {tree_head=adf87c8…, mode=PaperSoak, data_dir, deployment_dir}` 一致，`deployment_sha=""`；进程树为 venv 启动器（登记 PID）→ 解释器子进程（心跳 PID），父进程为载体包装 4528；运行窗 `runs` = 原 `start`（12-01 11:44:12.318）+ 恰一次 `restart`（12-02 01:27:59.106）。载体任务导出（`paper-adopt-1.xml`）后于 01:32:12 UTC 注销，三角色 PID 与创建时刻不变。
7. **首轮断言（全部通过）**：
   - 三角色各一份本次启动的健康证据、指向同一纸面实例：运行器心跳 pid 15448（01:28:24.153，`runner_alive`，无错误）、风控心跳 pid 15680（`risk_cycle_ok=true`）、对账心跳 pid 21136（01:27:58.438，`reconcile_clean=true`），均不早于登记的 `started_utc`，且都是登记启动器 PID 的子进程；读写同一 `data-paper\live\paper`。
   - **原仓先载入、后出场**：运行器启动行"持仓 1 张、balance=10013.80、equity=9991.30"（= 10013.795 + (3588.961 − 3611.461) × 0.01 × 100，按重启首笔报价重估；断点净值 10019.95 的差额由此解释），随后 01:27:53.497 `[paper] 保护性出场 1 笔：#902610007000005 reason=4 price=3588.961 pnl=-22.50`——归档纸面状态里该仓 `sl=3594.0017`，停机期间价格跌到 3589.01（低于止损位），影子券商在首笔报价执行止损；成交记录 `{"ticket": 902610008000010, "event": "external_exit", "reason": "SL", "price": 3588.961, "volume": 0.01, "side": "sell"}` 与 `consumed-deals`（reason 4）齐全，与 12-01 同一运行的两次同机制记录（13:27:13 SL、15:09:34 TP）形状相同。余额 10013.795 → 9991.295，恰为 −22.50。仓位标识：票号 902610007000005、0.01 手多单、开仓成本 3611.461（= 3588.961 + 22.50）与断点一致。
   - 原未决订单：归档纸面状态没有挂单（零），无需衔接；执行日志 15 行、订单日志 7 行未新增——终态订单与已记成交未重放。
   - 重启后首个决策（bar 01:15:00，signal −1）被风控闸门拒绝：`risk_rejected: risk_health: timeout; independent monitor unavailable`，0 笔请求、无日志行。T222 的冷启动等待分支按设计未触发（条件是零持仓、零挂单；12-01 原始启动时为零持仓，走了"冷启动等待独立风控就绪"）。
   - 首轮对账：01:27:58 `对账一致（0 个持仓）`（expected `volume 0.0, cause external_exit:902610008000010` 对实际 0 持仓）；首轮风控：01:27:55 起每 10 秒 `心跳=ok halt=否 flatten=— 日亏触发=否`。
   - 停止条件：无一触发（身份/目录一致、纸面路由正常、仓位由带记录的止损平掉而非丢失、无重单重成交、资金差额可解释、保护未被清除）。
   - 首个恢复后的真实委托：bar 01:30:00（01:30:05.450）开空 0.01 @ 3586.952（止损 3603.882 / 止盈 3561.557），票号 902610007000006 = 断点状态的 `next_ticket`，执行日志 pending → sent(10009) → confirmed，恰 1 笔请求。
8. **`T0` 登记**：运行器首轮 01:27:53.820 完成、风控首轮 01:27:55 通过、对账首轮 01:27:58.438 通过——三角色同时健康且风控、对账均已通过的最早可核实时刻 01:27:58.438 UTC；以运行窗 `restart` 的时刻 **`T0 = 2026-12-02T01:27:59.106Z`**（`deploy_completed_utc`，启动器逐角色最终核对之后）登记，不回填到任务触发时刻。`T0` 在 12-01 与 12-02 两次实际换日之间：新段须连续覆盖 12-02 实际换日 → 12-03 实际换日，**最早验收点为 12-03 实际换日之后**；旧段 11:44–20:01（8 小时 17 分）独立保留、不拼时。`T0` 后首次同形态中止即终止本轮计时、保全、核对存活角色与账户风险、冻结再次拉起。
9. **如实记录**：全账户挂单表没有受权组件直读（纸面状态零挂单已核；模拟账户侧仍记"未核实"，凭用户只读查看终端订单页的回执签认）。审计窗的关闭记录另记（phase-f-log）。

## 执行记录二：第二轮——免开关验证身份恢复（2026-12-02 UTC；时刻取自系统时钟与各文件内时间戳）

依据：codex 12-02 归因裁决 §三（下一轮由主会话重新放行：条件 = (i) 禁令落实证据、(ii) 测试清理行为验收、旧树确认全部退出、有人持续值守；本案保有 T245 验证身份登记，优先用原载体、原 `data-paper`、同一已定版候选走免开关验证身份恢复）。前置核对：(i) D124 已入蓝图与任务书；(ii) 日志 §61 验收；旧树于 04:28:48 停妥、进程表 0 个角色进程；主会话值守，30 秒采样与 5 分钟监视重启。

1. **核源归档停放留下的控制文件（05:32:50–05:32:52）**：`killSwitch`（停放脚本所置，`owner=manual-main-session`，字节与停后快照副本相同，sha256 `22506991…`）与 `pause-902610.json`（对账角色末轮 04:28:36 写的 `paused=false` 快照，字段与对账日志末行 `· 2026-12-02 04:28:36 UTC 对账一致（0 个持仓）` 对齐，字节与停后快照相同，sha256 `a22f4027…`）——复制到 `<生产根>\archive\incident-20261202-0234-park-20261202-042945\controls\`、哈希一致后移除活动路径副本；`pause-902610.json.lock`、`runner-902610.lock`、`instances.json`（sha256 `8abfebba…`）、停在 02:34:11 的 `heartbeat-risk.json`（不是 T225 残留）原位保留；处置记录 `controls-disposal.json`。
2. **预演（载体 `\MT5Quant\paper-recover-precheck`，Task Scheduler 05:34:31 UTC 启动，包装 `start-paper-recover.ps1 -PrecheckOnly`，正式参数、不带开关）**：`[i] 收编预检（T245）：逐条核对已通过、归档未执行——…原因：verified-identity recovery: registered tree verified absent as a whole (T245)`、`[OK] 收编预检（T245/T225）…没有残留的控制文件`、退出码 0；零副作用（登记 `8abfebba…`、纸面状态 `589fff45…` 未变，无新 `retired-*`，零角色）；任务导出（`paper-recover-precheck-1.xml`）后注销。
3. **正式恢复（载体 `\MT5Quant\paper-recover`，Task Scheduler 05:37:01 UTC 启动，同一包装去掉 `-PrecheckOnly`）**：`[OK] 旧登记已原样归档（T245）：…\retired-20261202-053706-263.json sha256=8abfebba…`（= 停机时的登记原字节，7,782 字节；`.reason.json` 记 `reason="verified-identity recovery…"`、`utc` 05:37:06.318、`entries=3`）→ `[OK] 恢复启动（T245）` → 三角色 `role-ready`/`deploy-ready`（启动器 17752/19260/17340，解释器 7512/1328/12308）→ `deploy_completed_utc=2026-12-02T05:37:14.1794696Z`，退出码 0。核对：新登记 sha256 `9a0d5f8b…`、恰三条、每条 `verified_identity` 四项一致；运行窗 `runs` = `start` + `restart`（01:27:59）+ `restart`（05:37:14），恰追加一次；载体导出（`paper-recover-1.xml`）后 05:38 注销，六进程 PID 与创建时刻不变。
4. **首轮断言（全部通过）**：运行器启动行"持仓 0 张、balance=9982.72、equity=9982.72"（零仓、余额 9982.716 衔接）；T222 冷启动等待分支生效（零持仓零挂单无未决项）——05:37:08.439 开始等待、05:37:12.499 "独立风控已完成一轮（本轮开始于 05:37:10.863，pid=1328）"后按当前网格决策；此前 04:15:06 的平仓成交（票 902610007000006）在成交流水里原样保留、未重放，执行日志/订单/成交各只新增 05:30 bar 的一组（pending→sent 10009→confirmed，开多 0.01 @ 3608.828，票 902610007000007 = 停机时状态的 `next_ticket`），恰 1 笔请求；三角色心跳均来自本次启动的解释器（7512 / 1328 / 12308）且 `runner_alive`、`risk_cycle_ok=true`、`reconcile_clean=true`；首轮对账 05:37:13 `对账一致（1 个持仓）`；风控首轮 05:37:10 `心跳=ok halt=否`。停止条件无一触发。
5. **`T0`（第二轮）**：运行器首轮 05:37:08.462 完成、风控首轮 05:37:10 通过、对账首轮 05:37:13.325 通过——以运行窗 `restart` 时刻 **`T0 = 2026-12-02T05:37:14.179Z`** 登记，不回填。新段须连续覆盖 12-02 实际换日 → 12-03 实际换日，最早验收点为 12-03 实际换日之后；前两段（11:44–20:01、01:27:59–02:34:11）各自独立保留、不拼接。再同形态中止即终止本轮计时、保全、冻结拉起。
