# B2 迭代线第三轮评审（对 fc854eb）的探针存档：probe_mode.py
# 原名：probe_mode3.py；来源：探针 M3 源码
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""B2 迭代线第三轮评审——探针 M3：--mode real|rehearsal 的边界。

只用合成库与评审临时目录里的临时正式库（本探针记录自己连过的每个 sqlite 路径）。
用法（在被评审的工作树根目录）：python -B probe_mode3.py <评审临时目录>
1. 真实入口的各拒绝：是否都在打开任何台账、读任何数据之前；
2. 要打开台账才谈得上的拒绝（卡号映射覆盖、预算）：是否在任何占位之前；
3. 彩排模式能不能被误用来跑真实库 / 写正式库；真实模式能不能被骗去跑合成库。
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys

import pandas as pd

REPO = os.getcwd()
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "research"))
tmp_base = sys.argv[1]

from rrutil import Sandbox  # noqa: E402
import b2_iterate  # noqa: E402
from mt5quant.research.iterate import data, official, round1 as proto, runner, synthetic  # noqa: E402
from mt5quant.research.iterate import ledger as shadow  # noqa: E402
from mt5quant.research.ledger import Ledger  # noqa: E402

sb = Sandbox(tmp_base, "probeM3")
work = sb.path
_sql_log = os.path.join(tmp_base, "paths-probeM3.log")
_connect = sqlite3.connect


def _logged_connect(database, *a, **k):
    target = str(database)
    if not target.startswith("file:") and target != ":memory:":
        target = os.path.abspath(target)
    with open(_sql_log, "a", encoding="utf-8") as f:
        f.write(os.path.normcase(target) + "\n")
    return _connect(database, *a, **k)


sqlite3.connect = _logged_connect
fail = 0
print("B2 第三轮评审 — 探针 M3（--mode 的边界）")


def check(ok, what, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f" —— {detail}" if detail else ""))


def finding(tag, what):
    print(f"[{tag}] {what}")


class LedgerOpened(Exception):
    pass


class DataRead(Exception):
    pass


# ---------------------------------------------------------------- 沙盒
store = synthetic.make_synthetic_store(sb.child("store"))
unmarked = os.path.join(work, "store-unmarked")
shutil.copytree(store, unmarked)
os.remove(os.path.join(unmarked, "synthetic.json"))
SLOTS = proto.EVALUABLE_SLOTS
card_full = os.path.join(work, "cards.json")
json.dump({s: [f"CARD-{i + 1:02d}", 1] for i, s in enumerate(SLOTS)}, open(card_full, "w", encoding="utf-8"))
card_short = os.path.join(work, "cards-short.json")
json.dump({s: [f"CARD-{i + 1:02d}", 1] for i, s in enumerate(SLOTS) if s != "buy_hold"}, open(card_short, "w", encoding="utf-8"))


def open_round(path, budget):
    with Ledger(path) as led:
        led.record_round_open(round_id="R-M3", candidates=["C9M3"], trial_budget=budget, lockbox_uses_max=1,
                              dsr_trial_scope="rounds_lineage", advance_rule="x", close_rule="x", approved_by="probe",
                              evaluation={"C9M3": {}}, toml_sha256="0" * 64, git_commit="0" * 40)


db8 = os.path.join(work, "official.sqlite")
db20 = os.path.join(work, "official-budget20.sqlite")
db8b = os.path.join(work, "official-b.sqlite")
open_round(db8, 8)
open_round(db20, 20)
open_round(db8b, 8)


def count(path, table="trial_reservations"):
    with sqlite3.connect(path) as c:
        return int(c.execute(f"select count(*) from {table}").fetchone()[0])


def run(argv, *, guard_ledger=False, guard_data=False, stop_after_reservation=False):
    """在进程内跑目标命令。guard_*：把'打开台账'/'读 bar'换成抛哨兵，证明没走到那一步。
    stop_after_reservation：第一个名额评估前抛异常（在 reserve 之后）。返回 (结果, 足迹)。"""
    dbs = [db8, db20, db8b]

    def footprint():
        return tuple(count(d) for d in dbs) + tuple(count(d, "runs") for d in dbs)

    before = footprint()
    patches = []
    if guard_ledger:
        def _boom(self, *a, **k):
            raise LedgerOpened("打开台账")
        for cls in (official.OfficialTrialLedger, shadow.ShadowTrialLedger):
            patches.append((cls, "__init__", cls.__init__))
            cls.__init__ = _boom
    if guard_data:
        def _boom_read(*a, **k):
            raise DataRead("读 bar")
        patches.append((data, "_read_bounded", data._read_bounded))
        data._read_bounded = _boom_read
    if stop_after_reservation:
        def _stop(*a, **k):
            raise RuntimeError("评审探针：第一个名额占位之后停下")
        patches.append((proto, "evaluate_slot", proto.evaluate_slot))
        proto.evaluate_slot = _stop
    try:
        try:
            res = ("rc", b2_iterate.main(argv))
        except SystemExit as e:
            res = ("SystemExit", str(e))
        except (LedgerOpened, DataRead) as e:
            res = ("SENTINEL", str(e))
        except Exception as e:  # noqa: BLE001
            res = (type(e).__name__, str(e)[:160])
    finally:
        for obj, name, orig in patches:
            setattr(obj, name, orig)
    after = footprint()
    return res, {"before": before, "after": after}


base = ["--data-root", store, "--round-id", "R-M3", "--out", os.path.join(work, "summary.json")]
real_ok = ["--mode", "real", "--official-ledger", db8, "--card-map", card_full, "--probes", "100"]

print("\n=== M3-1 真实入口：各项拒绝都在打开任何台账、读任何 bar 之前 ===")
cases = [
    ("影子台账", base + ["--mode", "real", "--shadow-ledger", os.path.join(work, "s.jsonl"), "--card-map", card_full]),
    ("强制全槽", base + real_ok + ["--rehearse-all-slots"]),
    ("缺卡号映射", base + ["--mode", "real", "--official-ledger", db8]),
    ("探针数 50", base + ["--mode", "real", "--official-ledger", db8, "--card-map", card_full, "--probes", "50"]),
    ("两本台账都给", base + ["--mode", "real", "--official-ledger", db8, "--shadow-ledger", os.path.join(work, "s.jsonl"),
                        "--card-map", card_full]),
    ("一本台账都不给", base + ["--mode", "real", "--card-map", card_full]),
    ("带合成标记的库", base + ["--mode", "real", "--official-ledger", db8, "--card-map", card_full]),
    ("不带 --mode（缺省 real）+ 影子台账", base + ["--shadow-ledger", os.path.join(work, "s.jsonl"), "--card-map", card_full]),
]
for name, argv in cases:
    (kind, msg), fp = run(argv, guard_ledger=True, guard_data=True)
    check(kind == "SystemExit" and fp["before"] == fp["after"],
          f"{name} → SystemExit；没有打开台账（哨兵没被触发）、没有读 bar、两本库的占位数不变", msg[:70])

print("\n=== M3-2 要打开台账才谈得上的拒绝：在任何占位之前、在读 bar 之前 ===")
base_u = ["--data-root", unmarked, "--round-id", "R-M3", "--out", os.path.join(work, "summary.json")]
(kind, msg), fp = run(base_u + ["--mode", "real", "--official-ledger", db8, "--card-map", card_short],
                      guard_data=True)
check(kind == "ProtocolError" and "buy_hold" in msg and fp["before"] == fp["after"],
      "卡号映射只覆盖 6/7 个可评估名额（缺 buy_hold）→ ProtocolError；没有读 bar、没有占位", msg[:90])
(kind, msg), fp = run(base_u + ["--mode", "real", "--official-ledger", db20, "--card-map", card_full], guard_data=True)
check(kind == "ProtocolError" and "20" in msg and fp["before"] == fp["after"],
      "台账里的预算是 20 ≠ 首轮预注册的 8 → ProtocolError；没有读 bar、没有占位", msg[:90])
(kind, msg), fp = run(base + ["--mode", "rehearsal", "--shadow-ledger", os.path.join(work, "r.jsonl"),
                              "--data-root", unmarked], guard_ledger=True, guard_data=True)
check(kind == "SystemExit" and fp["before"] == fp["after"],
      "彩排模式 + 没有标记的库 → SystemExit；没有打开台账、没有读 bar", msg[:70])
(kind, msg), fp = run(base_u + ["--mode", "real", "--official-ledger", os.path.join(work, "nope.sqlite"), "--card-map", card_full],
                      guard_data=True)
check(kind == "OfficialLedgerError" and fp["before"] == fp["after"] and not os.path.exists(os.path.join(work, "nope.sqlite")),
      "真实模式 + 不存在的正式库路径 → OfficialLedgerError（适配层 create=False，没有顺手建库）；没有读 bar、没有占位", msg[:90])
(kind, msg), fp = run(base_u + ["--mode", "real", "--official-ledger", db8, "--card-map", card_full, "--round-id", "R-NOT-OPEN"],
                      guard_data=True)
check(kind == "OfficialLedgerError" and "未在正式台账登记" in msg and fp["before"] == fp["after"],
      "真实模式 + 轮次号没在库里开过 → OfficialLedgerError；没有读 bar、没有占位", msg[:90])

print("\n=== M3-3 彩排模式能不能被误用；真实模式能不能被骗 ===")
(kind, msg), fp = run(base + ["--mode", "rehearsal", "--official-ledger", db8, "--card-map", card_full],
                      stop_after_reservation=True)
check(kind == "RuntimeError" and fp["after"][0] == fp["before"][0] + 1 and fp["after"][3] == fp["before"][3],
      "彩排模式 + 正式台账路径（带合成标记的库、卡号表齐全）→ 入口放行，在**正式台账**里占了 1 个名额"
      "（评估前被我停下 → 该占位 voided、没写 run）",
      f"{kind}；占位 {fp['before'][0]}→{fp['after'][0]}，run {fp['before'][3]}→{fp['after'][3]}")
with sqlite3.connect(db8) as c:
    st = c.execute("select stage, count(*) from trial_reservations group by stage").fetchall()
check(st == [("voided", 1)], "（那本正式库里现在只有 1 个占位，阶段 voided——未达主检验的取消释放名额）", str(st))
finding("边界 M3-3", "彩排模式对台账的种类不设限：只要库带 synthetic.json 标记，--official-ledger 指向哪本正式库就往哪本写占位。"
                    "代码分不出'沙盒里的临时正式库'和'生产正式库'——彩排 8 阶段本身就要用沙盒正式库走适配层（D67）。"
                    "把彩排指向生产台账需要同时给对 --round-id（已开轮、预算 8）与卡号表，属于误操作而非绕过；"
                    "建议给'彩排 + 正式台账'加一个显式确认开关，或要求正式库路径在系统临时目录/数据根之下")
(kind, msg), fp = run(base_u + ["--mode", "real", "--official-ledger", db8b, "--card-map", card_full],
                      stop_after_reservation=True)
check(kind == "RuntimeError" and fp["after"][2] == fp["before"][2] + 1 and fp["after"][5] == fp["before"][5],
      "真实模式 + 去掉 synthetic.json 的合成库 → 入口放行（真实模式只认'没有标记'），用正式台账占了 1 个名额",
      f"{kind}；占位 {fp['before'][2]}→{fp['after'][2]}，run {fp['before'][5]}→{fp['after'][5]}")
finding("边界 M3-3", "真实模式对'库是不是真实行情'的判断只有一个 synthetic.json 文件在不在：把合成库的标记删掉，"
                    "真实模式就把它当真实研究库跑（上面的运行证明了）。反过来给真实库放一个标记，彩排模式就会去跑真实库"
                    "（但彩排模式下算出来的数字只是探索证据，且不会碰留出段——load_dev_view 的上界与模式无关）。"
                    "--data-root 指向哪里是保管方/主会话的操作约束，代码层只能认标记")
# 彩排模式在带标记的库上：留出段/锁箱段的读取上界与真实模式相同（不因模式放宽）
src = open(os.path.join(REPO, "src", "mt5quant", "research", "iterate", "data.py"), encoding="utf-8").read()
check("expect_synthetic" in src and src.count("read_bound=HOLDOUT_START") == 1 and src.count("read_bound=EXPECTED_CUTOFF") == 1,
      "load_dev_view 的读上界不随模式变：开发视图只到留出段首根（常量），模式只决定要不要合成标记")
# 模式缺省值
sig_src = open(os.path.join(REPO, "scripts", "research", "b2_iterate.py"), encoding="utf-8").read()
check('choices=("real", "rehearsal"), default="real"' in sig_src, "--mode 缺省是 real（不写就是真实入口：拒绝最多、要求最严）")

sb.remove()
print(f"\nSUMMARY: fail={fail}")
