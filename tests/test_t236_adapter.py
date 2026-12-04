"""T236-d 决策适配器定点小样例测试（codex 2026-12-02 裁决 D128；Q1/Q2/Q6 落点）。

红测先行：本文件先在父提交（无 scripts/research/t236/adapter.py）上确认
导入红，存档 docs/reviews/probes/2026-12-03-t236d-parent-red.txt 后实现转绿。
全部输入为手写合成值；不读行情、不联网、不 import MetaTrader5。

验收条目 -> 用例映射（裁决 Q1/Q2/Q6；任务书交付物 (a)）：
- 估计入口（SampleRow/核形计划行 -> PlanRow -> estimate_v2a；不接收
  DrawBundle/TruthSet/is_null/θ）：
  test_rows_to_plan_rows_maps_fields_and_preserves_missing、
  test_estimate_paths_reject_truth_bundle_and_theta、
  test_book_finalize_rows_estimate_end_to_end
- 报价入口（lower_net = lower − c_j 只扣一次、K7 冻结成本、记录列、
  selected_trade_key + 代表行唯一找回查询格与成本）：
  test_frozen_cost_vector_k7_k8、test_v2a_quote_single_deduction_and_records、
  test_recover_selection_distinguishes_situations_same_enter_reason、
  test_quote_from_lower_cost_multiplier
- E0 可调用复刻（逐行按所属局面动作扣 c_j、现行 Wald 行权拟合与
  decision.ev_lower；能抓出 重复扣费/拿净界比毛真值/用 V2-A 毛界减成本
  冒充 Wald 三种错误——第三种错误的两条对照在本用例，净界比毛真值在
  tests/test_t236_judge.py::test_e0_coverage_compares_against_net_truth）：
  test_e0_net_rows_deduct_own_pair_cost_once、
  test_e0_quote_hand_value_catches_double_deduction_and_v2a_impersonation
- K6 .10 毛门的单独标记诊断报价（真实 s=L−c_j 保留、临时门参数
  g=(.10−c_j)/2、三档在 .10 及上下相邻 binary64 的门值、异成本别名与
  新增反向开放键导致 A0、g≥0）：
  test_k6_diagnostic_quote_gate_edges_and_marking、
  test_k6_diagnostic_alias_with_mixed_costs_closes_whole_key、
  test_k6_diagnostic_reverse_side_new_open_key_gives_a0

第二轮（codex 2026-12-03 合并裁决 Q1；自拒签记录 `74c3991` 接续）：
- B1 E0 复刻产品 Wald（正常入口固定 100/100；常量分别对照
  `LevelDecisionV1`、`LevelDecisionV2` 与 `gate.EXPECTED_ACCEPTANCE_CONSTANTS`；
  3/50/99/100 行夹具与冻结产品拟合、查表、`ev_lower`、共用决策入口独立对拍）：
  test_e0_fit_constants_match_product_wald_v1_v2_and_gate、
  test_e0_replica_matches_frozen_product_wald[3/50/99/100]
- 动作层两列来源（计划 2 日、可见 1 日；两局面合计 10 行、5 个计划日、
  5 个可见日；D129 Q5 第 4 项）：
  test_action_layer_merges_situations_by_day_and_quote_day_columns
- N16 K6 三档成本在 `.10R` 及上下相邻 binary64 的门值：
  test_k6_three_cost_tiers_at_gate_and_adjacent_binary64
"""
from __future__ import annotations

import inspect
import math
import struct
import sys
from fractions import Fraction
from pathlib import Path

import pandas as pd
import pytest

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.research.t236 import adapter as ad
from scripts.research.t236 import generator as gen
from scripts.research.t236 import sparse as sp

from mt5quant.prob.decision import ev_lower
from mt5quant.prob.decision_v2 import ActionQuote, decide_timepoint, trade_key
from mt5quant.prob.d61_v2a import LayerCounts, PlanRow, V2AResult
from mt5quant.prob.tables import ProbTable
from mt5quant.research import gate as research_gate
from mt5quant.strategies.library.prob.level_decision import LevelDecisionV1
from mt5quant.strategies.library.prob.level_decision_v2 import LevelDecisionV2

TIE = ("A1", "A2", "A3", "A4")


def _f64(x: float) -> bytes:
    return struct.pack(">d", x)


def _bits(x: float) -> str:
    return _f64(x).hex()


def _hand_key(cell, side: int = 1):
    s, a, f = cell
    return trade_key(
        symbol="T236SYN", card_version="t236-d-v1",
        timepoint_utc="2026-01-01T00:00:00Z", side=side,
        entry_kind="market_next_open", entry_rule_hash=f"cell:{s}:{a}:{f}",
        entry_policy_hash="ep:t236-d", atr_ref_bar_time="2026-01-01T00:00:00Z",
        sl_rule=1.0, tp_rule=2.0, horizon_bars=24,
        expiry_rule="signal_flat_at_k", cancel_rule="none",
        gap_rule="skip_gap_open", reentry_rule="after_signal_change")


def _hand_counts(days: int) -> LayerCounts:
    return LayerCounts(row_count=days, planned_days=days, visible_days=days,
                       outcome_counts=(0, 0, 0), missing_count=0)


def _hand_result(lower: float, *, guard=0.20, radius=0.30, layer="cell",
                 days=400) -> V2AResult:
    counts = _hand_counts(days)
    return V2AResult(lower=lower, guard=guard, radius=radius, mean_w=0.5,
                     center=0.5, selected_layer=layer, target_days=days,
                     cell=counts, parent=counts, action=counts,
                     p=(None, None, None), r=(None, None, None),
                     q=(None, None, None), v=(None, None, None))


def _hand_sample(rows) -> gen.EstimatorSample:
    return gen.EstimatorSample(
        rows=tuple(rows),
        support=(("win", 0.0, 4.0), ("loss", -2.0, 0.0), ("time", -1.0, 1.0)),
        condition_key="synthetic", rep=0)


# ---------------------------------------------------------------- 估计入口

def test_rows_to_plan_rows_maps_fields_and_preserves_missing():
    rows = [
        gen.SampleRow(0, "S1", "A1", "f0", "win", 2.0),
        gen.SampleRow(0, "S1", "A1", "f0", "win", 2.0),      # 同日多行合法
        gen.SampleRow(1, "S2", "A1", "f1", None, None),      # 建池父格行
        gen.SampleRow(2, "S1", "A1", "na", None, None),      # (None, None) 缺失
    ]
    plan = ad.rows_to_plan_rows(rows)
    assert len(plan) == 4
    assert all(isinstance(p, PlanRow) for p in plan)
    assert (plan[0].day_id, plan[0].situation, plan[0].action,
            plan[0].feature, plan[0].outcome, plan[0].gross_r) == \
        (0, "S1", "A1", "f0", "win", 2.0)
    assert plan[1].day_id == 0                                  # 全局日 ID 保留
    assert (plan[2].situation, plan[2].action) == ("S2", "A1")  # 建池行保留
    assert plan[3].outcome is None and plan[3].gross_r is None  # 缺失行保留
    # 核形字典（PlanBook.finalize() 的形状）同样逐字段构造
    book_rows = [{"day_id": 7, "situation": "S1", "action": "A2",
                  "feature": "f0", "outcome": "time", "gross_r": 0.5}]
    plan2 = ad.rows_to_plan_rows(book_rows)
    assert (plan2[0].day_id, plan2[0].situation, plan2[0].action,
            plan2[0].feature, plan2[0].outcome, plan2[0].gross_r) == \
        (7, "S1", "A2", "f0", "time", 0.5)


def test_estimate_paths_reject_truth_bundle_and_theta():
    cond = gen.make_condition(block="u2_fix", role="original", n_days=200,
                              b=0.5)
    bundle = gen.generate(cond, 0)
    with pytest.raises(TypeError):
        ad.rows_to_plan_rows(bundle)                 # DrawBundle 整体拒收
    with pytest.raises(TypeError):
        ad.rows_to_plan_rows(bundle.truth)           # TruthSet 拒收
    with pytest.raises(TypeError):
        ad.estimate_sample(bundle, query=("S1", "A1", "f0"))   # 只收样本
    with pytest.raises(TypeError):
        ad.estimate_sample(bundle.sample, query=("S1", "A1", "f0"),
                           theta=Fraction(1, 2))     # 没有 θ 的落点
    with pytest.raises(TypeError):
        ad.estimate_cell(bundle, query=("S1", "A1", "f0"),
                         support={"win": (0, 4), "loss": (-2, 0),
                                  "time": (-1, 1)})


def test_book_finalize_rows_estimate_end_to_end():
    book = sp.PlanBook()
    r0 = book.register("2026-01-01T13:00:00Z", situation="S1", action="A1",
                       feature="f0")
    book.register("2026-01-02T13:00:00Z", situation="S1", action="A1",
                  feature="f0")
    book.settle(r0, "win", 1.0)                       # 第二日留缺失标记
    res = ad.estimate_cell(ad.rows_to_plan_rows(book.finalize()),
                           query=("S1", "A1", "f0"), support=sp.DEFAULT_SUPPORT)
    # 手算：可见日 1（win 1.0）、缺失日计 a=−2 → mean_w = (1−2)/2 = −0.5；
    # cell/parent 各 1 可见日 < 100 → 回退 action 层；中心 = (1+100·1)/(1+100)；
    # 下界 = max(−2, center − |center − mean_w| − h) = −2（h ≈ 8.9 ≫ 3）。
    assert res.selected_layer == "action"
    assert res.target_days == 2 and res.cell.visible_days == 1
    assert res.mean_w == -0.5
    assert _f64(res.lower) == _f64(-2.0) and _f64(res.guard) == _f64(-2.0)
    assert res.radius is not None and res.radius > 0.0


# ---------------------------------------------------------------- 报价入口

def test_frozen_cost_vector_k7_k8():
    assert ad.FROZEN_COSTS_R == {("S1", "A1"): 0.05, ("S1", "A2"): 0.02,
                                 ("S2", "A2"): 0.10, ("S2", "A1"): 0.05}
    for pair, cost_f in gen.PAIR_COSTS.items():
        assert ad.frozen_cost(*pair) == float(cost_f)   # 独立冻结向量的浮点照录
    assert ad.COST_UNIT == "R"


def test_v2a_quote_single_deduction_and_records():
    res = _hand_result(lower=0.14)
    q = ad.v2a_quote(res, situation="S1", action="A1", feature="f0",
                     trade_key=_hand_key(("S1", "A1", "f0")))
    assert isinstance(q, ActionQuote) and q.candidate_reason is None
    assert q.c_j == 0.05 and q.cost_unit == "R"
    assert _f64(q.lower_net) == _f64(0.14 - 0.05)          # 只扣一次
    assert q.lower_net != 0.14 - 2 * 0.05                  # 重复扣费立即可辨
    # 记录列：原毛下界、guard、radius、实际层、目标格日数、可追溯成本来源
    assert q.lower == 0.14 and q.guard == 0.20 and q.radius == 0.30
    assert q.layer == "cell" and q.n_obs == 400
    assert "S1" in q.cost_source and "A1" in q.cost_source \
        and "f0" in q.cost_source
    assert q.side == 1


def test_recover_selection_distinguishes_situations_same_enter_reason():
    # 两个局面的 A2 都过门：择优选代表下界最高者；最终原因码两世界同为
    # enter_A2，计量端必须能由 selected_trade_key + 代表行找回是哪个局面。
    world = {}
    for sit, cost, lower in (("S1", 0.02, 0.30), ("S2", 0.10, 0.50)):
        res = _hand_result(lower=lower)
        world[sit] = ad.v2a_quote(res, situation=sit, action="A2",
                                  feature="f0",
                                  trade_key=_hand_key((sit, "A2", "f0")))
    t1 = decide_timepoint([world["S1"], world["S2"]], tie_order=TIE)
    assert t1.final_reason == "enter_A2"
    sel1 = ad.recover_selection(t1)
    assert (sel1.situation, sel1.action, sel1.feature) == ("S2", "A2", "f0")
    assert sel1.c_j == 0.10 and sel1.lower_gross == 0.50
    # 同一批局面换成 S1 更高：决定与原因码逐项相同，找回的格必须不同。
    world2 = {}
    for sit, cost, lower in (("S1", 0.02, 0.50), ("S2", 0.10, 0.30)):
        res = _hand_result(lower=lower)
        world2[sit] = ad.v2a_quote(res, situation=sit, action="A2",
                                   feature="f0",
                                   trade_key=_hand_key((sit, "A2", "f0")))
    t2 = decide_timepoint([world2["S1"], world2["S2"]], tie_order=TIE)
    assert (t2.final_decision, t2.final_reason) == (t1.final_decision,
                                                    t1.final_reason)
    sel2 = ad.recover_selection(t2)
    assert (sel2.situation, sel2.action, sel2.feature) == ("S1", "A2", "f0")
    assert sel2.c_j == 0.02 and sel2.lower_gross == 0.50
    # A0 时点没有选择：返回 None；enter 但找回失败必须 fail-closed。
    t3 = decide_timepoint([world2["S1"]], tie_order=TIE)   # s=0.48 过门 → enter
    assert ad.recover_selection(t3) is not None
    t4 = decide_timepoint([], tie_order=TIE, timepoint_utc="2026-01-01T00:00:00Z")
    assert t4.final_decision == "A0" and ad.recover_selection(t4) is None


def test_quote_from_lower_cost_multiplier():
    k = _hand_key(("S1", "A1", "f0"))
    q1 = ad.quote_from_lower(situation="S1", action="A1", feature="f0",
                             lower_gross=0.20, trade_key=k)
    assert q1.c_j == 0.05 and _f64(q1.lower_net) == _f64(0.20 - 0.05)
    t1 = decide_timepoint([q1], tie_order=TIE)
    assert t1.final_reason == "enter_A1"            # L=0.20 ≥ 3c=0.15
    q15 = ad.quote_from_lower(situation="S1", action="A1", feature="f0",
                              lower_gross=0.20, trade_key=k,
                              cost_multiplier=1.5)
    assert q15.c_j == 1.5 * 0.05 and _f64(q15.lower_net) == _f64(0.20 - 1.5 * 0.05)
    assert decide_timepoint([q15], tie_order=TIE).final_reason == "A0_ev_below"
    q2 = ad.quote_from_lower(situation="S1", action="A1", feature="f0",
                             lower_gross=0.20, trade_key=k, cost_multiplier=2.0)
    assert q2.c_j == 0.10
    assert decide_timepoint([q2], tie_order=TIE).final_reason == "A0_ev_below"


# ---------------------------------------------------------------- E0 复刻

def test_e0_net_rows_deduct_own_pair_cost_once():
    rows = [
        gen.SampleRow(0, "S1", "A1", "f0", "win", 2.0),
        gen.SampleRow(1, "S1", "A2", "f0", "win", 2.0),
        gen.SampleRow(2, "S1", "A1", "f0", "loss", -1.0),
        gen.SampleRow(3, "S1", "A1", "f0", None, None),   # 缺失行不进 E0
    ]
    net = ad.e0_net_rows(rows)
    assert len(net) == 3
    # E0 净行仍是估计器行类型：净 r 存在样本行的 r 槽位（gross_r 字段）
    by_pair = {(r.situation, r.action, r.outcome): r.gross_r for r in net}
    assert _f64(by_pair[("S1", "A1", "win")]) == _f64(2.0 - 0.05)  # 各扣各的成本
    assert _f64(by_pair[("S1", "A1", "loss")]) == _f64(-1.0 - 0.05)
    assert _f64(by_pair[("S1", "A2", "win")]) == _f64(2.0 - 0.02)
    assert all(isinstance(r, gen.SampleRow) for r in net)     # 仍是估计器行


def test_e0_quote_hand_value_catches_double_deduction_and_v2a_impersonation():
    rows = [gen.SampleRow(i, "S1", "A1", "f0", "win", 1.0) for i in range(3)]
    rows.append(gen.SampleRow(3, "S1", "A1", "f0", "loss", 0.0))
    net_rows = ad.e0_net_rows(rows)                    # 净 r：0.95×3、−0.05×1
    table = ad.e0_fit(net_rows)
    q = ad.e0_quote(table, situation="S1", action="A1", feature="f0",
                    trade_key=_hand_key(("S1", "A1", "f0")))
    est = table.lookup("S1", "A1", {"feature": "f0"})
    # 手算（现行 Wald：单格单动作收缩为恒等）：p=(.75,.25,0)、
    # se = sqrt(.75·.25/4)、ev = (.75−se)·.95 + (.25+se)·(−.05)。
    se = math.sqrt(0.75 * 0.25 / 4)
    assert est.p_win == 0.75 and est.p_loss == 0.25 and est.p_time == 0.0
    assert est.se_win == se and est.se_loss == se
    expected = (0.75 - se) * 0.95 + (0.25 + se) * (-0.05) + 0.0 * 0.0
    assert q.lower_net == pytest.approx(expected, abs=1e-12)
    # 错误一（重复扣费）：净 r 变 0.90/−0.10 的手算值显著不同，必须被辨出。
    double = (0.75 - se) * 0.90 + (0.25 + se) * (-0.10)
    assert abs(q.lower_net - double) > 1e-3
    # 错误三（用 V2-A 毛界减成本冒充 Wald）：同一批行的 V2-A 毛下界截在
    # a=−2，减成本后与 Wald 净界相去甚远。
    res = ad.estimate_sample(_hand_sample(rows), query=("S1", "A1", "f0"))
    imposter = res.lower - 0.05
    assert imposter == -2.05
    assert abs(q.lower_net - imposter) > 1.0
    assert q.c_j == 0.05 and q.cost_unit == "R"        # 报价不再扣费，门用 2c_j
    assert q.prob_version == "wald-v1" and q.n_obs == 4


# ------------------------------------------------- K6 .10 毛门诊断报价

def _k6_quote(lower: float, sit="S1", act="A1", feat="f0", side=1):
    res = _hand_result(lower=lower)
    return ad.v2a_quote(res, situation=sit, action=act, feature=feat,
                        trade_key=_hand_key((sit, act, feat), side=side),
                        side=side)


def test_k6_diagnostic_quote_gate_edges_and_marking():
    base = _k6_quote(0.14)
    assert decide_timepoint([base], tie_order=TIE).final_reason == "A0_ev_below"
    diag = ad.k6_diagnostic_quote(base)
    assert _f64(diag.lower_net) == _f64(base.lower_net)   # 真实 s=L−c_j 保留
    assert diag.c_j == (0.10 - 0.05) / 2                  # 临时门参数 g
    assert base.c_j == 0.05                               # 原始行成本不变
    assert "k6" in diag.cost_source                       # 单独标记
    assert ad.K6_DIAG_MARKER in diag.cost_source
    assert decide_timepoint([diag], tie_order=TIE).final_reason == "enter_A1"
    # 三档 g ≥ 0（冻结 K7 成本）
    for sit_act in (("S1", "A1"), ("S1", "A2"), ("S2", "A2")):
        g = (0.10 - ad.frozen_cost(*sit_act)) / 2
        assert g >= 0.0
    # L = .10 与上下相邻 binary64 的门值（S1:A1，g=.025）：恰 .10 开、
    # 低一 ulp 关、高一 ulp 开。
    at = ad.k6_diagnostic_quote(_k6_quote(0.1))
    below = ad.k6_diagnostic_quote(_k6_quote(math.nextafter(0.1, -math.inf)))
    above = ad.k6_diagnostic_quote(_k6_quote(math.nextafter(0.1, math.inf)))
    reasons = [decide_timepoint([d], tie_order=TIE).final_reason
               for d in (below, at, above)]
    assert reasons == ["A0_ev_below", "enter_A1", "enter_A1"]
    # S2:A2（c=.10 → g=0）：门 s ≥ 0 ⟺ L ≥ .10，同样三值三态。
    at2 = ad.k6_diagnostic_quote(_k6_quote(0.1, sit="S2", act="A2"))
    below2 = ad.k6_diagnostic_quote(
        _k6_quote(math.nextafter(0.1, -math.inf), sit="S2", act="A2"))
    assert decide_timepoint([at2], tie_order=TIE).final_reason == "enter_A2"
    assert decide_timepoint([below2], tie_order=TIE).final_reason == "A0_ev_below"
    assert at2.c_j == 0.0
    # 非冻结成本可能给出负 g：fail-closed 拒绝。
    pricey = ad.quote_from_lower(situation="S1", action="A1", feature="f0",
                                 lower_gross=0.5,
                                 trade_key=_hand_key(("S1", "A1", "f0")),
                                 c_j=0.5)
    with pytest.raises(ValueError):
        ad.k6_diagnostic_quote(pricey)


def test_k6_diagnostic_alias_with_mixed_costs_closes_whole_key():
    # 异成本别名（同一 trade_key）：诊断门逐别名核——一个别名 L < .10 关整键，
    # 尽管另一别名 L ≥ .10；共享函数判 s_j ≥ 2g_j 对每个别名成立才开放。
    passing = ad.k6_diagnostic_quote(_k6_quote(0.14))
    failing = ad.k6_diagnostic_quote(
        ad.quote_from_lower(situation="S1", action="A1", feature="f1",
                            lower_gross=0.09,
                            trade_key=_hand_key(("S1", "A1", "f0")),
                            c_j=0.05))
    assert failing.trade_key == passing.trade_key         # 同键别名
    assert failing.c_j >= 0.0
    assert decide_timepoint([passing, failing],
                            tie_order=TIE).final_reason == "A0_ev_below"
    only_pass = decide_timepoint([passing], tie_order=TIE)
    assert only_pass.final_reason == "enter_A1"           # 对照：单别名开放


def test_k6_diagnostic_reverse_side_new_open_key_gives_a0():
    # 新增反向开放键：诊断门下正反两向同时过门 → A0（共享冲突判定不变）。
    long_open = ad.k6_diagnostic_quote(_k6_quote(0.14))
    short_open = ad.k6_diagnostic_quote(
        ad.quote_from_lower(situation="S1", action="A2", feature="f0",
                            lower_gross=0.12,
                            trade_key=_hand_key(("S1", "A2", "f0"), side=-1),
                            side=-1, c_j=0.02))
    assert decide_timepoint([short_open], tie_order=TIE).final_reason == "enter_A2"
    t = decide_timepoint([long_open, short_open], tie_order=TIE)
    assert t.final_decision == "A0" and t.final_reason == "A0_opposite_conflict"
    assert t.opposite_conflict is True


# ------------------------------------------- 第二轮 B1：E0 复刻产品 Wald（100/100）

def _e0_fixture_rows(k: int):
    """B1 夹具：目标格 ``S1:A1/f0`` 有 k 行全胜（毛 1.0）；同一父格 ``S1:A1``
    的 ``f1`` 另有 300 行（100 胜 1.0、100 负 −1.0、100 平 0.0）。父格共
    k+300 行；行动作 A1 只有这一个局面，故动作基准由这 k+300 行构成。"""
    rows = [gen.SampleRow(i, "S1", "A1", "f0", "win", 1.0) for i in range(k)]
    others = ([("win", 1.0)] * 100 + [("loss", -1.0)] * 100
              + [("time", 0.0)] * 100)
    rows += [gen.SampleRow(1000 + i, "S1", "A1", "f1", outcome, gross)
             for i, (outcome, gross) in enumerate(others)]
    return rows


def _product_wald(rows):
    """独立对拍路径（不经适配器的 E0 函数）：逐原行扣 b 的冻结成本（精确
    分数转 binary64）→ 冻结产品拟合（`ProbTable.fit`，参数取 V1 类常量）→
    查表 → `decision.ev_lower`（z 取 V2 的 LB_Z）→ 手造报价 → 共用
    `decide_timepoint`。返回 (估计, 净界, 时点表)。"""
    labels = pd.DataFrame({
        "situation": [r.situation for r in rows],
        "action": [r.action for r in rows],
        "outcome": [r.outcome for r in rows],
        "net_r": [float(r.gross_r)
                  - float(gen.PAIR_COSTS[(r.situation, r.action)]) for r in rows],
        "feature": [r.feature for r in rows]})
    table = ProbTable.fit(labels, group_by=["feature"],
                          prior_strength=LevelDecisionV1.PRIOR_STRENGTH,
                          min_cell=LevelDecisionV1.MIN_CELL)
    est = table.lookup("S1", "A1", {"feature": "f0"})
    lower_net = ev_lower(est, z=LevelDecisionV2.LB_Z)
    quote = ActionQuote(situation="S1", action="A1", side=1,
                        trade_key=_hand_key(("S1", "A1", "f0")),
                        lower_net=lower_net,
                        c_j=float(gen.PAIR_COSTS[("S1", "A1")]),
                        cost_source="test:product-wald", cost_unit="R")
    return est, lower_net, decide_timepoint([quote], tie_order=TIE)


# 冻结产品路径的读数（独立转抄，不取自实现）：k → (n_obs, 净界位串, 决定, 原因, 是否有所选键)。
_E0_PRODUCT_READINGS = {
    3:   (303, "bfb825b3b6795cad", "A0", "A0_ev_below", False),
    50:  (350, "3fa5a2d303472456", "A0", "A0_ev_below", False),
    99:  (399, "3fc360da8eb67291", "enter_A1", "enter_A1", True),
    100: (100, "3fdfe9808afbac3c", "enter_A1", "enter_A1", True),
}


def test_e0_fit_constants_match_product_wald_v1_v2_and_gate():
    # 正常入口的冻结拟合参数 = 现行产品 Wald 的类常量 = T107 登记值。
    expected = research_gate.EXPECTED_ACCEPTANCE_CONSTANTS
    assert expected["min_cell"] == 100 and expected["prior_strength"] == 100
    assert ad.E0_MIN_CELL == LevelDecisionV1.MIN_CELL
    assert ad.E0_MIN_CELL == LevelDecisionV2.MIN_CELL
    assert ad.E0_MIN_CELL == expected["min_cell"]
    assert ad.E0_PRIOR_STRENGTH == LevelDecisionV1.PRIOR_STRENGTH
    assert ad.E0_PRIOR_STRENGTH == LevelDecisionV2.PRIOR_STRENGTH
    assert ad.E0_PRIOR_STRENGTH == expected["prior_strength"]
    # 正常入口（不传覆盖参数）确用这两个常量：缺省值在定义时绑定模块常量，
    # 拟合出的表记录同一组参数。
    params = inspect.signature(ad.e0_fit).parameters
    assert params["min_cell"].default == ad.E0_MIN_CELL
    assert params["prior_strength"].default == ad.E0_PRIOR_STRENGTH
    table = ad.e0_fit(ad.e0_net_rows(_e0_fixture_rows(3)))
    assert table.min_cell == ad.E0_MIN_CELL
    assert table.prior_strength == ad.E0_PRIOR_STRENGTH


@pytest.mark.parametrize("k", [3, 50, 99, 100])
def test_e0_replica_matches_frozen_product_wald(k):
    rows = _e0_fixture_rows(k)
    # 逐原行按所属局面、动作扣一次自己的成本（净 r 位等 gross − c_j）。
    net = ad.e0_net_rows(rows)
    assert len(net) == k + 300
    for raw, net_row in zip(rows, net):
        cost = float(gen.PAIR_COSTS[(raw.situation, raw.action)])
        assert _f64(net_row.gross_r) == _f64(float(raw.gross_r) - cost)
    # 适配器路径（正常入口）。
    table = ad.e0_fit(net)
    est = ad.e0_estimate(table, situation="S1", action="A1", feature="f0")
    quote = ad.e0_quote(table, situation="S1", action="A1", feature="f0",
                        trade_key=_hand_key(("S1", "A1", "f0")))
    decision = decide_timepoint([quote], tie_order=TIE)
    n_obs, lower_bits, final, reason, has_key = _E0_PRODUCT_READINGS[k]
    # 回退：<100 行的格取父级（n_obs 为父级行数 k+300）；恰 100 行取格层。
    assert (est.n, quote.n_obs) == (n_obs, n_obs)
    assert _bits(quote.lower_net) == lower_bits
    assert (decision.final_decision, decision.final_reason) == (final, reason)
    assert (decision.selected_trade_key is not None) is has_key
    if has_key:
        assert decision.selected_trade_key == quote.trade_key
    # 独立对拍：冻结产品拟合、查表、ev_lower 与共用决策入口逐项相同。
    p_est, p_lower, p_decision = _product_wald(rows)
    assert p_est.n == est.n == n_obs
    assert _bits(p_lower) == _bits(quote.lower_net) == lower_bits
    assert (p_decision.final_decision, p_decision.final_reason) == (final, reason)
    assert p_decision.selected_trade_key == decision.selected_trade_key
    # 报价保留该净界（不再扣费）：净界位等产品 ev_lower，成本另记在 c_j。
    assert quote.c_j == float(gen.PAIR_COSTS[("S1", "A1")])
    assert _bits(quote.lower_net) != _bits(p_lower - quote.c_j)


def test_e0_fifty_row_all_win_cell_flips_from_open_to_parent_abstain():
    """50 行全胜目标格：复刻若走格层会开门；产品参数下该格不足 100 行，
    取父级（350 行）后净界低于门 2c=.10 → A0_ev_below。"""
    rows = _e0_fixture_rows(50)
    table = ad.e0_fit(ad.e0_net_rows(rows))
    quote = ad.e0_quote(table, situation="S1", action="A1", feature="f0",
                        trade_key=_hand_key(("S1", "A1", "f0")))
    assert quote.n_obs == 350
    assert _bits(quote.lower_net) == "3fa5a2d303472456"
    decision = decide_timepoint([quote], tie_order=TIE)
    assert (decision.final_decision, decision.final_reason) == ("A0", "A0_ev_below")
    assert decision.selected_trade_key is None
    # 对照：同一批行若把最小格设为 1（原钉值），格层 50 行会开门——这正是
    # 原钉值与产品回退的差别（自由参数取值只作对照，不是签准口径）。
    cell_table = ad.e0_fit(ad.e0_net_rows(rows), min_cell=1)
    cell_quote = ad.e0_quote(cell_table, situation="S1", action="A1",
                             feature="f0",
                             trade_key=_hand_key(("S1", "A1", "f0")))
    assert cell_quote.n_obs == 50
    assert decide_timepoint([cell_quote], tie_order=TIE).final_reason == "enter_A1"


# ------------------------------- 动作层两列来源与跨局面按日合并（D129 Q5 第 4 项）

def _action_layer_sample(rows) -> gen.EstimatorSample:
    return gen.EstimatorSample(
        rows=tuple(rows),
        support=(("win", 0.0, 4.0), ("loss", -2.0, 0.0), ("time", -1.0, 1.0)),
        condition_key="synthetic-action-layer", rep=0)


def test_action_layer_merges_situations_by_day_and_quote_day_columns():
    # 动作层按动作和全局计划日聚合：同一动作在两个局面的同一日共用一个日权重。
    rows = [gen.SampleRow(d, "S1", "A1", "f0", "win", 1.0) for d in range(5)]
    rows += [gen.SampleRow(d, "S2", "A1", "f0", "win", 3.0) for d in range(5)]
    res = ad.estimate_sample(_action_layer_sample(rows), query=("S1", "A1", "f0"))
    # 独审判别例：两局面合计 10 行、5 个计划日、5 个可见日。
    assert res.action == LayerCounts(row_count=10, planned_days=5, visible_days=5,
                                     outcome_counts=(10, 0, 0), missing_count=0)
    assert res.selected_layer == "action"
    assert res.center == 2.0            # (1+3)/2：两局面合并后的日权均值
    assert res.mean_w == 1.0            # 查询格自身的日权均值
    # 一局面在其中一天缺一行（(None, None) 缺失行）、另一局面仍可见：
    # 仍为 10 行、5 个计划日、5 个可见日，缺失数为 1。
    rows_missing = [gen.SampleRow(d, "S1", "A1", "f0", "win", 1.0) for d in range(5)]
    rows_missing += [gen.SampleRow(d, "S2", "A1", "f0",
                                   None if d == 2 else "win",
                                   None if d == 2 else 3.0) for d in range(5)]
    res_missing = ad.estimate_sample(_action_layer_sample(rows_missing),
                                     query=("S1", "A1", "f0"))
    assert res_missing.action == LayerCounts(
        row_count=10, planned_days=5, visible_days=5,
        outcome_counts=(9, 0, 0), missing_count=1)
    # 反例对照：4 行分布在 2 日 → 2 个可见日（不是 4）。
    rows_4 = [gen.SampleRow(d, s, "A1", "f0", "win", 1.0)
              for d in (0, 1) for s in ("S1", "S2")]
    res_4 = ad.estimate_sample(_action_layer_sample(rows_4),
                               query=("S1", "A1", "f0"))
    assert res_4.action == LayerCounts(row_count=4, planned_days=2, visible_days=2,
                                       outcome_counts=(4, 0, 0), missing_count=0)
    # 计划 2 日、可见 1 日：钉住两列来源——ActionQuote.n_obs 在 V2-A 报价
    # 承载计划日数（核的 target_days），可见日数由关联的核结果取得。
    two_days = [gen.SampleRow(0, "S1", "A1", "f0", "win", 1.0),
                gen.SampleRow(1, "S1", "A1", "f0", None, None)]
    res_2 = ad.estimate_sample(_hand_sample(two_days), query=("S1", "A1", "f0"))
    quote = ad.v2a_quote(res_2, situation="S1", action="A1", feature="f0",
                         trade_key=_hand_key(("S1", "A1", "f0")))
    assert (res_2.target_days, res_2.cell.visible_days) == (2, 1)
    assert quote.n_obs == res_2.target_days == 2            # 计划日数
    assert res_2.cell.visible_days == 1                     # 可见日数（核结果）
    assert not hasattr(quote, "visible_days")               # 报价行无此字段
    assert quote.layer == res_2.selected_layer == "action"  # 实际回退层


# ------------------------------------------------- 第二轮 N16：K6 三档门边

def test_k6_three_cost_tiers_at_gate_and_adjacent_binary64():
    """冻结 K7 三档成本各验 L=.10R 及上下相邻 binary64：恰 .10 开、低一 ulp
    关、高一 ulp 开（诊断毛门 L ≥ .10R；正式口径固定 .10R）。"""
    gate_points = (("below", math.nextafter(0.1, -math.inf)), ("at", 0.1),
                   ("above", math.nextafter(0.1, math.inf)))
    for sit, act in (("S1", "A1"), ("S1", "A2"), ("S2", "A2")):
        reasons = {}
        for label, lower in gate_points:
            base = ad.quote_from_lower(
                situation=sit, action=act, feature="f0", lower_gross=lower,
                trade_key=_hand_key((sit, act, "f0")))
            diag = ad.k6_diagnostic_quote(base)
            reasons[label] = decide_timepoint([diag], tie_order=TIE).final_reason
        assert reasons == {"below": "A0_ev_below", "at": f"enter_{act}",
                           "above": f"enter_{act}"}, (sit, act)
        assert ad.K6_GROSS_GATE_R == 0.10
