"""T234 纯合成预研：种子、状态链、结局生成与 73 条件情景表（方案 v4 §2.1、§2.4、§2.5、§3.3、§4.2、§4.4）。

种子（第五份裁定、第六份裁决第 6 项冻结）：
- 种子基 20261201、版本 t234-a4-synth-01、RNG PCG64。
- 键 [种子基, 版本, block, scenario, hypothesis_id, rep, stream, hour] 经规范
  JSON（ASCII、紧凑分隔、无空白）取 SHA-256 前 16 字节大端整数。
- 无小时分量用 −1；固定几何的状态日历生成用 rep = −1。
- 流：truth、situation、atr、direction、pairing、permutation（结局先行档加
  outcome）。direction 流登记但当前情景单一方向（+1）不消耗；pairing 流登记
  但匹配器完全确定（等距取早已写死），同样不消耗。估计端拿不到 truth 流
  （matcher_view 只放行 flags/band）。

状态链（§2.4 冻结值）：
- i.i.d. 档（L_s=1）：P(0→1)=r、P(1→0)=1−r；持续档（L_s=5）：
  P(1→0)=1/5、P(0→1)=r/[5(1−r)]；首日状态从平稳分布（边际 r）抽，无烧入。
- ATR：对称两档链 P(换档)=.05，平稳各半。

结局（§2.1、§3.3）：
- 注入档：ζ_t 按触发日日历位置阈值化，P(X=+1)=(π_d+Δp)/2、
  P(X=−1)=(π_d−Δp)/2、P(X=0)=1−π_d；结构 d0/ar2/ar5/b3/b10（κ=.5）。
- C1：两条相互独立的块 10、κ=.5 潜过程（同阈值、边际 .25）——第一条出伪
  触发标志（situation 流）、第二条出热/冷状态（outcome 流）；赢率 .40+.05×热。
  L_s 不适用（第六份裁决第 7 项）。
- C2：赢率 .40（低档）/.45（高档），两端同公式；并给每个触发日距离 2 处
  （在日历内且非触发日时）强制放一个错档日。
- A-2：块/日期/日期小时三项独立标准正态，端点潜量 = √.5·B + .5·E_date +
  .5·E_date,hour（同一（日期,小时）任何角色同一取值）；两小时各以 .25 独立
  触发（小时分量进键尾）；赢标签以 .40 边际阈值化。

只用标准库与 numpy；不读任何数据。
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np

from . import calendar as t234cal

# ---------------------------------------------------------------- 冻结常量

SEED_BASE = 20261201
VERSION = "t234-a4-synth-01"
RNG_NAME = "PCG64"
STREAMS = ("truth", "situation", "atr", "direction", "pairing", "permutation",
           "outcome")
FIXED_GEOMETRY_REP = -1
# 修8（审核①裁决）：四个固定几何条件（P28、N0-339、N2-339×b3/b10）共用
# 整份状态日历——ATR 档的流键统一为 [GEOM, FIXED339, 1, rep=-1, atr]，
# 不再含各自情景名，保证 band 数组逐位相同（共用触发日历 + 共同 ATR 状态）
FIXED_GEOMETRY_ATR_BLOCK = "GEOM"
FIXED_GEOMETRY_ATR_SCENARIO = "FIXED339"


def fixed_geometry_atr_rng() -> np.random.Generator:
    """固定几何共用 ATR 流（rep=-1；四个条件同键 → 同 band）。"""
    return rng(FIXED_GEOMETRY_ATR_SCENARIO, 1, FIXED_GEOMETRY_REP,
               "atr", block=FIXED_GEOMETRY_ATR_BLOCK)
SPARSE_R = 0.50
A2_HOUR_RATE = 0.25
A2_DAY_RATE = 1.0 - (1.0 - A2_HOUR_RATE) ** 2  # .4375
C2_WIN_LOW = 0.40
C2_WIN_HIGH = 0.45
C1_WIN_BASE = 0.40
C1_WIN_HOT = 0.05
BLOCK_KAPPA = 0.5

_ND = NormalDist()


def norm_cdf(x: float) -> float:
    return _ND.cdf(x)


def norm_ppf(p: float) -> float:
    return _ND.inv_cdf(p)


# ---------------------------------------------------------------- 种子


def seed_key(*, block: str, scenario: str, hypothesis_id: int, rep: int,
             stream: str, hour: int = -1) -> list:
    """规范键 [种子基, 版本, block, scenario, hypothesis_id, rep, stream, hour]。"""
    if stream not in STREAMS:
        raise ValueError(f"未知流：{stream!r}")
    return [SEED_BASE, VERSION, str(block), str(scenario), int(hypothesis_id),
            int(rep), stream, int(hour)]


def canonical_key_bytes(key: list) -> bytes:
    """规范 JSON：ASCII、紧凑分隔、无空白。"""
    return json.dumps(key, ensure_ascii=True, separators=(",", ":")).encode("utf-8")


def seed_int(key: list) -> int:
    """SHA-256（UTF-8 字节）前 16 字节按大端取整数。"""
    return int.from_bytes(hashlib.sha256(canonical_key_bytes(key)).digest()[:16], "big")


def rng(scenario: str, hypothesis_id: int, rep: int, stream: str, hour: int = -1,
        *, block: str | None = None) -> np.random.Generator:
    """一站式 PCG64 流。block 缺省时从情景表查（未知情景须显式给 block）。"""
    blk = block if block is not None else SCENARIOS[scenario].block
    return np.random.Generator(
        np.random.PCG64(seed_int(seed_key(block=blk, scenario=scenario,
                                          hypothesis_id=hypothesis_id, rep=rep,
                                          stream=stream, hour=hour))))


# ---------------------------------------------------------------- 状态链


def chain_transitions(r: float, l_s: int) -> tuple[float, float]:
    """(P(0→1), P(1→0))：i.i.d. 档 (r, 1−r)；持续档 (r/[5(1−r)], 1/5)。"""
    if l_s == 1:
        return (r, 1.0 - r)
    if l_s == 5:
        return (r / (5.0 * (1.0 - r)), 0.2)
    raise ValueError(f"L_s 只允许 1 或 5，得到 {l_s!r}")


def situation_chain(n: int, r: float, l_s: int | None, rng: np.random.Generator) -> np.ndarray:
    """局面触发链；l_s=None 仅用于 C1（触发来自潜过程，不走本链）。"""
    p01, p10 = chain_transitions(r, l_s or 1)
    out = np.empty(n, dtype=np.int8)
    cur = 1 if rng.random() < r else 0  # 平稳启动（边际 r）
    out[0] = cur
    u = rng.random(n - 1)
    for i in range(1, n):
        p_switch = p01 if cur == 0 else p10
        if u[i - 1] < p_switch:
            cur = 1 - cur
        out[i] = cur
    return out


def atr_chain(n: int, rng: np.random.Generator) -> np.ndarray:
    """ATR 对称两档链：P(换档)=.05，平稳各半（首日 Bernoulli(.5)）。"""
    out = np.empty(n, dtype=np.int8)
    cur = int(rng.integers(0, 2))
    out[0] = cur
    u = rng.random(n - 1)
    for i in range(1, n):
        if u[i - 1] < 0.05:
            cur = 1 - cur
        out[i] = cur
    return out


def block_ids(n: int, mean_len: int, rng: np.random.Generator) -> np.ndarray:
    """块序号数组：块长几何分布（均值 mean_len），块起点与月界无关。"""
    p = 1.0 / mean_len
    ids = np.empty(n, dtype=np.int64)
    pos = 0
    blk = 0
    while pos < n:
        length = int(rng.geometric(p))
        end = min(n, pos + length)
        ids[pos:end] = blk
        blk += 1
        pos = end
    return ids


def _block_latents(n: int, mean_len: int, rng: np.random.Generator) -> np.ndarray:
    """块 10、κ=.5 潜过程：ζ = √(1−κ)·b + √κ·ε（κ=.5 → 两项各 √.5）。"""
    ids = block_ids(n, mean_len, rng)
    b = rng.standard_normal(int(ids[-1]) + 1)
    eps = rng.standard_normal(n)
    return np.sqrt(1.0 - BLOCK_KAPPA) * b[ids] + np.sqrt(BLOCK_KAPPA) * eps


def truth_latents(n: int, structure: str, rng: np.random.Generator) -> np.ndarray:
    """注入档的潜高斯 ζ_t（按生成链的交易日序号；§2.2）。"""
    if structure == "d0":
        return rng.standard_normal(n)
    if structure in ("ar2", "ar5"):
        phi = 0.2 if structure == "ar2" else 0.5
        eps = rng.standard_normal(n)
        z = np.empty(n)
        z[0] = eps[0]  # 平稳启动：首日取标准正态（平稳边缘 N(0,1)、方差 1；审核①裁决第 5 项——原 1/(1−φ²) 的 25/24、4/3 撤销）
        scale = math.sqrt(1.0 - phi * phi)
        for i in range(1, n):
            z[i] = phi * z[i - 1] + scale * eps[i]
        return z
    if structure in ("b3", "b10"):
        return _block_latents(n, 3 if structure == "b3" else 10, rng)
    raise ValueError(f"未知结构：{structure!r}")


def pair_diffs(zeta: np.ndarray, trig_idx: np.ndarray, pi_d: float,
               delta_p: float) -> np.ndarray:
    """X ∈ {−1,0,+1}：U=Φ(ζ) 阈值化（§2.2 冻结式）。"""
    c_up = (pi_d + delta_p) / 2.0
    c_dn = (pi_d - delta_p) / 2.0
    u = np.fromiter((_ND.cdf(float(v)) for v in zeta[trig_idx]), float,
                    len(trig_idx))
    x = np.zeros(len(trig_idx), dtype=np.int8)
    x[u <= c_up] = 1
    x[u >= 1.0 - c_dn] = -1
    return x


# ---------------------------------------------------------------- C1 / C2


def c1_processes(n: int, rng_situation: np.random.Generator,
                 rng_outcome: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """C1：两条相互独立的块 10、κ=.5 潜过程，同一阈值 inv_cdf(.25) 产生
    边际 .25 的伪触发标志与热/冷状态（同分布、同持续、相互独立）。"""
    thr = _ND.inv_cdf(0.25)

    def _flag(latents):
        return (latents <= thr).astype(np.int8)

    flags = _flag(_block_latents(n, 10, rng_situation))  # 伪触发（situation 流）
    hot = _flag(_block_latents(n, 10, rng_outcome))      # 热/冷（outcome 流）
    return flags, hot


def c1_wins(hot: np.ndarray, rng_outcome: np.random.Generator) -> np.ndarray:
    """C1 赢率 = .40 + .05×1{热}（两端日期同公式）。"""
    p = C1_WIN_BASE + C1_WIN_HOT * hot
    return (rng_outcome.random(len(hot)) < p).astype(np.int8)


def c2_force_decoys(flags: np.ndarray, band: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """C2 故意放入错档日（审核①裁决二批准的 claim-once 构造）：触发日按
    升序冻结，依次尝试 t+2、t−2，只认领日历内、非触发、尚未认领的日子；
    同档才翻档，认领后锁定；两侧都不可用如实记未认领。返回 (错档后的档位
    数组, 认领掩码, 每触发日认领的候选日（未认领为 −1）, 合法候选总数——
    各触发日在认领时点检查到的合格位（日历内、非触发、未认领）计数)。
    赢率按错档后的同一档位生成——匹配器看到的档 = 真档，规格正确的匹配器
    下 E[X]=0 不变；逐条件报认领数／触发数及合法候选数（runner 记账）。"""
    band2 = band.copy()
    n = len(band2)
    claimed = np.zeros(n, dtype=bool)
    claim_of = np.full(n, -1, dtype=np.int64)
    eligible = 0
    for t in np.flatnonzero(flags == 1):
        t = int(t)
        elig_here = 0
        for c in (t + 2, t - 2):
            if 0 <= c < n and flags[c] == 0 and not claimed[c]:
                elig_here += 1  # 该触发日在认领时点检查到的合格位（两侧都数）
                if claim_of[t] == -1:
                    # 首个合格位：认领（同档才翻档，认领后锁定）
                    claimed[c] = True
                    if band2[c] == band2[t]:
                        band2[c] = 1 - band2[t]
                    claim_of[t] = c
        eligible += elig_here
    return band2, claimed, claim_of, eligible


def c2_decoy_coverage(flags: np.ndarray, band: np.ndarray,
                      max_dist: int = 3) -> tuple[int, int]:
    """C2 错档对照的覆盖计数：触发日里距离 ≤ max_dist 处存在错档非触发日
    的个数（含故意放入与自然换档）。"""
    n = len(band)
    covered = 0
    n_trig = 0
    for t in np.flatnonzero(flags == 1):
        t = int(t)
        n_trig += 1
        for d in range(2, max_dist + 1):
            found = False
            for c in (t - d, t + d):
                if 0 <= c < n and flags[c] == 0 and band[c] != band[t]:
                    covered += 1
                    found = True
                    break
            if found:
                break
    return covered, n_trig


def c2_wins(band: np.ndarray, rng_outcome: np.random.Generator) -> np.ndarray:
    """C2 赢率 = .40（低档）/.45（高档），两端日期同公式。"""
    p = np.where(band == 0, C2_WIN_LOW, C2_WIN_HIGH)
    return (rng_outcome.random(len(band)) < p).astype(np.int8)


# ---------------------------------------------------------------- A-2（诊断）


def a2_trigger_flags(n: int, rng: np.random.Generator) -> np.ndarray:
    """A-2 单小时触发标志：每小时以 .25 独立触发（小时分量进键尾）。"""
    return (rng.random(n) < A2_HOUR_RATE).astype(np.int8)


def a2_components(n: int, rng: np.random.Generator) -> dict:
    """A-2 三项独立标准正态（outcome 流，固定抽取顺序）：块长几何（均值 10）、
    块潜变量、日期分量、两个小时的日期小时分量。"""
    ids = block_ids(n, 10, rng)
    b = rng.standard_normal(int(ids[-1]) + 1)
    date_c = rng.standard_normal(n)
    dh13 = rng.standard_normal(n)
    dh17 = rng.standard_normal(n)
    return {"ids": ids, "block": b[ids], "date": date_c, "dh13": dh13, "dh17": dh17}


def a2_endpoint_latent(comp: dict, day: int, hour: int) -> float:
    """端点潜量 = √.5·B + .5·E_date + .5·E_date,hour；同一（日期,小时）任何
    角色引用同一数值（纯查表）。"""
    dh = comp[f"dh{hour}"]
    return float(math.sqrt(0.5) * comp["block"][day] + 0.5 * comp["date"][day]
                 + 0.5 * dh[day])


def a2_wins(comp: dict, hour: int, n: int) -> np.ndarray:
    """赢标签：端点潜量以 .40 边际阈值化（潜量 ≤ inv_cdf(.40) → 赢）。"""
    thr = _ND.inv_cdf(0.40)
    dh = comp[f"dh{hour}"]
    latent = math.sqrt(0.5) * comp["block"] + 0.5 * comp["date"] + 0.5 * dh
    return (latent <= thr).astype(np.int8)


# ---------------------------------------------------------------- 固定 339 对几何


def fixed_geometry_state(cal: t234cal.Calendar, rng: np.random.Generator) -> dict:
    """固定几何的状态日历（rep=−1 生成、跨 rep 冻结）：触发标记按 §4.4 构造，
    ATR 档每月一枚（月内全部交易日同档，同档约束自动满足）。"""
    marks = t234cal.fixed_geometry_marks(cal)
    month_starts = marks["month_starts"]
    n_months = len(month_starts) - 1
    month_band = (rng.random(n_months) < 0.5).astype(np.int8)
    band = np.empty(cal.n_days, dtype=np.int8)
    for mi, (s, e) in enumerate(zip(month_starts[:-1], month_starts[1:])):
        band[s:e] = month_band[mi]
    return {"flags": marks["flags"], "band": band,
            "expected_controls": marks["expected_controls"]}


# ---------------------------------------------------------------- 状态组装与真值隔离


def build_state(spec: "ScenarioSpec", cal: t234cal.Calendar, rep: int,
                streams: dict) -> dict:
    """一次重复的状态与真值（完整视图；估计端只能拿 matcher_view 的两列）。

    streams：{"situation", "atr", "truth"}（注入档）或再加 "outcome"
    （结局先行档）。固定几何忽略 situation（标记按构造），只用 atr（rep=−1）。
    """
    n = cal.n_days
    state: dict = {}
    if spec.fixed_geometry:
        fixed = fixed_geometry_state(cal, streams["atr"])
        state["flags"] = fixed["flags"]
        state["band"] = fixed["band"]
    elif spec.structure == "c1":
        flags, hot = c1_processes(n, streams["situation"], streams["outcome"])
        state["flags"] = flags
        state["hot"] = hot  # 结局侧（估计端不可见）
        # C1 仍按 §2.4 画 ATR 链（匹配器的同档约束用；赢率只随热状态、
        # 热状态来自独立流——规格正确的匹配器下 E[X]=0 不变）
        state["band"] = atr_chain(n, streams["atr"])
    else:
        state["flags"] = situation_chain(n, spec.r, spec.l_s, streams["situation"])
        band = atr_chain(n, streams["atr"])
        if spec.structure == "c2":
            band, claimed, claim_of, eligible = c2_force_decoys(state["flags"], band)
            state["c2_claimed"] = claimed  # 记账用（估计端不可见）
            state["c2_claim_of"] = claim_of
            state["c2_eligible"] = eligible  # 合法候选总数（裁决二报告项）
        state["band"] = band
    if spec.outcome_mode == "injected":
        state["truth_zeta"] = truth_latents(n, spec.structure, streams["truth"])
    if spec.structure == "c2":
        state["c2_band"] = state["band"]  # 赢率按这份档（与匹配器看到的一致）
    return state


def matcher_view(state: dict) -> dict:
    """估计端视图：只放行 flags/band——真值隔离（§4.3 控制口径）。"""
    return {"flags": state["flags"], "band": state["band"]}


# ---------------------------------------------------------------- 情景表（73 条件）


@dataclass(frozen=True)
class ScenarioSpec:
    scenario: str
    block: str
    design: str = "A1"  # A1 / A2
    structure: str = "d0"  # d0 / ar2 / ar5 / b3 / b10 / c1 / c2 / a2
    outcome_mode: str = "injected"  # injected / outcome_first
    r: float = 0.25
    l_s: int | None = 1
    pi_d: float = 0.10
    delta_p: float = 0.0
    h: int = 1
    planned_n: int | None = None
    role: str = "neg"  # neg / must / report_only / power_insufficient / diagnostic
    t_target: int | None = None
    sparse_months: int | None = None
    fixed_geometry: bool = False
    n_stage1: int = 500
    appendable: bool = True

    @property
    def n_max(self) -> int:
        return 1000 if (self.role == "neg" and self.appendable) else self.n_stage1

    @property
    def m_min(self) -> int:
        from .stats import m_min_for
        return m_min_for(self.h)


def _neg(scenario, block, **kw):
    return ScenarioSpec(scenario=scenario, block=block, role="neg", **kw)


def _build_registry() -> dict[str, ScenarioSpec]:
    regs: dict[str, ScenarioSpec] = {}
    # N0 零效应（4）
    for t in (200, 400, 1000):
        regs[f"N0-{t}"] = _neg(f"N0-{t}", "N0", t_target=t)
    regs["N0-339"] = _neg("N0-339", "N0", fixed_geometry=True)
    # S 稀疏（4；S-3/S-4 结构性不可检、无追加路径）
    for m in (3, 4, 6, 8):
        regs[f"S-{m}"] = _neg(f"S-{m}", "S", r=SPARSE_R, sparse_months=m,
                              appendable=m >= 6)
    # N1 日际相关（6）
    for t in (200, 400, 1000):
        for name in ("ar2", "ar5"):
            regs[f"N1-{t}-{name}"] = _neg(f"N1-{t}-{name}", "N1", t_target=t,
                                          structure=name)
    # N2 跨月成簇（8；339 行固定几何）
    for t in (200, 400, 1000):
        for name in ("b3", "b10"):
            regs[f"N2-{t}-{name}"] = _neg(f"N2-{t}-{name}", "N2", t_target=t,
                                          structure=name)
    for name in ("b3", "b10"):
        regs[f"N2-339-{name}"] = _neg(f"N2-339-{name}", "N2", structure=name,
                                      fixed_geometry=True)
    # N3 近独立压力（3）
    for t in (200, 400, 1000):
        regs[f"N3-{t}"] = _neg(f"N3-{t}", "N3", t_target=t, pi_d=0.484)
    # N4 发生率与持续（8）
    for t in (200, 1000):
        for r, rl in ((0.10, "r10"), (0.50, "r50")):
            for l_s, ll in ((1, "ls1"), (5, "ls5")):
                regs[f"N4-{t}-{rl}-{ll}"] = _neg(f"N4-{t}-{rl}-{ll}", "N4",
                                                 t_target=t, r=r, l_s=l_s)
    # C1 伪局面（2；结局先行，L_s 不适用）
    for t in (200, 1000):
        regs[f"C1-{t}"] = _neg(f"C1-{t}", "C1", t_target=t, structure="c1",
                               outcome_mode="outcome_first", l_s=None)
    # C2 错配对照（3；结局先行）
    for t in (200, 1000):
        regs[f"C2-{t}"] = _neg(f"C2-{t}", "C2", t_target=t, structure="c2",
                               outcome_mode="outcome_first")
    regs["C2-S6"] = _neg("C2-S6", "C2", r=SPARSE_R, sparse_months=6,
                         structure="c2", outcome_mode="outcome_first")
    # neg-Holm（4 + 2）
    for t in (200, 1000):
        for st in ("d0", "b10"):
            regs[f"H-{t}-{st}"] = _neg(f"H-{t}-{st}", "H", t_target=t,
                                       structure=st, h=4)
            if t == 1000:
                regs[f"H12-{t}-{st}"] = _neg(f"H12-{t}-{st}", "H12", t_target=t,
                                             structure=st, h=12)
    # P 植入正对照（28 行，§4.2；行 1 功效不足对照、行 28 固定锚点）
    p_rows = [
        # (行, 日历, H, Δp, π_d, 结构, 规划 n, 判定)
        (1, ("sparse", 6), 1, 0.05, 0.05, "d0", 55, "power_insufficient"),
        (2, ("sparse", 6), 1, 0.05, 0.10, "d0", 109, "report_only"),
        (3, ("days", 200), 1, 0.05, 0.05, "d0", 55, "must"),
        (4, ("days", 200), 1, 0.05, 0.05, "b3", 82, "must"),
        (5, ("days", 200), 4, 0.05, 0.05, "d0", 101, "must"),
        (6, ("days", 200), 4, 0.05, 0.05, "b3", 151, "must"),
        (7, ("days", 200), 1, 0.05, 0.10, "d0", 109, "report_only"),
        (8, ("days", 200), 4, 0.05, 0.10, "d0", 201, "report_only"),
        (9, ("days", 200), 1, 0.05, 0.10, "b3", 163, "report_only"),
        (10, ("days", 200), 1, 0.05, 0.484, "d0", 524, "report_only"),
        (11, ("days", 400), 1, 0.05, 0.05, "d0", 55, "must"),
        (12, ("days", 400), 1, 0.05, 0.10, "d0", 109, "must"),
        (13, ("days", 400), 4, 0.03, 0.05, "d0", 280, "must"),
        (14, ("days", 400), 4, 0.05, 0.05, "d0", 101, "must"),
        (15, ("days", 400), 4, 0.05, 0.10, "d0", 201, "must"),
        (16, ("days", 400), 4, 0.05, 0.05, "b3", 151, "must"),
        (17, ("days", 400), 4, 0.05, 0.20, "d0", 402, "report_only"),
        (18, ("days", 1000), 4, 0.02, 0.05, "d0", 628, "must"),
        (19, ("days", 1000), 4, 0.02, 0.05, "ar2", 942, "must"),
        (20, ("days", 1000), 4, 0.02, 0.05, "b3", 942, "must"),
        (21, ("days", 1000), 4, 0.03, 0.10, "d0", 559, "must"),
        (22, ("days", 1000), 4, 0.03, 0.10, "ar2", 838, "must"),
        (23, ("days", 1000), 1, 0.02, 0.10, "d0", 677, "must"),
        (24, ("days", 1200), 1, 0.02, 0.10, "ar2", 1015, "must"),
        (25, ("days", 1200), 1, 0.02, 0.10, "b3", 1015, "must"),
        (26, ("days", 1000), 4, 0.05, 0.484, "d0", 973, "must"),
        (27, ("days", 1000), 4, 0.02, 0.10, "ar2", 1884, "report_only"),
        (28, ("fixed", 0), 1, 0.02, 0.05, "d0", 339, "must"),
    ]
    for row, cal_spec, h, dp, pid, st, n, role in p_rows:
        kw = dict(structure=st, pi_d=pid, delta_p=dp, h=h, planned_n=n, role=role,
                  n_stage1=200, appendable=False)
        if cal_spec[0] == "sparse":
            kw.update(r=SPARSE_R, sparse_months=cal_spec[1])
        elif cal_spec[0] == "fixed":
            kw.update(fixed_geometry=True)
        else:
            kw.update(t_target=cal_spec[1])
        regs[f"P{row}"] = ScenarioSpec(scenario=f"P{row}", block="P", **kw)
    # A-2 诊断（1）
    regs["A2-1000"] = ScenarioSpec(scenario="A2-1000", block="A2", design="A2",
                                   structure="a2", role="diagnostic",
                                   n_stage1=200, appendable=False)
    return regs


SCENARIOS = _build_registry()


def calendar_for(spec: ScenarioSpec) -> t234cal.Calendar:
    """情景的预设日历（§2.4）。"""
    if spec.design == "A2":
        return t234cal.calendar_from_n_days(t234cal.A2_N_DAYS, "A2")
    if spec.fixed_geometry:
        return t234cal.fixed_geometry_calendar()
    if spec.sparse_months is not None:
        return t234cal.calendar_from_months(spec.sparse_months)
    return t234cal.calendar_from_n_days(t234cal.n_days_for(spec.t_target, spec.r))
