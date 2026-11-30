"""B2 迭代线的策略库：每族自带止损止盈与仓位规则，输出"收盘时的目标方向"。

约定：策略只输出 t 收盘时的目标方向 desired[t] ∈ {−1, 0, +1}（只用 t 及之前
已收盘 bar），以及"按 t 收盘决策入场时"的定仓风险距离（价格单位）；成交、
止损止盈的 bar 内规则、成本全部在 evaluator.py（同一套成交语义）。所以这里的
"止损/止盈/时间止损"是交给评估器执行的参数，不是策略自己模拟的成交。

各族（参数网格在看任何结果之前定死；共 6 族 25 组，另有 1 个只作参照的买入持有）：

- ma_cross   趋势跟随：SMA 快慢线交叉（与 backtest.reference.MaCrossATR 同式，
             tests 里逐位对账）；硬止损 2.0×ATR、硬止盈 3.0×ATR；
             (5,15) 就是现有第二基线搬到 H1 的参数；
- donchian   趋势跟随：N 根通道突破入场、较短通道出场、信号层 720 根时间止损
             （与 strategies.library.b1 同式，tests 里逐位对账）；硬止损 3.0×ATR；
- bb_mr      均值回归：收盘跌破布林带下轨做多 / 升破上轨做空，回到中轨出场；
             硬止损 2.0×ATR；时间止损 96 根；
- rsi_mr     均值回归：Wilder RSI 低于 lo 做多 / 高于 hi 做空，回到 50 出场；
             硬止损 2.0×ATR；时间止损 96 根；(2, 10, 90) 是高换手对照；
- breakout_atr 突破加 ATR 止损：N 根通道突破入场，信号层吊灯止损（收盘价跌破
             入场后最高价 − k×ATR → 目标归零，次根开盘出）；硬止损 3.0×ATR 兜底；
- voltrend   波动定仓：趋势过滤的多头（close > SMA 才持多），仓位按波动定
             （风险距离 = vol_k × 日波动）；以及 ma_cross 信号 + 波动定仓的变体。

定仓（evaluator 执行）：units = 资金 × risk_frac / 风险距离；sizing="atr" 时
风险距离 = 止损倍数 × ATR14（无硬止损 → 1.0×ATR14），sizing="vol" 时风险
距离 = vol_k × σ_day，σ_day = 单根对数收益在 vol_window 根内的标准差 × √24 × close。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from mt5quant.backtest.engine_a import atr_series
from mt5quant.research.iterate.features import wilder

BARS_PER_DAY = 24
DONCHIAN_MAX_HOLD = 24 * 30     # 信号层时间止损（与 B1 相同：30 天）


@dataclass(frozen=True)
class StrategyConfig:
    family: str
    params: dict = field(default_factory=dict)
    stop_k: float | None = None       # 硬止损（倍数 × 信号 bar 的 ATR14）
    take_k: float | None = None       # 硬止盈
    time_stop: int | None = None      # 持有满 N 根按收盘价出
    sizing: str = "atr"               # atr | vol | full
    vol_k: float | None = None
    vol_window: int = 20
    selectable: bool = True
    role: str = ""                    # "baseline" / "reference" 标注

    @property
    def key(self) -> str:
        p = ",".join(f"{k}={v}" for k, v in sorted(self.params.items()))
        tag = ""
        if self.sizing == "vol":
            tag = f"[vol k={self.vol_k} w={self.vol_window}]"
        elif self.sizing == "full":
            tag = "[full]"
        return f"{self.family}({p}){tag}"

    def describe(self) -> dict:
        return {"family": self.family, "params": dict(self.params),
                "stop_k": self.stop_k, "take_k": self.take_k,
                "time_stop": self.time_stop, "sizing": self.sizing,
                "vol_k": self.vol_k, "vol_window": self.vol_window,
                "selectable": self.selectable, "role": self.role}


@dataclass(frozen=True)
class StrategySeries:
    """目标方向与定仓风险距离（与 bars 行对齐）。"""

    desired: np.ndarray            # int8 ∈ {−1, 0, +1}
    size_dist: np.ndarray          # 价格单位；NaN = 无法定仓（ATR 预热不足）→ 不开仓


def _ma_cross(close: pd.Series, fast: int, slow: int) -> np.ndarray:
    if fast >= slow:
        raise ValueError(f"ma_cross：fast({fast}) 须小于 slow({slow})")
    diff = close.rolling(fast).mean() - close.rolling(slow).mean()
    return np.where(diff.notna(), np.sign(diff), 0).astype("int8")


def _donchian(bars: pd.DataFrame, entry_n: int, exit_n: int,
              max_hold: int = DONCHIAN_MAX_HOLD) -> np.ndarray:
    """通道整体右移一根（close[i] 对比 bars[i−n .. i−1] 的极值）；粘性状态机。"""
    if exit_n >= entry_n:
        raise ValueError(f"donchian：exit_n({exit_n}) 须小于 entry_n({entry_n})")
    high, low, close = (bars[c].astype("float64") for c in ("high", "low", "close"))
    ent_hi = high.rolling(entry_n).max().shift(1).to_numpy()
    ent_lo = low.rolling(entry_n).min().shift(1).to_numpy()
    x_hi = high.rolling(exit_n).max().shift(1).to_numpy()
    x_lo = low.rolling(exit_n).min().shift(1).to_numpy()
    c = close.to_numpy()
    sig = np.zeros(len(bars), dtype="int8")
    state, entry_i = 0, -1
    for i in range(len(bars)):
        if state == 1 and (c[i] < x_lo[i] or i - entry_i >= max_hold):
            state = 0
        elif state == -1 and (c[i] > x_hi[i] or i - entry_i >= max_hold):
            state = 0
        if state == 0 and c[i] > ent_hi[i]:
            state, entry_i = 1, i
        elif state == 0 and c[i] < ent_lo[i]:
            state, entry_i = -1, i
        sig[i] = state
    return sig


def _rsi(close: pd.Series, n: int) -> pd.Series:
    """Wilder RSI：平均涨幅/平均跌幅各为 Wilder 平滑；无亏损 → 100，无涨幅 → 0，
    两者皆 0 → 50；预热不足处 NaN。"""
    delta = close.diff()
    gain = wilder(delta.clip(lower=0.0), n).to_numpy()
    loss = wilder((-delta).clip(lower=0.0), n).to_numpy()
    ok = ~np.isnan(gain) & ~np.isnan(loss)
    with np.errstate(divide="ignore", invalid="ignore"):
        val = 100.0 - 100.0 / (1.0 + gain / loss)
    val = np.where(loss == 0, 100.0, val)
    val = np.where((gain == 0) & (loss > 0), 0.0, val)
    val = np.where((gain == 0) & (loss == 0), 50.0, val)
    out = np.full(len(val), np.nan)
    out[ok] = val[ok]
    return pd.Series(out, index=close.index)


def _mean_reversion(entry_long, entry_short, exit_long, exit_short,
                    max_hold: int) -> np.ndarray:
    """先判出场、再判入场的状态机（反向入场条件蕴含同向出场条件）。"""
    n = len(entry_long)
    sig = np.zeros(n, dtype="int8")
    state, entry_i = 0, -1
    for i in range(n):
        if state == 1 and (exit_long[i] or i - entry_i >= max_hold):
            state = 0
        elif state == -1 and (exit_short[i] or i - entry_i >= max_hold):
            state = 0
        if state == 0 and entry_long[i]:
            state, entry_i = 1, i
        elif state == 0 and entry_short[i]:
            state, entry_i = -1, i
        sig[i] = state
    return sig


def _bb_mr(close: pd.Series, n: int, k: float, max_hold: int = 96) -> np.ndarray:
    mid = close.rolling(n).mean()
    sd = close.rolling(n).std()
    z = ((close - mid) / sd).to_numpy()
    with np.errstate(invalid="ignore"):
        e_long, e_short = z < -k, z > k
        x_long, x_short = z >= 0, z <= 0
    return _mean_reversion(e_long, e_short, x_long, x_short, max_hold)


def _rsi_mr(close: pd.Series, n: int, lo: float, hi: float, max_hold: int = 96) -> np.ndarray:
    r = _rsi(close, n).to_numpy()
    with np.errstate(invalid="ignore"):
        e_long, e_short = r < lo, r > hi
        x_long, x_short = r >= 50.0, r <= 50.0
    return _mean_reversion(e_long, e_short, x_long, x_short, max_hold)


def _breakout_atr(bars: pd.DataFrame, entry_n: int, atr_k: float) -> np.ndarray:
    """突破入场；入场后每根收盘用吊灯线判出场：多头 close < max(high[入场..i]) − k·ATR。"""
    high, low, close = (bars[c].astype("float64") for c in ("high", "low", "close"))
    atr = atr_series(bars).to_numpy()
    ent_hi = high.rolling(entry_n).max().shift(1).to_numpy()
    ent_lo = low.rolling(entry_n).min().shift(1).to_numpy()
    c, h, l = close.to_numpy(), high.to_numpy(), low.to_numpy()
    sig = np.zeros(len(bars), dtype="int8")
    state, entry_i, extreme = 0, -1, np.nan
    for i in range(len(bars)):
        if state == 1:
            extreme = max(extreme, h[i])
            if c[i] < extreme - atr_k * atr[i]:
                state = 0
        elif state == -1:
            extreme = min(extreme, l[i])
            if c[i] > extreme + atr_k * atr[i]:
                state = 0
        if state == 0:
            if c[i] > ent_hi[i]:
                state, entry_i, extreme = 1, i, h[i]
            elif c[i] < ent_lo[i]:
                state, entry_i, extreme = -1, i, l[i]
        sig[i] = state
    return sig


def _voltrend_long(close: pd.Series, sma_n: int) -> np.ndarray:
    above = (close > close.rolling(sma_n).mean()).to_numpy()
    return above.astype("int8")


def direction(cfg: StrategyConfig, bars: pd.DataFrame) -> np.ndarray:
    """各族的信号函数（参数由 StrategyConfig.params 给出）。"""
    close = bars["close"].astype("float64")
    p = cfg.params
    fam = cfg.family
    if fam == "ma_cross":
        return _ma_cross(close, int(p["fast"]), int(p["slow"]))
    if fam == "donchian":
        return _donchian(bars, int(p["entry_days"]) * BARS_PER_DAY,
                         int(p["exit_days"]) * BARS_PER_DAY)
    if fam == "bb_mr":
        return _bb_mr(close, int(p["n"]), float(p["k"]))
    if fam == "rsi_mr":
        return _rsi_mr(close, int(p["n"]), float(p["lo"]), float(p["hi"]))
    if fam == "breakout_atr":
        return _breakout_atr(bars, int(p["entry_n"]), float(p["atr_k"]))
    if fam == "voltrend_long":
        return _voltrend_long(close, int(p["sma_n"]))
    if fam == "buy_hold":
        return np.ones(len(bars), dtype="int8")
    raise ValueError(f"未知策略族：{fam!r}")


def size_distance(cfg: StrategyConfig, bars: pd.DataFrame) -> np.ndarray:
    """定仓风险距离（价格单位）：atr → 止损倍数×ATR14（无硬止损 1.0×ATR14）；
    vol → vol_k × 日波动；full → NaN（评估器按"名义 = 资金"处理）。"""
    if cfg.sizing == "full":
        return np.full(len(bars), np.nan)
    if cfg.sizing == "atr":
        k = cfg.stop_k if cfg.stop_k else 1.0
        return (atr_series(bars) * k).to_numpy()
    if cfg.sizing == "vol":
        if cfg.vol_k is None:
            raise ValueError("sizing=vol 需要 vol_k")
        close = bars["close"].astype("float64")
        vol = np.log(close).diff().rolling(int(cfg.vol_window)).std()
        return (vol * np.sqrt(BARS_PER_DAY) * close * float(cfg.vol_k)).to_numpy()
    raise ValueError(f"未知 sizing：{cfg.sizing!r}")


def build_series(cfg: StrategyConfig, bars: pd.DataFrame) -> StrategySeries:
    return StrategySeries(desired=direction(cfg, bars),
                          size_dist=size_distance(cfg, bars))


def _lib() -> tuple[StrategyConfig, ...]:
    rows = []
    for fast, slow in ((5, 15), (10, 30), (20, 50), (50, 200)):
        rows.append(StrategyConfig("ma_cross", {"fast": fast, "slow": slow},
                                   stop_k=2.0, take_k=3.0,
                                   role="baseline" if (fast, slow) == (5, 15) else ""))
    for ent, ex in ((10, 2), (20, 4), (40, 8), (20, 10), (55, 20)):
        rows.append(StrategyConfig("donchian", {"entry_days": ent, "exit_days": ex},
                                   stop_k=3.0))
    for n, k in ((20, 2.0), (20, 2.5), (48, 2.0), (48, 2.5)):
        rows.append(StrategyConfig("bb_mr", {"n": n, "k": k}, stop_k=2.0, time_stop=96))
    for n, lo, hi in ((14, 30, 70), (14, 25, 75), (21, 30, 70), (2, 10, 90)):
        rows.append(StrategyConfig("rsi_mr", {"n": n, "lo": lo, "hi": hi},
                                   stop_k=2.0, time_stop=96))
    for entry_n, k in ((24, 2.5), (48, 3.0), (96, 3.5)):
        rows.append(StrategyConfig("breakout_atr", {"entry_n": entry_n, "atr_k": k},
                                   stop_k=3.0))
    for sma_n, vol_k, vw in ((100, 2.0, 20), (200, 2.0, 20), (200, 3.0, 60)):
        rows.append(StrategyConfig("voltrend_long", {"sma_n": sma_n}, sizing="vol",
                                   vol_k=vol_k, vol_window=vw))
    for fast, slow, vol_k in ((10, 30, 2.0), (20, 50, 3.0)):
        rows.append(StrategyConfig("ma_cross", {"fast": fast, "slow": slow},
                                   stop_k=2.0, take_k=3.0, sizing="vol", vol_k=vol_k))
    rows.append(StrategyConfig("buy_hold", {}, sizing="full", selectable=False,
                               role="reference"))
    return tuple(rows)


STRATEGY_LIBRARY: tuple[StrategyConfig, ...] = _lib()
SELECTABLE = tuple(c for c in STRATEGY_LIBRARY if c.selectable)
BASELINE = next(c for c in STRATEGY_LIBRARY if c.role == "baseline")
