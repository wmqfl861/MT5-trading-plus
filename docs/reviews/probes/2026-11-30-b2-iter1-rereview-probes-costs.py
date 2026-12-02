"""B2 迭代线复审——探针 C：评估器改调引擎 A 之后的成本口径（只用合成行情与合成点差模型）。

用法（在被评审的工作树根目录）：python -B probe_costs.py
核对：三个零分项与非零点差（逐笔、逐 bar、指标里可见什么）；Ask 腿按成交纽约小时计完整 p90（多头入场腿、
空头出场腿）；与直接调用 engine_a.run_backtest 逐位相同；×1.5 / ×2 只放大点差；滑点敏感性；
缺桶小时禁开仓、缺桶小时的出场取最大 p90；"薄桶"（有统计但覆盖不足 20 天）小时怎么走；止盈门槛；
冻结月窗的折数；一次引擎运行的耗时。
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))

from mt5quant.backtest import engine_a  # noqa: E402
from mt5quant.costs.spread import SpreadModel, SpreadStat  # noqa: E402
from mt5quant.research.iterate import evaluator, stats, synthetic  # noqa: E402
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec, scaled  # noqa: E402
from mt5quant.research.iterate.spread_input import hour_table  # noqa: E402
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


def model(p90_by_hour, days=210):
    per = {h: SpreadStat(median=v * 0.8, p90=v, p99=v * 1.4, n=days * 50, n_days=days)
           for h, v in p90_by_hour.items()}
    return SpreadModel({SYM: per}, {SYM: 4e-5}, mode="relative", sampling="bar_open_m1")


def ny_hour(ts):
    return int(pd.Timestamp(ts).tz_localize("UTC").tz_convert("America/New_York").hour)


def make_bars(times, close):
    open_ = np.concatenate(([close[0]], close[:-1]))
    return pd.DataFrame({"time": times, "open": open_, "high": np.maximum(open_, close) + 2.0,
                         "low": np.minimum(open_, close) - 2.0, "close": close})


def run(values, bars, cv, sp, exit_rules=None):
    return evaluator.run(sp, bars, cv, strategy=evaluator.fixed_signals(values, exit_rules or ExitRules()))


P90 = {h: (h + 1) * 1e-5 for h in range(24) if h != 17}          # 17 点缺桶；各小时 p90 互不相同
mdl = model(P90)
costs = build_costs(mdl, SYM)
policy = entry_policy(SessionPolicy(), SYM, mdl)
spec = make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=LOTS,
                 initial_capital=CAP, session_policy=policy)
print("B2 复审 — 探针 C（成本口径）")

# ---------------------------------------------------------------- C1
print("\n=== C1 多头：点差全在入场腿（按入场 bar 的纽约小时）；空头：全在出场腿；三个零分项 ===")
times = pd.date_range("2023-06-05 13:00", periods=60, freq="h")   # 纽约 9 点起（夏令时）
close = 2000.0 + np.arange(60) * 0.5
bars = make_bars(times, close)
open_ = bars["open"].to_numpy()
values = np.zeros(60, dtype="int64")
j_l, k_l = 2, 12                                                # 多头：bar 2 开盘入（纽约 11 点），bar 12 开盘出（纽约 21 点）
values[j_l - 1:k_l - 1] = 1
j_s, k_s = 30, 44                                               # 空头：bar 30 开盘入（纽约 15 点），bar 44 开盘出（次日纽约 5 点）
values[j_s - 1:k_s - 1] = -1
res = run(values, bars, costs, spec)
tr = res.trades
check(len(tr) == 2 and tr["side"].tolist() == ["long", "short"], "两笔：一多一空", str(tr["side"].tolist()))
long_row, short_row = tr.iloc[0], tr.iloc[1]
h_in_l, h_out_l, h_in_s, h_out_s = (ny_hour(times[j_l]), ny_hour(times[k_l]), ny_hour(times[j_s]),
                                    ny_hour(times[k_s]))
exp_entry_l = open_[j_l] + P90[h_in_l] * open_[j_l]
exp_sc_l = P90[h_in_l] * open_[j_l] * LOTS * CS
check(abs(long_row["entry_price"] - exp_entry_l) < 1e-9 and abs(long_row["exit_price"] - open_[k_l]) < 1e-9
      and abs(long_row["spread_cost"] - exp_sc_l) < 1e-9,
      f"多头（纽约 {h_in_l} 点入、{h_out_l} 点出）：入场 = 开盘 + p90(入场小时)×开盘，出场 = 开盘，"
      "点差成本 = p90(入场小时)×开盘×手数×合约",
      f"entry {long_row['entry_price']:.6f} vs {exp_entry_l:.6f}；spread_cost {long_row['spread_cost']:.8f} vs {exp_sc_l:.8f}")
exp_exit_s = open_[k_s] + P90[h_out_s] * open_[k_s]
exp_sc_s = P90[h_out_s] * open_[k_s] * LOTS * CS
check(abs(short_row["entry_price"] - open_[j_s]) < 1e-9 and abs(short_row["exit_price"] - exp_exit_s) < 1e-9
      and abs(short_row["spread_cost"] - exp_sc_s) < 1e-9,
      f"空头（纽约 {h_in_s} 点入、{h_out_s} 点出）：入场 = 开盘，出场 = 开盘 + p90(出场小时)×开盘，点差记在出场腿",
      f"exit {short_row['exit_price']:.6f} vs {exp_exit_s:.6f}；spread_cost {short_row['spread_cost']:.8f} vs {exp_sc_s:.8f}")
check((tr["commission"] == 0).all() and (tr["swap"] == 0).all() and (tr["slippage_cost"] == 0).all()
      and (tr["spread_cost"] > 0).all(),
      "逐笔：commission = 0、swap = 0、slippage_cost = 0、spread_cost > 0",
      f"commission {tr['commission'].tolist()}，swap {tr['swap'].tolist()}，slippage {tr['slippage_cost'].tolist()}")
check(abs(long_row["net"] - (open_[k_l] - exp_entry_l) * LOTS * CS) < 1e-9
      and abs(short_row["net"] - (open_[j_s] - exp_exit_s) * LOTS * CS) < 1e-9,
      "net = gross − commission + swap：只有点差进盈亏（两笔手算一致）")
check(short_row["swap"] == 0.0, "跨过纽约 17 点计费时刻的持仓（15 点 → 次日 5 点）：隔夜费 = 0")
frame = evaluator.bar_frame(res)
check(abs(frame["spread_cost"].sum() - tr["spread_cost"].sum() / CAP) < 1e-15
      and frame["spread_cost"].iloc[j_l] > 0 and frame["spread_cost"].iloc[k_s] > 0
      and frame["spread_cost"].sum() == frame["spread_cost"].iloc[j_l] + frame["spread_cost"].iloc[k_s],
      "逐 bar 表：点差成本只记在 Ask 腿成交的那根 bar（多头入场 bar、空头出场 bar）")
direct = engine_a.run_backtest(evaluator.fixed_signals(values, ExitRules()), bars, costs, symbol=SYM, params={},
                               contract_size=CS, volume_lots=LOTS, initial_capital=CAP, timeframe="H1",
                               session_policy=policy)
check(direct.trades.equals(tr.reset_index(drop=True))
      and np.array_equal(direct.equity.to_numpy(), res.equity.to_numpy()),
      "经 evaluator.run（BacktestSpec → run_engine）与直接调用 engine_a.run_backtest：成交与权益逐位相同")

# ---------------------------------------------------------------- C2
print("\n=== C2 ×1.5 / ×2 只放大点差；每侧 0.1×p90 的滑点只作敏感性 ===")
base_sc = float(tr["spread_cost"].sum())
for factor in (1.5, 2.0):
    r2 = run(values, bars, scaled(costs, factor), spec)
    ok = (abs(r2.trades["spread_cost"].sum() - factor * base_sc) < 1e-9 and (r2.trades["commission"] == 0).all()
          and (r2.trades["swap"] == 0).all() and (r2.trades["slippage_cost"] == 0).all())
    check(ok, f"×{factor}：点差成本 = 基准 × {factor}，其余三项仍为 0",
          f"{r2.trades['spread_cost'].sum():.8f} vs {factor * base_sc:.8f}")
r3 = run(values, bars, build_costs(mdl, SYM, slippage_fraction=0.1), spec)
exp_slip = 0.1 * (P90[h_in_l] * open_[j_l] + P90[h_out_l] * open_[k_l]
                  + P90[h_in_s] * open_[j_s] + P90[h_out_s] * open_[k_s]) * LOTS * CS
check(abs(r3.trades["slippage_cost"].sum() - exp_slip) < 1e-9 and (r3.trades["swap"] == 0).all()
      and (r3.trades["commission"] == 0).all()
      and abs(r3.trades["spread_cost"].sum() - base_sc) < 1e-9,
      "滑点敏感性（每侧 0.1×p90）：入、出各一条腿；点差不变；其余仍为 0",
      f"{r3.trades['slippage_cost'].sum():.8f} vs {exp_slip:.8f}")

# ---------------------------------------------------------------- C3
print("\n=== C3 输出里看得见什么 ===")
perf = stats.performance(frame, trades=tr)
keys = sorted(k for k in perf if any(w in k for w in ("cost", "slip", "commission", "swap")))
print("   stats.performance 里与成本有关的键：", keys)
finding("观察 C-3", "performance() 报点差合计与滑点合计，不报佣金与隔夜费的合计：'佣金 0、隔夜费 0'在汇总 JSON 与"
                    "台账行里只以常量串 COST_BASIS 出现，没有从成交记录加总出来的数值；引擎的成交表里有 commission / swap "
                    "两列（本探针核对为 0），但没被汇总")
print("   EVALUATOR_VERSION =", evaluator.EVALUATOR_VERSION, "；COST_BASIS =", evaluator.COST_BASIS)

# ---------------------------------------------------------------- C4
print("\n=== C4 纽约 17 点缺桶：禁止开仓；平仓不受限；这一小时的 Ask 腿取最大 p90 ===")
times4 = pd.date_range("2023-06-05 20:00", periods=6, freq="h")     # 纽约 16,17,18,19,20,21 点
bars4 = make_bars(times4, np.full(6, 2000.0))
r4 = run(np.array([1, 0, 0, 0, 0, 0]), bars4, costs, spec)           # 信号要求在纽约 17 点的 bar 开盘入场
check(len(r4.trades) == 0, "换日禁入窗 + 缺桶：纽约 17 点不开仓（下一根信号已归零 → 全程不开）", f"trades {len(r4.trades)}")
r4b = run(np.array([1, 1, 0, 0, 0, 0]), bars4, costs, spec)          # 信号持续：顺延到下一个允许的 bar 开盘
check(len(r4b.trades) == 1 and r4b.trades.iloc[0]["entry_time"] == times4[2],
      "信号持续时顺延到纽约 18 点的 bar 开盘入场（禁入窗 16:55–18:00 之后第一根）",
      f"entry {r4b.trades.iloc[0]['entry_time']} = 纽约 {ny_hour(r4b.trades.iloc[0]['entry_time'])} 点")
times5 = pd.date_range("2023-06-05 19:00", periods=5, freq="h")      # 纽约 15,16,17,18,19 点
bars5 = make_bars(times5, np.full(5, 2000.0))
r5 = run(np.array([1, 0, 0, 0, 0]), bars5, costs, spec)              # 多头 16 点入场，17 点的 bar 开盘平
t5 = r5.trades.iloc[0]
check(t5["exit_time"] == times5[2] and t5["exit_reason"] == "signal",
      "纽约 17 点的 bar 开盘按信号平仓不受限", f"entry 纽约 {ny_hour(times5[1])} 点，exit bar 纽约 {ny_hour(t5['exit_time'])} 点")
r6 = run(np.array([-1, 0, 0, 0, 0]), bars5, costs, spec)             # 空头 16 点入场，17 点出场（Ask 腿）
t6 = r6.trades.iloc[0]
max_p90 = max(P90.values())
check(abs(t6["spread_cost"] - max_p90 * 2000.0 * LOTS * CS) < 1e-9,
      "空头在缺桶的 17 点出场：Ask 腿取有效小时的最大 p90",
      f"{t6['spread_cost']:.8f} vs {max_p90 * 2000.0 * LOTS * CS:.8f}")

# ---------------------------------------------------------------- C5
print("\n=== C5 薄桶：某小时有统计但只覆盖 5 天——开仓侧与成本侧口径是否一致 ===")
P90b = dict(P90)
P90b[3] = 1e-6                                                  # 纽约 3 点：有桶、p90 极小
mdl_b = model(P90b)
mdl_b._per_symbol[SYM][3] = SpreadStat(median=8e-7, p90=1e-6, p99=1.4e-6, n=250, n_days=5)
costs_b = build_costs(mdl_b, SYM)
spec_b = make_spec(None, symbol=SYM, timeframe="H1", contract_size=CS, volume_lots=LOTS, initial_capital=CAP,
                   session_policy=entry_policy(SessionPolicy(), SYM, mdl_b))
missing = mdl_b.missing_hours(SYM, min_days_per_hour=20)
check(3 in missing and 17 in missing, "entry_policy：3 点（薄桶）与 17 点（缺桶）都并入禁入", str(missing))
times7 = pd.date_range("2023-06-05 06:00", periods=4, freq="h")      # 纽约 2,3,4,5 点
bars7 = make_bars(times7, np.full(4, 2000.0))
r7 = run(np.array([1, 0, 0, 0]), bars7, costs_b, spec_b)             # 信号要求在 3 点入场
check(len(r7.trades) == 0, "薄桶小时（3 点）不开仓", f"trades {len(r7.trades)}")
times9 = pd.date_range("2023-06-05 05:00", periods=4, freq="h")      # 纽约 1,2,3,4 点
bars9 = make_bars(times9, np.full(4, 2000.0))
r9 = run(np.array([-1, 0, 0, 0]), bars9, costs_b, spec_b)           # 空头 2 点入场，3 点出场（Ask 腿在薄桶小时）
t9 = r9.trades.iloc[0]
table = hour_table(mdl_b, SYM, stat="p90", min_days_per_hour=20)
if abs(t9["spread_cost"] - 1e-6 * 2000.0 * LOTS * CS) < 1e-12:
    finding("发现 C-5", f"空头在薄桶的 3 点出场：引擎记的点差成本是 3 点自己的 p90（{t9['spread_cost']:.3e}），"
                        f"不是有效小时的最大 p90（应为 {table[3] * 2000.0 * LOTS * CS:.3e}）。引擎 A 的成本调用不带 "
                        f"min_days_per_hour（缺省 0），'有桶但覆盖不足'的小时在成本侧不算缺桶；正式路径"
                        f"（run_backtest.py 的 entry_policy_for）同样如此，是引擎既有的口径，不是 B2 引入的；"
                        f"sessions.toml 与裁决三 C 写的是'平仓按有效小时最大 p90'")
    check(True, "（薄桶小时的出场成本用了薄桶自己的 p90；量级取决于那份小时统计）")
else:
    check(abs(t9["spread_cost"] - table[3] * 2000.0 * LOTS * CS) < 1e-9, "薄桶小时出场取有效小时最大 p90",
          f"{t9['spread_cost']:.3e}")

# ---------------------------------------------------------------- C6
print("\n=== C6 止盈门槛：bar 即 Bid；多头要 high ≥ 入场价（Ask）+ 3×ATR 才在止盈价位成交 ===")
n6 = 40
times6 = pd.date_range("2023-06-05 13:00", periods=n6, freq="h")
c6 = np.full(n6, 1000.0)
h6 = np.full(n6, 1001.0)
l6 = np.full(n6, 999.0)                                            # 每根 range = 2 → ATR14 恒为 2 → TP = 入场价 + 6
v6 = np.zeros(n6, dtype="int64")
v6[19:] = 1
tp_rules = ExitRules(stop_loss_atr=2.0, take_profit_atr=3.0)
s_in = P90[ny_hour(times6[20])]
ask_in = 1000.0 * (1 + s_in)


def tp_case(high_at_bar22):
    hh = h6.copy()
    hh[22] = high_at_bar22
    b = pd.DataFrame({"time": times6, "open": c6, "high": hh, "low": l6, "close": c6})
    r = evaluator.run(spec, b, costs, strategy=evaluator.fixed_signals(v6, tp_rules))
    return r.trades.iloc[0]


just_below = tp_case(1000.0 + 6.0)                                 # Bid 最高价 = 开盘 + 6（中间价口径会在这一根止盈）
at_level = tp_case(ask_in + 6.0)                                   # Bid 最高价 = 入场 Ask + 6（引擎口径的止盈价）
check(just_below["exit_reason"] != "take_profit" and at_level["exit_reason"] == "take_profit"
      and abs(at_level["exit_price"] - (ask_in + 6.0)) < 1e-9,
      "止盈门槛：high = 开盘 + 6 不触发（比入场 Ask 低一个点差）；high = 入场 Ask + 6 才成交在止盈价位",
      f"{just_below['exit_reason']} / {at_level['exit_reason']}")

# ---------------------------------------------------------------- C7
print("\n=== C7 冻结月窗在开发视图上的折数（资格起点 2017-01） ===")
stimes = synthetic.synth_times()                                   # 与彩排同一套合成时间轴
dev_t = stimes[(stimes >= pd.Timestamp("2017-01-01")) & (stimes < pd.Timestamp("2023-10-24"))]
wins = plan_monthly_windows(pd.Series(dev_t))
starts = [w["test_start"].strftime("%Y-%m") for w in wins]
print(f"   开发视图 {len(dev_t)} 根（{dev_t[0].date()} → {dev_t[-1].date()}）；折数 {len(wins)}；测试窗起点 {starts}")
check(True, "（预注册草案 §2 写'2019-01、2019-07、…、2023-07，共 10 折，末窗止于开发段上界'；对照上面的折数）")

# ---------------------------------------------------------------- C8
print("\n=== C8 耗时：一次 A 层引擎运行（开发视图全段） ===")
bars_full = synthetic.synth_bars(stimes)
bars_full = bars_full[(pd.to_datetime(bars_full["time"]) >= pd.Timestamp("2017-01-01"))
                      & (pd.to_datetime(bars_full["time"]) < pd.Timestamp("2023-10-24"))].reset_index(drop=True)
vals_full = ((np.arange(len(bars_full)) // 50) % 3 - 1).astype("int64")
t0 = time.perf_counter()
evaluator.run(spec, bars_full, costs, strategy=evaluator.fixed_signals(vals_full, ExitRules()))
dt = time.perf_counter() - t0
print(f"   {len(bars_full)} 根、每 50 根换一次目标方向：{dt:.2f} 秒")
check(dt < 5.0, "单次引擎运行在秒级以内（彩排 125 秒 = 7 个名额 × G0 + 各折 × 5 种成本口径）", f"{dt:.2f}s")

# ---------------------------------------------------------------- C9 点差输入的水位是封装里的自报字段
print("\n=== C9 点差水位核对：水位不在 model_sha256 覆盖的 payload 里 ===")
import json  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

from mt5quant.research.iterate.spread_input import SpreadInputError, load_spread_model  # noqa: E402


def caught9(fn):
    try:
        return "ok", fn()
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)[:120]


sb = tempfile.mkdtemp(prefix="probeC9_")
try:
    synthetic.make_synthetic_store(sb)
    path = os.path.join(sb, "costs", "spread_model.json")
    doc = json.load(open(path, encoding="utf-8"))
    model, info = load_spread_model(path, SYM, bound=pd.Timestamp("2023-10-24"))
    check(info["tick_last_utc"] < "2023-10-24", "合成缓存（水位 2023-10-20）按上界 2023-10-24 装载：接受", info["tick_last_utc"])
    # 把水位改成上界之后 → 拒绝
    late = json.loads(json.dumps(doc))
    late["watermarks"]["XAUUSD"]["last_msc"] = int(pd.Timestamp("2026-10-28T16:17:46.005Z").value // 1_000_000)
    json.dump(late, open(os.path.join(sb, "costs", "late.json"), "w", encoding="utf-8"))
    kind = caught9(lambda: load_spread_model(os.path.join(sb, "costs", "late.json"), SYM, bound=pd.Timestamp("2023-10-24")))
    check(kind[0] == "SpreadInputError", "同一份模型、水位写成 2026-10-28 → 拒绝装载", f"{kind[0]}")
    # 反过来：水位在 2026 的那份，只要把 watermarks 改早就能过闸（model 与 model_sha256 一字未动）
    forged = json.loads(json.dumps(late))
    forged["watermarks"]["XAUUSD"]["last_msc"] = int(pd.Timestamp("2023-10-20T21:59:59Z").value // 1_000_000)
    json.dump(forged, open(os.path.join(sb, "costs", "forged.json"), "w", encoding="utf-8"))
    kind = caught9(lambda: load_spread_model(os.path.join(sb, "costs", "forged.json"), SYM, bound=pd.Timestamp("2023-10-24")))
    if kind[0] == "ok":
        finding("发现 C-9", "watermarks 是封装 JSON 里的自报字段，不在 model_sha256 覆盖的 model 负载里：把 last_msc 改早，"
                            "同一份模型就过了水位核对。代码核的是'封装声明的水位'，不是数据本身的来源；来源的真实性"
                            "（裁决四丙：终端导出、起止、缺口、样本水位、文件哈希）只能由主会话与 A1 对照整份文件的哈希把关")
        check(True, "（水位可被改写而不破坏 model_sha256）")
    else:
        check(True, "改写水位被拒", str(kind))
finally:
    shutil.rmtree(sb, ignore_errors=True)
print(f"\nSUMMARY: fail={fail}")
