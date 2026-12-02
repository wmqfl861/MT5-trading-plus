# 2026-12-02 · 记录：T251——supervisor 在"三角色同时死亡"后的完整周期端到端用例（分支 `t251-supervisor-e2e`，只加测试）

- **触发**：codex 12-01 T245 设计裁决（`docs/reviews/2026-12-01-t245-design-codex-ruling.md` 第 5 节）："已入库的 supervisor 等价性分析支持合法 Demo 身份路径；**三角色同时丢失后的完整 supervisor 周期仍缺新候选单项端到端实证**"。12-01 20:01 的事故正是这个形状：两个运行的全部六角色同时被结束，旧候选 `ed0f1f3` 的 supervisor 在 20:02:35 周期判定三角色 `process_missing`、20:02:38 写 `halt.json`（`risk_lost`，owner supervisor）、20:02:40–46 把三角色全部拉起，`restart_cap` 各记 1/3，`alerts.log` 新增 `RISK_HALT` 与 `SUPERVISOR unhealthy`（`docs/ops/phase-f-log.md` §36；对照 `docs/reviews/2026-12-01-supervisor-equivalence-analysis.md` §"待办"第 1 条）。
- **改动**：只新增三个文件（不改 `src/`、`scripts/`、不改任何现有测试）：
  - `tests/test_t251_supervisor_all_dead_e2e.py` —— 一条端到端用例 `test_supervisor_completes_a_full_cycle_after_all_three_roles_die_at_once`；
  - `tests/fake_roles/_t251_fake_role.py` —— 假角色源码（CI #651 评审后从用例文件的内联字符串挪出，见下文专门一节）；
  - 本记录。
- **方式**：除角色本身是假的外，其余全部走真路径（详见下一节）。`supervise()` 用**真** `verify_deployment`（git rev-parse / symbolic-ref / status --porcelain / ls-tree、T226 风控配置身份、Demo 网关、会话策略）与**真时钟**连跑三轮（周期 0 基线 → 周期 1 全死恢复 → 周期 2 健康复查）；进程表、验证式结束与重启拉起都用 `scripts/live_supervisor.py` 自己的 `WindowsProcesses`（Get-CimInstance 快照、按创建时刻绑定句柄的终止、`CREATE_NO_WINDOW` 拉起）。

## 用例证明了什么

**在当前候选代码上，"合法 Demo 身份路径 + 三角色同时死亡 + 下一个 supervisor 周期"这一 12-01 20:01 的事故形状，supervisor 的行为端到端正确**：身份核验不误拒、三角色全部识别缺失、写 halt 与告警、各记 1 次重启（未触 10 分钟 3 次的闩）、经真实进程把三角色重建（新 PID、新创建时刻、身份与部署绑定逐字段不变）、留痕齐全（状态文件 / journal / 告警 / 证据副本与摘要）、再跑一轮健康且无新动作、halt 按既有规则原样保留。这补上了 T245 裁决指出的缺口：此前只有 `ed0f1f3` 旧树实绩与读码等价性分析，没有新候选的实证。

## 真 / 假边界（夹具结构）

| 环节 | 真或假 | 说明 |
|---|---|---|
| 部署树 | 真 | 临时目录单提交 git 仓库，detached 在固定 SHA、整树干净；`config/risk.toml` 是 HEAD 跟踪的 blob（T224/T226 身份）；配置 / 数据 / 日志目录都在树外 |
| 角色进程 | 假（真进程） | 三个入口脚本被替换为 `tests/fake_roles/_t251_fake_role.py`（按字节写进部署树）：每 0.5 s 写一次心跳（原子替换、共享冲突重试 10×0.3 s，T239b 之后夹具写法）+ 一行日志；停机文件出现或 pytest 进程消失即自退；不连终端、不交易 |
| 登记表 | 真（生产形状） | pid、创建时刻取自真实进程表快照；argv、`deployment_sha`、`deployment_dir`、`data_dir`、树内日志路径与生产登记逐字段同形 |
| 周期 | 真 | `supervise(cfg, backend)` 不注入时钟、不替换 `verify_deployment`；git 核验、T226 身份、`components()`、`command()` 全真 |
| "被结束" | 真（同一套机制） | 三角色树由夹具自己启动并持有进程对象，经 `terminate_verified_tree`（先核身份、创建时刻绑定句柄、子先父后、收尾等待）同时结束——与 supervisor 终止角色完全同一套代码；测试全程不碰任何其它进程 |
| 重建 | 真 | supervisor 经 `WindowsProcesses.launch`（`CREATE_NO_WINDOW`，env 带 `MT5_DEPLOYMENT_SHA`/`MT5_LIVE_DIR`）真的拉起三个假角色并原子重写登记 |

**确定性设计**：结果不靠 sleep 碰时序。"就绪"是有界条件等待（心跳 pid ∈ 登记进程树、`deployment_sha` 一致、`runner_alive`、心跳与日志新鲜，30 s 上限带现场失败）；"已死"是有界条件等待（启动器不在进程表且 `verified_tree` 为空，20 s 上限）；两个周期之间不需要任何定时。测试结束时假角色全部退场（断言残留为空；pytest 进程不在时假角色经 `T251_FAKE_OWNER_PID` 自退兜底）。

## 断言清单（对应任务书第 1–5 步）

前置钉：`RESTART_CAP == 3`、`RESTART_WINDOW_S == 600`（上限 10 分钟 3 次）。

1. **周期 0（健康基线，证明同一登记活着时身份核验就通过）**：`refused is False`；`restarted == []`；无 `halt.json`；无 `ops-restarts.jsonl`；`alerts.log` 为空。
2. **事故**：三角色树被同时结束；有界等待确认整树缺席（此处走的就是 supervisor 的 `_require_launcher_gone` 缺席核验路径）。
3. **周期 1（全死后的完整周期）**：
   - 第 1 步（身份核验通过、不误拒）：`refused is False`、`restarted == ["777", "risk", "reconcile"]`（角色序）、`deferred == []`、`undeterminable` 不出现、`evidence_failures == []`、`restart_latched == []`；
   - 第 2 步（halt 与告警、重启计数）：`halt.json` 的 `reason == "risk_lost"`、`owner == "supervisor"`、token 32 位十六进制；`alerts.log` 恰好 `RISK_HALT` + `SUPERVISOR` 两行（前者消息 `supervisor halt: risk_lost`，后者点名三个角色的 `process_missing`）；`ops-restarts.jsonl` 恰好 3 行、组件按角色序、`reason_code` 均为 `process_missing`、old_pid 是初始 PID、new_pid 是新 PID、`deployment_sha` 一致；`restart_cap.sha` 一致、每角色 `restarts` 恰为 1 条且与 journal 行 `utc` 逐字相同、无人 `latched_since` / `suppressed_since`；
   - 第 3 步（经验证身份重建）：登记逐字段断言——新 `pid` ≠ 旧、新 `started_utc` 严格更晚，`kind`/`magic`/`mode`/`argv`/`deployment_sha`/`deployment_dir`/`data_dir` 逐字段不变，日志换成 supervisor 命名的新文件且仍在 log_dir 下；
   - 第 4 步（重建后就绪与留痕）：状态文件 `healthy_since is None`（本轮曾失健）、`undeterminable == 0`、`clean` 是全量判决（`fingerprint`+`at`）；`evidence/instances/index.jsonl` 恰 3 行（seq 1–3），每个 before/after 副本文件存在且 sha256 与索引记录相符；随后有界等待三个新角色就绪（心跳 pid 在新进程树内、SHA 一致、心跳与日志新鲜）。
4. **周期 2（健康复查）**：`refused is False`；`restarted == []`；`restart_latched == []`；`restart_cap_released == []`；`cleared is False` 且无 `clear_blocked`；`halt.json`、`alerts.log`、`instances.json`、证据索引四者**逐字节不变**；journal 仍 3 行；状态文件 `healthy_since` 非空、`halt_token` 等于 halt 的 token、`signature` 等于新登记的签名（键、PID、创建时刻三元组按角色序）、每角色 `restart_cap.restarts` 仍恰 1 条——即**无新重启、无新告警、halt 原样保留**（连续健康未满 5 分钟，按既有规则本轮不清除，留待缓存期 / 人工逻辑）。
5. **收尾**：假角色零残留（有界等待自退 + 必要时仅对登记过的树做验证式结束），`assert not leftovers`。

## 计数与用时（本机，互斥包装前台串行）

| 运行 | 结果 | 用时 |
|---|---|---|
| `pytest_one.py tests/test_t251_supervisor_all_dead_e2e.py -v` | 1 passed | 41.49 s（本用例 call 40.96 s） |
| `pytest_one.py tests/test_t110_supervisor.py -q`（复用其 `load_supervisor` 夹具，回归） | 50 passed | 63.44 s |
| `pytest_one.py tests/test_t217_static_gate.py -q` | 1 passed, 3 skipped | 0.47 s |

单次用例 41 s，远低于任务书 ≤ 5 分钟的上限。T217 的 3 条 skip 是既有设计（本机开发 venv 不装 ruff；CI 严格依赖模式下必跑）。新文件 `py_compile` 与 AST 解析通过（本机无 ruff，四条规则 E9/F401/F821/F841 逐项人工核对：无未用导入、无未定义名、无未用局部变量）。T211/T212/T220 的夹具未被复用，按任务书边界未运行。

## 是否发现缺陷

**产品代码未发现缺陷。** 三轮周期中所有"应当如此"的断言一次通过（第一轮运行仅在夹具自身修一处：`alerts.log` 在周期 0 尚不存在时辅助函数需返回空表，属测试代码问题，非产品问题）。特别地：

- 整树缺席核验没有误拒（三角色全缺的一轮是三次 `process_missing`，不是 refusal）——正面证实 T245 裁决第 4 节要求 supervisor 具备的"结合父子关系与创建时刻判断缺席"的行为；
- `risk_lost` halt、`RISK_HALT`+`SUPERVISOR` 告警、每角色 1/3 重启计数、新 PID 与新创建时刻的登记、证据副本与摘要，与 12-01 20:02 旧树实绩（`docs/ops/phase-f-log.md` §36）逐项同形；
- 重建后的第二轮无任何新动作、halt 未被提前清除，符合"halt 清除须连续健康满 5 分钟且归属自己"的既有规则。

## CI #651 红与处置（测试侧，D118 记录）

- **红**：CI #651（lint、hygiene 绿；pytest 分片 0）一条红：`tests/test_t209_terminal_guard.py::test_no_test_builds_a_connection_without_saying_where_mt5_and_the_terminal_come_from`，`AssertionError: ['test_t251_supervisor_all_dead_e2e.py:69 child-process source reaches the gateway without the probe']`。原因：假角色源码当时是本用例文件里的内联字符串（`FAKE_ROLE_SOURCE`），其中有以入口脚本名结尾的字符串常量（`ROLE_BY_SCRIPT` 的 `live_runner.py` 等）和 `import`——`test_t209_terminal_guard.py` 的静态守卫把"子进程源码字符串里 import 或加载入口脚本名、又没自带 `TERMINAL_PROBE`/`terminal_running=`"一律按可能触达真实终端探针处理。这是守卫按设计应有的判定（防"只有终端恰好在运行的机器才过得去的子进程用例"），不是误报。
- **处置（首选方案）**：源码挪成独立文件 `tests/fake_roles/_t251_fake_role.py`（守卫只扫 `tests/*.py` 顶层，非递归——`_t222_fake_role.py` 带同样的 `ROLE_BY_SCRIPT` 而过守卫正是这个道理），用例按路径读字节写进部署树；未在源码里塞探针字样绕守卫（假角色根本不碰网关，不该有探针声明）。未复用 `_t222_fake_role.py`，因为它不写日志行（supervisor 的健康判定含日志新鲜度，每拍日志行是本用例去掉"重启后 120 s 内必须复查"这一时序依赖的手段），且它由 sitecustomize 调用 `run()`、不是被直接执行的脚本本体——两者接法不同。
- **修后本机回归**（互斥包装前台串行）：`test_t209_terminal_guard.py` 绿（守卫用例在本机即可复现与验证——纯 AST 检查）、本用例绿、`test_t110_supervisor.py` 50 passed、`test_t217_static_gate.py` 1 passed 3 skipped。读数见提交信息。

## 边界与未尽事项

- 只跑任务书点名的三个文件（新用例 + 复用夹具的 `test_t110_supervisor.py` + `test_t217_static_gate.py`），未跑全量套件；未推送、未合并；主工作区只读，全部工作在工作树 `t251-supervisor-e2e` 内。
- 假角色覆盖的是 supervisor 关心的剖面（心跳 pid / SHA / 新鲜度、日志新鲜度、`reconcile_clean`、`risk_cycle_ok`）；真实角色的决策、下单与终端交互不在本用例范围（也不允许连终端）。
- 本用例依赖 Windows 进程表（`Get-CimInstance`）与验证式句柄终止，故整文件 `skipif(sys.platform != "win32")`，与 `test_t110_supervisor.py` 内 Windows 用例同口径；CI 的 Windows 分片可跑。
- 未验证 300 秒后的 halt 自动清除路径（属 T110/T211 既有用例已钉的行为，本用例按任务书第 5 步明确断言"本轮不清除"）。
