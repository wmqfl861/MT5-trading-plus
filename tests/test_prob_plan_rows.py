"""D127 生产端第四批④：行生产适配器（codex 2026-12-02 裁决第四节批次表第四批；T236-c 接口 §2.2–2.4）。

- `utc_open_date` / `day_ordinal` / `date_from_ordinal`：`day_id` 的唯一来源是触发信号根的 UTC 开盘日；
  核内整数固定 `date.fromisoformat(day_id).toordinal()`（裁决手例 `2026-12-02T03:00:00+05:00` →
  `2026-12-01`、核内 `739951`）。
- `signal_event_crosses_utc_day`：信号根与决策/成交跨 UTC 日的探测——`day_id` 仍取信号根日。
- `gross_r_exact` / `gross_r_from_engine_trade` / `check_support`：按 S3 对账毛 R（引擎 `Trade.gross` 已含
  点差与滑点）；可见收益须落在结局支持契约的闭区间内，越界即停、不裁剪。
- `PlanBook`：白名单放行并进入标签流程的触发**事前登记**（`register` 只收触发事实，签名里没有结局、
  也没有 `day_id`）；结算一次一件（`settle` 与 `settle_missing` 互斥）；缺失按 D-1 词表
  （`purge`、`end_of_data`、`followup_incomplete`）留标记不删行；同（局面, 动作, 计划日）特征冲突即拒；
  `finalize()` 构造真正的 `d61_v2a.PlanRow`（`day_id` = 核内 ordinal）交 `estimate_v2a`。
- 训练分母不得从 `enter` 记录倒推：计划日数只来自登记的计划行（含缺失行）；结局有、计划行无的结算
  由 `settle` 的 IndexError 与 `audit_settlement_keys_against_plan` 挡住，审计不建行。
- 真实产品产数仍归 T236-g；本文件只验合成域。
"""
from __future__ import annotations

import inspect
import struct
from datetime import date, datetime, timedelta, timezone

import pytest

from mt5quant.prob import d61_v2a
from mt5quant.prob import model_v2 as mv
from mt5quant.prob import plan_rows as pr
from mt5quant.prob.model_v2 import ModelSchemaError

SUPPORT = {"win": (0.0, 4.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)}   # 合成域契约（生成器同值）


def _bits(x) -> bytes:
    return struct.pack(">d", x)


def _day(i: int) -> str:
    return (date(2026, 1, 1) + timedelta(days=i)).isoformat()


def _signal(i: int, hour: int = 10) -> str:
    return f"{_day(i)}T{hour:02d}:00:00Z"


# ---------------------------------------------------------------- 词表


def test_vocab_matches_kernel_and_label_layer():
    assert pr.OUTCOMES == d61_v2a._OUTCOMES == ("win", "loss", "time")
    assert pr.PLAN_FEATURES == d61_v2a._FEATURES == ("f0", "f1", "na")
    assert pr.PLAN_SITUATIONS == ("S1", "S2") and pr.PLAN_ACTIONS == ("A1", "A2")
    assert pr.MISSING_REASONS == mv.MISSING_REASONS == ("purge", "end_of_data",
                                                         "followup_incomplete")


# ---------------------------------------------------------------- 信号根日期与 ordinal


def test_utc_open_date_ruling_hand_example():
    assert pr.utc_open_date("2026-12-02T03:00:00+05:00") == "2026-12-01"


def test_utc_open_date_accepts_z_string_and_aware_datetime():
    assert pr.utc_open_date("2026-12-01T23:00:00Z") == "2026-12-01"
    assert pr.utc_open_date("2026-12-01T22:59:59.500Z") == "2026-12-01"
    aware = datetime(2026, 12, 1, 18, 0, tzinfo=timezone(timedelta(hours=-5)))
    assert pr.utc_open_date(aware) == "2026-12-01"          # 23:00Z


@pytest.mark.parametrize("bad", [
    datetime(2026, 12, 1, 13, 0), "2026-12-01T13:00:00", "2026-12-01", "",
    "2026-12-01t13:00:00z", "not-a-time", 5, None,
])
def test_utc_open_date_rejects(bad):
    with pytest.raises(ModelSchemaError):
        pr.utc_open_date(bad)


def test_day_ordinal_ruling_hand_example():
    assert pr.day_ordinal("2026-12-01") == 739951 == date(2026, 12, 1).toordinal()
    assert pr.date_from_ordinal(739951) == "2026-12-01"


def test_day_ordinal_roundtrip_matches_stdlib():
    for i in range(0, 5100, 97):
        day_id = _day(i)
        assert pr.day_ordinal(day_id) == date.fromisoformat(day_id).toordinal()
        assert pr.date_from_ordinal(pr.day_ordinal(day_id)) == day_id


@pytest.mark.parametrize("bad", [
    "20261201", "2026-12-1", " 2026-12-01", "2026-12-01 ", "2026-13-01", "2026-02-30",
    "", None, 5, "2026-W01-1",
])
def test_day_ordinal_rejects_non_strict(bad):
    with pytest.raises(ModelSchemaError):
        pr.day_ordinal(bad)


@pytest.mark.parametrize("bad", [0, -1, True, 2.0, "3", None, date.max.toordinal() + 1])
def test_date_from_ordinal_rejects(bad):
    with pytest.raises(ModelSchemaError):
        pr.date_from_ordinal(bad)


def test_signal_event_crosses_utc_day_hand_example():
    assert pr.signal_event_crosses_utc_day("2026-12-01T23:00:00Z",
                                           "2026-12-02T00:30:00Z") is True


def test_signal_event_same_utc_day_is_not_crossing():
    signal = "2026-12-01T23:00:00Z"
    assert pr.signal_event_crosses_utc_day(signal, "2026-12-01T23:59:59Z") is False
    # 同一时刻的异写法（偏移形式）规范化后同日
    assert pr.signal_event_crosses_utc_day("2026-12-02T04:00:00+05:00",
                                           "2026-12-01T18:30:00-05:00") is False


def test_signal_event_crosses_rejects_naive_event():
    with pytest.raises(ModelSchemaError):
        pr.signal_event_crosses_utc_day("2026-12-01T23:00:00Z", datetime(2026, 12, 2, 0, 30))


# ---------------------------------------------------------------- 毛 R（S3）


def test_gross_r_exact():
    assert pr.gross_r_exact(100, 200) == 0.5
    assert pr.gross_r_exact(-90, 100) == -0.9
    assert pr.gross_r_exact(10 ** 6, 10 ** 6) == 1.0


@pytest.mark.parametrize("profit,risk", [
    (1.0, 0), (1.0, -100.0), (float("nan"), 100.0), (float("inf"), 100.0),
    (True, 100.0), ("1.0", 100.0), (None, 100.0), (1.0, float("nan")), (1.0, True), (1.0, 0.0),
    (10 ** 400, 100.0), (1.0, 10 ** 400),
])
def test_gross_r_exact_rejects(profit, risk):
    with pytest.raises(ModelSchemaError):
        pr.gross_r_exact(profit, risk)


def test_gross_r_from_engine_trade_hand_example():
    # T236-c 接口 §2.4 的签定算术向量：扣费前毛利 = gross + slippage_cost + spread_cost
    gross_r, net_r = pr.gross_r_from_engine_trade(gross=-90, slippage_cost=-5, spread_cost=-5,
                                                  commission=10, swap=2, initial_risk=100)
    assert _bits(gross_r) == _bits(-1.0)          # (−90 + (−5) + (−5)) / 100 = −100 / 100
    assert _bits(net_r) == _bits(-0.98)           # 引擎净额 = gross − commission + swap = −98


def test_gross_r_from_engine_trade_adds_back_costs_once_in_engine_sign():
    # 引擎 A 的 Trade 把滑点、点差记为**正的**拆分金额且已含在 gross 内
    # （engine_a：slippage_cost = (入场滑点 + 出场滑点) × 手数 × 合约大小）。
    # 价差 1、滑点 1 已从 10 里扣掉：扣费前毛利 = 8 + 1 + 1 = 10；净额 = 8 − 0.5。
    gross_r, net_r = pr.gross_r_from_engine_trade(gross=8.0, slippage_cost=1.0, spread_cost=1.0,
                                                  commission=0.5, swap=0.0, initial_risk=10.0)
    assert _bits(gross_r) == _bits(1.0) and _bits(net_r) == _bits(0.75)
    # 成本只扣一次：佣金与隔夜费不进毛 R
    gross_r2, net_r2 = pr.gross_r_from_engine_trade(gross=8.0, slippage_cost=1.0, spread_cost=1.0,
                                                    commission=5.0, swap=-2.0, initial_risk=10.0)
    assert _bits(gross_r2) == _bits(1.0) and _bits(net_r2) == _bits(0.1)


@pytest.mark.parametrize("over", [
    dict(gross=float("nan")), dict(slippage_cost=float("inf")), dict(spread_cost=-5.0,
                                                                     initial_risk=0),
    dict(commission=True), dict(swap=None), dict(initial_risk=-1.0),
    dict(gross=1.7976931348623157e308, slippage_cost=1.7976931348623157e308),
    dict(gross=-1.7976931348623157e308, commission=1.7976931348623157e308),
])
def test_gross_r_from_engine_trade_rejects(over):
    kw = dict(gross=-90, slippage_cost=-5, spread_cost=-5, commission=10, swap=2, initial_risk=100)
    kw.update(over)
    with pytest.raises(ModelSchemaError):
        pr.gross_r_from_engine_trade(**kw)


def test_check_support_closed_interval_endpoints_accepted():
    assert pr.check_support("win", 0.0, SUPPORT) == 0.0
    assert pr.check_support("win", 4.0, SUPPORT) == 4.0
    assert pr.check_support("loss", -2.0, SUPPORT) == -2.0
    assert pr.check_support("loss", 0.0, SUPPORT) == 0.0
    assert pr.check_support("time", 1, SUPPORT) == 1.0      # 无损整数转浮点


@pytest.mark.parametrize("outcome,value", [
    ("win", -0.01), ("win", 4.01), ("loss", 0.01), ("loss", -2.01), ("time", 1.5), ("time", -1.5),
])
def test_check_support_outside_rejected_with_value_in_message(outcome, value):
    with pytest.raises(ModelSchemaError, match=repr(value)) as e:
        pr.check_support(outcome, value, SUPPORT)
    assert outcome in str(e.value)


@pytest.mark.parametrize("outcome,value", [("WIN", 1.0), ("", 1.0), (None, 1.0), ("win", float("nan")),
                                           ("win", True), ("win", "1.0"), ("win", None),
                                           ("win", 10 ** 400)])
def test_check_support_rejects_bad_outcome_or_value(outcome, value):
    with pytest.raises(ModelSchemaError):
        pr.check_support(outcome, value, SUPPORT)


def test_check_support_rejects_invalid_support():
    with pytest.raises(ModelSchemaError):
        pr.check_support("win", 1.0, {"win": (0.0, 4.0)})          # 缺结局
    with pytest.raises(ModelSchemaError):
        pr.check_support("win", 1.0, {"win": (4.0, 0.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)})


# ---------------------------------------------------------------- 计划行书：构造


def test_plan_book_requires_explicit_support():
    with pytest.raises(TypeError):
        pr.PlanBook()                               # 真实支持集须显式给出（S4）；不默认合成域


@pytest.mark.parametrize("bad", [
    None, "support", {"win": (0.0, 4.0)}, {"win": (0.0, 4.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0),
                                           "extra": (0.0, 1.0)},
    {"win": (0.0, 4.0), "loss": (0.0, -2.0), "time": (-1.0, 1.0)},
    {"win": (0.0, 4.0), "loss": (-2.0, -2.0), "time": (-1.0, 1.0)},        # 核要求严格 lo < hi
    {"win": (0.0, float("nan")), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)},
    {"win": (False, 4.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)},
    {"win": (0.0,), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)},
    {"win": [0.0, 4.0, 1.0], "loss": (-2.0, 0.0), "time": (-1.0, 1.0)},
    {"win": ("0", "4"), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)},
])
def test_plan_book_support_validation(bad):
    with pytest.raises(ModelSchemaError):
        pr.PlanBook(support=bad)


def test_plan_book_support_converts_and_is_isolated():
    given = {"win": (0, 4), "loss": (-2, 0), "time": (-1, 1)}
    book = pr.PlanBook(support=given)
    assert book.support == SUPPORT
    assert all(type(v) is float for pair in book.support.values() for v in pair)
    given["win"] = (9.0, 99.0)                     # 改调用方的字典不影响计划行书
    assert book.support["win"] == (0.0, 4.0)
    book.support["loss"] = (0.0, 1.0)              # 返回的是副本
    assert book.support["loss"] == (-2.0, 0.0)


# ---------------------------------------------------------------- 登记事前


def test_register_returns_sequential_ids_and_rows_snapshot():
    book = pr.PlanBook(support=SUPPORT)
    assert book.register(_signal(0), situation="S1", action="A1", feature="f0") == 0
    assert book.register(_signal(1), situation="S2", action="A2", feature="na") == 1
    rows = book.rows()
    assert [r.row_id for r in rows] == [0, 1]
    assert (rows[0].day_id, rows[0].day_ordinal) == ("2026-01-01", date(2026, 1, 1).toordinal())
    assert rows[0].crosses_decision_day is False and rows[0].fill_utc is None
    assert book.rows() is not book.rows() and book.rows() == rows


def test_register_day_id_follows_signal_root_when_events_cross_utc_day():
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register("2026-12-01T23:00:00Z", situation="S1", action="A1", feature="f0",
                        decision_utc="2026-12-02T00:30:00Z")
    row = book.rows()[rid]
    assert row.day_id == "2026-12-01" and row.day_ordinal == 739951     # 仍取信号根日
    assert row.crosses_decision_day is True and row.crosses_fill_day is False
    assert row.decision_utc == "2026-12-02T00:30:00Z" and row.fill_utc is None
    assert book.crossing_rows() == (rid,)
    # 决策与成交都跨日（成交以偏移形式给出，规范化后仍是 12-02）
    rid2 = book.register("2026-12-01T22:00:00Z", situation="S1", action="A1", feature="f0",
                         decision_utc="2026-12-02T00:30:00Z",
                         fill_utc="2026-12-02T05:30:00+05:00")
    row2 = book.rows()[rid2]
    assert row2.day_ordinal == 739951 and row2.crosses_decision_day is True
    assert row2.crosses_fill_day is True and row2.fill_utc == "2026-12-02T00:30:00Z"
    assert book.crossing_rows() == (rid, rid2)
    # 同一 UTC 日内的事件不跨日：23:30Z 的决策仍在 12-01
    rid3 = book.register("2026-12-01T22:00:00Z", situation="S1", action="A1", feature="f0",
                         decision_utc="2026-12-01T23:30:00Z")
    assert book.rows()[rid3].crosses_decision_day is False


def test_register_same_day_multiple_triggers_share_one_planned_day():
    book = pr.PlanBook(support=SUPPORT)
    book.register("2026-12-01T10:00:00Z", situation="S1", action="A1", feature="f0")
    book.register("2026-12-01T15:00:00Z", situation="S1", action="A1", feature="f0")
    book.register("2026-12-01T16:00:00Z", situation="S2", action="A1", feature="f1")
    c = book.counts(situation="S1", action="A1", feature="f0")
    assert (c.row_count, c.planned_days, c.visible_days) == (2, 1, 0)


def test_register_feature_conflict_rejected_atomically():
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(3), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError, match="特征冲突"):
        book.register(_signal(3, 14), situation="S1", action="A1", feature="f1")
    assert len(book.rows()) == 1
    # 别的动作同日不受影响
    book.register(_signal(3, 15), situation="S1", action="A2", feature="f1")
    assert len(book.rows()) == 2


@pytest.mark.parametrize("cell", [
    ("S3", "A1", "f0"), ("S1", "A3", "f0"), ("S1", "A1", "f2"), ("", "A1", "f0"),
    ("s1", "A1", "f0"), (1, "A1", "f0"), ("S1", None, "f0"), ("S1", "A1", None),
])
def test_register_rejects_non_whitelisted(cell):
    book = pr.PlanBook(support=SUPPORT)
    with pytest.raises(ModelSchemaError):
        book.register(_signal(0), situation=cell[0], action=cell[1], feature=cell[2])
    assert book.rows() == ()


def test_register_rejects_naive_or_bad_event_times_and_stays_atomic():
    book = pr.PlanBook(support=SUPPORT)
    with pytest.raises(ModelSchemaError):
        book.register(_signal(0), situation="S1", action="A1", feature="f0",
                      decision_utc="2026-01-01T12:00:00")             # 无偏移
    with pytest.raises(ModelSchemaError, match="早于"):
        book.register(_signal(1), situation="S1", action="A1", feature="f0",
                      fill_utc="2026-01-01T09:00:00Z")               # 早于信号根开盘
    assert book.rows() == ()                                           # 坏登记不留半行
    book.register(_signal(0), situation="S1", action="A1", feature="f1")   # 特征表未被污染
    assert len(book.rows()) == 1


def test_register_rejects_decision_before_signal():
    # 裁决第 12 项的误取日期回归探测的另一面：决策不能早于信号根开盘
    book = pr.PlanBook(support=SUPPORT)
    with pytest.raises(ModelSchemaError, match="早于"):
        book.register("2026-12-01T23:00:00Z", situation="S1", action="A1", feature="f0",
                      decision_utc="2026-12-01T22:59:59Z")
    with pytest.raises(ModelSchemaError, match="早于"):
        book.register("2026-12-01T23:00:00Z", situation="S2", action="A2", feature="f1",
                      decision_utc="2026-12-01T10:00:00Z", fill_utc="2026-12-02T00:30:00Z")
    assert book.rows() == ()
    # 同一时刻不算早于（bar 收盘 = 下一根开盘的口径），放行
    book.register("2026-12-01T23:00:00Z", situation="S1", action="A1", feature="f0",
                  decision_utc="2026-12-01T23:00:00Z")
    assert len(book.rows()) == 1


def test_register_rejects_fill_before_decision():
    book = pr.PlanBook(support=SUPPORT)
    with pytest.raises(ModelSchemaError, match="早于"):
        book.register(_signal(0), situation="S1", action="A1", feature="f0",
                      decision_utc="2026-01-01T12:00:00Z", fill_utc="2026-01-01T11:00:00Z")
    assert book.rows() == ()
    # 同一时刻不算早于（bar 收盘 = 下一根开盘的口径），放行
    book.register(_signal(0), situation="S2", action="A2", feature="f0",
                  decision_utc="2026-01-01T12:00:00Z", fill_utc="2026-01-01T12:00:00Z")
    assert len(book.rows()) == 1


def test_register_time_order_compares_moments_not_canonical_strings():
    # 时刻序按解析后的时刻比较，不按规范串的字典序：带亚秒的规范串
    # 「…T23:00:00.500000Z」在字典序上排在「…T23:00:00Z」之前（"." < "Z"），
    # 时刻上却晚半秒——必须放行；真正更早的亚秒时刻照旧拒。
    book = pr.PlanBook(support=SUPPORT)
    book.register("2026-12-01T23:00:00Z", situation="S1", action="A1", feature="f0",
                  decision_utc="2026-12-01T23:00:00.500000Z")      # 亚秒决策晚于整秒信号根
    book.register("2026-12-01T23:00:00Z", situation="S2", action="A2", feature="f0",
                  fill_utc="2026-12-01T23:00:00.500000Z")         # 只给成交：亚秒成交晚于整秒信号根
    book.register("2026-12-01T23:00:00Z", situation="S1", action="A2", feature="f0",
                  decision_utc="2026-12-01T23:00:00.500000Z",
                  fill_utc="2026-12-01T23:00:00.500000Z")         # 成交与亚秒决策同时刻放行
    assert len(book.rows()) == 3
    with pytest.raises(ModelSchemaError, match="早于"):
        book.register("2026-12-01T23:00:00.500000Z", situation="S2", action="A1", feature="f0",
                      decision_utc="2026-12-01T23:00:00Z")        # 整秒决策早于半秒信号根——拒
    assert len(book.rows()) == 3


@pytest.mark.parametrize("cell", [
    ("S3", "A1", "f0"), ("S1", "A3", "f0"), ("S1", "A1", "f2"), ("", "A1", "f0"),
    ("s1", "A1", "f0"), (1, "A1", "f0"), ("S1", None, "f0"), ("S1", "A1", None),
])
def test_counts_rejects_non_whitelisted(cell):
    # 参考实现对未知格返回全零计数；生产端 fail-closed——白名单之外的格不可查询
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError):
        book.counts(situation=cell[0], action=cell[1], feature=cell[2])


def test_register_feature_conflict_leaves_feature_table_unpolluted():
    # 特征冲突被拒后特征表未被污染：原特征仍可再登记，冲突特征再登记仍被拒
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(3), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError, match="特征冲突"):
        book.register(_signal(3, 14), situation="S1", action="A1", feature="f1")
    book.register(_signal(3, 15), situation="S1", action="A1", feature="f0")    # 原特征可再登记
    with pytest.raises(ModelSchemaError, match="特征冲突"):
        book.register(_signal(3, 16), situation="S1", action="A1", feature="f1")  # 冲突特征仍被拒
    assert [r.feature for r in book.rows()] == ["f0", "f0"]


def test_register_signature_has_no_outcome_and_no_day_id():
    params = inspect.signature(pr.PlanBook.register).parameters
    assert list(params) == ["self", "signal_bar_open_utc", "situation", "action", "feature",
                            "decision_utc", "fill_utc"]
    assert params["signal_bar_open_utc"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert all(params[k].kind is inspect.Parameter.KEYWORD_ONLY for k in
               ("situation", "action", "feature", "decision_utc", "fill_utc"))


# ---------------------------------------------------------------- 结算


def test_settle_visible_outcome_reflected_in_rows_and_finalize():
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    book.settle(rid, "win", 1.5)
    row = book.rows()[rid]
    assert row.settled is True and row.outcome == "win" and _bits(row.gross_r) == _bits(1.5)
    assert row.missing_reason is None
    plan = book.finalize()
    assert plan == (d61_v2a.PlanRow(day_id=row.day_ordinal, situation="S1", action="A1",
                                    feature="f0", outcome="win", gross_r=1.5),)


@pytest.mark.parametrize("first,second", [
    (("settle", ("win", 1.0)), ("settle", ("loss", -1.0))),
    (("settle", ("win", 1.0)), ("settle_missing", ("purge",))),
    (("settle_missing", ("end_of_data",)), ("settle", ("win", 1.0))),
    (("settle_missing", ("followup_incomplete",)), ("settle_missing", ("purge",))),
])
def test_settlement_is_single_use_and_exclusive(first, second):
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    getattr(book, first[0])(rid, *first[1])
    with pytest.raises(ModelSchemaError, match="已结算|已标缺失"):
        getattr(book, second[0])(rid, *second[1])


@pytest.mark.parametrize("outcome,gross", [
    ("WIN", 1.0), ("", 1.0), (None, 1.0), ("win", float("nan")), ("win", float("inf")),
    ("win", True), ("win", "1.0"), ("win", None), ("win", -0.5), ("loss", 0.5),
])
def test_settle_rejects_bad_outcome_or_gross(outcome, gross):
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError):
        book.settle(rid, outcome, gross)
    assert book.rows()[rid].settled is False          # 拒绝不改行


def test_settle_unknown_row_raises_index_error_and_adds_nothing():
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(IndexError, match="名单先于结局"):
        book.settle(5, "win", 1.0)
    with pytest.raises(IndexError, match="名单先于结局"):
        book.settle(1, "win", 1.0)                  # 恰为行数：同样不在计划行书里，受控消息
    assert len(book.rows()) == 1                      # 不得事后建行
    with pytest.raises(IndexError, match="名单先于结局"):
        book.settle_missing(1, "purge")


@pytest.mark.parametrize("bad", [-1, True, 1.0, "0", None])
def test_settle_rejects_bad_row_id(bad):
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError):
        book.settle(bad, "win", 1.0)


def test_settle_from_engine_trade_hand_example():
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    gross_r, net_r = book.settle_from_engine_trade(
        rid, "loss", gross=-90, slippage_cost=-5, spread_cost=-5, commission=10, swap=2,
        initial_risk=100)
    assert _bits(gross_r) == _bits(-1.0) and _bits(net_r) == _bits(-0.98)
    assert _bits(book.rows()[rid].gross_r) == _bits(-1.0)      # 入核的是毛 R


def test_settle_from_engine_trade_outside_support_changes_nothing():
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError):
        book.settle_from_engine_trade(rid, "win", gross=500, slippage_cost=0, spread_cost=0,
                                      commission=0, swap=0, initial_risk=100)
    assert book.rows()[rid].settled is False


# ---------------------------------------------------------------- 缺失


@pytest.mark.parametrize("reason", ["purge", "end_of_data", "followup_incomplete"])
def test_settle_missing_keeps_row_with_none_none(reason):
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    book.settle_missing(rid, reason)
    row = book.rows()[rid]
    assert row.settled is False and row.missing_reason == reason
    assert (row.outcome, row.gross_r) == (None, None)
    assert book.finalize()[0].outcome is None and book.finalize()[0].gross_r is None
    c = book.counts(situation="S1", action="A1", feature="f0")
    assert (c.row_count, c.planned_days, c.visible_days, c.missing_count) == (1, 1, 0, 1)


@pytest.mark.parametrize("reason", ["end-of-data", "purge ", "", None, "na", "END_OF_DATA", 1])
def test_settle_missing_rejects_reason_outside_vocabulary(reason):
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(ModelSchemaError):
        book.settle_missing(rid, reason)
    assert book.rows()[rid].missing_reason is None


# ---------------------------------------------------------------- 核形行与计数


def test_rows_snapshot_is_frozen():
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(0), situation="S1", action="A1", feature="f0")
    with pytest.raises(Exception):
        book.rows()[0].outcome = "win"


def test_counts_hand_example():
    book = pr.PlanBook(support=SUPPORT)
    a = book.register(_signal(0, 1), situation="S1", action="A1", feature="f0")
    book.register(_signal(0, 2), situation="S1", action="A1", feature="f0")
    b = book.register(_signal(1), situation="S1", action="A1", feature="f0")
    book.register(_signal(2), situation="S1", action="A1", feature="f0")       # 未结算
    book.register(_signal(2, 3), situation="S1", action="A2", feature="f0")    # 另一格，不计
    book.settle(a, "win", 0.5)
    book.settle_missing(a + 1, "purge")
    book.settle(b, "loss", -0.5)
    c = book.counts(situation="S1", action="A1", feature="f0")
    assert isinstance(c, d61_v2a.LayerCounts)
    assert (c.row_count, c.planned_days, c.visible_days, c.outcome_counts, c.missing_count) \
        == (4, 3, 2, (1, 1, 0), 2)


def test_counts_match_kernel_aggregate_on_mixed_book():
    # 计划行书的计数口径必须与核自己的 _aggregate 逐项相同（含缺失行与未结算行）。
    # 同（局面, 动作, 计划日）只能有一个特征：5 的倍数日登记 f1，其余日登记 f0。
    book = pr.PlanBook(support=SUPPORT)
    outcomes = (("win", 0.8), ("loss", -0.6), ("time", 0.1))
    for i in range(60):
        feature = "f1" if i % 5 == 0 else "f0"
        if i % 4 == 0:
            a = book.register(_signal(i, 1), situation="S1", action="A1", feature=feature)
            b = book.register(_signal(i, 2), situation="S1", action="A1", feature=feature)
            book.settle(a, "win", 0.5)
            book.settle_missing(b, "purge")
        elif i % 7 == 0:
            book.register(_signal(i), situation="S1", action="A1", feature=feature)      # 未结算
        else:
            rid = book.register(_signal(i), situation="S1", action="A1", feature=feature)
            outcome, value = outcomes[i % 3]
            book.settle(rid, outcome, value)
    result = pr.estimate_from_book(book, query=("S1", "A1", "f0"))
    f0 = book.counts(situation="S1", action="A1", feature="f0")
    f1 = book.counts(situation="S1", action="A1", feature="f1")
    assert f0 == result.cell
    assert book.counts(situation="S1", action="A1", feature="f1").visible_days > 0
    parent = result.parent
    # 手算：f0 日 = 非 5 的倍数共 48 日（其中 4 的倍数 12 日各两行、7 的倍数 5 日未结算、其余 31 日可见）
    assert (f0.planned_days, f0.row_count, f0.visible_days, f0.missing_count) == (48, 60, 43, 17)
    # f1 日 = 5 的倍数共 12 日（其中 4 的倍数 3 日各两行、35 日未结算、其余 8 日可见）
    assert (f1.planned_days, f1.row_count, f1.visible_days, f1.missing_count) == (12, 15, 11, 4)
    assert f0.planned_days + f1.planned_days == parent.planned_days == 60   # 两特征计划日不重合
    assert f0.row_count + f1.row_count == parent.row_count
    assert f0.visible_days + f1.visible_days == parent.visible_days
    assert f0.missing_count + f1.missing_count == parent.missing_count
    assert tuple(a + b for a, b in zip(f0.outcome_counts, f1.outcome_counts)) == parent.outcome_counts


def test_s2_a1_rows_register_and_pool_but_are_not_queryable():
    book = pr.PlanBook(support=SUPPORT)
    for i in range(120):
        rid = book.register(_signal(i), situation="S2", action="A1", feature="f0")
        book.settle(rid, "win", 0.5)
    for i in range(3):
        rid = book.register(_signal(200 + i), situation="S1", action="A1", feature="f0")
        book.settle(rid, "loss", -0.5)
    assert book.counts(situation="S2", action="A1", feature="f0").visible_days == 120
    with pytest.raises(ModelSchemaError):
        pr.estimate_from_book(book, query=("S2", "A1", "f0"))
    result = pr.estimate_from_book(book, query=("S1", "A1", "f0"))
    assert (result.action.row_count, result.action.visible_days) == (123, 123)   # 入动作层池
    assert (result.cell.visible_days, result.target_days) == (3, 3)
    assert result.selected_layer == "action"


def test_action_layer_days_are_shared_across_situations_in_kernel():
    # 核的动作层按计划日跨局面合并：同一日既有 S2:A1 又有 S1:A1 的可见行，只算一个可见日
    book = pr.PlanBook(support=SUPPORT)
    for i in range(5):
        a = book.register(_signal(i, 1), situation="S2", action="A1", feature="f0")
        b = book.register(_signal(i, 2), situation="S1", action="A1", feature="f0")
        book.settle(a, "win", 0.5)
        book.settle(b, "loss", -0.5)
    result = pr.estimate_from_book(book, query=("S1", "A1", "f0"))
    assert (result.action.row_count, result.action.planned_days, result.action.visible_days) == (10, 5, 5)


def test_finalize_rows_are_kernel_rows_with_builtin_int_ordinals():
    book = pr.PlanBook(support=SUPPORT)
    rid = book.register("2026-12-01T10:00:00Z", situation="S2", action="A2", feature="na")
    book.settle(rid, "time", 0.25)
    (row,) = book.finalize()
    assert type(row) is d61_v2a.PlanRow
    assert type(row.day_id) is int and row.day_id == 739951
    assert (row.situation, row.action, row.feature, row.outcome) == ("S2", "A2", "na", "time")
    assert _bits(row.gross_r) == _bits(0.25)


def test_finalize_keeps_registration_order_with_distinguishable_rows():
    # 行序是调用方可观察的契约：多行、内容可区分，登记序既不是按日序也不是按格序
    plan = [  # (计划日序号, 局面, 动作, 特征, 结算)
        (4, "S2", "A2", "f0", ("win", 1.5)),
        (1, "S1", "A1", "f0", ("loss", -0.5)),
        (4, "S1", "A1", "f1", ("missing", "purge")),
        (2, "S2", "A1", "na", ("win", 0.25)),
        (1, "S2", "A2", "f0", ("time", 0.0)),
    ]
    book = pr.PlanBook(support=SUPPORT)
    ids = [book.register(_signal(day), situation=s, action=a, feature=f)
           for day, s, a, f, _ in plan]
    assert ids == [0, 1, 2, 3, 4]
    for rid, (_, _, _, _, (kind, value)) in zip(ids, plan):
        if kind == "missing":
            book.settle_missing(rid, value)
        else:
            book.settle(rid, kind, value)
    rows = book.rows()
    assert [r.day_id for r in rows] == [_day(4), _day(1), _day(4), _day(2), _day(1)]
    assert [(r.situation, r.action, r.feature) for r in rows] == [(s, a, f) for _, s, a, f, _ in plan]
    assert [(r.outcome, r.gross_r, r.missing_reason) for r in rows] == [
        ("win", 1.5, None), ("loss", -0.5, None), (None, None, "purge"),
        ("win", 0.25, None), ("time", 0.0, None)]
    finalized = book.finalize()
    assert [(r.day_id, r.situation, r.action, r.feature, r.outcome, r.gross_r) for r in finalized] == [
        (rows[i].day_ordinal, s, a, f, rows[i].outcome, rows[i].gross_r)
        for i, (_, s, a, f, _) in enumerate(plan)]
    assert finalized != finalized[::-1]                       # 反转登记序的变异必须被拒
    assert finalized != tuple(sorted(finalized, key=lambda r: (r.day_id, r.situation, r.feature)))


def test_planned_days_not_derived_from_enter_records():
    # 三天都登记了计划行，只有一天有可见结局：训练分母（计划日数）仍是 3
    book = pr.PlanBook(support=SUPPORT)
    ids = [book.register(_signal(i), situation="S1", action="A1", feature="f0") for i in range(3)]
    book.settle(ids[1], "win", 1.0)
    c = book.counts(situation="S1", action="A1", feature="f0")
    assert (c.planned_days, c.visible_days) == (3, 1)
    result = pr.estimate_from_book(book, query=("S1", "A1", "f0"))
    assert result.target_days == 3 and result.selected_layer == "action"


def test_crossing_rows_lists_only_rows_whose_events_cross():
    book = pr.PlanBook(support=SUPPORT)
    book.register("2026-12-01T10:00:00Z", situation="S1", action="A1", feature="f0",
                  decision_utc="2026-12-01T10:05:00Z")
    rid = book.register("2026-12-01T23:00:00Z", situation="S1", action="A1", feature="f0",
                        decision_utc="2026-12-02T00:30:00Z")
    book.register("2026-12-02T10:00:00Z", situation="S1", action="A1", feature="f0")
    assert book.crossing_rows() == (rid,)


# ---------------------------------------------------------------- 审计：结局有、计划行无


def test_audit_returns_orphans_as_given_and_adds_no_rows():
    book = pr.PlanBook(support=SUPPORT)
    book.register(_signal(0), situation="S1", action="A1", feature="f0")
    known = ("2026-01-01", "S1", "A1", "f0")
    orphan1 = ("2026-01-02", "S1", "A1", "f0")
    orphan2 = ("2026-01-01", "S2", "A1", "f0")
    out = pr.audit_settlement_keys_against_plan(book, [known, orphan1, orphan2])
    assert out == (orphan1, orphan2) and out[0] is orphan1 and out[1] is orphan2
    assert len(book.rows()) == 1


@pytest.mark.parametrize("key", [
    ("2026-01-01", "S1", "A1"), ("2026-01-01", "S1", "A1", "f0", "x"), "abcd",
    (1, "S1", "A1", "f0"), ("2026-01-01", "S1", "A1", 5), None,
])
def test_audit_rejects_bad_key_shape(key):
    book = pr.PlanBook(support=SUPPORT)
    with pytest.raises(TypeError):
        pr.audit_settlement_keys_against_plan(book, [key])


def test_audit_rejects_invalid_day_id_and_non_book():
    book = pr.PlanBook(support=SUPPORT)
    with pytest.raises(ModelSchemaError):
        pr.audit_settlement_keys_against_plan(book, [("20260101", "S1", "A1", "f0")])
    with pytest.raises(TypeError):
        pr.audit_settlement_keys_against_plan(None, [])


# ---------------------------------------------------------------- 交核


def _book_with_visible_days(n_days: int) -> pr.PlanBook:
    book = pr.PlanBook(support=SUPPORT)
    outcomes = (("win", 0.8), ("loss", -0.6), ("time", 0.1))
    for i in range(n_days):
        rid = book.register(_signal(i), situation="S1", action="A1", feature="f0")
        outcome, value = outcomes[i % 3]
        book.settle(rid, outcome, value)
    return book


def test_estimate_from_book_equals_kernel_on_finalized_rows():
    book = _book_with_visible_days(120)
    via_book = pr.estimate_from_book(book, query=("S1", "A1", "f0"))
    direct = d61_v2a.estimate_v2a(book.finalize(), query=("S1", "A1", "f0"), support=SUPPORT)
    assert via_book == direct
    assert via_book.selected_layer == "cell" and via_book.target_days == 120


def test_estimate_from_book_accepts_missing_rows_as_kernel_does():
    book = _book_with_visible_days(120)
    rid = book.register(_signal(400), situation="S1", action="A1", feature="f0")
    book.settle_missing(rid, "end_of_data")
    result = pr.estimate_from_book(book, query=("S1", "A1", "f0"))
    assert result.target_days == 121 and result.cell.missing_count == 1


@pytest.mark.parametrize("over", [
    dict(query=("S2", "A1", "f0")), dict(query=("S1", "A1", "f2")), dict(query="S1"),
    dict(query=("S1", "A1", "f0"), lb_z=2.0),
])
def test_estimate_from_book_rejects_non_whitelisted_or_nonunit_z(over):
    book = _book_with_visible_days(3)
    with pytest.raises(ModelSchemaError):
        pr.estimate_from_book(book, **over)


def test_estimate_from_book_requires_plan_book():
    with pytest.raises(TypeError):
        pr.estimate_from_book("book", query=("S1", "A1", "f0"))
