"""D127 生产端第三批③：日权成本构造、模型校验与计价侧分母对账（codex 2026-12-02 裁决第三节 3、第四节批次表第三批）。

- `validate_day_id(value)`：严格往返一致的 `YYYY-MM-DD`（`date.fromisoformat` 后 `isoformat()` 须得原串）。
- `denominator_id_for_days(day_ids)`：`d61c-days-v1:` + SHA-256(去重升序日清单的 UTF-8 紧凑 JSON 数组) 的前 16 位；
  裁决手例 `["2027-01-04","2027-01-05"]` → `d61c-days-v1:87d9aaf7c6519a54`（本文件用标准库独立复算）。
- `day_equal_weight_cost({day: [该日各信号成本]})` → `DayEqualCost(numerator, denominator, c, day_ids, per_day_means)`：
  每个 UTC 日一份权重——分子 = 逐日平均成本之和（R），分母 = 参与的 UTC 日数（正整数），`c = numerator / denominator`；
  同日多信号只改该日均值、不改分母。手例：D1 三信号各 .05R + D2 一信号 .07R → numerator ≈ .12R、denominator 2、c ≈ .06R；
  按行平均的 .055R 不是这个口径。
- `cost_pair` / `_validate_cost`：日权 `per_pair` 恰收 `c,n,source,numerator,denominator`；只有 `denominator` 是新增的正整数
  字段（拒 bool）；`numerator` 是非负有限 R 数（允许小数和零）；`c` 须等于所存分子除以分母的 binary64 商（禁从 `c*n` 补造）；
  行权仍恰收 `{c,n,source}`。
- `PricingRecord`：已计价且 `weighting=="day"` 的记录须给合格 ID（`re.fullmatch` 全串）；行权沿用既有非空串规则；未计价整组 null 照旧。
- `reconcile_day_pricing(pricing, opportunities, cost_of, *, source=None, model=None)`：计价侧分母对账——同一批机会（逐个
  `Opportunity`，须属同一 局面|动作）→ 逐日聚合 → 日数 → 复算 ID 与 c；给了 `source`/`model` 时另核 `source` 所指成本桶与模型
  里该对的分子分母。短哈希本身不能证明日内信号相同，所以聚合由这批机会自己驱动。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from datetime import date

import pytest

from mt5quant.prob import model_v2 as mv
from mt5quant.prob.model_v2 import ModelSchemaError, PricingRecord, build_model_v2
from tests.test_prob_model_v2 import (_estimator_v2a, _model_kwargs, _opportunity,
                                      _pricing, _tk)

SOURCE = "synthetic:day-bucket"
MODEL_SOURCE = "synthetic:flat-0.05R"      # v2a 夹具 per_cell 的 cost_source（模型内须一致）
D1, D2, D3 = "2027-01-04", "2027-01-05", "2027-01-08"
DAY_ID = "d61c-days-v1:87d9aaf7c6519a54"   # {D1, D2}
HAND = {D1: [0.05, 0.05, 0.05], D2: [0.07]}
# 手例的逐日均值按定义独立复算：D1 的均值是 fsum([.05]*3)/3，binary64 商为 0.05000000000000001
# （不是精确的 .05）；分子 = fsum(逐日均值) = 0.12000000000000002，商 = 分子/2 = 0.06000000000000001
M1 = math.fsum([0.05, 0.05, 0.05]) / 3
M2 = 0.07
NUM = math.fsum([M1, M2])                  # 手例分子（逐日均值之和）


def _bits(x) -> bytes:
    return struct.pack(">d", x)


def _cost_block(entry, *, weighting="day"):
    return {"unit": "R", "weighting": weighting, "per_pair": {"S1|A3": entry}}


def _day_pair(**over) -> dict:
    kw = dict(c=0.06, n=4, source=SOURCE, numerator=0.12, denominator=2)
    kw.update(over)
    return mv.cost_pair(**kw)


def _v2a_model(entry, *, weighting="day") -> dict:
    return build_model_v2(**_model_kwargs(estimator=_estimator_v2a(),
                                          cost=_cost_block(entry, weighting=weighting)))


# ------------------------------------------------- 机会日：严格往返与 ID


def test_day_id_constants_are_exposed():
    assert mv.DAYS_ID_PREFIX == "d61c-days-v1:"
    assert mv.DAYS_ID_RE == r"d61c-days-v1:[0-9a-f]{16}"


@pytest.mark.parametrize("value", [D1, "2027-12-31", "2024-02-29", "2000-01-01", "1999-01-01"])
def test_validate_day_id_accepts_strict_dates(value):
    assert mv.validate_day_id(value) == value


@pytest.mark.parametrize("value", [
    "2027-1-4", "20270104", "27-01-04", "2027-01-04T00:00:00Z", " 2027-01-04", "2027-01-04 ",
    "2027-01-04\n", "2027-02-30", "2027-13-01", "2027-00-10", "2027-01-00", "2027-01-32",
    "２０２７-０１-０４", "", b"2027-01-04", 20270104, None, "2027-01-04 x", "2027-01-04/",
    "2027-W01-1",
])
def test_validate_day_id_rejects_non_strict(value):
    with pytest.raises(ModelSchemaError):
        mv.validate_day_id(value)


def test_day_id_round_trip_gate_rejects_iso_week_spelling():
    """往返闸门独立承重（第一至三批定点补审 N-6、变异 C-M11；codex 2026-12-03 合并裁决 Q2）：
    `2027-W01-1` 长度为 10、`date.fromisoformat` 可解析（Python 3.11 起的 ISO 周日期写法），
    长度门拦不住它，只有「`isoformat()` 须得原串」这道门拒；同一日的规范写法照收。"""
    assert date.fromisoformat("2027-W01-1").isoformat() == "2027-01-04"
    with pytest.raises(ModelSchemaError, match="往返"):
        mv.validate_day_id("2027-W01-1")
    assert mv.validate_day_id("2027-01-04") == "2027-01-04"


def test_denominator_id_ruling_hand_example():
    assert mv.denominator_id_for_days([D1, D2]) == DAY_ID == "d61c-days-v1:87d9aaf7c6519a54"


def test_denominator_id_stdlib_recompute_and_set_semantics():
    days = [D3, D1, D2, D1]
    payload = json.dumps(sorted(set(days)), ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    expected = "d61c-days-v1:" + hashlib.sha256(payload).hexdigest()[:16]
    assert mv.denominator_id_for_days(days) == expected
    assert mv.denominator_id_for_days(days) == mv.denominator_id_for_days([D1, D2, D3])
    assert mv.denominator_id_for_days(iter([D1])) != mv.denominator_id_for_days([D1, D2])
    assert mv.denominator_id_for_days([D1]) != mv.denominator_id_for_days([D2])
    assert mv.denominator_id_for_days([D1, D1]) == mv.denominator_id_for_days([D1])
    assert mv.DAYS_ID_PREFIX in mv.denominator_id_for_days([D1])
    assert re.fullmatch(mv.DAYS_ID_RE, mv.denominator_id_for_days([D1, D2]))


@pytest.mark.parametrize("bad", [
    [], (), iter([]), [D1, "2027-1-4"], [D1, None], [D1, 20270104], [D1, "2027-02-30"],
    D1, "2027-01-04", None, 5, {"a": 1}, [D1, b"2027-01-05"],
])
def test_denominator_id_rejects(bad):
    with pytest.raises(ModelSchemaError):
        mv.denominator_id_for_days(bad)


def test_day_equal_cost_hand_example_same_day_signals_share_one_denominator():
    dec = mv.day_equal_weight_cost(HAND)
    assert dec.day_ids == (D1, D2) and dec.denominator == 2
    assert M1 == 0.05000000000000001 and NUM == 0.12000000000000002
    assert dec.per_day_means == (M1, M2) == (0.05000000000000001, 0.07)
    assert _bits(dec.numerator) == _bits(NUM) and _bits(dec.c) == _bits(NUM / 2)
    assert dec.c == 0.06000000000000001
    assert dec.c == pytest.approx(0.06)
    assert dec.c != 0.055              # 按行平均的 .055 不是这个口径


def test_day_equal_cost_decimal_numerator():
    dec = mv.day_equal_weight_cost({D1: [0.033], D2: [0.017]})
    assert dec.numerator == math.fsum([0.033, 0.017]) != 0.0
    assert dec.c == dec.numerator / 2 and dec.denominator == 2


def test_day_equal_cost_zero_cost():
    dec = mv.day_equal_weight_cost({D1: [0.0, 0.0], D2: [0]})
    assert dec.numerator == 0.0 and dec.c == 0.0 and dec.denominator == 2
    assert _bits(dec.c) == _bits(0.0)


def test_day_equal_cost_adding_a_signal_changes_only_that_days_mean():
    base = mv.day_equal_weight_cost({D1: [0.05, 0.05, 0.05], D2: [0.07]})
    more = mv.day_equal_weight_cost({D1: [0.05, 0.05, 0.05, 0.09], D2: [0.07]})
    assert more.denominator == base.denominator == 2
    assert more.per_day_means[0] == math.fsum([0.05, 0.05, 0.05, 0.09]) / 4
    assert more.per_day_means[1] == base.per_day_means[1]
    assert more.c == math.fsum([more.per_day_means[0], 0.07]) / 2 and more.c != base.c


def test_day_equal_cost_same_dates_other_intraday_counts_give_other_c():
    a = mv.day_equal_weight_cost({D1: [0.02, 0.04], D2: [0.10]})      # D1 均值 .03
    b = mv.day_equal_weight_cost({D1: [0.02], D2: [0.10, 0.10]})      # D1 均值 .02
    assert mv.denominator_id_for_days(a.day_ids) == mv.denominator_id_for_days(b.day_ids)
    assert a.per_day_means == (0.03, 0.1) and b.per_day_means == (0.02, 0.1)
    assert _bits(a.c) == _bits(math.fsum([0.03, 0.1]) / 2)
    assert _bits(b.c) == _bits(math.fsum([0.02, 0.1]) / 2)
    assert _bits(a.c) != _bits(b.c)      # 同一批日期、不同的日内信号：短哈希证明不了日内相同


def test_day_equal_cost_input_order_does_not_matter():
    x = mv.day_equal_weight_cost({D2: [0.07, 0.03], D1: [0.05]})
    y = mv.day_equal_weight_cost({D1: [0.05], D2: [0.03, 0.07]})
    assert _bits(x.numerator) == _bits(y.numerator) and _bits(x.c) == _bits(y.c)
    assert x.day_ids == y.day_ids == (D1, D2)
    assert x.per_day_means == y.per_day_means


def test_day_equal_cost_result_is_frozen():
    dec = mv.day_equal_weight_cost(HAND)
    with pytest.raises(Exception):
        dec.c = 0.0


def test_day_equal_cost_accepts_tuple_and_iterator_free_values():
    dec = mv.day_equal_weight_cost({D1: (1, 2), D2: [0.25]})
    assert dec.denominator == 2 and dec.per_day_means == (1.5, 0.25)


@pytest.mark.parametrize("bad", [
    {}, None, [], "x", 5,
    {D1: []}, {D1: ()}, {D1: "0.05"}, {D1: b"x"}, {D1: None}, {D1: 0.05}, {D1: {0.05}},
    {D1: [-0.01]}, {D1: [0.05, -1e-300]},
    {D1: [float("nan")]}, {D1: [float("inf")]}, {D1: [float("-inf")]},
    {D1: [True]}, {D1: [0.05, False]}, {D1: ["0.05"]}, {D1: [None]}, {D1: [0.05, 0.1j]},
    {"2027-1-4": [0.05]}, {"20270104": [0.05]}, {"": [0.05]}, {5: [0.05]}, {None: [0.05]},
    {D1: [0.05], "x": [0.1]},
])
def test_day_equal_cost_rejects(bad):
    with pytest.raises(ModelSchemaError):
        mv.day_equal_weight_cost(bad)


# ------------------------------------------------- cost_pair 与模型校验


def test_row_cost_pair_unchanged():
    assert mv.cost_pair(c=0.05, n=412, source=SOURCE) == {"c": 0.05, "n": 412, "source": SOURCE}
    mv._validate_cost(_cost_block(mv.cost_pair(c=0.05, n=412, source=SOURCE), weighting="row"))


def test_day_cost_pair_keys_exactly():
    entry = _day_pair()
    assert tuple(sorted(entry)) == ("c", "denominator", "n", "numerator", "source")
    mv._validate_cost(_cost_block(entry))


def test_cost_pair_requires_numerator_and_denominator_together():
    with pytest.raises(ModelSchemaError):
        mv.cost_pair(c=0.06, n=4, source=SOURCE, numerator=0.12)
    with pytest.raises(ModelSchemaError):
        mv.cost_pair(c=0.06, n=4, source=SOURCE, denominator=2)


def test_row_weighting_rejects_day_form():
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block(_day_pair(), weighting="row"))


def test_day_weighting_rejects_row_form():
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block(mv.cost_pair(c=0.05, n=412, source=SOURCE)))


@pytest.mark.parametrize("entry", [
    dict(c=0.0, n=3, source=SOURCE, numerator=0.0, denominator=5),            # 零成本
    dict(c=0.5, n=3, source=SOURCE, numerator=1, denominator=2),              # 整数分子
    dict(c=0.1 / 3, n=3, source=SOURCE, numerator=0.1, denominator=3),        # 除不尽：binary64 商
    dict(c=math.fsum([0.033, 0.017]) / 2, n=2, source=SOURCE,
         numerator=math.fsum([0.033, 0.017]), denominator=2),                 # 小数分子
    dict(c=0.12 / 8, n=8, source=SOURCE, numerator=0.12, denominator=8),
    dict(c=0.06, n=4, source=SOURCE, numerator=0.12, denominator=2),
])
def test_day_entry_accepted(entry):
    mv._validate_cost(_cost_block(entry))


def test_day_entry_zero_must_be_positive_zero():
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block(_day_pair(c=-0.0, numerator=0.0, denominator=5)))
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block(_day_pair(c=0.0, numerator=-0.0, denominator=5)))


def test_day_entry_rejects_c_derived_from_c_times_n():
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block(_day_pair(c=0.24)))          # 0.06 × n=4


@pytest.mark.parametrize("over", [
    dict(c=0.030000000000000002), dict(c=0.060000000000000005), dict(c=-0.06), dict(c=True),
    dict(c="0.06"), dict(c=float("nan")), dict(c=float("inf")), dict(c=None),
    dict(numerator=0.125), dict(numerator=-0.12), dict(numerator=float("nan")),
    dict(numerator=float("inf")), dict(numerator=True), dict(numerator="0.12"), dict(numerator=None),
    dict(denominator=3), dict(denominator=0), dict(denominator=-2), dict(denominator=2.0),
    dict(denominator=True), dict(denominator="2"), dict(denominator=None),
    dict(n=0), dict(n=True), dict(n=1.5), dict(source=""), dict(source=None),
])
def test_day_entry_rejections(over):
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block(_day_pair(**over)))


def test_model_builder_rejects_row_form_under_day_weighting():
    with pytest.raises(ModelSchemaError):
        _v2a_model(mv.cost_pair(c=0.05, n=412, source=MODEL_SOURCE))


def test_model_builder_accepts_day_form_under_day_weighting():
    entry = mv.cost_pair(c=0.4 / 8, n=412, source=MODEL_SOURCE, numerator=0.4, denominator=8)
    model = _v2a_model(entry)
    assert model["cost"]["per_pair"]["S1|A3"] == entry
    assert model["cost"]["weighting"] == "day"


def test_model_builder_row_weighting_unchanged():
    model = build_model_v2(**_model_kwargs())
    assert model["cost"]["weighting"] == "row"
    assert model["cost"]["per_pair"]["S1|A3"] == {"c": 0.05, "n": 412, "source": MODEL_SOURCE}


def test_model_builder_accepts_day_form_via_helper():
    entry = mv.day_cost_pair({D1: [0.05, 0.05, 0.05], D2: [0.07]}, n=4, source=MODEL_SOURCE)
    model = _v2a_model(entry)
    assert model["cost"]["per_pair"]["S1|A3"] == entry
    assert entry["c"] == NUM / 2 and entry["numerator"] == NUM and entry["denominator"] == 2


# ------------------------------------------------- 计价记录


def test_pricing_day_weighting_requires_well_formed_id():
    rec = _pricing(denominator_id=DAY_ID)
    assert rec.denominator_id == DAY_ID
    assert PricingRecord.from_dict(rec.to_dict()) == rec
    assert mv.pricing_from_json(mv.record_to_json(rec)) == rec


def test_pricing_unpriced_record_needs_no_day_id():
    PricingRecord(opportunity_id="opp:tk-v1:" + "0" * 64, p_fill=None, p_nofill=None,
                  p_fill_lower=None, p_win_cond=None, p_loss_cond=None, p_time_cond=None,
                  cond_denominator=None, lower_net_uncond=None, c_opportunity=None,
                  denominator_id=None, weighting=None, n_planned=None, n_visible=None,
                  n_missing=None, n_filled=None, n_confirmed_nofill=None)


def test_pricing_unpriced_record_keeps_existing_group_rules():
    with pytest.raises(ModelSchemaError):
        _pricing(weighting="row", denominator_id=None)      # 已计价 → 分母标识必填（既有规则）


def test_pricing_row_weighting_keeps_free_form_id():
    _pricing(weighting="row", denominator_id="denom-synth-rows")


def test_pricing_day_weighting_rejects_free_form_id():      # 父版夹具里的自由串
    with pytest.raises(ModelSchemaError):
        _pricing(denominator_id="denom-synth-day")


@pytest.mark.parametrize("bad", [
    "d61c-days-v1:87d9aaf7c6519a5", "d61c-days-v1:87d9aaf7c6519a544",
    "d61c-days-v1:87D9AAF7C6519A54", " d61c-days-v1:87d9aaf7c6519a54",
    "d61c-days-v1:87d9aaf7c6519a54 ", "d61c-days-v1:87d9aaf7c6519a54\n", "d61c-days-v1:",
    "d61c-days-v2:87d9aaf7c6519a54", "D61C-DAYS-V1:87d9aaf7c6519a54",
    "d61c-days-v1:87d9aaf7c6519a5g", "", None, 123,
])
def test_pricing_day_weighting_rejects_malformed_id(bad):
    with pytest.raises(ModelSchemaError):
        _pricing(denominator_id=bad)


# ------------------------------------------------- 计价侧分母对账


def _opp(day: str, hour: int):
    tp = f"{day}T{hour:02d}:00:00Z"
    return _opportunity(day_id=day, signal_bar_open_utc=f"{day}T{hour - 1:02d}:00:00Z",
                        decision_utc=tp, trade_key=_tk(timepoint_utc=tp))


def _cost_of(table=None):
    table = table or {f"{D1}T01:00:00Z": 0.05, f"{D1}T02:00:00Z": 0.05,
                      f"{D1}T03:00:00Z": 0.05, f"{D2}T04:00:00Z": 0.07}
    return lambda opp: table[opp.trade_key.timepoint_utc]


BATCH = [_opp(D1, 1), _opp(D1, 2), _opp(D1, 3), _opp(D2, 4)]


def _day_pricing(c=None, days=(D1, D2), **over):
    kw = dict(opportunity_id=BATCH[0].opportunity_id,
              c_opportunity=NUM / 2 if c is None else c,
              denominator_id=mv.denominator_id_for_days(list(days)))
    kw.update(over)
    return _pricing(**kw)


def test_reconcile_accepts_consistent_batch():
    dec = mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of())
    assert isinstance(dec, mv.DayEqualCost)
    assert dec.day_ids == (D1, D2) and dec.denominator == 2
    assert _bits(dec.c) == _bits(NUM / 2)


@pytest.mark.parametrize("days", [(D1, D3), (D1,), (D1, D2, D3)])
def test_reconcile_rejects_wrong_day_set(days):
    with pytest.raises(ModelSchemaError, match="denominator_id"):
        mv.reconcile_day_pricing(_day_pricing(days=days), BATCH, _cost_of())


def test_reconcile_rejects_row_average_cost():
    with pytest.raises(ModelSchemaError, match="c_opportunity"):
        mv.reconcile_day_pricing(_day_pricing(c=0.055), BATCH, _cost_of())


def test_reconcile_rejects_row_weighted_pricing():
    with pytest.raises(ModelSchemaError, match="day"):
        mv.reconcile_day_pricing(_day_pricing(weighting="row", denominator_id="denom-synth-rows"),
                                 BATCH, _cost_of())


def test_reconcile_rejects_pricing_outside_the_batch():
    outsider = _opp(D1, 9)
    with pytest.raises(ModelSchemaError, match="opportunity_id"):
        mv.reconcile_day_pricing(_day_pricing(opportunity_id=outsider.opportunity_id), BATCH, _cost_of())


def test_reconcile_rejects_duplicate_or_empty_batch():
    with pytest.raises(ModelSchemaError):
        mv.reconcile_day_pricing(_day_pricing(), [], _cost_of())
    with pytest.raises(ModelSchemaError):
        mv.reconcile_day_pricing(_day_pricing(), BATCH + [BATCH[0]], _cost_of())


def test_reconcile_rejects_batch_spanning_two_pairs():
    other = _opportunity(day_id=D2, signal_bar_open_utc=f"{D2}T03:00:00Z",
                         decision_utc=f"{D2}T04:00:00Z", action="A1",
                         target_cell={"situation": "S1", "action": "A1",
                                      "features": {"trend_sma200": "above",
                                                   "atr_pct_2000": "high"}},
                         trade_key=_tk(timepoint_utc=f"{D2}T04:00:00Z"))
    with pytest.raises(ModelSchemaError, match="局面|动作"):
        mv.reconcile_day_pricing(_day_pricing(), [BATCH[0], other],
                                 _cost_of({f"{D1}T01:00:00Z": 0.05, f"{D2}T04:00:00Z": 0.07}))


def test_reconcile_rejects_non_opportunity_in_batch():
    with pytest.raises(TypeError):
        mv.reconcile_day_pricing(_day_pricing(), BATCH[:-1] + [dict(day_id=D2)], _cost_of())


@pytest.mark.parametrize("value", [-0.01, float("nan"), float("inf"), True, "0.05", None, 0.05 + 0j])
def test_reconcile_rejects_bad_cost(value):
    with pytest.raises(ModelSchemaError):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, lambda opp: value)


def test_reconcile_rejects_non_callable_cost_of():
    with pytest.raises(TypeError):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, {BATCH[0].opportunity_id: 0.05})


def test_reconcile_source_and_model_bucket():
    entry = mv.cost_pair(c=NUM / 2, n=4, source=MODEL_SOURCE, numerator=NUM, denominator=2)
    model = _v2a_model(entry)
    dec = mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(), source=MODEL_SOURCE, model=model)
    assert _bits(dec.c) == _bits(NUM / 2)
    with pytest.raises(ModelSchemaError, match="source"):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(), source="other-bucket", model=model)
    with pytest.raises(ModelSchemaError, match="source"):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(), source="")
    other = mv.cost_pair(c=0.04, n=4, source=MODEL_SOURCE, numerator=0.08, denominator=2)
    with pytest.raises(ModelSchemaError, match="numerator|denominator|分子|分母"):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(),
                                 source=MODEL_SOURCE, model=_v2a_model(other))
    with pytest.raises(ModelSchemaError, match="day"):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(), source=MODEL_SOURCE,
                                 model=build_model_v2(**_model_kwargs()))


# ------------------------------------------- 对账入口给了模型：成本块先全量校验（实现后自查补件）
# 逐对条目的分子分母对上还不够：给了 `model` 就先按 `_validate_cost` 全量核成本块——
# 残缺、行权形、带额外键的条目与单位／键集非法的成本块一律 ModelSchemaError，
# 不向下取键而泄漏 KeyError／AttributeError，也不放行；逐日聚合的精确和溢出同样转
# ModelSchemaError（不泄漏 OverflowError）。

FULL = dict(c=NUM / 2, n=4, source=MODEL_SOURCE, numerator=NUM, denominator=2)


@pytest.mark.parametrize("entry", [
    dict(c=NUM / 2),                                                    # 只有 c
    dict(c=NUM / 2, n=4, source=MODEL_SOURCE),                          # 行权三键形
    dict(c=NUM / 2, n=4, source=MODEL_SOURCE, numerator=NUM),           # 缺 denominator
    dict(c=NUM / 2, n=4, source=MODEL_SOURCE, denominator=2),           # 缺 numerator
    dict(c=NUM / 2, n=4, source=MODEL_SOURCE, numerator=NUM, denominator=2,
         bucket="x"),                                                   # 额外键
])
def test_reconcile_rejects_malformed_model_entry(entry):
    with pytest.raises(ModelSchemaError):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(),
                                 model={"cost": _cost_block(entry)})


@pytest.mark.parametrize("bad", [
    {"unit": "pips", "weighting": "day", "per_pair": {"S1|A3": dict(FULL)}},           # 单位
    {"unit": "R", "weighting": "day", "per_pair": {"S1|A3": dict(FULL)}, "extra": 1},  # 键集
    {"unit": "R", "weighting": "day", "per_pair": {"S1:A3": dict(FULL)}},              # 键形
    {"unit": "R", "weighting": "day", "per_pair": []},                                 # 非 dict
])
def test_reconcile_rejects_malformed_model_cost_block(bad):
    with pytest.raises(ModelSchemaError):
        mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(), model={"cost": bad})


def test_day_equal_cost_rejects_overflowing_sum():
    # 三个 1e308 都有限且非负，但精确和溢出 binary64——须是 ModelSchemaError，不泄漏 OverflowError
    with pytest.raises(ModelSchemaError):
        mv.day_equal_weight_cost({D1: [1e308, 1e308, 1e308], D2: [0.05]})
    with pytest.raises(ModelSchemaError):
        mv.day_equal_weight_cost({D1: [1e308], D2: [1e308], D3: [1e308]})


def test_reconcile_accepts_well_formed_minimal_model_cost_block():
    model = {"cost": _cost_block(mv.cost_pair(c=NUM / 2, n=4, source=MODEL_SOURCE,
                                             numerator=NUM, denominator=2))}
    dec = mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(),
                                   source=MODEL_SOURCE, model=model)
    assert _bits(dec.c) == _bits(NUM / 2)


# --------------------------------------------- 评审非阻断项的跟进（第三批 N1–N3）


@pytest.mark.parametrize("where", ["entry", "construct", "model", "reconcile"])
def test_out_of_range_integers_are_controlled_rejections(where):
    """超出 binary64 范围的整数在 `math.isfinite` 处抛 OverflowError——四处入口都须收为
    ModelSchemaError，不得泄漏（第三批评审 N1）。"""
    huge = 10 ** 400
    with pytest.raises(ModelSchemaError):
        if where == "entry":
            mv._validate_day_cost_entry(
                {"c": huge, "numerator": huge, "denominator": 1}, "entry")
        elif where == "construct":
            mv.day_equal_weight_cost({D1: [huge]})
        elif where == "model":
            mv.validate_model_v2(_v2a_model(
                {"c": 0.06, "n": 4, "source": MODEL_SOURCE,
                 "numerator": huge, "denominator": 2}))
        else:
            mv.reconcile_day_pricing(_day_pricing(), BATCH, lambda opp: huge)


@pytest.mark.parametrize("where,location", [
    ("entry", "entry.numerator"),
    ("construct", "cost["),
    ("model", "cost.per_pair['S1|A3'].numerator"),
    ("reconcile", "cost_of("),
])
@pytest.mark.parametrize("sign", [1, -1])
def test_out_of_range_rejection_names_location_and_original_value(where, location, sign):
    """受控拒的消息须指位并带原值——Flash 评审的存活变异是删去消息里的原值
    （codex 2026-12-03 裁决 Q5 核销表：给 F1 加轻量断言，核受控异常类型、字段和原值）。"""
    huge = sign * 10 ** 400
    with pytest.raises(ModelSchemaError) as info:
        if where == "entry":
            mv._validate_day_cost_entry(
                {"c": huge, "numerator": huge, "denominator": 1}, "entry")
        elif where == "construct":
            mv.day_equal_weight_cost({D1: [huge]})
        elif where == "model":
            mv.validate_model_v2(_v2a_model(
                {"c": 0.06, "n": 4, "source": MODEL_SOURCE,
                 "numerator": huge, "denominator": 2}))
        else:
            mv.reconcile_day_pricing(_day_pricing(), BATCH, lambda opp: huge)
    message = str(info.value)
    assert type(info.value) is ModelSchemaError
    assert message.startswith(location)
    assert "溢出" in message and repr(huge) in message


@pytest.mark.parametrize("where", ["entry", "pair", "cost", "model", "reconcile"])
@pytest.mark.parametrize("huge", [10 ** 400, 2 ** 1024])
def test_huge_denominator_is_a_controlled_rejection(where, huge):
    """`denominator` 只过 `_require_int`（≥ 1 的整数）；超范围整数随后在 `numerator / denominator`
    处抛 OverflowError——五条路径都须收为 ModelSchemaError、指位并带原值（GLM-5.4／max 复审 N1）。"""
    entry = {"c": 0.0, "n": 4, "source": SOURCE, "numerator": 0.0, "denominator": huge}
    with pytest.raises(ModelSchemaError) as info:
        if where == "entry":
            mv._validate_day_cost_entry(entry, "entry")
        elif where == "pair":
            mv.cost_pair(c=0.0, n=4, source=SOURCE, numerator=0.0, denominator=huge)
        elif where == "cost":
            mv._validate_cost(_cost_block(entry))
        elif where == "model":
            mv.validate_model_v2(_v2a_model(entry))
        else:
            mv.reconcile_day_pricing(_day_pricing(), BATCH, _cost_of(), source=MODEL_SOURCE,
                                     model={"cost": _cost_block(dict(entry, source=MODEL_SOURCE))})
    message = str(info.value)
    assert type(info.value) is ModelSchemaError
    assert "denominator" in message
    assert "溢出" in message and repr(huge) in message


def test_negative_numerator_with_matching_quotient_is_rejected():
    """「非负」的门独立于负零位等门：`c` 与 `numerator` 同为负数时商位等成立，须由
    `numerator < 0.0` 拒（GLM-5.4／max 复审 N2：去掉该比较的变异此前存活）。"""
    for c, numerator, denominator in ((-0.12, -0.12, 1), (-0.04, -0.12, 3)):
        with pytest.raises(ModelSchemaError, match="numerator 须 ≥ 0"):
            mv.cost_pair(c=c, n=4, source=SOURCE, numerator=numerator,
                         denominator=denominator)
        with pytest.raises(ModelSchemaError, match="e.numerator 须 ≥ 0"):
            mv._validate_day_cost_entry({"c": c, "numerator": numerator,
                                         "denominator": denominator}, "e")


def test_signed_zero_cost_pair_is_rejected_even_when_the_quotient_matches():
    """`c` 与 `numerator` 同为 -0.0 时商位等成立（-0.0 / n 就是 -0.0），位等后备失效——
    须由「非负且不是负零」的门拒；行权口径的 `c` 同一口径（第三批评审 N2）。"""
    for denominator in (1, 2, 5):
        with pytest.raises(ModelSchemaError):
            mv._validate_cost(_cost_block(
                _day_pair(c=-0.0, numerator=-0.0, denominator=denominator)))
    with pytest.raises(ModelSchemaError):
        mv.cost_pair(c=-0.0, n=4, source=SOURCE, numerator=-0.0, denominator=1)
    with pytest.raises(ModelSchemaError):
        mv._validate_cost(_cost_block({"c": -0.0, "n": 4, "source": SOURCE},
                                      weighting="row"))
    # 正零的零成本照旧合法（两种口径）
    mv._validate_cost(_cost_block(_day_pair(c=0.0, numerator=0.0, denominator=5)))
    mv._validate_cost(_cost_block({"c": 0.0, "n": 4, "source": SOURCE}, weighting="row"))


def _sequential_sum(values) -> float:
    """逐项累加。注意不能用 `sum()` 当「顺序求和」：3.12 起 `sum()` 对浮点用补偿求和，
    和 `math.fsum` 一样准（[1e16, 1, 1] 上两者相同）。"""
    total = 0.0
    for x in values:
        total += x
    return total


@pytest.mark.parametrize("costs", [[1e16, 1.0, 1.0], [0.1] * 10])
def test_day_mean_uses_the_exact_sum_not_a_sequential_sum(costs):
    """逐日均值先用 fsum 再除：逐项累加会丢低位（1e16 后面的两个 1）或吃掉末位
    （十个 0.1 累加成 0.9999999999999999）——第三批评审 N3：m2 变异的纯舍入轴。"""
    exact_sum = math.fsum(costs)
    sequential = _sequential_sum(costs)
    assert _bits(sequential) != _bits(exact_sum)
    assert _bits(sum(costs)) == _bits(exact_sum)          # 3.12 的 sum() 是补偿求和
    dec = mv.day_equal_weight_cost({D1: costs})
    assert _bits(dec.per_day_means[0]) == _bits(exact_sum / len(costs))
    assert _bits(dec.per_day_means[0]) != _bits(sequential / len(costs))
    assert _bits(dec.numerator) == _bits(math.fsum([exact_sum / len(costs)]))
