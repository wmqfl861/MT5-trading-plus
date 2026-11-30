"""T224：demo_run.ps1 的 DEMO 保险丝/网关预检用的假网关（不连终端、不下单）。

demo_run.ps1 在 Demo 模式把保险丝源码写到 %TEMP% 下的临时 .py 再执行，源码里是
``from mt5gw import GatewayConfig, MT5Gateway, load``。tests/fake_roles/sitecustomize.py 在解释器
启动时把 ``mt5gw`` 换成这里的替身（放进 sys.modules），保险丝拿到的就是它。

替身只做这几件事：``load`` 读一下网关配置文件（和真的一样，文件读不到就抛）；``account.state()``
给一个模拟盘账户（假的账号和服务器名，不是任何真实的）；``market.quote(symbol)`` 给一笔报价。
T225 起另有 ``account.positions()`` / ``account.pending_orders()``——全品种的持仓明细和活动挂单明细，
内容取自"账户台账"：环境变量 T224_FAKE_ACCOUNT 指向的 JSON 文件（tests/test_demo_run_ps1.py 的
account_book 写的），格式是 ``{"positions": [...], "pending_orders": [...], "fail": [...]}``；没有这个
环境变量、或者文件还不存在，账户就是空的。台账里 fail 列到的查询抛连接类异常（查询失败）；none 列到的
查询不抛错、只是返回 None（真网关的 AccountService 不会这样，这是接口层面的兜底）。

每一次查询追加到记录文件（JSON 行），测试据此断言报价检查查的是哪个品种、账户验空查没查持仓和
挂单、查的是不是全品种（symbol 为 null）。``gw.trading`` 上的任何调用都记一行 trade 再抛错——假网关
不下单，测试据此断言零交易请求。
"""
import json
import os
import sys
import types


class FakeGatewayUnavailable(ConnectionError):
    """连接类异常：台账把它列进 fail 的查询抛这个。真网关查不出持仓/挂单时抛的是 mt5gw 的
    NotConnectedError、DataUnavailableError 那一类，保险丝一律按读不出来处理。"""


class _Config:
    allow_live_trading = False


class _State:
    trade_mode = 0             # 0 = DEMO
    login = 1
    currency = "USD"
    balance = 0.0
    server = "fake"


class _Quote:
    bid = 3600.0
    ask = 3600.1


class _Position:
    def __init__(self, ticket, symbol, side, volume, magic):
        self.ticket = ticket
        self.symbol = symbol
        self.side = side
        self.volume = volume
        self.magic = magic


class _PendingOrder:
    def __init__(self, ticket, symbol, kind, volume, magic):
        self.ticket = ticket
        self.symbol = symbol
        self.kind = kind
        self.volume = volume
        self.magic = magic


def _record(path, **row):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def _book():
    """账户台账（T225）：没有环境变量、或者文件还不存在 → 空账户。"""
    path = os.environ.get("T224_FAKE_ACCOUNT", "")
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _maybe_fail(book, record, name):
    if name in book.get("fail", []):
        _record(record, event=name, failed=True)
        raise FakeGatewayUnavailable(f"fake gateway: {name} unavailable (the account book says fail)")


def _returns_none(book, record, name, symbol):
    if name in book.get("none", []):
        _record(record, event=name, symbol=symbol, none=True)
        return True
    return False


class _Account:
    def __init__(self, record):
        self._record = record

    def state(self):
        _record(self._record, event="state")
        return _State()

    def positions(self, symbol=None):
        book = _book()
        _maybe_fail(book, self._record, "positions")
        if _returns_none(book, self._record, "positions", symbol):
            return None
        rows = [_Position(row["ticket"], row["symbol"], row["side"], row["volume"], row["magic"])
                for row in book.get("positions", [])]
        _record(self._record, event="positions", symbol=symbol, n=len(rows))
        return [p for p in rows if symbol is None or p.symbol == symbol]

    def pending_orders(self, symbol=None):
        book = _book()
        _maybe_fail(book, self._record, "pending_orders")
        if _returns_none(book, self._record, "pending_orders", symbol):
            return None
        rows = [_PendingOrder(row["ticket"], row["symbol"], row["kind"], row["volume"], row["magic"])
                for row in book.get("pending_orders", [])]
        _record(self._record, event="pending_orders", symbol=symbol, n=len(rows))
        return [o for o in rows if symbol is None or o.symbol == symbol]


class _Market:
    def __init__(self, record):
        self._record = record

    def quote(self, symbol):
        _record(self._record, event="quote", symbol=symbol)
        return _Quote()


class _Trading:
    """gw.trading：真网关在这里下单。假网关上的任何调用都记一行 trade 再抛错。"""

    def __init__(self, record):
        self._record = record

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        _record(self._record, event="trade", call=name)
        raise AssertionError(f"the fake gateway never trades: {name}() was called")


class _Gateway:
    def __init__(self, cfg):
        self._record = getattr(cfg, "record", "")
        self.account = _Account(self._record)
        self.market = None
        self.trading = _Trading(self._record)

    def __enter__(self):
        self.market = _Market(self._record)
        return self

    def __exit__(self, *exc):
        return False


def install(record):
    """把 mt5gw 换成替身；record 是记录文件的路径（测试的临时目录里）。"""
    config = _Config()
    config.record = record

    def load(path):
        with open(path, "rb") as f:          # 和真 load 一样：文件要存在、要是 JSON
            json.loads(f.read().decode("utf-8") or "{}")
        return config

    module = types.ModuleType("mt5gw")
    module.GatewayConfig = _Config
    module.MT5Gateway = _Gateway
    module.load = load
    sys.modules["mt5gw"] = module
