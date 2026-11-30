"""B2 迭代线：正式台账适配层（临时库）——占位走正式台账的 reserve_trial、预算从轮次读
（调用方改不了）、阶段机与正式台账相同、runs/gates 落库、留出段领取在同库只记一次
（失败也计用）、不占用 G5。不碰主工作区的正式台账。"""
import sqlite3

import pytest

from mt5quant.research.iterate import runner
from mt5quant.research.iterate.official import (
    OfficialLedgerError,
    OfficialTrialLedger,
    code_fingerprint,
)
from mt5quant.research.iterate.data import HoldoutAccessError, HoldoutAlreadyClaimedError
from mt5quant.research.ledger import (
    Ledger,
    TrialBudgetExceededError,
    TrialReservationConsistencyError,
)

ROUND = "R-B2-TEST"


def open_round(path, *, budget: int = 8, round_id: str = ROUND) -> None:
    with Ledger(str(path)) as led:
        led.record_round_open(
            round_id=round_id, candidates=["C900"], trial_budget=budget, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C900": {}}, toml_sha256="0" * 64,
            git_commit="1" * 40)


def run_kw(i: int) -> dict:
    return {"card_id": f"C900-{i}", "card_version": 1, "strategy": "m:C", "params": {"i": i},
            "symbol": "XAUUSD", "timeframe": "H1", "data_first": "2017-01-01T00:00:00",
            "data_last": "2023-10-23T23:00:00", "data_sha256": "v2:abc", "engine_version": "A-1.7",
            "cost_model_version": "spread-only", "gates_hash": "g" * 64,
            "metrics": {"ok": True, "i": i}, "strategy_sha": "s" * 64}


def test_round_must_be_registered_and_open(tmp_path):
    path = tmp_path / "ledger.sqlite"
    with pytest.raises(OfficialLedgerError):
        OfficialTrialLedger(str(path), round_id=ROUND)
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND) as ad:
        assert ad.budget() == 8 and ad.used() == 0 and ad.round_id == ROUND
    with Ledger(str(path)) as led:
        led.record_round_close(ROUND)
    with pytest.raises(OfficialLedgerError):
        OfficialTrialLedger(str(path), round_id=ROUND)
    with pytest.raises(OfficialLedgerError):
        OfficialTrialLedger(str(tmp_path / "nope.sqlite"), round_id=ROUND)
    with pytest.raises(ValueError):
        OfficialTrialLedger(str(path), round_id="")


def test_reserve_goes_through_official_ledger_and_budget_comes_from_round(tmp_path):
    path = tmp_path / "ledger.sqlite"
    open_round(path, budget=8)
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test") as ad:
        first = ad.reserve("key-1", identity_digest="d1")
        assert first["stage"] == "started" and first["actor"] == "b2-test"
        assert ad.reserve("key-1")["reservation_id"] == first["reservation_id"]   # 幂等
        for i in range(2, 9):
            ad.reserve(f"key-{i}")
        assert ad.used() == 8 and ad.remaining() == 0
        with pytest.raises(TrialBudgetExceededError):          # 正式台账拒绝；预算在轮次里
            ad.reserve("key-9")
        with Ledger(str(path)) as led:                          # 直接核对正式台账的表
            assert led.round_n_trials(ROUND) == 8
            assert led.round(ROUND)["trial_budget"] == 8
            assert led.trial_reservation(ROUND, "key-9") is None


def test_stage_machine_is_the_official_one(tmp_path):
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND) as ad:
        rid = ad.reserve("k")["reservation_id"]
        assert ad.advance(rid, "reached_primary")["stage"] == "reached_primary"
        with pytest.raises(ValueError):
            ad.advance(rid, "voided")                           # 主检验后不回收名额
        with pytest.raises(ValueError):
            ad.advance(rid, "bogus")
        assert ad.advance(rid, "completed")["stage"] == "completed"
        r2 = ad.reserve("k2")["reservation_id"]
        with pytest.raises(ValueError):
            ad.advance(r2, "failed")
        assert ad.advance(r2, "voided")["stage"] == "voided"
        assert ad.used() == 1
        assert ad.reservation("k2")["stage"] == "voided"
        assert ad.verify_chain() == []


def test_runs_and_gates_are_recorded_with_round_and_backstop(tmp_path):
    path = tmp_path / "ledger.sqlite"
    open_round(path, budget=1)
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test") as ad:
        rid = ad.reserve("k1")["reservation_id"]
        run_id = ad.record_run(**run_kw(1))
        ad.record_gate(run_id, "B2.g0", True, {"probes": 100})
        ad.record_gate(run_id, "B2.dev_segment", False, {"passed": False})
        # 第 2 条成功行没有占位：正式台账的对账后盾整体回滚
        with pytest.raises(TrialReservationConsistencyError):
            ad.record_run(**run_kw(2))
        with pytest.raises(TrialBudgetExceededError):
            ad.reserve("k2")                                      # 预算 1 已用
        ad.advance(rid, "reached_primary")
        ad.advance(rid, "failed")                                 # 主检验后失败不回收
        ad.record_run(**{**run_kw(1), "metrics": None, "error": "boom"})   # 失败行如实留痕
    with Ledger(str(path)) as led:
        assert led.round_n_trials(ROUND) == 1
        rows = led.conn.execute(
            "SELECT card_id, round_id, run_class, actor FROM runs ORDER BY run_id").fetchall()
        assert [(r[0], r[1], r[2], r[3]) for r in rows] == [
            ("C900-1", ROUND, "research", "b2-test"), ("C900-1", ROUND, "research", "b2-test")]
        gates = led.conn.execute("SELECT gate, passed FROM gates ORDER BY gate").fetchall()
        assert [tuple(g) for g in gates] == [("B2.dev_segment", 0), ("B2.g0", 1)]
        assert led.verify_chain() == []


CUSTODY = {"content_sha256": "c" * 64, "frozen_ref": "card:v", "custodian": "custodian-t"}


def test_holdout_claim_is_atomic_across_connections_and_counts_once(tmp_path):
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND) as a, \
            OfficialTrialLedger(str(path), round_id=ROUND) as b:
        assert a.claims() == []                                  # 还没建表也算没有领取
        claim = a.claim_holdout("identity-1", purpose="two-year review", **CUSTODY)
        assert claim.status == "claimed" and claim.ledger == "official-sqlite"
        assert claim.ledger_uid == "official-sqlite" and claim.content_sha256 == "c" * 64
        assert [c.identity for c in b.claims()] == ["identity-1"]
        assert a.claim_record(claim.claim_id)["frozen_ref"] == "card:v"
        with pytest.raises(HoldoutAlreadyClaimedError):          # 另一个连接、同一身份
            b.claim_holdout("identity-1", purpose="again", **CUSTODY)
        with pytest.raises(HoldoutAccessError):                  # 还没发放，不能结算
            b.finish_holdout(claim.claim_id, "failed")
        b.release_holdout(claim.claim_id)                          # 发放前原子记为已用（只能一次）
        with pytest.raises(HoldoutAccessError):
            a.release_holdout(claim.claim_id)
        b.finish_holdout(claim.claim_id, "failed")                # 失败也计用
        with pytest.raises(HoldoutAlreadyClaimedError):
            a.claim_holdout("identity-1", purpose="again", **CUSTODY)
        with pytest.raises(HoldoutAccessError):
            a.finish_holdout(claim.claim_id, "revealed")          # 不能二次结算
        with pytest.raises(HoldoutAccessError):
            a.finish_holdout("nope", "revealed")
        with pytest.raises(ValueError):
            a.finish_holdout("x", "done")
        with pytest.raises(ValueError):
            a.claim_holdout("", purpose="p", **CUSTODY)
    # 重开（跨进程/跨轮的形态）：仍然拒绝；不占用 G5 的 lockbox_uses；哈希链完好
    with OfficialTrialLedger(str(path), round_id=ROUND) as again:
        assert [c.status for c in again.claims("identity-1")] == ["failed"]
        with pytest.raises(HoldoutAlreadyClaimedError):
            again.claim_holdout("identity-1", purpose="later round", **CUSTODY)
        assert again.verify_chain() == []
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM lockbox_uses").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM b2_holdout_claims").fetchone()[0] == 1
        assert conn.execute("SELECT status, released_utc, finished_utc FROM b2_holdout_claims"
                            ).fetchone()[0] == "failed"
    finally:
        conn.close()


def test_primary_n_code_fingerprint_and_stored_payload(tmp_path):
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND) as ad:
        ad.reserve("k1")
        assert not ad.has_run("C900-1") and ad.stored_payload("C900-1") is None
        ad.record_run(**run_kw(1))
        ad.record_run(**{**run_kw(1), "metrics": None, "error": "boom"})    # 失败行不算
        assert ad.has_run("C900-1") and ad.stored_payload("C900-1") == {"ok": True, "i": 1}
        assert ad.primary_n() >= 1                                # 轮次内去重研究试验
        assert ad.primary_n("H002") == ad.primary_n()              # 不延续谱系 → 起点相同
    fp = code_fingerprint(runner.REPO_ROOT)
    assert len(fp) == 64 and int(fp, 16) >= 0
    assert fp == code_fingerprint(runner.REPO_ROOT)                # 同一份代码同一个指纹


def test_code_fingerprint_covers_evaluation_and_orchestration_files():
    """评审 RS3：评估、滚动、协议、编排、成本装配、点差输入、台账适配都进指纹。"""
    from mt5quant.research.cards import strategy_files
    from mt5quant.research.iterate.official import FINGERPRINT_REFS
    names: set[str] = set()
    for ref in FINGERPRINT_REFS:
        names.update(p.name for p in strategy_files(ref))
    assert {"evaluator.py", "walkforward.py", "round1.py", "runner.py", "strategies.py",
            "library.py", "spread_input.py", "official.py", "ledger.py", "data.py",
            "stats.py", "regime.py", "features.py", "engine_a.py"} <= names
    # 只改评估/编排文件也会改指纹：注入文件集的算法对文件内容敏感
    from mt5quant.research.cards import strategy_fingerprint
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "a.py", Path(d) / "b.py"
        a.write_text("x = 1\n", encoding="utf-8")
        b.write_text("y = 2\n", encoding="utf-8")
        f1 = strategy_fingerprint("m:C", repo_root=runner.REPO_ROOT, files=[a, b])
        b.write_text("y = 3\n", encoding="utf-8")
        f2 = strategy_fingerprint("m:C", repo_root=runner.REPO_ROOT, files=[a, b])
        assert f1 != f2


def test_runner_refuses_ledger_whose_budget_is_not_the_preregistered_one(tmp_path):
    path = tmp_path / "ledger.sqlite"
    open_round(path, budget=20)
    from mt5quant.research.iterate import round1 as proto
    cards = {s: (f"C-{s}", 1) for s in proto.EVALUABLE_SLOTS}
    with OfficialTrialLedger(str(path), round_id=ROUND) as ad:
        with pytest.raises(runner.ProtocolError, match="预算"):
            runner.run_round1(data_root=str(tmp_path), ledger=ad, sessions_path="x",
                              git={}, log=lambda *_: None, card_map=cards)
        assert ad.used() == 0                                               # 拒绝发生在任何占位之前


def test_card_map_must_cover_every_evaluable_slot(tmp_path):
    """评审 RR2：卡号映射只查非空不够——缺任何一个可评估名额都在占位之前拒绝。"""
    from mt5quant.research.iterate import round1 as proto
    full = {s: (f"C-{s}", 1) for s in proto.EVALUABLE_SLOTS}
    assert runner.validate_card_map(full) == full
    for missing in proto.EVALUABLE_SLOTS:
        partial = {k: v for k, v in full.items() if k != missing}
        with pytest.raises(runner.ProtocolError, match=missing):
            runner.validate_card_map(partial)
    for bad in ({"no_route": "C-1"}, {"no_route": ("", 1)}, {"no_route": ("C", 0)},
                {"no_route": ("C", True)}, {"no_route": ("C", "1")}):
        with pytest.raises(runner.ProtocolError):
            runner.validate_card_map({**full, **bad})
    with pytest.raises(runner.ProtocolError):
        runner.validate_card_map(None)


def test_holdout_read_via_official_ledger_claim(tmp_path):
    """与 data.load_holdout 的衔接：凭证来自正式台账适配层，发放即计用，结算后不能再读。"""
    import pandas as pd

    from mt5quant.research.iterate import data, synthetic

    root = synthetic.make_synthetic_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    identity = data.holdout_identity("XAUUSD", "H1")
    content = data.series_identity(root, "XAUUSD", "H1")["export_sha256"]
    with OfficialTrialLedger(str(path), round_id=ROUND) as ad:
        claim = ad.claim_holdout(identity, purpose="custodian review", content_sha256=content,
                                 frozen_ref="card:v", custodian="custodian")
        seg = data.load_holdout(root, "XAUUSD", "H1", ledger=ad, claim=claim)
        t = pd.to_datetime(seg["time"])
        assert t.min() >= data.HOLDOUT_START and t.max() < data.EXPECTED_CUTOFF
        assert ad.claim_status(claim.claim_id) == "released"      # 发放即计用，结算之前
        with pytest.raises(HoldoutAccessError):
            data.load_holdout(root, "XAUUSD", "H1", ledger=ad, claim=claim)
        ad.finish_holdout(claim.claim_id, "revealed")
        with pytest.raises(HoldoutAccessError):
            data.load_holdout(root, "XAUUSD", "H1", ledger=ad, claim=claim)
        with pytest.raises(HoldoutAlreadyClaimedError):
            ad.claim_holdout(identity, purpose="next round", content_sha256=content,
                             frozen_ref="card:v", custodian="custodian")
