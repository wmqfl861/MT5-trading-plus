"""B2 iter1 独立评审——探针 A：数据层三段硬切的证伪尝试（锁箱 / 留出段能不能进得来）。

用法（在被评审的工作树根目录）：
    python -B probe_data.py <评审临时目录> [<研究库 data_research>]

合成库：2023-01-01 → 2026-01-01 逐小时（不含任何真实行情），cutoff = 2025-10-24，
留出段起点 2023-10-24；锁箱段的行真实存在于 parquet 里。全部证伪尝试都在合成库上做。
给了研究库路径时只做元数据核对与**缺省装载**（开发段；与第一轮脚本同一条路径），
绝不以任何显式上界去读真实库的留出段或锁箱段。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
tmp_base = sys.argv[1]
real_root = sys.argv[2] if len(sys.argv) > 2 else ""
work = tempfile.mkdtemp(prefix="probeA_", dir=tmp_base)
fail = 0

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

import mt5quant.research.iterate.data as data  # noqa: E402
from mt5data.lockbox import LockboxError  # noqa: E402
from mt5data.store import StoreConsistencyError  # noqa: E402
from mt5quant.research.iterate.ledger import TrialLedger  # noqa: E402

CUTOFF = pd.Timestamp("2025-10-24T00:00:00")
HSTART = pd.Timestamp("2023-10-24T00:00:00")
SYMBOL, TF = "XAUUSD", "H1"


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


def caught(fn):
    """返回 ('ok', 值) 或 (异常类名, 消息)。"""
    try:
        return "ok", fn()
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)[:160]


rng = np.random.default_rng(1)
times = pd.date_range("2023-01-01", "2026-01-01", freq="h", inclusive="left")
close = 1900.0 * np.exp(np.cumsum(rng.normal(0.0, 0.001, len(times))))
open_ = np.concatenate(([close[0]], close[:-1]))
BARS = pd.DataFrame({"time": times, "open": open_, "high": np.maximum(open_, close) * 1.001,
                     "low": np.minimum(open_, close) * 0.999, "close": close})
N_DEV = int((times < HSTART).sum())
N_HOLD = int(((times >= HSTART) & (times < CUTOFF)).sum())
N_LOCK = int((times >= CUTOFF).sum())
print("B2 iter1 review — probe A (data-layer), synthetic store rows",
      len(BARS), f"dev {N_DEV} / holdout {N_HOLD} / lockbox {N_LOCK}")


def make_store(name, *, bars=None, cutoff=CUTOFF, source_cutoff=True, lockbox=None,
               rows_override=None, time_cast=None, row_group_size=1000):
    root = os.path.join(work, name)
    d = os.path.join(root, "bars", SYMBOL, TF)
    os.makedirs(d)
    b = (BARS if bars is None else bars).copy()
    if time_cast is not None:
        b["time"] = time_cast(b["time"])
    b.to_parquet(os.path.join(d, "data.parquet"), index=False, row_group_size=row_group_size)
    meta = {"symbol": SYMBOL, "timeframe": TF, "rows": len(b) if rows_override is None else rows_override,
            "first_time": str(b["time"].iloc[0]), "last_closed_time": str(b["time"].iloc[-1])}
    if source_cutoff:
        meta["source_cutoff"] = cutoff.isoformat()
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f)
    if lockbox is not None:
        with open(os.path.join(root, "lockbox.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 2, "global_cutoff": lockbox.isoformat(),
                       "created_utc": "2026-01-01T00:00:00", "note": "probe"}, f)
    return root


print("\n=== A1 缺省装载：只返回开发段，谓词下推发生在 Arrow 层 ===")
root = make_store("s1")
cap = {}
_orig_read = pq.read_table


def spy_read(*a, **k):
    t = _orig_read(*a, **k)
    cap.setdefault("tables", []).append((k.get("filters"), t.num_rows,
                                         pd.to_datetime(t.to_pandas()["time"]).max()))
    return t


pq.read_table = spy_read
segs = data.load_segments(root, SYMBOL, TF)
pq.read_table = _orig_read
check(len(segs.dev) == N_DEV and segs.holdout is None, "缺省 load_segments：行数 = 开发段、holdout=None")
check(pd.to_datetime(segs.dev["time"]).max() == HSTART - pd.Timedelta(hours=1),
      "开发段最后一根 = 留出起点前一根（恰在起点的 bar 被排除）",
      str(pd.to_datetime(segs.dev["time"]).max()))
f, nrows, tmax = cap["tables"][0]
check(nrows == N_DEV and tmax < HSTART, "pyarrow.read_table 返回的表（落成 DataFrame 之前）只有开发段的行",
      f"filters={f}, rows={nrows}, max(time)={tmax}")
check(segs.cutoff == CUTOFF and segs.holdout_start == HSTART and segs.declared_by == ("bars:source_cutoff",),
      "cutoff / holdout_start / 声明来源", str(segs.declared_by))

print("\n=== A2 绕过尝试一：直接调 load_frame(read_bound=cutoff)，不带台账 ===")
kind, val = caught(lambda: data.load_frame(root, SYMBOL, TF, read_bound=CUTOFF))
if kind == "ok":
    mx = pd.to_datetime(val["time"]).max()
    finding("发现 A-1", f"load_frame(read_bound=cutoff) 不要求 ledger/purpose：返回 {len(val)} 行，"
                        f"最后一根 {mx}——留出段（{N_HOLD} 行）被读出且没有任何留痕")
    check(len(val) == N_DEV + N_HOLD and mx < CUTOFF, "即使这样，锁箱段（≥ cutoff）的行仍一行不返回")
else:
    check(True, "load_frame 直读留出段被拒", kind)
kind, val = caught(lambda: data.load_frame(root, SYMBOL, TF, read_bound=CUTOFF + pd.Timedelta(hours=1)))
check(kind == "LockboxError", "read_bound 越过声明上界 1 小时 → LockboxError", f"{kind}: {val}")
kind, val = caught(lambda: data.load_frame(root, SYMBOL, TF, read_bound=pd.Timestamp("2022-12-01")))
check(kind == "ValueError", "read_bound 早于首根 bar → 读上界内没有 bar → 拒绝", f"{kind}: {val}")

print("\n=== A3 绕过尝试二：改 meta.source_cutoff（唯一声明边界），库内无 lockbox.json ===")
root_t = make_store("s3", cutoff=pd.Timestamp("2026-01-01T00:00:00"))   # 声明边界晚于真实 cutoff
kind, val = caught(lambda: data.load_segments(root_t, SYMBOL, TF))
if kind == "ok":
    mx = pd.to_datetime(val.dev["time"]).max()
    n_true_hold = int((pd.to_datetime(val.dev["time"]) >= HSTART).sum())
    finding("发现 A-2", f"meta.source_cutoff 被改成 2026-01-01 后：缺省装载不报错，holdout_start 随之变成 "
                        f"{val.holdout_start}，开发段最后一根 {mx}，其中落在真实留出段 [2023-10-24, 2025-10-24) 的行 "
                        f"= {n_true_hold}")
    check(True, "（代码只认声明边界；单一声明被改写时无法自证）")
led = TrialLedger(os.path.join(work, "t3.jsonl"))
kind, val = caught(lambda: data.load_segments(root_t, SYMBOL, TF, include_holdout=True, ledger=led,
                                              purpose="probe", reader="review"))
if kind == "ok":
    n_true_lock = int((pd.to_datetime(val.holdout["time"]) >= CUTOFF).sum())
    finding("发现 A-2", f"同一篡改库 + 合法开关（带台账）：返回的留出段 {len(val.holdout)} 行里有 {n_true_lock} 行 "
                        f"在真实锁箱段（≥ 2025-10-24）")
root_t2 = make_store("s3b", cutoff=pd.Timestamp("2026-01-01T00:00:00"), lockbox=CUTOFF)
kind, val = caught(lambda: data.load_segments(root_t2, SYMBOL, TF))
check(kind == "LockboxError", "两份声明并存且不一致（meta 2026-01-01 vs lockbox.json 2025-10-24）→ 拒绝",
      f"{kind}: {val}")
root_ok = make_store("s3c", source_cutoff=False, lockbox=CUTOFF)
kind, val = caught(lambda: data.load_segments(root_ok, SYMBOL, TF))
check(kind == "ok" and len(val.dev) == N_DEV, "只有 lockbox.json 声明：同样只回开发段", f"{kind}")
root_none = make_store("s3d", source_cutoff=False)
kind, val = caught(lambda: data.load_segments(root_none, SYMBOL, TF))
check(kind == "LockboxError", "没有任何声明边界 → 拒绝（X-03）", f"{kind}: {val[:90]}")

print("\n=== A4 绕过尝试三：time 列的类型 / 时区 / 单位 ===")
casts = {
    "tz-aware UTC, ns": lambda s: s.dt.tz_localize("UTC"),
    "tz-aware Asia/Tokyo, ns": lambda s: s.dt.tz_localize("Asia/Tokyo"),
    "tz-aware UTC, us": lambda s: s.dt.tz_localize("UTC").astype("datetime64[us, UTC]"),
    "naive us": lambda s: s.astype("datetime64[us]"),
    "naive ms": lambda s: s.astype("datetime64[ms]"),
    "int64 epoch ns": lambda s: s.astype("int64"),
    "string": lambda s: s.astype(str),
}
for idx, (name, fn) in enumerate(casts.items()):
    r = make_store(f"s4_{idx}", time_cast=fn)
    k1, v1 = caught(lambda: data.load_segments(r, SYMBOL, TF))
    if k1 == "ok":
        ok = len(v1.dev) == N_DEV and pd.to_datetime(v1.dev["time"]).max() < HSTART
        check(ok, f"{name}: 缺省装载按 UTC 语义只回开发段", f"rows {len(v1.dev)}")
    else:
        finding("已拒", f"{name}: 缺省装载抛 {k1}: {v1[:110]}")
    shutil.rmtree(r)

print("\n=== A5 数据形态：重复时间 / 乱序 / NaT / 页脚行数 ===")
bad = BARS.copy()
bad.loc[5, "time"] = bad.loc[4, "time"]
k, v = caught(lambda: data.load_segments(make_store("s5a", bars=bad), SYMBOL, TF))
check(k == "ValueError" and ("重复" in v or "升序" in v), "重复时间 → 拒绝", f"{k}: {v[:80]}")
bad = BARS.copy()
bad.loc[10, "time"] = pd.Timestamp("2022-12-31T23:00:00")      # 一根早于前一根：乱序但不在边界附近
k, v = caught(lambda: data.load_segments(make_store("s5b", bars=bad), SYMBOL, TF))
check(k == "ValueError", "乱序时间 → 拒绝（不静默排序）", f"{k}: {v[:80]}")
bad = BARS.copy()
bad.loc[N_DEV + 5, "time"] = pd.NaT                          # 留出段里一根 NaT
k, v = caught(lambda: data.load_segments(make_store("s5c", bars=bad), SYMBOL, TF))
if k == "ok":
    finding("观察 A-3", f"time = NaT 的行被谓词静默丢弃（缺省装载返回 {len(v.dev)} 行 = 开发段行数，不报错；"
                       f"页脚行数 {N_DEV + N_HOLD + N_LOCK} 与 meta.rows 一致所以撕裂检查也不响）")
else:
    check(True, "NaT 行 → 拒绝", f"{k}: {v[:80]}")
k, v = caught(lambda: data.load_segments(make_store("s5d", rows_override=N_DEV + N_HOLD + N_LOCK + 1),
                                         SYMBOL, TF))
check(k == "StoreConsistencyError", "页脚行数 ≠ meta.rows → 拒绝", f"{k}")
k, v = caught(lambda: data.load_segments(make_store("s5e", row_group_size=100), SYMBOL, TF))
check(k == "ok" and len(v.dev) == N_DEV, "多行组文件（每 100 行一组）：仍只回开发段", f"{k}")
k, v = caught(lambda: data.load_segments(root, SYMBOL, TF, holdout_years=200))
check(k == "ValueError", "holdout_years 过大 → 开发段为空 → 拒绝", f"{k}: {v[:60]}")
for bad_years in (0, -1, True, 1.5, "2"):
    k, v = caught(lambda: data.load_segments(root, SYMBOL, TF, holdout_years=bad_years))
    check(k == "ValueError", f"holdout_years={bad_years!r} → 拒绝", f"{k}")

print("\n=== A6 留出段开关：留痕顺序与 ledger 的强度 ===")
events = []
_orig_load = data.load_frame


def spy_load(data_root, symbol, timeframe, *, read_bound):
    events.append(("load_frame", read_bound,
                   os.path.exists(os.path.join(work, "t6.jsonl")),
                   open(os.path.join(work, "t6.jsonl"), encoding="utf-8").read().count("\n")
                   if os.path.exists(os.path.join(work, "t6.jsonl")) else 0))
    return _orig_load(data_root, symbol, timeframe, read_bound=read_bound)


data.load_frame = spy_load
led = TrialLedger(os.path.join(work, "t6.jsonl"))
segs = data.load_segments(root, SYMBOL, TF, include_holdout=True, ledger=led, purpose="probe",
                          reader="review")
data.load_frame = _orig_load
check(events and events[0][1] == CUTOFF and events[0][2] and events[0][3] == 1,
      "holdout_access 记录在 load_frame 被调用之前已落盘", str(events))
check(len(segs.dev) == N_DEV and len(segs.holdout) == N_HOLD
      and pd.to_datetime(segs.holdout["time"]).max() < CUTOFF,
      "开关打开：开发段 + 留出段 = cutoff 之前的全部行；锁箱段不返回")


class _Duck:                                   # 任何带 append 方法的对象都能过闸
    def __init__(self):
        self.rows = []

    def append(self, rec):
        self.rows.append(rec)
        return rec


k, v = caught(lambda: data.load_segments(root, SYMBOL, TF, include_holdout=True, ledger=_Duck(),
                                         purpose="p", reader="r"))
if k == "ok":
    finding("发现 A-4", "include_holdout 只检查 ledger 有没有 append 方法：一个内存里的哑对象就能过闸，"
                       "留出段照样返回；'带台账'是纪律约束，不是代码约束")
for missing in (dict(), dict(ledger=_Duck()), dict(ledger=_Duck(), purpose="p"),
                dict(ledger=_Duck(), reader="r"), dict(purpose="p", reader="r")):
    k, v = caught(lambda: data.load_segments(root, SYMBOL, TF, include_holdout=True, **missing))
    check(k == "HoldoutAccessError", f"开关缺 {[a for a in ('ledger', 'purpose', 'reader') if a not in missing]} → 拒绝",
          f"{k}")
k, v = caught(lambda: data.load_segments(root, SYMBOL, TF, include_holdout=True, ledger=led))
check(k == "HoldoutAccessError", "给了真 ledger 但缺 purpose/reader → 拒绝，且不留半条记录", f"{k}")
check(led.count("holdout_access") == 1, "失败的尝试没有在台账里留下记录", str(led.count("holdout_access")))
k, v = caught(lambda: data.load_segments(root, SYMBOL, "h1"))
check(k == "FileNotFoundError" or k == "ok", "小写周期名（内部转大写）", f"{k}")

print("\n=== A7 qualified_start 之后 ===")
qs, info = data.qualified_start(pd.to_datetime(segs.dev["time"]))
bars = segs.dev[pd.to_datetime(segs.dev["time"]) >= qs]
check(len(bars) <= len(segs.dev) and pd.to_datetime(bars["time"]).max() < HSTART,
      "资格起点筛选只能减少行；max(time) 仍早于留出起点", f"start {qs}")
finding("读码", "run_round 里 load_segments 之后不再有任何行情读取（只有 sessions.toml、costs/spread_model.json、"
                "点差模型是 tick 统计不是 bar）；qualified_start 只看行数，不看价格")

if real_root:
    print("\n=== R 真实研究库：只做元数据核对与缺省装载（开发段） ===")
    b = data.resolve_bound(real_root, SYMBOL, TF)
    print("   resolve_bound:", b[0], b[1])
    pf = pq.ParquetFile(os.path.join(real_root, "bars", SYMBOL, TF, "data.parquet"))
    sch = pf.schema_arrow
    meta = json.load(open(os.path.join(real_root, "bars", SYMBOL, TF, "meta.json"), encoding="utf-8"))
    print("   meta.json 的键:", sorted(meta.keys()), "（值不打印）")
    print("   time 列类型:", sch.field("time").type, "| 列:", sch.names)
    print("   页脚行数:", pf.metadata.num_rows, "| 行组数:", pf.metadata.num_row_groups, "| meta.rows:", meta.get("rows"))
    check(pf.metadata.num_rows == meta.get("rows"), "页脚行数 = meta.rows")
    print("   meta.source_cutoff:", meta.get("source_cutoff"), "| last_closed_time:", meta.get("last_closed_time"),
          "| first_time:", meta.get("first_time"))
    seen = {}
    bars_dir = os.path.join(real_root, "bars")
    for sym in sorted(os.listdir(bars_dir)):
        for tf in sorted(os.listdir(os.path.join(bars_dir, sym))):
            p = os.path.join(bars_dir, sym, tf, "meta.json")
            if os.path.exists(p):
                m = json.load(open(p, encoding="utf-8"))
                seen.setdefault(m.get("source_cutoff", "<缺>"), []).append(f"{sym}/{tf}")
    print("   全库各序列 meta.source_cutoff 的取值:", {k: len(v) for k, v in seen.items()})
    for k, v in seen.items():
        if k != meta.get("source_cutoff"):
            print(f"   声明不是 {meta.get('source_cutoff')} 的序列（{k!r}）:", v)
    later = [k for k in seen if k != "<缺>" and pd.Timestamp(k) > pd.Timestamp(meta["source_cutoff"])]
    check(not later, "没有任何序列声明更晚的 source_cutoff（缺声明的序列在 effective_research_bound 处被拒，读不出来）",
          f"later={later}")
    if "<缺>" in seen:
        k2, v2 = caught(lambda: data.resolve_bound(real_root, *seen["<缺>"][0].split("/")))
        check(k2 == "LockboxError", f"缺 source_cutoff 的序列 {seen['<缺>'][0]} → resolve_bound 拒绝", f"{k2}: {str(v2)[:70]}")
    lb = os.path.join(real_root, "lockbox.json")
    print("   lockbox.json 存在:", os.path.exists(lb))
    ext_root = os.path.join(real_root, "ext")
    ext_hits = []
    if os.path.isdir(ext_root):
        for src in sorted(os.listdir(ext_root)):
            p = os.path.join(ext_root, src, SYMBOL, TF)
            if os.path.isdir(p):
                ext_hits.append((src, sorted(os.listdir(p))))
    print("   ext/<来源>/XAUUSD/H1 目录:", ext_hits if ext_hits else "无")
    hs = data.holdout_start_of(b[0], 2)
    segs = data.load_segments(real_root, SYMBOL, TF)
    t = pd.to_datetime(segs.dev["time"])
    print(f"   缺省装载：{len(segs.dev)} 行，首根 {t.iloc[0]}，末根 {t.iloc[-1]}；holdout={segs.holdout}")
    check(t.max() < hs and segs.holdout is None, "真实库缺省装载：末根早于留出起点，留出段未读",
          f"holdout_start {hs}")
    _, info = data.qualified_start(t)
    print("   逐年 bar 数:", info["bars_per_year"], "剔除", info["excluded_years"])

shutil.rmtree(work, ignore_errors=True)
print(f"\nSUMMARY: fail={fail}")
