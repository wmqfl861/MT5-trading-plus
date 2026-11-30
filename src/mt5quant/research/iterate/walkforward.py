"""B2 迭代线的滚动评估（walk-forward）与选择规则（开发段内；结果一律视为样本内）。

窗口：测试窗 = 开发段内的**日历年** [Y-01-01, Y+1-01-01)（末窗被开发段终点截短），
训练窗 = 其前 train_years 个日历年 [Y−train_years-01-01, Y-01-01)。首个测试年 =
首根 bar 所在年 + train_years（首根晚于当年 1 月时再推一年，保证训练窗有
≥ train_years 年数据）。每个测试窗的选择**只看训练窗**。

流程：
1. 每个策略配置 c 在整段开发段上模拟一次（因果），得到收益流 ret_c[t]；
2. 对状态模型 S 的每个状态 s：把 c 的目标方向在"s 之外"的 bar 置零再模拟一次，
   得到"c 只在状态 s 里跑"的因果收益流 ret_{c,s}[t]（状态切换的买卖腿都计成本）；
3. 每个测试窗、每个状态：只用训练窗 [t0, t1) 上的 ret_{c,s} 打分，按选择规则定
   该状态这一年用哪个策略（或空仓）；
4. 样本外收益流 = 把整段 OOS 跨度上"每个 bar 按当时状态对应的被选策略"拼成一条
   目标序列，**从 OOS 起点空仓起步连续模拟**（跨年换策略、状态切换都按评估器的
   成交规则成交）。

选择规则（阈值在看任何结果之前定死）：
- static_map    不打分：按事先写死的"状态 → 策略"映射（趋势 → donchian 20/10 日，
                震荡 → 布林带 20/2，高波动 → 空仓）；单一状态模型没有这一条；
- best_sharpe   训练窗夏普最高者；最高分 ≤ 0 → 该状态这一年空仓；
- stable_sharpe 同上，但候选须在训练窗里 ≥ min_pos_years 个日历年收益为正且
                开仓 ≥ min_trades 笔；没有合格者 → 空仓。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mt5quant.research.iterate.evaluator import simulate
from mt5quant.research.iterate.stats import annualized_sharpe

RULES = ("static_map", "best_sharpe", "stable_sharpe")
STATIC_MAP_KEYS = {
    "trend_up": "donchian(entry_days=20,exit_days=10)",
    "trend_down": "donchian(entry_days=20,exit_days=10)",
    "range": "bb_mr(k=2.0,n=20)",
    "high_vol": None,
}


def plan_yearly_windows(times, *, train_years: int = 3) -> list[dict]:
    """年度滚动窗计划：每项含 train/test 的起止时刻与整数位置 [t0, t1) / [t1, t2)。"""
    if train_years < 1:
        raise ValueError(f"train_years 须 ≥ 1，收到 {train_years}")
    t = pd.to_datetime(pd.Series(times)).reset_index(drop=True)
    first, last = t.iloc[0], t.iloc[-1]
    y0 = int(first.year) + int(train_years)
    if first > pd.Timestamp(year=int(first.year), month=1, day=31):
        y0 += 1
    out = []
    for y in range(y0, int(last.year) + 1):
        train_start = pd.Timestamp(year=y - train_years, month=1, day=1)
        test_start = pd.Timestamp(year=y, month=1, day=1)
        test_end = pd.Timestamp(year=y + 1, month=1, day=1)
        if test_start >= last:
            break
        t0 = int(t.searchsorted(train_start, side="left"))
        t1 = int(t.searchsorted(test_start, side="left"))
        t2 = int(t.searchsorted(test_end, side="left"))
        if t1 <= t0 or t2 <= t1:
            continue
        out.append({"year": y, "train_start": train_start, "test_start": test_start,
                    "test_end": min(test_end, last + pd.Timedelta(hours=1)),
                    "t0": t0, "t1": t1, "t2": t2})
    return out


def run_strategy(cfg, series, bars, cost, *, sl=slice(None), mask=None,
                 stat: str = "p90", slippage_fraction: float = 0.0,
                 spread_scale: float = 1.0):
    """在 bars[sl] 上模拟一个策略配置（切片起点空仓）；mask 为与切片等长的布尔
    掩码，False 处目标方向置零（状态之外不持仓）。"""
    desired = series.desired[sl]
    if mask is not None:
        desired = np.where(np.asarray(mask, dtype=bool), desired, 0).astype("int8")
    spread = cost.spread_p90 if stat == "p90" else cost.spread_median
    if stat not in ("p90", "median"):
        raise ValueError(f"run_strategy 的 stat 须为 p90|median，收到 {stat!r}")
    return simulate(
        time=bars["time"].to_numpy()[sl], open_=bars["open"].to_numpy()[sl],
        high=bars["high"].to_numpy()[sl], low=bars["low"].to_numpy()[sl],
        close=bars["close"].to_numpy()[sl], desired=desired,
        size_dist=series.size_dist[sl], atr14=cost.atr14[sl], spread_rel=spread[sl],
        entry_ok=cost.entry_ok[sl], sizing=cfg.sizing, stop_k=cfg.stop_k,
        take_k=cfg.take_k, time_stop=cfg.time_stop, risk_frac=cost.risk_frac,
        max_leverage=cost.max_leverage, slippage_fraction=slippage_fraction,
        spread_scale=spread_scale)


def _select(rule: str, state: str, cands: list[dict], static_map, *,
            min_trades: int, min_pos_years: int) -> tuple[str | None, str]:
    """cands：[{key, score, pos_years, n_trades}]。返回 (被选 key 或 None, 说明)。"""
    if rule == "static_map":
        key = static_map.get(state) if static_map else None
        return key, "static"
    if rule == "best_sharpe":
        pool = cands
    elif rule == "stable_sharpe":
        pool = [c for c in cands if c["n_trades"] >= min_trades
                and c["pos_years"] >= min_pos_years]
    else:
        raise ValueError(f"未知选择规则：{rule!r}")
    scored = [c for c in pool if c["score"] is not None]
    if not scored:
        return None, "no_scored_candidate"
    best = max(scored, key=lambda c: c["score"])
    if best["score"] <= 0:
        return None, "best_nonpositive"
    return best["key"], f"best_of_{len(scored)}"


def restricted_sims(bars, regime, series_by_key: dict, cost, labels) -> dict:
    """每个 (策略 key, 状态) 的"c 只在状态 s 里跑"因果收益流（整段开发段，
    起点空仓）。同一状态模型的几条选择规则共用这一份（调用方缓存）。"""
    out = {}
    for k, name in enumerate(regime.states):
        mask = labels == k
        for key, (cfg, ser) in series_by_key.items():
            out[(key, name)] = run_strategy(cfg, ser, bars, cost, mask=mask)
    return out


def walk_forward(bars: pd.DataFrame, feats: pd.DataFrame, regime, series_by_key: dict,
                 cost, *, rule: str, train_years: int = 3, static_map=None,
                 min_trades: int = 20, min_pos_years: int = 2,
                 restricted: dict | None = None) -> dict:
    """一个 (状态模型, 选择规则) 的年度滚动评估。返回：
    oos（OOS 跨度的评估结果）、run_oos（换成本口径复算的函数）、combined（OOS
    跨度上的目标序列）、windows（逐窗逐状态的选择与分数）、labels、states。"""
    if rule not in RULES:
        raise ValueError(f"未知选择规则：{rule!r}")
    n = len(bars)
    times = bars["time"]
    labels = regime.labels(bars, feats).to_numpy()
    states = tuple(regime.states)
    windows = plan_yearly_windows(times, train_years=train_years)
    if not windows:
        raise ValueError("开发段不足以构成任何训练/测试窗")
    bpy_all = (n - 1) / ((pd.to_datetime(times).iloc[-1]
                          - pd.to_datetime(times).iloc[0]).total_seconds()
                         / 86400.0 / 365.25)
    keys = list(series_by_key)
    if restricted is None:
        restricted = restricted_sims(bars, regime, series_by_key, cost, labels)
    win_out = []
    sel_by_win: list[dict[str, str | None]] = []
    for w in windows:
        t0, t1, t2 = w["t0"], w["t1"], w["t2"]
        years = pd.to_datetime(times).dt.year.to_numpy()[t0:t1]
        choices: dict[str, str | None] = {}
        detail = {}
        for name in states:
            cands = []
            for key in keys:
                sim = restricted[(key, name)]
                r = sim.ret[t0:t1]
                score = annualized_sharpe(r, bpy_all)
                pos_years = int(sum(1 for _, g in pd.Series(r).groupby(years)
                                    if g.sum() > 0)) if len(r) else 0
                n_tr = int(((sim.trades["entry_i"] >= t0)
                            & (sim.trades["entry_i"] < t1)).sum())
                cands.append({"key": key, "score": score,
                              "pos_years": pos_years, "n_trades": n_tr})
            chosen, why = _select(rule, name, cands, static_map,
                                  min_trades=min_trades, min_pos_years=min_pos_years)
            choices[name] = chosen
            top = sorted([c for c in cands if c["score"] is not None],
                         key=lambda c: -c["score"])[:3]
            detail[name] = {"chosen": chosen, "why": why,
                            "top3": [{"key": c["key"], "sharpe": c["score"],
                                      "pos_years": c["pos_years"],
                                      "n_trades": c["n_trades"]} for c in top]}
        sel_by_win.append(choices)
        win_out.append({"year": w["year"],
                        "train": [w["train_start"].isoformat(), w["test_start"].isoformat()],
                        "test": [w["test_start"].isoformat(), w["test_end"].isoformat()],
                        "selection": detail})
    # OOS 跨度上的组合目标序列（每个 bar 按当时状态对应的被选策略）
    start = windows[0]["t1"]
    m = n - start
    desired = np.zeros(m, dtype="int8")
    size_dist = np.full(m, np.nan)
    stop_arr = np.full(m, np.nan)
    take_arr = np.full(m, np.nan)
    ts_arr = np.zeros(m)
    for w, choices in zip(windows, sel_by_win):
        for i in range(max(w["t1"], start), w["t2"]):
            k = int(labels[i])
            if k < 0:
                continue
            key = choices[states[k]]
            if key is None:
                continue
            cfg, ser = series_by_key[key]
            desired[i - start] = ser.desired[i]
            size_dist[i - start] = ser.size_dist[i]
            stop_arr[i - start] = cfg.stop_k if cfg.stop_k is not None else np.nan
            take_arr[i - start] = cfg.take_k if cfg.take_k is not None else np.nan
            ts_arr[i - start] = cfg.time_stop if cfg.time_stop is not None else 0.0
    combined = (desired, size_dist, stop_arr, take_arr, ts_arr)

    def run_oos(*, stat="p90", slippage_fraction=0.0, spread_scale=1.0):
        spread = cost.spread_p90 if stat == "p90" else cost.spread_median
        return simulate(
            time=bars["time"].to_numpy()[start:], open_=bars["open"].to_numpy()[start:],
            high=bars["high"].to_numpy()[start:], low=bars["low"].to_numpy()[start:],
            close=bars["close"].to_numpy()[start:], desired=desired,
            size_dist=size_dist, atr14=cost.atr14[start:], spread_rel=spread[start:],
            entry_ok=cost.entry_ok[start:], stop_k=stop_arr, take_k=take_arr,
            time_stop=ts_arr, risk_frac=cost.risk_frac, max_leverage=cost.max_leverage,
            slippage_fraction=slippage_fraction, spread_scale=spread_scale)

    return {"oos": run_oos(), "run_oos": run_oos, "combined": combined,
            "windows": win_out, "labels": labels, "states": states,
            "oos_start_idx": start}
