"""T236-d 判定与计量（研究侧参考实现；codex 2026-12-02 裁决 D128 的 Q3/Q4/Q6/Q7/Q8 落点）。

职责（且只有这些）：
- **判定与区间**：``C_all``（每重复先对全部冻结查询格取逻辑"全覆盖"
  ``all(L_c ≤ θ_c)``，再跨重复计率，含弃权重复）；``F``（分母 K4 的 null
  重复数、分子其中最终 ``enter_*`` 的重复数）；Clopper–Pearson 区间（每尾
  ε 显式传入，只收精确分数；门槛比较用**精确二项尾**的整数/分数算术——
  ``L_C ≥ p0 ⟺ P(X ≥ k | p0) ≤ ε``、``U_F ≤ p0 ⟺ P(X ≤ k | p0) ≤ ε``，
  无浮点容差）；K21 判定（点估计恰 `.80`/`.10` 均 WARN）；K22 汇总只对
  V2-A（E0 并列报告不进获准集合；original 的合法 NA 列出并说明分母）；
  原因计数复用 ``decision_v2.aggregate_counts``。
- **U2-fix 算术对账**：``D ∈ {200, 400, 800}`` 各用 b 的确定性六点分位
  夹具（``rep=0``）执行一次；``meanW``、``center``、``radius``、``guard``、
  ``lower`` 逐个比 binary64 的 8 字节、``selected_layer`` 精确比较字符串，
  差 1 ulp 即 ``K23Invalid`` 并停止。独立参考：较低点分位规则核配额、
  ``Fraction`` 精确均值（把**实际交给核的 binary64 收益**转为精确分数）、
  80 位 ``Decimal`` 对 ``ln(900)``/除法/平方根的上包络、出口定向取整；
  **不调用核私有函数**。期望值钉在裁决 Q4 的三行表（``U2_FIX_RULING_BITS``）。
- **U2-rand 诊断**：父格 ``N ∈ {400, 1600}`` 分报；逐重复实际 D 的均值/
  最小/最大、开放率与 CP95（每尾 `.025`）、``#{开放且真值达门}/reps``；
  分箱边值右闭：``D ≤ 180``、``(180,190]`` … ``(820,840]``、``D > 840``；
  每箱整数分母、开放数、CP95；非空零开放报 ``0/n`` 及区间，空箱 ``0/0、
  NA``；各箱分母与开放数分别加回该 N 总数。
- **披露与诊断**：U1（逐条件分角色：合格重复数、开放数、开放且
  ``θ_sel ≥ 3c_sel``、开放未达门、各最终弃权码整数数；两类开放计数之和 =
  开放数，原因计数之和 = 合格分母；预热单列，预热后必需特征故障 A0 入
  分母）；D1（``#{开放 ∧ L_sel ≤ θ_sel}/#{开放}``）；D2（``#{开放 ∧
  θ_sel ≥ 3c_sel}/#{开放}``，零开放 NA）；成本倍数 ``{1, 1.5, 2}`` 固定
  世界重算决策（倍数 1 复得主决定）；K6 `.10` 诊断（只报不判，不进 J，
  不得充作主 F 上界）。
- **K23**：越界、真值进入估计或决策、日 ID 冲突、非法非有限数、哈希或
  金丝雀失配、缺条件/必需格/重复号、重复 rep，均返回可定位的
  ``INVALID``（``K23Invalid``）并停止；留条件、角色、rep、格、期望与实得
  （哈希／金丝雀失配 = ``condition_key``/``rep`` 与调用方显式期望不符）。
- **决策级正／负控制**：``c=.05、θ=.10、L=.14 → A0``；同真值 ``L=.16``
  单一候选 ``enter_*`` 计作 U1"开放未达门"且不入 F 分母；固定报价只换
  计量真值，决定与原因码逐项相同；null 的确定性控制既构造零开放也构造
  一次误开验证 F 分子加一。

边界：真值只在计量端出现（θ 通过逐重复真值文件的访问器取，估计与决策
入口不接收）；E0 不参与 K22 获准集合；U3 只引用登记文件的
``analytic_NO_GO``，不实测重判（不做端点）；不跑矩阵（e 的职责）。
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from decimal import (Clamped, Context, Decimal, DecimalException,
                     DivisionByZero, FloatOperation, InvalidOperation, Overflow,
                     ROUND_CEILING, ROUND_HALF_EVEN, Subnormal, Underflow)
from fractions import Fraction

from mt5quant.prob.decision_v2 import TimepointTable, aggregate_counts, \
    decide_timepoint, trade_key

from scripts.research.t236 import adapter as ad
from scripts.research.t236 import generator as gen

_F = Fraction

# --------------------------------------------------------------- 常量

#: 预登记决策上下文的目录平手序（合成域显式输入）。
DEFAULT_TIE_ORDER = ("A1", "A2", "A3", "A4")

#: K14 基础块的九个查询格（白名单对 × 特征态；由冻结条件规格提供，
#: 禁止从已观察行或 ``TruthSet.cells`` 的十二格反推）。
REQUIRED_QUERY_CELLS: tuple[tuple[str, str, str], ...] = tuple(
    (pair[0], pair[1], feature)
    for pair in gen.WHITELIST_PAIRS for feature in gen.FEATURE_STATES)

#: K21 判定阈值（精确分数；点估计恰等按包含关系，无舍入容差）。
THRESHOLD_COVERAGE_LOWER = _F(19, 20)        # L_C ≥ .95 → PASS
THRESHOLD_COVERAGE_POINT = _F(4, 5)          # 点估计 < .80 → RED
THRESHOLD_FALSE_OPEN_UPPER = _F(1, 20)       # U_F ≤ .05 → PASS
THRESHOLD_FALSE_OPEN_POINT = _F(1, 10)       # 点估计 > .10 → RED

#: K20：original 角色判 F 的最少 null 重复数（恰为 100 开始判）。
ORIGINAL_F_MIN_NULL_REPS = 100

#: U2 夹具规模与 U2-rand 分箱（a v3 §3.2 第五份裁决冻结：右闭边、两端开尾）。
U2_FIX_DAYS = (200, 400, 800)
U2_RAND_PARENT_DAYS = (400, 1600)
U2_RAND_BIN_EDGES = (180, 190, 200, 210, 220, 760, 780, 800, 820, 840)
U2_RAND_BIN_LABELS = ("D<=180", "(180,190]", "(190,200]", "(200,210]",
                      "(210,220]", "(220,760]", "(760,780]", "(780,800]",
                      "(800,820]", "(820,840]", "D>840")
U2_RAND_CP95_TAIL = _F(1, 40)                # 双侧 95% → 每尾 .025

#: U2-fix 确定性六点分位样本的登记分布（a v3 §3.2 冻结：q(1/2)、R low；
#: 较低点并列规则）。独立参考用，不取自生成器内部。
_U2_FIX_POINTS = (
    (_F(-23, 20), "loss"), (_F(-19, 20), "loss"), (_F(0), "time"),
    (_F(1, 5), "time"), (_F(17, 10), "win"), (_F(21, 10), "win"))
_U2_FIX_PROBS = (_F(17, 80), _F(17, 80), _F(3, 80), _F(3, 80), _F(1, 4),
                 _F(1, 4))

#: 裁决 Q4 三行表的独立参考值（8 字节大端 hex 位串 + 层；期望值钉死在此，
#: 六量在测试中分别断言、两列合写的量分别比较）。
U2_FIX_RULING_BITS: dict[int, dict] = {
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


# --------------------------------------------------------------- K23

class K23Invalid(Exception):
    """可定位的 INVALID（K23 停止绊线）：留原因、条件、角色、rep、格、
    期望与实得。触发即停止，不因中期结果改预算/种子/清单。"""

    def __init__(self, reason, *, condition_key=None, role=None, rep=None,
                 cell=None, expected=None, actual=None, **extra):
        self.reason = reason
        self.condition_key = condition_key
        self.role = role
        self.rep = rep
        self.cell = cell
        self.expected = expected
        self.actual = actual
        self.extra = dict(extra)
        parts = [f"K23 INVALID[{reason}]"]
        if condition_key is not None:
            parts.append(f"condition={condition_key}")
        if role is not None:
            parts.append(f"role={role}")
        if rep is not None:
            parts.append(f"rep={rep}")
        if cell is not None:
            parts.append(f"cell={cell}")
        for name, value in extra.items():
            parts.append(f"{name}={value!r}")
        if expected is not None:
            parts.append(f"expected={expected!r}")
        if actual is not None:
            parts.append(f"actual={actual!r}")
        super().__init__(" ".join(parts))


def _bits_hex(value: float) -> str:
    """binary64 的 8 字节大端表示的 hex（位等判等用；±0 与差一 ulp 均不同）。"""
    return struct.pack(">d", value).hex()


# --------------------------------------------------------------- CP 与 K21

def _require_kn_eps(k, n, eps_tail) -> None:
    if isinstance(k, bool) or not isinstance(k, int) \
            or isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(
            f"k、n 须为整数（bool 拒绝），收到 ({k!r}, {n!r})")
    if not 0 <= k <= n:
        raise ValueError(f"须 0 ≤ k ≤ n，收到 ({k!r}, {n!r})")
    if isinstance(eps_tail, bool) or not isinstance(eps_tail, Fraction):
        raise TypeError(
            f"每尾 ε 须为精确分数 Fraction（显式传入，无浮点/缺省），"
            f"收到 {eps_tail!r}")
    if not 0 < eps_tail < 1:
        raise ValueError(f"每尾 ε 须在开区间 (0, 1) 内，收到 {eps_tail!r}")


def _require_p0(p0) -> None:
    if isinstance(p0, bool) or not isinstance(p0, Fraction):
        raise TypeError(f"门槛 p0 须为精确分数 Fraction，收到 {p0!r}")
    if not 0 <= p0 <= 1:
        raise ValueError(f"门槛 p0 须在 [0, 1] 内，收到 {p0!r}")


def binomial_tail_ge(k, n, p: Fraction) -> Fraction:
    """精确二项上尾 ``P(X ≥ k)` `（p 为精确分数；整数/分数算术）。"""
    if isinstance(p, bool) or not isinstance(p, Fraction):
        raise TypeError(f"p 须为精确分数 Fraction，收到 {p!r}")
    if not 0 <= p <= 1:
        raise ValueError(f"p 须在 [0, 1] 内，收到 {p!r}")
    if k > n:
        return _F(0)
    if k <= 0:
        return _F(1)
    if p == 0:
        return _F(0)
    if p == 1:
        return _F(1)
    q = 1 - p
    term = math.comb(n, k) * p ** k * q ** (n - k)
    total = term
    for j in range(k, n):                      # 逐项精确递推（无浮点）
        term = term * (n - j) * p / ((j + 1) * q)
        total += term
    return total


def binomial_tail_le(k, n, p: Fraction) -> Fraction:
    """精确二项下尾 ``P(X ≤ k)``。"""
    return _F(1) - binomial_tail_ge(k + 1, n, p)


def _solve_above(predicate, steps: int = 160) -> Fraction:
    """二分解 ``predicate(p)`` 在根之右为真的连续根（精确分数，宽 2^-steps）。"""
    lo, hi = _F(0), _F(1)
    for _ in range(steps):
        mid = (lo + hi) / 2
        if predicate(mid):
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def clopper_pearson(k, n, *, eps_tail) -> tuple[Fraction, Fraction]:
    """Clopper–Pearson 双侧区间（每尾 ε 显式传入）：下界解
    ``P(X ≥ k | p) = ε``、上界解 ``P(X ≤ k | p) = ε``；``k=0`` 下界 0、
    ``k=n`` 上界 1；零分母 ``ValueError``（由调用方记 NA）。返回精确分数
    近似（宽 ≤ 2^-160，仅供显示；门槛判定用 ``cp_lower_at_least``/
    ``cp_upper_at_most`` 的精确尾比较）。"""
    _require_kn_eps(k, n, eps_tail)
    if n == 0:
        raise ValueError("零分母（n=0）——由调用方记 NA，不设区间")
    lower = _F(0) if k == 0 else _solve_above(
        lambda p: binomial_tail_ge(k, n, p) > eps_tail)
    upper = _F(1) if k == n else _solve_above(
        lambda p: binomial_tail_le(k, n, p) < eps_tail)
    return (lower, upper)


def cp_lower_at_least(k, n, eps_tail, p0) -> bool:
    """``L_C ≥ p0`` 的**精确**判定 ⟺ ``P(X ≥ k | p0) ≤ ε``（含恰等：
    等号时下界恰为 p0）。"""
    _require_kn_eps(k, n, eps_tail)
    _require_p0(p0)
    return binomial_tail_ge(k, n, p0) <= eps_tail


def cp_upper_at_most(k, n, eps_tail, p0) -> bool:
    """``U_F ≤ p0`` 的**精确**判定 ⟺ ``P(X ≤ k | p0) ≤ ε``（含恰等）。"""
    _require_kn_eps(k, n, eps_tail)
    _require_p0(p0)
    return binomial_tail_le(k, n, p0) <= eps_tail


def k21_coverage_verdict(k, n, *, eps_tail) -> str:
    """K21 覆盖判定：PASS 当 ``L_C ≥ .95``；RED 当点估计 ``< .80``；
    其余 WARN（点估计恰 `.80` 为 WARN）。整数重复计数、精确比较。"""
    _require_kn_eps(k, n, eps_tail)
    if n == 0:
        raise ValueError("零分母（n=0）——由调用方记 NA")
    if cp_lower_at_least(k, n, eps_tail, THRESHOLD_COVERAGE_LOWER):
        return "PASS"
    if _F(k, n) < THRESHOLD_COVERAGE_POINT:
        return "RED"
    return "WARN"


def k21_f_verdict(k, n, *, eps_tail) -> str:
    """K21 误开判定：PASS 当 ``U_F ≤ .05``；RED 当点估计 ``> .10``；
    其余 WARN（点估计恰 `.10` 为 WARN）。"""
    _require_kn_eps(k, n, eps_tail)
    if n == 0:
        raise ValueError("零分母（n=0）——由调用方记 NA")
    if cp_upper_at_most(k, n, eps_tail, THRESHOLD_FALSE_OPEN_UPPER):
        return "PASS"
    if _F(k, n) > THRESHOLD_FALSE_OPEN_POINT:
        return "RED"
    return "WARN"


# --------------------------------------------------------------- U2-fix

def _u2_fix_condition(days: int):
    return gen.make_condition(block="u2_fix", role="original", n_days=days,
                              b=_F(1, 2))


def u2_fix_reference_quotas(days: int) -> tuple[int, ...]:
    """较低点分位规则的逐点配额（独立参考）：逐 i 数
    ``u_i = (2i−1)/(2D) ≤ cum_k``（精确分数比较，落在累积边界归较低点），
    差分得逐点配额。"""
    if isinstance(days, bool) or type(days) is not int or days < 1:
        raise ValueError(f"days 须为正整数，收到 {days!r}")
    counts = []
    cumulative = _F(0)
    for prob in _U2_FIX_PROBS:
        cumulative += prob
        count = sum(1 for i in range(1, days + 1)
                    if _F(2 * i - 1, 2 * days) <= cumulative)
        counts.append(count)
    quotas = [counts[0]]
    quotas.extend(counts[i] - counts[i - 1] for i in range(1, len(counts)))
    return tuple(quotas)


def _reference_radius_upper(width: Fraction, days: int) -> Fraction:
    """80 位 Decimal 上包络：``next_plus(ln 900)`` → 除以 ``2D``（向上取整）
    → ``next_plus(√t)`` → 乘支持宽度（独立复写冻结公式
    ``h = (b−a)·√(ln 900 / (2D))`` 的定向封装；不调用核私有函数）。"""
    context = Context(
        prec=80, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
        capitals=1, clamp=0, flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow, Underflow,
               Subnormal, Clamped, FloatOperation],
    )
    try:
        ell_up = context.next_plus(context.ln(Decimal(900)))
        quotient = _F(ell_up) / (2 * days)
        context.rounding = ROUND_CEILING
        t = context.divide(Decimal(quotient.numerator),
                           Decimal(quotient.denominator))
        context.rounding = ROUND_HALF_EVEN
        s_up = context.next_plus(context.sqrt(t))
        if not s_up.is_finite():
            raise ValueError("radius enclosure is not finite")
        return _F(s_up) * width
    except (DecimalException, OverflowError) as exc:
        raise ValueError("cannot compute the fixed Decimal radius enclosure") \
            from exc


def _directed_float(value: Fraction, *, upward: bool) -> float:
    """精确有理数 → binary64 定向取整（出口一次；不足则退/进一 ulp）。"""
    result = float(value)
    exact = Fraction.from_float(result)
    if (upward and exact < value) or (not upward and exact > value):
        result = math.nextafter(result, math.inf if upward else -math.inf)
    return result


def _reference_six(plan_rows, support_map: dict, days: int) -> dict:
    """U2-fix 六量的独立参考值：``Fraction`` 精确均值（把实际交给核的
    binary64 收益转精确分数）、80 位 Decimal 半径上包络、出口定向取整。"""
    if not plan_rows:
        raise K23Invalid("u2_fixture_empty", actual="夹具无行")
    values = [Fraction(row.gross_r) for row in plan_rows]     # binary64 精确化
    mean_w = sum(values, _F(0)) / days
    counts = {"win": 0, "loss": 0, "time": 0}
    sums = {name: _F(0) for name in counts}
    for row in plan_rows:
        counts[row.outcome] += 1
        sums[row.outcome] += Fraction(row.gross_r)
    # 夹具只放该查询格：池、父格与格层重合（可见日 = 计划日 = D），核的
    # cell/parent 公式在这里精确化为：center = Σ(s_o + 100·v_o)/(D+100)。
    visible = days
    center = sum((sums[name] + 100 * (sums[name] / visible))
                 for name in counts) / (visible + 100)
    a = min(_F(lo) for lo, _ in support_map.values())
    b = max(_F(hi) for _, hi in support_map.values())
    h_up = _reference_radius_upper(b - a, days)
    guard_exact = max(a, mean_w - h_up)
    lower_exact = max(a, center - abs(center - mean_w) - h_up)
    layer = "cell" if visible >= 100 else "action"
    return {
        "bits": {
            "mean_w": _bits_hex(float(mean_w)),
            "center": _bits_hex(float(center)),
            "radius": _bits_hex(_directed_float(h_up, upward=True)),
            "guard": _bits_hex(_directed_float(guard_exact, upward=False)),
            "lower": _bits_hex(_directed_float(lower_exact, upward=False)),
        },
        "layer": layer,
        "mean_w_exact": mean_w,
        "center_exact": center,
        "support_a": a,
    }


def compare_six_bits(actual: dict, expected: dict, **location) -> None:
    """五量逐个比 8 字节位串、``selected_layer`` 精确比较字符串；差 1 ulp
    即 ``K23Invalid``（可定位，停止）。"""
    for name in ("mean_w", "center", "radius", "guard", "lower"):
        if actual[name] != expected[name]:
            raise K23Invalid("six_quantity_mismatch", cell=name,
                             expected=expected[name], actual=actual[name],
                             **location)
    if actual.get("layer") is not None and expected.get("layer") is not None \
            and actual["layer"] != expected["layer"]:
        raise K23Invalid("layer_mismatch", cell="selected_layer",
                         expected=expected["layer"], actual=actual["layer"],
                         **location)


def u2_fix_reconciliation(days=U2_FIX_DAYS) -> list[dict]:
    """U2-fix 算术对账：每个 D 用 ``S1:A1/f0`` 的确定性夹具（``rep=0``）
    执行一次；配额三重核对（独立较低点规则 / 生成器 / 实际样本逐点计数）；
    六量三向逐位比较（核 vs 裁决表、独立参考 vs 裁决表、核 vs 独立参考）；
    层精确比较；三个确定性样本另经**真实决策入口**取得 A0。任一不符即
    ``K23Invalid`` 并停止（这是实现与纸面的对账，不是统计结论）。"""
    records = []
    for d in days:
        if isinstance(d, bool) or type(d) is not int:
            raise TypeError(f"D 须为整数，收到 {d!r}")
        condition = _u2_fix_condition(d)
        sample = gen.generate(condition, 0).sample           # rep=0 入账
        check_sample_canary(sample, expected_condition_key=condition.key(),
                            expected_rep=0)
        result = estimate_for_metering(sample, query=("S1", "A1", "f0"))
        plan_rows = ad.rows_to_plan_rows(sample.rows)
        quotas_reference = u2_fix_reference_quotas(d)
        quotas_generator = gen.u2_fix_quotas(d)
        tally: dict[tuple[float, str], int] = {}
        for row in sample.rows:
            key = (row.gross_r, row.outcome)
            tally[key] = tally.get(key, 0) + 1
        expected_points = [(float(value), outcome)
                           for value, outcome in _U2_FIX_POINTS]
        quotas_sample = tuple(tally.get(point, 0)
                              for point in expected_points)
        if quotas_reference != quotas_generator \
                or quotas_sample != quotas_reference \
                or sum(quotas_sample) != len(sample.rows):
            raise K23Invalid("u2_quota_mismatch", condition_key=condition.key(),
                             rep=0, expected=quotas_reference,
                             actual=(quotas_generator, quotas_sample))
        reference = _reference_six(plan_rows, ad.support_mapping(sample.support),
                                   d)
        kernel_bits = {
            "mean_w": _bits_hex(result.mean_w),
            "center": _bits_hex(result.center),
            "radius": _bits_hex(result.radius),
            "guard": _bits_hex(result.guard),
            "lower": _bits_hex(result.lower),
        }
        ruling = U2_FIX_RULING_BITS[d]
        compare_six_bits(kernel_bits, ruling, d=d, source="kernel-vs-ruling")
        compare_six_bits(reference["bits"], ruling, d=d,
                         source="reference-vs-ruling")
        compare_six_bits(kernel_bits, reference["bits"], d=d,
                         source="kernel-vs-reference")
        if result.selected_layer != ruling["layer"] \
                or reference["layer"] != ruling["layer"]:
            raise K23Invalid("layer_mismatch", cell="selected_layer", d=d,
                             expected=ruling["layer"],
                             actual=(result.selected_layer, reference["layer"]))
        quote = ad.v2a_quote(result, situation="S1", action="A1",
                             feature="f0",
                             trade_key=_synthetic_key(("S1", "A1", "f0")))
        table = decide_timepoint([quote], tie_order=DEFAULT_TIE_ORDER)
        records.append({
            "d": d,
            "condition_key": condition.key(),
            "quotas_reference": quotas_reference,
            "quotas_generator": quotas_generator,
            "quotas_sample": quotas_sample,
            "kernel_bits": kernel_bits,
            "reference_bits": reference["bits"],
            "kernel_layer": result.selected_layer,
            "reference_layer": reference["layer"],
            "target_days": result.target_days,
            "visible_days": result.cell.visible_days,
            "match": True,
            "decision": table.final_decision,
            "decision_reason": table.final_reason,
            "mean_w_exact": reference["mean_w_exact"],
            "center_exact": reference["center_exact"],
            "support_a": reference["support_a"],
            "exported_radius": result.radius,
        })
    return records


def u2_fix_reference_lower_from_exported_radius(record: dict) -> float:
    """裁决给的 1 ulp 反例：用**已导出的** ``radius``（而非内部 h_up）回代
    下界表达式并向下定向取整——``D=400`` 时恰比核的 ``lower`` 低 1 ulp。"""
    radius_exact = Fraction(record["exported_radius"])
    center = record["center_exact"]
    mean_w = record["mean_w_exact"]
    lower_exact = max(record["support_a"],
                      center - abs(center - mean_w) - radius_exact)
    return _directed_float(lower_exact, upward=False)


# --------------------------------------------------------------- U2-rand

@dataclass(frozen=True)
class U2RandRep:
    """U2-rand 的逐重复记录：实际 D、是否开放、开放且真值达门。"""

    rep: int
    d: int
    open: bool
    truth_gate: bool

    def __post_init__(self):
        for name in ("rep", "d"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) \
                    or value < 0:
                raise ValueError(f"{name} 须为非负整数，收到 {value!r}")
        if not isinstance(self.open, bool) or not isinstance(self.truth_gate,
                                                             bool):
            raise TypeError("open、truth_gate 须为 bool")


def u2_rand_bin(d) -> int:
    """右闭箱序（边值冻结：``≤180``、``(180,190]`` … ``(820,840]``、
    ``>840`` 两端开尾）；恰在边值入右侧以该边为右端点的箱。"""
    if isinstance(d, bool) or not isinstance(d, int) or d < 0:
        raise ValueError(f"D 须为非负整数，收到 {d!r}")
    if d <= U2_RAND_BIN_EDGES[0]:
        return 0
    for index in range(1, len(U2_RAND_BIN_EDGES)):
        if d <= U2_RAND_BIN_EDGES[index]:
            return index
    return len(U2_RAND_BIN_EDGES)


def u2_rand_report(reps_by_n) -> dict:
    """按父格 N 分报：实际 D 的均值/最小/最大、开放率与 CP95（每尾 .025）、
    ``#{开放且真值达门}/reps``、11 个右闭箱的整数分母/开放数/CP95
    （空箱 ``0/0、NA``；各箱分母与开放数分别加回该 N 总数）。"""
    if not isinstance(reps_by_n, dict):
        raise TypeError(f"reps_by_n 须为 {U2_RAND_PARENT_DAYS} → 记录序列的映射")
    report = {}
    for n_days, reps in reps_by_n.items():
        reps = tuple(reps)
        check_reps_unique([m.rep for m in reps],
                          condition_key=f"u2-rand-N{n_days}")
        if not reps:
            raise ValueError(f"N={n_days!r} 的重复记录为空")
        ds = [m.d for m in reps]
        opens = sum(1 for m in reps if m.open)
        gated = sum(1 for m in reps if m.open and m.truth_gate)
        total = len(reps)
        bins = []
        for index, label in enumerate(U2_RAND_BIN_LABELS):
            members = [m for m in reps if u2_rand_bin(m.d) == index]
            denominator = len(members)
            bin_opens = sum(1 for m in members if m.open)
            cp95 = None if denominator == 0 else clopper_pearson(
                bin_opens, denominator, eps_tail=U2_RAND_CP95_TAIL)
            bins.append({"label": label, "denominator": denominator,
                         "opens": bin_opens, "cp95": cp95})
        report[n_days] = {
            "reps": total,
            "d_mean": sum(ds) / total,
            "d_min": min(ds),
            "d_max": max(ds),
            "opens": opens,
            "open_rate": _F(opens, total),
            "cp95": clopper_pearson(opens, total, eps_tail=U2_RAND_CP95_TAIL),
            "truth_gate_opens": gated,
            "truth_gate_rate": _F(gated, total),
            "bins": bins,
        }
    return report


def u2_rand_measurements(condition, reps, *, draw="sample-A") -> list[U2RandRep]:
    """U2-rand 的逐重复测量：``S1:A1/f0`` 单一做多候选（训练样本保留原
    建池行），每重复取该查询格实际 ``target_days``，经真实决策入口判开放，
    真值达门取该格真值 ``θ_sel ≥ 3c_sel``（计量端专用）。"""
    check_reps_unique(list(reps), condition_key=condition.key())
    measurements = []
    for rep in reps:
        bundle = gen.generate(condition, rep, draw=draw)
        sample = bundle.sample
        check_sample_canary(sample, expected_condition_key=condition.key(),
                            expected_rep=rep)
        result = estimate_for_metering(sample, query=("S1", "A1", "f0"))
        quote = ad.v2a_quote(result, situation="S1", action="A1",
                             feature="f0",
                             trade_key=_synthetic_key(("S1", "A1", "f0")))
        table = decide_timepoint([quote], tie_order=DEFAULT_TIE_ORDER)
        opened = table.final_decision.startswith("enter_")
        truth = bundle.truth
        theta = truth.cell(("S1", "A1"), "f0").theta
        three_c = 3 * truth.cost(("S1", "A1"))
        measurements.append(U2RandRep(
            rep=rep, d=result.target_days, open=opened,
            truth_gate=bool(opened and theta >= three_c)))
    return measurements


# --------------------------------------------------------------- C_all / F

def check_reps_unique(reps, *, condition_key=None) -> tuple:
    """重复 rep → ``K23Invalid``（可定位；bool 与非整数 rep 也拒）。"""
    seen = set()
    for rep in reps:
        if isinstance(rep, bool) or not isinstance(rep, int):
            raise K23Invalid("rep_type", condition_key=condition_key,
                             actual=repr(rep))
        if rep in seen:
            raise K23Invalid("duplicate_rep", condition_key=condition_key,
                             rep=rep, expected="每重复号恰一次", actual="重复")
        seen.add(rep)
    return tuple(seen)


def check_sample_canary(sample, *, expected_condition_key, expected_rep) -> None:
    """哈希／金丝雀核对：样本的 ``condition_key`` 与 ``rep`` 必须与调用方
    显式传入的期望一致；真值载体类型直接拒收。"""
    if isinstance(sample, (gen.DrawBundle, gen.TruthSet, gen.CellTruth)):
        raise K23Invalid("truth_type", actual=type(sample).__name__)
    if not isinstance(sample, gen.EstimatorSample):
        raise K23Invalid("sample_type", actual=type(sample).__name__)
    if sample.condition_key != expected_condition_key:
        raise K23Invalid("hash_mismatch", expected=expected_condition_key,
                         actual=sample.condition_key, rep=sample.rep)
    if sample.rep != expected_rep:
        raise K23Invalid("canary_mismatch", expected=expected_rep,
                         actual=sample.rep,
                         condition_key=sample.condition_key)


def estimate_for_metering(sample, *, query):
    """计量端的估计入口：拒收真值载体；核/适配器的拒绝（越界、非有限、
    日 ID 特征冲突等）包装为可定位的 ``K23Invalid``（留条件、rep 与原文）。"""
    if isinstance(sample, (gen.DrawBundle, gen.TruthSet, gen.CellTruth)):
        raise K23Invalid("truth_type", actual=type(sample).__name__)
    try:
        return ad.estimate_sample(sample, query=query)
    except K23Invalid:
        raise
    except (TypeError, ValueError) as exc:
        raise K23Invalid("kernel_rejected", condition_key=sample.condition_key,
                         rep=sample.rep, actual=str(exc)) from exc


def check_coverage_cells(cells_present, *, condition_key=None, rep=None) -> None:
    """覆盖工件缺格/重复格 → ``K23Invalid``；白名单九格之外多格同拒
    （清单由冻结条件规格提供，不从观察行或真值全集反推）。"""
    seen = set()
    for cell in cells_present:
        normalized = tuple(cell)
        if normalized in seen:
            raise K23Invalid("duplicate_cell", cell=normalized,
                             condition_key=condition_key, rep=rep,
                             expected="每查询格恰一次", actual="重复格")
        seen.add(normalized)
    missing = [cell for cell in REQUIRED_QUERY_CELLS if cell not in seen]
    if missing:
        raise K23Invalid("missing_cell", cell=missing[0],
                         condition_key=condition_key, rep=rep,
                         expected=len(REQUIRED_QUERY_CELLS), actual=len(seen))
    extra = sorted(seen - set(REQUIRED_QUERY_CELLS))
    if extra:
        raise K23Invalid("extra_cell", cell=extra[0],
                         condition_key=condition_key, rep=rep,
                         expected=sorted(REQUIRED_QUERY_CELLS),
                         actual=sorted(seen))


def coverage_indicator(lowers, thetas, *, condition_key=None, rep=None) -> bool:
    """单重复的"全覆盖"指示：``all(L_c ≤ θ_c for c in 九格)``。``L`` 按其
    **精确 binary64 值**、θ 按精确分数比较（无浮点容差）；缺格/多格/重复格
    先经 ``check_coverage_cells`` 拒收。"""
    check_coverage_cells(list(lowers.keys()), condition_key=condition_key,
                         rep=rep)
    theta_keys = {tuple(cell) for cell in thetas}
    missing_theta = [cell for cell in REQUIRED_QUERY_CELLS
                     if cell not in theta_keys]
    if missing_theta:
        raise K23Invalid("missing_theta", cell=missing_theta[0],
                         condition_key=condition_key, rep=rep,
                         expected="九格各有解析真值 θ_c", actual="缺 θ")
    return all(_F(lowers[cell]) <= _F(thetas[cell])
               for cell in REQUIRED_QUERY_CELLS)


@dataclass(frozen=True)
class CoverageCount:
    """跨重复的全覆盖计数：k = ΣI_rep，n = 重复数（含弃权重复）。"""

    k: int
    n: int


def c_all_count(indicators) -> CoverageCount:
    values = list(indicators)
    for value in values:
        if not isinstance(value, bool):
            raise TypeError(f"覆盖指示须为 bool，收到 {value!r}")
    return CoverageCount(sum(1 for value in values if value), len(values))


@dataclass(frozen=True)
class FRatio:
    """误开率的整数分子分母：分母 = null 重复数，分子 = 其中最终
    ``enter_*`` 的重复数（双向同时过门但最终 A0，分子加零）。"""

    num: int
    den: int
    na: bool


def f_result(pairs, *, role) -> FRatio:
    """``F`` 的计数：``pairs`` 为（时点表, 该重复 ``TruthSet.is_null``）序列；
    null 角色须核全部重复属 null（否则 ``K23Invalid``）；original 角色
    ``null_reps < 100`` 记 NA（恰为 100 开始判）。"""
    if role not in ("original", "null"):
        raise ValueError(f"role 须为 original/null，收到 {role!r}")
    checked = []
    for table, flag in pairs:
        if not isinstance(flag, bool):
            raise K23Invalid("is_null_flag_type", role=role,
                             actual=repr(flag))
        decision = getattr(table, "final_decision", None)
        if not isinstance(decision, str):
            raise K23Invalid("table_type", role=role,
                             actual=type(table).__name__)
        checked.append((table, flag))
    if role == "null" and any(not flag for _, flag in checked):
        raise K23Invalid("null_role_violation", role=role,
                         expected="null 角色全部重复属 null",
                         actual=sum(1 for _, flag in checked if not flag))
    null_tables = [table for table, flag in checked if flag]
    denominator = len(null_tables)
    numerator = sum(1 for table in null_tables
                    if table.final_decision.startswith("enter_"))
    na = role == "original" and denominator < ORIGINAL_F_MIN_NULL_REPS
    return FRatio(numerator, denominator, na)


# --------------------------------------------------------------- 披露与诊断

@dataclass(frozen=True)
class RepOutcome:
    """逐重复的计量记录：时点表 + 九格毛下界 + 被选格（计量端由
    ``selected_trade_key`` 及其代表行找回）。真值不入本对象；θ 由披露
    函数经 ``theta_for_cell(outcome, cell)`` 访问器按需取。"""

    condition_key: str
    role: str
    rep: int
    table: TimepointTable
    lowers: dict
    selected_cell: tuple | None
    selected_lower: float | None
    selected_cost: float | None


def build_outcome(*, condition_key, role, rep, table, lowers) -> RepOutcome:
    """装配逐重复记录：入场决定时经适配器找回被选查询格（失败即
    ``K23Invalid``）；弃权时点无被选格。"""
    if table.final_decision.startswith("enter_"):
        selected = ad.recover_selection(table)
        if selected is None:
            raise K23Invalid("selection_not_recoverable",
                             condition_key=condition_key, role=role, rep=rep,
                             expected="入场决定可由代表行唯一找回",
                             actual="找回失败")
        return RepOutcome(condition_key=condition_key, role=role, rep=rep,
                          table=table, lowers=dict(lowers),
                          selected_cell=selected.cell,
                          selected_lower=selected.lower_gross,
                          selected_cost=selected.c_j)
    return RepOutcome(condition_key=condition_key, role=role, rep=rep,
                      table=table, lowers=dict(lowers),
                      selected_cell=None, selected_lower=None,
                      selected_cost=None)


def _open_outcomes(outcomes):
    return [outcome for outcome in outcomes
            if outcome.table.in_denominator
            and outcome.table.final_decision.startswith("enter_")]


def u1_disclosure(outcomes, *, theta_for_cell, cost_for_cell) -> dict:
    """U1 报率（逐条件分角色）：合格重复数、开放数、开放且
    ``θ_sel ≥ 3c_sel``、开放未达门、各最终弃权码整数数（后两类开放计数
    之和 = 开放数；最终原因计数之和 = 合格分母；预热单列、不入合格分母；
    预热后必需特征故障 A0 入分母）。原因计数复用
    ``decision_v2.aggregate_counts``。"""
    tables = [outcome.table for outcome in outcomes]
    counts = aggregate_counts(tables)
    eligible = counts["n_in_denominator"]
    opens = _open_outcomes(outcomes)
    open_and_gate = 0
    open_below_gate = 0
    for outcome in opens:
        if outcome.selected_cell is None:
            raise K23Invalid("selection_not_recoverable",
                             condition_key=outcome.condition_key,
                             role=outcome.role, rep=outcome.rep)
        theta = _F(theta_for_cell(outcome, outcome.selected_cell))
        three_c = 3 * _F(cost_for_cell(outcome.selected_cell))
        if theta >= three_c:
            open_and_gate += 1
        else:
            open_below_gate += 1
    if open_and_gate + open_below_gate != len(opens):
        raise K23Invalid("disclosure_invariant",
                         expected="达门数 + 未达门数 = 开放数",
                         actual=(open_and_gate, open_below_gate, len(opens)))
    reason_total = sum(counts["reason_counts"].values())
    if reason_total != eligible:
        raise K23Invalid("disclosure_invariant",
                         expected="最终原因计数之和 = 合格分母",
                         actual=(reason_total, eligible))
    reason_counts = counts["reason_counts"]
    return {
        "eligible": eligible,
        "opens": len(opens),
        "open_and_truth_gate": open_and_gate,
        "open_below_gate": open_below_gate,
        "abstain_counts": {code: count for code, count in
                           reason_counts.items() if code.startswith("A0_")},
        "enter_counts": {code: count for code, count in
                         reason_counts.items() if code.startswith("enter_")},
        "reason_counts": dict(reason_counts),
        "warmup": counts["warmup_timepoints"],
        "n_timepoints": counts["n_timepoints"],
    }


def d1_disclosure(outcomes, *, theta_for_cell) -> dict:
    """D1 条件覆盖（只披露）：``#{开放 ∧ L_sel ≤ θ_sel}/#{开放}``；
    零开放记 NA。"""
    opens = _open_outcomes(outcomes)
    denominator = len(opens)
    if denominator == 0:
        return {"num": 0, "den": 0, "na": True}
    numerator = 0
    for outcome in opens:
        if outcome.selected_cell is None or outcome.selected_lower is None:
            raise K23Invalid("selection_not_recoverable",
                             condition_key=outcome.condition_key,
                             role=outcome.role, rep=outcome.rep)
        if _F(outcome.selected_lower) <= \
                _F(theta_for_cell(outcome, outcome.selected_cell)):
            numerator += 1
    return {"num": numerator, "den": denominator, "na": False}


def d2_disclosure(outcomes, *, theta_for_cell, cost_for_cell) -> dict:
    """D2 开放后真值达门率（只披露）：``#{开放 ∧ θ_sel ≥ 3c_sel}/#{开放}``；
    零开放记 NA。"""
    opens = _open_outcomes(outcomes)
    denominator = len(opens)
    if denominator == 0:
        return {"num": 0, "den": 0, "na": True}
    numerator = 0
    for outcome in opens:
        if outcome.selected_cell is None:
            raise K23Invalid("selection_not_recoverable",
                             condition_key=outcome.condition_key,
                             role=outcome.role, rep=outcome.rep)
        theta = _F(theta_for_cell(outcome, outcome.selected_cell))
        three_c = 3 * _F(cost_for_cell(outcome.selected_cell))
        if theta >= three_c:
            numerator += 1
    return {"num": numerator, "den": denominator, "na": False}


def decision_signature(table: TimepointTable) -> tuple:
    """决定与原因码的逐项签名（控制用：固定报价只换计量真值时逐项相同）。"""
    return (table.final_decision, table.final_reason,
            None if table.selected_trade_key is None
            else str(table.selected_trade_key),
            table.n_open_keys,
            tuple((row.gate_pass, row.key_open) for row in table.rows))


def cost_multiple_table(lowers, *, multiplier,
                        tie_order=DEFAULT_TIE_ORDER) -> TimepointTable:
    """成本倍数诊断（固定世界重算决策）：冻结毛下界与格集合，以
    ``c′ = multiplier·c_j`` 重新形成 ``lower_net = L − c′``，交同一共用
    ``decide_timepoint`` 重判门、别名、排序与冲突。"""
    if isinstance(multiplier, bool) or not isinstance(multiplier, (int, float)) \
            or not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError(f"multiplier 须为正有限数，收到 {multiplier!r}")
    quotes = [
        ad.quote_from_lower(situation=cell[0], action=cell[1], feature=cell[2],
                            lower_gross=lower,
                            trade_key=_synthetic_key(tuple(cell)),
                            cost_multiplier=multiplier)
        for cell, lower in lowers.items()]
    return decide_timepoint(quotes, tie_order=tie_order)


def cost_multiple_report(lowers_by_rep, *, multipliers=(1.0, 1.5, 2.0),
                         tie_order=DEFAULT_TIE_ORDER) -> dict:
    """成本倍数 ``{1, 1.5, 2}``：各报开放数与重复数（F 与开放率由调用方
    用各自预写的分母口径计算；倍数 1 须复得主决定，由调用方断言）。"""
    lowers_by_rep = list(lowers_by_rep)
    report = {}
    for multiplier in multipliers:
        opens = sum(1 for lowers in lowers_by_rep
                    if cost_multiple_table(lowers, multiplier=multiplier,
                                           tie_order=tie_order)
                    .final_decision.startswith("enter_"))
        report[float(multiplier)] = {"multiplier": float(multiplier),
                                     "opens": opens,
                                     "reps": len(lowers_by_rep)}
    return report


def k6_diagnostic_table(lowers, *, tie_order=DEFAULT_TIE_ORDER) -> TimepointTable:
    """K6 固定 ``.10R`` 毛门的诊断决策（同一批毛 ``L``；排序仍用真实
    ``L − c_j``——诊断报价保留真实 ``s``）。只报不判、不进 J、不得充作
    主 F 上界。"""
    quotes = []
    for cell, lower in lowers.items():
        base = ad.quote_from_lower(situation=cell[0], action=cell[1],
                                   feature=cell[2], lower_gross=lower,
                                   trade_key=_synthetic_key(tuple(cell)))
        quotes.append(ad.k6_diagnostic_quote(base))
    return decide_timepoint(quotes, tie_order=tie_order)


def k6_diagnostic_report(lowers_by_rep, *, tie_order=DEFAULT_TIE_ORDER) -> dict:
    """K6 诊断的开放数汇总（只报不判）。"""
    lowers_by_rep = list(lowers_by_rep)
    opens = sum(1 for lowers in lowers_by_rep
                if k6_diagnostic_table(lowers, tie_order=tie_order)
                .final_decision.startswith("enter_"))
    return {"reps": len(lowers_by_rep), "opens": opens,
            "report_only": True, "in_J": False}


def e0_coverage_indicator(net_lowers, theta_gross, costs) -> bool:
    """E0 的覆盖指示：``L_net ≤ θ_gross − c_j``（净界比**净真值**，不是毛
    真值）；L_net 按精确 binary64 值、θ 与 c 按精确分数。"""
    return all(_F(net_lowers[cell])
               <= _F(theta_gross[cell]) - _F(costs[cell])
               for cell in net_lowers)


# --------------------------------------------------------------- 装配与汇总

def _synthetic_key(cell) -> trade_key:
    """合成域的逐格交易键（预登记决策上下文）：格编码在入场规则哈希里，
    各查询格互为异键（计量端可由 selected_trade_key + 代表行唯一找回）。"""
    situation, action, feature = cell
    return trade_key(
        symbol="T236SYN", card_version="t236-d-v1",
        timepoint_utc="2026-01-01T00:00:00Z", side=1,
        entry_kind="market_next_open",
        entry_rule_hash=f"cell:{situation}:{action}:{feature}",
        entry_policy_hash="ep:t236-d",
        atr_ref_bar_time="2026-01-01T00:00:00Z",
        sl_rule=1.0, tp_rule=2.0, horizon_bars=24,
        expiry_rule="signal_flat_at_k", cancel_rule="none",
        gap_rule="skip_gap_open", reentry_rule="after_signal_change")


@dataclass(frozen=True)
class ConditionRun:
    """一个条件的装配产物：V2-A 逐重复记录、E0 并列记录与计量端真值
    （真值只在本对象的 ``truths`` 里，估计/决策路径不接收）。"""

    condition: object
    outcomes: tuple
    e0_outcomes: tuple
    truths: dict


def condition_run(condition, reps, *, draw="sample-A",
                  tie_order=DEFAULT_TIE_ORDER) -> ConditionRun:
    """装配一个条件：逐 rep 经 b 生成 → 金丝雀/哈希核对 → 九格各过
    ``estimate_v2a`` → V2-A 报价 → 共用 ``decide_timepoint``；E0 复刻并列
    装配（不进获准集合）。真值只存计量端。"""
    condition_key = condition.key()
    check_reps_unique(list(reps), condition_key=condition_key)
    outcomes = []
    e0_outcomes = []
    truths = {}
    for rep in reps:
        bundle = gen.generate(condition, rep, draw=draw)
        sample = bundle.sample
        check_sample_canary(sample, expected_condition_key=condition_key,
                            expected_rep=rep)
        truths[rep] = bundle.truth                     # 计量端专用
        lowers = {}
        quotes = []
        for cell in REQUIRED_QUERY_CELLS:
            result = estimate_for_metering(sample, query=cell)
            lowers[cell] = result.lower
            quotes.append(ad.v2a_quote(result, situation=cell[0],
                                       action=cell[1], feature=cell[2],
                                       trade_key=_synthetic_key(cell)))
        try:
            table = decide_timepoint(quotes, tie_order=tie_order)
        except (TypeError, ValueError) as exc:
            raise K23Invalid("kernel_rejected", condition_key=condition_key,
                             rep=rep, actual=str(exc)) from exc
        outcomes.append(build_outcome(condition_key=condition_key,
                                      role=condition.role, rep=rep,
                                      table=table, lowers=lowers))
        # E0 并列：逐行按所属局面动作扣本格成本 → 现行 Wald 拟合与 ev_lower。
        e0_table = ad.e0_fit(ad.e0_net_rows(sample.rows))
        e0_lowers = {}
        e0_quotes = []
        for cell in REQUIRED_QUERY_CELLS:
            quote = ad.e0_quote(e0_table, situation=cell[0],
                                action=cell[1], feature=cell[2],
                                trade_key=_synthetic_key(cell))
            e0_lowers[cell] = quote.lower_net
            e0_quotes.append(quote)
        e0_table_out = decide_timepoint(e0_quotes, tie_order=tie_order)
        e0_outcomes.append(build_outcome(condition_key=condition_key,
                                         role=condition.role, rep=rep,
                                         table=e0_table_out,
                                         lowers=e0_lowers))
    return ConditionRun(condition=condition, outcomes=tuple(outcomes),
                        e0_outcomes=tuple(e0_outcomes), truths=truths)


def _truth_theta(run: ConditionRun, rep: int, cell):
    truth = run.truths[rep]
    return truth.cell((cell[0], cell[1]), cell[2]).theta


def _truth_is_null(run: ConditionRun, rep: int) -> bool:
    return run.truths[rep].is_null


def condition_summary(run: ConditionRun, *, eps_tail,
                      controls_pass: bool = True) -> dict:
    """逐条件摘要：V2-A 的 C_all/F（K21 判定）、U1/D1/D2、成本倍数、
    K6 诊断（只报）与 E0 并列计量（不进获准集合）。θ 经逐重复真值文件
    取（估计/决策入口不接收）。"""
    condition = run.condition
    condition_key = condition.key()
    indicators = []
    pairs = []
    for outcome in run.outcomes:
        thetas = {cell: _truth_theta(run, outcome.rep, cell)
                  for cell in REQUIRED_QUERY_CELLS}
        indicators.append(coverage_indicator(outcome.lowers, thetas,
                                             condition_key=condition_key,
                                             rep=outcome.rep))
        pairs.append((outcome.table, _truth_is_null(run, outcome.rep)))
    coverage = c_all_count(indicators)
    coverage_verdict = k21_coverage_verdict(coverage.k, coverage.n,
                                            eps_tail=eps_tail) \
        if coverage.n else None
    f_ratio = f_result(pairs, role=condition.role)
    f_verdict = None if f_ratio.na \
        else k21_f_verdict(f_ratio.num, f_ratio.den, eps_tail=eps_tail)
    theta_fn = lambda outcome, cell: _truth_theta(run, outcome.rep, cell)  # noqa: E731
    cost_fn = lambda cell: ad.frozen_cost(cell[0], cell[1])                # noqa: E731
    costs_map = {cell: ad.frozen_cost(cell[0], cell[1])
                 for cell in REQUIRED_QUERY_CELLS}
    u1 = u1_disclosure(run.outcomes, theta_for_cell=theta_fn,
                       cost_for_cell=cost_fn)
    d1 = d1_disclosure(run.outcomes, theta_for_cell=theta_fn)
    d2 = d2_disclosure(run.outcomes, theta_for_cell=theta_fn,
                       cost_for_cell=cost_fn)
    lowers_by_rep = [outcome.lowers for outcome in run.outcomes]
    multiples = cost_multiple_report(lowers_by_rep, tie_order=DEFAULT_TIE_ORDER)
    # Q6：成本倍数分别报 F 与开放率——F 用冻结世界的原 null 旗标做分母口径，
    # 倍数 1 另记"复得主决定"的逐位签名一致性。
    null_flags = [_truth_is_null(run, outcome.rep) for outcome in run.outcomes]
    for multiplier, entry in multiples.items():
        tables_m = [cost_multiple_table(outcome.lowers, multiplier=multiplier,
                                        tie_order=DEFAULT_TIE_ORDER)
                    for outcome in run.outcomes]
        f_m = f_result(list(zip(tables_m, null_flags)), role=condition.role)
        entry["f"] = {"num": f_m.num, "den": f_m.den, "na": f_m.na}
        if multiplier == 1.0:
            entry["multiplier_1_identity"] = all(
                decision_signature(table) ==
                decision_signature(outcome.table)
                for table, outcome in zip(tables_m, run.outcomes))
    k6 = k6_diagnostic_report(lowers_by_rep, tie_order=DEFAULT_TIE_ORDER)
    e0_indicators = []
    for outcome in run.e0_outcomes:
        net_theta = {cell: _truth_theta(run, outcome.rep, cell)
                     for cell in REQUIRED_QUERY_CELLS}
        e0_indicators.append(e0_coverage_indicator(
            outcome.lowers, net_theta, costs_map))
    e0_coverage = c_all_count(e0_indicators)
    e0_pairs = [(outcome.table, _truth_is_null(run, outcome.rep))
                for outcome in run.e0_outcomes]
    e0_f = f_result(e0_pairs, role=condition.role)
    return {
        "condition_key": condition_key,
        "role": condition.role,
        "reps": len(run.outcomes),
        "coverage": {"k": coverage.k, "n": coverage.n,
                     "verdict": coverage_verdict},
        "f": {"num": f_ratio.num, "den": f_ratio.den, "na": f_ratio.na,
              "verdict": f_verdict},
        "u1": u1,
        "d1": d1,
        "d2": d2,
        "cost_multiples": multiples,
        "k6_opens": k6["opens"],
        "e0": {"coverage": {"k": e0_coverage.k, "n": e0_coverage.n},
               "f": {"num": e0_f.num, "den": e0_f.den, "na": e0_f.na}},
        "controls_pass": bool(controls_pass),
    }


def k22_summary(summaries) -> dict:
    """K22 方法 PASS 只对 V2-A：全部条件覆盖 PASS、全部可判 F PASS、
    null 角色无 NA、控制全过；original 按 K20 合法产生的 NA 列出并说明
    分母。E0 字段一律不读（并列报告不进获准集合）。"""
    summaries = list(summaries)
    failures = []
    original_na = []
    for summary in summaries:
        key = summary.get("condition_key")
        role = summary.get("role")
        coverage = summary["coverage"]
        if coverage.get("verdict") != "PASS":
            failures.append(f"coverage[{key}]={coverage.get('verdict')!r}")
        f_ratio = summary["f"]
        if f_ratio.get("na"):
            if role == "null":
                failures.append(f"f[{key}]=NA with null role")
            else:
                original_na.append((key, f_ratio.get("den")))
        elif f_ratio.get("verdict") != "PASS":
            failures.append(f"f[{key}]={f_ratio.get('verdict')!r}")
        if not summary.get("controls_pass", False):
            failures.append(f"controls[{key}]=False")
    return {"pass": not failures, "failures": failures,
            "original_na": original_na}
