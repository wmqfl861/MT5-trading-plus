"""首轮协议（裁决三 D/E/G）：8 个名额、冻结的 H1 滚动口径、逐折评估与诊断。

**全部名额都是"既往暴露后的延续开发"**（裁决四）——唐奇安 20/4、20 根均值 2σ
均值回归、状态→策略路由、买入持有在 aee36de 的探索里已在真实历史上跑过。

名额（trial_budget = 8，研究对照也占名额；M15 对照未获准则名额空置）：

| # | 名额 | 角色 |
|---|---|---|
| 1 | route_er035（ER24 阈值 0.35） | 路由首规格 |
| 2 | route_er050（ER24 阈值 0.50） | 唯一允许的改进规格；只在首规格未达标时按预写顺序评估 |
| 3 | trend_only（唐奇安 20/4） | 单族 |
| 4 | range_only（均值回归 20/2σ） | 单族 |
| 5 | no_route（两信号合并） | 预定的无路由对照 |
| 6 | buy_hold | 对照 |
| 7 | hist_mean_baseline（训练段历史均值基准） | 对照（可拟合，逐训练窗） |
| 8 | m15_ma_control | 空置 |

每个名额的评估（evaluate_slot）：
- G0 诊断（run_g0：截断 + 窗口不变性 100 个随机探针 + 500 根连续比对 + 静态扫描）；
- 冻结的 24/6/6 月窗逐折运行 A 层引擎，拼接样本外收益；
- 压力与敏感性（逐折同口径）：点差 ×1.5（正式否决力）、×2（只报告）、每侧 0.1×p90
  额外滑点、信号延迟一根；
- 路由名额另报状态占比、切换率、转移矩阵（只看标签，不看价格）。

开发段标准（裁决三 E；在 runner 里结合对照判定）：拼接滚动样本外扣点差后
净收益 > 0，且相对预定无路由对照的日净夏普差 > 0。正式判决走冻结 V3（由 bt
对正式卡运行），这里的 DSR(N, V₀) 与否决项只是同公式的诊断。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from mt5quant.research.iterate import evaluator
from mt5quant.research.iterate.evaluator import (
    PRESSURE_SCALES,
    SLIPPAGE_SENSITIVITY,
    build_costs,
    scaled,
)
from mt5quant.research.iterate.regime import STATES_ROUTE, occupancy_profile
from mt5quant.research.iterate.strategies import (
    ER_THRESHOLDS,
    UNIFIED_EXITS,
    VOLUME_LOTS,
    DonchianTrend,
    Er24Router,
    HistMeanBaseline,
    NoRouteMerge,
    RangeMeanRevert,
    route_labels,
)
from mt5quant.research.iterate.walkforward import (
    TEST_MONTHS,
    TRAIN_MONTHS,
    fold_slice,
    oos_returns,
    plan_monthly_windows,
    strategy_lookback,
    window_table,
)
from mt5quant.strategies.library.buy_hold import BuyHold
from mt5quant.validation.lookahead import run_g0

PROTOCOL_VERSION = "b2-round1-v1"
TRIAL_BUDGET = 8                      # 裁决三 D
PRIOR_EXPOSURE_N = 74                 # 裁决四：B2 探索暴露增量（37 配置 + 37 敏感性运行）
INITIAL_CAPITAL = 10_000.0            # A 层引擎缺省；预注册草案列为待确认项
G0_PROBES = 100                       # 裁决三 E：窗口探针至少 100 个
VARIANTS = ("x1.5", "x2", "slippage", "delay")
ROUTING_FIRST = "route_er035"
ROUTING_IMPROVEMENT = "route_er050"
NO_ROUTE = "no_route"


@dataclass(frozen=True)
class Slot:
    slot_id: str
    role: str
    strategy_cls: type | None
    params: dict = field(default_factory=dict)
    fitted: bool = False
    enabled: bool = True
    exposed: bool = False
    note: str = ""

    def make(self):
        if self.strategy_cls is None:
            raise ValueError(f"名额 {self.slot_id} 空置，没有策略类")
        return self.strategy_cls()

    def describe(self) -> dict:
        return {"slot_id": self.slot_id, "role": self.role, "params": dict(self.params),
                "fitted": self.fitted, "enabled": self.enabled, "exposed": self.exposed,
                "strategy": getattr(self.strategy_cls, "__name__", None),
                "note": self.note}


SLOTS: tuple[Slot, ...] = (
    Slot("route_er035", "routing", Er24Router, {"er_threshold": ER_THRESHOLDS[0]},
         exposed=True, note="首规格"),
    Slot("route_er050", "routing", Er24Router, {"er_threshold": ER_THRESHOLDS[1]},
         exposed=True, note="唯一允许的改进规格；首规格未达标才评估"),
    Slot("trend_only", "single_family", DonchianTrend, exposed=True),
    Slot("range_only", "single_family", RangeMeanRevert, exposed=True),
    Slot(NO_ROUTE, "control", NoRouteMerge, exposed=True, note="预定的无路由对照"),
    Slot("buy_hold", "control", BuyHold, exposed=True),
    Slot("hist_mean_baseline", "control", HistMeanBaseline, fitted=True,
         note="训练段历史均值基准（逐训练窗拟合）"),
    Slot("m15_ma_control", "reserved", None, enabled=False,
         note="M15 对照未获准则名额空置"),
)
SLOT_BY_ID = {s.slot_id: s for s in SLOTS}


def evaluation_order(*, include_improvement: bool) -> list[Slot]:
    """评估顺序：对照先于路由候选（判定要用对照的日夏普）；改进规格按需。"""
    order = [NO_ROUTE, ROUTING_FIRST]
    if include_improvement:
        order.append(ROUTING_IMPROVEMENT)
    order += ["trend_only", "range_only", "buy_hold", "hist_mean_baseline"]
    out = [SLOT_BY_ID[i] for i in order]
    return out


def trial_identity(slot: Slot, *, strategy_sha: str, data_sha256: str,
                   cost_version: str) -> dict:
    """试次身份（裁决三 D：计入数据、成本、代码和选法指纹）。trial_key 是其哈希。"""
    from mt5quant.research.iterate.ledger import full_hash
    identity = {"protocol": PROTOCOL_VERSION, "slot": slot.slot_id,
                "params": slot.params, "strategy": getattr(slot.strategy_cls, "__name__", None),
                "strategy_sha": strategy_sha, "data_sha256": data_sha256,
                "cost": cost_version, "selection": "fixed-order-v1",
                "windows": [TRAIN_MONTHS, TEST_MONTHS, TEST_MONTHS],
                "exits": [UNIFIED_EXITS.stop_loss_atr, UNIFIED_EXITS.take_profit_atr],
                "volume_lots": VOLUME_LOTS, "initial_capital": INITIAL_CAPITAL}
    return {"identity": identity, "trial_key": full_hash(identity)}


# ---------------------------------------------------------------- 逐折

def _fold(bars: pd.DataFrame, window: dict, slot: Slot, strategy, spec, costs,
          spread_model, symbol: str) -> dict:
    """一折：基础口径 + 四个变体（×1.5 / ×2 / 滑点 / 延迟一根）。"""
    lookback = strategy_lookback(strategy)
    sl = fold_slice(window, lookback)
    sub = bars.iloc[sl]
    runner, model = strategy, None
    if slot.fitted:
        fit_bars = bars.iloc[sl.start:window["t1"]]
        model = strategy.fit({"XAUUSD": fit_bars}, {"XAUUSD": costs}, {},
                             train_end=window["test_start"],
                             purge_bars=int(getattr(strategy, "HORIZON_BARS", 0) or 0))
        runner = strategy.with_model(model)
    base = evaluator.run(spec, sub, costs, slot.params, strategy=runner)
    frame = evaluator.bar_frame(base)
    n_test = window["t2"] - window["t1"]

    def win_trades(tr):
        if not len(tr):
            return tr
        return tr[pd.to_datetime(tr["entry_time"]) >= window["test_start"]]

    out = {"window": window, "frame": frame.iloc[-n_test:], "trades": win_trades(base.trades),
           "model": model, "variants": {}}
    t1_off = window["t1"] - sl.start                      # 预热条数（测试窗之前的 bar）
    for name, cv in (("x1.5", scaled(costs, PRESSURE_SCALES[0])),
                     ("x2", scaled(costs, PRESSURE_SCALES[1])),
                     ("slippage", build_costs(spread_model, symbol,
                                              slippage_fraction=SLIPPAGE_SENSITIVITY))):
        r = evaluator.run(spec, sub, cv, slot.params, strategy=runner)
        out["variants"][name] = {"oos": oos_returns(r, window, t1_off), "trades": win_trades(r.trades)}
    values = np.asarray(runner.generate_signals(sub, slot.params), dtype="int64")
    delayed = np.concatenate((np.zeros(1, dtype="int64"), values[:-1]))
    r = evaluator.run(spec, sub, costs, {}, strategy=evaluator.fixed_signals(delayed, runner.exit_rules))
    out["variants"]["delay"] = {"oos": oos_returns(r, window, t1_off), "trades": win_trades(r.trades)}
    return out


def _variant_summary(oos: np.ndarray, trades: pd.DataFrame) -> dict:
    net = trades["net"].to_numpy(dtype="float64") if len(trades) else np.zeros(0)
    return {"total_return": float(np.sum(oos)) if len(oos) else 0.0,
            "trades": int(len(net)),
            "net_total": float(net.sum()) if len(net) else 0.0,
            "expectancy_per_trade": float(net.mean()) if len(net) else None}


def evaluate_slot(slot: Slot, bars: pd.DataFrame, spec, costs, spread_model, symbol: str,
                  *, probes: int = G0_PROBES) -> dict:
    """一个名额的完整评估（调用方须已 reserve）。只看开发视图；不读留出段、不碰锁箱。"""
    from mt5quant.research.iterate.stats import performance

    t0 = time.perf_counter()
    strategy = slot.make()
    times = pd.to_datetime(bars["time"])
    windows = plan_monthly_windows(times)
    if not windows:
        raise ValueError("开发视图不足以构成 24/6 的训练/测试窗")
    g0_runner = strategy
    if slot.fitted:     # G0 只验信号计算：基准用首个训练窗拟合后冻结
        first = windows[0]
        fit_bars = bars.iloc[fold_slice(first, strategy_lookback(strategy)).start:first["t1"]]
        g0_runner = strategy.with_model(strategy.fit(
            {"XAUUSD": fit_bars}, {"XAUUSD": costs}, {}, train_end=first["test_start"],
            purge_bars=int(getattr(strategy, "HORIZON_BARS", 0) or 0)))
    g0 = run_g0(g0_runner, bars, slot.params, probes=probes, card_id=slot.slot_id)
    t_g0 = time.perf_counter() - t0

    folds = [_fold(bars, w, slot, strategy, spec, costs, spread_model, symbol) for w in windows]
    stitched = pd.concat([f["frame"] for f in folds], ignore_index=True)
    stitched["equity"] = 1.0 + np.cumsum(stitched["ret"].to_numpy())
    trades = _concat_trades([f["trades"] for f in folds])
    out = {"slot": slot.describe(), "g0": g0,
           "oos": performance(stitched, trades=trades),
           "pressure": {name: _variant_summary(
               np.concatenate([f["variants"][name]["oos"] for f in folds]),
               _concat_trades([f["variants"][name]["trades"] for f in folds]))
               for name in VARIANTS},
           "windows": window_table(windows),
           "folds": [{"test_start": w["test_start"].isoformat(),
                      "test_end": w["test_end"].isoformat(),
                      "oos_return": float(f["frame"]["ret"].sum()),
                      "trades": int(len(f["trades"])),
                      "spread_cost": float(f["frame"]["spread_cost"].sum()),
                      **({"model": f["model"]} if f["model"] is not None else {})}
                     for w, f in zip(windows, folds)],
           "pure_long": bool(len(trades) == 0 or (trades["side"] == "long").all()),
           "oos_series": stitched[["time", "ret"]],
           "timings": {"g0_s": round(t_g0, 3),
                       "folds_s": round(time.perf_counter() - t0 - t_g0, 3)}}
    if slot.role == "routing":
        labels = pd.Series(route_labels(bars, float(slot.params["er_threshold"])), index=bars.index)
        out["state_profile"] = occupancy_profile(labels, STATES_ROUTE)
    return out


def _concat_trades(parts: list) -> pd.DataFrame:
    parts = [p for p in parts if p is not None and len(p)]
    if not parts:
        return pd.DataFrame(columns=["side", "net", "bars_held"])
    return pd.concat(parts, ignore_index=True)
