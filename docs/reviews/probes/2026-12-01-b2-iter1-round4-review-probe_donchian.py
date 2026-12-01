# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_donchian.py
# 原名：probe_donchian4.py；来源：探针 D4 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 D4：唐奇安有限窗规格（重点 1）。只用合成数据。
用法（在被评审的工作树根目录）：python -B -u probe_donchian4.py <评审临时目录>
(a) 新定义是否 = "旧状态机 + 持有期间同向突破重新锚定"（多条路径逐位比较；差别是否只此一处）；
(b) 回看界 1200 的紧性（在 bar 上构造：突破印恰在 t−719）；
(c) 库 A、库 B 上 4 个使用者的截窗重算 vs 全历史（trend_only 逐位置穷举，其余每 5 根抽 1；声明 1224 与界 1200）；
(d) 正式 run_g0：新定义 4 个使用者 × 12 个种子；旧状态机（窗口不变性 + 连续 500 根，不做静态扫描）× 12 个种子。
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp = sys.argv[1]

from mt5quant.research.iterate import library, synthetic  # noqa: E402
from mt5quant.research.iterate import strategies as st  # noqa: E402
from mt5quant.research.iterate.strategies import DONCHIAN_ENTRY_BARS as E, DONCHIAN_EXIT_BARS as X, DONCHIAN_MAX_HOLD as H  # noqa: E402
from mt5quant.validation.lookahead import check_window_invariance, check_window_invariance_sweep, run_g0  # noqa: E402

fail = 0
t0 = time.perf_counter()


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


def new_def(bars):
    return library.donchian_window(bars, E, X, H).astype("int64")


def old_def(bars):
    return library.donchian_signal(bars, E, X, H).astype("int64")


def reanchor_def(bars):
    """评审方的参照：旧状态机原样，只在持有期间遇到同向突破印时把计时起点挪到该根。"""
    high, low, close = (bars[c].astype("float64").to_numpy() for c in ("high", "low", "close"))
    ent_hi = pd.Series(high).rolling(E).max().shift(1).to_numpy()
    ent_lo = pd.Series(low).rolling(E).min().shift(1).to_numpy()
    x_hi = pd.Series(high).rolling(X).max().shift(1).to_numpy()
    x_lo = pd.Series(low).rolling(X).min().shift(1).to_numpy()
    sig = np.zeros(len(bars), dtype="int64")
    state, entry_i = 0, -1
    for i in range(len(bars)):
        if state == 1 and (close[i] < x_lo[i] or i - entry_i >= H):
            state = 0
        elif state == -1 and (close[i] > x_hi[i] or i - entry_i >= H):
            state = 0
        if state == 0 and close[i] > ent_hi[i]:
            state, entry_i = 1, i
        elif state == 0 and close[i] < ent_lo[i]:
            state, entry_i = -1, i
        elif state == 1 and close[i] > ent_hi[i]:
            entry_i = i
        elif state == -1 and close[i] < ent_lo[i]:
            entry_i = i
        sig[i] = state
    return sig


def bars_from_close(close, hi=1.001, lo=0.999):
    close = np.asarray(close, dtype="float64")
    open_ = np.concatenate(([close[0]], close[:-1]))
    return pd.DataFrame({"time": pd.date_range("2015-01-01", periods=len(close), freq="h"), "open": open_,
                         "high": np.maximum(open_, close) * hi, "low": np.minimum(open_, close) * lo, "close": close})


print("B2 第四轮评审 — 探针 D4（唐奇安有限窗规格）")

print("\n=== D4-1 新定义 = 旧状态机 + 同向突破重新锚定？（逐位） ===")
paths = {}
for seed in range(8):
    rng = np.random.default_rng(seed)
    vol = (0.001, 0.003, 0.006, 0.012)[seed % 4]
    drift = (0.0, 0.0003, -0.0003, 0.0)[seed % 4]
    paths[f"随机游走 seed={seed} vol={vol} drift={drift}"] = bars_from_close(1000.0 * np.exp(np.cumsum(rng.normal(drift, vol, 5000))))
n = 6000
paths["单调上涨（每根都创新高）"] = bars_from_close(1000.0 * np.exp(np.cumsum(np.linspace(0.0003, 0.0003, n))))
paths["涨—横—跌—横 的台阶"] = bars_from_close(np.concatenate([
    np.linspace(1000, 1100, 1500), np.full(2000, 1100.0), np.linspace(1100, 900, 1500), np.full(1000, 900.0)]))
rng = np.random.default_rng(99)
paths["强趋势段 + 低噪声横盘交替"] = bars_from_close(np.concatenate([
    1000.0 * np.exp(np.cumsum(rng.normal(0.0008, 0.0005, 2000))), np.full(1500, 0.0) + 1000.0 * np.exp(np.sum(rng.normal(0.0008, 0.0005, 2000))),
    1000.0 * np.exp(np.cumsum(rng.normal(0.0008, 0.0005, 2000)))]))
times = synthetic.synth_times()
libA = synthetic.synth_bars(times)
libB = synthetic.synth_bars_regimed(times, seed=synthetic.REHEARSAL_SEED)      # 彩排库 B（与夹具同一调用）
keep = (pd.to_datetime(times) >= pd.Timestamp("2017-01-01")) & (pd.to_datetime(times) < pd.Timestamp("2023-10-24"))
paths["库 A（缺省合成，2017 起）"] = libA[keep].reset_index(drop=True)
paths["库 B（封存路径安慰剂，2017 起）"] = libB[keep].reset_index(drop=True)
tot_old_new, tot_new_ref = 0, 0
for name, bars in paths.items():
    nd, od, rd = new_def(bars), old_def(bars), reanchor_def(bars)
    d_on = int((nd != od).sum())
    d_nr = int((nd != rd).sum())
    tot_old_new += d_on
    tot_new_ref += d_nr
    print(f"   {name:<40} 位置 {len(bars):>6}；新≠旧 {d_on:>5}（{d_on / len(bars):.2%}）；新≠(旧+重新锚定) {d_nr}")
check(tot_new_ref == 0,
      f"全部 {len(paths)} 条路径上：新定义与'旧状态机 + 持有期间同向突破重新锚定'逐位相同（不同的位置 {tot_new_ref} 个）"
      "——新旧的差别就是重新锚定这一处，没有别的")
check(tot_old_new > 0, f"新定义与旧状态机确实不同（{tot_old_new} 个位置），差别集中在持续创新高的趋势段", str(tot_old_new))
# 差别的形态：在第一条有差别的路径上，看第一次不同的位置两台机器各在什么相位
for name, bars in paths.items():
    nd, od = new_def(bars), old_def(bars)
    if not (nd != od).any():
        continue
    t1 = int(np.flatnonzero(nd != od)[0])
    bl, bs, xl, xs = library.donchian_prints(bars, E, X)
    side = int(nd[t1])
    brk = bl if side == 1 else bs
    last_brk = int(np.flatnonzero(brk[:t1 + 1])[-1])                 # 新定义的计时起点
    # 旧状态机此刻空仓：它上一次同向持仓的首次突破在哪——往前找它最后一次同向为 1 的位置
    same = np.flatnonzero((od[:t1] == side))
    last_old = int(same[-1]) if len(same) else None
    first_old = None
    if last_old is not None:                                           # 旧那笔持仓的起点（连续同向段的起点）
        k = last_old
        while k > 0 and od[k - 1] == side:
            k -= 1
        first_old = k
    print(f"   差别的形态（{name}，第一次不同在 t={t1}）：新定义 {side}（最近一根同向突破印在 {last_brk}，距 t {t1 - last_brk} 根，< 720）；"
          f"旧状态机 {od[t1]}（上一笔同向仓从首次突破 {first_old} 起算，到 {first_old + H if first_old is not None else '—'} 满 720 根超时，"
          f"其间 {int(brk[first_old + 1:t1].sum()) if first_old is not None else '—'} 根新的突破印没有重算）")
    break
bars = paths["强趋势段 + 低噪声横盘交替"]
trend_only_st = st.DonchianTrend()
check((new_def(bars) == trend_only_st.generate_signals(bars, {}).to_numpy()).all(), "library.donchian_window 与 DonchianTrend 的信号一致（同一函数）")

print("\n=== D4-2 回看界 1200 的紧性（在 bar 上构造） ===")
rng = np.random.default_rng(5)
n = 3000
close = 1000.0 + np.cumsum(rng.normal(0.0, 0.5, n))                   # 横盘噪声
b = 1500
close[b] = close[b - 480:b].max() + 25.0                                 # 向上突破印在 b
# 之后 719 根：从略低于突破价缓慢抬升、始终不再创出新高（无 BL），也远高于前 96 根最低（无 XL）
close[b + 1:b + 720] = np.linspace(close[b] - 3.0, close[b] - 0.5, 719) + rng.normal(0.0, 0.05, 719)
bars = bars_from_close(close)
bl, bs, xl, xs = library.donchian_prints(bars, E, X)
t_star = b + H - 1                                                        # 突破印恰在 t−719（窗口里最早的一根）
check(bl[b] and not bl[b + 1:t_star + 1].any() and not (xl | bs)[b + 1:t_star + 1].any(), "构造成立：b 处向上突破印，其后到 t 都没有新的突破印、没有多头出场印")
full = new_def(bars)
L_bound, L_decl = st.DONCHIAN_LOOKBACK_BOUND, st.DONCHIAN_LOOKBACK
r_bound = int(new_def(bars.iloc[t_star - L_bound + 1:t_star + 1])[-1])
r_short = int(new_def(bars.iloc[t_star - L_bound + 2:t_star + 1])[-1])
r_decl = int(new_def(bars.iloc[t_star - L_decl + 1:t_star + 1])[-1])
check(full[t_star] == 1 and r_bound == 1 and r_decl == 1,
      f"t = b + 719：全历史 {full[t_star]}；用界 {L_bound} 根重算 {r_bound}；用声明 {L_decl} 根重算 {r_decl}",
      f"界 {L_bound}，声明 {L_decl}，{L_decl} ≥ {L_bound}")
check(r_short == 0, f"只给 {L_bound - 1} 根重算 = {r_short}（那一根突破印需要再往前 480 根才算得出来）——界是紧的")
v_next = int(new_def(bars.iloc[t_star + 1 - L_decl + 1:t_star + 2])[-1])
check(full[t_star + 1] != 1 and v_next != 1 and full[t_star] == 1,
      f"t+1：突破印已满 720 根 → 不再持多（信号层时间止损）；全历史 {full[t_star + 1]}、截窗重算 {v_next}"
      f"（构造里 t+1 那根回落到突破前的价位，同根向下突破建立空头——也印证'超时归零与同根再入'的规则）")

print("\n=== D4-3 库 A / 库 B 上 4 个使用者的截窗重算 vs 全历史 ===")
users = {"trend_only": (st.DonchianTrend(), {}),
         "no_route": (st.NoRouteMerge(), {}),
         "route_er035": (st.Er24Router(), {"er_threshold": 0.35}),
         "route_er050": (st.Er24Router(), {"er_threshold": 0.50})}
print(f"   声明回看：DonchianTrend {st.DonchianTrend.required_data.lookback_bars}，Er24Router {st.Er24Router.required_data.lookback_bars}，"
      f"NoRouteMerge {st.NoRouteMerge.required_data.lookback_bars}")
for lib_name in ("库 A（缺省合成，2017 起）", "库 B（封存路径安慰剂，2017 起）"):
    bars = paths[lib_name]
    n_bars = len(bars)
    for uname, (strat, p) in users.items():
        L = int(strat.required_data.lookback_bars)
        full = strat.generate_signals(bars, p).to_numpy().astype(int)
        stride = 1 if uname == "trend_only" else 5
        pos = list(range(L - 1, n_bars, stride))
        bad = [t for t in pos if strat.generate_signals(bars.iloc[t - L + 1:t + 1], p).to_numpy().astype(int)[-1] != full[t]]
        # 界 1200（不是声明 1224）也核一遍（每 7 根抽 1）
        Lb = L_bound if uname != "no_route" else L   # no_route/route 还含 ER/std121 特征，界仍是 1224 ≥ max(1200,118,124)
        pos_b = list(range(Lb - 1, n_bars, 7)) if uname == "trend_only" else []
        bad_b = [t for t in pos_b if strat.generate_signals(bars.iloc[t - Lb + 1:t + 1], p).to_numpy().astype(int)[-1] != full[t]] if pos_b else []
        check(not bad and not bad_b,
              f"{lib_name} {uname}：{'逐位置穷举' if stride == 1 else '每 5 根抽 1'} {len(pos)} 个位置截窗（{L} 根）重算与全历史逐位相同"
              + (f"；界 {Lb} 根 {len(pos_b)} 个位置也相同" if pos_b else ""), f"不同 {len(bad)} / {len(bad_b)}")
        old = old_def(bars) if uname == "trend_only" else None
        if old is not None:
            bad_old = [t for t in pos if old_def(bars.iloc[t - L + 1:t + 1])[-1] != old[t]]
            print(f"      对照：旧状态机在同一批位置上不同 {len(bad_old)} 个（{bad_old[0] if bad_old else '—'}…）")

print("\n=== D4-4 正式 run_g0：新定义 4 个使用者 × 12 个种子；旧状态机（窗口不变性 + 连续 500 根）× 12 个种子 ===")
bars = paths["库 B（封存路径安慰剂，2017 起）"]


class OldTrend(st.DonchianTrend):
    def generate_signals(self, b, params):
        return pd.Series(library.donchian_signal(b, E, X, H), index=b.index, dtype="int64")


class OldNoRoute(st.NoRouteMerge):
    def generate_signals(self, b, params):
        return pd.Series(np.sign(library.donchian_signal(b, E, X, H).astype("int64") + st.range_mr_values(b).astype("int64")), index=b.index, dtype="int64")


class OldRoute(st.Er24Router):
    def generate_signals(self, b, params):
        p = self.validate_params(dict(params))
        lab = st.route_labels(b, float(p["er_threshold"]))
        trend = library.donchian_signal(b, E, X, H)
        rng_ = st.range_mr_values(b)
        return pd.Series(np.where(lab == 0, np.clip(trend, 0, 1), np.where(lab == 1, np.clip(trend, -1, 0), np.where(lab == 2, rng_, 0))),
                         index=b.index, dtype="int64")


olds = {"trend_only": (OldTrend(), {}), "no_route": (OldNoRoute(), {}),
        "route_er035": (OldRoute(), {"er_threshold": 0.35}), "route_er050": (OldRoute(), {"er_threshold": 0.50})}
seeds = [None, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]          # None = 名额号种子；其余为 "b2-g0-k" 形式的固定整数种子
res_new = {u: [] for u in users}
res_old = {u: [] for u in olds}
for uname, (strat, p) in users.items():
    for k in seeds:
        g = run_g0(strat, bars, p, probes=100, card_id=(uname if k is None else f"b2-g0-{k}"))
        res_new[uname].append((g["passed"], len(g["window_violations"]), len(g["window_sweep_violations"]), len(g["truncation_violations"]),
                               len(g["static_findings"]), g["coverage"]["probes_effective"] if "coverage" in g else None))
    o_strat, o_p = olds[uname]
    for k in seeds:
        w = check_window_invariance(o_strat, bars, o_p, probes=100, seed=(int(__import__("zlib").crc32(uname.encode())) if k is None else int(__import__("zlib").crc32(f"b2-g0-{k}".encode()))))
        s = check_window_invariance_sweep(o_strat, bars, o_p, span=500)
        res_old[uname].append((not w and not s, len(w), len(s)))
    pn = sum(1 for r in res_new[uname] if r[0])
    po = sum(1 for r in res_old[uname] if r[0])
    eff = sorted({r[5] for r in res_new[uname]})
    print(f"   {uname:<12} 新定义 run_g0 通过 {pn}/12（窗口违规数 {[r[1] for r in res_new[uname]]}，连续比对违规 {[r[2] for r in res_new[uname]]}，"
          f"截断 {sum(r[3] for r in res_new[uname])}，静态 {sum(r[4] for r in res_new[uname])}，有效探针数 {eff}）；"
          f"旧状态机 窗口+连续 通过 {po}/12（窗口违规数 {[r[1] for r in res_old[uname]]}）")
check(all(r[0] for u in res_new for r in res_new[u]), "新定义：库 B 上 4 个使用者 × 12 个种子的正式 run_g0 全部通过（截断、窗口不变性、连续 500 根、静态扫描）")
old_any_pass = {u: sum(1 for r in res_old[u] if r[0]) for u in res_old}
finding("读码+运行", f"旧状态机在库 B 上不是'每个种子都不过'：12 个种子里通过的名额数 {old_any_pass}——它过不过取决于抽到哪个位置，"
                    f"这正是第三轮评审说的'声明回看对带计时的状态机不成立'；新定义对任何种子都过，因为截窗重算与全历史在每个位置都相同（D4-3 穷举）。"
                    f"彩排报告与草案 §9-2 的'旧状态机版在名额号种子下 1 处不过'是单次运行的结果，属实；草案 §4 的'旧状态机版在同样种子下不过'读起来像 7 个种子都不过，措辞应改为'在名额号种子下不过'")

print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - t0:.0f}s）")
