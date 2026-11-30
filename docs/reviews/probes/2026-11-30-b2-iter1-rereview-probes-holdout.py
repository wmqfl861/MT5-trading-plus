"""B2 迭代线复审——探针 H：留出段的闸能不能证伪（只用合成库；三段的行物理共存、价格为 NaN 哨兵）。

用法（在被评审的工作树根目录）：python -B probe_holdout.py <评审临时目录>
全部在合成库上做：2022-01-01 → 2026-01-01 逐小时（工作日），cutoff 2025-10-24，留出起点 2023-10-24。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

import numpy as np
import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))

from mt5quant.research.iterate import data  # noqa: E402
from mt5quant.research.iterate.data import (  # noqa: E402
    HoldoutAccessError, HoldoutAlreadyClaimedError, HoldoutClaim, holdout_identity, load_dev_view,
    load_holdout, series_identity)
from mt5quant.research.iterate.ledger import ShadowTrialLedger  # noqa: E402
from mt5data.lockbox import LockboxError  # noqa: E402

tmp_base = sys.argv[1]
work = tempfile.mkdtemp(prefix="probeH_", dir=tmp_base)
fail = 0
CUTOFF = data.EXPECTED_CUTOFF
HSTART = pd.Timestamp("2023-10-24T00:00:00")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


def caught(fn):
    try:
        return "ok", fn()
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)[:150]


rng = np.random.default_rng(1)
times = pd.date_range("2022-01-01", "2026-01-01", freq="h", inclusive="left")
times = times[times.dayofweek < 5]
close = 1900.0 * np.exp(np.cumsum(rng.normal(0.0, 0.001, len(times))))
open_ = np.concatenate(([close[0]], close[:-1]))
BARS = pd.DataFrame({"time": times, "open": open_, "high": np.maximum(open_, close) * 1.001,
                     "low": np.minimum(open_, close) * 0.999, "close": close})
BARS.loc[pd.to_datetime(BARS["time"]) >= HSTART, ["open", "high", "low", "close"]] = np.nan   # 哨兵
N_DEV = int((times < HSTART).sum())
N_HOLD = int(((times >= HSTART) & (times < CUTOFF)).sum())
N_LOCK = int((times >= CUTOFF).sum())
N_FIRST_HOLDOUT_YEAR = int(((times >= HSTART) & (times < HSTART + pd.DateOffset(years=1))).sum())
print("B2 复审 — 探针 H（留出段的闸）；合成库行数", len(BARS), f"开发 {N_DEV} / 留出 {N_HOLD} / 锁箱 {N_LOCK}")


def write_store(root, *, bars=None, source_cutoff=CUTOFF, row_group_size=1000):
    b = (BARS if bars is None else bars).copy()
    d = os.path.join(root, "bars", "XAUUSD", "H1")
    os.makedirs(d)
    b.to_parquet(os.path.join(d, "data.parquet"), index=False, row_group_size=row_group_size)
    meta = {"symbol": "XAUUSD", "timeframe": "H1", "rows": len(b),
            "first_time": pd.Timestamp(b["time"].iloc[0]).isoformat(),
            "last_closed_time": pd.Timestamp(b["time"].iloc[-1]).isoformat(),
            "source_cutoff": pd.Timestamp(source_cutoff).isoformat()}
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        import json
        json.dump(meta, f)
    return root


def ident(root):
    return holdout_identity(series_identity(root, "XAUUSD", "H1"), holdout_start=HSTART, cutoff=CUTOFF)


print("\n=== H0 缺省路径（对照） ===")
root = write_store(os.path.join(work, "s0"))
view = load_dev_view(root, "XAUUSD", "H1")
t = pd.to_datetime(view.bars["time"])
check(len(view.bars) == N_DEV and t.max() < HSTART and not view.bars[["open", "close"]].isna().any().any(),
      "load_dev_view 缺省：只有开发段", f"{len(view.bars)} 行，末根 {t.max()}")
check("read_bound" not in __import__("inspect").signature(load_dev_view).parameters
      and not hasattr(data, "load_frame") and not hasattr(data, "load_segments"),
      "旧的无留痕读法已删（没有 load_frame / load_segments；没有 read_bound 参数）")
import inspect  # noqa: E402
print("   load_dev_view 的公开参数：", list(inspect.signature(load_dev_view).parameters))
print("   load_holdout 的公开参数：", list(inspect.signature(load_holdout).parameters))

print("\n=== H1 证伪：load_dev_view(holdout_years=1)——不需要台账、不需要凭证 ===")
kind, v = caught(lambda: load_dev_view(root, "XAUUSD", "H1", holdout_years=1))
if kind == "ok":
    t1 = pd.to_datetime(v.bars["time"])
    n_h = int((t1 >= HSTART).sum())
    finding("发现 H-1", f"load_dev_view(root, sym, tf, holdout_years=1) 返回 {len(v.bars)} 行，末根 {t1.max()}，"
                        f"其中 {n_h} 行在留出段 [2023-10-24, 2024-10-24)——留出段第一年整年被当作'开发视图'读出，"
                        f"没有台账、没有凭证、没有留痕（参数是公开的关键字参数，缺省 2）")
    check(n_h == N_FIRST_HOLDOUT_YEAR and n_h > 0 and t1.max() < HSTART + pd.DateOffset(years=1),
          "读出的是留出段第一年（不是锁箱段）")
else:
    check(True, "holdout_years=1 被拒", f"{kind}: {v}")

print("\n=== H2 证伪：expected_cutoff 跟着被改写的声明走 ===")
root_t = write_store(os.path.join(work, "s2"), source_cutoff=pd.Timestamp("2026-01-01T01:00:00"))
kind, v = caught(lambda: load_dev_view(root_t, "XAUUSD", "H1"))
check(kind == "LockboxError", "声明被改成 2026-01-01、按缺省调用 → 拒绝（S1 的钉住有效）", f"{kind}")
kind, v = caught(lambda: load_dev_view(root_t, "XAUUSD", "H1", expected_cutoff=pd.Timestamp("2026-01-01T01:00:00")))
if kind == "ok":
    t2 = pd.to_datetime(v.bars["time"])
    n_h2 = int((t2 >= HSTART).sum())
    finding("发现 H-2", f"同一个被改写的库 + expected_cutoff=同样的值：不报错，'开发视图' {len(v.bars)} 行，末根 {t2.max()}，"
                        f"留出段 {int(((t2 >= HSTART) & (t2 < CUTOFF)).sum())} 行、"
                        f"锁箱段 {int((t2 >= CUTOFF).sum())} 行都读出来了。钉住的上界是缺省参数，调用方能改；"
                        f"前提是库里的声明也一起被改（两处都要动，比上一轮的一处多一道）")
else:
    check(True, "expected_cutoff 改写被拒", f"{kind}")

print("\n=== H3 证伪：自己构造凭证 + 哑台账 ===")
forged = HoldoutClaim(claim_id="h2", identity=ident(root), ledger="shadow-jsonl", status="claimed",
                      purpose="", actor="", claimed_at="")


class _Duck:
    def claim_status(self, claim_id):
        return "claimed"


kind, seg = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=_Duck(), claim=forged))
if kind == "ok":
    finding("发现 H-3", f"HoldoutClaim 是公开的 dataclass、身份是公开函数算得出的哈希：自己拼一个凭证 + 一个只会答 claimed 的"
                        f"对象，load_holdout 返回留出段 {len(seg)} 行，没有任何台账留痕。实现者在测试里写明了这一点"
                        f"（'duck typing 下与真台账无从区分…靠正式台账的 UNIQUE 约束'）；它是纪律约束 + 正式台账的写权限，"
                        f"不是这层代码的约束")
    check(len(seg) == N_HOLD and pd.to_datetime(seg["time"]).max() < CUTOFF, "读出的是留出段，锁箱段不返回")

print("\n=== H4 证伪：领一次之后再来领 / 失败后重来 / 结算后读 ===")
led = ShadowTrialLedger(os.path.join(work, "h4.jsonl"), round_id="R-H", max_trials=8)
I = ident(root)
c1 = led.claim_holdout(I, purpose="p", actor="custodian")
kind, _ = caught(lambda: led.claim_holdout(I, purpose="again", actor="custodian"))
check(kind == "HoldoutAlreadyClaimedError", "凭证未结算时第二次领取 → 拒绝", kind)
k_open1 = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=led, claim=c1))
k_open2 = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=led, claim=c1))
check(k_open1[0] == "ok" and k_open2[0] == "ok",
      "观察 H-4：凭证未结算时可以反复读（读了两次都成功）——结算由保管方做，没有超时或读一次即结算的约束")
led.finish_holdout(c1.claim_id, "failed")
kind, _ = caught(lambda: led.claim_holdout(I, purpose="again", actor="custodian"))
check(kind == "HoldoutAlreadyClaimedError", "失败（failed）之后再来领 → 拒绝", kind)
kind, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=led, claim=c1))
check(kind == "HoldoutAccessError", "结算后的凭证不能再读", kind)
kind, _ = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=led, claim=None))
check(kind == "HoldoutAccessError", "没有凭证 → 拒绝", kind)

print("\n=== H5 证伪：换一个台账文件重来 ===")
led2 = ShadowTrialLedger(os.path.join(work, "h5.jsonl"), round_id="R-H", max_trials=8)
kind, c2 = caught(lambda: led2.claim_holdout(I, purpose="again", actor="custodian"))
if kind == "ok":
    kind2, seg2 = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=led2, claim=c2))
    finding("发现 H-5", f"换一个影子台账文件：同一身份第二次领取成功，留出段再次读出（{len(seg2)} 行）。"
                        f"'整项研究只能用一次'在影子台账里是'每个文件一次'；跨轮的原子防重只在正式台账的同库领取表上成立"
                        f"（official.py），前提是保管方用的是那一个库")

print("\n=== H6 证伪：改数据身份（同样的行，换一种落盘） ===")
root_re = write_store(os.path.join(work, "s6"), row_group_size=500)      # 行相同，行组大小不同
same_rows = load_dev_view(root_re, "XAUUSD", "H1").bars.equals(view.bars)
I2 = ident(root_re)
led3 = ShadowTrialLedger(os.path.join(work, "h6.jsonl"), round_id="R-H", max_trials=8)
led3.claim_holdout(I, purpose="first", actor="custodian")
kind, _ = caught(lambda: led3.claim_holdout(I2, purpose="again", actor="custodian"))
finding("发现 H-6", f"同一批行换个行组大小重新落盘：开发视图逐格相同（{same_rows}），留出数据身份却不同"
                    f"（{I[:10]}… → {I2[:10]}…），同一本台账里第二次领取{'成功' if kind == 'ok' else '被拒 ' + kind}。"
                    f"身份钉的是文件字节，不是内容：任何一次重新导出/重排都会让'只能用一次'归零")
# 改 meta.json 的一个无关字段
import json  # noqa: E402
root_m = write_store(os.path.join(work, "s6m"))
mp = os.path.join(root_m, "bars", "XAUUSD", "H1", "meta.json")
m = json.load(open(mp, encoding="utf-8"))
m["note"] = "re-exported"
json.dump(m, open(mp, "w", encoding="utf-8"))
finding("发现 H-6", f"只在 meta.json 里加一个无关的 note 字段：身份又变了（{ident(root_m)[:10]}…）")

print("\n=== H7 证伪：把 A 台账已结算的凭证拿去 B 台账用（claim_id 相同） ===")
la = ShadowTrialLedger(os.path.join(work, "h7a.jsonl"), round_id="R-H", max_trials=8)
lb = ShadowTrialLedger(os.path.join(work, "h7b.jsonl"), round_id="R-H", max_trials=8)
root_b = write_store(os.path.join(work, "s7b"))
ca = la.claim_holdout(I, purpose="first", actor="custodian")                 # claim_id = h2
la.finish_holdout(ca.claim_id, "revealed")
cb = lb.claim_holdout(ident(root_b), purpose="other data", actor="custodian")  # 也是 h2，另一份数据
print(f"   A 的凭证 id={ca.claim_id}（已 revealed）；B 的凭证 id={cb.claim_id}（另一份数据，未结算）")
kind, seg7 = caught(lambda: load_holdout(root, "XAUUSD", "H1", ledger=lb, claim=ca))
if kind == "ok":
    finding("发现 H-7", f"A 台账里已结算的凭证，配上 B 台账（恰有同号未结算凭证）就能读回 A 那份数据的留出段（{len(seg7)} 行）："
                        f"load_holdout 只按 claim_id 问台账状态，不核对凭证是不是这本台账发的（claim.ledger 字段没有参与判断）。"
                        f"影子台账的凭证号是顺序号，容易撞号；正式台账是随机号，实际撞不上")
else:
    check(True, "跨台账重放被拒", kind)

print("\n=== H8 对照：真实会用的那条路上还有没有读留出段的入口 ===")
import ast  # noqa: E402


def _calls(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            kws = [k.arg for k in node.keywords]
            out.append((name, kws))
    return tree, out


for rel in ("src/mt5quant/research/iterate/runner.py", "scripts/research/b2_iterate.py"):
    tree, calls = _calls(os.path.join(REPO, rel))
    names = {n for n, _ in calls}
    opts = [c.args[0].value for n, ks in calls if n == "add_argument" for c in []]
    opts = [a.value for node in ast.walk(tree) if isinstance(node, ast.Call)
            and getattr(node.func, "attr", "") == "add_argument"
            for a in node.args if isinstance(a, ast.Constant)]
    dev_calls = [ks for n, ks in calls if n == "load_dev_view"]
    check("load_holdout" not in names and all(
        not ({"holdout_years", "expected_cutoff"} & set(ks)) for ks in dev_calls),
        f"{rel}：不调用 load_holdout；对 load_dev_view 的调用不传 holdout_years / expected_cutoff", str(dev_calls))
    if opts:
        check(all(o in ("--data-root", "--round-id", "--official-ledger", "--shadow-ledger", "--card-map", "--out",
                        "--probes", "--rehearse-all-slots", "--symbol", "--timeframe") for o in opts),
              "目标命令的全部开关：", " ".join(opts))

shutil.rmtree(work, ignore_errors=True)
print(f"\nSUMMARY: fail={fail}")
