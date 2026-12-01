"""T238（B2 第四轮独立评审）：G0 探针抽样器补足到指定个数。

评审实测（20000 个种子，numpy 2.5.4，与本仓 venv 一致；B2 独立测得
11.34% / 0.69%，同为同一现象）：``draw_probe_positions`` 先抽 probes 个
再去重，[0, 39377]、probes=100 下 99 个的占 11.14%、≤98 的占 0.78%、
最差 96 个——正式 G0 硬性要求 ≥ probes 个有效探针。修复：抽样器沿同一
条 ``numpy.default_rng(seed)`` 随机流补足（首抽与补足之前的实现逐位一致
→ 原位置一个不少），返回恰 ``min(probes, hi−lo+1)`` 个不同位置；
``run_g0`` 显式记录请求/可用/实际（probes / probes_available /
probes_run）并 fail-closed——实际数偏离 min(probes, 可用位置数) 就抛错，
不静默少跑。

钉住的种子（6、8、29、66 等）是当前解释器 numpy 流下的实测值；numpy
Generator 的流跨版本稳定，若上游真变了流，各用例的"父实现前置断言"会
响，按提示重测种子即可。每条用例标明它在父提交（补足之前）上应当是
红还是绿（D118 精神）。只含合成数据，不读任何真实行情。
"""
import numpy as np
import pytest

from mt5quant.validation import lookahead as vlook
from mt5quant.validation.lookahead import draw_probe_positions, run_g0

from tests.test_validation_lookahead import CLEAN_SRC, CausalSma, wiggle_bars

# 开发段长度（约 3.9 万个位置）下，补足之前恰好抽到 99 个不同位置的种子
# （实测：6、8、29、33、40 是最小的几个；66 抽到 97，是 ≤98 尾部的首个）。
DEV_LO, DEV_HI, DEV_PROBES = 0, 39377, 100
SEEDS_99 = (6, 8, 29)
SEED_97 = 66


def _parent_first_draw(lo, hi, probes, seed):
    """补足之前实现的抽样（首抽 probes 个再去重）——补足算法的第一步与它
    逐位一致（同一条随机流的同一段），所以它就是"修复前结果"。"""
    rng = np.random.default_rng(seed)
    return sorted({int(t) for t in rng.integers(lo, hi + 1, size=int(probes))})


# ------------------------------------------------- 父提交红：抽样器抽不满

def test_dev_segment_seeds_under_draw_before_fix():
    """【父提交红】开发段长度 [0, 39377]、probes=100 下已知抽到 99 个的
    种子：修复后必须恰返回 100 个不同位置、升序、都在区间内。前置断言
    钉住"父实现首抽 99 个"这一实测事实（numpy 流变了它会先响）。"""
    for seed in SEEDS_99:
        orig = _parent_first_draw(DEV_LO, DEV_HI, DEV_PROBES, seed)
        assert len(orig) == 99, (
            f"seed={seed} 的父实现首抽是 {len(orig)} 个不同位置（应为 99）"
            "——numpy 随机流变了，请重测钉住的种子")
        res = draw_probe_positions(DEV_LO, DEV_HI, DEV_PROBES, seed=seed)
        assert len(res) == 100, (
            f"seed={seed} 只返回 {len(res)} 个不同位置（须补足到 100）")
        assert res == sorted(set(res))
        assert all(DEV_LO <= t <= DEV_HI for t in res)


def test_small_intervals_under_draw_before_fix():
    """【父提交红】小区间放大碰撞（生日悖论：110 个位置抽 100 个几乎必然
    碰撞；40 选 40 亦然）——不依赖具体种子数，父实现抽不满、修复后满额。"""
    for seed in range(4):
        orig = _parent_first_draw(0, 109, 100, seed)
        assert len(orig) < 100
        assert len(draw_probe_positions(0, 109, 100, seed=seed)) == 100
    for seed in range(3):
        orig = _parent_first_draw(0, 39, 40, seed)
        assert len(orig) < 40
        res = draw_probe_positions(0, 39, 40, seed=seed)
        assert len(res) == 40 and res == list(range(40))


def test_interval_smaller_than_probes_returns_all_integers():
    """【父提交红】区间整数个数少于 probes：返回区间内全部整数（恰为
    list(range(lo, hi+1))）。对照末条：probes 远大于区间时父实现通常也已
    全覆盖（改前改后都绿）。"""
    for seed in (0, 3, 11):                    # 父实现实测 7/5/7 个（<10）
        assert draw_probe_positions(5, 14, 10, seed=seed) == list(range(5, 15))
    for seed in (0, 20):                       # 父实现实测 7/6 个（<10）
        assert draw_probe_positions(40, 49, 11, seed=seed) == list(range(40, 50))
    assert draw_probe_positions(0, 4, 7, seed=1) == [0, 1, 2, 3, 4]
    # 对照：100 抽 10，父实现也几乎必然全覆盖
    assert draw_probe_positions(5, 14, 100, seed=42) == list(range(5, 15))


def test_exact_count_sorted_in_range_generic_grid():
    """【父提交红】一般性质网格：恰 min(probes, hi−lo+1) 个、去重升序、
    都在区间内——常规窗口区间 [9, 599] 的种子 0/1/2 父实现实测也只有
    94/92/94 个（碰撞不只在开发段长度上发生）。"""
    for lo, hi, probes, seeds in (
            (9, 599, 100, (0, 1, 2)),          # 父实现 94/92/94
            (DEV_LO, DEV_HI, DEV_PROBES, SEEDS_99),   # 父实现 99/99/99
            (0, 109, 100, (5,)),               # 父实现 68
            (0, 39377, 1, (0, 1, 2)),          # 对照：probes=1 恒 1 个
            (5, 14, 5, (0, 1, 2, 3)),          # 对照：5 抽 10 少碰撞
            (9, 9, 100, (0,)),                 # 对照：单点区间恒 1 个
    ):
        want = min(probes, hi - lo + 1)
        for seed in seeds:
            res = draw_probe_positions(lo, hi, probes, seed=seed)
            assert len(res) == want, (lo, hi, probes, seed, len(res), want)
            assert res == sorted(set(res))
            assert all(lo <= t <= hi for t in res)


# ------------------------------------- 对照：原位置一个不少（补足的不变式）

def test_original_positions_all_kept_superset():
    """【改前改后都绿（不变式）】补足不得丢原位置：结果必须包含父实现
    首抽的全部位置（补足算法首抽与父实现逐位一致 → 超集）。99 种子之外
    也带上 ≤98 尾部的 97 个种子。"""
    for seed in (*SEEDS_99, SEED_97):
        orig = _parent_first_draw(DEV_LO, DEV_HI, DEV_PROBES, seed)
        assert len(orig) < 100
        res = draw_probe_positions(DEV_LO, DEV_HI, DEV_PROBES, seed=seed)
        assert set(orig) <= set(res), f"seed={seed} 丢了原位置"
        assert res == sorted(res)
    # 小区间同检：原位置一个不少（个数断言在前面几条，这里只钉不变式）
    orig = _parent_first_draw(0, 109, 100, 3)
    res = draw_probe_positions(0, 109, 100, seed=3)
    assert set(orig) <= set(res) and res == sorted(res)


# ------------------------------------------------- 对照：边界与确定性

def test_probes_below_one_or_empty_interval_return_empty():
    """【改前改后都绿（对照）】probes < 1 或空区间返回空列表。"""
    assert draw_probe_positions(0, 99, 0, seed=1) == []
    assert draw_probe_positions(0, 99, -3, seed=1) == []
    assert draw_probe_positions(9, 8, 100, seed=1) == []


def test_deterministic_same_seed_differs_across_seeds():
    """【改前改后都绿（对照）】同参数同结果（确定性）；足够大的区间上
    不同种子结果不同。"""
    a1 = draw_probe_positions(DEV_LO, DEV_HI, DEV_PROBES, seed=99)
    a2 = draw_probe_positions(DEV_LO, DEV_HI, DEV_PROBES, seed=99)
    b = draw_probe_positions(DEV_LO, DEV_HI, DEV_PROBES, seed=100)
    c = draw_probe_positions(DEV_LO, DEV_HI, DEV_PROBES, seed=101)
    assert a1 == a2
    assert len({tuple(a1), tuple(b), tuple(c)}) == 3


# ------------------------------------- 父提交红：run_g0 记录与 fail-closed

def test_run_g0_records_requested_available_and_actual_probes():
    """【父提交红】run_g0 记录里能看出"请求了多少、可用多少、实际多少"：
    probes（请求，既有字段）、probes_available（可用位置数）、probes_run
    （实际跑的不同位置数）= min(probes, probes_available)。"""
    out = run_g0(CausalSma(), wiggle_bars(), {}, source=CLEAN_SRC)
    assert out["probes"] == 100                 # 请求（wiggle_bars 600 根）
    assert out["probes_available"] == 591       # lookback=10 → [9, 599]
    assert out["probes_run"] == 100             # = min(100, 591)
    out7 = run_g0(CausalSma(), wiggle_bars(), {}, probes=7, source=CLEAN_SRC)
    assert out7["probes"] == 7 and out7["probes_run"] == 7
    # lookback 吃掉区间头部：可用 3 个 → 实际 3（= min(100, 3)，不是静默 3）
    out12 = run_g0(CausalSma(), wiggle_bars(12), {}, source=CLEAN_SRC)
    assert out12["probes_available"] == 3
    assert out12["probes_run"] == 3


def test_run_g0_fail_closed_when_sampler_under_draws(monkeypatch):
    """【父提交红】抽样器回归（少抽）时 run_g0 抛错拒绝静默少跑
    （fail-closed）：打补丁让 draw_probe_positions 比实际返回再少一个。
    父提交上没有这道防线，run_g0 照常返回（静默少跑）→ pytest.raises
    失败，红因正对。"""
    base = draw_probe_positions(9, 599, 100, seed=0)
    short = base[:-1]                 # 比抽样器实际返回再少一个（回归模拟）
    assert len(short) == len(base) - 1 >= 1
    monkeypatch.setattr(vlook, "draw_probe_positions",
                        lambda lo, hi, probes, seed: short)
    with pytest.raises(RuntimeError, match="探针"):
        run_g0(CausalSma(), wiggle_bars(), {}, source=CLEAN_SRC)
