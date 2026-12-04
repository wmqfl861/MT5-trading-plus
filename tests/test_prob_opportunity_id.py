"""机会 ID `opp:tk-v1:<SHA-256>`：生产、核验、分类与跨版联结（D127 生产端第一批）。

手算向量取自 `docs/research/t236-c-interfaces.md` §3.2（参考实现
`scripts/research/t236/sparse.py` 两条向量），任何 SHA-256 工具可独立复算。
"""
from datetime import datetime, timedelta, timezone

import pytest

from mt5quant.prob.decision_v2 import TradeKey, trade_key
from mt5quant.prob.opportunity_id import (
    LEGACY_OPP_TEMPLATE, OPPORTUNITY_ID_PREFIX, TRADE_KEY_FIELDS, OpportunityIdError,
    bridge_legacy_to_v1, canonical_trade_key, classify_opportunity_id, full_key_tuple,
    join_by_full_key, legacy_ids_for, legacy_opp_template, opportunity_id_v1,
    parse_legacy_opp, verify_legacy_opp, verify_opportunity_id)
from tests.opp_id_vectors import check_vectors, load_vectors, outcome

# 向量 1（全 ASCII）：规范化后的编码串逐字节为
# {"atr_ref_bar_time":"2026-12-01T12:00:00Z","cancel_rule":"none","card_version":"P001-v1",
#  "entry_kind":"market_next_open","entry_policy_hash":"ep:h-0001",
#  "entry_rule_hash":"er:v1:market_next_open","expiry_rule":"signal_flat_at_k",
#  "gap_rule":"skip_gap_open","horizon_bars":24,"reentry_rule":"after_signal_change",
#  "side":1,"sl_rule":1.0,"symbol":"XAUUSD","timepoint_utc":"2026-12-01T13:00:00Z","tp_rule":2.0}
VEC1 = dict(symbol="XAUUSD", card_version="P001-v1",
            timepoint_utc="2026-12-01T13:00:00Z", side=1,
            entry_kind="market_next_open",
            entry_rule_hash="er:v1:market_next_open",
            entry_policy_hash="ep:h-0001",
            atr_ref_bar_time="2026-12-01T12:00:00Z", sl_rule=1.0, tp_rule=2.0,
            horizon_bars=24, expiry_rule="signal_flat_at_k", cancel_rule="none",
            gap_rule="skip_gap_open", reentry_rule="after_signal_change")
VEC1_SHA = "118fb15cb245820f1ecfae9cc02bda2281c60cd86e387f1a8c32e712f14df571"
# 向量 2（非 ASCII）：只把 entry_rule_hash 换成含中文的串——钉 ensure_ascii=False。
VEC2_SHA = "dad6e5b49c427bc28be1d07244da7e700390d1e1bff5485e3f287091a808e925"


def test_hand_vector_ascii_matches_independent_sha256():
    assert opportunity_id_v1(VEC1) == OPPORTUNITY_ID_PREFIX + VEC1_SHA
    assert TRADE_KEY_FIELDS == TradeKey._fields and len(TRADE_KEY_FIELDS) == 15


def test_hand_vector_non_ascii_pins_ensure_ascii_false():
    assert opportunity_id_v1({**VEC1, "entry_rule_hash": "er:v1:待入场-回踩0.25ATR"}) \
        == OPPORTUNITY_ID_PREFIX + VEC2_SHA


def test_normalization_equivalences_share_one_id():
    base = opportunity_id_v1(VEC1)
    reordered = {name: VEC1[name] for name in reversed(list(VEC1))}
    assert opportunity_id_v1(reordered) == base
    assert opportunity_id_v1({**VEC1, "tp_rule": 2, "sl_rule": 1}) == base
    aware = datetime(2026, 12, 1, 8, 0, tzinfo=timezone(timedelta(hours=-5)))
    assert opportunity_id_v1({**VEC1, "timepoint_utc": aware,
                              "atr_ref_bar_time": "2026-12-01T07:00:00-05:00"}) == base
    for zero in (0.0, -0.0, 0):
        assert opportunity_id_v1({**VEC1, "sl_rule": zero}) == opportunity_id_v1(
            {**VEC1, "sl_rule": 0})
    # trade_key() 的有限数校验保留 -0.0；机会 ID 的规范化必须显式折叠。
    raw = trade_key(**{**VEC1, "sl_rule": -0.0})
    assert raw.sl_rule == 0.0 and str(raw.sl_rule) == "-0.0"
    assert str(canonical_trade_key(raw).sl_rule) == "0.0"
    assert opportunity_id_v1(raw) == opportunity_id_v1({**VEC1, "sl_rule": 0.0})


@pytest.mark.parametrize("change", [
    {"symbol": "EURUSD"}, {"entry_policy_hash": "ep:h-0002"},
    {"horizon_bars": 23}, {"cancel_rule": "none-x"}, {"timepoint_utc": "2026-12-01T13:00:01Z"},
    {"entry_kind": "pending", "entry_rule_hash": "er:v1:pending"},
    {"sl_rule": 1.5}, {"reentry_rule": "never"}])
def test_any_field_change_gives_a_different_id(change):
    assert opportunity_id_v1({**VEC1, **change}) != opportunity_id_v1(VEC1)


@pytest.mark.parametrize("bad", [
    {k: v for k, v in VEC1.items() if k != "symbol"}, {**VEC1, "extra": 1},
    {**VEC1, "symbol": None}, {**VEC1, "side": True}, {**VEC1, "side": 0},
    {**VEC1, "timepoint_utc": "2026-12-01T13:00:00"}, {**VEC1, "entry_kind": "limit"},
    {**VEC1, "horizon_bars": 0}, {**VEC1, "sl_rule": float("nan")}, "not-a-mapping"])
def test_incomplete_or_ill_typed_fields_are_rejected(bad):
    with pytest.raises((OpportunityIdError, TypeError)):
        opportunity_id_v1(bad)


def test_verify_uses_the_same_function_to_produce_and_check():
    oid = opportunity_id_v1(VEC1)
    verify_opportunity_id(oid, trade_key(**VEC1))
    for bad in (oid[:-1] + "0" if oid[-1] != "0" else oid[:-1] + "1", oid + "\n",
                oid.upper(), oid.replace("tk-v1", "tk-v2")):
        with pytest.raises(OpportunityIdError):
            verify_opportunity_id(bad, VEC1)
    with pytest.raises(OpportunityIdError):
        verify_opportunity_id(opportunity_id_v1(VEC1), {**VEC1, "side": -1})


def test_classify_v1_legacy_template_and_opaque_legacy():
    oid = opportunity_id_v1(VEC1)
    assert classify_opportunity_id(oid) == ("v1", VEC1_SHA)
    old = "opp:P001-v1:2026-12-01T13:00:00Z:A1"
    assert classify_opportunity_id(old) == ("legacy", old)
    assert classify_opportunity_id("opp-0001") == ("legacy", "opp-0001")
    assert parse_legacy_opp(old) == {"card_version": "P001-v1",
                                     "timepoint_utc": "2026-12-01T13:00:00Z",
                                     "action": "A1"}
    with pytest.raises(OpportunityIdError):
        parse_legacy_opp("opp-0001")


@pytest.mark.parametrize("bad", [
    "", "   ", "\n", "opp:tk-v1:", "opp:tk-v1:\n", "opp:tk-v1:" + "a" * 63,
    "opp:tk-v1:" + "a" * 65, "opp:tk-v1:" + "A" * 64, "opp:tk-v1:" + "g" * 64,
    "opp:tk-v1:" + "a" * 64 + ":x", "OPP:tk-v1:" + "a" * 64,
    "opp:tk-v1:" + "a" * 64 + "\n", "opp:tk-v2:" + "a" * 64,
    "opp:a:b:2026-12-01T13:00:00Z:A1", "opp:P001-v1:2026-12-01 13:00:00Z:A1",
    "opp:P001-v1:2026-12-01T13:00:00Z:A1\n", "opp::2026-12-01T13:00:00Z:A1",
    "opp:P001-v1:2026-12-01T13:00:00Z:", "opp:tk-v1:xyz"])
def test_malformed_opp_prefixed_strings_are_rejected_not_downgraded(bad):
    with pytest.raises(OpportunityIdError):
        classify_opportunity_id(bad)
    with pytest.raises(OpportunityIdError):
        bridge_legacy_to_v1([(bad, VEC1)])


def test_classify_rejects_non_strings():
    for bad in (None, 1, b"opp:x", object()):
        with pytest.raises(TypeError):
            classify_opportunity_id(bad)


def test_legacy_template_rebuild_check():
    old = "opp:P001-v1:2026-12-01T13:00:00Z:A1"
    assert legacy_opp_template(card_version="P001-v1",
                               timepoint_utc="2026-12-01T13:00:00Z",
                               action="A1") == old
    assert LEGACY_OPP_TEMPLATE.format(card_version="P001-v1",
                                      timepoint_utc="2026-12-01T13:00:00Z",
                                      action="A1") == old
    assert verify_legacy_opp(old, VEC1, action="A1")["action"] == "A1"
    # 卡版本或时点与完整键不符、动作不符（重建串不同）——都拒。
    with pytest.raises(OpportunityIdError):
        verify_legacy_opp(old, {**VEC1, "card_version": "P002-v1"}, action="A1")
    with pytest.raises(OpportunityIdError):
        verify_legacy_opp("opp:P001-v1:2026-12-01T13:00:01Z:A1", VEC1, action="A1")
    with pytest.raises(OpportunityIdError):
        verify_legacy_opp(old, VEC1, action="A2")
    for bad_parts in ({"card_version": "P:1", "timepoint_utc": "2026-12-01T13:00:00Z",
                       "action": "A1"},
                      {"card_version": "P 1", "timepoint_utc": "2026-12-01T13:00:00Z",
                       "action": "A1"},
                      {"card_version": "P001", "timepoint_utc": "2026-12-01 13:00:00Z",
                       "action": "A1"}):
        with pytest.raises(OpportunityIdError):
            legacy_opp_template(**bad_parts)


def test_bridge_and_join_require_the_complete_key():
    old = "opp:P001-v1:2026-12-01T13:00:00Z:A1"
    bridge = bridge_legacy_to_v1([(old, VEC1), ("opp-0001", trade_key(**VEC1))])
    oid = opportunity_id_v1(VEC1)
    assert bridge == {old: oid, "opp-0001": oid}
    assert join_by_full_key(bridge, VEC1) == oid
    assert legacy_ids_for(bridge, trade_key(**VEC1)) == (old, "opp-0001")
    assert full_key_tuple(VEC1) == full_key_tuple(trade_key(**VEC1))
    subset = {k: v for k, v in VEC1.items() if k in ("symbol", "card_version",
                                                     "timepoint_utc")}
    with pytest.raises(OpportunityIdError):
        join_by_full_key(bridge, subset)
    with pytest.raises(OpportunityIdError):
        join_by_full_key(bridge, {**VEC1, "extra": 1})
    with pytest.raises(OpportunityIdError):
        join_by_full_key({old: oid}, {**VEC1, "side": -1})
    # 同一旧串绑两个不同完整键——拒绝歧义。
    with pytest.raises(OpportunityIdError):
        bridge_legacy_to_v1([(old, VEC1), (old, {**VEC1, "side": -1})])
    # v1 ID 不能当桥的旧串；空串/纯空白旧串不能建桥。
    with pytest.raises(OpportunityIdError):
        bridge_legacy_to_v1([(oid, VEC1)])
    for blank in ("", "   ", "\n"):
        with pytest.raises(OpportunityIdError):
            bridge_legacy_to_v1([(blank, VEC1)])


# --------------------------------- S1：双端共用预期表（codex 2026-12-03 裁决 Q5 ①）

_SHARED_TABLE_CASES = load_vectors(opportunity_id_v1(VEC1))


def test_shared_expectation_table_holds_for_production_end():
    # 生产端与研究参考实现 scripts/research/t236/sparse.py 的同名函数共用
    # tests/fixtures/opp_id_classify_vectors.json；两端对同一向量必须同一结果。
    assert check_vectors(classify_opportunity_id, opportunity_id_v1(VEC1),
                         label="生产端") == []


@pytest.mark.parametrize("vid,value,expect", _SHARED_TABLE_CASES,
                         ids=[c[0] for c in _SHARED_TABLE_CASES])
def test_classify_shared_vectors(vid, value, expect):
    kind, kept = outcome(classify_opportunity_id, value)
    if expect == "v1":
        assert kind == "v1" and kept == opportunity_id_v1(VEC1).rsplit(":", 1)[-1]
    elif expect == "legacy":
        assert (kind, kept) == ("legacy", value)        # 原值逐字符保留
    else:
        assert kind == "reject"
        # 拒绝的向量在桥上同样不得降级成旧串。
        with pytest.raises(OpportunityIdError):
            bridge_legacy_to_v1([(value, VEC1)])


# ------------------ S1 后续小提交（codex 2026-12-03 合并裁决 Q3）：拒因与边界


@pytest.mark.parametrize("value", [
    "\ufeffopp:tk-v1:" + "0" * 64, "\u0000opp:x", "\u200bopp:P001-v1:2026-12-01T13:00:00Z:A1",
    " opp:x", "\u00ad\u2060opp:tk-v2:2026-12-01T13:00:00Z:A3", " opp:P001-v1:2026-12-01T13:00:00Z:A1",
])
def test_in_namespace_rejections_name_the_namespace(value):
    """命名空间内的拒绝统一写明「该字符串属于 opp: 命名空间，原串不符合已知格式」。"""
    with pytest.raises(OpportunityIdError, match="opp: 命名空间"):
        classify_opportunity_id(value)


@pytest.mark.parametrize("value", ["", "   ", "\n", "\u200b", "\u0000", " \u00ad\u200b\t"])
def test_blank_like_strings_are_rejected(value):
    """空串、纯空白、纯前导控制／格式字符一律拒。"""
    with pytest.raises(OpportunityIdError, match="空串"):
        classify_opportunity_id(value)


def test_leading_mark_is_not_skipped_and_outside_namespace_strings_are_kept():
    """组合标记 Mn 不加入前导剥离；不在命名空间的带格式字符旧串原样保留。"""
    assert classify_opportunity_id("\u0301opp:x") == ("legacy", "\u0301opp:x")
    assert classify_opportunity_id("\ufeffopp-0001") == ("legacy", "\ufeffopp-0001")
    assert classify_opportunity_id("\u200blegacy-x") == ("legacy", "\u200blegacy-x")


# ---- 独立条目「legacy_opp_template 写／读往返」的可复现样本（codex 2026-12-04 合并裁决 Q4-2） ----
# 旧模板生成器的可生成范围大于旧模板读取器的接受范围。实际调用者只有 verify_legacy_opp（传 trade_key()
# 规范化后的卡版本与时点），走不到这些分支；这里只登记现状，不收紧生成器（涉及生成器接受面变更时
# 另走双端用例与 D62）。
#   时点：生成器接受 1–6 位小数（_Z_TIME）；读端只认无小数或恰 6 位，且须是规范化回自身的合法时刻。
#   动作：生成器接受任意不含冒号与空白的非空串；读端只认 A1–A4。
#   卡版本：生成器接受 tk- 起头的卡版本；读端把 tk- 版本段保留给 v1 键空间，拒。


def test_legacy_template_fractional_timepoint_is_written_but_not_read():
    """写出后读拒样本：3 位小数的规范形状时点，生成器收、读端拒（命名空间内不合已知格式）。"""
    written = legacy_opp_template(card_version="P001-v1",
                                  timepoint_utc="2026-12-04T10:00:00.250Z", action="A1")
    assert written == "opp:P001-v1:2026-12-04T10:00:00.250Z:A1"
    with pytest.raises(OpportunityIdError, match="opp: 命名空间"):
        parse_legacy_opp(written)


@pytest.mark.parametrize("written", [
    legacy_opp_template(card_version="TK-v9", timepoint_utc="2026-12-04T10:00:00Z", action="A1"),
    legacy_opp_template(card_version="P001-v1", timepoint_utc="2026-12-04T10:00:00Z", action="A5"),
])
def test_legacy_template_reserved_version_segment_and_unknown_action_are_written_but_not_read(written):
    """写出后读拒样本：保留版本段（tk- 起头的卡版本，不分大小写）与目录外动作名。"""
    with pytest.raises(OpportunityIdError):
        parse_legacy_opp(written)


@pytest.mark.parametrize("timepoint", ["2026-12-04T10:00:00Z", "2026-12-04T10:00:00.250000Z"])
def test_legacy_template_normal_round_trip(timepoint):
    """正常模板往返对照：规范 UTC 时点（无小数或恰 6 位小数）、目录动作名、普通卡版本。"""
    written = legacy_opp_template(card_version="P001-v1", timepoint_utc=timepoint, action="A3")
    assert written == LEGACY_OPP_TEMPLATE.format(card_version="P001-v1", timepoint_utc=timepoint, action="A3")
    assert parse_legacy_opp(written) == {"card_version": "P001-v1", "timepoint_utc": timepoint, "action": "A3"}


def test_legacy_template_generator_still_requires_colon_and_whitespace_free_parts():
    """生成器自己的拒绝面不变：含冒号或空白的分量、非规范形状的时点在写出端即拒。"""
    for bad in (dict(card_version="P001 v1", timepoint_utc="2026-12-04T10:00:00Z", action="A1"),
                dict(card_version="P001-v1", timepoint_utc="2026-12-04T10:00:00Z", action="A:B"),
                dict(card_version="P001-v1", timepoint_utc="2026-12-04 10:00:00Z", action="A1"),
                dict(card_version="P001-v1", timepoint_utc="2026-12-04T10:00:00.1234567Z", action="A1")):
        with pytest.raises(OpportunityIdError):
            legacy_opp_template(**bad)
