"""把 pathprobe 日志按位置归类（复审用）。用法：python -B classify_paths.py <日志文件>"""
import collections
import ctypes
import os
import re
import sys

log = sys.argv[1]


def long(p):
    try:
        buf = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetLongPathNameW(p, buf, 1024)
        return buf.value or p
    except Exception:  # noqa: BLE001
        return p


import tempfile

tmp = os.path.normcase(long(os.path.abspath(os.environ.get("TEMP") or tempfile.gettempdir())))
rows = [(l.rstrip("\n").split("\t") if "\t" in l else ("sqlite", l.rstrip("\n"))) for l in open(log, encoding="utf-8") if l.strip()]
outside = []
groups = collections.Counter()
for k, p in rows:
    if p.lower().startswith("file:"):                 # sqlite URI：去掉 file: 前缀与查询串
        p = re.sub(r"^file:+", "", p, flags=re.I).split("?")[0]
    pl = os.path.normcase(long(p))
    inside = pl.startswith(tmp)
    if not inside:
        outside.append((k, p))
    m = re.search(r"pytest-of-[^\\/]+[\\/]pytest-\d+[\\/]([^\\/]+)[\\/](.*)$", pl)
    tail = re.sub(r"\d+", "N", m.group(2) if m else pl).replace("\\", "/")
    groups[(k, "pytest-tmp" if inside else "OUTSIDE", tail)] += 1
print(f"系统临时目录（长路径）：{tmp}")
print(f"sqlite 连接 {sum(1 for k, _ in rows if k == 'sqlite')} 次；parquet 读取 {sum(1 for k, _ in rows if k == 'parquet')} 次")
print(f"系统临时目录之外的路径：{len(outside)} 个" + (f" {outside[:5]}" if outside else ""))
real = [p for k, p in rows if re.search(r"[\\/]data[\\/]research[\\/]ledger", p, re.I)]
print(f"形如 data/research/ledger 的路径：{len(real)} 个")
for (k, where, tail), n in sorted(groups.items(), key=lambda x: (x[0][0], -x[1])):
    print(f"  {n:>3}  {k:<8} {where:<10} {tail}")
