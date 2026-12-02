"""领取表的 schema 凭据与参考（T243-a；裁决第 2 节"schema、user_version、application_id
均入锚"）。DDL 从 ``official._CLAIMS_DDL`` **导入**，不复制。

- **参考目录**：同版本 SQLite 在 ``:memory:`` 执行原 DDL——SQLite 会去掉 ``IF NOT
  EXISTS``，生产以 ``mode=rw`` 建出的 ``sqlite_schema.sql`` 必须与它逐字节一致；
  11 列的名称/类型/空值约束/默认值、``claim_id`` 主键、``holdout_identity`` 全列唯一
  索引、意外触发器都在这里核。
- **凭据**：源 DDL 及其 SHA、实际 ``sqlite_schema.sql`` 及其 SHA、两个 PRAGMA 实值
  （零也如实登记，不得充当生产库唯一编号）。本版出现差异即停，获批迁移另立有回执的
  版本边界。
"""
from __future__ import annotations

import hashlib
import sqlite3

from mt5quant.research.iterate.claims_anchor import ClaimsAnchorError
from mt5quant.research.iterate.official import _CLAIMS_DDL

CLAIMS_TABLE = "b2_holdout_claims"
# DDL 的全部 11 列（裁决第 2 节：显式选列；顺序 = DDL 声明顺序）
DDL_COLUMNS = ("claim_id", "holdout_identity", "content_sha256", "round_id", "purpose",
               "custodian", "frozen_ref", "claimed_utc", "status", "released_utc",
               "finished_utc")
PRAGMA_KEYS = ("user_version", "application_id")


class ClaimsTableAbsent(ClaimsAnchorError):
    """领取表不存在（--verify / --check-empty 单独报错，不得用缺表返回 [] 的入口糊弄）。"""


def reference_master() -> list[tuple[str, str]]:
    """同版本 SQLite 在 :memory: 执行原 DDL 的目录对象 [(type, name)]。"""
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute(_CLAIMS_DDL)
        return [(r[0], r[1]) for r in conn.execute(
            "SELECT type, name FROM sqlite_master WHERE tbl_name=?", (CLAIMS_TABLE,))]
    finally:
        conn.close()


def reference_table_sql() -> str:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute(_CLAIMS_DDL)
        return conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
            (CLAIMS_TABLE,)).fetchone()[0]
    finally:
        conn.close()


def read_schema_credential(conn: sqlite3.Connection) -> dict:
    """schema 凭据：源 DDL 及其 SHA、实际 sqlite_schema.sql 及其 SHA、两个 PRAGMA 实值
    （零也如实登记）。调用方须已在显式 BEGIN 的快照里。"""
    row = conn.execute(
        "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?",
        (CLAIMS_TABLE,)).fetchone()
    if row is None or not row[0]:
        raise ClaimsTableAbsent(f"{CLAIMS_TABLE} 表不存在")
    pragmas = {p: int(conn.execute(f"PRAGMA {p}").fetchone()[0]) for p in PRAGMA_KEYS}
    return {"ddl": _CLAIMS_DDL.strip(), "ddl_sha256": hashlib.sha256(
                _CLAIMS_DDL.strip().encode("utf-8")).hexdigest(),
            "sqlite_schema_sql": row[0], "sqlite_schema_sql_sha256": hashlib.sha256(
                row[0].encode("utf-8")).hexdigest(),
            **pragmas}


def check_schema_matches_reference(conn: sqlite3.Connection) -> list[str]:
    """列名/类型/空值约束/默认值、claim_id 主键、holdout_identity 全列唯一、意外触发器、
    实际目录 SQL 与 :memory: 参考——返回问题列表（空 = 一致）。"""
    problems: list[str] = []
    cols = [tuple(r) for r in conn.execute(f"PRAGMA table_info({CLAIMS_TABLE})")]
    ref = sqlite3.connect(":memory:")
    try:
        ref.execute(_CLAIMS_DDL)
        ref_cols = [tuple(r) for r in ref.execute(f"PRAGMA table_info({CLAIMS_TABLE})")]
    finally:
        ref.close()
    if len(cols) != len(DDL_COLUMNS):
        problems.append(f"{CLAIMS_TABLE}: 列数 {len(cols)} ≠ 11")
    if cols != ref_cols:
        problems.append(f"{CLAIMS_TABLE}: PRAGMA table_info 与同版本 :memory: 参考不符"
                        f"（列名/类型/空值约束/默认值/主键位次有异）：{cols} vs {ref_cols}")
    pk = [c[1] for c in sorted(cols, key=lambda c: c[5]) if c[5] > 0]
    if pk != ["claim_id"]:
        problems.append(f"{CLAIMS_TABLE}: 主键须为 claim_id，实为 {pk}")
    uni_cols = []
    for r in conn.execute(f"PRAGMA index_list({CLAIMS_TABLE})").fetchall():
        origin = r["origin"] if isinstance(r, sqlite3.Row) else r[3]
        infos = [x[2] for x in conn.execute(f"PRAGMA index_info({r[1]})")]
        if origin == "u" and len(infos) == 1:
            uni_cols.append(infos[0])
    if uni_cols != ["holdout_identity"]:
        problems.append(f"{CLAIMS_TABLE}: 唯一键须为 holdout_identity 全列，实为 {uni_cols}")
    trig = conn.execute("SELECT name FROM sqlite_schema WHERE type='trigger' AND"
                        " tbl_name=?", (CLAIMS_TABLE,)).fetchall()
    if trig:
        problems.append(f"{CLAIMS_TABLE}: 出现意外触发器 {[t[0] for t in trig]}")
    sql = conn.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name=?",
                       (CLAIMS_TABLE,)).fetchone()
    if sql is None or sql[0] != reference_table_sql():
        problems.append(f"{CLAIMS_TABLE}: sqlite_schema.sql 与同版本 :memory: 执行原 DDL"
                        " 的目录 SQL 不一致（异构表）")
    return problems
