"""T222：全新部署时，运行器在第一次策略决策之前先等独立风控就绪。

规格是 docs/reviews/2026-11-30-t222-t223-design-codex-ruling.md 第 1 节（裁决和四条实施要求）；
现场与根因是 docs/ops/phase-f-log.md 2026-11-30 条的 §4。

11-30 00:00:52 UTC 全新部署 Demo：两个运行器的第一轮就评估了 00:00 的网格点，都要开仓；
部署脚本先起运行器、8 秒后才起风控，风控的心跳还不存在，闸门按"独立监控不可用"拒单。
被拒的决策照样算这个网格点已处置（SignalRunner._last_close、状态里的 last_decision_id），
要到下一个网格点才再决策。现在：

- 冷启动的常驻运行器（本 magic 零持仓、零挂单，执行日志里没有待恢复的未决项）在第一次
  decide() 之前等独立风控完成一轮账户检查，上限 60 秒（单调钟）。等待期间每轮照常
  executor.poll(None)、写心跳、写 loop_completed——风控看到心跳才会正常启动，两边不会互等。
- 放行要四条同时成立：风控心跳存活且新鲜；心跳带 risk_cycle_ok 和不早于本运行器启动的
  account_checked_utc；写心跳的 pid 属于登记里风控那一项的进程树；Demo 部署的 SHA 三处一致。
- 到期仍未就绪："到期"结束的只是"不消费网格点的等待"，不是对独立风控的要求（裁决第 1 节
  第 3 条；评审 R2）。此后网格点照常评估、照常消费一次，但独立风控真的就绪之前，开仓腿
  一律被风控闸门按"独立监控不可用"拒掉（同一条 RISK_HEALTH、执行器的 RISK_REJECT），
  平仓不受影响；就绪之后闸门恢复成原来的样子（只看存活和时间）。
- 评审 B1 之后补的：进程创建时刻的换算常数只有一个定义（mt5live.monitor），读它的两处
  （mt5live.startup、scripts/live_supervisor.py）共用；真读系统进程表的用例要和时钟对。

全部用假网关（tests/fakes_live.FakeBroker）和可注入的时钟，不连 MT5。主循环用例经
scripts/live_runner.py 的真实 main() 跑实跑模式（有执行器，不下真实单）：虚拟墙钟和单调钟
都由 sleep 推进。运行器不得起子进程，所以它只在自己进程里读进程表。主循环用例把手写的
表换进那个接缝（mt5live.startup 的 process_table）；另有两条例外只用虚拟的单调钟、进程表
用真的——评审 B1：常数错了一个数量级的时候，手写的表什么也看不出来。

每条用例第一行标明它在父提交（修复之前）上应当是红还是绿（D118）：正向用例【父提交上红】，
反向回归【改前改后都绿】。第二轮（评审之后）新增或改过的用例标【3303b29 上红】或
【改前改后都绿】。所以这份文件在父提交上也要能原样运行：主循环用例靠现场（登记、
心跳）说话，不靠新名字；父提交上还没有的模块和函数由 startup_module()/is_cold() 取，取不到
就让用到它们的用例失败，失败的原因是"未实现"，不是导入错误。
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mt5gw.errors import RETCode, DataUnavailableError, TerminalNotConnectedError, TradeRejectedError
from mt5live.commands import ack_path, flatten_path, write_flatten
from mt5live.executor import ExecutionAdapter, LiveExecutor, decision_comment
from mt5live.fileio import write_json_atomic
from mt5live.monitor import iso_utc, parse_iso, read_alerts
from mt5live.runner import HeartbeatWriter
from mt5quant.strategies.base import ExitRules
from tests.fakes_live import FakeBroker, FakeGateway, bars_from_df, boundary_open, grid_bars, \
    mk_decision
from tests.test_t141_disconnect import RISK_TOML, SESSIONS_TOML, _DownGateway, _write

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_WRITE = HeartbeatWriter.write               # 没有被打过补丁的原函数（run_runner 用）
MAGIC = 222610
SHA = "c" * 40
SYMBOL = "XAUUSD"
TF_S = 900                                   # M15
GRID00 = f"{SYMBOL}|M15|2026-11-30T00:00:00"
GRID15 = f"{SYMBOL}|M15|2026-11-30T00:15:00"
GRID30 = f"{SYMBOL}|M15|2026-11-30T00:30:00"

WAIT_BEGIN = "冷启动等待独立风控就绪"
WAIT_RELEASED = "冷启动等待结束"
WAIT_EXPIRED = "冷启动等待到期"


def T(hour, minute=0, second=0):
    return datetime(2026, 11, 30, hour, minute, second)


def startup_module():
    """mt5live.startup。父提交上没有这个模块：用到它的用例在那里本来就该红。"""
    module = sys.modules.get("mt5live.startup")
    if module is None:
        if importlib.util.find_spec("mt5live.startup") is None:
            pytest.fail("mt5live.startup 不存在：T222 未实现")
        module = importlib.import_module("mt5live.startup")
    return module


def is_cold(executor, now) -> bool | None:
    method = getattr(executor, "is_cold", None)
    if method is None:
        pytest.fail("LiveExecutor.is_cold 不存在：T222 未实现")
    return method(now)


# ------------------------------------------------ 独立风控在现场留下的东西

LAUNCHER, WORKER, OUTSIDER, GRANDCHILD = 700_001, 700_002, 700_003, 700_004
CREATED = T(0, 0, 40)                        # 风控启动器和解释器的创建时刻
NOT_READY_HEARTBEATS = {                     # 到期时"很新但不该放行"的风控心跳（评审 R2 的三种）
    "不带本轮字段": dict(cycle=None),        # 等终端、账户取数失败的那种
    "显式为假": dict(cycle=False),           # 断线降级轮
    "旧实例的进程写的": dict(pid=OUTSIDER),   # 带本轮字段，但写它的进程不在登记的风控进程树里
}


def epoch(dt: datetime) -> float:
    return dt.replace(tzinfo=timezone.utc).timestamp()


def o_format(dt: datetime) -> str:
    """部署脚本登记启动时刻的写法（PowerShell 的 o 格式：7 位小数加 Z）。"""
    return dt.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f0Z")


def tree() -> dict:
    """手写的进程表 {pid: (父 pid, 创建时刻)}：风控启动器 LAUNCHER（登记的就是它），
    解释器 WORKER 是它的子进程——风控心跳是解释器写的。"""
    return {LAUNCHER: (1, epoch(CREATED)), WORKER: (LAUNCHER, epoch(CREATED) + 0.5)}


def use_startup_seams(monkeypatch, *, table, mono) -> None:
    """把 mt5live.startup 读进程表、读单调钟的两个接缝换成手写的东西。父提交上没有这个
    模块就什么都不做——那里的主循环用例本来就该红，红在行为上。"""
    if importlib.util.find_spec("mt5live.startup") is None:
        return
    module = startup_module()
    monkeypatch.setattr(module, "process_table", lambda: table)
    monkeypatch.setattr(module, "_mono", mono)


def use_virtual_monotonic_clock(monkeypatch, mono) -> None:
    """只替换单调钟，进程表用真的（真读系统进程表的那几条用例）。"""
    if importlib.util.find_spec("mt5live.startup") is None:
        return
    monkeypatch.setattr(startup_module(), "_mono", mono)


def own_creation_time() -> float:
    """本进程的创建时刻（epoch 秒），不经过被测代码：自己用 GetProcessTimes 读 FILETIME，
    用 datetime 从 1601-01-01 起步换算——不写任何换算常数。只在 Windows 上有意义。"""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
    current = wintypes.HANDLE(-1)                     # GetCurrentProcess() 的伪句柄
    assert kernel.GetProcessTimes(current, ctypes.byref(created), ctypes.byref(exited),
                                  ctypes.byref(system), ctypes.byref(user))
    ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
    moment = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=ticks // 10)
    return moment.timestamp()


def write_registry(live, *, magic=MAGIC, risk_pid=LAUNCHER, sha=SHA, runner_sha=SHA,
                   with_runner=True, with_risk=True, started=CREATED) -> None:
    entries = []
    if with_risk:
        entries.append(dict(pid=risk_pid, kind="risk", magic=None, mode="Demo",
                            started_utc=o_format(started), deployment_sha=sha))
    if with_runner:
        entries.append(dict(pid=os.getpid(), kind="runner", magic=magic, mode="Demo",
                            started_utc=o_format(started), deployment_sha=runner_sha))
    write_json_atomic(os.path.join(str(live), "instances.json"),
                      {"schema_version": 1, "instances": entries})


def risk_beat(live, *, ts, pid=WORKER, cycle=True, checked=None, sha=SHA,
              interval=10.0, alive=True) -> None:
    """风控心跳。cycle=True：成功轮（带本轮字段）；False：降级轮（显式为假）；
    None：等终端、失败轮那种不带本轮字段的心跳。"""
    doc = {"component": "risk", "runner_alive": alive, "ts": iso_utc(ts),
           "interval_s": interval, "pid": pid, "deployment_sha": sha}
    if cycle is True:
        doc["risk_cycle_ok"] = True
        doc["account_checked_utc"] = iso_utc(ts if checked is None else checked)
    elif cycle is False:
        doc["risk_cycle_ok"] = False
    write_json_atomic(os.path.join(str(live), "heartbeat-risk.json"), doc)


def read_json(path):
    if not os.path.exists(str(path)):
        return None
    with open(str(path), encoding="utf-8") as f:
        return json.load(f)


def alert_kinds(live) -> list[str]:
    return [a.kind for a in read_alerts(str(live))]


# ================================================================ 主循环重放的装配

def load_script(name):
    spec = importlib.util.spec_from_file_location(
        f"{name[:-3]}_t222", REPO_ROOT / "scripts" / name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_env(tmp_path, *, magic=MAGIC,
             strategy="mt5quant.strategies.library.buy_hold:BuyHold") -> dict:
    """实跑模式的全部输入：live.toml、risk.toml、sessions.toml、合约快照、网关配置。"""
    data = tmp_path / "data"
    (data / "live").mkdir(parents=True)
    (data / "specs").mkdir(parents=True)
    _write(data / "specs" / "latest.json", json.dumps({
        SYMBOL: {"contract_size": 100.0, "volume_min": 0.01,
                 "volume_step": 0.01, "volume_max": 100.0}}))
    config = _write(tmp_path / "live.toml", f"""
symbol = "{SYMBOL}"
timeframe = "M15"
strategy = "{strategy}"
magic = {magic}
lookback_bars = 30
volume_lots = 0.02
data_root = "{data.as_posix()}"
trigger_delay_s = 5.0
""")
    return dict(home=tmp_path, data=data, live=str(data / "live"), config=config,
                sessions=_write(tmp_path / "sessions.toml", SESSIONS_TOML),
                risk=_write(tmp_path / "risk.toml", RISK_TOML),
                gw=_write(tmp_path / "gw.json", "{}"), magic=magic)


class Terminal:
    """假终端：任何墙钟下，最新已收盘的 M15 bar 恰好是那个墙钟所在网格期望的那一根，
    报价是新的。last 给末根的方向（"up" 阳线、"down" 阴线、"flat" 平盘），也可以是
    一个接收墙钟、返回方向的函数（信号要随时间变的用例）。"""

    def __init__(self, broker, *, last="up"):
        self.broker = broker
        self.last = last

    def refresh(self, wall) -> None:
        last = self.last(wall) if callable(self.last) else self.last
        self.broker.set_bars(SYMBOL, "M15", bars_from_df(
            grid_bars(boundary_open(wall, tf_seconds=TF_S), tf_seconds=TF_S,
                      last=last)))
        self.broker.quote_time = wall


class World:
    """主循环重放的现场：虚拟墙钟和单调钟（sleep 即推进）、假网关、终端、按墙钟时刻
    触发的动作（at）、动作里记下的快照。到 stop_at（墙钟）或 stop_after_s（单调钟，
    从启动算起）用 KeyboardInterrupt 经 main 的正常分支退出——墙钟会被拨动的用例按
    单调钟停。"""

    def __init__(self, *, env, broker, start, stop_at=None, interval=2.0, last="up",
                 stop_after_s=None):
        self.env = env
        self.broker = broker
        self.live = env["live"]
        self.magic = env["magic"]
        self.wall = start
        self.mono = 1000.0
        self.mono0 = self.mono
        self.stop_at = stop_at
        self.stop_after_s = stop_after_s
        self.interval = interval
        self.terminal = Terminal(broker, last=last)
        self.events = []          # [时刻, 动作, 已触发, 参数]
        self.snapshots = []       # snapshot 记下的现场
        self.runners = []         # 主循环建出来的 SignalRunner
        self.gateway = _DownGateway(broker)
        self.terminal.refresh(start)

    def now(self):
        return self.wall

    def mono_fn(self):
        return self.mono

    def at(self, when, action, **kw) -> None:
        self.events.append([when, action, False, kw])

    def sleep(self, seconds) -> None:
        self.wall += timedelta(seconds=seconds)
        self.mono += seconds
        for event in sorted(self.events, key=lambda e: e[0]):
            if not event[2] and event[0] <= self.wall:
                event[2] = True
                event[1](self, **event[3])
        self.terminal.refresh(self.wall)
        if self.stop_after_s is not None:
            if self.mono - self.mono0 >= self.stop_after_s:
                raise KeyboardInterrupt
        elif self.stop_at is not None and self.wall >= self.stop_at:
            raise KeyboardInterrupt

    # ---- 可以挂在 at() 上的动作（按未绑定方法传，调用时收到 world）----

    def snapshot(self, world=None) -> None:
        runner = self.runners[0]
        self.snapshots.append(dict(
            wall=self.wall,
            mono=self.mono,
            last_close=runner._last_close,
            orders=len(self.broker.market_orders),
            heartbeat=read_json(os.path.join(self.live, f"heartbeat-{self.magic}.json")),
            state=read_json(os.path.join(self.live, f"state-{self.magic}.json")),
            alerts=alert_kinds(self.live)))

    def risk_cycle(self, when=None, registry=None, **beat) -> None:
        """独立风控完成一轮：登记在位（registry 是 write_registry 的参数），写一份心跳
        （缺省是成功轮）。"""
        write_registry(self.live, magic=self.magic, **(registry or {}))
        risk_beat(self.live, ts=self.wall if when is None else when, **beat)

    def not_ready_risk(self, kind, **kw) -> None:
        """独立风控只写得出"很新但不该放行"的心跳（NOT_READY_HEARTBEATS 里的一种）。"""
        self.risk_cycle(**NOT_READY_HEARTBEATS[kind], **kw)


def times(first, until, every=50) -> list:
    """从 first 起每 every 秒一个时刻，到 until 之前为止。"""
    out, at = [], first
    while at < until:
        out.append(at)
        at += timedelta(seconds=every)
    return out


def run_runner(monkeypatch, world, env, *, mode="--loop", extra=()):
    """经 scripts/live_runner.py 的真实 main() 跑主循环，直到虚拟墙钟到点。

    四处注入：运行器的时钟（now_utc）、sleep（推进虚拟钟）、心跳写入器的时间戳
    （主循环写心跳时不传时刻，缺省读真实墙钟；让它读同一座虚拟钟）、网关。
    """
    monkeypatch.setenv("LOCALAPPDATA", str(env["home"] / "lockshome"))
    monkeypatch.setenv("MT5_DEPLOYMENT_SHA", SHA)
    mod = load_script("live_runner.py")
    real_runner = mod.SignalRunner
    monkeypatch.setattr(mod, "SignalRunner",
                        lambda *a, **k: world.runners.append(real_runner(*a, **k))
                        or world.runners[-1])
    monkeypatch.setattr(mod, "now_utc", world.now)

    def write(self, **kw):
        return REAL_WRITE(self, now=world.wall, **kw)

    monkeypatch.setattr(mod.HeartbeatWriter, "write", write)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file",
                        staticmethod(lambda p: world.gateway))
    monkeypatch.setattr(mod.time, "sleep", world.sleep)
    return mod.main(["--config", env["config"], mode, "--no-spread-gate",
                     "--risk-config", env["risk"],
                     "--sessions-config", env["sessions"],
                     "--gateway-config", env["gw"],
                     "--poll-interval", str(world.interval)] + list(extra))


def decision_lines(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if "] 决策 " in ln]


# ================================================================ 正向：父提交上必须红

def test_cold_runner_waits_for_risk_and_the_first_grid_is_not_consumed(
        tmp_path, monkeypatch, capsys):
    """【父提交上红】00:00:52 有开仓信号、独立风控尚未就绪；00:01:00 风控完成一轮有效检查。
    等待期间运行器已经写了心跳、零笔订单请求、00:00 的网格点没有被消费；之后同一个网格
    恰好一笔开仓请求；重启运行器之后仍然只有这一笔。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 0, 59), World.snapshot)     # 四个等待轮之后、风控就绪之前
    world.at(T(0, 1, 0), World.risk_cycle)
    rc = run_runner(monkeypatch, world, env)
    out = capsys.readouterr().out
    assert rc == 0

    # ① 等待期间（00:00:52–00:00:58 四轮）。父提交上运行器第一轮就 decide()，这里
    #    _last_close 已经是 00:00——D118 要的就是这一条红。
    first = world.snapshots[0]
    assert first["last_close"] is None, "00:00 的网格点在风控就绪之前就被消费了"
    assert first["orders"] == 0                                   # 零笔订单请求
    hb = first["heartbeat"]
    assert hb["runner_alive"] is True and hb["pid"] == os.getpid()
    assert hb["last_decision"] is None and hb["last_error"] is None
    assert first["state"]["last_decision_id"] is None
    assert first["alerts"] == []                                  # 没有 RISK_HEALTH / RISK_REJECT

    # ② 就绪的那一轮（00:01:00）按当时的网格和报价决策：同一个网格恰好一笔开仓请求
    decisions = decision_lines(out)
    assert len(decisions) == 1, decisions
    assert f"决策 {GRID00}：" in decisions[0]
    assert decisions[0].startswith("[2026-11-30T00:01:00] ")
    assert len(broker.market_orders) == 1
    assert broker.market_orders[0]["comment"] == decision_comment(GRID00)
    assert len(broker.positions()) == 1
    assert out.count(WAIT_BEGIN) == 1 and out.count(WAIT_RELEASED) == 1
    assert WAIT_EXPIRED not in out
    assert out.count("loop_completed") >= 5                       # 等待轮也完整收尾
    assert alert_kinds(world.live) == []

    # ③ 重启运行器之后仍然只有这一笔（已有仓位：不是冷启动，不等待；同一网格是重复决策）
    again = World(env=env, broker=broker, start=T(0, 2, 0), stop_at=T(0, 4, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=again.mono_fn)
    assert run_runner(monkeypatch, again, env) == 0
    out_again = capsys.readouterr().out
    assert WAIT_BEGIN not in out_again
    assert len(broker.market_orders) == 1 and len(broker.positions()) == 1
    assert len(decision_lines(out_again)) == 1
    assert "执行 duplicate" in out_again
    assert alert_kinds(world.live) == []


def test_cold_runner_gives_up_after_60s_and_takes_the_old_path_once(
        tmp_path, monkeypatch, capsys):
    """【父提交上红】独立风控一直没起来（没有心跳）：启动后满 60 秒（单调钟）到期，
    那一轮照旧决策、被风控闸门按原来的路径拒掉、留告警、只消费一次；没有订单；
    之后的轮次不再决策。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 1, 51), World.snapshot)     # 59 秒：还在等
    world.at(T(0, 1, 53), World.snapshot)     # 61 秒：到期的那一轮已经走完
    world.at(T(0, 2, 30), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    before, after, later = world.snapshots
    assert before["last_close"] is None and before["orders"] == 0
    assert before["alerts"] == [] and before["heartbeat"]["last_error"] is None
    # 到期那一轮（00:01:52）：和改动之前的第一轮一样
    decisions = decision_lines(out)
    assert len(decisions) == 1, decisions
    assert f"决策 {GRID00}：" in decisions[0]
    assert decisions[0].startswith("[2026-11-30T00:01:52] ")
    assert after["last_close"] == T(0, 0, 0) and after["orders"] == 0
    assert after["alerts"].count("RISK_HEALTH") == 1
    assert after["alerts"].count("RISK_REJECT") == 1
    assert "risk_health" in after["heartbeat"]["last_error"]
    assert later["orders"] == 0 and later["alerts"] == after["alerts"]
    assert broker.market_orders == [] and broker.positions() == []
    assert out.count(WAIT_BEGIN) == 1 and out.count(WAIT_EXPIRED) == 1
    assert WAIT_RELEASED not in out
    expiry = next(ln for ln in out.splitlines() if WAIT_EXPIRED in ln)
    assert expiry.startswith("[2026-11-30T00:01:52] ")
    assert "执行 risk_rejected" in out


def test_degraded_risk_heartbeats_do_not_release_the_wait(
        tmp_path, monkeypatch, capsys):
    """【父提交上红；后半段【3303b29 上红】（评审 R2）】风控进程活着、心跳一直很新，但都是
    不带"本轮已完成"字段的心跳：60 秒内不放行；到期之后也不再等，可开仓腿照旧被风控闸门
    拒（RISK_HEALTH、RISK_REJECT 各一条），只消费一次，零订单。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    for at in (T(0, 0, 54), T(0, 1, 4), T(0, 1, 14), T(0, 1, 24), T(0, 1, 34),
               T(0, 1, 44), T(0, 2, 4), T(0, 2, 54)):
        world.at(at, World.risk_cycle, cycle=None)
    world.at(T(0, 1, 51), World.snapshot)
    world.at(T(0, 1, 53), World.snapshot)
    world.at(T(0, 2, 30), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    before, after, later = world.snapshots
    assert before["last_close"] is None and before["orders"] == 0
    assert before["alerts"] == []
    assert after["last_close"] == T(0, 0, 0) and after["orders"] == 0
    assert after["alerts"].count("RISK_HEALTH") == 1
    assert after["alerts"].count("RISK_REJECT") == 1
    assert "risk_health" in after["heartbeat"]["last_error"]
    assert later["orders"] == 0 and later["alerts"] == after["alerts"]
    assert broker.market_orders == [] and broker.positions() == []
    decisions = decision_lines(out)
    assert len(decisions) == 1 and decisions[0].startswith("[2026-11-30T00:01:52] ")
    assert "执行 risk_rejected" in out
    assert out.count(WAIT_EXPIRED) == 1 and WAIT_RELEASED not in out


def test_degraded_risk_heartbeats_until_the_first_good_cycle_releases(
        tmp_path, monkeypatch, capsys):
    """【父提交上红】00:00:54 一份不带本轮字段的心跳、00:01:00 一份显式为假的，都不放行；
    00:01:04 的成功轮才放行：那一轮决策，之前零请求。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 0, 54), World.risk_cycle, cycle=None)
    world.at(T(0, 1, 0), World.risk_cycle, cycle=False)
    world.at(T(0, 1, 2), World.snapshot)
    world.at(T(0, 1, 4), World.risk_cycle)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert world.snapshots[0]["last_close"] is None
    assert world.snapshots[0]["orders"] == 0
    decisions = decision_lines(out)
    assert len(decisions) == 1 and decisions[0].startswith("[2026-11-30T00:01:04] ")
    assert len(broker.market_orders) == 1
    assert out.count(WAIT_RELEASED) == 1 and WAIT_EXPIRED not in out


def test_old_instance_heartbeats_do_not_release_the_wait(tmp_path, monkeypatch, capsys):
    """【父提交上红；后半段【3303b29 上红】（评审 R2）】心跳很新、带本轮字段，但写它的进程
    不属于登记里风控那一项的进程树（上一个实例留下的风控进程）：不放行；到期之后开仓腿
    照旧被拒，只消费一次，零订单。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    old_instance = {**tree(), OUTSIDER: (1, epoch(CREATED) - 600)}
    use_startup_seams(monkeypatch, table=old_instance, mono=world.mono_fn)
    for at in (T(0, 0, 54), T(0, 1, 44), T(0, 1, 54), T(0, 2, 44)):
        world.at(at, World.risk_cycle, pid=OUTSIDER)
    world.at(T(0, 1, 51), World.snapshot)
    world.at(T(0, 1, 53), World.snapshot)
    world.at(T(0, 2, 30), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    before, after, later = world.snapshots
    assert before["last_close"] is None and before["orders"] == 0
    assert after["last_close"] == T(0, 0, 0) and after["orders"] == 0
    assert after["alerts"].count("RISK_HEALTH") == 1
    assert after["alerts"].count("RISK_REJECT") == 1
    assert "进程树" in after["heartbeat"]["last_error"]
    assert later["orders"] == 0 and later["alerts"] == after["alerts"]
    assert broker.positions() == []
    decisions = decision_lines(out)
    assert len(decisions) == 1 and decisions[0].startswith("[2026-11-30T00:01:52] ")
    assert "执行 risk_rejected" in out
    assert out.count(WAIT_EXPIRED) == 1 and WAIT_RELEASED not in out


@pytest.mark.parametrize("kind", list(NOT_READY_HEARTBEATS))
def test_after_expiry_opens_stay_rejected_until_risk_is_really_ready(
        tmp_path, monkeypatch, capsys, kind):
    """【3303b29 上红】（评审 R2）到期时风控只有"很新但不该放行"的心跳（三种各一）：到期
    那一轮的开仓被拒、留 RISK_HEALTH 和 RISK_REJECT、只消费一次、零订单。之后风控真的
    就绪了（00:05:00 完成一轮）：下一个网格（00:15）的开仓放行，没有新的告警；再往后
    风控又只剩降级心跳时，00:30 的反手（平多、开空）照旧过闸门——闸门只看存活和时间，
    附加的要求在就绪那一刻摘掉，不是永久锁死。"""
    env = make_env(tmp_path, strategy="tests.fakes_live:ClosingSignal")
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 31, 0), interval=15,
                  last=lambda wall: "down" if wall >= T(0, 30) else "up")
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 1, 40), World.snapshot)                 # 到期之前（45 秒）
    for at in times(T(0, 0, 54), T(0, 5, 0)):             # 到期前后：不该放行的心跳每 50 秒一份
        world.at(at, World.not_ready_risk, kind=kind)
    for at in times(T(0, 5, 0), T(0, 15, 0)):             # 之后风控真的每 50 秒完成一轮
        world.at(at, World.risk_cycle)
    for at in times(T(0, 15, 30), T(0, 30, 0)):           # 再往后又只剩不该放行的心跳
        world.at(at, World.not_ready_risk, kind=kind)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert world.snapshots[0]["last_close"] is None and world.snapshots[0]["orders"] == 0
    assert world.snapshots[0]["alerts"] == []
    decisions = decision_lines(out)
    assert [ln[:21] for ln in decisions] == [
        "[2026-11-30T00:01:52]", "[2026-11-30T00:15:07]", "[2026-11-30T00:30:07]"], decisions
    assert [re.search(r"signal=(-?\d+)", ln)[1] for ln in decisions] == ["1", "1", "-1"]
    # 订单：到期那一轮零笔；放行后 00:15 开多一笔；稳态下 00:30 反手的开仓腿一笔
    assert [(o["side"], o["comment"]) for o in broker.market_orders] == [
        ("buy", decision_comment(GRID15)), ("sell", decision_comment(GRID30))]
    assert len(broker.close_calls) == 1 and broker.positions()[0].side == "sell"
    assert alert_kinds(world.live) == ["RISK_HEALTH", "RISK_REJECT"]     # 只有到期那一轮留下的
    assert out.count(WAIT_BEGIN) == 1 and out.count(WAIT_EXPIRED) == 1
    assert out.count(WAIT_RELEASED) == 1
    released = next(ln for ln in out.splitlines() if WAIT_RELEASED in ln)
    assert released.startswith("[2026-11-30T00:05:07] ") and "到期之后" in released
    assert out.index(WAIT_EXPIRED) < out.index(WAIT_RELEASED)


def test_rejections_while_risk_is_unready_never_count_as_broker_rejections(
        tmp_path, monkeypatch, capsys):
    """【3303b29 上红】（裁决 A2）独立风控一直没就绪：到期之后每个需要开仓的新决策都被拒
    （这里连着 5 个网格点），每个网格点各一条 RISK_HEALTH、一条 RISK_REJECT。这种拒单是
    发送前的闸门拒绝，不增加券商拒单计数：5 次之后也没有 ORDER_REJECTED、没有写
    pause-<magic>.json（券商连拒 3 次才写），运行器不暂停——值守的人不能等自动暂停才处置。
    条件成立之后（01:05:00 风控真的完成一轮）从下一次有效决策继续：01:15 的网格开仓成交，
    已消费的网格不补。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(1, 17, 0), interval=15)
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    for at in times(T(0, 0, 54), T(1, 5, 0)):          # 一个多小时：心跳一直很新，一直不该放行
        world.at(at, World.not_ready_risk, kind="不带本轮字段")
    for at in times(T(1, 5, 0), T(1, 16, 0)):
        world.at(at, World.risk_cycle)
    world.at(T(1, 4, 0), World.snapshot)                # 第 5 次被拒之后、风控就绪之前
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    pause = os.path.join(world.live, f"pause-{MAGIC}.json")
    stuck = world.snapshots[0]
    assert stuck["orders"] == 0
    assert stuck["alerts"] == ["RISK_HEALTH", "RISK_REJECT"] * 5   # 00:00、00:15、00:30、00:45、01:00
    assert not os.path.exists(pause)
    decisions = decision_lines(out)
    assert [ln[:21] for ln in decisions] == [
        "[2026-11-30T00:01:52]", "[2026-11-30T00:15:07]", "[2026-11-30T00:30:07]",
        "[2026-11-30T00:45:07]", "[2026-11-30T01:00:07]", "[2026-11-30T01:15:07]"], decisions
    assert alert_kinds(world.live) == ["RISK_HEALTH", "RISK_REJECT"] * 5   # 没有 ORDER_REJECTED
    assert not os.path.exists(pause)
    assert [o["comment"] for o in broker.market_orders] == [
        decision_comment(f"{SYMBOL}|M15|2026-11-30T01:15:00")]
    assert len(broker.positions()) == 1
    assert out.count(WAIT_RELEASED) == 1
    released = next(ln for ln in out.splitlines() if WAIT_RELEASED in ln)
    assert released.startswith("[2026-11-30T01:05:07] ")


def test_wait_that_crosses_a_grid_boundary_decides_the_current_grid(
        tmp_path, monkeypatch, capsys):
    """【父提交上红】00:14:52 启动时 00:00 的网格点到期（有开仓信号），等到 00:15:04 风控
    才就绪：决策的是 00:15 这个网格（第一轮是 00:15:06，已过 5 秒的触发延迟），00:00 的
    不追补。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 14, 52), stop_at=T(0, 17, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 15, 3), World.snapshot)
    world.at(T(0, 15, 4), World.risk_cycle)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert world.snapshots[0]["last_close"] is None
    decisions = decision_lines(out)
    assert len(decisions) == 1, decisions
    assert f"决策 {GRID15}：" in decisions[0] and GRID00 not in out
    assert decisions[0].startswith("[2026-11-30T00:15:06] ")
    assert len(broker.market_orders) == 1
    assert broker.market_orders[0]["comment"] == decision_comment(GRID15)


def test_flatten_command_is_consumed_while_waiting(tmp_path, monkeypatch, capsys):
    """【父提交上红】等待期间（00:00:54）来了全平指令：执行器照常消费、写完成确认；
    网格点仍然没有被消费；风控就绪后照常开仓。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    live = world.live

    def flatten(world):
        write_flatten(live, reason="drill", now=world.wall)

    def archive(world):                      # 风控进程核对确认之后归档指令
        os.remove(flatten_path(live))

    world.at(T(0, 0, 54), flatten)
    world.at(T(0, 0, 58), archive)
    world.at(T(0, 0, 59), World.snapshot)
    world.at(T(0, 1, 0), World.risk_cycle)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    first = world.snapshots[0]
    assert first["last_close"] is None, "全平指令在途时也不消费网格点"
    assert read_json(ack_path(live, MAGIC))["closed"] == 0
    assert first["orders"] == 0 and first["heartbeat"]["last_error"] is None
    assert "执行 flatten：" in out
    assert len(broker.market_orders) == 1 and len(broker.positions()) == 1
    assert out.count(WAIT_RELEASED) == 1


def test_paper_runner_waits_too_and_opens_in_the_paper_book(tmp_path, monkeypatch, capsys):
    """【父提交上红】纸面模式（PaperSoak）：冷启动看纸面账户（零持仓），同样等风控完成
    一轮；PaperSoak 的登记里 SHA 是空的，不要求 SHA。就绪后成交落在影子账本，
    真实下单通道一次都没被调用。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 0, 59), World.snapshot)

    def paper_risk_cycle(world):
        write_registry(world.live, magic=world.magic, sha="", runner_sha="")
        risk_beat(world.live, ts=world.wall, sha="")

    world.at(T(0, 1, 0), paper_risk_cycle)
    assert run_runner(monkeypatch, world, env, extra=["--paper"]) == 0
    out = capsys.readouterr().out
    assert world.snapshots[0]["last_close"] is None
    book = read_json(os.path.join(world.live, "paper", f"state-{MAGIC}.json"))
    assert len(book["positions"]) == 1
    assert broker.market_orders == [] and broker.positions() == []
    assert out.count(WAIT_RELEASED) == 1
    assert "执行 open" in out


# ================================================================ 反向回归：改前改后都绿

def test_a_runner_with_a_position_does_not_wait_and_closes_at_once(
        tmp_path, monkeypatch, capsys):
    """【改前改后都绿】账户上已有本 magic 的仓位：不是冷启动，不等待；信号平仓时第一轮
    就平（平仓腿不过风控闸门），风控没有起来也一样。"""
    env = make_env(tmp_path, strategy="tests.fakes_live:ClosingSignal")
    broker = FakeBroker(SYMBOL)
    broker.seed_position(magic=MAGIC, volume=0.02)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 1, 0),
                  last="flat")
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 0, 59), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert WAIT_BEGIN not in out
    first = world.snapshots[0]
    assert first["last_close"] == T(0, 0, 0)
    assert broker.positions() == [] and len(broker.close_calls) == 1
    assert "执行 close" in out


def test_a_runner_with_a_position_does_not_wait_and_flattens_as_usual(
        tmp_path, monkeypatch, capsys):
    """【改前改后都绿】（评审 S5；裁决第 4 条点名的"已有仓位的……全平"）账户上已有本 magic
    的仓位：不是冷启动，不等待；全平指令第一轮就被消费（平仓腿不过风控闸门），写完成确认，
    风控没有起来也一样。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    broker.seed_position(magic=MAGIC, volume=0.02)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 1, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    write_flatten(world.live, reason="drill", now=T(0, 0, 50))      # 启动时就有全平指令
    world.at(T(0, 0, 59), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert WAIT_BEGIN not in out
    first = world.snapshots[0]
    assert first["orders"] == 0 and first["alerts"] == []
    assert first["heartbeat"]["last_error"] is None
    assert broker.positions() == [] and len(broker.close_calls) == 1
    assert read_json(ack_path(world.live, MAGIC))["closed"] == 1
    assert "执行 flatten：" in out


@pytest.mark.parametrize("jump", [timedelta(hours=1), timedelta(minutes=-30)],
                         ids=["往前拨一小时", "往回拨半小时"])
def test_the_limit_runs_on_the_monotonic_clock_even_if_the_wall_clock_jumps(
        tmp_path, monkeypatch, capsys, jump):
    """【改前改后都绿】（评审 S1）等待期间把墙钟拨动、单调钟不动：到期仍在单调钟满 60 秒的
    那一轮——它前面恰好 30 个等待轮，到期那一行的时刻是拨动之后的墙钟。上限要是按墙钟算，
    往前拨会在拨动后的下一轮立刻到期，往回拨会一直等下去。"""

    def jump_wall_clock(world):
        world.wall += jump

    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_after_s=200)
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 1, 0), jump_wall_clock)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    expiry_at = next(i for i, ln in enumerate(lines) if WAIT_EXPIRED in ln)
    assert lines[expiry_at].startswith(f"[{(T(0, 1, 52) + jump).isoformat()}] ")
    assert sum(1 for ln in lines[:expiry_at] if "loop_completed" in ln) == 30
    assert out.count(WAIT_EXPIRED) == 1 and broker.market_orders == []


def test_a_runner_with_a_pending_order_does_not_wait(tmp_path, monkeypatch, capsys):
    """【改前改后都绿】账户上已有本 magic 的挂单：不是冷启动，不等待；开仓腿照旧被
    没起来的风控闸门拒掉（原来的路径）。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    broker.seed_pending(magic=MAGIC)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 1, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 0, 59), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert WAIT_BEGIN not in out
    assert world.snapshots[0]["last_close"] == T(0, 0, 0)
    assert broker.market_orders == []


def test_a_runner_with_an_unsettled_execution_does_not_wait(tmp_path, monkeypatch, capsys):
    """【改前改后都绿】执行日志里有一条没有终态的 pending：按恢复路径走，不等待——
    第一轮就 decide()；开仓腿被未决项挡住（原来的防线），没有订单。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 1, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    _write(env["data"] / "live" / f"execution-journal-{MAGIC}.jsonl",
           json.dumps(journal_row()) + "\n")
    world.at(T(0, 0, 59), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert WAIT_BEGIN not in out
    assert world.snapshots[0]["last_close"] == T(0, 0, 0)
    assert broker.market_orders == []
    assert "EXECUTION_UNKNOWN" in alert_kinds(world.live)


def test_a_settled_execution_journal_is_still_a_cold_start(tmp_path, monkeypatch, capsys):
    """【父提交上红】执行日志里只有已经有终态的决策（上一次运行被拒的那一笔）：
    没有待恢复的未决项，仍是冷启动——照样等风控。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    _write(env["data"] / "live" / f"execution-journal-{MAGIC}.jsonl",
           "".join(json.dumps(row) + "\n" for row in (journal_row(), journal_row("rejected"))))
    world.at(T(0, 0, 59), World.snapshot)
    world.at(T(0, 1, 0), World.risk_cycle)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert world.snapshots[0]["last_close"] is None
    assert out.count(WAIT_RELEASED) == 1
    # 同一网格已有终态 rejected：不重投（journal 幂等），零订单
    assert decision_lines(out)[0].startswith("[2026-11-30T00:01:00] ")
    assert broker.market_orders == [] and "执行 duplicate" in out


def test_once_mode_is_unchanged(tmp_path, monkeypatch, capsys):
    """【改前改后都绿】--once 不是常驻运行器：不做启动等待，单轮照旧评估到期网格。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 5, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    assert run_runner(monkeypatch, world, env, mode="--once") == 0
    out = capsys.readouterr().out
    assert WAIT_BEGIN not in out
    assert world.runners[0]._last_close == T(0, 0, 0)


# ================================================================ 放行条件（纯函数）

def ready_scene(live, *, started=T(0, 0, 52), now=T(0, 1, 0)) -> dict:
    write_registry(live, magic=MAGIC)
    risk_beat(live, ts=now)
    return dict(live_dir=str(live), magic=MAGIC, started_at=started, now=now,
                processes=lambda: tree())


def drop_heartbeat(scene):
    os.remove(os.path.join(scene["live_dir"], "heartbeat-risk.json"))


def corrupt_heartbeat(scene):
    (Path(scene["live_dir"]) / "heartbeat-risk.json").write_text("{ not json", encoding="utf-8")


def stale_heartbeat(scene):
    risk_beat(scene["live_dir"], ts=scene["now"] - timedelta(seconds=121))


def future_heartbeat(scene):
    risk_beat(scene["live_dir"], ts=scene["now"] + timedelta(seconds=1))


def stopped_heartbeat(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], alive=False)


def no_cycle_fields(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], cycle=None)


def false_cycle_field(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], cycle=False)


def string_cycle_field(scene):
    path = os.path.join(scene["live_dir"], "heartbeat-risk.json")
    doc = read_json(path)
    doc["risk_cycle_ok"] = "true"
    write_json_atomic(path, doc)


def missing_checked_time(scene):
    path = os.path.join(scene["live_dir"], "heartbeat-risk.json")
    doc = read_json(path)
    del doc["account_checked_utc"]
    write_json_atomic(path, doc)


def unparsable_checked_time(scene):
    path = os.path.join(scene["live_dir"], "heartbeat-risk.json")
    doc = read_json(path)
    doc["account_checked_utc"] = "yesterday"
    write_json_atomic(path, doc)


def checked_3s_before_start(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], checked=scene["started_at"] - timedelta(seconds=3))


def checked_2s_before_start(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], checked=scene["started_at"] - timedelta(seconds=2))


def drop_registry(scene):
    os.remove(os.path.join(scene["live_dir"], "instances.json"))


def corrupt_registry(scene):
    (Path(scene["live_dir"]) / "instances.json").write_text("[1, 2", encoding="utf-8")


def registry_without_risk(scene):
    write_registry(scene["live_dir"], with_risk=False)


def registry_without_runner(scene):
    write_registry(scene["live_dir"], with_runner=False)


def heartbeat_sha_mismatch(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], sha="d" * 40)


def runner_sha_mismatch(scene):
    write_registry(scene["live_dir"], runner_sha="d" * 40)


def paper_registry_without_sha(scene):
    """PaperSoak：登记里 SHA 是空的——心跳里的 SHA 不要求。"""
    write_registry(scene["live_dir"], sha="", runner_sha="")


def heartbeat_pid_outside_tree(scene):
    risk_beat(scene["live_dir"], ts=scene["now"], pid=OUTSIDER)


def heartbeat_pid_missing(scene):
    path = os.path.join(scene["live_dir"], "heartbeat-risk.json")
    doc = read_json(path)
    del doc["pid"]
    write_json_atomic(path, doc)


def heartbeat_pid_not_a_number(scene):
    path = os.path.join(scene["live_dir"], "heartbeat-risk.json")
    doc = read_json(path)
    doc["pid"] = str(WORKER)
    write_json_atomic(path, doc)


def process_table_unavailable(scene):
    scene["processes"] = lambda: None


def launcher_gone(scene):
    scene["processes"] = lambda: {WORKER: (LAUNCHER, epoch(CREATED) + 0.5)}


def launcher_pid_reused(scene):
    scene["processes"] = lambda: {LAUNCHER: (1, epoch(CREATED) + 3600),
                                  WORKER: (LAUNCHER, epoch(CREATED) + 3600.5)}


def old_worker_linked_to_a_reused_launcher_pid(scene):
    """启动器的 PID 是复用来的：早于它创建、却记着它是父进程的那个进程不在它的树里。"""
    table = {**tree(), OUTSIDER: (LAUNCHER, epoch(CREATED) - 600)}
    scene["processes"] = lambda: table
    risk_beat(scene["live_dir"], ts=scene["now"], pid=OUTSIDER)


READINESS_CASES = [
    ("全部成立", lambda scene: None, True, ""),
    ("风控心跳缺失", drop_heartbeat, False, "风控心跳 missing"),
    ("风控心跳读不出", corrupt_heartbeat, False, "风控心跳 unreadable"),
    ("风控心跳过期", stale_heartbeat, False, "风控心跳 timeout"),
    ("风控心跳来自未来", future_heartbeat, False, "风控心跳 future"),
    ("风控自报停止", stopped_heartbeat, False, "风控心跳 runner_stopped"),
    ("心跳不带本轮字段", no_cycle_fields, False, "本轮未完成账户检查"),
    ("本轮字段显式为假", false_cycle_field, False, "本轮未完成账户检查"),
    ("本轮字段是字符串", string_cycle_field, False, "本轮未完成账户检查"),
    ("缺账户检查时刻", missing_checked_time, False, "本轮未完成账户检查"),
    ("账户检查时刻读不出", unparsable_checked_time, False, "本轮未完成账户检查"),
    ("账户检查早于启动 3 秒", checked_3s_before_start, False, "早于本运行器启动"),
    ("账户检查早于启动恰好 2 秒（容差内）", checked_2s_before_start, True, ""),
    ("登记缺失", drop_registry, False, "登记读不到"),
    ("登记损坏", corrupt_registry, False, "登记读不到"),
    ("登记里没有风控项", registry_without_risk, False, "登记里没有风控项"),
    ("心跳的 SHA 和登记不一致", heartbeat_sha_mismatch, False, "SHA"),
    ("本运行器登记项的 SHA 不一致", runner_sha_mismatch, False, "SHA"),
    ("登记里没有本运行器的项", registry_without_runner, False, "SHA"),
    ("PaperSoak 登记 SHA 为空：不要求", paper_registry_without_sha, True, ""),
    ("写心跳的 pid 不在登记的风控进程树里", heartbeat_pid_outside_tree, False, "进程树"),
    ("心跳没有 pid", heartbeat_pid_missing, False, "pid"),
    ("心跳的 pid 不是整数", heartbeat_pid_not_a_number, False, "pid"),
    ("进程表读不出", process_table_unavailable, False, "进程表读不出"),
    ("登记的启动器已不在", launcher_gone, False, "启动器"),
    ("启动器的 PID 已被复用", launcher_pid_reused, False, "启动"),
    ("PID 复用留下的旧父链接不算子进程", old_worker_linked_to_a_reused_launcher_pid, False, "进程树"),
]


@pytest.mark.parametrize("name, mutate, ok, reason", READINESS_CASES,
                         ids=[case[0] for case in READINESS_CASES])
def test_risk_ready_requires_every_condition(tmp_path, name, mutate, ok, reason):
    """【父提交上红】放行条件逐条：四条全部成立才放行，缺哪一条都说出是哪一条。"""
    scene = ready_scene(tmp_path)
    mutate(scene)
    verdict = startup_module().risk_ready(**scene)
    assert verdict.ok is ok, f"{name}：{verdict.reason}"
    assert (verdict.reason == "ready") is ok
    assert reason in verdict.reason, f"{name}：{verdict.reason}"
    if ok:
        assert verdict.account_checked_utc and verdict.pid == WORKER
        assert verdict.pid == WORKER


def test_risk_ready_accepts_the_launcher_itself_and_deep_descendants(tmp_path):
    """【父提交上红】进程树：启动器自己、子进程、孙进程都算；写心跳的是哪一个都行。"""
    startup = startup_module()
    scene = ready_scene(tmp_path)
    base = epoch(CREATED)
    for pid in (LAUNCHER, WORKER, GRANDCHILD):
        table = {**tree(), GRANDCHILD: (WORKER, base + 0.75)}
        scene["processes"] = lambda table=table: table
        risk_beat(tmp_path, ts=scene["now"], pid=pid)
        verdict = startup.risk_ready(**scene)
        assert verdict.ok, (pid, verdict.reason)
        assert verdict.pid == pid


def test_pid_in_tree_is_a_pure_function_of_the_table():
    """【父提交上红】pid_in_tree 只看给它的表：启动器和它的子孙算，别人不算；子进程的
    创建时刻早于父进程的链接是 PID 复用留下的旧链接，不算；登记的启动时刻和启动器的
    创建时刻对不上（超过 1 秒）就是 PID 上已经是别的进程。"""
    startup = startup_module()
    base = epoch(CREATED)
    table = {LAUNCHER: (1, base), WORKER: (LAUNCHER, base + 0.5),
             GRANDCHILD: (WORKER, base + 0.75), OUTSIDER: (LAUNCHER, base - 600),
             700_005: (1, None)}
    started = CREATED.replace(tzinfo=timezone.utc)
    inside = lambda root_pid, root_started, pid: startup.pid_in_tree(  # noqa: E731
        table, root=root_pid, root_started=root_started, pid=pid)
    assert inside(LAUNCHER, started, GRANDCHILD) is True
    assert inside(LAUNCHER, started, WORKER) is True
    assert inside(LAUNCHER, started, LAUNCHER) is True
    assert inside(LAUNCHER, started, OUTSIDER) is False
    assert inside(LAUNCHER, started, 700_005) is False
    assert inside(LAUNCHER, started, 1) is False                 # 启动器的父进程不是它的子孙
    assert inside(LAUNCHER, started + timedelta(seconds=1.5), WORKER) is False
    assert inside(LAUNCHER, started + timedelta(seconds=0.9), WORKER) is True
    assert inside(LAUNCHER, started - timedelta(seconds=0.9), WORKER) is True
    # 登记的不是启动器（创建时刻和登记的启动时刻对不上）：PID 上已是别的进程
    assert inside(WORKER, started + timedelta(seconds=2), WORKER) is False
    assert startup.pid_in_tree({WORKER: (LAUNCHER, base + 0.5)}, root=LAUNCHER,
                               root_started=started, pid=WORKER) is False   # 启动器不在表里
    assert startup.pid_in_tree({}, root=LAUNCHER, root_started=started, pid=LAUNCHER) is False
    assert startup.pid_in_tree({LAUNCHER: (1, None), WORKER: (LAUNCHER, base + 0.5)},
                               root=LAUNCHER, root_started=started, pid=WORKER) is False


def test_start_time_tolerance_is_the_supervisor_s_log_age_tolerance():
    """【父提交上红】"不早于本运行器启动时刻"的 2 秒容差和 live_supervisor.LOG_AGE_TOLERANCE_S
    是同一个口径；等待上限是 60 秒。"""
    startup = startup_module()
    spec = importlib.util.spec_from_file_location(
        "t222_live_supervisor", REPO_ROOT / "scripts" / "live_supervisor.py")
    supervisor = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = supervisor          # 它的 dataclass 要在自己的模块里找名字
    spec.loader.exec_module(supervisor)
    assert startup.STARTUP_TIME_TOLERANCE_S == supervisor.LOG_AGE_TOLERANCE_S == 2.0
    assert startup.STARTUP_WAIT_LIMIT_S == 60.0


# ================================================================ 等待的状态机

class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def wait_in(live, clock) -> tuple:
    logs = []
    wait = startup_module().StartupWait(live_dir=str(live), magic=MAGIC,
                                        started_at=T(0, 0, 52), limit_s=60.0, mono=clock,
                                        processes=lambda: tree())
    return wait, logs


def test_wait_logs_begin_release_and_expiry_once_each(tmp_path):
    """【父提交上红】等待开始、放行、到期各一行，各只记一次；单调钟计 60 秒；
    放行之后不再等，也不再读风控心跳。"""
    live = tmp_path / "live"
    live.mkdir()
    clock = Clock()
    wait, logs = wait_in(live, clock)                 # t0 = 1000
    assert wait.blocking(T(0, 0, 52), logs.append) is True
    assert len(logs) == 1 and WAIT_BEGIN in logs[0]
    assert f"magic={MAGIC}" in logs[0] and "60" in logs[0]
    clock.t = 1059.0
    assert wait.blocking(T(0, 1, 51), logs.append) is True and len(logs) == 1
    ready_scene(live)                                 # 风控完成一轮有效检查
    clock.t = 1060.0
    assert wait.blocking(T(0, 1, 52), logs.append) is False
    assert len(logs) == 2 and WAIT_RELEASED in logs[1]
    assert iso_utc(T(0, 1, 0)) in logs[1] and f"pid={WORKER}" in logs[1]
    drop_heartbeat(dict(live_dir=str(live)))
    clock.t = 5000.0
    assert wait.blocking(T(0, 3, 0), logs.append) is False
    assert wait.blocking(T(0, 5, 0), logs.append) is False and len(logs) == 2

    # 一直未就绪：恰好 60 秒到期。到期之后不再等（blocking 一直是 False），但对独立风控的
    # 要求还在（评审 R2）：挂在闸门上的附加判活 gate_requirement 说出没就绪的原因。
    empty = tmp_path / "empty"
    empty.mkdir()
    clock = Clock()
    wait, logs = wait_in(empty, clock)
    assert wait.blocking(T(0, 0, 52), logs.append) is True and len(logs) == 1
    assert wait.gate_requirement(T(0, 0, 52)) is None            # 还没到期：不拦
    clock.t = 1059.999
    assert wait.blocking(T(0, 1, 51) + timedelta(milliseconds=999), logs.append) is True
    assert len(logs) == 1
    assert wait.gate_requirement(T(0, 1, 51)) is None            # 没到期就不拦：等待期间根本不决策
    clock.t = 1060.0
    assert wait.blocking(T(0, 1, 52), logs.append) is False
    assert len(logs) == 2 and WAIT_EXPIRED in logs[1]
    assert "风控心跳 missing" in logs[1] and "60" in logs[1]
    assert wait.gate_requirement(T(0, 1, 52)) == "风控心跳 missing"
    clock.t = 9000.0
    assert wait.blocking(T(0, 3, 0), logs.append) is False and len(logs) == 2
    # 到期之后风控才真的就绪：下一轮记一行"冷启动等待结束"，此后附加判活不再拦
    ready_scene(empty, now=T(0, 5, 0))
    assert wait.blocking(T(0, 5, 0), logs.append) is False
    assert len(logs) == 3 and WAIT_RELEASED in logs[2] and "到期之后" in logs[2]
    assert wait.gate_requirement(T(0, 5, 0)) is None
    risk_beat(empty, ts=T(0, 7, 0), cycle=None)            # 稳态：只剩降级心跳，闸门只看存活和时间
    assert wait.blocking(T(0, 7, 0), logs.append) is False and len(logs) == 3
    assert wait.gate_requirement(T(0, 7, 0)) is None


def test_wait_start_line_is_written_even_when_risk_is_already_ready(tmp_path):
    """【父提交上红】第一轮就放行：等待开始和放行两行都在，顺序是先开始后放行。"""
    live = tmp_path / "live"
    live.mkdir()
    ready_scene(live)
    wait, logs = wait_in(live, Clock())
    assert wait.blocking(T(0, 1, 0), logs.append) is False
    assert len(logs) == 2 and WAIT_BEGIN in logs[0] and WAIT_RELEASED in logs[1]


# ================================================================ 冷启动的判定

def executor_for(broker, live) -> LiveExecutor:
    return LiveExecutor(
        ExecutionAdapter(broker, broker, broker, symbol=SYMBOL, magic=MAGIC),
        symbol=SYMBOL, magic=MAGIC, live_dir=str(live), rules=ExitRules())


def journal_row(status="pending") -> dict:
    return {"ts": iso_utc(T(0, 0, 50)), "decision_id": GRID00,
            "request_uuid": "a" * 32, "action": "open", "symbol": SYMBOL,
            "side": "buy", "volume": 0.02, "comment": decision_comment(GRID00),
            "status": status}


def write_journal(live, *rows) -> None:
    _write(Path(live) / f"execution-journal-{MAGIC}.jsonl",
           "".join(json.dumps(row) + "\n" for row in rows))


def test_is_cold_is_true_when_flat_and_settled(tmp_path):
    """【父提交上红】冷启动：零持仓、零挂单、执行日志没有待恢复的未决项（没有日志，
    或日志里的决策都已有终态）。"""
    broker = FakeBroker(SYMBOL)
    assert is_cold(executor_for(broker, tmp_path), T(0, 0, 52)) is True
    write_journal(tmp_path, journal_row(), journal_row("rejected"))
    assert is_cold(executor_for(broker, tmp_path), T(0, 0, 52)) is True
    write_journal(tmp_path, journal_row(), journal_row("confirmed"))
    assert is_cold(executor_for(broker, tmp_path), T(0, 0, 52)) is True


def test_is_cold_ignores_other_magics_positions(tmp_path):
    """【父提交上红】别的 magic 的仓位和挂单与本策略无关：本 magic 零仓零挂单仍是冷启动。"""
    broker = FakeBroker(SYMBOL)
    broker.seed_position(magic=MAGIC + 1)
    broker.seed_pending(magic=MAGIC + 2)
    assert is_cold(executor_for(broker, tmp_path), T(0, 0, 52)) is True


@pytest.mark.parametrize("what", ["position", "pending_order", "pending", "sent", "unknown",
                                  "torn"])
def test_is_cold_is_false_with_anything_to_recover(tmp_path, what):
    """【父提交上红】已有仓位、挂单，或执行日志里有 pending/sent/unknown/撕裂行：
    不是冷启动。"""
    broker = FakeBroker(SYMBOL)
    if what == "position":
        broker.seed_position(magic=MAGIC)
    elif what == "pending_order":
        broker.seed_pending(magic=MAGIC)
    elif what == "torn":
        _write(Path(tmp_path) / f"execution-journal-{MAGIC}.jsonl",
               '{"ts": "2026-11-30T00:00:50+00:00", "decision_id": "XAUUSD|M15|2026')
    elif what == "pending":
        write_journal(tmp_path, journal_row())
    else:
        write_journal(tmp_path, journal_row(), journal_row(what))
    assert is_cold(executor_for(broker, tmp_path), T(0, 0, 52)) is False


@pytest.mark.parametrize("what", ["position", "pending_order", "unreadable_journal"])
def test_is_cold_is_never_true_when_it_cannot_be_verified(tmp_path, what):
    """【父提交上红】核实不了不算冷启动：券商查询抛错 → None；执行日志读不出按"有未决项"
    处理 → False。两种都不等待，也不算冷启动。"""
    broker = FakeBroker(SYMBOL)
    if what in ("position", "pending_order"):
        def fail(symbol=None):
            raise DataUnavailableError("账户读不出（演练）")
        setattr(broker, "positions" if what == "position" else "pending_orders", fail)
        expected = None
    else:
        (Path(tmp_path) / f"execution-journal-{MAGIC}.jsonl").mkdir()   # 路径是个目录：读不出
        expected = False
    assert is_cold(executor_for(broker, tmp_path), T(0, 0, 52)) is expected


# ================================================================ 风控心跳的本轮字段

def risk_process(tmp_path) -> tuple:
    from mt5data.sessions import load_session_policy
    from mt5live.riskproc import RiskProcess, load_risk_config
    env = make_env(tmp_path)
    process = RiskProcess(load_risk_config(env["risk"]), live_dir=env["live"],
                          session_policy=load_session_policy(env["sessions"]))
    return load_script("risk_process.py"), process, env


def risk_heartbeat(env) -> dict:
    return read_json(os.path.join(env["live"], "heartbeat-risk.json"))


def test_a_completed_risk_cycle_publishes_its_cycle_in_the_heartbeat(tmp_path):
    """【父提交上红】成功读取账户并完成本轮风控检查之后写的心跳带 risk_cycle_ok=True 和
    account_checked_utc；降级轮写出来的显式为假、不带账户检查时刻。"""
    mod, process, env = risk_process(tmp_path)
    mod.run_one_cycle(process, FakeGateway(FakeBroker(SYMBOL)))
    doc = risk_heartbeat(env)
    assert doc["runner_alive"] is True and doc["component"] == "risk"
    assert doc["risk_cycle_ok"] is True
    assert parse_iso(doc["ts"]) - parse_iso(doc["account_checked_utc"]) < timedelta(seconds=5)
    mod.run_one_cycle(process, FakeGateway(FakeBroker(SYMBOL)),
                      degraded_reason="NotConnectedError: 终端与交易服务器断开（演练）")
    doc = risk_heartbeat(env)
    assert doc["risk_cycle_ok"] is False
    assert "account_checked_utc" not in doc          # 上一轮的值没有留下来


def test_waiting_and_failed_rounds_leave_no_cycle_field_behind(tmp_path, monkeypatch, capsys):
    """【改前改后都绿】等终端的轮次、账户取数失败的轮次写出来的心跳不带本轮字段——即使
    前面是一份成功轮的心跳（这里直接放一份在现场）。钉的是 T222 之后也必须成立的
    "上一轮的值不会留下来"。"""
    mod, process, env = risk_process(tmp_path)
    risk_beat(env["live"], ts=datetime.now(timezone.utc).replace(tzinfo=None))
    assert risk_heartbeat(env)["risk_cycle_ok"] is True

    class Unreadable:
        @staticmethod
        def state():
            raise DataUnavailableError("账户读不出（演练）")

    class OfflineGateway:
        """前两次 connect() 报终端不在，之后连上；账户读不出。"""
        def __init__(self, broker):
            self.account = Unreadable()
            self.market = self.trading = broker
            self.connects = 0

        def connect(self):
            self.connects += 1
            if self.connects <= 2:
                raise TerminalNotConnectedError("MT5 终端进程不在（演练）")

        def reconnect(self):
            pass

        def shutdown(self):
            pass

    gw = OfflineGateway(FakeBroker(SYMBOL))
    monkeypatch.setattr(mod, "_open_gateway", lambda cfg: gw)
    seen = []
    real_write = mod.write_role_heartbeat

    def record(live_dir, component, **kw):
        real_write(live_dir, component, **kw)
        seen.append(dict(kw))

    monkeypatch.setattr(mod, "write_role_heartbeat", record)
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)                 # 前两次是等终端；第三次是失败轮之后的轮询
        if len(sleeps) > 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(mod.time, "sleep", sleep)
    rc = mod.main(["--config", env["risk"], "--data-dir", str(env["data"]),
                   "--loop", "--interval", "30", "--sessions-config", env["sessions"],
                   "--gw-config", env["gw"]])
    out = capsys.readouterr().out
    assert rc == 0 and len(sleeps) == 3 and gw.connects == 3
    assert "账户取数失败" in out
    # 前两次是等终端时写的，第三次是账户取数失败那一轮写的：都不带本轮字段
    assert len(seen) == 3
    assert all("risk_cycle_ok" not in kw and "account_checked_utc" not in kw for kw in seen)
    doc = risk_heartbeat(env)
    assert doc["runner_alive"] is True
    assert "risk_cycle_ok" not in doc and "account_checked_utc" not in doc


def test_gate_liveness_is_unchanged(tmp_path):
    """【改前改后都绿】闸门原有的判活逻辑不变：只看风控心跳的存活和时间，不看本轮字段
    （降级但新鲜的心跳照旧过闸门的第一道）；心跳缺失照旧拒。"""
    from mt5data.sessions import load_session_policy
    from mt5live.gate import RiskGate
    from mt5live.riskproc import RiskProcess, load_risk_config
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    process = RiskProcess(load_risk_config(env["risk"]), live_dir=env["live"],
                          session_policy=load_session_policy(env["sessions"]))
    gate = RiskGate(process, account=broker, market=broker,
                    specs_path=str(env["data"] / "specs" / "latest.json"),
                    live_dir=env["live"], clock=lambda: now)
    now = T(0, 0, 52)
    risk_beat(env["live"], ts=now, cycle=None)
    verdict = gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now)
    assert verdict.allowed and "risk_health" not in verdict.reason
    drop_heartbeat(dict(live_dir=env["live"]))
    verdict = gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now)
    assert not verdict.allowed and "risk_health" in verdict.reason


def make_gate(tmp_path):
    """实跑装配里那一个风控闸门。它自己的时钟是 now["t"]（闸门判活和附加判活都用它；
    check_open 另给的 now 只管这一张单的时间），用例里按需要拨。"""
    from mt5data.sessions import load_session_policy
    from mt5live.gate import RiskGate
    from mt5live.riskproc import RiskProcess, load_risk_config
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    process = RiskProcess(load_risk_config(env["risk"]), live_dir=env["live"],
                          session_policy=load_session_policy(env["sessions"]))
    now = {"t": T(0, 0, 52)}
    gate = RiskGate(process, account=broker, market=broker,
                    specs_path=str(env["data"] / "specs" / "latest.json"),
                    live_dir=env["live"], clock=lambda: now["t"])
    return env, broker, gate, now


def test_gate_extra_health_rejects_opens_like_an_unavailable_risk_monitor(tmp_path):
    """【3303b29 上红】（评审 R2）闸门的可选附加判活：它说没就绪，开仓腿就按"独立监控不可用"
    拒——同一个 risk_health 前缀、同一条 RISK_HEALTH 告警，执行器那边是 risk_rejected 加
    RISK_REJECT；平仓腿照旧不受限。它说放行、或者根本没挂（缺省），闸门的行为和原来一样。"""
    env, broker, gate, now = make_gate(tmp_path)
    risk_beat(env["live"], ts=now["t"], cycle=None)         # 新鲜，但不带本轮字段
    assert gate.extra_health is None                        # 缺省没挂：原来的闸门
    assert gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now["t"]).allowed
    gate.set_extra_health(lambda n: None)
    assert gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now["t"]).allowed
    seen = []

    def not_ready(n):
        seen.append(n)
        return "本轮未完成账户检查"

    gate.set_extra_health(not_ready)
    verdict = gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now["t"])
    assert not verdict.allowed and not verdict.flatten_all and not verdict.halt
    assert verdict.reason == "risk_health: 本轮未完成账户检查; independent monitor unavailable"
    assert seen == [now["t"]] and alert_kinds(env["live"]) == ["RISK_HEALTH"]
    # 经执行器：开仓腿 risk_rejected 加 RISK_REJECT（零请求）；之后平仓腿照旧
    exe = LiveExecutor(ExecutionAdapter(broker, broker, broker, symbol=SYMBOL, magic=MAGIC),
                       symbol=SYMBOL, magic=MAGIC, live_dir=env["live"], gate=gate,
                       rules=ExitRules())
    now["t"] = T(0, 1, 0)
    rr = exe.poll(mk_decision(GRID15, signal=1, volume_lots=0.02), now=now["t"])
    assert rr.action == "risk_rejected" and rr.orders == ()
    assert "risk_health: 本轮未完成账户检查" in rr.error
    assert alert_kinds(env["live"]) == ["RISK_HEALTH", "RISK_HEALTH", "RISK_REJECT"]
    broker.seed_position(magic=MAGIC, volume=0.02)
    now["t"] = T(0, 2, 0)
    rr = exe.poll(mk_decision(GRID30, signal=0, volume_lots=0.02), now=now["t"])
    assert rr.action == "close" and len(rr.orders) == 1 and broker.positions() == []
    gate.set_extra_health(None)
    assert gate.extra_health is None


def test_while_risk_is_unready_only_open_legs_are_rejected(tmp_path):
    """【3303b29 上红】（裁决 A1）独立风控未就绪期间（闸门挂着附加判活）：普通轮询和不需要
    开仓的 hold 都不产生 RISK_HEALTH、RISK_REJECT——闸门只在开仓腿上被问；平仓照常；
    反手是平仓腿照常执行、开仓腿被拒（先平后不开），这一对告警各一条。"""
    env, broker, gate, now = make_gate(tmp_path)
    risk_beat(env["live"], ts=T(0, 0, 52), cycle=None)
    gate.set_extra_health(lambda n: "本轮未完成账户检查")
    exe = LiveExecutor(ExecutionAdapter(broker, broker, broker, symbol=SYMBOL, magic=MAGIC),
                       symbol=SYMBOL, magic=MAGIC, live_dir=env["live"], gate=gate,
                       rules=ExitRules())
    now["t"] = T(0, 1, 0)
    assert exe.poll(None, now=now["t"]).action == "none"
    assert alert_kinds(env["live"]) == []                        # 普通轮询：没有告警
    broker.seed_position(magic=MAGIC, volume=0.02)
    now["t"] = T(0, 1, 30)
    rr = exe.poll(mk_decision(GRID15, signal=1, volume_lots=0.02), now=now["t"])
    assert rr.action == "hold" and alert_kinds(env["live"]) == []   # hold：闸门没被问
    now["t"] = T(0, 2, 0)
    rr = exe.poll(mk_decision(GRID30, signal=-1, volume_lots=0.02), now=now["t"])
    assert rr.action == "risk_rejected" and len(rr.orders) == 1
    assert broker.positions() == [] and broker.market_orders == []  # 平仓腿执行了，开仓腿没发
    assert alert_kinds(env["live"]) == ["RISK_HEALTH", "RISK_REJECT"]


def test_the_startup_requirement_is_attached_to_the_gate_and_removed_once_risk_is_ready(tmp_path):
    """【3303b29 上红】（评审 R2）冷启动且到期的运行器把 risk_ready 挂在闸门上：到期之后、
    独立风控真的就绪之前，开仓被拒；就绪的那一轮 StartupWait 自己把它摘掉，闸门回到只看
    存活和时间——之后哪怕风控只剩降级心跳，开仓照旧放行。"""
    env, broker, gate, now = make_gate(tmp_path)
    risk_beat(env["live"], ts=T(0, 0, 52), cycle=None)
    clock = Clock()
    wait, logs = wait_in(env["live"], clock)
    wait.attach(gate)
    assert gate.extra_health is not None
    clock.t = 1060.0
    assert wait.blocking(T(0, 1, 52), logs.append) is False            # 到期
    now["t"] = T(0, 1, 52)
    verdict = gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now["t"])
    assert not verdict.allowed and "本轮未完成账户检查" in verdict.reason
    ready_scene(env["live"], now=T(0, 5, 0))                            # 风控真的完成一轮
    assert wait.blocking(T(0, 5, 2), logs.append) is False
    assert gate.extra_health is None
    assert len(logs) == 3 and WAIT_RELEASED in logs[2]
    now["t"] = T(0, 6, 0)
    risk_beat(env["live"], ts=T(0, 6, 0), cycle=None)                   # 稳态：只剩降级心跳
    assert gate.check_open(SYMBOL, "buy", 0.02, MAGIC, now=now["t"]).allowed


# ================================================================ 进程表（真的读系统）与日志格式

def test_filetime_epoch_offset_is_defined_once_and_used_by_both_readers():
    """【3303b29 上红】（评审 B1）FILETIME（1601-01-01 起的 100 纳秒）换算成 epoch 秒要减的数
    ——1601-01-01 到 1970-01-01 的秒数——在 mt5live.monitor 里只有一个有名字的定义；读进程
    创建时刻的两处（mt5live.startup、scripts/live_supervisor.py）都用它，源码里不再各写一个
    字面量。上一版 startup.py 里的字面量少了一位（1,164,473,600），每个进程的创建时刻因此
    都大了正好 10,480,000,000 秒，放行条件在真的系统上永远不成立。"""
    from mt5live import monitor, startup
    assert monitor.FILETIME_EPOCH_OFFSET_S == (
        datetime(1970, 1, 1) - datetime(1601, 1, 1)).total_seconds()
    assert monitor.FILETIME_EPOCH_OFFSET_S == 11_644_473_600
    sources = [Path(startup.__file__).read_text(encoding="utf-8"),
               (REPO_ROOT / "scripts" / "live_supervisor.py").read_text(encoding="utf-8")]
    for source in sources:
        assert "FILETIME_EPOCH_OFFSET_S" in source
        assert re.search(r"11_?644", source) is None          # 对的、错的字面量都不许再出现
    # scripts/ops/liveness_check.py 是独立计划任务用的脚本，故意不依赖 src，照抄了数值（评审复审 N1）：
    # 把它和权威定义拴在一起，权威定义一变这里就红
    liveness = (REPO_ROOT / "scripts" / "ops" / "liveness_check.py").read_text(encoding="utf-8")
    copied = re.search(r"ticks\s*/\s*1e7\s*-\s*(\d+)", liveness)
    assert copied is not None, "liveness_check.py 里的 FILETIME 换算写法变了，更新这条测试"
    assert int(copied.group(1)) == monitor.FILETIME_EPOCH_OFFSET_S


@pytest.mark.skipif(sys.platform != "win32", reason="进程表只在 Windows 上读")
def test_the_real_process_table_sees_this_process_and_its_launcher():
    """【父提交上红；和时钟比的那两句【3303b29 上红】（评审 B1）】真的读系统进程表（进程内，
    不起子进程）：表里有本进程，父进程对得上；本进程在自己的启动器的树里；登记的启动时刻
    对不上就不在。"""
    startup = startup_module()
    table = startup.process_table()
    assert table and os.getpid() in table
    parent, created = table[os.getpid()]
    assert parent == os.getppid() and created is not None
    # B1：创建时刻要和时钟对得上。"现在"用系统时钟；"本进程的创建时刻"另用 GetProcessTimes
    # 读 FILETIME、用 datetime 从 1601-01-01 起步独立算一遍，都不经过被测代码。上一版只拿
    # 表里的值互相比，常数少了一位也照样过。
    assert created <= time.time() + 2, datetime.fromtimestamp(created, timezone.utc)
    assert abs(created - own_creation_time()) < 0.001, (created, own_creation_time())
    launcher_created = datetime.fromtimestamp(table[parent][1], timezone.utc)
    assert launcher_created.timestamp() <= created
    assert startup.pid_in_tree(table, root=parent, root_started=launcher_created,
                               pid=os.getpid())
    assert not startup.pid_in_tree(
        table, root=parent, root_started=launcher_created + timedelta(hours=1), pid=os.getpid())


@pytest.mark.skipif(sys.platform != "win32", reason="进程表只在 Windows 上读")
def test_cold_runner_is_released_against_the_real_process_table(tmp_path, monkeypatch, capsys):
    """【3303b29 上红】（评审 B1）不替换进程表，只把单调钟换成虚拟的：登记里的风控启动器和
    写心跳的解释器都是本测试进程（和"启动器 → 解释器"同形的树里最简单的一种），登记的启动
    时刻是本进程真实的创建时刻（独立算的）。00:01:00 风控完成一轮，那一轮就放行、下单一笔。
    常数错着的时候这里永远放不了行，要等到 60 秒到期（评审探针 P3）。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 3, 0))
    use_virtual_monotonic_clock(monkeypatch, world.mono_fn)
    started = datetime.fromtimestamp(own_creation_time(), timezone.utc)
    world.at(T(0, 0, 59), World.snapshot)
    world.at(T(0, 1, 0), World.risk_cycle, pid=os.getpid(),
             registry=dict(risk_pid=os.getpid(), started=started))
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    assert world.snapshots[0]["last_close"] is None and world.snapshots[0]["orders"] == 0
    decisions = decision_lines(out)
    assert len(decisions) == 1 and decisions[0].startswith("[2026-11-30T00:01:00] ")
    assert len(broker.market_orders) == 1 and alert_kinds(world.live) == []
    assert out.count(WAIT_RELEASED) == 1 and WAIT_EXPIRED not in out


@pytest.mark.skipif(sys.platform != "win32", reason="进程表只在 Windows 上读")
def test_against_the_real_process_table_a_registry_that_does_not_match_never_releases(
        tmp_path, monkeypatch, capsys):
    """【3303b29 上红】真的进程表，登记的启动时刻和本进程真实的创建时刻对不上（差两小时）：
    心跳再新、字段再全也不放行，60 秒到期；到期之后开仓腿照旧被拒（评审 R2）——零订单，
    留 RISK_HEALTH 和 RISK_REJECT 各一条，只消费一次。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 6, 0), interval=15)
    use_virtual_monotonic_clock(monkeypatch, world.mono_fn)
    started = datetime.fromtimestamp(own_creation_time(), timezone.utc) + timedelta(hours=2)
    for at in times(T(0, 0, 54), T(0, 5, 30)):
        world.at(at, World.risk_cycle, pid=os.getpid(),
                 registry=dict(risk_pid=os.getpid(), started=started))
    world.at(T(0, 1, 40), World.snapshot)                       # 到期之前（45 秒）
    world.at(T(0, 1, 53), World.snapshot)                       # 到期那一轮（00:01:52）之后
    world.at(T(0, 5, 0), World.snapshot)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    before, after, later = world.snapshots
    assert before["last_close"] is None and before["orders"] == 0
    assert after["last_close"] == T(0, 0, 0) and after["orders"] == 0
    assert after["alerts"] == ["RISK_HEALTH", "RISK_REJECT"]
    assert "进程不符" in after["heartbeat"]["last_error"]
    assert later["orders"] == 0 and later["alerts"] == after["alerts"]
    decisions = decision_lines(out)
    assert len(decisions) == 1 and decisions[0].startswith("[2026-11-30T00:01:52] ")
    assert broker.market_orders == [] and broker.positions() == []
    assert out.count(WAIT_EXPIRED) == 1 and WAIT_RELEASED not in out


@pytest.mark.skipif(sys.platform != "win32", reason="真的进程表只在 Windows 上读")
def test_a_real_short_lived_process_is_released_by_risk_ready_through_the_real_process_table(tmp_path):
    """【3303b29 上红】（评审 B1、裁决 B1）单独抓 FILETIME 换算错误的那一条，别的断言都不靠：
    起一个真实的短命子进程当"风控启动器"（venv 启动器 → 解释器，和生产同形），让被测代码读
    真的进程表。登记的启动时刻不用被测代码报的数：用启动前后两次 UTC 墙钟读数把它包住
    （取中点）；心跳里的 pid 是那个进程自己。断言被测代码读到的创建时刻落在那两次读数
    之间，并且 risk_ready() 正常放行。常数错着的时候读到的创建时刻在几百年之后，两句都
    过不了。不需要终端；子进程只睡 30 秒，用例结束时按 PID 结束它整棵树。"""
    import contextlib
    import subprocess
    startup = startup_module()
    before = time.time()
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    after = time.time()
    try:
        table = startup.process_table()
        assert child.pid in table
        created = table[child.pid][1]
        assert before - 1 <= created <= after + 1, datetime.fromtimestamp(created, timezone.utc)
        registered = datetime.fromtimestamp((before + after) / 2, timezone.utc)
        write_registry(tmp_path, risk_pid=child.pid, started=registered)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        risk_beat(tmp_path, ts=now, pid=child.pid)
        verdict = startup.risk_ready(str(tmp_path), magic=MAGIC,
                                     started_at=now - timedelta(seconds=60), now=now)
        assert verdict.ok, verdict.reason
        assert verdict.pid == child.pid
    finally:
        subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True)
        with contextlib.suppress(Exception):
            child.wait(timeout=10)


# demo_check.py 读运行器日志时认的记号：带方括号的 ISO 时刻开头的行才是有时刻的行；
# "决策 "（后面跟空格）的行必须是一条决策；下面这些子串出现就是启动、影子盘、异常或退出。
TIMESTAMPED = r"\[\d{4}-\d{2}-\d{2}T[0-9:.]+\] "
FORBIDDEN_IN_A_WAIT_LINE = ("决策 ", "mt5live 启动", "[paper", "心跳=", "Traceback",
                            "执行异常", "决策异常", "CRITICAL", "ERROR", "收到中断，退出",
                            "手动停止")


@pytest.mark.parametrize("run", ["released", "expired", "released-after-expiry"])
def test_wait_lines_are_timestamped_runner_lines(tmp_path, monkeypatch, capsys, run):
    """【父提交上红；第三种【3303b29 上红】】等待开始、放行、到期的日志行和现有的行同一个
    格式（[ISO 时刻] 文本）；不带 demo_check 会当成决策、启动、异常、退出的记号；不发告警。
    第三种是到期之后风控才就绪：开始、到期、放行三行。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 4, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    if run == "released":
        world.at(T(0, 1, 0), World.risk_cycle)
    elif run == "released-after-expiry":
        world.at(T(0, 2, 0), World.risk_cycle)
    assert run_runner(monkeypatch, world, env) == 0
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines()
             if WAIT_BEGIN in ln or WAIT_RELEASED in ln or WAIT_EXPIRED in ln]
    assert len(lines) == (3 if run == "released-after-expiry" else 2)
    assert WAIT_BEGIN in lines[0]
    for ln in lines:
        assert re.match(TIMESTAMPED, ln), ln
        assert not any(mark in ln for mark in FORBIDDEN_IN_A_WAIT_LINE), ln
        assert ln.startswith("[2026-11-30T00:")
    if run == "released":
        assert WAIT_RELEASED in lines[1] and iso_utc(T(0, 1, 0)) in lines[1]
        assert alert_kinds(world.live) == []
    else:
        assert WAIT_EXPIRED in lines[1] and lines[1].startswith("[2026-11-30T00:01:52] ")
        # 只剩拒绝路径留下的那两条告警，没有新种类
        assert alert_kinds(world.live) == ["RISK_HEALTH", "RISK_REJECT"]
        if run == "released-after-expiry":
            assert WAIT_RELEASED in lines[2] and lines[2].startswith("[2026-11-30T00:02:00] ")


# ================================================================ T227：重新报价的 WARNING 接到运行器 stdout；执行回报带时刻
#
# docs/reviews/2026-11-30-t224-t228-codex-ruling.md A 节第 (5) 行、B 节（问题 B）。
# _requote_retry_once 在决定额外重试时发一条 logger.warning；logging 缺省的 lastResort 句柄把它
# 写到 stderr，角色的 .err 不空，正式检查判成窗口内异常。现在运行器入口只给 mt5live 的 WARNING
# 配一个写到 stdout 的句柄（[<UTC 时刻>] WARNING <正文>），ERROR 及以上保留原通道（stderr）；
# 日志等级不变。执行回报和订单子行带可解析的事件时刻。两条都驱动真实 main() → _run 主循环，
# 时钟是 World 的虚拟钟，不靠机器快慢。

REQUOTE_WARNING_LINE = re.compile(
    r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00\] WARNING "
    r"市价单 Requote\(10004\) 网关重试耗尽仍被拒，执行器重试一次（确定态未成交，重发安全）："
    r"交易被拒 \[10004\] 重新报价：Requote")


class RequoteOnceBroker(FakeBroker):
    """第一笔市价单被服务器重新报价（10004，确定态未成交）；之后再发就成交。"""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.requotes = 0

    def market_order(self, symbol, side, volume, **kw):
        if self.requotes == 0:
            self.requotes += 1
            rec = dict(symbol=symbol, side=side, volume=volume, **kw)
            self.market_orders.append(rec)
            self.actions.append(("market", rec))
            raise TradeRejectedError(RETCode.REQUOTE, "Requote")
        return super().market_order(symbol, side, volume, **kw)


def requote_world(tmp_path, monkeypatch):
    """00:00:52 冷启动等待，00:01:00 风控完成一轮；那一轮决策开仓，第一发被重新报价、
    执行器重试一次后成交，00:02:00 退出。"""
    env = make_env(tmp_path)
    broker = RequoteOnceBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_at=T(0, 2, 0))
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    world.at(T(0, 1, 0), World.risk_cycle)
    assert run_runner(monkeypatch, world, env) == 0
    assert broker.requotes == 1 and len(broker.market_orders) == 2 and len(broker.positions()) == 1
    assert alert_kinds(world.live) == []
    return world


def test_t227_requote_warning_is_written_to_stdout_not_stderr(tmp_path, monkeypatch, capsys):
    """【父提交上红】那条 WARNING 出现在运行器的 stdout 里：行首 [UTC 时刻]，接着
    " WARNING "，正文是 _requote_retry_once 原来那一句；stderr 里没有它。父提交上它经
    logging 的 lastResort 句柄落在 stderr（"WARNING:市价单 Requote(10004) …"），stdout 里没有。"""
    requote_world(tmp_path, monkeypatch)
    captured = capsys.readouterr()
    hits = [ln for ln in captured.out.splitlines() if "Requote(10004)" in ln]
    assert len(hits) == 1, captured.out
    assert REQUOTE_WARNING_LINE.fullmatch(hits[0]), hits[0]
    assert "Requote(10004)" not in captured.err and "执行器重试一次" not in captured.err, captured.err


def test_t227_execution_report_lines_carry_the_round_timestamp(tmp_path, monkeypatch, capsys):
    """【父提交上红】同一轮的执行回报和订单子行带可解析的事件时刻：行首 [ISO 时刻]
    （运行器自己的写法），其后保留原来的缩进、笔数和成交明细。父提交上这两行没有时刻。
    这里也钉住检查器夹具（test_demo_formal_window 的 timed_execution_lines）照抄的字形。"""
    requote_world(tmp_path, monkeypatch)
    out = capsys.readouterr().out
    stamp = T(0, 1, 0).isoformat()
    assert f"[{stamp}]     执行 open：net 0.0 → 0.02，1 笔请求" in out, out
    assert re.search(rf"\[{re.escape(stamp)}\]       open ticket=\d+ vol=0\.02/0\.02 price=\S+", out), out
    assert not any(ln.startswith("    执行") or ln.startswith("      open ticket=")
                   for ln in out.splitlines()), out


# ---- 评审 M1（docs/reviews/2026-12-01-t227-review.md §3）：C 的三条负向通道。
# 裁决 B 节：避免重复传播；ERROR、CRITICAL、回溯保留原通道；mt5gw 的 warning 不随这次豁免。
# 上面两条用例只钉了"WARNING 到 stdout"这一个正向。

T227_PLAIN_WARNING = "T227-可恢复的 WARNING 探针"
T227_STDOUT_WARNING_LINE = re.compile(
    r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00\] WARNING (.+)")
T227_STDERR_ONLY = ("T227-ERROR 探针", "T227-CRITICAL 探针",
                    "T227-带回溯的 WARNING 探针", "T227-网关 WARNING 探针")


def routed_runner(tmp_path, monkeypatch):
    """经真实 main() 跑一轮就退：冷启动等待的第一轮，不决策、不下单（虚拟单调钟一到就经
    KeyboardInterrupt 从 main 的正常分支退出，不靠机器快慢）。main() 在入口处配好日志路由
    （T227），这一轮之后 mt5live 记录器就是生产运行里的样子。"""
    env = make_env(tmp_path)
    broker = FakeBroker(SYMBOL)
    world = World(env=env, broker=broker, start=T(0, 0, 52), stop_after_s=0.0)
    use_startup_seams(monkeypatch, table=tree(), mono=world.mono_fn)
    assert run_runner(monkeypatch, world, env) == 0
    assert broker.market_orders == [] and alert_kinds(world.live) == []
    return world


def test_t227_only_plain_mt5live_warnings_go_to_stdout_and_nothing_is_duplicated(
        tmp_path, monkeypatch, capsys):
    """【父提交上红】路由配好之后给 root 装一个 stderr 句柄（monitor.py 第一次模块级
    logging.critical 之后 basicConfig 装上的那一种），再分别发：mt5live 的 ERROR、CRITICAL、
    带回溯的 WARNING，mt5gw 的 WARNING，mt5live 不带回溯的 WARNING。断言：
    - 前四种只在 stderr 里各出现一次，stdout 里没有（保留原通道；mt5gw 不豁免）；
    - 最后一种在 stdout 恰好一次、形如 [<UTC 时刻>] WARNING <正文>，stderr 零次
      （root 有了 stderr 句柄也不重复传播）。
    父提交上 mt5live 向上传播：那一条在 stdout 零次、stderr 一次。"""
    routed_runner(tmp_path, monkeypatch)
    first_round = capsys.readouterr()           # 运行器自己那一轮的输出不算
    assert "T227-" not in first_round.out and "T227-" not in first_round.err
    root = logging.getLogger()
    saved = list(root.handlers)
    stderr_handler = logging.StreamHandler(sys.stderr)
    root.addHandler(stderr_handler)
    try:
        live = logging.getLogger("mt5live.executor")
        live.error(T227_STDERR_ONLY[0])
        live.critical(T227_STDERR_ONLY[1])
        try:
            raise ValueError("T227-回溯")
        except ValueError:
            live.warning(T227_STDERR_ONLY[2], exc_info=True)
        logging.getLogger("mt5gw.trading").warning(T227_STDERR_ONLY[3])
        live.warning(T227_PLAIN_WARNING)
    finally:
        root.removeHandler(stderr_handler)
    assert root.handlers == saved

    captured = capsys.readouterr()
    out, err = captured.out.splitlines(), captured.err.splitlines()
    hits = [ln for ln in out if T227_PLAIN_WARNING in ln]
    assert len(hits) == 1, captured.out
    assert T227_STDOUT_WARNING_LINE.fullmatch(hits[0]), hits[0]
    assert hits[0].endswith("WARNING " + T227_PLAIN_WARNING)
    assert T227_PLAIN_WARNING not in captured.err, captured.err
    for message in T227_STDERR_ONLY:
        assert [ln for ln in err if message in ln] == [message], (message, captured.err)
        assert message not in captured.out, (message, captured.out)
    assert "Traceback" in captured.err and "ValueError: T227-回溯" in captured.err
    # stdout 里带 "] WARNING " 的只有那一条
    assert [ln for ln in out if "] WARNING " in ln] == hits
