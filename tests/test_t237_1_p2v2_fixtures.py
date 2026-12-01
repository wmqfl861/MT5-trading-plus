"""T237-1：研究侧合成样例与可重放夹具的验收测试（规格 §11 测试清单）。

覆盖：生成器确定性、夹具结构、模型经 artifact.load_model 读回、SHA 稳定、
基准样例逐字节重放（重生成 == 仓库夹具）、用例 5(i)(ii)(iii)(iv) 输入、
用例 1 三变体与 Wald 手算数、用例 8 三个计数的参考重算。

边界（规格 §11"不要做的事"）：适配器行为断言（首次决定入/入/A0、别名
折叠的执行记账、双向冲突取 A0、待入场弃权判定等）归 T237-2/T237-4——
本文件只断言**夹具输入**的结构、确定性与既有 v1 代码的参考值。父提交
（main 55a9128）上本文件不存在、其导入的 tests.p2v2_synthetic 亦不存在
（ImportError/FileNotFound），在本分支上通过——红绿证据见
docs/reviews/probes/2026-12-01-t237-1-redgreen.txt。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from mt5quant.backtest.engine_a import _validate_bars
from mt5quant.prob.artifact import ModelIntegrityError, load_model
from mt5quant.prob.decision import ev_lower
from mt5quant.prob.decision_v2 import trade_key as authoritative_trade_key
from mt5quant.prob.tables import CellEstimate, ProbTable
from tests.p2v2_synthetic import (
    BASELINE_MODEL_VARIANT,
    CASE1_EXPECTED_EV,
    CASE1_SE,
    CASE1_VARIANTS,
    FAULT_BAR,
    FIXTURE_DIR_NAME,
    ILLEGAL_VIOLATION_BAR,
    MODEL_VARIANTS,
    N_BARS,
    POLICY,
    SYNTH_KIND,
    SYNTH_PURPOSE,
    WARMUP_END_BAR,
    LevelDecisionV1P2V2,
    alias_demo_quotes,
    build_timepoint_table,
    case1_expectations,
    collect_triggers,
    conflict_pair_quotes,
    d_star_interface,
    illegal_ohlc_sample,
    model_case1,
    ohlc_violations,
    pending_entry_variants,
    readiness_boundary,
    reference_counts,
    regenerate_all,
    same_direction_choice_pair,
    synth_bars_p2_baseline,
    synthetic_marker,
    trade_key_ref,
    v1_anchor_signals,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "tests" / FIXTURE_DIR_NAME
TRADE_KEY_FIELDS = frozenset({
    "symbol", "card_version", "timepoint_utc", "side", "entry_kind",
    "entry_rule_hash", "entry_policy_hash", "atr_ref_bar_time", "sl_rule",
    "tp_rule", "horizon_bars", "expiry_rule", "cancel_rule", "gap_rule",
    "reentry_rule",
})
EXPECTED_TRIGGERS = {
    (2050, "S1", "A3", 1), (2113, "S1", "A3", -1), (2162, "S1", "A3", -1),
    (2200, "S1", "A3", -1), (2296, "S1", "A3", -1),
    (2300, "S1", "A1", 1), (2300, "S1", "A3", -1), (2301, "S1", "A4", -1),
}


@pytest.fixture(scope="module")
def bars() -> pd.DataFrame:
    return synth_bars_p2_baseline()


@pytest.fixture(scope="module")
def payload() -> dict[str, bytes]:
    data = regenerate_all()
    again = regenerate_all()
    assert data == again, "两次重生成不一致——生成器不满足固定输入固定输出"
    return data


@pytest.fixture(scope="module")
def committed() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(FIXTURE_DIR.glob("*.json"))}


@pytest.fixture(scope="module")
def models() -> dict[str, dict]:
    return {v: model_case1(v) for v in MODEL_VARIANTS}


@pytest.fixture(scope="module")
def table(bars, models) -> dict:
    return build_timepoint_table(bars, models[BASELINE_MODEL_VARIANT])


# ------------------------------------------------ 用例 7：行情与合成标记

def test_baseline_bars_continuous_legal_and_marked(bars):
    assert len(bars) == N_BARS
    assert list(bars["time"]) == sorted(bars["time"])
    assert not bars["time"].duplicated().any()
    deltas = bars["time"].diff().dropna().unique()
    assert list(deltas) == [pd.Timedelta(hours=1)]      # 逐小时连续、无缺口
    assert ohlc_violations(bars) == []
    marker = synthetic_marker(bars, label="baseline")
    assert marker["kind"] == SYNTH_KIND and marker["purpose"] == SYNTH_PURPOSE
    payload = json.dumps(
        {"symbol": "XAUUSD", "timeframe": "H1", "label": "baseline",
         "rows": N_BARS,
         "range_start": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
         "range_end": pd.Timestamp(bars["time"].iloc[-1]).isoformat(),
         "columns": [str(c) for c in bars.columns],
         "prices": {c: [float(v) for v in bars[c]]
                    for c in ("open", "high", "low", "close")},
         "tick_volume": [int(v) for v in bars["tick_volume"]]},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert marker["payload_sha256"] == hashlib.sha256(
        payload.encode("utf-8")).hexdigest()


def test_bars_do_not_touch_real_data_sources(bars):
    """合成行情只含生成器构造的列；无任何真实行情文件读取路径。"""
    assert set(bars.columns) == {"time", "open", "high", "low", "close",
                                 "tick_volume", "spread", "real_volume"}
    assert (bars["close"].between(97.0, 103.0)).all()


# ------------------------------------------------ 用例 5(i)：就绪边界

def test_case5_1_readiness_boundary_pinned_on_bars(bars):
    r = readiness_boundary(bars)
    # 规格（第四份裁决/评审重点）：第 2,013 根首次可能有 ATR14 的 2,000 点
    # 排名；第 2,100 根已可能就绪；SMA200 第 200 根起可用。
    assert r["first_atr_rank_bar_1based"] == 2013
    assert r["first_atr_rank_bar_0based"] == 2012
    assert r["ready_bar_1based"] == WARMUP_END_BAR == 2100
    assert r["first_sma_bar_1based"] == 200
    assert r["rank_ready_at_warmup_end"] and r["sma_ready_at_warmup_end"]


# ------------------------------------------------ 用例 7：触发表与时点表

def test_baseline_triggers_match_engine_output_and_committed(bars, payload):
    triggers = collect_triggers(bars)
    got = {(int(r["bar"]), r["situation"], r["action"], int(r["side"]))
           for r in triggers.to_dict("records")}
    assert got == EXPECTED_TRIGGERS
    committed_rows = json.loads(
        payload["baseline_triggers.json"].decode("utf-8"))["rows"]
    assert {(int(r["bar"]), r["situation"], r["action"], int(r["side"]))
            for r in committed_rows} == EXPECTED_TRIGGERS


def test_point_table_replay_is_byte_identical(payload, committed):
    assert payload == committed, "重生成的夹具与仓库内夹具不是逐字节相同"


def test_point_table_structure_and_placeholder_final_decision(table):
    bars_set = [tp["timepoint"]["bar"] for tp in table["timepoints"]]
    assert bars_set == [2050, 2113, 2162, 2200, 2296, 2300, 2301]
    rows = [c for tp in table["timepoints"] for c in tp["candidates"]]
    assert len(rows) == 8
    for tp in table["timepoints"]:
        final = tp["final_decision"]
        # 每个合格时点恰一行最终决定；决定列按 §11 留待适配器（T237-4 填）
        assert final["decision"] == "待适配器（T237-4 填）"
        assert final["reason_code"] is None
        assert final["selected_trade_key_ref"] is None
        assert final["in_denominator"] is None
        assert tp["in_denominator_reference"] == (not tp["warmup"])
    for row in rows:
        assert set(row["trade_key_fields"]) == TRADE_KEY_FIELDS   # §3.2 15 字段
        assert row["trade_key_ref"].startswith("tk:")   # 参考串（权威=元组）
        assert row["entry_kind"] == "market_next_open"
        if row["timepoint"]["bar"] == 2050:
            assert row["features"] == {"trend_sma200": "below",
                                       "atr_pct_2000": "high"}
        else:
            assert row["features"] == {"trend_sma200": "above",
                                       "atr_pct_2000": "high"}
    by_bar = {tp["timepoint"]["bar"]: tp for tp in table["timepoints"]}
    warm = by_bar[2050]
    assert warm["warmup"] and warm["in_denominator_reference"] is False
    warm_row = warm["candidates"][0]
    assert warm_row["features"] == {"trend_sma200": "below",
                                    "atr_pct_2000": "high"}
    assert warm_row["layer"] == "parent"          # 误回退时决策必变的弱父级
    assert warm_row["passes_gate"] is False


def test_point_table_candidate_levels_and_annotations(table):
    by_bar = {tp["timepoint"]["bar"]: tp for tp in table["timepoints"]}
    # 白名单外候选只旁注（catalog_excluded），带候选级原因 no_model_row
    a1 = by_bar[2300]["candidates"][0]
    assert a1["action"] == "A1" and a1["side"] == 1
    assert a1["catalog_excluded"] is True
    assert a1["candidate_reason"] == "no_model_row"
    assert a1["quote"] is None and a1["passes_gate"] is None
    a4 = by_bar[2301]["candidates"][0]
    assert a4["action"] == "A4" and a4["catalog_excluded"] is True
    # 其余 S1:A3 候选：格层解析、甲格过门
    for bar in (2113, 2162, 2200, 2296):
        row = by_bar[bar]["candidates"][0]
        assert row["layer"] == "cell"
        assert row["passes_gate"] is True
        assert row["c_j"] == 0.05 and row["threshold"] == 0.10


def test_baseline_reference_counts_case8(table):
    """用例 8（基准样例侧）：同卡同括号立即入场样例的同向择优计数为零。"""
    counts = reference_counts(table)
    assert counts["timepoints_total"] == 7
    assert counts["candidates_total"] == 8
    assert counts["warmup_timepoints"] == 1
    assert counts["same_direction_two_open_keys"] == 0   # 结构性为零（§3.3）
    assert counts["priced_distinct_actions_ge2"] == 0
    assert counts["opposite_conflict"] == 0


def test_s5_situations_s1_s2_trigger_set_adds_exactly_one_row(bars):
    """S5 钉测：situations=("S1","S2") 的触发表恰比 S1-only 多一行
    (bar 2200, S2, A3, −1)——前市高点别名触点；无其他计划外触发。"""
    rows_s12 = collect_triggers(bars, situations=("S1", "S2"))
    got = {(int(r["bar"]), r["situation"], r["action"], int(r["side"]))
           for r in rows_s12.to_dict("records")}
    assert got == EXPECTED_TRIGGERS | {(2200, "S2", "A3", -1)}
    assert len(rows_s12) == len(EXPECTED_TRIGGERS) + 1 == 9


def _iter_key_field_rows(obj):
    """递归收集含 trade_key_fields 的候选行 dict。"""
    if isinstance(obj, dict):
        if "trade_key_fields" in obj:
            yield obj
        for value in obj.values():
            yield from _iter_key_field_rows(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _iter_key_field_rows(value)


def test_s1_all_fixture_key_fields_construct_with_authoritative_trade_key(
        payload):
    """S1 整改钉测：全部夹具的 trade_key_fields 喂给权威
    `decision_v2.trade_key()` 都能构造成功（时间串是带 `Z` 的 RFC 3339、
    entry_kind 在权威词表内）；参考串与权威元组对齐（重算一致）；
    同键别名 → 同一 TradeKey 元组。参考串只是参考——权威键以元组为准。"""
    rows = []
    for name in sorted(payload):
        if not name.endswith(".json") or name == "manifest.json":
            continue
        rows.extend(_iter_key_field_rows(json.loads(
            payload[name].decode("utf-8"))))
    assert len(rows) >= 15          # 时点表 8 行 + 占位/别名/冲突/择优 12 行
    groups: dict[tuple, list[str]] = {}
    for row in rows:
        fields = row["trade_key_fields"]
        key = authoritative_trade_key(**fields)   # 构造成功即对接（fail-closed）
        assert key.timepoint_utc.endswith("Z")
        assert key.atr_ref_bar_time.endswith("Z")
        assert key.entry_kind in ("market_next_open", "pending")
        assert row["trade_key_ref"] == trade_key_ref(fields)   # 参考串可复算
        groups.setdefault(key, []).append(row["candidate_id"])
    alias_groups = [ids for ids in groups.values() if len(ids) >= 2]
    assert any("S1:A3" in " ".join(ids) and "S2:A3" in " ".join(ids)
               for ids in alias_groups)                  # 别名对同键（同元组）


# ------------------------------------------------ 用例 1：三份模型变体

def test_case1_models_variant_structure_and_shas(models, payload, committed):
    shas = {}
    for v in MODEL_VARIANTS:
        raw = payload[f"model_{sha_of(models[v])}.json"]
        assert raw == committed[f"model_{sha_of(models[v])}.json"]
        # 文件字节 = artifact 规范字节；文件名 = SHA-256
        digest = hashlib.sha256(raw).hexdigest()
        shas[v] = digest
        assert committed[f"model_{digest}.json"] == raw
        back = load_model(FIXTURE_DIR / f"model_{digest}.json",
                          expected_sha256=digest)
        assert back == models[v]
    assert len(set(shas.values())) == 3            # 每份有自己的 SHA（裁决⑦）
    manifest = json.loads(committed["manifest.json"].decode("utf-8"))
    for v in MODEL_VARIANTS:
        assert manifest["models"][v]["sha256"] == shas[v]


def test_case1_variants_differ_only_in_one_cell(models):
    jia, yi, bing = (models[v] for v in ("jia", "yi", "bing"))
    for other in (yi, bing):
        top = {k: v for k, v in jia.items() if k != "prob_table"}
        assert top == {k: v for k, v in other.items() if k != "prob_table"}
    cell_keys = ("n", "p_time", "r_win", "r_loss", "r_time", "se_win",
                 "se_loss", "situation", "action", "features")
    for other in (yi, bing):
        c1, c2 = jia["prob_table"]["cells"][0], other["prob_table"]["cells"][0]
        assert {k: c1[k] for k in cell_keys} == {k: c2[k] for k in cell_keys}
        assert set(c1) == set(c2)
        assert {k: v for k, v in c1.items() if k not in ("p_win", "p_loss")} \
            == {k: v for k, v in c2.items() if k not in ("p_win", "p_loss")}
    assert jia["prob_table"]["cells"][0]["p_win"] == 0.41
    assert yi["prob_table"]["cells"][0]["p_win"] == 0.44
    assert bing["prob_table"]["cells"][0]["p_win"] == 0.37


def test_case1_models_are_v1_loadable_by_real_entry(models):
    """手写模型经现有 LevelDecisionV1.with_model 装载（T78 v1 真入口的
    策略侧同构）；装载期禁止 fit 由本文件的守卫桩保证。"""
    for v in MODEL_VARIANTS:
        strategy = LevelDecisionV1P2V2().with_model(models[v])
        assert strategy._table is not None


def test_case1_wald_values_match_spec(models):
    """规格手算：ev_lower = .1705/.2605/.0505R（z=1、c=.05R、门 .10R）。

    决策断言（首次决定入/入/A0）归 T237-2/T237-4；这里用现有 v1 公式核对
    夹具输入与期望一致。"""
    expectations = case1_expectations()
    assert expectations["trigger_bar"] == 2113
    assert expectations["c_j"] == 0.05 and expectations["threshold"] == 0.10
    for v in MODEL_VARIANTS:
        cell = models[v]["prob_table"]["cells"][0]
        assert cell["se_win"] == CASE1_SE["win"]
        assert cell["se_loss"] == CASE1_SE["loss"]
        est = CellEstimate(**{k: cell[k] for k in
                              ("n", "p_win", "p_loss", "p_time", "r_win",
                               "r_loss", "r_time", "se_win", "se_loss")})
        ev = ev_lower(est, z=POLICY["z"])
        assert ev == pytest.approx(CASE1_EXPECTED_EV[v], abs=1e-12)
        assert round(ev, 4) == CASE1_EXPECTED_EV[v]
        got = expectations["variants"][v]
        assert got["wald_ev_lower_expected"] == CASE1_EXPECTED_EV[v]
        assert got["gate_pass_reference"] == (CASE1_EXPECTED_EV[v] >= 0.10)
    assert (CASE1_EXPECTED_EV["jia"] >= 0.10
            and CASE1_EXPECTED_EV["yi"] >= 0.10
            and CASE1_EXPECTED_EV["bing"] < 0.10)   # 入、入、A0 的输入基础


def test_case1_lookup_resolves_cell_not_fallback(models):
    """触发时点的特征是 (above, high)——查表必须命中变体格；弱父级/基准
    只作回退（其下界远低于门，误回退时决策必变——与 T78 cells 用例同法）。"""
    feats = {"trend_sma200": "above", "atr_pct_2000": "high"}
    for v in MODEL_VARIANTS:
        table = ProbTable.from_dict(models[v]["prob_table"])
        est = table.lookup("S1", "A3", feats)
        assert est.p_win == CASE1_VARIANTS[v]["p_win"]
        assert est.n == 412 >= models[v]["prob_table"]["min_cell"]
        parent = models[v]["prob_table"]["parents"][0]
        assert parent["p_win"] == 0.10 and parent["p_loss"] == 0.80


def test_case1_v1_anchor_signals_replay(bars, models, payload, monkeypatch):
    """V1 旧卡信号锚：现有 generate_signals 的产出与仓库夹具逐字节相同；
    用例 9（旧卡逐位不变）的分支内参照。"""

    def forbidden(*a, **kw):
        raise AssertionError("T237-1 夹具不得调用 fit（铁律 21；规格用例 6）")

    monkeypatch.setattr(LevelDecisionV1P2V2, "fit", forbidden)
    for v in MODEL_VARIANTS:
        committed = json.loads(
            payload[f"baseline_signals_{v}.json"].decode("utf-8"))
        assert committed["signals"] == v1_anchor_signals(bars, models[v])
        assert committed["variant"] == v and committed["bars_n"] == N_BARS
    jia = json.loads(payload["baseline_signals_jia.json"].decode("utf-8"))
    yi = json.loads(payload["baseline_signals_yi.json"].decode("utf-8"))
    bing = json.loads(payload["baseline_signals_bing.json"].decode("utf-8"))
    assert jia["signals"] == yi["signals"]              # 甲/乙同路径
    assert bing["signals"] == [0] * N_BARS              # 丙全程空仓（V1 参照）
    assert jia["signals"][2113] == -1                   # 首个入场：bar 2113 空
    for bar in range(2113, 2137):
        assert jia["signals"][bar] == -1                # 持有 K=24 根
    assert jia["signals"][2137] == 0                    # 第 i+K 根强制归零
    assert jia["signals"][2162] == -1 and jia["signals"][2200] == -1 \
        and jia["signals"][2296] == -1


# ------------------------------------------------ 用例 5(ii)(iii)(iv)

def test_case5_2_feature_fault_scenario_is_qualifying(bars):
    scenarios = json.loads((FIXTURE_DIR / "scenarios.json").read_text("utf-8"))
    fault = scenarios["case5_2_feature_fault"]
    assert fault["fault_bar"] == FAULT_BAR == 2113
    assert fault["post_warmup"] is True and FAULT_BAR >= WARMUP_END_BAR
    triggers = collect_triggers(bars)
    assert (triggers["bar"] == FAULT_BAR).any()         # 合格时点（有触发）
    assert fault["expect"].startswith("A0_feature_unavailable")


def test_case5_3_illegal_ohlc_rejected_at_existing_validation():
    sample = illegal_ohlc_sample()
    bars, bad = sample["bars"], sample["violation_bar"]
    assert bad == ILLEGAL_VIOLATION_BAR
    assert ohlc_violations(bars) == [bad]               # 恰一根非法
    assert bars.loc[bad, "high"] < bars.loc[bad, "low"]
    with pytest.raises(ValueError):                     # 现有输入校验处拒绝
        _validate_bars(bars)
    _validate_bars(synth_bars_p2_baseline())            # 合法基线照常通过


def test_case5_4_warmup_sample_bounds_and_triggers(bars):
    scenarios = json.loads((FIXTURE_DIR / "scenarios.json").read_text("utf-8"))
    warm = scenarios["case5_4_warmup"]
    assert warm["warmup_end_bar"] == WARMUP_END_BAR
    assert warm["sample_rows"] == 2600                  # 2,100 + 500
    assert warm["trigger_bars_in_warmup"] == [2050]
    assert warm["trigger_bars_after"] == [2113, 2162, 2200, 2296, 2300, 2301]
    assert warm["expect"].startswith("A0_warmup")


# ------------------------------------------------ 用例 2：别名变体

def test_case2_i_alias_pair_same_key_with_representative(bars, models):
    demo = alias_demo_quotes(bars, models["jia"])
    rows = demo["i_baseline_alias"]
    assert len(rows) == 2
    s1, s2 = rows
    assert s1["trade_key_ref"] == s2["trade_key_ref"]   # 同键（别名）
    assert s1["side"] == s2["side"] == -1               # 同向
    assert s1["action"] == s2["action"] == "A3"         # 同括号同入场（A3）
    assert s1["lower_net"] < s2["lower_net"]            # 代表 = lower_net 最低
    assert s2["alias_of"] == s1["candidate_id"] and s1["alias_of"] is None
    assert s1["passes_gate"] and s2["passes_gate"]      # 键开放可执行
    assert s1["c_j"] == s2["c_j"] == 0.05               # 同卡同括号：同成本


def test_case2_ii_different_cost_closes_whole_key(bars, models):
    demo = alias_demo_quotes(bars, models["jia"])
    s1, s2 = demo["ii_different_cost_key_closed"]
    assert s1["trade_key_ref"] == s2["trade_key_ref"]
    assert s1["c_j"] == 0.05 and s2["c_j"] == 0.14      # 异成本别名
    # 逐别名核门（§3.3）：任一别名 lower_net_j − 2c_j < 0 → 整键关闭
    assert s1["lower_net"] - 2 * s1["c_j"] >= 0
    assert s2["lower_net"] - 2 * s2["c_j"] < 0
    assert s2["passes_gate"] is False


def test_case2_iii_missing_quote_with_selectable_different_key(bars, models):
    demo = alias_demo_quotes(bars, models["jia"])
    s1, s2, a1 = demo["iii_missing_quote_different_key_selectable"]
    assert s1["trade_key_ref"] == s2["trade_key_ref"]   # 同键别名
    assert s2["candidate_reason"] == "no_model_row"     # 一个别名缺概率行
    assert s2["quote"] is None and s2["passes_gate"] is None
    assert a1["trade_key_ref"] != s1["trade_key_ref"]   # 旁边合法的**不同键**
    assert a1["passes_gate"] is True                    # 仍可被选中
    assert a1["trade_key_fields"]["entry_rule_hash"] != \
        s1["trade_key_fields"]["entry_rule_hash"]       # 入场规则不同→键不同


# ------------------------------------------------ 用例 3：反向冲突

def test_case3_conflict_pair_opposite_sides_both_pass(bars, models):
    rows = conflict_pair_quotes(bars, models["jia"])
    assert len(rows) == 2
    a1, a3 = rows
    assert {a1["side"], a3["side"]} == {1, -1}
    assert a1["trade_key_ref"] != a3["trade_key_ref"]   # 两个不同键
    assert a1["passes_gate"] is True and a3["passes_gate"] is True
    assert a1["action"] == "A1" and a3["action"] == "A3"
    assert a1["timepoint"]["bar"] == a3["timepoint"]["bar"] == 2300


# ------------------------------------------------ 用例 4：待入场占位

def test_case4_pending_variants_uncond_vs_marginals():
    variants = pending_entry_variants()
    a = variants["a_uncond_pass"]
    b = variants["b_marginals_positive"]
    c = variants["c_marginals_negative"]
    # (a) 无条件下净 EV 下界（同一机会分母的 c）→ 可过门
    assert a["quote"] == {"quote_kind": "lower_net_uncond", "lower_net": 0.12}
    assert a["lower_net"] - 2 * a["c_j"] >= 0 and a["passes_gate"] is True
    assert a["entry_kind"] != "market_next_open"
    # 键不含成交根 e′：15 字段里没有成交根字段
    assert "fill_bar" not in a["trade_key_fields"]
    # (b)/(c) 只有 p_fill_lower 与 lower_cond 两个边际——夹具不给
    # lower_net_uncond，适配器不得相乘（裁决③；(b) 乘积 .18 虽过门也弃权）
    for row in (b, c):
        assert row["quote"] is None
        assert row["candidate_reason"] == "pending_unpriced"
        marg = row["marginals"]
        assert marg["p_fill_lower"] * marg["lower_cond"] is not None
        assert row["lower_net"] is None and row["passes_gate"] is None
    assert b["marginals"]["p_fill_lower"] * b["marginals"]["lower_cond"] \
        >= b["threshold"]          # 乘积过门的诱饵夹具（0.6×0.30=0.18 ≥ 0.10）
    assert c["marginals"]["lower_cond"] < 0     # 条件收益为负也弃权


# ------------------------------------------------ 用例 8：同向择优占位对

def test_case8_same_direction_choice_pair_nonzero(bars, models, table):
    pair = same_direction_choice_pair()["pair"]
    x, y = pair
    assert x["side"] == y["side"] == -1                 # 同向
    assert x["trade_key_ref"] != y["trade_key_ref"]     # 不同入场规则→不同键
    assert x["passes_gate"] and y["passes_gate"]        # 双双过门
    assert same_direction_choice_pair()["expected_best_of_count"] == 1
    # 基准样例（立即入场、同卡同括号）的择优计数结构性为零
    assert reference_counts(table)["same_direction_two_open_keys"] == 0


# ------------------------------------------------ D* 接口夹具（裁决⑦）

def test_d_star_interface_only_three_sizes():
    interface = d_star_interface()
    assert interface["disclaimer"].startswith("interface fixtures only")
    cells = interface["cells"]
    assert [cells[k]["planned_days"] for k in ("small", "medium", "large")] \
        == [200, 400, 800]
    for k in ("small", "medium", "large"):
        base = {f: v for f, v in cells[k].items()
                if f not in ("planned_days", "d_star")}
        ref = {f: v for f, v in cells["small"].items()
               if f not in ("planned_days", "d_star")}
        assert base == ref                              # 三档只差 D* 字段
        assert cells[k]["selected_layer"] == "cell"
        assert cells[k]["cost_ref"]["unit"] == "R"


# ------------------------------------------------ manifest 与卫生

def test_manifest_is_self_consistent(payload, committed, bars, models):
    manifest = json.loads(committed["manifest.json"].decode("utf-8"))
    assert manifest["kind"] == SYNTH_KIND
    assert manifest["purpose"] == SYNTH_PURPOSE
    # created_utc 不进被哈希内容，也不进夹具（逐字节重放不含生成时刻）
    assert "created_utc" not in manifest
    for name, sha in manifest["files"].items():
        assert hashlib.sha256(committed[name]).hexdigest() == sha
    marker = manifest["bars"]["marker"]
    assert marker["kind"] == SYNTH_KIND and marker["purpose"] == SYNTH_PURPOSE
    assert marker["payload_sha256"] == \
        synthetic_marker(bars, label="baseline")["payload_sha256"]
    assert manifest["models"]["jia"]["sha256"] == sha_of(models[BASELINE_MODEL_VARIANT])
    assert manifest["baseline_model_variant"] == "jia"
    # 装配指纹可复算（绑定卡/模型/数据标记/代码闭包）
    from tests.p2v2_synthetic import assembly_fingerprint
    fp = assembly_fingerprint(models["jia"], bars)
    assert manifest["assembly_fingerprint"]["sha256"] == fp["sha256"]
    assert manifest["assembly_fingerprint"]["run_id"] == fp["run_id"]
    assert manifest["card_toml"].startswith('id = "P900-v1"')


def test_fixture_files_have_no_sensitive_strings(committed):
    """轻量卫生镜像（test_repo_hygiene 的相关子集）：无本机绝对路径、无
    公网 IPv4、无账号形态数字串。探针字符串拆分拼接，保持本文件自身对
    hygiene 扫描干净（与 test_repo_hygiene 同一做法）。"""
    win_path = "C:" + "/Users/"          # 拆分拼接：不触发 hygiene 的 local_path
    win_path_b = "C:" + "\\Users" + "\\"
    for name, raw in committed.items():
        text = raw.decode("utf-8")
        assert win_path not in text and win_path_b not in text
        assert "Users/Administrator" not in text
        for token in text.split('"'):
            if token.count(".") == 3 and all(p.isdigit() for p in
                                             token.split(".")):
                pytest.fail(f"{name}: 疑似 IPv4 字面量 {token!r}")


def test_no_model_integrity_drift(payload, committed, tmp_path):
    """模型文件被改动一字节 → load_model fail-closed（SHA 绑定仍有效）。"""
    manifest = json.loads(committed["manifest.json"].decode("utf-8"))
    sha = manifest["models"]["jia"]["sha256"]
    raw = bytearray(committed[f"model_{sha}.json"])
    raw[0] = ord("{") if raw[0] != ord("{") else ord(" ")
    tampered = tmp_path / "tampered_model.json"
    tampered.write_bytes(bytes(raw))
    with pytest.raises(ModelIntegrityError):
        load_model(tampered, expected_sha256=sha)


def sha_of(model: dict) -> str:
    from mt5quant.prob.artifact import _canonical_bytes
    return hashlib.sha256(_canonical_bytes(model)).hexdigest()
