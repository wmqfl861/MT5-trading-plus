"""B2 iter1 独立评审——复现检查，第 1 段（跑一轮并抓取中间量；只跑一次）。

用法（在被评审的工作树根目录）：
    python -B repro_run.py <研究库 data_research> <评审临时目录> [--dry]

--dry：用合成研究库 + 小策略集演练本驱动（不碰真实研究库），只为调试驱动本身。
真实运行走 scripts/research/b2_iterate.py 的 main()（runpy，run_name="__main__"），
台账与汇总写到 <评审临时目录>（用完删除）。抓取的中间量存 <评审临时目录>/cap.pkl，
供 repro_analyse.py 做独立复算。驱动只包住 runner 的四个入口做旁路记录、原样转调，
不改任何被评审文件。
"""
from __future__ import annotations

import os
import pickle
import runpy
import sys
import time

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
data_root, tmp = sys.argv[1], sys.argv[2]
dry = "--dry" in sys.argv[3:]
TRAIN_YEARS = 1 if dry else 3
os.makedirs(tmp, exist_ok=True)

import mt5quant.research.iterate.runner as runner  # noqa: E402
from mt5quant.research.iterate.walkforward import plan_yearly_windows  # noqa: E402

cap: dict = {"perf": [], "wf": [], "sel": {}, "mt": None, "cost": None, "bars_cols": None}
orig_perf, orig_wf, orig_rs, orig_mt = (runner.performance, runner.walk_forward,
                                        runner.restricted_sims, runner.multiple_testing)


def _perf(res, *, bpy):
    i = len(cap["perf"])
    main = i % 4 == 0          # record()：主口径 1 次 + 敏感性 3 次，循环
    d = {"time": np.asarray(res.time), "ret": np.asarray(res.ret),
         "trades": res.trades.copy(), "n": i}
    if main:
        d.update({"equity": np.asarray(res.equity), "spread_cost": np.asarray(res.spread_cost),
                  "turnover": np.asarray(res.turnover), "position": np.asarray(res.position),
                  "exposure": np.asarray(res.exposure), "bpy": float(bpy),
                  "blocked": int(res.blocked_entries), "unsized": int(res.unsized_entries),
                  "capped": int(res.capped_entries)})
    cap["perf"].append(d)
    return orig_perf(res, bpy=bpy)


def _wf(bars, feats, regime, series_by_key, cost, **k):
    out = orig_wf(bars, feats, regime, series_by_key, cost, **k)
    slim = {key: out[key] for key in ("windows", "states", "oos_start_idx")}
    slim["labels"] = np.asarray(out["labels"])
    slim["combined"] = tuple(np.asarray(a) for a in out["combined"])
    cap["wf"].append({"rule": k.get("rule"), "regime": regime.name, "out": slim})
    cap["cost"] = cost
    cap["bars_cols"] = {c: np.asarray(bars[c]) for c in ("time", "open", "high", "low", "close")}
    cap["series"] = {key: (cfg, np.asarray(ser.desired), np.asarray(ser.size_dist))
                     for key, (cfg, ser) in series_by_key.items()}
    return out


def _rs(bars, regime, series_by_key, cost, labels):
    """独立复算"只用训练窗打分"：自己从 ret 切片算夏普/正收益年数/开仓数，不调 _select。"""
    out = orig_rs(bars, regime, series_by_key, cost, labels)
    times = bars["time"]
    n = len(bars)
    bpy_all = (n - 1) / ((pd.to_datetime(times).iloc[-1] - pd.to_datetime(times).iloc[0])
                         .total_seconds() / 86400.0 / 365.25)
    years = pd.to_datetime(times).dt.year.to_numpy()
    windows = plan_yearly_windows(times, train_years=TRAIN_YEARS)
    rec = {}
    for w in windows:
        t0, t1 = w["t0"], w["t1"]
        yr = years[t0:t1]
        for k, state in enumerate(regime.states):
            rows = {}
            for key in series_by_key:
                sim = out[(key, state)]
                r = np.asarray(sim.ret)[t0:t1]
                std = float(r.std(ddof=1))
                score = None if std <= 0 else float(r.mean()) / std * float(np.sqrt(bpy_all))
                pos_years = int(sum(1 for y in np.unique(yr) if r[yr == y].sum() > 0))
                n_tr = int(((sim.trades["entry_i"] >= t0) & (sim.trades["entry_i"] < t1)).sum())
                rows[key] = (score, pos_years, n_tr)
            rec[(int(w["year"]), state)] = rows
    cap["sel"][regime.name] = {"bpy_all": float(bpy_all), "windows": windows, "scores": rec,
                               "n_sims": len(out)}
    return out


def _mt(oos_returns, *, n_trials):
    cap["mt"] = {k: np.asarray(v, dtype="float64") for k, v in oos_returns.items()}
    return orig_mt(oos_returns, n_trials=n_trials)


runner.performance = _perf
runner.walk_forward = _wf
runner.restricted_sims = _rs
runner.multiple_testing = _mt

argv = ["b2_iterate.py", "--data-root", data_root,
        "--ledger", os.path.join(tmp, "ledger.jsonl"), "--out", os.path.join(tmp, "round.json"),
        "--variant", "review_repro"]
if dry:
    from mt5quant.research.iterate import library
    runner.STRATEGY_LIBRARY = (
        library.StrategyConfig("ma_cross", {"fast": 5, "slow": 15}, stop_k=2.0, take_k=3.0,
                               role="baseline"),
        library.StrategyConfig("donchian", {"entry_days": 20, "exit_days": 10}, stop_k=3.0),
        library.StrategyConfig("bb_mr", {"n": 20, "k": 2.0}, stop_k=2.0, time_stop=96),
        library.StrategyConfig("buy_hold", {}, sizing="full", selectable=False, role="reference"))
    runner.POLICY_PLAN = (("S3_ma_slope", ("static_map", "best_sharpe")),)
    argv += ["--train-years", "1"]

t0 = time.time()
sys.argv = argv
code = None
real_stdout = sys.stdout
with open(os.path.join(tmp, "run_stdout.log"), "w", encoding="utf-8") as logf:
    sys.stdout = logf
    try:
        runpy.run_path(os.path.join(REPO, "scripts", "research", "b2_iterate.py"),
                       run_name="__main__")
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdout = real_stdout
elapsed = time.time() - t0
cap["elapsed_s"] = elapsed
cap["argv"] = argv[1:]
with open(os.path.join(tmp, "cap.pkl"), "wb") as f:
    pickle.dump(cap, f)
print(f"dry={dry} exit={code} elapsed={elapsed:.1f}s perf_calls={len(cap['perf'])} "
      f"wf={len(cap['wf'])} regimes_scored={len(cap['sel'])} streams={len(cap['mt'] or {})}")
print("ledger rows:", sum(1 for _ in open(os.path.join(tmp, "ledger.jsonl"), encoding="utf-8")))
