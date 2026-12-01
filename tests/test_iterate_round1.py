"""B2 迭代线：首轮协议端到端（合成研究库：非零合成点差、留出段与锁箱段物理共存且
价格为 NaN 哨兵、根下有合成标记）。两条台账路径各跑一遍真实的 run_round1（影子 JSONL、
临时正式库，都是彩排模式），编排逻辑（评估顺序、封存规则含 G0 必要条件、占位先于计算、
续跑与重放、关卡补齐、N 与诊断的落盘核对、异常按阶段机留痕、预算 / 模式 / 卡号前置条件）
用替身快速验证；另有真实的折内缺口复位与按正式 G3 segments 的逐折逐时刻对账。不读任何真实行情。"""
import json
import pathlib

import numpy as np
import pandas as pd
import pytest

from mt5quant.research.iterate import round1 as proto, runner, synthetic
from mt5quant.costs.spread import SpreadModel, SpreadStat
from mt5quant.research.iterate.evaluator import build_costs, cost_version, entry_policy, make_spec
from mt5quant.research.iterate.ledger import ShadowTrialLedger
from mt5quant.strategies.base import BaseStrategy, ExitRules, RequiredData
from mt5quant.research.iterate.official import DIAG_GATE, OfficialTrialLedger
from mt5quant.research.ledger import Ledger
import sqlite3
from mt5quant.validation.gates import load_gates
from mt5data.sessions import SessionPolicy

ROUND = "R-B2-TEST"
ENABLED = ("no_route", "route_er035", "route_er050", "trend_only", "range_only",
           "buy_hold", "hist_mean_baseline")
CARD_MAP = {sid: (f"C90{i + 1:02d}", 1) for i, sid in enumerate(ENABLED)}
SESSIONS = str(runner.SESSIONS_PATH)

_BARS_CACHE: dict = {}


def make_store(root, *, seed=synthetic.REHEARSAL_SEED, start="2019-01-01", gap=None) -> str:
    key = (seed, start)
    if key not in _BARS_CACHE:                                  # 合成 bar 只生成一次（每份约 3 秒）
        _BARS_CACHE[key] = synthetic.synth_bars(synthetic.synth_times(start=start), seed=seed)
    payload, watermarks = synthetic.synth_spread_payload()
    return synthetic.write_store(root, _BARS_CACHE[key], payload=payload, watermarks=watermarks,
                                 known_gaps=gap)


def open_round(path, *, budget: int = 8, round_id: str = ROUND) -> None:
    with Ledger(str(path)) as led:
        led.record_round_open(
            round_id=round_id, candidates=["C900"], trial_budget=budget, lockbox_uses_max=1,
            dsr_trial_scope="rounds_lineage", advance_rule="pre-written", close_rule="budget",
            approved_by="pytest", evaluation={"C900": {}}, toml_sha256="0" * 64,
            git_commit="1" * 40)


GIT = {"branch": "test", "commit": "0" * 40, "dirty": False}
REH = {"mode": "rehearsal", "allow_official_in_rehearsal": True}


def _assert_mechanically_complete(summary: dict, *, used: int = 7) -> None:
    led = summary["ledger"]
    assert led["budget"] == 8 and led["used"] == used and led["remaining"] == 8 - used
    assert led["holdout_claims"] == 0 and led["g5_uses"] == 0 and led["lockbox_reads"] == 0
    assert summary["mode"] == "rehearsal" and summary["decision"]["stopped"] is None
    assert summary["g0_note"].startswith("编排器自己的 G0")            # TS3：不是正式 G0 的预演
    for sid, out in summary["slots"].items():
        assert out["g0"]["probes"] == 100 and out["g0"]["passed"] is True, sid
        # 第五轮评审 MR2-b：coverage 是主仓 run_g0 顶层记录的转记（不再有 B2 侧补足）
        cov = out["g0"]["coverage"]
        assert cov["probes_requested"] == 100 and cov["probes_effective"] == 100
        assert cov["shortfall"] is False and cov["probes_available"] >= 100
        assert cov["probes_effective"] == out["g0"]["probes_run"] == summary["g0_coverage"][sid]["probes_effective"]
        assert set(out["pressure"]) == {"x1.5", "x2", "slippage", "delay"}
        assert len(out["folds"]) == len(summary["windows"]["list"]) >= 4 and out["n_folds"] == len(out["folds"])
        pay = out["payload"]
        assert pay["prior_exposure"] and pay["all_dev_numbers_are_exploratory"] is True
        assert pay["identity"]["cost"].startswith("spread-only") and "swap=0" in pay["identity"]["cost"]
        assert "thin_hour=missing" in pay["identity"]["cost"]
        assert len(pay["trial_key"]) == 64 and len(pay["strategy_sha"]) == 64
        assert len(pay["identity"]["gaps_sha256"]) == 64            # T241：缺口清单 sha 进身份
        assert out["g3_reconciliation_not_applicable"] is False     # 无缺口 → 对账适用
        assert out["oos"]["trades"] >= 0 and "total_return" in out["oos"]
        # RS4：三个零分项从成交记录加总（两套成交：测试窗内入场 / 测试窗内仍持仓），都是看得见的 0
        for k in ("commission_total", "swap_total", "slippage_total",
                  "open_commission_total", "open_swap_total", "open_slippage_total"):
            assert out["oos"][k] == 0.0, k
        assert out["oos"]["return_convention"].startswith("b2_fixed_lot")
        assert out["oos_g3"]["return_convention"].startswith("g3") and out["oos_g3"]["bars"] == out["oos"]["bars"]
        d = out["diagnostic"]
        assert d["dsr_series_convention"].startswith("g3") and d["n_trials_disclosure"] == 74 + used
        assert d["n_trials_judgment"] == 296 + used and d["formal_primary_n_outside_round"] == 0
        assert d["dev_standard"]["series"] == "oos_series" and d["dev_standard_g3"]["series"] == "oos_series_g3"
        assert set(out["folds"][0]) >= {"segments", "post_gap_segments", "gaps_in_window", "trades_open_in_test"}
        assert out["segments_total"] == out["n_folds"]                 # 没有缺口 → 每折一段
        # 试次身份的出场按策略实际规则（裁决六 A8）：买入持有恒多、无 SL/TP
        expect_exits = [None, None] if sid == "buy_hold" else [2.0, 3.0]
        assert pay["identity"]["exits"] == expect_exits
    assert summary["windows"]["train_months"] == 24 and summary["windows"]["test_months"] == 6
    assert summary["windows"]["step_months"] == 6 and summary["windows"]["n_folds"] == len(summary["windows"]["list"])
    assert summary["spread_input"]["tick_last_utc"] < "2023-10-24"
    assert summary["spread_input"]["thin_hours_ny"] == [3] and summary["spread_input"]["missing_hours_ny"] == [3, 17]
    table = summary["spread_table"]                                   # 裁决六 B6：整份模型的摘要
    assert table["raw_missing_hours"] == [17] and table["thin_hours_removed"] == [3]
    assert table["n_tradable_hours"] == 22 and table["tradable_hours"] == [h for h in range(24) if h not in (3, 17)]
    assert table["hours_ny"]["3"]["n_days"] == 5 and table["hours_ny"]["4"]["n_days"] == 210
    assert table["fallback_p90"] == max(table["hours_ny"][str(h)]["p90"] for h in table["tradable_hours"])
    assert table["spread_file_sha256"] == summary["spread_input"]["spread_file_sha256"]
    assert summary["data"]["last"] < "2023-10-24" and summary["data"]["holdout_read"] is False
    assert summary["data"]["synthetic"] is True and summary["data"]["known_gaps"] == []
    assert summary["reconciliation_with_formal_g3"]["applicable"] is True
    pe = summary["prior_exposure"]
    assert pe["n_increment_disclosure"] == 74 and pe["n_increment_judgment"] == 296 and pe["not_stacked"] is True
    assert pe["formal_primary_n_outside_round"]["n"] == 0 and pe["this_round_non_voided"] == used
    # codex B-3：判定列 N_j = 并集+296+u（multiple_testing=判定）、披露列 N_d = 并集+74+u
    assert pe["n_trials_disclosure"] == 74 + used and pe["n_trials_judgment"] == 296 + used
    assert pe["n_eff_disclosure"] == max(2, 74 + used) and pe["n_eff_judgment"] == max(2, 296 + used)
    assert summary["multiple_testing"]["n_trials"] == 296 + used
    assert summary["multiple_testing_disclosure"]["n_trials"] == 74 + used
    for state in ("trend_long", "trend_short", "range", "flat"):
        assert state in summary["slots"]["route_er035"]["state_profile"]["occupancy"]
    assert summary["decision"]["sealed_routing_spec"] in (None, "route_er035", "route_er050")
    # 买入持有：零成交（入场在预热段）不得标成 pure_long；按"测试窗内仍持仓"每折 1 笔并注明原因
    bh = summary["slots"]["buy_hold"]
    assert bh["pure_long"] is False and bh["oos"]["trades"] == 0
    assert bh["oos"]["trades_open_in_test"] == bh["n_folds"]
    assert all("预热段入场" in f.get("trade_count_note", "") for f in bh["folds"])
    assert bh["diagnostic"]["buyhold_excess"] is None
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
    assert kinds.count("trial_diag") == 7                              # 每个名额一行诊断（收尾时写）
    assert kinds.index("trial_diag") > max(i for i, k in enumerate(kinds) if k == "trial")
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
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test", sandbox=True) as ad:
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
        assert sorted((r[0], r[1]) for r in gates) == [
            ("B2.dev_segment", 7), ("B2.diagnostics", 7), ("B2.g0", 7)]
        assert led.conn.execute("SELECT COUNT(*) FROM lockbox_uses").fetchone()[0] == 0
        tables = {r[0] for r in led.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "b2_holdout_claims" not in tables                      # 没有领取过：连表都没建
        assert led.round_n_trials(ROUND) == 7 and led.round(ROUND)["status"] == "open"
        stored = [json.loads(r[0])["metrics"]["trial_key"] for r in led.conn.execute(
            "SELECT metrics_json FROM runs ORDER BY run_id").fetchall()]
    assert stored == [summary["slots"][s]["payload"]["trial_key"] for s in ENABLED]   # 与汇总一一对应


# ---------------------------------------------------------------- 编排逻辑（替身，快速）

def fake_result(slot, bars, *, drift=0.0, boom=False, net=None, diff=None, g0=True, trades=10,
                pure_long=False, segments_per_fold=1):
    """替身结果。net / diff 给出时，日收益序列按闭式构造：D = a·D₀ + e（D₀ = 固定的高斯日收益），
    使该名额的净收益恰为 net、相对无路由的日夏普差恰为 diff（无路由用 a=1、e=0 的 D₀；net < 0 时
    D₀ 取均值为负的另一份、a=1，两个条件各自独立成立）。G3 口径序列由同一条权益路径做
    pct_change 得到，与 B2 口径序列不同。"""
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
        negative = net is not None and net < 0
        d0 = rng.normal(-0.02 if negative else 0.001, 0.01, len(uniq))
        s = d0.std(ddof=1)
        a, e = 1.0, 0.0
        if slot.slot_id != proto.NO_ROUTE:
            want_diff = 0.0 if diff is None else diff
            if negative:                                   # 对照夏普为负时才可能"净收益为负、夏普差为正"：
                a, e = 1.0, want_diff * s / np.sqrt(252.0)  # 平移 e 让夏普差恰为 diff，日均值仍为负
            else:
                want_net = float(np.sum(d0)) if net is None else net
                denom = float(np.sum(d0)) + len(uniq) * want_diff * s / np.sqrt(252.0)
                a = want_net / denom
                if want_diff == 0.0:
                    a = 1.0                                # 与对照完全同形 → 夏普差恰为 0（等号边界）
                e = want_diff * a * s / np.sqrt(252.0)
        daily = a * d0 + e
        counts = np.bincount(inv)
        ret = (daily / counts)[inv]
    frame = pd.DataFrame({"time": times, "ret": ret})
    eq = 1.0 + np.cumsum(ret)
    g3 = np.concatenate(([ret[0]], eq[1:] / eq[:-1] - 1.0))
    frame_g3 = pd.DataFrame({"time": times, "ret": g3})
    sd = float(ret.std())
    sharpe = float(ret.mean() / sd) if sd > 0 else None
    windows = summary_windows(bars)
    return {"slot": slot.describe(), "g0": {"passed": g0, "probes": 100, "probes_run": 100,
                                             "coverage": {"seed": 7, "probes_requested": 100,
                                                          "probes_effective": 99}},
            "oos": {"total_return": float(frame["ret"].sum()), "sharpe": sharpe,
                    "trades": trades, "trades_open_in_test": trades,
                    "commission_total": 0.0, "swap_total": 0.0, "slippage_total": 0.0,
                    "open_commission_total": 0.0, "open_swap_total": 0.0, "open_slippage_total": 0.0,
                    "return_convention": "b2_fixed_lot(delta_equity / initial_capital)"},
            "oos_g3": {"total_return_g3": float(np.prod(1 + g3) - 1.0), "sharpe_g3": 0.1,
                       "bars": len(ret), "return_convention": "g3(equity pct_change, stitched)"},
            "n_folds": len(windows), "identity": {}, "reservation": {},
            "pressure": {k: {"expectancy_per_trade": 0.1, "net_total": 1.0, "trades": 3}
                         for k in proto.VARIANTS},
            "folds": [{"test_start": w["test_start"], "test_end": w["test_end"], "trades": trades,
                       "trades_open_in_test": trades, "segments": segments_per_fold,
                       "post_gap_segments": segments_per_fold - 1, "gaps_in_window": []}
                      for w in windows],
            "windows": windows, "segments_total": len(windows) * segments_per_fold,
            "pure_long": bool(pure_long and trades > 0), "state_profile": None,
            "timings": {"g0_s": 0.0, "folds_s": 0.0},
            "oos_series": frame, "oos_series_g3": frame_g3}


def summary_windows(bars):
    return proto.window_table(proto.plan_monthly_windows(pd.to_datetime(bars["time"])))


def fake_eval(**by_slot):
    """替身评估函数：by_slot = {slot_id: fake_result 的关键字}，缺省 drift=0。"""
    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
        return fake_result(slot, bars, **by_slot.get(slot.slot_id, {}))
    return fake


def test_order_and_sealing_rule(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
        calls.append(slot.slot_id)
        drift = {"no_route": 0.0, "route_er035": 0.0005}.get(slot.slot_id, 0.0)   # 首规格达标
        return fake_result(slot, bars, drift=drift)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert calls == ["no_route", "route_er035", "trend_only", "range_only", "buy_hold", "hist_mean_baseline"]
    assert summary["decision"]["sealed_routing_spec"] == "route_er035"
    assert summary["decision"]["improvement_evaluated"] is False and ledger.used() == 6
    assert summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]["passed"] is True


def test_improvement_spec_only_when_first_fails_its_dev_standard(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
        calls.append(slot.slot_id)
        drift = {"no_route": 0.0003, "route_er035": 0.0001, "route_er050": 0.0006}.get(slot.slot_id, 0.0)
        return fake_result(slot, bars, drift=drift)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert calls[2] == "route_er050" and summary["decision"]["sealed_routing_spec"] == "route_er050"
    d = summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]
    assert d["passed"] is False and d["g0_passed"] is True and d["net_return_positive"] is True
    assert ledger.used() == 7


def test_both_routing_specs_pass_seals_the_first_in_order(tmp_path, monkeypatch):
    """评审 RS7（G1）：两个路由规格都达标（只有强制全槽才会发生）→ 按预写顺序封存 0.35。"""
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        proto.NO_ROUTE: {"net": 0.05, "diff": 0.0}, "route_er035": {"net": 0.05, "diff": 0.3},
        "route_er050": {"net": 0.05, "diff": 0.3}}))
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
    # 对照夏普为负时才构造得出"净收益为负、夏普差为正"（对照夏普为正时两者不可能同时成立）
    control = {"net": -0.5, "diff": 0.0} if net < 0 else {"net": 0.05, "diff": 0.0}
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        proto.NO_ROUTE: control, "route_er035": {"net": net, "diff": diff}}))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    d = summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]
    assert d["passed"] is expected and d["net_return_positive"] is (net > 0)
    if net != 0.0:                                                      # 净收益恰为 0 的用例里对照序列无方差
        assert d["daily_sharpe_diff_vs_no_route"] == pytest.approx(diff, abs=1e-9)
    assert summary["decision"]["improvement_evaluated"] is (not expected)


def _out(total_return=0.05, g0=True, shift=0.0):
    """手搭的 out 字典：两天各 24 根的随机收益（同一种子 → 对照与本名额同基线），shift 是逐 bar 平移。"""
    base = np.random.default_rng(42).normal(0.0005, 0.001, 48)
    oos_series = pd.DataFrame({"time": pd.date_range("2020-01-01", periods=48, freq="h"),
                               "ret": base + shift})
    oos_g3 = pd.DataFrame({"time": oos_series["time"], "ret": oos_series["ret"] * 0.5})
    return {"g0": {"passed": g0, "probes_run": 100}, "oos": {"total_return": total_return},
            "oos_g3": {"total_return_g3": total_return * 0.5},
            "oos_series": oos_series, "oos_series_g3": oos_g3}


def test_dev_standard_is_a_conjunction_of_g0_net_and_sharpe_diff():
    """评审 TS4（F1）：三个条件各自单独钉住——去掉任何一个，其余两个都满足也不达标。"""
    control = _out(total_return=0.02, g0=True)
    better = _out(0.05, shift=0.0005)                                # 逐 bar 平移：均值升、方差不变 → 夏普升
    assert runner._dev_standard(better, control)["passed"] is True              # 三个都满足
    assert runner._dev_standard(better, control)["g0_passed"] is True
    assert runner._dev_standard(better, control)["daily_sharpe_diff_vs_no_route"] > 0
    worse_g0 = dict(better, g0={"passed": False})
    assert runner._dev_standard(worse_g0, control)["passed"] is False           # 本名额 G0 不过
    assert runner._dev_standard(worse_g0, control)["g0_passed"] is False
    assert runner._dev_standard(better, _out(0.02, g0=False))["passed"] is False   # 对照 G0 不过
    assert runner._dev_standard(better, _out(0.02, g0=False))["g0_passed"] is False
    assert runner._dev_standard(_out(0.05, g0=False), control)["passed"] is False   # 本名额 G0 不过
    assert runner._dev_standard(_out(-0.05), control)["passed"] is False         # 净收益 ≤ 0
    assert runner._dev_standard(_out(0.0), control)["passed"] is False
    assert runner._dev_standard(_out(0.05), control)["net_return_positive"] is True
    # 净收益 > 0、夏普差 < 0（均值不变、噪声更大）：不达标——"净收益 > 0"不能单独放行
    noise = np.repeat([0.01, -0.01], 24)                             # 日级噪声：两日之和均值不变、离散更大
    noisier = _out(0.05)
    noisier["oos_series"] = control["oos_series"].assign(ret=control["oos_series"]["ret"] + noise)
    d = runner._dev_standard(noisier, control)
    assert d["net_return_positive"] is True and d["daily_sharpe_diff_vs_no_route"] < 0 and d["passed"] is False
    # 夏普差恰为 0（同一条序列）：不达标（严格不等式）
    same = _out(0.05, shift=0.0)
    d0 = runner._dev_standard(same, control)
    assert d0["daily_sharpe_diff_vs_no_route"] == 0.0 and d0["passed"] is False
    assert runner._dev_standard(_out(0.05), None)["passed"] is False             # 对照未评估：只报净收益


def test_reserve_happens_before_any_computation(tmp_path, monkeypatch):
    """评审 RS7（R3）：评估函数被调用时，同身份的占位已经在台账里（先占位后计算）。"""
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    seen = []

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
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
        assert "replayed" not in s["slots"]["no_route"]
    assert keys[synthetic.REHEARSAL_SEED][0] != keys[7][0] and keys[synthetic.REHEARSAL_SEED][1] != keys[7][1]


def test_exception_leaves_reservation_voided_before_primary(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{proto.NO_ROUTE: {"boom": True}}))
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
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, known_gaps=(), **k: {
        **real(slot, bars), "oos": {**real(slot, bars)["oos"], "swap_total": -0.25}})
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(runner.ProtocolError, match="spread-only"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert [r["to"] for r in ledger.rows("trial_stage")] == ["voided"] and ledger.rows("trial") == []


def test_spread_only_assertion_is_on_the_costs_object_itself(tmp_path, monkeypatch):
    """评审 TS1：断言直接对着装配出的 costs 对象——哪怕成交记录全被滤掉也能抓到非零分项；
    拒绝发生在任何占位之前。"""
    root = make_store(tmp_path / "store")
    model = SpreadModel({"XAUUSD": {h: SpreadStat(4e-5, 5e-5, 6e-5, 100, 210) for h in range(24)}},
                        {"XAUUSD": 4e-5}, mode="relative", sampling="bar_open_m1")
    good = build_costs(model, "XAUUSD")
    runner.assert_spread_only(good, "XAUUSD")                         # 合法的 spread-only
    with_commission = build_costs(model, "XAUUSD")
    with_commission.commission.default_per_lot = 1.0
    with pytest.raises(runner.ProtocolError, match="commission_per_lot"):
        runner.assert_spread_only(with_commission, "XAUUSD")
    with_slip = build_costs(model, "XAUUSD", slippage_fraction=0.1)  # 滑点敏感性档不能当基础口径
    with pytest.raises(runner.ProtocolError, match="slippage"):
        runner.assert_spread_only(with_slip, "XAUUSD")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval())
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    real_build = runner.build_costs
    monkeypatch.setattr(runner, "build_costs", lambda m, s, **k: (
        with_commission if "slippage_fraction" not in k else real_build(m, s, **k)))
    with pytest.raises(runner.ProtocolError, match="spread-only"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert ledger.used() == 0 and len(ledger.rows()) == 1             # 任何占位之前拒绝


# ---------------------------------------------------------------- TR1：G0 是推进的必要条件

def test_tr1_control_g0_failure_stops_the_round(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, known_gaps=(), **k: (
        calls.append(slot.slot_id), fake_result(slot, bars, g0=slot.slot_id != proto.NO_ROUTE))[1])
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert calls == [proto.NO_ROUTE]                                   # 对照无效 → 不评估候选、不递补
    assert summary["decision"]["sealed_routing_spec"] is None
    assert summary["decision"]["stopped"]["reason"] == "g0_failed:no_route"
    assert summary["g0_failed_slots"] == [proto.NO_ROUTE] and ledger.used() == 1
    assert summary["slots"][proto.NO_ROUTE]["diagnostic"]["dev_standard"]["passed"] is False


def test_tr1_candidate_g0_failure_is_not_sealed_and_does_not_substitute(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    calls = []
    monkeypatch.setattr(proto, "evaluate_slot", lambda slot, bars, *a, known_gaps=(), **k: (
        calls.append(slot.slot_id), fake_result(slot, bars, g0=slot.slot_id != proto.ROUTING_FIRST,
                                                net=0.05, diff=0.3))[1])
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert proto.ROUTING_IMPROVEMENT not in calls                      # 首规格 G0 失败 → 不递补 0.50
    assert set(calls) == {proto.NO_ROUTE, proto.ROUTING_FIRST, "trend_only", "range_only", "buy_hold",
                          "hist_mean_baseline"}                        # 其余诊断名额照评估
    d = summary["slots"][proto.ROUTING_FIRST]["diagnostic"]["dev_standard"]
    assert d["net_return_positive"] and d["daily_sharpe_diff_vs_no_route"] > 0 and d["passed"] is False
    assert d["g0_passed"] is False and d["note"].endswith("G0 没过——不推进")
    assert summary["decision"]["sealed_routing_spec"] is None
    assert summary["decision"]["stopped"]["reason"] == "g0_failed:route_er035"
    assert summary["decision"]["improvement_evaluated"] is False and ledger.used() == 6


def test_tr1_forced_all_in_rehearsal_still_never_seals_a_g0_failure(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        proto.NO_ROUTE: {"net": 0.05, "diff": 0.0},
        proto.ROUTING_FIRST: {"net": 0.05, "diff": 0.3, "g0": False},      # 经济标准过、G0 不过
        proto.ROUTING_IMPROVEMENT: {"net": 0.05, "diff": 0.3, "g0": False}}))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, rehearse_all=True, **REH)
    assert summary["decision"]["improvement_evaluated"] is True and ledger.used() == 7
    assert summary["decision"]["sealed_routing_spec"] is None
    assert summary["g0_failed_slots"] == [proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT]


def test_tr1_improvement_with_g0_failure_is_not_sealed(tmp_path, monkeypatch):
    root = make_store(tmp_path / "store")
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        proto.NO_ROUTE: {"net": 0.05, "diff": 0.0},
        proto.ROUTING_FIRST: {"net": 0.05, "diff": -0.3},                  # 经济标准不过、G0 过 → 评估 0.50
        proto.ROUTING_IMPROVEMENT: {"net": 0.05, "diff": 0.3, "g0": False}}))
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert summary["decision"]["improvement_evaluated"] is True and ledger.used() == 7
    assert summary["decision"]["sealed_routing_spec"] is None


# ---------------------------------------------------------------- RR2 / TR2：续跑、重放、N 与诊断

def _crash_once(monkeypatch, slot_id, *, at="evaluate"):
    state = {"done": False}
    real = proto.evaluate_slot

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
        if slot.slot_id == slot_id and not state["done"]:
            state["done"] = True
            if at == "evaluate":
                raise RuntimeError("crash during evaluation")
            real(slot, bars, spec, costs, spread_model, symbol, probes=probes, known_gaps=known_gaps)
            raise RuntimeError("crash after evaluation")
        return real(slot, bars, spec, costs, spread_model, symbol, probes=probes, known_gaps=known_gaps)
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
    assert kinds.count("trial_reserve") == 6 and kinds.count("trial") == 6 and kinds.count("trial_diag") == 6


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
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    real_record = ShadowTrialLedger.record_trial
    state = {"boom": True}

    def flaky(self, rid, payload):
        if state["boom"]:
            state["boom"] = False
            raise OSError("disk full")
        return real_record(self, rid, payload)
    monkeypatch.setattr(ShadowTrialLedger, "record_trial", flaky)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(OSError):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    stages = [r["stage"] for r in ledger._reservations().values()]
    assert stages == ["reached_primary"] and ledger.used() == 1   # 不是 failed；名额不回收
    assert ledger.rows("trial") == []
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert summary["ledger"]["resumed_slots"] == ["no_route"] and summary["ledger"]["used"] == 6
    assert len(ledger.rows("trial")) == 6 and len(ledger.rows("trial_diag")) == 6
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


def _diag(snapshot: dict) -> dict:
    return {k: (v["diagnostic"]["dsr_v0_judgment"]["probability"], v["diagnostic"]["n_trials_judgment"],
                v["diagnostic"]["n_trials_disclosure"]) for k, v in snapshot["slots"].items()}


def test_tr2_n_and_dsr_are_identical_across_clean_run_replay_and_resume(tmp_path, monkeypatch):
    """评审 TR2：正式主检验 N 的起点按正式身份只取一次去重并集（不含本轮自己的 run）——
    干净跑 / 重放 / 续跑读到的 N 与 DSR 逐项相同；诊断落台账，重放时核对。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        kw = dict(data_root=root, ledger=ad, sessions_path=SESSIONS, log=lambda *_: None, git=GIT,
                  card_map=CARD_MAP, **REH)
        clean = runner.run_round1(**kw)
        assert clean["prior_exposure"]["n_trials_disclosure"] == 74 + 6 and clean["prior_exposure"]["n_trials_judgment"] == 296 + 6
        outside = clean["prior_exposure"]["formal_primary_n_outside_round"]
        assert outside["n"] == 0 and outside["project_n_dedup_rounds"] == 0   # 起点不含本轮自己的 run
        assert clean["prior_exposure"]["this_round_dedup_runs_at_start"] == 0   # 干净跑开始时本轮还没有 run
        assert ad.primary_n() == 6                                          # 旧口径会把它们数进去
        replay = runner.run_round1(**kw)
        assert replay["prior_exposure"]["this_round_dedup_runs_at_start"] == 6  # 重放开始时本轮 6 条 run 已在库里
        strip = lambda d: {k: v for k, v in d.items() if k != "this_round_dedup_runs_at_start"}  # noqa: E731
        assert strip(replay["prior_exposure"]) == strip(clean["prior_exposure"])
        assert _diag(replay) == _diag(clean) and replay["multiple_testing"] == clean["multiple_testing"]
        assert replay["multiple_testing_disclosure"] == clean["multiple_testing_disclosure"]
        for sid, card in ((s, CARD_MAP[s][0]) for s in clean["slots"]):
            stored = ad.stored_diag(card)
            assert stored["n_trials_disclosure"] == 80 and stored["n_trials_judgment"] == 302
            assert stored["dsr_v0_judgment"] == clean["slots"][sid]["diagnostic"]["dsr_v0_judgment"]
            assert ad.gates_of(ad.run_id_of(card)).keys() == {"B2.g0", "B2.dev_segment", DIAG_GATE}
    # 影子台账同理
    shadow = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    s1 = runner.run_round1(data_root=root, ledger=shadow, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    s2 = runner.run_round1(data_root=root, ledger=shadow, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert s1["prior_exposure"] == s2["prior_exposure"] and _diag(s1) == _diag(s2)
    assert shadow.stored_diag(s1["slots"]["no_route"]["payload"]["trial_key"])["n_trials_disclosure"] == 80


def test_tr2_replay_refuses_when_the_formal_n_changed_underneath(tmp_path, monkeypatch):
    """评审 TR2：两遍之间正式台账里多了别的轮的研究 run → N 变了 → 重放的诊断与台账里存的不一致 → 拒绝。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        clean = runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS, log=lambda *_: None,
                                  git=GIT, card_map=CARD_MAP, **REH)
        assert clean["prior_exposure"]["n_trials_disclosure"] == 80
    with Ledger(str(path)) as led:                                          # 另一轮落了一条研究 run
        led.record_round_open(round_id="R-LATER", candidates=["C"], trial_budget=8, lockbox_uses_max=1,
                              dsr_trial_scope="rounds_lineage", advance_rule="x", close_rule="x",
                              approved_by="pytest", evaluation={"C": {}}, toml_sha256="0" * 64,
                              git_commit="1" * 40)
        led.record_run(card_id="C-LATER-7", card_version=1, strategy="m:C", params={"i": 7},
                       symbol="XAUUSD", timeframe="H1", data_first="2017-01-01T00:00:00",
                       data_last="2023-10-23T23:00:00", data_sha256="v2:abc", engine_version="A-1.7",
                       cost_model_version="spread-only", gates_hash="g" * 64, metrics={"ok": True},
                       strategy_sha="s" * 64, round_id="R-LATER", round_trial_budget=None)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        assert ad.primary_n_outside_round()["n"] == 1                      # 起点变了
        with pytest.raises(runner.ProtocolError, match="诊断"):
            runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS, log=lambda *_: None,
                              git=GIT, card_map=CARD_MAP, **REH)


def test_tr2_diag_mismatch_is_refused_even_when_payload_matches(tmp_path, monkeypatch):
    """载荷一致但诊断不一致（例如有人改了台账里的诊断行）→ 拒绝。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    rows = [json.loads(json.dumps(r)) for r in ledger.rows()]
    for r in rows:                                                          # 把存下来的 DSR 改掉，再重算链
        if r["kind"] == "trial_diag":
            r["dsr_v0_judgment"]["probability"] = 0.99
    path = tmp_path / "shadow.jsonl"
    rewritten = []
    prev = ""
    from mt5quant.research.iterate.ledger import canonical_json
    import hashlib
    for i, r in enumerate(rows, start=1):
        r["seq"], r["prev_hash"] = i, prev
        r.pop("row_hash", None)
        r["row_hash"] = hashlib.sha256(canonical_json(r).encode("utf-8")).hexdigest()
        prev = r["row_hash"]
        rewritten.append(canonical_json(r))
    path.write_text("\n".join(rewritten) + "\n", encoding="utf-8")
    ledger = ShadowTrialLedger(str(path))
    with pytest.raises(runner.ProtocolError, match="诊断"):
        runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)


@pytest.mark.parametrize("crash_at", [1, 2])
def test_resume_backfills_missing_diagnostic_gates_without_new_trials(tmp_path, monkeypatch, crash_at):
    """裁决六 A 节"续跑补关卡"：成功 run 落盘后、两条诊断关卡写全前中断（第一条之前 / 第二条之前），
    续跑补齐关卡、不新增 run、不占名额；之后重放一致。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    real_gate = OfficialTrialLedger.record_gate
    state = {"n": 0}

    def crash_gate(self, run_id, gate, passed, details):
        state["n"] += 1
        if state["n"] == crash_at:
            raise RuntimeError(f"crash before gate call {crash_at}")
        return real_gate(self, run_id, gate, passed, details)
    monkeypatch.setattr(OfficialTrialLedger, "record_gate", crash_gate)
    kw = dict(data_root=root, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, card_map=CARD_MAP, **REH)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        with pytest.raises(RuntimeError, match="crash before gate"):
            runner.run_round1(ledger=ad, **kw)
    monkeypatch.setattr(OfficialTrialLedger, "record_gate", real_gate)
    import sqlite3
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1          # run 已落盘
        names = [r[0] for r in conn.execute("SELECT gate FROM gates").fetchall()]
        assert names == ([] if crash_at == 1 else ["B2.g0"])                         # 关卡没写全
        assert conn.execute("SELECT stage FROM trial_reservations").fetchall() == [("reached_primary",)]
    finally:
        conn.close()
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        resumed = runner.run_round1(ledger=ad, **kw)
        assert resumed["ledger"]["resumed_slots"] == [proto.NO_ROUTE] and resumed["ledger"]["used"] == 6
        assert resumed["decision"]["sealed_routing_spec"] == "route_er035"
        replay = runner.run_round1(ledger=ad, **kw)
        assert len(replay["ledger"]["replayed_slots"]) == 6 and _diag(replay) == _diag(resumed)
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 6         # 没有新增 run
        assert conn.execute("SELECT run_id, COUNT(*) FROM gates GROUP BY run_id").fetchall() == [
            (i, 3) for i in range(1, 7)]                                              # 每 run 三条关卡
        assert conn.execute("SELECT COUNT(*) FROM trial_reservations").fetchone()[0] == 6
    finally:
        conn.close()


def test_diag_gate_is_backfilled_on_replay_when_missing(tmp_path, monkeypatch):
    """诊断关卡写全前中断（此时所有名额已 completed）→ 重放时补写诊断关卡，不新增 run、不占名额。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(route_er035={"drift": 0.0005}))
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    real_gate = OfficialTrialLedger.record_gate
    state = {"n": 0}

    def crash_diag_gate(self, run_id, gate, passed, details):
        if gate == DIAG_GATE:
            state["n"] += 1
            if state["n"] == 1:
                raise RuntimeError("crash before the first diagnostics gate")
        return real_gate(self, run_id, gate, passed, details)
    monkeypatch.setattr(OfficialTrialLedger, "record_gate", crash_diag_gate)
    kw = dict(data_root=root, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, card_map=CARD_MAP, **REH)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        with pytest.raises(RuntimeError, match="diagnostics gate"):
            runner.run_round1(ledger=ad, **kw)
    monkeypatch.setattr(OfficialTrialLedger, "record_gate", real_gate)
    import sqlite3
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 6
        assert conn.execute("SELECT COUNT(*) FROM trial_reservations WHERE stage='completed'").fetchone()[0] == 6
        assert conn.execute("SELECT COUNT(*) FROM gates WHERE gate=?", (DIAG_GATE,)).fetchone()[0] == 0
    finally:
        conn.close()
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        replay = runner.run_round1(ledger=ad, **kw)
        assert len(replay["ledger"]["replayed_slots"]) == 6 and replay["ledger"]["used"] == 6
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 6                  # 没有新 run
        assert conn.execute("SELECT COUNT(*) FROM gates WHERE gate=?", (DIAG_GATE,)).fetchone()[0] == 6
    finally:
        conn.close()


def test_dsr_diagnostics_use_the_g3_series_not_the_b2_series(tmp_path, monkeypatch):
    """评审 TS4（DF14）：标 V3 的 DSR 与多重检验吃的是 G3 口径序列（接线层面的核对）。

    断言**捕获传给 v3_primary_dsr_null_variance 的序列**（等于 G3 口径、不等于 B2 口径），而不是
    比较 DSR 结果字典——CI 的数值环境下两套序列的 DSR 都可能饱和到 probability=0，结果字典相等
    会淹没接线差异（CI #558）。多重检验与 G3 夏普差同法核对输入序列。"""
    from mt5quant.validation.gates import load_gates, v3_primary_dsr_null_variance
    from mt5quant.research.iterate.stats import multiple_testing
    cfg, _ = load_gates()
    captured = {}
    dsr_calls: list[tuple[str, np.ndarray]] = []
    real_dsr = v3_primary_dsr_null_variance

    def spy_dsr(oos_returns, *, n_trials, cfg):
        arr = np.asarray(oos_returns, dtype="float64")
        for sid, out in captured.items():
            g = out["oos_series_g3"]["ret"].to_numpy()
            if len(g) == len(arr) and np.array_equal(g, arr):
                dsr_calls.append((sid, arr.copy()))
                break
        else:
            dsr_calls.append(("<unknown>", arr.copy()))
        return real_dsr(oos_returns, n_trials=n_trials, cfg=cfg)

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
        # 每个名额的序列必须互不相同（本测试核对 DSR 的输入序列按名额归属）：
        # default_rng(abs(hash(slot_id))) 在同一进程内逐名额不同
        out = fake_result(slot, bars, drift=-0.00005 * (1 + abs(hash(slot.slot_id)) % 7))
        captured[slot.slot_id] = out
        return out
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    import mt5quant.research.iterate.runner as runner_mod
    monkeypatch.setattr(runner_mod, "v3_primary_dsr_null_variance", spy_dsr)
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    # 接线核对：传给 DSR 的序列逐名额等于 G3 口径、不等于 B2 口径（不比较 DSR 结果字典——
    # 两套序列的 DSR 在某些数值环境下都饱和到 0，结果相等会淹没接线差异）
    assert len(dsr_calls) >= len(captured)
    called = {}
    for sid, arr in dsr_calls:
        called.setdefault(sid, []).append(arr)
    assert set(called) == set(captured), sorted(called)
    for sid, out in captured.items():
        g3 = out["oos_series_g3"]["ret"].to_numpy()
        b2 = out["oos_series"]["ret"].to_numpy()
        assert not np.array_equal(g3, b2)
        for arr in called[sid]:
            assert np.array_equal(arr, g3)                       # 传进 DSR 的正是 G3 口径
            assert not np.array_equal(arr, b2)
        d = summary["slots"][sid]["diagnostic"]
        assert d["dsr_v0_judgment"] == real_dsr(g3, n_trials=summary["prior_exposure"]["n_trials_judgment"], cfg=cfg)
        assert d["dsr_v0_disclosure"] == real_dsr(
            g3, n_trials=summary["prior_exposure"]["n_trials_disclosure"], cfg=cfg)
    series_g3 = {k: v["oos_series_g3"]["ret"].to_numpy() for k, v in captured.items()}
    assert summary["multiple_testing"] == multiple_testing(series_g3, n_trials=summary["prior_exposure"]["n_trials_judgment"])
    assert summary["multiple_testing_disclosure"] == multiple_testing(
        series_g3, n_trials=summary["prior_exposure"]["n_trials_disclosure"])


def test_pure_long_requires_actual_trades_and_buy_hold_identity_follows_its_exits(tmp_path, monkeypatch):
    """裁决六 A8：零成交不能标成 pure_long；有成交且全多头才是；买入持有的试次身份按它自己的出场规则填。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        "trend_only": {"trades": 0, "pure_long": True},            # 零成交 → pure_long 必须为 False
        "range_only": {"trades": 5, "pure_long": True}}))
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert summary["slots"]["trend_only"]["pure_long"] is False
    assert summary["slots"]["range_only"]["pure_long"] is True
    assert summary["slots"]["trend_only"]["diagnostic"]["buyhold_excess"] is None
    assert summary["slots"]["buy_hold"]["payload"]["identity"]["exits"] == [None, None]
    for sid in summary["slots"]:
        want = [None, None] if sid == "buy_hold" else [2.0, 3.0]
        assert summary["slots"][sid]["payload"]["identity"]["exits"] == want


# ---------------------------------------------------------------- 模式与前置条件（RR2 / 裁决五第 10 项 / TS2）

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
        runner.check_mode(mode, ledger, rehearse, synthetic=synthetic, allow_official_in_rehearsal=True)


def test_check_mode_accepts_the_legitimate_combinations_and_guards_rehearsal_official():
    runner.check_mode("real", _FakeOfficial(), False, synthetic=False)
    runner.check_mode("rehearsal", _FakeLedger(), True, synthetic=True)
    runner.check_mode("rehearsal", _FakeOfficial(), False, synthetic=True, allow_official_in_rehearsal=True)
    with pytest.raises(runner.ProtocolError, match="allow-official-in-rehearsal"):       # 评审 TS2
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


def test_rehearsal_with_official_ledger_needs_the_explicit_switch(tmp_path, monkeypatch):
    """评审 TS2：彩排 + 正式台账，没有显式确认开关 → 拒绝，且发生在任何占位之前。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval())
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        with pytest.raises(runner.ProtocolError, match="allow-official-in-rehearsal"):
            runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS, log=lambda *_: None,
                              git=GIT, card_map=CARD_MAP, mode="rehearsal")
        assert ad.used() == 0


def test_card_map_must_cover_all_slots_before_any_reservation(tmp_path):
    root = make_store(tmp_path / "store")
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, actor="b2-test", sandbox=True) as ad:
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


# ---------------------------------------------------------------- 折内已知缺口：有缺口的合成输入验收

def test_in_fold_known_gap_resets_through_the_target_command(tmp_path):
    """裁决六 A 节：开发视图 meta 登记的已知缺口落在某个测试窗里 → 那一折按缺口分段运行
    （缺口后 200 根内不开仓、跨缺口不计收益），其余折不变；对正式 G3 的逐位对账对这些折不适用。"""
    times = synthetic.synth_times(start="2019-01-01")
    bars = synthetic.synth_bars(times)
    t = pd.to_datetime(bars["time"])
    gap_start, gap_end = pd.Timestamp("2021-03-01"), pd.Timestamp("2021-04-01")
    bars = bars[~((t >= gap_start) & (t < gap_end)).to_numpy()].reset_index(drop=True)
    first_after = pd.to_datetime(bars["time"])
    first_after = first_after[first_after >= gap_end].iloc[0]
    known = [(gap_start, first_after)]
    payload, watermarks = synthetic.synth_spread_payload()
    root = synthetic.write_store(tmp_path / "store", bars, payload=payload, watermarks=watermarks,
                                 known_gaps=known)
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    assert summary["data"]["known_gaps_count"] == 1
    assert summary["data"]["known_gaps"] == [[gap_start.isoformat(), first_after.isoformat()]]
    assert summary["reconciliation_with_formal_g3"]["applicable"] is False
    for sid, out in summary["slots"].items():
        hit = [f for f in out["folds"] if f["gaps_in_window"]]
        assert len(hit) == 1 and hit[0]["segments"] == 2 and hit[0]["post_gap_segments"] == 1, sid
        assert hit[0]["gaps_in_window"] == [[gap_start.isoformat(), first_after.isoformat()]]
        assert all(f["segments"] == 1 and f["post_gap_segments"] == 0 for f in out["folds"] if not f["gaps_in_window"])
        assert out["oos_g3"]["bars"] == out["oos"]["bars"] == sum(
            w["test_bars"] for w in summary["windows"]["list"])        # 测试窗的 bar 数不变
    # 对照：同一份 bar 不登记缺口 → 每折一段、对账适用
    root_plain = synthetic.write_store(tmp_path / "plain", bars, payload=payload, watermarks=watermarks)
    ledger2 = ShadowTrialLedger(str(tmp_path / "plain.jsonl"), round_id=ROUND, max_trials=8)
    plain = runner.run_round1(data_root=root_plain, ledger=ledger2, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, **REH)
    assert plain["data"]["known_gaps_count"] == 0 and plain["reconciliation_with_formal_g3"]["applicable"] is True
    assert all(out["segments_total"] == out["n_folds"] for out in plain["slots"].values())
    # T241 / 评审员点 3（反过来钉）：同一批 bar 换缺口清单 → 规范化清单 sha 进试次身份，
    # trial_key 必须变；实际被缺口分段的折标 g3_reconciliation_not_applicable（正式 G3 逐位对账不适用）
    assert plain["slots"]["trend_only"]["payload"]["trial_key"] != summary["slots"]["trend_only"]["payload"]["trial_key"]
    assert (plain["data"]["known_gaps_sha256"] != summary["data"]["known_gaps_sha256"]
            and len(summary["data"]["known_gaps_sha256"]) == 64)
    for sid, out in summary["slots"].items():
        assert out["g3_reconciliation_not_applicable"] is True, sid
        assert out["payload"]["g3_reconciliation_not_applicable"] is True, sid
        assert all(f["g3_reconciliation_not_applicable"] is True
                   for f in out["folds"] if f["gaps_in_window"]), sid
        assert all(f["g3_reconciliation_not_applicable"] is False
                   for f in out["folds"] if not f["gaps_in_window"]), sid
    for sid, out in plain["slots"].items():
        assert out["g3_reconciliation_not_applicable"] is False, sid
        assert all(f["g3_reconciliation_not_applicable"] is False for f in out["folds"]), sid


# ---------------------------------------------------------------- 两套口径：按正式 G3 segments 逐折逐时刻对账

def _dev_world(start="2016-01-01", seed=3):
    bars = synthetic.synth_bars(synthetic.synth_times(start=start), seed=seed)
    bars = bars[pd.to_datetime(bars["time"]) < pd.Timestamp("2023-10-24")].reset_index(drop=True)
    bars = bars[pd.to_datetime(bars["time"]) >= pd.Timestamp("2017-01-01")].reset_index(drop=True)
    cfg, _ = load_gates()
    payload, _ = synthetic.synth_spread_payload()
    hours = {int(h): SpreadStat(**st) for h, st in payload["per_symbol"]["XAUUSD"].items()}
    model = SpreadModel({"XAUUSD": hours}, payload["overall_median"], mode="relative", sampling="bar_open_m1")
    costs = build_costs(model, "XAUUSD")
    policy = entry_policy(SessionPolicy(), "XAUUSD", costs.spread)
    spec = make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                     initial_capital=10_000.0, session_policy=policy)
    return bars, cfg, model, costs, spec


def test_trend_only_g3_summary_equals_formal_run_g3(tmp_path):
    """唐奇安名额（无折内缺口）：B2 的 G3 口径折序列与正式 run_g3 的折数、长度、汇总夏普相等。"""
    from mt5quant.research.iterate import strategies
    from mt5quant.validation.walkforward import run_g3
    bars, cfg, model, costs, spec = _dev_world()
    out = proto.evaluate_slot(proto.SLOT_BY_ID["trend_only"], bars, spec, costs, model, "XAUUSD", probes=100)
    strat = strategies.DonchianTrend()
    g3 = run_g3(make_spec(strat, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                          initial_capital=10_000.0, session_policy=spec.session_policy),
                bars, costs, grid=[{}], in_sample_sharpe=0.0, cfg=cfg)
    assert out["oos_g3"]["sharpe_g3"] == g3["oos_sharpe"]                 # 同一组数、同一个公式：精确相等
    assert out["oos_g3"]["bars"] == g3["n_test_bars_total"]
    assert out["n_folds"] == len(g3["segments"]) == 9                      # 2017-01 → 2023-10：9 折
    b2 = out["oos_series"]["ret"].to_numpy()
    g3r = out["oos_series_g3"]["ret"].to_numpy()
    assert not np.array_equal(b2, g3r)                                    # 两套口径只在分母上不同
    assert abs(float(b2.sum()) - out["oos_g3"]["total_return_g3"]) < 1e-2


def test_routing_single_specs_reconcile_with_formal_g3_segments_elementwise(tmp_path):
    """裁决六 B8：对两个路由单点（0.35、0.50）按正式 G3 segments 重放（bt 的拼接入口
    _stitch_oos_from_segments）：逐折逐时刻核收益序列（逐位）、拼接顺序、n_OOS，以及两个 N 下的 DSR。"""
    import importlib.util
    from pathlib import Path
    from mt5quant.research.iterate import strategies
    from mt5quant.research.iterate.walkforward import run_lookback
    from mt5quant.validation.gates import v3_primary_dsr_null_variance
    from mt5quant.validation.robustness import run_engine
    from mt5quant.validation.walkforward import run_g3
    spec_bt = importlib.util.spec_from_file_location("bt_mod", Path(runner.REPO_ROOT) / "scripts" / "bt.py")
    bt = importlib.util.module_from_spec(spec_bt)
    spec_bt.loader.exec_module(bt)
    bars, cfg, model, costs, spec = _dev_world()
    times = pd.to_datetime(bars["time"]).reset_index(drop=True)
    for thr in strategies.ER_THRESHOLDS:
        sid = "route_er035" if thr == 0.35 else "route_er050"
        out = proto.evaluate_slot(proto.SLOT_BY_ID[sid], bars, spec, costs, model, "XAUUSD", probes=100)
        strat = strategies.Er24Router()
        spec_g3 = make_spec(strat, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                            initial_capital=10_000.0, session_policy=spec.session_policy)
        g3 = run_g3(spec_g3, bars, costs, grid=[{"er_threshold": thr}], in_sample_sharpe=0.0, cfg=cfg)
        assert all(seg["params"] == {"er_threshold": thr} for seg in g3["segments"])   # 单点：G3 不再择阈值
        # 逐折：按 run_g3 的分段（test_range + 段内 params）重放，每折的 pct_change 序列与 B2 的折序列逐位相同
        lookback = run_lookback(strat)
        per_fold_b2 = []
        for seg, w in zip(g3["segments"], proto.plan_monthly_windows(times)):
            t1, t2 = seg["test_range"]
            assert (t1, t2) == (w["t1"], w["t2"])
            oos = run_engine(spec_g3, bars.iloc[max(0, t1 - lookback):t2], costs, seg["params"])
            formal_fold = oos.equity.astype("float64").iloc[-(t2 - t1 + 1):].pct_change().dropna().to_numpy()
            mine_fold = proto._fold(bars, w, proto.SLOT_BY_ID[sid], strat, spec, costs, model, "XAUUSD")["oos"]
            assert len(mine_fold) == len(formal_fold) == t2 - t1
            assert (mine_fold.view("uint64") == formal_fold.view("uint64")).all()       # 逐折逐时刻逐位
            per_fold_b2.append(mine_fold)
        # 拼接顺序 = 折的时间顺序；与 bt 的拼接入口逐位相同；n_OOS 相同
        stitched = bt._stitch_oos_from_segments(spec_g3, bars, costs, g3["segments"]).to_numpy(dtype="float64")
        mine = out["oos_series_g3"]["ret"].to_numpy()
        assert len(mine) == len(stitched) == g3["n_test_bars_total"] == out["oos_g3"]["bars"]
        assert (mine.view("uint64") == stitched.view("uint64")).all()
        assert (np.concatenate(per_fold_b2).view("uint64") == stitched.view("uint64")).all()
        assert out["oos_series_g3"]["time"].is_monotonic_increasing
        # 两个 N 下的 DSR：B2 的诊断 = 对正式拼接序列用同一个公式
        for n in (80, 302):
            assert v3_primary_dsr_null_variance(mine, n_trials=n, cfg=cfg) ==                 v3_primary_dsr_null_variance(stitched, n_trials=n, cfg=cfg)
        assert out["oos_g3"]["sharpe_g3"] == g3["oos_sharpe"]
        # B2 口径的序列不在正式 G3 的对账范围（正式没有 B2 口径）：只报开发段标准
        assert not np.array_equal(mine, out["oos_series"]["ret"].to_numpy())


# ---------------------------------------------------------------- 第四轮评审：MR1 / S1 / S3

def _set_known_gaps(root, entries: list) -> None:
    """往合成库的 meta.json 里写 known_gaps（只改这一个键）。"""
    mp = pathlib.Path(root) / "bars" / "XAUUSD" / "H1" / "meta.json"
    meta = json.loads(mp.read_text(encoding="utf-8"))
    meta["known_gaps"] = entries
    mp.write_text(json.dumps(meta), encoding="utf-8")


def test_mr1_illegal_known_gaps_entry_is_refused_fail_closed(tmp_path, monkeypatch):
    """第四轮评审 MR1：meta 的 known_gaps 里有非法条目（end 不是时间）。主仓 read_known_gaps 抛
    ValueError（宁可拒读也不静默丢弃）；编排器必须同样拒绝（ProtocolError），而且发生在任何留痕与任何
    占位之前——不能吞成"没有缺口"继续跑（那会让折内分段复位整折失效、汇总还说能与正式 G3 对账）。"""
    from mt5data.quality import read_known_gaps
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval())            # 若编排器放行，这一遍会很快跑完
    root = make_store(tmp_path / "store")
    _set_known_gaps(root, [{"start": "2021-03-01T00:00:00", "end": "not-a-time", "reason": "broken"}])
    with pytest.raises(ValueError):                                    # 主仓那头确实拒读
        read_known_gaps(root, "XAUUSD", "H1")
    times = pd.to_datetime(pd.Series(pd.date_range("2019-01-01", periods=10, freq="h")))
    with pytest.raises(runner.ProtocolError, match="known_gaps"):
        runner.load_known_gaps(root, "XAUUSD", "H1", times)
    shadow = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(runner.ProtocolError, match="known_gaps"):
        runner.run_round1(data_root=root, ledger=shadow, sessions_path=SESSIONS, log=lambda *_: None, git=GIT, **REH)
    assert shadow.used() == 0 and len(shadow.rows()) == 1             # 只有 header：没有占位、没有留痕
    # 正式台账路径同样拒绝，且在任何占位之前
    path = tmp_path / "ledger.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        with pytest.raises(runner.ProtocolError, match="known_gaps"):
            runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS, log=lambda *_: None, git=GIT,
                              card_map=CARD_MAP, **REH)
        assert ad.used() == 0
    # 合法条目照常读取；没有这个键 → 空列表（不是错误）
    good = [{"start": "2021-03-01T00:00:00", "end": "2021-04-01T00:00:00", "reason": "ok"}]
    _set_known_gaps(root, good)
    gaps = runner.load_known_gaps(root, "XAUUSD", "H1", pd.to_datetime(pd.Series(pd.date_range("2019-01-01", periods=60000, freq="h"))))
    assert len(gaps) == 1 and [pd.Timestamp(g[0]) for g in gaps] == [pd.Timestamp("2021-03-01")]
    _set_known_gaps(root, [])
    assert runner.load_known_gaps(root, "XAUUSD", "H1", times) == []


def test_s3_forced_all_never_seals_when_the_first_spec_failed_g0(tmp_path, monkeypatch):
    """第四轮评审 S3：彩排强制全槽下，首规格 G0 不过而改进规格的经济标准与 G0 都过——按裁决六 B1
    "G0 失败不得递补"，封存判定仍为空（彩排与正式同一规则）；改进规格照评估（占 7/8）并如实报出。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        proto.NO_ROUTE: {"net": 0.05, "diff": 0.0},
        proto.ROUTING_FIRST: {"net": 0.05, "diff": 0.3, "g0": False},
        proto.ROUTING_IMPROVEMENT: {"net": 0.05, "diff": 0.3}}))
    root = make_store(tmp_path / "store")
    ledger = ShadowTrialLedger(str(tmp_path / "shadow.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, rehearse_all=True, **REH)
    assert summary["decision"]["improvement_evaluated"] is True and ledger.used() == 7
    d50 = summary["slots"][proto.ROUTING_IMPROVEMENT]["diagnostic"]["dev_standard"]
    assert d50["passed"] is True and d50["g0_passed"] is True       # 改进规格自己达标……
    assert summary["decision"]["sealed_routing_spec"] is None       # ……但首规格 G0 失败后不得递补
    assert summary["decision"]["stopped"]["reason"] == "g0_failed:route_er035"
    assert "no sealing once a G0 failure stopped the routing line" in summary["decision"]["sealing_rule"]


def test_s1_probe_sampler_is_t238_topped_up_and_fail_closed():
    """第五轮评审 MR2-a（钉 T238 之后的主仓行为）：``draw_probe_positions`` 沿同一条随机流补足、
    恰返回 ``min(probes, 值域)`` 个不同位置——按固定规则 no_route 的名额号种子首抽只有 99 个不同、
    补到 100；值域只有 60 个位置、请求 100 时返回全部 60 个。``run_g0`` 对实际个数偏离
    ``min(probes, 可用)`` fail-closed（抛 RuntimeError）——T238 的守卫比任何"静默补掉"都强，
    B2 不再有第二份补足实现。"""
    from mt5quant.validation.lookahead import draw_probe_positions, g0_seed
    from mt5quant.research.iterate.round1 import G0_PROBES
    lo, hi, n = 1224 - 1, 40365 - 1, 100                                # 开发段 40,365 根、回看 1224
    seed_no_route = g0_seed("no_route")
    drawn = draw_probe_positions(lo, hi, n, seed_no_route)
    assert len(drawn) == len(set(drawn)) == min(n, hi - lo + 1) == 100   # T238：恰 min(probes, 值域)
    # T238 的补足是"首抽与补足前的实现逐位一致 → 原位置一个不少"：首抽 100 个的位置全在结果里
    rng = np.random.default_rng(seed_no_route)
    first = {int(x) for x in rng.integers(lo, hi + 1, size=n)}
    assert first <= set(drawn) and len(first) == 99                     # 首抽确实只有 99 个不同
    assert len(set(drawn) - first) == 1                                 # 沿同一随机流补足 1 个
    for sid in ("trend_only", "route_er035", "route_er050"):            # 其余名额首抽即 100：不补
        drawn2 = draw_probe_positions(lo, hi, n, g0_seed(sid))
        assert len(drawn2) == len(set(drawn2)) == 100
    # 值域不足：返回区间内全部整数（60 个）
    small = draw_probe_positions(0, 59, 100, 7)
    assert len(small) == 60 and set(small) == set(range(60))
    assert draw_probe_positions(lo, hi, 0, 1) == [] and draw_probe_positions(5, 3, 10, 1) == []
    assert G0_PROBES == 100


def test_s1_run_g0_records_probes_available_and_run():
    """T238 的 run_g0 顶层记 probes / probes_available / probes_run（= min(probes, 可用)），并带
    fail-closed 守卫——B2 的 coverage 转记以它为唯一来源。"""
    rng = np.random.default_rng(9)
    n = 3000
    frame = pd.DataFrame({"time": pd.date_range("2020-01-01", periods=n, freq="h"),
                          "open": 100.0, "high": 101.0, "low": 99.0,
                          "close": 100.0 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))})
    from mt5quant.research.iterate import strategies
    from mt5quant.validation.lookahead import run_g0
    strat = strategies.DonchianTrend()
    g0 = run_g0(strat, frame, {}, probes=100, card_id="trend_only")
    assert g0["probes"] == 100 and g0["probes_available"] == n - strategies.DONCHIAN_LOOKBACK + 1
    assert g0["probes_run"] == min(100, g0["probes_available"]) == 100


def test_s1_g0_coverage_transcribes_run_g0_and_marks_shortfall():
    """第五轮评审 MR2-b：complete_g0_coverage 是薄壳——把主仓 run_g0 的 probes /
    probes_available / probes_run 转记进 coverage、shortfall = probes_run < probes；
    不再自己仿真补足、不再重算截窗（不读 bars / strategy / params）。"""
    from mt5quant.research.iterate import strategies
    from mt5quant.research.iterate.round1 import complete_g0_coverage

    strat = strategies.RangeMeanRevert()
    slot = proto.SLOT_BY_ID["range_only"]
    frame = pd.DataFrame({"time": pd.date_range("2020-01-01", periods=3000, freq="h"),
                          "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0})
    g0 = {"passed": True, "window_violations": [], "probes": 100,
          "probes_available": 3000 - strategies.RANGE_LOOKBACK + 1, "probes_run": 100}
    complete_g0_coverage(g0, strat, frame, slot, params={}, probes=100)
    cov = g0["coverage"]
    assert cov["probes_requested"] == 100 and cov["probes_available"] == g0["probes_available"]
    assert cov["probes_effective"] == 100 and cov["shortfall"] is False
    assert "topped_up_positions" not in cov and "topped_up_checked" not in cov
    assert "T238" in cov["note"] and "fail-closed" in cov["note"]
    assert g0["passed"] is True and g0["window_violations"] == []
    # shortfall：可用位置不足 probes（主仓如实记录 probes_run = probes_available < probes）
    short = {"passed": True, "window_violations": [], "probes": 100,
             "probes_available": 11, "probes_run": 11}
    complete_g0_coverage(short, strat, frame.iloc[:50], slot, params={}, probes=100)
    sc = short["coverage"]
    assert sc["shortfall"] is True and sc["probes_effective"] == 11 and sc["probes_requested"] == 100
    assert "shortfall_note" in sc
    # 没有顶层记录（旧 run_g0 结果）→ probes_effective 回退为 0 并如实标 shortfall，不猜
    bare = {"passed": True, "window_violations": []}
    complete_g0_coverage(bare, strat, frame, slot, params={}, probes=100)
    assert bare["coverage"]["probes_effective"] == 0 and bare["coverage"]["shortfall"] is True
    # 转记不碰窗口判定：窗口违规保持原样
    broken = {"passed": True, "window_violations": [7], "probes": 100, "probes_available": 100, "probes_run": 100}
    complete_g0_coverage(broken, strat, frame, slot, params={}, probes=100)
    assert broken["passed"] is True and broken["window_violations"] == [7]     # 判定归主仓，不覆盖
    # 种子规则不变（名额号的 crc32）；coverage 本体由 complete_g0_coverage 转记，g0_coverage 已删（S12）

def _cli():
    import importlib.util
    from pathlib import Path as _P
    spec_ = importlib.util.spec_from_file_location(
        "b2_iterate_cli", _P(runner.REPO_ROOT) / "scripts" / "research" / "b2_iterate.py")
    mod = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(mod)
    return mod


def test_cli_precheck_refuses_before_opening_any_ledger(tmp_path):
    """目标命令的入口检查：真实入口的三项拒绝、彩排入口对无标记库的拒绝、彩排指向正式台账须显式
    开关（TS2），都发生在打开台账之前。"""
    import argparse
    cli = _cli()
    marked = make_store(tmp_path / "marked")
    unmarked = make_store(tmp_path / "unmarked")
    (tmp_path / "unmarked" / "synthetic.json").unlink()
    base = dict(official_ledger=None, shadow_ledger="s.jsonl", card_map=None, probes=100,
                rehearse_all_slots=False, mode="rehearsal", data_root=marked,
                allow_official_in_rehearsal=False, frozen_view=None)
    cli.precheck(argparse.Namespace(**base), data_root=marked)                     # 合法：彩排 + 带标记
    cli.precheck(argparse.Namespace(**{**base, "mode": "real", "shadow_ledger": None,
                                       "official_ledger": "o.sqlite", "card_map": "c.json",
                                       "frozen_view": "freeze.json",
                                       "data_root": unmarked}), data_root=unmarked)   # 合法：真实 + 无标记 + 冻结件
    cli.precheck(argparse.Namespace(**{**base, "shadow_ledger": None, "official_ledger": "o.sqlite",
                                       "card_map": "c.json", "allow_official_in_rehearsal": True}),
                 data_root=marked)                                                  # 合法：彩排 + 正式库 + 显式开关
    cases = [
        ({**base, "mode": "real"}, "影子台账"),                                    # 真实 + 影子台账
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite",
          "card_map": "c.json", "rehearse_all_slots": True}, "强制全槽"),           # 真实 + 强制全槽
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite",
          "card_map": "c.json"}, "合成库"),                                        # 真实 + 带标记的库
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite"}, "card-map"),
        ({**base, "mode": "real", "shadow_ledger": None, "official_ledger": "o.sqlite",
          "card_map": "c.json", "data_root": unmarked}, "--frozen-view"),            # 真实 + 缺冻结件（T241-b A-5）
        ({**base, "data_root": unmarked}, "synthetic.json"),                       # 彩排 + 无标记
        ({**base, "shadow_ledger": None, "official_ledger": "o.sqlite", "card_map": "c.json"},
         "allow-official-in-rehearsal"),                                           # 彩排 + 正式库，没有开关（TS2）
        ({**base, "probes": 50}, "探针"),
        ({**base, "shadow_ledger": None}, "只能给一个"),
        ({**base, "official_ledger": "o.sqlite"}, "只能给一个"),
    ]
    for over, word in cases:
        with pytest.raises(SystemExit, match=word):
            cli.precheck(argparse.Namespace(**over), data_root=over["data_root"])
    assert not (tmp_path / "s.jsonl").exists() and not (tmp_path / "o.sqlite").exists()   # 什么都没打开


def test_synthetic_generators_produce_valid_bars_markers_and_sentinels(tmp_path):
    """两个安慰剂生成器（缺省 = 继续路径；regimed = 封存路径）：OHLC 自洽、留出段与锁箱段是 NaN 哨兵、
    稀疏的 2014–2016 每天一根；合成库根下有 synthetic.json 标记，点差里有薄桶；带缺口的库登记 known_gaps。"""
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
    gapped = synthetic.make_synthetic_store(tmp_path / "store-gap", gap=("2021-03-01", "2021-04-01"))
    from mt5data.quality import read_known_gaps
    gaps = read_known_gaps(gapped, "XAUUSD", "H1")
    assert len(gaps) == 1 and pd.Timestamp(gaps[0][0]) == pd.Timestamp("2021-03-01")
    gb = pd.read_parquet(Path_(gapped) / "bars" / "XAUUSD" / "H1" / "data.parquet", columns=["time"])
    gt = pd.to_datetime(gb["time"])
    assert not ((gt >= pd.Timestamp("2021-03-01")) & (gt < pd.Timestamp("2021-04-01"))).any()
    assert pd.Timestamp(gaps[0][1]) == gt[gt >= pd.Timestamp("2021-04-01")].iloc[0]


def Path_(root):
    from pathlib import Path
    return Path(root)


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
                                 data_sha256="v2:b", cost_version="spread-only",
                                 gaps_sha256="d" * 64)
    again = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only",
                                 gaps_sha256="d" * 64)
    other = proto.trial_identity(proto.SLOT_BY_ID["route_er050"], strategy_sha="a" * 64,
                                 data_sha256="v2:b", cost_version="spread-only",
                                 gaps_sha256="d" * 64)
    assert ident == again and ident["trial_key"] != other["trial_key"]
    base = {"strategy_sha": "a" * 64, "data_sha256": "v2:b", "cost_version": "spread-only",
            "gaps_sha256": "d" * 64}
    for kw in ({"strategy_sha": "c" * 64}, {"data_sha256": "v2:c"},
               {"cost_version": "spread-only;scale=1.5"}, {"gaps_sha256": "e" * 64}):
        changed = proto.trial_identity(proto.SLOT_BY_ID["route_er035"], **{**base, **kw})
        assert changed["trial_key"] != ident["trial_key"]              # 代码 / 数据 / 成本 / 缺口清单都进身份
    assert ident["identity"]["protocol"] == proto.PROTOCOL_VERSION == "b2-round1-v3"
    assert ident["identity"]["exits"] == [2.0, 3.0]
    bh = proto.trial_identity(proto.SLOT_BY_ID["buy_hold"], **base)
    assert bh["identity"]["exits"] == [None, None]                       # 买入持有按实际出场规则填
    assert cost_version({"spread_input_sha256": "i" * 64, "spread_model_sha256": "m" * 64}).count("i" * 16) == 1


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
    assert len(out["segments"]) == 1 and out["segments"][0]["post_gap"] is False
    # 两种口径逐折都返回：G3（权益百分比变化）与 B2（权益变动 ÷ 初始资金）
    assert len(out["oos"]) == len(out["oos_b2"]) == 40
    assert out["oos_b2"] == pytest.approx(out["frame"]["ret"].to_numpy())
    assert all("oos_b2" in x for x in out["variants"].values())
    # 两套成交：测试窗内入场 1 笔；测试窗内仍持仓（含预热段入场）也是 1 笔
    assert len(out["trades"]) == 1 and len(out["trades_open"]) == 1


def test_fold_runs_with_at_least_the_engine_warmup():
    """RS9：首轮切片恒带 ≥ 200 根预热（ATR14 收敛），即使策略回看只有 1 根（历史均值基准）。"""
    from mt5quant.research.iterate import strategies
    from mt5quant.research.iterate.walkforward import fold_slice, run_lookback
    window = {"t0": 500, "t1": 1000, "t2": 1200, "train_start": None, "test_start": None, "test_end": None}
    sl = fold_slice(window, run_lookback(strategies.HistMeanBaseline()))
    assert sl.start == 1000 - 200 and sl.stop == 1200



# ---------------------------------------------------------------- T240 项 1：延迟档段内生成目标

def test_delay_variant_after_gap_is_independent_of_pre_gap_bars():
    """T240 项 1：延迟档在**段内**生成目标再延迟——两份合成输入段后逐位相同、只改段前行情，
    缺口后段的延迟目标、成交与净利必须相同。旧实现整帧生成再切段会把段前信息带进缺口后
    （禁入 200 根之后，唐奇安通道 480 根 / 突破印 720 根仍可越过缺口）。"""
    gap_start, gap_end = pd.Timestamp("2021-06-01"), pd.Timestamp("2021-07-01")
    gap = (gap_start, gap_end)          # 首根缺失 bar → 缺口后首根
    times = pd.date_range("2019-01-01", "2023-10-23 23:00", freq="h")
    times = times[times.dayofweek < 5]
    rng = np.random.default_rng(31)
    close = 1000.0 * np.exp(np.cumsum(rng.normal(0.0, 0.0015, len(times))))
    idx = np.flatnonzero(np.asarray(times < gap_start))
    close_b = close.copy()
    close_b[idx] = (close_b[idx] * (1.0 + 0.02 * np.sin(np.arange(idx.size) * 2 * np.pi / 37))
                    + np.where(idx % 173 == 0, -8.0, 0.0))

    def bars_from(close_arr):
        frame = pd.DataFrame({"time": times, "open": close_arr,
                              "high": close_arr * 1.0005, "low": close_arr * 0.9995,
                              "close": close_arr})
        keep = ~(np.asarray(times >= gap_start) & np.asarray(times < gap_end))
        return frame[keep].reset_index(drop=True)

    bars_a, bars_b = bars_from(close), bars_from(close_b)
    post_mask = ((pd.to_datetime(bars_a["time"]) >= gap_end)
                 & (pd.to_datetime(bars_a["time"]) < pd.Timestamp("2023-10-24"))).to_numpy()
    assert (bars_a.loc[post_mask, ["open", "high", "low", "close"]].to_numpy()
            == bars_b.loc[post_mask, ["open", "high", "low", "close"]].to_numpy()).all()
    pre_mask = (pd.to_datetime(bars_a["time"]) < gap_start).to_numpy()
    assert not (bars_a.loc[pre_mask, "close"].to_numpy()
                == bars_b.loc[pre_mask, "close"].to_numpy()).all()

    from mt5quant.research.iterate import strategies, walkforward
    strat = strategies.DonchianTrend()
    model = SpreadModel({"XAUUSD": {h: SpreadStat(4e-5, 5e-5, 6e-5, 100, 210) for h in range(24)}},
                        {"XAUUSD": 4e-5}, mode="relative", sampling="bar_open_m1")
    costs = build_costs(model, "XAUUSD")
    spec = make_spec(None, symbol="XAUUSD", timeframe="H1", contract_size=100.0, volume_lots=0.01,
                     initial_capital=10_000.0,
                     session_policy=entry_policy(SessionPolicy(), "XAUUSD", costs.spread))
    lookback = walkforward.run_lookback(strat)
    t_all = pd.to_datetime(bars_a["time"]).reset_index(drop=True)
    win = next(w for w in walkforward.plan_monthly_windows(t_all)
               if pd.Timestamp(w["test_start"]) >= gap_end)

    # 基础档（fold_runs 在段内跑策略）：段后逐位相同——旧有行为
    runs_a = walkforward.fold_runs(bars_a, win, strat, spec, costs, lookback=lookback, known_gaps=[gap])
    runs_b = walkforward.fold_runs(bars_b, win, strat, spec, costs, lookback=lookback, known_gaps=[gap])
    post_a = next(r for r in runs_a if r["segment"]["post_gap"])
    post_b = next(r for r in runs_b if r["segment"]["post_gap"])
    assert (post_a["oos"].view("uint64") == post_b["oos"].view("uint64")).all()

    # 延迟档（round1._fold）：段内生成目标再延迟——T240 项 1 的修复
    out_a = proto._fold(bars_a, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs,
                        model, "XAUUSD", known_gaps=[gap])
    out_b = proto._fold(bars_b, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs,
                        model, "XAUUSD", known_gaps=[gap])
    da, db = out_a["variants"]["delay"], out_b["variants"]["delay"]
    assert (da["oos"].view("uint64") == db["oos"].view("uint64")).all()
    assert (da["oos_b2"].view("uint64") == db["oos_b2"].view("uint64")).all()
    na = float(da["trades"]["net"].sum()) if len(da["trades"]) else 0.0
    nb = float(db["trades"]["net"].sum()) if len(db["trades"]) else 0.0
    assert (len(da["trades"]), na) == (len(db["trades"]), nb)
    # 无缺口回归：单段时延迟档仍等于"整帧目标延迟一根"（段 == 整条切片，两种生成域一致）
    out_a2 = proto._fold(bars_a, win, proto.SLOT_BY_ID["trend_only"], strat, spec, costs,
                         model, "XAUUSD", known_gaps=())
    assert out_a2["variants"]["delay"]["oos"].shape == out_a2["oos"].shape


# ---------------------------------------------------------------- T240 项 3：真实入口冻结规格

@pytest.mark.parametrize("kwargs,word", [
    ({"symbol": "BTCUSD"}, "品种"),
    ({"timeframe": "M15"}, "周期"),
    ({"volume_lots": 0.02}, "手数"),
    ({"initial_capital": 20_000.0}, "本金"),
])
def test_real_entry_rejects_deviation_from_frozen_spec_before_any_footprint(tmp_path, kwargs, word):
    """T240 项 3：真实入口（读正式台账那条）在读行情、占位之前核品种、周期、手数、本金与登记身份
    一致——trial_identity 固定登记 XAUUSD/H1、0.01 手、10000 初资；偏离就在产生任何足迹前拒绝。
    影子/合成路径不受影响（可用别的参数做沙盒）。"""
    root = make_store(tmp_path / "store")
    shadow = ShadowTrialLedger(str(tmp_path / f"shadow-{word}.jsonl"), round_id=ROUND, max_trials=8)
    with pytest.raises(runner.ProtocolError, match=word):
        runner.run_round1(data_root=root, ledger=shadow, sessions_path=SESSIONS,
                          log=lambda *_: None, git=GIT, mode="real", **kwargs)
    assert shadow.used() == 0 and len(shadow.rows()) == 1             # 只读过 header：无留痕、无占位
    path = tmp_path / f"ledger-{word}.sqlite"
    open_round(path)
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        with pytest.raises(runner.ProtocolError, match=word):
            runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, card_map=CARD_MAP, mode="real", **kwargs)
        assert ad.used() == 0                                          # 任何占位之前拒绝
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM trial_reservations").fetchone()[0] == 0
    finally:
        conn.close()


def test_real_entry_accepts_the_frozen_spec(tmp_path):
    """合法默认值（XAUUSD/H1、0.01 手、10000 初资、双谱系 H002+H005）通行
    （走到预算/卡表检查）。"""
    root = make_store(tmp_path / "store")
    (tmp_path / "store" / "synthetic.json").unlink()               # 真实入口要求无合成标记
    path = tmp_path / "ledger.sqlite"
    open_round(path, budget=20)                                       # 预算 20：规格检查之后的下一道守卫
    with OfficialTrialLedger(str(path), round_id=ROUND, sandbox=True) as ad:
        # 规格检查（含 T242 双谱系：合法声明 ["H002","H005"]）通过后才会走到后面的前置条件
        # （预算不符触发下一道，证明没被规格拦住）。--frozen-view 只要求非空（T241-b A-5）；
        # 其内容核对在预算检查之后才发生。
        import os
        with pytest.raises(runner.ProtocolError) as ei:
            runner.run_round1(data_root=root, ledger=ad, sessions_path=SESSIONS,
                              log=lambda *_: None, git=GIT, mode="real", card_map=CARD_MAP,
                              continues_families=("H002", "H005"),
                              frozen_view=os.path.join(root, "freeze.json"))
        assert "预算" in str(ei.value)


# ---------------------------------------------------------------- T240 项 4：推进判定核实跑 ≥ 100

def _fake_slot_result(slot, bars, *, probes_run, **kw):
    out = fake_result(slot, bars, **kw)
    out["g0"] = {**out["g0"], "passed": True, "probes_run": probes_run,
                 "coverage": {"probes_requested": 100, "probes_effective": min(100, probes_run),
                              "shortfall": probes_run < 100}}
    return out


@pytest.mark.parametrize("probes_run,promotes", [(100, True), (99, False), (60, False)])
def test_promotion_requires_at_least_100_effective_probes(tmp_path, monkeypatch, probes_run, promotes):
    """T240 项 4：通用 passed 只看违规，值域不足时可能实跑少于 100 仍为绿——B2 的推进判定另核
    **实跑至少 100**（probes_run ≥ 100）；值域不足如实 shortfall，但不能推进。"""
    monkeypatch.setattr(proto, "evaluate_slot", fake_eval(**{
        proto.NO_ROUTE: {"net": 0.05, "diff": 0.0},
        "route_er035": {"net": 0.05, "diff": 0.3, "drift": 0.0}}))

    def fake(slot, bars, spec, costs, spread_model, symbol, *, probes=100, known_gaps=()):
        base = {"no_route": {"net": 0.05, "diff": 0.0},
                "route_er035": {"net": 0.05, "diff": 0.3}}.get(slot.slot_id, {})
        run_n = probes_run if slot.slot_id in (proto.NO_ROUTE, proto.ROUTING_FIRST) else 100
        return _fake_slot_result(slot, bars, probes_run=run_n, **base)
    monkeypatch.setattr(proto, "evaluate_slot", fake)
    root = make_store(tmp_path / f"store{probes_run}")
    ledger = ShadowTrialLedger(str(tmp_path / f"shadow{probes_run}.jsonl"), round_id=ROUND, max_trials=8)
    summary = runner.run_round1(data_root=root, ledger=ledger, sessions_path=SESSIONS,
                                log=lambda *_: None, git=GIT, **REH)
    d = summary["slots"]["route_er035"]["diagnostic"]["dev_standard"]
    assert d["passed"] is promotes
    if promotes:
        assert summary["decision"]["sealed_routing_spec"] == "route_er035"
    else:
        assert summary["decision"]["sealed_routing_spec"] is None
        assert summary["decision"]["stopped"]["reason"] == "g0_failed:route_er035"
