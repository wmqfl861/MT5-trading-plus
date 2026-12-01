"""合成研究库（D67 彩排与测试用）：确定性、预写规则；不含任何真实行情。

彩排的"安慰剂输入"按预写规则生成（种子、参数都是常量，结果可复现）：

- H1 bar：2014-01-01 → 2026-03-01。2016 年及以前每天一根（模仿真实库早年只有
  日线级 bar 的稀疏史，检验数据资格起点），2017 年起工作日每小时一根，去掉
  纽约 17 点那一根（换日休市，点差模型在真实库里也没有这个桶）。周末与零星
  节假日缺口：每年固定几天不生成。
- 价格（缺省生成器 ``synth_bars``）：对数收益 = 漂移 + 波动 × 高斯噪声；波动有聚集
  （对数波动是平稳的 AR(1)：φ = 0.995、扰动 σ = 0.05），漂移是三状态马尔可夫链
  （−/0/+，每根 1% 概率换状态）——趋势与震荡交替。在这个库上首规格**不达标**，
  协议走"继续"路径（评估改进规格，总用量 7/8）。
- 价格（封存路径安慰剂 ``synth_bars_regimed``）：强趋势段（平滑漂移、低噪声）与
  快速回归段（OU，kappa 0.25）交替，段长 1,500–3,000 根随机；ER24 在趋势段高、在
  回归段低。它是**为了让首规格通过**而构造的：只用来演示"首规格通过即封存、
  0.50 无占位、总用量 6/8"这条机械路径，不是任何证据。
- 留出段（2023-10-24 → 2025-10-24）与锁箱段（2025-10-24 之后）的行**物理存在**，
  价格写 NaN 作哨兵：任何一次误读都会让装载断言或 A 层引擎的 OHLC 校验失败。
- 点差模型：24 个纽约小时里 23 个有桶（17 点缺），每桶 210 天覆盖，其中 **3 点是
  薄桶**（只有 5 天：有统计但覆盖不足 20 天——评审 RS5 的情形）；中位数、p90、p99
  互不相同且非零（换日前后的小时更宽）；水位严格早于留出段首根，行数容得下样本数。
- 合成库根下写 ``synthetic.json`` 标记：彩排模式要求有它，真实模式拒绝有它的库。
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np
import pandas as pd

from mt5quant.research.iterate.data import EXPECTED_CUTOFF, SYNTHETIC_MARKER
from mt5quant.research.iterate.ledger import canonical_json

REHEARSAL_SEED = 20261130
SEALED_PATH_SEED = 20261201
STORE_START = "2014-01-01"
STORE_END = "2026-03-01"
DENSE_FROM = "2017-01-01"
SPREAD_TICK_LAST = "2023-10-20T21:59:59"      # 严格早于留出段首根
SPREAD_TICK_FIRST = "2022-11-01T00:00:00"
THIN_HOUR_NY = 3
THIN_HOUR_DAYS = 5
HOLDOUT_START = "2023-10-24"


def synth_times(start=STORE_START, end=STORE_END) -> pd.DatetimeIndex:
    hourly = pd.date_range(start, end, freq="h", inclusive="left")
    dense = hourly[(hourly >= pd.Timestamp(DENSE_FROM)) & (hourly.dayofweek < 5)]
    ny_hour = dense.tz_localize("UTC").tz_convert("America/New_York").hour
    dense = dense[ny_hour != 17]                       # 换日休市：没有这一根
    holidays = pd.to_datetime([f"{y}-{md}" for y in range(2017, 2027)
                               for md in ("01-01", "12-25", "12-26", "01-15", "07-04")])
    dense = dense[~dense.normalize().isin(holidays)]
    sparse = hourly[(hourly < pd.Timestamp(DENSE_FROM)) & (hourly.hour == 0)
                    & (hourly.dayofweek < 5)]
    return dense.union(sparse).sort_values()


def _ohlc(times: pd.DatetimeIndex, close: np.ndarray, rng: np.random.Generator,
          vol: np.ndarray) -> pd.DataFrame:
    open_ = np.concatenate(([close[0]], close[:-1]))
    wick = np.abs(rng.normal(0.0, 0.35, len(close))) * vol
    high = np.maximum(open_, close) * (1.0 + wick)
    low = np.minimum(open_, close) * (1.0 - wick)
    frame = pd.DataFrame({"time": times.to_numpy(), "open": open_, "high": high,
                          "low": low, "close": close, "tick_volume": 1000,
                          "spread": 0, "real_volume": 0})
    # 哨兵：留出段与锁箱段的价格为 NaN（时间保留，供装载的上界断言使用）
    t = pd.to_datetime(frame["time"])
    frame.loc[t >= pd.Timestamp(HOLDOUT_START), ["open", "high", "low", "close"]] = np.nan
    return frame


def synth_bars(times: pd.DatetimeIndex, *, seed: int = REHEARSAL_SEED) -> pd.DataFrame:
    """缺省生成器：波动聚集 + 三状态漂移。首规格在这个库上不达标（继续路径）。"""
    rng = np.random.default_rng(seed)
    n = len(times)
    # 对数波动：平稳的 AR(1)（φ = 0.995，innov σ = 0.05 → 平稳标准差约 0.5），有聚集但不发散
    shocks = rng.normal(0.0, 0.05, n)
    log_vol = np.empty(n)
    lv = 0.0
    for i in range(n):
        lv = 0.995 * lv + shocks[i]
        log_vol[i] = lv
    vol = 0.0020 * np.exp(log_vol)
    state, drift = np.zeros(n), 0.00012
    s = 0
    switches = rng.random(n) < 0.01
    picks = rng.integers(-1, 2, n)
    for i in range(n):
        if switches[i]:
            s = int(picks[i])
        state[i] = s
    ret = state * drift + vol * rng.normal(0.0, 1.0, n)
    close = 1250.0 * np.exp(np.cumsum(ret))
    return _ohlc(times, close, rng, vol)


def synth_bars_regimed(times: pd.DatetimeIndex, *, seed: int = SEALED_PATH_SEED,
                       trend_drift: float = 0.00040, trend_vol: float = 0.00060,
                       range_kappa: float = 0.25, range_vol: float = 0.00150,
                       segment_bars: tuple[int, int] = (1500, 3000)) -> pd.DataFrame:
    """封存路径安慰剂：强趋势段与快速回归段交替（稀疏的早年一律按回归段生成）。"""
    rng = np.random.default_rng(seed)
    n = len(times)
    dense = np.asarray(times >= pd.Timestamp(DENSE_FROM))
    regime = np.zeros(n, dtype="int8")            # 0 回归段；+1 / −1 趋势段
    i = 0
    sign = 1
    while i < n:
        if not dense[i]:
            i += 1
            continue
        length = int(rng.integers(segment_bars[0], segment_bars[1] + 1))
        trend = bool(rng.random() < 0.5)
        if trend:
            sign = -sign
            regime[i:i + length] = sign
        i += length
    level = np.log(1250.0)
    close = np.empty(n)
    vol = np.where(regime != 0, trend_vol, range_vol)
    anchor = level
    eps = rng.normal(0.0, 1.0, n)
    for k in range(n):
        if regime[k] != 0:
            level += regime[k] * trend_drift + trend_vol * eps[k]
            anchor = level
        else:
            level += range_kappa * (anchor - level) + range_vol * eps[k]
        close[k] = np.exp(level)
    return _ohlc(times, close, rng, vol)


def synth_spread_payload() -> tuple[dict, dict]:
    """(model payload, watermarks)：非零、三统计量互不相同、17 点缺桶、3 点薄桶（5 天）、
    其余 210 天覆盖；水位行数 ≥ 各桶样本数之和、跨度容得下 210 天。"""
    hours = {}
    for h in range(24):
        if h == 17:
            continue
        base = 4.0e-5 if h not in (16, 18) else 6.0e-5     # 换日前后更宽
        days = THIN_HOUR_DAYS if h == THIN_HOUR_NY else 210
        hours[str(h)] = {"median": round(base * 0.90, 9), "p90": round(base, 9),
                         "p99": round(base * 1.35, 9), "n": days * 55, "n_days": days}
    payload = {"mode": "relative", "sampling": "bar_open_m1", "bucket_tz": "America/New_York",
               "per_symbol": {"XAUUSD": hours}, "overall_median": {"XAUUSD": 3.6e-5}}
    last_ms = int(pd.Timestamp(SPREAD_TICK_LAST).tz_localize("UTC").value // 1_000_000)
    first_ms = int(pd.Timestamp(SPREAD_TICK_FIRST).tz_localize("UTC").value // 1_000_000)
    samples = sum(v["n"] for v in hours.values())
    watermarks = {"XAUUSD": {"rows": max(5_000_000, samples * 10),
                             "first_msc": first_ms, "last_msc": last_ms}}
    return payload, watermarks


def write_store(root, bars: pd.DataFrame, *, payload: dict, watermarks: dict,
                source_cutoff=EXPECTED_CUTOFF, contract_size: float = 100.0,
                generator: str = "synth_bars", known_gaps=None) -> str:
    """写 {root}/bars/XAUUSD/H1/{data.parquet, meta.json}、costs/spread_model.json、
    specs/latest.json、synthetic.json（合成库标记）。返回 root。"""
    d = os.path.join(str(root), "bars", "XAUUSD", "H1")
    os.makedirs(d, exist_ok=True)
    bars.to_parquet(os.path.join(d, "data.parquet"), index=False)
    meta = {"symbol": "XAUUSD", "timeframe": "H1", "rows": int(len(bars)),
            "first_time": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
            "last_closed_time": pd.Timestamp(bars["time"].iloc[-1]).isoformat(),
            "source_cutoff": pd.Timestamp(source_cutoff).isoformat(),
            **({"known_gaps": [{"start": pd.Timestamp(a).isoformat(), "end": pd.Timestamp(b).isoformat(),
                                "reason": "synthetic gap for the in-fold reset check"}
                               for a, b in known_gaps]} if known_gaps else {}),
            "data_sha256": "synthetic:" + hashlib.sha256(
                canonical_json({"rows": int(len(bars)), "close_sha": hashlib.sha256(
                    pd.Series(bars["close"]).fillna(-1.0).to_numpy(dtype="float64").tobytes()
                ).hexdigest()}).encode()).hexdigest()}
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    c = os.path.join(str(root), "costs")
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "spread_model.json"), "w", encoding="utf-8") as f:
        json.dump({"version": 2, "mode": "relative", "watermarks": watermarks,
                   "model": payload,
                   "model_sha256": hashlib.sha256(canonical_json(payload).encode()).hexdigest()},
                  f, ensure_ascii=False, indent=1)
    s = os.path.join(str(root), "specs")
    os.makedirs(s, exist_ok=True)
    with open(os.path.join(s, "latest.json"), "w", encoding="utf-8") as f:
        json.dump({"XAUUSD": {"name": "XAUUSD", "contract_size": contract_size,
                              "volume_min": 0.01, "volume_step": 0.01, "volume_max": 200.0}},
                  f, ensure_ascii=False, indent=1)
    with open(os.path.join(str(root), SYNTHETIC_MARKER), "w", encoding="utf-8") as f:
        json.dump({"synthetic": True, "generator": generator, "real_bars": False},
                  f, ensure_ascii=False, indent=1)
    return str(root)


def make_synthetic_store(root, *, seed: int = REHEARSAL_SEED, regimed: bool = False,
                         gap: tuple[str, str] | None = None) -> str:
    """一键生成合成研究库（三段物理共存、非零合成点差、水位早于留出段首根、合成标记）。
    regimed=False：缺省生成器（继续路径）；True：封存路径安慰剂。
    gap=(start, end)：在开发段里挖一段已知数据缺口——缺口内的 bar 不生成，并登记进 meta 的
    known_gaps（start = 首根缺失 bar，end = 缺口后首根现存 bar），用来验收"折内缺口复位"。"""
    times = synth_times()
    bars = (synth_bars_regimed(times, seed=seed) if regimed
            else synth_bars(times, seed=seed))
    known = None
    if gap is not None:
        keep = ~np.asarray((times >= pd.Timestamp(gap[0])) & (times < pd.Timestamp(gap[1])))
        bars = bars[keep].reset_index(drop=True)
        after = times[times >= pd.Timestamp(gap[1])]
        known = [(pd.Timestamp(gap[0]), after[0] if len(after) else pd.Timestamp(gap[1]))]
    payload, watermarks = synth_spread_payload()
    return write_store(root, bars, payload=payload, watermarks=watermarks,
                       generator="synth_bars_regimed" if regimed else "synth_bars", known_gaps=known)
