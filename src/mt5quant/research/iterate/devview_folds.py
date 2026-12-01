"""B2 物理开发视图：24/6/6 滚动窗在视图上的**逐折覆盖表**（T241；B 节第 2 步审核点
"列实际有效折数和 OOS 年数"）。

只数 bar、定缺口与复位位置、判折是否有效；**不算任何收益、不运行任何策略**。

- 折号、训练/预热/测试范围（UTC 时间 + bar 数）：窗口规划用
  walkforward.plan_monthly_windows（与首轮协议同一冻结口径 24/6/6）；
- 预热 = 段起点到测试窗首根（切片公式与 fold_slice 同：max(0, t1 − warmup)；
  warmup 用 ENGINE_WARMUP_BARS=200 的协议下限——个别策略声明的回看更长，
  只会让切片更靠前，不影响这里的 bar 计数口径，如实注明）；
- 落在各段的缺口与复位位置：分段用 walkforward.fold_segments（与首轮协议同一实现），
  每段记 [首根, 末根) 与 post_gap；缺口复位位置 = 恢复首根（第一段 post_gap 段的首根）；
- 折是否有效：测试窗 bar 数 > 0 且至少有一个可运行段；
- 实际样本外年数：两个口径并列——日历口径 = Σ(测试窗长度)/365.25 天；
  bar 口径 = 测试窗 bar 总数 ÷ 数据实测每年 bar 数（observed_bars_per_year）。
  名义上 2017-01 → 2023-10 最多 9 折（≈4.5 年）；实际有效折数由窗口计划给出，
  末折之后的残段（2023-07 → 2023-10-24）不进任何测试窗，如实列出。
"""
from __future__ import annotations

import pandas as pd

from mt5quant.research.iterate.devview import SCHEMA_VERSION, norm_ts
from mt5quant.research.iterate.walkforward import (
    ENGINE_WARMUP_BARS,
    TEST_MONTHS,
    TRAIN_MONTHS,
    fold_segments,
    plan_monthly_windows,
)

OOS_YEARS_DIVISOR_DAYS = 365.25


def _gaps_in_slice(pairs, gaps, slice_start: int, t2: int, t) -> list[dict]:
    """落进该折运行切片的缺口（口径：与切片的**实际 bar** 相交才列——切片末根是
    t.iloc[t2−1]；落在切片末根与恢复首根之间"边界洞"里的缺口不列，它不接触本折
    任何 bar、也不产生切段）。每条记 caused_cut（切片两侧都有 bar 才真的切开）与
    reset_at（= 恢复首根在该切片内的位置；没切开 → None）。"""
    out = []
    if t2 <= slice_start:
        return out
    sub = t.iloc[slice_start:t2]
    for (a, b), g in zip(pairs, gaps):
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        if not (a <= t.iloc[t2 - 1] and b > t.iloc[slice_start]):
            continue
        caused = bool((sub < a).any() and (sub >= b).any())
        pos = int(sub.searchsorted(b, side="left"))
        out.append({"start": a.isoformat(), "end": b.isoformat(), "cause": g.get("cause"),
                    "caused_cut": caused,
                    "reset_at": t.iloc[slice_start + pos].isoformat()
                    if caused and pos < len(sub) else None})
    return out


def _slot_marks(times, pairs, gaps, windows, *, slots) -> dict:
    """A-5 逐槽标记：按各槽**实际回看**重排运行切片，区分训练/预热/测试里受缺口
    影响的位置，并按 post_gap 规则给缺口后段（前 200 根禁入）出标记。"""
    t = times
    marks = {}
    for s in slots:
        lookback = int(s["lookback_bars"])
        folds = []
        for n, w in enumerate(windows, start=1):
            ss = max(0, w["t1"] - lookback)
            segs = fold_segments(w, ss, t, pairs)
            spans = {"train": (t.iloc[w["t0"]], t.iloc[w["t1"] - 1]) if w["t1"] > w["t0"] else (None, None),
                     "warmup": (t.iloc[ss], t.iloc[w["t1"] - 1]),
                     "test": (t.iloc[w["t1"]], t.iloc[w["t2"] - 1])}
            affected = {"train": [], "warmup": [], "test": []}
            for (a, b), g in zip(pairs, gaps):
                for region, (lo, hi) in spans.items():
                    if lo is not None and a <= hi and b > lo:
                        affected[region].append(g["start"])
            resets = []
            for seg in segs:
                if not seg["post_gap"]:
                    continue
                pos = seg["start"]
                region = "test" if pos >= w["t1"] else "warmup"
                resets.append({"reset_at": t.iloc[pos].isoformat(), "region": region,
                               "no_entry_bars": ENGINE_WARMUP_BARS,
                               "no_entry_overlaps_test": bool(min(pos + ENGINE_WARMUP_BARS,
                                                                  seg["stop"]) > w["t1"])})
            folds.append({"n": n, "lookback_bars": lookback,
                          "slice_start": t.iloc[ss].isoformat(), "affected": affected,
                          "post_gap_resets": resets})
        marks[s["slot_id"]] = {"lookback_bars": lookback, "folds": folds}
    return marks


def fold_coverage(times, gaps, *, warmup_bars: int = ENGINE_WARMUP_BARS,
                  train_months: int = TRAIN_MONTHS, test_months: int = TEST_MONTHS,
                  slots=None) -> dict:
    """逐折覆盖表（含缺口归段与复位位置）。gaps：注记缺口 [{"start","end","cause"}, …]
    （取自 gaps/known_gaps.json；只有这些会触发折内分段复位）。
    slots：[{"slot_id","lookback_bars"}, …]（A-5）——给了就按各槽实际回看出逐槽标记。"""
    t = pd.to_datetime(pd.Series(list(times))).reset_index(drop=True)
    pairs = [(norm_ts(g["start"]), norm_ts(g["end"])) for g in gaps]
    windows = plan_monthly_windows(t, train_months=train_months, test_months=test_months)
    rows = []
    for n, w in enumerate(windows, start=1):
        slice_start = max(0, w["t1"] - int(warmup_bars))
        segs = fold_segments(w, slice_start, t, pairs)
        row = {
            "n": n,
            "train_start": w["train_start"].isoformat(), "train_end": w["test_start"].isoformat(),
            "train_bars": int(w["t1"] - w["t0"]),
            "warmup_bars": int(w["t1"] - slice_start),
            "warmup_slice_start": t.iloc[slice_start].isoformat(),
            "test_start": w["test_start"].isoformat(), "test_end": w["test_end"].isoformat(),
            "test_bars": int(w["t2"] - w["t1"]),
            "segments": [{"start": t.iloc[s["start"]].isoformat(),
                          "end": t.iloc[s["stop"] - 1].isoformat(),
                          "bars": int(s["stop"] - s["start"]), "post_gap": bool(s["post_gap"])}
                         for s in segs],
            "n_segments": int(len(segs)),
            "post_gap_segments": int(sum(1 for s in segs if s["post_gap"]))}
        row["gaps_in_slice"] = _gaps_in_slice(pairs, gaps, slice_start, w["t2"], t)
        row["valid"] = bool(w["t2"] > w["t1"] and segs)
        rows.append(row)
    test_bars_total = sum(r["test_bars"] for r in rows)
    cal_years = sum((pd.Timestamp(r["test_end"]) - pd.Timestamp(r["test_start"])).total_seconds()
                    / 86400.0 for r in rows) / OOS_YEARS_DIVISOR_DAYS
    from mt5quant.backtest.report import observed_bars_per_year
    bpy = observed_bars_per_year(t)
    tail = None
    if rows:
        last_end = pd.Timestamp(rows[-1]["test_end"])
        if t.iloc[-1] >= last_end:
            tail = {"start": last_end.isoformat(),
                    "end": (t.iloc[-1] + pd.Timedelta(hours=1)).isoformat(),
                    "bars": int((t >= last_end).sum()),
                    "note": "末折测试窗之后的残段：不进任何测试窗（裁决六 B2 接受）"}
    return {"schema": SCHEMA_VERSION,
            "window": {"train_months": train_months, "test_months": test_months,
                       "step_months": test_months, "warmup_bars": int(warmup_bars)},
            "folds": rows,
            **({"slot_marks": _slot_marks(t, pairs, gaps, windows, slots=slots)}
               if slots else {}),
            "summary": {"n_folds_effective": int(sum(1 for r in rows if r["valid"])),
                        "test_bars_total": int(test_bars_total),
                        "oos_years_calendar": round(cal_years, 6),
                        "oos_years_bars": (round(test_bars_total / bpy, 6) if bpy else None),
                        "bars_per_year_observed": bpy,
                        "gaps_total": len(pairs),
                        "folds_with_gaps": int(sum(1 for r in rows
                                                   if r["post_gap_segments"] > 0
                                                   or r["gaps_in_slice"])),
                        "residual_tail": tail}}
