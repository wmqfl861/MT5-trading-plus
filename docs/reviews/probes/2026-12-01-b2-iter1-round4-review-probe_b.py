# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_b.py
# 原名：probe_b4.py；来源：探针 B4 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 B4：裁决六 B 节各项。只用合成数据；临时库只在评审临时目录。
用法（在被评审的工作树根目录）：python -B -u probe_b4.py <评审临时目录>
1. 折内已知缺口分段：缺口落在测试窗里、缺口后有 +20% 的价位跳变——分段、缺口后 200 根不开仓、跳变不进收益、段末平仓、长度不变；
   对照：同一份 bar 不登记缺口 → 一段、跳变进了收益；
2. meta 的 known_gaps 条目非法时：主仓的读取函数宁可拒读，编排器却把它当"没有缺口"（如实记录）；
3. 历史均值：训练窗之前只带一根锚的第 25 个月不进 50% 覆盖门槛的中位数（构造：含锚会翻转结果）；
4. 薄桶输出（spread_summary）；5. 两套口径：换一个种子，两个路由单点按正式 G3 的分段与 bt 的拼接入口逐位对账；
6. BuyHold 条款：试次身份按实际出场填、零成交不算 pure_long、买入持有按"窗内仍持仓"计笔数；7. 谱系：起点里的谱系部分。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp_base = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
from mt5quant.research.iterate import data, round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate import strategies as st  # noqa: E402
from mt5quant.research.iterate import walkforward as wf  # noqa: E402
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec  # noqa: E402
from mt5quant.research.iterate.official import OfficialTrialLedger  # noqa: E402
from mt5quant.research.iterate.spread_input import load_spread_model, spread_summary  # noqa: E402
from mt5quant.research.ledger import Ledger  # noqa: E402
from mt5quant.strategies.library.buy_hold import BuyHold  # noqa: E402
from mt5quant.validation.gates import load_gates, v3_primary_dsr_null_variance  # noqa: E402
from mt5quant.validation.robustness import run_engine  # noqa: E402
from mt5quant.validation.walkforward import run_g3  # noqa: E402
from mt5data.sessions import SessionPolicy  # noqa: E402

sb = Sandbox(tmp_base, "probeB4")
work = sb.path
_sql_log = os.path.join(tmp_base, "paths-probeB4.log")
_connect = sqlite3.connect


def _logged_connect(database, *a, **k):
    target = str(database)
    if not target.startswith("file:") and target != ":memory:":
        target = os.path.abspath(target)
    with open(_sql_log, "a", encoding="utf-8") as f:
        f.write(os.path.normcase(target) + "\n")
    return _connect(database, *a, **k)


sqlite3.connect = _logged_connect
fail = 0
t0 = time.perf_counter()
print("B2 第四轮评审 — 探针 B4（裁决六 B 节）")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


def spec_for(policy):
    return make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01, initial_capital=10_000.0,
                     session_policy=policy)


print("\n=== B4-1 折内已知缺口分段（缺口后有 +20% 跳变） ===")
times = synthetic.synth_times(start="2019-01-01")
bars = synthetic.synth_bars(times)
t = pd.to_datetime(bars["time"])
gap_start, gap_end = pd.Timestamp("2021-03-01"), pd.Timestamp("2021-04-01")
after = t >= gap_end
for col in ("open", "high", "low", "close"):
    bars.loc[after, col] *= 1.2                                            # 缺口后的价位整体跳高 20%
bars = bars[~((t >= gap_start) & (t < gap_end)).to_numpy()].reset_index(drop=True)
first_after = pd.to_datetime(bars["time"])
first_after = first_after[first_after >= gap_end].iloc[0]
tb = pd.to_datetime(bars["time"])
windows = wf.plan_monthly_windows(tb)
w = next(x for x in windows if pd.Timestamp(x["test_start"]) <= gap_start < pd.Timestamp(x["test_end"]))
model, info = load_spread_model(os.path.join(synthetic.make_synthetic_store(sb.child("store0")), "costs", "spread_model.json"),
                                "XAUUSD", bound=data.HOLDOUT_START)
costs = build_costs(model, "XAUUSD")
spec = spec_for(entry_policy(SessionPolicy(), "XAUUSD", costs.spread))
ones = np.ones(len(bars), dtype="int64")
lookback = 200
gaps = [(gap_start, first_after)]
segs = wf.fold_runs(bars, w, BuyHold(), spec, costs, lookback=lookback, known_gaps=gaps, values=ones)
plain = wf.fold_runs(bars, w, BuyHold(), spec, costs, lookback=lookback, values=ones)
check(len(segs) == 2 and segs[0]["segment"]["post_gap"] is False and segs[1]["segment"]["post_gap"] is True
      and pd.Timestamp(segs[1]["segment"]["first_time"]) == first_after,
      "登记缺口 → 该折切成两段；第二段从缺口后第一根开始、带 post_gap 标记",
      f"段：{[(s['segment']['first_time'][:10], s['segment']['last_time'][:10], s['segment']['post_gap'], s['segment']['test_bars']) for s in segs]}")
check(len(plain) == 1, "对照：同一份 bar 不登记缺口 → 一段（跳变前的持仓一路持过缺口）")
seg2 = segs[1]["result"]
tr2 = seg2.trades
first_entry2 = pd.to_datetime(tr2["entry_time"]).min() if len(tr2) else None
gate_end = tb.iloc[segs[1]["segment"]["start"] + wf.ENGINE_WARMUP_BARS]
check(first_entry2 is not None and first_entry2 >= gate_end,
      "缺口后的段：前 200 根不开仓（EntryGate）", f"该段首笔入场 {first_entry2}，段首 + 200 根 = {gate_end}")
seg1 = segs[0]["result"]
tr1 = seg1.trades
check(len(tr1) >= 1 and (tr1["exit_reason"] == "end_of_data").all() and pd.to_datetime(tr1["exit_time"]).max() < gap_start,
      "缺口前的段：持仓在段末按 end_of_data 平掉、盈亏计入该段", f"{tr1['exit_reason'].tolist()[:3]}；末笔出场 {pd.to_datetime(tr1['exit_time']).max() if len(tr1) else None}")
check(float(seg2.equity.iloc[0]) == 10_000.0, "缺口后的段从初始资金重新开始", str(float(seg2.equity.iloc[0])))
ret_g = np.concatenate([s["oos_b2"] for s in segs])
ret_p = np.concatenate([s["oos_b2"] for s in plain])
check(len(ret_g) == len(ret_p) == w["t2"] - w["t1"], f"两种跑法的样本外 bar 数相同（{len(ret_g)}），只是分段方式不同")
jump_plain = float(np.abs(ret_p).max())
jump_g = float(np.abs(ret_g).max())
check(jump_plain > 0.015 and jump_g < 0.005,
      f"+20% 的价位跳变：登记缺口后不进任何一段的收益（|ret| 最大 {jump_g:.4f}）；不登记则进了（|ret| 最大 {jump_plain:.4f}，0.01 手持过缺口的 2%）")
check(sum(len(s["oos"]) for s in segs) == w["t2"] - w["t1"], "G3 口径的逐段序列拼起来长度不变")
# 目标命令层面：登记了缺口 → 汇总按折报分段、对账标为不适用（单元测试已覆盖，这里只核 load_known_gaps 的读法）
store_gap = sb.child("store_gap")
payload, wm = synthetic.synth_spread_payload()
synthetic.write_store(store_gap, bars, payload=payload, watermarks=wm, known_gaps=[(gap_start, first_after)])
kg = runner.load_known_gaps(store_gap, "XAUUSD", "H1", tb)
check(len(kg) == 1 and kg[0][0] == gap_start and kg[0][1] == first_after, "load_known_gaps 读到登记的缺口（与 bar 时间同一时区口径）", str(kg))

print("\n=== B4-2 meta 的 known_gaps 条目非法 ===")
from mt5data.quality import read_known_gaps  # noqa: E402
store_bad = sb.child("store_badgap")
synthetic.write_store(store_bad, synthetic.synth_bars(synthetic.synth_times(start="2019-01-01")), payload=payload, watermarks=wm)
mp = os.path.join(store_bad, "bars", "XAUUSD", "H1", "meta.json")
meta = json.load(open(mp, encoding="utf-8"))
meta["known_gaps"] = [{"start": "2021-03-01T00:00:00", "end": "not-a-time", "reason": "bad"}]   # 一条非法
json.dump(meta, open(mp, "w", encoding="utf-8"))
try:
    read_known_gaps(store_bad, "XAUUSD", "H1")
    k_reader = "ok"
except ValueError as e:
    k_reader = f"ValueError: {str(e)[:60]}"
kg_bad = runner.load_known_gaps(store_bad, "XAUUSD", "H1", tb)
check(k_reader.startswith("ValueError") and kg_bad == [],
      f"主仓的 read_known_gaps 对非法条目抛错（{k_reader}）；编排器的 load_known_gaps 捕获后返回空列表——按'没有缺口'继续",
      f"load_known_gaps → {kg_bad}")
finding("问题 B4-2", "runner.load_known_gaps 把 (OSError, ValueError) 一律吞成空列表：meta 里 known_gaps 条目非法时，主仓的读取函数"
                    "宁可拒读（'已知缺口是研究工具注记样本完整性的依据'），编排器却当作没有缺口继续跑，汇总还会把对账标成'适用'。"
                    "主会话的缺口清单由主仓工具登记、条目经过校验，实际风险小；但方向反了——应当 ProtocolError 拒跑（fail-closed）。"
                    "单元测试只测了'没有键 → 空列表'，没有测非法条目")

print("\n=== B4-3 历史均值：只带一根锚的第 25 个月不进中位数 ===")
rng = np.random.default_rng(2024)


def month_of_bars(year, month, n, tail=False):
    """该月的 n 根小时 bar（从头数；tail=True 取月末的 n 根）；n=None → 整个月每小时。"""
    start = pd.Timestamp(f"{year}-{month:02d}-01")
    stop = start + pd.offsets.MonthBegin(1)
    hh = pd.date_range(start, stop, freq="h", inclusive="left")
    if n is None:
        return hh
    return hh[-n:] if tail else hh[:n]


rows, close = [], 1500.0
plan = []                                                                 # (年, 月, 根数, 取月末)
plan.append((2018, 12, 1, False))                                         # 训练窗之前的那个月：只有一根锚
plan += [(2019, m, None, False) for m in range(1, 13)]                    # 12 个整月
plan += [(2020, m, 240, False) for m in range(1, 10)] + [(2020, 10, 150, False), (2020, 11, 150, False), (2020, 12, 150, True)]
# 2020：9 个 240 根的月 + 3 个 150 根的月（末月取月末，保证"已走完"）
for y, m, n, tail in plan:
    hh = month_of_bars(y, m, n, tail)
    for ts, s in zip(hh, rng.normal(0.0, 0.5, len(hh))):
        close += s
        rows.append((ts, close))
hm = pd.DataFrame(rows, columns=["time", "close"])
hm["open"] = hm["close"] - 0.1
hm["high"] = hm[["open", "close"]].max(axis=1) + 0.5
hm["low"] = hm[["open", "close"]].min(axis=1) - 0.5
base = st.HistMeanBaseline()
model_hm = base.fit({"XAUUSD": hm}, {"XAUUSD": None}, {}, train_end=pd.Timestamp("2021-01-01"), purge_bars=0)
tab = st.monthly_returns(hm[hm["time"] < pd.Timestamp("2021-01-01")], window=(pd.Timestamp("2019-01-01"), pd.Timestamp("2021-01-01")))
with_anchor = st.monthly_returns(hm[hm["time"] < pd.Timestamp("2021-01-01")])
med_window = float(np.median(tab[tab["bars"] > 0]["bars"]))
full_bars = sorted({int(b) for b in tab["bars"] if b > 600})
thin_window = tab[tab["incomplete_reason"] == "thin_month"]
check(len(tab) == 24 and med_window == (240 + full_bars[0]) / 2 and sorted(thin_window["bars"].tolist()) == [150, 150, 150]
      and int(tab["complete"].sum()) == 21 and model_hm["n_months"] == 21 and model_hm["months_with_bars"] == 24
      and sorted(m["reason"] for m in model_hm["missing_months"]) == ["thin_month"] * 3,
      f"窗内 24 个月（12 个整月 {full_bars[0]}–{full_bars[-1]} 根、9 个 240 根、3 个 150 根）：先筛到窗口再算中位数 = (240+{full_bars[0]})/2 = {med_window:.0f} → 门槛 {np.ceil(0.5 * med_window):.0f} → 3 个 150 根的月是薄月 → 完整月 21",
      f"n_months {model_hm['n_months']}；缺月 {[(m['month'], m['reason']) for m in model_hm['missing_months']]}")
med_anchor = float(np.median(with_anchor[with_anchor["bars"] > 0]["bars"]))
thin_anchor = int((with_anchor["incomplete_reason"] == "thin_month").sum())
check(len(with_anchor) == 25 and med_anchor == 240.0 and thin_anchor == 0 and int(with_anchor["complete"].sum()) == 24,
      f"对照：若先算中位数、后筛窗（把只带一根锚的 2018-12 也算进去）：25 个值的中位数 = {med_anchor:.0f} → 门槛 {np.ceil(0.5 * med_anchor):.0f} → 没有薄月 → 完整月 24——这正是裁决六 B4 要去掉的影响",
      f"薄月 {thin_anchor}")
print("   两种顺序的结果不同（完整月 21 对 24）：筛选顺序是有后果的，代码走的是'先筛窗、再算中位数'")

print("\n=== B4-4 薄桶输出（spread_summary） ===")
ss = spread_summary(model, info, "XAUUSD")
check(ss["raw_missing_hours"] == [17] and ss["thin_hours_removed"] == [3] and ss["n_tradable_hours"] == 22
      and abs(ss["fallback_p90"] - 6e-5) < 1e-12 and len(ss["hours_ny"]) == 24
      and ss["hours_ny"]["3"] == {"n_days": 5, "n": 275, "p90": 4e-5, "thin": True, "tradable": False}
      and ss["hours_ny"]["17"]["n_days"] is None and all(ss[k] for k in ("spread_model_sha256", "spread_input_sha256", "spread_file_sha256")),
      "24 小时逐小时表：原缺桶 [17]、剔除的薄桶 [3]、可开 22 小时、回退 p90 = 6e-5、三个指纹与 tick 水位都在",
      f"{ss['tradable_hours']}")

print("\n=== B4-5 两套口径：换种子 11，两个路由单点按正式 G3 分段与 bt 拼接入口逐位对账 ===")
bars11 = synthetic.synth_bars(synthetic.synth_times(start="2016-01-01"), seed=11)
bars11 = bars11[(pd.to_datetime(bars11["time"]) >= pd.Timestamp("2017-01-01")) & (pd.to_datetime(bars11["time"]) < pd.Timestamp("2023-10-24"))].reset_index(drop=True)
cfg, _ = load_gates()
times11 = pd.to_datetime(bars11["time"]).reset_index(drop=True)
spec_bt = importlib.util.spec_from_file_location("bt_mod", Path(REPO) / "scripts" / "bt.py")
bt = importlib.util.module_from_spec(spec_bt)
spec_bt.loader.exec_module(bt)
for thr in (0.35, 0.50):
    sid = "route_er035" if thr == 0.35 else "route_er050"
    out = proto.evaluate_slot(proto.SLOT_BY_ID[sid], bars11, spec, costs, model, "XAUUSD", probes=100)
    strat = st.Er24Router()
    spec_g3 = make_spec(strat, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01, initial_capital=10_000.0,
                        session_policy=spec.session_policy)
    g3 = run_g3(spec_g3, bars11, costs, grid=[{"er_threshold": thr}], in_sample_sharpe=0.0, cfg=cfg)
    stitched = bt._stitch_oos_from_segments(spec_g3, bars11, costs, g3["segments"]).to_numpy(dtype="float64")
    mine = out["oos_series_g3"]["ret"].to_numpy()
    bitwise = len(mine) == len(stitched) == g3["n_test_bars_total"] and bool((mine.view("uint64") == stitched.view("uint64")).all())
    dsr_ok = all(v3_primary_dsr_null_variance(mine, n_trials=n, cfg=cfg) == v3_primary_dsr_null_variance(stitched, n_trials=n, cfg=cfg)
                 for n in (81, 88, 303, 310))
    b2 = out["oos_series"]["ret"].to_numpy()
    check(bitwise and dsr_ok and out["n_folds"] == len(g3["segments"]) == 9 and not np.array_equal(b2, mine),
          f"{sid}：B2 的 G3 口径拼接序列与 bt._stitch_oos_from_segments 逐位相同（{len(mine)} 根，9 折）；两个 N 下的 DSR 相等；B2 口径序列与它不同",
          f"逐位相同 {bitwise}；DSR 相等 {dsr_ok}；两套口径的开发段标准一致？{out['oos']['total_return'] > 0}/{out['oos_g3']['total_return_g3'] > 0}")

print("\n=== B4-6 BuyHold 条款 ===")
ident_bh = proto.trial_identity(proto.SLOT_BY_ID["buy_hold"], strategy_sha="s", data_sha256="d", cost_version="c")["identity"]
ident_tr = proto.trial_identity(proto.SLOT_BY_ID["trend_only"], strategy_sha="s", data_sha256="d", cost_version="c")["identity"]
check(ident_bh["exits"] == [None, None] and ident_tr["exits"] == [2.0, 3.0] and ident_bh["protocol"] == proto.PROTOCOL_VERSION == "b2-round1-v3",
      "买入持有的试次身份按它实际的出场规则填 [None, None]，其余 [2, 3]；协议版本 b2-round1-v3", f"{ident_bh['exits']} / {ident_tr['exits']}")
out_bh = proto.evaluate_slot(proto.SLOT_BY_ID["buy_hold"], bars11, spec, costs, model, "XAUUSD", probes=100)
check(out_bh["pure_long"] is False and out_bh["oos"]["trades"] == 0 and out_bh["oos"]["trades_open_in_test"] == out_bh["n_folds"] == 9
      and all(f.get("trade_count_note") for f in out_bh["folds"]),
      "买入持有：零成交（按窗内入场计）→ pure_long 为假（上一轮把零成交标成纯多头）；按窗内仍持仓每折 1 笔；逐折注明原因",
      f"trades {out_bh['oos']['trades']}，open {out_bh['oos']['trades_open_in_test']}，pure_long {out_bh['pure_long']}")
check(all(k in out_bh["oos"] for k in ("open_commission_total", "open_swap_total", "open_slippage_total", "open_spread_total"))
      and out_bh["oos"]["open_commission_total"] == 0.0 and out_bh["oos"]["open_spread_total"] > 0,
      "买入持有的成本分项按'窗内仍持仓'那套成交加总：佣金 0、点差 > 0（入场点差在预热段付的，这一次被算进来了）",
      f"open_spread_total {out_bh['oos']['open_spread_total']:.4f}")

print("\n=== B4-7 谱系：起点里的谱系部分 ===")
ROUND_B = "R-R4B"
db = os.path.join(work, "lin.sqlite")
with Ledger(db) as led:
    led.record_round_open(round_id="R-X", candidates=["C"], trial_budget=8, lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
                          advance_rule="x", close_rule="x", approved_by="probe", evaluation={"C": {}}, toml_sha256="0" * 64, git_commit="0" * 40)
    led.record_run(card_id="C-OTHER-1", card_version=1, strategy="m:C", params={"i": 1}, symbol="XAUUSD", timeframe="H1",
                   data_first="2017-01-01T00:00:00", data_last="2023-10-23T23:00:00", data_sha256="v2:abc", engine_version="A-1.7",
                   cost_model_version="spread-only", gates_hash="g" * 64, metrics={"ok": True}, strategy_sha="s" * 64,
                   round_id="R-X", round_trial_budget=None)
    led.record_round_open(round_id=ROUND_B, candidates=["C"], trial_budget=8, lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
                          advance_rule="x", close_rule="x", approved_by="probe", evaluation={"C": {}}, toml_sha256="0" * 64, git_commit="0" * 40)
with OfficialTrialLedger(db, round_id=ROUND_B) as ad:
    n_out = ad.primary_n_outside_round()
check(n_out["n"] == 1 and n_out["project_n_dedup_rounds"] == 1 and n_out["lineage_n_dedup"] == 0,
      "别的轮的研究 run 进起点（去重后 1）；谱系部分 0——编排器调用时不传谱系，双谱系声明与读取工具待主会话（草案 §9-5、§10）",
      str(n_out["n"]))

sb.remove()
print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - t0:.0f}s）")
