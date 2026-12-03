"""T236-b：D61 v2 基础合成生成器（真值与估计输入隔离）。

按 T236-a 勘误正文 v3（main blob ``15c38f2a…``；分支绑定核对记录见
``docs/research/t236-b-generator-2026-12-02.md``）实现：

- 逐格成本冻结向量（a v3 §2.2 K7）：``S1:A1 = 1/20``、``S1:A2 = 1/50``、
  ``S2:A2 = 1/10`` R；建池父格 ``S2:A1 = 1/20`` R（K8：用于生成与建池、按
  其自己的成本定义 null、不入白名单）。
- null 角色（a v3 §2.2 K9）：各格三个结局的均值全部等于该格自己的 ``c_j``，
  支持统一 ``[-2, 4]``；标签只表示结局类别。
- 异质性四档（a v3 §2.4 K18）：``H ∈ {hom, 200, 40, 4}``；有限 κ 每次重复对
  各格独立抽 ``Dirichlet(κ·q)``，零分量留零、只在正分量子空间抽样、只剩一个
  正分量取确定角点；不用"分量 < 0.01 即取消异质性"的捷径。
- 污染与边界结构（原设计 §4，a v3 §8.1 行 b 沿用）：P 块 S1 固定 ``q(1/10)``、
  S2 取 ``q(b_other)``，两动作相同设定；AW/AL/AT 全格确定角点，PW/PL/PT 仅
  S1 如此、S2 取 ``q(9/10)`` 且 H=hom。
- 收益三档（原设计 §4）：original 结局均值 ``(19/10, -21/20, 1/10)`` R、支持
  ``[0,4]/[-2,0]/[-1,1]``；low/high 为均值加等概率正负幅度
  ``(1/5,1/10,1/10)/(9/10,4/5,4/5)``；end 在支持两端取值、上端概率
  ``(μ-a)/(b-a)`` 保均值。null 幅度 low=1/10、high=4/5。
- 缺失与 K 边界（原设计 §5，a v3 §6.3）：``M ∈ {0, 3/10}`` 整日特征隐藏、
  与结局独立；K0/KT/KS/KI；KT 真值为变换后 ``p' = (p_win/2, p_loss/2,
  p_time/2 + 1/2)``（变换前真值仅诊断保存）；KS/KI 的目标仍为潜在完整日 EV，
  隐藏行保留计划日标记 ``(outcome, gross_r) = (None, None)``。
- AR(1) 日轨迹（a v3 §6.2 X2–X5）：每（条件, rep）平稳启动**一条**按全局日序
  推进的共享潜轨迹——``ζ_0 ~ N(0,1)``（平稳启动，不烧样本）、
  ``ζ_t = φ·ζ_{t-1} + √(1-φ²)·ε_t``、``U_t = Φ(ζ_t)``；同一重复内全部父格用
  同一天的 ``U_t`` 驱动结局（各格按自己的真值累积分布映射）；结局抽样、特征、
  污染、缺失等其他随机成分另分流。``φ = 0`` 时轨迹退化为独立日（基础块语义）。
- U2 控制口径（a v3 §3.2）：U2-fix 为 ``D ∈ {200, 400, 800}`` 的确定性六点
  分位样本（``u_i = (2i-1)/(2D)``，**较低点并列规则**：``u`` 恰落在累积边界
  归较低支持点），夹具只放 ``S1:A1/f0`` 单查询格，使池、父格与格层重合；
  U2-rand 为 ``N ∈ {400, 1600}``、每日特征 f0/f1 各 1/2 随机、q(.5)、R low、
  H hom、M 0、K0、C 1、``φ = 0`` 的随机平分条件（单一候选、无反向冲突的
  isolate 由计量端保证）。
- 隔离绊线：本模块**不导入任何估计器模块**（只 import 标准库与 numpy；
  ``tests/test_t236_generator.py`` 有 ast 静态断言）；真值对象
  ``TruthSet``/``CellTruth`` 与估计输入对象 ``EstimatorSample``/``SampleRow``
  是不相交的冻结类型，估计输入只含 标签/日 ID/特征态/支持契约/身份，不含任何
  真值字段，也不引用真值对象。
- 随机源：规范 JSON 键 -> SHA-256 前 16 字节整数种子 -> numpy PCG64
  ``Generator``（原设计 §7 的种子基 ``20261103`` 与版本标识
  ``d61-v2-design-01``；真值走 ``world`` 抽样流，样本走 ``sample-A/B`` 流，
  A/B 共享同一 world 真值）。逐流独立、与执行环境无关；e 的冻结运行以
  manifest 重新钉死键结构。

解析真值全部用 ``fractions.Fraction`` 按十进制字面量精确计算（EV =
Σ p·mean），不是抽样统计；样本行的毛 r 与轨迹驱动是 binary64。
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math

from numpy.random import Generator, PCG64

_F = Fraction

SEED_BASE = 20261103
PROTOCOL_VERSION = "d61-v2-design-01"

OUTCOMES = ("win", "loss", "time")
FEATURE_STATES = ("f0", "f1", "na")
PAIRS = (("S1", "A1"), ("S1", "A2"), ("S2", "A1"), ("S2", "A2"))
WHITELIST_PAIRS = (("S1", "A1"), ("S1", "A2"), ("S2", "A2"))
POOL_PARENT_PAIR = ("S2", "A1")

# a v3 §2.2 K7/K8：逐格成本冻结向量（同一对的各特征态沿用该值）。
PAIR_COSTS = {
    ("S1", "A1"): Fraction(1, 20),
    ("S1", "A2"): Fraction(1, 50),
    ("S2", "A2"): Fraction(1, 10),
    ("S2", "A1"): Fraction(1, 20),
}

# 原设计 §4 的支持契约（estimator 输入携带；null 统一 [-2, 4]，K9）。
SUPPORT_ORIGINAL = {
    "win": (Fraction(0), Fraction(4)),
    "loss": (Fraction(-2), Fraction(0)),
    "time": (Fraction(-1), Fraction(1)),
}
SUPPORT_NULL = {name: (Fraction(-2), Fraction(4)) for name in OUTCOMES}

# 原设计 §4：original 三档共同的结局均值与档内幅度。
ORIGINAL_MEANS = {
    "win": Fraction(19, 10),
    "loss": Fraction(-21, 20),
    "time": Fraction(1, 10),
}
LOW_AMPS = {"win": Fraction(1, 5), "loss": Fraction(1, 10), "time": Fraction(1, 10)}
HIGH_AMPS = {"win": Fraction(9, 10), "loss": Fraction(4, 5), "time": Fraction(4, 5)}
NULL_AMPS = {"low": Fraction(1, 10), "high": Fraction(4, 5)}

R_LEVELS = ("low", "high", "end")
K_LEVELS = ("K0", "KT", "KS", "KI")
H_LEVELS = ("hom", 200, 40, 4)
C_LEVELS = (1, 3, 10)
M_LEVELS = (Fraction(0), Fraction(3, 10))
PHI_LEVELS = (Fraction(0), Fraction(1, 5), Fraction(1, 2))
BLOCKS = ("G", "B", "P", "T", "stress", "u2_fix", "u2_rand")
ROLES = ("original", "null")
STRUCTURES = ("AW", "AL", "AT", "PW", "PL", "PT")

# 已登记的 b 取值集合（G/T 主档 .34；P 污染源 .1、b_other ∈ {0,.5,1}；
# B/PW-PL-PT 对照 .9；U2 夹具 .5；角点 0/1）。
_B_VALUES = (Fraction(0), Fraction(1, 10), Fraction(17, 50),
             Fraction(1, 2), Fraction(9, 10), Fraction(1))
_B_OTHER_VALUES = (Fraction(0), Fraction(1, 2), Fraction(1))

# K 边界概率（原设计 §5）。
KT_FLIP = Fraction(1, 2)
KS_HIDE = Fraction(1, 2)
KI_HIDE_PROBS = {"win": Fraction(3, 4), "loss": Fraction(1, 4), "time": Fraction(1, 2)}

# a v3 §3.2 冻结的 U2 夹具规模。
U2_FIX_DAYS = (200, 400, 800)
U2_RAND_DAYS = (400, 1600)

SAMPLE_DRAWS = ("sample-A", "sample-B")

_STRUCTURE_CORNERS = {
    "AW": ("win", "loss", "time"),
    "AL": ("loss", "win", "time"),
    "AT": ("time", "win", "loss"),
    "PW": ("win", "loss", "time"),
    "PL": ("loss", "win", "time"),
    "PT": ("time", "win", "loss"),
}

_SQRT2 = math.sqrt(2.0)


def _dec(value: object) -> Fraction:
    """把登记的数值档按十进制字面量精确解释（0.34 -> 17/50）。"""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"numeric level must be int/float/str/Fraction: {value!r}")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("numeric level must be finite")
    try:
        text = value if isinstance(value, str) else str(value)
        return Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"cannot interpret decimal level: {value!r}") from exc


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def parent_probabilities(b: Fraction) -> tuple[Fraction, Fraction, Fraction]:
    """原设计 §4 的父均值 q(b) = (b, 0.85·(1-b), 0.15·(1-b))，精确分数。"""
    one_minus = Fraction(1) - b
    return (b, Fraction(17, 20) * one_minus, Fraction(3, 20) * one_minus)


@dataclass(frozen=True)
class ConditionSpec:
    """条件身份（块、角色、因子档）。``key()`` 是进种子的规范 JSON 串。"""

    block: str
    role: str
    n_days: int
    h_level: object
    b: Fraction
    b_other: Fraction | None
    structure: str | None
    r_level: str
    k_level: str
    m_level: Fraction
    c_level: int
    phi: Fraction

    def key(self) -> str:
        payload = {
            "b": str(self.b),
            "block": self.block,
            "c": str(self.c_level),
            "h": str(self.h_level),
            "k": self.k_level,
            "m": str(self.m_level),
            "n": str(self.n_days),
            "phi": str(self.phi),
            "r": self.r_level,
            "role": self.role,
        }
        if self.b_other is not None:
            payload["b_other"] = str(self.b_other)
        if self.structure is not None:
            payload["structure"] = self.structure
        return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True)


def make_condition(*, block: str = "G", role: str = "original", n_days: int,
                   h_level: object = "hom", b: object = 0.34,
                   b_other: object | None = None, structure: str | None = None,
                   r_level: str = "low", k_level: str = "K0",
                   m_level: object = 0.0, c_level: int = 1,
                   phi: object = 0.0) -> ConditionSpec:
    """构造并校验一个条件；值域按本模块登记集合，块级规则按 a v3 冻结项。

    块 × 因子的完整网格（原设计 §6 表）是 e 的冻结运行 manifest 的枚举职责，
    这里只核：登记值集合、B 块的结构/hom/收益档、P 块的污染源与 b_other、
    stress 块的 φ、U2 两夹具的完整冻结（a v3 §3.2）。
    """
    _require(block in BLOCKS, f"unknown block: {block!r}")
    _require(role in ROLES, f"unknown role: {role!r}")
    _require(type(n_days) is int and n_days >= 1,
             f"n_days must be a positive builtin int: {n_days!r}")
    _require(h_level == "hom" or (type(h_level) is int and h_level in H_LEVELS),
             f"h_level must be 'hom' or one of {H_LEVELS[1:]}: {h_level!r}")
    _require(r_level in R_LEVELS, f"unknown r_level: {r_level!r}")
    _require(k_level in K_LEVELS, f"unknown k_level: {k_level!r}")
    _require(c_level in C_LEVELS and type(c_level) is int,
             f"c_level must be one of {C_LEVELS}: {c_level!r}")
    b_dec = _dec(b)
    _require(b_dec in _B_VALUES, f"b not a registered level: {b!r}")
    m_dec = _dec(m_level)
    _require(m_dec in M_LEVELS, f"m_level not a registered level: {m_level!r}")
    phi_dec = _dec(phi)
    _require(phi_dec in PHI_LEVELS, f"phi not a registered level: {phi!r}")

    structure_dec = structure
    b_other_dec = None
    if block == "B":
        _require(structure_dec in STRUCTURES,
                 f"B block requires a boundary structure: {structure!r}")
        _require(h_level == "hom", "B block is boundary structures with H=hom")
        _require(r_level in ("high", "end"), "B block R grid is {high, end}")
        _require(b_other is None, "B block has no b_other factor")
    else:
        _require(structure_dec is None,
                 f"only the B block carries a structure: {structure!r}")
    if block == "P":
        _require(b_dec == Fraction(1, 10), "P block fixes S1 contamination q(1/10)")
        _require(b_other is not None, "P block requires b_other")
        b_other_dec = _dec(b_other)
        _require(b_other_dec in _B_OTHER_VALUES,
                 f"b_other not a registered level: {b_other!r}")
    else:
        _require(b_other is None, f"only the P block carries b_other: {b_other!r}")
    if block == "stress":
        _require(phi_dec in (Fraction(1, 5), Fraction(1, 2)),
                 "stress block phi is frozen at {0.2, 0.5} (a v3 X7)")
    elif phi_dec != 0:
        _require(False, f"only the stress block carries AR(1) phi: {phi!r}")
    if block in ("u2_fix", "u2_rand"):
        _require(role == "original", "U2 fixtures are original-role conditions")
        _require(b_dec == Fraction(1, 2), "U2 fixtures bind q(1/2)")
        _require(h_level == "hom" and r_level == "low" and m_dec == 0
                 and k_level == "K0" and c_level == 1 and phi_dec == 0,
                 "U2 fixtures bind H=hom, R low, M 0, K0, C 1, phi 0")
        if block == "u2_fix":
            _require(n_days in U2_FIX_DAYS,
                     f"u2_fix D is frozen at {U2_FIX_DAYS}: {n_days!r}")
        else:
            _require(n_days in U2_RAND_DAYS,
                     f"u2_rand N is frozen at {U2_RAND_DAYS}: {n_days!r}")

    return ConditionSpec(
        block=block, role=role, n_days=n_days, h_level=h_level, b=b_dec,
        b_other=b_other_dec, structure=structure_dec, r_level=r_level,
        k_level=k_level, m_level=m_dec, c_level=c_level, phi=phi_dec,
    )


# ---------------------------------------------------------------- 随机源

def _canonical_json(parts: list) -> str:
    return json.dumps([SEED_BASE, PROTOCOL_VERSION, *parts], sort_keys=True,
                      separators=(",", ":"), ensure_ascii=True)


def seed_int(parts: list) -> int:
    """原设计 §7：SHA-256(UTF8(规范 JSON)) 前 16 字节大端整数。"""
    return int.from_bytes(
        hashlib.sha256(_canonical_json(parts).encode("utf-8")).digest()[:16],
        "big")


def _stream_rng(parts: list) -> Generator:
    return Generator(PCG64(seed_int(parts)))


def ar1_innovations(condition: ConditionSpec, rep: int, *,
                    draw: str = "sample-A") -> tuple[float, ...]:
    """共享结局流的平稳白噪声创新 ε_t（PCG64 ziggurat 正态，纯 binary64）。"""
    _require_draw(draw)
    rng = _stream_rng([condition.key(), rep, draw, "outcome", "global"])
    return tuple(float(x) for x in rng.standard_normal(condition.n_days))


def latent_series(condition: ConditionSpec, rep: int, *,
                  draw: str = "sample-A") -> tuple[float, ...]:
    """潜高斯 AR(1) 轨迹 ζ_t（平稳启动：ζ_0 = ε_0 ~ N(0,1)，无烧样本）。"""
    eps = ar1_innovations(condition, rep, draw=draw)
    phi = float(condition.phi)
    if phi == 0.0:
        return eps
    scale = math.sqrt(1.0 - phi * phi)
    zeta = [0.0] * len(eps)
    zeta[0] = eps[0]
    for t in range(1, len(eps)):
        zeta[t] = phi * zeta[t - 1] + scale * eps[t]
    return tuple(zeta)


def day_drivers(condition: ConditionSpec, rep: int, *,
                draw: str = "sample-A") -> tuple[float, ...]:
    """共享日驱动 U_t = Φ(ζ_t)；同条件同 rep 的全部父格共用该序列。"""
    return tuple(
        0.5 * (1.0 + math.erf(z / _SQRT2))
        for z in latent_series(condition, rep, draw=draw))


def _require_draw(draw: str) -> None:
    _require(draw in SAMPLE_DRAWS,
             f"sample draw must be one of {SAMPLE_DRAWS}: {draw!r}")


# ---------------------------------------------------------------- 真值

def _parent_probabilities(condition: ConditionSpec,
                          pair: tuple[str, str]) -> tuple[Fraction, ...]:
    """hom 层父均值：结构角点/污染源/常规 q(b)。"""
    if condition.structure is not None:
        corner_order = _STRUCTURE_CORNERS[condition.structure]
        corner = tuple(_F(1) if name == corner_order[0] else _F(0)
                       for name in OUTCOMES)
        if condition.structure.startswith("A") or pair[0] == "S1":
            return corner
        return parent_probabilities(_F(9, 10))
    if condition.block == "P":
        source = condition.b if pair[0] == "S1" else condition.b_other
        return parent_probabilities(source)
    return parent_probabilities(condition.b)


def _cell_probabilities(condition: ConditionSpec, rep: int,
                        pair: tuple[str, str],
                        feature: str) -> tuple[Fraction, ...]:
    """（对, 特征）格的真值概率；na 为 f0/f1 等权混合（原设计 §2/§5）。"""
    if feature == "na":
        f0 = _cell_probabilities(condition, rep, pair, "f0")
        f1 = _cell_probabilities(condition, rep, pair, "f1")
        return tuple((a + b) / 2 for a, b in zip(f0, f1))
    parent = _parent_probabilities(condition, pair)
    if condition.h_level == "hom":
        return tuple(parent)
    kappa = int(condition.h_level)
    alpha = [kappa * p for p in parent]
    positive = [a for a in alpha if a > 0]
    if len(positive) <= 1:
        # 零分量留零；只剩一个正分量取确定角点（不消耗随机流）。
        return tuple(_F(1) if a > 0 else _F(0) for a in alpha)
    rng = _stream_rng([condition.key(), rep, "world", "truth",
                       f"{pair[0]}:{pair[1]}", feature])
    drawn = rng.dirichlet([float(a) for a in positive])
    values = []
    index = 0
    for a in alpha:
        if a > 0:
            values.append(_F(float(drawn[index])))
            index += 1
        else:
            values.append(_F(0))
    return tuple(values)


def _kt_transform(p: tuple[Fraction, ...]) -> tuple[Fraction, ...]:
    """原设计 §5：KT 变换 p' = (p_win/2, p_loss/2, p_time/2 + 1/2)。"""
    return (p[0] / 2, p[1] / 2, p[2] / 2 + _F(1, 2))


def _outcome_means(condition: ConditionSpec,
                   pair: tuple[str, str]) -> tuple[Fraction, Fraction, Fraction]:
    """结局收益分布均值：original 三档共同 (1.90, -1.05, 0.10)；
    null 每个结局均值都是该格自己的 c_j（K9）。"""
    if condition.role == "null":
        cost = PAIR_COSTS[pair]
        return (cost, cost, cost)
    return (ORIGINAL_MEANS["win"], ORIGINAL_MEANS["loss"], ORIGINAL_MEANS["time"])


@dataclass(frozen=True)
class CellTruth:
    """单个查询格的真值：结局概率、结局收益分布均值、解析 EV（精确分数）。"""

    probabilities: tuple[Fraction, Fraction, Fraction]
    means: tuple[Fraction, Fraction, Fraction]
    theta: Fraction


@dataclass(frozen=True)
class TruthSet:
    """生成器真值（计量端专用；估计器不得接收本类型或其字段）。"""

    condition_key: str
    rep: int
    cells: tuple[tuple[tuple[str, str, str], CellTruth], ...]
    costs: tuple[tuple[tuple[str, str], Fraction], ...]
    is_null: bool
    kt_pre_cells: tuple[tuple[tuple[str, str, str], CellTruth], ...] | None

    def cell(self, pair: tuple[str, str], feature: str) -> CellTruth:
        for key, value in self.cells:
            if key == (pair[0], pair[1], feature):
                return value
        raise KeyError((pair, feature))

    def cost(self, pair: tuple[str, str]) -> Fraction:
        for key, value in self.costs:
            if key == pair:
                return value
        raise KeyError(pair)


def _theta(p: tuple[Fraction, ...],
           means: tuple[Fraction, ...]) -> Fraction:
    total = _F(0)
    for prob, mean in zip(p, means):
        total += prob * mean
    return total


def build_truth(condition: ConditionSpec, rep: int) -> TruthSet:
    """（条件, rep）的真值：12 格（4 对 × f0/f1/na）+ 成本向量 + null 旗标。

    null 旗标按 a v3 §2.1 K4：全部白名单候选的真毛 EV ≤ 自己的 ``c_j``；
    KT 条件的 cells 存变换后真值、``kt_pre_cells`` 存变换前（仅诊断）。
    """
    cells: list[tuple[tuple[str, str, str], CellTruth]] = []
    pre_cells: list[tuple[tuple[str, str, str], CellTruth]] = []
    for pair in PAIRS:
        means = _outcome_means(condition, pair)
        raw = {feature: _cell_probabilities(condition, rep, pair, feature)
               for feature in ("f0", "f1")}
        raw["na"] = tuple((a + b) / 2 for a, b in zip(raw["f0"], raw["f1"]))
        for feature in FEATURE_STATES:
            p = raw[feature]
            if condition.k_level == "KT":
                pre_cells.append(((pair[0], pair[1], feature),
                                  CellTruth(probabilities=p, means=means,
                                            theta=_theta(p, means))))
                p = _kt_transform(p)
            cells.append(((pair[0], pair[1], feature),
                          CellTruth(probabilities=p, means=means,
                                    theta=_theta(p, means))))
    whitelist = set(WHITELIST_PAIRS)
    is_null = all(cell.theta <= PAIR_COSTS[(key[0], key[1])]
                  for key, cell in cells if (key[0], key[1]) in whitelist)
    costs = tuple(((pair[0], pair[1]), PAIR_COSTS[pair]) for pair in PAIRS)
    return TruthSet(
        condition_key=condition.key(), rep=rep, cells=tuple(cells),
        costs=costs, is_null=is_null,
        kt_pre_cells=tuple(pre_cells) if pre_cells else None,
    )


def analytic_cell_truth(condition: ConditionSpec, pair: tuple[str, str],
                        feature: str) -> CellTruth:
    """hom 条件的单格解析真值（与 rep 无关）；有限 H 无单一解析值，拒绝。"""
    _require(condition.h_level == "hom",
             "finite-H truth is per-rep; only H=hom has an analytic cell")
    means = _outcome_means(condition, pair)
    p = _parent_probabilities(condition, pair)
    if condition.k_level == "KT":
        p = _kt_transform(p)
    return CellTruth(probabilities=p, means=means, theta=_theta(p, means))


# ---------------------------------------------------------------- 估计输入

@dataclass(frozen=True)
class SampleRow:
    """估计器输入行：只有 标签/日 ID/局面/动作/特征态/毛 r（无真值字段）。"""

    day_id: int
    situation: str
    action: str
    feature: str
    outcome: str | None
    gross_r: float | None


@dataclass(frozen=True)
class EstimatorSample:
    """估计器输入对象：标签、日 ID、特征态、支持契约与条件身份。

    与 :class:`TruthSet` 在类型上分立；本对象不携带、不引用任何真值。
    """

    rows: tuple[SampleRow, ...]
    support: tuple[tuple[str, float, float], ...]
    condition_key: str
    rep: int


@dataclass(frozen=True)
class DrawBundle:
    """一次（条件, rep, draw）的产物：估计输入样本 + 真值（分立类型）。"""

    sample: EstimatorSample
    truth: TruthSet


def _support_contract(condition: ConditionSpec) -> tuple[tuple[str, float, float], ...]:
    table = SUPPORT_NULL if condition.role == "null" else SUPPORT_ORIGINAL
    return tuple((name, float(lo), float(hi))
                 for name, (lo, hi) in table.items())


def _outcome_from(u: Fraction, p: tuple[Fraction, ...]) -> str:
    """共享驱动 U 经该格真值累积分布映射到结局（固定 win/loss/time 序）。"""
    first = p[0]
    second = p[0] + p[1]
    if u < first:
        return "win"
    if u < second:
        return "loss"
    return "time"


def _return_for(condition: ConditionSpec, pair: tuple[str, str],
                outcome: str, u: Fraction) -> Fraction:
    """结局内收益：low/high 均值 ± 档幅度（等概率）；end 支持两端、
    上端概率 (μ-a)/(b-a) 保均值；null 均值为该格 c_j、支持统一 [-2,4]。"""
    half = _F(1, 2)
    if condition.role == "null":
        cost = PAIR_COSTS[pair]
        lo, hi = SUPPORT_NULL[outcome]
        if condition.r_level == "end":
            p_up = (cost - lo) / (hi - lo)
            return hi if u < p_up else lo
        amp = NULL_AMPS[condition.r_level]
        return cost - amp if u < half else cost + amp
    lo, hi = SUPPORT_ORIGINAL[outcome]
    mean = ORIGINAL_MEANS[outcome]
    if condition.r_level == "end":
        p_up = (mean - lo) / (hi - lo)
        return hi if u < p_up else lo
    amp = (LOW_AMPS if condition.r_level == "low" else HIGH_AMPS)[outcome]
    return mean - amp if u < half else mean + amp


# ----------------------------------------------- U2-fix 确定性六点分位样本

# 升序六点（q(1/2)、R low）：点、结局与逐点概率（精确分数）。
_U2_FIX_POINTS = (
    (_F(-23, 20), "loss"),
    (_F(-19, 20), "loss"),
    (_F(0), "time"),
    (_F(1, 5), "time"),
    (_F(17, 10), "win"),
    (_F(21, 10), "win"),
)
_U2_FIX_PROBS = (_F(17, 80), _F(17, 80), _F(3, 80), _F(3, 80), _F(1, 4), _F(1, 4))


def u2_fix_quotas(days: int) -> tuple[int, int, int, int, int, int]:
    """较低点并列规则的逐点配额：u_i = (2i-1)/(2D) 落在累积边界归较低点。

    前缀计数 = #{i : u_i ≤ cum_k} = floor((2·D·cum_k + 1) / 2)（精确分数）；
    手算值（a v3 §3.2 冻结）：200 -> 43/42/8/7/50/50、400 -> 85/85/15/15/100/100、
    800 -> 170/170/30/30/200/200。
    """
    prefixes = []
    cumulative = _F(0)
    for prob in _U2_FIX_PROBS:
        cumulative += prob
        t = _F(2 * days) * cumulative + 1
        prefixes.append(t.numerator // t.denominator // 2)
    return (prefixes[0], prefixes[1] - prefixes[0], prefixes[2] - prefixes[1],
            prefixes[3] - prefixes[2], prefixes[4] - prefixes[3],
            prefixes[5] - prefixes[4])


def _u2_fix_sample(condition: ConditionSpec) -> EstimatorSample:
    rows: list[SampleRow] = []
    day_id = 0
    for (value, outcome), quota in zip(_U2_FIX_POINTS,
                                       u2_fix_quotas(condition.n_days)):
        for step in range(quota):
            rows.append(SampleRow(day_id=day_id + step, situation="S1",
                                  action="A1", feature="f0", outcome=outcome,
                                  gross_r=float(value)))
        day_id += quota
    return EstimatorSample(rows=tuple(rows),
                           support=_support_contract(condition),
                           condition_key=condition.key(), rep=0)


# ---------------------------------------------------------------- 生成

def generate(condition: ConditionSpec, rep: int, *,
             draw: str = "sample-A") -> DrawBundle:
    """生成一个（条件, rep, draw）：估计输入样本 + 真值（分立类型返回）。

    每条件每重复共用一条平稳 AR(1) 日轨迹（``day_drivers``）；同日全部父格由
    同一个 ``U_t`` 驱动结局；特征、缺失、K、收益各走独立流；C 复制把同日同格
    记录逐字段复制 ``c_level`` 遍。u2_fix 无随机成分（确定性六点样本）。
    """
    _require_draw(draw)
    truth = build_truth(condition, rep)
    if condition.block == "u2_fix":
        return DrawBundle(sample=_u2_fix_sample(condition), truth=truth)
    n_days = condition.n_days
    feature_rng = _stream_rng([condition.key(), rep, draw, "feature", "global"])
    missing_rng = _stream_rng([condition.key(), rep, draw, "missing", "global"])
    feature_draws = tuple(float(x) for x in feature_rng.random(n_days))
    missing_draws = tuple(float(x) for x in missing_rng.random(n_days))
    drivers = day_drivers(condition, rep, draw=draw)
    k_rngs = {pair: _stream_rng([condition.key(), rep, draw, "K",
                                 f"{pair[0]}:{pair[1]}"]) for pair in PAIRS}
    r_rngs = {pair: _stream_rng([condition.key(), rep, draw, "return",
                                 f"{pair[0]}:{pair[1]}"]) for pair in PAIRS}
    k_draws = {pair: tuple(float(x) for x in k_rngs[pair].random(n_days))
               for pair in PAIRS}
    r_draws = {pair: tuple(float(x) for x in r_rngs[pair].random(n_days))
               for pair in PAIRS}
    drawing_cells = truth.kt_pre_cells if truth.kt_pre_cells is not None else truth.cells

    def drawing_probabilities(pair: tuple[str, str], feature: str):
        for key, cell in drawing_cells:
            if key == (pair[0], pair[1], feature):
                return cell.probabilities
        raise KeyError((pair, feature))

    rows: list[SampleRow] = []
    for t in range(n_days):
        raw_feature = "f0" if feature_draws[t] < 0.5 else "f1"
        feature = ("na" if _F(missing_draws[t]) < condition.m_level
                   else raw_feature)
        u = _F(drivers[t])
        for pair in PAIRS:
            outcome = _outcome_from(u, drawing_probabilities(pair, feature))
            visible_outcome = outcome
            hidden = False
            u_k = _F(k_draws[pair][t])
            if condition.k_level == "KT":
                if u_k < KT_FLIP:
                    visible_outcome = "time"
            elif condition.k_level == "KS":
                hidden = u_k < KS_HIDE
            elif condition.k_level == "KI":
                hidden = u_k < KI_HIDE_PROBS[outcome]
            if hidden:
                outcome_field = None
                gross_field = None
            else:
                gross_field = float(_return_for(
                    condition, pair, visible_outcome, _F(r_draws[pair][t])))
                outcome_field = visible_outcome
            row = SampleRow(day_id=t, situation=pair[0], action=pair[1],
                            feature=feature, outcome=outcome_field,
                            gross_r=gross_field)
            rows.extend([row] * condition.c_level)
    sample = EstimatorSample(rows=tuple(rows), support=_support_contract(condition),
                             condition_key=condition.key(), rep=rep)
    return DrawBundle(sample=sample, truth=truth)
