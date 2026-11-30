"""B2 迭代线：首轮协议端到端（合成研究库：非零合成点差、留出段与锁箱段物理共存且
价格为 NaN 哨兵）。两条台账路径各跑一遍真实的 run_round1（影子 JSONL、临时正式库），
编排逻辑（评估顺序、封存规则、占位先于计算、异常按阶段机留痕、预算与卡号前置条件）
用替身快速验证。不读任何真实行情。"""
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


def make_store(root) -> str:
    bars = synthetic.synth_bars(synthetic.synth_times(start="2019-01-01"), seed=synthetic.REHEARSAL_SEED)
    payload, watermarks = synthetic.synth_spread_payload()
    return synthetic.write_store(root, bars, payload=payload, watermarks=watermarks)


def open_round(path, *, budget: int = 8) -> None:
    with Ledger(str(path)) as led:
        led.record_round_open(
            round_id=ROUND, candidates=["C900"], trial_budget=budget, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C900": {}}, toml_sha256="0" * 64,
            git_commit="1" * 40)


GIT = {"branch": "test", "commit": "0" * 40, "dirty": False}


def _assert_mechanically_complete(summary: dict) -> None:
    led = summary["ledger"]
    assert led["budget"] == 8 and led["used"] == 7 and led["remaining"] == 1
    assert led["holdout_claims"] == 0 and led["g5_uses"] == 0 and led["lockbox_reads"] == 0
    assert set(summary["slots"]) == set(ENABLED)
    for sid, out in summary["slots"].items():
        assert out["g0"]["probes"] == 100 and out["g0"]["passed"] is True, sid
        assert set(out["pressure"]) == {"x1.5", "x2", "slippage", "delay"}
        assert len(out["folds"]) == len(summary["windows"]["list"]) >= 4
        pay = out["payload"]
        assert pay["prior_exposure"] and pay["all_dev_numbers_are_exploratory"] is True
        assert pay["identity"]["cost"].startswith("spread-only") and "swap=0" in pay["identity"]["cost"]
        assert len(pay["trial_key"]) == 64 and len(pay["strategy_sha"]) == 64
        assert out["oos"]["trades"] >= 0 and "total_return" in out["oos"]
    assert summary["windows"]["train_months"] == 24 and summary["windows"]["test_months"] == 6
    assert summary["windows"]["step_months"] == 6
    assert summary["spread_input"]["tick_last_utc"] < "2023-10-24"
    assert summary["data"]["last"] < "2023-10-24" and summary["data"]["holdout_read"] is False
    assert summary["prior_exposure"]["n_increment"] == 74
    assert summary["prior_exposure"]["n_trials_for_dsr"] == 74 + 7       # 影子：正式 N 起点为 0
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
        data_root=root, ledger=ledger, sessions_path=str(runner.SESSIONS_PATH), out_path=str(tmp_path / "s.json"),
        log=logs.append, git=GIT, rehearse_all=True)
    _assert_mechanically_complete(summary)
    assert summary["decision"]["improvement_evaluated"] is True
    assert summary["ledger"]["kind"] == "shadow-jsonl"
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["protocol"] == "b2-round1-v1"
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


def test_round1_end_to_end_with_official_ledger_in_a_temp_db(tmp_path):
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test") as ad:
        summary = runner.run_round1(
            data_root=root, ledger=ad, sessions_path=str(runner.SESSIONS_PATH),
            out_path=str(tmp_path / "s.json"), log=lambda *_: None, git=GIT,
            rehearse_all=True, card_map=CARD_MAP)
        assert ad.verify_chain() == [] and ad.used() == 7
    _assert_mechanically_complete(summary)
    assert summary["ledger"]["kind"] == "official-sqlite" and len(summary["runs"]) == 7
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


# ---------------------------------------------------------------- 编排逻辑（替身，快速）

def fake_result(slot, bars, *, drift=0.0, boom=False):
    if boom:
        raise RuntimeError("boom")
    times = pd.to_datetime(bars["time"]).to_numpy()
    rng = np.random.default_rng(abs(hash(slot.slot_id)) % 2**32)
    ret = rng.normal(drift, 0.001, len(times))
    return {"slot": slot.describe(), "g0": {"passed": True, "probes": 100},
            "oos": {"total_return": float(ret.sum()), "sharpe": float(ret.mean() / ret.std()),
                    "trades": 10}, "identity": {}, "reservation": {},
            "pressure": {k: {"expectancy_per_trade": 0.1, "net_total": 1.0, "trades": 3}
                         for k in proto.VARIANTS},
            "folds": [], "windows": [], "pure_long": False, "state_profile": None,
            "timings": {"g0_s": 0.0, "folds_s": 0.0},
            "oos_series": pd.DataFrame({"time": times, "ret": ret})}


def test_order_and_sealing_rule(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100):
        calls.append(slot.slot_id)
        drift = {"no_route": 0.0, "route_er035": 0.0005}.get(slot.slot_id, 0.0)   # 首规格达标
        return fake_result(slot, bars, drift=drift)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger,
                                sessions_path=str(runner.SESSIONS_PATH), log=lambda *_: None, git=GIT)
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
    summary = runner.run_round1(data_root=root, ledger=ledger,
                                sessions_path=str(runner.SESSIONS_PATH), log=lambda *_: None, git=GIT)
    assert calls[2] == "route_er050" and summary["decision"]["sealed_routing_spec"] == "route_er050"
    assert summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]["passed"] is False
    assert ledger.used() == 7


def test_exception_leaves_reservation_voided_or_failed(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, **k: fake_result(slot, bars, boom=True))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(RuntimeError, match="boom"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=str(runner.SESSIONS_PATH),
                          log=lambda *_: None, git=GIT)
    stages = [r["to"] for r in ledger.rows("trial_stage")]
    assert stages == ["voided"] and ledger.used() == 0 and len(ledger.rows("trial_reserve")) == 1
    assert ledger.rows()[1]["kind"] == "observed_in_sample"           # 留痕先于一切


def test_refuses_when_spread_watermark_is_after_the_bound(tmp_path):
    root = make_store(tmp_path / "store")
    payload, _ = synthetic.synth_spread_payload()
    bars = synthetic.synth_bars(synthetic.synth_times(start="2019-01-01"))
    synthetic.write_store(root, bars, payload=payload,
                          watermarks={"XAUUSD": {"rows": 1, "first_msc": 1_700_000_000_000,
                                                 "last_msc": 1_760_000_000_000}})   # 2025 年之后
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    from mt5quant.research.iterate.spread_input import SpreadInputError
    with pytest.raises(SpreadInputError):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=str(runner.SESSIONS_PATH),
                          log=lambda *_: None, git=GIT)
    assert ledger.used() == 0


def test_slots_table_matches_the_ruling():
    assert len(proto.SLOTS) == 8 and proto.TRIAL_BUDGET == 8
    assert [s.slot_id for s in proto.SLOTS] == ["route_er035", "route_er050", "trend_only", "range_only",
                                                 "no_route", "buy_hold", "hist_mean_baseline", "m15_ma_control"]
    assert proto.SLOT_BY_ID["m15_ma_control"].enabled is False
    assert proto.SLOT_BY_ID["m15_ma_control"].strategy_cls is None
    assert [s.params for s in proto.SLOTS[:2]] == [{"er_threshold": 0.35}, {"er_threshold": 0.50}]
    assert all(s.exposed for s in proto.SLOTS[:6])                      # 既往暴露
    assert proto.evaluation_order(include_improvement=False)[0].slot_id == "no_route"
    ident = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only")
    again = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only")
    other = proto.trial_identity(proto.SLOT_BY_ID["route_er050"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only")
    assert ident == again and ident["trial_key"] != other["trial_key"]
    changed = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], strategy_sha="c" * 64,
                                   data_sha256="v2:b", cost_version="spread-only")
    assert changed["trial_key"] != ident["trial_key"]                    # 代码指纹进身份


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
