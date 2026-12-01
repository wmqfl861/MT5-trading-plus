"""T234 纯合成预研：R0 匹配器的确定性用例（方案 v4 §2.3、§4.3、§4.4；设计 v3 §6.1）。

- 对照在其自身日期截至首触小时 h*（含）尚无触发；后续小时触发不反推资格。
- 最近、等距取早；距离窗 2–5 个交易日；一个日期（A-1）／一个（日期,小时）
  （A-2）至多一个角色；对照不复用。
- 错档日距 2 更近、合法日距 3 稍远 → 必须选合法日；跨档对数 > 0 即 INVALID。
- 跨月并集剔除（两端异月/任一窗跨月/交集，容斥对账）、剔除后不补配。
- 盲配一次：匹配器输入只含 flags/band（真值隔离），结局只在配对成立后相减。
- 固定 339 对几何由实际匹配器产出（早两日合法对照、339 对全部留存、SHA 复现）。

全部用手造状态表，不读任何数据。
"""
import sys
from datetime import date
from pathlib import Path

import numpy as np

_T234_PARENT = Path(__file__).resolve().parents[1] / "scripts" / "research"
if str(_T234_PARENT) not in sys.path:
    sys.path.insert(0, str(_T234_PARENT))

from t234 import calendar as t234cal  # noqa: E402
from t234 import generator as gen  # noqa: E402
from t234 import matcher as t234match  # noqa: E402


def _view(n_days, flags_map, band=0):
    flags = np.zeros(n_days, dtype=np.int8)
    for i, v in flags_map.items():
        flags[i] = v
    return {"flags": flags, "band": np.full(n_days, band, dtype=np.int8)}


def _jan_index(day):
    cal = t234cal.calendar_from_months(1)
    return cal.index_of_date(date(2017, 1, day))


# ---------------------------------------------------------- 距离窗与选近


def test_window_distance_five_in_six_out_and_one_out():
    """同档候选只有距离 1、5、6 时：距离 1 出窗、5 入窗、6 出窗 → 选 5。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1}, band=0)
    view["band"][i] = 1
    view["band"][i - 1] = 1  # 同档但距离 1（出窗）
    view["band"][i - 5] = 1  # 同档距离 5（入窗）
    view["band"][i - 6] = 1  # 同档距离 6（出窗）
    res = t234match.match_a1(view, cal)
    assert len(res.pairs) == 1
    assert res.pairs[0]["c_idx"] == i - 5
    assert res.pairs[0]["distance"] == 5


def test_nearest_distance_two_when_available():
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1})
    res = t234match.match_a1(view, cal)
    assert res.pairs[0]["c_idx"] == i - 2  # 最近：距离 2
    assert res.pairs[0]["distance"] == 2


def test_equidistant_take_earlier():
    """±2 等距 → 取较早（i−2）。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1})
    res = t234match.match_a1(view, cal)
    assert res.pairs[0]["c_idx"] == i - 2


# ---------------------------------------------------------- 风险集与占用（A-1）


def test_risk_set_excludes_trigger_days_a1():
    """候选在 h*=13:00 自身有触发 → 不在风险集，落到距离 3 的合法日。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1, i - 2: 1, i + 2: 1})
    res = t234match.match_a1(view, cal)
    c_i = next(p["c_idx"] for p in res.pairs if p["t_idx"] == i)
    assert c_i == i - 3  # i±2 都是触发日，不能作对照
    # 触发日按升序处理：i−2 先配（用 i−4）
    assert any(p["t_idx"] == i - 2 and p["c_idx"] == i - 4 for p in res.pairs)


def test_occupied_nearest_skipped_take_next():
    """最近合法日 i−3 已被 i−5 用作对照 → 跳过，取下一近的 i+3。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i - 7: 1, i - 5: 1, i - 2: 1, i: 1, i + 2: 1})
    res = t234match.match_a1(view, cal)
    # i−7（日历首端，无左侧候选）配走 i−4；i−5 的最近候选 i−7 是触发日 →
    # i−3（占用）；i−2 的 i−4 已被占用 → i+1；i 的候选 i±2 都是触发日、
    # i−3 与 i+1 已占用 → i+3
    assert any(p["t_idx"] == i - 5 and p["c_idx"] == i - 3 for p in res.pairs)
    c_i = next(p["c_idx"] for p in res.pairs if p["t_idx"] == i)
    assert c_i == i + 3
    assert not any(p["t_idx"] == i and p["c_idx"] == i - 3 for p in res.pairs)


def test_one_date_one_role_a1_no_reuse():
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i - 2: 1, i: 1, i + 2: 1})
    res = t234match.match_a1(view, cal)
    trig = [p["t_idx"] for p in res.pairs]
    controls = [p["c_idx"] for p in res.pairs]
    assert len(controls) == len(set(controls))  # 对照不复用
    assert not set(trig) & set(controls)  # 一个日期一个角色
    c_i = next(p["c_idx"] for p in res.pairs if p["t_idx"] == i)
    assert c_i not in trig
    assert c_i not in [p["c_idx"] for p in res.pairs if p["t_idx"] != i]  # 不作他人对照


def test_no_eligible_control_recorded():
    """全部近邻都是触发日（风险集外）→ 排除流水记 no_eligible_control。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1, i - 2: 1, i + 2: 1, i - 3: 1, i + 3: 1,
                              i - 4: 1, i + 4: 1, i - 5: 1, i + 5: 1})
    res = t234match.match_a1(view, cal)
    reasons = {e["reason"] for e in res.exclusions}
    assert "no_eligible_control" in reasons
    assert len(res.pairs) == 8  # 九个触发日里只有 i 没有合法对照（按升序贪心后）


# ---------------------------------------------------------- 错档更近取合法日


def test_wrong_band_nearer_legal_farther_choose_legal():
    """错档日距 2 更近、合法日距 3 稍远 → 必须选合法日（第五份裁决第 13 项）。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1, i + 2: 1}, band=1)
    view["band"][i - 2] = 0  # 错档日距 2（更近）
    view["band"][i - 3] = 1  # 合法同档日距 3（稍远）
    res = t234match.match_a1(view, cal)
    # i+2 是触发日（先配走 i+4）；i 的候选 i−2 错档、i+2 触发 → 选 i−3
    assert any(p["t_idx"] == i + 2 and p["c_idx"] == i + 4 for p in res.pairs)
    c_i = next(p["c_idx"] for p in res.pairs if p["t_idx"] == i)
    assert c_i == i - 3
    assert res.cross_band_pairs == 0


def test_cross_band_pairs_flagged_when_enforcement_off():
    """关掉同档过滤（仅测试用）应产出跨档对——检查器据此判 INVALID。"""
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1}, band=1)
    view["band"][i - 2] = 0
    view["band"][i - 3] = 1
    res = t234match.match_a1(view, cal, enforce_band=False)
    assert res.pairs[0]["c_idx"] == i - 2  # 等距取早：i−2 先于 i+2
    assert res.cross_band_pairs == 1  # 跨档对数 > 0 即 INVALID


def test_band_mismatch_candidate_skipped():
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1, i + 2: 1}, band=1)
    view["band"][i - 2] = 0  # 距离 2 的异档候选
    res = t234match.match_a1(view, cal)
    c_i = next(p["c_idx"] for p in res.pairs if p["t_idx"] == i)
    assert c_i == i - 3  # 同档距离 3


# ---------------------------------------------------------- 跨月并集剔除


def _jan_feb_cal(design="A1"):
    return t234cal.calendar_from_months(2, design=design)


def test_cross_month_union_inclusion_exclusion_and_no_refill():
    cal = _jan_feb_cal()
    last_jan = max(d for d in cal.dates if d.month == 1)
    j = cal.index_of_date(last_jan)
    view = _view(cal.n_days, {j - 2: 1, j: 1})
    res = t234match.match_a1(view, cal)
    # (j−2, j−4) 全在 1 月、窗完整 → 留存
    assert any(p["t_idx"] == j - 2 and p["c_idx"] == j - 4 for p in res.retained)
    # j 的最近合法对照是 j+2（2 月）→ 两端异月且触发窗跨月 → 交集剔除
    p_j = next(p for p in res.pairs if p["t_idx"] == j)
    assert p_j["c_idx"] == j + 2
    cm = res.cross_month
    assert cm["both_diff_month"] == 1 and cm["any_window_cross"] == 1
    assert cm["intersection"] == 1 and cm["union"] == 1
    assert cm["union"] == cm["both_diff_month"] + cm["any_window_cross"] - cm["intersection"]
    # 剔除后不补配：j 没有留存对，也未再找别的对照
    assert not any(p["t_idx"] == j for p in res.retained)
    assert len(res.retained) == 1
    assert any(e["t_idx"] == j and e["reason"] == "cross_month_removed" for e in res.exclusions)


def test_window_cross_only_intersection_zero():
    """两端同月但触发窗跨月：只窗跨月类计数 1，交集 0，并集 1。"""
    cal = _jan_feb_cal()
    last_jan = max(d for d in cal.dates if d.month == 1)
    j = cal.index_of_date(last_jan)
    view = _view(cal.n_days, {j: 1})
    res = t234match.match_a1(view, cal)
    assert res.cross_month["both_diff_month"] == 0
    assert res.cross_month["any_window_cross"] == 1
    assert res.cross_month["intersection"] == 0
    assert res.cross_month["union"] == 1
    assert res.cross_month["union"] == (
        res.cross_month["both_diff_month"] + res.cross_month["any_window_cross"]
        - res.cross_month["intersection"]
    )
    assert len(res.retained) == 0


def test_three_attribution_sensitivities_reported():
    """全表口径（评审 F4）：留存对与被剔除对都进三种归属记账。"""
    cal = _jan_feb_cal()
    last_jan = max(d for d in cal.dates if d.month == 1)
    j = cal.index_of_date(last_jan)
    view = _view(cal.n_days, {j - 2: 1, j: 1})
    res = t234match.match_a1(view, cal)
    assert len(res.pairs) == 2  # 一对留存（全在 1 月）+ 一对被剔除（跨月）
    sens = res.attribution_sensitivity
    assert set(sens.keys()) == {"trigger_month", "control_month", "later_window_month"}
    # 归触发月：留存对 (j−2→1 月) + 被剔除对 (j→1 月) = 全表 2 个
    assert sens["trigger_month"] == {(last_jan.year, 1): 2}
    # 归对照月：留存对 1 月 + 被剔除对 2 月
    assert sens["control_month"] == {(last_jan.year, 1): 1, (last_jan.year, 2): 1}
    # 归较晚窗结束的月：留存对两窗都在 1 月；被剔除对窗末在 2 月
    assert sens["later_window_month"] == {(last_jan.year, 1): 1, (last_jan.year, 2): 1}
    # 留存对的三个归属恒等（两端同月、窗不跨月）——全表计数的内部一致性
    retained_trig = sum(v for k, v in sens["trigger_month"].items() if k == (last_jan.year, 1))
    assert retained_trig == 2
    assert sum(sens["trigger_month"].values()) == len(res.pairs)
    assert sum(sens["control_month"].values()) == len(res.pairs)
    assert sum(sens["later_window_month"].values()) == len(res.pairs)


# ---------------------------------------------------------- 真值隔离（盲配一次）


def test_matcher_rejects_views_smuggling_truth():
    """绑定三轮（真值泄漏）：匹配器入口接到夹带额外字段的视图必须停止
    ——A-1 只收 {flags, band}、A-2 只收 {flags}；多一个字段（如 wins、
    truth_latents）即 ValueError（经 run_rep 上抛为封存类停止）。原用例
    传 truth_latents 期待成功返回，正是裁决点名的缺陷形态。"""
    import pytest

    cal = _jan_feb_cal()
    i = cal.index_of_date(date(2017, 1, 11))
    view = _view(cal.n_days, {i: 1})
    poison_a = dict(view)
    poison_a["wins"] = np.ones(cal.n_days, dtype=np.int8)
    poison_a["truth_latents"] = np.linspace(-9, 9, cal.n_days)
    poison_b = dict(view)
    poison_b["wins"] = np.zeros(cal.n_days, dtype=np.int8)
    poison_b["truth_latents"] = -poison_a["truth_latents"]
    with pytest.raises(ValueError, match="真值泄漏|夹带|额外"):
        t234match.match_a1(poison_a, cal)
    with pytest.raises(ValueError, match="真值泄漏|夹带|额外"):
        t234match.match_a1(poison_b, cal)
    # A-2 同理：flags 之外多带任何字段即停
    f13 = np.zeros(cal.n_days, dtype=np.int8)
    f13[i] = 1
    with pytest.raises(ValueError, match="真值泄漏|夹带|额外"):
        t234match.match_a2(
            {"flags": {13: f13, 17: f13},
             "band": np.zeros(cal.n_days, dtype=np.int8)}, cal)
    # 盲配确定性仍由合法 flags/band 重放覆盖（固定几何 SHA 复现用例）


# ---------------------------------------------------------- A-1/A-2 占用差异


def test_a2_risk_set_as_of_first_touch_hour():
    """h*=13:00 的触发：候选只在 17:00 触发（> h*）→ 仍在风险集；
    候选在 13:00 触发（≤ h*）→ 出风险集。"""
    cal = _jan_feb_cal("A2")
    i = cal.index_of_date(date(2017, 1, 11))
    f13 = np.zeros(cal.n_days, dtype=np.int8)
    f17 = np.zeros(cal.n_days, dtype=np.int8)
    f13[i] = 1
    f17[i - 2] = 1  # 距 2 候选只在 17:00 触发 → 仍合格
    f13[i - 3] = 1  # 距 3 候选 13:00 已触发 → 出风险集
    res = t234match.match_a2({"flags": {13: f13, 17: f17}}, cal)
    pair = next(p for p in res.pairs if p["t_idx"] == i and p["hour"] == 13)
    assert pair["c_idx"] == i - 2  # 17:00 的触发不反推 13:00 的资格


def test_a2_same_date_two_roles_different_hours():
    """同一日期可在 17:00 作触发、13:00 作对照；同一（日期,小时）至多一个角色。"""
    cal = _jan_feb_cal("A2")
    i = cal.index_of_date(date(2017, 1, 11))
    f13 = np.zeros(cal.n_days, dtype=np.int8)
    f17 = np.zeros(cal.n_days, dtype=np.int8)
    f13[i] = 1
    f17[i - 2] = 1
    res = t234match.match_a2({"flags": {13: f13, 17: f17}}, cal)
    # (i−2,17) 先配（对照 i−4）；随后 (i,13) 的最近合法对照是 i−2（13:00 未触发）
    assert any(p["t_idx"] == i - 2 and p["hour"] == 17 and p["c_idx"] == i - 4
               for p in res.pairs)
    assert any(p["t_idx"] == i and p["hour"] == 13 and p["c_idx"] == i - 2
               for p in res.pairs)
    seen = {}
    for p in res.pairs:
        for s in ((p["t_idx"], p["hour"]), (p["c_idx"], p["hour"])):
            assert s not in seen, f"同一（日期,小时）复用：{s}"
            seen[s] = True


def test_a2_same_hour_slot_not_reused():
    """（日期,小时）槽被占用后不得再用作该小时的对端。"""
    cal = _jan_feb_cal("A2")
    i = cal.index_of_date(date(2017, 1, 11))
    f17 = np.zeros(cal.n_days, dtype=np.int8)
    f17[i - 7] = 1  # 先配走 (i−4,17)
    f17[i - 5] = 1
    f17[i - 2] = 1  # i−2 配走 (i−3,17)——占用该槽
    f17[i] = 1
    f17[i + 2] = 1  # i 的候选 i±2 都是触发日、i−3 的槽已占用 → i+3
    res = t234match.match_a2({"flags": {13: np.zeros(cal.n_days, dtype=np.int8), 17: f17}}, cal)
    assert any(p["t_idx"] == i - 5 and p["c_idx"] == i - 3 for p in res.pairs)
    c_i = next(p["c_idx"] for p in res.pairs if p["t_idx"] == i)
    assert c_i == i + 3
    assert not any(p["c_idx"] == i - 3 and p["t_idx"] != i - 5 for p in res.pairs)


def test_a2_daily_diff_equal_weight_across_hours():
    """日级差 = 该日全部配对差的等权平均（两端相减后先按触发日等权）。"""
    cal = _jan_feb_cal("A2")
    i = cal.index_of_date(date(2017, 1, 11))
    f13 = np.zeros(cal.n_days, dtype=np.int8)
    f17 = np.zeros(cal.n_days, dtype=np.int8)
    f13[i] = 1
    f17[i] = 1  # 同日两个小时各配一对
    res = t234match.match_a2({"flags": {13: f13, 17: f17}}, cal)
    day_pairs = [p for p in res.pairs if p["t_idx"] == i]
    assert len(day_pairs) == 2
    wins = np.zeros((cal.n_days, 2), dtype=np.int8)
    wins[i, 0], wins[i, 1] = 1, 0
    wins[i - 2, 0], wins[i - 2, 1] = 0, 0  # 两个对都用 i−2（不同小时槽）
    col = {13: 0, 17: 1}
    diffs = t234match.a2_daily_diff(res.pairs, wins, cal.n_days)
    expect = float(np.mean([
        wins[p["t_idx"], col[p["hour"]]] - wins[p["c_idx"], col[p["hour"]]]
        for p in day_pairs
    ]))
    assert abs(diffs[i] - expect) < 1e-12
    assert diffs[i] == 0.5  # X(13:00) = 1 − 0 = 1、X(17:00) = 0 − 0 = 0 → 等权均值 .5


# ---------------------------------------------------------- 固定 339 对几何


def test_occupancy_assertion_helpers_detect_violations():
    from pytest import raises
    a1_pairs = [{'t_idx': 5, 'c_idx': 3, 'hour': 13},
                {'t_idx': 7, 'c_idx': 3, 'hour': 13}]  # 对照日 3 复用
    with raises(ValueError):
        t234match.assert_occupancy_a1(a1_pairs)
    a1_ok = [{'t_idx': 5, 'c_idx': 3, 'hour': 13},
             {'t_idx': 7, 'c_idx': 9, 'hour': 13}]
    t234match.assert_occupancy_a1(a1_ok)  # 合法不抛
    a2_ok = [{'t_idx': 5, 'c_idx': 3, 'hour': 13},
             {'t_idx': 3, 'c_idx': 8, 'hour': 17}]  # 同日不同小时合法（保留规则）
    t234match.assert_occupancy_a2(a2_ok)
    a2_bad = [{'t_idx': 5, 'c_idx': 3, 'hour': 13},
              {'t_idx': 3, 'c_idx': 8, 'hour': 13}]  # (3,13) 槽复用
    with raises(ValueError):
        t234match.assert_occupancy_a2(a2_bad)


def test_fixed_geometry_matcher_produces_339_pairs():
    cal = t234cal.fixed_geometry_calendar()
    state = gen.fixed_geometry_state(cal, gen.rng("P28", 1, -1, "atr"))
    res = t234match.match_a1(gen.matcher_view(state), cal)
    assert len(res.pairs) == 339
    assert len(res.retained) == 339  # 全部同月完整窗
    assert res.cross_month["union"] == 0
    assert res.cross_band_pairs == 0
    assert all(p["distance"] == 2 for p in res.pairs)  # 早两日合法对照
    for p in res.pairs:
        assert cal.month_key(p["t_idx"]) == cal.month_key(p["c_idx"])  # 对照同月
    sha1 = t234match.pair_table_sha(res.pairs)
    res2 = t234match.match_a1(gen.matcher_view(state), cal)
    assert sha1 == t234match.pair_table_sha(res2.pairs)  # SHA 复现


def test_pair_table_sha_stable_under_row_order():
    cal = t234cal.fixed_geometry_calendar()
    state = gen.fixed_geometry_state(cal, gen.rng("P28", 1, -1, "atr"))
    res = t234match.match_a1(gen.matcher_view(state), cal)
    assert t234match.pair_table_sha(list(reversed(res.pairs))) == t234match.pair_table_sha(res.pairs)


# ------------------------------------------------- 占用断言接线（F10，评审②八轮）


def test_match_a1_wires_occupancy_final_check_on_full_pairs(monkeypatch):
    """F10：公共入口 match_a1 必须以**整张 res.pairs**（同一对象）调
    assert_occupancy_a1 恰一次——接线被删则 spy 不被调、本用例红。"""
    calls = []
    real = t234match.assert_occupancy_a1

    def spy(pairs):
        calls.append(pairs)
        return real(pairs)  # 真断言照跑：合法正例仍绿

    monkeypatch.setattr(t234match, "assert_occupancy_a1", spy)
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    res = t234match.match_a1(_view(cal.n_days, {i: 1}), cal)
    assert len(res.pairs) >= 1
    assert len(calls) == 1
    assert calls[0] is res.pairs  # 终检入参 = 全表（非子集、非副本）


def test_match_a2_wires_occupancy_final_check_on_full_pairs(monkeypatch):
    """F10：公共入口 match_a2 必须以整张 res.pairs 调 assert_occupancy_a2
    恰一次；同日不同小时分任角色的合法正例保持绿。"""
    calls = []
    real = t234match.assert_occupancy_a2

    def spy(pairs):
        calls.append(pairs)
        return real(pairs)

    monkeypatch.setattr(t234match, "assert_occupancy_a2", spy)
    cal = _jan_feb_cal("A2")
    i = cal.index_of_date(date(2017, 1, 11))
    f13 = np.zeros(cal.n_days, dtype=np.int8)
    f17 = np.zeros(cal.n_days, dtype=np.int8)
    f13[i] = 1
    f17[i - 2] = 1  # 两个（日期,小时）各配一对；同日不同小时合法
    res = t234match.match_a2({"flags": {13: f13, 17: f17}}, cal)
    assert len(res.pairs) >= 2
    assert len(calls) == 1
    assert calls[0] is res.pairs


def test_match_a1_propagates_occupancy_violation_as_valueerror(monkeypatch):
    """F10（注入双重占用）：接线在 → ValueError 传出 match_a1；接线被删
    则注入不发生、无异常 → 本用例红（评审②八轮变异 (c) 的判别用例）。"""
    import pytest

    real = t234match.assert_occupancy_a1

    def inject_duplicate(pairs):
        pairs.append(dict(pairs[0]))  # 双重占用：重复对
        return real(pairs)

    monkeypatch.setattr(t234match, "assert_occupancy_a1", inject_duplicate)
    cal = t234cal.calendar_from_months(1)
    i = cal.index_of_date(date(2017, 1, 11))
    with pytest.raises(ValueError, match="占用"):
        t234match.match_a1(_view(cal.n_days, {i: 1}), cal)


def test_match_a2_propagates_occupancy_violation_as_valueerror(monkeypatch):
    """F10（注入同槽复用）：接线在 → ValueError（槽复用）传出 match_a2。"""
    import pytest

    real = t234match.assert_occupancy_a2

    def inject_duplicate(pairs):
        pairs.append(dict(pairs[0]))  # 同一（日期,小时）槽复用
        return real(pairs)

    monkeypatch.setattr(t234match, "assert_occupancy_a2", inject_duplicate)
    cal = _jan_feb_cal("A2")
    i = cal.index_of_date(date(2017, 1, 11))
    f13 = np.zeros(cal.n_days, dtype=np.int8)
    f13[i] = 1
    with pytest.raises(ValueError, match="槽复用"):
        t234match.match_a2(
            {"flags": {13: f13, 17: np.zeros(cal.n_days, dtype=np.int8)}},
            cal)


def test_occupancy_a1_rejects_same_date_within_pair():
    """绑定三轮（占用逐行）：A-1 助手须拒绝单对内 t_idx == c_idx——原实现
    两端先查集合后加入，同日期的自配对漏网。"""
    import pytest

    with pytest.raises(ValueError, match="占用|同.*日期|角色"):
        t234match.assert_occupancy_a1([{"t_idx": 5, "c_idx": 5, "hour": 13}])
    # A-2 槽层天然覆盖（同槽两端同键），保持原语义
    t234match.assert_occupancy_a1([{"t_idx": 5, "c_idx": 7, "hour": 13}])
