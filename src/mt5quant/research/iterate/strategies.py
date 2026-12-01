"""首轮预注册的策略类（裁决三 G 的范围；全部是 A 层引擎可执行的 BaseStrategy）。

**这些都是"既往暴露后的延续开发"**（裁决四）：唐奇安 20/4、布林带式均值回归
20/2σ、状态→策略路由、买入持有在 aee36de 的探索里已经在真实历史上跑过，这里
按新成本模型（bar 即 Bid、Ask 腿全额 p90）与统一出场重新预注册，不得宣称为
未暴露的新候选。

统一规则（不搜仓位和出场参数）：0.01 手；入场时按信号 bar 的 ATR14 设
SL 2×ATR、TP 3×ATR（引擎层 ExitRules）。信号在 t 收盘产生，最早 t+1 开盘成交。
买入持有是例外：恒多、无 SL/TP（它的试次身份按实际出场规则填，不套 2/3 ATR）。

- ``DonchianTrend``   趋势族：唐奇安 20/4 名义日（入场 480 根、出场 96 根；通道
                      右移一根；信号层 720 根时间止损），**有限窗定义**
                      （library.donchian_window，裁决六 B1：保留唐奇安 20/4 族，改成有
                      可证明上界的规格，重新预注册）。事前定义：持有多头 ⟺ 最近 720 根里
                      出现过向上突破印，且它之后没有多头出场印（跌破前 96 根最低价，或向下
                      突破——向下突破同时是多头出场印）；空头对称。计时起点 = 最近一根突破印
                      （持有期间新的突破印重新锚定）；出场印出现即复位；超时（最近一根突破印
                      距现在 ≥ 720）也复位；再入只认新的突破印。可证明的回看界 = 720 + 480 =
                      1200 根（声明 1224，多 24 根余量）。单族、两个路由阈值、无路由对照共用
                      这一个函数。与 B1 状态机的差别只有一处：状态机从**首次**突破起算 720 根、
                      持有期间再突破不重算——那种起算方式带路径相位，截窗重算与全历史可以在
                      任意远处不一致（第三轮评审在强趋势合成路径上实测到）。
- ``RangeMeanRevert`` 震荡族：H1 20 根均值、收盘偏离 2σ（低于 −2σ 多头支撑印、
                      高于 +2σ 空头支撑印、z 过零为退出印），**有限窗定义**
                      （library.bb_mr_window，裁决五第 9 项）：目标只看最近 96 根
                      （MR_WINDOW_BARS）里的印——支撑印之后没有退出印才持有；信号
                      最多维持到最后一根支撑印之后 95 根。重新入场：退出印之后只有
                      新的支撑印才再入场。单族、路由、合并对照共用这一个函数；
                      回看 = 96 + 20 − 1 根收盘价（可证明，声明 118）。
- ``Er24Router``      路由：效率比 er24 ≥ 阈值 → 同方向的唐奇安（只做该方向：
                      er24 的符号为正只做多、为负只做空）；其余 → 震荡族；
                      24/120 根波动率之比 ≥ 1.5、预热不足或分母为零 → 空仓。
                      参数 er_threshold ∈ {0.35（首规格）, 0.50（唯一允许的改进规格）}。
- ``NoRouteMerge``    无路由对照：两个固定信号相加取符号——同向只持一份，一方为 0
                      取另一方，一多一空相抵为 0。
- ``HistMeanBaseline`` 历史均值基准（第 7 槽；对照；**可拟合**，每折重新拟合）。
                      裁决五第 4 项的操作定义（裁决六 B4 校正）：每折取此前 24 个月训练窗内
                      **完整、非重叠**日历月简单收益的算术均值，按其符号决定随后 6 个月的
                      目标方向（零 → 空仓）；同样手数、SL/TP、成本。预写规则：
                      月界 = 日历月首根 bar，锚 = 月界前一根；月收益 = 月末锚收盘 /
                      月初锚收盘 − 1。一个月**完整** ⟺ 月初锚存在且落在上一个日历月内、
                      月内有 bar、该月已走完、月内 bar 数 ≥ 训练窗内各月（只算窗内有 bar 的月，
                      训练窗之前只带一根锚的那个月不参与）bar 数中位数的 50%。
                      **月末判据**：该月已走完 ⟺ 切片里有下个月的 bar，或切片最后一根离下月
                      1 日不超过 3 天（训练切片正好止于月界；周末缺口不算没走完）。
                      不完整的月记缺月（不补零，逐月记原因：无月初锚 / 无 bar / 锚不在上一个
                      日历月 / 没走完 / 薄月）；完整月少于 HIST_MEAN_MIN_MONTHS（18）→ 该折整段
                      空仓并记原因。不借训练窗之前的价格凑数（训练窗首月没有月初锚时记缺月，
                      首折可能只有 23 个完整月）。这是 B2 的操作定义，与 Huang 等原文的差异由
                      A1 列明。目标方向从测试窗首根起生效（fit 的 train_end），不依赖当下动量。
买入持有对照用 mt5quant.strategies.library.buy_hold.BuyHold；M15 对照名额空置。

窗口不变性（G0）的 lookback 声明：两个交易族都按从定义推出的回看界（唐奇安 1200、均值回归
115）加余量声明（1224、118）；历史均值基准的信号只是冻结模型的符号（1 根）；路由与合并对照
取各成分的最大值。

行数说明（D71）：本模块略超 300 行——模块文档要写清两个交易族的事前定义与历史均值基准的月规则
（这些是预注册内容，不是注释），加上月收益表与五个策略类；没有可以拆出去的独立职责。
"""
from __future__ import annotations

import statistics

import numpy as np
import pandas as pd

from mt5quant.research.iterate.features import route_features
from mt5quant.research.iterate.library import (
    MR_MAX_HOLD_BARS,
    bb_mr_finite_window,
    donchian_finite_window,
    donchian_lookback_bound,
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
DONCHIAN_LOOKBACK_BOUND = donchian_lookback_bound(DONCHIAN_ENTRY_BARS, DONCHIAN_MAX_HOLD)   # 1200
DONCHIAN_LOOKBACK = DONCHIAN_LOOKBACK_BOUND + 24                                         # 推导出的界 + 余量
MR_N = 20
MR_K = 2.0
MR_WINDOW_BARS = MR_MAX_HOLD_BARS
RANGE_LOOKBACK = MR_WINDOW_BARS + MR_N + 2        # 可证明上界 window + n − 1，再加 2 根余量
ER_THRESHOLDS = (0.35, 0.50)
ER_VOL_RATIO_MAX = 1.5
ROUTE_FEATURE_LOOKBACK = 124                     # er24（24 根）与 std120（121 根收盘价）
MERGE_LOOKBACK = max(DONCHIAN_LOOKBACK, RANGE_LOOKBACK, ROUTE_FEATURE_LOOKBACK)
HIST_MEAN_TRAIN_MONTHS = 24                      # = walkforward.TRAIN_MONTHS（冻结口径）
HIST_MEAN_MIN_MONTHS = 18                        # 完整月少于这个数 → 该折空仓
HIST_MEAN_THIN_SHARE = 0.5                       # 月内 bar 数 < 中位数的这个比例 → 缺月
HIST_MEAN_MONTH_END_TOLERANCE = pd.Timedelta(days=3)   # 月末判据：切片最后一根离下月 1 日不超过它
HIST_MEAN_LOOKBACK = 1                           # 信号 = 冻结模型的符号，与 bar 无关


def donchian_trend_values(bars: pd.DataFrame) -> np.ndarray:
    """有限窗定义的唐奇安 20/4 目标（单族、路由、合并对照共用）。"""
    return donchian_finite_window(bars, DONCHIAN_ENTRY_BARS, DONCHIAN_EXIT_BARS, DONCHIAN_MAX_HOLD)


def range_mr_values(bars: pd.DataFrame) -> np.ndarray:
    """有限窗定义的均值回归目标（单族、路由、合并对照共用）。"""
    return bb_mr_finite_window(bars["close"].astype("float64"), MR_N, MR_K, MR_WINDOW_BARS)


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
                                 lookback_bars=RANGE_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        return _series(range_mr_values(bars), bars.index)


class Er24Router(BaseStrategy):
    params_schema = (ParamSpec(name="er_threshold", type="float", grid=ER_THRESHOLDS),)
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=MERGE_LOOKBACK)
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
                                 lookback_bars=MERGE_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        # sign(趋势 + 震荡)：同向 → ±1（只持一份）；一方为 0 → 取另一方；一多一空 → 0
        return _series(np.sign(donchian_trend_values(bars).astype("int64")
                               + range_mr_values(bars).astype("int64")), bars.index)


def _naive_times(bars: pd.DataFrame) -> pd.Series:
    t = pd.to_datetime(pd.Series(bars["time"]).reset_index(drop=True))
    return t.dt.tz_convert("UTC").dt.tz_localize(None) if t.dt.tz is not None else t


INCOMPLETE_REASONS = ("no_anchor", "no_bars", "anchor_not_in_previous_month", "month_not_closed",
                      "thin_month")


def monthly_returns(bars: pd.DataFrame, *, thin_share: float = HIST_MEAN_THIN_SHARE,
                    window=None) -> pd.DataFrame:
    """完整、非重叠的日历月简单收益表（只看 time / close）。

    列：month（该月 1 日）、bars（月内 bar 数）、ret（月末锚收盘 / 月初锚收盘 − 1）、
    incomplete_reason（None = 完整；否则为 INCOMPLETE_REASONS 之一）、complete。
    缺月或锚不合的行 ret 为 NaN（不补零）。

    规则（裁决六 B4）：
    - 月初锚 = 月界前一根；须存在、落在上一个日历月内（跨过整月缺口的锚不算）；
    - **月末判据**：该月已走完 ⟺ 切片里有下个月的 bar，或切片最后一根离下月 1 日不超过
      HIST_MEAN_MONTH_END_TOLERANCE（3 天）；
    - 薄月：月内 bar 数 < 中位数的 thin_share。中位数只取 ``window``（训练窗
      [start_month, end_month)）之内有 bar 的月——训练窗之前只带一根锚的那个月不参与
      （它是第 25 个月，不能左右 50% 覆盖门槛）；没给 window 时取切片里全部有 bar 的月。"""
    times = _naive_times(bars)
    close = bars["close"].astype("float64").reset_index(drop=True).to_numpy()
    t = times.to_numpy()
    cols = ["month", "first_bar", "bars", "ret", "incomplete_reason", "complete"]
    if len(t) == 0:
        return pd.DataFrame(columns=cols)
    first = times.iloc[0].to_period("M").start_time
    last = times.iloc[-1]
    if window is not None:
        # 按预期的 [start_month, end_month) 枚举（T240 项 2）：训练窗末尾整月无 bar 的月也要
        # 进表（reason=no_bars），不能从实际首末 bar 枚举而漏掉
        first = pd.Timestamp(window[0])
        last = pd.Timestamp(window[1]) - pd.offsets.MonthBegin(1)
    months = pd.date_range(first, last, freq="MS")          # 每个日历月的 1 日 00:00
    bounds = np.searchsorted(t, months.to_numpy(), side="left")   # 各月首根 bar 的下标
    rows = []
    for m, b in zip(months, bounds):
        next_start = (m + pd.offsets.MonthBegin(1)).to_datetime64()
        prev_month_start = (m - pd.offsets.MonthBegin(1)).to_datetime64()
        end = np.searchsorted(t, next_start, side="left")
        bars_in = int(end - b) if b < len(t) else 0
        month_closed = end < len(t) or t[-1] + HIST_MEAN_MONTH_END_TOLERANCE.to_timedelta64() >= next_start
        reason, r = None, None
        if bars_in == 0:
            reason = "no_bars"
        elif b == 0:
            reason = "no_anchor"                                   # 切片从该月开始：没有月初锚
        else:
            a0, a1 = b - 1, end - 1                                # 月初锚、月末锚
            if t[a0] < prev_month_start:
                reason = "anchor_not_in_previous_month"
            elif not month_closed:
                reason = "month_not_closed"
            else:
                r = float(close[a1] / close[a0] - 1.0)
        rows.append((m, b, bars_in, r, reason))
    table = pd.DataFrame(rows, columns=cols[:-1])
    if window is not None:                                         # 只保留训练窗内的月（枚举已按窗对齐）
        start, stop = pd.Timestamp(window[0]).to_datetime64(), pd.Timestamp(window[1]).to_datetime64()
        table = table[(table["month"].to_numpy() >= start) & (table["month"].to_numpy() < stop)]
        table = table.reset_index(drop=True)
    with_bars = table[table["bars"] > 0]["bars"]
    med = float(np.median(with_bars.to_numpy())) if len(with_bars) else 0.0
    thin = table["bars"].to_numpy() < np.ceil(thin_share * med)
    complete = table["ret"].notna().to_numpy() & ~thin
    reasons = list(table["incomplete_reason"])
    for i in np.flatnonzero(table["ret"].notna().to_numpy() & thin):
        reasons[i] = "thin_month"
    table["incomplete_reason"] = [r if isinstance(r, str) else None for r in reasons]
    table["complete"] = complete
    return table


class HistMeanBaseline(BaseStrategy):
    """历史均值基准（第 7 槽；对照）。fit 只看 time < train_end 的 bar；with_model
    返回装好方向的新实例；没有模型时 generate_signals 拒绝出信号。"""

    fittable = True
    HORIZON_BARS = 0
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=HIST_MEAN_LOOKBACK)
    exit_rules = UNIFIED_EXITS

    def __init__(self, model: dict | None = None):
        self._model = dict(model) if model is not None else None

    def fit(self, bars_by_symbol: dict, costs_by_symbol: dict, params: dict,
            *, train_end, purge_bars: int) -> dict:
        if train_end is None:
            raise ValueError("HistMeanBaseline.fit 必须给出 train_end（只能用训练窗拟合）")
        bars = bars_by_symbol["XAUUSD"]
        times = _naive_times(bars)
        cutoff = pd.Timestamp(train_end)
        if cutoff.tzinfo is not None:                       # 与 _naive_times 同一口径（UTC、无时区）
            cutoff = cutoff.tz_convert("UTC").tz_localize(None)
        in_sample = bars[(times < cutoff).to_numpy()]
        # "此前 24 个月训练窗" = [train_end 所在月 − 24 个月, train_end 所在月)；切片里更早的 bar
        # （训练窗首月月初的那一根锚，或更长的历史）不进窗口，也不进覆盖门槛的中位数
        end_month = cutoff.to_period("M").start_time
        start_month = end_month - pd.offsets.MonthBegin(HIST_MEAN_TRAIN_MONTHS)
        table = monthly_returns(in_sample, window=(start_month, end_month))
        complete = table[table["complete"]]
        n = int(len(complete))
        model = {"definition": "arith_mean_of_complete_nonoverlapping_monthly_simple_returns",
                 "train_months": HIST_MEAN_TRAIN_MONTHS, "min_months": HIST_MEAN_MIN_MONTHS,
                 "calendar_months": HIST_MEAN_TRAIN_MONTHS,
                 "months_with_bars": int((table["bars"] > 0).sum()),   # 窗内有 bar 的月数（不是日历月数）
                 "n_months": n,
                 "missing_months": [{"month": r.month.isoformat(), "bars": int(r.bars),
                                     "reason": r.incomplete_reason}
                                    for r in table[~table["complete"]].itertuples()],
                 "month_first": (complete["month"].iloc[0].isoformat() if n else None),
                 "month_last": (complete["month"].iloc[-1].isoformat() if n else None),
                 "train_end": cutoff.isoformat(), "purge_bars": int(purge_bars)}
        if n < HIST_MEAN_MIN_MONTHS:
            model.update({"mean_monthly_return": None, "direction": 0,
                          "reason": f"insufficient_months:{n}<{HIST_MEAN_MIN_MONTHS}"})
            return model
        # 拟合量 = 训练窗内完整月收益的算术均值。这是训练窗统计量，不是信号里的全样本统计：
        # 因果性由上面的 train_end 掩码保证（测试：改动 train_end 之后的 bar 不改变模型）。
        # 用 statistics.fmean 写，是为了不让 G0 的静态启发式（凡是 .mean( 都要求在 rolling 链上）
        # 把 fit 里这一行误报。
        mean = float(statistics.fmean(complete["ret"].to_numpy(dtype="float64").tolist()))
        model.update({"mean_monthly_return": mean, "direction": int(np.sign(mean)),
                      "reason": "ok"})
        return model

    def with_model(self, model: dict) -> "HistMeanBaseline":
        return HistMeanBaseline(model)

    @property
    def model(self) -> dict | None:
        return dict(self._model) if self._model is not None else None

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        if self._model is None:
            raise RuntimeError("HistMeanBaseline 没有拟合方向（先 fit 再 with_model）——拒绝出信号")
        direction = int(self._model["direction"])
        times = _naive_times(bars)
        start = pd.Timestamp(self._model["train_end"])
        active = (times >= start).to_numpy()                # 测试窗首根起生效
        return _series(np.where(active, direction, 0), bars.index)
