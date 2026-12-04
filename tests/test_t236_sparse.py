"""T236-c：稀疏格计划行、机会 ID 联结与 `d61.frozen` 白名单的定点测试。

被测对象是本分支新增的参考实现 `scripts/research/t236/sparse.py`（生产端在
`src/mt5quant/prob/` 的落点按 D45 归主会话，见接口文档）。验收口径（codex
2026-12-02 并行开工裁决的 T236-c 行）：
- 验 `N∈{1,2,99,100}×H` 边界；
- 按信号根 UTC 开盘日事前建计划行，核日期到 ordinal、缺失语义（计划行有、
  结局无 / 结局有、计划行无 / 同日多信号）、毛 R、同机会日等权成本分子分母
  （同一机会日内的信号共享同一份成本分母，不按信号数放大）；
- 机会 ID `opp:tk-v1:<SHA-256>`：规范化规则逐字写死并有手算向量，生产端与
  读端同一函数，旧可读串原样保留、跨版联结凭完整键；
- `d61.frozen` 按版本白名单：非法条目拒绝，双路径复得同一定向下界；带四键的两条
  路径上位等之后还核复得值不高于支持契约的 `max(b_o)`（2026-12-04 同步上界）；
- 支持契约的形状与严格递增：冻结门与直存门共用一份契约校验，坏契约统一受控
  `ValueError`；拒因里的闭区间按下端在前书写、越界字段点名（2026-12-04 第五批 Q2 (ii)(iv)）；
- 研究端 `PlanBook`／`check_support` 走同一份契约校验：坏契约受控 `ValueError`、显式传入的键值对
  迭代器不洗成 Mapping；契约端点出口归一为内建 float，整数端点拒因点名「超出研究端整数区间」
  （2026-12-04 第六批 Q2）。
全部只用定点小样例（隔离合成输入；不读行情、不连终端、不联网）。
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import math
import struct
import sys
from array import array
from collections import OrderedDict, UserDict, deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType

import pytest

from tests.opp_id_vectors import check_vectors, load_vectors, outcome

ROOT = Path(__file__).resolve().parents[1]
_SPARSE_PATH = ROOT / "scripts" / "research" / "t236" / "sparse.py"

_spec = importlib.util.spec_from_file_location("t236c_sparse", _SPARSE_PATH)
sp = importlib.util.module_from_spec(_spec)
sys.modules["t236c_sparse"] = sp
_spec.loader.exec_module(sp)


# --------------------------------------------------------------- 手算向量

# 15 个经规范化的 trade_key 字段（向量 1；全 ASCII）。规范化规则见接口文档：
# 两个时间字段统一 UTC `Z` 串；数值型 sl_rule/tp_rule 归一为 float 且正负零
# 统一写 0.0；键序 = 规范 JSON 字节序（sort_keys）；UTF-8、紧凑分隔符。
BASE_FIELDS = {
    "symbol": "XAUUSD",
    "card_version": "P001-v1",
    "timepoint_utc": "2026-12-01T13:00:00Z",
    "side": 1,
    "entry_kind": "market_next_open",
    "entry_rule_hash": "er:v1:market_next_open",
    "entry_policy_hash": "ep:h-0001",
    "atr_ref_bar_time": "2026-12-01T12:00:00Z",
    "sl_rule": 1.0,
    "tp_rule": 2.0,
    "horizon_bars": 24,
    "expiry_rule": "signal_flat_at_k",
    "cancel_rule": "none",
    "gap_rule": "skip_gap_open",
    "reentry_rule": "after_signal_change",
}

# 向量 1 的规范化串（逐字节）与 SHA-256（独立复算过，任何 SHA-256 工具可核）。
CANON1 = (
    '{"atr_ref_bar_time":"2026-12-01T12:00:00Z","cancel_rule":"none",'
    '"card_version":"P001-v1","entry_kind":"market_next_open",'
    '"entry_policy_hash":"ep:h-0001","entry_rule_hash":"er:v1:market_next_open",'
    '"expiry_rule":"signal_flat_at_k","gap_rule":"skip_gap_open",'
    '"horizon_bars":24,"reentry_rule":"after_signal_change","side":1,'
    '"sl_rule":1.0,"symbol":"XAUUSD","timepoint_utc":"2026-12-01T13:00:00Z",'
    '"tp_rule":2.0}'
)
ID1 = "opp:tk-v1:118fb15cb245820f1ecfae9cc02bda2281c60cd86e387f1a8c32e712f14df571"

# 向量 2：仅 entry_rule_hash 换成含非 ASCII 的串（钉 ensure_ascii=False 的
# UTF-8 编码；若实现改成 ensure_ascii=True，此哈希即失配）。
FIELDS_UNICODE = dict(BASE_FIELDS, entry_rule_hash="er:v1:待入场-回踩0.25ATR")
CANON_UNICODE = (
    '{"atr_ref_bar_time":"2026-12-01T12:00:00Z","cancel_rule":"none",'
    '"card_version":"P001-v1","entry_kind":"market_next_open",'
    '"entry_policy_hash":"ep:h-0001",'
    '"entry_rule_hash":"er:v1:待入场-回踩0.25ATR",'
    '"expiry_rule":"signal_flat_at_k","gap_rule":"skip_gap_open",'
    '"horizon_bars":24,"reentry_rule":"after_signal_change","side":1,'
    '"sl_rule":1.0,"symbol":"XAUUSD","timepoint_utc":"2026-12-01T13:00:00Z",'
    '"tp_rule":2.0}'
)
ID_UNICODE = "opp:tk-v1:dad6e5b49c427bc28be1d07244da7e700390d1e1bff5485e3f287091a808e925"


def _day(i: int) -> str:
    """从 2027-01-04 起第 i 天的 ISO 日期串（合成日历，含周末——合成条件
    不做真实交易日历过滤，见接口文档）。"""
    return (date(2027, 1, 4) + timedelta(days=i)).isoformat()


def _register_cell_days(book, n: int, *, situation="S1", action="A1",
                        feature="f0", start: int = 0):
    for i in range(n):
        book.register(_day(start + i) + "T13:00:00Z",
                      situation=situation, action=action, feature=feature)


# --------------------------------------------------------------- A. N×H 边界

def test_sparse_conditions_grid_is_exactly_n_times_h():
    conds = sp.sparse_conditions()
    assert len(conds) == 16
    assert tuple(dict.fromkeys(c.planned_days for c in conds)) \
        == sp.SPARSE_PLANNED_DAYS
    assert tuple(dict.fromkeys(c.hetero for c in conds)) == sp.HETERO_PARAMS
    # 确定性：两次调用逐项相等（顺序稳定，可作矩阵行清单）
    assert conds == sp.sparse_conditions()


def test_sparse_planned_days_rejects_non_boundary_values():
    for n in sp.SPARSE_PLANNED_DAYS:
        assert sp.validate_sparse_planned_days(n) == n
    for bad in (0, 3, 98, 101, -1, True):
        with pytest.raises(ValueError):
            sp.validate_sparse_planned_days(bad)


def test_hetero_param_rejects_unknown_values():
    for h in sp.HETERO_PARAMS:
        assert sp.validate_hetero(h) == h
    for bad in ("HOM", 50, "4", True, None):
        with pytest.raises(ValueError):
            sp.validate_hetero(bad)


def test_condition_book_constructs_exactly_n_distinct_planned_days():
    for n in sp.SPARSE_PLANNED_DAYS:
        cond = next(c for c in sp.sparse_conditions() if c.planned_days == n)
        book = sp.build_condition_book(cond, start_day_id=_day(0))
        rows = book.rows()
        assert len(rows) == n
        days = {r.day_id for r in rows}
        assert len(days) == n
        counts = book.counts(situation="S1", action="A1", feature="f0")
        assert counts.planned_days == n
        finalized = book.finalize()
        assert len({row["day_id"] for row in finalized}) == n


def test_expected_layer_boundary_99_vs_100_and_none():
    # 99 个可见计划日：cell/parent（同格行）都不足 100 → action 池；
    # 100 个可见计划日 → cell（骑在冻结阈值上，稀疏区间的上边界）；
    # 池可见 0（全缺失）→ none。
    full = sp.PlanBook()
    _register_cell_days(full, 100)
    for i in range(100):
        full.settle(i, "win", 1.0)
    assert full.expected_layer(situation="S1", action="A1", feature="f0") \
        == "cell"
    sparse99 = sp.PlanBook()
    _register_cell_days(sparse99, 99)
    for i in range(99):
        sparse99.settle(i, "win", 1.0)
    assert sparse99.expected_layer(situation="S1", action="A1",
                                   feature="f0") == "action"
    empty = sp.PlanBook()
    _register_cell_days(empty, 2)
    assert empty.expected_layer(situation="S1", action="A1",
                                feature="f0") == "none"


def test_expected_layer_missing_day_drops_cell_to_parent():
    # 缺一日把目标格可见日数从 100 压到 99：cell 层让位给父层
    # （父层 = f0∪f1 ≥ 100 可见日接住）；f1 格自身 150 可见日仍是 cell。
    book = sp.PlanBook()
    _register_cell_days(book, 100, feature="f0")
    _register_cell_days(book, 150, feature="f1", start=200)
    for i in range(1, 100):
        book.settle(i, "win", 1.0)
    for i in range(100, 250):
        book.settle(i, "time", 0.0)
    book.settle_missing(0, "purge")
    counts = book.counts(situation="S1", action="A1", feature="f0")
    assert (counts.planned_days, counts.visible_days, counts.missing_count) \
        == (100, 99, 1)
    assert book.expected_layer(situation="S1", action="A1", feature="f0") \
        == "parent"
    assert book.expected_layer(situation="S1", action="A1", feature="f1") \
        == "cell"


# --------------------------------------------------------------- B. 日期到 ordinal

def test_utc_open_date_and_ordinal_hand_example_from_ruling():
    # 12-01 T237 待定问题裁决第 12 项的手例：2026-12-02T03:00:00+05:00
    # → 外部 2026-12-01、核内 739951。
    assert sp.utc_open_date("2026-12-02T03:00:00+05:00") == "2026-12-01"
    assert sp.day_ordinal("2026-12-01") == 739951
    assert sp.date_from_ordinal(739951) == "2026-12-01"
    # tz-aware datetime 输入同一结果；UTC 零点取当日。
    dt = datetime(2026, 12, 2, 3, 0, tzinfo=timezone(timedelta(hours=5)))
    assert sp.utc_open_date(dt) == "2026-12-01"
    assert sp.utc_open_date("2026-12-01T00:00:00Z") == "2026-12-01"
    # 往返：date_from_ordinal(day_ordinal(d)) == d（定点样例）。
    for d in ("2026-12-01", "2027-01-04", "2020-05-01"):
        assert sp.date_from_ordinal(sp.day_ordinal(d)) == d


def test_utc_open_date_rejects_naive_and_malformed():
    for bad in ("2026-12-01T13:00:00", datetime(2026, 12, 1, 13, 0),
                "2026-13-01", "20261201", 42, "not-a-time", ""):
        with pytest.raises(ValueError):
            sp.utc_open_date(bad)
    with pytest.raises(ValueError):
        sp.day_ordinal("2026-12-1")


def test_day_id_follows_signal_root_not_later_events():
    # 信号根 2026-12-01T23:00:00Z，决策/成交跨到 12-02：跨 UTC 日必须被认出，
    # day_id 仍取信号根开盘日（裁决第 12 项的误取日期回归探测）。
    signal = "2026-12-01T23:00:00Z"
    decision = "2026-12-02T00:30:00Z"
    assert sp.signal_event_crosses_utc_day(signal, decision) is True
    assert sp.signal_event_crosses_utc_day(signal, "2026-12-01T23:30:00Z") \
        is False
    book = sp.PlanBook()
    rid = book.register(signal, situation="S1", action="A1", feature="f0")
    assert book.rows()[rid].day_id == "2026-12-01"
    assert book.rows()[rid].day_ordinal == sp.day_ordinal("2026-12-01")


# --------------------------------------------------------------- C. 计划行与缺失语义

def test_plan_rows_persist_without_settlement_as_missing():
    book = sp.PlanBook()
    r0 = book.register("2027-01-04T13:00:00Z", situation="S1", action="A1",
                       feature="f0")
    r1 = book.register("2027-01-05T13:00:00Z", situation="S1", action="A1",
                       feature="f0")
    # 不结算直接 finalize：行保留、(outcome, gross_r) = (None, None)，
    # 日计入计划、不计入可见——缺失标记不删行（T236-a §6.1 P3）。
    finalized = book.finalize()
    assert len(finalized) == 2
    assert all(row["outcome"] is None and row["gross_r"] is None
               for row in finalized)
    counts = book.counts(situation="S1", action="A1", feature="f0")
    assert (counts.row_count, counts.planned_days, counts.visible_days,
            counts.missing_count) == (2, 2, 0, 2)
    rows = book.rows()
    assert rows[r0].settled is False and rows[r1].settled is False
    # 显式缺失标记须用已签原因词表。
    with pytest.raises(ValueError):
        book.settle_missing(r0, "lost_in_transit")
    book.settle_missing(r0, "purge")
    assert book.rows()[r0].missing_reason == "purge"
    assert book.finalize()[0]["outcome"] is None


def test_settlement_without_plan_row_rejected_and_audited():
    book = sp.PlanBook()
    _register_cell_days(book, 2)                     # 2027-01-04/05
    with pytest.raises(IndexError):
        book.settle(99, "win", 1.0)
    # 结局有、计划行无：审计函数认出无计划行的结算键——不得入样本、不得事后建行。
    foreign = [("2027-03-01", "S1", "A1", "f0")]
    violators = sp.audit_settlement_keys_against_plan(book, foreign)
    assert violators == tuple(foreign)
    known = [(_day(0), "S1", "A1", "f0"), (_day(1), "S1", "A1", "f0")]
    assert sp.audit_settlement_keys_against_plan(book, known) == ()
    assert len(book.rows()) == 2                     # 审计不产生事后行
    with pytest.raises(TypeError):
        sp.audit_settlement_keys_against_plan(book, [("2027-03-01", "S1", "A1")])


def test_settlement_validation_and_single_use():
    book = sp.PlanBook()
    rid = book.register("2027-01-04T13:00:00Z", situation="S1", action="A1",
                        feature="f0")
    book.settle(rid, "win", 1.0)
    with pytest.raises(ValueError):                  # 一次触发只结算一次
        book.settle(rid, "loss", -1.0)
    rid2 = book.register("2027-01-05T13:00:00Z", situation="S1", action="A1",
                         feature="f0")
    for outcome, gross in (("scratch", 1.0), ("WIN", 1.0), ("win", float("nan")),
                           ("win", "1.0"), ("win", True)):
        with pytest.raises(ValueError):
            book.settle(rid2, outcome, gross)
    rid3 = book.register("2027-01-06T13:00:00Z", situation="S1", action="A1",
                         feature="f0")
    book.settle_missing(rid3, "end_of_data")
    with pytest.raises(ValueError):                  # 缺失行不得再结算
        book.settle(rid3, "win", 1.0)


def test_same_day_multiple_signals_share_one_planned_day():
    book = sp.PlanBook()
    same = _day(0)
    book.register(same + "T13:00:00Z", situation="S1", action="A1",
                  feature="f0")
    book.register(same + "T14:00:00Z", situation="S1", action="A2",
                  feature="f0")
    book.register(_day(1) + "T13:00:00Z", situation="S1", action="A1",
                  feature="f0")
    book.settle(0, "win", 2.0)
    book.settle(1, "loss", -1.0)
    book.settle(2, "time", 0.0)
    # 同日多信号：各记一行，日只计一个计划日（核按全局 day_id 聚合）。
    counts_a1 = book.counts(situation="S1", action="A1", feature="f0")
    counts_a2 = book.counts(situation="S1", action="A2", feature="f0")
    assert counts_a1.row_count == 2 and counts_a2.row_count == 1
    finalized = book.finalize()
    assert {row["day_id"] for row in finalized} \
        == {sp.day_ordinal(same), sp.day_ordinal(_day(1))}
    assert len([r for r in finalized if r["day_id"] == sp.day_ordinal(same)]) == 2
    assert counts_a1.visible_days == 2               # 两天各有一个可见行
    assert counts_a1.outcome_counts == (1, 0, 1)     # A1 格可见：win + time


def test_conflicting_feature_same_cell_day_rejected():
    book = sp.PlanBook()
    book.register(_day(0) + "T13:00:00Z", situation="S1", action="A1",
                  feature="f0")
    # 同（局面, 动作, 日）特征冲突：核的聚合前置规则（冲突即拒，不静默合并）。
    with pytest.raises(ValueError):
        book.register(_day(0) + "T14:00:00Z", situation="S1", action="A1",
                      feature="f1")
    # 同特征同日多信号不冲突（多行共用同日）。
    book.register(_day(0) + "T15:00:00Z", situation="S1", action="A1",
                  feature="f0")
    assert len(book.rows()) == 2
    with pytest.raises(ValueError):                  # 词表外的局面/动作/特征
        book.register(_day(1) + "T13:00:00Z", situation="S3", action="A1",
                      feature="f0")
    with pytest.raises(ValueError):
        book.register(_day(1) + "T13:00:00Z", situation="S1", action="A5",
                      feature="f0")
    with pytest.raises(ValueError):
        book.register(_day(1) + "T13:00:00Z", situation="S1", action="A1",
                      feature="f9")


# --------------------------------------------------------------- D. 毛 R

def test_gross_r_reconciliation_hand_example():
    # S3 对账式：扣费前毛利 = gross + slippage_cost + spread_cost（引擎的
    # gross 已含点差与滑点）；毛 R = 扣费前毛利 ÷ 初始风险金额；
    # 引擎净额 = gross − commission + swap。
    gross_r, net_r = sp.gross_r_from_engine_trade(
        gross=-90.0, slippage_cost=-5.0, spread_cost=-5.0,
        commission=10.0, swap=2.0, initial_risk=100.0)
    assert gross_r == -1.0                           # (−90−5−5)/100
    assert net_r == -0.98                            # (−90−10+2)/100
    assert sp.gross_r_exact(-100.0, 100.0) == -1.0
    assert sp.gross_r_exact(0.0, 250.0) == 0.0


def test_gross_r_rejects_bad_risk_and_nonfinite():
    for risk in (0.0, -1.0, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            sp.gross_r_exact(10.0, risk)
    with pytest.raises(ValueError):
        sp.gross_r_exact(float("nan"), 100.0)
    with pytest.raises(ValueError):
        sp.gross_r_from_engine_trade(gross=float("inf"), slippage_cost=0.0,
                                     spread_cost=0.0, commission=0.0,
                                     swap=0.0, initial_risk=100.0)


def test_visible_gross_r_support_boundary_inclusive_stop_no_clip():
    support = dict(sp.DEFAULT_SUPPORT)
    # 边界含端点（核为闭区间）。
    for outcome, value in (("win", 4.0), ("loss", -2.0), ("time", -1.0),
                           ("win", 0.0), ("time", 1.0)):
        sp.check_support(outcome, value, support)    # 不抛即过
    for outcome, value in (("win", 4.5), ("loss", -2.5), ("time", 1.5),
                           ("loss", 0.5)):
        with pytest.raises(ValueError) as ei:
            sp.check_support(outcome, value, support)
        assert repr(value) in str(ei.value)          # 保留原值、不裁剪
    with pytest.raises(ValueError):
        sp.check_support("scratch", 0.0, support)
    # 逐格支持契约随书注入：越界结算在结算处即停。
    book = sp.PlanBook()
    rid = book.register("2027-01-04T13:00:00Z", situation="S1", action="A1",
                        feature="f0")
    with pytest.raises(ValueError):
        book.settle(rid, "win", 5.0)
    assert book.rows()[rid].settled is False         # 拒绝后行保持未结算
    with pytest.raises(ValueError):                  # 支持契约必须三结局齐
        sp.PlanBook(support={"win": (0.0, 4.0)})


# --------------------------------------------------------------- E. 成本分子分母

def test_day_equal_weight_cost_numerator_denominator_hand_example():
    # 机会日 D1 有 3 个信号（各 .05R）、D2 有 1 个信号（.07R）：分子 =
    # 逐日平均成本之和 = .05 + .07 = .12R，分母 = 2 个 UTC 日，c = .06R。
    # 按行平均（.055R）是错误口径——同日信号不得放大分母。
    costs = {_day(0): [0.05, 0.05, 0.05], _day(1): [0.07]}
    result = sp.day_equal_weight_cost(costs)
    assert result.denominator == 2
    assert result.numerator == pytest.approx(0.12, abs=1e-12)
    assert result.c == pytest.approx(0.06, abs=1e-12)
    assert result.day_ids == (_day(0), _day(1))
    assert result.per_day_means[0] == pytest.approx(0.05, abs=1e-12)
    row_weighted = math.fsum(costs[_day(0)] + costs[_day(1)]) / 4
    assert abs(result.c - row_weighted) > 1e-3       # 日权 ≠ 行权
    assert result.c == pytest.approx(result.numerator / result.denominator)


def test_day_equal_weight_cost_single_day_and_day_mean():
    result = sp.day_equal_weight_cost({_day(0): [0.02, 0.06]})
    assert result.denominator == 1
    assert result.numerator == pytest.approx(0.04, abs=1e-12)
    assert result.c == pytest.approx(0.04, abs=1e-12)
    assert result.per_day_means == (pytest.approx(0.04, abs=1e-12),)
    # 同一机会日多信号共享同一份分母：加一个信号不改分母，只改该日均值。
    wider = sp.day_equal_weight_cost({_day(0): [0.02, 0.06, 0.04]})
    assert wider.denominator == 1
    assert wider.numerator == pytest.approx(0.04, abs=1e-12)


def test_day_equal_weight_cost_rejects_empty_and_bad_values():
    with pytest.raises(ValueError):
        sp.day_equal_weight_cost({})
    with pytest.raises(ValueError):
        sp.day_equal_weight_cost({_day(0): []})
    for bad in ({_day(0): [-0.01]}, {_day(0): [float("nan")]},
                {_day(0): [True]}, {_day(0): ["0.05"]},
                {"2027/01/04": [0.05]}, {_day(0) + "T13:00:00Z": [0.05]}):
        with pytest.raises(ValueError):
            sp.day_equal_weight_cost(bad)


def test_denominator_id_binds_exact_day_set():
    days = [_day(0), _day(1)]
    a = sp.denominator_id_for_days(days)
    b = sp.denominator_id_for_days(list(reversed(days)))
    assert a == b                                    # 集合同序不敏感
    assert a.startswith("d61c-days-v1:")
    assert a != sp.denominator_id_for_days(days + [_day(2)])
    assert a != sp.denominator_id_for_days([_day(0)])
    with pytest.raises(ValueError):
        sp.denominator_id_for_days(["2027/01/04"])
    # 计价层 denominator_id 与机会日集合可复算对上（裁决第 4 项）。
    result = sp.day_equal_weight_cost({_day(0): [0.05], _day(1): [0.07]})
    assert sp.denominator_id_for_days(result.day_ids) == a


# --------------------------------------------------------------- F. 机会 ID

def test_opportunity_id_v1_hand_vector():
    canon = sp.canonical_trade_key_fields(BASE_FIELDS)
    assert json.dumps(canon, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False) == CANON1
    assert sp.opportunity_id_v1(BASE_FIELDS) == ID1
    # 向量 2（非 ASCII，钉 UTF-8 / ensure_ascii=False）。
    canon_u = sp.canonical_trade_key_fields(FIELDS_UNICODE)
    assert json.dumps(canon_u, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False) == CANON_UNICODE
    assert sp.opportunity_id_v1(FIELDS_UNICODE) == ID_UNICODE


def test_opportunity_id_normalization_equivalences():
    # 键插入序不影响（编码按字节序）；int 归一为 float；带偏移时间与 aware
    # datetime 折叠为同一 UTC Z 串。
    reordered = {k: BASE_FIELDS[k] for k in reversed(list(BASE_FIELDS))}
    int_rule = dict(BASE_FIELDS, tp_rule=2)
    offset_time = dict(BASE_FIELDS,
                       timepoint_utc="2026-12-01T08:00:00-05:00",
                       atr_ref_bar_time="2026-12-01T07:00:00-05:00")
    aware = dict(BASE_FIELDS,
                 timepoint_utc=datetime(2026, 12, 1, 13, 0,
                                        tzinfo=timezone.utc))
    for variant in (reordered, int_rule, offset_time, aware):
        assert sp.opportunity_id_v1(variant) == ID1
    # 数值型规则的正负零统一写 0.0：+0.0 / −0.0 / int 0 同键。
    base_zero = dict(BASE_FIELDS, sl_rule=0.0)
    for zero_variant in (dict(BASE_FIELDS, sl_rule=-0.0),
                         dict(BASE_FIELDS, sl_rule=0)):
        assert sp.opportunity_id_v1(zero_variant) \
            == sp.opportunity_id_v1(base_zero)
        assert sp.opportunity_id_v1(zero_variant) \
            != sp.opportunity_id_v1(BASE_FIELDS)


def test_opportunity_id_rejects_incomplete_or_illtyped_fields():
    missing = dict(BASE_FIELDS)
    del missing["symbol"]
    with pytest.raises(ValueError):
        sp.canonical_trade_key_fields(missing)
    for bad in (
        dict(BASE_FIELDS, extra="x"),                # 多余字段
        dict(BASE_FIELDS, side=True),                # bool 顶替 int
        dict(BASE_FIELDS, side=0),                   # 方向只 +1/−1
        dict(BASE_FIELDS, sl_rule=True),             # bool 顶替数
        dict(BASE_FIELDS, sl_rule=float("nan")),     # 非有限数
        dict(BASE_FIELDS, timepoint_utc="2026-12-01T13:00:00"),  # 无偏移
        dict(BASE_FIELDS, symbol=""),                # 空串
        dict(BASE_FIELDS, horizon_bars=True),
        dict(BASE_FIELDS, horizon_bars=0),
        dict(BASE_FIELDS, entry_kind="limit"),       # 词表外入场种类
        dict(BASE_FIELDS, entry_policy_hash=None),   # 无缺失编码：缺一即拒
    ):
        with pytest.raises(ValueError):
            sp.canonical_trade_key_fields(bad)


def test_verify_same_function_produces_and_checks():
    # 生产端与读端一致：verify 与 produce 走同一规范化与同一哈希。
    sp.verify_opportunity_id(ID1, BASE_FIELDS)       # 不抛即过
    sp.verify_opportunity_id(sp.opportunity_id_v1(FIELDS_UNICODE),
                             FIELDS_UNICODE)
    with pytest.raises(ValueError):
        sp.verify_opportunity_id(ID1, dict(BASE_FIELDS, horizon_bars=25))
    with pytest.raises(ValueError):
        sp.verify_opportunity_id("opp:tk-v1:short", BASE_FIELDS)
    with pytest.raises(ValueError):
        sp.verify_opportunity_id(ID_UNICODE, BASE_FIELDS)


def test_legacy_readable_string_identified_and_preserved():
    legacy = "S1/A3/2026-12-01T13Z/XAUUSD"
    kind, kept = sp.classify_opportunity_id(legacy)
    assert kind == "legacy" and kept == legacy       # 原样保留
    assert kept.startswith("opp:") is False          # 不混入 v1 键空间
    kind_v1, hexpart = sp.classify_opportunity_id(ID1)
    assert kind_v1 == "v1"
    assert hexpart == ID1.split(":", 2)[2]
    assert len(hexpart) == 64
    with pytest.raises(TypeError):
        sp.classify_opportunity_id(42)


def test_malformed_opp_prefixed_strings_rejected():
    hex64 = "a" * 64
    for bad in ("opp:tk-v2:" + hex64,                # 未知版本
                "opp:tk-v1:" + "a" * 63,             # 短哈希
                "opp:tk-v1:" + "g" * 64,             # 非 hex
                "opp:tk-v1:" + hex64.upper(),        # 大写不接受（冻结小写）
                "opp:", "opp:tk-v1:", "OPP:tk-v1:" + hex64):
        with pytest.raises(ValueError):
            sp.classify_opportunity_id(bad)


def test_classify_rejects_trailing_whitespace_after_hash():
    # 规格审 §6 N1：合法 v1 机会 ID 尾随任意空白都须落进上面同一畸形拒绝
    # 分支（同型：ValueError）——`$` 锚在尾换行前也匹配，不得漏判成 v1。
    assert sp.classify_opportunity_id(ID1) == ("v1", ID1.split(":", 2)[2])
    for bad in (ID1 + "\n", ID1 + "\r\n", ID1 + " ", ID1 + "\t"):
        with pytest.raises(ValueError):
            sp.classify_opportunity_id(bad)


def test_cross_version_join_requires_complete_key():
    legacy_id = "S1/A3/2026-12-01T13Z/XAUUSD"
    bridge = sp.bridge_legacy_to_v1([(legacy_id, BASE_FIELDS)])
    assert bridge[legacy_id] == ID1
    # 凭完整键联结：同一完整键可从桥两端复得同一 ID。
    assert sp.join_by_full_key(bridge, BASE_FIELDS) == ID1
    assert sp.join_by_full_key(bridge, dict(BASE_FIELDS, sl_rule=1)) == ID1
    # 前缀/可读片段不得联结：字段子集一律拒绝。
    partial = {k: BASE_FIELDS[k] for k in ("symbol", "timepoint_utc")}
    with pytest.raises(ValueError):
        sp.join_by_full_key(bridge, partial)
    with pytest.raises(ValueError):
        sp.join_by_full_key({}, BASE_FIELDS)
    # 桥的键必须是旧可读串；重复旧 ID 绑不同完整键 → 拒绝。
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([(ID1, BASE_FIELDS)])
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([(legacy_id, BASE_FIELDS),
                                (legacy_id, dict(BASE_FIELDS, symbol="EURUSD"))])


def test_bridge_rejects_empty_or_blank_legacy_ids():
    # 规格审 §6 N2：建桥旧 ID 侧最低格式闸——空串/纯空白一律拒绝
    # （与「同一旧 ID 绑两键」同型：ValueError）；非空白的带空白旧串按
    # 裁决第 9 项原样保留、不规范化。
    for bad in ("", "   ", "\n", "\t \n"):
        with pytest.raises(ValueError):
            sp.bridge_legacy_to_v1([(bad, BASE_FIELDS)])
    padded = "  legacy-x  "
    bridge = sp.bridge_legacy_to_v1([(padded, BASE_FIELDS)])
    assert list(bridge) == [padded]                  # 原样保留：键不做规范化
    assert bridge[padded] == ID1


# ------------------------------------------------- F2. 真实旧模板（D127 S1）

# 真实旧写端模板（main `level_decision_v2.py:852-853` 的
# f"opp:{tk.card_version}:{tk.timepoint_utc}:{quote.action}"）的合成样例。
# card_version 是卡级常量（非空 str，实际形如 P001-v1）；timepoint_utc 经
# `_normalize_timepoint` 规范化为 'YYYY-MM-DDTHH:MM:SS[.ffffff]Z'；动作名
# ∈ v1/v2 生产动作目录 A1–A4（level_decision_v2.V2_ALL_ACTIONS）。
REAL_LEGACY_A = "opp:P001-v1:2026-12-01T13:00:00Z:A1"      # 对应 BASE_FIELDS
REAL_LEGACY_NONASCII = "opp:卡-P002:2026-12-03T09:00:00.500000Z:A3"


def test_real_legacy_template_recognized_and_bad_variants_rejected():
    # D127 四：主线策略真实写出的旧 ID 也以 opp: 开头，历史读入口须按已知
    # 旧记录格式识别、原串保留；opp: 前缀但两边都不匹配的串一律拒绝，
    # 不能解析失败就降级为旧串。
    kind, kept = sp.classify_opportunity_id(REAL_LEGACY_A)
    assert kind == "legacy" and kept == REAL_LEGACY_A    # 原样保留
    triple = sp.parse_legacy_opportunity_id(REAL_LEGACY_A)
    assert triple == ("P001-v1", "2026-12-01T13:00:00Z", "A1")
    # 非 ASCII 卡版本：Unicode 原形保留，不做 NFC/转写/裁剪（裁决六.1）。
    kind2, kept2 = sp.classify_opportunity_id(REAL_LEGACY_NONASCII)
    assert kind2 == "legacy" and kept2 == REAL_LEGACY_NONASCII
    assert sp.parse_legacy_opportunity_id(REAL_LEGACY_NONASCII) \
        == ("卡-P002", "2026-12-03T09:00:00.500000Z", "A3")
    # 既有处置不回归：严格 v1 判 v1；非 opp: 旧串照旧 legacy。
    assert sp.classify_opportunity_id(ID1)[0] == "v1"
    readable = "S1/A3/2026-12-01T13Z/XAUUSD"
    assert sp.classify_opportunity_id(readable) == ("legacy", readable)
    # 拒绝面（不是 legacy，fail-closed）：坏哈希、尾随换行/空白、大小写
    # 变体、未知 tk 版本、v1 后多字段、错分隔符、格式不合旧模板的串。
    hex64 = "b" * 64
    for bad in (
        "opp:tk-v1:" + hex64 + "\n",               # v1 + 尾随换行
        "opp:tk-v1:" + hex64 + " ",                # v1 + 尾随空格
        "opp:tk-v1:" + hex64.upper(),              # 大写哈希
        "opp:tk-v1:" + "g" * 64,                   # 非 hex
        "opp:tk-v2:" + hex64,                      # 未知 tk 版本（v1 形）
        "opp:tk-v9:2026-12-01T13:00:00Z:A1",       # 未知 tk 版本借旧模板形
        "opp:TK-V1:2026-12-01T13:00:00Z:A1",       # tk 命名空间大小写变体
        "opp:tk-v1:2026-12-01T13:00:00Z:A1",       # tk-v1 前缀但哈希段非 64hex
        "opp:tk-v1:" + hex64 + ":A1",              # v1 后多字段
        REAL_LEGACY_A + "\n",                      # 真实模板 + 尾随换行
        REAL_LEGACY_A + "\t",                      # 真实模板 + 尾随制表
        "opp:P001-v1:2026-12-01T13:00:00Z:a1",     # 动作小写变体
        "opp:P001-v1:2026-12-01T13:00:00Z:A5",     # 目录外动作
        "opp:P001-v1:2026-12-01T13:00:00.5Z:A1",   # 亚秒须恰 6 位
        "opp:P001-v1:2026-13-01T13:00:00Z:A1",     # 非法月（往返不一致）
        "opp:P001-v1:2026-12-01T25:00:00Z:A1",     # 非法时
        "opp::2026-12-01T13:00:00Z:A1",            # 空卡版本
        "opp:P001-v1:2026-12-01T13:00:00Z:",       # 空动作段
        "opp:P001-v1:2026-12-01T13:00:00Z",        # 缺动作段
        "OPP:P001-v1:2026-12-01T13:00:00Z:A1",     # 前缀大小写变体
        "opp:P001-v1：2026-12-01T13:00:00Z:A1",    # 错分隔符（全角冒号）
        "opp:tk-v1:",                              # 空哈希段
    ):
        with pytest.raises(ValueError):
            sp.classify_opportunity_id(bad)


def test_legacy_template_bridge_reconstruction_join_and_ambiguity():
    # 建桥带完整键 + 动作名（动作不在 15 字段键内，由调用方显式传）：
    # 键的 card_version/timepoint_utc 与旧串解析三元组一致（时点按规范化
    # Z 串比较）时原样重建旧串核对；不一致即拒。联结凭完整键不回归。
    bridge = sp.bridge_legacy_to_v1([(REAL_LEGACY_A, BASE_FIELDS, "A1")])
    assert bridge[REAL_LEGACY_A] == ID1
    assert sp.join_by_full_key(bridge, BASE_FIELDS) == ID1
    # 时点串异写法折到同一 Z 串 → 重建核对过（规范化 Z 串比较）。
    offset_key = dict(BASE_FIELDS, timepoint_utc="2026-12-01T08:00:00-05:00")
    assert sp.bridge_legacy_to_v1(
        [(REAL_LEGACY_A, offset_key, "A1")])[REAL_LEGACY_A] == ID1
    # 重建核对不一致即拒：键的时点 / 卡版本 / 调用方动作名对不上。
    bad_tp = dict(BASE_FIELDS, timepoint_utc="2026-12-05T13:00:00Z")
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([(REAL_LEGACY_A, bad_tp, "A1")])
    bad_card = dict(BASE_FIELDS, card_version="P009-v1")
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([(REAL_LEGACY_A, bad_card, "A1")])
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([(REAL_LEGACY_A, BASE_FIELDS, "A2")])
    # 非旧模板串给动作名 → 拒（无法原样重建核对）。
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([("S1/A3/2026-12-01T13Z/XAUUSD",
                                 BASE_FIELDS, "A3")])
    # 同一旧串绑定两个不同完整键 → 拒绝歧义（既有规则不回归）。
    with pytest.raises(ValueError):
        sp.bridge_legacy_to_v1([(REAL_LEGACY_A, BASE_FIELDS, "A1"),
                                (REAL_LEGACY_A,
                                 dict(BASE_FIELDS, symbol="EURUSD"), "A1")])


def test_synthetic_legacy_report_bridge_and_join_acceptance():
    # D127 四首批验收（参考实现层）：用主线旧写法造合成报告（若干行、
    # 机会 ID 为真实旧模板串）→ 历史读入口逐行分类（全部判 legacy 已知
    # 格式、原串保留）→ 建桥（带完整键）→ 与新策略输出的 v1 ID 联结
    # （同一笔交易旧串与新 ID 对上）。
    report = [
        (REAL_LEGACY_A, BASE_FIELDS, "A1"),
        ("opp:P001-v1:2026-12-02T14:30:00Z:A2",
         dict(BASE_FIELDS, timepoint_utc="2026-12-02T14:30:00Z",
              atr_ref_bar_time="2026-12-02T13:30:00Z"), "A2"),
        (REAL_LEGACY_NONASCII,
         dict(BASE_FIELDS, card_version="卡-P002",
              timepoint_utc="2026-12-03T09:00:00.500000Z",
              atr_ref_bar_time="2026-12-03T08:00:00.500000Z"), "A3"),
    ]
    for legacy, _key, _action in report:
        kind, kept = sp.classify_opportunity_id(legacy)
        assert kind == "legacy" and kept == legacy
    bridge = sp.bridge_legacy_to_v1(report)
    for legacy, key, _action in report:
        v1 = sp.opportunity_id_v1(key)
        assert bridge[legacy] == v1                   # 旧串 → 新 ID 映射
        assert sp.join_by_full_key(bridge, key) == v1  # 同一笔交易对上
    # 第一行的完整键就是手算向量 1 → 新策略输出与既有手算向量一致。
    assert sp.opportunity_id_v1(BASE_FIELDS) == ID1


def test_legacy_without_full_key_displayable_but_not_joinable():
    # 旧记录缺完整键：仍可分类展示（判 legacy、原串保留），但跨版联结
    # 必须有完整 15 字段——字段子集一律拒绝。
    kind, kept = sp.classify_opportunity_id(REAL_LEGACY_A)
    assert (kind, kept) == ("legacy", REAL_LEGACY_A)
    assert sp.parse_legacy_opportunity_id(REAL_LEGACY_A) \
        == ("P001-v1", "2026-12-01T13:00:00Z", "A1")
    bridge = sp.bridge_legacy_to_v1([(REAL_LEGACY_A, BASE_FIELDS, "A1")])
    partial = {k: BASE_FIELDS[k] for k in ("symbol", "timepoint_utc")}
    with pytest.raises(ValueError):
        sp.join_by_full_key(bridge, partial)


# --------------------------------------------------------------- G. d61.frozen 白名单

def _frozen(center=0.75, mean_w=0.75, guard=0.5, radius=0.25):
    return {"center": center, "mean_w": mean_w, "guard": guard,
            "radius": radius}


def test_frozen_whitelist_accepts_v2a_k1_required_keys():
    frozen = _frozen()
    checked = sp.frozen_whitelist_check("v2a-k1", frozen)
    assert checked == frozen
    assert set(sp.D61_FROZEN_REQUIRED) \
        == set(sp.D61_FROZEN_VERSIONS["v2a-k1"])


def test_frozen_mean_w_definition_is_planned_days_equal_weight_gross():
    # D127 三-1(b)（S2 口径订正）：mean_w = **目标格全部计划日的等权毛均值**
    # ——每个计划日内，可见行取毛 R，缺失行取全局支持下端 a，按该日全部
    # 计划行求均值，再对全部目标格计划日等权平均；回退到父层或动作层也取
    # 目标格的 mean_w。参考实现的四键签准含义表须写订正后口径，不得再写
    # 「可见日毛均值」。（与核对读：d61_v2a._aggregate 逐日缺失行取 a、按
    # 该日全部计划行求均值，再对全部计划日等权平均；结果恒取 cell 的
    # mean_w——订正后文字与核一致。）
    meanings = getattr(sp, "D61_FROZEN_MEANINGS", None)
    assert meanings is not None                # 父版没有四键签准含义表
    mean_w_text = meanings.get("mean_w", "")
    assert "全部计划日" in mean_w_text and "等权毛均值" in mean_w_text
    assert "可见日毛均值" not in mean_w_text
    assert "缺失行取全局支持下端" in mean_w_text
    assert "父层或动作层" in mean_w_text
    # 恰为四键、每键都有签准含义。
    assert set(meanings) == set(sp.D61_FROZEN_REQUIRED)
    for key in ("center", "guard", "radius"):
        assert meanings.get(key)
    # 复算入口与白名单常量的说明也不再带旧口径。
    assert "可见日毛均值" not in (sp.recompute_lower_guard_from_frozen.__doc__
                                  or "")
    assert "可见日毛均值" not in (sp.frozen_whitelist_check.__doc__ or "")


def test_frozen_whitelist_rejects_illegal_entries():
    good = _frozen()
    for bad in (
        dict(good, extra_key=1.0),                   # 额外键拒绝
        {k: v for k, v in good.items() if k != "guard"},   # 缺必填键拒绝
        dict(good, center="0.75"),                   # 字符串不是数值键的类型
        dict(good, center=True),
        dict(good, mean_w={"x": 1.0}),
        dict(good, radius=float("nan")),
        dict(good, radius=float("inf")),
        {},                                          # 空 dict
    ):
        with pytest.raises(ValueError):
            sp.frozen_whitelist_check("v2a-k1", bad)
    for bad_version in ("v2a-k9", "", None, 1):
        with pytest.raises(ValueError):              # 版本外一律拒绝
            sp.frozen_whitelist_check(bad_version, good)


def test_frozen_value_type_and_radius_surface():
    # D127 三-1(a)（S3）：值只收有限 binary64 数；JSON 整数能**无损**转为
    # binary64（绝对值 ≤ 2**53）才按该数接收；布尔、字符串、null、容器、
    # NaN、正负无穷、转换溢出或有损的整数均拒绝。radius 在有目标计划日且
    # 支持区间严格递增时须大于零（显式参数 has_planned_days /
    # support_strictly_increasing，缺省 True = 生产常态：模型行要求
    # planned_days≥1、核要求支持区间严格递增 d61_v2a.py:138）。
    checked = sp.frozen_whitelist_check("v2a-k1", _frozen(center=1, radius=1))
    assert checked["center"] == 1.0 and isinstance(checked["center"], float)
    big = 2 ** 53                                   # 2**53 无损可转（含端点）
    checked = sp.frozen_whitelist_check("v2a-k1", _frozen(center=big))
    assert checked["center"] == float(big)
    checked = sp.frozen_whitelist_check("v2a-k1", _frozen(center=-(2 ** 53)))
    assert checked["center"] == float(-(2 ** 53))
    # 溢出/有损整数拒（父版会接受 2**53+1——DID NOT RAISE）。
    for bad_int in (2 ** 53 + 1, -(2 ** 53) - 1):
        with pytest.raises(ValueError):
            sp.frozen_whitelist_check("v2a-k1", _frozen(center=bad_int))
    # 其余类型面：布尔、字符串、null、容器、NaN、±Inf 全拒。
    for bad_value in (True, False, "0.75", None, {"x": 1.0}, [1.0],
                      float("nan"), float("inf"), float("-inf")):
        frozen = _frozen()
        frozen["center"] = bad_value
        with pytest.raises(ValueError):
            sp.frozen_whitelist_check("v2a-k1", frozen)
    # radius > 0 条件核（缺省两条件都成立）：+0.0 与负半径都拒
    # （guard/复算自洽也救不了——父版不核半径正性，DID NOT RAISE）。
    with pytest.raises(ValueError):
        sp.check_frozen_consistency(
            "v2a-k1", _frozen(radius=0.0, guard=0.75), sp.DEFAULT_SUPPORT)
    with pytest.raises(ValueError):
        sp.check_frozen_consistency(
            "v2a-k1", _frozen(radius=-0.25, guard=1.0), sp.DEFAULT_SUPPORT,
            lower_gross=1.0)
    # 条件门：显式告诉校验器「没有目标计划日」时不作半径正性要求——
    # 规则是条件的（零计划日模型行仍被 planned_days≥1 约束在别处拒绝）。
    checked = sp.frozen_whitelist_check(
        "v2a-k1", _frozen(radius=0.0, guard=0.75), has_planned_days=False)
    assert checked["radius"] == 0.0
    checked = sp.frozen_whitelist_check(
        "v2a-k1", _frozen(radius=0.0, guard=0.75),
        support_strictly_increasing=False)
    assert checked["radius"] == 0.0
    # a 取自支持契约、不写死 −2：同一冻结量在不同 a 下复算随 a 变。
    deep = _frozen(center=-1.5, mean_w=-1.5, guard=-1.75, radius=0.25)
    assert sp.recompute_lower_guard_from_frozen(deep, -2.0) == (-1.75, -1.75)
    assert sp.recompute_lower_guard_from_frozen(deep, -1.6) == (-1.6, -1.6)


def test_frozen_recompute_exact_hand_vector_bit_equality():
    # 精确手例：center = mean_w = .75、radius = .25、a = −2.0
    # → lower = guard = max(−2, .75 − 0 − .25) = .5（binary64 精确可表）。
    lower, guard = sp.recompute_lower_guard_from_frozen(_frozen(), -2.0)
    assert lower == 0.5 and guard == 0.5
    out = sp.check_frozen_consistency("v2a-k1", _frozen(), sp.DEFAULT_SUPPORT,
                                      lower_gross=0.5)
    assert out == (0.5, 0.5)
    # 双路径须复得同一定向下界：差一 ulp 即拒。
    bumped = math.nextafter(0.5, math.inf)
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", _frozen(), sp.DEFAULT_SUPPORT,
                                    lower_gross=bumped)
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", _frozen(guard=bumped),
                                    sp.DEFAULT_SUPPORT, lower_gross=0.5)
    # 有界方向：支持端点 a 压过复算值时取 a。
    lower2, guard2 = sp.recompute_lower_guard_from_frozen(
        _frozen(center=-5.0, mean_w=-5.0, guard=-2.0, radius=0.25), -2.0)
    assert lower2 == -2.0 and guard2 == -2.0


def test_frozen_guard_lower_signed_zero_bit_equality():
    # D127 三-1(a)（S4）：判等必须是 8 字节位等——+0.0 与 −0.0 数值相等但
    # 8 字节不同（struct.pack(">d") 可分）；差一 ulp 仍拒（既有用例保留）。
    # guard 存 −0.0 而复算 +0.0：父版的 != 判等会放行（DID NOT RAISE）。
    frozen_neg_guard = _frozen(center=0.25, mean_w=0.25, radius=0.25,
                               guard=-0.0)
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", frozen_neg_guard,
                                    sp.DEFAULT_SUPPORT)
    # lower_gross 存 −0.0 而复算 +0.0：同样拒（父版放行，DID NOT RAISE）。
    frozen_ok = _frozen(center=0.25, mean_w=0.25, radius=0.25, guard=0.0)
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", frozen_ok, sp.DEFAULT_SUPPORT,
                                    lower_gross=-0.0)
    # 同值正零路径自洽可过（对照）：guard=+0.0、lower_gross=+0.0。
    lower, guard = sp.check_frozen_consistency("v2a-k1", frozen_ok,
                                               sp.DEFAULT_SUPPORT,
                                               lower_gross=0.0)
    assert lower == 0.0 and guard == 0.0
    # down64 是「精确有理数 → 各出口一次向下舍入」：精确零必须得 +0.0
    # （负零只能来自写端，复算侧不会产生 −0.0）。
    assert math.copysign(1.0, sp._directed_down(Fraction(0))) == 1.0
    assert sp._directed_down(Fraction(0)) == 0.0


def test_frozen_recompute_d400_display_sanity_and_display_rejection():
    # U2-fix D=400 的九位显示值（方案 §3.2）：meanW = center = .51125、
    # 半径 .553270065、guard = lower ≈ −.042020065。
    display = _frozen(center=0.51125, mean_w=0.51125, guard=-0.042020065,
                      radius=0.553270065)
    lower, guard = sp.recompute_lower_guard_from_frozen(display, -2.0)
    assert abs(lower - (-0.042020065)) <= 1e-9       # 量级对得上（显示级 sanity）
    assert abs(guard - (-0.042020065)) <= 1e-9
    # 但显示值不能逐位判等（方案原话）：拿显示值当冻结 guard 做位等一致性
    # 核对会被拒——只能存 lower_gross 的生产路径不受影响。
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", display, sp.DEFAULT_SUPPORT)
    # 直接保存 lower_gross 仍合法（裁决第 2 项）：不供 frozen 不经此门。
    assert sp.recompute_lower_guard_from_frozen is not None


# ------------------------------------ G2. 直存路径与实际核值（D127 定向补件 S5）

# 核实际返回值（2026-12-02 探针脚本取自 main 的 mt5quant.prob.d61_v2a——
# 按文件路径加载、只用合成行：目标格 N 个计划日各一行、毛收益均 9/16 R（win）、
# 默认支持契约 a=−2、b=4；探针放临时目录、用完即删，数值常量照抄如下）：
# N=400 → selected_layer=cell、target_days=400（裁决三-1(c) 手例网格）；
# N=1   → selected_layer=action，两条路径都截在 a=−2 且位等。
S5_CORE_400 = {
    "lower": "0x1.2e724f684da45p-7",        # 核下界（直存值）
    "guard": "0x1.2e724f684da45p-7",
    "center": "0x1.2000000000000p-1",       # 9/16
    "mean_w": "0x1.2000000000000p-1",       # 9/16
    "radius": "0x1.1b4636c25ec97p-1",       # 核导出的向上封装 binary64 半径
}
S5_CORE_1 = {
    "lower": "-0x1.0000000000000p+1",       # −2.0 = a（截在全局支持下端）
    "guard": "-0x1.0000000000000p+1",
    "center": "0x1.2000000000000p-1",
    "mean_w": "0x1.2000000000000p-1",
    "radius": "0x1.6217c472f67bdp+3",
}


def _core_frozen(spec):
    return {"center": float.fromhex(spec["center"]),
            "mean_w": float.fromhex(spec["mean_w"]),
            "guard": float.fromhex(spec["guard"]),
            "radius": float.fromhex(spec["radius"])}


def _ulp_diff(a: float, b: float) -> int:
    """两个有限 binary64 间相差的 ulp 数（沿 +inf 方向逐步计数）。"""
    if a == b:
        return 0
    lo, hi = (a, b) if a < b else (b, a)
    n, x = 0, lo
    while x != hi:
        x = math.nextafter(x, math.inf)
        n += 1
    return n


def test_direct_store_path_accepts_core_lower_and_version_gated():
    # D127 三-1(c) 表行一 + S5：直存路径核验函数——版本先核（v2a-k1 之外
    # 的版本拒，即使 frozen 为 null）；lower_gross 须有限 binary64；
    # a ≤ lower_gross ≤ max(b_o)，a/max(b_o) 取自支持契约、不写死 −2。
    validate = getattr(sp, "validate_direct_lower_gross", None)
    assert validate is not None             # 父版没有直存路径核验函数
    lower400 = float.fromhex(S5_CORE_400["lower"])
    # (i) 直存路径接受核实际返回的 lower（frozen=null 的生产写法）。
    a, b_max = validate("v2a-k1", lower400, sp.DEFAULT_SUPPORT)
    assert a == -2.0 and b_max == 4.0
    # 版本先核：未知/另立版本一律拒（k1 绑定现核 ln 900，改核另签）。
    for bad_version in ("v2a-k2", "v2a-k9", "wald-v1", "", None, 1):
        with pytest.raises(ValueError):
            validate(bad_version, lower400, sp.DEFAULT_SUPPORT)
    # lower_gross 类型与范围拒绝面。
    for bad in (float("nan"), float("inf"), float("-inf"), True, "0.5",
                None, {"lower": 0.5}, -2.5, 4.5, 2 ** 53 + 1):
        with pytest.raises(ValueError):
            validate("v2a-k1", bad, sp.DEFAULT_SUPPORT)
    # 支持契约须恰好覆盖三结局；a/max(b_o) 随契约变（不写死 −2）。
    with pytest.raises(ValueError):
        validate("v2a-k1", lower400, {"win": (0.0, 4.0)})
    shifted = dict(sp.DEFAULT_SUPPORT, loss=(-1.0, 0.0))
    a2, _b = validate("v2a-k1", lower400, shifted)
    assert a2 == -1.0


def test_four_key_path_with_core_values_double_write_rejected_5ulp():
    # (ii) 用核导出的 radius 走四键复算，与核的 lower 逐位比较——实测
    # 不相等（相差 5 ulp，与裁决三-1(c) 手例一致）→ 断言双写被拒；
    # 实测 ulp 差照实写进文档，不为凑数改数。
    core = _core_frozen(S5_CORE_400)
    lower_core = float.fromhex(S5_CORE_400["lower"])
    guard_core = float.fromhex(S5_CORE_400["guard"])
    assert core["center"] == 0.5625 and core["mean_w"] == 0.5625
    lower_recomp, guard_recomp = sp.recompute_lower_guard_from_frozen(
        core, -2.0)
    assert lower_recomp.hex() == "0x1.2e724f684da40p-7"   # 复得值（导出半径）
    assert guard_recomp.hex() == "0x1.2e724f684da40p-7"
    assert _ulp_diff(lower_core, lower_recomp) == 5       # 实测：5 ulp
    assert _ulp_diff(guard_core, guard_recomp) == 5
    # 双写（lower_gross + frozen 同供）必须逐位相等——不等即整条拒绝。
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", core, sp.DEFAULT_SUPPORT,
                                    lower_gross=lower_core)
    # 单供 frozen 的路径同样拒：包内 guard 与复算 guard 差 5 ulp（自洽锚）。
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", core, sp.DEFAULT_SUPPORT)
    # 合法侧不回归：直存路径接受核的 lower（表行一）。
    assert sp.validate_direct_lower_gross("v2a-k1", lower_core,
                                          sp.DEFAULT_SUPPORT) == (-2.0, 4.0)


def test_both_paths_clamp_at_a_four_key_path_usable():
    # 裁决三-1(c)：「若两条路径都截在 a 且实际核对位等，四键路径仍可使用」
    # ——目标格 1 个计划日的实测网格：核 lower/guard 都是 a=−2.0，导出
    # radius 复算同样截在 a，位等 → 双写接受。
    core = _core_frozen(S5_CORE_1)
    assert float.fromhex(S5_CORE_1["lower"]) == -2.0 \
        and float.fromhex(S5_CORE_1["guard"]) == -2.0   # 核实际值都截在 a
    assert core["radius"] > 0.0
    lower, guard = sp.recompute_lower_guard_from_frozen(core, -2.0)
    assert lower == -2.0 and guard == -2.0
    out = sp.check_frozen_consistency("v2a-k1", core, sp.DEFAULT_SUPPORT,
                                      lower_gross=-2.0)
    assert out == (-2.0, -2.0)              # 双写被接受（位等）


# ------------------------------------------------- S1：双端共用预期表（codex 2026-12-03 Q5 ①）

# 研究参考实现与生产端 `src/mt5quant/prob/opportunity_id.py` 的同名函数共用
# `tests/fixtures/opp_id_classify_vectors.json`；两端对同一向量必须同一结果。
_SHARED_TABLE_CASES = load_vectors(sp.opportunity_id_v1(BASE_FIELDS))


def test_shared_expectation_table_holds_for_research_end():
    assert check_vectors(sp.classify_opportunity_id, sp.opportunity_id_v1(BASE_FIELDS),
                         label="研究端") == []


@pytest.mark.parametrize("vid,value,expect", _SHARED_TABLE_CASES,
                         ids=[c[0] for c in _SHARED_TABLE_CASES])
def test_classify_shared_vectors(vid, value, expect):
    kind, kept = outcome(sp.classify_opportunity_id, value)
    if expect == "v1":
        assert kind == "v1" and kept == ID1.rsplit(":", 1)[-1]
    elif expect == "legacy":
        assert (kind, kept) == ("legacy", value)        # 原值逐字符保留
    else:
        assert kind == "reject"
        # 拒绝的向量在桥上同样不得降级成旧串。
        with pytest.raises(ValueError):
            sp.bridge_legacy_to_v1([(value, BASE_FIELDS)])


# ------------------ S1 后续小提交（codex 2026-12-03 合并裁决 Q3）：拒因与边界


@pytest.mark.parametrize("value", [
    "\ufeffopp:tk-v1:" + "0" * 64, "\u0000opp:x", "\u200bopp:P001-v1:2026-12-01T13:00:00Z:A1",
    " opp:x", "\u00ad\u2060opp:tk-v2:2026-12-01T13:00:00Z:A3", " opp:P001-v1:2026-12-01T13:00:00Z:A1",
])
def test_in_namespace_rejections_name_the_namespace(value):
    """命名空间内的拒绝统一写明「该字符串属于 opp: 命名空间，原串不符合已知格式」
    （与生产端同一措辞）。"""
    with pytest.raises(ValueError, match="opp: 命名空间"):
        sp.classify_opportunity_id(value)


@pytest.mark.parametrize("value", ["", "   ", "\n", "\u200b", "\u0000", " \u00ad\u200b\t"])
def test_blank_like_strings_are_rejected(value):
    """空串、纯空白、纯前导控制／格式字符一律拒。"""
    with pytest.raises(ValueError, match="空串"):
        sp.classify_opportunity_id(value)


def test_leading_mark_is_not_skipped_and_outside_namespace_strings_are_kept():
    """组合标记 Mn 不加入前导剥离；不在命名空间的带格式字符旧串原样保留。"""
    assert sp.classify_opportunity_id("\u0301opp:x") == ("legacy", "\u0301opp:x")
    assert sp.classify_opportunity_id("\ufeffopp-0001") == ("legacy", "\ufeffopp-0001")
    assert sp.classify_opportunity_id("\u200blegacy-x") == ("legacy", "\u200blegacy-x")


# ------------------ 同步上界（codex 2026-12-04 合并裁决 Q3 ③）：入口收完整支持契约
#
# 生产端 `_validate_d61` 的 B-1 修复（e06573c）给带四键的两条路径补了上界：复得的 L 与 G
# 均须不高于 max(b_o)（闭区间 [a, max(b_o)]；位等只证明四键与 lower_gross 互相自洽）。研究端
# 镜像 `check_frozen_consistency` 原先只收全局下端 support_a、没有上端可核，对同一双写照收
# （独审探针 P16／N-4）。修后入口收**完整、已校验的支持契约**（三结局各有 [下界, 上界]），
# 导出 a = min(下端) 与 max(b_o) = max(上端)，位等之后再核上端；没有缺省无穷上界，也没有
# 可选参数可以跳过。裁决手例的支持契约：a = −1.5、max(b_o) = 3.0。

BOUND_SUPPORT = {"win": (0.0, 3.0), "loss": (-1.5, 0.0), "time": (-1.0, 1.0)}
_B_A, _B_MAX = -1.5, 3.0
_ULP_ABOVE_3 = 3.0000000000000004          # math.nextafter(3.0, inf)：高一 ulp

# 六种直接父红的四键（都自洽：guard 与复得值位等）。每项 = (四键, (L, G), 越界者)。
_UPPER_RED = {
    "L=G=3.25": ({"center": 3.5, "mean_w": 3.5, "guard": 3.25, "radius": 0.25},
                 (3.25, 3.25), "L"),
    "L=G=3.0+1ulp": ({"center": math.nextafter(3.25, math.inf),
                      "mean_w": math.nextafter(3.25, math.inf),
                      "guard": _ULP_ABOVE_3, "radius": 0.25},
                     (_ULP_ABOVE_3, _ULP_ABOVE_3), "L"),
    "G=3.25,L=2.25": ({"center": 3.0, "mean_w": 3.5, "guard": 3.25,
                       "radius": 0.25}, (2.25, 3.25), "G"),
}
# 上端恰等（L = G = 3.0 = max(b_o)）的自洽四键。
_EXACT_AT_BOUND = {"center": 3.25, "mean_w": 3.25, "guard": 3.0, "radius": 0.25}


def _parent_has_support_a() -> bool:
    """被测入口是否仍带标量参数 support_a（父版 main af5b1af 的签名：没有上端可核）。"""
    return "support_a" in inspect.signature(sp.check_frozen_consistency).parameters


@pytest.mark.parametrize("form", ["dual-write", "four-key-only"])
@pytest.mark.parametrize("label", list(_UPPER_RED))
def test_upper_bound_rejects_self_consistent_records_above_max_b(label, form):
    frozen, (lower_expect, guard_expect), offender = _UPPER_RED[label]
    lower_gross = lower_expect if form == "dual-write" else None
    # 前置（父版与修后走同一 _recompute_v2a_k1）：四键自洽——复得值就是给出的 L、G，
    # 位等门放行；越出闭区间 [a, max(b_o)] 的是复得值本身。
    assert sp._recompute_v2a_k1(frozen, _B_A) == (lower_expect, guard_expect)
    assert max(lower_expect, guard_expect) > _B_MAX
    if _parent_has_support_a():
        # 直接父红取证：同一记录按父版旧用法只传全局下端 a——父版照收。本块只在被测
        # 入口仍带 support_a 参数时可达（修后签名下不可达，不构成旧用法的保留）。
        accepted = sp.check_frozen_consistency("v2a-k1", frozen, _B_A,
                                               lower_gross=lower_gross)
        pytest.fail(f"父版只收 support_a、没有上端可核：越出 max(b_o)={_B_MAX!r} 的自洽"
                    f"记录被收 {accepted!r}")
    with pytest.raises(ValueError) as ei:
        sp.check_frozen_consistency("v2a-k1", frozen, BOUND_SUPPORT,
                                    lower_gross=lower_gross)
    message = str(ei.value)
    assert "最大上端" in message and repr(_B_MAX) in message    # 拒因点名上界
    assert "位等" not in message                                 # 不是被位等门拦下
    if offender == "L":
        assert "毛下界 L" in message and repr(lower_expect) in message
        # 双写点名 lower_gross；仅四键不虚指 lower_gross。
        assert ("lower_gross" in message) is (form == "dual-write")
    else:
        assert "frozen.guard" in message and "保护下界 G" in message
        assert repr(guard_expect) in message and "lower_gross" not in message


def test_upper_bound_exact_equality_accepted_in_three_forms():
    assert sp._recompute_v2a_k1(_EXACT_AT_BOUND, _B_A) == (3.0, 3.0)
    # 双写：lower_gross 与复得值位等，且恰在上端。
    assert sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, BOUND_SUPPORT,
                                       lower_gross=3.0) == (3.0, 3.0)
    # 仅四键：复得 L = G 恰在上端。
    assert sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND,
                                       BOUND_SUPPORT) == (3.0, 3.0)
    # 直存（frozen=null）：核下界恰在上端（既有直存门，本次未改）。
    assert sp.validate_direct_lower_gross("v2a-k1", 3.0, BOUND_SUPPORT) \
        == (_B_A, _B_MAX)


def test_upper_bound_edge_neighbors_only_g_at_bound_and_one_ulp_below():
    # 仅 G 恰在上端、L 在界内（L = 2.5、G = 3.0）：两种带四键的形态都收。
    g_at_bound = {"center": 3.0, "mean_w": 3.25, "guard": 3.0, "radius": 0.25}
    assert sp._recompute_v2a_k1(g_at_bound, _B_A) == (2.5, 3.0)
    assert sp.check_frozen_consistency("v2a-k1", g_at_bound, BOUND_SUPPORT) \
        == (2.5, 3.0)
    assert sp.check_frozen_consistency("v2a-k1", g_at_bound, BOUND_SUPPORT,
                                       lower_gross=2.5) == (2.5, 3.0)
    # 低一 ulp 收：半径 2**-51 → L = G = 3 − 2**-51 = 2.9999999999999996。
    one_below = math.nextafter(3.0, -math.inf)
    assert one_below == 2.9999999999999996
    below = {"center": 3.0, "mean_w": 3.0, "guard": one_below,
             "radius": 2.0 ** -51}
    assert sp._recompute_v2a_k1(below, _B_A) == (one_below, one_below)
    assert sp.check_frozen_consistency("v2a-k1", below, BOUND_SUPPORT,
                                       lower_gross=one_below) == (one_below,
                                                                  one_below)
    assert sp.check_frozen_consistency("v2a-k1", below, BOUND_SUPPORT) \
        == (one_below, one_below)


def test_direct_store_and_four_key_paths_agree_on_upper_bound():
    # P16：同一个 3.25 走直存一直被拒（直存门早就核 [a, max(b_o)]）；修后带四键的
    # 两条路径同口径（见上面的六种父红）。
    with pytest.raises(ValueError, match="支持契约范围"):
        sp.validate_direct_lower_gross("v2a-k1", 3.25, BOUND_SUPPORT)


_BAD_CONTRACTS = [
    pytest.param(None, id="missing-None"),
    pytest.param(-1.5, id="old-positional-scalar-a"),
    pytest.param(-2.0, id="old-positional-scalar-default-a"),
    pytest.param(3.0, id="scalar-b-is-not-a-contract"),
    pytest.param("win", id="str"),
    pytest.param([("win", (0.0, 3.0))], id="list-of-pairs"),
    pytest.param((), id="tuple"),
    pytest.param({}, id="empty-mapping"),
    pytest.param({"win": (0.0, 3.0)}, id="missing-outcomes"),
    pytest.param(dict(BOUND_SUPPORT, scratch=(0.0, 1.0)), id="extra-outcome"),
    pytest.param(dict(BOUND_SUPPORT, win=(3.0,)), id="one-endpoint"),
    pytest.param(dict(BOUND_SUPPORT, win=(0.0, 1.0, 3.0)), id="three-endpoints"),
    pytest.param(dict(BOUND_SUPPORT, win=3.0), id="bounds-not-a-sequence"),
    pytest.param(dict(BOUND_SUPPORT, win="03"), id="bounds-str"),
    pytest.param(dict(BOUND_SUPPORT, loss=(0.0, -1.5)), id="lower-above-upper"),
    pytest.param(dict(BOUND_SUPPORT, win=(0.0, float("inf"))), id="upper-inf"),
    pytest.param(dict(BOUND_SUPPORT, win=(0.0, float("-inf"))),
                 id="upper-neg-inf"),
    pytest.param(dict(BOUND_SUPPORT, win=(float("nan"), 3.0)), id="lower-nan"),
    pytest.param(dict(BOUND_SUPPORT, win=(False, 3.0)), id="lower-bool"),
    pytest.param(dict(BOUND_SUPPORT, win=(0.0, True)), id="upper-bool"),
    pytest.param(dict(BOUND_SUPPORT, win=("0.0", "3.0")), id="str-endpoints"),
    pytest.param(dict(BOUND_SUPPORT, win=(0.0, None)), id="upper-null"),
    pytest.param(dict(BOUND_SUPPORT, win=(0.0, 2 ** 53 + 1)),
                 id="lossy-int-upper"),
]


@pytest.mark.parametrize("bad", _BAD_CONTRACTS)
def test_check_frozen_consistency_rejects_missing_or_bad_support_contract(bad):
    # 自洽且落在界内的记录（L = G = 3.0）：坏的只有契约本身——一律 ValueError。
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, bad)
    # 双写形态同拒：上端不能靠坏契约或随附的 lower_gross 绕过。
    with pytest.raises(ValueError):
        sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, bad,
                                    lower_gross=3.0)


def test_check_frozen_consistency_signature_takes_required_full_contract():
    params = inspect.signature(sp.check_frozen_consistency).parameters
    # 唯一的签名变化：support_a → support（必填、无缺省；没有可选的上端旁路参数）。
    assert list(params) == ["version", "frozen", "support", "lower_gross",
                            "has_planned_days", "support_strictly_increasing"]
    assert params["support"].default is inspect.Parameter.empty
    assert "support_a" not in params
    # 旧用法（关键字只传 support_a）不再受理：没有放宽的兼容别名。
    with pytest.raises(TypeError):
        sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, support_a=-1.5)


def test_check_frozen_consistency_derives_a_and_b_max_from_contract():
    # max(b_o) 取各结局上端的最大值（这里 time 的 3.0）：恰等照过。
    support = {"win": (0.0, 2.0), "loss": (-1.5, 0.0), "time": (-1.0, 3.0)}
    assert sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, support,
                                       lower_gross=3.0) == (3.0, 3.0)
    # 每个结局的上端都不到 3.0 → max(b_o) = 2.5：同一记录越界。
    tighter = {"win": (0.0, 2.0), "loss": (-1.5, 0.0), "time": (-1.0, 2.5)}
    with pytest.raises(ValueError, match="最大上端"):
        sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, tighter,
                                    lower_gross=3.0)
    # a 取各结局下端的最小值（loss 的 −1.6），不写死 −2：两路截在 a 的既有行为保留。
    support_a16 = dict(support, loss=(-1.6, 0.0))
    clamped = {"center": -1.5, "mean_w": -1.5, "guard": -1.6, "radius": 0.25}
    assert sp._recompute_v2a_k1(clamped, -1.6) == (-1.6, -1.6)
    assert sp.check_frozen_consistency("v2a-k1", clamped, support_a16,
                                       lower_gross=-1.6) == (-1.6, -1.6)
    # JSON 形态（界是数组、端点是整数）照收：无损整数按该数接收。
    as_json = {"win": [0, 3], "loss": [-1.5, 0], "time": [-1, 1]}
    assert sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, as_json,
                                       lower_gross=3) == (3.0, 3.0)


def test_bit_equality_is_checked_before_upper_bound():
    # 位等先于上界：既不自洽又越界的记录按位等拒——既有的位等与下端行为不被上界核改写。
    bad_guard = {"center": 3.5, "mean_w": 3.5, "guard": 3.3, "radius": 0.25}
    assert sp._recompute_v2a_k1(bad_guard, _B_A) == (3.25, 3.25)
    with pytest.raises(ValueError, match="位等") as ei:
        sp.check_frozen_consistency("v2a-k1", bad_guard, BOUND_SUPPORT)
    assert "最大上端" not in str(ei.value)
    good_guard = dict(bad_guard, guard=3.25)
    with pytest.raises(ValueError, match="位等") as ei:
        sp.check_frozen_consistency("v2a-k1", good_guard, BOUND_SUPPORT,
                                    lower_gross=3.3)
    assert "最大上端" not in str(ei.value)


# 核的真实合法导出不受影响：直接调用隔离核 `mt5quant.prob.d61_v2a`（按文件路径加载、
# 纯标准库；只用合成行），把核返回的 lower/guard/center/mean_w/radius 交镜像核。
_CORE_PATH = ROOT / "src" / "mt5quant" / "prob" / "d61_v2a.py"


def _core_export(n):
    """n 个计划日各一行、结局按 win/loss/time 轮转（毛收益 1.0 / −1.0 / 0.1）的核导出。"""
    mod = sys.modules.get("t236c_core")
    if mod is None:
        spec = importlib.util.spec_from_file_location("t236c_core", _CORE_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["t236c_core"] = mod
        spec.loader.exec_module(mod)
    rows = [mod.PlanRow(d, "S1", "A2", "f0", ("win", "loss", "time")[d % 3],
                        (1.0, -1.0, 0.1)[d % 3]) for d in range(n)]
    res = mod.estimate_v2a(rows, query=("S1", "A2", "f0"), support=BOUND_SUPPORT)
    frozen = {"center": res.center, "mean_w": res.mean_w, "guard": res.guard,
              "radius": res.radius}
    return res, frozen


@pytest.mark.parametrize("n,layer", [(1, "action"), (99, "action"), (400, "cell")])
def test_real_core_export_inside_bound_passes_in_all_three_forms(n, layer):
    res, frozen = _core_export(n)
    assert res.selected_layer == layer
    # 该格的四键复得值与核 lower/guard 位等（S5 的 5 ulp 格不在此列）。
    assert sp._recompute_v2a_k1(frozen, _B_A) == (res.lower, res.guard)
    assert _B_A <= res.lower <= _B_MAX and _B_A <= res.guard <= _B_MAX
    # 仅四键 / 双写：照过，返回值就是核的 lower/guard。
    assert sp.check_frozen_consistency("v2a-k1", frozen, BOUND_SUPPORT) \
        == (res.lower, res.guard)
    assert sp.check_frozen_consistency("v2a-k1", frozen, BOUND_SUPPORT,
                                       lower_gross=res.lower) \
        == (res.lower, res.guard)
    # 直存：核下界照过。
    assert sp.validate_direct_lower_gross("v2a-k1", res.lower, BOUND_SUPPORT) \
        == (_B_A, _B_MAX)


def test_real_core_export_one_ulp_off_rejected_by_bit_equality_not_bound():
    # n=100：四键复得值与核 lower/guard 实测差一 ulp（S5 同型）——双写与仅四键仍按
    # 位等拒，值在界内、拒因不是上界；该格的合法写法是直存核 lower。
    res, frozen = _core_export(100)
    assert res.selected_layer == "cell"
    lower_recomp, guard_recomp = sp._recompute_v2a_k1(frozen, _B_A)
    assert _ulp_diff(res.lower, lower_recomp) == 1
    assert _ulp_diff(res.guard, guard_recomp) == 1
    assert _B_A <= res.lower <= _B_MAX
    for lower_gross in (res.lower, None):
        with pytest.raises(ValueError, match="位等") as ei:
            sp.check_frozen_consistency("v2a-k1", frozen, BOUND_SUPPORT,
                                        lower_gross=lower_gross)
        assert "最大上端" not in str(ei.value)
    assert sp.validate_direct_lower_gross("v2a-k1", res.lower, BOUND_SUPPORT) \
        == (_B_A, _B_MAX)


# ------------------ 界的形状与严格递增（codex 2026-12-04 第五批裁决 Q2 (ii)(iv)）
#
# 两门共用一份契约校验 `_validated_support_contract`：冻结门 `check_frozen_consistency`（经
# `_support_envelope`）与直存门 `validate_direct_lower_gross` 对同一份契约须同一受理、同一拒因。
# 每个结局只收长度为 2 的 list／tuple；端点为无损有限 binary64；逐结局要求 lo < hi；坏契约统一
# 抛受控 ValueError，消息点名结局与收到的形状或端点。结果值的核验不变：仍核闭区间 [a, max(b_o)]。
# 下面各用例只动 "win" 一个结局；记录取 `_frozen()`（L = G = 0.5）、直存值取 0.5——落在只动
# 一个结局的任何契约的包络内，受理与否只取决于契约校验本身。

_ACCEPT, _SHAPE, _ORDER, _ENDPOINT = "accept", "shape", "order", "endpoint"


def _through_frozen_gate(support):
    return sp.check_frozen_consistency("v2a-k1", _frozen(), support,
                                       lower_gross=0.5)


def _through_direct_gate(support):
    return sp.validate_direct_lower_gross("v2a-k1", 0.5, support)


_GATES = {"frozen": _through_frozen_gate, "direct": _through_direct_gate}


def _envelope(contract):
    """测试侧独立算的 (a, max(b_o))，不经被测模块。"""
    lows = [float(bounds[0]) for bounds in contract.values()]
    highs = [float(bounds[1]) for bounds in contract.values()]
    return min(lows), max(highs)


# 每项 = (win 的界, 类别, 坏端点的下标)。类别：accept 照收；shape 形状不对；order 退化或
# 反向；endpoint 端点不是无损有限 binary64。第一段是裁决点名的九类（两入口各覆盖一遍）。
_CONTRACT_CASES = [
    pytest.param(b"03", _SHAPE, None, id="bytes-b03"),
    pytest.param(bytearray(b"03"), _SHAPE, None, id="bytearray-b03"),
    pytest.param(memoryview(b"03"), _SHAPE, None, id="memoryview-b03"),
    pytest.param((3.0, 3.0), _ORDER, None, id="degenerate-tuple"),
    pytest.param([3.0, 3.0], _ORDER, None, id="degenerate-list"),
    pytest.param((3.0, 0.0), _ORDER, None, id="reversed-tuple"),
    pytest.param([3.0, 0.0], _ORDER, None, id="reversed-list"),
    pytest.param((3.0,), _SHAPE, None, id="len1-tuple"),
    pytest.param([3.0], _SHAPE, None, id="len1-list"),
    pytest.param((0.0, 1.0, 3.0), _SHAPE, None, id="len3-tuple"),
    pytest.param([0.0, 1.0, 3.0], _SHAPE, None, id="len3-list"),
    pytest.param([0.0, 3.0], _ACCEPT, None, id="legal-list"),
    pytest.param((0.0, 3.0), _ACCEPT, None, id="legal-tuple"),
    # 形状的其余拒绝面：字符串、集合、其它序列、空序列、不可迭代。
    pytest.param("03", _SHAPE, None, id="str"),
    pytest.param({0.0, 3.0}, _SHAPE, None, id="set"),
    pytest.param(frozenset({0.0, 3.0}), _SHAPE, None, id="frozenset"),
    pytest.param(range(0, 2), _SHAPE, None, id="range"),
    pytest.param(array("d", [0.0, 3.0]), _SHAPE, None, id="array"),
    pytest.param(deque([0.0, 3.0]), _SHAPE, None, id="deque"),
    pytest.param((), _SHAPE, None, id="len0-tuple"),
    pytest.param([], _SHAPE, None, id="len0-list"),
    pytest.param(3.0, _SHAPE, None, id="scalar"),
    pytest.param(None, _SHAPE, None, id="none"),
    # 退化界的另一种写法：−0.0 与 +0.0 数值相等。
    pytest.param((-0.0, 0.0), _ORDER, None, id="degenerate-signed-zero"),
    # 端点：无损有限 binary64 之外一律拒。
    pytest.param((False, 3.0), _ENDPOINT, 0, id="lower-bool"),
    pytest.param((0.0, True), _ENDPOINT, 1, id="upper-bool"),
    pytest.param((float("nan"), 3.0), _ENDPOINT, 0, id="lower-nan"),
    pytest.param((0.0, float("inf")), _ENDPOINT, 1, id="upper-inf"),
    pytest.param((0.0, float("-inf")), _ENDPOINT, 1, id="upper-neg-inf"),
    pytest.param((0.0, 2 ** 53 + 1), _ENDPOINT, 1, id="upper-lossy-int"),
    pytest.param(("0.0", 3.0), _ENDPOINT, 0, id="lower-str"),
    pytest.param((Decimal("0.5"), 3.0), _ENDPOINT, 0, id="lower-decimal"),
    pytest.param((Fraction(1, 2), 3.0), _ENDPOINT, 0, id="lower-fraction"),
    pytest.param((0.0, None), _ENDPOINT, 1, id="upper-none"),
    # 合法：无损整数端点（含 2**53 这个端点）照收。
    pytest.param((0, 3), _ACCEPT, None, id="legal-int-tuple"),
    pytest.param([0, 3], _ACCEPT, None, id="legal-int-list"),
    pytest.param((0.0, 2 ** 53), _ACCEPT, None, id="legal-upper-2pow53"),
]


@pytest.mark.parametrize("gate", list(_GATES))
@pytest.mark.parametrize("bounds,kind,bad", _CONTRACT_CASES)
def test_support_contract_shape_behaves_the_same_in_both_gates(gate, bounds,
                                                              kind, bad):
    """行为：合法的列表／元组照收并导出同一包络；坏契约一律受控 ValueError 且点名
    结局——既不照收，也不漏出解包错误或 TypeError。"""
    support = dict(BOUND_SUPPORT, win=bounds)
    if kind == _ACCEPT:
        expected = (0.5, 0.5) if gate == "frozen" else _envelope(support)
        assert _GATES[gate](support) == expected
        return
    with pytest.raises(ValueError) as ei:
        _GATES[gate](support)
    assert type(ei.value) is ValueError
    assert "support['win']" in str(ei.value)


_BAD_CONTRACT_CASES = [case for case in _CONTRACT_CASES
                       if case.values[1] != _ACCEPT]


@pytest.mark.parametrize("gate", list(_GATES))
@pytest.mark.parametrize("bounds,kind,bad", _BAD_CONTRACT_CASES)
def test_support_contract_rejection_names_outcome_and_what_was_received(
        gate, bounds, kind, bad):
    """拒因（去重后两门同一份文案）：点名结局 win、收到的形状或端点。"""
    with pytest.raises(ValueError) as ei:
        _GATES[gate](dict(BOUND_SUPPORT, win=bounds))
    message = str(ei.value)
    if kind == _SHAPE:
        assert "support['win'] 须为长度为 2 的 list 或 tuple（[下端, 上端]）" in message
        if isinstance(bounds, (list, tuple)):
            assert f"收到长度 {len(bounds)} 的 {type(bounds).__name__} " in message
        else:
            assert f"收到 {type(bounds).__name__} " in message
    elif kind == _ORDER:
        ends = (float(bounds[0]), float(bounds[1]))
        assert f"support['win'] 须严格递增（下端 < 上端），收到 {ends!r}" in message
    else:
        assert f"support['win'] {'下端' if bad == 0 else '上端'}" in message
        assert repr(bounds[bad]) in message


def test_both_gates_route_through_one_shared_contract_validator(monkeypatch):
    """两门共用一份契约校验：两门各自把契约送到同一个 `_validated_support_contract`。"""
    shared = getattr(sp, "_validated_support_contract", None)
    assert shared is not None, "父版没有共用的契约校验函数（两门各写一份）"
    seen = []

    def spy(support, *args, **kwargs):
        seen.append(support)
        return shared(support, *args, **kwargs)

    monkeypatch.setattr(sp, "_validated_support_contract", spy)
    assert _through_frozen_gate(BOUND_SUPPORT) == (0.5, 0.5)
    assert _through_direct_gate(BOUND_SUPPORT) == (-1.5, 3.0)
    assert len(seen) == 2 and seen[0] is BOUND_SUPPORT \
        and seen[1] is BOUND_SUPPORT


# 四种合法形状（元组对／列表对／混用／整数端点），包络都是 a = −1.5、max(b_o) = 3.0。
_LEGAL_CONTRACTS = {
    "tuple-pairs": {"win": (0.0, 3.0), "loss": (-1.5, 0.0), "time": (-1.0, 1.0)},
    "list-pairs": {"win": [0.0, 3.0], "loss": [-1.5, 0.0], "time": [-1.0, 1.0]},
    "mixed-pairs": {"win": [0.0, 3.0], "loss": (-1.5, 0.0), "time": [-1, 1]},
    "int-endpoints": {"win": [0, 3], "loss": [-1.5, 0], "time": [-1, 1]},
}


@pytest.mark.parametrize("contract", _LEGAL_CONTRACTS.values(),
                         ids=list(_LEGAL_CONTRACTS))
def test_legal_contract_shapes_keep_closed_interval_and_exact_upper_end(
        contract):
    # 结果值仍核闭区间 [a, max(b_o)]：上端恰等的三种形态（双写／仅四键／直存）在每种
    # 合法形状下都照收；直存值恰等下端照收，越出两端（各一 ulp）即拒。
    a, b_max = _envelope(contract)
    assert (a, b_max) == (-1.5, 3.0)
    assert sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, contract,
                                       lower_gross=3.0) == (3.0, 3.0)
    assert sp.check_frozen_consistency("v2a-k1", _EXACT_AT_BOUND, contract) \
        == (3.0, 3.0)
    assert sp.validate_direct_lower_gross("v2a-k1", 3.0, contract) \
        == (a, b_max)
    assert sp.validate_direct_lower_gross("v2a-k1", a, contract) == (a, b_max)
    for outside in (_ULP_ABOVE_3, math.nextafter(a, -math.inf)):
        with pytest.raises(ValueError):
            sp.validate_direct_lower_gross("v2a-k1", outside, contract)


# (iv) 拒因：闭区间按下端在前书写；越界字段点名。超出量不进文案（只登记在接口说明）。

_A_TEST, _BMAX_TEST = _envelope(BOUND_SUPPORT)             # −1.5、3.0：测试侧独立算


def _assert_interval_lower_end_first(message, a, b_max):
    """拒因里的闭区间必须写成 [下端, 上端]：两端取测试侧独立算出的 a 与 max(b_o)，且
    a < max(b_o)（相等时正写与颠倒写同串，检不出）。实现把两端写反时本断言必须红。"""
    assert a < b_max
    assert f"[{a!r}, {b_max!r}]" in message


@pytest.mark.parametrize("form", ["dual-write", "four-key-only"])
@pytest.mark.parametrize("label", list(_UPPER_RED))
def test_upper_bound_rejection_names_the_field_and_writes_interval_in_order(
        label, form):
    # 双写的 L 越界点名 lower_gross；仅四键不点名；仅 G 越界点名 frozen.guard。
    frozen, (lower_expect, guard_expect), offender = _UPPER_RED[label]
    lower_gross = lower_expect if form == "dual-write" else None
    with pytest.raises(ValueError) as ei:
        sp.check_frozen_consistency("v2a-k1", frozen, BOUND_SUPPORT,
                                    lower_gross=lower_gross)
    message = str(ei.value)
    _assert_interval_lower_end_first(message, _A_TEST, _BMAX_TEST)
    assert f"最大上端 max(b_o) = {_BMAX_TEST!r}" in message
    assert "位等" not in message
    if offender == "L":
        assert f"按四键复得的毛下界 L ({lower_expect!r})" in message
        if form == "dual-write":
            assert f"lower_gross 与按四键复得的毛下界 L ({lower_expect!r})" in message
        else:
            assert "lower_gross" not in message
        assert "frozen.guard" not in message
    else:
        assert f"frozen.guard 与按四键复得的保护下界 G ({guard_expect!r})" in message
        assert "lower_gross" not in message and "毛下界 L" not in message


@pytest.mark.parametrize("value", [3.25, _ULP_ABOVE_3, -1.75],
                         ids=["above-3.25", "above-1ulp", "below-a"])
def test_direct_gate_rejection_names_lower_gross_and_writes_interval_in_order(
        value):
    with pytest.raises(ValueError) as ei:
        sp.validate_direct_lower_gross("v2a-k1", value, BOUND_SUPPORT)
    message = str(ei.value)
    assert message.startswith(f"lower_gross {value!r} 越出支持契约范围 ")
    assert "a ≤ lower_gross ≤ max(b_o)" in message
    _assert_interval_lower_end_first(message, _A_TEST, _BMAX_TEST)


def test_rejection_interval_follows_the_callers_contract():
    # 换一份契约，两门拒因里的区间随之变（不是写死的常数）。
    contract = {"win": [0.0, 2.5], "loss": [-1.75, 0.0], "time": [-1.0, 1.0]}
    a, b_max = _envelope(contract)
    assert (a, b_max) == (-1.75, 2.5)
    with pytest.raises(ValueError) as ei:
        sp.validate_direct_lower_gross("v2a-k1", 3.0, contract)
    _assert_interval_lower_end_first(str(ei.value), a, b_max)
    # 四键复得 L = G = 2.75 > 2.5：双写与仅四键都拒，区间同样取自这份契约。
    above = {"center": 3.0, "mean_w": 3.0, "guard": 2.75, "radius": 0.25}
    assert sp._recompute_v2a_k1(above, a) == (2.75, 2.75)
    for lower_gross in (2.75, None):
        with pytest.raises(ValueError) as ei:
            sp.check_frozen_consistency("v2a-k1", above, contract,
                                        lower_gross=lower_gross)
        message = str(ei.value)
        _assert_interval_lower_end_first(message, a, b_max)
        assert ("lower_gross" in message) is (lower_gross is not None)


# ------------------ PlanBook／check_support 走共用契约校验（codex 2026-12-04 第六批裁决 Q2）
#
# 研究端 PlanBook 与 check_support 原先各自「lo, hi = bounds 解包 + _require_finite」，与两门刚统一的
# `_validated_support_contract` 不是一套口径。本段让两处入口改走共用校验：PlanBook 在 support=None 的
# 既有缺省之后把**原对象**交 `_validated_support_contract`（显式传入的键值对迭代器不得先经 dict(...) 洗成
# 合法 Mapping）；check_support 先验完整三结局契约，再按所查结局的闭区间核收益（成功仍返回 None）。
# 同批并入：N-1／N-2（测试强度——整数端点的 float 归一、整份契约层面的拒因字段）、N-6（float 子类在契约
# 端点出口归一、非 Mapping 拒因不带原对象 repr）、N-3（整数端点拒因点名「超出研究端整数区间」）。

_N5_ENTRIES = {
    "planbook": lambda support, value: sp.PlanBook(support=support),
    "check_support": lambda support, value: sp.check_support("win", value, support),
}
# 连同共用校验与两门共五处入口：契约层面的拒因（非 Mapping、键集、整数端点）五处须是同一份文案。
_ALL_ENTRIES = {
    "shared": lambda support, value: sp._validated_support_contract(support),
    "frozen": lambda support, value: _through_frozen_gate(support),
    "direct": lambda support, value: _through_direct_gate(support),
    **_N5_ENTRIES,
}


def _with_win(win_bounds):
    """只动 win 的界；其余两结局合法（loss (−1.5, 0)、time (−1, 1)）。"""
    return dict(BOUND_SUPPORT, win=win_bounds)


# 独审记录点名的 18 类坏契约（只动 win 的界；其余两结局合法）。评审探针的向量表未入库，这里按评审记录
# 争议 (c) 与 N-5 点名的类名复建。类别是**父版**（main `4288204`）的读数：
#   _ACCEPTED    原先照收（11 类）——直接父红；
#   _LEAKED      原先泄漏非受控异常（4 类）——直接父红（解包错误不点名契约）；
#   _CONTROLLED  原已受控拒（3 类）——对照：修前修后都拒，修后拒因改出自共用校验。
# 每项 = (win 的界的工厂, 类别, check_support 用的收益值)。收益值取**父版误解区间之内**的数：b"03" 一类
# 被父版解包成 48、51，取 50.0——落进旧误解区间 [48, 51] 的收益父版照收，修后的拒点须在契约。
_ACCEPTED, _LEAKED, _CONTROLLED = "accepted-by-parent", "leaked-by-parent", "controlled-reject"
_PARENT_18 = [
    pytest.param(lambda: b"03", _ACCEPTED, 50.0, id="bytes-b03"),
    pytest.param(lambda: bytearray(b"03"), _ACCEPTED, 50.0, id="bytearray-b03"),
    pytest.param(lambda: memoryview(b"03"), _ACCEPTED, 50.0, id="memoryview-b03"),
    pytest.param(lambda: (3.0, 3.0), _ACCEPTED, 3.0, id="degenerate-tuple"),
    pytest.param(lambda: range(0, 2), _ACCEPTED, 1.0, id="range"),
    pytest.param(lambda: array("d", [0.0, 3.0]), _ACCEPTED, 1.0, id="array"),
    pytest.param(lambda: deque([0.0, 3.0]), _ACCEPTED, 1.0, id="deque"),
    pytest.param(lambda: {0.0, 3.0}, _ACCEPTED, 1.0, id="set"),
    pytest.param(lambda: (x for x in (0.0, 3.0)), _ACCEPTED, 1.0, id="generator"),
    pytest.param(lambda: {0: 0.0, 1: 3.0}, _ACCEPTED, 0.5, id="dict-bounds"),
    pytest.param(lambda: (0.0, 2 ** 53 + 1), _ACCEPTED, 1.0, id="lossy-int-upper"),
    pytest.param(lambda: (3.0,), _LEAKED, 1.0, id="len1-tuple"),
    pytest.param(lambda: (0.0, 1.0, 3.0), _LEAKED, 1.0, id="len3-tuple"),
    pytest.param(lambda: 3.0, _LEAKED, 1.0, id="scalar"),
    pytest.param(lambda: None, _LEAKED, 1.0, id="none"),
    pytest.param(lambda: (3.0, 0.0), _CONTROLLED, 1.0, id="reversed-tuple"),
    pytest.param(lambda: "03", _CONTROLLED, 1.0, id="str"),
    pytest.param(lambda: (False, 3.0), _CONTROLLED, 1.0, id="bool-endpoint"),
]


@pytest.mark.parametrize("entry", list(_N5_ENTRIES))
@pytest.mark.parametrize("make_bounds,parent_class,value", _PARENT_18)
def test_bad_contract_is_rejected_with_controlled_value_error_at_both_entries(
        entry, make_bounds, parent_class, value):
    """N-5 行为：坏契约在 PlanBook 建书处与 check_support 都受控 ValueError。原先照收的 11 类与原先泄漏
    非受控异常的 4 类是直接父红；原已受控拒的 3 类是对照（修前修后都拒）。"""
    with pytest.raises(ValueError) as ei:
        _N5_ENTRIES[entry](_with_win(make_bounds()), value)
    assert type(ei.value) is ValueError
    if parent_class != _CONTROLLED:
        # 解包错误恰是 ValueError 类：须另证拒因出自契约校验（点名出坏处的结局）。
        assert "support['win']" in str(ei.value)


@pytest.mark.parametrize("entry", list(_N5_ENTRIES))
@pytest.mark.parametrize("make_bounds,parent_class,value", _PARENT_18)
def test_both_entries_rejection_message_is_the_shared_validator_message(
        entry, make_bounds, parent_class, value):
    """N-5 拒因：两处入口的文案与共用校验逐字相同——同一份校验，不是各写一份。同一个契约对象
    交两处（memoryview、生成器的 repr 带地址，换对象就换文案）。"""
    support = _with_win(make_bounds())
    with pytest.raises(ValueError) as shared:
        sp._validated_support_contract(support)
    with pytest.raises(ValueError) as ei:
        _N5_ENTRIES[entry](support, value)
    assert str(ei.value) == str(shared.value)


@pytest.mark.parametrize("value", [50.0, 1.0], ids=["inside-misread-48-51", "outside"])
@pytest.mark.parametrize("make_bounds", [lambda: b"03", lambda: bytearray(b"03"),
                                         lambda: memoryview(b"03")],
                         ids=["bytes", "bytearray", "memoryview"])
def test_bytes_like_bounds_are_rejected_at_the_contract_not_at_the_range(
        make_bounds, value):
    """b"03" 一类：父版解包成 48、51。收益 50.0 落进旧误解区间 [48, 51] 时父版照收（直接父红）；收益 1.0
    时父版拒的是「越出 [48.0, 51.0]」——区间核在拒，不是契约在拒。修后两个收益的拒因都与共用校验的
    形状门逐字相同、不含越界文案：拒点确在契约。"""
    support = _with_win(make_bounds())
    with pytest.raises(ValueError) as shared:
        sp._validated_support_contract(support)
    with pytest.raises(ValueError) as ei:
        sp.check_support("win", value, support)
    message = str(ei.value)
    assert message == str(shared.value)
    assert "support['win'] 须为长度为 2 的 list 或 tuple（[下端, 上端]）" in message
    assert "越出" not in message


# 所查结局 win 合法、另一个结局坏。
_OTHER_OUTCOME_BAD = {
    "loss-degenerate": ({"win": (0.0, 3.0), "loss": (3.0, 3.0), "time": (-1.0, 1.0)},
                        "loss"),
    "time-bytes": ({"win": (0.0, 3.0), "loss": (-1.5, 0.0), "time": b"03"}, "time"),
}


@pytest.mark.parametrize("entry", list(_N5_ENTRIES))
@pytest.mark.parametrize("label", list(_OTHER_OUTCOME_BAD))
def test_whole_contract_is_validated_even_when_queried_outcome_is_legal(entry, label):
    """所查结局合法、另一个结局坏：父版 check_support 只查 support['win']（照收），父版 PlanBook 允许
    退化界、把 bytes 解包（照收）。修后验完整三结局契约，拒因点名先坏的那个结局。"""
    contract, offender = _OTHER_OUTCOME_BAD[label]
    support = dict(contract)
    with pytest.raises(ValueError) as shared:
        sp._validated_support_contract(support)
    with pytest.raises(ValueError) as ei:
        _N5_ENTRIES[entry](support, 1.0)
    assert str(ei.value) == str(shared.value)
    assert f"support[{offender!r}]" in str(ei.value)


def _legal_contract():
    return {"win": [0.0, 3.0], "loss": (-1.5, 0.0), "time": [-1.0, 1.0]}


# 合法形状：元组对、列表对、混用、整数端点，以及 dict 之外的 Mapping。
_LEGAL_N5 = {
    "tuple-pairs": lambda: {"win": (0.0, 3.0), "loss": (-1.5, 0.0), "time": (-1.0, 1.0)},
    "list-pairs": lambda: {"win": [0.0, 3.0], "loss": [-1.5, 0.0], "time": [-1.0, 1.0]},
    "mixed-pairs": lambda: {"win": [0.0, 3.0], "loss": (-1.5, 0.0), "time": [-1, 1]},
    "int-endpoints": lambda: {"win": [0, 3], "loss": [-1.5, 0], "time": [-1, 1]},
    "mappingproxy": lambda: MappingProxyType(_legal_contract()),
    "OrderedDict": lambda: OrderedDict(_legal_contract()),
    "UserDict": lambda: UserDict(_legal_contract()),
}


@pytest.mark.parametrize("label", list(_LEGAL_N5))
def test_legal_contract_shapes_keep_closed_interval_at_both_entries(label):
    """合法的列表、元组（含整数端点与 dict 之外的 Mapping）两处入口都照收，check_support 成功仍返回
    None；闭区间两端恰等照收、两端各越一 ulp 即拒（保留原值、不裁剪）；PlanBook.settle 走同一份契约。"""
    contract = _LEGAL_N5[label]()
    sp.PlanBook(support=contract)                       # 建书不抛
    for outcome, (low, high) in (("win", (0.0, 3.0)), ("loss", (-1.5, 0.0)),
                                 ("time", (-1.0, 1.0))):
        for end in (low, high):                         # 闭区间：两端恰等照收
            assert sp.check_support(outcome, end, contract) is None
        for outside in (math.nextafter(low, -math.inf),
                        math.nextafter(high, math.inf)):  # 越界一 ulp 即拒
            with pytest.raises(ValueError) as ei:
                sp.check_support(outcome, outside, contract)
            assert repr(outside) in str(ei.value)      # 保留原值、不裁剪
    # PlanBook.settle：两端恰等结算成功，gross_r 归一为内建 float；越一 ulp 在结算处即停、行保持未结算，
    # 之后仍可按合法值结算（既有语义）。
    book = sp.PlanBook(support=contract)
    ends = (("win", 0.0), ("win", 3.0), ("loss", -1.5), ("loss", 0.0),
            ("time", -1.0), ("time", 1.0))
    for i, (outcome, gross) in enumerate(ends):
        rid = book.register(_day(i) + "T13:00:00Z", situation="S1", action="A1",
                            feature="f0")
        book.settle(rid, outcome, gross)
        assert book.rows()[rid].outcome == outcome
        assert book.rows()[rid].gross_r == gross
        assert type(book.rows()[rid].gross_r) is float
    rid = book.register(_day(10) + "T13:00:00Z", situation="S1", action="A1",
                        feature="f0")
    for outcome, outside in (("win", math.nextafter(3.0, math.inf)),
                             ("loss", math.nextafter(-1.5, -math.inf)),
                             ("time", math.nextafter(1.0, math.inf)),
                             ("time", math.nextafter(-1.0, -math.inf))):
        with pytest.raises(ValueError):
            book.settle(rid, outcome, outside)
        assert book.rows()[rid].settled is False
    book.settle(rid, "win", 1.5)
    assert book.finalize()[-1]["outcome"] == "win"
    assert book.finalize()[-1]["gross_r"] == 1.5


def _pairs():
    """显式传入的键值对迭代器：内容是一份合法契约，经 dict(...) 一洗就成了合法 Mapping。"""
    return [("win", (0.0, 3.0)), ("loss", (-1.5, 0.0)), ("time", (-1.0, 1.0))]


def test_planbook_hands_the_original_object_to_the_shared_contract_validator(monkeypatch):
    """PlanBook：support=None 的既有缺省先行处理，之后把调用方传入的**原对象**交共用校验。"""
    shared = sp._validated_support_contract
    seen = []

    def spy(support):
        seen.append(support)
        return shared(support)

    monkeypatch.setattr(sp, "_validated_support_contract", spy)
    contract = MappingProxyType({"win": [0.0, 3.0], "loss": (-1.5, 0.0),
                                 "time": [-1.0, 1.0]})
    sp.PlanBook(support=contract)
    sp.PlanBook()                                      # support=None：既有缺省
    assert len(seen) == 2 and seen[0] is contract
    assert seen[1] is sp.DEFAULT_SUPPORT
    # 原对象不经 dict(...)：键值对迭代器原样送到共用校验，由它拒（不洗成合法 Mapping）。
    seen.clear()
    pairs = _pairs()
    with pytest.raises(ValueError, match="支持契约"):
        sp.PlanBook(support=pairs)
    assert len(seen) == 1 and seen[0] is pairs


def test_check_support_hands_the_original_object_to_the_shared_contract_validator(
        monkeypatch):
    """check_support：调用方传入的契约原对象交共用校验（不先 dict(...) 洗），再按它的结果核收益。"""
    shared = sp._validated_support_contract
    seen = []

    def spy(support):
        seen.append(support)
        return shared(support)

    monkeypatch.setattr(sp, "_validated_support_contract", spy)
    contract = MappingProxyType({"win": [0.0, 3.0], "loss": (-1.5, 0.0),
                                 "time": [-1.0, 1.0]})
    assert sp.check_support("win", 3.0, contract) is None
    pairs = _pairs()
    with pytest.raises(ValueError, match="支持契约"):
        sp.check_support("win", 1.0, pairs)
    assert len(seen) == 2 and seen[0] is contract and seen[1] is pairs


# 显式传入的键值对迭代器：不是 Mapping，两处入口都拒，拒因点名契约与收到的类型。
_ITERABLES_OF_PAIRS = {
    "list-of-pairs": _pairs,
    "tuple-of-pairs": lambda: tuple(_pairs()),
    "set-of-pairs": lambda: set(_pairs()),
    "generator-of-pairs": lambda: ((k, v) for k, v in _pairs()),
    "list-iterator": lambda: iter(_pairs()),
    "dict-items-view": lambda: dict(_pairs()).items(),
}


@pytest.mark.parametrize("entry", list(_N5_ENTRIES))
@pytest.mark.parametrize("label", list(_ITERABLES_OF_PAIRS))
def test_explicit_key_value_iterables_are_not_washed_into_a_mapping(entry, label):
    """父版 PlanBook 先 dict(...) 再核——键值对迭代器被洗成合法 Mapping 照收（直接父红）；父版
    check_support 拒是拒了，拒因却是「支持契约缺结局 'win'」。修后两处都按非 Mapping 拒。"""
    obj = _ITERABLES_OF_PAIRS[label]()
    with pytest.raises(ValueError) as ei:
        _N5_ENTRIES[entry](obj, 1.0)
    message = str(ei.value)
    assert "支持契约" in message and f"收到 {type(obj).__name__}" in message


# 非 Mapping：原对象 repr 与类型名不同的六种。
_NOT_A_MAPPING = {
    "float": lambda: 3.0,
    "None": lambda: None,
    "str": lambda: "win",
    "empty-tuple": lambda: (),
    "list-of-pairs": _pairs,
    "bytes": lambda: b"03",
}


@pytest.mark.parametrize("entry,label", [
    pytest.param(entry, label, id=f"{label}-{entry}")
    for label in _NOT_A_MAPPING for entry in _ALL_ENTRIES
    # PlanBook 的 support=None 是既有缺省（取 DEFAULT_SUPPORT），不是坏契约。
    if not (entry == "planbook" and label == "None")])
def test_non_mapping_rejection_names_the_contract_and_the_type_only(entry, label):
    """N-2／N-6：非 Mapping 的拒因点名「支持契约」与收到的类型（按信息字段断言），类型名之后
    不带原对象 repr。"""
    obj = _NOT_A_MAPPING[label]()
    assert repr(obj) != type(obj).__name__             # 前置：原对象 repr 与类型名可分
    with pytest.raises(ValueError) as ei:
        _ALL_ENTRIES[entry](obj, 1.0)
    message = str(ei.value)
    assert "支持契约" in message
    assert message.endswith(f"收到 {type(obj).__name__}")


class _ReprRaises:
    """`__repr__` 会抛错的非 Mapping：拒因不得因为取原值 repr 而漏出非受控异常。"""

    def __repr__(self):
        raise RuntimeError("__repr__ must not be called by the contract validator")


@pytest.mark.parametrize("entry", list(_ALL_ENTRIES))
def test_non_mapping_whose_repr_raises_still_gets_a_controlled_value_error(entry):
    obj = _ReprRaises()
    with pytest.raises(ValueError) as ei:
        _ALL_ENTRIES[entry](obj, 1.0)
    assert type(ei.value) is ValueError
    assert "支持契约" in str(ei.value) and "收到 _ReprRaises" in str(ei.value)


# 键集：每项 = (契约的工厂, 收到的键集在拒因里的写法)。
_KEY_SET = {
    "empty": (dict, "[]"),
    "missing-time": (lambda: {"win": (0.0, 3.0), "loss": (-1.5, 0.0)}, "['loss', 'win']"),
    "extra-scratch": (lambda: dict(BOUND_SUPPORT, scratch=(0.0, 1.0)),
                      "['loss', 'scratch', 'time', 'win']"),
}


@pytest.mark.parametrize("entry", list(_ALL_ENTRIES))
@pytest.mark.parametrize("label", list(_KEY_SET))
def test_key_set_rejection_names_expected_and_received_keys(entry, label):
    """N-2：键集不对的拒因写期望的键集与收到的键集（按信息字段断言）。"""
    make_contract, received = _KEY_SET[label]
    with pytest.raises(ValueError) as ei:
        _ALL_ENTRIES[entry](make_contract(), 1.0)
    message = str(ei.value)
    assert "支持契约" in message
    assert "('win', 'loss', 'time')" in message       # 期望的键集
    assert received in message                        # 收到的键集


def test_integer_endpoints_come_out_as_builtin_float():
    """N-1：整数端点经共用校验后，每个端点与直存门返回的包络都是内建 float。数值断言分不出「返回原始
    端点」（整数与同值浮点 `==` 相等），须按类型断言。"""
    contract = {"win": [0, 3], "loss": [-2, 0], "time": [-1, 1]}
    assert all(type(x) is int for pair in contract.values() for x in pair)  # 前置
    bounds = sp._validated_support_contract(contract)
    assert all(type(x) is float for pair in bounds.values() for x in pair)
    a, b_max = sp.validate_direct_lower_gross("v2a-k1", 1.0, contract)
    assert (a, b_max) == (-2.0, 3.0)
    assert type(a) is float and type(b_max) is float


def test_integer_endpoints_at_the_research_interval_ends_are_accepted():
    """N-3 口径保留：研究端对整数类型端点采用连续精确整数区间 abs(n) ≤ 2**53，±2**53 可收。"""
    contract = {"win": (-(2 ** 53), 2 ** 53), "loss": (-1.5, 0.0), "time": (-1.0, 1.0)}
    bounds = sp._validated_support_contract(contract)
    assert bounds["win"] == (-(2.0 ** 53), 2.0 ** 53)
    assert all(type(x) is float for pair in bounds.values() for x in pair)
    sp.PlanBook(support=contract)
    assert sp.check_support("win", 2 ** 53, contract) is None
    assert sp.check_support("win", -(2 ** 53), contract) is None


_OUTSIDE_IDS = ["2pow53+1", "2pow53+2", "2pow54", "1e16", "neg-2pow53+2", "1pow400"]


@pytest.mark.parametrize("entry", list(_ALL_ENTRIES))
@pytest.mark.parametrize("n", [2 ** 53 + 1, 2 ** 53 + 2, 2 ** 54, 10 ** 16,
                               -(2 ** 53 + 2), 10 ** 400], ids=_OUTSIDE_IDS)
def test_integer_endpoint_outside_research_interval_is_named_as_such(entry, n):
    """N-3：区间之外的整数端点（含可精确表示的 2**53+2、2**54、10**16）五处入口都拒，拒因与共用校验
    逐字相同，点名「超出研究端整数区间」——不再把可精确表示的整数误报为转换有损。"""
    contract = {"win": (0.0, n), "loss": (-1.5, 0.0), "time": (-1.0, 1.0)}
    with pytest.raises(ValueError) as shared:
        sp._validated_support_contract(dict(contract))
    with pytest.raises(ValueError) as ei:
        _ALL_ENTRIES[entry](dict(contract), 1.0)
    message = str(ei.value)
    assert message == str(shared.value)
    assert f"support['win'] 上端 超出研究端整数区间" in message
    assert repr(n) in message
    assert "有损" not in message and "溢出" not in message


class _FloatSubclass(float):
    """float 子类：契约端点出口须归一为内建 float（位串不变）。"""


class _FloatSubclassOverridingFloat(_FloatSubclass):
    """改写了 __float__ 的 float 子类：归一取的是**已验的**原始 binary64 值，不调用子类改写的 __float__。"""

    def __float__(self):
        return 1e308


def test_float_subclass_endpoints_are_normalized_to_builtin_float_with_same_bits():
    """N-6：已验的 float 子类在契约端点出口归一为内建 float——以子类实例断言类型与位串。位串是测试侧
    按 binary64 大端手写的十六进制（每 4 位一组；−0.0 的符号位保留），不经被测模块。"""
    contract = {"win": [_FloatSubclass(-0.0), _FloatSubclass(1.0000000000000002)],
                "loss": (_FloatSubclass(-2.0), _FloatSubclass(0.0)),
                "time": [_FloatSubclass(-1.0), _FloatSubclass(1.0)]}
    assert type(contract["win"][0]) is not float       # 前置：端点确是子类实例
    bits = ["8000 0000 0000 0000", "3ff0 0000 0000 0001",   # win：−0.0、1 + 2**−52
            "c000 0000 0000 0000", "0000 0000 0000 0000",   # loss：−2.0、0.0
            "bff0 0000 0000 0000", "3ff0 0000 0000 0000"]   # time：−1.0、1.0
    bits = [grouped.replace(" ", "") for grouped in bits]
    assert all(len(x) == 16 for x in bits)             # 前置：每条恰 8 字节
    bounds = sp._validated_support_contract(contract)
    assert all(type(x) is float for pair in bounds.values() for x in pair)
    assert [struct.pack(">d", x).hex() for pair in bounds.values() for x in pair] \
        == bits
    a, b_max = sp.validate_direct_lower_gross("v2a-k1", 0.5, contract)
    assert type(a) is float and type(b_max) is float
    assert [struct.pack(">d", a).hex(), struct.pack(">d", b_max).hex()] \
        == [bits[2], bits[1]]
    # 归一不调用子类改写的 __float__：取的是已验的原始 binary64 值。
    lying = {"win": [_FloatSubclassOverridingFloat(0.0), _FloatSubclassOverridingFloat(3.0)],
             "loss": (-1.5, 0.0), "time": (-1.0, 1.0)}
    assert sp._validated_support_contract(lying)["win"] == (0.0, 3.0)
