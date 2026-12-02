"""B2 领取的状态锚动作与发放钩子（--anchor-claim/--anchor-release/--anchor-finish；
裁决第 2 节"核提交与写锚之间的空档"、第 5 节发放协议；T243-a）。

**动作协议**（经 ``claims_custody`` 的保管域日志）：登记待办（前一锚头 + 唯一操作号 +
固定身份/claim_id + 书面放行编号）→ 数据库动作（经生产适配层；发放经 ``release_holdout``
的 ``on_released`` 钩子在 COMMIT 之后、返回读数之前完成发放锚与持久回执）→ 封存快照
→ 追加锚（只接纳这笔待办规定的一次状态差异）→ 持久确认新头。中断后重跑同一命令即
恢复：只对账和补证，绝不重新登记新待办；已提交的差异不可撤销。一次性书面放行：
``register(release)`` 时核销 ``--release-ref``，同一编号的第二次发放登记一律拒绝。
"""
from __future__ import annotations

import uuid
from pathlib import Path

from mt5quant.research.iterate.claims_anchor import (
    append_anchor,
    build_anchor,
    instance_identity,
    read_anchor_file,
    read_claim_rows,
    ro_connect,
    rows_digest,
    sealed_snapshot_adopting,
    snapshot_chains,
    utc_now,
)
from mt5quant.research.iterate.claims_custody import (
    CustodyError,
    append_op,
    bind_once,
    load_ops_log,
    pending_of,
    release_ref_free,
)
from mt5quant.research.iterate.claims_schema import read_schema_credential
from mt5quant.research.iterate.data import claim_binding

__all__ = ["AnchorContext", "anchor_claim", "anchor_release", "anchor_finish",
           "make_release_hook", "cancel_pending"]


# ------------------------------------------------------------ 动作上下文

class AnchorContext:
    """一个（台账, 领取锚文件, 保管域, 实例凭据）的串行动作上下文。"""

    def __init__(self, ledger_path, anchor_path, custodian_dir, *, host_label: str,
                 path_label: str):
        self.db = str(ledger_path)
        self.ba = str(anchor_path)
        self.cdir = str(custodian_dir)
        self.host_label = host_label
        self.path_label = path_label

    def entries(self) -> list[dict]:
        out = read_anchor_file(self.ba)
        if not out or any(e["torn"] for e in out):
            raise CustodyError("领取锚文件缺失或有残缺行——先 --verify 对账，不得直接追加")
        return out

    def tip_and_latest(self) -> tuple[str, dict]:
        es = self.entries()
        return es[-1]["anchor_hash"], es[-1]["anchor"]

    def check_instance(self, latest: dict) -> dict:
        ident = instance_identity(self.db, self.host_label, self.path_label)
        for k in ("host_label", "path_label", "st_dev", "st_ino"):
            if ident[k] != (latest.get("ledger") or {}).get(k):
                raise CustodyError(f"实例凭据与锚不符：{k}（先 --verify 对账）")
        return ident

    def rows_now(self) -> list[dict]:
        conn = ro_connect(self.db)
        try:
            return read_claim_rows(conn)
        finally:
            conn.close()

    def seal(self, op_payload: dict, *, evidence: dict, expect_status: str) -> dict:
        """封存快照 → 追加锚（只接纳待办规定的一次差异）→ 持久确认新头。"""
        tip, latest = self.tip_and_latest()
        if tip != op_payload.get("anchor_tip"):
            raise CustodyError(f"待办 {op_payload.get('op_id')} 登记的锚头与当前锚头不符"
                               "（登记后锚又前进——串行被破坏，停止落锚）")
        rows = self.rows_now()
        if len(rows) != 1 or rows[0]["status"] != expect_status:
            raise CustodyError(f"落锚前对账失败：当前 {len(rows)} 行、状态"
                               f" {[r['status'] for r in rows]} ≠ 待办规定的 {expect_status}")
        seq = int(latest["seq"]) + 1
        snap = sealed_snapshot_adopting(self.db, Path(
            self.cdir) / "snapshots" / f"snap-seq{seq}.sqlite")
        conn = ro_connect(self.db)
        try:
            chains, schema = snapshot_chains(conn), read_schema_credential(conn)
        finally:
            conn.close()
        obj = build_anchor(seq=seq, ledger=latest["ledger"], chains=chains, schema=schema,
                           records=rows, snapshot=snap, evidence=evidence, prev_anchor=tip)
        ah = append_anchor(self.ba, obj)
        append_op(self.cdir, "confirm", {"op_id": op_payload["op_id"], "action": op_payload["action"],
                                         "anchor_seq": seq, "anchor_hash": ah, "utc": utc_now(),
                                         "claim_id": rows[0]["claim_id"]})
        return {"anchor_seq": seq, "anchor_hash": ah, "claim_id": rows[0]["claim_id"],
                "status": rows[0]["status"]}


def _adapter(ctx: AnchorContext, round_id: str, on_released=None):
    from mt5quant.research.iterate.official import OfficialTrialLedger
    return OfficialTrialLedger(ctx.db, round_id=round_id, on_released=on_released)

# ---------------------------------------------------------------- 领取状态锚

def anchor_claim(ctx: AnchorContext, *, data_root, symbol: str, timeframe: str,
                 round_id: str, purpose: str, custodian: str, frozen_ref: str) -> dict:
    """领取状态锚：先登记待办（固定身份），后经生产适配层领取，再封存落锚。"""
    binding = claim_binding(data_root, symbol, timeframe)
    tip, latest = ctx.tip_and_latest()
    ctx.check_instance(latest)
    if len(latest["records"]) == 1:
        raise CustodyError("该固定身份已有锚定领取（状态"
                           f" {latest['records'][0]['status']}）——B2 终生只准 0 或 1 行，重领拒绝")
    rows = ctx.rows_now()
    if rows and not (len(rows) == 1 and rows[0]["holdout_identity"] == binding["identity"]):
        raise CustodyError("当前表已有领取行但固定身份对不上待办口径——先 --verify 对账")
    ops, torn = load_ops_log(ctx.cdir)
    if torn:
        raise CustodyError(f"保管域操作日志残缺（{torn}）——先人工核查")
    pend = pending_of(ops, "claim")
    if pend is not None:
        if (pend.get("identity") != binding["identity"] or pend.get("round_id") != round_id):
            raise CustodyError("已有未决领取待办但身份/轮次对不上——恢复只对账，不得换操作")
        tip = pend.get("anchor_tip") or tip
    else:
        pend = append_op(ctx.cdir, "register", {
            "op_id": uuid.uuid4().hex, "action": "claim", "identity": binding["identity"],
            "content_sha256": binding["content_sha256"], "round_id": round_id,
            "purpose": purpose, "custodian": custodian, "frozen_ref": frozen_ref,
            "anchor_tip": tip, "utc": utc_now()})["payload"]
    row = rows[0] if rows else None
    if row is None:                                   # 待办已登记、动作未执行 → 执行
        with _adapter(ctx, round_id) as ad:
            claim = ad.claim_holdout(data_root, symbol, timeframe, frozen_ref=frozen_ref,
                                     custodian=custodian, purpose=purpose)
        bind_once(ctx.cdir, pend["op_id"], claim.claim_id, claim.claimed_at)
        cid = claim.claim_id
    else:                                             # 已提交未锚定（中断续办）→ 补绑定、补证
        if row["holdout_identity"] != pend["identity"]:
            raise CustodyError("库里已有行的固定身份与待办不符——先 --verify 对账")
        if row["status"] != "claimed":
            raise CustodyError(f"库里已有行状态 {row['status']!r} 不是待办的 claimed"
                               "——先 --verify 对账")
        bind_once(ctx.cdir, pend["op_id"], row["claim_id"], row["claimed_utc"])
        cid = row["claim_id"]
    evidence = {"action": "claim", "op_id": pend["op_id"], "claim_id": cid,
                "release_ref": None, "final_status": None}
    sealed = ctx.seal(pend, evidence=evidence, expect_status="claimed")
    return {"action": "claim", "resumed": row is not None, **sealed}



# ------------------------------------------------------------- 发放状态锚（钩子）

def make_release_hook(ctx: AnchorContext, *, round_id: str, sink: dict | None = None):
    """生产适配层的 ``on_released`` 钩子：在 release_holdout 的 COMMIT 之后、返回读数
    之前，完成发放锚与持久回执（同步；失败即异常——数据不返回，--verify 报未决）。"""

    def on_released(claim_id: str) -> None:
        ops, torn = load_ops_log(ctx.cdir)
        if torn:
            raise CustodyError(f"保管域操作日志残缺（{torn}）——发放锚被拒（先人工核查）")
        pend = pending_of(ops, "release")
        if pend is None or pend.get("claim_id") != claim_id:
            raise CustodyError(f"凭证 {claim_id} 已提交 released 但没有对上的未决发放待办"
                               "（先 --verify 对账，再按同一命令补证）")
        sealed = ctx.seal(pend, evidence={"action": "release", "op_id": pend["op_id"],
                                          "claim_id": claim_id,
                                          "release_ref": pend.get("release_ref"),
                                          "final_status": None}, expect_status="released")
        if sink is not None:
            sink.update(sealed)
        print(f"  ✓ 发放锚已落：seq{sealed['anchor_seq']} 头 {sealed['anchor_hash'][:16]}…")

    return on_released


def anchor_release(ctx: AnchorContext, *, claim_id: str, release_ref: str,
                   round_id: str) -> dict:
    """发放状态锚：一次性核销书面放行编号 → 待办 → 发放（钩子在提交后落锚）。"""
    if not release_ref:
        raise CustodyError("发放须给出书面放行编号 --release-ref（一次性核销）")
    tip, latest = ctx.tip_and_latest()
    ctx.check_instance(latest)
    anchored = {r["claim_id"]: r for r in latest["records"]}
    rec = anchored.get(claim_id)
    if rec is None or rec["status"] != "claimed":
        raise CustodyError(f"凭证 {claim_id} 在最新锚里不存在或不是 claimed"
                           f"（{rec['status'] if rec else '无'}）——无可锚定的发放差异")
    ops, torn = load_ops_log(ctx.cdir)
    if torn:
        raise CustodyError(f"保管域操作日志残缺（{torn}）——先人工核查")
    pend = pending_of(ops, "release")
    if pend is not None and (pend.get("claim_id") == claim_id
                             and pend.get("release_ref") == release_ref):
        tip = pend.get("anchor_tip") or tip          # 中断续办：同一待办、同一编号
    elif pend is not None:
        raise CustodyError("已有未决发放待办但 claim_id/放行编号对不上——恢复只对账")
    elif not release_ref_free(ops, release_ref):
        raise CustodyError(f"书面放行编号 {release_ref} 已核销——一次性放行不得复用")
    row = next((r for r in ctx.rows_now() if r["claim_id"] == claim_id), None)
    if row is None:
        raise CustodyError(f"凭证 {claim_id} 不在当前表里——先 --verify 对账")
    if pend is None and row["status"] != "claimed":
        raise CustodyError(f"库里状态 {row['status']!r} 已越过锚但没有未决待办"
                           "——先 --verify 对账（已提交未锚定须人工确认后补证）")
    if pend is None:
        pend = append_op(ctx.cdir, "register", {
            "op_id": uuid.uuid4().hex, "action": "release", "claim_id": claim_id,
            "release_ref": release_ref, "expect_status": "claimed",
            "anchor_tip": tip, "utc": utc_now()})["payload"]
    resumed = row["status"] != "claimed"
    evidence = {"action": "release", "op_id": pend["op_id"], "claim_id": claim_id,
                "release_ref": release_ref, "final_status": None}
    if resumed:                            # 已提交未锚定（钩子中断）→ 补证
        sealed = ctx.seal(pend, evidence=evidence, expect_status="released")
    else:                                             # 正常路径：钩子在 COMMIT 后落锚
        sink: dict = {}
        with _adapter(ctx, round_id, on_released=make_release_hook(
                ctx, round_id=round_id, sink=sink)) as ad:
            ad.release_holdout(claim_id)
        sealed = sink or {"anchor_seq": None, "anchor_hash": None,
                          "claim_id": claim_id, "status": "released"}
    return {"action": "release", "resumed": resumed, **sealed}


# ------------------------------------------------------- 结算状态锚与撤销待办

def anchor_finish(ctx: AnchorContext, *, claim_id: str, final_status: str,
                  round_id: str) -> dict:
    """结算状态锚：released → revealed|failed（不可逆），结算后封存落锚。"""
    if final_status not in ("revealed", "failed"):
        raise CustodyError(f"结算状态须为 revealed/failed，收到 {final_status!r}")
    tip, latest = ctx.tip_and_latest()
    ctx.check_instance(latest)
    rec = next((r for r in latest["records"] if r["claim_id"] == claim_id), None)
    if rec is None or rec["status"] != "released":
        raise CustodyError(f"凭证 {claim_id} 在最新锚里不存在或不是 released"
                           f"（{rec['status'] if rec else '无'}）——无可锚定的结算差异")
    ops, torn = load_ops_log(ctx.cdir)
    if torn:
        raise CustodyError(f"保管域操作日志残缺（{torn}）——先人工核查")
    pend = pending_of(ops, "finish")
    if pend is not None:
        if pend.get("claim_id") != claim_id or pend.get("final_status") != final_status:
            raise CustodyError("已有未决结算待办但 claim_id/终态对不上——恢复只对账")
        tip = pend.get("anchor_tip") or tip
    else:
        pend = append_op(ctx.cdir, "register", {
            "op_id": uuid.uuid4().hex, "action": "finish", "claim_id": claim_id,
            "final_status": final_status, "expect_status": "released",
            "anchor_tip": tip, "utc": utc_now()})["payload"]
    row = next((r for r in ctx.rows_now() if r["claim_id"] == claim_id), None)
    if row is None:
        raise CustodyError(f"凭证 {claim_id} 不在当前表里——先 --verify 对账")
    resumed = row["status"] != "released"
    evidence = {"action": "finish", "op_id": pend["op_id"], "claim_id": claim_id,
                "release_ref": None, "final_status": final_status}
    if resumed and row["status"] != final_status:
        raise CustodyError(f"库里状态 {row['status']!r} 与待办终态 {final_status} 不符"
                           "——先 --verify 对账")
    if not resumed:                                   # 中断续办只补证，不重做结算
        with _adapter(ctx, round_id) as ad:
            ad.finish_holdout(claim_id, final_status)
    sealed = ctx.seal(pend, evidence=evidence, expect_status=final_status)
    return {"action": "finish", "resumed": resumed, **sealed}


def cancel_pending(ctx: AnchorContext, *, op_id: str, reason: str) -> dict:
    """对账后撤销**未执行**的待办：仅当当前领取表与最新锚完全一致（差异已提交的
    待办不可撤销——只能按同一命令补证）。"""
    if not str(reason).strip():
        raise CustodyError("撤销须给出非空原因（审计）")
    _tip, latest = ctx.tip_and_latest()
    ctx.check_instance(latest)
    ops, torn = load_ops_log(ctx.cdir)
    if torn:
        raise CustodyError(f"保管域操作日志残缺（{torn}）——先人工核查")
    reg = next((o for o in ops if o["kind"] == "register"
                and o["payload"].get("op_id") == op_id), None)
    if reg is None:
        raise CustodyError(f"待办 {op_id} 不存在")
    if any(o["kind"] in ("confirm", "cancel") and o["payload"].get("op_id") == op_id
           for o in ops):
        raise CustodyError(f"待办 {op_id} 已确认或已撤销")
    rows = ctx.rows_now()
    if rows_digest(rows) != latest["rows_sha256"]:
        raise CustodyError("撤销被拒：当前领取表与最新锚不一致——动作可能已提交，"
                           "须按同一命令补证而不是撤销（先 --verify 对账）")
    append_op(ctx.cdir, "cancel", {"op_id": op_id, "action": reg["payload"].get("action"),
                                   "reason": str(reason), "utc": utc_now()})
    return {"cancelled": op_id, "action": reg["payload"].get("action")}
