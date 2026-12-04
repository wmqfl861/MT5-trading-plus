"""T234 纯合成预研：统计量的确定性用例（方案 v4 §3.2、§3.4、§2.2）。

- 零月压缩：月和为零的月不进计算维数；全并列给 p=1；穷举含原观测与全体并列。
- 13/14 分支：m_nz ≤ 13 穷举 p = k/2^m_nz；m_nz ≥ 14 用预定的 10,000 个
  独立均匀符号向量、原观测另加一次，p = (k+1)/10001。
- Holm：保留原 H；有定义的 p 全部步进；真正缺可用统计量才 1 占位；
  四条族手例 [1/256, 1/64, 1, 1] 调整值 1/64、3/64 均拒绝；
  六个非零月的 1/64 必须进入次关 .05/3。
- 族可检性在各条几何最小 p 向量上预演。
- DE：确定性 Gauss–Legendre 求积；D0 的 DE = 1；尾界
  20×0.9^301 = 3.37306986699×10⁻¹³；节点/加阶/尾误差分别记账、
  总绝对误差 ≤ 1e−12。
- 乱序重放：同一配对表按行乱序后统计量逐位相同。

Holm 调用 src/mt5quant/validation/prob_mode.py::holm（只读单向）并记录源码哈希。
"""
import hashlib
import sys
from pathlib import Path

import numpy as np

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import generator as gen  # noqa: E402
from t234 import stats as t234stats  # noqa: E402


def _months(n):
    return {(2020, 1 + i) for i in range(n)}


# ---------------------------------------------------------- 零月与并列


def test_sign_flip_test_rejects_non_finite_month_sums():
    import pytest
    with pytest.raises(ValueError):
        t234stats.sign_flip_test({(2020, 1): float('nan'), (2020, 2): 1,
                                  (2020, 3): 1, (2020, 4): 1, (2020, 5): 1},
                                 m_min=5)


def test_zero_months_compress_and_p_is_one():
    res = t234stats.sign_flip_test({(2020, 1): 0, (2020, 2): 0}, m_min=5)
    assert res["m_pairs"] == 2
    assert res["m_nz"] == 0
    assert res["p"] == 1.0  # 全并列：唯一符号向量含原观测
    assert res["branch"] == "exhaustive"


def test_all_ties_counted_both_directions():
    """{+1, −1}：T_obs=0，四个向量里 T_b≥0 的有 3 个 → p=3/4。"""
    res = t234stats.sign_flip_test({(2020, 1): 1, (2020, 2): -1}, m_min=5)
    assert res["m_nz"] == 2
    assert res["k"] == 3
    assert res["p"] == 3 / 4


def test_exhaustive_bruteforce_cross_check():
    """{3, 1, −2}：手数 8 个向量中 T_b≥2 的有 3 个 → p=3/8。"""
    res = t234stats.sign_flip_test({(2020, 1): 3, (2020, 2): 1, (2020, 3): -2}, m_min=5)
    assert res["p"] == 3 / 8
    assert res["k"] == 3


def test_thirteen_months_exhaustive_branch():
    sums = {m: 1 for m in _months(13)}
    res = t234stats.sign_flip_test(sums, m_min=5)
    assert res["branch"] == "exhaustive"
    assert res["m_nz"] == 13
    assert res["p"] == 1 / 8192  # 只有全 +1 达到 T_obs=13（含原观测）
    assert res["k"] == 1


def test_fourteen_months_sampled_branch_formula():
    """m_nz=14 走预定 10,000 向量、原观测另加一次：p=(k+1)/10001。"""
    sums = {m: 1 for m in _months(14)}
    rng = gen.rng("N0-1000", 1, 0, "permutation")
    vectors = t234stats.permutation_vectors(10000, 14, rng)
    res = t234stats.sign_flip_test(sums, m_min=5, perm_vectors=vectors)
    assert res["branch"] == "sampled"
    k = int(np.sum(vectors.sum(axis=1) >= 14))
    assert res["k"] == k
    assert res["p"] == (k + 1) / 10001
    assert vectors.shape == (10000, 14)
    assert set(np.unique(vectors)).issubset({-1, 1})


def test_not_testable_but_p_defined():
    """m_nz=4 < m_min=5：记 not_testable，但 p 值有定义（1/16），不按无 p 处理。"""
    sums = {m: 1 for m in _months(4)}
    res = t234stats.sign_flip_test(sums, m_min=5)
    assert res["not_testable"] is True
    assert res["p"] == 1 / 16  # 有定义的 p
    assert res["min_p"] == 1 / 16


def test_m_min_thresholds():
    assert t234stats.m_min_for(1) == 5
    assert t234stats.m_min_for(4) == 7
    assert t234stats.m_min_for(12) == 8


# ---------------------------------------------------------- Holm


def test_holm_hand_example_frozen():
    pv = {"h1": 1 / 256, "h2": 1 / 64, "h3": 1.0, "h4": 1.0}
    adj, sha = t234stats.holm_with_hash(pv)
    assert adj["h1"] == 1 / 64  # 1/256 × 4
    assert adj["h2"] == 3 / 64  # 1/64 × 3 —— 六个非零月的 1/64 进入次关 .05/3
    assert adj["h3"] == 1.0 and adj["h4"] == 1.0
    assert adj["h1"] <= 0.05 and adj["h2"] <= 0.05  # 前两项均拒绝
    assert len(sha) == 64


def test_holm_five_month_variant_not_rejected():
    """第二条只有五个非零月（最小 p 1/32）：1/32×3 = 3/32 > .05 → 不拒。"""
    pv = {"h1": 1 / 256, "h2": 1 / 32, "h3": 1.0, "h4": 1.0}
    adj, _ = t234stats.holm_with_hash(pv)
    assert adj["h1"] == 1 / 64 and adj["h1"] <= 0.05
    assert adj["h2"] == 3 / 32 and adj["h2"] > 0.05


def test_holm_hash_matches_prob_mode_source():
    """修7（审核①裁决第 7 项）：源码哈希对象统一为 Git 原始字节（blob）。"""
    import subprocess
    adj, sha = t234stats.holm_with_hash({"a": 0.01, "b": 0.5})
    rel = t234stats.HOLM_SOURCE_PATH.relative_to(t234stats.REPO_ROOT).as_posix()
    blob = subprocess.run(["git", "cat-file", "blob", f"HEAD:{rel}"],
                          capture_output=True, check=True).stdout
    assert sha == hashlib.sha256(blob).hexdigest()
    assert sha == t234stats.git_blob_sha256(rel)
    assert adj["a"] == 0.02 and adj["b"] == 0.5  # holm() 真实现：0.01×2 步进
    try:
        t234stats.holm_with_hash({"a": float("nan")})
        raised = False
    except ValueError:
        raised = True
    assert raised  # 真实现的非有限数校验在位（T98 P-11）


def test_missing_statistic_gets_placeholder_one():
    """真正缺可用统计量的条目才 1 占位；有定义的 p 不动。"""
    pv = {"h1": 1 / 256, "h2": 1 / 64, "h3": None, "h4": None}
    filled, sha = t234stats.holm_with_placeholder(pv)
    assert filled["h3"] == 1.0 and filled["h4"] == 1.0
    assert filled["h1"] == 1 / 64 and filled["h2"] == 3 / 64
    assert len(sha) == 64


def test_family_rehearsal_negative_cannot_start_positive_reaches_step():
    # 负族：四条全部 m_nz=6（几何最小 p 1/64）→ 调整值 1/64×4 = .0625 → 无法启动
    neg = t234stats.family_rehearsal([1 / 64] * 4)
    assert neg["rejected"] == []
    assert neg["can_start"] is False
    # 正族：植入条目 m_nz=8（1/256）→ 过首关 .05/4，到达其 Holm 步
    pos = t234stats.family_rehearsal([1 / 256, 1.0, 1.0, 1.0])
    assert pos["rejected"] == ["h1"]
    assert pos["can_start"] is True


# ---------------------------------------------------------- 乱序重放


def test_row_order_invariant_monthly_sums_and_p():
    pairs = [((2019, 1), x) for x in (1, -1, 0, 1)] + [((2019, 2), x) for x in (1, 1, -1)]
    sums_a = t234stats.monthly_sums(pairs)
    rng = np.random.default_rng(7)
    order = rng.permutation(len(pairs))
    sums_b = t234stats.monthly_sums([pairs[i] for i in order])
    assert sums_a == sums_b
    ra = t234stats.sign_flip_test(sums_a, m_min=5)
    rb = t234stats.sign_flip_test(sums_b, m_min=5)
    assert ra["p"] == rb["p"] and ra["m_nz"] == rb["m_nz"] and ra["k"] == rb["k"]


# ---------------------------------------------------------- DE（确定性求积）


def test_rect_prob_closed_form_at_origin():
    """P(Z1≤0, Z2≤0; ρ) = 1/4 + arcsin(ρ)/(2π)——手算对照。"""
    for r in (0.0, 0.2, 0.5, 0.9):
        got = t234stats.rect_prob(0.0, 0.0, r, tol=1e-13)
        want = 0.25 + np.arcsin(r) / (2 * np.pi)
        assert abs(got - want) < 1e-11, (r, got, want)


def test_rect_prob_independent_is_product():
    for a in (-0.3, 1.2):
        for b in (-1.1, 0.7):
            got = t234stats.rect_prob(a, b, 0.0, tol=1e-14)
            want = gen.norm_cdf(a) * gen.norm_cdf(b)
            assert abs(got - want) < 1e-13


def test_de_d0_is_exactly_one_budget_respected():
    acc = t234stats.de_injected("d0", pi_d=0.10, delta_p=0.0)
    assert abs(acc["de"] - 1.0) <= 1e-12
    assert acc["tail_bound"] == 0.0
    assert acc["total_abs_err_bound"] <= 1e-12


def test_de_structures_ordering_and_tail_bounds():
    accs = {
        name: t234stats.de_injected(name, pi_d=0.10, delta_p=0.0)
        for name in ("ar2", "ar5", "b3", "b10")
    }
    de = {k: v["de"] for k, v in accs.items()}
    assert de["ar5"] > de["ar2"] > 1.0
    assert de["b10"] > de["b3"] > 1.0
    gl_nodes = {16, 32, 64, 128, 256, 512}
    for acc in accs.values():
        assert acc["total_abs_err_bound"] <= 1e-12
        assert acc["quad_max_abs_err"] + acc["tail_bound"] <= acc["total_abs_err_bound"] + 1e-18
        assert acc["quad_nodes"] and acc["quad_orders"]  # 节点/加阶分别记账
        # S2（评审）：记账用真实收敛——终止节点数在加阶序列内且不全为 16
        assert set(acc["quad_nodes"]) <= gl_nodes
        assert max(acc["quad_nodes"]) > 16  # 首阶不止
        assert all(1 <= o <= 6 for o in acc["quad_orders"])
    # 尾界：D2 块 10 的保守尾界 = 20×0.9^301 = 3.37306986699×10⁻¹³
    assert abs(accs["b10"]["tail_bound"] - 20 * 0.9**301) < 1e-24
    assert accs["b10"]["tail_bound"] < 1e-12
    # D1 的控尾 |φ|^k
    assert abs(accs["ar5"]["tail_bound"] - 2 * 0.5**301 / 0.5) < 1e-30


def test_thresholded_corr_r0_is_exactly_zero():
    """第3项（审核①二轮）：中心化协方差下 r=0 精确为 0——原实现误返
    μ²/Var ≈ .004016064（π_d=.10、Δp=.02）。"""
    rho = t234stats.thresholded_corr(0.0, 0.10, 0.02)[0]
    assert rho == 0.0


def test_p19_h2_h4_de_matches_independent_value():
    """第3项（审核①二轮）：P19 的 h2–h4（AR(.2)、π_d=.05、Δp=0）——
    独立中心化展开值 1.142604946189085；中心化 + fsum 累加后偏差须在
    预算内（原矩形大数相减 + 逐项累加偏差 1.8e−12）。"""
    acc = t234stats.de_injected("ar2", pi_d=0.05, delta_p=0.0)
    assert abs(acc["de"] - 1.142604946189085) < 1e-13
    # 深层滞后不再注入噪声底（曾每滞后 ~3e−15）
    series = t234stats.rho_series("ar2", 0.05, 0.0, 300)
    assert sum(v for k, v in series.items() if k >= 40) == 0.0
    # 误差账分项：加阶差/传播/舍入/截尾分别入账
    acc2 = t234stats.de_injected("b10", pi_d=0.10, delta_p=0.0)
    ea = acc2["err_account"]
    assert ea["order_diff_max"] == acc2["quad_max_abs_err"]
    assert ea["truncation_tail"] == acc2["tail_bound"]
    assert abs(ea["propagation"] + ea["truncation_tail"] - ea["total"]) < 1e-30
    assert "fsum" in ea["rounding"] and ea["budget"] == 1e-12
    # D2 的误差按 (e₁+e₂+2e₃)/Var · 2Σq_k 传播（双尾并存），总量仍 ≤ 1e−12
    assert acc2["total_abs_err_bound"] <= 1e-12


def test_de_d2_mixing_matches_ruling_values():
    """修5（审核①裁决第 5 项）：D2 按同块概率混合 ρ_X(k)=q_k·g(.5)——
    π_d=.10、Δp=0 下块 3 ≈ 1.970369440、块 10 ≈ 5.366662479（裁决数）。"""
    b3 = t234stats.de_injected("b3", pi_d=0.10, delta_p=0.0)
    b10 = t234stats.de_injected("b10", pi_d=0.10, delta_p=0.0)
    assert abs(b3["de"] - 1.970369440) < 1e-8
    assert abs(b10["de"] - 5.366662479) < 1e-8
    assert b10["tail_bound"] == 20 * 0.9 ** 301  # 保守尾界通过
    assert b10["total_abs_err_bound"] <= 1e-12


def test_retained_inflation_series():
    """修5：留存日期膨胀 1 + (2/n)Σ ρ_X——D0 = 1 精确；D2 > 1；D1 居中。"""
    idx = list(range(2, 60, 4))
    assert t234stats.retained_inflation("d0", idx, 0.10, 0.0) == 1.0
    infl_b10 = t234stats.retained_inflation("b10", idx, 0.10, 0.0)
    infl_ar5 = t234stats.retained_inflation("ar5", idx, 0.10, 0.0)
    assert infl_b10 > 1.0 and infl_ar5 > 1.0
    # 同块概率 g(.5) 混合的 D2 膨胀高于潜同分布的 AR(.5)
    assert infl_b10 > infl_ar5


def test_de_threshold_width_orders_inflation():
    """同一潜结构下，非零质量越宽（π_d 越大）阈值化相关越接近潜相关 → DE 更大。"""
    a = t234stats.de_injected("b10", pi_d=0.05, delta_p=0.0)
    b = t234stats.de_injected("b10", pi_d=0.484, delta_p=0.0)
    assert a["de"] > 1.0 and b["de"] > 1.0
    assert b["de"] > a["de"]
    assert a["total_abs_err_bound"] <= 1e-12 and b["total_abs_err_bound"] <= 1e-12


def test_sign_flip_test_rejects_all_nan_perm_vectors():
    """绑定三轮（非有限核算）：抽样分支只验形状不验值——14 个正月和配上
    形状正确、元素全为 NaN 的向量时比较全假、仍给 p=1/10001。须在比较前
    验向量有限性。"""
    import pytest

    sums = {(2021, m): float(m) for m in range(1, 15)}  # 14 个非零月和
    assert sum(1 for v in sums.values() if v != 0) >= 14
    vecs = np.full((10000, 14), np.nan)
    with pytest.raises(ValueError, match="非有限|NaN"):
        t234stats.sign_flip_test(sums, m_min=5, perm_vectors=vecs)
    # 有限向量不受影响（形状核仍先行）
    fine = t234stats.sign_flip_test(sums, m_min=5,
                                    perm_vectors=np.ones((10000, 14), dtype=np.int64))
    assert fine["branch"] == "sampled" and 0.0 < fine["p"] <= 1.0


def test_sign_flip_test_rejects_non_pm1_vectors():
    """bind4：抽样分支按方案 §3.2 合法符号向量的定义校验——元素只允许
    ±1；全零（以及任何其它值）不得给出 p=1/10001（14 正月和取 8 个 +1、
    6 个 −1 时精确尾概率为 1619/4096，全零向量曾给 1/10001 改变结论）。"""
    import pytest

    sums = {(2021, m): float(m) for m in range(1, 15)}  # 14 个非零月和
    zeros = np.zeros((10000, 14))
    with pytest.raises(ValueError, match="±1|符号"):
        t234stats.sign_flip_test(sums, m_min=5, perm_vectors=zeros)
    bad = np.ones((10000, 14))
    bad[0, 0] = 2.0  # 单个非 ±1 元素
    with pytest.raises(ValueError, match="±1|符号"):
        t234stats.sign_flip_test(sums, m_min=5, perm_vectors=bad)
    # 合法 ±1 向量照常（全 +1 → k=10000 → p=(10000+1)/10001=1.0）
    fine = t234stats.sign_flip_test(sums, m_min=5,
                                    perm_vectors=np.ones((10000, 14),
                                                         dtype=np.int64))
    assert fine["branch"] == "sampled" and abs(fine["p"] - 1.0) < 1e-12
