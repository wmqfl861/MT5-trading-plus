"""B2 领取表的建空表、独立复核与领取初锚（--create-empty / --check-empty / --init；
裁决第 1、2、4、5 节；T243-a）。

- **--create-empty**：backup API 生成一致镜像到尚不存在的 ``<pre>``，关闭后记
  SHA-256/字节/UTC/取样方式（"备份镜像 SHA"）；``mode=ro``+显式 ``BEGIN`` 快照记
  三表 rows/head/events≤、两个 PRAGMA、库实例凭据，写 ``<pre>.pre.json``；再以 URI
  ``mode=rw`` 打开**已存在**的库，``BEGIN IMMEDIATE`` 内执行**原** ``_CLAIMS_DDL``
  （从 ``official`` 导入）。只许新增领取表及其自动索引；非空表（旧回执）/异构表停止；
  已建空表的中断续办须对上同一操作与原备份。
- **--check-empty**：独立 ``mode=ro`` 验表存在、COUNT=0、11 列两键、目录 SQL 与
  同版本 ``:memory:`` 参考一致、空摘要；给 ``--pre`` 再核三链/PRAGMA/实例凭据。
  **不经** ``Ledger`` 或适配层懒建表。
- **--init**：领取初锚（仅首次）：seq=0、前驱全零、空行集与空摘要；在自己的哈希
  载荷内引用台账锚路径标签、三表记录与该文件最后一组的完整 ``anchor_hash``，并在
  ``<la>`` 末尾追加 ``>`` 审计注记（原解析器忽略）；引用前先跑原 ``--verify`` 校验
  台账锚组（裁决第 4 节）。二次 ``--init`` 幂等收编（核自洽 + 历史核验后补/认注记），
  破坏性情形才拒绝；初锚封存快照与孤儿按 SHA 收编。

行数说明（D71）：本模块 309 行（>300）——三个轮前操作共用同一基座，再拆会把
"备份→快照→建表→复核→初锚"的顺序散到多处。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from mt5quant.research.iterate.claims_anchor import (
    EMPTY_ROWS_SHA256,
    FORMAT_VERSION,
    GENESIS,
    ClaimsAnchorError,
    anchor_hash,
    append_anchor,
    append_audit_note,
    build_anchor,
    canonical,
    instance_identity,
    ledger_anchor_module,
    ledger_anchor_tip,
    normalize_path_label,
    read_anchor_file,
    read_claim_rows,
    ro_connect,
    rw_connect_existing,
    rows_digest,
    sealed_snapshot,
    sealed_snapshot_adopting,
    snapshot_chains,
    utc_now,
)
from mt5quant.research.iterate.claims_schema import (
    CLAIMS_TABLE,
    PRAGMA_KEYS,
    ClaimsTableAbsent,
    check_schema_matches_reference,
    read_schema_credential,
    reference_master,
)
from mt5quant.research.iterate.official import _CLAIMS_DDL


def create_empty(ledger_path, backup_path, *, host_label: str, path_label: str) -> dict:
    """备份 → 建表前快照写 <pre>.pre.json → mode=rw 打开**已存在**库，在 BEGIN IMMEDIATE
    内执行原 _CLAIMS_DDL。旧回执/异构表停止；中断续办须对上同一操作与原备份。"""
    pre = Path(backup_path)
    prejson = Path(str(pre) + ".pre.json")
    identity = instance_identity(ledger_path, host_label, path_label)
    fresh = not pre.exists() and not prejson.exists()
    if pre.exists() and not prejson.exists():
        raise ClaimsAnchorError(f"备份目标 {pre} 已存在但没有 {prejson.name}"
                                "（拒绝覆盖受控备份——换目标或人工核查）")
    conn = ro_connect(ledger_path)
    try:
        chains = snapshot_chains(conn)
        pragmas = {p: int(conn.execute(f"PRAGMA {p}").fetchone()[0]) for p in PRAGMA_KEYS}
        master_before = sorted((r[0], r[1]) for r in conn.execute(
            "SELECT type, name FROM sqlite_schema"))
        resume = conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND"
                              " name=?", (CLAIMS_TABLE,)).fetchone() is not None
        if resume:
            bad = check_schema_matches_reference(conn)
            n = int(conn.execute(f"SELECT COUNT(*) FROM {CLAIMS_TABLE}").fetchone()[0])
            if n or bad:
                raise ClaimsAnchorError(
                    f"{CLAIMS_TABLE} 已存在且为非空表/异构表（{n} 行，问题 {bad or '无'}）"
                    "——停止初始化（旧回执或异构表不得静默收编）")
            if fresh:
                raise ClaimsAnchorError(f"{CLAIMS_TABLE} 已存在空表但没有本操作的"
                                        " <pre>.pre.json——续办须对上同一操作与原备份，停止")
        elif not fresh:
            raise ClaimsAnchorError(f"{prejson.name} 存在但 {CLAIMS_TABLE} 尚未建——"
                                    "中断发生在备份之后、建表之前：人工核查后删旧件重跑，"
                                    "或补齐建表")
    finally:
        conn.close()
    if resume:
        state = json.loads(prejson.read_text(encoding="utf-8"))
        got = hashlib.sha256(pre.read_bytes()).hexdigest()
        if got != state["backup"]["sha256"]:
            raise ClaimsAnchorError(f"续办对不上原备份：现有备份镜像 SHA 与 <pre>.pre.json "
                                f"记录不符（{got[:12]}…）——停止")
        if {k: state["ledger"].get(k) for k in ("st_dev", "st_ino")} != \
                {k: identity[k] for k in ("st_dev", "st_ino")}:
            raise ClaimsAnchorError("续办对不上同一操作：库实例凭据与建表前不符（换了文件对象）")
        blob_backup = state["backup"]
        pre_chains, pre_pragmas = state["chains"], state["pragmas"]
        master_before = [tuple(x) for x in state["schema_master"]]   # 原运行建表前的目录
    else:
        blob_backup = sealed_snapshot(ledger_path, pre)     # 尚不存在的 <pre>
        prejson.write_text(canonical({
            "format_version": FORMAT_VERSION, "operation": "create-empty",
            "utc": utc_now(), "ledger": identity, "backup": blob_backup,
            "chains": chains, "pragmas": pragmas,
            "schema_master": [list(x) for x in master_before],
        }).decode("utf-8") + "\n", encoding="utf-8")
        pre_chains, pre_pragmas = chains, pragmas
    conn = rw_connect_existing(ledger_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        if not resume:
            conn.execute(_CLAIMS_DDL)      # 原 DDL 导入，不复制
        conn.execute("COMMIT")
    except sqlite3.OperationalError as e:
        conn.execute("ROLLBACK")
        raise ClaimsAnchorError(f"建表事务失败：{e}") from e
    finally:
        conn.close()
    conn = ro_connect(ledger_path)
    try:
        after = sorted((r[0], r[1]) for r in conn.execute(
            "SELECT type, name FROM sqlite_schema"))
        added = [x for x in after if x not in master_before]
        if sorted(reference_master()) != sorted(added):
            raise ClaimsAnchorError(f"建表后新增目录对象 {added} 与预期（表 + 两个自动索引）"
                                    "不符——停止")
        problems = check_schema_matches_reference(conn)
        n = int(conn.execute(f"SELECT COUNT(*) FROM {CLAIMS_TABLE}").fetchone()[0])
        if problems or n:
            raise ClaimsAnchorError(f"建表后自检失败（{n} 行，问题 {problems}）——停止")
        if snapshot_chains(conn) != pre_chains:
            raise ClaimsAnchorError("建表前后三链快照不一致——停止")
        cur_pragmas = {p: int(conn.execute(f"PRAGMA {p}").fetchone()[0]) for p in PRAGMA_KEYS}
        if cur_pragmas != pre_pragmas:
            raise ClaimsAnchorError("建表前后 PRAGMA 不一致——停止")
    finally:
        conn.close()
    return {"backup": blob_backup, "chains": pre_chains, "pragmas": pre_pragmas,
            "ledger": identity, "resumed": resume, "pre_json": str(prejson)}


def check_empty(ledger_path, pre_path=None, *, host_label: str, path_label: str) -> dict:
    """独立 mode=ro 复核：表存在、COUNT=0、11 列与两键、目录 SQL 与同版本 :memory: 参考
    一致、空摘要；给 --pre 时核三链/PRAGMA/实例凭据与建表前相同。"""
    conn = ro_connect(ledger_path)
    try:
        try:
            read_schema_credential(conn)
        except ClaimsTableAbsent as e:
            raise ClaimsTableAbsent(
                f"{CLAIMS_TABLE} 表不存在（表须单独报错——不是空表）：{e}") from e
        problems = check_schema_matches_reference(conn)
        n = int(conn.execute(f"SELECT COUNT(*) FROM {CLAIMS_TABLE}").fetchone()[0])
        if n:
            problems.append(f"{CLAIMS_TABLE}: COUNT(*)={n} ≠ 0")
        if rows_digest(read_claim_rows(conn)) != EMPTY_ROWS_SHA256:
            problems.append("空表摘要 ≠ e3b0c442…（空摘要不符）")
        chains = snapshot_chains(conn)
        pragmas = {p: int(conn.execute(f"PRAGMA {p}").fetchone()[0]) for p in PRAGMA_KEYS}
    finally:
        conn.close()
    identity = instance_identity(ledger_path, host_label, path_label)
    note = ""
    if pre_path is not None:
        pre = json.loads(Path(pre_path).read_text(encoding="utf-8"))
        if chains != pre["chains"]:
            problems.append(f"三链快照与建表前不符：{chains} vs {pre['chains']}")
        if pragmas != pre["pragmas"]:
            problems.append(f"PRAGMA 与建表前不符：{pragmas} vs {pre['pragmas']}")
        cur = {k: identity[k] for k in ("st_dev", "st_ino")}
        was = {k: pre["ledger"][k] for k in ("st_dev", "st_ino")}
        if cur != was:
            problems.append(f"库实例凭据与建表前不符（换了文件对象）：{cur} vs {was}")
        note = f"备份镜像 {pre['backup']['sha256'][:12]}…（{pre['backup']['method']}）"
    if problems:
        raise ClaimsAnchorError("空表复核失败：\n  - " + "\n  - ".join(problems))
    return {"chains": chains, "pragmas": pragmas, "ledger": identity, "pre_note": note}


def _la_is_fresh(la_path, chains: dict) -> str | None:
    """台账锚最近一组 vs 当前三表（B-4：先锚至当前再写初锚）。None=新鲜；旧格式锚行
    无 events≤（None）不作该项比较（保留历史口径），rows/head 仍严格比对。"""
    entries = ledger_anchor_module()._read_entries(Path(la_path))
    stale = []
    for t, cur in chains.items():
        mine = [e for e in entries if e["table"] == t]
        if not mine:
            stale.append(f"{t}: 锚文件没有该表的锚定记录")
            continue
        last = mine[-1]
        if last["rows"] != cur["rows"]:
            stale.append(f"{t}: 行数 {cur['rows']} ≠ 最近锚 {last['rows']}")
        if last["head"] != cur["head"]:
            stale.append(f"{t}: 链头 {str(cur['head'])[:12]}… ≠ 最近锚"
                         f" {str(last['head'])[:12]}…")
        if last["events"] is not None and last["events"] != cur["events_le"]:
            stale.append(f"{t}: events≤ {cur['events_le']} ≠ 最近锚 {last['events']}")
    return "；".join(stale) if stale else None


def init_genesis(ledger_path, la_path, ba_path, *, custodian_dir, host_label: str,
                 path_label: str, la_label: str, ba_label: str,
                 allow_stale: bool = False) -> dict:
    """领取初锚（仅首次）；随后在 <la> 末尾追加 ``>`` 审计注记；不得产生第二个创世锚。
    新鲜度断言（评审建议 8）：台账锚最近一组 (rows, head, events≤) 与当前三表不符即拒
    （``allow_stale=True`` 显式豁免，留痕写进创世锚 ``evidence.allow_stale`` 参与哈希）；
    初锚已落而注记缺失 → 对账收编补注记（核自洽 + 历史核验通过，评审建议 4/3）。"""
    ba = Path(ba_path)
    la = Path(la_path)
    if not la.is_file():
        raise ClaimsAnchorError(f"台账锚文件不存在：{la}")
    if ba.exists():
        return _resume_genesis_note(la, ba, ba_label)
    la_hash, _la_ts = ledger_anchor_tip(la)
    la_problems = ledger_anchor_module().verify_anchor(la, Path(ledger_path))
    if la_problems:
        raise ClaimsAnchorError("台账锚组未通过原 --verify，拒绝引用：\n  - "
                                + "\n  - ".join(la_problems))
    identity = instance_identity(ledger_path, host_label, path_label)
    conn = ro_connect(ledger_path)
    try:
        chains = snapshot_chains(conn)
        schema = read_schema_credential(conn)
        records = read_claim_rows(conn)
    finally:
        conn.close()
    if records:
        raise ClaimsAnchorError("表非空——初锚只登记空表（先建空表再 --init）")
    if rows_digest(records) != EMPTY_ROWS_SHA256:
        raise ClaimsAnchorError("空表摘要不符——拒绝写初锚")
    stale = _la_is_fresh(la, chains)
    if stale:
        if not allow_stale:
            raise ClaimsAnchorError(f"台账锚最近一组与当前三表状态不符（初锚须引用锚至当前的"
                                f"组尾哈希；先重跑 scripts/ledger_anchor.py 刷新再 --init；"
                                f"确需豁免用 --allow-stale 并留痕）：{stale}")
        print(f"  ⚠ --allow-stale 豁免：台账锚最近一组与当前三表不符——{stale}"
              "（留痕：本行输出须收录送签件）")
    cdir = Path(custodian_dir)
    snap = sealed_snapshot_adopting(ledger_path,
                                    cdir / "snapshots" / "snap-seq0.sqlite")
    obj = build_anchor(seq=0, ledger=identity, chains=chains, schema=schema,
                       records=records, snapshot=snap,
                       evidence={"action": "genesis", "op_id": None, "claim_id": None,
                                 "release_ref": None, "final_status": None,
                                 "allow_stale": bool(allow_stale)},
                       prev_anchor=GENESIS,
                       ledger_anchor_ref={"path_label": normalize_path_label(la_label),
                                          "last_anchor_hash": la_hash})
    ah = append_anchor(ba, obj)
    append_audit_note(la, f"> b2-claims-anchor: {normalize_path_label(ba_label)}"
                          f" seq=0 anchor_hash={ah} utc={obj['utc']}"
                          f" ledger_anchor_tip={la_hash}")
    return {"anchor_hash": ah, "seq": 0, "anchor": obj,
            "ledger_anchor_tip": la_hash, "audit_note": True}


def _resume_genesis_note(la: Path, ba: Path, ba_label: str) -> dict:
    """初锚已落而注记缺失的中断续办：对账（创世锚自洽 + 历史核验）与补证（补注记）；
    注记已在则如实报告"均已存在"。绝不写第二条锚。"""
    entries = read_anchor_file(ba)
    if len(entries) != 1 or entries[0]["torn"]:
        raise ClaimsAnchorError(f"领取锚文件已存在且不止一条/残缺（{len(entries)} 条）"
                                "——拒绝二次初始化（不得产生第二个创世锚）；"
                                "若确为中断遗留，人工核查后处置")
    obj = entries[0]["anchor"]
    ah = entries[0]["anchor_hash"]
    ev = obj.get("evidence") or {}
    ref = obj.get("ledger_anchor_ref") or {}
    if (obj.get("seq") != 0 or obj.get("prev_anchor") != GENESIS
            or obj.get("records") != [] or obj.get("rows_sha256") != EMPTY_ROWS_SHA256
            or ev.get("action") != "genesis" or anchor_hash(obj) != ah):
        raise ClaimsAnchorError("已存在的初锚不满足创世锚口径（seq/前驱/空摘要/自哈希）"
                                "——拒绝二次初始化，人工核查")
    from mt5quant.research.iterate.claims_history import check_history
    from mt5quant.research.iterate.claims_verify import VerifyResult
    res = VerifyResult()
    check_history(entries, res)
    if res.problems:
        raise ClaimsAnchorError("已存在的初锚未通过历史核验（收编前置）："
                                + "；".join(res.problems))
    want_label = normalize_path_label(ba_label)
    existing = la.read_text(encoding="utf-8")
    if ah in existing:
        return {"anchor_hash": ah, "seq": 0, "anchor": obj,
                "ledger_anchor_tip": ref.get("last_anchor_hash"),
                "audit_note": False, "resumed": False,
                "note": "创世锚与 > 注记均已存在——无变更"}
    for line in existing.splitlines():        # 不得并挂两个领取锚
        if line.startswith("> b2-claims-anchor:") and ah not in line:
            raise ClaimsAnchorError("台账锚文件已有指向其他领取锚的注记——人工核查")
    append_audit_note(la, f"> b2-claims-anchor: {want_label} seq=0 anchor_hash={ah}"
                          f" utc={obj.get('utc')}"
                          f" ledger_anchor_tip={ref.get('last_anchor_hash')}")
    return {"anchor_hash": ah, "seq": 0, "anchor": obj,
            "ledger_anchor_tip": ref.get("last_anchor_hash"),
            "audit_note": True, "resumed": True,
            "note": "初锚已落而注记缺失——对账后补写 > 注记（未产生第二个创世锚）"}
