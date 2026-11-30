"""点差输入（成本模型）的装载与核对： tick 水位必须严格早于留出段首根（评审 R3）。

裁决三 C：成本输入与 bar 受同一研究上界约束；裁决四：现用的 2026 年点差缓存
不批准（tick 样本全在锁箱期之后），合资格输入是"严格截在 2023-10-24 00:00 UTC
之前"的终端 tick 导出，按现有纽约小时相对点差口径建模。本模块只做代码层的
检查——合不合格的来源由主会话与 A1 把关：

- ``load_spread_model(path, symbol, bound=留出段首根时刻)``：核对封装哈希、口径
  （relative / bar_open_m1 / 纽约分桶）、品种在表内、tick 水位存在且
  ``last_msc < bound``（毫秒 epoch，严格小于；等于也算越界）。任一不符即拒绝。
- ``hour_table``：各纽约小时的有效统计量。有效小时 = 覆盖天数 ≥ min_days_per_hour
  （缺省 20，与 sessions.toml [costs] 同值）；缺桶的回退值是**有效小时里 p90 的
  最大值**，不论请求的统计量是什么（sessions.toml：出场成本取全天最大 p90；评审
  S3 的 B-2）。统计量只认 median / p90 / p99（S3：不校验就会静默跑错口径）。
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from mt5quant.costs.spread import BUCKET_TZ, SAMPLINGS, SpreadModel, SpreadStat
from mt5quant.research.iterate.ledger import canonical_json

SPREAD_STATS = ("median", "p90", "p99")
MIN_DAYS_PER_HOUR = 20


class SpreadInputError(RuntimeError):
    """点差输入不可用：封装损坏、口径不符、缺品种或缺水位、tick 水位越过研究上界。"""


def _ms_to_iso(ms: int) -> str:
    return pd.Timestamp(int(ms), unit="ms", tz="UTC").isoformat()


def bound_to_ms(bound) -> int:
    return int(pd.Timestamp(bound).value // 1_000_000)


def load_spread_model(path: str, symbol: str, *, bound,
                      min_days_per_hour: int = MIN_DAYS_PER_HOUR
                      ) -> tuple[SpreadModel, dict]:
    """读 v2 封装的点差缓存 → (SpreadModel, 水位与覆盖信息)。bound 是这次研究
    允许用到的最晚时刻（开发段上界 = 留出段首根）；tick 样本的最后一笔必须
    严格早于它。"""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        payload = doc["model"]
        sha = doc["model_sha256"]
        watermarks = doc["watermarks"]
        mode = doc.get("mode", payload.get("mode"))
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SpreadInputError(f"点差缓存不可读或结构不完整（{type(e).__name__}）") from e
    if hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest() != sha:
        raise SpreadInputError("点差缓存的 model_sha256 与模型内容不一致——拒绝使用")
    if (payload.get("mode") != "relative" or payload.get("bucket_tz") != BUCKET_TZ
            or payload.get("sampling") != "bar_open_m1" or mode != "relative"):
        raise SpreadInputError(
            "点差缓存口径须为 relative / bar_open_m1 / 纽约分桶——拒绝使用")
    if payload.get("sampling") not in SAMPLINGS:
        raise SpreadInputError("点差缓存 sampling 非法")
    try:
        per = {s: {int(h): SpreadStat(**st) for h, st in hours.items()}
               for s, hours in payload["per_symbol"].items()}
        overall = {s: float(v) for s, v in payload["overall_median"].items()}
    except (KeyError, TypeError, ValueError) as e:
        raise SpreadInputError(f"点差缓存的模型负载非法（{e}）") from e
    if symbol not in per:
        raise SpreadInputError(f"{symbol} 不在点差缓存中")
    wm = (watermarks or {}).get(symbol)
    if not isinstance(wm, dict) or "last_msc" not in wm or "first_msc" not in wm:
        raise SpreadInputError(f"{symbol} 的点差缓存没有 tick 水位（first_msc/last_msc）——拒绝")
    first_ms, last_ms = int(wm["first_msc"]), int(wm["last_msc"])
    bound_ms = bound_to_ms(bound)
    if not (0 <= first_ms <= last_ms) or int(wm.get("rows", 0)) <= 0:
        raise SpreadInputError(f"{symbol} 的 tick 水位不可解析（first/last/rows）")
    if last_ms >= bound_ms:
        raise SpreadInputError(
            f"{symbol} 的点差缓存 tick 水位到 {_ms_to_iso(last_ms)}，不早于研究上界 "
            f"{pd.Timestamp(bound).isoformat()}——这份成本输入用了上界之后的行情，"
            "拒绝装载（裁决三 C / 裁决四）")
    model = SpreadModel(per, overall, mode=payload["mode"],
                        sampling=payload["sampling"])
    missing = list(model.missing_hours(symbol, min_days_per_hour=min_days_per_hour))
    info = {"spread_model_sha256": sha, "tick_first_utc": _ms_to_iso(first_ms),
            "tick_last_utc": _ms_to_iso(last_ms), "tick_rows": int(wm.get("rows", 0)),
            "bound": pd.Timestamp(bound).isoformat(), "missing_hours_ny": missing,
            "covered_hours": sorted(h for h in range(24) if h not in missing),
            "min_days_per_hour": int(min_days_per_hour),
            "mode": model.mode, "sampling": model.sampling, "bucket_tz": BUCKET_TZ}
    return model, info


def hour_table(model: SpreadModel, symbol: str, *, stat: str = "p90",
               min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> np.ndarray:
    """24 个纽约小时的点差统计量（相对值）；缺桶 = 有效小时 p90 的最大值。"""
    if stat not in SPREAD_STATS:
        raise ValueError(f"stat 须为 {SPREAD_STATS} 之一，收到 {stat!r}")
    if model.mode != "relative":
        raise ValueError(f"点差模型口径须为 relative，收到 {model.mode!r}")
    missing = set(model.missing_hours(symbol, min_days_per_hour=int(min_days_per_hour)))
    valid = {h: model.stat(h, symbol=symbol) for h in range(24) if h not in missing}
    if not valid:
        raise ValueError(f"{symbol} 的点差模型没有任何覆盖达标的小时")
    fallback = max(s.p90 for s in valid.values())
    table = np.array([getattr(valid[h], stat) if h in valid else fallback
                      for h in range(24)], dtype="float64")
    if not np.all(np.isfinite(table)) or np.any(table < 0):
        raise ValueError("点差统计量含非有限值或负数")
    return table


def describe_model(model: SpreadModel, symbol: str, *,
                   min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> dict:
    """报告用：每小时覆盖天数与三个统计量。"""
    out = {}
    for h in range(24):
        try:
            st = model.stat(h, symbol=symbol)
        except ValueError:
            out[str(h)] = None
            continue
        out[str(h)] = (None if st.n_days < min_days_per_hour else {
            "n_days": int(st.n_days), "n": int(st.n), "median": st.median,
            "p90": st.p90, "p99": st.p99})
    return out
