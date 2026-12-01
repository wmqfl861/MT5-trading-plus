# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_cost.py
# 原名：probe_cost3.py；来源：探针 C3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 C3：成本（薄桶剔除是否在装配前、三条压力路径是否同源、spread-only 断言、
水位与模型互核的边界）。只用合成行情与合成点差模型；正式台账不涉及。

用法（在被评审的工作树根目录）：python -B probe_cost3.py <评审临时目录>
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
from mt5quant.costs import CommissionModel, Costs  # noqa: E402
from mt5quant.costs.slippage import SlippageModel  # noqa: E402
from mt5quant.costs.spread import SpreadModel, SpreadStat  # noqa: E402
from mt5quant.research.iterate import data, round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec, scaled  # noqa: E402
from mt5quant.research.iterate.ledger import canonical_json  # noqa: E402
from mt5quant.research.iterate.spread_input import SpreadInputError, load_spread_model  # noqa: E402
from mt5quant.research.iterate.walkforward import plan_monthly_windows  # noqa: E402
from mt5quant.strategies.base import ExitRules  # noqa: E402
from mt5data.sessions import SessionPolicy  # noqa: E402

fail = 0
SYM = "XAUUSD"
LOTS, CS, CAP = 0.01, 100.0, 10_000.0


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


def caught(fn):
    try:
        return "ok", fn()
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)[:150]


def ny_hour(ts):
    ts = pd.Timestamp(ts)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts
    return int(ts.tz_convert("America/New_York").hour)


def model(p90_by_hour, days=210):
    per = {h: SpreadStat(median=v * 0.8, p90=v, p99=v * 1.4, n=days * 50, n_days=days) for h, v in p90_by_hour.items()}
    return SpreadModel({SYM: per}, {SYM: 4e-5}, mode="relative", sampling="bar_open_m1")


def make_bars(times, close):
    open_ = np.concatenate(([close[0]], close[:-1]))
    return pd.DataFrame({"time": times, "open": open_, "high": np.maximum(open_, close) + 2.0,
                         "low": np.minimum(open_, close) - 2.0, "close": close})


P90 = {h: (h + 1) * 1e-5 for h in range(24) if h != 17}      # 17 点缺桶；各小时 p90 互不相同
mdl = model(P90)
mdl._per_symbol[SYM][3] = SpreadStat(median=8e-7, p90=1e-6, p99=1.4e-6, n=250, n_days=5)   # 纽约 3 点：薄桶
VALID_MAX = max(P90.values())                              # = 24e-5（23 点）
costs = build_costs(mdl, SYM)
spec = make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=LOTS, initial_capital=CAP,
                 session_policy=entry_policy(SessionPolicy(), SYM, costs.spread))


def run(values, bars, cv):
    return __import__("mt5quant.research.iterate.evaluator", fromlist=["run"]).run(
        spec, bars, cv, {}, strategy=__import__("mt5quant.research.iterate.evaluator",
                                                 fromlist=["fixed_signals"]).fixed_signals(values, ExitRules()))


print("B2 第三轮评审 — 探针 C3（成本）")

print("\n=== C3-1 薄桶剔除在装配之前：装配进去的就是有效模型 ===")
k3, _ = caught(lambda: costs.spread.stat(3, symbol=SYM))
k17, _ = caught(lambda: costs.spread.stat(17, symbol=SYM))
check(k3 == "ValueError" and k17 == "ValueError" and costs.spread is not mdl,
      "build_costs 装配的 costs.spread 里没有 3 点（薄桶）也没有 17 点（缺桶）；它不是原模型对象", f"{k3} / {k17}")
check(sorted(costs.spread.missing_hours(SYM, min_days_per_hour=0)) == [3, 17],
      "对引擎（不带 min_days_per_hour）而言，3 点与 17 点都是缺桶", str(sorted(costs.spread.missing_hours(SYM))))
check(costs.slippage_model.spread is costs.spread,
      "滑点模型也拿的是有效模型（滑点敏感性不会按薄桶 p90 算）")
pol = spec.session_policy
check({3, 17} <= set(pol.forbidden_hours_ny.get(SYM, [])),
      "entry_policy(…, costs.spread)：3 点与 17 点并入禁入", str(sorted(pol.forbidden_hours_ny.get(SYM, []))))
raw_costs = build_costs(mdl, SYM, min_days_per_hour=0)
k_raw3, _ = caught(lambda: raw_costs.spread.stat(3, symbol=SYM))
check(k_raw3 == "ok",
      "对照：min_days_per_hour=0（旧语义）时薄桶留在模型里——所以'先去薄桶再装配'这一步不是多余的")
thin_only = SpreadModel({SYM: {3: SpreadStat(median=8e-7, p90=1e-6, p99=1.4e-6, n=250, n_days=5)}}, {SYM: 1e-6},
                        mode="relative", sampling="bar_open_m1")
k_all, _ = caught(lambda: build_costs(thin_only, SYM))
check(k_all == "SpreadInputError", "模型只有薄桶（去完一个有效小时都不剩）→ 拒绝装配成本（不退回全表）", f"{k_all}")

print("\n=== C3-2 成交路径：薄桶小时出场取有效小时最大 p90；薄桶小时不开仓 ===")
times = pd.date_range("2023-06-05 05:00", periods=6, freq="h")      # 纽约 1..6 点；信号在下一根开盘执行
bars = make_bars(times, np.full(6, 2000.0))
sig_exit3 = np.array([-1, 0, 0, 0, 0, 0])                          # bar 0 出信号 → bar 1（纽约 2 点）入、bar 2（3 点）出：Ask 腿在薄桶小时
t6 = run(sig_exit3, bars, costs).trades.iloc[0]
check(ny_hour(times[1]) == 2 and ny_hour(times[2]) == 3 and pd.Timestamp(t6["entry_time"]) == times[1]
      and pd.Timestamp(t6["exit_time"]) == times[2],
      "（这笔空头确实在纽约 2 点入、3 点出）", f"{t6['entry_time']} → {t6['exit_time']}")
check(abs(t6["spread_cost"] - VALID_MAX * 2000.0 * LOTS * CS) < 1e-9,
      "空头在薄桶的 3 点出场（引擎 A 成交路径，不带 min_days_per_hour）：Ask 腿取有效小时的最大 p90，不是薄桶自己的 1e-6",
      f"{t6['spread_cost']:.6f} vs {VALID_MAX * 2000.0 * LOTS * CS:.6f}（薄桶自己的应是 {1e-6 * 2000.0 * LOTS * CS:.6f}）")
t_raw = run(sig_exit3, bars, raw_costs).trades.iloc[0]
check(abs(t_raw["spread_cost"] - 1e-6 * 2000.0 * LOTS * CS) < 1e-12,
      "对照：不去薄桶（min_days_per_hour=0）时同一笔按薄桶自己的 p90 平仓——就是裁决五'平仓成本'点名的情形",
      f"{t_raw['spread_cost']:.6f}")
check(len(run(np.array([0, 1, 0, 0, 0, 0]), bars, costs).trades) == 0,
      "要求在薄桶小时（3 点，bar 2 开盘）入场 → 不开仓")
r_ctl = run(np.array([0, 0, 1, 0, 0, 0]), bars, costs).trades
check(len(r_ctl) == 1 and ny_hour(r_ctl.iloc[0]["entry_time"]) == 4, "对照：4 点（有效小时）可以开仓", f"{len(r_ctl)}")

print("\n=== C3-3 三条压力路径同源：×1.5 / ×2 / 滑点敏感性都从同一份有效模型装配 ===")
base_sc = float(t6["spread_cost"])
r15 = run(sig_exit3, bars, scaled(costs, 1.5)).trades.iloc[0]
r20 = run(sig_exit3, bars, scaled(costs, 2.0)).trades.iloc[0]
slip_costs = build_costs(mdl, SYM, slippage_fraction=0.1)
k3s, _ = caught(lambda: slip_costs.spread.stat(3, symbol=SYM))
rsl = run(sig_exit3, bars, slip_costs).trades.iloc[0]
check(abs(r15["spread_cost"] - 1.5 * base_sc) < 1e-9 and abs(r20["spread_cost"] - 2.0 * base_sc) < 1e-9
      and (r15["commission"] == 0 and r15["swap"] == 0 and r15["slippage_cost"] == 0),
      "×1.5 / ×2（ScaledCosts 包的是有效模型装配的 costs）：薄桶小时出场的点差 = 有效最大 p90 × 系数；其余三项 0",
      f"{r15['spread_cost']:.6f} / {r20['spread_cost']:.6f}")
exp_slip = 0.1 * (P90[2] * 2000.0 + VALID_MAX * 2000.0) * LOTS * CS
check(k3s == "ValueError" and abs(rsl["spread_cost"] - base_sc) < 1e-9 and abs(rsl["slippage_cost"] - exp_slip) < 1e-9,
      "滑点敏感性 build_costs(model, slippage_fraction=0.1)：同样先去薄桶；3 点出场那一侧的滑点也按有效最大 p90 计",
      f"spread {rsl['spread_cost']:.6f}，slippage {rsl['slippage_cost']:.6f} vs {exp_slip:.6f}")

sb = Sandbox(tmp, "probeC3")
store = synthetic.make_synthetic_store(sb.child("store"))
view = data.load_dev_view(store, "XAUUSD", "H1")
tq = pd.to_datetime(view.bars["time"])
qs, _ = data.qualified_start(tq)
dev = view.bars[tq >= qs].reset_index(drop=True)
raw_model, info = load_spread_model(os.path.join(store, "costs", "spread_model.json"), SYM, bound=data.HOLDOUT_START)
costs_p = build_costs(raw_model, SYM)
spec_p = make_spec(None, symbol=SYM, timeframe="H1", contract_size=100.0, volume_lots=0.01, initial_capital=10_000.0,
                   session_policy=entry_policy(SessionPolicy(), SYM, costs_p.spread))
check(info["thin_hours_ny"] == [3] and info["missing_hours_ny"] == [3, 17] and info["covered_hours"] == [h for h in range(24) if h not in (3, 17)],
      "合成彩排库的点差输入：薄桶 [3]、缺桶 [3, 17]（装载时如实列出）", f"{info['thin_hours_ny']} / {info['missing_hours_ny']}")
check("spread_input_sha256" in info and "spread_file_sha256" in info and info["spread_input_sha256"] != info["spread_model_sha256"]
      and info["watermark_check"] == {"hour_samples_total": sum(v["n"] for v in synthetic.synth_spread_payload()[0]["per_symbol"][SYM].values()),
                                      "max_hour_n_days": 210, "watermark_span_days": info["watermark_check"]["watermark_span_days"]},
      "info 里同时有'模型 + 水位'的输入指纹、整份文件的 sha256 与互核结果（样本数之和、最大覆盖天数、水位跨度）",
      str(info["watermark_check"]))
wins = plan_monthly_windows(pd.to_datetime(dev["time"]))
tot = {"base": 0.0, "x1.5": 0.0, "x2": 0.0, "slippage": 0.0}
n3 = 0
ok3 = True
moved = {"x1.5": [0, 0], "x2": [0, 0]}            # [出场时刻变了的多头笔数, 空头笔数]
same_ratio_ok = {"x1.5": True, "x2": True}
for sid in ("no_route", "trend_only"):
    slot = proto.SLOT_BY_ID[sid]
    fold = proto._fold(dev, wins[-1], slot, slot.make(), spec_p, costs_p, raw_model, SYM)
    v = fold["variants"]
    bt = fold["trades"].reset_index(drop=True)
    tot["base"] += float(bt["spread_cost"].sum()) if len(bt) else 0.0
    for name, f in (("x1.5", 1.5), ("x2", 2.0)):
        vt = v[name]["trades"].reset_index(drop=True)
        tot[name] += float(vt["spread_cost"].sum()) if len(vt) else 0.0
        m = bt.merge(vt, on=["entry_time", "side"], suffixes=("_b", "_v"))
        if len(m):
            same = (m["exit_time_b"] == m["exit_time_v"]).to_numpy()
            moved[name][0] += int((~same & (m["side"] == "long")).sum())
            moved[name][1] += int((~same & (m["side"] == "short")).sum())
            ratio = m["spread_cost_v"].to_numpy()[same] / m["spread_cost_b"].to_numpy()[same]
            same_ratio_ok[name] &= bool(np.all(np.abs(ratio - f) / f < 1e-3))
    st = v["slippage"]["trades"]
    tot["slippage"] += float(st["slippage_cost"].sum()) if len(st) else 0.0
    for _, t_ in bt.iterrows():
        if t_["side"] == "short" and ny_hour(pd.Timestamp(t_["exit_time"])) == 3:       # 空头在薄桶小时出场
            n3 += 1
            ok3 &= abs(t_["spread_cost"] / (t_["exit_price"] - t_["spread_cost"]) - 6.0e-5) < 1e-12   # 点差 ÷ 出场腿的 bid 基准价
    check(all(float(v[k]["trades"][c].sum()) == 0 for k in ("x1.5", "x2", "slippage") for c in ("commission", "swap")),
          f"（{sid}）三个成本变体里佣金、隔夜费都是 0")
check(same_ratio_ok["x1.5"] and same_ratio_ok["x2"],
      "生产路径 _fold（两个名额各一折）：入场相同的成交里，出场没变的那些，压力档点差 ÷ 基础点差 = 1.5 / 2.0（逐笔，相对误差 < 1e-3）")
print(f"   出场时刻随点差变化的成交（多/空）：×1.5 {moved['x1.5']}，×2 {moved['x2']}——止损/止盈位锚在含点差的成交价上、"
      f"空头的止损打在 Ask 腿上，点差变宽出场会更早；这是引擎 A 的既有语义（正式 G3 同一套），所以逐笔比例是 1.5×(1+O(p90))、"
      f"合计不是精确的 1.5 / 2.0 倍")
check(abs(tot["x1.5"] / tot["base"] - 1.5) < 0.03 and abs(tot["x2"] / tot["base"] - 2.0) < 0.05 and tot["base"] > 0,
      "点差合计：×1.5 ≈ 1.5 × 基础、×2 ≈ 2 × 基础（差额只来自出场变化的成交）",
      f"base {tot['base']:.4f} / {tot['x1.5']:.4f}（{tot['x1.5'] / tot['base']:.4f}）/ {tot['x2']:.4f}（{tot['x2'] / tot['base']:.4f}）")
check(tot["slippage"] > 0, "滑点变体的滑点合计 > 0（按 0.1 × p90 每侧）", f"{tot['slippage']:.4f}")
if n3:
    check(ok3, f"这一折里空头在薄桶小时（纽约 3 点）出场的成交 {n3} 笔：点差 ÷ 出场腿的 bid 基准价 = 有效小时的最大 p90（6e-5），"
               f"不是薄桶自己的 4e-5")
else:
    print("   （这一折没有空头在纽约 3 点出场的成交；引擎路径由上面 5 根 bar 的构造覆盖）")
sb.remove()

print("\n=== C3-4 spread-only 断言：能不能抓到非零分项 ===")
slot = proto.SLOT_BY_ID["trend_only"]
Z = {"commission_total": 0.0, "swap_total": 0.0, "slippage_total": 0.0}
for bad in ({"commission_total": 0.5}, {"swap_total": -0.25}, {"slippage_total": 1e-12}):
    k, _ = caught(lambda bad=bad: runner._assert_zero_components(slot, {"oos": {**Z, **bad}}))
    check(k == "ProtocolError", f"成交记录加总的 {list(bad)[0]} = {list(bad.values())[0]} → ProtocolError", k)
k, _ = caught(lambda: runner._assert_zero_components(slot, {"oos": dict(Z)}))
check(k == "ok", "三项全 0 → 通过", k)
k, _ = caught(lambda: runner._assert_zero_components(slot, {"oos": {}}))
if k == "ok":
    finding("边界 C3-4", "断言用 m.get(k, 0.0)：oos 里根本没有这三个键时也通过（键缺失按 0 计）。performance() 在没有成交时"
                        "显式写 0.0，有成交时从成交记录加总——现在的生产路径不会缺键；但断言本身发现不了'键没被算出来'")
sb = Sandbox(tmp, "probeC3b")
store = synthetic.make_synthetic_store(sb.child("store"))
view = data.load_dev_view(store, "XAUUSD", "H1")
tq = pd.to_datetime(view.bars["time"])
qs, _ = data.qualified_start(tq)
dev = view.bars[tq >= qs].reset_index(drop=True)
raw_model, info = load_spread_model(os.path.join(store, "costs", "spread_model.json"), SYM, bound=data.HOLDOUT_START)
good = build_costs(raw_model, SYM)
bad_costs = Costs(spread=good.spread, slippage_model=good.slippage_model,
                  commission=CommissionModel(default_per_lot=1.0), swap=good.swap)
spec_b = make_spec(None, symbol=SYM, timeframe="H1", contract_size=100.0, volume_lots=0.01, initial_capital=10_000.0,
                   session_policy=entry_policy(SessionPolicy(), SYM, good.spread))
nr = proto.SLOT_BY_ID["no_route"]
out_bad = proto.evaluate_slot(nr, dev, spec_b, bad_costs, raw_model, SYM, probes=100)
k, _ = caught(lambda: runner._assert_zero_components(nr, out_bad))
check(k == "ProtocolError" and out_bad["oos"]["commission_total"] > 0,
      "端到端（无路由对照，G0 + 9 折）：装配里偷偷加了 1.0/手佣金 → oos.commission_total > 0 → 断言抓到（ProtocolError）",
      f"commission_total={out_bad['oos']['commission_total']:.4f}，{k}")
out_good = proto.evaluate_slot(nr, dev, spec_b, good, raw_model, SYM, probes=100)
k, _ = caught(lambda: runner._assert_zero_components(nr, out_good))
check(k == "ok" and out_good["oos"]["commission_total"] == 0.0 and out_good["oos"]["swap_total"] == 0.0
      and out_good["oos"]["slippage_total"] == 0.0 and out_good["oos"]["spread_total"] > 0,
      "对照：正常装配下无路由对照的四项成本合计 = (0, 0, 0, >0)，断言通过",
      f"spread_total={out_good['oos']['spread_total']:.4f}")
# 买入持有一个名额：成本分项是 0——不是因为只算点差，而是测试窗里没有"入场"的成交
bh = proto.SLOT_BY_ID["buy_hold"]
out_bh = proto.evaluate_slot(bh, dev, spec_b, bad_costs, raw_model, SYM, probes=100)
out_bh_good = proto.evaluate_slot(bh, dev, spec_b, good, raw_model, SYM, probes=100)
folds_bh = [(f["trades"], f["spread_cost"]) for f in out_bh["folds"]]
base_b2 = float(out_bh["oos_series"]["ret"].sum())
d15 = out_bh["pressure"]["x1.5"]["total_return_b2"] - base_b2
d20 = out_bh["pressure"]["x2"]["total_return_b2"] - base_b2
k_bh, _ = caught(lambda: runner._assert_zero_components(bh, out_bh))
check(out_bh["oos"]["commission_total"] == 0.0 and sum(n for n, _ in folds_bh) == 0 and k_bh == "ok"
      and abs(d15 + 0.045 / 10_000.0) < 1e-12 and abs(d20 + 0.09 / 10_000.0) < 1e-12,
      "买入持有：装配里有 1.0/手佣金时，oos 分项仍是 0、各折成交 0 笔、断言放行；但收益序列里确实扣了佣金"
      "（×1.5 比基础少 0.005/折、×2 少 0.01/折——佣金记在折末那根平仓上，落在测试窗内）",
      f"各折成交 {[n for n, _ in folds_bh]}；断言 {k_bh}；Δ×1.5={d15:+.3e}，Δ×2={d20:+.3e}")
g15 = out_bh_good["pressure"]["x1.5"]["total_return_b2"] - float(out_bh_good["oos_series"]["ret"].sum())
g20 = out_bh_good["pressure"]["x2"]["total_return_b2"] - float(out_bh_good["oos_series"]["ret"].sum())
check(abs(g15) < 1e-12 and abs(g20) < 1e-12 and sum(s for _, s in [(f["trades"], f["spread_cost"]) for f in out_bh_good["folds"]]) == 0,
      "正常装配（只算点差）下：买入持有的 ×1.5 / ×2 与基础的 B2 口径合计收益相同（测试窗内没有任何成本事件——入场点差在预热段付掉了）",
      f"Δ×1.5={g15:+.2e}，Δ×2={g20:+.2e}")
finding("问题 C3-4", "买入持有（第 6 槽）每折在预热段（测试窗前 200 根里）入场、持有到折末；_fold 的 win_trades 按'入场时间 ≥ "
                    "测试窗起点'过滤，这笔成交被整笔滤掉 → 该名额在输出里成交 0 笔、四项成本合计全 0、压力档与基础逐位相同。"
                    "(a) spread-only 断言对这个名额是空转：上面的运行里收益序列扣了佣金，断言仍放行；"
                    "(b) 入场点差落在测试窗之外，没进 OOS 收益（量级：每折一次点差 ≈ 1e-5 个初始资金，可忽略，"
                    "但'买入持有否决'的对照口径与其它名额不同）；(c) '×1.5 每笔净期望 > 0' 对它没有笔数可算。"
                    "更一般地：凡是跨过测试窗起点的持仓（信号名额也可能有），它在窗内结算的佣金/隔夜费/空头出场点差进了收益序列、"
                    "却不进分项——断言只看'窗内入场的成交'，不是不漏的。建议断言直接对着装配出的 costs 对象"
                    "（commission_per_lot、swap 规则、slippage 的 fraction/fixed 都为 0）或对着逐 bar 成本列，并在报告里注明买入持有 0 笔的原因")
sb.remove()

print("\n=== C3-5 水位与模型的互核：能抓什么、抓不了什么 ===")
sb = Sandbox(tmp, "probeC3c")
store = synthetic.make_synthetic_store(sb.child("store"))
cdir = os.path.join(store, "costs")
path = os.path.join(cdir, "spread_model.json")
doc = json.load(open(path, encoding="utf-8"))
bound = data.HOLDOUT_START


def variant(name, mutate, fix_model_sha=False):
    d = json.loads(json.dumps(doc))
    mutate(d)
    if fix_model_sha:
        d["model_sha256"] = hashlib.sha256(canonical_json(d["model"]).encode("utf-8")).hexdigest()
    p = os.path.join(cdir, name + ".json")
    json.dump(d, open(p, "w", encoding="utf-8"))
    k, res = caught(lambda: load_spread_model(p, SYM, bound=bound))
    return k, (res[1] if k == "ok" else None)


def ms(s):
    return int(pd.Timestamp(s).value // 1_000_000)


_, info = load_spread_model(path, SYM, bound=bound)
check(info["tick_last_utc"] < "2023-10-24" and info["watermark_check"]["max_hour_n_days"] == 210,
      "合成缓存（210 天覆盖、水位早于 2023-10-24）通过", f"last={info['tick_last_utc']}，{info['watermark_check']}")
k, _ = variant("late", lambda d: d["watermarks"][SYM].__setitem__("last_msc", ms("2026-10-28T16:17:46Z")))
check(k == "SpreadInputError", "水位到 2026 → 拒绝（越界，R3）", k)
k, _ = variant("late2", lambda d: d["watermarks"][SYM].__setitem__("last_msc", ms("2023-10-24T00:00:00Z")))
check(k == "SpreadInputError", "水位正好等于上界 → 拒绝（严格小于）", k)
k, _ = variant("short", lambda d: d["watermarks"][SYM].__setitem__("last_msc", ms("2023-05-01T00:00Z")))
check(k == "SpreadInputError", "只把 last_msc 改早、跨度容不下 210 天 → 拒绝（互核抓到）", k)
k, _ = variant("few", lambda d: d["watermarks"][SYM].__setitem__("rows", 1000))
check(k == "SpreadInputError", "tick 行数小于各小时样本数之和 → 拒绝（互核抓到）", k)
k, _ = variant("nomodelsha", lambda d: d["model"]["per_symbol"][SYM]["12"].__setitem__("p90", 1e-7))
check(k == "SpreadInputError", "只改模型、不重算 model_sha256 → 拒绝（封装哈希）", k)
k, info2 = variant("both", lambda d: (d["watermarks"][SYM].__setitem__("first_msc", ms("2023-01-01T00:00Z")),
                                       d["watermarks"][SYM].__setitem__("last_msc", ms("2023-10-20T21:59:59Z"))))
check(k == "ok" and info2["spread_input_sha256"] != info["spread_input_sha256"] and info2["spread_file_sha256"] != info["spread_file_sha256"],
      "把 first_msc 一起改、跨度仍容得下覆盖天数：装载通过（互核看不出）——但输入指纹与文件指纹都变了", k)
k, info3 = variant("low", lambda d: d["model"]["per_symbol"][SYM]["12"].__setitem__("p90", 1e-7), fix_model_sha=True)
check(k == "ok" and info3["spread_input_sha256"] not in (info["spread_input_sha256"], info2["spread_input_sha256"])
      and info3["spread_model_sha256"] != info["spread_model_sha256"],
      "把 12 点的 p90 调到 1e-7 并重算 model_sha256：装载通过；模型指纹、输入指纹、文件指纹都是新值", k)
k, _ = variant("notick", lambda d: (d["watermarks"][SYM].__setitem__("last_msc", ms("2015-06-01T00:00Z")),
                                     d["watermarks"][SYM].__setitem__("first_msc", ms("2014-01-01T00:00Z"))))
check(k == "ok", "把整段 tick 窗挪到 2014–2015（远早于开发段、跨度够）：装载通过——装载器只约束'不晚于上界'与'内部自洽'", k)
finding("边界 C3-5", "互核只能抓'水位与模型对不上'：把水位与模型（连同 model_sha256）一起自洽地改写，装载器无从分辨——"
                    "这是自报字段的固有局限，实现在文档里写明了。装载器能留下的是三样指纹：模型指纹、'模型 + 水位'的输入指纹"
                    "（进成本版本串与试次身份）、整份文件的 sha256（进 info）。来源是否真实，只能由主会话/A1 拿独立保存的哈希"
                    "或重新导出的 tick 对照（草案 §10 已列）；代码层到此为止")
sb.remove()

print(f"\nSUMMARY: fail={fail}")
