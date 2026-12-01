# T234 复送主证据：三组经正式 `run_batch`（2026-12-01，UTC）

对应 codex 审核①第四次绑定 §5 末段："复送的主证据应直接经过正式
`run_batch`"。`run_fixed.py --evidence` 用**写好的分片**（伪造外层包是
夹具构造——p 值、Holm、CP、阈值全部仍由 `t234gates` 独立判定，驱动不
注入任何结论）驱动正式 `run_batch` 路径，不真跑 1000 个 rep；其中 P28
一条件为**真实运行**的 200 键（非伪造），证明真 rep 与伪造夹具走同一
编排与门路径。

- 驱动提交：`a96af28`（树干净，`run_identity` 通过）
- 签件核验：`--signature-sha256` 与签件 v2 blob 实算 SHA-256 逐位一致
  （`0438352411ef…586af`）
- run_id：`BIND4EVID-002`（一次调用；正式三命令须共同使用同一 run_id）
- 输出根：`%LOCALAPPDATA%\T234\runs\61f5792b…-BIND4EVID-002-*`
- 退出码 0；总墙钟 ≈ 110 s（含 P28 真跑 200 rep）

## ① 同一可追加负条件 S-6 三首段终局（键集按实际获准阶段）

| 首段数据 | stage1_decision | 获准键集 | 终局交付 | verdict / signout |
| --- | --- | --- | --- | --- |
| 0/500 拒 | pass | 仅 0–499 | **500 键** | PASS / allowed，complete=true |
| 20/500 拒 | extend（CP95 上界 5.7596%>5%） | 0–999 | **1,000 键** | PASS / allowed，complete=true |
| 30/500 拒 | fail_point | 仅 0–499 | **500 键** | FAIL_point / allowed，complete=true |

pass/fail_point 不再被驱动要求 0–999（绑定四轮 §3 的终局键集修正）；门
前逐项核 `rep_keys==获准键集` 且 `len(rep_keys)==len(reps)`；两次负端门
均 `must_verify=True`（warns/signout 完整保全）。

## ② 另一条件停止片在重启后首个新 rep 之前阻断

原检查点目录：S-6/stage1 仅前 50 键（待补目标）+ P1/stage1 真跑 3 键 +
**P1 的停止凭据片**（另一条件），`build_manifest` 落盘登记。重启
`run_batch(1, only=["S-6"])`：恢复顺序先读原检查点 → `resume_plan`
**运行级**对账（跨条件、跨阶段、run_id、签件、全部登记片）→ 在任何新
rep/新片之前抛 RuntimeError（停止凭据不可越过）；断言分片集合前后
逐名相同（`no_new_shards=true`）。

## ③ 完整 200 键正端、200 键 A-2、D2 十六键（冻结口径报告）

- **11 个负族 D2 条件**（8 N2 + H-200-b10/H-1000-b10 + H12-1000-b10，
  h=1/4/12）：各 500 键、首段 pass → 终局 PASS / allowed、complete=true
  （H>1 的伪造族 Holm 可观察且与 rejected_ids 一致——接口按注册表核）。
- **5 个正端 D2 条件**（P4/P6/P16/P20/P25，h=1/4）：各 **200 键**、
  `positive_report` 冻结口径：detect_all = 200/200（lo=0.9851）→
  verdict=**PASS**、signout=**allowed**、complete=true、warns=[]。
- **P28 真跑 200 键**（固定几何、Δp=0.02、must）：detect_all=77/200
  （lo=0.3275）→ verdict=**FAIL_power** / allowed——真实 rep 经同一编排
  与门路径的诚实结果。
- **D2 十六键**：按整数账生成 `complete`、保全 `signout/warns`，
  `d2_claim_ok({16 键})` = **True**（批内部分交付时 claim=False 如实
  记录，十六键齐后才为真）。
- **A2-1000 单列诊断**：200 键，`a2_pairs`/`a2_day_agg` 明细封存在位
  （detail_sealed=true），不做负端门。
- `check_delivery`（按内容判定）对每组交付 complete=true。

## 边界

- 伪造外层包只提供夹具数据；任何 verdict 均由 `t234gates` 从这些数据
  独立算出（20/500 的 extend、30/500 的 fail_point、77/200 的
  FAIL_power 皆为门函数判定，非注入）。
- 正式矩阵（全 73 条件、真跑全键集）仍待签出恢复后由主会话执行。
- 写盘范围仅 `%LOCALAPPDATA%\T234\runs\` 之下；仓库工作树零写入。
