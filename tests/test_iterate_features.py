"""B2 迭代线：无未来函数与规则——特征、状态标签（含首轮的 ER24 路由）、策略库各族、
首轮预注册的五个策略类，在 t 时刻只依赖 t 及之前的已收盘 bar。两条途径证明：
(1) 把 t 之后的 bar 改掉，t 及之前不变；(2) 把数据截断在 t，结果逐位相同。
另核对：ER24 路由的判定规则、无路由合并、历史均值基准只用训练窗拟合（S8）、
统一出场规则、与现有策略实现对账（均线交叉 ↔ MaCrossATR，唐奇安 ↔ B1）。"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.backtest.engine_a import _wilder, atr_series
from mt5quant.backtest.reference import MaCrossATR
from mt5quant.research.iterate import features, library, regime, strategies
from mt5quant.strategies.library.b1_donchian_breakout import DonchianBreakout
from mt5quant.validation.lookahead import static_scan


def synthetic_bars(n=6000, seed=3):
    rng = np.random.default_rng(seed)
    times = pd.date_range("2014-01-06", periods=n * 2, freq="h")
    times = times[times.dayofweek < 5][:n]
    shocks = rng.normal(0.0, 0.05, n)
    log_vol = np.array([0.0] * n)
    lv = 0.0
    for i in range(n):
        lv = 0.995 * lv + shocks[i]
        log_vol[i] = lv
    vol = 0.0015 * np.exp(log_vol)
    ret = rng.normal(0.0, 1.0, n) * vol
    close = 1300.0 * np.exp(np.cumsum(ret))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.0007, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.0007, n)))
    return pd.DataFrame({"time": times, "open": open_, "high": high, "low": low,
                         "close": close})


def perturb_after(bars: pd.DataFrame, t0: int, seed=11) -> pd.DataFrame:
    """t0 之后的 bar 换成完全不同的走势（价格水平、高低全部改掉）。"""
    rng = np.random.default_rng(seed)
    out = bars.copy()
    m = len(bars) - t0 - 1
    close = 500.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, m)))
    open_ = np.concatenate(([close[0]], close[:-1]))
    out.loc[t0 + 1:, "close"] = close
    out.loc[t0 + 1:, "open"] = open_
    out.loc[t0 + 1:, "high"] = np.maximum(open_, close) * 1.01
    out.loc[t0 + 1:, "low"] = np.minimum(open_, close) * 0.99
    return out


T0 = 4000


@pytest.fixture(scope="module")
def bars():
    return synthetic_bars()


@pytest.fixture(scope="module")
def long_bars():
    """约 2.2 年：历史均值基准要回看 365 天。"""
    return synthetic_bars(n=14000, seed=4)


def _same(a, b) -> bool:
    return np.array_equal(np.asarray(a, dtype="float64"), np.asarray(b, dtype="float64"),
                          equal_nan=True)


# ---------------------------------------------------------------- 特征

def test_features_do_not_depend_on_future_bars(bars):
    full = features.compute_features(bars)
    changed = features.compute_features(perturb_after(bars, T0))
    assert _same(full.iloc[:T0 + 1].to_numpy(), changed.iloc[:T0 + 1].to_numpy())
    assert not _same(full.iloc[T0 + 5:].to_numpy(), changed.iloc[T0 + 5:].to_numpy())


def test_features_are_truncation_invariant(bars):
    full = features.compute_features(bars)
    trunc = features.compute_features(bars.iloc[:T0 + 1])
    assert _same(full.iloc[:T0 + 1].to_numpy(), trunc.to_numpy())
    rf = features.route_features(bars)
    assert _same(rf.iloc[:T0 + 1].to_numpy(), features.route_features(bars.iloc[:T0 + 1]).to_numpy())


def test_feature_domains_and_warmup(bars):
    f = features.compute_features(bars)
    assert list(f.columns) == list(features.FEATURE_COLUMNS)
    assert list(features.route_features(bars).columns) == list(features.ROUTE_COLUMNS)
    assert f["adx14"].dropna().between(0.0, 100.0).all()
    assert f["er48"].dropna().between(0.0, 1.0).all()
    assert f["er24"].dropna().between(0.0, 1.0).all()
    assert f["vol_rank"].dropna().between(0.0, 1.0).all()
    assert f["vol_ratio"].dropna().gt(0).all()
    assert f["vol_rank"].first_valid_index() == 4012          # rank_window + ATR 预热 12
    assert f["adx14"].first_valid_index() == 26               # 2×14 − 2
    assert f["dist_sma200"].first_valid_index() == 199
    assert f["er24"].first_valid_index() == 24 and f["chg24"].first_valid_index() == 24
    assert f["vol_ratio"].first_valid_index() == 120          # 120 根收益
    assert np.allclose(f["atr_pct"], f["atr14"] / bars["close"], equal_nan=True)
    assert np.allclose(f["atr14"], atr_series(bars), equal_nan=True)


def test_route_feature_definitions(bars):
    rf = features.route_features(bars)
    close = bars["close"]
    manual_er = (close - close.shift(24)).abs() / close.diff().abs().rolling(24).sum()
    manual_ratio = close.pct_change().rolling(24).std() / close.pct_change().rolling(120).std()
    assert np.allclose(rf["er24"], manual_er, equal_nan=True)
    assert np.allclose(rf["chg24"], close - close.shift(24), equal_nan=True)
    assert np.allclose(rf["vol_ratio"], manual_ratio, equal_nan=True)
    zero_path = pd.DataFrame({"time": pd.date_range("2020-01-01", periods=200, freq="h"),
                              "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0})
    z = features.route_features(zero_path)
    assert z["er24"].isna().all() and z["vol_ratio"].isna().all()   # 分母为零 → NaN → 路由空仓


def test_wilder_matches_engine_smoothing(bars):
    x = bars["close"].diff().abs()
    assert np.array_equal(features.wilder(x, 14).to_numpy(), _wilder(x, 14).to_numpy(),
                          equal_nan=True)


# ---------------------------------------------------------------- 状态模型

def feats_frame(**cols) -> pd.DataFrame:
    n = len(next(iter(cols.values())))
    return pd.DataFrame(cols, index=range(n))


def test_er24_regime_follows_the_ruling():
    f = feats_frame(er24=[0.2, 0.4, 0.4, 0.6, 0.6, 0.2, np.nan, 0.9, 0.9],
                    chg24=[5.0, 5.0, -5.0, 5.0, -5.0, -5.0, 5.0, 5.0, -5.0],
                    vol_ratio=[1.0, 1.0, 1.0, 1.0, 1.0, 1.5, 1.0, np.nan, 1.0])
    lab35 = regime.Er24Regime().labels(None, f).to_numpy()
    #        range  trend_long trend_short trend_long trend_short flat  flat  flat  trend_short
    assert lab35.tolist() == [2, 0, 1, 0, 1, 3, 3, 3, 1]
    lab50 = regime.Er24Regime(threshold=0.50).labels(None, f).to_numpy()
    assert lab50.tolist() == [2, 2, 2, 0, 1, 3, 3, 3, 1]
    assert regime.Er24Regime().states == ("trend_long", "trend_short", "range", "flat")
    assert regime.Er24Regime().describe()["threshold"] == 0.35
    assert regime.Er24Regime().fittable is False


@pytest.mark.parametrize("model_cls", regime.RULE_REGIMES)
def test_rule_regimes_do_not_depend_on_future(bars, model_cls):
    model = model_cls()
    feats = features.compute_features(bars)
    lab_full = model.labels(bars, feats).to_numpy()
    assert np.array_equal(lab_full[:T0 + 1], model.labels(bars.iloc[:T0 + 1], feats.iloc[:T0 + 1]).to_numpy())
    changed = features.compute_features(perturb_after(bars, T0))
    assert np.array_equal(lab_full[:T0 + 1], model.labels(perturb_after(bars, T0), changed).to_numpy()[:T0 + 1])


def test_er24_labels_do_not_depend_on_future(bars):
    feats = features.route_features(bars)
    lab = regime.Er24Regime().labels(bars, feats).to_numpy()
    assert np.array_equal(lab[:T0 + 1], regime.Er24Regime().labels(bars.iloc[:T0 + 1], feats.iloc[:T0 + 1]).to_numpy())
    prof = regime.occupancy_profile(pd.Series(lab), regime.STATES_ROUTE)
    assert abs(sum(prof["occupancy"].values()) - 1.0) < 1e-12
    assert set(prof["transitions"]) == set(regime.STATES_ROUTE)
    assert prof["switches"] == sum(v for a, row in prof["transitions"].items() for b, v in row.items() if a != b)


def test_fittable_models_must_be_given_train_end(bars):      # 评审 S8
    class Fitting(regime.RegimeModel):
        fittable = True
        name, states = "F", ("a",)

        def labels(self, bars, feats):
            return pd.Series(np.zeros(len(feats), dtype="int8"), index=feats.index)

    with pytest.raises(ValueError, match="train_end"):
        Fitting().fit(None, None, train_end=None)
    with pytest.raises(NotImplementedError):
        Fitting().fit(None, None, train_end=pd.Timestamp("2020-01-01"))
    for cls in regime.RULE_REGIMES + (regime.Er24Regime,):
        m = cls()
        assert m.fit(bars, None, train_end=None) is m
        assert m.fit(bars.iloc[:100], None, train_end=pd.Timestamp("2015-01-01")) is m


# ---------------------------------------------------------------- 策略库（探索期）

def test_library_keys_and_lookbacks():
    keys = [c.key for c in library.STRATEGY_LIBRARY]
    assert len(keys) == len(set(keys)) == 23
    assert sum(c.selectable for c in library.STRATEGY_LIBRARY) == 22
    assert library.BASELINE.key == "ma_cross(fast=5,slow=15)"
    assert library.BASELINE.stop_k == 2.0 and library.BASELINE.take_k == 3.0
    for cfg in library.STRATEGY_LIBRARY:
        assert cfg.lookback >= 2 and cfg.strategy().exit_rules == cfg.exit_rules()
    assert library.StrategyConfig("donchian", {"entry_days": 20, "exit_days": 4}).lookback == 480 + 720 + 24
    assert library.StrategyConfig("bb_mr", {"n": 20, "k": 2.0}, time_stop=None).lookback == library.UNBOUNDED_STATE_LOOKBACK


@pytest.mark.parametrize("cfg", library.STRATEGY_LIBRARY, ids=lambda c: c.key)
def test_library_signals_do_not_depend_on_future(bars, cfg):
    full = library.direction(cfg, bars)
    assert np.array_equal(full[:T0 + 1], library.direction(cfg, bars.iloc[:T0 + 1]))
    assert np.array_equal(full[:T0 + 1], library.direction(cfg, perturb_after(bars, T0))[:T0 + 1])
    assert set(np.unique(full)) <= {-1, 0, 1}
    strat = cfg.strategy()
    sig = strat.generate_signals(bars, {})
    assert np.array_equal(sig.to_numpy(), full.astype("int64"))


def test_ma_cross_matches_reference_strategy(bars):
    ref = MaCrossATR()
    for fast, slow in ((5, 15), (10, 30)):
        mine = library.direction(library.StrategyConfig("ma_cross", {"fast": fast, "slow": slow}), bars)
        theirs = ref.generate_signals(bars, {"fast": fast, "slow": slow, "stop_loss_atr": 2.0,
                                             "take_profit_atr": 3.0}).to_numpy()
        assert np.array_equal(mine, theirs)


def test_donchian_matches_library_strategy(bars):
    theirs = DonchianBreakout()
    for ent, ex in ((10, 2), (20, 4), (40, 8)):
        mine = library.direction(library.StrategyConfig("donchian", {"entry_days": ent, "exit_days": ex}), bars)
        assert np.array_equal(mine, theirs.generate_signals(bars, {"entry_days": ent, "exit_days": ex}).to_numpy())


# ---------------------------------------------------------------- 首轮预注册的策略类

ROUND1 = (strategies.DonchianTrend, strategies.RangeMeanRevert, strategies.Er24Router,
          strategies.NoRouteMerge, strategies.HistMeanBaseline)
ROUTER_PARAMS = {"er_threshold": 0.35}


def params_for(cls) -> dict:
    return ROUTER_PARAMS if cls is strategies.Er24Router else {}


def fitted_baseline(frame, n_fit=9000):
    return strategies.HistMeanBaseline().with_model(strategies.HistMeanBaseline().fit(
        {"XAUUSD": frame.iloc[:n_fit]}, {"XAUUSD": None}, {}, train_end=frame["time"].iloc[n_fit],
        purge_bars=0))


@pytest.mark.parametrize("cls", ROUND1, ids=lambda c: c.__name__)
def test_round1_strategy_signals_do_not_depend_on_future(bars, long_bars, cls):
    frame = long_bars if cls is strategies.HistMeanBaseline else bars
    strat = cls() if cls is not strategies.HistMeanBaseline else fitted_baseline(frame)
    p = params_for(cls)
    full = strat.generate_signals(frame, p).to_numpy()
    assert np.array_equal(full[:T0 + 1], strat.generate_signals(frame.iloc[:T0 + 1], p).to_numpy())
    assert np.array_equal(full[:T0 + 1], strat.generate_signals(perturb_after(frame, T0), p).to_numpy()[:T0 + 1])
    assert set(np.unique(full)) <= {-1, 0, 1}
    assert static_scan(strat) == []                            # G0 的静态扫描对整个模块干净


def test_round1_unified_exits_volume_and_lookbacks():
    for cls in ROUND1:
        assert cls.exit_rules.stop_loss_atr == 2.0 and cls.exit_rules.take_profit_atr == 3.0
        assert cls.exit_rules.time_stop_bars is None and cls.exit_rules.reentry == "immediate"
        assert cls.required_data.timeframe == "H1" and cls.required_data.lookback_bars >= 1
    assert strategies.VOLUME_LOTS == 0.01 and strategies.ER_THRESHOLDS == (0.35, 0.50)
    # 两个交易族的回看都从定义推出：唐奇安 720 + 480 = 1200（声明多 24 根余量，裁决六 B1）；
    # 均值回归 96 + 20 − 1 = 115（声明多 3 根余量）；路由与合并取各成分最大值
    assert strategies.DONCHIAN_MAX_HOLD == 720 and strategies.DONCHIAN_ENTRY_BARS == 480
    assert strategies.DONCHIAN_LOOKBACK_BOUND == library.donchian_lookback_bound(480, 720) == 1200
    assert strategies.DONCHIAN_LOOKBACK == 1224
    assert strategies.MR_WINDOW_BARS == library.MR_MAX_HOLD_BARS == 96
    assert strategies.RANGE_LOOKBACK == 96 + 20 + 2
    assert strategies.RangeMeanRevert.required_data.lookback_bars == strategies.RANGE_LOOKBACK
    assert strategies.ROUTE_FEATURE_LOOKBACK == 124
    assert strategies.MERGE_LOOKBACK == max(strategies.DONCHIAN_LOOKBACK, strategies.RANGE_LOOKBACK,
                                            strategies.ROUTE_FEATURE_LOOKBACK) == strategies.DONCHIAN_LOOKBACK
    assert strategies.Er24Router.required_data.lookback_bars == strategies.MERGE_LOOKBACK
    assert strategies.NoRouteMerge.required_data.lookback_bars == strategies.MERGE_LOOKBACK
    assert strategies.HistMeanBaseline.required_data.lookback_bars == 1
    with pytest.raises(ValueError):
        strategies.Er24Router().validate_params({"er_threshold": 0.40})
    with pytest.raises(ValueError):
        strategies.Er24Router().validate_params({})


def test_router_routes_by_er24(bars):
    for thr in strategies.ER_THRESHOLDS:
        router = strategies.Er24Router().generate_signals(bars, {"er_threshold": thr}).to_numpy()
        lab = strategies.route_labels(bars, thr)
        trend = strategies.donchian_trend_values(bars)
        rng = strategies.range_mr_values(bars)
        expect = np.where(lab == 0, np.clip(trend, 0, 1),                 # 同方向：只做多
                          np.where(lab == 1, np.clip(trend, -1, 0),       # 同方向：只做空
                                   np.where(lab == 2, rng, 0)))           # 震荡 → 均值回归；flat → 0
        assert np.array_equal(router, expect.astype("int64"))
        assert np.array_equal(router[lab == 3], np.zeros(int((lab == 3).sum())))
    thr35 = strategies.Er24Router().generate_signals(bars, {"er_threshold": 0.35}).to_numpy()
    thr50 = strategies.Er24Router().generate_signals(bars, {"er_threshold": 0.50}).to_numpy()
    assert not np.array_equal(thr35, thr50)                             # 两个规格确实是两条策略


def test_no_route_merge_is_sign_of_the_sum(bars, monkeypatch):
    """评审 RS7：合并就是 sign(趋势 + 震荡)——同向一份、一方 0 取另一方、一多一空相抵为 0。"""
    trend = np.array([1, 1, -1, -1, 0, 1, 0, 0, -1], dtype="int64")
    rng = np.array([1, -1, -1, 1, 1, 0, 0, -1, 0], dtype="int64")
    monkeypatch.setattr(strategies, "donchian_trend_values", lambda b: trend)
    monkeypatch.setattr(strategies, "range_mr_values", lambda b: rng)
    merged = strategies.NoRouteMerge().generate_signals(bars.iloc[:9], {}).to_numpy()
    assert merged.tolist() == [1, 0, -1, 0, 1, 1, 0, -1, -1]           # 同向一份；冲突空仓；一方 0 取另一方
    assert np.array_equal(merged, np.sign(trend + rng).astype("int64"))


# ---------------------------------------------------------------- 均值回归：可证明的有限记忆（裁决五第 9 项）

def _bars_from_close(close, start="2020-01-01"):
    open_ = np.concatenate(([close[0]], close[:-1]))
    t = pd.date_range(start, periods=len(close), freq="h")
    return pd.DataFrame({"time": t, "open": open_, "high": np.maximum(open_, close) * 1.0005,
                         "low": np.minimum(open_, close) * 0.9995, "close": close})


def _window_mismatches(values_of, frame, lookback):
    full = values_of(frame)
    return [t for t in range(lookback - 1, len(frame))
            if values_of(frame.iloc[t - lookback + 1:t + 1])[-1] != full[t]], full


def test_mr_finite_window_survives_a_path_that_never_reverts():
    """超过 2,000 根、迟迟不回均值的合成路径：急跌触发 −2σ 支撑印之后价格阴跌（z 停在
    (−2, 0)，既无支撑印也无退出印）。全历史 vs 截窗（每根都比）逐位相同；信号在最后
    一根支撑印之后 96 根归零——这就是信号层的最长持有与确定性复位。"""
    n = 3000
    base = 1000.0 * np.exp(-0.0004 * np.arange(n))                      # 每根阴跌 0.04%（z ≈ −1.65：无印）
    close = base.copy()
    close[100:110] = base[99] * np.exp(-0.004 * np.arange(1, 11))       # 急跌 4%（z < −2 支撑印）
    close[110:] = close[109] * np.exp(-0.0004 * np.arange(1, n - 109))  # 之后从跌后的水平继续阴跌 0.04%
    frame = _bars_from_close(close)
    z = ((frame["close"] - frame["close"].rolling(20).mean()) / frame["close"].rolling(20).std()).to_numpy()
    assert (z[100:110] < -2).any() and not np.isnan(z[19:]).any()
    bad, full = _window_mismatches(strategies.range_mr_values, frame, strategies.RANGE_LOOKBACK)
    assert bad == [] and len(frame) - strategies.RANGE_LOOKBACK + 1 > 2000
    last_sup = int(np.flatnonzero(z < -2).max())
    assert 100 <= last_sup < 140 and (full[:100] == 0).all()
    assert (z[last_sup + 1:] > -2).all() and (z[last_sup + 1:] < 0).all()   # 之后既无支撑印也无退出印
    assert (full[last_sup + 1:last_sup + 96] == 1).all()                  # 支撑印之后持多……
    assert (full[last_sup + 96:] == 0).all()                              # ……最多 95 根，之后归零
    # 单边不回头、且 z 一直在 (−2, 0) 之外的路径同样成立：全历史与截窗一致
    mono = _bars_from_close(1000.0 * np.exp(-0.002 * np.arange(3000)))
    assert _window_mismatches(strategies.range_mr_values, mono, strategies.RANGE_LOOKBACK)[0] == []
    # σ20 = 0（20 根收盘价全同）→ 无印，不除零
    flat = _bars_from_close(np.r_[np.full(60, 1000.0), np.full(60, 1000.0)])
    assert (strategies.range_mr_values(flat) == 0).all()


def test_mr_finite_window_equals_its_definition_and_reentry_semantics():
    """目标 = 最近 96 根里有支撑印且其后无退出印；退出印之后只有新的支撑印才再入场；
    没有退出印时新的支撑印重新锚定最长持有。直接在印序列上核对（与价格无关的定义）。"""
    n = 400
    sup_l = np.zeros(n, bool); ex_l = np.zeros(n, bool)
    sup_l[100] = True                 # 支撑 → 持多
    ex_l[130] = True                  # 退出 → 归零
    sup_l[160] = sup_l[250] = True    # 新支撑 → 再入场；250 的支撑重新锚定
    out = library.window_target(sup_l, ex_l, np.zeros(n, bool), np.zeros(n, bool), 96)
    assert (out[100:130] == 1).all() and (out[130:160] == 0).all()
    assert (out[160:256] == 1).all() and (out[256:346] == 1).all()     # 160 + 96 = 256 本该归零，被 250 锚到 346
    assert out[345] == 1 and out[346] == 0 and (out[346:] == 0).all()   # 250 + 96 = 346 归零
    sup_s = np.zeros(n, bool); ex_s = np.zeros(n, bool)
    sup_s[200] = True                 # 空头支撑印同时是多头退出印（z 过零）；250 的多头支撑印又是空头退出印
    out2 = library.window_target(sup_l, ex_l | sup_s, sup_s, ex_s | sup_l, 96)
    assert out2[100] == 1 and out2[130] == 0 and out2[199] == 1 and out2[200] == -1 and out2[249] == -1
    assert out2[250] == 1 and out2[345] == 1 and out2[346] == 0
    same = library.window_target(np.ones(n, bool), np.zeros(n, bool), np.ones(n, bool), np.zeros(n, bool), 96)
    assert (same == 0).all()          # 同一根上多空支撑同时出现（真实 z 做不到）→ 不取边
    with pytest.raises(ValueError):
        library.window_target(sup_l, ex_l, sup_s, ex_s, 0)
    with pytest.raises(ValueError):
        library.bb_mr_window(pd.Series(np.ones(50)), 20, 2.0, 0)
    with pytest.raises(ValueError):
        library.bb_mr_window(pd.Series(np.ones(50)), 20, 0.0)


def test_state_machine_with_a_timer_has_no_finite_memory_bound():
    """反例（说明为什么不沿用状态机）：支撑印每 50 根一次、没有退出印、时间止损 96。
    带持有计时的状态机在截窗重算时与全历史不一致——把窗口从 300 根放大到 1000 根，
    不一致的位置只是跟着窗口末端走（任意远处都会出现）；有限窗定义在同样的印序列上
    每一根都一致。"""
    n = 1300
    sup = np.zeros(n, bool)
    sup[::50] = True
    ex = np.zeros(n, bool)
    full_sm = library._mean_reversion(sup, ex, ex, ex, 96)
    full_w = library.window_target(sup, ex, ex, ex, 96)
    for L in (300, 1000):
        sm_bad = [t for t in range(L - 1, n) if library._mean_reversion(
            sup[t - L + 1:t + 1], ex[t - L + 1:t + 1], ex[t - L + 1:t + 1], ex[t - L + 1:t + 1], 96)[-1] != full_sm[t]]
        w_bad = [t for t in range(L - 1, n) if library.window_target(
            sup[t - L + 1:t + 1], ex[t - L + 1:t + 1], ex[t - L + 1:t + 1], ex[t - L + 1:t + 1], 96)[-1] != full_w[t]]
        assert sm_bad and max(sm_bad) >= L + 40 and w_bad == []
    # 不带时间止损的状态机更糟：只有开头一次支撑印、之后不回头 → 全历史一直持多，
    # 截窗（窗里没有支撑印）重算为 0——任何回看长度都救不了
    sup1 = np.zeros(n, bool)
    sup1[0] = True
    assert library._mean_reversion(sup1, ex, ex, ex, None)[-1] == 1
    assert library._mean_reversion(sup1[300:400], ex[300:400], ex[300:400], ex[300:400], None)[-1] == 0


def test_donchian_prints_are_right_shifted_and_imply_the_opposite_exit():
    """印只看该根及之前 entry_n 根 bar（通道右移一根）；蕴含关系：BS ⟹ XL、BL ⟹ XS、
    XL ⟹ ¬BL、XS ⟹ ¬BS；BL 与 XL 不可能在同一根。"""
    rng = np.random.default_rng(12)
    close = 1000.0 * np.exp(np.cumsum(rng.normal(0.0, 0.004, 3000)))
    frame = _bars_from_close(close)
    frame["high"] = frame[["open", "close"]].max(axis=1) * 1.002
    frame["low"] = frame[["open", "close"]].min(axis=1) * 0.998
    bl, bs, xl, xs = library.donchian_prints(frame, 480, 96)
    hi, lo, c = (frame[k].to_numpy() for k in ("high", "low", "close"))
    assert not bl[:480].any() and not xl[:96].any()               # 预热期无印
    for t in (1000, 1500, 2200, 2999):
        assert bl[t] == (c[t] > hi[t - 480:t].max()) and bs[t] == (c[t] < lo[t - 480:t].min())
        assert xl[t] == (c[t] < lo[t - 96:t].min()) and xs[t] == (c[t] > hi[t - 96:t].max())
    assert (bs <= xl).all() and (bl <= xs).all() and not (xl & bl).any() and not (xs & bs).any()
    assert bl.any() and bs.any() and xl.any() and xs.any()
    with pytest.raises(ValueError):
        library.donchian_prints(frame, 96, 480)


def test_donchian_window_definition_timer_reset_priority_and_reentry():
    """裁决六 B1 的事前定义（在印序列上核对）：计时起点 = 最近一根突破印；出场印即复位；
    满窗（720 根）也复位；持有期间新的突破印重新锚定；再入只认新的突破印；同一根上 BL 兼 XS
    （空头归零、多头建立），目标恒在 {−1, 0, +1}。"""
    n = 2000
    bl, bs, xl, xs = (np.zeros(n, bool) for _ in range(4))
    bl[100] = True                      # 做多
    out = library.trend_target(bl, xl, bs, xs, 720)
    assert (out[100:819] == 1).all() and (out[820:] == 0).all()     # 100 + 720 = 820 超时归零
    assert (out[:100] == 0).all()
    xl[300] = True                      # 出场印 → 复位
    out = library.trend_target(bl, xl, bs, xs, 720)
    assert (out[100:300] == 1).all() and (out[300:] == 0).all()
    bl[400] = True                      # 再入：新的突破印
    out = library.trend_target(bl, xl, bs, xs, 720)
    assert (out[300:400] == 0).all() and (out[400:1120] == 1).all() and out[1120] == 0
    bl[700] = True                      # 持有期间再突破 → 重新锚定到 700 + 720 = 1420
    out = library.trend_target(bl, xl, bs, xs, 720)
    assert (out[400:1420] == 1).all() and out[1420] == 0
    # 同一根：向上突破兼空头出场 → 目标从 −1 翻到 +1
    bl2, bs2, xl2, xs2 = (np.zeros(n, bool) for _ in range(4))
    bs2[500] = True                     # 做空（向下突破兼多头出场）
    bl2[900] = True
    out2 = library.trend_target(bl2, xl2 | bs2, bs2, xs2 | bl2, 720)
    assert (out2[500:900] == -1).all() and (out2[900:1620] == 1).all() and out2[1620] == 0
    # 只有 XL（跌破 96 根低点、没有向下突破）→ 多头出场、空头不受影响
    xl3 = np.zeros(n, bool); xl3[300] = True
    out3 = library.trend_target(np.zeros(n, bool), xl3, bs2, xs2, 720)
    assert (out3[500:900] == -1).all() and (out3[300:500] == 0).all()
    assert set(np.unique(out)) <= {-1, 0, 1} and set(np.unique(out2)) <= {-1, 0, 1}
    with pytest.raises(ValueError):
        library.trend_target(bl, xl, bs, xs, 0)


def test_donchian_lookback_bound_is_tight():
    """从定义推出的界：目标只依赖最近 window + entry_n 根 bar。突破印恰在 t−719（窗里最早一根）
    时，window + entry_n = 1200 根重算与全历史相同；1199 根重算不同（那一根突破印需要再往前
    480 根才算得出来）。"""
    rng = np.random.default_rng(3)
    n = 3000
    close = 1000.0 * np.exp(np.cumsum(rng.normal(0.0, 0.003, n)))
    frame = _bars_from_close(close)
    frame["high"] = frame[["open", "close"]].max(axis=1) * 1.001
    frame["low"] = frame[["open", "close"]].min(axis=1) * 0.999
    full = strategies.donchian_trend_values(frame)
    entry, window = strategies.DONCHIAN_ENTRY_BARS, strategies.DONCHIAN_MAX_HOLD
    # 找一个位置 t：t−719 是突破印而之后没有多头出场印（构造：直接在印上验证界的紧性）
    bl, bs, xl, xs = library.donchian_prints(frame, entry, 96)
    bound = library.donchian_lookback_bound(entry, window)
    assert bound == 1200 and strategies.DONCHIAN_LOOKBACK >= bound
    # 等价性：用最近 bound 根 bar 重算的印与目标 == 全历史（印是右移的滚动极值，天然窗内）
    pos = list(range(bound - 1 + entry, n, 25))
    bad = [t for t in pos if strategies.donchian_trend_values(frame.iloc[t - bound + 1:t + 1])[-1] != full[t]]
    assert bad == []
    # 紧性：在印序列上，突破印落在 t−719 时，只给 719 根印（丢了那一根）结果不同
    bl2 = np.zeros(2000, bool); bl2[1000] = True
    t = 1000 + 719
    assert library.trend_target(bl2, np.zeros(2000, bool), np.zeros(2000, bool), np.zeros(2000, bool), 720)[t] == 1
    assert library.trend_target(bl2[t - 718:t + 1], np.zeros(719, bool), np.zeros(719, bool), np.zeros(719, bool), 720)[-1] == 0


def test_donchian_finite_window_is_invariant_on_the_strong_trend_path():
    """裁决六 B1：用已揭示问题的强趋势合成路径（彩排库 B，第三轮评审在这里实测到状态机版
    trend_only 1/100、换种子 3/12 不过）检验——单族、两个路由阈值、无路由对照，每个抽样位置
    截窗重算与全历史逐位相同；G0（截断 + 窗口不变性 + 连续 500 根 + 静态扫描）按固定种子通过。"""
    from mt5quant.research.iterate import synthetic
    from mt5quant.validation.lookahead import run_g0
    times = synthetic.synth_times()
    frame = synthetic.synth_bars_regimed(times, seed=synthetic.REHEARSAL_SEED)
    frame = frame[(pd.to_datetime(frame["time"]) >= pd.Timestamp("2017-01-01"))
                  & (pd.to_datetime(frame["time"]) < pd.Timestamp("2023-10-24"))].reset_index(drop=True)
    L = strategies.DONCHIAN_LOOKBACK
    users = {
        "trend_only": (strategies.DonchianTrend(), {}),
        "no_route": (strategies.NoRouteMerge(), {}),
        "route_er035": (strategies.Er24Router(), {"er_threshold": 0.35}),
        "route_er050": (strategies.Er24Router(), {"er_threshold": 0.50}),
    }
    pos = list(range(L - 1, len(frame), 50))
    for name, (strat, p) in users.items():
        full = strat.generate_signals(frame, p).to_numpy()
        bad = [t for t in pos if strat.generate_signals(frame.iloc[t - L + 1:t + 1], p).to_numpy()[-1] != full[t]]
        assert bad == [], (name, bad[:5])
        assert (full != 0).any()                                         # 路径上确实有仓位
        g0 = run_g0(strat, frame, p, probes=100, card_id=name)
        assert g0["passed"] is True, (name, g0["window_violations"][:5], g0["static_findings"])
    # 反例仍在：旧的状态机（B1 同式）在同一条路径上截窗重算不一致——这就是换定义的理由
    full_sm = library.donchian_signal(frame, 480, 96)
    bad_sm = [t for t in pos if library.donchian_signal(frame.iloc[t - L + 1:t + 1], 480, 96)[-1] != full_sm[t]]
    assert bad_sm, "状态机版应在这条路径上暴露不一致"


def test_g0_passes_for_all_three_users_of_the_mr_signal():
    from mt5quant.validation.lookahead import run_g0
    rng = np.random.default_rng(9)
    close = 1000.0 * np.exp(np.cumsum(rng.normal(0.0, 0.002, 5000)))
    frame = _bars_from_close(close)
    for strat, p in ((strategies.RangeMeanRevert(), {}), (strategies.NoRouteMerge(), {}),
                     (strategies.Er24Router(), ROUTER_PARAMS)):
        g0 = run_g0(strat, frame, p, probes=100, card_id="mr-test")
        assert g0["passed"] is True, (type(strat).__name__, g0["window_violations"][:5], g0["static_findings"])


# ---------------------------------------------------------------- 历史均值基准（第 7 槽；裁决五第 4 项）

def test_hist_mean_baseline_definition_monthly_mean_and_direction(long_bars, monkeypatch):
    bars = long_bars
    base = strategies.HistMeanBaseline()
    assert base.fittable is True and base.model is None
    with pytest.raises(RuntimeError, match="没有拟合方向"):
        base.generate_signals(bars, {})
    with pytest.raises(ValueError, match="train_end"):
        base.fit({"XAUUSD": bars}, {"XAUUSD": None}, {}, train_end=None, purge_bars=0)
    cut = 12000                                                   # 约 22 个月：≥ 18 个完整月
    train_end = bars["time"].iloc[cut]
    seen_max = []                                                 # 拟合交给月收益表的 bar 最晚到哪
    real_mr = strategies.monthly_returns
    monkeypatch.setattr(strategies, "monthly_returns", lambda frame, **kw: (
        seen_max.append(pd.to_datetime(frame["time"]).max()), real_mr(frame, **kw))[1])
    model = base.fit({"XAUUSD": bars}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
    assert seen_max == [bars["time"].iloc[cut - 1]]                # 掩码在窗口过滤之前就生效
    assert model["definition"].startswith("arith_mean_of_complete_nonoverlapping_monthly")
    assert model["train_end"] == train_end.isoformat() and model["reason"] == "ok"
    assert model["train_months"] == model["calendar_months"] == 24 and model["months_with_bars"] <= 24
    assert model["min_months"] <= model["n_months"] <= 24
    # 独立重算：训练窗内完整月简单收益的算术均值，按符号定方向
    monkeypatch.setattr(strategies, "monthly_returns", real_mr)
    table = strategies.monthly_returns(bars.iloc[:cut])
    complete = table[table["complete"]]
    assert model["n_months"] == len(complete) == 22 and model["months_with_bars"] == 23
    # T240 项 2：按 [start_month, end_month) 枚举——窗前整月无 bar 的月也进缺月表（no_bars）
    assert model["n_months"] + len(model["missing_months"]) == model["calendar_months"] == 24
    assert [(m["reason"], m["bars"]) for m in model["missing_months"]] == [("no_bars", 0), ("no_anchor", 480)]
    assert model["mean_monthly_return"] == pytest.approx(float(np.sum(complete["ret"]) / len(complete)))
    assert model["direction"] == int(np.sign(model["mean_monthly_return"]))
    # 改掉训练窗之后的行情：拟合结果不变（只用 time < train_end 的 bar）
    later = bars.copy()
    later.loc[cut:, ["open", "high", "low", "close"]] *= 1.5
    again = base.fit({"XAUUSD": later}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
    assert again == model
    fitted = base.with_model(model)
    assert fitted is not base and base.model is None                 # 不改自身
    sig = fitted.generate_signals(bars, {}).to_numpy()
    t = pd.to_datetime(bars["time"])
    assert (sig[t < train_end] == 0).all()                           # 测试窗首根之前不出方向
    assert (sig[t >= train_end] == model["direction"]).all()          # 之后恒定


def test_hist_mean_month_rules_anchor_slice_end_thin():
    """历史均值基准的三条月规则（评审 TS4 / 变异 DF8、DF9、DF10 存活处）：月初锚须落在上一个
    日历月内；切片末月的月末判据（最后一根离下月 1 日不超过 3 天才算走完）；薄月（bar 数不足
    窗内中位数的 50%）不算完整。"""
    times = pd.date_range("2023-01-01", "2023-07-31 23:00", freq="h")
    months = pd.Series(times).dt.to_period("M")
    k = pd.factorize(months)[0]
    close = 1.01 ** k                                                 # 每个月比上个月高 1%（月内持平）
    frame = pd.DataFrame({"time": times, "close": close})
    table = strategies.monthly_returns(frame).set_index("month")
    assert table.index[0] == pd.Timestamp("2023-01-01") and len(table) == 7
    assert table.loc[pd.Timestamp("2023-01-01"), "incomplete_reason"] == "no_anchor"   # 首月没有月初锚
    assert not table.loc[pd.Timestamp("2023-01-01"), "complete"]
    assert table["complete"].iloc[1:].all()                           # 末月已走完：最后一根离 8 月 1 日 1 小时
    assert table["ret"].iloc[1:].tolist() == pytest.approx([0.01] * 6)   # 月末锚 / 月初锚 − 1
    # 月末判据：切片止于 7 月 29 日 00:00（离 8 月 1 日恰 3 天）→ 走完；止于 7 月 28 日 23:00 → 没走完
    end_july = pd.Timestamp("2023-08-01")
    closed = strategies.monthly_returns(frame[pd.Series(times) < end_july - pd.Timedelta(days=3) + pd.Timedelta(hours=1)])
    assert pd.Timestamp(closed["month"].iloc[-1]) == pd.Timestamp("2023-07-01")
    assert bool(closed["complete"].iloc[-1]) and pd.isna(closed["incomplete_reason"].iloc[-1])   # 最后一根 7/29 00:00：恰 3 天
    open_ = strategies.monthly_returns(frame[pd.Series(times) < end_july - pd.Timedelta(days=3)])
    assert not bool(open_["complete"].iloc[-1]) and open_["incomplete_reason"].iloc[-1] == "month_not_closed"   # 3 天 1 小时
    partial = strategies.monthly_returns(frame[pd.Series(times) < pd.Timestamp("2023-07-15")])
    assert partial["incomplete_reason"].iloc[-1] == "month_not_closed" and partial["complete"].iloc[1:-1].all()
    assert strategies.HIST_MEAN_MONTH_END_TOLERANCE == pd.Timedelta(days=3)
    # 缺月：4 月一根 bar 都没有 → 该月列为缺（0 根、不补零）；5 月的月初锚落在 3 月（不是上一个
    # 日历月）→ 5 月记 anchor_not_in_previous_month；完整月 = 2、3、6、7 月
    gap = strategies.monthly_returns(frame[~months.eq(pd.Period("2023-04")).to_numpy()]).set_index("month")
    assert gap.loc[pd.Timestamp("2023-04-01"), "bars"] == 0
    assert gap.loc[pd.Timestamp("2023-04-01"), "incomplete_reason"] == "no_bars"
    assert gap.loc[pd.Timestamp("2023-05-01"), "incomplete_reason"] == "anchor_not_in_previous_month"
    assert int(gap["complete"].sum()) == 4 and np.isnan(gap.loc[pd.Timestamp("2023-05-01"), "ret"])
    # 薄月：5 月只剩 20% 的 bar → 记 thin_month（有收益但不完整；≥ 中位数 × 50% 才算完整）
    thin = frame[(~months.eq(pd.Period("2023-05")).to_numpy()) | (np.arange(len(times)) % 5 == 0)]
    tt = strategies.monthly_returns(thin).set_index("month")
    assert tt.loc[pd.Timestamp("2023-05-01"), "incomplete_reason"] == "thin_month"
    assert not bool(tt.loc[pd.Timestamp("2023-05-01"), "complete"]) and bool(tt.loc[pd.Timestamp("2023-06-01"), "complete"])
    assert tt.loc[pd.Timestamp("2023-05-01"), "ret"] == pytest.approx(0.01)       # 薄月有收益、但不进均值
    assert set(strategies.INCOMPLETE_REASONS) == {
        "no_anchor", "no_bars", "anchor_not_in_previous_month", "month_not_closed", "thin_month"}
    assert len(strategies.monthly_returns(frame.iloc[0:0])) == 0


def _monthly_frame(counts, start="2021-01-01", monthly_ret=0.01):
    """按给定的每月 bar 数造帧：每月的 bar 在月内均匀分布（月初锚 = 上月最后一根，离本月 1 日
    不到 3 天）；月与月之间价位按 monthly_ret 递增。"""
    times, close = [], []
    price = 100.0
    for i, n_bars in enumerate(counts):
        m = pd.Timestamp(start) + pd.DateOffset(months=i)
        m_next = pd.Timestamp(start) + pd.DateOffset(months=i + 1)
        span = (m_next - m) / (n_bars + 1)
        times += list(m + span * (np.arange(n_bars) + 1))
        close += [price * (1 + monthly_ret) ** i] * n_bars
    return pd.DataFrame({"time": pd.to_datetime(times), "close": np.asarray(close, dtype="float64")})


def test_hist_mean_coverage_median_ignores_the_anchor_month():
    """裁决六 B4：训练窗之前只带一根锚的那个月（第 25 个月）不参与 50% 覆盖门槛的中位数。
    构造：窗内 24 个月，12 个月 100 根、11 个月 60 根、1 个月 35 根；窗前一个月只有 1 根（锚）。
    只用窗内有 bar 的月：中位数 = (60+100)/2 = 80 → 门槛 40 → 35 根是薄月；
    若把 1 根的锚月也算进去：中位数 = 60 → 门槛 30 → 35 根会被当成完整。"""
    counts = [1] + [100 if i % 2 == 0 else 60 for i in range(24)]
    counts[10] = 35                                                     # 把一个 60 根的月换成 35 根
    frame = _monthly_frame(counts)
    window = (pd.Timestamp("2021-02-01"), pd.Timestamp("2023-02-01"))   # 24 个日历月
    table = strategies.monthly_returns(frame, window=window).set_index("month")
    assert len(table) == 24 and pd.Timestamp("2021-01-01") not in table.index        # 锚月在窗外
    thin_month = table[table["bars"] == 35].index[0]
    assert table.loc[thin_month, "incomplete_reason"] == "thin_month"     # 锚月不进中位数 → 35 < 40
    assert int(table["complete"].sum()) == 23
    # 不给窗（锚月参与中位数）时同一份切片的 35 根月不是薄月——证明差异正来自第 25 个月
    no_window = strategies.monthly_returns(frame).set_index("month")
    assert pd.isna(no_window.loc[thin_month, "incomplete_reason"]) and no_window.loc[thin_month, "bars"] == 35
    # fit：窗前那一根只给首月定价；months_with_bars 数的是窗内有 bar 的月（24），calendar_months = 24
    base = strategies.HistMeanBaseline()
    train_end = pd.Timestamp("2023-02-01")
    model = base.fit({"XAUUSD": frame}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
    assert model["calendar_months"] == 24 and model["months_with_bars"] == 24 and model["n_months"] == 23
    assert [(m["month"], m["reason"]) for m in model["missing_months"]] == [(thin_month.isoformat(), "thin_month")]
    # 均值只用 23 个完整月：薄月不进均值
    assert model["mean_monthly_return"] == pytest.approx(0.01) and model["direction"] == 1


def test_hist_mean_reports_missing_months_per_fold(long_bars):
    """裁决六 B4：逐折报有效月数与缺月原因；训练窗之外的月不进窗口、不进缺月清单、不进中位数。"""
    bars = long_bars
    base = strategies.HistMeanBaseline()
    cut = 12000
    model = base.fit({"XAUUSD": bars.iloc[:cut]}, {"XAUUSD": None}, {}, train_end=bars["time"].iloc[cut], purge_bars=0)
    assert model["calendar_months"] == 24 and model["months_with_bars"] == 23 and model["n_months"] == 22
    # T240 项 2：有效月数 + 逐月缺失原因条数 = 24（窗前整月无 bar 的 2013-12 也进表）
    assert model["n_months"] + len(model["missing_months"]) == 24
    assert [m["reason"] for m in model["missing_months"]] == ["no_bars", "no_anchor"]   # 2013-12 无 bar；2014-01 无锚
    # 窗前多带 6 个月（每月只有 5 根，若混进中位数会把门槛拉到 30、让 35 根的月冒充完整）：都在
    # 训练窗之外 → 不进窗口、不进缺月清单、不进中位数
    counts = [5] * 6 + [100 if i % 2 == 0 else 60 for i in range(24)]
    counts[6 + 9] = 35
    frame = _monthly_frame(counts)
    train_end = pd.Timestamp("2021-01-01") + pd.DateOffset(months=30)
    m2 = base.fit({"XAUUSD": frame}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
    assert m2["calendar_months"] == 24 and m2["months_with_bars"] == 24 and m2["n_months"] == 23
    assert [x["reason"] for x in m2["missing_months"]] == ["thin_month"] and m2["missing_months"][0]["bars"] == 35


def test_hist_mean_baseline_goes_flat_when_months_are_insufficient_or_mean_is_zero(long_bars):
    bars = long_bars
    base = strategies.HistMeanBaseline()
    model = base.fit({"XAUUSD": bars.iloc[:4000]}, {"XAUUSD": None}, {},       # 不到 18 个月
                     train_end=bars["time"].iloc[4000], purge_bars=0)
    assert model["direction"] == 0 and model["mean_monthly_return"] is None
    assert model["reason"].startswith("insufficient_months")
    assert (base.with_model(model).generate_signals(bars, {}).to_numpy() == 0).all()   # 该折整段空仓
    flat_bars = bars.copy()                                                      # 均值恰为零 → 空仓
    flat_bars["close"] = 1000.0
    zero = base.fit({"XAUUSD": flat_bars.iloc[:12000]}, {"XAUUSD": None}, {},
                    train_end=flat_bars["time"].iloc[12000], purge_bars=0)
    assert zero["direction"] == 0 and zero["mean_monthly_return"] == 0.0 and zero["reason"] == "ok"


# ---------------------------------------------------------------- T240 项 2：缺月表按 [start_month, end_month) 枚举

def test_hist_mean_missing_table_enumerates_window_tail_month():
    """T240 项 2：训练窗末尾整月无 bar 时该月仍要出现在月表里（reason=no_bars）——
    有效月数 + 逐月缺失原因条数 = 24。旧实现从实际首末 bar 枚举，窗尾整月无 bar 的月进不了表。"""
    import numpy as np
    # 2021-01-01 → 2022-12-01 为 24 个日历月窗口；bar 只到 2022-11-30（窗尾 2022-12 整月无 bar），
    # cutoff = 2023-01-01（train_end 所在月 = 2023-01，窗口 = [2021-01, 2023-01)）
    times, close = [], []
    price = 100.0
    for i in range(24):
        m = pd.Timestamp("2021-01-01") + pd.DateOffset(months=i)
        if i == 23:
            continue                                   # 窗尾月（2022-12）整月无 bar
        span = (m + pd.DateOffset(months=1) - m) / 30
        times += list(m + span * (np.arange(30) + 0.5))
        close += [price * 1.01 ** i] * 30
    times += list(pd.date_range(pd.Timestamp("2022-11-15"), periods=5, freq="D"))
    close += [100.0 * 1.01 ** 22] * 5
    frame = pd.DataFrame({"time": pd.to_datetime(sorted(times)), "close": np.asarray(sorted(close))})

    from mt5quant.research.iterate.strategies import HIST_MEAN_TRAIN_MONTHS, monthly_returns
    start = pd.Timestamp("2021-01-01")
    end = start + pd.DateOffset(months=HIST_MEAN_TRAIN_MONTHS)
    table = monthly_returns(frame, window=(start, end)).set_index("month")
    assert len(table) == 24 and pd.Timestamp("2022-12-01") in table.index
    assert table.loc[pd.Timestamp("2022-12-01"), "incomplete_reason"] == "no_bars"
    n_complete = int(table["complete"].sum())
    n_missing = int(table["incomplete_reason"].notna().sum())
    assert n_complete + n_missing == 24
    # fit：n_months + len(missing_months) == months_in_window == 24（窗尾整月缺失可对满 24 项）
    base = strategies.HistMeanBaseline()
    model = base.fit({"XAUUSD": frame}, {"XAUUSD": None}, {},
                     train_end=pd.Timestamp("2023-01-01"), purge_bars=0)
    assert model["calendar_months"] == 24
    assert model["n_months"] + len(model["missing_months"]) == 24
    assert any(m["reason"] == "no_bars" and m["month"].startswith("2022-12")
               for m in model["missing_months"])

