"""合成研究库（D67 彩排与测试用）：确定性、预写规则；不含任何真实行情。

彩排的"安慰剂输入"按预写规则生成（种子、参数都是常量，结果可复现）：

- H1 bar：2014-01-01 → 2026-03-01。2016 年及以前每天一根（模仿真实库早年只有
  日线级 bar 的稀疏史，检验数据资格起点），2017 年起工作日每小时一根，去掉
  纽约 17 点那一根（换日休市，点差模型在真实库里也没有这个桶）。周末与零星
  节假日缺口：每年固定几天不生成。
- 价格：对数收益 = 漂移 + 波动 × 高斯噪声；波动有聚集（对数波动是平稳的 AR(1)：
  φ = 0.995、扰动 σ = 0.05），漂移是三状态马尔可夫链（−/0/+，每根 1% 概率换状态）
  ——趋势与震荡交替，趋势族与均值回归族都有事可做。
- 留出段（2023-10-24 → 2025-10-24）与锁箱段（2025-10-24 之后）的行**物理存在**，
  价格写 NaN 作哨兵：任何一次误读都会让装载断言或 A 层引擎的 OHLC 校验失败。
- 点差模型：24 个纽约小时里 23 个有桶（17 点缺），每桶 210 天覆盖；中位数、
  p90、p99 互不相同且非零（换日前后的小时更宽）；水位严格早于留出段首根。
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np
import pandas as pd

from mt5quant.research.iterate.data import EXPECTED_CUTOFF
from mt5quant.research.iterate.ledger import canonical_json

REHEARSAL_SEED = 20261130
STORE_START = "2014-01-01"
STORE_END = "2026-03-01"
DENSE_FROM = "2017-01-01"
SPREAD_TICK_LAST = "2023-10-20T21:59:59"      # 严格早于留出段首根
SPREAD_TICK_FIRST = "2022-11-01T00:00:00"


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


def synth_bars(times: pd.DatetimeIndex, *, seed: int = REHEARSAL_SEED) -> pd.DataFrame:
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
    open_ = np.concatenate(([close[0]], close[:-1]))
    wick = np.abs(rng.normal(0.0, 0.35, n)) * vol
    high = np.maximum(open_, close) * (1.0 + wick)
    low = np.minimum(open_, close) * (1.0 - wick)
    frame = pd.DataFrame({"time": times.to_numpy(), "open": open_, "high": high,
                          "low": low, "close": close, "tick_volume": 1000,
                          "spread": 0, "real_volume": 0})
    # 哨兵：留出段与锁箱段的价格为 NaN（时间保留，供装载的上界断言使用）
    t = pd.to_datetime(frame["time"])
    frame.loc[t >= pd.Timestamp("2023-10-24"), ["open", "high", "low", "close"]] = np.nan
    return frame


def synth_spread_payload() -> tuple[dict, dict]:
    """(model payload, watermarks)：非零、三统计量互不相同、17 点缺桶、210 天覆盖。"""
    hours = {}
    for h in range(24):
        if h == 17:
            continue
        base = 4.0e-5 if h not in (16, 18) else 6.0e-5     # 换日前后更宽
        hours[str(h)] = {"median": round(base * 0.90, 9), "p90": round(base, 9),
                         "p99": round(base * 1.35, 9), "n": 210 * 55, "n_days": 210}
    payload = {"mode": "relative", "sampling": "bar_open_m1", "bucket_tz": "America/New_York",
               "per_symbol": {"XAUUSD": hours}, "overall_median": {"XAUUSD": 3.6e-5}}
    last_ms = int(pd.Timestamp(SPREAD_TICK_LAST).tz_localize("UTC").value // 1_000_000)
    first_ms = int(pd.Timestamp(SPREAD_TICK_FIRST).tz_localize("UTC").value // 1_000_000)
    watermarks = {"XAUUSD": {"rows": 5_000_000, "first_msc": first_ms, "last_msc": last_ms}}
    return payload, watermarks


def write_store(root, bars: pd.DataFrame, *, payload: dict, watermarks: dict,
                source_cutoff=EXPECTED_CUTOFF, contract_size: float = 100.0) -> str:
    """写 {root}/bars/XAUUSD/H1/{data.parquet, meta.json}、costs/spread_model.json、
    specs/latest.json。返回 root。"""
    d = os.path.join(str(root), "bars", "XAUUSD", "H1")
    os.makedirs(d, exist_ok=True)
    bars.to_parquet(os.path.join(d, "data.parquet"), index=False)
    meta = {"symbol": "XAUUSD", "timeframe": "H1", "rows": int(len(bars)),
            "first_time": pd.Timestamp(bars["time"].iloc[0]).isoformat(),
            "last_closed_time": pd.Timestamp(bars["time"].iloc[-1]).isoformat(),
            "source_cutoff": pd.Timestamp(source_cutoff).isoformat(),
            "data_sha256": "synthetic:" + hashlib.sha256(
                canonical_json({"rows": int(len(bars))}).encode()).hexdigest()[:16]}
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
    return str(root)


def make_synthetic_store(root, *, seed: int = REHEARSAL_SEED) -> str:
    """一键生成合成研究库（三段物理共存、非零合成点差、水位早于留出段首根）。"""
    bars = synth_bars(synth_times(), seed=seed)
    payload, watermarks = synth_spread_payload()
    return write_store(root, bars, payload=payload, watermarks=watermarks)
