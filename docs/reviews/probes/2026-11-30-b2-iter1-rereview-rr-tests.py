"""复审——基线：逐个测试文件单独一个 pytest 进程，串行；带 pathprobe（记录 sqlite / parquet 的目标路径）。
用法（在被评审的工作树根目录）：python -B rr_tests.py <评审临时目录> [--only 文件名片段]"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

REPO = os.getcwd()
tmp = sys.argv[1]
only = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--only" else ""
PY = sys.executable
FILES = ["tests/test_iterate_ledger.py", "tests/test_iterate_data.py", "tests/test_iterate_spread_input.py",
         "tests/test_iterate_stats.py", "tests/test_iterate_evaluator.py", "tests/test_iterate_features.py",
         "tests/test_iterate_official.py", "tests/test_iterate_walkforward.py", "tests/test_iterate_round1.py"]
log = os.path.join(tmp, "paths-baseline.log")
if os.path.exists(log):
    os.remove(log)
tmp_root = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
total = 0
summary_rows = []
for f in FILES:
    if only and only not in f:
        continue
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=os.path.dirname(os.path.abspath(__file__)),
               PYTHONDONTWRITEBYTECODE="1", PATHPROBE_LOG=log)
    t0 = time.time()
    p = subprocess.run([PY, "-B", "-m", "pytest", f, "-q", "-p", "no:cacheprovider", "--tb=short", "-rf",
                        "-p", "pathprobe"], cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8")
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    summ = next((l for l in reversed(lines) if re.search(r"\d+ (passed|failed|error)", l)), "?")
    failed = [l for l in p.stdout.splitlines() if l.startswith("FAILED ") or l.startswith("ERROR ")]
    n_pass = int(re.search(r"(\d+) passed", summ).group(1)) if re.search(r"(\d+) passed", summ) else 0
    total += n_pass
    summary_rows.append((f, p.returncode, summ, round(time.time() - t0, 1), failed))
    print(f"{f}: rc={p.returncode} {summ} ({time.time() - t0:.1f}s)")
    for x in failed[:12]:
        print("   ", x[:200])
print(f"合计通过 {total}")
paths = [l.rstrip("\n").split("\t", 1) for l in open(log, encoding="utf-8")] if os.path.exists(log) else []
outside = sorted({(k, pth) for k, pth in paths if not pth.startswith(tmp_root)})
kinds = {}
for k, _ in paths:
    kinds[k] = kinds.get(k, 0) + 1
print(f"pathprobe：sqlite 连接 {kinds.get('sqlite', 0)} 次、parquet 读取 {kinds.get('parquet', 0)} 次；"
      f"系统临时目录之外的路径 {len(outside)} 个" + (f"：{outside[:6]}" if outside else ""))
with open(os.path.join(tmp, "paths-baseline-summary.json"), "w", encoding="utf-8") as fh:
    json.dump({"rows": [(a, b, c, d) for a, b, c, d, _ in summary_rows], "total_passed": total,
               "sqlite": kinds.get("sqlite", 0), "parquet": kinds.get("parquet", 0),
               "outside_tmp": outside, "tmp_root": tmp_root}, fh, ensure_ascii=False, indent=1)
