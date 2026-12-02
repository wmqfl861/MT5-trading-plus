"""B2 物理开发视图：网格与物理时间戳的**双向**核差（T241；评审员点 3）。

四类核差（每处都有条目，进 diff-export.json 供独立复核）：

- 缺 bar：网格有、数据无——连续缺的网格钟点并成一段 ``[首根缺失, 恢复首根)``；
- 多出 bar：数据有、网格无（落在哪类关闭窗里就记哪类原因，否则 unexpected）；
- 重复 bar：同一时间戳出现多次（视图构建本身会拒绝重复，此类别常为 0，
  但核差结果必须始终给出全部四类——空清单也要有核差结果）；
- 正常休市：规则内的关闭（周末窗、每日休市、节假日、提前收盘），逐段列条目。

有效缺口（unexpected / micro_gap / 两侧都有 bar 的来源接缝段）才登记进
known_gaps（折内分段复位的唯一依据）；正常休市**不**登记（否则每折都会在
每个周末被切开）。原因词表：weekend / daily_break / holiday / early_close /
source_seam / micro_gap / unexpected。归段：缺口归到切片 [切片起点, 测试窗末)
覆盖它的折，复位位置 = 恢复首根（该折缺口后第一段的第一根）。
"""
from __future__ import annotations

from collections import Counter
from datetime import date as _date, timedelta

import pandas as pd

from mt5quant.research.iterate.devview import SCHEMA_VERSION, norm_ts
from mt5quant.research.iterate.devview_calendar import closed_cause

EFFECTIVE_CAUSES = ("micro_gap", "unexpected", "source_seam")
SEAM_CAUSE = "source_seam"
MICRO_GAP_MAX_BARS = 2          # ≤2 根的意外缺段记 micro_gap（与主仓质检的口径一致）


def _date_of(ts: pd.Timestamp) -> _date:
    return ts.date()


def _hour_of(ts: pd.Timestamp) -> int:
    return int(ts.hour)


def _runs(times: list[pd.Timestamp], picked: list[int]) -> list[list[pd.Timestamp]]:
    """按下标连续性并段：picked 是升序下标，相邻下标的时刻并成一段。"""
    out: list[list[pd.Timestamp]] = []
    for i in picked:
        if out and i == out[-1]["idxs"][-1] + 1:
            out[-1]["idxs"].append(i)
        else:
            out.append({"idxs": [i]})
    return [[times[i] for i in r["idxs"]] for r in out]


def _classify_missing(run: list[pd.Timestamp], cal: dict, domain: tuple[_date, _date],
                      first_actual: pd.Timestamp | None,
                      last_actual: pd.Timestamp | None) -> str:
    """缺段的原因：优先规则内关闭（防御；规则内钟点本就不进网格），再按视图边界
    （首根实际 bar 之前 / 末根之后 = 来源接缝）、长度（micro_gap）、其余 unexpected。"""
    causes = {closed_cause(cal, _date_of(t), _hour_of(t)) for t in run}
    for known in ("holiday", "weekend", "early_close", "daily_break"):
        if causes == {known}:
            return known
    d0 = _date.fromisoformat(cal["domain"]["start"])
    d1 = _date.fromisoformat(cal["domain"]["end"])
    at_start = _date_of(run[0]) == domain[0] == d0
    at_end = _date_of(run[-1]) == domain[1] == d1
    before_first = first_actual is not None and run[0] < first_actual
    after_last = last_actual is not None and run[-1] > last_actual
    if at_start or at_end or before_first or after_last:
        return SEAM_CAUSE
    return "micro_gap" if len(run) <= MICRO_GAP_MAX_BARS else "unexpected"


def _closed_entries(cal: dict) -> list[dict]:
    """正常休市条目：全日期域逐小时扫规则内的关闭，按"同因且绝对钟点连续"并段。"""
    d0 = _date.fromisoformat(cal["domain"]["start"])
    d1 = _date.fromisoformat(cal["domain"]["end"])
    out: list[dict] = []
    cur: dict | None = None
    prev_abs: int | None = None
    d = d0
    while d <= d1:
        for h in range(24):
            cause = closed_cause(cal, d, h)
            abs_idx = (d - d0).days * 24 + h
            if cause is None:
                cur = None
            elif cur is not None and cur["cause"] == cause and prev_abs == abs_idx - 1:
                cur["bars"] += 1
                cur["_last"] = (d, h)
            else:
                cur = {"kind": "normal_closure", "cause": cause, "bars": 1,
                       "start": pd.Timestamp(d) + pd.Timedelta(hours=h), "_last": (d, h)}
                out.append(cur)
            prev_abs = abs_idx if cause is not None else None
        d += timedelta(days=1)
    for e in out:
        e["start"] = e["start"].isoformat()
        e["end"] = (pd.Timestamp(e["_last"][0])
                    + pd.Timedelta(hours=e["_last"][1] + 1)).isoformat()
        del e["_last"]
    return out


def diff_grid(grid: list[pd.Timestamp], actual_times, cal: dict, *,
              view_end, fold_slices=None) -> dict:
    """双向核差主函数。grid 来自 expand_grid（升序）；actual_times 是视图的 bar 时间
    （允许带重复——重复是核差类别之一）；view_end 是尾段缺口的哨兵恢复点；
    fold_slices：[{"n": 折号, "start": ts, "stop": ts}, …]（含预热的运行切片），
    用于把缺口归到受影响的折。只数 bar、分类、定位，不算任何收益。"""
    actual = sorted(norm_ts(t) for t in actual_times)
    actual_set = set(actual)
    grid = sorted(norm_ts(t) for t in grid)
    grid_set = set(grid)
    counts = Counter(actual)
    dup_times = sorted(t for t, c in counts.items() if c > 1)

    missing_idx = [i for i, t in enumerate(grid) if t not in actual_set]
    extra_times = [t for t in counts if t not in grid_set]
    fold_slices = fold_slices or []

    def folds_of(a: pd.Timestamp, b: pd.Timestamp) -> list[int]:
        """归段口径：与折运行切片的**实际 bar**（stop = 切片末根，含端点）相交才列。"""
        return [s["n"] for s in fold_slices
                if pd.Timestamp(s["start"]) < b and pd.Timestamp(s["stop"]) >= a]

    entries: list[dict] = []
    gaps: list[dict] = []
    n_missing = 0
    for run in _runs(grid, missing_idx):
        n_missing += len(run)
        after = [t for t in actual if t > run[-1]]
        end = after[0] if after else pd.Timestamp(view_end)
        cause = _classify_missing(run, cal, (_date.fromisoformat(cal["domain"]["start"]),
                                             _date.fromisoformat(cal["domain"]["end"])),
                                  actual[0] if actual else None,
                                  actual[-1] if actual else None)
        inside = (bool(actual) and run[0] > actual[0]) and (end in actual_set)   # 两侧都有 bar 才可复位
        folds = folds_of(run[0], end)
        entry = {"kind": "missing_bar_run",
                 "start": run[0].isoformat(), "end": end.isoformat(),
                 "grid_expected_first": run[0].isoformat(), "grid_expected_last": run[-1].isoformat(),
                 "grid_expected_bars": len(run),
                 "data_actual_next_bar": after[0].isoformat() if after else None,
                 "cause": cause, "classification": "effective_gap" if cause in EFFECTIVE_CAUSES
                 else "normal_closure",
                 "registered": bool(inside and cause in EFFECTIVE_CAUSES),
                 "folds": folds, "reset_at": end.isoformat() if end in actual_set else None,
                 "source": "bidirectional-diff vs explicit grid rules"}
        entries.append(entry)
        if entry["registered"]:
            gaps.append({"start": run[0].isoformat(), "end": end.isoformat(), "cause": cause,
                         "bars_missing": len(run), "folds": folds,
                         "reset_at": entry["reset_at"],
                         "source": entry["source"]})
    n_extra = 0
    for t in extra_times:
        n_extra += counts[t]
        entries.append({"kind": "extra_bar", "start": t.isoformat(), "end": None,
                        "data_actual_bars": counts[t], "grid_expected": False,
                        "cause": closed_cause(cal, _date_of(t), _hour_of(t)) or "unexpected",
                        "classification": "anomaly", "folds": folds_of(t, t + pd.Timedelta(hours=1)),
                        "reset_at": None,
                        "source": "bidirectional-diff vs explicit grid rules"})
    for t in dup_times:
        entries.append({"kind": "duplicate_bar", "start": t.isoformat(), "end": None,
                        "data_actual_bars": counts[t], "grid_expected": t in grid_set,
                        "cause": "duplicate", "classification": "anomaly", "folds": [],
                        "reset_at": None,
                        "source": "bidirectional-diff vs explicit grid rules"})
    closed = _closed_entries(cal)
    for e in closed:
        e["folds"] = folds_of(pd.Timestamp(e["start"]), pd.Timestamp(e["end"]))
        e["reset_at"] = None
        e["classification"] = "normal_closure"
        e["source"] = "calendar rule"
    entries.extend(closed)
    entries.sort(key=lambda e: (e["start"], e["kind"]))
    by_cause = Counter(g["cause"] for g in gaps)
    closed_by_cause = Counter()
    for e in closed:
        closed_by_cause[e["cause"]] += e["bars"]          # 按根数计（不是按段数）
    return {"schema": SCHEMA_VERSION,
            "domain": dict(cal["domain"]),
            "conventions": {
                "known_gaps_end": "恢复首根（含）：缺口 [首根缺失, 恢复首根)，end 是缺口后"
                                  "第一根现存 bar；缺登记段（trailing/接缝）end 为哨兵",
                "closure_end": "排他端点：normal_closure 条目的 end = 最后一个关闭钟点 + 1h",
                "closure_counts": "normal_closure 计数含被 extra_bar 占用的钟点（这些钟点"
                                  "既是规则内关闭、又有数据）：核算式 "
                                  "data_actual + missing_bars + normal_closure_bars = "
                                  "全域小时数 + extra_bars（占用与休市并存，各自自洽）",
                "folds": "归段口径：与折运行切片的实际 bar 相交才列（stop=切片末根，含端点）；"
                         "caused_cut=false 表示缺口在切片内但未产生切段"},
            "counts": {"missing_bars": n_missing, "missing_runs": len(
                [e for e in entries if e["kind"] == "missing_bar_run"]),
                "extra_bars": n_extra, "extra_bars_distinct": len(extra_times),
                "duplicate_bars": len(dup_times),
                "normal_closure_bars": sum(e["bars"] for e in closed),
                "grid_expected_bars": len(grid), "data_actual_bars": len(actual)},
            "gaps": sorted(gaps, key=lambda g: g["start"]),
            "known_gaps": [{"start": g["start"], "end": g["end"], "reason": g["cause"]}
                           for g in sorted(gaps, key=lambda g: g["start"])],
            "gap_counts_by_cause": dict(by_cause),
            "normal_closures": closed,
            "normal_closure_counts_by_cause": dict(closed_by_cause),
            "entries": entries}


def fold_slices_from_times(times, *, warmup_bars: int) -> list[dict]:
    """每个折的运行切片（与 walkforward.fold_slice 同一公式）：start = 切片首根
    t.iloc[max(0, t1−warmup)]，stop = **切片末根** t.iloc[t2−1]（含端点）。
    用末根而非恢复首根：边界洞里的缺口不接触本折任何 bar，不得归入本折。"""
    from mt5quant.research.iterate.walkforward import plan_monthly_windows
    t = pd.to_datetime(pd.Series(list(times))).reset_index(drop=True)
    out = []
    for n, w in enumerate(plan_monthly_windows(t), start=1):
        start = max(0, w["t1"] - int(warmup_bars))
        out.append({"n": n, "start": t.iloc[start],
                    "stop": t.iloc[max(start, w["t2"] - 1)]})
    return out
