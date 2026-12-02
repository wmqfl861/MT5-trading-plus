# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：mutcheck.py
# 原名：mutcheck.py；来源：评审方的核对插件：变异没在进程里生效 → 退出码 7
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""pytest 插件（评审方）：与被抽查的 mutprobe 插件一起装载；会话结束时核对变异**确实在进程里生效过**
（被抽查的插件把生效的变异号记在 builtins._MUT_APPLIED）。没生效 → 退出码置成 7，驱动据此记 NOT-APPLIED，
不把它算成"被杀"或"存活"。只旁路核对，不改任何东西。"""
from __future__ import annotations

import builtins
import os


def pytest_sessionfinish(session, exitstatus):
    mut = os.environ.get("MUT", "")
    if mut and mut not in getattr(builtins, "_MUT_APPLIED", []):
        session.exitstatus = 7
