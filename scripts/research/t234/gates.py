"""T234 纯合成预研：误报门、检出门与可用率记账（方案 v4 §4.1、§4.2、§4.7）。

两段误报门（可执行分支，§4.1）：
- 首段（n₁=500）：`k₁ > .05·n₁_test` → FAIL_point；`CP95上界(k₁; n₁_test) ≤
  5%` → 直接通过；其余 → 追加 500（只一次、不再扩）。全数可检特例：
  0–16 通过 / 17–25 追加 / ≥26 FAIL_point。
- 终局（合计 1,000）：`k > .05·n_test` → FAIL_point；点估计 ≤ 5% 而 CP95
  上界 > 5% → FAIL_CP；其余 → 通过。全数可检特例：≤38 / 39–50 / ≥51。
  部分可检每次按实际可检数求界（可检 400：0–12/13–20/≥21；可检 780：
  0–28/29–39/≥40）。
- 真误报恰为 5% 时两段最终通过率 = 6.34012615%（精确二项复算）。
- FAIL_point 与 FAIL_CP 分开记账；可检为零写 NA；S-3/S-4 无追加路径。

检出（§4.2）：正对照主分母固定 200；50% 门 = CP95 下界 ≥ 50% ⇔ ≥ 113/200
（113 → 50.44%、112 → 49.94%）；80% 只报线 ≥ 170/200（80.21%/79.66%）；
行 1 过检 WARN：检出 ≥ 56/200（尾概率 .03956，55 次 .05545）；必须行功效
不足 → FAIL_power；capacity_insufficient 仍进主分母。

可用率（§4.7）：结构与容量原因可同时留痕、算不可用率取并集；必验档不可检
> 20% → 至少 WARN 且不得签 PASS——用独立签出字段 signout 表示，与统计
判定并存。

D2（§0.1）：任一必验 D2 条件失败 → 该条件和"覆盖全部所列结构"的主张均
不通过。

只用标准库（lgamma 精确二项，无 scipy）。
"""
from __future__ import annotations

import math

ALPHA = 0.05
STAGE1_N = 500
FINAL_N = 1000
POS_N = 200
DETECT_MUST_CP = 0.50
DETECT_REPORT_CP = 0.80
OVERDETECT_P0 = 0.2247903453  # P{Bin(65,.05)≥5}，冻结 S-6 日历的解析上界
OVERDETECT_WARN_K = 56
AVAILABILITY_LIMIT = 0.20

# §4.7 的 warns 词表（评审 S1 对齐；越表即抛错）
WARN_VOCABULARY = {"untestable_over_20pct", "capacity", "availability",
                   "overdetect"}


# ---------------------------------------------------------------- 精确二项


def _log_pmf(i: int, n: int, p: float) -> float:
    return (math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + i * math.log(p) + (n - i) * math.log1p(-p))


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X ≤ k)，X ~ Bin(n, p)；整数计数、lgamma 精确复算。"""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    total = 0.0
    for i in range(0, k + 1):
        total += math.exp(_log_pmf(i, n, p))
    return min(1.0, total)


def binom_pmf(k: int, n: int, p: float) -> float:
    if not 0 <= k <= n:
        return 0.0
    return math.exp(_log_pmf(k, n, p))


def binom_ge(k: int, n: int, p: float) -> float:
    """P(X ≥ k)。"""
    if k <= 0:
        return 1.0
    return 1.0 - binom_cdf(k - 1, n, p)


def cp95_upper(k: int, n: int) -> float:
    """单侧 95% CP 上界：p_up 使 P(X ≤ k | p_up) = .05（单调，二分）。"""
    if k >= n:
        return 1.0
    lo, hi = 1e-12, 1.0 - 1e-12
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if binom_cdf(k, n, mid) > ALPHA:
            lo = mid
        else:
            hi = mid
    return hi


def cp95_lower(k: int, n: int) -> float:
    """单侧 95% CP 下界：p_low 使 P(X ≥ k | p_low) = .05；经补集恒等式
    p_low = 1 − cp95_upper(n−k, n)（单调、唯一根）。"""
    if k <= 0:
        return 0.0
    return 1.0 - cp95_upper(n - k, n)


# ---------------------------------------------------------------- 两段误报门


def stage1_decision(k1: int, n1_test: int) -> str:
    """首段判定：pass / extend / fail_point / na（可检为零）。"""
    if n1_test <= 0:
        return "na"
    if cp95_upper(k1, n1_test) <= ALPHA:
        return "pass"
    if k1 > ALPHA * n1_test:
        return "fail_point"
    return "extend"


def final_decision(k: int, n_test: int) -> str:
    """终局判定：pass / fail_cp / fail_point / na（可检为零）。"""
    if n_test <= 0:
        return "na"
    if k > ALPHA * n_test:
        return "fail_point"
    if cp95_upper(k, n_test) > ALPHA:
        return "fail_cp"
    return "pass"


def max_k_with_cp95_upper_le(n: int, alpha: float = ALPHA) -> int:
    """最大的 k 使 CP95 上界 ≤ α：等价于 P(Bin(n, α) ≤ k) ≤ α 的最大 k
    （一次 pmf 累加扫描，避免逐 k 二分）。"""
    total = 0.0
    kmax = -1
    for i in range(n + 1):
        total += binom_pmf(i, n, alpha)
        if total <= alpha:
            kmax = i
        else:
            break
    return max(kmax, 0)


def two_stage_pass_prob_at_alpha(n1: int = STAGE1_N, n_total: int = FINAL_N,
                                 alpha: float = ALPHA) -> float:
    """真误报恰为 α 时按两段规则最终通过的概率：
    P(k₁ ≤ c₁) + Σ_{c₁<k₁≤α·n₁} P(k₁)·P(Bin(n_total−n₁, α) ≤ c_total − k₁)。"""
    c1 = max_k_with_cp95_upper_le(n1, alpha)
    c_total = max_k_with_cp95_upper_le(n_total, alpha)
    e1 = math.floor(alpha * n1 + 1e-9)  # 点估计门内（k₁ ≤ α·n₁）才允许追加
    total = binom_cdf(c1, n1, alpha)
    for k1 in range(c1 + 1, e1 + 1):
        total += binom_pmf(k1, n1, alpha) * binom_cdf(c_total - k1, n_total - n1, alpha)
    return total


# ---------------------------------------------------------------- 检出门


def detect_cp95_lower(k: int, n: int = POS_N) -> float:
    return cp95_lower(k, n)


def detect_must_pass(k: int, n: int = POS_N) -> bool:
    """锚点资格：CP95 下界 ≥ 50%（≥ 113/200）。"""
    return detect_cp95_lower(k, n) >= DETECT_MUST_CP


def detect_report80(k: int, n: int = POS_N) -> bool:
    """80% 锚点只报线（≥ 170/200）；不作门。"""
    return detect_cp95_lower(k, n) >= DETECT_REPORT_CP


def overdetect_tail_prob(k: int) -> float:
    """P{Bin(200, .2247903453) ≥ k}——行 1 对已知上界的过检尾概率。"""
    return binom_ge(k, POS_N, OVERDETECT_P0)


def overdetect_warn(k: int) -> bool:
    return k >= OVERDETECT_WARN_K


def positive_report(reps: list, planned_n: int | None = None,
                    role: str = "must", expected_reps: int = POS_N,
                    m_min: int = 5) -> dict:
    """正对照（或正族）检出的两种分母与独立签出（审核①裁决第 3 项）。

    reps 元素（每 rep 一条，按 rep 编号升序）：
      {"h1_rejected": bool,   # 植入条目（h1）本次是否被完整 Holm 拒绝
       "h1_retained": int,    # h1 的实际主分析留对数（目标容量判据）
       "m_nz": int,           # h1 的非零月数
       可带显式 "not_testable_struct"（族级可检性，审核①裁决第 2 项）}

    - **目标容量按 h1 的实际留对数判**（planned_n）；各 rep 留对数照录
      （h1_retained 列表）。
    - **容量不足而 h1 实际被拒**：原始拒绝保留——detect_all 分子计 1、
      detect_testable 分子计 0（可检分母不含容量/结构不可检 rep，§4.2）。
    - detect_all / detect_testable 各报整数分子、分母及自己的 CP 端点
      （资格查 detect_all 的 lo）。
    - **独立 signout 字段**：必验档 S∪C 严格 > 20% → blocked_availability
      + WARN（恰 20% 不触发）。
    - 完成度：n_total != expected_reps → verdict **INCOMPLETE**（主分母
      固定 200，缺 rep 不缩减分母、不得提前 PASS——审核①裁决第 4 项）。
    - role="must" 查 50% 单侧 CP 下界（≥ 113/200）；其余 role 不作门
      （verdict "not_gated"，评审 S5）。
    """
    n_total = len(reps)
    # 越界先拦截（审核①二轮第 6 项）：rep 数超出主分母即非法输入，
    # 不得以 max(n_total, expected) 把主分母写成 201
    if n_total > expected_reps:
        raise ValueError(
            f"rep 数 {n_total} 超出主分母 {expected_reps}（越界）——先核"
            "阶段键集与分片合并，再送正端记账")
    struct = [bool(r["not_testable_struct"]) if "not_testable_struct" in r
              else max(0, int(r.get("m_nz", 0))) < m_min for r in reps]
    capacity = [planned_n is not None
                and int(r.get("h1_retained", 0)) < planned_n for r in reps]
    rejected = [bool(r.get("h1_rejected", False)) for r in reps]
    union = [s or c for s, c in zip(struct, capacity)]
    testable = [not u for u in union]
    n_struct, n_capacity, n_union = sum(struct), sum(capacity), sum(union)
    n_testable = sum(testable)
    det_all = sum(rejected)
    det_test = sum(1 for r, t in zip(rejected, testable) if r and t)

    complete = n_total == expected_reps
    completion_rate = n_total / expected_reps  # 完成率单列（第 6 项）
    # 主分母固定 expected_reps（200）——缺 rep 不缩减分母（审核①裁决第 4 项）
    if complete:
        availability_rate = 1.0 - (n_union / expected_reps)
        unavailability = 1.0 - availability_rate
    else:
        # 未齐时不报可用率（NA）——避免把"100 个全不可用的已完成 rep"
        # 报成可用率 50% 一类的误导（审核①二轮第 6 项）；完成率单列
        availability_rate = None
        unavailability = None
    if n_total != expected_reps:
        verdict = "INCOMPLETE"  # 主分母不齐：缺 rep 不缩减分母、不得提前判
    elif role != "must":
        verdict = "not_gated"  # 只报行不作门（§4.7 role 契约）
    else:
        verdict = ("PASS" if detect_must_pass(det_all, expected_reps)
                   else "FAIL_power")
    warns: list[str] = []
    signout = "allowed"
    if role == "power_insufficient" and complete:
        # 行 1 的过检 WARN（审核①二轮第 2 项接线）：针对已知上界
        # .2247903453，200 次实测检出 ≥ 56 记 WARN（55 次尾概率 .05545）；
        # 该行不要求证明 50%，verdict 恒为 not_gated
        if overdetect_warn(det_all):
            warns.append("overdetect")
    if complete and must_like(role) and unavailability > AVAILABILITY_LIMIT:
        warns.append("untestable_over_20pct")
        warns.append("availability")
        signout = "blocked_availability"
    if n_capacity:
        warns.append("capacity")
    if not set(warns) <= WARN_VOCABULARY:
        raise ValueError(f"warns 越出 §4.7 词表："
                         f"{sorted(set(warns) - WARN_VOCABULARY)}")
    return {
        "n_total": n_total, "expected_reps": expected_reps,
        "complete": complete, "completion_rate": completion_rate,
        "n_testable": n_testable,
        "n_untestable_struct": n_struct,
        "n_untestable_capacity": n_capacity,
        "n_untestable_union": n_union,
        "availability_rate": availability_rate,  # 可用率（未齐时 NA、完成率单列）
        "h1_retained": [int(r.get("h1_retained", 0)) for r in reps],  # 照录
        "detect_all": _rate(det_all, expected_reps),  # 主分母固定 200
        "detect_testable": _rate(det_test, n_testable),
        "detected_all": det_all, "detected_testable": det_test,
        "role": role,
        "verdict": verdict,
        "signout": signout,
        "warns": sorted(set(warns)),
    }


def must_like(role: str) -> bool:
    """必验档（50% 资格门与可用率阻签适用于 must 行）。"""
    return role == "must"


def detect_report80_hi(k: int, n: int = POS_N) -> float:
    """检出计数自己的 CP95 上界（num/den/lo/hi 四元组的 hi；资格查 lo）。"""
    return cp95_upper(k, n)


# ---------------------------------------------------------------- 误报报告与可用率


def _rate(num: int, den: int) -> dict | None:
    if den <= 0:
        return None  # 可检数为零写 NA
    return {"num": num, "den": den, "lo": cp95_lower(num, den),
            "hi": cp95_upper(num, den)}


def false_positive_report(reps: list, m_min: int, must_verify: bool = False,
                          stage1_n: int = STAGE1_N,
                          rep_keys: list | None = None) -> dict:
    """负对照（或 Holm 族）一次误报记账：两种分母各带整数分子/分母与自己的
    CP 端点；结构（m_nz < m_min）与容量原因分列、可同时留痕、算不可用率取
    并集；两段升级按预写规则（首段 → 追加一次 → 终局）。

    **全域签出顺序（审核①二轮第 1 项 + 评审 F7）**：先核阶段与完整 rep
    键集，再判统计终局——`rep_keys` 给出时，合法完整集只有首段预定的
    `0…stage1_n−1` 与追加后的 `0…2·stage1_n−1` 两种；越界、缺键、重复、
    **与传入 records 的键集不一致**（如 500 条 records 声明 1,000 键——
    声称的数据未提供），或升级史不一致（首段 pass 却有 1,000 键）先拦截
    为 `INCOMPLETE`（附 `completion_reason`），**不做任何统计终局判定**
    ——不完整的 1 个误报 rep 不得提前 `FAIL_point`（补齐后 `1/500` 应
    通过）。无 `rep_keys` 时按 rep 数量核（只认 `stage1_n` 与
    `2·stage1_n` 两个完整数）。

    reps 元素：{"rejected": bool, "m_nz": int, "capacity_insufficient": bool}；
    可带显式 "not_testable_struct"——**族级可检性**由 runner 按审核①裁决第 2 项
    （各条实际 m_nz 的几何最小 p 向量预演）判定，显式字段优先；单条情景无
    显式字段时按 m_nz < m_min 现算（族的拒绝能力不能由单个 m_nz 判定）。

    **rep 序契约（评审 S4）**：`reps` 必须按 rep 编号**升序**排列——首段判定
    取前 `stage1_n` 个（= rep 0…499），其余为追加段；调用方（runner 的分片
    合并产物）保证升序。"""
    n_total = len(reps)
    struct = [bool(r["not_testable_struct"]) if "not_testable_struct" in r
              else max(0, int(r.get("m_nz", 0))) < m_min for r in reps]
    capacity = [bool(r.get("capacity_insufficient", False)) for r in reps]
    rejected = [bool(r.get("rejected", False)) for r in reps]
    n_struct = sum(struct)
    n_capacity = sum(capacity)
    union = [s or c for s, c in zip(struct, capacity)]
    n_union = sum(union)
    testable = [not u for u in union]
    n_testable = sum(testable)
    k_all = sum(rejected)
    k_test = sum(1 for r, t in zip(rejected, testable) if r and t)

    # 两段升级：首段取前 stage1_n 个 rep 的可检子集
    head = reps[:min(n_total, stage1_n)]
    head_struct = struct[:len(head)]
    head_capacity = capacity[:len(head)]
    head_rejected = rejected[:len(head)]
    n1_test = sum(1 for s, c in zip(head_struct, head_capacity) if not (s or c))
    k1 = sum(1 for r, s, c in zip(head_rejected, head_struct, head_capacity)
             if r and not (s or c))
    d1 = stage1_decision(k1, n1_test)
    warns: list[str] = []
    appended = False
    # 第一道：阶段与完整 rep 键集（审核①二轮第 1 项）——先于任何统计终局
    completion_reason = None
    if rep_keys is not None:
        keys = sorted(int(k) for k in rep_keys)
        if len(keys) != len(set(keys)):
            # 第1项（审核①四轮）：去重用**整数键**——[0, "0", 2, 3, …] 的
            # 原始键有 500 个、整数键只有 499 个，须判 duplicate_rep_keys
            completion_reason = "duplicate_rep_keys"
        elif len(rep_keys) != len(reps):
            # F7（评审第三轮）：rep_keys 与传入 records 的键集一致性——
            # 声称的数据未提供（如 500 条 records 声明 1,000 键）先拦截，
            # 不做任何统计终局
            completion_reason = "rep_keys_mismatch_records"
        elif keys == list(range(stage1_n)):
            pass  # 完整首段
        elif keys == list(range(stage1_n * 2)):
            pass  # 完整追加后
        else:
            completion_reason = "rep_keys_not_a_full_stage"
    elif n_total not in (stage1_n, stage1_n * 2):
        completion_reason = "rep_count_not_a_full_stage"
    if completion_reason is not None:
        verdict = "INCOMPLETE"  # 先拦截：不完整的样本不做任何统计终局
    elif d1 == "na":
        verdict = "NA_struct" if n_struct == n_total else "NA_capacity"
    elif d1 == "pass":
        appended = False
        if rep_keys is not None and n_total == stage1_n * 2:
            # 首段 pass 却交 1,000 键：升级史与数据不一致
            completion_reason = "stage1_pass_with_full_stage2_keys"
            verdict = "INCOMPLETE"
        else:
            verdict = "PASS"
    elif d1 == "fail_point":
        appended = False
        if rep_keys is not None and n_total == stage1_n * 2:
            completion_reason = "stage1_fail_point_with_full_stage2_keys"
            verdict = "INCOMPLETE"
        else:
            verdict = "FAIL_point"
    else:  # extend → 终局（追加一次、不再扩）
        appended = True
        if n_total < stage1_n * 2:
            completion_reason = "stage2_reps_missing"
            verdict = "INCOMPLETE"  # 追加段未跑完：未完成的表示
        else:
            d2 = final_decision(k_test, n_testable)
            verdict = {"pass": "PASS", "fail_cp": "FAIL_CP",
                       "fail_point": "FAIL_point", "na": "NA_struct"}[d2]
    # 首段点门超限已由 verdict=FAIL_point 承载，不再另发 warn（评审 S1：
    # warns 词表对齐 §4.7 {untestable_over_20pct, capacity, availability,
    # overdetect}）

    # availability_rate 存**可用率**（1 − S∪C 不可用比例；审核①裁决第 4 项
    # 更正原"实存不可用比例"的命名）；必验档 S∪C 严格 > 20% → WARN 并
    # blocked_availability（恰为 20% 不触发）
    unavailability = (n_union / n_total) if n_total else 0.0
    availability_rate = 1.0 - unavailability
    if must_verify and unavailability > AVAILABILITY_LIMIT:
        warns.append("untestable_over_20pct")
        warns.append("availability")
        signout = "blocked_availability"
    else:
        signout = "allowed"
    if any(capacity):
        warns.append("capacity")
    if not set(warns) <= WARN_VOCABULARY:
        raise ValueError(f"warns 越出 §4.7 词表："
                         f"{sorted(set(warns) - WARN_VOCABULARY)}")
    return {
        "n_total": n_total, "n_testable": n_testable,
        "n_untestable_struct": n_struct, "n_untestable_capacity": n_capacity,
        "n_untestable_union": n_union,
        "availability_rate": availability_rate,
        "rate_all": _rate(k_all, n_total),
        "rate_testable": _rate(k_test, n_testable),
        "k_rejected_all": k_all, "k_rejected_testable": k_test,
        "completion_reason": completion_reason,
        "stage": 1 if not appended else 2,
        "stage1_decision": d1,
        "verdict": verdict,
        "signout": signout,
        "warns": sorted(set(warns)),
    }


# ---------------------------------------------------------------- D2 必验主张


# 必验 D2 条件（审核①二轮固定运行指令：16 个——8 个 N2、三个 b10 的
# neg-Holm、以及 P4、P6、P16、P20、P25）
D2_MUST_SET = frozenset({
    "N2-200-b3", "N2-200-b10", "N2-339-b3", "N2-339-b10",
    "N2-400-b3", "N2-400-b10", "N2-1000-b3", "N2-1000-b10",
    "H-200-b10", "H-1000-b10", "H12-1000-b10",
    "P4", "P6", "P16", "P20", "P25",
})


def d2_claim_ok(d2_results: dict) -> bool:
    """核齐必验集合的全域签出（审核①二轮第 1 项）：`d2_results` 的键必须
    **恰为** 16 个必验 D2 条件（`D2_MUST_SET`）——空表、部分行、多余行或
    字符串值一律返回假；每条为 dict 且同时满足完成度（`complete` 为真）、
    `verdict == "PASS"`、`signout == "allowed"`。"""
    if set(d2_results) != set(D2_MUST_SET):
        return False
    for v in d2_results.values():
        if not isinstance(v, dict):
            return False
        if not v.get("complete") or v.get("verdict") != "PASS"                 or v.get("signout") != "allowed":
            return False
    return True
