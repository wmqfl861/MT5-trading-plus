"""B2 迭代线的数据装载：开发视图、留出段领取、锁箱永不读（只读隔离研究库）。

段（裁决三 B，按日期硬切，左闭右开）：

    开发段 dev      [首根 bar, holdout_start)      开发者只拿这一段
    留出段 holdout  [holdout_start, cutoff)        整项研究最多用一次；领取前记账
    锁箱  lockbox   [cutoff, ∞)                    永不读

cutoff = 钉住的期望上界 EXPECTED_CUTOFF（2025-10-24 00:00 UTC）；库里的声明
（lockbox.json v2 的 global_cutoff 或研究导出库 meta.source_cutoff）必须与它
**完全相等**，不等即拒绝（评审 S1：单一声明被改写时装载函数要能自证）。
holdout_start = cutoff − HOLDOUT_YEARS 年。

行数说明（D71）：本模块略超 300 行，多出的是五道防线与留出领取契约的文档，以及两个台账
共用的数据身份（哈希、凭证数据类）；不拆是因为"边界只有一个来源"。

代码层防线（每道都有测试）：

1. 研究者唯一入口是 ``load_dev_view``：读上界 = holdout_start，parquet 按
   ``time < 读上界`` 做谓词下推，留出段与锁箱段的行不进返回帧。
2. 读后断言：max(time) < 读上界、时间严格递增无重复、没有 NaT（评审 S4）、
   页脚行数 = meta.rows。显式上界不是公开参数。
3. 留出段只能经 ``load_holdout(ledger=..., claim=...)`` 读：claim 必须是某个台账
   （影子 JSONL 或正式台账适配层）对**这段数据的固定身份**发出的领取凭证，且在
   那个台账里此刻仍是 claimed；没有台账、没有凭证、凭证身份不符、凭证已结算，
   都拒绝。领取"一次"的语义在台账侧：同一身份第二次领取被拒，失败也计用
   （评审 R1、裁决三 B/D）。
4. 留出数据身份 = 品种/周期/起止 + meta.json 字节哈希 + parquet **文件**字节哈希
   + 导出段内容指纹 + 行数。对文件字节求哈希不解码任何行、不进任何计算（与
   mt5data.store.load_bars_checked 的 content_sha256 同一做法）。

如实说明：谓词在 Arrow 扫描层对每一行的 time 列求值（含上界之后的行），
只有 time 列参与比较，价格列与上界之后的行都不落成 DataFrame、不进任何计算；
页脚核对与文件哈希只读 parquet 的元数据和字节。
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass

import pandas as pd

from mt5data.lockbox import LockboxError, effective_research_bound
from mt5data.store import StoreConsistencyError, read_watermark

EXPECTED_CUTOFF = pd.Timestamp("2025-10-24T00:00:00")   # 裁决三 B：全局 cutoff，钉住
HOLDOUT_YEARS = 2                                        # 裁决三 B：两年留出段
DEV = "dev"
HOLDOUT = "holdout"
LOCKBOX = "lockbox"
CLAIM_OPEN = "claimed"
CLAIM_DONE = ("revealed", "failed")                     # 领取的两种终态；都算"已用"


class HoldoutAccessError(RuntimeError):
    """没有领取凭证、凭证不符或已结束，却要读留出段。"""


class HoldoutAlreadyClaimedError(HoldoutAccessError):
    """这段留出数据已被领取过（整项研究只能用一次；失败也计用）。"""


@dataclass(frozen=True)
class HoldoutClaim:
    """台账发出的留出段领取凭证（只由台账的 claim_holdout 产生）。"""

    claim_id: str
    identity: str
    ledger: str
    status: str
    purpose: str
    actor: str
    claimed_at: str


@dataclass(frozen=True)
class DevView:
    """开发视图：bar 全部早于 holdout_start；带数据身份供台账登记。"""

    bars: pd.DataFrame
    cutoff: pd.Timestamp
    holdout_start: pd.Timestamp
    declared_by: tuple[str, ...]
    identity: dict

    def describe(self) -> dict:
        t = pd.to_datetime(self.bars["time"])
        return {"rows": int(len(self.bars)), "first": t.iloc[0].isoformat(),
                "last": t.iloc[-1].isoformat(),
                "cutoff": self.cutoff.isoformat(),
                "holdout_start": self.holdout_start.isoformat(),
                "declared_by": list(self.declared_by),
                "identity": dict(self.identity),
                "holdout_read": False, "lockbox_read": False}


def holdout_start_of(cutoff, years: int = HOLDOUT_YEARS) -> pd.Timestamp:
    """留出段起点 = cutoff 往前 years 年（保留 cutoff 的时刻；2/29 → 2/28）。"""
    if isinstance(years, bool) or not isinstance(years, int) or years < 1:
        raise ValueError(f"holdout_years 须为正整数，收到 {years!r}")
    return pd.Timestamp(cutoff) - pd.DateOffset(years=years)


def assert_within(frame: pd.DataFrame, bound, what: str) -> None:
    """断言 frame 的 bar 全部早于 bound、时间无 NaT 且严格递增无重复；违反即抛。"""
    if len(frame) == 0:
        raise ValueError(f"{what}：读上界内没有 bar")
    t = pd.to_datetime(frame["time"])
    bound_ts = pd.Timestamp(bound)
    if t.isna().any():
        first = int(t.isna().to_numpy().nonzero()[0][0])
        raise ValueError(f"{what}：time 含 NaT（第 {first} 行）——拒绝")
    if not bool((t < bound_ts).all()):
        raise LockboxError(
            f"{what}：含 {bound_ts.isoformat()} 及之后的 bar（最后一根 "
            f"{t.max().isoformat()}）——拒绝返回")
    if not t.is_monotonic_increasing or bool(t.duplicated().any()):
        raise ValueError(f"{what}：time 须严格升序且无重复")


# ---------------------------------------------------------------- 内部：边界与读

def _series_path(data_root, symbol: str, timeframe: str) -> str:
    return os.path.join(str(data_root), "bars", symbol, timeframe.upper(),
                        "data.parquet")


def _meta_path(data_root, symbol: str, timeframe: str) -> str:
    return os.path.join(str(data_root), "bars", symbol, timeframe.upper(),
                        "meta.json")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def series_identity(data_root, symbol: str, timeframe: str) -> dict:
    """序列的数据身份：meta.json 的字节哈希、parquet **文件**的字节哈希、导出段内容
    指纹、声明行数。文件哈希与 mt5data.store.load_bars_checked 的 content_sha256 同一
    做法（对文件字节求哈希，不解码行、不进任何计算）——两份元数据相同、价格不同
    的库身份不同。正式台账 runs.data_sha256 与这里不是同一个量（那是开发段 bar 的
    内容哈希，由调用方另算）。"""
    mp = _meta_path(data_root, symbol, timeframe)
    pp = _series_path(data_root, symbol, timeframe)
    if not os.path.exists(mp) or not os.path.exists(pp):
        raise FileNotFoundError(f"研究库没有 {symbol}/{timeframe} 的 meta.json / data.parquet")
    with open(mp, encoding="utf-8") as f:
        meta = json.load(f)
    return {"symbol": symbol, "timeframe": timeframe.upper(),
            "meta_sha256": _sha256_file(mp),
            "parquet_sha256": _sha256_file(pp),
            "export_sha256": meta.get("data_sha256"),
            "meta_rows": meta.get("rows")}


def holdout_identity(identity: dict, *, holdout_start, cutoff) -> str:
    """留出段的固定身份：品种/周期 + 起止 + 序列元数据身份的规范化 JSON 哈希。"""
    payload = {"symbol": identity["symbol"], "timeframe": identity["timeframe"],
               "holdout_start": pd.Timestamp(holdout_start).isoformat(),
               "cutoff": pd.Timestamp(cutoff).isoformat(),
               "meta_sha256": identity["meta_sha256"],
               "parquet_sha256": identity["parquet_sha256"],
               "export_sha256": identity["export_sha256"],
               "meta_rows": identity["meta_rows"]}
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _bound(data_root, symbol: str, timeframe: str, *, expected_cutoff):
    """(声明上界, 来源标签)。声明必须等于钉住的期望上界；无声明 → 拒绝。"""
    bound = effective_research_bound(data_root, symbol, timeframe)
    if bound.declared is None:
        raise LockboxError(
            f"{symbol}/{timeframe} 没有任何已声明的研究上界（lockbox.json / "
            "meta.source_cutoff / ext manifest 均缺）——拒绝读取")
    declared = pd.Timestamp(bound.declared)
    expected = pd.Timestamp(expected_cutoff)
    if declared != expected:
        raise LockboxError(
            f"{symbol}/{timeframe} 声明的研究上界 {declared.isoformat()} 与钉住的"
            f"期望上界 {expected.isoformat()} 不符——拒绝（上界只能由裁决改动并改代码）")
    return declared, tuple(bound.sources)


def _read_bounded(data_root, symbol: str, timeframe: str, *, read_bound,
                  expected_cutoff) -> pd.DataFrame | None:
    """读 [首根, read_bound) 的 bar（私有：显式上界不是公开参数）。

    谓词下推 = ``time < read_bound 或 time 为空/NaT``：NaT 行不被静默丢弃，
    而是随行返回、由 assert_within 拒绝（评审 S4）。读上界不得晚于声明上界。
    """
    declared, _ = _bound(data_root, symbol, timeframe, expected_cutoff=expected_cutoff)
    read_bound = pd.Timestamp(read_bound)
    if read_bound > declared:
        raise LockboxError(
            f"读上界 {read_bound.isoformat()} 越过 {symbol}/{timeframe} 的研究上界 "
            f"{declared.isoformat()}——拒绝")
    path = _series_path(data_root, symbol, timeframe)
    if not os.path.exists(path):
        return None
    import pyarrow.compute as pc
    import pyarrow.parquet as pq   # 延迟导入：缺 pyarrow 时由调用方决定是否跳过

    meta = read_watermark(data_root, symbol, timeframe) or {}
    num_rows = pq.ParquetFile(path).metadata.num_rows
    if "rows" in meta and int(meta["rows"]) != int(num_rows):
        raise StoreConsistencyError(
            f"{symbol}/{timeframe}：parquet 页脚 {num_rows} 行 ≠ meta.rows "
            f"{meta['rows']}——撕裂快照或半截文件，拒绝读取")
    t = pc.field("time")
    predicate = (t < read_bound.to_pydatetime()) | t.is_null()
    frame = pq.read_table(path, filters=predicate).to_pandas()
    assert_within(frame, read_bound, f"{symbol}/{timeframe} 装载结果")
    return frame.reset_index(drop=True)


# ---------------------------------------------------------------- 公开：开发视图与留出段

def load_dev_view(data_root, symbol: str, timeframe: str, *,
                  expected_cutoff=EXPECTED_CUTOFF,
                  holdout_years: int = HOLDOUT_YEARS,
                  start=None) -> DevView:
    """开发视图 [max(start, 首根), holdout_start)。研究者只有这一个入口；
    它永远不会返回留出段或锁箱段的行。"""
    cutoff, sources = _bound(data_root, symbol, timeframe,
                             expected_cutoff=expected_cutoff)
    holdout_start = holdout_start_of(cutoff, holdout_years)
    identity = series_identity(data_root, symbol, timeframe)
    frame = _read_bounded(data_root, symbol, timeframe, read_bound=holdout_start,
                          expected_cutoff=expected_cutoff)
    if frame is None:
        raise FileNotFoundError(
            f"研究库没有 {symbol}/{timeframe} 的 data.parquet")
    if start is not None:
        frame = frame[pd.to_datetime(frame["time"]) >= pd.Timestamp(start)]
    frame = frame.reset_index(drop=True)
    assert_within(frame, holdout_start, "开发视图")
    return DevView(bars=frame, cutoff=cutoff, holdout_start=holdout_start,
                   declared_by=sources, identity=identity)


def load_holdout(data_root, symbol: str, timeframe: str, *, ledger, claim: HoldoutClaim,
                 expected_cutoff=EXPECTED_CUTOFF,
                 holdout_years: int = HOLDOUT_YEARS) -> pd.DataFrame:
    """留出段 [holdout_start, cutoff)：**只有持领取凭证的独立保管方**能读。

    凭证必须（1）是 HoldoutClaim；（2）在发出它的台账里此刻仍是 claimed（结算后
    不能再读——以台账为准，凭证对象上的状态不算）；（3）身份与本库这段留出数据的
    固定身份相同。读出后由调用方结算凭证（revealed / failed）；同一身份的第二次
    领取在台账侧被拒。锁箱段的行永不返回。"""
    if not isinstance(claim, HoldoutClaim):
        raise HoldoutAccessError(
            "读留出段必须持台账发出的领取凭证（HoldoutClaim）——没有凭证即拒绝")
    if ledger is None or not hasattr(ledger, "claim_status"):
        raise HoldoutAccessError("读留出段必须带上发出凭证的台账——没有台账即拒绝")
    if ledger.claim_status(claim.claim_id) != CLAIM_OPEN:
        raise HoldoutAccessError(
            f"领取凭证 {claim.claim_id} 已结束或不存在（台账状态 "
            f"{ledger.claim_status(claim.claim_id)!r}）——留出段已退役，不能再读")
    cutoff, _ = _bound(data_root, symbol, timeframe, expected_cutoff=expected_cutoff)
    holdout_start = holdout_start_of(cutoff, holdout_years)
    identity = series_identity(data_root, symbol, timeframe)
    expected_identity = holdout_identity(identity, holdout_start=holdout_start,
                                         cutoff=cutoff)
    if claim.identity != expected_identity:
        raise HoldoutAccessError("领取凭证的身份与本库留出段的固定身份不符——拒绝")
    frame = _read_bounded(data_root, symbol, timeframe, read_bound=cutoff,
                          expected_cutoff=expected_cutoff)
    if frame is None:
        raise FileNotFoundError(
            f"研究库没有 {symbol}/{timeframe} 的 data.parquet")
    holdout = frame[pd.to_datetime(frame["time"]) >= holdout_start].reset_index(drop=True)
    assert_within(holdout, cutoff, "留出段")
    return holdout


# ---------------------------------------------------------------- 数据资格

def bars_per_year_table(times) -> dict[int, int]:
    """{年: bar 数}（数据覆盖画像；只数行，不看价格）。"""
    t = pd.to_datetime(pd.Series(times))
    return {int(k): int(v) for k, v in t.dt.year.value_counts().sort_index().items()}


def qualified_start(times, *, min_share: float = 0.5) -> tuple[pd.Timestamp, dict]:
    """H1 数据资格起点：早年常有"只有日线级 bar"的稀疏史，按年计数，第一个
    达到"全年 bar 数 ≥ min_share × 各年最大值"的年份的 1 月 1 日（参照取最大值
    而不是中位数：稀疏年占多数时中位数会被拉低）。返回 (起点, 画像 dict)。"""
    if not (0.0 < min_share <= 1.0):
        raise ValueError(f"min_share 须在 (0, 1]，收到 {min_share!r}")
    table = bars_per_year_table(times)
    if not table:
        raise ValueError("没有 bar，无法判定数据资格")
    peak = float(max(table.values()))
    good = [y for y in sorted(table) if table[y] >= min_share * peak]
    if not good:
        raise ValueError("没有任何一年达到数据资格门槛")
    start = pd.Timestamp(year=good[0], month=1, day=1)
    return start, {"bars_per_year": table, "max_bars_per_year": peak,
                   "qualified_year": good[0], "min_share": float(min_share),
                   "excluded_years": [y for y in sorted(table) if y < good[0]]}
