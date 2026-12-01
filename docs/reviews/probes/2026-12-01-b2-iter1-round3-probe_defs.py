# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_defs.py
# 原名：probe_defs3.py；来源：探针 D3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 D3：两个新定义的正确性（只用合成数据）。

用法（在被评审的工作树根目录）：python -B probe_defs3.py <评审临时目录>
1. 历史均值基准（裁决五第 4 项）：月界、锚、缺月、最少观测 18、首折 23 个完整月；
   独立重算（pandas 月末重采样）；因果性；与裁决原意的对照。
2. 均值回归的有限窗定义（裁决五第 9 项）：96/115 的可证明性（穷举核对）、重新入场语义、
   在超过 2000 根不回均值的合成路径上全历史与截窗逐位相同；G0 窗口不变性与截断检查。
"""
from __future__ import annotations

import inspect
import os
import sys

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
from mt5quant.research.iterate import library, synthetic  # noqa: E402
from mt5quant.research.iterate.data import load_dev_view, qualified_start  # noqa: E402
from mt5quant.research.iterate.strategies import HistMeanBaseline, RangeMeanRevert, monthly_returns  # noqa: E402
from mt5quant.research.iterate.walkforward import fit_slice, plan_monthly_windows  # noqa: E402
from mt5quant.validation.lookahead import check_no_lookahead, check_window_invariance  # noqa: E402

fail = 0


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


print("B2 第三轮评审 — 探针 D3（两个新定义）")

# ====================================================================== 1. 历史均值基准
print("\n=== D3-1 历史均值基准：月界、锚、月收益（手算对账） ===")
times = pd.date_range("2019-01-01", "2022-06-15", freq="h")
times = times[times.dayofweek < 5]
rng = np.random.default_rng(3)
close = 1500.0 * np.exp(np.cumsum(rng.normal(0.0001, 0.002, len(times))))
bars = pd.DataFrame({"time": times, "open": close, "high": close * 1.001, "low": close * 0.999, "close": close})
tab = monthly_returns(bars)
feb_last = bars.loc[pd.to_datetime(bars["time"]) < pd.Timestamp("2021-03-01"), "close"].iloc[-1]
mar_last = bars.loc[(pd.to_datetime(bars["time"]) >= pd.Timestamp("2021-03-01"))
                    & (pd.to_datetime(bars["time"]) < pd.Timestamp("2021-04-01")), "close"].iloc[-1]
row = tab[tab["month"] == pd.Timestamp("2021-03-01")].iloc[0]
check(abs(row["ret"] - (mar_last / feb_last - 1.0)) < 1e-12 and bool(row["complete"]),
      "2021-03 的月收益 = 3 月最后一根收盘 ÷ 2 月最后一根收盘 − 1（月初锚在上一个日历月内）",
      f"{row['ret']:+.6f} vs {mar_last / feb_last - 1.0:+.6f}")
last_month = tab.iloc[-1]
check(not bool(last_month["complete"]), "切片末尾的半个月（2021-06 只到 15 日）记缺月（该月未走完）",
      f"month={last_month['month'].date()} complete={bool(last_month['complete'])}")
cut = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2021-06-01")]
tab2 = monthly_returns(cut)
check(bool(tab2.iloc[-1]["complete"]) and tab2.iloc[-1]["month"] == pd.Timestamp("2021-05-01"),
      "切片止于 2021-06-01 之前的最后一根：2021-05 记为已走完的完整月")

print("\n=== D3-2 缺月：整月没有 bar、薄月（bar 数不足中位数的 50%）、月初锚不在上一个日历月 ===")
t_all = pd.to_datetime(times)
keep_nov = ~((t_all >= pd.Timestamp("2020-11-01")) & (t_all < pd.Timestamp("2020-12-01")))
b_no = bars[keep_nov].reset_index(drop=True)
tabn = monthly_returns(b_no)
r_nov = tabn[tabn["month"] == pd.Timestamp("2020-11-01")].iloc[0]
r_dec = tabn[tabn["month"] == pd.Timestamp("2020-12-01")].iloc[0]
check(not bool(r_nov["complete"]) and not bool(r_dec["complete"]),
      "2020-11 整月没有 bar：11 月记缺月；12 月的月初锚落在 10 月（不在上一个日历月内）→ 也记缺月",
      f"nov complete={bool(r_nov['complete'])}, dec complete={bool(r_dec['complete'])}, dec anchor_ok={bool(r_dec['anchor_ok'])}")
thin_mask = ((t_all >= pd.Timestamp("2021-02-01")) & (t_all < pd.Timestamp("2021-03-01")))
drop = thin_mask & (rng.random(len(times)) > 0.05)
b_thin = bars[~drop].reset_index(drop=True)
tabt = monthly_returns(b_thin)
r_feb = tabt[tabt["month"] == pd.Timestamp("2021-02-01")].iloc[0]
check(not bool(r_feb["complete"]) and r_feb["ret"] is not None,
      "2021-02 只剩约 5% 的 bar：有收益但 bar 数不足中位数的 50% → 不完整（不计入均值，不补零）",
      f"bars={r_feb['bars']} complete={bool(r_feb['complete'])}")
print("   不完整的月：缺月/锚不合的收益为 NaN，薄月有收益但被标 incomplete；均值只用 complete 的月")

print("\n=== D3-3 fit：24 个月窗口、最少 18、方向、因果性、独立重算 ===")
strat = HistMeanBaseline()
train_end = pd.Timestamp("2021-06-01")
in_sample = bars[pd.to_datetime(bars["time"]) < train_end]
model = strat.fit({"XAUUSD": in_sample}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
tabw = monthly_returns(in_sample)
tabw = tabw[(tabw["month"] >= pd.Timestamp("2019-06-01")) & (tabw["month"] < pd.Timestamp("2021-06-01"))]
comp = tabw[tabw["complete"]]
check(model["n_months"] == len(comp) and model["months_in_window"] == 24
      and model["month_first"] == comp["month"].iloc[0].isoformat()
      and model["month_last"] == comp["month"].iloc[-1].isoformat(),
      "fit 只取 [train_end 所在月 − 24 个月, train_end 所在月) 这 24 个日历月；n_months = 其中完整月的个数",
      f"n={model['n_months']}, in_window={model['months_in_window']}, {model['month_first'][:10]} → {model['month_last'][:10]}")
mc = in_sample.set_index(pd.to_datetime(in_sample["time"]))["close"].resample("ME").last()
mret = mc.pct_change().dropna()
mret = mret[(mret.index >= pd.Timestamp("2019-06-30")) & (mret.index <= pd.Timestamp("2021-05-31"))]
check(abs(model["mean_monthly_return"] - float(mret.mean())) < 1e-12 and len(mret) == model["n_months"],
      "独立重算：24 个完整月简单收益的算术均值（月末重采样）与 fit 一致",
      f"{model['mean_monthly_return']:+.8f} vs {float(mret.mean()):+.8f}（{len(mret)} 个月）")
check(model["direction"] == int(np.sign(model["mean_monthly_return"])), "方向 = 均值的符号", str(model["direction"]))
extra = pd.DataFrame({"time": pd.date_range("2017-01-01", periods=4000, freq="h"),
                      "open": 1.0, "high": 1.0, "low": 1.0, "close": np.linspace(1.0, 9.0, 4000)})
model2 = strat.fit({"XAUUSD": pd.concat([extra, in_sample]).reset_index(drop=True)}, {"XAUUSD": None}, {},
                   train_end=train_end, purge_bars=0)
check(model2["mean_monthly_return"] == model["mean_monthly_return"],
      "切片前面多带 4000 根暴涨的更早历史：均值不变（只用窗内的月）")
after = bars.copy()
after.loc[pd.to_datetime(after["time"]) >= train_end, "close"] *= 3.0
model3 = strat.fit({"XAUUSD": after}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
check(model3 == model, "改 train_end 之后的 bar：模型逐项不变（只用 time < train_end 的 bar）")
flat_bars = bars.copy()
flat_bars["close"] = 1000.0
m_flat = strat.fit({"XAUUSD": flat_bars}, {"XAUUSD": None}, {}, train_end=train_end, purge_bars=0)
check(m_flat["direction"] == 0 and m_flat["reason"] == "ok" and m_flat["n_months"] == 24,
      "全平的价格：24 个完整月收益全为 0 → 均值 0 → 方向 0（空仓）", str(m_flat["mean_monthly_return"]))
short = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2020-06-01")]
m_short = strat.fit({"XAUUSD": short}, {"XAUUSD": None}, {}, train_end=pd.Timestamp("2020-06-01"), purge_bars=0)
check(m_short["direction"] == 0 and m_short["reason"].startswith("insufficient_months")
      and m_short["n_months"] == 16 and m_short["months_in_window"] == 17,
      "窗内只有 17 个月有 bar（数据从 2019-01 起）、首月又没有月初锚 → 16 个完整月（< 18）→ 该折空仓并记原因",
      f"{m_short['reason']}，窗内有 bar 的月 {m_short['months_in_window']} 个")
short2 = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2020-08-01")]
m_short2 = strat.fit({"XAUUSD": short2}, {"XAUUSD": None}, {}, train_end=pd.Timestamp("2020-08-01"), purge_bars=0)
check(m_short2["direction"] != 0 and m_short2["n_months"] == 18 and m_short2["reason"] == "ok",
      "再往后挪两个月（19 个月有 bar → 18 个完整月）→ 达到最少观测，按符号给方向", f"n={m_short2['n_months']} dir={m_short2['direction']}")
sig = HistMeanBaseline(model).generate_signals(bars, {}).to_numpy()
tt = pd.to_datetime(bars["time"]).to_numpy()
check((sig[tt < np.datetime64(train_end)] == 0).all() and (sig[tt >= np.datetime64(train_end)] == model["direction"]).all(),
      "generate_signals：测试窗首根之前为 0，从首根起恒为冻结方向")
check(inspect.signature(HistMeanBaseline.fit).parameters["train_end"].kind is inspect.Parameter.KEYWORD_ONLY
      and "lookback" not in inspect.signature(HistMeanBaseline.fit).parameters,
      "fit 仍要求 train_end（铁律 21）；没有可以放宽训练窗的回看参数")

print("\n=== D3-4 首折只有 23 个完整月（裁决五第 4 项、草案 §6） ===")
sb = Sandbox(tmp, "probeD3")
store = synthetic.make_synthetic_store(sb.child("store"))
view = load_dev_view(store, "XAUUSD", "H1")
tq = pd.to_datetime(view.bars["time"])
qs, _ = qualified_start(tq)
dev = view.bars[tq >= qs].reset_index(drop=True)
wins = plan_monthly_windows(pd.to_datetime(dev["time"]))
ns = []
for w in wins:
    fs = fit_slice(dev, w)
    m = strat.fit({"XAUUSD": fs}, {"XAUUSD": None}, {}, train_end=w["test_start"], purge_bars=0)
    ns.append((w["test_start"].strftime("%Y-%m"), m["n_months"], m["months_in_window"], m["direction"]))
print("   各折 (测试窗起点, 完整月数, 窗内月数, 方向):", ns)
check(ns[0][1] == 23 and ns[0][2] == 24 and all(n[1] == 24 for n in ns[1:]),
      "首折 23 个完整月（训练窗首月没有月初锚——开发视图从 2017-01 起），其后各折 24 个；都 ≥ 18")
# 首折首月为什么缺：开发视图首根就在 2017-01，没有 2016-12 的锚
print(f"   开发视图首根 {pd.to_datetime(dev['time']).iloc[0]}；训练切片首根 {pd.to_datetime(fit_slice(dev, wins[0])['time']).iloc[0]}"
      f"（t0−1 已是开发视图的第一根，没有更早的锚）")
sb.remove()

# ====================================================================== 2. 均值回归的有限窗定义
print("\n=== D3-5 有限窗定义：96/115 的可证明性（穷举核对） ===")
N, W = 20, 96


def sig_full(c):
    return library.bb_mr_finite_window(pd.Series(c), N, 2.0, W)


def sig_tail(c, t, L):
    """只用 closes[t−L+1 .. t] 算第 t 位：等价于把这 L 根当作全历史重算的末位。"""
    return int(sig_full(c[t - L + 1:t + 1])[-1])


rng = np.random.default_rng(11)
bad115 = bad114 = 0
for _ in range(40):
    c = 1500.0 * np.exp(np.cumsum(rng.normal(0.0, 0.004, 2600)))
    ref = sig_full(c)
    for t in range(1500, 2600, 7):
        if sig_tail(c, t, 115) != ref[t]:
            bad115 += 1
        if sig_tail(c, t, 114) != ref[t]:
            bad114 += 1
check(bad115 == 0, f"40 条随机路径 × 抽样位置：只用最近 115 根收盘价重算 = 全历史（{bad115} 处不同）")
print(f"   同一批位置上只用 114 根重算有 {bad114} 处不同（随机路径里恰好需要第 115 根的位置很少）")
# 构造反例：支撑印恰好落在 t−95（窗口里最早的一根），之后既不回均值也没有新的支撑印
t0 = 1500
c2 = 100.0 + np.cumsum(rng.normal(0.0, 0.05, 3000))
c2[t0 - 95] = c2[t0 - 96] - 1.5                                     # 相对 0.05 的噪声是 >10σ 的一根深跌（支撑印）
for i in range(t0 - 94, 3000):                                      # 之后每根 = 前 19 根均值 − 0.3：
    c2[i] = float(np.mean(c2[i - 19:i])) - 0.3                      # z 停在 (−2, 0)：既不出场也不再入场
ref2 = library.bb_mr_finite_window(pd.Series(c2), N, 2.0, W)
z2 = ((pd.Series(c2) - pd.Series(c2).rolling(N).mean()) / pd.Series(c2).rolling(N).std()).to_numpy()
check(ref2[t0 - 95] == 1 and ref2[t0 - 1] == 1 and ref2[t0] == 1 and ref2[t0 + 1] == 0
      and z2[t0 - 95] < -2 and not (z2[t0 - 94:t0 + 1] >= 0).any(),
      "构造：支撑印在 t−95，之后 z 一直停在 (−2, 0) → 信号从 t−95 维持到 t，t+1 归零",
      f"z[t−95]={z2[t0 - 95]:+.2f}，sig[t]={ref2[t0]} sig[t+1]={ref2[t0 + 1]}")
check(int(sig_full(c2[t0 - 114:t0 + 1])[-1]) == 1 and int(sig_full(c2[t0 - 113:t0 + 1])[-1]) == 0,
      "同一条路径：只用最近 115 根重算 sig[t] = 1（对）；只用 114 根重算 = 0（错——z[t−95] 需要第 t−114 根）"
      "→ 115 = 96 + 20 − 1 是紧的上界",
      f"{int(sig_full(c2[t0 - 114:t0 + 1])[-1])} / {int(sig_full(c2[t0 - 113:t0 + 1])[-1])}")

print("\n=== D3-6 超过 2000 根不回均值的合成路径：全历史与截窗逐位相同；G0 ===")
n = 6000
c = np.empty(n)
c[:400] = 1500.0
c[400:] = 1500.0 * 0.994 * np.exp(np.cumsum(np.linspace(0, 0.0008, n - 400)))
c = c + np.sin(np.arange(n) / 37.0) * 0.02
z = ((pd.Series(c) - pd.Series(c).rolling(N).mean()) / pd.Series(c).rolling(N).std()).to_numpy()
print(f"   z 在 [500, 6000) 上的范围：{np.nanmin(z[500:]):+.3f} … {np.nanmax(z[500:]):+.3f}；"
      f"退出印（z ≥ 0）{int(np.nansum(z[500:] >= 0))} 个；支撑印（z < −2）{int(np.nansum(z[500:] < -2))} 个")
full = sig_full(c)
strat_mr = RangeMeanRevert()
L = strat_mr.required_data.lookback_bars
bad = [t for t in range(1500, n, 3) if sig_tail(c, t, L) != full[t]]
check(not bad, f"声明回看 {L} 根：截窗重算与全历史在 {len(range(1500, n, 3))} 个抽样位置上逐位相同", str(bad[:5]))
bars_mr = pd.DataFrame({"time": pd.date_range("2015-01-01", periods=n, freq="h"), "open": c, "high": c * 1.0005,
                        "low": c * 0.9995, "close": c})
trunc = check_no_lookahead(strat_mr, bars_mr, params={}, probe_points=60)
wi = check_window_invariance(strat_mr, bars_mr, params={}, probes=100, seed=7)
check(trunc == [] and wi == [], "G0 的两道：截断检查 60 个探针、窗口不变性 100 个探针（种子 7）都干净", f"{trunc} {wi}")
print(f"   全历史信号：非零位置 {int((full != 0).sum())} 个；[4000, 6000) 上非零 {int((full[4000:] != 0).sum())} 个"
      f"（有限窗把'一直持有'截成了最长 96 根）")

print("\n=== D3-7 重新入场语义（构造印序列） ===")


def prints(length, sup_l=(), ex_l=(), sup_s=(), ex_s=()):
    z = np.zeros
    a, b, c_, d = z(length, bool), z(length, bool), z(length, bool), z(length, bool)
    a[list(sup_l)] = True
    b[list(ex_l)] = True
    c_[list(sup_s)] = True
    d[list(ex_s)] = True
    return a, b, c_, d


tg = library.window_target(*prints(200, sup_l=[10], ex_l=[30]), 96)
check(tg[9] == 0 and tg[10] == 1 and tg[29] == 1 and tg[30] == 0 and (tg[30:] == 0).all(),
      "支撑印（10）后持有，退出印（30）归零；没有新的支撑印就不再入场")
tg2 = library.window_target(*prints(300, sup_l=[10, 100, 150]), 96)
check(tg2[10] == 1 and tg2[105] == 1 and tg2[245] == 1 and tg2[246] == 0 and (tg2[246:] == 0).all(),
      "没有退出印时每一根新的支撑印重新锚定：最后一根支撑印（150）之后维持 95 根，到 246 归零")
tg3 = library.window_target(*prints(200, sup_l=[10, 60], ex_l=[30]), 96)
check(tg3[10] == 1 and tg3[30] == 0 and tg3[59] == 0 and tg3[60] == 1 and tg3[155] == 1 and tg3[156] == 0,
      "退出印之后出现新的支撑印（60）→ 重新入场，维持到 155")
tg4 = library.window_target(*prints(50, sup_l=[10], ex_l=[10]), 96)
check(tg4[10] == 0, "同一根上支撑印与退出印同在（真实 z 不可能同时 < −2 且 ≥ 0）：退出印在后，目标 0（确定）", str(tg4[10]))
tg5 = library.window_target(*prints(200, sup_l=[10], ex_l=[20], sup_s=[12], ex_s=[25]), 96)
check(set(np.unique(tg2)) <= {-1, 0, 1} and set(np.unique(tg5)) <= {-1, 0, 1}, "目标只在 {−1, 0, +1}；多空支撑印交错也不冲突")

print("\n=== D3-8 与探索期状态机（带 96 根时间止损）的差别（只作说明） ===")
old = library.bb_mr_signal(pd.Series(c), N, 2.0, 96)
diff = int((old != full).sum())
print(f"   同一条路径上，旧状态机（入场后计时 96 根、不复位）与有限窗定义不同的位置：{diff} / {n}（{diff / n:.1%}）；"
      f"旧状态机不带时间止损时不同的位置：{int((library.bb_mr_signal(pd.Series(c), N, 2.0, None) != full).sum())}")
finding("读码+运行", "有限窗定义与裁决（三）G 写的'H1 20 根均值、偏离 2σ 入、回均值出'在'没有新支撑印、也不回均值'的情形下不同："
                    "旧状态机会一直持有到回均值（或时间止损），有限窗定义最多维持到最后一根支撑印之后 95 根。"
                    "裁决（五）第 9 项允许'等价的有限窗定义'；这是预注册层面的策略差异，已写进草案 §4 与 §9-3")

print(f"\nSUMMARY: fail={fail}")
