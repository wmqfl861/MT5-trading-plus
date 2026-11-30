"""首轮预注册的策略类（裁决三 G 的范围；全部是 A 层引擎可执行的 BaseStrategy）。

**这些都是"既往暴露后的延续开发"**（裁决四）：唐奇安 20/4、布林带式均值回归
20/2σ、状态→策略路由、买入持有在 aee36de 的探索里已经在真实历史上跑过，这里
按新成本模型（bar 即 Bid、Ask 腿全额 p90）与统一出场重新预注册，不得宣称为
未暴露的新候选。

统一规则（不搜仓位和出场参数）：0.01 手；入场时按信号 bar 的 ATR14 设
SL 2×ATR、TP 3×ATR（引擎层 ExitRules）。信号在 t 收盘产生，最早 t+1 开盘成交。

- ``DonchianTrend``   趋势族：唐奇安 20/4 名义日（入场 480 根、出场 96 根；通道
                      右移一根；信号层 720 根时间止损，与 strategies.library 的
                      B1 同式）。
- ``RangeMeanRevert`` 震荡族：H1 20 根均值、收盘偏离 2σ 入（低于 −2σ 做多、
                      高于 +2σ 做空）、回到均值（z 过零）出。没有时间止损。
- ``Er24Router``      路由：效率比 er24 ≥ 阈值 → 同方向的唐奇安（只做该方向：
                      er24 的符号为正只做多、为负只做空）；其余 → 震荡族；
                      24/120 根波动率之比 ≥ 1.5、预热不足或分母为零 → 空仓。
                      参数 er_threshold ∈ {0.35（首规格）, 0.50（唯一允许的改进规格）}。
- ``NoRouteMerge``    无路由对照：直接合并两个固定信号——同向只持一份，冲突
                      （一多一空）空仓，一方为 0 时取另一方。
- ``HistMeanBaseline`` 训练段历史均值基准（对照；**可拟合**，每个训练窗重新
                      拟合）：R_t = close_t / close_{t−365 天} − 1（取不晚于
                      t−365 天的最后一根），基准 = 训练窗内 R 的均值；
                      R_t > 基准 → 多，< 基准 → 空。fit 必须给 train_end。
买入持有对照用 mt5quant.strategies.library.buy_hold.BuyHold；M15 对照名额空置。

窗口不变性（G0）的 lookback 声明：有信号层时间止损的取 entry + max_hold + 24；
无硬时限的状态机取 UNBOUNDED_STATE_LOOKBACK（2000 根，约 8 个月的 H1）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mt5quant.research.iterate.features import route_features
from mt5quant.research.iterate.library import (
    UNBOUNDED_STATE_LOOKBACK,
    bb_mr_signal,
    donchian_signal,
)
from mt5quant.research.iterate.regime import Er24Regime
from mt5quant.strategies.base import BaseStrategy, ExitRules, ParamSpec, RequiredData

VOLUME_LOTS = 0.01
STOP_ATR = 2.0
TAKE_ATR = 3.0
UNIFIED_EXITS = ExitRules(stop_loss_atr=STOP_ATR, take_profit_atr=TAKE_ATR)
DONCHIAN_ENTRY_BARS = 20 * 24
DONCHIAN_EXIT_BARS = 4 * 24
DONCHIAN_MAX_HOLD = 24 * 30
DONCHIAN_LOOKBACK = DONCHIAN_ENTRY_BARS + DONCHIAN_MAX_HOLD + 24
MR_N = 20
MR_K = 2.0
ER_THRESHOLDS = (0.35, 0.50)
ER_VOL_RATIO_MAX = 1.5
HIST_MEAN_DAYS = 365
HIST_MEAN_LOOKBACK = 6400          # 约 365 天的 H1（每年约 6,000 根）+ 余量
MIN_FIT_POINTS = 100


def donchian_trend_values(bars: pd.DataFrame) -> np.ndarray:
    return donchian_signal(bars, DONCHIAN_ENTRY_BARS, DONCHIAN_EXIT_BARS)


def range_mr_values(bars: pd.DataFrame) -> np.ndarray:
    return bb_mr_signal(bars["close"].astype("float64"), MR_N, MR_K, None)


def route_labels(bars: pd.DataFrame, er_threshold: float) -> np.ndarray:
    regime = Er24Regime(threshold=float(er_threshold), vol_ratio_max=ER_VOL_RATIO_MAX)
    return regime.labels(bars, route_features(bars)).to_numpy()


def _series(values: np.ndarray, index) -> pd.Series:
    return pd.Series(np.asarray(values, dtype="int64"), index=index)


class DonchianTrend(BaseStrategy):
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=DONCHIAN_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        return _series(donchian_trend_values(bars), bars.index)


class RangeMeanRevert(BaseStrategy):
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=UNBOUNDED_STATE_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        return _series(range_mr_values(bars), bars.index)


class Er24Router(BaseStrategy):
    params_schema = (ParamSpec(name="er_threshold", type="float", grid=ER_THRESHOLDS),)
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=UNBOUNDED_STATE_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        p = self.validate_params(dict(params))
        lab = route_labels(bars, float(p["er_threshold"]))
        trend = donchian_trend_values(bars)
        rng = range_mr_values(bars)
        out = np.where(lab == 0, np.clip(trend, 0, 1),
                       np.where(lab == 1, np.clip(trend, -1, 0),
                                np.where(lab == 2, rng, 0)))
        return _series(out, bars.index)


class NoRouteMerge(BaseStrategy):
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=UNBOUNDED_STATE_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        trend = donchian_trend_values(bars).astype("int64")
        rng = range_mr_values(bars).astype("int64")
        conflict = (trend != 0) & (rng != 0) & (trend != rng)
        merged = np.sign(trend + rng)             # 同向只持一份；一方为 0 取另一方
        return _series(np.where(conflict, 0, merged), bars.index)


class HistMeanBaseline(BaseStrategy):
    """训练段历史均值基准（对照）。fit 只看 time < train_end 的 bar；with_model
    返回装好基准的新实例；没有模型时 generate_signals 拒绝出信号。"""

    fittable = True
    HORIZON_BARS = 0
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=HIST_MEAN_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def __init__(self, model: dict | None = None):
        self._model = dict(model) if model is not None else None

    @staticmethod
    def trailing_return(bars: pd.DataFrame) -> pd.Series:
        times = pd.to_datetime(bars["time"])
        anchor = times - pd.Timedelta(days=HIST_MEAN_DAYS)
        idx = np.searchsorted(times.to_numpy(), anchor.to_numpy(), side="right") - 1
        close = bars["close"].astype("float64").to_numpy()
        out = np.full(len(bars), np.nan)
        ok = idx >= 0
        out[ok] = close[ok] / close[idx[ok]] - 1.0
        return pd.Series(out, index=bars.index)

    def fit(self, bars_by_symbol: dict, costs_by_symbol: dict, params: dict,
            *, train_end, purge_bars: int) -> dict:
        if train_end is None:
            raise ValueError("HistMeanBaseline.fit 必须给出 train_end（只能用训练窗拟合）")
        bars = bars_by_symbol["XAUUSD"]
        r = self.trailing_return(bars)
        mask = pd.to_datetime(bars["time"]) < pd.Timestamp(train_end)
        values = r[mask].dropna()
        if len(values) < MIN_FIT_POINTS:
            raise ValueError(
                f"训练窗内可用于拟合的 R 只有 {len(values)} 个（< {MIN_FIT_POINTS}）")
        # 基准 = 训练窗（time < train_end）内 R 的均值：窗口长度 = 训练窗自身，取窗末值
        # （拟合量，只在训练切片上算；冻结后 with_model 才出信号）
        return {"mean_r": float(values.rolling(int(len(values))).mean().iloc[-1]),
                "n": int(len(values)),
                "train_end": pd.Timestamp(train_end).isoformat(),
                "lookback_days": HIST_MEAN_DAYS, "purge_bars": int(purge_bars)}

    def with_model(self, model: dict) -> "HistMeanBaseline":
        return HistMeanBaseline(model)

    @property
    def model(self) -> dict | None:
        return dict(self._model) if self._model is not None else None

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        if self._model is None:
            raise RuntimeError("HistMeanBaseline 没有拟合基准（先 fit 再 with_model）——拒绝出信号")
        r = self.trailing_return(bars).to_numpy() - float(self._model["mean_r"])
        return _series(np.where(np.isnan(r), 0, np.sign(r)), bars.index)
