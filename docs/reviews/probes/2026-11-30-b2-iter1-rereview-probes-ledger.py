"""B2 迭代线复审——探针 L：正式台账适配层（只用评审临时目录里的临时库；绝不碰任何正式台账）。

用法（在被评审的工作树根目录）：python -B probe_ledger.py <评审临时目录>
核对：trial_key 的构成（数据、成本、代码、选法指纹）；幂等重放；voided 后复活；已完成的试次再跑会怎样；
领取表与正式台账的哈希链 / git 锚（ledger_anchor.chain_heads）的关系；领取表不在链上意味着什么；
两个连接并发领取。
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts"))

from mt5quant.research.iterate import data, runner  # noqa: E402
from mt5quant.research.iterate import round1 as proto  # noqa: E402
from mt5quant.research.iterate.data import HoldoutAccessError, HoldoutAlreadyClaimedError  # noqa: E402
from mt5quant.research.iterate.ledger import ShadowTrialLedger  # noqa: E402
from mt5quant.research.iterate.official import OfficialTrialLedger, code_fingerprint  # noqa: E402
from mt5quant.research.ledger import Ledger, TrialBudgetExceededError  # noqa: E402
import ledger_anchor  # noqa: E402

fail = 0
ROUND = "R-B2-REVIEW"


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
        return type(e).__name__, str(e)[:140]


tmp_base = sys.argv[1]
work = tempfile.mkdtemp(prefix="probeL_", dir=tmp_base)
_sql_log = os.path.join(tmp_base, "paths-probeL.log")      # 记下本探针连过的每一个 sqlite 路径
_connect = sqlite3.connect


def _logged_connect(database, *a, **k):
    target = str(database)
    if not target.startswith("file:") and target != ":memory:":     # URI（ledger_anchor 的只读连接）原样记
        target = os.path.abspath(target)
    with open(_sql_log, "a", encoding="utf-8") as f:
        f.write(os.path.normcase(target) + "\n")
    return _connect(database, *a, **k)


sqlite3.connect = _logged_connect
print("B2 复审 — 探针 L（正式台账适配层）；临时库：", os.path.basename(work), "（评审临时目录下）")


def open_round(path, budget=8):
    with Ledger(str(path)) as led:
        led.record_round_open(round_id=ROUND, candidates=["C9RV"], trial_budget=budget, lockbox_uses_max=1,
                              dsr_trial_scope="rounds_lineage", advance_rule="pre-written", close_rule="budget",
                              approved_by="review-probe", evaluation={"C9RV": {}}, toml_sha256="0" * 64,
                              git_commit="2" * 40)


# ---------------------------------------------------------------- L1 trial_key 的构成
print("\n=== L1 试次身份 trial_key：数据、成本、代码、选法指纹 ===")
base = dict(strategy_sha="a" * 64, data_sha256="v2:d", cost_version="spread-only;spread_sha=0123456789abcdef")
ident = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], **base)
print("   identity 的键：", sorted(ident["identity"]))
check(proto.trial_identity(proto.SLOT_BY_ID["route_er035"], **base)["trial_key"] == ident["trial_key"]
      and len(ident["trial_key"]) == 64, "同一份输入同一个 trial_key（64 位十六进制）")
changed = {}
for name, kw in (("strategy_sha（代码指纹）", {"strategy_sha": "b" * 64}),
                 ("data_sha256（数据指纹）", {"data_sha256": "v2:e"}),
                 ("cost_version（成本）", {"cost_version": "spread-only;spread_sha=ffffffffffffffff"})):
    changed[name] = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], **{**base, **kw})["trial_key"] != ident["trial_key"]
changed["名额 / 参数（er_threshold 0.50）"] = proto.trial_identity(proto.SLOT_BY_ID["route_er050"], **base)["trial_key"] != ident["trial_key"]
old_lots = proto.VOLUME_LOTS
proto.VOLUME_LOTS = 0.02
changed["手数（经常量）"] = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], **base)["trial_key"] != ident["trial_key"]
proto.VOLUME_LOTS = old_lots
check(all(changed.values()), "任一项变 → trial_key 变", str(changed))
fp = code_fingerprint(REPO)
check(len(fp) == 64, "code_fingerprint（strategies:Er24Router 的导入闭包的 git blob 哈希）算得出来", fp[:12] + "…")
files = __import__("mt5quant.research.cards", fromlist=["strategy_files"]).strategy_files(
    "mt5quant.research.iterate.strategies:Er24Router")
names = sorted(os.path.relpath(str(f), REPO).replace(os.sep, "/") for f in files)
print("   代码指纹覆盖的文件：", names)
finding("读码", "指纹覆盖策略模块及其项目内导入闭包（strategies / regime / features / library 及更下层），不含 "
                "evaluator.py、walkforward.py、round1.py、runner.py——这四个文件改了（比如成本装配或折的切法），trial_key 不变；"
                "它们的变化只靠 EVALUATOR_VERSION / PROTOCOL_VERSION 这两个手写常量和 git 提交号体现")

# ---------------------------------------------------------------- L2 幂等、阶段机、复活
print("\n=== L2 幂等重放、阶段机、voided 后复活（临时正式库） ===")
db = os.path.join(work, "official.sqlite")
open_round(db)
with OfficialTrialLedger(db, round_id=ROUND, actor="review") as ad:
    r1 = ad.reserve("k1", identity_digest="d1")
    r1b = ad.reserve("k1", identity_digest="d1")
    check(r1["reservation_id"] == r1b["reservation_id"] and ad.used() == 1, "同 trial_key 第二次 reserve：同一占位，不占新额度")
    ad.advance(r1["reservation_id"], "reached_primary")
    ad.advance(r1["reservation_id"], "completed")
    again = ad.reserve("k1")
    check(again["stage"] == "completed", "已完成的试次再 reserve：原样返回 completed 行（不占额度）", again["stage"])
    kind, msg = caught(lambda: ad.advance(again["reservation_id"], "reached_primary"))
    kind2, msg2 = caught(lambda: ad.advance(again["reservation_id"], "failed"))
    check(kind == "ValueError" and kind2 == "ValueError",
          "runner 的下一步 advance(…, 'reached_primary') 对已完成占位 → ValueError；兜底的 advance(…, 'failed') 也是 ValueError",
          f"{kind}: {msg[:70]}")
    r2 = ad.reserve("k2")
    ad.advance(r2["reservation_id"], "voided")
    check(ad.used() == 1, "voided 释放名额", str(ad.used()))
    r2b = ad.reserve("k2")
    check(r2b["stage"] == "started" and r2b["reservation_id"] == r2["reservation_id"] and ad.used() == 2,
          "voided 之后同 trial_key 再 reserve：复活为 started（同一 reservation_id），重新占额度")
    check(ad.verify_chain() == [], "正式台账自己的哈希链核对通过")
    budget = ad.budget()
    check(budget == 8, "预算从轮次读（8），调用方没有入口改", str(budget))

# ---------------------------------------------------------------- L3 跑到一半之后重跑目标命令（影子台账 + 替身评估）
print("\n=== L3 跑完一遍之后再跑一遍 / 跑到一半崩了再续跑：runner 的行为 ===")
from mt5quant.research.iterate import synthetic  # noqa: E402
store = synthetic.make_synthetic_store(os.path.join(work, "store"))
GIT = {"branch": "review", "commit": "3" * 40, "dirty": False}
calls = []


def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
    calls.append(slot.slot_id)
    times = pd.to_datetime(bars["time"]).to_numpy()
    rng = np.random.default_rng(abs(hash(slot.slot_id)) % 2 ** 32)
    ret = rng.normal(0.0, 0.001, len(times))
    return {"slot": slot.describe(), "g0": {"passed": True, "probes": 100},
            "oos": {"total_return": float(ret.sum()), "sharpe": float(ret.mean() / ret.std()), "trades": 10},
            "identity": {}, "reservation": {},
            "pressure": {k: {"expectancy_per_trade": 0.1, "net_total": 1.0, "trades": 3} for k in proto.VARIANTS},
            "folds": [], "windows": [], "pure_long": False, "state_profile": None,
            "timings": {"g0_s": 0.0, "folds_s": 0.0}, "oos_series": pd.DataFrame({"time": times, "ret": ret})}


orig = proto.evaluate_slot
proto.evaluate_slot = fake
led = ShadowTrialLedger(os.path.join(work, "shadow.jsonl"), round_id=ROUND, max_trials=8)
s1 = runner.run_round1(data_root=store, ledger=led, sessions_path=str(runner.SESSIONS_PATH), log=lambda *_: None, git=GIT)
n1 = len(calls)
kind, msg = caught(lambda: runner.run_round1(data_root=store, ledger=led, sessions_path=str(runner.SESSIONS_PATH),
                                             log=lambda *_: None, git=GIT))
finding("发现 L-3", f"第一遍跑完（{n1} 次评估，预算 {led.used()}/8）之后原样再跑一遍：第二个进程在第一个名额就抛 "
                    f"{kind}（{msg[:60]}…）——reserve 幂等地拿回 completed 的占位，评估白算一遍，然后 advance('reached_primary') "
                    f"被阶段机拒绝；没有'跳过已完成名额'或'从台账取回结果'的续跑逻辑")
calls.clear()
boom_at = {"n": 0}


def fake_boom(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
    boom_at["n"] += 1
    if boom_at["n"] == 3:
        raise RuntimeError("simulated crash after two slots")
    return fake(slot, bars, spec, costs, spread_model, symbol, probes=probes)


led2 = ShadowTrialLedger(os.path.join(work, "shadow2.jsonl"), round_id=ROUND, max_trials=8)
proto.evaluate_slot = fake_boom
kind, msg = caught(lambda: runner.run_round1(data_root=store, ledger=led2, sessions_path=str(runner.SESSIONS_PATH),
                                             log=lambda *_: None, git=GIT))
stages = [(r.get("reservation_id"), r.get("to")) for r in led2.rows("trial_stage")]
finding("发现 L-3", f"另一本台账：第 3 个名额在计算前抛异常（{kind}），前两个名额已 completed；此时续跑同样会在第一个名额处被拒"
                    f"（同上）。只有崩在第一个名额、且崩在 reached_primary 之前（占位停在 started 或 voided）时才能原样续跑")
proto.evaluate_slot = orig

# ---------------------------------------------------------------- L4 领取表与正式台账的链、git 锚
print("\n=== L4 领取表建在同库：哈希链、ledger_anchor 的链头、表不在链上的含义 ===")
db4 = os.path.join(work, "claims.sqlite")
open_round(db4)
with OfficialTrialLedger(db4, round_id=ROUND, actor="review") as ad:
    rid = ad.reserve("k1")
    heads_before = ledger_anchor.chain_heads(db4)
    ident = data.holdout_identity(data.series_identity(store, "XAUUSD", "H1"),
                                  holdout_start=data.holdout_start_of(data.EXPECTED_CUTOFF),
                                  cutoff=data.EXPECTED_CUTOFF)
    c = ad.claim_holdout(ident, purpose="review", actor="custodian")
    heads_after = ledger_anchor.chain_heads(db4)
    check(heads_before == heads_after and ad.verify_chain() == [],
          "领取一次之后：ledger_anchor.chain_heads 逐表与领取前相同；verify_chain() 无问题")
    with Ledger(db4) as led2:
        check(led2.verify_chain() == [], "重新打开正式台账（Ledger.__init__）照常，验链无问题")
    tables = [r[0] for r in sqlite3.connect(db4).execute("SELECT name FROM sqlite_master WHERE type='table'")]
    check("b2_holdout_claims" in tables and "trial_reservations" in tables, "同库多了一张 b2_holdout_claims", str(sorted(tables)[-3:]))
    kind, _ = caught(lambda: ad.claim_holdout(ident, purpose="again", actor="custodian"))
    check(kind == "HoldoutAlreadyClaimedError", "同身份第二次领取 → 拒绝（UNIQUE 约束）", kind)
    ad.finish_holdout(c.claim_id, "revealed")
    conn = sqlite3.connect(db4)
    conn.execute("DELETE FROM b2_holdout_claims")
    conn.commit()
    conn.close()
    check(ad.verify_chain() == [], "直接删掉领取表的行之后：verify_chain() 仍然没有问题（这张表不在哈希链上，也不在 git 锚里）")
    kind, _ = caught(lambda: ad.claim_holdout(ident, purpose="after delete", actor="custodian"))
    if kind == "ok":
        finding("发现 L-4", "删掉领取行之后同一身份又能领取：'整项研究只能用一次'依赖领取表本身不被改，而领取表不在哈希链、"
                            "不在 chain_meta 快照、也不在 git 锚定里。裁决三 D 允许这样建表；要留痕的话，主会话应在锚定里"
                            "记下领取表的行数/内容摘要，或把领取也写成一条 ledger_events")
    check(ledger_anchor.chain_heads(db4) == heads_before, "删行前后 ledger_anchor 的链头不变（锚看不见这张表）")

# ---------------------------------------------------------------- L5 两个连接并发领取
print("\n=== L5 两个连接同时领取同一身份 ===")
db5 = os.path.join(work, "race.sqlite")
open_round(db5)
with OfficialTrialLedger(db5, round_id=ROUND, actor="a") as a, OfficialTrialLedger(db5, round_id=ROUND, actor="b") as b:
    results = [caught(lambda L=L: L.claim_holdout("identity-race", purpose="p", actor=L.actor)) for L in (a, b)]
    oks = [r for r in results if r[0] == "ok"]
    check(len(oks) == 1 and sum(1 for r in results if r[0] == "HoldoutAlreadyClaimedError") == 1,
          "两个连接各领一次：恰好一个成功、另一个 HoldoutAlreadyClaimedError", str([r[0] for r in results]))
    check(a.claims() and len(a.claims()) == 1 and a.claim_status(oks[0][1].claim_id) == "claimed", "领取表里恰有一行")

shutil.rmtree(work, ignore_errors=True)
print(f"\nSUMMARY: fail={fail}")
