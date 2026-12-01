"""B2 物理开发视图（T241）：严格截断、显式网格规则、双向核差、规范化 SHA 稳定性、
带缺口的逐折覆盖、试次身份随缺口清单变化、冻结核对的三种不符。全部用合成数据
（场景生成器是硬编码的独立实现，推导必须逐位复现它）；不读任何真实行情。"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

import pyarrow.parquet as pq
import mt5quant
from mt5quant.research.iterate import round1 as proto, runner, synthetic
from mt5quant.research.iterate.devview import (
    VIEW_END,
    VIEW_START,
    build_view,
    gaps_list_sha256,
    sha256_json,
    write_json,
)
from mt5quant.research.iterate.devview_calendar import derive_calendar, expand_grid
from mt5quant.research.iterate.devview_diff import diff_grid, fold_slices_from_times
from mt5quant.research.iterate.devview_folds import fold_coverage
from mt5quant.research.iterate.devview_freeze import FreezeError, verify_freeze
from mt5quant.research.iterate.ledger import ShadowTrialLedger

REPO_ROOT = Path(mt5quant.__file__).resolve().parents[2]
NY = ZoneInfo("America/New_York")
ROUND = "R-B2-DEVVIEW"
GIT = {"branch": "test", "commit": "0" * 40, "dirty": False}
REH = {"mode": "rehearsal", "allow_official_in_rehearsal": True}

# ---------------------------------------------------------------- 场景（独立实现）

BREAK = {"est": 21, "edt": 20}          # 每日休市（UTC 钟点，冬/夏）
FRI_LAST = {"est": 20, "edt": 19}       # 周五最后一根
SUN_OPEN = {"est": 22, "edt": 23}       # 周日第一根
HOLIDAYS = {"2019-07-04", "2019-04-21"}     # 工作日整天、周日整天（复活节）
EARLY_CLOSE = {"2019-07-03": 18}        # 提前收盘：最后一根 18 点


def _regime(ts) -> str:
    off = datetime(ts.year, ts.month, ts.day, 12, tzinfo=timezone.utc).astimezone(NY).utcoffset()
    return "est" if off == timedelta(hours=-5) else "edt"


def _expected_hours(ts) -> set:
    key = ts.strftime("%Y-%m-%d")
    wd, r = ts.weekday(), _regime(ts)
    if wd == 5 or key in HOLIDAYS:
        return set()
    if wd == 6:
        return set(range(SUN_OPEN[r], 24))
    if wd == 4:
        return set(range(0, FRI_LAST[r] + 1)) - ({BREAK[r]} if BREAK[r] <= FRI_LAST[r] else set())
    base = set(range(24)) - {BREAK[r]}
    if key in EARLY_CLOSE:
        return {h for h in base if h <= EARLY_CLOSE[key]}
    return base


def scenario_times(start="2019-01-05", end="2019-08-26") -> pd.DatetimeIndex:
    hours = pd.date_range(start, end, freq="h", inclusive="left")
    return pd.DatetimeIndex([ts for ts in hours if ts.hour in _expected_hours(ts)])


def scenario_bars(times, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 1300.0 * np.exp(np.cumsum(rng.normal(0.0, 0.001, len(times))))
    open_ = np.concatenate(([close[0]], close[:-1]))
    frame = pd.DataFrame({"time": times.to_numpy(), "open": open_, "high": open_ * 1.001,
                          "low": open_ * 0.999, "close": close, "tick_volume": 100,
                          "spread": 0, "real_volume": 0})
    frame.loc[pd.to_datetime(frame["time"]) >= VIEW_END,
              ["open", "high", "low", "close"]] = np.nan          # 哨兵：界后价格 NaN
    return frame


def make_store(root, times) -> str:
    payload, watermarks = synthetic.synth_spread_payload()
    return synthetic.write_store(root, scenario_bars(times), payload=payload,
                                 watermarks=watermarks, known_gaps=None)


# ---------------------------------------------------------------- 1) 严格截断 + 谓词过滤

def test_build_truncates_strictly_and_filters_at_read(tmp_path, monkeypatch):
    captured = []
    real = pq.read_table

    def spy(path, **kw):
        captured.append(kw.get("filters"))
        return real(path, **kw)

    monkeypatch.setattr(pq, "read_table", spy)
    root = make_store(tmp_path / "src", synthetic.synth_times())     # 含留出段/锁箱段（哨兵 NaN）
    mp = json.load(open(os.path.join(root, "bars", "XAUUSD", "H1", "meta.json"), encoding="utf-8"))
    mp["login"], mp["server"], mp["source_root"] = "12345", "some-server", r"C:\secret"
    with open(os.path.join(root, "bars", "XAUUSD", "H1", "meta.json"), "w", encoding="utf-8") as f:
        json.dump(mp, f)
    out = tmp_path / "view"
    s = build_view(root, out)
    vbars = pd.read_parquet(os.path.join(out, "bars", "XAUUSD", "H1", "data.parquet"))
    t = pd.to_datetime(vbars["time"])
    src = synthetic.synth_times()
    n_expected = int(((src >= VIEW_START) & (src < VIEW_END)).sum())
    assert len(vbars) == n_expected and int((t >= VIEW_END).sum()) == 0
    assert t.max() < VIEW_END and t.min() >= VIEW_START and t.is_monotonic_increasing
    assert not t.isna().any()
    build_calls = [f for f in captured if f is not None]             # 构建的读取带了过滤
    assert len(build_calls) == 1
    assert "2023-10-24 00:00:00" in str(build_calls[0])
    assert "2017-01-01 00:00:00" in str(build_calls[0])
    vm = json.load(open(os.path.join(out, "bars", "XAUUSD", "H1", "meta.json"), encoding="utf-8"))
    vj = json.load(open(os.path.join(out, "view.json"), encoding="utf-8"))
    for payload in (vm, vj):
        text = json.dumps(payload)
        assert "login" not in text and "server" not in text and "secret" not in text
        assert payload["source_identity"]["content_sha256"] == mp["data_sha256"]
    assert vm["source_cutoff"] == "2025-10-24T00:00:00" and vm["rows"] == len(vbars)
    assert vm["content_sha256"] == s["content_sha256"]


# ---------------------------------------------------------------- 2) 网格规则（冬/夏/节假日/提前收盘）

def test_calendar_rules_derive_the_explicit_scenario():
    times = scenario_times()
    cal = derive_calendar(times)
    r = cal["rules"]
    assert r["daily_grade"]["segments"] == []                         # 场景没有日线级残段
    fb = r["fallback"]
    assert fb["daily_break_utc_hour.est"] == 21 and fb["daily_break_utc_hour.edt"] == 20
    assert fb["friday_last_bar_utc.est"] == 20 and fb["friday_last_bar_utc.edt"] == 19
    assert fb["sunday_session_utc.est"] == [22, 23] and fb["sunday_session_utc.edt"] == [23]
    assert len(r["daily_break_utc_hour_segments"]) == 2               # 冬/夏各一段（全域）
    assert len(r["friday_last_bar_utc_segments"]) == 2
    assert len(r["sunday_session_utc_segments"]) == 2
    got_hol = {e["date"] for e in r["holidays"]}
    assert got_hol == HOLIDAYS                                        # 周四整天 + 周日整天
    assert {e["date"]: e["last_bar_utc_hour"] for e in r["early_closes"]} == EARLY_CLOSE
    assert {pd.Timestamp(d).weekday() for d in got_hol} >= {3, 6}
    grid = expand_grid(cal)
    assert set(grid) == set(times)                                    # 推导逐位复现场景
    assert grid == sorted(grid) and len(grid) == len(times)


# ---------------------------------------------------------------- 3) 双向核差四类（与空清单）

def test_diff_reports_all_four_categories_bidirectionally():
    clean = scenario_times()
    cal = derive_calendar(clean)
    drop_a = pd.to_datetime(["2019-05-15 10:00", "2019-05-15 11:00", "2019-05-15 12:00"])
    drop_b = pd.to_datetime(["2019-05-08 14:00"])
    extra = pd.Timestamp("2019-05-18 15:00")                          # 周六（EDT）
    dup = pd.Timestamp("2019-05-06 09:00")
    mask = ~pd.to_datetime(pd.Series(clean)).isin(set(drop_a) | set(drop_b)).to_numpy()
    actual = list(pd.DatetimeIndex(clean[mask])) + [extra, dup]     # dup 多一次 → 重复 2 根
    out = diff_grid(expand_grid(cal), actual, cal, view_end=VIEW_END)
    c = out["counts"]
    assert c["missing_bars"] == 4 and c["missing_runs"] == 2          # 3 根 + 1 根
    assert c["extra_bars"] == 1 and c["duplicate_bars"] == 1
    assert c["normal_closure_bars"] > 0 and c["grid_expected_bars"] == len(clean)
    causes = {g["start"]: g["cause"] for g in out["gaps"]}
    assert causes["2019-05-15T10:00:00"] == "unexpected" and causes["2019-05-08T14:00:00"] == "micro_gap"
    ends = {g["start"]: g["end"] for g in out["gaps"]}
    assert ends["2019-05-15T10:00:00"] == "2019-05-15T13:00:00"       # 恢复首根
    assert ends["2019-05-08T14:00:00"] == "2019-05-08T15:00:00"
    extras = [e for e in out["entries"] if e["kind"] == "extra_bar"]
    assert len(extras) == 1 and extras[0]["cause"] == "weekend" and extras[0]["data_actual_bars"] == 1
    assert [e for e in out["entries"] if e["kind"] == "duplicate_bar"][0]["data_actual_bars"] == 2
    assert len(out["known_gaps"]) == 2
    assert out["known_gaps"] == sorted(out["known_gaps"], key=lambda g: g["start"])
    kinds = {e["kind"] for e in out["entries"]}
    assert kinds == {"missing_bar_run", "extra_bar", "duplicate_bar", "normal_closure"}
    by_cause = out["normal_closure_counts_by_cause"]
    assert {"weekend", "daily_break", "holiday", "early_close"} <= set(by_cause)
    # 空清单也要有核差结果：干净场景 → 四类计数齐全、登记清单为空
    empty = diff_grid(expand_grid(cal), list(clean), cal, view_end=VIEW_END)
    assert empty["gaps"] == [] and empty["known_gaps"] == []
    assert empty["counts"]["missing_bars"] == 0 and empty["counts"]["extra_bars"] == 0
    assert empty["counts"]["duplicate_bars"] == 0 and empty["counts"]["normal_closure_bars"] > 0
    assert {e["kind"] for e in empty["entries"]} == {"normal_closure"}


# ---------------------------------------------------------------- 4) 规范化 SHA 稳定性

def test_normalized_sha_is_stable_under_key_order_whitespace_tz():
    a = {"schema": 1, "gaps": [{"start": "2019-05-08T14:00:00", "end": "2019-05-08T15:00:00",
                                "cause": "micro_gap"}]}
    b = {"gaps": [{"cause": "micro_gap", "end": "2019-05-08T15:00:00",
                   "start": "2019-05-08T14:00:00"}], "schema": 1}
    assert sha256_json(a) == sha256_json(b)                           # 键序无关
    assert sha256_json(a) != sha256_json({**a, "gaps": []})           # 内容变即变
    tz_aware = [("2019-05-08T14:00:00+00:00", "2019-05-08T15:00:00+00:00")]
    assert gaps_list_sha256(tz_aware) == gaps_list_sha256([("2019-05-08T14:00:00",
                                                            "2019-05-08T15:00:00")])
    assert gaps_list_sha256([]) == gaps_list_sha256(())               # 空清单是确定值
    assert gaps_list_sha256([("2019-05-08T14:00:00", "2019-05-08T15:00:00")]) != gaps_list_sha256([])


# ---------------------------------------------------------------- 5) 带缺口的逐折覆盖

def test_fold_coverage_marks_gapped_folds_and_reset_positions():
    times = synthetic.synth_times(start="2017-01-01", end="2023-10-24")
    gap_a, gap_b = pd.Timestamp("2021-03-01"), pd.Timestamp("2021-04-01")
    t = pd.to_datetime(pd.Series(times))
    kept = times[(t < gap_a) | (t >= gap_b)]
    first_after = pd.to_datetime(pd.Series(kept))
    first_after = first_after[first_after >= gap_b].iloc[0]
    gaps = [{"start": gap_a.isoformat(), "end": first_after.isoformat(), "cause": "unexpected"}]
    cov = fold_coverage(kept, gaps)
    assert cov["summary"]["n_folds_effective"] == len(cov["folds"]) == 9   # 2017-01 → 2023-10
    assert 4.4 < cov["summary"]["oos_years_calendar"] < 4.6
    assert cov["summary"]["oos_years_bars"] is not None
    hit = [f for f in cov["folds"] if pd.Timestamp(f["test_start"]) <= gap_a]
    hit = [f for f in hit if pd.Timestamp(f["test_end"]) > gap_a]
    assert len(hit) == 1 and hit[0]["post_gap_segments"] == 1 and hit[0]["n_segments"] == 2
    g = hit[0]["gaps_in_slice"][0]
    assert g["caused_cut"] is True and g["reset_at"] == first_after.isoformat()
    assert hit[0]["segments"][1]["start"] == first_after.isoformat()
    for f in cov["folds"]:
        if f is not hit[0]:
            assert f["n_segments"] == 1 and f["post_gap_segments"] == 0 and f["gaps_in_slice"] == []
    # 归段口径：gaps_in_slice 只列与运行切片的实际 bar 相交的缺口（切片末根早于测试窗末）
    for f in cov["folds"]:
        for gg in f["gaps_in_slice"]:
            assert pd.Timestamp(gg["start"]) < pd.Timestamp(f["test_end"])
            assert pd.Timestamp(gg["end"]) > pd.Timestamp(f["warmup_slice_start"])
    assert cov["summary"]["folds_with_gaps"] == 1
    tail = cov["summary"]["residual_tail"]
    assert tail is not None and tail["start"] == "2023-07-01T00:00:00" and tail["bars"] > 0
    # 每个受影响折的切片归段（diff 的 fold_slices 与覆盖表同一公式）
    slices = fold_slices_from_times(kept, warmup_bars=200)
    assert any(f["n"] == hit[0]["n"] and pd.Timestamp(f["start"]) <= gap_a for f in slices)


# ---------------------------------------------------------------- 6) 试次身份随缺口清单变化

def test_trial_identity_changes_with_normalized_gap_list():
    kw = {"strategy_sha": "a" * 64, "data_sha256": "v2:b", "cost_version": "spread-only"}
    slot = proto.SLOT_BY_ID["trend_only"]
    empty = proto.trial_identity(slot, gaps_sha256=gaps_list_sha256([]), **kw)
    one = proto.trial_identity(slot, gaps_sha256=gaps_list_sha256(
        [("2021-03-01T00:00:00", "2021-04-01T00:00:00")]), **kw)
    assert empty["trial_key"] != one["trial_key"]
    assert one["identity"]["gaps_sha256"] == gaps_list_sha256([("2021-03-01T00:00:00",
                                                                "2021-04-01T00:00:00")])


# ---------------------------------------------------------------- 7) 冻结与三种不符

def _build_frozen_view(tmp_path) -> Path:
    times = scenario_times()
    drop = ~pd.to_datetime(pd.Series(times)).isin(
        pd.to_datetime(["2019-05-15 10:00", "2019-05-15 11:00", "2019-05-15 12:00",
                        "2019-05-08 14:00"])).to_numpy()
    actual = pd.DatetimeIndex(times[drop])
    root = make_store(tmp_path / "src", actual)
    view = tmp_path / "view"
    build_view(root, view)
    _rebuild_frozen_view_files(view)
    from mt5quant.research.iterate.devview import artifact_path, read_json
    assert read_json(artifact_path(view, "freeze.json")) == verify_freeze(view / "freeze.json")
    return view


def _append_byte(path):
    with open(path, "ab") as f:
        f.write(b"\x00")


def _truncate_last_byte(path):
    with open(path, "r+b") as f:
        f.truncate(os.fstat(f.fileno()).st_size - 1)


def test_freeze_verifies_and_rejects_three_mismatches(tmp_path):
    view = _build_frozen_view(tmp_path)
    fz = verify_freeze(view / "freeze.json")                          # 未篡改 → 通过
    assert fz["gaps"]["count"] == 2 and len(fz["gaps"]["sha256"]) == 64
    # 源 meta 字节 sha256 绑定（T241 复核意见 2）：进 freeze、verify 对照 view meta 核验
    meta_path = view / "bars" / "XAUUSD" / "H1" / "meta.json"
    vm = json.load(open(meta_path, encoding="utf-8"))
    original_meta_sha = vm["source_meta_sha256"]
    assert fz["source_identity"]["meta_sha256"] == original_meta_sha
    _rewrite(meta_path, lambda p: {**p, "source_meta_sha256": "0" * 64})
    with pytest.raises(FreezeError, match="源 meta 字节 sha256 不符"):
        verify_freeze(view / "freeze.json")
    _rewrite(meta_path, lambda p: {**p, "source_meta_sha256": original_meta_sha})
    verify_freeze(view / "freeze.json")
    ledger_path = tmp_path / "shadow.jsonl"
    parquet = view / "bars" / "XAUUSD" / "H1" / "data.parquet"
    # 三种不符各一条：缺口清单、逐折表、视图内容——都在读行情、占位之前被拒
    cases = {
        "gaps": (lambda: _rewrite(view / "gaps" / "known_gaps.json",
                                  lambda p: {**p, "gaps": [{**p["gaps"][0],
                                                            "start": "2019-05-15T11:00:00"}]
                                             + p["gaps"][1:]}), lambda: None),
        "folds": (lambda: _rewrite(view / "folds" / "coverage.json",
                                   lambda p: {**p, "summary": {**p["summary"],
                                                               "n_folds_effective": 99}}),
                  lambda: None),
        "视图": (lambda: _append_byte(parquet), lambda: _truncate_last_byte(parquet)),
    }
    for what, (tamper, restore) in cases.items():
        ledger = ShadowTrialLedger(str(ledger_path), round_id=ROUND, max_trials=8)
        try:
            tamper()
            with pytest.raises(runner.ProtocolError, match="frozen-view 冻结核对失败") as ei:
                runner.run_round1(data_root=str(view), ledger=ledger,
                                  sessions_path=str(runner.SESSIONS_PATH),
                                  log=lambda *_: None, git=GIT, frozen_view=str(view / "freeze.json"),
                                  **REH)
            assert what in str(ei.value)                              # 三种不符各有各的说明
            assert ledger.used() == 0                                 # 任何占位之前拒绝
        finally:
            restore()
            _rebuild_frozen_view_files(view)                          # 还原工件与冻结，再试下一种
            if hasattr(ledger, "close"):
                ledger.close()
    verify_freeze(view / "freeze.json")                               # 全部还原后核对恢复通过


def _rewrite(path, fn):
    payload = json.load(open(path, encoding="utf-8"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fn(payload), f, ensure_ascii=False, indent=1)


def _rebuild_frozen_view_files(view: Path) -> None:
    """还原被篡改的工件（重跑整条链最省事：数据没变，所有指纹都恢复原值）。"""
    from mt5quant.research.iterate.devview import artifact_path
    from mt5quant.research.iterate.devview_freeze import make_freeze
    times = pd.read_parquet(artifact_path(view, "bars", "XAUUSD", "H1", "data.parquet"))["time"]
    actual = pd.DatetimeIndex(pd.to_datetime(times))
    cal = derive_calendar(actual)
    write_json(artifact_path(view, "calendar", "XAUUSD-H1.json"), cal)
    out = diff_grid(expand_grid(cal), list(actual), cal, view_end=VIEW_END,
                    fold_slices=fold_slices_from_times(actual, warmup_bars=200))
    write_json(artifact_path(view, "gaps", "known_gaps.json"),
               {"schema": 1, "symbol": "XAUUSD", "timeframe": "H1", "gaps": out["gaps"],
                "known_gaps": out["known_gaps"], "counts": out["counts"]})
    write_json(artifact_path(view, "folds", "coverage.json"), fold_coverage(actual, out["gaps"]))
    write_json(artifact_path(view, "freeze.json"),
               make_freeze(view, repo_root=REPO_ROOT,
                           tool_relpaths=("src/mt5quant/research/iterate/devview.py",)))
