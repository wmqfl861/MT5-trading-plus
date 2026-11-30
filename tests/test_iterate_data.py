"""B2 迭代线：数据装载与三段硬切——锁箱段一个字节不进计算、留出段缺省不读、
读留出段必留痕；各种越界与撕裂快照一律拒绝（fail-closed）。

夹具是合成的 H1 序列（不含任何真实行情）：{root}/bars/XAUUSD/H1/data.parquet +
meta.json（source_cutoff = 研究导出库形态），或另加 lockbox.json（v2 全局 cutoff）。
"""
import json

import numpy as np
import pandas as pd
import pytest

from mt5data.lockbox import LockboxError
from mt5data.store import StoreConsistencyError
from mt5quant.research.iterate.data import (
    HoldoutAccessError,
    assert_within,
    bars_per_year_table,
    holdout_start_of,
    load_frame,
    load_segments,
    qualified_start,
    resolve_bound,
)
from mt5quant.research.iterate.ledger import TrialLedger

CUTOFF = pd.Timestamp("2025-10-24T00:00:00")
HOLDOUT_START = pd.Timestamp("2023-10-24T00:00:00")
START = pd.Timestamp("2023-01-01T00:00:00")
END = pd.Timestamp("2026-01-01T00:00:00")      # 故意越过 cutoff：锁箱段真实存在


def make_bars(start=START, end=END, seed: int = 1) -> pd.DataFrame:
    times = pd.date_range(start, end, freq="h", inclusive="left")
    rng = np.random.default_rng(seed)
    close = 1900.0 * np.exp(np.cumsum(rng.normal(0.0, 0.001, len(times))))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) * 1.001
    low = np.minimum(open_, close) * 0.999
    return pd.DataFrame({"time": times, "open": open_, "high": high, "low": low,
                         "close": close})


def make_store(root, bars=None, *, cutoff=CUTOFF, source_cutoff=True,
               lockbox=False, rows_override=None):
    bars = make_bars() if bars is None else bars
    d = root / "bars" / "XAUUSD" / "H1"
    d.mkdir(parents=True)
    bars.to_parquet(d / "data.parquet", index=False, row_group_size=1000)
    meta = {"symbol": "XAUUSD", "timeframe": "H1",
            "rows": len(bars) if rows_override is None else rows_override,
            "first_time": bars["time"].iloc[0].isoformat(),
            "last_closed_time": bars["time"].iloc[-1].isoformat()}
    if source_cutoff:
        meta["source_cutoff"] = cutoff.isoformat()
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    if lockbox:
        (root / "lockbox.json").write_text(json.dumps({
            "version": 2, "global_cutoff": cutoff.isoformat(),
            "created_utc": "2026-01-01T00:00:00", "note": "test"}),
            encoding="utf-8")
    return root


ALL = make_bars()
N_DEV = int((ALL["time"] < HOLDOUT_START).sum())
N_HOLDOUT = int(((ALL["time"] >= HOLDOUT_START) & (ALL["time"] < CUTOFF)).sum())
N_LOCKED = int((ALL["time"] >= CUTOFF).sum())


def test_fixture_spans_all_three_segments():
    assert N_DEV > 0 and N_HOLDOUT > 0 and N_LOCKED > 0
    assert N_DEV + N_HOLDOUT + N_LOCKED == len(ALL)


def test_default_load_returns_only_dev_segment(tmp_path):
    root = make_store(tmp_path)
    segs = load_segments(str(root), "XAUUSD", "H1")
    assert len(segs.dev) == N_DEV
    assert pd.to_datetime(segs.dev["time"]).max() < HOLDOUT_START
    assert segs.holdout is None                      # 留出段缺省不读
    assert segs.cutoff == CUTOFF and segs.holdout_start == HOLDOUT_START
    assert segs.declared_by == ("bars:source_cutoff",)
    assert segs.describe()["holdout_read"] is False


def test_rows_at_or_after_cutoff_never_leak_even_with_holdout_switch(tmp_path):
    root = make_store(tmp_path)
    led = TrialLedger(str(tmp_path / "t.jsonl"))
    segs = load_segments(str(root), "XAUUSD", "H1", include_holdout=True,
                         ledger=led, purpose="test", reader="pytest")
    t_dev = pd.to_datetime(segs.dev["time"])
    t_hold = pd.to_datetime(segs.holdout["time"])
    assert t_dev.max() < HOLDOUT_START
    assert t_hold.min() >= HOLDOUT_START and t_hold.max() < CUTOFF
    assert len(segs.dev) + len(segs.holdout) == N_DEV + N_HOLDOUT   # 锁箱段一根不少
    assert len(segs.holdout) == N_HOLDOUT


def test_holdout_switch_requires_ledger_and_purpose(tmp_path):
    root = make_store(tmp_path)
    with pytest.raises(HoldoutAccessError):
        load_segments(str(root), "XAUUSD", "H1", include_holdout=True)
    with pytest.raises(HoldoutAccessError):
        load_segments(str(root), "XAUUSD", "H1", include_holdout=True,
                      ledger=TrialLedger(str(tmp_path / "a.jsonl")))
    with pytest.raises(HoldoutAccessError):
        load_segments(str(root), "XAUUSD", "H1", include_holdout=True,
                      ledger=TrialLedger(str(tmp_path / "b.jsonl")), purpose="p")


def test_holdout_access_is_logged_before_data_is_returned(tmp_path):
    root = make_store(tmp_path)
    led = TrialLedger(str(tmp_path / "t.jsonl"))
    load_segments(str(root), "XAUUSD", "H1", include_holdout=True, ledger=led,
                  purpose="round-2", reader="pytest")
    rows = led.rows("holdout_access")
    assert len(rows) == 1
    rec = rows[0]
    assert rec["purpose"] == "round-2" and rec["reader"] == "pytest"
    assert rec["segment_start"] == HOLDOUT_START.isoformat()
    assert rec["segment_end"] == CUTOFF.isoformat()
    # 缺省装载不产生留出访问记录
    led2 = TrialLedger(str(tmp_path / "t2.jsonl"))
    load_segments(str(root), "XAUUSD", "H1", ledger=led2)
    assert led2.rows("holdout_access") == []


def test_store_without_any_declared_bound_is_refused(tmp_path):
    root = make_store(tmp_path, source_cutoff=False)
    with pytest.raises(LockboxError):
        load_segments(str(root), "XAUUSD", "H1")


def test_conflicting_bounds_are_refused(tmp_path):
    root = tmp_path / "conflict"
    bars = make_bars()
    d = root / "bars" / "XAUUSD" / "H1"
    d.mkdir(parents=True)
    bars.to_parquet(d / "data.parquet", index=False)
    (d / "meta.json").write_text(json.dumps({
        "symbol": "XAUUSD", "timeframe": "H1", "rows": len(bars),
        "first_time": bars["time"].iloc[0].isoformat(),
        "last_closed_time": bars["time"].iloc[-1].isoformat(),
        "source_cutoff": "2025-11-01T00:00:00"}), encoding="utf-8")
    (root / "lockbox.json").write_text(json.dumps({
        "version": 2, "global_cutoff": CUTOFF.isoformat()}), encoding="utf-8")
    with pytest.raises(LockboxError):
        resolve_bound(str(root), "XAUUSD", "H1")


def test_lockbox_json_alone_bounds_the_store(tmp_path):
    root = make_store(tmp_path, source_cutoff=False, lockbox=True)
    segs = load_segments(str(root), "XAUUSD", "H1")
    assert pd.to_datetime(segs.dev["time"]).max() < HOLDOUT_START
    assert len(segs.dev) == N_DEV
    assert "lockbox" in segs.declared_by


def test_explicit_read_bound_beyond_declared_is_refused(tmp_path):
    root = make_store(tmp_path)
    with pytest.raises(LockboxError):
        load_frame(str(root), "XAUUSD", "H1", read_bound=CUTOFF + pd.Timedelta(days=1))
    # 读到 cutoff 为止是允许的；返回的最后一根早于 cutoff
    frame = load_frame(str(root), "XAUUSD", "H1", read_bound=CUTOFF)
    assert pd.to_datetime(frame["time"]).max() < CUTOFF
    assert len(frame) == N_DEV + N_HOLDOUT


def test_torn_snapshot_is_refused(tmp_path):
    root = make_store(tmp_path, rows_override=N_DEV + N_HOLDOUT + N_LOCKED + 1)
    with pytest.raises(StoreConsistencyError):
        load_segments(str(root), "XAUUSD", "H1")


def test_assert_within_rejects_late_or_unsorted_bars():
    good = pd.DataFrame({"time": pd.date_range("2024-01-01", periods=5, freq="h")})
    assert_within(good, pd.Timestamp("2024-01-02"), "x")
    with pytest.raises(LockboxError):
        assert_within(good, pd.Timestamp("2024-01-01T04:00:00"), "x")   # 最后一根 == 上界
    bad = good.copy()
    bad.loc[2, "time"] = bad.loc[0, "time"]
    with pytest.raises(ValueError):
        assert_within(bad, pd.Timestamp("2024-01-02"), "x")
    with pytest.raises(ValueError):
        assert_within(good.iloc[0:0], pd.Timestamp("2024-01-02"), "x")


def test_holdout_start_of():
    assert holdout_start_of(CUTOFF, 2) == HOLDOUT_START
    assert holdout_start_of("2024-02-29", 1) == pd.Timestamp("2023-02-28")
    assert holdout_start_of(CUTOFF, 1) == pd.Timestamp("2024-10-24T00:00:00")
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            holdout_start_of(CUTOFF, bad)


def test_loaded_dev_frame_is_identical_to_source_dev_rows(tmp_path):
    root = make_store(tmp_path)
    segs = load_segments(str(root), "XAUUSD", "H1")
    expected = ALL[ALL["time"] < HOLDOUT_START].reset_index(drop=True)
    pd.testing.assert_frame_equal(segs.dev, expected, check_dtype=False)


def test_qualified_start_skips_daily_grade_years():
    """2014–2016 每天一根（日线级 bar 冒充 H1），2017 起每小时一根。"""
    daily = pd.date_range("2014-01-01", "2016-12-31", freq="D")
    hourly = pd.date_range("2017-01-01", "2020-06-30", freq="h")
    times = pd.Series(list(daily) + list(hourly))
    start, info = qualified_start(times)
    assert start == pd.Timestamp("2017-01-01")
    assert info["excluded_years"] == [2014, 2015, 2016]
    assert info["bars_per_year"][2014] == 365 and info["bars_per_year"][2017] == 8760
    assert info["qualified_year"] == 2017 and info["min_share"] == 0.5


def test_qualified_start_with_dense_history_and_majority_sparse():
    dense = pd.Series(pd.date_range("2015-01-01", "2017-12-31", freq="h"))
    assert qualified_start(dense)[0] == pd.Timestamp("2015-01-01")
    sparse = pd.Series(list(pd.date_range("2014-01-01", "2017-12-31", freq="D"))
                       + list(pd.date_range("2018-01-01", "2019-12-31", freq="h")))
    start, info = qualified_start(sparse)          # 参照取最大值：稀疏年占多数也不放行
    assert start == pd.Timestamp("2018-01-01")
    assert info["excluded_years"] == [2014, 2015, 2016, 2017]
    with pytest.raises(ValueError):
        qualified_start(dense, min_share=0.0)
    with pytest.raises(ValueError):
        qualified_start(pd.Series([], dtype="datetime64[ns]"))
    assert bars_per_year_table(dense) == {2015: 8760, 2016: 8784, 2017: 8737}
