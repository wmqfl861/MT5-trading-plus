"""B2 迭代线：无未来函数——特征、状态标签、策略信号、定仓距离在 t 时刻只依赖
t 及之前的已收盘 bar。两条途径证明：(1) 把 t 之后的 bar 改掉，t 及之前不变；
(2) 把数据截断在 t，结果逐位相同。另与现有策略实现对账（均线交叉 ↔
backtest.reference.MaCrossATR，唐奇安 ↔ strategies.library.B1）。"""
import numpy as np
import pandas as pd
import pytest

from mt5quant.backtest.engine_a import atr_series
from mt5quant.backtest.reference import MaCrossATR
from mt5quant.research.iterate import features, library, regime
from mt5quant.strategies.library.b1_donchian_breakout import DonchianBreakout


def synthetic_bars(n=6000, seed=3):
    rng = np.random.default_rng(seed)
    times = pd.date_range("2014-01-06", periods=n * 2, freq="h")
    times = times[times.dayofweek < 5][:n]
    vol = 0.0015 * np.exp(0.3 * np.cumsum(rng.normal(0, 0.05, n)))   # 波动聚集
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


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    return np.array_equal(np.asarray(a, dtype="float64"),
                          np.asarray(b, dtype="float64"), equal_nan=True)


def test_features_do_not_depend_on_future_bars(bars):
    full = features.compute_features(bars)
    changed = features.compute_features(perturb_after(bars, T0))
    assert _same(full.iloc[:T0 + 1].to_numpy(), changed.iloc[:T0 + 1].to_numpy())
    # 被改掉的那一段之后确实变了（测试本身有效）
    assert not _same(full.iloc[T0 + 5:].to_numpy(), changed.iloc[T0 + 5:].to_numpy())


def test_features_are_truncation_invariant(bars):
    full = features.compute_features(bars)
    trunc = features.compute_features(bars.iloc[:T0 + 1])
    assert _same(full.iloc[:T0 + 1].to_numpy(), trunc.to_numpy())


def test_feature_domains_and_warmup(bars):
    f = features.compute_features(bars)
    assert list(f.columns) == list(features.FEATURE_COLUMNS)
    assert f["adx14"].dropna().between(0.0, 100.0).all()
    assert f["er48"].dropna().between(0.0, 1.0).all()
    assert f["vol_rank"].dropna().between(0.0, 1.0).all()
    assert f["vol_rank"].first_valid_index() == 4012          # rank_window + ATR 预热 12
    assert f["adx14"].first_valid_index() == 26               # 2×14 − 2
    assert f["dist_sma200"].first_valid_index() == 199
    assert np.allclose(f["atr_pct"], f["atr14"] / bars["close"], equal_nan=True)
    assert np.allclose(f["atr14"], atr_series(bars), equal_nan=True)


def test_wilder_matches_engine_smoothing(bars):
    from mt5quant.backtest.engine_a import _wilder
    x = bars["close"].diff().abs()
    assert np.array_equal(features.wilder(x, 14).to_numpy(), _wilder(x, 14).to_numpy(),
                          equal_nan=True)


@pytest.mark.parametrize("model_cls", regime.RULE_REGIMES)
def test_regime_labels_do_not_depend_on_future(bars, model_cls):
    model = model_cls()
    feats = features.compute_features(bars)
    lab_full = model.labels(bars, feats).to_numpy()
    lab_trunc = model.labels(bars.iloc[:T0 + 1], feats.iloc[:T0 + 1]).to_numpy()
    assert np.array_equal(lab_full[:T0 + 1], lab_trunc)
    changed = features.compute_features(perturb_after(bars, T0))
    lab_changed = model.labels(perturb_after(bars, T0), changed).to_numpy()
    assert np.array_equal(lab_full[:T0 + 1], lab_changed[:T0 + 1])
    assert lab_full.max() <= len(model.states) - 1 and lab_full.min() >= -1


@pytest.mark.parametrize("cfg", library.STRATEGY_LIBRARY, ids=lambda c: c.key)
def test_strategy_series_do_not_depend_on_future(bars, cfg):
    full = library.build_series(cfg, bars)
    trunc = library.build_series(cfg, bars.iloc[:T0 + 1])
    assert np.array_equal(full.desired[:T0 + 1], trunc.desired)
    assert _same(full.size_dist[:T0 + 1], trunc.size_dist)
    changed_bars = perturb_after(bars, T0)
    changed = library.build_series(cfg, changed_bars)
    assert np.array_equal(full.desired[:T0 + 1], changed.desired[:T0 + 1])
    assert _same(full.size_dist[:T0 + 1], changed.size_dist[:T0 + 1])
    assert set(np.unique(full.desired)) <= {-1, 0, 1}


def test_regime_codes_follow_documented_rules(bars):
    feats = features.compute_features(bars)
    s1 = regime.AdxMaRegime().labels(bars, feats).to_numpy()
    hv = feats["vol_rank"] >= 0.80
    up = (feats["adx14"] >= 25) & (feats["dist_sma200"] > 0)
    expect = np.where(hv, 3, np.where(up, 0, np.where(
        (feats["adx14"] >= 25) & (feats["dist_sma200"] < 0), 1, 2)))
    expect[feats["vol_rank"].isna().to_numpy()] = -1
    assert np.array_equal(s1, expect.astype("int8"))        # 高波动覆盖趋势
    s3 = regime.MaSlopeRegime().labels(bars, feats).to_numpy()
    assert s3.max() == 2                                     # 没有高波动状态
    s0 = regime.SingleRegime().labels(bars, feats).to_numpy()
    assert set(np.unique(s0)) == {0}


def test_high_vol_overrides_trend_and_warmup_is_unlabeled():
    # 构造特征：同时满足趋势向上与高波动 → 必须落进高波动（覆盖）；预热期 → 不出标签
    idx = range(6)
    feats = pd.DataFrame({
        "adx14": [30.0, 30.0, np.nan, 20.0, 30.0, 30.0],
        "dist_sma200": [0.01, 0.01, 0.01, 0.01, 0.01, -0.01],
        "vol_rank": [0.5, 0.9, 0.9, 0.5, np.nan, 0.5]}, index=idx)
    lab = regime.AdxMaRegime().labels(None, feats).to_numpy()
    assert lab.tolist() == [0, 3, -1, 2, -1, 1]


def test_rule_regimes_have_nothing_to_fit(bars):
    feats = features.compute_features(bars)
    for cls in regime.RULE_REGIMES:
        m = cls()
        assert m.fit(bars, feats, train_end=None) is m
        before = m.labels(bars, feats).to_numpy().copy()
        m.fit(bars.iloc[:2000], feats.iloc[:2000], train_end=pd.Timestamp("2015-01-01"))
        assert np.array_equal(before, m.labels(bars, feats).to_numpy())


def test_ma_cross_matches_reference_strategy(bars):
    ref = MaCrossATR()
    for fast, slow in ((5, 15), (10, 30)):
        mine = library.direction(library.StrategyConfig(
            "ma_cross", {"fast": fast, "slow": slow}), bars)
        theirs = ref.generate_signals(bars, {"fast": fast, "slow": slow,
                                             "stop_loss_atr": 2.0,
                                             "take_profit_atr": 3.0}).to_numpy()
        assert np.array_equal(mine, theirs)


def test_donchian_matches_library_strategy(bars):
    theirs = DonchianBreakout()
    for ent, ex in ((10, 2), (20, 4), (40, 8)):
        mine = library.direction(library.StrategyConfig(
            "donchian", {"entry_days": ent, "exit_days": ex}), bars)
        lib = theirs.generate_signals(bars, {"entry_days": ent, "exit_days": ex})
        assert np.array_equal(mine, lib.to_numpy())


def test_baseline_is_the_demo_ma_cross_parameters():
    assert library.BASELINE.key == "ma_cross(fast=5,slow=15)"
    assert library.BASELINE.stop_k == 2.0 and library.BASELINE.take_k == 3.0
    keys = [c.key for c in library.STRATEGY_LIBRARY]
    assert len(keys) == len(set(keys)) == 26
    assert sum(c.selectable for c in library.STRATEGY_LIBRARY) == 25
    fams = {c.family for c in library.STRATEGY_LIBRARY}
    assert fams == {"ma_cross", "donchian", "bb_mr", "rsi_mr", "breakout_atr",
                    "voltrend_long", "buy_hold"}


def test_regime_diagnostics_shape(bars):
    feats = features.compute_features(bars)
    model = regime.AdxMaRegime()
    d = regime.regime_diagnostics(model.labels(bars, feats), model.states, bars)
    assert set(d["occupancy"]) == set(regime.STATES4)
    assert abs(sum(d["occupancy"].values()) - 1.0) < 1e-12
    assert d["switches"] > 0 and 0 < d["switch_rate"] < 1
    for name in regime.STATES4:
        row = d["transitions"][name]
        if d["forward"][name]["n"] > 1:
            assert abs(sum(row.values()) - 1.0) < 1e-12
    assert set(d["forward"]) == set(regime.STATES4)
