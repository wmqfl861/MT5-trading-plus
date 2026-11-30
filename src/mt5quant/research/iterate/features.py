"""B2 迭代线的状态特征：只用已收盘 bar，每个特征在 t 时刻的值只依赖 t 及之前的 bar。

全部是滚动窗或递推量，没有全史统计量，所以"在整段历史上算"与"截到 t 为止算"
逐位相同——tests/test_iterate_features.py 用两条途径证明无未来函数：把 t 之后的
bar 改掉，t 及之前的特征不变；把数据截断在 t，结果相同。

路由特征（裁决三 G；``route_features`` 只算这三个，路由策略用）：

- er24：最近 24 根收盘的效率比 = |c_t − c_{t−24}| ÷ Σ_{24 根}|Δc|（趋势强度，0–1）；
- chg24：c_t − c_{t−24}（方向取它的符号）；
- vol_ratio：24 根与 120 根小时（收盘对收盘）收益波动率之比（样本标准差）；
  预热不足或分母为零时为 NaN（路由按"空仓"处理）。

其余特征（探索阶段的规则式状态模型 S1/S2/S3 用；ATR 为 Wilder 口径，与
backtest.engine_a.atr_series 同函数）：atr14 / atr100 / atr_pct / vol_rank（atr_pct
在 trailing rank_window 根内的百分位）/ atr_ratio / adx14 / er48 / vr24 / acf1 /
hurst_impl（0.5 + 0.5·log2 vr24，Hurst 的代理而非估计）/ sma50 / sma200 /
slope24（SMA50 的 24 根斜率 ÷ ATR14）/ dist_sma200 / ret100。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mt5quant.backtest.engine_a import atr_series

ROUTE_COLUMNS = ("er24", "chg24", "vol_ratio")
FEATURE_COLUMNS = ("atr14", "atr100", "atr_pct", "vol_rank", "atr_ratio", "adx14",
                   "er48", "vr24", "acf1", "hurst_impl", "sma50", "sma200",
                   "slope24", "dist_sma200", "ret100") + ROUTE_COLUMNS


def wilder(values: pd.Series, period: int) -> pd.Series:
    """Wilder 平滑：种子 = 前 period 个有效值的简单平均，其后
    v_t = (v_{t−1}·(period−1) + x_t) / period（等价 ewm(alpha=1/period, adjust=False)）。"""
    if period < 1:
        raise ValueError(f"period 须 ≥ 1，收到 {period}")
    vals = values.astype("float64").copy()
    valid = vals.dropna()
    if len(valid) < period:
        return vals * float("nan")
    idx = valid.index
    seed = float(valid.iloc[:period].mean())
    for i in range(period):
        vals[idx[i]] = float("nan")
    vals[idx[period - 1]] = seed
    return vals.ewm(alpha=1.0 / period, adjust=False, ignore_na=True).mean()


def adx_series(bars: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder ADX：+DM/−DM/TR 各自 Wilder 平滑，DX = 100·|+DI − −DI|/(+DI + −DI)，
    ADX = DX 的 Wilder 平滑。首根无前收盘，TR 取 high−low（与 atr_series 同约定）。"""
    high = bars["high"].astype("float64")
    low = bars["low"].astype("float64")
    close = bars["close"].astype("float64")
    prev_close = close.shift(1)
    up = high - high.shift(1)
    dn = low.shift(1) - low
    plus_dm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=bars.index)
    minus_dm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=bars.index)
    tr = pd.concat([high - low, (high - prev_close).abs(),
                    (low - prev_close).abs()], axis=1).max(axis=1)
    atr = wilder(tr, period)
    pdi = 100.0 * wilder(plus_dm, period) / atr
    mdi = 100.0 * wilder(minus_dm, period) / atr
    denom = pdi + mdi
    dx = (100.0 * (pdi - mdi).abs() / denom).where(denom > 0)
    return wilder(dx, period)


def route_features(bars: pd.DataFrame, *, er_n: int = 24, vol_fast: int = 24,
                   vol_slow: int = 120) -> pd.DataFrame:
    """裁决三 G 的路由特征：er24、chg24、vol_ratio（只用已收盘 bar）。"""
    close = bars["close"].astype("float64")
    chg = close - close.shift(er_n)
    path = close.diff().abs().rolling(er_n).sum()
    ret = close.pct_change()
    vol_f = ret.rolling(vol_fast).std()
    vol_s = ret.rolling(vol_slow).std()
    return pd.DataFrame({
        "er24": (chg.abs() / path).where(path > 0),
        "chg24": chg,
        "vol_ratio": (vol_f / vol_s).where(vol_s > 0),
    }, index=bars.index)[list(ROUTE_COLUMNS)]


def compute_features(bars: pd.DataFrame, *, er_n: int = 48, vr_q: int = 24,
                     stat_window: int = 1500, rank_window: int = 4000) -> pd.DataFrame:
    """全部状态特征（index 与 bars 相同）。参数是窗口长度，均为因果量。"""
    close = bars["close"].astype("float64")
    atr14 = atr_series(bars, 14)
    atr100 = atr_series(bars, 100)
    logret = np.log(close).diff()
    atr_pct = atr14 / close
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    move = (close - close.shift(er_n)).abs()
    path = close.diff().abs().rolling(er_n).sum()
    summed = logret.rolling(vr_q).sum()
    var1 = logret.rolling(stat_window).var()
    vr = (summed.rolling(stat_window).var() / (vr_q * var1)).where(var1 > 0)
    feats = pd.DataFrame({
        "atr14": atr14,
        "atr100": atr100,
        "atr_pct": atr_pct,
        "vol_rank": atr_pct.rolling(rank_window,
                                     min_periods=rank_window).rank(pct=True),
        "atr_ratio": atr14 / atr100,
        "adx14": adx_series(bars, 14),
        "er48": (move / path).where(path > 0),
        "vr24": vr,
        "acf1": logret.rolling(stat_window).corr(logret.shift(1)),
        "sma50": sma50,
        "sma200": sma200,
        "slope24": (sma50 - sma50.shift(24)) / atr14,
        "dist_sma200": close / sma200 - 1.0,
        "ret100": close / close.shift(100) - 1.0,
    }, index=bars.index)
    feats["hurst_impl"] = 0.5 + 0.5 * np.log2(vr.where(vr > 0))
    for col, values in route_features(bars).items():
        feats[col] = values
    return feats[list(FEATURE_COLUMNS)]
