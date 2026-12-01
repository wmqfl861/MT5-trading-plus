"""B2 迭代线：绩效指标（逐 bar 表口径）、日净夏普差（裁决三 E 的开发段标准）、
多重检验扣减（PSR / DSR 四口径、有效试次数）。"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.research.iterate import stats
from mt5quant.validation import stats as vstats


def _frame(seed, n=4000, drift=0.0, start="2020-01-01", freq="h") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, 0.001, n)
    eq = 1.0 + np.cumsum(r)
    times = pd.date_range(start, periods=n, freq=freq)
    return pd.DataFrame({"time": times.to_numpy(), "ret": r, "equity": eq,
                         "position": np.ones(n), "exposure": np.full(n, 0.5),
                         "turnover": np.where(np.arange(n) % 100 == 0, 1.0, 0.0),
                         "spread_cost": np.where(np.arange(n) % 100 == 0, 1e-4, 0.0),
                         "slippage_cost": np.zeros(n)})


def _trades(nets) -> pd.DataFrame:
    return pd.DataFrame({"side": ["long"] * len(nets), "net": np.asarray(nets, dtype="float64"),
                         "bars_held": [3] * len(nets)})


def test_performance_totals_and_yearly_split():
    f = _frame(1)
    p = stats.performance(f, trades=_trades([0.1, -0.05]))
    assert p["total_return"] == pytest.approx(f["ret"].sum())
    assert p["gross_return_before_cost"] == pytest.approx(f["ret"].sum() + f["spread_cost"].sum())
    assert p["spread_cost_total"] == pytest.approx(f["spread_cost"].sum())
    assert p["max_drawdown"] <= 0.0 and p["mean_exposure"] == 0.5
    assert p["sharpe"] == pytest.approx(stats.annualized_sharpe(f["ret"], p["bars_per_year"]))
    assert p["daily_sharpe"] == pytest.approx(stats.daily_sharpe(stats.daily_returns(f)))
    years = pd.to_datetime(pd.Series(f["time"])).dt.year
    assert set(p["yearly"]) == {str(y) for y in sorted(set(years))}
    assert sum(p["yearly"].values()) == pytest.approx(f["ret"].sum())
    assert p["trades"] == 2 and p["win_rate"] == 0.5 and p["avg_bars_held"] == 3.0
    assert p["expectancy_per_trade"] == pytest.approx(0.025)      # 账户货币 / 笔
    assert p["profit_factor"] == pytest.approx(2.0)
    assert p["turnover_annual"] > 0 and p["years"] > 0


def test_performance_without_trades():
    p = stats.performance(_frame(2))
    assert p["trades"] == 0 and p["win_rate"] is None and p["net_total"] == 0.0


def test_max_drawdown_counts_initial_equity_as_first_peak():
    f = _frame(3)
    f["ret"] = 0.0
    f.loc[:2, "ret"] = [-0.01, -0.01, 0.005]
    f["equity"] = 1.0 + np.cumsum(f["ret"].to_numpy())
    assert stats.performance(f)["max_drawdown"] == pytest.approx(-0.02)


def test_daily_returns_sum_bars_per_calendar_day():
    f = _frame(4, n=72, freq="h")
    d = stats.daily_returns(f)
    assert len(d) == 3 and d.index[0] == pd.Timestamp("2020-01-01")
    np.testing.assert_allclose(d.to_numpy(), f["ret"].to_numpy().reshape(3, 24).sum(axis=1))


def test_sharpe_difference_is_paired_on_a_common_calendar():
    a = _frame(10, drift=0.0002)
    b = _frame(11, drift=-0.0001)
    d = stats.sharpe_difference(a, b)
    assert d["days"] == len(stats.daily_returns(a))
    assert d["difference"] == pytest.approx(d["sharpe_a"] - d["sharpe_b"]) and d["positive"]
    assert stats.sharpe_difference(b, a)["positive"] is False
    assert stats.sharpe_difference(a, a)["difference"] == pytest.approx(0.0)
    short = _frame(12, n=1000)
    d2 = stats.sharpe_difference(a, short)                       # 日历不同：取并集，缺的日子按 0
    assert d2["days"] == len(stats.daily_returns(a).index.union(stats.daily_returns(short).index))


def test_annualized_sharpe_and_bars_per_year_edge_cases():
    assert stats.annualized_sharpe([0.0, 0.0, 0.0], 6000.0) is None
    assert stats.annualized_sharpe([0.1], 6000.0) is None
    assert stats.bars_per_year(pd.date_range("2020-01-01", periods=5, freq="h")) is None
    assert stats.bars_per_year(pd.date_range("2020-01-01", periods=4000, freq="h")) == \
        pytest.approx(3999 / (3999 / 24 / 365.25))


def test_multiple_testing_reports_four_variants():
    rng = np.random.default_rng(0)
    rets = {f"a{i}": rng.normal(0.00002, 0.001, 5000) for i in range(4)}
    mt = stats.multiple_testing(rets, n_trials=4)
    assert mt["n_trials"] == 4 and mt["n_oos_bars"] == 5000 and "expected_max_sharpe_v0" not in mt
    for name, row in mt["per_trial"].items():
        r = rets[name]
        assert row["psr0"] == pytest.approx(vstats.deflated_sharpe_probability(
            r, n_trials=1, trial_sharpes=None))
        v0 = 1.0 / 4999
        assert row["dsr_v0"] == pytest.approx(vstats.deflated_sharpe_probability(
            r, n_trials=4, trial_sharpes=stats._null_variance(v0)))
        emp = [vstats.sharpe_per_interval(v) for v in rets.values()]
        assert row["dsr_emp"] == pytest.approx(vstats.deflated_sharpe_probability(
            r, n_trials=4, trial_sharpes=emp))
        assert row["dsr_v0"] <= row["psr0"] and row["dsr_emp"] <= row["psr0"]   # 门槛抬高
    assert mt["expected_max_sharpe_emp"] == pytest.approx(
        vstats.expected_max_sharpe(4, float(np.var(emp, ddof=1))))


def test_multiple_testing_rejects_unequal_lengths():
    with pytest.raises(ValueError):
        stats.multiple_testing({"a": np.zeros(10), "b": np.zeros(9)}, n_trials=2)
    with pytest.raises(ValueError):
        stats.multiple_testing({}, n_trials=0)


def test_effective_trials_identical_vs_independent():
    rng = np.random.default_rng(1)
    base = rng.normal(0, 0.001, 3000)
    assert stats.effective_trials({"a": base, "b": base + 1e-9}) == pytest.approx(1.0, abs=1e-3)
    indep = {f"x{i}": rng.normal(0, 0.001, 3000) for i in range(5)}
    assert stats.effective_trials(indep) == pytest.approx(5.0, abs=0.5)
    assert stats.effective_trials({"flat": np.zeros(10)}) == 0.0
    assert stats.effective_trials({"a": base}) == 1.0


# ---------------------------------------------------------------- RS4 与两种收益口径（裁决五）

def _trades_with_costs(n=3) -> pd.DataFrame:
    return pd.DataFrame({"side": ["long"] * n, "net": [0.1, -0.05, 0.2][:n],
                         "bars_held": [3] * n, "commission": [0.0] * n, "swap": [0.0] * n,
                         "slippage_cost": [0.0] * n, "spread_cost": [0.02, 0.02, 0.03][:n]})


def test_cost_components_are_summed_from_trade_records():
    """评审 RS4：三个零分项要从成交记录加总出来（看得见的 0），不靠常量串。"""
    p = stats.performance(_frame(1), trades=_trades_with_costs())
    assert p["commission_total"] == 0.0 and p["swap_total"] == 0.0 and p["slippage_total"] == 0.0
    assert p["spread_total"] == pytest.approx(0.07)
    assert p["return_convention"] == "b2_fixed_lot(delta_equity / initial_capital)"
    no_trades = stats.performance(_frame(1))
    assert no_trades["commission_total"] == 0.0 and no_trades["swap_total"] == 0.0
    assert no_trades["slippage_total"] == 0.0 and no_trades["spread_total"] == 0.0
    paid = stats.performance(_frame(1), trades=_trades_with_costs().assign(commission=0.5, swap=-0.25))
    assert paid["commission_total"] == pytest.approx(1.5) and paid["swap_total"] == pytest.approx(-0.75)
    # 缺列按 0 计（手工构造的成交表）
    assert stats.cost_components(pd.DataFrame({"net": [1.0]})) == {
        "commission_total": 0.0, "swap_total": 0.0, "slippage_total": 0.0, "spread_total": 0.0}


def test_g3_summary_matches_the_formal_g3_formula():
    r = np.array([0.01, -0.02, 0.005, 0.0])
    g = stats.g3_summary(r, bpy=6000.0)
    assert g["total_return_g3"] == pytest.approx(np.prod(1 + r) - 1)
    assert g["sharpe_g3"] == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(6000.0))
    assert g["return_convention"].startswith("g3")
    assert stats.g3_summary(np.zeros(0), 6000.0) == {"total_return_g3": 0.0, "sharpe_g3": None,
                                                      "bars": 0}
    assert stats.g3_summary(np.zeros(10), 6000.0)["sharpe_g3"] is None      # std = 0
    # B2 口径与 G3 口径只在分母上不同：G3 序列首根相对初始资金，之后逐根 pct_change
    b2 = np.array([0.001, 0.002, -0.001])
    eq = np.concatenate(([1.0], 1.0 + np.cumsum(b2)))
    g3 = np.diff(eq) / eq[:-1]
    assert len(g3) == len(b2)
    assert stats.g3_summary(g3, 6000.0)["total_return_g3"] == pytest.approx(eq[-1] - 1.0, abs=1e-12)


def test_daily_returns_compounded_and_sharpe_difference_daily_argument():
    """裁决六 B8：G3 口径的比较栏用日复合（Π(1+r) − 1）；B2 口径的日求和在固定手数下是精确的。"""
    t = pd.date_range("2020-01-01", periods=48, freq="h")
    r = np.tile([0.01, -0.005, 0.002, 0.0], 12)
    frame = pd.DataFrame({"time": t.to_numpy(), "ret": r})
    summed = stats.daily_returns(frame)
    comp = stats.daily_returns_compounded(frame)
    assert len(summed) == len(comp) == 2
    day = r[:24]
    assert summed.iloc[0] == pytest.approx(day.sum()) and comp.iloc[0] == pytest.approx(np.prod(1 + day) - 1)
    assert comp.iloc[0] != pytest.approx(summed.iloc[0])
    rng = np.random.default_rng(5)
    long_frame = frame.assign(ret=rng.normal(0.0005, 0.002, len(frame)))          # 2 天：逐日不同
    ctrl = long_frame.assign(ret=rng.normal(0.0, 0.002, len(long_frame)))
    frame = long_frame
    a = stats.sharpe_difference(frame, ctrl)
    b = stats.sharpe_difference(frame, ctrl, daily=stats.daily_returns_compounded)
    assert a["difference"] == pytest.approx(stats.daily_sharpe(stats.daily_returns(frame))
                                            - stats.daily_sharpe(stats.daily_returns(ctrl)))
    assert b["difference"] == pytest.approx(
        stats.daily_sharpe(stats.daily_returns_compounded(frame))
        - stats.daily_sharpe(stats.daily_returns_compounded(ctrl)))
    assert a["difference"] != b["difference"]


def test_cost_components_prefix_for_trades_open_in_test():
    tr = _trades_with_costs().assign(spread_cost=[0.02, 0.02, 0.03])
    open_ = stats.cost_components(tr.iloc[:1], prefix="open_")
    assert open_ == {"open_commission_total": 0.0, "open_swap_total": 0.0,
                     "open_slippage_total": 0.0, "open_spread_total": 0.02}
    assert stats.performance(_frame(1), trades=tr)["spread_total"] == pytest.approx(0.07)
