"""T237-2 决策适配器 v2 单元测试（规格 docs/research/t237-p2-offline-engineering-spec-2026-12-01.md
§3/§4 用例 1–4 的适配器侧 + §12 任务书测试清单）。

红测先行：本文件先在父提交（无 decision_v2 模块）上确认 ImportError 红，
存档 docs/reviews/probes/2026-12-01-t237-2-parent-red.txt，再实现转绿。
全部输入为手写合成值；不读任何行情、不联网、不 import MetaTrader5。
覆盖（规格 §4 / §12）：
- 用例 1：三个 Wald 手算值恰为 .1705/.2605/.0505R（用 decision.ev_lower 复现，
  逐位字面量断言）；同一初始空仓状态首次决定入、入、A0；
- 用例 2：同键别名全留行、恰一个决定；异成本别名不能误开（整键关闭）；
  缺价键旁的合法异键仍可选；
- 用例 3：反向同时过门取 A0（按不同键判定；关闭键不参与）；
- 用例 4：待入场只消费无条件净下界；两个边际一律 A0_pending_unpriced，
  适配器从不计算乘积（乘积过门的夹具断言不过门；条件收益为负也弃权）；
- 时点表完整性：恰一个最终决定、优先序逐档、白名单外只旁注、
  持仓期无新开仓与实际空仓分别计数；
- 旧卡不变（用例 9 适配器侧对照）：decision.py::choose/ev_lower 旧输出逐位不变。
"""
from __future__ import annotations

import dataclasses
from datetime import datetime, timezone

import pytest

from mt5quant.prob.decision import ACTION_ORDER, choose, ev_lower
from mt5quant.prob.decision_v2 import (
    A0_REASON_CODES,
    FINAL_REASON_PRIORITY,
    GATE_MULTIPLIER,
    REASON_VOCABULARY,
    ActionQuote,
    TradeKey,
    aggregate_counts,
    decide_timepoint,
    enter_reason,
    trade_key,
)
from mt5quant.prob.tables import CellEstimate

T0 = "2026-12-01T13:00:00Z"
TIE = ("A1", "A2", "A3", "A4")


# ------------------------------------------------------------- 夹具助手


def mk_key(**over) -> TradeKey:
    """最小合法 trade_key（合成品种 SYNTH，市价下一根开盘入场）。"""
    base = dict(
        symbol="SYNTH",
        card_version="card-test-v1",
        timepoint_utc=T0,
        side=1,
        entry_kind="market_next_open",
        entry_rule_hash="const-market-next-open",
        entry_policy_hash="policy-hash-1",
        atr_ref_bar_time="2026-12-01T12:00:00Z",
        sl_rule="entry-1.0xATR14",
        tp_rule="entry+2.0xATR14",
        horizon_bars=24,
        expiry_rule="engine-A-K-bars",
        cancel_rule="none",
        gap_rule="engine-A-gap-semantics",
        reentry_rule="no-reentry-same-bar",
    )
    base.update(over)
    return trade_key(**base)


def mk_quote(**over) -> ActionQuote:
    """默认一个过门的多头 A3 立即候选（lower_net=.17R，c=.05R，门 .10R）。"""
    base = dict(
        situation="S1",
        action="A3",
        side=1,
        trade_key=None,
        lower_net=0.17,
        c_j=0.05,
        cost_source="synthetic:flat-0.05R",
        cost_unit="R",
        p_win=0.40,
        p_loss=0.55,
        p_time=0.05,
        se_win=0.02,
        se_loss=0.02,
        r_win=1.95,
        r_loss=-1.05,
        r_time=0.15,
        layer="cell",
        prob_version="prob-v1",
        estimator_version="wald-v1",
        n_obs=400,
    )
    key_over = {k: v for k, v in over.items()
                if k in TradeKey._fields and k != "side"}
    rest = {k: v for k, v in over.items()
            if k not in TradeKey._fields or k == "side"}
    base.update(rest)
    if base["trade_key"] is None:
        base["trade_key"] = mk_key(**key_over)
    return ActionQuote(**base)


def mk_unpriced(reason, **over):
    """无定价候选（候选级原因必填；构造函数拒绝无原因的无定价候选）。"""
    kw = dict(lower_net=None, c_j=None, cost_source=None,
              cost_unit=None, candidate_reason=reason)
    kw.update(over)
    return mk_quote(**kw)


# ------------------------------------------------- 用例 1：概率变化改变决定


def _case1_est(p_win, p_loss) -> CellEstimate:
    """规格 §4 用例 1 的手写格：SE 均 .03，r̄ = 1.95/−1.05/.10。"""
    return CellEstimate(n=412, p_win=p_win, p_loss=p_loss, p_time=0.07,
                        r_win=1.95, r_loss=-1.05, r_time=0.10,
                        se_win=0.03, se_loss=0.03)


def test_case1_wald_values_exact_and_first_decisions_enter_enter_a0():
    """三个 Wald 手算值恰为 .1705/.2605/.0505R；首次决定入、入、A0。"""
    jia = ev_lower(_case1_est(0.41, 0.52), z=1.0)
    yi = ev_lower(_case1_est(0.44, 0.49), z=1.0)
    bing = ev_lower(_case1_est(0.37, 0.56), z=1.0)
    # 十进制值恰为 .1705/.2605/.0505R（评审重点：逐个复算）
    assert jia == pytest.approx(0.1705, abs=1e-12)
    assert yi == pytest.approx(0.2605, abs=1e-12)
    assert bing == pytest.approx(0.0505, abs=1e-12)
    # IEEE-754 双精度逐位字面量（同一算式顺序的标准库复算，见父提交红测存档）
    assert jia == 0.17049999999999987
    assert yi == 0.26049999999999995
    assert bing == 0.05049999999999975
    # 同一初始空仓状态、同一时点：三份冻结模型的首次决定 = 入、入、A0
    outs = []
    for lw in (jia, yi, bing):
        q = mk_quote(lower_net=lw, c_j=0.05)
        tbl = decide_timepoint([q], tie_order=TIE)
        outs.append((tbl.final_decision, tbl.final_reason))
    assert outs == [("enter_A3", "enter_A3"),
                    ("enter_A3", "enter_A3"),
                    ("A0", "A0_ev_below")]
    # 丙的行确实没过门（.0505R < 门 2×.05 = .10R）
    tbl_c = decide_timepoint([mk_quote(lower_net=bing, c_j=0.05)], tie_order=TIE)
    assert tbl_c.rows[0].gate_pass is False
    assert tbl_c.rows[0].gate_evaluated is True


# --------------------------------------------- 用例 2：别名折叠与异成本核门


def test_case2_same_key_aliases_keep_all_rows_single_decision():
    """(i) 同键别名全留行、alias_of 同指代表、恰一个最终决定。"""
    k = mk_key()
    q1 = mk_quote(trade_key=k, situation="S1")
    q2 = mk_quote(trade_key=k, situation="S2")
    tbl = decide_timepoint([q1, q2], tie_order=TIE)
    assert len(tbl.rows) == 2                    # 两行候选都保留（假设不合并）
    assert {r.situation for r in tbl.rows} == {"S1", "S2"}
    assert tbl.final_decision == "enter_A3"      # 恰一个最终决定
    reps = [i for i, r in enumerate(tbl.rows) if r.is_alias_representative]
    assert reps == [0]                           # 平手按登记序取先
    assert tbl.rows[1].alias_of == 0
    assert tbl.rows[0].alias_of is None
    assert tbl.selected_trade_key == k
    assert tbl.n_open_keys == 1                  # 折叠后一个键只执行一次


def test_case2_mixed_cost_alias_cannot_open_key():
    """(ii) 异成本别名：任一别名 lower_net_j − 2c_j < 0 → 整键关闭。"""
    k = mk_key()
    good = mk_quote(trade_key=k, situation="S1", lower_net=0.11, c_j=0.05)
    bad = mk_quote(trade_key=k, situation="S2", lower_net=0.11, c_j=0.06)
    tbl = decide_timepoint([good, bad], tie_order=TIE)
    assert tbl.final_reason == "A0_ev_below"     # 该键不开放 → 本时点 A0
    assert tbl.final_decision == "A0"
    for r in tbl.rows:                           # 每个别名的门都逐个核过
        assert r.gate_evaluated is True
        assert r.gate_pass is False
        assert r.key_open is False
    assert tbl.n_open_keys == 0


def test_gate_boundary_exact_zero_passes():
    """lower_net − 2c_j = 0 恰好过门（D41：≥）。"""
    q = mk_quote(lower_net=0.10, c_j=0.05)
    tbl = decide_timepoint([q], tie_order=TIE)
    assert tbl.final_decision == "enter_A3"


def test_case2_missing_price_closes_key_but_legal_other_key_survives():
    """(iii) 同键一个别名缺概率行 → 整键关闭；旁边合法异键仍可选。

    即第六份裁决①混合用例①：缺价别名关闭整个键，旁边另有合格异键时仍可入场。
    """
    kbad = mk_key(entry_policy_hash="policy-hash-1")
    kgood = mk_key(entry_policy_hash="policy-hash-2")
    q_missing = mk_unpriced("A0_no_model_row", trade_key=kbad, situation="S1")
    q_priced = mk_quote(trade_key=kbad, situation="S2", lower_net=0.30, c_j=0.05)
    q_other = mk_quote(trade_key=kgood, action="A1", lower_net=0.12, c_j=0.05)
    tbl = decide_timepoint([q_missing, q_priced, q_other], tie_order=TIE)
    # 缺价别名关闭整键——不能"取最低净下界再配上较低成本"
    assert tbl.final_decision == "enter_A1"
    assert tbl.selected_trade_key == kgood
    badrows = [r for r in tbl.rows if r.trade_key == kbad]
    assert all(r.gate_pass is False for r in badrows)
    assert any(r.candidate_reason == "A0_no_model_row" for r in badrows)
    assert tbl.rows[[r.trade_key for r in tbl.rows].index(kgood)].gate_pass is True


def test_excluded_alias_does_not_block_its_key():
    """白名单外别名不参与核门，也不挡同键其余别名的开放。"""
    k = mk_key()
    q_excluded = mk_quote(trade_key=k, situation="S1", catalog_excluded=True)
    q_in = mk_quote(trade_key=k, situation="S2", lower_net=0.30, c_j=0.05)
    tbl = decide_timepoint([q_excluded, q_in], tie_order=TIE)
    assert tbl.final_decision == "enter_A3"
    assert tbl.rows[0].catalog_excluded is True
    assert tbl.rows[0].gate_evaluated is False
    assert tbl.rows[1].gate_pass is True


# ------------------------------------------- 用例 3：反向同时过门取 A0


def test_case3_opposite_conflict_a0_and_closed_key_not_participating():
    """两个不同键双向过门 → A0_opposite_conflict；关闭键不参与冲突判定。"""
    klong = mk_key(entry_policy_hash="p-long", side=1)
    kshort = mk_key(entry_policy_hash="p-short", side=-1)
    qlong = mk_quote(trade_key=klong, action="A1", side=1, lower_net=0.14,
                     c_j=0.05)
    qshort = mk_quote(trade_key=kshort, action="A3", side=-1, lower_net=0.11,
                      c_j=0.05)
    tbl = decide_timepoint([qlong, qshort], tie_order=TIE)
    assert tbl.final_decision == "A0"
    assert tbl.final_reason == "A0_opposite_conflict"
    assert all(r.gate_pass for r in tbl.rows)    # 两行候选都标过门 = true
    assert tbl.opposite_conflict is True
    assert tbl.in_denominator is True
    assert aggregate_counts([tbl])["reason_counts"] == {"A0_opposite_conflict": 1}
    # 空头键因异成本别名关闭后，冲突判定只剩多头开放键 → 入场，不算冲突
    qshort_bad = mk_quote(trade_key=kshort, action="A3", side=-1,
                          lower_net=0.11, c_j=0.06)
    tbl2 = decide_timepoint([qlong, qshort, qshort_bad], tie_order=TIE)
    assert tbl2.final_decision == "enter_A1"
    assert tbl2.opposite_conflict is False
    assert tbl2.selected_trade_key == klong


# --------------------------------- 用例 4：待入场的估值与两个边际不相乘


def test_case4_pending_uncond_bound_selectable_and_key_shape():
    """(a) 有 lower_net_uncond 的待入场候选可被选中；键不含成交根。"""
    kp = mk_key(entry_kind="pending", entry_rule_hash="limit-L-N-bars-cancel")
    q = mk_quote(trade_key=kp, lower_net=0.12, c_j=0.05)
    tbl = decide_timepoint([q], tie_order=TIE)
    assert tbl.final_decision == "enter_A3"
    assert tbl.selected_trade_key.entry_kind == "pending"
    # 键的字段集合就是规格 §3.2 的 15 个——未来开盘价与实际成交根 e′ 没有落点
    assert set(TradeKey._fields) == {
        "symbol", "card_version", "timepoint_utc", "side", "entry_kind",
        "entry_rule_hash", "entry_policy_hash", "atr_ref_bar_time",
        "sl_rule", "tp_rule", "horizon_bars", "expiry_rule", "cancel_rule",
        "gap_rule", "reentry_rule"}
    assert not any(f in TradeKey._fields
                   for f in ("fill_bar", "entry_bar", "future_open"))


def test_case4_two_marginals_are_never_multiplied():
    """(b)(c) 只有两个边际下界：乘积过门的夹具也不过门；正负都弃权。"""
    kp = mk_key(entry_kind="pending", entry_rule_hash="limit-L-N-bars-cancel")
    # (b) p_fill_lower=.6 × lower_cond=.30 = .18 ≥ 门 .10——但不是联合有效
    qb = mk_quote(trade_key=kp, lower_net=None, c_j=None, cost_source=None,
                  cost_unit=None, candidate_reason="A0_pending_unpriced",
                  pending_marginals=(0.6, 0.30))
    tbl = decide_timepoint([qb], tie_order=TIE)
    assert tbl.final_reason == "A0_pending_unpriced"   # 条件收益为正也弃权
    assert tbl.final_decision == "A0"
    assert tbl.rows[0].gate_pass is False
    assert tbl.rows[0].gate_evaluated is False   # 适配器从未拿它过门
    assert tbl.in_denominator is True
    # (c) 条件下界 −.05R：同样弃权（裁决③：条件收益正负都记 A0_pending_unpriced）
    qc = mk_quote(trade_key=kp, lower_net=None, c_j=None, cost_source=None,
                  cost_unit=None, candidate_reason="A0_pending_unpriced",
                  pending_marginals=(0.6, -0.05))
    tbl2 = decide_timepoint([qc], tie_order=TIE)
    assert tbl2.final_reason == "A0_pending_unpriced"


def test_pending_and_immediate_compete_by_lower_bound():
    """同向待入场与立即入场都过门时，取下界最高者。"""
    ki = mk_key(entry_policy_hash="p-imm", entry_kind="market_next_open")
    kp = mk_key(entry_policy_hash="p-pend", entry_kind="pending",
                entry_rule_hash="limit-L")
    qi = mk_quote(trade_key=ki, lower_net=0.11, c_j=0.05)
    qp = mk_quote(trade_key=kp, lower_net=0.13, c_j=0.05)
    tbl = decide_timepoint([qi, qp], tie_order=TIE)
    assert tbl.final_decision == "enter_A3"
    assert tbl.selected_trade_key == kp
    assert tbl.same_side_multi_key_open is True


# --------------------------------------------- 时点表完整性与优先序逐档


def test_reason_vocabulary_is_the_11_codes():
    assert REASON_VOCABULARY == (
        "enter_<action>", "A0_no_trigger", "A0_ev_below",
        "A0_opposite_conflict", "A0_already_holding", "A0_pending_unpriced",
        "A0_feature_unavailable", "A0_no_model_row", "A0_no_cost",
        "A0_warmup", "A0_catalog_excluded")
    assert len(A0_REASON_CODES) == 10
    assert enter_reason("A3") == "enter_A3"


def test_priority_constant_frozen_by_ruling6():
    """多原因优先序：第六份裁决（2026-12-01）第二部分①修订后批准冻结。

    合格时点依次判：已持仓 → 必需特征故障 → 开放键双向冲突 → 有开放键则
    入场（`enter_<动作>`，不是弃权，故不在常量内）→ 有完整定价键但均不过门
    → 不可定价 → 无适用候选；不可定价内部固定
    pending_unpriced > no_model_row > no_cost。
    """
    assert FINAL_REASON_PRIORITY == (
        "A0_already_holding", "A0_feature_unavailable",
        "A0_opposite_conflict", "A0_ev_below",
        "A0_pending_unpriced", "A0_no_model_row", "A0_no_cost",
        "A0_no_trigger")
    assert GATE_MULTIPLIER == 2.0


def test_priority_holding_beats_everything():
    klong = mk_key(entry_policy_hash="p1", side=1)
    kshort = mk_key(entry_policy_hash="p2", side=-1)
    quotes = [
        mk_quote(trade_key=klong, action="A1", side=1, lower_net=0.20),
        mk_quote(trade_key=kshort, action="A3", side=-1, lower_net=0.20),
        mk_unpriced("A0_no_cost"),
    ]
    tbl = decide_timepoint(quotes, tie_order=TIE, holding=True)
    assert tbl.final_reason == "A0_already_holding"   # 优先序第 1 档
    assert tbl.in_denominator is True
    assert all(r.gate_evaluated is False for r in tbl.rows)


def test_priority_priced_judgement_beats_unpriced_annotation():
    failing_long = mk_quote(trade_key=mk_key(entry_policy_hash="p1"),
                            action="A1", side=1, lower_net=0.05)
    failing_short = mk_quote(trade_key=mk_key(entry_policy_hash="p2", side=-1),
                             action="A3", side=-1, lower_net=0.05)
    unpriced = mk_unpriced("A0_no_model_row")
    # 已定价、无冲突、全部过门失败 → A0_ev_below（即使同时有未定价候选）
    tbl = decide_timepoint([failing_long, unpriced], tie_order=TIE)
    assert tbl.final_reason == "A0_ev_below"
    # 已定价且过门、双向冲突 → A0_opposite_conflict 压过未定价旁注
    tbl2 = decide_timepoint([failing_long, failing_short, unpriced],
                            tie_order=TIE)
    assert tbl2.final_reason == "A0_ev_below"   # 两键都没过门：冲突无从谈起
    open_long = mk_quote(trade_key=mk_key(entry_policy_hash="p1"),
                         action="A1", side=1, lower_net=0.20)
    open_short = mk_quote(trade_key=mk_key(entry_policy_hash="p2", side=-1),
                          action="A3", side=-1, lower_net=0.20)
    tbl3 = decide_timepoint([open_long, open_short, unpriced], tie_order=TIE)
    assert tbl3.final_reason == "A0_opposite_conflict"


def test_unpriced_summary_sub_order_frozen():
    """不可定价内部固定子序（第六份裁决①）：
    pending_unpriced > no_model_row > no_cost。"""
    kp = mk_key(entry_kind="pending", entry_rule_hash="limit-L")
    t = decide_timepoint([mk_unpriced("A0_no_cost"),
                          mk_unpriced("A0_no_model_row"),
                          mk_unpriced("A0_pending_unpriced", trade_key=kp)],
                         tie_order=TIE)
    assert t.final_reason == "A0_pending_unpriced"
    t2 = decide_timepoint([mk_unpriced("A0_no_cost"),
                           mk_unpriced("A0_no_model_row")], tie_order=TIE)
    assert t2.final_reason == "A0_no_model_row"
    t3 = decide_timepoint([mk_unpriced("A0_no_cost")], tie_order=TIE)
    assert t3.final_reason == "A0_no_cost"


def test_feature_failure_is_explicit_timepoint_level_input():
    """全局必需特征故障是显式输入（第六份裁决①），优先序第 2 档。

    特征故障不得先因查表失败记成缺模型：行级标记 A0_feature_unavailable
    只允许在显式 flag 下出现；flag 与已定价候选矛盾即拒绝。
    """
    q_feat = mk_quote(trade_key=mk_key(entry_policy_hash="p-feat"),
                      lower_net=None, c_j=None, cost_source=None,
                      cost_unit=None, candidate_reason="A0_feature_unavailable")
    # flag + 特征故障行：时点记 A0_feature_unavailable，入分母，行保留行级原因
    tbl = decide_timepoint([q_feat], tie_order=TIE, feature_unavailable=True)
    assert tbl.final_reason == "A0_feature_unavailable"
    assert tbl.final_decision == "A0"
    assert tbl.in_denominator is True
    assert tbl.rows[0].candidate_reason == "A0_feature_unavailable"  # 行保留原因
    assert tbl.rows[0].gate_evaluated is False
    # 特征故障紧随已持仓（第 1 档压过第 2 档）
    tbl2 = decide_timepoint([q_feat], tie_order=TIE, holding=True,
                            feature_unavailable=True)
    assert tbl2.final_reason == "A0_already_holding"
    assert tbl2.in_denominator is True
    # 无 flag 却记特征故障行 → 拒绝（不得静默落别的码）
    with pytest.raises(ValueError):
        decide_timepoint([q_feat], tie_order=TIE)
    # flag 与已定价候选矛盾 → 拒绝（全局特征故障下不可能有已定价候选）
    q_priced = mk_quote(trade_key=mk_key(entry_policy_hash="p-ok"))
    with pytest.raises(ValueError):
        decide_timepoint([q_priced], tie_order=TIE, feature_unavailable=True)
    assert aggregate_counts([tbl])["reason_counts"] == \
        {"A0_feature_unavailable": 1}


def test_ruling6_mixed_case_2_complete_priced_fail_and_pending_unpriced():
    """混合用例②：完整定价键不过门 + 待入场键缺联合下界 → 最终 A0_ev_below，
    待入场行保留 A0_pending_unpriced。"""
    kc = mk_key(entry_policy_hash="p-complete")
    kp = mk_key(entry_policy_hash="p-pend", entry_kind="pending",
                entry_rule_hash="limit-L")
    q_fail = mk_quote(trade_key=kc, lower_net=0.05, c_j=0.05)   # .05−.10 < 0
    q_pend = mk_quote(trade_key=kp, lower_net=None, c_j=None,
                      cost_source=None, cost_unit=None,
                      candidate_reason="A0_pending_unpriced",
                      pending_marginals=(0.6, 0.30))    # 乘积 .18 本可过门但非联合有效
    tbl = decide_timepoint([q_fail, q_pend], tie_order=TIE)
    assert tbl.final_reason == "A0_ev_below"
    assert tbl.final_decision == "A0"
    assert tbl.rows[0].gate_evaluated is True
    assert tbl.rows[0].gate_pass is False
    assert tbl.rows[1].candidate_reason == "A0_pending_unpriced"  # 行保留原因
    assert tbl.rows[1].gate_pass is False
    assert tbl.n_open_keys == 0


def test_ruling6_mixed_case_3_half_priced_key_is_not_complete():
    """混合用例③：同键一条别名有价、另一条缺价 → 该键不是完整定价键，
    不能充当完整定价键；时点落不可定价（A0_no_model_row），不是 A0_ev_below。"""
    k = mk_key()
    q_priced = mk_quote(trade_key=k, situation="S1", lower_net=0.30, c_j=0.05)
    q_missing = mk_unpriced("A0_no_model_row", trade_key=k, situation="S2")
    tbl = decide_timepoint([q_priced, q_missing], tie_order=TIE)
    assert tbl.final_reason == "A0_no_model_row"
    assert tbl.final_decision == "A0"
    assert tbl.n_open_keys == 0
    assert tbl.rows[0].gate_pass is False               # 键不开放
    assert tbl.rows[0].key_open is False
    assert tbl.rows[0].gate_evaluated is True
    assert tbl.rows[1].candidate_reason == "A0_no_model_row"
    assert tbl.rows[1].gate_evaluated is False


def test_result_invariant_under_input_permutation():
    """输入排列不影响结果（第六份裁决①）：final/selected/键开放与行级原因
    的多重集在排列下不变。"""
    kc = mk_key(entry_policy_hash="p-complete")          # 完整定价、不过门
    kg = mk_key(entry_policy_hash="p-good")              # 完整定价、过门（多头）
    kp = mk_key(entry_policy_hash="p-pend", entry_kind="pending",
                entry_rule_hash="limit-L")               # 待入场缺联合下界
    q_fail = mk_quote(trade_key=kc, lower_net=0.05, c_j=0.05)
    q_good = mk_quote(trade_key=kg, lower_net=0.14, c_j=0.05)
    q_pend = mk_quote(trade_key=kp, lower_net=None, c_j=None,
                      cost_source=None, cost_unit=None,
                      candidate_reason="A0_pending_unpriced",
                      pending_marginals=(0.6, 0.30))
    base = decide_timepoint([q_fail, q_good, q_pend], tie_order=TIE)
    assert (base.final_decision, base.final_reason) == ("enter_A3", "enter_A3")
    assert base.selected_trade_key == kg
    for order in ([q_pend, q_good, q_fail], [q_good, q_fail, q_pend],
                  [q_fail, q_pend, q_good]):
        tbl = decide_timepoint(order, tie_order=TIE)
        assert (tbl.final_decision, tbl.final_reason) == \
            (base.final_decision, base.final_reason)
        assert tbl.selected_trade_key == base.selected_trade_key
        assert tbl.n_open_keys == base.n_open_keys == 1
        assert tbl.opposite_conflict is False
        sig = sorted((r.situation, r.action, r.candidate_reason or "",
                      str(r.key_open)) for r in tbl.rows)
        assert sig == sorted((r.situation, r.action, r.candidate_reason or "",
                              str(r.key_open)) for r in base.rows)


def test_catalog_excluded_only_annotated():
    """白名单外候选只旁注：不产生原因码、不抹掉本来合格的时点。

    即第六份裁决①混合用例④：过滤后无适用候选且其余前置均正常时记
    A0_no_trigger。
    """
    kx = mk_key(entry_policy_hash="p-x")
    q_excluded = mk_quote(trade_key=kx, catalog_excluded=True)
    tbl = decide_timepoint([q_excluded], tie_order=TIE)
    assert tbl.final_reason == "A0_no_trigger"       # 适用候选为空
    assert tbl.rows[0].catalog_excluded is True
    assert tbl.rows[0].candidate_reason is None
    assert tbl.rows[0].gate_evaluated is False
    assert tbl.n_excluded_candidates == 1
    kq = mk_key(entry_policy_hash="p-q")
    q_good = mk_quote(trade_key=kq)
    tbl2 = decide_timepoint([q_excluded, q_good], tie_order=TIE)
    assert tbl2.final_decision == "enter_A3"         # 旁注不抹掉合格时点


def test_empty_timepoint_is_no_trigger_in_denominator():
    tbl = decide_timepoint([], tie_order=TIE, timepoint_utc=T0)
    assert tbl.final_decision == "A0"
    assert tbl.final_reason == "A0_no_trigger"       # 实际空仓
    assert tbl.in_denominator is True
    assert tbl.rows == ()
    assert tbl.timepoint_utc == T0


def test_warmup_not_in_denominator():
    tbl = decide_timepoint([mk_quote()], tie_order=TIE, warmup=True)
    assert tbl.final_reason == "A0_warmup"
    assert tbl.in_denominator is False
    assert all(r.gate_evaluated is False for r in tbl.rows)
    agg = aggregate_counts([tbl])
    assert agg["warmup_timepoints"] == 1
    assert agg["n_in_denominator"] == 0


def test_final_tie_frozen_tie_order_then_key_order():
    """下界并列：先按冻结目录序（动作），同动作再按键字典序。"""
    ka = mk_key(entry_policy_hash="p-a")
    kb = mk_key(entry_policy_hash="p-b")
    qa = mk_quote(trade_key=ka, action="A3", lower_net=0.12)
    qb = mk_quote(trade_key=kb, action="A1", lower_net=0.12)
    tbl = decide_timepoint([qa, qb], tie_order=TIE)
    assert tbl.final_decision == "enter_A1"
    assert tbl.selected_trade_key == kb
    kx = mk_key(symbol="AAA", entry_policy_hash="p-x")
    ky = mk_key(symbol="BBB", entry_policy_hash="p-y")
    qx = mk_quote(trade_key=kx, lower_net=0.12)
    qy = mk_quote(trade_key=ky, lower_net=0.12)
    tbl2 = decide_timepoint([qy, qx], tie_order=("A3",))
    assert tbl2.selected_trade_key == kx             # 键字典序取先


def test_same_key_cross_action_representative_by_catalog_order():
    """评审 S1：键不含动作字段，同键别名可跨动作；代表平手按目录序取先，
    最终入场码以代表的动作命名；输入排列不影响结果。"""
    k = mk_key()
    qa3 = mk_quote(trade_key=k, situation="S1", action="A3", lower_net=0.12)
    qa1 = mk_quote(trade_key=k, situation="S2", action="A1", lower_net=0.12)
    tbl = decide_timepoint([qa3, qa1], tie_order=TIE)      # 平手 → A1（目录序先）
    assert tbl.final_decision == "enter_A1"
    reps = [i for i, r in enumerate(tbl.rows) if r.is_alias_representative]
    assert reps == [1]                                     # 代表 = A1 行
    assert tbl.rows[0].alias_of == 1
    tbl2 = decide_timepoint([qa1, qa3], tie_order=TIE)     # 排列不变
    assert tbl2.final_decision == "enter_A1"
    assert tbl2.rows[0].is_alias_representative is True    # A1 行仍是代表
    assert tbl2.rows[0].alias_of is None
    assert tbl2.rows[1].alias_of == 0
    # 下界不同时仍取最低者（与动作目录序无关）
    qa3_low = mk_quote(trade_key=k, situation="S1", action="A3", lower_net=0.11)
    tbl3 = decide_timepoint([qa1, qa3_low], tie_order=TIE)
    assert tbl3.final_decision == "enter_A3"


def test_candidate_row_gate_threshold_column():
    """评审 S2：候选行带显式门槛列 2c_j（可复算）；无 c_j → None。"""
    q = mk_quote(c_j=0.05)
    tbl = decide_timepoint([q], tie_order=TIE)
    assert tbl.rows[0].gate_threshold == pytest.approx(0.10)
    # 未定价但照录成本 → 照记门槛
    q_cost_only = mk_unpriced("A0_no_model_row", c_j=0.06,
                              cost_source="synthetic:flat-0.06R",
                              cost_unit="R")
    tbl2 = decide_timepoint([q_cost_only], tie_order=TIE)
    assert tbl2.rows[0].gate_threshold == pytest.approx(0.12)
    # 无成本 → None
    q_nc = mk_unpriced("A0_no_cost")
    tbl3 = decide_timepoint([q_nc], tie_order=TIE)
    assert tbl3.rows[0].gate_threshold is None


def test_timepoint_string_parsed_then_normalized():
    """评审 S4：字符串时点先解析再规范化——同刻异写法不成异键。"""
    k_z = mk_key(timepoint_utc="2026-12-01T13:00:00Z")
    k_offset = mk_key(timepoint_utc="2026-12-01T08:00:00-05:00")  # 同一刻
    k_dt = mk_key(timepoint_utc=datetime(2026, 12, 1, 13, tzinfo=timezone.utc))
    assert k_z == k_offset == k_dt
    assert k_z.timepoint_utc == "2026-12-01T13:00:00Z"
    # 亚秒保留（不同亚秒是不同时刻，不得折叠）
    k_ms = mk_key(timepoint_utc="2026-12-01T13:00:00.500000Z")
    assert k_ms.timepoint_utc == "2026-12-01T13:00:00.500000Z"
    assert k_ms != k_z
    # naive 串与解析不了的串拒绝
    with pytest.raises(ValueError):
        mk_key(timepoint_utc="2026-12-01T13:00:00")        # 无偏移
    with pytest.raises(ValueError):
        mk_key(timepoint_utc="not-a-time")
    with pytest.raises(ValueError):
        mk_key(atr_ref_bar_time="2026-12-01 13:00 UTC")    # 非 RFC 3339


# ------------------------------------------------------- 三个诊断计数


def test_three_diagnostic_counts():
    """§3.3 三个数从候选行可复算：同向择优、双向冲突、可定价多动作。"""
    # 不同入场规则的同向占位动作 → 择优非零（用例 8 的适配器侧演示）
    k1 = mk_key(entry_policy_hash="p1")
    k2 = mk_key(entry_policy_hash="p2", entry_kind="pending",
                entry_rule_hash="limit-L")
    q1 = mk_quote(trade_key=k1, lower_net=0.14)
    q2 = mk_quote(trade_key=k2, lower_net=0.12)
    tbl = decide_timepoint([q1, q2], tie_order=TIE)
    assert tbl.same_side_multi_key_open is True
    assert tbl.n_open_keys == 2
    assert tbl.priced_distinct_actions == 1          # 都是 A3
    agg = aggregate_counts([tbl])
    assert agg["ct_same_side_arbitrage"] == 1
    assert agg["ct_opposite_conflict"] == 0
    # 立即入场同卡同括号样例：同键折叠后同向择优结构性为零（§3.3）
    ks = mk_key(entry_policy_hash="p1")
    tbl2 = decide_timepoint([mk_quote(trade_key=ks, situation="S1", lower_net=0.14),
                             mk_quote(trade_key=ks, situation="S2", lower_net=0.12)],
                            tie_order=TIE)
    assert tbl2.same_side_multi_key_open is False
    assert aggregate_counts([tbl2])["ct_same_side_arbitrage"] == 0
    # 可定价的不同动作 ≥ 2
    q_a2 = mk_quote(trade_key=mk_key(entry_policy_hash="p3"), action="A2",
                    lower_net=0.11)
    tbl3 = decide_timepoint([q1, q_a2], tie_order=TIE)
    assert tbl3.priced_distinct_actions == 2
    assert aggregate_counts([tbl3])["ct_priced_multi_action"] == 1


def test_counts_holding_no_trigger_warmup_separate():
    """持仓期无新开仓与实际空仓分别计数；预热不入分母；和 = 入分母时点数。"""
    q = mk_quote()
    tables = [
        decide_timepoint([], tie_order=TIE, timepoint_utc=T0),
        decide_timepoint([q], tie_order=TIE),
        decide_timepoint([q], tie_order=TIE, holding=True),
        decide_timepoint([q], tie_order=TIE, warmup=True),
    ]
    agg = aggregate_counts(tables)
    assert agg["reason_counts"] == {"A0_no_trigger": 1, "enter_A3": 1,
                                    "A0_already_holding": 1}
    assert agg["n_timepoints"] == 4
    assert agg["n_in_denominator"] == 3
    assert sum(agg["reason_counts"].values()) == agg["n_in_denominator"]
    assert agg["warmup_timepoints"] == 1
    assert agg["a0_timepoints"] == 2      # no_trigger + already_holding（分计）
    assert agg["enter_timepoints"] == 1
    assert aggregate_counts([]) == {
        "n_timepoints": 0, "n_in_denominator": 0, "reason_counts": {},
        "warmup_timepoints": 0, "a0_timepoints": 0, "enter_timepoints": 0,
        "ct_priced_multi_action": 0, "ct_same_side_arbitrage": 0,
        "ct_opposite_conflict": 0}


# ------------------------------------------------------- 旧卡不变（用例 9）


def test_v1_choose_and_ev_lower_bit_for_bit_unchanged():
    """decision.py::choose / ev_lower 对旧输入的输出逐位不变（用例 9 对照）。

    期望值为 IEEE-754 双精度逐位字面量；decision_v2 不 import、不改该模块，
    本测试是合入门槛的适配器侧对照。
    """
    rich = CellEstimate(n=400, p_win=0.40, p_loss=0.55, p_time=0.05,
                        r_win=1.95, r_loss=-1.05, r_time=0.15,
                        se_win=0.02, se_loss=0.02)
    poor = CellEstimate(n=400, p_win=0.40, p_loss=0.55, p_time=0.05,
                        r_win=1.95, r_loss=-1.05, r_time=0.15,
                        se_win=0.05, se_loss=0.05)
    assert ev_lower(rich, z=1.0) == 0.14999999999999983
    assert ev_lower(poor, z=1.0) == 0.05999999999999985
    assert choose([("A3", rich, 0.05)], z=1.0, threshold_mult=2.0) == "A3"
    assert choose([("A3", poor, 0.05)], z=1.0, threshold_mult=2.0) is None
    # 并列取 ACTION_ORDER 最前者；门槛用逐候选成本；未知动作拒绝
    assert choose([("A4", rich, 0.05), ("A1", rich, 0.05)], z=1.0,
                  threshold_mult=2.0) == "A1"
    assert choose([("A1", rich, 0.05), ("A3", rich, 0.10)], z=1.0,
                  threshold_mult=2.0) == "A1"
    with pytest.raises(ValueError):
        choose([("A9", rich, 0.05)], z=1.0, threshold_mult=2.0)
    assert ACTION_ORDER == ("A1", "A2", "A3", "A4")


# ------------------------------------------------------- 构造与校验（fail-closed）


def test_trade_key_fields_order_and_hashability():
    k = mk_key()
    assert TradeKey._fields == (
        "symbol", "card_version", "timepoint_utc", "side", "entry_kind",
        "entry_rule_hash", "entry_policy_hash", "atr_ref_bar_time",
        "sl_rule", "tp_rule", "horizon_bars", "expiry_rule", "cancel_rule",
        "gap_rule", "reentry_rule")
    assert k == mk_key()
    assert hash(k) == hash(mk_key())
    assert k != mk_key(card_version="card-test-v2")
    assert k != mk_key(atr_ref_bar_time="2026-12-01T11:00:00Z")
    assert k != mk_key(cancel_rule="cancel-on-opposite-break")
    assert {k, mk_key()} and len({k, mk_key(card_version="x")}) == 2


def test_trade_key_datetime_normalized_to_utc_string():
    k = mk_key(timepoint_utc=datetime(2026, 12, 1, 13, tzinfo=timezone.utc))
    assert k.timepoint_utc == T0
    assert k == mk_key()
    with pytest.raises(ValueError):
        mk_key(timepoint_utc=datetime(2026, 12, 1, 13))   # naive 拒绝


def test_trade_key_validation_errors():
    with pytest.raises(ValueError):
        mk_key(symbol="")
    with pytest.raises(ValueError):
        mk_key(card_version="")
    with pytest.raises(ValueError):
        mk_key(side=0)
    with pytest.raises(ValueError):
        mk_key(side=True)
    with pytest.raises(ValueError):
        mk_key(entry_kind="limit")
    with pytest.raises(ValueError):
        mk_key(entry_rule_hash="")
    with pytest.raises(ValueError):
        mk_key(entry_policy_hash="")
    with pytest.raises(ValueError):
        mk_key(atr_ref_bar_time="")
    with pytest.raises(ValueError):
        mk_key(horizon_bars=0)
    with pytest.raises(ValueError):
        mk_key(horizon_bars=True)
    with pytest.raises(ValueError):
        mk_key(sl_rule="")
    with pytest.raises(ValueError):
        mk_key(tp_rule=float("nan"))
    with pytest.raises(ValueError):
        mk_key(expiry_rule="")
    with pytest.raises(ValueError):
        mk_key(cancel_rule="")
    with pytest.raises(ValueError):
        mk_key(gap_rule="")
    with pytest.raises(ValueError):
        mk_key(reentry_rule="")
    with pytest.raises(ValueError):
        mk_key(sl_rule=True)


def test_quote_fail_closed_validation():
    with pytest.raises(ValueError):          # 定价缺成本来源
        mk_quote(cost_source=None)
    with pytest.raises(ValueError):          # 定价缺成本单位
        mk_quote(cost_unit=None)
    with pytest.raises(ValueError):          # 成本单位必须 R（门是 2c_j，R 口径）
        mk_quote(cost_unit="USD")
    with pytest.raises(ValueError):          # 成本为负
        mk_quote(c_j=-0.01)
    with pytest.raises(ValueError):          # 下界非有限
        mk_quote(lower_net=float("nan"))
    with pytest.raises(ValueError):          # 未定价却带下界
        mk_quote(candidate_reason="A0_no_cost")
    with pytest.raises(ValueError):          # 无定价也无候选级原因
        mk_quote(lower_net=None, c_j=None, cost_source=None, cost_unit=None)
    with pytest.raises(ValueError):          # 未知候选级原因
        mk_quote(lower_net=None, c_j=None, cost_source=None, cost_unit=None,
                 candidate_reason="A0_ev_below")
    with pytest.raises(ValueError):          # 立即候选不能记 pending_unpriced
        mk_quote(candidate_reason="A0_pending_unpriced")
    with pytest.raises(ValueError):          # 边际只属于待入场
        mk_quote(pending_marginals=(0.6, 0.30))
    with pytest.raises(ValueError):          # 边际与无条件界不能同给
        mk_quote(trade_key=mk_key(entry_kind="pending",
                                  entry_rule_hash="limit-L"),
                 pending_marginals=(0.6, 0.30))
    with pytest.raises(ValueError):          # 边际须配 pending_unpriced 原因
        mk_quote(trade_key=mk_key(entry_kind="pending",
                                  entry_rule_hash="limit-L"),
                 candidate_reason="A0_no_cost",
                 pending_marginals=(0.6, 0.30))
    with pytest.raises(ValueError):          # side 与键不一致
        mk_quote(side=-1)
    with pytest.raises(ValueError):          # ny_hour 越界
        mk_quote(ny_hour=24)
    with pytest.raises(ValueError):          # weekday 越界
        mk_quote(weekday=7)
    with pytest.raises(ValueError):          # 层词表外
        mk_quote(layer="grandparent")
    with pytest.raises(TypeError):           # trade_key 须是 TradeKey
        mk_quote(trade_key=("SYNTH",))


def test_decide_timepoint_fail_closed():
    q1 = mk_quote()
    q2 = mk_quote(trade_key=mk_key(timepoint_utc="2026-12-01T14:00:00Z"))
    with pytest.raises(ValueError):          # 跨时点的候选
        decide_timepoint([q1, q2], tie_order=TIE)
    with pytest.raises(ValueError):          # 动作不在冻结序
        decide_timepoint([q1], tie_order=("A1", "A2"))
    with pytest.raises(ValueError):          # 冻结序有重复
        decide_timepoint([q1], tie_order=("A1", "A1", "A2", "A3", "A4"))
    with pytest.raises(ValueError):          # 空冻结序
        decide_timepoint([], tie_order=())
    with pytest.raises(ValueError):          # 显式时点与候选不符
        decide_timepoint([q1], tie_order=TIE,
                         timepoint_utc="2026-12-01T14:00:00Z")
    with pytest.raises(TypeError):           # 非 ActionQuote
        decide_timepoint(["nope"], tie_order=TIE)
    with pytest.raises(TypeError):           # holding 须为 bool
        decide_timepoint([q1], tie_order=TIE, holding=1)
    with pytest.raises(TypeError):           # warmup 须为 bool
        decide_timepoint([q1], tie_order=TIE, warmup=1)
    with pytest.raises(TypeError):           # feature_unavailable 须为 bool
        decide_timepoint([q1], tie_order=TIE, feature_unavailable=1)
    q_feat = mk_quote(trade_key=mk_key(entry_policy_hash="p-feat"),
                      lower_net=None, c_j=None, cost_source=None,
                      cost_unit=None, candidate_reason="A0_feature_unavailable")
    with pytest.raises(ValueError):          # 特征故障须显式声明（裁决①）
        decide_timepoint([q_feat], tie_order=TIE)


def test_output_structures_frozen():
    tbl = decide_timepoint([mk_quote()], tie_order=TIE)
    with pytest.raises(dataclasses.FrozenInstanceError):
        tbl.final_reason = "A0_ev_below"
    with pytest.raises(dataclasses.FrozenInstanceError):
        q = mk_quote()
        q.lower_net = 99.0
    assert tbl.timepoint_utc == T0
    assert tbl.ny_hour is None and tbl.weekday is None


def test_timepoint_metadata_carried_from_quotes():
    qs = [mk_quote(ny_hour=9, weekday=1),
          mk_quote(trade_key=mk_key(entry_policy_hash="p2"), situation="S2",
                   ny_hour=9, weekday=1)]
    tbl = decide_timepoint(qs, tie_order=TIE)
    assert tbl.ny_hour == 9 and tbl.weekday == 1
    with pytest.raises(ValueError):          # 元数据不一致
        decide_timepoint([mk_quote(ny_hour=9),
                          mk_quote(trade_key=mk_key(entry_policy_hash="p2"),
                                   ny_hour=10)], tie_order=TIE)
