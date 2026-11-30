"""B2 迭代线的绩效指标与多重检验扣减（诊断用，不是关卡判决）。

- performance()：一条评估器收益流（非复利、占初始资金）的净值、夏普、最大回撤、
  换手、点差成本合计、逐年收益；
- 多重检验：复用现有工具 mt5quant.validation.stats.deflated_sharpe_probability
  （Bailey & López de Prado 2014），三种口径并列报告——
    PSR(0)        N=1，不扣选择效应；
    DSR(N, V₀)    关卡 v3 冻结的工作点（V₀ = 1/(n−1)，N_eff = max(N, n_min=2)），
                  公式照 mt5quant.validation.gates 复算，不读 gates.toml、不写台账，
                  所以**不是** G4 判决；
    DSR(N, V_emp) V 取本轮各试次每根 bar 夏普的经验方差（同口径须 ≥ 2 个试次）。
  另报告**有效试次数** N_eff：试次收益流相关矩阵特征值的熵
  exp(−Σ p·log p)，p = 归一化特征值——同一批策略高度相关时 N_eff < N。这是启发式
  近似，报告里写明。
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from mt5quant.validation import stats as vstats

EULER_GAMMA = 0.5772156649015329
N_MIN = 2          # 与 gates.toml [v3].n_min 同值（只用于 V₀ 工作点的 N_eff 下限）


def bars_per_year(times) -> float | None:
    """实测每年 bar 数（与 backtest.report.observed_bars_per_year 同式）。"""
    t = pd.to_datetime(pd.Series(times))
    if len(t) < 2:
        return None
    span_days = (t.iloc[-1] - t.iloc[0]).total_seconds() / 86400.0
    if span_days < 30.0:
        return None
    return (len(t) - 1) / (span_days / 365.25)


def annualized_sharpe(ret, bpy: float) -> float | None:
    arr = np.asarray(ret, dtype="float64")
    if len(arr) < 2:
        return None
    std = float(arr.std(ddof=1))
    if std <= 0:
        return None
    return float(arr.mean()) / std * math.sqrt(bpy)


def performance(res, *, bpy: float) -> dict:
    """评估器结果 → 指标 dict（ret 非复利、占初始资金；bpy = 每年 bar 数）。"""
    ret = np.asarray(res.ret, dtype="float64")
    eq = np.asarray(res.equity, dtype="float64")
    times = pd.to_datetime(pd.Series(res.time))
    years = max((times.iloc[-1] - times.iloc[0]).total_seconds() / 86400.0 / 365.25,
                1e-9)
    total = float(eq[-1] - 1.0)
    peak = np.maximum.accumulate(np.concatenate(([1.0], eq)))[1:]
    mdd = float((eq / peak - 1.0).min())
    spread = float(np.sum(res.spread_cost))
    turnover = float(np.sum(res.turnover))
    trades = res.trades
    yearly = pd.Series(ret).groupby(times.dt.year.to_numpy()).sum()
    yearly_cost = pd.Series(res.spread_cost).groupby(times.dt.year.to_numpy()).sum()
    return {
        "total_return": total,
        "ann_return": total / years,
        "years": years,
        "sharpe": annualized_sharpe(ret, bpy),
        "max_drawdown": mdd,
        "mean_exposure": float(np.mean(res.exposure)),
        "turnover_annual": turnover / years,
        "spread_cost_total": spread,
        "spread_cost_annual": spread / years,
        "gross_return_before_cost": total + spread,
        "trades": int(len(trades)),
        "win_rate": float((trades["pnl"] > 0).mean()) if len(trades) else None,
        "avg_bars_held": float(trades["bars_held"].mean()) if len(trades) else None,
        "blocked_entries": int(res.blocked_entries),
        "unsized_entries": int(res.unsized_entries),
        "capped_entries": int(res.capped_entries),
        "capped_share": (float(res.capped_entries / len(trades))
                         if len(trades) else None),
        "yearly": {str(k): float(v) for k, v in yearly.items()},
        "yearly_spread_cost": {str(k): float(v) for k, v in yearly_cost.items()},
    }


def _prob(ret, *, n_trials: int, trial_sharpes) -> float | None:
    try:
        return float(vstats.deflated_sharpe_probability(
            ret, n_trials=n_trials, trial_sharpes=trial_sharpes))
    except ValueError:
        return None


def multiple_testing(oos_returns: dict[str, np.ndarray], *, n_trials: int) -> dict:
    """各试次（同一 OOS 跨度、等长收益流）的 PSR / DSR 三口径 + N_eff。

    oos_returns：{试次名: 每根 bar 收益}。等长断言失败即抛（不同跨度的收益流
    不能放进同一个相关矩阵）。
    """
    names = list(oos_returns)
    if not names:
        raise ValueError("oos_returns 为空")
    mats = {k: np.asarray(v, dtype="float64") for k, v in oos_returns.items()}
    n = len(mats[names[0]])
    if any(len(v) != n for v in mats.values()):
        raise ValueError("各试次收益流长度不等，无法做多重检验汇总")
    per_bar = {}
    for k in names:
        try:
            per_bar[k] = vstats.sharpe_per_interval(mats[k])
        except ValueError:
            per_bar[k] = None
    emp = [v for v in per_bar.values() if v is not None]
    n_eff = effective_trials(mats)
    out: dict = {"n_trials": int(n_trials), "n_eff": n_eff, "n_oos_bars": int(n),
                 "per_trial": {}, "expected_max_sharpe_v0": None}
    for k in names:
        r = mats[k]
        v0 = 1.0 / (n - 1.0)
        row = {"sharpe_per_bar": per_bar[k],
               "psr0": _prob(r, n_trials=1, trial_sharpes=None),
               "dsr_v0": _prob(r, n_trials=max(int(n_trials), N_MIN),
                               trial_sharpes=_null_variance(v0))}
        row["dsr_emp"] = (_prob(r, n_trials=int(n_trials), trial_sharpes=emp)
                          if len(emp) >= 2 else None)
        row["dsr_emp_neff"] = (_prob(r, n_trials=int(round(n_eff)), trial_sharpes=emp)
                               if len(emp) >= 2 and n_eff >= 1.0 else None)
        out["per_trial"][k] = row
    if len(emp) >= 2:
        out["expected_max_sharpe_emp"] = float(
            vstats.expected_max_sharpe(int(n_trials), float(np.var(emp, ddof=1))))
    return out


def _null_variance(variance: float) -> list[float]:
    """V₀ 的确定性两点表示（与 validation.gates.null_variance_trial_sharpes 同式）。"""
    a = math.sqrt(variance / 2.0)
    return [a, -a]


def effective_trials(mats: dict[str, np.ndarray]) -> float:
    """有效试次数（启发式）：相关矩阵特征值的熵 exp(−Σ p log p)。
    无方差的试次（恒为 0 的收益流）不进相关矩阵；可用的不足 2 个 → 返回其个数。"""
    cols = [v for v in mats.values() if float(np.std(v)) > 0]
    k = len(cols)
    if k < 2:
        return float(k)
    corr = np.corrcoef(np.vstack(cols))
    corr = np.nan_to_num(corr, nan=0.0)
    eig = np.linalg.eigvalsh(corr)
    eig = np.clip(eig, 0.0, None)
    total = float(eig.sum())
    if total <= 0:
        return float(k)
    p = eig[eig > 0] / total
    return float(math.exp(-float(np.sum(p * np.log(p)))))


def z_of(prob: float | None) -> float | None:
    return None if prob is None else NormalDist().inv_cdf(min(max(prob, 1e-12), 1 - 1e-12))
