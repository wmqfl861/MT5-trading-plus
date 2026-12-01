"""B2 迭代线的数据装载：开发视图、留出段领取、锁箱永不读（只读隔离研究库）。

段（裁决三 B，按日期硬切，左闭右开；裁决五第 7 项）：

    开发段 dev      [首根 bar, 2023-10-24 00:00)      开发者只拿这一段
    留出段 holdout  [2023-10-24, 2025-10-24)          整项 B2 至多领取一次；发放前原子记为已用
    锁箱  lockbox   [2025-10-24, ∞)                    永不读

两个日期是模块常量 EXPECTED_CUTOFF（2025-10-24 00:00 UTC）与 HOLDOUT_START
（= cutoff − HOLDOUT_YEARS）。库里的声明（lockbox.json v2 的 global_cutoff 或研究导出库
meta.source_cutoff）必须与 EXPECTED_CUTOFF **完全相等**，不等即拒绝（评审 S1）。
公开函数**没有**挪动边界的参数（评审 RR1）：`holdout_years`、`expected_cutoff`、
`read_bound`、`include_holdout` 都不是参数；要改边界只能改这里的常量并改代码。

行数说明（D71）：本模块略超 300 行，多出的是防线与领取契约的文档，以及两个台账共用的
数据身份与凭证数据类；不拆是因为"边界只有一个来源"。

代码层防线（每道都有测试）：

1. 研究者唯一入口是 ``load_dev_view``：读上界 = HOLDOUT_START，parquet 按
   ``time < 读上界`` 做谓词下推，留出段与锁箱段的行不进返回帧。
2. 读后断言：max(time) < 读上界、时间严格递增无重复、没有 NaT（评审 S4）、
   页脚行数 = meta.rows。
3. 留出段只能经 ``load_holdout(ledger=..., claim=...)`` 读：
   - 凭证由台账的 ``claim_holdout`` 发放，记录在本台账里（按凭证号取回的记录必须与凭证
     逐字段相同——另一本台账里的同号凭证过不了）；凭证的台账标识必须与传入台账相同；
   - 凭证的**固定身份**（品种/周期/两段区间，不含任何文件或元数据哈希）必须等于本线的
     留出段身份，凭证的**内容绑定**（导出段内容指纹 meta.data_sha256）必须等于本库此刻的
     指纹——同一批行重新落盘、重排、改 meta 都不会让"只能用一次"归零；
   - 凭证此刻必须是 claimed；**发放数据之前**台账原子地把它记为 released（裁决五第 7 项：
     发放前原子记为已用，失败或崩溃也计用），所以一张凭证只能读一次；released 之后由
     保管方结算为 revealed 或 failed。同一身份第二次领取在任何状态下都被拒。
4. 堵不住的两处（如实）：`load_holdout` 是依赖注入的接口，一个"对任何凭证都答 claimed"
   的哑对象配自拼的凭证在 duck typing 下无从区分（评审 H-3）——真正的约束是保管方只用
   正式台账那一个库；领取表不在正式台账的哈希链与锚里（评审 RS2）。两项都列进预注册草案
   的"开轮前须由主会话处理"清单。
5. 合成库标记：彩排模式要求库根下有 ``synthetic.json``，真实模式拒绝带标记的库——
   防止拿彩排入口（影子台账、强制全槽）去跑真实行情，也防止反过来。

如实说明：谓词在 Arrow 扫描层对每一行的 time 列求值（含上界之后的行），只有 time 列参与
比较，价格列与上界之后的行都不落成 DataFrame、不进任何计算；页脚核对只读 parquet 元数据。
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
RESEARCH_ID = "B2"                                       # 留出段的固定身份属于整项 B2
SYNTHETIC_MARKER = "synthetic.json"
CLAIM_OPEN = "claimed"
CLAIM_RELEASED = "released"                              # 数据已发放（已用）；待保管方结算
CLAIM_DONE = ("revealed", "failed")                      # 结算终态；三种非 claimed 状态都算"已用"


def holdout_start_of(cutoff, years: int) -> pd.Timestamp:
    """cutoff 往前 years 年（纯函数；装载只用下面的常量，不接受调用方给年份）。"""
    if isinstance(years, bool) or not isinstance(years, int) or years < 1:
        raise ValueError(f"years 须为正整数，收到 {years!r}")
    return pd.Timestamp(cutoff) - pd.DateOffset(years=years)


HOLDOUT_START = holdout_start_of(EXPECTED_CUTOFF, HOLDOUT_YEARS)   # 2023-10-24 00:00


class HoldoutAccessError(RuntimeError):
    """没有领取凭证、凭证不符或已结算，却要读留出段。"""


class HoldoutAlreadyClaimedError(HoldoutAccessError):
    """这段留出段已被领取过（整项研究只能用一次；失败也计用）。"""


@dataclass(frozen=True)
class HoldoutClaim:
    """台账发出的留出段领取凭证（只由台账的 claim_holdout 产生；字段须与台账里的记录逐项相同）。"""

    claim_id: str
    identity: str              # 固定身份：品种/周期/两段区间
    content_sha256: str        # 内容绑定：领取时的导出段内容指纹
    ledger: str                # 台账种类（shadow-jsonl / official-sqlite）
    ledger_uid: str            # 发证台账的标识（影子的 header uuid；正式库固定串）
    status: str                # 发放时的快照；读的时候以台账当前状态为准
    purpose: str
    custodian: str
    frozen_ref: str
    claimed_at: str


@dataclass(frozen=True)
class DevView:
    """开发视图：bar 全部早于 HOLDOUT_START；带数据身份供台账登记。"""

    bars: pd.DataFrame
    cutoff: pd.Timestamp
    holdout_start: pd.Timestamp
    declared_by: tuple[str, ...]
    identity: dict
    synthetic: bool

    def describe(self) -> dict:
        t = pd.to_datetime(self.bars["time"])
        return {"rows": int(len(self.bars)), "first": t.iloc[0].isoformat(),
                "last": t.iloc[-1].isoformat(),
                "cutoff": self.cutoff.isoformat(),
                "holdout_start": self.holdout_start.isoformat(),
                "declared_by": list(self.declared_by), "identity": dict(self.identity),
                "synthetic": bool(self.synthetic),
                "holdout_read": False, "lockbox_read": False}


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


def series_identity(data_root, symbol: str, timeframe: str) -> dict:
    """序列的数据身份（只用元数据）：meta.json 的字节哈希、导出段内容指纹、声明行数。
    正式台账 runs.data_sha256 与这里不是同一个量（那是开发段 bar 的内容哈希，由调用方另算）。"""
    mp = _meta_path(data_root, symbol, timeframe)
    if not os.path.exists(mp):
        raise FileNotFoundError(f"研究库没有 {symbol}/{timeframe} 的 meta.json")
    with open(mp, encoding="utf-8") as f:
        meta = json.load(f)
    return {"symbol": symbol, "timeframe": timeframe.upper(),
            "meta_sha256": hashlib.sha256(open(mp, "rb").read()).hexdigest(),
            "export_sha256": meta.get("data_sha256"),
            "meta_rows": meta.get("rows")}


def holdout_identity(symbol: str, timeframe: str) -> str:
    """留出段的**固定身份**（裁决五第 7 项）：整项 B2 的品种、周期与两段 UTC 区间。
    不含文件或元数据哈希——同一批行重新落盘、改 meta 都不改变它。"""
    payload = {"research": RESEARCH_ID, "symbol": symbol, "timeframe": timeframe.upper(),
               "holdout_start": HOLDOUT_START.isoformat(),
               "cutoff": EXPECTED_CUTOFF.isoformat()}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def is_synthetic(data_root) -> bool:
    """库根下是否有合成库标记（彩排模式必须有、真实模式必须没有）。"""
    return os.path.exists(os.path.join(str(data_root), SYNTHETIC_MARKER))


def claim_binding(data_root, symbol: str, timeframe: str) -> dict:
    """领取留出段时要绑定的两样东西，由库**自己算**（评审 TS5：调用方手抄内容指纹写错会把这段
    留出段永久烧掉）：固定身份 holdout_identity 与内容绑定 series_identity()["export_sha256"]。
    库没有内容指纹 → 拒绝（不能签一张读不了的凭证）。"""
    content = series_identity(data_root, symbol, timeframe)["export_sha256"]
    if not content:
        raise HoldoutAccessError(f"{symbol}/{timeframe} 的研究库没有导出内容指纹——不能签领取凭证")
    return {"identity": holdout_identity(symbol, timeframe), "content_sha256": str(content)}


def _bound(data_root, symbol: str, timeframe: str) -> tuple[pd.Timestamp, tuple[str, ...]]:
    """(声明上界, 来源标签)。声明必须等于钉住的常量；无声明 → 拒绝。"""
    bound = effective_research_bound(data_root, symbol, timeframe)
    if bound.declared is None:
        raise LockboxError(
            f"{symbol}/{timeframe} 没有任何已声明的研究上界（lockbox.json / "
            "meta.source_cutoff / ext manifest 均缺）——拒绝读取")
    declared = pd.Timestamp(bound.declared)
    if declared != EXPECTED_CUTOFF:
        raise LockboxError(
            f"{symbol}/{timeframe} 声明的研究上界 {declared.isoformat()} 与钉住的"
            f"研究上界 {EXPECTED_CUTOFF.isoformat()} 不符——拒绝（上界只能由裁决改动并改代码）")
    return declared, tuple(bound.sources)


def _read_bounded(data_root, symbol: str, timeframe: str, *, read_bound) -> pd.DataFrame | None:
    """读 [首根, read_bound) 的 bar（私有：显式上界不是公开参数）。

    谓词下推 = ``time < read_bound 或 time 为空/NaT``：NaT 行不被静默丢弃，
    而是随行返回、由 assert_within 拒绝（评审 S4）。read_bound 只在本模块内部取
    HOLDOUT_START（开发视图）或 EXPECTED_CUTOFF（留出段）。
    """
    declared, _ = _bound(data_root, symbol, timeframe)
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

def load_dev_view(data_root, symbol: str, timeframe: str, *, start=None,
                  expect_synthetic: bool | None = None) -> DevView:
    """开发视图 [max(start, 首根), HOLDOUT_START)。研究者只有这一个入口；
    它永远不会返回留出段或锁箱段的行（边界是常量，没有参数）。

    expect_synthetic：True = 彩排模式，库必须是带标记的合成库；False = 真实模式，库必须
    没有标记；None = 不检查（测试与只读核对）。"""
    synthetic = is_synthetic(data_root)
    if expect_synthetic is True and not synthetic:
        raise ValueError(f"{data_root} 不是带 {SYNTHETIC_MARKER} 标记的合成库——彩排模式拒绝读取")
    if expect_synthetic is False and synthetic:
        raise ValueError("真实模式拒绝读取带合成标记的库")
    cutoff, sources = _bound(data_root, symbol, timeframe)
    identity = series_identity(data_root, symbol, timeframe)
    frame = _read_bounded(data_root, symbol, timeframe, read_bound=HOLDOUT_START)
    if frame is None:
        raise FileNotFoundError(
            f"研究库没有 {symbol}/{timeframe} 的 data.parquet")
    if start is not None:
        frame = frame[pd.to_datetime(frame["time"]) >= pd.Timestamp(start)]
    frame = frame.reset_index(drop=True)
    assert_within(frame, HOLDOUT_START, "开发视图")
    return DevView(bars=frame, cutoff=cutoff, holdout_start=HOLDOUT_START,
                   declared_by=sources, identity=identity, synthetic=synthetic)


def _claim_matches(claim: HoldoutClaim, record: dict) -> bool:
    return all(record.get(k) == getattr(claim, k) for k in (
        "claim_id", "identity", "content_sha256", "ledger", "ledger_uid", "purpose",
        "custodian", "frozen_ref", "claimed_at"))


def load_holdout(data_root, symbol: str, timeframe: str, *, ledger, claim: HoldoutClaim
                 ) -> pd.DataFrame:
    """留出段 [HOLDOUT_START, EXPECTED_CUTOFF)：**只有持领取凭证的独立保管方**能读。

    顺序（任一不符即拒绝、不读数据）：凭证是 HoldoutClaim → 台账能按凭证号取回记录，且记录
    与凭证逐字段相同（另一本台账的同号凭证过不了）→ 记录状态是 claimed → 固定身份与内容
    绑定都与本库相符 → 台账**原子地**把凭证记为 released（数据发放前记为已用）→ 才读。
    released 之后由保管方结算为 revealed / failed；同一身份不能再领。锁箱段的行永不返回。
    """
    if not isinstance(claim, HoldoutClaim):
        raise HoldoutAccessError(
            "读留出段必须持台账发出的领取凭证（HoldoutClaim）——没有凭证即拒绝")
    if ledger is None or not hasattr(ledger, "claim_record") or not hasattr(ledger, "release_holdout"):
        raise HoldoutAccessError("读留出段必须带上发出凭证的台账——没有台账即拒绝")
    record = ledger.claim_record(claim.claim_id)
    if record is None or not _claim_matches(claim, record):
        raise HoldoutAccessError(
            f"凭证 {claim.claim_id} 不是这本台账发放的，或与台账记录不符——拒绝")
    if record["status"] != CLAIM_OPEN:
        raise HoldoutAccessError(
            f"凭证 {claim.claim_id} 在台账里是 {record['status']}——数据已发放或已结算，不能再读")
    if claim.identity != holdout_identity(symbol, timeframe):
        raise HoldoutAccessError("凭证的固定身份不是本线这段留出段——拒绝")
    content = series_identity(data_root, symbol, timeframe)["export_sha256"]
    if not content or content != claim.content_sha256:
        raise HoldoutAccessError(
            "本库此刻的导出内容指纹与凭证的内容绑定不符（或库没有内容指纹）——拒绝")
    ledger.release_holdout(claim.claim_id)                  # 原子：claimed → released
    frame = _read_bounded(data_root, symbol, timeframe, read_bound=EXPECTED_CUTOFF)
    if frame is None:
        raise FileNotFoundError(
            f"研究库没有 {symbol}/{timeframe} 的 data.parquet")
    holdout = frame[pd.to_datetime(frame["time"]) >= HOLDOUT_START].reset_index(drop=True)
    assert_within(holdout, EXPECTED_CUTOFF, "留出段")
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
