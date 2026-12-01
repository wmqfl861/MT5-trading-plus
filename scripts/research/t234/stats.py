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

from .generator import norm_cdf, norm_ppf

MAX_LAG = 300
DE_TOTAL_TOL = 1e-12
PERM_VECTORS = 10_000

REPO_ROOT = Path(__file__).resolve().parents[3]
HOLM_SOURCE_PATH = REPO_ROOT / "src" / "mt5quant" / "validation" / "prob_mode.py"
HOLM_SOURCE_REPO_POSIX = "src/mt5quant/validation/prob_mode.py"  # 仓库相对（哈希/清单用）


class HolmSourceError(RuntimeError):
    """受控 Git blob 读取失败（哈希对象统一为 HEAD blob 原始字节；
    fail-closed。绑定三轮：运行层据此转封存类停止，不落通用 except）。"""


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
    not_testable/min_p；not_testable 只记账，p 值照常产出。
    月和含非有限值（NaN/inf）即抛 ValueError（审核①绑定二轮 B：统计比较
    前检查有限性——原实现 NaN 月和会得 T_obs=NaN、k=0、p=0 的假拒绝）。"""
    import math as _math
    bad = [m for m, v in month_sums.items() if not _math.isfinite(float(v))]
    if bad:
        raise ValueError(f"非有限月和（{bad[:5]}）——§5.4 封存类停止")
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
        if not np.isfinite(arr).all():
            # 绑定三轮（非有限核算）：形状正确、元素全为 NaN 的向量曾使比较
            # 全假而给出假 p=1/10001——比较前验有限性
            raise ValueError("符号向量含非有限值（NaN/inf）——§5.4 封存类"
                             "停止（绑定三轮）")
        if not bool(np.isin(arr, (1.0, -1.0)).all()):
            # 绑定四轮（§3.2）：合法符号向量只允许 ±1——全零（或任何其它
            # 值）曾使比较全假而给出假 p=1/10001（14 正月和取 8 个 +1、
            # 6 个 −1 的精确尾概率是 1619/4096，结论被改变）
            raise ValueError("符号向量元素须为 ±1（方案 §3.2 合法均匀符号；"
                             "绑定四轮）——拒绝全零或其它取值")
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


def git_blob_sha256(path_rel: str) -> str:
    """受控文件的哈希对象统一为 **Git 原始字节**（`git cat-file blob
    HEAD:<路径>` 的输出；审核①裁决第 7 项——工作树 CRLF 字节的哈希只作
    历史注记，不入签件与 manifest）。

    **仓库钉定（评审 F6）**：git 以 `cwd=REPO_ROOT` 执行（REPO_ROOT 从模块
    自身路径推导，不随进程 cwd 漂移）——从仓库之外的目录调用不崩、也不会
    静默绑到另一个含同路径仓库的对象；git 不可用或路径不在 HEAD 里即抛
    RuntimeError 并说明（fail-closed）。"""
    import subprocess

    try:
        out = subprocess.run(
            ["git", "cat-file", "blob", f"HEAD:{path_rel}"],
            capture_output=True, check=True, cwd=str(REPO_ROOT))
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        # 绑定三轮：专用异常子类（仍为 RuntimeError）——运行层据此转
        # SealedStop("holm_source_unreadable")，不落通用 except
        raise HolmSourceError(
            f"无法取 Git blob（哈希对象统一为 Git 原始字节；须在受控检出内"
            f"运行，git 以仓库根 {REPO_ROOT} 执行）：{path_rel} —— {exc!r}"
        ) from exc
    return hashlib.sha256(out.stdout).hexdigest()


def holm_source_sha256() -> str:
    """holm 宿主（prob_mode.py）的 Git 原始字节哈希。运行时装载的是同一
    blob 的工作树检出（换行口径由 git 规范）；哈希对象明示为 HEAD blob。
    路径用**仓库相对 POSIX 常量**（不随 REPO_ROOT 指向哪个检出而变）。"""
    return git_blob_sha256(HOLM_SOURCE_REPO_POSIX)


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


def _corr_int(a: float, b: float, r: float, s: float,
              tol: float = 2e-16) -> tuple[float, float, int]:
    """中心化修正积分 C = ∫_{-∞}^{a} φ(z)·[Φ((b−r·z)/s) − Φ(b)] dz（r=0 时
    被积函数恒为 0 → C = 0 精确）。基线 Φ(a)Φ(b) 由调用方以**吸附概率**
    精确相加。无穷限经 z = a − ℓ(1+t)/(1−t) 映到 (−1,1)，Gauss–Legendre
    加阶到 |I_2n − I_n| < tol（或到噪声底）。返回 (C, |I_2n−I_n|, 终止
    节点数）；fsum 精确舍入求和，|I_2n−I_n| 只反映截断不含求和噪声。"""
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
        val = math.fsum(w * integrand(t) for t, w in zip(nodes, weights))
        n_used = n
        if prev is not None:
            err = abs(val - prev)
            if err < tol:
                break
        prev = val
    return val, err, n_used


def rect_prob(a: float, b: float, r: float, tol: float = 2e-16) -> float:
    """R(a,b;r) = P(Z₁≤a, Z₂≤b) 的公开入口（校验/手算对照用）。
    r = 0 时为 Φ(a)Φ(b) 精确；r ≠ 0 为基线 + 中心化修正积分。"""
    if r == 0.0:
        return _Phi(a) * _Phi(b)
    s = math.sqrt(max(1e-300, 1.0 - r * r))
    val, _err, _n = _corr_int(a, b, r, s, tol)
    return _Phi(a) * _Phi(b) + val


def _latent_corr(structure: str, k: int) -> float:
    """潜过程 ζ 的滞后 k 相关（生成链交易日序号）：d0 恒 0；AR(1) φ^k；
    D2 块 (1−κ)·q_k（κ=.5、q_k=(1−1/L)^k）。注意：这是潜相关；阈值化后的
    X 相关（ρ_X）不走 g(潜相关)——D2 按同块概率混合 ρ_X(k)=q_k·g(.5)，
    见 rho_series（审核①裁决第 5 项）。"""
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


def thresholded_corr(r: float, pi_d: float, delta_p: float,
                     tol: float = 2e-16) -> tuple[float, float, int]:
    """g(r)：潜相关 r 经阈值化后的 X 相关（§2.2；无解析闭式）。返回
    (ρ_X, ρ 单位的误差贡献, 实际终止节点数）。

    **中心化协方差 + 概率吸附（审核①二轮第 3 项）**：阈值分位数
    a = Φ⁻¹(c₊) 代回得吸附概率 c₊ = Φ(a)（同一浮点值），使各基线乘积
    （c₊²、c₋²、c₊·(1−c₋)）与原矩形概率的独立项在浮点下**精确相消**，
    ρ·Var = C₊₊ + C₋₋ + 2·C_R 只剩中心化修正积分——小相关处不再有
    Φ↔分位数往返的 ~1e−16 噪声底（曾使深层滞后 ρ ≈ 3e−15、P19 的
    h2–h4 偏差 1.8e−12、r=0 时误返 ≈.004）。r = 0 时精确返回 0。
    误差贡献按矩形组合传播：双尾并存 (e₁+e₂+2e₃)/Var、单尾 e₁/Var。"""
    c_up_raw = (pi_d + delta_p) / 2.0
    c_dn_raw = (pi_d - delta_p) / 2.0
    if not (0.0 < c_up_raw < 1.0) or c_dn_raw < 0.0 or c_dn_raw > c_up_raw:
        raise ValueError(f"阈值越界：c_up={c_up_raw}, c_dn={c_dn_raw}")
    if r == 0.0:
        return 0.0, 0.0, GL_TRIAL_NODES[0]
    if not -1.0 < r < 1.0:
        raise ValueError(f"相关系数须在 (−1,1)：{r}")
    s = math.sqrt(max(1e-300, 1.0 - r * r))
    a = norm_ppf(c_up_raw)
    c_up = norm_cdf(a)                      # 吸附：Φ(a) 与 c_up 同一浮点值
    b = norm_ppf(1.0 - c_dn_raw)
    p_le_b = norm_cdf(b)                    # P(Z ≤ b) 吸附
    p_ge_b = 1.0 - p_le_b                   # P(Z ≥ b)（下尾概率，吸附）
    c_pp, e1, n1 = _corr_int(a, a, r, s, tol)    # Δ₊₊ = P₊₊ − c₊²
    if c_dn_raw > 0.0:
        c_mm, e2, n2 = _corr_int(-b, -b, r, s, tol)  # Δ₋₋ = P₋₋ − c₋²
        c_ab, e3, n3 = _corr_int(a, b, r, s, tol)    # Δ_R = R − c₊·(1−c₋)
        cov_xvar = math.fsum([c_pp, c_mm, 2.0 * c_ab])
    else:
        c_mm = e2 = c_ab = e3 = 0.0
        n2 = n3 = n1
        cov_xvar = c_pp
    mu = c_up - p_ge_b
    var = (c_up + p_ge_b) - mu * mu
    # ρ 单位误差贡献：双尾并存 (e₁+e₂+2e₃)/Var、单尾 e₁/Var
    quad_err = ((e1 + e2 + 2.0 * e3) if c_dn_raw > 0.0 else e1) / var
    rho = cov_xvar / var
    return rho, quad_err, max(n1, n2, n3)


def rho_series(structure: str, pi_d: float, delta_p: float,
               max_lag: int = MAX_LAG) -> dict[int, float]:
    """ρ_X(k) 完整序列（审核①裁决第 5 项）：D0 恒 0；D1 = g(φ^k)；
    **D2 = q_k·g(.5)**——q_k = (1−1/L)^k 为滞后 k 仍在同块的概率，同块时
    潜相关为 .5、异块独立（相关 0），故按同块概率混合，不再计算 g(.5q)。"""
    if structure == "d0":
        return {k: 0.0 for k in range(1, max_lag + 1)}
    if structure in ("ar2", "ar5"):
        phi = 0.2 if structure == "ar2" else 0.5
        return {k: thresholded_corr(phi ** k, pi_d, delta_p)[0]
                for k in range(1, max_lag + 1)}
    if structure in ("b3", "b10"):
        ell = 3 if structure == "b3" else 10
        g_half = thresholded_corr(0.5, pi_d, delta_p)[0]
        return {k: ((1.0 - 1.0 / ell) ** k) * g_half
                for k in range(1, max_lag + 1)}
    raise ValueError(f"未知结构：{structure!r}")


def retained_inflation(structure: str, retained_indices, pi_d: float,
                       delta_p: float, max_lag: int = MAX_LAG) -> float:
    """注入档留存日期膨胀（§2.2）：1 + (2/n)·Σ_{i<j} ρ_X(t_j − t_i)，
    ρ_X 用生成链交易日序号的完整序列（超出 max_lag 的滞后按 0 计）。"""
    days = sorted(int(i) for i in retained_indices)
    n = len(days)
    if n < 2:
        return 1.0
    series = rho_series(structure, pi_d, delta_p, max_lag)
    acc = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            gap = days[j] - days[i]
            if gap <= max_lag:
                acc += series[gap]
    return 1.0 + 2.0 * acc / n


def de_injected(structure: str, pi_d: float, delta_p: float,
                max_lag: int = MAX_LAG) -> dict:
    """注入档的实际 DE = 1 + 2Σ_{k=1}^{300} ρ_X(k)（§2.2；审核①裁决第 5 项
    修正 D2 口径）：D0 = 1 精确；D1 = g(φ^k)；D2 = q_k·g(.5)（同块概率
    混合）。节点/加阶/尾误差分别记账，总绝对误差 ≤ 1e−12 超限即抛。"""
    if structure == "d0":
        # 潜相关恒为 0 → ρ_k = 0（r=0 闭式精确分解），DE = 1 精确
        return {"de": 1.0, "quad_max_abs_err": 0.0,
                "tail_bound": de_tail_bound("d0"),
                "total_abs_err_bound": 0.0, "quad_nodes": [0], "quad_orders": [0]}
    if structure in ("b3", "b10"):
        # D2：整个序列只含一次求积（g(.5)），误差按 2Σq_k·err 传播
        # （err 为 thresholded_corr 给出的 ρ 单位误差：双尾 (e₁+e₂+2e₃)/Var）
        ell = 3 if structure == "b3" else 10
        g5, err_g5, nodes_g = thresholded_corr(0.5, pi_d, delta_p)
        q = [(1.0 - 1.0 / ell) ** k for k in range(1, max_lag + 1)]
        de = 1.0 + 2.0 * math.fsum(qk * g5 for qk in q)
        total_quad_err = 2.0 * math.fsum(q) * err_g5
        quad_err = err_g5
        quad_nodes = [nodes_g]
        quad_orders = [GL_TRIAL_NODES.index(nodes_g) + 1]
    elif structure in ("ar2", "ar5"):
        phi = 0.2 if structure == "ar2" else 0.5
        quad_err = 0.0
        quad_nodes = []
        quad_orders = []
        rho_list = []
        err_list = []
        for k in range(1, max_lag + 1):
            rho_k, err_k, nodes_k = thresholded_corr(phi ** k, pi_d, delta_p)
            rho_list.append(rho_k)
            err_list.append(err_k)
            quad_err = max(quad_err, err_k)
            quad_nodes.append(nodes_k)
            quad_orders.append(GL_TRIAL_NODES.index(nodes_k) + 1)
        # 序列直接以 fsum 累加中心化协方差（逐项浮点累加撤销，审核①二轮第 3 项）
        de = 1.0 + 2.0 * math.fsum(rho_list)
        total_quad_err = 2.0 * math.fsum(err_list)
    else:
        raise ValueError(f"未知结构：{structure!r}")
    tail = de_tail_bound(structure)  # 保守上界：ρ_X(k) = q_k·g(.5) ≤ q_k
    total = tail + total_quad_err
    if total > DE_TOTAL_TOL:
        raise RuntimeError(f"DE 总绝对误差预算超限：{total:.3e} > {DE_TOTAL_TOL:.0e}")
    return {"de": de, "quad_max_abs_err": quad_err, "tail_bound": tail,
            "total_abs_err_bound": total, "quad_nodes": quad_nodes,
            "quad_orders": quad_orders,
            "err_account": {
                "order_diff_max": quad_err,        # 加阶差 |I_2n−I_n| 的最大值
                "propagation": total_quad_err,     # 误差传播入 DE 的总量
                "rounding": "fsum（精确舍入求和：序列与中心化协方差组合）",
                "truncation_tail": tail,           # 截尾（滞后 300 的保守尾界）
                "total": total,
                "budget": DE_TOTAL_TOL,
            }}
