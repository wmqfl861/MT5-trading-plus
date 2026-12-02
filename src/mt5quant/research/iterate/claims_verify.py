"""B2 领取锚 --verify 第②③④步与总入口（裁决第 2、3 节；T243-a）。第①步核历史在
``claims_history``。本模块：

- **核现状**：单个 ``mode=ro``、显式 ``BEGIN`` 的快照里读表、schema、三链头与事件高
  水位；当前领取表须逐字段等于最新状态锚；新增行、合法但尚未锚定的状态转换都返回
  非零；表不存在单独报错（"表不存在"问题项，不与空表混淆；缺表异常类型见
  ``claims_schema.ClaimsTableAbsent`` 与 ``official.ClaimsTableMissingError``）。
- **核三链**：按各表最近一条锚的 ``events_le`` 重放前缀（复用 scripts/ledger_anchor.py
  的 ``_replay_head_at``，不复制算法）；当前行数与高水位不倒退；只读校验当前链与新增
  后缀的完整性（按当前内容整链重算 == 存量链头）。仅凭三条链的行数和链头不能识别所有
  内容不同的台账——内容不同但共享合法前缀的换库由实例凭据与快照 SHA 拦截。
- **实例凭据**：实际打开对象的 st_dev/st_ino 与受控标签必须与最新锚一致（同路径换
  文件对象，即使逐字节相同也拒绝）。
- **封存快照**：给了 custodian-dir 时按锚记录的 SHA 复验每条锚的封存物。
- **未决（pending）**：保管域登记了待办而尚未确认 → 归入 pending；待办恰能解释"库里
  已提交而锚未落"的那次状态差异时报未决（对账），否则按损坏报（未锚定）。锚尾截短
  由"保管域已确认的 seq/锚头不在文件里"直接报出。
"""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from mt5quant.research.iterate.claims_anchor import (
    CLAIMS_TABLE,
    ClaimsAnchorError,
    instance_identity,
    ledger_anchor_module,
    read_anchor_file,
    read_claim_rows,
    ro_connect,
    rows_digest,
    snapshot_chains,
)
from mt5quant.research.iterate.claims_history import (
    _NEXT,
    check_history,
)
from mt5quant.research.iterate.claims_schema import (
    DDL_COLUMNS,
    check_schema_matches_reference,
    read_schema_credential,
)


class VerifyResult:
    """problems = 损坏/不符（退出码 1）；pending = 未决（退出码 4）；notes = 说明。"""

    def __init__(self):
        self.problems: list[str] = []
        self.pending: list[str] = []
        self.notes: list[str] = []
        self.tip: str | None = None
        self.seq: int = -1

    @property
    def ok(self) -> bool:
        return not self.problems and not self.pending


def _check_present(conn: sqlite3.Connection, latest: dict, res: VerifyResult,
                   pending_ops: list[dict]) -> None:
    """② 核现状（同一只读快照；当前领取表须逐字段等于最新状态锚）。"""
    exist = conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",
                         (CLAIMS_TABLE,)).fetchone()
    if exist is None:
        res.problems.append(f"{CLAIMS_TABLE} 表不存在（表缺失单独报错——不是空表）")
        return
    res.problems.extend(check_schema_matches_reference(conn))
    schema = read_schema_credential(conn)
    for k in ("user_version", "application_id"):
        if schema[k] != latest["schema"][k]:
            res.problems.append(f"PRAGMA {k} 与锚不符：{schema[k]} vs {latest['schema'][k]}")
    rows = read_claim_rows(conn)
    if rows_digest(rows) == latest["rows_sha256"] and len(rows) == latest["row_count"]:
        return
    now = {r["claim_id"]: r for r in rows}
    was = {r["claim_id"]: r for r in (latest["records"] or [])}
    for cid, rec in now.items():
        if cid in was:
            if set(was[cid]) != set(DDL_COLUMNS) or set(rec) != set(DDL_COLUMNS):
                res.problems.append(f"{cid}: 最新锚或现状含残缺记录（非 11 列）——拒绝")
                continue
            _check_state_ahead(was[cid], rec, cid, res, pending_ops)
        else:
            explained = any(p.get("action") == "claim"
                            and p.get("identity") == rec["holdout_identity"]
                            for p in pending_ops)
            msg = (f"新增行未锚定：{cid}（当前表比最新状态锚多一行）"
                   + ("（有未决领取待办对上这次差异——补证/续办）" if explained
                      else "（没有待办对上——未锚定）"))
            (res.pending if explained else res.problems).append(msg)
    for cid in was:
        if cid not in now:
            res.problems.append(f"已锚行被删：{cid}（当前表缺这一行）")


def _check_state_ahead(old: dict, new: dict, cid: str, res: VerifyResult,
                       pending_ops: list[dict]) -> None:
    for f in DDL_COLUMNS[:8]:
        if old[f] != new[f]:
            res.problems.append(f"{cid}: 与锚相比基础列 {f} 被改（{old[f]!r} → {new[f]!r}）")
    o, n = old["status"], new["status"]
    if n == o:
        for f in ("released_utc", "finished_utc"):
            if old[f] != new[f]:
                res.problems.append(f"{cid}: 状态同为 {n} 但 {f} 原文被改（{old[f]!r} → {new[f]!r}）")
        return
    if n not in (_NEXT.get(o, ()) or ()):
        res.problems.append(f"{cid}: 状态 {o} → {n} 超出合法路径（跳步/终态互换/回退）——拒绝")
        return
    explained = any(p.get("action") == {"claimed": "release", "released": "finish"}[o]
                    and p.get("claim_id") == cid for p in pending_ops)
    msg = (f"{cid}: 状态已走一步 {o} → {n} 但尚未锚定"
           + ("（有未决待办对上这次差异——补证/续办）" if explained else "（没有待办对上——未锚定）"))
    (res.pending if explained else res.problems).append(msg)


def _check_chains(conn: sqlite3.Connection, latest: dict, res: VerifyResult) -> None:
    """③ 三链：按最近锚 events_le 重放前缀；行数/高水位不倒退；整链与后缀完整。"""
    la = ledger_anchor_module()
    cur = snapshot_chains(conn)
    before = len(res.problems)
    for t, anchored in latest["chains"].items():
        c = cur.get(t)
        if c is None:
            res.problems.append(f"{t}: 台账缺该链式表")
            continue
        if c["rows"] < anchored["rows"]:
            res.problems.append(f"{t}: 行数 {c['rows']} < 最近锚 {anchored['rows']}（倒退/删行）")
            continue
        if c["events_le"] < anchored["events_le"]:
            res.problems.append(f"{t}: 事件高水位 {c['events_le']} < 最近锚"
                                f" {anchored['events_le']}（审计事件被删）")
        replayed = la._replay_head_at(conn, t, anchored["rows"], None,
                                      max_event_id=anchored["events_le"])
        if replayed != anchored["head"]:
            res.problems.append(f"{t}: 按锚 events_le={anchored['events_le']} 重放前"
                                f" {anchored['rows']} 行的链头与锚不符（换库/改写前缀）")
        full = la._replay_head_at(conn, t, c["rows"], None)
        if full != c["head"]:
            res.problems.append(f"{t}: 按当前内容整链重算 ≠ 存量链头（链不完整）")
    if len(res.problems) == before:
        res.notes.append("三链：锚定前缀重放相符、行数与高水位不倒退、整链及新增后缀完整")


def _check_identity(ledger_path, latest: dict, host_label: str, path_label: str,
                    res: VerifyResult) -> None:
    """④ 库实例凭据：实际打开对象的身份须与最新锚一致（同路径换文件对象即拒绝）。"""
    try:
        ident = instance_identity(ledger_path, host_label, path_label)
    except ClaimsAnchorError as e:
        res.problems.append(f"实例凭据采集失败：{e}")
        return
    want = latest["ledger"]
    for k in ("host_label", "path_label", "st_dev", "st_ino"):
        if ident.get(k) != want.get(k):
            res.problems.append(f"实例凭据不符：{k} 现值 {ident.get(k)!r} ≠ 锚 {want.get(k)!r}"
                                + ("（同路径换入新的文件对象）" if k == "st_ino" else ""))


def _check_snapshots(custodian_dir, anchors: list[dict], res: VerifyResult) -> None:
    """封存快照按 SHA 复验（给了 custodian-dir 时；裁决第 5 步"封存快照可按 SHA 复验"）。"""
    root = Path(custodian_dir) / "snapshots"
    for a in anchors:
        want = a.get("snapshot") or {}
        f = root / f"snap-seq{a['seq']}.sqlite"
        if not f.is_file():
            res.problems.append(f"封存快照缺失：seq{a['seq']} 应有 {f}")
            continue
        if hashlib.sha256(f.read_bytes()).hexdigest() != want.get("sha256"):
            res.problems.append(f"封存快照 seq{a['seq']} 的 SHA 与锚记录不符（封存物被换）")


def verify(ledger_path, anchor_path, *, host_label: str, path_label: str,
           expected_tip: str | None = None, custodian_dir=None) -> VerifyResult:
    """领取锚核验入口（--verify）。CLI 据此定退出码：problems→1，pending→4。"""
    from mt5quant.research.iterate.claims_custody import load_ops_log

    res = VerifyResult()
    pending_ops: list[dict] = []
    ops: list[dict] = []
    if custodian_dir is not None:
        ops, torn = load_ops_log(custodian_dir)
        if torn:
            res.problems.append(f"保管域操作日志有残缺尾行：{torn}")
        confirmed = {o["payload"].get("op_id") for o in ops
                     if o["kind"] in ("confirm", "cancel")}
        for o in ops:
            if o["kind"] == "register" and o["payload"].get("op_id") not in confirmed:
                pending_ops.append(o["payload"])
    p = Path(anchor_path)
    if not p.is_file():
        res.problems.append(f"锚文件不存在：{p}")
        return res
    entries = read_anchor_file(p)
    anchors = check_history(entries, res)
    if not anchors:
        return res
    if expected_tip is not None and res.tip != expected_tip:
        res.problems.append(f"锚尾截短/换头：最新锚头 {str(res.tip)[:16]}… ≠ --expected-tip"
                            f" {str(expected_tip)[:16]}…")
    if custodian_dir is not None:
        confirmed_pairs = [(int(o["payload"].get("anchor_seq") or 0),
                            o["payload"].get("anchor_hash"))
                           for o in ops if o["kind"] == "confirm"]
        if confirmed_pairs:
            top_seq, top_hash = max(confirmed_pairs)
            if top_seq > anchors[-1]["seq"]:
                res.problems.append(f"锚尾截短：保管域已确认 seq{top_seq} 的锚头，锚文件止于"
                                    f" seq{anchors[-1]['seq']}（最后被确认的锚头"
                                    f" {str(top_hash)[:16]}… 不在文件里）")
            elif top_seq == anchors[-1]["seq"] and top_hash != res.tip:
                res.problems.append(f"锚头被换：保管域确认的 seq{top_seq} 头"
                                    f" {str(top_hash)[:16]}… 与文件尾 {str(res.tip)[:16]}… 不符")
    for pb in pending_ops:
        tip_before = pb.get("anchor_tip")
        if tip_before is not None and tip_before != res.tip:
            res.pending.append(f"待办 {pb.get('op_id')} 登记的锚头 {str(tip_before)[:12]}…"
                               f" ≠ 当前锚头 {str(res.tip)[:12]}…（登记后锚又前进——须人工对账）")
        res.pending.append(f"未决待办 {pb.get('op_id')}（{pb.get('action')}）：登记后未见确认——"
                           "恢复只对账和补证")
    conn = ro_connect(ledger_path)
    try:
        _check_present(conn, anchors[-1], res, pending_ops)
        _check_chains(conn, anchors[-1], res)
    finally:
        conn.close()
    _check_identity(ledger_path, anchors[-1], host_label, path_label, res)
    if custodian_dir is not None:
        _check_snapshots(custodian_dir, anchors, res)
    return res
