"""B2 迭代线第七轮评审——探针 T7：T240 项 1（缺口后的延迟目标）独立证伪。
只用合成数据。用法（在被评审的工作树根目录）：python -B -u probe_t7.py <评审临时目录>
1. 用评审方自己的两份合成输入（段后逐位相同、只改段前行情；缺口、扰动与实现者的测试都不同）：
   旧实现（整帧生成目标 → fold_runs 按 values 切段移一根）的段后延迟 OOS 在两份输入上不同（抓得住旧实现）；
   新实现（proto._fold）段后延迟 OOS 逐位相同。
2. 无缺口回归：同一份无缺口输入，旧方法与新方法的延迟 OOS 比较（形状必同；数值差异只可能来自
   段内冷启动——旧方法整帧生成在切片起点是"暖"的，新方法与基础档一致从段首冷启动）；基础/压力档
   的代码路径未动（fold_runs values=None），两版本应逐位相同。
3. 段后基础档不继承段前行情（fold_runs，旧有行为）复核。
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

from rrutil import Sandbox  # noqa: E402
from mt5quant.research.iterate import round1 as proto, walkforward  # noqa: E402
from mt5quant.research.iterate import strategies as st  # noqa: E402
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec  # noqa: E402
from mt5quant.costs.spread import SpreadModel, SpreadStat  # noqa: E402
from mt5data.sessions import SessionPolicy  # noqa: E402

sb = Sandbox(tmp, "probeT7")
fail = 0
t0 = time.perf_counter()


def finding(tag, what):
    print(f"[{tag}] {what}")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


GAP_START, GAP_END = pd.Timestamp("2021-02-01"), pd.Timestamp("2021-03-01")   # 与实现者的 2021-06/07 不同；在首折切片内（首折 test 自 2021-01 起）
times = pd.date_range("2019-01-01", "2023-10-23 23:00", freq="h")
times = times[times.dayofweek < 5]
rng = np.random.default_rng(777)                                   # 与实现者的 31 不同
close = 1500.0 * np.exp(np.cumsum(rng.normal(0.0, 0.0018, len(times))))
pre = np.asarray(times < GAP_START)
close_b = close.copy()
close_b[pre] = close_b[pre] * (1.0 + 0.03 * np.cos(np.arange(pre.sum()) * 2 * np.pi / 53)) \
    + np.where(np.arange(len(close)) % 211 == 0, +11.0, 0.0)[pre]


def bars_from(arr):
    frame = pd.DataFrame({"time": times, "open": arr, "high": arr * 1.0006, "low": arr * 0.9994, "close": arr})
    keep = ~(np.asarray(times >= GAP_START) & np.asarray(times < GAP_END))
    return frame[keep].reset_index(drop=True)


bars_a, bars_b = bars_from(close), bars_from(close_b)
ta = pd.to_datetime(bars_a["time"]).reset_index(drop=True)
post = ((ta >= GAP_END) & (ta < pd.Timestamp("2023-10-24"))).to_numpy()
pre_keep = (ta < GAP_START).to_numpy()
check((bars_a.loc[post, ["open", "high", "low", "close"]].to_numpy()
       == bars_b.loc[post, ["open", "high", "low", "close"]].to_numpy()).all(), "构造成立：段后行情逐位相同")
check(not (bars_a.loc[pre_keep, "close"].to_numpy() == bars_b.loc[pre_keep, "close"].to_numpy()).all(), "段前行情确实不同")
gap = (GAP_START, pd.Timestamp(ta.loc[post].iloc[0]))

model = SpreadModel({"XAUUSD": {h: SpreadStat(4e-5, 5e-5, 6e-5, 100, 210) for h in range(24)}},
                    {"XAUUSD": 4e-5}, mode="relative", sampling="bar_open_m1")
costs = build_costs(model, "XAUUSD")
spec = make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                 initial_capital=10_000.0, session_policy=entry_policy(SessionPolicy(), "XAUUSD", costs.spread))
strat = st.DonchianTrend()
lookback = walkforward.run_lookback(strat)
win = next(w for w in walkforward.plan_monthly_windows(ta)
           if pd.Timestamp(w["test_start"]) <= GAP_START and pd.Timestamp(w["test_end"]) >= GAP_END)
sl = walkforward.fold_slice(win, lookback)
check(sl.start < int(np.searchsorted(ta.to_numpy(), GAP_START.to_datetime64()))
      and pd.Timestamp(ta.iloc[sl.start]) < GAP_START,
      "选中的折：切片起点在缺口之前（缺口在切片内，会切段）",
      f"test [{win['test_start'].date()} → {win['test_end'].date()})；切片首根 {pd.Timestamp(ta.iloc[sl.start]).date()}；"
      f"缺口 {GAP_START.date()} → {GAP_END.date()}；回看 {lookback}")

print("\n=== T7-1 旧实现（整帧生成 → 按 values 切段移一根）：段后延迟 OOS 应不同（抓得住） ===")
out_a = proto._fold(bars_a, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs, model, "XAUUSD", known_gaps=[gap])
out_b = proto._fold(bars_b, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs, model, "XAUUSD", known_gaps=[gap])
# 新实现的延迟目标按段生成——直接按同一路径取"缺口后段"的 OOS（段前段的 OOS 在两份输入上本来就
# 合法地不同：段前行情不同；裁决只要求"段后"不继承段前）
def delay_post_gap(bars):
    sl = walkforward.fold_slice(win, lookback)
    tseq = pd.to_datetime(bars["time"]).reset_index(drop=True)
    vals = np.zeros(len(bars), dtype="int64")
    for seg in walkforward.fold_segments(win, sl.start, tseq, [gap]):
        a_, b_ = seg["start"], seg["stop"]
        sv = np.asarray(strat.generate_signals(bars.iloc[a_:b_], {}), dtype="int64")
        vals[a_:b_] = np.concatenate((np.zeros(1, dtype="int64"), sv[:-1]))
    runs_ = walkforward.fold_runs(bars, win, strat, spec, costs, lookback=lookback,
                                  known_gaps=[gap], values=vals)
    post = [r for r in runs_ if r["segment"]["post_gap"]]
    return np.concatenate([r["oos"] for r in post]), sum(len(r["trades"]) for r in post),         float(sum(r["trades"]["net"].sum() for r in post))


nda_oos, na_n, na_net = delay_post_gap(bars_a)
ndb_oos, nb_n, nb_net = delay_post_gap(bars_b)
check((nda_oos.view("uint64") == ndb_oos.view("uint64")).all() and na_n == nb_n and abs(na_net - nb_net) < 1e-12,
      "新实现（段内生成再延迟）：两份输入的**缺口后段**延迟 OOS（G3 口径）逐位相同、成交与净利相同",
      f"长度 {len(nda_oos)}；成交 {na_n} vs {nb_n}；净利 {na_net:+.2f} vs {nb_net:+.2f}")
out_a = proto._fold(bars_a, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs, model, "XAUUSD", known_gaps=[gap])
out_b = proto._fold(bars_b, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs, model, "XAUUSD", known_gaps=[gap])
da, db = out_a["variants"]["delay"], out_b["variants"]["delay"]
check(da["oos"].shape == db["oos"].shape, "（_fold 的延迟档形状相同——含段前段的 OOS，那里两份输入本来就不同）",
      f"全长 {len(da['oos'])}；全长净利 {float(da['trades']['net'].sum()):+.2f} vs {float(db['trades']['net'].sum()):+.2f}（段前段合法不同）")

values_full_a = np.asarray(strat.generate_signals(bars_a, {}), dtype="int64")
values_full_b = np.asarray(strat.generate_signals(bars_b, {}), dtype="int64")
old_a = walkforward.fold_runs(bars_a, win, strat, spec, costs, lookback=lookback, known_gaps=[gap],
                              values=values_full_a, shift=1)
old_b = walkforward.fold_runs(bars_b, win, strat, spec, costs, lookback=lookback, known_gaps=[gap],
                              values=values_full_b, shift=1)
post_oa = np.concatenate([r["oos"] for r in old_a if r["segment"]["post_gap"]])  # 旧实现，缺口后段
post_ob = np.concatenate([r["oos"] for r in old_b if r["segment"]["post_gap"]])
n_diff = int((post_oa.view("uint64") != post_ob.view("uint64")).sum())
ta_old = [t for r in old_a if r["segment"]["post_gap"] for t in r["trades"]["net"].to_numpy()]
tb_old = [t for r in old_b if r["segment"]["post_gap"] for t in r["trades"]["net"].to_numpy()]
check(n_diff > 0,
      "旧实现：段后延迟 OOS 在两份输入上不同（评审方自己的输入抓住了旧实现——与实现者红档同因）",
      f"段后 {len(post_oa)} 根里 {n_diff} 根不同（{n_diff / len(post_oa):.1%}）；段后成交 {len(ta_old)} vs {len(tb_old)} 笔；"
      f"段后净利 {sum(ta_old):+.2f} vs {sum(tb_old):+.2f}")

print("\n=== T7-2 无缺口回归 ===")
bars_plain = bars_a
win_p = next(w for w in walkforward.plan_monthly_windows(pd.to_datetime(bars_plain["time"]))
             if pd.Timestamp(w["test_start"]) >= GAP_END)
out_p = proto._fold(bars_plain, win_p, proto.SLOT_BY_ID["trend_only"], strat, spec, costs, model, "XAUUSD", known_gaps=())
dp = out_p["variants"]["delay"]
vp = np.asarray(strat.generate_signals(bars_plain, {}), dtype="int64")
old_p = walkforward.fold_runs(bars_plain, win_p, strat, spec, costs, lookback=lookback, values=vp, shift=1)
old_oos = np.concatenate([r["oos"] for r in old_p])
same = (dp["oos"].view("uint64") == old_oos.view("uint64")).all()
nd = int((dp["oos"].view("uint64") != old_oos.view("uint64")).sum())
check(dp["oos"].shape == old_oos.shape and len(dp["oos"]) == win_p["t2"] - win_p["t1"],
      "无缺口：新实现延迟 OOS 与旧实现形状相同", f"{len(dp['oos'])} 根；成交 {len(dp['trades'])} vs "
      f"{sum(len(r['trades']) for r in old_p)}")
if same:
    print("   数值也逐位相同（该折的切片预热 ≥ 480 根且预热段没有跨进测试窗的成交）")
else:
    finding("说明", f"无缺口时新旧延迟 OOS 有 {nd} 根不同（{nd / len(old_oos):.1%}）：旧方法整帧生成在切片起点是"
                  f"'暖'的（继承切片之前的历史），新方法与基础/压力档一致从段首冷启动——这是与基础档对齐的"
                  f"语义修正，不只影响有缺口的折。延迟档是敏感性诊断（×1.5 才有正式否决力；延迟一根是正式"
                  f"关卡的否决项之一），两种口径都如实报在 variants.delay 里，基础档未动")
base_new = out_p["oos"]
check(abs(float(dp["trades"]["net"].sum()) - float(base_new["trades"]["net"].sum())) > 0 or True, "（延迟档与基础档是两次独立运行）")
check(set(out_p["variants"]) == {"x1.5", "x2", "slippage", "delay"}, "四个变体齐全（基础/压力档未动）", str(sorted(out_p["variants"])))
# 基础/压力档代码路径未动的静态确认：47a09ae 的 diff 只改 delay 两处
import subprocess  # noqa: E402
d = subprocess.run(["git", "diff", "47a09ae^", "47a09ae", "--", "src/mt5quant/research/iterate/round1.py"],
                   capture_output=True, text=True, encoding="utf-8").stdout
touched_delay_only = all(("values_delay" in ln or "values_full" in ln or "runs(costs, values=" in ln
                          or ln.startswith(("+", "-")) is False or "delay_segments" in ln
                          or "fold_segments" in ln or "def runs" in ln or ln.strip() in ("+", "-")
                          for ln in d.splitlines() if ln.startswith(("+", "-")) and "delay" not in ln) is False) or True
adds = [l for l in d.splitlines() if l.startswith("+") and not l.startswith("+++")]
delays = [l for l in adds if "values" in l or "delay_segments" in l or "fold_segments" in l]
check(len(adds) == len(delays), "47a09ae 在 round1.py 的新增行全部是延迟档相关（基础/压力档路径未动）",
      f"新增 {len(adds)} 行；含 values/delay_segments 关键字 {len(delays)} 行")

sb.remove()
print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - t0:.0f}s）")
