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
        assert model["train_months"] == model["calendar_months"] == 24
        # months_with_bars = 窗内有 bar 的月数（评审 TS7：不是日历月数）
        assert model["months_with_bars"] == 24
        # 首折的训练窗从数据第一根开始：首月没有月初锚 → 缺月（23 个完整月）；其后每折 24 个
        assert model["n_months"] == (23 if w is windows[0] else 24)
        assert [m["reason"] for m in model["missing_months"]] == (["no_anchor"] if w is windows[0] else [])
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
        n = w["t2"] - w["t1"]
        tail = np.concatenate(([prev], eq[off:off + n]))
        # G3 口径 = pandas pct_change（与正式同一个调用，逐位）；B2 口径 = diff ÷ 初始资金
        formal = res.equity.astype("float64").iloc[-(n + 1):].pct_change().dropna().to_numpy()
        assert (g3.view("uint64") == formal.view("uint64")).all()
        np.testing.assert_array_equal(b2, np.diff(tail) / res.initial_capital)
        assert g3 == pytest.approx(walkforward.oos_returns(res, w, off))       # 显式别名
        assert not np.array_equal(g3, b2) or abs(eq[off - 1] - res.initial_capital) < 1e-9
        assert len(g3) == len(b2) == n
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


# ---------------------------------------------------------------- G3 口径逐位同式；折内已知缺口分段复位

def test_oos_returns_g3_is_bitwise_identical_to_the_formal_pandas_call(world):
    """裁决六 B8：B2 的 G3 口径折序列与正式 run_g3 / bt 的拼接是同一个 pandas 调用
    （equity.iloc[-(n+1):].pct_change().dropna()）——逐位相等，不是近似。"""
    bars, cfg, spec, costs = world
    from mt5quant.research.iterate import evaluator
    strat = strategies.DonchianTrend()
    for w in walkforward.plan_monthly_windows(bars["time"]):
        sl = walkforward.fold_slice(w, walkforward.run_lookback(strat))
        res = evaluator.run(spec, bars.iloc[sl], costs, strategy=strat)
        mine = walkforward.oos_returns_g3(res, w, w["t1"] - sl.start)
        formal = res.equity.astype("float64").iloc[-(w["t2"] - w["t1"] + 1):].pct_change().dropna().to_numpy()
        assert mine.dtype == formal.dtype and len(mine) == len(formal)
        assert (mine.view("uint64") == formal.view("uint64")).all()           # 逐位
        # 切片从测试窗首根起（无预热）时：首根的上一期权益 = 初始资金，仍是同一个调用
        res0 = evaluator.run(spec, bars.iloc[w["t1"]:w["t2"]], costs, strategy=strat)
        mine0 = walkforward.oos_returns_g3(res0, {"t1": 0, "t2": w["t2"] - w["t1"]}, 0)
        eq0 = res0.equity.astype("float64")
        formal0 = pd.concat([pd.Series([float(res0.initial_capital)]), eq0], ignore_index=True
                            ).pct_change().dropna().to_numpy()
        assert (mine0.view("uint64") == formal0.view("uint64")).all()


def _with_gap(times, a, b):
    """把 [a, b) 下标这段 bar 挖掉：缺口 start = 挖掉的首根，end = 缺口后第一根现存 bar。"""
    full = list(times)
    removed = full[a:b]
    kept = pd.Series(full[:a] + full[b:])
    return kept, (removed[0], kept.iloc[a])


def test_fold_segments_split_at_known_gaps_only_inside_the_slice():
    times = pd.Series(pd.date_range("2020-01-01", periods=1000, freq="h"))
    window = {"t1": 600, "t2": 900, "test_start": times[600], "test_end": times[900]}
    assert walkforward.fold_segments(window, 400, times) == [
        {"start": 400, "stop": 900, "post_gap": False}]                     # 没有缺口 → 一段
    # 测试窗内的缺口：原 [700, 710) 的 10 根不存在
    kept, gap = _with_gap(times, 700, 710)
    w2 = {"t1": 600, "t2": 890, "test_start": times[600], "test_end": times[900]}
    segs = walkforward.fold_segments(w2, 400, kept, [gap])
    assert segs == [{"start": 400, "stop": 700, "post_gap": False},
                    {"start": 700, "stop": 890, "post_gap": True}]
    lw0, lw1 = (walkforward.segment_window(w2, s) for s in segs)
    assert (lw0["t1"], lw0["t2"]) == (200, 300) and (lw1["t1"], lw1["t2"]) == (0, 190)
    assert sum(l["t2"] - l["t1"] for l in (lw0, lw1)) == 290 == 300 - 10      # 测试窗的 bar 数不变
    # 预热区里的缺口（原 [450, 460)）：前一段整段在预热区，后一段从缺口后起步、含预热与测试
    kept2, gap2 = _with_gap(times, 450, 460)
    segs2 = walkforward.fold_segments(w2, 400, kept2, [gap2])
    assert [(s["start"], s["stop"], s["post_gap"]) for s in segs2] == [(400, 450, False), (450, 890, True)]
    assert walkforward.segment_window(w2, segs2[0]) is None                   # 整段在预热区 → 不运行
    assert walkforward.segment_window(w2, segs2[1])["t1"] == 150
    # 切片之前 / 之后的缺口：不切
    assert walkforward.fold_segments(window, 400, times, [(times[100], times[110])]) == [
        {"start": 400, "stop": 900, "post_gap": False}]
    kept_after, _ = _with_gap(times, 950, 960)
    assert walkforward.fold_segments(window, 400, kept_after, [(times[950], times[960])]) == [
        {"start": 400, "stop": 900, "post_gap": False}]                     # 缺口在切片之后：切片不变
    # 两处缺口 → 三段；带时区的缺口端点与无时区的 bar 时间也能对上
    kept3, gap3 = _with_gap(times, 700, 710)
    kept4, gap4 = _with_gap(kept3, 780, 790)
    segs3 = walkforward.fold_segments(w2, 400, kept4, [gap3, gap4])
    assert [(s["start"], s["stop"], s["post_gap"]) for s in segs3] == [
        (400, 700, False), (700, 780, True), (780, 890, True)]
    tz_gap = (gap[0].tz_localize("UTC"), gap[1].tz_localize("UTC"))
    assert walkforward.fold_segments(w2, 400, kept, [tz_gap]) == segs


def _gap_bars(bars, gap_start, gap_end, jump=1.5):
    """从给定 bar 里挖掉 [gap_start, gap_end) 这段，并把缺口之后的价位乘以 jump（让跨缺口的
    跳变可观察）。返回 (新帧, 已知缺口 [(首根缺失 bar, 缺口后首根现存 bar)])。"""
    t = pd.to_datetime(bars["time"])
    gs, ge = pd.Timestamp(gap_start), pd.Timestamp(gap_end)
    out = bars.copy()
    out.loc[(t >= ge).to_numpy(), ["open", "high", "low", "close"]] *= jump
    keep = ~((t >= gs) & (t < ge)).to_numpy()
    out = out[keep].reset_index(drop=True)
    t2 = pd.to_datetime(out["time"])
    first_after = t2[t2 >= ge].iloc[0]
    last_before = t2[t2 < gs].iloc[-1]
    return out, [(last_before + pd.Timedelta(hours=1), first_after)]


def test_fold_runs_reset_signals_atr_and_cross_gap_returns(world):
    """裁决六 A 节"折内缺口复位"：缺口把切片切成两段，各自从空仓起步；缺口前持仓在段末平掉；
    缺口后前 ENGINE_WARMUP_BARS 根不开仓（信号、ATR 从缺口后重算）；跨缺口的价位跳变不进收益；
    测试部分的 bar 数不变。没有缺口时与直接跑引擎完全一样。"""
    from mt5quant.research.iterate import evaluator
    bars, cfg, spec, costs = world
    strat = strategies.DonchianTrend()
    w = walkforward.plan_monthly_windows(bars["time"])[0]
    lookback = walkforward.run_lookback(strat)
    sl = walkforward.fold_slice(w, lookback)
    direct = evaluator.run(spec, bars.iloc[sl], costs, strategy=strat)
    runs = walkforward.fold_runs(bars, w, strat, spec, costs, lookback=lookback)
    assert len(runs) == 1 and runs[0]["segment"]["post_gap"] is False
    assert (walkforward.oos_returns_g3(direct, w, w["t1"] - sl.start).view("uint64")
            == runs[0]["oos"].view("uint64")).all()
    # 有缺口：在第一个测试窗中间挖掉一个月
    mid = pd.Timestamp(w["test_start"]) + pd.DateOffset(months=2)
    gbars, gap = _gap_bars(bars, mid, mid + pd.DateOffset(months=1))
    gt = pd.to_datetime(gbars["time"])
    gw = {**w, "t1": int(gt.searchsorted(w["test_start"])), "t2": int(gt.searchsorted(w["test_end"]))}
    runs2 = walkforward.fold_runs(gbars, gw, strat, spec, costs, lookback=lookback, known_gaps=gap)
    assert len(runs2) == 2 and [r["segment"]["post_gap"] for r in runs2] == [False, True]
    n_test = int(((gt >= pd.Timestamp(w["test_start"])) & (gt < pd.Timestamp(w["test_end"]))).sum())
    assert sum(r["segment"]["test_bars"] for r in runs2) == gw["t2"] - gw["t1"] == n_test
    pre, post = runs2
    # 没有成交跨过缺口
    assert (pd.to_datetime(pre["result"].trades["exit_time"]) < gap[0][1]).all()
    # 缺口前仍持仓的，在段末按 end_of_data 平掉（盈亏计入该段）：用恒多信号把它钉死
    always = walkforward.fold_runs(gbars, gw, strat, spec, costs, lookback=lookback, known_gaps=gap,
                                   values=np.ones(len(gbars), dtype="int64"))
    assert len(always) == 2
    for seg_run in always:
        tr = seg_run["result"].trades
        assert len(tr) > 0 and tr["exit_reason"].iloc[-1] == "end_of_data"   # 段末仍持仓 → 按收盘平掉
        assert tr["exit_time"].iloc[-1] == pd.Timestamp(seg_run["segment"]["last_time"])
    assert pd.Timestamp(always[0]["segment"]["last_time"]) < gap[0][1] <= pd.Timestamp(always[1]["segment"]["first_time"])
    # 缺口后的段前 ENGINE_WARMUP_BARS 根不开仓：恒多信号也要等满 200 根才入场（EntryGate 的作用——
    # 对回看很短、立刻出信号的策略才是必需的）
    post_always = always[1]["result"].trades
    assert pd.to_datetime(post_always["entry_time"]).min() >= gap[0][1] + pd.Timedelta(hours=walkforward.ENGINE_WARMUP_BARS)
    ungated = walkforward.fold_runs(gbars, gw, strat, spec, costs, lookback=lookback,
                                   values=np.ones(len(gbars), dtype="int64"))
    assert pd.to_datetime(ungated[0]["result"].trades["entry_time"]).min() < gap[0][1]   # 不切段：缺口前就入场
    # 缺口后的段：前 200 根不开仓（信号、ATR 重新预热）
    post_trades = post["result"].trades
    assert len(post_trades) > 0
    assert pd.to_datetime(post_trades["entry_time"]).min() >= gap[0][1] + pd.Timedelta(hours=walkforward.ENGINE_WARMUP_BARS)
    # 跨缺口的价位跳变（×1.5）不在任何一段的收益里：缺口后的段从空仓、初始资金起步
    post_frame = evaluator.bar_frame(post["result"])
    assert post_frame["ret"].iloc[0] == 0.0 and post_frame["equity"].iloc[0] == 1.0
    assert abs(post["oos_b2"].sum()) < 1.0
    # 对照：不告诉缺口时，恒多持仓一气跑下去会跨过缺口吃到 ×1.5 的跳变；分段复位后吃不到
    naive = walkforward.fold_runs(gbars, gw, strat, spec, costs, lookback=lookback,
                                  values=np.ones(len(gbars), dtype="int64"))
    seg_sum = sum(float(r["oos_b2"].sum()) for r in always)
    assert len(naive) == 1 and float(naive[0]["oos_b2"].sum()) > 0.03
    assert seg_sum < float(naive[0]["oos_b2"].sum()) - 0.03
    # EntryGate 不改策略的出场规则与参数校验；前 allow_from 根信号恒 0
    gated = walkforward.EntryGate(strat, 300)
    sig = gated.generate_signals(gbars.iloc[:400], {})
    assert (sig.iloc[:300] == 0).all() and gated.exit_rules is strat.exit_rules
    assert gated.validate_params({}) == {}
    # 延迟一根的变体在段内延迟（段首补 0），不借缺口前那一根的信号
    values = np.asarray(strat.generate_signals(gbars, {}), dtype="int64")
    delayed = walkforward.fold_runs(gbars, gw, strat, spec, costs, lookback=lookback, known_gaps=gap,
                                    values=values, shift=1)
    assert len(delayed) == 2 and len(delayed[0]["oos"]) == len(pre["oos"])


def test_run_fold_without_gaps_equals_single_segment(world):
    bars, cfg, spec, costs = world
    strat = strategies.DonchianTrend()
    w = walkforward.plan_monthly_windows(bars["time"])[0]
    a = walkforward.run_fold(bars, w, strat, spec, costs)
    b = walkforward.run_fold(bars, w, strat, spec, costs, known_gaps=[(pd.Timestamp("1990-01-01"), pd.Timestamp("1990-01-02"))])
    assert (a[1].view("uint64") == b[1].view("uint64")).all()
