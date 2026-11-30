"""B2 iter1 独立评审——复现检查，第 2 段（独立复算；可重复运行）。

用法（在被评审的工作树根目录）：
    python -B repro_analyse.py <评审临时目录> [--dry]

读第 1 段留下的 cap.pkl / ledger.jsonl / round.json（评审临时目录），做：
  P1 复现行 vs 已提交台账主口径 37 行、汇总里的多重检验（--dry 跳过）
  P2 PSR/DSR 按 Bailey & López de Prado (2014) 独立实现复算 + 零假设蒙特卡洛
  P3 绩效指标独立复算（夏普、回撤、逐年、换手、点差）
  P4 状态策略的 OOS 拼接独立重建（每根 bar 用哪个窗口、哪个状态、哪个被选策略）
  P5 选择规则独立复算（只用训练窗切片打分）
  P6 成本恒等式（逐笔两腿各半个点差、盈亏恒等式、无重叠持仓）
  P7 报告里的数字 vs 台账/汇总（--dry 跳过）
本脚本不读研究库、不跑行情。
"""
from __future__ import annotations

import json
import math
import os
import pickle
import sys
from statistics import NormalDist

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp = sys.argv[1]
dry = "--dry" in sys.argv[2:]
Z = NormalDist()
LEVEL = {"stop", "take_profit", "take_profit_gap"}
REASONS = {"signal", "stop", "take_profit", "stop_gap", "take_profit_gap", "time_stop",
           "end_of_data"}

with open(os.path.join(tmp, "cap.pkl"), "rb") as f:
    cap = pickle.load(f)
rep_rows = [json.loads(l) for l in open(os.path.join(tmp, "ledger.jsonl"), encoding="utf-8")
            if l.strip()]
rep_summary = json.load(open(os.path.join(tmp, "round.json"), encoding="utf-8"))
rep_trials = [r for r in rep_rows if r["kind"] == "trial"]
fail = 0


def check(ok: bool, what: str, detail: str = "") -> None:
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def section(title: str) -> None:
    print(f"\n=== {title} ===")


import mt5quant.research.iterate.runner as _runner  # noqa: E402
from mt5quant.research.iterate.walkforward import STATIC_MAP_KEYS  # noqa: E402

print("B2 iter1 review — reproduction analysis (phase 2)")
_argv = list(cap.get("argv") or [])
_argv = ["<研究库>" if i == 1 and _argv[:1] == ["--data-root"] else
         "<评审临时目录>\\…" if (isinstance(a, str) and os.path.isabs(a)) else a
         for i, a in enumerate(_argv)]
print("dry_run:", dry, "| elapsed_s(round):", f"{cap.get('elapsed_s', float('nan')):.1f}",
      "| argv:", _argv)
print("mt5quant.iterate.runner loaded from:", os.path.relpath(_runner.__file__, REPO))

# ---------------------------------------------------------------- P1
section(f"P1 复现 vs 已提交台账（复现行 {len(rep_trials)}）")
check(rep_rows[0]["kind"] == "observed_in_sample", "复现台账首行是 observed_in_sample")
check(rep_rows[0]["written_at_utc"] <= rep_trials[0]["written_at_utc"],
      "observed_in_sample 先于第一条 trial 写入",
      f"{rep_rows[0]['written_at_utc']} <= {rep_trials[0]['written_at_utc']}")
print("   复现的 code_version:", rep_rows[0]["code_version"])
if not dry:
    com_rows = [json.loads(l) for l in open(
        os.path.join(REPO, "docs/research/b2/trials-2026-11-30.jsonl"), encoding="utf-8")
        if l.strip()]
    com_main = {r["trial_id"]: r for r in com_rows if r["kind"] == "trial"
                and "variant" not in r}
    check(len(com_main) == 37, "已提交台账主口径行数 = 37", str(len(com_main)))
    fields = ["config", "config_hash", "windows", "oos_span", "dev_data_sha256", "dev_rows",
              "cost", "data_qualification", "dev_start_effective", "evaluator_version",
              "train_years", "all_dev_numbers_are_in_sample"]
    same_metrics = same_sens = same_sel = n_sel = 0
    diffs = []
    for r in rep_trials:
        c = com_main.get(r["trial_id"])
        if c is None:
            diffs.append(f"{r['trial_id']}: 已提交台账里没有")
            continue
        for f in fields:
            if r[f] != c[f]:
                diffs.append(f"{r['trial_id']}.{f}")
        same_metrics += all(r["metrics"].get(k) == v for k, v in c["metrics"].items())
        same_sens += all(r["sensitivity"][s].get(k) == v
                         for s, d in c["sensitivity"].items() for k, v in d.items())
        if "selections" in c:
            n_sel += 1
            same_sel += r["selections"] == c["selections"]
    print(f"   逐位相同：metrics {same_metrics}/37（已提交行的全部键）、sensitivity {same_sens}/37、"
          f"selections {same_sel}/{n_sel}；其它字段不同的个数 {len(diffs)}")
    for d in diffs[:20]:
        print("   -", d)
    check(same_metrics == 37 and same_sens == 37 and same_sel == n_sel and not diffs,
          "37 个试次的指标、敏感性、选择与已提交台账逐位相同")
    com_summary = json.load(open(os.path.join(REPO, "docs/research/b2/round1-2026-11-30.json"),
                                 encoding="utf-8"))
    a, b = rep_summary["multiple_testing"], com_summary["multiple_testing"]
    mt_eq = (a["n_trials"] == b["n_trials"] and a["n_eff"] == b["n_eff"]
             and a["n_oos_bars"] == b["n_oos_bars"]
             and all(a["per_trial"][k] == v for k, v in b["per_trial"].items()))
    check(mt_eq, "多重检验块与已提交汇总逐位相同", f"n_eff {a['n_eff']:.4f} vs {b['n_eff']:.4f}")
    check(rep_summary["regimes"] == com_summary["regimes"], "状态画像块与已提交汇总逐位相同")
    check(rep_summary["walk_forward"] == com_summary["walk_forward"],
          "逐窗选择块与已提交汇总逐位相同")

# ---------------------------------------------------------------- P2
section("P2 PSR / DSR 独立实现（Bailey & López de Prado 2014, JPM 40(5)）")


def psr(r, sr_star):
    n = len(r)
    sr = r.mean() / r.std(ddof=1)
    m = r - r.mean()
    m2, m3, m4 = (m ** 2).mean(), (m ** 3).mean(), (m ** 4).mean()
    g3, g4 = m3 / m2 ** 1.5, m4 / m2 ** 2          # 偏度、普通峰度（正态 = 3）
    inner = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr
    if inner <= 0:
        return 0.0
    return Z.cdf(math.sqrt(n - 1) * (sr - sr_star) / math.sqrt(inner))


def sr0(n_trials, var):
    if n_trials <= 1 or var <= 0:
        return 0.0
    g = 0.5772156649015329
    return math.sqrt(var) * ((1 - g) * Z.inv_cdf(1 - 1 / n_trials)
                             + g * Z.inv_cdf(1 - 1 / (n_trials * math.e)))


streams = cap["mt"]
names = list(streams)
n = len(streams[names[0]])
sr_pb = {k: streams[k].mean() / streams[k].std(ddof=1) for k in names}
emp = np.array([sr_pb[k] for k in names])
corr = np.corrcoef(np.vstack([streams[k] for k in names]))
eig = np.clip(np.linalg.eigvalsh(corr), 0, None)
p_ = eig[eig > 0] / eig.sum()
neff = math.exp(-float((p_ * np.log(p_)).sum()))
mt = rep_summary["multiple_testing"]
worst = 0.0
for k in names:
    v0 = 1.0 / (n - 1)
    mine = (psr(streams[k], 0.0), psr(streams[k], sr0(max(len(names), 2), v0)),
            psr(streams[k], sr0(len(names), emp.var(ddof=1))),
            psr(streams[k], sr0(int(round(neff)), emp.var(ddof=1))), sr_pb[k])
    row = mt["per_trial"][k]
    theirs = (row["psr0"], row["dsr_v0"], row["dsr_emp"], row["dsr_emp_neff"],
              row["sharpe_per_bar"])
    worst = max(worst, max(abs(x - y) for x, y in zip(mine, theirs)))
check(worst < 1e-12, f"{len(names)} 个试次 × PSR(0)/DSR(V₀)/DSR(经验)/DSR(N_eff)/每 bar 夏普 与独立实现一致",
      f"最大绝对差 {worst:.2e}")
check(abs(neff - mt["n_eff"]) < 1e-9, "有效试次数（特征值熵）独立复算一致",
      f"{neff:.4f} vs {mt['n_eff']:.4f}（N = {len(names)}）")
print(f"   V₀ = 1/(n−1) = {1.0 / (n - 1):.3e}；经验方差 Var(每 bar 夏普) = {emp.var(ddof=1):.3e}"
      f"（是 V₀ 的 {emp.var(ddof=1) * (n - 1):.1f} 倍）")
print(f"   SR₀：V₀ 口径 {sr0(len(names), 1.0 / (n - 1)):.5f}，经验口径 {sr0(len(names), emp.var(ddof=1)):.5f}；"
      f"最好的每 bar 夏普 {emp.max():.5f}")
dup_pairs = [(names[i], names[j]) for i in range(len(names)) for j in range(i + 1, len(names))
             if np.array_equal(streams[names[i]], streams[names[j]])]
print(f"   完全相同的收益流对数：{len(dup_pairs)}"
      + ("" if not dup_pairs else "：" + ", ".join(f"{a} == {b}" for a, b in dup_pairs)))
rng = np.random.default_rng(20261130)
psr_best, dsr_best = [], []
for _ in range(200):
    S = rng.normal(0.0, 0.001, (len(names), n))
    srs = S.mean(axis=1) / S.std(axis=1, ddof=1)
    b_ = int(np.argmax(srs))
    psr_best.append(psr(S[b_], 0.0))
    dsr_best.append(psr(S[b_], sr0(len(names), srs.var(ddof=1))))
psr_best, dsr_best = np.array(psr_best), np.array(dsr_best)
print(f"   零假设蒙特卡洛（200 次 × {len(names)} 条 iid 正态流 × {n} 根）：最好一条的 PSR(0) 均值 "
      f"{psr_best.mean():.3f}（≥0.95 的比例 {(psr_best >= 0.95).mean():.2f}），"
      f"DSR 均值 {dsr_best.mean():.3f}（≥0.95 的比例 {(dsr_best >= 0.95).mean():.2f}）")

# ---------------------------------------------------------------- P3 + P6
section("P3 绩效指标独立复算 + P6 成本恒等式（主口径）")
main = [d for d in cap["perf"] if d["n"] % 4 == 0]
check(len(main) == len(rep_trials) == (6 if dry else 37), "主口径 performance 调用数 = 试次数",
      str(len(main)))
cost = cap["cost"]
o_, c_ = cap["bars_cols"]["open"], cap["bars_cols"]["close"]
start = cap["wf"][0]["out"]["oos_start_idx"]
s_p90 = np.asarray(cost.spread_p90)[start:]
worst_metric = worst_cost = worst_pnl = 0.0
overlap = 0
for d, r in zip(main, rep_trials):
    ret, eq, sc, turn, expo = (d["ret"], d["equity"], d["spread_cost"], d["turnover"],
                               d["exposure"])
    tr = d["trades"]
    t = pd.to_datetime(pd.Series(d["time"]))
    span_days = (t.iloc[-1] - t.iloc[0]).total_seconds() / 86400.0
    years = span_days / 365.25
    bpy = (len(t) - 1) / years
    peak = np.maximum.accumulate(np.concatenate(([1.0], eq)))[1:]
    yearly = pd.Series(ret).groupby(t.dt.year.to_numpy()).sum()
    yearly_cost = pd.Series(sc).groupby(t.dt.year.to_numpy()).sum()
    m = r["metrics"]
    mine = {"total_return": eq[-1] - 1.0, "ann_return": (eq[-1] - 1.0) / years, "years": years,
            "sharpe": ret.mean() / ret.std(ddof=1) * math.sqrt(bpy),
            "max_drawdown": float((eq / peak - 1.0).min()),
            "mean_exposure": float(expo.mean()), "turnover_annual": turn.sum() / years,
            "spread_cost_total": sc.sum(), "spread_cost_annual": sc.sum() / years,
            "gross_return_before_cost": (eq[-1] - 1.0) + sc.sum(), "trades": len(tr),
            "win_rate": float((tr["pnl"] > 0).mean()) if len(tr) else None,
            "avg_bars_held": float(tr["bars_held"].mean()) if len(tr) else None}
    for k, v in mine.items():
        worst_metric = max(worst_metric, abs(v - m[k]))
    for k, v in yearly.items():
        worst_metric = max(worst_metric, abs(float(v) - m["yearly"][str(k)]))
    for k, v in yearly_cost.items():
        worst_metric = max(worst_metric, abs(float(v) - m["yearly_spread_cost"][str(k)]))
    if abs(bpy - d["bpy"]) > 1e-9:
        print("   bpy differs", bpy, d["bpy"])
    # P6：逐笔两腿成本
    ei = tr["entry_i"].to_numpy().astype(int)
    xi = tr["exit_i"].to_numpy().astype(int)
    units = tr["units"].to_numpy()
    side = np.where(tr["side"].to_numpy() == "long", 1.0, -1.0)
    overlap += int((ei[1:] < xi[:-1]).sum())
    pnl = (tr["exit_px"].to_numpy() - tr["entry_px"].to_numpy()) * units * side
    worst_pnl = max(worst_pnl, float(np.abs(pnl - tr["pnl"].to_numpy()).max(initial=0.0)),
                    abs(float(tr["pnl"].sum()) - float(eq[-1] - 1.0)),
                    abs(float(ret.sum()) - float(eq[-1] - 1.0)))
    leg_cost = np.zeros(len(tr))
    reason = tr["reason"].to_numpy()
    for q in range(len(tr)):
        s_j, s_x = s_p90[ei[q]], s_p90[xi[q]]       # 成交 bar 的小时点差（OOS 偏移）
        leg_cost[q] = units[q] * 0.5 * s_j * o_[start + ei[q]]
        ref = (tr["exit_px"].iloc[q] if reason[q] in LEVEL else
               (o_[start + xi[q]] if reason[q] in ("signal", "stop_gap") else c_[start + xi[q]]))
        leg_cost[q] += units[q] * 0.5 * s_x * ref
    worst_cost = max(worst_cost, abs(float(leg_cost.sum()) - float(sc.sum())))
    if "buy_hold" in r["trial_id"]:
        check(abs(units[0] * o_[start + ei[0]] - 1.0) < 1e-12, "买入持有入场名义 = 资金",
              f"{units[0] * o_[start + ei[0]]:.12f}")
check(worst_metric < 1e-12, "绩效指标（净值/年化/夏普/回撤/敞口/换手/点差/费前/笔数/胜率/均持）+ 逐年收益/逐年点差 "
      "独立复算与台账一致", f"最大绝对差 {worst_metric:.2e}")
check(worst_cost < 1e-12, "逐笔两腿各半个点差之和 = spread_cost 合计（点差取成交 bar 的纽约小时；"
      "入场按成交 bar 开盘价，出场按价位或成交价）", f"最大绝对差 {worst_cost:.2e}")
check(worst_pnl < 1e-12, "盈亏恒等式：每笔 pnl =（出场价−入场价）× 手数 × 方向；Σpnl = Σret = 期末权益−1",
      f"最大绝对差 {worst_pnl:.2e}")
check(overlap == 0, "没有任何两笔持仓在时间上重叠", str(overlap))
reasons = pd.concat([d["trades"]["reason"] for d in main]).value_counts().to_dict()
print("   出场原因合计（主口径）：", reasons)
check(set(reasons) <= REASONS, "出场原因都在文档枚举内")

# ---------------------------------------------------------------- P4 + P5
section("P4 OOS 拼接独立重建 + P5 选择规则独立复算（状态策略）")
series = cap["series"]
order = list(series)
min_trades, min_pos_years = 20, 2


def my_select(rule, state, rows):
    if rule == "static_map":
        return STATIC_MAP_KEYS.get(state)
    pool = [k for k in order if rows[k][0] is not None and (
        rule == "best_sharpe" or (rows[k][2] >= min_trades and rows[k][1] >= min_pos_years))]
    if not pool:
        return None
    best = max(pool, key=lambda k: rows[k][0])
    return None if rows[best][0] <= 0 else best


sel_ok = stitch_ok = 0
n_sel_checks = 0
bd_total = bd_pass = 0
for w in cap["wf"]:
    regime, rule, out = w["regime"], w["rule"], w["out"]
    wins = cap["sel"][regime]["windows"]
    contiguous = all(a["t2"] == b["t1"] for a, b in zip(wins, wins[1:]))
    check(contiguous and wins[0]["t1"] == start and wins[-1]["t2"] == len(o_),
          f"{regime}×{rule}: 测试窗首尾相接、无重叠；OOS = 首个测试窗起点 → 开发段终点",
          f"t1/t2 = {[(x['t1'], x['t2']) for x in wins]}")
    m = len(o_) - start
    e_des = np.zeros(m, dtype="int8")
    e_sd = np.full(m, np.nan)
    e_stop = np.full(m, np.nan)
    e_take = np.full(m, np.nan)
    e_ts = np.zeros(m)
    for wi, (win, rec) in enumerate(zip(wins, out["windows"])):
        check(win["year"] == rec["year"], f"{regime}×{rule}: 窗口 {wi} 的年份一致")
        for k, state in enumerate(out["states"]):
            rows = cap["sel"][regime]["scores"][(int(win["year"]), state)]
            mine = my_select(rule, state, rows)
            sel_ok += (mine == rec["selection"][state]["chosen"])
            n_sel_checks += 1
            if rule != "static_map":
                top = sorted([x for x in order if rows[x][0] is not None],
                             key=lambda x: -rows[x][0])[:3]
                sel_ok += ([t["key"] for t in rec["selection"][state]["top3"]] == top and all(
                    t["sharpe"] == rows[t["key"]][0] for t in rec["selection"][state]["top3"]))
                n_sel_checks += 1
            for i in range(win["t1"], win["t2"]):
                lab = int(out["labels"][i])
                if lab != k or mine is None:          # 这根 bar 的状态不是 k → 不动（保持 0/NaN）
                    continue
                cfg, des, sd = series[mine]
                e_des[i - start] = des[i]
                e_sd[i - start] = sd[i]
                e_stop[i - start] = cfg.stop_k if cfg.stop_k is not None else np.nan
                e_take[i - start] = cfg.take_k if cfg.take_k is not None else np.nan
                e_ts[i - start] = cfg.time_stop if cfg.time_stop is not None else 0.0
    a_des, a_sd, a_stop, a_take, a_ts = out["combined"]
    stitch_ok += (np.array_equal(a_des, e_des) and np.array_equal(a_sd, e_sd, equal_nan=True)
                  and np.array_equal(a_stop, e_stop, equal_nan=True)
                  and np.array_equal(a_take, e_take, equal_nan=True) and np.array_equal(a_ts, e_ts))
    # 年界：上一窗最后一根 bar 的决策须取自上一窗的被选者（不是下一窗的）
    for wa, wb, ra, rb in zip(wins, wins[1:], out["windows"], out["windows"][1:]):
        i = wa["t2"] - 1
        lab = int(out["labels"][i])
        if lab < 0:
            continue
        ka = ra["selection"][out["states"][lab]]["chosen"]
        kb = rb["selection"][out["states"][lab]]["chosen"]
        exp = series[ka][1][i] if ka is not None else 0
        alt = series[kb][1][i] if kb is not None else 0
        if exp != alt:
            bd_total += 1
            bd_pass += int(a_des[i - start] == exp)
    print(f"   {regime:<11} × {rule:<12} 逐窗被选者：" + " | ".join(
        f"{rec['year']}:" + "/".join(
            (rec["selection"][st]["chosen"] or "空仓").split("(")[0]
            + ("[vol]" if (rec["selection"][st]["chosen"] or "").endswith("]") else "")
            for st in out["states"]) for rec in out["windows"]))
check(sel_ok == n_sel_checks, f"选择规则独立复算与记录一致：{len(cap['wf'])} 条试次全部窗口/状态"
      f"（best/stable 只用训练窗 [t0,t1) 收益流切片打分；top3 及其夏普也一致）",
      f"{sel_ok}/{n_sel_checks}")
check(stitch_ok == len(cap["wf"]), f"OOS 组合序列独立重建与 combined 逐位相同（{len(cap['wf'])} 条）",
      str(stitch_ok))
check(bd_pass == bd_total, "年界：上一窗最后一根 bar 的目标方向取自上一窗的被选者（能区分的年界）",
      f"{bd_pass}/{bd_total}")

# ---------------------------------------------------------------- P7
if not dry:
    section("P7 报告数字 vs 台账/汇总（抽数；容差 = 报告末位半个单位）")
    lev3 = {r["trial_id"]: r for r in com_rows if r["kind"] == "trial"
            and r.get("variant") == "max_leverage_3"}
    lev3_summary = json.load(open(os.path.join(REPO, "docs/research/b2/round1-lev3-2026-11-30.json"),
                                  encoding="utf-8"))
    B = "single:ma_cross(fast=5,slow=15)"
    BH = "single:buy_hold()[full]"
    D204 = "single:donchian(entry_days=20,exit_days=4)"
    RSI2 = "single:rsi_mr(hi=90,lo=10,n=2)"
    S1B = "policy:S1_adx_ma:best_sharpe"
    S0B = "policy:S0_none:best_sharpe"
    keys = ["total_return", "sharpe", "max_drawdown", "spread_cost_total",
            "gross_return_before_cost", "trades", "win_rate", "turnover_annual", "mean_exposure"]

    def tol(e):                      # 报告打印值的末位半个单位；整数精确
        if isinstance(e, int):
            return 0.0
        s = repr(float(e))
        return 0.5 * 10 ** (-len(s.split(".")[1])) + 1e-12

    TK = ["total_return", "sharpe", "max_drawdown", "spread_cost_total", "gross_return_before_cost",
          "trades", "win_rate", "turnover_annual", "mean_exposure"]
    PK = ["total_return", "sharpe", "max_drawdown", "spread_cost_total", "trades"]
    LV = ["total_return", "sharpe", "max_drawdown"]
    rows = [("基线 净值/夏普/回撤/点差/费前/笔数/胜率/换手/敞口", com_main[B]["metrics"], TK,
             (-0.176, -0.40, -0.366, 0.129, -0.047, 2913, 0.37, 1358, 0.82)),
            ("买入持有 净值/夏普/回撤", com_main[BH]["metrics"], LV, (0.300, 0.42, -0.219)),
            ("唐奇安 20/4 净值/夏普/回撤", com_main[D204]["metrics"], LV, (0.167, 0.68, -0.067)),
            ("S1×滚动最优 净值/夏普/回撤/点差/笔数", com_main[S1B]["metrics"], PK,
             (0.127, 0.52, -0.085, 0.041, 1478)),
            ("S0×滚动最优 净值/夏普/回撤", com_main[S0B]["metrics"], LV, (0.062, 0.23, -0.173)),
            ("S2×静态映射 净值/夏普/回撤", com_main["policy:S2_vr_spike:static_map"]["metrics"], LV,
             (-0.332, -1.03, -0.425)),
            ("S3×滚动最优 净值/夏普/回撤", com_main["policy:S3_ma_slope:best_sharpe"]["metrics"], LV,
             (-0.052, -0.21, -0.174)),
            ("S1×静态映射 净值/夏普/回撤", com_main["policy:S1_adx_ma:static_map"]["metrics"], LV,
             (0.038, 0.14, -0.108)),
            ("rsi_mr(2,10,90) 净值/夏普/回撤/点差/费前", com_main[RSI2]["metrics"],
             ["total_return", "sharpe", "max_drawdown", "spread_cost_total", "gross_return_before_cost"],
             (0.137, 0.46, -0.070, 0.136, 0.273)),
            ("3 倍口径 S1×滚动最优 净值/夏普/回撤", lev3[S1B]["metrics"], LV, (0.258, 1.07, -0.070)),
            ("3 倍口径 基线 净值/夏普/回撤", lev3[B]["metrics"], LV, (-0.201, -0.41, -0.416)),
            ("3 倍口径 S0×滚动最优 净值/夏普/回撤", lev3[S0B]["metrics"], LV, (0.093, 0.49, -0.097))]
    n_ok = 0
    for label, m, kk, exp in rows:
        got = tuple(m[k] for k in kk)
        ok = all((abs(g - e) <= 0.5 + 1e-9) if isinstance(e, int) and e >= 100 else (
            (g == e) if isinstance(e, int) else abs(g - e) <= tol(e)) for g, e in zip(got, exp))
        n_ok += ok
        print(f"   {'ok ' if ok else 'XX '} {label}: 台账 " + "/".join(f"{g:.4f}" for g in got)
              + " ｜ 报告 " + "/".join(str(e) for e in exp))
    check(n_ok == len(rows), f"报告 §0/§3.3/§3.4/§3.7 抽查 {len(rows)} 行与台账一致", f"{n_ok}/{len(rows)}")

    def yr(tid):
        return [round(com_main[tid]["metrics"]["yearly"][y], 3) for y in ("2020", "2021", "2022", "2023")]

    exp_y = {B: (10.9, -12.3, -2.3, -13.8), BH: (24.8, -4.4, -0.3, 9.9), D204: (7.9, -0.8, 5.2, 4.4),
             S1B: (14.9, -1.0, -4.1, 2.9), S0B: (10.9, -1.1, -2.4, -1.2),
             "policy:S3_ma_slope:best_sharpe": (8.1, 1.5, -2.9, -11.9)}
    ok_y = all(all(abs(a - b) <= 0.05 + 1e-9 for a, b in zip([v * 100 for v in yr(t)], e))
               for t, e in exp_y.items())
    check(ok_y, "报告 §3.4 逐年收益表 6 行与台账一致")

    def late(tid):
        return sum(com_main[tid]["metrics"]["yearly"][y] for y in ("2021", "2022", "2023"))
    pos = [tid for tid, r in com_main.items() if r["metrics"]["total_return"] > 0]
    neg_late = [tid for tid in pos if late(tid) < 0]
    print(f"   净值为正 {len(pos)} 个，其中 2021–2023 合计为负 {len(neg_late)} 个（报告 §4.1：22 / 9）；"
          f"2021–2023：S1×最优 {late(S1B):+.3f}、S0×最优 {late(S0B):+.3f}、"
          f"ma_cross(10,30) {late('single:ma_cross(fast=10,slow=30)'):+.3f}、"
          f"rsi_mr(2,10,90) {late(RSI2):+.3f}、唐奇安 20/4 {late(D204):+.3f}、买入持有 {late(BH):+.3f}")
    check(len(pos) == 22 and len(neg_late) == 9, "报告 §4.1 的 22 / 9")

    def beat(a, b):
        ya, yb = com_main[a]["metrics"]["yearly"], com_main[b]["metrics"]["yearly"]
        return sum(1 for y in ya if ya[y] > yb[y])
    print(f"   S1×滚动最优 逐年好于基线 {beat(S1B, B)}/4、好于 S0 {beat(S1B, S0B)}/4（报告：3/4、3/4）；"
          f"胜率/笔数等见上")
    mtm = com_summary["multiple_testing"]
    order_ = sorted(mtm["per_trial"].items(), key=lambda kv: -(kv[1]["psr0"] or 0))
    print(f"   多重检验：N = {mtm['n_trials']}，N_eff = {mtm['n_eff']:.2f}；按 PSR(0) 排序 "
          f"每 bar 夏普/PSR(0)/DSR(V₀)/DSR(经验)/DSR(N_eff)：")
    for k, v in order_[:8]:
        print(f"     {k:<50} {v['sharpe_per_bar']:.5f} {v['psr0']:.3f} {v['dsr_v0']:.3f} "
              f"{v['dsr_emp']:.3f} {v['dsr_emp_neff']:.3f}")
    print(f"     其余 {len(order_) - 8} 个：PSR(0) 最大 {max(v['psr0'] for _, v in order_[8:]):.3f}，"
          f"最小 {min(v['psr0'] for _, v in order_):.3f}")
    l3 = lev3_summary["multiple_testing"]
    o3 = sorted(l3["per_trial"].items(), key=lambda kv: -(kv[1]["psr0"] or 0))
    rest3 = [(k, v) for k, v in o3[1:] if k != "policy:S1_adx_ma:stable_sharpe"]   # 去掉与最优逐位相同的孪生行
    print(f"   3 倍口径：N_eff = {l3['n_eff']:.2f}；最好 {o3[0][0]} "
          f"{o3[0][1]['psr0']:.3f} / {o3[0][1]['dsr_v0']:.3f} / {o3[0][1]['dsr_emp']:.3f} / "
          f"{o3[0][1]['dsr_emp_neff']:.3f}；其余 {len(rest3)} 个最大 "
          f"{max(v['psr0'] for _, v in rest3):.3f} / {max(v['dsr_v0'] for _, v in rest3):.3f} / "
          f"{max(v['dsr_emp'] for _, v in rest3):.3f} / {max(v['dsr_emp_neff'] for _, v in rest3):.3f}")
    above = [k for k, v in order_[8:] if (v["psr0"] or 0) > 0.829]
    print(f"   主口径：报告表 8 行之外 PSR(0) > 0.829 的试次 {len(above)} 个：{above}"
          f"（报告：'其余 29 个试次的 PSR(0) 都低于 0.829'）")
    check(max(r["metrics"]["capped_entries"] for r in lev3.values()) == 0,
          "报告 §3.7：上限 3 倍时没有入场触顶",
          str(max(r["metrics"]["capped_entries"] for r in lev3.values())))
    fam = {}
    for r in rep_trials:
        if r["trial_id"].startswith("single:"):
            key = r["config"]["family"] + ("[vol]" if r["config"]["sizing"] == "vol" else "")
            fam.setdefault(key, []).append((r["metrics"]["capped_share"] or 0.0) * 100)
    print("   主口径 capped_share 按族 %（本次复现；报告 §3.7 引 seq 77）：",
          {k: (round(min(v)), round(max(v))) for k, v in fam.items()})
    for r in rep_trials:
        if r["trial_id"].startswith("policy:"):
            print(f"     {r['trial_id']:<42} capped_share {(r['metrics']['capped_share'] or 0) * 100:.0f}%",
                  end=";")
    print()
    for reg in ("S1_adx_ma", "S2_vr_spike", "S3_ma_slope", "S0_none"):
        check(com_main[f"policy:{reg}:best_sharpe"]["metrics"]
              == com_main[f"policy:{reg}:stable_sharpe"]["metrics"]
              and com_main[f"policy:{reg}:best_sharpe"]["selections"]
              == com_main[f"policy:{reg}:stable_sharpe"]["selections"],
              f"{reg}: 稳定最优与滚动最优的 metrics、selections 逐位相同（报告 §0.8）")
    print("   S1×滚动最优逐窗选择（台账 selections；报告 §3.4 的表）：")
    for yy, d in com_main[S1B]["selections"].items():
        print(f"     {yy}: " + "; ".join(f"{s} → {v}" for s, v in d.items()))
    for name, info in com_summary["regimes"].items():
        d = info["diagnostics"]
        print(f"   状态画像 {name}: switches {d['switches']}, switch_rate {d['switch_rate'] * 100:.2f}%, "
              f"unlabeled {d['unlabeled_share'] * 100:.1f}%")
        for st in info["model"]["states"]:
            fw = d["forward"][st]
            print(f"     {st:<11} 占比 {d['occupancy'][st] * 100:.1f}%  平均持续 "
                  f"{(d['avg_run_bars'][st] or 0):.1f}  前瞻均值 {(fw['mean'] or 0) * 1e4:+.1f} bp  "
                  f"标准差 {(fw['std'] or 0) * 1e4:.0f} bp  自转移 {d['transitions'][st][st] * 100:.1f}%")

    def sens(tid, s):
        return (com_main[tid]["sensitivity"][s]["total_return"],
                com_main[tid]["sensitivity"][s]["sharpe"])
    for tid in (B, D204, RSI2, S1B, S0B):
        print(f"   敏感性 {tid}: 中位点差 {sens(tid, 'median_spread')[0]:+.3f}/{sens(tid, 'median_spread')[1]:+.2f}"
              f" | 加滑点 {sens(tid, 'slippage_0.1x_p90')[0]:+.3f}/{sens(tid, 'slippage_0.1x_p90')[1]:+.2f}"
              f" | ×1.5 {sens(tid, 'spread_x1.5')[0]:+.3f}/{sens(tid, 'spread_x1.5')[1]:+.2f}")
    mono = all(com_main[t]["sensitivity"]["median_spread"]["total_return"]
               >= com_main[t]["metrics"]["total_return"] - 1e-15
               and com_main[t]["sensitivity"]["slippage_0.1x_p90"]["total_return"]
               <= com_main[t]["metrics"]["total_return"] + 1e-15
               and com_main[t]["sensitivity"]["spread_x1.5"]["total_return"]
               <= com_main[t]["metrics"]["total_return"] + 1e-15 for t in com_main)
    check(mono, "37 个试次：中位点差净值 ≥ p90 净值 ≥ 加滑点净值、≥ 点差 ×1.5 净值（成本单调）")
    fams = {}
    for k, r in com_main.items():
        if k.startswith("single:"):
            fams.setdefault(r["config"]["family"], []).append(r)
    print("   按族（报告 §3.6）：")
    for fam_, rs in sorted(fams.items()):
        g = np.mean([r["metrics"]["gross_return_before_cost"] for r in rs])
        cst = np.mean([r["metrics"]["spread_cost_total"] for r in rs])
        print(f"     {fam_:<14} n={len(rs)} 费前 {g:+.3f} 点差 {cst:.3f} "
              f"点差/费前 {('—' if g <= 0 else f'{cst / g * 100:.0f}%')} 净值 "
              f"{np.mean([r['metrics']['total_return'] for r in rs]):+.3f} ×1.5 后 "
              f"{np.mean([r['sensitivity']['spread_x1.5']['total_return'] for r in rs]):+.3f}")
    yc = [v for k, r in com_main.items() if k.startswith("single:bb_mr") or (
        k.startswith("single:rsi_mr") and "n=2)" not in k) for v in r["metrics"]["yearly_spread_cost"].values()]
    print(f"   均值回归族逐年点差：{min(yc) * 100:.1f}% – {max(yc) * 100:.1f}%（报告：每年 0.4–1.8%）")

    # ------------------------------------------------------------ P8
    section("P8 成本口径差估计：本评估器的'买卖各半' vs 研究线裁决（三）C 的'Ask 腿按成交纽约小时计完整 p90'")
    h_, l_ = cap["bars_cols"]["high"], cap["bars_cols"]["low"]
    rows8 = []
    extra_tp_long = extra_tp_short = n_tp_long = n_tp_short = 0
    extra_pnl: dict = {}
    for d, r in zip(main, rep_trials):
        tid_key = r["trial_id"]
        tr = d["trades"]
        cost_b2 = cost_ask = 0.0
        for q in range(len(tr)):
            ei, xi = int(tr["entry_i"].iloc[q]), int(tr["exit_i"].iloc[q])
            u, px, xp, rsn = (tr["units"].iloc[q], tr["entry_px"].iloc[q], tr["exit_px"].iloc[q],
                              tr["reason"].iloc[q])
            long = tr["side"].iloc[q] == "long"
            s_e, s_x = s_p90[ei], s_p90[xi]
            o_e, h_x, l_x = o_[start + ei], h_[start + xi], l_[start + xi]
            ref = xp if rsn in LEVEL else (o_[start + xi] if rsn in ("signal", "stop_gap")
                                           else c_[start + xi])
            cost_b2 += u * (0.5 * s_e * o_e + 0.5 * s_x * ref)
            cost_ask += u * (s_e * o_e if long else s_x * ref)      # 多头的 Ask 腿是入场，空头的 Ask 腿是出场
            if rsn == "take_profit":                                  # 止盈触发门槛：中间价口径 vs Bid bar 口径
                extra = False
                if long:
                    n_tp_long += 1
                    extra = h_x < o_e + s_e * o_e + (xp - px)              # Bid 基准下要求 high ≥ 入场 Ask + k·ATR
                    extra_tp_long += int(extra)
                else:
                    n_tp_short += 1
                    extra = l_x + s_x * l_x > o_e - (px - xp)             # Bid 基准下要求 Ask ≤ 入场 Bid − k·ATR
                    extra_tp_short += int(extra)
                extra_pnl[tid_key] = extra_pnl.get(tid_key, 0.0) + (
                    float(tr["pnl"].iloc[q]) if extra else 0.0)
        rows8.append((r["trial_id"], r["config"].get("family", r["config"].get("type")),
                      float(d["spread_cost"].sum()), cost_ask))
    diffs = np.array([a - b for _, _, b, a in rows8])
    print(f"   37 个主口径试次，同一批成交：点差合计'买卖各半' Σ={sum(b for _, _, b, _ in rows8):.4f}，"
          f"'Ask 腿全额' Σ={sum(a for _, _, _, a in rows8):.4f}；逐试次差（Ask 腿 − 各半）"
          f"最小 {diffs.min():+.4f}、最大 {diffs.max():+.4f}（占初始资金）")
    fam8 = {}
    for tid, fam, b, a in rows8:
        fam8.setdefault(fam, []).append((b, a))
    for fam, v in sorted(fam8.items()):
        print(f"     {fam:<15} n={len(v):>2} 各半 {np.mean([x[0] for x in v]):.4f} → Ask 腿 {np.mean([x[1] for x in v]):.4f}"
              f"（平均差 {np.mean([x[1] - x[0] for x in v]):+.4f}）")
    for tid, fam, b, a in sorted(rows8, key=lambda x: -abs(x[3] - x[2]))[:5]:
        print(f"     差最大：{tid:<50} 各半 {b:.4f} → Ask 腿 {a:.4f}（{a - b:+.4f}）")
    print(f"   止盈触发：多头 {n_tp_long} 笔里 {extra_tp_long} 笔、空头 {n_tp_short} 笔里 {extra_tp_short} 笔在 Bid bar 基准下"
          f"不会触发（中间价口径把止盈门槛放宽了约一个点差宽度）；止损门槛两种基准相同")
    top_extra = sorted(extra_pnl.items(), key=lambda kv: -abs(kv[1]))[:5]
    print("   这些止盈在台账里记到的盈亏合计（占初始资金；Bid 基准下这些笔会继续持有，结果未知，"
          "这里的数是乐观偏差的上界）最大的五个试次：" +
          "；".join(f"{k.split(':')[-1][:34]} {v:+.4f}" for k, v in top_extra))
    check(True, "（P8 是口径差估计：同一批成交只换点差计法，不重跑路径；不是新的试次，数字同属开发段样本内）")
    sm_path = os.path.join(cap["argv"][1], "costs", "spread_model.json")
    if os.path.exists(sm_path):
        doc = json.load(open(sm_path, encoding="utf-8"))
        wm = doc.get("watermarks") or {}
        vals = []
        for v in wm.values():
            vals += list(v.values()) if isinstance(v, dict) else ([v] if not isinstance(v, (list, tuple)) else list(v))
        nums = [int(x) for x in vals if isinstance(x, (int, float)) or (isinstance(x, str) and x.isdigit())]
        if nums:
            lo, hi = min(nums), max(nums)
            print(f"   点差模型 watermarks：{pd.to_datetime(lo, unit='ms')} → {pd.to_datetime(hi, unit='ms')}"
                  f"（model_sha256 {doc.get('model_sha256', '')[:8]}…）；代码只核对了模式/分桶/采样/哈希，"
                  f"没有把水位和研究上界（cutoff 2025-10-24）比过")

print(f"\nSUMMARY: fail={fail} (0 = 全部检查通过)")
