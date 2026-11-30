"""T224：demo_run.ps1 的 DEMO 保险丝/网关预检用的假网关（不连终端、不下单）。

demo_run.ps1 在 Demo 模式把保险丝源码写到 %TEMP% 下的临时 .py 再执行，源码里是
``from mt5gw import GatewayConfig, MT5Gateway, load``。tests/fake_roles/sitecustomize.py 在解释器
启动时把 ``mt5gw`` 换成这里的替身（放进 sys.modules），保险丝拿到的就是它。

替身只做三件事：``load`` 读一下网关配置文件（和真的一样，文件读不到就抛）；``account.state()``
给一个模拟盘账户（假的账号和服务器名，不是任何真实的）；``market.quote(symbol)`` 给一笔报价。
每一次查询追加到记录文件（JSON 行），测试据此断言报价检查查的是哪个品种。
"""
import json
import sys
import types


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


def _record(path, **row):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


class _Account:
    def __init__(self, record):
        self._record = record

    def state(self):
        _record(self._record, event="state")
        return _State()


class _Market:
    def __init__(self, record):
        self._record = record

    def quote(self, symbol):
        _record(self._record, event="quote", symbol=symbol)
        return _Quote()


class _Gateway:
    def __init__(self, cfg):
        self._record = getattr(cfg, "record", "")
        self.account = _Account(self._record)
        self.market = None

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
