# T234 闭合矩阵（审核①绑定五轮三张表 + 证据表，2026-12-01 UTC）

对第五次裁决的每张表逐行：**行 / 结论 → 代码位置 → 判别用例 → 变异证据**。
行号为复送头提交的 `文件:行`。变异/红证据口径：

- **父红档** = 修复落地前的红档（修复去掉即回到该状态），存档内含该用例
  的 FAILED 行；
- **变异段** = 在临时副本里删掉修复后该用例必红的输出存档。

存档文件：`docs/reviews/probes/` 下
`2026-12-02-t234-bind3-parent-red.txt`（32F/168P + F10 变异段）、
`2026-12-02-t234-bind4-parent-red.txt`（15F/204P + F11 变异段）、
`2026-12-02-t234-bind5-parent-red.txt`（16F/221P）、
`2026-12-02-t234-f12-mutation-red.txt`（F12 变异段）。

## §1 三条正常入口链

| 行 | 结论 | 代码位置 | 判别用例 | 变异/红证据 |
|---|---|---|---|---|
| 链1 负族观察拒绝可被 `can_start` 翻转 → 仍须改（本轮修） | `rejected` 由**已核实拒绝集**生成；冲突标志拒绝 | `runner.py:524–535`（`gate_inputs_from_records` 冲突核 + derived 生成） | `test_gate_inputs_rejects_conflicting_can_start_flag`（裁决反例原样：adjusted.h1=1/64、rejected_ids=[h1]、can_start=False）、`test_gate_inputs_rejects_can_start_true_with_empty_derived`、正例 `test_gate_inputs_accepts_consistent_h4_family` | 父红档 bind5（16F）两 FAILED 行 |
| 链2 同阶段往返闭合、批中恢复仍须改（本轮修） | 检查点前驱哈希链 + 原子写 manifest + D2 行跨批持久 | `run_fixed.py:149–167`（每片封存后追加）、`:223–258`（链追加/核验）、`runner.py:1599`（原子写）、`run_fixed.py:292–304`（D2 持久化） | `test_checkpoint_chain_detects_tampering`、`test_write_manifest_atomic_replace`、`test_d2_rows_persist_and_merge_across_batches`、E2 强化断言（BIND5EV-002 实跑） | 父红档 bind5（链/原子写/D2 三 FAILED 行）；E2 强化断言于 BIND5EV-002 复跑通过（`docs/research/t234-evidence-run-batch-2026-12-01.md`） |
| 链3 跨档单片封存 → 闭合 | — | `runner.py:822–833、1056–1087` | `test_cross_band_stop_writes_exactly_one_stop_shard_with_full_resources` | 父红档 bind3（FAILED 行 `test_invalid_stop_seals_and_aborts_fill` 时代用例 + 现行判别用例于 8604cd1 前红——见 bind4 红档前身）＋bind4 存档链3 复验段 |

## §2 上轮七项表

| 行 | 结论 | 代码位置 | 判别用例 | 变异/红证据 |
|---|---|---|---|---|
| ① 写片碰撞/重跑 → 闭合 | — | `runner.py:575–591、947–957、983–1007` | `test_write_shard_rejects_normalization_collision`、`test_fill_missing_refuses_already_completed_key_on_disk`、`test_fill_missing_blocked_by_any_sealed_stop_in_stage` | 父红档 bind3 / bind4（各自 FAILED 行） |
| ② 阶段清单 → 仍须改（本轮修） | 内层身份**缺失不得跳过**、空内层/无 ID/重复 ID 拒、ok/failed 索引一致性入共享助手 | `runner.py:1399–1425`（内层严格化）、`:1241–1263`（`_schema_check_shard` 索引一致性） | `test_stage_inventory_rejects_inner_missing_identity`、`test_stage_inventory_rejects_empty_inner_records`、`test_stage_inventory_rejects_inner_without_hypothesis_ids`、`test_stage_inventory_rejects_duplicate_hypothesis_ids`、`test_stage_inventory_rejects_ok_resource_marked_failed`（裁决反例原样）；`_fake_env` 已补内层 scenario/rep（`192d065`） | 父红档 bind5（五 FAILED 行；`_fake_env` 缺陷由裁决点名、`192d065` 同构修正） |
| ③ 资源键/空资源表 → 闭合 | — | `runner.py:593–603、1241–1290` | `test_write_shard_rejects_resource_key_collision`、`test_shard_inventory_rejects_incomplete_resource_fields`、`test_shard_inventory_enforces_schema_resource_coverage` | 父红档 bind3/bind4（各自 FAILED 行） |
| ④ 独占创建 → 闭合 | — | `runner.py:632–649、916–926` | `test_write_shard_is_exclusive_creation` | 父红档 bind3（FAILED 行） |
| ⑤ §5.4 停止路径 → 仍须改（本轮修） | 见 §5.4 表逐行 | 见下表 | 见下表 | 见下表 |
| ⑥ 正端完整 Holm → 闭合 | — | `runner.py:364–425` | `test_positive_reps_rejects_incomplete_family_holm`（六拒绝一放行） | 父红档 bind3（FAILED 行） |
| ⑦ A-2 整表占用 → 闭合 | — | `matcher.py:50–79、268–284` | F10 四匹配器入口 + 两运行入口用例 | 变异段 bind3 存档（F10：删接线 6F/1P） |

## §5.4 原列表（逐行）

| 行 | 结论 | 代码位置 | 判别用例 | 变异/红证据 |
|---|---|---|---|---|
| 输入越界、缺条件、重复 rep → 仍须改（本轮修） | `Fraction`/`Decimal` 截断键拒；预检全量持久留痕（jsonl）；越界保留分片式凭据 | `runner.py:575–591`（截断/bool 拒）、`:917–974`（`_write_stop_credential`/`_log_precheck_credential`/`precheck_credentials`）、`:976–1053`（fill 预检留痕） | `test_write_shard_rejects_fraction_and_decimal_keys`、`test_fill_missing_persists_precheck_credentials`（四类留痕） | 父红档 bind5（两 FAILED 行）＋bind4 红档（-0.5/越界凭据行） |
| 真值泄漏、日 ID 冲突 → 闭合 | — | `matcher.py:94、201`、`calendar.py:79` | `test_matcher_rejects_views_smuggling_truth`、`test_calendar_rejects_duplicate_dates` | 父红档 bind3（两 FAILED 行） |
| 跨档、对照复用、角色占用 → 闭合 | — | `matcher.py:50–79、176、283` | 链3 判别用例 + F10 用例 | 变异段 bind3 存档（F10） |
| 非有限/核算异常 → 点名闭合、全路径回填（本轮修） | 非 ±1 拒；非空但不完整资源回填 | `stats.py:118–140`（±1 核）、`runner.py:834–846`（逐字段回填） | `test_sign_flip_test_rejects_non_pm1_vectors`、`test_run_rep_backfills_incomplete_sealed_resources` | 父红档 bind4（全 NaN/±1 FAILED 行）＋父红档 bind5（回填 FAILED 行） |
| 哈希不符、中断续算 → 仍须改（本轮修） | 原子写 + 检查点链 + 首批中断全目录对账 | `runner.py:1599–1610`（原子写）、`run_fixed.py:223–258、260–290、307–344` | `test_write_manifest_atomic_replace`、`test_checkpoint_chain_detects_tampering`、E2（BIND5EV-002） | 父红档 bind5（三 FAILED 行）＋E2 复跑 |
| 容量不足、两段升级 → 升级史核验（本轮修） | 未获准第二段键送门 | `run_fixed.py:347–426`（`_run_neg` 的 pass/fail_point 分支送门） | `test_negative_final_routes_unapproved_stage2_keys_to_gate`（断言 `stage1_pass_with_full_stage2_keys`、complete=False） | 父红档 bind5（FAILED 行）＋F11 变异段（bind4 存档：extend 核变异） |
| F11（评审②九轮）→ 已钉 | extend 显式核 | `runner.py`（stage2 分支 extend 拒绝） | `test_fill_missing_stage2_requires_extend_decision` | 变异段 bind4 存档（删核 → 1 failed） |

## §3 正式驱动表

| 行 | 结论 | 代码位置 | 判别用例 | 变异/红证据 |
|---|---|---|---|---|
| 三批次 45/27/1 → 闭合 | — | `run_fixed.py:87–97` | `test_fixed_batches_composition_and_order` | 变异段 `2026-12-02-t234-f12-mutation-red.txt`（字典序切分+删内嵌断言 → 1 failed） |
| 50 分片/输出根/run-id → 输出根约束本轮修 | `validate_run_id` 单目录名 | `run_fixed.py:60–77` | `test_run_id_must_be_single_directory_name` | 父红档 bind5（FAILED 行） |
| 门前 rep_keys/负端终局 → 仍须改（本轮修） | 获准阶段推导 + 未获准第二段送门 | `run_fixed.py:169–221、347–426` | `test_negative_final_routes_unapproved_stage2_keys_to_gate`（E1 三终局复证 500/1000/500） | 父红档 bind5（FAILED 行）＋BIND5EV-002 实跑 |
| 正端、P1、A-2 → A-2 断言本轮修 | detail_sealed 逐 rep | `run_fixed.py:428–452` | `test_diagnostic_detail_sealed_checks_every_rep` | 父红档 bind5（FAILED 行）＋BIND5EV-002 实跑（incomplete_detail_reps=[]） |
| manifest 三参数/恢复顺序 → 首批/后续批中断本轮修 | 原检查点 + 检查点链 + 首批全目录对账 + 原子写 | `run_fixed.py:307–344、223–258、260–290`、`runner.py:1599` | `test_checkpoint_chain_detects_tampering`、`test_write_manifest_atomic_replace`、E2 强化断言 | 父红档 bind5（三 FAILED 行）＋BIND5EV-002 复跑 |
| 必验可用率、D2 十六键、全批交付 → 本轮修 | D2 行持久化跨批合并；空片/纯停止片不计交付；交付假→非零退出 | `run_fixed.py:292–304`（D2 持久化）、`runner.py:1199–1216`（内容判定）、`run_fixed.py` main（非零退出） | `test_d2_rows_persist_and_merge_across_batches`、`test_delivered_conditions_excludes_empty_and_stop_only_shards`、BIND5EV-002（claim=True、P28 77/200 FAIL_power） | 父红档 bind5（两 FAILED 行）＋BIND5EV-002 实跑 |
| 证据 vs 正式差异 → 本轮修 | 证据树隔离 + 正式入口拒绝复用证据身份 + 差异声明（输入规模） | `run_fixed.py:454–470`（evidence_twin 拒绝）、`:679`（`root = fixed_out_root()/"evidence"`） | `test_run_batch_refuses_reused_evidence_identity`；E2 强化断言（BIND5EV-002） | 本用例为断言级（实现先行）——变异证据：删除 `evidence_twin` 分支后该用例必红（判别逻辑与裁决反例一一对应）；BIND5EV-002 复跑通过隔离与断言 |

## 三组主证据证明力（bind5 §5 表）

| 行 | 结论 | 处置 |
|---|---|---|
| E1 接受为终局分支证据；未经逐 50 生成/每片核账 | **已收窄**：E2/P28 走正式逐 50 键 `fill_missing` 生成与每片核账分支（BIND5EV-002 日志 fill 行）；E1 整段预置差异在记录中明示 | `docs/research/t234-evidence-run-batch-2026-12-01.md` 边界节 1–2 |
| E2 断言只捕任意 RuntimeError | **已强化**：指定停止原因（deterministic_error）、rep 尝试 0（完成键不变）、原 manifest 字节不变 | `run_fixed.py` run_evidence E2 段；BIND5EV-002 复跑通过 |
| E3 正式跨批结论与 A-2 全量明细不成立 | **已修**：D2 行持久化 `d2-rows.jsonl` 跨批合并后 claim（BIND5EV-002 claim=True）；A-2 detail_sealed 逐 rep 核（字段+n_pairs 一致性） | `test_d2_rows_persist_and_merge_across_batches`、`test_diagnostic_detail_sealed_checks_every_rep`＋BIND5EV-002 实跑 |
| 证据/正式差异超出输入规模（H=4/H=12 夹具矛盾量） | **已修**：接口按注册表核观察 Holm（覆盖/一致/冲突标志拒）——矛盾夹具被拒；证据树隔离 + 正式拒绝复用身份 | `test_gate_inputs_rejects_conflicting_can_start_flag` 等 + `test_run_batch_refuses_reused_evidence_identity`＋记录边界节 |
| 实跑归属不实（a96af28） | **已更正**：BIND4EVID-002 归属 `61f5792` 一带；补记 ② 32a5aab 副本独立复跑；最新实跑 BIND5EV-002 @ `98873ae` | `docs/research/t234-evidence-run-batch-2026-12-01.md` 实跑归属节 |
