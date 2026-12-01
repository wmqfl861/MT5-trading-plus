"""B2 领取表的库外锚——核心基元（T243-a；裁决 docs/reviews/2026-12-01-t243-claims-anchor
-codex-ruling.md）。本模块只放"口径与原语"，操作协议在同包兄弟模块：

- ``claims_schema``   schema 凭据与 ：memory: 参考（裁决第 2 节 schema 部分）
- ``claims_setup``    --create-empty / --check-empty / --init（建空表、独立复核、领取初锚）
- ``claims_history``  --verify 第①步：从创世锚逐条复算历史
- ``claims_verify``   --verify 第②③④步：现状、三链前缀重放、实例凭据、封存快照、未决
- ``claims_custody``  保管域操作日志（追加式、自链哈希）
- ``claims_actions``  状态锚动作（--anchor-claim/release/finish）与发放钩子
- ``scripts/research/b2_claims_anchor.py``  CLI（裁决第 5 节的接口约定）

本模块内容（裁决第 2、3、4 节）：

- **规范化摘要（v1）**：显式选 DDL 的全部 11 列，按 ``claim_id COLLATE BINARY`` 升序；
  每行 ``json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":"),
  allow_nan=False).encode("utf-8")`` 后接一个 LF；``rows_sha256`` 为拼接的 SHA-256。
  SQL NULL 写 JSON ``null``，空串、大小写、Unicode 码点、时间戳原文与内容指纹前缀
  原样保留；空表摘要固定 ``e3b0c442…``。
- **锚对象**：格式版本、连续序号、UTC、库身份、三表 rows/head/events≤、schema 凭据、
  ``row_count``、``rows_sha256``、完整 ``records``、封存快照 SHA 与字节数、``prev_anchor``
  放入同一个规范化对象；``anchor_hash = SHA256(canonical(对象))``，自身哈希不入对象，
  首条 ``prev_anchor`` 为 64 个 ``0``。锚文件是 JSONL，每行 ``{"anchor_hash", "anchor"}``。
- **库实例凭据（裁决第 3 节）**：受控主机标签（不是主机名）、规范相对路径标签（不是
  本机绝对路径）、``os.stat`` 的 ``st_dev``（Windows 卷序列号）/``st_ino``（文件 ID）。
  同路径换成新的文件对象，即使逐字节相同，实例凭据也不符。标签在本模块规范化并拒绝
  嫌疑串——提交进 git 的锚文件与文档不得出现主机名、本机绝对路径、账号、服务器名。
- **连接纪律**：一律裸 ``sqlite3``——``mode=ro`` 只读 + 显式 ``BEGIN`` 快照；``mode=rw``
  只对已存在文件（建表绝不新建台账）。**不用** ``Ledger(create=False)``（仍执行 schema
  与迁移）、**不用** ``OfficialTrialLedger._claims()/claims()`` 作查验入口。
- **复用**：``scripts/ledger_anchor.py`` 的链头/事件高水位/前缀重放/锚文件解析（只调用）；
  封存快照用 SQLite backup API，关闭目标后散列（"备份镜像 SHA"）。拆分边界见上文模块图。
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

FORMAT_VERSION = 1
CLAIMS_TABLE = "b2_holdout_claims"
GENESIS = "0" * 64
EMPTY_ROWS_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
BACKUP_METHOD = "备份镜像 SHA"


class ClaimsAnchorError(RuntimeError):
    """领取锚操作被拒（建表、初锚、复核、锚定的前置条件不满足）。"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value) -> bytes:
    """裁决第 2 节的精确规范化（摘要输入的唯一口径，不许任何调用方换口径）。"""
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def anchor_hash(obj: dict) -> str:
    """SHA256(canonical(锚对象))；自身哈希不入对象。"""
    return hashlib.sha256(canonical(obj)).hexdigest()


def rows_digest(ordered_rows: list[dict]) -> str:
    """按 claim_id COLLATE BINARY 升序的行 → 每行 canonical + LF 拼接的 SHA-256。"""
    blob = b"".join(canonical(r) + b"\n" for r in ordered_rows)
    return hashlib.sha256(blob).hexdigest()


# ---------------------------------------------------------------- 库实例凭据

def normalize_host_label(label: str) -> str:
    """受控主机标签：非空、不含路径分隔/账号符号、不等于本机主机名（裁决：不是主机名）。"""
    import socket
    s = str(label).strip()
    if not s:
        raise ClaimsAnchorError("主机标签不能为空（--host-label；受控标签，不是主机名）")
    if s == socket.gethostname():
        raise ClaimsAnchorError("主机标签不得使用本机主机名——用受控标签（如 b2-prod-host）")
    bad = [c for c in "\\/@: " if c in s]
    if bad:
        raise ClaimsAnchorError(f"主机标签含不允许的字符 {bad!r}（受控标签须是不含路径/账号的短串）")
    return s


def normalize_path_label(label: str) -> str:
    """规范相对路径标签：posix 相对路径，不是本机绝对路径。"""
    s = str(label).strip().replace("\\", "/")
    if not s or s.startswith("/") or (len(s) > 1 and s[1] == ":") or ".." in s.split("/"):
        raise ClaimsAnchorError(f"路径标签 {label!r} 不是受控的相对 posix 路径标签"
                                "（如 data/research/ledger.sqlite）——拒绝把本机绝对路径写进锚")
    return s


def default_path_label(path, repo_root) -> str:
    """台账在仓库根下 → 相对 posix 标签；不在 → 报错要求显式 --path-label（防绝对路径入库）。"""
    p = Path(path).resolve()
    try:
        return p.relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        raise ClaimsAnchorError(
            f"台账 {p} 不在仓库根下——必须显式给 --path-label（受控相对标签；"
            "本机绝对路径不得写进锚文件）")


def instance_identity(path, host_label: str, path_label: str) -> dict:
    """实际打开对象的身份：受控主机标签 + 规范路径标签 + st_dev/st_ino（Windows 卷
    序列号与文件 ID）。换文件对象（哪怕逐字节相同）→ st_ino 变 → 不符。"""
    st = os.stat(str(path))
    return {"host_label": normalize_host_label(host_label),
            "path_label": normalize_path_label(path_label),
            "st_dev": int(st.st_dev), "st_ino": int(st.st_ino)}


# ---------------------------------------------------------------- 只读快照与封存

def ro_connect(path) -> sqlite3.Connection:
    """裸只读连接（mode=ro；绝不触发迁移、绝不写库）。文件不存在 → 明确报错。"""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"台账不存在：{p}")
    conn = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None
    conn.execute("BEGIN")            # 显式快照：之后全部读数取自同一时点
    return conn


def rw_connect_existing(path) -> sqlite3.Connection:
    """URI mode=rw 打开**已存在**的库（不存在即失败——建表绝不新建台账文件）。"""
    p = Path(path)
    if not p.is_file():
        raise ClaimsAnchorError(f"台账不存在，拒绝建表（mode=rw 不新建文件）：{p}")
    conn = sqlite3.connect(f"file:{p.as_posix()}?mode=rw", uri=True)
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None
    return conn


_LA = None


def ledger_anchor_module():
    """复用 scripts/ledger_anchor.py（只调用，不复制算法；T88 口径的前缀重放与解析）。"""
    global _LA
    if _LA is None:
        import importlib.util
        path = Path(__file__).resolve().parents[4] / "scripts" / "ledger_anchor.py"
        spec = importlib.util.spec_from_file_location("mt5quant_ledger_anchor_t88", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _LA = mod
    return _LA


def snapshot_chains(conn: sqlite3.Connection) -> dict:
    """三表 {rows, head, events_le}（与链头同一只读快照；复用 ledger_anchor 的
    _chain_heads_on 与 _events_max_id）。"""
    la = ledger_anchor_module()
    try:
        heads = la._chain_heads_on(conn, "claims-anchor")
    except SystemExit as e:
        raise ClaimsAnchorError(str(e)) from e
    return {t: {"rows": int(hh["rows"]), "head": hh["head"],
                "events_le": int(la._events_max_id(conn, t))}
            for t, hh in heads.items()}


def read_claim_rows(conn: sqlite3.Connection) -> list[dict]:
    """全部领取行，按 claim_id COLLATE BINARY 升序，显式 11 列（裁决第 2 节）。"""
    from mt5quant.research.iterate.claims_schema import DDL_COLUMNS
    cols = ", ".join(DDL_COLUMNS)
    rows = conn.execute(
        f"SELECT {cols} FROM {CLAIMS_TABLE} ORDER BY claim_id COLLATE BINARY").fetchall()
    return [{c: r[i] for i, c in enumerate(DDL_COLUMNS)} for r in rows]


def sealed_snapshot(src_path, dest_path) -> dict:
    """只读源连接的 SQLite backup API → 一致镜像；关闭目标后散列（裁决第 3 节：
    "备份镜像 SHA"——不散列活跃 WAL 下的主文件字节）。"""
    dest = Path(dest_path)
    if dest.exists():
        raise ClaimsAnchorError(f"封存快照目标已存在，拒绝覆盖：{dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = ro_connect(src_path)
    try:
        dst = sqlite3.connect(str(dest))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    blob = dest.read_bytes()
    return {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob),
            "utc": utc_now(), "method": BACKUP_METHOD, "label": dest.name}


def sealed_snapshot_adopting(src_path, dest_path) -> dict:
    """带孤儿对账的封存（评审 2026-12-02 建议 3）：目标已存在（"快照已写、锚未落"的
    中断遗留）时生成当前库镜像比对孤儿 SHA——相符即收编（``--verify`` 只按 SHA 复验
    封存物），不符即拒绝并给出人工处置指引。临时镜像固定命名并清理。"""
    dest = Path(dest_path)
    if not dest.exists():
        return sealed_snapshot(src_path, dest)
    have = dest.read_bytes()
    tmp = dest.with_name(dest.name + f".adopt-{os.getpid()}.tmp")
    if tmp.exists():
        os.remove(tmp)
    fresh = sealed_snapshot(src_path, tmp)
    try:
        if fresh["sha256"] != hashlib.sha256(have).hexdigest():
            raise ClaimsAnchorError(
                f"封存快照 {dest.name} 已存在（上次中断的孤儿）且与当前库镜像 SHA 不符"
                f"（孤儿 {hashlib.sha256(have).hexdigest()[:12]}… ≠ 本次 "
                f"{fresh['sha256'][:12]}…）——人工处置：核对两份镜像的来源（孤儿对应"
                "哪次状态）后二选一保留，再重跑；不得静默覆盖")
        return {"sha256": fresh["sha256"], "bytes": len(have), "utc": fresh["utc"],
                "method": BACKUP_METHOD, "label": dest.name, "adopted": True}
    finally:
        if tmp.exists():
            os.remove(tmp)


# ---------------------------------------------------------------- 锚对象与锚文件

def build_anchor(*, seq: int, ledger: dict, chains: dict, schema: dict, records: list,
                 snapshot: dict, evidence: dict, prev_anchor: str,
                 utc: str | None = None, ledger_anchor_ref: dict | None = None) -> dict:
    """锚对象（裁决第 2 节列全的字段一个不少；自身哈希不入对象）。初锚另带
    ``ledger_anchor_ref``（台账锚路径标签 + 该文件最后一组的完整 anchor_hash，第 4 节）。"""
    rows = sorted(records, key=lambda r: r["claim_id"].encode("utf-8"))  # BINARY 升序
    obj = {"format_version": FORMAT_VERSION, "seq": int(seq), "utc": utc or utc_now(),
           "ledger": dict(ledger),
           "chains": {t: dict(chains[t]) for t in ("runs", "gates", "lockbox_uses")},
           "schema": dict(schema), "row_count": len(rows),
           "rows_sha256": rows_digest(rows), "records": rows,
           "snapshot": dict(snapshot), "evidence": dict(evidence),
           "prev_anchor": prev_anchor}
    if ledger_anchor_ref is not None:
        obj["ledger_anchor_ref"] = dict(ledger_anchor_ref)
    return obj


def read_anchor_file(path) -> list[dict]:
    """JSONL：每行 {"anchor_hash": …, "anchor": {…}}。残缺行标 torn（由核验报出）。"""
    p = Path(path)
    if not p.is_file():
        return []
    out = []
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            out.append({"line": i, "anchor": None, "anchor_hash": None, "torn": True})
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            out.append({"line": i, "anchor": None, "anchor_hash": None, "torn": True})
            continue
        out.append({"line": i, "torn": False, "anchor": obj.get("anchor"),
                    "anchor_hash": obj.get("anchor_hash")})
    return out


def append_anchor(path, obj: dict) -> str:
    """追加一条锚（串行落锚：调用方须已核对 prev == 当前文件尾）。返回新锚头哈希。"""
    ah = anchor_hash(obj)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(canonical({"anchor_hash": ah, "anchor": obj}).decode("utf-8") + "\n")
        f.flush()
        os.fsync(f.fileno())
    return ah


# ---------------------------------------------------------------- 台账锚互引（裁决第 4 节）

def ledger_anchor_tip(la_path) -> tuple[str, str]:
    """解析 docs/ops 锚文件的表格行，返回最后一组的完整 anchor_hash。复用 ledger_anchor
    的解析器（``>`` 注记行、表头与空行被忽略——``_ROW_RE`` 只收 ``|`` 起头的表格行）。"""
    entries = ledger_anchor_module()._read_entries(Path(la_path))
    if not entries:
        raise ClaimsAnchorError(f"台账锚文件 {la_path} 没有可解析的锚定记录"
                                "（初锚须引用已验证台账锚组最后一组的完整哈希）")
    return entries[-1]["hash"], entries[-1]["ts"]


def append_audit_note(la_path, text: str) -> None:
    """向台账锚文件末尾追加一行 ``>`` 审计注记（原解析器忽略；git 历史即认证来源）。"""
    with open(la_path, "a", encoding="utf-8", newline="\n") as f:
        f.write(text.rstrip("\n") + "\n")
        f.flush()
        os.fsync(f.fileno())
