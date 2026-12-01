"""B2 迭代线的策略库：若干信号族，每个配置封装成 A 层引擎可执行的 BaseStrategy。

约定：策略只输出 t 收盘时的目标方向 ∈ {−1, 0, +1}（只用 t 及之前已收盘 bar）；
成交、止损止盈、成本全部由 A 层引擎（backtest.engine_a）执行。这里的"止损/
止盈/时间止损"是交给引擎的 ExitRules，不是策略自己模拟的成交。手数由运行
参数给（首轮统一 0.01 手），不在策略里。

**探索阶段的族（既往暴露：aee36de 的第一轮在真实历史上跑过其中 25 组）**——保留
只为复现那份探索与做因果性回归，未预注册不得在真实历史上再跑：
- ma_cross   趋势跟随：SMA 快慢线交叉（与 backtest.reference.MaCrossATR 同式）；
- donchian   趋势跟随：N 根通道突破入场、较短通道出场、信号层 720 根时间止损
             （与 strategies.library.b1 同式）；
- bb_mr      均值回归：收盘偏离均线 ±kσ 入、回均值出；
- rsi_mr     均值回归：Wilder RSI 低于 lo 做多 / 高于 hi 做空，回到 50 出；
- breakout_atr 突破加 ATR 止损：N 根通道突破入场，信号层吊灯止损；
- voltrend_long 趋势过滤的多头（close > SMA 才持多）。

首轮预注册的两个交易族在 strategies.py（唐奇安 20/4 名义日、H1 20 根均值 2σ
均值回归），都是**有限窗定义**（``donchian_window`` / ``bb_mr_window``），回看界从定义推出。

窗口不变性（G0）：每个配置声明 lookback_bars——任一时刻的信号只依赖至多这么多
多根之前的 bar。有信号层时间止损的状态机取 entry_n + max_hold + 24；没有硬
时限的状态机（bb_mr 不带时间止损、breakout_atr 的吊灯状态）声明 UNBOUNDED_STATE_LOOKBACK。
**如实说明**：这些探索用的状态机（含带时间止损的）的回看声明都是经验口径，不是可证明的上界——
持有计时使信号带有路径相位，两段相同的近期行情配上不同的更早历史可以让相位一直错开
（见 ``bb_mr_window`` 的说明与 tests/test_iterate_features.py 的反例）。首轮预注册的两个信号
因此都改用**有限窗定义**：均值回归按裁决五第 9 项，唐奇安按裁决六 B1（第三轮评审在强趋势合成
路径上实测到状态机版 ``trend_only``、无路由对照、候选的窗口不变性都会不过）。探索族保留原样
只为复现既往探索。

行数说明（D71）：本模块超过 300 行（约 410）——探索库的 23 个配置分 6 个信号函数 + 配置数据类 +
两个有限窗定义（各带印函数、目标函数与推导出的回看界），每个函数都带因果性与回看的说明；
拆出去会把"信号族与它们的回看声明"分开。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from mt5quant.backtest.engine_a import atr_series
from mt5quant.research.iterate.features import wilder
from mt5quant.strategies.base import BaseStrategy, ExitRules, RequiredData

BARS_PER_DAY = 24
DONCHIAN_MAX_HOLD = 24 * 30     # 信号层时间止损（与 B1 相同：30 天）
UNBOUNDED_STATE_LOOKBACK = 2000  # 无硬时限的状态机声明的回看（约 8 个月的 H1）
MR_MAX_HOLD_BARS = 96           # 首轮均值回归的有限窗宽度（4 个名义日的 H1）——
                                # 沿用探索库里 bb_mr / rsi_mr 既有的 time_stop=96 约定，
                                # 事前取定，不是从任何收益里选的（裁决五第 9 项）


@dataclass(frozen=True)
class StrategyConfig:
    family: str
    params: dict = field(default_factory=dict)
    stop_k: float | None = None       # 硬止损（倍数 × 信号 bar 的 ATR14）
    take_k: float | None = None       # 硬止盈
    time_stop: int | None = None      # 持有满 N 根按收盘价出（None = 无时间止损）
    selectable: bool = True
    role: str = ""                    # "baseline" / "reference" 标注

    @property
    def key(self) -> str:
        p = ",".join(f"{k}={v}" for k, v in sorted(self.params.items()))
        return f"{self.family}({p})"

    @property
    def lookback(self) -> int:
        return family_lookback(self)

    def describe(self) -> dict:
        return {"family": self.family, "params": dict(self.params),
                "stop_k": self.stop_k, "take_k": self.take_k,
                "time_stop": self.time_stop, "lookback_bars": self.lookback,
                "selectable": self.selectable, "role": self.role}

    def exit_rules(self) -> ExitRules:
        return ExitRules(stop_loss_atr=self.stop_k, take_profit_atr=self.take_k,
                         time_stop_bars=self.time_stop)

    def strategy(self) -> "FamilyStrategy":
        return FamilyStrategy(self)


class FamilyStrategy(BaseStrategy):
    """把一个 StrategyConfig 交给 A 层引擎：信号 = direction()，出场 = 配置的规则。"""

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.exit_rules = cfg.exit_rules()
        self.required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                          lookback_bars=cfg.lookback)

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        self.validate_params(dict(params))
        return pd.Series(direction(self.cfg, bars), index=bars.index, dtype="int64")


def family_lookback(cfg: StrategyConfig) -> int:
    p, fam = cfg.params, cfg.family
    if fam == "ma_cross":
        return int(p["slow"]) + 2
    if fam == "donchian":
        return int(p["entry_days"]) * BARS_PER_DAY + DONCHIAN_MAX_HOLD + 24
    if fam in ("bb_mr", "rsi_mr"):
        return (int(p["n"]) + (cfg.time_stop or 0) + 24
                if cfg.time_stop else UNBOUNDED_STATE_LOOKBACK)
    if fam == "breakout_atr":
        return UNBOUNDED_STATE_LOOKBACK
    if fam == "voltrend_long":
        return int(p["sma_n"]) + 2
    if fam == "buy_hold":
        return 2
    raise ValueError(f"未知策略族：{fam!r}")


# ---------------------------------------------------------------- 信号函数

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


def donchian_prints(bars: pd.DataFrame, entry_n: int, exit_n: int) -> tuple[np.ndarray, ...]:
    """唐奇安的四类印（通道整体右移一根：close[t] 只对比 bars[t−n .. t−1] 的极值）。

    返回 (BL, BS, XL, XS) 四个布尔序列：
    - BL = 突破印（多头）：close[t] > 前 entry_n 根最高价；BS 对称（空头）；
    - XL = 出场印（多头）：close[t] < 前 exit_n 根最低价；XS 对称（空头）。
    预热不足（右移后为 NaN）→ 四类印都是 False。蕴含关系（exit_n < entry_n 时恒成立）：
    BS ⟹ XL、BL ⟹ XS、XL ⟹ ¬BL、XS ⟹ ¬BS；BL 与 XL 不可能在同一根，BS 与 XS 也不可能。
    每根印只依赖该根及之前 entry_n 根 bar。"""
    if exit_n >= entry_n:
        raise ValueError(f"donchian：exit_n({exit_n}) 须小于 entry_n({entry_n})")
    high, low, close = (bars[c].astype("float64") for c in ("high", "low", "close"))
    ent_hi = high.rolling(entry_n).max().shift(1).to_numpy()
    ent_lo = low.rolling(entry_n).min().shift(1).to_numpy()
    x_hi = high.rolling(exit_n).max().shift(1).to_numpy()
    x_lo = low.rolling(exit_n).min().shift(1).to_numpy()
    c = close.to_numpy()
    with np.errstate(invalid="ignore"):
        return c > ent_hi, c < ent_lo, c < x_lo, c > x_hi


def trend_target(break_long: np.ndarray, exit_long: np.ndarray, break_short: np.ndarray,
                 exit_short: np.ndarray, window: int) -> np.ndarray:
    """趋势族的有限窗目标（裁决六 B1：保留唐奇安 20/4 族，改成有可证明上界的有限窗规格）。

    事前定义：
    - **720 根计时的起点** = 最近一根突破印（BL 做多 / BS 做空）。持有多头 ⟺ 最近 window 根里
      出现过 BL，且它之后没有 XL（XL 含 BS：向下突破同时是多头出场印）；空头对称。
    - **复位**：出场印出现即归零；没有出场印时，最近一根突破印满 window 根（它距现在 ≥ window）
      也归零——这就是信号层的时间止损。
    - **同根出入场优先级**：同一根上 BL 与 XL 互斥、BS 与 XS 互斥；BL 必然同时是 XS，所以向上
      突破的那根空头归零、多头建立（目标从 −1 翻到 +1）；向下突破对称。目标恒在 {−1, 0, +1}。
    - **再入规则**：出场印之后，只有**新的**突破印才再入场；超时归零之后同样要等新的突破印；
      持有期间每一根新的突破印都把计时重新锚定（与 B1 状态机"从首次突破起算 720 根"不同——
      那种起算方式带有路径相位，任何回看长度都证明不了截窗重算与全历史一致）。
    - **可证明的回看界**：目标是最近 window 根印的纯函数（"最近一次印"用累加最大值求得），
      每根印只依赖该根及之前 entry_n 根 bar，所以目标只依赖最近 window + entry_n 根 bar
      （20/4、720：1200 根）。单族、两个路由阈值、无路由对照共用这一个函数。"""
    if window < 1:
        raise ValueError(f"trend_target：window ≥ 1（收到 {window}）")
    bl, xl = _latest_print_index(break_long), _latest_print_index(exit_long)
    bs, xs = _latest_print_index(break_short), _latest_print_index(exit_short)
    t = np.arange(len(break_long), dtype="int64")
    long_now = (bl >= 0) & (bl > t - window) & (bl > xl)
    short_now = (bs >= 0) & (bs > t - window) & (bs > xs)
    return (long_now.astype("int8") - short_now.astype("int8"))


def donchian_window(bars: pd.DataFrame, entry_n: int, exit_n: int,
                    window: int = DONCHIAN_MAX_HOLD) -> np.ndarray:
    """首轮预注册的唐奇安 20/4（有限窗定义）：印由 ``donchian_prints`` 给出，目标由
    ``trend_target`` 给出；空头出场印并入 XL（BS ⟹ XL）、多头突破印并入 XS（BL ⟹ XS），
    与定义一致（突破同时是对侧的出场）。"""
    bl, bs, xl, xs = donchian_prints(bars, entry_n, exit_n)
    return trend_target(bl, xl | bs, bs, xs | bl, int(window))


def donchian_lookback_bound(entry_n: int, window: int) -> int:
    """可证明的回看界：window + entry_n 根（从定义推出，见 trend_target）。"""
    return int(window) + int(entry_n)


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
                    max_hold: int | None) -> np.ndarray:
    """先判出场、再判入场的状态机（反向入场条件蕴含同向出场条件）；max_hold=None
    表示没有时间止损。"""
    n = len(entry_long)
    sig = np.zeros(n, dtype="int8")
    state, entry_i = 0, -1
    for i in range(n):
        if state == 1 and (exit_long[i] or (max_hold is not None
                                            and i - entry_i >= max_hold)):
            state = 0
        elif state == -1 and (exit_short[i] or (max_hold is not None
                                                and i - entry_i >= max_hold)):
            state = 0
        if state == 0 and entry_long[i]:
            state, entry_i = 1, i
        elif state == 0 and entry_short[i]:
            state, entry_i = -1, i
        sig[i] = state
    return sig


def _bb_mr(close: pd.Series, n: int, k: float, max_hold: int | None = 96) -> np.ndarray:
    mid = close.rolling(n).mean()
    sd = close.rolling(n).std()
    z = ((close - mid) / sd).to_numpy()
    with np.errstate(invalid="ignore"):
        e_long, e_short = z < -k, z > k
        x_long, x_short = z >= 0, z <= 0
    return _mean_reversion(e_long, e_short, x_long, x_short, max_hold)


def _latest_print_index(mask: np.ndarray) -> np.ndarray:
    """每根 bar 上"最近一次印"的下标（本根有印即本根；此前从没有 → −1）。"""
    idx = np.where(mask, np.arange(len(mask), dtype="int64"), -1)
    return np.maximum.accumulate(idx)


def window_target(sup_long: np.ndarray, ex_long: np.ndarray, sup_short: np.ndarray,
                  ex_short: np.ndarray, window: int = MR_MAX_HOLD_BARS) -> np.ndarray:
    """有限窗目标（只看四类印的布尔序列）：目标 +1 ⟺ 最近 window 根里出现过多头支撑印，
    且它之后没有多头退出印；目标 −1 ⟺ 空头的对称条件；其余 0。
    "最近一次印"用累加最大值求得，所以目标是最近 window 根印的纯函数——可证明的有限记忆。"""
    if window < 1:
        raise ValueError(f"window_target：window ≥ 1（收到 {window}）")
    sup_li, ex_li = _latest_print_index(sup_long), _latest_print_index(ex_long)
    sup_si, ex_si = _latest_print_index(sup_short), _latest_print_index(ex_short)
    t = np.arange(len(sup_long), dtype="int64")
    long_now = (sup_li >= 0) & (sup_li > t - window) & (sup_li > ex_li)
    short_now = (sup_si >= 0) & (sup_si > t - window) & (sup_si > ex_si)
    return (long_now.astype("int8") - short_now.astype("int8"))


def bb_mr_window(close: pd.Series, n: int, k: float, window: int = MR_MAX_HOLD_BARS) -> np.ndarray:
    """均值回归信号的**有限窗定义**（首轮预注册口径；裁决五第 9 项"等价的有限窗定义"）。

    z = (close − SMA_n) / σ_n（σ 为 0 或预热不足 → 该根无印；σ = 0 时 20 根收盘价全同，
    偏离没有尺度，按无印处理而不是除零）。每根 bar 上只看两类印：
    支撑印（多头 z < −k、空头 z > +k）与退出印（多头 z ≥ 0、空头 z ≤ 0）。目标由
    ``window_target`` 给出：
    - 目标 **+1** ⟺ 最近 window 根（含本根）里出现过多头支撑印，且它之后没有多头退出印；
    - 目标 **−1** ⟺ 最近 window 根里出现过空头支撑印，且它之后没有空头退出印；
    - 其余 0。k > 0 时两个条件不会同时成立。

    重新入场语义：退出印（z 过零）之后只有**新的**支撑印才再入场；没有退出印时，每一根
    新的支撑印都把"最长持有"重新锚定——信号最多维持到最后一根支撑印之后 window−1 根，
    之后即使 z 仍停在 (−k, 0) 也归零（这就是信号层的最长持有 + 确定性复位）。

    可证明的有限记忆：目标是最近 window 根 z 的纯函数，所以信号只依赖最近 window + n − 1
    根收盘价；单族、路由与合并对照三处共用这一个函数。对比：``_mean_reversion`` 那种带
    持有计时的状态机做不到——信号带有路径相位，截窗重算与全历史可以在任意远处不一致
    （tests/test_iterate_features.py 用构造的印序列给出反例）。
    """
    if n < 2 or not k > 0:
        raise ValueError(f"bb_mr_window：n ≥ 2、k > 0（收到 {n}, {k}）")
    mid = close.rolling(n).mean()
    sd = close.rolling(n).std()
    z = ((close - mid) / sd.where(sd > 0)).to_numpy()
    with np.errstate(invalid="ignore"):
        sup_l, ex_l = z < -k, z >= 0
        sup_s, ex_s = z > k, z <= 0
    return window_target(sup_l, ex_l, sup_s, ex_s, int(window))


def _rsi_mr(close: pd.Series, n: int, lo: float, hi: float, max_hold: int | None = 96) -> np.ndarray:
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
    state, extreme = 0, np.nan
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
                state, extreme = 1, h[i]
            elif c[i] < ent_lo[i]:
                state, extreme = -1, l[i]
        sig[i] = state
    return sig


def _voltrend_long(close: pd.Series, sma_n: int) -> np.ndarray:
    above = (close > close.rolling(sma_n).mean()).to_numpy()
    return above.astype("int8")


# 公开别名：首轮预注册策略（strategies.py）复用这些信号函数
donchian_signal = _donchian              # 探索用状态机（既往暴露；计时带路径相位，不是可证明的回看）
bb_mr_signal = _bb_mr                    # 探索用状态机（既往暴露；无硬时限）
bb_mr_finite_window = bb_mr_window       # 首轮预注册的有限窗定义（均值回归）
donchian_finite_window = donchian_window  # 首轮预注册的有限窗定义（唐奇安 20/4）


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
        return _bb_mr(close, int(p["n"]), float(p["k"]), cfg.time_stop)
    if fam == "rsi_mr":
        return _rsi_mr(close, int(p["n"]), float(p["lo"]), float(p["hi"]), cfg.time_stop)
    if fam == "breakout_atr":
        return _breakout_atr(bars, int(p["entry_n"]), float(p["atr_k"]))
    if fam == "voltrend_long":
        return _voltrend_long(close, int(p["sma_n"]))
    if fam == "buy_hold":
        return np.ones(len(bars), dtype="int8")
    raise ValueError(f"未知策略族：{fam!r}")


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
    for sma_n in (100, 200):
        rows.append(StrategyConfig("voltrend_long", {"sma_n": sma_n}))
    rows.append(StrategyConfig("buy_hold", {}, selectable=False, role="reference"))
    return tuple(rows)


STRATEGY_LIBRARY: tuple[StrategyConfig, ...] = _lib()
SELECTABLE = tuple(c for c in STRATEGY_LIBRARY if c.selectable)
BASELINE = next(c for c in STRATEGY_LIBRARY if c.role == "baseline")
