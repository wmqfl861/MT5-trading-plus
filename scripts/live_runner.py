"""实盘信号运行器 CLI（T14a + T24 实盘接线；风控/对账进程见 T14b）。

用法：
    # 干跑（离线合成数据）：不连 MT5、不下单，读 parquet + 写心跳
    .venv/Scripts/python.exe scripts/live_runner.py --config live.toml \
        --once --dry-run --offline

    # 干跑（真实终端）：连网关只读行情（TerminalBarsSource 取 bar），不下单
    .venv/Scripts/python.exe scripts/live_runner.py --config live.toml \
        --once --dry-run

    # 影子盘（T34/M3，决策 D26）：真实行情 + 影子券商，全链路运行
    #（闸门、定手数、意图、对账、风控、全平协议照常；成交由 PaperBroker
    #  本地模拟，绝不连真实下单通道；状态按策略落 data/live/paper/
    #  state-<magic>.json——多运行器并行各写各的（R6/C3），风控/对账
    #  进程用 --paper-state 指 paper 目录每轮聚合读）
    .venv/Scripts/python.exe scripts/live_runner.py --config live.toml \
        --once --paper
    #   影子 + 离线合成数据（冒烟：K 线读 parquet、报价由最新 bar 合成）
    .venv/Scripts/python.exe scripts/live_runner.py --config live.toml \
        --once --paper --dry-run --offline

    # 实跑（模拟盘）：bar 收盘后自动差分下单（先过 RiskGate 风控闸门）
    .venv/Scripts/python.exe scripts/live_runner.py --config live.toml --loop

约定（T24）：
- 数据来源（C2）：实盘与真终端干跑用 TerminalBarsSource（进程内直接向终端
  取最近 N 根已收盘 bar；休市=报价陈旧 → 静默跳过本轮并记日志；有行情但
  等不到预期 bar 在 max_wait_s 内重试，仍无才报"数据滞后"）。parquet 只用于
  `--dry-run --offline`（影子离线冒烟同样读 parquet，报价由 BarQuoteMarket
  按最新 bar 收盘价合成——T34）。
- 换日停报段内的缺口（T220）：运行器和取数源对着同一个收盘网格 B。报价是
  新的、重试后期望的 bar 仍然没有时，只有所缺的一整段都落在已核实的换日
  停报段里（sessions.toml 的换日锚点起 post_minutes 分钟；只限 XAUUSD 的
  M15 和 H1）、且一分钟 bar 反证不了那段有行情，才跳过这个网格点：不产生
  策略决策和策略订单，执行器照常轮询，完整走完一轮才写心跳；一个缺口网格
  记一行"换日停报段缺口跳过"日志和一条记录类告警 ROLLOVER_GAP_SKIP。其余
  情形照旧报"数据滞后"、本轮不写心跳。换日配置用不了（读不到或内容非法）
  时这个例外不启用，干跑照常运行，实跑照旧在执行器装配处以同一个错误启动失败。
- 执行（C1）：LiveExecutor 每轮先查 commands/flatten.json（全平+确认），
  开仓/加仓腿先过 RiskGate.check_open（拒绝 → 不下单，原因写心跳
  last_error 与 alerts.log），平仓不受限；每次执行后写
  expected-<magic>.json（对账进程读全部）。
- 启动等待（T222）：全新启动的常驻运行器（本 magic 零持仓、零挂单，执行日志里没有
  待恢复的未决项）在第一次 decide() 之前等独立风控完成一轮账户检查，上限 60 秒
  （单调钟）。等待期间每轮照常 executor.poll(None)（执行日志恢复、全平指令、持仓
  同步、纸面 SL/TP 都在）、写心跳，一个网格点也不消费；就绪后按当时的网格和报价
  决策，不追补等待期间越过的网格。到期仍未就绪：不再等，网格点照常评估，但独立风控
  就绪之前开仓腿一律被风控闸门拒（RISK_HEALTH、RISK_REJECT，只消费一次），平仓不受
  影响。放行的四条见 mt5live.startup。已有仓位、挂单或未决执行的按恢复路径走，不等待；
  --once 不等待。全新常驻运行器应由部署入口启动：没有登记（instances.json 读不到）
  的手工运行器等满 60 秒之后，每个需要开仓的新决策都被拒，直到条件成立——这种拒单是
  发送前的闸门拒绝，不增加券商拒单计数、不会"连续三次后自动暂停"；处置见手册 §6.8。
- 单实例（H-05 + H2-01/1C）：会下单的模式启动即取进程锁（内核字节锁，
  崩溃自动释放），第二份运行器拿不到锁拒绝启动（rc=3，首道拒绝不连
  网关）。实跑锁按**身份** sha256(server|login|magic)[:16] 落 OS 状态目录
  %LOCALAPPDATA% 的 mt5-trading-plus/locks 子目录（跨数据目录互斥；连接前
  先取 magic-only 临时锁防双启动竞速，连接后升级身份锁）；影子盘无账户
  身份，沿用 {data_root}/live/runner-<magic>.lock；dry-run 只读不持锁。
- 手数（M2）：volume_lots 缺省时按 risk_fraction 定手数（LiveSizer，
  mt5quant.sizing.lots_for_risk——与回测同一函数）；风控只设上限。
- 启动校验（M1）：策略用到 time_stop_bars / week_close_exit 直接拒绝启动
  （实盘未实现，dry-run 同样校验）。
- 心跳：每策略一个 {data_root}/live/heartbeat-<magic>.json，每轮更新
  （含无决策轮次），风控进程按 ts 判活；决策异常记 last_error 后继续轮询；
  执行异常中**确定态拒单（TradeRejectedError）不退出**（T140/O16-2：
  记 last_error 后心跳继续，下一 bar 正常决策，连续 3 个 bar 被拒由执行器
  写 pause-<magic>.json 只暂停该策略），**断线（NotConnectedError）同样
  不退出**（T141/O16-3：本轮 blocked_broker_unavailable、不开新仓、写
  告警，心跳照写——风控不把断线误判成运行器死亡；网关按 5/10/30/60 秒
  退避重连，恢复后下个网格点照常决策），其余执行异常（含
  OrderResultUnknownError 状态未知）原样上抛并停机退出（等人工/风控处置）；
  **心跳写入失败不退出**（T33/M1：记日志下一轮重试，连续 3 次写告警——
  跨进程文件写入一律经 mt5live.fileio 的原子写/追加）。
- 点差闸门（T33/L3）：实盘（非 dry-run、非 paper）找不到 --spread-model
  文件 → 拒绝启动（不再静默关闸）；确要关闭须显式 --no-spread-gate（启动
  日志标红）。影子模式缺点差模型只标红警告（模拟成交无真实风险，全链路
  演练建议重建模型）。
- 重连标记（R10/T58 契约 C-4）：网关调用失败后的下一次成功调用记一行
  ``gateway_reconnected prev_failure=<kind>``（kind=失败类型）；幂等不设
  标记——验收由 deals/orders 与决策日志推导。离线模式无网关、不记。
- 日志路由（T227）：执行回报和订单子行带行首 [ISO 时刻]；mt5live 的 WARNING
  （执行器重新报价的额外重试）经入口配好的句柄写成 ``[<UTC 时刻>] WARNING …``
  到本进程 stdout，不落 .err；ERROR、CRITICAL、回溯仍走 stderr（见
  route_recoverable_warnings_to_stdout）。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import logging
import math
import os
import sys
import time
import tomllib
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mt5data.store import load_bars  # noqa: E402
from mt5gw.errors import NotConnectedError, TradeRejectedError  # noqa: E402
from mt5live.monitor import append_alert, guarded_main, reset_watchdog  # noqa: E402
from mt5live.config import (  # noqa: E402
    LiveConfig, ModelConfigError, ParsedConfigError, load as load_config,
)
from mt5live.executor import ExecutionAdapter, LiveExecutor, \
    validate_live_strategy  # noqa: E402
from mt5live.gate import LiveSizer, RiskGate, load_contract_sizes  # noqa: E402
from mt5live.paper import PAPER_STATE_DIR_RELPATH, PAPER_STATE_RELPATH, \
    BarQuoteMarket, PaperAccountView, PaperBroker, paper_state_path  # noqa: E402 （T34 影子券商）
from mt5live.riskproc import RiskConfigError, RiskProcess, load_risk_config  # noqa: E402
from mt5live.startup import StartupWait  # noqa: E402 （T222 冷启动等待）
from mt5live.terminal_guard import AlgoTradingWatch, wait_for_gateway  # noqa: E402 （T209）
from mt5live.runner import (  # noqa: E402
    ALERT_ROLLOVER_GAP_SKIP,
    HeartbeatWriter,
    MagicInstanceLock,
    MarketClosedError,
    RolloverGap,
    SignalRunner,
    TerminalBarsSource,
    default_compute_window_bars,
    default_heartbeat_path,
    instance_lock_key,
    magic_lock_key,
    runner_lock_path,
    terminal_bars_loader,
)
from mt5quant.costs.spread import (  # noqa: E402
    BUCKET_TZ,
    SpreadModel,
    SpreadStat,
)
from mt5quant.sizing import RiskSizing  # noqa: E402


def load_strategy(path: str):
    """按 "module:Class" 装载策略类（与 scripts/run_backtest.py 同一格式）。"""
    try:
        module_name, class_name = path.split(":", 1)
        mod = importlib.import_module(module_name)
        return getattr(mod, class_name)
    except (ValueError, ImportError, AttributeError) as e:
        raise ValueError(f"无法装载策略 {path!r}：{e}") from e


def _model_equal(actual, expected) -> bool:
    """Strict JSON shape; bool is not a numeric identity value."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(_model_equal(actual[k], v) for k, v in expected.items()))
    if isinstance(expected, (list, tuple)):
        return (isinstance(actual, (list, tuple)) and len(actual) == len(expected)
                and all(_model_equal(a, b) for a, b in zip(actual, expected)))
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return (isinstance(actual, (int, float)) and not isinstance(actual, bool)
                and math.isfinite(actual) and actual == expected)
    return type(actual) is type(expected) and actual == expected


def _require_model_equal(name, actual, expected) -> None:
    if not _model_equal(actual, expected):
        raise ValueError(f"{name} 缺失/错配：{actual!r}，预期 {expected!r}")


def _validate_live_probability_table(table: dict, strategy, effective: set) -> None:
    """Validate frozen table semantics before its permissive deserializer runs."""
    keys = {"schema_version", "group_by", "prior_strength", "min_cell",
            "base_rates", "parents", "cells"}
    if set(table) != keys:
        raise ValueError("model.prob_table 须完整声明概率表字段，不能含未知字段")
    for key, expected in (("schema_version", 1),
                          ("prior_strength", strategy.PRIOR_STRENGTH),
                          ("min_cell", strategy.MIN_CELL)):
        if type(table[key]) is not int or table[key] != expected:
            raise ValueError(f"model.prob_table.{key} 必须是匹配策略的整数")
    estimate_keys = {"n", "p_win", "p_loss", "p_time", "r_win", "r_loss",
                     "r_time", "se_win", "se_loss"}

    def validate_estimate(row, extra_keys, name):
        if not isinstance(row, dict) or set(row) != estimate_keys | extra_keys:
            raise ValueError(f"{name} 估计字段缺失/未知或行类型不合法")
        if type(row["n"]) is not int or row["n"] <= 0:
            raise ValueError(f"{name}.n 必须是正整数样本数")
        for key in estimate_keys - {"n"}:
            value = row[key]
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{name}.{key} 必须是有限数值（不接受 bool/字符串）")
            if key.startswith("p_") and not 0 <= value <= 1:
                raise ValueError(f"{name}.{key} 必须在 [0, 1] 内")
            if key.startswith("se_") and value < 0:
                raise ValueError(f"{name}.{key} 标准误不得为负")
        total = row["p_win"] + row["p_loss"] + row["p_time"]
        if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1e-12):
            raise ValueError(f"{name} 三项概率之和必须为 1")

    base = table["base_rates"]
    if not isinstance(base, dict) or not base:
        raise ValueError("model.prob_table.base_rates 必须是非空动作估计表")
    actions = {action for _, action in effective}
    for action, row in base.items():
        if action not in actions:
            raise ValueError("model.prob_table.base_rates 动作超出声明范围")
        validate_estimate(row, set(), f"model.prob_table.base_rates[{action}]")

    parent_keys = set()
    # Frozen feature v1 categories, including the explicit warm-up 'na' bucket.
    feature_values = {"trend_sma200": {"above", "below", "na"},
                      "atr_pct_2000": {"high", "low", "na"}}
    for tier in ("parents", "cells"):
        rows = table[tier]
        if not isinstance(rows, list):
            raise ValueError(f"model.prob_table.{tier} 必须是行数组")
        seen = set()
        extra = {"situation", "action"} | ({"features"} if tier == "cells" else set())
        for index, row in enumerate(rows):
            name = f"model.prob_table.{tier}[{index}]"
            validate_estimate(row, extra, name)
            situation, action = row["situation"], row["action"]
            if (not isinstance(situation, str) or not isinstance(action, str)
                    or (situation, action) not in effective):
                raise ValueError(f"{name} 局面/动作超出有效声明范围")
            pair = (situation, action)
            if action not in base:
                raise ValueError(f"{name} 缺少对应 base_rates 动作")
            key = pair
            if tier == "cells":
                features = row["features"]
                if not isinstance(features, dict) or set(features) != set(table["group_by"]):
                    raise ValueError(f"{name}.features 必须精确匹配 group_by")
                for feature, value in features.items():
                    if not isinstance(value, str) or value not in feature_values[feature]:
                        raise ValueError(f"{name}.features[{feature}] 不是冻结特征合法值")
                if pair not in parent_keys:
                    raise ValueError(f"{name} 缺少对应 parents 局面/动作")
                key = (*pair, *(features[g] for g in table["group_by"]))
            if key in seen:
                raise ValueError(f"{name} 重复格键会静默覆盖，拒绝装载")
            seen.add(key)
        if tier == "parents":
            parent_keys = seen


def load_live_strategy(cfg: LiveConfig, *, strategy_cls=None):
    """T78: read-only preflight; consume a frozen artifact, never fit.

    This checks assembly identity, not research approval. main separately refuses
    every online fittable launch; no production model has an independent release.
    V2 strategies (LevelDecisionV2) take the schema v2 branch,
    `_load_live_strategy_v2`; the v1 path below is unchanged (T237-5 segment 2).
    """
    cls = strategy_cls if strategy_cls is not None else load_strategy(cfg.strategy)
    strategy = cls()
    if not getattr(strategy, "fittable", False):
        if cfg.model_path is not None:
            raise ValueError("非 fittable 策略不接受冻结模型配置")
        validate_live_strategy(strategy)
        return strategy
    if cfg.model_path is None:
        raise ValueError("fittable 策略必须显式配置 model_path/model_sha256 及卡/实验绑定")

    from mt5quant.strategies.library.prob.level_decision_v2 import LevelDecisionV2
    if isinstance(strategy, LevelDecisionV2):
        # T237-5 第二段：V2 策略族走 schema v2 分支；以下为 v1 原路径（零改动）
        return _load_live_strategy_v2(cfg, strategy)

    from mt5quant.prob.artifact import load_model
    from mt5quant.research.cards import validate_card
    from mt5quant.research.gate import experiment_fingerprint
    from mt5quant.strategies.library.prob.level_decision import (
        ALL_HYPOTHESES, PROB_VERSION, LevelDecisionV1, parse_hypothesis_pairs,
    )

    if not isinstance(strategy, LevelDecisionV1):
        raise ValueError("T78 冻结模型装载仅支持 LevelDecisionV1 策略族")
    model = load_model(cfg.model_path, expected_sha256=cfg.model_sha256)
    if not isinstance(model, dict):
        raise ValueError("冻结模型须为 JSON 对象")
    params = strategy.validate_params(dict(cfg.params))
    if cfg.lookback_bars < strategy.required_data.lookback_bars:
        raise ValueError("lookback_bars 小于策略声明的预热下限")
    _require_model_equal("strategy.SYMBOLS", strategy.SYMBOLS, [cfg.symbol])
    _require_model_equal("strategy.TIMEFRAME", strategy.TIMEFRAME, cfg.timeframe.upper())
    _require_model_equal("required_data.timeframe", strategy.required_data.timeframe,
                         cfg.timeframe.upper())
    bracket = dict(sl_atr=strategy.SL_ATR, tp_atr=strategy.TP_ATR,
                   horizon_bars=strategy.HORIZON_BARS)
    expected = {
        "schema_version": 1, "prob_version": PROB_VERSION,
        "symbols": [cfg.symbol], "timeframe": cfg.timeframe.upper(),
        "bracket": bracket, "situations": list(strategy.SITUATIONS),
        "features": list(strategy.FEATURES),
        "policy": dict(z=strategy.POLICY.z, threshold_mult=strategy.POLICY.threshold_mult),
        "allowed_hypotheses": strategy._allowed_model_entries(),
        "purge_bars": strategy.HORIZON_BARS + 2,
    }
    if not expected["allowed_hypotheses"]:
        raise ValueError("ALLOWED_HYPOTHESES 必须显式非空")
    for key, value in expected.items():
        _require_model_equal(f"model.{key}", model.get(key), value)
    if type(model["schema_version"]) is not int or type(model["purge_bars"]) is not int:
        raise ValueError("model.schema_version/purge_bars 必须是整数")
    window = model.get("fit_window")
    if not isinstance(window, dict) or set(window) != {"start", "end"}:
        raise ValueError("model.fit_window 须完整声明 start/end")
    dates = []
    for key in ("start", "end"):
        raw = window[key]
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(f"model.fit_window.{key} 必须是 ISO 时间字符串")
        date = datetime.fromisoformat(raw)
        dates.append(date.replace(tzinfo=timezone.utc) if date.tzinfo is None
                     else date.astimezone(timezone.utc))
    start, end = dates
    if not start < end <= now_utc().replace(tzinfo=timezone.utc):
        raise ValueError("model.fit_window 须 start < end 且训练结束不晚于当前时刻")

    # Parse and fingerprint the same card bytes; no ledger, rounds or data read.
    card_path = Path(cfg.card_path)
    card_bytes = card_path.read_bytes()
    card = validate_card(tomllib.loads(card_bytes.decode("utf-8")), source=str(card_path))
    if card.id != card_path.stem or not card.strategy:
        raise ValueError("card 文件名须与 id 一致，并显式绑定 strategy")
    for name, actual, want in (
            ("strategy", card.strategy, cfg.strategy),
            ("symbols", card.symbols, [cfg.symbol]),
            ("timeframe", card.timeframe, cfg.timeframe.upper()),
            ("evaluation_mode", card.evaluation_mode, "standard"),
            ("segment", card.segment, "validation")):
        _require_model_equal(f"card.{name}", actual, want)
    if set(card.params) != set(params) or any(
            not any(_model_equal(value, candidate) for candidate in card.params[name])
            for name, value in params.items()):
        raise ValueError("params 与显式卡参数网格不符")
    prob = card.prob
    if not isinstance(prob, dict):
        raise ValueError("card 缺 [prob] 决策配置")
    card_expected = {
        "bracket": bracket, "situations": strategy.SITUATIONS,
        "features": strategy.FEATURES, "level_grid": strategy.LEVEL_GRID or {},
        "approach": asdict(strategy.APPROACH), "breakout_atr": strategy.BREAKOUT_ATR,
        "retest_window_bars": strategy.RETEST_WINDOW_BARS,
        "prior_strength": strategy.PRIOR_STRENGTH, "min_cell": strategy.MIN_CELL,
        "lb_z": strategy.POLICY.z, "entry_threshold_cost_mult": strategy.POLICY.threshold_mult,
    }
    for key, value in card_expected.items():
        _require_model_equal(f"card.prob.{key}", prob.get(key), value)
    allowed = strategy._allowed_hypotheses()
    effective = {(s, a) for s in strategy.SITUATIONS for a in ALL_HYPOTHESES
                 if (s, a) in allowed or ("*", a) in allowed}
    if parse_hypothesis_pairs(prob["hypotheses"]) != effective:
        raise ValueError("card hypotheses 与模型/策略的有效 allowed 集合不一致")

    table = model.get("prob_table")
    if not isinstance(table, dict):
        raise ValueError("model.prob_table 必须是对象")
    for key, value in {"group_by": list(strategy.FEATURES),
                       "prior_strength": strategy.PRIOR_STRENGTH,
                       "min_cell": strategy.MIN_CELL}.items():
        _require_model_equal(f"model.prob_table.{key}", table.get(key), value)
    _validate_live_probability_table(table, strategy, effective)
    costs = model.get("cost_r_by_situation_action")
    if not isinstance(costs, dict):
        raise ValueError("model 缺 cost_r_by_situation_action")
    for key, value in costs.items():
        if (not isinstance(key, str) or tuple(key.split("|")) not in effective
                or not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value) or value < 0):
            raise ValueError("model.cost_r_by_situation_action 格式/范围不符")

    fingerprint = experiment_fingerprint(
        strategy_ref=cfg.strategy, card=card.id, model_dict=model,
        params={"strategy_params": params,
                "card_sha256": hashlib.sha256(card_bytes).hexdigest()},
        features=model["features"], **cfg.experiment)
    if not fingerprint["components"]["code"]["files"]:
        raise ValueError("experiment 策略闭包身份不可复算")
    if fingerprint["sha256"] != cfg.experiment_sha256:
        raise ValueError("experiment_sha256 与卡/策略/参数/冻结模型的装配指纹不符")
    loaded = strategy.with_model(model)       # immutable protocol: retain NEW instance
    if loaded is strategy or type(loaded) is not type(strategy):
        raise ValueError("with_model 必须返回同策略类型的新实例")
    validate_live_strategy(loaded)
    loaded._check_exit_rules_consistency()
    return loaded


def _load_live_strategy_v2(cfg: LiveConfig, strategy):
    """T237-5 第二段：schema v2 冻结模型的只读预检（LevelDecisionV2 策略族）。

    顺序（任一步失败即拒，不进下一步）：模型字节哈希 → JSON → `schema_version`
    恰为整数 2（v1 工件装到 V2 策略拒，不回退）→ 估计器须 `wald-v1`（v2a 尚无
    决策入口，12-01 裁决第 3 项）→ schema v2 全量校验（即 `load_model_v2` 的校验
    步；拆开只为让前两条拒绝指位）→ 策略/模型/配置身份 → 卡字节解析与
    卡↔模型↔策略交叉核对 → v2 闭包三处 `strategy_sha` 核对 → v2 装配指纹与
    `experiment_sha256` 比对 → `with_model_v2` 新实例 → 实盘出场校验 → 出场一致性。
    全程不 fit、不读行情、不取锁、不写心跳（在线 fittable 的拒绝在 main 之前段）。
    """
    from mt5quant.prob.artifact import load_model
    from mt5quant.prob.model_v2 import validate_model_v2
    from mt5quant.research.cards import validate_card
    from mt5quant.strategies.library.prob.fingerprint_v2 import (
        experiment_fingerprint_v2, verify_strategy_sha_v2,
    )
    from mt5quant.strategies.library.prob.level_decision import parse_hypothesis_pairs

    raw = load_model(cfg.model_path, expected_sha256=cfg.model_sha256)
    version = raw.get("schema_version") if isinstance(raw, dict) else None
    if isinstance(version, bool) or not isinstance(version, int) or version != 2:
        raise ValueError(
            "交叉 schema 拒载：V2 策略只装载 schema_version=2 的模型工件，收到 "
            f"schema_version={version!r}（v1 工件走 V1 策略入口，不静默回退）")
    estimator = raw.get("estimator")
    estimator_name = estimator.get("name") if isinstance(estimator, dict) else None
    if estimator_name != "wald-v1":
        raise ValueError(
            f"未支持的估计器 estimator.name={estimator_name!r}：V2 策略入口只实现 "
            "Wald（wald-v1），v2a 模型不得装成可决策策略（12-01 裁决第 3 项）")
    validate_model_v2(raw)
    model = raw
    params = strategy.validate_params(dict(cfg.params))
    if cfg.lookback_bars < strategy.required_data.lookback_bars:
        raise ValueError("lookback_bars 小于策略声明的预热下限")
    _require_model_equal("strategy.SYMBOLS", strategy.SYMBOLS, [cfg.symbol])
    _require_model_equal("strategy.TIMEFRAME", strategy.TIMEFRAME, cfg.timeframe.upper())
    _require_model_equal("required_data.timeframe", strategy.required_data.timeframe,
                         cfg.timeframe.upper())
    _require_model_equal("model.symbols", model["symbols"], [cfg.symbol])
    _require_model_equal("model.timeframe", model["timeframe"], cfg.timeframe.upper())

    # 卡字节只读一次：解析核对与进指纹的是同一份字节
    card_path = Path(cfg.card_path)
    card_bytes = card_path.read_bytes()
    card = validate_card(tomllib.loads(card_bytes.decode("utf-8")), source=str(card_path))
    if card.id != card_path.stem or not card.strategy:
        raise ValueError("card 文件名须与 id 一致，并显式绑定 strategy")
    for key, actual, want in (
            ("strategy", card.strategy, cfg.strategy),
            ("symbols", card.symbols, [cfg.symbol]),
            ("timeframe", card.timeframe, cfg.timeframe.upper()),
            ("evaluation_mode", card.evaluation_mode, "standard"),
            ("segment", card.segment, "validation"),
            ("id ↔ model.card", model.get("card"), card.id)):
        _require_model_equal(f"card.{key}", actual, want)
    if set(card.params) != set(params) or any(
            not any(_model_equal(value, candidate) for candidate in card.params[name])
            for name, value in params.items()):
        raise ValueError("params 与显式卡参数网格不符")
    prob = card.prob
    if not isinstance(prob, dict):
        raise ValueError("card 缺 [prob] 决策配置")
    card_expected = {
        "bracket": {"sl_atr": strategy.SL_ATR, "tp_atr": strategy.TP_ATR,
                    "horizon_bars": strategy.HORIZON_BARS},
        "situations": strategy.SITUATIONS,
        "features": strategy.FEATURES,
        "level_grid": strategy.LEVEL_GRID or {},
        "approach": asdict(strategy.APPROACH),
        "breakout_atr": strategy.BREAKOUT_ATR,
        "retest_window_bars": strategy.RETEST_WINDOW_BARS,
        "prior_strength": strategy.PRIOR_STRENGTH,
        "min_cell": strategy.MIN_CELL,
        "lb_z": strategy.LB_Z,
    }
    for key, value in card_expected.items():
        _require_model_equal(f"card.prob.{key}", prob.get(key), value)
    if parse_hypothesis_pairs(prob["hypotheses"]) != set(strategy._allowed_pairs_constant()):
        raise ValueError("card hypotheses 与策略常量的获准 allowed 集合不一致")

    verify_strategy_sha_v2(model=model, strategy_ref=cfg.strategy)
    fingerprint = experiment_fingerprint_v2(
        strategy_ref=cfg.strategy, card=card.id, model_dict=model,
        bars_meta=cfg.experiment["bars_meta"],
        cost_version=cfg.experiment["cost_version"],
        sessions_sha=cfg.experiment["sessions_sha"],
        params={"strategy_params": params,
                "card_sha256": hashlib.sha256(card_bytes).hexdigest()},
        features=model["features"]["names"],
        evaluator_sha=cfg.experiment.get("evaluator_sha"))
    if not fingerprint["components"]["code"]["files"]:
        raise ValueError("experiment 策略闭包身份不可复算")
    if fingerprint["sha256"] != cfg.experiment_sha256:
        raise ValueError("experiment_sha256 与卡/策略/参数/冻结模型的 v2 装配指纹不符")
    loaded = strategy.with_model_v2(model)     # 不可变协议：保留新实例
    if loaded is strategy or type(loaded) is not type(strategy):
        raise ValueError("with_model_v2 必须返回同策略类型的新实例")
    validate_live_strategy(loaded)
    loaded._check_exit_rules_consistency()
    return loaded


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---- T227（docs/reviews/2026-11-30-t224-t228-codex-ruling.md B 节，问题 B）----
# mt5live 里唯一一条 WARNING 是执行器 _requote_retry_once 在决定额外重试时发的。
# logging 缺省的 lastResort 句柄把它写到 stderr，角色的 .err 不空，正式检查判成
# 窗口内异常。运行器入口只给这一类可恢复的诊断配一个写到 stdout 的句柄
# （[<UTC 时刻>] WARNING <正文>），启动器和 supervisor 已把 stdout 重定向到角色日志。
# ERROR、CRITICAL、带回溯的记录保留原通道：照原来那样交给 root（root 没有 handler
# 时是 lastResort 的 stderr；monitor.py 第一次 logging.critical 之后是 basicConfig
# 装上的 stderr 句柄）。只路由 mt5live：mt5gw 的 warning 不在此列。等级不变。


class _WarningLineHandler(logging.Handler):
    """一行 ``[<UTC 时刻>] WARNING <正文>`` 到当时的 sys.stdout（启动器、supervisor
    的重定向和测试的捕获都看得见）。只接 WARNING 且不带回溯的记录。"""

    def emit(self, record):
        try:
            stamp = datetime.fromtimestamp(record.created, timezone.utc).isoformat()
            sys.stdout.write(f"[{stamp}] WARNING {record.getMessage()}\n")
            sys.stdout.flush()
        except Exception:   # logging 的约定：句柄里的异常不能外泄
            self.handleError(record)


class _RootPassthroughHandler(logging.Handler):
    """其余记录（ERROR 及以上、带回溯的）原样交给 root：和没配这个句柄之前
    一样，由 root 的 handler 或 lastResort 写 stderr。"""

    def emit(self, record):
        logging.getLogger().handle(record)


def route_recoverable_warnings_to_stdout() -> None:
    """mt5live 的 WARNING → 本进程 stdout；ERROR+ 和回溯 → root（原通道）。
    不再向上传播，避免 root 后来装上的 stderr 句柄再写一份。可重复调用。"""
    logger = logging.getLogger("mt5live")
    if any(getattr(h, "_t227_routed", False) for h in logger.handlers):
        return
    warnings = _WarningLineHandler(logging.WARNING)
    warnings.addFilter(lambda r: r.levelno == logging.WARNING and not r.exc_info)
    rest = _RootPassthroughHandler(logging.NOTSET)
    rest.addFilter(lambda r: r.levelno != logging.WARNING or bool(r.exc_info))
    warnings._t227_routed = rest._t227_routed = True
    logger.addHandler(warnings)
    logger.addHandler(rest)
    logger.propagate = False


def print_red(message: str) -> None:
    """启动日志标红（ANSI；不支持颜色的终端只是看不到红色，内容不变）。"""
    print(f"\033[31m{message}\033[0m", flush=True)


def find_gateway_config(override: str | None) -> str:
    if override:
        return override
    for name in ("config.json", "gateway.json"):
        if Path(name).exists():
            return name
    raise SystemExit("找不到网关配置（config.json / gateway.json），"
                     "请用 --gateway-config 指定")


# ---- R6/I5：点差模型加载（与 run_backtest.load_spread_model_cache 同口径） ----
# build_cost_model.py 的产物是缓存包装 {version, mode, watermarks, model,
# model_sha256, built_at_utc, [overshoot, overshoot_sha256]}，而
# SpreadModel.load 只认裸模型——直读包装会抛 bucket_tz=None（第六轮审核
# I5）。这里做等价加载：校验包装 version 与内容 sha 后取内层模型重建；
# 旧裸模型文件（SpreadModel.save 直写）保持兼容。

_SPREAD_REBUILD_HINT = ("重跑 scripts/build_cost_model.py 重建"
                        " data/costs/spread_model.json")


def _canonical_json_sha256(payload: dict) -> str:
    """模型负载的规范 sha256（与 run_backtest.canonical_json_sha256 同一
    算法：sort_keys + 紧致分隔符——等价 dict 同哈希，校验才有意义）。"""
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()


def load_spread_model_for_live(path: str, symbol: str) -> SpreadModel:
    """加载点差模型：兼容 build_cost_model.py 的缓存包装（v1/v2）与旧
    裸模型文件（R6/I5）。

    - 缓存包装（有 model 键）：校验 version ∈ {1, 2}、model_sha256 与
      内层负载一致、bucket_tz 口径，然后从内层负载重建 SpreadModel；
      品种必须已在模型中（fail-fast，与 run_backtest 同口径）；
    - 裸模型（有 per_symbol 键）：SpreadModel.load（旧文件兼容）。

    任何校验不过 → ValueError，报错指路 build_cost_model.py（绝不静默）。
    """
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(
            f"点差文件 {path} 不可读（{e}）——{_SPREAD_REBUILD_HINT}") from e
    if not isinstance(doc, dict):
        raise ValueError(f"点差文件 {path} 顶层须为对象"
                         f"——{_SPREAD_REBUILD_HINT}")
    if "model" in doc:
        version = doc.get("version")
        if version not in (1, 2):
            raise ValueError(
                f"点差缓存 {path} version={version!r} 不受支持（当前 1/2）"
                f"——{_SPREAD_REBUILD_HINT}")
        try:
            payload = doc["model"]
            sha = doc["model_sha256"]
        except KeyError as e:
            raise ValueError(
                f"点差缓存 {path} 缺键 {e}——{_SPREAD_REBUILD_HINT}") from e
        if _canonical_json_sha256(payload) != sha:
            raise ValueError(
                f"点差缓存 {path} 的 model_sha256 与模型内容不一致"
                f"（文件被改动或写坏）——{_SPREAD_REBUILD_HINT}")
        if payload.get("bucket_tz") != BUCKET_TZ:
            raise ValueError(
                f"点差缓存 bucket_tz={payload.get('bucket_tz')!r}"
                f"（缺标注=UTC 分桶的旧文件），与纽约本地小时口径不兼容"
                f"——{_SPREAD_REBUILD_HINT}")
        try:
            per = {s: {int(h): SpreadStat(**st) for h, st in hours.items()}
                   for s, hours in payload["per_symbol"].items()}
            overall = {s: float(v)
                       for s, v in payload["overall_median"].items()}
            model = SpreadModel(per, overall,
                                mode=payload.get("mode", "absolute"),
                                sampling=payload.get("sampling", "tick"))
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(
                f"点差缓存 {path} 模型负载非法（{e}）"
                f"——{_SPREAD_REBUILD_HINT}") from e
        if symbol not in per:
            raise ValueError(
                f"{symbol} 不在点差缓存中（缓存品种：{sorted(per)}）"
                f"——{_SPREAD_REBUILD_HINT}")
        return model
    if "per_symbol" in doc:
        return SpreadModel.load(path)   # 旧裸模型文件（SpreadModel.save 直写）
    raise ValueError(
        f"点差文件 {path} 既不是缓存包装（缺 model 键）也不是裸模型"
        f"（缺 per_symbol 键）——{_SPREAD_REBUILD_HINT}")


# ---- R6/C3：每策略影子状态文件 ----

def paper_state_file(live_dir: str, magic: int) -> str:
    """本策略的影子状态文件路径（paper/state-<magic>.json）。

    检测到旧版单文件 paper/state.json（多运行器互相覆盖的失效布局）时
    标红告警——旧文件不再读写，提示人工核对后归档。
    """
    state_file = paper_state_path(live_dir, magic)
    legacy = os.path.join(live_dir, PAPER_STATE_RELPATH)
    if os.path.exists(legacy):
        print_red(
            f"⚠ 检测到旧版影子状态 {legacy}（单文件多写者布局已停用，"
            "不再读写）——本策略状态改落 "
            f"{state_file}；旧文件请人工核对后归档/删除")
    return state_file


# ---- R10/T58（契约 C-4）：网关重连标记 ----

class GatewayReconnectWatch:
    """网关调用失败后的下一次成功调用记一行
    ``gateway_reconnected prev_failure=<kind>``（kind=失败类型，异常类名）。

    - 判定只在 live_runner.py 内：包在 ``gw.market`` 外层（quote/bars 是
      运行器每轮必经的网关调用），不改 src/mt5live/runner.py 与 mt5gw；
    - 只在"失败 → 成功"的跳变时打标（每次故障段恰一行）；幂等不设标记
      ——验收（demo_check）由 deals/orders 与决策日志推导（同 bar 同
      magic 无重复开仓请求）；
    - 离线模式（--offline）无网关，不装配本表。
    """

    def __init__(self):
        self.prev_failure: str | None = None

    def note_failure(self, exc: BaseException) -> None:
        self.prev_failure = type(exc).__name__

    def note_success(self) -> None:
        if self.prev_failure is None:
            return
        kind, self.prev_failure = self.prev_failure, None
        print(f"[{now_utc().isoformat()}] gateway_reconnected "
              f"prev_failure={kind}", flush=True)

    def wrap_market(self, market):
        """返回包了重连记账的行情服务替身（quote/bars 逐调用记账，
        其余属性透传原对象）。"""
        watch = self

        class _TrackedMarket:
            def quote(self, symbol):
                try:
                    q = market.quote(symbol)
                except Exception as exc:
                    watch.note_failure(exc)
                    raise
                watch.note_success()
                return q

            def bars(self, symbol, timeframe, count, *, end_pos=0):
                try:
                    rows = market.bars(symbol, timeframe, count,
                                       end_pos=end_pos)
                except Exception as exc:
                    watch.note_failure(exc)
                    raise
                watch.note_success()
                return rows

            def __getattr__(self, name):
                return getattr(market, name)

        return _TrackedMarket()


# ---- T220：换日停报段内的缺口跳过（一个缺口网格记一次） ----

def note_rollover_gap(live_dir: str, gap: RolloverGap, *, magic: int,
                      now: datetime) -> str:
    """一个缺口网格的一行日志 + 一条记录类告警（ROLLOVER_GAP_SKIP）。

    返回日志文本（调用方加轮次时间戳打印）并写告警。告警通道写不进去时只
    返回日志文本，不让一条记录把运行器打崩（同 HeartbeatWriter）。措辞里
    不出现"决策异常"这类字样：正式检查把它们当 runner 日志异常。
    """
    window = f"[{gap.window[0].isoformat()}, {gap.window[1].isoformat()})"
    text = (f"换日停报段缺口跳过 magic={magic}：{gap.symbol} {gap.timeframe} "
            f"收盘网格={gap.close_time.isoformat()} 期望bar="
            f"{gap.expected_open.isoformat()}（停报段内没有行情，这根 bar 不存在）"
            f" 最新已收盘bar={gap.latest_bar.isoformat()} "
            f"报价时刻={gap.quote_time.isoformat()} 停报段={window}"
            "——只跳过这个网格点，不产生策略信号和策略订单；"
            "执行器照常轮询，本轮照常收尾")
    try:
        append_alert(live_dir, ALERT_ROLLOVER_GAP_SKIP,
                     f"runner-{magic} {text}", now)
    except OSError as exc:
        return f"{text}（告警写入失败：{type(exc).__name__}: {exc}）"
    return text


def build_executor_stack(trading, account, market, *, cfg: LiveConfig,
                         strategy, args, live_dir: str, specs_path: str,
                         gw, gate_account=None) -> LiveExecutor | None:
    """执行器 + 风控闸门 + 定手数装配（实跑与影子盘共用同一套接线，
    C1/M2/M10 全套；T34 起 trading/account 可为 PaperBroker）。

    gate_account：闸门的账户视图（缺省 = account）。R7/N-C2：--paper 装配
    传 paper 目录的 PaperAccountView 聚合视图——闸门看**账户整体**（跨
    magic 的持仓/成交/日亏，单次 snapshot 一致快照），执行器/定手数仍用
    本策略账户（每策略只执行自己的决策）。

    返回 None = 配置不可恢复（已打印并关闭网关），调用方以退出码 2 结束。
    """
    try:
        risk_cfg = load_risk_config(args.risk_config)
    except RiskConfigError as e:
        print(f"× 风控配置不合法：{e}")
        if gw is not None:
            gw.shutdown()
        return None
    from mt5live.riskproc import load_default_session_policy
    session_policy = load_default_session_policy(args.sessions_config)
    spread_model = None
    if (not args.no_spread_gate and args.spread_model
            and os.path.exists(args.spread_model)):
        try:
            spread_model = load_spread_model_for_live(args.spread_model,
                                                      cfg.symbol)
        except (OSError, ValueError) as e:
            print(f"× 点差模型加载失败：{e}")
            if gw is not None:
                gw.shutdown()
            return None
    process = RiskProcess(risk_cfg, live_dir=live_dir,
                          session_policy=session_policy)
    gate = RiskGate(process, account=(gate_account if gate_account is not None
                                      else account), market=market,
                    specs_path=specs_path, live_dir=live_dir,
                    spread_model=spread_model,
                    session_policy=session_policy, clock=now_utc)
    sizer = (None if cfg.volume_lots is not None else
             LiveSizer(RiskSizing(cfg.risk_fraction, basis="equity"),
                       account=account, specs_path=specs_path))
    adapter = ExecutionAdapter(
        trading, account, market,
        symbol=cfg.symbol, magic=cfg.magic, deviation=cfg.deviation)
    return LiveExecutor(
        adapter, symbol=cfg.symbol, magic=cfg.magic, live_dir=live_dir,
        rules=strategy.exit_rules, gate=gate, sizer=sizer)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="mt5live 信号运行器")
    p.add_argument("--config", required=True, help="live.toml 路径")
    p.add_argument("--data-dir", default=None, help="覆盖 data_root 与心跳目录，固定部署共用数据根")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="跑一轮即退出")
    mode.add_argument("--loop", action="store_true", help="常驻轮询")
    p.add_argument("--dry-run", action="store_true",
                   help="不下单：无 --offline 时连真实终端只读行情")
    p.add_argument("--offline", action="store_true",
                   help="干跑离线模式：不连 MT5，K 线读 parquet（仅配合"
                        " --dry-run；C2 之后 parquet 只服务于此）")
    p.add_argument("--paper", action="store_true",
                   help="影子券商模式（T34/D26）：PaperBroker 本地模拟成交"
                        "（状态按策略落 {data_root}/live/paper/"
                        "state-<magic>.json——多运行器各写各的；风控/对账"
                        "进程用 --paper-state 指 paper 目录聚合读），闸门看"
                        "paper 目录聚合视图（账户整体，R7/N-C2）、定手数/"
                        "意图/对账/风控/全平协议全链路照常；绝不连"
                        "真实下单通道。行情源：真终端；配 --offline 用合成"
                        "报价（BarQuoteMarket）")
    p.add_argument("--paper-balance", type=float, default=10_000.0,
                   help="影子账户初始余额 USD（默认 10000；已有状态文件时"
                        "以文件为准）")
    p.add_argument("--paper-spread", type=float, default=0.2,
                   help="离线影子冒烟的合成点差（bid/ask = 最新 bar 收盘价"
                        "∓spread/2；默认 0.2）")
    p.add_argument("--poll-interval", type=float, default=2.0,
                   help="轮询间隔秒（默认 2.0）")
    p.add_argument("--gateway-config", default=None,
                   help="网关配置路径（默认找 config.json / gateway.json）")
    p.add_argument("--risk-config", default="config/risk.toml",
                   help="风控配置 TOML（RiskGate/RiskProcess 用）")
    p.add_argument("--sessions-config", default=None,
                   help="config/sessions.toml 路径（缺省用仓库默认）")
    p.add_argument("--spread-model", default="data/costs/spread_model.json",
                   help="点差模型文件（点差闸门；兼容 build_cost_model.py "
                        "的缓存包装与旧裸模型文件——R6/I5；实盘缺文件拒绝"
                        "启动，除非 --no-spread-gate）")
    p.add_argument("--no-spread-gate", action="store_true",
                   help="显式关闭点差闸门（T33/L3：实盘默认缺点差模型必须"
                        "拒启动；开启本开关会打红色警告）")
    p.add_argument("--stale-quote-s", type=float, default=120.0,
                   help="报价陈旧阈值秒（超过=休市静默跳过，默认 120）")
    p.add_argument("--max-wait-s", type=float, default=10.0,
                   help="等终端出新 bar 的重试预算秒（默认 10）")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    route_recoverable_warnings_to_stdout()   # T227：入口处配好，先于任何 mt5live 日志
    try:
        cfg = load_config(args.config)
        if args.data_dir is not None:
            cfg = replace(cfg, data_root=os.path.abspath(args.data_dir), heartbeat_path=None)
    except ModelConfigError as exc:
        print(f"模型配置预检失败：{exc}")
        return 2
    except Exception as exc:
        # A parseable fittable config can fail a legacy field before the missing
        # model group is checked. Classify it without retrying or entering guard.
        if isinstance(exc, ParsedConfigError) and isinstance(exc.strategy_ref, str):
            try:
                fittable = getattr(load_strategy(exc.strategy_ref), "fittable", False)
            except Exception:
                fittable = False       # Unidentified legacy errors keep monitor evidence.
            if fittable:
                print(f"模型配置预检失败：{ModelConfigError(str(exc))}")
                return 2
        def invalid():
            return load_config(args.config)
        return guarded_main("runner", os.path.join(args.data_dir or "data", "live"),
                            args.poll_interval, invalid)
    try:
        cls = load_strategy(cfg.strategy)
    except Exception as exc:
        if cfg.model_path is not None:
            print(f"模型策略预检失败：{exc}")
            return 2
        # Legacy H startup exceptions still have guarded_main fatal evidence.
        def invalid_strategy(error=exc):
            raise error
        return guarded_main(f"runner-{cfg.magic}", os.path.join(cfg.data_root, "live"),
                            args.poll_interval, invalid_strategy)
    strategy = None
    if getattr(cls, "fittable", False) or cfg.model_path is not None:
        try:
            if getattr(cls, "fittable", False) and not (
                    args.paper and args.dry_run and args.offline):
                raise ValueError(
                    "fittable 在线模型尚无独立 release；仅允许 --paper --dry-run --offline "
                    "合成装配验证。哈希/自填批准不构成研究或部署许可")
            strategy = load_live_strategy(cfg, strategy_cls=cls)
        except Exception as exc:
            print(f"模型策略预检失败：{exc}")
            return 2
    return guarded_main(f"runner-{cfg.magic}", os.path.join(cfg.data_root, "live"),
                        args.poll_interval,
                        lambda: _run(args, cfg, strategy if strategy is not None else cls()))


def _run(args, cfg: LiveConfig, strategy) -> int:
    # T222：本运行器的启动时刻——冷启动放行要求风控的那一轮账户检查不早于它
    started_at = now_utc()
    if args.offline and not args.dry_run:
        print("× --offline 只能配合 --dry-run 使用（实盘必须有终端行情源）")
        return 2
    validate_live_strategy(strategy)          # M1：旧非 fittable 拒绝仍经监控记录

    # T33/L3：实盘（会下真实单的模式）缺点差模型文件 → 拒绝启动——点差
    # 闸门不能静默关闭；确要关闭必须显式 --no-spread-gate（启动日志标红）。
    # 影子模式（--paper）不下真实单：缺模型只标红警告。检查放在连接网关
    # 之前（fail-fast，不占终端）。
    if not args.dry_run and not args.paper:
        if args.no_spread_gate:
            print_red(f"⚠ 点差闸门已用 --no-spread-gate 显式关闭"
                      f"（--spread-model={args.spread_model!r} 不加载）——"
                      "点差失控时不会拒单，风险自负")
        elif not args.spread_model or not os.path.exists(args.spread_model):
            print_red(
                f"× 实盘找不到点差模型文件：{args.spread_model!r}——点差闸门"
                "不能静默关闭（T33/L3）。重建 data/costs/spread_model.json"
                "（scripts/build_cost_model.py）或用 --spread-model 指向有效"
                "文件；确要关闭须显式 --no-spread-gate")
            return 2
    elif (args.paper and not args.no_spread_gate
            and (not args.spread_model
                 or not os.path.exists(args.spread_model))):
        print_red(
            f"⚠ 影子模式缺点差模型文件：{args.spread_model!r}——点差闸门将"
            "关闭（模拟成交无真实风险；全链路演练建议重建 data/costs/"
            "spread_model.json 或用 --spread-model 指向有效文件）")

    heartbeat = default_heartbeat_path(cfg)
    live_dir = os.path.join(cfg.data_root, "live")
    specs_path = os.path.join(cfg.data_root, "specs", "latest.json")

    # H-05 + H2-01（1C，R6）：会下单的模式启动即取进程锁，第二份运行器
    # 拿不到锁直接拒绝（rc=3），且第一道拒绝发生在连接网关之前。锁按
    # **身份**互斥（审计 H2-01：锁随 live_dir 定位不足以证明不同数据目录
    # 下的同账户同 magic 互斥）：
    # - 实跑：连接前先取 magic-only 临时锁（OS 状态目录
    #   %LOCALAPPDATA%\mt5-trading-plus\locks，防同 magic 双启动竞速）；
    #   网关连接读到 server/login 后升级为 sha256(server|login|magic)[:16]
    #   身份锁并释放临时锁——不同数据目录的同账户同 magic 在此互斥；
    # - 影子盘（--paper）：不下真实单、无账户身份——沿用数据目录内
    #   runner-<magic>.lock（防同目录双开写坏 paper 状态）；
    # - dry-run 不下单不持锁（只读观察可以并行）。
    lock = None          # 身份锁（实跑）/ 目录锁（影子盘）
    legacy_lock = None   # 实跑兼容旧版 data/live/runner-<magic>.lock
    temp_lock = None     # 实跑连接前的 magic-only 临时锁
    if args.paper or not args.dry_run:
        if args.paper:
            lock = MagicInstanceLock(os.path.join(
                live_dir, f"runner-{cfg.magic}.lock"))
            temp = lock
        else:
            temp_lock = MagicInstanceLock(
                runner_lock_path(magic_lock_key(cfg.magic)))
            temp = temp_lock
        if not temp.acquire():
            print(f"× magic={cfg.magic} 的运行器已在运行"
                  f"（{temp.path} 被持有）——第二份运行器拒绝启动"
                  "（同 magic 单实例；先停旧实例或换 magic）")
            return 3

    gw = None
    executor = None
    paper = None
    market = None
    quote_fn = None
    if args.offline:
        if args.paper:
            # 影子离线冒烟：报价由 parquet 最新 bar 收盘价合成（T34）
            market = BarQuoteMarket(cfg.data_root, symbol=cfg.symbol,
                                    timeframe=cfg.timeframe,
                                    spread=args.paper_spread)

            def quote_fn(symbol):        # noqa: F811 — 装配后的行情源
                q = market.quote(symbol)
                return q.bid, q.ask

        runner = SignalRunner(cfg, strategy, bars_loader=load_bars,
                              clock=now_utc, quote_fn=quote_fn)
    else:
        from mt5gw import MT5Gateway  # 延迟导入：离线干跑不触终端

        gw = MT5Gateway.from_config_file(
            find_gateway_config(args.gateway_config))
        # T209：启动时交易终端可能还没起来（全灭之后由看护任务拉起）。按断线处理：
        # 每轮写心跳、有 DISCONNECTED 段，连续 15 分钟以 78 退出；不写 fatal halt。
        # 心跳写入器只建一个：它的连续失败计数要跨多次写入累计，写不进去时才发得出告警。
        waiting_writer = HeartbeatWriter(heartbeat, config=cfg, alert_dir=live_dir)
        rc = wait_for_gateway(
            gw, live_dir, f"runner-{cfg.magic}",
            lambda: waiting_writer.write(error="waiting_for_terminal"),
            retry_s=args.poll_interval)
        if rc is not None:
            for held in (temp_lock, lock):
                if held is not None:
                    held.release()
            temp_lock = lock = None
            gw.shutdown()
            return rc
        if not args.dry_run and not args.paper:
            # H2-01（1C，R6）：连接后升级身份锁（server|login|magic）——
            # 不同数据目录的同账户同 magic 在此互斥；拿不到即拒绝启动。
            # 账户状态读不出（fail-closed）同样拒绝：无身份不交易。
            try:
                acct = gw.account.state()
            except Exception as e:
                print(f"× 账户状态读取失败，无法取得身份锁：{e}")
                if temp_lock is not None:
                    temp_lock.release()
                    temp_lock = None
                gw.shutdown()
                return 3
            # 3B（F1）：runner 启动时二次确认 trade_mode=0（模拟盘）——
            # 防止 demo_run.ps1 预检后 gateway.json 被换；非 DEMO → 零下单退出
            if getattr(acct, "trade_mode", None) != 0:
                print(f"× 账户 trade_mode={getattr(acct, 'trade_mode', '?')}"
                      "≠0（非模拟盘）——runner 启动时二次确认失败，零下单退出"
                      "（3B/runbook §1a）")
                if temp_lock is not None:
                    temp_lock.release()
                    temp_lock = None
                gw.shutdown()
                return 3
            lock = MagicInstanceLock(runner_lock_path(
                instance_lock_key(acct.server, acct.login, cfg.magic)))
            if not lock.acquire():
                print(f"× 账户 {acct.server}/{acct.login} magic={cfg.magic} "
                      f"的运行器已在运行（{lock.path} 被持有）——第二份运行器"
                      "拒绝启动（H2-01 跨数据目录身份互斥；先停旧实例）")
                if temp_lock is not None:
                    temp_lock.release()
                    temp_lock = None
                gw.shutdown()
                return 3
            print(f"身份锁已取得：{lock.path}")
            # 跨版本升级保护：旧版 runner 只持有 data/live/runner-<magic>.lock，
            # 不知道 OS 身份锁。新版本同时取得旧路径锁，确保同一 data_root
            # 上仍运行的旧进程会阻止升级后的第二实例；不同 data_root 则由
            # 上面的 server|login|magic 身份锁互斥。
            legacy_lock = MagicInstanceLock(os.path.join(
                live_dir, f"runner-{cfg.magic}.lock"))
            if not legacy_lock.acquire():
                print(f"× 检测到同一数据目录仍有旧版/并行 runner 持锁："
                      f"{legacy_lock.path}——拒绝升级启动，请先停止旧进程")
                lock.release()
                lock = None
                if temp_lock is not None:
                    temp_lock.release()
                    temp_lock = None
                gw.shutdown()
                return 3
            temp_lock.release()
            temp_lock = None
        # R10/T58（C-4）：行情服务包重连记账——quote/bars 每轮必经的网关
        # 调用失败后，下一次成功调用记 gateway_reconnected 日志行
        reconnect = GatewayReconnectWatch()
        market = reconnect.wrap_market(gw.market)

        def quote_fn(symbol):            # noqa: F811 — 装配后的行情源
            q = market.quote(symbol)
            return q.bid, q.ask

        # T220：换日停报段内的缺口跳过——停报段的锚点和风控闸门读同一份换日配置、
        # 用同一个装载函数（load_default_session_policy：先看 --sessions-config 指的
        # 路径，不存在就退回仓库的 config/sessions.toml，再退回当前目录下的同名文件）。
        # 这份配置用不了——三个候选都不存在（RiskConfigError），或者内容非法
        # （SessionConfigError）——就不启用缺口跳过，缺 bar 照旧报"数据滞后"：干跑
        # 没有执行器和风控闸门，之后不再读这份配置，照常运行；实跑模式的执行器装配
        # 随后会以同一个错误启动失败（与改动前一样）。
        from mt5data.sessions import SessionConfigError
        from mt5live.riskproc import load_default_session_policy
        try:
            session_policy = load_default_session_policy(args.sessions_config)
        except (RiskConfigError, SessionConfigError) as exc:
            session_policy = None
            print_red(f'⚠ 换日配置用不了，停报段内缺 bar 的例外不启用'
                      f'（缺 bar 照旧按"数据滞后"处理）：{exc}')
        source = TerminalBarsSource(
            market, stale_quote_s=args.stale_quote_s,
            max_wait_s=args.max_wait_s, clock=now_utc,
            session_policy=session_policy)
        runner = SignalRunner(
            cfg, strategy,
            bars_loader=terminal_bars_loader(
                source, n=default_compute_window_bars(cfg.lookback_bars)),
            clock=now_utc, quote_fn=quote_fn)

    if args.paper:
        # T34 影子券商（决策 D26）：PaperBroker 替换真实 trading/account
        # （同一对象充当两个角色），market 仍是上面的行情源；其余链路——
        # 闸门、定手数、意图、对账、风控、全平协议——全部照常，只有成交
        # 是模拟的。R6/C3：状态按策略隔离，经 fileio 原子落
        # {live_dir}/paper/state-<magic>.json（多运行器各写各的、票号
        # 区间按 magic 派生不撞号），重启恢复；风控/对账进程用
        # --paper-state 指向 paper 目录每轮聚合读取。
        try:
            contract_sizes = load_contract_sizes(specs_path)
        except (OSError, ValueError) as e:
            print(f"× 合约快照不可用：{e}——影子券商的盈亏换算需要 "
                  f"{specs_path}（先跑 scripts/snapshot_specs.py）")
            if gw is not None:
                gw.shutdown()
            return 2
        paper_state = paper_state_file(live_dir, cfg.magic)  # 旧布局检测在内
        paper = PaperBroker(
            market, state_path=paper_state,
            contract_sizes=contract_sizes, balance=args.paper_balance,
            magic=cfg.magic)
        # R7/N-C2：闸门看**账户整体**——paper 目录的聚合视图（全部
        # state-<magic>.json，单次 snapshot 一致快照；读失败显式
        # DataUnavailableError → 执行器 risk_gate_error fail-closed）。
        # B 策略的闸门能看到 A 的持仓（max_positions_per_symbol 等账户级
        # 规则跨 magic 生效）；执行器/定手数仍用本策略 PaperBroker——
        # 每策略只执行自己的决策。本策略状态文件已随 PaperBroker 构造
        # 落盘，聚合视图至少含本策略（构造不会因空目录失败）。
        gate_view = PaperAccountView(
            os.path.join(live_dir, PAPER_STATE_DIR_RELPATH),
            alert_dir=live_dir)
        executor = build_executor_stack(
            paper, paper, market, cfg=cfg, strategy=strategy, args=args,
            live_dir=live_dir, specs_path=specs_path, gw=gw,
            gate_account=gate_view)
        if executor is None:
            if lock is not None:
                lock.release()     # H-05：装配失败的早退同样释锁
            if legacy_lock is not None:
                legacy_lock.release()
            if temp_lock is not None:
                temp_lock.release()
            return 2
    elif not args.dry_run:
        # 实跑：执行器 + 风控闸门 + 定手数（C1/M2/M10 全套接线）
        #（market 用包了 C-4 重连记账的替身——闸门点差检查/执行器参考价
        #  的 quote 调用同样计入网关健康判定）
        executor = build_executor_stack(
            gw.trading, gw.account, market, cfg=cfg, strategy=strategy,
            args=args, live_dir=live_dir, specs_path=specs_path, gw=gw)
        if executor is None:
            if lock is not None:
                lock.release()     # H-05：装配失败的早退同样释锁
            if legacy_lock is not None:
                legacy_lock.release()
            if temp_lock is not None:
                temp_lock.release()
            return 2

    sizing_desc = (f"固定 {cfg.volume_lots} 手" if cfg.volume_lots is not None
                   else f"按风险 {cfg.risk_fraction}")
    if args.paper:
        mode_desc = "[paper offline]" if args.offline else "[paper]"
    else:
        mode_desc = ("[dry-run offline]" if args.offline
                     else "[dry-run]" if args.dry_run else "[LIVE]")
    print(f"mt5live 启动：{cfg.symbol} {cfg.timeframe} magic={cfg.magic} "
          f"strategy={cfg.strategy} lookback={cfg.lookback_bars} "
          f"手数={sizing_desc} {mode_desc}")
    if paper is not None:
        st = paper.state()
        print(f"    影子账户：state={paper_state_path(live_dir, cfg.magic)}"
              f" balance={st.balance:.2f} equity={st.equity:.2f}"
              f" 持仓 {len(paper.positions())} 张"
              "（风控/对账进程：--paper-state 指向 paper 目录聚合读取）",
              flush=True)
    # T33/M1：心跳写入失败不退出（记日志下一轮重试，连续 3 次写告警）——
    # PermissionError 不再杀进程、随后心跳超时全局停机
    hb_writer = HeartbeatWriter(heartbeat, config=cfg, alert_dir=live_dir)
    # T209：实跑模式每个决策轮读一次终端的算法交易开关（trade_allowed /
    # tradeapi_disabled）。影子盘和干跑不下真实单，不检查。
    algo = (AlgoTradingWatch(gw, live_dir)
            if gw is not None and not args.paper and not args.dry_run and not args.offline
            else None)
    # T222：全新启动（本 magic 零持仓、零挂单，执行日志里没有待恢复的未决项）的常驻
    # 运行器，在第一次 decide() 之前有界地等独立风控完成一轮账户检查（上限 60 秒，
    # 单调钟）。等的是每个决策轮的开头（StartupWait.blocking），等待期间不调 decide()
    # ——decide() 一产出决策就把网格点消费掉了，闸门拦不住。已有仓位、挂单或未决执行
    # 的不等待；核实不了账户也不算冷启动；--once 不是常驻运行器，不等待。
    startup_wait = None
    if args.loop and executor is not None and executor.is_cold(now_utc()):
        startup_wait = StartupWait(live_dir=live_dir, magic=cfg.magic,
                                   started_at=started_at)
        # T222（评审 R2）：到期结束的只是"不消费网格点的等待"，不是对独立风控的要求。
        # 把 risk_ready 挂到风控闸门的附加判活上：到期之后、独立风控就绪之前，开仓腿
        # 照旧被闸门按"独立监控不可用"拒（RISK_HEALTH、RISK_REJECT），平仓不受影响；
        # 就绪的那一刻 StartupWait 自己把它摘掉。
        if executor.gate is not None:
            startup_wait.attach(executor.gate)
    try:
        skips_logged = runner.market_closed_skips
        # T220：同一进程里同一缺口网格只记一次。运行器本身只消费一个网格点
        # 一次；这里再兜一道——墙钟回拨让同一个网格点被重新评估时也不重复告警
        gap_noted: set[datetime] = set()
        while True:
            reset_watchdog(args.poll_interval)
            now = now_utc()
            decision = None
            error = None
            cycle_complete = True
            algo_blocked = False
            if paper is not None:
                # T34：每轮先按实时 bid/ask 检查 SL/TP（触发即平、成交带
                # reason），再进执行器轮——保护性出场同轮就被识别为
                # external_exit（意图=实际净持仓，对账不暂停）
                protective = paper.poll_protective(now)
                if protective:
                    print(f"[{now.isoformat()}] [paper] 保护性出场 "
                          f"{len(protective)} 笔：" + "；".join(
                              f"#{d.position_id} reason={d.reason} "
                              f"price={d.price} pnl={d.profit:+.2f}"
                              for d in protective), flush=True)
            try:
                if algo is not None and not algo.allowed(now):
                    algo_blocked = True     # T209：终端不允许算法交易——本轮不决策、不开仓
                elif startup_wait is not None and startup_wait.blocking(
                        now, lambda text: print(f"[{now.isoformat()}] {text}",
                                                flush=True)):
                    # T222：冷启动等待期间不调用 decide()——一个网格点也不消费。执行器
                    # 的无决策轮和这一轮的心跳照常（见下）。放行或到期的那一轮照常决策；
                    # 到期之后 blocking() 一直是 False，但每轮仍调它：独立风控就绪了它
                    # 才摘掉闸门上的附加判活（评审 R2）。
                    decision = None
                else:
                    decision = runner.decide()
            except MarketClosedError:
                pass   # 理论上 runner 已捕获；双保险不刷错误
            except NotConnectedError as exc:
                # T141（第十六轮计划）：断线——本轮无决策；进程不退出，
                # 心跳照写（降级在途：风控据此不把断线误判成运行器死亡而
                # 全局停机）；网关按 5/10/30/60 秒退避重连，恢复后下个
                # 网格点照常决策。连续 15 分钟的容忍与专用退出码在风控/
                # 对账进程（supervisor 接管），运行器不因断线退出。
                error = f"NotConnectedError: {exc}"
                print(f"[{now.isoformat()}] 断线（进程不退出，等待重连）："
                      f"{error}", flush=True)
            except Exception as exc:   # 决策侧异常：记录并继续（数据滞后等可自愈）
                cycle_complete = False
                error = f"{type(exc).__name__}: {exc}"
                print(f"[{now.isoformat()}] 决策异常：{error}", flush=True)
            if runner.market_closed_skips != skips_logged:
                skips_logged = runner.market_closed_skips
                print(f"[{now.isoformat()}] 休市跳过 {skips_logged}："
                      f"{getattr(runner, '_last_market_closed', '')}",
                      flush=True)
            gap = runner.last_gap_skip
            if gap is not None and gap.close_time not in gap_noted:
                gap_noted.add(gap.close_time)
                print(f"[{now.isoformat()}] " + note_rollover_gap(
                    live_dir, gap, magic=cfg.magic, now=now), flush=True)
            if decision is not None:
                print(f"[{decision.decided_at.isoformat()}] 决策 "
                      f"{decision.decision_id}：signal={decision.signal} "
                      f"target={decision.target_position} "
                      f"volume={decision.volume_lots} "
                      f"bid={decision.quote_bid} ask={decision.quote_ask} "
                      f"atr={decision.atr} sl={decision.sl} tp={decision.tp}",
                      flush=True)
            if executor is not None and algo_blocked:
                # T209：不调用执行器（不开仓，也不发单）；心跳照写，恢复后下一轮照常。
                error = "algo_trading_disabled: 终端不允许算法交易，本轮不开仓"
                print(f"[{now.isoformat()}] {error}", flush=True)
            elif executor is not None:
                try:
                    rr = executor.poll(decision, now)
                except TradeRejectedError as tre:
                    # T140（第十六轮 O16-2）：executor.poll 的确定态拒单路径
                    # 不再整进程退出——执行器主路径已改为返回 rejected 回报
                    #（journal/意图/告警均已落盘），这里兜底捕获未被包住的
                    # 路径（flatten/只平仓腿等）。订单确定未成交：心跳继续，
                    # 下一 bar 正常决策；连续被拒由执行器写 pause 只暂停该
                    # 策略。状态未知（OrderResultUnknownError）仍走下面的
                    # 兜底重抛退出，交给重启核对。
                    error = f"order_rejected: {tre}"
                    rr = None
                    print(f"[{now.isoformat()}] 确定态拒单（进程不退出，"
                          f"下一 bar 重新决策）：{error}", flush=True)
                except NotConnectedError as exc:
                    # T141 兜底：执行器已把断线路径落成 blocked 回报（含
                    # journal/意图处理），这里兜住任何残余上抛（如发送后
                    # 意图回写时的断线）——不退出进程，心跳照写。
                    error = f"broker_unavailable: NotConnectedError: {exc}"
                    rr = None
                    print(f"[{now.isoformat()}] 断线（进程不退出，等待重连）："
                          f"{error}", flush=True)
                except Exception:
                    # No completed-loop heartbeat on an interrupted execution.
                    # guarded_main records traceback and exit evidence.
                    raise
                if rr is not None:
                    # T227：执行回报和订单子行带可解析的事件时刻（行首 [ISO]，运行器
                    # 自己的时间戳写法），缩进、笔数、原因、部分成交标注照旧。正式检查器
                    # 以此把它们当带时刻的事件读，不再按无时间戳的行判证据无效。
                    stamp = now_utc().isoformat()
                    print(f"[{stamp}]     执行 {rr.action}：net {rr.net_before} → "
                          f"{rr.net_after}，{len(rr.orders)} 笔请求"
                          + (f"（{rr.error}）" if rr.error else ""), flush=True)
                    for o in rr.orders:
                        print(f"[{stamp}]       {o.kind} ticket={o.ticket} "
                              f"vol={o.filled_volume}/{o.requested_volume} "
                              f"price={o.price}"
                              f"{' [部分成交]' if o.partial else ''}", flush=True)
                    if rr.error:
                        error = rr.error
                        # H2-02（2C）：券商不可用/风控取数异常 → 本轮不写
                        # 心跳（持续不可用由心跳超时全局停机兜底）。T141
                        # 例外：断线（NotConnectedError）时进程活着、降级
                        # 在途——心跳照写，15 分钟容忍交给风控/对账进程的
                        # 专用退出码与 supervisor。
                        if ((rr.action == "blocked_broker_unavailable"
                             and "NotConnectedError" not in rr.error)
                                or "risk_gate_error:" in rr.error):
                            cycle_complete = False
            elif decision is not None:
                print("    [dry-run] 不下单", flush=True)
            if cycle_complete:
                hb_writer.write(decision=decision, error=error,
                                dry_run=args.dry_run)
                print(f"[{now_utc().isoformat()}] loop_completed magic={cfg.magic}", flush=True)
            if args.once:
                return 0
            time.sleep(max(args.poll_interval, 0.1))
    except KeyboardInterrupt:
        print("收到中断，退出", flush=True)
        return 0
    finally:
        if lock is not None:
            lock.release()             # H-05/H2-01：释放身份/目录进程锁
        if legacy_lock is not None:
            legacy_lock.release()      # H2-01：释放兼容旧版的目录锁
        if temp_lock is not None:
            temp_lock.release()        # H2-01：早退路径的临时锁兜底释放
        if gw is not None:
            gw.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
