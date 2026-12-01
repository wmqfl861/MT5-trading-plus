"""T237-4：策略 v2（LevelDecisionV2）、研究侧装载重放与九个验收用例。

规格：docs/research/t237-p2-offline-engineering-spec-2026-12-01.md §4（验收
用例 1–9）、§6（装载两条签）；裁决 2026-12-01 第四份第三部分、第五份第三
部分（"给评审者"四条重点）、第六份第二部分（决策优先序、对齐字段、旁置
manifest、合成 ATR 夹具）。输入全部来自 T237-1 的合成生成器与仓库夹具
（tests/p2v2_synthetic.py、tests/fixtures_p2v2/）；权威决策适配器
mt5quant.prob.decision_v2（T237-2）；schema v2 mt5quant.prob.model_v2
（T237-3）。全部数据手写/合成：不读任何真实行情、不读
data_research/models/ 下的真实模型文件、不联网、不 import MetaTrader5
（tests/conftest.py 守卫在位）。

两条签的分界（裁决⑥，本文件的落点）：
- 用例 6(a)：T78 的 v1 真入口（load_live_strategy + --paper --dry-run
  --offline）**零改动**——只加一条集成用例证明 v1 路径未被 v2 的加入影响；
- 用例 6(b)–(g)：v2 只验到**研究侧**（model_v2 严格校验 + load_model_v2 →
  with_model_v2 新实例 + 同一输入重放逐字节一致）；在线 v2 装载、在线拒绝
  与失败无副作用的 D118 记录**延后 T237-5**，不在本文件断言。

小/中/大 D* 夹具（tests/fixtures_p2v2/interface_d_star.json）在本套件里
只作接口夹具核对——**不授予任何日数区间的产品资格**（裁决⑦）；合成夹具
与高 A0 记账同样不授予产品资格。
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import typing
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from mt5quant.prob.artifact import ModelIntegrityError, _canonical_bytes
from mt5quant.prob.decision_v2 import (
    REASON_VOCABULARY,
    ActionQuote,
    TimepointTable,
    TradeKey,
    aggregate_counts,
    decide_timepoint,
    trade_key as authoritative_trade_key,
)
from mt5quant.prob.model_v2 import (
    ModelSchemaError,
    Opportunity,
    build_model_v2,
    check_model_identity_v2,
    cost_pair,
    d40_row,
    d61_bound,
    load_model_v2,
    per_cell_entry,
    save_model_v2,
)
from mt5quant.strategies import RequiredData
from mt5quant.strategies.library.prob.level_decision_v2 import (
    FeatureSnapshot,
    LevelDecisionV2,
    ModelMissingErrorV2,
    default_feature_snapshot,
    run_to_jsonable,
    table_to_jsonable,
)
from mt5quant.strategies.library.prob.situations import Approach
from tests.p2v2_synthetic import (
    CARD_ID,
    COST_MODEL_VERSION,
    FEATURE_NAMES,
    MODEL_VARIANTS,
    N_BARS,
    POLICY,
    WARMUP_END_BAR,
    LevelDecisionV1P2V2,
    case1_expectations,
    illegal_ohlc_sample,
    model_case1,
    readiness_boundary,
    regenerate_all,
    same_direction_choice_pair,
    signal_segments,
    synth_bars_p2_baseline,
    synthetic_marker,
    trade_key_ref,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures_p2v2"
V1_TIE_ORDER = ("A1", "A2", "A3", "A4")
V2_STRATEGY_REF = "tests.test_t237_4_acceptance:LevelDecisionV2P2V2"
V2_STRATEGY_SHA = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
COST_SOURCE_V2 = "synthetic-cost-v1 handwritten (T237-4 fixtures)"
PLACEHOLDER_TIE_ORDER = ("PA1", "PA2", "PA3", "PB1", "PB2")

# 夹具候选行的 candidate_reason 短名 → 权威词表码
_REASON_MAP = {
    "no_model_row": "A0_no_model_row",
    "no_cost": "A0_no_cost",
    "pending_unpriced": "A0_pending_unpriced",
}


class LevelDecisionV2P2V2(LevelDecisionV2):
    """基准样例（合成卡 P900-v1）的 V2 决策侧子类——只供本测试文件。

    常量与 T237-1 夹具的卡常量逐一对应（含 trade_key 的卡级规则字段，与
    tests.p2v2_synthetic.trade_key_fields 生成的键逐字段一致）；白名单 =
    卡的 ("S1:A3",)。它不是新产品卡，不授予任何研究或产品资格。
    """

    SL_ATR = 1.0
    TP_ATR = 2.0
    HORIZON_BARS = 24
    SITUATIONS = ("S1",)
    LEVEL_GRID = {"XAUUSD": 2.0}
    APPROACH = Approach(lookback_bars=12, min_distance_atr=1.0, touch_atr=0.25)
    BREAKOUT_ATR = 0.25
    RETEST_WINDOW_BARS = 4
    FEATURES = ("trend_sma200", "atr_pct_2000")
    PRIOR_STRENGTH = 100
    MIN_CELL = 100
    LB_Z = 1.0
    FEATURE_WARMUP_BARS = WARMUP_END_BAR
    SYMBOLS = ("XAUUSD",)
    TIMEFRAME = "H1"
    CARD_VERSION = CARD_ID
    COST_MODEL_VERSION = COST_MODEL_VERSION
    CATALOG_VERSION = "actions-v1"
    TRADE_KEY_RULES = "tk-v1"
    ENTRY_KIND = "market_next_open"
    ENTRY_RULE_HASH_BY_ACTION = {
        "A1": "mkt-next-open-A1-v1",
        "A2": "mkt-next-open-A2-v1",
        "A3": "mkt-next-open-A3-v1",
        "A4": "mkt-next-open-A4-v1",
    }
    ENTRY_POLICY_HASH = "synthetic-policy-v1"
    SL_RULE = "sl=1.0*ATR(signal-bar)"
    TP_RULE = "tp=2.0*ATR(signal-bar)"
    EXPIRY_RULE = "flat-after-24-bars"
    CANCEL_RULE = "none-immediate"
    GAP_RULE = "next-open-fill"
    REENTRY_RULE = "after_signal_change"
    ALLOWED_HYPOTHESES = ("S1:A3",)
    required_data = RequiredData(symbols=("XAUUSD",), timeframe="H1",
                                 lookback_bars=2100)


# ---------------------------------------------------------------- 夹具与助手


def _canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _z(ts: pd.Timestamp) -> str:
    """naive UTC 时间戳 → RFC 3339 Z 形（键规范形，库内约定 naive 贴 UTC）。"""
    return ts.isoformat() + "Z"


def bar_time(bars: pd.DataFrame, bar: int) -> pd.Timestamp:
    return pd.Timestamp(bars["time"].iloc[bar])


@pytest.fixture(scope="module")
def bars() -> pd.DataFrame:
    return synth_bars_p2_baseline()


@pytest.fixture(scope="module")
def v1_models() -> dict:
    return {v: model_case1(v) for v in MODEL_VARIANTS}


@pytest.fixture(scope="module")
def v2_models(v1_models) -> dict:
    """三份 schema v2 冻结模型（甲/乙/丙）——prob_table 原样携带 T237-1
    夹具的 v1 表，五块按 model_v2 构造（构造即全量校验）。"""
    return {v: build_v2_model(v1_models[v]) for v in MODEL_VARIANTS}


def build_v2_model(v1_model: dict, *, strategy_ref: str = V2_STRATEGY_REF,
                   warmup_bars: int = WARMUP_END_BAR,
                   card: str = CARD_ID) -> dict:
    """T237-1 手写 v1 模型 → schema v2 模型（catalog/features/estimator/cost
    五块手写；prob_table 原样；wald 的 d61 显式全空）。"""
    pt = v1_model["prob_table"]
    cell = pt["cells"][0]
    est = {k: float(cell[k]) for k in ("p_win", "p_loss", "p_time", "se_win",
                                       "se_loss", "r_win", "r_loss", "r_time")}
    c = float(v1_model["cost_r_by_situation_action"]["S1|A3"])
    n = int(cell["n"])
    d40 = d40_row(version="wald-v1", selected_layer="cell", n_rows=n,
                  cost_unit="R", cost_source=COST_SOURCE_V2, **est)
    d61 = d61_bound(cost_unit="R", cost_source=COST_SOURCE_V2)
    symbol = v1_model["symbols"][0]
    payload_sha = synthetic_marker(synth_bars_p2_baseline(),
                                   label="baseline")["payload_sha256"]
    return build_model_v2(
        card=card, strategy_ref=strategy_ref, strategy_sha=V2_STRATEGY_SHA,
        symbols=list(v1_model["symbols"]), timeframe=v1_model["timeframe"],
        fit_window=dict(v1_model["fit_window"]),
        purge_bars=int(v1_model["purge_bars"]),
        data_sha256={symbol: payload_sha},
        cost_model_version=COST_MODEL_VERSION,
        bracket=dict(v1_model["bracket"]),
        catalog={"version": "actions-v1", "tie_order": list(V1_TIE_ORDER),
                 "trade_key_rules": "tk-v1", "allowed": ["S1:A3"]},
        features={"names": list(FEATURE_NAMES), "warmup_bars": warmup_bars,
                  "unavailable": "A0"},
        estimator={"name": "wald-v1", "lb_z": 1.0, "unit": "row",
                   "support": None,
                   "per_cell": [per_cell_entry(
                       situation="S1", action="A3",
                       features=dict(cell["features"]), d40=d40, d61=d61)]},
        cost={"unit": "R", "weighting": "row",
              "per_pair": {"S1|A3": cost_pair(c=c, n=n,
                                              source=COST_SOURCE_V2)}},
        support=None,
        prob_table=pt,
    )


def quote_from_row(row: dict) -> ActionQuote:
    """T237-1 夹具候选行 dict → 权威 ActionQuote（键经 decision_v2.trade_key
    全量校验构造）。只做形态映射，不做任何决策。"""
    reason = row.get("candidate_reason")
    reason = _REASON_MAP.get(reason, reason) if reason else None
    marginals = row.get("marginals")
    pending = None
    if marginals is not None:
        pending = (float(marginals["p_fill_lower"]),
                   float(marginals["lower_cond"]))
    kwargs = dict(
        situation=row["situation"], action=row["action"],
        side=int(row["side"]),
        trade_key=authoritative_trade_key(**row["trade_key_fields"]),
        candidate_reason=reason,
        catalog_excluded=bool(row.get("catalog_excluded")),
        pending_marginals=pending,
        ny_hour=int(row["timepoint"]["ny_hour"]),
    )
    if reason is None:
        kwargs.update(lower_net=float(row["lower_net"]),
                      c_j=float(row["c_j"]),
                      cost_source=COST_SOURCE_V2, cost_unit="R")
    elif row.get("c_j") is not None:
        kwargs.update(c_j=float(row["c_j"]),
                      cost_source=COST_SOURCE_V2, cost_unit="R")
    quote = row.get("quote") or {}
    if "p_win" in quote:
        kwargs.update(
            p_win=float(quote["p_win"]), p_loss=float(quote["p_loss"]),
            p_time=float(quote["p_time"]), se_win=float(quote["se_win"]),
            se_loss=float(quote["se_loss"]), r_win=float(quote["r_win"]),
            r_loss=float(quote["r_loss"]), r_time=float(quote["r_time"]),
            n_obs=int(quote["n"]),
            prob_version="1.0.0", estimator_version="wald-v1",
            layer=(row.get("layer") if row.get("layer") in
                   ("cell", "parent", "action", "none") else None),
        )
    return ActionQuote(**kwargs)


def decide(rows, *, tie_order=V1_TIE_ORDER, **kw) -> TimepointTable:
    """夹具候选行 → 权威 decide_timepoint（唯一适配器入口，不另写决策）。"""
    return decide_timepoint([quote_from_row(r) for r in rows],
                            tie_order=tie_order, **kw)


def load_placeholder(name: str) -> dict:
    data = json.loads((FIXTURE_DIR / "placeholder_quotes.json")
                      .read_text(encoding="utf-8"))
    return data[name]


def run_bytes(run) -> bytes:
    """一次 v2 运行的规范化字节（时点表 + 信号 + 机会 + 分类计数）。"""
    return _canonical_json(run_to_jsonable(run))


def replay(model: dict, bars: pd.DataFrame, *, decision_start=None,
           faults=frozenset()):
    """模型 → with_model_v2 新实例 → 同一输入重放（研究侧装载重放）。"""
    strategy = LevelDecisionV2P2V2().with_model_v2(model)
    provider = None
    if faults:
        base = default_feature_snapshot(
            bars, warmup_bars=int(model["features"]["warmup_bars"]))
        provider = (lambda b, *, atr=None:
                    replace(base, fault_bars=frozenset(faults)))
    return strategy.generate_signals_v2(
        bars, {}, decision_start=decision_start, feature_provider=provider)


def table_at_bar(run, bars: pd.DataFrame, bar: int) -> TimepointTable:
    """按 bar 下标取该次运行的时点表（键的 timepoint_utc = 信号根开盘 Z 串）。"""
    want = _z(bar_time(bars, bar))
    for t in run.tables:
        if t.rows and t.rows[0].quote.trade_key.timepoint_utc == want:
            return t
    raise AssertionError(f"时点表里没有 bar {bar}")


def row_map(table: TimepointTable) -> dict:
    """"sit:act" → 行摘要，供与 T237-1 夹具逐行对照。"""
    out = {}
    for r in table.rows:
        out[f"{r.quote.situation}:{r.quote.action}"] = {
            "side": r.side,
            "catalog_excluded": r.catalog_excluded,
            "candidate_reason": r.candidate_reason,
            "lower_net": r.quote.lower_net,
            "trade_key_ref": trade_key_ref(dict(r.trade_key._asdict())),
        }
    return out


# ---------------------------------------------------------------- 用例 1


class TestCase1ProbabilityChangeChangesChoice:
    """概率变化导致策略选择变化（评审重点：手算三数 + 首次决定入/入/A0
    + 按各自持仓路径重放）。"""

    def test_wald_hand_numbers_exact(self, v2_models, bars):
        exp = case1_expectations()
        for variant in MODEL_VARIANTS:
            want = exp["variants"][variant]["wald_ev_lower_expected"]
            ref = exp["variants"][variant]["ev_lower_v1_reference"]
            strategy = LevelDecisionV2P2V2().with_model_v2(v2_models[variant])
            run = strategy.generate_signals_v2(
                bars, {}, decision_start=bar_time(bars, 2099))
            t2113 = run.tables[0]
            assert t2113.rows[0].quote.action == "A3"
            ev = t2113.rows[0].quote.lower_net
            assert ev == pytest.approx(want, abs=1e-12), \
                f"{variant} 的 Wald 手算数应为 {want}R"
            assert ev == ref, "v2 的下界须与现有 ev_lower 参考值逐位相同"

    def test_first_decision_enter_enter_a0_from_flat(self, v2_models, bars):
        """同一初始空仓状态（decision_start=预热末端）：首次决定 入、入、A0。"""
        start = bar_time(bars, 2099)
        firsts = {}
        for variant in MODEL_VARIANTS:
            run = replay(v2_models[variant], bars, decision_start=start)
            assert run.tables, f"{variant} 没有任何时点表"
            firsts[variant] = (run.tables[0].final_decision,
                               run.tables[0].final_reason)
        assert firsts == {
            "jia": ("enter_A3", "enter_A3"),
            "yi": ("enter_A3", "enter_A3"),
            "bing": ("A0", "A0_ev_below"),
        }

    def test_replay_follows_each_holding_path(self, v2_models, bars):
        """随后按各自持仓路径重放：一次入场改变后续信号与持仓（旧断言
        "差异只在该格触发的根"已按第四份裁决撤销）。"""
        jia = replay(v2_models["jia"], bars)
        yi = replay(v2_models["yi"], bars)
        bing = replay(v2_models["bing"], bars)
        seg_jia = signal_segments([int(v) for v in jia.signals.tolist()])
        seg_yi = signal_segments([int(v) for v in yi.signals.tolist()])
        assert [(s["start_bar"], s["end_bar"], s["value"]) for s in seg_jia] == [
            (2113, 2136, -1), (2162, 2185, -1), (2200, 2223, -1),
            (2296, 2319, -1)]
        assert seg_jia == seg_yi, "甲/乙同路径（都入场四次）"
        assert set(int(v) for v in bing.signals.tolist()) == {0}, \
            "丙全程空仓（.0505R < .10R 门）"
        assert table_at_bar(bing, bars, 2162).final_reason == "A0_ev_below"
        assert table_at_bar(jia, bars, 2162).final_reason == "enter_A3", \
            "甲已在 2113 入场 → 2162 再次入场（一次入场改变后续信号）"


# ---------------------------------------------------------------- 用例 2


class TestCase2AliasesAndCosts:
    """同向别名只执行一次；异成本别名不能误开；缺价候选旁合法异键仍可选。"""

    def test_same_key_aliases_all_rows_one_execution(self):
        rows = load_placeholder("case2_alias")["i_baseline_alias"]
        t = decide(rows)
        assert len(t.rows) == 2, "同键别名全部留行"
        assert len({r.trade_key for r in t.rows}) == 1, "同一 trade_key"
        assert t.final_decision == "enter_A3"
        assert t.final_reason == "enter_A3"
        assert t.n_open_keys == 1
        rep = next(r for r in t.rows if r.is_alias_representative)
        alias = next(r for r in t.rows if r.alias_of is not None)
        assert t.rows[alias.alias_of].is_alias_representative
        assert rep.quote.situation == "S1", \
            "代表 = lower_net 最低者（S1:A3 0.1705 < S2:A3 0.2625）"
        assert t.selected_trade_key == rep.trade_key

    def test_same_key_aliases_execute_once_in_strategy_run(self, v2_models,
                                                           bars):
        """策略侧执行一次：jia 每个入场时点恰一段信号（键级折叠）。"""
        run = replay(v2_models["jia"], bars)
        enters = [t for t in run.tables if t.final_decision == "enter_A3"]
        assert len(enters) == 4
        assert len(signal_segments([int(v) for v in run.signals.tolist()])) == 4

    def test_different_cost_closes_whole_key(self):
        """异成本别名不能误开：任一别名 lower_net_j − 2c_j < 0 → 整键关闭。"""
        rows = load_placeholder("case2_alias")["ii_different_cost_key_closed"]
        margins = [r["lower_net"] - POLICY["threshold_mult"] * r["c_j"]
                   for r in rows]
        assert margins[0] >= 0.0 and margins[1] < 0.0, "夹具须一个过一个不过"
        t = decide(rows)
        assert t.final_reason == "A0_ev_below"
        assert t.n_open_keys == 0
        assert t.selected_trade_key is None
        assert all(r.key_open is False for r in t.rows), "整键关闭"
        assert all(r.gate_pass is False for r in t.rows)

    def test_missing_quote_key_closed_legal_other_key_selectable(self):
        """缺价候选旁边的合法异键仍可被选中（评审重点）。"""
        rows = load_placeholder(
            "case2_alias")["iii_missing_quote_different_key_selectable"]
        assert len(rows) == 3
        t = decide(rows)
        assert t.final_decision == "enter_A1"
        assert len({r.trade_key for r in t.rows}) == 2, "A3 同键组 + A1 异键"
        closed = [r for r in t.rows if r.trade_key != t.selected_trade_key]
        assert all(r.key_open is False for r in closed), "缺价键关闭"
        assert any(r.candidate_reason == "A0_no_model_row" for r in closed)
        opened = [r for r in t.rows if r.trade_key == t.selected_trade_key]
        assert opened and opened[0].key_open is True


# ---------------------------------------------------------------- 用例 3


class TestCase3OppositeConflict:
    """反向同时过门取 A0（关闭键不参与）。"""

    def test_opposite_conflict_takes_a0(self):
        rows = load_placeholder("case3_conflict")
        assert len(rows) == 2
        assert {int(r["side"]) for r in rows} == {1, -1}
        t = decide(rows)
        assert t.final_decision == "A0"
        assert t.final_reason == "A0_opposite_conflict"
        assert t.opposite_conflict is True
        assert t.selected_trade_key is None
        assert all(r.gate_pass is True for r in t.rows), "两行候选都标过门"
        assert all(r.key_open is True for r in t.rows)
        counts = aggregate_counts([t])
        assert counts["ct_opposite_conflict"] == 1, "冲突计数 +1"
        assert counts["reason_counts"] == {"A0_opposite_conflict": 1}

    def test_closed_key_does_not_participate_in_conflict(self):
        """冲突按不同键判定；被关闭的键不参与（§3.4）。"""
        rows = load_placeholder("case3_conflict")
        out = []
        flipped = False
        for r in rows:
            if r["action"] == "A3":
                r = dict(r)
                r["c_j"] = 0.14          # lower_net − 2c < 0 → 该键关闭
                flipped = True
            out.append(r)
        assert flipped
        t = decide(out)
        assert t.final_decision == "enter_A1", \
            "关闭键退出竞争后不再构成冲突"
        assert t.opposite_conflict is False
        assert t.n_open_keys == 1


# ---------------------------------------------------------------- 用例 4


class TestCase4PendingMarginals:
    """待入场动作：两个边际不能相乘；条件收益正负都记 A0_pending_unpriced。"""

    def test_unconditional_lower_bound_can_be_selected(self):
        rows = load_placeholder("case4_pending")
        t = decide([rows["a_uncond_pass"]], tie_order=PLACEHOLDER_TIE_ORDER)
        assert t.final_decision == "enter_PA1"
        assert t.selected_trade_key.entry_kind == "pending"
        for forbidden in ("fill_bar", "fill_time_utc", "future_open_price",
                          "entry_fill_bar", "e_prime"):
            assert forbidden not in TradeKey._fields, \
                "键里没有未来开盘价与成交根 e′ 的落点（裁决①）"

    @pytest.mark.parametrize("key,cond", [
        ("b_marginals_positive", 0.30),
        ("c_marginals_negative", -0.05),
    ])
    def test_two_marginals_always_abstain(self, key, cond):
        rows = load_placeholder("case4_pending")
        row = rows[key]
        product = row["marginals"]["p_fill_lower"] * cond
        t = decide([row], tie_order=PLACEHOLDER_TIE_ORDER)
        assert t.final_reason == "A0_pending_unpriced"
        assert t.final_decision == "A0"
        assert t.selected_trade_key is None
        r = t.rows[0]
        assert r.candidate_reason == "A0_pending_unpriced"
        assert r.gate_evaluated is False
        assert r.gate_pass is False
        assert r.quote.lower_net is None, "适配器从不给两个边际定价"
        assert r.quote.pending_marginals == (
            row["marginals"]["p_fill_lower"], cond), "边际只作旁注"
        if product >= POLICY["threshold_mult"] * row["c_j"]:
            assert r.gate_pass is False, \
                "乘积落在门内的诱饵夹具必须不过门（不是联合有效）"

    def test_complete_priced_fail_beats_pending_unpriced(self):
        """第六份裁决混合用例②：完整定价键不过门 + 待入场键缺联合下界
        → 最终 A0_ev_below，待入场行保留 A0_pending_unpriced。"""
        pend = dict(load_placeholder("case4_pending")["b_marginals_positive"])
        pend["side"] = 1
        pend["trade_key_fields"] = dict(pend["trade_key_fields"])
        pend["trade_key_fields"]["side"] = 1
        pend["trade_key_fields"]["entry_rule_hash"] = "pnd-limit-retest-x"
        priced_fail = dict(load_placeholder(
            "case2_alias")["ii_different_cost_key_closed"][1])
        priced_fail["trade_key_fields"] = dict(priced_fail["trade_key_fields"])
        priced_fail["trade_key_fields"]["entry_kind"] = "market_next_open"
        priced_fail["trade_key_fields"]["entry_rule_hash"] = "mkt-next-open-Z"
        t = decide([priced_fail, pend],
                   tie_order=("A3",) + PLACEHOLDER_TIE_ORDER)
        assert t.final_reason == "A0_ev_below"
        reasons = {r.quote.action: r.candidate_reason for r in t.rows}
        assert reasons["PA2"] == "A0_pending_unpriced", "待入场行保留原因"


# ---------------------------------------------------------------- 用例 5


class TestCase5ThreeInputsSplit:
    """三个输入分开验：就绪边界、特征故障、非法 OHLC；预热记账。"""

    def test_readiness_boundary_per_bar(self, bars):
        """(i) 第 2,013 根首次可能有 ATR14 的 2,000 点排名，第 2,100 根已
        就绪——断言走现有 ATR 与特征入口（第六份裁决④）。"""
        from mt5quant.backtest.engine_a import atr_series
        from mt5quant.strategies.library.prob.features import (
            atr_pct_2000, trend_sma200,
        )
        atr = atr_series(bars)
        pct = atr_pct_2000(atr).to_numpy()
        sma = trend_sma200(bars).to_numpy()
        ready = readiness_boundary(bars)
        assert ready["first_atr_rank_bar_1based"] == 2013
        assert ready["ready_bar_1based"] == 2100
        assert pct[2011] is None and pct[2012] is not None
        assert sma[198] is None and sma[199] is not None
        assert pct[2099] is not None and sma[2099] is not None
        assert ready["rank_ready_at_warmup_end"] is True
        assert ready["sma_ready_at_warmup_end"] is True

    def test_feature_fault_is_explicit_and_counted(self, v2_models, bars):
        """(ii) 合格时点注入特征提供者故障 → 直接 A0 并入分母（不记成
        缺模型）。"""
        run = replay(v2_models["jia"], bars, faults=frozenset({2113}))
        t_fault = table_at_bar(run, bars, 2113)
        assert t_fault.final_decision == "A0"
        assert t_fault.final_reason == "A0_feature_unavailable"
        assert t_fault.in_denominator is True, "预热后计入分母"
        assert all(r.candidate_reason == "A0_feature_unavailable"
                   for r in t_fault.rows if not r.catalog_excluded)
        assert not any(r.candidate_reason == "A0_no_model_row"
                       for r in t_fault.rows), "特征故障不得记成缺模型"
        # 未入场 → 后续按空仓路径：2162 起才入场（一次故障改变整条持仓路径）
        assert [int(v) for v in run.signals.tolist()][2113] == 0
        segs = signal_segments([int(v) for v in run.signals.tolist()])
        assert [(s["start_bar"], s["value"]) for s in segs] == [
            (2162, -1), (2200, -1), (2296, -1)]
        counts = run.counts
        assert counts["reason_counts"]["A0_feature_unavailable"] == 1
        assert sum(counts["reason_counts"].values()) \
            == counts["n_in_denominator"]

    def test_illegal_ohlc_rejected_at_input_validation(self, v2_models):
        """(iii) 非法 OHLC 在输入校验处被拒绝，不进入决策链。"""
        sample = illegal_ohlc_sample()
        strategy = LevelDecisionV2P2V2().with_model_v2(v2_models["jia"])
        with pytest.raises(ValueError) as ei:
            strategy.generate_signals_v2(sample["bars"], {})
        assert str(sample["violation_bar"]) in str(ei.value) \
            or "high" in str(ei.value).lower()

    def test_warmup_bookkeeping_and_no_na_cells(self, v2_models, bars):
        """(iv) 预热期 A0_warmup 不入分母；v2 模型无 na 格；分类计数之和
        = 入分母时点数。"""
        scenarios = json.loads((FIXTURE_DIR / "scenarios.json")
                               .read_text(encoding="utf-8"))
        warm_trig = scenarios["case5_4_warmup"]["trigger_bars_in_warmup"]
        run = replay(v2_models["jia"], bars)
        warm_tables = [t for t in run.tables if t.final_reason == "A0_warmup"]
        assert len(warm_tables) == len(warm_trig) == 1
        assert warm_tables[0].in_denominator is False
        counts = run.counts
        assert counts["warmup_timepoints"] == 1
        assert sum(counts["reason_counts"].values()) \
            == counts["n_in_denominator"]
        for cell in v2_models["jia"]["prob_table"]["cells"]:
            assert all(v != "na" for v in cell["features"].values()), \
                "v2 概率表不得含 na 格"
        # 预热样例（前 2,100 根 + 之后 500 根）两侧各有触发
        sample = bars.iloc[:scenarios["case5_4_warmup"]["sample_rows"]] \
            .reset_index(drop=True)
        run2 = replay(v2_models["jia"], sample)
        assert run2.counts["warmup_timepoints"] == 1
        assert run2.counts["n_in_denominator"] >= 2


# ---------------------------------------------------------------- 用例 6


CARD_TOML_V1_ENTRY = '''id = "P900-v1"
version = 1
strategy = "tests.p2v2_synthetic:LevelDecisionV1P2V2"
symbols = ["XAUUSD"]
timeframe = "H1"
segment = "validation"
session = "synthetic only"
phenomenon = "synthetic fixture (T237-4 case 6a)"
mechanism = "synthetic fixture (T237-4 case 6a)"
should_fail_when = "synthetic fixture"
falsified_if = "synthetic fixture"
graveyard_checked = []
[rules]
entry = "synthetic only: candidates from tests/p2v2_synthetic quote fixtures"
exit = "sl_atr=1.0 / tp_atr=2.0 / signal flat after horizon_bars"
stop = "sl_atr=1.0 (signal bar ATR)"
[expected]
delta_p = "synthetic fixture; no phenomenon claim"
triggers_per_year = "synthetic fixture; no claim"
[prob]
situations = ["S1"]
hypotheses = ["S1:A3:fade>base"]
expected_delta_p = 0.04   # 合成占位值（仅满足卡的 schema 校验，非现象主张）
bracket = { sl_atr = 1.0, tp_atr = 2.0, horizon_bars = 24 }
level_grid = { XAUUSD = 2.0 }
approach = { lookback_bars = 12, min_distance_atr = 1.0, touch_atr = 0.25 }
breakout_atr = 0.25
retest_window_bars = 4
features = ["trend_sma200", "atr_pct_2000"]
prior_strength = 100
min_cell = 100
lb_z = 1.0
entry_threshold_cost_mult = 2.0
'''

EXPERIMENT_CONTEXT = {"bars_meta": {"source": "handwritten synthetic fixture"},
                      "cost_version": "synthetic-only",
                      "sessions_sha": "synth-session-v1"}


def _toml_value(value) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(v)}"
                                for k, v in value.items()) + " }"
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value)


def _paper_inputs(root: Path, now: datetime) -> dict:
    """T78 测试写法：合成行情入 mt5data store + 合约快照 + 风控/会话配置 +
    风控心跳。行情 = T237-1 基准样例截至触发根 2113（末根收盘后触发决策）。"""
    from mt5data.store import save_bars
    from mt5live.monitor import write_role_heartbeat
    data = root / "data"
    bars = synth_bars_p2_baseline().iloc[:2114].reset_index(drop=True)
    save_bars(str(data), "XAUUSD", "H1", bars)
    specs = data / "specs" / "latest.json"
    specs.parent.mkdir(parents=True, exist_ok=True)
    specs.write_text(json.dumps({"XAUUSD": {
        "contract_size": 100.0, "volume_min": 0.01, "volume_step": 0.01,
        "volume_max": 100.0}}), encoding="utf-8")
    write_role_heartbeat(str(data / "live"), "risk", interval=10.0, now=now)
    risk = root / "risk.toml"
    risk.write_text('''version = 1
symbols = ["XAUUSD"]
max_lots_per_order = 0.01
max_positions_per_symbol = 1
max_usd_exposure = 100000.0
max_orders_per_minute = 6
daily_loss_cap_usd = 500.0
''', encoding="utf-8")
    sessions = root / "sessions.toml"
    sessions.write_text('''version = 1
[rollover]
local_time = "17:00"
tz = "America/New_York"
[forbidden]
pre_minutes = 0
post_minutes = 0
exempt_symbols = []
[costs]
spread_gate_multiplier = 3.0
missing_hour_policy = "forbid"
''', encoding="utf-8")
    return {"risk": risk, "sessions": sessions}


def _load_runner_module(name: str):
    spec = importlib.util.spec_from_file_location(
        name, REPO_ROOT / "scripts/live_runner.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestCase6LoadingTwoSignatures:
    """装载证据分两条签：v1 真入口（零改动）+ v2 研究侧严格校验与重放。"""

    def test_v1_real_entry_unchanged_end_to_end(self, tmp_path, monkeypatch,
                                                v1_models):
        """(a) 用例 6(a)：v1 冻结模型 + T237-1 合成夹具走 load_live_strategy
        + --paper --dry-run --offline 的装载正路径——live_runner.py 零改动，
        证明 v1 路径未被 v2 的加入影响（在线/实盘路径仍只认 v1）。"""
        def forbidden(*a, **k):
            pytest.fail("T78 离线测试不得 fit、不得连网关")

        monkeypatch.setattr(LevelDecisionV1P2V2, "fit", forbidden)
        monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", forbidden)
        mod = _load_runner_module("t237_4_live_runner")
        now = datetime(2025, 1, 31, 2, 0, 7)
        monkeypatch.setattr(mod, "now_utc", lambda: now)

        card = tmp_path / "config" / "P900-v1.toml"
        card.parent.mkdir(parents=True, exist_ok=True)
        card.write_text(CARD_TOML_V1_ENTRY, encoding="utf-8")
        model = v1_models["jia"]
        from mt5quant.prob.artifact import save_model
        from mt5quant.research.gate import experiment_fingerprint
        model_path, sha = save_model(model, card.parent / "models")
        cfg = dict(symbol="XAUUSD", timeframe="H1",
                   strategy="tests.p2v2_synthetic:LevelDecisionV1P2V2",
                   magic=780404, lookback_bars=2100, volume_lots=0.01,
                   data_root=str(tmp_path / "data"),
                   model_path="models/" + Path(model_path).name,
                   model_sha256=sha, card_path=card.name,
                   experiment=EXPERIMENT_CONTEXT)
        cfg["experiment_sha256"] = experiment_fingerprint(
            strategy_ref=cfg["strategy"], card="P900-v1", model_dict=model,
            params={"strategy_params": cfg.get("params", {}),
                    "card_sha256": hashlib.sha256(
                        card.read_bytes()).hexdigest()},
            features=list(FEATURE_NAMES), **cfg["experiment"])["sha256"]
        path = tmp_path / "config" / "live.toml"
        path.write_text("\n".join(f"{k} = {_toml_value(v)}"
                                  for k, v in cfg.items()) + "\n",
                        encoding="utf-8")
        args = _paper_inputs(tmp_path, now)
        rc = mod.main(["--config", str(path), "--once", "--dry-run",
                       "--offline", "--paper", "--no-spread-gate",
                       "--risk-config", str(args["risk"]),
                       "--sessions-config", str(args["sessions"]),
                       "--data-dir", str(tmp_path / "data")])
        assert rc == 0
        hb = json.loads((tmp_path / "data" / "live" / "heartbeat-780404.json")
                        .read_text(encoding="utf-8"))
        assert hb["last_error"] is None
        assert hb["last_decision"]["signal"] == -1, \
            "合成行情在触发根产生 −1 信号（bar 2113，S1:A3）"
        book = json.loads(
            (tmp_path / "data" / "live" / "paper" / "state-780404.json")
            .read_text(encoding="utf-8"))
        assert len(book["positions"]) == 1
        assert book["positions"][0]["side"] == "sell"

    def test_v2_research_side_strict_load_and_byte_replay(
            self, tmp_path, v2_models, bars):
        """(b) v2 走研究侧：model_v2 严格校验 + load_model_v2（字节哈希）
        → with_model_v2 新实例 → 同一输入重放与内存 dict 路径逐字节一致。"""
        sha = hashlib.sha256(_canonical_bytes(v2_models["jia"])).hexdigest()
        _, saved_sha = save_model_v2(v2_models["jia"], tmp_path)
        assert saved_sha == sha, "文件名哈希 = 模型规范字节哈希"
        loaded = load_model_v2(tmp_path / CARD_ID / f"{sha}.json",
                               expected_sha256=sha)
        check_model_identity_v2(loaded, card=CARD_ID,
                                tie_order=list(V1_TIE_ORDER),
                                symbols=["XAUUSD"], timeframe="H1")
        strategy = LevelDecisionV2P2V2()
        fresh = strategy.with_model_v2(loaded)
        assert fresh is not strategy and type(fresh) is type(strategy), \
            "with_model_v2 返回同类型新实例（不可变装配协议）"
        assert strategy._table is None, "原实例不被改动"
        by_dict = replay(v2_models["jia"], bars)
        by_file = fresh.generate_signals_v2(bars, {})
        assert run_bytes(by_dict) == run_bytes(by_file), \
            "两条装载路径的时点表/信号/机会/计数逐字节一致"
        again = replay(loaded, bars)
        assert run_bytes(by_file) == run_bytes(again), "重放确定性"
        assert fresh.model_sha256() == sha, "model_sha256 与文件 SHA 一致"

    def test_flipped_byte_rejected(self, tmp_path, v2_models):
        """(c) v2 模型翻一字节 → ModelIntegrityError（错哈希拒载）。"""
        sha = hashlib.sha256(_canonical_bytes(v2_models["jia"])).hexdigest()
        data = _canonical_bytes(v2_models["jia"])
        flipped = data.replace(b'"p_win":0.41', b'"p_win":0.42', 1)
        assert flipped != data and len(flipped) == len(data)
        bad = tmp_path / "flipped.json"
        bad.write_bytes(flipped)
        with pytest.raises(ModelIntegrityError):
            load_model_v2(bad, expected_sha256=sha)

    def test_wrong_card_rejected(self, v2_models):
        """(d) 错卡拒载（研究侧身份交叉核对；不静默回退 V1）。"""
        with pytest.raises(ModelSchemaError):
            check_model_identity_v2(v2_models["jia"], card="P999-v9")

    def test_v1_model_not_silently_accepted(self, v1_models):
        """(e) schema_version=1 的旧模型装到 V2 策略 → 拒绝，不静默回退。"""
        with pytest.raises(ModelSchemaError) as ei:
            LevelDecisionV2P2V2().with_model_v2(v1_models["jia"])
        assert "键集不符" in str(ei.value), \
            "v1 工件缺 v2 冻结键集 → 装载处拒绝（非静默回退）"
        with pytest.raises(ValueError):
            LevelDecisionV2P2V2().with_model(v1_models["jia"])

    def test_na_cell_rejected(self, v1_models):
        """(f) v2 模型含 na 格 → 拒绝（构造即校验）。"""
        bad = model_case1("jia")
        bad["prob_table"]["cells"][0]["features"]["atr_pct_2000"] = "na"
        with pytest.raises(ModelSchemaError):
            build_v2_model(bad)

    def test_tie_order_mismatch_rejected(self, v2_models):
        """(g) 卡的平手序与模型 catalog.tie_order 不一致 → 拒载。"""
        with pytest.raises(ModelSchemaError):
            check_model_identity_v2(v2_models["jia"], card=CARD_ID,
                                    tie_order=["A2", "A1", "A3", "A4"],
                                    symbols=["XAUUSD"], timeframe="H1")

    def test_online_v2_deferred_to_t237_5(self):
        """在线 v2 装载/拒绝/失败无副作用归 T237-5（D118）——本套件不越权
        断言其行为，只核实现行 v1 真入口的装载族仍是 LevelDecisionV1。"""
        mod = _load_runner_module("t237_4_live_runner_probe")
        source = inspect.getsource(mod.load_live_strategy)
        assert "LevelDecisionV1" in source, \
            "现行真入口只支持 LevelDecisionV1 策略族——v2 装载分支待 T237-5"


# ---------------------------------------------------------------- 用例 7


class TestCase7ReplayableBaselineAndVariants:
    """逐字节可重放基准样例 + 能改变决定的冻结模型变体（各有 SHA）；
    小/中/大 D* 仅接口夹具（裁决⑦——不授予任何产品资格）。"""

    def test_fixture_replay_is_byte_identical(self):
        regen = regenerate_all()
        again = regenerate_all()
        assert regen == again, "两次重生成逐字节相同"
        for name, data in regen.items():
            assert (FIXTURE_DIR / name).read_bytes() == data, \
                f"{name} 与仓库夹具逐字节相同"

    def test_variants_have_own_shas_and_change_decisions(
            self, tmp_path, v2_models, bars):
        shas = {}
        for variant in MODEL_VARIANTS:
            _, sha = save_model_v2(v2_models[variant], tmp_path)
            shas[variant] = sha
            assert sha == hashlib.sha256(
                _canonical_bytes(v2_models[variant])).hexdigest()
        assert len(set(shas.values())) == 3, "每个变体有自己的 SHA"
        firsts = {}
        for variant in MODEL_VARIANTS:
            loaded = load_model_v2(tmp_path / CARD_ID / f"{shas[variant]}.json",
                                   expected_sha256=shas[variant])
            strategy = LevelDecisionV2P2V2().with_model_v2(loaded)
            run = strategy.generate_signals_v2(
                bars, {}, decision_start=bars["time"].iloc[2099])
            firsts[variant] = (run.tables[0].final_decision,
                               run.tables[0].final_reason)
        assert firsts["jia"] == ("enter_A3", "enter_A3")
        assert firsts["yi"] == ("enter_A3", "enter_A3")
        assert firsts["bing"] == ("A0", "A0_ev_below"), "变体足以改变决定"

    def test_fixture_markers_and_interface_d_star_disclaimer(self):
        """小/中/大 D 夹具只作接口夹具：只核其免责声明与形状，不进任何
        决策重放（上面的重放只用甲/乙/丙三份模型变体）；合成夹具与高 A0
        记账均不授予产品资格（裁决⑦）。"""
        manifest = json.loads((FIXTURE_DIR / "manifest.json")
                              .read_text(encoding="utf-8"))
        assert manifest["kind"] == "synthetic"
        assert manifest["purpose"] == "T237-offline-engineering"
        d = json.loads((FIXTURE_DIR / "interface_d_star.json")
                       .read_text(encoding="utf-8"))
        assert "no product" in d["disclaimer"]
        assert set(d["cells"]) == {"small", "medium", "large"}


# ---------------------------------------------------------------- 用例 8


class TestCase8CountsAndFlatRate:
    """时点表完整性与三个计数（从全候选行重算；空仓率用仓位重放核对）。"""

    def test_counts_recomputed_from_candidate_rows(self, v2_models, bars):
        run = replay(v2_models["jia"], bars)
        counts = run.counts
        ct_multi = ct_arb = ct_conflict = 0
        for t in run.tables:
            priced_actions = {r.action for r in t.rows
                              if r.quote.candidate_reason is None
                              and not r.catalog_excluded}
            if len(priced_actions) >= 2:
                ct_multi += 1
            open_keys = {}
            for r in t.rows:
                if r.key_open is True:
                    open_keys.setdefault(r.side, set()).add(r.trade_key)
            if any(len(v) >= 2 for v in open_keys.values()):
                ct_arb += 1
            if 1 in open_keys and -1 in open_keys:
                ct_conflict += 1
        assert counts["ct_priced_multi_action"] == ct_multi
        assert counts["ct_same_side_arbitrage"] == ct_arb
        assert counts["ct_opposite_conflict"] == ct_conflict
        assert ct_arb == 0, "立即入场同卡同括号样例：同向择优结构性为零"
        manifest = json.loads((FIXTURE_DIR / "manifest.json")
                              .read_text(encoding="utf-8"))
        ref = manifest["reference_counts"]
        assert counts["n_timepoints"] == ref["timepoints_total"] == 7
        assert sum(len(t.rows) for t in run.tables) \
            == ref["candidates_total"] == 8
        assert counts["warmup_timepoints"] == ref["warmup_timepoints"]
        assert counts["ct_opposite_conflict"] == ref["opposite_conflict"]
        assert sum(counts["reason_counts"].values()) \
            == counts["n_in_denominator"]
        assert counts["reason_counts"] == {"enter_A3": 4,
                                           "A0_already_holding": 2}
        for t in run.tables:
            assert t.final_decision == "A0" \
                or t.final_decision.startswith("enter_")
            assert t.final_reason in REASON_VOCABULARY \
                or t.final_reason.startswith("enter_")

    def test_candidate_rows_cover_trigger_table(self, v2_models, bars):
        """候选行与触发表逐行对得上（T237-1 baseline_point_table 对照）。"""
        fixture = json.loads((FIXTURE_DIR / "baseline_point_table.json")
                             .read_text(encoding="utf-8"))
        run = replay(v2_models["jia"], bars)
        assert len(run.tables) == len(fixture["timepoints"])
        for t, ftp in zip(run.tables, fixture["timepoints"]):
            bar = ftp["timepoint"]["bar"]
            mine = row_map(t)
            theirs = {c["situation"] + ":" + c["action"]: c
                      for c in ftp["candidates"]}
            assert set(mine) == set(theirs), f"bar {bar} 候选集合不一致"
            for key, m in mine.items():
                c = theirs[key]
                assert m["side"] == int(c["side"])
                assert m["catalog_excluded"] == bool(c["catalog_excluded"])
                reason = c.get("candidate_reason")
                reason = _REASON_MAP.get(reason, reason) if reason else None
                assert m["candidate_reason"] == reason
                if m["lower_net"] is not None:
                    assert m["lower_net"] == pytest.approx(
                        float(c["lower_net"]), abs=1e-12)
                assert m["trade_key_ref"] == c["trade_key_ref"], \
                    "v2 的 trade_key 与 T237-1 夹具逐字段一致"
            if not ftp["warmup"]:
                assert t.in_denominator == bool(
                    ftp["in_denominator_reference"])

    def test_same_side_choice_pair_nonzero(self):
        """不同入场规则的同向占位动作演示择优非零（评审重点）。"""
        pair = same_direction_choice_pair()
        t = decide(pair["pair"], tie_order=PLACEHOLDER_TIE_ORDER)
        assert t.same_side_multi_key_open is True
        assert len({r.trade_key for r in t.rows}) == 2, \
            "两个不同键（立即 vs 待入场规则）"
        best = {r.quote.action for r in t.rows
                if r.trade_key == t.selected_trade_key}
        assert best == {"PB1"}, "择优取下界最高者（0.20 > 0.15）"
        assert t.final_decision == "enter_PB1"
        counts = aggregate_counts([t])
        assert counts["ct_same_side_arbitrage"] \
            == pair["expected_best_of_count"] == 1
        assert pair["baseline_expected_best_of_count"] == 0

    def test_time_weighted_flat_rate_via_position_replay(self, v2_models,
                                                         bars):
        """实际时间加权空仓率用仓位重放核对（信号 ≠ 仓位：入场在下一根
        开盘生效）。仓位序列按"bar t 的仓位 = bar t−1 的目标仓位"重放，并
        与分段期望逐根核对；时间加权空仓率从**重放后的仓位**计算。"""
        run = replay(v2_models["jia"], bars)
        sig = [int(v) for v in run.signals.tolist()]
        segments = signal_segments(sig)
        assert [(s["start_bar"], s["end_bar"], s["value"])
                for s in segments] == [
            (2113, 2136, -1), (2162, 2185, -1), (2200, 2223, -1),
            (2296, 2319, -1)]
        # 仓位重放：pos[t] = sig[t−1]（t=0 空仓）——决策在收盘、成交在
        # 下一根开盘，所以仓位是信号右移一根，不是信号本身。
        n = len(sig)
        pos = [0] * n
        prev = 0
        for t in range(n):
            pos[t] = prev
            prev = sig[t]
        expected = [0] * n
        for s in segments:
            for t in range(s["start_bar"] + 1, s["end_bar"] + 2):
                expected[t] = s["value"]
        assert pos == expected, "仓位重放与分段期望逐根一致（右移一根）"
        # 时间加权空仓率（合格窗口 = 预热结束后）：从重放后的仓位算
        window_pos = pos[WARMUP_END_BAR:]
        flat_position = sum(1 for p in window_pos if p == 0)
        rate_position = flat_position / len(window_pos)
        flat_signal = sum(1 for v in sig[WARMUP_END_BAR:] if v == 0)
        rate_signal = flat_signal / len(window_pos)
        assert 0.0 <= rate_signal <= rate_position <= 1.0
        assert rate_position == pytest.approx(
            (len(window_pos) - 4 * 24) / len(window_pos)), \
            "四段各持有 K=24 根，其余全空仓"
        # 持仓期无新开仓（A0_already_holding）与实际空仓（A0_no_trigger）分计
        counts = run.counts
        assert counts["reason_counts"].get("A0_already_holding") == 2
        assert "A0_no_trigger" not in counts["reason_counts"]


# ---------------------------------------------------------------- 用例 9


class TestCase9OldCardsBitIdentical:
    """旧卡（V1）信号逐位不变——与 main 上的夹具输出逐位相同。"""

    @pytest.mark.parametrize("variant", MODEL_VARIANTS)
    def test_v1_signals_match_committed_fixture(self, variant, bars,
                                                v1_models):
        fixture = json.loads(
            (FIXTURE_DIR / f"baseline_signals_{variant}.json")
            .read_text(encoding="utf-8"))
        strategy = LevelDecisionV1P2V2().with_model(v1_models[variant])
        sig = strategy.generate_signals(bars, {})
        assert [int(v) for v in sig.tolist()] == fixture["signals"], \
            "V1 信号序列与 main 上的夹具逐位相同（旧路径不变）"
        assert fixture["bars_n"] == N_BARS

    def test_regression_fixture_shas_unchanged(self):
        """回归夹具的 SHA 相同（manifest.files 逐文件核对）。"""
        manifest = json.loads((FIXTURE_DIR / "manifest.json")
                              .read_text(encoding="utf-8"))
        for name, sha in manifest["files"].items():
            data = (FIXTURE_DIR / name).read_bytes()
            assert hashlib.sha256(data).hexdigest() == sha, name
        for rec in manifest["models"].values():
            path = FIXTURE_DIR / rec["file"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() \
                == rec["sha256"]


# ------------------------------------------------- 装载重放与 fit 往返（§6/⑧）


class TestResearchSideLoadingReplay:
    """研究侧装载重放（规格 §6/§0 结论 1）与合成训练产物的冻结/重装
    （裁决⑧：手写模型验决策，另验合成训练产物可冻结、可重装）。"""

    def test_with_model_v2_requires_model(self):
        with pytest.raises(ModelMissingErrorV2):
            LevelDecisionV2P2V2().generate_signals_v2(
                synth_bars_p2_baseline().iloc[:20], {})

    def test_fit_excludes_warmup_rows_and_freeze_reload_roundtrip(
            self, tmp_path, monkeypatch, bars):
        """fit 排除预热不足行（无 na 格）→ save_model_v2 → load_model_v2
        → with_model_v2：dict 相等、重放逐字节一致；装载路径零 fit。"""
        from mt5data.sessions import SessionPolicy

        class FlatCosts:
            def spread_p90(self, symbol, hour_ny, *, price=None):
                return 0.02

            def slippage(self, symbol, hour_ny, *, price=None):
                return 0.01

            def commission_per_lot(self, symbol):
                return 0.0

            def overnight_fee(self, symbol, side, from_ts, to_ts, *,
                              price=None):
                return 0.0

        sample = bars.iloc[:2600].reset_index(drop=True)
        model = LevelDecisionV2P2V2().fit(
            {"XAUUSD": sample}, {"XAUUSD": FlatCosts()},
            {"__fit__": {"sizes": {"XAUUSD": 100.0},
                         "policies": {"XAUUSD": SessionPolicy(
                             exempt_symbols=frozenset({"XAUUSD"}))},
                         "cost_source":
                             "synthetic-flat-costs (T237-4 fit test)",
                         "strategy_sha": V2_STRATEGY_SHA}},
            # T237-7（裁决第 11 项）：fit 现按原始触发 bar 下标筛 bar >=
            # W=2100 后才进标签；train_end 原在下标 2099（预热段末根）会把
            # 预热后触发全部挡在 purge 外（t+K+1 的时刻须早于 train_end），
            # 标签集变空。挪到 2200，给预热后触发（2113/2162）留出满足
            # purge 的训练位——bar 2050（预热段内、特征提前就绪）由 fit 的
            # 预热下界筛掉，不再进标签与成本。
            train_end=bar_time(sample, 2200), purge_bars=26)
        assert model["schema_version"] == 2
        for cell in model["prob_table"]["cells"]:
            assert all(v != "na" for v in cell["features"].values()), \
                "fit 排除预热不足行 → 无 na 格"
        _, sha = save_model_v2(model, tmp_path)
        loaded = load_model_v2(tmp_path / CARD_ID / f"{sha}.json",
                               expected_sha256=sha)
        assert loaded == model, "合成训练产物可冻结、可重装（逐值相等）"

        def _forbidden(*a, **k):
            raise AssertionError("装载期不得 fit（裁决⑧）")

        monkeypatch.setattr(LevelDecisionV2P2V2, "fit", _forbidden)
        fresh = LevelDecisionV2P2V2().with_model_v2(loaded)
        run_a = fresh.generate_signals_v2(sample, {})
        run_b = LevelDecisionV2P2V2().with_model_v2(model) \
            .generate_signals_v2(sample, {})
        assert run_bytes(run_a) == run_bytes(run_b), "重放逐字节一致"
        assert run_a.counts["n_timepoints"] >= 2
        # 机会层：Opportunity 与时点表/信号一致（decision_utc = timepoint_utc）
        enter_tables = [t for t in run_a.tables
                        if t.final_decision.startswith("enter_")]
        assert len(run_a.opportunities) == len(enter_tables)
        for opp, t in zip(run_a.opportunities, enter_tables):
            assert isinstance(opp, Opportunity)
            assert opp.decision_utc == t.rows[0].quote.trade_key.timepoint_utc
            assert opp.day_id == opp.signal_bar_open_utc[:10], \
                "day_id 取信号根 UTC 开盘日"
            assert opp.planned is True and opp.exclusion_reason is None
            assert opp.target_cell["situation"] == opp.situation
            assert opp.target_cell["action"] == opp.action
            assert all(v != "na"
                       for v in opp.target_cell["features"].values())

    def test_generate_signals_wrapper_matches_engine_contract(
            self, v2_models, bars):
        """给引擎 A 的目标仓位序列入口：generate_signals（引擎契约）与
        generate_signals_v2 的信号一致。"""
        strategy = LevelDecisionV2P2V2().with_model_v2(v2_models["jia"])
        run = strategy.generate_signals_v2(bars, {})
        sig = strategy.generate_signals(bars, {})
        assert [int(v) for v in sig.tolist()] \
            == [int(v) for v in run.signals.tolist()]
        assert list(sig.index) == list(bars.index)

    def test_interface_surface_for_t237_5(self, v2_models):
        """T237-5 复用同一决策入口：with_model_v2（新实例）+
        generate_signals_v2（决策 + 表 + 机会 + 计数）+ model_sha256。"""
        strategy = LevelDecisionV2P2V2().with_model_v2(v2_models["jia"])
        assert callable(strategy.generate_signals_v2)
        assert callable(strategy.model_sha256)
        assert strategy._table is not None
        assert strategy._tie_order == V1_TIE_ORDER
        assert strategy._allowed_pairs == frozenset({("S1", "A3")})


# --------------------------------------------- T237-7（12-01 裁决落实）


class _FitCosts:
    """fit 用的平价成本（与上方 roundtrip 测试的 FlatCosts 同一口径）。"""

    def spread_p90(self, symbol, hour_ny, *, price=None):
        return 0.02

    def slippage(self, symbol, hour_ny, *, price=None):
        return 0.01

    def commission_per_lot(self, symbol):
        return 0.0

    def overnight_fee(self, symbol, side, from_ts, to_ts, *, price=None):
        return 0.0


def _fit_with_warmup(warmup_bars: int, train_end_bar: int,
                     bars: pd.DataFrame) -> dict:
    """以覆写 FEATURE_WARMUP_BARS 的子类在合成样本（前 2,600 根）上 fit，
    train_end 给定根下标——裁决第 11 项的 fit 预热边界探针。合成卡基准样例
    在样本内的 S1:A3 触发 bar = 2050/2113/2162/2200/2296/2300；bar 2050 的
    特征已提前就绪（below/high，排名自第 2,013 根可用）。"""
    from mt5data.sessions import SessionPolicy

    cls = type(f"Warmup{warmup_bars}Strategy", (LevelDecisionV2P2V2,),
               {"FEATURE_WARMUP_BARS": warmup_bars})
    sample = bars.iloc[:2600].reset_index(drop=True)
    return cls().fit(
        {"XAUUSD": sample}, {"XAUUSD": _FitCosts()},
        {"__fit__": {"sizes": {"XAUUSD": 100.0},
                     "policies": {"XAUUSD": SessionPolicy(
                         exempt_symbols=frozenset({"XAUUSD"}))},
                     "cost_source": "synthetic-flat-costs (T237-7 fit probe)",
                     "strategy_sha": V2_STRATEGY_SHA}},
        train_end=bar_time(sample, train_end_bar), purge_bars=26)


class TestT2377WarmupBoundary:
    """裁决第 11 项：fit 按原始触发 bar 下标先筛 bar >= W 再核特征就绪（标签
    与成本共用）；with_model_v2 装载核 features.warmup_bars == 卡常量。三例：
    特征提前就绪但触发在 W-1（不进标签/成本）、W 边界（进）、模型与卡常量
    不符（装载拒绝）。"""

    def test_feature_ready_trigger_below_warmup_excluded_from_fit(self, bars):
        """特征提前就绪但触发在 W-1：不进标签、不进成本。"""
        from tests.p2v2_synthetic import features_at
        assert features_at(bars, 2050) == {"trend_sma200": "below",
                                           "atr_pct_2000": "high"}, \
            "前提：bar 2050 特征提前就绪（排除只能来自预热下界 bar >= W，" \
            "不是特征缺失）"
        model = _fit_with_warmup(2051, 2200, bars)   # 2050 = W-1
        assert model["cost"]["per_pair"]["S1|A3"]["n"] == 5, \
            "预热段内的提前就绪触发（2050）不得进成本（只剩 2113/2162/" \
            "2200/2296/2300）"
        feats = [(c["features"]["trend_sma200"], c["n"])
                 for c in model["prob_table"]["cells"]]
        assert ("below", 1) not in feats, "bar 2050 的标签不得进概率表"
        parents = [p["n"] for p in model["prob_table"]["parents"]]
        assert parents == [2], "标签只含 2113/2162 两个 bar >= W 的触发"

    def test_trigger_at_warmup_boundary_bar_included(self, bars):
        """W 边界：触发 bar == W（2050）进标签与成本（bar >= W 含边界）。"""
        model = _fit_with_warmup(2050, 2200, bars)
        assert model["cost"]["per_pair"]["S1|A3"]["n"] == 6, \
            "bar == W 的触发进成本（2050..2300 全部六个）"
        feats = [(c["features"]["trend_sma200"], c["n"])
                 for c in model["prob_table"]["cells"]]
        assert ("below", 1) in feats, "bar 2050（恰为 W）的标签进概率表"
        parents = [p["n"] for p in model["prob_table"]["parents"]]
        assert parents == [3], "标签含 2050/2113/2162 三个触发"

    def test_with_model_v2_rejects_warmup_mismatch(self, v1_models):
        """模型 features.warmup_bars 与卡常量 FEATURE_WARMUP_BARS 不符 →
        装载拒绝（裁决第 11 项：同一卡版本要求 W == 常量）。"""
        model = build_v2_model(v1_models["jia"],
                               warmup_bars=WARMUP_END_BAR - 1)
        with pytest.raises(ValueError) as ei:
            LevelDecisionV2P2V2().with_model_v2(model)
        assert "warmup_bars" in str(ei.value), \
            "拒绝文案须点名预热根数（fail-closed 三角核对）"


# S2 的独立三档夹具：cell/parent/action 各自的手写估计（p_win 可辨认：
# 0.41 / 0.30 / 0.20）。期望不取自任何实现，只按真实 lookup 顺序
# （src/mt5quant/prob/tables.py::ProbTable.lookup：格 n ≥ min_cell → 父级
# （局面×动作）→ 动作基准）逐档手排，不用 `_lookup_layer` 自证。
_S2_CELL_EST = dict(n=100, p_win=0.41, p_loss=0.52, p_time=0.07,
                    se_win=0.03, se_loss=0.03, r_win=1.95, r_loss=-1.05,
                    r_time=0.10)
_S2_PARENT_EST = dict(n=50, p_win=0.30, p_loss=0.60, p_time=0.10,
                      se_win=0.02, se_loss=0.02, r_win=1.90, r_loss=-1.02,
                      r_time=0.08)
_S2_ACTION_EST = dict(n=900, p_win=0.20, p_loss=0.70, p_time=0.10,
                      se_win=0.01, se_loss=0.01, r_win=1.80, r_loss=-1.00,
                      r_time=0.05)


def _s2_d40(layer: str, est: dict) -> dict:
    return d40_row(version="wald-v1", selected_layer=layer,
                   n_rows=int(est["n"]), cost_unit="R",
                   cost_source=COST_SOURCE_V2,
                   p_win=est["p_win"], p_loss=est["p_loss"],
                   p_time=est["p_time"], se_win=est["se_win"],
                   se_loss=est["se_loss"], r_win=est["r_win"],
                   r_loss=est["r_loss"], r_time=est["r_time"])


def _s2_layer_model(*, with_parent: bool) -> dict:
    """S2 的可辨认三档模型（T237-7）：格（above/high）n == min_cell、两个
    稀疏格（below/high、below/low）n=10；父级有无由 with_parent 切换。
    per_cell 行按真实 lookup 语义声明实际层，d40 取该层的值（与 model_v2
    的 wald 交叉核对一致）。"""

    def d40_for(feats: dict) -> dict:
        cell_layer = "cell" if feats["trend_sma200"] == "above" else \
            ("parent" if with_parent else "action")
        est = _S2_CELL_EST if cell_layer == "cell" else \
            (_S2_PARENT_EST if with_parent else _S2_ACTION_EST)
        return _s2_d40(cell_layer, est)

    per_cell = [
        per_cell_entry(situation="S1", action="A3", features=feats,
                       d40=d40_for(feats),
                       d61=d61_bound(cost_unit="R",
                                     cost_source=COST_SOURCE_V2))
        for feats in ({"trend_sma200": "above", "atr_pct_2000": "high"},
                      {"trend_sma200": "below", "atr_pct_2000": "high"},
                      {"trend_sma200": "below", "atr_pct_2000": "low"})
    ]
    sparse = {**_S2_ACTION_EST, "n": 10}
    return build_model_v2(
        card=CARD_ID, strategy_ref=V2_STRATEGY_REF,
        strategy_sha=V2_STRATEGY_SHA,
        symbols=["XAUUSD"], timeframe="H1",
        fit_window={"start": "2024-11-04T00:00:00",
                    "end": "2025-01-30T11:00:00"},
        purge_bars=26,
        data_sha256={"XAUUSD": "ab" * 32},
        cost_model_version=COST_MODEL_VERSION,
        bracket={"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 24},
        catalog={"version": "actions-v1", "tie_order": list(V1_TIE_ORDER),
                 "trade_key_rules": "tk-v1", "allowed": ["S1:A3"]},
        features={"names": list(FEATURE_NAMES),
                  "warmup_bars": WARMUP_END_BAR, "unavailable": "A0"},
        estimator={"name": "wald-v1", "lb_z": 1.0, "unit": "row",
                   "support": None, "per_cell": per_cell},
        cost={"unit": "R", "weighting": "row",
              "per_pair": {"S1|A3": cost_pair(c=0.05, n=100,
                                              source=COST_SOURCE_V2)}},
        support=None,
        prob_table={"schema_version": 1, "group_by": list(FEATURE_NAMES),
                    "prior_strength": 100, "min_cell": 100,
                    "base_rates": {"A3": dict(_S2_ACTION_EST)},
                    "parents": ([{"situation": "S1", "action": "A3",
                                  **_S2_PARENT_EST}] if with_parent else []),
                    "cells": [
                        {"situation": "S1", "action": "A3",
                         "features": {"trend_sma200": "above",
                                      "atr_pct_2000": "high"},
                         **_S2_CELL_EST},
                        {"situation": "S1", "action": "A3",
                         "features": {"trend_sma200": "below",
                                      "atr_pct_2000": "high"},
                         **sparse},
                        {"situation": "S1", "action": "A3",
                         "features": {"trend_sma200": "below",
                                      "atr_pct_2000": "low"},
                         **sparse}]},
    )


def _provider_with_buckets(bars: pd.DataFrame, *, overrides: dict):
    """缺省快照 + 指定 bar 的特征分档覆写（把触发压进指定格，可辨认）。"""
    base = default_feature_snapshot(bars, warmup_bars=WARMUP_END_BAR)
    sma, pct = list(base.sma), list(base.pct)
    for bar, (s, p) in overrides.items():
        sma[bar], pct[bar] = s, p
    snap = FeatureSnapshot(sma=tuple(sma), pct=tuple(pct),
                           fault_bars=frozenset())
    return lambda b, *, atr=None: snap


class TestT2377LayerFallbackAtEntry:
    """裁决第 13 项 S2：在策略决策入口构造可辨认的 cell/parent/action 三档，
    断言候选行与序列化后的 quote.layer——至少覆盖 n == min_cell、稀疏格回
    父层、父层缺席回动作层；预期取独立夹具与真实 lookup 顺序（tables.py 的
    ProbTable.lookup），不用 _lookup_layer 自证。"""

    def test_cell_at_min_n_and_sparse_cell_fall_through(self, bars):
        """model A（父级在场）：n == min_cell 的格返回 cell 层（含边界），
        稀疏格回父层——候选行与序列化 quote.layer 一致，行值取被命中层的
        手写估计。"""
        strategy = LevelDecisionV2P2V2().with_model_v2(
            _s2_layer_model(with_parent=True))
        provider = _provider_with_buckets(bars, overrides={
            2113: ("below", "high"),          # 稀疏格（below/high）→ 父层
        })
        run = strategy.generate_signals_v2(
            bars, {}, decision_start=bar_time(bars, 2099),
            feature_provider=provider)
        t_cell = table_at_bar(run, bars, 2200)      # above/high，n=100=min_cell
        t_parent = table_at_bar(run, bars, 2113)    # below/high 稀疏格
        assert t_cell.rows[0].quote.layer == "cell"
        assert t_cell.rows[0].quote.p_win == 0.41 and \
            t_cell.rows[0].quote.n_obs == 100
        assert t_parent.rows[0].quote.layer == "parent"
        assert t_parent.rows[0].quote.p_win == 0.30 and \
            t_parent.rows[0].quote.n_obs == 50
        assert table_to_jsonable(t_cell)["rows"][0]["quote"]["layer"] == "cell"
        assert (table_to_jsonable(t_parent)["rows"][0]["quote"]["layer"]
                == "parent"), "序列化后的 quote.layer 照录实际层"

    def test_parent_absent_falls_back_to_action_layer(self, bars):
        """model B（父级缺席）：稀疏格（below/low）越过父层回动作层——
        行值取动作基准的手写估计。"""
        strategy = LevelDecisionV2P2V2().with_model_v2(
            _s2_layer_model(with_parent=False))
        provider = _provider_with_buckets(bars, overrides={
            2162: ("below", "low"),           # 稀疏格（below/low）→ 动作层
        })
        run = strategy.generate_signals_v2(
            bars, {}, decision_start=bar_time(bars, 2099),
            feature_provider=provider)
        t_action = table_at_bar(run, bars, 2162)
        assert t_action.rows[0].quote.layer == "action"
        assert t_action.rows[0].quote.p_win == 0.20 and \
            t_action.rows[0].quote.n_obs == 900
        assert (table_to_jsonable(t_action)["rows"][0]["quote"]["layer"]
                == "action")


class TestT2377HoldingRootFaults:
    """裁决第 13 项 S3：持仓根（i <= held_until）与强制归零根（i ==
    forced_zero）调 `_decide_timepoint_at(…, holding=True)` 时传
    `fault=i in snap.fault_bars`——白名单内故障候选行记
    `A0_feature_unavailable`、无报价，最终行仍记 `A0_already_holding`，
    分母照计（T236-c 与 T78 都能信任候选行）。"""

    def test_holding_root_fault_row_marked_and_final_already_holding(
            self, v2_models, bars):
        """持仓根：基准甲在 2296 起持有 24 根（2296..2319），bar 2300 的
        触发落在持仓段内；注入故障后候选行记行级故障、不查表，最终行仍为
        A0_already_holding、分母照计，信号路径不变。"""
        run = replay(v2_models["jia"], bars, faults=frozenset({2300}))
        t = table_at_bar(run, bars, 2300)
        assert t.final_decision == "A0"
        assert t.final_reason == "A0_already_holding"
        assert t.in_denominator is True, "持仓时点照常入分母"
        for r in t.rows:
            if r.catalog_excluded:
                continue
            assert r.candidate_reason == "A0_feature_unavailable", \
                "白名单内故障候选行须记行级特征故障（第六份裁决①）"
            assert r.quote.lower_net is None and r.quote.p_win is None, \
                "故障行无报价（不查表）"
            assert r.gate_evaluated is False
        segs = signal_segments([int(v) for v in run.signals.tolist()])
        assert [(s["start_bar"], s["end_bar"], s["value"]) for s in segs] == [
            (2113, 2136, -1), (2162, 2185, -1), (2200, 2223, -1),
            (2296, 2319, -1)], "持仓根的故障不改变信号路径"
        counts = run.counts
        assert counts["reason_counts"].get("A0_already_holding") == 2, \
            "2300/2301 两个持仓根时点照计 A0_already_holding 分母"

    def test_forced_zero_root_fault_row_marked(self, v2_models, bars):
        """强制归零根：K=4 的同卡子类——2296 入场持有 2296..2299、bar 2300
        为本段终止根（新触发按持仓忽略）；注入故障后行级照记、最终仍
        A0_already_holding。"""
        model = dict(v2_models["jia"])
        model["bracket"] = {"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 4}

        class ShortHorizonV2(LevelDecisionV2P2V2):
            HORIZON_BARS = 4

        model["strategy_ref"] = ("tests.test_t237_4_acceptance:"
                                 "ShortHorizonV2")   # 子类身份随类名（用例 6(d) 同核）

        base = default_feature_snapshot(bars, warmup_bars=WARMUP_END_BAR)
        snap = replace(base, fault_bars=frozenset({2300}))
        run = ShortHorizonV2().with_model_v2(model).generate_signals_v2(
            bars, {}, feature_provider=lambda b, *, atr=None: snap)
        t = table_at_bar(run, bars, 2300)
        assert t.final_decision == "A0"
        assert t.final_reason == "A0_already_holding"
        assert t.in_denominator is True
        for r in t.rows:
            if not r.catalog_excluded:
                assert r.candidate_reason == "A0_feature_unavailable"
                assert r.quote.lower_net is None and r.quote.p_win is None
        assert run.counts["reason_counts"].get("A0_already_holding") == 1, \
            "唯一带触发的归零根（2300）照计入分母"


class TestT2377InterfaceContract:
    """裁决第 13 项 S5：恒抛的 `with_model`（v1 装载名）返回注解改为
    typing.NoReturn——装载入口的类型契约；显式拒绝保留。"""

    def test_with_model_return_annotation_is_noreturn(self):
        hints = typing.get_type_hints(LevelDecisionV2.with_model)
        assert hints["return"] is typing.NoReturn, \
            "with_model 恒抛，返回注解须为 typing.NoReturn"
        with pytest.raises(ValueError):
            LevelDecisionV2P2V2().with_model({})
