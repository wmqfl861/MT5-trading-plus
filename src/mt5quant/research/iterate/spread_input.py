"""点差输入（成本模型）的装载与核对： tick 水位必须严格早于留出段首根（评审 R3）。

裁决三 C：成本输入与 bar 受同一研究上界约束；裁决四：现用的 2026 年点差缓存
不批准（tick 样本全在锁箱期之后），合资格输入是"严格截在 2023-10-24 00:00 UTC
之前"的终端 tick 导出，按现有纽约小时相对点差口径建模。本模块只做代码层的
检查——合不合格的来源由主会话与 A1 把关：

- ``load_spread_model(path, symbol, bound=留出段首根时刻)``：核对封装哈希、口径
  （relative / bar_open_m1 / 纽约分桶）、品种在表内、tick 水位存在且
  ``last_msc < bound``（毫秒 epoch，严格小于；等于也算越界）。任一不符即拒绝。
- 水位与模型互相核对（评审 RS6）：``watermarks`` 是封装里的自报字段，不在
  ``model_sha256`` 覆盖的负载里。这里用模型自己的覆盖去约束它——各小时样本数之和
  不能超过 tick 行数；任一小时覆盖的不同日期数不能超过 [first_msc, last_msc] 这段
  时间里可能的日期数。此外记录整份文件的 sha256 与"模型 + 水位"的输入指纹（进成本
  版本串与试次身份），供 A1 对照。
- 薄桶（评审 RS5、裁决五"平仓成本"）：有统计但覆盖天数 < min_days_per_hour 的小时。
  ``effective_model`` 把薄桶从模型里去掉——之后所有查询（包括引擎 A 成交路径上不带
  ``min_days_per_hour`` 的 ``spread_p90``）都把薄桶当缺桶：开仓侧并入禁入，平仓侧回退到
  **有效小时里 p90 的最大值**，薄桶不能按自己的 p90 平仓。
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
_MS_PER_DAY = 86_400_000


class SpreadInputError(RuntimeError):
    """点差输入不可用：封装损坏、口径不符、缺品种、缺水位、水位与模型不符或越过研究上界。"""


def _ms_to_iso(ms: int) -> str:
    return pd.Timestamp(int(ms), unit="ms", tz="UTC").isoformat()


def bound_to_ms(bound) -> int:
    return int(pd.Timestamp(bound).value // 1_000_000)


def _check_watermark(table: dict[int, SpreadStat], wm: dict, *, symbol: str) -> dict:
    """水位元组 (first_msc, last_msc, rows) 必须容得下模型自己的覆盖（评审 RS6）。

    - Σ各小时样本数 ≤ tick 行数（样本取自 tick，不可能多于 tick）；
    - 任一小时的不同日期数 ≤ [first_msc, last_msc] 可能有的日期数（按 UTC 日计，上界）。
    把 last_msc 改早到容不下覆盖天数的，这里拒绝；改早但跨度仍够的，从内部看不出——
    由整份文件的 sha256 与输入指纹供 A1 对照。
    """
    rows = int(wm["rows"])
    first_ms, last_ms = int(wm["first_msc"]), int(wm["last_msc"])
    total_n = int(sum(int(st.n) for st in table.values()))
    if total_n > rows:
        raise SpreadInputError(
            f"{symbol} 的点差模型各小时样本数之和 {total_n} 超过水位里的 tick 行数 {rows}"
            "——水位与模型不一致，拒绝装载")
    max_days = max((int(st.n_days) for st in table.values()), default=0)
    span_days = (last_ms - first_ms) // _MS_PER_DAY + 1
    if max_days > span_days:
        raise SpreadInputError(
            f"{symbol} 的点差模型有小时覆盖 {max_days} 个不同日期，但水位 "
            f"[{_ms_to_iso(first_ms)}, {_ms_to_iso(last_ms)}] 最多只有 {span_days} 天"
            "——水位与模型不一致，拒绝装载")
    return {"hour_samples_total": total_n, "max_hour_n_days": max_days,
            "watermark_span_days": int(span_days)}


def thin_hours(model: SpreadModel, symbol: str, *,
               min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> list[int]:
    """薄桶：有统计但覆盖天数 < min_days_per_hour 的纽约小时（升序）。"""
    out = []
    for h in range(24):
        try:
            st = model.stat(h, symbol=symbol)
        except ValueError:
            continue
        if int(st.n_days) < int(min_days_per_hour):
            out.append(h)
    return out


def effective_model(model: SpreadModel, symbol: str, *,
                    min_days_per_hour: int = MIN_DAYS_PER_HOUR
                    ) -> tuple[SpreadModel, list[int]]:
    """去掉薄桶的模型（RS5 / 裁决五）：返回 (有效模型, 被去掉的纽约小时)。

    去掉之后，引擎与装配层**不论是否传 min_days_per_hour** 都把薄桶当缺桶：开仓侧并入
    禁入（missing_hours 非空的小时不开仓），平仓侧回退到有效小时里 p90 的最大值。
    没有薄桶时原样返回同一个对象；薄桶去完后一个有效小时都不剩 → 拒绝（不能退回全表）。

    T259-⑧（2026-12-02 裁决）：全零点差拒装——按**有效桶**判断，去掉薄桶后
    有效小时的 p90 全为零（无有效桶、有效桶 p90 全零、或只有被剔除薄桶非零
    三种形态同一判据）→ 拒绝装配。只拒**恰为零**：不另设任意 bp 底价，任何
    正的 p90（多小都行）都放行，非零可由成本身份串区分快照。
    """
    thin = thin_hours(model, symbol, min_days_per_hour=min_days_per_hour)
    if not thin:
        _require_nonzero_effective_p90(model, symbol)
        return model, []
    d = model.to_dict()
    per = {s: {int(h): SpreadStat(**st) for h, st in hours.items()}
           for s, hours in d["per_symbol"].items()}
    for h in thin:
        per[symbol].pop(h, None)
    if not per[symbol]:
        raise SpreadInputError(
            f"{symbol} 的点差模型去掉 {len(thin)} 个薄桶后没有任何有效小时——拒绝装配成本")
    effective = SpreadModel(per, d["overall_median"], mode=model.mode,
                            sampling=model.sampling)
    _require_nonzero_effective_p90(effective, symbol)
    return effective, list(thin)


def _require_nonzero_effective_p90(model: SpreadModel, symbol: str) -> None:
    """有效小时 p90 必须非负且最大值为正。

    - T261-3a①（2026-12-02 独立评审非阻断观察①）：任一**有效桶** p90 < 0
      即拒装——负点差是负成本（Ask 腿"实扣"变"返还"），fail-closed；
      薄桶已在 ``effective_model`` 剔除、不在判据里。
    - T259-⑧：全零点差拒装（恰零判据，不设任意 bp 底价）。
    """
    p90s = []
    for h in range(24):
        try:
            p90s.append(model.stat(h, symbol=symbol).p90)
        except ValueError:
            continue                      # 有效模型里被剔除的小时照跳
    if not p90s:
        raise SpreadInputError(
            f"{symbol} 的点差模型没有任何有效小时——拒绝装配成本（T259-⑧）")
    negative = sorted(p for p in p90s if p < 0)
    if negative:
        raise SpreadInputError(
            f"{symbol} 的点差模型有 {len(negative)} 个有效小时的 p90 为负"
            f"（最小 {negative[0]:g}）——负点差不是可用的成本输入（负成本），"
            "拒绝装配（T261-3a①：任一有效桶 p90 < 0 即拒装、零写入）")
    if not (max(p90s) > 0.0):
        raise SpreadInputError(
            f"{symbol} 的点差模型全部 {len(p90s)} 个有效小时的 p90 为零"
            "（或只有被剔除薄桶非零）——零点差不是可用的成本输入，拒绝装配"
            "（T259-⑧；不设任意 bp 底价，只拒恰为零）")


def load_spread_model(path: str, symbol: str, *, bound,
                      min_days_per_hour: int = MIN_DAYS_PER_HOUR
                      ) -> tuple[SpreadModel, dict]:
    """读 v2 封装的点差缓存 → (SpreadModel, 水位与覆盖信息)。bound 是这次研究
    允许用到的最晚时刻（开发段上界 = 留出段首根）；tick 样本的最后一笔必须
    严格早于它。返回的是**原始**模型；装配成本前须经 ``effective_model`` 去薄桶。"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        file_sha256 = hashlib.sha256(raw).hexdigest()
        doc = json.loads(raw.decode("utf-8"))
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
    try:
        first_ms, last_ms = int(wm["first_msc"]), int(wm["last_msc"])
        rows = int(wm.get("rows", 0))
    except (TypeError, ValueError) as e:
        raise SpreadInputError(f"{symbol} 的 tick 水位不可解析（first/last/rows）") from e
    bound_ms = bound_to_ms(bound)
    if not (0 <= first_ms <= last_ms) or rows <= 0:
        raise SpreadInputError(f"{symbol} 的 tick 水位不可解析（first/last/rows）")
    if last_ms >= bound_ms:
        raise SpreadInputError(
            f"{symbol} 的点差缓存 tick 水位到 {_ms_to_iso(last_ms)}，不早于研究上界 "
            f"{pd.Timestamp(bound).isoformat()}——这份成本输入用了上界之后的行情，"
            "拒绝装载（裁决三 C / 裁决四）")
    consistency = _check_watermark(per[symbol], wm, symbol=symbol)
    model = SpreadModel(per, overall, mode=payload["mode"],
                        sampling=payload["sampling"])
    missing = list(model.missing_hours(symbol, min_days_per_hour=min_days_per_hour))
    thin = thin_hours(model, symbol, min_days_per_hour=min_days_per_hour)
    input_sha = hashlib.sha256(canonical_json(
        {"model": payload, "mode": mode, "watermarks": watermarks}).encode("utf-8")).hexdigest()
    info = {"spread_model_sha256": sha, "spread_input_sha256": input_sha,
            "spread_file_sha256": file_sha256,
            "tick_first_utc": _ms_to_iso(first_ms), "tick_last_utc": _ms_to_iso(last_ms),
            "tick_rows": rows, "bound": pd.Timestamp(bound).isoformat(),
            "missing_hours_ny": missing, "thin_hours_ny": thin,
            "covered_hours": sorted(h for h in range(24) if h not in missing),
            "min_days_per_hour": int(min_days_per_hour),
            "mode": model.mode, "sampling": model.sampling, "bucket_tz": BUCKET_TZ,
            "watermark_check": consistency}
    return model, info


def hour_table(model: SpreadModel, symbol: str, *, stat: str = "p90",
               min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> np.ndarray:
    """24 个纽约小时的点差统计量（相对值）；缺桶（含薄桶）= 有效小时 p90 的最大值。"""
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


def spread_summary(raw_model: SpreadModel, info: dict, symbol: str, *,
                   min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> dict:
    """A1 审整份模型用的摘要（裁决六 B6）：纽约 24 小时逐小时的原始覆盖天数、原缺桶（没有任何
    统计）、被剔除的薄桶（有统计但覆盖不足）、最终可开小时、回退 p90（有效小时里 p90 的最大值，
    缺桶与薄桶平仓都用它）、三个指纹（模型负载 / 模型 + 水位 / 整份文件）与阈值。"""
    rows = {}
    thin = set(info.get("thin_hours_ny") or thin_hours(raw_model, symbol, min_days_per_hour=min_days_per_hour))
    missing = set(info.get("missing_hours_ny") or raw_model.missing_hours(symbol, min_days_per_hour=min_days_per_hour))
    for h in range(24):
        try:
            st = raw_model.stat(h, symbol=symbol)
            rows[str(h)] = {"n_days": int(st.n_days), "n": int(st.n), "p90": st.p90,
                            "thin": h in thin, "tradable": h not in missing}
        except ValueError:
            rows[str(h)] = {"n_days": None, "n": None, "p90": None, "thin": False, "tradable": False}
    valid = [r["p90"] for r in rows.values() if r["tradable"]]
    return {"hours_ny": rows,
            "min_days_per_hour": int(min_days_per_hour),
            "raw_missing_hours": sorted(h for h in range(24) if rows[str(h)]["n_days"] is None),
            "thin_hours_removed": sorted(thin),
            "tradable_hours": sorted(h for h in range(24) if rows[str(h)]["tradable"]),
            "fallback_p90": max(valid) if valid else None,
            "n_tradable_hours": len(valid),
            "spread_model_sha256": info.get("spread_model_sha256"),
            "spread_input_sha256": info.get("spread_input_sha256"),
            "spread_file_sha256": info.get("spread_file_sha256"),
            "tick_first_utc": info.get("tick_first_utc"), "tick_last_utc": info.get("tick_last_utc"),
            "tick_rows": info.get("tick_rows"), "watermark_check": info.get("watermark_check")}


def describe_model(model: SpreadModel, symbol: str, *,
                   min_days_per_hour: int = MIN_DAYS_PER_HOUR) -> dict:
    """报告用：每小时覆盖天数与三个统计量（薄桶标 thin=True）。"""
    out = {}
    for h in range(24):
        try:
            st = model.stat(h, symbol=symbol)
        except ValueError:
            out[str(h)] = None
            continue
        if st.n_days < min_days_per_hour:
            out[str(h)] = {"thin": True, "n_days": int(st.n_days), "n": int(st.n),
                           "p90": st.p90}
            continue
        out[str(h)] = {"n_days": int(st.n_days), "n": int(st.n), "median": st.median,
                       "p90": st.p90, "p99": st.p99}
    return out


# ------------------------------------------- T259-G3 / T260-②（2026-12-02 裁决）

FREEZE_RECORD_KIND = "b2-spread-freeze"
FREEZE_RECORD_VERSION = 1


def require_declared_hours_valid(info: dict, symbol: str, hours,
                                 ) -> None:
    """声明进/出小时资格门（T260-②；T256 验源表 V11 的代码层）。

    声明小时落在缺桶（raw_missing）或薄桶（n_days < min_days_per_hour）→
    ``SpreadInputError``：预筛不能拿**回退价格**替声明小时签出代表性
    （08 时代表小时缺桶或覆盖不足 20 天 → 停在第 6 步，不得进第 7 步签出）。
    `info` 取 ``load_spread_model`` 的返回（missing_hours_ny / thin_hours_ny）。
    """
    missing = set(info.get("missing_hours_ny") or ())
    thin = set(info.get("thin_hours_ny") or ())
    bad = []
    for h in hours:
        h = int(h)
        if h in missing:
            bad.append(f"{h}（缺桶）")
        elif h in thin:
            bad.append(f"{h}（薄桶，n_days < {info.get('min_days_per_hour', MIN_DAYS_PER_HOUR)}）")
    if bad:
        raise SpreadInputError(
            f"{symbol} 的声明小时 " + "、".join(bad) + " 是缺统计小时——预筛"
            "代表小时资格不成立（T256 验源表 V11：停在第 6 步，不得用回退"
            "价格替它签出代表性；T260-②）")


def freeze_record(infos: dict[str, dict]) -> dict:
    """独立冻结记录（T259-G3）：三摘要 + 水位 + 上界，逐品种一节。

    形态与 T256 操作单「三个摘要」同口径：模型负载（spread_model_sha256）、
    模型+水位（spread_input_sha256，进成本版本串与试次身份）、整份文件
    （spread_file_sha256），加水位三元组与本次研究上界。``infos`` 取
    ``load_spread_model`` 的 info（键 = 品种）。
    """
    bounds = sorted({str(i.get("bound")) for i in infos.values()})
    if len(bounds) != 1:
        raise SpreadInputError(f"冻结记录要求单一上界，收到 {bounds}")
    return {
        "kind": FREEZE_RECORD_KIND,
        "version": FREEZE_RECORD_VERSION,
        "bound": bounds[0],
        "symbols": {sym: {
            "spread_model_sha256": info["spread_model_sha256"],
            "spread_input_sha256": info["spread_input_sha256"],
            "spread_file_sha256": info["spread_file_sha256"],
            "watermark": {"rows": int(info["tick_rows"]),
                          "first_msc": int(pd.Timestamp(info["tick_first_utc"]).value // 1_000_000),
                          "last_msc": int(pd.Timestamp(info["tick_last_utc"]).value // 1_000_000)},
        } for sym, info in sorted(infos.items())},
    }


def verify_freeze_record(record: dict, infos: dict[str, dict]) -> None:
    """把本次装载的 info 对到独立冻结记录（T259-G3）：任一字段不符即拒。

    核对项：kind/version、上界、每品种三摘要与水位三元组。等界、越界、
    改水位、换成另一份自洽快照都在这里被拒（差异字段如实列进报错）。
    """
    if not isinstance(record, dict) or record.get("kind") != FREEZE_RECORD_KIND:
        raise SpreadInputError(
            "冻结记录不是 B2 点差冻结件（kind 不符）——拒绝（T259-G3）")
    if int(record.get("version") or 0) != FREEZE_RECORD_VERSION:
        raise SpreadInputError(
            f"冻结记录版本不符（{record.get('version')!r} ≠ "
            f"{FREEZE_RECORD_VERSION}）——拒绝（T259-G3）")
    mism: list[str] = []
    bound_rec = record.get("bound")
    for sym, info in sorted(infos.items()):
        entry = (record.get("symbols") or {}).get(sym)
        if not isinstance(entry, dict):
            mism.append(f"{sym}: 冻结记录无此品种")
            continue
        for key in ("spread_model_sha256", "spread_input_sha256",
                    "spread_file_sha256"):
            if entry.get(key) != info.get(key):
                mism.append(f"{sym}: {key} 不符"
                            f"（冻结 {str(entry.get(key))[:16]}… ≠ 本次 "
                            f"{str(info.get(key))[:16]}…）")
        wm_rec = entry.get("watermark") or {}
        wm_now = {"rows": int(info["tick_rows"]),
                  "first_msc": int(pd.Timestamp(info["tick_first_utc"]).value // 1_000_000),
                  "last_msc": int(pd.Timestamp(info["tick_last_utc"]).value // 1_000_000)}
        if wm_rec != wm_now:
            mism.append(f"{sym}: 水位不符（冻结 {wm_rec} ≠ 本次 {wm_now}）")
        if bound_rec is not None and str(bound_rec) != str(info.get("bound")):
            mism.append(f"{sym}: 上界不符（冻结 {bound_rec} ≠ 本次 "
                        f"{info.get('bound')}）")
    if mism:
        raise SpreadInputError(
            "本次装载与独立冻结记录不一致——拒绝（T259-G3）："
            + "；".join(mism))
