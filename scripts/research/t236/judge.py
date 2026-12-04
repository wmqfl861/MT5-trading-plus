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

第二轮（codex 2026-12-03 合并裁决 Q1）并入的计量入口约束：
- **K22 的控制证据**：``condition_summary`` 的 ``controls_pass`` 为必填关键字、
  只收真正的 ``bool``；另须给 ``ControlEvidence``（可追到条件、角色与本次
  运行控制记录的引用：运行号、工件、条目标识与 SHA-256）。d 只要求与传递，
  对象、哈希与控制结果由 e 在读取实际工件时核。``k22_summary`` 对传入摘要
  同样校验；空摘要集合与重复条件／角色键拒绝；成本倍数 1 未复得主决定使
  控制失败并在摘要定位。
- **类型面**：必需下界只收有限 binary64 ``float``，解析真值只收 ``Fraction``
  （成本收 ``float`` 或 ``Fraction``）；格为 ``None``、``10**400``、``±inf``、
  ``nan``、``bool``、字符串、``Decimal`` 均给可定位 ``K23Invalid``（错误
  发生层尚无的定位项在消息里标 ``n/a``）。
- **显式查询清单**：``condition_run`` 接收、校验并记录本条件所用的清单
  （须与 K14 基础九格恰等：空、短、缺、重、多一律拒——不得因 ``all`` 对
  空集或短清单得真）；E0 与 V2-A 的覆盖工件用同一清单校验；真值全集可合法
  多出建池格 ``S2:A1``。D2 只对 original 报数，null 明记不适用。
"""
from __future__ import annotations

import math
import re
import struct
from collections.abc import Mapping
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

#: 建池父格 ``S2:A1`` 的三格：不是查询格，但真值全集（b 的十二格）可合法
#: 包含它们——θ／成本映射多出这三格不算额外键。
POOL_CELLS: tuple[tuple[str, str, str], ...] = tuple(
    ("S2", "A1", feature) for feature in gen.FEATURE_STATES)
_TRUTH_FULL_CELLS = frozenset(REQUIRED_QUERY_CELLS + POOL_CELLS)

#: 角色／结局词表与控制证据摘要的形态（64 位小写十六进制 SHA-256）。
_ROLES = ("original", "null")
_SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
_LOWER_EXPECTED = "有限 binary64 float"
_THETA_EXPECTED = "精确分数 Fraction"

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
    期望与实得。触发即停止，不因中期结果改预算/种子/清单。消息里四个定位项
    恒在；错误发生层尚无的项标 ``n/a``（不适用）。"""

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

        def locate(value):
            if value is None:
                return "n/a"              # 错误发生层尚无的定位项：不适用
            return value if isinstance(value, str) else repr(value)

        parts = [f"K23 INVALID[{reason}]",
                 f"condition={locate(condition_key)}",
                 f"role={locate(role)}", f"rep={locate(rep)}",
                 f"cell={locate(cell)}"]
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


# ------------------------------------------------- 计量入口的类型面与清单

def _brief(value) -> str:
    """实得值的短描述：类型名 + 截短的 repr（``10**400`` 之类的值不刷屏）。"""
    text = repr(value)
    if len(text) > 60:
        text = text[:57] + "..."
    return f"{type(value).__name__}:{text}"


def _normalize_cell(cell, **location):
    """查询格归一为 (局面, 动作, 特征) 三元组；``None``、字符串、二元组等
    非法形态 → ``K23Invalid("cell_invalid")``。"""
    if isinstance(cell, (tuple, list)) and len(cell) == 3 \
            and all(type(item) is str for item in cell):
        return tuple(cell)
    raise K23Invalid("cell_invalid", cell=None,
                     expected="(局面, 动作, 特征) 三元组",
                     actual=repr(cell)[:80], **location)


def _validate_query_cells(query_cells, **location) -> tuple:
    """显式查询清单校验：须为非空序列的合法三元组、无重复，且与冻结基础九格
    恰等（缺、多一律拒）——空集或短清单不得因 ``all`` 得真。返回归一后的
    元组（照录调用方给出的顺序）。"""
    if isinstance(query_cells, (str, bytes, bytearray)) \
            or not isinstance(query_cells, (tuple, list)):
        raise K23Invalid("query_cells_type", cell=None,
                         expected="查询格三元组的非空序列",
                         actual=_brief(query_cells), **location)
    cells = []
    for cell in query_cells:
        normalized = _normalize_cell(cell, **location)
        if normalized in cells:
            raise K23Invalid("duplicate_cell", cell=normalized,
                             expected="清单内每查询格恰一次", actual="重复格",
                             **location)
        cells.append(normalized)
    if not cells:
        raise K23Invalid("query_cells_empty", cell=None,
                         expected="非空的查询格清单", actual=0, **location)
    missing = [cell for cell in REQUIRED_QUERY_CELLS if cell not in cells]
    if missing:
        raise K23Invalid("missing_cell", cell=missing[0],
                         expected=len(REQUIRED_QUERY_CELLS), actual=len(cells),
                         **location)
    extra = sorted(set(cells) - set(REQUIRED_QUERY_CELLS))
    if extra:
        raise K23Invalid("extra_cell", cell=extra[0],
                         expected=sorted(REQUIRED_QUERY_CELLS), actual=extra,
                         **location)
    return tuple(cells)


def _check_mapping(value, name: str, *, cell=None, **location):
    if not isinstance(value, Mapping):
        raise K23Invalid(f"{name}_type", cell=cell,
                         expected="以查询格为键的映射", actual=_brief(value),
                         **location)


def _mapping_cells(mapping, name: str, **location) -> dict:
    """映射的键归一为查询格三元组（键为 ``None`` 或非法形态 → INVALID）。"""
    normalized = {}
    for key in mapping:
        cell = _normalize_cell(key, **location)
        if cell in normalized:
            raise K23Invalid("duplicate_cell", cell=cell,
                             expected="映射内每查询格恰一次", actual="重复键",
                             **location)
        normalized[cell] = mapping[key]
    return normalized


def _require_lower(value, *, cell, condition_key=None, role=None, rep=None,
                   name: str = "下界") -> float:
    """必需下界只收有限 binary64 ``float``（bool/int/Decimal/str/None/±inf/
    nan 一律 ``K23Invalid("lower_type")``，带定位、期望与实得）。"""
    if type(value) is not float or not math.isfinite(value):
        raise K23Invalid("lower_type", condition_key=condition_key, role=role,
                         rep=rep, cell=cell, expected=_LOWER_EXPECTED,
                         actual=_brief(value), field=name)
    return value


def _require_theta(value, *, cell, condition_key=None, role=None, rep=None):
    """解析真值按冻结接口只收 ``Fraction``。"""
    if type(value) is not Fraction:
        raise K23Invalid("theta_type", condition_key=condition_key, role=role,
                         rep=rep, cell=cell, expected=_THETA_EXPECTED,
                         actual=_brief(value))
    return value


def _require_cost(value, *, cell, condition_key=None, role=None, rep=None):
    """格成本：有限 binary64 ``float``（适配器冻结向量）或 ``Fraction``
    （b 的真值成本接口）；其余类型拒。"""
    ok = (type(value) is float and math.isfinite(value)) \
        or type(value) is Fraction
    if not ok:
        raise K23Invalid("cost_type", condition_key=condition_key, role=role,
                         rep=rep, cell=cell,
                         expected="有限 binary64 float 或精确分数 Fraction",
                         actual=_brief(value))
    return value


def _check_truth_superset(mapping, cells, kind: str, **location) -> dict:
    """θ／成本映射须覆盖清单全部查询格（缺 → ``missing_<kind>``）；清单之外
    只允许真值全集里的建池格（其余 → ``extra_<kind>``）。"""
    normalized = _mapping_cells(mapping, kind, **location)
    missing = [cell for cell in cells if cell not in normalized]
    if missing:
        raise K23Invalid(f"missing_{kind}", cell=missing[0],
                         expected=f"清单内每查询格各有 {kind}", actual="缺",
                         **location)
    extra = sorted(set(normalized) - _TRUTH_FULL_CELLS)
    if extra:
        raise K23Invalid(f"extra_{kind}", cell=extra[0],
                         expected="查询格与建池格之外无键", actual=extra,
                         **location)
    return normalized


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
    """五量逐个比 8 字节位串、``selected_layer`` 精确比较字符串；差 1 ulp 即
    ``K23Invalid``（可定位，停止）。两侧都必须带 ``layer`` 键——缺键即
    ``layer_missing``（不得因缺键跳过层比较），层不符即 ``layer_mismatch``。"""
    for name in ("mean_w", "center", "radius", "guard", "lower"):
        if actual[name] != expected[name]:
            raise K23Invalid("six_quantity_mismatch", cell=name,
                             expected=expected[name], actual=actual[name],
                             **location)
    if "layer" not in actual or "layer" not in expected:
        raise K23Invalid("layer_missing", cell="selected_layer",
                         expected="两侧均带 layer 键",
                         actual=(sorted(actual), sorted(expected)), **location)
    if actual["layer"] != expected["layer"]:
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
        result = estimate_for_metering(sample, query=("S1", "A1", "f0"),
                                        role="original")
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
        # 三向逐位比较连同层一起交 compare_six_bits（两侧都带 layer 键）。
        compare_six_bits(dict(kernel_bits, layer=result.selected_layer), ruling,
                         d=d, source="kernel-vs-ruling",
                         condition_key=condition.key(), rep=0)
        compare_six_bits(dict(reference["bits"], layer=reference["layer"]),
                         ruling, d=d, source="reference-vs-ruling",
                         condition_key=condition.key(), rep=0)
        compare_six_bits(
            dict(kernel_bits, layer=result.selected_layer),
            dict(reference["bits"], layer=reference["layer"]),
            d=d, source="kernel-vs-reference",
            condition_key=condition.key(), rep=0)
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
    reps = tuple(reps)
    check_reps_unique(reps, condition_key=condition.key())
    if not reps:
        raise K23Invalid("empty_reps", condition_key=condition.key(),
                         role=condition.role, expected="≥1 个重复号",
                         actual=0)
    measurements = []
    for rep in reps:
        bundle = gen.generate(condition, rep, draw=draw)
        sample = bundle.sample
        check_sample_canary(sample, expected_condition_key=condition.key(),
                            expected_rep=rep)
        result = estimate_for_metering(sample, query=("S1", "A1", "f0"),
                                        role=condition.role)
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


def estimate_for_metering(sample, *, query, role=None):
    """计量端的估计入口：拒收真值载体与非样本类型；核/适配器的拒绝（越界、
    非有限、``10**400`` 溢出、日 ID 特征冲突、非法查询格等）包装为可定位的
    ``K23Invalid``（留条件、角色、rep、查询格、期望与原文）。"""
    cell = tuple(query) if isinstance(query, (tuple, list)) else query
    location = dict(role=role, cell=cell)
    if isinstance(sample, (gen.DrawBundle, gen.TruthSet, gen.CellTruth)):
        raise K23Invalid("truth_type", expected="EstimatorSample",
                         actual=type(sample).__name__, **location)
    if not isinstance(sample, gen.EstimatorSample):
        raise K23Invalid("sample_type", expected="generator.EstimatorSample",
                         actual=_brief(sample), **location)
    try:
        return ad.estimate_sample(sample, query=tuple(query))
    except K23Invalid:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise K23Invalid("kernel_rejected", condition_key=sample.condition_key,
                         rep=sample.rep, expected="核接受该查询格的估计",
                         actual=str(exc)[:200], **location) from exc


def check_coverage_cells(cells_present, *, expected_cells,
                         condition_key=None, rep=None, role=None) -> None:
    """覆盖工件的格集核对：先校验**显式**清单 ``expected_cells``（空、短、缺、
    重、多一律 INVALID），再核工件本身——缺格/重复格/多格 → ``K23Invalid``；
    白名单九格之外多格同拒（清单由冻结条件规格提供并逐条件显式传入，不从
    观察行或真值全集反推）。"""
    location = dict(condition_key=condition_key, rep=rep, role=role)
    expected = _validate_query_cells(expected_cells, **location)
    seen = set()
    for cell in cells_present:
        normalized = _normalize_cell(cell, **location)
        if normalized in seen:
            raise K23Invalid("duplicate_cell", cell=normalized,
                             expected="覆盖工件内每查询格恰一次",
                             actual="重复格", **location)
        seen.add(normalized)
    missing = [cell for cell in expected if cell not in seen]
    if missing:
        raise K23Invalid("missing_cell", cell=missing[0],
                         expected=len(expected), actual=len(seen), **location)
    extra = sorted(seen - set(expected))
    if extra:
        raise K23Invalid("extra_cell", cell=extra[0],
                         expected=sorted(expected), actual=sorted(seen),
                         **location)


def coverage_indicator(lowers, thetas, *, query_cells,
                       condition_key=None, rep=None, role=None) -> bool:
    """单重复的"全覆盖"指示：``all(L_c ≤ θ_c for c in 显式查询清单)``。清单
    由调用方显式传入并先校验（E0 与 V2-A 共用同一冻结清单）；``L`` 按其
    **精确 binary64 值**（只收有限 ``float``）、θ 按精确分数（只收
    ``Fraction``）比较，无浮点容差；下界工件须恰为清单（缺格/多格/重复格/
    格为 None 拒），θ 须覆盖清单（缺 θ 拒；真值全集可合法多出建池格）。"""
    location = dict(condition_key=condition_key, rep=rep, role=role)
    cells = _validate_query_cells(query_cells, **location)
    _check_mapping(lowers, "lowers", **location)
    check_coverage_cells(list(lowers.keys()), expected_cells=cells, **location)
    _check_mapping(thetas, "thetas", **location)
    _check_truth_superset(thetas, cells, "theta", **location)
    theta_values = {cell: _require_theta(thetas[cell], cell=cell, **location)
                    for cell in cells}
    lower_values = {cell: _require_lower(lowers[cell], cell=cell, **location)
                    for cell in cells}
    return all(lower_values[cell] <= theta_values[cell] for cell in cells)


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
    ``K23Invalid``）；弃权时点无被选格。``lowers`` 须为映射，每个下界只收
    有限 binary64 ``float``（``None``／非数／非有限 → 带格定位的 INVALID）。"""
    _check_mapping(lowers, "lowers", condition_key=condition_key, role=role,
                   rep=rep)
    normalized = {}
    for cell, lower in lowers.items():
        key = _normalize_cell(cell, condition_key=condition_key, role=role,
                              rep=rep)
        normalized[key] = _require_lower(lower, cell=key,
                                         condition_key=condition_key,
                                         role=role, rep=rep)
    if table.final_decision.startswith("enter_"):
        selected = ad.recover_selection(table)
        if selected is None:
            raise K23Invalid("selection_not_recoverable",
                             condition_key=condition_key, role=role, rep=rep,
                             expected="入场决定可由代表行唯一找回",
                             actual="找回失败")
        location = dict(condition_key=condition_key, role=role, rep=rep)
        selected_lower = selected.lower_gross
        if selected_lower is None:
            # E0（wald-v1）报价没有毛下界记录列：被选下界即净界 lower_net。
            selected_lower = selected.lower_net
        return RepOutcome(condition_key=condition_key, role=role, rep=rep,
                          table=table, lowers=normalized,
                          selected_cell=selected.cell,
                          selected_lower=_require_lower(
                              selected_lower, cell=selected.cell,
                              **location),
                          selected_cost=_require_cost(
                              selected.c_j, cell=selected.cell, **location))
    return RepOutcome(condition_key=condition_key, role=role, rep=rep,
                      table=table, lowers=normalized,
                      selected_cell=None, selected_lower=None,
                      selected_cost=None)


def _open_outcomes(outcomes):
    return [outcome for outcome in outcomes
            if outcome.table.in_denominator
            and outcome.table.final_decision.startswith("enter_")]


def _outcome_location(outcome: RepOutcome) -> dict:
    return dict(condition_key=outcome.condition_key, role=outcome.role,
                rep=outcome.rep)


def u1_disclosure(outcomes, *, theta_for_cell, cost_for_cell) -> dict:
    """U1 报率（逐条件分角色）：合格重复数、开放数、开放且
    ``θ_sel ≥ 3c_sel``、开放未达门、各最终弃权码整数数（后两类开放计数
    之和 = 开放数；最终原因计数之和 = 合格分母；预热单列、不入合格分母；
    预热后必需特征故障 A0 入分母）。原因计数复用
    ``decision_v2.aggregate_counts``。θ 只收 ``Fraction``、成本收 ``float``
    或 ``Fraction``（否则带定位的 INVALID）。"""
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
        cell = outcome.selected_cell
        location = _outcome_location(outcome)
        theta = _require_theta(theta_for_cell(outcome, cell), cell=cell,
                               **location)
        three_c = 3 * _require_cost(cost_for_cell(cell), cell=cell, **location)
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
    """D1 条件覆盖（只披露）：``#{开放 ∧ L_sel ≤ θ_sel}/#{开放}}``；
    零开放记 NA。``L_sel`` 只收有限 binary64 ``float``、θ 只收 ``Fraction``。"""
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
        cell = outcome.selected_cell
        location = _outcome_location(outcome)
        lower = _require_lower(outcome.selected_lower, cell=cell, **location)
        theta = _require_theta(theta_for_cell(outcome, cell), cell=cell,
                               **location)
        if lower <= theta:
            numerator += 1
    return {"num": numerator, "den": denominator, "na": False}


def d2_disclosure(outcomes, *, theta_for_cell, cost_for_cell) -> dict:
    """D2 开放后真值达门率（只披露）：``#{开放 ∧ θ_sel ≥ 3c_sel}/#{开放}}``；
    零开放记 NA。**只对 original 角色**；null 角色明记不适用
    （``applicable=False``，不报数）；同一批里混角色 → ``K23Invalid``。"""
    roles = {outcome.role for outcome in outcomes}
    if len(roles) > 1:
        raise K23Invalid("mixed_role", cell=None,
                         expected="同一条件摘要只含一个角色",
                         actual=sorted(roles))
    if roles and roles != {"original"}:
        return {"num": None, "den": None, "na": True, "applicable": False}
    opens = _open_outcomes(outcomes)
    denominator = len(opens)
    if denominator == 0:
        return {"num": 0, "den": 0, "na": True, "applicable": True}
    numerator = 0
    for outcome in opens:
        if outcome.selected_cell is None:
            raise K23Invalid("selection_not_recoverable",
                             condition_key=outcome.condition_key,
                             role=outcome.role, rep=outcome.rep)
        cell = outcome.selected_cell
        location = _outcome_location(outcome)
        theta = _require_theta(theta_for_cell(outcome, cell), cell=cell,
                               **location)
        three_c = 3 * _require_cost(cost_for_cell(cell), cell=cell, **location)
        if theta >= three_c:
            numerator += 1
    return {"num": numerator, "den": denominator, "na": False, "applicable": True}


def _checked_world_lowers(lowers) -> dict:
    """固定世界重算（成本倍数／K6 诊断）的下界表：格归一为三元组（``None``
    或非法形态拒），每个下界只收有限 binary64 ``float``。"""
    _check_mapping(lowers, "lowers")
    normalized = {}
    for cell, lower in lowers.items():
        key = _normalize_cell(cell)
        if key in normalized:
            raise K23Invalid("duplicate_cell", cell=key,
                             expected="下界表内每查询格恰一次",
                             actual="重复键")
        normalized[key] = _require_lower(lower, cell=key)
    return normalized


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
    ``decide_timepoint`` 重判门、别名、排序与冲突。下界只收有限 binary64
    ``float``、格只收三元组（否则 ``K23Invalid``，带格定位）。"""
    if isinstance(multiplier, bool) or not isinstance(multiplier, (int, float)) \
            or not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError(f"multiplier 须为正有限数，收到 {multiplier!r}")
    checked = _checked_world_lowers(lowers)
    quotes = [
        ad.quote_from_lower(situation=cell[0], action=cell[1], feature=cell[2],
                            lower_gross=lower,
                            trade_key=_synthetic_key(tuple(cell)),
                            cost_multiplier=multiplier)
        for cell, lower in checked.items()]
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
    主 F 上界。下界只收有限 binary64 ``float``、格只收三元组。"""
    checked = _checked_world_lowers(lowers)
    quotes = []
    for cell, lower in checked.items():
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


def e0_coverage_indicator(net_lowers, theta_gross, costs, *, query_cells,
                          condition_key=None, rep=None, role=None) -> bool:
    """E0 的覆盖指示：``all(L_net ≤ θ_gross − c_j for c in 显式查询清单)``
    （净界比**净真值**，不是毛真值）。与 V2-A 的 ``coverage_indicator`` 用
    **同一冻结清单**校验：净界工件须恰为清单（缺、重、多格或格为 ``None``
    拒）；θ 与成本须覆盖清单（缺 θ／缺成本 → 可定位 INVALID；真值全集可
    合法多出建池格）。``L_net`` 只收有限 binary64 ``float``、θ 只收
    ``Fraction``、成本收 ``float`` 或 ``Fraction``；空集或短清单不得因
    ``all`` 得真。"""
    location = dict(condition_key=condition_key, rep=rep, role=role)
    cells = _validate_query_cells(query_cells, **location)
    for name, mapping in (("net_lowers", net_lowers), ("theta_gross", theta_gross),
                          ("costs", costs)):
        _check_mapping(mapping, name, **location)
    check_coverage_cells(list(net_lowers.keys()), expected_cells=cells,
                         **location)
    _check_truth_superset(theta_gross, cells, "theta", **location)
    _check_truth_superset(costs, cells, "cost", **location)
    covered = []
    for cell in cells:
        lower = _require_lower(net_lowers[cell], cell=cell, name="净界",
                               **location)
        theta = _require_theta(theta_gross[cell], cell=cell, **location)
        cost = _require_cost(costs[cell], cell=cell, **location)
        covered.append(lower <= theta - cost)
    return all(covered)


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
    """一个条件的装配产物：V2-A 逐重复记录、E0 并列记录、计量端真值
    （真值只在本对象的 ``truths`` 里，估计/决策路径不接收）与本条件所用
    的显式查询清单 ``query_cells``（已校验，照录调用方给出的顺序）。"""

    condition: object
    outcomes: tuple
    e0_outcomes: tuple
    truths: dict
    query_cells: tuple = REQUIRED_QUERY_CELLS


def condition_run(condition, reps, *, draw="sample-A",
                  tie_order=DEFAULT_TIE_ORDER,
                  query_cells=REQUIRED_QUERY_CELLS) -> ConditionRun:
    """装配一个条件：逐 rep 经 b 生成 → 金丝雀/哈希核对 → 清单内各格过
    ``estimate_v2a`` → V2-A 报价 → 共用 ``decide_timepoint``；E0 复刻并列
    装配（不进获准集合）。真值只存计量端。零重复（含 null 角色）与不合格
    的显式清单（空、短、缺、重、多）→ ``K23Invalid``；核与决策入口的拒绝
    均包装为带条件、角色、rep、格的 ``K23Invalid``。"""
    condition_key = condition.key()
    role = condition.role
    reps = tuple(reps)
    check_reps_unique(reps, condition_key=condition_key)
    if not reps:
        raise K23Invalid("empty_reps", condition_key=condition_key, role=role,
                         expected="≥1 个重复号", actual=0)
    cells = _validate_query_cells(query_cells, condition_key=condition_key,
                                  role=role)
    outcomes = []
    e0_outcomes = []
    truths = {}
    for rep in reps:
        bundle = gen.generate(condition, rep, draw=draw)
        sample = bundle.sample
        check_sample_canary(sample, expected_condition_key=condition_key,
                            expected_rep=rep)
        truths[rep] = bundle.truth                     # 计量端专用
        location = dict(condition_key=condition_key, role=role, rep=rep)
        lowers = {}
        quotes = []
        for cell in cells:
            result = estimate_for_metering(sample, query=cell, role=role)
            lowers[cell] = result.lower
            quotes.append(ad.v2a_quote(result, situation=cell[0],
                                       action=cell[1], feature=cell[2],
                                       trade_key=_synthetic_key(cell)))
        try:
            table = decide_timepoint(quotes, tie_order=tie_order)
        except (TypeError, ValueError, OverflowError) as exc:
            raise K23Invalid("kernel_rejected",
                             expected="共用决策入口接受清单内各格报价",
                             actual=str(exc)[:200], **location) from exc
        outcomes.append(build_outcome(condition_key=condition_key, role=role,
                                      rep=rep, table=table, lowers=lowers))
        # E0 并列：逐行按所属局面动作扣本格成本 → 现行 Wald 拟合与 ev_lower。
        try:
            e0_table = ad.e0_fit(ad.e0_net_rows(sample.rows))
        except (TypeError, ValueError, OverflowError) as exc:
            raise K23Invalid("e0_fit_rejected",
                             expected="现行 Wald 拟合接受本重复的净行",
                             actual=str(exc)[:200], **location) from exc
        e0_lowers = {}
        e0_quotes = []
        for cell in cells:
            try:
                quote = ad.e0_quote(e0_table, situation=cell[0],
                                    action=cell[1], feature=cell[2],
                                    trade_key=_synthetic_key(cell))
            except (TypeError, ValueError, OverflowError) as exc:
                raise K23Invalid("e0_quote_rejected", cell=cell,
                                 expected="E0 报价入口接受该查询格",
                                 actual=str(exc)[:200], **location) from exc
            e0_lowers[cell] = quote.lower_net
            e0_quotes.append(quote)
        try:
            e0_table_out = decide_timepoint(e0_quotes, tie_order=tie_order)
        except (TypeError, ValueError, OverflowError) as exc:
            raise K23Invalid("kernel_rejected",
                             expected="共用决策入口接受 E0 清单内各格报价",
                             actual=str(exc)[:200], **location) from exc
        e0_outcomes.append(build_outcome(condition_key=condition_key,
                                         role=role, rep=rep,
                                         table=e0_table_out,
                                         lowers=e0_lowers))
    return ConditionRun(condition=condition, outcomes=tuple(outcomes),
                        e0_outcomes=tuple(e0_outcomes), truths=truths,
                        query_cells=cells)


def _truth_theta(run: ConditionRun, rep: int, cell):
    truth = run.truths[rep]
    return truth.cell((cell[0], cell[1]), cell[2]).theta


def _truth_is_null(run: ConditionRun, rep: int) -> bool:
    return run.truths[rep].is_null


# --------------------------------------------------------- K22 的控制证据

@dataclass(frozen=True)
class ControlEvidence:
    """K22「控制全过」的证据引用：可追到**该条件、该角色与本次运行**的控制
    记录（运行号、工件路径、工件内的条目标识，以及该条目记录的 SHA-256
    摘要）。d 只要求字段齐全、非空白、形态合法并随摘要传递；对象、哈希与
    控制结果由 e 在读取实际工件时核。"""

    condition_key: str
    role: str
    run_id: str
    artifact: str
    entry_id: str
    sha256: str

    def __post_init__(self):
        for name in ("condition_key", "role", "run_id", "artifact",
                     "entry_id", "sha256"):
            value = getattr(self, name)
            if type(value) is not str or not value.strip():
                raise ValueError(
                    f"控制证据 {name} 须为非空白字符串，收到 {value!r}")
        if self.role not in _ROLES:
            raise ValueError(f"控制证据 role 须为 {_ROLES} 之一，收到 {self.role!r}")
        if not _SHA256_HEX.fullmatch(self.sha256):
            raise ValueError(
                "控制证据 sha256 须为 64 位小写十六进制摘要，收到 "
                f"{self.sha256!r}")

    def as_dict(self) -> dict:
        return {"condition_key": self.condition_key, "role": self.role,
                "run_id": self.run_id, "artifact": self.artifact,
                "entry_id": self.entry_id, "sha256": self.sha256}


def _control_evidence_dict(value) -> dict:
    """证据归一为六字段映射：``ControlEvidence`` 或恰含其六字段的映射
    （重新校验）；其余类型 → ``TypeError``。"""
    if isinstance(value, ControlEvidence):
        return value.as_dict()
    if isinstance(value, Mapping):
        try:
            return ControlEvidence(**value).as_dict()
        except TypeError as exc:
            raise TypeError(
                "control_evidence 映射须恰含 ControlEvidence 的六个字段："
                "condition_key、role、run_id、artifact、entry_id、sha256") from exc
    raise TypeError(
        "control_evidence 须为 ControlEvidence（或其六字段映射），收到 "
        f"{_brief(value)}")


def _evidence_problem(value, condition_key, role):
    """K22 汇总侧的证据核对：有效返回 ``None``；否则返回失败标记
    （``evidence_missing``／``evidence_invalid``／``evidence_mismatch``）。"""
    if value is None:
        return "evidence_missing"
    try:
        evidence = _control_evidence_dict(value)
    except (TypeError, ValueError):
        return "evidence_invalid"
    if evidence["condition_key"] != condition_key \
            or evidence["role"] != role:
        return "evidence_mismatch"
    return None


def condition_summary(run: ConditionRun, *, eps_tail, controls_pass,
                      control_evidence) -> dict:
    """逐条件摘要：V2-A 的 C_all/F（K21 判定）、U1/D1/D2、成本倍数、
    K6 诊断（只报）与 E0 并列计量（不进获准集合）。θ 经逐重复真值文件
    取（估计/决策入口不接收）。

    K22 的控制门（第二轮 B2）：``controls_pass`` 与 ``control_evidence``
    都是**必填**关键字——``controls_pass`` 只收真正的 ``bool``（漏传或
    ``'yes'``／``1`` → ``TypeError``，没有缺省为真的口子）；证据须追到本
    条件与本角色（否则 ``K23Invalid("control_evidence_mismatch")``）。摘要
    的 ``controls_pass`` 是**有效**控制结果：调用方声明全过**且**内置控制
    全过——成本倍数 1 未逐重复得主决定的完整签名即控制失败，并在
    ``control_failures`` 定位到条件、角色、rep。"""
    if type(controls_pass) is not bool:
        raise TypeError(
            "controls_pass 须为真正的 bool（必填关键字，无缺省；不做真值"
            f"转换），收到 {controls_pass!r}")
    evidence = _control_evidence_dict(control_evidence)
    condition = run.condition
    condition_key = condition.key()
    role = condition.role
    if evidence["condition_key"] != condition_key or evidence["role"] != role:
        raise K23Invalid("control_evidence_mismatch", condition_key=condition_key,
                         role=role,
                         expected=(condition_key, role),
                         actual=(evidence["condition_key"], evidence["role"]))
    if not run.outcomes:
        raise K23Invalid("empty_reps", condition_key=condition_key, role=role,
                         expected="≥1 个重复的装配", actual=0)
    query_cells = tuple(run.query_cells)
    indicators = []
    for outcome in run.outcomes:
        thetas = {cell: _truth_theta(run, outcome.rep, cell)
                  for cell in query_cells}
        indicators.append(coverage_indicator(
            outcome.lowers, thetas, query_cells=query_cells,
            condition_key=condition_key, rep=outcome.rep, role=role))
    coverage = c_all_count(indicators)
    coverage_verdict = k21_coverage_verdict(coverage.k, coverage.n,
                                            eps_tail=eps_tail)
    f_ratio = f_result([(outcome.table, _truth_is_null(run, outcome.rep))
                        for outcome in run.outcomes], role=role)
    f_verdict = None if f_ratio.na \
        else k21_f_verdict(f_ratio.num, f_ratio.den, eps_tail=eps_tail)
    theta_fn = lambda outcome, cell: _truth_theta(run, outcome.rep, cell)  # noqa: E731
    cost_fn = lambda cell: ad.frozen_cost(cell[0], cell[1])                # noqa: E731
    costs_map = {cell: ad.frozen_cost(cell[0], cell[1])
                 for cell in query_cells}
    u1 = u1_disclosure(run.outcomes, theta_for_cell=theta_fn,
                       cost_for_cell=cost_fn)
    d1 = d1_disclosure(run.outcomes, theta_for_cell=theta_fn)
    d2 = d2_disclosure(run.outcomes, theta_for_cell=theta_fn,
                       cost_for_cell=cost_fn)
    lowers_by_rep = [outcome.lowers for outcome in run.outcomes]
    multiples = cost_multiple_report(lowers_by_rep, tie_order=DEFAULT_TIE_ORDER)
    # Q6：成本倍数分别报 F 与开放率——F 用冻结世界的原 null 旗标做分母口径，
    # 倍数 1 另记"复得主决定"的逐位签名一致性；未复得的重复使控制失败。
    null_flags = [_truth_is_null(run, outcome.rep) for outcome in run.outcomes]
    control_failures = []
    for multiplier, entry in multiples.items():
        tables_m = [cost_multiple_table(outcome.lowers, multiplier=multiplier,
                                        tie_order=DEFAULT_TIE_ORDER)
                    for outcome in run.outcomes]
        f_m = f_result(list(zip(tables_m, null_flags)), role=role)
        entry["f"] = {"num": f_m.num, "den": f_m.den, "na": f_m.na}
        if multiplier == 1.0:
            failed_reps = []
            for table, outcome in zip(tables_m, run.outcomes):
                expected = decision_signature(outcome.table)
                actual = decision_signature(table)
                if actual != expected:
                    failed_reps.append(outcome.rep)
                    control_failures.append({
                        "check": "multiplier_1_identity",
                        "condition_key": condition_key, "role": role,
                        "rep": outcome.rep,
                        "expected": expected, "actual": actual})
            entry["multiplier_1_identity"] = not failed_reps
            entry["multiplier_1_failed_reps"] = failed_reps
    k6 = k6_diagnostic_report(lowers_by_rep, tie_order=DEFAULT_TIE_ORDER)
    e0_indicators = []
    for outcome in run.e0_outcomes:
        net_theta = {cell: _truth_theta(run, outcome.rep, cell)
                     for cell in query_cells}
        e0_indicators.append(e0_coverage_indicator(
            outcome.lowers, net_theta, costs_map, query_cells=query_cells,
            condition_key=condition_key, rep=outcome.rep, role=role))
    e0_coverage = c_all_count(e0_indicators)
    e0_f = f_result([(outcome.table, _truth_is_null(run, outcome.rep))
                     for outcome in run.e0_outcomes], role=role)
    return {
        "condition_key": condition_key,
        "role": role,
        "reps": len(run.outcomes),
        "query_cells": [list(cell) for cell in query_cells],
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
        "controls_pass": bool(controls_pass and not control_failures),
        "control_evidence": evidence,
        "control_failures": control_failures,
    }


def _summary_field(summary: Mapping, name: str):
    if name not in summary:
        raise K23Invalid("summary_field_missing",
                         condition_key=summary.get("condition_key"),
                         role=summary.get("role"), expected=f"摘要含 {name} 字段",
                         actual="缺字段")
    return summary[name]


def k22_summary(summaries) -> dict:
    """K22 方法 PASS 只对 V2-A：全部条件覆盖 PASS、全部可判 F PASS、
    null 角色无 NA、控制全过**且有可追的控制证据**；original 按 K20 合法
    产生的 NA 列出并说明分母。E0 字段一律不读（并列报告不进获准集合）。

    第二轮 B2／N10：空摘要集合与重复的（条件, 角色）键 → ``K23Invalid``
    （不得因 ``all`` 对空集得真，也不得让重复摘要顶替缺条件）；每份摘要的
    ``controls_pass`` 须为真正的 ``bool`` 且为 ``True``，``control_evidence``
    须有效并指向该条件与角色——缺引用、空白引用、旧摘要无字段、``'yes'``、
    ``1`` 一律记失败，不能获得 PASS。按冻结 manifest 对**预期键集**逐项核
    缺、多与工件身份归 e。"""
    summaries = list(summaries)
    if not summaries:
        raise K23Invalid("empty_summaries", expected="≥1 份条件摘要", actual=0)
    failures = []
    original_na = []
    seen = set()
    for summary in summaries:
        if not isinstance(summary, Mapping):
            raise K23Invalid("summary_type", expected="条件摘要映射",
                             actual=_brief(summary))
        key = summary.get("condition_key")
        role = summary.get("role")
        if type(key) is not str or not key:
            raise K23Invalid("summary_key_missing", role=role,
                             expected="非空字符串 condition_key", actual=_brief(key))
        if role not in _ROLES:
            raise K23Invalid("summary_role_invalid", condition_key=key,
                             expected=_ROLES, actual=_brief(role))
        if (key, role) in seen:
            raise K23Invalid("duplicate_condition_key", condition_key=key,
                             role=role, expected="每（条件, 角色）恰一份摘要",
                             actual="重复")
        seen.add((key, role))
        coverage = _summary_field(summary, "coverage")
        if coverage.get("verdict") != "PASS":
            failures.append(f"coverage[{key}]={coverage.get('verdict')!r}")
        f_ratio = _summary_field(summary, "f")
        if f_ratio.get("na"):
            if role == "null":
                failures.append(f"f[{key}]=NA with null role")
            else:
                original_na.append((key, f_ratio.get("den")))
        elif f_ratio.get("verdict") != "PASS":
            failures.append(f"f[{key}]={f_ratio.get('verdict')!r}")
        passed = summary.get("controls_pass")
        if type(passed) is not bool:
            failures.append(f"controls[{key}]={passed!r}（须为真正的 bool）")
        elif not passed:
            failures.append(f"controls[{key}]=False")
        problem = _evidence_problem(summary.get("control_evidence"), key, role)
        if problem is not None:
            failures.append(f"controls[{key}]={problem}")
    return {"pass": not failures, "failures": failures,
            "original_na": original_na}
