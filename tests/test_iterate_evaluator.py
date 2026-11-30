"""B2 迭代线：评估器成交规则逐条手算对账（模块 docstring 的 13 条）。

手算口径：bar 价格按 mid；相对点差 s = 0.0004 → 半点差 = 0.0002×价格；ATR14
恒为 2.0；stop_k=2 → 定仓距离 4.0，risk_frac=0.005 → units = 0.00125。
"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.backtest import engine_a
from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate import evaluator
from mt5quant.research.iterate.evaluator import entry_mask, simulate, spread_table
from mt5quant.strategies.base import BaseStrategy, ExitRules, RequiredData
from mt5data.sessions import SessionPolicy

S = 0.0004
HS = S / 2.0
ATR = 2.0
UNITS = 0.005 / 4.0


def run(ohlc, desired, **kw):
    """ohlc：[(o, h, l, c), ...]。缺省：全允许开仓、点差恒为 S、ATR 恒为 2。"""
    n = len(desired)
    rows = list(ohlc) + [FLAT[0]] * (n - len(ohlc))        # 不足处用平盘 bar 补齐
    a = np.asarray(rows[:n], dtype="float64")
    times = pd.date_range("2023-06-01 12:00", periods=n, freq="h")
    kw.setdefault("size_dist", np.full(n, 4.0))
    kw.setdefault("atr14", np.full(n, ATR))
    kw.setdefault("spread_rel", np.full(n, S))
    kw.setdefault("entry_ok", np.ones(n, dtype=bool))
    kw.setdefault("risk_frac", 0.005)
    kw.setdefault("max_leverage", 3.0)
    return simulate(time=times.to_numpy(), open_=a[:, 0], high=a[:, 1], low=a[:, 2],
                    close=a[:, 3], desired=np.asarray(desired, dtype="int8"), **kw)


FLAT = [(1000, 1001, 999, 1000)] * 6


def test_signal_fills_at_next_open_with_half_spread_on_each_leg():
    res = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0)
    assert len(res.trades) == 1
    t = res.trades.iloc[0]
    assert (t["entry_i"], t["exit_i"], t["reason"], t["side"]) == (1, 3, "signal", "long")
    assert t["entry_px"] == pytest.approx(1000 * (1 + HS))      # 买 = bar 价 + s/2
    assert t["exit_px"] == pytest.approx(1000 * (1 - HS))       # 卖 = bar 价 − s/2
    assert t["units"] == pytest.approx(UNITS)
    # 同价进出恰亏一个点差 × 名义
    assert t["pnl"] == pytest.approx(-S * 1000 * UNITS)
    assert res.spread_cost.sum() == pytest.approx(S * 1000 * UNITS)
    assert res.turnover.sum() == pytest.approx(2 * 1000 * UNITS)
    assert res.position.tolist() == [0, UNITS, UNITS, 0, 0, 0]
    assert res.equity[-1] == pytest.approx(1 - S * 1000 * UNITS)
    assert res.ret[0] == 0.0                                 # 切片起点空仓


def test_long_stop_triggers_on_bid_low_and_fills_at_level():
    ohlc = [(1000, 1001, 999, 1000), (1000, 1002, 998, 1001), (1001, 1003, 990, 992),
            (992, 993, 991, 992), *FLAT]
    res = run(ohlc, [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0)
    t = res.trades.iloc[0]
    assert t["reason"] == "stop" and t["exit_i"] == 2
    assert t["exit_px"] == pytest.approx(1000 * (1 + HS) - 4.0)       # 价位成交
    assert t["pnl"] == pytest.approx(-0.005)                           # = −risk_frac
    # 两腿各半：入场腿按开盘价计，止损腿按价位价计（半个点差已含在价位里）
    assert res.spread_cost.sum() == pytest.approx(
        UNITS * HS * (1000 + (1000 * (1 + HS) - 4.0)))


def test_long_take_profit_triggers_on_bid_high():
    ohlc = [(1000, 1001, 999, 1000), (1000, 1002, 998, 1001), (1001, 1010, 999, 1008),
            (1008, 1009, 1007, 1008), *FLAT]
    res = run(ohlc, [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0)
    t = res.trades.iloc[0]
    assert t["reason"] == "take_profit"
    assert t["exit_px"] == pytest.approx(1000 * (1 + HS) + 6.0)
    assert t["pnl"] == pytest.approx(6.0 * UNITS)


def test_same_bar_stop_and_tp_gives_stop_priority():
    ohlc = [(1000, 1001, 999, 1000), (1000, 1002, 998, 1001), (1001, 1010, 990, 1000),
            *FLAT]
    res = run(ohlc, [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0)
    t = res.trades.iloc[0]
    assert t["reason"] == "stop" and t["exit_px"] == pytest.approx(1000 * (1 + HS) - 4.0)


def test_gap_through_stop_fills_at_open_and_gap_through_tp_at_level():
    gap_stop = run([(1000, 1001, 999, 1000), (1000, 1002, 998, 1001), (990, 991, 989, 990),
                    *FLAT], [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0).trades.iloc[0]
    assert gap_stop["reason"] == "stop_gap"
    assert gap_stop["exit_px"] == pytest.approx(990 * (1 - HS))      # 比止损价更差
    gap_tp = run([(1000, 1001, 999, 1000), (1000, 1002, 998, 1001), (1010, 1011, 1009, 1010),
                  *FLAT], [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0).trades.iloc[0]
    assert gap_tp["reason"] == "take_profit_gap"
    assert gap_tp["exit_px"] == pytest.approx(1000 * (1 + HS) + 6.0)  # 保守：按价位


def test_short_side_triggers_on_ask():
    base = [(1000, 1001, 999, 1000), (1000, 1002, 998, 1001)]
    stop = run(base + [(1001, 1005, 999, 1004), *FLAT], [-1, -1, 0, 0, 0, 0],
               stop_k=2.0, take_k=3.0).trades.iloc[0]
    assert stop["reason"] == "stop" and stop["side"] == "short"
    assert stop["entry_px"] == pytest.approx(1000 * (1 - HS))       # 空头入场 = 卖出
    assert stop["exit_px"] == pytest.approx(1000 * (1 - HS) + 4.0)  # Ask = bar 价 + s/2
    assert stop["pnl"] == pytest.approx(-0.005)
    tp = run(base + [(1001, 1003, 990, 992), *FLAT], [-1, -1, 0, 0, 0, 0],
             stop_k=2.0, take_k=3.0).trades.iloc[0]
    assert tp["reason"] == "take_profit"
    assert tp["exit_px"] == pytest.approx(1000 * (1 - HS) - 6.0)
    assert tp["pnl"] == pytest.approx(6.0 * UNITS)


def test_entry_bar_is_subject_to_intrabar_stop_but_not_gap_check():
    res = run([(1000, 1001, 999, 1000), (1000, 1002, 990, 991), *FLAT],
              [1, 1, 0, 0, 0, 0], stop_k=2.0, take_k=3.0)
    assert res.trades.iloc[0]["reason"] == "stop"
    assert res.trades.iloc[0]["exit_i"] == 1
    # 入场当根不存在"跳空"：入场价就是该根开盘价，盘中仍按 low − s/2 触发
    res2 = run([(1000, 1001, 999, 1000), (990, 992, 984, 991), *FLAT],
               [1, 0, 0, 0, 0, 0], stop_k=2.0)
    assert res2.trades.iloc[0]["reason"] == "stop"
    assert res2.trades.iloc[0]["exit_px"] == pytest.approx(990 * (1 + HS) - 4.0)


def test_entry_banned_bar_defers_entry_and_exits_are_never_blocked():
    ok = np.ones(6, dtype=bool)
    ok[1] = False
    res = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0, entry_ok=ok)
    assert res.blocked_entries == 1
    assert res.trades.iloc[0]["entry_i"] == 2                # 顺延到下一个允许的开盘
    ok2 = np.ones(6, dtype=bool)
    ok2[3] = False
    res2 = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0, entry_ok=ok2)
    assert res2.trades.iloc[0]["exit_i"] == 3                # 平仓不受禁入限制


def test_time_stop_exits_at_close_of_the_bar():
    res = run(FLAT, [1, 1, 1, 1, 1, 1], stop_k=None, time_stop=2)
    t = res.trades.iloc[0]
    assert t["reason"] == "time_stop" and t["exit_i"] == 3 and t["bars_held"] == 2
    assert t["exit_px"] == pytest.approx(1000 * (1 - HS))


def test_immediate_reentry_after_protective_exit():
    ohlc = [(1000, 1001, 999, 1000), (1000, 1002, 998, 1001), (1001, 1003, 990, 992),
            (992, 993, 991, 992), *FLAT]
    res = run(ohlc, [1, 1, 1, 0, 0, 0], stop_k=2.0)
    assert res.trades["reason"].tolist()[:2] == ["stop", "signal"]
    assert res.trades["entry_i"].tolist()[1] == 3             # 下一根开盘重入


def test_position_sizing_risk_fraction_and_leverage_cap():
    res = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0)
    assert res.trades.iloc[0]["units"] == pytest.approx(0.005 / 4.0)
    res2 = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0,
               size_dist=np.full(6, 0.001))                   # 0.005/0.001 = 5 倍名义
    assert res2.capped_entries == 1
    assert res2.trades.iloc[0]["units"] == pytest.approx(3.0 / 1000)   # 名义按 bar 价
    res3 = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0, size_dist=np.full(6, np.nan))
    assert res3.unsized_entries == 2 and len(res3.trades) == 0   # 每次尝试计一次
    full = run(FLAT, [1, 1, 0, 0, 0, 0], sizing="full", size_dist=np.full(6, np.nan),
               stop_k=2.0)
    assert full.trades.iloc[0]["units"] == pytest.approx(1.0 / 1000)   # 名义 = 资金


def test_end_of_data_forces_close_at_last_close():
    res = run(FLAT, [1, 1, 1, 1, 1, 1], stop_k=2.0)
    t = res.trades.iloc[0]
    assert t["reason"] == "end_of_data" and t["exit_i"] == 5
    assert t["exit_px"] == pytest.approx(1000 * (1 - HS))
    assert res.position[-1] == 0.0 and res.equity[-1] == pytest.approx(1 + t["pnl"])


def test_no_stop_or_take_profit_when_atr_is_unavailable():
    res = run([(1000, 1001, 999, 1000), (1000, 1002, 990, 991), *FLAT],
              [1, 1, 0, 0, 0, 0], stop_k=2.0, atr14=np.full(6, np.nan))
    assert res.trades.iloc[0]["reason"] == "signal"          # ATR 不可得 → 不设 SL/TP


def test_slippage_is_an_adverse_addon_per_leg():
    res = run(FLAT, [1, 1, 0, 0, 0, 0], stop_k=2.0, slippage_fraction=0.1)
    t = res.trades.iloc[0]
    assert t["entry_px"] == pytest.approx(1000 * (1 + HS + 0.1 * S))
    assert t["exit_px"] == pytest.approx(1000 * (1 - HS - 0.1 * S))
    assert res.spread_cost.sum() == pytest.approx(
        (S + 2 * 0.1 * S) * 1000 * UNITS)                     # 点差 + 滑点合计（拆分口径含滑点）


def test_reversal_closes_then_opens_in_the_same_open():
    res = run(FLAT, [1, -1, -1, 0, 0, 0], stop_k=2.0)
    assert res.trades["side"].tolist()[:2] == ["long", "short"]
    assert res.trades["exit_i"].iloc[0] == 2 and res.trades["entry_i"].iloc[1] == 2
    assert res.turnover[2] == pytest.approx(2 * 1000 * UNITS)  # 平 + 开


def _model(hour_values: dict) -> SpreadModel:
    per = {"XAUUSD": {h: SpreadStat(median=v, p90=v, p99=v, n=100, n_days=100)
                      for h, v in hour_values.items()}}
    return SpreadModel(per, {"XAUUSD": 1e-5}, mode="relative",
                        sampling="bar_open_m1")


def test_spread_table_uses_new_york_hour_with_max_fallback():
    hours = {h: (h + 1) * 1e-5 for h in range(24) if h != 17}
    model = _model(hours)
    bars = pd.DataFrame({"time": pd.to_datetime([
        "2023-06-01 20:00",   # 16:00 纽约（夏令时）
        "2023-06-01 21:00",   # 17:00 纽约：缺统计
        "2023-12-01 22:00",   # 17:00 纽约（冬令时）：缺统计
        "2023-12-01 03:00",   # 22:00 纽约（冬令时）
    ])})
    tab = spread_table(bars, model, "XAUUSD")
    assert tab.tolist() == pytest.approx([17e-5, 24e-5, 24e-5, 23e-5])
    assert spread_table(bars, model, "XAUUSD", stat="median").tolist() == pytest.approx(
        tab.tolist())
    with pytest.raises(ValueError):
        spread_table(bars, model, "XAUUSD", stat="p50")


def test_entry_mask_bans_rollover_window_and_missing_hour():
    model = _model({h: 1e-5 for h in range(24) if h != 17})
    policy = SessionPolicy()
    bars = pd.DataFrame({"time": pd.to_datetime([
        "2023-06-01 20:00",   # 16:00 纽约：允许
        "2023-06-01 20:54",   # 16:54 纽约：允许
        "2023-06-01 20:55",   # 16:55 纽约：禁入窗开始
        "2023-06-01 21:00",   # 17:00 纽约：禁入窗 + 缺统计小时
        "2023-06-01 21:59",   # 17:59 纽约：禁入窗内
        "2023-06-01 22:00",   # 18:00 纽约：禁入窗结束
        "2023-12-01 03:00",   # 22:00 纽约（冬令时）：窗外
        "2023-12-01 22:30",   # 17:30 纽约（冬令时 = 22:30 UTC）：禁入窗内
        "2023-12-01 23:00",   # 18:00 纽约（冬令时）：禁入窗结束
    ])})
    assert entry_mask(bars, "XAUUSD", policy, model).tolist() == [
        True, True, False, False, False, True, True, False, True]


class _Fixed(BaseStrategy):
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1", lookback_bars=1)
    exit_rules = ExitRules()

    def generate_signals(self, bars, params):
        return pd.Series(self._sig, index=bars.index, dtype="int64")


class _RelCosts:
    """与评估器同一相对点差 s（全小时），零滑点/佣金/隔夜费——只为对账。"""

    def spread_p90(self, symbol, hour_ny, *, price=None):
        return S * price

    def slippage(self, symbol, hour_ny, *, price=None):
        return 0.0

    def commission_per_lot(self, symbol):
        return 0.0

    def overnight_fee(self, symbol, side, from_ts, to_ts, *, price=None):
        return 0.0


def test_round_trip_spread_cost_matches_engine_a_on_flat_prices():
    """同价进出：本评估器（两腿各半）与现有 A 层引擎（一腿全幅）的来回点差成本逐位一致。"""
    sig = [1, 1, 0, 0, 0, 0]
    mine = run(FLAT, sig, sizing="full", size_dist=np.full(6, np.nan))
    strat = _Fixed()
    strat._sig = sig
    bars = pd.DataFrame(FLAT, columns=["open", "high", "low", "close"])
    bars.insert(0, "time", pd.date_range("2023-06-01 12:00", periods=6, freq="h"))
    lots = float(mine.trades.iloc[0]["units"])
    theirs = engine_a.run_backtest(strat, bars, _RelCosts(), symbol="XAUUSD", params={},
                                   contract_size=1.0, volume_lots=lots,
                                   initial_capital=1.0, timeframe="H1")
    t = theirs.trades.iloc[0]
    assert t["spread_cost"] == pytest.approx(mine.spread_cost.sum(), rel=1e-12)
    assert t["net"] == pytest.approx(mine.trades.iloc[0]["pnl"], rel=1e-12)
    assert t["spread_cost"] == pytest.approx(S * 1000 * lots)


def test_input_validation():
    with pytest.raises(ValueError):
        run(FLAT, [1] * 6, risk_frac=0.0)
    with pytest.raises(ValueError):
        run(FLAT, [1] * 6, max_leverage=0)
    with pytest.raises(ValueError):
        run(FLAT, [1] * 6, sizing="bogus")
    with pytest.raises(ValueError):
        run(FLAT, [1] * 6, slippage_fraction=-0.1)
    with pytest.raises(ValueError):
        run(FLAT, [1] * 6, spread_rel=np.full(5, S))        # 长度不符
    with pytest.raises(ValueError):
        evaluator._per_bar([1.0, 2.0], 6, np.nan)
    assert evaluator.EVALUATOR_VERSION == "B2E-1"
