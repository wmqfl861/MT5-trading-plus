# B2 迭代线第三轮评审（对 fc854eb）的探针存档：mutations.py
# 原名：rr_mutations3.py；来源：定向变异驱动；插件沿用 docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py（原样拷成 mutprobe.py）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——定向变异（内存里改被评审模块的源码，不改文件；一次一个 pytest 进程，串行）。

用法（在被评审的工作树根目录）：python -B rr_mutations3.py <评审临时目录> [MUT_ID ...]
插件：docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py（第一轮评审留下的，原样拷到评审临时目录当 mutprobe.py）。
每处变异按计划逐个（文件, -k 表达式）起 pytest 子进程，第一个杀掉它的之后不再跑其余（KILLED）；
计划里全部通过记 SURVIVED。被杀只认测试失败（汇总行含 failed），不认收集/导入错误。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time

REPO = os.getcwd()
tmp = sys.argv[1]
want = [a for a in sys.argv[2:] if not a.startswith("--")]
PY = sys.executable
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
DT, LE, OF, SP, EV, RU, RD, LB, ST, WF, RG = (
    "mt5quant.research.iterate.data", "mt5quant.research.iterate.ledger", "mt5quant.research.iterate.official",
    "mt5quant.research.iterate.spread_input", "mt5quant.research.iterate.evaluator", "mt5quant.research.iterate.runner",
    "mt5quant.research.iterate.round1", "mt5quant.research.iterate.library", "mt5quant.research.iterate.strategies",
    "mt5quant.research.iterate.walkforward", "mt5quant.research.iterate.regime")
T_DA, T_LE, T_OF, T_SP, T_EV, T_R1, T_FE, T_WF = (
    "tests/test_iterate_data.py", "tests/test_iterate_ledger.py", "tests/test_iterate_official.py",
    "tests/test_iterate_spread_input.py", "tests/test_iterate_evaluator.py", "tests/test_iterate_round1.py",
    "tests/test_iterate_features.py", "tests/test_iterate_walkforward.py")
REL_OLD = ('    ledger.release_holdout(claim.claim_id)                  # 原子：claimed → released\n'
           '    frame = _read_bounded(data_root, symbol, timeframe, read_bound=EXPECTED_CUTOFF)\n')
REL_NEW = ('    frame = _read_bounded(data_root, symbol, timeframe, read_bound=EXPECTED_CUTOFF)\n'
           '    ledger.release_holdout(claim.claim_id)\n')
MUTS = {
    # ---- 留出段的闸（裁决五第 7 项、RS1）
    "HG1": ("load_holdout：先读盘、后记 released（发放前不再原子记为已用）", DT, [(REL_OLD, REL_NEW, 1)],
            [(T_DA, "holdout_claim_once or read_failure_after_release")]),
    "HG2": ("_claim_matches 不核对 ledger_uid（另一本影子台账的同号凭证可过）", DT,
            [('"claim_id", "identity", "content_sha256", "ledger", "ledger_uid", "purpose",',
              '"claim_id", "identity", "content_sha256", "ledger", "purpose",', 1)],
            [(T_DA, "claim_fields_are_bound or claim_from_another_ledger")]),
    "HG3": ("claim_holdout：revealed / failed 之后同身份可再领", LE,
            [("        if self.claims(identity):", "        if any(c.status in ('claimed', 'released') for c in self.claims(identity)):", 1)],
            [(T_DA, "holdout_claim_once"), (T_LE, "holdout_can_be_claimed_once")]),
    "HG4": ("正式库 release 不看状态（released 的凭证可再 release）", OF,
            [('" AND status=\'claimed\'",', '" AND 1=1",', 1)], [(T_OF, "holdout_claim_is_atomic")]),
    "HG5": ("load_holdout：不看记录状态（released 的凭证还能读）", DT,
            [('    if record["status"] != CLAIM_OPEN:', "    if False:", 1)], [(T_DA, "holdout_claim_once or read_failure_after_release")]),
    "HG6": ("load_holdout：内容绑定不核对本库此刻的指纹", DT,
            [("    if not content or content != claim.content_sha256:", "    if False:", 1)], [(T_DA, "content_binding")]),
    # ---- 模式与卡号映射（裁决五第 10 项）
    "MD1": ("check_mode：真实入口接受影子台账", RU, [("        if kind != OFFICIAL_KIND:", "        if False:", 1)],
            [(T_R1, "check_mode_refuses")]),
    "MD2": ("check_mode：彩排模式接受无标记的库", RU, [("        if not synthetic:", "        if False:", 1)], [(T_R1, "check_mode")]),
    "MD3": ("validate_card_map：不查覆盖", RU,
            [('    if missing:\n        raise ProtocolError(f"card_map 没有覆盖全部可评估名额', '    if False:\n        raise ProtocolError(f"card_map 没有覆盖全部可评估名额', 1)],
            [(T_OF, "card_map_must_cover_every_evaluable_slot"), (T_R1, "card_map_must_cover_all_slots_before_any_reservation")]),
    "MD4": ("预算不核对（台账预算不是 8 也跑）", RU, [("    if ledger.budget() != proto.TRIAL_BUDGET:", "    if False:", 1)],
            [(T_OF, "runner_refuses_ledger_whose_budget")]),
    # ---- 成本（裁决五'平仓成本'、RS4、RS6）
    "CB1": ("effective_model：不去薄桶", SP, [("        per[symbol].pop(h, None)", "        pass", 1)],
            [(T_SP, "thin_bucket_is_dropped or build_costs_uses_the_effective_model"), (T_EV, "thin_hour")]),
    "CB2": ("build_costs：跳过 effective_model（薄桶留在装配里）", EV,
            [("    effective, _thin = effective_model(spread_model, symbol,\n                                       min_days_per_hour=int(min_days_per_hour))",
              "    effective, _thin = spread_model, []", 1)], [(T_EV, "thin_hour or costs_are_spread_only")]),
    "CB3": ("水位互核关掉：样本数之和 ≤ tick 行数", SP, [("    if total_n > rows:", "    if False:", 1)],
            [(T_SP, "watermark_must_be_consistent")]),
    "CB4": ("水位互核关掉：覆盖天数 ≤ 跨度日期数", SP, [("    if max_days > span_days:", "    if False:", 1)],
            [(T_SP, "watermark_must_be_consistent")]),
    "CB5": ("spread-only 断言的阈值 0 改成 1", RU,
            [("if abs(float(m.get(k, 0.0))) > 0.0}", "if abs(float(m.get(k, 0.0))) > 1.0}", 1)],
            [(T_R1, "nonzero_cost_component_is_refused")]),
    "CB6": ("输入指纹不含水位（改水位元组不改身份）", SP,
            [('{"model": payload, "mode": mode, "watermarks": watermarks}', '{"model": payload, "mode": mode}', 1)],
            [(T_SP, "watermark_is_bound_into_the_input_fingerprint")]),
    # ---- 续跑 / 重放（RR2）
    "RR1": ("failed 不再是终态（同身份照跑）", RU, [('        if stage == "failed":', "        if False:", 1)],
            [(T_R1, "failed_slot_is_terminal")]),
    "RR2": ("到达主检验后的落盘失败也被 voided", RU, [("                if not reached:", "                if True:", 1)],
            [(T_R1, "recording_failure_after_primary")]),
    "RR3": ("已完成的名额不走重放分支（当作新试次重算重落）", RU, [('        if stage == "completed":', "        if False:", 1)],
            [(T_R1, "same_command_twice_replays")]),
    "RR4": ("重放不一致不拒绝（只在没存过时才拒绝）", RU,
            [('            if stored is None or _canonical(stored) != _canonical(payload):\n                raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}")',
              '            if stored is None:\n                raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}")', 1)],
            [(T_R1, "replay_mismatch_is_refused")]),
    "RR5": ("先计算、后占位（占位挪到 reached_primary 之前一刻；上一轮存活项 R3 的新形态）", RU,
            [('        res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])\n        rid = int(res["reservation_id"])',
              '        res = {"reservation_id": -1}\n        rid = -1', 1),
             ('            reached = True\n            ledger.advance(rid, "reached_primary")',
              '            res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])\n            rid = int(res["reservation_id"])\n            reached = True\n            ledger.advance(rid, "reached_primary")', 1)],
            [(T_R1, "reserve_happens_before_any_computation")]),
    # ---- 两个新定义（裁决五第 4、9 项）
    "DF1": ("window_target：窗口边界多含一根（> 改 ≥）", LB,
            [("(sup_li > t - window) & (sup_li > ex_li)", "(sup_li >= t - window) & (sup_li > ex_li)", 1)], [(T_FE, "mr_finite_window")]),
    "DF2": ("window_target：退出印不再清仓", LB,
            [("(sup_li > t - window) & (sup_li > ex_li)", "(sup_li > t - window)", 1)], [(T_FE, "mr_finite_window")]),
    "DF3": ("bb_mr_window：支撑印边界 < 改 ≤", LB, [("        sup_l, ex_l = z < -k, z >= 0", "        sup_l, ex_l = z <= -k, z >= 0", 1)],
            [(T_FE, "mr_finite_window_equals")]),
    "DF4": ("历史均值：不用 24 个月窗（用训练切片里全部月）", ST,
            [('        in_window = (table["month"].to_numpy() >= start_month) & (table["month"].to_numpy() < end_month.to_datetime64())',
              '        in_window = np.ones(len(table), dtype=bool)', 1)], [(T_FE, "hist_mean")]),
    "DF5": ("历史均值：最少观测 18 不生效", ST, [("        if n < HIST_MEAN_MIN_MONTHS:", "        if n < 0:", 1)],
            [(T_FE, "hist_mean_baseline_goes_flat")]),
    "DF6": ("历史均值：方向取反", ST, [('"direction": int(np.sign(mean))', '"direction": -int(np.sign(mean))', 1)], [(T_FE, "hist_mean")]),
    "DF7": ("历史均值：拟合用 time ≤ train_end（多含一根）", ST,
            [("        in_sample = bars[(times < cutoff).to_numpy()]", "        in_sample = bars[(times <= cutoff).to_numpy()]", 1)], [(T_FE, "hist_mean")]),
    "DF8": ("历史均值：月初锚不再要求落在上一个日历月", ST,
            [("        anchor_ok = bool(a1 > a0 and t[a0] >= prev_month_start and month_closed)", "        anchor_ok = bool(a1 > a0 and month_closed)", 1)],
            [(T_FE, "hist_mean")]),
    "DF9": ("历史均值：切片末月一律当已走完", ST,
            [("        month_closed = end < len(t) or t[-1] + np.timedelta64(3, \"D\") >= next_start", "        month_closed = True", 1)],
            [(T_FE, "hist_mean")]),
    "DF10": ("历史均值：薄月规则去掉", ST,
            [('                         & (table["bars"].fillna(0).astype(int) >= np.ceil(thin_share * med)))', '                         )', 1)],
            [(T_FE, "hist_mean")]),
    "DF11": ("历史均值：训练窗 24 改 12", ST, [("HIST_MEAN_TRAIN_MONTHS = 24", "HIST_MEAN_TRAIN_MONTHS = 12", 1)], [(T_FE, "hist_mean")]),
    "DF12": ("fit_slice：训练切片不带 t0 前一根（首月没有月初锚）", WF,
            [('    return bars.iloc[max(0, window["t0"] - 1):window["t1"]]', '    return bars.iloc[window["t0"]:window["t1"]]', 1)],
            [(T_FE, "hist_mean"), (T_WF, "fitted_strategy_is_refit")]),
    "DF13": ("折的预热条数 200 改 0", WF, [("ENGINE_WARMUP_BARS = 200", "ENGINE_WARMUP_BARS = 0", 1)],
             [(T_R1, "fold_runs_with_at_least_the_engine_warmup")]),
    "DF14": ("标 V3 的 DSR 用了 B2 口径序列", RU,
            [('    series_g3 = {k: v["oos_series_g3"]["ret"].to_numpy() for k, v in results.items()}',
              '    series_g3 = {k: v["oos_series"]["ret"].to_numpy() for k, v in results.items()}', 1)],
            [(T_R1, "dsr_labelled_v3_reconciles")]),
    # ---- 上一轮存活项的复查
    "A2": ("路由阈值边界：er ≥ 阈值 改成 er > 阈值", RG, [("trend = er >= self.threshold", "trend = er > self.threshold", 1)], [(T_FE, "er24")]),
    "F1": ("开发段标准：去掉'净收益 > 0'", RU,
           [("    passed = bool(net_positive and diff is not None and diff > 0)", "    passed = bool(diff is not None and diff > 0)", 1)],
           [(T_R1, "dev_standard_requires or order or improvement or end_to_end_with_shadow")]),
    "G1": ("封存：改进规格优先于首规格", RU,
           [("    for sid in (proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT):", "    for sid in (proto.ROUTING_IMPROVEMENT, proto.ROUTING_FIRST):", 1)],
           [(T_R1, "order or improvement or both_routing")]),
    "R1": ("试次身份：不含数据指纹", RD, [('"data_sha256": data_sha256,', '"data_sha256": "fixed",', 1)],
           [(T_R1, "data_fingerprint_is_part_of_the_trial_identity or slots")]),
}
log = os.path.join(tmp, "mutprobe.log")
ids = want or list(MUTS)
survived, not_applied = [], []
print("B2 第三轮评审 — 定向变异（内存里改被评审模块的源码，不改文件；一次一个 pytest 进程，串行）")
for mid in ids:
    what, module, spec, plan = MUTS[mid]
    res = []
    for f, k in plan:
        if os.path.exists(log):
            os.remove(log)
        env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=PLUGIN_DIR, PYTHONDONTWRITEBYTECODE="1",
                   MUT_ID=mid, MUT_MODULE=module, MUT_SPEC=json.dumps(spec), MUT_LOG=log)
        args = [PY, "-B", "-m", "pytest", f, "-q", "-p", "no:cacheprovider", "--tb=no", "-rf", "-p", "mutprobe"]
        if k:
            args += ["-k", k]
        t0 = time.time()
        p = subprocess.run(args, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8")
        lines = [l for l in p.stdout.splitlines() if l.strip()]
        summ = next((l for l in reversed(lines) if re.search(r"\d+ (passed|failed|error)", l)), "?")
        failed = [l for l in p.stdout.splitlines() if l.startswith("FAILED ")]
        applied = open(log, encoding="utf-8").read().splitlines() if os.path.exists(log) else []
        res.append((f, k, p.returncode, summ, failed, round(time.time() - t0, 1), bool(applied)))
        if p.returncode != 0:
            break
    if not res[0][6]:
        not_applied.append(mid)
        tail = (p.stdout + p.stderr).strip().splitlines()[-3:]
        print(f"{mid} {what}\n   变异没有生效（驱动/锚文本问题）：{res[0][3]}；{tail}")
        continue
    if res[-1][2] == 0:
        survived.append(mid)
        print(f"{mid} {what}\n   SURVIVED —— " + "；".join(f"{os.path.basename(f)}{'[' + k + ']' if k else ''} {s} ({t}s)" for f, k, rc, s, _, t, _ in res))
    else:
        f, k, rc, summ, failed, t, _ = res[-1]
        names = sorted({x.split("::")[-1].split("[")[0] for x in failed})
        print(f"{mid} {what}\n   KILLED by {os.path.basename(f)}{'[' + k + ']' if k else ''}: {summ} ({t}s)；变红："
              + "、".join(names[:6]) + ("…" if len(names) > 6 else ""))
applied_n = len(ids) - len(not_applied)
print(f"\n合计 {len(ids)} 处：生效 {applied_n}，被杀 {applied_n - len(survived)}，存活 {len(survived)}"
      + (f"（{', '.join(survived)}）" if survived else "") + f"，没有生效 {len(not_applied)}" + (f"（{', '.join(not_applied)}）" if not_applied else ""))
