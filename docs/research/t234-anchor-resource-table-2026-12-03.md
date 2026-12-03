# T234 锚工具补修 (d)：资源表「首败 → 原键成功 → 实际留锚 → 从锚出表」贯通——说明

- 日期：2026-12-03（分支 `t234-anchor-d`，起点 = main `93d9600ea304dd6027d2df0428a50eb742507c8d`）
- 规格：codex 第十三次绑定裁决（`docs/reviews/2026-12-02-t234-audit1-bind13-codex-ruling.md`）「### 第 6 点写端后续项的裁决原文」后的 **(d) 段**；另按任务书把 (c) 段的一处勘误转录在 §7（审核记录是审核人的文件，本轮不动它，勘误由本轮独立评审人写）。
- 交付：三笔提交——① `96c902c`（红测 `tests/test_t234_review_anchor.py` 新增 `test_resource_recovery_*` 四例 ＋ 父红档 `docs/reviews/probes/2026-12-03-t234-anchor-resource-parent-red.txt`）；② `f1bc02a`（实现，只改 `scripts/ops/t234_review_anchor.py`）；③ 本文档。不推送、不合并。
- 边界遵守：不改 `scripts/research/t234/`、不改 `src/`、不改 T217 钉死五文件；绝不在真实 `%LOCALAPPDATA%\T234\` 下创建任何文件（测试以 monkeypatch 把 `LOCALAPPDATA` 重定向到 pytest 临时目录，锚工具 `write` 的缺省锚根随之落在隔离目录；临时克隆/副本均按确切路径删除）。

## 1. 修前行为与去重键的修前/修后对照

codex (d) 原文指认的落点（修前 `93d9600` 的锚工具 L402–424、L718–726、L781–799）：

| 处 | 修前（93d9600） | 修后（f1bc02a） |
|---|---|---|
| `collect_resource_rows` | 去重键＝**情景名**：`if sid in rows: continue`——「首次记下该情景后跳过其余片」，同一情景第二张含 rep=0 的已核发布片（原键恢复成功片）整行被丢，且该片不再过片自哈希/登记摘要核 | 去重键＝**（情景， 含 rep=0 尝试的已核发布片）**：每张含 rep=0 尝试的已核发布片各出一行，检查点链序＝尝试序；顺带收紧——先前被跳过的后续已发布片现在同样逐张过 `load_verified_shard` 全套核（fail-closed） |
| `_rows_from_anchors` | 行键＝**情景名**：`rows[sid] = row`，后（批, 序号）覆盖先者 | 行键＝**（情景， attempt_index）**：同键仍按（批, 序号）后者为准补记；新增两道 fail-closed 核——①每情景 attempt_index 须自 0 连续；②后批锚的尝试集不得少于先前锚的并集（检查点只追加、尝试只增不减；防首败行被后批锚静默丢掉） |
| `build_resource_table` | 行按情景名存取；估算逐行判 `attempt_status=="ok"`——首败行被排除、恢复成功行不存在 → 该情景从估算中**整体消失** | 行按（情景, attempt_index）存取、`missing_scenarios` 按情景判；估算按**情景**分组：只取该情景唯一 `attempt_status=="ok"` 行计一次；同一情景多于一行 ok → 受控拒（见 §3）；无 ok 行 → 照旧进 `excluded_rows_from_estimate` |

修后行结构：同一情景 rep=0 **只有一次已发布尝试**时输出与修前完全相同（**不加任何字段**——「无恢复片（只有首败）」与「无首败（一次成功）」两种既有情形的字节级输出不变）；**多次尝试**时该情景每行另加 `attempt_index`（整数、0 起、链序第几次尝试；首败＝0、原键恢复＝1，可继续扩展到多次失败后恢复）。这是以前无法表达的情形，属纯加法。

## 2. codex 三个数（1.25 秒 / 1,250 秒 / 2,500 秒）的单位与放大关系

按 `build_resource_table` 的现行单位与放大规则复算（不改单位、不凑数）：

- 单位：行的 `wall_seconds` 是**该 rep 一次尝试的实测秒**（写端 `run_rep_with_resources` 的 `round(wall, 3)`）；`n_stage1` 与 `extra_reps_per_appendable_neg`（=500）是**次数**（无量纲）。估算＝秒 × 次数。
- 放大规则（裁决 (d) 原文的两句）：`first_segment_seconds` = Σ(各情景完整 rep 实测秒 × 各自 `n_stage1`)；`worst_case_seconds` = 首段 + Σ(可追加负条件实测秒 × 500)。
- codex 的情景 `N2-400-b3` 是可追加负条件：真实注册表 `n_stage1 = 500`、第二段再 500 次（`docs/research/t234-synthetic-prestudy-plan-2026-12-01.md` §5.1／`generator.py` 注册表）。
- **首段 1,250 秒** ＝ 恢复成功片的完整 rep 实测 **2.50 秒 × 500 次**；
- **最坏合计 2,500 秒** ＝ 1,250 + 2.50 × 500。
- 两个数按工具现行单位、取**成功片** 2.50 秒时**逐位复现**——本项无争议。1.25 秒（首败片）按工具口径是**部分尝试**的部分实测，修前修后都**不进**工期估算（修前它甚至把整情景顶出估算；修后它在资源行里留证、但不进估算），所以不存在「1.25 × 500 = 625」这条口径。
- 修前该情景对估算的贡献是 **0**（codex：「`resource-table` 将该情景从估算中排除」）；修后是 1,250／2,500——这正是 (d) 要求补的差距。

本轮夹具按自己的规模另给手算期望（与 codex 数无关）：§4。

## 3. 修后规则全文

1. `collect_resource_rows(run_dir, manifest)`：库存仍按检查点认领/发布关系取（孤立 release 拒、重复发布行摘要不符拒），逐张核片自哈希、登记摘要与片头一致后取 rep=0 行；每情景按链序收集**全部**含 rep=0 尝试的已核发布片；单次尝试 → 行不加字段；多次尝试 → 每行加 `attempt_index`。
2. 锚内 `resource_rows` 随锚冻结（`write` 不变，只是多尝试情景现在冻结两行）。
3. `_rows_from_anchors` 并集：键（情景， attempt_index）；同键后锚覆盖；attempt_index 类型核（非负整数，布尔拒）、每情景自 0 连续核、后批锚尝试集 ⊇ 先前锚并集核。三条新核都是 fail-closed：只对**以前无法表达／会静默丢行**的形态收紧，不影响任何诚实单尝试锚。
4. `build_resource_table` 估算：按情景取唯一 ok 行计一次（`wall × n_stage1`；可追加负再加 `wall × 500`）；>1 行 ok → `ToolError`（REJECT＋退出码 2；同一原键多行成功无法从检查点判定真实成功——诚实写端不可能产生：写端认领重叠核（绑定十轮）与「成功键不得重跑」已挡住，出现即账本异常，拒绝而不是静默挑一行）；0 行 ok → 照旧排除并点名。
5. `note` 字段写明「每个情景的完整 rep 恰计一次——只取其唯一 attempt_status=ok 的行（首败片与原键恢复后的成功片都在资源行里，但只有完整 rep 进估算）」。

## 4. 贯通验收：夹具与手算期望

### 4.1 合成夹具（单元三例，`test_resource_recovery_collect_keeps_both_source_shards` / `..._estimate_counts_complete_rep_once` / `..._anchor_union_merges_recovery_without_double_count`）

复用本测试文件既有的写端格式合成器（`_make_shard`／intent→attest→release 三行、prev 链、片自哈希同写端口径）。情景：注册表取 `_registry()`（N1-x＝可追加负条件，`n_stage1=4`、第二段 4 键）：

- N1-x 首片 `shard-N1-x-stage1-00000-00001.json`：rep=0 失败封存（`failed_reps=[0]`，资源 `{wall_seconds: 1.25, status: "failed", error: "RuntimeError('boom-first')"}`）——第一条合法意图（keys=[0]）；
- N1-x 恢复片 `shard-N1-x-stage1-fill-00000-00001-001.json`（命名对齐写端 fill 惯例，与首片不同名）：rep=0 成功（`wall_seconds: 2.5`，`m_nz_by_hypothesis {"1":6,"2":5}`）——第二条合法意图（keys=[0]，原键重试）；
- P5-z 只有首败片（wall=0.5, failed）——「无恢复片」既有情形的对照。

手算期望：资源行 N1-x 两行（idx0 failed 1.25 / idx1 ok 2.5）＋P5-z 一行（failed、无 `attempt_index` 字段）；估算 `first_segment_seconds = 2.5 × 4 = 10.0`（1.25 不进）；`worst_case_seconds = 10.0 + 2.5 × 500 = 1,260.0`（N1-x 可追加，恰计一次）；`estimate_rows == ["N1-x"]`、`excluded_rows_from_estimate == ["P5-z"]`。锚并集（批 1 锚＝恢复前两行 → 批 2 锚＝三行）：重读累计目录 N1-x 仍恰两行（首败不重复计数、批 1 旧行被批 2 补记覆盖）、成功行溯源 `anchor-batch2-001.json`。

### 4.2 真实写端端到端（`test_resource_recovery_e2e_first_fail_then_original_key_success`）

链＝裁决原文：**首败 → 原键成功 → 实际留锚 → 从锚出表**，一个测试贯通：

1. 写端源码树按 `git show 9ef6f1aa5c453774c6e2b6348bff9372d0e63912:<路径>` 原始字节提取到 pytest 临时目录（`9ef6f1a`＝`t234-impl` 顶＝main `93d9600` 与写端 `20fe4c8` 态的合并；八模块＋方案文档＋Holm 宿主共十文件）。`runner.run_scenario_rep` 只注入失败（monkeypatch，`test_t234_runner.py` 同款手法），封存/资源/检查点行全部是写端真实代码。
2. **首败**：真实写端逐块流程 `_append_intent(S-3,1,[0,1])` → `fill_missing(missing=[0,1])`（rep0 失败封存 `failed_reps=[0]`、rep1 成功落盘）→ `_attest_entries` → `_append_attest` → `_release_entries_for_intent` → `_append_checkpoint`；再跑 `_check_inventories` 复现驱动中止点（`RuntimeError: 核账缺已完成键 [0]`——真实驱动在 rep 失败时正是在这里中止批次、留下三行检查点）。
3. **原键成功**：第二条合法意图 `_append_intent(...,[0])` → `fill_missing([0])` 成功补片 → 认领 → 发布。六行检查点（`intent/attest/release × 2`），两片均已发布。
4. **实际留锚**：锚工具 `write`（批 1＝恢复前三行、批 2＝六行）落到 **隔离 LOCALAPPDATA** 的缺省锚根（monkeypatch 环境变量，不传 `--anchor-root`），核对锚目录逐段相符。
5. **从锚出表**：`build_resource_table(anchors_dir=锚目录)`（批 1＋批 2 累计）。

手算期望（真实注册表）：S-3 为负条件、`n_stage1 = 500`、`stage2_reps = []`（无追加路径）→ `n_expected == 73`、`missing == 72`；`first_segment_seconds == 恢复片 rep=0 实测秒 × 500`（断言公式，秒是运行时实测）；`worst_case_seconds == first_segment_seconds`（S-3 不可追加）；首败行不进估算、两行都在、都溯源批 2 锚；批 1 锚在检查点增长后 `check` 仍 pass；恢复前（只有首败）出表＝单行 failed（wall＝首败片实测）、`first_segment_seconds == 0.0`、S-3 在排除名单——与修前相同（父红档同项佐证）。

**为什么是两键意图而不是全段 500 键**：真实驱动按 50 片长分块，S-3 全段 500 键会产生 11 张片×3 行＝33 行检查点（探针实测），得不到裁决指定的「六行检查点、两条合法意图」；写端链规则只要求 attest 完整尝试键 ⊆ 意图键，两键意图是合法意图，且六行正是 codex 探针的最小形态。

## 5. 读数表

### 5.1 父红（93d9600，工具未修）

| 段 | 内容 | 读数 | 用时 |
|---|---|---|---|
| 预检 | 工作树（工具＝父版态，未提交）`-k resource_recovery` | 4 failed, 21 deselected（全断言红） | 3.72s |
| 方法核 | `git archive 93d9600` 副本同跑 | 单元三例红点逐字一致；端到端例因副本无对象库（`git show` 钉住提交不可达）夹具错误——**父红正式段改用本地克隆**（detached 93d9600，含对象库），用后按确切路径删除 | — |
| **正式父红** | 本地克隆 detached 93d9600 ＋ 拷入提交 1 测试文件，`-k resource_recovery` | **4 failed, 21 deselected, 0 error（全断言红）** | 4.01s（约 00:36Z） |

四例首败断言（详见父红档）：① `['failed', 'failed'] == ['failed', 'ok', 'failed']`；② `assert 1 == 2`（N1-x 行数，源片＝首败片）；③ `assert 1 == 2`（并集 N1-x 行数，attempt_detail=`RuntimeError('boom-first')`）；④ 端到端锚内资源行 `['failed'] == ['failed', 'ok']`。方向＝codex「恢复前后都只输出 failed」。**恢复前对照断言（单行 failed、wall=首败实测、无 attempt_index、first=0.0、排除名单、六行检查点、批 1 锚 check pass）在父版上全部通过**——红只在「恢复片被跳过」这一点上，判别隔离成立。

### 5.2 修后（f1bc02a 及文档提交）

| 段 | 内容 | 读数 | 用时 | 等锁 |
|---|---|---|---|---|
| 实现后预检 | 工作树锚工具全文件 | 25 passed | 6.01s | — |
| 段 1 | `tests/test_t234_review_anchor.py` 全文件（互斥包装，前台串行） | **25 passed**（21 既有全绿＋四例转绿） | 5.47s | 约 45s（00:41:19Z–00:42:36Z） |
| 段 2 | `tests/test_t234_runner.py` 全文件含 E3——本分支（main 线）无此文件与写端，经互斥包装在 `%TEMP%` 本地克隆 `t234-impl@9ef6f1a`（detached，对象库完整，用后按确切路径删除）跑 | **172 passed**（00:43:09Z–01:01:35Z） | 1039.30s（17:19，含 E3） | 约 65s（00:44:14Z 取得锁） |
| 段 3 | `tests/test_repo_hygiene.py`、`tests/test_t209_terminal_guard.py`、`tests/test_t217_static_gate.py`（互斥包装，一次一批） | **80 passed, 3 skipped**（3 skipped＝T217 本机 ruff 缺席既有跳过；01:09:13Z–01:10:57Z） | 33.12s | 约 65s |

三段合计 0 failed；每次运行结束做文件层收尾检查（工作树除本文档外零改动；真实 `%LOCALAPPDATA%\T234\review-anchors` 不存在）。

D125（三个点名关键词在本分支 `tests/` 的命中）：`rg -l -F -- 'collect_resource_rows' tests/` → 仅 `tests/test_t234_review_anchor.py`；`rg -l -F -- 'build_resource_table' tests/` → 仅 `tests/test_t234_review_anchor.py`；`rg -l -F -- '_rows_from_anchors' tests/` → 零命中（该函数名只出现在工具自身）。并集清单＝{`tests/test_t234_review_anchor.py`}，已由段 1 覆盖，无遗漏文件。

## 6. 与写端后续项 (i)「规范行字节」的接口说明（含 (ii)）

- **(i) 规范行字节**：写端把 intent/attest/release（及 D2 行）改为 UTF-8 紧凑、排序的规范行体落盘后，**本工具解析口径一字不改**。理由：本工具对检查点行从来只有两个口径——① prev 链按**规范字节**计算（`prev` = 前一行规范字节的 SHA-256），这与落盘行是什么格式无关（`verify_chain_prefix` 解析后重序列化）；② `write` 核「尾行落盘字节 == 规范重序列化字节」（修前写端非规范落盘正是 (i) 要修的缺口，工具按验收要求在此受控拒）。写端改规范字节后，② 从「必然拒」变「通过」，① 不变；前缀行的内容级核对在落盘＝规范字节时与字节级核对重合（工具评审 §四争议 1 预留的收紧方向，前提即 (i) 落地）。本轮回归亦证：测试桥接把写端现行非规范行规范化后 `write`/`check` 全通过，规范化对工具是幂等空操作。
- **(ii) 登记驱动哈希**：工具自评审版起就要求 manifest `code_hashes["run_fixed.py"]`（缺即拒）——写端补登记后工具零改动即通；登记口味（git blob 原始字节 SHA-256）与工具 `--repo` 侧工作树实算的对齐（含 `text eol=lf` 钉定）按裁决 (ii) 原文执行，属写端轮次。
- 本轮测试对两项前置的**测试侧桥接**（不改写端代码）：检查点行规范化重序列化（prev 本按规范字节计算，行内容零改变）、manifest 补登记驱动哈希（提取文件原字节 SHA-256，与 blob 内容字节同值）、D2 行经写端 `_append_d2_rows(out_dir, 3, {})` 产出（批 3 无新增 D2 条件，`rows={}` 是写端 `_d2_expected_conditions` 契约内的合法空行）——(i)(ii) 落地后三步均幂等空操作。**工具对现行写端原始产物的拒绝行为没有被绕过或放宽。**

## 7. 裁决 (c) 勘误转录（原文照录，出处：第十三次裁决「(c) 认可…」段）

> **(c) 认可 `main@9a8493f` 的 `write/check` 作为正式留锚和前缀核对工具。** 每批按同一完整运行提交及 `run_id` 选取上一份由独立结果审另存的只读锚，并核签件和驱动身份。工具保留 manifest 与 D2 原字节快照。`check` 的 `pass` 证明旧检查点内容链前缀和 D2 字节前缀相符。我在内存保持两前缀相同，仅改变当前 manifest 的 `run_id`，得到 `pass`，身份差异只进入 `info`。因此工具评审 §四第 11 项"异运行锚不可能 pass"的理由需要订正。正式流程按身份选锚即可使用这项前缀核对能力。

即：`check` 的两项判定（旧链前缀＋D2 前缀）与身份字段无关，异运行锚**并非不可能 pass**——身份差异只进 `info`；正式流程靠「按同一完整运行提交及 `run_id` 选锚」保证选对锚，`check` 的 pass 只证明前缀相符。本轮 `check` 零改动（该订正不要求改判定，只订正理由）。

## 8. 对象哈希表（只从 `git show <提交>:<路径>` 原始字节算；字节经 `git cat-file -s` 双校；blob ID 另以 `git hash-object` 与头字段复算双校）

| 对象 | 提交 | 字节 | Git blob ID | 原始字节 SHA-256 |
|---|---|---:|---|---|
| `tests/test_t234_review_anchor.py` | `96c902c`（提交 1） | 55,556 | `7db2e673d107ef2942d14c1828f1fabdd138d834` | `5983873d19dc749a55ce57ec71f2fa571b8b27d2b780b77a5910b434c693535a` |
| `docs/reviews/probes/2026-12-03-t234-anchor-resource-parent-red.txt` | `96c902c`（提交 1） | 4,274 | `e31f3400127568344ae1a34fdbf3d1abf953f977` | `a59ffc57cfc48d3756990dbdb54c0df9feb5db813d7416db9e84b34b2d0fc05f` |
| `scripts/ops/t234_review_anchor.py` | `f1bc02a`（提交 2） | 44,932 | `0fd77b50b4646da63bf14b7d21602f895eeb5436` | `74180efd6169e48b2cbec795d0293d308d49a709871ea95085d9c767e6372897` |
| 本文档 | 提交 3（哈希不便写在其自身内部） | — | 见分支顶 `git rev-parse t234-anchor-d:docs/research/t234-anchor-resource-table-2026-12-03.md` | 同对象字节实算 |

修前对照：`scripts/ops/t234_review_anchor.py` @ `93d9600`＝41,049 字节、blob `90b9c8aa132b9242e6ff7b22efda8000a482369c`、SHA-256 `9f86f15924687b02cec8d1682b8229c8b9702d0b95df40765d602f1ab0f663b9`（与第十三次裁决对象表一致）。

## 9. 可能仍有争议（自报，均取 fail-closed 侧或如实报告）

1. **同一情景多行 ok 即拒**：裁决只说「完整 rep 仅计一次」；本实现把「恰一行 ok」作为可计前提，>1 行 ok 受控拒而非静默取一行。理由：诚实写端（认领重叠核＋成功键不重跑）不可能产生；出现即账本异常，fail-closed 方向正确。
2. **`_rows_from_anchors` 的连续性与单调性核**：超出裁决字面的两道收紧（自 0 连续、后批锚 ⊇ 先前并集），防累计目录重读时首败行被静默丢掉（裁决 (d) 点名的「漏掉」方向）；对诚实锚为零影响。
3. **多尝试行的新字段 `attempt_index`**：纯加法；单尝试行不加字段以保两种既有情形字节级输出不变——代价是同一锚内行结构不一致（有/无该字段并存），解析方须按「缺省 0」读。
4. **端到端测试的写端桥接与钉住提交**：依赖 `9ef6f1aa…`（`t234-impl` 顶）在仓库内可达——正常合入（merge 保留历史）后长期可达；若写端线在合入 main 前被 rebase，该 pin 悬空、端到端用例将在提取处报错（fail-closed，需换 pin 重验，不是静默假绿）。桥接三步（§6）在 (i)(ii) 落地后为幂等空操作。
5. **六行检查点以两键意图达成**（§4.2 末）：与真实驱动的 50 键分块不同块，但每一步都是写端真实函数与真实链规则；替代方案（全段 500 键）得 33 行检查点，不合裁决「六行」形态。
6. **`tests/test_t234_runner.py` 的跑法**：该文件与写端同在 `t234-impl` 线、本分支（main 线）没有——按任务书清单在钉住态 `9ef6f1a` 的临时克隆内经互斥包装跑全文件（含 E3）；该克隆只用读对象库与检出，用后按确切路径删除。
7. **恢复前对照的「与修前相同」**：以父红档佐证——同一组恢复前断言在父版（未修）上全部通过，修后不变。

## 10. 越界声明

- 只改任务书点名文件（测试、父红档、工具、本文档）；`scripts/research/t234/`、`src/`、T217 钉死五文件零改动；不推送、不合并、不改 git 配置。
- **如实报告一处边界偏差（已即时 remediated）**：写端探针（`%TEMP%` 下的独立脚本，非入库测试）第二次运行时未重定向 `LOCALAPPDATA`，其两次 `write_anchor` 缺省锚根调用把两批锚与快照共六个文件写进了真实 `%LOCALAPPDATA%\T234\review-anchors\e2e0…-anchor-d-e2e\`（该合成名的目录连同空 `review-anchors` 目录均为该探针当日 00:25:52Z 创建，其下无任何其它内容）。核实内容与时间戳逐秒吻合后，已按确切路径删除该目录与空的 `review-anchors`；`%LOCALAPPDATA%\T234\runs`（既有彩排/证据目录）原样未动。**入库的端到端测试无此问题**：monkeypatch 重定向先于任何工具调用，且断言锚路径在重定向后的根之下。
- 端到端用例以 monkeypatch 重定向 `LOCALAPPDATA` 到 pytest 临时目录后才调 `write` 缺省锚根；`%TEMP%` 下自建的探针目录、父红克隆、runner 克隆均按确切路径删除。
- 不 `import MetaTrader5`、不联网、不 `pip install`、不操作计划任务、不访问生产根、不读真实行情/锁箱/留出段/生产台账；仓库文件无本机绝对路径/账号/服务器名/主机名（父红档命令行路径用占位符）。
- D124：未结束任何非本人启动的进程；仅等待互斥锁与后台段自然完成，未补杀。
- pytest 全部经互斥包装（`%TEMP%\zc-disk\pytest_one.py`、`-p no:cacheprovider`、`PYTHONDONTWRITEBYTECODE=1`）前台串行，一次一个，未跑任务书清单之外的测试文件（端到端对写端的使用是测试内进程行为，非独立 pytest 段）。
