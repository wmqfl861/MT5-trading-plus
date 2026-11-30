"""T209（第二十三轮施工计划 §2.2，D111）：网关不拉起终端。

- 调 initialize 之前先确认终端进程在运行；不在就抛 TerminalNotConnectedError
  （NotConnectedError 的子类），initialize 一次也不调。启动的 connect() 和
  重连走同一条路。
- 探测在进程内完成（ctypes），不起子进程；做成可注入的接口。
- 启动时终端没就绪按断线处理：有心跳、有 DISCONNECTED 段，不写 fatal halt，
  连续 15 分钟以 78 退出。
- 运行器每个决策轮读 terminal_info()；终端不允许算法交易时本轮不决策、不开仓。
- 告警定类：TerminalNotConnectedError 归记录类；ALGO_TRADING_DISABLED 归异常类。
- 日报这类一次性脚本用同一个网关，终端不在时不调 initialize。

真实的进程探测只在标了 real_terminal_probe 的测试里跑；其余测试的终端探针由
tests/conftest.py 换成"在运行"。
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
import time
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from mt5gw import connection as gw_connection
from mt5gw.config import GatewayConfig
from mt5gw.connection import MT5Connection
from mt5gw.errors import NotConnectedError, TerminalNotConnectedError
from mt5gw.terminal import _same_image, terminal_running
from mt5live.terminal_guard import (ALERT_ALGO_TRADING_DISABLED, ALERT_ALGO_TRADING_RESTORED,
                                    ATTEMPT_MARGIN, AlgoTradingWatch, wait_for_gateway)
from mt5live.monitor import DISCONNECT_EXIT_RC, DISCONNECT_LIMIT_S, read_alerts, write_role_heartbeat

from tests.fakes import FakeMT5, TerminalInfo
from tests.fakes_live import FakeBroker, bars_from_df, boundary_open, grid_bars, \
    risk_is_ready
from tests.test_t141_disconnect import (MAGIC, RISK_TOML, SESSIONS_TOML, VirtClock, _DownGateway,
                                        _fake_datetime, _keep_runner_alive, _real_mode_env, _write,
                                        virt0)

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)
ABSENT = "MT5 终端进程不在：未调用 initialize（终端只由看护任务或维护窗内的人工操作启动，T209）"


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"{name[:-3]}_t209", ROOT / "scripts" / name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def kinds(live_dir) -> list[str]:
    return [alert.kind for alert in read_alerts(str(live_dir))]


# --------------------------------------------------------------- 进程内探针

def test_same_image_allows_for_case_and_separators_only():
    # (short names and links are resolved on disk: covered by the real-probe tests below)
    assert _same_image(r"C:\MT5 Demo\terminal64.exe", r"c:\mt5 demo\TERMINAL64.EXE")
    assert _same_image(r"C:\MT5 Demo\terminal64.exe", "C:/MT5 Demo/./terminal64.exe")
    assert not _same_image(r"C:\MT5\terminal64.exe", r"C:\MT5_B1\terminal64.exe")
    assert not _same_image("", r"C:\MT5\terminal64.exe") and not _same_image(None, "x")


def test_the_probe_looks_for_the_file_name_as_spelled_and_as_resolved(monkeypatch, tmp_path):
    """The configuration may spell the terminal's file with an 8.3 short name (TERMIN~1.EXE) while
    the process table lists the name it was started under (terminal64.exe): the name filter must
    look for the name as spelled and for the resolved one. The other direction -- a terminal that
    was started through its short name -- is recognised by neither the probe nor the keeper; the
    runbook says not to start it that way."""
    from mt5gw import terminal

    assert terminal._candidate_names(r"C:\MT5\terminal64.exe") == ["terminal64.exe"]
    real = tmp_path / "MetaTrader 5" / "terminal64.exe"
    real.parent.mkdir()
    real.write_bytes(b"x")
    monkeypatch.setattr(terminal.os.path, "realpath", lambda path, *a, **k: str(real))
    assert terminal._candidate_names(r"C:\MT5~1\TERMIN~1.EXE") == ["TERMIN~1.EXE", "terminal64.exe"]
    seen = []
    monkeypatch.setattr(terminal, "_pids_named", lambda name: seen.append(name) or [])
    monkeypatch.setattr(terminal, "_kernel", lambda: (_ for _ in ()).throw(OSError("no kernel32")))
    assert terminal_running(r"C:\MT5~1\TERMIN~1.EXE") is False
    assert seen == ["TERMIN~1.EXE", "terminal64.exe"]


@pytest.mark.real_terminal_probe
def test_real_probe_recognizes_this_process_and_no_other_path(tmp_path):
    from mt5gw import terminal

    kernel, wintypes = terminal._kernel()
    image = terminal._image_path(kernel, wintypes, os.getpid())
    assert image                                       # the test process can be queried
    assert terminal_running(image) is True
    assert terminal_running(image.upper()) is True     # case-insensitive
    assert terminal_running(image.replace("\\", "/")) is True
    assert terminal_running(str(tmp_path / "terminal64.exe")) is False   # nothing runs from here
    assert terminal_running("") is False and terminal_running(None) is False


def test_probe_says_no_off_windows(monkeypatch):
    from mt5gw import terminal

    monkeypatch.setattr(terminal.os, "name", "posix")
    assert terminal_running(sys.executable) is False   # not Windows


def test_probe_says_no_when_the_query_itself_fails(monkeypatch):
    from mt5gw import terminal

    monkeypatch.setattr(terminal, "_pids_named", lambda name: [1, 2])
    monkeypatch.setattr(terminal, "_kernel", lambda: (_ for _ in ()).throw(OSError("no kernel32")))
    assert terminal_running(sys.executable) is False   # the query itself failed


def test_probe_stays_inside_the_process_and_touches_no_terminal_api():
    tree = ast.parse((ROOT / "src" / "mt5gw" / "terminal.py").read_text(encoding="utf-8"))
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert imported <= {"__future__", "ctypes", "ntpath", "os"}, imported
    called = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
              and isinstance(node.func, ast.Attribute)}
    assert not called & {"Popen", "system", "run", "check_output", "initialize"}, called


def test_the_real_terminal_package_cannot_be_loaded_by_a_test(monkeypatch):
    """tests/conftest.py 的守卫：装着真实 MetaTrader5 包的机器上，import 它的测试直接失败，
    不是 skip（pytest.importorskip 只接 ImportError）。替身靠 sys.modules 或 mt5_module= 注入，
    不走到这里。"""
    import importlib
    import importlib.machinery
    if importlib.machinery.PathFinder.find_spec("MetaTrader5") is None:
        pytest.skip("this machine has no real MetaTrader5 package to refuse")
    monkeypatch.delitem(sys.modules, "MetaTrader5", raising=False)
    with pytest.raises(RuntimeError, match="MetaTrader5"):
        importlib.import_module("MetaTrader5")
    assert "MetaTrader5" not in sys.modules                 # a refused import leaves no half-made module


def test_no_test_builds_a_connection_without_saying_where_mt5_and_the_terminal_come_from():
    """Four ways a test can pass only on a machine that happens to have a terminal64.exe running:

    - In a child process: the suite's stand-in for the terminal probe cannot reach it, so a
      connection built in `sys.executable` source must pass `terminal_running=` (CI #389, shard 2:
      nine tests in test_t110_deadline.py).
    - A child-process source that loads an entry script, or imports mt5gw/mt5live, reaches the
      real probe the same way and must set `TERMINAL_PROBE` itself (CI #401: the daily report's
      deadline test exited 3 instead of 75).
    - Anywhere: a connection built without `mt5_module=` imports the real package in the venv; a
      connect() on it would reach a real terminal. `MT5Gateway.from_config_file` included.
    """
    offenders = []
    for path in sorted((ROOT / "tests").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        spawns_children = "sys.executable" in text and "subprocess" in text and path != Path(__file__)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)   # other files' child-process sources
            tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                if name in ("MT5Connection", "MT5Gateway", "from_config_file"):
                    segment = ast.get_source_segment(text, node) or ""
                    if "mt5_module=" not in segment:
                        offenders.append(f"{path.name}:{node.lineno} {name} without mt5_module=")
            elif spawns_children and isinstance(node, ast.Constant) and isinstance(node.value, str):
                source = node.value
                lines = source.splitlines()
                for index, line in enumerate(lines):
                    if "MT5Connection(" in line or "MT5Gateway(" in line:
                        statement = line + (lines[index + 1] if index + 1 < len(lines) else "")
                        if "mt5_module=" not in statement and "terminal_running" not in statement:
                            offenders.append(f"{path.name}:{node.lineno} child-process source without the probe")
                if "TERMINAL_PROBE" in source or "terminal_running" in source or "import" not in source:
                    continue
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", SyntaxWarning)
                        inner = ast.parse(source)
                except SyntaxError:
                    continue
                entry_scripts = ("live_daily_report.py", "live_runner.py", "risk_process.py", "live_reconcile.py")

                def reaches_gateway(item):
                    if isinstance(item, ast.ImportFrom):
                        return (item.module or "").split(".")[0] in ("mt5gw", "mt5live")
                    if isinstance(item, ast.Import):
                        return any(alias.name.split(".")[0] in ("mt5gw", "mt5live") for alias in item.names)
                    return isinstance(item, ast.Constant) and isinstance(item.value, str) \
                        and item.value.endswith(entry_scripts)
                if any(reaches_gateway(item) for item in ast.walk(inner)):
                    offenders.append(f"{path.name}:{node.lineno} child-process source reaches the gateway without the probe")
    assert offenders == [], offenders


# ------------------------------------------------- 网关：终端不在就不 initialize

def make_conn(probe, fake=None, monotonic=None, **options):
    options = {"terminal_path": r"C:\MT5 Demo\terminal64.exe", **options}
    fake = fake or FakeMT5()
    return MT5Connection(GatewayConfig(**options), mt5_module=fake, terminal_running=probe,
                         monotonic=monotonic or time.monotonic), fake


def test_initialize_is_not_called_while_the_terminal_process_is_absent():
    conn, fake = make_conn(lambda path: False)
    with pytest.raises(TerminalNotConnectedError) as stopped:
        conn.connect()
    assert isinstance(stopped.value, NotConnectedError)
    assert "NotConnectedError" in type(stopped.value).__name__    # T210 的定类按这个子串
    assert fake.calls("initialize") == 0 and conn.connected is False


def test_initialize_is_called_once_with_the_configured_path_when_the_terminal_is_there():
    seen = []
    conn, fake = make_conn(lambda path: seen.append(path) or True)
    conn.connect()
    assert seen == [r"C:\MT5 Demo\terminal64.exe"]
    assert fake.calls("initialize") == 1 and conn.connected is True


def test_a_failing_probe_counts_as_absent_and_says_that_the_probe_failed():
    def broken(path):
        raise OSError("snapshot failed")
    conn, fake = make_conn(broken)
    with pytest.raises(TerminalNotConnectedError) as stopped:
        conn.connect()
    assert fake.calls("initialize") == 0
    # "the terminal is absent" and "the probe itself failed" do not read the same: the second does not heal
    assert "探测出错：OSError" in str(stopped.value) and "snapshot failed" not in str(stopped.value)


@pytest.mark.real_terminal_probe
def test_the_real_probe_blocks_initialize_for_a_terminal_that_is_not_running(tmp_path):
    fake = FakeMT5()
    conn = MT5Connection(GatewayConfig(terminal_path=str(tmp_path / "terminal64.exe")), mt5_module=fake)
    with pytest.raises(TerminalNotConnectedError):
        conn.connect()
    assert fake.calls("initialize") == 0


def test_reconnect_neither_initializes_while_absent_nor_hammers_inside_the_backoff_window():
    state, clock = {"running": True}, {"t": 1000.0}
    conn, fake = make_conn(lambda path: state["running"], monotonic=lambda: clock["t"])
    conn.connect()
    fake.terminal_info_value = None                     # IPC 不通：终端进程退出了
    state["running"] = False
    with pytest.raises(NotConnectedError) as stopped:
        conn.call(fake.symbol_info_tick, "EURUSD")
    assert "TerminalNotConnectedError" in str(stopped.value)
    assert fake.calls("initialize") == 1                 # 还是启动那一次
    with pytest.raises(NotConnectedError) as waiting:
        conn.call(fake.symbol_info_tick, "EURUSD")       # 退避窗口内：如实抛断线
    assert "退避" in str(waiting.value) and fake.calls("initialize") == 1
    clock["t"] += 61.0                                   # 过了退避窗口
    state["running"] = True                              # 看护任务把终端拉起来了
    fake.terminal_info_value = TerminalInfo(connected=True, trade_allowed=True)
    fake.set_behavior("symbol_info_tick", value=1.5)
    assert conn.call(fake.symbol_info_tick, "EURUSD") == 1.5
    assert fake.calls("initialize") == 2


# ------------------------------------------------------- 启动时终端还没起来

class _LateGateway(_DownGateway):
    """前 failures 次 connect() 抛 TerminalNotConnectedError，之后连上。"""

    def __init__(self, broker, failures=0):
        super().__init__(broker)
        self._failures = failures
        self.connect_calls = 0
        self._connected = False

    @property
    def connected(self):
        return self._connected

    def connect(self):
        self.connect_calls += 1
        if self.connect_calls <= self._failures:
            raise TerminalNotConnectedError(ABSENT)
        self._connected = True


def test_startup_wait_keeps_the_heartbeat_and_the_disconnected_segment_then_connects(tmp_path):
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=2)
    beats, waits, logs = [], [], []
    rc = wait_for_gateway(gw, str(tmp_path), f"runner-{MAGIC}", lambda: beats.append(1),
                          retry_s=7, sleep=waits.append, log=logs.append)
    assert rc is None and gw.connected and gw.connect_calls == 3
    assert len(beats) == 2 and waits == [7, 7]          # 每次连不上：写一次心跳、等一个间隔
    alerts = read_alerts(str(tmp_path))
    assert [alert.kind for alert in alerts] == ["DISCONNECTED", "DISCONNECTED"]
    assert "TerminalNotConnectedError" in alerts[0].message and "恢复连接" in alerts[1].message
    assert all("等待交易终端" in line for line in logs) and len(logs) == 2
    assert not (tmp_path / "halt.json").exists()


def test_startup_wait_gives_up_with_the_dedicated_exit_code_and_no_halt(tmp_path):
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=10 ** 6)
    clock = {"t": 1000.0}

    def sleep(seconds):
        clock["t"] += seconds

    rc = wait_for_gateway(gw, str(tmp_path), "risk", lambda: None, retry_s=60,
                          clock=lambda: clock["t"], sleep=sleep, log=lambda line: None)
    assert rc == DISCONNECT_EXIT_RC and gw.connect_calls == 16
    marker = json.loads((tmp_path / "disconnect-exit-risk.json").read_text(encoding="utf-8"))
    assert (marker["component"], marker["rc"], marker["reason"]) == ("risk", 78, "disconnect_timeout")
    assert marker["duration_s"] >= 900 and "TerminalNotConnectedError" in marker["last_error"]
    assert not (tmp_path / "halt.json").exists()
    assert "退出码" in read_alerts(str(tmp_path))[-1].message


def test_startup_wait_also_stops_on_the_number_of_attempts_when_the_clock_does_not_move(tmp_path):
    """900 秒 / 60 秒 + 2 = 17 次是上限；时钟不走时第 18 次尝试之后停下来，同一个退出码、同一个标记。"""
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=10 ** 6)

    def sleep(seconds):
        pass                                            # the injected clock never advances

    rc = wait_for_gateway(gw, str(tmp_path), "risk", lambda: None, retry_s=60,
                          clock=lambda: 1000.0, sleep=sleep, log=lambda line: None)
    assert rc == DISCONNECT_EXIT_RC and gw.connect_calls == 18
    marker = json.loads((tmp_path / "disconnect-exit-risk.json").read_text(encoding="utf-8"))
    assert (marker["rc"], marker["duration_s"]) == (78, 0.0)
    assert "按次数上限停止" in marker["last_error"]
    assert not (tmp_path / "halt.json").exists()


def test_startup_wait_connects_once_and_writes_nothing_when_the_terminal_is_there(tmp_path):
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=0)
    rc = wait_for_gateway(gw, str(tmp_path), "risk", lambda: pytest.fail("no heartbeat needed"),
                          sleep=lambda seconds: pytest.fail("no sleep"))
    assert rc is None and gw.connected and gw.connect_calls == 1
    assert read_alerts(str(tmp_path)) == ()                 # 一次就连上：没有断线段，不写告警


def test_any_other_startup_exception_still_propagates(tmp_path):
    class _Sentinel(Exception):
        pass

    class _BrokenGateway(_LateGateway):
        def connect(self):
            raise _Sentinel("已通过点差模型检查，到达网关连接")

    with pytest.raises(_Sentinel):
        wait_for_gateway(_BrokenGateway(FakeBroker("XAUUSD")), str(tmp_path), "risk", lambda: None)
    assert read_alerts(str(tmp_path)) == ()                 # 不是断线：不进降级段，照旧是启动失败


def test_startup_wait_takes_the_sleep_function_at_call_time(tmp_path, monkeypatch):
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=1)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    assert wait_for_gateway(gw, str(tmp_path), "risk", lambda: None, retry_s=0, log=lambda line: None) is None


def _sleeper(virt, stop_after, live=None):
    """替换 time.sleep：每睡一次推进虚拟钟 30 秒；到第 stop_after 次用 KeyboardInterrupt 收尾。
    给了 live 就按虚拟墙钟写新鲜的运行器心跳（风控据此判活）。"""
    real_sleep, step = time.sleep, {"n": 0}

    def fake_sleep(seconds):
        step["n"] += 1
        virt.advance(30)
        if live is not None:
            _keep_runner_alive(str(live), virt)
        if step["n"] >= stop_after:
            raise KeyboardInterrupt
        real_sleep(0)

    return fake_sleep


def test_risk_process_waits_for_the_terminal_at_startup_without_a_fatal_halt(tmp_path, monkeypatch):
    mod = load_script("risk_process.py")
    live = tmp_path / "live"
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=2)
    monkeypatch.setattr(mod, "_open_gateway", lambda cfg: gw)
    virt = VirtClock(datetime(2026, 11, 9, 12, 0, 0))
    monkeypatch.setattr(mod, "datetime", _fake_datetime(virt))
    monkeypatch.setattr(mod, "_mono", virt.mono_fn)
    beats = []
    monkeypatch.setattr(mod, "write_role_heartbeat", lambda *a, **k: beats.append(virt.mono))
    sleeper = _sleeper(virt, stop_after=5, live=live)
    monkeypatch.setattr(time, "sleep", sleeper)
    rc = mod.main(["--config", _write(tmp_path / "risk.toml", RISK_TOML), "--data-dir", str(tmp_path),
                   "--loop", "--interval", "30",
                   "--sessions-config", _write(tmp_path / "sessions.toml", SESSIONS_TOML)])
    assert rc == 0                                       # 不是 78，也不是 fatal
    assert gw.connect_calls == 3 and beats[:2] == [1000.0, 1030.0]   # 等待期间每 30 秒写一次角色心跳
    assert len(beats) > 2                                # 连上以后主循环照写
    assert kinds(live)[:2] == ["DISCONNECTED", "DISCONNECTED"]
    assert not (live / "halt.json").exists() and not (live / "disconnect-exit-risk.json").exists()
    assert not list(live.glob("loop-exit-*.json"))


def test_risk_process_exits_with_78_when_the_terminal_never_comes_at_startup(tmp_path, monkeypatch):
    mod = load_script("risk_process.py")
    live = tmp_path / "live"
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=10 ** 6)
    monkeypatch.setattr(mod, "_open_gateway", lambda cfg: gw)
    virt = VirtClock(datetime(2026, 11, 9, 12, 0, 0))
    monkeypatch.setattr(mod, "datetime", _fake_datetime(virt))
    monkeypatch.setattr(mod, "_mono", virt.mono_fn)
    monkeypatch.setattr(mod, "write_role_heartbeat", lambda *a, **k: None)
    monkeypatch.setattr(time, "sleep", _sleeper(virt, stop_after=10 ** 6))
    rc = mod.main(["--config", _write(tmp_path / "risk.toml", RISK_TOML), "--data-dir", str(tmp_path),
                   "--loop", "--interval", "30",
                   "--sessions-config", _write(tmp_path / "sessions.toml", SESSIONS_TOML)])
    assert rc == DISCONNECT_EXIT_RC and gw.connect_calls == 31
    marker = json.loads((live / "disconnect-exit-risk.json").read_text(encoding="utf-8"))
    assert (marker["rc"], marker["duration_s"] >= 900) == (78, True)
    assert json.loads((live / "exit-risk.json").read_text(encoding="utf-8"))["rc"] == 78
    assert not (live / "halt.json").exists()


def test_reconcile_waits_for_the_terminal_at_startup_without_a_fatal_halt(tmp_path, monkeypatch):
    from mt5live.reconcile import Intent, write_intent

    mod = load_script("live_reconcile.py")
    live = tmp_path / "live"
    live.mkdir(parents=True)
    write_intent(str(live / f"expected-{MAGIC}.json"), Intent(
        symbol="XAUUSD", magic=MAGIC, side="buy", volume=0.0, status="confirmed", cause="test", ts=virt0()))
    gw = _LateGateway(FakeBroker("XAUUSD"), failures=2)
    monkeypatch.setattr(mod, "_open_gateway", lambda cfg: gw)
    virt = VirtClock(datetime(2026, 11, 9, 12, 0, 0))
    monkeypatch.setattr(mod, "datetime", _fake_datetime(virt))
    monkeypatch.setattr(mod, "_mono", virt.mono_fn)
    beats = []
    monkeypatch.setattr(mod, "write_role_heartbeat", lambda *a, **k: beats.append(1))
    monkeypatch.setattr(time, "sleep", _sleeper(virt, stop_after=5))
    rc = mod.main(["--data-dir", str(tmp_path), "--loop", "--interval", "30"])
    assert rc == 0 and gw.connect_calls == 3 and beats[:2] == [1, 1]
    assert len(beats) > 2                                # 连上以后主循环照写
    assert kinds(live)[:2] == ["DISCONNECTED", "DISCONNECTED"]
    assert not (live / "halt.json").exists() and not (live / "disconnect-exit-reconcile.json").exists()


def test_runner_waits_for_the_terminal_at_startup_without_a_fatal_halt(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lockshome"))
    mod = load_script("live_runner.py")
    t1 = datetime(2026, 10, 28, 10, 0, 7)
    broker = FakeBroker("XAUUSD")
    broker.set_bars("XAUUSD", "M1", bars_from_df(grid_bars(boundary_open(t1, tf_seconds=60),
                                                           tf_seconds=60, last="up")))
    broker.quote_time = t1
    gw = _LateGateway(broker, failures=2)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", staticmethod(lambda p: gw))
    monkeypatch.setattr(mod, "now_utc", lambda: t1)
    env = _real_mode_env(tmp_path)
    live = Path(env["live_dir"])
    write_role_heartbeat(str(live), "risk", interval=600.0, now=t1)
    monkeypatch.setattr(time, "sleep", _sleeper(VirtClock(t1), stop_after=3))   # 两次等待 + 第一轮
    rc = mod.main(["--config", env["config"], "--loop", "--no-spread-gate",
                   "--risk-config", env["risk"], "--sessions-config", env["sessions"],
                   "--gateway-config", _write(tmp_path / "gw.json", "{}"), "--poll-interval", "0.1"])
    assert rc == 0 and gw.connect_calls == 3
    assert kinds(live)[:2] == ["DISCONNECTED", "DISCONNECTED"]
    heartbeat = json.loads((live / f"heartbeat-{MAGIC}.json").read_text(encoding="utf-8"))
    assert heartbeat["runner_alive"] is True
    assert not (live / "halt.json").exists()


def test_the_startup_wait_uses_one_heartbeat_writer_however_many_attempts(tmp_path, monkeypatch):
    """启动等待无论试多少次，心跳写入器只建两个：等待用一个，主循环用一个。以前每试一次新建一个。"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lockshome"))
    mod = load_script("live_runner.py")
    t1 = datetime(2026, 10, 28, 10, 0, 7)
    broker = FakeBroker("XAUUSD")
    broker.set_bars("XAUUSD", "M1", bars_from_df(grid_bars(boundary_open(t1, tf_seconds=60),
                                                           tf_seconds=60, last="up")))
    broker.quote_time = t1
    gw = _LateGateway(broker, failures=5)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", staticmethod(lambda p: gw))
    monkeypatch.setattr(mod, "now_utc", lambda: t1)
    real_writer, built = mod.HeartbeatWriter, []
    monkeypatch.setattr(mod, "HeartbeatWriter", lambda *a, **k: built.append(1) or real_writer(*a, **k))
    env = _real_mode_env(tmp_path)
    live = Path(env["live_dir"])
    write_role_heartbeat(str(live), "risk", interval=600.0, now=t1)
    monkeypatch.setattr(time, "sleep", _sleeper(VirtClock(t1), stop_after=6))   # 五次等待 + 第一轮
    rc = mod.main(["--config", env["config"], "--loop", "--no-spread-gate",
                   "--risk-config", env["risk"], "--sessions-config", env["sessions"],
                   "--gateway-config", _write(tmp_path / "gw.json", "{}"), "--poll-interval", "0.1"])
    assert rc == 0 and gw.connect_calls == 6
    assert kinds(live)[0] == "DISCONNECTED"                     # 确实经过了启动等待
    assert built == [1, 1]


def test_runner_exits_with_78_when_the_terminal_never_comes_at_startup(tmp_path, monkeypatch):
    """耗尽的路径：返回 78 之前释放临时锁、关闭网关；留下断线退出的标记，不写 halt。"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lockshome"))
    mod = load_script("live_runner.py")
    t1 = datetime(2026, 10, 28, 10, 0, 7)
    broker = FakeBroker("XAUUSD")
    gw = _LateGateway(broker, failures=10 ** 6)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", staticmethod(lambda p: gw))
    monkeypatch.setattr(mod, "now_utc", lambda: t1)
    env = _real_mode_env(tmp_path)
    live = Path(env["live_dir"])
    write_role_heartbeat(str(live), "risk", interval=600.0, now=t1)
    sleeps = []
    monkeypatch.setattr(time, "sleep", lambda seconds: sleeps.append(seconds))
    rc = mod.main(["--config", env["config"], "--loop", "--no-spread-gate",
                   "--risk-config", env["risk"], "--sessions-config", env["sessions"],
                   "--gateway-config", _write(tmp_path / "gw.json", "{}"), "--poll-interval", "60"])
    assert rc == DISCONNECT_EXIT_RC and len(sleeps) == int(DISCONNECT_LIMIT_S / 60) + ATTEMPT_MARGIN   # the clock is the real one: the cap stops it
    marker = json.loads((live / f"disconnect-exit-runner-{MAGIC}.json").read_text(encoding="utf-8"))
    assert (marker["rc"], marker["component"]) == (78, f"runner-{MAGIC}")
    assert json.loads((live / f"exit-runner-{MAGIC}.json").read_text(encoding="utf-8"))["rc"] == 78
    assert not (live / "halt.json").exists() and broker.market_orders == []
    # the lock given up before returning: the same runner can start again in the same data directory
    again = _LateGateway(FakeBroker("XAUUSD"), failures=0)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", staticmethod(lambda p: again))
    monkeypatch.setattr(time, "sleep", _sleeper(VirtClock(t1), stop_after=1))
    assert mod.main(["--config", env["config"], "--loop", "--no-spread-gate",
                     "--risk-config", env["risk"], "--sessions-config", env["sessions"],
                     "--gateway-config", _write(tmp_path / "gw.json", "{}"), "--poll-interval", "60"]) == 0


# --------------------------------------------- 终端不允许算法交易：本轮不开仓

class _InfoGateway:
    def __init__(self, infos):
        self.infos = list(infos)
        self.reads = 0

    def terminal_info(self):
        self.reads += 1
        item = self.infos.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _terminal(trade_allowed=True, tradeapi_disabled=False):
    return SimpleNamespace(trade_allowed=trade_allowed, tradeapi_disabled=tradeapi_disabled)


def test_algo_trading_watch_blocks_the_round_and_announces_only_changes(tmp_path):
    gw = _InfoGateway([_terminal(), _terminal(trade_allowed=False), _terminal(trade_allowed=False),
                       _terminal(tradeapi_disabled=True), _terminal()])
    watch = AlgoTradingWatch(gw, str(tmp_path))
    assert [watch.allowed(NOW) for _ in range(5)] == [True, False, False, False, True]
    assert gw.reads == 5                                  # 每个决策轮读一次
    assert kinds(tmp_path) == [ALERT_ALGO_TRADING_DISABLED, ALERT_ALGO_TRADING_RESTORED]


def test_algo_trading_watch_announces_a_terminal_that_starts_forbidden(tmp_path):
    watch = AlgoTradingWatch(_InfoGateway([_terminal(trade_allowed=False), _terminal()]), str(tmp_path))
    assert [watch.allowed(NOW), watch.allowed(NOW)] == [False, True]
    assert kinds(tmp_path) == [ALERT_ALGO_TRADING_DISABLED, ALERT_ALGO_TRADING_RESTORED]


@pytest.mark.parametrize("dead", [None, RuntimeError("ipc broke"), TimeoutError("ipc timed out")])
def test_algo_trading_watch_hands_a_dead_ipc_to_the_caller_as_not_connected(tmp_path, dead):
    watch = AlgoTradingWatch(_InfoGateway([dead, _terminal()]), str(tmp_path))
    with pytest.raises(NotConnectedError) as stopped:
        watch.allowed(NOW)
    if isinstance(dead, Exception):
        assert type(dead).__name__ in str(stopped.value)   # 原来的类名要留下，不换成一句固定文案
    assert kinds(tmp_path) == []                         # 不误报成"算法交易被关"


def test_a_gateway_without_terminal_info_is_not_passed(tmp_path):
    """No stand-in branch: a gateway that lacks the method is the wrong gateway, and the check
    must not vanish silently if MT5Gateway.terminal_info is ever renamed or dropped."""
    class Bare:
        pass
    with pytest.raises(AttributeError):
        AlgoTradingWatch(Bare(), str(tmp_path)).allowed(NOW)
    assert kinds(tmp_path) == []


def test_the_real_gateway_has_terminal_info_and_the_watch_reads_both_fields_through_it(tmp_path, monkeypatch):
    from mt5gw import MT5Gateway

    assert callable(getattr(MT5Gateway, "terminal_info", None))       # the method the watch relies on
    fake = FakeMT5()
    gw = MT5Gateway(GatewayConfig(terminal_path=str(tmp_path / "terminal64.exe")), mt5_module=fake)
    gw.connect()                                          # the suite's stand-in takes the terminal as present
    reads, real = [], gw.terminal_info
    monkeypatch.setattr(gw, "terminal_info", lambda: reads.append(1) or real())
    watch = AlgoTradingWatch(gw, str(tmp_path))

    def terminal(*, trade_allowed=True, tradeapi_disabled=False):
        fake.terminal_info_value = SimpleNamespace(connected=True, trade_allowed=trade_allowed,
                                                   tradeapi_disabled=tradeapi_disabled)

    terminal()
    assert watch.allowed(NOW) is True                    # read through the real gateway, under its deadline
    terminal(trade_allowed=False)
    assert watch.allowed(NOW) is False                   # the button is off
    terminal(tradeapi_disabled=True)
    assert watch.allowed(NOW) is False                   # the broker disabled the API
    assert len(reads) == 3                                # once per decision round, nothing else
    assert kinds(tmp_path) == [ALERT_ALGO_TRADING_DISABLED]
    gw.shutdown()


def test_a_gateway_without_terminal_info_trades_nothing_and_writes_no_heartbeat(tmp_path, monkeypatch, capsys):
    """网关问不到算法交易开关时，运行器每轮停在"决策侧异常"分支：不决策、不下单、一轮完整心跳也不写，
    自己不发告警、不写 halt、不退出。失败关闭靠的正是"不写心跳"——风控按心跳超时发现并停机（那不在
    运行器进程里）。将来若让决策异常轮也写心跳，就成了心跳新鲜、不下单、不告警。
    真实的 MT5Gateway 有 terminal_info()（上一条测试）；替身的基类也有，这里把它拿掉。"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lockshome"))
    mod = load_script("live_runner.py")
    t1 = datetime(2026, 10, 28, 10, 0, 7)
    clock = {"now": t1}
    broker = FakeBroker("XAUUSD")
    broker.set_bars("XAUUSD", "M1", bars_from_df(grid_bars(boundary_open(t1, tf_seconds=60),
                                                           tf_seconds=60, last="up")))
    broker.quote_time = t1
    gw = _LateGateway(broker)
    gw._connected = True
    monkeypatch.delattr(_DownGateway, "terminal_info", raising=False)
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", staticmethod(lambda p: gw))
    monkeypatch.setattr(mod, "now_utc", lambda: clock["now"])
    decided = []
    monkeypatch.setattr(mod.SignalRunner, "decide", lambda self: decided.append(1))
    env = _real_mode_env(tmp_path)
    live = Path(env["live_dir"])
    write_role_heartbeat(str(live), "risk", interval=600.0, now=t1)
    beat = live / f"heartbeat-{MAGIC}.json"
    beat.write_text('{"sentinel": 1}', encoding="utf-8")       # 预置一份：运行器一轮也不该改写它
    real_sleep, step = time.sleep, {"n": 0}

    def fake_sleep(seconds):
        step["n"] += 1
        if step["n"] == 3:
            raise KeyboardInterrupt
        real_sleep(0)

    monkeypatch.setattr(time, "sleep", fake_sleep)
    rc = mod.main(["--config", env["config"], "--loop", "--no-spread-gate",
                   "--risk-config", env["risk"], "--sessions-config", env["sessions"],
                   "--gateway-config", _write(tmp_path / "gw.json", "{}"), "--poll-interval", "0.1"])
    assert rc == 0                                             # 不退出
    assert decided == []                                       # 不决策
    assert broker.market_orders == []                          # 不下单
    assert beat.read_text(encoding="utf-8") == '{"sentinel": 1}'   # 一轮完整心跳也不写
    assert not (live / "halt.json").exists()
    assert kinds(live) == []                                   # 自己不发告警
    out = capsys.readouterr().out
    assert "决策异常：AttributeError" in out and "loop_completed" not in out


class _AlgoGateway(_LateGateway):
    def terminal_info(self):
        return _terminal(self.state.get("algo", True))


def test_runner_neither_decides_nor_opens_while_the_terminal_forbids_algo_trading(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lockshome"))
    mod = load_script("live_runner.py")
    t1 = datetime(2026, 10, 28, 10, 0, 7)
    clock = {"now": t1}
    broker = FakeBroker("XAUUSD")
    broker.set_bars("XAUUSD", "M1", bars_from_df(grid_bars(boundary_open(t1, tf_seconds=60),
                                                           tf_seconds=60, last="up")))
    broker.quote_time = t1
    gw = _AlgoGateway(broker)
    gw._connected = True
    gw.state["algo"] = False
    monkeypatch.setattr("mt5gw.MT5Gateway.from_config_file", staticmethod(lambda p: gw))
    monkeypatch.setattr(mod, "now_utc", lambda: clock["now"])
    env = _real_mode_env(tmp_path)
    live = Path(env["live_dir"])
    write_role_heartbeat(str(live), "risk", interval=600.0, now=t1)
    # T222：全新启动的常驻运行器第一次决策之前要等独立风控完成一轮有效检查——
    # 终端恢复后的下一轮就要开仓，先把"已就绪"的现场搭好（tests/fakes_live.risk_is_ready）
    risk_is_ready(monkeypatch, str(live), now=t1, magic=MAGIC)
    real_sleep, step = time.sleep, {"n": 0}
    t2 = t1 + timedelta(seconds=80)

    def fake_sleep(seconds):
        step["n"] += 1
        if step["n"] == 1:
            assert broker.market_orders == []             # 被拦的那一轮没有发单
            clock["now"] = t2
            gw.state["algo"] = True
            broker.set_bars("XAUUSD", "M1", bars_from_df(grid_bars(boundary_open(t2, tf_seconds=60),
                                                                    tf_seconds=60, last="up")))
            broker.quote_time = t2
        elif step["n"] == 2:
            raise KeyboardInterrupt
        real_sleep(0)

    monkeypatch.setattr(time, "sleep", fake_sleep)
    rc = mod.main(["--config", env["config"], "--loop", "--no-spread-gate",
                   "--risk-config", env["risk"], "--sessions-config", env["sessions"],
                   "--gateway-config", _write(tmp_path / "gw.json", "{}"), "--poll-interval", "0.1"])
    assert rc == 0
    assert len(broker.market_orders) == 1                 # 下一轮恢复正常开仓
    out = capsys.readouterr().out
    assert "algo_trading_disabled" in out
    assert kinds(live) == [ALERT_ALGO_TRADING_DISABLED, ALERT_ALGO_TRADING_RESTORED]
    assert json.loads((live / f"heartbeat-{MAGIC}.json").read_text(encoding="utf-8"))["last_error"] is None


# --------------------------------------------------------------- 告警定类

def test_terminal_absent_alerts_are_recorded_and_algo_disabled_is_an_anomaly():
    mod = load_script("demo_check.py")
    assert "TerminalNotConnectedError" in mod.BROKER_UNAVAILABLE_RECORDED_MARKS
    assert mod._broker_unavailable_recorded(f"blocked_broker_unavailable：TerminalNotConnectedError: {ABSENT}")
    assert "ALGO_TRADING_DISABLED" in mod.FORMAL_ANOMALY_ALERTS
    assert "ALGO_TRADING_RESTORED" in mod.FORMAL_RECORDED_ALERTS
    assert mod.FORMAL_ANOMALY_ALERTS.isdisjoint(mod.FORMAL_RECORDED_ALERTS)


def test_the_subclass_name_keeps_the_substring_the_classifier_matches_on():
    assert issubclass(TerminalNotConnectedError, NotConnectedError)
    assert "NotConnectedError" in TerminalNotConnectedError.__name__


# ------------------------------------------- 一次性脚本：同一个网关，不拉起终端

def test_daily_report_never_launches_the_terminal(tmp_path, monkeypatch):
    fake = FakeMT5()
    fake.set_behavior("account_info", SimpleNamespace(
        login=123456, server="Fake-Server", company="Fake-Broker", currency="USD", balance=10000.0,
        equity=10000.0, margin=0.0, margin_free=10000.0, profit=0.0, leverage=100, margin_mode=2,
        trade_mode=0))
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    report = load_script("live_daily_report.py")
    config = tmp_path / "gateway.json"
    config.write_text(json.dumps({"allow_live_trading": False}), encoding="utf-8")
    monkeypatch.setattr(gw_connection, "TERMINAL_PROBE", lambda terminal_path: False)   # 终端进程不在
    with pytest.raises(TerminalNotConnectedError):
        report.build_gw(None, str(config), str(tmp_path), demo=True)
    assert fake.calls("initialize") == 0 and fake.calls("account_info") == 0
    monkeypatch.setattr(gw_connection, "TERMINAL_PROBE", lambda terminal_path: True)
    gw, owned = report.build_gw(None, str(config), str(tmp_path), demo=True)
    assert owned and fake.calls("initialize") == 1       # 终端在：走的是同一个网关
    gw.shutdown()
