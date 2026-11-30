"""B2 复审——彩排的五个阶段原样重跑（不调用 main()：不往仓库里写彩排报告；沙盒建在评审临时目录下，用完删除）。
记录本进程与目标命令子进程碰过的每个 sqlite / parquet 路径（子进程的台账路径取自它的 argv）。
用法（在被评审的工作树根目录）：python -B rr_rehearse.py <评审临时目录>"""
import importlib.util
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

REPO = os.getcwd()
tmp_base = sys.argv[1]
P = "2026-11-30-b2-iter1-rereview"
LOG = os.path.join(tmp_base, f"{P}-rehearse-paths.log")
sb = Path(tempfile.mkdtemp(prefix="rr-sandbox-", dir=tmp_base))
paths = []
_connect = sqlite3.connect


def logged_connect(database, *a, **k):
    paths.append(("sqlite", str(database)))
    return _connect(database, *a, **k)


sqlite3.connect = logged_connect
try:
    import pyarrow.parquet as pq
    _PF, _RT = pq.ParquetFile, pq.read_table

    def pf(source, *a, **k):
        paths.append(("parquet", str(source)))
        return _PF(source, *a, **k)

    def rt(source, *a, **k):
        paths.append(("parquet", str(source)))
        return _RT(source, *a, **k)

    pq.ParquetFile, pq.read_table = pf, rt
except Exception:  # noqa: BLE001
    pass

spec = importlib.util.spec_from_file_location("b2_rehearse", os.path.join(REPO, "scripts", "research", "b2_rehearse.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print("B2 复审 — 彩排五阶段原样重跑（沙盒在评审临时目录下；不写仓库里的报告）")
print(f"开始 {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}；HEAD 由脚本自己记：{json.dumps(mod._git_head(), ensure_ascii=False)}")
probes = 100
stages = []
t_all = time.perf_counter()
try:
    for name, fn in (("fixture", lambda log: (log.update(mod.stage_fixture(sb, probes)) or {"rc": 0})),
                     ("shadow_ledger", lambda log: mod.stage_shadow(sb, probes, log)),
                     ("official_ledger", lambda log: mod.stage_official(sb, probes, log)),
                     ("holdout_gate", lambda log: mod.stage_holdout_gate(sb, log)),
                     ("ledger_verify", lambda log: mod.stage_verify(sb, log))):
        log: dict = {}
        t0 = time.perf_counter()
        try:
            res = fn(log)
        except Exception as e:  # noqa: BLE001
            res = {"rc": 1, "error": f"{type(e).__name__}: {e}"}
        res.setdefault("seconds", round(time.perf_counter() - t0, 3))
        res["name"], res["log"] = name, log
        stages.append(res)
        argv = log.get("argv")
        ledger_args = argv.split("--round-id")[1].split("--out")[0] if argv else None
        err = log.get("error") or res.get("error")
        line = f"[{name}] rc={res['rc']} {res['seconds']:.1f}s"
        if log.get("footprint"):
            line += f"  footprint={json.dumps(log.get('footprint'), ensure_ascii=False)}"
        if log.get("checks"):
            line += f"  checks={json.dumps(log.get('checks'), ensure_ascii=False)}"
        if name == "ledger_verify":
            line += "  verify=" + json.dumps({k: v for k, v in log.items() if k != "argv"}, ensure_ascii=False, default=str)
        if err:
            line += f"  error={err}"
        if ledger_args:
            line += f"  ledger_args={ledger_args}"
        print(line)
        if res["rc"] != 0:
            print("   tail:", log.get("tail"))
            break
finally:
    total = time.perf_counter() - t_all
    inside = all(os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(str(sb))) for _, p in paths)
    kinds = {}
    for k, _ in paths:
        kinds[k] = kinds.get(k, 0) + 1
    print(f"本进程的路径记录：sqlite {kinds.get('sqlite', 0)} 次、parquet {kinds.get('parquet', 0)} 次；全部在沙盒内：{inside}")
    shutil.rmtree(sb, ignore_errors=True)
    print(f"沙盒已删除；总耗时 {total:.1f} 秒；结束 {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
