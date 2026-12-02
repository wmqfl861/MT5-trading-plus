"""B2 正式入口（预筛 `candidate check` / `screen` / `gate`）的共用成本装配。

T259-G3 / T259-⑧ / T260-②③④（2026-12-02 裁决；D118 路径）。四个入口共用
编排器（iterate）的装载语义、有效模型与禁入规则——本模块是 bt 侧的装配层：

- **装载**：``load_spread_model(bound=HOLDOUT_START)``——封装哈希、口径
  （relative / bar_open_m1 / 纽约分桶）、品种在表、水位存在且 ``last_msc``
  **严格早于**留出段首根（等于也算越界）、水位-覆盖互核（RS6）全在代码里。
  上界只对显式进 B2 模式的调用生效（``--b2-freeze`` / ``--b2``），其它研究
  轮的日期不变（T259-G3）。
- **独立冻结记录**（G3）：预筛对独立 JSON（三摘要 + 水位 + 上界，见
  ``spread_input.freeze_record``）逐项对表；等界、越界、改水位、换成另一份
  自洽快照均拒绝，且拒绝发生在读任何行情、写预筛 JSON、追加
  ``candidate_checks`` **之前**。
- **有效模型**（T260-②）：``evaluator.build_costs``——薄桶当缺桶（开仓禁入、
  平仓回退**有效小时最大 p90**，薄桶不能按自身 p90 平仓，高于/低于有效最大
  值一律回退）；全薄拒装（``effective_model``）。
- **三零**（T260-④）：装配后对 costs 对象断言隔夜费 long/short、佣金、比例
  与固定额外滑点及事件小时全零（复用 ``runner.assert_spread_only``）；基准
  额外滑点恒 0（B2 基准缺省 ``--spread-fraction 0``，T260-③）。
- **⑧ 全零点差拒装**：``effective_model`` 按有效桶拒全零；声明进/出小时的
  有效 p90 全零（零来回成本）在算倍数之前拒签输入异常。
- **负 p90 拒装**（T261-3a①）：任一**有效桶** p90 < 0 即拒装（``effective_
  model`` 的非负校验，编排器与四个入口同享）。
- **声明小时资格门**（T260-②）：声明小时是缺桶或薄桶 → 拒绝（停在第 6 步
  语义——不得用回退价格替声明小时签出代表性）。
- **Ask 腿实扣证明**（T261-①）：``assert_ask_leg_spread_charged``——有成交
  记录时逐笔复算 Ask 腿（多头=入场 bar、空头=出场 bar）按成交 bar 纽约小时
  的有效 p90 × 该腿成交基准价 × 手数 × 合约大小，与 ``spread_cost`` 相等且
  非零；gate 基准运行后在入账前执行。

版本串 = ``evaluator.cost_version(info)``（spread-only…；slip=0.0）——
与编排器同一串，runs 列 / 预筛 JSON 的成本身份与实际装配同源。
"""
from __future__ import annotations

from pathlib import Path

from mt5quant.costs import CommissionModel, Costs, SlippageModel, SwapModel, SwapRule
from mt5quant.research.iterate.data import HOLDOUT_START
from mt5quant.research.iterate.evaluator import build_costs, cost_version
from mt5quant.research.iterate.spread_input import (
    SpreadInputError,
    freeze_record,
    load_spread_model,
    require_declared_hours_valid,
    verify_freeze_record,
)

__all__ = [
    "b2_spread_cache_path", "assemble_b2_costs", "assemble_b2_prescreen",
    "assert_fill_records_three_zero", "assert_ask_leg_spread_charged",
]


def b2_spread_cache_path(data_root: str) -> str:
    """B2 点差缓存落点（四个入口与编排器同读 <数据根>/costs/spread_model.json）。"""
    return str(Path(data_root) / "costs" / "spread_model.json")


def assert_spread_only(costs, symbol: str) -> None:
    """装配级三零断言（T260-④）：复用编排器 ``runner.assert_spread_only``。"""
    from mt5quant.research.iterate.runner import assert_spread_only as _assert
    _assert(costs, symbol)


def assemble_b2_costs(data_root: str, symbols, *,
                      freeze_record_path: str | Path | None = None,
                      declared_hours=None,
                      bound=HOLDOUT_START) -> dict:
    """逐品种 B2 装配：装载（带上界）→ ⑧ 全零拒装 → 资格门 → 冻结记录 →
    有效模型 + 三零断言。返回 ``{sym: {"costs", "info", "version"}}``。

    - ``symbols``：候选/卡的品种序列（每个品种都必须在缓存与冻结记录里）；
    - ``freeze_record_path``：独立冻结记录 JSON（G3；给出即逐项核对）；
    - ``declared_hours``：(entry_hour_ny, exit_hour_ny) 或按品种的映射——
      给出即执行资格门 + 零来回成本拒签（T260-② / T259-⑧）；
    - 任一检查不过 → ``SpreadInputError``（调用方在写任何 JSON/台账之前
      捕获并停）。
    """
    syms = [str(s) for s in symbols]
    if not syms:
        raise SpreadInputError("B2 装配品种为空")
    path = b2_spread_cache_path(data_root)
    infos: dict[str, dict] = {}
    per: dict[str, dict] = {}
    for sym in syms:
        model, info = load_spread_model(path, sym, bound=bound)
        # T259-⑧/T260-②：build_costs 经 effective_model 去薄桶——全薄拒装、
        # 有效桶 p90 全零（含只有被剔除薄桶非零）拒装都在这一步发生：
        costs = build_costs(model, sym)
        assert_spread_only(costs, sym)              # T260-④ 装配级三零
        hours = _declared_hours_for(sym, declared_hours)
        if hours is not None:
            require_declared_hours_valid(info, sym, hours)   # T260-② 资格门
            _require_nonzero_round_trip(costs, sym, hours)   # T259-⑧ 零来回
        infos[sym] = info
        per[sym] = {"costs": costs, "info": info,
                    "version": cost_version(info)}
    if freeze_record_path is not None:
        record = _read_freeze_record(Path(freeze_record_path))
        verify_freeze_record(record, infos)          # T259-G3 对表
    return per


def freeze_record_of(per: dict) -> dict:
    """从装配结果生成冻结记录（操作单/A1 落档用；与 verify 同一口径）。"""
    return freeze_record({sym: entry["info"] for sym, entry in per.items()})


def assemble_b2_prescreen(data_root: str, symbols, *,
                          freeze_record_path: str | Path,
                          declared_hours=None,
                          bound=HOLDOUT_START) -> tuple[Costs, str]:
    """预筛入口（``bt candidate check --b2-freeze``）的装配出口。

    在 ``assemble_b2_costs`` 之上把多品种合并成一个 ``Costs`` 聚合体（点差 =
    逐品种各自有效表的手工合并、佣金/隔夜费 per_symbol 零、滑点
    spread_fraction=0），返回 (Costs, cost_version)——
    版本串 = 各品种 ``cost_version(info)`` 去重拼接（spread-only…；slip=0.0）。
    钉死的 ``candidates.precheck`` 消费它即得 B2 口径：声明小时按**有效模型**
    报价（薄桶已被剔除）、滑点/佣金/隔夜费三项分项恒 0、倍数只含完整点差。
    """
    per = assemble_b2_costs(data_root, symbols,
                            freeze_record_path=freeze_record_path,
                            declared_hours=declared_hours, bound=bound)
    syms = [str(s) for s in symbols]
    if len(syms) == 1:
        spread = per[syms[0]]["costs"].spread
    else:
        # 多品种：逐品种取**各自** effective 模型的表手工合并（每品种的薄桶
        # 都按本品种剔除；SpreadModel.merge 遇重复品种会拒绝，不能整模型拼）
        from mt5quant.costs.spread import SpreadModel
        base = per[syms[0]]["costs"].spread
        tables = {sym: dict(per[sym]["costs"].spread._per_symbol[sym])
                  for sym in syms}                     # noqa: SLF001 — 逐品种有效表
        overall = {sym: per[sym]["costs"].spread.overall_median(sym)
                   for sym in syms}
        spread = SpreadModel(tables, overall, mode=base.mode,
                             sampling=base.sampling)
    merged = Costs(
        spread=spread,
        slippage_model=SlippageModel(spread, spread_fraction=0.0),
        commission=CommissionModel(
            default_per_lot=0.0,
            per_symbol={sym: 0.0 for sym in syms}),
        swap=SwapModel(per_symbol={
            sym: SwapRule(long_per_day=0.0, short_per_day=0.0) for sym in syms}),
        overshoot_model=None)
    versions = [per[sym]["version"] for sym in syms]
    version = versions[0] if len(set(versions)) == 1 else "+".join(versions)
    return merged, version


def assert_fill_records_three_zero(summary: dict) -> None:
    """成交记录级三零断言（T260-④：gate 对有成交记录再核一遍）。

    ``summary`` 取 ``mt5quant.backtest.report.summarize`` 的产出——分项加总
    （total_commission / total_slippage / total_swap）与装配级断言互为印证：
    装配说三零而记录说非零，说明快照或 calibrated 值混进了执行，拒绝。
    """
    keys = ("total_commission", "total_slippage", "total_swap")
    bad = {k: float(summary.get(k) or 0.0) for k in keys
           if abs(float(summary.get(k) or 0.0)) > 0.0}
    if bad:
        raise ValueError(
            f"[B2 三零] 成本口径声称 spread-only，但成交记录分项非零 {bad}"
            "——快照或 calibrated 值混入了执行，拒绝（T260-④）")


def assert_ask_leg_spread_charged(bars, trades, costs, symbol: str, *,
                                  contract_size: float) -> None:
    """Ask 腿实扣**非零**点差的逐笔成交证明（T261-①）。

    对每一笔成交复算其 Ask 腿（多头＝入场 bar、空头＝出场 bar）按 A 层引擎
    同一规则应扣的点差金额——成交 bar 的**纽约小时**有效 p90 × 该腿成交基准
    价 × 手数 × 合约大小——与成交记录的 ``spread_cost`` 逐笔相等且非零；
    有成交而点差全零（零成本混入执行）、或实扣与本次装配对不上（跑的不是
    这份装配），都在这里拒绝。基准价按出场原因取：signal/stop_gap＝出场 bar
    开盘价、time_stop/week_close/end_of_data＝收盘价、stop/take_profit*＝
    由成交价反解（B2 滑点恒 0，已在装配级断言）。无成交记录（空表）不核。
    """
    import pandas as pd
    n = 0 if trades is None else int(len(trades))
    if n == 0:
        return
    times = pd.to_datetime(bars["time"])
    idx_of = {pd.Timestamp(t): i for i, t in enumerate(times)}
    hours = (times.dt.tz_localize("UTC").dt.tz_convert("America/New_York")
             .dt.hour.to_numpy(dtype="int64"))
    opens = bars["open"].to_numpy(dtype="float64")
    closes = bars["close"].to_numpy(dtype="float64")
    cs = float(contract_size)
    bad = []
    for t in trades.itertuples(index=False):
        lots = float(t.volume_lots)
        charged = float(t.spread_cost)
        per_unit = charged / (lots * cs) if lots * cs > 0.0 else float("nan")
        if str(t.side) == "long":
            i = idx_of.get(pd.Timestamp(t.entry_time))
            base = float(opens[i]) if i is not None else None
        else:
            i = idx_of.get(pd.Timestamp(t.exit_time))
            if i is None:
                base = None
            elif t.exit_reason in ("signal", "stop_gap"):
                base = float(opens[i])
            elif t.exit_reason in ("time_stop", "week_close", "end_of_data"):
                base = float(closes[i])
            else:                       # stop / take_profit / take_profit_gap
                base = float(t.exit_price) - per_unit
        if i is None or base is None or not (base > 0.0) \
                or not (charged > 0.0) or not (per_unit > 0.0):
            bad.append(f"{t.side} entry={t.entry_time}：实扣 {charged:g}"
                       "（须非零且能定位 Ask 腿成交 bar）")
            continue
        expected = float(costs.spread_p90(symbol, int(hours[i]),
                                          price=base)) * lots * cs
        if abs(charged - expected) > 1e-6 * max(1.0, abs(expected)):
            bad.append(f"#{t.entry_time}：实扣 {charged:g} ≠ 装配复算 "
                       f"{expected:g}（小时 {int(hours[i])}）")
    if bad:
        raise ValueError(
            "[B2 成本身份] Ask 腿实扣点差与本次装配的逐笔复算不符（或非零性"
            f"不成立，{len(bad)} 笔）：{'；'.join(bad[:4])}——有成交记录必须"
            "实扣非零点差且可复算（T261-①）")


# ------------------------------------------------------------------ 内部

def _read_freeze_record(path: Path) -> dict:
    import json
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SpreadInputError(
            f"冻结记录不可读（{path}：{type(e).__name__}）——拒绝（T259-G3）") from e


def _declared_hours_for(symbol: str, declared_hours) -> tuple[int, int] | None:
    if declared_hours is None:
        return None
    if isinstance(declared_hours, dict):
        return declared_hours.get(symbol)
    return (int(declared_hours[0]), int(declared_hours[1]))


def _require_nonzero_round_trip(costs, symbol: str,
                                hours: tuple[int, int]) -> None:
    """声明进/出小时的来回点差必须非零（T259-⑧：零来回成本在算倍数前
    报输入异常）。B2 三零之下来回成本 = 较不利一侧的**有效 p90**（相对
    口径按参考价折算后不变）——有效 p90 全零即零来回成本。"""
    entry_h, exit_h = int(hours[0]), int(hours[1])
    spr_e = costs.spread_p90(symbol, entry_h, price=1.0)
    spr_x = costs.spread_p90(symbol, exit_h, price=1.0)
    if not (max(spr_e, spr_x) > 0.0):
        raise SpreadInputError(
            f"{symbol} 的声明小时 {entry_h}/{exit_h} 来回成本为零（有效 p90 "
            "全零）——08/08 基准无从算倍数，输入异常拒绝（T259-⑧；不设任意 "
            "bp 底价）")
