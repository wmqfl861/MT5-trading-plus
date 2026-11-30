"""B2 迭代线：首轮协议的编排（单进程；只读隔离研究库的**开发视图**）。

一条命令（scripts/research/b2_iterate.py）做下面这些事，顺序固定：

1. 打开台账（正式台账适配层或影子台账）：预算必须是首轮的 8，且从台账读，
   调用方改不了；记下正式主检验 N 的起点。
2. 开发视图（data.load_dev_view：钉住期望上界、留出段与锁箱段的行不进返回帧）；
   H1 数据资格起点；开发段内容指纹。
3. 点差输入（spread_input.load_spread_model）：tick 水位必须严格早于留出段首根，
   否则拒绝；只算点差的成本装配；换日禁入窗 ∪ 缺桶小时。
4. 先写既往暴露留痕（影子台账的 observed_in_sample；正式台账写进每条运行的
   metrics），再算任何数字。
5. 按预写顺序评估名额：**计算前 reserve**，算完主指标推进到 reached_primary，
   落结果，completed；中途异常按阶段机 voided / failed。每个名额都占预算。
6. 多重检验诊断（DSR(N, V₀)，N = 正式主检验 N 起点 + 既往暴露 74 + 本轮已用）、
   封存判定（首个按预写顺序达标的路由规格）、汇总 JSON。

行数说明（D71）：本模块略超 300 行——编排的每一步都要有前置检查与留痕（预算、卡号映射、
窗口口径、数据资格、水位、既往暴露），拆成更多文件会让"一次运行做了哪几步"不再一目了然。

本模块不读留出段、不碰锁箱、不写 G5；那些只在独立保管方流程里经台账领取凭证
发生。开发段上算出来的一切都是探索证据（裁决三 B：用来改进策略的滚动测试结果
一律记作探索证据）。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

import mt5quant
from mt5data.sessions import load_session_policy
from mt5quant.backtest.report import data_sha256
from mt5quant.research.iterate import round1 as proto
from mt5quant.research.iterate.data import load_dev_view, qualified_start
from mt5quant.research.iterate.official import code_fingerprint
from mt5quant.research.iterate.evaluator import (
    COST_BASIS,
    EVALUATOR_VERSION,
    build_costs,
    cost_version,
    entry_policy,
    make_spec,
)
from mt5quant.research.iterate.spread_input import load_spread_model
from mt5quant.research.iterate.stats import multiple_testing, sharpe_difference
from mt5quant.validation.gates import load_gates, v3_primary_dsr_null_variance

REPO_ROOT = Path(mt5quant.__file__).resolve().parents[2]
SESSIONS_PATH = REPO_ROOT / "config" / "sessions.toml"
WHO = "research subagent (b2-iteration)"
PRIOR_EXPOSURE_NOTE = (
    "既往暴露（裁决四）：aee36de 的探索在真实历史上评估了 37 个配置（加敏感性 74 次），"
    "用的是 2026 年点差模型与中间价各半的成本口径；唐奇安 20/4、均值回归 20/2σ、"
    "状态→策略路由、买入持有都已暴露。本轮全部名额是既往暴露后的延续开发，"
    "结果不得宣称为未暴露的确认性结果；正式主检验 N 保守计入 B2 暴露增量 74。")


class ProtocolError(RuntimeError):
    """协议前置条件不满足（预算、卡号映射、合约规格等）。"""


def code_version(git: dict) -> dict:
    return {"branch": git.get("branch"), "commit": git.get("commit"),
            "dirty_tracked": bool(git.get("dirty"))}


def load_instrument(data_root: str, symbol: str) -> dict:
    """{data_root}/specs/latest.json 里该品种的合约大小与手数上下限（必填，不猜）。"""
    path = os.path.join(str(data_root), "specs", "latest.json")
    if not os.path.exists(path):
        raise ProtocolError(f"研究库没有 specs/latest.json——{symbol} 的 contract_size 无从得知")
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    entry = snap.get(symbol)
    if not isinstance(entry, dict):
        raise ProtocolError(f"specs/latest.json 里没有 {symbol}")
    missing = [k for k in ("contract_size", "volume_min", "volume_step", "volume_max")
               if not isinstance(entry.get(k), (int, float))]
    if missing:
        raise ProtocolError(f"{symbol} 的规格缺 {missing}")
    return {k: float(entry[k]) for k in ("contract_size", "volume_min", "volume_step", "volume_max")}


def validate_volume(volume_lots: float, instrument: dict) -> None:
    lo, step, hi = instrument["volume_min"], instrument["volume_step"], instrument["volume_max"]
    steps = round((volume_lots - lo) / step, 9)
    if volume_lots < lo - 1e-12 or volume_lots > hi + 1e-12 or abs(steps - round(steps)) > 1e-6:
        raise ProtocolError(
            f"手数 {volume_lots} 不符合品种手数规则（最小 {lo}、步长 {step}、最大 {hi}）")


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, pd.DataFrame):
        return None                      # 逐 bar 序列不进 JSON（体量）；可由台账重算
    if isinstance(obj, bytes):
        return obj.decode("utf-8", "replace")
    return obj


def run_round1(*, data_root: str, ledger, sessions_path: str, out_path: str | None = None,
               log=print, git: dict, symbol: str = "XAUUSD", timeframe: str = "H1",
               volume_lots: float = proto.VOLUME_LOTS,
               initial_capital: float = proto.INITIAL_CAPITAL,
               probes: int = proto.G0_PROBES, rehearse_all: bool = False,
               card_map: dict | None = None) -> dict:
    """跑首轮协议。ledger 是 TrialGate（影子或正式适配层），已由调用方打开。"""
    t_start = time.perf_counter()
    if ledger.budget() != proto.TRIAL_BUDGET:
        raise ProtocolError(
            f"台账预算 {ledger.budget()} ≠ 首轮预注册的 {proto.TRIAL_BUDGET}——拒绝运行")
    is_official = getattr(ledger, "ledger_kind", "shadow-jsonl") == "official-sqlite"
    if is_official and not card_map:
        raise ProtocolError("正式台账的 runs 行必须带正式登记的卡号：缺 card_map（名额→卡号/版本）")
    card_map = card_map or {}
    cfg, gates_hash = load_gates()                    # 只读；冻结指纹由 load_gates 核对
    if (int(cfg.train_months_hourly), int(cfg.test_months_hourly)) != (
            proto.TRAIN_MONTHS, proto.TEST_MONTHS):
        raise ProtocolError(
            "gates.toml [g3] 的 H1 滚动口径与协议常量不符——拒绝运行（窗口只有一个来源）")

    # 1) 开发视图与数据资格
    view = load_dev_view(data_root, symbol, timeframe)
    times_all = pd.to_datetime(view.bars["time"])
    q_start, q_info = qualified_start(times_all)
    bars = view.bars[times_all >= q_start].reset_index(drop=True)
    data_sha = data_sha256(bars)
    times = pd.to_datetime(bars["time"])
    log(f"开发视图：{len(bars)} 根 [{times.iloc[0]} → {times.iloc[-1]}]（H1 资格起点 {q_start.date()}，"
        f"剔除 {q_info['excluded_years']}）；上界 {view.holdout_start}；留出段/锁箱段未读")

    # 2) 点差输入（R3）与成本装配
    spread_path = os.path.join(data_root, "costs", "spread_model.json")
    spread_model, spread_info = load_spread_model(spread_path, symbol, bound=view.holdout_start)
    policy = entry_policy(load_session_policy(sessions_path), symbol, spread_model)
    costs = build_costs(spread_model, symbol)
    cost_ver = cost_version(spread_info["spread_model_sha256"])
    instrument = load_instrument(data_root, symbol)
    validate_volume(volume_lots, instrument)
    spec = make_spec(None, symbol=symbol, timeframe=timeframe,
                     contract_size=instrument["contract_size"], volume_lots=volume_lots,
                     initial_capital=initial_capital, session_policy=policy)
    log(f"点差输入：tick {_ms(spread_info['tick_first_utc'])} → {_ms(spread_info['tick_last_utc'])}"
        f"（早于 {_ms(spread_info['bound'])}），缺桶小时 {spread_info['missing_hours_ny']}；"
        f"成本口径：{COST_BASIS}")

    # 3) 既往暴露留痕先于任何数字
    strategy_sha = code_fingerprint(REPO_ROOT)
    observed = {"who": WHO, "code_version": code_version(git), "symbol": symbol,
                "segment": f"dev [{times.iloc[0].isoformat()} → {view.holdout_start.isoformat()})",
                "metrics_seen": ["g0", "rolling_oos", "pressure", "state_profile"],
                "note": PRIOR_EXPOSURE_NOTE}
    if hasattr(ledger, "append_observed_in_sample"):
        ledger.append_observed_in_sample(**observed)
    n0 = int(ledger.primary_n()) if hasattr(ledger, "primary_n") else 0

    # 4) 逐名额：reserve → 评估 → reached_primary → 落结果 → completed
    results: dict[str, dict] = {}
    runs: dict[str, int] = {}

    def run_slot(slot) -> None:
        ident = proto.trial_identity(slot, strategy_sha=strategy_sha, data_sha256=data_sha,
                                     cost_version=cost_ver)
        res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])
        rid = res["reservation_id"]
        reached = False
        try:
            out = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes)
            reached = True
            ledger.advance(rid, "reached_primary")
            payload = _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash,
                                    instrument, symbol, timeframe, initial_capital, volume_lots)
            out["identity"] = payload["identity"]
            out["reservation"] = {"reservation_id": rid, "trial_key": ident["trial_key"]}
            out["payload"] = payload
            if is_official:
                card_id, version = card_map[slot.slot_id]
                run_id = ledger.record_run(
                    card_id=card_id, card_version=version,
                    strategy=f"{slot.strategy_cls.__module__}:{slot.strategy_cls.__name__}",
                    params=slot.params, symbol=symbol, timeframe=timeframe,
                    data_first=times.iloc[0].isoformat(), data_last=times.iloc[-1].isoformat(),
                    data_sha256=data_sha, engine_version=EVALUATOR_VERSION,
                    cost_model_version=cost_ver, gates_hash=gates_hash, metrics=payload,
                    strategy_sha=strategy_sha)
                ledger.record_gate(run_id, "B2.g0", bool(out["g0"]["passed"]), out["g0"])
                dev = _dev_standard(out, results.get(proto.NO_ROUTE))
                ledger.record_gate(run_id, "B2.dev_segment", dev["passed"], dev)
                runs[slot.slot_id] = run_id
            else:
                ledger.record_trial(rid, payload)
            ledger.advance(rid, "completed")
            results[slot.slot_id] = out
            m = out["oos"]
            log(f"  [{ledger.used()}/{ledger.budget()}] {slot.slot_id:<20} 滚动测试净值 "
                f"{m['total_return']:+.4f} 夏普 {_f(m['sharpe'])} G0 {'过' if out['g0']['passed'] else '不过'} "
                f"（G0 {out['timings'].get('g0_s')}s，折 {out['timings'].get('folds_s')}s）")
        except Exception:
            try:                      # 未达主检验 → voided；已达主检验 → failed（不回收名额）
                ledger.advance(rid, "failed" if reached else "voided")
            except Exception as e:    # noqa: BLE001 —— 留痕失败不掩盖原始异常
                log(f"  阶段留痕失败（{type(e).__name__}: {e}）")
            raise

    def meets_standard(slot_id: str) -> bool:
        if slot_id not in results or proto.NO_ROUTE not in results:
            return False
        return bool(_dev_standard(results[slot_id], results[proto.NO_ROUTE])["passed"])

    order = proto.evaluation_order(include_improvement=False)
    for slot in order:
        run_slot(slot)
        if slot.slot_id == proto.ROUTING_FIRST and not meets_standard(proto.ROUTING_FIRST):
            run_slot(proto.SLOT_BY_ID[proto.ROUTING_IMPROVEMENT])
    if rehearse_all and proto.ROUTING_IMPROVEMENT not in results:
        run_slot(proto.SLOT_BY_ID[proto.ROUTING_IMPROVEMENT])

    # 5) 多重检验诊断、封存判定、汇总
    n_trials = max(2, n0 + proto.PRIOR_EXPOSURE_N + ledger.used())
    series = {k: v["oos_series"] for k, v in results.items()}
    mt = multiple_testing({k: v["ret"].to_numpy() for k, v in series.items()}, n_trials=n_trials)
    for k, v in results.items():
        dsr = v3_primary_dsr_null_variance(v["oos_series"]["ret"].to_numpy(),
                                           n_trials=n_trials, cfg=cfg)
        v["diagnostic"] = {
            "dsr_v0": dsr, "n_trials": n_trials,
            "sharpe_diff_vs_no_route": (None if k == proto.NO_ROUTE else
                                        sharpe_difference(series[k], series[proto.NO_ROUTE])),
            "dev_standard": _dev_standard(v, results.get(proto.NO_ROUTE)),
            "cost_x15_positive_expectancy": v["pressure"]["x1.5"]["expectancy_per_trade"],
            "delay_1_bar_net_positive": v["pressure"]["delay"]["net_total"] > 0
            if v["pressure"]["delay"]["trades"] else None,
            "buyhold_excess": ((v["oos"]["sharpe"] > results["buy_hold"]["oos"]["sharpe"])
                               if v["pure_long"] and "buy_hold" in results
                               and v["oos"]["sharpe"] is not None
                               and results["buy_hold"]["oos"]["sharpe"] is not None else None)}
    sealed = None
    for sid in (proto.ROUTING_FIRST, proto.ROUTING_IMPROVEMENT):
        if sid in results and _dev_standard(results[sid], results.get(proto.NO_ROUTE))["passed"]:
            sealed = sid
            break
    summary = {
        "protocol": proto.PROTOCOL_VERSION, "code_version": code_version(git),
        "evaluator_version": EVALUATOR_VERSION, "cost_basis": COST_BASIS,
        "prior_exposure": {"note": PRIOR_EXPOSURE_NOTE, "n_increment": proto.PRIOR_EXPOSURE_N,
                           "formal_primary_n_at_start": n0, "n_trials_for_dsr": n_trials},
        "data": {**view.describe(), "rows_used": int(len(bars)), "data_sha256": data_sha,
                 "qualification": q_info},
        "spread_input": spread_info, "instrument": instrument,
        "volume_lots": volume_lots, "initial_capital": initial_capital,
        "windows": {"train_months": proto.TRAIN_MONTHS, "test_months": proto.TEST_MONTHS,
                    "step_months": proto.TEST_MONTHS, "probes": probes,
                    "list": proto.window_table(proto.plan_monthly_windows(times)),
                    "gates_hash": gates_hash},
        "ledger": {"kind": getattr(ledger, "ledger_kind", "shadow-jsonl"),
                   "round_id": getattr(ledger, "round_id", None), "budget": ledger.budget(),
                   "used": ledger.used(), "remaining": ledger.remaining(),
                   "holdout_claims": len(ledger.claims()) if hasattr(ledger, "claims") else 0,
                   "g5_uses": 0, "lockbox_reads": 0},
        "slots": results, "runs": runs, "multiple_testing": mt,
        "decision": {"sealed_routing_spec": sealed,
                     "improvement_evaluated": proto.ROUTING_IMPROVEMENT in results,
                     "rehearse_all": rehearse_all},
        "elapsed_s": round(time.perf_counter() - t_start, 3)}
    summary = _jsonable(summary)
    if out_path:
        d = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(d, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        log(f"汇总 → {os.path.basename(out_path)}；预算 {ledger.used()}/{ledger.budget()}；"
            f"留出段领取 {summary['ledger']['holdout_claims']}；G5 0；耗时 {summary['elapsed_s']}s")
    return summary


def _dev_standard(out: dict, control: dict | None) -> dict:
    """裁决三 E（开发段）：扣点差净收益 > 0 且相对无路由对照的日净夏普差 > 0。"""
    net_positive = out["oos"]["total_return"] > 0
    diff = None
    if control is not None:
        diff = sharpe_difference(out["oos_series"], control["oos_series"])["difference"]
    passed = bool(net_positive and diff is not None and diff > 0)
    return {"net_return_positive": bool(net_positive),
            "daily_sharpe_diff_vs_no_route": diff, "passed": passed,
            "note": "对照尚未评估时只报净收益" if control is None else ""}


def _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash, instrument,
                  symbol, timeframe, initial_capital, volume_lots) -> dict:
    """落进台账的结果（影子台账的 trial 行 / 正式台账 runs 行的 metrics）。"""
    return {"slot": slot.describe(), "identity": dict(ident["identity"]),
            "trial_key": ident["trial_key"], "g0": out["g0"],
            "oos": out["oos"], "pressure": out["pressure"], "folds": out["folds"],
            "state_profile": out.get("state_profile"), "pure_long": out["pure_long"],
            "prior_exposure": PRIOR_EXPOSURE_NOTE, "all_dev_numbers_are_exploratory": True,
            "data_sha256": data_sha, "cost_model_version": cost_ver,
            "strategy_sha": strategy_sha, "gates_hash": gates_hash,
            "instrument": instrument, "volume_lots": volume_lots,
            "initial_capital": initial_capital, "symbol": symbol, "timeframe": timeframe}


def _ms(iso: str) -> str:
    return iso[:19].replace("T", " ")


def _f(x) -> str:
    return "—" if x is None else f"{x:+.2f}"
