"""B2 迭代线的滚动评估：冻结的 H1 月窗 + 逐折运行 + 选择规则（后两者是探索用）。

**冻结的 H1 滚动口径**（裁决三 B；gates.toml [g3]）：训练 24 个月、测试 6 个月、
步长 6 个月（= 测试月数），日历月窗口直接复用 mt5quant.validation.walkforward.
plan_windows——与正式 G3 同一个窗口函数。逐折运行的约定与 run_g3 相同
（tests/test_iterate_walkforward.py 里对账）：

- 测试切片 = bars[t1 − lookback, t2)：预热条取自训练窗末尾（属于样本内数据），
  A 层引擎从切片起点空仓起步；lookback 取策略回看与 ENGINE_WARMUP_BARS 的较大者
  （引擎的 ATR14 是 Wilder 递推，预热不够时前几根没有止损止盈——评审 RS9 说的正是
  这一点；首轮协议的切片恒有 ≥ 200 根预热）；
- 两种收益口径（裁决五"OOS 收益分母"、裁决六 B8）逐折都算：
  * **G3 口径** ``oos_returns`` = 切片权益在测试窗 [t1, t2) 上的逐 bar 百分比变化，
    与正式 run_g3 / bt 的拼接入口是**同一个 pandas 调用**
    （``equity.iloc[-(t2−t1+1):].pct_change().dropna()``），切片无缺口时逐位相同；
  * **B2 口径** ``oos_returns_b2`` = 权益变动 ÷ 初始资金（固定手数的开发比较口径，
    非复利、可加；``evaluator.bar_frame`` 的 ret 在 [t1, t2) 上的切片）。两套口径只在
    分母上不同：对账的是折数、各折长度、逐 bar 数组与汇总夏普；B2 口径的序列**不**与正式
    G3 对账（正式 G3 没有 B2 口径），B2 口径下只报开发段标准的结果。
- 拼接的样本外收益 = 各折首尾相接，不重叠、不重复计费；
- **折内已知数据缺口**（裁决六 A 节）：开发视图 meta 的 known_gaps 里落在切片内的缺口把
  切片切成若干段（``fold_segments``），每段各自从空仓起步运行引擎——信号与 ATR 只用段内
  的 bar（缺口后的段前 ENGINE_WARMUP_BARS 根不开仓），段的持仓在段末按引擎的 end_of_data
  规则平掉、盈亏计入该段，下一段从初始资金重新开始：跨缺口的价位跳变不进任何一段的收益。
  没有缺口时就是一段，与原来完全一样。正式 run_g3 不做这件事，所以有折内缺口的折不能与
  正式 G3 逐位对账（汇总里按折报缺口与分段，并标出对账是否适用）；
- 跨界的训练收益不计入（只取 [t1, t2)）。

可拟合的策略（fittable=True，如历史均值基准）：每折只在**完整的训练窗**
[t0, t1) 上 fit（train_end = 测试窗首根时刻；训练窗首月月初的锚取 t0 前一根），
冻结后 with_model 得到的新实例才进测试切片（铁律 21：拟合与使用分离）。

**选择规则**（best_sharpe / static_map）是探索阶段的机制（既往暴露），首轮协议
不用它；保留只为将来的预注册研究做回归测试。打分只用训练窗 [t0, t1) 上的
"只在状态 s 里跑"的收益流（score_window），与测试窗无关——tests 用"截断在
t1 独立重算、对所有窗口比较前三名"钉住（评审 M11）。

**探索用 ``walk_forward`` 的已知局限（评审 RS9）**：它的测试切片从 t1 起切、不带
预热条，引擎在切片上重算 ATR，前 14 根是 NaN，这期间开的仓没有止损止盈。首轮协议
不走这条路（``round1._fold`` 恒带预热）；这里只如实记录，不改探索路径的行为。

行数说明（D71）：本模块超过 300 行——冻结窗口的规划、两种口径的折收益、折内缺口分段与逐段运行、
可拟合策略的训练切片，加上保留只为回归的探索用选择规则；分段运行与折收益必须和窗口规划放在一起。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mt5quant.research.iterate import evaluator
from mt5quant.research.iterate.stats import annualized_sharpe
from mt5quant.validation.walkforward import plan_windows as _calendar_windows

RULES = ("static_map", "best_sharpe")
TRAIN_MONTHS = 24
TEST_MONTHS = 6
ENGINE_WARMUP_BARS = 200     # ATR14（Wilder 递推）预热下限：(13/14)^186 ≈ 2e-6 的初值残余


def plan_monthly_windows(times, *, train_months: int = TRAIN_MONTHS,
                         test_months: int = TEST_MONTHS) -> list[dict]:
    """冻结的日历月窗口 + 整数位置：每项含 train_start/test_start/test_end 与
    [t0, t1) / [t1, t2)（与 run_g3 同法 searchsorted left）。整段落进缺口的窗跳过。"""
    if train_months < 1 or test_months < 1:
        raise ValueError("train_months / test_months 须 ≥ 1")
    t = pd.Series(pd.to_datetime(times)).reset_index(drop=True)
    out = []
    for w in _calendar_windows(t, train_months=train_months, test_months=test_months):
        t0 = int(t.searchsorted(w["train_start"], side="left"))
        t1 = int(t.searchsorted(w["test_start"], side="left"))
        t2 = int(t.searchsorted(w["test_end"], side="left"))
        if t1 <= t0 or t2 <= t1:
            continue
        out.append({**w, "t0": t0, "t1": t1, "t2": t2})
    return out


def window_table(windows: list[dict]) -> list[dict]:
    return [{"test_start": w["test_start"].isoformat(),
             "test_end": w["test_end"].isoformat(),
             "train_start": w["train_start"].isoformat(),
             "train_bars": w["t1"] - w["t0"], "test_bars": w["t2"] - w["t1"]}
            for w in windows]


def strategy_lookback(strategy) -> int:
    """策略声明的信号回看（G0 窗口不变性用的就是它）。"""
    return int(getattr(strategy.required_data, "lookback_bars", 0) or 0)


def run_lookback(strategy) -> int:
    """逐折运行切片的预热条数：信号回看与引擎预热下限的较大者。"""
    return max(strategy_lookback(strategy), ENGINE_WARMUP_BARS)


def fold_slice(window: dict, lookback: int) -> slice:
    """测试切片 [max(0, t1 − lookback), t2)。"""
    return slice(max(0, window["t1"] - int(lookback)), window["t2"])


def oos_returns(result, window: dict, t1_offset: int) -> np.ndarray:
    """折的样本外收益（**G3 口径**）：测试窗 [t1, t2) 内逐 bar 的权益百分比变化
    （长度 t2 − t1）。与正式 run_g3 / bt._stitch_oos_from_segments **同一个 pandas 调用**：
    equity.iloc[-(t2−t1+1):].pct_change().dropna()——切片最后一根就是测试窗最后一根时
    逐位相同。t1_offset = 切片里测试窗之前有多少根预热条；为 0 时首根的上一期权益取初始资金
    （引擎从切片起点空仓起步）。"""
    n_test = window["t2"] - window["t1"]
    equity = result.equity.astype("float64")
    if t1_offset > 0:
        tail = equity.iloc[t1_offset - 1:t1_offset + n_test]
    else:
        tail = pd.concat([pd.Series([float(result.initial_capital)]),
                          equity.iloc[:n_test]], ignore_index=True)
    return tail.pct_change().dropna().to_numpy(dtype="float64")


oos_returns_g3 = oos_returns      # 显式别名：标 V3 的诊断只用这个口径的序列


def oos_returns_b2(result, window: dict, t1_offset: int) -> np.ndarray:
    """折的样本外收益（**B2 口径**：权益变动 ÷ 初始资金，固定手数的开发比较口径）。
    长度 t2 − t1；与 G3 口径只差分母（B2 是 diff ÷ 初始资金，不做 pct_change）。"""
    n_test = window["t2"] - window["t1"]
    equity = result.equity.astype("float64").to_numpy()
    prev = equity[t1_offset - 1] if t1_offset > 0 else float(result.initial_capital)
    tail = np.concatenate(([prev], equity[t1_offset:t1_offset + n_test]))
    return np.diff(tail) / float(result.initial_capital)


def fit_slice(bars: pd.DataFrame, window: dict) -> pd.DataFrame:
    """可拟合策略的训练切片：完整训练窗 [t0, t1)，外加 t0 前一根（训练窗首月月初的锚）。
    全部早于测试窗首根。"""
    return bars.iloc[max(0, window["t0"] - 1):window["t1"]]


class EntryGate:
    """包一层策略：切片前 allow_from 根不出信号。只用于**已知数据缺口之后**的分段——缺口后
    信号、ATR 都从缺口后的第一根重算，重算期间（ENGINE_WARMUP_BARS 根）不开仓。"""

    def __init__(self, inner, allow_from: int):
        self._inner, self._allow_from = inner, int(allow_from)
        self.exit_rules = getattr(inner, "exit_rules", None)
        self.required_data = getattr(inner, "required_data", None)

    def validate_params(self, params: dict) -> dict:
        return self._inner.validate_params(dict(params))

    def generate_signals(self, bars: pd.DataFrame, params: dict) -> pd.Series:
        sig = self._inner.generate_signals(bars, params)
        if self._allow_from > 0:
            sig = sig.copy()
            sig.iloc[:self._allow_from] = 0
        return sig


def _same_tz(ts: pd.Timestamp, like: pd.Series) -> pd.Timestamp:
    """把缺口端点换成与 bar 时间同一时区口径（bar 无时区 → UTC 去时区；bar 带时区 → UTC）。"""
    if like.dt.tz is None:
        return ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo is not None else ts.tz_localize(None)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def fold_segments(window: dict, slice_start: int, times, known_gaps=()) -> list[dict]:
    """把折的运行切片 [slice_start, t2) 按**已知数据缺口**分段（裁决六 A 节"折内缺口复位"）。

    known_gaps：[(start, end), …]，start = 首根缺失 bar、end = 缺口后首根现存 bar（与
    mt5data.quality.read_known_gaps 同口径）。切片里若有一根 bar time < start 而下一根
    time >= end，缺口就在这里把切片切开。每段 {"start", "stop"}（bar 下标，左闭右开），
    "post_gap" 标记该段是否从缺口后起步。整段落进缺口的窗由 plan_monthly_windows 跳过；
    完全在切片之前的缺口不切（切片本来就从缺口后开始）。没有缺口 → 一段。"""
    t = pd.to_datetime(pd.Series(np.asarray(times))).reset_index(drop=True)
    cuts: set[int] = set()
    for g_start, g_end in known_gaps or ():
        gs, ge = _same_tz(pd.Timestamp(g_start), t), _same_tz(pd.Timestamp(g_end), t)
        pre = (t < gs).to_numpy()
        post = (t >= ge).to_numpy()
        for i in range(slice_start, window["t2"] - 1):
            if pre[i] and post[i + 1]:
                cuts.add(i + 1)
    bounds = [slice_start] + sorted(c for c in cuts if slice_start < c < window["t2"]) + [window["t2"]]
    return [{"start": a, "stop": b, "post_gap": a != slice_start}
            for a, b in zip(bounds, bounds[1:]) if b > a]


def segment_window(window: dict, seg: dict) -> dict | None:
    """该段里落在测试窗 [t1, t2) 的部分，换成段内的相对位置；整段都在预热区 → None。"""
    a, b = seg["start"], seg["stop"]
    lt1, lt2 = max(a, window["t1"]) - a, min(b, window["t2"]) - a
    if lt2 <= lt1:
        return None
    return {"t1": lt1, "t2": lt2, "test_start": window["test_start"], "test_end": window["test_end"]}


def fold_runs(bars: pd.DataFrame, window: dict, runner, spec, costs, *, lookback: int,
              known_gaps=(), values: np.ndarray | None = None, shift: int = 0,
              params: dict | None = None) -> list[dict]:
    """逐段运行一折（首轮协议与 run_fold 共用）。runner 是出信号的对象（已装好模型）；
    values 给出时每段改用预生成目标仓位的对应切片（runner 只提供 exit_rules），shift > 0 时
    段内再延迟 shift 根（段首补 0——"信号延迟一根"的敏感性）。
    每段：A 层引擎从段首空仓起步（信号、ATR 只用段内 bar；缺口后的段前
    ENGINE_WARMUP_BARS 根不开仓），段的权益到段末最后一根为止（持仓按引擎的 end_of_data
    规则在段末收盘平掉，盈亏计入该段）——跨缺口的价位跳变不进任何一段的收益。
    返回按时间顺序的段列表：result / oos（G3 口径）/ oos_b2 / frame（测试部分的逐 bar 表）/
    trades（测试窗内入场的成交）/ trades_open（测试窗内仍持仓的成交，含预热段入场）/
    window（段内相对位置）。整段在预热区的段不运行、不返回。"""
    sl = fold_slice(window, lookback)
    times = pd.to_datetime(bars["time"]).reset_index(drop=True)
    out = []
    for seg in fold_segments(window, sl.start, times, known_gaps):
        lw = segment_window(window, seg)
        if lw is None:
            continue
        sub = bars.iloc[seg["start"]:seg["stop"]]
        if values is not None:
            seg_values = np.asarray(values[seg["start"]:seg["stop"]], dtype="int64")
            if shift:
                seg_values = np.concatenate((np.zeros(int(shift), dtype="int64"), seg_values[:-int(shift)]))
            active = evaluator.fixed_signals(seg_values, getattr(runner, "exit_rules", None))
        else:
            active = runner
        if seg["post_gap"]:
            active = EntryGate(active, ENGINE_WARMUP_BARS)
        result = evaluator.run(spec, sub, costs, {} if values is not None else dict(params or {}),
                               strategy=active)
        frame = evaluator.bar_frame(result)
        n_test = lw["t2"] - lw["t1"]
        test_start_time = times.iloc[seg["start"] + lw["t1"]]
        trades = result.trades
        if len(trades):
            entry_t = pd.to_datetime(trades["entry_time"])
            exit_t = pd.to_datetime(trades["exit_time"])
            in_test = (entry_t >= test_start_time).to_numpy()
            open_in_test = (exit_t >= test_start_time).to_numpy()
        else:
            in_test = open_in_test = None
        out.append({
            "window": lw, "result": result,
            "oos": oos_returns(result, lw, lw["t1"]),
            "oos_b2": oos_returns_b2(result, lw, lw["t1"]),
            "frame": frame.iloc[-n_test:].reset_index(drop=True),
            "trades": trades[in_test] if in_test is not None else trades,
            "trades_open": trades[open_in_test] if open_in_test is not None else trades,
            "segment": {**seg, "test_bars": int(n_test),
                        "first_time": times.iloc[seg["start"]].isoformat(),
                        "last_time": times.iloc[seg["stop"] - 1].isoformat()},
        })
    return out


def run_fold(bars: pd.DataFrame, window: dict, strategy, spec, costs, *,
             fit_bars: pd.DataFrame | None = None, lookback: int | None = None,
             values: np.ndarray | None = None, known_gaps=()):
    """跑一折：返回 (A 层结果, 折的样本外收益（G3 口径）, 拟合模型或 None)。
    values 给出时用预生成目标仓位（如延迟一根）替代策略自己的信号。可拟合策略
    （fittable=True）必须给训练切片 fit_bars：只在它上面 fit（train_end = 测试窗
    首根），冻结后的新实例才进测试切片。有已知缺口时折内分段运行，返回第一段的
    A 层结果与各段拼接的样本外收益（探索用的接口；首轮协议走 round1._fold）。"""
    lookback = run_lookback(strategy) if lookback is None else int(lookback)
    fitted = None
    runner = strategy
    if getattr(strategy, "fittable", False):
        if fit_bars is None:
            raise ValueError("可拟合策略必须给训练切片 fit_bars")
        fitted = strategy.fit({"XAUUSD": fit_bars}, {"XAUUSD": costs}, {},
                              train_end=window["test_start"],
                              purge_bars=int(getattr(strategy, "HORIZON_BARS", 0) or 0))
        runner = strategy.with_model(fitted)
    if values is not None:
        runner = evaluator.fixed_signals(values, getattr(runner, "exit_rules", None))
    runs = fold_runs(bars, window, runner, spec, costs, lookback=lookback, known_gaps=known_gaps,
                     values=values)
    if not runs:
        raise ValueError("该折的切片里没有测试窗内的 bar")
    return runs[0]["result"], np.concatenate([r["oos"] for r in runs]), fitted


# ---------------------------------------------------------------- 探索用：状态→策略

def score_window(returns_by_key: dict[str, tuple[np.ndarray, np.ndarray]],
                 window: dict, times, bpy: float) -> list[dict]:
    """只用训练窗 [t0, t1) 打分。returns_by_key：{key: (逐 bar 收益, 入场 bar 下标)}。
    每项 {key, score（训练窗年化夏普）, pos_years（为正的日历年数）, n_trades}。"""
    t0, t1 = window["t0"], window["t1"]
    years = pd.to_datetime(pd.Series(np.asarray(times)[t0:t1])).dt.year.to_numpy()
    out = []
    for key, (r, entries) in returns_by_key.items():
        seg = np.asarray(r, dtype="float64")[t0:t1]
        pos_years = int(sum(1 for y in np.unique(years) if seg[years == y].sum() > 0))
        n_tr = int(np.count_nonzero((np.asarray(entries) >= t0) & (np.asarray(entries) < t1)))
        out.append({"key": key, "score": annualized_sharpe(seg, bpy),
                    "pos_years": pos_years, "n_trades": n_tr})
    return out


def _select(rule: str, state: str, cands: list[dict], static_map) -> tuple[str | None, str]:
    if rule == "static_map":
        return (static_map or {}).get(state), "static"
    if rule != "best_sharpe":
        raise ValueError(f"未知选择规则：{rule!r}")
    scored = [c for c in cands if c["score"] is not None]
    if not scored:
        return None, "no_scored_candidate"
    best = max(scored, key=lambda c: c["score"])
    return (best["key"], f"best_of_{len(scored)}") if best["score"] > 0 else (None, "best_nonpositive")


def restricted_returns(bars: pd.DataFrame, labels: np.ndarray, states: tuple[str, ...],
                       strategies: dict, spec, costs) -> dict[tuple[str, str], tuple[np.ndarray, np.ndarray]]:
    """{(key, state): (收益流, 入场下标)}：策略 c 只在状态 s 里跑（状态之外目标归零）。"""
    out = {}
    for key, (rules, values) in strategies.items():
        for k, name in enumerate(states):
            res = evaluator.run(spec, bars, costs, strategy=evaluator.fixed_signals(
                np.where(labels == k, values, 0), rules))
            frame = evaluator.bar_frame(res)
            tr = res.trades
            # 入场下标直接取自 A 层的成交记录（不靠持仓序列反推：末根入场即强平的单子
            # 在持仓序列上不可见）
            entries = (np.searchsorted(frame["time"].to_numpy(),
                                       pd.to_datetime(tr["entry_time"]).to_numpy())
                       if len(tr) else np.zeros(0, dtype="int64"))
            out[(key, name)] = (frame["ret"].to_numpy(), entries)
    return out


def walk_forward(bars: pd.DataFrame, feats: pd.DataFrame, regime, strategies: dict,
                 spec, costs, *, rule: str, static_map=None,
                 train_months: int = TRAIN_MONTHS, test_months: int = TEST_MONTHS
                 ) -> dict:
    """探索用的状态→策略滚动评估（既往暴露机制；首轮协议不用）。
    strategies：{key: (exit_rules, 目标方向 ndarray)}；候选必须共用同一套出场规则
    （A 层引擎一次运行只读一套 exit_rules）。每窗从空仓起步连续模拟：窗内状态
    切换只换目标方向（同向保留原仓止损止盈，反向先平后开——引擎语义）。
    返回 oos（拼接样本外：time / ret）、windows（逐窗逐状态的选择与前三名）、
    labels、states。

    已知局限（评审 RS9，照实记录）：测试切片从 t1 起切、**不带预热条**，引擎在切片上
    重算 ATR14，前 14 根为 NaN，这期间开的仓没有止损止盈。只用于探索回归，
    首轮协议不走这条路（round1._fold 用 fold_slice 恒带预热）。"""
    if rule not in RULES:
        raise ValueError(f"未知选择规则：{rule!r}")
    rules = {rules_ for rules_, _ in strategies.values()}
    if len(rules) != 1:
        raise ValueError("候选必须共用同一套出场规则（A 层引擎一次运行只读一套 exit_rules）")
    exit_rules = next(iter(rules))
    times = pd.to_datetime(bars["time"])
    labels = regime.labels(bars, feats).to_numpy()
    states = tuple(regime.states)
    windows = plan_monthly_windows(times, train_months=train_months, test_months=test_months)
    if not windows:
        raise ValueError("数据不足以构成任何训练/测试窗")
    span_years = (times.iloc[-1] - times.iloc[0]).total_seconds() / 86400.0 / 365.25
    bpy = (len(bars) - 1) / span_years if span_years > 0 else 0.0
    restricted = restricted_returns(bars, labels, states, strategies, spec, costs)
    win_out, stitched = [], []
    for w in windows:
        # 目标方向序列是因果的、已在全历史上算好：测试切片不需要预热条，从 t1 起
        sl = slice(w["t1"], w["t2"])
        lab = labels[sl]
        detail, desired = {}, np.zeros(w["t2"] - w["t1"], dtype="int64")
        for name in states:
            cands = score_window({k: restricted[(k, name)] for k in strategies}, w, times, bpy)
            chosen, why = _select(rule, name, cands, static_map)
            top = sorted([c for c in cands if c["score"] is not None],
                         key=lambda c: -c["score"])[:3]
            detail[name] = {"chosen": chosen, "why": why,
                            "top3": [{"key": c["key"], "sharpe": c["score"],
                                      "pos_years": c["pos_years"], "n_trades": c["n_trades"]}
                                     for c in top]}
            if chosen is not None:
                m = lab == states.index(name)
                desired[m] = strategies[chosen][1][sl][m]
        win_out.append({"test_start": w["test_start"].isoformat(),
                        "test_end": w["test_end"].isoformat(),
                        "train_start": w["train_start"].isoformat(), "selection": detail})
        res = evaluator.run(spec, bars.iloc[sl], costs,
                            strategy=evaluator.fixed_signals(desired, exit_rules))
        stitched.append(oos_returns(res, w, 0))
    start, end = windows[0]["t1"], windows[-1]["t2"]
    oos = pd.DataFrame({"time": times.to_numpy()[start:end], "ret": np.concatenate(stitched)})
    assert len(oos) == sum(w["t2"] - w["t1"] for w in windows)   # 首尾相接、不重叠
    return {"oos": oos, "windows": win_out, "labels": labels, "states": states,
            "restricted": restricted, "windows_raw": windows, "bpy": bpy}
