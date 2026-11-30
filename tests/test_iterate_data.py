"""B2 迭代线：数据装载——评审 R1（留出段的闸）、S1（钉住研究上界）、S4（NaT）、
锁箱永不读。夹具是合成的 H1 序列（不含任何真实行情），三段的行物理共存；
留出段与锁箱段的行价格写成 NaN 作哨兵：任何一次误读都会让断言或引擎校验失败。"""
import inspect
import json

import numpy as np
import pandas as pd
import pytest

from mt5data.lockbox import LockboxError
from mt5data.store import StoreConsistencyError
from mt5quant.research.iterate import data
from mt5quant.research.iterate.data import (
    HoldoutAccessError,
    HoldoutAlreadyClaimedError,
    assert_within,
    holdout_identity,
    holdout_start_of,
    load_dev_view,
    load_holdout,
    qualified_start,
    series_identity,
)
from mt5quant.research.iterate.ledger import ShadowTrialLedger

CUTOFF = data.EXPECTED_CUTOFF                       # 钉住：2025-10-24
HOLDOUT_START = pd.Timestamp("2023-10-24T00:00:00")


def make_bars(start="2022-01-01", end="2026-01-01", seed: int = 1) -> pd.DataFrame:
    times = pd.date_range(start, end, freq="h", inclusive="left")
    times = times[times.dayofweek < 5]
    rng = np.random.default_rng(seed)
    close = 1900.0 * np.exp(np.cumsum(rng.normal(0.0, 0.001, len(times))))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) * 1.001
    low = np.minimum(open_, close) * 0.999
    frame = pd.DataFrame({"time": times, "open": open_, "high": high, "low": low,
                          "close": close})
    t = pd.to_datetime(frame["time"])
    frame.loc[t >= HOLDOUT_START, ["open", "high", "low", "close"]] = np.nan   # 哨兵
    return frame


def write_store(root, bars=None, *, source_cutoff=CUTOFF, lockbox=False,
                rows_override=None, nat=False) -> str:
    bars = make_bars() if bars is None else bars
    if nat:
        bars = bars.copy()
        bars.loc[100, "time"] = pd.NaT
    d = root / "bars" / "XAUUSD" / "H1"
    d.mkdir(parents=True)
    bars.to_parquet(d / "data.parquet", index=False, row_group_size=1000)
    meta = {"symbol": "XAUUSD", "timeframe": "H1",
            "rows": len(bars) if rows_override is None else rows_override,
            "first_time": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
            "last_closed_time": pd.Timestamp(bars["time"].iloc[-1]).isoformat()}
    if source_cutoff is not None:
        meta["source_cutoff"] = pd.Timestamp(source_cutoff).isoformat()
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    if lockbox:
        (root / "lockbox.json").write_text(json.dumps({
            "version": 2, "global_cutoff": pd.Timestamp(CUTOFF).isoformat(),
            "created_utc": "2026-01-01T00:00:00", "note": "test"}), encoding="utf-8")
    return str(root)


ALL = make_bars()
N_DEV = int((ALL["time"] < HOLDOUT_START).sum())
N_HOLDOUT = int(((ALL["time"] >= HOLDOUT_START) & (ALL["time"] < CUTOFF)).sum())
N_LOCKED = int((ALL["time"] >= CUTOFF).sum())


def test_fixture_spans_all_three_segments():
    assert N_DEV > 0 and N_HOLDOUT > 0 and N_LOCKED > 0
    assert N_DEV + N_HOLDOUT + N_LOCKED == len(ALL)


# ---------------------------------------------------------------- 开发视图

def test_dev_view_only_contains_dev_rows(tmp_path):
    root = write_store(tmp_path)
    view = load_dev_view(root, "XAUUSD", "H1")
    t = pd.to_datetime(view.bars["time"])
    assert len(view.bars) == N_DEV
    assert t.max() < HOLDOUT_START and t.min() == ALL["time"].iloc[0]
    assert not view.bars[["open", "high", "low", "close"]].isna().any().any()   # 哨兵没进来
    assert view.cutoff == CUTOFF and view.holdout_start == HOLDOUT_START
    desc = view.describe()
    assert desc["holdout_read"] is False and desc["lockbox_read"] is False
    assert desc["declared_by"] == ["bars:source_cutoff"]


def test_dev_view_start_bound_is_inclusive_lower_only(tmp_path):
    root = write_store(tmp_path)
    view = load_dev_view(root, "XAUUSD", "H1", start="2022-06-01")
    assert pd.to_datetime(view.bars["time"]).min() >= pd.Timestamp("2022-06-01")
    assert pd.to_datetime(view.bars["time"]).max() < HOLDOUT_START


# ---------------------------------------------------------------- R1：留出段的闸

def test_no_public_loader_takes_an_explicit_bound():
    public = {n for n in dir(data) if not n.startswith("_")}
    assert not ({"load_frame", "load_segments"} & public)
    assert "read_bound" not in inspect.signature(load_dev_view).parameters
    assert "read_bound" not in inspect.signature(load_holdout).parameters
    assert "include_holdout" not in inspect.signature(load_dev_view).parameters
    assert "ledger" in inspect.signature(load_holdout).parameters     # 读留出段必须带台账


def test_holdout_requires_a_ledger_and_a_claim(tmp_path):
    root = write_store(tmp_path)
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    claim = led.claim_holdout(view_identity(root), purpose="p", actor="c")
    for ledger, claim_arg in ((None, None), (None, claim), (led, None),
                              (led, "a-string-is-not-a-claim"), (led, object()),
                              (object(), claim)):                   # 没有 claim_status 的哑台账
        with pytest.raises(HoldoutAccessError):
            load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=claim_arg)
    # 一个"对任何凭证都答 claimed"的哑台账在 duck typing 下与真台账无从区分：
    # 跨进程、跨轮的原子防重靠正式台账的 UNIQUE 约束（official.py 的测试），不靠这里


def test_holdout_claim_once_and_failure_counts(tmp_path):
    root = write_store(tmp_path)
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    identity = view_identity(root)
    claim = led.claim_holdout(identity, purpose="two-year review", actor="custodian")
    seg = load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)
    assert claim.status == "claimed" and led.claim_status(claim.claim_id) == "claimed"
    t = pd.to_datetime(seg["time"])
    assert t.min() >= HOLDOUT_START and t.max() < CUTOFF
    assert len(seg) == N_HOLDOUT                              # 锁箱段一行不返回
    assert seg[["open", "close"]].isna().all().all()          # 读到的确是哨兵行
    led.finish_holdout(claim.claim_id, "failed")              # 失败也计用
    assert claim.status == "claimed"                          # 凭证对象本身不记得结算……
    assert led.claim_status(claim.claim_id) == "failed"       # ……以台账为准
    with pytest.raises(HoldoutAccessError):
        load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)   # 结算后不能再读
    with pytest.raises(HoldoutAlreadyClaimedError):
        led.claim_holdout(identity, purpose="again", actor="custodian")
    reopened = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))
    with pytest.raises(HoldoutAlreadyClaimedError):           # 重开台账仍然拒绝
        reopened.claim_holdout(identity, purpose="again", actor="custodian")
    assert [c.status for c in reopened.claims(identity)] == ["failed"]
    with pytest.raises(HoldoutAccessError):
        reopened.finish_holdout(claim.claim_id, "revealed")   # 不能二次结算


def test_claim_for_other_data_is_refused(tmp_path):
    root_a = write_store(tmp_path / "a")
    root_b = write_store(tmp_path / "b", make_bars(seed=2))
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    claim = led.claim_holdout(view_identity(root_a), purpose="p", actor="c")
    assert view_identity(root_a) != view_identity(root_b)    # 价格不同 → 文件哈希不同
    with pytest.raises(HoldoutAccessError):
        load_holdout(root_b, "XAUUSD", "H1", ledger=led, claim=claim)   # 身份不符
    seg = load_holdout(root_a, "XAUUSD", "H1", ledger=led, claim=claim)  # 身份相符才读得到
    assert len(seg) == N_HOLDOUT


def test_holdout_identity_binds_to_the_exact_file(tmp_path):
    root = write_store(tmp_path)
    ident = series_identity(root, "XAUUSD", "H1")
    a = holdout_identity(ident, holdout_start=HOLDOUT_START, cutoff=CUTOFF)
    b = holdout_identity(ident, holdout_start=HOLDOUT_START, cutoff=CUTOFF)
    assert a == b and len(a) == 64
    assert set(ident) == {"symbol", "timeframe", "meta_sha256", "parquet_sha256",
                          "export_sha256", "meta_rows"}
    assert len(ident["parquet_sha256"]) == 64
    # 声明改动（meta.json 变了）→ 身份变：领过旧数据的凭证不能读改写后的数据
    root2 = write_store(tmp_path / "x", source_cutoff="2025-10-25")
    assert holdout_identity(series_identity(root2, "XAUUSD", "H1"),
                            holdout_start=HOLDOUT_START, cutoff=CUTOFF) != a


def view_identity(root) -> str:
    ident = series_identity(root, "XAUUSD", "H1")
    return holdout_identity(ident, holdout_start=HOLDOUT_START, cutoff=CUTOFF)


# ---------------------------------------------------------------- S1：钉住研究上界

def test_rewritten_declaration_is_refused(tmp_path):
    root = write_store(tmp_path, source_cutoff="2026-01-01")   # 被改写：开发段会混进留出段
    with pytest.raises(LockboxError):
        load_dev_view(root, "XAUUSD", "H1")
    root2 = write_store(tmp_path / "early", source_cutoff="2025-10-23")
    with pytest.raises(LockboxError):
        load_dev_view(root2, "XAUUSD", "H1")
    # 显式给出另一个期望值是另一项研究的事：仍然必须声明 == 期望
    view = load_dev_view(root, "XAUUSD", "H1", expected_cutoff="2026-01-01")
    assert pd.to_datetime(view.bars["time"]).max() < pd.Timestamp("2024-01-01")


def test_no_declared_bound_is_refused(tmp_path):
    root = write_store(tmp_path, source_cutoff=None)
    with pytest.raises(LockboxError):
        load_dev_view(root, "XAUUSD", "H1")


def test_conflicting_declarations_are_refused(tmp_path):
    root = write_store(tmp_path, source_cutoff="2025-11-01")
    (tmp_path / "lockbox.json").write_text(json.dumps({
        "version": 2, "global_cutoff": CUTOFF.isoformat()}), encoding="utf-8")
    with pytest.raises(LockboxError):
        load_dev_view(root, "XAUUSD", "H1")


def test_lockbox_json_alone_bounds_the_store(tmp_path):
    root = write_store(tmp_path, source_cutoff=None, lockbox=True)
    view = load_dev_view(root, "XAUUSD", "H1")
    assert len(view.bars) == N_DEV
    assert "lockbox" in view.declared_by


# ---------------------------------------------------------------- S4 与撕裂快照

def test_nat_rows_are_refused_not_dropped(tmp_path):
    root = write_store(tmp_path, nat=True)
    with pytest.raises(ValueError, match="NaT"):
        load_dev_view(root, "XAUUSD", "H1")


def test_torn_snapshot_is_refused(tmp_path):
    root = write_store(tmp_path, rows_override=len(ALL) + 1)
    with pytest.raises(StoreConsistencyError):
        load_dev_view(root, "XAUUSD", "H1")


def test_assert_within_rejects_late_nat_or_unsorted():
    good = pd.DataFrame({"time": pd.date_range("2024-01-01", periods=5, freq="h")})
    assert_within(good, pd.Timestamp("2024-01-02"), "x")
    with pytest.raises(LockboxError):
        assert_within(good, pd.Timestamp("2024-01-01T04:00:00"), "x")
    bad = good.copy()
    bad.loc[2, "time"] = bad.loc[0, "time"]
    with pytest.raises(ValueError):
        assert_within(bad, pd.Timestamp("2024-01-02"), "x")
    nat = good.copy()
    nat.loc[1, "time"] = pd.NaT
    with pytest.raises(ValueError, match="NaT"):
        assert_within(nat, pd.Timestamp("2024-01-02"), "x")
    with pytest.raises(ValueError):
        assert_within(good.iloc[0:0], pd.Timestamp("2024-01-02"), "x")


def test_holdout_start_of():
    assert holdout_start_of(CUTOFF) == HOLDOUT_START
    assert holdout_start_of("2024-02-29", 1) == pd.Timestamp("2023-02-28")
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            holdout_start_of(CUTOFF, bad)


def test_loaded_dev_frame_is_identical_to_source_dev_rows(tmp_path):
    root = write_store(tmp_path)
    view = load_dev_view(root, "XAUUSD", "H1")
    expected = ALL[ALL["time"] < HOLDOUT_START].reset_index(drop=True)
    pd.testing.assert_frame_equal(view.bars, expected, check_dtype=False)


# ---------------------------------------------------------------- 数据资格

def test_qualified_start_skips_daily_grade_years():
    daily = pd.date_range("2014-01-01", "2016-12-31", freq="D")
    hourly = pd.date_range("2017-01-01", "2020-06-30", freq="h")
    times = pd.Series(list(daily) + list(hourly))
    start, info = qualified_start(times)
    assert start == pd.Timestamp("2017-01-01")
    assert info["excluded_years"] == [2014, 2015, 2016]
    assert info["bars_per_year"][2014] == 365 and info["bars_per_year"][2017] == 8760
    sparse = pd.Series(list(pd.date_range("2014-01-01", "2017-12-31", freq="D"))
                       + list(pd.date_range("2018-01-01", "2019-12-31", freq="h")))
    assert qualified_start(sparse)[0] == pd.Timestamp("2018-01-01")
    with pytest.raises(ValueError):
        qualified_start(times, min_share=0.0)
    with pytest.raises(ValueError):
        qualified_start(pd.Series([], dtype="datetime64[ns]"))
    assert data.bars_per_year_table(hourly) == {2017: 8760, 2018: 8760, 2019: 8760, 2020: 4345}
