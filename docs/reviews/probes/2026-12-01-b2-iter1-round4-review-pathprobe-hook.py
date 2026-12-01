# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：pathprobe-hook.py
# 原名：sitecustomize.py；来源：路径记录钩子（经 PYTHONPATH 自动装载）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
# B2 迭代线第三轮评审（对 fc854eb）的探针存档：pathprobe-hook.py
# 原名：sitecustomize.py；来源：路径记录钩子（经 PYTHONPATH 自动装载，记子进程的 sqlite 连接与 parquet 读取）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""sitecustomize：放在评审临时目录的 hook/ 下，经 PYTHONPATH 让每个 Python 进程在启动时装上路径记录钩子。
把每一次 sqlite3.connect / parquet 读取的目标路径记到 PATHPROBE_LOG（只记路径，原样转调）。
用途：证明彩排子进程（目标命令 b2_iterate.py）只连沙盒里的临时库、只读沙盒里的合成 parquet。"""
from __future__ import annotations

import os
import sys

LOG = os.environ.get("PATHPROBE_LOG", "")


def _log(kind, target):
    if not LOG:
        return
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{kind}\t{target}\n")
    except OSError:
        pass


if LOG:
    import sqlite3

    _connect = sqlite3.connect

    def connect(database, *a, **k):
        _log("sqlite", database)
        return _connect(database, *a, **k)

    sqlite3.connect = connect
    try:
        import pyarrow.parquet as pq

        _PF, _rt = pq.ParquetFile, pq.read_table

        def parquet_file(source, *a, **k):
            _log("parquet", source)
            return _PF(source, *a, **k)

        def read_table(source, *a, **k):
            _log("parquet", source)
            return _rt(source, *a, **k)

        pq.ParquetFile, pq.read_table = parquet_file, read_table
    except Exception:  # noqa: BLE001
        pass
    sys.stderr.write(f"[pathprobe-hook] logging to {LOG}\n")
