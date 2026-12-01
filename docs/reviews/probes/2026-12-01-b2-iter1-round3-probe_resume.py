# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_resume.py
# 原名：probe_resume3.py；来源：探针 R3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 R3：续跑 / 重放实测（评审 RR2；评审第 3 项）。

合成库（2019-01 起，5 折）+ 评审临时目录里的临时正式库（经适配层）。本探针记录自己连过的每个 sqlite 路径。
用法（在被评审的工作树根目录）：python -B probe_resume3.py <评审临时目录>
情形：干净跑一遍 → 在 started 之后硬中断（KeyboardInterrupt）→ 续跑；
      在 reached_primary 之后、写 run 之前失败 → 续跑；写了 run、没推进 completed 就被杀 → 续跑；
      全部完成后再跑一遍（重放）；failed 终态；重放不一致；未达主检验的异常 → voided。
每一步核对：台账足迹（占位/阶段、runs、gates、事件）、额度、各名额结果逐项一致。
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
from mt5quant.research.ledger import Ledger  # noqa: E402

sb = Sandbox(tmp_base, "probeR3")
work = sb.path
_sql_log = os.path.join(tmp_base, "paths-probeR3.log")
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
ROUND = "R-R3"
SLOTS = proto.EVALUABLE_SLOTS
CARDS = {s: (f"CR3-{i + 1:02d}", 1) for i, s in enumerate(SLOTS)}
SLOT2 = "route_er035"                      # 评估顺序里的第 2 个名额
print("B2 第三轮评审 — 探针 R3（续跑 / 重放）")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


def quiet(*a, **k):
    pass


store = sb.child("store")
synthetic.write_store(store, synthetic.synth_bars(synthetic.synth_times(start="2019-01-01")),
                      payload=synthetic.synth_spread_payload()[0], watermarks=synthetic.synth_spread_payload()[1])


def new_db(name):
    p = os.path.join(work, name)
    with Ledger(p) as led:
        led.record_round_open(round_id=ROUND, candidates=["C9R3"], trial_budget=8, lockbox_uses_max=1,
                              dsr_trial_scope="rounds_lineage", advance_rule="x", close_rule="x", approved_by="probe",
                              evaluation={"C9R3": {}}, toml_sha256="0" * 64, git_commit="0" * 40)
    return p


def copy_db(src_path, name):
    dst_path = os.path.join(work, name)
    src, dst = sqlite3.connect(src_path), sqlite3.connect(dst_path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    return dst_path


def footprint(db):
    with sqlite3.connect(db) as c:
        has = lambda t: c.execute("select 1 from sqlite_master where name=?", (t,)).fetchone() is not None  # noqa: E731
        res = sorted((r[0][:16], r[1]) for r in c.execute("select trial_key, stage from trial_reservations"))
        runs = sorted((r[0], r[1], r[2]) for r in c.execute(
            "select card_id, card_version, coalesce(json_extract(metrics_json,'$.ok'),-1) from runs"))
        gates = sorted((r[0], r[1], r[2]) for r in c.execute(
            "select r.card_id, g.gate, g.passed from gates g join runs r on r.run_id=g.run_id"))
        ev = sorted((r[0], r[1]) for r in c.execute("select table_name, action from ledger_events")) if has("ledger_events") else []
        rows = {t: int(c.execute(f"select count(*) from {t}").fetchone()[0]) for t in
                ("trial_reservations", "runs", "gates", "ledger_events", "b2_holdout_claims") if has(t)}
    return {"res": res, "runs": runs, "gates": gates, "events": ev, "rows": rows}


def payloads(summary):
    return {k: runner._canonical(v["payload"]) for k, v in summary["slots"].items()}


def first_diff(a, b, path=""):
    """逐项比较的两个 JSON 化结果第一次不同的位置（只报路径与两边的短摘要）。"""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}/{k}（只在一侧）"
            d = first_diff(a[k], b[k], f"{path}/{k}")
            if d:
                return d
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}（长度 {len(a)} vs {len(b)}）"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return None
    if a != b:
        return f"{path}：{str(a)[:60]} vs {str(b)[:60]}"
    return None


def same_results(tag, s, pl_ref, s_ref):
    ok = payloads(s) == pl_ref and s["multiple_testing"] == s_ref["multiple_testing"] and s["decision"] == s_ref["decision"]
    detail = ""
    if not ok:
        parts = []
        for sid in pl_ref:
            d = first_diff(json.loads(pl_ref[sid]), json.loads(payloads(s)[sid]))
            if d:
                parts.append(f"名额 {sid} 的载荷 {d}")
        d = first_diff(s_ref["multiple_testing"], s["multiple_testing"])
        if d:
            parts.append(f"多重检验 {d}")
        d = first_diff(s_ref["decision"], s["decision"])
        if d:
            parts.append(f"封存判定 {d}")
        detail = "；".join(parts)[:600]
    print(f"[{'PASS' if ok else 'FAIL'}] {tag}" + (f" —— {detail}" if detail else ""))
    return ok


def stages(db):
    with sqlite3.connect(db) as c:
        return [r[0] for r in c.execute("select stage from trial_reservations order by reservation_id")]


def run(db, *, crash=None, trial_keys=None):
    """跑一次目标编排（与命令同一入口函数 run_round1，正式台账适配层）。
    crash = {"kind": in_eval | after_eval | before_run | before_completed, "slot": 名额号, "exc": 异常}：只触发一次。"""
    led = OfficialTrialLedger(db, round_id=ROUND)
    orig_eval, orig_rec, orig_adv = proto.evaluate_slot, led.record_run, led.advance
    hit = {"v": False}
    target_key = (trial_keys or {}).get(crash["slot"]) if crash and crash["kind"] == "before_completed" else None

    def eval_patched(slot, bars, spec, costs, spread_model, symbol, **kw):
        if crash and crash["kind"] == "in_eval" and slot.slot_id == crash["slot"] and not hit["v"]:
            hit["v"] = True
            raise crash["exc"]
        out = orig_eval(slot, bars, spec, costs, spread_model, symbol, **kw)
        if crash and crash["kind"] == "after_eval" and slot.slot_id == crash["slot"] and not hit["v"]:
            hit["v"] = True
            raise crash["exc"]
        return out

    def rec_patched(**kw):
        if crash and crash["kind"] == "before_run" and kw.get("card_id") == CARDS[crash["slot"]][0] and not hit["v"]:
            hit["v"] = True
            raise RuntimeError("模拟：写 run 之前磁盘故障")
        return orig_rec(**kw)

    def adv_patched(rid, stage):
        if stage == "completed" and target_key and not hit["v"]:
            row = led._ledger.conn.execute("select trial_key from trial_reservations where reservation_id=?", (rid,)).fetchone()
            if row is not None and row[0] == target_key:
                hit["v"] = True
                raise RuntimeError("模拟：写了 run 之后、推进 completed 之前进程被杀")
        return orig_adv(rid, stage)

    proto.evaluate_slot, led.record_run, led.advance = eval_patched, rec_patched, adv_patched
    try:
        summary = runner.run_round1(data_root=store, ledger=led, sessions_path=str(runner.SESSIONS_PATH), out_path=None,
                                    log=quiet, git={"branch": "probe", "commit": "0" * 40, "dirty": False},
                                    card_map=CARDS, mode="rehearsal")
        res = ("ok", summary)
    except BaseException as e:  # noqa: BLE001 —— KeyboardInterrupt 也要接住
        res = (type(e).__name__, str(e)[:150])
    finally:
        proto.evaluate_slot, led.record_run, led.advance = orig_eval, orig_rec, orig_adv
        led.close()
    if crash:
        assert hit["v"], "崩溃注入没有触发"
    return res


def used_of(db):
    with OfficialTrialLedger(db, round_id=ROUND) as led:
        return led.used()


t0 = time.perf_counter()
print(f"\n=== R3-0 干净跑一遍（合成库 2019-01 起） ===")
dbA = new_db("clean.sqlite")
kind, sA = run(dbA)
check(kind == "ok", "干净跑：正常结束", kind if kind != "ok" else
      f"used {sA['ledger']['used']}/{sA['ledger']['budget']}，封存 {sA['decision']['sealed_routing_spec']}，{sA['elapsed_s']}s")
fpA, plA = footprint(dbA), payloads(sA)
ORDER = list(sA["slots"])                      # 实际评估了哪些名额（封存路径 6 个；首规格不达标时 7 个）
n = len(ORDER)
tks = {s: sA["slots"][s]["payload"]["trial_key"] for s in ORDER}
print(f"   评估的名额：{ORDER}")
check(len(fpA["res"]) == n and fpA["rows"]["runs"] == n and fpA["rows"]["gates"] == 2 * n
      and all(r[1] == "completed" for r in fpA["res"]) and sA["ledger"]["used"] == n,
      f"干净跑的足迹：{n} 个占位全 completed、{n} 条 ok 的 run、{2 * n} 条诊断关卡行（每名额 B2.g0 与 B2.dev_segment），额度 {n}/8",
      str(fpA["rows"]))
check(sA["ledger"]["replayed_slots"] == [] and sA["ledger"]["resumed_slots"] == [], "没有重放、没有续跑")

print(f"\n=== R3-1 在 started 之后硬中断（评估第 2 个名额时 KeyboardInterrupt——不是 Exception，阶段机的 except 接不住）===\n   （{time.perf_counter() - t0:.0f}s）")
dbB = new_db("crash_started.sqlite")
kind, x = run(dbB, crash={"kind": "in_eval", "slot": SLOT2, "exc": KeyboardInterrupt()}, trial_keys=tks)
check(kind == "KeyboardInterrupt" and stages(dbB) == ["completed", "started"] and footprint(dbB)["rows"]["runs"] == 1
      and footprint(dbB)["rows"]["gates"] == 2,
      "中断后的足迹：名额 1 completed（run + 2 条关卡）；名额 2 的占位停在 started，没有 run、没有关卡",
      f"{kind}；占位 {stages(dbB)}；{footprint(dbB)['rows']}")
check(used_of(dbB) == 2, "额度：到达 started 即计——此刻 2/8（崩溃不回收）", str(used_of(dbB)))

print(f"\n=== R3-2 续跑（同一命令再跑一次）===\n   （{time.perf_counter() - t0:.0f}s）")
kind, sB = run(dbB)
check(kind == "ok" and sB["ledger"]["replayed_slots"] == ["no_route"] and sB["ledger"]["resumed_slots"] == [SLOT2],
      "续跑：名额 1 走重放（重算核对、不写行、不占额度），名额 2 从 started 接着算，其余名额新算",
      f"{kind}；重放 {sB['ledger']['replayed_slots'] if kind == 'ok' else x}；续跑 {sB['ledger']['resumed_slots'] if kind == 'ok' else ''}")
fpB = footprint(dbB)
check(fpB == fpA, "续跑后的台账足迹与干净跑逐项相同（占位/阶段、runs、gates、事件、行数）", str(fpB["rows"]))
same_results(f"续跑后的 {n} 个名额结果（台账载荷）、多重检验诊断、封存判定与干净跑逐项相同", sB, plA, sA)
check(sB["ledger"]["used"] == n and sB["ledger"]["remaining"] == 8 - n, f"额度 {n}/8，与干净跑相同", str(sB["ledger"]["used"]))

print(f"\n=== R3-3 在 reached_primary 之后、写 run 之前失败（record_run 抛异常：主指标已算完，阶段已推进到 reached_primary）===\n   （{time.perf_counter() - t0:.0f}s）")
dbC = new_db("crash_reached.sqlite")
kind, x = run(dbC, crash={"kind": "before_run", "slot": SLOT2, "exc": RuntimeError("模拟：主指标算完后落盘失败")}, trial_keys=tks)
check(kind == "RuntimeError" and stages(dbC) == ["completed", "reached_primary"] and footprint(dbC)["rows"]["runs"] == 1,
      "失败后的足迹：名额 2 停在 reached_primary（没有被推成 failed，也没有被 voided）；没有 run",
      f"{kind}：{x}；占位 {stages(dbC)}")
check(used_of(dbC) == 2, "额度：到达主检验即计，崩溃不回收——2/8", str(used_of(dbC)))
dbF = copy_db(dbC, "failed.sqlite")          # 留给 R3-6：此刻名额 2 停在 reached_primary
kind, sC = run(dbC)
check(kind == "ok" and sC["ledger"]["resumed_slots"] == [SLOT2],
      "续跑：名额 2 从 reached_primary 接着算——重算后补落 run 与关卡、推进 completed",
      f"{kind}；续跑 {sC['ledger']['resumed_slots'] if kind == 'ok' else x}")
check(footprint(dbC) == fpA, "续跑后的台账足迹与干净跑逐项相同", str(footprint(dbC)["rows"]))
same_results("续跑后的各名额结果与干净跑逐项相同", sC, plA, sA)

print(f"\n=== R3-4 写了 run 之后、推进 completed 之前进程被杀 ===\n   （{time.perf_counter() - t0:.0f}s）")
dbD = new_db("crash_after_run.sqlite")
kind, x = run(dbD, crash={"kind": "before_completed", "slot": SLOT2, "exc": RuntimeError("x")}, trial_keys=tks)
fD = footprint(dbD)
check(kind == "RuntimeError" and stages(dbD) == ["completed", "reached_primary"] and fD["rows"]["runs"] == 2 and fD["rows"]["gates"] == 4,
      "被杀后的足迹：名额 2 的 run 与 2 条关卡已写、占位仍是 reached_primary",
      f"{kind}：{x}；占位 {stages(dbD)}；{fD['rows']}")
kind, sD = run(dbD)
check(kind == "ok" and sD["ledger"]["resumed_slots"] == [SLOT2], "续跑：名额 2 从 reached_primary 接着算",
      f"{kind}；续跑 {sD['ledger']['resumed_slots'] if kind == 'ok' else x}")
check(footprint(dbD) == fpA,
      "续跑后：没有重复的 run / 关卡（has_run 为真 → 只核对不重写），足迹与干净跑逐项相同", str(footprint(dbD)["rows"]))
same_results("续跑后的各名额结果与干净跑逐项相同", sD, plA, sA)

print(f"\n=== R3-5 全部完成后再跑一遍（重放）===\n   （{time.perf_counter() - t0:.0f}s）")
kind, sE = run(dbA)
check(kind == "ok" and sorted(sE["ledger"]["replayed_slots"]) == sorted(ORDER) and sE["ledger"]["resumed_slots"] == [],
      f"重放：{n} 个名额全部'重放核对一致'，没有续跑", f"{kind}；重放 {sorted(sE['ledger']['replayed_slots']) if kind == 'ok' else x}")
check(footprint(dbA) == fpA, "重放后的台账足迹与干净跑完全相同（没有新行、没有新占位）")
same_results("重放后的结果逐项相同", sE, plA, sA)
check(sE["ledger"]["used"] == n, "额度不变", str(sE["ledger"]["used"]))

print(f"\n=== R3-6 failed 是终态 ===\n   （{time.perf_counter() - t0:.0f}s）")
with OfficialTrialLedger(dbF, round_id=ROUND) as led:
    rid = int(led.reservation(tks[SLOT2])["reservation_id"])
    led.advance(rid, "failed")           # 人工裁决：把停在 reached_primary 的同身份试次标成 failed
fp_before = footprint(dbF)
kind, x = run(dbF)
check(kind == "ProtocolError" and "failed" in x and footprint(dbF) == fp_before,
      "再跑：名额 2 的同身份试次已是 failed → ProtocolError（按预注册停止规则不得重跑）；台账没有被动过",
      f"{kind}：{x}")
check(used_of(dbF) == 2, "额度：failed 仍计——2/8（主检验后失败不回收）", str(used_of(dbF)))
with OfficialTrialLedger(dbF, round_id=ROUND) as led:
    k2 = "ok"
    try:
        led.advance(rid, "completed")
    except ValueError as e:
        k2 = f"ValueError: {str(e)[:60]}"
check(k2.startswith("ValueError"), "终态再改也被阶段机拒绝（failed → completed）", k2)

print(f"\n=== R3-7 重放不一致 ===\n   （{time.perf_counter() - t0:.0f}s）")
dbG = copy_db(dbA, "tampered.sqlite")
with sqlite3.connect(dbG) as c:
    row = c.execute("select run_id, metrics_json from runs where card_id=?", (CARDS["no_route"][0],)).fetchone()
    doc = json.loads(row[1])
    doc["metrics"]["oos"]["total_return"] = float(doc["metrics"]["oos"]["total_return"]) + 0.01      # 篡改一个数
    c.execute("update runs set metrics_json=? where run_id=?", (json.dumps(doc, ensure_ascii=False), row[0]))
fp_before = footprint(dbG)
kind, x = run(dbG)
check(kind == "ProtocolError" and "不一致" in x and footprint(dbG) == fp_before,
      "把台账里名额 1 的一个数改掉再跑：重算结果与存的不一致 → ProtocolError（REPLAY_MISMATCH）；台账没有被'顺手改回去'",
      f"{kind}：{x}")

print(f"\n=== R3-8 未达主检验的异常 → voided（名额释放）===\n   （{time.perf_counter() - t0:.0f}s）")
dbH = new_db("voided.sqlite")
kind, x = run(dbH, crash={"kind": "in_eval", "slot": SLOT2, "exc": ValueError("模拟：评估中出错（未达主检验）")}, trial_keys=tks)
check(kind == "ValueError" and stages(dbH) == ["completed", "voided"],
      "评估名额 2 时抛普通异常：占位被标 voided（未达主检验的取消释放名额）", f"{kind}；占位 {stages(dbH)}")
check(used_of(dbH) == 1, "额度：voided 不计——1/8", str(used_of(dbH)))
kind, sH = run(dbH)
check(kind == "ok" and SLOT2 not in sH["ledger"]["resumed_slots"] and sH["ledger"]["replayed_slots"] == ["no_route"],
      "再跑：voided 的名额当作新试次重做（不计入续跑），名额 1 重放", f"{kind}")
fpH = footprint(dbH)
check(sorted(r[1] for r in fpH["res"]) == sorted(r[1] for r in fpA["res"]) and fpH["runs"] == fpA["runs"]
      and fpH["gates"] == fpA["gates"] and fpH["rows"] == fpA["rows"],
      f"重做后：{n} 个占位都 completed、足迹与干净跑逐项相同（voided 那一行被原样复用，没有多出占位）", str(fpH["rows"]))
same_results("重做后的各名额结果与干净跑逐项相同", sH, plA, sA)

sb.remove()
print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - t0:.0f}s）")
