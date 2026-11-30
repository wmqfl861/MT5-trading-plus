"""B2 迭代线：年度滚动评估与选择规则——窗口边界、选择只看训练窗、静态映射固定、
OOS 从首个测试窗起点空仓起步、稳定规则的两道过滤。"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.research.iterate import features, library, regime, walkforward
from mt5quant.research.iterate.runner import CostSetup
from mt5quant.research.iterate.walkforward import (
    _select,
    plan_yearly_windows,
    walk_forward,
)
from tests.test_iterate_features import perturb_after, synthetic_bars


def test_plan_yearly_windows_boundaries():
    times = pd.date_range("2014-01-14", "2023-10-23 23:00", freq="h")
    w = plan_yearly_windows(times, train_years=3)
    assert [x["year"] for x in w] == list(range(2017, 2024))
    assert w[0]["train_start"] == pd.Timestamp("2014-01-01")
    assert w[0]["test_start"] == pd.Timestamp("2017-01-01")
    t = pd.Series(times)
    for x in w:
        assert x["train_start"] < x["test_start"] < x["test_end"]
        assert t.iloc[x["t0"]] >= x["train_start"]
        assert t.iloc[x["t1"]] >= x["test_start"]
        assert t.iloc[x["t2"] - 1] < x["test_end"]
        if x["t2"] < len(t):
            assert t.iloc[x["t2"]] >= x["test_end"]
    assert w[-1]["test_end"] == t.iloc[-1] + pd.Timedelta(hours=1)   # 末窗截短
    # 首根晚于当年 1 月 → 首个测试年再推一年
    late = pd.date_range("2014-03-01", "2018-06-01", freq="h")
    assert [x["year"] for x in plan_yearly_windows(late, train_years=3)] == [2018]
    with pytest.raises(ValueError):
        plan_yearly_windows(times, train_years=0)


def test_select_rules():
    cands = [{"key": "a", "score": 0.9, "pos_years": 3, "n_trades": 40},
             {"key": "b", "score": 1.5, "pos_years": 1, "n_trades": 5},
             {"key": "c", "score": None, "pos_years": 0, "n_trades": 0},
             {"key": "d", "score": -0.2, "pos_years": 0, "n_trades": 60}]
    assert _select("best_sharpe", "range", cands, None, min_trades=20,
                   min_pos_years=2) == ("b", "best_of_3")
    assert _select("stable_sharpe", "range", cands, None, min_trades=20,
                   min_pos_years=2) == ("a", "best_of_1")     # b、d 都不过滤
    only_bad = [cands[3], cands[2]]
    assert _select("best_sharpe", "range", only_bad, None, min_trades=20,
                   min_pos_years=2) == (None, "best_nonpositive")
    assert _select("stable_sharpe", "range", [cands[1]], None, min_trades=20,
                   min_pos_years=2) == (None, "no_scored_candidate")
    assert _select("static_map", "high_vol", cands, {"high_vol": None},
                   min_trades=20, min_pos_years=2) == (None, "static")
    assert _select("static_map", "range", cands, {"range": "d"},
                   min_trades=20, min_pos_years=2) == ("d", "static")
    with pytest.raises(ValueError):
        _select("bogus", "range", cands, None, min_trades=20, min_pos_years=2)


@pytest.fixture(scope="module")
def world():
    bars = synthetic_bars(n=30000, seed=5)       # 约 4.8 年：测试窗 2017、2018
    feats = features.compute_features(bars)
    n = len(bars)
    cost = CostSetup(np.full(n, 5e-5), np.full(n, 4.2e-5), np.ones(n, bool),
                     feats["atr14"].to_numpy(), 0.005, 3.0)
    cfgs = [c for c in library.SELECTABLE if c.key in (
        "ma_cross(fast=10,slow=30)", "donchian(entry_days=20,exit_days=10)",
        "bb_mr(k=2.0,n=20)")]
    series = {c.key: (c, library.build_series(c, bars)) for c in cfgs}
    return bars, feats, cost, series


def _wf(world, rule, **kw):
    bars, feats, cost, series = world
    model = regime.MaSlopeRegime()
    return walk_forward(bars, feats, model, series, cost, rule=rule,
                        static_map=walkforward.STATIC_MAP_KEYS, **kw), model


def test_selection_for_first_window_does_not_depend_on_test_data(world):
    bars = world[0]
    base, model = _wf(world, "best_sharpe")
    first = base["windows"][0]
    t1 = plan_yearly_windows(bars["time"])[0]["t1"]
    # 把首个测试窗起点之后的行情整段换掉：训练窗一根 bar 都没动
    changed_bars = perturb_after(bars, t1 - 1, seed=99)
    changed_feats = features.compute_features(changed_bars)
    changed_series = {k: (c, library.build_series(c, changed_bars))
                      for k, (c, _) in world[3].items()}
    changed = walk_forward(changed_bars, changed_feats, model, changed_series, world[2],
                           rule="best_sharpe", train_years=3)
    got = {s: d["chosen"] for s, d in changed["windows"][0]["selection"].items()}
    exp = {s: d["chosen"] for s, d in first["selection"].items()}
    assert got == exp
    # 之后的窗可以用到被改的行情，OOS 也确实变了（测试有效）
    assert not np.allclose(base["oos"].ret, changed["oos"].ret)


def test_static_map_is_fixed_and_oos_uses_mapped_strategies(world):
    bars, feats, cost, series = world
    wf, model = _wf(world, "static_map")
    labels = model.labels(bars, feats).to_numpy()
    start = wf["oos_start_idx"]
    desired = wf["combined"][0]
    for w in wf["windows"]:
        for s, d in w["selection"].items():
            assert d["why"] == "static"
            assert d["chosen"] == walkforward.STATIC_MAP_KEYS[s]
    # OOS 每根 bar 的目标方向 = 当时状态对应的映射策略的方向
    up = series[walkforward.STATIC_MAP_KEYS["trend_up"]][1].desired
    dn = series[walkforward.STATIC_MAP_KEYS["trend_down"]][1].desired
    rg = series[walkforward.STATIC_MAP_KEYS["range"]][1].desired
    lab = labels[start:]
    expect = np.where(lab == 0, up[start:], np.where(lab == 1, dn[start:],
                                                     np.where(lab == 2, rg[start:], 0)))
    assert np.array_equal(desired, expect.astype("int8"))


def test_oos_starts_flat_and_spans_test_windows(world):
    bars = world[0]
    wf, _ = _wf(world, "best_sharpe")
    times = pd.to_datetime(bars["time"])
    windows = plan_yearly_windows(times, train_years=3)
    assert wf["oos"].position[0] == 0.0                       # 起点空仓
    assert pd.Timestamp(wf["oos"].time[0]) == times.iloc[windows[0]["t1"]]
    assert pd.Timestamp(wf["oos"].time[-1]) == times.iloc[-1]
    assert len(wf["oos"].ret) == len(bars) - windows[0]["t1"]
    assert wf["oos"].position[-1] == 0.0                      # 末尾强平


def test_walk_forward_rejects_unknown_inputs(world):
    bars, feats, cost, series = world
    with pytest.raises(ValueError):
        walk_forward(bars, feats, regime.MaSlopeRegime(), series, cost, rule="nope")
    with pytest.raises(ValueError):                          # 数据不足一个窗
        walk_forward(bars.iloc[:4000], feats.iloc[:4000], regime.MaSlopeRegime(),
                     series, cost, rule="best_sharpe", train_years=3)


def test_training_scores_cover_every_candidate(world):
    wf, _ = _wf(world, "best_sharpe")
    for w in wf["windows"]:
        for s, d in w["selection"].items():
            assert 1 <= len(d["top3"]) <= 3
            sharpes = [t["sharpe"] for t in d["top3"] if t["sharpe"] is not None]
            assert sharpes == sorted(sharpes, reverse=True)
