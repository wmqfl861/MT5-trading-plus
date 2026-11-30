"""B2 迭代线：数据装载——评审 R1（留出段的闸）、S1（钉住研究上界）、S4（NaT）、
RR1（公开装载函数没有挪动边界的参数）、RS1（凭证层：固定身份 + 内容绑定、读即释放、
跨台账凭证被拒）、锁箱永不读。夹具是合成的 H1 序列（不含任何真实行情），三段的行物理共存；
留出段与锁箱段的行价格写成 NaN 作哨兵：任何一次误读都会让断言或引擎校验失败。"""
import hashlib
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
    HoldoutClaim,
    assert_within,
    holdout_identity,
    holdout_start_of,
    is_synthetic,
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


def content_sha(bars: pd.DataFrame) -> str:
    """导出段内容指纹的替身：只由价格列的数值决定（同一批行 → 同一指纹）。"""
    return hashlib.sha256(np.ascontiguousarray(
        bars[["open", "high", "low", "close"]].fillna(-1.0).to_numpy(dtype="float64")).tobytes()
    ).hexdigest()


def write_store(root, bars=None, *, source_cutoff=CUTOFF, lockbox=False,
                rows_override=None, nat=False, content=None, synthetic=False,
                row_group_size=1000) -> str:
    bars = make_bars() if bars is None else bars
    if nat:
        bars = bars.copy()
        bars.loc[100, "time"] = pd.NaT
    d = root / "bars" / "XAUUSD" / "H1"
    d.mkdir(parents=True)
    bars.to_parquet(d / "data.parquet", index=False, row_group_size=row_group_size)
    meta = {"symbol": "XAUUSD", "timeframe": "H1",
            "rows": len(bars) if rows_override is None else rows_override,
            "first_time": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
            "last_closed_time": pd.Timestamp(bars["time"].iloc[-1]).isoformat(),
            "data_sha256": content_sha(bars) if content is None else content}
    if source_cutoff is not None:
        meta["source_cutoff"] = pd.Timestamp(source_cutoff).isoformat()
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    if lockbox:
        (root / "lockbox.json").write_text(json.dumps({
            "version": 2, "global_cutoff": pd.Timestamp(CUTOFF).isoformat(),
            "created_utc": "2026-01-01T00:00:00", "note": "test"}), encoding="utf-8")
    if synthetic:
        (root / data.SYNTHETIC_MARKER).write_text('{"synthetic": true}', encoding="utf-8")
    return str(root)


ALL = make_bars()
N_DEV = int((ALL["time"] < HOLDOUT_START).sum())
N_HOLDOUT = int(((ALL["time"] >= HOLDOUT_START) & (ALL["time"] < CUTOFF)).sum())
N_LOCKED = int((ALL["time"] >= CUTOFF).sum())
CUSTODY = {"frozen_ref": "card:version", "custodian": "custodian-test"}


def test_fixture_spans_all_three_segments():
    assert N_DEV > 0 and N_HOLDOUT > 0 and N_LOCKED > 0
    assert N_DEV + N_HOLDOUT + N_LOCKED == len(ALL)


def claim_in(led, root, **override):
    args = {"content_sha256": series_identity(root, "XAUUSD", "H1")["export_sha256"],
            "purpose": "two-year review", **CUSTODY, **override}
    return led.claim_holdout(args.pop("identity", holdout_identity("XAUUSD", "H1")), **args)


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
    assert desc["synthetic"] is False and desc["identity"]["export_sha256"] == content_sha(ALL)


def test_dev_view_start_bound_is_inclusive_lower_only(tmp_path):
    root = write_store(tmp_path)
    view = load_dev_view(root, "XAUUSD", "H1", start="2022-06-01")
    assert pd.to_datetime(view.bars["time"]).min() >= pd.Timestamp("2022-06-01")
    assert pd.to_datetime(view.bars["time"]).max() < HOLDOUT_START


def test_synthetic_marker_gates_the_two_modes(tmp_path):
    plain = write_store(tmp_path / "plain")
    marked = write_store(tmp_path / "marked", synthetic=True)
    assert not is_synthetic(plain) and is_synthetic(marked)
    with pytest.raises(ValueError, match="合成库"):
        load_dev_view(plain, "XAUUSD", "H1", expect_synthetic=True)      # 彩排要求带标记
    with pytest.raises(ValueError, match="合成标记"):
        load_dev_view(marked, "XAUUSD", "H1", expect_synthetic=False)    # 真实拒绝带标记
    assert load_dev_view(plain, "XAUUSD", "H1", expect_synthetic=False).synthetic is False
    assert load_dev_view(marked, "XAUUSD", "H1", expect_synthetic=True).synthetic is True
    assert load_dev_view(marked, "XAUUSD", "H1").synthetic is True        # None = 不检查


# ---------------------------------------------------------------- R1 / RR1：留出段的闸与边界参数

def test_no_public_loader_takes_an_explicit_bound():
    public = {n for n in dir(data) if not n.startswith("_")}
    assert not ({"load_frame", "load_segments"} & public)
    for fn in (load_dev_view, load_holdout):
        params = inspect.signature(fn).parameters
        for forbidden in ("read_bound", "include_holdout", "holdout_years", "expected_cutoff",
                          "cutoff", "years", "holdout_start"):
            assert forbidden not in params, f"{fn.__name__} 不得有挪动边界的参数 {forbidden}"
    assert set(inspect.signature(load_dev_view).parameters) == {
        "data_root", "symbol", "timeframe", "start", "expect_synthetic"}
    assert set(inspect.signature(load_holdout).parameters) == {
        "data_root", "symbol", "timeframe", "ledger", "claim"}
    assert "ledger" in inspect.signature(load_holdout).parameters     # 读留出段必须带台账
    assert data.HOLDOUT_START == HOLDOUT_START and data.EXPECTED_CUTOFF == CUTOFF


def test_holdout_requires_a_ledger_and_a_claim(tmp_path):
    root = write_store(tmp_path)
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    claim = claim_in(led, root, identity="0" * 64)              # 身份不是这段，只为有一个凭证
    for ledger, claim_arg in ((None, None), (None, claim), (led, None),
                              (led, "a-string-is-not-a-claim"), (led, object()),
                              (object(), claim)):                   # 没有 claim_record 的哑台账
        with pytest.raises(HoldoutAccessError):
            load_holdout(root, "XAUUSD", "H1", ledger=ledger, claim=claim_arg)
    # 如实：一个"对任何凭证都答 claimed、记录与凭证逐字段相同"的哑台账在 duck typing 下与
    # 真台账无从区分（评审 H-3）——跨进程、跨轮的原子防重靠正式台账的 UNIQUE 约束
    # （test_iterate_official.py）与保管方只用正式台账那一个库，不靠这里


def test_claim_fields_are_bound_to_the_ledger_record(tmp_path):
    root = write_store(tmp_path)
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    for bad in ({"content_sha256": ""}, {"frozen_ref": ""}, {"custodian": ""}):
        args = {"content_sha256": "c" * 64, "purpose": "p", **CUSTODY, **bad}
        with pytest.raises(ValueError):
            led.claim_holdout(holdout_identity("XAUUSD", "H1"), **args)
    claim = claim_in(led, root)
    assert isinstance(claim, HoldoutClaim) and claim.status == "claimed"
    assert claim.ledger == "shadow-jsonl" and claim.ledger_uid == led.ledger_uid
    # 凭证对象被改动（任一字段）→ 与台账记录不符 → 拒绝
    for field, value in (("content_sha256", "f" * 64), ("custodian", "someone-else"),
                         ("ledger_uid", "other"), ("frozen_ref", "card:other"),
                         ("purpose", "other"), ("claimed_at", "2000-01-01T00:00:00+00:00")):
        tampered = HoldoutClaim(**{**claim.__dict__, field: value})
        with pytest.raises(HoldoutAccessError, match="不符"):
            load_holdout(root, "XAUUSD", "H1", ledger=led, claim=tampered)
    assert led.claim_status(claim.claim_id) == "claimed"       # 拒绝不动凭证


def test_claim_from_another_ledger_is_refused(tmp_path):
    """评审 RS1（H-7 跨台账重放）：另一本台账里同号、字段相同的凭证过不了。"""
    root = write_store(tmp_path)
    led_a = ShadowTrialLedger(str(tmp_path / "a.jsonl"), round_id="R-T", max_trials=8)
    led_b = ShadowTrialLedger(str(tmp_path / "b.jsonl"), round_id="R-T", max_trials=8)
    claim_a = claim_in(led_a, root)
    claim_b = claim_in(led_b, root)
    assert claim_a.claim_id == claim_b.claim_id                   # 影子台账的凭证号都是 h2
    with pytest.raises(HoldoutAccessError, match="不符"):
        load_holdout(root, "XAUUSD", "H1", ledger=led_b, claim=claim_a)
    assert led_a.claim_status(claim_a.claim_id) == "claimed"
    assert led_b.claim_status(claim_b.claim_id) == "claimed"
    assert len(load_holdout(root, "XAUUSD", "H1", ledger=led_b, claim=claim_b)) == N_HOLDOUT


def test_content_binding_must_match_the_store_now(tmp_path):
    root = write_store(tmp_path)
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    claim = claim_in(led, root, content_sha256="a" * 64)          # 绑定的是别的内容
    with pytest.raises(HoldoutAccessError, match="内容指纹"):
        load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)
    assert led.claim_status(claim.claim_id) == "claimed"         # 拒绝发生在释放之前
    # 库没有内容指纹 → 拒绝
    bare = write_store(tmp_path / "bare", content="")
    led2 = ShadowTrialLedger(str(tmp_path / "bare.jsonl"), round_id="R-T", max_trials=8)
    claim2 = led2.claim_holdout(holdout_identity("XAUUSD", "H1"), content_sha256="e" * 64,
                                purpose="p", **CUSTODY)
    with pytest.raises(HoldoutAccessError, match="内容指纹"):
        load_holdout(bare, "XAUUSD", "H1", ledger=led2, claim=claim2)


def test_identity_is_fixed_and_independent_of_file_bytes(tmp_path):
    """评审 RS1（H-6）：固定身份只由品种/周期/两段区间决定；内容绑定由内容决定。"""
    a = holdout_identity("XAUUSD", "H1")
    assert a == holdout_identity("XAUUSD", "H1") and len(a) == 64
    assert a != holdout_identity("XAUUSD", "M15") and a != holdout_identity("BTCUSD", "H1")
    assert set(series_identity(write_store(tmp_path / "s"), "XAUUSD", "H1")) == {
        "symbol", "timeframe", "meta_sha256", "export_sha256", "meta_rows"}
    # 同一批行重新落盘（parquet 行组不同、meta 多一个无关键）：身份与内容指纹都不变
    s1 = str(tmp_path / "s")
    s2 = write_store(tmp_path / "s2", ALL, row_group_size=7)
    mp = tmp_path / "s2" / "bars" / "XAUUSD" / "H1" / "meta.json"
    meta = json.loads(mp.read_text(encoding="utf-8"))
    meta["note"] = "rewritten"
    mp.write_text(json.dumps(meta), encoding="utf-8")
    i1, i2 = series_identity(s1, "XAUUSD", "H1"), series_identity(s2, "XAUUSD", "H1")
    assert holdout_identity("XAUUSD", "H1") == a
    assert i1["meta_sha256"] != i2["meta_sha256"]               # 文件字节确实变了
    assert i1["export_sha256"] == i2["export_sha256"]           # 内容绑定不变
    # 领过旧内容的凭证读不到改写后的内容（内容变了 → 指纹变 → 拒绝）
    led = ShadowTrialLedger(str(tmp_path / "l.jsonl"), round_id="R-T", max_trials=8)
    claim = claim_in(led, s1)
    changed = make_bars(seed=2)
    s3 = write_store(tmp_path / "s3", changed)
    assert series_identity(s3, "XAUUSD", "H1")["export_sha256"] != i1["export_sha256"]
    with pytest.raises(HoldoutAccessError, match="内容指纹"):
        load_holdout(s3, "XAUUSD", "H1", ledger=led, claim=claim)


def test_holdout_claim_once_release_before_read_and_failure_counts(tmp_path):
    root = write_store(tmp_path)
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    identity = holdout_identity("XAUUSD", "H1")
    claim = claim_in(led, root)
    # 读的过程里台账先记为 released（发放前原子记为已用）：用一个在读之后被检查的探针
    order = []
    real_read = data._read_bounded
    seen = {}

    def spy(*args, **kwargs):
        seen["status_at_read"] = led.claim_status(claim.claim_id)
        return real_read(*args, **kwargs)
    monkey = pytest.MonkeyPatch()
    monkey.setattr(data, "_read_bounded", spy)
    try:
        seg = load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)
    finally:
        monkey.undo()
    assert seen["status_at_read"] == "released"                 # 数据发放之前已记为已用
    t = pd.to_datetime(seg["time"])
    assert t.min() >= HOLDOUT_START and t.max() < CUTOFF
    assert len(seg) == N_HOLDOUT                              # 锁箱段一行不返回
    assert seg[["open", "close"]].isna().all().all()          # 读到的确是哨兵行
    assert claim.status == "claimed"                          # 凭证对象本身不记得结算……
    assert led.claim_status(claim.claim_id) == "released"     # ……以台账为准
    # 释放后、结算前（崩溃）也不能再读——而且拒绝发生在问台账"能不能发放"之前（状态检查在前）
    release_calls = []
    real_release = led.release_holdout
    monkey2 = pytest.MonkeyPatch()
    monkey2.setattr(led, "release_holdout", lambda cid: (release_calls.append(cid), real_release(cid)))
    try:
        with pytest.raises(HoldoutAccessError, match="released"):
            load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)
    finally:
        monkey2.undo()
    assert release_calls == []
    # 同一身份再领在任何状态下都被拒（失败也计用）
    with pytest.raises(HoldoutAlreadyClaimedError):
        claim_in(led, root)
    # 结算只能从 released 出发
    with pytest.raises(ValueError):
        led.finish_holdout(claim.claim_id, "claimed")
    led.finish_holdout(claim.claim_id, "failed")
    assert led.claim_status(claim.claim_id) == "failed"
    with pytest.raises(HoldoutAccessError):
        load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)   # 结算后不能再读
    reopened = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))
    with pytest.raises(HoldoutAlreadyClaimedError):           # 重开台账仍然拒绝
        claim_in(reopened, root)
    assert [c.status for c in reopened.claims(identity)] == ["failed"]
    with pytest.raises(HoldoutAccessError):
        reopened.finish_holdout(claim.claim_id, "revealed")   # 不能二次结算


def test_read_failure_after_release_still_counts(tmp_path):
    """发放已记为已用之后读失败（如撕裂快照）：凭证停在 released，不能再领、不能再读。"""
    root = write_store(tmp_path, rows_override=len(ALL) + 1)   # 页脚行数不符 → 读时拒绝
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    claim = claim_in(led, root)
    with pytest.raises(StoreConsistencyError):
        load_holdout(root, "XAUUSD", "H1", ledger=led, claim=claim)
    assert led.claim_status(claim.claim_id) == "released"
    with pytest.raises(HoldoutAlreadyClaimedError):
        claim_in(led, root)


def test_claim_for_other_data_is_refused(tmp_path):
    root_a = write_store(tmp_path / "a")
    root_b = write_store(tmp_path / "b", make_bars(seed=2))
    led = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=8)
    claim = led.claim_holdout("f" * 64, content_sha256=series_identity(root_a, "XAUUSD", "H1")["export_sha256"],
                              purpose="p", **CUSTODY)
    with pytest.raises(HoldoutAccessError, match="固定身份"):
        load_holdout(root_a, "XAUUSD", "H1", ledger=led, claim=claim)   # 身份不是这段留出段
    assert led.claim_status(claim.claim_id) == "claimed"


def test_claim_release_requires_claimed_and_finish_requires_released(tmp_path):
    led = ShadowTrialLedger(str(tmp_path / "s.jsonl"), round_id="R-T", max_trials=8)
    claim = led.claim_holdout(holdout_identity("XAUUSD", "H1"), content_sha256="c" * 64,
                              purpose="p", **CUSTODY)
    with pytest.raises(HoldoutAccessError):
        led.finish_holdout(claim.claim_id, "revealed")        # 还没发放
    led.release_holdout(claim.claim_id)
    with pytest.raises(HoldoutAccessError):
        led.release_holdout(claim.claim_id)                   # 只能释放一次
    led.finish_holdout(claim.claim_id, "revealed")
    with pytest.raises(HoldoutAccessError):
        led.finish_holdout(claim.claim_id, "failed")          # 终态不可改
    assert led.claim_status(claim.claim_id) == "revealed"
    assert led.claims(holdout_identity("XAUUSD", "H1"))[0].status == "revealed"


# ---------------------------------------------------------------- S1：钉住研究上界

def test_rewritten_declaration_is_refused(tmp_path):
    root = write_store(tmp_path, source_cutoff="2026-01-01")   # 被改写：开发段会混进留出段
    with pytest.raises(LockboxError):
        load_dev_view(root, "XAUUSD", "H1")
    root2 = write_store(tmp_path / "early", source_cutoff="2025-10-23")
    with pytest.raises(LockboxError):
        load_dev_view(root2, "XAUUSD", "H1")
    # 没有任何参数能放行（RR1）：给出另一个期望上界在接口上就不存在
    with pytest.raises(TypeError):
        load_dev_view(root, "XAUUSD", "H1", expected_cutoff="2026-01-01")
    with pytest.raises(TypeError):
        load_dev_view(root, "XAUUSD", "H1", holdout_years=0)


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
    assert holdout_start_of(CUTOFF, 2) == HOLDOUT_START
    assert holdout_start_of("2024-02-29", 1) == pd.Timestamp("2023-02-28")
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            holdout_start_of(CUTOFF, bad)
    assert data.HOLDOUT_YEARS == 2 and data.HOLDOUT_START == HOLDOUT_START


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
