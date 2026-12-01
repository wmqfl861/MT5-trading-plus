"""B2 iter1 评审后的变异自检——驱动（一次一个 pytest 进程，串行；内存变异，不改文件）。

用法（在工作树根目录）：
    python -B docs/reviews/probes/2026-11-30-b2-iter1-followup-mutations.py [MUT_ID ...]

每处变异：对相关测试文件逐个起一个 pytest 子进程（<解释器> -B -m pytest <文件> -q
-p no:cacheprovider -p mutprobe --tb=no），第一个杀掉它的文件之后不再跑其余文件（KILLED）；
相关文件全部通过记 SURVIVED；插件自身出错（锚文本找不到等）记 HARNESS-ERROR，不算杀。
"被杀"只认测试失败（汇总行含 failed），不认收集/导入错误。
变异清单见同目录 2026-11-30-b2-iter1-followup-mutprobe.py 的 SPEC；输出存档
2026-11-30-b2-iter1-followup-mutations.txt。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PLUGIN = HERE / "2026-11-30-b2-iter1-followup-mutprobe.py"
py = sys.executable
E = "tests/test_iterate_evaluator.py"
W = "tests/test_iterate_walkforward.py"
S = "tests/test_iterate_spread_input.py"
D = "tests/test_iterate_data.py"
L = "tests/test_iterate_ledger.py"
R = "tests/test_iterate_round1.py"
PLAN = {
    "M05": [E, W], "M08": [E], "M09": [E], "M11": [W], "M04": [E], "M10": [S],
    "M13": [R], "M15": [D], "R03": [S], "R01": [D], "R04": [L],
}
argv = [a for a in sys.argv[1:] if not a.startswith("--")]
ids = argv or list(PLAN)
plugin_dir = Path(tempfile.mkdtemp(prefix="b2-mutprobe-"))
try:
    shutil.copyfile(PLUGIN, plugin_dir / "mutprobe.py")
    rows = []
    for mid in ids:
        killed_by, ran, last = None, 0, ""
        for f in PLAN[mid]:
            ran += 1
            args = [py, "-B", "-m", "pytest", f, "-q", "-p", "no:cacheprovider", "-p", "mutprobe", "--tb=no"]
            if f == R:
                args += ["-k", "not end_to_end"]          # 端到端两例各约 100 秒，且与变异无关
            env = {**os.environ, "PYTHONUTF8": "1", "MUT": mid,
                   "PYTHONPATH": str(plugin_dir) + os.pathsep + str(REPO / "src")}
            p = subprocess.run(args, cwd=str(REPO), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            out = p.stdout + p.stderr
            last = out.strip().splitlines()[-1] if out.strip() else ""
            if "锚文本" in out or ("error" in last and "failed" not in last):
                killed_by = "HARNESS-ERROR"
                break
            if p.returncode != 0 and "failed" in last:
                killed_by = f
                break
        status = ("SURVIVED" if not killed_by
                  else killed_by if killed_by.startswith("HARNESS") else "KILLED by " + killed_by)
        rows.append((mid, status, ran, last))
        print(f"{mid:<5} {status:<48} procs={ran}  | {last}", flush=True)
    surv = [r for r in rows if r[1] == "SURVIVED"]
    harness = [r for r in rows if r[1].startswith("HARNESS")]
    print(f"\n合计 {len(rows)} 处：被杀 {sum(1 for r in rows if r[1].startswith('KILLED'))}，"
          f"存活 {len(surv)}，驱动错误 {len(harness)}")
    if "--write" in sys.argv or os.environ.get("B2_MUT_WRITE"):
        out = HERE / "2026-11-30-b2-iter1-followup-mutations.txt"
        out.write_text(
            "B2 iter1 评审后的变异自检（研究子代理，2026-11-30；内存变异，不改文件；一次一个 pytest 进程）\n"
            "命令：python -B docs/reviews/probes/2026-11-30-b2-iter1-followup-mutations.py\n"
            "被杀只认测试失败（汇总行含 failed）；端到端两例（各约 100 秒）不在变异面内。\n\n"
            + "\n".join(f"{m:<5} {s:<48} procs={n}  | {last}" for m, s, n, last in rows)
            + f"\n\n合计 {len(rows)} 处：被杀 {sum(1 for r in rows if r[1].startswith('KILLED'))}，"
              f"存活 {len(surv)}，驱动错误 {len(harness)}\n", encoding="utf-8")
        print(f"存档 → {out.name}")
finally:
    shutil.rmtree(plugin_dir, ignore_errors=True)
