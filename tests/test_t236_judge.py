"""T236-d 判定与计量定点小样例测试（codex 2026-12-02 裁决 D128；Q3/Q4/Q6/Q7/Q8）。

红测先行：本文件先在父提交（无 scripts/research/t236/judge.py）上确认导入红，
存档 docs/reviews/probes/2026-12-03-t236d-parent-red.txt 后实现转绿。
全部输入为手写合成值或 b 的确定性夹具；只排定点小样例，不跑矩阵。

验收条目 -> 用例映射：
- CP 区间与 K21 判定（Q8-1）：test_cp_interval_hand_example_k1_n2_eps_quarter、
  test_cp_boundary_all_pass_all_fail_zero_denominator_and_exact_rational_eps、
  test_cp_exact_gate_comparisons、test_k21_verdicts_point_boundaries
- U2-fix 六量逐位对账与 1 ulp 反例（Q4/Q8-2）：
  test_u2_fix_reconciliation_matches_ruling_bits_three_days、
  test_u2_fix_ulp_counterexample_is_rejected、
  test_u2_fix_decisions_a0_via_real_decide_entry
- U2-rand 分箱与报告（Q8-3）：test_u2_rand_binning_right_closed_edges、
  test_u2_rand_report_hand_example_bins_totals_and_empty_na、
  test_u2_rand_measurements_small_run_wiring
- C_all（Q7 九格显式清单、逐重复全覆盖、精确 binary64 比较）：
  test_c_all_hand_two_reps_each_miss_a_different_cell
- F 与 K20（Q3）：test_f_counts_null_role_and_original_99_100_na、
  test_null_control_zero_open_and_false_open_increments_f_numerator
- U1/D1/D2（Q6）：test_u1_disclosure_invariants_warmup_single_column、
  test_d1_d2_hand_values_and_zero_open_na
- 成本倍数（Q6）：test_cost_multiple_recompute_and_multiplier1_identity
- K6 诊断只报不判（Q6）：test_k6_diagnostic_report_only_not_in_j
- 决策级正负控制（Q6 改写例）：test_control_l14_a0_and_l16_enter_below_gate、
  test_control_truth_swap_decisions_identical、
  test_e0_coverage_compares_against_net_truth
- K23（越界/真值进入/日冲突/非有限/哈希金丝雀/缺格/重复格/重复 rep）：
  test_k23_duplicate_rep_invalid、test_k23_hash_and_canary_mismatch_invalid、
  test_k23_kernel_rejections_wrapped_with_location、
  test_truth_types_never_enter_estimate_or_decision_paths
- K22 汇总只对 V2-A（Q3）：test_k22_summary_v2a_only_and_e0_excluded
- 小样例全链路（装配 + 摘要）：test_condition_run_and_summary_small_wiring
"""
from __future__ import annotations

import inspect
import struct
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.research.t236 import adapter as ad
from scripts.research.t236 import generator as gen
from scripts.research.t236 import judge as jd

from mt5quant.prob.decision_v2 import ActionQuote, decide_timepoint, trade_key
from mt5quant.prob.d61_v2a import LayerCounts

TIE = ("A1", "A2", "A3", "A4")
_F = Fraction


def _f64(x: float) -> bytes:
    return struct.pack(">d", x)


def _bits_hex(x: float) -> str:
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


def _quote(cell, lower: float, *, side=1, multiplier=1.0):
    return ad.quote_from_lower(situation=cell[0], action=cell[1],
                               feature=cell[2], lower_gross=lower,
                               trade_key=_hand_key(cell, side=side),
                               side=side, cost_multiplier=multiplier)


def _decide_single(cell, lower: float, **kwargs):
    return decide_timepoint([_quote(cell, lower, **kwargs)], tie_order=TIE)


def _outcome(cond_key, role, rep, table, lowers):
    return jd.build_outcome(condition_key=cond_key, role=role, rep=rep,
                            table=table, lowers=lowers)


def _theta_uniform(value=_F(1, 5)) -> dict:
    return {cell: value for cell in jd.REQUIRED_QUERY_CELLS}


def _lowers_all(value: float) -> dict:
    return {cell: value for cell in jd.REQUIRED_QUERY_CELLS}


# ---------------------------------------------------------------- CP 与 K21

def test_cp_interval_hand_example_k1_n2_eps_quarter():
    lo, hi = jd.clopper_pearson(1, 2, eps_tail=_F(1, 4))
    # 手算：lower 解 1−(1−p)² = 1/4 → p = 1−√3/2；upper 解同式 → √3/2。
    # 区间端点是精确分数，与 60 位十进制参照（精确转分数）比较。
    with localcontext() as ctx:
        ctx.prec = 60
        ref_hi = Fraction(Decimal(3).sqrt() / 2)
    ref_lo = _F(1) - ref_hi
    assert abs(lo - ref_lo) <= _F(1, 10 ** 40)
    assert abs(hi - ref_hi) <= _F(1, 10 ** 40)
    # 端点代回精确二项尾应回到 ε（精确分数比较，解算宽度内）。
    assert abs(jd.binomial_tail_ge(1, 2, lo) - _F(1, 4)) <= _F(1, 10 ** 30)
    assert abs(jd.binomial_tail_le(1, 2, hi) - _F(1, 4)) <= _F(1, 10 ** 30)


def test_cp_boundary_all_pass_all_fail_zero_denominator_and_exact_rational_eps():
    eps = _F(19, 20) ** 100
    lo, hi = jd.clopper_pearson(100, 100, eps_tail=eps)
    assert abs(lo - _F(19, 20)) <= _F(1, 10 ** 30)  # 100/100 覆盖下端恰 .95
    assert hi == 1                                  # 全成上端 = 1
    lo0, hi0 = jd.clopper_pearson(0, 100, eps_tail=eps)
    assert lo0 == 0                                 # 全败下端 = 0
    assert abs(hi0 - _F(1, 20)) <= _F(1, 10 ** 30)  # 0/100 误开上端恰 .05
    lo4, hi4 = jd.clopper_pearson(4, 4, eps_tail=_F(1, 4))
    assert hi4 == 1 and 0 < lo4 < 1
    with pytest.raises(ValueError):
        jd.clopper_pearson(0, 0, eps_tail=_F(1, 4))    # 零分母
    with pytest.raises(ValueError):
        jd.clopper_pearson(3, 2, eps_tail=_F(1, 4))
    with pytest.raises(TypeError):
        jd.clopper_pearson(1, 2, eps_tail=0)     # ε 只收精确分数（类型门）
    with pytest.raises(ValueError):
        jd.clopper_pearson(1, 2, eps_tail=_F(0))  # 区间 (0,1) 之外拒
    with pytest.raises(TypeError):
        jd.clopper_pearson(True, 2, eps_tail=_F(1, 4))


def test_cp_exact_gate_comparisons():
    eps = _F(19, 20) ** 100
    # 覆盖：L_C ≥ p0 ⟺ P(X ≥ k | p0) ≤ ε（精确二项尾，整数/分数算术）
    assert jd.cp_lower_at_least(100, 100, eps, _F(19, 20)) is True
    assert jd.cp_lower_at_least(99, 100, eps, _F(19, 20)) is False
    # 误开：U_F ≤ p0 ⟺ P(X ≤ k | p0) ≤ ε
    assert jd.cp_upper_at_most(0, 100, eps, _F(1, 20)) is True
    assert jd.cp_upper_at_most(1, 100, eps, _F(1, 20)) is False


def test_k21_verdicts_point_boundaries():
    # 覆盖：PASS 当 L_C ≥ .95；RED 当点估计 < .80；恰 .80 WARN。
    assert jd.k21_coverage_verdict(100, 100, eps_tail=_F(1, 160)) == "PASS"
    assert jd.k21_coverage_verdict(80, 100, eps_tail=_F(1, 160)) == "WARN"
    assert jd.k21_coverage_verdict(79, 100, eps_tail=_F(1, 160)) == "RED"
    # 误开：PASS 当 U_F ≤ .05；RED 当点估计 > .10；恰 .10 WARN。
    assert jd.k21_f_verdict(0, 100, eps_tail=_F(1, 100)) == "PASS"
    assert jd.k21_f_verdict(10, 100, eps_tail=_F(1, 100)) == "WARN"
    assert jd.k21_f_verdict(11, 100, eps_tail=_F(1, 100)) == "RED"


# ---------------------------------------------------------------- U2-fix

# 裁决 Q4 三行表的位串（8 字节大端 hex；独立抄入测试，不取自实现常量）。
_RULING = {
    200: {"mean_w": "3fe053f7ced91688", "center": "3fe053f7ced91688",
          "radius": "3fe909c3ddae3057", "guard": "bfd16b981daa339e",
          "lower": "bfd16b981daa339e", "layer": "cell"},
    400: {"mean_w": "3fe05c28f5c28f5d", "center": "3fe05c28f5c28f5d",
          "radius": "3fe1b4636c25ec97", "guard": "bfa583a76635d3a7",
          "lower": "bfa583a76635d3a7", "layer": "cell"},
    800: {"mean_w": "3fe05c28f5c28f5d", "center": "3fe05c28f5c28f5d",
          "radius": "3fd909c3ddae3057", "guard": "3fbeba38375bb98b",
          "lower": "3fbeba38375bb98b", "layer": "cell"},
}
_RULING_QUOTAS = {200: (43, 42, 8, 7, 50, 50), 400: (85, 85, 15, 15, 100, 100),
                  800: (170, 170, 30, 30, 200, 200)}


def test_u2_fix_reconciliation_matches_ruling_bits_three_days():
    records = jd.u2_fix_reconciliation()
    assert [r["d"] for r in records] == [200, 400, 800]
    for rec in records:
        d = rec["d"]
        assert rec["quotas_reference"] == _RULING_QUOTAS[d]
        assert rec["quotas_generator"] == _RULING_QUOTAS[d]
        assert rec["quotas_sample"] == _RULING_QUOTAS[d]
        for name in ("mean_w", "center", "radius", "guard", "lower"):
            assert rec["kernel_bits"][name] == _RULING[d][name], (d, name)
            assert rec["reference_bits"][name] == _RULING[d][name], (d, name)
        assert rec["kernel_layer"] == _RULING[d]["layer"]
        assert rec["reference_layer"] == _RULING[d]["layer"]
        assert rec["target_days"] == d and rec["visible_days"] == d
        assert rec["match"] is True


def test_u2_fix_ulp_counterexample_is_rejected():
    records = jd.u2_fix_reconciliation()
    rec = {r["d"]: r for r in records}[400]
    # 回代已导出的 radius：下界变 -0x1.583a76635d3a8p-5，恰差 1 ulp。
    lower_off = jd.u2_fix_reference_lower_from_exported_radius(rec)
    assert _bits_hex(lower_off) == "bfa583a76635d3a8"
    assert lower_off != float.fromhex("-0x1.583a76635d3a7p-5")
    expected = dict(rec["kernel_bits"])
    expected["lower"] = "bfa583a76635d3a8"
    with pytest.raises(jd.K23Invalid) as exc:
        jd.compare_six_bits(rec["kernel_bits"], expected, d=400)
    assert "lower" in str(exc.value)


def test_u2_fix_decisions_a0_via_real_decide_entry():
    for rec in jd.u2_fix_reconciliation():
        assert rec["decision_reason"] == "A0_ev_below"   # 下界 < 3c=.15 → A0
        assert rec["decision"] == "A0"


# ---------------------------------------------------------------- U2-rand

def test_u2_rand_binning_right_closed_edges():
    assert [jd.u2_rand_bin(d) for d in (179, 180, 181, 190, 191)] == [0, 0, 1, 1, 2]
    adjacency = {179: 0, 180: 0, 181: 1, 190: 1, 191: 2, 200: 2, 201: 3,
                 210: 3, 211: 4, 220: 4, 221: 5, 760: 5, 761: 6, 780: 6,
                 781: 7, 800: 7, 801: 8, 820: 8, 821: 9, 840: 9, 841: 10}
    for d, expected_bin in adjacency.items():
        assert jd.u2_rand_bin(d) == expected_bin, d
    with pytest.raises(ValueError):
        jd.u2_rand_bin(-1)


def test_u2_rand_report_hand_example_bins_totals_and_empty_na():
    reps = [jd.U2RandRep(rep=0, d=179, open=True, truth_gate=True),
            jd.U2RandRep(rep=1, d=180, open=False, truth_gate=False),
            jd.U2RandRep(rep=2, d=181, open=True, truth_gate=True),
            jd.U2RandRep(rep=3, d=190, open=False, truth_gate=False),
            jd.U2RandRep(rep=4, d=191, open=True, truth_gate=False)]
    report = jd.u2_rand_report(
        {400: reps, 1600: [jd.U2RandRep(0, 100, False, False)]})
    n400 = report[400]
    assert n400["reps"] == 5 and n400["opens"] == 3
    assert n400["open_rate"] == _F(3, 5)
    assert n400["d_min"] == 179 and n400["d_max"] == 191
    assert n400["d_mean"] == 184.2
    assert n400["truth_gate_opens"] == 2 and n400["truth_gate_rate"] == _F(2, 5)
    bins = n400["bins"]
    assert len(bins) == 11
    assert [(b["denominator"], b["opens"]) for b in bins[:3]] == \
        [(2, 1), (2, 1), (1, 1)]
    assert all(b["denominator"] == 0 for b in bins[3:])
    # 空箱 0/0、NA；非空零开放报 0/n 与区间
    assert bins[3]["cp95"] is None
    assert bins[0]["cp95"] is not None
    zero_open = report[1600]["bins"][0]
    assert (zero_open["denominator"], zero_open["opens"]) == (1, 0)
    assert zero_open["cp95"] is not None
    # 各箱分母与开放数分别加回该 N 总数
    for key in (400, 1600):
        rep = report[key]
        assert sum(b["denominator"] for b in rep["bins"]) == rep["reps"]
        assert sum(b["opens"] for b in rep["bins"]) == rep["opens"]
    # 汇总开率 CP95 用每尾 .025
    lo, hi = jd.clopper_pearson(3, 5, eps_tail=_F(1, 40))
    assert n400["cp95"] == (lo, hi)


def test_u2_rand_measurements_small_run_wiring():
    cond = gen.make_condition(block="u2_rand", role="original", n_days=400,
                              b=0.5)
    meas = jd.u2_rand_measurements(cond, (0, 1, 2))
    assert len(meas) == 3
    ds = [m.d for m in meas]
    report = jd.u2_rand_report({400: meas})
    n400 = report[400]
    assert n400["reps"] == 3
    assert n400["d_min"] == min(ds) and n400["d_max"] == max(ds)
    assert n400["opens"] == sum(1 for m in meas if m.open)
    # hom 条件真值恒 .51125 ≥ 3c=.15：开放重复必真值达门
    assert n400["truth_gate_opens"] == n400["opens"]
    assert sum(b["denominator"] for b in n400["bins"]) == 3


# ---------------------------------------------------------------- C_all

def test_c_all_hand_two_reps_each_miss_a_different_cell():
    thetas = _theta_uniform(_F(1, 5))
    c1, c2 = ("S1", "A1", "f0"), ("S2", "A2", "na")

    def lowers_with(miss_cell, miss_value):
        lowers = {cell: -2.0 for cell in jd.REQUIRED_QUERY_CELLS}
        lowers[miss_cell] = miss_value
        return lowers

    i0 = jd.coverage_indicator(lowers_with(c1, 0.3), thetas)
    i1 = jd.coverage_indicator(lowers_with(c2, 0.3), thetas)
    i2 = jd.coverage_indicator(lowers_with(c1, -2.0), thetas)
    c = jd.c_all_count([i0, i1, i2, i2])
    assert (c.k, c.n) == (2, 4)                     # 各漏一格 → 各自 0，合计 2/4
    # 精确 binary64 比较：L=0.2（float 0.2000000000000000111e0）> θ=1/5 → 不覆盖
    assert jd.coverage_indicator(lowers_with(c1, 0.2), thetas) is False
    # 低一 ulp 的 0.2（0.19999999999999998）< 1/5 → 覆盖
    assert jd.coverage_indicator(lowers_with(c1, 0.19999999999999998),
                                 thetas) is True
    # 缺格 / 多格 / 重复格 → INVALID
    with pytest.raises(jd.K23Invalid):
        jd.coverage_indicator(
            {cell: -2.0 for cell in list(jd.REQUIRED_QUERY_CELLS)[:-1]}, thetas)
    extra_cell_lowers = lowers_with(c1, -2.0)
    extra_cell_lowers[("X", "Y", "z")] = 0.0
    with pytest.raises(jd.K23Invalid):
        jd.coverage_indicator(extra_cell_lowers, thetas)
    with pytest.raises(jd.K23Invalid):
        jd.check_coverage_cells(list(jd.REQUIRED_QUERY_CELLS) + [c1])


# ---------------------------------------------------------------- F 与控制

def _hand_flags_tables():
    t_open = _decide_single(("S1", "A1", "f0"), 1.00)
    t_closed = _decide_single(("S1", "A1", "f0"), 0.14)
    # 反向同时过门 → A0_opposite_conflict（双向过门但最终 A0，分子加零）
    t_conf = decide_timepoint([_quote(("S1", "A1", "f0"), 1.0),
                               _quote(("S1", "A2", "f0"), 1.0, side=-1)],
                              tie_order=TIE)
    assert t_open.final_decision.startswith("enter_")
    assert t_closed.final_reason == "A0_ev_below"
    assert t_conf.final_reason == "A0_opposite_conflict"
    return t_open, t_closed, t_conf


def test_f_counts_null_role_and_original_99_100_na():
    t_open, t_closed, t_conf = _hand_flags_tables()
    pairs = [(t_open, True), (t_closed, True), (t_conf, True)]
    f = jd.f_result(pairs, role="null")
    assert (f.num, f.den, f.na) == (1, 3, False)      # 冲突 A0 不入分子
    # original 的合法 NA：null 重复数 < 100 记 NA，恰 100 开始判
    f99 = jd.f_result([(t_open, True)] * 99, role="original")
    assert f99.na is True and f99.den == 99
    f100 = jd.f_result([(t_open, True)] * 100, role="original")
    assert f100.na is False and (f100.num, f100.den) == (100, 100)
    # null 角色须核全部重复属 null
    with pytest.raises(jd.K23Invalid):
        jd.f_result([(t_open, True), (t_closed, False)], role="null")


def test_null_control_zero_open_and_false_open_increments_f_numerator():
    # 确定性 null 控制：null 世界（θ=c=.05）零开放；同一 null 真值旗标下
    # 构造一次误开 → F 分子加一（F 按真值定分母、按最终决定计分子）。
    t_zero = _decide_single(("S1", "A1", "f0"), 0.04)
    t_open = _decide_single(("S1", "A1", "f0"), 0.20)
    assert t_zero.final_reason == "A0_ev_below"
    assert t_open.final_decision.startswith("enter_")
    f0 = jd.f_result([(t_zero, True)], role="null")
    f1 = jd.f_result([(t_zero, True), (t_open, True)], role="null")
    assert (f0.num, f0.den) == (0, 1)
    assert (f1.num, f1.den) == (1, 2)


def test_control_l14_a0_and_l16_enter_below_gate():
    cell = ("S1", "A1", "f0")
    theta = _F(1, 10)                      # θ=.10，c=.05 → 3c=.15
    costs = {cell: 0.05}
    t14 = _decide_single(cell, 0.14)
    t16 = _decide_single(cell, 0.16)
    assert t14.final_decision == "A0" and t14.final_reason == "A0_ev_below"
    assert t16.final_reason == "enter_A1"
    o14 = _outcome("syn", "original", 0, t14, _lowers_all(0.0))
    o16 = _outcome("syn", "original", 1, t16, {cell: 0.16})
    u1 = jd.u1_disclosure([o14, o16], theta_for_cell=lambda o, c: theta,
                          cost_for_cell=lambda c: costs[c])
    assert u1["opens"] == 1 and u1["open_below_gate"] == 1   # 开放未达门
    assert u1["open_and_truth_gate"] == 0
    # L=.16 世界非 null（θ=.10 > c=.05）：不入 F 分母
    f = jd.f_result([(t16, False)], role="original")
    assert f.den == 0 and f.na is True


def test_control_truth_swap_decisions_identical():
    # 固定报价只换计量真值：决定与原因码逐项相同（决策路径不接收真值）。
    tables = [_decide_single(("S1", "A1", "f0"), 0.16),
              _decide_single(("S1", "A2", "f0"), 0.02)]
    sig = [jd.decision_signature(t) for t in tables]
    theta_a = _theta_uniform(_F(1, 10))
    theta_b = _theta_uniform(_F(9, 10))
    outs = [_outcome("syn", "original", i, t, _lowers_all(0.16))
            for i, t in enumerate(tables)]
    u1a = jd.u1_disclosure(outs, theta_for_cell=lambda o, c: theta_a[c],
                           cost_for_cell=lambda c: 0.05)
    u1b = jd.u1_disclosure(outs, theta_for_cell=lambda o, c: theta_b[c],
                           cost_for_cell=lambda c: 0.05)
    assert [jd.decision_signature(t) for t in tables] == sig        # 决定不变
    assert u1a["open_and_truth_gate"] != u1b["open_and_truth_gate"]  # 计量变
    # 决策入口没有真值的落点：传 θ 即拒
    with pytest.raises(TypeError):
        decide_timepoint([_quote(("S1", "A1", "f0"), 0.16)], tie_order=TIE,
                         theta=theta_a)


# ---------------------------------------------------------------- U1/D1/D2

def _disclosure_outcomes():
    cell = ("S1", "A1", "f0")
    thetas = _theta_uniform(_F(1, 2))
    t_strong = _decide_single(cell, 1.00)       # 开放；θ=.5 ≥ 3c=.15 达门
    t_cov = _decide_single(cell, 0.30)          # 开放且 L=.30 ≤ θ=.5（D1 计）
    t_below = _decide_single(cell, 0.14)        # A0_ev_below
    t_conf = decide_timepoint([_quote(cell, 1.0),
                               _quote(("S1", "A2", "f0"), 1.0, side=-1)],
                              tie_order=TIE)
    t_warm = decide_timepoint([], tie_order=TIE, warmup=True)
    t_feat = decide_timepoint(
        [ActionQuote(situation="S1", action="A1", side=1,
                     trade_key=_hand_key(cell),
                     candidate_reason="A0_feature_unavailable")],
        tie_order=TIE, feature_unavailable=True)
    outs = [
        _outcome("syn", "original", 0, t_strong, _lowers_all(1.0)),
        _outcome("syn", "original", 1, t_cov, _lowers_all(0.30)),
        _outcome("syn", "original", 2, t_below, _lowers_all(0.14)),
        _outcome("syn", "original", 3, t_conf, _lowers_all(1.0)),
        _outcome("syn", "original", 4, t_warm, _lowers_all(0.0)),
        _outcome("syn", "original", 5, t_feat, _lowers_all(0.0)),
    ]
    return outs, thetas


def test_u1_disclosure_invariants_warmup_single_column():
    outs, thetas = _disclosure_outcomes()
    u1 = jd.u1_disclosure(outs, theta_for_cell=lambda o, c: thetas[c],
                          cost_for_cell=lambda c: 0.05)
    assert u1["eligible"] == 5                       # 预热不入合格分母
    assert u1["warmup"] == 1                         # 预热单列
    assert u1["opens"] == 2                          # strong + cov
    assert u1["open_and_truth_gate"] == 2            # θ=.5 ≥ .15
    assert u1["open_below_gate"] == 0
    assert u1["open_and_truth_gate"] + u1["open_below_gate"] == u1["opens"]
    assert u1["abstain_counts"] == {"A0_ev_below": 1, "A0_opposite_conflict": 1,
                                    "A0_feature_unavailable": 1}
    assert sum(u1["reason_counts"].values()) == u1["eligible"]  # 和 = 合格分母
    assert u1["enter_counts"] == {"enter_A1": 2}
    assert u1["reason_counts"].get("A0_warmup", 0) == 0  # 预热不入 reason_counts
    # 开放未达门：换 θ=.10 < 3c=.15，开放重复全部落"未达门"
    outs2, _ = _disclosure_outcomes()
    thetas2 = _theta_uniform(_F(1, 10))
    u12 = jd.u1_disclosure(outs2, theta_for_cell=lambda o, c: thetas2[c],
                           cost_for_cell=lambda c: 0.05)
    assert u12["opens"] == 2 and u12["open_below_gate"] == 2
    assert u12["open_and_truth_gate"] == 0


def test_d1_d2_hand_values_and_zero_open_na():
    outs, thetas = _disclosure_outcomes()
    d1 = jd.d1_disclosure(outs, theta_for_cell=lambda o, c: thetas[c])
    assert (d1["num"], d1["den"], d1["na"]) == (1, 2, False)  # 仅 cov 覆盖
    d2 = jd.d2_disclosure(outs, theta_for_cell=lambda o, c: thetas[c],
                          cost_for_cell=lambda c: 0.05)
    assert (d2["num"], d2["den"], d2["na"]) == (2, 2, False)  # strong + cov 达门
    t_closed = _decide_single(("S1", "A1", "f0"), 0.14)
    empty = [_outcome("syn", "original", 0, t_closed, _lowers_all(0.14))]
    d1z = jd.d1_disclosure(empty, theta_for_cell=lambda o, c: thetas[c])
    d2z = jd.d2_disclosure(empty, theta_for_cell=lambda o, c: thetas[c],
                           cost_for_cell=lambda c: 0.05)
    assert d1z["na"] is True and d1z["den"] == 0     # 零开放 NA
    assert d2z["na"] is True and d2z["den"] == 0


# ---------------------------------------------------------------- 成本倍数

def test_cost_multiple_recompute_and_multiplier1_identity():
    lowers = {("S1", "A1", "f0"): 0.20, ("S1", "A2", "f0"): 0.05,
              ("S2", "A2", "f0"): 0.25}
    main = jd.cost_multiple_table(lowers, multiplier=1.0, tie_order=TIE)
    base = decide_timepoint([_quote(c, l) for c, l in lowers.items()],
                            tie_order=TIE)
    # 倍数 1 须复得主决定
    assert jd.decision_signature(main) == jd.decision_signature(base)
    assert main.final_reason == "enter_A1"           # .20 ≥ 3c=.15
    m15 = jd.cost_multiple_table(lowers, multiplier=1.5, tie_order=TIE)
    m20 = jd.cost_multiple_table(lowers, multiplier=2.0, tie_order=TIE)
    assert m15.final_reason == "A0_ev_below"         # 3c′=.225 > 全部 L
    assert m20.final_reason == "A0_ev_below"
    rep = jd.cost_multiple_report([dict(lowers) for _ in range(4)],
                                  multipliers=(1.0, 1.5, 2.0), tie_order=TIE)
    assert rep[1.0]["opens"] == 4 and rep[1.0]["reps"] == 4
    assert rep[1.5]["opens"] == 0 and rep[2.0]["opens"] == 0


# ---------------------------------------------------------------- K6 只报不判

def test_k6_diagnostic_report_only_not_in_j():
    lowers = {("S1", "A1", "f0"): 0.14}
    t = jd.k6_diagnostic_table(lowers, tie_order=TIE)
    assert t.final_reason == "enter_A1"              # 诊断毛门 L ≥ .10 开放
    rep = jd.k6_diagnostic_report([dict(lowers), dict(lowers)], tie_order=TIE)
    assert rep["opens"] == 2 and rep["reps"] == 2
    # 只报不判：K22 汇总不接收 k6 表
    params = list(inspect.signature(jd.k22_summary).parameters)
    assert "k6" not in params and "k6_tables" not in params


# ---------------------------------------------------------------- E0 覆盖

def test_e0_coverage_compares_against_net_truth():
    cell = ("S1", "A1", "f0")
    theta_gross = {cell: _F(3, 20)}            # 毛真值 .15，c=.05 → 净真值 .10
    # L_net = 0.12 ≤ 毛真值 .15 但 > 净真值 .10：E0 覆盖比较必须用净真值
    assert jd.e0_coverage_indicator({cell: 0.12}, theta_gross,
                                    {cell: 0.05}) is False
    assert jd.e0_coverage_indicator({cell: 0.05}, theta_gross,
                                    {cell: 0.05}) is True
    # 精确 binary64：float 0.1 的精确值 > 分数 1/10 → 不覆盖；低一 ulp 才覆盖
    assert jd.e0_coverage_indicator({cell: 0.1}, theta_gross,
                                    {cell: 0.05}) is False
    assert jd.e0_coverage_indicator({cell: 0.09999999999999999}, theta_gross,
                                    {cell: 0.05}) is True


# ---------------------------------------------------------------- K23

def test_k23_duplicate_rep_invalid():
    with pytest.raises(jd.K23Invalid) as exc:
        jd.check_reps_unique((0, 1, 1), condition_key="k")
    assert exc.value.rep == 1
    cond = gen.make_condition(block="u2_fix", role="original", n_days=200,
                              b=0.5)
    with pytest.raises(jd.K23Invalid) as exc2:
        jd.condition_run(cond, (0, 0))
    assert exc2.value.reason == "duplicate_rep"


def test_k23_hash_and_canary_mismatch_invalid():
    cond = gen.make_condition(block="u2_fix", role="original", n_days=200,
                              b=0.5)
    sample = gen.generate(cond, 0).sample
    with pytest.raises(jd.K23Invalid) as exc:
        jd.check_sample_canary(sample, expected_condition_key="other",
                               expected_rep=0)
    assert exc.value.reason == "hash_mismatch"
    with pytest.raises(jd.K23Invalid) as exc2:
        jd.check_sample_canary(sample, expected_condition_key=cond.key(),
                               expected_rep=7)
    assert exc2.value.reason == "canary_mismatch"


def test_k23_kernel_rejections_wrapped_with_location():
    def sample(rows):
        return gen.EstimatorSample(
            rows=tuple(rows),
            support=(("win", 0.0, 4.0), ("loss", -2.0, 0.0),
                     ("time", -1.0, 1.0)),
            condition_key="syn", rep=3)

    with pytest.raises(jd.K23Invalid) as e1:      # 非有限
        jd.estimate_for_metering(
            sample([gen.SampleRow(0, "S1", "A1", "f0", "win", float("nan"))]),
            query=("S1", "A1", "f0"))
    assert e1.value.rep == 3
    with pytest.raises(jd.K23Invalid) as e2:      # 越出支持契约
        jd.estimate_for_metering(
            sample([gen.SampleRow(0, "S1", "A1", "f0", "win", 5.0)]),
            query=("S1", "A1", "f0"))
    assert e2.value.reason == "kernel_rejected"
    with pytest.raises(jd.K23Invalid) as e3:      # 同日 ID 特征冲突
        jd.estimate_for_metering(
            sample([gen.SampleRow(0, "S1", "A1", "f0", "win", 1.0),
                    gen.SampleRow(0, "S1", "A1", "f1", "win", 1.0)]),
            query=("S1", "A1", "f0"))
    assert e3.value.reason == "kernel_rejected"


def test_truth_types_never_enter_estimate_or_decision_paths():
    cond = gen.make_condition(block="u2_fix", role="original", n_days=200,
                              b=0.5)
    bundle = gen.generate(cond, 0)
    with pytest.raises(jd.K23Invalid) as exc:
        jd.estimate_for_metering(bundle.truth, query=("S1", "A1", "f0"))
    assert exc.value.reason == "truth_type"
    with pytest.raises(TypeError):
        jd.cost_multiple_table(_lowers_all(0.3), multiplier=1.0, tie_order=TIE,
                               theta=_theta_uniform())


# ---------------------------------------------------------------- K22 与全链路

def test_k22_summary_v2a_only_and_e0_excluded():
    good = {"condition_key": "c1", "role": "null",
            "coverage": {"k": 100, "n": 100, "verdict": "PASS"},
            "f": {"num": 0, "den": 250, "na": False, "verdict": "PASS"},
            "controls_pass": True,
            "e0": {"coverage": {"k": 0, "n": 100},
                   "f": {"num": 99, "den": 250, "na": False}}}
    # E0 端点全红也不影响 K22（E0 不参与获准集合）
    assert jd.k22_summary([good])["pass"] is True
    warn_cov = dict(good, coverage={"k": 85, "n": 100, "verdict": "WARN"})
    out = jd.k22_summary([warn_cov])
    assert out["pass"] is False and out["failures"]
    red_f = dict(good, f={"num": 30, "den": 250, "na": False, "verdict": "RED"})
    assert jd.k22_summary([red_f])["pass"] is False
    na_null = dict(good, f={"num": 0, "den": 0, "na": True, "verdict": None})
    assert jd.k22_summary([na_null])["pass"] is False   # null 角色 NA 不放行
    na_original = dict(good, role="original",
                       f={"num": 0, "den": 99, "na": True, "verdict": None})
    res = jd.k22_summary([na_original])                 # original NA 列出并说明分母
    assert res["pass"] is True and res["original_na"] == [("c1", 99)]
    no_controls = dict(good, controls_pass=False)
    assert jd.k22_summary([no_controls])["pass"] is False


def test_condition_run_and_summary_small_wiring():
    cond = gen.make_condition(block="G", role="original", n_days=6, b=0.5,
                              h_level="hom")
    run = jd.condition_run(cond, (0, 1))
    assert len(run.outcomes) == 2 and len(run.e0_outcomes) == 2
    assert set(run.truths.keys()) == {0, 1}
    for out in run.outcomes:
        assert set(out.lowers) == set(jd.REQUIRED_QUERY_CELLS)   # 九格齐全
    summary = jd.condition_summary(run, eps_tail=_F(1, 200))
    assert summary["condition_key"] == cond.key()
    assert summary["coverage"]["n"] == 2
    assert summary["f"]["na"] is True                  # original，无 null 重复
    assert summary["role"] == "original"
    assert "e0" in summary and "k6_opens" in summary
    assert set(summary["cost_multiples"]) == {1.0, 1.5, 2.0}
    # 成本倍数分别报 F 与开放率；倍数 1 逐项复得主决定
    assert summary["cost_multiples"][1.0]["multiplier_1_identity"] is True
    assert summary["cost_multiples"][1.0]["f"]["na"] is True   # 原旗标、零 null
    assert summary["cost_multiples"][1.5]["f"]["den"] == 0
    # 手算核对 coverage k：逐重复九格 L_c ≤ θ_c（θ 取 b 的精确分数真值）
    k = 0
    for out in run.outcomes:
        truth = run.truths[out.rep]
        ok = all(_F(out.lowers[cell]) <= truth.cell((cell[0], cell[1]),
                                                    cell[2]).theta
                 for cell in jd.REQUIRED_QUERY_CELLS)
        k += int(ok)
    assert summary["coverage"]["k"] == k
