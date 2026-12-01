"""B2 领取锚 --verify 第①步：核历史（裁决第 2 节；T243-a）。

从可信初锚逐条复算到最新锚头：序号连续、前驱相接、原文（anchor_hash 重算）、行数与
摘要自洽。相邻锚中，不可变字段逐字节相同（裁决"题列八个"：格式版本、库身份四项、
两个 PRAGMA、源 DDL SHA——本实现另加实际 schema SQL SHA，从严不减）。记录级规则：

- 每条记录恰为 DDL 的 11 列，按 ``claim_id`` BINARY 升序、无重复；
- ``claimed`` 的两个后续时间为 NULL，``released`` 只新增 ``released_utc``，
  ``revealed``/``failed`` 再新增 ``finished_utc``；时间须为有效 UTC、按时刻非递减、
  已填值原文永久固定；
- B2 固定身份终生只准 0 或 1 行；每条状态锚恰接纳一笔状态差异（新行以 claimed 首次
  入锚，或既有行按 claimed→released→终态 前进一步）；
- 跳步、删行、终态互换、回退、残缺记录均拒绝。
"""
from __future__ import annotations

from datetime import datetime

from mt5quant.research.iterate.claims_anchor import (
    EMPTY_ROWS_SHA256,
    FORMAT_VERSION,
    GENESIS,
    anchor_hash,
    rows_digest,
)
from mt5quant.research.iterate.claims_schema import DDL_COLUMNS

# 相邻锚逐字节相同的不可变字段（裁决第 2 节"题列八个"；末项为从严加验）
IMMUTABLE_FIELDS = (("format_version",), ("ledger", "host_label"), ("ledger", "path_label"),
                    ("ledger", "st_dev"), ("ledger", "st_ino"), ("schema", "user_version"),
                    ("schema", "application_id"), ("schema", "ddl_sha256"),
                    ("schema", "sqlite_schema_sql_sha256"))
_NEXT = {"claimed": "released", "released": ("revealed", "failed")}
STATUSES = ("claimed", "released", "revealed", "failed")


def parse_utc(text) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None and dt.utcoffset().total_seconds() == 0 else None


def _field(obj, path):
    for k in path:
        if not isinstance(obj, dict) or k not in obj:
            return None, False
        obj = obj[k]
    return obj, True


def _check_genesis(obj: dict, res) -> None:
    if obj.get("row_count") != 0 or obj.get("records") != []:
        res.problems.append("创世锚须为空行集（row_count=0、records=[]）")
    if obj.get("rows_sha256") != EMPTY_ROWS_SHA256:
        res.problems.append("创世锚空摘要 ≠ e3b0c442…")
    ev = obj.get("evidence") or {}
    if ev.get("action") != "genesis":
        res.problems.append("创世锚 evidence.action 须为 genesis")
    ref = obj.get("ledger_anchor_ref") or {}
    tip = ref.get("last_anchor_hash")
    if not isinstance(tip, str) or len(tip) != 64:
        res.problems.append("创世锚须引用台账锚组最后一条的完整 64 位 anchor_hash")
    if not isinstance(ref.get("path_label"), str) or not ref.get("path_label"):
        res.problems.append("创世锚须引用台账锚路径标签")


def records_of(obj: dict, res, tag: str) -> dict:
    """残缺记录检查：恰 11 列、状态合法、时间与状态匹配、BINARY 升序；{claim_id: 行}。
    同一锚对象只检查一次（prev 侧复用缓存，不重复报）。"""
    cache = getattr(res, "_rec_cache", None)
    if cache is None:
        cache = res._rec_cache = {}
    if id(obj) in cache:
        return cache[id(obj)]
    out: dict[str, dict] = {}
    last_id: str | None = None
    for rec in obj.get("records") or []:
        if not isinstance(rec, dict) or set(rec) != set(DDL_COLUMNS):
            res.problems.append(f"{tag}: 残缺记录（须恰为 DDL 的 11 列）："
                                f"{sorted(rec) if isinstance(rec, dict) else rec!r}")
            continue
        cid = rec["claim_id"]
        if not isinstance(cid, str):
            res.problems.append(f"{tag}: claim_id 须为字符串")
            continue
        if last_id is not None and cid.encode("utf-8") < last_id.encode("utf-8"):
            res.problems.append(f"{tag}: 记录未按 claim_id BINARY 升序（{last_id} > {cid}）")
        last_id = cid
        if cid in out:
            res.problems.append(f"{tag}: claim_id 重复 {cid}")
            continue
        st = rec["status"]
        if st not in STATUSES:
            res.problems.append(f"{tag}: 非法状态 {st!r}")
            continue
        if parse_utc(rec["claimed_utc"]) is None:
            res.problems.append(f"{tag}: claimed_utc 不是有效 UTC：{rec['claimed_utc']!r}")
        for f in ("released_utc", "finished_utc"):
            v = rec[f]
            if st == "claimed" and v is not None:
                res.problems.append(f"{tag}: claimed 的 {f} 须为 NULL，实为 {v!r}")
            if v is not None and parse_utc(v) is None:
                res.problems.append(f"{tag}: {f} 不是有效 UTC：{v!r}")
        if st in ("released", "revealed", "failed") and rec["released_utc"] is None:
            res.problems.append(f"{tag}: {st} 须已填 released_utc")
        if st in ("revealed", "failed") and rec["finished_utc"] is None:
            res.problems.append(f"{tag}: {st} 须已填 finished_utc")
        if st == "released" and rec["finished_utc"] is not None:
            res.problems.append(f"{tag}: released 的 finished_utc 须为 NULL")
        out[cid] = rec
    if obj.get("row_count") != len(out):
        res.problems.append(f"{tag}: row_count {obj.get('row_count')!r} ≠ records 数 {len(out)}")
    ordered = sorted(out.values(), key=lambda r: r["claim_id"].encode("utf-8"))
    if rows_digest(ordered) != obj.get("rows_sha256"):
        res.problems.append(f"{tag}: rows_sha256 与 records 复算不符")
    cache[id(obj)] = out
    return out


def _check_transition(old: dict, new: dict, tag: str, res) -> None:
    o, n = old["status"], new["status"]
    # 已填时间原文永久固定——先于"同状态提前返回"判定（同状态也拒绝改写时间原文）
    for f in ("released_utc", "finished_utc"):
        if old[f] is not None and new[f] != old[f]:
            res.problems.append(f"{tag}: 已填时间原文被改（{f}：{old[f]!r} → {new[f]!r}）")
    if n == o:
        return
    if n not in (_NEXT.get(o, ()) or ()):
        res.problems.append(f"{tag}: 非法状态迁移 {o} → {n}（跳步/终态互换/回退）")
        return
    seen = None
    for t in map(parse_utc, (old["claimed_utc"], new["released_utc"], new["finished_utc"])):
        if t is None:
            continue
        if seen is not None and t < seen:
            res.problems.append(f"{tag}: 记录时间倒退（claimed/released/finished 须按时刻非递减）")
        seen = t


def check_step(prev: dict, cur: dict, i: int, res) -> None:
    """相邻两锚：不可变字段逐字节相同；恰一笔状态差异；迁移合法；无删行。"""
    for path in IMMUTABLE_FIELDS:
        a, ok_a = _field(prev, path)
        b, ok_b = _field(cur, path)
        if not ok_a or not ok_b or a != b:
            res.problems.append(f"锚#{i}: 不可变字段 {'/'.join(path)} 被改（{a!r} → {b!r}）")
    was = records_of(prev, res, f"锚#{i - 1}")
    now = records_of(cur, res, f"锚#{i}")
    for cid, rec in was.items():
        if cid not in now:
            res.problems.append(f"锚#{i}: 删行 {cid}（已锚行不得消失）")
            continue
        for f in DDL_COLUMNS[:8]:                    # 八个基础列逐字节相同
            if rec[f] != now[cid][f]:
                res.problems.append(f"锚#{i}: {cid} 的 {f} 被改（{rec[f]!r} → {now[cid][f]!r}）")
        _check_transition(rec, now[cid], f"锚#{i}:{cid}", res)
    added = set(now) - set(was)
    changed = [cid for cid in now if cid in was and (
        was[cid]["status"] != now[cid]["status"]
        or any(was[cid][f] != now[cid][f] for f in ("released_utc", "finished_utc")))]
    if len(now) > 1:
        res.problems.append(f"锚#{i}: 行数 {len(now)} > 1（B2 固定身份终生只准 0 或 1 行）")
    if len(added) + len(changed) != 1:
        res.problems.append(f"锚#{i}: 状态差异数 {len(added) + len(changed)} ≠ 1"
                            "（状态锚须恰接纳待办规定的一次差异："
                            f"新行 {sorted(added)}，状态前进 {sorted(changed)}）")
    for cid in added:
        if now[cid]["status"] != "claimed":
            res.problems.append(f"锚#{i}: 新行 {cid} 须以 claimed 首次入锚，实为 {now[cid]['status']!r}")


def check_history(entries: list[dict], res) -> list[dict]:
    """从创世锚逐条复算；返回通过核验的锚对象列表（供现状/三链/快照使用）。"""
    if not entries:
        res.problems.append("锚文件没有任何条目（缺初锚）")
        return []
    prev_hash = GENESIS
    anchors: list[dict] = []
    for i, e in enumerate(entries):
        if e["torn"] or not isinstance(e["anchor"], dict):
            res.problems.append(f"锚文件第 {e['line']} 行残缺（torn/非 JSON 对象）")
            break
        obj = e["anchor"]
        if obj.get("format_version") != FORMAT_VERSION:
            res.problems.append(f"锚#{i}: format_version {obj.get('format_version')!r}"
                                f" ≠ {FORMAT_VERSION}")
            break
        try:
            got = anchor_hash(obj)
        except (TypeError, ValueError) as ex:
            res.problems.append(f"锚#{i}: 对象不可规范化（{ex}）")
            break
        if got != e["anchor_hash"]:
            res.problems.append(f"锚#{i}: anchor_hash 与对象不符（原文被改）")
            break
        if obj.get("seq") != i:
            res.problems.append(f"锚#{i}: 序号 {obj.get('seq')!r} 不连续（应 {i}）")
            break
        if obj.get("prev_anchor") != prev_hash:
            res.problems.append(f"锚#{i}: prev_anchor 与上一条锚头不符（断链/删行/插行）")
            break
        if i == 0:
            _check_genesis(obj, res)
        else:
            check_step(anchors[-1], obj, i, res)
        prev_hash = got
        anchors.append(obj)
    if anchors:
        res.tip = entries[len(anchors) - 1]["anchor_hash"]
        res.seq = anchors[-1]["seq"]
    return anchors
