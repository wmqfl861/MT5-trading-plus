"""B2 iter1 独立评审——探针 B/C：评估器（未来函数、成交语义、成本）与滚动评估（泄漏）。

用法（在被评审的工作树根目录）：
    python -B probe_eval.py
全部用合成行情（不含任何真实行情），不读研究库。只调用被评审包的生产函数。
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))

from mt5quant.costs.spread import SpreadModel, SpreadStat  # noqa: E402
from mt5quant.research.iterate import evaluator, features, library, regime, walkforward  # noqa: E402
from mt5quant.research.iterate.evaluator import entry_mask, simulate, spread_table  # noqa: E402
from mt5quant.research.iterate.runner import CostSetup  # noqa: E402
from mt5quant.research.iterate.walkforward import plan_yearly_windows, restricted_sims, walk_forward  # noqa: E402
from mt5data.sessions import SessionPolicy  # noqa: E402

fail = 0
LEVEL = {"stop", "take_profit", "take_profit_gap"}


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def obs(tag, what):
    print(f"[{tag}] {what}")


NY = "America/New_York"


def ny_hour(times):
    return pd.to_datetime(pd.Series(times)).dt.tz_localize("UTC").dt.tz_convert(NY).dt.hour.to_numpy()


# ------------------------------------------------------------ 合成世界
def world(seed, n=600):
    rng = np.random.default_rng(seed)
    t = pd.date_range("2022-03-01", periods=n, freq="h")
    close = 1800.0 * np.exp(np.cumsum(rng.normal(0.0, 0.003, n)))
    open_ = np.concatenate(([close[0]], close[:-1])) * (1 + rng.normal(0.0, 0.0015, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0.0, 0.0025, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0.0, 0.0025, n)))
    des = np.zeros(n, dtype="int8")
    s = 0
    for i in range(n):
        if rng.random() < 0.06:
            s = int(rng.choice([-1, 0, 1]))
        des[i] = s
    atr = rng.uniform(4.0, 16.0, n)
    atr[rng.random(n) < 0.01] = np.nan
    stop_k = rng.choice([1.5, 2.0, 3.0, np.nan], n)
    dist = atr * np.where(np.isnan(stop_k), 1.0, stop_k)      # 与 library.size_distance 同式
    dist[rng.random(n) < 0.01] = np.nan
    hours = ny_hour(t)
    spread = np.where(hours == 17, 24e-5, (hours + 1) * 1e-5)
    policy = SessionPolicy().with_forbidden_hours({"XAUUSD": {17}})
    ok = np.array([policy.entry_allowed("XAUUSD", x.to_pydatetime()) for x in t])
    take_k = rng.choice([2.0, 3.5, np.nan], n)
    ts = rng.choice([0.0, 0.0, 0.0, 4.0, 30.0], n)
    return dict(t=t, o=open_, h=high, l=low, c=close, des=des, atr=atr, dist=dist, spread=spread,
                ok=ok, stop=stop_k, take=take_k, ts=ts)


def run(w, **over):
    kw = dict(time=w["t"].to_numpy(), open_=w["o"], high=w["h"], low=w["l"], close=w["c"],
              desired=w["des"], size_dist=w["dist"], atr14=w["atr"], spread_rel=w["spread"],
              entry_ok=w["ok"], stop_k=w["stop"], take_k=w["take"], time_stop=w["ts"],
              risk_frac=0.005, max_leverage=1.0)
    kw.update(over)
    return simulate(**kw)


print("B2 iter1 review — probe B (evaluator) + C (walk-forward), synthetic data only")

# ------------------------------------------------------------ B1 入场决定不看成交 bar 的高低收
print("\n=== B1 入场：是否成交、成交价、手数只看信号 bar 与成交 bar 的开盘价 ===")
n_entries = 0
bad = 0
bad_open = 0
for seed in range(6):
    w = world(seed)
    base = run(w)
    for q in range(min(len(base.trades), 60)):
        tr = base.trades.iloc[q]
        j = int(tr["entry_i"])
        w2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in w.items()}
        w2["h"][j] *= 1.0 + 0.03 * (1 + (j % 3))      # 成交 bar 的高低价大改
        w2["l"][j] *= 1.0 - 0.03 * (1 + (j % 3))
        w2["c"][j] *= 1.0 + 0.04 * ((j % 5) - 2)
        r2 = run(w2)
        m = r2.trades[r2.trades["entry_i"] == j]
        n_entries += 1
        if len(m) != 1 or not (m.iloc[0]["entry_px"] == tr["entry_px"] and m.iloc[0]["units"] == tr["units"]
                               and m.iloc[0]["side"] == tr["side"]):
            bad += 1
        # 开盘价变 → 仍成交（手数不因价格变，除非触顶）；成交价按同一比例变
        w3 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in w.items()}
        w3["o"][j] *= 1.01
        w3["h"][j] = max(w3["h"][j], w3["o"][j])
        w3["l"][j] = min(w3["l"][j], w3["o"][j])
        r3 = run(w3)
        m3 = r3.trades[r3.trades["entry_i"] == j]
        if len(m3) != 1:
            bad_open += 1
check(bad == 0 and n_entries > 200, f"{n_entries} 次入场：把成交 bar 的高/低/收改掉，入场价、手数、方向逐位不变",
      f"不变 {n_entries - bad}/{n_entries}")
check(bad_open == 0, f"成交 bar 开盘价 +1%：仍然成交（{n_entries - bad_open}/{n_entries}）——开盘价只决定成交价")

# ------------------------------------------------------------ B2 信号与行情的因果性
print("\n=== B2 因果性：改 t 之后的行情/信号，t 及之前的权益与已平仓交易逐位不变 ===")
n_ok = 0
n_tot = 0
for seed in range(6, 12):
    w = world(seed)
    base = run(w)
    for t in (50, 150, 300, 450):
        w2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in w.items()}
        w2["c"][t + 1:] *= 1.5
        w2["o"][t + 1:] *= 1.5
        w2["h"][t + 1:] *= 1.5
        w2["l"][t + 1:] *= 1.5
        w2["des"][t + 1:] = -w2["des"][t + 1:]          # 之后的信号全部反号
        r2 = run(w2)
        n_tot += 1
        n_ok += (np.array_equal(base.equity[:t + 1], r2.equity[:t + 1])
                 and np.array_equal(base.position[:t + 1], r2.position[:t + 1])
                 and base.trades[base.trades["exit_i"] <= t].equals(r2.trades[r2.trades["exit_i"] <= t]))
check(n_ok == n_tot, f"{n_tot} 个 (序列, t) 组合：权益、持仓、已平仓交易在 t 及之前逐位不变", f"{n_ok}/{n_tot}")

# ------------------------------------------------------------ B9/B10/B11 恒等式（随机场景，含跳空/时间止损/缺 ATR）
print("\n=== B9–B11 随机场景里的成本、权益、风险恒等式（含跳空、时间止损、ATR 缺失、禁入 bar）===")
worst_cost = worst_eq = worst_risk = 0.0
n_trades = 0
reasons = {}
capped = 0
for seed in range(20):
    w = world(seed, n=500)
    res = run(w)
    tr = res.trades
    n_trades += len(tr)
    for r in tr["reason"]:
        reasons[r] = reasons.get(r, 0) + 1
    cost_bar = np.zeros(len(w["o"]))
    closed = np.zeros(len(w["o"]))
    for q in range(len(tr)):
        ei, xi = int(tr["entry_i"].iloc[q]), int(tr["exit_i"].iloc[q])
        u, px, xp, rsn = tr["units"].iloc[q], tr["entry_px"].iloc[q], tr["exit_px"].iloc[q], tr["reason"].iloc[q]
        d = 1.0 if tr["side"].iloc[q] == "long" else -1.0
        cost_bar[ei] += u * 0.5 * w["spread"][ei] * w["o"][ei]
        ref = xp if rsn in LEVEL else (w["o"][xi] if rsn in ("signal", "stop_gap") else w["c"][xi])
        cost_bar[xi] += u * 0.5 * w["spread"][xi] * ref
        closed[xi] += (xp - px) * u * d
        # 风险恒等式：未触顶的有硬止损入场，止损价与入场价之差 × 手数 = risk_frac
        if np.isfinite(w["stop"][ei - 1]) and np.isfinite(w["atr"][ei - 1]):
            dist = w["atr"][ei - 1] * w["stop"][ei - 1]
            if u * dist < 0.005 * (1 - 1e-9):              # 名义触顶、手数被压低
                capped += 1
            else:
                worst_risk = max(worst_risk, abs(u * dist - 0.005))
    worst_cost = max(worst_cost, float(np.abs(cost_bar - res.spread_cost).max(initial=0.0)))
    eq = 1.0 + np.cumsum(closed)
    # 浮动盈亏按"当时开仓的那笔交易"独立重算
    for j in range(len(w["o"])):
        open_tr = tr[(tr["entry_i"] <= j) & (tr["exit_i"] > j)]
        if len(open_tr):
            o_ = open_tr.iloc[0]
            d = 1.0 if o_["side"] == "long" else -1.0
            eq[j] += (w["c"][j] - d * 0.5 * w["spread"][j] * w["c"][j] - o_["entry_px"]) * o_["units"] * d
        else:
            worst_eq = max(worst_eq, abs(float(res.position[j])))
    worst_eq = max(worst_eq, float(np.abs(eq - res.equity).max(initial=0.0)),
                   float(np.abs(res.equity - 1.0 - np.cumsum(np.concatenate(([0.0], res.ret[1:])))).max(initial=0.0)))
check(worst_cost < 1e-12, f"{n_trades} 笔交易：逐 bar 点差成本 = Σ(两腿各半个点差)", f"最大绝对差 {worst_cost:.2e}")
check(worst_eq < 1e-12, "权益 = 1 + 已平仓盈亏 + 浮动盈亏（多头按 close − s/2、空头按 close + s/2 估值），独立重算逐位一致",
      f"最大绝对差 {worst_eq:.2e}")
check(worst_risk < 1e-12, "未触顶且有硬止损的入场：手数 × (止损倍数 × 信号 bar ATR) = 0.5%（每笔风险恰为 risk_frac）",
      f"最大绝对差 {worst_risk:.2e}；名义触顶被压低手数的入场 {capped} 笔（这些的风险小于 0.5%）")
print("   出场原因分布：", reasons)

# ------------------------------------------------------------ B3/B4 点差小时
print("\n=== B3/B4 点差取成交 bar 的纽约小时：入场腿、盘中腿、开盘腿对；收盘腿用的是开盘小时 ===")


def model(hour_values):
    per = {"XAUUSD": {h: SpreadStat(median=v * 0.6, p90=v, p99=v * 1.5, n=100, n_days=100)
                      for h, v in hour_values.items()}}
    return SpreadModel(per, {"XAUUSD": 1e-5}, mode="relative", sampling="bar_open_m1")


hours = {h: (h + 1) * 1e-5 for h in range(24) if h != 17}
mdl = model(hours)
t = pd.date_range("2023-07-01 14:00", periods=8, freq="h")          # 纽约 10:00–17:00（夏令时）
bars = pd.DataFrame({"time": t})
tab = spread_table(bars, mdl, "XAUUSD")
exp = [(h + 1) * 1e-5 for h in [10, 11, 12, 13, 14, 15, 16, 17]]
check(np.allclose(tab, [e if e != 18e-5 else max(hours.values()) for e in exp]),
      "spread_table：每根 bar = 其纽约小时的 p90；17 点取全天最大 p90",
      f"{[f"{x:.0e}" for x in tab]}")
t2 = pd.date_range("2023-12-01 15:00", periods=8, freq="h")        # 纽约 10:00–17:00（冬令时，UTC 差 1 小时）
check(np.allclose(spread_table(pd.DataFrame({"time": t2}), mdl, "XAUUSD"),
                  [e if e != 18e-5 else max(hours.values()) for e in exp]),
      "冬令时同一纽约小时序列得到同一张表（按纽约本地小时分桶，不按 UTC）")
med = spread_table(pd.DataFrame({"time": t}), mdl, "XAUUSD", stat="median")
check(med[6] == 0.6 * 17e-5 and med[7] == max(hours.values()) * 0.6,
      "median 口径：缺统计小时取'全天最大 median'而不是'全天最大 p90'（观察 B-2）",
      f"16 点 median {med[6]:.1e}；17 点 median 口径 {med[7]:.1e}，p90 口径 {tab[7]:.1e}，"
      f"若按 sessions.toml 的'取全天最大 p90'应为 {max(hours.values()):.1e}")
# 入场腿用成交 bar 的小时，不用信号 bar 的小时
n = 3
w = dict(t=t[:n], o=np.full(n, 1800.0), h=np.full(n, 1801.0), l=np.full(n, 1799.0), c=np.full(n, 1800.0),
         des=np.array([1, 1, 0], dtype="int8"), atr=np.full(n, 10.0), dist=np.full(n, 20.0),
         spread=tab[:n], ok=np.ones(n, bool), stop=np.full(n, np.nan), take=np.full(n, np.nan),
         ts=np.zeros(n))
w["o"] = np.array([1800.0, 1800.0, 1800.0])
res = run(w)
e_px = res.trades.iloc[0]["entry_px"]
check(abs(e_px - (1800.0 + 0.5 * tab[1] * 1800.0)) < 1e-9 and abs(e_px - (1800.0 + 0.5 * tab[0] * 1800.0)) > 1e-6,
      "入场腿点差 = 成交 bar（bar 1，纽约 11 点）的小时点差，不是信号 bar（纽约 10 点）的",
      f"entry_px − open = {e_px - 1800.0:.6f}；s(11)/2×价 = {0.5 * tab[1] * 1800:.6f}；s(10)/2×价 = {0.5 * tab[0] * 1800:.6f}")
# 收盘腿（时间止损）在纽约 16 点的 bar 上按收盘价出：收盘时刻其实是 17 点（缺统计 → 全天最大）
w2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in w.items()}
w2["t"] = pd.date_range("2023-07-01 18:00", periods=5, freq="h")    # 纽约 14,15,16,17,18
w2["o"] = w2["c"] = np.full(5, 1800.0)
w2["h"] = np.full(5, 1801.0)
w2["l"] = np.full(5, 1799.0)
w2["spread"] = spread_table(pd.DataFrame({"time": w2["t"]}), mdl, "XAUUSD")
w2["ok"] = np.ones(5, bool)
w2["des"] = np.array([1, 1, 0, 0, 0], dtype="int8")
w2["atr"] = np.full(5, 10.0)
w2["dist"] = np.full(5, 20.0)
w2["stop"] = np.full(5, np.nan)
w2["take"] = np.full(5, np.nan)
w2["ts"] = np.array([1.0, 1.0, 0.0, 0.0, 0.0])          # bar 1（纽约 15 点）入场，bar 2（纽约 16 点）收盘按时间止损出
r2 = run(w2)
x_px = r2.trades.iloc[0]["exit_px"]
check(r2.trades.iloc[0]["reason"] == "time_stop" and r2.trades.iloc[0]["exit_i"] == 2
      and abs((x_px - 1800.0) - (-0.5 * w2["spread"][2] * 1800.0)) < 1e-9
      and abs((x_px - 1800.0) - (-0.5 * w2["spread"][3] * 1800.0)) > 1e-7,
      "时间止损在纽约 16 点的 bar 收盘出场：用的是 16 点的点差，不是收盘时刻（17 点，缺统计 → 全天最大）的",
      f"出场价 − close = {x_px - 1800.0:.6f}；−s(16)/2×价 = {-0.5 * w2['spread'][2] * 1800:.6f}；"
      f"−s(17)/2×价 = {-0.5 * w2['spread'][3] * 1800:.6f}")
obs("观察 B-1", "收盘出场的腿（time_stop / end_of_data / 收盘估值）用 bar 开盘小时的点差，不是收盘小时的；"
                "盘中止损止盈的小时本来未知，用开盘小时是合理近似。只有跨 17 点边界的收盘腿有差别")

# ------------------------------------------------------------ B6 多空两侧的止损优先与跳空
print("\n=== B6 多空两侧：同根都触及止损优先；跳空穿止损按开盘、穿止盈按价位；入场当根不做跳空判定 ===")
flat = lambda k: [(1800, 1801, 1799, 1800)] * k
S = 4e-4
HS = S / 2


def hand(ohlc, des, **kw):
    n = len(des)
    a = np.asarray(list(ohlc) + [FLAT] * (n - len(ohlc)), dtype="float64")
    kw.setdefault("size_dist", np.full(n, 4.0))
    kw.setdefault("atr14", np.full(n, 2.0))
    kw.setdefault("spread_rel", np.full(n, S))
    kw.setdefault("entry_ok", np.ones(n, bool))
    return simulate(time=pd.date_range("2023-06-01", periods=n, freq="h").to_numpy(), open_=a[:, 0],
                    high=a[:, 1], low=a[:, 2], close=a[:, 3], desired=np.asarray(des, dtype="int8"),
                    stop_k=2.0, take_k=3.0, **kw)


FLAT = (1800, 1801, 1799, 1800)
base = [(1800, 1801, 1799, 1800), (1800, 1802, 1798, 1801)]
long_both = hand(base + [(1801, 1812, 1788, 1800)] + flat(2), [1, 1, 0, 0, 0]).trades.iloc[0]
short_both = hand(base + [(1801, 1812, 1788, 1800)] + flat(2), [-1, -1, 0, 0, 0]).trades.iloc[0]
check(long_both["reason"] == "stop" and short_both["reason"] == "stop", "多空两侧同根触及止损止盈 → 止损",
      f"{long_both['reason']} / {short_both['reason']}")
long_gap_s = hand(base + [(1780, 1781, 1779, 1780)] + flat(2), [1, 1, 0, 0, 0]).trades.iloc[0]
short_gap_s = hand(base + [(1820, 1821, 1819, 1820)] + flat(2), [-1, -1, 0, 0, 0]).trades.iloc[0]
check(long_gap_s["reason"] == "stop_gap" and abs(long_gap_s["exit_px"] - 1780 * (1 - HS)) < 1e-9
      and short_gap_s["reason"] == "stop_gap" and abs(short_gap_s["exit_px"] - 1820 * (1 + HS)) < 1e-9,
      "跳空穿止损：按开盘价 ± 半点差成交（多头按 Bid=开−s/2，空头按 Ask=开+s/2）",
      f"{long_gap_s['exit_px']:.4f} / {short_gap_s['exit_px']:.4f}")
long_gap_t = hand(base + [(1810, 1811, 1809, 1810)] + flat(2), [1, 1, 0, 0, 0]).trades.iloc[0]
short_gap_t = hand(base + [(1790, 1791, 1789, 1790)] + flat(2), [-1, -1, 0, 0, 0]).trades.iloc[0]
check(long_gap_t["reason"] == "take_profit_gap" and abs(long_gap_t["exit_px"] - (1800 * (1 + HS) + 6.0)) < 1e-9
      and short_gap_t["reason"] == "take_profit_gap" and abs(short_gap_t["exit_px"] - (1800 * (1 - HS) - 6.0)) < 1e-9,
      "跳空穿止盈：按止盈价位成交（保守）", f"{long_gap_t['exit_px']:.4f} / {short_gap_t['exit_px']:.4f}")
# 触发侧的半点差：多头止损 Bid 触发、空头止损 Ask 触发——各差一个半点差（边界用例）
long_edge = hand(base + [(1800, 1801, 1796.5, 1800)] + flat(2), [1, 1, 0, 0, 0]).trades.iloc[0]
long_ctrl = hand(base + [(1800, 1801, 1796.9, 1800)] + flat(2), [1, 1, 0, 0, 0]).trades.iloc[0]
short_edge = hand(base + [(1800, 1803.3, 1799, 1800)] + flat(2), [-1, -1, 0, 0, 0]).trades.iloc[0]
short_ctrl = hand(base + [(1800, 1803.2, 1799, 1800)] + flat(2), [-1, -1, 0, 0, 0]).trades.iloc[0]
check(long_edge["reason"] == "stop" and long_ctrl["reason"] != "stop"
      and short_edge["reason"] == "stop" and short_ctrl["reason"] != "stop",
      "触发判定带半点差：多头 low − s/2 ≤ SL 才触发（low=1796.5 触发、1796.9 不触发）；空头 high + s/2 ≥ SL（1803.3 触发、1803.2 不触发）",
      f"多头 SL={1800 * (1 + HS) - 4:.4f}，空头 SL={1800 * (1 - HS) + 4:.4f}")

# ------------------------------------------------------------ B12 策略切换：目标方向不变则不交易
print("\n=== B12 目标方向不变、止损参数变了（年界换策略的形态）：持仓与原止损沿用，不产生交易 ===")
n = 6
w = dict(t=pd.date_range("2023-06-01", periods=n, freq="h"), o=np.full(n, 1800.0), h=np.full(n, 1801.0),
         l=np.full(n, 1799.0), c=np.full(n, 1800.0), des=np.array([1, 1, 1, 1, 0, 0], dtype="int8"),
         atr=np.full(n, 2.0), dist=np.full(n, 4.0), spread=np.full(n, S), ok=np.ones(n, bool),
         stop=np.array([2.0, 2.0, 3.0, 3.0, 3.0, 3.0]), take=np.full(n, np.nan), ts=np.zeros(n))
res = run(w)
check(len(res.trades) == 1 and res.trades.iloc[0]["entry_i"] == 1 and res.trades.iloc[0]["exit_i"] == 5
      and res.trades.iloc[0]["reason"] == "signal",
      "bar 1 入场后 stop 由 2.0 变 3.0、目标方向不变：不换仓、不收费；bar 5 开盘按信号出",
      f"trades={len(res.trades)}, spread_cost={res.spread_cost.sum():.8f}（= 一个来回）")

# ------------------------------------------------------------ C 滚动评估：截断不变性
print("\n=== C 滚动评估：把数据截在训练窗终点 t1，逐窗逐状态的选择逐位相同（只用 [0, t1) 的数据）===")


def synth(n=30000, seed=17):
    rng = np.random.default_rng(seed)
    times = pd.date_range("2014-01-06", periods=n * 2, freq="h")
    times = times[times.dayofweek < 5][:n]
    vol = 0.0015 * np.exp(0.3 * np.cumsum(rng.normal(0, 0.05, n)))
    close = 1300.0 * np.exp(np.cumsum(rng.normal(0.0, 1.0, n) * vol))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.0007, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.0007, n)))
    return pd.DataFrame({"time": times, "open": open_, "high": high, "low": low, "close": close})


bars = synth()
feats = features.compute_features(bars)
n = len(bars)
cost = CostSetup(np.full(n, 5e-5), np.full(n, 4.2e-5), np.ones(n, bool), feats["atr14"].to_numpy(), 0.005, 1.0)
cfgs = [c for c in library.SELECTABLE if c.key in (
    "ma_cross(fast=5,slow=15)", "ma_cross(fast=20,slow=50)", "donchian(entry_days=20,exit_days=4)",
    "donchian(entry_days=10,exit_days=2)", "bb_mr(k=2.0,n=20)", "rsi_mr(hi=70,lo=30,n=14)",
    "breakout_atr(atr_k=2.5,entry_n=24)", "voltrend_long(sma_n=200)[vol k=2.0 w=20]")]
series = {c.key: (c, library.build_series(c, bars)) for c in cfgs}
windows = plan_yearly_windows(bars["time"], train_years=3)
print(f"   合成 {n} 根；窗口 {[w['year'] for w in windows]}；候选 {len(cfgs)}")
tot = okc = 0
for model in (regime.AdxMaRegime(), regime.MaSlopeRegime(), regime.SingleRegime()):
    labels = model.labels(bars, feats)
    restricted = restricted_sims(bars, model, series, cost, labels.to_numpy())
    fulls = {rule: walk_forward(bars, feats, model, series, cost, rule=rule, restricted=restricted)
             for rule in ("best_sharpe", "stable_sharpe")}
    for wi, wdw in enumerate(windows):
        t1 = wdw["t1"]
        b_tr = bars.iloc[:t1].reset_index(drop=True)
        f_tr = feats.iloc[:t1].reset_index(drop=True)
        s_tr = {k: (c, library.build_series(c, b_tr)) for k, (c, _) in series.items()}
        c_tr = CostSetup(cost.spread_p90[:t1], cost.spread_median[:t1], cost.entry_ok[:t1],
                         cost.atr14[:t1], 0.005, 1.0)
        r_tr = restricted_sims(b_tr, model, s_tr, c_tr, model.labels(b_tr, f_tr).to_numpy())
        bpy_all = (t1 - 1) / ((pd.to_datetime(b_tr["time"]).iloc[-1] - pd.to_datetime(b_tr["time"]).iloc[0])
                              .total_seconds() / 86400.0 / 365.25)
        years = pd.to_datetime(b_tr["time"]).dt.year.to_numpy()
        for st in model.states:
            cands = []
            for key in s_tr:
                sim = r_tr[(key, st)]
                r = np.asarray(sim.ret)[wdw["t0"]:t1]
                std = r.std(ddof=1)
                score = None if std <= 0 else r.mean() / std * np.sqrt(bpy_all)
                pos_years = int(sum(1 for y in np.unique(years[wdw["t0"]:t1])
                                    if r[years[wdw["t0"]:t1] == y].sum() > 0))
                ntr = int(((sim.trades["entry_i"] >= wdw["t0"]) & (sim.trades["entry_i"] < t1)).sum())
                cands.append((key, score, pos_years, ntr))
            for rule in ("best_sharpe", "stable_sharpe"):
                pool = [c_ for c_ in cands if c_[1] is not None and (
                    rule == "best_sharpe" or (c_[3] >= 20 and c_[2] >= 2))]
                mine = None
                if pool:
                    best = max(pool, key=lambda c_: c_[1])
                    mine = best[0] if best[1] > 0 else None
                theirs = fulls[rule]["windows"][wi]["selection"][st]["chosen"]
                tot += 1
                okc += (mine == theirs)
print(f"   {tot} 个 (模型, 规则, 窗口, 状态) 组合，截断在 t1 上的独立打分与完整数据上的选择相同 {okc} 个")
check(okc == tot, "选择只用了训练窗数据：把数据截在 t1 重算全部特征、信号、限定模拟后，被选者逐位相同",
      f"{okc}/{tot}")

print(f"\nSUMMARY: fail={fail}")
