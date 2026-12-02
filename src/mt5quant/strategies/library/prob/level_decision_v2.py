"""决策策略 v2（T237-4，规格 docs/research/t237-p2-offline-engineering-spec-
2026-12-01.md §2.2 第 5 环、§3、§4 用例 5/8/9、§7 T237-4 行）。

`LevelDecisionV2`：消费 **schema v2 冻结模型**（`mt5quant.prob.model_v2`，
T237-3）+ **决策适配器**（`mt5quant.prob.decision_v2`，T237-2）——
- 装载：`load_model_v2` 读出的 dict → `with_model_v2` **新实例**；装载期
  **不 fit**（裁决⑧）。`with_model`（v1 装载名）显式拒绝——v1 工件走 T78 的
  v1 真入口 / `LevelDecisionV1`，不静默回退（用例 6(e)）。
- 决策：信息时点 = 信号根收盘（铁律 3，只用截至信号根的信息）；每个合格
  时点（有触发的 bar）经 `decide_timepoint` 出**恰一个**最终决定 + 原因码
  （第六份裁决①的优先序在适配器内冻结）；特征故障是**显式输入**——特征
  提供者报故障的 bar 传 `feature_unavailable=True`，不查表（第六份裁决①：
  不得先因查表失败记成缺模型）；持仓期（`A0_already_holding`）与实际空仓
  （`A0_no_trigger`）分别计（裁决⑤）。
- 输出：目标仓位 −1/0/+1 的信号序列（引擎 A 契约，`generate_signals`）+
  时点表（`TimepointTable`）+ 决策时已知的机会（`Opportunity`：
  `decision_utc = trade_key.timepoint_utc`、`day_id` 取信号根 UTC 开盘日）
  + §3.6 分类计数。事后标签（`LabelRecord`）由重放器按引擎成交与退出补齐
  ——实际成交根 `e′` 只进标签、永不进键（裁决①）。
- 状态机照搬 V1（`held_until`/`forced_zero`：入场信号保持方向 K 根后归零
  一根，期间新触发忽略）；同向保留原保护单、反向先平后开沿用 V1 与引擎
  的约定（ExitRules reentry=after_signal_change，D44）。
- 对外接口给 T237-5（`live_runner.py` 的 v2 分支，D118）复用：同一决策
  入口 `with_model_v2` + `generate_signals_v2`。

路径规矩（D45/D62）：`src/mt5quant/strategies/library/prob/` 研究角色可写、
计入代码指纹；新文件，**不改** `level_decision.py`（V1）的行为，不碰
`scripts/live_runner.py`（v2 分支归 T237-5）、`config/` 与 `src/mt5quant/
prob/` 的既有模块。依赖方向：策略库 → prob（与 V1 同向）。

边界：不读任何行情文件（输入 bars 由调用方传入，本模块只在内存校验）；
不联网；不 `import MetaTrader5`；不实现 T237-6 的真目录/待入场提供者；
v2a 估计器（T236-g 之后）与待入场动作不在本文件——适配器侧已就绪，接入
归 T237-6。
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import typing
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from mt5quant.backtest.engine_a import (
    _validate_bars as _engine_validate_bars,
    atr_series,
)
from mt5quant.prob.artifact import _canonical_bytes
from mt5quant.prob.decision import ev_lower
from mt5quant.prob.decision_v2 import (
    ENTRY_KINDS,
    ActionQuote,
    TimepointTable,
    aggregate_counts,
    decide_timepoint,
    trade_key,
)
from mt5quant.prob.labels import Bracket, label_triggers
from mt5quant.prob.model_v2 import (
    Opportunity,
    build_model_v2,
    check_model_identity_v2,
    cost_pair,
    d40_row,
    d61_bound,
    per_cell_entry,
    validate_model_v2,
)
from mt5quant.prob.opportunity_id import opportunity_id_v1
from mt5quant.prob.tables import ProbTable
from mt5quant.strategies import BaseStrategy, ExitRules
from mt5quant.prob.counting import level_rows_for_situation
from mt5quant.strategies.library.prob.actions import (
    ActionParams,
    action_triggers,
)
from mt5quant.strategies.library.prob.features import atr_pct_2000, trend_sma200
from mt5quant.strategies.library.prob.situations import (
    Approach,
    find_level_events,
)

#: schema v2 的 prob_version（与 model_v2 同一冻结值，引用不复制语义）。
PROB_VERSION_V2 = "2.0.0"
#: v1 动作目录的动作全集（§1.1：首版用 v1 目录 A1–A4 接通链路）；也是
#: v2 目录的平手序常量（catalog.tie_order，与模型交叉核对）。
V2_ALL_ACTIONS: tuple[str, ...] = ("A1", "A2", "A3", "A4")
#: trade_key 规则版本（规格 §3.2；卡级常量可覆写）。
TRADE_KEY_RULES_V1 = "tk-v1"
NY_TZ = "America/New_York"


class ModelMissingErrorV2(RuntimeError):
    """没装（冻结）schema v2 模型就调用决策入口（fail-closed，铁律 21）。"""


def _require_finite(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} 须为有限数，收到 {value!r}")
    return float(value)


def _bar_time_utc(ts) -> str:
    """信号根开盘时刻 → RFC 3339 Z 串（键规范形；库内约定 naive 贴 UTC）。"""
    ts = pd.Timestamp(ts)
    return ts.isoformat() + ("" if ts.tzinfo is not None else "Z")


def _utc_of(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _ny_hour(ts) -> int:
    return int(_utc_of(ts).tz_convert(NY_TZ).hour)


# --------------------------------------------------------------- 特征提供者


@dataclass(frozen=True)
class FeatureSnapshot:
    """一次决策运行的特征快照（特征提供者的产出）。

    `sma`/`pct` 是逐 bar 的特征值（"above"/"below"/"high"/"low"/None——与
    `features.py` 同一口径）；`fault_bars` 是提供者声明的**运行时必需特征
    故障** bar 集合（显式输入，第六份裁决①）。缺省提供者把"预热结束后特征
    仍不可得"的 bar 记为故障（预热排除、预热后计入——裁决⑤）；预热期内的
    None 属正常预热不足，不算故障。测试可注入固定故障集合。
    """

    sma: tuple
    pct: tuple
    fault_bars: frozenset


def default_feature_snapshot(bars: pd.DataFrame, *, atr=None,
                             warmup_bars: int = 0) -> FeatureSnapshot:
    """缺省特征提供者：现有特征入口（trend_sma200 / atr_pct_2000）+ 预热后
    不可得 → 故障（裁决⑤/第六份裁决①）。"""
    if atr is None:
        atr = atr_series(bars)
    sma = tuple(trend_sma200(bars).to_numpy())
    pct = tuple(atr_pct_2000(atr).to_numpy())
    faults = frozenset(
        i for i in range(len(bars))
        if i >= warmup_bars and (sma[i] is None or pct[i] is None))
    return FeatureSnapshot(sma=sma, pct=pct, fault_bars=faults)


def validate_input_bars(bars: pd.DataFrame) -> None:
    """决策链入口的输入校验（用例 5(iii)：非法 OHLC 在输入校验处拒绝，不
    进入决策链）——与引擎同一实现（`engine_a._validate_bars`：缺列/空表/
    时间乱序重复/非有限/非正价/OHLC 关系全部 ValueError）。"""
    _engine_validate_bars(bars)


# --------------------------------------------------------------- 输出结构


@dataclass(frozen=True)
class V2DecisionRun:
    """一次 v2 决策运行的产出（规格 §2.2 第 5 环的输出侧）。

    - `signals`：目标仓位 −1/0/+1 序列（引擎 A 契约，index = bars.index）；
    - `tables`：逐合格时点（有触发的 bar）的 `TimepointTable`（恰一个最终
      决定 + 原因码，裁决⑤）；
    - `opportunities`：入场决定的机会层记录（`Opportunity`，第六份裁决②
      四层表；事后标签由重放器按引擎成交补齐——`e′` 只进标签）；
    - `counts`：`decision_v2.aggregate_counts` 的 §3.6 分类计数与 §3.3
      三个诊断计数。
    """

    signals: pd.Series
    tables: tuple
    opportunities: tuple
    counts: dict


def table_to_jsonable(t: TimepointTable) -> dict:
    """时点表 → JSON 可序列化 dict（规范化字节重放用；T237-5 的报告也可用）。"""
    rows = []
    for r in t.rows:
        q = r.quote
        rows.append({
            "situation": r.situation,
            "action": r.action,
            "side": r.side,
            "trade_key": dict(r.trade_key._asdict()),
            "entry_kind": r.entry_kind,
            "gate_pass": r.gate_pass,
            "gate_evaluated": r.gate_evaluated,
            "gate_threshold": r.gate_threshold,
            "key_open": r.key_open,
            "alias_of": r.alias_of,
            "is_alias_representative": r.is_alias_representative,
            "candidate_reason": r.candidate_reason,
            "catalog_excluded": r.catalog_excluded,
            "quote": {
                "lower_net": q.lower_net,
                "c_j": q.c_j,
                "cost_source": q.cost_source,
                "cost_unit": q.cost_unit,
                "candidate_reason": q.candidate_reason,
                "catalog_excluded": q.catalog_excluded,
                "pending_marginals": (None if q.pending_marginals is None
                                      else list(q.pending_marginals)),
                "ny_hour": q.ny_hour,
                "weekday": q.weekday,
                "p_win": q.p_win, "p_loss": q.p_loss, "p_time": q.p_time,
                "se_win": q.se_win, "se_loss": q.se_loss,
                "r_win": q.r_win, "r_loss": q.r_loss, "r_time": q.r_time,
                "lower": q.lower, "guard": q.guard, "radius": q.radius,
                "layer": q.layer,
                "prob_version": q.prob_version,
                "estimator_version": q.estimator_version,
                "n_obs": q.n_obs,
            },
        })
    return {
        "timepoint_utc": t.timepoint_utc,
        "ny_hour": t.ny_hour,
        "weekday": t.weekday,
        "rows": rows,
        "final_decision": t.final_decision,
        "final_reason": t.final_reason,
        "selected_trade_key": (None if t.selected_trade_key is None
                               else dict(t.selected_trade_key._asdict())),
        "in_denominator": t.in_denominator,
        "n_open_keys": t.n_open_keys,
        "same_side_multi_key_open": t.same_side_multi_key_open,
        "opposite_conflict": t.opposite_conflict,
        "priced_distinct_actions": t.priced_distinct_actions,
        "n_unpriced_candidates": t.n_unpriced_candidates,
        "n_excluded_candidates": t.n_excluded_candidates,
    }


def run_to_jsonable(run: V2DecisionRun) -> dict:
    """一次运行 → JSON 可序列化 dict（两次运行/两条装载路径逐字节对比用）。"""
    return {
        "signals": [int(v) for v in run.signals.tolist()],
        "counts": run.counts,
        "tables": [table_to_jsonable(t) for t in run.tables],
        "opportunities": [o.to_dict() for o in run.opportunities],
    }


# --------------------------------------------------------------- 策略类


class LevelDecisionV2(BaseStrategy):
    """价位决策 v2 基类：子类以类常量绑定一张卡的检验配置（与 V1 同形）。

    - 模型只认 schema v2（`with_model_v2`；`with_model` 显式拒绝）；
    - 类常量与模型交叉核对（card/strategy_ref/symbols/timeframe/bracket/
      features/lb_z/catalog 版本与键规则版本/catalog.allowed/prob_table 的
      prior/min_cell），任一不符即拒绝——模型装错卡/策略的防呆（V1 的
      P-07/P2-01 同款）；
    - trade_key 的卡级规则字段（entry_policy_hash、SL/TP 规则、到期/取消/
      跳空/重入语义、逐动作的入场规则哈希）是**类常量**——决策时已知的
      规则才进键（裁决①）；`ATR 参考根时间`与信息时点都取信号根开盘时刻。
    """

    fittable = True

    # ---- 卡绑定常量（子类覆写；与模型交叉核对） ----
    SL_ATR: float = 1.0
    TP_ATR: float = 2.0
    HORIZON_BARS: int = 24                  # K（信号层持有上限）
    SITUATIONS: tuple = ("S1",)
    LEVEL_GRID: dict | None = None          # S1 必填：品种→网格间距
    APPROACH: Approach = Approach(lookback_bars=24, min_distance_atr=1.0,
                                  touch_atr=0.25)
    BREAKOUT_ATR: float = 0.25
    RETEST_WINDOW_BARS: int = 6
    FEATURES: tuple = ("trend_sma200", "atr_pct_2000")
    PRIOR_STRENGTH: int = 100
    MIN_CELL: int = 100
    LB_Z: float = 1.0                       # 须等于模型 estimator.lb_z
    FEATURE_WARMUP_BARS: int = 0            # 预热根数（fit 写进 features 块；
                                            # 决策侧 warmup = bar 下标 < 该值）
    SYMBOLS: tuple = ("XAUUSD",)
    TIMEFRAME: str = "H1"
    # 获准（局面×动作）白名单：条目 "S1:A3"；须等于模型 catalog.allowed
    ALLOWED_HYPOTHESES: tuple = ()
    CARD_VERSION: str | None = None         # trade_key.card_version
    COST_MODEL_VERSION: str = ""            # fit 必填（进模型身份）
    CATALOG_VERSION: str = "actions-v1"     # 须等于模型 catalog.version
    TRADE_KEY_RULES: str = TRADE_KEY_RULES_V1   # 须等于 catalog.trade_key_rules
    # trade_key 的卡级规则字段（裁决①：决策时已知的规则才进键）
    ENTRY_KIND: str = "market_next_open"
    ENTRY_RULE_HASH_BY_ACTION: dict | None = None   # 动作 → 入场规则哈希
    ENTRY_POLICY_HASH: str | None = None
    SL_RULE: str | float | None = None
    TP_RULE: str | float | None = None
    EXPIRY_RULE: str | None = None
    CANCEL_RULE: str | None = None
    GAP_RULE: str | None = None
    REENTRY_RULE: str | None = None

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # 与 V1 同款：exit_rules 按最终类常量重建（标签 bracket 与引擎出场
        # 同口径）；子类链上显式覆写 exit_rules 且与其自身 SL/TP 推导值
        # 不一致 → 拒绝定义。
        mro = cls.__mro__
        chain = mro[:mro.index(LevelDecisionV2)]

        def _derived_exit_rules(k) -> ExitRules:
            return ExitRules(stop_loss_atr=k.SL_ATR, take_profit_atr=k.TP_ATR,
                             reentry="after_signal_change")

        for k in chain:
            er = k.__dict__.get("exit_rules")
            if er is not None and er != _derived_exit_rules(k):
                raise ValueError(
                    f"{k.__name__}.exit_rules={er!r} 与其标签 bracket 推导值"
                    f" {_derived_exit_rules(k)!r}（SL_ATR={k.SL_ATR}、"
                    f"TP_ATR={k.TP_ATR}、reentry=after_signal_change）不一致"
                    "——标签口径与引擎出场脱节，拒绝定义（V2 与 V1 同规）")
        cls.exit_rules = _derived_exit_rules(cls)

    def __init__(self):
        self._table: ProbTable | None = None
        self._model_meta: dict = {}
        self._cost_r: dict = {}              # (sit,act) → (c_j, cost_source)
        self._allowed_pairs: frozenset = frozenset()   # {(sit, action)}
        self._tie_order: tuple = ()
        self._warmup_bars: int = 0
        self._cells_n: dict = {}             # (sit,act,feats...) → n
        self._parents_set: frozenset = frozenset()
        self._min_cell: int = 0

    # ------------------------------------------------------------- 装载

    def with_model_v2(self, model: dict) -> "LevelDecisionV2":
        """schema v2 冻结模型 → 装配好的**新实例**（不可变协议，自身不动）；
        装载期不 fit（裁决⑧）。构造即全量校验（validate_model_v2）+ 类身份
        交叉核对；错卡/错身份/错平手序/错 bracket 全部拒绝，不静默回退
        （用例 6(d)–(g) 的装载侧断言）。"""
        validate_model_v2(model)
        cls = type(self)
        check_model_identity_v2(
            model,
            card=self._require_card_version(),
            tie_order=self._validated_tie_order(),
            symbols=sorted(str(s) for s in self.SYMBOLS),
            timeframe=self.TIMEFRAME,
            strategy_ref=f"{cls.__module__}:{cls.__name__}",
        )
        bracket = {"sl_atr": self.SL_ATR, "tp_atr": self.TP_ATR,
                   "horizon_bars": self.HORIZON_BARS}
        if dict(model["bracket"]) != bracket:
            raise ValueError(
                f"模型 bracket={model['bracket']!r} 与 {cls.__name__} 常量 "
                f"{bracket!r} 不一致——标签口径与出场规则脱节（P-07 同款）")
        if list(model["features"]["names"]) != list(self.FEATURES):
            raise ValueError(
                f"模型 features.names={model['features']['names']!r} 与 "
                f"{cls.__name__}.FEATURES={list(self.FEATURES)!r} 不一致")
        if int(model["features"]["warmup_bars"]) \
                != int(self.FEATURE_WARMUP_BARS):
            raise ValueError(
                f"模型 features.warmup_bars="
                f"{model['features']['warmup_bars']!r} 与 {cls.__name__}."
                f"FEATURE_WARMUP_BARS={self.FEATURE_WARMUP_BARS!r} 不一致"
                "——预热边界三角核对：决策端按模型声明的 W 执行 i<W 预热、"
                "fit 按同一 W 筛训练触发，同一卡版本装载须核 W == 卡常量，"
                "不符即拒（裁决第 11 项）")
        if model["features"]["unavailable"] != "A0":
            raise ValueError(
                "模型 features.unavailable 必须是 'A0'（裁决⑤的 v2 产品行为"
                "进模型身份：特征不可用 → A0）")
        if float(model["estimator"]["lb_z"]) != float(self.LB_Z):
            raise ValueError(
                f"模型 estimator.lb_z={model['estimator']['lb_z']!r} 与 "
                f"{cls.__name__}.LB_Z={self.LB_Z!r} 不一致")
        if model["catalog"]["version"] != self.CATALOG_VERSION \
                or model["catalog"]["trade_key_rules"] != self.TRADE_KEY_RULES:
            raise ValueError(
                f"模型 catalog.version/trade_key_rules="
                f"{model['catalog']['version']!r}/"
                f"{model['catalog']['trade_key_rules']!r} 与 {cls.__name__} "
                f"常量 {self.CATALOG_VERSION!r}/{self.TRADE_KEY_RULES!r} "
                "不一致——目录/键规则身份不符（fail-closed）")
        allowed = self._allowed_pairs_constant()
        model_allowed = frozenset(
            tuple(str(x).split(":", 1)) for x in model["catalog"]["allowed"])
        if model_allowed != allowed:
            raise ValueError(
                f"模型 catalog.allowed={sorted(model['catalog']['allowed'])!r}"
                f" 与 {cls.__name__}.ALLOWED_HYPOTHESES 的获准集合 "
                f"{sorted(f'{s}:{a}' for s, a in allowed)!r} 不一致——"
                "模型装错卡（V2 与 V1 的 P2-01 同规：fit/模型/决策三处"
                "同一获准集合）")
        pt = model["prob_table"]
        if list(pt["group_by"]) != list(self.FEATURES) \
                or int(pt["prior_strength"]) != int(self.PRIOR_STRENGTH) \
                or int(pt["min_cell"]) != int(self.MIN_CELL):
            raise ValueError(
                f"模型 prob_table 的 group_by/prior_strength/min_cell 与 "
                f"{cls.__name__} 类常量不一致（D40 概率表身份交叉核对）")
        self._require_key_constants(set(self._validated_tie_order()))
        new = type(self)()
        new._table = ProbTable.from_dict(pt)
        new._model_meta = dict(model)
        new._cost_r = {}
        for pair_key, entry in model["cost"]["per_pair"].items():
            sit, _, act = pair_key.partition("|")
            new._cost_r[(sit, act)] = (float(entry["c"]),
                                       str(entry["source"]))
        new._allowed_pairs = model_allowed
        new._tie_order = tuple(model["catalog"]["tie_order"])
        new._warmup_bars = int(model["features"]["warmup_bars"])
        new._cells_n = {(c["situation"], c["action"],
                         tuple(sorted(c["features"].items()))): int(c["n"])
                        for c in pt["cells"]}
        new._parents_set = frozenset((p["situation"], p["action"])
                                     for p in pt["parents"])
        new._min_cell = int(pt["min_cell"])
        return new

    def with_model(self, model: dict) -> typing.NoReturn:
        """v1 装载名在 V2 上显式拒绝（用例 6(e)：不静默回退）。schema v2 一律
        走 `with_model_v2`；v1 工件走 T78 的 v1 真入口 / `LevelDecisionV1`。
        恒抛——返回注解 `typing.NoReturn`（裁决第 13 项 S5：装载入口的
        类型契约；显式拒绝保留）。"""
        raise ValueError(
            f"{type(self).__name__} 只经 with_model_v2 装载 schema v2 模型"
            "——with_model（v1 装载名）不再可用，v1 工件须走 T78 的 v1 真入口"
            "（LevelDecisionV1），不静默回退（用例 6(e)）")

    def model_sha256(self) -> str:
        """模型内容的规范化哈希（与冻结文件一致——同一模型同一哈希）。"""
        if not self._model_meta:
            raise ModelMissingErrorV2(
                f"{type(self).__name__} 未装载冻结模型（with_model_v2）")
        return hashlib.sha256(_canonical_bytes(self._model_meta)).hexdigest()

    # ------------------------------------------------------------- 拟合

    def fit(self, bars_by_symbol: dict, costs_by_symbol: dict, params: dict,
            *, train_end, purge_bars: int) -> dict:
        """v2 拟合：触发→标签→概率表，**先按原始触发 bar 下标排除预热段**
        （bar < FEATURE_WARMUP_BARS 不进标签与成本——裁决第 11 项；决策端
        与装载按同一 W 三角核对），**再排除特征不可得行**（任一分组特征
        不可得的触发不进标签与成本——v2 概率表无 na 格，规格 §7 T237-4 行、
        用例 5(iv)），再经 `build_model_v2` 产出 schema v2 模型 dict（构造
        即全量校验）。返回的 dict 可直接 `save_model_v2`/`with_model_v2`。
        逐格的 D40 行按 **lookup 语义声明实际回退层**（cell 可用 → cell；
        否则 parent/action——T237-3 M1 的反向核对同款）；wald 的 d61 显式
        全空。`__fit__` 需显式给 sizes/policies/cost_source（strategy_sha
        缺省取策略类模块源文件的规范化文本哈希）——fail-closed，不静默缺省。
        """
        self._require_single_symbol()
        self._check_exit_rules_consistency()
        self._validated_tie_order()
        self._require_key_constants(set(V2_ALL_ACTIONS))
        meta = params.get("__fit__") or {}
        sizes = meta.get("sizes") or {}
        policies = meta.get("policies") or {}
        cost_source = meta.get("cost_source")
        if not isinstance(cost_source, str) or not cost_source:
            raise ValueError(
                "fit 需要 __fit__.cost_source（非空字符串；D40/D61 行的"
                "成本来源追溯，裁决④）")
        strategy_sha = meta.get("strategy_sha")
        if strategy_sha is not None and (not isinstance(strategy_sha, str)
                                         or not strategy_sha):
            raise ValueError("__fit__.strategy_sha 须为非空字符串")
        if not strategy_sha:
            strategy_sha = self._default_strategy_sha()
        card = self._require_card_version()
        cost_model_version = self.COST_MODEL_VERSION
        if not cost_model_version:
            raise ValueError(
                f"{type(self).__name__}.COST_MODEL_VERSION 未设置——成本"
                "版本是模型身份的一部分（进哈希），不得缺省")
        parts = []
        cost_acc: dict = {}
        data_shas: dict = {}
        for sym in sorted(bars_by_symbol):
            if policies.get(sym) is None:
                raise ValueError(
                    f"{sym} 缺入场政策（__fit__.policies）——v2 fit 不做"
                    "配置回退，禁入窗须与引擎同口径显式传入（V1 审核四 E4）")
            if sym not in sizes:
                raise ValueError(
                    f"{sym} 的合约大小未知（__fit__.sizes 缺失）——标签引擎"
                    "须与评估同口径，不默认 1.0（审核三 S8）")
            parts.append(self._labels_for_symbol(
                sym, bars_by_symbol[sym], costs_by_symbol.get(sym),
                contract_size=sizes[sym], session_policy=policies[sym],
                train_end=train_end, purge_bars=purge_bars,
                cost_acc=cost_acc))
            data_shas[sym] = _bars_payload_sha(bars_by_symbol[sym])
        labels = pd.concat([p for p in parts if len(p)],
                           ignore_index=True) if any(len(p) for p in parts) \
            else pd.DataFrame(columns=["situation", "action", "outcome",
                                       "net_r", *self.FEATURES])
        table = ProbTable.fit(labels, group_by=list(self.FEATURES),
                              prior_strength=self.PRIOR_STRENGTH,
                              min_cell=self.MIN_CELL)
        pt = table.to_dict()
        per_cell = [self._per_cell_entry_for(cell, pt, cost_source)
                    for cell in pt["cells"]]
        if not per_cell:
            raise ValueError(
                "拟合出的概率表没有任何格（cells 为空）——v2 的 "
                "estimator.per_cell 须非空（fail-closed）")
        fit_start = min(pd.to_datetime(b["time"]).iloc[0]
                        for b in bars_by_symbol.values()).isoformat()
        fit_end = (pd.Timestamp(train_end).isoformat() if train_end is not None
                   else max(pd.to_datetime(b["time"]).iloc[-1]
                            for b in bars_by_symbol.values()).isoformat())
        allowed = sorted(f"{s}:{a}" for s, a in self._allowed_pairs_constant())
        if not allowed:
            raise ValueError(
                "ALLOWED_HYPOTHESES 为空——v2 的 catalog.allowed 必须显式"
                "非空（正式 P2 卡不得依赖缺省全放行；V1 批 2 复审 B1 同规）")
        return build_model_v2(
            card=card,
            strategy_ref=f"{type(self).__module__}:{type(self).__name__}",
            strategy_sha=strategy_sha,
            symbols=sorted(bars_by_symbol),
            timeframe=self.TIMEFRAME,
            fit_window={"start": fit_start, "end": fit_end},
            purge_bars=int(purge_bars),
            data_sha256=data_shas,
            cost_model_version=cost_model_version,
            bracket={"sl_atr": self.SL_ATR, "tp_atr": self.TP_ATR,
                     "horizon_bars": self.HORIZON_BARS},
            catalog={"version": self.CATALOG_VERSION,
                     "tie_order": list(V2_ALL_ACTIONS),
                     "trade_key_rules": self.TRADE_KEY_RULES,
                     "allowed": allowed},
            features={"names": list(self.FEATURES),
                      "warmup_bars": int(self.FEATURE_WARMUP_BARS),
                      "unavailable": "A0"},
            estimator={"name": "wald-v1", "lb_z": float(self.LB_Z),
                       "unit": "row", "support": None, "per_cell": per_cell},
            cost={"unit": "R", "weighting": "row",
                  "per_pair": {f"{k[0]}|{k[1]}": cost_pair(
                      c=sum(v) / len(v), n=len(v), source=cost_source)
                      for k, v in sorted(cost_acc.items())}},
            support=None,
            prob_table=pt,
        )

    def _labels_for_symbol(self, sym, bars, costs, *, contract_size,
                           session_policy, train_end, purge_bars,
                           cost_acc: dict) -> pd.DataFrame:
        """触发（先按原始触发 bar 下标排除预热段，再排除特征不可得行）→
        标签 + 成本累计（与 V1 同一标签引擎口径）。"""
        atr = atr_series(bars)
        triggers = self._collect_triggers(sym, bars, atr)
        if not len(triggers):
            return pd.DataFrame(columns=["situation", "action", "outcome",
                                         "net_r", *self.FEATURES])
        # 预热边界（裁决第 11 项）：按**原始触发 bar 下标**先筛 bar >= W
        # （W = FEATURE_WARMUP_BARS），再核特征就绪——特征在声明预热期内
        # 提前就绪的触发不得进标签与成本；决策端按同一 W 执行 i < W 预热
        # （装载核 W == 卡常量，三角一致）。
        warmup_bars = int(self.FEATURE_WARMUP_BARS)
        triggers = triggers[
            triggers["bar"].astype(int) >= warmup_bars].reset_index(drop=True)
        if not len(triggers):
            return pd.DataFrame(columns=["situation", "action", "outcome",
                                         "net_r", *self.FEATURES])
        # 预热不足行排除：任一分组特征不可得的触发不进标签与成本（无 na 格）
        ready = [all(triggers[g].iloc[i] is not None
                     for g in self.FEATURES) for i in range(len(triggers))]
        triggers = triggers[ready].reset_index(drop=True)
        if not len(triggers):
            return pd.DataFrame(columns=["situation", "action", "outcome",
                                         "net_r", *self.FEATURES])
        # T73B 同款 purge：标签最后信息 t+K+1 不越界
        if purge_bars and int(purge_bars) > 0:
            keep = (triggers["bar"].astype(int) + int(purge_bars)
                    <= len(bars))
            triggers = triggers[keep].reset_index(drop=True)
            if not len(triggers):
                return pd.DataFrame(columns=["situation", "action",
                                             "outcome", "net_r",
                                             *self.FEATURES])
        bracket = Bracket(sl_atr=self.SL_ATR, tp_atr=self.TP_ATR,
                          horizon_bars=self.HORIZON_BARS)
        labeled = label_triggers(
            bars, triggers, costs, symbol=sym, timeframe=self.TIMEFRAME,
            bracket=bracket, contract_size=contract_size,
            sizing=None, volume_lots=1.0, train_end=train_end,
            session_policy=session_policy)
        atrs = atr.to_numpy()
        for r in triggers.itertuples(index=False):
            hour, price, bar = int(r.ny_hour), float(r.close), int(r.bar)
            if not math.isfinite(atrs[bar]):
                continue
            spr = costs.spread_p90(sym, hour, price=price)
            slip = costs.slippage(sym, hour, price=price)
            comm = costs.commission_per_lot(sym) / contract_size
            r_price = self.SL_ATR * float(atrs[bar])
            cost_acc.setdefault((str(r.situation), str(r.action)),
                                []).append((spr + 2.0 * slip + comm) / r_price)
        return labeled

    def _per_cell_entry_for(self, cell: dict, pt: dict,
                            cost_source: str) -> dict:
        """一个拟合格 → per_cell 条目：实际回退层按 lookup 语义声明（cell
        可用 → cell；否则 parent/action），D40 行取**该层**的值（与
        model_v2 的 wald 交叉核对一致）；wald 的 d61 显式全空。"""
        sit, act = cell["situation"], cell["action"]
        feats = dict(cell["features"])
        min_cell = int(pt["min_cell"])
        values, layer = None, None
        if int(cell["n"]) >= min_cell:
            values, layer = cell, "cell"
        else:
            parent = next((p for p in pt["parents"]
                           if p["situation"] == sit and p["action"] == act),
                          None)
            if parent is not None:
                values, layer = parent, "parent"
            elif act in pt["base_rates"]:
                values, layer = pt["base_rates"][act], "action"
            else:
                raise ValueError(
                    f"拟合格 {(sit, act)} 既不可作 cell 也无 parent/base "
                    "可回退——概率表结构非法（fail-closed）")
        return per_cell_entry(
            situation=sit, action=act, features=feats,
            d40=d40_row(version="wald-v1", selected_layer=layer,
                        n_rows=int(values["n"]), cost_unit="R",
                        cost_source=cost_source,
                        p_win=float(values["p_win"]),
                        p_loss=float(values["p_loss"]),
                        p_time=float(values["p_time"]),
                        se_win=float(values["se_win"]),
                        se_loss=float(values["se_loss"]),
                        r_win=float(values["r_win"]),
                        r_loss=float(values["r_loss"]),
                        r_time=float(values["r_time"])),
            d61=d61_bound(cost_unit="R", cost_source=cost_source))

    # ------------------------------------------------------------- 决策

    def generate_signals_v2(self, bars: pd.DataFrame, params: dict, *,
                            decision_start=None,
                            feature_provider=None) -> V2DecisionRun:
        """v2 决策入口（T237-5 复用）：逐 bar 状态机（照搬 V1）+ 每个合格
        时点（有触发的 bar）经 `decide_timepoint` 出恰一个决定。

        - `decision_start`（P2-02 同款）：起点前只做识别，不建交易状态、
          不出时点表；起点后从空状态处理新触发。
        - `feature_provider(bars, *, atr) -> FeatureSnapshot`：特征提供者；
          缺省用 `default_feature_snapshot`（预热后不可得 → 故障）。故障
          bar 传 `feature_unavailable=True`、不查表（第六份裁决①）。持仓根
          与强制归零根同样传 `fault=i in snap.fault_bars`（裁决第 13 项 S3：
          候选行保留行级故障事实、无报价，最终行按优先序仍记
          `A0_already_holding`，分母照计）。
        - 强制归零根（第 i+K 根）仍属原持仓段：其上的新触发按持仓忽略
          （A0_already_holding）——"不链式续持"的 V1 语义。
        """
        if self._table is None:
            raise ModelMissingErrorV2(
                f"{type(self).__name__} 未装载冻结模型——先 with_model_v2"
                "（铁律 21：拟合与使用分离）")
        self._require_single_symbol()
        self._check_exit_rules_consistency()
        validate_input_bars(bars)
        n = len(bars)
        sig = [0] * n
        atr = atr_series(bars)
        if feature_provider is None:
            warmup_bars = self._warmup_bars
            snap = default_feature_snapshot(bars, atr=atr,
                                            warmup_bars=warmup_bars)
        else:
            snap = feature_provider(bars, atr=atr)
        if not isinstance(snap, FeatureSnapshot):
            raise TypeError(
                f"特征提供者须产出 FeatureSnapshot，收到 {type(snap).__name__}")
        if len(snap.sma) != n or len(snap.pct) != n:
            raise ValueError("特征快照的长度与 bars 不一致（fail-closed）")
        trig_at = self._trigger_index(bars, atr)
        start_idx = 0
        if decision_start is not None:
            times = pd.to_datetime(bars["time"])
            start_idx = int(times.searchsorted(pd.Timestamp(decision_start),
                                               side="left"))
            if start_idx >= n:
                return V2DecisionRun(
                    signals=pd.Series(sig, index=bars.index, dtype="int64"),
                    tables=(), opportunities=(),
                    counts=aggregate_counts(()))
        held_until = -1         # 持仓期间新触发忽略（信号层状态机，照搬 V1）
        forced_zero = -1        # 决策段结束后那一根固定 0（不链式续持）
        tables: list = []
        opportunities: list = []
        for i in range(n):
            if i < start_idx:
                continue        # 起点前不建任何交易状态（P2-02）
            trigs = trig_at.get(i)
            if i <= held_until:
                sig[i] = sig[i - 1] if i > 0 else 0
                if trigs:
                    tables.append(self._decide_timepoint_at(
                        bars, snap, trigs, i, holding=True,
                        fault=i in snap.fault_bars))
                continue
            if i == forced_zero:
                sig[i] = 0      # 第 i+K 根：本段决策的终止 bar，新触发忽略
                if trigs:
                    tables.append(self._decide_timepoint_at(
                        bars, snap, trigs, i, holding=True,
                        fault=i in snap.fault_bars))
                continue
            if not trigs:
                continue
            table = self._decide_timepoint_at(
                bars, snap, trigs, i, holding=False,
                warmup=i < self._warmup_bars,
                fault=i in snap.fault_bars)
            tables.append(table)
            if table.final_decision.startswith("enter_"):
                quote = self._selected_quote(table)
                side = quote.side
                for j in range(i, min(i + self.HORIZON_BARS, n)):
                    sig[j] = side
                held_until = i + self.HORIZON_BARS - 1
                forced_zero = i + self.HORIZON_BARS
                opportunities.append(
                    self._build_opportunity(quote, bars, i, snap))
        counts = aggregate_counts(tables)
        return V2DecisionRun(
            signals=pd.Series(sig, index=bars.index, dtype="int64"),
            tables=tuple(tables), opportunities=tuple(opportunities),
            counts=counts)

    def generate_signals(self, bars: pd.DataFrame, params: dict, *,
                         decision_start=None,
                         feature_provider=None) -> pd.Series:
        """引擎 A 契约的目标仓位序列（`generate_signals_v2().signals`）。"""
        return self.generate_signals_v2(bars, params,
                                        decision_start=decision_start,
                                        feature_provider=feature_provider) \
            .signals

    # ----------------------------------------------------- 决策内部

    def _decide_timepoint_at(self, bars, snap, trigs, i, *, holding,
                             warmup=False, fault=False) -> TimepointTable:
        quotes = [self._build_quote(bars, snap, trig, i, fault=fault)
                  for trig in trigs]
        tp_utc = _bar_time_utc(pd.Timestamp(bars["time"].iloc[i]))
        return decide_timepoint(quotes, tie_order=self._tie_order,
                                holding=holding, warmup=warmup,
                                feature_unavailable=fault,
                                timepoint_utc=tp_utc)

    def _build_quote(self, bars, snap, trig, i, *, fault) -> ActionQuote:
        """一条触发 → 权威 ActionQuote（查询/定价在调用方，适配器只消费）。"""
        sit, act, side = str(trig["situation"]), str(trig["action"]), \
            int(trig["side"])
        in_card = (sit, act) in self._allowed_pairs
        ts = pd.Timestamp(bars["time"].iloc[i])
        tk = self._trade_key(_bar_time_utc(ts), side, act)
        fields = {"trend_sma200": snap.sma[i], "atr_pct_2000": snap.pct[i]}
        feats = {g: (v if v is not None else "na") for g, v in fields.items()}
        common = dict(situation=sit, action=act, side=side, trade_key=tk,
                      catalog_excluded=not in_card,
                      ny_hour=_ny_hour(ts), weekday=int(ts.weekday()))
        if fault and in_card:
            # 运行时必需特征故障：显式行级标记，不查表、不记成缺模型
            # （第六份裁决①）；最终决定行的时点级码由适配器统一记。
            return ActionQuote(candidate_reason="A0_feature_unavailable",
                               **common)
        try:
            est = self._table.lookup(sit, act, feats)
        except KeyError:
            est = None
        cost = self._cost_r.get((sit, act))
        record: dict = {}
        if est is not None:
            record = dict(p_win=float(est.p_win), p_loss=float(est.p_loss),
                          p_time=float(est.p_time), se_win=float(est.se_win),
                          se_loss=float(est.se_loss), r_win=float(est.r_win),
                          r_loss=float(est.r_loss), r_time=float(est.r_time),
                          n_obs=int(est.n),
                          layer=self._lookup_layer(sit, act, feats),
                          prob_version=PROB_VERSION_V2,
                          estimator_version=str(
                              self._model_meta["estimator"]["name"]))
        if est is None:
            reason = "A0_no_model_row"
        elif cost is None:
            reason = "A0_no_cost"       # E4 同规：无成本估计不参与门
        else:
            reason = None
        if reason is not None:
            if cost is not None:
                return ActionQuote(candidate_reason=reason, c_j=cost[0],
                                   cost_source=cost[1], cost_unit="R",
                                   **record, **common)
            return ActionQuote(candidate_reason=reason, **record, **common)
        ev = ev_lower(est, z=float(self._model_meta["estimator"]["lb_z"]))
        return ActionQuote(lower_net=float(ev), c_j=cost[0],
                           cost_source=cost[1], cost_unit="R",
                           **record, **common)

    def _lookup_layer(self, sit, act, feats) -> str:
        """查询的实际回退层（照 lookup 语义从 prob_table 结构推导；照录，
        不固定写 cell——裁决④/T237-3 M1 同款）。"""
        key = (sit, act, tuple(sorted(feats.items())))
        n = self._cells_n.get(key)
        if n is not None and n >= self._min_cell:
            return "cell"
        if (sit, act) in self._parents_set:
            return "parent"
        return "action"

    def _selected_quote(self, table: TimepointTable) -> ActionQuote:
        """最终入场决定 → 被选中的代表候选（side 与机会层的来源）。"""
        sel = table.selected_trade_key
        for r in table.rows:
            if r.trade_key == sel and r.is_alias_representative:
                return r.quote
        for r in table.rows:
            if r.trade_key == sel and r.quote.candidate_reason is None:
                return r.quote
        raise ValueError("入场决定没有可定位的代表候选（fail-closed）")

    def _build_opportunity(self, quote: ActionQuote, bars, i,
                           snap: FeatureSnapshot) -> Opportunity:
        """入场决定 → 决策时已知的机会（第六份裁决②四层表第一层）。

        `decision_utc = trade_key.timepoint_utc`（名字映射已冻结）；
        `day_id` 取信号根 UTC 开盘日；`target_cell` = 查询格（决策时已知，
        无 na——入场只在预热后、特征就绪的时点发生）；只有决策时已知的
        机械失格可记排除（目录外候选不产生入场决定 → exclusion_reason
        恒 null）；实际成交根 `e′` 只进标签层，此处没有落点。
        `opportunity_id` = 规范化 15 字段键的 SHA-256（`opp:tk-v1:`，与
        读端核验同一函数；D127 第一批①）。
        """
        signal_open = _bar_time_utc(pd.Timestamp(bars["time"].iloc[i]))
        tk = quote.trade_key
        feats = {"trend_sma200": _feature_str(snap.sma, i),
                 "atr_pct_2000": _feature_str(snap.pct, i)}
        return Opportunity(
            opportunity_id=opportunity_id_v1(tk),
            day_id=signal_open[:10],
            signal_bar_open_utc=signal_open,
            decision_utc=tk.timepoint_utc,
            symbol=tk.symbol,
            card_version=tk.card_version,
            trade_key=tk,
            situation=quote.situation,
            action=quote.action,
            target_cell={"situation": quote.situation,
                         "action": quote.action,
                         "features": feats},
            entry_kind=tk.entry_kind,
            entry_policy_hash=tk.entry_policy_hash,
            planned=True,
            exclusion_reason=None)

    # ----------------------------------------------------- 触发装配

    def _trigger_index(self, bars, atr) -> dict:
        """bar → [触发]（局面→事件→动作触发，现有代码；不做白名单过滤——
        目录外候选留行旁注，裁决⑤）。"""
        aparams = ActionParams(breakout_atr=self.BREAKOUT_ATR,
                               retest_window_bars=self.RETEST_WINDOW_BARS)
        trig_at: dict = {}
        sym = self.SYMBOLS[0]
        for sit in self.SITUATIONS:
            levels = level_rows_for_situation(
                bars, sit,
                grid_step=(self.LEVEL_GRID or {}).get(sym)
                if sit == "S1" else None,
                approach=self.APPROACH, atr=atr)
            events = find_level_events(bars, levels, situation=sit,
                                       approach=self.APPROACH, atr=atr)
            for t in action_triggers(bars, events, params=aparams,
                                     atr=atr).itertuples(index=False):
                trig_at.setdefault(int(t.bar), []).append(
                    {"situation": str(t.situation), "action": str(t.action),
                     "side": int(t.side)})
        return trig_at

    def _collect_triggers(self, sym, bars, atr) -> pd.DataFrame:
        """fit 侧触发装配（与 V1 的 `_collect_triggers` 同一来源：局面→事件
        →动作触发 + 获准集合过滤 + 特征列；None 特征**保留**，由 fit 排除
        对应行——v2 无 na 格）。"""
        aparams = ActionParams(breakout_atr=self.BREAKOUT_ATR,
                               retest_window_bars=self.RETEST_WINDOW_BARS)
        rows = []
        for sit in self.SITUATIONS:
            levels = level_rows_for_situation(
                bars, sit,
                grid_step=(self.LEVEL_GRID or {}).get(sym)
                if sit == "S1" else None,
                approach=self.APPROACH, atr=atr)
            events = find_level_events(bars, levels, situation=sit,
                                       approach=self.APPROACH, atr=atr)
            trig = action_triggers(bars, events, params=aparams, atr=atr)
            if len(trig):
                rows.append(trig.assign(symbol=sym))
        empty = pd.DataFrame(columns=["situation", "action", "outcome",
                                      "net_r", *self.FEATURES])
        if not rows:
            return empty
        triggers = pd.concat(rows, ignore_index=True)
        allowed = self._allowed_pairs_constant()
        keep = [(str(s), str(a)) in allowed
                for s, a in zip(triggers["situation"], triggers["action"])]
        triggers = triggers[keep].reset_index(drop=True)
        if not len(triggers):
            return empty
        triggers["ny_hour"] = (pd.to_datetime(triggers["time"])
                               .dt.tz_localize("UTC")
                               .dt.tz_convert(NY_TZ)
                               .dt.hour.astype("int64"))
        closes = bars["close"].to_numpy(dtype="float64")
        triggers["close"] = [float(closes[int(b)]) for b in triggers["bar"]]
        sma = trend_sma200(bars).to_numpy()
        pct = atr_pct_2000(atr).to_numpy()
        bars_idx = triggers["bar"].astype(int).to_numpy()
        triggers["trend_sma200"] = [sma[i] for i in bars_idx]
        triggers["atr_pct_2000"] = [pct[i] for i in bars_idx]
        return triggers

    # ----------------------------------------------------- 键与常量

    def _trade_key(self, timepoint_utc: str, side: int, action: str):
        """决策时已知的规则字段 → 权威 `trade_key`（裁决①：未来开盘价与
        成交根 `e′` 没有落点）。"""
        return trade_key(
            symbol=self.SYMBOLS[0],
            card_version=self._require_card_version(),
            timepoint_utc=timepoint_utc,
            side=side,
            entry_kind=self.ENTRY_KIND,
            entry_rule_hash=self._entry_rule_hash(action),
            entry_policy_hash=self.ENTRY_POLICY_HASH,
            atr_ref_bar_time=timepoint_utc,
            sl_rule=self.SL_RULE,
            tp_rule=self.TP_RULE,
            horizon_bars=self.HORIZON_BARS,
            expiry_rule=self.EXPIRY_RULE,
            cancel_rule=self.CANCEL_RULE,
            gap_rule=self.GAP_RULE,
            reentry_rule=self.REENTRY_RULE)

    def _entry_rule_hash(self, action: str) -> str:
        rules = self.ENTRY_RULE_HASH_BY_ACTION or {}
        if action not in rules:
            raise ValueError(
                f"动作 {action!r} 没有入场规则哈希（"
                "ENTRY_RULE_HASH_BY_ACTION 不全）——决策时已知的入场规则"
                "须按动作进键（裁决①，fail-closed）")
        return str(rules[action])

    def _require_key_constants(self, actions: set) -> None:
        """trade_key 的卡级规则字段全数在位（fail-closed，装配时即核）。"""
        missing = [name for name, value in (
            ("CARD_VERSION", self.CARD_VERSION),
            ("ENTRY_POLICY_HASH", self.ENTRY_POLICY_HASH),
            ("SL_RULE", self.SL_RULE),
            ("TP_RULE", self.TP_RULE),
            ("EXPIRY_RULE", self.EXPIRY_RULE),
            ("CANCEL_RULE", self.CANCEL_RULE),
            ("GAP_RULE", self.GAP_RULE),
            ("REENTRY_RULE", self.REENTRY_RULE)) if value is None]
        if missing:
            raise ValueError(
                f"{type(self).__name__} 缺 trade_key 卡级规则常量：{missing}"
                "——决策时已知的规则才进键（裁决①），不得缺省（fail-closed）")
        if self.ENTRY_KIND not in ENTRY_KINDS:
            raise ValueError(
                f"ENTRY_KIND 须为 {ENTRY_KINDS} 之一，收到 "
                f"{self.ENTRY_KIND!r}")
        rules = self.ENTRY_RULE_HASH_BY_ACTION or {}
        lack = sorted(a for a in actions if a not in rules)
        if lack:
            raise ValueError(
                f"ENTRY_RULE_HASH_BY_ACTION 缺动作 {lack} 的入场规则哈希"
                "（fail-closed）")

    # ----------------------------------------------------- 常量校验

    def _require_card_version(self) -> str:
        if not self.CARD_VERSION:
            raise ValueError(
                f"{type(self).__name__}.CARD_VERSION 未设置——卡版本是 "
                "trade_key 与模型身份的一部分（fail-closed）")
        return str(self.CARD_VERSION)

    def _validated_tie_order(self) -> tuple:
        """校验类白名单条目（显式 "局面:动作" 对、动作在 v1 目录内）并返回
        v2 目录的平手序常量（与模型 catalog.tie_order 交叉核对）。"""
        if isinstance(self.ALLOWED_HYPOTHESES, str) \
                or not isinstance(self.ALLOWED_HYPOTHESES, (tuple, list)):
            raise ValueError(
                f"ALLOWED_HYPOTHESES 须为字符串元组，收到 "
                f"{self.ALLOWED_HYPOTHESES!r}")
        for raw in self.ALLOWED_HYPOTHESES:
            s = str(raw)
            sit, _, act = s.partition(":")
            if not sit or not act:
                raise ValueError(
                    f"ALLOWED_HYPOTHESES 条目 {raw!r} 须为 '局面:动作' 形式"
                    "（v2 只认显式对——catalog.allowed 同款）")
            if act not in V2_ALL_ACTIONS:
                raise ValueError(
                    f"ALLOWED_HYPOTHESES 条目 {raw!r} 的动作 {act!r} 不在 "
                    f"v1 目录 {V2_ALL_ACTIONS} 内")
        return V2_ALL_ACTIONS

    def _allowed_pairs_constant(self) -> frozenset:
        pairs = set()
        for raw in self.ALLOWED_HYPOTHESES:
            sit, _, act = str(raw).partition(":")
            pairs.add((sit, act))
        return frozenset(pairs)

    def _default_strategy_sha(self) -> str:
        """类模块源文件的规范化文本哈希（fit 的 strategy_sha 缺省值；显式
        传入 __fit__.strategy_sha 优先）。"""
        file = inspect.getsourcefile(type(self))
        if file is None:
            raise ValueError(
                "fit 需要 __fit__.strategy_sha（无法定位策略类源文件）")
        text = Path(file).read_text(encoding="utf-8")
        normalized = (text.replace("\r\n", "\n").replace("\r", "\n")
                      .encode("utf-8"))
        return hashlib.sha256(normalized).hexdigest()

    # ----------------------------------------------------- 其他校验

    def _require_single_symbol(self) -> None:
        syms = tuple(self.SYMBOLS)
        if len(syms) != 1:
            raise ValueError(
                f"{type(self).__name__}.SYMBOLS={syms!r} 须恰一个品种——"
                "单品种实例绑定（P-07 同款）")

    def _check_exit_rules_consistency(self) -> None:
        cls = type(self)
        derived = ExitRules(stop_loss_atr=cls.SL_ATR,
                            take_profit_atr=cls.TP_ATR,
                            reentry="after_signal_change")
        actual = getattr(self, "exit_rules", None)
        if actual != derived:
            raise ValueError(
                f"{cls.__name__} 实例 exit_rules={actual!r} 与标签 bracket "
                f"推导值 {derived!r} 不一致——标签口径与引擎出场脱节"
                "（P2-01 同款）")


# --------------------------------------------------------------- 工具


def _feature_str(values, i: int) -> str:
    v = values[i]
    if v is None or v == "na":
        raise ValueError(
            "入场时点的特征不可得——预热/故障时点不会产生入场决定"
            "（target_cell 无 na，fail-closed）")
    return str(v)


def _bars_payload_sha(bars: pd.DataFrame) -> str:
    """行情身份哈希（fit 的 data_sha256）：时间与价格列的规范化 JSON。"""
    payload = {c: [str(v) for v in bars[c]]
               for c in ("time", "open", "high", "low", "close")}
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode("utf-8")).hexdigest()
