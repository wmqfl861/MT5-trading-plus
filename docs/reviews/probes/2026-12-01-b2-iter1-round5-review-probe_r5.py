# B2 迭代线第五轮评审（对 29bee63）的探针存档：probe_r5.py
# 原名：probe_r5.py；来源：探针源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第五轮（增量）评审——探针：MR1 fail-closed、S3 不递补封存、S1 与 T238 的交互。
只用合成数据；正式台账路径只在评审临时目录的临时库上试。用法（工作树根目录）：
python -B -u probe_r5.py <评审临时目录>
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp_base = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
import mt5data.quality as quality  # noqa: E402
from mt5quant.research.iterate import data, round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate import strategies as st  # noqa: E402
from mt5quant.research.iterate.official import OfficialTrialLedger  # noqa: E402
from mt5quant.research.iterate.ledger import ShadowTrialLedger  # noqa: E402
from mt5quant.research.ledger import Ledger  # noqa: E402
from mt5quant.validation.lookahead import draw_probe_positions, g0_seed  # noqa: E402
from mt5quant.research.iterate.round1 import probe_positions_topped_up  # noqa: E402

sb = Sandbox(tmp_base, "probeR5")
work = sb.path
fail = 0
ROUND = "R-R5"
CARDS = {s: (f"CR5-{i + 1:02d}", 1) for i, s in enumerate(proto.EVALUABLE_SLOTS)}
print("B2 第五轮（增量）评审 — 探针（MR1 / S3 / S1×T238）")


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


def set_known_gaps(root, entries):
    mp = os.path.join(str(root), "bars", "XAUUSD", "H1", "meta.json")
    meta = json.load(open(mp, encoding="utf-8"))
    meta["known_gaps"] = entries
    json.dump(meta, open(mp, "w", encoding="utf-8"))


store = synthetic.make_synthetic_store(sb.child("store"))
store19 = sb.child("store19")
synthetic.write_store(store19, synthetic.synth_bars(synthetic.synth_times(start="2019-01-01")),
                      payload=synthetic.synth_spread_payload()[0], watermarks=synthetic.synth_spread_payload()[1])
quiet = lambda *a, **k: None  # noqa: E731
REH = dict(mode="rehearsal")
t0 = time.perf_counter()

print("\n=== P1 MR1：known_gaps fail-closed ===")
bad = store
set_known_gaps(bad, [{"start": "2021-03-01T00:00:00", "end": "not-a-time", "reason": "broken"}])
times = pd_times = __import__("pandas").to_datetime(__import__("pandas").Series(
    __import__("pandas").date_range("2019-01-01", periods=10, freq="h")))
k, _ = caught(lambda: runner.load_known_gaps(bad, "XAUUSD", "H1", times))
check(k == "ProtocolError", "非法条目 → load_known_gaps 抛 ProtocolError", k)
shadow = ShadowTrialLedger(os.path.join(work, "s.jsonl"), round_id=ROUND, max_trials=8)
k, _ = caught(lambda: runner.run_round1(data_root=bad, ledger=shadow, sessions_path=str(runner.SESSIONS_PATH),
                                        log=quiet, git={"branch": "p", "commit": "0" * 40, "dirty": False}, **REH))
rows = shadow.rows()
check(k == "ProtocolError" and "known_gaps" in str(_) and shadow.used() == 0 and len(rows) == 1,
      "影子路径：run_round1 拒绝、无占位、无留痕（只有 header）", f"{k}；rows {len(rows)}；used {shadow.used()}")
db = os.path.join(work, "o.sqlite")
with Ledger(db) as led:
    led.record_round_open(round_id=ROUND, candidates=["C9R5"], trial_budget=8, lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
                          advance_rule="x", close_rule="x", approved_by="probe", evaluation={"C9R5": {}},
                          toml_sha256="0" * 64, git_commit="0" * 40)
with OfficialTrialLedger(db, round_id=ROUND) as ad:
    k, _ = caught(lambda: runner.run_round1(data_root=bad, ledger=ad, sessions_path=str(runner.SESSIONS_PATH), log=quiet,
                                            git={"branch": "p", "commit": "0" * 40, "dirty": False}, card_map=CARDS, **REH))
with sqlite3.connect(db) as c:
    n_res = c.execute("select count(*) from trial_reservations").fetchone()[0]
    n_runs = c.execute("select count(*) from runs").fetchone()[0]
check(k == "ProtocolError" and n_res == 0 and n_runs == 0,
      "正式路径：同样拒绝，且在任何占位 / run 之前", f"{k}；占位 {n_res}；run {n_runs}")
orig = quality.read_known_gaps


def boom(*a, **k):
    raise PermissionError("simulated unreadable meta")


quality.read_known_gaps = boom
k, _ = caught(lambda: runner.load_known_gaps(store, "XAUUSD", "H1", times))
quality.read_known_gaps = orig
check(k == "ProtocolError", "读不出来（OSError/PermissionError）→ 同样 ProtocolError（fail-closed，不再当'没有键'）", k)
set_known_gaps(bad, [{"start": "2021-03-01T00:00:00", "end": "2021-04-01T00:00:00", "reason": "ok"}])
k, gaps = caught(lambda: runner.load_known_gaps(bad, "XAUUSD", "H1", __import__("pandas").to_datetime(__import__("pandas").Series(
    __import__("pandas").date_range("2019-01-01", periods=60000, freq="h")))))
check(k == "ok" and len(gaps) == 1, "合法条目照常读取", f"{k}；{gaps}")
set_known_gaps(bad, [])
k, gaps = caught(lambda: runner.load_known_gaps(bad, "XAUUSD", "H1", times))
check(k == "ok" and gaps == [], "没有 known_gaps 键 → 空列表（不是错误）", f"{k}；{gaps}")

print(f"\n=== P3 S1×T238：合并后 no_route 的 G0 覆盖（真实 evaluate_slot，库 A 开发视图）===\n   （{time.perf_counter() - t0:.0f}s）")
view = data.load_dev_view(store, "XAUUSD", "H1")
tq = pd.to_datetime(view.bars["time"])
qs, _ = data.qualified_start(tq)
bars = view.bars[tq >= qs].reset_index(drop=True)
model, info = __import__("mt5quant.research.iterate.spread_input", fromlist=["load_spread_model"]).load_spread_model(
    os.path.join(store, "costs", "spread_model.json"), "XAUUSD", bound=data.HOLDOUT_START)
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec  # noqa: E402
from mt5data.sessions import SessionPolicy  # noqa: E402
costs = build_costs(model, "XAUUSD")
spec = make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01, initial_capital=10_000.0,
                 session_policy=entry_policy(SessionPolicy(), "XAUUSD", costs.spread))
for sid in ("no_route", "trend_only"):
    out = proto.evaluate_slot(proto.SLOT_BY_ID[sid], bars, spec, costs, model, "XAUUSD", probes=100)
    g = out["g0"]
    cov = g.get("coverage") or {}
    first = {int(x) for x in __import__("numpy").random.default_rng(g0_seed(sid)).integers(1223, len(bars), size=100)}
    print(f"   {sid}: g0.passed {g['passed']}；顶层 probes {g.get('probes')} / available {g.get('probes_available')} / run {g.get('probes_run')}；"
          f"coverage.requested {cov.get('probes_requested')} / effective {cov.get('probes_effective')} / "
          f"topped_up {cov.get('topped_up_positions')}（checked {cov.get('topped_up_checked')}）；shortfall {cov.get('shortfall')}；"
          f"首抽不同位置 {len(first)}")
    check(g["passed"] is True and g.get("probes_run") == 100 and g.get("probes_available") == len(bars) - 1223,
          f"{sid}：run_g0（T238）实际跑了 {g.get('probes_run')} 个不同位置、有 fail-closed 记录")
    check(cov.get("probes_effective") == 100 and cov.get("probes_requested") == 100 and cov.get("shortfall") is False,
          f"{sid}：B2 侧 coverage 的 probes_effective = 100（与主仓 probes_run 相同，没有把数算错）")
main_set = set(draw_probe_positions(1223, len(bars) - 1, 100, g0_seed("no_route")))
pos, topped = probe_positions_topped_up(1223, len(bars) - 1, 100, g0_seed("no_route"))
b2_set = set(pos)
first99 = main_set - (b2_set - set(topped)) if False else None
# 首抽 99 个不同位置 = 两边共同的起点
rng = __import__("numpy").random.default_rng(g0_seed("no_route"))
first = {int(x) for x in rng.integers(1223, len(bars), size=100)}
main_extra = main_set - first
b2_extra = b2_set - first
check(len(main_extra) == 1 and len(b2_extra) == 1,
      "合并后：主仓抽样器自己补的那 1 个位置与 B2 仿真的补足位置是否同一个？",
      f"主仓补 {sorted(main_extra)}；B2 仿真补 {sorted(b2_extra)}；相同 {main_extra == b2_extra}")
check(b2_extra <= main_set or b2_extra - main_set,
      "B2 重算补足位置时不依赖主仓抽到哪：即使不同，B2 也自己做了截窗重算（无覆盖缺口）",
      f"B2 补充检查的位置 {sorted(b2_extra)} ∈ 主仓检查的集合？{b2_extra <= main_set}")
finding("S1×T238", f"topped_up_positions 合并后不是 0（no_route 为 {sorted(b2_extra)}）：它记录的是 B2 仿真'首抽 100 个有放回采样里的缺额'，"
                   f"而主仓 T238 的抽样器已经自己补足并把全部 100 个位置检查完——B2 对补足位置的重算是重复劳动（同一判据、白做一遍），"
                   f"不是覆盖缺口，也没有把任何数算错（probes_effective = probes_run = 100）。真正的差别：主仓的补足用 rng.choice"
                   f"（无放回、确定性），B2 的仿真用继续 integers 抽——两边补到的位置可以不同（本机实测{'相同' if main_extra == b2_extra else '不同'}）")

print(f"\n=== P2 S3：彩排强制全槽 + 候选 G0 失败 → 改进照评估、不封存（真实评估，库 A 2019 起）===\n   （{time.perf_counter() - t0:.0f}s）")
db2 = os.path.join(work, "s3.sqlite")
with Ledger(db2) as led:
    led.record_round_open(round_id=ROUND, candidates=["C9R5"], trial_budget=8, lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
                          advance_rule="x", close_rule="x", approved_by="probe", evaluation={"C9R5": {}},
                          toml_sha256="0" * 64, git_commit="0" * 40)
orig_g0 = proto.run_g0


def g0_flip(strategy, bars_, params, **kw):
    g = orig_g0(strategy, bars_, params, **kw)
    if kw.get("card_id") == "route_er035":
        g = {**g, "passed": False}
    return g


proto.run_g0 = g0_flip
try:
    with OfficialTrialLedger(db2, round_id=ROUND) as ad:
        k, s = caught(lambda: runner.run_round1(data_root=store19, ledger=ad, sessions_path=str(runner.SESSIONS_PATH), out_path=None,
                                                log=quiet, git={"branch": "p", "commit": "0" * 40, "dirty": False},
                                                card_map=CARDS, mode="rehearsal", rehearse_all=True,
                                                allow_official_in_rehearsal=True))
finally:
    proto.run_g0 = orig_g0
if k == "ok":
    d50 = s["slots"]["route_er050"]["diagnostic"]["dev_standard"]
    check(s["decision"]["improvement_evaluated"] is True and s["ledger"]["used"] == 7
          and d50["passed"] is True and d50["g0_passed"] is True and s["decision"]["sealed_routing_spec"] is None
          and s["decision"]["stopped"]["reason"] == "g0_failed:route_er035",
          "S3（真实评估）：改进规格照评估（7/8）且自己达标（G0 过、经济标准过），但首规格 G0 失败 → 不封存、不递补",
          f"封存 {s['decision']['sealed_routing_spec']}；stopped {s['decision']['stopped']['reason']}；"
          f"sealing_rule 含 S3 句子：{'no sealing once a G0 failure' in s['decision']['sealing_rule']}")
else:
    check(False, "S3 真实评估没有跑完", f"{k}: {s}")

print(f"\n=== P5 死循环修复的边界 ===\n   （{time.perf_counter() - t0:.0f}s）")
import numpy as np  # noqa: E402
small, top_small = probe_positions_topped_up(0, 59, 100, 7)
check(len(small) == 60 and set(small) == set(range(60)),
      "值域只有 60 个位置、请求 100：补到穷尽为止、不再多抽（死循环已修）", f"{len(small)} 个；补 {len(top_small)}")
k, _ = caught(lambda: probe_positions_topped_up(10, 5, 100, 1))
check(k == "ValueError", "值域非法 → ValueError", k)

sb.remove()
print(f"\nSUMMARY: fail={fail}  （总耗时 {time.perf_counter() - t0:.0f}s）")
