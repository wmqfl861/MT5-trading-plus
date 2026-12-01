# 2026-12-01 · 独立分析记录：`4a270f5` 的 supervisor 端到端等价性（对 codex 裁决 `2026-12-01-papersoak-restart-codex-ruling.md` 第 2 条的核实；只读代码分析，未运行任何进程）

# 4a270f5 supervisor 端到端等价性核实（对照 ed0f1f3，Demo 恢复路径）

- 日期：2026-12-02（分析人独立只读核查；未改仓库、未跑测试、未起停任何进程）
- 任务来源：codex 裁决 `docs/reviews/2026-12-01-papersoak-restart-codex-ruling.md` 第 2 条（该文件第 15 行）：
  "`ed0f1f3` 在 20:02 的恢复是旧树实绩。**`4a270f5` 的 supervisor 端到端等价性仍待核实。** 重点看
  supervisor 是否传入完整 SHA、合法身份下缺失角色是否恢复、身份冲突时是否拒绝替换。如果用例只直接调用
  恢复函数，或只覆盖缺一个角色，结论就限于该范围。"
- 对照对象：`git show ed0f1f3:<路径>` 与 `git show 4a270f5:<路径>`；main 上的 `scripts/demo_run.ps1`、
  `scripts/live_supervisor.py` 与 4a270f5 相同（已用 `git diff` 确认为空）。
- 20:02 实绩（旧树 ed0f1f3，`docs/ops/phase-f-log.md:2851`）：supervisor 20:02:35 周期判定三角色
  `process_missing`，全部拉起（新 pid 7236/10004/18744），写 `halt.json`（risk_lost，owner supervisor），
  `alerts.log` 增 `RISK_HALT` 与 `SUPERVISOR unhealthy`，`restart_cap` 三角色各 1/3。

## 结论（先行）

**判定：等价，但范围限于"Demo 合法身份路径"。** 具体：

1. supervisor 的重启机制本身（一轮内多角色恢复、argv 重建、登记交叉核对、进程树身份核验、终止顺序、
   ops-restarts/evidence 留存、restart cap、undeterminable 处理）两版**逐字节相同**；
   `git diff ed0f1f3 4a270f5 -- scripts/live_supervisor.py`（173 行输出）里与恢复相关的变化只有 4 处，
   全部是"加核对/改报文"，不改变 20:02 那种合法恢复的走向（见 §4-A）。
2. 20:02 场景（固定 SHA 部署、登记完整且与部署一致、三角色被外部结束、风控配置即部署树
   `config/risk.toml`）放到 4a270f5 上：每一轮部署核验（含新增的 T226 风控配置身份核对）通过 →
   三角色 stale → 写 halt → 重启前 full 核对 → 逐个拉起 → 登记/日志/证据，与 ed0f1f3 相同；
   新增核对在该场景全部通过，只影响拒绝文本与拒绝条件（更严的方向）。
3. 启动器恢复路径（角色死后重跑 `demo_run.ps1` 补起整树）在 4a270f5 上比旧树**更严而非更弱**：
   `Invoke-VerifiedLifecycle` 与 inspect 消费段两版逐字相同；新增 T222 就绪等待、T226 最终核对
   （对因存活而跳过的角色是唯一核对）、T224 风控身份、原子写、部分启动失败处置。
   端到端用例（固定部署 + `-DeploymentSha` + 全显式路径）证明"登记在、账户有仓、整树已死 → 全部补起、
   退出码 0、运行窗追加 start"（`tests/test_demo_run_ps1.py:1834-1865` recover 变体）。
4. 范围限制（如实）：
   - supervisor 周期恢复的**单一**端到端用例（真 verify_deployment + 4a270f5 启动器写的登记 + 三角色
     全部缺失 → 一轮全部拉起）不存在；现有覆盖是三段拼起来的（见 §3.3 与 §5 的缺口 a）。
   - supervisor 重启的多数用例打桩 `verify_deployment`（`run()` 助手 `tests/test_t110_supervisor.py:95`），
     只有 T226 拒绝用例走真核验（:1111-1137）。
   - 演练 C 只重启**终端**、角色不死，不覆盖"三角色同时死亡"；演练 A/B 各死一个角色（`docs/ops/demo-runbook.md:1843-1851`）。

---

## 1. supervisor 重启角色时怎么调用启动器

**关键事实：supervisor 不调用 `demo_run.ps1`。** 两版 supervisor 都用 `command(cfg, role)` 从**自己的
任务参数**重建角色 argv，经 `WindowsProcesses.launch` 直接拉起角色入口脚本。等价入口即此。

### 1.1 argv 的构成（两版相同）

- 角色表 `SCRIPTS = {"runner": "live_runner.py", "risk": "risk_process.py", "reconcile": "live_reconcile.py"}`
  （旧 `scripts/live_supervisor.py:51`，新 :61）。
- `command()`（旧 :90-102，新 :100-113）：
  - 公共：`[cfg.python, "-u", <部署树>/scripts/<角色脚本>, "--data-dir", cfg.data_dir, "--loop"]`
  - runner 追加：`--config <components() 枚举出的策略配置> --gateway-config --risk-config --sessions-config --spread-model`
  - risk 追加：`--gw-config --interval --config --sessions-config`；reconcile 追加：`--gw-config --interval`
  - 即 runner/risk 的 argv 与启动器登记的 argv（`demo_run.ps1` 旧 :603-610 / 新 :1644-1651：
    `argv = @($PythonExeAbs) + $argList`，含 `--data-dir/--loop/--config/--gateway-config/--risk-config/
    --sessions-config/--spread-model` 全部显式路径）**逐项对应**；不存在"从登记抄 argv"——登记 argv 只是
    交叉核对对象。
- **是否带完整 `-DeploymentSha` 与全部显式路径**：是，但以 supervisor 自己的参数为源。supervisor 的
  `cfg`（`Deployment` 数据类，新 :64-76：directory/sha/data_dir/config_dir/python/gateway_config/
  risk_config/sessions_config/spread_model/log_dir）全部来自计划任务包装器
  `scripts/ops/supervisor_once.ps1:30-59,101-107` 的显式命名参数（除 `-Sha` 为 40 位十六进制完整 SHA 外
  全部要求绝对路径，:106）。重启出来的进程环境带 `MT5_DEPLOYMENT_SHA=<完整 SHA>`（旧 :992-994，新 :1093-1095）。
- **从登记还是从自己的参数重建**：从自己的参数重建；登记（`instances.json` 的 `argv`/`deployment_sha`/
  `deployment_dir`/`data_dir`）用于**交叉核对**，不一致即拒绝——`_registered_trees`（旧 :532-536，
  新 :629-633）：`mode != "Demo"`、`deployment_sha != cfg.sha`、`deployment_dir`/`data_dir` 规范路径不等、
  `not _argv_matches(entry["argv"], command(cfg, roles[key]))` 任一成立 → `ValueError("registry
  deployment/mode/arguments mismatch")` → 整轮拒绝（supervise 的兜底 `except Exception`，旧 :1068 起 /
  新 :1156-1188：写 halt `supervisor_refused`、`SUPERVISOR_REFUSED` 告警、`last_refusal` 入 state）。

### 1.2 重启动作本身（两版相同）

`supervise()`（旧 :805 起，新 :906 起）对每个 stale 角色：

1. 心跳/日志判 stale（旧 :856-887，新 :957-988）；登记在但树空 → `stale[key] = "process_missing"`
   （旧 :860，新 :961）。
2. 写 halt（risk_lost / component_lost）与 `SUPERVISOR unhealthy` 告警（旧 :901-907，新 :1002-1008）；
   state 先落盘（旧 :908-915，新 :1009-1016）。
3. undeterminable（git 没答上来）→ 本轮不重启、deferred（旧 :916-923，新 :1017-1024）；连续
   `UNDETERMINABLE_LIMIT = 3` 轮升级为拒绝（旧 :112，新 :122；旧 :840，新 :941）。
4. **重启前最终核对**：`check(None, full=True)`（旧 :927，新 :1028）——全量 git 核验，绝不用缓存判定。
   （4a270f5 在这一步及每轮 `check(state)`（新 :946）额外做 T226 风控配置身份核对，见 §4-A2。）
5. 对登记过的角色先 `terminate_verified_tree`（子先父后、逐员再核身份；旧 :987，新 :1088；
   实现旧 :555-577，新 :652-674，未改）。
6. `launch`（旧 :992-994，新 :1093-1095）→ 写 `instances.json`（新条目带 pid/started_utc/kind/magic/
   mode="Demo"/argv/log/deployment_sha/deployment_dir/data_dir；旧 :995-999，新 :1096-1100）→
   `ops-restarts.jsonl` 一行 + `evidence/instances/<stamp>-<seq>-before/after.json` 登记副本与
   `index.jsonl`（旧 :975-1007+，新 :1076-1121，未改）。restart cap 计数在动手**前**登记
   （旧 :964-970，新 :1065-1071）。

### 1.3 4a270f5 在重启路径上新增的核对

- **T226 风控配置身份**（新 :226-284 `_blob_id`/`_lf_if_uniform_crlf`/`_risk_config_identity`；
  `verify_deployment(..., risk_identity=True)` 新 :287,331-332）：每一次部署核验（每轮开头、重启前 full、
  `--inspect`）都要求 `cfg.risk_config` 就是 `<部署树>/config/risk.toml` 且字节是 HEAD 跟踪的 blob
  （统一 CRLF 检出也算同一份）；git 答不上来 → `DeploymentUndeterminable`（不是对部署的裁决）。
  等价于 `demo_run.ps1` 启动前的 `Assert-RiskConfigIdentity`（T224）两道检查。
- **T229 拒绝点名**（新 :620-628）：unexpected/duplicate 登记角色的拒绝文本带 `kind=`/`magic=`。
- **`--stop` 豁免**（新 :694-698）：维护停机不要求风控身份（停止是安全动作）。
- launcher 侧的 `Invoke-VerifiedLifecycle "inspect"`（见 §2）在 4a270f5 因此**在补起任何角色之前**
  就会核部署 SHA/detached/clean + 风控配置身份 + 登记与 argv/路径一致性。

---

## 2. `Invoke-VerifiedLifecycle "inspect"` 的语义

### 2.1 launcher 侧（两版逐字相同）

- 函数本体：旧 `scripts/demo_run.ps1:184-218`，新 :369-403。内容：`-DeploymentSha` 必须 40 位十六进制
  （否则 `verified-tree-required: fixed DeploymentSha and explicit paths are required; legacy PID-only
  stop/replacement is disabled`，旧 :185-187 / 新 :370-372）；`--directory/--sha/--data-dir/--config-dir/
  --python/--gateway-config/--risk-config/--sessions-config/--spread-model/--log-dir` 全部显式传给
  `live_supervisor.py`，`--<action>` 收尾（旧 :199-210 / 新 :384-395）；退出码非 0 或结果 `refused` →
  抛 `verified-tree-required: <原文>`（旧 :211-217 / 新 :396-402）。
- 消费段：登记解析失败 → 拒绝（旧 :433-443 / 新 :1265-1276）；mode 冲突逐条拒绝（旧 :445-450 /
  新 :1277-1282）；**无 `-DeploymentSha` 且登记非空 → 拒绝替换**（"legacy entries cannot authorize
  stop/replacement; retain registry and migrate verified identity"，旧 :451-455 / 新 :1283-1287——
  20:24 PaperSoak 被拒的正是这一条，Demo 带完整 SHA 不适用）；带 SHA → `Invoke-VerifiedLifecycle
  "inspect"`（旧 :457 / 新 :1289），拒绝即 exit 1。
- **缺失角色判定为"整棵树不在 → 可替换"**：inspect 返回 `alive = {角色: pid}`（只有 `verified_tree`
  非空的角色在里面）；登记条目不在 `alive` → 不进 `RegistryKept`（旧 :461-472 / 新 :1293-1305，
  "verifier proved the WHOLE tree absent"），启动段按新角色补起；在 `alive` → 保留登记并跳过启动。
- `-Stop` 走同一入口的 `"stop"`（旧 :250-258 / 新 :1062-1073）。

### 2.2 supervisor 侧 `--inspect`（`inspect_deployment`，旧 :580-588 / 新 :677-685，两版相同）

`verify_deployment(cfg)`（完整 SHA 格式、全部路径绝对且无符号链接、解释器与三个入口脚本存在、
`HEAD == sha`、detached、按需 `git status` clean、`allow_live_trading is False`、risk/sessions 配置可装载、
spread 模型存在、components 可枚举——旧 :204-253 / 新 :287-344；新版多 T226 身份核对）+
`_registered_trees(cfg, processes, allow_missing=True)`：

- **合法身份 + 缺角色**：登记条目各项与本次部署一致，但进程树空（`verified_tree` 返回 `[]`）→ 该角色
  不进 `alive` → launcher 判"可替换"。`verified_tree`（`_decide_tree`，旧 :374-421 / 新 :464-512，未改）
  返回空树的条件是严格的：根 PID 不在进程表，或根的 argv 不匹配且创建时刻差 >1 秒（PID 已被别的进程占用）
  之后 `_require_launcher_gone`（旧 :354-371 / 新 :444-461）确认**没有任何**argv 匹配的幸存 worker、
  没有指向登记 PID 的非 conhost 子进程——否则 `IdentityError` → 整个 inspect refused。
- **身份冲突（登记 sha/路径/argv 与本次不同）→ 拒绝替换**：`_registered_trees` 对每条登记核对
  mode/sha/deployment_dir/data_dir/argv（§1.1），任何一条不符 → ValueError → `refused: true` →
  launcher exit 1。登记多出的角色（已退役 magic）→ `unexpected ...`（新 :625-626）；重复 →
  `duplicate ...`（新 :627-628）。
- **undeterminable**：`_git` 对超时/OSError 抛 `DeploymentUndeterminable`（新 :164-169；旧 :154-159）。
  inspect 是一次性只读核对，`inspect_deployment` 捕获一切异常返回 `refused`（旧 :587-588 /
  新 :684-685）——即 inspect 路径上 undeterminable **按拒绝处理**（保守：补不起来）。supervise 循环里
  则按"非裁决"处理：deferred、连续 3 轮升级拒绝（§1.2 第 3 步）。`_risk_config_identity` 内部 git
  `ls-tree` 超时同样抛 `DeploymentUndeterminable`（测试钉住：`tests/test_t110_supervisor.py:1164-1172`）。

---

## 3. T226 用例覆盖（只读代码结论，未运行）

### 3.1 `tests/test_demo_run_ps1.py` 的 19 条 `test_t226_*`（:2058-2601）

| # | 用例（行号） | 形式 | 覆盖点 |
|---|---|---|---|
| 1 | `…reconcile_leaves_right_after_registration`（:2058） | 端到端（无 SHA） | 最终核对照出对账即退；启动失败、现场保留、killSwitch、运行窗无记录 |
| 2 | `…reconcile_never_reports_clean`（:2082） | 端到端 | reconcile_clean 缺失被最终核对抓住 |
| 3 | `…reconcile_has_not_seen_every_configured_intent`（:2100） | 端到端 | `expected-<magic>.json` 缺失被抓住 |
| 4 | `…runner_that_never_completes_a_round_also_blocks_new_positions`（:2118） | 端到端 | T222 失败并入 T226 处置（登记保留、killSwitch、角色列出） |
| 5 | `…reader_that_lets_go_of_the_registry_within_the_budget…`（:2174） | 端到端 | 原子替换对短暂读句柄重试，启动成功 |
| 6 | `…failed_second_registry_write_leaves_the_whole_old_registry…`（:2192） | 端到端 | 写登记失败：旧登记完整保留、无临时文件残留、killSwitch、身份列在输出 |
| 7 | `…failed_evidence_copy_fails_the_start…`（:2224） | 端到端 | 证据留存失败 → 启动失败、角色保留、运行窗回滚 |
| 8 | `…failed_evidence_copy_on_a_restart_restores_the_run_manifest`（:2244） | **端到端，固定部署，重启路径** | 四角色全活、runKind=restart 时证据失败 → 运行窗回到启动前字节 |
| 9 | `…completion_time_is_taken_once_printed_and_written_verbatim`（:2299） | 端到端，固定部署 | 唯一完成时刻；运行窗/清单逐字同串；formal_descriptor 兼容 |
| 10 | `…refuses_a_heartbeat_whose_deployment_sha_is_not_this_deployment_s`（:2346） | 端到端，固定部署 | 心跳 sha 非本次部署 → 四角色全部被最终核对点名、启动失败（**身份冲突拒绝**的 launcher 侧形态） |
| 11 | `…rejects_a_role_that_was_ready_and_then_went_bad`（:2394） | 端到端 | 角色先过 T222 后变坏 → 最终核对再核心跳抓住 |
| 12 | `…looks_at_every_role_together_once_more_at_the_end`（:2414） | 端到端 | "各自过了之后同一刻整查一遍"存在且生效 |
| 13 | `…is_the_only_check_of_a_skipped_role_with_a_stale_heartbeat`（:2441） | **端到端，固定部署，重启路径** | 因存活而跳过的角色不经过 T222，**最终核对是唯一核对**；心跳陈旧 → 重启失败 |
| 14 | `…no_kill_switch_when_not_a_single_role_was_started`（:2473） | 端到端 | 零角色启动失败不写 killSwitch |
| 15 | `…successful_start_says_when_the_risk_control_is_still_stopped`（:2490） | **端到端，固定部署，重启路径** | 全部跳过、启动成功；killSwitch/halt 残留时点名"部署其实停着"；运行窗追加 restart（:2517） |
| 16 | `…command_line_comparison_is_case_sensitive_except_for_paths`（:2520） | 函数探针 | `Test-SameArgv` 口径同 supervisor `_argv_matches` |
| 17 | `…names_a_registered_pid_that_now_belongs_to_another_process`（:2548） | 函数探针（手写进程表直调 `Get-RegisteredTree`） | **登记 PID 被复用**：点名"启动器 PID X 上已经是别的进程"，报两个创建时刻 |
| 18 | `…risk_config_path_spelling_is_normalised_before_the_comparison`（:2564） | `-PrecheckOnly` | 风控配置路径三种拼写规范化后判等 |
| 19 | `…static_pins_for_the_launch_tail`（:2576） | 静态钉 | 最终核对在对账之后/完成时刻之前；原子写；失败处置写 killSwitch 不停进程；整查一遍 |

### 3.2 裁决点名的五类覆盖对应关系

- **合法身份下缺失角色被恢复**（端到端）：
  - launcher 侧：`test_t225_registered_deployment_with_a_position_still_restarts` recover 变体
    （`tests/test_demo_run_ps1.py:1834-1865`）——固定部署（真 `demo_run.ps1` + `-DeploymentSha` +
    全显式路径，:1806-1819）、首次全新启动后账户放入 0.01 仓位、`_stop_registered_trees` 杀掉登记的
    全部整树（:1822-1831）、重跑 → rc=0、登记保留、四角色全部补起、不做账户验空、运行窗 `["start","start"]`
    （:1864-1865）。这是与 20:02 最接近的端到端等价物（差别：走的是重跑 launcher，不是 supervisor 周期）。
  - supervisor 侧（进程表/verify 打桩）：`test_lost_risk_halts_and_restarts_only_missing_role`
    （`tests/test_t110_supervisor.py:98-110`，单角色；断言重启 argv 含 `risk_process.py`、`--data-dir`）；
    `test_supervise_restarts_a_role_whose_launcher_has_left_by_itself`（:777-810，**真 Windows 进程树**，
    启动器自退、一轮恢复三角色 `["777","risk","reconcile"]`、ops-restarts 三行；verify 打桩）；C3 的
    `…still_makes_the_role_stale`（:995-1001，一轮恢复三角色）。
- **身份冲突时拒绝替换**：supervisor 侧 `test_unsafe_identity_refuses_all_restarts`（:122-143，六种损坏：
  pid 复用/脚本伪装/登记 sha 不符/坏登记/非 Demo mode/未知子进程 → 全部拒绝、不启动不结束、写 halt）；
  T226 `…is_never_restarted_from`（:1111-1137，**真 verify_deployment**：登记与 supervisor 一致地用
  risk-demo.toml、风控角色缺失 → 整轮拒绝，拒绝文本含 `config/risk.toml`、写 halt 与
  SUPERVISOR_REFUSED、零启动零终止、无 ops-restarts；同一部署 `stop_deployment` 仍成功）；launcher 侧
  `test_precheck_preserves_unverifiable_legacy_registry`（`test_demo_run_ps1.py:1892-1907`）、
  `test_dead_legacy_registry_requires_verified_tree_before_replacement`（:1928-1940）、心跳 sha 冲突
  （T226 #10）、mode 冲突（脚本 :1277-1282）。
- **登记 pid 被复用/外来进程**：supervisor 侧 #122 用例的 `pid_reuse` 变体、
  `test_old_parent_pid_link_is_not_a_descendant_of_reused_root`（:410-418）、
  `test_terminate_still_refuses_a_pid_that_now_belongs_to_another_process`（:921-936，真进程，
  句柄创建时刻核对）、`test_missing_root_with_surviving_worker_refuses_duplicate`（:187-195）；launcher
  侧 T226 #17（函数探针）＋端到端里 `Get-RegisteredTree` 被活树反复走过（但"复用"本身只走探针）。
- **重启后 run-manifest 追加 restart**：T225 restart 变体（`test_demo_run_ps1.py:1864-1865`）、
  T226 #8（重启路径证据失败回滚，:2262-2268）、T226 #15（:2517）。
- **恢复路径上的最终核对（T226 核心）**：T226 #13 明确覆盖"恢复/重启路径上因存活而跳过的角色，最终核对
  是这次启动对它唯一的检查"（:2441-2464）；#8、#15 覆盖重启路径上的失败处置与完成提示；最终核对的
  正向语义（树/argv/心跳/sha/reconcile_clean/intent）在 #1-#3、#10-#12 反向钉住。

### 3.3 范围限制（如实）

1. supervisor 周期恢复（20:02 那种）没有"真 verify_deployment（含 T226 身份）＋ 4a270f5 启动器写的登记
   ＋ 多角色同时缺失 → 一轮全部拉起"的单一用例。三段各自有真件：真核验+身份通过（`_risk_config_identity`
   直调对已发布文件通过，`test_t110_supervisor.py:1140-1174`）；恢复机制多角色（真树+verify 打桩，
   :777-810）；真核验+身份冲突拒绝（:1111-1137）。组合本身未测。
2. supervisor 侧用例的进程表多数是假表（`Processes`，:24-44）或打桩 verify（`run()`，:95）；仅 T226 拒绝
   用例与 `test_powershell_fixed_deployment_inspect_and_stop`（:421-491）走真核验/真 PS1 路由——后者
   覆盖 `--inspect`/`-Stop`，不覆盖 `supervise` 重启。
3. launcher 端到端恢复用例是双 magic 四角色（`two_magics`）；生产为单 magic 三角色。形状等价（4>3），
   且 T110 侧有单策略三角色正对照（`test_t229_legal_single_strategy_three_roles_pass`，:1237-1250，
   但那是 inspect+健康轮，不是恢复轮）。
4. #16、#17、#18、#19 四条不启动角色（探针/静态钉），只钉语义与顺序。

---

## 4. ed0f1f3 → 4a270f5 恢复路径差异清单

### A. `scripts/live_supervisor.py`（diff 173 行；文件 1247 → 1350 行）

| # | 差异（位置） | 行为变化 | 对 Demo 恢复的影响 | 测试 |
|---|---|---|---|---|
| A1 | 模块 docstring 补 T226 段（新 :20-26）；`FILETIME_EPOCH_OFFSET_S` 导入（新 :54） | 无（文档） | 无 | — |
| A2 | 新增 `_blob_id`/`_lf_if_uniform_crlf`/`_risk_config_identity`（新 :226-284）；`verify_deployment` 加 `risk_identity=True` 并调用（新 :287,331-332） | **有**：每轮核验、重启前 full 核对、`--inspect` 都多一道"风控配置即部署树 HEAD 的 config/risk.toml"核对；旧版只 `load_risk_config` 可装载即可（旧 :245） | 合法 Demo 部署（`-RiskConfig config/risk.toml`）核对通过，恢复照旧；旧登记用 risk-demo.toml 的（PaperSoak 类）**恢复被拒**——Demo 不适用此缺口；git 答不上 → deferred（循环）/拒绝（inspect），不是错杀 | `tests/test_t110_supervisor.py:1111-1137`（拒绝+stop 豁免）、:1140-1181（口径细项：CRLF 检出、树外副本、改字节、HEAD 未跟踪、git 超时） |
| A3 | `_registered_trees` 拒绝文本点名角色/magic（T229，新 :620-628；旧 :530-531 是笼统一句） | 文本 | 拒绝更好排查；判定不变 | `tests/test_t110_supervisor.py:1221-1234`（两条）+ 正对照 :1237-1250 |
| A4 | `stop_deployment` 对真 verifier 传 `risk_identity=False`（新 :694-698） | **有**：维护停机不再被风控身份挡 | 恢复无涉（停机是安全动作）；防止"配置坏了就停不了" | `tests/test_t110_supervisor.py:1131-1137` |
| A5 | `WindowsProcesses.terminate` 用常量替代字面量 `11644473600`（新 :1296-1298；旧 :1195；常量 `src/mt5live/monitor.py:150`，值相同） | 无（等值替换，修的是别处手写少一位的隐患） | 无 | T222 评审 B1 相关（间接） |

未变但恢复路径依赖的：`command`、`components`、`_argv_matches`、`_identity`、`_require_launcher_gone`、
`_decide_tree`/`verified_tree`、`terminate_verified_tree`、`inspect_deployment`、`supervise` 主体
（halt/deferred/restart-cap/登记/evidence/兜底拒绝）、`main`（`--inspect/--stop` 分派）——两版逐字相同
（对照旧 :90-102,256-274,304-321,354-421,496-514,555-607,805-1090,1230-1246 与新 :100-113,346-364,
394-411,444-512,586-604,652-708,906-1188,1333-1346）。

### B. `scripts/demo_run.ps1`（diff 1,509 行；文件 749 → 1,847 行）

| # | 差异（新文件位置） | 行为变化 | 对 Demo 恢复的影响 | 测试 |
|---|---|---|---|---|
| B1 | T224 `Assert-RiskConfigIdentity`（:481-560）+ 预检第 6 步调用（:1136-1139）；`-RiskConfig` 参数说明（:152-156 附近） | **有**：两种模式、`-PrecheckOnly` 都在连终端/拉角色之前拒绝非发布风控配置（路径+HEAD blob 双核对） | 恢复重跑 launcher 时同样核对；Demo 合法部署通过；用错配置从"首轮 halt+全平"变成"零角色拒绝" | `tests/test_demo_run_ps1.py` 8 条 `test_t224_*`（:1151-1313）+ T226 #18 |
| B2 | T224 配置真解析器取 magic/symbol/timeframe（:1155-1214 `parsedConfigs`；:1665-1667 用解析值） | 配置装载不了 fail-closed；正则误读消除 | 登记 argv 与 supervisor `command()` 交叉核对更可靠 | `test_t224_*`（:1081-1133, :1300-1315） |
| B3 | T222 `Wait-RolesReady` 取代固定 `Start-Sleep 8/2`（函数 :634-708；调用 :1695-1700、:1720-1725；旧 :651,670） | **有**：新起角色逐个"完成一轮"才进下一阶段（runner 心跳+非等终端轮+pid 在树；risk 另要 `risk_cycle_ok`），上限 `-ReadinessTimeoutSec`（缺省 45，:226-228,275-279） | 恢复路径上新起角色就绪才继续；跳过的角色不经此核对（由 B5 补） | `test_t222_*` 8 条（:944-1042） |
| B4 | T225 全新启动判定（:1307-1354）+ 账户验空（保险丝 `--account-empty`，:1374-1445）+ 残留控制文件（:988-1058、:1515-1518） | **有**：登记非空或日志有未决项 → 恢复/重启路径，不验空、不查残留（:1351-1354）；执行日志读不出来 → 拒绝（:1326-1337） | 有登记的恢复与旧版走向一致（旧版本来也按 aliveRunners 跳过）；全新启动更严 | `test_t225_*` 25 条（:1402-1887），关键：:1834-1865（登记+有仓仍重启/恢复）、:1868-1887（锁内位置静态钉） |
| B5 | T226 最终核对 `Wait-DeploymentReady`/`Get-RegisteredTree`/`Get-RoleDeployIssues`（:713-931；调用 :1741-1752） | **有**：四角色起来后、宣布完成前，对登记的**全部**角色（新起+跳过）核树/argv/心跳/sha/reconcile_clean/intent，每秒一次，各自过后同一刻整查一遍 | **旧版没有这一步**：旧版对账起完即写运行窗退出 0。恢复路径上跳过的角色（如对账活着但心跳陈旧）旧版不查、新版会拒 | T226 19 条（§3.1） |
| B6 | T226 原子替换 `Write-TextAtomic`/`Write-InstancesFile`（:215-367）+ run-manifest（:1443）、MoveFileEx/CommandLineToArgvW（:225-264） | **有**：登记/运行窗不再可能半截（旧 :220-225 是 `WriteAllText` 整文件重写；运行窗旧 :711 同） | 崩溃/磁盘满时恢复入口不再被半截登记卡死（旧版会读成 "instances.json invalid" 拒绝启动） | T226 #5、#6、#19 |
| B7 | T226 启动阶段失败处置 `Undo-RunRecord`/`Invoke-PartialStartFailure`/外层 catch（:1540-1635、:1800-1807） | **有**：首角色起后任何失败 → 不停进程、写 killSwitch、列身份、运行窗回滚、exit 1（旧版：预检段失败 exit 1；启动段失败只非零，运行窗照留、不阻止开新仓） | 恢复启动失败时现场可追、不会"看似成功" | T226 #1-#8、#14 |
| B8 | T226 唯一完成时刻 `deploy_completed_utc`（:1755-1758,1772-1774,1793-1794；删 `Get-UtcStamp`） | 运行窗/清单同一时刻原串（旧 :700 整秒、:701-707 另取钟） | formal_descriptor 筛锚点不再因时刻倒挂失灵 | T226 #9 |
| B9 | run-manifest 追加判据不变：`runKind = "restart"` 当 `aliveRunners/aliveRoles` 非空（新 :1766-1768 = 旧 :696-698）；C-1 损坏 fail-closed（新 :1244-1257 = 旧 :412-425）；`-Stop` 分支与 `Invoke-VerifiedLifecycle` 本体逐字相同（新 :369-403,1062-1073 = 旧 :184-218,250-258）；inspect 消费段逻辑相同（新 :1259-1305 = 旧 :427-473） | 无（这两段未变） | 恢复路径的入口判定与旧版一致 | `test_powershell_fixed_deployment_inspect_and_stop`（`tests/test_t110_supervisor.py:421-491`，真 PS1→`--inspect`/`-Stop`，T224 后适配） |
| B10 | （角色脚本，连带）`risk_process.py` 心跳带 `risk_cycle_ok`/`account_checked_utc`；`live_runner.py` 冷启动等待 ≤60s（T222）+ T227 日志路由 | **有**：重启出来的 runner 若本 magic 无仓位/未决项会先等风控一轮再决策；有仓位（20:02 场景：0.01 多单在）**不等待**，与旧版同 | 恢复路径行为不变；`.err` 更干净（WARNING 改走 stdout） | `tests/test_t222_startup_readiness.py`（1,748 行）等 |

### C. 与恢复无直接关系、不计入的
`config_check.py`、`demo_check.py`、`live_runner.py` 决策主体、`src/` 大量改动（T221/T222/T224/T227…）
——不在 supervisor/launcher 恢复路径的判定链上（其中 T227/T222 已在 B10 提及）。

---

## 5. 结论与建议补的用例/演练

### 判定

**等价，但范围限于 Demo 合法身份路径。** 表述成裁决的三个重点：

- **是否传完整 SHA**：supervisor 从任务参数拿完整 40 位 SHA 并写进重启进程环境与登记
  （§1.1/§1.2）；launcher 的 `Invoke-VerifiedLifecycle` 强制完整 SHA 才肯动（§2.1）。两版一致。
- **合法身份下缺失角色是否恢复**：是。supervisor 侧机制逐字未变（一轮可恢复多角色）；launcher 侧
  端到端用例证明整树死后全部补起。新版只在"合法"上加了 T226 风控配置身份一道核对，Demo 正确部署必过。
- **身份冲突时是否拒绝替换**：是，且两版同源（同一 `_registered_trees`/`verified_tree`）；
  4a270f5 追加风控配置身份冲突拒绝（supervise 循环、inspect、launcher 预检三处）与心跳 sha 拒绝
  （launcher 最终核对）。

### 需要补的用例或演练

a) **"三角色同时死亡"的 supervisor 恢复演练（缺口最大、成本最低）**。现 runbook 演练 A=结束风控、
   B=结束一个运行器、C=只重启**终端**（角色不死、运行器自恢复，`docs/ops/demo-runbook.md:1843-1851`）、
   宿主退出演练角色不死——**没有任何一项覆盖"三角色同时死、supervisor 一个周期内全部拉起"**，而这正是
   20:02 实绩与本次核对的靶心。建议在 Demo 部署后、烧机期内加一项（或把 A/B 合并执行一次）：
   结束全部三个角色进程 → 等一个 supervisor 周期 → 核对 `ops-restarts.jsonl` 三行、
   `evidence/instances/` 前后副本与 index、`alerts.log` 的 unhealthy/RISK_HALT、halt 自动解除、
   新 PID 进 `instances.json`、三角色 `.err` 全空——判据与 runbook 演练 A/B 之后核对（runbook :1845-1847）
   相同。
b) **一条"真核验 + 多角色缺失 → 一轮全恢复"的 supervisor 用例**（§3.3-1 的组合）：可在
   `test_t110_supervisor.py` 的 `published()` 夹具上删掉假表里三个角色进程，直接 `mod.supervise(cfg, p)`
   （真 verify、真登记），断言 `restarted == [runner, risk, reconcile]` 且各角色重启 argv 里的
   `--risk-config` 是发布路径。约 20 行，能把分段覆盖闭合成单用例。
c) （可选）launcher 端到端恢复用例补一个单 magic 三角色变体，贴生产形状（现有四角色用例形状等价，
   优先级低）。
d) D118 的 PaperSoak 旧登记恢复入口是另一条线（裁决执行顺序第 2 步），不在本次核对范围，勿混。

### 与 20:02 实绩的对照（收尾）

20:02（ed0f1f3）：20:01:35 周期正常 → 20:02:35 判定 `process_missing` → 写 halt → 三角色拉起 →
告警与计数（`docs/ops/phase-f-log.md:2851`）。同一时序放到 4a270f5：每轮多跑一次风控配置身份核对
（通过），恢复动作、登记、`ops-restarts.jsonl`、证据副本、restart-cap 计数、halt 与自动解除逻辑全部
相同（§4-A 未列即未变）；唯一可观察差别是拒绝文本更具体（T229）与"配置被换过的部署从带病重启改为拒绝"。

---

## 附：证据文件索引

- 两版 supervisor：`git show ed0f1f3:scripts/live_supervisor.py`（1,247 行）、`git show 4a270f5:scripts/live_supervisor.py`（1,350 行）；`git diff ed0f1f3 4a270f5 -- scripts/live_supervisor.py` = 173 行。
- 两版 launcher：`ed0f1f3:scripts/demo_run.ps1`（749 行）、`4a270f5:scripts/demo_run.ps1`（1,847 行）；diff = 1,509 行。main 与 4a270f5 相同（已核）。
- 裁决：`docs/reviews/2026-12-01-papersoak-restart-codex-ruling.md`（第 2 条在第 13-17 行，等价性要求在第 15 行）。
- 事故实绩：`docs/ops/phase-f-log.md:2849-2854`（§36）、2857（§37）、2861（§38，含"等价性待核"清单）。
- 计划任务参数：`scripts/ops/supervisor_once.ps1:30-59,101-107`。
- 测试：`tests/test_demo_run_ps1.py`（86 条，其中 `test_t226_*` 19 条 :2058-2601、`test_t225_*` 25 条、`test_t224_*` 8 条）；`tests/test_t110_supervisor.py`（T226 :1052-1181、T229 :1183-1251、核心恢复 :98-195,777-810、PS1 路由 :421-491）。
- 演练：`docs/ops/demo-runbook.md:1843-1855`（演练 A/B/C 与宿主退出的范围）。
