"""T234 纯合成预研：合成交易日历的确定性用例（方案 v4 §2.4、§4.4、§4.6）。

- 固定 339 对日历：2017-01 起 68 个整月止于 2022-08；每月工作日
  20/21/22/23 天的月数 9/18/23/18；67×5+4=339 个触发日；678 个互异日期。
- 窗口末根规则：e = 13:00/17:00 UTC 时 e+24 是下一交易日同时槽的开盘
  （e+23 才是 12:00/16:00）；周五顺延周一。
- 稀疏档 2017 年 1–8 月前缀（65/85/130/174 个工作日、上限 32/42/65/87）。
- 触发日数档：N_days = ceil(T/r) + 10；r=.10,T=1000 共 10,010 日止于
  2055-05-14、跨 461 个日历月；A-2 共 2,296 日。
- 决策小时：A-1 = 13:00 UTC，A-2 = 13:00/17:00 UTC；全年固定 UTC−04:00。

只用 datetime 算术，不读任何数据文件。
"""
import sys
from datetime import date, timedelta
from pathlib import Path

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import calendar as t234cal  # noqa: E402


def _weekdays_of_month(y: int, m: int) -> int:
    d = date(y, m, 1)
    cnt = 0
    while (d.year, d.month) == (y, m):
        if d.weekday() < 5:
            cnt += 1
        d += timedelta(days=1)
    return cnt


# ---------------------------------------------------------- 固定 339 对日历


def test_fixed_geometry_months_end_2022_08():
    cal = t234cal.fixed_geometry_calendar()
    assert cal.n_days > 0
    first, last = cal.dates[0], cal.dates[-1]
    assert first == date(2017, 1, 3) or first == date(2017, 1, 2)
    # 68 个整月：2017-01 … 2022-08
    assert last <= date(2022, 8, 31)
    assert (last.year, last.month) == (2022, 8)
    # 日历覆盖 68 个日历月且都是完整月（首日是该月第一个工作日）
    months = []
    for d in cal.dates:
        mk = (d.year, d.month)
        if not months or months[-1] != mk:
            months.append(mk)
    assert len(months) == 68
    assert months[0] == (2017, 1) and months[-1] == (2022, 8)


def test_fixed_geometry_weekday_histogram_9_18_23_18():
    """每月工作日 20/21/22/23 天的月数是 9/18/23/18（第六份裁决第 14 项）。"""
    months = []
    y, m = 2017, 1
    for _ in range(68):
        months.append(_weekdays_of_month(y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    hist = {}
    for w in months:
        hist[w] = hist.get(w, 0) + 1
    assert hist == {20: 9, 21: 18, 22: 23, 23: 18}
    assert min(months) >= 20


def test_fixed_geometry_trigger_marks_339_and_678_dates():
    cal = t234cal.fixed_geometry_calendar()
    state = t234cal.fixed_geometry_marks(cal)
    flags = state["flags"]
    assert int(flags.sum()) == 339  # 67×5 + 4
    # 前 67 个月各标第 3/7/11/15/19 个交易日；末月只标前四个
    marks_by_month = []
    cur = None
    for i, d in enumerate(cal.dates):
        mk = (d.year, d.month)
        if mk != cur:
            cur = mk
            marks_by_month.append([])
        if flags[i]:
            marks_by_month[-1].append(len(marks_by_month[-1]) * 0 + i)
    # 换算成月内序数（1 起）
    month_starts = [0]
    for i in range(1, len(cal.dates)):
        if (cal.dates[i].year, cal.dates[i].month) != (
            cal.dates[i - 1].year,
            cal.dates[i - 1].month,
        ):
            month_starts.append(i)
    month_starts.append(len(cal.dates))
    ordinals = []
    for s, e in zip(month_starts[:-1], month_starts[1:]):
        ordinals.append([j - s + 1 for j in range(s, e) if flags[j]])
    assert all(o == [3, 7, 11, 15, 19] for o in ordinals[:67])
    assert ordinals[67] == [3, 7, 11, 15]
    # 678 个互异日期（339 触发 + 339 对照，构造上互不相交）
    ctrl = state["expected_controls"]
    assert len(set(ctrl)) == 339
    trig_dates = {cal.dates[i] for i in range(cal.n_days) if flags[i]}
    ctrl_dates = {cal.dates[i] for i in ctrl}
    assert len(trig_dates | ctrl_dates) == 678
    assert not (trig_dates & ctrl_dates)


# ---------------------------------------------------------- 窗口末根规则


def test_window_end_is_next_trading_day_same_hour():
    cal = t234cal.calendar_from_months(2)  # 2017-01..02
    idx_thu = cal.index_of_date(date(2017, 1, 5))  # 周四
    assert cal.dates[idx_thu].weekday() == 3
    # e = 周四 13:00 → e+24 是周五 13:00 的开盘（不是 12:00）
    nxt, hour = cal.window_end(idx_thu, 13)
    assert cal.dates[nxt] == date(2017, 1, 6) and hour == 13
    nxt, hour = cal.window_end(idx_thu, 17)
    assert cal.dates[nxt] == date(2017, 1, 6) and hour == 17


def test_window_end_friday_rolls_to_monday():
    cal = t234cal.calendar_from_months(1)
    idx_fri = cal.index_of_date(date(2017, 1, 6))  # 周五
    assert cal.dates[idx_fri].weekday() == 4
    nxt, hour = cal.window_end(idx_fri, 13)
    assert cal.dates[nxt] == date(2017, 1, 9)  # 周一
    assert cal.dates[nxt].weekday() == 0
    assert hour == 13


def test_window_end_incomplete_at_calendar_tail():
    cal = t234cal.calendar_from_n_days(10)
    assert cal.window_end(cal.n_days - 1, 13) is None  # 末根无次日


def test_window_crosses_month_boundary():
    cal = t234cal.calendar_from_months(2)
    last_jan = max(d for d in cal.dates if d.month == 1)
    idx = cal.index_of_date(last_jan)
    assert cal.window_crosses_month(idx, 13) is True
    mid = cal.index_of_date(date(2017, 1, 10))
    assert cal.window_crosses_month(mid, 13) is False


# ---------------------------------------------------------- 日历规格


def test_sparse_prefix_calendars_weekdays_and_caps():
    for m, wd, cap in ((3, 65, 32), (4, 85, 42), (6, 130, 65), (8, 174, 87)):
        cal = t234cal.calendar_from_months(m)
        assert cal.n_days == wd, f"S-{m}: {cal.n_days} != {wd}"
        assert cal.dates[0] == date(2017, 1, 2)
        assert t234cal.pair_capacity_upper(cal) == cap


def test_n_days_formula_and_long_calendar():
    assert t234cal.n_days_for(200, 0.25) == 810
    assert t234cal.n_days_for(400, 0.25) == 1610
    assert t234cal.n_days_for(1000, 0.25) == 4010
    assert t234cal.n_days_for(1200, 0.25) == 4810
    assert t234cal.n_days_for(1000, 0.4375) == 2296  # A-2
    cal = t234cal.calendar_from_n_days(10010)
    assert cal.dates[0] == date(2017, 1, 2)
    assert cal.dates[-1] == date(2055, 5, 14)
    span = (cal.dates[-1].year - 2017) * 12 + cal.dates[-1].month
    assert span == 461  # 461 个日历月（2017-01 … 2055-05）


def test_decision_hours_and_fixed_offset():
    assert t234cal.decision_hours("A1") == (13,)
    assert t234cal.decision_hours("A2") == (13, 17)
    # 信号根收盘 12:59/16:59 → e = 13:00/17:00 的开盘
    assert t234cal.SIGNAL_CLOSE_MINUTES == (12 * 60 + 59, 16 * 60 + 59)
    # 全年固定 UTC−04:00（manifest 写明），13:00Z ↔ 当地 09:00
    assert t234cal.FIXED_UTC_OFFSET == "-04:00"
    assert t234cal.local_clock(13) == "09:00"
    assert t234cal.local_clock(17) == "13:00"


def test_months_and_month_keys():
    cal = t234cal.calendar_from_months(2)
    assert cal.month_key(0) == (2017, 1)
    idx_feb = next(i for i, d in enumerate(cal.dates) if d.month == 2)
    assert cal.month_key(idx_feb) == (2017, 2)


def test_distance_in_trading_days_2_to_5():
    cal = t234cal.calendar_from_months(1)
    idx = cal.index_of_date(date(2017, 1, 10))
    cand = cal.candidates_within(idx, lo=2, hi=5)
    dists = sorted(abs(j - idx) for j in cand)
    assert dists[0] >= 2 and dists[-1] <= 5
    assert 2 in dists and 5 in dists and 1 not in dists


def test_calendar_rejects_duplicate_dates():
    """绑定三轮（日 ID 冲突）：Calendar 构造须验证日期唯一——两个索引对应
    同一 UTC 日期即冲突，按索引占用发现不了，必须在构造处停止。"""
    import pytest

    d = date(2017, 1, 3)
    with pytest.raises(ValueError, match="唯一|冲突"):
        t234cal.Calendar(dates=(d, d, d))
    # 正常工作日序列不受影响
    cal = t234cal.Calendar(dates=(date(2017, 1, 2), date(2017, 1, 3),
                                  date(2017, 1, 4)))
    assert cal.n_days == 3
