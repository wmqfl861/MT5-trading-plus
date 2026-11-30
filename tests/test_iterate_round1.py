"""B2 迭代线：首轮协议端到端（合成研究库：非零合成点差、留出段与锁箱段物理共存且
价格为 NaN 哨兵、根下有合成标记）。两条台账路径各跑一遍真实的 run_round1（影子 JSONL、
临时正式库，都是彩排模式），编排逻辑（评估顺序、封存规则、占位先于计算、续跑与重放、
异常按阶段机留痕、预算 / 模式 / 卡号前置条件）用替身快速验证。不读任何真实行情。"""
import json

import numpy as np
import pandas as pd
import pytest

from mt5quant.research.iterate import round1 as proto, runner, synthetic
from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate.evaluator import build_costs, entry_policy, make_spec
from mt5quant.research.iterate.ledger import ShadowTrialLedger
from mt5quant.strategies.base import BaseStrategy, ExitRules, RequiredData
from mt5quant.research.iterate.official import OfficialTrialLedger
from mt5quant.research.ledger import Ledger

ROUND = "R-B2-TEST"
ENABLED = ("no_route", "route_er035", "route_er050", "trend_only", "range_only",
           "buy_hold", "hist_mean_baseline")
CARD_MAP = {sid: (f"C90{i + 1:02d}", 1) for i, sid in enumerate(ENABLED)}
SESSIONS = str(runner.SESSIONS_PATH)


_BARS_CACHE: dict = {}


def make_store(root, *, seed=synthetic.REHEARSAL_SEED, start="2019-01-01") -> str:
    key = (seed, start)
    if key not in _BARS_CACHE:                                  # 合成 bar 只生成一次（每份约 3 秒）
        _BARS_CACHE[key] = synthetic.synth_bars(synthetic.synth_times(start=start), seed=seed)
    payload, watermarks = synthetic.synth_spread_payload()
    return synthetic.write_store(root, _BARS_CACHE[key], payload=payload, watermarks=watermarks)


def open_round(path, *, budget: int = 8) -> None:
    with Ledger(str(path)) as led:
        led.record_round_open(
            round_id=ROUND, candidates=["C900"], trial_budget=budget, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C900": {}}, toml_sha256="0" * 64,
            git_commit="1" * 40)


GIT = {"branch": "test", "commit": "0" * 40, "dirty": False}
REH = {"mode": "rehearsal"}


def _assert_mechanically_complete(summary: dict, *, used: int = 7) -> None:
    led = summary["ledger"]
    assert led["budget"] == 8 and led["used"] == used and led["remaining"] == 8 - used
    assert led["holdout_claims"] == 0 and led["g5_uses"] == 0 and led["lockbox_reads"] == 0
    assert summary["mode"] == "rehearsal"
    for sid, out in summary["slots"].items():
        assert out["g0"]["probes"] == 100 and out["g0"]["passed"] is True, sid
        assert set(out["pressure"]) == {"x1.5", "x2", "slippage", "delay"}
        assert len(out["folds"]) == len(summary["windows"]["list"]) >= 4 and out["n_folds"] == len(out["folds"])
        pay = out["payload"]
        assert pay["prior_exposure"] and pay["all_dev_numbers_are_exploratory"] is True
        assert pay["identity"]["cost"].startswith("spread-only") and "swap=0" in pay["identity"]["cost"]
        assert "thin_hour=missing" in pay["identity"]["cost"]
        assert len(pay["trial_key"]) == 64 and len(pay["strategy_sha"]) == 64
        assert out["oos"]["trades"] >= 0 and "total_return" in out["oos"]
        # RS4：三个零分项从成交记录加总，都是看得见的 0
        assert out["oos"]["commission_total"] == 0.0 and out["oos"]["swap_total"] == 0.0
        assert out["oos"]["slippage_total"] == 0.0
        assert out["oos"]["return_convention"].startswith("b2_fixed_lot")
        assert out["oos_g3"]["return_convention"].startswith("g3") and out["oos_g3"]["bars"] == out["oos"]["bars"]
        d = out["diagnostic"]
        assert d["dsr_series_convention"].startswith("g3") and d["n_trials"] == 74 + used
        assert d["n_trials_conservative"] == 296 + used
        assert d["dev_standard"]["series"] == "oos_series"
    assert summary["windows"]["train_months"] == 24 and summary["windows"]["test_months"] == 6
    assert summary["windows"]["step_months"] == 6 and summary["windows"]["n_folds"] == len(summary["windows"]["list"])
    assert summary["spread_input"]["tick_last_utc"] < "2023-10-24"
    assert summary["spread_input"]["thin_hours_ny"] == [3] and summary["spread_input"]["missing_hours_ny"] == [3, 17]
    assert summary["data"]["last"] < "2023-10-24" and summary["data"]["holdout_read"] is False
    assert summary["data"]["synthetic"] is True
    pe = summary["prior_exposure"]
    assert pe["n_increment"] == 74 and pe["n_increment_conservative"] == 296 and pe["not_stacked"] is True
    assert pe["n_trials_for_dsr"] == 74 + used and pe["n_trials_for_dsr_conservative"] == 296 + used
    assert summary["multiple_testing"]["n_trials"] == 74 + used
    assert summary["multiple_testing_conservative_n"]["n_trials"] == 296 + used
    for state in ("trend_long", "trend_short", "range", "flat"):
        assert state in summary["slots"]["route_er035"]["state_profile"]["occupancy"]
    assert summary["decision"]["sealed_routing_spec"] in (None, "route_er035", "route_er050")
    text = json.dumps(summary, ensure_ascii=False)
    assert "C:" not in text and "holdout_access" not in text


def test_round1_end_to_end_with_shadow_ledger(tmp_path):
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    logs = []
    summary = runner.run_round1(
        data_root=root, ledger=ledger, sessions_path=SESSIONS, out_path=str(tmp_path / "s.json"),
        log=logs.append, git=GIT, rehearse_all=True, **REH)
    _assert_mechanically_complete(summary)
    assert summary["decision"]["improvement_evaluated"] is True
    assert summary["ledger"]["kind"] == "shadow-jsonl" and summary["ledger"]["replayed_slots"] == []
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["protocol"] == proto.PROTOCOL_VERSION
    rows = ledger.rows()
    kinds = [r["kind"] for r in rows]
    assert kinds[0] == "header" and kinds[1] == "observed_in_sample"   # 先留痕，再算
    assert kinds.index("observed_in_sample") < kinds.index("trial_reserve")
    assert kinds.count("trial_reserve") == 7 and kinds.count("trial") == 7
    for i, r in enumerate(rows):                                       # 每个结果之前：占位 + reached_primary
        if r["kind"] == "trial":
            prev = [x["kind"] for x in rows[:i]]
            assert prev.count("trial_reserve") == prev.count("trial") + 1
            assert any(x["kind"] == "trial_stage" and x["reservation_id"] == r["reservation_id"]
                       and x["to"] == "reached_primary" for x in rows[:i])
    assert ledger.verify() == len(rows)
    assert ledger.reservation("x") is None
    assert [r["slot"]["slot_id"] for r in ledger.rows("trial")][0] == "no_route"   # 对照先于路由候选
    assert any("留出段/锁箱段未读" in m for m in logs)
    assert any("薄桶小时 [3]" in m for m in logs)


def test_round1_end_to_end_with_official_ledger_in_a_temp_db(tmp_path):
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test") as ad:
        summary = runner.run_round1(
            data_root=root, ledger=ad, sessions_path=SESSIONS,
            out_path=str(tmp_path / "s.json"), log=lambda *_: None, git=GIT,
            rehearse_all=True, card_map=CARD_MAP, **REH)
        assert ad.verify_chain() == [] and ad.used() == 7
    _assert_mechanically_complete(summary)
    assert summary["ledger"]["kind"] == "official-sqlite" and len(summary["runs"]) == 7
    assert summary["card_map"] == {k: list(v) for k, v in CARD_MAP.items()}
    with Ledger(str(path)) as led:
        res = led.conn.execute("SELECT stage, COUNT(*) FROM trial_reservations GROUP BY stage").fetchall()
        assert [tuple(r) for r in res] == [("completed", 7)]
        runs = led.conn.execute("SELECT card_id, run_class, strategy_sha FROM runs").fetchall()
        assert len(runs) == 7 and all(r[1] == "research" and len(r[2]) == 64 for r in runs)
        gates = led.conn.execute("SELECT gate, COUNT(*) FROM gates GROUP BY gate").fetchall()
        assert sorted((r[0], r[1]) for r in gates) == [("B2.dev_segment", 7), ("B2.g0", 7)]
        assert led.conn.execute("SELECT COUNT(*) FROM lockbox_uses").fetchone()[0] == 0
        tables = {r[0] for r in led.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "b2_holdout_claims" not in tables                      # 没有领取过：连表都没建
        assert led.round_n_trials(ROUND) == 7 and led.round(ROUND)["status"] == "open"
        stored = [json.loads(r[0])["metrics"]["trial_key"] for r in led.conn.execute(
            "SELECT metrics_json FROM runs ORDER BY run_id").fetchall()]
    assert stored == [summary["slots"][s]["payload"]["trial_key"] for s in ENABLED]   # 与汇总一一对应


# ---------------------------------------------------------------- 编排逻辑（替身，快速）

def fake_result(slot, bars, *, drift=0.0, boom=False, net=None, diff=None):
    """替身结果。net / diff 给出时，日收益序列按闭式构造：D = a·D₀ + e（D₀ = 固定的高斯日收益），
    使该名额的净收益恰为 net、相对无路由的日夏普差恰为 diff（无路由用 a=1、e=0 的 D₀）。"""
    if boom:
        raise RuntimeError("boom")
    times = pd.to_datetime(bars["time"]).to_numpy()
    n = len(times)
    if net is None and diff is None:
        rng = np.random.default_rng(abs(hash(slot.slot_id)) % 2**32)
        ret = rng.normal(drift, 0.001, n)
    else:
        rng = np.random.default_rng(123)
        days = pd.to_datetime(pd.Series(times)).dt.normalize().to_numpy()
        uniq, inv = np.unique(days, return_inverse=True)
        d0 = rng.normal(0.001, 0.01, len(uniq))
        m, s = d0.mean(), d0.std(ddof=1)
        a = 1.0
        e = 0.0
        if slot.slot_id != proto.NO_ROUTE:
            want_diff = 0.0 if diff is None else diff
            want_net = float(np.sum(d0)) if net is None else net
            denom = float(np.sum(d0)) + len(uniq) * want_diff * s / np.sqrt(252.0)
            a = want_net / denom
            if want_diff == 0.0:
                a = 1.0                                           # 与对照完全同形 → 夏普差恰为 0（等号边界）
            e = want_diff * a * s / np.sqrt(252.0)
        daily = a * d0 + e
        counts = np.bincount(inv)
        ret = (daily / counts)[inv]
    frame = pd.DataFrame({"time": times, "ret": ret})
    sd = float(ret.std())
    sharpe = float(ret.mean() / sd) if sd > 0 else None
    return {"slot": slot.describe(), "g0": {"passed": True, "probes": 100},
            "oos": {"total_return": float(frame["ret"].sum()), "sharpe": sharpe,
                    "trades": 10, "commission_total": 0.0, "swap_total": 0.0, "slippage_total": 0.0},
            "oos_g3": {"total_return_g3": float(np.prod(1 + frame["ret"].to_numpy()) - 1.0), "sharpe_g3": 0.1,
                       "bars": len(ret), "return_convention": "g3(equity pct_change, stitched)"},
            "n_folds": len(summary_windows(bars)), "identity": {}, "reservation": {},
            "pressure": {k: {"expectancy_per_trade": 0.1, "net_total": 1.0, "trades": 3}
                         for k in proto.VARIANTS},
            "folds": [], "windows": [], "pure_long": False, "state_profile": None,
            "timings": {"g0_s": 0.0, "folds_s": 0.0},
            "oos_series": frame, "oos_series_g3": frame}


def summary_windows(bars):
    return proto.window_table(proto.plan_monthly_windows(pd.to_datetime(bars["time"])))


def fake_eval(**by_slot):
    """替身评估函数：by_slot = {slot_id: fake_result 的关键字}，缺省 drift=0。"""
    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
        return fake_result(slot, bars, **by_slot.get(slot.slot_id, {}))
    return fake


def test_order_and_sealing_rule(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
        calls.append(slot.slot_id)
        return fake_result(slot, bars, drift={"no_route": 0.0, "route_er035": 0.0005}.get(slot.slot_id, 0.0))
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert calls == ["no_route", "route_er035", "trend_only", "range_only", "buy_hold", "hist_mean_baseline"]
    assert summary["decision"]["sealed_routing_spec"] == "route_er035"
    assert summary["decision"]["improvement_evaluated"] is False and ledger.used() == 6
    assert summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]["passed"] is True


def test_improvement_spec_only_when_first_fails(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
        calls.append(slot.slot_id)
        drift = {"no_route": 0.0003, "route_er035": 0.0001, "route_er050": 0.0006}.get(slot.slot_id, 0.0)
        return fake_result(slot, bars, drift=drift)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert calls[2] == "route_er050" and summary["decision"]["sealed_routing_spec"] == "route_er050"
    assert summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]["passed"] is False
    assert ledger.used() == 7


def test_both_routing_specs_pass_seals_the_first_in_order(tmp_path, monkeypatch):
    """评审 RS7（G1）：两个路由规格都达标（只有强制全槽才会发生）→ 按预写顺序封存 0.35。"""
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, **k: fake_result(
        slot, bars, drift={"no_route": 0.0, "route_er035": 0.0005, "route_er050": 0.0009}.get(slot.slot_id, 0.0)))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, rehearse_all=True, **REH)
    both = {s: summary["slots"][s]["diagnostic"]["dev_standard"]["passed"] for s in ("route_er035", "route_er050")}
    assert both == {"route_er035": True, "route_er050": True}
    assert summary["decision"]["sealed_routing_spec"] == "route_er035" and ledger.used() == 7


@pytest.mark.parametrize("net,diff,expected", [
    (0.05, 0.3, True), (-0.05, 0.3, False),      # 评审 RS7（F1）：净收益为负时夏普差再高也不达标
    (0.05, -0.3, False), (0.05, 0.0, False), (0.0, 0.3, False),   # 等号：两个条件都是严格不等式
])
def test_dev_standard_requires_positive_net_and_positive_sharpe_diff(tmp_path, monkeypatch, net, diff, expected):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{proto.NO_ROUTE: {"net": 0.05, "diff": 0.0},
                                                                 "route_er035": {"net": net, "diff": diff}}))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    d = summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]
    assert d["passed"] is expected and d["net_return_positive"] is (net > 0)
    assert summary["decision"]["improvement_evaluated"] is (not expected)


def test_reserve_happens_before_any_computation(tmp_path, monkeypatch):
    """评审 RS7（R3）：评估函数被调用时，同身份的占位已经在台账里（先占位后计算）。"""
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    seen = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
        seen.append((slot.slot_id, ledger.used(), len(ledger.rows("trial_reserve"))))
        return fake_result(slot, bars)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert [s[0] for s in seen[0:2]] == ["no_route", "route_er035"]
    assert seen[0][1] == 1 and seen[1][1] == 2                  # 调用评估时名额已占


def test_data_fingerprint_is_part_of_the_trial_identity(tmp_path, monkeypatch):
    """评审 RS7（R1）：开发段内容变了（另一份合成行情）→ 同一名额的 trial_key 变。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval())
    keys = {}
    for seed in (synthetic.REHEARSAL_SEED, 7):
        root = make_store(tmp_path / f"store{seed}", seed=seed)
        ledger = ShadowTrialLedger(str(tmp_path / f"shadow{seed}.jsonl"), round_id=ROUND, max_trials=8)
        s = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, **REH)
        keys[seed] = (s["data"]["data_sha256"], s["slots"]["no_route"]["payload"]["trial_key"])
    assert keys[synthetic.REHEARSAL_SEED][0] != keys[7][0] and keys[synthetic.REHEARSAL_SEED][1] != keys[7][1]


def test_exception_leaves_reservation_voided_before_primary(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, **k: fake_result(slot, bars, boom=True))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(RuntimeError, match="boom"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    stages = [r["to"] for r in ledger.rows("trial_stage")]
    assert stages == ["voided"] and ledger.used() == 0 and len(ledger.rows("trial_reserve")) == 1
    assert ledger.rows()[1]["kind"] == "observed_in_sample"           # 留痕先于一切


def test_nonzero_cost_component_is_refused(tmp_path, monkeypatch):
    """评审 RS4：成本口径声称 spread-only 时，成交记录里出现非零的佣金 / 隔夜费 / 滑点 → 拒绝（fail-closed）。"""
    root = make_store(tmp_path / "store")
    real = fake_result
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, **k: {
        **real(slot, bars), "oos": {**real(slot, bars)["oos"], "swap_total": -0.25}})
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(runner.ProtocolError, match="spread-only"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert [r["to"] for r in ledger.rows("trial_stage")] == ["voided"] and ledger.rows("trial") == []


# ---------------------------------------------------------------- RR2：续跑、重放、失败槽

def _crash_once(monkeypatch, slot_id, *, at="evaluate"):
    state = {"done": False}
    real = proto.evaluate_slot

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
        if slot.slot_id == slot_id and not state["done"]:
            state["done"] = True
            if at == "evaluate":
                raise RuntimeError("crash during evaluation")
            out = real(slot, bars, spec, costs, spread_model, symbol, probes=probes)
            raise RuntimeError("crash after evaluation")
        return real(slot, bars, spec, costs, spread_model, symbol, probes=probes)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    return state


def test_same_command_twice_replays_without_using_budget(tmp_path, monkeypatch):
    """评审 RR2：同一条命令再跑一遍——已完成的名额重算核对一致、不写行、不占额度。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    first = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, **REH)
    rows_before = len(ledger.rows())
    keys = {k: v["payload"]["trial_key"] for k, v in first["slots"].items()}
    second = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                               log=lambda *_: None, git=GIT, **REH)
    assert ledger.used() == first["ledger"]["used"] == second["ledger"]["used"] == 6
    assert sorted(second["ledger"]["replayed_slots"]) == sorted(keys) and second["ledger"]["resumed_slots"] == []
    assert all(second["slots"][k]["replayed"] is True for k in keys)
    assert {k: v["payload"]["trial_key"] for k, v in second["slots"].items()} == keys
    assert {k: v["oos"] for k, v in second["slots"].items()} == {k: v["oos"] for k, v in first["slots"].items()}
    kinds = [r["kind"] for r in ledger.rows()]
    assert len(ledger.rows()) == rows_before + 1                     # 只多一条 observed_in_sample
    assert kinds.count("trial_reserve") == 6 and kinds.count("trial") == 6


def test_resume_after_crash_in_the_second_slot(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    _crash_once(monkeypatch, "route_er035", at="evaluate")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(RuntimeError, match="crash"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert [r["stage"] for r in ledger._reservations().values()] == ["completed", "voided"]
    assert ledger.used() == 1                                    # 未达主检验 → voided（名额释放）；对照已完成
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert summary["ledger"]["used"] == 6 and summary["ledger"]["replayed_slots"] == ["no_route"]
    assert summary["ledger"]["resumed_slots"] == []                    # voided 的名额是新的占位，不算续跑
    assert len(ledger.rows("trial_reserve")) == 7 and ledger.used() == 6   # voided 的那条不计
    assert sorted(r["stage"] for r in ledger._reservations().values()) == ["completed"] * 6 + ["voided"]
    assert summary["decision"]["sealed_routing_spec"] == "route_er035"


def test_recording_failure_after_primary_stays_reached_and_resumes(tmp_path, monkeypatch):
    """评审 RR2：到达主检验后落盘失败 → 停在 reached_primary（不推 failed）；续跑时重算、核对、补落。"""
    root = make_store(tmp_path / "store")
    real_record = ShadowTrialLedger.record_trial
    state = {"boom": True}

    def flaky(self, rid, payload):
        if state["boom"]:
            state["boom"] = False
            raise OSError("disk full")
        return real_record(self, rid, payload)
    monkeypatch.setattr(ShadowTrialLedger, "record_trial", flaky)
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(OSError):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    stages = [r["stage"] for r in ledger._reservations().values()]
    assert stages == ["reached_primary"] and ledger.used() == 1   # 不是 failed；名额不回收
    assert ledger.rows("trial") == []
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert summary["ledger"]["resumed_slots"] == ["no_route"] and summary["ledger"]["used"] == 6
    assert len(ledger.rows("trial")) == 6
    assert [r["stage"] for r in ledger._reservations().values()] == ["completed"] * 6


def test_failed_slot_is_terminal_and_refused(tmp_path, monkeypatch):
    """预注册的停止规则：failed 是终态——同身份不得重跑，命令拒绝并要求人工裁决。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    probe = ShadowTrialLedger(str(tmp_path / "probe.jsonl"), round_id=ROUND, max_trials=8)
    first = runner.run_round1(data_root=root, ledger=probe, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, **REH)
    key = first["slots"]["route_er035"]["payload"]["trial_key"]     # 编排器自己算出的身份
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    rid = ledger.reserve(key)["reservation_id"]                     # 同一身份：已达主检验后失败
    ledger.advance(rid, "reached_primary")
    ledger.advance(rid, "failed")
    with pytest.raises(runner.ProtocolError, match="failed"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert ledger.used() == 2                                   # 对照 completed + 该名额 failed；没有别的占位
    assert sorted(r["stage"] for r in ledger._reservations().values()) == ["completed", "failed"]


def test_replay_mismatch_is_refused(tmp_path, monkeypatch):
    """重放结果与台账里存的不一致（例如代码变了但身份没变）→ 拒绝，不写任何行。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    before = len(ledger.rows())
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0009}))   # 数字变了
    with pytest.raises(runner.ProtocolError, match="不一致"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert len(ledger.rows()) == before + 1                             # 只多一条 observed_in_sample
    assert ledger.used() == 6


# ---------------------------------------------------------------- 模式与前置条件（RR2 / 裁决五第 10 项）

class _FakeLedger:
    ledger_kind = "shadow-jsonl"

    def budget(self):
        return 8


class _FakeOfficial(_FakeLedger):
    ledger_kind = "official-sqlite"


@pytest.mark.parametrize("mode,ledger,rehearse,synthetic", [
    ("real", _FakeLedger(), False, False),        # 真实入口拒绝影子台账
    ("real", _FakeOfficial(), True, False),       # 真实入口拒绝强制全槽
    ("real", _FakeOfficial(), False, True),       # 真实入口拒绝带合成标记的库
    ("rehearsal", _FakeLedger(), False, False),   # 彩排入口拒绝无标记的库
    ("bogus", _FakeOfficial(), False, False),
])
def test_check_mode_refuses_before_anything_else(mode, ledger, rehearse, synthetic):
    with pytest.raises(runner.ProtocolError):
        runner.check_mode(mode, ledger, rehearse, synthetic=synthetic)


def test_check_mode_accepts_the_two_legitimate_combinations():
    runner.check_mode("real", _FakeOfficial(), False, synthetic=False)
    runner.check_mode("rehearsal", _FakeLedger(), True, synthetic=True)
    runner.check_mode("rehearsal", _FakeOfficial(), False, synthetic=True)


def test_real_mode_refusals_end_to_end(tmp_path):
    root = make_store(tmp_path / "store")
    shadow = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    for ledger, extra in ((shadow, {}), (shadow, {"rehearse_all": True})):
        with pytest.raises(runner.ProtocolError):
            runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, mode="real", **extra)
    assert shadow.used() == 0 and len(shadow.rows()) == 1             # 什么都没写（只有 header）
    # 彩排模式要求带标记：去掉标记后拒绝，且发生在读任何 bar 之前
    (tmp_path / "store" / "synthetic.json").unlink()
    with pytest.raises(runner.ProtocolError):
        runner.run_round1(data_root=root, ledger=shadow, sessions_path=SESSIONS,
                          log=lambda *_: None, git=GIT, **REH)
    assert shadow.used() == 0


def test_card_map_must_cover_all_slots_before_any_reservation(tmp_path):
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test") as ad:
        for missing in ("buy_hold", "hist_mean_baseline", "no_route"):
            with pytest.raises(runner.ProtocolError, match=missing):
                runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS,
                                  log=lambda *_: None, git=GIT,
                                  card_map={k: v for k, v in CARD_MAP.items() if k != missing}, **REH)
        assert ad.used() == 0                                      # 任何占位之前拒绝
        with pytest.raises(runner.ProtocolError, match="card_map"):
            runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, card_map=None, **REH)
        assert ad.used() == 0


def test_refuses_when_spread_watermark_is_after_the_bound(tmp_path):
    root = tmp_path / "store"
    payload, _ = synthetic.synth_spread_payload()
    bars = synthetic.synth_bars(synthetic.synth_times(start="2019-01-01"))
    synthetic.write_store(root, bars, payload=payload,
                          watermarks={"XAUUSD": {"rows": 1, "first_msc": 1_700_000_000_000,
                                                 "last_msc": 1_760_000_000_000}})   # 2025 年之后
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    from mt5quant.research.iterate.spread_input import SpreadInputError
    with pytest.raises(SpreadInputError):
        runner.run_round1(data_root=str(root), ledger=ledger, sessions_path=SESSIONS,
                          log=lambda *_: None, git=GIT, **REH)
    assert ledger.used() == 0


def test_synthetic_generators_produce_valid_bars_markers_and_sentinels(tmp_path):
    """两个安慰剂生成器（缺省 = 继续路径；regimed = 封存路径）：OHLC 自洽、留出段与锁箱段是 NaN 哨兵、
    稀疏的 2014–2016 每天一根；合成库根下有 synthetic.json 标记，点差里有薄桶。"""
    from mt5quant.research.iterate.data import SYNTHETIC_MARKER, is_synthetic
    times = synthetic.synth_times()
    for gen in (synthetic.synth_bars, synthetic.synth_bars_regimed):
        bars = gen(times)
        assert len(bars) == len(times) and bars["time"].is_monotonic_increasing and bars["time"].is_unique
        dev = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2023-10-24")]
        assert dev[["open", "high", "low", "close"]].notna().all().all()
        assert (dev["high"] >= dev[["open", "close"]].max(axis=1) - 1e-9).all()
        assert (dev["low"] <= dev[["open", "close"]].min(axis=1) + 1e-9).all()
        assert (dev["close"] > 0).all()
        late = bars[pd.to_datetime(bars["time"]) >= pd.Timestamp("2023-10-24")]
        assert late[["open", "high", "low", "close"]].isna().all().all()        # 哨兵
        sparse = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2017-01-01")]
        assert (pd.to_datetime(sparse["time"]).dt.hour == 0).all()
        again = gen(times, seed=1)                                          # 确定性：同种子逐位相同
        pd.testing.assert_frame_equal(gen(times, seed=1), again)
    dev_times = times < pd.Timestamp("2023-10-24")
    a = synthetic.synth_bars(times)["close"].to_numpy()[dev_times]
    b = synthetic.synth_bars_regimed(times)["close"].to_numpy()[dev_times]
    assert not np.array_equal(a, b)                                         # 两个生成器不同
    for regimed in (False, True):
        root = synthetic.make_synthetic_store(tmp_path / f"store-{regimed}", regimed=regimed)
        assert is_synthetic(root) and (tmp_path / f"store-{regimed}" / SYNTHETIC_MARKER).exists()
        payload, _ = synthetic.synth_spread_payload()
        hours = payload["per_symbol"]["XAUUSD"]
        assert hours["3"]["n_days"] == synthetic.THIN_HOUR_DAYS and "17" not in hours
        assert hours["4"]["n_days"] == 210


def _cli():
    import importlib.util
    from pathlib import Path as _P
    spec = importlib.util.spec_from_file_location(
        "b2_iterate_cli", _P(runner.REPO_ROOT) / "scripts" / "research" / "b2_iterate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cli_precheck_refuses_before_opening_any_ledger(tmp_path):
    """目标命令的入口检查：真实入口的三项拒绝、彩排入口对无标记库的拒绝，都发生在打开台账之前。"""
    import argparse
    cli = _cli()
    marked = make_store(tmp_path / "marked")
    unmarked = make_store(tmp_path / "unmarked")
    (tmp_path / "unmarked" / "synthetic.json").unlink()
    base = dict(official_ledger=None, shadow_ledger="s.jsonl", card_map=None, probes=100,
                rehearse_all_slots=False, mode="rehearsal", data_root=marked)
    cli.precheck(argparse.Namespace(**base), data_root=marked)                     # 合法：彩排 + 带标记
    cli.precheck(argparse.Namespace(**{**base, "mode": "real", "shadow_ledger": None,
                                       "official_ledger": "o.sqlite", "card_map": "c.json",
                                       "data_root": unmarked}), data_root=unmarked)   # 合法：真实 + 无标记
    cases = [
        ({**base, "mode": "real"}, "影子台账"),                                    # 真实 + 影子台账
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite",
          "card_map": "c.json", "rehearse_all_slots": True}, "强制全槽"),           # 真实 + 强制全槽
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite",
          "card_map": "c.json"}, "合成库"),                                        # 真实 + 带标记的库
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite"}, "card-map"),
        ({**base, "data_root": unmarked}, "synthetic.json"),                       # 彩排 + 无标记
        ({**base, "probes": 50}, "探针"),
        ({**base, "shadow_ledger": None}, "只能给一个"),
        ({**base, "official_ledger": "o.sqlite"}, "只能给一个"),
    ]
    for over, word in cases:
        with pytest.raises(SystemExit, match=word):
            cli.precheck(argparse.Namespace(**over), data_root=over["data_root"])
    assert not (tmp_path / "s.jsonl").exists() and not (tmp_path / "o.sqlite").exists()   # 什么都没打开


def test_slots_table_matches_the_ruling():
    assert len(proto.SLOTS) == 8 and proto.TRIAL_BUDGET == 8
    assert [s.slot_id for s in proto.SLOTS] == ["route_er035", "route_er050", "trend_only", "range_only",
                                                 "no_route", "buy_hold", "hist_mean_baseline", "m15_ma_control"]
    assert proto.SLOT_BY_ID["m15_ma_control"].enabled is False
    assert proto.SLOT_BY_ID["m15_ma_control"].strategy_cls is None
    assert set(proto.EVALUABLE_SLOTS) == set(ENABLED) and len(proto.EVALUABLE_SLOTS) == 7
    assert [s.params for s in proto.SLOTS[:2]] == [{"er_threshold": 0.35}, {"er_threshold": 0.50}]
    assert all(s.exposed for s in proto.SLOTS[:6])                      # 既往暴露
    assert proto.SLOT_BY_ID["hist_mean_baseline"].fitted is True
    assert proto.PRIOR_EXPOSURE_N == 74 and proto.PRIOR_EXPOSURE_CONSERVATIVE_N == 296
    assert proto.evaluation_order(include_improvement=False)[0].slot_id == "no_route"
    ident = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only")
    again = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only")
    other = proto.trial_identity(proto.SLOT_BY_ID["route_er050"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only")
    assert ident == again and ident["trial_key"] != other["trial_key"]
    base = {"strategy_sha": "a" * 64, "data_sha256": "v2:b", "cost_version": "spread-only"}
    for kw in ({"strategy_sha": "c" * 64}, {"data_sha256": "v2:c"}, {"cost_version": "spread-only;scale=1.5"}):
        changed = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], **{**base, **kw})
        assert changed["trial_key"] != ident["trial_key"]              # 代码 / 数据 / 成本都进身份
    assert ident["identity"]["protocol"] == proto.PROTOCOL_VERSION == "b2-round1-v2"


# ---------------------------------------------------------------- 逐折的变体（压力与敏感性）

class _Fixed(BaseStrategy):
    params_schema = ()
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1", lookback_bars=4)
    exit_rules = ExitRules()

    def generate_signals(self, bars, params):
        return pd.Series(self._values, index=bars.index, dtype="int64")


def test_fold_variants_are_what_they_say(tmp_path):
    """×1.5 / ×2 只放大点差、滑点敏感性每侧加 0.1×p90、延迟一根真的换信号（评审 S6 的 M13）。"""
    from mt5data.sessions import SessionPolicy

    times = pd.date_range("2023-06-01 12:00", periods=40, freq="h")          # 纽约 8 点起
    close = np.full(40, 1000.0)
    close[5:25] = 1004.0                                                  # bar 5 开盘仍是 1000，收盘跳到 1004
    open_ = close.copy()
    open_[5] = 1000.0
    bars = pd.DataFrame({"time": times, "open": open_, "high": np.maximum(open_, close) + 0.5,
                         "low": np.minimum(open_, close) - 0.5, "close": close})
    values = np.zeros(40, dtype="int64")
    values[4:19] = 1                                                       # bar 5 开盘入、bar 20 开盘出
    strat = _Fixed()
    strat._values = values
    model = SpreadModel({"XAUUSD": {h: SpreadStat(4e-5, 5e-5, 6e-5, 100, 210) for h in range(24)}},
                        {"XAUUSD": 4e-5}, mode="relative", sampling="bar_open_m1")
    spec = make_spec(strat, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                     initial_capital=10_000.0, session_policy=entry_policy(SessionPolicy(), "XAUUSD", model))
    costs = build_costs(model, "XAUUSD")
    window = {"t0": 0, "t1": 0, "t2": 40, "train_start": times[0], "test_start": times[0],
              "test_end": times[-1]}
    slot = proto.SLOT_BY_ID["trend_only"]
    out = proto._fold(bars, window, slot, strat, spec, costs, model, "XAUUSD")
    base = float(out["frame"]["ret"].sum())
    v = {k: float(np.sum(x["oos"])) for k, x in out["variants"].items()}
    one_way = 5e-5 * 1000.0 * 0.01 * 100.0 / 10_000.0                          # 一条 Ask 腿的点差
    assert len(out["trades"]) == 1 and out["trades"]["side"].iloc[0] == "long"
    # 收益是权益的逐 bar 百分比变化（含 1e-8 量级的复利残差），所以容差取 2e-8
    assert v["x1.5"] == pytest.approx(base - 0.5 * one_way, abs=2e-8)          # 多头只有入场腿有点差
    assert v["x2"] == pytest.approx(base - one_way, abs=2e-8)
    assert v["slippage"] == pytest.approx(base - 0.2 * one_way, abs=2e-8)      # 入、出各 0.1×p90
    assert v["delay"] < base and len(out["variants"]["delay"]["trades"]) == 1  # 延迟后晚一根入场、少赚
    assert out["variants"]["delay"]["trades"]["entry_time"].iloc[0] == times[6]
    assert out["window"] is window and out["model"] is None
    # 两种口径逐折都返回：G3（权益百分比变化）与 B2（权益变动 ÷ 初始资金）
    assert len(out["oos"]) == len(out["oos_b2"]) == 40
    assert out["oos_b2"] == pytest.approx(out["frame"]["ret"].to_numpy())
    assert all("oos_b2" in x for x in out["variants"].values())


def test_fold_runs_with_at_least_the_engine_warmup():
    """RS9：首轮切片恒带 ≥ 200 根预热（ATR14 收敛），即使策略回看只有 1 根（历史均值基准）。"""
    from mt5quant.research.iterate import strategies
    from mt5quant.research.iterate.walkforward import fold_slice, run_lookback
    window = {"t0": 500, "t1": 1000, "t2": 1200, "train_start": None, "test_start": None, "test_end": None}
    sl = fold_slice(window, run_lookback(strategies.HistMeanBaseline()))
    assert sl.start == 1000 - 200 and sl.stop == 1200


def test_dsr_labelled_v3_reconciles_with_formal_run_g3(tmp_path):
    """裁决五"OOS 收益分母"：标 V3 的诊断只用 G3 口径序列；唐奇安名额的 G3 口径折序列与正式
    run_g3（单组合网格 = 不择参）逐位相同、oos_sharpe 相等。"""
    from mt5quant.research.iterate import strategies
    from mt5quant.research.iterate import walkforward
    from mt5quant.research.iterate.evaluator import build_costs, entry_policy
    from mt5quant.validation.gates import load_gates
    from mt5quant.validation.walkforward import run_g3
    from mt5data.sessions import SessionPolicy
    bars = synthetic.synth_bars(synthetic.synth_times(start="2016-01-01"), seed=3)
    bars = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2023-10-24")].reset_index(drop=True)
    cfg, _ = load_gates()
    payload, _ = synthetic.synth_spread_payload()
    from mt5quant.costs.spread import SpreadModel
    hours = {int(h): SpreadStat(**st) for h, st in payload["per_symbol"]["XAUUSD"].items()}
    model = SpreadModel({"XAUUSD": hours}, payload["overall_median"], mode="relative", sampling="bar_open_m1")
    costs = build_costs(model, "XAUUSD")
    policy = entry_policy(SessionPolicy(), "XAUUSD", costs.spread)
    spec = make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                     initial_capital=10_000.0, session_policy=policy)
    out = proto.evaluate_slot(proto.SLOT_BY_ID["trend_only"], bars, spec, costs, model, "XAUUSD", probes=100)
    strat = strategies.DonchianTrend()
    g3 = run_g3(make_spec(strat, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                          initial_capital=10_000.0, session_policy=policy),
                bars, costs, grid=[{}], in_sample_sharpe=0.0, cfg=cfg)
    assert out["oos_g3"]["sharpe_g3"] == pytest.approx(g3["oos_sharpe"], rel=1e-9)
    assert out["oos_g3"]["bars"] == g3["n_test_bars_total"]
    assert out["n_folds"] == len(g3["segments"]) == 11
    # B2 口径与 G3 口径只在分母上不同：累计净值近似相等，逐 bar 序列不完全相同
    b2 = out["oos_series"]["ret"].to_numpy()
    g3r = out["oos_series_g3"]["ret"].to_numpy()
    assert not np.allclose(b2, g3r)
    assert abs(float(b2.sum()) - out["oos_g3"]["total_return_g3"]) < 1e-2
