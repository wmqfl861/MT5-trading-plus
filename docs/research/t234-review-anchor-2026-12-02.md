# T234 跨批外部锚与 §5.2 资源表工具（t234-review-anchor）——说明

- 日期：2026-12-02（分支 `t234-review-anchor`，起点 = main 顶）
- 规格：codex 第十二次绑定裁决（`docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md`）「四条口径的裁决原文」**(c) 跨批外部锚**、**(d) §5.2 机时替换**——附加条款原文即生效。本工具是这两条对**运行方**的执行器与对**独立结果审**的复核器；它**不是** T234 绑定对象（六模块、`run_fixed.py`、方案 v4、签件 v2、评审记录与闭合矩阵一个字节未动）。
- 交付：`scripts/ops/t234_review_anchor.py`（纯标准库，不 import `scripts/research/t234/` 的任何模块——写端格式按 `git show <ref>:scripts/research/t234/run_fixed.py` 与 `runner.py` 只读了解）、`tests/test_t234_review_anchor.py`（父版红 = 整文件收集失败）、本文档、父红档 `docs/reviews/probes/2026-12-02-t234-review-anchor-parent-red.txt`。

## 1. 硬性边界

- **只读运行目录**：三个子命令对运行目录（`<输出根>/<完整提交>-<run_id>/`，正式输出根为 `%LOCALAPPDATA%\T234\runs`）零字节写入——测试以临时树快照（字节 + mtime）逐用例断言。
- **只在锚根之下独占新建**：缺省锚根 `%LOCALAPPDATA%\T234\review-anchors`（缺 `LOCALAPPDATA` 即拒绝，不退临时目录——与写端 `fixed_out_root` 同口径）；锚目录与锚/快照文件一律 `O_EXCL` 语义新建，已存在即拒、绝不覆盖；`resource-table` 与 `check` 零写入。
- 不联网、不连终端、不 `import MetaTrader5`、不读任何真实运行目录；测试全部用临时目录合成的最小运行目录（按写端真实格式手写）。

## 2. 用法

```text
# 每批成功交付后、下一批启动前，运行方执行一次：
python scripts/ops/t234_review_anchor.py write \
    --run-dir "%LOCALAPPDATA%\T234\runs\<完整提交>-<run_id>" \
    --batch <N> --run-commit <合入态完整提交 40 位十六进制> \
    [--anchor-root <目录>] [--repo <仓库>]
# 退出码 0 = 锚与两份快照已落；2 = 受控拒绝（stderr 以 REJECT 开头点名原因）

# 下一批启动前，对上一锚：
python scripts/ops/t234_review_anchor.py check \
    --run-dir <同一运行目录> --anchor <锚文件>
# 两项都成立退出码 0；任一不成立退出码 2 并点名不成立项；只读、零写入

# 第三批交付时：
python scripts/ops/t234_review_anchor.py resource-table \
    --run-dir <运行目录>        # 或 --anchors <锚目录>（读多批锚的并集）
# stdout 第一行 = 资源表规范 JSON 字节；最后一行 = "sha256: <该字节序列的 SHA-256>"
```

`--repo`（可选）把 manifest 里登记的驱动哈希与 `<repo>/scripts/research/t234/run_fixed.py` 原始字节实算 SHA-256 核对，核不上即拒；`--repo` 不给则不做仓库侧核对。`--anchors` 模式读目录内全部 `anchor-batch<N>-<seq>.json`，行按（批，序号）后者为准（原键恢复后由后续批的锚补记）；各锚的 `scenarios_registry` 不一致即拒（混入不同运行的锚亦拒）。

## 3. 锚文件字段表

写入位置 `<anchor-root>/<run_commit>-<run_id>/anchor-batch<N>-<seq>.json`；`seq` 从 1 起、同一批重复留证另起序号——下一序号 = 同运行、同批**有效锚**（可解析且 `tool`/`anchor_schema`/运行身份/批号相符）的既有最大 + 1，原锚字节不变；名字被无关/损坏/异运行文件占用的序号不前进，由独占预检拒绝（绝不覆盖，fail-closed）。文件字节 = UTF-8、规范 JSON（键排序、紧凑分隔、`ensure_ascii=False`）；同目录逐字节快照 `manifest-batch<N>-<seq>.json` 与 `d2-rows-batch<N>-<seq>.jsonl`。

| 字段 | 含义 | 来源 |
|---|---|---|
| `anchor_schema` | 锚结构版本（=1） | 本工具新增（独立结果审据此解析） |
| `tool` | 产出工具名（`t234_review_anchor`） | 本工具新增 |
| `created_utc` | 留锚时刻 | 系统时钟 UTC（`%Y-%m-%dT%H:%M:%SZ`） |
| `batch` | 批号 | `--batch`（正整数） |
| `run_commit` | 合入态完整提交 | 参数（须 40 位十六进制）并核目录名提交段与 manifest `commit` |
| `run_id` | 运行 ID | 取自运行目录名，并核与 manifest `run_id` 一致 |
| `signature_sha256` | 签件 v2 SHA-256 | manifest 登记 `signature_v2_sha256`（缺即拒） |
| `driver_sha256` | 驱动 `run_fixed.py` SHA-256 | manifest 登记 `code_hashes["run_fixed.py"]`（缺即拒，见 §7.2） |
| `checkpoint_lines` | `checkpoint.jsonl` 有效行数 | 非空行计数 |
| `checkpoint_tail_sha256` | 完整尾行规范 JSON 的 SHA-256 | 解析尾行 → 规范重序列化 → SHA-256；并核与落盘尾行字节一致（不一致 = 尾行不是规范 JSON，拒），见 §7.1 |
| `manifest_bytes` / `manifest_sha256` | 当批 `manifest.json` 原始字节长度与 SHA-256 | 运行目录只读 |
| `d2_bytes` / `d2_sha256` | 当批 `d2-rows.jsonl` 原始字节长度与 SHA-256 | 运行目录只读 |
| `resource_rows` | 本批可得资源行（§4） | 已核发布片库存（裁决 (d)） |
| `scenarios_registry` | `{情景: {role, n_stage1, appendable}}` 摘要 | manifest `conditions` 注册表（本工具新增，见 §7.3） |

## 4. 资源行与资源表（裁决 (d)）

行取自**已核发布片**库存——按检查点的认领/发布关系取（每条 release 行须有前驱同名、同摘要的 attest 行，孤立 release 拒；条件/阶段归属取自该 attest 行，**不信文件名**）；取行前逐张发布片核自哈希（去 `sha256` 字段后的规范 ASCII 字节）、登记摘要与片头一致，核不上即拒。每个情景取**原定 `rep=0` 所在的首张片**（检查点链序）；中断或失败保留原尝试（按原键恢复后由后续批的锚补记）。

| 行字段 | 含义 |
|---|---|
| `scenario` / `role` | 情景；角色（manifest 注册表；缺失时回退 rep 输出内记录） |
| `original_key` | 原定键（=0） |
| `source_shard` / `source_sha256` | 来源片名及登记摘要 |
| `wall_seconds` / `peak_tracemalloc_bytes` / `output_bytes` | `meta.resources["0"]` 的实测三项（缺则 null，不填造） |
| `m_nz_by_hypothesis` | 实际 `m_nz`，族按假设列出（键 = 片内 `hypothesis_id` 原值字符串化） |
| `attempt_status` | `ok` / `failed` / `sealed_stop`（按成功记录、资源记录、`meta.failed_reps`、`meta.stop_records` 判，如实列） |
| `attempt_detail` | 非成功尝试的 `error`/`reason` 原文（ok 行为 null） |

`resource-table` 输出：`expected_conditions`（注册表全集，正式 manifest = 73 条）、`rows`（已得行，含 `row_source_anchor` 溯源）、`missing_scenarios`（缺行显式列出，**不得填造**）、`estimate` 与 `inputs`。工期估算按裁决 (d)：

- `first_segment_seconds` = 各情景**完整 rep** 实测秒数 × 各自首段 rep 数（`n_stage1`）之和——只计 `attempt_status == "ok"` 且有实测 `wall_seconds` 的行；被排除的行逐一点名（`excluded_rows_from_estimate` + 原因）。
- `worst_case_seconds` = 首段 + 各可追加负条件（`role=neg` 且 `stage2_reps` 非空）再各 500 次（`extra_reps_per_appendable_neg = 500`）× 该情景实测秒数；可追加负条件清单与个数一并输出（正式注册表应为 42 个——44 个负条件减 `S-3`/`S-4` 两个无追加路径者）。
- `unmeasured_items`：固定开销、核账与落盘**另列**、值为 null——运行目录产物计量不到，不填造。
- 输出为 UTF-8 规范 JSON 字节，并打印该字节序列的 SHA-256 供送审引用。

## 5. `check` 的判定细节

对上一锚，**只读**运行目录：

1. **旧链前缀**：①当前有效行数 ≥ `checkpoint_lines`；②前缀逐行核 prev 链接（首行 `prev="genesis"`，其后每行 `prev` = 前一行规范字节 SHA-256）；③第 `checkpoint_lines` 行的规范 JSON SHA-256 = `checkpoint_tail_sha256`。三项任一不成立 → 打印「旧链前缀不成立：…」。
   - 裁决原文括注「检查点是前驱哈希链，尾行相同即前缀未变」在**只追加**的诚实模型下成立；验收另要求「改动前缀内任一行 → 拒」，单看尾行哈希检不出中间行被改，故实现把括注读作完整要求（行数 + 前缀链逐行 + 尾行哈希）：改中间行会破坏其后一行的 prev 链接，改尾行会被 ③ 拦住。
2. **D2 前缀**：当前 `d2-rows.jsonl` 前 `d2_bytes` 字节的 SHA-256 = `d2_sha256`（追加行不影响前缀；改已有行即拒）。
3. 两项都成立退出码 0，否则 2；当前 manifest 与锚内快照的差异字段作为**信息**打印（`info`，不参与判定）。

## 6. 三批运行手册里的调用位置

按签件 v2 / 方案 v4 的固定三批（批 1 = 44 负条件 + P1；批 2 = P28 先行 + P2–P27；批 3 = A2-1000 单列）：

1. 批 N（N = 1, 2）`run_fixed.py --batch N --run-id <id> --signature-sha256 <哈希>` 退出码 0 且批次完成后：`write --run-dir <运行目录> --batch N --run-commit <合入态提交>`；`check --run-dir <运行目录> --anchor <上一批锚>` 通过后，下一批方可启动。
2. 第三批交付后、移交独立结果审前：`write --batch 3` 留末锚；随后 `resource-table --run-dir <运行目录>`（或 `--anchors <锚目录>` 读三批并集）出 73 行资源表，规范字节与其 SHA-256 一并送审；独立结果审**另存只读副本**（裁决 (c)），复核时用 `check` 与锚内快照重算字段。

## 7. 与裁决原文的逐句对应、实现取舍与已知口径缺口

### 7.1 逐句对应（(c) 跨批外部锚）

| 裁决原文 | 实现 |
|---|---|
| 「每批成功交付后、下一批启动前，由运行方…独占新建一份 UTF-8 JSON 锚」 | `write` 子命令；`O_EXCL` 新建，已存在即拒、绝不覆盖 |
| 「运行目录和仓库之外的 `%LOCALAPPDATA%\T234\review-anchors\<合入态完整提交>-<run_id>\`」 | 缺省锚根同路径（缺 `LOCALAPPDATA` 拒绝）；测试用临时目录覆盖并断言不外写 |
| 「按批号和留存序号命名」 | `anchor-batch<N>-<seq>.json`，`seq` 从 1 起、重复留证另起序号、原锚保留 |
| 「由独立结果审另存只读副本」 | 运行手册位置（§6.2）；工具侧无动作 |
| 「第三批在移交结果审前留锚」 | §6.2 |
| 「每份记录 UTC、批号、完整运行提交、`run_id`、签件和驱动 SHA-256、检查点有效行数、完整尾行规范 JSON 的 SHA-256、当批 `manifest.json` 和 `d2-rows.jsonl` 原始字节的长度与 SHA-256」 | 锚字段表（§3）逐项对应 |
| 「同时保留该版 manifest 和该批账本快照」 | 同目录 `manifest-batch<N>-<seq>.json`、`d2-rows-batch<N>-<seq>.jsonl`，逐字节副本、独占新建 |
| 「下一批对上一锚核旧链前缀和 D2 前缀」 | `check` 子命令（§5） |

### 7.2 逐句对应（(d) §5.2 机时替换）

| 裁决原文 | 实现 |
|---|---|
| 「从每个情景原定 `rep=0` 所在的首张已核发布片取数」 | 已核发布片库存按检查点认领/发布关系取（不信文件名），每情景取链序首张含 `rep=0` 尝试的片；取行前核片自哈希、登记摘要与片头 |
| 「每行列情景、角色、原键、来源片名及摘要、`wall_seconds`、实际 `m_nz`（族按假设列出）、`peak_tracemalloc_bytes`、`output_bytes` 和尝试状态」 | 资源行字段表（§4）逐项对应 |
| 「中断或失败保留原尝试，按原键恢复后补记」 | 行如实记 `failed`/`sealed_stop`；`--anchors` 并集按（批, 序号）后者为准，后续批锚的补记行覆盖旧行 |
| 「首段工期以各情景完整 rep 的实测秒数乘各自首段 rep 数求和」 | `estimate.first_segment_seconds`（只计 `ok` 行，排除名单显式） |
| 「最坏工期再加 42 个可追加负条件各 500 次」 | `worst_case_seconds`；可追加负条件从注册表取（`neg` + `stage2_reps` 非空），个数与清单输出（正式注册表应为 42） |
| 「另列固定开销、核账和落盘」 | `estimate.unmeasured_items` 三项，值为 null——计量不到，不填造 |
| 「随该批锚冻结资源表，第三批交付时补齐 73 行，在独立结果审前定稿」 | 锚内 `resource_rows` 随锚冻结；`resource-table` 在第三批后出全表并打印 SHA-256 |

### 7.3 已知口径缺口与实现取舍（只报告、未自行放宽）

1. **尾行规范 JSON vs 写端落盘字节**：裁决要求锚记「完整尾行规范 JSON 的 SHA-256」并核「与落盘尾行字节一致」。本工具照此实现；但现行写端追加检查点行用 `json.dumps(..., sort_keys=True)` 的**缺省分隔符**（非紧凑），落盘字节不是规范 JSON——正式运行启用前，写端（`_append_intent`/`_append_attest`/`_append_checkpoint`）须改为规范字节落盘，否则 `write` 会在「尾行不是规范 JSON」处受控拒绝。写端改动不在本任务边界内，未动。
2. **驱动哈希的登记位置**：裁决锚记「驱动 SHA-256」，本工具取 manifest 登记 `code_hashes["run_fixed.py"]`（缺任一即拒，照任务书）。现行写端 `build_manifest` 的 `code_hashes` 只登记六个模块、不含驱动——正式运行启用前写端须把驱动哈希补进 manifest 登记，否则 `write` 会在「缺驱动哈希」处受控拒绝。同样未动写端。
3. **锚内新增字段**：`anchor_schema`、`tool`（独立结果审解析用）与 `scenarios_registry`（`resource-table --anchors` 模式须从锚内取得全集/角色/首段 rep 数与可追加标记，否则无法出「73 行 + 缺行显式列出」与工期估算）。裁决 (c) 的字段清单按**最低要求**执行，未删未改任何要求的字段。
4. **`check` 的前缀链逐行核**：见 §5 的理由——验收用例（改前缀内任一行须红）与括注合读的完整实现。
5. **`--batch` 不限 1–3**：固定三批是写端 CLI 的约束；本工具只要求正整数，批号语义交运行方（批次划分核对属写端与审的职责）。
6. **`--run-commit` 接受大小写十六进制**，但随后与目录名提交段（git 产出的小写）严格比对，不符即拒。
7. **序号自增只数同运行的有效锚**：锚目录里名字匹配但内容不是本运行、本批有效锚的文件（无关文件、损坏锚、异运行锚）不推进序号；该名字会被独占预检拒绝并要求运行方人工处置——比"数名字"更 fail-closed，也不会让无关文件把序号推高后静默留下空洞。

## 8. 未做与争议

- 未做写端配套（尾行规范字节落盘、manifest 驱动哈希登记）——属 `scripts/research/t234/` 的改动，被本任务硬边界禁止；正式固定运行启用前须由绑定线处理（§7.3.1/7.3.2）。
- 「42 个可追加负条件」由注册表推导（`neg` + `stage2_reps` 非空），不在工具内硬编码 42；若正式注册表推导数 ≠ 42，输出如实登记推导值，由结果审对裁决原文质证。
- 失败 rep（无成功记录）的 `wall_seconds` 是**部分尝试**的实测，不进工期估算（估算只计完整 `ok` rep）；若结果审认为应按部分实测外推，须另立口径，本工具不替其决定。
- 未提供 `resource-table --out <文件>`：工具保持零写入（除 `write` 的锚与快照），落盘由调用方用 shell 重定向完成，SHA-256 已打印供比对。

## 9. 交付对象哈希（只从 `git show <提交>:<路径>` 原始字节算；字节 = blob 字节数；SHA-256 = 原始字节摘要，已用 `git cat-file -s` 与独立 hashlib 复算双校）

| 对象 | 提交 | 字节 | Git blob ID | 原始字节 SHA-256 |
|---|---|---:|---|---|
| `tests/test_t234_review_anchor.py` | `84f5166`（提交 1，红测前置） | 35,643 | `f7f16d3310b87ed33eafb5ee084846587342f7b1` | `38203f00fcd94dfc3218b24327db443c26c0e2b7a79e4993caac874cabdeeee1` |
| `docs/reviews/probes/2026-12-02-t234-review-anchor-parent-red.txt` | `84f5166`（提交 1） | 3,447 | `c1a64216e4e38cb7ea9af295ea20b18299edbe01` | `4c40adbee9548e623e551853e4cf4d8e3da0815d2ecbb3bb2bf92446af643f77` |
| `scripts/ops/t234_review_anchor.py` | `8c5a170`（提交 2，实现） | 41,049 | `90b9c8aa132b9242e6ff7b22efda8000a482369c` | `9f86f15924687b02cec8d1682b8229c8b9702d0b95df40765d602f1ab0f663b9` |
| 本文档 | 提交 3（哈希不便写在其自身内部） | — | 见分支顶：`git rev-parse t234-review-anchor:docs/research/t234-review-anchor-2026-12-02.md` | 同对象字节实算 |

三个提交：起点 = main 顶 `2ffc002a9fde5eb903ad52a4f4903a921e9d9146`；提交 1 `84f5166`（测试 + 父红档）、提交 2 `8c5a170`（实现）、提交 3（本文档）。绿跑成绩：互斥包装前台串行一次，`tests/test_t234_review_anchor.py tests/test_t209_terminal_guard.py tests/test_t217_static_gate.py tests/test_repo_hygiene.py` = **101 passed / 3 skipped / 0 failed**（35.87s；3 skipped 为 T217 的本机 ruff 缺席既有跳过）；父版红（`2ffc002` 上同测试文件）= 整文件收集失败 1 error（见父红档）。D125：`rg -l -F -- 't234_review_anchor' tests/` 仅命中本工具自己的测试文件（`write_anchor` 另三处命中为既有 `scripts/ledger_anchor.py` 的同名函数，非本模块引用）。
