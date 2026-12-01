"""B2 物理开发视图（T241；裁决 A1 预审 B 节第 2 步、评审员点 3、C 节 T241 行）。

本模块只做**物理视图与指纹**，不算任何收益、不运行任何策略：

- ``read_source_bars``：从隔离研究库读 ``[VIEW_START, VIEW_END)`` 的 bar——pyarrow
  谓词下推只对 time 列求值（含界外行），价格列与界外的行都不落成 DataFrame
  （与 data._read_bounded 同一防线）；读后断言严格升序、无重复、无 NaT、
  全部 ``< VIEW_END`` 且 ``>= VIEW_START``。
- ``build_view``：把上述行写到新目录 ``bars/<SYMBOL>/<TF>/{data.parquet, meta.json}``
  加 ``view.json``。view meta 记录首末水位、行数、来源身份（源 meta 的内容指纹、
  发布代数、导出/更新时刻、meta 字节哈希）与两个截止常量；
  **login / server / 源绝对路径绝不复制**。源库是合成库（带标记）时视图同样带标记。
- 规范化：``canonical_json``（sort_keys + 紧致分隔符 + 拒 NaN）与 ``sha256_json``
  是全部工件哈希的唯一算法；``gaps_list_sha256`` 对 (首根缺失, 恢复首根) 对列表
  取哈希——试次身份（round1.trial_identity）与冻结核对（devview_freeze）共用，
  键序、空白、时区写法不影响结果，内容变一位即变。

网格、核差、逐折覆盖、冻结分别在 devview_calendar / devview_diff /
devview_folds / devview_freeze。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

import pandas as pd

from mt5quant.research.iterate.data import EXPECTED_CUTOFF, HOLDOUT_START, assert_within

VIEW_START = pd.Timestamp("2017-01-01T00:00:00")   # 资格起点（裁决：保留 2017 起点）
VIEW_END = HOLDOUT_START                            # 2023-10-24 00:00：视图上界 = 留出段首根
SCHEMA_VERSION = 1
SOURCE_FORBIDDEN_KEYS = ("login", "server", "source_root", "account", "company")
_GENERATOR = "b2_dev_view"


# ---------------------------------------------------------------- 规范化与哈希

def canonical_json(payload) -> str:
    """全部工件哈希的唯一规范化：键排序、紧致分隔符、拒绝 NaN/Infinity。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_json(payload) -> str:
    """工件内容指纹：sha256(canonical_json(payload))——与文件的缩进/键序无关。"""
    return sha256_hex(canonical_json(payload).encode("utf-8"))


def norm_ts(ts) -> pd.Timestamp:
    """时间规范化为 naive-UTC：带时区折算成 UTC 后去掉时区，naive 视为 UTC。"""
    t = pd.Timestamp(ts)
    if t.tzinfo is not None:
        t = t.tz_convert("UTC").tz_localize(None)
    return t


def gaps_list_sha256(gaps) -> str:
    """规范化缺口清单的 SHA-256：[(首根缺失, 恢复首根), …] → 排序、时间统一 naive-UTC
    ISO 字面量、canonical JSON。试次身份与冻结绑定共用同一个值：同一批 bar 换缺口
    清单 → 身份与冻结都要变。空清单 → sha256("[]")，同样是确定值。"""
    pairs = sorted(([norm_ts(a).isoformat(), norm_ts(b).isoformat()] for a, b in gaps))
    return sha256_hex(canonical_json(pairs).encode("utf-8"))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- 路径

def series_subdir(root, symbol: str, timeframe: str) -> str:
    return os.path.join(str(root), "bars", symbol, timeframe.upper())


def bars_path(root, symbol: str, timeframe: str) -> str:
    return os.path.join(series_subdir(root, symbol, timeframe), "data.parquet")


def meta_path(root, symbol: str, timeframe: str) -> str:
    return os.path.join(series_subdir(root, symbol, timeframe), "meta.json")


def artifact_path(view_dir, *parts: str) -> str:
    return os.path.join(str(view_dir), *parts)


def read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, payload) -> None:
    """工件落盘：UTF-8、ensure_ascii=False、缩进 1；哈希另算（canonical_json）。"""
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- 读源库（只取视图窗）

def read_source_bars(source_root, symbol: str, timeframe: str) -> tuple[pd.DataFrame, dict]:
    """读源库的 ``[VIEW_START, VIEW_END)`` 行（谓词下推，只筛 time 列）。

    - 页脚行数 vs meta.rows：撕裂快照拒绝（与 data._read_bounded 同一检查）；
    - NaT 行随行返回、由 assert_within 拒绝（评审 S4 同一方向）；
    - 读后断言 max(time) < VIEW_END（绝不返回留出段/锁箱段的行）、min >= VIEW_START。
    """
    path = bars_path(source_root, symbol, timeframe)
    if not os.path.exists(path):
        raise FileNotFoundError(f"源库没有 {symbol}/{timeframe} 的 data.parquet")
    meta = read_json(meta_path(source_root, symbol, timeframe))
    import pyarrow.compute as pc
    import pyarrow.parquet as pq   # 延迟导入：与 data._read_bounded 同一模式

    num_rows = pq.ParquetFile(path).metadata.num_rows
    if "rows" in meta and int(meta["rows"]) != int(num_rows):
        raise ValueError(f"源库 {symbol}/{timeframe}：parquet 页脚 {num_rows} 行 ≠ meta.rows "
                         f"{meta['rows']}——撕裂快照或半截文件，拒绝构建视图")
    t = pc.field("time")
    predicate = ((t >= VIEW_START.to_pydatetime()) & (t < VIEW_END.to_pydatetime())) | t.is_null()
    frame = pq.read_table(path, filters=predicate).to_pandas()
    if len(frame) == 0:
        raise ValueError(f"源库 {symbol}/{timeframe} 在视图窗 "
                         f"[{VIEW_START.isoformat()}, {VIEW_END.isoformat()}) 内没有 bar")
    assert_within(frame, VIEW_END, f"源库 {symbol}/{timeframe} 视图窗读取结果")
    first = pd.to_datetime(frame["time"]).min()
    if first < VIEW_START:
        raise ValueError(f"视图窗读取结果含 {first.isoformat()}（早于 {VIEW_START.isoformat()}）——拒绝")
    return frame.reset_index(drop=True), meta


def _source_identity(meta: dict) -> dict:
    """来源身份（只挑允许键；login/server/绝对路径绝不复制）。
    源 meta 的内容指纹键以库里实际存在的为准（content_sha256 优先，
    研究导出库用 data_sha256），键名一并记录；generation 缺失显式记 null
    （裁决 A-1：不用 U15 的批次号回填历史 bar 导出的发布代数）。"""
    ident = {}
    for key in ("content_sha256", "data_sha256"):
        if meta.get(key):
            ident["content_sha256"] = str(meta[key])
            ident["content_sha256_source_key"] = key
            break
    ident["generation"] = meta.get("generation")
    for key in ("updated_at_utc", "exported_at_utc"):
        if meta.get(key) is not None:
            ident[key] = meta[key]
    return ident


def build_view(source_root, out_dir, symbol: str = "XAUUSD", timeframe: str = "H1",
               *, generated_at: str | None = None) -> dict:
    """构建物理开发视图（build 子命令的库入口）。out_dir 必须是全新目录（不覆盖既有视图）。

    返回 view.json 的内容；视图 meta 写在 bars/<symbol>/<tf>/meta.json（首末水位、行数、
    来源身份、两个截止常量；known_gaps 先置空，由 diff 子命令回填）。"""
    out_dir = str(out_dir)
    if os.path.exists(os.path.join(out_dir, "bars")):
        raise ValueError(f"{out_dir} 下已有 bars/——拒绝覆盖既有视图（每次构建用新目录）")
    bars, meta = read_source_bars(source_root, symbol, timeframe)
    times = pd.to_datetime(bars["time"])
    d = series_subdir(out_dir, symbol, timeframe)
    os.makedirs(d, exist_ok=True)
    parquet = bars_path(out_dir, symbol, timeframe)
    bars.to_parquet(parquet, index=False)
    content_sha = sha256_hex(open(parquet, "rb").read())
    ident = _source_identity(meta)
    leaked = set(ident) & set(SOURCE_FORBIDDEN_KEYS)      # 防线自证：凭据键绝不进视图元数据
    if leaked:
        raise ValueError(f"来源身份混入凭据键 {sorted(leaked)}——拒绝写出")
    view_meta = {
        "symbol": symbol, "timeframe": timeframe.upper(), "rows": int(len(bars)),
        "first_time": times.iloc[0].isoformat(),
        "last_closed_time": times.iloc[-1].isoformat(),
        "source_cutoff": EXPECTED_CUTOFF.isoformat(),      # 声明上界（load_dev_view 的 _bound 核对）
        "content_sha256": content_sha,                     # 视图 parquet 字节指纹（X-04 同义）
        "physical_window": {"start": VIEW_START.isoformat(), "end": VIEW_END.isoformat()},
        "physical_first_bar": times.iloc[0].isoformat(),
        "expected_cutoff": EXPECTED_CUTOFF.isoformat(),
        "source_identity": ident,
        "source_meta_sha256": sha256_hex(open(meta_path(source_root, symbol, timeframe), "rb").read()),
        "known_gaps": [],                                  # 由 diff 子命令按 read_known_gaps 格式回填
        "generator": _GENERATOR,
        "generated_at_utc": generated_at or utc_now_iso(),
    }
    write_json(meta_path(out_dir, symbol, timeframe), view_meta)
    from mt5quant.research.iterate.data import SYNTHETIC_MARKER
    if os.path.exists(os.path.join(str(source_root), SYNTHETIC_MARKER)):
        # 合成源 → 视图同样带标记（彩排模式可用；真实源不会带，视图也不带）
        write_json(artifact_path(out_dir, SYNTHETIC_MARKER),
                   {"synthetic": True, "generator": _GENERATOR,
                    "mirrored_from_source": True, "real_bars": False})
    summary = {"tool": f"{_GENERATOR} build", "schema": SCHEMA_VERSION,
               "symbol": symbol, "timeframe": timeframe.upper(),
               "rows": int(len(bars)), "first_time": view_meta["first_time"],
               "last_time": view_meta["last_closed_time"],
               "content_sha256": content_sha,
               "physical_window": dict(view_meta["physical_window"]),
               "physical_first_bar": view_meta["physical_first_bar"],
               "source_identity": dict(view_meta["source_identity"]),
               "source_meta_sha256": view_meta["source_meta_sha256"],
               "synthetic_marker_mirrored": os.path.exists(
                   artifact_path(out_dir, SYNTHETIC_MARKER)),
               "generated_at_utc": view_meta["generated_at_utc"]}
    write_json(artifact_path(out_dir, "view.json"), summary)
    return summary
