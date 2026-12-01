# T234 固定运行驱动 `run_fixed.py` 与管道彩排记录（2026-12-01，UTC）

对应 codex 审核①第三次绑定（对 `24a8635`，仍不签）的交付项：编排脚本
`scripts/research/t234/run_fixed.py` + 用真实入口做一次小规模管道彩排。
**彩排不是正式矩阵**——只写 `%LOCALAPPDATA%` 之下，正式运行（三批次/
50 rep 分片全量）等签出恢复后由主会话执行。

## 驱动的编排范围（只编排、不含任何统计）

逐片 `fill_missing` → 每片 `stage_inventory`/`shard_inventory` 核账（一致性
不符即抛）→ `merge_shards` 核无重无漏无越界 → 受控接口
`gate_inputs_from_records` 生成门输入并断言 `rep_keys` → 门函数
（`t234gates.false_positive_report` / `positive_report`，不另写统计门）→
`build_manifest`/`write_manifest` → 读回逐位一致 →
`positive_reps_from_run` → `resume_plan` 用**原 manifest 落盘读回值**对账
（续算接缝）。不手拼 protocol、不省略原 manifest（裁决：三者都不能消除
阻断）。固定运行指令：三批次 / 50 rep 分片 / 输出目录
`%LOCALAPPDATA%\T234\runs\<commit>-<run-id>`；正式批次须显式
`--signature-sha256`（签件 v2）。

## 彩排实跑记录

- 命令：`python -B scripts/research/t234/run_fixed.py --rehearsal`
- 驱动提交：`c1c02c6a`（树干净，`run_identity` 通过）
- 输出目录：`C:\Users\Administrator\AppData\Local\T234\runs\c1c02c6ab6ce63b7fbf24d09611b753fd3dea95b-20261201T190034Z-rehearsal`
- 退出码 0；总墙钟 ≈ 7 s（每条件 3 rep）
- 环境说明：非正式矩阵，`signature_sha256` 用全零占位（彩排 manifest 不是
  签件工件）；正式运行由主会话给真实签件哈希。

### ① 负条件 S-3 × 3 rep（走完全程）

| 环节 | 结果 |
| --- | --- |
| `fill_missing([0,1,2])` | 一片 `shard-S-3-stage1-00000-00003.json`，独占创建 |
| `stage_inventory` | `completed=[0,1,2]`、`stopped_keys=[]`、`failed_attempts=[]` |
| `shard_inventory` | 3 条资源记录与三类尝试核齐（schema=1 读端） |
| `merge_shards` | 无重无漏无越界（expected=[0,1,2]） |
| 受控接口 → 门 | 3/500 **非完整首段** → `INCOMPLETE`（`rep_keys_not_a_full_stage`）——彩排规模下分母不足是**预期门判**，非统计结论 |
| `build_manifest` → 写 → 读回 | 逐位一致（73 条件登记、plan `5fce6fad…`、Holm `30da71bd…` 与受控值一致） |
| `resume_plan(manifest=读回值)` | 同身份放行：`completed=[0,1,2]`、`missing=[3…499]`（497 项）——续算接缝打通 |

### ② 正条件 P1 × 3 rep

- `fill_missing` → 核账 → `merge_shards` → `positive_reps_from_run`（3 行）
  → `positive_report(planned_n=55, role=power_insufficient, expected_reps=200)`
  → `INCOMPLETE`（3/200 主分母不足——预期）。

### ③ A-2 诊断 A2-1000 × 3 rep

- `match_a2` 路径；`records[0]` 的 `a2_pairs`（逐对明细）与 `a2_day_agg`
  （日级聚合）显式封存在位；核账同上。

## 边界

- 彩排证明的接缝：嵌套外层包 → 受控接口 → 门输入；rep_keys 断言；分片/
  阶段清单核账；manifest 往返与续算对账；正端入口；A-2 明细封存。
- 彩排**不**证明的：任何统计终局（门判均为不完整表示）；固定几何 339 对
  几何之外的大规模吞吐；三批次全量编排（正式运行等签出）。
- 写盘范围：仅 `%LOCALAPPDATA%\T234\runs\` 之下；仓库工作树零写入。
