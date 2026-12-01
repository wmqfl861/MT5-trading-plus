"""B2 迭代线：影子台账（JSONL）——预算落盘且调用方改不了、计算前占位与阶段机、
留出段只能领取一次（失败也计用）、既往探索台账只读、哈希链。"""
import hashlib
import json

import pytest

from mt5quant.research.iterate.data import (
    HoldoutAccessError,
    HoldoutAlreadyClaimedError,
)
from mt5quant.research.iterate.ledger import (
    LedgerBudgetError,
    LedgerTamperedError,
    ReservationError,
    ShadowTrialLedger,
    TrialBudgetExceededError,
    canonical_json,
    config_hash,
)

BUDGET = 8


def new(tmp_path, name="shadow.jsonl", **kw) -> ShadowTrialLedger:
    args = {"round_id": "R-T", "max_trials": BUDGET, "actor": "tester"}
    args.update(kw)
    return ShadowTrialLedger(str(tmp_path / name), **args)


# ---------------------------------------------------------------- 预算落盘

def test_budget_is_written_in_header_and_cannot_be_changed(tmp_path):
    led = new(tmp_path)
    assert led.budget() == BUDGET and led.used() == 0 and led.remaining() == BUDGET
    rows = led.rows()
    assert rows[0]["kind"] == "header" and rows[0]["max_trials"] == BUDGET
    assert rows[0]["round_id"] == "R-T"
    again = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))          # 只读回
    assert again.budget() == BUDGET and again.round_id == "R-T"
    same = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=BUDGET)
    assert same.budget() == BUDGET
    with pytest.raises(LedgerBudgetError):                             # 想改预算
        ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-T", max_trials=200)
    with pytest.raises(LedgerBudgetError):                             # 想换轮次号
        ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id="R-OTHER", max_trials=BUDGET)
    with pytest.raises(ValueError):                                    # 新建必须给预算
        new(tmp_path, "x.jsonl", max_trials=None)
    for bad in (0, -1, True, 2.7, "8"):
        with pytest.raises(ValueError):
            new(tmp_path, f"bad{bad!r}.jsonl", max_trials=bad)
    with pytest.raises(FileNotFoundError):
        ShadowTrialLedger(str(tmp_path / "missing.jsonl"), create=False)


# ---------------------------------------------------------------- 占位与阶段机

def test_reserve_before_compute_and_budget_exhaustion(tmp_path):
    led = new(tmp_path)
    first = led.reserve("k1", identity_digest="d1")
    assert first["stage"] == "started"
    assert led.reserve("k1") == first                        # 同身份幂等，不占新名额
    assert led.used() == 1
    for i in range(2, BUDGET + 1):
        led.reserve(f"k{i}")
    assert led.used() == BUDGET and led.remaining() == 0
    with pytest.raises(TrialBudgetExceededError):
        led.reserve("k9")                                    # 预算用尽：不写任何行
    assert len(led.rows("trial_reserve")) == BUDGET
    with pytest.raises(ValueError):
        led.reserve("")


def test_stage_machine_mirrors_official_ledger(tmp_path):
    led = new(tmp_path)
    r = led.reserve("k1")["reservation_id"]
    assert led.advance(r, "reached_primary")["stage"] == "reached_primary"
    assert led.advance(r, "reached_primary")["stage"] == "reached_primary"   # 幂等
    with pytest.raises(ReservationError):
        led.advance(r, "voided")                             # 到达主检验后不能退还名额
    with pytest.raises(ReservationError):
        led.advance(r, "started")
    assert led.advance(r, "completed")["stage"] == "completed"
    with pytest.raises(ReservationError):
        led.advance(r, "failed")                             # 终态不能再改
    r2 = led.reserve("k2")["reservation_id"]
    with pytest.raises(ReservationError):
        led.advance(r2, "failed")                            # started 只能到 reached_primary / voided
    assert led.advance(r2, "voided")["stage"] == "voided"
    assert led.used() == 1                                   # voided 不计
    revived = led.reserve("k2")                              # voided 后重新占位
    assert revived["stage"] == "started" and led.used() == 2
    with pytest.raises(ReservationError):
        led.advance(999, "completed")
    with pytest.raises(ReservationError):
        led.advance(r, "bogus")
    with pytest.raises(ReservationError):
        led.record_trial(led.reserve("k3")["reservation_id"], {"a": 1})   # 未达主检验不能写结果


def test_record_trial_after_primary(tmp_path):
    led = new(tmp_path)
    r = led.reserve("k1")["reservation_id"]
    led.advance(r, "reached_primary")
    row = led.record_trial(r, {"metrics": {"x": 1.0}})
    assert row["kind"] == "trial" and row["trial_key"] == "k1"
    # 续跑时取回核对：只去掉行的书目键；trial_key 本身是载荷的一部分，保留
    assert led.stored_payload("k1") == {"trial_key": "k1", "metrics": {"x": 1.0}}
    assert led.stored_payload("never") is None
    with pytest.raises(ReservationError):
        led.record_trial(r, {"metrics": {"x": 2.0}})              # 不重复写（评审 RR2）
    led.advance(r, "failed")                                      # 主检验后失败：名额不回收
    assert led.used() == 1
    with pytest.raises(ReservationError):
        led.record_trial(led.reserve("k3")["reservation_id"], {"a": 1})   # 未达主检验不能写结果


def test_voided_reservation_frees_budget_only_before_primary(tmp_path):
    led = new(tmp_path, max_trials=1)
    r = led.reserve("k1")["reservation_id"]
    with pytest.raises(TrialBudgetExceededError):
        led.reserve("k2")
    led.advance(r, "voided")
    assert led.reserve("k2")["stage"] == "started"


# ---------------------------------------------------------------- 留出段领取

CUSTODY = {"frozen_ref": "card:v", "custodian": "custodian-t"}


def _store(tmp_path, name="s", seed=1):
    from mt5quant.research.iterate import synthetic
    times = synthetic.synth_times(start="2022-01-01")
    bars = synthetic.synth_bars(times, seed=seed)
    payload, wm = synthetic.synth_spread_payload()
    return synthetic.write_store(tmp_path / name, bars, payload=payload, watermarks=wm)


def test_holdout_can_be_claimed_once_failure_counts(tmp_path):
    led = new(tmp_path)
    root = _store(tmp_path)
    c = led.claim_holdout(root, "XAUUSD", "H1", purpose="review", **CUSTODY)
    assert c.status == "claimed" and len(c.identity) == 64 and c.ledger == "shadow-jsonl"
    from mt5quant.research.iterate.data import series_identity
    assert c.ledger_uid == led.ledger_uid
    assert c.content_sha256 == series_identity(root, "XAUUSD", "H1")["export_sha256"]
    assert [x.claim_id for x in led.claims()] == [c.claim_id]
    assert led.claim_record(c.claim_id)["status"] == "claimed"
    assert led.claims("other") == [] and led.claim_status("nope") is None
    led.release_holdout(c.claim_id)                              # 发放前记为已用（只能一次）
    assert led.claim_status(c.claim_id) == "released"
    with pytest.raises(HoldoutAccessError):
        led.release_holdout(c.claim_id)
    led.finish_holdout(c.claim_id, "failed")
    assert led.claims(c.identity)[0].status == "failed"
    with pytest.raises(HoldoutAlreadyClaimedError):
        led.claim_holdout(root, "XAUUSD", "H1", purpose="again", **CUSTODY)
    other = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))
    assert other.claims(c.identity)[0].status == "failed"
    assert other.ledger_uid == led.ledger_uid
    root_b = _store(tmp_path, "b", seed=2)                     # 不同内容的库 = 另一段（这里只为拿第二张凭证）
    before = len(other.claims())
    with pytest.raises(HoldoutAlreadyClaimedError):           # 固定身份相同（品种/周期/区间）→ 仍拒
        other.claim_holdout(root_b, "XAUUSD", "H1", purpose="other segment", **CUSTODY)
    assert len(other.claims()) == before
    with pytest.raises(HoldoutAccessError):
        other.finish_holdout(c.claim_id, "revealed")        # 不能二次结算
    with pytest.raises(HoldoutAccessError):
        other.finish_holdout("nope", "revealed")
    with pytest.raises(ValueError):
        other.finish_holdout(c.claim_id, "done")
    with pytest.raises(ValueError):
        other.claim_holdout(root, "XAUUSD", "H1", purpose="p", frozen_ref="", custodian="a")


def test_header_carries_ledger_uid_and_old_header_is_refused(tmp_path):
    led = new(tmp_path)
    led.reserve("k1")
    rows = led.rows()
    assert len(rows) == 2
    assert len(rows[0]["ledger_uid"]) == 32 and rows[0]["protocol"] == "b2-shadow-v2"
    del rows[0]["ledger_uid"]                                    # 旧版 header：没有台账标识
    rows[0].pop("row_hash")                                      # 重算链，让它是一份"合法的旧文件"
    rows[0]["row_hash"] = hashlib.sha256(canonical_json(rows[0]).encode()).hexdigest()
    rows[1]["prev_hash"] = rows[0]["row_hash"]
    rows[1].pop("row_hash")
    rows[1]["row_hash"] = hashlib.sha256(canonical_json(rows[1]).encode()).hexdigest()
    write_lines(tmp_path, [canonical_json(r) for r in rows])
    with pytest.raises(LedgerBudgetError):
        ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))


# ---------------------------------------------------------------- 既往探索台账只读

def test_legacy_ledger_without_header_is_read_only(tmp_path):
    rows = []
    prev = ""
    for i, rec in enumerate(({"kind": "observed_in_sample", "who": "x"},
                             {"kind": "trial", "trial_id": "t1", "metrics": {}}), start=1):
        row = {"seq": i, "prev_hash": prev, "written_at_utc": "2026-11-30T00:00:00+00:00", **rec}
        row["row_hash"] = hashlib.sha256(canonical_json(row).encode()).hexdigest()
        prev = row["row_hash"]
        rows.append(row)
    path = tmp_path / "legacy.jsonl"
    path.write_text("\n".join(canonical_json(r) for r in rows) + "\n", encoding="utf-8")
    led = ShadowTrialLedger(str(path))
    assert led.budget() is None and len(led.rows()) == 2 and led.verify() == 2
    for call in (lambda: led.reserve("k"), lambda: led.claim_holdout(".", "X", "H1", purpose="p", **CUSTODY),
                 lambda: led.append_observed_in_sample(who="w", code_version={}, symbol="XAUUSD",
                                                       segment="dev", metrics_seen=["x"])):
        with pytest.raises(LedgerBudgetError):
            call()


# ---------------------------------------------------------------- 链与卫生

def test_hash_chain_and_tampering(tmp_path):
    led = new(tmp_path)
    led.append_observed_in_sample(who="w", code_version={"commit": "abc"}, symbol="XAUUSD",
                                  segment="dev", metrics_seen=["a", "b"])
    led.reserve("k1")
    rows = led.rows()
    assert [r["seq"] for r in rows] == [1, 2, 3]
    assert rows[1]["prev_hash"] == rows[0]["row_hash"]
    assert rows[2]["prev_hash"] == rows[1]["row_hash"]
    assert rows[1]["metrics_seen"] == ["a", "b"] and rows[1]["code_version"] == {"commit": "abc"}
    assert led.verify() == 3
    anchor = led.chain_anchor()                                  # 评审 S2：链外锚
    assert anchor["rows"] == 3 and anchor["chain_head"] == rows[-1]["row_hash"]
    assert anchor["file_sha256"] == hashlib.sha256(
        (tmp_path / "shadow.jsonl").read_bytes()).hexdigest()
    assert anchor["ledger_uid"] == led.ledger_uid
    lines = path_lines(tmp_path)
    bad = json.loads(lines[1])
    bad["who"] = "someone-else"
    write_lines(tmp_path, [lines[0], json.dumps(bad), lines[2]])
    with pytest.raises(LedgerTamperedError):
        ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))
    write_lines(tmp_path, [lines[0], lines[2]])
    with pytest.raises(LedgerTamperedError):
        ShadowTrialLedger(str(tmp_path / "shadow.jsonl")).verify()


def test_ledger_never_stores_caller_paths(tmp_path):
    led = new(tmp_path)
    led.reserve("k1", identity_digest="d")
    text = (tmp_path / "shadow.jsonl").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and "C:" not in text


def test_config_hash_is_canonical():
    assert config_hash({"a": 1, "b": [1, 2]}) == config_hash({"b": [1, 2], "a": 1})
    assert config_hash({"a": 1}) != config_hash({"a": 2})


def path_lines(tmp_path):
    return (tmp_path / "shadow.jsonl").read_text(encoding="utf-8").splitlines()


def write_lines(tmp_path, lines):
    (tmp_path / "shadow.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 多重检验诊断落盘（评审 TR2）

def test_diag_is_written_once_after_primary_and_read_back(tmp_path):
    led = new(tmp_path)
    rid = led.reserve("k1")["reservation_id"]
    with pytest.raises(Exception):
        led.record_diag("k1", {"n_trials": 81})                # 未达主检验不能写
    led.advance(rid, "reached_primary")
    led.record_diag("k1", {"n_trials": 81, "dsr_v0": {"probability": 0.5}})
    assert led.stored_diag("k1") == {"n_trials": 81, "dsr_v0": {"probability": 0.5}}
    assert led.stored_diag("nope") is None
    with pytest.raises(ReservationError):
        led.record_diag("k1", {"n_trials": 88})                # 不重复写
    reopened = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"))
    assert reopened.stored_diag("k1") == {"n_trials": 81, "dsr_v0": {"probability": 0.5}}
    assert reopened.verify() == len(reopened.rows()) and len(reopened.rows("trial_diag")) == 1
