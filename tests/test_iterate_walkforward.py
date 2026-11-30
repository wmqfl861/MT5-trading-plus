"""B2 迭代线：滚动评估——冻结的 24/6/6 月窗（与正式 G3 同一个窗口函数、同一个折
收益定义）、可拟合策略逐折只在训练切片上拟合、探索用选择规则的打分只看训练窗
（评审 M11：对所有窗口，与"截断在测试窗首根的独立重算"逐位相同）。"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.backtest.engine_a import ENGINE_VERSION
from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate import features, library, regime, strategies, walkforward
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec
from mt5quant.research.iterate.stats import annualized_sharpe
from mt5quant.strategies.base import ExitRules
from mt5quant.validation.gates import load_gates
from mt5quant.validation.walkforward import run_g3
from mt5data.sessions import SessionPolicy


def synthetic_bars(n, seed=5):
    rng = np.random.default_rng(seed)
    times = pd.date_range("2015-01-05", periods=n * 2, freq="h")
    times = times[times.dayofweek < 5][:n]
    vol = 0.0015 * np.exp(0.25 * np.cumsum(rng.normal(0, 0.03, n)))
    close = 1300.0 * np.exp(np.cumsum(rng.normal(0.0, 1.0, n) * vol))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) * 1.0006
    low = np.minimum(open_, close) * 0.9994
    return pd.DataFrame({"time": times, "open": open_, "high": high, "low": low, "close": close})


@pytest.fixture(scope="module")
def world():
    bars = synthetic_bars(26000)                      # 约 35 个月：两个测试窗
    cfg, _ = load_gates()
    model = SpreadModel({"XAUUSD": {h: SpreadStat(4e-5, 5e-5, 6e-5, 100, 210)
                                    for h in range(24) if h != 17}},
                        {"XAUUSD": 4e-5}, mode="relative", sampling="bar_open_m1")
    spec = make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0,
                     volume_lots=0.01, initial_capital=10_000.0,
                     session_policy=entry_policy(SessionPolicy(), "XAUUSD", model))
    costs = build_costs(model, "XAUUSD")
    return bars, cfg, spec, costs


def test_monthly_windows_are_the_frozen_h1_convention(world):
    bars, cfg, _, _ = world
    assert (cfg.train_months_hourly, cfg.test_months_hourly) == (24, 6)
    ws = walkforward.plan_monthly_windows(bars["time"])
    assert [(w["test_start"], w["test_end"]) for w in ws] == [
        (pd.Timestamp("2017-01-01"), pd.Timestamp("2017-07-01")),
        (pd.Timestamp("2017-07-01"), pd.Timestamp("2018-01-01")),
        (pd.Timestamp("2018-01-01"), pd.Timestamp("2018-07-01")),
        (pd.Timestamp("2018-07-01"), pd.Timestamp("2019-01-01"))]      # 2019-01 起的窗不够一个测试月，不列
    assert ws[0]["train_start"] == pd.Timestamp("2015-01-01")
    t = pd.to_datetime(bars["time"])
    for w in ws:                                      # 位置与时刻一致；首尾相接；末窗被数据终点截短
        assert t.iloc[w["t1"]] >= w["test_start"] and t.iloc[w["t1"] - 1] < w["test_start"]
        assert t.iloc[w["t2"] - 1] < w["test_end"]
        assert w["t0"] < w["t1"] < w["t2"] <= len(bars)
    assert all(a["t2"] == b["t1"] for a, b in zip(ws, ws[1:]))
    assert ws[-1]["t2"] < len(bars)                   # 数据末尾之后不再有完整的测试月
    assert walkforward.window_table(ws)[0]["test_bars"] == ws[0]["t2"] - ws[0]["t1"]
    with pytest.raises(ValueError):
        walkforward.plan_monthly_windows(bars["time"], train_months=0)


def test_fold_returns_match_run_g3(world):
    bars, cfg, spec, costs = world
    strat = strategies.DonchianTrend()
    windows = walkforward.plan_monthly_windows(bars["time"])
    stitched = []
    for w in windows:
        result, oos, fitted = walkforward.run_fold(bars, w, strat, spec, costs)
        assert fitted is None
        stitched.append(oos)
        assert len(oos) == w["t2"] - w["t1"]
    spec_g3 = make_spec(strat, symbol="XAUUSD", timeframe="H1", contract_size=100.0,
                        volume_lots=0.01, initial_capital=10_000.0,
                        session_policy=spec.session_policy)
    g3 = run_g3(spec_g3, bars, costs, grid=[{}], in_sample_sharpe=0.0, cfg=cfg)
    mine = np.concatenate(stitched)
    assert len(mine) == g3["n_test_bars_total"] == sum(s["test_bars"] for s in g3["segments"])
    bpy = (len(bars) - 1) / ((pd.to_datetime(bars["time"]).iloc[-1]
                              - pd.to_datetime(bars["time"]).iloc[0]).total_seconds() / 86400 / 365.25)
    assert annualized_sharpe(mine, bpy) == pytest.approx(g3["oos_sharpe"], rel=1e-9)
    # 折内只计测试窗入场：与 run_g3 的 oos_trades 逐窗相同
    for w, seg in zip(windows, g3["segments"]):
        result, _, _ = walkforward.run_fold(bars, w, strat, spec, costs)
        in_test = pd.to_datetime(result.trades["entry_time"]) >= w["test_start"]
        assert int(in_test.sum()) == seg["oos_trades"]


def test_fitted_strategy_is_refit_per_fold_on_the_complete_training_window(world):
    bars, _, spec, costs = world
    strat = strategies.HistMeanBaseline()
    windows = walkforward.plan_monthly_windows(bars["time"])
    with pytest.raises(ValueError, match="fit_bars"):
        walkforward.run_fold(bars, windows[0], strat, spec, costs)
    models = []
    for w in windows:
        fit_bars = walkforward.fit_slice(bars, w)
        assert len(fit_bars) == w["t1"] - max(0, w["t0"] - 1)      # 完整训练窗 [t0, t1) + 锚
        assert pd.to_datetime(fit_bars["time"]).max() < w["test_start"]
        _result, _oos, model = walkforward.run_fold(bars, w, strat, spec, costs, fit_bars=fit_bars)
        assert model["train_end"] == w["test_start"].isoformat()
        assert model["months_in_window"] == 24
        # 首折的训练窗从数据第一根开始：首月没有月初锚 → 缺月（23 个完整月）；其后每折 24 个
        assert model["n_months"] == (23 if w is windows[0] else 24)
        models.append(model["mean_monthly_return"])
    assert len(set(models)) == len(models)             # 每个训练窗各自拟合
    assert strat.model is None                          # 原实例不被改动


def test_dev_segment_2017_to_2023_has_nine_folds_and_a_tail_in_no_window():
    """评审 RR3 / 裁决五：2017-01 → 2023-10-24 的开发段上最多 9 个半年测试窗，最后一个
    [2023-01, 2023-07)；2023-07 → 2023-10-24 的残段不在任何测试窗里（不是第 10 折）。"""
    times = pd.date_range("2017-01-01", "2023-10-24", freq="h", inclusive="left")
    times = times[times.dayofweek < 5]
    ws = walkforward.plan_monthly_windows(times)
    assert len(ws) == 9
    assert [w["test_start"].strftime("%Y-%m") for w in ws] == [
        "2019-01", "2019-07", "2020-01", "2020-07", "2021-01", "2021-07", "2022-01", "2022-07", "2023-01"]
    assert ws[-1]["test_end"] == pd.Timestamp("2023-07-01")
    tail = pd.Timestamp("2023-10-24") - ws[-1]["test_end"]
    assert pd.Timedelta(days=110) < tail < pd.Timedelta(days=116)          # 约 3.7 个月
    assert all(w["test_end"] <= pd.Timestamp("2023-07-01") for w in ws)
    assert ws[-1]["t2"] < len(times)                                     # 残段存在……
    assert times[ws[-1]["t2"]:].max() < pd.Timestamp("2023-10-24")       # ……但不进任何窗


def test_two_return_conventions_differ_only_in_the_denominator(world):
    bars, cfg, spec, costs = world
    strat = strategies.DonchianTrend()
    windows = walkforward.plan_monthly_windows(bars["time"])
    from mt5quant.research.iterate import evaluator
    for w in windows:
        sl = walkforward.fold_slice(w, walkforward.run_lookback(strat))
        res = evaluator.run(spec, bars.iloc[sl], costs, strategy=strat)
        off = w["t1"] - sl.start
        g3, b2 = walkforward.oos_returns_g3(res, w, off), walkforward.oos_returns_b2(res, w, off)
        eq = res.equity.astype("float64").to_numpy()
        prev = eq[off - 1]
        np.testing.assert_allclose(g3, np.diff(np.concatenate(([prev], eq[off:off + w["t2"] - w["t1"]]))) / np.concatenate(([prev], eq[off:off + w["t2"] - w["t1"]]))[:-1])
        np.testing.assert_allclose(b2, np.diff(np.concatenate(([prev], eq[off:off + w["t2"] - w["t1"]]))) / res.initial_capital)
        assert g3 == pytest.approx(walkforward.oos_returns(res, w, off))       # 显式别名
        assert not np.allclose(g3, b2) or abs(eq[off - 1] - res.initial_capital) < 1e-9
        assert len(g3) == len(b2) == w["t2"] - w["t1"]
    assert walkforward.run_lookback(strat) == strategies.DONCHIAN_LOOKBACK
    assert walkforward.run_lookback(strategies.HistMeanBaseline()) == walkforward.ENGINE_WARMUP_BARS
    assert walkforward.strategy_lookback(strategies.HistMeanBaseline()) == 1


def test_run_fold_with_pregenerated_values(world):
    bars, _, spec, costs = world
    strat = strategies.DonchianTrend()
    w = walkforward.plan_monthly_windows(bars["time"])[0]
    values = strat.generate_signals(bars, {}).to_numpy()
    delayed = np.concatenate((np.zeros(1, dtype="int64"), values[:-1]))
    _, base, _ = walkforward.run_fold(bars, w, strat, spec, costs)
    _, lag, _ = walkforward.run_fold(bars, w, strat, spec, costs, values=delayed)
    assert not np.array_equal(base, lag)


def test_selection_for_every_window_equals_independent_truncated_scoring(world):
    """评审 M11：打分窗口若后移（把测试窗最前几根算进训练分），这里会被抓到——
    对每个窗口，用截断在测试窗首根的数据独立重算特征/信号/限定模拟/打分，前三名逐位相同。"""
    bars, _, spec, costs = world
    rules = ExitRules(stop_loss_atr=2.0, take_profit_atr=3.0)

    def strat_values(frame):
        return {k: (rules, library.direction(library.StrategyConfig(*spec_), frame))
                for k, spec_ in (("ma", ("ma_cross", {"fast": 5, "slow": 15})),
                                 ("don", ("donchian", {"entry_days": 10, "exit_days": 2})),
                                 ("rsi", ("rsi_mr", {"n": 14, "lo": 30, "hi": 70})),
                                 ("bb", ("bb_mr", {"n": 20, "k": 2.0})))}

    feats = features.compute_features(bars)
    full = walkforward.walk_forward(bars, feats, regime.AdxMaRegime(), strat_values(bars),
                                    spec, costs, rule="best_sharpe")
    windows = full["windows_raw"]
    assert len(windows) >= 2
    for w, win in zip(windows, full["windows"]):
        cut = bars.iloc[:w["t1"]]                       # 截断在测试窗首根：测试窗一根都没有
        t_cut = pd.to_datetime(cut["time"])
        span = (t_cut.iloc[-1] - t_cut.iloc[0]).total_seconds() / 86400 / 365.25
        bpy_cut = (len(cut) - 1) / span
        labels_cut = regime.AdxMaRegime().labels(cut, feats.iloc[:w["t1"]]).to_numpy()
        restricted = walkforward.restricted_returns(cut, labels_cut, full["states"],
                                                    strat_values(cut), spec, costs)
        assert set(win["selection"]) == set(full["states"])
        for state in win["selection"]:
            cands = walkforward.score_window({k: restricted[(k, state)] for k in restricted_by_state(restricted, state)},
                                             w, t_cut, bpy_cut)
            exp = sorted([c for c in cands if c["score"] is not None], key=lambda c: -c["score"])[:3]
            got = win["selection"][state]["top3"]
            assert [x["key"] for x in got] == [x["key"] for x in exp]
            # 年化系数按各自数据跨度实测：比较去掉系数后的每 bar 夏普
            assert ([x["sharpe"] / np.sqrt(full["bpy"]) for x in got]
                    == pytest.approx([x["score"] / np.sqrt(bpy_cut) for x in exp], rel=1e-12))
            assert got[0]["n_trades"] == exp[0]["n_trades"]
            chosen, _ = walkforward._select("best_sharpe", state, cands, None)
            assert win["selection"][state]["chosen"] == chosen
    # 把测试窗之后的行情整段换掉：该窗之前所有窗口的选择与分数不变
    t_cut = windows[-1]["t1"]
    later = bars.copy()
    later.loc[t_cut:, ["open", "high", "low", "close"]] *= 1.3
    changed = walkforward.walk_forward(later, features.compute_features(later), regime.AdxMaRegime(),
                                       strat_values(later), spec, costs, rule="best_sharpe")
    assert changed["windows"][0] == full["windows"][0]


def restricted_by_state(restricted, state):
    return {k[0]: v for k, v in restricted.items() if k[1] == state}


def test_walk_forward_static_map_and_validation(world):
    bars, _, spec, costs = world
    rules = ExitRules(stop_loss_atr=2.0, take_profit_atr=3.0)
    feats = features.compute_features(bars)
    strat = {"a": (rules, library.direction(library.StrategyConfig("ma_cross", {"fast": 5, "slow": 15}), bars))}
    out = walkforward.walk_forward(bars, feats, regime.SingleRegime(), strat, spec, costs,
                                   rule="static_map", static_map={"all": "a"})
    assert out["windows"][0]["selection"]["all"]["why"] == "static"
    assert len(out["oos"]) == sum(w["t2"] - w["t1"] for w in out["windows_raw"])
    assert out["oos"]["time"].is_monotonic_increasing and out["oos"]["time"].is_unique
    first = out["windows_raw"][0]
    assert first["test_start"] <= out["oos"]["time"].iloc[0] < first["test_end"]
    assert out["oos"]["time"].iloc[-1] < out["windows_raw"][-1]["test_end"]
    with pytest.raises(ValueError):
        walkforward.walk_forward(bars, feats, regime.SingleRegime(), strat, spec, costs, rule="stable_sharpe")
    mixed = {**strat, "b": (ExitRules(stop_loss_atr=3.0), strat["a"][1])}
    with pytest.raises(ValueError, match="共用同一套出场规则"):
        walkforward.walk_forward(bars, feats, regime.SingleRegime(), mixed, spec, costs, rule="best_sharpe")
    assert ENGINE_VERSION == "A-1.7"
