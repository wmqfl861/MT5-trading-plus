"""T234 纯合成预研：R0 匹配器（方案 v4 §2.3、§4.3、§4.4；设计 v3 §6.1）。

匹配规则（§2.3，v4 按第六份裁决补全风险集）：
- 触发日按 UTC 日期升序处理；一个 UTC 日期（A-1）／一个（日期,小时）槽
  （A-2）在同一次匹配中至多占一个角色、只用一次；对照不复用（R0，C=1）。
- 对照候选：交易日距离 2–5；**在其自身日期截至相应首触小时 h*（含）尚无
  触发**（分别检查截至该小时的触发史、ATR 档、占用和可评分窗口；h* 之后
  的触发不反推当时资格）；同 ATR 档（A-1）；窗口 [e, e+K] 完整可评分。
- 最近者入选、等距取较早；盲配一次（输入只含 flags/band——真值隔离）。
- 跨月主口径：先盲配一次；只保留触发日、对照日及两端完整窗 [e, e+K] 都
  落在同一 UTC 月的对；剔除后不补配；三类跨月计数（两端异月／任一窗跨月／
  交集）满足容斥恒等式并逐表对账；三种归属敏感性（**全表**口径）并列报告
  （只报不判）。
- C2：跨档对数 > 0 即 INVALID（匹配器缺陷）——由计数器 cross_band_pairs
  报出，enforce_band=False 仅用于测试检查器本身。

A-2（诊断；§3.3）：日期-小时层 R0，同一日期可在不同小时占不同角色；每个
（日期,小时）至多一个角色；无 ATR 档约束（冻结构造未含档位）。

只用标准库与 numpy；不读任何数据、不看任何结局。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import numpy as np

from . import calendar as t234cal

DIST_LO, DIST_HI = 2, 5


@dataclass
class MatchResult:
    """一次匹配的产出：配对表、留存（主分析）与剔除、排除流水、跨月三类
    计数（含容斥对账）、未占用对照数、跨档对数、三种归属敏感性。"""

    pairs: list[dict] = field(default_factory=list)
    retained: list[dict] = field(default_factory=list)
    removed: list[dict] = field(default_factory=list)
    exclusions: list[dict] = field(default_factory=list)
    cross_month: dict = field(default_factory=dict)
    unoccupied_controls: int = 0
    cross_band_pairs: int = 0
    attribution_sensitivity: dict = field(default_factory=dict)


def assert_occupancy_a1(pairs: list[dict]) -> None:
    """A-1 占用断言（§5.4；审核①绑定二轮 D）：一个 UTC 日期在同一次匹配
    中至多占一个角色——触发/对照互不复用；违规即 ValueError。"""
    triggers: set = set()
    controls: set = set()
    for p in pairs:
        t, c = int(p["t_idx"]), int(p["c_idx"])
        if t == c:
            # 绑定三轮（占用逐行）：单对内同日期自配对——两端先查集合后加入
            # 的原实现漏网
            raise ValueError(f"角色占用：日期 {t} 在同一对内既触发又对照")
        if t in triggers or t in controls:
            raise ValueError(f"角色占用：日期 {t} 重复使用")
        if c in controls or c in triggers:
            raise ValueError(f"角色占用：日期 {c} 重复使用")
        triggers.add(t)
        controls.add(c)


def assert_occupancy_a2(pairs: list[dict]) -> None:
    """A-2 占用断言（§5.4；审核①绑定二轮 D）：同一 (日期, 小时) 至多一个
    角色；**同一日期可在不同小时占不同角色**（合法，保留规则）；违规即
    ValueError。"""
    seen: dict = {}
    for p in pairs:
        for slot in ((int(p["t_idx"]), int(p["hour"])),
                     (int(p["c_idx"]), int(p["hour"]))):
            if slot in seen:
                raise ValueError(f"（日期,小时）槽复用：{slot}")
            seen[slot] = True


def pair_table_sha(pairs: list[dict]) -> str:
    """配对表 SHA-256：按 (t_idx, hour, c_idx) 排序后规范 JSON 的哈希——
    与行序无关（乱序重放逐位相同）。"""
    rows = sorted((int(p["t_idx"]), int(p.get("hour", -1)), int(p["c_idx"]))
                  for p in pairs)
    blob = json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


# ---------------------------------------------------------------- A-1（日期层）


def match_a1(view: dict, cal: t234cal.Calendar, hour: int = 13,
             enforce_band: bool = True) -> MatchResult:
    """A-1 日期层 R0 匹配（§2.3）。view 只含 flags/band（真值隔离）。"""
    # 绑定三轮（真值泄漏）：夹带额外字段的视图立即停止——正常入口只传
    # flags/band，多出的字段（如 wins/truth_latents）意味着结局信息混入
    extra = sorted(set(view) - {"flags", "band"})
    if extra:
        raise ValueError(f"视图夹带额外字段 {extra}——真值泄漏嫌疑，盲配"
                         "只收 flags/band（绑定三轮；经运行层转封存类停止）")
    flags = view["flags"]
    band = view["band"]
    if hour not in t234cal.decision_hours(cal.design):
        raise ValueError(f"小时 {hour} 不是设计 {cal.design} 的决策小时")
    res = MatchResult()
    occupied: set[int] = set()
    used_as_control: set[int] = set()
    n_both = n_win = n_inter = 0
    sens = {"trigger_month": {}, "control_month": {}, "later_window_month": {}}

    for t in np.flatnonzero(flags == 1):
        t = int(t)
        # 触发窗完整（只在日历末端失败）
        if cal.window_end(t, hour) is None:
            res.exclusions.append({"t_idx": t, "reason": "window_incomplete"})
            continue
        best = None
        for c in sorted(cal.candidates_within(t, DIST_LO, DIST_HI),
                        key=lambda j: (abs(j - t), j)):
            # 风险集：对照在其自身日期截至 h*（含）尚无触发（A-1 单小时）
            if flags[c] != 0:
                continue
            # 占用与档位
            if c in occupied:
                continue
            if enforce_band and band[c] != band[t]:
                continue
            # 对照窗可评分
            if cal.window_end(c, hour) is None:
                continue
            best = c
            break
        if best is None:
            res.exclusions.append({"t_idx": t, "reason": "no_eligible_control"})
            continue
        c = best
        occupied.add(t)
        occupied.add(c)
        used_as_control.add(c)
        if band[c] != band[t]:
            res.cross_band_pairs += 1
        both_diff = cal.month_key(t) != cal.month_key(c)
        w_t = cal.window_crosses_month(t, hour)
        w_c = cal.window_crosses_month(c, hour)
        pair = {"t_idx": t, "c_idx": c, "distance": abs(t - c), "hour": hour,
                "band": int(band[t]), "month_t": cal.month_key(t),
                "month_c": cal.month_key(c), "both_diff_month": bool(both_diff),
                "window_cross_t": bool(w_t), "window_cross_c": bool(w_c)}
        res.pairs.append(pair)
        # 归属敏感性按全表记账（§2.3 预登记"全表三种归属"；留存对的三个
        # 归属恒等，计数照记）
        _attribute(res, sens, cal, pair)
        if both_diff:
            n_both += 1
        if w_t or w_c:
            n_win += 1
        if both_diff and (w_t or w_c):
            n_inter += 1
        if both_diff or w_t or w_c:
            res.removed.append(pair)
            res.exclusions.append({"t_idx": t, "reason": "cross_month_removed",
                                   "c_idx": c})
        else:
            res.retained.append(pair)

    union = len(res.removed)
    if union != n_both + n_win - n_inter:
        raise ValueError(f"容斥对账失败：并集 {union} != "
                         f"{n_both} + {n_win} − {n_inter}")
    res.cross_month = {"both_diff_month": n_both, "any_window_cross": n_win,
                       "intersection": n_inter, "union": union}
    res.unoccupied_controls = cal.n_days - len(used_as_control)
    res.attribution_sensitivity = sens
    assert_occupancy_a1(res.pairs)  # §5.4 角色占用终检（整张表）
    return res


def _attribute(res: MatchResult, sens: dict, cal: t234cal.Calendar,
               pair: dict) -> None:
    """三种归属敏感性（只报不判，**全表口径**，§2.3 预登记）：对全部配对
    （留存与被剔除）各记 归触发月／归对照月／归两个窗中较晚结束的月份——
    留存对两端同月且窗不跨月，三个归属恒等、计数照记。窗末用
    min(idx+1, n−1) 兜底（末端不完整的对按窗首日所在月计）。"""
    t, c = pair["t_idx"], pair["c_idx"]
    sens["trigger_month"][pair["month_t"]] = \
        sens["trigger_month"].get(pair["month_t"], 0) + 1
    sens["control_month"][pair["month_c"]] = \
        sens["control_month"].get(pair["month_c"], 0) + 1
    end_t = cal.dates[min(t + 1, cal.n_days - 1)]
    end_c = cal.dates[min(c + 1, cal.n_days - 1)]
    later = max(end_t, end_c)
    mk = (later.year, later.month)
    sens["later_window_month"][mk] = sens["later_window_month"].get(mk, 0) + 1


# ---------------------------------------------------------------- A-2（日期-小时层）


def match_a2(view: dict, cal: t234cal.Calendar) -> MatchResult:
    """A-2 日期-小时层 R0 匹配（§3.3）：每个触发的（日期,小时）各配一对，
    对照候选在其自身日期截至该小时（含）尚无触发；同一（日期,小时）至多
    一个角色；同一日期可在不同小时占不同角色。"""
    # 绑定三轮（真值泄漏）：A-2 视图只收 flags——多带任何字段即停止
    extra = sorted(set(view) - {"flags"})
    if extra:
        raise ValueError(f"视图夹带额外字段 {extra}——真值泄漏嫌疑，A-2"
                         "盲配只收 flags（绑定三轮）")
    flags_by_hour = view["flags"]
    hours = sorted(flags_by_hour.keys())
    if tuple(hours) != t234cal.decision_hours(cal.design):
        raise ValueError(f"A-2 须含决策小时 {t234cal.decision_hours(cal.design)}")
    res = MatchResult()
    occupied: set[tuple[int, int]] = set()
    used_as_control: set[tuple[int, int]] = set()
    n_both = n_win = n_inter = 0
    sens = {"trigger_month": {}, "control_month": {}, "later_window_month": {}}

    instances = sorted((int(t), int(h)) for h in hours
                       for t in np.flatnonzero(flags_by_hour[h] == 1))
    for t, h in instances:
        if (t, h) in occupied:
            res.exclusions.append({"t_idx": t, "hour": h,
                                   "reason": "trigger_slot_occupied"})
            continue
        if cal.window_end(t, h) is None:
            res.exclusions.append({"t_idx": t, "hour": h,
                                   "reason": "window_incomplete"})
            continue
        best = None
        for c in sorted(cal.candidates_within(t, DIST_LO, DIST_HI),
                        key=lambda j: (abs(j - t), j)):
            # 风险集：对照日期截至 h（含）各小时都无触发
            if any(flags_by_hour[g][c] != 0 for g in hours if g <= h):
                continue
            if (c, h) in occupied:
                continue
            if cal.window_end(c, h) is None:
                continue
            best = c
            break
        if best is None:
            res.exclusions.append({"t_idx": t, "hour": h,
                                   "reason": "no_eligible_control"})
            continue
        c = best
        occupied.add((t, h))
        occupied.add((c, h))
        used_as_control.add((c, h))
        both_diff = cal.month_key(t) != cal.month_key(c)
        w_t = cal.window_crosses_month(t, h)
        w_c = cal.window_crosses_month(c, h)
        pair = {"t_idx": t, "c_idx": c, "distance": abs(t - c), "hour": h,
                "month_t": cal.month_key(t), "month_c": cal.month_key(c),
                "both_diff_month": bool(both_diff), "window_cross_t": bool(w_t),
                "window_cross_c": bool(w_c)}
        res.pairs.append(pair)
        # 归属敏感性按全表记账（§2.3 预登记"全表三种归属"；留存对的三个
        # 归属恒等，计数照记）
        _attribute(res, sens, cal, pair)
        if both_diff:
            n_both += 1
        if w_t or w_c:
            n_win += 1
        if both_diff and (w_t or w_c):
            n_inter += 1
        if both_diff or w_t or w_c:
            res.removed.append(pair)
            res.exclusions.append({"t_idx": t, "hour": h,
                                   "reason": "cross_month_removed", "c_idx": c})
        else:
            res.retained.append(pair)

    union = len(res.removed)
    if union != n_both + n_win - n_inter:
        raise ValueError(f"容斥对账失败：并集 {union} != "
                         f"{n_both} + {n_win} − {n_inter}")
    res.cross_month = {"both_diff_month": n_both, "any_window_cross": n_win,
                       "intersection": n_inter, "union": union}
    res.unoccupied_controls = cal.n_days * len(hours) - len(used_as_control)
    res.attribution_sensitivity = sens
    assert_occupancy_a2(res.pairs)  # §5.4 槽占用终检（整张表）
    return res


_HOUR_COL = {13: 0, 17: 1}


def a2_daily_diff(retained: list[dict], wins: np.ndarray,
                  n_days: int) -> np.ndarray:
    """日级差 D_t：该日全部（留存）配对差的等权平均（§3.3）。wins 形状
    (n_days, 2)，列 0/1 对应 13/17 时。"""
    sums = np.zeros(n_days)
    cnts = np.zeros(n_days, dtype=np.int64)
    for p in retained:
        col = _HOUR_COL[p["hour"]]
        x = float(wins[p["t_idx"], col] - wins[p["c_idx"], col])
        sums[p["t_idx"]] += x
        cnts[p["t_idx"]] += 1
    out = np.zeros(n_days)
    mask = cnts > 0
    out[mask] = sums[mask] / cnts[mask]
    return out
