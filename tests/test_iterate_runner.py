"""B2 迭代线：一轮的端到端（合成研究库 + 小策略集）——台账首条 observed_in_sample
先于任何绩效数字、trial 行齐全、汇总 JSON 落盘、预算硬约束、"看过就算看过"逐轮
追加、台账里不含本机路径、留出段/锁箱段不读。"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate import library, runner
from mt5quant.research.iterate.ledger import (
    TrialBudgetExceededError,
    TrialLedger,
    canonical_json,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CUTOFF = pd.Timestamp("2017-01-01T00:00:00")        # 留出段 = 2016 年（holdout_years=1）


def make_research_store(root: Path, seed: int = 2) -> None:
    times = pd.date_range("2014-01-01", CUTOFF, freq="h", inclusive="left")
    times = times[times.dayofweek < 5]
    rng = np.random.default_rng(seed)
    ret = rng.normal(0.00001, 0.0018, len(times))
    close = 1250.0 * np.exp(np.cumsum(ret))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) * 1.0008
    low = np.minimum(open_, close) * 0.9998
    bars = pd.DataFrame({"time": times, "open": open_, "high": high, "low": low,
                         "close": close})
    d = root / "bars" / "XAUUSD" / "H1"
    d.mkdir(parents=True)
    bars.to_parquet(d / "data.parquet", index=False)
    (d / "meta.json").write_text(json.dumps({
        "symbol": "XAUUSD", "timeframe": "H1", "rows": len(bars),
        "first_time": times[0].isoformat(), "last_closed_time": times[-1].isoformat(),
        "source_cutoff": CUTOFF.isoformat()}), encoding="utf-8")
    hours = {h: SpreadStat(median=4.2e-5, p90=5e-5, p99=6e-5, n=1000, n_days=200)
             for h in range(24) if h != 17}                      # 纽约 17 点缺统计
    payload = SpreadModel({"XAUUSD": hours}, {"XAUUSD": 4.2e-5}).to_dict()
    (root / "costs").mkdir()
    (root / "costs" / "spread_model.json").write_text(json.dumps({
        "version": 2, "mode": "relative", "model": payload,
        "model_sha256": hashlib.sha256(canonical_json(payload).encode()).hexdigest(),
        "watermarks": {}}), encoding="utf-8")


SMALL = (library.StrategyConfig("ma_cross", {"fast": 5, "slow": 15}, stop_k=2.0,
                                take_k=3.0, role="baseline"),
         library.StrategyConfig("donchian", {"entry_days": 20, "exit_days": 10},
                                stop_k=3.0),
         library.StrategyConfig("bb_mr", {"n": 20, "k": 2.0}, stop_k=2.0, time_stop=96),
         library.StrategyConfig("buy_hold", {}, sizing="full", selectable=False,
                                role="reference"))


@pytest.fixture
def small_round(monkeypatch):
    monkeypatch.setattr(runner, "STRATEGY_LIBRARY", SMALL)
    monkeypatch.setattr(runner, "POLICY_PLAN",
                        (("S3_ma_slope", ("static_map", "best_sharpe")),))


def _run(tmp_path, **kw):
    root = tmp_path / "data_research"
    make_research_store(root)
    return runner.run_round(
        data_root=str(root), ledger_path=str(tmp_path / "docs" / "trials.jsonl"),
        sessions_path=str(REPO_ROOT / "config" / "sessions.toml"),
        git={"branch": "test", "commit": "0" * 40, "dirty": False},
        who="pytest subagent", symbol="XAUUSD", timeframe="H1", holdout_years=1,
        train_years=1, out_path=str(tmp_path / "docs" / "round.json"),
        log=lambda *_: None, **kw)


def test_round_writes_ledger_and_summary(tmp_path, small_round):
    summary = _run(tmp_path)
    led = TrialLedger(str(tmp_path / "docs" / "trials.jsonl"))
    rows = led.rows()
    # 首条 = observed_in_sample，且先于任何 trial
    assert rows[0]["kind"] == "observed_in_sample"
    obs = rows[0]
    assert obs["who"] == "pytest subagent"
    assert obs["code_version"] == {"branch": "test", "commit": "0" * 40, "dirty": False}
    assert obs["symbol"] == "XAUUSD" and obs["segment"].startswith("dev [2014-01-01")
    assert obs["segment"].endswith("→ 2016-01-01T00:00:00)")
    assert "oos_sharpe" in obs["metrics_seen"]
    kinds = [r["kind"] for r in rows]
    assert kinds[1:] == ["trial"] * 6                    # 4 个单一策略 + 2 条状态策略
    assert led.count("holdout_access") == 0
    trials = led.rows("trial")
    ids = [t["trial_id"] for t in trials]
    assert ids[:4] == [f"single:{c.key}" for c in SMALL]
    assert ids[4:] == ["policy:S3_ma_slope:static_map", "policy:S3_ma_slope:best_sharpe"]
    assert len({t["config_hash"] for t in trials}) == 6
    for t in trials:
        assert t["all_dev_numbers_are_in_sample"] is True and t["variant"] == "main"
        assert "capped_share" in t["metrics"]
        assert t["cost"]["components"] == ["spread_only"]
        assert t["cost"]["swap"] == "none" and t["cost"]["commission"] == "none"
        assert t["cost"]["missing_hours_ny"] == [17]
        assert set(t["sensitivity"]) == {"median_spread", "slippage_0.1x_p90", "spread_x1.5"}
        m = t["metrics"]
        assert {"total_return", "sharpe", "max_drawdown", "turnover_annual",
                "spread_cost_total", "yearly", "trades"} <= set(m)
        assert t["windows"][0]["test"][0] == "2015-01-01T00:00:00"
        assert t["windows"][-1]["test"][1] == "2016-01-01T00:00:00"   # 止于开发段终点
    assert trials[0]["role"] == "baseline" and trials[3]["role"] == "reference"
    assert "selections" in trials[4] and "2015" in trials[4]["selections"]
    # 留出段（2016 年）与锁箱段没进任何窗口
    assert all(w["test"][1] <= "2016-01-01T00:00:00" for w in trials[0]["windows"])
    # 汇总
    assert summary["trial_count"] == 6 and summary["max_trials"] == 200
    mt = summary["multiple_testing"]
    assert mt["n_trials"] == 6 and 1.0 <= mt["n_eff"] <= 6.0
    assert set(mt["per_trial"]) == set(ids)
    assert summary["data"]["holdout_read"] is False
    assert summary["data"]["dev"]["last"] < "2016-01-01"
    on_disk = json.loads((tmp_path / "docs" / "round.json").read_text(encoding="utf-8"))
    assert on_disk["trial_count"] == 6 and on_disk["round_id"] == "b2-iter1"
    # 台账与汇总里都没有本机路径
    text = (tmp_path / "docs" / "trials.jsonl").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and "C:" not in text
    assert str(tmp_path) not in json.dumps(on_disk)


def test_observed_record_is_written_before_any_number(tmp_path, small_round):
    """留出段读取被拒时（缺 ledger）不得产生 trial；observed 记录只在读到开发段后写。"""
    text_before = tmp_path / "x.jsonl"
    root = tmp_path / "data_research"
    make_research_store(root)
    with pytest.raises(TrialBudgetExceededError):
        runner.run_round(
            data_root=str(root), ledger_path=str(text_before),
            sessions_path=str(REPO_ROOT / "config" / "sessions.toml"),
            git={"branch": "t", "commit": "1" * 40, "dirty": False}, who="pytest",
            symbol="XAUUSD", holdout_years=1, train_years=1, max_trials=2,
            log=lambda *_: None)
    led = TrialLedger(str(text_before))
    assert led.count("trial") == 2                       # 预算用尽即停，没有第 3 行
    assert led.count("observed_in_sample") == 1
    # 预算用尽后再跑一轮：observed 追加一行，trial 仍写不进去
    with pytest.raises(TrialBudgetExceededError):
        runner.run_round(
            data_root=str(root), ledger_path=str(text_before),
            sessions_path=str(REPO_ROOT / "config" / "sessions.toml"),
            git={"branch": "t", "commit": "2" * 40, "dirty": False}, who="pytest",
            symbol="XAUUSD", holdout_years=1, train_years=1, max_trials=2,
            log=lambda *_: None)
    assert led.verify() == 4
    led = TrialLedger(str(text_before))
    assert led.count("observed_in_sample") == 2 and led.count("trial") == 2


def test_load_spread_model_rejects_tampered_cache(tmp_path):
    make_research_store(tmp_path / "s")
    path = tmp_path / "s" / "costs" / "spread_model.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    model, sha = runner.load_spread_model(str(path), "XAUUSD")
    assert sha == doc["model_sha256"] and model.mode == "relative"
    assert model.missing_hours("XAUUSD", min_days_per_hour=20) == (17,)
    doc["model"]["per_symbol"]["XAUUSD"]["0"]["p90"] = 9.9e-5
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        runner.load_spread_model(str(path), "XAUUSD")
