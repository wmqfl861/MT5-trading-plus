"""D127 生产端第四批④：稀疏格计划行的生产端行适配器（合成域内验证）。

白名单放行并进入标签流程的触发在此**事前登记**（名单先于结局，T236-a §6.1 P1）；
`day_id` 只取触发信号根的 UTC 开盘日，经 :func:`day_ordinal` 转成核内整数；按 D-1
留缺失、按 S3 对账毛 R；:meth:`PlanBook.finalize` 构造真正的
:class:`mt5quant.prob.d61_v2a.PlanRow` 交 ``estimate_v2a``。训练分母（计划日数）
只来自登记的计划行，不得从 ``enter`` 记录倒推。真实产品产数仍归 T236-g；本模块
只在合成域验证——支持契约须由调用方显式给出，不带合成域默认值（S4）。

接口与 T236-c 规格 §2.2–2.4 一致（``docs/research/t236-c-interfaces.md``），口径照录
研究侧参考实现 ``scripts/research/t236/sparse.py``。与参考实现的差别：
``PlanBook`` 的支持契约是必填关键字参数（不带合成域默认值）；``register`` 多收
``decision_utc``／``fill_utc`` 两个可选时刻并核时刻序，书上多 ``crossing_rows()`` 与
``settle_from_engine_trade()``；schema 类拒绝统一为
:class:`~mt5quant.prob.model_v2.ModelSchemaError`（越界 ``row_id`` 仍是 IndexError、
形状错误仍是 TypeError）；超出 binary64 的大整数与金额相加溢出也受控拒绝。
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timezone

from mt5quant.prob import d61_v2a
from mt5quant.prob.model_v2 import (MISSING_REASONS, _err, _instant,
                                    _require_binary64, _require_finite,
                                    _require_int, _require_str,
                                    validate_day_id)

#: 白名单的格词表（K14：三对 × 三特征；`S2:A1` 的行可登记、入池，但不可作查询格）。
PLAN_SITUATIONS: tuple[str, str] = ("S1", "S2")
PLAN_ACTIONS: tuple[str, str] = ("A1", "A2")
PLAN_FEATURES: tuple[str, str, str] = d61_v2a._FEATURES
OUTCOMES: tuple[str, str, str] = d61_v2a._OUTCOMES


# --------------------------------------------------------------- 日期与 ordinal


def _moment(value, name: str) -> tuple[str, datetime]:
    """时刻入参 →（规范 Z 串，UTC datetime）。比较时刻用 datetime、不用字符串序：
    带亚秒与不带亚秒的规范串字典序与时间序不一致。"""
    text = _instant(value, name)
    return text, datetime.fromisoformat(text[:-1]).replace(tzinfo=timezone.utc)


def _utc_date(moment: datetime) -> str:
    return moment.date().isoformat()


def utc_open_date(value) -> str:
    """触发信号根的 UTC 开盘日——`day_id` 的唯一来源。收 tz-aware datetime 或带
    偏移的 RFC 3339 串；naive、无偏移、解析失败一律拒（裁决手例：
    `2026-12-02T03:00:00+05:00` → `2026-12-01`）。"""
    return _utc_date(_moment(value, "signal_bar_open_utc")[1])


def day_ordinal(day_id) -> int:
    """外部 `YYYY-MM-DD` → 核内整数的唯一转换：`date.fromisoformat(day_id).toordinal()`
    （手例 `2026-12-01` → `739951`）。所有局面、动作共用，禁止各格各自编号。"""
    return date.fromisoformat(validate_day_id(day_id)).toordinal()


def date_from_ordinal(ordinal) -> str:
    """核内整数 → 外部 `YYYY-MM-DD`（:func:`day_ordinal` 的逆；范围 1..`date.max`）。"""
    return date.fromordinal(_require_int(ordinal, "day ordinal", minimum=1,
                                         maximum=date.max.toordinal())).isoformat()


def signal_event_crosses_utc_day(signal, event) -> bool:
    """信号根与后续决策／成交是否跨 UTC 日（裁决第 12 项的误取日期回归探测；
    `day_id` 仍取信号根日）。"""
    return _utc_date(_moment(signal, "signal_bar_open_utc")[1]) != _utc_date(
        _moment(event, "event")[1])


# --------------------------------------------------------------- 毛 R（S3）


def _finite(value, name: str) -> float:
    """有限数校验；超出 binary64 范围的大整数在 `math.isfinite` 处抛 OverflowError，
    一并收为 ModelSchemaError（fail-closed 的错误类型不外溢）。"""
    try:
        return _require_finite(value, name)
    except OverflowError as e:
        raise _err(f"{name} 的整数超出 binary64 范围（溢出），收到 {value!r}") from e


def gross_r_exact(profit, initial_risk) -> float:
    """毛 R = 扣费前毛利（账户货币）÷ 初始风险金额（S3；风险金额须 > 0）。"""
    value = _finite(profit, "profit")
    risk = _finite(initial_risk, "initial_risk")
    if risk <= 0.0:
        raise _err(f"initial_risk 须 > 0，收到 {initial_risk!r}")
    return value / risk


def gross_r_from_engine_trade(*, gross, slippage_cost, spread_cost, commission,
                              swap, initial_risk) -> tuple[float, float]:
    """从引擎 A 的 Trade 字段对账毛 R 与净 R（S3 读码结论）：`gross` 已含点差与
    滑点，故 扣费前毛利 = `gross + slippage_cost + spread_cost`；引擎净额 =
    `gross − commission + swap`；各除以初始风险金额。止损越幅损失属毛收益的
    负向部分、成本只扣一次。"""
    vals = {name: _finite(value, name) for name, value in (
        ("gross", gross), ("slippage_cost", slippage_cost),
        ("spread_cost", spread_cost), ("commission", commission),
        ("swap", swap), ("initial_risk", initial_risk))}
    if vals["initial_risk"] <= 0.0:
        raise _err(f"initial_risk 须 > 0，收到 {initial_risk!r}")
    gross_profit = vals["gross"] + vals["slippage_cost"] + vals["spread_cost"]
    net_profit = vals["gross"] - vals["commission"] + vals["swap"]
    if not (math.isfinite(gross_profit) and math.isfinite(net_profit)):
        raise _err("引擎 Trade 金额相加溢出 binary64，无法对账毛 R 与净 R")
    risk = vals["initial_risk"]
    return gross_profit / risk, net_profit / risk


# --------------------------------------------------------------- 支持契约（S2）


def _validated_support(support) -> dict[str, tuple[float, float]]:
    """支持契约：恰含 win/loss/time 三结局，每项是严格递增的闭区间 [下端, 上端]；
    端点是有限 binary64 数（整数须无损）。"""
    if not isinstance(support, Mapping):
        raise _err(f"支持契约须为 {OUTCOMES} 到闭区间的映射，收到 {type(support).__name__}")
    if set(support) != set(OUTCOMES):
        raise _err(f"支持契约须恰含 {OUTCOMES} 三个结局，收到 {sorted(map(repr, support))}")
    bounds = {}
    for outcome in OUTCOMES:
        pair = support[outcome]
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise _err(f"支持契约 {outcome!r} 须为（下端, 上端）二元组，收到 {pair!r}")
        lo = _require_binary64(pair[0], f"支持契约 {outcome!r} 下端")
        hi = _require_binary64(pair[1], f"支持契约 {outcome!r} 上端")
        if not lo < hi:
            raise _err(f"支持契约 {outcome!r} 须严格递增（下端 < 上端），收到 [{lo!r}, {hi!r}]")
        bounds[outcome] = (lo, hi)
    return bounds


def check_support(outcome, gross_r, support: Mapping) -> float:
    """支持契约核验（S2）：可见收益须在结局的闭区间 [a_o, b_o] 内；越界即停
    （保留原值、不裁剪——照录核 `_validate` 的现状语义）。返回该收益的 binary64 值。"""
    if not isinstance(outcome, str) or outcome not in OUTCOMES:
        raise _err(f"结局须为 {OUTCOMES} 之一，收到 {outcome!r}")
    value = _finite(gross_r, "gross_r")
    lo, hi = _validated_support(support)[outcome]
    if not lo <= value <= hi:
        raise _err(f"可见毛 R {value!r} 越出结局 {outcome!r} 的支持契约 "
                   f"[{lo!r}, {hi!r}]——越界即停、不裁剪（S2）")
    return value


# --------------------------------------------------------------- 计划行书


@dataclass(frozen=True)
class PlanRowRef:
    """计划行的只读快照。结算状态随结算刷新，已发出的快照不变。"""

    row_id: int
    day_id: str
    day_ordinal: int
    situation: str
    action: str
    feature: str
    signal_bar_open_utc: str
    decision_utc: str | None
    fill_utc: str | None
    crosses_decision_day: bool
    crosses_fill_day: bool
    outcome: str | None = None
    gross_r: float | None = None
    missing_reason: str | None = None

    @property
    def settled(self) -> bool:
        return self.outcome is not None


@dataclass
class _Entry:
    row_id: int
    day_id: str
    day_ordinal: int
    situation: str
    action: str
    feature: str
    signal: str
    decision_utc: str | None
    fill_utc: str | None
    crosses_decision_day: bool
    crosses_fill_day: bool
    outcome: str | None = None
    gross_r: float | None = None
    missing_reason: str | None = None


def _require_cell(situation, action, feature) -> tuple[str, str, str]:
    sit = _require_str(situation, "situation")
    act = _require_str(action, "action")
    feat = _require_str(feature, "feature")
    if (sit not in PLAN_SITUATIONS or act not in PLAN_ACTIONS
            or feat not in PLAN_FEATURES):
        raise _err(f"计划格须在白名单内（局面 {PLAN_SITUATIONS}、动作 "
                   f"{PLAN_ACTIONS}、特征 {PLAN_FEATURES}），收到 "
                   f"{sit!r}/{act!r}/{feat!r}")
    return sit, act, feat


class PlanBook:
    """事前登记的计划行书：白名单放行并进入标签流程的每个触发一行（P1）。

    - `register` 只收触发事实——签名里没有结局、也没有 `day_id`；`day_id` 只取
      信号根的 UTC 开盘日（P2），同日多触发各占一行、日只计一个计划日。
    - 结算一次一件：`settle` 与 `settle_missing` 互斥；越界 `row_id` 抛 IndexError
      （结局有、计划行无——不得入样本、不得事后建行）。
    - 缺失按 D-1 词表留标记不删行；`finalize()` 里缺失与未结算行都是 `(None, None)`。
    - 同（局面, 动作, 计划日）特征冲突即拒（照录核的聚合前置）；坏登记不留半行。
    """

    def __init__(self, *, support: Mapping[str, tuple[int | float, int | float]]):
        self._support = _validated_support(support)
        self._entries: list[_Entry] = []
        self._features: dict[tuple[str, str, int], str] = {}

    @property
    def support(self) -> dict[str, tuple[float, float]]:
        """已核过的支持契约（副本）。"""
        return dict(self._support)

    def register(self, signal_bar_open_utc, *, situation, action, feature,
                 decision_utc=None, fill_utc=None) -> int:
        """登记一个触发的计划行，返回 `row_id`（自 0 起、按登记序）。

        `decision_utc`／`fill_utc` 只用于跨日探测，可以事后才知道；给了就核
        时刻序：决策不早于信号根开盘、成交不早于决策（同时刻放行）。
        """
        signal, signal_dt = _moment(signal_bar_open_utc, "signal_bar_open_utc")
        sit, act, feat = _require_cell(situation, action, feature)
        decision = decision_dt = fill = None
        if decision_utc is not None:
            decision, decision_dt = _moment(decision_utc, "decision_utc")
            if decision_dt < signal_dt:
                raise _err(f"决策时刻 {decision} 早于信号根开盘 {signal}——名单先于结局")
        if fill_utc is not None:
            fill, fill_dt = _moment(fill_utc, "fill_utc")
            first, first_dt = (decision, decision_dt) if decision is not None else (signal, signal_dt)
            if fill_dt < first_dt:
                raise _err(f"成交时刻 {fill} 早于决策时刻 {first}")
        day_id = _utc_date(signal_dt)
        ordinal = day_ordinal(day_id)
        key = (sit, act, ordinal)
        known = self._features.get(key)
        if known is not None and known != feat:
            raise _err(f"同（局面, 动作, 计划日）特征冲突：{sit}/{act}/{day_id} 已登记"
                       f"特征 {known!r}，收到 {feat!r}")
        # 全部校验通过后才落账：坏登记不留半行、不污染特征表
        row_id = len(self._entries)
        self._entries.append(_Entry(
            row_id=row_id, day_id=day_id, day_ordinal=ordinal, situation=sit,
            action=act, feature=feat, signal=signal, decision_utc=decision,
            fill_utc=fill,
            crosses_decision_day=decision is not None and _utc_date(decision_dt) != day_id,
            crosses_fill_day=fill is not None and _utc_date(fill_dt) != day_id))
        self._features[key] = feat
        return row_id

    def _open_entry(self, row_id) -> _Entry:
        index = _require_int(row_id, "row_id", minimum=0)
        if index >= len(self._entries):
            raise IndexError(f"row_id {index} 不在计划行书里（共 {len(self._entries)} 行）"
                             "——名单先于结局，不得事后建行")
        entry = self._entries[index]
        if entry.outcome is not None:
            raise _err(f"计划行 {index} 已结算，不得重复结算")
        if entry.missing_reason is not None:
            raise _err(f"计划行 {index} 已标缺失（{entry.missing_reason}），不得再结算")
        return entry

    def settle(self, row_id, outcome, gross_r) -> None:
        """可见结算：结局词表内、毛 R 落在该结局支持契约的闭区间内；一次一件。"""
        entry = self._open_entry(row_id)
        value = check_support(outcome, gross_r, self._support)
        entry.outcome, entry.gross_r = outcome, value

    def settle_from_engine_trade(self, row_id, outcome, *, gross, slippage_cost,
                                 spread_cost, commission, swap, initial_risk
                                 ) -> tuple[float, float]:
        """按 S3 从引擎 A 的 Trade 字段对账后结算；入核的是毛 R。返回（毛 R, 净 R）。"""
        entry = self._open_entry(row_id)
        gross_r, net_r = gross_r_from_engine_trade(
            gross=gross, slippage_cost=slippage_cost, spread_cost=spread_cost,
            commission=commission, swap=swap, initial_risk=initial_risk)
        entry.outcome, entry.gross_r = outcome, check_support(outcome, gross_r, self._support)
        return entry.gross_r, net_r

    def settle_missing(self, row_id, reason) -> None:
        """缺失标记（D-1 词表：purge／end_of_data／followup_incomplete）：行保留，
        结局与收益留空；一次一件，与 `settle` 互斥。"""
        entry = self._open_entry(row_id)
        if not isinstance(reason, str) or reason not in MISSING_REASONS:
            raise _err(f"缺失原因须为 {MISSING_REASONS} 之一，收到 {reason!r}")
        entry.missing_reason = reason

    def rows(self) -> tuple[PlanRowRef, ...]:
        """全部计划行的只读快照（按登记序）。"""
        return tuple(PlanRowRef(
            row_id=e.row_id, day_id=e.day_id, day_ordinal=e.day_ordinal,
            situation=e.situation, action=e.action, feature=e.feature,
            signal_bar_open_utc=e.signal, decision_utc=e.decision_utc,
            fill_utc=e.fill_utc, crosses_decision_day=e.crosses_decision_day,
            crosses_fill_day=e.crosses_fill_day, outcome=e.outcome,
            gross_r=e.gross_r, missing_reason=e.missing_reason) for e in self._entries)

    def crossing_rows(self) -> tuple[int, ...]:
        """决策或成交跨 UTC 日的计划行 `row_id`（按登记序）。"""
        return tuple(e.row_id for e in self._entries
                     if e.crosses_decision_day or e.crosses_fill_day)

    def finalize(self) -> tuple[d61_v2a.PlanRow, ...]:
        """核形计划行（按登记序）：`day_id` = 核内 ordinal；缺失与未结算行都是
        `(None, None)`。直接交 `d61_v2a.estimate_v2a`。"""
        return tuple(d61_v2a.PlanRow(
            day_id=e.day_ordinal, situation=e.situation, action=e.action,
            feature=e.feature, outcome=e.outcome, gross_r=e.gross_r) for e in self._entries)

    def counts(self, *, situation, action, feature) -> d61_v2a.LayerCounts:
        """一格的原始计数，照录核 `_aggregate` 的口径：planned_days = 不同计划日数、
        visible_days = 有可见行的日数、missing 按行计（含未结算行）、outcome_counts
        按 win/loss/time 序。训练分母（计划日数）只从这里来。"""
        sit, act, feat = _require_cell(situation, action, feature)
        cell = [e for e in self._entries if (e.situation, e.action, e.feature) == (sit, act, feat)]
        days: dict[int, list[_Entry]] = {}
        for entry in cell:
            days.setdefault(entry.day_ordinal, []).append(entry)
        tally = [0, 0, 0]
        visible_days = missing = 0
        for group in days.values():
            visible = [e for e in group if e.outcome is not None]
            missing += len(group) - len(visible)
            if not visible:
                continue
            visible_days += 1
            for index, outcome in enumerate(OUTCOMES):
                tally[index] += sum(1 for e in visible if e.outcome == outcome)
        return d61_v2a.LayerCounts(len(cell), len(days), visible_days, tuple(tally), missing)


# --------------------------------------------------------------- 审计与交核


def audit_settlement_keys_against_plan(book: PlanBook, settlement_keys: Iterable) -> tuple:
    """审计「结局有、计划行无」：对一串结算键（day_id, situation, action, feature）
    逐个核对计划行书，返回**没有**对应计划行的键（原样保留调用方的键对象）。
    这些结算不得入样本、不得事后建计划行（P1；K23 绊线）；审计本身不产生行。"""
    if not isinstance(book, PlanBook):
        raise TypeError(f"须为 PlanBook，收到 {type(book).__name__}")
    if isinstance(settlement_keys, (str, bytes)) or not isinstance(settlement_keys, Iterable):
        raise TypeError(f"结算键序列须为可迭代对象，收到 {type(settlement_keys).__name__}")
    plan_keys = {(r.day_id, r.situation, r.action, r.feature) for r in book.rows()}
    violators = []
    for key in settlement_keys:
        if (isinstance(key, (str, bytes)) or not isinstance(key, (tuple, list))
                or len(key) != 4 or not all(isinstance(part, str) for part in key)):
            raise TypeError(f"结算键须为 (day_id, situation, action, feature) 四元"
                            f"字符串序列，收到 {key!r}")
        validate_day_id(key[0])
        if tuple(key) not in plan_keys:
            violators.append(key)
    return tuple(violators)


def estimate_from_book(book: PlanBook, *, query, lb_z: int | float = 1.0
                       ) -> d61_v2a.V2AResult:
    """把计划行书交核：`finalize()` 的核形行 + 书自己的支持契约 → `estimate_v2a`。
    查询格须在核的白名单内（三对 × 三特征）；核的 ValueError 收为 ModelSchemaError。"""
    if not isinstance(book, PlanBook):
        raise TypeError(f"须为 PlanBook，收到 {type(book).__name__}")
    try:
        return d61_v2a.estimate_v2a(book.finalize(), query=query,
                                   support=book.support, lb_z=lb_z)
    except ValueError as e:
        raise _err(str(e)) from e
