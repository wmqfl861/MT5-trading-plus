"""T234 纯合成预研：月级符号翻转、Holm 与确定性 DE 求积（方案 v4 §2.2、§3.2、§3.4）。

月级符号翻转（§3.2，v4 按第六份裁决第 8 项更正）：
- 交换单位 = UTC 日历月；单位 = 有至少一对的月；T_j = 第 j 月配对差之和；
  T_obs = Σ_j T_j（全 +1 向量，含原观测）。
- 分支判据统一为零月压缩后的计算维数 m_nz：
  * m_nz ≤ 13：穷举全部 2^{m_nz} 个符号向量（含原观测），p = k/2^{m_nz}，
    k 计所有 T_b ≥ T_obs 的向量、含全体并列；
  * m_nz ≥ 14：预定的 10,000 个独立均匀符号向量（permutation 流事前写死），
    p = (k+1)/10001——原观测在随机向量之外另加一次。
- 月和为零的月不进计算维数；m_nz = 0 时唯一向量含原观测 → p = 1。
- 5/7/8 是单条门与四条/十二条族**首关门**的非零月数下限：m_nz < m_min 的
  重复记 not_testable（进可用率与硬门的账），**但其 p 值照常产出**——
  可定义的 p 进入完整 Holm，不以"无 p"处理（v4 撤销一律无 p 的规则）。

Holm（§3.4）：单向调用并记录 `src/mt5quant/validation/prob_mode.py::holm`
的源码哈希（只读）；保留原 H；有定义的 p 全部步进，真正缺少可用统计量
（None）才以 1 占位；族可检性在各条几何最小 p 向量（2^{−m_nz}）上预演。

DE（§2.2，第六份裁定）：确定性 Gauss–Legendre 求积；滞后取生成链交易日
序号、冻结到滞后 300；阈值化三项的相关由四个矩形概率表出；
R(a,b;0) = Φ(a)Φ(b) 为闭式（D0 的相关恒为 0 → DE = 1 精确）；
尾界 D1 用 2·|φ|^301/(1−|φ|)、D2 用 2L(1−1/L)^301（块 10 =
20×0.9^301 = 3.37306986699×10⁻¹³）；节点、加阶误差与尾界分别记账，
总绝对误差 ≤ 1e−12（超限即抛错）。

只用标准库与 numpy；holm 的宿主模块只依赖 numpy/pandas（读码核实）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import itertools
import math
from pathlib import Path

import numpy as np

from .generator import norm_ppf

MAX_LAG = 300
DE_TOTAL_TOL = 1e-12
PERM_VECTORS = 10_000

REPO_ROOT = Path(__file__).resolve().parents[3]
HOLM_SOURCE_PATH = REPO_ROOT / "src" / "mt5quant" / "validation" / "prob_mode.py"

_HOLM_MOD = None


def m_min_for(h: int) -> int:
    """非零月数下限：单条 5、四条族首关 7、十二条族首关 8。"""
    if h == 1:
        return 5
    if h == 4:
        return 7
    if h == 12:
        return 8
    raise ValueError(f"无 {h} 条假设的 m_min 规则")


# ---------------------------------------------------------------- 月汇总与翻号


def monthly_sums(pairs: list) -> dict:
    """配对表 → {月键: 该月配对差之和}（月 = UTC 日历月；只有有对的月）。
    和以 float 记（A-2 的日级差是等权均值，允许非整数）。"""
    out: dict = {}
    for month, x in pairs:
        out[month] = out.get(month, 0.0) + float(x)
    return out


def permutation_vectors(n: int, m: int, rng: np.random.Generator) -> np.ndarray:
    """预定的独立均匀符号向量（±1 概率各半；permutation 流事前写死）。"""
    if n != PERM_VECTORS:
        raise ValueError(f"抽样分支冻结为 {PERM_VECTORS} 个向量，得到 {n}")
    draws = rng.random((n, m))
    return np.where(draws < 0.5, 1, -1).astype(np.int64)


def sign_flip_test(month_sums: dict, m_min: int = 5,
                   perm_vectors: np.ndarray | None = None) -> dict:
    """月级符号翻转检验（§3.2）。返回 m_pairs/m_nz/t_obs/k/p/branch/
    not_testable/min_p；not_testable 只记账，p 值照常产出。"""
    m_pairs = len(month_sums)
    nz = {m: s for m, s in month_sums.items() if s != 0}
    m_nz = len(nz)
    sums = np.array([nz[m] for m in sorted(nz)], dtype=np.float64)
    t_obs = float(sums.sum()) if m_nz else 0.0
    min_p = 2.0 ** (-m_nz) if m_nz else 1.0
    not_testable = m_nz < m_min

    if m_nz <= 13:
        k = 0
        total = 2 ** m_nz
        for signs in itertools.product((1.0, -1.0), repeat=m_nz):
            if float((sums * np.array(signs, dtype=np.float64)).sum()) >= t_obs:
                k += 1
        p = k / total
        branch = "exhaustive"
    else:
        if perm_vectors is None:
            raise ValueError("m_nz ≥ 14 须给预定的 10,000 个符号向量")
        arr = np.asarray(perm_vectors, dtype=np.float64)
        if arr.shape != (PERM_VECTORS, m_nz):
            raise ValueError(f"符号向量形状须 ({PERM_VECTORS}, {m_nz})，"
                             f"得到 {arr.shape}")
        k = int(np.sum(arr @ sums >= t_obs))
        p = (k + 1) / (PERM_VECTORS + 1)
        branch = "sampled"
    return {"m_pairs": m_pairs, "m_nz": m_nz, "t_obs": t_obs, "k": k,
            "p": p, "branch": branch, "not_testable": not_testable,
            "min_p": min_p}


# ---------------------------------------------------------------- Holm（单向复用）


def _load_holm_module():
    """从 src 按文件路径装载宿主模块（只读；模块只依赖 numpy/pandas）。"""
    global _HOLM_MOD
    if _HOLM_MOD is None:
        if not HOLM_SOURCE_PATH.is_file():
            raise FileNotFoundError(f"找不到 holm 宿主模块：{HOLM_SOURCE_PATH}")
        spec = importlib.util.spec_from_file_location(
            "t234_holm_host_prob_mode", str(HOLM_SOURCE_PATH))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _HOLM_MOD = mod
    return _HOLM_MOD


def holm_source_sha256() -> str:
    return hashlib.sha256(HOLM_SOURCE_PATH.read_bytes()).hexdigest()


def _run_holm(pvalues: dict) -> dict:
    mod = _load_holm_module()
    return dict(mod.holm({k: float(v) for k, v in pvalues.items()}))


def holm_with_hash(pvalues: dict) -> tuple[dict, str]:
    """完整 Holm（有定义的 p 全部步进）+ holm() 源码哈希（只读单向调用）。"""
    for name, p in pvalues.items():
        if p is None or not math.isfinite(float(p)) or not 0.0 <= float(p) <= 1.0:
            raise ValueError(f"p 值须为 [0,1] 内有限数（{name}={p!r}）；"
                             "真正缺统计量的条目请走 holm_with_placeholder")
    return _run_holm(pvalues), holm_source_sha256()


def holm_with_placeholder(pvalues: dict) -> tuple[dict, str]:
    """真正缺少可用统计量（None）的条目以 1 占位进入步进并按不拒绝处理；
    有定义的 p 不动。"""
    filled = {k: (1.0 if v is None else float(v)) for k, v in pvalues.items()}
    return _run_holm(filled), holm_source_sha256()


def family_rehearsal(min_p_vector: list) -> dict:
    """族可检性预演：在各条假设的几何最小 p 向量（2^{−m_nz}）上走一遍完整
    Holm——负族看能否启动拒绝，正族看植入条目能否到达其 Holm 步。"""
    labels = [f"h{i + 1}" for i in range(len(min_p_vector))]
    adjusted, _sha = holm_with_hash(dict(zip(labels, min_p_vector)))
    rejected = [k for k in labels if adjusted[k] <= 0.05]
    return {"adjusted": adjusted, "rejected": rejected,
            "can_start": bool(rejected)}


# ---------------------------------------------------------------- DE：确定性求积


_PHI_CONST = 1.0 / math.sqrt(2.0 * math.pi)


def _phi(x: float) -> float:
    return _PHI_CONST * math.exp(-0.5 * x * x)


def _Phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


GL_TRIAL_NODES = (16, 32, 64, 128, 256, 512)


def _rect_prob_err(a: float, b: float, r: float,
                   tol: float = 2e-16) -> tuple[float, float, int]:
    """R(a,b;r) = P(Z1≤a, Z2≤b)，二元标准正态相关 r。

    r = 0 时闭式 Φ(a)Φ(b)（精确分解，D0 的 DE 因此恰为 1）。
    r ≠ 0：R = Φ(a)Φ(b) + ∫_{−∞}^{a} φ(z)·[Φ((b−rz)/s) − Φ(b)] dz（校正式，
    r→0 时被积函数恒为 0）；无穷限经 z = a − ℓ(1+t)/(1−t) 映到 (−1,1)，
    Gauss–Legendre 加阶到 |I_2n − I_n| < tol（或到噪声底），返回
    (值, |I_2n − I_n|)。
    """
    if not -1.0 < r < 1.0:
        raise ValueError(f"相关系数须在 (−1,1)：{r}")
    if r == 0.0:
        return _Phi(a) * _Phi(b), 0.0, GL_TRIAL_NODES[0]
    s = math.sqrt(max(1e-300, 1.0 - r * r))
    ell = 4.0

    def integrand(t: float) -> float:
        u = 1.0 - t
        z = a - ell * (1.0 + t) / u
        corr = _Phi((b - r * z) / s) - _Phi(b)
        return _phi(z) * corr * 2.0 * ell / (u * u)

    from numpy.polynomial.legendre import leggauss
    prev = None
    err = float("inf")
    val = 0.0
    n_used = GL_TRIAL_NODES[-1]
    for n in GL_TRIAL_NODES:
        nodes, weights = leggauss(n)
        # fsum：精确舍入求和——记录的 |I_2n − I_n| 只反映截断，不含求和噪声
        val = math.fsum(w * integrand(t) for t, w in zip(nodes, weights))
        n_used = n
        if prev is not None:
            err = abs(val - prev)
            if err < tol:
                break
        prev = val
    # 返回 (值, |I_2n−I_n|, 实际终止节点数)——记账用真实收敛阶（评审 S2）
    return _Phi(a) * _Phi(b) + val, err, n_used


def rect_prob(a: float, b: float, r: float, tol: float = 2e-16) -> float:
    """R(a,b;r) 的公开入口（校验/手算对照用）。"""
    val, _err, _n = _rect_prob_err(a, b, r, tol)
    return val


def _latent_corr(structure: str, k: int) -> float:
    """潜高斯的滞后 k 相关（生成链交易日序号）：d0 恒 0；AR(1) φ^k；
    D2 块 (1−κ)(1−1/L)^k（κ=.5）。"""
    if structure == "d0":
        return 0.0
    if structure == "ar2":
        return 0.2 ** k
    if structure == "ar5":
        return 0.5 ** k
    if structure == "b3":
        return 0.5 * (2.0 / 3.0) ** k
    if structure == "b10":
        return 0.5 * 0.9 ** k
    raise ValueError(f"未知结构：{structure!r}")


def de_tail_bound(structure: str) -> float:
    """滞后 300 之后的保守尾界：D1 用 2·|φ|^301/(1−|φ|)；D2 用
    2L(1−1/L)^301（块 10 = 20×0.9^301 = 3.37306986699×10⁻¹³）。"""
    if structure == "d0":
        return 0.0
    if structure in ("ar2", "ar5"):
        phi = 0.2 if structure == "ar2" else 0.5
        return 2.0 * phi ** (MAX_LAG + 1) / (1.0 - phi)
    if structure == "b3":
        return 2.0 * 3 * (2.0 / 3.0) ** (MAX_LAG + 1)
    if structure == "b10":
        return 2.0 * 10 * 0.9 ** (MAX_LAG + 1)
    raise ValueError(f"未知结构：{structure!r}")


def de_injected(structure: str, pi_d: float, delta_p: float,
                max_lag: int = MAX_LAG) -> dict:
    """注入档的实际 DE = 1 + 2Σ_{k=1}^{300} ρ_k（阈值化三项的相关无闭式，
    由确定性 Gauss–Legendre 求积表出），节点/加阶/尾误差分别记账。"""
    if structure == "d0":
        # 潜相关恒为 0 → ρ_k = 0（r=0 闭式精确分解），DE = 1 精确
        return {"de": 1.0, "quad_max_abs_err": 0.0,
                "tail_bound": de_tail_bound("d0"),
                "total_abs_err_bound": 0.0, "quad_nodes": [0], "quad_orders": [0]}
    c_up = (pi_d + delta_p) / 2.0
    c_dn = (pi_d - delta_p) / 2.0
    if not (0.0 < c_up < 1.0) or c_dn < 0.0 or c_dn > c_up:
        raise ValueError(f"阈值越界：c_up={c_up}, c_dn={c_dn}")
    a_up = norm_ppf(c_up)
    tol = 2e-16
    quad_err = 0.0
    total_quad_err = 0.0
    quad_nodes = []
    quad_orders = []
    de = 1.0
    mu = c_up - c_dn                  # E[g]
    var = (c_up + c_dn) - mu * mu     # Var(g)
    for k in range(1, max_lag + 1):
        r = _latent_corr(structure, k)
        if r == 0.0:
            continue  # 潜相关精确为 0 → ρ_k = 0
        b_dn = norm_ppf(1.0 - c_dn) if c_dn > 0.0 else math.inf
        p_pp, e1, n1 = _rect_prob_err(a_up, a_up, r, tol)
        if c_dn > 0.0:
            p_mm, e2, n2 = _rect_prob_err(-b_dn, -b_dn, r, tol)
            r_ab, e3, n3 = _rect_prob_err(a_up, b_dn, r, tol)  # 对称：R(a,b)=R(b,a)
            # P(Z1≤a, Z2≥b) = P(Z1≤a) − P(Z1≤a, Z2≤b)；P₋₊ 用同一 R 值
            p_pm = c_up - r_ab
            p_mp = c_up - r_ab
        else:
            p_mm = p_pm = p_mp = 0.0
            e2 = e3 = 0.0
            n2 = n3 = n1
        quad_err = max(quad_err, e1, e2, e3)
        # 该滞后的实际终止节点数与加阶次数（评审 S2）
        quad_nodes.append(max(n1, n2, n3))
        quad_orders.append(GL_TRIAL_NODES.index(max(n1, n2, n3)) + 1)
        e_up = p_pp + p_mm - p_pm - p_mp  # E[g1 g2]
        rho = (e_up - mu * mu) / var
        de += 2.0 * rho
        # 误差传播：Δρ ≤ (e1+e2+2e3)/var（P₋₊ 复用同一 R 值，误差计两次）
        total_quad_err += 2.0 * (e1 + e2 + 2.0 * e3) / var
    tail = de_tail_bound(structure)
    total = tail + total_quad_err
    if total > DE_TOTAL_TOL:
        raise RuntimeError(f"DE 总绝对误差预算超限：{total:.3e} > {DE_TOTAL_TOL:.0e}")
    return {"de": de, "quad_max_abs_err": quad_err, "tail_bound": tail,
            "total_abs_err_bound": total, "quad_nodes": quad_nodes,
            "quad_orders": quad_orders}
