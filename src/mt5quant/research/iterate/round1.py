"""首轮协议（裁决三 D/E/G；裁决五；裁决六）：8 个名额、冻结的 H1 滚动口径、逐折评估与诊断。

**全部名额都是"既往暴露后的延续开发"**（裁决四）——唐奇安 20/4、20 根均值 2σ
均值回归、状态→策略路由、买入持有在 aee36de 的探索里已在真实历史上跑过。

名额（trial_budget = 8，研究对照也占名额；M15 对照未获准则名额空置）：

| # | 名额 | 角色 |
|---|---|---|
| 1 | route_er035（ER24 阈值 0.35） | 路由首规格 |
| 2 | route_er050（ER24 阈值 0.50） | 唯一允许的改进规格；只在首规格未达标时按预写顺序评估 |
| 3 | trend_only（唐奇安 20/4，有限窗定义） | 单族 |
| 4 | range_only（均值回归 20/2σ，有限窗定义） | 单族 |
| 5 | no_route（两信号合并） | 预定的无路由对照 |
| 6 | buy_hold | 对照（恒多、无 SL/TP；试次身份按它自己的出场规则填） |
| 7 | hist_mean_baseline（训练窗完整月收益的算术均值基准） | 对照（可拟合，逐折在完整训练窗拟合） |
| 8 | m15_ma_control | 空置 |

每个名额的评估（evaluate_slot）：
- G0（run_g0：截断 + 窗口不变性 100 个随机探针（种子 = 名额号的 crc32，固定规则）+ 500 根
  连续比对 + 静态扫描）。**编排器自己的 G0 不是正式 G0 的预演**（正式 bt gate 用正式卡号的
  种子；评审 TS3）：它只是开发段上的诊断；封存与"要不要评估改进规格"都把它的通过当必要
  条件（评审 TR1、裁决六 B1），正式 V3 的 G0 另有否决力；
- 冻结的 24/6/6 月窗逐折运行 A 层引擎，拼接样本外收益（两种口径都拼：B2 口径
  = 权益变动 ÷ 初始资金，是开发判定用的"固定手数的开发比较口径"；G3 口径 = 权益
  百分比变化，与正式 run_g3 / bt 的拼接是同一个 pandas 调用，标 V3 的诊断只用它）。
  2017-01 → 2023-10-24 的开发段上最多 **9 折**（测试窗 2019-01、2019-07、…、2023-01 起，
  最后一个 [2023-01, 2023-07)）；2023-07 → 2023-10-24 的残段不在任何测试窗里（裁决六 B2
  接受）——折数由 plan_monthly_windows 按实际 bar 数出，不写死。折内若有已知数据缺口，按
  缺口分段运行（信号、ATR、跨界收益都在缺口处复位，见 walkforward.fold_runs）；
- 压力与敏感性（逐折同口径）：点差 ×1.5（正式否决力）、×2（只报告）、每侧 0.1×p90
  额外滑点、信号延迟一根；
- 路由名额另报状态占比、切换率、转移矩阵（只看标签，不看价格）。

开发段标准（裁决三 E；在 runner 里结合对照判定）：拼接滚动样本外扣点差后
净收益 > 0，且相对预定无路由对照的日净夏普差 > 0，且本名额与对照的 G0 都通过。正式判决走
冻结 V3（由 bt 对正式卡运行），这里的 DSR(N, V₀) 与否决项只是同公式的诊断。

行数说明（D71）：本模块超过 300 行——名额表、试次身份、按缺口分段的逐折运行（五种口径各一段）、
G0 覆盖、逐折记录与汇总都在一个文件里；它们共同定义"一个名额的评估是什么"，拆开会让评估口径散在多处。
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
    fit_slice,
    fold_runs,
    fold_slice,
    plan_monthly_windows,
    run_lookback,
    window_table,
)
from mt5quant.strategies.library.buy_hold import BuyHold
from mt5quant.validation.lookahead import draw_probe_positions, g0_seed, run_g0

PROTOCOL_VERSION = "b2-round1-v3"
TRIAL_BUDGET = 8                      # 裁决三 D
PRIOR_EXPOSURE_N = 74                 # 裁决四：B2 探索暴露增量（37 配置 + 37 敏感性运行）
PRIOR_EXPOSURE_CONSERVATIVE_N = 296   # 保守口径：同一批 74 行的行内 3 个成本敏感性口径（中位点差、
                                      # 每侧 0.1×p90 滑点、点差 ×1.5——按既往暴露披露）各算一次；
                                      # 本轮的 ×2 是本轮的压力档，不在旧行内口径里。与 74 并列报告，
                                      # 不相加（裁决五）
INITIAL_CAPITAL = 10_000.0            # A 层引擎缺省；预注册草案列为待确认项
G0_PROBES = 100                       # 裁决三 E / 六 B1：窗口探针至少 100 个有效探针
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
    Slot("trend_only", "single_family", DonchianTrend, exposed=True,
         note="唐奇安 20/4，有限窗定义（裁决六 B1）"),
    Slot("range_only", "single_family", RangeMeanRevert, exposed=True,
         note="均值回归 20/2σ，有限窗定义（96 根）"),
    Slot(NO_ROUTE, "control", NoRouteMerge, exposed=True, note="预定的无路由对照"),
    Slot("buy_hold", "control", BuyHold, exposed=True, note="恒多、无 SL/TP"),
    Slot("hist_mean_baseline", "control", HistMeanBaseline, fitted=True,
         note="训练窗完整月收益算术均值基准（逐折在完整 24 个月训练窗拟合）"),
    Slot("m15_ma_control", "reserved", None, enabled=False,
         note="M15 对照未获准则名额空置"),
)
SLOT_BY_ID = {s.slot_id: s for s in SLOTS}
EVALUABLE_SLOTS = tuple(s.slot_id for s in SLOTS if s.enabled)   # 7 个可评估名额


def evaluation_order(*, include_improvement: bool) -> list[Slot]:
    """评估顺序：对照先于路由候选（判定要用对照的日夏普）；改进规格按需。"""
    order = [NO_ROUTE, ROUTING_FIRST]
    if include_improvement:
        order.append(ROUTING_IMPROVEMENT)
    order += ["trend_only", "range_only", "buy_hold", "hist_mean_baseline"]
    out = [SLOT_BY_ID[i] for i in order]
    return out


def slot_exits(slot: Slot) -> list:
    """名额的出场规则（SL/TP 的 ATR 倍数）——按策略类**实际**的 exit_rules 填：买入持有
    恒多、无 SL/TP（[None, None]），其余统一 2×ATR / 3×ATR（裁决六 A8）。"""
    rules = getattr(slot.strategy_cls, "exit_rules", None)
    return [getattr(rules, "stop_loss_atr", None), getattr(rules, "take_profit_atr", None)]


def trial_identity(slot: Slot, *, strategy_sha: str, data_sha256: str,
                   cost_version: str) -> dict:
    """试次身份（裁决三 D：计入数据、成本、代码和选法指纹）。trial_key 是其哈希。"""
    from mt5quant.research.iterate.ledger import full_hash
    identity = {"protocol": PROTOCOL_VERSION, "slot": slot.slot_id,
                "params": slot.params, "strategy": getattr(slot.strategy_cls, "__name__", None),
                "strategy_sha": strategy_sha, "data_sha256": data_sha256,
                "cost": cost_version, "selection": "fixed-order-v1",
                "windows": [TRAIN_MONTHS, TEST_MONTHS, TEST_MONTHS],
                "exits": slot_exits(slot),
                "volume_lots": VOLUME_LOTS, "initial_capital": INITIAL_CAPITAL}
    return {"identity": identity, "trial_key": full_hash(identity)}


# ---------------------------------------------------------------- 逐折

def _concat(parts: list) -> pd.DataFrame:
    parts = [p for p in parts if p is not None and len(p)]
    if not parts:
        return pd.DataFrame(columns=["side", "net", "bars_held"])
    return pd.concat(parts, ignore_index=True)


def _fold(bars: pd.DataFrame, window: dict, slot: Slot, strategy, spec, costs,
          spread_model, symbol: str, known_gaps=()) -> dict:
    """一折：基础口径 + 四个变体（×1.5 / ×2 / 滑点 / 延迟一根），每种口径都按已知缺口分段
    运行后拼接。两种收益口径都返回：oos（G3，权益百分比变化）与 oos_b2（权益变动 ÷ 初始资金）。
    成交两套：trades = 测试窗内入场；trades_open = 测试窗内仍持仓（含预热段入场的）。"""
    lookback = run_lookback(strategy)
    runner, model = strategy, None
    if slot.fitted:
        model = strategy.fit({"XAUUSD": fit_slice(bars, window)}, {"XAUUSD": costs}, {},
                             train_end=window["test_start"],
                             purge_bars=int(getattr(strategy, "HORIZON_BARS", 0) or 0))
        runner = strategy.with_model(model)
    sl = fold_slice(window, lookback)
    values_full = np.asarray(runner.generate_signals(bars, slot.params), dtype="int64")

    def runs(cv, *, values=None, shift=0):
        return fold_runs(bars, window, runner, spec, cv, lookback=lookback, known_gaps=known_gaps,
                         values=values, shift=shift, params=slot.params)

    def stitch(segs: list[dict]) -> dict:
        return {"oos": np.concatenate([s["oos"] for s in segs]) if segs else np.zeros(0),
                "oos_b2": np.concatenate([s["oos_b2"] for s in segs]) if segs else np.zeros(0),
                "frame": (pd.concat([s["frame"] for s in segs], ignore_index=True) if segs
                          else pd.DataFrame()),
                "trades": _concat([s["trades"] for s in segs]),
                "trades_open": _concat([s["trades_open"] for s in segs])}

    base_segs = runs(costs)
    base = stitch(base_segs)
    assert len(base["oos"]) == window["t2"] - window["t1"] == len(base["frame"])
    out = {"window": window, "frame": base["frame"], "trades": base["trades"],
           "trades_open": base["trades_open"], "model": model, "oos": base["oos"],
           "oos_b2": base["frame"]["ret"].to_numpy(dtype="float64"), "variants": {},
           "segments": [dict(s["segment"]) for s in base_segs]}
    for name, cv in (("x1.5", scaled(costs, PRESSURE_SCALES[0])),
                     ("x2", scaled(costs, PRESSURE_SCALES[1])),
                     ("slippage", build_costs(spread_model, symbol,       # 内部先去薄桶
                                              slippage_fraction=SLIPPAGE_SENSITIVITY))):
        v = stitch(runs(cv))
        out["variants"][name] = {"oos": v["oos"], "oos_b2": v["oos_b2"], "trades": v["trades"]}
    d = stitch(runs(costs, values=values_full, shift=1))
    out["variants"]["delay"] = {"oos": d["oos"], "oos_b2": d["oos_b2"], "trades": d["trades"]}
    return out


def _variant_summary(variant: dict) -> dict:
    net = variant["trades"]["net"].to_numpy(dtype="float64") if len(variant["trades"]) else np.zeros(0)
    return {"total_return": float(np.sum(variant["oos"])) if len(variant["oos"]) else 0.0,
            "total_return_b2": float(np.sum(variant["oos_b2"])) if len(variant["oos_b2"]) else 0.0,
            "trades": int(len(net)),
            "net_total": float(net.sum()) if len(net) else 0.0,
            "expectancy_per_trade": float(net.mean()) if len(net) else None}


def g0_coverage(bars: pd.DataFrame, slot: Slot, probes: int) -> dict:
    """G0 的抽样规则与实际覆盖（评审 TS3 / 裁决六 B1）：种子 = 名额号的 crc32（g0_seed，固定规则，
    不换种子求过），探针在 [lookback−1, n−1] 上抽 probes 个（去重），另加末 500 根连续比对。
    编排器自己的 G0 不是正式 G0 的预演——正式 bt gate 用正式卡号的种子。"""
    lookback = int(getattr(slot.make().required_data, "lookback_bars", 0) or 0)
    n = int(len(bars))
    seed = g0_seed(slot.slot_id)
    drawn = draw_probe_positions(max(lookback, 1) - 1, n - 1, probes, seed)
    return {"seed_rule": "crc32(slot_id) via validation.lookahead.g0_seed（固定，不换种子）",
            "seed": int(seed), "probes_requested": int(probes), "probes_effective": len(drawn),
            "lookback_bars": lookback, "sweep_span": 500,
            "note": "编排器自己的 G0 只是开发段诊断，不是正式 bt gate 的预演（正式用正式卡号的种子）"}


def probe_positions_topped_up(lo: int, hi: int, probes: int, seed: int) -> tuple[list[int], list[int]]:
    """正式 ``draw_probe_positions`` 的补足规则（第四轮评审 S1；主仓 T238 将采用同一条）：有放回抽
    probes 个会去重——值域不够密时有效探针可能少于 probes（按固定规则 no_route 的名额号种子在开发
    段长度下恰好 99 个）。这里沿**同一条随机流**继续抽，直到凑满 probes 个不同位置：原抽到的位置
    一个不少，只有多补的；补的位置记下来，供调用方对这些位置补做截窗重算比对。值域整个不足 probes
    个位置时补不满，如实返回（调用方标 shortfall），不静默。"""
    import numpy as np
    if probes < 1 or hi < lo:
        raise ValueError(f"探针值域非法：[{lo}, {hi}]，probes={probes}")
    rng = np.random.default_rng(seed)
    positions: list[int] = []
    seen: set[int] = set()
    for x in rng.integers(lo, hi + 1, size=int(probes)):
        p = int(x)
        if p not in seen:
            seen.add(p)
            positions.append(p)
    topped: list[int] = []
    reachable = min(int(probes), hi - lo + 1)          # 值域只有 hi−lo+1 个位置：补到它就再也抽不到新的
    while len(seen) < reachable:
        p = int(rng.integers(lo, hi + 1, size=1)[0])
        if p not in seen:
            seen.add(p)
            positions.append(p)
            topped.append(p)
    return positions, topped


def complete_g0_coverage(g0: dict, strategy, bars: pd.DataFrame, slot: Slot, params: dict,
                         *, probes: int) -> None:
    """把 G0 的窗口不变性补足到 probes 个**不同**位置（第四轮评审 S1）：``run_g0`` 抽 probes 个
    会去重，有效探针可能只有 99 个（按固定规则 no_route 的名额号种子在开发段长度下正是如此）。
    预注册写的是"≥ 100 个有效窗口探针"，代码就做到：沿同一条随机流补足，补到的位置逐一做截窗
    重算比对（与 run_g0 的窗口不变性同一判据），违规记进 window_violations、任何违规即失败；
    coverage 记 probes_requested / probes_effective / topped_up_positions / topped_up_checked /
    shortfall，shortfall = 值域整个不足 probes 个位置（如实标出，不静默）。"""
    from mt5quant.validation.lookahead import check_window_invariance_sweep  # noqa: F401（与 run_g0 同判据的说明）
    lookback = max(int(getattr(strategy.required_data, "lookback_bars", 0) or 0), 1)
    n = int(len(bars))
    lo, hi = lookback - 1, n - 1
    seed = g0_seed(slot.slot_id)
    cov = dict(g0.get("coverage") or g0_coverage(bars, slot, probes))
    if hi - lo + 1 < probes:                       # 值域整个不够：补不满，如实标出
        cov["probes_requested"], cov["probes_effective"] = int(probes), max(0, hi - lo + 1)
        cov["shortfall"] = True
        cov["topped_up_positions"], cov["topped_up_checked"] = [], 0
        cov["shortfall_note"] = (f"值域只有 {hi - lo + 1} 个位置 < probes={probes}："
                                 "有效探针不足是数据长度所致，已如实标出")
        g0["coverage"] = cov
        return
    positions, topped = probe_positions_topped_up(lo, hi, probes, seed)
    checked = 0
    full = None
    for t in topped:
        window = bars.iloc[t - lookback + 1: t + 1]
        tail = strategy.generate_signals(window, params).to_numpy()
        if full is None:
            full = strategy.generate_signals(bars, params).to_numpy()
        if len(tail) == 0 or not np.isclose(float(tail[-1]), float(full[t]), rtol=1e-8, atol=1e-8):
            g0.setdefault("window_violations", []).append(t)
        checked += 1
    if g0.get("window_violations"):
        g0["passed"] = False
    cov["probes_requested"], cov["probes_effective"] = int(probes), len(positions)
    cov["topped_up_positions"], cov["topped_up_checked"] = topped, checked
    cov["shortfall"] = False
    cov["note"] = cov.get("note", "") + ("；有效探针已沿同一条随机流补足到 probes 个（第四轮评审 S1），"
                                         "补到的位置逐一做了截窗重算比对")
    g0["coverage"] = cov


def evaluate_slot(slot: Slot, bars: pd.DataFrame, spec, costs, spread_model, symbol: str,
                  *, probes: int = G0_PROBES, known_gaps=()) -> dict:
    """一个名额的完整评估（调用方须已 reserve）。只看开发视图；不读留出段、不碰锁箱。
    spread_model 须是 load_spread_model 的原始模型：成本装配（build_costs）会先去薄桶。
    known_gaps：开发视图 meta 里的已知数据缺口 [(start, end), …]（折内分段复位）。"""
    from mt5quant.backtest.report import observed_bars_per_year
    from mt5quant.research.iterate.stats import cost_components, g3_summary, performance

    t0 = time.perf_counter()
    strategy = slot.make()
    times = pd.to_datetime(bars["time"])
    windows = plan_monthly_windows(times)
    if not windows:
        raise ValueError("开发视图不足以构成 24/6 的训练/测试窗")
    g0_runner = strategy
    if slot.fitted:     # G0 只验信号计算：基准用首个训练窗拟合后冻结
        first = windows[0]
        g0_runner = strategy.with_model(strategy.fit(
            {"XAUUSD": fit_slice(bars, first)}, {"XAUUSD": costs}, {},
            train_end=first["test_start"],
            purge_bars=int(getattr(strategy, "HORIZON_BARS", 0) or 0)))
    g0 = run_g0(g0_runner, bars, slot.params, probes=probes, card_id=slot.slot_id)
    complete_g0_coverage(g0, g0_runner, bars, slot, slot.params, probes=probes)   # 第四轮评审 S1
    t_g0 = time.perf_counter() - t0

    folds = [_fold(bars, w, slot, strategy, spec, costs, spread_model, symbol, known_gaps)
             for w in windows]
    stitched = pd.concat([f["frame"] for f in folds], ignore_index=True)
    stitched["equity"] = 1.0 + np.cumsum(stitched["ret"].to_numpy())
    g3_ret = np.concatenate([f["oos"] for f in folds])
    assert len(g3_ret) == len(stitched)
    trades = _concat([f["trades"] for f in folds])
    trades_open = _concat([f["trades_open"] for f in folds])
    bpy = observed_bars_per_year(times) or 0.0
    fold_rows = []
    for w, f in zip(windows, folds):
        test_start, test_end = pd.Timestamp(w["test_start"]), pd.Timestamp(w["test_end"])
        gaps_here = [g for g in known_gaps
                     if pd.Timestamp(g[0]) < test_end and pd.Timestamp(g[1]) > test_start]
        row = {"test_start": w["test_start"].isoformat(),
               "test_end": w["test_end"].isoformat(),
               "oos_return": float(f["frame"]["ret"].sum()),
               "oos_return_g3": float(np.prod(1.0 + f["oos"]) - 1.0),
               "trades": int(len(f["trades"])), "trades_open_in_test": int(len(f["trades_open"])),
               "spread_cost": float(f["frame"]["spread_cost"].sum()),
               "segments": int(len(f["segments"])),
               "post_gap_segments": int(sum(1 for s in f["segments"] if s["post_gap"])),
               "gaps_in_window": [[pd.Timestamp(g[0]).isoformat(), pd.Timestamp(g[1]).isoformat()]
                                  for g in gaps_here],
               **({"model": f["model"]} if f["model"] is not None else {})}
        if slot.slot_id == "buy_hold" and row["trades"] == 0 and row["trades_open_in_test"]:
            row["trade_count_note"] = ("买入持有在预热段入场、持有到折末：按'测试窗内入场'计 0 笔，"
                                       "按'测试窗内仍持仓'计 1 笔（评审 TS1）")
        fold_rows.append(row)
    perf = performance(stitched, trades=trades)
    perf["trades_open_in_test"] = int(len(trades_open))
    perf.update(cost_components(trades_open, prefix="open_"))
    out = {"slot": slot.describe(), "g0": g0,
           "oos": perf,
           "oos_g3": g3_summary(g3_ret, bpy),
           "n_folds": int(len(folds)),
           "pressure": {name: _variant_summary({
               "oos": np.concatenate([f["variants"][name]["oos"] for f in folds]),
               "oos_b2": np.concatenate([f["variants"][name]["oos_b2"] for f in folds]),
               "trades": _concat([f["variants"][name]["trades"] for f in folds])})
               for name in VARIANTS},
           "windows": window_table(windows),
           "folds": fold_rows,
           "segments_total": int(sum(len(f["segments"]) for f in folds)),
           # 纯多头 = 实际有成交且全部为多头（裁决六 A8：零成交不能标成 pure_long）
           "pure_long": bool(len(trades) > 0 and (trades["side"] == "long").all()),
           "oos_series": stitched[["time", "ret"]],                    # B2 口径
           "oos_series_g3": pd.DataFrame({"time": stitched["time"].to_numpy(),
                                          "ret": g3_ret}),             # G3 口径
           "timings": {"g0_s": round(t_g0, 3),
                       "folds_s": round(time.perf_counter() - t0 - t_g0, 3)}}
    if slot.role == "routing":
        labels = pd.Series(route_labels(bars, float(slot.params["er_threshold"])), index=bars.index)
        out["state_profile"] = occupancy_profile(labels, STATES_ROUTE)
    return out


def _concat_trades(parts: list) -> pd.DataFrame:
    return _concat(parts)
