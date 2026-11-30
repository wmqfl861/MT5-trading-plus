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


@pytest.mark.parametrize("cls", ROUND1, ids=lambda c: c.__name__)
def test_round1_strategy_signals_do_not_depend_on_future(bars, long_bars, cls):
    frame = long_bars if cls is strategies.HistMeanBaseline else bars
    strat = cls() if cls is not strategies.HistMeanBaseline else cls().with_model(
        cls().fit({"XAUUSD": frame.iloc[:9000]}, {"XAUUSD": None}, {},
                  train_end=frame["time"].iloc[8999], purge_bars=0))
    p = params_for(cls)
    full = strat.generate_signals(frame, p).to_numpy()
    assert np.array_equal(full[:T0 + 1], strat.generate_signals(frame.iloc[:T0 + 1], p).to_numpy())
    assert np.array_equal(full[:T0 + 1], strat.generate_signals(perturb_after(frame, T0), p).to_numpy()[:T0 + 1])
    assert set(np.unique(full)) <= {-1, 0, 1}
    assert static_scan(strat) == []                            # G0 的静态扫描对整个模块干净


def test_round1_unified_exits_and_volume():
    for cls in ROUND1:
        assert cls.exit_rules.stop_loss_atr == 2.0 and cls.exit_rules.take_profit_atr == 3.0
        assert cls.exit_rules.time_stop_bars is None
        assert cls.required_data.timeframe == "H1" and cls.required_data.lookback_bars > 24
    assert strategies.VOLUME_LOTS == 0.01 and strategies.ER_THRESHOLDS == (0.35, 0.50)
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


def test_no_route_merge_rules(bars, monkeypatch):
    trend = np.array([1, 1, -1, -1, 0, 1, 0, 0, -1], dtype="int64")
    rng = np.array([1, -1, -1, 1, 1, 0, 0, -1, 0], dtype="int64")
    monkeypatch.setattr(strategies, "donchian_trend_values", lambda b: trend)
    monkeypatch.setattr(strategies, "range_mr_values", lambda b: rng)
    merged = strategies.NoRouteMerge().generate_signals(bars.iloc[:9], {}).to_numpy()
    assert merged.tolist() == [1, 0, -1, 0, 1, 1, 0, -1, -1]           # 同向一份；冲突空仓；一方 0 取另一方


def test_hist_mean_baseline_fits_only_on_training_window(long_bars):
    bars = long_bars
    base = strategies.HistMeanBaseline()
    assert base.fittable is True and base.model is None
    with pytest.raises(RuntimeError, match="没有拟合基准"):
        base.generate_signals(bars, {})
    with pytest.raises(ValueError, match="train_end"):
        base.fit({"XAUUSD": bars}, {"XAUUSD": None}, {}, train_end=None, purge_bars=0)
    train_end = bars["time"].iloc[9000]
    model = base.fit({"XAUUSD": bars}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
    assert model["train_end"] == train_end.isoformat() and model["n"] > 2000
    # 改掉训练窗之后的行情：拟合结果不变（只用 time < train_end 的 bar）
    later = bars.copy()
    later.loc[9000:, ["open", "high", "low", "close"]] *= 1.5
    again = base.fit({"XAUUSD": later}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
    assert again["mean_r"] == model["mean_r"]
    fitted = base.with_model(model)
    assert fitted is not base and base.model is None                 # 不改自身
    r = strategies.HistMeanBaseline.trailing_return(bars).to_numpy()
    expect = np.where(np.isnan(r), 0, np.sign(r - model["mean_r"]))
    assert np.array_equal(fitted.generate_signals(bars, {}).to_numpy(), expect.astype("int64"))
    with pytest.raises(ValueError, match="只有"):
        base.fit({"XAUUSD": bars.iloc[:150]}, {"XAUUSD": None}, {}, train_end=bars["time"].iloc[150], purge_bars=0)
