"""T222 测试夹具：让 demo_run.ps1 启动的"角色"变成假角色（不连终端、不交易）。

只有 tests/test_demo_run_ps1.py 把这个目录放进 PYTHONPATH 之后才起作用：demo_run.ps1 用
Start-Process 起的 python（``-u scripts/live_runner.py …`` 这一类）在读脚本之前先执行本文件。
argv[0] 是三个入口脚本之一、并且 T222_FAKE_ROLES=1 的，交给 _t222_fake_role 处理后直接
退出；别的 Python 进程（config_check.py、live_supervisor.py、测试自己）不受影响。

T224 加一项：Demo 模式的 DEMO 保险丝/网关预检（demo_run.ps1 写在 %TEMP% 下的临时 .py）里的网关
也换成假的——T222_FAKE_ROLES=1、测试又给了 T224_FAKE_GATEWAY（记录文件的路径）、并且 argv[0]
的内容就是那段保险丝源码时，_t224_fake_gateway 把 mt5gw 换成替身。不连任何终端。
"""
import os
import sys

_ENTRY_SCRIPTS = ("live_runner.py", "risk_process.py", "live_reconcile.py")


def _is_launcher_fuse():
    """argv[0] 是不是 demo_run.ps1 写出的那段保险丝源码：读它，认里面的两行。"""
    try:
        with open(sys.argv[0], encoding="utf-8") as f:
            source = f.read()
    except (OSError, IndexError, UnicodeDecodeError):
        return False
    return "st = gw.account.state()" in source and "q = gw.market.quote(s)" in source


if (os.environ.get("T222_FAKE_ROLES") == "1" and sys.argv
        and os.path.basename(sys.argv[0]) in _ENTRY_SCRIPTS):
    import _t222_fake_role

    _t222_fake_role.run()

if (os.environ.get("T222_FAKE_ROLES") == "1" and os.environ.get("T224_FAKE_GATEWAY")
        and _is_launcher_fuse()):
    import _t224_fake_gateway

    _t224_fake_gateway.install(os.environ["T224_FAKE_GATEWAY"])
