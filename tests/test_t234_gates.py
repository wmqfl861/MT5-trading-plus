"""T234 纯合成预研：误报门、检出门与可用率记账的确定性用例（方案 v4 §4.1、§4.2、§4.7）。

- 两段误报门（可执行分支）：全数可检首段 500 次 0–16 通过 / 17–25 追加 /
  ≥26 FAIL_point；终局 1,000 次 ≤38 通过 / 39–50 FAIL_CP / ≥51 FAIL_point；
  部分可检按实际可检数求界（可检 400：0–12/13–20/≥21；可检 780：
  0–28/29–39/≥40）。
- 真误报恰为 5% 时两段最终通过率 = 6.34012615%。
- 正对照主分母固定 200：50% 门 113/200（CP95 下界 50.44%）、80% 报告线
  170/200（80.21%）；行 1 过检 WARN ≥56/200（55 次尾概率 .05545）。
- capacity_insufficient 仍进主分母；结构与容量原因可同时留痕、算不可用率
  取并集；必验档不可检 > 20% 至少 WARN、不得签 PASS（独立签出字段）。
- 必须行功效不足 → FAIL_power；D2 必验失败 → 条件与"覆盖全部所列结构"
  主张均不通过。
"""
import sys
from pathlib import Path

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import gates as t234gates  # noqa: E402


# ---------------------------------------------------------- CP 端点


def test_cp95_upper_frozen_values():
    assert abs(t234gates.cp95_upper(16, 500) - 0.04820) < 5e-5  # 4.820%
    assert t234gates.cp95_upper(16, 500) <= 0.05 < t234gates.cp95_upper(17, 500)
    assert abs(t234gates.cp95_upper(17, 500) - 0.05056) < 5e-5  # 5.056%
    assert t234gates.cp95_upper(38, 1000) <= 0.05 < t234gates.cp95_upper(39, 1000)
    assert abs(t234gates.cp95_upper(38, 1000) - 0.04951) < 5e-5
    assert abs(t234gates.cp95_upper(0, 500) - 0.00597) < 2e-5  # 0.597%
    assert abs(t234gates.cp95_upper(0, 1000) - 0.00299) < 1e-5  # 0.299%


def test_cp95_lower_frozen_values():
    assert t234gates.cp95_lower(113, 200) >= 0.50 > t234gates.cp95_lower(112, 200)
    assert abs(t234gates.cp95_lower(113, 200) - 0.5044) < 5e-4  # 50.44%
    assert abs(t234gates.cp95_lower(112, 200) - 0.4994) < 5e-4  # 49.94%
    assert t234gates.cp95_lower(170, 200) >= 0.80 > t234gates.cp95_lower(169, 200)
    assert abs(t234gates.cp95_lower(170, 200) - 0.8021) < 5e-4  # 80.21%
    assert abs(t234gates.cp95_lower(169, 200) - 0.7966) < 5e-4  # 79.66%


# ---------------------------------------------------------- 两段误报门


def test_stage1_boundaries_full_testable():
    assert t234gates.stage1_decision(0, 500) == "pass"
    assert t234gates.stage1_decision(16, 500) == "pass"
    assert t234gates.stage1_decision(17, 500) == "extend"
    assert t234gates.stage1_decision(25, 500) == "extend"
    assert t234gates.stage1_decision(26, 500) == "fail_point"


def test_stage1_boundaries_partial_testable_400():
    assert t234gates.stage1_decision(12, 400) == "pass"
    assert t234gates.stage1_decision(13, 400) == "extend"
    assert t234gates.stage1_decision(20, 400) == "extend"  # 20/400 = .05 恰在点门上
    assert t234gates.stage1_decision(21, 400) == "fail_point"


def test_final_boundaries_full_testable():
    assert t234gates.final_decision(38, 1000) == "pass"
    assert t234gates.final_decision(39, 1000) == "fail_cp"
    assert t234gates.final_decision(50, 1000) == "fail_cp"
    assert t234gates.final_decision(51, 1000) == "fail_point"


def test_final_boundaries_partial_testable_780():
    assert t234gates.final_decision(28, 780) == "pass"
    assert t234gates.final_decision(29, 780) == "fail_cp"
    assert t234gates.final_decision(39, 780) == "fail_cp"
    assert t234gates.final_decision(40, 780) == "fail_point"


def test_two_stage_pass_probability_at_true_alpha():
    """真误报恰为 5%：P(首段≤16) + Σ_{17≤k≤25} P(k)·P(合计≤38−k) = 6.34012615%。"""
    p = t234gates.two_stage_pass_prob_at_alpha(n1=500, n_total=1000, alpha=0.05)
    assert abs(p - 0.0634012615) < 1e-9


# ---------------------------------------------------------- 检出门与 WARN


def test_detect_must_gate_113_of_200():
    assert t234gates.detect_cp95_lower(113, 200) >= 0.50
    assert t234gates.detect_cp95_lower(112, 200) < 0.50
    assert t234gates.detect_must_pass(113, 200) is True
    assert t234gates.detect_must_pass(112, 200) is False


def test_detect_report_line_170_of_200():
    assert t234gates.detect_report80(170, 200) is True
    assert t234gates.detect_report80(169, 200) is False  # 80% 只报不判


def test_row1_overdetect_warn_at_56():
    assert t234gates.overdetect_warn(56) is True   # 尾概率 .03956
    assert t234gates.overdetect_warn(55) is False  # .05545
    assert abs(t234gates.overdetect_tail_prob(56) - 0.03956058) < 1e-7
    assert abs(t234gates.overdetect_tail_prob(55) - 0.05544879) < 1e-7


def test_fail_power_verdict_for_must_row():
    reps = t234gates.positive_outcome(detected=100, n_reps=200)
    assert reps["verdict"] == "FAIL_power"
    reps = t234gates.positive_outcome(detected=113, n_reps=200)
    assert reps["verdict"] != "FAIL_power"


def test_positive_outcome_role_not_gated_for_report_only():
    """S5（评审）：positive_outcome 区分 role——只报行不作门。"""
    rep = t234gates.positive_outcome(detected=20, n_reps=200, role="report_only")
    assert rep["verdict"] == "not_gated"  # 检出远低于 50% 也不产 FAIL_power
    rep = t234gates.positive_outcome(detected=113, n_reps=200, role="must")
    assert rep["verdict"] == "PASS"


# ---------------------------------------------------------- 分母与可用率


def _neg_rep(rejected, m_nz, untestable_struct=False, capacity=False):
    return {
        "rejected": rejected,
        "m_nz": m_nz,
        "not_testable_struct": untestable_struct,
        "capacity_insufficient": capacity,
    }


def test_family_level_struct_flag_takes_priority():
    """修2（审核①裁决第 2 项）：显式族级 not_testable_struct 优先于单条
    m_nz 现算——族的拒绝能力不能由单个 m_nz 判定。"""
    # 高 m_nz（单条口径可检）但族级预演判不可检 → 结构不可检
    reps = [{"rejected": False, "m_nz": 12, "not_testable_struct": True}
            for _ in range(10)]
    reps += [{"rejected": False, "m_nz": 12} for _ in range(490)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["n_untestable_struct"] == 10
    # 反向：低 m_nz 且族级显式可检 → 不计结构不可检
    reps2 = [{"rejected": False, "m_nz": 4, "not_testable_struct": False}
             for _ in range(500)]
    rep2 = t234gates.false_positive_report(reps2, m_min=5)
    assert rep2["n_untestable_struct"] == 0
    assert rep2["rate_testable"] is None or rep2["rate_testable"]["den"] == 500


def test_two_denominators_with_integer_counts():
    """误报同时报 拒绝/全部 与 拒绝/可检，各带整数分子分母和自己的 CP 端点。"""
    reps = [_neg_rep(True, 6), _neg_rep(True, 7), _neg_rep(False, 6),
            _neg_rep(False, 4, untestable_struct=True), _neg_rep(False, 3, untestable_struct=True)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    assert rep["rate_all"]["num"] == 2 and rep["rate_all"]["den"] == 5
    assert rep["rate_testable"]["num"] == 2 and rep["rate_testable"]["den"] == 3
    assert 0.0 <= rep["rate_all"]["lo"] <= rep["rate_all"]["hi"] <= 1.0
    assert 0.0 <= rep["rate_testable"]["lo"] <= rep["rate_testable"]["hi"] <= 1.0


def test_zero_testable_records_na():
    reps = [_neg_rep(False, 4, untestable_struct=True) for _ in range(10)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    assert rep["rate_testable"] is None  # 可检数为零写 NA
    assert rep["rate_all"]["den"] == 10


def test_capacity_insufficient_still_in_denominator():
    reps = [_neg_rep(False, 6, capacity=True) for _ in range(5)] + [
        _neg_rep(True, 6) for _ in range(195)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    assert rep["rate_all"]["den"] == 200  # 容量不足不缩减分母


def test_struct_and_capacity_union_for_availability():
    """结构与容量原因可同时留痕；算不可用率取并集（重复原因只计一次）。"""
    reps = [_neg_rep(False, 6, untestable_struct=True, capacity=True) for _ in range(10)]
    reps += [_neg_rep(False, 6, capacity=True) for _ in range(15)]
    reps += [_neg_rep(False, 6) for _ in range(175)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    # 并集 = 25（结构 10 ∪ 容量 25），不是 35
    assert rep["n_untestable_union"] == 25
    assert abs(rep["availability_rate"] - 0.125) < 1e-12


def test_untestable_over_20pct_blocks_pass_signout():
    """统计门全过而必验档不可检 > 20% → 独立签出字段阻签。"""
    reps = [_neg_rep(False, 4, untestable_struct=True) for _ in range(120)]
    reps += [_neg_rep(False, 6) for _ in range(380)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["signout"] == "blocked_availability"
    assert rep["verdict"] == "PASS"  # 统计判定本身过（0/380 可检误报）
    assert rep["warns"] == ["availability", "untestable_over_20pct"]  # S1 词表对齐
    # 20% 恰好不阻签（> 20% 才阻）
    reps2 = [_neg_rep(False, 4, untestable_struct=True) for _ in range(100)]
    reps2 += [_neg_rep(False, 6) for _ in range(400)]
    rep2 = t234gates.false_positive_report(reps2, m_min=5, must_verify=True)
    assert rep2["signout"] == "allowed"
    assert rep2["availability_rate"] == 0.20


def test_failed_point_still_records_verdict_with_signout_allowed():
    reps = [_neg_rep(True, 6) for _ in range(30)] + [
        _neg_rep(False, 6) for _ in range(470)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["verdict"] == "FAIL_point"
    assert rep["signout"] == "allowed"


# ---------------------------------------------------------- D2 必验后果


def test_d2_must_failure_fails_claim():
    assert t234gates.d2_claim_ok({"N2-1000-b10": "FAIL_point",
                                  "N2-200-b3": "PASS"}) is False
    assert t234gates.d2_claim_ok({"N2-1000-b10": "PASS",
                                  "N2-200-b3": "PASS"}) is True


def test_binomial_cdf_matches_frozen_values():
    assert abs(t234gates.binom_cdf(16, 500, 0.05) - 0.0343) < 5e-4
    assert abs(t234gates.binom_cdf(12, 400, 0.05) - 0.0355) < 5e-4
    assert abs(t234gates.binom_cdf(38, 1000, 0.05) - 0.0433) < 5e-4
