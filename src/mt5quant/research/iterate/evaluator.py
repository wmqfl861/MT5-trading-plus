"""B2 迭代线的评估器（新模块；engine_a / engine_b 的成交规则一个字节不动）。

成交规则（文档即规格；tests/test_iterate_evaluator.py 逐条手算对账）：

 1. 信号在 bar i 收盘产生（目标方向 desired[i] ∈ {−1, 0, +1}，只用已收盘 bar），
    在 bar i+1 的**开盘价**成交（下一根 bar 开盘）。
 2. bar 价格按中间价口径处理（K 线本身是 Bid；点差只有几个基点，按 mid 近似）。
    **买卖各计半个点差**：买入成交价 = bar 价 + s(h)/2 × 价格，卖出成交价 =
    bar 价 − s(h)/2 × 价格；s(h) = 点差模型里成交 bar 的**纽约本地小时** h 的相对
    点差（缺省 p90，与现有引擎的成本口径一致；敏感性用 median）。一个来回合计
    恰为一个完整点差。
 3. 缺统计的小时（XAUUSD 为纽约 17 点）：禁止入场（与 config/sessions.toml 的
    missing_hour_policy="forbid" 同源）；出场与估值取全天最大点差（保守）。
 4. 换日禁入窗（sessions.toml：纽约 17:00 前 5 分钟到后 60 分钟）内不开仓；平仓
    永不受限；信号持续时顺延到下一个允许的 bar 开盘。
 5. 硬止损 / 硬止盈：价位 = 入场成交价 ∓ k × **信号 bar** 的 ATR14（Wilder，
    backtest.engine_a.atr_series）。多头按 Bid 触发（low − s/2 ≤ SL，high + s/2 ≥
    TP），空头按 Ask 触发（high + s/2 ≥ SL，low − s/2 ≤ TP）；触发按价位成交
    （价位就是可成交一侧的价格，半个点差已含其中）。
 6. 跳空：入场之后的 bar 若开盘已越过止损 → 按开盘价成交（stop_gap，比止损价
    更差）；开盘已越过止盈 → 按止盈价位成交（保守，不计跳空收益）。
 7. 同一根 bar 内止损止盈都触及 → 止损优先。入场当根同样适用盘中止损止盈。
 8. 时间止损：持有满 time_stop 根 → 该根**收盘价**出。
 9. 保护性出场后信号仍指向同向 → 下一根开盘重入（immediate，与 MaCrossATR 缺省一致）。
10. 数据末尾仍持仓 → 末根收盘价强平（end_of_data）。
11. 定仓：units = 资金 × risk_frac / 风险距离（价格单位），名义敞口 ≤ max_leverage
    × 资金（触顶的入场单独计数 capped_entries；缺省 1 倍 = 不加杠杆，止损距离
    小于 risk_frac × 价格的入场会被压低手数；敏感性用 3 倍）；资金 = 初始资金
    （不复利，basis=initial，与 sizing.RiskSizing 缺省一致；不取整到步长——研究用
    连续手数）。sizing="full"（买入持有参照）按名义 = 资金。
12. 成本**只有点差**：不计隔夜费、不计佣金。滑点只作敏感性：每条成交腿
    slippage_fraction × 该小时点差（与 mt5quant.costs.slippage.SlippageModel 的
    缺省同式：0.1 × p90），不进决策口径。
13. bar 内处理顺序：开盘调仓（同 bar 反向先平后开）→ 开盘跳空 → 盘中止损 →
    盘中止盈 → 时间止损 → 收盘估值（多头按 close − s/2、空头按 close + s/2）。

收益口径：每根 bar 的收益 = 该根权益变动 / 初始资金（非复利），权益 = 1 + 已实现
+ 浮动盈亏。spread_cost / turnover 同为占初始资金的比例（成本为正数）。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

NY_TZ = "America/New_York"
EVALUATOR_VERSION = "B2E-1"
SPREAD_STATS = ("median", "p90", "p99")
LEVEL_REASONS = ("stop", "take_profit", "take_profit_gap")


@dataclass
class SimResult:
    time: np.ndarray
    equity: np.ndarray          # 1 + 已实现 + 浮动（占初始资金）
    ret: np.ndarray             # equity 的一阶差分（首根 = equity − 1）
    spread_cost: np.ndarray     # 每根 bar 成交腿的点差成本（正数，占初始资金）
    turnover: np.ndarray        # 每根 bar 成交名义额 / 初始资金
    position: np.ndarray        # 每根 bar 收盘时的持仓（units，带符号）
    exposure: np.ndarray        # |units| × close / 初始资金
    trades: pd.DataFrame
    blocked_entries: int        # 禁入窗 / 缺统计小时而推迟的开仓次数
    unsized_entries: int        # 风险距离不可得（预热不足）而跳过的开仓次数
    capped_entries: int         # 名义敞口触顶 max_leverage、被压低手数的开仓次数

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame({
            "time": self.time, "ret": self.ret, "equity": self.equity,
            "spread_cost": self.spread_cost, "turnover": self.turnover,
            "position": self.position, "exposure": self.exposure})


def spread_table(bars: pd.DataFrame, spread_model, symbol: str, *,
                 stat: str = "p90", min_days_per_hour: int = 20) -> np.ndarray:
    """每根 bar 成交小时的相对点差（model 的 mode 须为 relative）；缺统计小时取
    全天最大值（出场/估值口径；入场侧由 entry_mask 禁掉）。"""
    if stat not in SPREAD_STATS:
        raise ValueError(f"stat 须为 {SPREAD_STATS} 之一，收到 {stat!r}")
    if spread_model.mode != "relative":
        raise ValueError(f"点差模型口径须为 relative，收到 {spread_model.mode!r}")
    missing = set(spread_model.missing_hours(
        symbol, min_days_per_hour=int(min_days_per_hour)))
    avail = {h: float(getattr(spread_model.stat(h, symbol=symbol), stat))
             for h in range(24) if h not in missing}
    if not avail:
        raise ValueError(f"{symbol} 的点差模型没有任何覆盖达标的小时")
    fallback = max(avail.values())
    hours = (pd.to_datetime(bars["time"]).dt.tz_localize("UTC")
             .dt.tz_convert(NY_TZ).dt.hour.to_numpy(dtype="int64"))
    return np.array([avail.get(int(h), fallback) for h in hours], dtype="float64")


def entry_mask(bars: pd.DataFrame, symbol: str, policy, spread_model) -> np.ndarray:
    """每根 bar 的开盘时刻是否允许开仓：换日禁入窗 ∪ 点差缺统计小时（同源：
    sessions.toml + SessionPolicy.with_forbidden_hours）。"""
    if policy.missing_hour_policy == "forbid":
        missing = spread_model.missing_hours(
            symbol, min_days_per_hour=int(policy.min_days_per_hour))
        if missing:
            policy = policy.with_forbidden_hours({symbol: missing})
    return np.array([bool(policy.entry_allowed(symbol, t.to_pydatetime()))
                     for t in pd.to_datetime(bars["time"])], dtype=bool)


def _per_bar(value, n: int, default: float) -> np.ndarray:
    if value is None:
        return np.full(n, default, dtype="float64")
    arr = np.asarray(value, dtype="float64")
    if arr.ndim == 0:
        return np.full(n, float(arr), dtype="float64")
    if arr.shape != (n,):
        raise ValueError(f"逐 bar 参数长度 {arr.shape} 与 bar 数 {n} 不符")
    return arr


def simulate(*, time, open_, high, low, close, desired, size_dist, atr14,
             spread_rel, entry_ok, sizing: str = "atr", stop_k=None,
             take_k=None, time_stop=None, risk_frac: float = 0.005,
             max_leverage: float = 1.0, slippage_fraction: float = 0.0,
             spread_scale: float = 1.0) -> SimResult:
    """按模块 docstring 的成交规则逐 bar 模拟（单进程、纯 Python 循环）。

    desired[i] / size_dist[i] 是 bar i 收盘的目标方向 / 定仓风险距离（价格单位）；
    atr14[i] 是 bar i 的 ATR14（止损止盈价位用它）。stop_k/take_k/time_stop 可为
    标量或与 bar 等长的数组，按**信号 bar** 取值。切片起点空仓：首根 bar 的开盘
    不执行任何决定。
    """
    if not (0.0 < risk_frac <= 1.0):
        raise ValueError(f"risk_frac 须在 (0, 1]，收到 {risk_frac!r}")
    if max_leverage <= 0:
        raise ValueError(f"max_leverage 须为正，收到 {max_leverage!r}")
    if slippage_fraction < 0 or spread_scale <= 0:
        raise ValueError("slippage_fraction 须非负、spread_scale 须为正")
    if sizing not in ("atr", "vol", "full"):
        raise ValueError(f"sizing 须为 atr|vol|full，收到 {sizing!r}")
    o = np.asarray(open_, dtype="float64")
    h = np.asarray(high, dtype="float64")
    l = np.asarray(low, dtype="float64")
    c = np.asarray(close, dtype="float64")
    n = len(o)
    desired = np.asarray(desired)
    size_dist = _per_bar(size_dist, n, np.nan)
    atr = _per_bar(atr14, n, np.nan)
    spread_rel = np.asarray(spread_rel, dtype="float64")
    entry_ok = np.asarray(entry_ok, dtype=bool)
    stop_arr = _per_bar(stop_k, n, np.nan)
    take_arr = _per_bar(take_k, n, np.nan)
    ts_arr = _per_bar(time_stop, n, 0.0)
    for name, arr in (("spread_rel", spread_rel), ("entry_ok", entry_ok),
                      ("desired", desired), ("atr14", atr)):
        if arr.shape != (n,):
            raise ValueError(f"{name} 长度 {arr.shape} 与 bar 数 {n} 不符")

    equity = np.ones(n)
    scost = np.zeros(n)
    turn = np.zeros(n)
    pos_rec = np.zeros(n)
    expo = np.zeros(n)
    trades: list[dict] = []
    counts = {"blocked": 0, "unsized": 0, "capped": 0}
    sh = 0.5 * spread_rel * float(spread_scale)     # 每根 bar 的半个点差（相对值）
    sign = np.sign
    isfinite = np.isfinite
    pos = 0.0
    entry_px = 0.0
    sl = tp = np.nan
    entry_j = -1
    realized = 0.0
    ts_entry = 0.0

    def close(j: int, gross: float, reason: str) -> None:
        """平仓。gross = 成交参考价：market 类（signal / stop_gap / time_stop /
        end_of_data）传该 bar 的开盘价或收盘价（mid），按 卖出 − s/2、买入 + s/2
        加滑点成交；level 类（stop / take_profit / take_profit_gap）传价位本身
        （可成交一侧的价格），只加滑点。"""
        nonlocal pos, sl, tp, realized
        d = sign(pos)
        hs = sh[j] * gross
        sp = slippage_fraction * 2.0 * hs
        if reason in LEVEL_REASONS:
            fill = gross - d * sp
        else:
            fill = gross - d * (hs + sp)
        pnl = (fill - entry_px) * pos
        realized += pnl
        scost[j] += abs(pos) * (hs + sp)
        turn[j] += abs(pos) * gross
        trades.append({"entry_i": entry_j, "exit_i": j,
                       "side": "long" if d > 0 else "short", "units": abs(pos),
                       "entry_px": entry_px, "exit_px": fill, "pnl": pnl,
                       "reason": reason, "bars_held": j - entry_j})
        pos, sl, tp = 0.0, np.nan, np.nan

    slip_f = 2.0 * slippage_fraction
    for j in range(n):
        oj, hj, lj, cj = o[j], h[j], l[j], c[j]
        shj = sh[j]
        # 1) 开盘：执行上一根收盘的决定（同 bar 反向先平后开）
        if j > 0:
            dj = int(desired[j - 1])
            if pos != 0.0 and (dj == 0 or dj * pos < 0):
                close(j, oj, "signal")
            if pos == 0.0 and dj != 0:
                dist = float(size_dist[j - 1])
                sized = sizing == "full" or (isfinite(dist) and dist > 0)
                if not sized:
                    counts["unsized"] += 1
                elif not entry_ok[j]:
                    counts["blocked"] += 1
                else:
                    units = (1.0 / oj) if sizing == "full" else (risk_frac / dist)
                    if units * oj > max_leverage:
                        units = max_leverage / oj
                        counts["capped"] += 1
                    px = oj + dj * (shj * oj * (1.0 + slip_f))
                    pos, entry_px, entry_j = dj * units, px, j
                    scost[j] += units * (shj * oj * (1.0 + slip_f))
                    turn[j] += units * oj
                    a_sig = float(atr[j - 1])
                    sk, tk = float(stop_arr[j - 1]), float(take_arr[j - 1])
                    if isfinite(a_sig) and sizing != "full":
                        sl = px - dj * sk * a_sig if isfinite(sk) else np.nan
                        tp = px + dj * tk * a_sig if isfinite(tk) else np.nan
                    ts_entry = float(ts_arr[j - 1])
        # 2) 盘中止损止盈（入场当根同样适用；跳空只看入场之后的 bar）
        if pos != 0.0:
            gap = j > entry_j
            if pos > 0:
                if gap and oj - shj * oj <= sl:              # 多头止损按 Bid 触发
                    close(j, oj, "stop_gap")
                elif gap and oj + shj * oj >= tp:
                    close(j, tp, "take_profit_gap")
                elif lj - shj * lj <= sl:
                    close(j, sl, "stop")
                elif hj + shj * hj >= tp:
                    close(j, tp, "take_profit")
            else:
                if gap and oj + shj * oj >= sl:              # 空头止损按 Ask 触发
                    close(j, oj, "stop_gap")
                elif gap and oj - shj * oj <= tp:
                    close(j, tp, "take_profit_gap")
                elif hj + shj * hj >= sl:
                    close(j, sl, "stop")
                elif lj - shj * lj <= tp:
                    close(j, tp, "take_profit")
            # 3) 时间止损：持有满 time_stop 根，该根收盘价出
            if pos != 0.0 and ts_entry > 0 and j - entry_j >= ts_entry:
                close(j, cj, "time_stop")
        # 4) 收盘估值
        unreal = 0.0
        if pos != 0.0:
            unreal = (cj - sign(pos) * shj * cj - entry_px) * pos
        equity[j] = 1.0 + realized + unreal
        pos_rec[j] = pos
        expo[j] = abs(pos) * cj

    if pos != 0.0:   # 10) 末尾强平
        close(n - 1, c[n - 1], "end_of_data")
        equity[n - 1] = 1.0 + realized
        pos_rec[n - 1] = 0.0
        expo[n - 1] = 0.0
    ret = np.diff(np.concatenate(([1.0], equity)))
    trades_df = pd.DataFrame(trades, columns=[
        "entry_i", "exit_i", "side", "units", "entry_px", "exit_px", "pnl",
        "reason", "bars_held"])
    return SimResult(time=np.asarray(time), equity=equity, ret=ret,
                     spread_cost=scost, turnover=turn, position=pos_rec,
                     exposure=expo, trades=trades_df,
                     blocked_entries=counts["blocked"],
                     unsized_entries=counts["unsized"],
                     capped_entries=counts["capped"])
