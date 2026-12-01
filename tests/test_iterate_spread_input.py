"""B2 迭代线：点差输入——评审 R3（tick 水位必须严格早于留出段首根，否则拒绝装载）、
S3（统计量校验；缺桶回退取有效小时的最大 p90；min_days 取调用方/policy 的值）、
RS5（薄桶：有统计但覆盖不足 20 天的小时，装配成本前去掉）、RS6（水位与模型互相核对；
记整份文件与"模型 + 水位"的指纹）。夹具是合成的点差缓存（三统计量互不相同、非零、
17 点缺桶、3 点薄桶），不含任何真实 tick。"""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate.evaluator import build_costs, cost_version, entry_policy, scaled
from mt5quant.research.iterate.ledger import canonical_json
from mt5quant.research.iterate.spread_input import (
    SpreadInputError,
    bound_to_ms,
    describe_model,
    effective_model,
    hour_table,
    load_spread_model,
    spread_summary,
    thin_hours,
)

HOLDOUT_START = pd.Timestamp("2023-10-24T00:00:00")
ROWS_PER_HOUR = 1000


def ms(iso: str) -> int:
    return int(pd.Timestamp(iso).tz_localize("UTC").value // 1_000_000)


def payload(*, thin_hour: int | None = None, days: int = 210) -> dict:
    hours = {}
    for h in range(24):
        if h == 17:
            continue
        base = (h + 1) * 1e-5                     # 每小时互不相同 → 能分辨"按哪个小时成交"
        hours[str(h)] = {"median": base * 0.8, "p90": base, "p99": base * 1.4,
                         "n": ROWS_PER_HOUR, "n_days": (5 if h == thin_hour else days)}
    return {"mode": "relative", "sampling": "bar_open_m1", "bucket_tz": "America/New_York",
            "per_symbol": {"XAUUSD": hours}, "overall_median": {"XAUUSD": 1e-5}}


def write_cache(path, *, pl=None, last="2023-10-20T21:00:00", first="2023-01-01T00:00:00",
                drop_wm=False, break_sha=False, mode="relative", rows=None) -> str:
    pl = payload() if pl is None else pl
    n = sum(h["n"] for h in pl["per_symbol"]["XAUUSD"].values())
    doc = {"version": 2, "mode": mode,
           "watermarks": {} if drop_wm else {
               "XAUUSD": {"rows": n * 10 if rows is None else rows,
                          "first_msc": ms(first), "last_msc": ms(last)}},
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
    assert info["missing_hours_ny"] == [17] and info["thin_hours_ny"] == []
    assert info["bound"] == HOLDOUT_START.isoformat()
    assert len(info["spread_model_sha256"]) == 64 and info["tick_rows"] == 230000
    assert info["watermark_check"] == {"hour_samples_total": 23000, "max_hour_n_days": 210,
                                       "watermark_span_days": 293}
    with open(p, "rb") as f:                                      # 整份文件的 sha256（RS6）
        assert info["spread_file_sha256"] == hashlib.sha256(f.read()).hexdigest()
    assert len(info["spread_input_sha256"]) == 64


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
    with pytest.raises(SpreadInputError, match="不可解析"):
        load_spread_model(write_cache(tmp_path / "rows.json", rows=0), "XAUUSD", bound=HOLDOUT_START)


def test_tampered_or_wrong_basis_cache_is_refused(tmp_path):
    with pytest.raises(SpreadInputError, match="model_sha256"):
        load_spread_model(write_cache(tmp_path / "sha.json", break_sha=True), "XAUUSD",
                          bound=HOLDOUT_START)
    with pytest.raises(SpreadInputError, match="口径"):
        load_spread_model(write_cache(tmp_path / "abs.json", mode="absolute"), "XAUUSD",
                          bound=HOLDOUT_START)


# ---------------------------------------------------------------- RS6：水位与模型互相核对

def test_watermark_must_be_consistent_with_the_model(tmp_path):
    """水位是自报字段：样本数之和不能超过 tick 行数；覆盖天数不能超过水位跨度的日期数。"""
    p = write_cache(tmp_path / "fewer_rows.json", rows=23000 - 1)
    with pytest.raises(SpreadInputError, match="超过水位里的 tick 行数"):
        load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    # 把 last_msc 改早，跨度容不下 210 个日期：拒绝
    p = write_cache(tmp_path / "short_span.json", first="2023-09-01T00:00:00",
                    last="2023-10-01T00:00:00")
    with pytest.raises(SpreadInputError, match="最多只有"):
        load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    # 跨度刚好容得下（210 天覆盖，水位 210 天）：接受
    p = write_cache(tmp_path / "just_enough.json", first="2023-03-15T00:00:00",
                    last="2023-10-10T21:00:00")
    _, info = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    assert info["watermark_check"]["watermark_span_days"] >= 210


def test_watermark_is_bound_into_the_input_fingerprint(tmp_path):
    """改水位元组 → "模型 + 水位"的输入指纹变 → 成本版本串变（RS6：水位不再是不留痕的自报字段）。"""
    a = write_cache(tmp_path / "a.json", last="2023-10-20T21:00:00")
    b = write_cache(tmp_path / "b.json", last="2023-10-19T21:00:00")
    _, ia = load_spread_model(a, "XAUUSD", bound=HOLDOUT_START)
    _, ib = load_spread_model(b, "XAUUSD", bound=HOLDOUT_START)
    assert ia["spread_model_sha256"] == ib["spread_model_sha256"]       # 模型负载没变
    assert ia["spread_input_sha256"] != ib["spread_input_sha256"]
    assert ia["spread_file_sha256"] != ib["spread_file_sha256"]
    assert cost_version(ia) != cost_version(ib)
    assert cost_version(ia) == cost_version(ia) and cost_version(ia).startswith("spread-only")
    assert cost_version("ab" * 32) != cost_version("cd" * 32)


# ---------------------------------------------------------------- S3：小时表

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
    p = write_cache(tmp_path / "m.json", pl=payload(thin_hour=3))    # 3 点只覆盖 5 天
    model, info = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    assert sorted(info["missing_hours_ny"]) == [3, 17]                # 缺省 20 天
    assert info["thin_hours_ny"] == [3] and info["covered_hours"] == [
        h for h in range(24) if h not in (3, 17)]
    assert hour_table(model, "XAUUSD", stat="p90")[3] == pytest.approx(24e-5)
    lenient, info2 = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START, min_days_per_hour=5)
    assert lenient.missing_hours("XAUUSD", min_days_per_hour=5) == (17,)
    assert info2["thin_hours_ny"] == []
    assert hour_table(lenient, "XAUUSD", stat="p90", min_days_per_hour=5)[3] == pytest.approx(4e-5)


def test_describe_model_marks_missing_and_thin_hours(tmp_path):
    p = write_cache(tmp_path / "m.json", pl=payload(thin_hour=3))
    model, _ = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    d = describe_model(model, "XAUUSD")
    assert d["17"] is None and d["3"]["thin"] is True and d["3"]["n_days"] == 5
    assert d["4"]["n_days"] == 210 and d["4"]["p90"] == pytest.approx(5e-5)


def test_model_with_no_valid_hour_is_refused():
    m = SpreadModel({"XAUUSD": {h: SpreadStat(1e-5, 1e-5, 1e-5, 10, 1) for h in range(24)}},
                    {"XAUUSD": 1e-5}, mode="relative", sampling="bar_open_m1")
    with pytest.raises(ValueError):
        hour_table(m, "XAUUSD")


# ---------------------------------------------------------------- RS5：薄桶

def test_thin_bucket_is_dropped_before_assembly_and_exits_at_max_valid_p90(tmp_path):
    """薄桶（3 点，5 天，p90 很小）：开仓侧并入禁入；平仓侧取有效小时的最大 p90，
    不论引擎是否带 min_days_per_hour；×1.5 / ×2 / 滑点敏感性继承同一条规则。"""
    pl = payload(thin_hour=3)
    pl["per_symbol"]["XAUUSD"]["3"]["p90"] = 1e-7                   # 薄桶自己的 p90 很小
    p = write_cache(tmp_path / "thin.json", pl=pl)
    raw, info = load_spread_model(p, "XAUUSD", bound=HOLDOUT_START)
    assert info["thin_hours_ny"] == [3]
    assert thin_hours(raw, "XAUUSD") == [3]
    assert raw.spread_p90("XAUUSD", 3, price=2000.0) == pytest.approx(2e-4)   # 原始模型：用自己的 p90
    eff, dropped = effective_model(raw, "XAUUSD")
    assert dropped == [3] and eff is not raw
    assert 3 not in eff.to_dict()["per_symbol"]["XAUUSD"]
    assert eff.spread_p90("XAUUSD", 3, price=2000.0) == pytest.approx(24e-5 * 2000.0)   # 最大有效 p90
    assert eff.missing_hours("XAUUSD") == (3, 17)                   # 不带阈值也把薄桶当缺桶
    # 没有薄桶：原样返回同一个对象
    clean, _ = load_spread_model(write_cache(tmp_path / "clean.json"), "XAUUSD", bound=HOLDOUT_START)
    same, none = effective_model(clean, "XAUUSD")
    assert same is clean and none == []
    # 全是薄桶 → 拒绝（不能退回全表）
    all_thin = SpreadModel({"XAUUSD": {h: SpreadStat(1e-5, 1e-5, 1e-5, 10, 2) for h in range(24)}},
                           {"XAUUSD": 1e-5}, mode="relative", sampling="bar_open_m1")
    with pytest.raises(SpreadInputError, match="没有任何有效小时"):
        effective_model(all_thin, "XAUUSD")


def test_build_costs_uses_the_effective_model_and_policy_forbids_thin_hours(tmp_path):
    pl = payload(thin_hour=3)
    pl["per_symbol"]["XAUUSD"]["3"]["p90"] = 1e-7
    raw, _ = load_spread_model(write_cache(tmp_path / "thin.json", pl=pl), "XAUUSD",
                               bound=HOLDOUT_START)
    costs = build_costs(raw, "XAUUSD")
    assert costs.spread.missing_hours("XAUUSD") == (3, 17)          # 装配进去的是有效模型
    assert costs.spread_p90("XAUUSD", 3, price=2000.0) == pytest.approx(24e-5 * 2000.0)
    assert costs.slippage("XAUUSD", 3, price=2000.0) == 0.0          # 基础口径：额外滑点 0
    for factor in (1.5, 2.0):
        sc = scaled(costs, factor)
        assert sc.spread_p90("XAUUSD", 3, price=2000.0) == pytest.approx(24e-5 * 2000.0 * factor)
        assert sc.spread_p90("XAUUSD", 4, price=2000.0) == pytest.approx(5e-5 * 2000.0 * factor)
    slip = build_costs(raw, "XAUUSD", slippage_fraction=0.1)
    assert slip.slippage("XAUUSD", 3, price=2000.0) == pytest.approx(0.1 * 24e-5 * 2000.0)
    with pytest.raises(ValueError):
        build_costs(raw, "XAUUSD", slippage_fraction=-0.1)
    # 禁入政策与成本用同一个有效模型：薄桶并入禁入
    from mt5data.sessions import load_session_policy
    from mt5quant.research.iterate.runner import SESSIONS_PATH
    policy = load_session_policy(str(SESSIONS_PATH))
    merged = entry_policy(policy, "XAUUSD", costs.spread)
    assert set(merged.forbidden_hours_ny["XAUUSD"]) >= {3, 17}


def test_spread_summary_reports_coverage_removal_tradable_fallback_and_fingerprints(tmp_path):
    """裁决六 B6：A1 审整份模型——24 小时原始覆盖天数、原缺桶、被剔除的薄桶、最终可开小时、
    回退 p90、三个指纹。"""
    pl = payload(thin_hour=3)
    pl["per_symbol"]["XAUUSD"]["3"]["p90"] = 1e-7
    raw, info = load_spread_model(write_cache(tmp_path / "thin.json", pl=pl), "XAUUSD", bound=HOLDOUT_START)
    summary = spread_summary(raw, info, "XAUUSD")
    hours = summary["hours_ny"]
    assert hours["17"] == {"n_days": None, "n": None, "p90": None, "thin": False, "tradable": False}
    assert hours["3"]["n_days"] == 5 and hours["3"]["thin"] is True and hours["3"]["tradable"] is False
    assert hours["4"]["n_days"] == 210 and hours["4"]["tradable"] is True and hours["4"]["p90"] == pytest.approx(5e-5)
    assert summary["raw_missing_hours"] == [17] and summary["thin_hours_removed"] == [3]
    assert summary["tradable_hours"] == [h for h in range(24) if h not in (3, 17)]
    assert summary["n_tradable_hours"] == 22 and summary["fallback_p90"] == pytest.approx(24e-5)
    assert summary["min_days_per_hour"] == 20
    assert summary["spread_model_sha256"] == info["spread_model_sha256"]
    assert summary["spread_input_sha256"] == info["spread_input_sha256"]
    assert summary["spread_file_sha256"] == info["spread_file_sha256"]
    assert summary["tick_first_utc"] == info["tick_first_utc"] and summary["tick_rows"] == info["tick_rows"]
