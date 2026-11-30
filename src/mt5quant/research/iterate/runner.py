"""B2 迭代线：首轮协议的编排（单进程；只读隔离研究库的**开发视图**）。

一条命令（scripts/research/b2_iterate.py）做下面这些事，顺序固定：

1. 模式与台账（评审 RR2、裁决五第 10 项）：``mode="real"`` 只走正式台账适配层，拒绝
   影子台账、拒绝 ``rehearse_all``（强制全槽只是彩排开关）、拒绝带合成标记的库；
   ``mode="rehearsal"`` 要求库带 ``synthetic.json`` 标记。预算必须是首轮的 8，且从
   台账读，调用方改不了；记下正式主检验 N 的起点。正式模式下卡号映射必须覆盖**全部
   可评估名额**，缺一个就在任何占位之前拒绝。
2. 开发视图（data.load_dev_view：钉住期望上界、留出段与锁箱段的行不进返回帧）；
   H1 数据资格起点；开发段内容指纹。
3. 点差输入（spread_input.load_spread_model）：tick 水位必须严格早于留出段首根，
   否则拒绝；水位与模型互相核对；只算点差的成本装配**先去薄桶**（build_costs），换日
   禁入窗 ∪ 缺桶小时（薄桶并入）。
4. 先写既往暴露留痕（影子台账的 observed_in_sample；正式台账写进每条运行的
   metrics），再算任何数字。
5. 按预写顺序评估名额：**计算前 reserve**，算完主指标推进到 reached_primary，落结果，
   completed。中途异常按阶段机处理：未达主检验 → voided（名额释放）；已达主检验后
   的落盘失败 → 停在 reached_primary（续跑时重算、核对后补落，**不**推成 failed）。
6. **续跑与重放**（评审 RR2）：同一条命令再跑一次——已 completed 的名额重算一遍并与
   台账里存的结果逐项核对（不写行、不占额度；不一致即拒绝）；停在 started /
   reached_primary 的名额（崩溃后）接着算；failed 是终态：按预注册的停止规则，同身份
   不得重跑，命令拒绝并要求人工裁决。
7. 多重检验诊断（DSR(N, V₀) 只用 G3 口径序列；N 的主口径 = 正式主检验 N 起点 + 既往
   暴露 74 + 本轮已用，保守口径把 74 换成 296，两者并列不相加）、封存判定（首个按
   预写顺序达标的路由规格）、汇总 JSON。

行数说明（D71）：本模块超过 300 行（约 460）——编排的每一步都要有前置检查与留痕（预算、模式、
卡号映射、窗口口径、数据资格、水位、既往暴露、续跑核对），加上汇总 JSON 的装配；拆成更多文件会让
"一次运行做了哪几步"不再一目了然。

本模块不读留出段、不碰锁箱、不写 G5；那些只在独立保管方流程里经台账领取凭证
发生。开发段上算出来的一切都是探索证据（裁决三 B、裁决五第 13 项：用来改进策略的
滚动测试结果一律记作探索证据）。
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
MODES = ("real", "rehearsal")
OFFICIAL_KIND = "official-sqlite"
PRIOR_EXPOSURE_NOTE = (
    "既往暴露（裁决四）：aee36de 的探索在真实历史上评估了 37 个配置（加敏感性 74 次），"
    "用的是 2026 年点差模型与中间价各半的成本口径；唐奇安 20/4、均值回归 20/2σ、"
    "状态→策略路由、买入持有都已暴露。本轮全部名额是既往暴露后的延续开发，"
    "结果不得宣称为未暴露的确认性结果；正式主检验 N 保守计入 B2 暴露增量 74"
    "（保守重算口径 296，并列报告、不相加）。")
REPLAY_MISMATCH = "同身份重放的结果与台账里存的结果不一致"


class ProtocolError(RuntimeError):
    """协议前置条件不满足（预算、模式、卡号映射、合约规格、续跑核对等）。"""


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


def validate_card_map(card_map: dict | None) -> dict:
    """正式模式：卡号映射须覆盖全部可评估名额，每项是 (card_id, card_version)。"""
    if not card_map:
        raise ProtocolError("正式台账的 runs 行必须带正式登记的卡号：缺 card_map（名额→卡号/版本）")
    missing = [s for s in proto.EVALUABLE_SLOTS if s not in card_map]
    if missing:
        raise ProtocolError(f"card_map 没有覆盖全部可评估名额，缺 {missing}——任何占位之前拒绝")
    out = {}
    for slot_id, entry in card_map.items():
        try:
            card_id, version = entry
        except (TypeError, ValueError) as e:
            raise ProtocolError(f"card_map[{slot_id}] 须是 (card_id, card_version)") from e
        if not isinstance(card_id, str) or not card_id or isinstance(version, bool) \
                or not isinstance(version, int) or version < 1:
            raise ProtocolError(f"card_map[{slot_id}] = {entry!r} 非法（card_id 非空串、版本正整数）")
        out[slot_id] = (card_id, int(version))
    return out


def check_mode(mode: str, ledger, rehearse_all: bool, *, synthetic: bool) -> None:
    """模式前置条件（任一不符即拒绝，发生在任何计算之前）。"""
    if mode not in MODES:
        raise ProtocolError(f"未知模式 {mode!r}（合法 {MODES}）")
    kind = getattr(ledger, "ledger_kind", "shadow-jsonl")
    if mode == "real":
        if kind != OFFICIAL_KIND:
            raise ProtocolError("真实入口只走正式台账——拒绝影子台账模式")
        if rehearse_all:
            raise ProtocolError("真实入口拒绝强制全槽（rehearse_all 只是彩排开关）")
        if synthetic:
            raise ProtocolError("真实入口拒绝带合成标记的库")
    else:
        if not synthetic:
            raise ProtocolError("彩排模式只跑带 synthetic.json 标记的合成库")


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
        return None                      # 逐 bar 序列不进 JSON（体量）；可由台账重放
    if isinstance(obj, bytes):
        return obj.decode("utf-8", "replace")
    return obj


def _canonical(obj) -> str:
    return json.dumps(_jsonable(obj), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def run_round1(*, data_root: str, ledger, sessions_path: str, out_path: str | None = None,
               log=print, git: dict, symbol: str = "XAUUSD", timeframe: str = "H1",
               volume_lots: float = proto.VOLUME_LOTS,
               initial_capital: float = proto.INITIAL_CAPITAL,
               probes: int = proto.G0_PROBES, rehearse_all: bool = False,
               card_map: dict | None = None, mode: str = "real") -> dict:
    """跑首轮协议。ledger 是 TrialGate（影子或正式适配层），已由调用方打开。"""
    t_start = time.perf_counter()
    from mt5quant.research.iterate.data import is_synthetic
    check_mode(mode, ledger, rehearse_all, synthetic=is_synthetic(data_root))
    if ledger.budget() != proto.TRIAL_BUDGET:
        raise ProtocolError(
            f"台账预算 {ledger.budget()} ≠ 首轮预注册的 {proto.TRIAL_BUDGET}——拒绝运行")
    is_official = getattr(ledger, "ledger_kind", "shadow-jsonl") == OFFICIAL_KIND
    cards = validate_card_map(card_map) if is_official else (card_map or {})
    cfg, gates_hash = load_gates()                    # 只读；冻结指纹由 load_gates 核对
    if (int(cfg.train_months_hourly), int(cfg.test_months_hourly)) != (
            proto.TRAIN_MONTHS, proto.TEST_MONTHS):
        raise ProtocolError(
            "gates.toml [g3] 的 H1 滚动口径与协议常量不符——拒绝运行（窗口只有一个来源）")

    # 1) 开发视图与数据资格
    view = load_dev_view(data_root, symbol, timeframe, expect_synthetic=(mode == "rehearsal"))
    times_all = pd.to_datetime(view.bars["time"])
    q_start, q_info = qualified_start(times_all)
    bars = view.bars[times_all >= q_start].reset_index(drop=True)
    data_sha = data_sha256(bars)
    times = pd.to_datetime(bars["time"])
    n_folds_expected = len(proto.plan_monthly_windows(times))
    log(f"[{mode}] 开发视图：{len(bars)} 根 [{times.iloc[0]} → {times.iloc[-1]}]（H1 资格起点 "
        f"{q_start.date()}，剔除 {q_info['excluded_years']}）；上界 {view.holdout_start}；"
        f"折数 {n_folds_expected}；留出段/锁箱段未读")

    # 2) 点差输入（R3）与成本装配（先去薄桶，RS5 / 裁决五）
    spread_path = os.path.join(data_root, "costs", "spread_model.json")
    spread_model, spread_info = load_spread_model(spread_path, symbol, bound=view.holdout_start)
    costs = build_costs(spread_model, symbol)            # 内部先去薄桶：costs.spread 是有效模型
    policy = entry_policy(load_session_policy(sessions_path), symbol, costs.spread)
    cost_ver = cost_version(spread_info)
    instrument = load_instrument(data_root, symbol)
    validate_volume(volume_lots, instrument)
    spec = make_spec(None, symbol=symbol, timeframe=timeframe,
                     contract_size=instrument["contract_size"], volume_lots=volume_lots,
                     initial_capital=initial_capital, session_policy=policy)
    log(f"点差输入：tick {_ms(spread_info['tick_first_utc'])} → {_ms(spread_info['tick_last_utc'])}"
        f"（早于 {_ms(spread_info['bound'])}），缺桶小时 {spread_info['missing_hours_ny']}，"
        f"薄桶小时 {spread_info['thin_hours_ny']}（并入禁入；平仓取有效小时最大 p90）；"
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

    # 4) 逐名额：reserve → （续跑/重放分支）→ 评估 → reached_primary → 落结果 → completed
    results: dict[str, dict] = {}
    runs: dict[str, int] = {}
    replayed: list[str] = []
    resumed: list[str] = []

    def record(slot, out, rid, ident) -> None:
        payload = _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash,
                                instrument, symbol, timeframe, initial_capital, volume_lots)
        out["identity"] = payload["identity"]
        out["reservation"] = {"reservation_id": rid, "trial_key": ident["trial_key"]}
        out["payload"] = payload
        if is_official:
            card_id, version = cards[slot.slot_id]
            if not ledger.has_run(card_id):
                run_id = ledger.record_run(
                    card_id=card_id, card_version=version,
                    strategy=f"{slot.strategy_cls.__module__}:{slot.strategy_cls.__name__}",
                    params=slot.params, symbol=symbol, timeframe=timeframe,
                    data_first=times.iloc[0].isoformat(), data_last=times.iloc[-1].isoformat(),
                    data_sha256=data_sha, engine_version=EVALUATOR_VERSION,
                    cost_model_version=cost_ver, gates_hash=gates_hash, metrics=payload,
                    strategy_sha=strategy_sha)
                runs[slot.slot_id] = run_id
                # 诊断性的关卡行（不是正式 V3 判决；正式判决由 bt 对正式卡运行）
                ledger.record_gate(run_id, "B2.g0", bool(out["g0"]["passed"]), out["g0"])
                dev = _dev_standard(out, results.get(proto.NO_ROUTE))
                ledger.record_gate(run_id, "B2.dev_segment", dev["passed"], dev)
            else:
                stored = ledger.stored_payload(card_id)
                if _canonical(stored) != _canonical(payload):
                    raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}（续跑补落的核对）")
        else:
            if ledger.stored_payload(ident["trial_key"]) is None:
                ledger.record_trial(rid, payload)
            elif _canonical(ledger.stored_payload(ident["trial_key"])) != _canonical(payload):
                raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}（续跑补落的核对）")
        ledger.advance(rid, "completed")
        results[slot.slot_id] = out
        m = out["oos"]
        log(f"  [{ledger.used()}/{ledger.budget()}] {slot.slot_id:<20} 滚动测试净值(B2 口径) "
            f"{m['total_return']:+.4f} 夏普 {_f(m['sharpe'])} G0 {'过' if out['g0']['passed'] else '不过'} "
            f"（G0 {out['timings'].get('g0_s')}s，折 {out['timings'].get('folds_s')}s）")

    def run_slot(slot) -> None:
        ident = proto.trial_identity(slot, strategy_sha=strategy_sha, data_sha256=data_sha,
                                     cost_version=cost_ver)
        prior = ledger.reservation(ident["trial_key"])          # 这次命令之前台账里的状态
        stage = None if prior is None else str(prior["stage"])
        if stage == "voided":                                   # 未达主检验的取消：名额已释放，当作新试次
            stage = None
        res = ledger.reserve(ident["trial_key"], identity_digest=ident["trial_key"][:16])
        rid = int(res["reservation_id"])
        if stage == "failed":                      # 终态：预注册的停止规则，不重跑同身份
            raise ProtocolError(
                f"名额 {slot.slot_id} 的同身份试次已是 failed（终态）——按预注册停止规则不得重跑；"
                "需要人工裁决（新身份 = 新代码/新数据/新成本，且占新额度）")
        if stage == "completed":                   # 同身份重放：重算核对，不写行、不占额度
            out = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes)
            _assert_zero_components(slot, out)
            payload = _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash,
                                    instrument, symbol, timeframe, initial_capital, volume_lots)
            stored = (ledger.stored_payload(cards[slot.slot_id][0]) if is_official
                      else ledger.stored_payload(ident["trial_key"]))
            if stored is None or _canonical(stored) != _canonical(payload):
                raise ProtocolError(f"{slot.slot_id}：{REPLAY_MISMATCH}")
            out["identity"] = payload["identity"]
            out["reservation"] = {"reservation_id": rid, "trial_key": ident["trial_key"]}
            out["payload"] = payload
            out["replayed"] = True
            results[slot.slot_id] = out
            replayed.append(slot.slot_id)
            log(f"  [重放核对一致] {slot.slot_id}")
            return
        if stage in ("started", "reached_primary"):
            resumed.append(slot.slot_id)
        reached = stage == "reached_primary"
        try:
            out = proto.evaluate_slot(slot, bars, spec, costs, spread_model, symbol, probes=probes)
            _assert_zero_components(slot, out)
            reached = True
            ledger.advance(rid, "reached_primary")
            record(slot, out, rid, ident)
        except Exception:
            try:                      # 未达主检验 → voided（释放名额）；已达主检验 → 停在
                if not reached:       # reached_primary，续跑补落，不推 failed（评审 RR2）
                    ledger.advance(rid, "voided")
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

    # 5) 多重检验诊断（G3 口径序列）、封存判定、汇总
    used = int(ledger.used())
    n_main = max(2, n0 + proto.PRIOR_EXPOSURE_N + used)
    n_conservative = max(2, n0 + proto.PRIOR_EXPOSURE_CONSERVATIVE_N + used)
    series_b2 = {k: v["oos_series"] for k, v in results.items()}
    series_g3 = {k: v["oos_series_g3"]["ret"].to_numpy() for k, v in results.items()}
    mt = multiple_testing(series_g3, n_trials=n_main)
    mt_conservative = multiple_testing(series_g3, n_trials=n_conservative)
    for k, v in results.items():
        dsr = v3_primary_dsr_null_variance(series_g3[k], n_trials=n_main, cfg=cfg)
        dsr_cons = v3_primary_dsr_null_variance(series_g3[k], n_trials=n_conservative, cfg=cfg)
        dev_b2 = _dev_standard(v, results.get(proto.NO_ROUTE))
        dev_g3 = _dev_standard(v, results.get(proto.NO_ROUTE), series_key="oos_series_g3")
        v["diagnostic"] = {
            "dsr_v0": dsr, "dsr_v0_conservative_n": dsr_cons,
            "n_trials": n_main, "n_trials_conservative": n_conservative,
            "dsr_series_convention": "g3(equity pct_change, stitched)",
            "sharpe_diff_vs_no_route": (None if k == proto.NO_ROUTE else
                                        sharpe_difference(series_b2[k], series_b2[proto.NO_ROUTE])),
            "dev_standard": dev_b2, "dev_standard_g3": dev_g3,
            "dev_standard_agrees_across_conventions": dev_b2["passed"] == dev_g3["passed"],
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
        "protocol": proto.PROTOCOL_VERSION, "mode": mode, "code_version": code_version(git),
        "evaluator_version": EVALUATOR_VERSION, "cost_basis": COST_BASIS,
        "return_conventions": {
            "b2": "delta_equity / initial_capital (fixed-lot development comparison; dev standard)",
            "g3": "equity pct_change stitched (formal G3; all DSR/V3-labelled diagnostics)"},
        "prior_exposure": {"note": PRIOR_EXPOSURE_NOTE, "n_increment": proto.PRIOR_EXPOSURE_N,
                           "n_increment_conservative": proto.PRIOR_EXPOSURE_CONSERVATIVE_N,
                           "formal_primary_n_at_start": n0, "n_trials_for_dsr": n_main,
                           "n_trials_for_dsr_conservative": n_conservative,
                           "not_stacked": True},
        "data": {**view.describe(), "rows_used": int(len(bars)), "data_sha256": data_sha,
                 "qualification": q_info},
        "spread_input": spread_info, "instrument": instrument,
        "volume_lots": volume_lots, "initial_capital": initial_capital,
        "windows": {"train_months": proto.TRAIN_MONTHS, "test_months": proto.TEST_MONTHS,
                    "step_months": proto.TEST_MONTHS, "probes": probes,
                    "n_folds": n_folds_expected,
                    "list": proto.window_table(proto.plan_monthly_windows(times)),
                    "gates_hash": gates_hash},
        "ledger": {"kind": getattr(ledger, "ledger_kind", "shadow-jsonl"),
                   "round_id": getattr(ledger, "round_id", None), "budget": ledger.budget(),
                   "used": used, "remaining": ledger.remaining(),
                   "holdout_claims": len(ledger.claims()) if hasattr(ledger, "claims") else 0,
                   "g5_uses": 0, "lockbox_reads": 0,
                   "replayed_slots": replayed, "resumed_slots": resumed},
        "card_map": {k: list(v) for k, v in cards.items()} if cards else None,
        "slots": results, "runs": runs, "multiple_testing": mt,
        "multiple_testing_conservative_n": mt_conservative,
        "decision": {"sealed_routing_spec": sealed,
                     "improvement_evaluated": proto.ROUTING_IMPROVEMENT in results,
                     "rehearse_all": rehearse_all,
                     "sealing_rule": "first routing spec in pre-written order (0.35 then 0.50) "
                                     "passing the dev standard; improvement only if first fails"},
        "elapsed_s": round(time.perf_counter() - t_start, 3)}
    summary = _jsonable(summary)
    if out_path:
        d = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(d, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        log(f"汇总 → {os.path.basename(out_path)}；预算 {used}/{ledger.budget()}；"
            f"重放 {len(replayed)}、续跑 {len(resumed)}；封存 {sealed}；"
            f"留出段领取 {summary['ledger']['holdout_claims']}；G5 0；耗时 {summary['elapsed_s']}s")
    return summary


def _assert_zero_components(slot, out: dict) -> None:
    """COST_BASIS 声称 spread-only 时，从成交记录加总的佣金 / 隔夜费 / 滑点必须是 0（RS4）。"""
    m = out["oos"]
    bad = {k: m[k] for k in ("commission_total", "swap_total", "slippage_total")
           if abs(float(m.get(k, 0.0))) > 0.0}
    if bad:
        raise ProtocolError(f"{slot.slot_id}：成本口径声称 spread-only，但成交记录里有非零分项 {bad}")


def _dev_standard(out: dict, control: dict | None, *, series_key: str = "oos_series") -> dict:
    """裁决三 E（开发段）：扣点差净收益 > 0 且相对无路由对照的日净夏普差 > 0。
    缺省用 B2 口径序列（固定手数的开发比较口径）；series_key="oos_series_g3" 时用
    正式 G3 口径（只作对账）。"""
    if series_key == "oos_series":
        net_positive = out["oos"]["total_return"] > 0
    else:
        net_positive = out["oos_g3"]["total_return_g3"] > 0
    diff = None
    if control is not None:
        diff = sharpe_difference(out[series_key], control[series_key])["difference"]
    passed = bool(net_positive and diff is not None and diff > 0)
    return {"net_return_positive": bool(net_positive), "series": series_key,
            "daily_sharpe_diff_vs_no_route": diff, "passed": passed,
            "note": "对照尚未评估时只报净收益" if control is None else ""}


def _slot_payload(slot, ident, out, data_sha, cost_ver, strategy_sha, gates_hash, instrument,
                  symbol, timeframe, initial_capital, volume_lots) -> dict:
    """落进台账的结果（影子台账的 trial 行 / 正式台账 runs 行的 metrics）。"""
    return {"slot": slot.describe(), "identity": dict(ident["identity"]),
            "trial_key": ident["trial_key"], "g0": out["g0"],
            "oos": out["oos"], "oos_g3": out["oos_g3"], "n_folds": out["n_folds"],
            "pressure": out["pressure"], "folds": out["folds"],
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
