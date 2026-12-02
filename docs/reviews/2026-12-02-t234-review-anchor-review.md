# 2026-12-02 · 评审：T234 跨批外部锚与 §5.2 资源表工具（`t234-review-anchor` 分支，顶 `38e396f`）——独立评审人 D62：Spec／Quality 双栏**均通过，无阻断**；实现者自报的两处写端口径缺口到 `t234-impl@ec9ce81` 源码核实**均属实**，转为 T234 写端后续项

- **评审人**：D62（独立评审，未参与该工具实现）。
- **时间**：2026-12-02，系统时钟 UTC（`date -u` 取读，起约 21:36Z）。
- **依据**：① codex 第十二次绑定裁决 `docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md`「四条口径的裁决原文」**(c) 跨批外部锚**、**(d) §5.2 机时替换**（附加条款原文即生效）；② 实现者说明 `docs/research/t234-review-anchor-2026-12-02.md`（逐句对应表、哈希表、自报口径缺口）；③ T234 写端源码 `git show ec9ce81:scripts/research/t234/run_fixed.py` 与 `…/runner.py`（只读，了解运行目录真实落盘格式）；④ 评审任务书。
- **对象**：相对合并基 main `2ffc002` 恰新增 4 个文件——`scripts/ops/t234_review_anchor.py`（`write`/`check`/`resource-table` 三子命令）、`tests/test_t234_review_anchor.py`、父红档 `docs/reviews/probes/2026-12-02-t234-review-anchor-parent-red.txt`、说明文档。
- **基线核对**：`git rev-parse --short HEAD` = `38e396f`（提交链 `84f5166` 测试+父红档 → `8c5a170` 工具 → `38e396f` 说明）；`git status --porcelain` 为空；`git diff --name-status 2ffc002 38e396f` 恰 4 项、全部为 A（新增），共 1841 行插入——`scripts/research/t234/`、`src/`、T217 钉死五文件、方案 v4、签件 v2 零改动成立。
- **方式**：只读代码；测试经互斥包装（`%TEMP%\zc-disk\pytest_one.py`，`<venv>\Scripts\python.exe`，`-p no:cacheprovider`，`PYTHONDONTWRITEBYTECODE=1`）前台串行一次一批；自写对抗探针（纯标准库，`python -I -B -X utf8`，脚本与数据分目录，全部合成运行目录）；父红在 `git archive 2ffc002` 临时副本复跑。未读任何真实运行目录或真实锚根。

## 结论

**一句话**：该工具对裁决 (c)(d) 两条附加条款逐句有着落、字段齐全不删不改、检查点前缀与 D2 前缀判定在全部对抗形态下表现正确且零写入，父红成立、绿跑 101 passed / 3 skipped、自写探针 72 项全过，**两栏均通过、无阻断**；两处写端口径缺口核实属实，均不在本分支修，转写端后续项。

| 栏 | 结论 | 要点 |
|---|---|---|
| Spec 栏 | **通过** | (c)(d) 逐句对照见 §一；锚字段 12 项裁决要求全部落点、新增三字段纯加法；`check` 六态全对；资源表 73 行/42 可追加负条件与源码注册表推导一致；写入只在锚根之下、缺 `LOCALAPPDATA` 受控拒 |
| Quality 栏 | **通过** | 父红复核成立（§二）；对抗探针 72 项全过（§三）；纯标准库、fail-closed、测试确定性成立；4 个文件无本机绝对路径/账号/主机名；3 项非阻断备案 + 1 项建议（§四、§五） |

**阻断清单**：无。

## 一、Spec 逐句对照表

### (c) 跨批外部锚

| 裁决原文（拆句） | 落点（文件:行） | 证据 | 结论 |
|---|---|---|---|
| 「每批成功交付后、下一批启动前，由运行方……独占新建一份 UTF-8 JSON 锚」 | 工具 `write_anchor`（`scripts/ops/t234_review_anchor.py` L496–597；独占预检 L576–578、`open(path,"xb")` L582、冲突回滚 L585–589） | 探针 P1.3/P1.4/P1.6（同名目标拒绝且零覆盖零写入）；测试 `test_write_refuses_existing_target_and_overwrites_nothing`（锚名/manifest 快照名/d2 快照名三种占用逐一拒） | 符合（UTF-8 规范 JSON、`O_EXCL` 语义、绝不覆盖） |
| 「运行目录和仓库之外的 `%LOCALAPPDATA%\T234\review-anchors\<合入态完整提交>-<run_id>\`」 | `default_anchor_root` L135–142（缺 `LOCALAPPDATA` 即拒，不退临时目录）；锚目录名 L547 | 探针 P7.1（缺环境变量退出码 2 + REJECT）、P7.2（缺省锚根落点逐段相符）、P4.2（写入全部在锚根之下）；测试 `test_default_anchor_root_from_localappdata`、`test_all_writes_confined_to_anchor_root` | 符合；备案一处：锚根内**预植目录联接**会被写穿（见 §三 P4.6、§四 争议 2，非阻断） |
| 「按批号和留存序号命名」 | `anchor-batch<N>-<seq>.json`，seq 三位零填充（L549）；`_next_seq` L471–479 | 探针 P1.1（第二次留证 seq 1→2）、P1.2（原锚字节与 mtime 不变）、P1.7（批 2 独立从 001 起）；测试 `test_write_same_batch_again_new_seq_keeps_original_bytes` | 符合 |
| 「由独立结果审另存只读副本」/「第三批在移交结果审前留锚」 | 说明 §6.2 运行手册位置（流程条款，工具侧无动作） | 说明文档 §6 | 符合（属流程约定） |
| 「每份记录 UTC、批号、完整运行提交、`run_id`、签件和驱动 SHA-256、检查点有效行数、**完整尾行规范 JSON 的 SHA-256**、当批 `manifest.json` 和 `d2-rows.jsonl` 原始字节的长度与 SHA-256」 | 锚字段 L550–568：`created_utc`/`batch`/`run_commit`/`run_id`/`signature_sha256`/`driver_sha256`/`checkpoint_lines`/`checkpoint_tail_sha256`/`manifest_bytes`/`manifest_sha256`/`d2_bytes`/`d2_sha256`；身份三方核（参数↔目录名↔manifest）L500–519；缺签件/缺驱动哈希拒 L482–493 | 探针 P1 + P3.3a–3d（各拒点）；测试 `test_write_produces_anchor_and_snapshots_fields_recomputable`（逐字段独立标准库复算：尾行规范 SHA、manifest/d2 字节长度与 SHA、UTC 形制）；实现者新增 `anchor_schema`/`tool`/`scenarios_registry` 三字段经比对为**纯加法**，裁决要求的 12 项无一删改 | 符合 |
| 「同时保留该版 manifest 和该批账本快照，以便以后复算」 | L571–575：同目录 `manifest-batch<N>-<seq>.json`、`d2-rows-batch<N>-<seq>.jsonl` 逐字节副本 | 测试断言快照 `read_bytes()` 与原件逐字节相同；探针 P1.2/P1.4 | 符合 |
| 「下一批对上一锚核旧链前缀和 D2 前缀」 | `check_anchor` L640–696：①行数不回退 + 前缀逐行 prev 链接（首行 `genesis`）+ 第 N 行规范 JSON SHA = 锚记（L659–678）；②`d2-rows.jsonl` 前 `d2_bytes` 字节 SHA 不变（L679–692）；manifest 差异只作信息（L693、`_manifest_diff_info` L603–637） | 探针 P2 八态全对（§三）；测试五个 check 用例；裁决括注「尾行相同即前缀未变」被读作完整要求（行数+逐行链+尾行哈希）——**比字面更严**，恰好把验收要求的「改前缀内任一行须红」补上（改中间行破坏其后一行的 prev 链接） | 符合；纯空白改写前缀行（内容不变）不红的口径见 §四 争议 1 |
| 「重复留证另起序号，保留原锚」 | `_counted_anchor_seq` L447–468（只数同运行同批**有效锚**）+ 独占预检 | 探针 P1.1–P1.6 | 符合；序号 fail-closed 语义见 §四 争议 5 |

### (d) §5.2 机时替换

| 裁决原文（拆句） | 落点 | 证据 | 结论 |
|---|---|---|---|
| 「从每个情景原定 `rep=0` 所在的首张已核发布片取数」 | `collect_resource_rows` L402–424：已核库存按检查点 attest/release 关系取（**不信文件名**；孤立 release 拒、重复发布行摘要不符拒，L207–256）；逐张核片自哈希（去 `sha256` 字段规范 ASCII 字节）、登记摘要与片头一致（`load_verified_shard` L295–323）；每情景取链序**首张含 rep=0 尝试**的片（`_rep0_attempt` L335–355；首张不含 rep0 则看下一张） | 探针 P5.1（未发布诱饵片 wall=99.0 不采，取到的是首张已核发布片 2.5）、P3.3i–3l（孤立 release/重复发布摘要不符/片自哈希不符/错认领四态）；测试 `test_rows_only_from_released_shards` | 符合 |
| 「每行列情景、角色、原键、来源片名及摘要、`wall_seconds`、实际 `m_nz`（族按假设列出）、`peak_tracemalloc_bytes`、`output_bytes` 和尝试状态」 | `_row_from_shard` L358–399：11 字段（裁决 9 项 + `attempt_detail` 附加；`m_nz_by_hypothesis` 按片内 `hypothesis_id` 原值字符串化分列） | 测试 `test_write_produces_anchor_and_snapshots_fields_recomputable`（ok/failed/sealed_stop 三种行的字段逐项断言）；探针 P1 同口径复核 | 符合 |
| 「中断或失败保留原尝试，按原键恢复后补记」 | 行如实记 `failed`/`sealed_stop`（含 `error`/`reason` 原文）；`--anchors` 并集按（批, 序号）后者为准（`_rows_from_anchors` L702–741） | 探针 P5.13（批 2 补记行覆盖批 1，`row_source_anchor` 溯源正确）；测试 `test_resource_table_from_anchors_union` | 符合 |
| 「随该批锚冻结资源表」 | 锚内 `resource_rows` 随锚落盘冻结（L563） | 测试与探针 P1 | 符合 |
| 「第三批交付时补齐 73 行，在独立结果审前定稿」 | `build_resource_table` L744–828：`expected_conditions` 取注册表全集（73 条来自 manifest `conditions`，不硬编码）；缺行显式列出（L779），**不填造** | 探针 P5.2/P5.3（合成 73 条注册表 → `n_expected=73`、缺行数恰为 73−已得且与已得无交）；测试 `test_resource_table_missing_rows_explicit` | 符合 |
| 「首段工期以各情景完整 rep 的实测秒数乘各自首段 rep 数求和」 | `first_segment_seconds` = Σ(ok 行 `wall_seconds` × 注册表 `n_stage1`)（L781–794）；非 ok 行/缺实测的行逐一点名排除（L785–793） | 探针 P5.4（独立复算 1875.0 = 1.25×500 + 2.5×500 逐位一致）、P5.7（failed/sealed_stop 两行排除点名）；测试 `test_resource_table_estimates` | 符合 |
| 「最坏工期再加 42 个可追加负条件各 500 次」 | `worst_case_seconds` = 首段 + Σ(可追加负 ok 行 wall × 500)（L795–799，`EXTRA_REPS_PER_APPENDABLE_NEG=500` L70）；可追加负 = 注册表 `role=neg` 且 `stage2_reps` 非空**推导**，个数与清单一并输出 | 探针 P5.5/P5.6（复算一致、清单输出）；源码核对：`generator.py` 注册表负条件恰 44（N0 4、S 4、N1 6、N2 8、N3 3、N4 8、C1 2、C2 3、H 4、H12 2），`appendable=m>=6` 使 S-3/S-4 不可追加、其余 42 个 `stage2_reps` 非空（`runner.py` `rep_range` L1221–1235：neg 且 appendable 的 stage2 = range(n1, 2·n1)）——与裁决「42 个」一致；工具不硬编码 42，推导值≠42 时如实登记由结果审对质（说明 §8） | 符合 |
| 「另列固定开销、核账和落盘」 | `unmeasured_items` 三项 null（L809–811） | 探针 P5.8；测试同 | 符合（计量不到不填造） |
| 「完整 rep 耗时已含本族全部假设」等收尾句 | 工具不触种子/预算/门槛/追加规则；输出 `note` 声明估算口径；签件 v2 既有排程记录未动 | 全分支 diff 仅 4 新文件 | 符合 |

### 写入范围（任务书 A 特别核第 4 点）

- 只在锚根之下：探针 P4.1（带 `..` 的相对路径参数）、P4.2（落点清单全部在锚根）、P4.4（绝对路径参数）；测试 `test_all_writes_confined_to_anchor_root`（临时树快照含 mtime）。
- 缺省锚根 `%LOCALAPPDATA%\T234\review-anchors`：探针 P7.2；缺环境变量受控拒、不退临时目录：探针 P7.1、测试 `test_default_anchor_root_from_localappdata`。

## 二、父红复核

- 方式：`git archive 2ffc002` 解包到 `%TEMP%` 全新目录，把 `tests/test_t234_review_anchor.py`（分支顶版本）拷入其 `tests/`，经互斥包装前台跑单文件。
- 结果：**`1 error during collection`（0.87s）**——`ImportError`，失败点 = 测试文件第 48 行的顶层加载守卫（被测模块 `scripts/ops/t234_review_anchor.py` 在父提交不存在），`Interrupted: 1 error during collection`。
- 与父红档（`docs/reviews/probes/2026-12-02-t234-review-anchor-parent-red.txt`：等锁约 855s 后 0.82s 收集失败、同一失败点）**一致**（耗时差异为自然抖动）。父红成立。

## 三、对抗探针（自写，纯标准库，全部合成运行目录）

脚本置于 `%TEMP%` 自建目录，数据另建目录；按 `t234-impl@ec9ce81` 落盘格式手写合成运行目录（检查点 intent→attest→release 行、prev 链、分片自哈希、manifest 身份与注册表、d2-rows 行），注册表合成 73 条（44 负条件其中 42 可追加、P1–P28、A2-1000）。**72 项全部 PASS**，要点：

| 组 | 内容 | 结果 |
|---|---|---|
| P1 写入语义 | 同运行两次 `write`：seq 1→2、原锚字节+mtime 不变；同名目标（内容不同）拒绝且零覆盖零写入；批 2 序号独立从 001 起 | 全过 |
| P2 `check` 八态 | 未动→pass；末尾追加合法新行→pass；改前缀内任一行（行数不变）→fail（prev 链断裂点名行号）；截去尾行→fail（行数回退）；换尾行→fail（第 N 行规范 SHA ≠ 锚记）；改 D2 前缀内已有行→fail；D2 末尾追加→pass；D2 截短于锚记前缀→fail。**每态下 `check` 对运行目录与锚目录均零写入**（字节+mtime+清单前后对照）；CLI 层 fail 退出码 2 且 stdout 点名 | 全过 |
| P3 拒绝面 | 缺签件；缺驱动哈希（`code_hashes` 无 `run_fixed.py`）；manifest run_id/commit 与目录名或参数不符；尾行非规范 JSON；`--run-commit` 非 40 位十六进制（短/非十六进制/41 位/空/大写对小写目录）；`--repo` 驱动字节核不上（相符则接受）；孤立 release；重复发布行摘要不符；已核发布片自哈希不符；认领行条件与片头不一致（观测：不产生错行、真实情景行如实缺、`resource-table` 显式列缺）。CLI 拒绝退出码 2、stderr 以 REJECT 开头 | 全过 |
| P4 路径与包含 | 带 `..` 的相对路径参数→接受且落点全在锚根；目录名 run_id 段为 `..` 拒绝（解析层）；run_id 分隔符/`.`/`..` 拒绝；绝对路径参数正常；预置无关联接不被选中。**备案发现 P4.6**：预植名为 `<commit>-<run_id>` 的目录联接会被写穿到锚根之外（3 个文件）——见 §四 争议 2 | 过（含备案） |
| P5 资源表 | 诱饵片不采；首张已核发布片正确选中；73 行与缺行显式列出；首段/最坏公式独立复算逐位一致；排除行点名；固定开销/核账/落盘 null；CLI 退出码 0/2；首行规范 JSON 且 `sha256:` 行可复算；`--anchors` 多批并集按（批,序号）后者为准；异注册表锚混入拒绝 | 全过 |
| P6 幂等 | 同输入两次 `resource-table` 同秒内逐字节相同；**跨 1.3s 两次输出差异仅 `created_utc` 一个字段**（实现未声明跨秒幂等）——见 §四 争议 4 | 过（观测） |
| P7 缺省锚根 | 缺 `LOCALAPPDATA` 受控拒；缺省锚根逐段相符（含 batch=9 可用，自报④口径） | 全过 |
| P8 异常形态备案 | 锚根路径是文件 → `FileExistsError` 未受控（退出码 1）；`--anchors` 目录不存在 → `FileNotFoundError` 未受控；锚名被目录占用 → `PermissionError` 未受控——三者均 fail-closed 零写入零覆盖，但违反「REJECT+退出码 2」契约，见 §四 争议 3；锚缺字段受控拒 | 过（备案） |

## 四、争议裁定（含实现说明自报 6 条逐条回应）

| # | 争议 | 裁定 | 理由 |
|---|---|---|---|
| 1 | `check` 前缀核为**内容级**（解析后规范重序列化），非字节级：前缀行纯空白改写（JSON 内容不变）不红（探针 P2 2i） | **非阻断** | 写端现行落盘本就不是规范字节（见 §五 写端后续项①），字节级核会把真实历史行全判红；prev 链本身按规范字节计算，内容级核与链语义一致；「改前缀内任一行」在诚实模型下指内容改。若写端将来改规范字节落盘，可收紧为字节级（完善建议，不阻断） |
| 2 | 锚根内预植名为 `<commit>-<run_id>` 的目录联接/符号链接 → 写穿锚根之外（探针 P4.6） | **非阻断**（备案） | 需要先在锚根（运行方/审控制区）预植 reparse 点；工具自己构造的路径无遍历分量（commit 40 位十六进制、run_id 白名单）。完善建议：锚目录已存在时 `lstat` 拒符号链接/联接 |
| 3 | 三种 OSError 未受控：锚名被目录占用（`PermissionError`）、锚根路径是文件（`FileExistsError`）、`--anchors` 目录缺失（`FileNotFoundError`）→ traceback、退出码 1，非「REJECT+2」 | **非阻断** | 三者均 fail-closed（零写入、零覆盖），且属运行方误操作形态而非账本篡改形态；文档的退出码 2 契约承诺的是受控拒路径。建议统一包成 `ToolError` |
| 4 | `resource-table` 跨秒输出不同（`created_utc` 进表体；同秒两次逐字节相同，跨 1.3s 差一个字段） | **非阻断** | 实现从未声明跨秒幂等（说明 §8 明言无 `--out`、落盘由调用方重定向）；后果只是送审引用的 SHA-256 必须与具体输出字节一同固定——操作纪律而非缺陷。建议文档注明或把 `created_utc` 挪出表体 |
| 5 | 自报③ 锚内新增 `anchor_schema`/`tool`/`scenarios_registry` 三字段 | **正确，采纳** | 纯加法（§一已比对）；`scenarios_registry` 是 `--anchors` 模式出「73 行+缺行显式」与工期估算的必要输入；裁决字段清单按最低要求读是合理解读 |
| 6 | 自报① 尾行非规范 JSON 即拒（裁决只要求锚记规范 SHA，未明文要求落盘字节=规范字节） | **非阻断，方向正确** | 与评审任务书拒绝面清单（「尾行不是规范 JSON」）一致，fail-closed；代价是现行写端产物必被拒——这正是写端后续项①的内容，不是本工具缺陷 |
| 7 | 自报④ `--batch` 不限 1–3 | **非阻断，可接受** | 固定三批是写端 CLI 的约束；批次语义核对属写端与结果审职责；错批会在 `check`/`--anchors` 异运行拒绝与对账时暴露 |
| 8 | 自报⑤ `--run-commit` 接受大小写但与目录名（git 小写）严格比对 | **正确** | 探针 P3 3f5 证实大写即拒；git 产出小写，严格比对是 fail-closed |
| 9 | 自报⑥ 序号自增只数有效锚、占用名不推进序号由独占预检拒 | **正确** | 比数名字更 fail-closed：损坏/异运行同名文件不会把序号推高后留下静默空洞；代价是占用序号须人工处置，方向正确 |
| 10 | 自报② 两处写端口径缺口 | **均属实**，转写端后续项 | 见 §五源码核实 |
| 11 | `check` 不核锚身份字段（`tool`/`anchor_schema`/批号/运行身份），只要求四个判定字段存在 | **非阻断** | 判定字段（行数/尾行 SHA/D2 前缀 SHA）已把锚绑定到具体运行内容，异运行锚不可能 pass（fail 方向安全）。建议 tighten：`check` 也核 `tool`/`anchor_schema` |
| 12 | `write` 的锚+两份快照非整体原子（异常路径有半写回滚 L585–589；进程级中断无回滚） | **非阻断**（备案） | 半套证据的下一次 `write` 因独占预检另起序号或拒绝，绝不覆盖；缺快照只影响 `check` 的 manifest 差异**信息**栏（`check` 判定不依赖快照），`resource-table --anchors` 用锚内数据仍可用 |

## 五、阻断/非阻断清单（含写端两条后续项的核实结论）

**阻断**：无。

**非阻断（本工具侧完善建议）**：§四 争议 1（check 字节级收紧——以写端规范字节落盘为前提）、争议 2（锚目录存在时拒 reparse 点）、争议 3（OSError 包成受控拒）、争议 4（`created_utc` 口径注明）、争议 11（`check` 核 `tool`/`anchor_schema`）、争议 12（备案）。

**T234 写端后续项（不在本分支修；写端改动动绑定对象，另走轮次与绑定）**：

1. **检查点行规范字节落盘**——核实结论：**属实**。`run_fixed.py` 的 `_append_intent`（L295）、`_append_attest`（L515）、`_append_checkpoint`（L683）落盘用 `json.dumps(line, ensure_ascii=False, sort_keys=True)` **缺省分隔符**（非紧凑），而 prev 链按 `_canonical_line`（紧凑规范字节，L279–282）计算——落盘字节不是规范 JSON。工具 `write` 在「尾行重序列化 SHA ≠ 落盘尾行字节」处受控拒（探针 P3 3e），**拒绝行为正确**（裁决要求锚记「完整尾行规范 JSON 的 SHA-256」且验收要求尾行非规范即拒）。正式固定运行启用前，写端三处（及 d2 行 L1050 一并考虑）须改规范字节落盘，否则锚工具对真实运行目录不可用。
2. **manifest 补登记驱动哈希（含口味与行尾协调）**——核实结论：**属实**。`runner.py` `_module_hashes`（L91–99）只登记 `MODULE_NAMES = (calendar, generator, matcher, stats, gates, runner)` 六模块（L42），`build_manifest` 的 `code_hashes`（L1729）不含 `run_fixed.py`——工具按验收要求「缺驱动哈希即拒」（探针 P3 3b），**拒绝行为正确**。补登记时须同时定两件事：① **哈希口味**：现行 `code_hashes` 语义是 git blob 原始字节（`git_blob_sha256`），而工具 `--repo` 侧是工作树文件原始字节实算（工具 L522–527）；驱动 blob 为纯 LF（已核 0 个 CR），仓库 `.gitattributes` **未钉** `scripts/research/t234/` 路径且 `core.autocrlf=true`——检出即 CRLF 化，工作树字节 ≠ blob 字节，工具会对诚实运行误拒（仓库史上有同类前例，见 `.gitattributes` 头注）。须钉 `eol=lf` 或统一为工作树字节口味并两侧对齐。② 登记 后工具侧无须改码即通。

## 六、测试读数与用时（全部经互斥包装、前台串行、一次一批；`-p no:cacheprovider`）

| 批 | 内容 | 读数 | 用时 | 等锁 |
|---|---|---|---|---|
| 1 | `tests/test_t234_review_anchor.py`（工作树） | **21 passed** | 2.71s | 约 405–450s |
| 2 | `tests/test_t209_terminal_guard.py tests/test_t217_static_gate.py tests/test_repo_hygiene.py` | **80 passed, 3 skipped**（3 skipped = T217 本机 ruff 缺席既有跳过） | 34.14s | ≥720s（工具 600s 上限转后台后自然完成，未干预） |
| 3 | 父红复核（`git archive 2ffc002` 副本 + 拷入测试文件） | **1 error during collection**（0 collected，ImportError @ 测试 L48） | 0.87s | 约 100 分钟（调用被转后台，包装日志被管道截断，读数为发起至完成的约数） |

- 两批绿合计 **101 passed / 3 skipped / 0 failed**，与实现说明自报逐项一致。
- **D125**：`rg -l -F -- 't234_review_anchor' tests/` → 仅 `tests/test_t234_review_anchor.py`；`rg -l -F -- 'resource_table' tests/` → 同上仅此一份；`rg -l -F -- 'write_anchor' tests/` → 4 份，除本工具测试外另三份（`test_iterate_claims_anchor.py`、`test_ledger_anchor.py`、`test_research_ledger.py`）命中的是**既有 `scripts/ledger_anchor.py` 的同名函数**（`def write_anchor` 在其 L503），三份测试经模块加载器引用 `ledger_anchor`，与本工具互不引用（`rg 'ledger_anchor'` 对工具与其测试零命中）。与实现者清单核对**一致**。

## 七、哈希表（只从 `git show <提交>:<路径>` 原始字节算；字节经 `git cat-file -s` 双校；四对象的分支顶 blob 与入库提交 blob 逐一相同）

| 对象 | 提交 | 字节 | Git blob ID | 原始字节 SHA-256 |
|---|---|---:|---|---|
| `tests/test_t234_review_anchor.py` | `84f5166` | 35,643 | `f7f16d3310b87ed33eafb5ee084846587342f7b1` | `38203f00fcd94dfc3218b24327db443c26c0e2b7a79e4993caac874cabdeeee1` |
| `docs/reviews/probes/2026-12-02-t234-review-anchor-parent-red.txt` | `84f5166` | 3,447 | `c1a64216e4e38cb7ea9af295ea20b18299edbe01` | `4c40adbee9548e623e551853e4cf4d8e3da0815d2ecbb3bb2bf92446af643f77` |
| `scripts/ops/t234_review_anchor.py` | `8c5a170` | 41,049 | `90b9c8aa132b9242e6ff7b22efda8000a482369c` | `9f86f15924687b02cec8d1682b8229c8b9702d0b95df40765d602f1ab0f663b9` |
| `docs/research/t234-review-anchor-2026-12-02.md` | `38e396f` | 17,412 | `95f08187a72a4918c8ec5b67fe5867244612453d` | `eb4947162513e7e4d64917aef328b49a50137413cdf0331f7594f07b1367c002` |

前三行与实现说明 §9 自报逐项一致；第四行（说明文档）系其自报无法写入自身的部分，本评审补齐。

## 八、执行过的命令与越界声明

- 基线：`git rev-parse --short HEAD`、`git status --porcelain`、`git diff --stat/--name-status 2ffc002 38e396f`、`git log --oneline`。
- 依据读取：Read 工具读裁决/说明/工具/测试/父红档；`git show ec9ce81:scripts/research/t234/{run_fixed.py,runner.py,generator.py}` 输出存入 `%TEMP%` 自建目录供只读分析（字节数与裁决表核对一致：115,043 / 95,563）；`grep/sed` 仅筛上述副本。
- 测试：三批均经互斥包装 `%TEMP%\zc-disk\pytest_one.py`（`<venv>` 的 python，`PYTHONDONTWRITEBYTECODE=1`，`-p no:cacheprovider -q`），前台串行、一次一批；批 2/批 3 因超过工具单次前台时限被自动转后台，均等待自然完成、未干预、未终止任何进程。
- 父红：`git archive 2ffc002` 解包到 `%TEMP%` 全新目录，拷入测试文件后在副本目录跑批 3。
- 探针：自写两脚本（主探针 72 项 + 幂等观测）置于 `%TEMP%` 自建目录，`python -I -B -X utf8` 运行，全部合成运行目录与合成锚根（锚根以参数传入临时目录覆盖）；目录联接用 `cmd /c mklink /J` 在合成锚根内制造；结束时只删自建的 `%TEMP%` 目录。
- 检索与哈希：`rg -l -F` 三关键词（D125）；`git rev-parse <提交>:<路径>`、`git cat-file -s`、`git show` 原始字节 + 标准 `hashlib` 独立复算哈希表；`.gitattributes`/`git config core.autocrlf` 读(repo 内配置)。
- 入库：本分支只新增本评审记录一份文件并提交（`git add` 仅此文件），提交说明只写该文件内容；不推送、不合并、不改其它文件、不改 git 配置。
- **越界声明：无。** 未读真实运行目录、真实锚根、真实 tick/行情/锁箱/留出段/生产台账；未访问生产根；未连终端、未 `import MetaTrader5`、未联网、未 `pip install`、未操作计划任务；未结束任何非本人启动的进程；工作树除本评审记录外零改动。
