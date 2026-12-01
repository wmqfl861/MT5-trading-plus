# B2 迭代线第四轮评审（对 2e97fa7）的探针存档：tests.py
# 原名：rr_tests.py；来源：基线驱动（沿用第三轮的）
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
# B2 迭代线第三轮评审（对 fc854eb）的探针存档：tests.py
# 原名：rr_tests.py；来源：基线驱动
# 脱敏：评审临时目录、主工作区与工作树的绝对路径已替换；全部只用合成数据与评审临时目录里的临时库。
"""第三轮——基线：逐个测试文件单独一个 pytest 进程，串行；带 pathprobe。
用法（在被评审的工作树根目录）：python -B rr_tests.py <评审临时目录>"""
import os
import re
import subprocess
import sys
import time

REPO = os.getcwd()
tmp = sys.argv[1]
PY = sys.executable
FILES = ["tests/test_iterate_ledger.py", "tests/test_iterate_data.py", "tests/test_iterate_spread_input.py",
         "tests/test_iterate_stats.py", "tests/test_iterate_evaluator.py", "tests/test_iterate_features.py",
         "tests/test_iterate_official.py", "tests/test_iterate_walkforward.py", "tests/test_iterate_round1.py"]
log = os.path.join(tmp, "paths-baseline.log")
if os.path.exists(log):
    os.remove(log)
total = 0
for f in FILES:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=os.path.dirname(os.path.abspath(__file__)),
               PYTHONDONTWRITEBYTECODE="1", PATHPROBE_LOG=log)
    cmd = [PY, "-B", "-m", "pytest", f, "-q", "-p", "no:cacheprovider", "--tb=short", "-rf", "-p", "pathprobe"]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8")
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    summ = next((l for l in reversed(lines) if re.search(r"\d+ (passed|failed|error|skipped)", l)), "?")
    failed = [l for l in p.stdout.splitlines() if l.startswith("FAILED ") or l.startswith("ERROR ")]
    n_pass = int(re.search(r"(\d+) passed", summ).group(1)) if re.search(r"(\d+) passed", summ) else 0
    total += n_pass
    print(f"{f}: rc={p.returncode} {summ} ({time.time() - t0:.1f}s)")
    for x in failed[:12]:
        print("   ", x[:220])
print(f"合计通过 {total}")
