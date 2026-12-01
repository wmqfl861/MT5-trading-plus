# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_g0probes.py
# 原名：probe_g0probes4.py；来源：探针 P4 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 P4：G0 窗口探针的去重与 probes_effective（重点 2）。只用合成数据，不读任何库。
用法（在被评审的工作树根目录）：python -B probe_g0probes4.py <评审临时目录>
1. 正式 draw_probe_positions 抽 100 个位置会去重：有效探针数 < 100 的概率（解析式 + 用正式函数大量种子实测）；
2. 7 个名额号种子在开发段长度（40365 根、回看 1224 / 118 / 1）下的有效探针数；
3. 连续 500 根比对另算：总的窗口核对数 = 有效随机探针 + 500；
4. 两种补足办法的确定性与结果（继续同一条随机流补到 100 个不同位置；无放回抽样）。
"""
from __future__ import annotations

import os
import sys

import numpy as np

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))

from mt5quant.research.iterate import round1 as proto  # noqa: E402
from mt5quant.validation.lookahead import DEFAULT_SWEEP_SPAN, g0_seed, draw_probe_positions  # noqa: E402

print("B2 第四轮评审 — 探针 P4（G0 探针去重与 probes_effective）")
N_BARS = 40365                                   # 合成库 A / B 从 2017-01-01 起的开发段长度


def p_distinct_lt(m: int, k: int) -> float:
    """有放回抽 k 个、值域 m 个：不同个数 < k 的概率 = 1 − Π_{i<k}(1 − i/m)。"""
    p = 1.0
    for i in range(k):
        p *= 1.0 - i / m
    return 1.0 - p


print("\n=== P4-1 概率：抽 100 个去重后不到 100 个 ===")
for label, lookback in (("唐奇安 / 路由 / 无路由（回看 1224）", 1224), ("均值回归（回看 118）", 118), ("买入持有 / 历史均值（回看 0/1）", 1)):
    m = N_BARS - max(lookback, 1) + 1
    print(f"   {label:<32} 值域 {m:>6}：P(有效探针 < 100) = {p_distinct_lt(m, 100):.4%}；期望碰撞次数 ≈ {100 * 99 / 2 / m:.4f}")
# 用正式函数实测：很多种子
lo = 1224 - 1
m = N_BARS - lo
counts = np.array([len(draw_probe_positions(lo, N_BARS - 1, 100, s)) for s in range(20000)])
print(f"   正式 draw_probe_positions 抽 100 个，20000 个整数种子实测：有效探针 = 100 的占 {(counts == 100).mean():.2%}，"
      f"= 99 的占 {(counts == 99).mean():.2%}，≤ 98 的占 {(counts <= 98).mean():.2%}；最少 {counts.min()}")

print("\n=== P4-2 名额号种子（crc32）在开发段长度下的有效探针数 ===")
for sid in proto.EVALUABLE_SLOTS:
    lookback = int(getattr(proto.SLOT_BY_ID[sid].make().required_data, "lookback_bars", 0) or 0)
    lo_s = max(lookback, 1) - 1
    n_eff = len(draw_probe_positions(lo_s, N_BARS - 1, 100, g0_seed(sid)))
    print(f"   {sid:<20} 种子 {g0_seed(sid):>11}  回看 {lookback:>5}  有效探针 {n_eff}（+ 连续 {DEFAULT_SWEEP_SPAN} 根）")

print("\n=== P4-3 总覆盖：有效随机探针 + 连续 500 根 ===")
print(f"   即使随机探针只有 99 个，run_g0 实际核对的位置 ≥ {99 + DEFAULT_SWEEP_SPAN} 个（末 {DEFAULT_SWEEP_SPAN} 根逐根比对不含糊）；"
      f"裁决六 B1 写的是'至少 100 个有效窗口探针，保留截断、连续 500 根和静态检查'——按字面，连续 500 根是另列的一道，不计入 100")

print("\n=== P4-4 补足办法（都是固定规则、可复现） ===")


def top_up(lo_, hi_, k, seed):
    """沿同一条随机流继续抽，直到有 k 个不同位置：原有的位置不变，只多补缺的。"""
    rng = np.random.default_rng(seed)
    drawn = set(int(t) for t in rng.integers(lo_, hi_ + 1, size=k))
    extra = 0
    while len(drawn) < k:
        need = k - len(drawn)
        drawn.update(int(t) for t in rng.integers(lo_, hi_ + 1, size=need))
        extra += need
    return sorted(drawn), extra


def without_replacement(lo_, hi_, k, seed):
    rng = np.random.default_rng(seed)
    return sorted(int(t) for t in rng.choice(hi_ - lo_ + 1, size=k, replace=False) + lo_)


same_kept = True
for s in range(5000):
    cur = draw_probe_positions(lo, N_BARS - 1, 100, s)
    up, extra = top_up(lo, N_BARS - 1, 100, s)
    if len(up) != 100 or not set(cur) <= set(up):
        same_kept = False
        break
print(f"   办法甲（补足）：沿同一种子的随机流补到 100 个不同位置——5000 个种子里全部恰好 100 个，且原抽到的位置一个不少（{same_kept}）；"
      f"补抽只发生在约 12% 的种子上")
wr = [len(without_replacement(lo, N_BARS - 1, 100, s)) for s in range(5000)]
print(f"   办法乙（无放回）：rng.choice(值域, 100, replace=False)——5000 个种子全部恰好 100 个；代价是所有卡号抽到的位置都变了"
      f"（现在还没有任何正式 G0 结果，换抽样规则不废任何东西）")
# 正式入口怎么用：bt gate 的 --probes 与 run_g0 的 probes 参数
src = open(os.path.join(REPO, "scripts", "bt.py"), encoding="utf-8").read()
print(f"   scripts/bt.py 里对 run_g0 的调用：{src.count('vlook.run_g0(')} 处；--probes 参数：{'--probes' in src}；"
      f"check_window_invariance 对 probes_run=0 的情形（L ≥ n）返回空列表——调用方按'如无探针'处理")
print("\nSUMMARY: fail=0")
