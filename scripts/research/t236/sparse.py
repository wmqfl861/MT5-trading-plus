"""T236-c 参考实现：稀疏格的计划行（plan rows）、机会 ID 联结规则与
按版本的 `d61.frozen` 白名单。

范围（codex 2026-12-02 并行开工裁决 T236-c 行 + 任务书）：
- 稀疏格条件 `N∈{1,2,99,100}×H` 的边界与构造保证（恰 N 个不同计划日）；
- 计划行按**触发信号根的 UTC 开盘日**事前建立（看见任何结局之前）；核
  日期到 ordinal（外部 `YYYY-MM-DD` ↔ 核内 `date.toordinal()`，唯一映射，
  12-01 T237 待定问题裁决第 12 项）、缺失语义（计划行有结局无 → 缺失标记
  保留不删行；结局有计划行无 → 拒绝并审计，不得事后建行；同日多信号各记
  一行、日只计一个计划日）、毛 R（S3 对账式 + 支持契约闭区间越界即停）、
  同机会日等权成本分子分母（分子 = 逐日平均成本之和、分母 = UTC 日数；
  同一机会日内的信号共享同一份分母，不按信号数放大——12-01 裁决第 4 项）；
- 机会 ID `opp:tk-v1:<64 位小写 SHA-256>`（12-01 裁决第 9 项）：对经规范化
  的 15 个 `trade_key` 具名字段按规范 JSON（UTF-8、键排序、紧凑分隔符）
  编码取 SHA-256；生产端与读端走同一函数；旧可读机会串识别为旧版并原样
  保留、不混入 v1 键空间；主线旧写端模板 `opp:{卡版本}:{时点Z串}:{动作}`
  （D127 四）按已知旧记录格式识别、原串保留、可原样重建核对，其余一切
  `opp:` 前缀串拒绝不降级；跨版联结凭完整 15 字段键，拒绝前缀/片段；
- `d61.frozen` 按版本白名单（12-01 裁决第 2 项提案，D127 三-1 签准）：
  v2a-k1 只收 `center/mean_w/guard/radius` 四个有限数（整数须能无损转
  binary64），额外键、缺失键、非法类型与白名单外版本一律拒绝；冻结量路径
  按核的口径（精确有理数算术 + binary64 定向舍入）复得毛下界，位等判等
  （8 字节，差一 ulp、零的符号位不同均拒）；直存路径（只存核返回的
  `lower_gross`、`frozen=null`）先核版本再核支持范围
  `a ≤ lower_gross ≤ max(b_o)`；双写须两位等。带四键的两条路径上位等之后
  还核复得的 `L`、`G` 不高于 `max(b_o)`——`a` 与 `max(b_o)` 取自调用方传入
  的完整支持契约（codex 2026-12-04 合并裁决 Q3 ③，镜像生产端
  `_validate_d61` 的 B-1 修复）。带四键的入口 `frozen` 必填——只存
  `lower_gross` 的直存另有入口 `validate_direct_lower_gross`；
  `recompute_lower_guard_from_frozen` 是纯复算函数、只返回复算值。支持契约
  共用一份校验 `_validated_support_contract`（codex 2026-12-04 第五批裁决
  Q2 (ii)(iv) 的两门，与第六批 Q2 N-5 的 `PlanBook`／`check_support`）：每个
  结局只收长度为 2 的 `list`／`tuple`，端点为无损有限 binary64，逐结局要求
  下端 < 上端；坏契约统一抛受控的 `ValueError`；契约端点出口归一为内建
  float。

边界（D45/D62 与任务书）：本模块是**研究侧参考实现**，只依赖标准库、不
import `mt5quant`、不读行情、不连终端、不联网；`src/mt5quant/prob/` 的生产
端落点（`decision_v2`/`model_v2`/`d61_v2a` 接线）按 D45 归主会话在规格审
通过后独占落实，见 `docs/research/t236-c-interfaces.md` 的待落实清单。
词汇表与取值域照录现核（`d61_v2a`：S1/S2 × A1/A2 × f0/f1/na、结局
win/loss/time、计划日=非负整数 ordinal）；目录扩展须另立版本。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from fractions import Fraction

# ================================================================ 词汇表（照录现核）

#: 稀疏格条件的计划日数（T236-a §8.1 步骤 c 的稀疏区间）。
SPARSE_PLANNED_DAYS: tuple[int, int, int, int] = (1, 2, 99, 100)

#: 格间异质性档（T236-a K18：homogeneous 或 Dirichlet κ）。
HETERO_PARAMS: tuple[object, ...] = ("hom", 200, 40, 4)

#: 现核接受的局面/动作/特征词表（`d61_v2a` 的生成域；扩展须另立版本）。
PLAN_SITUATIONS: tuple[str, str] = ("S1", "S2")
PLAN_ACTIONS: tuple[str, str] = ("A1", "A2")
PLAN_FEATURES: tuple[str, str, str] = ("f0", "f1", "na")

#: 结局词表与缺失原因词表（purge / 观察段尽头 / 随访未完——裁决③缺失语义）。
OUTCOMES: tuple[str, str, str] = ("win", "loss", "time")
MISSING_REASONS: tuple[str, str, str] = ("purge", "end_of_data",
                                         "followup_incomplete")

#: 合成域默认支持契约（生成器 [0,4]/[−2,0]/[−1,1]，全局下端 a = −2R；
#: T236-a §5 S2——真实支持集须由产品执行与成本责任方另签，S4）。
DEFAULT_SUPPORT: dict[str, tuple[float, float]] = {
    "win": (0.0, 4.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0),
}

#: 回退层阈值（T236-a §2.1 冻结量：cell/parent 各 100 可见日）。
CELL_PARENT_MIN_VISIBLE_DAYS = 100

#: 入场种类（与 `decision_v2.ENTRY_KINDS` 同表）。
ENTRY_KINDS: tuple[str, str] = ("market_next_open", "pending")

# --------------------------------------------------------------- 通用校验


def _require_str(value, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} 须为非空字符串，收到 {value!r}")
    return value


def _require_finite(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} 须为有限数，收到 {value!r}")
    return float(value)


def _require_int(value, name: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} 须为整数，收到 {value!r}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} 须 ≥ {minimum}，收到 {value!r}")
    return value


# ================================================================ 稀疏格条件


@dataclass(frozen=True)
class SparseCondition:
    """一个稀疏格条件：目标格计划日数 N × 异质性档 H（T236-a §8.1 步骤 c）。"""

    planned_days: int
    hetero: object


def sparse_conditions() -> tuple[SparseCondition, ...]:
    """16 个条件的确定性清单（N 主序 × H 次序）；两次调用逐项相等。"""
    return tuple(SparseCondition(n, h)
                 for n in SPARSE_PLANNED_DAYS for h in HETERO_PARAMS)


def validate_sparse_planned_days(n) -> int:
    """只接受稀疏区间的四个边界值 1/2/99/100；其余（含 bool）拒绝。"""
    _require_int(n, "planned_days", minimum=0)
    if n not in SPARSE_PLANNED_DAYS:
        raise ValueError(
            f"稀疏格条件的计划日数只允许 {SPARSE_PLANNED_DAYS}，收到 {n!r}")
    return n


def validate_hetero(h) -> object:
    """异质性档只接受 hom / 200 / 40 / 4（K18）；其余（含大小写变体）拒绝。"""
    if h == "hom" and isinstance(h, str):
        return h
    _require_int(h, "hetero", minimum=0)
    if h in HETERO_PARAMS:
        return h
    raise ValueError(f"异质性档只允许 {HETERO_PARAMS!r}，收到 {h!r}")


def build_condition_book(condition: SparseCondition, *, start_day_id: str,
                         situation: str = "S1", action: str = "A1",
                         feature: str = "f0") -> "PlanBook":
    """为条件建书：自 start_day_id 起连续日历日、每日一个触发，**构造保证**
    目标格恰有 N 个不同计划日（U2-fix 同法：由构造保证，不靠随机平分）。
    合成条件不做真实交易日历过滤（无周末剔除）；真实数据的逐日资格归
    计数入口，不归本参考实现。"""
    if not isinstance(condition, SparseCondition):
        raise TypeError(f"须为 SparseCondition，收到 {type(condition).__name__}")
    validate_sparse_planned_days(condition.planned_days)
    validate_hetero(condition.hetero)
    start = validate_day_id(start_day_id)
    book = PlanBook()
    start_ord = day_ordinal(start)
    for i in range(condition.planned_days):
        day = date_from_ordinal(start_ord + i)
        book.register(day + "T13:00:00Z", situation=situation,
                      action=action, feature=feature)
    return book


# ================================================================ 日期 ↔ ordinal

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_instant(value, name: str) -> datetime:
    """时间点解析（与 `decision_v2._normalize_timepoint` 同语义）：tz-aware
    datetime 或带 UTC 偏移的 RFC 3339 串；naive 与解析失败一律拒绝。"""
    if isinstance(value, datetime):
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            raise ValueError(f"{name} 须为带时区的时间戳，收到 {value!r}")
        return value.astimezone(timezone.utc)
    s = _require_str(value, name)
    text = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"{name} 须为带偏移的 RFC 3339 时间串或 tz-aware datetime，"
            f"收到 {value!r}") from None
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        raise ValueError(f"{name} 须带 UTC 偏移，收到 {value!r}")
    return dt.astimezone(timezone.utc)


def normalize_z_time(value, name: str) -> str:
    """规范化为 'YYYY-MM-DDTHH:MM:SS[.ffffff]Z'（有亚秒才带小数节）。"""
    dt = _parse_instant(value, name)
    base = dt.strftime("%Y-%m-%dT%H:%M:%S")
    if dt.microsecond:
        base += f".{dt.microsecond:06d}"
    return base + "Z"


def utc_open_date(signal_bar_open_utc) -> str:
    """触发信号根（UTC）的**开盘日期** = 外部 `day_id`（裁决第 12 项：对外
    统一 `YYYY-MM-DD`；唯一日期来源是信号根，不是决策/成交时点）。"""
    return _parse_instant(signal_bar_open_utc,
                          "signal_bar_open_utc").date().isoformat()


def validate_day_id(day_id) -> str:
    """外部 day_id 只收严格 'YYYY-MM-DD'（fromisoformat 的宽松格式如
    '20261201'、带时刻的串经 isoformat 往返不一致即拒）。"""
    _require_str(day_id, "day_id")
    if not _DATE_RE.match(day_id):
        raise ValueError(f"day_id 须为 'YYYY-MM-DD'，收到 {day_id!r}")
    try:
        parsed = date.fromisoformat(day_id)
    except ValueError:
        raise ValueError(f"day_id 不是合法日期：{day_id!r}") from None
    if parsed.isoformat() != day_id:
        raise ValueError(f"day_id 须为规范 ISO 日期：{day_id!r}")
    return day_id


def day_ordinal(day_id: str) -> int:
    """外部 'YYYY-MM-DD' → 核内整数：固定 `date.fromisoformat(day_id)
    .toordinal()`（裁决第 12 项：唯一转换，禁止各格各自从零编号）。"""
    return date.fromisoformat(validate_day_id(day_id)).toordinal()


def date_from_ordinal(ordinal: int) -> str:
    """核内整数 → 外部串：固定 `date.fromordinal(i).isoformat()`（同一裁决）。"""
    _require_int(ordinal, "ordinal", minimum=1)
    try:
        return date.fromordinal(ordinal).isoformat()
    except ValueError:
        raise ValueError(f"ordinal 超出日期范围：{ordinal!r}") from None


def signal_event_crosses_utc_day(signal_bar_open_utc, event_utc) -> bool:
    """信号根与后续事件（决策/成交）是否跨 UTC 日——裁决第 12 项要求适配器
    验出这类情形，用于发现误取后者日期的回归。"""
    signal = _parse_instant(signal_bar_open_utc, "signal_bar_open_utc")
    event = _parse_instant(event_utc, "event_utc")
    return signal.date() != event.date()


# ================================================================ 计划行


@dataclass(frozen=True)
class LayerCounts:
    """层计数（语义照录现核 `LayerCounts`）：行数、计划日数、可见日数、
    三结局可见行数（win/loss/time 序）、缺失行数。"""

    row_count: int
    planned_days: int
    visible_days: int
    outcome_counts: tuple[int, int, int]
    missing_count: int


@dataclass(frozen=True)
class PlanRowRef:
    """一行计划行的只读快照（row_id = 登记序，从 0 起）。"""

    row_id: int
    day_id: str
    day_ordinal: int
    situation: str
    action: str
    feature: str
    settled: bool
    outcome: str | None
    gross_r: float | None
    missing_reason: str | None


class _PlanRow:
    """内部可变行；对外只经 `rows()`/`finalize()` 暴露只读快照。"""

    __slots__ = ("day_id", "day_ordinal", "situation", "action", "feature",
                 "outcome", "gross_r", "missing_reason")

    def __init__(self, day_id: str, day_ordinal: int, situation: str,
                 action: str, feature: str):
        self.day_id = day_id
        self.day_ordinal = day_ordinal
        self.situation = situation
        self.action = action
        self.feature = feature
        self.outcome: str | None = None
        self.gross_r: float | None = None
        self.missing_reason: str | None = None

    @property
    def settled(self) -> bool:
        return self.outcome is not None


class PlanBook:
    """计划行书：先（看结局前）登记触发 → 后结算/标记缺失 → 随时可出核形行。

    - `register` 只收触发事实（信号根时间 + 格键），**没有结局的落点**——
      计划行在知道任何结局之前确定（T236-a §6.1 P1：名单先于结局）。
    - 同一（局面, 动作, 计划日）只允许一个特征（照录核的聚合前置：特征冲突
      即拒，不静默合并）；同格同日多触发合法（各记一行）。
    - 结算一次一件：`settle`（可见结局，支持契约闭区间核验）或
      `settle_missing`（已签缺失原因）；两者互斥。
    - 未结算的行在 `finalize()` 保持 (outcome, gross_r) = (None, None)——
      已计划而遇 end_of_data 或 purge 的缺失标记保留，不删行（P3）。
    - `support` 是完整支持契约（三结局各有 `[下端, 上端]`）：缺省 `None` 取
      `DEFAULT_SUPPORT`；显式传入的**原对象**交共用校验
      `_validated_support_contract`（与两门、`check_support` 同一份——只收
      Mapping 与长度为 2 的 `list`／`tuple`、逐结局下端 < 上端；键值对迭代器
      不是契约），坏契约在建书处即拒（codex 2026-12-04 第六批裁决 Q2 N-5）。
    """

    def __init__(self, *, support: Mapping[str, tuple[float, float]] | None
                 = None):
        # support=None 的既有缺省先行处理；显式传入的原对象直接交共用校验——不先经
        # dict(...)（它会把键值对迭代器洗成合法 Mapping）。
        self._support = _validated_support_contract(
            DEFAULT_SUPPORT if support is None else support)
        self._rows: list[_PlanRow] = []
        self._feature_by_cell_day: dict[tuple[str, str, int], str] = {}

    def register(self, signal_bar_open_utc, *, situation: str, action: str,
                 feature: str) -> int:
        """事前登记一行计划行，返回 row_id（登记序）。"""
        if situation not in PLAN_SITUATIONS:
            raise ValueError(
                f"局面须为 {PLAN_SITUATIONS} 之一，收到 {situation!r}")
        if action not in PLAN_ACTIONS:
            raise ValueError(
                f"动作须为 {PLAN_ACTIONS} 之一，收到 {action!r}")
        if feature not in PLAN_FEATURES:
            raise ValueError(
                f"特征须为 {PLAN_FEATURES} 之一，收到 {feature!r}")
        day_id = utc_open_date(signal_bar_open_utc)
        ordinal = day_ordinal(day_id)
        cell_day = (situation, action, ordinal)
        seen = self._feature_by_cell_day.get(cell_day)
        if seen is not None and seen != feature:
            raise ValueError(
                f"同（局面, 动作, 计划日）特征冲突：{cell_day} 已登记 "
                f"{seen!r}，又收到 {feature!r}（核的聚合前置：冲突即拒）")
        self._feature_by_cell_day[cell_day] = feature
        self._rows.append(
            _PlanRow(day_id, ordinal, situation, action, feature))
        return len(self._rows) - 1

    def settle(self, row_id, outcome: str, gross_r) -> None:
        """给一行计划行结算可见结局（一次、且不得与缺失标记并存）。"""
        row = self._row_at(row_id)
        if row.settled or row.missing_reason is not None:
            raise ValueError(
                f"row {row_id!r} 已结算/已标缺失，不得再结算（一次触发一件）")
        if outcome not in OUTCOMES:
            raise ValueError(f"结局须为 {OUTCOMES} 之一，收到 {outcome!r}")
        value = _require_finite(gross_r, "gross_r")
        check_support(outcome, value, self._support)
        row.outcome, row.gross_r = outcome, value

    def settle_missing(self, row_id, reason: str) -> None:
        """显式标记缺失（purge / end_of_data / followup_incomplete）。"""
        row = self._row_at(row_id)
        if row.settled or row.missing_reason is not None:
            raise ValueError(f"row {row_id!r} 已结算/已标缺失，不得再标记")
        if reason not in MISSING_REASONS:
            raise ValueError(
                f"缺失原因须为 {MISSING_REASONS} 之一，收到 {reason!r}")
        row.missing_reason = reason

    def _row_at(self, row_id) -> _PlanRow:
        _require_int(row_id, "row_id", minimum=0)
        if row_id >= len(self._rows):
            raise IndexError(
                f"row_id {row_id!r} 超出计划行数 {len(self._rows)}——"
                "结局有、计划行无：不得入样本、不得事后建行（P1 名单先于结局）")
        return self._rows[row_id]

    def rows(self) -> tuple[PlanRowRef, ...]:
        """全部计划行的只读快照（登记序）。"""
        return tuple(PlanRowRef(
            row_id=i, day_id=r.day_id, day_ordinal=r.day_ordinal,
            situation=r.situation, action=r.action, feature=r.feature,
            settled=r.settled, outcome=r.outcome, gross_r=r.gross_r,
            missing_reason=r.missing_reason)
            for i, r in enumerate(self._rows))

    def finalize(self) -> tuple[dict, ...]:
        """核形计划行（字段序 = `d61_v2a.PlanRow` 的位置序）：day_id（核内
        非负整数 ordinal）、situation、action、feature、outcome、gross_r；
        未结算/已标缺失的行保持 (None, None)。"""
        return tuple({"day_id": r.day_ordinal, "situation": r.situation,
                      "action": r.action, "feature": r.feature,
                      "outcome": r.outcome, "gross_r": r.gross_r}
                     for r in self._rows)

    def counts(self, *, situation: str, action: str,
               feature: str) -> LayerCounts:
        """一格的层计数（同日多行先按日聚合：日只计一个计划日；日内任一
        可见行即计一个可见日——照录核 `_aggregate` 的口径）。"""
        rows = [r for r in self._rows
                if r.situation == situation and r.action == action
                and r.feature == feature]
        days: dict[int, list[_PlanRow]] = {}
        for r in rows:
            days.setdefault(r.day_ordinal, []).append(r)
        visible_days = sum(
            1 for group in days.values()
            if any(r.outcome is not None for r in group))
        outcome_counts = tuple(
            sum(1 for r in rows if r.outcome == o) for o in OUTCOMES)
        missing = sum(1 for r in rows if r.outcome is None)
        return LayerCounts(row_count=len(rows), planned_days=len(days),
                           visible_days=visible_days,
                           outcome_counts=outcome_counts,
                           missing_count=missing)

    def expected_layer(self, *, situation: str, action: str,
                       feature: str) -> str:
        """读侧期望回退层（照录核的选层规则：池可见 0 → none；cell/parent
        各 ≥ 100 可见日；否则 action）。核是权威估计器，本函数供稀疏格
        条件的构造侧与测试对账。"""
        def _visible_days(rows: list[_PlanRow]) -> int:
            return len({r.day_ordinal for r in rows if r.outcome is not None})

        cell_vis = _visible_days(
            [r for r in self._rows if r.situation == situation
             and r.action == action and r.feature == feature])
        parent_vis = _visible_days(
            [r for r in self._rows if r.situation == situation
             and r.action == action])
        pool_vis = _visible_days(
            [r for r in self._rows if r.action == action])
        if pool_vis == 0:
            return "none"
        if cell_vis >= CELL_PARENT_MIN_VISIBLE_DAYS:
            return "cell"
        if parent_vis >= CELL_PARENT_MIN_VISIBLE_DAYS:
            return "parent"
        return "action"


def audit_settlement_keys_against_plan(
        book: PlanBook,
        settlement_keys: Iterable[Sequence[str]]) -> tuple:
    """审计"结局有、计划行无"：对一串结算键（day_id, situation, action,
    feature）逐个核对计划行书，返回**没有**对应计划行的键（原样保留调用方
    的键对象）。这些结算不得入样本、不得事后建计划行（P1；K23 绊线）。"""
    if not isinstance(book, PlanBook):
        raise TypeError(f"须为 PlanBook，收到 {type(book).__name__}")
    plan_keys = {(r.day_id, r.situation, r.action, r.feature)
                 for r in book.rows()}
    violators = []
    for key in settlement_keys:
        if not isinstance(key, (tuple, list)) or len(key) != 4 \
                or not all(isinstance(part, str) for part in key):
            raise TypeError(
                f"结算键须为 (day_id, situation, action, feature) 四元字符串"
                f"序列，收到 {key!r}")
        validate_day_id(key[0])
        if tuple(key) not in plan_keys:
            violators.append(key)
    return tuple(violators)


# ================================================================ 毛 R（S3）


def gross_r_exact(profit, initial_risk) -> float:
    """毛 R = 扣费前毛利（账户货币）÷ 初始风险金额（S3；风险金额须 > 0）。"""
    _require_finite(profit, "profit")
    risk = _require_finite(initial_risk, "initial_risk")
    if risk <= 0.0:
        raise ValueError(f"initial_risk 须 > 0，收到 {initial_risk!r}")
    return profit / risk


def gross_r_from_engine_trade(*, gross, slippage_cost, spread_cost,
                              commission, swap, initial_risk
                              ) -> tuple[float, float]:
    """从引擎 A 的 Trade 字段对账毛 R 与净 R（S3 读码结论）：gross 已含点差
    与滑点，故 扣费前毛利 = gross + slippage_cost + spread_cost；
    引擎净额 = gross − commission + swap；各除以初始风险金额。"""
    vals = {name: _require_finite(value, name) for name, value in
            (("gross", gross), ("slippage_cost", slippage_cost),
             ("spread_cost", spread_cost), ("commission", commission),
             ("swap", swap), ("initial_risk", initial_risk))}
    if vals["initial_risk"] <= 0.0:
        raise ValueError(
            f"initial_risk 须 > 0，收到 {initial_risk!r}")
    gross_profit = vals["gross"] + vals["slippage_cost"] + vals["spread_cost"]
    net_profit = vals["gross"] - vals["commission"] + vals["swap"]
    risk = vals["initial_risk"]
    return gross_profit / risk, net_profit / risk


def check_support(outcome: str, gross_r, support: Mapping[str,
                                                          tuple[float, float]]
                  ) -> None:
    """支持契约核验（S2）：可见收益须在结局的闭区间 [a_o, b_o] 内；越界即停
    （ValueError，不裁剪、保留原值——照录核 `_validate` 的现状语义）。
    先验**完整三结局契约**（`_validated_support_contract`，与两门、`PlanBook`
    同一份——所查结局合法而别的结局坏也拒），再按指定结局的闭区间核收益；
    成功返回 None（codex 2026-12-04 第六批裁决 Q2 N-5）。"""
    if outcome not in OUTCOMES:
        raise ValueError(f"结局须为 {OUTCOMES} 之一，收到 {outcome!r}")
    value = _require_finite(gross_r, "gross_r")
    lo, hi = _validated_support_contract(support)[outcome]
    if not lo <= value <= hi:
        raise ValueError(
            f"可见毛 R {value!r} 越出结局 {outcome!r} 的支持契约 "
            f"[{lo!r}, {hi!r}]——越界即停、不裁剪（S2）")


# ================================================================ 日等权成本


@dataclass(frozen=True)
class DayEqualCost:
    """日等权成本（裁决第 4 项的字段口径）：numerator = 同一机会集合内逐日
    平均成本之和（R）；denominator = 参与日等权平均的 UTC 日数（正整数）；
    c = numerator / denominator 必须可复算；per_day_means 留逐日均值。"""

    numerator: float
    denominator: int
    c: float
    day_ids: tuple[str, ...]
    per_day_means: tuple[float, ...]


def day_equal_weight_cost(costs_by_day: Mapping[str, Sequence[float]]
                          ) -> DayEqualCost:
    """按机会日等权聚合成本：**每个 UTC 日只贡献一份权重**（该日各信号成本
    的平均值），不按信号数放大分母（同日多信号共享同一份分母）。"""
    if not isinstance(costs_by_day, Mapping) or not costs_by_day:
        raise ValueError("costs_by_day 须为非空映射（机会日 → 该日各信号成本）")
    per_day: list[tuple[str, float]] = []
    for day_id, costs in costs_by_day.items():
        validate_day_id(day_id)
        if isinstance(costs, (str, bytes)) or not isinstance(costs, Sequence) \
                or not costs:
            raise ValueError(f"机会日 {day_id!r} 的成本须为非空数值序列")
        values = [_require_finite(c, f"cost[{day_id!r}]") for c in costs]
        for c in values:
            if c < 0.0:
                raise ValueError(f"机会日 {day_id!r} 的成本须 ≥ 0，收到 {c!r}")
        per_day.append((day_id, math.fsum(values) / len(values)))
    per_day.sort(key=lambda item: item[0])
    day_ids = tuple(d for d, _ in per_day)
    means = tuple(m for _, m in per_day)
    numerator = math.fsum(means)
    denominator = len(day_ids)
    return DayEqualCost(numerator=numerator, denominator=denominator,
                        c=numerator / denominator, day_ids=day_ids,
                        per_day_means=means)


def denominator_id_for_days(day_ids: Iterable[str]) -> str:
    """计价层 `denominator_id` 的参考命名：由**确切的机会日集合**决定——
    'd61c-days-v1:' + 排序去重后日清单的规范 JSON 的 SHA-256 前 16 位。
    机会集合与成本分母由此可复算对上（裁决第 4 项）。"""
    days = sorted({validate_day_id(d) for d in day_ids})
    if not days:
        raise ValueError("机会日集合为空")
    payload = json.dumps(days, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    return "d61c-days-v1:" + hashlib.sha256(payload).hexdigest()[:16]


# ================================================================ 机会 ID

#: 经规范化的 15 个 `trade_key` 具名字段（字段序 = `decision_v2.TradeKey`
#: 的定义序；编码序 = 规范 JSON 的字节序，见 `canonical_trade_key_fields`）。
TRADE_KEY_FIELDS: tuple[str, ...] = (
    "symbol", "card_version", "timepoint_utc", "side", "entry_kind",
    "entry_rule_hash", "entry_policy_hash", "atr_ref_bar_time", "sl_rule",
    "tp_rule", "horizon_bars", "expiry_rule", "cancel_rule", "gap_rule",
    "reentry_rule",
)

_STR_FIELDS = ("symbol", "card_version", "entry_kind", "entry_rule_hash",
               "entry_policy_hash", "expiry_rule", "cancel_rule",
               "gap_rule", "reentry_rule")
_TIME_FIELDS = ("timepoint_utc", "atr_ref_bar_time")
_NUM_RULE_FIELDS = ("sl_rule", "tp_rule")

#: v1 键空间的唯一前缀（12-01 裁决第 9 项冻结格式）。
OPPORTUNITY_ID_PREFIX = "opp:tk-v1:"

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def canonical_trade_key_fields(fields: Mapping) -> dict:
    """把 15 个具名字段**规范化**（逐字规则，缺一不可）：

    - 字段集合恰为 `TRADE_KEY_FIELDS` 的 15 个名字——缺字段、多字段、
      None 值一律拒绝（**没有缺失值编码**：15 字段必填）；
    - 两个时间字段（`timepoint_utc`、`atr_ref_bar_time`）解析后统一为 UTC
      `Z` 串（同一时刻的异写法同键）；
    - `side` 整数 ±1（bool 拒绝）；`horizon_bars` 整数 ≥ 1（bool 拒绝）；
    - 数值型 `sl_rule`/`tp_rule` 归一为 float 且正负零统一写 `0.0`（与既有
      键相等语义一致——裁决第 9 项）；非空字符串按原值；
    - 9 个字符串字段非空；`entry_kind` ∈ ENTRY_KINDS。
    返回普通 dict；编码顺序由 `json.dumps(sort_keys=True)` 决定（字节序）。
    """
    if not isinstance(fields, Mapping):
        raise TypeError(f"须为字段映射，收到 {type(fields).__name__}")
    missing = [name for name in TRADE_KEY_FIELDS if name not in fields]
    extra = [name for name in fields if name not in set(TRADE_KEY_FIELDS)]
    if missing or extra:
        raise ValueError(
            f"trade_key 字段必须恰为 15 个具名字段：缺 {missing}，多 {extra}"
            "（无缺失值编码：15 字段必填）")
    canon: dict = {}
    for name in _STR_FIELDS:
        canon[name] = _require_str(fields[name], name)
    if fields["entry_kind"] not in ENTRY_KINDS:
        raise ValueError(
            f"entry_kind 须为 {ENTRY_KINDS} 之一，收到 {fields['entry_kind']!r}")
    for name in _TIME_FIELDS:
        canon[name] = normalize_z_time(fields[name], name)
    side = _require_int(fields["side"], "side")
    if side not in (1, -1):
        raise ValueError(f"side 只能是 +1 或 −1，收到 {side!r}")
    canon["side"] = side
    for name in _NUM_RULE_FIELDS:
        value = fields[name]
        if isinstance(value, str):
            canon[name] = _require_str(value, name)
        else:
            # float(v) + 0.0 把 −0.0 折叠成 +0.0；int 归一为 float。
            canon[name] = _require_finite(value, name) + 0.0
    canon["horizon_bars"] = _require_int(fields["horizon_bars"],
                                         "horizon_bars", minimum=1)
    return canon


def opportunity_id_v1(fields: Mapping) -> str:
    """生产端：规范化 15 字段 → 规范 JSON（UTF-8、键排序、紧凑分隔符、
    allow_nan=False）→ SHA-256 → `opp:tk-v1:<64 位小写十六进制>`。"""
    canon = canonical_trade_key_fields(fields)
    payload = json.dumps(canon, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return OPPORTUNITY_ID_PREFIX + hashlib.sha256(payload).hexdigest()


def _split_v1(value) -> str:
    if not isinstance(value, str):
        raise TypeError(f"机会 ID 须为字符串，收到 {type(value).__name__}")
    if not value.startswith(OPPORTUNITY_ID_PREFIX):
        raise ValueError(f"机会 ID 须以 {OPPORTUNITY_ID_PREFIX!r} 开头，"
                         f"收到 {value!r}")
    hexpart = value[len(OPPORTUNITY_ID_PREFIX):]
    # 整段精确匹配（规格审 §6 N1）：`$` 锚在尾换行前也匹配，`match` 会把
    # `<64hex>\n` 漏判成合法哈希段——尾随空白（换行、回车、空格、制表）
    # 一律落进上面的畸形拒绝分支。
    if not _HEX64_RE.fullmatch(hexpart):
        raise ValueError(
            f"机会 ID 的哈希段须为 64 位小写十六进制，收到 {value!r}")
    return hexpart


#: 真实旧写端模板（D127 四：main `level_decision_v2.py:852-853` 的
#: f"opp:{tk.card_version}:{tk.timepoint_utc}:{quote.action}"，全仓唯一写端）。
#: 三段的实际格式：卡版本段是卡级常量（`_require_card_version` 只要求非空
#: str；识别时要求不含 `:`——含冒号四段即歧义——且不进 `tk-` 版本命名空间）；
#: 时点段经 `decision_v2._normalize_timepoint`（`trade_key()` 构造时）规范化为
#: 'YYYY-MM-DDTHH:MM:SS[.ffffff]Z'（亚秒恰 6 位、有零微秒不带小数节）；
#: 动作段 ∈ 生产动作目录 `V2_ALL_ACTIONS` = ("A1","A2","A3","A4")。三个分量都不含
#: 空白（codex 2026-12-03 裁决 Q5 ①：双端共用同一预期表，S1 同步收紧）。
LEGACY_OPP_ID_RE = re.compile(
    r"opp:(?P<card_version>[^:\s]+):"
    r"(?P<timepoint_utc>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{6})?Z):"
    r"(?P<action>A[1-4])")


#: 识别命名空间时连续跳过的前导字符：`str.isspace()` 为真的字符，加上 Unicode
#: 类别为 Cc（控制，含 NUL）与 Cf（格式：BOM、零宽空格、零宽不连字、词连接符、
#: 软连字符等）的字符。组合标记 Mn／Me 与串中间的字符不在此列
#: （codex 2026-12-03 合并裁决 Q3；与生产 `opportunity_id.py` 同一规则）。
_LEADING_SKIP_CATEGORIES = ("Cc", "Cf")


def _skip_leading(value: str) -> str:
    """连续跳过前导的空白与 Cc／Cf 字符，返回余串（只用于识别，不改原串）。"""
    i = 0
    while i < len(value) and (value[i].isspace()
                              or unicodedata.category(value[i]) in _LEADING_SKIP_CATEGORIES):
        i += 1
    return value[i:]


def _in_opp_namespace(value: str) -> bool:
    """去掉前导空白与 Cc／Cf 字符、做 NFKC 与小写后以 `opp:` 开头 = 属于 `opp:`
    命名空间。

    带前导空白、控制或格式字符（NUL、BOM、零宽空格等）、全角冒号（`opp：`）、
    全角字母或大小写变体的仿冒前缀都落在这里；它们必须在**原串**上精确合于某一
    已知格式，否则拒绝——不能靠清洗变成合法 ID。
    """
    head = unicodedata.normalize("NFKC", _skip_leading(value)[:4]).lower()
    return head == "opp:"


def parse_legacy_opportunity_id(value):
    """识别真实旧写端模板 `opp:{卡版本}:{时点}:{动作}`（D127 四），返回
    (卡版本, 时点串, 动作名) 三元组；不是该已知旧记录格式返回 None（调用方
    决定拒绝，不得降级）。识别条件：整段精确匹配（`fullmatch`——任何尾随
    字符、前缀大小写变体都不匹配）；时点段须能经 `normalize_z_time` 往返
    一致（真实旧写端的时点来自规范化 Z 串，非法日期/时刻在这里被拒）；
    卡版本段不进 `tk-` 版本命名空间（那是 v1 键空间的规则版本前缀，已知
    版本只有 `tk-v1` 且必须带 64 位 hex 哈希段，未知 `tk` 版本一律拒绝）。"""
    if not isinstance(value, str):
        raise TypeError(f"机会串须为字符串，收到 {type(value).__name__}")
    m = LEGACY_OPP_ID_RE.fullmatch(value)
    if m is None:
        return None
    card_version = m.group("card_version")
    if card_version.lower().startswith("tk-"):
        return None
    timepoint = m.group("timepoint_utc")
    try:
        if normalize_z_time(timepoint, "timepoint_utc") != timepoint:
            return None
    except ValueError:
        return None
    return (card_version, timepoint, m.group("action"))


def verify_opportunity_id(opp_id: str, fields: Mapping) -> None:
    """读端：与生产端**同一函数**重算 ID 再比对——格式不合法或与完整键不符
    即拒（机会构造时核 ID 与完整键相符——裁决第 9 项）。"""
    expected = opportunity_id_v1(fields)
    _split_v1(opp_id)
    if opp_id != expected:
        raise ValueError(
            f"机会 ID {opp_id!r} 与完整 trade_key 复算值 {expected!r} 不符"
            "（读端核验失败，fail-closed）")


def classify_opportunity_id(value) -> tuple[str, str]:
    """识别机会串的版本（D127 裁决三-1/四；codex 2026-12-03 裁决 Q5 ① 双端共用
    同一预期表 `tests/fixtures/opp_id_classify_vectors.json`）：
    - `opp:tk-v1:<64hex>` → ("v1", 哈希段)；
    - 真实旧写端模板 `opp:{卡版本}:{时点Z串}:{动作}`（已知旧记录格式，原串上
      整段精确匹配）→ ("legacy", 原样保留的旧串)——旧报告仍可读，不混入 v1
      键空间；
    - 其余一切属于 `opp:` 命名空间的串（任何大小写、全角冒号、前导空白或
      控制格式字符变体；未知 tk 版本即使拼成旧模板形状也拒）→ 拒绝（fail-closed，
      防伪造与前缀联结；不得解析失败就降级为旧串）；
    - 空串／纯空白／纯前导控制格式字符 → 拒绝；
    - 其余非 `opp:` 开头的串 → ("legacy", 原串)（现行旧可读串处置不变；识别
      命名空间时跳过前导的空白与 Cc／Cf 字符，组合标记不跳）。
    """
    if not isinstance(value, str):
        raise TypeError(f"机会串须为字符串，收到 {type(value).__name__}")
    if value.startswith(OPPORTUNITY_ID_PREFIX):
        return ("v1", _split_v1(value))
    # 任何大小写、全角、前导空白或控制格式字符变体的 opp: 前缀都进严格分支——
    # 伪造的前缀变体不得当旧串保留；只有真实旧写端模板（已知旧记录格式，在原串
    # 上整段精确匹配）判 legacy，其余（坏哈希、首尾空白、大小写变体、未知 tk
    # 版本、多字段、错分隔符）一律拒绝，不降级为 legacy（D127 四）。
    if _in_opp_namespace(value):
        if parse_legacy_opportunity_id(value) is None:
            raise ValueError(
                f"该字符串属于 opp: 命名空间，原串不符合已知格式——既不是严格 "
                f"v1 ID（{OPPORTUNITY_ID_PREFIX}<64 位小写 hex>），也不是已知旧记录"
                f"格式 opp:{{卡版本}}:{{时点Z串}}:{{动作}}：{value!r}")
        return ("legacy", value)
    if not _skip_leading(value):
        raise ValueError(
            f"机会串不能为空串、纯空白或纯前导控制／格式字符，收到 {value!r}")
    return ("legacy", value)


def full_key_tuple(fields: Mapping) -> tuple:
    """完整键元组：规范化后的 15 个值按 `TRADE_KEY_FIELDS` 字段序排列——
    跨版联结只认它（不认前缀或可读片段）。"""
    canon = canonical_trade_key_fields(fields)
    return tuple(canon[name] for name in TRADE_KEY_FIELDS)


def bridge_legacy_to_v1(records: Iterable[tuple]) -> dict:
    """从携带**完整 trade_key 字段**的旧机会记录建桥：旧串 → v1 ID
    （裁决第 9 项：需要跨版本联结时，从旧记录的完整键建映射；单凭旧字符串
    无法可靠转换）。每项可为：
    - `(旧串, 完整 15 字段)`——现行规则建桥，旧串只用于查找映射；
    - `(旧串, 完整 15 字段, 动作名)`——旧串是真实旧模板时另做**原样重建
      核对**（D127 四）：动作名不在 15 字段键内，由调用方显式传入；键规范
      化后的 `card_version`、`timepoint_utc` 须与旧串解析三元组一致（时点
      按规范化 Z 串比较——异写法折同一 Z 串），动作名须与旧串解析的动作
      一致，且由三元组原样重建 `opp:{卡版本}:{时点}:{动作}` 必须与旧串
      逐字符相同——任一不符即拒。给不出对应字段就不做重建核对（现行规则）。
    旧 ID 本身必须是非 `opp:` 前缀的真实旧可读串、或真实旧模板串（按已知
    旧记录格式识别；其余 `opp:` 串在 classify 处已拒），非空非纯空白
    （空串/纯空白拒——规格审 §6 N2 的最低格式闸；非空白旧串原样保留、
    不规范化）；同一旧 ID 绑两个不同完整键 → 拒绝。"""
    bridge: dict[str, str] = {}
    for item in records:
        if not isinstance(item, (tuple, list)) or len(item) not in (2, 3):
            raise ValueError(
                f"桥的记录项须为 (旧串, 完整键) 或 (旧串, 完整键, 动作名)，"
                f"收到 {item!r}")
        legacy_id, fields = item[0], item[1]
        legacy_action = item[2] if len(item) == 3 else None
        kind, _ = classify_opportunity_id(legacy_id)
        if kind != "legacy":
            raise ValueError(
                f"桥的键须为旧可读串，收到带 opp: 前缀的 {legacy_id!r}")
        if not legacy_id.strip():
            raise ValueError(
                f"桥的键须为非空旧可读串，收到空串/纯空白 {legacy_id!r}")
        if legacy_action is not None:
            parsed = parse_legacy_opportunity_id(legacy_id)
            if parsed is None:
                raise ValueError(
                    f"给了动作名 {legacy_action!r} 但旧串 {legacy_id!r} 不是"
                    "已知旧记录格式——无法原样重建核对，拒绝")
            if not isinstance(legacy_action, str):
                raise ValueError(
                    f"动作名须为字符串，收到 {legacy_action!r}")
            canon = canonical_trade_key_fields(fields)
            if canon["card_version"] != parsed[0] \
                    or canon["timepoint_utc"] != parsed[1]:
                raise ValueError(
                    f"完整键的 card_version/timepoint_utc 与旧串解析三元组"
                    f"（{parsed[0]!r}, {parsed[1]!r}）不符——原样重建核对拒绝")
            if legacy_action != parsed[2]:
                raise ValueError(
                    f"调用方动作名 {legacy_action!r} 与旧串解析的动作 "
                    f"{parsed[2]!r} 不符——原样重建核对拒绝")
            rebuilt = f"opp:{parsed[0]}:{parsed[1]}:{parsed[2]}"
            if rebuilt != legacy_id:
                raise ValueError(
                    f"原样重建核对失败：重建串 {rebuilt!r} ≠ 原串 "
                    f"{legacy_id!r}——拒绝")
        oid = opportunity_id_v1(fields)
        if legacy_id in bridge and bridge[legacy_id] != oid:
            previous = bridge[legacy_id]
            raise ValueError(
                f"旧 ID {legacy_id!r} 绑定了两个不同的完整键"
                f"（{previous!r} 与 {oid!r}）——桥拒绝歧义")
        bridge[legacy_id] = oid
    return bridge


def join_by_full_key(bridge: Mapping[str, str], key_fields: Mapping) -> str:
    """跨版联结：只接受**完整 15 字段键**——规范化重算 v1 ID 后查桥；键不
    完整（前缀/可读片段）或不在桥上 → 拒绝（裁决第 9 项）。"""
    if set(key_fields) != set(TRADE_KEY_FIELDS):
        raise ValueError(
            "跨版联结凭完整键：字段子集/超集一律拒绝（不凭前缀或可读片段联结）")
    oid = opportunity_id_v1(key_fields)
    if not isinstance(bridge, Mapping) or oid not in bridge.values():
        raise ValueError(f"完整键的 v1 ID {oid!r} 不在桥上——拒绝联结")
    return oid


# ================================================================ d61.frozen 白名单

#: v2a-k1（现核：`ln 900` 版本，Spec/Quality PASS 绑定固定提交）允许进入
#: 冻结的键：四个有限数——center（中心）、mean_w（目标格全部计划日的等权
#: 毛均值，口径订正见 D61_FROZEN_MEANINGS）、guard（保护下界）、radius
#: （半径，向上封装的 binary64 值）。核返回的这些
#: float 按 12-01 裁决第 2 项标为诊断值；白名单把它们钉成冻结量的**唯一**
#: 合法键集，改核（如 `ln(100·n_cell)`）须另立版本（K16）并扩表。
D61_FROZEN_REQUIRED: tuple[str, str, str, str] = ("center", "mean_w",
                                                  "guard", "radius")
D61_FROZEN_VERSIONS: dict[str, tuple[str, ...]] = {"v2a-k1":
                                                   D61_FROZEN_REQUIRED}

#: 四键的签准含义（D127 三-1(b) 表，逐键照录；单位一律 R）。mean_w 是
#: **目标格全部计划日的等权毛均值**（口径订正——不是「可见日毛均值」）：
#: 每个计划日内，可见行取毛 R，缺失行取全局支持下端 `a`，按该日全部计划
#: 行求均值，再对全部目标格计划日等权平均；回退到父层或动作层也取目标格
#: 的 `mean_w`。对读核实际算法一致：`d61_v2a._aggregate` 逐日把缺失行计
#: 为 `a`、按该日全部计划行求均值（d61_v2a.py:187-188），对全部计划日
#: 等权平均（:199），结果恒取目标格（cell）的 mean_w（:251）；radius 在
#: 有目标计划日且支持区间严格递增时须大于零（d61_v2a.py:242-247、:138）。
D61_FROZEN_MEANINGS: dict[str, str] = {
    "center": "核在实际选中层得到的毛收益中心，以导出的 binary64 值记录（R）。",
    "mean_w": "目标格全部计划日的等权毛均值（R）：每个计划日内，可见行取毛 R，"
              "缺失行取全局支持下端 a，按该日全部计划行求均值，再对全部目标格"
              "计划日等权平均；回退到父层或动作层也取目标格的 mean_w。",
    "guard": "核实际导出的、已向下定向舍入的保护下界（R）。",
    "radius": "核对内部高精度半径向上封装所得的 binary64 值（R）；有目标计划日"
              "且支持区间严格递增时须大于零。",
}


def _require_finite_binary64(value, name: str) -> float:
    """白名单数值键的类型面（D127 三-1 签准）：只收**有限 binary64 数**。
    整数（非 bool）能**无损**转为 binary64（绝对值 ≤ 2**53）才按该数接收；
    布尔、字符串、null、容器、NaN、正负无穷、转换溢出或有损的整数均拒绝。"""
    if isinstance(value, bool):
        raise ValueError(f"{name} 须为有限 binary64 数，收到布尔 {value!r}")
    if isinstance(value, int):
        if abs(value) > 2 ** 53:
            raise ValueError(
                f"{name} 须为能无损转为 binary64 的整数（绝对值 ≤ 2**53），"
                f"收到 {value!r}（转换溢出或有损即拒）")
        return float(value)
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError(f"{name} 须为有限 binary64 数，收到 {value!r}")


def frozen_whitelist_check(version, frozen, *, has_planned_days: bool = True,
                           support_strictly_increasing: bool = True) -> dict:
    """按版本白名单核验 `d61.frozen`（D127 三-1 签准）：键集合必须恰为
    该版本的必填键集（额外键、缺失键均拒）；值只收**有限 binary64 数**——
    JSON 整数能无损转换（绝对值 ≤ 2**53）才按该数接收，布尔、字符串、
    null、容器、NaN、±Inf、转换溢出或有损的整数一律拒绝（
    `_require_finite_binary64`）；`radius` 在**有目标计划日且支持区间严格
    递增**时须大于零——这两个条件由调用方以 `has_planned_days`/
    `support_strictly_increasing` 显式传入（缺省 True = 生产常态：模型行
    要求 planned_days≥1、核要求支持区间严格递增 `d61_v2a.py:138`，此时核
    的向上封装半径恒为正 `d61_v2a.py:242-247`）；白名单外版本一律拒绝
    （fail-closed）。返回归一为 float 的副本。"""
    if not isinstance(version, str) or version not in D61_FROZEN_VERSIONS:
        raise ValueError(
            f"d61.frozen 版本须在白名单 {sorted(D61_FROZEN_VERSIONS)} 内，"
            f"收到 {version!r}（版本外键集在签出前不开放）")
    required = D61_FROZEN_VERSIONS[version]
    if not isinstance(frozen, dict) or not frozen:
        raise ValueError("d61.frozen 须为非空 dict")
    missing = [k for k in required if k not in frozen]
    extra = [k for k in frozen if k not in set(required)]
    if missing or extra:
        raise ValueError(
            f"d61.frozen[{version!r}] 的键集必须恰为 {list(required)}："
            f"缺 {missing}，多 {extra}（额外键与缺失键均拒绝）")
    nums = {k: _require_finite_binary64(frozen[k], f"frozen[{k!r}]")
            for k in required}
    if has_planned_days and support_strictly_increasing \
            and not nums["radius"] > 0.0:
        raise ValueError(
            f"frozen['radius'] 须大于零（有目标计划日且支持区间严格递增时，"
            f"核的向上封装半径恒为正——d61_v2a.py:242-247、:138），收到 "
            f"{nums['radius']!r}")
    return nums


def _directed_down(x: Fraction) -> float:
    """精确有理数 → binary64 的**向下**定向舍入（照录核 `_directed_float`
    的方向语义：下界向下封装）。float(x) 是就近舍入；若落在 x 之上则退到
    前一个 binary64。"""
    f = float(x)
    if f > x:
        f = math.nextafter(f, float("-inf"))
    return f


def recompute_lower_guard_from_frozen(frozen: Mapping,
                                      support_a) -> tuple[float, float]:
    """冻结量路径复算（核口径：内部精确有理数算术、出口一次定向舍入）——
    lower = max(a, center − |center − mean_w| − radius)、
    guard = max(a, mean_w − radius)，其中 a 是支持契约的全局下端（来自
    支持块，不在 frozen 里）；mean_w 是目标格全部计划日的等权毛均值
    （D127 口径订正，签准含义见 D61_FROZEN_MEANINGS；回退到父层或动作层
    也取目标格的 mean_w）。复算公式是 v2a-k1 的冻结公式；换核须另立
    版本与白名单条目（K16）。**纯复算函数：只返回复算值** `(L, G)`——不核
    位等、不核支持上界或闭区间，也不是承诺验证完整冻结记录的入口（带四键的
    核验走 `check_frozen_consistency`，直存走 `validate_direct_lower_gross`）；
    四键仍先过白名单核。"""
    return _recompute_v2a_k1(frozen_whitelist_check("v2a-k1", frozen),
                             support_a)


def _recompute_v2a_k1(nums: dict, support_a) -> tuple[float, float]:
    """纯复算原语：按四键与 `a` 复得 `(L, G)`，只返回复算值（不核位等、不核
    范围）；位等与上界核在调用它的入口做。"""
    a = Fraction(_require_finite(support_a, "support_a"))
    center = Fraction(nums["center"])
    mean_w = Fraction(nums["mean_w"])
    radius = Fraction(nums["radius"])
    lower_exact = max(a, center - abs(center - mean_w) - radius)
    guard_exact = max(a, mean_w - radius)
    return _directed_down(lower_exact), _directed_down(guard_exact)


def _bits64(x: float) -> bytes:
    """binary64 的 8 字节大端表示（D127 三-1：位等判等用
    `struct.pack(">d", x)`——`+0.0` 与 `−0.0` 数值相等但 8 字节不同，
    差一 ulp 也不同；判等必须是位等）。"""
    return struct.pack(">d", x)


def _contract_endpoint(value, name: str) -> float:
    """支持契约的一个端点（**契约端点出口**）：类型与数值口径沿用
    `_require_finite_binary64`（非布尔整数须在研究端整数区间 abs(n) ≤ 2**53
    内、有限 float），只做两件契约专属的事——
    ① 整数落在区间之外时，拒因点名「超出研究端整数区间」（codex 2026-12-04
       第六批裁决 Q2 N-3）：`2**53+2`、`2**54` 这类整数可精确表示，不再误报为
       转换有损；受理范围不变，`_require_finite_binary64` 自身的文案不动（冻结
       四键仍用它）；
    ② 已验的 float 子类归一为内建 float（同批 N-6）：取端点的原始 binary64 值
       （`float.__float__`，不经子类改写的 `__float__`），位串不变。"""
    try:
        endpoint = _require_finite_binary64(value, name)
    except ValueError:
        if isinstance(value, int) and not isinstance(value, bool) \
                and abs(value) > 2 ** 53:
            raise ValueError(
                f"{name} 超出研究端整数区间（研究端对整数类型端点采用连续精确"
                f"整数区间 abs(n) ≤ 2**53，±2**53 可收），收到 {value!r}") from None
        raise
    return float.__float__(endpoint)


def _validated_support_contract(support) -> dict[str, tuple[float, float]]:
    """支持契约的共用校验（codex 2026-12-04 第五批裁决 Q2 (ii)(iv)：冻结门与
    直存门共用；第六批 Q2 N-5：研究端 `PlanBook` 与 `check_support` 也走它；
    口径镜像生产端 `plan_rows._validated_support`）。契约须为 Mapping、键集恰为
    `OUTCOMES`；每个结局的界**只收长度为 2 的 `list`／`tuple`**
    （`[下端, 上端]`）——`bytes`、`bytearray`、`memoryview`、字符串、集合与
    其它序列一律拒（它们能被解包成两个整数或两个数，但不是契约）；两端都是
    无损的有限 binary64 数（`_contract_endpoint` → `_require_finite_binary64`：
    整数须在研究端整数区间 abs(n) ≤ 2**53 内；布尔、NaN、±Inf、字符串、
    `Decimal` 等一律拒）；逐结局要求下端 < 上端（退化界、反向界都拒）。坏契约
    统一抛受控的 `ValueError`，消息点名结局与收到的形状或端点（非 Mapping
    只写收到的类型，不带原对象 repr）。返回归一为内建 float 的
    `{结局: (下端, 上端)}`；只核契约本身，不核任何结果值。"""
    if not isinstance(support, Mapping):
        raise ValueError(
            "支持契约须为三结局各有 [下端, 上端] 的映射（入口收完整契约，"
            f"不只收全局下端 a），收到 {type(support).__name__}")
    if set(support) != set(OUTCOMES):
        raise ValueError(
            f"支持契约须恰好覆盖 {OUTCOMES}，收到 "
            f"{sorted(str(k) for k in support)!r}")
    bounds: dict[str, tuple[float, float]] = {}
    for outcome in OUTCOMES:
        pair = support[outcome]
        if not isinstance(pair, (list, tuple)):
            raise ValueError(
                f"support[{outcome!r}] 须为长度为 2 的 list 或 tuple"
                f"（[下端, 上端]），收到 {type(pair).__name__} {pair!r}")
        if len(pair) != 2:
            raise ValueError(
                f"support[{outcome!r}] 须为长度为 2 的 list 或 tuple"
                f"（[下端, 上端]），收到长度 {len(pair)} 的 "
                f"{type(pair).__name__} {pair!r}")
        lo = _contract_endpoint(pair[0], f"support[{outcome!r}] 下端")
        hi = _contract_endpoint(pair[1], f"support[{outcome!r}] 上端")
        if not lo < hi:
            raise ValueError(
                f"support[{outcome!r}] 须严格递增（下端 < 上端），"
                f"收到 {(lo, hi)!r}")
        bounds[outcome] = (lo, hi)
    return bounds


def _support_envelope(support) -> tuple[float, float]:
    """完整支持契约 → `(a, max(b_o))`（codex 2026-12-04 合并裁决 Q3 ③）。

    承诺验证完整冻结记录的入口，上端必须来自调用方传入的契约。契约的形状与
    数值口径只有一份：`_validated_support_contract`（两门共用）——须为
    Mapping、键集恰为 `OUTCOMES`、每个结局只收长度为 2 的 `list`／`tuple`、
    两端都是无损的有限 binary64 数、逐结局下端 < 上端。`a = min(下端)`、
    `max(b_o) = max(上端)`。契约缺失、形状不符、含非有限数、退化或反向一律
    ValueError：参数必填，没有缺省值，也没有无穷上界的旁路。"""
    bounds = _validated_support_contract(support)
    return (min(bounds[outcome][0] for outcome in OUTCOMES),
            max(bounds[outcome][1] for outcome in OUTCOMES))


def check_frozen_consistency(version, frozen: Mapping, support: Mapping[str,
                             tuple[float, float]], *, lower_gross=None,
                             has_planned_days: bool = True,
                             support_strictly_increasing: bool = True
                             ) -> tuple[float, float]:
    """双路径一致性（裁决第 2 项 + D127 三-1）与支持上界（codex 2026-12-04
    合并裁决 Q3 ③）：**`frozen`（四键）必填**——本入口不受理只存 `lower_gross`
    的直存记录，直存另有入口 `validate_direct_lower_gross`；`lower_gross`
    可选，同时供两条路径（双写）时，冻结量复算值与所存值必须**逐位相等**
    （定向下界）；`frozen` 内存的 guard 也必须与复算值位等（内部自洽锚）。
    差一 ulp 即拒。

    `support` 是调用方传入的**完整支持契约**（三结局各有 `[下端, 上端]` 的
    映射；本入口自己校验，形状与数值口径只有一份——
    `_validated_support_contract`，与直存门共用），由它导出
    `a = min(下端)` 与 `max(b_o) = max(上端)`——复算沿用 `_recompute_v2a_k1`
    （`L`、`G` 都取 `max(a, …)`、出口一次向下舍入）。位等之后再核 `L ≤
    max(b_o)` 与 `G ≤ max(b_o)`（闭区间 `[a, max(b_o)]`；下端由截断保证，
    不必再核）：位等只证明四键与 `lower_gross` 互相自洽，自洽的越界值核产
    不出，一律拒，拒因点名最大上界与越界的那一个。契约缺失、形状不符、退化
    或反向、含非有限数一律拒——参数必填，没有缺省无穷上界，也没有可选参数能
    跳过上端核。
    `has_planned_days`/`support_strictly_increasing` 透传白名单核的
    radius > 0 条件门（缺省 True = 生产常态，见 `frozen_whitelist_check`）。
    返回 `(L, G)`。"""
    nums = frozen_whitelist_check(version, frozen,
                                  has_planned_days=has_planned_days,
                                  support_strictly_increasing
                                  =support_strictly_increasing)
    a, b_max = _support_envelope(support)
    lower, guard = _recompute_v2a_k1(nums, a)
    # 位等判等（D127 三-1）：8 字节 `struct.pack(">d")` 比较——`!=` 会把
    # `+0.0` 与 `−0.0` 判成相同；差一 ulp、零的符号位不同均拒绝。
    if _bits64(nums["guard"]) != _bits64(guard):
        raise ValueError(
            f"d61.frozen 的 guard {nums['guard']!r} 与冻结量复算值 {guard!r} "
            "不 8 字节位等（差一 ulp、零的符号位不同也拒）——两条路径须复得"
            "同一个按核规则定向舍入的下界")
    if lower_gross is not None:
        stored = _require_finite(lower_gross, "lower_gross")
        if _bits64(stored) != _bits64(lower):
            raise ValueError(
                f"lower_gross {stored!r} 与冻结量复算值 {lower!r} 不 8 字节"
                "位等（差一 ulp、零的符号位不同也拒；只存 lower_gross 的生产"
                "路径不受影响）")
    # 支持上界（codex 2026-12-04 合并裁决 Q3 ③，镜像生产端 `_validate_d61` 的 B-1
    # 修复）：带四键的两条路径上复得的 L 与 G 均须不高于 max(b_o)。位等只证明
    # 四键与 lower_gross 互相自洽——自洽的越界值核产不出、普通 JSON 手造可得，
    # 此前能从本入口进入。仅四键路径同样核：否则删掉同一记录的 lower_gross 仍可
    # 交付越界的毛下界。L、G 都取 max(a, …) 且出口向下舍入，恒有 a ≤ L ≤ G，
    # 下端不必再核。
    inside = f"[a, max(b_o)] = [{a!r}, {b_max!r}]"
    if lower > b_max:
        raise ValueError(
            f"{'lower_gross 与' if lower_gross is not None else ''}按四键复得的"
            f"毛下界 L ({lower!r}) 高于支持契约最大上端 max(b_o) = {b_max!r}；"
            f"须落在闭区间 {inside} 内（四键互相自洽不等于落在支持内——越界的"
            "自洽值核产不出，一律拒）")
    if guard > b_max:
        raise ValueError(
            f"frozen.guard 与按四键复得的保护下界 G ({guard!r}) 高于支持契约"
            f"最大上端 max(b_o) = {b_max!r}；须落在闭区间 {inside} 内（四键互相"
            "自洽不等于落在支持内——越界的自洽值核产不出，一律拒）")
    return lower, guard


def validate_direct_lower_gross(version, lower_gross,
                                support: Mapping[str, tuple[float, float]]
                                ) -> tuple[float, float]:
    """直存路径核验（D127 三-1(c) 表行一 + S5）：只存核实际返回的
    `lower_gross`（`frozen` 为 null）是合法生产路径——但**版本先核**：
    `v2a-k1` 之外的版本拒，即使 `frozen` 为 null（裁决三-1(a)「只存
    `lower_gross` 也须核版本」）。`lower_gross` 须为有限 binary64（类型门
    同四键）；`a = min(bounds[o][0])` 与 `max(b_o) = max(bounds[o][1])`
    取自调用方传入的支持契约（**不得写死 −2**），核 `a ≤ lower_gross ≤
    max(b_o)`。支持契约与冻结门共用同一份校验
    （`_support_envelope` → `_validated_support_contract`）：每个结局只收
    长度为 2 的 `list`／`tuple`、端点为无损有限 binary64、下端 < 上端；坏
    契约统一抛受控的 `ValueError`，拒因与冻结门逐字相同。返回 `(a, max(b_o))`
    供调用方记账。不要求持有原始计划行、补四键或再跑估计器（裁决明示直存
    是合法生产路径；核没有中心时 `frozen=null、lower_gross=a` 同样过此门）。"""
    if not isinstance(version, str) or version not in D61_FROZEN_VERSIONS:
        raise ValueError(
            f"d61.version 须在白名单 {sorted(D61_FROZEN_VERSIONS)} 内——"
            f"只存 lower_gross 也须核版本（frozen 为 null 不豁免），收到 "
            f"{version!r}")
    value = _require_finite_binary64(lower_gross, "lower_gross")
    # 契约校验只有一份（去重）：与冻结门同走 _support_envelope →
    # _validated_support_contract，受理范围与拒因相同。
    a, b_max = _support_envelope(support)
    if not a <= value <= b_max:
        raise ValueError(
            f"lower_gross {value!r} 越出支持契约范围 [{a!r}, {b_max!r}]"
            "（核要求 a ≤ lower_gross ≤ max(b_o)——D127 三-1(c) 表行一）")
    return a, b_max
