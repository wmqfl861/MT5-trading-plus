"""正式台账适配层：真实历史上的每一次评估都经这里走正式台账（裁决三 D；裁决五第 7 项）。

正式台账是 ``mt5quant.research.ledger.Ledger``（SQLite 哈希链，受保护路径，本
模块不改它，只调用它的公开接口）。本模块实现与影子台账相同的 ``TrialGate``
接口，职责：

- **占位走 reserve_trial**：``reserve(trial_key)`` 在任何计算之前调用
  ``Ledger.reserve_trial(round_id, trial_key)``。不传 budget——预算从已登记的
  轮次（rounds.trial_budget）读，调用方改不了；预算用尽由正式台账拒绝。
- **阶段机走 advance_trial_stage**：started → reached_primary → completed | failed；
  voided 仅自 started。到达主检验后失败不回收名额。
- **运行与关卡落 runs / gates**：``record_run`` / ``record_gate`` 包装正式台账的
  同名方法，round_id 与 round_trial_budget 由本层填（后者是正式台账新口径下的
  对账后盾：成功行去重数超过申报上限即整体回滚）。``stored_payload`` 取回已写的
  结果（续跑时核对）。
- **代码指纹**（评审 RS3）：``code_fingerprint`` 覆盖策略模块**和**评估、滚动、协议、
  编排、成本装配、点差输入、台账适配这些会改变数字的文件（它们的项目内导入闭包），
  用 cards.strategy_files / strategy_fingerprint 同一算法（git blob 哈希）。
- **主检验 N**：``primary_n_outside_round`` = 轮次内跨轮去重（**不含本轮自己的 run**）+ 延续谱系
  的轮次外历史——按正式身份只取一次去重并集，干净跑 / 续跑 / 重放读到的起点相同（评审 TR2）。
  本轮非 voided 占位与 B2 既往暴露的 74 / 296 由调用方加（round1）。
- **关卡补齐**（裁决六 A 节）：成功 run 落盘后、诊断关卡写全前中断，续跑时按 ``gates_of`` 补写
  缺的关卡，不新增 run 也不占名额；多重检验诊断作为第三条诊断关卡 ``B2.diagnostics`` 落盘，
  重放时逐项核对。
- **留出段领取**（裁决三 D、五第 7 项；T243-a 改生产语义）：同库的一张只记领取的表
  ``b2_holdout_claims``（表结构留在适配层，**生产建表、审计与锚定归主会话**：建表、
  复核与锚定走库外锚工具 ``scripts/research/b2_claims_anchor.py`` 与
  ``claims_anchor/claims_schema/claims_setup/claims_history/claims_verify/
  claims_custody/claims_actions`` 七模块，见 docs/research/t243-claims-anchor-2026-12-01.md）。UNIQUE(holdout_identity)
  约束的是整项 B2 的固定身份（品种/周期/两段区间），内容指纹（导出段内容哈希）、
  冻结卡/规格、保管方另记在行里作绑定；发放数据之前 ``release_holdout`` 原子地把
  claimed 记为 released（只能一次），之后结算为 revealed 或 failed；三种非 claimed
  状态都阻止再次领取。不占用 G5 的 lockbox_uses。
  **生产缺表即停（T243-a，裁决第 1 节）**：懒建表只允许在显式 ``sandbox=True`` 下发生；
  缺省（生产语义）下表不存在时领取入口一律抛 ``ClaimsTableMissingError``，
  ``claims()`` 不再静默返回 ``[]``。
  **发放锚钩子（T243-a，裁决第 5 节）**：``on_released(claim_id) -> None`` 在
  ``release_holdout`` 的 COMMIT 之后、返回给读行情的下一行之前同步调用——生产适配器
  在这里完成发放锚与持久回执；生产模式未注册钩子则拒绝发放；沙盒可无钩子。
  先手工 release 再调 loader 仍被拒（现状保留）。
  如实说明：这张表**不在**正式台账的哈希链、chain_meta 快照与 git 锚里——直接删行可让
  同一身份再领（评审 RS2）；库外锚与保管域（T243-a）把每次领取/发放/结算锚进独立
  链式锚文件，生产模式 ``claims()`` 缺表即停，删除已锚行会与最新锚不符被 ``--verify``
  报出。

正式台账本身由主会话操作（开轮、锚定、查询）；研究代码只在拿到已开启的
round_id 后调用本层。测试与彩排用临时库。

行数说明（D71）：本模块超过 300 行——模块文档要写明占位走正式台账、阶段机、运行与关卡落库、N 起点不含本轮、关卡补齐、
代码指纹的覆盖范围与领取表的边界；方法按 TrialGate 接口与领取接口分组，各自只有几行。
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from mt5quant.research.cards import strategy_files, strategy_fingerprint
from mt5quant.research.ledger import Ledger, TRIAL_STAGES
from mt5quant.research.iterate.data import (
    CLAIM_DONE,
    CLAIM_OPEN,
    CLAIM_RELEASED,
    HoldoutAccessError,
    HoldoutAlreadyClaimedError,
    HoldoutClaim,
    claim_binding,
)

# 裁决三 D：试次不建新表（用 rounds / trial_reservations / runs / gates）；
# 只有"留出段领取"允许一张只记领取的表。
_CLAIMS_DDL = """
CREATE TABLE IF NOT EXISTS b2_holdout_claims(
  claim_id         TEXT NOT NULL PRIMARY KEY,
  holdout_identity TEXT NOT NULL UNIQUE,
  content_sha256   TEXT NOT NULL,
  round_id         TEXT NOT NULL,
  purpose          TEXT NOT NULL,
  custodian        TEXT NOT NULL,
  frozen_ref       TEXT NOT NULL,
  claimed_utc      TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'claimed',
  released_utc     TEXT,
  finished_utc     TEXT
)
"""
STRATEGY_REF = "mt5quant.research.iterate.strategies:Er24Router"
# 代码指纹的入口模块（评审 RS3）：策略 + 会改变数字的评估/编排文件
FINGERPRINT_REFS = (
    STRATEGY_REF,
    "mt5quant.research.iterate.evaluator:build_costs",
    "mt5quant.research.iterate.walkforward:plan_monthly_windows",
    "mt5quant.research.iterate.round1:evaluate_slot",
    "mt5quant.research.iterate.runner:run_round1",
    "mt5quant.research.iterate.spread_input:load_spread_model",
    "mt5quant.research.iterate.official:OfficialTrialLedger",
    "mt5quant.research.iterate.ledger:ShadowTrialLedger",
    "mt5quant.research.iterate.data:load_dev_view",
    "mt5quant.research.iterate.stats:performance",
)
OFFICIAL_LEDGER_UID = "official-sqlite"
DIAG_GATE = "B2.diagnostics"        # 多重检验诊断落在 gates（评审 TR2：重放 / 续跑时逐项核对）
DIAGNOSTIC_GATES = ("B2.g0", "B2.dev_segment", DIAG_GATE)   # 每个 run 应有的三条诊断关卡


class OfficialLedgerError(RuntimeError):
    """正式台账不可用、轮次未开启或已关闭。"""


class ClaimsTableMissingError(OfficialLedgerError):
    """生产语义下 b2_holdout_claims 表不存在——领取入口即停（T243-a：缺表不再懒建/静默）。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def code_fingerprint(repo_root) -> str:
    """代码指纹：FINGERPRINT_REFS 各模块及其项目内导入闭包的 git blob 哈希
    （cards.strategy_fingerprint 同一算法；研究子代理与主会话共用——试次身份必须含代码）。"""
    files: set = set()
    for ref in FINGERPRINT_REFS:
        files.update(strategy_files(ref))
    return strategy_fingerprint(STRATEGY_REF, repo_root=repo_root, files=sorted(files))


class OfficialTrialLedger:
    """正式台账适配层（实现 TrialGate 接口）。用完 close()。"""

    ledger_kind = OFFICIAL_LEDGER_UID

    def __init__(self, path: str, *, round_id: str, actor: str = "b2-iterate",
                 create: bool = False, sandbox: bool = False, on_released=None):
        """``sandbox=True`` 才允许懒建领取表、且发放可以没有锚钩子（测试/彩排）；
        缺省为生产语义：构造时即查领取表（缺表 fail-fast，不等整轮算完的汇总）、
        缺表即停、发放必须注册 ``on_released`` 钩子（T243-a；独立评审 2026-12-02 必改 7）。"""
        if not round_id:
            raise ValueError("必须给出已开启的 round_id")
        if on_released is not None and not callable(on_released):
            raise ValueError("on_released 须为可调用对象 on_released(claim_id) -> None")
        self.round_id = str(round_id)
        self.actor = str(actor)
        self._sandbox = bool(sandbox)
        self._on_released = on_released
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
        if not self._sandbox and not self._claims_table_exists():
            self._ledger.close()
            raise ClaimsTableMissingError(
                "b2_holdout_claims 表不存在——生产语义构造即停（fail-fast：不等整轮"
                "计算后的汇总；建表走库外锚工具 b2_claims_anchor.py --create-empty）")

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
        """计算前占位 → 正式台账 reserve_trial（预算从轮次读，调用方改不了）。
        同身份幂等：已存在的占位（不论阶段）原样返回，不占新额度。"""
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

    def has_run(self, card_id: str) -> bool:
        """该卡在本轮是否已有成功的 runs 行（续跑时不重复写）。"""
        row = self._ledger.conn.execute(
            "SELECT 1 FROM runs WHERE round_id=? AND card_id=? AND json_extract("
            "metrics_json, '$.ok') = 1 LIMIT 1", (self.round_id, card_id)).fetchone()
        return row is not None

    def stored_payload(self, card_id: str) -> dict | None:
        """该卡在本轮最近一条成功运行的 metrics 载荷（续跑时取回核对）；没有 → None。"""
        row = self._ledger.conn.execute(
            "SELECT metrics_json FROM runs WHERE round_id=? AND card_id=? AND json_extract("
            "metrics_json, '$.ok') = 1 ORDER BY run_id DESC LIMIT 1",
            (self.round_id, card_id)).fetchone()
        if row is None:
            return None
        import json
        return json.loads(row[0]).get("metrics")

    def primary_n(self, continues_family="") -> int:
        return int(self._ledger.primary_test_n(continues_family)["n"])

    def primary_n_outside_round(self, continues_family="") -> dict:
        """正式主检验 N 的起点，**不含本轮自己的 run**（评审 TR2）：按正式身份取一次
        去重**并集**——"除本轮外的跨轮成功研究身份" ∪ "延续谱系的轮外成功研究身份"
        （T242/裁决点 5：continues_family 接受旧单串或谱系列表，如组合候选的
        ["H002","H005"]；两族/轮内轮外的跨族与跨集重复身份都只计一次）。同一条命令
        干净跑、续跑、重放读到的起点相同；本轮的非 voided 占位由调用方另加。
        T242/codex B-3：组成走 Ledger.primary_composition 这**唯一实现**（与
        primary_test_n / bt._v3_n_composition 共用），本快照交集为 0 也不允许
        回到相加实现。键口径只读，不改正式台账。"""
        led = self._ledger
        comp = led.primary_composition(continues_family,
                                       exclude_round=self.round_id)
        own = int(led.round_n_dedup(self.round_id))
        return {"n": comp["n"],
                "project_n_dedup_rounds": comp["project_n_dedup_rounds"],
                "lineage_n_dedup": comp["lineage_n_dedup"],
                "lineage_rounds_intersection": comp["lineage_rounds_intersection"],
                "continues_families": comp["continues_families"],
                "this_round_dedup_runs": own,
                "note": "起点 = 跨轮（不含本轮）∪ 延续谱系轮外的八元键并集"
                        "（跨族/跨集重复只计一次；codex B-3 唯一组成实现）；"
                        "本轮非 voided 占位由编排器另加"}

    # ---- 关卡与诊断（续跑补齐，评审 / 裁决六 A 节） ----
    def run_id_of(self, card_id: str) -> int | None:
        """该卡在本轮最近一条成功 run 的 run_id；没有 → None。"""
        row = self._ledger.conn.execute(
            "SELECT run_id FROM runs WHERE round_id=? AND card_id=? AND json_extract("
            "metrics_json, '$.ok') = 1 ORDER BY run_id DESC LIMIT 1",
            (self.round_id, card_id)).fetchone()
        return None if row is None else int(row[0])

    def gates_of(self, run_id: int) -> dict:
        """{gate: details}：该 run 已写入的关卡。"""
        rows = self._ledger.conn.execute(
            "SELECT gate, details_json FROM gates WHERE run_id=?", (int(run_id),)).fetchall()
        import json
        return {r[0]: json.loads(r[1]) for r in rows}

    def stored_diag(self, card_id: str) -> dict | None:
        """该卡已落盘的多重检验诊断（没有 → None）。"""
        rid = self.run_id_of(card_id)
        if rid is None:
            return None
        return self.gates_of(rid).get(DIAG_GATE)

    # ---- 留出段领取（同库只记领取的表） ----
    def _claims_table_exists(self) -> bool:
        return self._ledger.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name="
            "'b2_holdout_claims'").fetchone() is not None

    def _claims(self) -> sqlite3.Connection:
        if self._claims_conn is None:
            if not self._claims_table_exists():
                if not self._sandbox:
                    raise ClaimsTableMissingError(
                        "b2_holdout_claims 表不存在——生产领取入口即停（建表走库外锚工具 "
                        "b2_claims_anchor.py --create-empty，不经本适配层懒建）")
            conn = sqlite3.connect(self._ledger.path, timeout=30.0)
            conn.isolation_level = None
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(_CLAIMS_DDL)
            conn.execute("COMMIT")
            self._claims_conn = conn
        return self._claims_conn

    def claim_record(self, claim_id: str) -> dict | None:
        if not self._claims_table_exists():
            if not self._sandbox:
                raise ClaimsTableMissingError(
                    "b2_holdout_claims 表不存在——生产领取入口即停（claims()/claim_record"
                    " 缺表不再静默返回空）")
            return None
        r = self._ledger.conn.execute(
            "SELECT claim_id, holdout_identity, content_sha256, purpose, custodian,"
            " frozen_ref, claimed_utc, status FROM b2_holdout_claims WHERE claim_id=?",
            (claim_id,)).fetchone()
        if r is None:
            return None
        return {"claim_id": r[0], "identity": r[1], "content_sha256": r[2],
                "purpose": r[3], "custodian": r[4], "frozen_ref": r[5],
                "claimed_at": r[6], "status": r[7], "ledger": OFFICIAL_LEDGER_UID,
                "ledger_uid": OFFICIAL_LEDGER_UID}

    def claims(self, identity: str | None = None) -> list[HoldoutClaim]:
        if not self._claims_table_exists():
            if not self._sandbox:
                raise ClaimsTableMissingError(
                    "b2_holdout_claims 表不存在——生产领取入口即停（claims() 缺表不再"
                    "静默返回 []；建表与锚定由主会话经库外锚工具执行）")
            return []
        sql = ("SELECT claim_id FROM b2_holdout_claims"
               + ("" if identity is None else " WHERE holdout_identity=?"))
        args = () if identity is None else (identity,)
        ids = [r[0] for r in self._ledger.conn.execute(sql, args).fetchall()]
        return [self._as_claim(self.claim_record(cid)) for cid in ids]

    def claim_status(self, claim_id: str) -> str | None:
        rec = self.claim_record(claim_id)
        return None if rec is None else rec["status"]

    @staticmethod
    def _as_claim(rec: dict) -> HoldoutClaim:
        return HoldoutClaim(**{k: rec[k] for k in (
            "claim_id", "identity", "content_sha256", "ledger", "ledger_uid", "status",
            "purpose", "custodian", "frozen_ref", "claimed_at")})

    def claim_holdout(self, data_root, symbol: str, timeframe: str, *, frozen_ref: str,
                      custodian: str, purpose: str = "") -> HoldoutClaim:
        """领取前记账；固定身份与内容指纹由库自己算（data.claim_binding，评审 TS5）；同一固定
        身份第二次领取被 UNIQUE 约束拒绝（失败也计用）。"""
        if not frozen_ref or not custodian:
            raise ValueError("领取留出段须给出 frozen_ref、custodian")
        binding = claim_binding(data_root, symbol, timeframe)
        identity, content_sha256 = binding["identity"], binding["content_sha256"]
        conn = self._claims()
        claim_id = f"b2h-{uuid.uuid4().hex[:16]}"
        now = _now()
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "INSERT INTO b2_holdout_claims(claim_id, holdout_identity, content_sha256,"
                " round_id, purpose, custodian, frozen_ref, claimed_utc, status)"
                " VALUES (?,?,?,?,?,?,?,?, 'claimed')",
                (claim_id, identity, content_sha256, self.round_id, purpose, custodian,
                 frozen_ref, now))
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as e:
            conn.execute("ROLLBACK")
            raise HoldoutAlreadyClaimedError(
                "这段留出段已被领取过（整项研究只能用一次；失败也计用）——拒绝") from e
        return HoldoutClaim(claim_id=claim_id, identity=identity,
                            content_sha256=content_sha256, ledger=OFFICIAL_LEDGER_UID,
                            ledger_uid=OFFICIAL_LEDGER_UID, status=CLAIM_OPEN,
                            purpose=purpose, custodian=custodian, frozen_ref=frozen_ref,
                            claimed_at=now)

    def release_holdout(self, claim_id: str) -> None:
        """发放数据之前原子地记为 released（裁决五第 7 项）：只能从 claimed 且只此一次。
        T243-a：生产模式必须先注册 ``on_released`` 钩子，未注册即拒绝发放（在写库之前）；
        钩子在 COMMIT 之后、本方法返回之前同步调用——生产适配器用它完成发放锚与持久
        回执（裁决第 5 节：先手工 release 再调 loader 仍被拒，等 loader 返回再锚则已读数）。"""
        conn = self._claims()     # 生产缺表在此即停（ClaimsTableMissingError）；沙盒懒建
        if not self._sandbox and self._on_released is None:
            raise HoldoutAccessError(
                "生产模式下发放必须先注册发放锚钩子 on_released（在 release_holdout 的"
                " COMMIT 之后同步完成发放锚与持久回执）——未注册即拒绝发放")
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE b2_holdout_claims SET status=?, released_utc=? WHERE claim_id=?"
            " AND status='claimed'", (CLAIM_RELEASED, _now(), claim_id))
        if cur.rowcount != 1:
            conn.execute("ROLLBACK")
            raise HoldoutAccessError(
                f"凭证 {claim_id} 不存在或不是 claimed（{self.claim_status(claim_id)!r}）"
                "——不能发放")
        conn.execute("COMMIT")
        if self._on_released is not None:
            self._on_released(claim_id)   # COMMIT 之后、返回（读行情的下一行）之前

    def finish_holdout(self, claim_id: str, status: str) -> None:
        """结算：只能从 released 到 revealed 或 failed；不可逆。"""
        if status not in CLAIM_DONE:
            raise ValueError(f"结算状态须为 {CLAIM_DONE} 之一，收到 {status!r}")
        conn = self._claims()
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE b2_holdout_claims SET status=?, finished_utc=? WHERE claim_id=?"
            " AND status='released'", (status, _now(), claim_id))
        if cur.rowcount != 1:
            conn.execute("ROLLBACK")
            raise HoldoutAccessError(
                f"凭证 {claim_id} 不存在或不是 {CLAIM_RELEASED}"
                f"（{self.claim_status(claim_id)!r}）——不能这样结算")
        conn.execute("COMMIT")
