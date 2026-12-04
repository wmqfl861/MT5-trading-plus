"""T234 纯合成预研：合成交易日历（方案 v4 §2.4、§4.4、§4.6）。

冻结口径（第六份裁决）：
- 起始日 2017-01-02（周一）；只有周一至周五，无假日、无缺根；时间一律 UTC。
- 每日恰 24 个整点 H1 时槽（00–23 UTC）。
- 决策小时：A-1 = 13:00 UTC（纽约 09:00），A-2 = 13:00、17:00 UTC
  （纽约 09:00、13:00）；合成日历全年固定 UTC−04:00，manifest 写明固定偏移。
- 信号根 = 决策小时前一根（收盘 12:59/16:59），收盘后的下一根开盘为
  e = 13:00/17:00；持有窗 [e, e+K]（K = 24）按实际应有时槽逐对核到
  e+24 —— e+24 是下一交易日 13:00/17:00 的开盘（e+23 才是次日
  12:00/16:00）；周五顺延周一（槽序按交易日推进，窗口跨周末自然落
  周一同时槽）；窗口完整性只在日历末端可能失败。
- 按触发日数档：N_days = ceil(T_target/r) + 10（两端各 5 个普通缓冲日）。
- 稀疏档：2017 年 1 月起的整月前缀（3/4/6/8 个月），不加缓冲。
- 固定 339 对几何：2017-01 起 68 个整月止于 2022-08；每月工作日
  20/21/22/23 天的月数是 9/18/23/18；67×5+4 = 339 个触发日、678 个互异日期。

只用标准库 datetime 算术；不读任何数据。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

# ---------------------------------------------------------------- 冻结常量

CAL_START = date(2017, 1, 2)  # 首个交易日（周一）
SLOTS_PER_DAY = 24
K_HOLD = 24  # 持有窗根数（设计 v3 §4.1：入场根 e，标签最迟 e+K 的开盘）
DECISION_HOUR_A1 = (13,)  # 13:00 UTC（固定 UTC−04:00 的纽约 09:00）
DECISION_HOUR_A2 = (13, 17)  # 13:00、17:00 UTC
SIGNAL_CLOSE_MINUTES = (12 * 60 + 59, 16 * 60 + 59)  # 12:59 / 16:59
FIXED_UTC_OFFSET = "-04:00"  # 纯合成日历全年固定偏移（manifest 写明）

# 触发日数档的 (T_target, r) → N_days = ceil(T/r)+10；A-2 的 2,296 日同式
A2_N_DAYS = 2296

FIXED_GEOMETRY_MONTHS = 68  # 2017-01 … 2022-08
FIXED_GEOMETRY_MARK_DAYS = (3, 7, 11, 15, 19)  # 月内交易日序数（1 起）
FIXED_GEOMETRY_LAST_MONTH_MARKS = (3, 7, 11, 15)


def decision_hours(design: str) -> tuple[int, ...]:
    """决策小时（UTC）：A-1 唯一 13:00；A-2 为 13:00、17:00。"""
    if design == "A1":
        return DECISION_HOUR_A1
    if design == "A2":
        return DECISION_HOUR_A2
    raise ValueError(f"未知设计（须 A1/A2）：{design!r}")


def local_clock(utc_hour: int) -> str:
    """固定 UTC−04:00 下的当地钟点（13→09:00，17→13:00）。"""
    local = (utc_hour - 4) % 24
    return f"{local:02d}:00"


def n_days_for(t_target: int, r: float) -> int:
    """触发日数档的日历长度 N_days = ceil(T_target/r) + 10（含两端缓冲）。"""
    return math.ceil(t_target / r) + 10


# ---------------------------------------------------------------- 日历


@dataclass(frozen=True)
class Calendar:
    """合成交易日历：连续工作日序列 + 月键 + 窗口规则（§2.4）。"""

    dates: tuple[date, ...] = field(compare=True)
    design: str = "A1"

    def __post_init__(self):
        # 绑定三轮（日 ID 冲突）：两个索引对应同一 UTC 日期即冲突——按索引
        # 占用发现不了，构造处即停止
        if len(set(self.dates)) != len(self.dates):
            raise ValueError("日历日期须唯一：发现重复的 UTC 日期（绑定"
                             "三轮）")

    @property
    def n_days(self) -> int:
        return len(self.dates)

    def month_key(self, idx: int) -> tuple[int, int]:
        d = self.dates[idx]
        return (d.year, d.month)

    def index_of_date(self, d: date) -> int:
        lo, hi = 0, len(self.dates)
        target = d.toordinal()
        while lo < hi:
            mid = (lo + hi) // 2
            if self.dates[mid].toordinal() < target:
                lo = mid + 1
            else:
                hi = mid
        if lo >= len(self.dates) or self.dates[lo] != d:
            raise ValueError(f"{d} 不在日历内")
        return lo

    def candidates_within(self, idx: int, lo: int = 2, hi: int = 5) -> list[int]:
        """交易日距离在 [lo, hi] 的两侧候选（§2.3 的 2–5 日窗）。"""
        out = []
        for d in range(lo, hi + 1):
            for j in (idx - d, idx + d):
                if 0 <= j < self.n_days:
                    out.append(j)
        return sorted(set(out))

    def window_end(self, idx: int, hour: int) -> tuple[int, int] | None:
        """e+K 的末根：(idx+1, hour)——下一交易日同时槽的开盘；周五顺延
        周一；日历末端无次日时返回 None（窗口不完整，§2.3 记排除流水）。"""
        if hour not in DECISION_HOUR_A1 + DECISION_HOUR_A2:
            raise ValueError(f"小时 {hour} 不是预研的决策小时（13/17）")
        j = idx + 1
        if j >= self.n_days:
            return None
        return (j, hour)

    def window_crosses_month(self, idx: int, hour: int) -> bool:
        """[e, e+K] 是否跨 UTC 月界（窗只落在 idx 与 idx+1 两天上）。"""
        end = self.window_end(idx, hour)
        if end is None:
            return True  # 末端不完整，按不可评分处理
        return self.month_key(idx) != self.month_key(end[0])


def _trading_days_from(start: date, n: int) -> tuple[date, ...]:
    out = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return tuple(out)


def calendar_from_n_days(n_days: int, design: str = "A1") -> Calendar:
    """从 2017-01-02 起连续 n_days 个交易日（触发日数档；含缓冲）。"""
    if n_days <= 0:
        raise ValueError("n_days 须为正")
    return Calendar(_trading_days_from(CAL_START, n_days), design)


def calendar_from_months(n_months: int, design: str = "A1") -> Calendar:
    """2017 年 1 月起 n_months 个整月的工作日（稀疏档、固定几何），不加缓冲。"""
    if n_months <= 0:
        raise ValueError("n_months 须为正")
    out: list[date] = []
    y, m = 2017, 1
    for _ in range(n_months):
        d = date(y, m, 1)
        while (d.year, d.month) == (y, m):
            if d.weekday() < 5:
                out.append(d)
            d += timedelta(days=1)
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return Calendar(tuple(out), design)


def fixed_geometry_calendar() -> Calendar:
    """固定 339 对几何的状态日历：2017-01 起 68 个整月止于 2022-08（§4.4）。"""
    return calendar_from_months(FIXED_GEOMETRY_MONTHS)


def fixed_geometry_marks(cal: Calendar) -> dict:
    """固定几何的触发标记与构造保证的对照（验证用；配对仍由实际匹配器产出）。

    前 67 个月各标第 3/7/11/15/19 个交易日为触发日；末月只标前四个
    （3/7/11/15）——67×5+4 = 339 个触发日；合法对照 = 早两日的未标记日。
    """
    month_starts = [0]
    for i in range(1, cal.n_days):
        if cal.month_key(i) != cal.month_key(i - 1):
            month_starts.append(i)
    month_starts.append(cal.n_days)
    n_months = len(month_starts) - 1
    if n_months != FIXED_GEOMETRY_MONTHS:
        raise ValueError(f"固定几何须 68 个整月，得到 {n_months}")
    flags = [0] * cal.n_days
    for mi, (s, _e) in enumerate(zip(month_starts[:-1], month_starts[1:])):
        marks = (FIXED_GEOMETRY_MARK_DAYS
                 if mi < FIXED_GEOMETRY_MONTHS - 1
                 else FIXED_GEOMETRY_LAST_MONTH_MARKS)
        for pos in marks:
            flags[s + pos - 1] = 1
    expected_controls = [s + pos - 3 for mi, (s, _e) in
                         enumerate(zip(month_starts[:-1], month_starts[1:]))
                         for pos in (FIXED_GEOMETRY_MARK_DAYS
                                     if mi < FIXED_GEOMETRY_MONTHS - 1
                                     else FIXED_GEOMETRY_LAST_MONTH_MARKS)]

    return {
        "flags": np.array(flags, dtype=np.int8),
        "expected_controls": expected_controls,
        "month_starts": month_starts,
    }


def pair_capacity_upper(cal: Calendar) -> int:
    """日期占用上限 ⌊工作日数/2⌋（§4.6 稀疏档容量口径）。"""
    return cal.n_days // 2


def month_weekday_count(y: int, m: int) -> int:
    """该自然月的工作日数（周一至周五）。"""
    d = date(y, m, 1)
    cnt = 0
    while (d.year, d.month) == (y, m):
        if d.weekday() < 5:
            cnt += 1
        d += timedelta(days=1)
    return cnt
