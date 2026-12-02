# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：probe_runner.py
# 原名：probe_runner4.py；来源：探针 R4 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第四轮评审——探针 R4：TR1 / TR2 / 裁决六 A 节"续跑补关卡"——用**真实评估**（不替身）在合成库 + 临时正式库上实测。
本探针记录自己连过的每个 sqlite 路径。用法（在被评审的工作树根目录）：python -B -u probe_runner4.py <评审临时目录>
S0 干净跑（库 B，9 折）→ S1 重放：N / DSR / 既往暴露逐项相同、关卡仍是 3 条/run、没有新行；
S2 候选 G0 不过 → 不封存、不递补、其余名额照评估；S3 对照 G0 不过 → 整轮停止；S4 彩排强制全槽 + 候选 G0 不过；
S6 库 A 2019 起（5 折，首规格经济标准不过 → 7 个名额）干净跑作参照；
S5 四种中断（评估中 KeyboardInterrupt、第一条关卡前、第二条关卡前、诊断关卡前）→ 续跑/重放：关卡补齐、无新 run、N 相同。
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp_base = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
from mt5quant.research.iterate import data, round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate import official as off  # noqa: E402
from mt5quant.research.iterate.official import DIAG_GATE, OfficialTrialLedger  # noqa: E402
from mt5quant.research.ledger import Ledger  # noqa: E402

sb = Sandbox(tmp_base, "probeR4")
work = sb.path
_sql_log = os.path.join(tmp_base, "paths-probeR4.log")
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
ROUND = "R-R4"
CARDS = {s: (f"CR4-{i + 1:02d}", 1) for i, s in enumerate(proto.EVALUABLE_SLOTS)}
print("B2 第四轮评审 — 探针 R4（TR1 / TR2 / 续跑补关卡，真实评估）")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


quiet = lambda *a, **k: None  # noqa: E731
storeB = synthetic.make_synthetic_store(sb.child("storeB"), regimed=True)
store19 = sb.child("store19")
synthetic.write_store(store19, synthetic.synth_bars(synthetic.synth_times(start="2019-01-01")),
                      payload=synthetic.synth_spread_payload()[0], watermarks=synthetic.synth_spread_payload()[1])


def new_db(name):
    p = os.path.join(work, name)
    with Ledger(p) as led:
        led.record_round_open(round_id=ROUND, candidates=["C9R4"], trial_budget=8, lockbox_uses_max=1,
                              dsr_trial_scope="rounds_lineage", advance_rule="x", close_rule="x", approved_by="probe",
                              evaluation={"C9R4": {}}, toml_sha256="0" * 64, git_commit="0" * 40)
    return p


def footprint(db):
    with sqlite3.connect(db) as c:
        res = sorted((r[0][:16], r[1]) for r in c.execute("select trial_key, stage from trial_reservations"))
        runs = sorted((r[0], r[1]) for r in c.execute("select card_id, coalesce(json_extract(metrics_json,'$.ok'),-1) from runs"))
        gates = sorted((r[0], r[1]) for r in c.execute("select r.card_id, g.gate from gates g join runs r on r.run_id=g.run_id"))
        per_run = sorted((r[0], r[1]) for r in c.execute("select run_id, count(*) from gates group by run_id"))
    return {"res": res, "runs": runs, "gates": gates, "per_run": per_run,
            "n_res": len(res), "n_runs": len(runs), "n_gates": len(gates)}


def key(s):
    """续跑 / 重放应当逐项相同的部分：既往暴露（去掉'开始时本轮已有多少 run'这个合法会变的计数）、各名额诊断、封存。"""
    pe = {k: v for k, v in s["prior_exposure"].items() if k != "this_round_dedup_runs_at_start"}
    diag = {k: (v["diagnostic"]["dsr_v0"], v["diagnostic"]["dsr_v0_conservative_n"], v["diagnostic"]["n_trials"],
                v["diagnostic"]["n_trials_conservative"], v["diagnostic"]["formal_primary_n_outside_round"]) for k, v in s["slots"].items()}
    return {"pe": pe, "diag": diag, "sealed": s["decision"]["sealed_routing_spec"], "mt": s["multiple_testing"],
            "mt_cons": s["multiple_testing_conservative_n"]}


def run(db, store, *, crash=None, flip_g0=(), rehearse_all=False, mode="rehearsal"):
    led = OfficialTrialLedger(db, round_id=ROUND)
    orig_eval, orig_gate, orig_g0 = proto.evaluate_slot, off.OfficialTrialLedger.record_gate, proto.run_g0
    hit = {"n": 0}

    def eval_patched(slot, bars, spec, costs, spread_model, symbol, **kw):
        if crash and crash["kind"] == "in_eval" and slot.slot_id == crash["slot"] and not hit["n"]:
            hit["n"] = 1
            raise KeyboardInterrupt()
        return orig_eval(slot, bars, spec, costs, spread_model, symbol, **kw)

    def gate_patched(self, run_id, gate, passed, details):
        if crash and crash["kind"] == "before_gate_n":
            hit["n"] += 1
            if hit["n"] == crash["n"]:
                raise RuntimeError(f"模拟：第 {crash['n']} 条关卡写入前进程被杀")
        if crash and crash["kind"] == "before_diag_gate" and gate == DIAG_GATE and not hit["n"]:
            hit["n"] = 1
            raise RuntimeError("模拟：诊断关卡写入前进程被杀")
        return orig_gate(self, run_id, gate, passed, details)

    def g0_patched(strategy, bars, params, **kw):
        g = orig_g0(strategy, bars, params, **kw)
        if kw.get("card_id") in flip_g0:
            g = {**g, "passed": False}
        return g

    proto.evaluate_slot, off.OfficialTrialLedger.record_gate, proto.run_g0 = eval_patched, gate_patched, g0_patched
    t0 = time.perf_counter()
    try:
        try:
            s = runner.run_round1(data_root=store, ledger=led, sessions_path=str(runner.SESSIONS_PATH), out_path=None, log=quiet,
                                  git={"branch": "probe", "commit": "0" * 40, "dirty": False}, card_map=CARDS, mode=mode,
                                  rehearse_all=rehearse_all, allow_official_in_rehearsal=True)
            res = ("ok", s)
        except BaseException as e:  # noqa: BLE001
            res = (type(e).__name__, str(e)[:160])
    finally:
        proto.evaluate_slot, off.OfficialTrialLedger.record_gate, proto.run_g0 = orig_eval, orig_gate, orig_g0
        led.close()
    if crash:
        assert hit["n"], "崩溃注入没有触发"
    return res, round(time.perf_counter() - t0)


T0 = time.perf_counter()
print(f"\n=== S0 / S1 库 B：干净跑 → 重放（TR2） ===")
db0 = new_db("b_clean.sqlite")
(kind, s0), secs = run(db0, storeB)
check(kind == "ok", "S0 干净跑", f"used {s0['ledger']['used']}/8，封存 {s0['decision']['sealed_routing_spec']}，{secs}s" if kind == "ok" else str(s0))
fp0 = footprint(db0)
k0 = key(s0)
n0 = s0["prior_exposure"]["formal_primary_n_outside_round"]["n"]
check(n0 == 0 and s0["prior_exposure"]["n_trials_for_dsr"] == 74 + fp0["n_runs"]
      and s0["prior_exposure"]["n_trials_for_dsr_conservative"] == 296 + fp0["n_runs"],
      "S0 的 N：起点 0（本轮自己的 run 不计），主口径 74 + 已用、保守口径 296 + 已用",
      f"N 主 {s0['prior_exposure']['n_trials_for_dsr']} / 保守 {s0['prior_exposure']['n_trials_for_dsr_conservative']}；本轮已有 run {s0['prior_exposure']['this_round_dedup_runs_at_start']}")
check(all(c == 3 for _, c in fp0["per_run"]) and len(fp0["per_run"]) == fp0["n_runs"],
      f"S0 的关卡：每条 run 三条（B2.g0、B2.dev_segment、B2.diagnostics），共 {fp0['n_gates']} 条", str(fp0["per_run"]))
(kind, s1), secs = run(db0, storeB)
check(kind == "ok" and sorted(s1["ledger"]["replayed_slots"]) == sorted(s0["slots"]) and not s1["ledger"]["resumed_slots"],
      "S1 重放：全部名额重放核对一致、没有续跑", f"{secs}s")
check(key(s1) == k0 and s1["prior_exposure"]["this_round_dedup_runs_at_start"] == fp0["n_runs"],
      "S1 的 N、两个 N 下的 DSR、多重检验、封存与 S0 逐项相同（上一轮 TR2：此前重放会多算本轮的 run）")
check(footprint(db0) == fp0, "S1 之后台账足迹完全不变（没有新行、没有新占位、关卡数不变）")

print(f"\n=== S2 候选 G0 不过（TR1）===\n   （{time.perf_counter() - T0:.0f}s）")
db2 = new_db("b_cand_g0.sqlite")
(kind, s2), secs = run(db2, storeB, flip_g0={"route_er035"})
check(kind == "ok" and s2["decision"]["sealed_routing_spec"] is None and not s2["decision"]["improvement_evaluated"]
      and s2["decision"]["stopped"]["reason"] == "g0_failed:route_er035" and s2["ledger"]["used"] == 6,
      "S2 候选 route_er035 的 G0 不过（数字不动，它在库 B 上经济标准本可通过）→ 不封存、不评估 0.50、停止原因记录在案；名额 6/8",
      f"封存 {s2['decision']['sealed_routing_spec'] if kind == 'ok' else s2}；评估了 {sorted(s2['slots']) if kind == 'ok' else ''}")
d2 = s2["slots"]["route_er035"]["diagnostic"] if kind == "ok" else {}
check(d2.get("dev_standard", {}).get("net_return_positive") and d2.get("dev_standard", {}).get("g0_passed") is False
      and d2.get("dev_standard", {}).get("passed") is False,
      "S2 候选的开发段标准：净收益 > 0 为真、G0 通过为假 → 不达标（上一轮 TR1：此前照样封存）", str(d2.get("dev_standard")))

print(f"\n=== S3 对照 G0 不过（TR1）===\n   （{time.perf_counter() - T0:.0f}s）")
db3 = new_db("b_ctrl_g0.sqlite")
(kind, s3), secs = run(db3, storeB, flip_g0={"no_route"})
check(kind == "ok" and sorted(s3["slots"]) == ["no_route"] and s3["decision"]["stopped"]["reason"] == "g0_failed:no_route"
      and s3["ledger"]["used"] == 1 and s3["decision"]["sealed_routing_spec"] is None,
      "S3 无路由对照的 G0 不过 → 整轮停止：只评估了对照（名额 1/8），不评估候选、不递补、不封存",
      f"{secs}s；评估了 {sorted(s3['slots']) if kind == 'ok' else s3}")

print(f"\n=== S4 彩排强制全槽 + 候选 G0 不过 ===\n   （{time.perf_counter() - T0:.0f}s）")
db4 = new_db("b_force.sqlite")
(kind, s4), secs = run(db4, storeB, flip_g0={"route_er035"}, rehearse_all=True)
sealed4 = s4["decision"]["sealed_routing_spec"] if kind == "ok" else None
print(f"   强制全槽（只在彩排允许）下评估了 {sorted(s4['slots']) if kind == 'ok' else s4}；封存 {sealed4}；used {s4['ledger']['used'] if kind == 'ok' else ''}")
if sealed4 == "route_er050":
    finding("问题 S4", "彩排强制全槽下，首规格 G0 不过、改进规格（0.50）经济标准与 G0 都过 → 封存判定给出 route_er050。真实入口拒绝强制全槽，"
                       "正式路径不会出现；但裁决六 B1 写的是'正式 G0 失败也不得递补 0.50'，彩排报告的'封存'列会出现递补，与规则的字面不一致。"
                       "建议封存循环在 stopped.reason 以 g0_failed 开头时直接不封存（彩排与正式同一规则）")
else:
    check(sealed4 is None, "S4 强制全槽下首规格 G0 不过 → 不封存（包括不递补 0.50）", f"封存 {sealed4}")

print(f"\n=== S6 库 A 2019 起：干净跑（参照）===\n   （{time.perf_counter() - T0:.0f}s）")
db6 = new_db("a19_clean.sqlite")
(kind, s6), secs = run(db6, store19)
check(kind == "ok", "S6 干净跑", f"used {s6['ledger']['used']}/8，封存 {s6['decision']['sealed_routing_spec']}，评估 {sorted(s6['slots'])}，{secs}s" if kind == "ok" else str(s6))
fp6, k6 = footprint(db6), key(s6)
n_slots = len(s6["slots"])

print(f"\n=== S5 四种中断 → 续跑 / 重放（裁决六 A 节）===\n   （{time.perf_counter() - T0:.0f}s）")
# (a) 评估名额 2 时 KeyboardInterrupt
dba = new_db("a19_eval.sqlite")
(kind, x), _ = run(dba, store19, crash={"kind": "in_eval", "slot": "route_er035"})
fa = footprint(dba)
check(kind == "KeyboardInterrupt" and sorted(r[1] for r in fa["res"]) == ["completed", "started"] and fa["n_runs"] == 1,
      "(a) 评估中硬中断：名额 1 completed（run + 关卡），名额 2 停在 started", f"{kind}；占位 {[r[1] for r in fa['res']]}；run {fa['n_runs']}")
(kind, sa), _ = run(dba, store19)
check(kind == "ok" and sa["ledger"]["resumed_slots"] == ["route_er035"] and sa["ledger"]["replayed_slots"] == ["no_route"]
      and footprint(dba) == fp6 and key(sa) == k6,
      "(a) 续跑：名额 1 重放、名额 2 从 started 接着算；足迹与干净跑逐项相同；N / DSR 与干净跑相同",
      f"{kind}；续跑 {sa['ledger']['resumed_slots'] if kind == 'ok' else sa}；N 主 {sa['prior_exposure']['n_trials_for_dsr'] if kind == 'ok' else ''}")
# (b) 第一条诊断关卡写入前
dbb = new_db("a19_gate1.sqlite")
(kind, x), _ = run(dbb, store19, crash={"kind": "before_gate_n", "n": 1})
fb = footprint(dbb)
check(kind == "RuntimeError" and fb["n_runs"] == 1 and fb["n_gates"] == 0 and [r[1] for r in fb["res"]] == ["reached_primary"],
      "(b) 成功 run 落盘后、第一条诊断关卡写入前被杀：run 1 条、关卡 0 条、占位停在 reached_primary", f"{kind}；{fb['n_runs']} run / {fb['n_gates']} 关卡")
(kind, sb_), _ = run(dbb, store19)
check(kind == "ok" and sb_["ledger"]["resumed_slots"] == ["no_route"] and footprint(dbb) == fp6 and key(sb_) == k6,
      "(b) 续跑：补齐缺的关卡、不新增 run、不占新名额；足迹与 N / DSR 与干净跑相同",
      f"{kind}；续跑 {sb_['ledger']['resumed_slots'] if kind == 'ok' else sb_}；每 run 关卡 {footprint(dbb)['per_run'][:2] if kind == 'ok' else ''}")
# (c) 第二条诊断关卡写入前
dbc = new_db("a19_gate2.sqlite")
(kind, x), _ = run(dbc, store19, crash={"kind": "before_gate_n", "n": 2})
fc = footprint(dbc)
check(kind == "RuntimeError" and fc["n_runs"] == 1 and fc["n_gates"] == 1 and fc["gates"][0][1] == "B2.g0"
      and [r[1] for r in fc["res"]] == ["reached_primary"],
      "(c) 第一条关卡（B2.g0）写了、第二条（B2.dev_segment）写入前被杀：run 1 条、关卡 1 条、占位停在 reached_primary", f"{kind}；{fc['gates'][:2]}")
(kind, sc), _ = run(dbc, store19)
check(kind == "ok" and sc["ledger"]["resumed_slots"] == ["no_route"] and footprint(dbc) == fp6 and key(sc) == k6,
      "(c) 续跑：只补缺的那一条（已有的不重写），不新增 run；足迹与 N / DSR 与干净跑相同",
      f"{kind}；续跑 {sc['ledger']['resumed_slots'] if kind == 'ok' else sc}")
# (d) 诊断关卡写入前（所有名额已 completed）
dbd = new_db("a19_diag.sqlite")
(kind, x), _ = run(dbd, store19, crash={"kind": "before_diag_gate"})
fd = footprint(dbd)
check(kind == "RuntimeError" and fd["n_runs"] == n_slots and fd["n_gates"] == 2 * n_slots
      and all(r[1] == "completed" for r in fd["res"]),
      "(d) 全部名额 completed、run 与两条诊断关卡都在，诊断关卡（B2.diagnostics）写入前被杀", f"{kind}；run {fd['n_runs']} / 关卡 {fd['n_gates']}")
(kind, sd), _ = run(dbd, store19)
check(kind == "ok" and not sd["ledger"]["resumed_slots"] and len(sd["ledger"]["replayed_slots"]) == n_slots and footprint(dbd) == fp6 and key(sd) == k6,
      "(d) 重放：全部名额重放核对一致，补写诊断关卡，不新增 run / 占位；足迹与 N / DSR 与干净跑相同",
      f"{kind}；每 run 关卡 {sorted(set(c for _, c in footprint(dbd)['per_run'])) if kind == 'ok' else sd}")

print(f"\n=== S7 两遍之间正式 N 变了 → 重放拒绝（TR2）===\n   （{time.perf_counter() - T0:.0f}s）")
with Ledger(db6) as led:
    led.record_round_open(round_id="R-LATER", candidates=["C"], trial_budget=8, lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
                          advance_rule="x", close_rule="x", approved_by="probe", evaluation={"C": {}}, toml_sha256="0" * 64, git_commit="1" * 40)
    led.record_run(card_id="C-LATER-1", card_version=1, strategy="m:C", params={"i": 1}, symbol="XAUUSD", timeframe="H1",
                   data_first="2019-01-01T00:00:00", data_last="2023-10-23T23:00:00", data_sha256="v2:abc", engine_version="A-1.7",
                   cost_model_version="spread-only", gates_hash="g" * 64, metrics={"ok": True}, strategy_sha="s" * 64,
                   round_id="R-LATER", round_trial_budget=None)
with OfficialTrialLedger(db6, round_id=ROUND) as led:
    n_out = led.primary_n_outside_round()["n"]
(kind, x), _ = run(db6, store19)
check(n_out == 1 and kind == "ProtocolError" and "诊断" in x,
      "S7 另一轮落了一条研究 run → 起点从 0 变 1 → 重算的诊断与台账里存的不一致 → ProtocolError（拒绝）", f"起点 {n_out}；{kind}：{x if kind != 'ok' else ''}")

sb.remove()
print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - T0:.0f}s）")
