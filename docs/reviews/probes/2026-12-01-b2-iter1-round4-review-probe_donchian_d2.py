# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_donchian_d2.py
# 原名：probe_donchian4_d2.py；来源：探针 D4-2 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 D4-2 的单独重跑（修正评审方自己的期望后；见 probe_donchian4.py 的 D4-2 一节）。
用法（在被评审的工作树根目录）：python -B probe_donchian4_d2.py <评审临时目录>
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
from mt5quant.research.iterate import library  # noqa: E402
from mt5quant.research.iterate import strategies as st  # noqa: E402
from mt5quant.research.iterate.strategies import DONCHIAN_ENTRY_BARS as E, DONCHIAN_EXIT_BARS as X, DONCHIAN_MAX_HOLD as H  # noqa: E402

fail = 0


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def bars_from_close(close, hi=1.001, lo=0.999):
    close = np.asarray(close, dtype="float64")
    open_ = np.concatenate(([close[0]], close[:-1]))
    return pd.DataFrame({"time": pd.date_range("2015-01-01", periods=len(close), freq="h"), "open": open_,
                         "high": np.maximum(open_, close) * hi, "low": np.minimum(open_, close) * lo, "close": close})


print("B2 第四轮评审 — 探针 D4-2 重跑（回看界 1200 的紧性）")
rng = np.random.default_rng(5)
n = 3000
close = 1000.0 + np.cumsum(rng.normal(0.0, 0.5, n))
b = 1500
close[b] = close[b - 480:b].max() + 25.0
close[b + 1:b + 720] = np.linspace(close[b] - 3.0, close[b] - 0.5, 719) + rng.normal(0.0, 0.05, 719)
bars = bars_from_close(close)
bl, bs, xl, xs = library.donchian_prints(bars, E, X)
t_star = b + H - 1
new_def = lambda f: library.donchian_window(f, E, X, H).astype("int64")  # noqa: E731
check(bl[b] and not bl[b + 1:t_star + 1].any() and not (xl | bs)[b + 1:t_star + 1].any(), "构造成立：b 处向上突破印，其后到 t 都没有新的突破印、没有多头出场印")
full = new_def(bars)
L_bound, L_decl = st.DONCHIAN_LOOKBACK_BOUND, st.DONCHIAN_LOOKBACK
r_bound = int(new_def(bars.iloc[t_star - L_bound + 1:t_star + 1])[-1])
r_short = int(new_def(bars.iloc[t_star - L_bound + 2:t_star + 1])[-1])
r_decl = int(new_def(bars.iloc[t_star - L_decl + 1:t_star + 1])[-1])
check(full[t_star] == 1 and r_bound == 1 and r_decl == 1,
      f"t = b + 719：全历史 {full[t_star]}；用界 {L_bound} 根重算 {r_bound}；用声明 {L_decl} 根重算 {r_decl}")
check(r_short == 0, f"只给 {L_bound - 1} 根重算 = {r_short}——界是紧的")
v_next = int(new_def(bars.iloc[t_star + 1 - L_decl + 1:t_star + 2])[-1])
check(full[t_star + 1] != 1 and v_next != 1 and full[t_star] == 1,
      f"t+1：突破印已满 720 根 → 不再持多（信号层时间止损）；全历史 {full[t_star + 1]}、截窗重算 {v_next}"
      f"（构造里 t+1 那根回落到突破前的价位，同根向下突破建立空头——也印证'超时归零与同根再入'的规则）")
check(bs[t_star + 1] and (xl | bs)[t_star + 1], "t+1 那一根确实是向下突破印（兼多头出场印）")
print(f"\nSUMMARY: fail={fail}")
