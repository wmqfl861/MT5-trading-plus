"""B2 领取表库外锚（T243-a）：规范化摘要、创世锚与二次初始化拒绝、历史核验的每一类
拒绝（跳步/删行/终态互换/残缺/截短）、现状核验（未锚定新行/状态多走一步/表不存在）、
三链前缀重放、实例凭据、缺表即停（生产模式）、发放钩子（缺失拒绝、COMMIT 后读数前）、
保管域待办与中断续办、一次性放行编号。合成库 + 临时 SQLite 台账；一次只跑一个 pytest 进程。
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

from mt5quant.research.iterate import claims_anchor as ca
from mt5quant.research.iterate import claims_actions as cact
from mt5quant.research.iterate import claims_custody as cc
from mt5quant.research.iterate import claims_setup as csetup
from mt5quant.research.iterate import claims_schema as cschema
from mt5quant.research.iterate import claims_verify as cv
from mt5quant.research.iterate import data, synthetic
from mt5quant.research.iterate.data import HoldoutAccessError, claim_binding
from mt5quant.research.iterate.official import (
    ClaimsTableMissingError,
    OfficialTrialLedger,
)
from mt5quant.research.ledger import Ledger

REPO_ROOT = Path(__file__).resolve().parents[1]
ROUND = "R-B2-ANCHOR"
HOST, PLABEL = "sb-host", "sandbox/ledger.sqlite"


def _la_module():
    spec = importlib.util.spec_from_file_location(
        "la_mod_t243a", REPO_ROOT / "scripts" / "ledger_anchor.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return synthetic.make_synthetic_store(tmp_path_factory.mktemp("t243a-store") / "store")


def _open_round(db):
    with Ledger(str(db)) as led:
        led.record_round_open(round_id=ROUND, candidates=["C"], trial_budget=8,
                              lockbox_uses_max=1, dsr_trial_scope="rounds_lineage",
                              advance_rule="x", close_rule="x", approved_by="t",
                              evaluation={"C": {}}, toml_sha256="0" * 64,
                              git_commit="1" * 40)


@pytest.fixture()
def sb(tmp_path, store):
    """一台沙盒：合成库 + 临时台账 + 建好的空表 + 初锚 + 保管域。"""
    _open_round(tmp_path / "ledger.sqlite")
    la = tmp_path / "la.md"
    _la_module().write_anchor(la, str(tmp_path / "ledger.sqlite"))
    csetup.create_empty(str(tmp_path / "ledger.sqlite"), str(tmp_path / "pre.sqlite"),
                    host_label=HOST, path_label=PLABEL)
    cust = tmp_path / "custodian"
    csetup.init_genesis(str(tmp_path / "ledger.sqlite"), la, tmp_path / "ba.jsonl",
                    custodian_dir=cust, host_label=HOST, path_label=PLABEL,
                    la_label="sandbox/la.md", ba_label="sandbox/ba.jsonl")
    return {"root": str(store), "db": str(tmp_path / "ledger.sqlite"),
            "tmp": tmp_path, "la": str(la), "ba": str(tmp_path / "ba.jsonl"),
            "cust": str(cust)}


def _ctx(sb):
    return cact.AnchorContext(sb["db"], sb["ba"], sb["cust"], host_label=HOST, path_label=PLABEL)


def _claim(sb):
    return cact.anchor_claim(_ctx(sb), data_root=sb["root"], symbol="XAUUSD",
                           timeframe="H1", round_id=ROUND, purpose="t",
                           custodian="custodian-t", frozen_ref="card:v")


def _register_release(sb, cid, op_id, ref):
    return cc.append_op(sb["cust"], "register", {
        "op_id": op_id, "action": "release", "claim_id": cid, "release_ref": ref,
        "expect_status": "claimed",
        "anchor_tip": ca.read_anchor_file(sb["ba"])[-1]["anchor_hash"],
        "utc": ca.utc_now()})


def _verify(sb, **kw):
    return cv.verify(sb["db"], sb["ba"], host_label=kw.pop("host_label", HOST),
                     path_label=kw.pop("path_label", PLABEL),
                     custodian_dir=sb["cust"], **kw)


def _db_rows(sb):
    conn = sqlite3.connect(sb["db"])
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(
            "SELECT * FROM b2_holdout_claims ORDER BY claim_id COLLATE BINARY")]
    finally:
        conn.close()


def _append_forge(sb, records, *, action="finish", final_status=None, claim_id=None):
    """手工锻造一条锚（历史拒绝用例的直接构造）。"""
    entries = ca.read_anchor_file(sb["ba"])
    latest = entries[-1]["anchor"]
    conn = ca.ro_connect(sb["db"])
    try:
        chains, schema = ca.snapshot_chains(conn), cschema.read_schema_credential(conn)
    finally:
        conn.close()
    obj = ca.build_anchor(seq=latest["seq"] + 1, ledger=latest["ledger"], chains=chains,
                          schema=schema, records=records,
                          snapshot=dict(latest["snapshot"]),
                          evidence={"action": action, "op_id": "forge", "claim_id": claim_id,
                                    "release_ref": None, "final_status": final_status},
                          prev_anchor=entries[-1]["anchor_hash"])
    ca.append_anchor(sb["ba"], obj)


def _truncate(sb, keep_lines):
    lines = Path(sb["ba"]).read_text(encoding="utf-8").splitlines()
    Path(sb["ba"]).write_text("\n".join(lines[:keep_lines]) + "\n", encoding="utf-8")
    return lines


# ---------------------------------------------------------------- 规范化摘要

def test_canonical_empty_digest_and_field_fidelity():
    assert ca.EMPTY_ROWS_SHA256 == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert ca.rows_digest([]) == ca.EMPTY_ROWS_SHA256
    assert ca.canonical({"b": 1, "a": 2}) == b'{"a":2,"b":1}'            # 键序固定
    assert ca.rows_digest([{"x": "A"}]) != ca.rows_digest([{"x": "a"}])  # 大小写原样
    uni = {"x": "αβγ_研究"}
    assert ca.rows_digest([uni]) == ca.rows_digest([json.loads(json.dumps(uni))])
    assert b"\\u03b1" not in ca.canonical(uni)                            # ensure_ascii=False
    assert ca.rows_digest([{"k": None, "z": ""}]) == ca.rows_digest([{"z": "", "k": None}])
    ordered = ca.build_anchor(seq=0, ledger={"host_label": "h", "path_label": "p",
                                             "st_dev": 1, "st_ino": 2}, chains={
        "runs": {"rows": 0, "head": None, "events_le": 0},
        "gates": {"rows": 0, "head": None, "events_le": 0},
        "lockbox_uses": {"rows": 0, "head": None, "events_le": 0}},
        schema={"ddl": "", "ddl_sha256": "0" * 64, "sqlite_schema_sql": "", "user_version": 0,
                "application_id": 0, "sqlite_schema_sql_sha256": "0" * 64},
        records=[{"claim_id": "b2h-Z"}, {"claim_id": "B2h-a"}], snapshot={},
        evidence={"action": "genesis"}, prev_anchor=ca.GENESIS)
    assert [r["claim_id"] for r in ordered["records"]] == ["B2h-a", "b2h-Z"]  # BINARY 升序


# ---------------------------------------------------------------- 创世锚与建表

def test_genesis_shape_and_second_init_refused(sb):
    entries = ca.read_anchor_file(sb["ba"])
    assert len(entries) == 1
    g = entries[0]["anchor"]
    assert g["seq"] == 0 and g["prev_anchor"] == ca.GENESIS
    assert g["row_count"] == 0 and g["records"] == []
    assert g["rows_sha256"] == ca.EMPTY_ROWS_SHA256
    assert g["ledger_anchor_ref"]["last_anchor_hash"] == _la_module()._read_entries(
        sb["la"])[-1]["hash"]
    assert entries[0]["anchor_hash"] == ca.anchor_hash(g)
    note = Path(sb["la"]).read_text(encoding="utf-8").splitlines()[-1]
    assert note.startswith("> b2-claims-anchor:") and entries[0]["anchor_hash"] in note
    with pytest.raises(ca.ClaimsAnchorError, match="二次初始化"):
        csetup.init_genesis(sb["db"], sb["la"], sb["ba"], custodian_dir=sb["cust"],
                        host_label=HOST, path_label=PLABEL, la_label="sandbox/la.md",
                        ba_label="sandbox/ba.jsonl")
    assert len(ca.read_anchor_file(sb["ba"])) == 1


def test_create_empty_refusals_and_resume(tmp_path):
    db = tmp_path / "ledger.sqlite"
    _open_round(db)
    pre = str(tmp_path / "pre.sqlite")
    csetup.create_empty(str(db), pre, host_label=HOST, path_label=PLABEL)
    csetup.check_empty(str(db), pre + ".pre.json", host_label=HOST, path_label=PLABEL)
    # 中断续办：已建空表 + 原备份在 → 放行；换成另一个备份目标 → 拒
    assert csetup.create_empty(str(db), pre, host_label=HOST, path_label=PLABEL)["resumed"] is True
    with pytest.raises(ca.ClaimsAnchorError, match="续办"):
        csetup.create_empty(str(db), str(tmp_path / "other.sqlite"), host_label=HOST,
                        path_label=PLABEL)
    # 旧回执：表里已有行 → 停止
    conn = sqlite3.connect(str(db))
    try:
        conn.execute("INSERT INTO b2_holdout_claims(claim_id, holdout_identity,"
                     " content_sha256, round_id, purpose, custodian, frozen_ref,"
                     " claimed_utc, status) VALUES ('b2h-x','i','c','r','p','cu','f','t',"
                     "'claimed')")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ca.ClaimsAnchorError, match="旧回执或异构表"):
        csetup.create_empty(str(db), str(tmp_path / "pre2.sqlite"), host_label=HOST,
                        path_label=PLABEL)
    # 异构表（少一列）→ 停止
    conn = sqlite3.connect(str(db))
    try:
        conn.execute("DELETE FROM b2_holdout_claims")
        conn.execute("DROP TABLE b2_holdout_claims")
        conn.execute("CREATE TABLE b2_holdout_claims(claim_id TEXT PRIMARY KEY)")
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ca.ClaimsAnchorError, match="旧回执或异构表"):
        csetup.create_empty(str(db), str(tmp_path / "pre3.sqlite"), host_label=HOST,
                        path_label=PLABEL)


# ---------------------------------------------------------------- 历史核验的拒绝

def test_history_rejections_each_class(sb):
    claim = _claim(sb)                       # seq1: claimed（真实锚）
    cid = claim["claim_id"]
    assert _verify(sb).ok
    base = dict(_db_rows(sb)[0])
    skip = {**base, "status": "revealed", "finished_utc": "2026-12-01T00:00:00+00:00"}
    _append_forge(sb, [skip], final_status="revealed", claim_id=cid)      # 跳步
    assert any("非法状态迁移" in p or "须已填 released_utc" in p for p in _verify(sb).problems)
    _truncate(sb, 2)
    _append_forge(sb, [])                                                 # 删行
    assert any("删行" in p or "缺这一行" in p for p in _verify(sb).problems)
    _truncate(sb, 2)
    rel = {**base, "status": "released", "released_utc": "2026-12-01T00:00:00+00:00"}
    fin = {**rel, "status": "revealed", "finished_utc": "2026-12-01T01:00:00+00:00"}
    _append_forge(sb, [rel], action="release", claim_id=cid)
    _append_forge(sb, [fin], final_status="revealed", claim_id=cid)
    _append_forge(sb, [{**fin, "status": "failed"}], final_status="failed", claim_id=cid)
    assert any("非法状态迁移" in p and "revealed → failed" in p for p in _verify(sb).problems)
    _truncate(sb, 4)                                                      # 去掉互换，留下合法 rel→fin
    assert not any("revealed → failed" in p for p in _verify(sb).problems)
    broken = {k: v for k, v in base.items() if k != "custodian"}          # 残缺记录
    _append_forge(sb, [broken], claim_id=cid)
    assert any("残缺记录" in p for p in _verify(sb).problems)


def test_tail_truncation_detected(sb):
    claim = _claim(sb)                                                   # seq1
    cid = claim["claim_id"]
    out = cact.anchor_release(_ctx(sb), claim_id=cid, release_ref="RR-T",
                            round_id=ROUND)                              # seq2 + 保管域确认
    tip2 = out["anchor_hash"]
    assert _verify(sb, expected_tip=tip2).ok
    _truncate(sb, 2)                                                     # 截回 seq1
    cvr = _verify(sb)
    assert any("锚尾截短" in p for p in cvr.problems)                     # 保管域确认的 seq2 丢了
    assert any("未锚定" in p for p in cvr.problems + cvr.pending)
    cvr = _verify(sb, expected_tip=tip2)
    assert any("截短" in p for p in cvr.problems)
    # 换头：把 seq1 的锚头整行改掉 → 历史哈希断裂
    lines = Path(sb["ba"]).read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[1])
    obj["anchor"]["utc"] = "1999-01-01T00:00:00+00:00"
    lines[1] = ca.canonical(obj).decode("utf-8")
    Path(sb["ba"]).write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert any("anchor_hash 与对象不符" in p for p in _verify(sb).problems)


# ---------------------------------------------------------------- 现状核验

def test_present_rejections_unanchored_row_state_and_missing_table(sb):
    cid = _claim(sb)["claim_id"]
    assert _verify(sb).ok
    conn = sqlite3.connect(sb["db"])
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE b2_holdout_claims SET status='released', released_utc=?"
                     " WHERE claim_id=?", ("2026-12-01T02:00:00+00:00", cid))
        conn.commit()                       # 状态多走一步（未锚定、无待办）
    finally:
        conn.close()
    cvr = _verify(sb)
    assert any("未锚定" in p and "没有待办对上" in p for p in cvr.problems)
    conn = sqlite3.connect(sb["db"])
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE b2_holdout_claims SET status='claimed', released_utc=NULL"
                     " WHERE claim_id=?", (cid,))
        conn.commit()
        conn.execute("BEGIN")
        conn.execute("INSERT INTO b2_holdout_claims(claim_id, holdout_identity,"
                     " content_sha256, round_id, purpose, custodian, frozen_ref,"
                     " claimed_utc, status) VALUES ('b2h-extra','i2','c2','r','p','cu','f',"
                     "'t','claimed')")
        conn.commit()
    finally:
        conn.close()
    assert any("新增行未锚定" in p for p in _verify(sb).problems)
    conn = sqlite3.connect(sb["db"])
    try:
        conn.execute("BEGIN")
        conn.execute("DROP TABLE b2_holdout_claims")
        conn.commit()
    finally:
        conn.close()
    assert any("表不存在" in p for p in _verify(sb).problems)   # 表缺失单独报错


# ---------------------------------------------------------------- 三链前缀重放与实例凭据

def test_chain_growth_after_anchor_is_legal(sb):
    _claim(sb)
    with Ledger(sb["db"]) as led:           # 锚定后台账合法增长（未锚后缀不归 B2 锚管）
        led.record_run(card_id="C1", card_version=1, strategy="s", params={"i": 1},
                       symbol="X", timeframe="H1", data_first=None, data_last=None,
                       data_sha256="a" * 64, engine_version="e", cost_model_version="v",
                       gates_hash="", metrics={"n": 1}, actor="t")
    assert _verify(sb).ok


def test_foreign_prefix_refused_by_prefix_replay(tmp_path, store):
    """裁决第 3 节：锚定位置覆盖已变内容时，前缀重放识别换库（同路径换入）。"""
    db = tmp_path / "ledger.sqlite"
    with Ledger(str(db)) as led:
        _open_round(db)
        led.record_run(card_id="C0", card_version=1, strategy="s", params={"k": 0},
                       symbol="X", timeframe="H1", data_first=None, data_last=None,
                       data_sha256="c" * 64, engine_version="e", cost_model_version="v",
                       gates_hash="", metrics={"n": 0}, actor="t")   # runs=1，初锚覆盖它
    la = tmp_path / "la.md"
    _la_module().write_anchor(la, str(db))
    csetup.create_empty(str(db), str(tmp_path / "pre.sqlite"), host_label=HOST,
                        path_label=PLABEL)
    csetup.init_genesis(str(db), la, tmp_path / "ba.jsonl", custodian_dir=tmp_path / "cust",
                        host_label=HOST, path_label=PLABEL, la_label="sandbox/la.md",
                        ba_label="sandbox/ba.jsonl")
    foreign = tmp_path / "foreign.sqlite"
    shutil.copyfile(str(db), foreign)
    conn = sqlite3.connect(str(foreign))
    try:
        conn.execute("UPDATE runs SET card_id='FOREIGN'")   # 行数不变、内容不同 → 前缀必炸
        conn.commit()
    finally:
        conn.close()
    import os
    os.remove(str(db))                      # 真正换入新的文件对象（不是就地覆盖）
    shutil.copyfile(foreign, str(db))       # 同一路径换入异前缀库
    cvr = cv.verify(str(db), str(tmp_path / "ba.jsonl"), host_label=HOST,
                    path_label=PLABEL, custodian_dir=str(tmp_path / "cust"))
    assert any("重放前" in p and "链头与锚不符" in p for p in cvr.problems)
    assert any("实例凭据不符" in p for p in cvr.problems)      # 同时换了文件对象


def test_instance_identity_rejects_replaced_or_mislabeled(sb):
    _claim(sb)
    import os
    blob = Path(sb["db"]).read_bytes()
    os.remove(sb["db"])                     # 同路径换入逐字节相同的新文件对象
    Path(sb["db"]).write_bytes(blob)
    assert any("实例凭据不符" in p and "st_ino" in p for p in _verify(sb).problems)
    assert any("host_label" in p for p in _verify(sb, host_label="other-host").problems)
    assert any("path_label" in p for p in _verify(sb, path_label="sandbox/other.sqlite").problems)


# ---------------------------------------------------------------- 适配层：缺表即停与发放钩子

def test_production_missing_table_stops_every_claim_entry(tmp_path, store):
    db = tmp_path / "ledger.sqlite"
    _open_round(db)
    with OfficialTrialLedger(str(db), round_id=ROUND) as ad:      # 缺省 = 生产语义
        with pytest.raises(ClaimsTableMissingError):
            ad.claims()
        with pytest.raises(ClaimsTableMissingError):
            ad.claim_record("b2h-x")
        with pytest.raises(ClaimsTableMissingError):
            ad.claim_holdout(str(store), "XAUUSD", "H1", frozen_ref="f", custodian="c")
        with pytest.raises(ClaimsTableMissingError):
            ad.release_holdout("b2h-x")
        with pytest.raises(ClaimsTableMissingError):
            ad.finish_holdout("b2h-x", "revealed")
    with OfficialTrialLedger(str(db), round_id=ROUND, sandbox=True) as ad:   # 显式沙盒才懒建
        assert ad.claims() == []
        claim = ad.claim_holdout(str(store), "XAUUSD", "H1", frozen_ref="f", custodian="c",
                                 purpose="sandbox")
        assert claim.status == "claimed"


def test_production_release_requires_hook(sb):
    cid = _claim(sb)["claim_id"]
    with OfficialTrialLedger(sb["db"], round_id=ROUND) as ad:     # 生产语义、无钩子
        with pytest.raises(HoldoutAccessError, match="发放锚钩子"):
            ad.release_holdout(cid)
    assert _db_rows(sb)[0]["status"] == "claimed"                 # 拒绝发生在写库之前
    def bad_hook(claim_id):
        raise RuntimeError("钩子失败（锚没写成）")
    with OfficialTrialLedger(sb["db"], round_id=ROUND, on_released=bad_hook) as ad:
        with pytest.raises(RuntimeError, match="钩子失败"):
            ad.release_holdout(cid)
    assert _db_rows(sb)[0]["status"] == "released"                # COMMIT 已发生（中断路径）


def test_hook_runs_after_commit_and_before_read(sb, monkeypatch):
    order: list[str] = []
    cact.anchor_claim(_ctx(sb), data_root=sb["root"], symbol="XAUUSD", timeframe="H1",
                    round_id=ROUND, purpose="t", custodian="custodian-t", frozen_ref="card:v")
    cid = _db_rows(sb)[0]["claim_id"]
    _register_release(sb, cid, "op-hook", "RR-HOOK")

    def hook(claim_id):
        conn = sqlite3.connect(sb["db"])                # 新连接：只看得到已提交状态
        try:
            st = conn.execute("SELECT status FROM b2_holdout_claims WHERE claim_id=?",
                              (claim_id,)).fetchone()[0]
        finally:
            conn.close()
        order.append(f"hook:{st}")
        pend = cc.pending_of(cc.load_ops_log(sb["cust"])[0], "release")
        sealed = _ctx(sb).seal(pend, evidence={"action": "release", "op_id": pend["op_id"],
                                               "claim_id": claim_id, "release_ref": "RR-HOOK",
                                               "final_status": None}, expect_status="released")
        order.append(f"anchored:seq{sealed['anchor_seq']}")

    real_read = data._read_bounded
    def spy_read(*a, **k):
        order.append("read")
        return real_read(*a, **k)
    monkeypatch.setattr(data, "_read_bounded", spy_read)
    with OfficialTrialLedger(sb["db"], round_id=ROUND, sandbox=True, on_released=hook) as ad:
        seg = data.load_holdout(sb["root"], "XAUUSD", "H1", ledger=ad,
                                claim=ad._as_claim(ad.claim_record(cid)))
        assert len(seg) > 0
    assert order[0] == "hook:released"                  # COMMIT 之后（新连接已见 released）
    assert order[1].startswith("anchored:")             # 发放锚在读数之前落好
    assert order[2] == "read"                           # 然后才读行情
    assert cc.pending_of(cc.load_ops_log(sb["cust"])[0], "release") is None   # 回执已确认


def test_manual_release_then_loader_still_refused(sb):
    cid = _claim(sb)["claim_id"]
    _register_release(sb, cid, "op-m", "RR-M")
    with OfficialTrialLedger(sb["db"], round_id=ROUND, sandbox=True,
                             on_released=cact.make_release_hook(_ctx(sb), round_id=ROUND)) as ad:
        ad.release_holdout(cid)
        claim = ad.claim_record(cid)
        assert claim["status"] == "released"
        with pytest.raises(HoldoutAccessError, match="已发放或已结算"):
            data.load_holdout(sb["root"], "XAUUSD", "H1", ledger=ad,
                              claim=ad._as_claim(claim))


# ---------------------------------------------------------------- 保管域：待办、中断续办、一次性放行

def test_pending_release_resume(sb):
    """⑤a 形态：发放待办已登记、动作未执行 → 未决；重跑同一命令 → 续办完成。"""
    cid = _claim(sb)["claim_id"]
    _register_release(sb, cid, "op-pending", "RR-001")
    cvr = _verify(sb)
    assert not cvr.problems and any("op-pending" in p for p in cvr.pending)
    out = cact.anchor_release(_ctx(sb), claim_id=cid, release_ref="RR-001", round_id=ROUND)
    assert out["resumed"] is False and out["status"] == "released"
    assert _verify(sb).ok


def test_commit_without_anchor_claim_resume(sb):
    """⑤b 形态：领取已提交但尚未写锚 → 未决（待办解释差异）；重跑同一命令 → 补锚。"""
    ctx = _ctx(sb)
    binding = claim_binding(sb["root"], "XAUUSD", "H1")
    cc.append_op(sb["cust"], "register", {
        "op_id": "op-c1", "action": "claim", "identity": binding["identity"],
        "content_sha256": binding["content_sha256"], "round_id": ROUND, "purpose": "t",
        "custodian": "custodian-t", "frozen_ref": "card:v",
        "anchor_tip": ca.read_anchor_file(sb["ba"])[-1]["anchor_hash"], "utc": ca.utc_now()})
    with OfficialTrialLedger(sb["db"], round_id=ROUND) as ad:      # 生产适配层领取
        claim = ad.claim_holdout(sb["root"], "XAUUSD", "H1", frozen_ref="card:v",
                                 custodian="custodian-t", purpose="t")
    cc.bind_once(sb["cust"], "op-c1", claim.claim_id, claim.claimed_at)
    cvr = _verify(sb)
    assert not cvr.problems and any("op-c1" in p and "未决" in p for p in cvr.pending)
    assert any("新增行未锚定" in p and "补证" in p for p in cvr.pending)
    out = cact.anchor_claim(ctx, data_root=sb["root"], symbol="XAUUSD", timeframe="H1",
                          round_id=ROUND, purpose="t", custodian="custodian-t",
                          frozen_ref="card:v")
    assert out["resumed"] is True and out["claim_id"] == claim.claim_id
    assert _verify(sb).ok
    assert ca.read_anchor_file(sb["ba"])[-1]["anchor"]["seq"] == 1


def test_release_ref_consumed_once(sb):
    cid = _claim(sb)["claim_id"]
    _register_release(sb, cid, "op-r1", "RR-X")
    out = cact.anchor_release(_ctx(sb), claim_id=cid, release_ref="RR-X", round_id=ROUND)
    assert out["status"] == "released"
    cact.anchor_finish(_ctx(sb), claim_id=cid, final_status="revealed", round_id=ROUND)
    with pytest.raises(cc.CustodyError, match="已核销|无可锚定"):
        cact.anchor_release(_ctx(sb), claim_id=cid, release_ref="RR-X", round_id=ROUND)
    with pytest.raises(cc.CustodyError, match="无可锚定"):
        cact.anchor_release(_ctx(sb), claim_id=cid, release_ref="RR-NEW", round_id=ROUND)
    with pytest.raises(cc.CustodyError, match="无可锚定"):
        cact.anchor_finish(_ctx(sb), claim_id=cid, final_status="failed", round_id=ROUND)


def test_custody_cancel_only_for_unexecuted_pending(sb):
    cid = _claim(sb)["claim_id"]
    _register_release(sb, cid, "op-c", "RR-C")
    assert cact.cancel_pending(_ctx(sb), op_id="op-c", reason="登记错放行编号")["cancelled"] == "op-c"
    assert _verify(sb).ok                                        # 撤销后无未决
    _register_release(sb, cid, "op-d", "RR-D")                   # 再登记，然后手工提交发放
    with OfficialTrialLedger(sb["db"], round_id=ROUND, sandbox=True) as ad:
        ad.release_holdout(cid)                                  # 沙盒：无钩子
    with pytest.raises(cc.CustodyError, match="补证"):
        cact.cancel_pending(_ctx(sb), op_id="op-d", reason="try-cancel")
    out = cact.anchor_release(_ctx(sb), claim_id=cid, release_ref="RR-D", round_id=ROUND)
    assert out["resumed"] is True and _verify(sb).ok             # 补证路径


# ---------------------------------------------------------------- CLI 形态（子进程）

def _cli(sb, *extra):
    import subprocess
    return subprocess.run(
        [sys.executable, "-B", str(REPO_ROOT / "scripts" / "research" / "b2_claims_anchor.py"),
         "--ledger", sb["db"], "--host-label", HOST, "--path-label", PLABEL, *extra],
        capture_output=True, text=True)


def test_cli_verify_exit_codes(sb):
    _claim(sb)
    r = _cli(sb, "--verify", "--anchor", sb["ba"], "--custodian-dir", sb["cust"])
    assert r.returncode == 0 and "核验通过" in r.stdout
    tip = ca.read_anchor_file(sb["ba"])[-1]["anchor_hash"]
    r = _cli(sb, "--verify", "--anchor", sb["ba"], "--expected-tip", "0" * 64)
    assert r.returncode == 1 and "截短" in r.stdout
    r = _cli(sb, "--verify", "--anchor", sb["ba"], "--expected-tip", tip)
    assert r.returncode == 0
    r = _cli(sb, "--check-empty")
    assert r.returncode == 1 and "COUNT" in r.stdout          # 已有领取行，空表复核拒绝
    r = _cli(sb, "--anchor-release", "--anchor", sb["ba"], "--custodian-dir", sb["cust"],
             "--claim-id", "b2h-nope", "--release-ref", "RR-CLI", "--round-id", ROUND)
    assert r.returncode == 1 and "无可锚定" in r.stdout
