"""T222 测试夹具：让 demo_run.ps1 启动的"角色"变成假角色（不连终端、不交易）。

只有 tests/test_demo_run_ps1.py 把这个目录放进 PYTHONPATH 之后才起作用：demo_run.ps1 用
Start-Process 起的 python（``-u scripts/live_runner.py …`` 这一类）在读脚本之前先执行本文件。
argv[0] 是三个入口脚本之一、并且 T222_FAKE_ROLES=1 的，交给 _t222_fake_role 处理后直接
退出；别的 Python 进程（config_check.py、live_supervisor.py、测试自己）不受影响。
"""
import os
import sys

_ENTRY_SCRIPTS = ("live_runner.py", "risk_process.py", "live_reconcile.py")

if (os.environ.get("T222_FAKE_ROLES") == "1" and sys.argv
        and os.path.basename(sys.argv[0]) in _ENTRY_SCRIPTS):
    import _t222_fake_role

    _t222_fake_role.run()
