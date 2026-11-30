"""B2 迭代线：一轮的编排（单进程；只读隔离研究库；写试次台账与汇总 JSON）。

一轮 = 固定的试次计划（看结果之前定死）：
- 单一策略一直跑：策略库每个配置各一条（含基线 ma_cross(5,15) 与买入持有参照）；
- 状态 → 策略：S1/S2/S3 三个四/三状态模型 × 三条选择规则，S0 单一状态 × 两条
  滚动选择规则（对照：不分状态、只在训练窗上挑策略）。
每个试次在 OOS 跨度（首个测试窗起点 → 开发段终点）上从空仓起步连续模拟，
成本口径 p90 点差；敏感性（median 点差 / 加滑点 / 点差 ×1.5）嵌在同一行里。

顺序纪律：打开台账 → 读开发段（不读留出段）→ **先写 observed_in_sample 记录**
→ 再算任何绩效数字。预算：trial 行数 ≤ max_trials，超出即拒绝。
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from mt5data.sessions import load_session_policy
from mt5quant.backtest.report import data_sha256
from mt5quant.costs.spread import BUCKET_TZ, SAMPLINGS, SpreadModel, SpreadStat
from mt5quant.research.iterate.data import (
    holdout_start_of, load_segments, qualified_start, resolve_bound)
from mt5quant.research.iterate.evaluator import (EVALUATOR_VERSION, entry_mask,
                                                 spread_table)
from mt5quant.research.iterate.features import compute_features
from mt5quant.research.iterate.ledger import TrialLedger, canonical_json, config_hash
from mt5quant.research.iterate.library import STRATEGY_LIBRARY, build_series
from mt5quant.research.iterate.regime import RULE_REGIMES, regime_diagnostics
from mt5quant.research.iterate.stats import bars_per_year, multiple_testing, performance
from mt5quant.research.iterate.walkforward import (STATIC_MAP_KEYS,
                                                   plan_yearly_windows,
                                                   restricted_sims, run_strategy,
                                                   walk_forward)

ROUND_ID = "b2-iter1"
OBSERVED_METRICS = ["oos_total_return", "oos_ann_return", "oos_sharpe",
                    "oos_max_drawdown", "oos_yearly_returns", "turnover",
                    "spread_cost_total", "trade_count", "win_rate",
                    "sensitivity_median_slippage_x1.5", "regime_diagnostics",
                    "walk_forward_selections"]
# 试次计划：(状态模型名, 选择规则)。S0 没有静态映射（只有一个状态）。
POLICY_PLAN = (
    ("S1_adx_ma", ("static_map", "best_sharpe", "stable_sharpe")),
    ("S2_vr_spike", ("static_map", "best_sharpe", "stable_sharpe")),
    ("S3_ma_slope", ("static_map", "best_sharpe", "stable_sharpe")),
    ("S0_none", ("best_sharpe", "stable_sharpe")),
)
SENSITIVITIES = (("median_spread", {"stat": "median"}),
                 ("slippage_0.1x_p90", {"slippage_fraction": 0.1}),
                 ("spread_x1.5", {"spread_scale": 1.5}))


@dataclass(frozen=True)
class CostSetup:
    spread_p90: np.ndarray
    spread_median: np.ndarray
    entry_ok: np.ndarray
    atr14: np.ndarray
    risk_frac: float
    max_leverage: float

    def describe(self) -> dict:
        return {"components": ["spread_only"], "spread_stat": "p90",
                "swap": "none", "commission": "none",
                "slippage": "sensitivity_only_0.1x_p90_per_leg",
                "risk_frac": self.risk_frac, "max_leverage": self.max_leverage,
                "entry_ban_bars": int((~self.entry_ok).sum())}


def load_spread_model(path: str, symbol: str) -> tuple[SpreadModel, str]:
    """读研究库 costs/spread_model.json（v2 缓存封装）→ (SpreadModel, model_sha256)。

    核对 model_sha256 == 规范化 JSON(model) 的 sha256（与 scripts/run_backtest.py
    的 canonical_json_sha256 同算法），口径须为 relative + bar_open_m1 + 纽约分桶。
    """
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    payload = doc["model"]
    sha = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    if sha != doc["model_sha256"]:
        raise ValueError("点差缓存的 model_sha256 与模型内容不一致——拒绝使用")
    if (payload.get("mode") != "relative" or payload.get("bucket_tz") != BUCKET_TZ
            or payload.get("sampling") != "bar_open_m1"):
        raise ValueError("点差缓存口径不是 relative/bar_open_m1/纽约分桶——拒绝使用")
    if payload.get("sampling") not in SAMPLINGS:
        raise ValueError("点差缓存 sampling 非法")
    per = {s: {int(h): SpreadStat(**st) for h, st in hours.items()}
           for s, hours in payload["per_symbol"].items()}
    if symbol not in per:
        raise ValueError(f"{symbol} 不在点差缓存中")
    model = SpreadModel(per, {s: float(v) for s, v in payload["overall_median"].items()},
                        mode=payload["mode"], sampling=payload["sampling"])
    return model, doc["model_sha256"]


def alt_runs(make_run):
    """{敏感性名: 无参函数}——每个函数用对应的成本口径把同一个试次重跑一次。"""
    out = {}
    for name, kw in SENSITIVITIES:
        def fn(kw=kw):
            return make_run(**kw)
        out[name] = fn
    return out


def _code_version(git: dict) -> dict:
    return {"branch": git.get("branch"), "commit": git.get("commit"),
            "dirty": bool(git.get("dirty"))}


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    return obj


def run_round(*, data_root: str, ledger_path: str, sessions_path: str,
              git: dict, who: str, symbol: str = "XAUUSD", timeframe: str = "H1",
              holdout_years: int = 2, train_years: int = 3,
              risk_frac: float = 0.005, max_leverage: float = 1.0,
              max_trials: int = 200, out_path: str | None = None,
              log=print, variant: str = "main") -> dict:
    ledger = TrialLedger(ledger_path, max_trials=max_trials)
    cutoff, sources = resolve_bound(data_root, symbol, timeframe)
    holdout_start = holdout_start_of(cutoff, holdout_years)
    segs = load_segments(data_root, symbol, timeframe, holdout_years=holdout_years)
    raw = segs.dev
    q_start, q_info = qualified_start(pd.to_datetime(raw["time"]))
    bars = raw[pd.to_datetime(raw["time"]) >= q_start].reset_index(drop=True)
    times = pd.to_datetime(bars["time"])
    dev_sha = data_sha256(bars)
    ledger.append_observed_in_sample(
        who=who, version=_code_version(git), symbol=symbol,
        segment=f"dev [{times.iloc[0].isoformat()} → {holdout_start.isoformat()})",
        metrics=OBSERVED_METRICS,
        note=f"{ROUND_ID}/{variant}：开发段内的滚动样本外结果一律视为样本内；留出段与"
             f"锁箱段未读；开发段 {q_info['excluded_years']} 年 bar 数不足 H1 资格、已剔除；"
             f"名义敞口上限 {max_leverage} 倍")

    feats = compute_features(bars)
    policy = load_session_policy(sessions_path)
    spread_model, model_sha = load_spread_model(
        os.path.join(data_root, "costs", "spread_model.json"), symbol)
    cost = CostSetup(
        spread_p90=spread_table(bars, spread_model, symbol, stat="p90"),
        spread_median=spread_table(bars, spread_model, symbol, stat="median"),
        entry_ok=entry_mask(bars, symbol, policy, spread_model),
        atr14=feats["atr14"].to_numpy(), risk_frac=risk_frac,
        max_leverage=max_leverage)
    cost_desc = {**cost.describe(), "spread_model_sha256": model_sha,
                 "missing_hours_ny": list(spread_model.missing_hours(
                     symbol, min_days_per_hour=policy.min_days_per_hour))}
    log(f"开发段（H1 资格起点 {q_start.date()}）{len(bars)} 根 "
        f"[{times.iloc[0]} → {times.iloc[-1]}]；逐年 {q_info['bars_per_year']}；"
        f"禁入 bar {cost_desc['entry_ban_bars']}")

    regimes = {R().name: R() for R in RULE_REGIMES}
    labels_by, regime_info = {}, {}
    for name, model in regimes.items():
        model.fit(bars, feats, train_end=None)
        labels_by[name] = model.labels(bars, feats)
        regime_info[name] = {"model": model.describe(), "diagnostics": regime_diagnostics(
            labels_by[name], model.states, bars)}
        occ = regime_info[name]["diagnostics"]["occupancy"]
        log(f"状态 {name}：" + " ".join(f"{k}={v:.1%}" for k, v in occ.items()))

    series = {c.key: (c, build_series(c, bars)) for c in STRATEGY_LIBRARY}
    selectable = {k: v for k, v in series.items() if v[0].selectable}
    windows = plan_yearly_windows(times, train_years=train_years)
    oos_slice = slice(windows[0]["t1"], len(bars))
    bpy = bars_per_year(times.to_numpy()[oos_slice])
    window_desc = [{"year": w["year"],
                    "train": [w["train_start"].isoformat(), w["test_start"].isoformat()],
                    "test": [w["test_start"].isoformat(), w["test_end"].isoformat()],
                    "train_bars": w["t1"] - w["t0"], "test_bars": w["t2"] - w["t1"]}
                   for w in windows]
    common = {"round_id": ROUND_ID, "variant": variant, "symbol": symbol,
              "timeframe": timeframe,
              "evaluator_version": EVALUATOR_VERSION, "cost": cost_desc,
              "train_years": train_years, "windows": window_desc,
              "oos_span": [times.iloc[oos_slice.start].isoformat(),
                           times.iloc[-1].isoformat()],
              "dev_data_sha256": dev_sha, "dev_rows": int(len(bars)),
              "dev_start_effective": times.iloc[0].isoformat(),
              "data_qualification": q_info,
              "all_dev_numbers_are_in_sample": True}
    oos_returns: dict[str, np.ndarray] = {}
    rows: list[dict] = []
    wf_by: dict[str, dict] = {}

    def record(trial_id, role, config, res, alts, extra=None) -> None:
        perf = performance(res, bpy=bpy)
        sens = {name: performance(fn(), bpy=bpy) for name, fn in alts.items()}
        row = ledger.append({"kind": "trial", "trial_id": trial_id, "role": role,
                             "config": config, "config_hash": config_hash(config),
                             **common, **(extra or {}), "metrics": perf,
                             "sensitivity": sens})
        oos_returns[trial_id] = np.asarray(res.ret, dtype="float64")
        rows.append(row)
        log(f"  {trial_id:<48} 净值 {perf['total_return']:+.3f} 夏普 "
            f"{(perf['sharpe'] if perf['sharpe'] is not None else float('nan')):+.2f} "
            f"回撤 {perf['max_drawdown']:+.3f} 成本 {perf['spread_cost_total']:.4f} "
            f"笔数 {perf['trades']}")

    log("单一策略一直跑：")
    for cfg in STRATEGY_LIBRARY:
        _, ser = series[cfg.key]
        res = run_strategy(cfg, ser, bars, cost, sl=oos_slice)
        record(f"single:{cfg.key}", cfg.role or "single",
               {"type": "single", **cfg.describe()}, res,
               alt_runs(lambda *, c=cfg, s=ser, **kw: run_strategy(
                   c, s, bars, cost, sl=oos_slice, **kw)))

    for regime_name, rules in POLICY_PLAN:
        model = regimes[regime_name]
        restricted = restricted_sims(bars, model, selectable, cost,
                                     labels_by[regime_name].to_numpy())
        for rule in rules:
            log(f"状态 → 策略：{regime_name} × {rule}")
            wf = walk_forward(bars, feats, model, selectable, cost, rule=rule,
                              train_years=train_years,
                              static_map=STATIC_MAP_KEYS if rule == "static_map" else None,
                              restricted=restricted)
            trial_id = f"policy:{regime_name}:{rule}"
            config = {"type": "state_policy", "regime": model.describe(), "rule": rule,
                      "static_map": STATIC_MAP_KEYS if rule == "static_map" else None,
                      "train_years": train_years, "candidates": sorted(selectable)}
            chosen = {str(w["year"]): {s: d["chosen"] for s, d in w["selection"].items()}
                      for w in wf["windows"]}
            record(trial_id, "policy", config, wf["oos"], alt_runs(wf["run_oos"]),
                   extra={"selections": chosen})
            wf_by[trial_id] = wf["windows"]

    mt = multiple_testing(oos_returns, n_trials=len(oos_returns))
    summary = {"round_id": ROUND_ID, "variant": variant,
               "code_version": _code_version(git),
               "data": {**segs.describe(), "dev_sha256": dev_sha,
                        "declared_by": list(sources),
                        "data_qualification": q_info,
                        "dev_rows_used": int(len(bars))},
               "cost": cost_desc, "regimes": regime_info,
               "windows": window_desc, "trials": rows,
               "multiple_testing": mt, "walk_forward": wf_by,
               "trial_count": len(oos_returns), "max_trials": max_trials}
    if out_path:
        d = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(d, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(_jsonable(summary), f, ensure_ascii=False, indent=1)
        log(f"汇总 → {os.path.basename(out_path)}；台账 trial 行数 {ledger.count()}")
    return summary
