"""B2 迭代线：评估器 = A 层引擎 + 只算点差的成本装配（裁决三 C；评审 R2、R5）。

手算口径：bar 价即 Bid；相对点差 s(h) = (纽约小时 h + 1) × 1e-5，纽约 17 点缺桶
（回退 = 全天最大 p90）；多头 Ask 入（+s(h)×价）、Bid 出；空头 Bid 入、Ask 出
（+s(h)×价）；隔夜费 0、佣金 0、额外滑点 0。0.01 手、合约大小 100、初始资金 10,000。

评审点名的四类回归（M05、M08、M09、M11）：收盘估值按引擎（空头按 Ask）、止损止盈
价位取**信号 bar** 的 ATR14、定仓距离取**信号 bar** 的 ATR14（M11 在 walkforward 的
测试文件里）。另按 R2：与引擎 A 直接调用逐笔一致；止盈门槛与引擎相同（多头要求
Bid high ≥ 入场 Ask + k·ATR，比"中间价各半"的口径高一个点差）。
"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.backtest import engine_a
from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate.evaluator import (
    COST_BASIS,
    EVALUATOR_VERSION,
    bar_frame,
    build_costs,
    cost_version,
    entry_policy,
    fixed_signals,
    make_spec,
    run,
    scaled,
)
from mt5quant.sizing import RiskSizing
from mt5quant.strategies.base import ExitRules
from mt5data.sessions import SessionPolicy

SYM = "XAUUSD"
CS = 100.0
LOTS = 0.01
CAP = 10_000.0


def s_of(hour_ny: int) -> float:
    return (hour_ny + 1) * 1e-5 if hour_ny != 17 else 24e-5


@pytest.fixture(scope="module")
def model() -> SpreadModel:
    return SpreadModel(
        {"XAUUSD": {h: SpreadStat(median=s_of(h) * 0.8, p90=s_of(h), p99=s_of(h) * 1.4,
                                  n=1000, n_days=210) for h in range(24) if h != 17}},
        {"XAUUSD": 1e-5}, mode="relative", sampling="bar_open_m1")


def costs_for(model, **kw):
    return build_costs(model, SYM, **kw)


def spec_for(model, *, exit_rules=None, sizing=None, policy_min_days=20):
    policy = entry_policy(SessionPolicy(min_days_per_hour=policy_min_days), SYM, model)
    return make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=LOTS,
                     initial_capital=CAP, session_policy=policy)


def hourly(start: str, n: int) -> list:
    return list(pd.date_range(start, periods=n, freq="h"))


def flat_bars(times, price=1000.0, rng=2.0) -> list:
    return [(t, price, price + rng / 2, price - rng / 2, price) for t in times]


def bars_from(rows) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close"])
    frame["time"] = pd.to_datetime(frame["time"])
    return frame


def ny_hour(ts) -> int:
    return pd.Timestamp(ts).tz_localize("UTC").tz_convert("America/New_York").hour


# 2023-06-01 14:00 UTC = 纽约 10:00（夏令时）：bar0..bar4 → 纽约 10、11、12、13、14
T5 = hourly("2023-06-01 14:00", 5)


# ---------------------------------------------------------------- 成本装配

def test_costs_are_spread_only(model):
    c = costs_for(model)
    assert c.commission_per_lot(SYM) == 0.0
    assert c.overnight_fee(SYM, "long", pd.Timestamp("2023-06-01"), pd.Timestamp("2023-06-05"),
                           price=1000.0) == 0.0
    assert c.slippage(SYM, 11, price=1000.0) == 0.0
    assert c.spread_p90(SYM, 11, price=1000.0) == pytest.approx(s_of(11) * 1000.0)
    assert c.stop_overshoot(SYM, 11, price=1000.0) == 0.0
    assert "swap=0" in COST_BASIS and EVALUATOR_VERSION.startswith("engine-a:")
    assert "spread_sha=abcdef" in cost_version("abcdef0123", spread_scale=1.5, slippage_fraction=0.1)


def test_pressure_scales_only_spread_and_slippage_is_a_sensitivity(model):
    base = costs_for(model)
    for factor in (1.5, 2.0):
        sc = scaled(base, factor)
        assert sc.spread_p90(SYM, 11, price=1000.0) == pytest.approx(s_of(11) * 1000.0 * factor)
        assert sc.commission_per_lot(SYM) == 0.0
        assert sc.slippage(SYM, 11, price=1000.0) == 0.0
        assert sc.overnight_fee(SYM, "short", pd.Timestamp("2023-06-01"),
                                pd.Timestamp("2023-06-02"), price=1000.0) == 0.0
    sens = costs_for(model, slippage_fraction=0.1)
    assert sens.slippage(SYM, 11, price=1000.0) == pytest.approx(0.1 * s_of(11) * 1000.0)
    with pytest.raises(ValueError):
        costs_for(model, slippage_fraction=-0.1)
    with pytest.raises(ValueError):
        scaled(base, 0.0)


# ---------------------------------------------------------------- 来回的手算（不同小时）

def test_long_round_trip_full_p90_on_ask_entry_leg(model):
    rows = [(T5[0], 1000, 1001, 999, 1000), (T5[1], 1000, 1001, 999, 1000),
            (T5[2], 1001, 1002, 1000, 1001), (T5[3], 1004, 1005, 1003, 1004),
            (T5[4], 1005, 1006, 1004, 1005)]
    bars = bars_from(rows)
    res = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals([1, 1, 1, 0, 0], ExitRules()))
    assert len(res.trades) == 1
    t = res.trades.iloc[0]
    assert t["side"] == "long" and t["exit_reason"] == "signal"
    assert t["entry_price"] == pytest.approx(1000.0 * (1 + s_of(11)))      # 纽约 11 点的 p90
    assert t["exit_price"] == pytest.approx(1005.0)                        # Bid 出：不加点差
    assert t["spread_cost"] == pytest.approx(s_of(11) * 1000.0 * LOTS * CS)
    assert t["slippage_cost"] == 0.0 and t["commission"] == 0.0 and t["swap"] == 0.0
    assert t["net"] == pytest.approx((1005.0 - 1000.0 * (1 + s_of(11))) * LOTS * CS)


def test_short_round_trip_full_p90_on_ask_exit_leg(model):
    rows = [(T5[0], 1000, 1001, 999, 1000), (T5[1], 1000, 1001, 999, 1000),
            (T5[2], 999, 1000, 998, 999), (T5[3], 996, 997, 995, 996),
            (T5[4], 995, 996, 994, 995)]
    bars = bars_from(rows)
    res = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals([-1, -1, -1, 0, 0], ExitRules()))
    t = res.trades.iloc[0]
    assert t["side"] == "short"
    assert t["entry_price"] == pytest.approx(1000.0)                       # Bid 入：不加点差
    assert t["exit_price"] == pytest.approx(995.0 * (1 + s_of(14)))        # 纽约 14 点的 p90
    assert t["spread_cost"] == pytest.approx(s_of(14) * 995.0 * LOTS * CS)
    assert t["net"] == pytest.approx((995.0 * (1 + s_of(14)) - 1000.0) * -1 * LOTS * CS)


# ---------------------------------------------------------------- RS5 / 裁决五：薄桶在成交路径上

@pytest.fixture(scope="module")
def thin_model() -> SpreadModel:
    """纽约 14 点是薄桶（只覆盖 5 天、自己的 p90 很小）；其余同 model。"""
    table = {h: SpreadStat(median=s_of(h) * 0.8, p90=s_of(h), p99=s_of(h) * 1.4, n=1000, n_days=210)
             for h in range(24) if h != 17}
    table[14] = SpreadStat(median=1e-8, p90=1e-7, p99=2e-7, n=275, n_days=5)
    return SpreadModel({"XAUUSD": table}, {"XAUUSD": 1e-5}, mode="relative",
                       sampling="bar_open_m1")


SHORT_ROWS = [(T5[0], 1000, 1001, 999, 1000), (T5[1], 1000, 1001, 999, 1000),
              (T5[2], 999, 1000, 998, 999), (T5[3], 996, 997, 995, 996),
              (T5[4], 995, 996, 994, 995)]


def test_thin_hour_exit_is_charged_max_valid_p90_on_the_fill_path(thin_model):
    """空头在薄桶小时（纽约 14 点）出场：成交记的成本是有效小时的最大 p90，不是薄桶自己的。"""
    assert ny_hour(T5[4]) == 14
    bars = bars_from(SHORT_ROWS)
    costs = build_costs(thin_model, SYM)
    spec = make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=LOTS,
                     initial_capital=CAP, session_policy=entry_policy(SessionPolicy(), SYM, costs.spread))
    for factor in (1.0, 1.5, 2.0):
        cv = costs if factor == 1.0 else scaled(costs, factor)
        res = run(spec, bars, cv, strategy=fixed_signals([-1, -1, -1, 0, 0], ExitRules()))
        t = res.trades.iloc[0]
        assert t["exit_price"] == pytest.approx(995.0 * (1 + 24e-5 * factor))    # 最大有效 p90
        assert t["spread_cost"] == pytest.approx(24e-5 * factor * 995.0 * LOTS * CS)
        assert t["spread_cost"] != pytest.approx(1e-7 * 995.0 * LOTS * CS)
    # 对照：把原始模型直接装配后交给引擎 A（引擎既有的口径）会按薄桶自己的 p90 记——
    # B2 的 build_costs 先去薄桶，堵住了这条路
    from mt5quant.costs import CommissionModel, Costs, SlippageModel
    from mt5quant.costs.swap import SwapModel, SwapRule
    naive = Costs(spread=thin_model, slippage_model=SlippageModel(thin_model, spread_fraction=0.0, fixed_price=0.0),
                  commission=CommissionModel(default_per_lot=0.0),
                  swap=SwapModel({SYM: SwapRule(long_per_day=0.0, short_per_day=0.0)}), overshoot_model=None)
    raw = run(spec, bars, naive, strategy=fixed_signals([-1, -1, -1, 0, 0], ExitRules()))
    assert raw.trades.iloc[0]["spread_cost"] == pytest.approx(1e-7 * 995.0 * LOTS * CS)


def test_thin_hour_entry_is_forbidden(thin_model):
    """薄桶小时（纽约 14 点）不开仓：禁入那一根的入场被挡，信号仍在时顺延到下一根可入场 bar。"""
    times = hourly("2023-06-01 17:00", 6)                      # 纽约 13、14、15、16、17(缺)、18
    assert [ny_hour(t) for t in times[:3]] == [13, 14, 15]
    bars = bars_from([(t, 1000, 1001, 999, 1000) for t in times])
    costs = build_costs(thin_model, SYM)
    policy = entry_policy(SessionPolicy(), SYM, costs.spread)
    assert set(policy.forbidden_hours_ny[SYM]) >= {14, 17}
    spec = make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=LOTS,
                     initial_capital=CAP, session_policy=policy)
    res = run(spec, bars, costs, strategy=fixed_signals(np.array([1, 0, 0, 0, 0, 0]), ExitRules()))
    assert len(res.trades) == 0                                 # 14 点薄桶禁入；之后信号已撤
    res2 = run(spec, bars, costs, strategy=fixed_signals(np.array([1, 1, 0, 0, 0, 0]), ExitRules()))
    assert len(res2.trades) == 1 and ny_hour(res2.trades.iloc[0]["entry_time"]) == 15


def test_pipeline_equals_direct_engine_a_call(model):
    rng = np.random.default_rng(3)
    times = hourly("2023-06-01 00:00", 1500)
    times = [t for t in times if ny_hour(t) != 17]
    ret = rng.normal(0, 0.001, len(times))
    close = 1000 * np.exp(np.cumsum(ret))
    open_ = np.concatenate(([close[0]], close[:-1]))
    bars = bars_from(list(zip(times, open_, np.maximum(open_, close) * 1.0005,
                              np.minimum(open_, close) * 0.9995, close)))
    values = np.where(rng.random(len(bars)) < 0.01, rng.choice([-1, 1], len(bars)), 0)
    rules = ExitRules(stop_loss_atr=2.0, take_profit_atr=3.0, time_stop_bars=48)
    costs = costs_for(model)
    spec = spec_for(model, exit_rules=rules)
    mine = run(spec, bars, costs, strategy=fixed_signals(values, rules))
    theirs = engine_a.run_backtest(fixed_signals(values, rules), bars, costs, symbol=SYM, params={},
                                   contract_size=CS, volume_lots=LOTS, initial_capital=CAP,
                                   timeframe="H1", session_policy=spec.session_policy)
    assert len(mine.trades) > 10
    pd.testing.assert_frame_equal(mine.trades, theirs.trades)
    np.testing.assert_array_equal(mine.equity.to_numpy(), theirs.equity.to_numpy())
    # 一行里只允许一种成交语义：引擎版本就是 A 层的版本
    assert mine.equity.iloc[-1] == theirs.equity.iloc[-1]


# ---------------------------------------------------------------- R2：止盈门槛与引擎相同

def test_take_profit_threshold_is_the_engine_a_one(model):
    prefix = flat_bars(hourly("2023-06-01 04:00", 21))            # 纽约 0 点起 21 根，ATR14 = 2.0
    t_entry = prefix[-1][0] + pd.Timedelta(hours=1)
    times = [r[0] for r in prefix] + [t_entry + pd.Timedelta(hours=i) for i in range(4)]
    assert ny_hour(times[21]) == ny_hour(prefix[-1][0]) + 1
    s_entry = s_of(ny_hour(times[21]))
    entry = 1000.0 * (1 + s_entry)
    tp_long = entry + 3.0 * 2.0
    mid_level = 1000.0 + 6.0                    # "中间价各半"口径下的止盈门槛（低一个点差）
    assert mid_level < tp_long
    rows = list(prefix) + [
        (times[21], 1000, 1001, 999, 1000),                        # 入场 bar
        (times[22], 1005, mid_level + 0.004, 1004, 1005),          # 过了旧门槛、没过引擎的门槛
        (times[23], 1005, tp_long + 0.01, 1004, 1005),             # 过了引擎的门槛
        (times[24], 1005, 1006, 1004, 1005)]
    bars = bars_from(rows)
    rules = ExitRules(take_profit_atr=3.0)
    values = np.zeros(len(bars), dtype="int64")
    values[20:25] = 1
    res = run(spec_for(model, exit_rules=rules), bars, costs_for(model), strategy=fixed_signals(values, rules))
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "take_profit" and t["bars_held"] == 2     # 第 2 根才触发，不是第 1 根
    assert t["exit_time"] == times[23]
    assert t["exit_price"] == pytest.approx(tp_long)
    assert engine_a.atr_series(bars).iloc[20] == pytest.approx(2.0)
    # 空头：价位 = 入场 Bid − 3·ATR；触发看 Ask = low + s·low。low 恰等于价位不够
    tp_short = 1000.0 - 6.0
    rows = list(prefix) + [
        (times[21], 1000, 1001, 999, 1000),
        (times[22], 995, 996, tp_short, 995),                       # low = 价位：Ask 仍高于价位
        (times[23], 994, 995, tp_short - 0.5, 994),                 # Ask 低于价位 → 触发
        (times[24], 994, 995, 993, 994)]
    bars = bars_from(rows)
    values = np.zeros(len(bars), dtype="int64")
    values[20:25] = -1
    res = run(spec_for(model, exit_rules=rules), bars, costs_for(model), strategy=fixed_signals(values, rules))
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "take_profit" and t["bars_held"] == 2
    assert t["exit_time"] == times[23]
    assert t["exit_price"] == pytest.approx(tp_short, abs=0.01)


# ---------------------------------------------------------------- S3：收盘腿用该 bar 的小时

def test_close_price_exit_uses_the_bar_hour_not_the_next_hour(model):
    # 纽约 12、13、14、15、16 点的五根；在纽约 13 点那根入场，持有 3 根后在纽约 16 点那根收盘出
    times = hourly("2023-06-01 16:00", 5)
    assert [ny_hour(t) for t in times] == [12, 13, 14, 15, 16]
    rows = [(times[0], 1000, 1001, 999, 1000), (times[1], 1000, 1001, 999, 1000),
            (times[2], 999, 1000, 998, 999), (times[3], 998, 999, 997, 998),
            (times[4], 997, 998, 996, 997)]
    bars = bars_from(rows)
    rules = ExitRules(time_stop_bars=3)
    res = run(spec_for(model, exit_rules=rules), bars, costs_for(model),
              strategy=fixed_signals([-1] * 5, rules))
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "time_stop" and t["exit_time"] == times[4]
    assert t["exit_price"] == pytest.approx(997.0 * (1 + s_of(16)))   # 16 点的 p90
    assert t["exit_price"] != pytest.approx(997.0 * (1 + s_of(17)))   # 不是收盘时刻（17 点，缺桶回退）
    assert t["exit_price"] != pytest.approx(997.0 * (1 + s_of(15)))


# ---------------------------------------------------------------- R5：M05 收盘估值

def test_mark_to_market_follows_engine_a(model):
    rows = [(T5[0], 1000, 1001, 999, 1000), (T5[1], 1000, 1001, 999, 1000),
            (T5[2], 1003, 1004, 1002, 1003), (T5[3], 1003, 1004, 1002, 1003),
            (T5[4], 1003, 1004, 1002, 1003)]
    bars = bars_from(rows)
    long = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals([1, 1, 1, 1, 1], ExitRules()))
    short = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals([-1] * 5, ExitRules()))
    entry_long = 1000.0 * (1 + s_of(11))
    assert long.equity.iloc[2] == pytest.approx(CAP + (1003.0 - entry_long) * LOTS * CS)
    assert short.equity.iloc[2] == pytest.approx(
        CAP + (1003.0 * (1 + s_of(12)) - 1000.0) * -1 * LOTS * CS)   # 空头按收盘 Ask（全额点差）
    frame = bar_frame(short)
    assert frame["position"].iloc[2] == pytest.approx(-LOTS)
    assert frame["equity"].iloc[2] == pytest.approx(short.equity.iloc[2] / CAP)


# ---------------------------------------------------------------- R5：M08 / M09 信号 bar 的 ATR

def _atr_regime_bars():
    """前 31 根振幅 2（ATR14 = 2.0）；第 31 根（成交 bar）真实波幅 6 → 之后 ATR 变大，
    但最高/最低都不碰 SL（入场 − 4）和 TP（入场 + 6）。"""
    prefix = flat_bars(hourly("2023-06-01 00:00", 31))
    t = [r[0] for r in prefix]
    extra = [t[-1] + pd.Timedelta(hours=i) for i in range(1, 5)]
    rows = list(prefix) + [
        (extra[0], 1000, 1005.5, 999.5, 1005),                       # 成交 bar：TR = 6 → ATR 变大
        (extra[1], 1005, 1005.5, 1004.5, 1005),
        (extra[2], 1005, 1005.5, 1004.5, 1005),
        (extra[3], 1005, 1005.5, 1004.5, 1005)]
    return bars_from(rows), prefix, extra


def test_stop_level_uses_signal_bar_atr(model):
    bars, _prefix, extra = _atr_regime_bars()
    atr = engine_a.atr_series(bars)
    assert atr.iloc[30] == pytest.approx(2.0) and 2.2 < atr.iloc[31] < 2.4   # 信号 bar 与成交 bar 的 ATR 不同
    s_entry = s_of(ny_hour(extra[0]))
    entry = 1000.0 * (1 + s_entry)
    sl = entry - 2.0 * 2.0                                               # 用信号 bar：ATR = 2
    sl_if_fill_bar = entry - 2.0 * atr.iloc[31]                         # 若错用成交 bar 的 ATR
    bars.loc[32, "low"] = sl - 0.3                                      # 穿过信号 bar 的价位、没到错用的价位
    assert sl_if_fill_bar < bars.loc[32, "low"] < sl
    bars.loc[33, "low"] = sl_if_fill_bar - 0.3                          # 两个价位都穿过
    bars.loc[32, "open"] = bars.loc[32, "close"] = 1005.0
    bars.loc[33, "open"] = bars.loc[33, "close"] = 1005.0
    rules = ExitRules(stop_loss_atr=2.0, take_profit_atr=3.0)
    values = np.zeros(len(bars), dtype="int64")
    values[30:35] = 1
    res = run(spec_for(model, exit_rules=rules), bars, costs_for(model),
              strategy=fixed_signals(values, rules))
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "stop" and t["exit_time"] == extra[1]    # 第 32 根就止损
    assert t["exit_price"] == pytest.approx(sl)                          # 不是 entry − 2×ATR(成交 bar)


def test_sizing_distance_uses_signal_bar_atr(model):
    bars, _prefix, extra = _atr_regime_bars()
    s_entry = s_of(ny_hour(extra[0]))
    sl = 1000.0 * (1 + s_entry) - 4.0
    bars.loc[32, "low"] = sl - 0.5
    bars.loc[32, "open"] = bars.loc[32, "close"] = 1005.0
    rules = ExitRules(stop_loss_atr=2.0, take_profit_atr=3.0)
    values = np.zeros(len(bars), dtype="int64")
    values[30:35] = 1
    policy = entry_policy(SessionPolicy(), SYM, model)
    spec = make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=None,
                     initial_capital=CAP, session_policy=policy,
                     sizing=RiskSizing(risk_fraction=0.01, basis="initial", fallback_stop_atr=1.0),
                     vol_min=0.01, vol_step=0.01, vol_max=100.0)
    res = run(spec, bars, costs_for(model), strategy=fixed_signals(values, rules))
    t = res.trades.iloc[0]
    # 风险额 100 ÷（止损 2 × 信号 bar ATR 2.0 = 4 价格单位 × 合约 100 = 400 / 手）= 0.25 手
    assert t["volume_lots"] == pytest.approx(0.25)
    atr_fill = float(engine_a.atr_series(bars).iloc[31])
    wrong = np.floor(100.0 / (2.0 * atr_fill * CS) / 0.01) * 0.01      # 若错用成交 bar 的 ATR
    assert t["volume_lots"] != pytest.approx(wrong)


# ---------------------------------------------------------------- 禁入与缺桶

def test_entry_policy_bans_missing_bucket_and_uses_policy_min_days():
    hours = {h: SpreadStat(1e-5, 2e-5, 3e-5, 100, (5 if h == 3 else 210)) for h in range(24) if h != 17}
    m = SpreadModel({"XAUUSD": hours}, {"XAUUSD": 1e-5}, mode="relative", sampling="bar_open_m1")
    strict = entry_policy(SessionPolicy(min_days_per_hour=20), SYM, m)
    lenient = entry_policy(SessionPolicy(min_days_per_hour=5), SYM, m)
    bars = pd.DataFrame({"time": pd.to_datetime([
        "2023-06-01 06:00",      # 纽约 2 点：允许
        "2023-06-01 07:00",      # 纽约 3 点：只覆盖 5 天 → 20 天口径禁入，5 天口径允许
        "2023-06-01 20:55",      # 纽约 16:55：换日禁入窗
        "2023-06-01 21:00",      # 纽约 17 点：禁入窗 + 缺桶
        "2023-06-01 22:00",      # 纽约 18 点：允许
    ])})
    times = list(bars["time"])
    assert [strict.entry_allowed(SYM, t.to_pydatetime()) for t in times] == [True, False, False, False, True]
    assert [lenient.entry_allowed(SYM, t.to_pydatetime()) for t in times] == [True, True, False, False, True]
    assert entry_policy(SessionPolicy(missing_hour_policy="forbid"), SYM, m).forbidden_hours_ny[SYM] == frozenset({3, 17})


def test_missing_bucket_hour_never_opens_and_exits_fall_back_to_max_p90(model):
    # 纽约 16 点那根的收盘信号 → 17 点那根开盘本该入场：缺桶 + 禁入窗 → 不开；顺延到下一根允许的开盘
    times = hourly("2023-06-01 19:00", 5)                             # 纽约 15、16、17、18、19
    rows = flat_bars(times)
    bars = bars_from(rows)
    values = np.array([0, 1, 1, 1, 0], dtype="int64")
    res = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals(values, ExitRules()))
    t = res.trades.iloc[0]
    assert t["entry_time"] == times[3]                                # 顺延到纽约 18 点
    assert t["entry_price"] == pytest.approx(1000.0 * (1 + s_of(18)))


# ---------------------------------------------------------------- 逐 bar 表

def test_bar_frame_attributes_legs(model):
    rows = [(T5[0], 1000, 1001, 999, 1000), (T5[1], 1000, 1001, 999, 1000),
            (T5[2], 1001, 1002, 1000, 1001), (T5[3], 1004, 1005, 1003, 1004),
            (T5[4], 1005, 1006, 1004, 1005)]
    bars = bars_from(rows)
    long = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals([1, 1, 1, 0, 0], ExitRules()))
    short = run(spec_for(model), bars, costs_for(model), strategy=fixed_signals([-1, -1, -1, 0, 0], ExitRules()))
    fl, fs = bar_frame(long), bar_frame(short)
    assert fl["position"].tolist() == [0, LOTS, LOTS, LOTS, 0]
    assert fs["position"].tolist() == [0, -LOTS, -LOTS, -LOTS, 0]
    assert fl["spread_cost"].iloc[1] == pytest.approx(s_of(11) * 1000.0 * LOTS * CS / CAP)
    assert fl["spread_cost"].sum() == pytest.approx(fl["spread_cost"].iloc[1])   # 多头：点差在入场腿
    assert fs["spread_cost"].iloc[4] == pytest.approx(s_of(14) * 1005.0 * LOTS * CS / CAP)
    assert fs["spread_cost"].iloc[1] == 0.0                                    # 空头：点差在出场腿
    assert fl["turnover"].iloc[1] == pytest.approx(1000.0 * (1 + s_of(11)) * LOTS * CS / CAP)
    assert fl["turnover"].iloc[4] == pytest.approx(1005.0 * LOTS * CS / CAP)
    assert fl["exposure"].iloc[2] == pytest.approx(1001.0 * LOTS * CS / CAP)
    assert fl["ret"].sum() == pytest.approx(long.equity.iloc[-1] / CAP - 1.0)
    assert list(fl["time"][:2]) == [np.datetime64(T5[0]), np.datetime64(T5[1])]
