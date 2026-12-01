"""B2 领取的独立保管域操作日志（裁决第 2 节"核提交与写锚之间的空档"；T243-a）。

**保管域**（``--custodian-dir``：建议在生产库与工作树之外，如
``<生产根>\\custodian\\b2-claims\\``）的 ``ops.jsonl`` 是追加式、自链哈希的操作日志。
每行 ``{"seq", "kind", "op_id", "prev_op_hash", "payload", "hash"}``，
``hash = SHA256(canonical({seq, kind, op_id, prev_op_hash, payload}))``，首行接 64 个
``0``。kind：

- ``register``：动作**前**原子登记待办——前一锚头 + 唯一操作号 + 固定身份（领取）/
  claim_id（发放、结算）+ 书面放行编号（发放）；
- ``bind``：领取提交后绑定库生成的 ``claim_id``；
- ``confirm``：动作后持久确认新锚头；
- ``cancel``：对账后撤销未执行的待办（原因非空，进审计日志）。

残缺尾行（写半行/被截断/哈希不符/断链）如实报出——核查前禁止追加。
状态锚动作（登记 → 动作 → 封存 → 落锚 → 确认）与一次性放行核销在 ``claims_actions``。
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path

from mt5quant.research.iterate.claims_anchor import (
    GENESIS,
    ClaimsAnchorError,
    canonical,
    utc_now,
)

OPS_FILE = "ops.jsonl"


class CustodyError(ClaimsAnchorError):
    """保管域操作被拒（待办对不上、放行编号已核销、日志残缺）。"""


def load_ops_log(custodian_dir) -> tuple[list[dict], str | None]:
    """读保管域操作日志并逐行验哈希链。返回 (条目, 残缺尾行描述或 None)。"""
    f = Path(custodian_dir) / OPS_FILE
    if not f.is_file():
        return [], None
    ops: list[dict] = []
    prev = GENESIS
    for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        try:
            obj = json.loads(line)
            body = {"seq": int(obj["seq"]), "kind": obj["kind"], "op_id": obj["op_id"],
                    "prev_op_hash": obj["prev_op_hash"], "payload": obj["payload"]}
            ok = hashlib.sha256(canonical(body)).hexdigest() == obj["hash"]
        except Exception:                                    # noqa: BLE001 —— 半行/坏行如实报
            return ops, f"第 {i} 行不是完整操作记录（写半行或被截断）"
        if not ok:
            return ops, f"第 {i} 行 hash 与内容不符（日志被改）"
        if obj["prev_op_hash"] != prev:
            return ops, f"第 {i} 行 prev_op_hash 断链（第 {i - 1} 行后被动过）"
        prev = obj["hash"]
        ops.append(obj)
    return ops, None


def append_op(custodian_dir, kind: str, payload: dict) -> dict:
    """原子登记：追加一行并 fsync（返回整行）。调用方先 load_ops_log 对账。"""
    ops, torn = load_ops_log(custodian_dir)
    if torn:
        raise CustodyError(f"保管域操作日志残缺（{torn}）——先人工核查，不得追加")
    prev = ops[-1]["hash"] if ops else GENESIS
    obj = {"seq": len(ops), "kind": kind, "op_id": payload.get("op_id") or uuid.uuid4().hex,
           "prev_op_hash": prev, "payload": payload}
    body = {"seq": obj["seq"], "kind": obj["kind"], "op_id": obj["op_id"],
            "prev_op_hash": obj["prev_op_hash"], "payload": obj["payload"]}
    obj["hash"] = hashlib.sha256(canonical(body)).hexdigest()
    f = Path(custodian_dir) / OPS_FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(canonical(obj).decode("utf-8") + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return obj


def pending_of(ops, action: str) -> dict | None:
    """唯一未决的 register(action) 待办（无确认/撤销）——有则返回其 payload。"""
    confirmed = {o["payload"].get("op_id") for o in ops if o["kind"] in ("confirm", "cancel")}
    pend = [o["payload"] for o in ops
            if o["kind"] == "register" and o["payload"].get("action") == action
            and o["payload"].get("op_id") not in confirmed]
    return pend[-1] if pend else None


def release_ref_free(ops, release_ref: str) -> bool:
    """书面放行编号一次性核销：出现过任何 register(release) 用同一编号即不再可用。"""
    return not any(o["kind"] == "register"
                   and o["payload"].get("release_ref") == release_ref for o in ops)


def bind_once(custodian_dir, op_id: str, claim_id: str, claimed_utc: str) -> bool:
    """领取提交后绑定库生成的 claim_id（幂等：同一待办的同一绑定不重复登记）。"""
    ops, torn = load_ops_log(custodian_dir)
    if torn:
        raise CustodyError(f"保管域操作日志残缺（{torn}）——先人工核查")
    if any(o["kind"] == "bind" and o["payload"].get("op_id") == op_id
           and o["payload"].get("claim_id") == claim_id for o in ops):
        return False
    append_op(custodian_dir, "bind", {"op_id": op_id, "claim_id": claim_id,
                                      "claimed_utc": claimed_utc, "utc": utc_now()})
    return True
