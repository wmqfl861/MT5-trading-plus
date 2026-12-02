"""D127 D-1：标签层缺失原因词表扩为 `("purge", "end_of_data", "followup_incomplete")`。

codex 2026-12-02 裁决第三节 2：观察段尽头由行生产者原样传为 `end_of_data`，保留计划
行；`LabelRecord.__post_init__` 的词表成员检查接纳第三值，现有可见性约束继续执行——
成交状态未知、或已知成交但退出被截尾，都可写 `end_of_data`，不可见的结局与收益留空；
完整可见行不得带缺失原因；确认未成交仍按可见记录记零或实际费用；未知原因拒绝；
`validate_label_record`、`from_dict` 和 JSON 读端复用同一构造校验。
"""
from __future__ import annotations

import json

import pytest

from mt5quant.prob import model_v2 as mv
from mt5quant.prob.model_v2 import (
    LabelRecord, ModelSchemaError, label_from_json, record_to_json,
    validate_label_record)

ALL_REASONS = ("purge", "end_of_data", "followup_incomplete")


def _label(**over) -> LabelRecord:
    """默认形态：成交状态未知（未观察完），结局与三项收益留空。"""
    base = dict(opportunity_id="opp-synth", followup_cutoff_utc="2026-12-02T13:00:00Z",
                fill_status="unknown", fill_time_utc=None, fill_visible=False,
                payoff_visible=False, missing_reason="end_of_data",
                outcome_if_filled=None, gross_r=None, cost_r=None, net_r=None)
    base.update(over)
    return LabelRecord(**base)


def _truncated(**over) -> LabelRecord:
    """已知成交、退出被截尾：成交可见（带 e′），结局与三项收益留空。"""
    base = dict(fill_status="filled", fill_time_utc="2026-12-01T14:00:00Z",
                fill_visible=True, payoff_visible=False)
    base.update(over)
    return _label(**base)


def _readers(label: LabelRecord):
    """三个读端：JSON 读端、dict 读端、dict 校验器（同一套构造校验）。"""
    data = record_to_json(label)
    validate_label_record(label.to_dict())          # 无异常即通过
    return [label_from_json(data), LabelRecord.from_dict(json.loads(data))]


def test_vocabulary_is_exactly_three_values_in_order():
    assert mv.MISSING_REASONS == ("purge", "end_of_data", "followup_incomplete")


@pytest.mark.parametrize("make", [_label, _truncated],
                         ids=["unknown_fill", "filled_truncated_exit"])
def test_end_of_data_is_accepted_by_constructor_and_every_reader(make):
    label = make()
    assert label.missing_reason == "end_of_data"
    assert (label.outcome_if_filled, label.gross_r, label.cost_r, label.net_r) \
        == (None, None, None, None)
    for loaded in _readers(label):
        assert loaded == label


@pytest.mark.parametrize("reason", ["purge", "followup_incomplete"])
@pytest.mark.parametrize("make", [_label, _truncated], ids=["unknown_fill", "truncated"])
def test_existing_reasons_stay_accepted_in_both_missing_shapes(make, reason):
    label = make(missing_reason=reason)
    for loaded in _readers(label):
        assert loaded == label


@pytest.mark.parametrize("reason", ALL_REASONS)
def test_fully_visible_row_must_not_carry_any_missing_reason(reason):
    visible = dict(fill_status="filled", fill_time_utc="2026-12-01T14:00:00Z",
                   fill_visible=True, payoff_visible=True, outcome_if_filled="win",
                   gross_r=1.9, cost_r=0.05, net_r=1.85)
    _label(missing_reason=None, **visible)                      # 不带原因才合法
    with pytest.raises(ModelSchemaError):
        _label(missing_reason=reason, **visible)


@pytest.mark.parametrize("reason", ALL_REASONS)
def test_confirmed_nofill_mislabelled_as_missing_is_rejected(reason):
    with pytest.raises(ModelSchemaError):
        _label(fill_status="confirmed_nofill", fill_visible=True, payoff_visible=True,
               missing_reason=reason, outcome_if_filled=None)
    _label(fill_status="confirmed_nofill", fill_visible=True, payoff_visible=True,
           missing_reason=None, outcome_if_filled=None,
           gross_r=0.0, cost_r=0.0, net_r=0.0)                     # 可见的零


@pytest.mark.parametrize("reason", ["end_of_dat", "end_of_data ", " end_of_data",
                                    "END_OF_DATA", "end-of-data", ""])
def test_unknown_reasons_are_rejected(reason):
    with pytest.raises(ModelSchemaError):
        _label(missing_reason=reason)
    with pytest.raises(ModelSchemaError):
        _truncated(missing_reason=reason)


def test_missing_row_without_a_reason_is_rejected():
    with pytest.raises(ModelSchemaError):
        _label(missing_reason=None)
    with pytest.raises(ModelSchemaError):
        _truncated(missing_reason=None)


def test_end_of_data_keeps_the_other_visibility_constraints():
    with pytest.raises(ModelSchemaError):      # 成交未知时收益不可见
        _label(payoff_visible=True)
    with pytest.raises(ModelSchemaError):      # 成交未知时不得写结局
        _label(outcome_if_filled="win")
    with pytest.raises(ModelSchemaError):      # 成交未知时不得带成交时刻
        _label(fill_time_utc="2026-12-01T14:00:00Z")
    with pytest.raises(ModelSchemaError):      # 收益被截尾时不得写结局
        _truncated(outcome_if_filled="win")
    with pytest.raises(ModelSchemaError):      # 收益被截尾时三项收益须全空
        _truncated(gross_r=1.9, cost_r=0.05, net_r=1.85)
    with pytest.raises(ModelSchemaError):      # 已成交必须带成交时刻
        _truncated(fill_time_utc=None)


def test_readers_reject_end_of_data_on_a_visible_row():
    visible = _label(fill_status="filled", fill_time_utc="2026-12-01T14:00:00Z",
                     fill_visible=True, payoff_visible=True, missing_reason=None,
                     outcome_if_filled="win", gross_r=1.9, cost_r=0.05, net_r=1.85)
    data = json.loads(record_to_json(visible))
    data["missing_reason"] = "end_of_data"
    with pytest.raises(ModelSchemaError):
        label_from_json(json.dumps(data).encode("utf-8"))
    with pytest.raises(ModelSchemaError):
        LabelRecord.from_dict(data)
    with pytest.raises(ModelSchemaError):
        validate_label_record(data)
