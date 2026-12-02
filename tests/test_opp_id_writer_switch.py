"""D127 生产端第一批：策略真实写端切换与首批验收（裁决「四、4 (c)」）。

真实写端 = `LevelDecisionV2._build_opportunity`。主线旧写法是
`"opp:" + tk.card_version + ":" + tk.timepoint_utc + ":" + quote.action`——本文件的
旧报告按这个表达式原样造出，不借助 `legacy_opp_template`，这样才是独立的
「主线旧写法」。首批验收：旧写法合成报告 → 历史读入口 → 建桥 → 与新策略输出
凭完整键联结。

全部输入为手写合成夹具（`tests/p2v2_synthetic` 的合成卡 P900-v1 与合成行情）；
不读真实行情、不联网、不 import MetaTrader5。
"""
from __future__ import annotations

import copy
import inspect
import json

import pytest

from mt5quant.strategies.library.prob.level_decision_v2 import LevelDecisionV2
from mt5quant.prob.model_v2 import (
    LegacyOpportunity, ModelSchemaError, Opportunity, bridge_legacy_opportunities,
    legacy_ids_for_opportunity, opportunities_from_run_report, trade_key_to_dict)
from mt5quant.prob.opportunity_id import classify_opportunity_id, verify_opportunity_id
from tests.p2v2_synthetic import model_case1
from tests.test_t237_4_acceptance import (
    build_v2_model, replay, run_bytes, synth_bars_p2_baseline)

FORGED_V1_ID = "opp:tk-v1:" + "0" * 64


def _run():
    """合成模型「甲」经真实策略（with_model_v2 → generate_signals_v2）的一次运行。"""
    return replay(build_v2_model(model_case1("jia")), synth_bars_p2_baseline())


@pytest.fixture(scope="module")
def run():
    r = _run()
    assert len(r.opportunities) >= 2, "合成模型「甲」须产生至少两条机会记录，否则无从验收"
    return r


def _legacy_id(opp) -> str:
    """主线旧写端的表达式，原样照写（`quote.action` 即所选报价的动作 = 记录的 action）。"""
    tk = opp.trade_key
    return "opp:" + tk.card_version + ":" + tk.timepoint_utc + ":" + opp.action


def _legacy_report(run) -> dict:
    """主线旧写法的合成运行报告：机会记录的 ID 按旧表达式重写，其余 13 字段照录。"""
    records = []
    for opp in run.opportunities:
        d = opp.to_dict()
        d["opportunity_id"] = _legacy_id(opp)
        records.append(d)
    return {"signals": [int(v) for v in run.signals.tolist()], "counts": run.counts,
            "tables": [], "opportunities": records}


def _canonical(report) -> bytes:
    return json.dumps(report, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


# ------------------------------------------------------------- (a) 真实写端


def test_real_writer_emits_v1_ids_bound_to_the_full_key(run):
    for opp in run.opportunities:
        kind, _ = classify_opportunity_id(opp.opportunity_id)
        assert kind == "v1"
        verify_opportunity_id(opp.opportunity_id, trade_key_to_dict(opp.trade_key))
        assert opp.opportunity_id != _legacy_id(opp), "不得再是主线旧模板串"


def test_two_runs_are_byte_identical(run):
    assert run_bytes(run) == run_bytes(_run())


def test_real_writer_source_calls_the_shared_producer():
    """唯一生产写端的方法体：调用共用生产函数，不再内含主线旧模板表达式。"""
    src = inspect.getsource(LevelDecisionV2._build_opportunity)
    assert "opportunity_id_v1(" in src
    assert "opp:{tk.card_version}" not in src


# --------------------------------------------------------- (b) 首批验收


def test_acceptance_old_report_bridges_to_new_output(run):
    loaded = opportunities_from_run_report(_canonical(_legacy_report(run)))
    assert loaded and all(type(x) is LegacyOpportunity for x in loaded)
    assert [x.opportunity_id for x in loaded] == [_legacy_id(o) for o in run.opportunities], \
        "旧串原样保留"
    bridge = bridge_legacy_opportunities(loaded)
    assert len(bridge) == len(run.opportunities)
    assert set(bridge.values()) == {o.opportunity_id for o in run.opportunities}
    for legacy, new in zip(loaded, run.opportunities):
        assert legacy.trade_key == new.trade_key
        assert legacy_ids_for_opportunity(bridge, new) == (legacy.opportunity_id,)


def test_old_record_with_altered_timepoint_is_rejected(run):
    report = _legacy_report(run)
    first = report["opportunities"][0]
    assert ":00Z:" in first["opportunity_id"]
    first["opportunity_id"] = first["opportunity_id"].replace(":00Z:", ":01Z:")
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report(report)


def test_old_record_with_altered_action_or_card_is_rejected(run):
    report = _legacy_report(run)
    first = report["opportunities"][0]
    oid = first["opportunity_id"]
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report(
            {**report, "opportunities": [{**first, "opportunity_id": oid[:-2] + "A9"}]})
    rest = oid[len("opp:" + first["card_version"]):]
    assert rest.startswith(":2025-"), "旧串 = opp: + 卡版本 + : 时点 : 动作"
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report(
            {**report, "opportunities": [{**first, "opportunity_id": "opp:OTHER-v1" + rest}]})


def test_old_record_without_trade_key_is_display_only(run):
    report = _legacy_report(run)
    del report["opportunities"][0]["trade_key"]
    loaded = opportunities_from_run_report(report)
    assert type(loaded[0]) is dict and "trade_key" not in loaded[0]
    assert type(loaded[1]) is LegacyOpportunity
    with pytest.raises(ModelSchemaError):
        bridge_legacy_opportunities(loaded)
    assert len(bridge_legacy_opportunities(loaded[1:])) == len(run.opportunities) - 1


def test_old_report_with_a_forged_v1_id_is_rejected(run):
    report = _legacy_report(run)
    report["opportunities"].append(
        {**report["opportunities"][0], "opportunity_id": FORGED_V1_ID})
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report(report)


def test_same_legacy_string_for_two_full_keys_is_ambiguous(run):
    report = _legacy_report(run)
    twin = copy.deepcopy(report["opportunities"][0])
    # 另一个完整键：只改键内的入场规则哈希（旧串不编码它，记录里也没有与之相等的字段）
    twin["trade_key"]["entry_rule_hash"] += "-alt"
    report["opportunities"].append(twin)
    loaded = opportunities_from_run_report(report)
    assert len(loaded) == len(run.opportunities) + 1
    with pytest.raises(ModelSchemaError):
        bridge_legacy_opportunities(loaded)


def test_report_written_with_v1_ids_reads_back_equal(run):
    report = json.loads(run_bytes(run).decode("utf-8"))
    assert [r["opportunity_id"] for r in report["opportunities"]] \
        == [o.opportunity_id for o in run.opportunities]
    loaded = opportunities_from_run_report(_canonical(report))
    assert all(type(x) is Opportunity for x in loaded)
    assert loaded == list(run.opportunities)
    with pytest.raises(ModelSchemaError):
        bridge_legacy_opportunities(loaded)
