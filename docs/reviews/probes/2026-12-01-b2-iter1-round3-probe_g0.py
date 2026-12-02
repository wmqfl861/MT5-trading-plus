# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_g0.py
# 原名：probe_g0_3.py；来源：探针 G3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 G3：唐奇安回看声明与 G0 窗口不变性的不一致（评审第 6 项）。

只用两份合成开发段（彩排的缺省库 A 与封存路径安慰剂库 B）；不读真实 bar。
用法（在被评审的工作树根目录）：python -B probe_g0_3.py <评审临时目录>
1. 复现：trend_only 在库 B 上 G0 窗口不变性 100 个随机探针里有没有不一致；其余名额呢；库 A 呢；
2. 机制：出问题的位置上，全历史与截窗两个状态机各自处在什么相位；相位差持续多久；因果性；
3. 声明回看放大到 1500/2000/3000/4000/6000 根，不一致的密度降不降；
4. 换不同的探针种子（= 不同的正式卡号）跑正式 G0，通过率有多大；
5. 编排器的封存判定看不看 G0。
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
from mt5quant.research.iterate import data, library, round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate import ledger as shadow  # noqa: E402
from mt5quant.research.iterate.strategies import DONCHIAN_ENTRY_BARS, DONCHIAN_EXIT_BARS, DONCHIAN_LOOKBACK, DonchianTrend  # noqa: E402
from mt5quant.research.iterate.walkforward import fit_slice, plan_monthly_windows  # noqa: E402
from mt5quant.validation.lookahead import check_no_lookahead, run_g0  # noqa: E402

fail = 0
print("B2 第三轮评审 — 探针 G3（唐奇安回看声明 vs G0 窗口不变性）")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


sb = Sandbox(tmp, "probeG3")
libs = {}
stores = {}
for tag, regimed in (("A", False), ("B", True)):
    store = synthetic.make_synthetic_store(sb.child(f"store-{tag}"), regimed=regimed)
    stores[tag] = store
    view = data.load_dev_view(store, "XAUUSD", "H1")
    tq = pd.to_datetime(view.bars["time"])
    qs, _ = data.qualified_start(tq)
    libs[tag] = view.bars[tq >= qs].reset_index(drop=True)
store_A, store_B_dir = stores["A"], stores["B"]

SLOTS = ("no_route", "route_er035", "route_er050", "trend_only", "range_only", "buy_hold", "hist_mean_baseline")

print("\n=== G3-1 复现：各名额的 G0（与 evaluate_slot 同一调用：probes=100、种子 = crc32(名额号)） ===")
g0res = {}
for tag in ("A", "B"):
    bars = libs[tag]
    row = {}
    for sid in SLOTS:
        slot = proto.SLOT_BY_ID[sid]
        g0_runner = slot.make()
        if slot.fitted:
            first = plan_monthly_windows(pd.to_datetime(bars["time"]))[0]
            g0_runner = g0_runner.with_model(g0_runner.fit({"XAUUSD": fit_slice(bars, first)}, {"XAUUSD": None}, {},
                                                           train_end=first["test_start"], purge_bars=0))
        g0res[(tag, sid)] = run_g0(g0_runner, bars, slot.params, probes=100, card_id=sid)
        g = g0res[(tag, sid)]
        row[sid] = (g["passed"], len(g["truncation_violations"]), len(g["window_violations"]), len(g["window_sweep_violations"]),
                    len(g["static_findings"]), g["lookback_bars"])
    print(f"   库 {tag}（{len(bars)} 根，{pd.to_datetime(bars['time']).iloc[0].date()} → {pd.to_datetime(bars['time']).iloc[-1].date()}）"
          "  名额 → (通过, 截断违规, 窗口违规/100, 连续比对违规/500, 静态命中, 声明回看)")
    for sid, r in row.items():
        print(f"      {sid:<20} {r}")
gB = g0res[("B", "trend_only")]
gA = g0res[("A", "trend_only")]
check(not gB["passed"] and len(gB["window_violations"]) == 1 and not gB["truncation_violations"]
      and not gB["window_sweep_violations"] and not gB["static_findings"],
      "库 B 上 trend_only 的 G0 不过：窗口不变性 100 个随机探针里 1 个不一致；截断、连续 500 根比对、静态扫描都干净"
      f"（违规位置 {gB['window_violations']}，声明回看 {gB['lookback_bars']}）")
check(gA["passed"], "库 A 上 trend_only 的 G0 通过（与实现者的说法一致）")
for sid in SLOTS:
    check(g0res[("A", sid)]["passed"], f"库 A：{sid} G0 通过")
router_pass_B = {sid: g0res[("B", sid)]["passed"] for sid in SLOTS}
print(f"   库 B 各名额 G0 通过与否：{router_pass_B}")

print("\n=== G3-2 机制：出问题的位置上两个状态机各在什么相位 ===")
bars_B = libs["B"]
t_star = gB["window_violations"][0]
L = DONCHIAN_LOOKBACK


def donchian_trace(bars):
    """与 library._donchian 同一状态机，另记每根的入场下标（只为解释）。"""
    high, low, close = (bars[c].astype("float64").to_numpy() for c in ("high", "low", "close"))
    n_in, n_x, mh = DONCHIAN_ENTRY_BARS, DONCHIAN_EXIT_BARS, library.DONCHIAN_MAX_HOLD
    import pandas as _pd
    ent_hi = _pd.Series(high).rolling(n_in).max().shift(1).to_numpy()
    ent_lo = _pd.Series(low).rolling(n_in).min().shift(1).to_numpy()
    x_hi = _pd.Series(high).rolling(n_x).max().shift(1).to_numpy()
    x_lo = _pd.Series(low).rolling(n_x).min().shift(1).to_numpy()
    sig = np.zeros(len(bars), dtype="int8")
    ent = np.full(len(bars), -1, dtype="int64")
    state, entry_i = 0, -1
    for i in range(len(bars)):
        if state == 1 and (close[i] < x_lo[i] or i - entry_i >= mh):
            state = 0
        elif state == -1 and (close[i] > x_hi[i] or i - entry_i >= mh):
            state = 0
        if state == 0 and close[i] > ent_hi[i]:
            state, entry_i = 1, i
        elif state == 0 and close[i] < ent_lo[i]:
            state, entry_i = -1, i
        sig[i], ent[i] = state, entry_i
    return sig, ent


full_sig, full_ent = donchian_trace(bars_B)
w0 = t_star - L + 1
win_sig, win_ent = donchian_trace(bars_B.iloc[w0:t_star + 1])
check(int(win_sig[-1]) != int(full_sig[t_star]),
      f"位置 t={t_star}（{pd.to_datetime(bars_B['time']).iloc[t_star]}）：全历史信号 {int(full_sig[t_star])}，只用最近 {L} 根重算 {int(win_sig[-1])}",
      f"全历史：此刻{'持仓' if full_sig[t_star] else '空仓'}，该笔入场于 {full_ent[t_star]}（距 t {t_star - max(full_ent[t_star], 0)} 根）；"
      f"截窗：入场于 {win_ent[-1] if win_ent[-1] >= 0 else '—'}（窗内下标，绝对 = {w0 + win_ent[-1] if win_ent[-1] >= 0 else '—'}）")
# 两个状态机在窗内第一次分开的位置
div = next((k for k in range(len(win_sig)) if int(win_sig[k]) != int(full_sig[w0 + k])), None)
print(f"   截窗起点（绝对下标 {w0}）：全历史此刻 {'持仓（入场于 ' + str(full_ent[w0]) + '，方向 ' + str(int(full_sig[w0])) + '）' if full_sig[w0] else '空仓'}；"
      f"截窗从空仓起步。两机在窗内第一次分开的绝对位置：{w0 + div if div is not None else '—'}")
if div is not None:
    k = div
    print(f"   那一根：全历史 {'持仓' if full_sig[w0 + k] else '空仓'}（入场于 {full_ent[w0 + k]}）；截窗 {'持仓' if win_sig[k] else '空仓'}"
          f"（入场于 {w0 + win_ent[k] if win_ent[k] >= 0 else '—'}）")
    print(f"   —— 全历史里的那笔在截窗起点之前就入了场（截窗看不到那次突破），截窗自己从空仓起步、在窗内另找了一次突破或一直空仓；"
          f"持有计时（最长 {library.DONCHIAN_MAX_HOLD} 根）的起点不同，出场/再入场的时刻就错开")
# 相位差持续多久：逐根核对 t* 前后 ±300
mism = []
for t in range(max(L - 1, t_star - 300), min(len(bars_B), t_star + 301)):
    s = int(library.donchian_signal(bars_B.iloc[t - L + 1:t + 1], DONCHIAN_ENTRY_BARS, DONCHIAN_EXIT_BARS)[-1])
    mism.append((t, s != int(full_sig[t])))
run_len = 0
for t, m in reversed(mism):
    if t > t_star:
        continue
    if m:
        run_len += 1
    else:
        break
run_len2 = 0
for t, m in mism:
    if t < t_star:
        continue
    if m:
        run_len2 += 1
    else:
        break
print(f"   含 t* 的不一致段长度：{run_len + run_len2 - 1} 根（t* 前 {run_len - 1} 根、t* 后 {run_len2 - 1} 根）；"
      f"±300 根里不一致的比例 {np.mean([m for _, m in mism]):.1%}")
tr = check_no_lookahead(DonchianTrend(), bars_B, params={}, probe_points=200)
check(tr == [], "因果性：截断检查 200 个探针干净（信号在 t 只用 ≤ t 的 bar：通道整体右移一根、状态机只向前走）", str(tr)[:80])
finding("读码+运行", "实现者的解释成立：不一致来自带持有计时的状态机的相位——全历史里在截窗起点之前入场的那笔持仓，截窗重算看不到，"
                    "于是从空仓起步；之后两机的持有计时起点不同，时间止损（720 根）触发的时刻错开，再入场也错开。"
                    "这不是前视（截断检查干净），而是'声明回看 1224 根'对带计时状态机不成立：真实信号运行器只备 1224 根时算出的信号，"
                    "可以与全历史回测的信号不同——这正是 G0 窗口不变性要抓的事")

print("\n=== G3-3 把声明回看放大：不一致的密度降不降（每 20 根抽 1 个位置） ===")
strategies = {"trend_only": (DonchianTrend(), {}),
              "no_route": (proto.SLOT_BY_ID["no_route"].make(), {}),
              "route_er035": (proto.SLOT_BY_ID["route_er035"].make(), {"er_threshold": 0.35})}
for tag in ("A", "B"):
    bars = libs[tag]
    n = len(bars)
    pos = list(range(6000, n, 20))
    for name, (strat, params) in strategies.items():
        full = strat.generate_signals(bars, params).to_numpy().astype(int)
        out = []
        for Lx in (1224, 1500, 2000, 3000, 4000, 6000):
            if name != "trend_only" and Lx > 3000:
                continue
            bad = 0
            for t in pos:
                w = strat.generate_signals(bars.iloc[t - Lx + 1:t + 1], params).to_numpy().astype(int)
                bad += int(w[-1] != full[t])
            out.append(f"L={Lx}:{bad}/{len(pos)} ({bad / len(pos):.1%})")
        print(f"   库 {tag} {name:<12} {'  '.join(out)}")

print("\n=== G3-4 换探针种子（= 换正式卡号）跑正式 G0：通过率 ===")
for tag in ("A", "B"):
    bars = libs[tag]
    for name, (strat, params) in strategies.items():
        t0 = time.perf_counter()
        verdicts = []
        for i in range(12):
            g = run_g0(strat, bars, params, probes=100, card_id=f"H-TEST-{name}-{i:02d}")
            verdicts.append((g["passed"], len(g["window_violations"]), len(g["window_sweep_violations"])))
        npass = sum(v[0] for v in verdicts)
        sweep_fail = sum(v[2] > 0 for v in verdicts)
        print(f"   库 {tag} {name:<12} 12 个种子：G0 通过 {npass}/12；其中连续 500 根比对不过的 {sweep_fail} 次；"
              f"窗口探针命中数 {[v[1] for v in verdicts]}（{time.perf_counter() - t0:.0f}s）")

print("\n=== G3-5 编排器的封存判定看不看 G0（库 B、彩排模式、影子台账） ===")
calls = {"n": 0}
orig_eval = proto.evaluate_slot


def eval_flip_g0(slot, bars, spec, costs, spread_model, symbol, **kw):
    out = orig_eval(slot, bars, spec, costs, spread_model, symbol, **kw)
    out["g0"] = {**out["g0"], "passed": False}        # 把每个名额的 G0 都改成"不过"，数字不动
    calls["n"] += 1
    return out


proto.evaluate_slot = eval_flip_g0
try:
    log = []
    summary = runner.run_round1(data_root=store_B_dir, ledger=shadow.ShadowTrialLedger(os.path.join(sb.path, "s.jsonl"),
                                                                                        round_id="R-G3", max_trials=8),
                                sessions_path=str(runner.SESSIONS_PATH), out_path=None, log=log.append,
                                git={"branch": "probe", "commit": "0" * 40, "dirty": False}, mode="rehearsal")
finally:
    proto.evaluate_slot = orig_eval
sealed = summary["decision"]["sealed_routing_spec"]
g0p = {k: v["g0"]["passed"] for k, v in summary["slots"].items()}
check(sealed is not None and all(not p for p in g0p.values()),
      f"所有名额的 G0 都被改成'不过'，封存判定仍然给出 {sealed}（按开发段标准：净收益 > 0 且日夏普差 > 0）；命令正常结束",
      f"G0 通过与否 {g0p}；已用 {summary['ledger']['used']}/{summary['ledger']['budget']}")
finding("问题 G3-5", "封存判定（runner._dev_standard 与 sealed 的选取）不看 G0：G0 不过的路由规格只要净收益 > 0、日夏普差 > 0 就会被封存，"
                    "名额照占、命令照常 rc 0。草案 §9-2 写的是'真实开发段上若 G0 不过，按正式关卡即不封存'——代码里没有这一步，"
                    "'不封存'只会发生在随后的正式 bt gate（G0 是正式关卡）上，那时 8 个名额已经用掉。"
                    "建议：编排器封存前要求本名额 G0 通过（一个条件的事，和草案的说法对齐），把名额留给能过正式 G0 的规格")

sb.remove()
print(f"\nSUMMARY: fail={fail}")
