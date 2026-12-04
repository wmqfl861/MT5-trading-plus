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

import pytest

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


def _pos_rep(h1_rejected=True, h1_retained=150, m_nz=20, **extra):
    return {"h1_rejected": h1_rejected, "h1_retained": h1_retained,
            "m_nz": m_nz, **extra}


def test_fail_power_verdict_for_must_row():
    """修3（审核①裁决第 3 项）：必须行查 detect_all 的 50% 单侧 CP 下界
    （≥ 113/200）；主分母固定 200。"""
    reps = [_pos_rep(h1_rejected=False) for _ in range(200)]
    rep = t234gates.positive_report(reps, planned_n=101, role="must")
    assert rep["verdict"] == "FAIL_power"
    assert rep["detect_all"]["den"] == 200
    reps2 = [_pos_rep(h1_rejected=(i < 113)) for i in range(200)]
    rep2 = t234gates.positive_report(reps2, planned_n=101, role="must")
    assert rep2["verdict"] == "PASS"
    assert rep2["detect_all"]["num"] == 113
    assert rep2["detect_all"]["lo"] >= 0.50  # 113 → 50.44%


def test_positive_report_role_not_gated_for_report_only():
    """S5（评审）：positive_report 区分 role——只报行不作门。"""
    reps = [_pos_rep(h1_rejected=(i < 20)) for i in range(200)]
    rep = t234gates.positive_report(reps, planned_n=109, role="report_only")
    assert rep["verdict"] == "not_gated"  # 检出远低于 50% 也不产 FAIL_power
    rep2 = t234gates.positive_report(
        [_pos_rep(h1_rejected=(i < 113)) for i in range(200)],
        planned_n=109, role="must")
    assert rep2["verdict"] == "PASS"


def test_p1_overdetect_warn_from_actual_summary():
    """第2项（审核①二轮）：P1（功效不足对照）从实际汇总验过检 WARN——
    55 次无 overdetect、56 次有；两者都保留 not_gated（该行不要求 50%）。"""
    reps_55 = [_pos_rep(h1_rejected=(i < 55), h1_retained=60) for i in range(200)]
    rep = t234gates.positive_report(reps_55, planned_n=55,
                                    role="power_insufficient")
    assert rep["verdict"] == "not_gated"
    assert "overdetect" not in rep["warns"]  # 55 次：尾概率 .05545 不 WARN
    reps_56 = [_pos_rep(h1_rejected=(i < 56), h1_retained=60) for i in range(200)]
    rep2 = t234gates.positive_report(reps_56, planned_n=55,
                                     role="power_insufficient")
    assert rep2["verdict"] == "not_gated"  # 仍不作门
    assert "overdetect" in rep2["warns"]   # 56 次：尾概率 .03956 → WARN


def test_positive_report_out_of_range_and_completion_rate():
    """第6项（审核①二轮第 6 项）：201 rep 越界先拦截（不得把主分母写成
    201）；未齐时完成率单列、可用率 NA（不把 100 个全不可用的已完成 rep
    报成可用率 50%）。"""
    reps200 = [_pos_rep(h1_rejected=False) for _ in range(200)]
    rep = t234gates.positive_report(reps200, planned_n=101, role="must")
    assert rep["complete"] is True and rep["completion_rate"] == 1.0
    assert rep["availability_rate"] == 1.0
    with pytest.raises(ValueError):
        t234gates.positive_report(reps200 + [_pos_rep(h1_rejected=False)],
                                  planned_n=101, role="must")  # 201 越界
    reps100 = [_pos_rep(h1_rejected=False, m_nz=4) for _ in range(100)]
    rep2 = t234gates.positive_report(reps100, planned_n=101, role="must")
    assert rep2["verdict"] == "INCOMPLETE"
    assert rep2["completion_rate"] == 0.5
    assert rep2["availability_rate"] is None  # 未齐不报可用率（NA）


def test_positive_report_capacity_rejection_two_denominators():
    """修3（审核①裁决第 3 项）：容量不足而 h1 实际被拒——原始拒绝保留，
    detect_all 分子计 1、detect_testable 分子计 0；各条留对数照录。"""
    reps = [_pos_rep(h1_rejected=True, h1_retained=50)]  # 1 个容量不足
    reps += [_pos_rep(h1_rejected=True, h1_retained=150) for _ in range(199)]
    rep = t234gates.positive_report(reps, planned_n=101, role="must")
    assert rep["n_untestable_capacity"] == 1 and rep["n_untestable_struct"] == 0
    assert rep["detect_all"]["num"] == 200 and rep["detect_all"]["den"] == 200
    assert rep["detect_testable"]["num"] == 199 and rep["detect_testable"]["den"] == 199
    assert rep["h1_retained"][0] == 50 and rep["h1_retained"][1] == 150  # 照录
    assert "capacity" in rep["warns"]


def test_positive_report_incomplete_blocks_early_pass():
    """修4（审核①裁决第 4 项）：缺 rep → INCOMPLETE——首段只有 100 rep 时
    0/100 的单侧上界 2.95% 也不得提前 PASS。"""
    reps = [_pos_rep(h1_rejected=False) for _ in range(100)]
    rep = t234gates.positive_report(reps, planned_n=101, role="must")
    assert rep["verdict"] == "INCOMPLETE"
    assert rep["detect_all"]["den"] == 200  # 主分母固定 200、不缩减


def test_positive_report_signout_union_strictly_over_20pct():
    reps = [_pos_rep(h1_rejected=False, m_nz=4) for _ in range(41)]  # 结构不足
    reps += [_pos_rep(h1_rejected=False) for _ in range(159)]
    rep = t234gates.positive_report(reps, planned_n=101, role="must")
    assert rep["availability_rate"] == 1 - 41 / 200
    assert rep["signout"] == "blocked_availability"  # 20.5% > 20%
    assert "untestable_over_20pct" in rep["warns"]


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
    reps = [_neg_rep(False, 4, untestable_struct=True) for _ in range(500)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    assert rep["verdict"] == "NA_struct"  # 完整首段、可检为零写 NA
    assert rep["rate_testable"] is None
    assert rep["rate_all"]["den"] == 500


def test_capacity_insufficient_still_in_denominator():
    reps = [_neg_rep(False, 6, capacity=True) for _ in range(5)] + [
        _neg_rep(True, 6) for _ in range(495)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    assert rep["rate_all"]["den"] == 500  # 容量不足不缩减分母
    assert rep["completion_reason"] is None


def test_struct_and_capacity_union_for_availability():
    """结构与容量原因可同时留痕；算不可用率取并集（重复原因只计一次）。
    夹具用 m_nz=4 < m_min=5——真实构成结构不足（审核①裁决第 3 项）。"""
    reps = [_neg_rep(False, 4, untestable_struct=True, capacity=True) for _ in range(10)]
    reps += [_neg_rep(False, 4, capacity=True) for _ in range(15)]
    reps += [_neg_rep(False, 6) for _ in range(175)]
    rep = t234gates.false_positive_report(reps, m_min=5)
    # 并集 = 25（结构 10 ∪ 容量 25），不是 35
    assert rep["n_untestable_struct"] == 10
    assert rep["n_untestable_capacity"] == 25
    assert rep["n_untestable_union"] == 25
    assert abs(rep["availability_rate"] - 0.875) < 1e-12  # 可用率 = 1 − 25/200（修4）


def test_untestable_over_20pct_blocks_pass_signout():
    """统计门全过而必验档不可检 > 20% → 独立签出字段阻签。"""
    reps = [_neg_rep(False, 4, untestable_struct=True) for _ in range(120)]
    reps += [_neg_rep(False, 6) for _ in range(380)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["signout"] == "blocked_availability"
    assert rep["verdict"] == "PASS"  # 统计判定本身过（0/380 可检误报）
    assert rep["warns"] == ["availability", "untestable_over_20pct"]  # S1 词表对齐
    assert abs(rep["availability_rate"] - 0.76) < 1e-12  # 可用率 = 1 − 120/500（修4）
    # 20% 恰好不阻签（> 20% 才阻，审核①裁决第 4 项）
    reps2 = [_neg_rep(False, 4, untestable_struct=True) for _ in range(100)]
    reps2 += [_neg_rep(False, 6) for _ in range(400)]
    rep2 = t234gates.false_positive_report(reps2, m_min=5, must_verify=True)
    assert rep2["signout"] == "allowed"
    assert rep2["availability_rate"] == 0.80


def test_incomplete_stage1_blocks_early_pass():
    """修4（审核①裁决第 4 项）：首段只有 100 rep 时 0/100 的单侧上界
    2.9513%，不得提前 PASS——核齐 500（或追加后的 1,000）才算完成。"""
    reps = [_neg_rep(False, 6) for _ in range(100)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["verdict"] == "INCOMPLETE"
    # 550 rep（超额）同样不完整——负端只认 500 或 1,000
    reps2 = [_neg_rep(False, 6) for _ in range(550)]
    rep2 = t234gates.false_positive_report(reps2, m_min=5, must_verify=True)
    assert rep2["verdict"] == "INCOMPLETE"
    # 500 齐了才 PASS
    reps3 = [_neg_rep(False, 6) for _ in range(500)]
    rep3 = t234gates.false_positive_report(reps3, m_min=5, must_verify=True)
    assert rep3["verdict"] == "PASS"


def test_780_of_1000_pass_gate_still_blocked_by_availability():
    """审核①裁决第 4 项例：终局可检 780/1,000，误报即使过门也不能签。"""
    reps = [_neg_rep(False, 4, untestable_struct=True) for _ in range(220)]
    # 首段（前 500）里可检 280、误报 12 → 落追加区（8–14；cp95_upper(7,280)
    # = 4.644%≤5%、(8,280) = 5.096%>5%）；终局可检 780、合计误报 12 ≤ 28
    reps += [_neg_rep(i < 12, 6) for i in range(280)]
    reps += [_neg_rep(False, 6) for _ in range(500)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["verdict"] == "PASS"  # 误报门本身过（12 ≤ 28）
    assert rep["n_testable"] == 780
    assert rep["signout"] == "blocked_availability"  # 22% 不可检 → 阻签
    assert "untestable_over_20pct" in rep["warns"]


def test_failed_point_still_records_verdict_with_signout_allowed():
    reps = [_neg_rep(True, 6) for _ in range(30)] + [
        _neg_rep(False, 6) for _ in range(470)]
    rep = t234gates.false_positive_report(reps, m_min=5, must_verify=True)
    assert rep["verdict"] == "FAIL_point"
    assert rep["signout"] == "allowed"


# ---------------------------------------------------------- 完成度与全域签出（第一道）


def test_incomplete_intercepts_before_statistical_verdict():
    """第1项（审核①二轮）：先核阶段与完整 rep 键集，再判统计终局——
    不完整的 1 个误报 rep 不得提前 FAIL_point（补齐后 1/500 应通过）。"""
    # 1 个 rep 且误报：现式会立即 FAIL_point，改后先拦 INCOMPLETE
    rep = t234gates.false_positive_report([_neg_rep(True, 6)], m_min=5)
    assert rep["verdict"] == "INCOMPLETE"
    assert rep["completion_reason"] == "rep_count_not_a_full_stage"
    # 显式键集同样先拦：单键、缺键、越界键、1,001 键
    rep2 = t234gates.false_positive_report([_neg_rep(True, 6)], m_min=5,
                                           rep_keys=[0])
    assert rep2["verdict"] == "INCOMPLETE"
    assert rep2["completion_reason"] == "rep_keys_not_a_full_stage"
    reps = [_neg_rep(i < 1, 6) for i in range(500)]
    keys_missing = list(range(499)) + [500]
    rep3 = t234gates.false_positive_report(reps, m_min=5, rep_keys=keys_missing)
    assert rep3["verdict"] == "INCOMPLETE"  # 缺 rep 1、多 rep 500
    keys_1001 = list(range(1001))
    reps4 = [_neg_rep(False, 6) for _ in range(1001)]
    rep4 = t234gates.false_positive_report(reps4, m_min=5, rep_keys=keys_1001)
    assert rep4["verdict"] == "INCOMPLETE"  # 17/1001 类越界集
    # 补齐后 1/500 应当通过（首段 1 ≤ 16）
    reps5 = [_neg_rep(i == 0, 6) for i in range(500)]
    rep5 = t234gates.false_positive_report(reps5, m_min=5,
                                           rep_keys=list(range(500)))
    assert rep5["verdict"] == "PASS"


def test_full_stage2_keys_require_extend_history():
    """第1项：1,000 键只在首段落追加区（8–14/可检 280 型）时终局有效——
    首段 pass 或 fail_point 却交 1,000 键 = 升级史与数据不一致 → INCOMPLETE。"""
    # 首段（前 500）可检 280、误报 5 → 首段 pass；却交 1,000 键
    reps = [_neg_rep(False, 4, untestable_struct=True) for _ in range(220)]
    reps += [_neg_rep(i < 5, 6) for i in range(280)]
    reps += [_neg_rep(False, 6) for _ in range(500)]
    rep = t234gates.false_positive_report(reps, m_min=5, rep_keys=list(range(1000)))
    assert rep["verdict"] == "INCOMPLETE"
    assert rep["completion_reason"] == "stage1_pass_with_full_stage2_keys"
    # 首段落追加区（12）→ 1,000 键合法 → 终局（切片须覆盖全部 280 个可检 rep）
    reps[220:500] = [_neg_rep(i < 12, 6) for i in range(280)]
    rep2 = t234gates.false_positive_report(reps, m_min=5, rep_keys=list(range(1000)))
    assert rep2["verdict"] == "PASS"  # 终局 12 ≤ 28、可用率阻签另计
    assert rep2["stage"] == 2


def test_duplicate_int_keys_with_string_duplicates():
    """第1项（审核①四轮）：去重用**整数键**——[0, "0", 2, 3, …] 原始键
    500 个、整数键 499 个 → completion_reason 恰为 duplicate_rep_keys
    （旧实现 set(rep_keys) 会漏判成 rep_keys_not_a_full_stage）。"""
    raw_keys = [0, "0", *range(2, 500)]
    reps = [_neg_rep(False, 6) for _ in range(499)]
    rep = t234gates.false_positive_report(reps, m_min=5, rep_keys=raw_keys)
    assert rep["verdict"] == "INCOMPLETE"
    assert rep["completion_reason"] == "duplicate_rep_keys"


def test_rep_keys_mismatch_records_intercepted():
    """F7（评审第三轮）：rep_keys 与传入 records 的键集一致性——500 条
    records 声明 1,000 键（键集自查可过、首段 pass）→ 先拦截
    INCOMPLETE（completion_reason = rep_keys_mismatch_records），
    反向（1,000 条 records 声明 500 键）同样拦截。"""
    # 评审探针场景：500 条 records + range(1,000) 键 → 原实现 verdict=PASS
    reps = [_neg_rep(False, 6) for _ in range(500)]
    rep = t234gates.false_positive_report(reps, m_min=5,
                                          rep_keys=list(range(1000)))
    assert rep["verdict"] == "INCOMPLETE"
    assert rep["completion_reason"] == "rep_keys_mismatch_records"
    # 反向：1,000 条 records 声明 500 键
    reps2 = [_neg_rep(i < 1, 6) for i in range(1000)]
    rep2 = t234gates.false_positive_report(reps2, m_min=5,
                                           rep_keys=list(range(500)))
    assert rep2["verdict"] == "INCOMPLETE"
    assert rep2["completion_reason"] == "rep_keys_mismatch_records"


# ---------------------------------------------------------- D2 必验后果


def _d2_full_results(**overrides):
    """16 个必验 D2 条件的完整好结果（可逐条覆盖）。"""
    base = {"complete": True, "verdict": "PASS", "signout": "allowed"}
    out = {sid: dict(base) for sid in sorted(t234gates.D2_MUST_SET)}
    for sid, patch in overrides.items():
        out[sid].update(patch)
    return out


def test_d2_claim_ok_requires_full_must_set():
    """第1项（审核①二轮）：d2_claim_ok 核齐 16 个必验条件——空表、部分行、
    多余行、字符串值、缺完成度、非 PASS、阻签一律返回假。"""
    full = _d2_full_results()
    assert t234gates.d2_claim_ok(full) is True
    assert t234gates.d2_claim_ok({}) is False                       # 空
    assert t234gates.d2_claim_ok({"N2-200-b3": full["N2-200-b3"]}) is False  # 部分
    partial = dict(full)
    partial.pop("P25")
    assert t234gates.d2_claim_ok(partial) is False                  # 缺一行
    extra = dict(full)
    extra["N0-200"] = {"complete": True, "verdict": "PASS", "signout": "allowed"}
    assert t234gates.d2_claim_ok(extra) is False                    # 多余行
    strings = {sid: "PASS" for sid in t234gates.D2_MUST_SET}
    assert t234gates.d2_claim_ok(strings) is False                  # 字符串值
    assert t234gates.d2_claim_ok(
        _d2_full_results(**{"P4": {"complete": False, "verdict": "PASS",
                                     "signout": "allowed"}})) is False  # 未完成
    assert t234gates.d2_claim_ok(
        _d2_full_results(**{"P6": {"complete": True, "verdict": "FAIL_power",
                                     "signout": "allowed"}})) is False  # 非 PASS
    assert t234gates.d2_claim_ok(
        _d2_full_results(**{"P16": {"complete": True, "verdict": "PASS",
                                      "signout": "blocked_availability"}})) is False  # 阻签


def test_binomial_cdf_matches_frozen_values():
    assert abs(t234gates.binom_cdf(16, 500, 0.05) - 0.0343) < 5e-4
    assert abs(t234gates.binom_cdf(12, 400, 0.05) - 0.0355) < 5e-4
    assert abs(t234gates.binom_cdf(38, 1000, 0.05) - 0.0433) < 5e-4
