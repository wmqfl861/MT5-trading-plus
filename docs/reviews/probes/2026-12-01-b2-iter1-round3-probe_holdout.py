# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_holdout.py
# 原名：probe_holdout3.py；来源：探针 H3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 H3：留出段的闸再证伪（只用合成库；三段的行物理共存、价格为 NaN 哨兵）。

用法（在被评审的工作树根目录）：python -B probe_holdout3.py <评审临时目录>
点名的情形：另一本台账的同号凭证、同一批行重新落盘、凭证重复使用、发放前崩溃；以及"只用一次"的语义。
正式台账适配层只在评审临时目录的临时库上试（本探针记录自己连过的每个 sqlite 路径）。
"""
from __future__ import annotations

import inspect
import json
import os
import shutil
import sqlite3
import sys

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp_base = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
from mt5quant.research.iterate import data, runner, synthetic  # noqa: E402
from mt5quant.research.iterate.data import (  # noqa: E402
    HoldoutAccessError, HoldoutAlreadyClaimedError, HoldoutClaim, load_dev_view, load_holdout)
from mt5quant.research.iterate.ledger import ShadowTrialLedger  # noqa: E402
from mt5quant.research.iterate.official import OfficialTrialLedger  # noqa: E402
from mt5quant.research.ledger import Ledger  # noqa: E402

sb = Sandbox(tmp_base, "probeH3")
work = sb.path
_sql_log = os.path.join(tmp_base, "paths-probeH3.log")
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
CUTOFF, HSTART = data.EXPECTED_CUTOFF, data.HOLDOUT_START
print("B2 第三轮评审 — 探针 H3（留出段的闸）")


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
        return type(e).__name__, str(e)[:130]


print("\n=== H3-0 入口签名与常量（RR1） ===")
sig_dev = list(inspect.signature(load_dev_view).parameters)
sig_ho = list(inspect.signature(load_holdout).parameters)
print("   load_dev_view:", sig_dev, "| load_holdout:", sig_ho)
check(not ({"holdout_years", "expected_cutoff", "read_bound", "include_holdout"} & set(sig_dev + sig_ho)),
      "两个公开装载函数都没有 holdout_years / expected_cutoff / read_bound / include_holdout")
src = open(os.path.join(REPO, "src", "mt5quant", "research", "iterate", "data.py"), encoding="utf-8").read()
calls = [ln.strip() for ln in src.splitlines() if "read_bound=" in ln]
check(all(("read_bound=HOLDOUT_START" in ln or "read_bound=EXPECTED_CUTOFF" in ln) for ln in calls),
      "读上界在 data.py 里只取两个模块常量", str(calls))

store = synthetic.make_synthetic_store(sb.child("store"))
root = str(store)
IDENT = data.holdout_identity("XAUUSD", "H1")
CONTENT = data.series_identity(root, "XAUUSD", "H1")["export_sha256"]
CUST = {"frozen_ref": "C9RV-frozen", "custodian": "custodian-review"}
seg_ref = load_dev_view(root, "XAUUSD", "H1")
print(f"   合成库：开发视图 {len(seg_ref.bars)} 行；固定身份 {IDENT[:12]}…；内容绑定 {CONTENT[:20]}…")

print("\n=== H3-1 另一本台账的同号凭证（影子 h2 对 h2；正式库对正式库） ===")
la = ShadowTrialLedger(os.path.join(work, "a.jsonl"), round_id="R-H", max_trials=8)
lb = ShadowTrialLedger(os.path.join(work, "b.jsonl"), round_id="R-H", max_trials=8)
ca = la.claim_holdout(IDENT, content_sha256=CONTENT, purpose="first", **CUST)
cb = lb.claim_holdout(IDENT, content_sha256=CONTENT, purpose="other ledger", **CUST)
check(ca.claim_id == cb.claim_id == "h2", "两本影子台账的第一张凭证同号（都是 h2）", f"{ca.claim_id} / {cb.claim_id}")
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=lb, claim=ca))
check(k == "HoldoutAccessError", "A 的凭证拿到 B 台账去读 → 拒绝（记录须与凭证逐字段相同；ledger_uid 不同）", k)
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=la, claim=cb))
check(k == "HoldoutAccessError", "B 的凭证拿到 A 台账去读 → 拒绝", k)
check(la.claim_status(ca.claim_id) == "claimed" and lb.claim_status(cb.claim_id) == "claimed",
      "被拒的尝试没有改动任何一本台账里的状态（两张凭证都还是 claimed）")
db1, db2 = os.path.join(work, "o1.sqlite"), os.path.join(work, "o2.sqlite")
for p_ in (db1, db2):
    with Ledger(p_) as led:
        led.record_round_open(round_id="R-H", candidates=["C9RV"], trial_budget=8, lockbox_uses_max=1,
                              dsr_trial_scope="rounds_lineage", advance_rule="x", close_rule="x",
                              approved_by="probe", evaluation={"C9RV": {}}, toml_sha256="0" * 64, git_commit="0" * 40)
with OfficialTrialLedger(db1, round_id="R-H") as o1, OfficialTrialLedger(db2, round_id="R-H") as o2:
    c1 = o1.claim_holdout(IDENT, content_sha256=CONTENT, purpose="o1", **CUST)
    c2 = o2.claim_holdout(IDENT, content_sha256=CONTENT, purpose="o2", **CUST)
    k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=o2, claim=c1))
    check(k == "HoldoutAccessError" and c1.claim_id != c2.claim_id,
          "正式库：库 1 的凭证拿到库 2 去读 → 拒绝（凭证号是随机 uuid，库里查不到）", k)
    k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=o1, claim=c2))
    check(k == "HoldoutAccessError", "正式库：库 2 的凭证拿到库 1 去读 → 拒绝", k)
    check(o1.claim_status(c1.claim_id) == "claimed" and o2.claim_status(c2.claim_id) == "claimed",
          "两次被拒的尝试都没有释放任何一张凭证")

print("\n=== H3-2 同一批行重新落盘 ===")
reland = sb.child("relanded")
synthetic.write_store(reland, synthetic.synth_bars(synthetic.synth_times()), payload=synthetic.synth_spread_payload()[0],
                      watermarks=synthetic.synth_spread_payload()[1])
bars_re = load_dev_view(reland, "XAUUSD", "H1").bars
same_rows = bars_re.equals(seg_ref.bars)
C2 = data.series_identity(reland, "XAUUSD", "H1")["export_sha256"]
k, _ = caught(lambda: la.claim_holdout(IDENT, content_sha256=C2, purpose="relanded", **CUST))
check(same_rows and C2 == CONTENT and k == "HoldoutAlreadyClaimedError",
      "重新生成的库：开发视图逐格相同、内容绑定相同、固定身份相同 → 同一本台账第二次领取被拒", f"{k}")
d2 = os.path.join(reland, "bars", "XAUUSD", "H1")
pd.read_parquet(os.path.join(d2, "data.parquet")).to_parquet(os.path.join(d2, "data.parquet"), index=False, row_group_size=333)
C3 = data.series_identity(reland, "XAUUSD", "H1")["export_sha256"]
k, _ = caught(lambda: la.claim_holdout(IDENT, content_sha256=C3, purpose="relanded again", **CUST))
check(C3 == CONTENT and k == "HoldoutAlreadyClaimedError", "同一批行换行组大小重新落盘：身份与内容绑定都不变 → 仍拒", f"{k}")
mp = os.path.join(d2, "meta.json")
m = json.load(open(mp, encoding="utf-8"))
m["data_sha256"] = "synthetic:rewritten"            # 自报的内容指纹被改写
json.dump(m, open(mp, "w", encoding="utf-8"))
C4 = data.series_identity(reland, "XAUUSD", "H1")["export_sha256"]
k, _ = caught(lambda: la.claim_holdout(IDENT, content_sha256=C4, purpose="rewritten content", **CUST))
k_read, _ = caught(lambda: load_holdout(reland, "XAUUSD", "H1", ledger=la, claim=ca))
finding("边界 H3-2", f"把 meta.json 里的 data_sha256 改掉（自报字段）：内容绑定变了（{C4}），固定身份不变 → 同身份再领仍被拒（{k}）；"
                    f"为旧内容签发的凭证（ca）拿到改写后的库去读被拒（{k_read}）。内容绑定是 meta 里的自报指纹，"
                    f"装载器不重算内容——它绑定的是'声明的内容'，不是文件字节")

print("\n=== H3-3 凭证重复使用 / 只用一次 ===")
l3 = ShadowTrialLedger(os.path.join(work, "c.jsonl"), round_id="R-H", max_trials=8)
c3 = l3.claim_holdout(IDENT, content_sha256=CONTENT, purpose="once", **CUST)
seg = load_holdout(root, "XAUUSD", "H1", ledger=l3, claim=c3)
tt = pd.to_datetime(seg["time"])
check(len(seg) > 0 and tt.min() >= HSTART and tt.max() < CUTOFF and seg[["open", "close"]].isna().all().all(),
      "第一次读：只读到留出段 [2023-10-24, 2025-10-24) 的哨兵行", f"{len(seg)} 行，{tt.min()} → {tt.max()}")
check(l3.claim_status(c3.claim_id) == "released", "读完后凭证是 released（发放前原子记为已用）")
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=l3, claim=c3))
check(k == "HoldoutAccessError", "同一张凭证第二次读 → 拒绝", k)
k, _ = caught(lambda: l3.claim_holdout(IDENT, content_sha256=CONTENT, purpose="again", **CUST))
check(k == "HoldoutAlreadyClaimedError", "released 状态下同身份再领 → 拒绝", k)
k, _ = caught(lambda: l3.release_holdout(c3.claim_id))
check(k == "HoldoutAccessError", "release 第二次 → 拒绝", k)
k, _ = caught(lambda: l3.finish_holdout(c3.claim_id, "revealed"))
check(k == "ok", "结算为 revealed")
k, _ = caught(lambda: l3.finish_holdout(c3.claim_id, "failed"))
check(k == "HoldoutAccessError", "二次结算 → 拒绝", k)
k, _ = caught(lambda: l3.claim_holdout(IDENT, content_sha256=CONTENT, purpose="after revealed", **CUST))
check(k == "HoldoutAlreadyClaimedError", "revealed 之后同身份再领 → 拒绝", k)
l3b = ShadowTrialLedger(os.path.join(work, "c.jsonl"))
k, _ = caught(lambda: l3b.claim_holdout(IDENT, content_sha256=CONTENT, purpose="reopened", **CUST))
check(k == "HoldoutAlreadyClaimedError", "重开同一本台账（跨进程形态）→ 仍拒", k)
l4 = ShadowTrialLedger(os.path.join(work, "d.jsonl"), round_id="R-H", max_trials=8)
c4 = l4.claim_holdout(IDENT, content_sha256=CONTENT, purpose="no release", **CUST)
k, _ = caught(lambda: l4.finish_holdout(c4.claim_id, "failed"))
check(k == "HoldoutAccessError" and l4.claim_status(c4.claim_id) == "claimed",
      "没经过 release 不能直接结算（凭证仍是 claimed，还能读一次）", k)

print("\n=== H3-4 发放前崩溃 ===")
l5 = ShadowTrialLedger(os.path.join(work, "e.jsonl"), round_id="R-H", max_trials=8)
c5 = l5.claim_holdout(IDENT, content_sha256=CONTENT, purpose="crash before release", **CUST)
l5r = ShadowTrialLedger(os.path.join(work, "e.jsonl"))
check(l5r.claim_status(c5.claim_id) == "claimed", "崩溃形态 1（领取后、发放前）：凭证停在 claimed")
seg5 = load_holdout(root, "XAUUSD", "H1", ledger=l5r, claim=c5)
check(l5r.claim_status(c5.claim_id) == "released" and len(seg5) == len(seg),
      "形态 1 之后用同一张凭证仍能读一次（领取没有被白白烧掉），读后 released")
l6 = ShadowTrialLedger(os.path.join(work, "f.jsonl"), round_id="R-H", max_trials=8)
c6 = l6.claim_holdout(IDENT, content_sha256=CONTENT, purpose="crash after release", **CUST)
_orig = data._read_bounded


def _boom(*a, **k):
    raise RuntimeError("simulated crash while reading")


data._read_bounded = _boom
k, msg = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=l6, claim=c6))
data._read_bounded = _orig
check(k == "RuntimeError" and l6.claim_status(c6.claim_id) == "released",
      "崩溃形态 2（已记 released、读盘失败）：凭证是 released", f"{k}")
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=l6, claim=c6))
k2, _ = caught(lambda: l6.claim_holdout(IDENT, content_sha256=CONTENT, purpose="after crash", **CUST))
check(k == "HoldoutAccessError" and k2 == "HoldoutAlreadyClaimedError",
      "形态 2 之后：同一张凭证不能再读，同身份也不能再领——这一次的留出段已被计用（失败或崩溃也计用）")
k, _ = caught(lambda: l6.finish_holdout(c6.claim_id, "failed"))
check(k == "ok", "保管方把它结算为 failed（留痕）", k)

print("\n=== H3-5 身份被占、内容绑定错的凭证（一张错凭证烧掉整段） ===")
l7 = ShadowTrialLedger(os.path.join(work, "g.jsonl"), round_id="R-H", max_trials=8)
bad = l7.claim_holdout(IDENT, content_sha256="0" * 64, purpose="wrong content", **CUST)
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=l7, claim=bad))
k2, _ = caught(lambda: l7.claim_holdout(IDENT, content_sha256=CONTENT, purpose="corrected", **CUST))
check(k == "HoldoutAccessError" and k2 == "HoldoutAlreadyClaimedError" and l7.claim_status(bad.claim_id) == "claimed",
      "领取时把内容指纹写错：读被拒（凭证仍 claimed）、同身份再领被拒——这张错凭证永远读不了这段数据，"
      "而这段留出段在这本台账里已经领过；保管方只能手工把凭证内容改正或由裁决处理")
wrong_id = l7.claim_holdout("f" * 64, content_sha256=CONTENT, purpose="wrong identity", **CUST)
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=l7, claim=wrong_id))
check(k == "HoldoutAccessError", "凭证的固定身份不是本线这段留出段 → 拒绝", k)

print("\n=== H3-6 哑台账（文档写明堵不住；如实记录） ===")


class _Duck:
    ledger_kind = "shadow-jsonl"

    def __init__(self, claim):
        self._c = claim

    def claim_record(self, claim_id):
        return {**{k_: getattr(self._c, k_) for k_ in ("claim_id", "identity", "content_sha256", "ledger_uid",
                                                       "purpose", "custodian", "frozen_ref")},
                "claimed_at": self._c.claimed_at, "ledger": "shadow-jsonl", "status": "claimed"}

    def release_holdout(self, claim_id):
        self.released = claim_id


forged = HoldoutClaim(claim_id="x", identity=IDENT, content_sha256=CONTENT, ledger="shadow-jsonl",
                      ledger_uid="forged", status="claimed", purpose="", custodian="", frozen_ref="", claimed_at="t")
k, segd = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=_Duck(forged), claim=forged))
if k == "ok":
    finding("边界 H3-6", f"自拼凭证 + 哑台账（claim_record 原样回凭证字段、release 只记在内存里）：读出留出段 {len(segd)} 行，"
                        f"没有任何台账留痕。实现者在 data.py 文档字符串与预注册草案 §9-7 里写明了这一点；"
                        f"约束在'保管方只用正式台账那一个库'，这层代码分不出")
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=object(), claim=forged))
check(k == "HoldoutAccessError", "没有 claim_record / release_holdout 方法的对象 → 拒绝", k)
k, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=l7, claim=forged))
check(k == "HoldoutAccessError", "自拼凭证拿到真台账去读 → 拒绝（真台账里没有这张凭证的记录）", k)

print("\n=== H3-7 锁箱段与开发视图 ===")
check(tt.max() < CUTOFF, "留出段读取不含锁箱段（末根早于 2025-10-24）", str(tt.max()))
for name, kw in (("holdout_years=1", {"holdout_years": 1}),
                 ("expected_cutoff=2026", {"expected_cutoff": pd.Timestamp("2026-01-01")}),
                 ("read_bound=2024", {"read_bound": pd.Timestamp("2024-01-01")})):
    k, _ = caught(lambda kw=kw: load_dev_view(root, "XAUUSD", "H1", **kw))
    check(k == "TypeError", f"load_dev_view({name}) → TypeError（上一轮的洞已封）", k)

sb.remove()
print(f"\nSUMMARY: fail={fail}")
