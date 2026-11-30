"""B2 迭代线：绩效指标与多重检验扣减（PSR/DSR 三口径、有效试次数）。"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.research.iterate import evaluator, stats
from mt5quant.validation import stats as vstats


def _res(seed, n=4000, drift=0.0):
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, 0.001, n)
    eq = 1.0 + np.cumsum(r)
    return evaluator.SimResult(
        time=pd.date_range("2020-01-01", periods=n, freq="h").to_numpy(), equity=eq,
        ret=r, spread_cost=np.full(n, 1e-5), turnover=np.full(n, 2e-3),
        position=np.ones(n), exposure=np.ones(n),
        trades=pd.DataFrame({"pnl": [0.1, -0.05], "bars_held": [3, 5]}),
        blocked_entries=0, unsized_entries=0, capped_entries=0)


def test_performance_totals_and_yearly_split():
    res = _res(1)
    p = stats.performance(res, bpy=6000.0)
    assert p["total_return"] == pytest.approx(res.ret.sum())
    assert p["gross_return_before_cost"] == pytest.approx(
        res.ret.sum() + res.spread_cost.sum())
    assert p["spread_cost_total"] == pytest.approx(4000e-5)
    assert p["max_drawdown"] <= 0.0
    assert p["trades"] == 2 and p["win_rate"] == 0.5 and p["avg_bars_held"] == 4.0
    assert p["sharpe"] == pytest.approx(stats.annualized_sharpe(res.ret, 6000.0))
    years = pd.to_datetime(pd.Series(res.time)).dt.year
    assert sum(p["yearly"].values()) == pytest.approx(res.ret.sum())
    assert set(p["yearly"]) == {str(y) for y in sorted(set(years))}
    assert p["mean_exposure"] == 1.0 and p["turnover_annual"] > 0
    assert p["capped_entries"] == 0 and p["capped_share"] == 0.0


def test_max_drawdown_counts_initial_equity_as_first_peak():
    res = _res(2)
    res.ret[:] = 0.0
    res.ret[:3] = [-0.01, -0.01, 0.005]
    res.equity = 1.0 + np.cumsum(res.ret)
    p = stats.performance(res, bpy=6000.0)
    assert p["max_drawdown"] == pytest.approx(-0.02)


def test_annualized_sharpe_edge_cases():
    assert stats.annualized_sharpe([0.0, 0.0, 0.0], 6000.0) is None
    assert stats.annualized_sharpe([0.1], 6000.0) is None
    assert stats.bars_per_year(pd.date_range("2020-01-01", periods=5, freq="h")) is None
    assert stats.bars_per_year(pd.date_range("2020-01-01", periods=4000, freq="h")) == \
        pytest.approx(3999 / (3999 / 24 / 365.25))


def test_multiple_testing_reports_three_variants():
    rng = np.random.default_rng(0)
    rets = {f"a{i}": rng.normal(0.00002, 0.001, 5000) for i in range(4)}
    mt = stats.multiple_testing(rets, n_trials=4)
    assert mt["n_trials"] == 4 and mt["n_oos_bars"] == 5000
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
        assert row["sharpe_per_bar"] == pytest.approx(vstats.sharpe_per_interval(r))
        assert row["dsr_v0"] <= row["psr0"] and row["dsr_emp"] <= row["psr0"]  # 门槛抬高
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
