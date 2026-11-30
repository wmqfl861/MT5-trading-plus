"""评估器 = A 层引擎 + "只算点差"的成本装配（裁决三 C；评审 R2）。

本模块不再自己模拟成交：所有买卖、止损止盈、跳空、禁入窗、缺桶、估值都由
``mt5quant.backtest.engine_a.run_backtest``（冻结的 A 层引擎，ENGINE_VERSION 见下）
执行——与关卡、对账工具、Demo 同一套执行语义（铁律 5）。探索阶段那份"中间价
两边各半"的自建评估器已按评审 R2 撤掉，代码库里不再有第二套成交口径。

成本口径（``build_costs``）：
- **点差**：bar 价即 Bid；多头 Ask 入、Bid 出，空头 Bid 入、Ask 出；Ask 那条腿按
  **该腿成交 bar 的纽约小时**取完整相对点差 p90 × 成交基准价（引擎 A 的
  ``costs.spread_p90(symbol, hour_ny, price=...)``）。bar 内所有成交（含按收盘价
  出场的腿）用该 bar 开盘时刻所在的纽约小时，与引擎 A 一致。
- **隔夜费 0、佣金 0、额外滑点 0**（SlippageModel 显式双零）。
- 压力档：``scaled(costs, 1.5)`` / ``scaled(costs, 2.0)`` 用现有 ScaledCosts——
  四个分量里只有点差非零，所以就是点差 ×1.5 / ×2。滑点敏感性：
  ``build_costs(model, slippage_fraction=0.1)``（每侧 0.1 × p90）。
- 缺桶与薄桶（评审 S3 的 B-2、RS5；裁决五"平仓成本"）：``build_costs`` 一律先用
  ``spread_input.effective_model`` 把**薄桶**（有统计但覆盖天数 < min_days_per_hour 的
  小时）从模型里去掉，再装配。于是不论引擎是否带 ``min_days_per_hour``，薄桶都按
  缺桶处理：开仓侧 ``entry_policy`` 并入禁入（缺桶禁开）；平仓侧引擎 A 的
  ``spread_p90`` 回退到**有效小时里 p90 的最大值**——薄桶不能按自己的 p90 平仓。
  ×1.5 / ×2 与滑点敏感性都从同一份有效模型装配，继承同一条规则。

收益口径（裁决五"OOS 收益分母"）：本线所有"收益"都是 **B2 固定手数的开发比较口径**
——逐 bar 收益 = 权益变动 ÷ 初始资金（``bar_frame`` 的 ret；固定手数下非复利、可加）。
正式 G3 的口径是权益的 ``pct_change()``（分母是上一根的权益）。两者只在分母上不同；
逐折的 G3 口径序列见 ``walkforward.oos_returns`` / ``oos_returns_g3``，标 V3 的 DSR
诊断只用 G3 口径序列（``round1.evaluate_slot`` 的 oos_series_g3），与正式 G3 拼接序列对账
（tests/test_iterate_walkforward.py）。

手数：``make_spec(volume_lots=...)`` 固定手数（首轮统一 0.01 手），或引擎的
RiskSizing 模式（走 mt5quant.sizing.lots_for_risk，需要品种手数上下限）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mt5quant.backtest.engine_a import ENGINE_VERSION
from mt5quant.costs import CommissionModel, Costs, SlippageModel
from mt5quant.costs.swap import SwapModel, SwapRule
from mt5quant.research.iterate.spread_input import MIN_DAYS_PER_HOUR, effective_model
from mt5quant.validation.robustness import BacktestSpec, FixedSignals, ScaledCosts, run_engine

COST_BASIS = ("spread-only(ask-leg full p90 by fill NY hour);swap=0;commission=0;"
              "extra_slippage=0;thin_hour=missing(no entry,exit at max valid p90)")
EVALUATOR_VERSION = f"engine-a:{ENGINE_VERSION}"   # 本线的成交语义就是 A 层引擎的版本
PRESSURE_SCALES = (1.5, 2.0)        # ×1.5 有正式否决力；×2 只报告（裁决四）
SLIPPAGE_SENSITIVITY = 0.1          # 每侧 0.1 × p90，只作敏感性


def build_costs(spread_model, symbol: str, *, slippage_fraction: float = 0.0,
                min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> Costs:
    """只算点差的成本装配（现有模块组合，不改 costs/ 的语义）。

    先用 ``spread_input.effective_model`` 去掉薄桶（RS5 / 裁决五）：装配进去的
    ``costs.spread`` 是有效模型，之后引擎 A 的成交路径、ScaledCosts 压力档与滑点
    敏感性都把薄桶当缺桶（禁开；平仓取有效小时的最大 p90）。"""
    if slippage_fraction < 0:
        raise ValueError("slippage_fraction 须非负")
    effective, _thin = effective_model(spread_model, symbol,
                                       min_days_per_hour=int(min_days_per_hour))
    slip = SlippageModel(effective, spread_fraction=float(slippage_fraction),
                         fixed_price=0.0)
    return Costs(spread=effective, slippage_model=slip,
                 commission=CommissionModel(default_per_lot=0.0),
                 swap=SwapModel({symbol: SwapRule(long_per_day=0.0, short_per_day=0.0)}),
                 overshoot_model=None)


def scaled(costs: Costs, factor: float) -> ScaledCosts:
    """点差压力（×1.5 / ×2）：四个分量里只有点差非零。"""
    return ScaledCosts(costs, float(factor))


def cost_version(spread_identity, *, spread_scale: float = 1.0,
                 slippage_fraction: float = 0.0) -> str:
    """成本版本串（进试次身份）。spread_identity 取 ``load_spread_model`` 的 info
    （用"模型 + 水位"的输入指纹，RS6：改水位元组即改身份）或直接给模型哈希字符串。"""
    if isinstance(spread_identity, dict):
        sha = spread_identity.get("spread_input_sha256") or spread_identity["spread_model_sha256"]
    else:
        sha = str(spread_identity)
    return (f"{COST_BASIS};spread_sha={sha[:16]};scale={spread_scale};"
            f"slip={slippage_fraction}")


def entry_policy(policy, symbol: str, spread_model):
    """换日禁入窗 ∪ 点差缺桶小时（与 scripts/run_backtest.py 的 entry_policy_for
    同逻辑：missing_hour_policy=forbid 时才并入；min_days 取 policy 的值）。"""
    if policy is None or policy.missing_hour_policy != "forbid":
        return policy
    missing = spread_model.missing_hours(
        symbol, min_days_per_hour=int(policy.min_days_per_hour))
    return policy.with_forbidden_hours({symbol: missing}) if missing else policy


def make_spec(strategy, *, symbol: str, timeframe: str, contract_size: float,
              volume_lots: float | None, initial_capital: float,
              session_policy=None, sizing=None, vol_min: float | None = None,
              vol_step: float | None = None, vol_max: float | None = None) -> BacktestSpec:
    """固定手数（volume_lots）或按风险定手数（sizing + 手数上下限）二选一，由
    BacktestSpec 构造时校验——与 A 层引擎同一互斥规则。"""
    return BacktestSpec(strategy=strategy, symbol=symbol, timeframe=timeframe,
                        contract_size=float(contract_size), volume_lots=volume_lots,
                        initial_capital=float(initial_capital),
                        session_policy=session_policy, sizing=sizing, vol_min=vol_min,
                        vol_step=vol_step, vol_max=vol_max)


def run(spec: BacktestSpec, bars: pd.DataFrame, costs, params: dict | None = None, *,
        strategy=None):
    """跑一次 A 层。params 是策略的冻结规格（路由的阈值等；缺省空字典），不搜参数。"""
    return run_engine(spec, bars, costs, dict(params or {}), strategy=strategy)


def fixed_signals(values, exit_rules) -> FixedSignals:
    """预生成目标仓位的策略替身（状态掩码、路由合成、延迟一根都用它）。"""
    return FixedSignals(np.asarray(values, dtype="int64"), exit_rules=exit_rules)


def bar_frame(result) -> pd.DataFrame:
    """把 A 层结果摊成逐 bar 表（收益与成本都按"占初始资金的比例"）：
    time / ret / equity / position（手数，带符号）/ exposure / turnover /
    spread_cost（记在 Ask 腿成交的那根 bar）/ slippage_cost（记在出场 bar）。"""
    bars = result.bars
    n = len(bars)
    times = pd.to_datetime(bars["time"]).to_numpy()
    cap = float(result.initial_capital)
    cs = float(result.contract_size)
    eq = result.equity.astype("float64").to_numpy()
    ret = np.diff(np.concatenate(([cap], eq))) / cap
    pos = np.zeros(n)
    turn = np.zeros(n)
    scost = np.zeros(n)
    slip = np.zeros(n)
    trades = result.trades
    if len(trades):
        i_all = np.searchsorted(times, pd.to_datetime(trades["entry_time"]).to_numpy())
        j_all = np.searchsorted(times, pd.to_datetime(trades["exit_time"]).to_numpy())
        lots_all = trades["volume_lots"].to_numpy(dtype="float64")
        long_all = (trades["side"] == "long").to_numpy()
        entry_all = trades["entry_price"].to_numpy(dtype="float64")
        exit_all = trades["exit_price"].to_numpy(dtype="float64")
        sc_all = trades["spread_cost"].to_numpy(dtype="float64")
        sl_all = trades["slippage_cost"].to_numpy(dtype="float64")
        for k in range(len(trades)):
            i, j = int(i_all[k]), int(j_all[k])
            lots = lots_all[k]
            d = 1.0 if long_all[k] else -1.0
            pos[i:j] += d * lots
            turn[i] += lots * cs * entry_all[k] / cap
            turn[j] += lots * cs * exit_all[k] / cap
            scost[i if d > 0 else j] += sc_all[k] / cap
            slip[j] += sl_all[k] / cap
    close = bars["close"].astype("float64").to_numpy()
    return pd.DataFrame({
        "time": times, "ret": ret, "equity": eq / cap, "position": pos,
        "exposure": np.abs(pos) * cs * close / cap, "turnover": turn,
        "spread_cost": scost, "slippage_cost": slip})
