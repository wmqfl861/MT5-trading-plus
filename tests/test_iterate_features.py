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
    # 均值回归的回看是可证明的上界：window + n − 1（声明多 2 根余量）；路由与合并取各成分最大值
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


def test_donchian_lookback_is_empirical_not_proven_on_a_strong_trend_path():
    """如实记录（预注册草案 §4、§9-2）：唐奇安状态机声明的 1224 根回看是经验口径。在彩排用的
    强趋势合成路径上（时间止损会生效），截窗重算与全历史在少数位置不一致；因果性（截断检查）
    不受影响。这里只钉住"已知局限确实存在"，不是接受它——是否改成有限窗定义由裁决定。"""
    from mt5quant.research.iterate import synthetic
    from mt5quant.validation.lookahead import check_no_lookahead
    times = synthetic.synth_times()
    frame = synthetic.synth_bars_regimed(times, seed=synthetic.REHEARSAL_SEED)
    frame = frame[(pd.to_datetime(frame["time"]) >= pd.Timestamp("2017-01-01"))
                  & (pd.to_datetime(frame["time"]) < pd.Timestamp("2023-10-24"))].reset_index(drop=True)
    strat = strategies.DonchianTrend()
    L = strategies.DONCHIAN_LOOKBACK
    full = strategies.donchian_trend_values(frame)
    positions = list(range(L - 1, len(frame), 50))
    mism = [t for t in positions if strategies.donchian_trend_values(frame.iloc[t - L + 1:t + 1])[-1] != full[t]]
    assert 0 < len(mism) <= 0.05 * len(positions)                 # 少数位置不一致：回看声明不是可证明的上界
    assert check_no_lookahead(strat, frame, params={}, probe_points=30) == []   # 因果性不受影响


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
    assert model["train_months"] == 24 and model["months_in_window"] <= 24
    assert model["min_months"] <= model["n_months"] <= 24
    # 独立重算：训练窗内完整月简单收益的算术均值，按符号定方向
    monkeypatch.setattr(strategies, "monthly_returns", real_mr)
    table = strategies.monthly_returns(bars.iloc[:cut])
    complete = table[table["complete"]]
    assert model["n_months"] == len(complete) == 22 and model["months_in_window"] == 23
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


def test_monthly_returns_rules_for_boundaries_missing_and_thin_months():
    times = pd.date_range("2023-01-01", "2023-07-31 23:00", freq="h")
    months = pd.Series(times).dt.to_period("M")
    k = months.cat.codes.to_numpy() if hasattr(months, "cat") else pd.factorize(months)[0]
    close = 1.01 ** k                                                 # 每个月比上个月高 1%（月内持平）
    frame = pd.DataFrame({"time": times, "close": close})
    table = strategies.monthly_returns(frame)
    assert table["month"].iloc[0] == pd.Timestamp("2023-01-01") and len(table) == 7
    assert not table["complete"].iloc[0] and np.isnan(table["ret"].iloc[0])   # 首月没有月初锚 → 缺
    assert table["complete"].iloc[1:].all()                           # 末月已走完（最后一根离 8 月 1 日 1 小时）
    assert table["ret"].iloc[1:].tolist() == pytest.approx([0.01] * 6)   # 月末锚 / 月初锚 − 1
    # 缺月：4 月一根 bar 都没有 → 该月列为缺（0 根、不补零）；5 月的月初锚落在 3 月（不是上一个
    # 日历月）→ 5 月也记缺；完整月 = 2、3、6、7 月
    gap = strategies.monthly_returns(frame[~months.eq(pd.Period("2023-04")).to_numpy()]).set_index("month")
    assert gap.loc[pd.Timestamp("2023-04-01"), "bars"] == 0 and not bool(gap.loc[pd.Timestamp("2023-04-01"), "complete"])
    assert not bool(gap.loc[pd.Timestamp("2023-05-01"), "complete"]) and int(gap["complete"].sum()) == 4
    # 薄月：5 月只剩 20% 的 bar → 缺（≥ 中位数 × 50% 才算完整）
    thin = frame[(~months.eq(pd.Period("2023-05")).to_numpy()) | (np.arange(len(times)) % 5 == 0)]
    tt = strategies.monthly_returns(thin).set_index("month")
    assert not bool(tt.loc[pd.Timestamp("2023-05-01"), "complete"]) and bool(tt.loc[pd.Timestamp("2023-06-01"), "complete"])
    # 没走完的末月：只到月中 → 缺
    partial = strategies.monthly_returns(frame[pd.Series(times) < pd.Timestamp("2023-07-15")])
    assert not partial["complete"].iloc[-1] and partial["complete"].iloc[1:-1].all()
    assert len(strategies.monthly_returns(frame.iloc[0:0])) == 0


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
