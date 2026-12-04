"""历史报告读入口与跨版联结（D127 生产端第一批⑤；`model_v2`）。

主线旧写端的记录形态：`opportunity_id = opp:{卡版本}:{时点}:{动作}`，其余 13
个字段与新写法相同。新写入口只收 v1 机会 ID；旧记录经读入口展示、建桥，再与
新策略输出凭完整键联结。
"""
import json
from dataclasses import replace

import pytest

from mt5quant.prob.decision_v2 import trade_key
from mt5quant.prob.model_v2 import (
    LegacyOpportunity, ModelSchemaError, Opportunity, bridge_legacy_opportunities,
    legacy_ids_for_opportunity, opportunity_from_report,
    opportunities_from_run_report, record_to_json, trade_key_to_dict)
from mt5quant.prob.opportunity_id import classify_opportunity_id, opportunity_id_v1

KEY = dict(symbol="XAUUSD", card_version="P001-v1",
           timepoint_utc="2026-12-01T13:00:00Z", side=1,
           entry_kind="market_next_open",
           entry_rule_hash="er:v1:market_next_open",
           entry_policy_hash="ep:h-0001",
           atr_ref_bar_time="2026-12-01T12:00:00Z", sl_rule=1.0, tp_rule=2.0,
           horizon_bars=24, expiry_rule="signal_flat_at_k", cancel_rule="none",
           gap_rule="skip_gap_open", reentry_rule="after_signal_change")
OLD_ID = "opp:P001-v1:2026-12-01T13:00:00Z:A1"
V1_ID = opportunity_id_v1(KEY)


def _new_opportunity() -> Opportunity:
    return Opportunity(
        opportunity_id=V1_ID, day_id="2026-12-01",
        signal_bar_open_utc="2026-12-01T12:00:00Z",
        decision_utc="2026-12-01T13:00:00Z", symbol="XAUUSD",
        card_version="P001-v1", trade_key=trade_key(**KEY), situation="S1",
        action="A1", target_cell={"situation": "S1", "action": "A1",
                                  "features": {"trend": "up"}},
        entry_kind="market_next_open", entry_policy_hash="ep:h-0001", planned=True,
        exclusion_reason=None)


def _old_report(**override) -> dict:
    """主线旧写法的一条机会记录（旧模板串 + 与新写法相同的其余 13 字段）。"""
    d = _new_opportunity().to_dict()
    d["opportunity_id"] = OLD_ID
    return {**d, **override}


def test_v1_report_record_reads_back_as_strict_opportunity():
    original = _new_opportunity()
    d = original.to_dict()
    assert len(d) == 14 and list(d)[0] == "opportunity_id"
    loaded = opportunity_from_report(d)
    assert loaded == original and type(loaded) is Opportunity
    assert Opportunity.from_dict(d).to_dict() == d


def test_old_format_record_reads_as_legacy_opportunity_and_bridges():
    report = _old_report()
    loaded = opportunity_from_report(report)
    assert type(loaded) is LegacyOpportunity and loaded.opportunity_id == OLD_ID
    assert loaded.to_dict() == report
    assert loaded.trade_key == trade_key(**KEY)
    bridge = bridge_legacy_opportunities([loaded])
    assert bridge == {OLD_ID: V1_ID}
    assert legacy_ids_for_opportunity(bridge, _new_opportunity()) == (OLD_ID,)
    other_key = {**KEY, "side": -1}
    other = replace(_new_opportunity(), trade_key=trade_key(**other_key),
                    opportunity_id=opportunity_id_v1(other_key))
    with pytest.raises(ModelSchemaError):
        legacy_ids_for_opportunity(bridge, other)


@pytest.mark.parametrize("override", [
    {"opportunity_id": "opp:P001-v1:2026-12-01T13:00:01Z:A1"},
    {"opportunity_id": "opp:P002-v1:2026-12-01T13:00:00Z:A1"},
    {"opportunity_id": "opp:P001-v1:2026-12-01T13:00:00Z:A2"},
    {"opportunity_id": "opp:P001-v1:2026-12-01T13:00:00Z:A1\n"},
    {"opportunity_id": "opp:a:b:2026-12-01T13:00:00Z:A1"},
    {"opportunity_id": "OPP:P001-v1:2026-12-01T13:00:00Z:A1"},
    {"opportunity_id": "opp:tk-v1:" + "0" * 64},
    {"opportunity_id": "opp:tk-v2:" + "0" * 64},
    {"trade_key": {**KEY, "card_version": "P002-v1"}}])
def test_old_record_must_match_known_template_and_full_key(override):
    with pytest.raises(ModelSchemaError):
        opportunity_from_report(_old_report(**override))


_SPOOF_PREFIXES = [
    "\ufeff",     # BOM（Cf）
    "\u0000",     # NUL（Cc）
    "\u200b",     # 零宽空格（Cf）
    "\u200c",     # 零宽不连字（Cf）
    "\u2060",     # 词连接符（Cf）
    "\u00ad",     # 软连字符（Cf）
]


@pytest.mark.parametrize("prefix", _SPOOF_PREFIXES)
@pytest.mark.parametrize("shape", ["legacy-template", "v1", "opp-other"])
def test_old_record_with_invisible_prefix_is_rejected_even_with_full_key(prefix, shape):
    """codex 2026-12-03 合并裁决 Q3（S1 独审非阻断 1、第一至三批补审 N-1）：带前导控制／
    格式字符的仿冒串进 `opp:` 命名空间，在原串上不合任一已知格式——即使记录带完整
    15 字段键，也不得构成可读、可桥接的旧记录（原版把 BOM + v1 串读成 LegacyOpportunity
    并建桥到 v1 键空间）。"""
    if shape == "legacy-template":
        spoof = prefix + OLD_ID
    elif shape == "v1":
        spoof = prefix + V1_ID
    else:
        spoof = prefix + "opp:x"
    report = _old_report(opportunity_id=spoof)
    with pytest.raises(ModelSchemaError, match="opp: 命名空间"):
        opportunity_from_report(report)


@pytest.mark.parametrize("spoof", [
    "opp:tk-v2:2026-12-01T13:00:00Z:A3",             # 未知 tk 版本拼成旧模板形状
    "opp:Tk-v2:2026-12-01T13:00:00Z:A3",
    "opp:P001-v1:2026-12-01T13:00:00.000000Z:A1",    # 零微秒带 6 位小数节
])
def test_old_record_with_unknown_tk_version_or_noncanonical_time_is_rejected(spoof):
    """`tk-` 版本段保留、已知版本只有 `tk-v1`；时点规范化后须得原串（S1 独审非阻断 2）。"""
    with pytest.raises(ModelSchemaError):
        opportunity_from_report(_old_report(opportunity_id=spoof))


def test_old_record_without_complete_key_is_displayable_but_not_bridgeable():
    partial = _old_report()
    del partial["trade_key"]
    view = opportunity_from_report(partial)
    assert type(view) is dict and view == partial and view is not partial
    broken = _old_report(trade_key={k: v for k, v in KEY.items() if k != "symbol"})
    assert type(opportunity_from_report(broken)) is dict
    opaque = _old_report(opportunity_id="opp-0001")
    legacy = opportunity_from_report(opaque)
    assert type(legacy) is LegacyOpportunity
    with pytest.raises(ModelSchemaError):
        bridge_legacy_opportunities([view, legacy])
    assert bridge_legacy_opportunities([legacy]) == {"opp-0001": V1_ID}


def test_legacy_opportunity_rejects_v1_ids_and_is_not_a_strict_record():
    with pytest.raises(ModelSchemaError):
        LegacyOpportunity.from_dict(_new_opportunity().to_dict())
    with pytest.raises(TypeError):
        record_to_json(LegacyOpportunity.from_dict(_old_report()))


def test_run_report_entry_accepts_dict_bytes_and_text():
    run = {"signals": [], "opportunities": [_new_opportunity().to_dict(), _old_report()],
           "counts": {}}
    for report in (run, json.dumps(run, ensure_ascii=False).encode("utf-8"),
                   json.dumps(run, ensure_ascii=False)):
        loaded = opportunities_from_run_report(report)
        assert [type(x) for x in loaded] == [Opportunity, LegacyOpportunity]
        assert loaded[1].opportunity_id == OLD_ID
    assert trade_key_to_dict(loaded[0].trade_key) == KEY
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report({"signals": []})
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report({"opportunities": [{"opportunity_id": "opp:x"}]})
    with pytest.raises(TypeError):
        opportunities_from_run_report(42)


# --------------------------------- 新写入口只收 v1 机会 ID（严格核验，D127 第一批①）

HEX = V1_ID[len("opp:tk-v1:"):]
NON_V1_IDS = [
    OLD_ID,                                   # 已知旧记录格式
    "opp-0001",                               # 非 opp: 的旧串
    "opp:tk-v1:" + "0" * 64,                  # 形式合规但哈希不符
    "opp:tk-v1:" + HEX[:-1],                  # 63 位
    "opp:tk-v1:" + HEX.upper(),               # 大写十六进制
    "opp:tk-v1:" + HEX + "\n",                # 尾随换行
    "OPP:tk-v1:" + HEX,                       # 前缀大小写变体
    "opp:tk-v2:" + "0" * 64,                  # 未知 tk 版本
    "opp:",                                   # 只有前缀
    "",                                       # 空串
]


def _with_id(opp_id: str) -> dict:
    return {**_new_opportunity().to_dict(), "opportunity_id": opp_id}


@pytest.mark.parametrize("bad_id", NON_V1_IDS)
def test_strict_opportunity_rejects_every_non_v1_id(bad_id):
    with pytest.raises(ModelSchemaError):
        Opportunity(**{**_with_id(bad_id), "trade_key": trade_key(**KEY)})
    with pytest.raises(ModelSchemaError):
        Opportunity.from_dict(_with_id(bad_id))


def test_strict_opportunity_rejects_v1_id_of_another_key():
    other_key = {**KEY, "side": -1}
    with pytest.raises(ModelSchemaError):
        replace(_new_opportunity(), trade_key=trade_key(**other_key))
    with pytest.raises(ModelSchemaError):
        replace(_new_opportunity(), opportunity_id=opportunity_id_v1(other_key))


def test_strict_opportunity_accepts_equivalent_key_spellings():
    int_key = {**KEY, "sl_rule": 1, "tp_rule": 2}
    opp = Opportunity(**{**_with_id(V1_ID), "trade_key": trade_key(**int_key)})
    assert opp.opportunity_id == V1_ID


def test_strict_opportunity_keeps_type_error_for_non_trade_key():
    with pytest.raises(TypeError):
        Opportunity(**{**_with_id(V1_ID), "trade_key": dict(KEY)})


def test_read_entry_rejects_v1_id_that_does_not_match_the_key():
    d = _with_id("opp:tk-v1:" + "0" * 64)
    with pytest.raises(ModelSchemaError):
        opportunity_from_report(d)
    run = {"signals": [], "opportunities": [_new_opportunity().to_dict(), d]}
    with pytest.raises(ModelSchemaError):
        opportunities_from_run_report(json.dumps(run).encode("utf-8"))


def test_legacy_opportunity_and_opportunity_partition_on_id_kind():
    assert classify_opportunity_id(_new_opportunity().opportunity_id)[0] == "v1"
    assert classify_opportunity_id(
        LegacyOpportunity.from_dict(_old_report()).opportunity_id)[0] == "legacy"
