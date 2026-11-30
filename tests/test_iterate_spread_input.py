"""B2 迭代线：点差输入——评审 R3（tick 水位必须严格早于留出段首根，否则拒绝装载）
与 S3（统计量校验；缺桶回退取有效小时的最大 p90；min_days 取调用方/policy 的值）。
夹具是合成的点差缓存（三统计量互不相同、非零、17 点缺桶），不含任何真实 tick。"""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate.ledger import canonical_json
from mt5quant.research.iterate.spread_input import (
    SpreadInputError,
    bound_to_ms,
    describe_model,
    hour_table,
    load_spread_model,
)

HOLDOUT_START = pd.Timestamp("2023-10-24T00:00:00")


def ms(iso: str) -> int:
    return int(pd.Timestamp(iso).tz_localize("UTC").value // 1_000_000)


def payload(*, short_hour: int | None = None) -> dict:
    hours = {}
    for h in range(24):
        if h == 17:
            continue
        base = (h + 1) * 1e-5                     # 每小时互不相同 → 能分辨"按哪个小时成交"
        hours[str(h)] = {"median": base * 0.8, "p90": base, "p99": base * 1.4,
                         "n": 1000, "n_days": (5 if h == short_hour else 210)}
    return {"mode": "relative", "sampling": "bar_open_m1", "bucket_tz": "America/New_York",
            "per_symbol": {"XAUUSD": hours}, "overall_median": {"XAUUSD": 1e-5}}


def write_cache(path, *, pl=None, last="2023-10-20T21:00:00", first="2023-01-01T00:00:00",
                drop_wm=False, break_sha=False, mode="relative") -> str:
    pl = payload() if pl is None else pl
    doc = {"version": 2, "mode": mode,
           "watermarks": {} if drop_wm else {
               "XAUUSD": {"rows": 1000, "first_msc": ms(first), "last_msc": ms(last)}},
           "model": pl,
           "model_sha256": "0" * 64 if break_sha else hashlib.sha256(
               canonical_json(pl).encode()).hexdigest()}
    path.write_text(json.dumps(doc), encoding="utf-8")
    return str(path)


def test_bound_to_ms_is_strict():
    assert bound_to_ms(HOLDOUT_START) == ms("2023-10-24T00:00:00")


def test_watermark_before_bound_is_accepted(tmp_path):
    p = write_cache(tmp_path / "spread_model.json")
    model, info = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    assert isinstance(model, SpreadModel)
    assert info["tick_last_utc"].startswith("2023-10-20T21:00:00")
    assert info["tick_first_utc"].startswith("2023-01-01T00:00:00")
    assert info["missing_hours_ny"] == [17] and info["bound"] == HOLDOUT_START.isoformat()
    assert len(info["spread_model_sha256"]) == 64 and info["tick_rows"] == 1000


def test_watermark_at_or_after_bound_is_refused(tmp_path):
    for last in ("2023-10-24T00:00:00",               # 等于上界：也算越界（严格小于）
                 "2023-10-24T00:00:00.001",
                 "2026-10-28T00:00:00"):             # 现用的 2026 年模型：锁箱期之后
        p = write_cache(tmp_path / f"wm{last[:13].replace('-', '').replace('T', '')}.json",
                        last=last)
        with pytest.raises(SpreadInputError, match="不早于研究上界"):
            load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)


def test_missing_or_bad_watermark_is_refused(tmp_path):
    p = write_cache(tmp_path / "nowm.json", drop_wm=True)
    with pytest.raises(SpreadInputError, match="水位"):
        load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    p = write_cache(tmp_path / "neg.json", first="2023-11-01T00:00:00")
    with pytest.raises(SpreadInputError):
        load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    with pytest.raises(SpreadInputError):
        load_spread_model(tmp_path / "does-not-exist.json", "XAUUSD", bound=HOLDOUT_START)
    with pytest.raises(SpreadInputError, match="不在点差缓存"):
        load_spread_model(write_cache(tmp_path / "ok.json"), "EURUSD", bound=HOLDOUT_START)


def test_tampered_or_wrong_basis_cache_is_refused(tmp_path):
    with pytest.raises(SpreadInputError, match="model_sha256"):
        load_spread_model(write_cache(tmp_path / "sha.json", break_sha=True), "XAUUSD",
                          bound=HOLDOUT_START)
    with pytest.raises(SpreadInputError, match="口径"):
        load_spread_model(write_cache(tmp_path / "abs.json", mode="absolute"), "XAUUSD",
                          bound=HOLDOUT_START)


def test_hour_table_validates_stat_and_falls_back_to_max_p90(tmp_path):
    p = write_cache(tmp_path / "m.json")
    model, _ = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    p90 = hour_table(model, "XAUUSD", stat="p90")
    med = hour_table(model, "XAUUSD", stat="median")
    p99 = hour_table(model, "XAUUSD", stat="p99")
    assert p90[16] == pytest.approx(17e-5) and p90[18] == pytest.approx(19e-5)
    assert not np.allclose(p90, med) and not np.allclose(p90, p99)   # 三个统计量分得开
    assert p90[17] == pytest.approx(24e-5)                            # 缺桶：最大 p90（24 点）
    assert med[17] == pytest.approx(24e-5)                            # median 口径也回退到最大 p90
    assert p99[17] == pytest.approx(24e-5)
    with pytest.raises(ValueError):
        hour_table(model, "XAUUSD", stat="p50")
    with pytest.raises(ValueError):
        hour_table(model, "XAUUSD", stat="median", min_days_per_hour=10 ** 9)


def test_min_days_threshold_comes_from_caller(tmp_path):
    p = write_cache(tmp_path / "m.json", pl=payload(short_hour=3))    # 3 点只覆盖 5 天
    model, info = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    assert sorted(info["missing_hours_ny"]) == [3, 17]                # 缺省 20 天
    assert hour_table(model, "XAUUSD", stat="p90")[3] == pytest.approx(24e-5)
    lenient, _ = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START, min_days_per_hour=5)
    assert lenient.missing_hours("XAUUSD", min_days_per_hour=5) == (17,)
    assert hour_table(lenient, "XAUUSD", stat="p90", min_days_per_hour=5)[3] == pytest.approx(4e-5)


def test_describe_model_marks_insufficient_hours(tmp_path):
    p = write_cache(tmp_path / "m.json", pl=payload(short_hour=3))
    model, _ = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    d = describe_model(model, "XAUUSD")
    assert d["17"] is None and d["3"] is None
    assert d["4"]["n_days"] == 210 and d["4"]["p90"] == pytest.approx(5e-5)


def test_model_with_no_valid_hour_is_refused():
    m = SpreadModel({"XAUUSD": {h: SpreadStat(1e-5, 1e-5, 1e-5, 10, 1) for h in range(24)}},
                    {"XAUUSD": 1e-5}, mode="relative", sampling="bar_open_m1")
    with pytest.raises(ValueError):
        hour_table(m, "XAUUSD")
