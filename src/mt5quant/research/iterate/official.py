"""正式台账适配层：真实历史上的每一次评估都经这里走正式台账（裁决三 D）。

正式台账是 ``mt5quant.research.ledger.Ledger``（SQLite 哈希链，受保护路径，本
模块不改它，只调用它的公开接口）。本模块实现与影子台账相同的 ``TrialGate``
接口，职责：

- **占位走 reserve_trial**：``reserve(trial_key)`` 在任何计算之前调用
  ``Ledger.reserve_trial(round_id, trial_key)``。不传 budget——预算从已登记的
  轮次（rounds.trial_budget）读，调用方改不了；预算用尽由正式台账拒绝。
- **阶段机走 advance_trial_stage**：started → reached_primary → completed |
  failed；voided 仅自 started。到达主检验后失败不回收名额。
- **运行与关卡落 runs / gates**：``record_run`` / ``record_gate`` 包装正式台账的
  同名方法，round_id 与 round_trial_budget 由本层填（后者是正式台账新口径下的
  对账后盾：成功行去重数超过申报上限即整体回滚）。strategy_sha 用
  ``cards.strategy_fingerprint``（策略模块及其项目内导入闭包的 git blob 哈希）。
- **主检验 N**：``primary_n`` = ``Ledger.primary_test_n(continues_family)["n"]``
  （轮次内跨轮去重 + 延续谱系的轮次外历史）。B2 既往暴露的 74 次按裁决四另加，
  由调用方加（round1.PRIOR_EXPOSURE_N）。
- **留出段领取**：裁决三 D 允许"在同库加一张只记领取的表，按固定留出数据
  身份唯一约束"。本层用独立连接在同库建 ``b2_holdout_claims``（首次领取时才
  建），holdout_identity 唯一；第二次领取 → 完整性错误 → 拒绝；失败也计用。
  不占用 G5 的 lockbox_uses。这张表不在正式台账的哈希链上——它是一次性领取
  登记，靠 UNIQUE 约束保证跨轮、跨进程的原子防重。

正式台账本身由主会话操作（开轮、锚定、查询）；研究代码只在拿到已开启的
round_id 后调用本层。测试用临时库。
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from mt5quant.research.cards import strategy_fingerprint
from mt5quant.research.ledger import Ledger, TRIAL_STAGES
from mt5quant.research.iterate.data import (
    CLAIM_DONE,
    CLAIM_OPEN,
    HoldoutAccessError,
    HoldoutAlreadyClaimedError,
    HoldoutClaim,
)

# 裁决三 D：试次不建新表（用 rounds / trial_reservations / runs / gates）；
# 只有"留出段领取"允许一张只记领取的表。
_CLAIMS_DDL = """
CREATE TABLE IF NOT EXISTS b2_holdout_claims(
  claim_id         TEXT NOT NULL PRIMARY KEY,
  holdout_identity TEXT NOT NULL UNIQUE,
  round_id         TEXT NOT NULL,
  purpose          TEXT NOT NULL,
  actor            TEXT NOT NULL,
  claimed_utc      TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'claimed',
  finished_utc     TEXT
)
"""
STRATEGY_REF = "mt5quant.research.iterate.strategies:Er24Router"


class OfficialLedgerError(RuntimeError):
    """正式台账不可用、轮次未开启或已关闭。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def code_fingerprint(repo_root) -> str:
    """策略代码指纹（策略模块及其项目内导入闭包的 git blob 哈希；D23）。
    影子台账与正式台账共用——试次身份必须含代码指纹。"""
    return strategy_fingerprint(STRATEGY_REF, repo_root=repo_root)


class OfficialTrialLedger:
    """正式台账适配层（实现 TrialGate 接口）。用完 close()。"""

    ledger_kind = "official-sqlite"

    def __init__(self, path: str, *, round_id: str, actor: str = "b2-iterate",
                 create: bool = False):
        if not round_id:
            raise ValueError("必须给出已开启的 round_id")
        self.round_id = str(round_id)
        self.actor = str(actor)
        try:
            self._ledger = Ledger(path, create=create)
        except FileNotFoundError as e:
            raise OfficialLedgerError(str(e)) from e
        row = self._ledger.round(self.round_id)
        if row is None:
            self._ledger.close()
            raise OfficialLedgerError(
                f"轮次 {self.round_id} 未在正式台账登记——占位必须有已开启的轮次"
                "（bt round open 由主会话执行）")
        if row["status"] != "open":
            self._ledger.close()
            raise OfficialLedgerError(
                f"轮次 {self.round_id} 已{row['status']}——关闭的轮次不能再运行")
        self._budget = int(row["trial_budget"])
        self._claims_conn: sqlite3.Connection | None = None

    # ---- 生命周期 ----
    def close(self) -> None:
        if self._claims_conn is not None:
            self._claims_conn.close()
            self._claims_conn = None
        self._ledger.close()

    def __enter__(self) -> "OfficialTrialLedger":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def verify_chain(self) -> list[str]:
        return self._ledger.verify_chain()

    # ---- 预算与占位 ----
    def budget(self) -> int:
        return self._budget

    def remaining(self) -> int:
        return max(0, self._budget - self.used())

    def used(self) -> int:
        return int(self._ledger.round_n_trials(self.round_id))

    def reserve(self, trial_key: str, *, identity_digest: str | None = None) -> dict:
        """计算前占位 → 正式台账 reserve_trial（预算从轮次读，调用方改不了）。"""
        return dict(self._ledger.reserve_trial(
            self.round_id, trial_key, actor=self.actor,
            identity_digest=identity_digest))

    def reservation(self, trial_key: str) -> dict | None:
        row = self._ledger.trial_reservation(self.round_id, trial_key)
        return None if row is None else dict(row)

    def advance(self, reservation_id: int, stage: str) -> dict:
        if stage not in TRIAL_STAGES:
            raise ValueError(f"未知阶段 {stage!r}（合法 {list(TRIAL_STAGES)}）")
        return dict(self._ledger.advance_trial_stage(int(reservation_id), stage))

    # ---- 运行与关卡 ----
    def record_run(self, *, card_id: str, card_version: int, strategy: str,
                   params: dict, symbol: str, timeframe: str, data_first,
                   data_last, data_sha256: str, engine_version: str,
                   cost_model_version: str, gates_hash: str, metrics: dict | None,
                   error: str | None = None, strategy_sha: str = "legacy") -> int:
        """runs 行：round_id / run_class / round_trial_budget 由本层填。"""
        return int(self._ledger.record_run(
            card_id=card_id, card_version=int(card_version), strategy=strategy,
            params=dict(params), symbol=symbol, timeframe=timeframe,
            data_first=data_first, data_last=data_last, data_sha256=data_sha256,
            engine_version=engine_version, cost_model_version=cost_model_version,
            gates_hash=gates_hash, metrics=metrics, error=error, actor=self.actor,
            strategy_sha=strategy_sha, round_id=self.round_id, run_class="research",
            round_trial_budget=self._budget))

    def record_gate(self, run_id: int, gate: str, passed: bool, details: dict) -> None:
        self._ledger.record_gate(int(run_id), gate, bool(passed), details)

    def primary_n(self, continues_family: str = "") -> int:
        return int(self._ledger.primary_test_n(continues_family)["n"])

    # ---- 留出段领取（同库只记领取的表） ----
    def _claims(self) -> sqlite3.Connection:
        if self._claims_conn is None:
            conn = sqlite3.connect(self._ledger.path, timeout=30.0)
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(_CLAIMS_DDL)
            conn.execute("COMMIT")
            self._claims_conn = conn
        return self._claims_conn

    def claims(self, identity: str | None = None) -> list[HoldoutClaim]:
        exists = self._ledger.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name="
            "'b2_holdout_claims'").fetchone()
        if exists is None:
            return []
        sql = ("SELECT claim_id, holdout_identity, purpose, actor, claimed_utc, status"
               " FROM b2_holdout_claims")
        rows = self._ledger.conn.execute(
            sql + ("" if identity is None else " WHERE holdout_identity=?"),
            () if identity is None else (identity,)).fetchall()
        return [HoldoutClaim(claim_id=r[0], identity=r[1], ledger=self.ledger_kind,
                             status=r[5], purpose=r[2], actor=r[3], claimed_at=r[4])
                for r in rows]

    def claim_status(self, claim_id: str) -> str | None:
        """领取凭证此刻在正式台账里的状态；不存在 → None。"""
        hits = [c.status for c in self.claims() if c.claim_id == claim_id]
        return hits[-1] if hits else None

    def claim_holdout(self, identity: str, *, purpose: str, actor: str) -> HoldoutClaim:
        """领取前记账；同一留出身份第二次领取被 UNIQUE 约束拒绝（失败也计用）。"""
        if not identity or not purpose or not actor:
            raise ValueError("领取留出段须给出 identity、purpose、actor")
        conn = self._claims()
        claim_id = f"b2h-{uuid.uuid4().hex[:16]}"
        now = _now()
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "INSERT INTO b2_holdout_claims(claim_id, holdout_identity, round_id,"
                " purpose, actor, claimed_utc, status) VALUES (?,?,?,?,?,?,'claimed')",
                (claim_id, identity, self.round_id, purpose, actor, now))
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as e:
            conn.execute("ROLLBACK")
            raise HoldoutAlreadyClaimedError(
                "这段留出数据已被领取过（整项研究只能用一次；失败也计用）——拒绝") from e
        return HoldoutClaim(claim_id=claim_id, identity=identity,
                            ledger=self.ledger_kind, status=CLAIM_OPEN,
                            purpose=purpose, actor=actor, claimed_at=now)

    def finish_holdout(self, claim_id: str, status: str) -> None:
        """结算：revealed 或 failed；不可逆（status 已非 claimed 的行不再更新）。"""
        if status not in CLAIM_DONE:
            raise ValueError(f"结算状态须为 {CLAIM_DONE} 之一，收到 {status!r}")
        conn = self._claims()
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE b2_holdout_claims SET status=?, finished_utc=? WHERE claim_id=?"
            " AND status='claimed'", (status, _now(), claim_id))
        if cur.rowcount != 1:
            conn.execute("ROLLBACK")
            raise HoldoutAccessError(
                f"领取凭证 {claim_id} 不存在或已结算（不能二次结算）")
        conn.execute("COMMIT")
