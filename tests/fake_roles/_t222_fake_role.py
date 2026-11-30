"""T222：demo_run.ps1 测试用的假角色。

每个进程只做一件事：按真实角色心跳的格式，每秒往 <DataDir>/live 写自己的心跳，直到停机
文件出现或寿命到期再退出。不连终端，不下单；DataDir 是测试的临时目录。

行为由环境变量给出（测试经 demo_run.ps1 传下来，角色键见下）：
- T222_FAKE_STOP：停机文件的路径，出现就退出；
- T222_FAKE_LIFETIME：最长寿命（秒，缺省 180）——测试没来得及收尾也不会留下进程；
- T222_FAKE_STALL：这些角色不写心跳（一直起不来）；
- T222_FAKE_DEGRADED：这些风控心跳不带本轮字段（等终端、断线降级那种）；
- T222_FAKE_FOREIGN_PID：这些角色在心跳里写一个不属于启动器进程树的 pid（上一个实例那种）；
- T222_FAKE_WAITING_TERMINAL：这些运行器的心跳像"还在等交易终端"（scripts/live_runner.py 的
  wait_for_gateway 每轮写的那种：last_error 是 waiting_for_terminal）——心跳新鲜、runner_alive
  为真，可没有完成一轮。

T226（部署完成之前的最终核对）加的四项：
- T222_FAKE_EXIT：这些角色一起来就退出（拿到 PID、登记之后进程就不在了），什么都不写；
- T222_FAKE_RECONCILE_DIRTY：对账的心跳一直不带 reconcile_clean（scripts/live_reconcile.py 里
  查不了持仓、意图读不出来的轮次写的就是这种：心跳照写、字段没有）；
- T222_FAKE_NO_INTENT：这些运行器不写目标意图 expected-<magic>.json（真运行器第一轮就写出）；
- T222_FAKE_WRONG_SHA：心跳里的 deployment_sha 写成一个固定的假 SHA（和本次部署的不一致）。

真实角色第一轮留下的另外两样东西，假角色照样写（T226 的最终核对要看）：运行器每拍写一次
expected-<magic>.json（confirmed 的意图，magic 取自配置），对账成功轮的心跳带 reconcile_clean=True。

角色键：运行器是 ``runner:<magic>``，风控是 ``risk``，对账是 ``reconcile``。
"""
import json
import os
import sys
import time
import tomllib
from datetime import datetime, timezone

ROLE_BY_SCRIPT = {"live_runner.py": "runner", "risk_process.py": "risk",
                  "live_reconcile.py": "reconcile"}
TICK_S = 0.25                 # 多久看一次停机文件
BEAT_S = 1.0                  # 多久写一次心跳
FOREIGN_PID = 999_999         # 系统里不会有这个 pid
WAITING_FOR_TERMINAL = "waiting_for_terminal"   # scripts/live_runner.py 等终端时写进 last_error 的原值
WRONG_SHA = "de" * 20         # T222_FAKE_WRONG_SHA：一个格式合法、但不是任何一次部署的 SHA


def _flag(name):
    return [item for item in os.environ.get(name, "").split(",") if item]


def _write_atomic(path, doc):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    os.replace(tmp, path)


def _beat(live, key, heartbeat_interval):
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    doc = {"runner_alive": True, "ts": now, "interval_s": heartbeat_interval, "component": key.split(":")[0],
           "deployment_sha": os.environ.get("MT5_DEPLOYMENT_SHA", "")}
    if "T222_FAKE_WRONG_SHA" in os.environ:
        doc["deployment_sha"] = WRONG_SHA
    if key in _flag("T222_FAKE_FOREIGN_PID"):
        doc["pid"] = FOREIGN_PID
    else:
        doc["pid"] = os.getpid()
    return doc


def run():
    role = ROLE_BY_SCRIPT[os.path.basename(sys.argv[0])]
    argv = sys.argv[1:]
    data_dir = argv[argv.index("--data-dir") + 1]
    live = os.path.join(data_dir, "live")
    if role == "runner":
        with open(argv[argv.index("--config") + 1], "rb") as f:
            magic = int(tomllib.load(f)["magic"])
        key, name = "runner:%d" % magic, "heartbeat-%d.json" % magic
    else:
        key, name = role, "heartbeat-%s.json" % role
    if key in _flag("T222_FAKE_EXIT"):
        # 一起来就退出：不留任何输出（sitecustomize 里抛 SystemExit 会被当成 site 模块导入失败）
        os._exit(0)
    path = os.path.join(live, name)
    intent_path = os.path.join(live, "expected-%d.json" % magic) if role == "runner" else None
    stall = key in _flag("T222_FAKE_STALL")
    degraded = role == "risk" and key in _flag("T222_FAKE_DEGRADED")
    waiting = role == "runner" and key in _flag("T222_FAKE_WAITING_TERMINAL")
    dirty = role == "reconcile" and "T222_FAKE_RECONCILE_DIRTY" in os.environ
    no_intent = role == "runner" and key in _flag("T222_FAKE_NO_INTENT")
    stop = os.environ.get("T222_FAKE_STOP", "")
    deadline = time.monotonic() + float(os.environ.get("T222_FAKE_LIFETIME", "180"))
    last = None
    while not (stop and os.path.exists(stop)) and time.monotonic() < deadline:
        if not stall and (last is None or time.monotonic() - last >= BEAT_S):
            doc = _beat(live, key, BEAT_S)
            if role == "risk" and not degraded:
                # 成功轮：带上本轮字段（scripts/risk_process.py::run_one_cycle 写的那两个）
                doc["risk_cycle_ok"] = True
                doc["account_checked_utc"] = doc["ts"]
            if role == "reconcile" and not dirty:
                # 成功轮（scripts/live_reconcile.py::run_once）：没有差分、意图都是 confirmed
                doc["reconcile_clean"] = True
            if waiting:
                doc["last_error"] = WAITING_FOR_TERMINAL
            _write_atomic(path, doc)
            if intent_path and not no_intent:
                # 目标意图（真运行器每轮经执行器写；这里是一张 confirmed 的空仓意图）
                _write_atomic(intent_path, {
                    "symbol": "XAUUSD", "magic": magic, "side": "buy", "volume": 0.0,
                    "status": "confirmed", "cause": "fake role (T226)", "ts": doc["ts"]})
            last = time.monotonic()
        time.sleep(TICK_S)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
