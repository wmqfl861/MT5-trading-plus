"""D127 生产端第二批②：`d61` 白名单——`_validate_d61` 收紧（codex 2026-12-02 裁决第三节 1）。

v2a 分支先核 `d61.version == "v2a-k1"`（只存 `lower_gross` 也须核版本）；`frozen`
非 `null` 时必须是键集**恰等于** `{"center","mean_w","guard","radius"}` 的 JSON 对象，
四项都是有限 binary64（整数须能无损转换）；读端把 `a = min(bounds[o][0])` 与四键按
**精确二进制值**转为有理数，复得

    L = down64(max(a, center - abs(center - mean_w) - radius))
    G = down64(max(a, mean_w - radius))

`frozen.guard` 须与 `G` 的 8 字节相同；`lower_gross` 在场时须与 `L` 的 8 字节相同。
三种合法写法：直存（只有 lower_gross）/ 仅四键 / 双写；两者皆 null 拒。

全部用例经 `build_model_v2`（构造即全量校验，即 `validate_model_v2` 的直存入口）。
数值取自隔离核 `estimate_v2a` 对合成计划行的真实输出；裁决里的手例（400 个计划日各一
行、毛收益均为 9/16 R、默认支持下端 -2 上端 4：核下界 `0x1.2e724f684da45p-7`，用导出
半径复得 `0x1.2e724f684da40p-7`）在本文件里由核复现，并由标准库独立复算。
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from fractions import Fraction

import pytest

from mt5quant.prob import model_v2 as mv
from mt5quant.prob.d61_v2a import PlanRow, estimate_v2a
from mt5quant.prob.model_v2 import (
    ModelSchemaError, build_model_v2, cost_pair, d40_row, d61_bound, load_model_v2, per_cell_entry,
    validate_model_v2)

SOURCE = "synthetic:d61-whitelist"
HEX = "ab" * 32
DEFAULT_LIKE = {"win": [-2.0, 4.0], "loss": [-2.0, 4.0], "time": [-2.0, 1.0]}
TEST_BOUNDS = {"win": [-1.5, 3.0], "loss": [-1.5, 3.0], "time": [-1.5, 0.5]}
WIDE_BOUNDS = {"win": [-1.5, 1000.0], "loss": [-1.5, 1000.0], "time": [-1.5, 1000.0]}
CODEX_LOWER = float.fromhex("0x1.2e724f684da45p-7")
CODEX_RECOMPUTED = float.fromhex("0x1.2e724f684da40p-7")

_PROB_TABLE = {
    "schema_version": 1, "group_by": ["trend_sma200", "atr_pct_2000"],
    "prior_strength": 100, "min_cell": 10,
    "base_rates": {"A3": {"n": 5120, "p_win": 0.40, "p_loss": 0.54, "p_time": 0.06,
                          "r_win": 1.90, "r_loss": -1.02, "r_time": 0.08,
                          "se_win": 0.0068, "se_loss": 0.0070}},
    "parents": [{"situation": "S1", "action": "A3", "n": 500, "se_win": 0.0220,
                 "se_loss": 0.0223, "p_win": 0.41, "p_loss": 0.52, "p_time": 0.07,
                 "r_win": 1.95, "r_loss": -1.05, "r_time": 0.10}],
    "cells": [{"situation": "S1", "action": "A3",
               "features": {"trend_sma200": "above", "atr_pct_2000": "high"},
               "n": 412, "se_win": 0.03, "se_loss": 0.03, "p_win": 0.41,
               "p_loss": 0.52, "p_time": 0.07, "r_win": 1.95, "r_loss": -1.05,
               "r_time": 0.10}],
}


# ----------------------------------------------------------------- 合成输入


def _mixed_rows(n: int) -> list:
    """n 个计划日各一行，结局按 win/loss/time 轮转（毛收益 1.0 / -1.0 / 0.1）。"""
    return [PlanRow(d, "S1", "A2", "f0", ("win", "loss", "time")[d % 3],
                    (1.0, -1.0, 0.1)[d % 3]) for d in range(n)]


def _kernel(rows, bounds):
    return estimate_v2a(rows, query=("S1", "A2", "f0"), support=bounds)


def _down64(exact: Fraction) -> float:
    """标准库独立实现：不大于精确值的最大 binary64。"""
    result = float(exact)
    if Fraction(result) > exact:
        result = math.nextafter(result, -math.inf)
    return result


def _recomputed(res, bounds) -> tuple:
    a = min(Fraction(v[0]) for v in bounds.values())
    c, m, h = Fraction(res.center), Fraction(res.mean_w), Fraction(res.radius)
    return (_down64(max(a, c - abs(c - m) - h)), _down64(max(a, m - h)))


def _bits(x) -> bytes:
    return struct.pack(">d", x)


def _support(bounds) -> dict:
    return {"bounds": {k: list(v) for k, v in bounds.items()},
            "overshoot_policy": "kept", "source_sha256": HEX}


def _d40(res) -> dict:
    none = res.selected_layer == "none"
    return d40_row(
        version="v2a-k1", selected_layer=res.selected_layer,
        planned_days=res.target_days, visible_days=res.cell.visible_days,
        p_win=None if none else res.p[0], p_loss=None if none else res.p[1],
        p_time=None if none else res.p[2], se_win=None if none else 0.03,
        se_loss=None if none else 0.03,
        # 零权重结局的核均值为 None；d40 的 v2a 行只核齐全与值域（不与核交叉核对），
        # 本文件不测 d40，这里以 0.0 占位使行齐全。
        r_win=None if none else res.r[0] if res.r[0] is not None else 0.0,
        r_loss=None if none else res.r[1] if res.r[1] is not None else 0.0,
        r_time=None if none else res.r[2] if res.r[2] is not None else 0.0,
        cost_source=SOURCE)


def _d61(res, **over) -> dict:
    kw = dict(version="v2a-k1", selected_layer=res.selected_layer,
              planned_days=res.target_days, visible_days=res.cell.visible_days,
              lower_gross=res.lower, frozen=None, cost_source=SOURCE)
    kw.update(over)
    return d61_bound(**kw)


def _frozen(res, **over) -> dict:
    kw = {"center": res.center, "mean_w": res.mean_w, "guard": res.guard,
          "radius": res.radius}
    kw.update(over)
    return kw


def _model(res, d61, *, bounds=TEST_BOUNDS) -> dict:
    support = _support(bounds)
    estimator = {"name": "v2a", "lb_z": 1.0, "unit": "day", "support": support,
                 "per_cell": [per_cell_entry(
                     situation="S1", action="A3",
                     features={"trend_sma200": "above", "atr_pct_2000": "high"},
                     d40=_d40(res), d61=d61)]}
    return build_model_v2(
        card="P2SYNTH-v1",
        strategy_ref=("mt5quant.strategies.library.prob.level_decision_v2:"
                      "LevelDecisionV2"),
        strategy_sha=HEX, symbols=["SYNTH"], timeframe="H1",
        fit_window={"start": "2026-01-01T00:00:00Z", "end": "2026-06-01T00:00:00Z"},
        purge_bars=26, data_sha256={"SYNTH": HEX}, cost_model_version="synthetic-cost-1",
        bracket={"sl_atr": 1.0, "tp_atr": 2.0, "horizon_bars": 24},
        catalog={"version": "actions-v1", "tie_order": ["A1", "A2", "A3"],
                 "trade_key_rules": "tk-v1", "allowed": ["S1:A3"]},
        features={"names": ["trend_sma200", "atr_pct_2000"], "warmup_bars": 2000,
                  "unavailable": "A0"},
        estimator=estimator,
        cost={"unit": "R", "weighting": "day",
              "per_pair": {"S1|A3": cost_pair(
                  c=0.4 / 8, n=200, source=SOURCE, numerator=0.4, denominator=8)}},
        support=support, prob_table=_PROB_TABLE)


# ------------------------------------------------- 核输出与独立复算（前置事实）


def _codex_case():
    """裁决手例：默认支持下 400 个计划日各一行、毛收益均为 9/16 R。"""
    rows = [PlanRow(d, "S1", "A2", "f0", "win", 9 / 16) for d in range(400)]
    return _kernel(rows, DEFAULT_LIKE)


def test_codex_hand_example_reproduced_by_kernel_and_stdlib():
    res = _codex_case()
    assert res.selected_layer == "cell" and res.target_days == 400
    assert res.mean_w == 0.5625 and res.center == 0.5625
    assert res.lower == CODEX_LOWER and res.guard == CODEX_LOWER
    lower, guard = _recomputed(res, DEFAULT_LIKE)
    assert lower == CODEX_RECOMPUTED and guard == CODEX_RECOMPUTED
    assert _bits(res.lower) != _bits(lower), "5 ulp 之差：这一格只能直存"


def test_kernel_and_recomputation_agree_bitwise_for_mixed_case():
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    lower, guard = _recomputed(res, TEST_BOUNDS)
    assert _bits(res.lower) == _bits(lower) and _bits(res.guard) == _bits(guard)


# ----------------------------------------------------------- 白名单常量


def test_whitelist_constants_are_exposed():
    assert getattr(mv, "D61_VERSIONS", ()) == ("v2a-k1",)
    assert getattr(mv, "D61_FROZEN_KEYS", ()) == ("center", "mean_w", "guard", "radius")


# ------------------------------------------------- 三种合法写法（正例）


@pytest.mark.parametrize("rows,bounds", [
    ([PlanRow(d, "S1", "A2", "f0", "win", 9 / 16) for d in range(400)], DEFAULT_LIKE),
    (_mixed_rows(400), TEST_BOUNDS),
    (_mixed_rows(30), WIDE_BOUNDS),           # 两条路径都截在 a
    ([PlanRow(d, "S1", "A2", "f0", None, None) for d in range(50)], TEST_BOUNDS),  # 无中心
])
def test_direct_store_of_kernel_lower_is_accepted(rows, bounds):
    res = _kernel(list(rows), bounds)
    model = _model(res, _d61(res), bounds=bounds)
    validate_model_v2(json.loads(json.dumps(model)))      # JSON 往返后仍合格


def test_no_center_takes_frozen_null_and_lower_equal_a():
    res = _kernel([PlanRow(d, "S1", "A2", "f0", None, None) for d in range(50)],
                  TEST_BOUNDS)
    assert res.center is None and res.lower == -1.5 and res.guard == -1.5
    validate_model_v2(_model(res, _d61(res)))
    with pytest.raises(ModelSchemaError):      # center 为 null 的四键不是白名单
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=_frozen(res))))


@pytest.mark.parametrize("rows,bounds", [
    (_mixed_rows(400), TEST_BOUNDS),
    (_mixed_rows(30), WIDE_BOUNDS),
])
def test_frozen_only_is_accepted_when_reader_recomputation_matches(rows, bounds):
    res = _kernel(rows, bounds)
    validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=_frozen(res)),
                             bounds=bounds))


@pytest.mark.parametrize("rows,bounds", [
    (_mixed_rows(400), TEST_BOUNDS),
    (_mixed_rows(30), WIDE_BOUNDS),
])
def test_both_forms_are_accepted_when_each_matches(rows, bounds):
    res = _kernel(rows, bounds)
    model = _model(res, _d61(res, frozen=_frozen(res)), bounds=bounds)
    validate_model_v2(json.loads(json.dumps(model)))


def test_hand_example_with_dyadic_values_both_forms():
    """a=-1.5：G = max(-1.5, 0.25-1) = -0.75，L = max(-1.5, 0-0.25-1) = -1.25（二进有理数，无舍入）。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen = {"center": 0, "mean_w": 0.25, "guard": -0.75, "radius": 1}   # 无损整数
    validate_model_v2(_model(res, _d61(res, lower_gross=-1.25, frozen=frozen)))
    validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=frozen)))
    for bad_lower in (-1.2500000000000002, -1.2499999999999998, 0.51, -0.75):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=bad_lower, frozen=frozen)))
    for bad_guard in (math.nextafter(-0.75, math.inf), math.nextafter(-0.75, -math.inf),
                      -1.25, 0.51):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                               frozen={**frozen, "guard": bad_guard})))


def test_codex_hand_example_must_take_direct_store():
    res = _codex_case()
    validate_model_v2(_model(res, _d61(res), bounds=DEFAULT_LIKE))
    with pytest.raises(ModelSchemaError):      # 核 guard 与复得 G 差 5 ulp
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=_frozen(res)),
                                 bounds=DEFAULT_LIKE))
    with pytest.raises(ModelSchemaError):      # 核 lower 与复得 L 差 5 ulp
        validate_model_v2(_model(res, _d61(res, frozen=_frozen(res)),
                                 bounds=DEFAULT_LIKE))


# --------------------------------------------------------------- 版本


@pytest.mark.parametrize("version", ["v2a-1", "v2a-k2", "v2a-k1 ", " v2a-k1",
                                     "V2A-K1", "v2a", "v2a-k1\n", "wald-v1"])
def test_version_must_be_exactly_v2a_k1_even_with_lower_only(version):
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, version=version)))
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, version=version,
                                           frozen=_frozen(res))))


# --------------------------------------------------------- 四键的结构


def test_frozen_key_set_must_be_exact():
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    good = _frozen(res)
    validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=good)))
    for key in mv.__dict__.get("D61_FROZEN_KEYS", ("center", "mean_w", "guard", "radius")):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                               frozen={k: v for k, v in good.items() if k != key})))
    with pytest.raises(ModelSchemaError):      # created_utc 只进旁置 manifest
        validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                           frozen={**good, "created_utc": "2026-12-02T00:00:00Z"})))
    with pytest.raises(ModelSchemaError):      # 旧的两键写法
        validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                           frozen={"center": good["center"], "guard": good["guard"]})))
    for not_object in ({}, [], "center", 0.5, True):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=not_object)))


@pytest.mark.parametrize("key", ["center", "mean_w", "guard", "radius"])
@pytest.mark.parametrize("bad", [True, "0.5", None, [0.5], {"v": 0.5}, 2 ** 53 + 1,
                                 -(2 ** 53) - 1, float("nan"), float("inf"),
                                 float("-inf")])
def test_frozen_values_must_be_finite_binary64(key, bad):
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                           frozen=_frozen(res, **{key: bad}))))


@pytest.mark.parametrize("radius", [1, 2, 2 ** 53, 2 ** 53 + 2])
def test_lossless_json_integers_are_accepted_as_binary64(radius):
    """无损整数按该数接收；其余三键须与它自洽（a=-1.5、center=0、mean_w=0.25，精确算）。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    a, m = Fraction(-1.5), Fraction(0.25)
    guard = _down64(max(a, m - Fraction(radius)))
    lower = _down64(max(a, -m - Fraction(radius)))
    frozen = {"center": 0, "mean_w": 0.25, "guard": guard, "radius": radius}
    validate_model_v2(_model(res, _d61(res, lower_gross=lower, frozen=frozen)))
    assert math.isfinite(radius) and radius > 0


@pytest.mark.parametrize("radius", [0.0, -0.0, -0.5])
def test_radius_must_be_strictly_positive(radius):
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                           frozen=_frozen(res, radius=radius))))


# ------------------------------------------------------------- 位等比较


def test_one_ulp_differences_are_rejected():
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    for bad_guard in (math.nextafter(res.guard, math.inf), math.nextafter(res.guard, -math.inf)):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                               frozen=_frozen(res, guard=bad_guard))))
        with pytest.raises(ModelSchemaError):   # 另一路径合格也不得放过坏 guard
            validate_model_v2(_model(res, _d61(res, frozen=_frozen(res, guard=bad_guard))))
    for bad_lower in (math.nextafter(res.lower, math.inf), math.nextafter(res.lower, -math.inf)):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=bad_lower,
                                               frozen=_frozen(res))))


def test_signed_zero_is_compared_by_bits():
    """支持下端 -0.0：a = 0，计划日少、半径大 → G = L = +0.0；写成 -0.0 即 8 字节不同。"""
    bounds = {"win": [-0.0, 3.0], "loss": [-0.0, 3.0], "time": [-0.0, 0.5]}
    rows = [PlanRow(d, "S1", "A2", "f0", ("win", "loss", "time")[d % 3],
                    (1.0, 0.0, 0.1)[d % 3]) for d in range(30)]   # 毛收益均 ≥ 0
    res = _kernel(rows, bounds)
    assert res.lower == 0.0 and struct.pack(">d", res.lower)[7] == 0   # 核给 +0.0
    validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=_frozen(res)), bounds=bounds))
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                           frozen=_frozen(res, guard=-0.0)), bounds=bounds))
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=-0.0, frozen=_frozen(res)),
                                 bounds=bounds))


# ------------------------------------------------- 直存路径与支持契约


def test_lower_only_must_lie_inside_the_support():
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    for bad in (-1.5000000000000002, -1.6, 3.0000000000000004, 3.5, -0.0 - 2.0):
        with pytest.raises(ModelSchemaError):
            validate_model_v2(_model(res, _d61(res, lower_gross=bad)))


def test_support_comes_from_the_model_not_a_hardcoded_constant():
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    narrower = {"win": [-1.0, 3.0], "loss": [-1.0, 3.0], "time": [-1.0, 0.5]}
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=-1.5), bounds=narrower))
    wider = {"win": [-2.0, 3.0], "loss": [-2.0, 3.0], "time": [-2.0, 0.5]}
    validate_model_v2(_model(res, _d61(res, lower_gross=-1.5), bounds=wider))


@pytest.mark.parametrize("lossy", [-(2 ** 53) - 1, -(2 ** 53) - 3, -(10 ** 40)])
def test_global_lower_endpoint_must_be_exact_binary64(lossy):
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    bounds = {"win": [lossy, 3.0], "loss": [-1.5, 3.0], "time": [-1.5, 0.5]}
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=float(lossy)), bounds=bounds))


def test_both_null_is_rejected():
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=None)))
    with pytest.raises(ModelSchemaError):      # v2a 行不接受全空块
        validate_model_v2(_model(res, d61_bound(cost_source=SOURCE)))


# --------------------------------------------- 评审非阻断 N1 的两条补强


@pytest.mark.parametrize("radius", [0.0, -0.0])
def test_radius_gate_holds_on_its_own_when_guard_is_self_consistent(radius):
    """半径门独立承重：guard 按该半径自洽写出（G = down64(max(a, mean_w − ±0.0)) = mean_w），
    位等后备不会拒——只有显式的 radius > 0 门拒（第二批评审变异 m5）。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen = _frozen(res, radius=radius, guard=res.mean_w)
    assert _bits(res.guard) != _bits(res.mean_w)          # 不是核导出的 guard（半径非零）
    with pytest.raises(ModelSchemaError, match="radius"):
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=frozen)))


def test_reader_recomputes_with_down64_not_round_to_nearest():
    """判别格 mean_w=0.1、radius=1.2：精确值 0.1 − 1.2 就近舍入比向下定向多 1 ulp。
    读者须接受按 down64 写的 guard，并拒就近舍入的那个（第二批评审变异 m6）。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    exact = Fraction(0.1) - Fraction(1.2)
    down = _down64(exact)
    nearest = float(exact)
    assert _bits(down) != _bits(nearest)
    assert Fraction(nearest) > exact > Fraction(down)
    frozen = _frozen(res, mean_w=0.1, radius=1.2, guard=down)
    validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=frozen)))
    with pytest.raises(ModelSchemaError):
        validate_model_v2(_model(res, _d61(res, lower_gross=None,
                                           frozen={**frozen, "guard": nearest})))


# --------------------------------- 复得值的支持上界（D127 批② B-1；codex 2026-12-03 合并裁决 Q2）
#
# 原版直存只核闭区间、四键只核位等：手造的自洽双写（L = G 高于 max(b_o)）与仅四键记录
# （G 越界，或 L、G 同时越界）都被收。修后：凡提供 lower_gross 即核 [a, max(b_o)]；凡提供
# 四键，复得的 L 与 G 均须落在 [a, max(b_o)]——仅四键路径的上界是本次新增收紧。
# 取 a = -1.5、max(b_o) = 3.0（TEST_BOUNDS）。核产不出越界值，这些是普通 JSON 可解码的手造模型。


def _self_consistent(center, mean_w, radius, a=-1.5):
    """按标准库复得 L、G，给出与之一致的四键；a 取所用支持契约的下端（普通例 −1.5，极值例 −1.7e308）。
    返回 (frozen, L)。"""
    a, c, m, h = Fraction(a), Fraction(center), Fraction(mean_w), Fraction(radius)
    lower = _down64(max(a, c - abs(c - m) - h))
    guard = _down64(max(a, m - h))
    return {"center": center, "mean_w": mean_w, "guard": guard, "radius": radius}, lower


@pytest.mark.parametrize("center,mean_w,radius,excess", [
    (3.5, 3.5, 0.25, 0.25),                          # L = G = 3.25
    (3.2500000000000004, 3.2500000000000004, 0.25, math.ulp(3.0)),   # L = G = 3.0000000000000004
])
def test_dual_write_record_above_max_upper_bound_is_rejected(center, mean_w, radius, excess):
    """GLM-5.4／max 定点补审 B-1：自洽双写高于最大上端，原版收、直存同值已拒。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(center, mean_w, radius)
    assert lower == 3.0 + excess and frozen["guard"] == lower   # 四键自洽，且高于最大上端
    with pytest.raises(ModelSchemaError, match="最大上端") as excinfo:
        validate_model_v2(_model(res, _d61(res, lower_gross=lower, frozen=frozen)))
    assert "lower_gross" in str(excinfo.value)
    with pytest.raises(ModelSchemaError, match="最大上端"):      # 删掉 lower_gross：仅四键路径同样不得交付
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=frozen)))
    with pytest.raises(ModelSchemaError, match="最大上端"):      # 对照：同值直存原版即拒
        validate_model_v2(_model(res, _d61(res, lower_gross=lower)))


def test_four_key_only_record_above_max_upper_bound_is_rejected():
    """新增收紧（裁决 Q2 第 2 项）：仅四键路径复得的 G（或 L 与 G）高于最大上端即拒。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(3.0, 3.5, 0.25)             # L = 2.25、G = 3.25：只有 G 越界
    assert lower == 2.25 and frozen["guard"] == 3.25
    with pytest.raises(ModelSchemaError, match="最大上端") as excinfo:
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=frozen)))
    assert "guard" in str(excinfo.value)
    with pytest.raises(ModelSchemaError, match="最大上端"):
        validate_model_v2(_model(res, _d61(res, lower_gross=lower, frozen=frozen)))
    frozen, _ = _self_consistent(3.5, 3.5, 0.25)                 # L = G = 3.25
    with pytest.raises(ModelSchemaError, match="最大上端"):
        validate_model_v2(_model(res, _d61(res, lower_gross=None, frozen=frozen)))


def test_recomputed_values_at_the_max_upper_endpoint_are_accepted():
    """L = G = 3.0 恰等于最大上端：三种形态都收（上端恰等不是越界）。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(3.25, 3.25, 0.25)
    assert lower == 3.0 and frozen["guard"] == 3.0
    for record in (_d61(res, lower_gross=lower, frozen=frozen),
                   _d61(res, lower_gross=None, frozen=frozen),
                   _d61(res, lower_gross=lower)):
        validate_model_v2(json.loads(json.dumps(_model(res, record))))


def test_kernel_exports_stay_inside_the_support_bounds():
    """核的真实合法导出（三种形态）回归：L、G 本就落在支持内，不受上界核对影响。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    assert Fraction(res.lower) <= Fraction(3.0) and Fraction(res.guard) <= Fraction(3.0)
    for record in (_d61(res), _d61(res, lower_gross=None, frozen=_frozen(res)),
                   _d61(res, frozen=_frozen(res))):
        validate_model_v2(_model(res, record))


def test_hand_crafted_dual_write_is_rejected_by_the_normal_loading_entry(tmp_path):
    """从普通模型装载入口（load_model_v2：读文件、核哈希、再校验）整条拒绝。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(3.5, 3.5, 0.25)
    model = json.loads(json.dumps(_model(res, _d61(res))))       # 合法的直存模型
    model["estimator"]["per_cell"][0]["d61"]["lower_gross"] = lower
    model["estimator"]["per_cell"][0]["d61"]["frozen"] = frozen  # 换成越界的自洽双写
    data = json.dumps(model).encode("utf-8")
    path = tmp_path / "model.json"
    path.write_bytes(data)
    with pytest.raises(ModelSchemaError, match="最大上端"):
        load_model_v2(path, expected_sha256=hashlib.sha256(data).hexdigest())


# ---- codex 2026-12-04 合并裁决 Q3 ①②（B-1 独审 N-1、N-2）：超出 binary64 的超出量与消息断言 ----
# N-1：精确差超出 binary64 时，消息里的 float(精确差) 抛 OverflowError（经普通 JSON 文件与
# load_model_v2 可达），不是 ModelSchemaError。N-2：记录位置、超出量、闭区间文案、仅四键不点名
# lower_gross、仅 G 越界点名 frozen.guard，此前只有子串匹配（变异 M6、M8、M9、M10 存活）。
# 取值以手造模型给出，核产不出越界值。

HUGE_BOUNDS = {"win": [-1.7e308, -1.6e308], "loss": [-1.7e308, -1.6e308], "time": [-1.7e308, -1.6e308]}
ZERO_TOP_BOUNDS = {"win": [-1.5, 0.0], "loss": [-1.5, 0.0], "time": [-1.5, 0.0]}
WHERE = "estimator.per_cell[0].d61"
INSIDE = "须落在 [全局支持下端 a, 最大上端] [-1.5, 3.0] 内"
HUGE_TOP, HUGE_BOTTOM = HUGE_BOUNDS["win"][1], HUGE_BOUNDS["win"][0]
HUGE_INSIDE = f"须落在 [全局支持下端 a, 最大上端] [{HUGE_BOTTOM!r}, {HUGE_TOP!r}] 内"


def _upper_bound_message(res, record, bounds=TEST_BOUNDS) -> str:
    """按上界拒时的完整消息。"""
    with pytest.raises(ModelSchemaError, match="最大上端") as excinfo:
        validate_model_v2(_model(res, record, bounds=bounds))
    return str(excinfo.value)


def test_excess_beyond_binary64_is_a_schema_error_naming_the_exact_excess():
    """N-1（独审探针 P10）：最大上端 -1.6e308、复得值约 1e308，精确差超出 binary64。
    L 先越界与仅 G 越界各一例；仅四键、双写、经 load_model_v2 三条路都须是带记录位置的
    ModelSchemaError，超出量打印精确有理数文本。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    top = Fraction(HUGE_TOP)
    inside = HUGE_INSIDE
    cases = {                                                  # (四键, 越界者, 被点名的字段与复得值)
        "L": (_self_consistent(1e308, 1e308, 0.25, a=HUGE_BOTTOM), "毛下界 L", None),
        "G": (_self_consistent(-1e308, 1e308, 0.25, a=HUGE_BOTTOM), "保护下界 G", "frozen.guard"),
    }
    for tag, ((frozen, lower), named, field) in cases.items():
        value = lower if tag == "L" else frozen["guard"]
        exact = Fraction(value) - top
        with pytest.raises(OverflowError):                     # 前提：精确差确实放不进 binary64
            float(exact)
        assert exact > 0 and value > 0.0
        amount = f"{exact.numerator}/{exact.denominator}（精确值，超出 binary64）"
        head = f"{WHERE}：{field + ' 与' if field else ''}按四键复得的{named} ({value!r})"
        expected = f"{head} 高于最大上端 {HUGE_TOP!r}（超出 {amount}）；{inside}"
        four_key = _d61(res, lower_gross=None, frozen=frozen)
        assert _upper_bound_message(res, four_key, bounds=HUGE_BOUNDS) == expected
        if tag == "L":                                         # 双写随附的 lower_gross 同值，一并点名
            assert _upper_bound_message(res, _d61(res, lower_gross=lower, frozen=frozen),
                                        bounds=HUGE_BOUNDS) == (
                f"{WHERE}：lower_gross 与按四键复得的毛下界 L ({value!r}) 高于最大上端 {HUGE_TOP!r}"
                f"（超出 {amount}）；{inside}")


def test_excess_beyond_binary64_via_normal_json_file_is_a_schema_error(tmp_path):
    """N-1 的装载入口：先按 HUGE_BOUNDS 建一个合法的直存模型，再在普通 JSON 对象里换成越界的四键，
    落成文件后经 load_model_v2（读文件、核哈希、再校验）——仅四键与双写都抛带记录位置的
    ModelSchemaError，超出量是精确有理数文本。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(1e308, 1e308, 0.25, a=HUGE_BOTTOM)
    exact = Fraction(lower) - Fraction(HUGE_BOUNDS["win"][1])
    amount = f"{exact.numerator}/{exact.denominator}（精确值，超出 binary64）"
    for lower_gross in (None, lower):
        model = json.loads(json.dumps(_model(res, _d61(res, lower_gross=HUGE_BOUNDS["win"][0]),
                                           bounds=HUGE_BOUNDS)))          # 合法的直存模型
        model["estimator"]["per_cell"][0]["d61"]["lower_gross"] = lower_gross
        model["estimator"]["per_cell"][0]["d61"]["frozen"] = frozen       # 换成越界的四键
        data = json.dumps(model).encode("utf-8")
        path = tmp_path / "model.json"
        path.write_bytes(data)
        with pytest.raises(ModelSchemaError, match="最大上端") as excinfo:
            load_model_v2(path, expected_sha256=hashlib.sha256(data).hexdigest())
        msg = str(excinfo.value)
        assert msg.startswith(WHERE + "：") and amount in msg, msg


def test_upper_bound_messages_pin_position_amount_and_interval():
    """N-2：整条消息逐字——记录位置起头、超出的量（0.25 与一 ulp）、闭区间两端先 a 后上端、
    仅四键不点名 lower_gross、仅 G 越界点名 frozen.guard。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(3.5, 3.5, 0.25)                   # 双写：L = G = 3.25
    assert _upper_bound_message(res, _d61(res, lower_gross=lower, frozen=frozen)) == (
        f"{WHERE}：lower_gross 与按四键复得的毛下界 L (3.25) 高于最大上端 3.0（超出 0.25）；{INSIDE}")
    assert _upper_bound_message(res, _d61(res, lower_gross=None, frozen=frozen)) == (
        f"{WHERE}：按四键复得的毛下界 L (3.25) 高于最大上端 3.0（超出 0.25）；{INSIDE}")
    frozen, lower = _self_consistent(3.0, 3.5, 0.25)                   # 只有 G 越界（L = 2.25 在界内）
    assert lower == 2.25 and frozen["guard"] == 3.25
    assert _upper_bound_message(res, _d61(res, lower_gross=lower, frozen=frozen)) == (
        f"{WHERE}：frozen.guard 与按四键复得的保护下界 G (3.25) 高于最大上端 3.0（超出 0.25）；{INSIDE}")
    assert math.ulp(3.0) == 4.440892098500626e-16
    frozen, lower = _self_consistent(3.2500000000000004, 3.2500000000000004, 0.25)   # 差一 ulp
    assert repr(lower) == "3.0000000000000004"
    assert _upper_bound_message(res, _d61(res, lower_gross=None, frozen=frozen)) == (
        f"{WHERE}：按四键复得的毛下界 L ({lower!r}) 高于最大上端 3.0（超出 4.440892098500626e-16）；{INSIDE}")


def test_zero_upper_endpoint_and_signed_zero_keep_their_original_reasons():
    """最大上端为 0.0：复得 L = G = +0.0 恰在上端，三种形态都收；随附 lower_gross = -0.0 与复得的
    +0.0 位不等，拒因仍是 8 字节不同（零的符号位），不是上界。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(0.25, 0.25, 0.25)                 # 0.25 - 0 - 0.25 = 0
    assert lower == 0.0 and math.copysign(1.0, lower) == 1.0 and math.copysign(1.0, frozen["guard"]) == 1.0
    for record in (_d61(res, lower_gross=lower, frozen=frozen), _d61(res, lower_gross=None, frozen=frozen),
                   _d61(res, lower_gross=lower)):
        validate_model_v2(json.loads(json.dumps(_model(res, record, bounds=ZERO_TOP_BOUNDS))))
    with pytest.raises(ModelSchemaError, match="8 字节不同") as excinfo:
        validate_model_v2(_model(res, _d61(res, lower_gross=-0.0, frozen=frozen), bounds=ZERO_TOP_BOUNDS))
    assert "最大上端" not in str(excinfo.value)


# ---- codex 2026-12-04 第六批裁决 Q2 N-4（D45 主会话）：int 子类的无损往返检查 ----
# `_require_binary64` 此前只对 `type(value) is int` 查有损：int 子类的 2**53+1 被免检并舍入（契约小提交独审的
# N-4）。修后整数及其子类都按内建整数本值做同一有限、无损往返检查。普通 JSON 表达不了子类——文件装载用
# 既有整数规则作兼容回归。另含第五批 Q3 第 2 项的永久回归（仅 G 越界的溢出例经普通 JSON 文件与装载入口）。


class _MyInt(int):
    """普通 Python 的 int 子类（只可能出现在内存对象里，JSON 表达不了）。"""


@pytest.mark.parametrize("bad", [2**53 + 1, 2**53 + 3, -(2**53 + 1), -(2**53 + 3)])
def test_int_subclass_lossy_values_are_rejected_naming_the_field(bad):
    """有损整数：子类与内建整数同拒，消息点名字段并带原值。父版对子类免检并舍入。"""
    for name in ("frozen['guard']", "全局支持下端 a"):
        for given in (_MyInt(bad), bad):
            with pytest.raises(ModelSchemaError, match="无损") as excinfo:
                mv._require_binary64(given, name)
            assert name in str(excinfo.value) and repr(bad) in str(excinfo.value)


@pytest.mark.parametrize("good", [0, 1, 2**53, 2**53 + 2, 2**54, -(2**53 + 2), -(2**54)])
def test_int_subclass_exact_values_are_accepted_as_builtin_float(good):
    """可精确表示的整数及其子类照收，返回内建 float，位串与内建转换相同。"""
    for given in (good, _MyInt(good)):
        out = mv._require_binary64(given, "x")
        assert type(out) is float
        assert struct.pack(">d", out) == struct.pack(">d", float(good))


def test_int_subclass_bool_overflow_and_non_numbers_are_still_rejected():
    for bad in (True, False, _MyInt(10**400), -(10**400), float("nan"), float("inf"),
                float("-inf"), "3", None, [3], 3 + 0j):
        with pytest.raises(ModelSchemaError):
            mv._require_binary64(bad, "x")


def test_int_subclass_reaches_the_validator_from_production_entries():
    """生产 PlanBook／check_support 的端点与一个内存模型字段（lower_gross）都走同一校验器。"""
    pr = pytest.importorskip("mt5quant.prob.plan_rows")
    lossy = _MyInt(2**53 + 1)
    for contract in ({"win": (lossy, 1e30), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)},
                     {"win": (0.0, 4.0), "loss": (lossy, 1e30), "time": (-1.0, 1.0)}):
        with pytest.raises(ModelSchemaError, match="无损"):
            pr.PlanBook(support=contract)
        with pytest.raises(ModelSchemaError, match="无损"):
            pr.check_support("time", 1.0, contract)
    exact = _MyInt(2**53 + 2)
    book = pr.PlanBook(support={"win": (exact, 1e30), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)})
    assert book.support["win"][0] == float(2**53 + 2) and type(book.support["win"][0]) is float

    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    wide = {"win": (-1.5, 1e20), "loss": (-1.5, 1e20), "time": (-1.5, 1e20)}
    model = json.loads(json.dumps(_model(res, _d61(res, lower_gross=0), bounds=wide)))   # 合法的直存模型
    model["estimator"]["per_cell"][0]["d61"]["lower_gross"] = lossy                  # 内存里的子类
    with pytest.raises(ModelSchemaError, match="无损") as excinfo:
        validate_model_v2(model)
    assert "lower_gross" in str(excinfo.value)
    model["estimator"]["per_cell"][0]["d61"]["lower_gross"] = exact
    validate_model_v2(model)


INT_BOUNDS = {"win": (-2, 4), "loss": (-2, 4), "time": (-2, 1)}     # 与 DEFAULT_LIKE 同值、整数写法


def test_integer_rules_from_json_files_are_unchanged(tmp_path):
    """兼容回归：普通 JSON 的整数端点与整数 lower_gross（无损、在范围内）照常从文件装载，三种形态都收。"""
    res = _kernel(_mixed_rows(400), INT_BOUNDS)
    for record in (_d61(res, lower_gross=0),                              # 直存：整数 lower_gross
                   _d61(res, lower_gross=None, frozen=_frozen(res)),      # 仅四键
                   _d61(res, frozen=_frozen(res))):                       # 双写
        data = json.dumps(_model(res, record, bounds=INT_BOUNDS)).encode("utf-8")
        path = tmp_path / "model.json"
        path.write_bytes(data)
        load_model_v2(path, expected_sha256=hashlib.sha256(data).hexdigest())


def test_g_only_overflow_via_normal_json_file_names_guard_and_exact_excess(tmp_path):
    """第五批 Q3 第 2 项的永久回归：仅 G 越界的溢出例，经普通 JSON 文件与 load_model_v2（读文件、核哈希、
    再校验）到达 G 的上界分支——双写的 lower_gross 先过位等，拒因点名 frozen.guard 与精确差。"""
    res = _kernel(_mixed_rows(400), TEST_BOUNDS)
    frozen, lower = _self_consistent(-1e308, 1e308, 0.25, a=HUGE_BOTTOM)       # L = a（界内）、G ≈ 1e308
    assert lower == HUGE_BOTTOM and frozen["guard"] > 0.0
    exact = Fraction(frozen["guard"]) - Fraction(HUGE_TOP)
    model = json.loads(json.dumps(_model(res, _d61(res, lower_gross=HUGE_BOTTOM), bounds=HUGE_BOUNDS)))
    model["estimator"]["per_cell"][0]["d61"].update(lower_gross=lower, frozen=frozen)
    data = json.dumps(model).encode("utf-8")
    path = tmp_path / "model.json"
    path.write_bytes(data)
    with pytest.raises(ModelSchemaError, match="最大上端") as excinfo:
        load_model_v2(path, expected_sha256=hashlib.sha256(data).hexdigest())
    msg = str(excinfo.value)
    assert msg.startswith(WHERE + "：frozen.guard 与按四键复得的保护下界 G ")
    assert f"（超出 {exact.numerator}/{exact.denominator}（精确值，超出 binary64））" in msg
    assert "lower_gross 与" not in msg


# ---- D62 独审（`docs/reviews/2026-12-04-d127-n4-int-subclass-review-glm54.md`）的非阻断 N-1、N-2 的订正 ----
# N-1：N-4 的修复把 float 路径移出了 try——float 子类重写 __float__ 并抛 OverflowError／ValueError 时，
# 修复前的版本收为 ModelSchemaError、修复后逸出。这里恢复原行为并钉住。N-2：重写转换或比较的 int 子类
# 不得让有损本值改道（文档串「子类不得借自身的转换或比较改道」此前没有回归钉）。


@pytest.mark.parametrize("exc", [OverflowError, ValueError])
def test_float_subclass_conversion_errors_stay_a_schema_error(exc):
    """float 子类的转换抛 OverflowError／ValueError：照修复前的版本收为 ModelSchemaError（N-1）。"""
    class BadFloat(float):
        def __float__(self, _exc=exc):
            raise _exc("float subclass refusing to convert")

    pr = pytest.importorskip("mt5quant.prob.plan_rows")
    for given in (BadFloat(1.5), BadFloat(-0.0)):
        with pytest.raises(ModelSchemaError):
            mv._require_binary64(given, "frozen['guard']")
    with pytest.raises(ModelSchemaError):
        pr.PlanBook(support={"win": (BadFloat(-2.0), 4.0), "loss": (-2.0, 0.0), "time": (-1.0, 1.0)})
    assert mv._require_binary64(1.5, "x") == 1.5 and type(mv._require_binary64(1.5, "x")) is float


def _overriding_int_subclasses():
    class ByFloat(int):          # 试图用 __float__ 把 2**53+1 报成 2**53
        def __float__(self):
            return float(2**53)

    class ByInt(int):            # 试图用 __int__ 报成别的数
        def __int__(self):
            return 2**53

    class ByIndex(int):          # 试图用 __index__ 报成别的数
        def __index__(self):
            return 2**53

    class ByEq(int):             # 试图用 __eq__ 谎称相等
        def __eq__(self, other):
            return True

        __hash__ = int.__hash__

    return ByFloat, ByInt, ByIndex, ByEq


@pytest.mark.parametrize("maker", _overriding_int_subclasses())
def test_int_subclass_overrides_cannot_bypass_the_builtin_value_check(maker):
    """重写 __float__／__int__／__index__／__eq__ 的 int 子类：有损本值照拒、可精确本值按位串收（N-2）。"""
    with pytest.raises(ModelSchemaError, match="无损"):
        mv._require_binary64(maker(2**53 + 1), "frozen['guard']")
    out = mv._require_binary64(maker(2**53 + 2), "x")
    assert type(out) is float
    assert struct.pack(">d", out) == struct.pack(">d", float(2**53 + 2))
