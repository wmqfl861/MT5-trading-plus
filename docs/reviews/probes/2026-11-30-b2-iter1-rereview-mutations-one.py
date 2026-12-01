"""复审——单独重跑一处变异并打印失败回溯（核对"被杀"是不是因为对的原因）。
用法（在被评审的工作树根目录）：python -B rr_one.py <评审临时目录> <MUT_ID> [pytest 额外参数]"""
import json
import os
import subprocess
import sys

REPO = os.getcwd()
tmp, mid = sys.argv[1], sys.argv[2]
extra = sys.argv[3:]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rr_mutations.py"), encoding="utf-8").read()
ns = {"__name__": "table", "__file__": os.path.join(os.path.dirname(os.path.abspath(__file__)), "rr_mutations.py")}
exec(compile(src[:src.index("log = os.path.join(tmp, ")], "table", "exec"), ns)
what, module, spec, plan = ns["MUTS"][mid]
f, k = plan[0]
env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=os.path.dirname(os.path.abspath(__file__)),
           PYTHONDONTWRITEBYTECODE="1", MUT_ID=mid, MUT_MODULE=module, MUT_SPEC=json.dumps(spec),
           MUT_LOG=os.path.join(tmp, f"one-{mid}.log"))
args = [sys.executable, "-B", "-m", "pytest", f, "-q", "-p", "no:cacheprovider", "-p", "mutprobe", "--tb=short", *extra]
if k:
    args += ["-k", k]
p = subprocess.run(args, cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8")
out = p.stdout
print(f"{mid} {what}\n文件 {f} -k '{k}'：rc={p.returncode}")
i = out.find("FAILURES")
print(out[i:i + int(os.environ.get("RR_CHARS", "2600"))] if i >= 0 else out[-2000:])
