# T234 锚工具补修 (d)：资源表「首败 → 原键成功 → 实际留锚 → 从锚出表」贯通——说明

- 日期：2026-12-03（分支 `t234-anchor-d`，起点 = main `93d9600ea304dd6027d2df0428a50eb742507c8d`）
- 规格：codex 第十三次绑定裁决（`docs/reviews/2026-12-02-t234-audit1-bind13-codex-ruling.md`）「### 第 6 点写端后续项的裁决原文」后的 **(d) 段**；另按任务书把 (c) 段的一处勘误转录在 §7（审核记录是审核人的文件，本轮不动它，勘误由本轮独立评审人写）。
- 交付：三笔提交——① `96c902c`（红测 `tests/test_t234_review_anchor.py` 新增 `test_resource_recovery_*` 四例 ＋ 父红档 `docs/reviews/probes/2026-12-03-t234-anchor-resource-parent-red.txt`）；② `f1bc02a`（实现，只改 `scripts/ops/t234_review_anchor.py`）；③ 本文档。不推送、不合并。
- 第二轮补修（2026-12-03，独立评审 `4c1169c` 之后；见 §11）：三笔提交——④ B1：端到端用例的 `t234*`／`sys.path` 模块隔离夹具；⑤ 四道 fail-closed 核的入库负例（另钉并集补记与估算取行）；⑥ 说明与 docstring 订正（N1、N2、N8 勘误，登记 N5／N6／N7／N9／N10 与合入次序）。**工具行为零改动**（⑥ 只改两处 docstring）。不推送、不合并。
- 边界遵守：不改 `scripts/research/t234/`、不改 `src/`、不改 T217 钉死五文件；绝不在真实 `%LOCALAPPDATA%\T234\` 下创建任何文件（测试以 monkeypatch 把 `LOCALAPPDATA` 重定向到 pytest 临时目录，锚工具 `write` 的缺省锚根随之落在隔离目录；临时克隆/副本均按确切路径删除）。

## 1. 修前行为与去重键的修前/修后对照

codex (d) 原文指认的落点（修前 `93d9600` 的锚工具 L402–424、L718–726、L781–799）：

| 处 | 修前（93d9600） | 修后（f1bc02a） |
|---|---|---|
| `collect_resource_rows` | 去重键＝**情景名**：`if sid in rows: continue`——「首次记下该情景后跳过其余片」，同一情景第二张含 rep=0 的已核发布片（原键恢复成功片）整行被丢，且该片不再过片自哈希/登记摘要核 | 去重键＝**（情景， 含 rep=0 尝试的已核发布片）**：每张含 rep=0 尝试的已核发布片各出一行，检查点链序＝尝试序；顺带收紧——先前被跳过的后续已发布片现在同样逐张过 `load_verified_shard` 全套核（fail-closed） |
| `_rows_from_anchors` | 行键＝**情景名**：`rows[sid] = row`，后（批, 序号）覆盖先者 | 行键＝**（情景， attempt_index）**：同键仍按（批, 序号）后者为准补记；新增两道 fail-closed 核——①每情景 attempt_index 须自 0 连续；②后批锚的尝试集不得少于先前锚的并集（检查点只追加、尝试只增不减；防首败行被后批锚静默丢掉） |
| `build_resource_table` | 行按情景名存取；估算逐行判 `attempt_status=="ok"`——首败行被排除、恢复成功行不存在 → 该情景从估算中**整体消失** | 行按（情景, attempt_index）存取、`missing_scenarios` 按情景判；估算按**情景**分组：只取该情景唯一 `attempt_status=="ok"` 行计一次；同一情景多于一行 ok → 受控拒（见 §3）；无 ok 行 → 照旧进 `excluded_rows_from_estimate` |

修后行结构：同一情景 rep=0 **只有一次已发布尝试**时输出与修前完全相同（**不加任何字段**——「无恢复片（只有首败）」与「无首败（一次成功）」两种既有情形的字节级输出不变）；**多次尝试**时该情景每行另加 `attempt_index`（整数、0 起、链序第几次尝试；首败＝0、原键恢复＝1，可继续扩展到多次失败后恢复）。这是以前无法表达的情形，属纯加法。

> **【2026-12-03 勘误（评审 N1）】** 上段「两种既有情形的字节级输出不变」在**整表层面不成立**；原文保留，此处订正。实测（修前 `93d9600` 对修后工具，同一合成输入、冻结时钟；三种情形＝只有首败／一次成功／混合既有）：`collect_resource_rows` 行、`write` 的锚文件与两份快照、`write` 摘要、`_rows_from_anchors` 并集（行／注册表／来源，含「批 2 新增情景行」的两锚并集）**逐字节相同**；`resource-table` **整表**与 CLI 打印的表 **SHA-256 对任何输入都变**——差异只在 `estimate.note`（note 多出「每个情景的完整 rep 恰计一次……」一句，UTF-8 字节 236 → 448，整表恰 +212 字节：run_dir 路径 1,239 → 1,451／1,453 → 1,665／2,389 → 2,601，anchors 路径 1,375 → 1,587／1,634 → 1,846／2,660 → 2,872；逐键比对，除 `estimate.note` 外无差异）。兼容性所在是行／锚／快照／并集逐字节不变；`note` 是说明文字、无消费方解析。探针读数 05:38:54Z–05:38:55Z，见 §11.5。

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

> **【2026-12-03 勘误（评审 N2）】** 上表「方法核」行把 archive 副本里端到端例的失败称为「夹具错误」，措辞不准：它是**测试体内**的 `RuntimeError`（`_extract_pinned_writer` 对不可达的钉住提交抛出），pytest 记 **failed、0 error**，不是夹具错误。本轮复测同形态：无 `.git` 的副本里端到端例 1 failed、其余 41 passed、0 error，失败点为 `RuntimeError: 无法从钉住的写端提交提取 …：fatal: not a git repository`（§11.5 的变异矩阵基准副本）。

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

第二轮补修后的对象（口径同上：原始字节 LF；入库前取自索引 `git show :<路径>`，提交后以 `<提交>:<路径>` 复核）：

| 对象 | 提交 | 字节 | Git blob ID | 原始字节 SHA-256 |
|---|---|---:|---|---|
| `tests/test_t234_review_anchor.py`（提交 ④：只含 B1 夹具改动，26 项） | 第二轮提交 ④ | 59,151 | `bd83fd87f96db7e7e63698de2c39e4c4c910719b` | `1b6f95253c94cc425c00f22fde61cf615f70d5b312cde8a83af69be7fb7fc0e2` |
| `tests/test_t234_review_anchor.py`（提交 ⑤＝⑥：B1 夹具＋四道核负例，42 项） | 第二轮提交 ⑤ | 72,172 | `895ca45380f171c03c51ac6452558106d65950fc` | `7e5a508416da8aac153a2f4d58c41b1f2df34bc4d4ecfc25fe25f5a271cc1393` |
| `scripts/ops/t234_review_anchor.py`（docstring 订正后；剥离 docstring 后 AST 与 `f1bc02a` 版相同） | 第二轮提交 ⑥ | 45,237 | `b8013b24e6b6a2e187f1bb5b7824a7d132c864fa` | `5021c8456dd581ffd4cb206299909574f73f4fa0b125990ca542dcb165e64e3b` |

## 9. 可能仍有争议（自报，均取 fail-closed 侧或如实报告）

1. **同一情景多行 ok 即拒**：裁决只说「完整 rep 仅计一次」；本实现把「恰一行 ok」作为可计前提，>1 行 ok 受控拒而非静默取一行。理由：诚实写端（认领重叠核＋成功键不重跑）不可能产生；出现即账本异常，fail-closed 方向正确。
2. **`_rows_from_anchors` 的连续性与单调性核**：超出裁决字面的两道收紧（自 0 连续、后批锚 ⊇ 先前并集），防累计目录重读时首败行被静默丢掉（裁决 (d) 点名的「漏掉」方向）；对诚实锚为零影响。
3. **多尝试行的新字段 `attempt_index`**：纯加法；单尝试行不加字段以保两种既有情形字节级输出不变——代价是同一锚内行结构不一致（有/无该字段并存），解析方须按「缺省 0」读。
4. **端到端测试的写端桥接与钉住提交**：依赖 `9ef6f1aa…`（`t234-impl` 顶）在仓库内可达——正常合入（merge 保留历史）后长期可达；若写端线在合入 main 前被 rebase，该 pin 悬空、端到端用例将在提取处报错（fail-closed，需换 pin 重验，不是静默假绿）。桥接三步（§6）在 (i)(ii) 落地后为幂等空操作。
5. **六行检查点以两键意图达成**（§4.2 末）：与真实驱动的 50 键分块不同块，但每一步都是写端真实函数与真实链规则；替代方案（全段 500 键）得 33 行检查点，不合裁决「六行」形态。
6. **`tests/test_t234_runner.py` 的跑法**：该文件与写端同在 `t234-impl` 线、本分支（main 线）没有——按任务书清单在钉住态 `9ef6f1a` 的临时克隆内经互斥包装跑全文件（含 E3）；该克隆只用读对象库与检出，用后按确切路径删除。
7. **恢复前对照的「与修前相同」**：以父红档佐证——同一组恢复前断言在父版（未修）上全部通过，修后不变。
8. **第二轮补修（§11）**：B1 的闭合方式、四道核的入库负例与读数、未处理项登记见 §11；其中 §11.3 的 N10 条是本轮自报、请审核②裁的取舍。

## 10. 越界声明

- 只改任务书点名文件（测试、父红档、工具、本文档）；`scripts/research/t234/`、`src/`、T217 钉死五文件零改动；不推送、不合并、不改 git 配置。
- **如实报告一处边界偏差（已即时 remediated）**：写端探针（`%TEMP%` 下的独立脚本，非入库测试）第二次运行时未重定向 `LOCALAPPDATA`，其两次 `write_anchor` 缺省锚根调用把两批锚与快照共六个文件写进了真实 `%LOCALAPPDATA%\T234\review-anchors\e2e0…-anchor-d-e2e\`（该合成名的目录连同空 `review-anchors` 目录均为该探针当日 00:25:52Z 创建，其下无任何其它内容）。核实内容与时间戳逐秒吻合后，已按确切路径删除该目录与空的 `review-anchors`；`%LOCALAPPDATA%\T234\runs`（既有彩排/证据目录）原样未动。**入库的端到端测试无此问题**：monkeypatch 重定向先于任何工具调用，且断言锚路径在重定向后的根之下。
- 端到端用例以 monkeypatch 重定向 `LOCALAPPDATA` 到 pytest 临时目录后才调 `write` 缺省锚根；`%TEMP%` 下自建的探针目录、父红克隆、runner 克隆均按确切路径删除。
- 不 `import MetaTrader5`、不联网、不 `pip install`、不操作计划任务、不访问生产根、不读真实行情/锁箱/留出段/生产台账；仓库文件无本机绝对路径/账号/服务器名/主机名（父红档命令行路径用占位符）。
- D124：未结束任何非本人启动的进程；仅等待互斥锁与后台段自然完成，未补杀。
- pytest 全部经互斥包装（`%TEMP%\zc-disk\pytest_one.py`、`-p no:cacheprovider`、`PYTHONDONTWRITEBYTECODE=1`）前台串行，一次一个，未跑任务书清单之外的测试文件（端到端对写端的使用是测试内进程行为，非独立 pytest 段）。

## 11. 第二轮补修（2026-12-03，独立评审 `4c1169c` 之后）

本轮只做三件事：闭合 B1（测试侧）、给四道 fail-closed 核补入库负例、按评审订正说明与 docstring。**工具行为零改动**：`scripts/ops/t234_review_anchor.py` 只改了两处 docstring（N8），剥离 docstring 后 AST 与 `4c1169c` 版相同。

### 11.1 B1：端到端用例的模块隔离

- **缺陷**：端到端用例把从钉住提交提取到临时目录的 `t234.*` 导入 `sys.modules` 后不清理——`monkeypatch.delitem` 的撤销只复原被删的旧条目，新导入的不复原。合并态下 `tests/test_t234_runner.py` 在**收集期**就 `from t234 import runner`（仓库版 `t234` 及 6 个子模块共 7 个条目）；端到端例把它们删掉后从提取树重导入，teardown 复原这 7 个，但收集期无人导入过的 `t234.run_fixed` 留在 `sys.modules`——runner 用例进程内 `from t234 import run_fixed` 拿到的是钉住的旧驱动。
- **闭合**：新增可复用夹具 `isolated_t234_modules`——进入时快照 `sys.modules` 里 `t234` 与 `t234.*` 条目及 `sys.path`；退出时删除新增条目、复原被删／被换的条目、`sys.path` 原样复原；随后核对，仍有残留（新增未清、原有未复原、`sys.path` 不等）即 `AssertionError`（pytest 记 teardown error）。清理与核对分开写：清理被移除时由核对报错。端到端用例改为请求该夹具，`sys.path.insert` 与「先删既有条目」直接写在用例体内（不再用 `monkeypatch.syspath_prepend`／`delitem`），`monkeypatch` 只管 `LOCALAPPDATA` 与 `git_blob_sha256`。另加一条夹具自测 `test_isolated_t234_modules_fixture_restores_state`（外层种子夹具按参数序先于被测夹具进入、晚于它退出，在退出段核对「被删的复原、新增的删除、`sys.path` 复原」后自清）——本分支自己的运行里收集期没有 `t234*` 条目，「复原被删」这条路径单靠端到端例走不到。
- **四项验收读数**。合并态副本＝`git archive t234-impl@f771b33`（含写端线、含 `9ef6f1a`）导出的 1203 个文件＋覆盖本分支的工具、测试与本文档；runner 只取 `-k "bind13_writer or test_cross_checkout_resume_crlf_lf or resource"` 命中的 13 条，不跑全文件。

| # | 验收 | 读数 | UTC | 用时 | 等锁 |
|---|---|---|---|---|---|
| 1 | 合并态单会话「锚工具测试文件 → 探针 → runner 13 条」（R2）对「runner 单跑」（R3） | R2：**56 passed**（锚工具 42＋探针 1＋runner 13）；R3：**13 passed, 170 deselected**；13 条判定**逐例相同**（全 PASSED） | R2 05:50:25Z–05:51:08Z；R3 05:51:39Z–05:56:22Z | 15.98s；10.87s | 约 25s；约 270s |
| 2 | 模块来源探针（R2 内，排在锚工具文件之后；临时文件，不入库） | **通过**：端到端例之后 `sys.modules` 的 `t234*` 条目全部来自仓库树 `scripts/research/t234/`、`t234.run_fixed` 不在其中；随后 `from t234 import run_fixed` 的 `__file__` 落在仓库树 | 同 R2 | — | — |
| 3 | 锚工具测试文件仍全绿 | 工作树全文件 **42 passed**（R5；评审时 25，新增 17 项）；合并态副本内同文件 42 passed（R2）；只含 B1 改动的提交 ④ 态 26 passed（R7） | R5 06:04:34Z–06:04:41Z；R7 06:18:24Z–06:19:25Z | 5.43s；4.64s | ≈0s；约 55s |
| 4 | 「移除清理」变异被夹具／断言抓到（R4：合并态副本里把夹具退出段的 5 行清理删掉、核对保留） | **4 failed, 12 passed, 3 errors**。四处抓到：(a) 端到端例 teardown ERROR——夹具核对报「残留 ['t234', 't234.calendar', 't234.gates', 't234.generator', 't234.matcher', 't234.run_fixed', 't234.runner', 't234.stats']、丢失 []、sys.path 有改动」；(b) 探针 FAILED——点名同 8 条非仓库树条目；(c) runner 13 条里 **3 条假红**（`test_cross_band_stop_writes_exactly_one_stop_shard_with_full_resources`：DID NOT RAISE InvalidStop；`test_bind13_writer_canonical_lines_pass_anchor_write_and_check`、`test_bind13_writer_keeps_legacy_noncanonical_snapshot_bytes`：旧驱动落的是非规范行），与单跑 13 过不一致；(d) 夹具自测 teardown ERROR | 05:57:53Z–05:58:09Z | 15.07s | ≈0s |

### 11.2 四道 fail-closed 核的入库负例与变异读数

评审变异表里存活的 M3／M4／M5／M8——四道核在入库测试里没有任何负例，删掉任何一道都全绿。本轮逐道补负例，另补 M7、M10 两条近似等价变异的负例。连续性核、单调性核与类型核只住在 anchors 路径（run_dir 路径的 `attempt_index` 由工具自产恒合法），负例一律伪造锚：先由工具诚实留锚，再就地改写锚内 `resource_rows`。

| 变异 | 单点修改 | 杀它的入库负例 | 变异体副本读数（failed / passed） | 死因 |
|---|---|---|---|---|
| 基准 | 未变异 | ——（端到端例在无 `.git` 的副本里于提取处 `RuntimeError`：1 failed；其余 41 过、0 error） | 1 / 41 | —— |
| M3 | 移除连续性核 | `test_anchor_union_rejects_non_contiguous_attempts`［gap／not-from-zero／gap-high］ | **3 / 38（杀）** | DID NOT RAISE ToolError |
| M4 | 移除单调性核 | `test_anchor_union_rejects_later_anchor_dropping_recorded_attempts`［batch2-seq1／batch2-seq2］ | **2 / 39（杀）** | DID NOT RAISE ToolError |
| M5 | 移除多行 ok 的拒（即静默取首行） | `test_resource_table_rejects_multiple_ok_attempts`［run_dir／anchors］ | **2 / 39（杀）** | DID NOT RAISE ToolError |
| M8 | 移除 `attempt_index` 类型核 | `test_anchor_union_rejects_bad_attempt_index_type`［ok-str／ok-float／ok-negative／ok-true／ok-false／ok-null／failed-str］ | **7 / 34（杀）** | ok-str、ok-null、failed-str：`TypeError`（int 与 str／None 比较）；ok-float：`TypeError`（`range` 收到 float）；ok-negative：落到连续性核的拒点，消息无「attempt_index 非法」；ok-true、ok-false：DID NOT RAISE（与 1／0 同值静默并入） |
| M7 | 并集合并：failed 行恒覆盖、ok 行仅在缺键时写入 | `test_anchor_union_later_anchor_reattributes_unchanged_ok_rows` | **1 / 40（杀）** | 内容未变的 ok 行溯源停在批 1 锚 |
| M10 | 估算取该情景末行的 wall（不看状态） | `test_resource_table_estimate_takes_ok_row_not_last_row` | **1 / 40（杀）** | `396.0 == 5.0`（末行 99.0×4 对 ok 行 1.25×4） |

- **做法**：变异体各为被测工具恰一处文本替换（替换命中数断言为 1、`ast.parse` 通过），在 `%TEMP%` 下的最小副本（工具＋测试文件）里跑测试文件全文件；端到端例在变异体副本里 deselect（副本无对象库）。七个副本由**同一个 pytest 进程**串行跑完（`--import-mode=importlib`），不是七个独立进程——互斥与串行的实质未破，如实记为做法说明。
- **读数（R1，最终入库内容）**：**17 failed, 271 passed, 6 deselected**，21.45s，06:05:58Z–06:08:05Z，等锁约 105s；17 条失败＝上表逐行之和。夹具自测订正前先跑过一遍（05:39:20Z–05:40:22Z，20.54s，等锁约 40s），读数 17／271／6、分布逐条相同。
- 6 个变异体全杀。入库测试 42 项＝评审时 25 项＋本轮 17 项（M3 3、M4 2、M5 2、M8 7、M7 1、M10 1、夹具自测 1）。

### 11.3 未处理项登记（行为取舍，留 codex 与审核②；本轮未改工具任何行为）

- **N5**：`write_anchor` 不拒「同情景多行 ok」，到出表阶段才拒。本轮负例 `test_resource_table_rejects_multiple_ok_attempts[anchors]` 的锚取自工具在只有一行 ok 时所留、再并入第三次尝试的行——**不依赖** `write` 对多行 ok 的取舍；若裁为 `write` 也拒，该例无需改。
- **N6**：同一锚内重复键（如 failed 行与 ok 行都缺 `attempt_index`）不拒、末者静默覆盖。
- **N7**：消息定位——类型核拒点不点行情景；多行 ok 拒点在 anchors 路径不点名锚文件。本轮负例只按现行消息断言（类型核点名锚文件与原值；多行 ok 点名情景、行数与源片名），裁改消息时同步改断言即可。
- **N9**：端到端覆盖面——直接驱动逐块函数而非 `run_batch` 入口；钉住的是 (i)(ii) 之前的旧写端，合并后须在真实合并态上确认现行写端与修后工具的贯通（评审已在合成合并树上补核）。
- **N10**：乱序到达、`sealed_stop` 后恢复都不拒。**自报**：M10 只在「成功片先于失败片发布」的乱序形态下与原实现可区分，杀它的入库负例因此把这一形态写进了测试——它只钉「估算取 ok 行、不取末行」的口径（docstring 已注明），但若 N10 裁为「乱序受控拒」，该例须改为拒断言。是否接受这种钉法，请审核②裁。
- **合入次序**：**本分支不得先于写端线 `t234-impl`（须含 `9ef6f1a`）合入 main**——钉住提交不可达时端到端例在 CI 上是 failed（本轮无 `.git` 副本的读数同此形态：1 failed／41 passed／0 error），不建议改为不可达时跳过；写端线须以保留历史的合并提交入 main（不得 squash／rebase 改写 `9ef6f1a`）。正式启用以实际合入 main 的合并提交及其绿色 CI 为准。

### 11.4 说明与 docstring 订正（评审 N1、N2、N8）

- **N1**：§1 末段加日期勘误（原文保留）——整表输出因 `estimate.note` 改写而不是逐字节不变；行／锚／快照／并集逐字节不变。
- **N2**：§5.1 加日期勘误——archive 副本里的失败是测试体内 `RuntimeError`，pytest 记 failed、0 error。
- **N8**：`_row_from_shard` 的「从首张已核发布片取」改为「从一张已核发布片取……同一情景多次尝试时每张片各取一行，尝试序由调用方按检查点链序编号」；`build_resource_table` 的「出 73 行」改为「`n_expected` 取注册表的情景数（合成夹具 4、真实注册表 73），行数可多于情景数」。只改 docstring。
- **未做**：评审 N3（父红档补一句说明）不在本轮任务书内，未动；评审记录本身不动。

### 11.5 本轮测试读数（全部经互斥包装、前台串行、一次一份、`-p no:cacheprovider`、`PYTHONDONTWRITEBYTECODE=1`；`LOCALAPPDATA` 与 `--basetemp` 一律重定向到 `%TEMP%` 下自建目录）

| 段 | 内容 | UTC（起–止） | 读数 | 用时 | 等锁 |
|---|---|---|---|---|---|
| R1（首跑） | 变异矩阵七副本（夹具自测订正前） | 05:39:20Z–05:40:22Z | 17 failed, 271 passed, 6 deselected | 20.54s | 约 40s |
| R2（第 1 次） | 合并态同会话；探针文件在收集期导入失败——探针自身缺陷：合并态下 `tests/` 是包、模块名为 `tests.<名>`。订正（2026-12-03，主会话，按 codex 合并裁决）：首次来源探针以裸模块名导入而在收集期失败。基点 `93d9600` 已有 `tests/__init__.py`，本分支及合并态均按 `tests.<名>` 导入。 | 05:40:57Z–05:43:42Z | 1 error（收集期，未跑用例） | 3.78s | 约 160s |
| R2（第 2 次） | 同上；探针抓到本轮夹具自测的种子残留（见 11.6） | 05:45:40Z–05:48:28Z | 1 failed, 55 passed | 16.29s | 约 150s |
| **R2** | 合并态同会话：锚工具 42 → 探针 → runner 13 | 05:50:25Z–05:51:08Z | **56 passed** | 15.98s | 约 25s |
| **R3** | 合并态 runner 单跑（`-k` 小集合） | 05:51:39Z–05:56:22Z | **13 passed, 170 deselected** | 10.87s | 约 270s |
| **R4** | 合并态副本＋夹具清理移除 | 05:57:53Z–05:58:09Z | **4 failed, 12 passed, 3 errors** | 15.07s | ≈0s |
| **R5** | 工作树锚工具测试全文件 | 06:04:34Z–06:04:41Z | **42 passed** | 5.43s | ≈0s |
| **R1（终）** | 变异矩阵七副本（最终入库内容） | 06:05:58Z–06:08:05Z | **17 failed, 271 passed, 6 deselected** | 21.45s | 约 105s |
| **R7** | 工作树锚工具测试全文件，提交 ④ 态（只含 B1 改动） | 06:18:24Z–06:19:25Z | **26 passed** | 4.64s | 约 55s |
| N1 探针 | 修前／修后字节级比对（纯标准库脚本，非 pytest；显式锚根） | 05:38:54Z–05:38:55Z | 应相同的 27 项（每情形行／锚文件／manifest 快照／d2 快照／摘要／并集行／并集注册表／并集来源 × 3 情形＋两锚并集 3 项）全同；整表与 CLI 输出各 3 形态均 +212 字节、差异只在 `estimate.note` | ≈1s | — |

守卫三件（`tests/test_repo_hygiene.py`、`tests/test_t209_terminal_guard.py`、`tests/test_t217_static_gate.py`）在本文档定稿后、入库前跑一次；文档不能自载其定稿后的扫描读数，该读数记在提交 ⑥ 的说明与任务报告里。

### 11.6 本轮执行方式与自报

- 只改三个文件：`tests/test_t234_review_anchor.py`、`scripts/ops/t234_review_anchor.py`（两处 docstring）、本文档。`scripts/research/t234/`、`tests/test_t234_runner.py`、T217 钉死五文件、评审记录、父红档零改动；不推送、不合并、不改 git 配置、不建 worktree、不 amend／rebase。
- 合并态副本与变异副本都建在 `%TEMP%` 下自建目录里，用后按确切路径删除。须如实申报的非纯读操作（都只作用于自建副本的私有仓库，未动项目仓库的引用、索引、工作树与配置，未新建任何提交）：副本内 `git init`、写 `objects/info/alternates`（只读借用工作区对象库来解析钉住提交与 `t234-impl` 顶端）、`git update-ref --no-deref HEAD`、`git read-tree HEAD`。
- 未跑 `tests/test_t234_runner.py` 全文件（只跑点名的 13 条）、未跑全量套件、未跑 `--rehearsal`／`--evidence`；未读写真实的 `%LOCALAPPDATA%\T234\`；未读真实行情／锁箱／留出段；未联网、未 `pip install`、未操作计划任务。
- D124：未结束任何进程；单次最长等锁约 270s（R3），全程只等待、未干预。
- **自报**：(a) 本轮新加的夹具自测在首次成形的版本里有缺陷——外层种子夹具退出段只断言不复原、未自清，`t234._b1_sentinel` 被永久留在 `sys.modules`；由模块来源探针在 R2 第 2 次抓到（`module 't234._b1_sentinel' has no attribute '__file__'`），订正为「核对后 `finally` 自清」并以最终内容重跑 R2、R1、R5。这恰是 B1 那一类残留，入库前已闭合。(b) 探针文件自身有两处不精确：第 1 次按裸模块名导入夹具在合并态下失败；探针体多算一级父目录往 `sys.path` 插了 `scripts` 而非 `scripts/research`——R4 里探针的 teardown ERROR（「残留 []、丢失 []、sys.path 有改动」）即由此而来，其 FAILED 判定不受影响（子模块导入走包 `__path__`，R2 的通过判定同样不受影响）。(c) 变异矩阵是单个 pytest 进程串行跑七个副本，不是逐变异体各起一次进程（见 11.2）。(d) 守卫三件读数不在本文档内（见 11.5 末）。
