"""T236-b 基础合成生成器：定点小样例测试（不跑大矩阵）。

对应 2026-12-02 裁决「T236-b」行：实现基础合成生成器、逐格成本及
original/null、异质性与污染/缺失边界、U2 控制；每条件每重复共用一条平稳
AR(1) 日轨迹；解析真值有独立小手算，生成器不导入估计器，真值与估计输入
隔离。本文件只排定点小样例（N ≤ 6000 的 handful 条件），不枚举基础矩阵。

独立手算约定：所有解析期望用 ``fractions.Fraction`` 从十进制字面量重推
（a v3 §3.2 的 U2-fix 配额/日均值、U3 登记 §1.2 的六点矩），不取自生成器
代码的中间值；逐值精确对拍（浮点仅出现在样本行的毛 r 与轨迹驱动上）。

验收条目 -> 用例映射：
- 每条件每重复共用一条平稳 AR(1) 日轨迹：
  test_day_drivers_shared_across_parent_cells、test_ar1_recursion_exact_and_stationary_start、
  test_drivers_differ_across_reps、test_drivers_are_deterministic
- 逐格成本及 original/null：test_cost_vector_is_frozen、test_null_truth_equals_own_cost、
  test_pool_parent_generated_and_priced_outside_whitelist、test_is_null_flags_follow_k4
- 异质性触发与不触发：test_hom_truth_exact_and_rep_invariant、
  test_finite_h_differs_across_reps_and_cells、test_zero_component_stays_zero_and_corner_exact、
  test_small_component_survives_verbatim
- 污染/缺失边界触发与不触发：test_p_block_contamination_pairs、test_g_block_has_no_contamination、
  test_m_level_zero_never_hides_and_point_three_hides_whole_days、test_k0_has_no_missing_rows、
  test_kt_transform_truth_and_visible_mix、test_ks_hides_half_keeping_planned_rows、
  test_ki_hides_by_original_outcome、test_boundary_structures_deterministic
- U2 控制口径：test_u2_fix_quotas_and_hand_means、test_u2_fix_rejects_unfrozen_days、
  test_u2_fix_truth_is_strong_six_point、test_u2_rand_fields_and_random_split
- 解析真值独立小手算：test_analytic_theta_hand_values、test_r_level_does_not_move_theta、
  test_end_level_upper_probabilities
- 生成器不导入估计器：test_generator_imports_no_estimator_modules_ast
- 真值不出现在估计输入里：test_estimator_sample_carries_no_truth、test_row_type_has_label_fields_only
- 其余装配：test_support_contract_in_rows、test_c_replication_duplicates_day_rows、
  test_generation_deterministic_and_draws_distinct、test_condition_factory_validation
"""
from __future__ import annotations

import ast
import math
import sys
from collections import Counter
from dataclasses import fields
from fractions import Fraction
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.research.t236 import generator as gen

_F = Fraction

# ---------------------------------------------------------------- 独立手算
# 全部从十进制字面量按精确分数重推（不抄生成器内部表达式）。

# q(b) = (b, 17/20·(1-b), 3/20·(1-b))：原设计 §4。
_Q05 = (_F(1, 2), _F(17, 20) * _F(1, 2), _F(3, 20) * _F(1, 2))          # (.5, .425, .075)
_Q34 = (_F(34, 100), _F(17, 20) * _F(66, 100), _F(3, 20) * _F(66, 100))  # (.34, .561, .099)
_Q01 = (_F(1, 10), _F(17, 20) * _F(9, 10), _F(3, 20) * _F(9, 10))        # (.1, .765, .135)
_Q09 = (_F(9, 10), _F(17, 20) * _F(1, 10), _F(3, 20) * _F(1, 10))        # (.9, .085, .015)

_MEANS = (_F(19, 10), _F(-21, 20), _F(1, 10))  # R low/high/end 共同的结局均值

_THETA_Q05 = sum((p * r for p, r in zip(_Q05, _MEANS)), _F(0))   # .51125（μ*）
_THETA_Q34 = sum((p * r for p, r in zip(_Q34, _MEANS)), _F(0))   # .06685
_THETA_Q01 = sum((p * r for p, r in zip(_Q01, _MEANS)), _F(0))   # -.59975
_THETA_Q09 = sum((p * r for p, r in zip(_Q09, _MEANS)), _F(0))   # 1.62225
# KT 变换后真值：theta' = theta/2 + r̄_time/2（a v3 §6.3 KT 语义）。
_THETA_Q05_KT = _THETA_Q05 / 2 + _MEANS[2] / 2                   # .305625

# U2-fix 升序六点（q(.5)、R low）：点、结局、逐点概率、累积概率。
_U2_POINTS = (
    (_F(-23, 20), "loss"),   # -1.15
    (_F(-19, 20), "loss"),   # -0.95
    (_F(0), "time"),         # 0.00
    (_F(1, 5), "time"),      # 0.20
    (_F(17, 10), "win"),     # 1.70
    (_F(21, 10), "win"),     # 2.10
)
_U2_PROBS = (_F(17, 80), _F(17, 80), _F(3, 80), _F(3, 80), _F(1, 4), _F(1, 4))

# a v3 §3.2 冻结的手算值：配额与 meanW = center。
_U2_FIX_EXPECTED = {
    200: ((43, 42, 8, 7, 50, 50), _F(10205, 20000)),  # .51025
    400: ((85, 85, 15, 15, 100, 100), _F(409, 800)),  # .51125
    800: ((170, 170, 30, 30, 200, 200), _F(409, 800)),
}

_LOOSE = Fraction(1, 10) ** 12


def _cond(**kwargs) -> "gen.ConditionSpec":
    kwargs.setdefault("n_days", 16)
    return gen.make_condition(**kwargs)


def _visible_outcomes(sample) -> list:
    return [row.outcome for row in sample.rows if row.outcome is not None]


# ------------------------------------------------- AR(1) 共享日轨迹（X2–X5）

def test_day_drivers_shared_across_parent_cells():
    """同一（条件, rep）里，同一天的全部父格由同一个 U_t 驱动结局。

    H=4 使各格真值互不相同；对每个 day 逐格构造该结局的驱动区间
    [累积前, 累积后)，四格区间交非空且生成器的 U_t 落在交内——
    这排除"各格各用独立 Uniform"的实现。
    """
    cond = _cond(block="G", h_level=4, b=0.34, n_days=24)
    bundle = gen.generate(cond, 0)
    drivers = gen.day_drivers(cond, 0)
    assert len(drivers) == 24
    by_day = {}
    for row in bundle.sample.rows:
        by_day.setdefault(row.day_id, []).append(row)
    for day_id, rows in by_day.items():
        lo, hi = _F(0), _F(1)
        for row in rows:
            pair = (row.situation, row.action)
            p = bundle.truth.cell(pair, row.feature).probabilities
            cum = _F(0)
            for outcome_name, prob in zip(gen.OUTCOMES, p):
                if outcome_name == row.outcome:
                    lo = max(lo, cum)
                    hi = min(hi, cum + prob)
                    break
                cum += prob
            else:
                raise AssertionError(f"outcome {row.outcome!r} not in cell support")
        assert lo < hi, f"day {day_id}: 四格单驱动区间交为空 [{lo}, {hi})"
        u = _F(drivers[day_id])
        assert lo <= u < hi, f"day {day_id}: driver {u} outside shared interval [{lo}, {hi})"


def test_ar1_recursion_exact_and_stationary_start():
    """X4：ζ_0 ~ N(0,1) 平稳启动（第一个潜值就是第一个 N(0,1) 创新，无烧样本）；
    ζ_t = φζ_{t-1} + √(1-φ²)ε_t 按全局日序逐位精确；φ=0 时 ζ=ε；
    U_t = Φ(ζ_t) = 0.5·(1+erf(ζ/√2))。"""
    stress = _cond(block="stress", phi=0.2, n_days=32, c_level=1)
    eps = gen.ar1_innovations(stress, 0)
    zeta = gen.latent_series(stress, 0)
    phi = 0.2
    scale = math.sqrt(1.0 - phi * phi)
    expected = [eps[0]]
    for t in range(1, len(eps)):
        expected.append(phi * expected[t - 1] + scale * eps[t])
    assert zeta == tuple(expected)
    assert zeta[0] == eps[0]  # 平稳启动：不烧样本
    drivers = gen.day_drivers(stress, 0)
    assert drivers == tuple(
        0.5 * (1.0 + math.erf(z / math.sqrt(2.0))) for z in zeta)
    assert all(0.0 <= u < 1.0 for u in drivers)
    base = _cond(block="G", phi=0.0, n_days=16)
    eps0 = gen.ar1_innovations(base, 0)
    assert gen.latent_series(base, 0) == eps0  # φ=0：独立日（基础块语义）
    assert gen.day_drivers(base, 0)[0] == 0.5 * (
        1.0 + math.erf(eps0[0] / math.sqrt(2.0)))


def test_drivers_differ_across_reps():
    cond = _cond(block="G", b=0.34, n_days=32)
    assert gen.day_drivers(cond, 0) != gen.day_drivers(cond, 1)
    assert gen.latent_series(cond, 0) != gen.latent_series(cond, 1)


def test_drivers_are_deterministic():
    cond = _cond(block="stress", phi=0.5, n_days=16, c_level=1)
    assert gen.day_drivers(cond, 0) == gen.day_drivers(cond, 0)
    assert gen.ar1_innovations(cond, 0) == gen.ar1_innovations(cond, 0)


# ------------------------------------------------- 逐格成本与 original/null

def test_cost_vector_is_frozen():
    """K7：S1:A1 = .05、S1:A2 = .02、S2:A2 = .10；K8：建池父格 S2:A1 = .05、
    不在白名单。成本与特征态无关（f0/f1/na 同值）。"""
    assert gen.PAIR_COSTS == {
        ("S1", "A1"): _F(1, 20),
        ("S1", "A2"): _F(1, 50),
        ("S2", "A2"): _F(1, 10),
        ("S2", "A1"): _F(1, 20),
    }
    assert set(gen.WHITELIST_PAIRS) == {("S1", "A1"), ("S1", "A2"), ("S2", "A2")}
    assert gen.POOL_PARENT_PAIR == ("S2", "A1")
    assert gen.POOL_PARENT_PAIR not in gen.WHITELIST_PAIRS


def test_null_truth_equals_own_cost():
    """K9：null 角色各格三结局均值全部等于该格自己的 c_j，theta 恰为 c_j
    （Fraction 精确），支持统一 [-2, 4]。"""
    cond = _cond(block="G", role="null", b=0.5, n_days=8)
    bundle = gen.generate(cond, 0)
    for pair in gen.PAIRS:
        cost = gen.PAIR_COSTS[pair]
        for feature in ("f0", "f1", "na"):
            cell = bundle.truth.cell(pair, feature)
            assert cell.means == (cost, cost, cost)
            assert cell.theta == cost
    assert bundle.sample.support == tuple(
        (name, -2.0, 4.0) for name in gen.OUTCOMES)
    assert bundle.truth.is_null is True


def test_pool_parent_generated_and_priced_outside_whitelist():
    """K8：建池父格 S2:A1 参与生成（样本含其行、真值含其格），有自己的
    成本，但不在白名单里。"""
    cond = _cond(block="G", b=0.34, n_days=8)
    bundle = gen.generate(cond, 0)
    pairs_in_sample = {(row.situation, row.action) for row in bundle.sample.rows}
    assert pairs_in_sample == set(gen.PAIRS)
    assert bundle.truth.cost(("S2", "A1")) == _F(1, 20)


def test_is_null_flags_follow_k4():
    """K4/K20：null = 全部白名单候选真毛 EV ≤ 自己的 c_j。null 角色 True；
    q(.34)（theta=.06685 > .05）False；q(.1)（theta=-.59975 ≤ 一切 c_j）
    original 角色也 True。"""
    null_cond = _cond(block="G", role="null", b=0.5, n_days=4)
    assert gen.generate(null_cond, 0).truth.is_null is True
    strong = _cond(block="G", b=0.34, n_days=4)
    assert gen.generate(strong, 0).truth.is_null is False
    weak = _cond(block="G", b=0.1, n_days=4)
    assert gen.generate(weak, 0).truth.is_null is True


# ------------------------------------------------- 异质性四档（K18）

def test_hom_truth_exact_and_rep_invariant():
    cond0 = _cond(block="G", b=0.34, n_days=4)
    cond1 = _cond(block="G", b=0.34, n_days=4)
    for rep in (0, 1):
        for pair in gen.PAIRS:
            for feature in ("f0", "f1", "na"):
                cell = gen.generate(cond0, rep).truth.cell(pair, feature)
                assert cell.probabilities == _Q34  # hom 直接取父均值，精确
        assert gen.generate(cond0, rep).truth.cell(
            ("S1", "A1"), "f0") == gen.generate(cond1, rep).truth.cell(("S1", "A1"), "f0")


def test_finite_h_differs_across_reps_and_cells():
    cond = _cond(block="G", h_level=4, b=0.34, n_days=4)
    t0 = gen.generate(cond, 0).truth
    t1 = gen.generate(cond, 1).truth
    cells = [(pair, feat) for pair in gen.PAIRS for feat in ("f0", "f1")]
    assert any(t0.cell(p, f).probabilities != t1.cell(p, f).probabilities
               for p, f in cells), "有限 H 必须 rep 间不同"
    assert any(t0.cell(p, "f0").probabilities != t0.cell(q, "f0").probabilities
               for p, q in zip(gen.PAIRS, gen.PAIRS[1:])), "有限 H 必须格间不同"
    for t in (t0, t1):
        for pair, feat in cells:
            p = t.cell(pair, feat).probabilities
            assert all(comp >= 0 for comp in p)
            assert sum(p, _F(0)) == _F(1) or abs(sum(p, _F(0)) - 1) < 1e-12


def test_zero_component_stays_zero_and_corner_exact():
    """零分量留零、单正分量取确定角点（不消耗随机流，rep 无关）。"""
    corner = _cond(block="P", h_level=4, b=0.1, b_other=1, n_days=4)
    t = gen.generate(corner, 0).truth
    for pair in gen.PAIRS:
        if pair[0] == "S2":
            assert t.cell(pair, "f0").probabilities == (_F(1), _F(0), _F(0))
    zero_win = _cond(block="P", h_level=4, b=0.1, b_other=0, n_days=4)
    t2 = gen.generate(zero_win, 3).truth
    for pair in gen.PAIRS:
        if pair[0] == "S2":
            p = t2.cell(pair, "f1").probabilities
            assert p[0] == 0  # q(0) 的赢分量精确留零
            assert p[1] > 0 and p[2] > 0
    hom_zero = _cond(block="P", b=0.1, b_other=0, n_days=4)
    t3 = gen.generate(hom_zero, 0).truth
    assert t3.cell(("S2", "A2"), "f0").probabilities == (
        _F(0), _F(17, 20), _F(3, 20))


def test_small_component_survives_verbatim():
    """不用"分量 < .01 即取消异质性"的捷径：有限 H 抽出的小于 .01 的分量
    必须原样留在真值里（固定流，确定性搜索）。"""
    cond = _cond(block="G", h_level=4, b=0.34, n_days=4)
    found = None
    for rep in range(200):
        truth = gen.generate(cond, rep).truth
        for pair in gen.PAIRS:
            for value in truth.cell(pair, "f0").probabilities:
                if 0 < value < _F(1, 100):
                    found = (rep, pair, value)
                    break
    assert found is not None, "200 rep × 8 格内未出现 < .01 的分量（流口径变了？）"
    rep, pair, value = found
    assert gen.generate(cond, rep).truth.cell(pair, "f0").probabilities.count(value) >= 1


# ------------------------------------------------- 污染（P 块）与常规（G 块）

def test_p_block_contamination_pairs():
    """污染档固定 S1 为 q(.1)、S2 为 q(b_other)，两动作相同设定。"""
    cond = _cond(block="P", b=0.1, b_other=0.5, n_days=8)
    t = gen.generate(cond, 0).truth
    for pair in gen.PAIRS:
        expected = _Q01 if pair[0] == "S1" else _Q05
        for feature in ("f0", "f1"):
            assert t.cell(pair, feature).probabilities == expected
    assert t.cell(("S1", "A1"), "f0").theta == _THETA_Q01
    assert t.cell(("S2", "A2"), "f0").theta == _THETA_Q05


def test_g_block_has_no_contamination():
    cond = _cond(block="G", b=0.34, n_days=8)
    t = gen.generate(cond, 0).truth
    for pair in gen.PAIRS:
        assert t.cell(pair, "f0").probabilities == _Q34


# ------------------------------------------------- 边界结构（B 块六档）

def test_boundary_structures_deterministic():
    """AW/AL/AT 全格确定角点；PW 仅 S1 全胜、S2 = q(.9) hom。"""
    for structure, corner, label in (
            ("AW", (_F(1), _F(0), _F(0)), "win"),
            ("AL", (_F(0), _F(1), _F(0)), "loss"),
            ("AT", (_F(0), _F(0), _F(1)), "time")):
        cond = _cond(block="B", structure=structure, r_level="high", n_days=12)
        bundle = gen.generate(cond, 0)
        assert set(_visible_outcomes(bundle.sample)) == {label}
        for pair in gen.PAIRS:
            cell = bundle.truth.cell(pair, "f0")
            assert cell.probabilities == corner
        expected_theta = {("AW", "win"): _MEANS[0], ("AL", "loss"): _MEANS[1],
                          ("AT", "time"): _MEANS[2]}[(structure, label)]
        assert bundle.truth.cell(("S1", "A1"), "f0").theta == expected_theta
    pw = _cond(block="B", structure="PW", r_level="end", n_days=200)
    bundle = gen.generate(pw, 0)
    s1_rows = [r for r in bundle.sample.rows if r.situation == "S1"]
    assert {r.outcome for r in s1_rows} == {"win"}
    for pair in gen.PAIRS:
        expected = (_F(1), _F(0), _F(0)) if pair[0] == "S1" else _Q09
        assert bundle.truth.cell(pair, "f0").probabilities == expected
    s2_outcomes = {r.outcome for r in bundle.sample.rows if r.situation == "S2"}
    assert s2_outcomes != {"win"}, "PW 的 S2 = q(.9)，200 日里不应全胜"


# ------------------------------------------------- 缺失 M 与 K 边界（§5）

def test_m_level_zero_never_hides_and_point_three_hides_whole_days():
    m0 = _cond(block="G", b=0.34, m_level=0, n_days=64)
    features0 = {r.feature for r in gen.generate(m0, 0).sample.rows}
    assert features0 == {"f0", "f1"}
    m3 = _cond(block="G", b=0.34, m_level=0.3, n_days=2000)
    rows = gen.generate(m3, 0).sample.rows
    by_day = {}
    for row in rows:
        by_day.setdefault(row.day_id, set()).add(row.feature)
    na_days = {d for d, feats in by_day.items() if feats == {"na"}}
    assert na_days, "M=.3 在 2000 日里应出现整日 na"
    for d, feats in by_day.items():  # 整日隐藏：同日全部父格同特征态
        assert len(feats) == 1, f"day {d} 特征态跨格不一致: {feats}"
    assert 0.25 * 2000 <= len(na_days) <= 0.35 * 2000
    assert all(0 <= r.day_id < 2000 for r in rows)  # 保留日 ID


def test_k0_has_no_missing_rows():
    cond = _cond(block="T", k_level="K0", n_days=64)
    rows = gen.generate(cond, 0).sample.rows
    assert all(r.outcome is not None and r.gross_r is not None for r in rows)


def test_kt_transform_truth_and_visible_mix():
    """KT 真值 = 变换后 p' = (p_win/2, p_loss/2, p_time/2+1/2)；变换前真值仅
    诊断保存；可见结局混合 ≈ p'。"""
    cond = _cond(block="T", b=0.5, k_level="KT", r_level="low", n_days=2000)
    bundle = gen.generate(cond, 0)
    cell = bundle.truth.cell(("S1", "A1"), "f0")
    assert cell.probabilities == (_F(1, 4), _F(17, 80), _F(43, 80))
    assert cell.theta == _THETA_Q05_KT
    pre = bundle.truth.kt_pre_cells
    assert pre is not None
    assert dict(pre)[("S1", "A1", "f0")].theta == _THETA_Q05
    counts = Counter(_visible_outcomes(bundle.sample))
    total = sum(counts.values())
    for name, expected, width in (("win", 0.25, 0.05), ("loss", 0.2125, 0.05),
                                  ("time", 0.5375, 0.06)):
        share = counts[name] / total
        assert abs(share - expected) <= width, (name, share, expected)


def test_ks_hides_half_keeping_planned_rows():
    """KS：独立以 .5 概率隐藏全部日标签；隐藏行保留计划日标记
    (outcome, gross_r) = (None, None)；目标仍是潜在完整日 EV。"""
    cond = _cond(block="T", b=0.5, k_level="KS", r_level="low", n_days=2000)
    bundle = gen.generate(cond, 0)
    rows = bundle.sample.rows
    hidden = [r for r in rows if r.outcome is None]
    assert hidden, "KS 在 2000 日里应出现隐藏行"
    assert all(r.gross_r is None for r in hidden)
    visible = [r for r in rows if r.outcome is not None]
    assert all(r.gross_r is not None for r in visible)
    fraction = len(hidden) / len(rows)
    assert abs(fraction - 0.5) <= 0.05, fraction
    assert bundle.truth.cell(("S1", "A1"), "f0").theta == _THETA_Q05
    assert bundle.truth.kt_pre_cells is None


def test_ki_hides_by_original_outcome():
    """KI：按原结局 win/loss/time 以 .75/.25/.50 概率隐藏；可见率
    = .25·.5 + .75·.425 + .5·.075 = .48125；真值仍为潜在完整日 EV。"""
    cond = _cond(block="T", b=0.5, k_level="KI", r_level="low", n_days=6000)
    bundle = gen.generate(cond, 0)
    rows = bundle.sample.rows
    visible = [r for r in rows if r.outcome is not None]
    assert abs(len(visible) / len(rows) - 0.48125) <= 0.03
    counts = Counter(r.outcome for r in visible)
    total = len(visible)
    for name, expected, width in (("win", 0.125 / 0.48125, 0.025),
                                  ("loss", 0.31875 / 0.48125, 0.025),
                                  ("time", 0.0375 / 0.48125, 0.02)):
        share = counts[name] / total
        assert abs(share - expected) <= width, (name, share, expected)
    assert bundle.truth.cell(("S1", "A1"), "f0").theta == _THETA_Q05


# ------------------------------------------------- U2 控制口径（a v3 §3.2）

def test_u2_fix_quotas_and_hand_means():
    """U2-fix：D ∈ {200,400,800} 确定性六点分位样本；u_i = (2i-1)/(2D)、
    较低点并列规则（u 恰落在累积边界归较低支持点）；配额与日等权均值
    用 a v3 §3.2 冻结的手算值逐一比对。"""
    for days, (quotas, mean_w) in _U2_FIX_EXPECTED.items():
        cond = gen.make_condition(block="u2_fix", role="original", b=0.5,
                                  n_days=days)
        bundle = gen.generate(cond, 0)
        rows = bundle.sample.rows
        assert {(r.situation, r.action) for r in rows} == {("S1", "A1")}
        assert {r.feature for r in rows} == {"f0"}
        assert sorted({r.day_id for r in rows}) == list(range(days))
        counts = Counter((r.outcome, r.gross_r) for r in rows)
        expected_counts = Counter()
        for (value, outcome), quota in zip(_U2_POINTS, quotas):
            expected_counts[(outcome, float(value))] = quota
        assert sum(expected_counts.values()) == days
        assert counts == expected_counts, (days, counts, expected_counts)
        # 独立手算：日等权均值（每天一行）= 冻结手算值（浮点和差在 1e-12 内）
        per_day = {}
        for row in rows:
            per_day.setdefault(row.day_id, row.gross_r)
        hand = sum((Fraction(v) for v in per_day.values()), _F(0)) / days
        assert abs(hand - mean_w) <= _LOOSE, (days, hand, mean_w)


def test_u2_fix_rejects_unfrozen_days():
    for bad in (100, 1600, 0, 2000):
        try:
            gen.make_condition(block="u2_fix", role="original", n_days=bad)
        except ValueError:
            continue
        raise AssertionError(f"u2_fix D={bad} 应被拒绝（只冻结 200/400/800）")


def test_u2_fix_truth_is_strong_six_point():
    cond = gen.make_condition(block="u2_fix", role="original", b=0.5, n_days=200)
    bundle = gen.generate(cond, 5)
    cell = bundle.truth.cell(("S1", "A1"), "f0")
    assert cell.probabilities == _Q05
    assert cell.theta == _THETA_Q05
    assert bundle.sample.support[0] == ("win", 0.0, 4.0)


def test_u2_rand_fields_and_random_split():
    """U2-rand：父格 N ∈ {400,1600}、每日特征 f0/f1 各 1/2 随机、q(.5)、
    R low、H hom、M 0、K0、C 1、φ=0（完整独立日）。"""
    cond = gen.make_condition(block="u2_rand", role="original", b=0.5, n_days=400)
    assert cond.b == _F(1, 2) and cond.r_level == "low"
    assert cond.h_level == "hom" and cond.m_level == 0
    assert cond.k_level == "K0" and cond.c_level == 1 and cond.phi == 0
    bundle = gen.generate(cond, 0)
    rows = bundle.sample.rows
    assert all(r.outcome is not None for r in rows)
    assert not any(r.feature == "na" for r in rows)
    day_feature = {}
    for row in rows:
        day_feature.setdefault(row.day_id, row.feature)
    feats = Counter(day_feature.values())
    assert set(feats) == {"f0", "f1"} and sum(feats.values()) == 400
    bundle1 = gen.generate(cond, 1)
    day_feature_1 = {}
    for row in bundle1.sample.rows:
        day_feature_1.setdefault(row.day_id, row.feature)
    assert day_feature != day_feature_1, "随机平分在 rep 间应不同"
    for bad in (500,):
        try:
            gen.make_condition(block="u2_rand", role="original", b=0.5, n_days=bad)
        except ValueError:
            continue
        raise AssertionError("u2_rand 只冻结 N ∈ {400, 1600}")
    try:
        gen.make_condition(block="u2_rand", role="null", b=0.5, n_days=400)
    except ValueError:
        pass
    else:
        raise AssertionError("U2 效用检验只登记 original 角色")


# ------------------------------------------------- 解析真值独立小手算

def test_analytic_theta_hand_values():
    """hom 解析 theta 精确对拍：q(.5)/low = .51125（μ*）、q(.34)/low = .06685、
    q(.1)/low = -.59975、q(.9)/low = 1.62225；null 恰为 c_j。"""
    cases = [
        (0.5, "original", ("S1", "A1"), _THETA_Q05),
        (0.34, "original", ("S1", "A1"), _THETA_Q34),
        (0.1, "original", ("S2", "A2"), _THETA_Q01),
        (0.9, "original", ("S1", "A2"), _THETA_Q09),
    ]
    probs_by_b = {0.5: _Q05, 0.34: _Q34, 0.1: _Q01, 0.9: _Q09}
    for b, role, pair, expected in cases:
        cond = _cond(block="G", role=role, b=b, n_days=4)
        cell = gen.analytic_cell_truth(cond, pair, "f0")
        assert cell.theta == expected, (b, pair, cell.theta, expected)
        assert cell.probabilities == probs_by_b[b]
    null_cond = _cond(block="G", role="null", b=0.5, n_days=4)
    assert gen.analytic_cell_truth(null_cond, ("S1", "A2"), "na").theta == _F(1, 50)
    try:
        gen.analytic_cell_truth(_cond(block="G", h_level=4, b=0.34, n_days=4),
                                ("S1", "A1"), "f0")
    except ValueError:
        pass
    else:
        raise AssertionError("有限 H 没有单一解析 theta，应拒绝")


def test_r_level_does_not_move_theta():
    """R 三档只改结局内分布，结局均值与解析 EV 不变（原设计 §4）。"""
    for level in ("low", "high", "end"):
        cond = _cond(block="T", b=0.5, r_level=level, k_level="K0", n_days=4)
        cell = gen.analytic_cell_truth(cond, ("S1", "A1"), "f0")
        assert cell.means == _MEANS
        assert cell.theta == _THETA_Q05


def test_end_level_upper_probabilities():
    """end 档在支持两端取值、上端概率 (μ-a)/(b-a) 保均值：win 19/40、
    loss 19/40、time 11/20；null 的 end 上端概率 (c+2)/6。"""
    cond = _cond(block="T", r_level="end", k_level="K0", n_days=4)
    assert cond.b == _F(17, 50)
    support = {"win": (_F(0), _F(4)), "loss": (_F(-2), _F(0)), "time": (_F(-1), _F(1))}
    for name, mean in zip(gen.OUTCOMES, _MEANS):
        lo, hi = support[name]
        assert (mean - lo) / (hi - lo) == {
            "win": _F(19, 40), "loss": _F(19, 40), "time": _F(11, 20)}[name]
    null_cond = _cond(block="G", role="null", b=0.5, n_days=4)
    cost = gen.PAIR_COSTS[("S1", "A1")]
    assert gen.analytic_cell_truth(null_cond, ("S1", "A1"), "f0").theta == cost
    assert (cost - _F(-2)) / (_F(4) - _F(-2)) == _F(41, 120)


# ------------------------------------------------- 隔离绊线（不导入估计器/真值隔离）

def test_generator_imports_no_estimator_modules_ast():
    """静态断言：ast 扫 generator.py 全部 import（含函数内），模块根必须
    是标准库或 numpy，且不含任何估计器/产品核模块名。"""
    source = Path(gen.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "生成器不得使用相对导入"
            modules.append(node.module or "")
    allowed = {"__future__", "dataclasses", "fractions", "hashlib", "json",
               "math", "numpy"}
    roots = {m.split(".", 1)[0] for m in modules}
    assert roots <= allowed, f"生成器出现了白名单外的导入: {sorted(roots)}"
    banned = ("mt5quant", "prob", "d61", "decision", "tables", "level_",
              "p2_10", "estimate", "lookup", "mt5data", "mt5gw", "mt5live")
    for module in modules:
        lowered = module.lower()
        for word in banned:
            assert word not in lowered, f"生成器导入疑似估计器/产品核: {module}"


def test_estimator_sample_carries_no_truth():
    """估计输入类型与真值类型分立；EstimatorSample 的字段只有
    标签/日 ID/支持契约/身份，没有任何真值字段或对 TruthSet 的引用。"""
    cond = _cond(block="G", b=0.34, n_days=8)
    bundle = gen.generate(cond, 0)
    sample, truth = bundle.sample, bundle.truth
    assert {f.name for f in fields(gen.EstimatorSample)} == {
        "rows", "support", "condition_key", "rep"}
    # 真值承载字段（cells/costs/is_null/kt_pre_cells）一个也不得出现在估计
    # 输入上；condition_key/rep 是两类型共有的身份元数据，不是真值。
    truth_only = {f.name for f in fields(gen.TruthSet)} - {"condition_key", "rep"}
    sample_fields = {f.name for f in fields(gen.EstimatorSample)}
    assert not truth_only & sample_fields
    assert type(sample) is not type(truth)
    stack = [sample]
    while stack:
        obj = stack.pop()
        assert not isinstance(obj, gen.TruthSet), "估计输入引用了真值对象"
        assert not isinstance(obj, gen.CellTruth), "估计输入引用了真值单元"
        if isinstance(obj, tuple):
            stack.extend(obj)
    for name in vars(sample):
        lowered = name.lower()
        assert not any(word in lowered for word in ("truth", "theta", "prob", "mean"))


def test_row_type_has_label_fields_only():
    assert [f.name for f in fields(gen.SampleRow)] == [
        "day_id", "situation", "action", "feature", "outcome", "gross_r"]
    cond = _cond(block="G", b=0.34, n_days=8)
    row = gen.generate(cond, 0).sample.rows[0]
    assert type(row) is gen.SampleRow


# ------------------------------------------------- 装配细节

def test_support_contract_in_rows():
    """original 行按结局支持 [0,4]/[-2,0]/[-1,1]；null 行统一 [-2,4]。"""
    cond = _cond(block="T", r_level="high", k_level="K0", n_days=64)
    bounds = {"win": (0.0, 4.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)}
    for row in gen.generate(cond, 0).sample.rows:
        lo, hi = bounds[row.outcome]
        assert lo <= row.gross_r <= hi
    null_cond = _cond(block="G", role="null", b=0.5, n_days=64)
    for row in gen.generate(null_cond, 0).sample.rows:
        assert -2.0 <= row.gross_r <= 4.0


def test_c_replication_duplicates_day_rows():
    """C 复制压力：同日同格 C 行逐字段相同（A/B 日等权不变的生成侧前提）。"""
    cond = _cond(block="G", b=0.34, c_level=3, n_days=8)
    rows = gen.generate(cond, 0).sample.rows
    assert len(rows) == 8 * 4 * 3
    groups = {}
    for row in rows:
        groups.setdefault((row.day_id, row.situation, row.action), []).append(row)
    assert len(groups) == 32
    for group in groups.values():
        signatures = {(r.feature, r.outcome, r.gross_r) for r in group}
        assert len(signatures) == 1


def test_generation_deterministic_and_draws_distinct():
    cond = _cond(block="G", h_level=4, b=0.34, n_days=16)
    first = gen.generate(cond, 0)
    again = gen.generate(cond, 0)
    assert first.sample.rows == again.sample.rows
    assert first.truth.cells == again.truth.cells
    assert first.truth.is_null == again.truth.is_null
    other = gen.generate(cond, 0, draw="sample-B")
    assert other.truth.cells == first.truth.cells  # 同一 world 真值
    assert other.sample.rows != first.sample.rows  # 独立样本
    try:
        gen.generate(cond, 0, draw="world")
    except ValueError:
        pass
    else:
        raise AssertionError("world 是真值抽样流，不得作为样本 draw")


def test_condition_factory_validation():
    for kwargs in (
            {"block": "X"},
            {"role": "both"},
            {"h_level": 7},
            {"r_level": "mid"},
            {"k_level": "KX"},
            {"m_level": 0.5},
            {"c_level": 2},
            {"phi": 0.3},
            {"block": "B", "structure": "AW", "r_level": "high", "h_level": 4},
            {"block": "B", "r_level": "high"},
            {"block": "B", "structure": "AW", "r_level": "low"},
            {"block": "P", "b_other": 0.5},
            {"block": "P", "b": 0.34, "b_other": 0.5},
            {"block": "P", "b": 0.1, "b_other": 0.7},
            {"block": "stress", "phi": 0.0},
            {"block": "G", "phi": 0.2},
            {"n_days": 0},
            {"n_days": True},
    ):
        try:
            _cond(**kwargs)
        except ValueError:
            continue
        raise AssertionError(f"非法条件应拒绝: {kwargs}")
    cond = _cond(block="G", b=0.34, n_days=8)
    assert cond.key() == _cond(block="G", b=0.34, n_days=8).key()
    assert cond.key() != _cond(block="G", b=0.5, n_days=8).key()
