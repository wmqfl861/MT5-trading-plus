"""T222：demo_run.ps1 测试用的假角色。

每个进程只做一件事：按真实角色心跳的格式，每秒往 <DataDir>/live 写自己的心跳，直到停机
文件出现或寿命到期再退出。不连终端，不下单；DataDir 是测试的临时目录。

行为由环境变量给出（测试经 demo_run.ps1 传下来，角色键见下）：
- T222_FAKE_STOP：停机文件的路径，出现就退出；
- T222_FAKE_OWNER_PID：主人进程（pytest）的 pid——它一死（不管怎么死的：正常收尾前被杀、
  整个测试进程崩了都算），假角色在一个看文件的间隔（0.25 秒）里自己退。测试夹具给出它，
  于是测试进行当中不再有任何按秒的自退（T239：CI #524 上假运行器在第二次启动的最终核对
  之前到了按秒的寿命自己退出，启动被实现正确地判成失败——那条红是测试前提靠机器快慢）；
- T222_FAKE_LIFETIME：最长寿命（秒，缺省 180）——只在没有主人可看的时候生效（手工直接跑
  假角色时的兜底），免得收尾没跑到也留下进程；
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

T226 评审之后加的两项（最终核对里"再核一遍心跳"的反例——角色起先是好的，后来变坏）：
- T222_FAKE_GO_BAD：``<角色键>:<方式>:<延迟秒>``，逗号分隔。方式 degraded——风控的心跳不再带
  risk_cycle_ok、运行器的心跳改成像在等交易终端、对账不再带 reconcile_clean；方式 stale——心跳照写，
  ts 一律写成 600 秒前。什么时候开始算：T222_FAKE_GO_BAD_FILE 给了，就是这个文件出现的时候（由测试
  写进去，或由 prelude 在启动器打印某一行之后写进去）；没给，就是 heartbeat-reconcile.json 出现的时候
  （对账一起来——那时风控已经通过了 T222 的核对）。延迟秒之后生效，生效时立刻重写一次心跳。
- T222_FAKE_RECONCILE_WAIT_BAD：``<角色键>``。对账要等到这个角色的心跳坏了（见 _role_is_bad）才写带
  reconcile_clean 的心跳，之前每一拍都不带。最终核对要等对账 clean 才能结束，所以"那个角色先通过、
  之后变坏、对账才 clean、最终核对才结束"这个次序就不靠机器快慢了。

真实角色第一轮留下的另外两样东西，假角色照样写（T226 的最终核对要看）：运行器每拍写一次
expected-<magic>.json（confirmed 的意图，magic 取自配置），对账成功轮的心跳带 reconcile_clean=True。

角色键：运行器是 ``runner:<magic>``，风控是 ``risk``，对账是 ``reconcile``。
"""
import ctypes
import json
import os
import sys
import time
import tomllib
import uuid
from datetime import datetime, timedelta, timezone

ROLE_BY_SCRIPT = {"live_runner.py": "runner", "risk_process.py": "risk",
                  "live_reconcile.py": "reconcile"}
TICK_S = 0.25                 # 多久看一次停机文件
BEAT_S = 1.0                  # 多久写一次心跳
FOREIGN_PID = 999_999         # 系统里不会有这个 pid
WAITING_FOR_TERMINAL = "waiting_for_terminal"   # scripts/live_runner.py 等终端时写进 last_error 的原值
WRONG_SHA = "de" * 20         # T222_FAKE_WRONG_SHA：一个格式合法、但不是任何一次部署的 SHA
STALE_S = 600                 # T222_FAKE_GO_BAD 的 stale：心跳的 ts 写成这么多秒前（远超 120 秒的新鲜上限）


def _flag(name):
    return [item for item in os.environ.get(name, "").split(",") if item]


def _write_atomic(path, doc):
    """JSON 原子写：唯一临时文件（pid+随机后缀）+ os.replace 遇 PermissionError 重试。

    对齐 src/mt5gw/snapshot.py::write_json_atomic 的语义（T239b，CI #551/#564 的假角色
    之死）：Windows 上读者占着目标文件的句柄时（PowerShell 5.1 的 Get-Content -Raw，
    不带 FILE_SHARE_DELETE）os.replace 抛 PermissionError(13)，不重试就整进程带
    traceback 退出——运行器每拍写心跳和意图两个文件，暴露面最大。预算同生产：最多
    10 次、间隔 0.3 秒（总预算约 3 秒）；重试耗尽时清理自己的 tmp、把原因写到 stderr
    再上抛（以后取证有据）。"""
    tmp = "%s.%d.%s.tmp" % (path, os.getpid(), uuid.uuid4().hex[:8])
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    try:
        for attempt in range(10):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.3)  # Windows：读者占着句柄时稍候重试
    except OSError as exc:
        try:
            print("fake role: os.replace(%s) 重试耗尽仍失败：%r" % (path, exc), file=sys.stderr)
            os.remove(tmp)     # 自己的 tmp 自己清（唯一命名下不再被复用）
        except OSError:
            pass               # 报告/清理自身的失败不盖住原来的那一个
        raise


def _now_text():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _beat(live, key, heartbeat_interval):
    doc = {"runner_alive": True, "ts": _now_text(), "interval_s": heartbeat_interval,
           "component": key.split(":")[0], "deployment_sha": os.environ.get("MT5_DEPLOYMENT_SHA", "")}
    if "T222_FAKE_WRONG_SHA" in os.environ:
        doc["deployment_sha"] = WRONG_SHA
    if key in _flag("T222_FAKE_FOREIGN_PID"):
        doc["pid"] = FOREIGN_PID
    else:
        doc["pid"] = os.getpid()
    return doc


def _go_bad_plan(key):
    """T222_FAKE_GO_BAD 里属于这个角色的那一项：{"mode", "delay", "at", "on"}，没有就是 None。
    一项是 ``<角色键>:<方式>:<延迟秒>``，角色键自己带冒号（``runner:<magic>``），所以从右边拆。"""
    for spec in _flag("T222_FAKE_GO_BAD"):
        head, mode, delay = spec.rsplit(":", 2)
        if head == key and mode in ("degraded", "stale"):
            return {"mode": mode, "delay": float(delay), "at": None, "on": False}
    return None


def _role_is_bad(live, role_key):
    """T222_FAKE_RECONCILE_WAIT_BAD 指的那个角色的心跳坏了没有：风控不带 risk_cycle_ok=True，运行器带 last_error。
    读不出来、还是好的，都算没坏。"""
    kind, _, magic = role_key.partition(":")
    name = "heartbeat-%s.json" % (magic if kind == "runner" else kind)
    try:
        with open(os.path.join(live, name), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(doc, dict):
        return False
    if kind == "risk":
        return doc.get("risk_cycle_ok") is not True
    if kind == "runner":
        return bool(doc.get("last_error"))
    return False


def _owner_gone(pid):
    """主人进程（pytest）还在不在：打不开进程句柄就是没了；打开了等 0 毫秒还是 WAIT_TIMEOUT
    （0x102）就是还在。和 tests/test_demo_run_ps1.py 的 _process_alive 是同一个问法。"""
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
    if not handle:
        return True
    try:
        return kernel.WaitForSingleObject(handle, 0) != 0x102  # WAIT_TIMEOUT：还在
    finally:
        kernel.CloseHandle(handle)


def _done(stop, owner, deadline):
    """这一拍该退了吗：停机文件出现；或者主人进程没了（夹具收尾之外 pytest 死掉也算——这取代了
    按秒的寿命）；或者没有主人可看时到了寿命。"""
    if stop and os.path.exists(stop):
        return True
    if deadline is not None and time.monotonic() >= deadline:
        return True
    return owner is not None and _owner_gone(owner)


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
    # 对账等到那个角色的心跳坏了才写 clean（T222_FAKE_RECONCILE_WAIT_BAD）：最终核对要等对账 clean 才能结束，于是
    # "别的角色先过、它后坏、对账再 clean、最终核对再结束"这个次序不靠机器快慢
    wait_bad = (os.environ.get("T222_FAKE_RECONCILE_WAIT_BAD", "") or None) if role == "reconcile" else None
    may_clean = wait_bad is None
    no_intent = role == "runner" and key in _flag("T222_FAKE_NO_INTENT")
    stop = os.environ.get("T222_FAKE_STOP", "")
    owner = os.environ.get("T222_FAKE_OWNER_PID", "")
    owner = int(owner) if owner.isdigit() else None
    plan = _go_bad_plan(key)
    trigger_file = os.environ.get("T222_FAKE_GO_BAD_FILE", "")
    trigger = trigger_file or os.path.join(live, "heartbeat-reconcile.json")
    # 按秒的寿命只在没有主人可看的时候生效（手工直接跑的兜底）：有主人时主人一死就退，测试
    # 进行当中不再有按秒的自退——慢跑机上第一次启动的假角色可能在第二次启动的最终核对之前
    # 到寿命自己退出，启动被实现正确地判成失败（CI #524 的时序假象，T239）
    deadline = None if owner is not None else time.monotonic() + float(
        os.environ.get("T222_FAKE_LIFETIME", "180"))
    last = None
    while not _done(stop, owner, deadline):
        if plan is not None and not plan["on"]:
            if plan["at"] is None and os.path.exists(trigger):
                plan["at"] = time.monotonic()
            if plan["at"] is not None and time.monotonic() - plan["at"] >= plan["delay"]:
                plan["on"] = True
                last = None                    # 立刻重写一次，不等下一拍
        if not may_clean and _role_is_bad(live, wait_bad):
            may_clean = True
            last = None                        # 那个角色刚坏：立刻写 clean 这一拍
        if not stall and (last is None or time.monotonic() - last >= BEAT_S):
            bad = plan["mode"] if plan is not None and plan["on"] else ""
            doc = _beat(live, key, BEAT_S)
            if bad == "stale":
                doc["ts"] = (datetime.now(timezone.utc) - timedelta(seconds=STALE_S)).isoformat(
                    timespec="milliseconds").replace("+00:00", "Z")
            if role == "risk" and not degraded and bad != "degraded":
                # 成功轮：带上本轮字段（scripts/risk_process.py::run_one_cycle 写的那两个）
                doc["risk_cycle_ok"] = True
                doc["account_checked_utc"] = doc["ts"]
            if role == "reconcile" and bad != "degraded" and not dirty and may_clean:
                # 成功轮（scripts/live_reconcile.py::run_once）：没有差分、意图都是 confirmed
                doc["reconcile_clean"] = True
            if waiting or (role == "runner" and bad == "degraded"):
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
