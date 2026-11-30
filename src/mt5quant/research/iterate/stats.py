"""B2 迭代线的绩效指标与多重检验扣减（诊断用，不是关卡判决）。

- performance()：一条 A 层逐 bar 表（evaluator.bar_frame；收益占初始资金、固定手数
  下非复利）的净值、夏普、日夏普、最大回撤、换手、点差成本合计、逐年收益；
- sharpe_difference()：两条逐 bar 表在同一日历上的**日净收益夏普差**（裁决三 E：
  "相对预定无路由对照的日收益净夏普差 >0"）；
- 多重检验：复用 mt5quant.validation.stats.deflated_sharpe_probability，并列报告
  PSR(0)、DSR(N, V₀)（关卡 v3 的 V₀ 工作点，公式照 validation.gates 复算，**不是**
  G4 判决）、DSR(N, 经验方差)、DSR(有效试次数, 经验方差)。有效试次数 = 试次收益流
  相关矩阵特征值的熵 exp(−Σ p·log p)，启发式近似。
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from mt5quant.validation import stats as vstats

N_MIN = 2          # 与 gates.toml [v3].n_min 同值（只用于 V₀ 工作点的 N_eff 下限）
TRADING_DAYS = 252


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


def daily_returns(frame: pd.DataFrame) -> pd.Series:
    """逐 bar 收益按日历日求和（固定手数、非复利 → 日收益可加）。"""
    t = pd.to_datetime(pd.Series(frame["time"].to_numpy()))
    return pd.Series(np.asarray(frame["ret"], dtype="float64"), index=t.dt.normalize()
                     ).groupby(level=0).sum()


def daily_sharpe(daily: pd.Series) -> float | None:
    arr = np.asarray(daily, dtype="float64")
    if len(arr) < 2:
        return None
    std = float(arr.std(ddof=1))
    if std <= 0:
        return None
    return float(arr.mean()) / std * math.sqrt(TRADING_DAYS)


def sharpe_difference(frame_a: pd.DataFrame, frame_b: pd.DataFrame) -> dict:
    """A 相对 B 的日净夏普差（同一日历：只取两边都有的日子的并集，缺的日子按 0）。"""
    da, db = daily_returns(frame_a), daily_returns(frame_b)
    days = da.index.union(db.index)
    da = da.reindex(days, fill_value=0.0)
    db = db.reindex(days, fill_value=0.0)
    sa, sb = daily_sharpe(da), daily_sharpe(db)
    diff = daily_sharpe(da - db)
    return {"days": int(len(days)),
            "sharpe_a": sa, "sharpe_b": sb, "difference": sa - sb if (sa is not None and sb is not None) else None,
            "paired_daily_sharpe_of_difference": diff,
            "positive": bool(sa is not None and sb is not None and sa - sb > 0)}


def performance(frame: pd.DataFrame, *, trades: pd.DataFrame | None = None) -> dict:
    """逐 bar 表 → 指标 dict（收益占初始资金；净值 = 期末权益 / 初始资金 − 1）。"""
    ret = np.asarray(frame["ret"], dtype="float64")
    eq = np.asarray(frame["equity"], dtype="float64")
    times = pd.to_datetime(pd.Series(frame["time"].to_numpy()))
    years = max(((times.iloc[-1] - times.iloc[0]).total_seconds() / 3600.0 + 1.0) / 24.0 / 365.25,
                1e-9)
    bpy = bars_per_year(times) or 0.0
    total = float(eq[-1] - 1.0)
    peak = np.maximum.accumulate(np.concatenate(([1.0], eq)))[1:]
    spread = float(np.sum(frame["spread_cost"]))
    slip = float(np.sum(frame["slippage_cost"]))
    turnover = float(np.sum(frame["turnover"]))
    yearly = pd.Series(ret).groupby(times.dt.year.to_numpy()).sum()
    yearly_cost = pd.Series(np.asarray(frame["spread_cost"])).groupby(
        times.dt.year.to_numpy()).sum()
    out = {
        "total_return": total,
        "ann_return": total / years,
        "years": years,
        "bars": int(len(frame)),
        "bars_per_year": bpy if bpy else None,
        "sharpe": annualized_sharpe(ret, bpy) if bpy else None,
        "daily_sharpe": daily_sharpe(daily_returns(frame)),
        "max_drawdown": float((eq / peak - 1.0).min()),
        "mean_exposure": float(np.mean(frame["exposure"])),
        "turnover_annual": turnover / years,
        "spread_cost_total": spread,
        "spread_cost_annual": spread / years,
        "slippage_cost_total": slip,
        "gross_return_before_cost": total + spread + slip,
        "yearly": {str(k): float(v) for k, v in yearly.items()},
        "yearly_spread_cost": {str(k): float(v) for k, v in yearly_cost.items()},
    }
    if trades is not None and len(trades):
        net = trades["net"].to_numpy(dtype="float64")
        out.update({
            "trades": int(len(trades)),
            "long_trades": int((trades["side"] == "long").sum()),
            "short_trades": int((trades["side"] == "short").sum()),
            "win_rate": float((net > 0).mean()),
            "profit_factor": (float(net[net > 0].sum() / -net[net < 0].sum())
                              if (net < 0).any() else None),
            "avg_bars_held": float(trades["bars_held"].mean()),
            # 下面两个量是账户货币（A 层引擎的金额口径），其余收益都是占初始资金的比例
            "expectancy_per_trade": float(net.mean()),
            "net_total": float(net.sum()),
        })
    else:
        out.update({"trades": 0, "long_trades": 0, "short_trades": 0, "win_rate": None,
                    "profit_factor": None, "avg_bars_held": None,
                    "expectancy_per_trade": None, "net_total": 0.0})
    return out


def _prob(ret, *, n_trials: int, trial_sharpes) -> float | None:
    try:
        return float(vstats.deflated_sharpe_probability(
            ret, n_trials=n_trials, trial_sharpes=trial_sharpes))
    except ValueError:
        return None


def multiple_testing(oos_returns: dict[str, np.ndarray], *, n_trials: int) -> dict:
    """各试次（同一跨度、等长收益流）的 PSR / DSR 四口径 + 有效试次数。"""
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
                 "per_trial": {}, "note": "诊断口径，不是 G4/V3 判决"}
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
    无方差的试次不进相关矩阵；可用的不足 2 个 → 返回其个数。"""
    cols = [v for v in mats.values() if float(np.std(v)) > 0]
    k = len(cols)
    if k < 2:
        return float(k)
    corr = np.nan_to_num(np.corrcoef(np.vstack(cols)), nan=0.0)
    eig = np.clip(np.linalg.eigvalsh(corr), 0.0, None)
    total = float(eig.sum())
    if total <= 0:
        return float(k)
    p = eig[eig > 0] / total
    return float(math.exp(-float(np.sum(p * np.log(p)))))
