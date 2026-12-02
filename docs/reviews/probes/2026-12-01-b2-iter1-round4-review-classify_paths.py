# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：classify_paths.py
# 原名：classify_paths.py；来源：pathprobe 日志归类（沿用第三轮的）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
# B2 迭代线第三轮评审（对 fc854eb）的探针存档：classify_paths.py
# 原名：classify_paths.py；来源：pathprobe 日志归类
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""把 pathprobe 日志按位置归类。用法：python -B classify_paths.py <日志文件> [<日志文件> …]
路径只按'是否在系统临时目录下'归类并归一化打印；系统临时目录之外的真实路径不打印（只计数）。"""
import collections
import ctypes
import os
import re
import sys


def long(p):
    try:
        buf = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetLongPathNameW(p, buf, 1024)
        return buf.value or p
    except Exception:  # noqa: BLE001
        return p


_tmp_env = os.environ.get("TEMP") or os.path.join(os.path.expanduser("~"), "AppData", "Local", "Temp")
tmp = os.path.normcase(long(os.path.abspath(_tmp_env)))
for log in sys.argv[1:]:
    rows = [(l.rstrip("\n").split("\t") if "\t" in l else ("sqlite", l.rstrip("\n")))
            for l in open(log, encoding="utf-8") if l.strip()]
    outside = []
    groups = collections.Counter()
    for k, p in rows:
        if p.lower().startswith("file:"):
            p = re.sub(r"^file:+", "", p, flags=re.I).split("?")[0]
        pl = p if p == ":memory:" else os.path.normcase(long(p))
        inside = p == ":memory:" or pl.startswith(tmp)
        if not inside:
            outside.append(k)
        rel = pl[len(tmp):] if pl.startswith(tmp) else "<不在系统临时目录>"
        tail = re.sub(r"pytest-of-[^\\/]+[\\/]pytest-\d+", "pytest-of-*/pytest-N", rel)
        tail = re.sub(r"[0-9a-f]{8,}", "<id>", tail)
        tail = re.sub(r"\d+", "N", tail)
        groups[(k, "tmp" if inside else "OUTSIDE", tail)] += 1
    print(f"=== {os.path.basename(log)} ===")
    print(f"sqlite 连接 {sum(1 for k, _ in rows if k == 'sqlite')} 次；parquet 读取 {sum(1 for k, _ in rows if k == 'parquet')} 次；"
          f"系统临时目录之外 {len(outside)} 个" + (f"（类型 {dict(collections.Counter(outside))}，路径不打印）" if outside else ""))
    real = [p for _, p in rows if re.search(r"[\\/]data[\\/]research[\\/]ledger", p, re.I)]
    print(f"形如 data/research/ledger 的路径：{len(real)} 个")
    for (k, where, tail), n in sorted(groups.items(), key=lambda x: (x[0][0], -x[1])):
        print(f"  {n:>4}  {k:<8} {where:<8} {tail}")
