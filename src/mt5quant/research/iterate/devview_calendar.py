"""B2 物理开发视图：预期 UTC 时间网格的**显式规则**与推导（T241；评审员点 3）。

规则全部从视图数据里数出来（裁决要求：不凭记忆填节假日、不写未来的休市）。
这套数据的交易时段在 2017–2023 间变过多次（券商改周末时段/每日休市钟点），所以
规则是**按段**给的：每段有日期范围与时制（est=UTC−5 / edt=UTC−4）——

- 日线级残段（2017-01/02，每天只有 00:00 UTC 一根——伪 H1 的尾巴）：连续
  ≥ MIN_DAILY_GRADE_DAYS 天"只有 0 点一根"判成日线级段，网格只预期 0 点；
- 每日休市（1 小时）：周一至周四"恰好缺一根"的钟点逐日采样，同值连续 ≥ MIN_BREAK_RUN_DAYS 天成段；冬/夏时制分开（est 22 / edt 21 稳定段）；周五最后一根：各周五末根采样，同值连续 ≥ MIN_FRIDAY_RUN 个周五成段；
- 周日微盘：每个周日的 bar 钟点集合采样（含"全天无 bar"），同集合连续 ≥ MIN_SUNDAY_RUN 个周日成段（Sunday 段多次变化，全部按段显式登记）；
- 节假日：工作日整天无 bar、以及"当日段规则预期有 bar 却整天无 bar"的周日；提前收盘：某日末根早于当日段规则、且形态干净（首根到末根是规则前缀、只缺每日休市那根）→ 按日登记实际末根钟点；晚开的日子记 derivation。

不足门槛的散段不成规则，落回该量最长的段（fallback）——它们与规则的差就是
核差清单里的逐条异常（不掩盖、不猜测）。周六出现任何 bar → 拒绝（前提不成立）。
derivation 带事实注记素材（周日偏离、过渡区逐日钟点、孤立整日洞待签认）；effective_h1_span 给 A-0 显式声明。
"""
from __future__ import annotations

from datetime import date as _date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from mt5quant.research.iterate.devview import SCHEMA_VERSION

NY_TZ = "America/New_York"
MIN_DAILY_GRADE_DAYS = 30     # 日线级残段的判段门槛（天）
MIN_BREAK_RUN_DAYS = 14       # 每日休市钟点的判段门槛（天）
MIN_FRIDAY_RUN = 6            # 周五末根的判段门槛（个周五）
MIN_SUNDAY_RUN = 6            # 周日微盘的判段门槛（个周日）
BREAK_DURATION_HOURS = 1
_MON_THU = (0, 1, 2, 3)


def ny_regime(d) -> str:
    """UTC 日期 d（按当日正午 UTC 判）的纽约时制：est（UTC−5）/ edt（UTC−4）。"""
    off = datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc).astimezone(
        ZoneInfo(NY_TZ)).utcoffset()
    if off == timedelta(hours=-5):
        return "est"
    if off == timedelta(hours=-4):
        return "edt"
    raise ValueError(f"{d.isoformat()} 纽约时区偏移 {off} 非 −5/−4 小时——拒绝推导（待人工裁决）")


def _table_domain(times):
    t = pd.to_datetime(pd.Series(list(times)))
    table: dict = {}
    for d, h in zip(t.dt.normalize(), t.dt.hour): table.setdefault(d, set()).add(int(h))
    return table, t.min().date(), t.max().date()


def _runs(samples, min_len):
    """按日期升序采样并成同值段（值变才打断）；不足 min_len 的"噪声段"剔除后重切、同值相邻段合并。"""
    def _segments(ss):
        runs, cur = [], None
        for d, v in ss:
            if cur is not None and v == cur["value"]:
                cur["end"], cur["n"] = d, cur["n"] + 1
            else:
                if cur is not None:
                    runs.append(cur)
                cur = {"start": d, "end": d, "value": v, "n": 1}
        if cur is not None:
            runs.append(cur)
        return runs
    runs = _segments(samples)
    noise_dates: set = set()
    pos = 0
    for r in runs:
        chunk = samples[pos:pos + r["n"]]
        if r["n"] < min_len:
            noise_dates.update(d for d, _ in chunk)
        pos += r["n"]
    kept = [(d, v) for d, v in samples if d not in noise_dates]
    merged: list = []
    for r in _segments(kept):
        if merged and r["value"] == merged[-1]["value"]:
            merged[-1]["end"], merged[-1]["n"] = r["end"], merged[-1]["n"] + r["n"]
        else:
            merged.append(r)
    return [r for r in merged if r["n"] >= min_len]


def _lookup(segments, fallback, d, regime, key):
    """按日期段查值；不在任何段内 → 该量该时制的 fallback（最长段的值）。"""
    dd = _as_date(d)
    for s in segments:
        if s["regime"] == regime and _date.fromisoformat(s["start"]) <= dd <= _date.fromisoformat(s["end"]): return s["value"]
    return fallback[f"{key}.{regime}"]


def derive_calendar(times) -> dict:
    """从视图 bar 的 UTC 时间推导显式的分段规则表（抛错 = 待人工裁决，不猜）。"""
    table, d0, d1 = _table_domain(times)
    all_days = [(dd, table.get(pd.Timestamp(dd), set()))
                for dd in pd.date_range(d0, d1, freq="D")]
    if any(hs for _, hs in all_days if pd.Timestamp(_).weekday() == 5):
        raise ValueError("周六出现了 bar——'周六无 bar'前提不成立，拒绝推导（待人工裁决）")
    dg = _runs([(dd, hs == {0}) for dd, hs in all_days if dd.weekday() != 5 and hs],
               MIN_DAILY_GRADE_DAYS)
    daily_grade = [{"start": r["start"].date().isoformat(), "end": r["end"].date().isoformat(),
                    "hour_utc": 0, "days": r["n"]}
                   for r in dg if r["value"] is True]
    in_dg = lambda ds: any(e["start"] <= str(pd.Timestamp(ds).date()) <= e["end"]
                           for e in daily_grade)
    rules: dict = {"daily_grade": {"segments": daily_grade, "hour_utc": 0},
                   "daily_break_utc_hour_segments": [], "friday_last_bar_utc_segments": [],
                   "sunday_session_utc_segments": [], "fallback": {}}
    der: dict = {"thresholds": dict(daily_grade_days=MIN_DAILY_GRADE_DAYS, break_run_days=MIN_BREAK_RUN_DAYS, friday_run=MIN_FRIDAY_RUN, sunday_run=MIN_SUNDAY_RUN)}
    fb_brk_start: dict = {}
    for regime in ("est", "edt"):
        brk = [(dd, min(set(range(24)) - hs)) for dd, hs in all_days
               if dd.weekday() in _MON_THU and hs and len(hs) >= 20 and not in_dg(dd)
               and ny_regime(dd) == regime and len(set(range(24)) - hs) == 1]
        brk_runs = _runs([(dd, v) for dd, v in brk], MIN_BREAK_RUN_DAYS)
        fri = [(dd, max(hs)) for dd, hs in all_days if dd.weekday() == 4 and hs
               and not in_dg(dd) and ny_regime(dd) == regime]
        fri_runs = _runs(fri, MIN_FRIDAY_RUN)
        sun = [(dd, frozenset(hs)) for dd, hs in all_days if dd.weekday() == 6
               and not in_dg(dd) and ny_regime(dd) == regime]
        sun_runs = _runs(sun, MIN_SUNDAY_RUN)
        fb_brk = max(brk_runs, key=lambda r: r["n"]) if brk_runs else None
        fallback_brk = fb_brk["value"] if fb_brk else None
        fb_brk_start[regime] = fb_brk["start"].date().isoformat() if fb_brk else None
        fallback_fri = max(fri_runs, key=lambda r: r["n"])["value"] if fri_runs else None
        fallback_sun = (max(sun_runs, key=lambda r: r["n"])["value"] if sun_runs else None)
        if fallback_brk is None or fallback_fri is None or fallback_sun is None:
            raise ValueError(f"{regime}：每日休市/周五末根/周日微盘没有任何稳定段——"
                             "拒绝推导（待人工裁决）")
        rules["daily_break_utc_hour_segments"] += [
            {"start": r["start"].date().isoformat(), "end": r["end"].date().isoformat(),
             "regime": regime, "value": r["value"], "days": r["n"]} for r in brk_runs]
        rules["friday_last_bar_utc_segments"] += [
            {"start": r["start"].date().isoformat(), "end": r["end"].date().isoformat(),
             "regime": regime, "value": r["value"], "fridays": r["n"]} for r in fri_runs]
        rules["sunday_session_utc_segments"] += [
            {"start": r["start"].date().isoformat(), "end": r["end"].date().isoformat(),
             "regime": regime, "value": sorted(r["value"]), "sundays": r["n"]} for r in sun_runs]
        rules["fallback"] = {**rules["fallback"],
                             f"daily_break_utc_hour.{regime}": fallback_brk,
                             f"friday_last_bar_utc.{regime}": fallback_fri,
                             f"sunday_session_utc.{regime}": sorted(fallback_sun)}
        der[regime] = {"n_break_samples": len(brk), "n_friday_samples": len(fri),
                       "n_sunday_samples": len(sun), "n_break_segments": len(brk_runs),
                       "n_friday_segments": len(fri_runs), "n_sunday_segments": len(sun_runs)}
    cal = {"schema": SCHEMA_VERSION, "rules": rules,
           "domain": {"start": d0.isoformat(), "end": d1.isoformat()},
           "derivation": der, "provenance": {}}
    holidays: list[dict] = []
    early: list[dict] = []
    late_open: list[str] = []
    for dd, hs in all_days:
        if not hs:
            if dd.weekday() != 5 and _day_rule(cal, dd):     # 周六无 bar 是规则本身
                kind = "周日全天无 bar（偏离所在段规则）" if dd.weekday() == 6 else "周五/工作日全天无 bar"
                holidays.append({"date": dd.date().isoformat(), "weekday": int(dd.weekday()), "note": kind + "——数据推导"})
            continue
        if _in_daily_grade(cal, dd):
            continue                                          # 日线级段内只有 0 点一根，即规则本身
        rule = _day_rule(cal, dd)
        if not rule:
            continue
        mx = max(hs)
        if min(hs) > min(rule):
            late_open.append(dd.date().isoformat())
        if dd.weekday() != 5 and mx < max(rule) and hs == {h for h in rule if h <= mx}:
            early.append({"date": dd.date().isoformat(), "weekday": int(dd.weekday()),
                          "last_bar_utc_hour": int(mx), "regime": ny_regime(dd),
                          "note": "当日最后一根早于段规则收盘——数据推导"})
    holidays.sort(key=lambda e: e["date"])
    early.sort(key=lambda e: e["date"])
    rules["holidays"] = holidays
    rules["early_closes"] = early
    der["n_dates_with_bars"] = len(table)
    der["late_open_days"] = late_open
    der["sunday_deviation_days"] = [   # 偏离所在段规则的周日（如 2018-10-21/28 的 22 点一有一无）
        {"date": dd.date().isoformat(), "hours": sorted(hs), "rule": sorted(_day_rule(cal, dd))}
        for dd, hs in all_days if dd.weekday() == 6 and hs and not in_dg(dd)
        and not _is_holiday(cal, dd) and set(hs) != _day_rule(cal, dd)]
    fb_starts = [v for v in fb_brk_start.values() if v]        # 时制稳定段的起点 = 过渡区结束
    if daily_grade and fb_starts:                              # 过渡区逐日钟点集合（含无 bar 日）
        zone_end = min(fb_starts)
        der["transition_zone_daily_hours"] = {
            dd.date().isoformat(): sorted(hs) for dd, hs in all_days
            if daily_grade[-1]["end"] < dd.date().isoformat() <= zone_end}
    hol_ts = [pd.Timestamp(e["date"]) for e in holidays]
    der["isolated_holiday_days"] = sorted(e["date"] for e in holidays   # 孤立整日洞——待签认（A-3）
        if sum(1 for h in hol_ts if abs((h - pd.Timestamp(e["date"])).days) <= 7) <= 1)
    cal["provenance"] = {
        "data_derived": ["daily_grade", "daily_break_utc_hour_segments",
                         "friday_last_bar_utc_segments", "sunday_session_utc_segments",
                         "holidays", "early_closes", "domain"],
        "manual_confirmed": [],        # 草稿运行：尚无人工签认；数据维护方签后回填
        "pending_review": ["manual_confirmed 为空——全部规则与段边界来自视图数据推导，未经人工对照"
                           "券商休市日历签认；2017 时制过渡区残余按异常如实进核差清单",
                           "事实注记：周日 00:00 UTC bar 落在纽约周六 19:00（冬）/20:00（夏）；含它的周日起止"
                           "与美国 DST 切换日不对齐（[0,23] 段 2018-07-01 起，晚于 03-11 十六周；2021-08-22 的"
                           "切换在夏令时中途）——只按段登记、不解码成因（独立复核同观察）；2018-10-21 与 "
                           "10-28 的周日 22:00 一有一无（换制翻转），偏离段规则的周日全列在 "
                           "derivation.sunday_deviation_days；过渡区逐日钟点集合见 transition_zone_daily_hours",
                           "待签认（A-3）：孤立整日洞（±7 天无其他节假日佐证，含 2018-02-01 星期四）现按节假日"
                           "登记——券商公告不能支持正常休市的，改按有效缺口重新核差；名单见 "
                           "derivation.isolated_holiday_days"]}
    return cal


def effective_h1_span(cal: dict) -> dict:
    """A-0 显式声明：transition_start = 日线级段末根次日；effective_h1_start =
    其后首个日历月月初。无日线级段（如合成场景）→ 两值 None。"""
    dg = cal["rules"]["daily_grade"]["segments"]
    if not dg:
        return {"transition_start": None, "effective_h1_start": None}
    dg_end = pd.Timestamp(dg[-1]["end"])
    return {"transition_start": (dg_end + pd.Timedelta(days=1)).date().isoformat(),
            "effective_h1_start": (dg_end.to_period("M") + 1).start_time.date().isoformat()}


def _as_date(d) -> _date:
    """日期或 Timestamp → datetime.date（Timestamp 输入的 isoformat 带时间，必须归一）。"""
    return pd.Timestamp(d).date()


def _in_daily_grade(cal: dict, d) -> bool:
    dd = _as_date(d).isoformat()
    return any(e["start"] <= dd <= e["end"] for e in cal["rules"]["daily_grade"]["segments"])


def _is_holiday(cal: dict, d) -> bool:
    dd = _as_date(d).isoformat()
    return any(e["date"] == dd for e in cal["rules"].get("holidays", []))


def _day_rule(cal: dict, d: _date) -> set[int]:
    """该日段规则的预期钟点集合（不含节假日/提前收盘/日 grade 的特殊化）。"""
    dt = pd.Timestamp(d)
    if dt.weekday() == 5:
        return set()
    if _in_daily_grade(cal, d):
        return {cal["rules"]["daily_grade"]["hour_utc"]}
    regime = ny_regime(d)
    brk = _lookup(cal["rules"]["daily_break_utc_hour_segments"],
                  cal["rules"]["fallback"], d, regime, "daily_break_utc_hour")
    if dt.weekday() == 6:
        return set(_lookup(cal["rules"]["sunday_session_utc_segments"],
                           cal["rules"]["fallback"], d, regime, "sunday_session_utc"))
    if dt.weekday() == 4:
        last = _lookup(cal["rules"]["friday_last_bar_utc_segments"],
                       cal["rules"]["fallback"], d, regime, "friday_last_bar_utc")
        return set(range(0, last + 1)) - ({brk} if brk <= last else set())
    return set(range(24)) - {brk}


def _announced_hit(cal: dict, d: _date, hour: int) -> bool:
    """A-3 签认改列：该钟点落在公告关闭窗 [收盘, 重开取整) 内 → announced_closure
    （正常休市，优先于周末/每日休市归类；重开取整钟点的实存 bar 保留）。"""
    dd = _as_date(d).isoformat()
    return any([dd, hour] in ac["closed_hours"]
               for ac in cal["rules"].get("announced_closures", []))


def _rule_hours(cal: dict, d: _date) -> set[int]:
    """该日最终预期的 UTC 钟点：节假日 → 空集；提前收盘 → 截到实际末根；
    公告关闭窗内的钟点扣除（重开取整后的实存 bar 保留）。"""
    if _is_holiday(cal, d):
        return set()
    base = _day_rule(cal, d)
    for e in cal["rules"].get("early_closes", []):
        if e["date"] == d.isoformat():
            base = {h for h in base if h <= e["last_bar_utc_hour"]}
            break
    return {h for h in base if not _announced_hit(cal, d, h)}


def closed_cause(cal: dict, d: _date, hour: int) -> str | None:
    """该钟点为何关闭：weekend/holiday/early_close/daily_break/source_seam（日线级残段
    非 0 点）/announced_closure（签认公告关闭窗，A-3）；预期有 bar → None。"""
    dt = pd.Timestamp(d)
    if _is_holiday(cal, d):
        return "holiday"
    if _announced_hit(cal, d, hour):
        return "announced_closure"
    if dt.weekday() == 5:
        return "weekend"
    if _in_daily_grade(cal, d):
        return None if hour == cal["rules"]["daily_grade"]["hour_utc"] else "source_seam"
    for e in cal["rules"].get("early_closes", []):     # 先于"在规则内"判定：提前收盘日的尾段
        if e["date"] == d.isoformat() and hour > int(e["last_bar_utc_hour"]):
            return "early_close"
    if hour in _day_rule(cal, d):
        return None
    brk = _lookup(cal["rules"]["daily_break_utc_hour_segments"],
                  cal["rules"]["fallback"], d, ny_regime(d), "daily_break_utc_hour")
    if dt.weekday() != 6 and hour == brk:
        return "daily_break"
    return "weekend"                        # 周日微盘之外的周末钟点 / 周五收盘后的钟点


def expand_grid(cal: dict) -> list[pd.Timestamp]:
    """按规则展开预期 UTC 时间戳（逐日、逐钟点；升序）。"""
    start = _date.fromisoformat(cal["domain"]["start"])
    end = _date.fromisoformat(cal["domain"]["end"])
    out: list[pd.Timestamp] = []
    d = start
    while d <= end:
        out.extend(pd.Timestamp(d) + pd.Timedelta(hours=h) for h in sorted(_rule_hours(cal, d)))
        d += timedelta(days=1)
    return out


def normalize_calendar(cal: dict) -> dict:
    """可哈希的规范载荷（规则 + 日期域 + provenance；derivation 不进哈希）。"""
    return {"schema": cal["schema"], "rules": cal["rules"], "domain": cal["domain"],
            "provenance": cal["provenance"]}
