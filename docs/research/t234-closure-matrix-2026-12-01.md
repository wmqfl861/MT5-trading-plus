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
`2026-12-02-t234-bind6-parent-red.txt`（11F/239P）、
`2026-12-02-t234-bind7-parent-red.txt`（15F/250P；附注一至三为红档录制后的夹具修正与单测复红记录）、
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


## 绑定六轮更新（对 d49b4b6，2026-12-01 UTC）——阻断项红→绿 + 引证更正

红证据：`docs/reviews/probes/2026-12-02-t234-bind6-parent-red.txt`
（**11 failed / 239 passed**，修复去掉即回到该状态）；绿：**250 passed**
（修复提交 `9f072ab` runner / `f5690a9`+`81f428f`+`8bfa534` 驱动）。
行号为第六次裁决指定的矩阵原始行号。

| 矩阵行 | 阻断项 | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 29 | 外层/内层 rep、假设 ID 有损 `int` 转换 | `runner.py:_as_int_exact` + stage_inventory 三处调用 | `test_stage_inventory_rejects_lossy_int_identity`（内层 rep=0.5 / hyp=1.9 / 外层 rep=0.5）+ `test_stage_inventory_rejects_duplicate_ids_by_length`（[1,2,3,4,4] 长度判别） |
| 40 | 预检 `int()` 前崩、运行级凭据不被恢复消费 | `runner.py` fill_missing try/except 留痕 + `consume_run_level_credentials`；`run_fixed.py:_scan_run_directory`/`_resume_checkpoint` 双路消费 | `test_fill_missing_precheck_logs_before_conversion`（None/"abc"/inf 均留痕后 ValueError）+ `test_resume_consumes_run_level_credentials`（无 manifest/有 manifest 双路） |
| 44 | 首次恢复缺 schema/内层身份核 | `run_fixed.py:_scan_run_directory` 改分组 `stage_inventory` 全套核 + 停止凭据阻断 | `test_scan_run_directory_enforces_schema_and_identity`（他条件成功键资源标 failed → 恢复入口即拒） |
| 45 | `na` 时盘上第二段被忽略、固定单段角色不核磁盘阶段 | `run_fixed.py:_run_neg` 磁盘阶段合法性先行 + 所有未经 extend 批准的第二段送门 complete=False | `test_negative_na_with_unapproved_stage2`（na + 500 键第二段 → NA verdict/complete=False/unapproved=500）+ `test_fixed_single_stage_rejects_illegal_disk_stage`（S-3 盘上第二段 RuntimeError） |
| 21 | 后续批封片与登记之间中断无法按原键续算；`_new_shard_entries` 登记所有未链片 | `run_fixed.py:_append_intent`/`_release_entries_for_intent`/`_checkpoint_adopted_shards`（发布片前意图行、重启只接纳与登记相符的片） | `test_checkpoint_intent_release_and_prev_discrimination`（意图→发布→未登记片不接纳→prev 独立判别） |
| 56 | 链测试无 prev 判别力 | `_verify_checkpoint_chain` 前驱校验独立化（意图行无片可核跳过） | 同上用例"仅改 prev（片/摘要真实）→ 链断裂仍红"段 |
| 54 | 门已判 INCOMPLETE 仍记完成并退出 0；`na` 未覆盖；未走到 main | `run_fixed.py` run_batch 批次完成门（角色逐条件核：负端 complete/无未批准第二段/合法 verdict、A-2 detail_sealed、正端 complete/合法 verdict、交付、--only 子集）+ main 以 batch_complete 门退出 | `test_main_gates_completion_for_na_unapproved_and_only`（走到 main：na+未批准第二段 rc=2、--only rc=2） |
| 55 | A-2 明细只验非空与总数 | `run_fixed.py:_run_diagnostic` 逐对必填字段/pairs_retained==逐对数/按触发日计数与日级 d | `test_diagnostic_deep_detail_validation`（`a2_pairs=[{}]`、d 不一致、retained 不符 → detail_sealed=False + 违规 rep 列表） |
| 57 | D2 账本未绑摘要、重复批 update 取末值、缺行不区分、--only 打印完成 | `run_fixed.py:_append_d2_rows`（绑来源片摘要/重复批拒）、`_load_d2_rows`（逐行核来源）、`_require_d2_lines`（缺行区分）、run_batch/main | `test_d2_ledger_binds_manifest_and_missing_line`（改写片→来源不符拒；重复批拒；缺行拒）+ main 用例 |
| 58 | 证据入口在验名前写盘 | `run_fixed.py:run_evidence` 第一次文件操作前 `validate_run_id` + 目录包含核 | `test_run_evidence_validates_run_id_before_writes`（`"bad/id"` → ValueError 且零写盘） |
| 66 | E3 手工合并替代正式入口 | `run_fixed.py` run_evidence 直接断言三次正式返回 D2 行数 11/16/16 与对应 claim | BIND5EV-002 后续复跑（本轮重写驱动后重跑，exit 0） |

### 引证更正（非阻断，按第六次裁决）

- 矩阵行 22（链3）：红证据为 **bind3 存档第 27 行**（非 bind4"链3 复验段"——bind4 无此段）。
- 矩阵行 28（①）：写片碰撞与同批重复红证据在 **bind2**；磁盘已完成键在 **bind3**；停止键 7 阻断请求 8 在 **bind4**。
- 矩阵行 31（④）：`test_write_shard_is_exclusive_creation` 的 FAILED 在 **bind2**（非 bind3）。
- 矩阵行 43（非有限/回填）：全 NaN 父红在 **bind3**；非 ±1 在 **bind4**；回填在 **bind5**；实际回填位置 `runner.py:849–864`（非 834–846）。

### 非阻断顺手项（本轮已完成）

- E2 断言确指 P1/stage1/rep 3 与该原因（run_evidence 段断言）。
- 正端摘要补 `detect_testable` 双分母整数账（run_batch 正端 entry）。
- E1 覆盖范围表述与 H=4/H=12 夹具说明、实跑归属措辞：见
  `docs/research/t234-evidence-run-batch-2026-12-01.md`（实跑归属节 +
  边界节：伪造夹具只证明门如何消费给定字段，族几何与观察统计量的科学
  结论须取自受控 rep）。
- `--only` 子集不算批次完成（run_batch/main，阻断行 54/57 一并落地）。

## 绑定七轮更新（对 68e920f，2026-12-02 UTC）——第七次绑定阻断项红→绿 + 引证更正

红证据：`docs/reviews/probes/2026-12-02-t234-bind7-parent-red.txt`
（**15 failed / 250 passed**，修复去掉即回到该状态；档内附注一至三记录
红档录制后三处夹具修正与父版单测复红）。绿：`tests/test_t234_runner.py`
单文件 **144 passed**（831.95s，含 E3 三批不带 only 的全量证据）；六文
件 + `test_t217_static_gate.py` 单进程全绿计数见实现说明 §10。修复提交：
运行层 `81c8e23`（runner）、驱动收口 `52cf3f7`（run_fixed + 测试适配）。
行号为第七次裁决"第六次裁决逐行复核"表的矩阵行号。

| 矩阵行 | 阻断项 | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 21 | intent 无待发布片摘要与完整尝试键；同键异内容自洽片可被认领；只验"非空成功键 ⊆ 请求键" | `run_fixed.py:_attest_entries`/`_append_attest`（内容确定后、发布前登记片名/自哈希/完整尝试键）+ `_release_entries_for_intent` 只发已认领片 + `_checkpoint_adopted_shards` 逐项比对（摘要/完整尝试键不符即 RuntimeError）+ `_verify_checkpoint_chain` 认领行核 + `_scan_run_directory` 认领覆盖核（意图行单独不构成认领依据） | `test_intent_claim_rejects_same_keys_different_content`（planted 同键异内容片：父版经 intent 路径被接纳且首批对账放行 → 修后不接纳、首批对账 RuntimeError"无认领依据"；attest→发布→恢复逐项比对接纳合法片） |
| 44a | 改写扫描删掉逐 rep 指纹重算（整片自哈希正确而 rep_fingerprints 缺项/值错仍能开新 rep） | `runner.py:stage_inventory` 补回逐 rep 指纹重算（缺项/值错即 ShardHashError；扫描经 stage_inventory 获得该核） | `test_scan_rejects_missing_or_wrong_rep_fingerprints`（缺项/值错两子例分目录：父版 `_scan_run_directory` 与 `stage_inventory` 均放行 → 修后两者皆拒） |
| 44b | 扫描按片头分组后丢弃已枚举路径、按文件名前缀重新枚举（错名片逃过身份/资源/停止记录核验） | `_scan_run_directory` 对已枚举路径显式传 `stage_inventory(…, paths=…)`（runner 新参数） | `test_scan_verifies_enumerated_paths_not_filename_prefix`（错名片：文件名 stage2、片头 stage1、资源缺四字段——父版逃过全部核 → 修后对其内容核出资源失败索引不一致） |
| 45 | 磁盘阶段合法性只接在负端；带 manifest 恢复不对全部登记片核角色阶段 | `_assert_role_stages` 接入 `_run_positive`/`_run_diagnostic`（补片前拒）+ `_scan_run_directory` 分组核角色阶段 + `runner.py:resume_plan` 对全部登记片核角色的合法阶段 | `test_positive_and_diagnostic_reject_second_stage_on_disk`（正端/A-2 盘上第二段：父版只枚举第一段照常完成 → 修后补片前 RuntimeError）+ `test_manifest_resume_rejects_registered_illegal_role_stage`（已登记且摘要指纹自洽的 P1 第二段：父版恢复放行 → 修后 ProtocolMismatchError） |
| 55 | 缺 `pairs_retained` 跳过核验；缺 `d` 取 NaN 漏判；日聚合重复一天漏另一天（行数相等）；E3 A-2 夹具自身缺字段 | `run_fixed.py:_run_diagnostic`（pairs_retained 必须存在且布尔拒；day/n_pairs/d 键缺一即失败、NaN/inf 拒；agg 日集合与逐对日集合恰等）+ `_forge_a2_env` 补 `pairs_retained` | `test_diagnostic_rejects_missing_retained_missing_d_duplicate_day`（缺 retained/缺 d/重复漏日三子例分目录各红 → 修后各标 detail_sealed=False；好明细对照 detail_sealed=True——`detail_sealed=True` 只代表可按日复核的交付） |
| 56 | 批 1/2 已追加 D2 行、未写 manifest 时中断：同身份重发被无条件"重复批"拒 | `_append_d2_rows`：同批重发重算行与账本逐字节一致 → 幂等接纳并继续（不追加第二行）；不一致拒绝并点名批号 | `test_d2_row_append_idempotent_and_mismatch_named`（原样重发接纳且账本仍 1 行；改 verdict 重发 → "重算行与账本不一致"点名批 1） |
| 57 | 账本未绑条件键与来源条件；只改 verdict 翻 claim；少一条条件行只得 claim=False；读端 update 覆盖重复；无三批 73 条总核；正式第三批要求账本有批号 {3} 的行 | `_append_d2_rows`（行内 source 绑来源片摘要与条件键 + line_sha256 封行 + 每批应有条件键集合）+ `_load_d2_rows`（行哈希核/应有集合核/来源片条件一致核/重复批行与重复条件拒）+ run_batch owed 批 = `_d2_expected_conditions` 非空的批（11/5/0——第三批零新增行合法）+ 收官批 73 条总核 | `test_d2_ledger_rejects_tampered_verdict`（只改 verdict → "账本行被篡改"）+ `test_d2_append_rejects_incomplete_condition_key_set`（4/5 行 → 追加即报错）+ `test_d2_ledger_rejects_foreign_source_shard`（S-3 片支撑 N2-200-b3 → "结果行必须来自其声称的条件"）+ `test_d2_ledger_rejects_duplicate_batch_and_update_overwrite`（重复批行/重复条件拒）+ `test_run_evidence_third_batch_formal_complete`（不带 only 三批全部 batch_complete=True、第三批交付完整含 73 条总核——即"按规定顺序三批第三批能合法完成"的可执行证明） |
| 58 | 派生 ID 校验在任何写盘之后（64 字符原始 ID 派生 81 字符 E1 ID 先建目录写种子片才拒）；包含核只在 E1；`run_rehearsal` 未验名先建目录 | `run_evidence` 派生 ID 全部先验（零写盘即拒）+ E2/E3 mkdir 前包含核 + `run_rehearsal` 先 `validate_run_id` 再建目录（输出根包含核） | `test_run_evidence_validates_derived_ids_before_writes`（64 字符合法原始 ID：父版先建 E1 目录并写 500 键种子片才拒 → 修后 ValueError 且证据树零写盘）+ `test_run_rehearsal_validates_run_id_before_mkdir`（"bad/id"：父版先拼路径建目录 → 修后 ValueError 且输出根零建目录） |
| 66 | E3 三次 `run_batch` 传 only（跳过正式批号核验）不具批次完成资格；A-2 用缺字段夹具 | E3 固定三批 **73 条**全量播种、三次 `run_batch` **不传 only**、断言三次 batch_complete/delivery_complete 与 11/16/16 行数、`out["e3"]["batches"]` 记录批次完成资格；A-2 夹具补齐字段（行 55） | `test_run_evidence_third_batch_formal_complete`（spy 断言 E3 三次 only=None 且三批 batch_complete=True：父版三次传 only 且 E2 断言即崩 → 修后全绿） |
| 争议④ | 非空 `--only` 子集先写正式 D2 账本 → 随后同身份完整批 2 遇"重复批"拒 | run_batch：非空 `--only` 一律不写正式 D2 账本（子集入口账本写入禁止） | `test_subset_run_does_not_write_formal_d2_ledger`（P4 子集批 2：父版写账本 → 修后不写且随后 `_append_d2_rows(批 2)` 不遇重复批拒） |

### 引证与措辞更正（非阻断，按第七次裁决）

- 行 29 测试证词收窄：`test_stage_inventory_rejects_lossy_int_identity`
  的三个有损子例**共用一个目录**——第二次、第三次 `stage_inventory`
  扫描仍会先遇到第一张坏片，故该用例只提供一次独立判别；三处修复由
  源码分别证实（`_as_int_exact` 的三个调用位），不按三次判别计。
- 行 40 措辞与源码对齐：`fill_missing` 的预检是**先执行 `int(r)`、捕获
  TypeError/ValueError/OverflowError 三类转换异常并留痕，再作类型检查**
  （bool/非 int/截断）——"先判型"的旧表述作废（`test_fill_missing
  _precheck_logs_before_conversion` 文档串与实现说明 §9 提交链措辞同步
  更正）。
- 审核②记录 `2026-12-01-t234-impl-review.md` §18.5 的 runner blob 笔误
  `bd3aa53c…` 已在该文件行内附注更正（对 `cab4c04`/`68e920f` 应为
  `bc8882d3…`；绑定七轮修改 runner 后 blob 见实现说明 §9/§10 刷新表）。

## 绑定八轮更新（对 `a7a13ea`，2026-12-02 UTC）——第八次绑定剩余阻断红→绿

裁决：`docs/reviews/2026-12-02-t234-audit1-bind8-codex-ruling.md`（只读主工作区）。
红证据：`docs/reviews/probes/2026-12-02-t234-bind8-parent-red.txt`——**10 条不同
用例父版全红**（分段串行经互斥包装：四文件 89P、gates 32P、runner 分块 71P+
69P/2F、bind8 段 10F、E3 1P、夹具+T217 3P/3S；附注一二四记录三处夹具修正的
父版复跑）。绿：同一组分段全绿——runner 分块 71P+71P、bind8 段 9P + 断言修正
后单测复跑 1P、E3 1P（9:34，收官总核收紧后 +75s）、其余段计数同红档（合计
runner 文件 153 条全过）。**运行层（runner.py）与 gates.py 本轮零改动**（六个
模块 blob `a7a13ea` 与 `aecba3f` 逐一相同，T217 钉死五文件、签件 v2、方案 v4、
Holm 宿主 blob 不变）；全部修复落在驱动层 `run_fixed.py`（blob 见实现说明
§11 刷新表）。提交链：红测前置 `c484369` → 驱动收口 `aecba3f` → 测试侧
断言修正 `a4442a9`。行号为第八次裁决表的矩阵行号。

| 矩阵行 | 阻断项 | 修复位置（均在 run_fixed.py） | 判别用例（红→绿） |
|---:|---|---|---|
| 21 | `_attest_entries` 只要求成功键非空且 ⊆ 请求（请求 {0} 时成功 {0} 另含失败键 {1} 的片可被认领）；最后一个待补 rep 普通失败时驱动漏记 attest、重启把自己生成的失败片当无依据片拒；无 manifest 且 checkpoint.jsonl 整个缺失时认领覆盖检查直接跳过 | `_attest_entries` 改按**完整尝试键**（成功 ∪ 封存失败 ∪ 停止）非空且 ⊆ 意图键筛选（成功键/失败键都不得越出意图；无成功键的失败片照常认领）+ attest 行加封成功键集/失败键集/完整尝试键集三集合 + `_checkpoint_adopted_shards`/`_verify_checkpoint_chain` 逐项比对（成功↔失败组成互换即拒）+ `_scan_run_directory` 无检查点文件时在盘片一律"无认领依据"即拒 | `test_bind8_attest_requires_full_attempt_keys_within_intent`（planted 保持在盘：父版被认领 → 修后不认领、合法片照常）+ `test_bind8_driver_attests_pure_failure_shard`（intent→fill 全失败→attest→发布→采纳→首批对账不拒：父版发布依据空、重启拒）+ `test_bind8_scan_rejects_planted_shards_without_checkpoint`（自洽预置片：父版放行 → 修后无依据即拒） |
| 44 | 有 manifest 的恢复走 `resume_plan`（核登记摘要/键/指纹/停止记录），没对全目录执行与首批扫描同一套内层身份与资源核验 | `_full_directory_inventory` 从首批扫描抽出共用：`_resume_checkpoint` manifest 路径在首个新 rep 前对全目录逐 (条件,阶段) 跑 `stage_inventory` 全套核 + 角色阶段 + 停止凭据阻断（消息与 resume_plan 同构——E2 断言保形） | `test_bind8_manifest_resume_scans_whole_directory_inner_identity`（已登记 P1 片外键 0、内层 rep=1、摘要指纹自洽：父版恢复放行 → 修后 ProtocolMismatch/ValueError 拒） |
| 55 | 日均核验先对逐对 `x` 与日计数 `n_pairs` 取 `int()`——x=0.75、n_pairs=1.9 被判封存；专项测试好明细 x=3 越出 {−1,0,1} | `_a2_detail_bad_reps` 抽出共用（收官交付核复用）并类型收紧：`x` ∈ {−1,0,1}（布尔拒）、`t`/`day`/`n_pairs` 严格整数（复用 runner._as_int_exact）、`n_pairs` 正整数且等于逐对计数；两处专项测试好明细 x=3→{−1,0,1} | `test_bind8_diagnostic_type_strict_x_and_n_pairs`（x=0.75/n_pairs=1.9/x=2 三子例分目录父版判封存 → 修后 detail_sealed=False；"ok" 对照 x∈{−1,0,1} 两侧均 True） |
| 57-1 | 读端不核来源覆盖获准 500/1,000 或 200 键、不用来源重算核对结论；同一 JSON `rows` 重名条件被 json.loads 末值覆盖；项目旧目标测试接受 16 条件各 1 rep 的全域 PASS | `_recompute_condition_conclusion`（显式来源路径重算：负端按获准阶段 500/1000 重算门、未获准第二段来源镜像 `_run_neg` 送门核出 complete=False、正端 200 键重算检出；覆盖不足 RuntimeError）+ `_load_d2_rows` 行级三结论字段与重算逐项比对 + `_read_lines` 换 object_pairs_hook 解析层拒重名条件 + 旧 `test_d2_rows_persist_and_merge_across_batches` 就地改名改拒 | `test_bind8_d2_rows_persist_and_reject_incomplete_sources` + `test_bind8_d2_readside_recomputes_conclusion_from_sources`（16 条件各 1 rep 全域 PASS：父版读回 claim=True → 修后来源覆盖不足即拒）+ `test_bind8_d2_readside_rejects_duplicate_condition_keys_in_raw_json`（手写重名 "P4" 两值账本行、行哈希按末值：父版读回 → 修后解析层即拒）；E3 为全量来源的正例绿证 |
| 57-2 | 收官 `delivered_conditions` 只问每条件有没有非空片（73 条各一条记录即 missing=[]）；不重核历史 P2 获准键集与角色终局 | run_batch 收官批总核改逐条件核回：负端按获准阶段重算门结论（合法 FAIL_point/FAIL_CP/NA_struct/NA_capacity 仍交付）、正端重算检出（PASS/FAIL_power/not_gated）、A-2 重算明细封存——未核回的点名 `delivery_unverified_total` | `test_bind8_final_total_check_verifies_approved_keys_and_finality`（56 个历史条件各 1 rep 非空片 + D2 十六行齐 + A-2 完整：父版 batch_complete=True → 修后 False 且点名未核回条件、全量已核条件不误伤、旧口径 delivery_complete 不变） |
| 58 | 彩排 `run_rehearsal("X")` 与正式批 `run_id="X-rehearsal"` 共写 `runs/<commit>-X-rehearsal` | 彩排输出收独立子根 `runs/rehearsal/<commit>-<run_id>`（run_id 无路径分隔符、正式目录恒为输出根直接子目录——两族目录不可能相交）+ 证据夹具 `_claim_seeded`（intent→attest→release，意图键=完整尝试键并集含纯停止片）接入 E1/E2/E3（矩阵 21 收紧后预置片与真实片同规过认领覆盖核） | `test_bind8_rehearsal_dir_disjoint_from_formal_run_id`（fill 探针在建目录后中断、纯路径运算：父版彩排目录=正式目录 → 修后子根隔离；附注四：断言形式修正后父版复红 2.90s、修后绿 1.71s）；E3/E1/E2 全绿证明证据夹具认领链成立 |

### 引证与说明（绑定八轮）

- 行 21 的"测试曾在调用 `_attest_entries` 之前删掉 planted 片"——本轮判别用例
  的 planted 片**全程保持在盘**（断言 `planted.is_file()` 在前）。
- 行 57-1 的旧目标测试改名对照：`test_d2_rows_persist_and_merge_across_batches`
  → `test_bind8_d2_rows_persist_and_reject_incomplete_sources`（收集位置不变，
  父版红出现在 runner 分块段而非 bind8 段，红档如实记录）。
- `_read_lines` 的解析层拒绝同时覆盖 checkpoint.jsonl 与 d2-rows.jsonl 两类
  账本（fail-closed；合法文件无重复键，行为不变）。
- runner.py 零改动说明：矩阵 44 的"同一套核验"由驱动层在两个恢复入口统一
  调用 `stage_inventory`（paths 显式参数，绑定七轮已具备）实现；矩阵 55/57
  的重算与类型严格化是编排语义，按既有分工落在 run_fixed.py。

## 绑定九轮更新（对 `d07938f`，2026-12-02 UTC）——第九次绑定剩余三项阻断红→绿

裁决：`docs/reviews/2026-12-02-t234-audit1-bind9-codex-ruling.md`（只读主工作区）。
红证据：`docs/reviews/probes/2026-12-02-t234-bind9-parent-red.txt`——**8 条不同
用例父版全红**（判别段 8F/1P 60.98s；全文件除 E3 8F/152P 447.44s；E3 父版仍绿
575.71s——必保项基线）。绿：修后判别段 9P（63.57s）、runner 全文件 160P+1P
（455.50s + E3 568.23s，E3 由宿主前台超时自动转后台后自然结束）、五文件+夹具+
T217 124P/3S（21.63s；T217 3 跳过=本机无 ruff）。运行层 runner.py、gates.py
与其余四模块 blob 与 `d07938f` 逐一相同；T217 五文件、签件 v2（`9c951724…`）、
方案 v4（`1faea242…`）、Holm 宿主（`49520a8e…`）不变；全部修复落在驱动层
`run_fixed.py`（blob 见实现说明 §12 刷新表）。提交链：红测前置 `5882cd9` →
驱动收口 `e7834ea`。行号为第九次裁决的矩阵行号。

| 矩阵行 | 阻断项 | 修复位置（均在 run_fixed.py） | 判别用例（红→绿） |
|---:|---|---|---|
| 21a | 恢复端跳过 intent 语义核验且先对 attest 键取 `int()`（登记 `attempt_keys=[0.75]` 与片键 {0} 判匹配）；`intent(keys=[0])` 后 attest 与片都记键 [1] 时链核与首批覆盖核均放行；写端证据边界：同完整键异内容片在 `_attest_entries` 前被删、两张同键未发布片都被列为候选 | `_strict_int_keys`（账本键列表原始整数严格——非 int、bool、字符串不经 `int()` 一律拒）+ `_attest_row_semantic_check`（片名/摘要/片头条件阶段+成功/失败/完整尝试键与片内容逐项相等+完整尝试键 ⊆ 前驱对应意图行键集）接入 `_verify_checkpoint_chain` 与 `_checkpoint_adopted_shards`（意图行键同样严格核并按链序记录）+ `_attest_entries` 拒绝歧义（同完整尝试键集的未发布片不再都列为候选） | `test_bind9_recovery_rejects_non_integer_ledger_keys`（float/字符串/意图行三判别 + bool 回归，四子例分目录）+ `test_bind9_attest_keys_must_match_preceding_intent`（attest/片键 [1] 越出意图 {0}：父版链核、采纳核、首批覆盖核全放行 → 修后全拒）+ `test_bind9_attest_rejects_same_attempt_key_unreleased_twins`（planted 全程在盘：父版两张都列候选 → 修后拒绝歧义；改紧的 `test_intent_claim_rejects_same_keys_different_content` 同点父红）+ `test_bind9_recovery_adopts_only_attested_twin`（配套钉住：恢复端只认与 attest 摘要相符的一张，另一张无认领依据拒——父版与修后一致） |
| 57-1 | 读端直接使用账本指定来源，未把片名与摘要核回本次运行已核库存——同条件、全 200 键、不同结果的未登记副本（检出 200/200）可替代已登记正式片（检出 0/200 → FAIL_power）支撑全域 PASS | `_registered_shard_inventory`（已核库存 = 检查点 release 登记行 片名→摘要）+ `_load_d2_rows` 逐行先把来源片名与摘要核入库（不在库存或摘要不符即拒），再走既有在盘/摘要/片头/来源重算核；合法 FAIL/NA 行仍可交付 | `test_bind9_d2_source_must_be_in_registered_inventory`（补全键副本反例：父版读回 P4=PASS → 修后"来源片不在本次运行已核库存"拒；正例子目录：已登记正式片 + 合法 FAIL_power 行可交付） |
| 57-2 | 历史负条件未获准第二段在写端与读端得到不同 `complete`：S-6 na+满二段写端 False、读端 True/NA_capacity/1000；首段 PASS+第二段纯失败写端未完成、读端 True/PASS/500——第三批收官按读端口径计交付 | `_recompute_condition_conclusion` 负端镜像分支加 `approved_stage2` 强制位：存在未经 extend 批准的第二段来源时 `complete=False`（与写端 `_run_neg` 统计门外同一规则；门对 na+满二段本无 completion_reason 是父版漏点）——D2 读端与第三批收官 73 条总核经同一函数独立核回 | `test_bind9_read_end_flags_unapproved_stage2_na_case`（父版 True is False → 修后 False/NA_capacity/1000）+ `test_bind9_read_end_flags_unapproved_stage2_failure_only`（父版 True/PASS/500 → 修后 False）+ `test_bind9_final_total_check_names_unapproved_stage2_condition`（收官端到端：非 D2 可追加负条件 N0-200 na+满二段，父版总核不点名（complete=True+NA_capacity∈合法终局）→ 修后 `delivery_unverified_total` 点名 N0-200、批次不算完成、`delivery_complete` 旧口径不变、全量已核条件不误伤） |

### 引证与说明（绑定九轮）

- "拒绝歧义 vs 只认 attest 摘要相符的一张"两态并存（裁决允许择一）：枚举端
  （`_attest_entries`）取**拒绝歧义**——枚举时还没有 attest 摘要可比，唯一
  安全动作是拒绝登记；恢复端取**摘要相符者唯一采纳**（双胞胎另一张无认领
  依据即拒）——两态各有用例钉住，理由详见实现说明 §12。
- 行 58 测试清理细节（裁决非阻断项）随红测前置提交落地：`test_bind8_
  rehearsal_dir_disjoint_from_formal_run_id` 的 finally 先按**确切路径**
  `shutil.rmtree(root/"rehearsal"/f"{commit}-BIND8R")` 清本次嵌套目录，再沿
  旧口径清输出根直属新目录——`rehearsal/` 子根早已存在时不再留下
  `rehearsal/<commit>-BIND8R`（同根复跑 new_dirs=[] 的失败面消除）。
- 既有 D2 三用例适配（`_claim_all_seeded` 补 release 登记链）随红测前置提交
  入库：57-1 库存核收紧后来源片须已登记——三处在父版全绿（登记链不影响父版
  行为），判别点不变。
- 红档附注四记录 57-1 正例半段夹具修正（P4 换播检出 0/200）：修正后父版复跑
  仍红在同一判别点（5.50s），判别力不受影响。

## 绑定十轮更新（对 `8460439`，2026-12-02 UTC）——第十次绑定三个必关反例 + 孤立 release 红→绿

裁决：`docs/reviews/2026-12-02-t234-audit1-bind10-codex-ruling.md`（只读主工作区）。
红证据：`docs/reviews/probes/2026-12-02-t234-bind10-parent-red.txt`——**6 条不同
用例父版全红 + 1 条配套钉住正例父版即绿**（判别段 6F/1P 14.51s；逐条首败点段
6F 15.62s；全文件除 E3 6F/161P 451.19s；E3 父版仍绿 548.45s——必保项基线）。
绿：修后判别段 7P（20.92s）、runner 全文件 168P（除 E3 段 167P 460.71s + E3
1P 545.44s，两次被宿主把超长前台调用自动转后台后自然结束）、五文件+夹具+
T217 124P/3S（20.41s；T217 3 跳过=本机无 ruff）。修复落在驱动 `run_fixed.py`
与 `runner.py`（读/写端原值核；blob 见实现说明 §13 刷新表）；gates.py 与其余
四模块零改动；T217 五文件、签件 v2（`9c951724…`）、方案 v4（`1faea242…`）、
Holm 宿主（`49520a8e…`）不变。提交链：红测前置 `016cba5` → 驱动收口
`a946adf`。行号为第十次裁决的矩阵行号。

| 矩阵行 | 阻断项（裁决「必须在固定运行前关闭的反例」） | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 21a（反例一） | ① 同一意图下两片尝试键**部分重叠**时外来成功记录被认领：真片 {150…199}（封存普通失败 199）+ 只报 {199} 成功的外来片——父版枚举器/发布选择器都列两张，组成检查点后链核、每片核账、阶段核均通过，`missing=[]`（P4 得 113/200 PASS）；② 片内数值型失败索引先经 `int()` 截断：`failed_reps=[-0.75]` + 资源键 "0"/" 0"、账本记整数 0——链核、采纳核、首批扫描均放行，阶段清单报 `failed_attempts=[0]`/`stopped_keys=[0]` | `run_fixed.py`：`_shard_attempt_keys` 严格化（failed_reps/stop_records rep 严格整数、records 键与资源键规范整数字符串——转换前核原值）+ `_attest_row_semantic_check` 内容核前先核原值 + `_attest_entries` 双胞胎之外新增**部分重叠拒绝** + `_verify_checkpoint_chain`/`_checkpoint_adopted_shards` 按意图行维护已认领完整尝试键集（同意图行下重叠认领行即拒，**新意图行重置**）；`runner.py`：`_strict_attempt_indices`（stage/shard inventory 循环内转换前核原值）+ `_sealed_failed_strict`（写端 failed_reps） | `test_bind10_overlap_partial_attempt_keys_rejected`（枚举探针父版 DID NOT RAISE → 修后拒绝登记；组成检查点的链核/采纳核探针修后同拒）+ `test_bind10_numeric_attempt_indices_checked_before_conversion`（两个子例分目录：父版 stage_inventory/链核/采纳核全放行 → 修后逐处拒） |
| 21a/57-1（反例二） | 合法的 `attest → release` 中断不能靠重发原命令恢复：真片写完 attest 后中断——`_complete_stage` 见 `missing=[]` 早退，release 永不写、已核库存缺片、批末合法交付行报「来源片不在已核库存」；同窗口全失败块重启按原键补算成功后触发「认领歧义」 | `_pending_release_entries` + `_complete_pending_releases`（新增）：`_resume_checkpoint` 两条路径在链核 + 全目录内层核通过后**幂等补写**待发布 release，再决定是否补 rep——旧失败片与新成功片关系 = 先后两条意图行各授权一次尝试 | `test_bind10_resume_completes_pending_release_after_attest_gap`（父版恢复后无 release 行 → 修后补写且幂等复跑零新行）+ `test_bind10_same_window_failure_gap_refill_without_ambiguity`（父版认领歧义 RuntimeError → 修后原键补算、两片先后发布） |
| 57-1/57-2（反例三） | D2 行能漏列已登记的第二段改变全域主张：N2-200-b3 首段 500 键 PASS、第二段一次未获准普通失败零成功键（两段都有 intent/attest/release）——给全部登记片重算得 `(False, PASS, 500)`，仅在行内 `source` 省去第二段片并重封行哈希，父版逐行核验接受 `(True, PASS)` | `_load_d2_rows` 逐行在既有核之后**独立取 `_d2_row_sources` 全量在盘片比对**——漏列任一在盘片（含零成功键的片）即拒；写端 `_append_d2_rows` 本就全量绑定、行为不变 | `test_bind10_d2_row_must_list_all_registered_sources`（两态基线父版即绿；攻击行父版 DID NOT RAISE → 修后拒；对照目录行列全两段、三结论 `(False, PASS, allowed)` 照常读回） |
| 57-1·G4c（§21.6① 并入） | 无前驱匹配 attest 的**孤立 release** 行能给副本登记身份——父版链核与 D2 逐行读回两处均放行 | `_verify_checkpoint_chain` 与 `_registered_shard_inventory` 核对每条 release 的**前驱同名、同摘要 attest 存在且相符**，否则拒（正式写端只从已有 attest 生成 release 的不变量两端同规；`_complete_pending_releases` 补写的发布行本就跟随既有 attest） | `test_bind10_orphan_release_rejected`（父版三探针全放行 → 修后链核/已核库存/首批对账逐处拒；合法认领链正例独立子目录父修双绿） |
| 21a（保留行为钉住） | 裁决要求同时保留：同一意图互不重叠的合法多片、只尝试意图子集的失败片、后续新意图下的原键重试 | 修复口径（一次意图授权只尝试每个 rep 一次）不触及三类合法形态 | `test_bind10_disjoint_multi_shard_and_new_intent_retry_stay_legal`（父版与修后一致全绿——非判别红） |

### 引证与说明（绑定十轮）

- **「认领须区分本次实际封片与重叠候选」的实现口径**：`_attest_entries` 枚举
  端只看盘面（未发布候选两两不相交），恢复端（链核/采纳核）按**意图行**维
  护已认领完整尝试键集——一条意图行 = 一次 fill 授权 = 每个 rep 至多一次尝
  试；新意图行重置计数，故 §5.4 原键续算（旧失败片发布后新意图行重试）不
  被误伤。手写检查点绕过枚举的路径由链核/采纳核的同口径规则拒绝。
- **反例二补发布时序**：`_complete_pending_releases` 只在链核 + 全目录内层
  身份核**通过后**调用（首批中断路径在 `_scan_run_directory` 之后、有
  manifest 路径在 `_full_directory_inventory` 之后）；补写的发布行跟随既有
  attest 行，天然满足 G4c 的前驱核。幂等性有用例钉住（第二次恢复零新行）。
- **既有用例适配（父版全绿，随红测前置提交入库）**：`_release_claim` 夹具改
  为完整认领链 intent → attest → release（绑定十轮起读端库存只认有前驱
  attest 的发布行）；`test_checkpoint_chain_detects_tampering` 与
  `test_checkpoint_intent_release_and_prev_discrimination` 的发布行补齐认领
  链——判别点不变（链断裂 / prev 判别）。
- **「发布选择器也列出两张」的处置**：枚举端拒绝后，`_complete_stage` 的
  发布步骤不再可达该形态；手写检查点形态由链核拒绝——`_release_entries_for_
  intent` 本身不加核（其输入恒为枚举端产出或既有已核链），避免重复加载分片。

## 绑定十一次更新（对 `6ec76ee`，2026-12-02/03 UTC）——第十一次绑定两项阻断红→绿

裁决：`docs/reviews/2026-12-02-t234-audit1-bind11-codex-ruling.md`（只读主工作
区）。红证据：`docs/reviews/probes/2026-12-02-t234-bind11-parent-red.txt`——
**2 条不同用例父版全红**（判别段 2F 16.44s；全文件除 E3 2F/167P 469.06s——
既有用例含上一轮 7 条 `test_bind10_*` 父版全绿，判别红隔离；E3 父版仍绿
533.38s——必保项基线）。绿：修后判别段 bind10+bind11 **9P**（40.33s）、
runner 除 E3 **169P**（463.20s）、E3 **1P**（537.67s）、五文件 **121P**
（17.14s）、夹具+T217+repo_hygiene **14P/3S**（14.68s；T217 3 跳过=本机无
ruff；repo_hygiene 为 CI #669 hygiene 红修复后的复核段）。修复只落在驱动
`run_fixed.py`（blob 见实现说明 §14 刷新表）；`runner.py`、`gates.py` 与其余
四模块零改动；T217 五文件、签件 v2（`9c951724…`）、方案 v4（`1faea242…`）、
Holm 宿主（`49520a8e…`）不变。提交链：hygiene 红修复 `0bc1da5`（主会话补充
指令，先于红测入库）→ 红测前置 `66f63a8` → 驱动收口 `53a6010`。行号为第十
一次裁决原文行号（指 `6ec76ee` 源码）。

| 矩阵行 | 阻断项（裁决「两项阻断的依据」） | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 21a/57-1（阻断一） | 有 manifest 时，失败的恢复**先推进正式库存再对账拒绝**：真片（成功键 {0}）attest 已写、release 未写，盘上另有内容自洽、未登记的外来 {1} 片（无重复完成键）——`run_fixed.py:1159` 补发布先于 `1165` 采纳集构造、`1169` 原 manifest 对账（`runner.py:743/775/779/797` 分别核身份/丢片/额外片/原登记摘要），父版在对账报「磁盘出现原 manifest 未登记的分片」**之前已为真片追加 1 条 release**（对照同构：run_id 不符、对待发布片本身登记不同摘要——均先发布后拒绝）；§22 的 R3b 零发布属实但拒点在 `_full_directory_inventory`（重复完成键），首批无 manifest 路径本就先拒未认领片——缺口精确落在有 manifest 的路径 | `_resume_checkpoint` 重排（`run_fixed.py`）：链核 + 全目录内层核 → `_checkpoint_adopted_shards` **只在内存**构造候选库存 ext → 原 manifest **全部** `resume_plan` 对账 → 全部通过后才 `_complete_pending_releases` 幂等补发布 → 返回交调用方决定补 rep——被判身份或摘要不符的恢复**零追加**；首批路径不变 | `test_bind11_failed_manifest_resume_releases_nothing_before_reconciliation`（父版行 4163 `assert 3 == 2`——对账拒绝前已补 1 条 release → 修后三对照各自零追加且同一拒绝点照旧抛错；合法恢复正例/幂等由 bind10 两条用例钉住不回退） |
| 57-1/57-2（阻断二） | D2「应列全集」仍来自文件名前缀：已登记（完整认领链、片头明确登记 N2-200-b3/stage 2、摘要相符）、但文件名非前缀名的第二段片 `shard-N2-200-b3-extra-00500-00501.json` 被 `_d2_row_sources` 的前缀 glob 漏列——同一检查点同一组片，行列全部 11（测试盘面 2）张登记片重算 `(False, PASS, allowed)` 父版读端**拒绝**「行列 N 片、该条件在盘 M 片」，只列前缀名片重算 `(True, PASS, allowed)` 父版**接受**（全域主张由 False 变 True）；§22 的 Z6b 是未登记错名片（首批扫描点名），已登记错名片给出相反方向实证 | 选**读端方案**：新增 `_d2_registered_sources`——已核库存同一口径（release 须有前驱同名同摘要 attest，孤立 release 拒；认领行条件/阶段字段类型不合法即拒），按**前驱认领行登记的条件**归属、不按片名枚举；`_load_d2_rows` 应列全集 = 在盘前缀枚举 ∪ 该条件全部登记片（同名片以登记摘要为准）——漏列已登记片即拒、完整列出按全部尝试重算结论；在盘前缀枚举保留（未登记前缀植入片照样 fail-closed，Z4b 不回退）；无关 JSON 照旧不可见 | `test_bind11_d2_expected_sources_come_from_registered_claims`（前提自证：链核过/库存 12 张含错名片/首批扫描过/前缀 glob 漏掉/两态重算基线全过；父版行 4283 拒绝列全行 → 修后列全行读回 `(False, PASS, allowed)`；漏列行父版接受 → 修后拒「应列 2 片」；列全谎报 True 父版拒在列全门 → 修后拒在「结论与来源重算不符」门——裁决验收双向覆盖） |

### 引证与说明（绑定十一次）

- **方案选择（二选一的取舍）**：裁决提供读端（按已核 attest 的条件和阶段
  关联 release）与认领端（拒绝片名与登记条件/阶段不相容的片）两条路。选
  读端：认领端只能阻止**未来**的错名认领，读端的前缀依赖对存量检查点依旧
  存在；读端方案对任意账本（含评审手工构造）都 fail-closed，且验收双向
  （漏列拒、列全按全部尝试重算）直接落在读端。写端 `_attest_entries` 本就
  只枚举前缀名片、正式流产不出错名认领链，故写端零改动。
- **补发布时序的边界**：`_complete_pending_releases` 首批路径调用点不变
  （`_scan_run_directory` 之后——认领覆盖核已先拒绝未认领片）；有 manifest
  路径调用点移到全部 `resume_plan` 之后。合法恢复形态（attest 窗口补发布、
  同窗口全失败块原键补算、二次恢复零新增）由上一轮两条 bind10 用例与 E3
  钉住，修后全部仍绿（S2a 169P 含之）。
- **同名片登记摘要优先**：应列全集并入登记片时，同名片以**登记摘要**为准
  （覆盖在盘枚举值）——行引用在盘漂移内容仍被既有逐项摘要核拒绝，漏列则
  被全集核拒绝；不产生新的放行面。
- **读端独立调用语义**：`_d2_registered_sources` 对「release 有前驱同名同
  摘要但字段非法的 attest」给受控拒（比 `_registered_shard_inventory` 更严
  ——后者只核名与摘要）；该形态在链核 `_attest_row_semantic_check` 处本就
  拒绝，此处为读端独立路径的同向兜底，非新拒点。


## 绑定十二次更新（对 `92b8843`，2026-12-02 UTC）——第十二次绑定两项阻断红→绿

裁决：`docs/reviews/2026-12-02-t234-audit1-bind12-codex-ruling.md`（只读主工作
区）。红证据：`docs/reviews/probes/2026-12-02-t234-bind12-parent-red.txt`——
**2 条不同用例父版全红**（判别段 2F 17.66s；全文件除 E3 2F/169P 494.47s——
既有用例含上一轮 2 条 `test_bind11_*` 与 7 条 `test_bind10_*` 父版全绿，判别
红隔离；E3 父版仍绿 546.70s——必保项基线）。绿：修后判别段 bind10+bind11+
bind12 **11P**（62.14s，等锁约 225s 后起跑）、runner 除 E3 **171P**
（506.19s）、E3 **1P**（542.41s，等锁 1755s 后起跑）、五文件 **121P**
（18.44s）、夹具+t209+T217+repo_hygiene **82P/3S**（37.44s；T217 3 跳=
本机无 ruff）。修复只落在驱动 `run_fixed.py`（blob 见实现说明 §15 刷新表：
`7f887b1e6b7122c3f9421da72983ad5a4a9c1b0e`、118,429 B）；
`runner.py`、`gates.py` 与其余四模块零改动；T217 五文件（`src/` 整目录与
main `974c52c` 逐字节相同）、签件 v2（`9c951724…`）、方案 v4
（`1faea242…`）、Holm 宿主（`49520a8e…`）不变。提交链：红测前置
`8d5df93` → 驱动收口 `5e21399`。行号为第十二次裁决原文行号
（指 `92b8843` 源码）。

| 矩阵行 | 阻断项（裁决原文反例） | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 21a（阻断一） | 原 manifest 的 `shards` 写成合法 JSON 键值对数组 `[[N, 错摘要], [N, 真摘要]]`（同名两项、完成键同 {0}、盘上无外来片）：`run_fixed.py:1216` 的 `dict(checkpoint.get("shards") or {})` 对重复片名**保留末值**——冲突摘要在原清单对账前消失，正式入口（`_resume_checkpoint`）通过对账并幂等补写 1 条 release（检查点 2 行→3 行，再次恢复 +0）；同一份原清单 `runner.resume_plan`（`runner.py:771/775/797`）却以 `TypeError: unhashable type: 'list'` 拒——两条路径一拒一过（该反例在 `6ec76ee` 已存在，十一轮重排保留） | `_resume_checkpoint` 在**复制原清单登记之前**核落盘原 `shards` 容器（`run_fixed.py`）：必须 JSON 对象（缺省视同空对象），键值对数组、列表、字符串等一律在任何追加前受控拒绝（`RuntimeError`，零追加、不留下发布凭据）；不引入「无损核对旧表示」旁路；`resume_plan` 一侧父版即拒——对同一份原清单两条路径同拒（同口径） | `test_bind12_non_object_shards_container_rejected_before_reconciliation`（父版行 4366 `DID NOT RAISE RuntimeError`——冲突数组放行并补 1 条 release → 修后受控拒绝且行数不变、`resume_plan` 同拒钉住；子例②单项数组/③字符串同拒、④合法对象首次补 1 条二次补 0 条——十四轮正例不回退） |
| 57-1/57-2（阻断二） | 已核登记给 `N2-200-b3` 的片（片头/记录/摘要/认领条件一致指向 N2-200-b3 / stage 1）只因**文件名**取 `shard-N2-400-b3-stage1-fill-…` 命中另一条件的规范前缀（名字与 `N2-400-b3` 自己的片名均不同）：父版读端把该片算进 `N2-400-b3` 的「应列全集」——列全自己登记片的 `N2-400-b3` 行被拒 `run_fixed.py:1144`「行列 10 片、应列 11 片」（本盘面缩小规模 1 vs 2），把该片列入又被拒 `run_fixed.py:1125`「属条件 'N2-200-b3'」——两个条件各自列全自己登记片的 D2 行不能同时读回（正确行被拒；§23 B4 只证两条件可各有中性错名片） | 延续**读端方案**（不改变写端与认领的既有行为）：`_d2_registered_sources` 的归属循环提为全量底表 `_d2_registered_claims`（片名 → (登记摘要, 认领条件, 阶段)；口径不变——release 须有前驱同名同摘要 attest、字段非法不给归属）；`_load_d2_rows` 对命中本条件规范前缀的盘上文件**区分两态**——全局未登记照旧进应列全集（§23 B8 fail-closed 不回退），已核登记给另一条件的从在盘前缀枚举中剔除（不是本条件的欠列片，也不进应列全集），再 ∪ 本条件全部登记片——完整登记决定已发布片的唯一条件归属 | `test_bind12_d2_cross_prefix_shard_owned_by_registration_not_underlisted`（前提自证：链核过/库存 12 张含改名片/前缀 glob 双命中/首批扫描过；父版行 4497 拒正确行「1 vs 2」→ 修后两条件各自列全登记片同时读回 `complete=True, PASS, allowed`；漏列本条件登记片仍拒；把外条件片列进本条件行仍拒在「属条件」门；全局未登记的前缀植入片仍拒——中性错名片三行对照由既有 bind11 用例钉住不回退） |

### 引证与说明（绑定十二次）

- **方案选择（二选一的取舍）**：裁决提供读端（区分「全局未登记」与「已核
  登记给另一条件」）与认领/链核端（明确拒绝冒用另一条件规范前缀的名字）
  两条路。选**读端**：认领端只能阻止未来的错名认领，对存量检查点里的
  同类登记无能为力；读端对任意账本（含评审手工构造）fail-closed 且不改
  变写端与认领的既有行为（主会话倾向）；裁决验收（跨条件前缀对照 +
  中性错名片三行对照）恰好都落在读端。写端 `_attest_entries` 本就只枚举
  前缀名片、正式流产不出错名认领链，故写端零改动。
- **两态的判据**：`_d2_registered_claims` 的登记归属 = release 行须有
  前驱同名、同摘要且字段合法的 attest（认领条件 = attest 行的 `scenario`）
  ——与 `_registered_shard_inventory`/`_d2_registered_sources` 同一口径。
  「全局未登记」（任何条件都没有它）的前缀文件保留在应列全集里（B8 不回
  退）；「已核登记给另一条件」的片仍在**其归属条件**的应列全集里（该条件
  漏列它照样拒）——唯一性由检查点链保证（同名双登记/摘要漂移由既有链核
  与库存重复核拒绝）。
- **阻断一只核容器、不核对值**：数组型 `shards` 无论是否同名冲突、登记
  值是否正确一律拒绝（不引入「无损核对旧表示」的旁路——裁决给的替代路
  不采）；缺 `shards` 键的 manifest 沿既有 `or {}` 语义视同空对象（现有
  测试与 `build_manifest` 产物不受影响）。`resume_plan` 一侧零改动：其对
  非字典容器本就以 `TypeError`/`AttributeError` 拒——两路同拒、口径差异
  （受控 `RuntimeError` vs 裸异常）记录在案。

## 绑定十三次更新（对 `20fe4c8`，2026-12-03 UTC）——第十三次绑定两项阻断＋写端两项红→绿

裁决：`docs/reviews/2026-12-02-t234-audit1-bind13-codex-ruling.md`（本工作树，
分支 `t234-impl`，起点 `9ef6f1a` = 上轮送审顶 `20fe4c8` + 合并 main
`93d9600`）。红证据：`docs/reviews/probes/2026-12-03-t234-bind13-parent-red.txt`
——**10 条不同用例父版全红**（四段判别：bind13_manifest 3F/1P 15.44s、
bind13_d2 2F 21.99s、bind13_writer 2F 4.52s、bind13_driver_hash 3F/180
deselected 5.38s；正例钉 bind13_manifest 缺键＋五对照父版即绿，非判别红）。
绿：修后判别段 bind13 **11P**（45.41s）、bind11+bind12 **4P**（其中 bind12
阻断一子例①的 resume 侧断言随共用规则由 `pytest.raises(TypeError)` 改紧为
受控 `ProtocolMismatchError, match="shards"`——裁决要求两入口共用同一规则，
父版裸异常钉被取代，适配随实现 1/4 入库）、runner 全文件除 E3 **182P/1 deselected**（611.06s＝10:11；其中 `test_bind13_driver_hash_registered_in_code_hashes` 首跑因**工作树驱动行尾物化漂移**失败——重写提交链时的 detached 检出（绿1 态、尚无 eol 属性）把驱动重新物化为 CRLF，cherry-pick 不重物化未变文件，物理字节 ≠ blob；按 `text eol=lf` 属性重新物化后该用例与另两条 driver_hash 用例复跑 **3P**（7.62s）——工作树状态事故，非代码回归，事故与处置见实现说明 §16 收尾复核）、E3
**1P**（626.01s＝10:26；父版基线此前为 546.70s/504.37s——本轮该用例仍绿，必保项基线不回退）、七文件（runner 本轮已由前两段覆盖）**144P**（25.14s；含 review_anchor 21 条——锚工具零改动全绿；1 条既有 clean_checkout Windows 清理告警，与既有各轮记录同型）、t209+T217+hygiene
**80P/3S**（38.06s；3 跳＝T217 本机无 ruff，与第十二轮记录一致）。修复落点：驱动 `run_fixed.py`（blob 见实现说明 §16 刷新表：
`fcbdd23c…`、119,604 B）、`runner.py`（`87f3af83…`、99,218 B）、
`.gitattributes`（驱动路径钉 `text eol=lf`）；其余四模块、Holm 宿主、签件
v2、方案 v4、T217 五文件不变（逐项核对见实现说明 §16）。提交链：红1
`c093a7c` → 绿1 `3c2b656` → 红2 `e121634` → 绿2 `0f4c38d` → 红3 `8ded58b`
→ 绿3 `32f7ea3` → 红4 `1a44db2` → 绿4 `9d125e0`（四组独立红→绿对，同顶
送审）。行号为第十三次裁决原文行号（指 `20fe4c8` 源码）。

| 矩阵行 | 阻断项（裁决原文反例） | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 21a（阻断一） | 落盘 `shards` 为**显式 JSON `null`**（同一张待发布真片、两行检查点）：父版 `run_fixed.py:1251` 的 `checkpoint.get("shards")` 后 `is None` 把缺键与显式 null 合并——正式入口**通过并为真片补 1 条 release**（2 行变 3 行），原样 `resume_plan` 却拒（消息不含 shards）——同一原清单两个 API 一过一拒；`resume_plan` 的 `manifest.get("shards") or {}`（`runner.py:771`）吞掉 `[]`/`false`/`0`/`""`（空盘四者均通过）；`read_manifest`（`runner.py:1749-1750`）普通 `json.loads`——同一片名出现两次的首项在容器检查前消失（错前真后两入口都通过并补发布，颠倒顺序才拒在摘要门；嵌套层级重复成员同样静默） | `runner.read_manifest` 以 `object_pairs_hook`（`_no_duplicate_object_members`）在**解析层**拒绝任何层级的重复对象成员（受控 `ManifestFormatError`）；两入口共用新函数 `runner.manifest_shards_container`——**缺键**（哨兵区分真缺键与显式 null）视同 `{}`（既有约定不回退），**键在则必须为 JSON 对象**，其余一律受控拒；`_resume_checkpoint` 的十二次容器核改调共用函数（先于采纳/对账/任何追加，零发布凭据） | `test_bind13_manifest_explicit_null_shards_rejected_by_both_entries`（父版行 4585 DID NOT RAISE，stdout 证补写 1 条 release → 修后两入口受控拒、检查点逐字节不变）；`test_bind13_manifest_falsy_shards_rejected_by_both_entries`（父版行 4619 DID NOT RAISE——`or {}` 吞空假值 → 修后四者同拒）；`test_bind13_manifest_duplicate_members_rejected_from_raw_bytes`（父版行 4666 DID NOT RAISE——末值保留 → 修后读层即拒、零追加，错前真后/颠倒顺序/嵌套 keys 三子例）；正例钉 `test_bind13_manifest_missing_key_and_reconciliation_controls_zero_append`（缺键首次 +1 再次 +0 + 裁决复核过的五对照零追加，父版即绿不回退） |
| 57-1/57-2（阻断二） | 未经语义核验的归属翻转十六键全域主张（裁决原文反例·按原样复现）：`N2-400-b3` 首段 500 键已通过、规范前缀 stage 2 片只含封存失败键 500；真实发布后再接一组 `S-6`/stage 2 的 intent、attest、release（同一片名、同一真摘要、prev 逐行正确），`N2-400-b3` 行漏列该片——完整 `_verify_checkpoint_chain` 拒「片头与登记不一致」（`run_fixed.py:887-938` 的 `_d2_registered_claims` 在 L927 以末次归属保留、`_load_d2_rows` 在 L1164-1169 用它删片、`_require_d2_lines` 在 L1207 直接进入读端），但父版独立读端**读回全部 16 键 True/PASS/allowed、`d2_claim_ok=True`**；「只有一组虚假外条件登记」变体同样翻转（仅拒重复 release 不足以闭合） | `_require_d2_lines` 在「缺行区分」之后、进入 `_load_d2_rows`（外条件剔除）之前，先做与正式入口**同一份** `_verify_checkpoint_chain`（prev 链、片名与摘要、前驱意图键集、片头条件与阶段、成功/失败/完整尝试键）——归属表只能来自已核通过的检查点；性能不是签出条件（裁决 §15⑤），复用同一份核验不另设快速路径 | `test_bind13_d2_readback_rejects_unverified_foreign_reassignment`＋`test_bind13_d2_readback_rejects_only_fake_foreign_registration`（父版均走完判别器内三条断言——16 键齐、逐行 True/PASS/allowed、`d2_claim_ok=True`——后 pytest.fail 点名，行 4886 判别点 → 修后在返回 D2 行前拒「片头与登记不一致」；诚实跨前缀列全、全局未登记植入片、中性错名片三行对照由既有 bind11/bind12 用例钉住不回退） |
| 写端 (i)（规范行字节） | 三种现行写端（intent/attest/release）与 D2 行的落盘行体均与 `_canonical_line` 不同（`json.dumps` 默认分隔符＋文本层 CRLF 行尾翻译）——真实写端产物过不了锚工具 `write` 的「非规范尾行」拒点（父红**单独越过驱动哈希门**：manifest 注入 `code_hashes["run_fixed.py"]` 后命中尾行拒点） | 四处写端（`_append_intent`/`_append_attest`/`_append_checkpoint`/`_append_d2_rows`）统一二进制追加 `_canonical_line(line) + b"\n"`（UTF-8 紧凑、排序键——与锚工具 `canonical_line_bytes` 同口径，不另写一套；显式 LF，不经文本层行尾翻译）；prev 链仍按前一行解析体的规范字节计算（旧非规范快照可续接、照常读）；D2 行内 `line_sha256` 与整份文件原始字节锚（锚记 `d2_sha256`）两算分明 | `test_bind13_writer_canonical_lines_pass_anchor_write_and_check`（父版首败于行体字节对照断言——`b'{"kind": "r…}\r'` vs 规范字节 → 修后写端实际产出过锚工具 `write`、下一批 `check=pass`、D2 两算分明、旧快照前缀逐字节保留）；`test_bind13_writer_keeps_legacy_noncanonical_snapshot_bytes`（父版追加行仍非规范 → 修后新行规范、旧行原字节保留、读端照常读——规范字节门只住在锚工具，读端不拒非规范行，取舍见实现说明 §16） |
| 写端 (ii)（登记驱动哈希并钉行尾） | 驱动 `run_fixed.py` 不在 `code_hashes`（缺登记：父版六键清单与父版协议一致——对账放行）；行尾未钉——CRLF 实体字节与 blob 失配无从分辨（裁决读数：LF 118,429 B → CRLF 120,500 B，SHA-256 `aec11be2…fa18`） | `_module_hashes` 把驱动以签件 v2 的 Git blob 原始字节 SHA-256 口径登记进 `code_hashes["run_fixed.py"]`（与六模块同口径）；`default_protocol`/`build_manifest`/分片 `meta.protocol` 三处同一来源（顶层增键不让诚实续算误拒）；`.gitattributes` 对驱动路径钉 `text eol=lf`（本工作树复核 `i/lf w/lf`、`git status` 干净、工作树原始字节 == blob == `95cb3a43…`；锚工具 CLI `write --repo` 与下一批 `check` 在隔离 LOCALAPPDATA 下通过） | `test_bind13_driver_hash_registered_in_code_hashes`（父版行 5081 成员断言 AssertionError → 修后 blob 口径登记、工作树==blob、CRLF 实体可分辨、三处协议一致＋诚实续算放行）；`test_bind13_driver_hash_resume_rejects_missing_registration`（父版行 5117 DID NOT RAISE → 修后缺登记拒）；`test_bind13_driver_hash_resume_rejects_crlf_entity_bytes`（父版行 5135 成员断言 AssertionError → 修后 CRLF 实体哈希与 blob 失配拒）；配套 `test_cross_checkout_resume_crlf_lf` 的 LF 归一循环并入驱动（口径适配） |

### 引证与说明（绑定十三次）

- **阻断一的哨兵**：`manifest.get("shards")` 无法区分「真缺键」与「显式
  null」——共用函数以哨兵 `_SHARDS_ABSENT` 取缺省值，缺键视同 `{}`（§24
  A6/§15② 的既有约定不回退），显式 null 落入「键在则必须为对象」受控拒。
  实现首轮误用 `is None` 判缺键、被本轮红测（同用例双路径判别器）当场
  抓住后修正——红测判别力经绿版复核。
- **bind12 子例①的断言适配**：父版 `resume_plan` 一侧对键值对数组抛裸
  `TypeError`，bind12 曾钉「不回退」；裁决本轮闭合验收要求两入口**共用**
  「缺键可缺省、键在则必须为对象」的规则——共用规则取代单侧裸异常（受控
  `ProtocolMismatchError` 点名 shards），两入口同拒口径不变。适配随实现
  1/4 入库并在提交说明里注明。
- **阻断二的门位**：核验加在 `_require_d2_lines`（裁决点名的独立读回入
  口）而非 `_load_d2_rows`——绕过 `_require_d2_lines` 直接调
  `_load_d2_rows` 的带外调用方不在门内（见实现说明 §16 争议）。
- **写端 (i) 的读端取舍**：旧检查点里的非规范行不被重写、读端照常读
  （`_read_lines`/`_verify_checkpoint_chain` 从解析体取规范字节算 prev，
  与落盘字节形态无关）；「拒非规范」只住在锚工具 `write` 的尾行核（外部
  工具，本轮不改）。旧快照可读性与新写锚并存，无冲突。
- **写端 (ii) 的口径**：沿用签件 v2 的 Git blob 原始字节（六模块口径不
  变、驱动并入同表）；旧快照（六键协议）读出按「另立运行身份」拒——协议
  变化本就如此约定，数据（分片/检查点）可读性不受影响。其余 T234 受控路
  径（六模块、测试、文档）未钉 eol，只报告不合入。

## 绑定十四次更新（对 `c608be5`，2026-12-03 UTC）——第十四次拒签后的三项阻断红→绿＋N1 补测

裁决：codex 审核①第十四次（拒签 `c608be51eb438d70f8718fe2c68928b936490283`；原文
在 main 的 `70c0d23`——`docs/reviews/2026-12-03-t234-audit1-bind14-codex-ruling.md`，
本分支祖先里没有它）。红证据：`docs/reviews/probes/2026-12-03-t234-bind14-parent-red.txt`
——**7 条不同用例父版全红**（三段判别：bind14_manifest 2F/183 deselected
40.03s、bind14_d2 4F/185 deselected 90.57s、bind14_nested 1F/189 deselected
18.36s；均在各红测提交的直接父代码上取）。绿：修后判别段 bind14_manifest **9P**
（73.45s，含 bind13_manifest／bind12／bind11／bind10 相邻清单用例）、bind14_d2
**4P**（82.65s）＋配套补测 **1P**（24.57s）、bind14_nested **1P**（22.27s）、
bind14_writer **3P**（4.65s，父版即绿——判别力由变异 M7／M7b 证明）；runner 全文件
**192P**（三段 61/61/69＋E3 单跑 1P；E3 555.27s，必保项不回退）、七文件 **144P**
（23.52s）、T217 **32P/3S**（3 跳＝本机无 ruff）；hygiene 在文档提交后复跑（读数见
最终报告）；t209 两文件按任务书未跑。变异 14 个：B1×4、B2×5、B3×3、M7、M7b 全部
被杀（B2-M5 由配套补测杀）。修复落点：驱动 `run_fixed.py`（blob
`46d1a6f0…`、123,403 B）、`runner.py`（`ae75adfb…`、106,882 B）；其余五模块、Holm
宿主、签件 v2、方案 v4、T217 五文件、锚工具及其测试、`config/gates.toml`、
`.gitattributes` 与上一轮逐一相同（见实现说明 §17）。提交链：红1 `b1f4242` →
绿1 `2ad9da1f` → 红2 `50ffedc1` → 绿2 `c5b9f458` → 红3 `cf83f999` → 绿3
`71b88832` → 补测 N1 `b2f4cbdd` → 补测（B2 配套）`41ade323`（文档提交另计）。
行号为第十四次裁决原文行号（指 `f771b33` 源码）。

| 矩阵行 | 阻断项（裁决原文反例） | 修复位置 | 判别用例（红→绿） |
|---:|---|---|---|
| 原清单·完成键（B1） | 同一张待发布真片（`S-3 / stage 1`、成功键 {0}、intent＋attest 两行），原清单登记 `keys=[0.75]`、`[false]`、`{"0":"other"}`——`runner.py:816` 对原值逐项 `int(k)`，把 `0.75` 与 `false` 都认成整数 `0`、把对象当作键序列：`read_manifest → resume_plan` 接受且完成 `[0]`，正式 `_resume_checkpoint`（`run_fixed.py:1285/1293`）接受对账并补发布（2→3→3） | `runner.manifest_registered_keys`（新，两入口共用）：登记项须为 JSON 对象；`keys` 缺键视同空列表，键在则须为**原值整数**列表（`int` 且非 `bool`；`0.75`／`0.0`／`false`／`true`／字符串／对象／数组／`null` 与「整个值不是列表」一律受控拒，不经 `int()` 折算）；`resume_plan` 登记项对账循环改走该函数 | `test_bind14_manifest_lossy_completed_keys_rejected_by_both_entries`（父版 15/15 未受控拒：6 行两入口接受并补发布、5 行裸 TypeError、3 行裸 AttributeError、1 行拒在旧集合比对 → 修后两入口受控拒「登记完成键」、检查点逐字节不变、零 release；诚实 `keys=[0]` 两入口放行首次 +1 再次 +0） |
| 原清单·归属（B1） | 只把该片在原清单中的归属改为 `S-6 / stage 2`（片头仍 `S-3 / stage 1`）——`runner.py:801` 取片头条件和阶段，不核回原登记已写明的条件和阶段：两入口接受并补发布 | `runner.manifest_registration_owner`（新，两入口共用）：`scenario`／`stage` **已声明**则类型与片头同构且相等（`1.0`／`true`／`"1"` 不算与 `1` 一致）；两键都没写即未声明、不作比对（bind12 ④「合法对象」口径保留） | `test_bind14_manifest_contradicting_ownership_rejected_by_both_entries`（父版 7/7 两入口接受并补发布 → 修后受控拒「登记归属…与片头不一致」、零追加；诚实声明与未声明两种合法登记对象放行） |
| D2 归属读回（B2） | `_verify_checkpoint_chain` 在 `run_fixed.py:760` 已返回已核行，L1222 丢弃返回值；库存、外条件归属、逐条件登记在 L861、L901、L1174 重读——审核② B9 在核后、读前插入虚假登记，独立读回入口读回 16 键全 True／`d2_claim_ok=True`；完整批 L1568／L1569 两次重读采信；`--only` 跳过门、L1569 直接读，返回值／stdout／rc=2 三处外露 | 新增 `_verified_checkpoint_lines`（读端取检查点内容的唯一口径：持有本次门已核行即原样用，否则现场验链、只用其返回值）；`_registered_shard_inventory`／`_d2_registered_claims`／`_d2_registered_sources`／`_load_d2_rows` 增可选 `checkpoint_lines` 并改走该口径；`_require_d2_lines` 返回读回的合并行；`run_batch` 完整批直接取门的返回，`--only` 走同一归属核验、不强求欠批齐备、不写正式 D2 行、`batch_complete=False` | `test_bind14_d2_readback_consumes_verified_lines_not_reread`（父版门内交错读回 16 键翻转 → 修后按原已核视图拒「来源片不完整…应列 2 片」、读端零写入；带外直调静止 forged 盘面同样先验链）；`test_bind14_d2_full_batch_claim_consumes_gate_returned_rows`（父版返回 `d2_claim_ok=True` → 修后受控拒）；`test_bind14_d2_only_subset_readback_verified_and_claim_not_exposed`（父版返回值／stdout／rc=2 三处外露 → 修后受控拒、不外露；诚实盘面 `False / PASS / allowed`、rc=2、不写 D2 行）；`test_bind14_d2_only_subset_final_readback_goes_through_gate`（子集末读回先经链核门）；`test_bind14_d2_full_batch_claim_is_the_gate_return_value`（完整批 `d2_merged_rows` 就是门返回的对象——杀变异「门之后另读一遍」）。诚实跨前缀、未登记植入片、中性错名片三组对照由既有 bind11／bind12 用例钉住不回退 |
| 续算身份（B3） | 原清单只要有字典型 `protocol`，`runner.py:774` 续算便优先用它——顶层缺 `code_hashes["run_fixed.py"]` 键、缺整张表、顶层填 CRLF 实体哈希（无嵌套时本受控拒），各加正确七键 `protocol` 即被两入口接受并补发布；锚工具 `extract_identity_hashes`（只读顶层）对同一清单实际拒绝 | `runner.check_manifest_protocol`（新，两入口共用）：顶层五字段（`seed_base`／`version`／`rng`／`software_versions`／`code_hashes`）恒与当前协议逐字段相等；`protocol` 键存在时须为 JSON 对象且与当前协议相等（并存须一致，非对象不作未声明）。旧六键材料数据可读性不变、续算依既有规则受控拒 | `test_bind14_nested_protocol_cannot_shadow_top_level_driver_registration`（父版 6/9 非法例两入口接受并补发布 → 修后全部受控拒「续算协议」、零追加；诚实原生七键与两份一致的表示放行；六键清单／分片照常读出） |
| N1（写端逐行断言） | bind13 的 writer 用例只核检查点最后一行——attest 写端若回归文本模式，官方测试全绿（审核② M7 存活） | 测试侧补测（写端零改动）：四处写端实际产出逐行比规范字节（独立口径、锚工具 `canonical_line_bytes`、驱动 `_canonical_line` 三者相等），全文无 CR、显式 LF、无空行；`prev` 链与 D2 行内哈希各核；保留真实 `write_anchor`／`check_anchor` | `test_bind14_writer_every_line_canonical_bytes_no_cr`（父版即绿；变异 M7 首败「全文不得有 CR」、M7b 首败逐行字节对照 `b'{"kind": "attest", …'`——bind13 两条 writer 用例在 M7 下仍绿） |

### 引证与说明（绑定十四次）

- **父红的取法**：三段红都跑在本工作树、各红测提交的**直接父代码**上（段前核
  HEAD＝直接父、`scripts/` 零改动、只有测试文件带新用例），未建临时工作树或
  副本；判别器先逐行走完两个入口、把读数收齐才 `pytest.fail`，故红档能逐行
  给出两入口读数。行号取自各红测提交自带的测试文件，其后只在文件末尾追加。
- **B1 的「已声明」**：裁决措辞是「已声明的条件和阶段核回片头」且要求「保留
  合法对象」——bind12 ④ 的 `{sha256, keys}` 登记对象不带 `scenario`／`stage`
  而须放行，故未声明不作比对（见实现说明 §17 争议 1）。
- **B2 读端缺省自验链**：裁决「读端只消费验链返回的行」对带外直调同样成立，
  §25.8 争议一 (a) 的翻转随之关闭；代价是一条既有用例的 `match` 原位适配
  （`test_d2_ledger_binds_manifest_and_missing_line`：拒点由读端前移到链核的
  「摘要不符」，须拒不变）。`--only` 的验收同时看返回值、stdout 与退出码——
  实走 `main()`（返回对象取自 `run_batch` 的返回、stdout 取实际输出）。
- **B3 的顶层登记**：锚工具只读顶层 `code_hashes['run_fixed.py']`；实现取更严
  的「五字段逐字段相等」，并把嵌套非对象由静默忽略改为受控拒（见实现说明
  §17 争议 6）。
- **§16 三处小瑕**在实现说明 §17 登记勘误、原文保留；父红档（历史红档）不改。
