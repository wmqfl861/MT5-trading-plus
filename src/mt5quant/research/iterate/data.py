"""B2 迭代线的数据装载与三段硬切（只读隔离研究库；主库 bar 不读）。

段（按日期硬切，左闭右开；codex 研究线裁决）：

    开发段 dev      [首根 bar, holdout_start)     迭代只在这里做
    留出段 holdout  [holdout_start, cutoff)       第一轮不读；显式开关才读
    锁箱  lockbox   [cutoff, ∞)                   永远不读

- cutoff = 研究上界：lockbox.json v2 的 global_cutoff，或研究导出库 meta 的
  source_cutoff（二者并存且不一致 → 拒绝；两者都没有 → 拒绝，X-03）。契约
  复用 mt5data.lockbox.effective_research_bound，不另造一套边界。
- holdout_start = cutoff − holdout_years 年（缺省 2）。

代码层防线（每一道都有测试）：

1. 读 parquet 时按 ``time < 读上界`` 做**谓词下推**（pyarrow filters）：读上界
   = 留出开关打开时的 cutoff、否则是 holdout_start。上界及之后的行在 Arrow
   扫描层被过滤，不进入返回的表，也就不进入任何计算。单行组的文件无法按
   行组跳读，但过滤发生在落成 DataFrame 之前——这是文件格式允许的最强口径。
2. 读后断言 ``max(time) < 读上界``、时间严格递增且无重复——违反即抛，不返回。
3. 页脚行数须等于 meta.rows（撕裂快照、半截文件拒绝）。
4. 留出段缺省截掉；``include_holdout=True`` 必须给 ``ledger`` 与 ``purpose``：
   先写一条 ``holdout_access`` 记录，再读数据。
5. 显式上界越过声明边界 → LockboxError（不做静默截断）。

数据资格（qualified_start）：开发段开头若有"只有日线级 bar"的稀疏年份，这些
年份不进任何计算（bar 计数是行数，不看价格）。

"一个字节都不进计算"的如实说明：页脚核对读的是 parquet 元数据（行数），
不解码价格列；边界契约读的是 lockbox.json / meta.json。研究库本身只含
cutoff 之前的行，这里的过滤是第二道防线——对带锁箱段的主库同样成立。
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from mt5data.lockbox import LockboxError, effective_research_bound
from mt5data.store import StoreConsistencyError, read_watermark

DEV = "dev"
HOLDOUT = "holdout"
LOCKBOX = "lockbox"


class HoldoutAccessError(RuntimeError):
    """读留出段而没有留痕（缺 ledger / purpose），或开关与边界矛盾。"""


def holdout_start_of(cutoff, years: int) -> pd.Timestamp:
    """留出段起点 = cutoff 往前 years 年（保留 cutoff 的时刻；2/29 → 2/28）。"""
    if isinstance(years, bool) or not isinstance(years, int) or years < 1:
        raise ValueError(f"holdout_years 须为正整数，收到 {years!r}")
    return pd.Timestamp(cutoff) - pd.DateOffset(years=years)


def bars_per_year_table(times) -> dict[int, int]:
    """{年: bar 数}（数据覆盖画像；只数行，不看价格）。"""
    t = pd.to_datetime(pd.Series(times))
    return {int(k): int(v) for k, v in t.dt.year.value_counts().sort_index().items()}


def qualified_start(times, *, min_share: float = 0.5) -> tuple[pd.Timestamp, dict]:
    """H1 数据资格起点：早年常有"只有日线级 bar"的稀疏史（XAUUSD 2014–2016 每年
    约 300 根），按年计数，第一个达到"全年 bar 数 ≥ min_share × 各年最大值"的
    年份的 1 月 1 日（参照取最大值而不是中位数：稀疏年占多数时中位数会被拉低）。
    之前的 bar 不进任何特征/信号/训练窗。返回 (起点, 画像 dict)。"""
    if not (0.0 < min_share <= 1.0):
        raise ValueError(f"min_share 须在 (0, 1]，收到 {min_share!r}")
    table = bars_per_year_table(times)
    if not table:
        raise ValueError("没有 bar，无法判定数据资格")
    peak = float(max(table.values()))
    if peak <= 0:
        raise ValueError("bar 计数为 0，无法判定数据资格")
    ok = {y: bool(c >= min_share * peak) for y, c in table.items()}
    good = [y for y in sorted(ok) if ok[y]]
    if not good:
        raise ValueError("没有任何一年达到数据资格门槛")
    start = pd.Timestamp(year=good[0], month=1, day=1)
    return start, {"bars_per_year": table, "max_bars_per_year": peak,
                   "qualified_year": good[0], "min_share": float(min_share),
                   "excluded_years": [y for y in sorted(table) if y < good[0]]}


def resolve_bound(data_root, symbol: str, timeframe: str) -> tuple[pd.Timestamp, tuple[str, ...]]:
    """(声明研究上界, 来源标签)。无声明边界 → LockboxError（fail-closed）。"""
    bound = effective_research_bound(data_root, symbol, timeframe)
    if bound.declared is None:
        raise LockboxError(
            f"{symbol}/{timeframe} 没有任何已声明的研究上界（lockbox.json / "
            "meta.source_cutoff / ext manifest 均缺）——拒绝读取")
    return pd.Timestamp(bound.declared), tuple(bound.sources)


def assert_within(frame: pd.DataFrame, bound, what: str) -> None:
    """断言 frame 的 bar 全部早于 bound 且时间严格递增无重复；违反即抛。"""
    if len(frame) == 0:
        raise ValueError(f"{what}：读上界内没有 bar")
    t = pd.to_datetime(frame["time"])
    bound_ts = pd.Timestamp(bound)
    if not bool((t < bound_ts).all()):
        raise LockboxError(
            f"{what}：含 {bound_ts.isoformat()} 及之后的 bar（最后一根 "
            f"{t.max().isoformat()}）——拒绝返回")
    if not t.is_monotonic_increasing or bool(t.duplicated().any()):
        raise ValueError(f"{what}：time 须严格升序且无重复")


def load_frame(data_root, symbol: str, timeframe: str, *, read_bound) -> pd.DataFrame | None:
    """读 [首根, read_bound) 的 bar（谓词下推 + 读后断言）；无数据文件 → None。

    read_bound 不得晚于声明研究上界（越过 → LockboxError）。
    """
    declared, _ = resolve_bound(data_root, symbol, timeframe)
    read_bound = pd.Timestamp(read_bound)
    if read_bound > declared:
        raise LockboxError(
            f"请求读上界 {read_bound.isoformat()} 越过 {symbol}/{timeframe} 的研究"
            f"上界 {declared.isoformat()}——显式请求不做静默截断")
    path = os.path.join(str(data_root), "bars", symbol, timeframe.upper(),
                        "data.parquet")
    if not os.path.exists(path):
        return None
    import pyarrow.parquet as pq   # 延迟导入：缺 pyarrow 时由调用方决定是否跳过

    meta = read_watermark(data_root, symbol, timeframe)
    num_rows = pq.ParquetFile(path).metadata.num_rows
    if meta is not None and "rows" in meta and int(meta["rows"]) != int(num_rows):
        raise StoreConsistencyError(
            f"{symbol}/{timeframe}：parquet 页脚 {num_rows} 行 ≠ meta.rows "
            f"{meta['rows']}——撕裂快照或半截文件，拒绝读取")
    table = pq.read_table(path, filters=[("time", "<", read_bound.to_pydatetime())])
    frame = table.to_pandas()
    assert_within(frame, read_bound, f"{symbol}/{timeframe} 装载结果")
    return frame.reset_index(drop=True)


@dataclass(frozen=True)
class Segments:
    """三段切分的结果：dev 一定有；holdout 只在显式开关下非 None；锁箱段永不返回。"""

    dev: pd.DataFrame
    cutoff: pd.Timestamp
    holdout_start: pd.Timestamp
    declared_by: tuple[str, ...]
    holdout: pd.DataFrame | None = None

    def describe(self) -> dict:
        def span(frame):
            if frame is None or len(frame) == 0:
                return None
            t = pd.to_datetime(frame["time"])
            return {"rows": int(len(frame)), "first": t.iloc[0].isoformat(),
                    "last": t.iloc[-1].isoformat()}
        return {"dev": span(self.dev), "holdout": span(self.holdout),
                "holdout_read": self.holdout is not None,
                "cutoff": self.cutoff.isoformat(),
                "holdout_start": self.holdout_start.isoformat(),
                "declared_by": list(self.declared_by)}


def load_segments(data_root, symbol: str, timeframe: str, *,
                  holdout_years: int = 2, include_holdout: bool = False,
                  ledger=None, purpose: str = "", reader: str = "") -> Segments:
    """装载并三段硬切。缺省只返回开发段（留出段不读）。

    include_holdout=True（第一轮不许打开）：必须同时给 ledger（TrialLedger）
    与 purpose/reader——先追加 holdout_access 记录，再把留出段放进返回值；
    锁箱段在任何开关下都不读。
    """
    cutoff, sources = resolve_bound(data_root, symbol, timeframe)
    holdout_start = holdout_start_of(cutoff, holdout_years)
    if include_holdout:
        if ledger is None or not purpose or not reader:
            raise HoldoutAccessError(
                "读留出段必须同时给出 ledger（留痕）、purpose 与 reader——"
                "缺任一项即拒绝")
        ledger.append({"kind": "holdout_access", "symbol": symbol,
                       "timeframe": timeframe.upper(), "reader": reader,
                       "purpose": purpose,
                       "segment_start": holdout_start.isoformat(),
                       "segment_end": cutoff.isoformat()})
    read_bound = cutoff if include_holdout else holdout_start
    frame = load_frame(data_root, symbol, timeframe, read_bound=read_bound)
    if frame is None:
        raise FileNotFoundError(
            f"研究库没有 {symbol}/{timeframe} 的 data.parquet")
    t = pd.to_datetime(frame["time"])
    dev = frame[t < holdout_start].reset_index(drop=True)
    assert_within(dev, holdout_start, "开发段")
    holdout = None
    if include_holdout:
        holdout = frame[t >= holdout_start].reset_index(drop=True)
        assert_within(holdout, cutoff, "留出段")
    return Segments(dev=dev, cutoff=cutoff, holdout_start=holdout_start,
                    declared_by=sources, holdout=holdout)
