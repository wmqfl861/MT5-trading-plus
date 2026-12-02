"""T251：supervisor 端到端用例（tests/test_t251_supervisor_all_dead_e2e.py）的假角色。

每个进程只做两件事：按真实角色心跳的格式，每 0.5 秒往 <DataDir>/live 写自己的心跳、
往自己的日志（stdout 重定向的文件）写一行 loop_completed——supervisor 的健康判定看
心跳 pid/SHA/新鲜度和日志新鲜度（scripts/live_supervisor.py 周期 1 的重建后复查要
用），日志行让日志的 mtime 跟着跳。不连终端、不下单、不 import 部署树里的任何模块；
DataDir 是测试的临时目录。

这个文件被用例按字节原样写进部署树的三个入口脚本（live_runner.py / risk_process.py /
live_reconcile.py），角色由脚本名决定（ROLE_BY_SCRIPT，与 _t222_fake_role.py 同一套
角色键）；写进去的文件就是被 supervisor --python 直接执行的脚本本体，所以文件末尾有
``if __name__ == "__main__": run()``。

行为由环境变量给出（测试经启动 env 传下来）：
- T251_FAKE_STOP：停机文件的路径，出现就退出（测试收尾写）；
- T251_FAKE_OWNER_PID：主人进程（pytest）的 pid——它一死（不管怎么死的），假角色在
  一个看文件的间隔（0.2 秒）里自己退。测试夹具给出它，于是 pytest 进程不在时不再有
  按秒的自退遗留（T239 的教训：按秒寿命会在慢跑机上造成时序假象）；
- T251_FAKE_LIFETIME：最长寿命（秒，缺省 300）——只在没有主人可看的时候生效（手工
  直接跑假角色时的兜底），免得收尾没跑到也留下进程。

心跳字段对齐 supervisor 的判定：runner_alive、ts（UTC）、pid（自己，属启动器进程树）、
deployment_sha（取 MT5_DEPLOYMENT_SHA，supervisor 重启时随 env 传入）；风控的成功轮带
risk_cycle_ok/account_checked_utc，对账的成功轮带 reconcile_clean（scripts/risk_process.py
与 scripts/live_reconcile.py 成功轮写的字段）。心跳原子写：唯一临时文件名 + os.replace，
读者占着句柄时按生产预算重试（T239b 之后夹具的写法，同 _t222_fake_role.py）。
"""
import json
import os
import sys
import time
import tomllib
import uuid
from datetime import datetime, timezone

ROLE_BY_SCRIPT = {"live_runner.py": "runner", "risk_process.py": "risk",
                  "live_reconcile.py": "reconcile"}
TICK_S = 0.2                 # 多久看一次停机文件/主人
BEAT_S = 0.5                 # 多久写一次心跳与日志行


def write_atomic(path, doc):
    # 原子替换；读者占着句柄时按预算重试（T239b 之后夹具的写法）
    tmp = "%s.%d.%s.tmp" % (path, os.getpid(), uuid.uuid4().hex[:8])
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    for attempt in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.3)


def owner_gone(pid):
    # 主人进程（pytest）还在不在：打不开句柄就是没了；WAIT_TIMEOUT(0x102) 就是还在。
    import ctypes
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
        return kernel.WaitForSingleObject(handle, 0) != 0x102
    finally:
        kernel.CloseHandle(handle)


def run():
    role = ROLE_BY_SCRIPT[os.path.basename(sys.argv[0])]
    argv = sys.argv[1:]
    live = os.path.join(argv[argv.index("--data-dir") + 1], "live")
    os.makedirs(live, exist_ok=True)
    if role == "runner":
        with open(argv[argv.index("--config") + 1], "rb") as f:
            magic = int(tomllib.load(f)["magic"])
        key, name = str(magic), "heartbeat-%d.json" % magic
    else:
        key, name = role, "heartbeat-%s.json" % role
    stop = os.environ.get("T251_FAKE_STOP", "")
    owner = os.environ.get("T251_FAKE_OWNER_PID", "")
    owner = int(owner) if owner.isdigit() else None
    # 寿命上限只在没有主人可看时生效（手工直接跑的兜底）；有主人时主人一死就退。
    deadline = None if owner is not None else time.monotonic() + float(
        os.environ.get("T251_FAKE_LIFETIME", "300"))
    sha = os.environ.get("MT5_DEPLOYMENT_SHA", "")
    last = None
    while True:
        if stop and os.path.exists(stop):
            break
        if deadline is not None and time.monotonic() >= deadline:
            break
        if owner is not None and owner_gone(owner):
            break
        if last is None or time.monotonic() - last >= BEAT_S:
            doc = {"runner_alive": True,
                   "ts": datetime.now(timezone.utc).isoformat(),
                   "pid": os.getpid(), "deployment_sha": sha}
            if role == "risk":
                doc["risk_cycle_ok"] = True
                doc["account_checked_utc"] = doc["ts"]
            if role == "reconcile":
                doc["reconcile_clean"] = True
            write_atomic(os.path.join(live, name), doc)
            print("%s %s loop_completed" % (doc["ts"], key), flush=True)
            last = time.monotonic()
        time.sleep(TICK_S)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    run()
