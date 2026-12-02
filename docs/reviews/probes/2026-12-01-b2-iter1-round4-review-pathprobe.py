# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：pathprobe.py
# 原名：pathprobe.py；来源：pytest 路径记录插件（沿用第二轮的）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""pytest 插件：把测试进程里每一次 sqlite3.connect / parquet 读取的目标路径记到日志文件（只记路径）。
用法：PYTHONPATH 含本文件所在目录；环境变量 PATHPROBE_LOG=<日志文件>；命令加 -p pathprobe。
用途：证明 B2 的测试与彩排只连临时库、只读临时目录里的合成 parquet。插件只旁路记录、原样转调。"""
from __future__ import annotations

import os
import sys

LOG = os.environ.get("PATHPROBE_LOG", "")


def _log(kind, target):
    if not LOG:
        return
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{kind}\t{os.path.normcase(os.path.abspath(str(target))) if str(target) != ':memory:' else ':memory:'}\n")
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

        _PF = pq.ParquetFile
        _rt = pq.read_table

        def parquet_file(source, *a, **k):
            _log("parquet", source)
            return _PF(source, *a, **k)

        def read_table(source, *a, **k):
            _log("parquet", source)
            return _rt(source, *a, **k)

        pq.ParquetFile = parquet_file
        pq.read_table = read_table
    except Exception:  # noqa: BLE001
        pass
    sys.stderr.write(f"[pathprobe] logging to {LOG}\n")
