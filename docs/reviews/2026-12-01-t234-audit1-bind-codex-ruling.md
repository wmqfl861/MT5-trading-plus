# 2026-12-01 · 裁决：T234 审核点 ① 的绑定——对 `7b35af1` **不签**（整数键去重、清单的失败归属、续算覆盖与停止规则、运行入口的细节）；重绑后的固定运行指令（codex，`gpt-6.2-astra`，reasoning max）

- **触发**：第三轮有条件签的条件（F7、provenance）落实后，主会话请 codex 把签出绑定到最终提交。
- **审核基线**：分支 `t234-impl` 的 `7b35af1`；签件 v2 12,715 字节，SHA-256 `0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af`（与 `c75a4da` 逐字节一致；Git blob 对象 `9c951724…`）。审核期间分支前移到 `41694ab`。
- **方式**：`codex exec`，只读。下面是裁决原文（本机路径已去掉），之后是主会话按裁决做的事。
- **关系**：续 `docs/reviews/2026-12-01-t234-audit1-round3-codex-ruling.md`。

## 裁决原文

**审核点①对 `7b35af1` 的统计定义最终绑定仍不签，固定运行暂缓。** 第三轮指出的 500／1,000 条误放行已堵住，但整数键去重仍未完全落实，分片清单会把其他分片的成功 rep 计为失败，原键续算还可能覆盖已封存的成功记录。

| 核对项 | 裁定 | 在 `7b35af1` 上的证据 |
|---|---|---|
| 提交与签件身份 | 已核定 | 完整提交为 `7b35af13eb4ed775a86c14ec569d75bb2adcb320`。签件 v2 共 **12,715 字节**，原始内容 SHA-256 为 **`0438352411ef911e7e672c46dcad24281ea74671bb7f7c51b7154a763d3586af`**，Git blob 对象 ID 为 `9c95172456dcf0c7bdf693cbc6b1fe7b6a04900d`。它与第三轮 `c75a4da` 逐字节一致。题述 `7b13095e…` 可追溯到 `0e62d5f` 的早期 v2，当时为 11,914 字节。 |
| F7 数量交叉核与双向用例 | 通过 | `gates.py` 第 349–367 行在数量不符时给出 `INCOMPLETE / rep_keys_mismatch_records`。`test_rep_keys_mismatch_records_intercepted` 对 500 条记录配 1,000 键、1,000 条记录配 500 键分别断言了这两个字段。阶段二夹具已改为 `[220:500]`。S8 也有独立判别用例，逐条拒绝为真、族级未拒 h1 时，转换结果为 `False`。 |
| F7 整数键规范化 | **未完全落实** | `gates.py` 第 350 行构造 `keys = sorted(int(k) for k in rep_keys)`，第 351 行却用 `set(rep_keys)` 去重。500 条记录配 `[0, "0", *range(2, 500)]` 时，原始键有 500 个不同值，整数键只有 499 个。该输入最终仍被拦截，但原因是 `rep_keys_not_a_full_stage`，漏判了 `duplicate_rep_keys`。去重应使用 `set(keys)`。`merge_shards` 和 `resume_plan` 在读取记录键时有 `int` 转换，`write_shard` 的 `sorted(records)` 则依赖调用方已经提供整数键。 |
| F7 哈希与说明 | 运行时哈希口径通过，说明未对齐 | 六模块当前值全部与实现说明 §1 的模块表一致。`_module_hashes()` 和 `build_manifest()` 从模块所在仓库的 `HEAD` blob 取值。说明 §1 第 22 行仍把 CRLF 字节哈希列为方案哈希，§9 第 448–450 行的 `stats`、`gates`、`runner` 仍是旧值。题述新增的 **§5b 在该提交中不存在**。 |
| 真实失败索引及四项资源 | 单次尝试路径通过 | `fill_missing` 将抛错 rep 的索引写入 `meta.failed_reps`，该次结果不进入 `records`。成功、失败都写 `meta.resources`，含 `wall_seconds`、`peak_tracemalloc_bytes`、`output_bytes`、`status`。峰值采用 `tracemalloc` 口径，成功输出量为单 rep 的 UTF-8 JSON 字节数，失败为 0 并带错误摘录。清单转写 `resources` 和 `failed_reps_sealed`，manifest 与分片均写入 `failure_convention`。 |
| 清单 `failed / n_failed` | **不能验证实际失败集合** | `runner.py` 第 547–559 行取**整个阶段**的 `rep_range`，逐次减去**单个分片**的完成键。首段 500 个 rep 分十片且全部成功时，十条清单仍各报 `n_failed=450`，阶段实际缺失为 0。新增用例第 428–429 行甚至明确要求仅尝试 rep 0 且成功的分片报 499 个失败。`merge_shards` 能查出阶段缺键，但不能纠正清单中的失败归属。 |
| 续算与停止规则 | **阻断固定运行** | 若 `[0,50)` 仅 rep 0、49 失败，原片有 48 条成功记录。补跑 `[0,49]` 两个键时，`fill_missing` 再次算出边界 `[0,50)`，`write_shard` 用同名文件覆盖原片。两次补跑都成功也会丢掉原先的 48 条记录及首次失败资源。另有一条新运行路径问题，`run_rep_with_resources` 的 `except Exception` 会捕获跨档配对触发的 `INVALID`，`fill_missing` 随后继续下一个 rep，与方案 §5.4 的立即停止要求冲突。见 `runner.py` 第 191、338、378、446、470–482 行。 |
| 签件 §12 的 134 → 138 | **接受保留 134** | 在目标提交的六个测试文件中，AST 静态计数为 **138**。基线内审核② §11 记录 `c92697e` 为 136 条，后续 `d94e401` 的评审记录载明对 `7b35af1` 运行了 138 条。本轮没有执行测试。当前测试数与执行结果以对应提交的评审记录和 CI 为准，无须仅为数字改动签件字节。 |

**原始字节哈希。** 下列数值均由 `git show` 的二进制标准输出直接计算。审核开始时 `t234-impl` 指向题设提交，期间分支前移，最后观察到 `41694ab`。以下八项及签件身份均已用题设完整提交号复核。

| 受控对象 | `7b35af1` 原始内容 SHA-256 |
|---|---|
| `calendar.py` | `8fe871a205451a7fd39f8f0a2c6bf35e4b3e5258369800eccb909f2e867f8a26` |
| `generator.py` | `d7b95d209fdd74358e845ca6f7c259c9315efbc6d6e0c4bf2610c757e802873d` |
| `matcher.py` | `9e00c986c008fa62bc1cf1de74206642d247f7e38615243ba0162dcc5164f299` |
| `stats.py` | `315919743b9a6e80954721a8bc0e5735bea1aa7eb414be41c58e5b25de35eac3` |
| `gates.py` | `bc931ed4033450a8d0b37851fa6d16c02c0274b7a743837930209bc88b536380` |
| `runner.py` | `96f82f9c54630beeb41ccbb98975ff8ce7a67a52b2e302f6f4b6b835ce8d6eeb` |
| Holm 宿主 `prob_mode.py` | `30da71bda3281fad0aa281a16c826cca0964e52dd69d4d301a6e28b1bd0e7719` |
| 方案 v4 | `5fce6fad39b06f037a8703f0c6c6f14851b1103c01fc30f72d222073cc319f44` |

**重绑后的固定运行指令**应保留第三轮的批次与统计口径，并补上以下执行细节。

1. **三批次、每片 50 个 rep。** 第一批为 44 个负条件和 P1。负端首段 `[0,500)` 完整后，仅 `stage1_decision == "extend"` 且注册表允许追加的条件进入 `[500,1000)`，S-3、S-4 无追加。P1 跑 200 个，只判过检 WARN。第二批跑 P2–P28，各 200 个，P28 先行。第三批单列 `A2-1000` 的 200 个。第三轮要求保留的 A-2 日期／小时配对明细及日级聚合需显式封存，当前返回值只有配对 SHA、月账和审计汇总。
2. **门前用同一份合并结果生成键和记录。** 先以冻结阶段的整数键调用 `merge_shards` 核无重、无漏、无越界，再按整数键升序生成每 rep 一条的门输入。显式传 `rep_keys`，并断言它与预期范围逐项相等、`len(rep_keys) == len(reps)`。正端另有一处必须落实的入口差异：P1、P28 等 13 个 `H=1` 条件返回 `family=None`，当前 `positive_reps_from_run` 会直接抛错。单假设按唯一 h1 的检验结果转换，多假设继续取完整 Holm 的 `family.rejected_ids`。见 `runner.py` 第 214–219、296–315 行。
3. **清单要能分别回答“哪次尝试失败”和“阶段还缺哪些键”。** 每次尝试保留其键、`failed_reps` 和资源，核对 `status="failed"` 的索引与封存失败索引一致，成功索引与该次 `records` 一致。阶段未完成集合统一计算为 `阶段预期键 − 所有有效分片完成键的并集`。补算按原键追加并保留原片和指纹，遇方案规定的 `INVALID` 封存原因后停止。
4. **运行身份与独立结果审。** 输出目录用 `%LOCALAPPDATA%\T234\runs\<最终签出的完整提交>-<run-id>`。写 manifest 时显式补入完整提交、run ID 和签件 v2 SHA-256，这三项不由当前 `build_manifest()` 自动生成。同时固定方案、六模块与 Holm 哈希，Python／numpy／pandas 版本，`20261201`、`t234-a4-synth-01`、PCG64，73 条件及各阶段键集、冻结常量、固定几何配对表 SHA、`failure_convention` 和分片清单。结果审先验分片自哈希、逐 rep 指纹及协议，再重建负族任一调整后拒绝、正族 h1 检出、全部与可检两套整数分子分母及各自 CP 端点、结构与容量及其并集、跨月容斥、C1/C2 距离 2–5 分组、追加依据、`FAIL_point`／`FAIL_CP`、`signout` 与 `warns`。
5. **D2 恰好 16 键。** 八个 `N2-{200,339,400,1000}-{b3,b10}` 组合，加 `H-200-b10`、`H-1000-b10`、`H12-1000-b10`、`P4`、`P6`、`P16`、`P20`、`P25`。每键均须由整数账确认 `complete=True`，并同时具备 `verdict="PASS"`、`signout="allowed"`。

**实际命令与限制。** 执行了本地非交互的 `git rev-parse`、`git ls-tree`、`git log`、`git diff --no-ext-diff --no-textconv`、`git show t234-impl:<路径>` 和 `git show <固定提交>:<路径>`，并用 `git show --format= --no-ext-diff --no-textconv a49b513 -- <第三轮裁决路径>` 查阅历史裁决。另执行了 `rg -i 't234|holm'` 和 `python -I -B -X utf8 -`，仅用标准库在内存中核算哈希、AST 测试函数数目、整数键集合和续算区间反例。**未越出限制。** 没有修改文件、提交、检出或切分支，没有下载、联网、连接 MT5 或交互终端、操作计划任务或打开行情数据，也没有执行测试套件、项目模块、任何 rep 或矩阵负载。
