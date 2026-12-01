# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_resume_b.py
# 原名：probe_resume3b.py；来源：探针 R3b 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 R3b：续跑 / 重放的两点补充（R3 的后续）。

合成库（2019-01 起，5 折）+ 评审临时目录里的临时正式库。记录自己连过的每个 sqlite 路径。
用法（在被评审的工作树根目录）：python -B probe_resume3b.py <评审临时目录>
1. 重放不一致：让重算结果与台账里存的差一点（改重算，不改台账）→ 必须 ProtocolError，台账不动；
   对照：直接改台账里的 run 行 → 正式台账的哈希链先拦下（LedgerTamperedError）；
2. 多重检验诊断的 N：干净跑、重放两种情形下 n_trials 是否相同（n0 是否把本轮已落库的 run 又算了一遍）。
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
from mt5quant.research.iterate import round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate.official import OfficialTrialLedger  # noqa: E402
from mt5quant.research.ledger import Ledger, LedgerTamperedError  # noqa: E402

sb = Sandbox(tmp_base, "probeR3b")
work = sb.path
fail = 0
ROUND = "R-R3B"
CARDS = {s: (f"CR3B-{i + 1:02d}", 1) for i, s in enumerate(proto.EVALUABLE_SLOTS)}
print("B2 第三轮评审 — 探针 R3b（续跑 / 重放补充）")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


store = sb.child("store")
synthetic.write_store(store, synthetic.synth_bars(synthetic.synth_times(start="2019-01-01")),
                      payload=synthetic.synth_spread_payload()[0], watermarks=synthetic.synth_spread_payload()[1])
db = os.path.join(work, "official.sqlite")
with Ledger(db) as led:
    led.record_round_open(round_id=ROUND, candidates=["C9R3B"], trial_budget=8, lockbox_uses_max=1,
                          dsr_trial_scope="rounds_lineage", advance_rule="x", close_rule="x", approved_by="probe",
                          evaluation={"C9R3B": {}}, toml_sha256="0" * 64, git_commit="0" * 40)


def footprint(path):
    with sqlite3.connect(path) as c:
        res = sorted((r[0][:16], r[1]) for r in c.execute("select trial_key, stage from trial_reservations"))
        runs = sorted((r[0], r[2]) for r in c.execute("select card_id, metrics_json, coalesce(json_extract(metrics_json,'$.ok'),-1) from runs"))
        gates = int(c.execute("select count(*) from gates").fetchone()[0])
    return {"res": res, "runs": runs, "gates": gates}


def run(path, *, patch=None):
    led = OfficialTrialLedger(path, round_id=ROUND)
    orig = proto.evaluate_slot

    def patched(slot, bars, spec, costs, spread_model, symbol, **kw):
        out = orig(slot, bars, spec, costs, spread_model, symbol, **kw)
        return patch(slot, out) if patch else out

    if patch:
        proto.evaluate_slot = patched
    try:
        try:
            s = runner.run_round1(data_root=store, ledger=led, sessions_path=str(runner.SESSIONS_PATH), out_path=None,
                                  log=lambda *a, **k: None, git={"branch": "probe", "commit": "0" * 40, "dirty": False},
                                  card_map=CARDS, mode="rehearsal")
            res = ("ok", s)
        except BaseException as e:  # noqa: BLE001
            res = (type(e).__name__, str(e)[:160])
    finally:
        proto.evaluate_slot = orig
        led.close()
    return res


t0 = time.perf_counter()
kind, sA = run(db)
check(kind == "ok", "干净跑：正常结束", f"used {sA['ledger']['used']}/8，{sA['elapsed_s']}s" if kind == "ok" else str(sA))
fpA = footprint(db)
nA = sA["prior_exposure"]["n_trials_for_dsr"]
n0A = sA["prior_exposure"]["formal_primary_n_at_start"]
dsrA = {k: v["diagnostic"]["dsr_v0"] for k, v in sA["slots"].items()}

print(f"\n=== R3b-1 多重检验诊断的 N：干净跑 vs 重放（同一库、同一命令再跑一次）===\n   （{time.perf_counter() - t0:.0f}s）")
kind, sE = run(db)
check(kind == "ok" and sorted(sE["ledger"]["replayed_slots"]) == sorted(sA["slots"]) and footprint(db) == fpA,
      "重放：全部名额重放核对一致，台账足迹不变", f"{kind}；重放 {sorted(sE['ledger']['replayed_slots']) if kind == 'ok' else sE}")
nE, n0E = sE["prior_exposure"]["n_trials_for_dsr"], sE["prior_exposure"]["formal_primary_n_at_start"]
nEc = sE["prior_exposure"]["n_trials_for_dsr_conservative"]
nAc = sA["prior_exposure"]["n_trials_for_dsr_conservative"]
print(f"   干净跑：起点 n0 = {n0A}，N 主口径 = {nA}，保守口径 = {nAc}；重放：起点 n0 = {n0E}，N 主口径 = {nE}，保守口径 = {nEc}；used 两遍都是 {sA['ledger']['used']}")
check(nA != nE and n0E - n0A == len(sA["slots"]) and nE - nA == len(sA["slots"]),
      "同一条命令、同一本台账：重放那遍的 N 比干净跑多了'本轮已落库的 run 数'——n0（正式主检验 N 起点）在重放时读到了本轮自己的 run，"
      "而 used 又把同一批名额计了一遍", f"ΔN = {nE - nA}（名额数 {len(sA['slots'])}）")
def _d(x):
    return x.get("probability") if isinstance(x, dict) else x


finding("问题 R3b-1", f"多重检验诊断的 N 在续跑 / 重放后被重复计入：runner 开头取 n0 = ledger.primary_n()（正式台账里已开轮次内的研究 run 去重数，"
                     f"含本轮已落库的 run），结尾再加 ledger.used()（本轮非 voided 的占位数）。干净跑 n0 = {n0A}；重放 n0 = {n0E}。"
                     f"于是标 V3 的 DSR 诊断在同一条命令的干净跑 / 续跑 / 重放三种情形下 N 不同（{nA} vs {nE}），"
                     f"DSR 逐名额 {', '.join(f'{k}: {_d(dsrA[k]):.4f}→{_d(sE['slots'][k]['diagnostic']['dsr_v0']):.4f}' for k in list(dsrA)[:3])}…"
                     f"（方向偏保守：N 大 → DSR 小）。台账载荷不受影响（N 不进载荷）；但汇总 JSON 里的 n_trials_for_dsr、"
                     f"formal_primary_n_at_start 与各名额 diagnostic 在续跑 / 重放后与干净跑不一致。"
                     f"修法：n0 减去本轮自己的研究 run（或首轮把起点写进台账、以后各遍读回），并加一条'干净跑 / 续跑 / 重放的 N 相同'的测试")

print(f"\n=== R3b-2 重放不一致：改重算 vs 改台账 ===\n   （{time.perf_counter() - t0:.0f}s）")


def bump(slot, out):
    if slot.slot_id == "no_route":
        out["oos"]["total_return"] = float(out["oos"]["total_return"]) + 1e-6      # 重算多出一丁点（台账不动）
    return out


fp_before = footprint(db)
kind, x = run(db, patch=bump)
check(kind == "ProtocolError" and "不一致" in x and footprint(db) == fp_before,
      "重算结果与台账里存的不一致（名额 1 的净收益多 1e-6）→ ProtocolError（REPLAY_MISMATCH）；台账没有被动",
      f"{kind}：{x if kind != 'ok' else ''}")
db2 = os.path.join(work, "tampered.sqlite")
src, dst = sqlite3.connect(db), sqlite3.connect(db2)
with dst:
    src.backup(dst)
src.close()
dst.close()
with sqlite3.connect(db2) as c:
    row = c.execute("select run_id, metrics_json from runs where card_id=?", (CARDS["no_route"][0],)).fetchone()
    doc = json.loads(row[1])
    doc["metrics"]["oos"]["total_return"] = float(doc["metrics"]["oos"]["total_return"]) + 0.01
    c.execute("update runs set metrics_json=? where run_id=?", (json.dumps(doc, ensure_ascii=False), row[0]))
kind, x = run(db2)
check(kind == "LedgerTamperedError" and "哈希链" in x,
      "对照——直接改台账里的 run 行：正式台账的哈希链在下一次写入前就拦下（LedgerTamperedError），轮不到重放核对",
      f"{kind}：{str(x)[:100] if kind != 'ok' else ''}")

sb.remove()
print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - t0:.0f}s）")
