"""B2 迭代线复审——定向变异（内存里改被评审模块的源码，不改文件；一次一个 pytest 进程，串行）。

用法（在被评审的工作树根目录）：python -B rr_mutations.py <评审临时目录> [MUT_ID ...]
插件：docs/reviews/probes/2026-11-30-b2-iter1-review-mutprobe.py（上一轮评审留下的，原样复用）。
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
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))      # mutprobe.py（上一轮评审的插件，原样拷到评审临时目录）
F, RG, ST, RU, RD, LE, OF, SP, DT, EV, WF = (
    "mt5quant.research.iterate.features", "mt5quant.research.iterate.regime",
    "mt5quant.research.iterate.strategies", "mt5quant.research.iterate.runner",
    "mt5quant.research.iterate.round1", "mt5quant.research.iterate.ledger",
    "mt5quant.research.iterate.official", "mt5quant.research.iterate.spread_input",
    "mt5quant.research.iterate.data", "mt5quant.research.iterate.evaluator",
    "mt5quant.research.iterate.walkforward")
T_FE, T_R1, T_DA, T_LE, T_OF, T_SP, T_EV, T_WF = (
    "tests/test_iterate_features.py", "tests/test_iterate_round1.py", "tests/test_iterate_data.py",
    "tests/test_iterate_ledger.py", "tests/test_iterate_official.py", "tests/test_iterate_spread_input.py",
    "tests/test_iterate_evaluator.py", "tests/test_iterate_walkforward.py")
T_RG = T_R1
ROUTER = "router or er24 or route_feature or no_route"
MUTS = {
    "A1": ("路由阈值用错：改进名额也用首规格的阈值（参数被忽略）", ST,
           [('lab = route_labels(bars, float(p["er_threshold"]))', 'lab = route_labels(bars, float(ER_THRESHOLDS[0]))', 1)],
           [(T_FE, ROUTER), (T_R1, "slots or order or improvement")]),
    "A2": ("路由阈值边界：er ≥ 阈值 改成 er > 阈值", RG,
           [("trend = er >= self.threshold", "trend = er > self.threshold", 1)], [(T_FE, "er24")]),
    "A3": ("阈值比较的方向：er ≥ 阈值 改成 er ≤ 阈值（越阈的含义反了）", RG,
           [("trend = er >= self.threshold", "trend = er <= self.threshold", 1)], [(T_FE, "er24 or router")]),
    "B1": ("波动比的方向：vol_ratio ≥ 1.5 空仓 改成 ≤ 1.5 空仓", RG,
           [("flat = (vr >= self.vol_ratio_max)", "flat = (vr <= self.vol_ratio_max)", 1)], [(T_FE, "er24")]),
    "B2": ("波动比的方向：24/120 改成 120/24", F,
           [('"vol_ratio": (vol_f / vol_s).where(vol_s > 0),', '"vol_ratio": (vol_s / vol_f).where(vol_f > 0),', 1)],
           [(T_FE, "route_feature or er24")]),
    "C1": ("方向过滤：trend_long 与 trend_short 的 clip 互换", ST,
           [("np.where(lab == 0, np.clip(trend, 0, 1),\n                       np.where(lab == 1, np.clip(trend, -1, 0),",
            "np.where(lab == 0, np.clip(trend, -1, 0),\n                       np.where(lab == 1, np.clip(trend, 0, 1),", 1)],
           [(T_FE, "router")]),
    "C2": ("方向过滤：去掉 clip，趋势状态里多空都做", ST,
           [("np.where(lab == 0, np.clip(trend, 0, 1),\n                       np.where(lab == 1, np.clip(trend, -1, 0),",
            "np.where(lab == 0, trend,\n                       np.where(lab == 1, trend,", 1)], [(T_FE, "router")]),
    "C3": ("方向取反：chg > 0 归 trend_short", RG,
           [("(0, trend & (chg > 0)),\n                      (1, trend & (chg < 0)),", "(0, trend & (chg < 0)),\n                      (1, trend & (chg > 0)),", 1)],
           [(T_FE, "er24 or router")]),
    "D1": ("无路由对照：冲突时取趋势信号而不是空仓", ST,
           [('return _series(np.where(conflict, 0, merged), bars.index)', 'return _series(np.where(conflict, trend, merged), bars.index)', 1)],
           [(T_FE, "no_route")]),
    "D2": ("无路由对照：冲突时取震荡信号而不是空仓", ST,
           [('return _series(np.where(conflict, 0, merged), bars.index)', 'return _series(np.where(conflict, rng, merged), bars.index)', 1)],
           [(T_FE, "no_route")]),
    "D3": ("无路由对照：同向也当冲突（两信号都非零即空仓）", ST,
           [("conflict = (trend != 0) & (rng != 0) & (trend != rng)", "conflict = (trend != 0) & (rng != 0)", 1)],
           [(T_FE, "no_route")]),
    "D4": ("无路由对照：'冲突空仓'那一项删掉（等价变异：sign(1 + −1) 本来就是 0）", ST,
           [('return _series(np.where(conflict, 0, merged), bars.index)', 'return _series(merged, bars.index)', 1)],
           [(T_FE, "no_route")]),
    "E1": ("改进规格在首规格达标时也被评估", RU,
           [("if slot.slot_id == proto.ROUTING_FIRST and not meets_standard(proto.ROUTING_FIRST):",
             "if slot.slot_id == proto.ROUTING_FIRST:", 1)], [(T_R1, "order or improvement")]),
    "E2": ("评估顺序：路由首规格排到无路由对照之前（判定时对照还没算）", RD,
           [("order = [NO_ROUTE, ROUTING_FIRST]", "order = [ROUTING_FIRST, NO_ROUTE]", 1)], [(T_R1, "order or improvement or slots")]),
    "F1": ("开发段标准：去掉'净收益 > 0'", RU,
           [("passed = bool(net_positive and diff is not None and diff > 0)", "passed = bool(diff is not None and diff > 0)", 1)],
           [(T_R1, "order or improvement or end_to_end_with_shadow")]),
    "F2": ("开发段标准：去掉'日净夏普差 > 0'", RU,
           [("passed = bool(net_positive and diff is not None and diff > 0)", "passed = bool(net_positive and diff is not None)", 1)],
           [(T_R1, "order or improvement")]),
    "G1": ("封存：改进规格优先于首规格", RU,
           [("for sid in (proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT):\n        if sid in results and _dev_standard(results[sid], results.get(proto.NO_ROUTE))[\"passed\"]:",
            "for sid in (proto.ROUTING_IMPROVEMENT, proto.ROUTING_FIRST):\n        if sid in results and _dev_standard(results[sid], results.get(proto.NO_ROUTE))[\"passed\"]:", 1)],
           [(T_R1, "order or improvement")]),
    "H1": ("历史均值基准：拟合用 time ≤ train_end（多含一根）", ST,
           [('mask = pd.to_datetime(bars["time"]) < pd.Timestamp(train_end)', 'mask = pd.to_datetime(bars["time"]) <= pd.Timestamp(train_end)', 1)],
           [(T_FE, "hist_mean")]),
    "H2": ("历史均值基准：R_t 的锚点取成 t + 365 天（未来）", ST,
           [("anchor = times - pd.Timedelta(days=HIST_MEAN_DAYS)", "anchor = times + pd.Timedelta(days=HIST_MEAN_DAYS)", 1)],
           [(T_FE, "hist_mean or ROUND1 or do_not_depend")]),
    "J1": ("延迟一根：其实没延迟", RD,
           [("delayed = np.concatenate((np.zeros(1, dtype=\"int64\"), values[:-1]))", "delayed = values", 1)],
           [(T_R1, "fold_variants")]),
    "K1": ("×2 压力其实跑的是 ×1.5", RD,
           [('("x2", scaled(costs, PRESSURE_SCALES[1])),', '("x2", scaled(costs, PRESSURE_SCALES[0])),', 1)],
           [(T_R1, "fold_variants")]),
    "K2": ("滑点敏感性其实没加滑点", RD,
           [("slippage_fraction=SLIPPAGE_SENSITIVITY))):", "slippage_fraction=0.0))):", 1)], [(T_R1, "fold_variants")]),
    "L1": ("点差水位：等于上界也放行", SP, [("if last_ms >= bound_ms:", "if last_ms > bound_ms:", 1)], [(T_SP, None)]),
    "M1": ("NaT 行又被谓词静默丢弃", DT,
           [('predicate = (t < read_bound.to_pydatetime()) | t.is_null()', "predicate = (t < read_bound.to_pydatetime())", 1)],
           [(T_DA, "nat")]),
    "N1": ("研究上界不再钉住（声明什么都行）", DT, [("if declared != expected:", "if False:", 1)], [(T_DA, "rewritten or early")]),
    "N2": ("开发视图的读上界挪后一年", DT,
           [("frame = _read_bounded(data_root, symbol, timeframe, read_bound=holdout_start,",
            "frame = _read_bounded(data_root, symbol, timeframe, read_bound=holdout_start_of(cutoff, holdout_years - 1) if holdout_years > 1 else holdout_start,", 1)],
           [(T_DA, "dev_view")]),
    "O1": ("影子台账：留出段可以重复领取", LE, [("if self.claims(identity):", "if False:", 1)], [(T_LE, "holdout")]),
    "P1": ("load_holdout：不再看凭证是否已结算", DT,
           [("if ledger.claim_status(claim.claim_id) != CLAIM_OPEN:", "if False:", 1)], [(T_DA, "holdout")]),
    "P2": ("load_holdout：不核对凭证身份", DT,
           [("if claim.identity != expected_identity:", "if False:", 1)], [(T_DA, "holdout or other_data")]),
    "Q1": ("领取表去掉 UNIQUE 约束", OF, [('holdout_identity TEXT NOT NULL UNIQUE,', 'holdout_identity TEXT NOT NULL,', 1)],
           [(T_OF, "holdout")]),
    "Q2": ("领取表：失败不结算也能再领（finish 不改状态）", OF,
           [('"UPDATE b2_holdout_claims SET status=?, finished_utc=? WHERE claim_id=?"', '"UPDATE b2_holdout_claims SET status=?, finished_utc=? WHERE 0 AND claim_id=?"', 1)],
           [(T_OF, "holdout")]),
    "R1": ("试次身份：不含数据指纹", RD, [('"data_sha256": data_sha256,', '"data_sha256": "fixed",', 1)],
           [(T_R1, "slots or end_to_end_with_official")]),
    "R2": ("试次身份：不含代码指纹", RD, [('"strategy_sha": strategy_sha,', '"strategy_sha": "fixed",', 1)], [(T_R1, "slots")]),
    "R3": ("runner：先计算、后占位（占位挪到 reached_primary 之前一刻）", RU,
           [('''        res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])
        rid = res["reservation_id"]''',
             '''        res = {"reservation_id": -1}
        rid = res["reservation_id"]''', 1),
            ('''            reached = True
            ledger.advance(rid, "reached_primary")''',
             '''            reached = True
            res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])
            rid = res["reservation_id"]
            ledger.advance(rid, "reached_primary")''', 1)],
           [(T_R1, "end_to_end_with_shadow")]),
    "S1": ("既往暴露的 74 不计入 N", RU,
           [("n_trials = max(2, n0 + proto.PRIOR_EXPOSURE_N + ledger.used())", "n_trials = max(2, n0 + ledger.used())", 1)],
           [(T_R1, "end_to_end_with_shadow")]),
    "T1": ("ER24：flat 不覆盖趋势/震荡（顺序反了）", RG,
           [("(0, trend & (chg > 0)),\n                      (1, trend & (chg < 0)),\n                      (3, flat))",
            "(3, flat),\n                      (0, trend & (chg > 0)),\n                      (1, trend & (chg < 0)))", 1)], [(T_FE, "er24")]),
    "T2": ("ER24：预热不足（NaN）不再空仓", RG,
           [("flat = (vr >= self.vol_ratio_max) | vr.isna() | er.isna() | chg.isna()", "flat = (vr >= self.vol_ratio_max)", 1)],
           [(T_FE, "er24 or router")]),
    "V1": ("缺桶小时的 min_days 不取 policy（薄桶小时放行开仓）", EV,
           [("min_days_per_hour=int(policy.min_days_per_hour))", "min_days_per_hour=0)", 1)],
           [(T_EV, "entry_policy or missing_bucket")]),
    "W1": ("缺桶回退：按请求的统计量取最大值而不是最大 p90", SP,
           [("fallback = max(s.p90 for s in valid.values())", "fallback = max(getattr(s, stat) for s in valid.values())", 1)],
           [(T_SP, "hour_table")]),
    "X1": ("路由：震荡状态里跑的是趋势信号", ST,
           [("np.where(lab == 2, rng, 0)))", "np.where(lab == 2, trend, 0)))", 1)], [(T_FE, "router")]),
    "X2": ("路由：flat 状态不空仓（跑震荡）", ST,
           [("np.where(lab == 2, rng, 0)))", "np.where(lab == 2, rng, rng)))", 1)], [(T_FE, "router")]),
    "Y1": ("折的切片不带预热条", WF,
           [("return slice(max(0, window[\"t1\"] - int(lookback)), window[\"t2\"])", "return slice(window[\"t1\"], window[\"t2\"])", 1)],
           [(T_WF, "refit or pregenerated or fold_returns"), (T_R1, "end_to_end_with_shadow")]),
    "Y2": ("折的样本外收益多算一根预热条", WF,
           [("prev = equity[t1_offset - 1] if t1_offset > 0 else float(result.initial_capital)",
            "prev = equity[t1_offset - 2] if t1_offset > 1 else float(result.initial_capital)", 1)],
           [(T_WF, "fold_returns")]),
    "Z1": ("点差成本装配：滑点不是零（缺省 0.1）", EV,
           [("slip = SlippageModel(spread_model, spread_fraction=float(slippage_fraction),",
            "slip = SlippageModel(spread_model, spread_fraction=float(slippage_fraction) or 0.1,", 1)], [(T_EV, "spread_only or pressure")]),
    "Z2": ("点差成本装配：佣金不是零", EV,
           [("commission=CommissionModel(default_per_lot=0.0)", "commission=CommissionModel(default_per_lot=1.0)", 1)],
           [(T_EV, "spread_only or long_round_trip or pipeline")]),
}
log = os.path.join(tmp, "mutprobe.log")
ids = want or list(MUTS)
survived = []
not_applied = []
print("B2 复审 — 定向变异（内存里改被评审模块的源码，不改文件；一次一个 pytest 进程，串行）")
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
