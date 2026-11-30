"""T222：全新启动的运行器在第一次策略决策之前，有界地等独立风控完成一轮账户检查。

现场（docs/ops/phase-f-log.md 2026-11-30 条 §4；裁决 docs/reviews/2026-11-30-t222-t223-
design-codex-ruling.md 第 1 节）：11-30 全新部署 Demo 时，部署脚本先起运行器、8 秒后才起
风控，而全新启动的运行器第一轮就评估到期的网格点。要开仓的决策被风控闸门按"独立监控
不可用"拒掉，并且算作这个网格点已处置。先起风控也不行：它看不到任何运行器心跳就写
halt.json。

做法：冷启动的常驻运行器（LiveExecutor.is_cold：本 magic 零持仓、零挂单，执行日志里没有
待恢复的未决项）在第一次 decide() 之前，每轮开头核对一次独立风控就绪了没有
（risk_ready），就绪才放行；上限 STARTUP_WAIT_LIMIT_S 秒，按单调钟计。等待期间每轮照常
走执行器的无决策轮、写自己的心跳，所以风控能正常启动，两边不会互等。

到期（裁决第 1 节第 3 条；T222 评审 R2 的解读）："到期"结束的只是"不消费网格点的等待"，
不是对独立风控的要求。到期之后运行器照常评估网格点（每个照常只消费一次），但独立风控
真的就绪之前，开仓腿一律被风控闸门按"独立监控不可用"拒掉——StartupWait 把
gate_requirement 挂在 RiskGate 上（RiskGate.extra_health），走的是原来那一套机制：闸门写
RISK_HEALTH、执行器写 RISK_REJECT、这个决策算处置过一次、不重投。平仓腿照旧不受限。
risk_ready() 变成真的那一刻 StartupWait 自己把附加判活摘掉，之后闸门和没有这段等待时
一样（只看存活和时间）；已消费的网格不补投。普通轮询和不需要开仓的 hold 不问闸门，
没有这对告警。没有登记的手工运行的常驻运行器因此一直开不了仓：登记读不到就一直
不就绪，到期之后每个需要开仓的决策都被拒、只消费一次，直到条件成立（有登记、风控完成
一轮）才从下一次有效决策继续。这是有意的 fail-closed；它是发送前的闸门拒绝，不增加
券商拒单计数，不会"连续三次后自动暂停"——手册 §6.8 第 7 步写明。

放行的四条（全部成立才放行，缺哪一条都说出是哪一条）：

1. 风控心跳存活且新鲜——沿用 monitor.risk_health 的判活和超时；
2. 心跳带 RISK_CYCLE_OK 和 ACCOUNT_CHECKED_UTC（风控成功读取账户并完成本轮检查之后
   才写；后者记的是这一轮开始的时刻，取在读账户之前，只会偏早），且那一轮不早于本运行器
   的启动时刻（容差 STARTUP_TIME_TOLERANCE_S，和 scripts/live_supervisor.py 的
   LOG_AGE_TOLERANCE_S 是同一个口径）；
3. 写这份心跳的 pid 属于登记里风控那一项的进程树——登记的是启动器，心跳是解释器写的；
4. 登记里的 deployment_sha 非空（Demo 部署）时，心跳里的、风控登记项的、本运行器登记项的
   SHA 三者一致；PaperSoak 的登记里 SHA 是空的，不要求。

进程表在本进程里用 ctypes 读（process_table），不起任何子进程：supervisor 拒绝带着它不
认识的子进程的运行器。非 Windows 或读不出来都返回 None，按核对不了处理，不放行。进程
创建时刻由 FILETIME 换算，要减的数只有一个定义（monitor.FILETIME_EPOCH_OFFSET_S），
和 scripts/live_supervisor.py 共用——T222 评审 B1：这里手写的一份少了一位，第 3 条在
真的系统上永远不成立。
"""
from __future__ import annotations

import ctypes
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from mt5live.monitor import (
    ACCOUNT_CHECKED_UTC,
    FILETIME_EPOCH_OFFSET_S,
    RISK_CYCLE_OK,
    naive_utc,
    parse_iso,
    read_json_retry,
    risk_health,
)

STARTUP_WAIT_LIMIT_S = 60.0      # 冷启动等待的上限（秒，单调钟）；裁决第 1 节第 3 条定的设计参数
# "那一轮不早于本运行器的启动时刻"的容差：与 scripts/live_supervisor.LOG_AGE_TOLERANCE_S 同一个口径
STARTUP_TIME_TOLERANCE_S = 2.0
# 登记的启动时刻与启动器进程创建时刻的容差：同 scripts/live_supervisor._identity 的 1 秒
START_TIME_MATCH_S = 1.0

REGISTRY_FILE = "instances.json"        # <data>/live/instances.json（demo_run.ps1 / supervisor 写）
RISK_HEARTBEAT = "heartbeat-risk.json"

# 单调钟的接缝（测试注入虚拟钟；生产恒 time.monotonic）——risk_process.py 的 _mono 同一个做法
_mono = time.monotonic


@dataclass(frozen=True)
class Readiness:
    ok: bool
    reason: str                               # "ready"，或者没放行的原因（日志用）
    account_checked_utc: str | None = None    # 就绪时：那一轮读取账户的时刻（心跳里的原值）
    pid: int | None = None                    # 就绪时：写这份心跳的 pid


# ---- 登记 ----

def read_registry(live_dir: str) -> dict | None:
    """instances.json → {"risk": 风控登记项或 None, "runner": {magic: 运行器登记项}}。

    读不出来、结构不对、同一种角色登记了两项，都返回 None（对不上就是不放行）；没有风控项
    时 "risk" 是 None，由调用方说出原因。别的角色（对账）不在这里。
    """
    try:
        data = read_json_retry(os.path.join(live_dir, REGISTRY_FILE))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or data.get("schema_version") != 1
            or not isinstance(data.get("instances"), list)):
        return None
    risk, runners = None, {}
    for entry in data["instances"]:
        if not isinstance(entry, dict):
            return None
        if entry.get("kind") == "risk":
            if risk is not None:
                return None
            risk = entry
        elif entry.get("kind") == "runner":
            magic = entry.get("magic")
            if type(magic) is not int or magic in runners:
                return None
            runners[magic] = entry
    return {"risk": risk, "runner": runners}


# ---- 进程表 ----

def _kernel():
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    return kernel, wintypes


def _process_rows(kernel, wintypes) -> list[tuple[int, int]]:
    """全系统的 (pid, 父 pid)。"""

    class Entry(ctypes.Structure):          # PROCESSENTRY32W
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]

    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)       # TH32CS_SNAPPROCESS
    if snapshot == wintypes.HANDLE(-1).value:
        raise OSError("process snapshot failed")
    rows = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            rows.append((int(entry.th32ProcessID), int(entry.th32ParentProcessID)))
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return rows


def _process_created(kernel, wintypes, pid: int) -> float | None:
    """进程的创建时刻（epoch 秒）；打不开或问不出来返回 None。"""
    handle = kernel.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                      ctypes.byref(system), ctypes.byref(user)):
            return None
        ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
        # FILETIME：1601-01-01 起的 100 纳秒 → 1970 起的秒。要减的数只从 monitor 拿
        # （上一版在这里手写了一个少一位的数，评审 B1）。
        return ticks / 10_000_000 - FILETIME_EPOCH_OFFSET_S
    finally:
        kernel.CloseHandle(handle)


def process_table() -> dict[int, tuple[int, float | None]] | None:
    """{pid: (父 pid, 创建时刻)}；创建时刻是 epoch 秒，问不出来（没有权限）是 None。

    只在本进程里读，不起子进程。非 Windows 或快照失败返回 None。
    """
    if os.name != "nt":
        return None
    try:
        kernel, wintypes = _kernel()
        return {pid: (parent, _process_created(kernel, wintypes, pid))
                for pid, parent in _process_rows(kernel, wintypes)}
    except (OSError, AttributeError, ValueError):
        return None


def pid_in_tree(table, *, root: int, root_started: datetime, pid: int) -> bool:
    """pid 是 root（登记的风控启动器）自己或它的子孙才算。

    table 是 process_table() 的形状。两处照 live_supervisor 核对进程树的做法：root 的
    创建时刻要和登记的启动时刻对得上（相差不超过 START_TIME_MATCH_S），对不上就是 PID
    上已经是别的进程；父 pid 的链接只在子进程不早于父进程创建时才算数——父 PID 被复用
    之前留下的旧链接不是父子。任一环节读不出来（进程不在表里、创建时刻是 None）都不算。
    """
    row = table.get(root)
    if not row or row[1] is None:
        return False
    started = naive_utc(root_started).replace(tzinfo=timezone.utc).timestamp()
    if abs(row[1] - started) > START_TIME_MATCH_S:
        return False
    children: dict[int, list[int]] = {}
    for child, (parent, created) in table.items():
        parent_row = table.get(parent)
        if (created is None or not parent_row or parent_row[1] is None
                or created < parent_row[1]):
            continue
        children.setdefault(parent, []).append(child)
    frontier, seen = [root], {root}
    while frontier:
        current = frontier.pop()
        if current == pid:
            return True
        for child in children.get(current, ()):
            if child not in seen:
                seen.add(child)
                frontier.append(child)
    return False


# ---- 放行条件 ----

def _cycle_done(beat, *, started: datetime) -> tuple[bool, str, str | None]:
    """第 2 条：心跳带本轮字段，且那一轮不早于本运行器的启动时刻。

    ACCOUNT_CHECKED_UTC 记的是那一轮开始的时刻（取在读账户之前，只会偏早）。
    """
    if not isinstance(beat, dict) or beat.get(RISK_CYCLE_OK) is not True:
        return False, "本轮未完成账户检查", None
    checked = beat.get(ACCOUNT_CHECKED_UTC)
    try:
        checked_at = parse_iso(checked) if isinstance(checked, str) else None
    except (TypeError, ValueError):
        checked_at = None
    if checked_at is None:
        return False, "本轮未完成账户检查", None
    if checked_at < started - timedelta(seconds=STARTUP_TIME_TOLERANCE_S):
        return False, "本轮账户检查早于本运行器启动", None
    return True, "ready", checked


def risk_ready(live_dir: str, *, magic: int, started_at: datetime, now: datetime,
               processes=None) -> Readiness:
    """独立风控就绪了没有（模块 docstring 的四条，按从便宜到贵的顺序核对）。

    started_at 是本运行器的启动时刻，now 是核对时刻（都按库内约定：贴 UTC 标签的 naive
    datetime）。processes 给进程表的来源（缺省是 process_table），测试用。
    """
    started, observed = naive_utc(started_at), naive_utc(now)
    health = risk_health(live_dir, clock=lambda: observed)
    if not health.ok:
        return Readiness(False, f"风控心跳 {health.reason}")
    try:
        beat = read_json_retry(os.path.join(live_dir, RISK_HEARTBEAT))
    except (OSError, ValueError):
        return Readiness(False, "风控心跳 unreadable")
    ok, reason, checked = _cycle_done(beat, started=started)
    if not ok:
        return Readiness(False, reason)

    registry = read_registry(live_dir)
    if registry is None:
        return Readiness(False, "登记读不到")
    entry = registry["risk"]
    if entry is None:
        return Readiness(False, "登记里没有风控项")

    pid = beat.get("pid")
    if type(pid) is not int or pid <= 0:
        return Readiness(False, "风控心跳里没有可用的 pid")
    launcher, launcher_started = entry.get("pid"), entry.get("started_utc")
    try:
        launcher_started = (parse_iso(launcher_started)
                            if isinstance(launcher_started, str) else None)
    except (TypeError, ValueError):
        launcher_started = None
    if (type(launcher) is not int or launcher <= 0 or launcher_started is None):
        return Readiness(False, "登记里的风控启动器不可用")
    table = (processes or process_table)()
    if table is None:
        return Readiness(False, "进程表读不出")
    if launcher not in table:
        return Readiness(False, "登记的风控启动器已不在")
    created = table[launcher][1]
    if created is None:
        return Readiness(False, "登记的风控启动器的创建时刻读不出")
    registered = launcher_started.replace(tzinfo=timezone.utc).timestamp()
    if abs(created - registered) > START_TIME_MATCH_S:
        return Readiness(False, "登记的风控启动时刻与进程不符")
    if not pid_in_tree(table, root=launcher, root_started=launcher_started, pid=pid):
        return Readiness(False, "写心跳的进程不属于登记的风控进程树")

    sha = entry.get("deployment_sha")
    if isinstance(sha, str) and sha:
        if beat.get("deployment_sha") != sha:
            return Readiness(False, "部署 SHA 不一致：风控心跳里的和风控登记项的不同")
        mine = registry["runner"].get(magic)
        if mine is None:
            return Readiness(False, "部署 SHA 不一致：登记里没有本运行器的项")
        if mine.get("deployment_sha") != sha:
            return Readiness(False, "部署 SHA 不一致：本运行器登记项的和风控登记项的不同")
    return Readiness(True, "ready", account_checked_utc=checked, pid=pid)


# ---- 等待的状态机 ----

class StartupWait:
    """冷启动等待：等（waiting）→ 放行（released），或者先到期（expired）、之后才放行。

    blocking(now, log) 在每个决策轮的开头调一次：True = 这一轮还在等，调用方不调
    decide()；False = 这一轮照常决策。等待期间是 True；到期之后和放行之后一直是 False
    ——但到期之后每轮仍核对一次独立风控就绪了没有：就绪了就摘掉闸门上的附加判活、记一行
    日志（所以到期之后主循环要照常调它，直到 state 变成 released）。等待开始、到期、放行
    各记一行日志（log 收到不带时刻的正文）。上限按单调钟计（mono，缺省 time.monotonic）
    ——墙钟回拨不会让等待变长或提前到期。processes 是进程表的来源（缺省 process_table），
    测试用。

    attach(gate) 把 gate_requirement 挂到风控闸门上（RiskGate.set_extra_health）：它只在
    到期之后、独立风控就绪之前拦开仓腿；放行的那一刻自己摘掉。
    """

    def __init__(self, *, live_dir: str, magic: int, started_at: datetime,
                 limit_s: float = STARTUP_WAIT_LIMIT_S, mono=None, processes=None):
        self._live_dir = str(live_dir)
        self._magic = int(magic)
        self._started_at = naive_utc(started_at)
        self._limit_s = float(limit_s)
        self._mono = mono if mono is not None else _mono
        self._processes = processes
        self._gate = None
        self._t0 = self._mono()
        self._state = "waiting"
        self._begun = False

    @property
    def state(self) -> str:
        return self._state

    @property
    def elapsed_s(self) -> float:
        return self._mono() - self._t0

    def _ready(self, now: datetime) -> Readiness:
        return risk_ready(self._live_dir, magic=self._magic,
                          started_at=self._started_at, now=now,
                          processes=self._processes)

    def attach(self, gate) -> None:
        """把附加判活挂到风控闸门上；放行时自己摘掉。"""
        self._gate = gate
        gate.set_extra_health(self.gate_requirement)

    def gate_requirement(self, now: datetime) -> str | None:
        """风控闸门的附加判活（RiskGate.extra_health 的形状）：None = 不拦，否则是没就绪的原因。

        只在到期之后起作用。到期结束的只是"不消费网格点的等待"，不是对独立风控的要求
        （裁决第 1 节第 3 条）：到期之后、risk_ready() 变成真之前，开仓腿不放——哪怕风控
        的心跳很新，只要它不带本轮字段、或者不是登记里那个进程写的。还没到期时不拦（等待
        期间主循环根本不决策）；放行之后不拦。这里绝不抛异常：核对自己出了错按没就绪处理。
        """
        if self._state != "expired":
            return None
        try:
            verdict = self._ready(now)
        except Exception as exc:
            return f"独立风控就绪核对失败（{type(exc).__name__}）"
        return None if verdict.ok else verdict.reason

    def _release(self, verdict: Readiness, log, *, after_expiry: bool) -> None:
        self._state = "released"
        if self._gate is not None:             # 稳态下闸门只看存活和时间，和没有这段等待时一样
            self._gate.set_extra_health(None)
            self._gate = None
        log(f"冷启动等待结束 magic={self._magic}：独立风控已完成一轮（本轮开始于 "
            f"{verdict.account_checked_utc}，pid={verdict.pid}）"
            + ("——到期之后才就绪；此后开仓照常过风控闸门" if after_expiry else
               "——按当前网格和报价决策，等待期间越过的网格不追补"))

    def blocking(self, now: datetime, log) -> bool:
        if self._state == "released":
            return False
        if self._state == "expired":
            # 到期之后：不再等，但每轮仍看一眼——独立风控真的就绪了就摘掉附加判活、记一行
            verdict = self._ready(now)
            if verdict.ok:
                self._release(verdict, log, after_expiry=True)
            return False
        if not self._begun:
            self._begun = True
            log(f"冷启动等待独立风控就绪 magic={self._magic}：账户上本 magic 零持仓、"
                "零挂单，执行日志没有待恢复的未决项——第一次策略决策之前先等独立风控"
                "完成一轮账户检查"
                f"（上限 {self._limit_s:.0f} 秒；等待期间每轮照常轮询执行器、写心跳，"
                "不消费网格点）")
        verdict = self._ready(now)
        if verdict.ok:
            self._release(verdict, log, after_expiry=False)
            return False
        if self.elapsed_s >= self._limit_s:
            self._state = "expired"
            log(f"冷启动等待到期 magic={self._magic}：{self._limit_s:.0f} 秒内独立风控"
                f"未就绪（{verdict.reason}）——不再等：网格点照常评估，独立风控"
                "就绪之前开仓腿一律被风控闸门拒绝（告警 RISK_HEALTH、RISK_REJECT），"
                "被拒的决策只消费一次；平仓不受影响")
            return False
        return True
