"""T236-d 决策适配器（研究侧参考实现；codex 2026-12-02 裁决 D128 的 Q1/Q2/Q6 落点）。

职责（且只有这些；产品侧不反向导入研究脚本，`src/mt5quant/prob/` 只调用不改）：
- **估计入口**：把 b 的 ``SampleRow``（或 c 的 ``PlanBook.finalize()`` 核形
  字典行）逐字段构造成真正的 ``d61_v2a.PlanRow``，按结局把样本的支持契约
  交给 ``estimate_v2a``。保留全局日 ID、同日多行、建池行与 ``(None, None)``
  缺失行。估计与决策**不接收** ``DrawBundle``、``TruthSet``、``is_null``
  或 θ（类型与签名双重拒收，fail-closed）。决策上下文由调用方显式传入。
- **报价入口**：V2-A 取核实际返回的 ``lower``，只扣一次该局面、动作的 K7
  冻结成本得到 ``lower_net = lower − c_j``；同时照录原毛下界、``guard``、
  ``radius``、实际层、目标格日数（记录列）与可追溯成本来源（单位 R）。
  成本向量独立冻结：``S1:A1=.05R``、``S1:A2=.02R``、``S2:A2=.10R``、
  建池父格 ``S2:A1=.05R``，同一对各特征态沿用该值。
  计量端由 ``selected_trade_key`` **及其代表行**唯一找回被选查询格与成本
  （``recover_selection``：代表行含局面/动作，成本来源含特征态——单凭
  ``enter_A2`` 区分不了两个局面的 A2）。保留 ``CandidateRow`` 与完整
  ``TimepointTable``；择优/过门/冲突只经 ``decision_v2.decide_timepoint``
  这一份实现，本模块不复制。
- **E0 可调用复刻**：对每条可见收益按**该行所属的局面、动作**形成
  ``r_net = r_gross − c_j``，再走现行 Wald 的行权拟合（``tables.ProbTable.fit``，
  伪样本与最小格取产品类常量 100／100）、查表回退与 ``decision.ev_lower``
  （z=1）；所得净下界直接填 ``ActionQuote.lower_net``，配真实冻结成本走共用
  入口的 ``≥ 2c_j`` 门。池内不同成本的行各扣各的成本，报价时不再扣费。
  E0 覆盖比较 ``L_net ≤ θ_gross − c_j`` 的计量在 ``judge.py``（本模块只产
  净界报价）。
- **K6 `.10` 毛门的单独标记诊断报价**：真实净排序值 ``s = L − c_j`` 保留，
  仅在临时调用中传门参数 ``g = (gate − c_j)/2``——共用函数判
  ``s ≥ 2g`` 即实现毛门 ``L ≥ gate``；对冻结 K7 三档均有 ``g ≥ 0``（负 g
  拒绝）。原始行保留真实 ``L、c_j、s``；临时 g 只写进诊断报价的
  ``cost_source`` 标记与门上成本，不写回成本记录。

边界（裁决 Q1/Q2；任务书"不做"清单）：
- 不接收/不复制 ``DrawBundle``、``TruthSet``、``is_null``、θ；
- 不算 EV 的其他形态（E0 只经现行 ``decision.ev_lower``）、不算
  ``p_fill × lower_cond``；不写策略状态机；不 import MetaTrader5；
- ``src/mt5quant/prob/`` 与 T217 钉死文件零改动；主指标 E0 不进 K22。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from mt5quant.prob import decision as decision_v1
from mt5quant.prob.decision_v2 import ActionQuote, TradeKey
from mt5quant.prob.d61_v2a import PlanRow, V2AResult, estimate_v2a
from mt5quant.prob.tables import CellEstimate, ProbTable

from scripts.research.t236 import generator as gen

# --------------------------------------------------------------- 常量

#: 估计器版本标识（现核 `ln 900` 版本；照录 T236-c 的版本命名）。
ESTIMATOR_VERSION = "v2a-k1"

#: E0 复刻的版本与冻结拟合参数（现行 Wald 口径：z=1；伪样本与最小格为合成复刻
#: 的显式常量，逐值披露、不静默取缺省）。第二轮（codex 2026-12-03 Q1 B1）起
#: 正常入口固定 100／100：``E0_PRIOR_STRENGTH``、``E0_MIN_CELL`` 即现行产品
#: Wald 的类常量 ``LevelDecisionV1.PRIOR_STRENGTH``／``MIN_CELL``（V2 同值，
#: T107 登记值 ``research.gate.EXPECTED_ACCEPTANCE_CONSTANTS`` 亦同）——
#: 可见行少于 100 的格照产品回退到父级。``e0_fit`` 的两个覆盖参数仅供对照，
#: 其他取值不是签准口径。
E0_PROB_VERSION = "wald-v1"
E0_Z = 1.0
E0_PRIOR_STRENGTH = 100
E0_MIN_CELL = 100

#: 成本单位（D41 门是 2c_j 的 R 口径算术）。
COST_UNIT = "R"

#: K7 冻结成本来源前缀（可追溯；格特征态编码在来源串里供计量端找回）。
COST_SOURCE_PREFIX = "k7-frozen"

#: K6 诊断标记与毛门（.10R；诊断只报不判、不进 J、不得充作主 F 上界）。
K6_DIAG_MARKER = "k6-diagnostic"
K6_GROSS_GATE_R = 0.10

#: K7 冻结成本向量（a v3 §2.2 K7/K8 的浮点照录；精确分数以
#: ``generator.PAIR_COSTS`` 为准）。
FROZEN_COSTS_R: dict[tuple[str, str], float] = {
    ("S1", "A1"): 0.05,
    ("S1", "A2"): 0.02,
    ("S2", "A2"): 0.10,
    ("S2", "A1"): 0.05,
}

_SITUATIONS = ("S1", "S2")
_ACTIONS = ("A1", "A2")
_FEATURES = ("f0", "f1", "na")
_OUTCOMES = ("win", "loss", "time")


# --------------------------------------------------------------- 校验工具

def _require_str(value, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} 须为非空字符串，收到 {value!r}")
    return value


def _require_finite(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} 须为有限数，收到 {value!r}")
    return float(value)


def frozen_cost(situation: str, action: str) -> float:
    """K7/K8 冻结成本（R）；未登记的局面/动作对拒绝。"""
    _require_str(situation, "situation")
    _require_str(action, "action")
    try:
        return FROZEN_COSTS_R[(situation, action)]
    except KeyError:
        raise ValueError(
            f"局面/动作对 ({situation!r}, {action!r}) 不在冻结成本向量"
            f" {sorted(FROZEN_COSTS_R)} 内") from None


def support_mapping(support) -> dict:
    """支持契约归一为 ``{outcome: (lo, hi)}``：收生成器样本携带的
    ``(name, lo, hi)`` 序列或现成映射；缺结局/多结局/区间倒挂一律拒绝。"""
    items: dict
    if hasattr(support, "items"):
        items = dict(support)
    elif isinstance(support, (list, tuple)):
        items = {}
        for entry in support:
            if not isinstance(entry, (list, tuple)) or len(entry) != 3 \
                    or not isinstance(entry[0], str):
                raise ValueError(
                    f"支持契约条目须为 (outcome, lo, hi)，收到 {entry!r}")
            items[entry[0]] = (entry[1], entry[2])
    else:
        raise TypeError(
            f"支持契约须为映射或 (outcome, lo, hi) 序列，收到 {type(support).__name__}")
    if set(items) != set(_OUTCOMES):
        raise ValueError(
            f"支持契约须恰好覆盖 {_OUTCOMES}，收到 {sorted(items)!r}")
    normalized = {}
    for outcome in _OUTCOMES:
        lo, hi = items[outcome]
        lo = _require_finite(lo, f"support[{outcome!r}] 下端")
        hi = _require_finite(hi, f"support[{outcome!r}] 上端")
        if lo > hi:
            raise ValueError(
                f"support[{outcome!r}] 下端须 ≤ 上端，收到 {(lo, hi)!r}")
        normalized[outcome] = (lo, hi)
    return normalized


# --------------------------------------------------------------- 行构造

def _iter_row_fields(rows):
    """把可接受的行形态统一成六元组字段迭代：
    ``(day_id, situation, action, feature, outcome, gross_r)``。
    接受：生成器 ``SampleRow``、核 ``PlanRow``、``PlanBook.finalize()`` 的
    核形字典；拒绝 ``DrawBundle``/``TruthSet``/``CellTruth``（真值类型不得
    进入估计）与其他形态（fail-closed）。"""
    if isinstance(rows, (gen.DrawBundle, gen.TruthSet, gen.CellTruth)):
        raise TypeError(
            f"估计入口不接收真值载体（{type(rows).__name__}）——"
            "只收 SampleRow / 核 PlanRow / 核形字典行（fail-closed）")
    if isinstance(rows, (str, bytes, bytearray)) or not hasattr(rows, "__iter__"):
        raise TypeError(
            f"rows 须为行序列，收到 {type(rows).__name__}")
    for item in rows:
        if isinstance(item, (gen.DrawBundle, gen.TruthSet, gen.CellTruth)):
            raise TypeError(
                f"行序列里出现真值载体 {type(item).__name__}——拒绝（fail-closed）")
        if isinstance(item, PlanRow):
            yield (item.day_id, item.situation, item.action, item.feature,
                   item.outcome, item.gross_r)
        elif isinstance(item, gen.SampleRow):
            yield (item.day_id, item.situation, item.action, item.feature,
                   item.outcome, item.gross_r)
        elif isinstance(item, dict):
            missing = [k for k in ("day_id", "situation", "action", "feature",
                                   "outcome", "gross_r") if k not in item]
            if missing:
                raise ValueError(f"核形字典行缺字段 {missing}（无缺省）")
            yield (item["day_id"], item["situation"], item["action"],
                   item["feature"], item["outcome"], item["gross_r"])
        else:
            raise TypeError(
                f"行须为 SampleRow / PlanRow / 核形字典，收到 "
                f"{type(item).__name__}")


def _validated_fields(fields) -> PlanRow:
    day_id, situation, action, feature, outcome, gross_r = fields
    if isinstance(day_id, bool) or type(day_id) is not int or day_id < 0:
        raise ValueError(f"day_id 须为非负整数，收到 {day_id!r}")
    if situation not in _SITUATIONS or action not in _ACTIONS \
            or feature not in _FEATURES:
        raise ValueError(
            f"局面/动作/特征非法：{(situation, action, feature)!r}"
            f"（词表 {_SITUATIONS}×{_ACTIONS}×{_FEATURES}）")
    if outcome is None:
        if gross_r is not None:
            raise ValueError("缺失行必须 (outcome, gross_r) 同缺（收到单缺）")
    else:
        if outcome not in _OUTCOMES:
            raise ValueError(f"结局须为 {_OUTCOMES} 之一，收到 {outcome!r}")
        if gross_r is None:
            raise ValueError("可见行必须同时带 gross_r（收到单缺）")
        _require_finite(gross_r, "gross_r")
    return PlanRow(day_id=day_id, situation=situation, action=action,
                   feature=feature, outcome=outcome, gross_r=gross_r)


def rows_to_plan_rows(rows) -> tuple[PlanRow, ...]:
    """逐字段把 ``SampleRow``／核形字典行构造成真正的 ``d61_v2a.PlanRow``；
    保留全局日 ID、同日多行、建池行与 ``(None, None)`` 缺失行。"""
    return tuple(_validated_fields(fields)
                 for fields in _iter_row_fields(rows))


# --------------------------------------------------------------- 估计入口

def estimate_cell(rows, *, query, support) -> V2AResult:
    """核形行/``SampleRow`` 序列 → ``d61_v2a.estimate_v2a``（lb_z 冻结 1，
    不暴露；query 为 (局面, 动作, 特征) 白名单三元组，由核校验）。"""
    plan_rows = rows_to_plan_rows(rows)
    support_map = support_mapping(support)
    return estimate_v2a(plan_rows, query=tuple(query), support=support_map)


def estimate_sample(sample, *, query) -> V2AResult:
    """b 的 ``EstimatorSample`` → 核：支持契约取自样本，按结局交给
    ``estimate_v2a``。签名没有 θ/is_null/真值的落点（fail-closed）。"""
    if isinstance(sample, gen.DrawBundle):
        raise TypeError(
            "estimate_sample 只收 EstimatorSample——DrawBundle 请先取 .sample"
            "（估计不接收真值载体，fail-closed）")
    if not isinstance(sample, gen.EstimatorSample):
        raise TypeError(
            f"sample 须为 generator.EstimatorSample，收到 "
            f"{type(sample).__name__}")
    return estimate_cell(sample.rows, query=query,
                         support=sample.support)


# --------------------------------------------------------------- 报价入口

@dataclass(frozen=True)
class SelectedCell:
    """由 ``selected_trade_key`` 及其代表行找回的被选查询格与成本。
    ``lower_gross`` 是 V2-A 报价的原毛下界记录列；E0（wald-v1）报价没有
    这一列，此时为 ``None``，``lower_net`` 照录被选报价的净下界。"""

    situation: str
    action: str
    feature: str
    c_j: float
    lower_gross: float
    cost_source: str
    lower_net: float | None = None

    @property
    def cell(self) -> tuple[str, str, str]:
        return (self.situation, self.action, self.feature)


def _cost_source(situation: str, action: str, feature: str, *,
                 c_j_given, multiplier) -> str:
    source = f"{COST_SOURCE_PREFIX}|{situation}|{action}|{feature}"
    if multiplier != 1.0:
        source += f"|m={multiplier!r}"
    if c_j_given is not None:
        source += f"|c={c_j_given!r}"
    return source


def quote_from_lower(*, situation: str, action: str, feature: str,
                     lower_gross: float, trade_key: TradeKey, side: int = 1,
                     c_j=None, cost_multiplier: float = 1.0, guard=None,
                     radius=None, layer=None, n_obs=None, ny_hour=None,
                     weekday=None) -> ActionQuote:
    """V2-A 报价：``lower_net = lower − c_j`` 只扣一次；记录列照录毛下界、
    guard、radius、层、日数；成本来源含格特征态（计量端由此找回查询格）。"""
    _require_str(situation, "situation")
    _require_str(action, "action")
    _require_str(feature, "feature")
    lower = _require_finite(lower_gross, "lower_gross")
    if not isinstance(trade_key, TradeKey):
        raise TypeError(f"trade_key 须为 TradeKey，收到 {type(trade_key).__name__}")
    if c_j is None:
        base_cost = frozen_cost(situation, action)
    else:
        base_cost = _require_finite(c_j, "c_j")
        if base_cost < 0:
            raise ValueError(f"c_j 须 ≥ 0，收到 {c_j!r}")
    if isinstance(cost_multiplier, bool) or \
            not isinstance(cost_multiplier, (int, float)) \
            or not math.isfinite(cost_multiplier) or cost_multiplier <= 0:
        raise ValueError(
            f"cost_multiplier 须为正有限数，收到 {cost_multiplier!r}")
    effective = base_cost if cost_multiplier == 1.0 \
        else cost_multiplier * base_cost
    return ActionQuote(
        situation=situation, action=action, side=side, trade_key=trade_key,
        lower_net=lower - effective, c_j=effective,
        cost_source=_cost_source(situation, action, feature,
                                 c_j_given=c_j,
                                 multiplier=float(cost_multiplier)),
        cost_unit=COST_UNIT, lower=lower, guard=guard, radius=radius,
        layer=layer, estimator_version=ESTIMATOR_VERSION, n_obs=n_obs,
        ny_hour=ny_hour, weekday=weekday)


def v2a_quote(result: V2AResult, *, situation: str, action: str,
              feature: str, trade_key: TradeKey, side: int = 1,
              ny_hour=None, weekday=None) -> ActionQuote:
    """从核的 ``V2AResult`` 造 V2-A 报价：毛下界取核实际返回的 ``lower``，
    记录列照录 ``guard``/``radius``/实际层/目标格日数。"""
    if not isinstance(result, V2AResult):
        raise TypeError(
            f"result 须为 d61_v2a.V2AResult，收到 {type(result).__name__}")
    return quote_from_lower(
        situation=situation, action=action, feature=feature,
        lower_gross=result.lower, trade_key=trade_key, side=side,
        guard=result.guard, radius=result.radius,
        layer=result.selected_layer, n_obs=result.target_days,
        ny_hour=ny_hour, weekday=weekday)


def recover_selection(table) -> SelectedCell | None:
    """计量端找回：最终决定为 ``enter_*`` 时，由 ``selected_trade_key``
    及其代表行唯一找回被选查询格与成本；A0 时点返回 None。代表行不唯一
    或成本来源不含格 → ``ValueError``（fail-closed）。"""
    final = getattr(table, "final_decision", None)
    if not isinstance(final, str) or not final.startswith("enter_"):
        return None
    key = table.selected_trade_key
    if key is None:
        raise ValueError("入场决定缺 selected_trade_key——无法找回（fail-closed）")
    reps = [row for row in table.rows
            if row.trade_key == key
            and row.quote.candidate_reason is None
            and not row.catalog_excluded
            and row.alias_of is None]
    if len(reps) != 1:
        raise ValueError(
            f"selected_trade_key 的代表行不唯一（{len(reps)} 行）——拒绝找回")
    quote = reps[0].quote
    parts = (quote.cost_source or "").split("|")
    if len(parts) < 4 or parts[3] not in _FEATURES:
        raise ValueError(
            f"成本来源不含可解析格特征态：{quote.cost_source!r}——拒绝找回")
    return SelectedCell(situation=quote.situation, action=quote.action,
                        feature=parts[3], c_j=quote.c_j,
                        lower_gross=quote.lower, lower_net=quote.lower_net,
                        cost_source=quote.cost_source)


# --------------------------------------------------------------- E0 复刻

def e0_net_rows(rows) -> tuple[gen.SampleRow, ...]:
    """E0 的喂法（K5）：逐行按**该行所属的局面、动作**扣一次自己的成本，
    ``net_r = gross_r − c_j``；缺失行不进 E0（核形行保留在估计入口，
    E0 只消费可见行）。返回仍是估计器行类型（不含真值字段）。"""
    net = []
    for fields in _iter_row_fields(rows):
        day_id, situation, action, feature, outcome, gross_r = fields
        if outcome is None:
            continue
        validated = _validated_fields(fields)
        net_r = float(validated.gross_r) - frozen_cost(situation, action)
        net.append(gen.SampleRow(day_id=day_id, situation=situation,
                                 action=action, feature=feature,
                                 outcome=outcome, gross_r=net_r))
    return tuple(net)


def e0_fit(net_rows, *, prior_strength: int = E0_PRIOR_STRENGTH,
           min_cell: int = E0_MIN_CELL) -> ProbTable:
    """现行 Wald 行权拟合（``tables.ProbTable.fit``，group_by=feature）。

    正常入口不传覆盖参数：缺省在定义时绑定模块常量 100／100（产品类常量），
    可见行少于 100 的格在 ``lookup`` 时回退到父级。覆盖参数只作对照，不是
    签准口径。"""
    columns = {"situation": [], "action": [], "outcome": [], "net_r": [],
               "feature": []}
    for row in net_rows:
        if not isinstance(row, gen.SampleRow):
            raise TypeError(
                f"行须为 SampleRow（e0_net_rows 的产出），收到 "
                f"{type(row).__name__}")
        if row.outcome is None:
            continue
        columns["situation"].append(row.situation)
        columns["action"].append(row.action)
        columns["outcome"].append(row.outcome)
        columns["net_r"].append(float(row.gross_r))
        columns["feature"].append(row.feature)
    labels = pd.DataFrame(columns)
    return ProbTable.fit(labels, group_by=["feature"],
                         prior_strength=prior_strength, min_cell=min_cell)


def e0_estimate(table: ProbTable, *, situation: str, action: str,
                feature: str) -> CellEstimate:
    """查表回退（格 → 父级 → 动作基准），照 ``ProbTable.lookup`` 现状：
    格的行数 ≥ ``min_cell``（产品 100）取格，否则退到父级，再退到动作基准。"""
    return table.lookup(_require_str(situation, "situation"),
                        _require_str(action, "action"),
                        {"feature": _require_str(feature, "feature")})


def e0_quote(table: ProbTable, *, situation: str, action: str,
             feature: str, trade_key: TradeKey, side: int = 1) -> ActionQuote:
    """E0 报价：净下界 = 现行 ``decision.ev_lower``（z=1）；配真实冻结
    成本走共用入口的 ``≥ 2c_j`` 门；概率记录列照录 Wald 估计。"""
    est = e0_estimate(table, situation=situation, action=action,
                      feature=feature)
    ev = decision_v1.ev_lower(est, z=E0_Z)
    return ActionQuote(
        situation=situation, action=action, side=side, trade_key=trade_key,
        lower_net=ev, c_j=frozen_cost(situation, action),
        cost_source=f"{E0_PROB_VERSION}|{situation}|{action}|{feature}",
        cost_unit=COST_UNIT, prob_version=E0_PROB_VERSION,
        p_win=est.p_win, p_loss=est.p_loss, p_time=est.p_time,
        se_win=est.se_win, se_loss=est.se_loss,
        r_win=est.r_win, r_loss=est.r_loss, r_time=est.r_time,
        n_obs=est.n)


# ------------------------------------------------- K6 诊断报价（只报不判）

def k6_diagnostic_quote(quote: ActionQuote, *,
                        gross_gate: float = K6_GROSS_GATE_R) -> ActionQuote:
    """K6 固定 ``.10R`` 毛门的**单独标记诊断报价**：真实净排序值
    ``s = lower_net`` 保留不变；门参数临时取 ``g = (gate − c_j)/2``，
    共用函数判 ``s ≥ 2g`` 即实现毛门 ``L ≥ gate``（排序仍用真实 ``s``）。
    原始行不动；临时 g 只出现在诊断报价的门上成本与 ``cost_source``
    标记，不写回成本记录。``g < 0``（成本 ≥ 毛门）拒绝——冻结 K7 三档
    均 ``g ≥ 0``。诊断只报不判、不进 J、不得充作主 F 上界。"""
    if not isinstance(quote, ActionQuote):
        raise TypeError(
            f"quote 须为 ActionQuote，收到 {type(quote).__name__}")
    if quote.candidate_reason is not None or quote.lower_net is None:
        raise ValueError("K6 诊断报价只接受已定价候选（fail-closed）")
    gate = _require_finite(gross_gate, "gross_gate")
    if gate < 0:
        raise ValueError(f"gross_gate 须 ≥ 0，收到 {gate!r}")
    g = (gate - quote.c_j) / 2
    if g < 0:
        raise ValueError(
            f"临时门参数 g = (gate − c_j)/2 = {g!r} < 0（成本 {quote.c_j!r} "
            f"不低于毛门 {gate!r}）——K7 冻结三档才支持，拒绝（fail-closed）")
    return ActionQuote(
        situation=quote.situation, action=quote.action, side=quote.side,
        trade_key=quote.trade_key,
        lower_net=quote.lower_net,                       # 真实 s 保留
        c_j=g,                                           # 临时门参数
        cost_source=(f"{K6_DIAG_MARKER}|g=({gate!r}-c_j)/2"
                     f"|{quote.cost_source}"),
        cost_unit=COST_UNIT, lower=quote.lower, guard=quote.guard,
        radius=quote.radius, layer=quote.layer, n_obs=quote.n_obs,
        ny_hour=quote.ny_hour, weekday=quote.weekday)
